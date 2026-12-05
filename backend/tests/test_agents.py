from app.agents import build_agent_report


def test_specialist_pipeline_reports_twelve_deterministic_roles_and_unknown_news():
    signal = {
        "status": "no_trade",
        "direction": "WAIT",
        "reason": "Completed candle does not meet the signal checklist.",
        "candle_time": "2026-12-05T10:00:00+00:00",
        "indicators": {"ema_9": 4100.0, "ema_21": 4099.0, "rsi_14": 51.0, "atr_14": 4.2},
        "market_structure": {"status": "ok", "trend": "ranging", "high_structure": "EQH", "low_structure": "EQL"},
        "support_resistance_liquidity": {"status": "ok", "support": [], "resistance": [], "equal_highs": [], "equal_lows": [], "liquidity_sweep": None},
        "order_blocks_fvg": {"status": "ok", "bullish_order_blocks": [], "bearish_order_blocks": [], "bullish_fvgs": [], "bearish_fvgs": []},
        "premium_discount": {"status": "ok", "zone": "equilibrium"},
        "risk_reward": None,
    }
    context = {
        "trend_strength": {"status": "ok", "label": "weak", "adx_14": 16.0},
        "volatility_regime": {"status": "ok", "label": "normal", "atr_14": 4.2},
        "news_risk": {"status": "unavailable", "risk": "unknown", "reason": "Calendar not configured."},
    }
    mtf = {"status": "ok", "higher_timeframe_bias": "mixed", "lower_timeframe_bias": "bullish",
           "alignment": "conflict", "timeframes": {}}
    confluence = {"status": "ok", "scores": {"BUY": 2, "SELL": 0}, "score_type": "not probability"}

    result = build_agent_report(signal, context, mtf, confluence)

    assert result["status"] == "ok"
    assert result["summary"]["total"] == 12
    assert len(result["agents"]) == 12
    news = next(item for item in result["agents"] if item["name"] == "News Intelligence")
    assert news["status"] == "unknown"
    risk = next(item for item in result["agents"] if item["name"] == "Risk Management")
    assert risk["status"] == "advisory"
    assert risk["evidence"]["orders_enabled"] is False
    assert result["master_controller"]["autonomous_workers"] is False
