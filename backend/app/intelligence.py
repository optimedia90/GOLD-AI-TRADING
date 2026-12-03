"""Explainable market intelligence built from deterministic signals and recorded outcomes."""
from __future__ import annotations
from collections import defaultdict
from typing import Any

from app.phase3_analysis import (classify_market_regime, build_strategy_confluence, recognize_historical_patterns, detect_false_signal_risk)


def build_intelligence_report(signal: dict[str, Any], history: list[dict[str, Any]], candles: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Explain current rule checks and summarize historical outcomes without predicting."""
    indicators = signal.get("indicators") or {}
    structure = signal.get("market_structure") or {}
    liquidity = signal.get("support_resistance_liquidity") or {}
    zones = signal.get("order_blocks_fvg") or {}
    premium = signal.get("premium_discount") or {}
    context = signal.get("strategy_context") or {}

    direction = signal.get("direction", "WAIT")
    checks = [
        {"name": "ema_trend", "status": "pass" if (
            indicators.get("ema_9") is not None and indicators.get("ema_21") is not None
            and ((direction == "BUY" and indicators["ema_9"] > indicators["ema_21"])
                 or (direction == "SELL" and indicators["ema_9"] < indicators["ema_21"]))
        ) else "not_confirmed", "detail": "EMA 9 / EMA 21 relationship"},
        {"name": "rsi_momentum", "status": "pass" if (
            indicators.get("rsi_14") is not None and
            ((direction == "BUY" and 50 <= indicators["rsi_14"] <= 68)
             or (direction == "SELL" and 32 <= indicators["rsi_14"] <= 50))
        ) else "not_confirmed", "detail": "RSI entry band"},
        {"name": "market_structure", "status": "pass" if structure.get("trend") == (
            "bullish" if direction == "BUY" else "bearish"
        ) and direction in {"BUY", "SELL"} else "mixed_or_unknown",
         "detail": structure.get("trend", "unknown")},
        {"name": "liquidity_sweep", "status": "observed" if liquidity.get("liquidity_sweep") else "not_observed",
         "detail": (liquidity.get("liquidity_sweep") or {}).get("type", "No confirmed sweep")},
        {"name": "unmitigated_zone", "status": "observed" if any(
            isinstance(z, dict) and not z.get("mitigated") and not z.get("invalidated")
            for key in ("bullish_order_blocks", "bearish_order_blocks", "bullish_fvgs", "bearish_fvgs")
            for z in zones.get(key, [])
        ) else "not_observed", "detail": "Fresh or active OB/FVG candidate"},
        {"name": "premium_discount", "status": premium.get("zone", "unknown"),
         "detail": "Dealing-range location"},
        {"name": "trend_strength", "status": context.get("trend_strength", {}).get("label", "unknown"),
         "detail": "ADX context"},
        {"name": "volatility", "status": context.get("volatility_regime", {}).get("label", "unknown"),
         "detail": "ATR regime"},
    ]

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rsi_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in history:
        outcome = item.get("outcome")
        side = item.get("direction")
        if outcome in {"win", "loss"} and side in {"BUY", "SELL"}:
            grouped[side].append(item)
            rsi = (item.get("indicators") or {}).get("rsi_14")
            if isinstance(rsi, (int, float)):
                bucket = "low_<40" if rsi < 40 else "mid_40_60" if rsi <= 60 else "high_>60"
                rsi_groups[f"{side}:{bucket}"].append(item)

    def summary(items: list[dict[str, Any]]) -> dict[str, Any]:
        wins = sum(1 for item in items if item.get("outcome") == "win")
        count = len(items)
        return {"closed_trades": count, "wins": wins, "losses": count - wins,
                "win_rate_percent": round(wins / count * 100, 2) if count else None}

    historical = {side: summary(grouped[side]) for side in ("BUY", "SELL")}
    pattern_diagnostics = []
    for key, items in sorted(rsi_groups.items()):
        side, bucket = key.split(":", 1)
        stats = summary(items)
        pattern_diagnostics.append({
            "direction": side, "rsi_bucket": bucket, **stats,
            "interpretation": "descriptive_only",
            "sample_warning": "Small sample; no conclusion" if stats["closed_trades"] < 20 else "Historical sample only; not predictive",
        })

    closed = sum(item["closed_trades"] for item in historical.values())
    pending = sum(1 for item in history if item.get("outcome") == "pending")
    losses = sum(item["losses"] for item in historical.values())
    candles = candles or []
    regime = classify_market_regime(candles, context)
    confluence = build_strategy_confluence(signal)
    analogues = recognize_historical_patterns(candles, direction=direction) if candles else {
        "status": "insufficient_data", "matches": 0, "minimum_matches": 5,
        "message": "Completed candle history is unavailable."
    }
    false_risk = detect_false_signal_risk(signal, confluence, regime)
    mtf = signal.get("multi_timeframe") or {}
    momentum = {
        "rsi_14": indicators.get("rsi_14"),
        "macd": indicators.get("macd"),
        "macd_signal": indicators.get("macd_signal"),
        "interpretation": "Indicator readings are descriptive; missing values remain unknown."
    }
    liquidity_context = {
        "structure_trend": structure.get("trend", "unknown"),
        "liquidity_sweep": liquidity.get("liquidity_sweep"),
        "active_order_blocks": sum(1 for key in ("bullish_order_blocks", "bearish_order_blocks") for z in zones.get(key, []) if isinstance(z, dict) and not z.get("mitigated") and not z.get("invalidated")),
        "active_fvgs": sum(1 for key in ("bullish_fvgs", "bearish_fvgs") for z in zones.get(key, []) if isinstance(z, dict) and not z.get("mitigated") and not z.get("invalidated")),
        "premium_discount": premium.get("zone", "unknown"),
    }
    supporting = [item["strategy"] for item in confluence.get("strategy_votes", []) if item["vote"] == direction and direction in {"BUY", "SELL"}]
    opposing = [item["strategy"] for item in confluence.get("strategy_votes", []) if item["vote"] in {"BUY", "SELL"} and item["vote"] != direction]
    return {
        "status": "ok",
        "current_assessment": {
            "direction": direction, "reason": signal.get("reason", ""),
            "checks": checks, "checks_passed": sum(item["status"] == "pass" for item in checks),
            "checks_total": len(checks),
            "rule_score": signal.get("confidence", 0),
            "score_label": "rule checklist score, not probability",
            "candle_time": signal.get("candle_time"),
        },
        "historical_outcomes": {
            "closed_trades": closed, "pending": pending,
            "BUY": historical["BUY"], "SELL": historical["SELL"],
            "basis": "Recorded TP1/SL outcomes; price points and no account-currency conversion.",
        },
        "market_intelligence": {
            "market_regime": regime, "trend_strength": context.get("trend_strength", {}),
            "momentum": momentum, "volatility": context.get("volatility_regime", {}),
            "liquidity": liquidity_context, "multi_timeframe": mtf,
            "strategy_comparison": confluence, "historical_analogues": analogues,
            "false_signal_risk": false_risk,
            "evidence_source": {"market": signal.get("source", "MT5 completed candles"),
                                "candle_count": len(candles), "history_records": len(history),
                                "candle_basis": "Completed candles only; forming candle excluded by caller."}
        },
        "signal_explanation": {
            "direction": direction, "supporting_evidence": supporting,
            "conflicting_evidence": opposing,
            "no_trade_reason": signal.get("reason") if direction == "WAIT" else None,
            "risk_warnings": [item["reason"] for item in false_risk.get("flags", [])],
            "evidence_source": "Rule checks, MT5 completed candles, strategy context and local recorded outcomes."
        },
        "pattern_diagnostics": pattern_diagnostics,
        "false_signal_diagnostics": {
            "historical_losses": losses,
            "loss_share_percent": round(losses / closed * 100, 2) if closed else None,
            "method": "Loss frequency among closed recorded setups, grouped by direction and RSI band.",
            "minimum_sample_for_pattern_review": 20,
            "warning": "This is retrospective description, not a live false-signal prediction.",
        },
        "limitations": [
            "Only locally recorded signal history is included.",
            "Historical associations do not establish causation or predict future outcomes.",
            "Confidence is a rule checklist score, not model probability.",
            "Historical results are descriptive only and not predictive of future performance.",
        ],
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
