"""Timeframe-aware classification of MT5/Binance candles.

Provider candle arrays may include the active bar at the end. During a market
closure, however, the last returned bar can already be complete. Classify it
by its UTC interval end instead of blindly discarding the final row.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

TIMEFRAME_SECONDS = {
    "M1": 60, "M5": 300, "M15": 900, "M30": 1800,
    "H1": 3600, "H4": 14400, "D1": 86400,
}


def _parse_utc(value: Any) -> datetime | None:
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def get_completed_candles(
    candles: list[dict[str, Any]],
    timeframe: str,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Return all rows except a genuinely active/future final candle.

    A missing or timezone-naive final timestamp fails closed by excluding that
    row. A candle whose interval has already ended remains completed even when
    the market is closed and the quote feed is stale.
    """
    if not candles:
        return []
    seconds = TIMEFRAME_SECONDS.get(str(timeframe).upper())
    if seconds is None:
        return list(candles[:-1]) if len(candles) > 1 else []
    latest_time = _parse_utc(candles[-1].get("time"))
    if latest_time is None:
        return list(candles[:-1]) if len(candles) > 1 else []
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    current = current.astimezone(timezone.utc)
    if latest_time + timedelta(seconds=seconds) > current:
        return list(candles[:-1]) if len(candles) > 1 else []
    return list(candles)


def validate_live_candles(candles: list[dict[str, Any]], timeframe: str,
                          now: datetime | None = None) -> dict[str, Any]:
    """Strict live-only validation; historical callers retain their own clock."""
    import math
    current = now or datetime.now(timezone.utc)
    seconds = TIMEFRAME_SECONDS.get(timeframe)
    if not seconds or not candles or current.tzinfo is None:
        return {"status": "invalid"}
    previous = None
    for row in candles:
        stamp = _parse_utc(row.get("time"))
        try:
            o, h, l, c = (float(row[k]) for k in ("open", "high", "low", "close"))
        except (KeyError, TypeError, ValueError):
            return {"status": "invalid"}
        if (stamp is None or stamp > current or (previous is not None and stamp <= previous)
                or not all(math.isfinite(v) and v > 0 for v in (o,h,l,c))
                or not l <= min(o,c) <= max(o,c) <= h):
            return {"status": "invalid"}
        previous = stamp
    completed = get_completed_candles(candles, timeframe, current)
    if not completed:
        return {"status": "insufficient_data"}
    age = (current - _parse_utc(completed[-1]["time"])).total_seconds()
    return {"status": "fresh" if seconds <= age <= 2*seconds else "stale",
            "age_seconds": age, "max_age_seconds": 2*seconds}
