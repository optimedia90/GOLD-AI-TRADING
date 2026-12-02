"""Deterministic, explainable assistant responses; no external LLM is implied."""
from __future__ import annotations
from typing import Any


def answer_market_question(question: str, signal: dict[str, Any], history_stats: dict[str, Any]) -> dict[str, Any]:
    normalized = question.casefold()
    direction = signal.get("direction", "WAIT")
    reason = signal.get("reason", "No signal reason is available.")
    indicators = signal.get("indicators") or {}
    structure = signal.get("market_structure") or {}
    context = signal.get("strategy_context") or {}
    confluence = signal.get("confluence") or {}
    history = history_stats or {}
    r_metrics = history.get("r_metrics") or {}

    if any(term in normalized for term in ("risk", "position size", "lot", "stop", "drawdown")):
        response = (
            "Risk reminder: calculate position size from account equity, the monetary risk budget, "
            "broker contract specifications and the stop distance. The dashboard's MT5 symbol "
            "specification is read-only; verify account-currency conversion and broker volume rules. "
            f"Recorded closed outcomes show {r_metrics.get('max_drawdown_r', '—')}R maximum drawdown "
            f"and {r_metrics.get('average_r', '—')}R average R per valid closed signal. "
            "These are signal-history estimates, not account equity or broker fills."
        )
    elif any(term in normalized for term in ("structure", "bos", "choch", "trend")):
        response = (
            f"Current market structure is {structure.get('trend', 'unknown')}. "
            f"Latest assessed direction is {direction}. {reason} "
            "Structure is confirmed from completed candles; treat missing or mixed structure as unconfirmed."
        )
    elif any(term in normalized for term in ("high-quality", "quality", "setup", "confirm")):
        response = (
            f"Current direction: {direction}. Checklist score: {signal.get('confidence', 0)}% "
            "(rule checklist score, not probability). "
            f"EMA9={indicators.get('ema_9', '—')}, EMA21={indicators.get('ema_21', '—')}, "
            f"RSI14={indicators.get('rsi_14', '—')}, ATR14={indicators.get('atr_14', '—')}. "
            f"Confluence score: {confluence.get('score', '—')}. {reason} "
            "A quality review should also check higher-timeframe alignment, volatility, event risk, "
            "freshness of zones and a valid risk/reward plan."
        )
    elif any(term in normalized for term in ("multi-timeframe", "timeframe", "summary", "market")):
        response = (
            f"Latest completed-candle assessment for {signal.get('symbol', 'XAUUSD')} "
            f"{signal.get('timeframe', '')}: {direction}. {reason} "
            f"Trend strength: {(context.get('trend_strength') or {}).get('label', 'unknown')}; "
            f"volatility: {(context.get('volatility_regime') or {}).get('label', 'unknown')}. "
            f"Recorded closed trades: {history.get('closed_trades', 0)}; "
            f"win rate: {history.get('win_rate_percent', '—')}%. "
            "News risk is not assessed because no economic-calendar feed is connected."
        )
    else:
        response = (
            f"The latest rule-based assessment is {direction}. {reason} "
            f"EMA9={indicators.get('ema_9', '—')}, EMA21={indicators.get('ema_21', '—')}, "
            f"RSI14={indicators.get('rsi_14', '—')}. "
            "I can explain structure, setup checks, multi-timeframe context and risk calculations. "
            "This assistant uses deterministic rules and recorded history; it is not an external LLM."
        )

    return {
        "response": response,
        "mode": "deterministic_context_assistant",
        "source": "current MT5 completed-candle assessment and local signal history",
        "limitations": [
            "Not an external generative AI model and does not learn from chat.",
            "No connected economic calendar or news feed.",
            "No broker orders or financial advice.",
        ],
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
