from app.assistant import answer_market_question


def _signal():
    return {
        "symbol": "XAUUSD", "timeframe": "M15", "direction": "BUY",
        "reason": "EMA trend and RSI align on the completed candle.",
        "confidence": 75,
        "indicators": {"ema_9": 4102.0, "ema_21": 4098.0, "rsi_14": 57.0, "atr_14": 4.2},
        "market_structure": {"trend": "bullish"},
        "strategy_context": {"trend_strength": {"label": "strong"},
                             "volatility_regime": {"label": "normal"}},
        "confluence": {"score": 7},
    }


def test_assistant_answers_structure_from_market_context():
    result = answer_market_question("Explain market structure", _signal(), {})
    assert "bullish" in result["response"]
    assert "BUY" in result["response"]
    assert result["mode"] == "deterministic_context_assistant"
    assert result["broker_execution"]["orders_enabled"] is False


def test_assistant_risk_response_discloses_signal_history_basis():
    result = answer_market_question(
        "How do I manage risk and drawdown?",
        _signal(),
        {"closed_trades": 12, "r_metrics": {"max_drawdown_r": 4.0, "average_r": 0.2}},
    )
    assert "4.0R" in result["response"]
    assert "not account equity" in result["response"]


def test_assistant_does_not_claim_external_llm():
    result = answer_market_question("What is happening?", _signal(), {})
    assert "optional LLM integration is separately configured" in result["response"]
    assert "Missing market, news, risk or historical evidence remains unknown." in result["limitations"][1]
