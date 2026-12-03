"""Phase 3 explainable multi-strategy analysis; deterministic and shadow-only."""
from __future__ import annotations

from math import sqrt
from statistics import median
from typing import Any


def classify_market_regime(candles: list[dict[str, Any]], context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Classify trend/range and volatility from completed candles without forecasting."""
    context = context or {}
    trend = (context.get("trend_strength") or {}).get("label", "unknown")
    volatility = (context.get("volatility_regime") or {}).get("label", "unknown")
    if len(candles) < 30:
        return {"status": "insufficient_data", "regime": "unknown", "trend": trend,
                "volatility": volatility, "reason": "At least 30 completed candles are required."}
    closes = [float(c["close"]) for c in candles[-30:]]
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    net_move = closes[-1] - closes[0]
    path = sum(abs(value) for value in changes) or 1e-9
    efficiency = abs(net_move) / path
    direction = "bullish" if net_move > 0 else "bearish" if net_move < 0 else "neutral"
    if trend == "strong" or efficiency >= 0.55:
        trend_regime = "trending"
    elif efficiency <= 0.25:
        trend_regime = "ranging"
    else:
        trend_regime = "transitioning"
    if volatility == "unknown":
        ranges = [float(c["high"]) - float(c["low"]) for c in candles[-30:]]
        baseline = median(ranges[:-5]) if len(ranges) > 5 else median(ranges)
        current = median(ranges[-5:])
        volatility = "high" if baseline and current > baseline * 1.5 else "low" if baseline and current < baseline * 0.65 else "normal"
    regime = f"{trend_regime}_{volatility}_volatility"
    return {"status": "ok", "regime": regime, "trend": direction,
            "trend_state": trend_regime, "volatility": volatility,
            "directional_efficiency": round(efficiency, 4),
            "basis": "30 completed candles; directional efficiency plus Phase 2 ADX/ATR labels; descriptive classification only."}


def build_strategy_confluence(signal: dict[str, Any]) -> dict[str, Any]:
    """Score independent rule families; missing evidence never earns points."""
    direction = signal.get("direction", "WAIT")
    if direction not in {"BUY", "SELL"}:
        direction = "WAIT"
    structure = signal.get("market_structure") or {}
    mtf = signal.get("multi_timeframe") or {}
    liquidity = signal.get("support_resistance_liquidity") or {}
    zones = signal.get("order_blocks_fvg") or {}
    premium = signal.get("premium_discount") or {}
    indicators = signal.get("indicators") or {}
    context = signal.get("strategy_context") or {}
    families = []

    def add(name: str, weight: int, vote: str, evidence: str) -> None:
        families.append({"strategy": name, "weight": weight, "vote": vote, "evidence": evidence})

    ema_vote = "BUY" if indicators.get("ema_9") is not None and indicators.get("ema_21") is not None and indicators["ema_9"] > indicators["ema_21"] else "SELL" if indicators.get("ema_9") is not None and indicators.get("ema_21") is not None and indicators["ema_9"] < indicators["ema_21"] else "NEUTRAL"
    add("EMA trend", 15, ema_vote, "EMA 9 versus EMA 21")
    rsi = indicators.get("rsi_14")
    rsi_vote = "BUY" if isinstance(rsi, (int, float)) and 50 <= rsi <= 68 else "SELL" if isinstance(rsi, (int, float)) and 32 <= rsi < 50 else "NEUTRAL"
    add("RSI momentum", 10, rsi_vote, f"RSI(14)={rsi}" if rsi is not None else "RSI unavailable")
    struct_vote = "BUY" if structure.get("trend") == "bullish" else "SELL" if structure.get("trend") == "bearish" else "NEUTRAL"
    add("Market structure", 20, struct_vote, f"{structure.get('high_structure','?')}/{structure.get('low_structure','?')}")
    mtf_vote = "BUY" if mtf.get("higher_timeframe_bias") == "bullish" and mtf.get("lower_timeframe_bias") == "bullish" else "SELL" if mtf.get("higher_timeframe_bias") == "bearish" and mtf.get("lower_timeframe_bias") == "bearish" else "CONFLICT" if mtf.get("alignment") == "conflict" else "NEUTRAL"
    add("Multi-timeframe alignment", 20, mtf_vote, str(mtf.get("alignment", "unknown")))
    sweep = liquidity.get("liquidity_sweep") or {}
    sweep_vote = "BUY" if sweep.get("type") == "sell_side" else "SELL" if sweep.get("type") == "buy_side" else "NEUTRAL"
    add("Liquidity sweep", 10, sweep_vote, sweep.get("type", "No sweep detected"))
    active_bull = any(z.get("fresh") or (not z.get("mitigated") and not z.get("invalidated")) for key in ("bullish_order_blocks", "bullish_fvgs") for z in zones.get(key, []) if isinstance(z, dict))
    active_bear = any(z.get("fresh") or (not z.get("mitigated") and not z.get("invalidated")) for key in ("bearish_order_blocks", "bearish_fvgs") for z in zones.get(key, []) if isinstance(z, dict))
    zone_vote = "BUY" if active_bull and not active_bear else "SELL" if active_bear and not active_bull else "CONFLICT" if active_bull and active_bear else "NEUTRAL"
    add("Order block / FVG", 10, zone_vote, "Fresh or active zones" if zone_vote != "NEUTRAL" else "No directional active zone")
    zone = premium.get("zone")
    location_vote = "BUY" if zone == "discount" else "SELL" if zone == "premium" else "NEUTRAL"
    add("Premium / discount", 5, location_vote, f"Price is in {zone or 'unknown'}")
    strength = (context.get("trend_strength") or {}).get("label")
    volatility = (context.get("volatility_regime") or {}).get("label")
    quality_points = 0
    opposing_points = 0
    total_weight = sum(item["weight"] for item in families)
    for item in families:
        if item["vote"] == direction and direction != "WAIT":
            quality_points += item["weight"]
        elif item["vote"] in {"BUY", "SELL"} and direction != "WAIT":
            opposing_points += item["weight"]
    score = round(quality_points / total_weight * 100) if total_weight else 0
    if mtf_vote == "CONFLICT":
        score = max(0, score - 10)
    if strength == "weak":
        score = max(0, score - 5)
    if volatility == "high":
        score = max(0, score - 10)
    label = "high" if score >= 75 else "moderate" if score >= 50 else "low"
    return {"status": "ok", "direction": direction, "quality_score": score,
            "quality_label": label, "supporting_weight": quality_points,
            "opposing_weight": opposing_points, "maximum_weight": total_weight,
            "strategy_votes": families,
            "score_definition": "Weighted evidence agreement score; not probability, win rate, or guaranteed accuracy."}


def recognize_historical_patterns(
    candles: list[dict[str, Any]], lookback: int = 5, horizon: int = 5, direction: str = "WAIT"
) -> dict[str, Any]:
    """Find prior windows with the same candle-direction signature and report later outcomes."""
    if len(candles) < 60:
        return {"status": "insufficient_data", "matches": 0, "minimum_matches": 5,
                "message": "At least 60 completed candles are required for pattern matching."}
    def signature(end: int) -> tuple[int, ...]:
        start = end - lookback
        return tuple(1 if float(candles[i]["close"]) > float(candles[i]["open"]) else -1 if float(candles[i]["close"]) < float(candles[i]["open"]) else 0 for i in range(start, end))
    current = signature(len(candles))
    matches = []
    for end in range(lookback, len(candles) - horizon):
        candidate = signature(end)
        similarity = sum(a == b for a, b in zip(current, candidate)) / lookback
        if similarity >= 0.8:
            entry = float(candles[end - 1]["close"])
            future = float(candles[end + horizon - 1]["close"])
            move = future - entry
            matches.append({"pattern_end_time": candles[end - 1].get("time"),
                            "similarity_percent": round(similarity * 100, 1),
                            "forward_change": round(move, 5),
                            "outcome": "up" if move > 0 else "down" if move < 0 else "flat"})
    up = sum(item["outcome"] == "up" for item in matches)
    down = sum(item["outcome"] == "down" for item in matches)
    favorable = sum(item["outcome"] == ("up" if direction == "BUY" else "down") for item in matches) if direction in {"BUY", "SELL"} else 0
    adverse = sum(item["outcome"] == ("down" if direction == "BUY" else "up") for item in matches) if direction in {"BUY", "SELL"} else 0
    return {"status": "ok", "matches": len(matches), "up": up, "down": down,
            "flat": len(matches) - up - down,
            "up_share_percent": round(up / len(matches) * 100, 2) if matches else None,
            "direction": direction if direction in {"BUY", "SELL"} else None,
            "favorable_matches": favorable if direction in {"BUY", "SELL"} else None,
            "adverse_matches": adverse if direction in {"BUY", "SELL"} else None,
            "favorable_share_percent": round(favorable / len(matches) * 100, 2) if matches and direction in {"BUY", "SELL"} else None,
            "minimum_matches": 5,
            "sample_warning": "Insufficient analogues; no directional interpretation." if len(matches) < 5 else "Historical analogues are descriptive, not predictive.",
            "method": f"Last {lookback} candle body directions; >=80% match; outcome measured over next {horizon} candles.",
            "analogue_examples": matches[-10:]}


def detect_false_signal_risk(signal: dict[str, Any], confluence: dict[str, Any], regime: dict[str, Any]) -> dict[str, Any]:
    """Flag observable setup weaknesses; this is a caution score, not a prediction."""
    flags = []
    direction = signal.get("direction", "WAIT")
    if direction == "WAIT":
        flags.append(("no_directional_setup", 25, "No actionable BUY/SELL direction exists."))
    mtf = signal.get("multi_timeframe") or {}
    if mtf.get("alignment") == "conflict":
        flags.append(("timeframe_conflict", 25, "Higher and lower timeframe biases conflict."))
    structure = signal.get("market_structure") or {}
    if structure.get("bos") and (structure.get("bos_validation") or {}).get("status") != "confirmed":
        flags.append(("unconfirmed_break", 20, "Break of structure lacks two-close confirmation."))
    if regime.get("volatility") == "high":
        flags.append(("high_volatility", 15, "High volatility can widen noise and invalidate tight setups."))
    if confluence.get("opposing_weight", 0) >= 20:
        flags.append(("opposing_strategy_votes", 15, "Several strategy families oppose the baseline direction."))
    news = (signal.get("strategy_context") or {}).get("news_risk") or {}
    if news.get("risk") == "high":
        flags.append(("high_news_risk", 25, "High-impact news risk is flagged by the configured calendar."))
    elif news.get("status") != "ok" or news.get("risk") in {"unknown", None}:
        flags.append(("news_context_unknown", 15, "News context is unavailable, stale or incomplete; event risk cannot be cleared."))
    if confluence.get("quality_score", 0) < 50:
        flags.append(("weak_weighted_confluence", 15, "Fewer than half of weighted strategy points support the baseline direction."))
    if regime.get("trend_state") in {"ranging", "transitioning"} and direction in {"BUY", "SELL"}:
        flags.append(("non_trending_regime", 10, "Current market regime is ranging or transitioning; directional follow-through may be less reliable."))
    if (signal.get("market_structure") or {}).get("trend") == "ranging":
        flags.append(("ranging_market_structure", 10, "Swing structure is classified as ranging rather than directional."))
    score = min(100, sum(item[1] for item in flags))
    return {"status": "ok", "risk_score": score,
            "risk_label": "high" if score >= 60 else "elevated" if score >= 30 else "low",
            "flags": [{"code": code, "points": points, "reason": reason} for code, points, reason in flags],
            "method": "Additive deterministic warning flags; not a classifier trained on labelled false signals."}


def build_phase3_analysis(signal: dict[str, Any], candles: list[dict[str, Any]], history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Return confluence, quality, analogues, false-signal risk and explanation."""
    regime = classify_market_regime(candles, signal.get("strategy_context"))
    confluence = build_strategy_confluence(signal)
    false_risk = detect_false_signal_risk(signal, confluence, regime)
    patterns = recognize_historical_patterns(candles, direction=signal.get("direction", "WAIT"))
    direction = signal.get("direction", "WAIT")
    supporting = [item["strategy"] for item in confluence["strategy_votes"] if item["vote"] == direction and direction != "WAIT"]
    opposing = [item["strategy"] for item in confluence["strategy_votes"] if item["vote"] in {"BUY", "SELL"} and item["vote"] != direction]
    explanation = {
        "headline": f"{direction}: {confluence['quality_label']} evidence quality; {regime.get('regime', 'unknown')} market.",
        "supporting_factors": supporting,
        "opposing_factors": opposing,
        "risk_warnings": [item["reason"] for item in false_risk["flags"]],
        "plain_language": "Evidence is mixed or incomplete; wait for confirmation." if direction == "WAIT" else
            f"{len(supporting)} strategy families support {direction}; {len(opposing)} provide opposing evidence. This is an explainable rule assessment, not a forecast.",
    }
    return {"status": "ok", "market_regime": regime, "strategy_confluence": confluence,
            "signal_quality": {"score": confluence["quality_score"], "label": confluence["quality_label"],
                               "basis": confluence["score_definition"]},
            "historical_patterns": patterns, "false_signal_detection": false_risk,
            "signal_explanation": explanation,
            "historical_context": {"closed_records": sum(item.get("outcome") in {"win", "loss"} for item in (history or [])),
                                   "scope": "local recorded signal outcomes only"},
            "mode": "shadow_only_no_signal_override",
            "broker_execution": {"enabled": False, "orders_enabled": False}}
