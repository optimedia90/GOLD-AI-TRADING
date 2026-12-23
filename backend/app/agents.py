"""Transparent specialist analysis modules; deterministic and read-only."""
from __future__ import annotations

from typing import Any


def _agent(name: str, category: str, status: str, summary: str, evidence: Any = None) -> dict[str, Any]:
    return {
        "name": name,
        "category": category,
        "status": status,
        "summary": summary,
        "evidence": evidence if evidence is not None else {},
    }


def build_agent_report(
    signal: dict[str, Any],
    strategy_context: dict[str, Any],
    multi_timeframe: dict[str, Any],
    confluence: dict[str, Any],
) -> dict[str, Any]:
    """Build 12 specialist views from the same verified completed-candle inputs.

    These are analysis modules in one request pipeline, not autonomous workers.
    """
    structure = signal.get("market_structure") or {}
    liquidity = signal.get("support_resistance_liquidity") or {}
    zones = signal.get("order_blocks_fvg") or {}
    premium_discount = signal.get("premium_discount") or {}
    indicators = signal.get("indicators") or {}
    trend_strength = strategy_context.get("trend_strength") or {}
    volatility = strategy_context.get("volatility_regime") or {}
    news = strategy_context.get("news_risk") or {}
    mtf = multi_timeframe or {}
    direction = signal.get("direction", "WAIT")
    setup = direction in {"BUY", "SELL"}

    agents = [
        _agent(
            "Trend Analysis", "Technical",
            "ok" if structure.get("status") == "ok" else "unavailable",
            f"Market structure trend: {structure.get('trend', 'unknown')}; ADX strength: {trend_strength.get('label', 'unknown')}.",
            {"trend": structure.get("trend"), "high_structure": structure.get("high_structure"),
             "low_structure": structure.get("low_structure"), "adx_14": trend_strength.get("adx_14"), "bos": structure.get("bos"),
             "choch": structure.get("choch"), "mss": structure.get("mss")},
        ),
        _agent(
            "Price Action", "Technical",
            "ok" if signal.get("candle_time") else "unavailable",
            signal.get("reason", "No completed-candle price-action assessment is available."),
            {"completed_candle_time": signal.get("candle_time"), "direction": direction, "patterns": signal.get("price_action", {})},
        ),
        _agent(
            "SMC Analysis", "Structure",
            "ok" if zones.get("status") == "ok" else "unavailable",
            "Order-block and fair-value-gap candidates were evaluated from completed candles.",
            {"bullish_order_blocks": len(zones.get("bullish_order_blocks", [])),
             "bearish_order_blocks": len(zones.get("bearish_order_blocks", [])),
             "bullish_fvgs": len(zones.get("bullish_fvgs", [])),
             "bearish_fvgs": len(zones.get("bearish_fvgs", [])), "dealing_range": premium_discount,
             "zone_details": zones},
        ),
        _agent(
            "Liquidity", "Structure",
            "ok" if liquidity.get("status") == "ok" else "unavailable",
            "Confirmed swing levels and close-confirmed liquidity sweeps were evaluated.",
            {"liquidity_sweep": liquidity.get("liquidity_sweep"),
             "sweep_validation": liquidity.get("sweep_validation"),
             "equal_highs": len(liquidity.get("equal_highs", [])),
             "equal_lows": len(liquidity.get("equal_lows", []))},
        ),
        _agent(
            "Support & Resistance", "Levels",
            "ok" if liquidity.get("status") == "ok" else "unavailable",
            "Recent pivot support and resistance levels from completed candles.",
            {"support": liquidity.get("support", []), "resistance": liquidity.get("resistance", [])},
        ),
        _agent(
            "Indicator Analysis", "Technical",
            "ok" if indicators else "unavailable",
            "EMA, RSI and ATR values used by the deterministic signal engine.",
            indicators,
        ),
        _agent(
            "Multi-Timeframe", "Validation",
            "ok" if mtf.get("status") == "ok" else "unavailable",
            f"Higher timeframe: {mtf.get('higher_timeframe_bias', 'unknown')}; lower timeframe: {mtf.get('lower_timeframe_bias', 'unknown')}; alignment: {mtf.get('alignment', 'unknown')}.",
            {"timeframes": mtf.get("timeframes", {}),
             "confluence_score": mtf.get("confluence_score"),
             "max_confluence_score": mtf.get("max_confluence_score"),
             "timeframe_roles": mtf.get("timeframe_roles"), "macro_bias": mtf.get("macro_bias"),
             "strategy_alignment": mtf.get("strategy_alignment")},
        ),
        _agent(
            "News Intelligence", "News",
            "ok" if news.get("status") == "ok" else "unknown",
            f"Event risk: {news.get('risk', 'unknown')}. {news.get('reason') or news.get('note', 'Calendar source not verified.')}",
            news,
        ),
        _agent(
            "Volatility", "Risk",
            "ok" if volatility.get("status") == "ok" else "unavailable",
            f"Volatility regime: {volatility.get('label', 'unknown')}; ATR: {volatility.get('atr_14', 'unavailable')}.",
            volatility,
        ),
        _agent(
            "Entry & Exit Planning", "Execution",
            "planned" if setup and signal.get("stop_loss") is not None else "no_setup",
            "A rule-based entry, stop and targets are shown for review; no order is submitted."
            if setup else "No valid entry plan is available because the current rule-based signal is WAIT.",
            {"direction": direction, "entry": signal.get("entry"),
             "stop_loss": signal.get("stop_loss"), "take_profits": signal.get("take_profits", [])},
        ),
        _agent(
            "Risk Management", "Risk",
            "advisory",
            "Broker-native position sizing is a separate user-confirmed calculation; this pipeline does not enforce risk limits or manage open positions.",
            {"risk_reward": signal.get("risk_reward"), "orders_enabled": False,
             "account_risk_evaluated": False},
        ),
        _agent(
            "Signal Validation", "Validation",
            "ok" if confluence.get("status") == "ok" else "unavailable",
            f"Rule checklist confluence: BUY {confluence.get('scores', {}).get('BUY', 0)} / SELL {confluence.get('scores', {}).get('SELL', 0)}. Scores are not probabilities.",
            confluence,
        ),
    ]
    completed = sum(1 for item in agents if item["status"] in {"ok", "planned", "no_setup", "advisory"})
    return {
        "status": "ok" if signal.get("status") in {"setup", "no_trade"} else "insufficient_data",
        "mode": "deterministic_specialist_pipeline",
        "symbol": signal.get("symbol"),
        "timeframe": signal.get("timeframe"),
        "candle_time": signal.get("candle_time"),
        "direction": direction,
        "agents": agents,
        "summary": {"total": len(agents), "evaluated": completed, "unavailable": len(agents) - completed},
        "master_controller": {
            "status": "completed" if completed else "unavailable",
            "type": "single-request deterministic orchestrator",
            "autonomous_workers": False,
            "broker_execution": False,
        },
        "limitations": [
            "Specialist modules run synchronously in one backend request; they are not independent autonomous AI workers.",
            "News status is unknown when the configured calendar is missing, stale or invalid.",
            "Checklist scores are not probabilities and this report does not place or manage orders.",
        ],
    }
