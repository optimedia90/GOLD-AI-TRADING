"""Deterministic assistant grounded in current market and historical context."""
from __future__ import annotations
from typing import Any


def answer_market_question(question: str, signal: dict[str, Any], history_stats: dict[str, Any],
                           intelligence: dict[str, Any] | None = None,
                           backtest: dict[str, Any] | None = None) -> dict[str, Any]:
    normalized = question.casefold()
    direction = signal.get("direction", "WAIT")
    reason = signal.get("reason", "No signal reason is available.")
    indicators = signal.get("indicators") or {}
    structure = signal.get("market_structure") or {}
    context = signal.get("strategy_context") or {}
    history = history_stats or {}
    r_metrics = history.get("r_metrics") or {}
    intelligence = intelligence or {}
    market = intelligence.get("market_intelligence") or {}
    backtest = backtest or {}

    if any(term in normalized for term in ("backtest", "back testing", "historical simulation", "strategy performance")):
        metrics = backtest.get("metrics") or {}
        if backtest.get("status") == "ok":
            response = (
                f"Historical simulation for {backtest.get('symbol', signal.get('symbol', 'XAUUSD'))} "
                f"{backtest.get('timeframe', signal.get('timeframe', ''))}: {metrics.get('closed_trades', 0)} closed trades, "
                f"win rate {metrics.get('win_rate_percent', '—')}%, net {metrics.get('net_r', '—')}R, "
                f"expectancy {metrics.get('expectancy_r', '—')}R, max drawdown {metrics.get('max_drawdown_r', '—')}R. "
                f"Method: {backtest.get('execution_model', 'historical simulator')}. "
                "This is a historical simulation, not a live result; costs and data coverage affect the outcome."
            )
        else:
            response = "A backtest summary is not available in the current context. Run the historical simulator first."
    elif any(term in normalized for term in ("strategy", "ema", "rsi", "momentum", "volatility", "liquidity", "regime", "analogue", "analog")):
        votes = (market.get("strategy_comparison") or {}).get("strategy_votes") or []
        vote_text = "; ".join(f"{item.get('strategy')}: {item.get('vote')}" for item in votes[:8]) or "No strategy votes are available."
        regime = market.get("market_regime") or {}
        liquidity = market.get("liquidity") or {}
        response = (
            f"Market regime: {regime.get('regime', 'unknown')} ({regime.get('trend', 'unknown')} trend). "
            f"Trend strength: {(market.get('trend_strength') or {}).get('label', 'unknown')}; "
            f"momentum RSI14: {(market.get('momentum') or {}).get('rsi_14', 'unknown')}; "
            f"volatility: {(market.get('volatility') or {}).get('label', 'unknown')}. "
            f"Liquidity sweep: {(liquidity.get('liquidity_sweep') or {}).get('type', 'not observed')}. "
            f"Strategy evidence: {vote_text}. "
            f"Historical analogues: {(market.get('historical_analogues') or {}).get('matches', 0)} matches. "
            "These are descriptive rule outputs, not predictive probabilities."
        )
    elif any(term in normalized for term in ("risk", "position size", "lot", "stop", "drawdown")):
        response = (
            "Risk calculation: risk budget = account equity × risk percentage. "
            "Indicative lots = risk budget ÷ (stop distance in ticks × tick value per lot × verified account-currency conversion). "
            "The exact result requires live equity, entry, stop, broker tick size/value, volume step and currency conversion; "
            "those values are not assumed if missing. "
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
    elif any(term in normalized for term in ("high-quality", "quality", "setup", "confirm", "signal", "buy", "sell")):
        response = (
            f"Current direction: {direction}. Checklist score: {signal.get('confidence', 0)}% "
            "(rule checklist score, not probability). "
            f"EMA9={indicators.get('ema_9', '—')}, EMA21={indicators.get('ema_21', '—')}, "
            f"RSI14={indicators.get('rsi_14', '—')}, ATR14={indicators.get('atr_14', '—')}. "
            f"{reason} "
            f"News risk: {(context.get('news_risk') or {}).get('risk', 'unknown')} "
            f"({(context.get('news_risk') or {}).get('status', 'unknown')}); unavailable or stale feeds remain unknown."
        )
    else:
        response = (
            f"The latest rule-based assessment is {direction}. {reason} "
            f"EMA9={indicators.get('ema_9', '—')}, EMA21={indicators.get('ema_21', '—')}, "
            f"RSI14={indicators.get('rsi_14', '—')}. "
            "I can explain signals, strategies, market regime, historical analogues, backtests and risk calculations. "
            "The default assistant is deterministic; optional LLM integration is separately configured."
        )

    return {
        "response": response, "mode": "deterministic_context_assistant",
        "source": "MT5 completed-candle assessment, local signal history and supplied backtest context",
        "limitations": [
            "Deterministic fallback is rule-based and does not learn from chat.",
            "Missing market, news, risk or historical evidence remains unknown.",
            "No broker orders or financial advice.",
        ],
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
