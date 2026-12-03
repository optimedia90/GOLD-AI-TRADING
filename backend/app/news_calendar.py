"""Free USD macro-event risk adapter.

Default provider: XOOMAR's no-key public calendar API, populated from official
BLS, BEA, Census, Federal Reserve, DOL and Treasury release schedules.
A local JSON calendar remains available as an offline fallback.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FREE_CALENDAR_URL = "https://xoomar.com/api/markets/calendar"
FREE_CALENDAR_ATTRIBUTION = "https://xoomar.com/markets/api/calendar"
CACHE_TTL_SECONDS = 900
MAX_FEED_AGE_HOURS = 36
_cache: dict[str, Any] = {"key": None, "expires": 0.0, "payload": None, "etag": None}


def _parse_aware(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _fetch_free_calendar(stamp: datetime) -> dict[str, Any]:
    start = (stamp.date() - timedelta(days=1)).isoformat()
    end = (stamp.date() + timedelta(days=7)).isoformat()
    cache_key = f"{start}:{end}"
    now = time.monotonic()
    if _cache.get("key") == cache_key and _cache.get("expires", 0) > now:
        return _cache["payload"]

    params = urlencode({"from": start, "to": end, "importance": "high"})
    headers = {"Accept": "application/json", "User-Agent": "GoldAITrading/1.0"}
    if _cache.get("key") == cache_key and _cache.get("etag"):
        headers["If-None-Match"] = _cache["etag"]
    request = Request(f"{FREE_CALENDAR_URL}?{params}", headers=headers, method="GET")
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
            etag = response.headers.get("ETag")
    except HTTPError as exc:
        if exc.code == 304 and isinstance(_cache.get("payload"), dict):
            _cache["expires"] = now + CACHE_TTL_SECONDS
            return _cache["payload"]
        raise RuntimeError(f"Free economic calendar HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Free economic calendar request failed: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise RuntimeError("Free economic calendar returned an invalid data envelope.")
    _cache.update({"key": cache_key, "expires": now + CACHE_TTL_SECONDS,
                   "payload": payload, "etag": etag})
    return payload


def _normalize_free_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
    normalized = []
    for event in payload.get("data", []):
        if not isinstance(event, dict):
            continue
        scheduled = event.get("scheduledAt")
        if not _parse_aware(scheduled):
            continue
        importance = str(event.get("importance") or "").lower()
        impact = "high" if importance == "high" else "medium" if importance in {"med", "medium"} else "low"
        normalized.append({
            "time": scheduled,
            "title": event.get("eventName") or "USD macro release",
            "impact": impact,
            "currency": "USD",
            "source_url": event.get("canonicalUrl") or FREE_CALENDAR_ATTRIBUTION,
            "agency": event.get("source"),
            "actual": event.get("actual"),
            "previous": event.get("previous"),
        })
    return normalized


def _assess_events(events: list[dict[str, Any]], stamp: datetime, window_minutes: int,
                   source: str, complete: bool = True) -> dict[str, Any]:
    relevant = []
    for event in events:
        if not isinstance(event, dict):
            continue
        currency = str(event.get("currency") or "").upper()
        country = str(event.get("country") or "").upper()
        if currency and currency != "USD":
            continue
        if country and country not in {"US", "USA"}:
            continue
        event_time = _parse_aware(event.get("time") or event.get("scheduledAt"))
        if event_time is None:
            continue
        minutes = (event_time - stamp).total_seconds() / 60
        if abs(minutes) <= window_minutes:
            relevant.append({
                "time": event_time.isoformat(), "minutes_from_candle": round(minutes, 1),
                "impact": event.get("impact", "unknown"),
                "title": str(event.get("title") or event.get("eventName") or "USD event")[:160],
                "currency": "USD", "source_url": event.get("source_url") or FREE_CALENDAR_ATTRIBUTION,
                "agency": event.get("agency"),
            })
    relevant.sort(key=lambda item: abs(item["minutes_from_candle"]))
    risk = ("high" if any(e["impact"] == "high" for e in relevant) else
            "medium" if any(e["impact"] == "medium" for e in relevant) else
            "low" if relevant else "none")
    if not complete and not relevant:
        risk = "unknown"
    return {
        "status": "ok" if complete else "partial", "risk": risk,
        "window_minutes": window_minutes, "events": relevant[:20],
        "source": source, "attribution_url": FREE_CALENDAR_ATTRIBUTION,
        "complete": complete,
    }


def assess_news_risk(as_of: str | None, window_minutes: int = 30) -> dict[str, Any]:
    """Assess nearby USD macro releases without a paid key; unknown never means clear."""
    stamp = _parse_aware(as_of)
    if stamp is None:
        return {"status": "unavailable", "risk": "unknown",
                "reason": "A timezone-aware candle timestamp is required."}

    local_path = os.getenv("ECONOMIC_CALENDAR_JSON", "").strip()
    if local_path:
        try:
            payload = json.loads(Path(local_path).expanduser().read_text(encoding="utf-8"))
            events = payload.get("events", []) if isinstance(payload, dict) else None
            if not isinstance(events, list):
                raise ValueError("calendar JSON must contain an events array")
            return _assess_events(events, stamp, window_minutes, "local JSON calendar")
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            return {"status": "error", "risk": "unknown",
                    "source": "local JSON calendar", "reason": f"Calendar file invalid: {exc}"}

    try:
        payload = _fetch_free_calendar(stamp)
        updated = _parse_aware(payload.get("updatedAt"))
        if updated is None:
            return {"status": "partial", "risk": "unknown", "source": "XOOMAR free calendar",
                    "reason": "Calendar update timestamp is missing; news clearance is not safe."}
        age_hours = max(0.0, (datetime.now(timezone.utc) - updated).total_seconds() / 3600)
        if age_hours > MAX_FEED_AGE_HOURS:
            return {"status": "stale", "risk": "unknown", "source": "XOOMAR free calendar",
                    "updated_at": updated.isoformat(), "age_hours": round(age_hours, 1),
                    "reason": "Free calendar is older than 36 hours; news clearance is not assumed."}
        events = _normalize_free_events(payload)
        result = _assess_events(events, stamp, window_minutes, "XOOMAR free official-source calendar")
        result.update({"updated_at": updated.isoformat(), "age_hours": round(age_hours, 1),
                       "attribution_url": FREE_CALENDAR_ATTRIBUTION,
                       "provider_source": payload.get("source"),
                       "license": payload.get("license")})
        return result
    except (RuntimeError, TypeError, ValueError) as exc:
        return {"status": "error", "risk": "unknown", "source": "XOOMAR free calendar",
                "reason": str(exc)}
