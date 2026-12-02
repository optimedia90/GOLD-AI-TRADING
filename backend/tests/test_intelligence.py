from app.intelligence import build_intelligence_report


def test_report_labels_rule_score_as_not_probability_and_includes_limitations():
    signal = {
        "direction": "BUY",
        "reason": "EMA trend and RSI aligned.",
        "confidence": 75,
        "candle_time": "2026-12-02T10:00:00Z",
        "indicators": {"ema_9": 4102.0, "ema_21": 4098.0, "rsi_14": 57.0},
        "market_structure": {"trend": "bullish"},
        "support_resistance_liquidity": {"liquidity_sweep": None},
        "order_blocks_fvg": {"bullish_order_blocks": [], "bearish_order_blocks": [],
                             "bullish_fvgs": [], "bearish_fvgs": []},
        "premium_discount": {"zone": "discount"},
        "strategy_context": {"trend_strength": {"label": "strong"},
                             "volatility_regime": {"label": "normal"}},
    }
    history = [
        {"direction": "BUY", "outcome": "win", "indicators": {"rsi_14": 57}},
        {"direction": "BUY", "outcome": "loss", "indicators": {"rsi_14": 38}},
        {"direction": "SELL", "outcome": "pending", "indicators": {"rsi_14": 47}},
    ]

    report = build_intelligence_report(signal, history)

    assert report["current_assessment"]["direction"] == "BUY"
    assert report["current_assessment"]["score_label"] == "rule checklist score, not probability"
    assert report["historical_outcomes"]["BUY"]["closed_trades"] == 2
    assert report["historical_outcomes"]["BUY"]["win_rate_percent"] == 50
    assert report["historical_outcomes"]["pending"] == 1
    assert report["false_signal_diagnostics"]["historical_losses"] == 1
    assert report["broker_execution"]["orders_enabled"] is False
    assert any("not predictive" in item for item in report["limitations"])


def test_report_handles_no_history_and_wait_signal():
    report = build_intelligence_report(
        {"direction": "WAIT", "reason": "No setup", "confidence": 0},
        [],
    )

    assert report["historical_outcomes"]["closed_trades"] == 0
    assert report["historical_outcomes"]["BUY"]["win_rate_percent"] is None
    assert report["false_signal_diagnostics"]["loss_share_percent"] is None
    assert report["current_assessment"]["checks_total"] == 8
