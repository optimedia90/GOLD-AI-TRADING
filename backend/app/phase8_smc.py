"""Phase 8 Smart Money Concepts analysis.

Deterministic, candle-based context only. These are heuristic technical zones,
not evidence of institutional orders and never broker execution instructions.
"""
from __future__ import annotations

from typing import Any

from app.signals import (
    detect_market_structure,
    detect_support_resistance_and_liquidity,
    detect_order_blocks_and_fvg,
    detect_premium_discount,
)


def _structure_layers(candles: list[dict[str, Any]]) -> dict[str, Any]:
    """Expose external (wider) and internal (shorter) swing structure separately."""
    if len(candles) < 12:
        return {
            "status": "insufficient_data",
            "external": {"status": "insufficient_data"},
            "internal": {"status": "insufficient_data"},
            "trend_shift": "unknown",
        }
    external = detect_market_structure(candles, swing_length=3)
    internal = detect_market_structure(candles, swing_length=1)
    shift = "none"
    if external.get("trend") in {"bullish", "bearish"} and internal.get("trend") in {"bullish", "bearish"}:
        if external["trend"] != internal["trend"]:
            shift = "potential_bearish_shift" if internal["trend"] == "bearish" else "potential_bullish_shift"
    elif internal.get("choch"):
        shift = f"potential_{internal['choch']['direction']}_shift"
    return {
        "status": "ok",
        "external": external,
        "internal": internal,
        "trend_shift": shift,
        "definitions": {
            "external": "Confirmed pivots using a 3-candle left/right swing window.",
            "internal": "Faster confirmed pivots using a 1-candle left/right swing window.",
            "bos": "Completed close beyond the latest confirmed swing; validation metadata is included.",
            "choch": "Break against the prior inferred structure trend; heuristic, not predictive.",
        },
    }


def _liquidity_map(
    candles: list[dict[str, Any]], liquidity: dict[str, Any], structure: dict[str, Any]
) -> dict[str, Any]:
    close = float(candles[-1]["close"]) if candles else None
    equal_highs = liquidity.get("equal_highs", [])
    equal_lows = liquidity.get("equal_lows", [])
    swing_highs = structure.get("swing_highs", [])
    swing_lows = structure.get("swing_lows", [])
    buy_side = sorted(
        [{"price": float(item["level"]), "source": "equal_highs", "touches": item.get("touches", 2)}
         for item in equal_highs] +
        [{"price": float(item["price"]), "source": "swing_high"}
         for item in swing_highs],
        key=lambda item: item["price"],
    )
    sell_side = sorted(
        [{"price": float(item["level"]), "source": "equal_lows", "touches": item.get("touches", 2)}
         for item in equal_lows] +
        [{"price": float(item["price"]), "source": "swing_low"}
         for item in swing_lows],
        key=lambda item: item["price"],
    )
    buy_targets = [item for item in buy_side if close is not None and item["price"] > close]
    sell_targets = [item for item in sell_side if close is not None and item["price"] < close]
    sweep = liquidity.get("liquidity_sweep")
    inducement = None
    if isinstance(sweep, dict):
        inducement = {
            "status": "candidate",
            "swept_side": sweep.get("type"),
            "level": sweep.get("level"),
            "basis": "A confirmed/weak sweep of a prior swing or equal-high/low pool; inducement is interpretive, not directly observable.",
        }
    return {
        "status": liquidity.get("status", "unavailable"),
        "equal_highs": equal_highs,
        "equal_lows": equal_lows,
        "buy_side_liquidity": buy_side[-10:],
        "sell_side_liquidity": sell_side[-10:],
        "liquidity_sweep": sweep,
        "sweep_validation": liquidity.get("sweep_validation"),
        "inducement_candidate": inducement,
        "liquidity_targets": {
            "above_price": buy_targets[:5],
            "below_price": list(reversed(sell_targets[-5:])),
        },
        "method": "Targets are nearest known confirmed swing/equal-pool levels; they are not guaranteed to be reached.",
    }


def _zones(
    candles: list[dict[str, Any]], zones: dict[str, Any]
) -> dict[str, Any]:
    close = float(candles[-1]["close"]) if candles else None
    def enrich(items: list[dict[str, Any]], direction: str, kind: str) -> list[dict[str, Any]]:
        result = []
        for item in items:
            low, high = float(item["low"]), float(item["high"])
            result.append({
                **item,
                "direction": direction,
                "kind": kind,
                "size": round(high - low, 5),
                "midpoint": round((high + low) / 2, 5),
                "distance_from_close": round(abs(close - (high + low) / 2), 5) if close is not None else None,
                "validity": "invalidated" if item.get("invalidated") else "mitigated" if item.get("mitigated") else "partially_mitigated" if item.get("partially_mitigated") else "fresh",
            })
        return result
    return {
        "status": zones.get("status", "unavailable"),
        "order_blocks": {
            "bullish": enrich(zones.get("bullish_order_blocks", []), "bullish", "order_block"),
            "bearish": enrich(zones.get("bearish_order_blocks", []), "bearish", "order_block"),
        },
        "fair_value_gaps": {
            "bullish": enrich(zones.get("bullish_fvgs", []), "bullish", "fvg"),
            "bearish": enrich(zones.get("bearish_fvgs", []), "bearish", "fvg"),
        },
        "definitions": {
            "order_block": "Displacement-backed opposing candle candidate; heuristic zone, not verified resting orders.",
            "fresh": "No post-creation overlap detected in the analyzed candle window.",
            "mitigation": "Penetration into the zone; percent and first retest are reported.",
            "invalidation": "A completed candle close beyond the far zone boundary.",
            "fvg": "Three-candle non-overlap gap; size, partial/full fill and invalidation are reported.",
        },
    }


def _kill_zone(session_context: dict[str, Any]) -> dict[str, Any]:
    session = session_context.get("session", "unknown")
    active = session_context.get("active_sessions", [])
    hour = session_context.get("utc_hour")
    windows = {
        "Asia": "00:00-03:00 UTC (approximate)",
        "London": "07:00-10:00 UTC (approximate)",
        "New York": "12:00-15:00 UTC (approximate)",
    }
    labels = []
    if isinstance(hour, int):
        if 0 <= hour < 3:
            labels.append("Asia")
        if 7 <= hour < 10:
            labels.append("London")
        if 12 <= hour < 15:
            labels.append("New York")
    return {
        "status": session_context.get("status", "unavailable"),
        "active_sessions": active,
        "primary_session": session,
        "kill_zone_candidates": labels,
        "reference_windows_utc": windows,
        "utc_hour": hour,
        "note": "Approximate UTC reference windows, not exact exchange-defined kill zones. DST shifts local session relationships; session presence is context, not a trade trigger.",
    }


def build_smc_analysis(
    candles: list[dict[str, Any]],
    *,
    multi_timeframe: dict[str, Any] | None = None,
    session_context: dict[str, Any] | None = None,
    lookback: int = 100,
) -> dict[str, Any]:
    """Build complete SMC context from completed candles only."""
    if lookback < 10:
        raise ValueError("lookback must be at least 10")
    completed = candles[-lookback:]
    if len(completed) < 12:
        return {
            "status": "insufficient_data",
            "market_structure": _structure_layers(completed),
            "liquidity": {"status": "insufficient_data"},
            "order_blocks": {"status": "insufficient_data"},
            "fair_value_gaps": {"status": "insufficient_data"},
            "premium_discount": {"status": "insufficient_data"},
            "session_liquidity": _kill_zone(session_context or {}),
            "multi_timeframe_alignment": multi_timeframe or {"status": "unavailable"},
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }
    external = detect_market_structure(completed, swing_length=3)
    liquidity_raw = detect_support_resistance_and_liquidity(completed)
    zones_raw = detect_order_blocks_and_fvg(completed, lookback=lookback)
    pd = detect_premium_discount(completed, lookback=lookback)
    structure = _structure_layers(completed)
    liquidity = _liquidity_map(completed, liquidity_raw, external)
    zones = _zones(completed, zones_raw)
    alignment = multi_timeframe or {"status": "unavailable"}
    higher = alignment.get("higher_timeframe_bias", "unknown")
    lower = alignment.get("lower_timeframe_bias", "unknown")
    return {
        "status": "ok",
        "market_structure": structure,
        "liquidity": liquidity,
        "order_blocks": zones["order_blocks"],
        "fair_value_gaps": zones["fair_value_gaps"],
        "zones_methodology": zones["definitions"],
        "premium_discount": {
            **pd,
            "dealing_range": {
                "high": pd.get("range_high"),
                "low": pd.get("range_low"),
                "equilibrium": pd.get("equilibrium"),
            },
        },
        "session_liquidity": _kill_zone(session_context or {}),
        "multi_timeframe_alignment": {
            **alignment,
            "status": alignment.get("status", "unavailable"),
            "aligned": alignment.get("alignment") == "aligned",
            "higher_lower_conflict": higher in {"bullish", "bearish"} and lower in {"bullish", "bearish"} and higher != lower,
        },
        "quality_note": "SMC features are rule-based chart interpretations. No institutional order-flow data is available.",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
