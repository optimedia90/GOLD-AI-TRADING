"""Central rule-based decision gate shared by Gold and BTC signal routes."""
from __future__ import annotations

import math
from typing import Any


def _valid_price(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and number > 0


def _score_margin_valid(scores: Any, candidate: str, opposing: str) -> bool:
    if not isinstance(scores, dict):
        return False
    values = [scores.get(candidate), scores.get(opposing)]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        return False
    own, other = values
    return all(math.isfinite(v) and v >= 0 for v in values) and own >= 5 and own - other >= 2


def _risk_levels_valid(signal: dict[str, Any], direction: str) -> bool:
    entry, stop = signal.get("entry"), signal.get("stop_loss")
    targets = signal.get("take_profits") or []
    if direction not in {"BUY", "SELL"} or not _valid_price(entry) or not _valid_price(stop):
        return False
    if not isinstance(targets, list) or not targets or not isinstance(targets[0], dict):
        return False
    target = targets[0].get("price")
    if not _valid_price(target):
        return False
    entry_value, stop_value, target_value = float(entry), float(stop), float(target)
    risk = entry_value - stop_value if direction == "BUY" else stop_value - entry_value
    reward = target_value - entry_value if direction == "BUY" else entry_value - target_value
    return risk > 0 and reward > 0 and reward / risk >= 1.0


def apply_master_decision(signal: dict[str, Any], multi_timeframe: dict[str, Any],
                          confluence: dict[str, Any], *,
                          skip_news_check: bool = False) -> dict[str, Any]:
    """Approve a setup only when MTF, SMC quality, risk levels and specialist evidence agree."""
    result = dict(signal)
    candidate = str(result.get("direction", "WAIT")).upper()
    opposing = "SELL" if candidate == "BUY" else "BUY"
    scores = confluence.get("scores") or {}
    context = result.get("strategy_context") or {}
    news = context.get("news_risk") or {}
    volatility = context.get("volatility_regime") or {}
    structure = result.get("market_structure") or {}
    liquidity = result.get("support_resistance_liquidity") or {}
    expected_bias = "bullish" if candidate == "BUY" else "bearish"

    timeframe_rows = multi_timeframe.get("timeframes") or {}
    required_timeframes = ("M5", "M15", "H1", "H4")
    timeframe_data_complete = (
        multi_timeframe.get("status") == "ok"
        and all(
            isinstance(timeframe_rows.get(tf), dict)
            and timeframe_rows[tf].get("status") == "ok"
            and timeframe_rows[tf].get("trend") in {"bullish", "bearish", "mixed", "ranging"}
            and bool(timeframe_rows[tf].get("last_completed_candle_time"))
            for tf in required_timeframes
        )
    )
    bos_validation = structure.get("bos_validation") or {}
    sweep_validation = liquidity.get("sweep_validation") or {}
    smc_events_not_weak = (
        bos_validation.get("status") in {"confirmed", "not_present"}
        and sweep_validation.get("status") in {"confirmed", "not_present"}
    )
    checks = {
        "baseline_setup": candidate in {"BUY", "SELL"},
        "timeframe_data_complete": timeframe_data_complete,
        "multi_timeframe_aligned": multi_timeframe.get("alignment") == "aligned",
        "multi_timeframe_direction": candidate in {"BUY", "SELL"} and multi_timeframe.get("higher_timeframe_bias") == expected_bias,
        "confluence_direction": candidate in {"BUY", "SELL"} and confluence.get("direction") == candidate,
        "confluence_score": candidate in {"BUY", "SELL"} and _score_margin_valid(scores, candidate, opposing),
        "smc_events_not_weak": smc_events_not_weak,
        "risk_levels_valid_minimum_1r": _risk_levels_valid(result, candidate),
        "news_feed_verified": skip_news_check or (news.get("status") == "ok" and str(news.get("risk", "")).lower() in {"low", "medium", "moderate", "none"}),
        "volatility_not_extreme": volatility.get("status") == "ok" and str(volatility.get("label", "")).lower() in {"low", "normal", "high"},
    }
    approved = candidate in {"BUY", "SELL"} and all(checks.values())
    direction = candidate if approved else "WAIT"
    result["master_decision"] = {
        "status": "approved" if approved else "blocked" if candidate in {"BUY", "SELL"} else "no_setup",
        "candidate_direction": candidate, "final_direction": direction,
        "checks": checks, "passed": sum(checks.values()), "total": len(checks),
        "rules": {
            "minimum_confluence_score": 5, "minimum_score_margin": 2,
            "require_complete_m5_m15_h1_h4_data": True,
            "require_higher_lower_timeframe_alignment": True,
            "reject_weak_bos_or_liquidity_sweep": True,
            "minimum_tp1_risk_reward": 1.0,
            "block_high_or_critical_news_risk": True, "block_extreme_volatility": True,
        },
        "score_is_probability": False, "broker_execution": False,
        "news_check_skipped": bool(skip_news_check),
    }
    result["direction"] = direction
    if not approved and candidate in {"BUY", "SELL"}:
        failed = [name for name, passed in checks.items() if not passed]
        result.update(status="no_trade",
                      reason="Master controller blocked candidate: " + ", ".join(failed) + ".",
                      entry=None, stop_loss=None, take_profits=[], confidence=0, risk_reward=None)
    return result
