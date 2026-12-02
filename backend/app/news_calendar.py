"""Economic-calendar risk adapter for XAUUSD.

Preferred source: Finance Calendar REST API (server-side API key).
Fallback: explicitly configured local JSON file. No synthetic events are created.
"""
from __future__ import annotations

import json
import os
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FINANCE_CALENDAR_URL = "https://www.financecalendar.com/wp-json/fc/v1/calendar"
FINANCE_CALENDAR_ATTRIBUTION = "https://www.financecalendar.com"
_CACHE_TTL_SECONDS = 300
_calendar_cache: dict[str, Any] = {"key": None, "expires": 0.0, "payload": None}


def _parse_aware(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _fetch_finance_calendar(api_key: str) -> dict[str, Any]:
    """Fetch the current XAUUSD-relevant schedule; cache to respect provider quotas."""
    today = datetime.now(timezone.utc).date()
    cache_key = f"{today.isoformat()}:{api_key[-4:]}"
    now_monotonic = time.monotonic()
    if (_calendar_cache.get("key") == cache_key
            and _calendar_cache.get("expires", 0) > now_monotonic
            and isinstance(_calendar_cache.get("payload"), dict)):
        return _calendar_cache["payload"]

    params = urlencode({
        "pair": "XAUUSD",
        "impact": "high,medium,low",
        "from": today.isoformat(),
        "to": (today + timedelta(days=6)).isoformat(),
        "limit": 20,
    })
    request = Request(
        f"{FINANCE_CALENDAR_URL}?{params}",
        headers={"X-API-Key": api_key, "Accept": "application/json", "User-Agent": "GoldAITrading/1.0"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8")[:500]
        except Exception:
            pass
        raise RuntimeError(f"Finance Calendar HTTP {exc.code}: {detail or exc.reason}") from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Finance Calendar request failed: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        raise RuntimeError("Finance Calendar response did not contain a valid events array.")

    _calendar_cache.update({
        "key": cache_key,
        "expires": now_monotonic + _CACHE_TTL_SECONDS,
        "payload": payload,
    })
    return payload


def _assess_events(
    events: list[dict[str, Any]],
    stamp: datetime,
    window_minutes: int,
    source: str,
    complete: bool = True,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    relevant: list[dict[str, Any]] = []
    uncertain: list[dict[str, Any]] = []
    for event in events:
        if not isinstance(event, dict):
            continue
        currency = str(event.get("currency") or "").upper()
        country = str(event.get("country") or "").upper()
        # Finance Calendar's pair=XAUUSD filter scopes USD-relevant releases.
        if currency and currency != "USD":
            continue
        if country and country not in {"US", "USA"}:
            continue
        impact = str(event.get("impact") or "").lower()
        if impact not in {"high", "medium", "low"}:
            continue
        status = str(event.get("status") or "").lower()
        if status == "cancelled":
            continue
        event_time = _parse_aware(event.get("time") or event.get("release_at_utc"))
        event_date = str(event.get("date") or "")[:10]
        if event_time is None:
            if event_date == stamp.date().isoformat() and impact in {"high", "medium"}:
                uncertain.append({
                    "title": str(event.get("title") or event.get("name") or "USD event")[:160],
                    "date": event_date, "impact": impact,
                    "reason": "Release time is not confirmed; cannot clear the event window.",
                })
            continue
        minutes = (event_time - stamp).total_seconds() / 60
        if abs(minutes) <= window_minutes:
            relevant.append({
                "time": event_time.isoformat(),
                "minutes_from_candle": round(minutes, 1),
                "impact": impact,
                "title": str(event.get("title") or event.get("name") or "USD event")[:160],
                "currency": "USD",
                "source_url": event.get("source_url"),
            })

    relevant.sort(key=lambda item: abs(item["minutes_from_candle"]))
    highest = "high" if any(item["impact"] == "high" for item in relevant) else (
        "medium" if any(item["impact"] == "medium" for item in relevant) else
        "low" if relevant else "none"
    )
    if uncertain:
        highest = "unknown"
    if not complete and not relevant:
        highest = "unknown"

    result: dict[str, Any] = {
        "status": "ok" if complete else "partial",
        "risk": highest,
        "window_minutes": window_minutes,
        "events": relevant[:20],
        "uncertain_events": uncertain[:20],
        "source": source,
        "attribution_url": FINANCE_CALENDAR_ATTRIBUTION if source == "Finance Calendar API" else None,
    }
    if not complete:
        result["reason"] = "Provider response is truncated; an empty result cannot be treated as news clearance."
    if metadata:
        result["provider_metadata"] = metadata
    return result


def assess_news_risk(as_of: str | None, window_minutes: int = 30) -> dict[str, Any]:
    stamp = _parse_aware(as_of)
    if stamp is None:
        return {"status": "unavailable", "risk": "unknown",
                "reason": "A timezone-aware candle timestamp is required for news assessment."}

    api_key = os.getenv("FINANCE_CALENDAR_API_KEY", "").strip()
    if api_key:
        try:
            payload = _fetch_finance_calendar(api_key)
            events = payload.get("events", [])
            complete = not bool(payload.get("truncated")) and int(payload.get("more_on_paid_plans") or 0) == 0
            return _assess_events(
                events, stamp, window_minutes, "Finance Calendar API", complete,
                {"count": payload.get("count"), "from": payload.get("from"),
                 "to": payload.get("to"), "truncated": payload.get("truncated"),
                 "more_on_paid_plans": payload.get("more_on_paid_plans"),
                 "free_developer": payload.get("free_developer")},
            )
        except (RuntimeError, TypeError, ValueError) as exc:
            return {"status": "error", "risk": "unknown",
                    "source": "Finance Calendar API", "reason": str(exc)}

    path_value = os.getenv("ECONOMIC_CALENDAR_JSON", "").strip()
    if not path_value:
        return {"status": "unavailable", "risk": "unknown",
                "reason": "FINANCE_CALENDAR_API_KEY is not configured; no live calendar source is connected."}
    try:
        payload = json.loads(Path(path_value).expanduser().read_text(encoding="utf-8"))
        events = payload.get("events", []) if isinstance(payload, dict) else None
        if not isinstance(events, list):
            raise ValueError("calendar JSON must contain an events array")
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return {"status": "error", "risk": "unknown", "reason": f"Calendar feed unavailable or invalid: {exc}"}

    normalized = []
    for event in events:
        if isinstance(event, dict):
            normalized.append({
                **event,
                "time": event.get("time") or event.get("release_at_utc"),
                "title": event.get("title") or event.get("name"),
            })
    return _assess_events(normalized, stamp, window_minutes, "configured local JSON calendar file")
