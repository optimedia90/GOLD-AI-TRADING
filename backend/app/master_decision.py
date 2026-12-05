"""Central rule-based decision gate shared by Gold and BTC signal routes."""
from __future__ import annotations
from typing import Any


def apply_master_decision(signal: dict[str, Any], multi_timeframe: dict[str, Any],
                          confluence: dict[str, Any]) -> dict[str, Any]:
    """Approve a baseline setup only when timeframe and specialist evidence agree."""
    result = dict(signal)
    candidate = str(result.get("direction", "WAIT")).upper()
    opposing = "SELL" if candidate == "BUY" else "BUY"
    scores = confluence.get("scores") or {}
    context = result.get("strategy_context") or {}
    news = context.get("news_risk") or {}
    volatility = context.get("volatility_regime") or {}
    expected_bias = "bullish" if candidate == "BUY" else "bearish"
    checks = {
        "baseline_setup": candidate in {"BUY", "SELL"},
        "multi_timeframe_aligned": multi_timeframe.get("alignment") == "aligned",
        "multi_timeframe_direction": candidate in {"BUY", "SELL"} and multi_timeframe.get("higher_timeframe_bias") == expected_bias,
        "confluence_direction": candidate in {"BUY", "SELL"} and confluence.get("direction") == candidate,
        "confluence_score": candidate in {"BUY", "SELL"} and int(scores.get(candidate, 0)) >= 5 and int(scores.get(candidate, 0)) - int(scores.get(opposing, 0)) >= 2,
        "news_feed_verified": news.get("status") == "ok" and str(news.get("risk", "")).lower() not in {"unknown", "high", "critical"},
        "volatility_not_extreme": not (volatility.get("status") == "ok" and str(volatility.get("label", "")).lower() == "extreme"),
    }
    approved = candidate in {"BUY", "SELL"} and all(checks.values())
    direction = candidate if approved else "WAIT"
    result["master_decision"] = {
        "status": "approved" if approved else "blocked" if candidate in {"BUY", "SELL"} else "no_setup",
        "candidate_direction": candidate, "final_direction": direction,
        "checks": checks, "passed": sum(checks.values()), "total": len(checks),
        "rules": {"minimum_confluence_score": 5, "minimum_score_margin": 2,
                  "require_higher_lower_timeframe_alignment": True,
                  "block_high_or_critical_news_risk": True, "block_extreme_volatility": True},
        "score_is_probability": False, "broker_execution": False,
    }
    result["direction"] = direction
    if not approved and candidate in {"BUY", "SELL"}:
        failed = [name for name, passed in checks.items() if not passed]
        result.update(status="no_trade",
                      reason="Master controller blocked candidate: " + ", ".join(failed) + ".",
                      entry=None, stop_loss=None, take_profits=[], confidence=0, risk_reward=None)
    return result
