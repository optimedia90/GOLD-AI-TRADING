"""Optional local economic-calendar feed adapter.

Configure ECONOMIC_CALENDAR_JSON to a JSON file containing an events array.
Each event: {time: ISO-8601 with timezone, currency: USD, impact: high|medium|low, title: ...}
No network calls or assumed calendar data are used.
"""
from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def assess_news_risk(as_of: str | None, window_minutes: int = 30) -> dict[str, Any]:
    path_value = os.getenv("ECONOMIC_CALENDAR_JSON", "").strip()
    if not path_value:
        return {"status": "unavailable", "risk": "unknown",
                "reason": "ECONOMIC_CALENDAR_JSON is not configured; no calendar source is connected."}
    try:
        stamp = datetime.fromisoformat(str(as_of).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("as_of timestamp must include timezone")
        stamp = stamp.astimezone(timezone.utc)
        payload = json.loads(Path(path_value).expanduser().read_text(encoding="utf-8"))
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
