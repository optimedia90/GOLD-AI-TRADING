"""Fail-closed economic calendar adapters for FXMacroData, FMP and local JSON.

Select a provider with ECONOMIC_CALENDAR_PROVIDER. Missing, stale, restricted,
or incomplete data never clears news risk.
"""
from __future__ import annotations
import json
import os

from app.fmp_calendar import list_fmp_calendar_events
from app.fxmacrodata_calendar import list_fxmacrodata_calendar_events
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def assess_news_risk(as_of: str | None, window_minutes: int = 30) -> dict[str, Any]:
    provider = os.getenv("ECONOMIC_CALENDAR_PROVIDER", "local").strip().lower()
    if provider in {"fmp", "fxmacrodata"}:
        try:
            stamp = datetime.fromisoformat(str(as_of).replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("as_of timestamp must include timezone")
            calendar = (
                list_fmp_calendar_events(days_ahead=1)
                if provider == "fmp"
                else list_fxmacrodata_calendar_events(days_ahead=1)
            )
            if calendar.get("status") != "ok":
                # Incomplete feeds cannot clear risk, but preserve observable nearby
                # timed events and date-only events for conservative operator review.
                window_start = stamp.astimezone(timezone.utc) - timedelta(minutes=window_minutes)
                window_end = stamp.astimezone(timezone.utc) + timedelta(minutes=window_minutes)
                relevant_timed = []
                for event in calendar.get("events", []):
                    if not isinstance(event, dict) or str(event.get("currency", "")).upper() != "USD":
                        continue
                    try:
                        event_time = datetime.fromisoformat(str(event.get("time", "")).replace("Z", "+00:00"))
                        if event_time.tzinfo is None:
                            continue
                        event_time = event_time.astimezone(timezone.utc)
                    except (TypeError, ValueError):
                        continue
                    minutes = (event_time - stamp.astimezone(timezone.utc)).total_seconds() / 60
                    if abs(minutes) <= window_minutes:
                        relevant_timed.append({**event, "minutes_from_candle": round(minutes, 1)})

                relevant_date_only = []
                for event in calendar.get("date_only_events", []):
                    if not isinstance(event, dict) or str(event.get("currency", "")).upper() != "USD":
                        continue
                    try:
                        event_date = datetime.fromisoformat(str(event.get("date", ""))).date()
                    except (TypeError, ValueError):
                        continue
                    # A date-only event is relevant when its calendar date overlaps
                    # the assessment window. Never synthesize a timestamp for it.
                    if window_start.date() <= event_date <= window_end.date():
                        relevant_date_only.append({
                            "date": event_date.isoformat(),
                            "currency": "USD",
                            "impact": str(event.get("impact", "")).lower(),
                            "title": str(event.get("title", "USD date-only event"))[:160],
                            "time_announced": False,
                            "release_time_status": "not_announced",
                        })

                observed = relevant_timed + relevant_date_only
                observed_risk = (
                    "high" if any(str(item.get("impact", "")).lower() == "high" for item in observed)
                    else "medium" if any(str(item.get("impact", "")).lower() == "medium" for item in observed)
                    else "low" if any(str(item.get("impact", "")).lower() == "low" for item in observed)
                    else "unknown"
                )
                return {
                    "status": calendar.get("status", "unavailable"),
                    "risk": "unknown",
                    "observed_risk": observed_risk,
                    "events": sorted(relevant_timed, key=lambda item: abs(item["minutes_from_candle"]))[:20],
                    "date_only_events": relevant_date_only[:20],
                    "window_minutes": window_minutes,
                    "reason": calendar.get("message", "Economic calendar unavailable; risk remains unknown."),
                    "provider": calendar.get("provider", provider.upper()),
                }
            if not calendar.get("events"):
                return {"status": "empty_unverified", "risk": "unknown",
                        "reason": f"{calendar.get('provider', provider.upper())} returned no calendar events; completeness cannot be verified, so event risk remains unknown.",
                        "provider": calendar.get("provider", provider.upper())}
            relevant = []
            for event in calendar.get("events", []):
                if event.get("currency") != "USD":
                    continue
                event_time = datetime.fromisoformat(event["time"].replace("Z", "+00:00"))
                minutes = (event_time.astimezone(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds() / 60
                if abs(minutes) <= window_minutes:
                    relevant.append({**event, "minutes_from_candle": round(minutes, 1)})
            relevant.sort(key=lambda item: abs(item["minutes_from_candle"]))
            risk = "high" if any(e["impact"] == "high" for e in relevant) else (
                "medium" if any(e["impact"] == "medium" for e in relevant) else
                "low" if relevant else "none")
            return {"status": "ok", "risk": risk, "provider": calendar.get("provider", provider.upper()),
                    "window_minutes": window_minutes, "events": relevant[:20],
                    "note": "USD events only. The free FXMacroData feed may be delayed by 15 minutes; an empty response does not prove event-free conditions."}
        except (TypeError, ValueError, KeyError) as exc:
            return {"status": "error", "risk": "unknown",
                    "reason": f"{provider.upper()} calendar assessment failed: {exc}",
                    "provider": provider.upper()}
    path_value = os.getenv("ECONOMIC_CALENDAR_JSON", "").strip()
    if not path_value:
        return {"status": "unavailable", "risk": "unknown",
                "reason": "ECONOMIC_CALENDAR_JSON is not configured; no calendar source is connected."}
    try:
        stamp = datetime.fromisoformat(str(as_of).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("as_of timestamp must include timezone")
        stamp = stamp.astimezone(timezone.utc)
        calendar_path = Path(path_value).expanduser()
        file_stat = calendar_path.stat()
        max_age_hours = float(os.getenv("ECONOMIC_CALENDAR_MAX_AGE_HOURS", "24"))
        if max_age_hours <= 0:
            raise ValueError("ECONOMIC_CALENDAR_MAX_AGE_HOURS must be positive")
        file_age_seconds = max(0.0, datetime.now(timezone.utc).timestamp() - file_stat.st_mtime)
        if file_age_seconds > max_age_hours * 3600:
            return {
                "status": "stale", "risk": "unknown",
                "reason": "Economic calendar file is stale; event risk cannot be cleared.",
                "file_age_seconds": round(file_age_seconds, 1),
                "max_age_hours": max_age_hours,
            }
        payload = json.loads(calendar_path.read_text(encoding="utf-8"))
        events = payload.get("events", []) if isinstance(payload, dict) else None
        if not isinstance(events, list):
            raise ValueError("calendar JSON must contain an events array")
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return {"status": "error", "risk": "unknown", "reason": f"Calendar feed unavailable or invalid: {exc}"}

    relevant = []
    for event in events:
        if not isinstance(event, dict) or str(event.get("currency", "")).upper() != "USD":
            continue
        impact = str(event.get("impact", "")).lower()
        if impact not in {"high", "medium", "low"}:
            continue
        try:
            event_time = datetime.fromisoformat(str(event.get("time", "")).replace("Z", "+00:00"))
            if event_time.tzinfo is None:
                continue
            minutes = (event_time.astimezone(timezone.utc) - stamp).total_seconds() / 60
        except (TypeError, ValueError):
            continue
        if abs(minutes) <= window_minutes:
            relevant.append({
                "time": event_time.astimezone(timezone.utc).isoformat(),
                "minutes_from_candle": round(minutes, 1),
                "impact": impact, "title": str(event.get("title", "USD event"))[:160],
                "currency": "USD",
            })
    relevant.sort(key=lambda item: abs(item["minutes_from_candle"]))
    highest = "high" if any(item["impact"] == "high" for item in relevant) else (
        "medium" if any(item["impact"] == "medium" for item in relevant) else
        "low" if relevant else "none"
    )
    return {
        "status": "ok", "risk": highest, "window_minutes": window_minutes,
        "events": relevant[:20], "source": "configured local JSON calendar file",
        "note": "Only USD events are included for XAUUSD; feed completeness and timestamps must be verified by the operator.",
    }


def list_calendar_events(days_ahead: int = 7, now: datetime | None = None) -> dict[str, Any]:
    """Return events from the explicitly selected provider."""
    provider = os.getenv("ECONOMIC_CALENDAR_PROVIDER", "local").strip().lower()
    if provider == "fmp":
        return list_fmp_calendar_events(days_ahead=days_ahead, now=now)
    if provider == "fxmacrodata":
        return list_fxmacrodata_calendar_events(days_ahead=days_ahead, now=now)
    if provider not in {"local", "json"}:
        return {"status": "invalid_provider", "provider": provider, "events": [],
                "message": "Unsupported ECONOMIC_CALENDAR_PROVIDER; news risk remains unknown."}
    return _list_local_calendar_events(days_ahead=days_ahead, now=now)


def _list_local_calendar_events(days_ahead: int = 7, now: datetime | None = None) -> dict[str, Any]:
    """List operator-supplied calendar events without inventing or fetching data."""
    if not isinstance(days_ahead, int) or days_ahead < 1 or days_ahead > 30:
        return {"status": "invalid_request", "message": "days_ahead must be between 1 and 30.", "events": []}
    path_value = os.getenv("ECONOMIC_CALENDAR_JSON", "").strip()
    if not path_value:
        return {
            "status": "not_configured", "provider": None, "events": [],
            "message": "ECONOMIC_CALENDAR_JSON is not configured; no verified calendar is available.",
        }

    try:
        path = Path(path_value).expanduser()
        stat = path.stat()
        payload = json.loads(path.read_text(encoding="utf-8"))
        events = payload.get("events", []) if isinstance(payload, dict) else None
        if not isinstance(events, list):
            raise ValueError("calendar JSON must contain an events array")
        max_age_hours = float(os.getenv("ECONOMIC_CALENDAR_MAX_AGE_HOURS", "24"))
        if max_age_hours <= 0:
            raise ValueError("ECONOMIC_CALENDAR_MAX_AGE_HOURS must be positive")
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return {
            "status": "error", "provider": "local JSON file", "events": [],
            "message": f"Calendar feed unavailable or invalid: {exc}",
        }

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        return {"status": "invalid_request", "provider": "local JSON file", "events": [],
                "message": "now must be timezone-aware."}
    current = current.astimezone(timezone.utc)
    start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    end = current + timedelta(days=days_ahead)
    valid: list[dict[str, Any]] = []
    invalid_count = 0
    for event in events:
        if not isinstance(event, dict):
            invalid_count += 1
            continue
        try:
            event_time = datetime.fromisoformat(str(event.get("time", "")).replace("Z", "+00:00"))
            if event_time.tzinfo is None:
                raise ValueError("timezone required")
            event_time = event_time.astimezone(timezone.utc)
            currency = str(event.get("currency", "")).upper()
            impact = str(event.get("impact", "")).lower()
            title = str(event.get("title", "")).strip()
            if len(currency) != 3 or impact not in {"high", "medium", "low"} or not title:
                raise ValueError("currency, impact or title is invalid")
        except (TypeError, ValueError):
            invalid_count += 1
            continue
        if start <= event_time <= end:
            valid.append({
                "time": event_time.isoformat(), "currency": currency, "impact": impact,
                "title": title[:160], "actual": event.get("actual"),
                "forecast": event.get("forecast"), "previous": event.get("previous"),
            })

    valid.sort(key=lambda item: item["time"])
    age_seconds = max(0.0, current.timestamp() - stat.st_mtime)
    stale = age_seconds > max_age_hours * 3600
    return {
        "status": "stale" if stale else "ok",
        "provider": "operator-supplied local JSON file",
        "file_modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        "file_age_seconds": round(age_seconds, 1),
        "max_age_hours": max_age_hours,
        "days_ahead": days_ahead,
        "count": len(valid),
        "invalid_event_count": invalid_count,
        "events": valid,
        "message": "Calendar file is stale; verify its update before using event-risk information." if stale else "Calendar file loaded; operator must verify source accuracy and completeness.",
        "limitations": [
            "This is not an automatic provider subscription.",
            "Only events in the configured file are shown; missing events must not be interpreted as event-free.",
        ],
    }
