"""Indicative, timezone-aware global spot-FX session context.

These are common session windows, not broker-specific XAUUSD trading hours.
Broker holidays, maintenance breaks and symbol trade sessions must be checked
separately before making trading decisions.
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
    """Return indicative global FX session context using DST-aware time zones."""
    current_utc = now or datetime.now(timezone.utc)

    if current_utc.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    current_utc = current_utc.astimezone(timezone.utc)

    ny_now = current_utc.astimezone(_NEW_YORK)
    ny_clock = ny_now.timetz().replace(tzinfo=None)

    # Common global spot-FX weekly schedule, not broker-specific XAUUSD hours.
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

    # Count distinct trading regions, not individual sessions.
    active_regions: list[str] = []
    if asia_active:
        active_regions.append("Asia")
    if london_active:
        active_regions.append("London")
    if new_york_active:
        active_regions.append("New York")

    if not market_open:
        session = "Market Closed"
        session_state = "closed"
    elif len(active_regions) > 1:
        session_state = "overlap"
        if asia_active and london_active and new_york_active:
            session = "Asia / London / New York Overlap"
        elif london_active and new_york_active:
            session = "London / New York Overlap"
        elif asia_active and london_active:
            session = "Asia / London Overlap"
        else:
            session = "Asia / New York Overlap"
    elif active_regions:
        session = active_regions[0]
        session_state = "active"
    else:
        session = "Rollover / Session Transition"
        session_state = "transition"

    return {
        "status": "open" if market_open else "closed",
        "market_status_label": (
            "Indicative FX market open"
            if market_open
            else "Indicative FX market closed"
        ),
        "session_state": session_state,
        "session": session,
        "active_sessions": active,
        "active_regions": active_regions,
        "as_of_utc": current_utc.isoformat(),
        "new_york_time": ny_now.isoformat(),
        "local_session_times": local_times,
        "timezone_basis": "IANA time zones with daylight-saving transitions",
        "session_is_indicative": True,
        "broker_symbol_hours_verified": False,
        "session_confirms_xauusd_tradability": False,
        "limitations": [
            "Indicative spot-FX session windows, not broker-specific XAUUSD trading hours.",
            "Public holidays, broker maintenance breaks and symbol-specific trade sessions are not included.",
            "An open global FX session does not guarantee a fresh or tradable XAUUSD quote.",
        ],
        "source": "Calculated locally; no external calendar provider",
    }
