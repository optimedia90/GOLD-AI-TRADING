"""FXMacroData USD economic calendar adapter.

Uses the provider's public USD calendar endpoint (no API key). The free
calendar may be delayed by 15 minutes; missing, partial, or uncertain data
must never be treated as a clear news window. Normalized partial responses are
also cached briefly to avoid repeatedly hitting the free endpoint; their status
remains partial_unverified and never clears news risk.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FXMACRODATA_CALENDAR_URL = "https://api.fxmacrodata.com/v1/calendar/usd"
_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 900


def _event_time(item: dict[str, Any]) -> datetime:
    value = item.get("announcement_datetime_utc") or item.get("announcement_datetime")
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("calendar event timestamp has no timezone")
    return parsed.astimezone(timezone.utc)


def _normalize_date_only_event(item: Any) -> dict[str, Any] | None:
    """Preserve dated events without inventing an exact release time."""
    if not isinstance(item, dict) or item.get("time_announced") is not False:
        return None
    event_date = item.get("announcement_date")
    title = str(item.get("name") or item.get("name_original") or item.get("release") or "").strip()
    impact = str(item.get("event_importance") or "").strip().lower()
    if not isinstance(event_date, str) or not event_date.strip():
        return None
    try:
        datetime.fromisoformat(event_date)
    except ValueError:
        return None
    if impact not in {"high", "medium", "low"} or not title:
        return None
    return {
        "date": event_date,
        "currency": "USD",
        "impact": impact,
        "title": title[:160],
        "calendar_event_id": item.get("calendar_event_id"),
        "time_announced": False,
        "release_time_status": "not_announced",
        "source": item.get("source"),
        "source_url": item.get("source_url"),
    }


def _normalize_event(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    try:
        # Only an explicit Boolean true permits an exact-time event.
        if item.get("time_announced") is not True:
            return None
        event_time = _event_time(item)
        impact = str(item.get("event_importance") or "").strip().lower()
        title = str(item.get("name") or item.get("name_original") or item.get("release") or "").strip()
        if impact not in {"high", "medium", "low"} or not title:
            return None
    except (TypeError, ValueError, OSError, OverflowError):
        return None
    return {
        "time": event_time.isoformat(),
        "currency": "USD",
        "impact": impact,
        "title": title[:160],
        "actual": (item.get("values") or {}).get("actual") if isinstance(item.get("values"), dict) else None,
        "forecast": None,
        "previous": (item.get("values") or {}).get("previous") if isinstance(item.get("values"), dict) else None,
        "calendar_event_id": item.get("calendar_event_id"),
        "time_announced": True,
    }


def list_fxmacrodata_calendar_events(
    days_ahead: int = 7, now: datetime | None = None
) -> dict[str, Any]:
    if not isinstance(days_ahead, int) or not 1 <= days_ahead <= 7:
        return {
            "status": "invalid_request", "provider": "FXMacroData", "events": [],
            "message": "days_ahead must be between 1 and 7.",
        }
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        return {
            "status": "invalid_request", "provider": "FXMacroData", "events": [],
            "message": "now must be timezone-aware.",
        }
    current = current.astimezone(timezone.utc)
    cached = _CACHE.get(days_ahead)
    if cached and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
        return {**cached[1], "cache": "hit"}

    # Use the documented USD-specific route and its inclusive date-window contract.
    params = urlencode({
        "start_date": current.date().isoformat(),
        "end_date": (current + timedelta(days=days_ahead)).date().isoformat(),
        "limit": 500,
    })
    request = Request(
        f"{FXMACRODATA_CALENDAR_URL}?{params}",
        headers={"Accept": "application/json", "User-Agent": "GoldAITrading/1.0"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        status = "unauthorized" if exc.code == 401 else (
            "rate_limited" if exc.code == 429 else "provider_error"
        )
        return {
            "status": status, "provider": "FXMacroData", "http_status": exc.code,
            "events": [],
            "message": f"FXMacroData calendar request failed (HTTP {exc.code}); news risk remains unknown.",
        }
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {
            "status": "provider_error", "provider": "FXMacroData", "events": [],
            "message": f"FXMacroData calendar unavailable ({type(exc).__name__}); news risk remains unknown.",
        }

    if not isinstance(payload, dict):
        return {
            "status": "provider_error", "provider": "FXMacroData", "events": [],
            "message": "FXMacroData returned an unsupported calendar response; news risk remains unknown.",
        }
    rows = payload.get("data")
    if not isinstance(rows, list):
        rows = payload.get("events")
    if not isinstance(rows, list):
        return {
            "status": "provider_error", "provider": "FXMacroData", "events": [],
            "message": "FXMacroData calendar response did not contain a data/events array; news risk remains unknown.",
        }

    events = []
    date_only_events = []
    invalid_count = 0
    for row in rows:
        timed_event = _normalize_event(row)
        if timed_event is not None:
            events.append(timed_event)
            continue
        date_only_event = _normalize_date_only_event(row)
        if date_only_event is not None:
            date_only_events.append(date_only_event)
            continue
        invalid_count += 1
    events.sort(key=lambda item: item["time"])
    date_only_events.sort(key=lambda item: (item["date"], item["title"]))
    date_only_count = len(date_only_events)
    quality = payload.get("data_quality") if isinstance(payload.get("data_quality"), dict) else {}
    known_gap = quality.get("known_source_gap") is True
    monitoring_incomplete = quality.get("source_monitoring_complete") is not True
    quality_unverified = (
        quality.get("known_source_gap") is not False
        or quality.get("source_monitoring_complete") is not True
    )
    pagination_incomplete = payload.get("has_more") is True
    total_rows = payload.get("total_rows")
    row_count_mismatch = (
        isinstance(total_rows, int) and total_rows != len(rows)
        and not pagination_incomplete
    )
    partial = invalid_count > 0 or date_only_count > 0 or known_gap or monitoring_incomplete or quality_unverified or pagination_incomplete or row_count_mismatch
    status = "partial_unverified" if partial else "ok"
    result = {
        "status": status,
        "provider": "FXMacroData",
        "source": "FXMacroData public USD release calendar",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "from": current.isoformat(),
        "to": (current + timedelta(days=days_ahead)).isoformat(),
        "count": len(events),
        "invalid_event_count": invalid_count,
        "date_only_event_count": date_only_count,
        "date_only_events": date_only_events,
        "returned_row_count": len(rows),
        "row_count_mismatch": row_count_mismatch,
        "data_quality": quality,
        "has_more": pagination_incomplete,
        "total_rows": total_rows if isinstance(total_rows, int) else None,
        "events": events,
        "message": (
            "FXMacroData calendar has incomplete, paginated, or uncertain rows; news risk remains unknown."
            if partial else
            "FXMacroData USD calendar loaded. Free access may be delayed by 15 minutes; verify source coverage."
        ),
        "limitations": [
            "Free endpoint returns USD calendar rows only and may delay data by 15 minutes.",
            "Exact-time events require an explicit time_announced=true flag.",
            "Date-only events are retained separately and never assigned a release time.",
            "An empty response is not proof of no market risk.",
        ],
    }
    # Cache partial responses too: they remain fail-closed but prevent an
    # autonomous 15-second strategy loop from exhausting the free API quota.
    _CACHE[days_ahead] = (time.monotonic(), result)
    return result
