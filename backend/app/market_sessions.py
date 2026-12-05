"""Indicative, timezone-aware global spot-FX session context.

These are commonly used session windows, not broker-specific XAUUSD trading
hours. Broker holidays, maintenance breaks and symbol trade sessions must be
checked separately before making trading decisions.
"""
from __future__ import annotations

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from typing import Any

_SESSION_WINDOWS = (
    ("Sydney", "Australia/Sydney", time(8, 0), time(17, 0)),
    ("Tokyo", "Asia/Tokyo", time(9, 0), time(18, 0)),
    ("London", "Europe/London", time(8, 0), time(17, 0)),
    ("New York", "America/New_York", time(8, 0), time(17, 0)),
)
_NEW_YORK = ZoneInfo("America/New_York")


def _active_on_weekday(local: datetime, start: time, end: time) -> bool:
    if local.weekday() >= 5:
        return False
    current = local.timetz().replace(tzinfo=None)
    return start <= current < end


def get_market_session(now: datetime | None = None) -> dict[str, Any]:
    """Return current session/overlap using DST-aware IANA time zones."""
    current_utc = now or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    current_utc = current_utc.astimezone(timezone.utc)
    ny_now = current_utc.astimezone(_NEW_YORK)
    ny_clock = ny_now.timetz().replace(tzinfo=None)
    market_open = not (
        ny_now.weekday() == 5
        or (ny_now.weekday() == 4 and ny_clock >= time(17, 0))
        or (ny_now.weekday() == 6 and ny_clock < time(17, 0))
    )

    active: list[str] = []
    local_times: dict[str, str] = {}
    for name, zone_name, start, end in _SESSION_WINDOWS:
        local = current_utc.astimezone(ZoneInfo(zone_name))
        local_times[name] = local.isoformat()
        if market_open and _active_on_weekday(local, start, end):
            active.append(name)

    asia_active = any(name in active for name in ("Sydney", "Tokyo"))
    london_active = "London" in active
    new_york_active = "New York" in active

    if not market_open:
        session = "Market Closed"
    elif london_active and new_york_active:
        session = "London / New York Overlap"
    elif asia_active and london_active:
        session = "Asia / London Overlap"
    elif asia_active and new_york_active:
        session = "Asia / New York Overlap"
    elif london_active:
        session = "London"
    elif new_york_active:
        session = "New York"
    elif asia_active:
        session = "Asia"
    else:
        session = "Rollover / Session Transition"

    return {
        "status": "open" if market_open else "closed",
        "market_status_label": "FX market open" if market_open else "FX market closed",
        "session_state": "closed" if not market_open else ("overlap" if len(active) > 1 else "active"),
        "session": session,
        "active_sessions": active,
        "as_of_utc": current_utc.isoformat(),
        "new_york_time": ny_now.isoformat(),
        "local_session_times": local_times,
        "timezone_basis": "IANA time zones with daylight-saving transitions",
        "limitations": [
            "Indicative spot-FX session windows, not broker-specific XAUUSD trading hours.",
            "Public holidays, broker maintenance breaks and symbol-specific trade sessions are not included.",
        ],
        "source": "Calculated locally; no external calendar provider",
    }
