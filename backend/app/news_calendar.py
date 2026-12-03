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
DEFAULT_PRE_EVENT_MINUTES = 30
DEFAULT_POST_EVENT_MINUTES = 30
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


def _classify_event(title: Any) -> str:
    text = str(title or "").upper()
    groups = (
        ("FOMC", ("FOMC", "FEDERAL FUNDS", "INTEREST RATE DECISION")),
        ("CPI", ("CPI", "CONSUMER PRICE")),
        ("PCE", ("PCE", "PERSONAL CONSUMPTION")),
        ("NFP", ("NONFARM", "NON-FARM", "PAYROLL")),
        ("UNEMPLOYMENT", ("UNEMPLOYMENT", "JOBLESS")),
        ("GDP", ("GDP", "GROSS DOMESTIC")),
        ("RETAIL_SALES", ("RETAIL SALES",)),
        ("PPI", ("PPI", "PRODUCER PRICE")),
    )
    for label, terms in groups:
        if any(term in text for term in terms):
            return label
    return "OTHER"


def _fetch_finance_api(stamp: datetime) -> dict[str, Any]:
    url = os.getenv("FINANCE_CALENDAR_API_URL", "").strip()
    api_key = os.getenv("FINANCE_CALENDAR_API_KEY", "").strip()
    if not url:
        raise RuntimeError("FINANCE_CALENDAR_API_URL is required for finance_api provider.")
    start = (stamp.date() - timedelta(days=1)).isoformat()
    end = (stamp.date() + timedelta(days=7)).isoformat()
    cache_key = "finance_api:" + url + ":" + start + ":" + end
    now = time.monotonic()
    if _cache.get("key") == cache_key and _cache.get("expires", 0) > now:
        return _cache["payload"]
    headers = {"Accept": "application/json", "User-Agent": "GoldAITrading/1.0"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
        headers["X-API-Key"] = api_key
    request = Request(url + "?" + urlencode({"from": start, "to": end}), headers=headers, method="GET")
    try:
        with urlopen(request, timeout=12) as response:
            raw = json.loads(response.read().decode("utf-8"))
            etag = response.headers.get("ETag")
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Configured calendar request failed: " + str(exc)) from exc
    rows = raw.get("events", raw.get("data")) if isinstance(raw, dict) else None
    if not isinstance(rows, list):
        raise RuntimeError("Configured provider must return an events or data array.")
    events = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        events.append({"scheduledAt": row.get("time") or row.get("datetime") or row.get("date"),
                       "eventName": row.get("title") or row.get("event") or row.get("name"),
                       "importance": row.get("impact") or row.get("importance") or "unknown",
                       "currency": row.get("currency") or "USD", "country": row.get("country") or "US",
                       "canonicalUrl": row.get("source_url") or row.get("url") or url,
                       "source": row.get("source") or row.get("agency"),
                       "actual": row.get("actual"), "forecast": row.get("forecast"),
                       "previous": row.get("previous")})
    payload = {"updatedAt": raw.get("updated_at") or raw.get("updatedAt") or datetime.now(timezone.utc).isoformat(),
               "data": events, "source": "configured finance API"}
    _cache.update({"key": cache_key, "expires": now + CACHE_TTL_SECONDS, "payload": payload, "etag": etag})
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
        impact = "high" if importance == "high" else "medium" if importance in {"med", "medium"} else "low" if importance == "low" else "unknown"
        title = event.get("eventName") or "USD macro release"
        normalized.append({
            "time": scheduled, "title": title, "impact": impact,
            "currency": event.get("currency") or "USD",
            "country": event.get("country") or "US",
            "source_url": event.get("canonicalUrl") or FREE_CALENDAR_ATTRIBUTION,
            "agency": event.get("source"), "actual": event.get("actual"),
            "previous": event.get("previous"), "forecast": event.get("forecast"),
            "event_type": _classify_event(title),
        })
    return normalized


def _assess_events(events: list[dict[str, Any]], stamp: datetime, window_minutes: int,
                   source: str, complete: bool = True,
                   pre_event_minutes: int = DEFAULT_PRE_EVENT_MINUTES,
                   post_event_minutes: int = DEFAULT_POST_EVENT_MINUTES) -> dict[str, Any]:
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
        if -post_event_minutes <= minutes <= pre_event_minutes or abs(minutes) <= window_minutes:
            title = str(event.get("title") or event.get("eventName") or "USD event")[:160]
            relevant.append({
                "time": event_time.isoformat(), "minutes_from_candle": round(minutes, 1),
                "countdown_minutes": max(0, round(minutes, 1)),
                "phase": "before" if minutes > 0 else "after" if minutes < 0 else "at_event",
                "impact": str(event.get("impact") or "unknown").lower(),
                "title": title, "event_type": event.get("event_type") or _classify_event(title),
                "currency": currency or "USD", "country": country or "US",
                "source_url": event.get("source_url") or FREE_CALENDAR_ATTRIBUTION,
                "agency": event.get("agency"), "actual": event.get("actual"),
                "forecast": event.get("forecast"), "previous": event.get("previous"),
            })
    relevant.sort(key=lambda item: abs(item["minutes_from_candle"]))
    risk = ("high" if any(e["impact"] == "high" for e in relevant) else
            "medium" if any(e["impact"] == "medium" for e in relevant) else
            "unknown" if any(e["impact"] == "unknown" for e in relevant) else
            "low" if relevant else "none")
    if not complete and not relevant:
        risk = "unknown"
    return {
        "status": "ok" if complete else "partial", "risk": risk,
        "window_minutes": window_minutes, "events": relevant[:20],
        "source": source, "attribution_url": FREE_CALENDAR_ATTRIBUTION,
        "complete": complete, "pre_event_minutes": pre_event_minutes,
        "post_event_minutes": post_event_minutes,
        "gold_usd_relevance": "USD macro events may affect XAUUSD; relevance is not a price-direction prediction.",
        "provider_health": "healthy" if complete else "degraded",
    }


def assess_news_risk(as_of: str | None, window_minutes: int = 30,
                     pre_event_minutes: int = DEFAULT_PRE_EVENT_MINUTES,
                     post_event_minutes: int = DEFAULT_POST_EVENT_MINUTES) -> dict[str, Any]:
    """Assess nearby USD macro releases without a paid key; unknown never means clear."""
    stamp = _parse_aware(as_of)
    if stamp is None:
        return {"status": "unavailable", "risk": "unknown",
                "reason": "A timezone-aware candle timestamp is required."}

    provider = os.getenv("ECONOMIC_CALENDAR_PROVIDER", "auto").strip().lower()
    local_path = os.getenv("ECONOMIC_CALENDAR_JSON", "").strip()
    if provider in {"none", "disabled"}:
        return {"status": "unavailable", "risk": "unknown", "source": provider,
                "provider_health": "disabled", "reason": "Economic calendar provider is disabled."}
    if provider in {"local_json", "json"} and not local_path:
        return {"status": "unavailable", "risk": "unknown", "source": "local JSON calendar",
                "provider_health": "misconfigured", "reason": "ECONOMIC_CALENDAR_JSON is required for local_json provider."}
    if local_path and provider in {"local_json", "json", "auto"}:
        try:
            payload = json.loads(Path(local_path).expanduser().read_text(encoding="utf-8"))
            events = payload.get("events", []) if isinstance(payload, dict) else None
            if not isinstance(events, list):
                raise ValueError("calendar JSON must contain an events array")
            result = _assess_events(events, stamp, window_minutes, "local JSON calendar",
                                    pre_event_minutes=pre_event_minutes, post_event_minutes=post_event_minutes)
            result.update({"updated_at": payload.get("updated_at"), "provider_health": "healthy",
                           "forecast_available": any(e.get("forecast") is not None for e in events),
                           "provider": "local_json"})
            return result
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            return {"status": "error", "risk": "unknown",
                    "source": "local JSON calendar", "reason": f"Calendar file invalid: {exc}"}

    if provider not in {"xoomar", "auto", "finance_api"}:
        return {"status": "unavailable", "risk": "unknown", "source": provider,
                "provider_health": "unsupported", "reason": "Unsupported ECONOMIC_CALENDAR_PROVIDER."}

    try:
        payload = _fetch_finance_api(stamp) if provider == "finance_api" else _fetch_free_calendar(stamp)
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
        result = _assess_events(events, stamp, window_minutes, "Configured economic calendar" if provider == "finance_api" else "XOOMAR free official-source calendar",
                                pre_event_minutes=pre_event_minutes, post_event_minutes=post_event_minutes)
        result.update({"updated_at": updated.isoformat(), "age_hours": round(age_hours, 1),
                       "attribution_url": FREE_CALENDAR_ATTRIBUTION,
                       "provider_source": payload.get("source"), "provider": provider if provider == "finance_api" else "xoomar",
                       "forecast_available": any(e.get("forecast") is not None for e in events),
                       "license": payload.get("license")})
        return result
    except (RuntimeError, TypeError, ValueError) as exc:
        return {"status": "error", "risk": "unknown", "source": "XOOMAR free calendar",
                "reason": str(exc)}
