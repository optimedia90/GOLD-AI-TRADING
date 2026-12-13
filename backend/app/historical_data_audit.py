"""Read-only quality and coverage audit for broker-supplied historical candles."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

TIMEFRAME_SECONDS = {"M5": 300, "M15": 900, "H1": 3600, "H4": 14400, "D1": 86400}


def _parse_utc(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        return None
    return stamp.astimezone(timezone.utc)


def audit_historical_candles(
    market_data: dict[str, Any],
    timeframe: str,
    requested_start: datetime,
    requested_end: datetime,
) -> dict[str, Any]:
    """Describe observed data quality and range edges without fabricating bars.

    Large time gaps are reported, not automatically labelled as missing candles:
    gold market closures, weekends, holidays and broker sessions need context.
    """
    normalized = timeframe.upper()
    interval = TIMEFRAME_SECONDS.get(normalized)
    if interval is None:
        raise ValueError("Unsupported audit timeframe.")
    candles = list(market_data.get("candles") or [])
    parsed: list[tuple[datetime, dict[str, Any]]] = []
    invalid_timestamps = 0
    invalid_ohlc = 0
    duplicate_timestamps = 0
    seen: set[datetime] = set()
    previous: datetime | None = None
    out_of_order = 0

    for candle in candles:
        stamp = _parse_utc(candle.get("time"))
        if stamp is None:
            invalid_timestamps += 1
            continue
        if stamp in seen:
            duplicate_timestamps += 1
        seen.add(stamp)
        if previous is not None and stamp < previous:
            out_of_order += 1
        previous = stamp

        try:
            values = [float(candle[key]) for key in ("open", "high", "low", "close")]
            valid = all(math.isfinite(value) for value in values)
            if valid:
                open_price, high, low, close = values
                valid = (
                    high >= max(open_price, close, low)
                    and low <= min(open_price, close, high)
                    and low > 0
                )
        except (KeyError, TypeError, ValueError):
            valid = False
        if not valid:
            invalid_ohlc += 1
        parsed.append((stamp, candle))

    ordered = sorted(parsed, key=lambda item: item[0])
    gaps: list[dict[str, Any]] = []
    for (left, _), (right, _) in zip(ordered, ordered[1:]):
        seconds = (right - left).total_seconds()
        if seconds > interval * 1.5:
            gaps.append({
                "from": left.isoformat(),
                "to": right.isoformat(),
                "elapsed_hours": round(seconds / 3600, 2),
                "intervals_elapsed": round(seconds / interval, 2),
            })

    first = ordered[0][0] if ordered else None
    last = ordered[-1][0] if ordered else None
    start_utc = requested_start.astimezone(timezone.utc)
    end_utc = requested_end.astimezone(timezone.utc)
    edge_tolerance = interval * 2
    start_edge_observed = bool(first and abs((first - start_utc).total_seconds()) <= edge_tolerance)
    end_edge_observed = bool(last and abs((end_utc - last).total_seconds()) <= edge_tolerance)
    invalid_count = invalid_timestamps + invalid_ohlc + out_of_order + duplicate_timestamps
    if not candles:
        quality_status = "no_data"
    elif invalid_count:
        quality_status = "invalid"
    elif gaps:
        quality_status = "valid_bars_with_unclassified_gaps"
    else:
        quality_status = "valid_no_large_gaps"

    return {
        "status": "audited",
        "symbol": market_data.get("symbol", "XAUUSD"),
        "timeframe": normalized,
        "provider": market_data.get("source", "unknown"),
        "timezone": "UTC",
        "requested_start": start_utc.isoformat(),
        "requested_end": end_utc.isoformat(),
        "requested_range_days": round((end_utc - start_utc).total_seconds() / 86400, 2),
        "first_candle_time": first.isoformat() if first else None,
        "last_candle_time": last.isoformat() if last else None,
        "observed_span_days": round((last - first).total_seconds() / 86400, 2) if first and last else 0,
        "candle_count": len(candles),
        "duplicate_candles_removed_by_loader": int(market_data.get("duplicate_candles_removed", 0) or 0),
        "invalid_timestamp_count": invalid_timestamps,
        "duplicate_timestamp_count_in_response": duplicate_timestamps,
        "out_of_order_count": out_of_order,
        "invalid_ohlc_count": invalid_ohlc,
        "large_gap_count": len(gaps),
        "largest_gaps": sorted(gaps, key=lambda item: item["elapsed_hours"], reverse=True)[:20],
        "range_edges": {
            "start_edge_observed": start_edge_observed,
            "end_edge_observed": end_edge_observed,
            "interpretation": "Edge checks use two candle intervals of tolerance; they do not prove continuous history.",
        },
        "quality_status": quality_status,
        "limitations": [
            "Only candles returned by the connected MT5 broker and terminal are audited.",
            "Large gaps are unclassified and may include weekends, holidays, market closures or broker-session gaps.",
            "No missing candles are filled or synthesized.",
            "A valid OHLC audit does not establish a profitable strategy or guarantee complete historical coverage.",
        ],
        "broker_execution": {
            "enabled": False,
            "orders_enabled": False,
            "mode": "historical_research_only",
        },
    }
