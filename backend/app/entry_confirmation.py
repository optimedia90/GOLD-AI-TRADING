"""Conservative SMC setup confirmation from completed candles; paper-only."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from app.candle_utils import get_completed_candles
from app.signals import (
    analyze_multi_timeframe,
    detect_market_structure,
    detect_order_blocks_and_fvg,
    detect_support_resistance_and_liquidity,
)


def _valid_price(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _normalize_mtf_direction(value: Any) -> str:
    """Convert MTF trend labels into entry directions."""
    normalized = str(value or "").strip().lower()
    return {
        "bullish": "BUY",
        "buy": "BUY",
        "bearish": "SELL",
        "sell": "SELL",
    }.get(normalized, "WAIT")

def _is_current_zone_retest(zone: dict[str, Any], latest_time: Any) -> bool:
    """Accept only a valid zone first touched by the latest completed candle."""
    return bool(
        latest_time is not None
        and zone.get("first_retest_time") == latest_time
        and not zone.get("mitigated", False)
        and not zone.get("invalidated", False)
    )


def _build_mtf_alignment(
    mtf_rows: dict[str, Any],
    required_mtf: tuple[str, ...],
    direction: str,
) -> tuple[list[str], bool, str, bool]:
    """Report MTF consensus independently; keep trade alignment strict."""
    all_available = all(
        (mtf_rows.get(tf) or {}).get("status") == "ok"
        for tf in required_mtf
    )
    biases = {
        tf: _normalize_mtf_direction(
            (mtf_rows.get(tf) or {}).get("trend",
                                          (mtf_rows.get(tf) or {}).get("bias"))
        )
        for tf in required_mtf
    }

    buy_count = sum(bias == "BUY" for bias in biases.values())
    sell_count = sum(bias == "SELL" for bias in biases.values())

    if buy_count > sell_count and buy_count >= 2:
        diagnostic_direction = "BUY"
    elif sell_count > buy_count and sell_count >= 2:
        diagnostic_direction = "SELL"
    else:
        diagnostic_direction = "WAIT"

    aligned_timeframes = (
        [tf for tf in required_mtf if biases[tf] == diagnostic_direction]
        if diagnostic_direction in {"BUY", "SELL"}
        else []
    )

    # Trade eligibility requires an actual BOS and all four TFs matching it.
    mtf_aligned = (
        all_available
        and direction in {"BUY", "SELL"}
        and all(biases[tf] == direction for tf in required_mtf)
    )

    return aligned_timeframes, mtf_aligned, diagnostic_direction, all_available


def build_entry_confirmation(
    candles: list[dict[str, Any]],
    multi_timeframe: dict[str, Any],
    risk_guard: dict[str, Any],
    paper_account: dict[str, Any],
) -> dict[str, Any]:
    """Require confirmed BOS, directional liquidity sweep, fresh zone retest and aligned MTF.

    Prices are historical candle references, not executable quotes. This function
    never creates a paper trade and never submits or manages broker orders.
    """
    broker = {"enabled": False, "orders_enabled": False, "mode": "paper_only"}
    if len(candles) < 40:
        return {
            "status": "insufficient_data", "direction": "WAIT",
            "reason": "At least 40 completed candles are required.",
            "checks": {}, "historical_only": True, "trade_ready": False,
            "broker_execution": broker,
        }

    latest = candles[-1]
    close = _valid_price(latest.get("close"))
    high = _valid_price(latest.get("high"))
    low = _valid_price(latest.get("low"))
    if close is None or high is None or low is None or high < low:
        return {
            "status": "invalid_data", "direction": "WAIT",
            "reason": "Latest completed candle has invalid OHLC values.",
            "checks": {}, "historical_only": True, "trade_ready": False,
            "broker_execution": broker,
        }

    structure = detect_market_structure(candles)
    liquidity = detect_support_resistance_and_liquidity(candles)
    zones = detect_order_blocks_and_fvg(candles)
    bos = structure.get("bos") or {}
    bos_validation = structure.get("bos_validation") or {}
    sweep = liquidity.get("liquidity_sweep") or {}
    sweep_validation = liquidity.get("sweep_validation") or {}

    direction = str(bos.get("direction", "")).upper()
    if direction == "BULLISH":
        direction = "BUY"
    elif direction == "BEARISH":
        direction = "SELL"
    else:
        direction = "WAIT"

    matching_sweep = (
        (direction == "BUY" and sweep.get("type") == "sell_side")
        or (direction == "SELL" and sweep.get("type") == "buy_side")
    )
    retest_candidates: list[dict[str, Any]] = []
    latest_time = latest.get("time")
    if direction in {"BUY", "SELL"}:
        bullish = direction == "BUY"
        for key in (("bullish_order_blocks", "bullish_fvgs") if bullish
                    else ("bearish_order_blocks", "bearish_fvgs")):
            for zone in zones.get(key, []):
                z_low, z_high = _valid_price(zone.get("low")), _valid_price(zone.get("high"))
                if z_low is None or z_high is None or z_high <= z_low:
                    continue
                if not _is_current_zone_retest(zone, latest_time):
                    continue
                touched_now = low <= z_high and high >= z_low
                midpoint = (z_low + z_high) / 2
                close_reclaimed = close >= midpoint if bullish else close <= midpoint
                if touched_now and close_reclaimed:
                    retest_candidates.append({
                        "type": "order_block" if "order_blocks" in key else "fair_value_gap",
                        "low": z_low, "high": z_high,
                        "created_at": zone.get("time"),
                        "first_retest_time": zone.get("first_retest_time"),
                        "mitigation_percent": zone.get("mitigation_percent"),
                    })
    retest = retest_candidates[-1] if retest_candidates else None

    mtf_rows = (multi_timeframe or {}).get("timeframes") or {}
    required_mtf = ("M5", "M15", "H1", "H4")
    (
        aligned_timeframes,
        mtf_aligned,
        mtf_diagnostic_direction,
        all_mtf_available,
    ) = _build_mtf_alignment(mtf_rows, required_mtf, direction)

    account_ok = (paper_account or {}).get("status") == "ok"
    risk_percent = float((paper_account or {}).get("risk_percent", 0.5)) if account_ok else 0.5
    configured_daily_limit = float((paper_account or {}).get("daily_loss_limit_percent", 2.0)) if account_ok else 2.0
    daily_limit = min(configured_daily_limit, 2.0)
    open_positions = int((paper_account or {}).get("open_positions", 0)) if account_ok else 0
    daily_loss = (paper_account or {}).get("daily_loss_percent")
    daily_loss_ok = daily_loss is not None and float(daily_loss) < daily_limit
    risk_policy_ok = 0 < risk_percent <= 0.5
    guard_ok = (risk_guard or {}).get("status") == "ok" and not (risk_guard or {}).get("kill_switch_enabled", True)
    paper_capacity_ok = account_ok and open_positions == 0 and daily_loss_ok and risk_policy_ok
    checks = {
        "confirmed_bos": bos_validation.get("status") == "confirmed",
        "directional_liquidity_sweep": matching_sweep and sweep_validation.get("status") == "confirmed",
        "order_block_or_fvg_retest": retest is not None,
        "multi_timeframe_alignment": mtf_aligned,
        "risk_guard_clear": guard_ok,
        "risk_policy_within_limits": risk_policy_ok,
        "paper_account_ready": paper_capacity_ok,
    }
    eligible = direction in {"BUY", "SELL"} and all(checks.values())

    entry = close if eligible else None
    stop_loss = None
    take_profits: list[float] = []
    risk_distance = None
    if eligible and retest:
        if direction == "BUY":
            stop_loss = min(low, retest["low"])
            risk_distance = entry - stop_loss
        else:
            stop_loss = max(high, retest["high"])
            risk_distance = stop_loss - entry
        if risk_distance <= 0 or not math.isfinite(risk_distance):
            eligible = False
            checks["valid_stop_distance"] = False
        else:
            checks["valid_stop_distance"] = True
            take_profits = [round(entry + risk_distance * multiple * (1 if direction == "BUY" else -1), 5)
                            for multiple in (1, 2, 3)]
            stop_loss = round(stop_loss, 5)
            entry = round(entry, 5)

    reason = (
        "All SMC, retest, multi-timeframe and paper-risk checks passed. Review before manually opening a paper trade."
        if eligible else
        "Setup not confirmed. One or more mandatory SMC, timeframe or paper-risk checks failed; remain on WAIT."
    )
    return {
        "status": "ok",
        "symbol": str(latest.get("symbol", "XAUUSD")),
        "direction": direction if eligible else "WAIT",
        "candidate_direction": direction,
        "reason": reason,
        "checks": checks,
        "evidence": {
            "structure": structure,
            "liquidity": liquidity,
            "retest_zone": retest,
            "aligned_timeframes": aligned_timeframes,
            "mtf_diagnostic_direction": mtf_diagnostic_direction,
            "required_timeframes": list(required_mtf),
        },
        "plan": {
            "entry_reference": entry,
            "stop_loss": stop_loss if eligible else None,
            "take_profits": take_profits if eligible else [],
            "risk_reward_targets": [1, 2, 3] if eligible else [],
            "price_basis": "latest completed candle close; not a live quote or executable price",
        },
        "risk": {
            "paper_account_status": (paper_account or {}).get("status", "not_initialized"),
            "risk_per_trade_percent": risk_percent,
            "max_allowed_risk_per_trade_percent": 0.5,
            "daily_loss_limit_percent": daily_limit,
            "configured_daily_loss_limit_percent": configured_daily_limit,
            "daily_loss_percent": daily_loss,
            "open_positions": open_positions,
            "max_open_positions": 1,
            "risk_budget": round(float((paper_account or {}).get("balance", 0)) * min(risk_percent, 0.5) / 100, 2)
                           if account_ok else None,
            "guard_status": (risk_guard or {}).get("status", "unavailable"),
        },
        "historical_only": True,
        "trade_ready": False,
        "paper_setup_eligible": bool(eligible),
        "paper_trade_created": False,
        "broker_execution": broker,
    }


def analyze_entry_confirmation(
    candles_by_timeframe: dict[str, list[dict[str, Any]]],
    risk_guard: dict[str, Any],
    paper_account: dict[str, Any],
) -> dict[str, Any]:
    """Use only completed candle rows supplied by the caller."""
    timeframes = ("M5", "M15", "H1", "H4")
    completed_by_tf = {
        tf: get_completed_candles(rows, tf)
        for tf, rows in candles_by_timeframe.items()
    }
    primary = completed_by_tf.get("H1", [])
    mtf = analyze_multi_timeframe(candles_by_timeframe, timeframes)
    result = build_entry_confirmation(primary, mtf, risk_guard, paper_account)
    latest_time = primary[-1].get("time") if primary else None
    age_seconds = None
    fresh = False
    try:
        parsed = datetime.fromisoformat(str(latest_time).replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            age_seconds = (datetime.now(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds()
            fresh = 0 <= age_seconds <= 2 * 60 * 60
    except (TypeError, ValueError):
        pass
    result["checks"]["fresh_h1_candle"] = fresh
    if not fresh:
        result["direction"] = "WAIT"
        result["paper_setup_eligible"] = False
        result["plan"] = {
            "entry_reference": None, "stop_loss": None, "take_profits": [],
            "risk_reward_targets": [],
            "price_basis": "latest completed candle close; not a live quote or executable price",
        }
        result["reason"] = "Latest completed H1 candle is stale, future-dated or has no timezone. Wait for fresh completed market data."
    result["data_freshness"] = {
        "status": "fresh" if fresh else "stale_or_invalid",
        "age_seconds": round(age_seconds, 1) if age_seconds is not None else None,
        "max_age_seconds": 7200,
        "basis": "latest completed H1 candle timestamp compared with UTC clock",
    }
    result["timeframe"] = "H1"
    result["completed_candles"] = len(primary)
    result["latest_completed_candle_time"] = latest_time
    return result
