"""FMP economic calendar adapter.

The provider is opt-in via ECONOMIC_CALENDAR_PROVIDER=fmp. API keys stay
server-side. Successful responses are cached to conserve the user's API quota.
FMP Basic currently excludes the Economic Data Releases Calendar endpoint;
HTTP 402 is reported as plan_restricted, never as an empty/clear calendar.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FMP_CALENDAR_URL = "https://financialmodelingprep.com/stable/economic-calendar"
_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 900


def _utc_datetime(value: Any) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    # FMP documents economic-calendar timestamps as UTC. Its sample omits
    # an offset, so interpret a naive timestamp as UTC rather than local time.
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _normalize_event(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    try:
        event_time = _utc_datetime(item.get("date"))
        currency = str(item.get("currency") or "").upper()
        impact = str(item.get("impact") or "").strip().lower()
        title = str(item.get("event") or "").strip()
        if len(currency) != 3 or impact not in {"high", "medium", "low"} or not title:
            return None
    except (TypeError, ValueError):
        return None
    return {
        "time": event_time.isoformat(),
        "currency": currency,
        "impact": impact,
        "title": title[:160],
        "actual": item.get("actual"),
        "forecast": item.get("estimate"),
        "previous": item.get("previous"),
    }


def list_fmp_calendar_events(days_ahead: int = 7, now: datetime | None = None) -> dict[str, Any]:
    if not isinstance(days_ahead, int) or not 1 <= days_ahead <= 30:
        return {"status": "invalid_request", "provider": "FMP", "events": [],
                "message": "days must be between 1 and 30."}
    # Support the existing project .env name while retaining the canonical FMP name.
    api_key = (
        os.getenv("FMP_API_KEY", "").strip()
        or os.getenv("FINANCE_CALENDAR_API_KEY", "").strip()
    )
    if not api_key:
        return {"status": "not_configured", "provider": "FMP", "events": [],
                "message": "FMP_API_KEY is not configured; no verified calendar is available."}

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        return {"status": "invalid_request", "provider": "FMP", "events": [],
                "message": "now must be timezone-aware."}
    current = current.astimezone(timezone.utc)
    start = current.date().isoformat()
    end = (current + timedelta(days=days_ahead)).date().isoformat()
    cache_key = (start, end)
    cached = _CACHE.get(cache_key)
    if cached and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
        return {**cached[1], "cache": "hit"}

    params = urlencode({"from": start, "to": end, "apikey": api_key})
    request = Request(
        f"{FMP_CALENDAR_URL}?{params}",
        headers={"Accept": "application/json", "User-Agent": "GoldAITrading/1.0"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = ""
        try:
            detail = exc.read(2048).decode("utf-8", errors="replace")
        except Exception:
            pass
        status = "plan_restricted" if exc.code == 402 else (
            "unauthorized" if exc.code == 401 else
            "rate_limited" if exc.code == 429 else "provider_error"
        )
        return {"status": status, "provider": "FMP", "http_status": exc.code,
                "events": [], "message": f"FMP calendar request failed (HTTP {exc.code}); calendar risk remains unknown.",
                "provider_detail": detail[:300]}
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {"status": "provider_error", "provider": "FMP", "events": [],
                "message": f"FMP calendar unavailable ({type(exc).__name__}); calendar risk remains unknown."}

    if isinstance(payload, dict):
        # FMP may return an error object with HTTP 200 on some gateways.
        detail = str(payload.get("Error Message") or payload.get("error") or "Unexpected provider response")
        return {"status": "provider_error", "provider": "FMP", "events": [],
                "message": f"FMP did not return calendar events: {detail[:250]}"}
    if not isinstance(payload, list):
        return {"status": "provider_error", "provider": "FMP", "events": [],
                "message": "FMP returned an unsupported calendar response; risk remains unknown."}

    normalized = [_normalize_event(item) for item in payload]
    invalid_count = sum(item is None for item in normalized)
    events = [item for item in normalized if item is not None]
    events.sort(key=lambda item: item["time"])
    partial = invalid_count > 0
    result = {
        "status": "partial_unverified" if partial else "ok",
        "provider": "FMP", "source": "FMP Economic Data Releases Calendar",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "from": start, "to": end, "count": len(events),
        "invalid_event_count": invalid_count, "events": events,
        "message": (
            "FMP returned invalid or incomplete event rows; calendar risk remains unknown."
            if partial else
            "FMP calendar loaded. Verify endpoint entitlement and feed coverage before relying on event-risk clearance."
        ),
        "limitations": [
            "Only events returned by FMP are represented; an empty response is not proof of no market risk.",
            "Any invalid event row makes the feed partial and prevents news-risk clearance.",
        ],
    }
    _CACHE[cache_key] = (time.monotonic(), result)
    return result
