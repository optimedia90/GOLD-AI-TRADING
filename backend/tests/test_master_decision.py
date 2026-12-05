from app.master_decision import apply_master_decision


def _signal(direction="BUY"):
    return {"status": "setup", "direction": direction, "entry": 100.0,
            "stop_loss": 98.0, "take_profits": [{"level": "TP1", "price": 102.0}],
            "confidence": 75, "risk_reward": "1:1",
            "strategy_context": {"news_risk": {"status": "ok", "risk": "low"},
                                 "volatility_regime": {"status": "ok", "label": "normal"}}}


def _evidence():
    return ({"alignment": "aligned", "higher_timeframe_bias": "bullish",
             "lower_timeframe_bias": "bullish"},
            {"direction": "BUY", "scores": {"BUY": 7, "SELL": 2}})


def test_master_approves_aligned_candidate():
    mtf, confluence = _evidence()
    result = apply_master_decision(_signal(), mtf, confluence)
    assert result["direction"] == "BUY"
    assert result["master_decision"]["status"] == "approved"


def test_master_blocks_timeframe_conflict_and_removes_trade_levels():
    mtf, confluence = _evidence()
    mtf["alignment"] = "conflict"
    result = apply_master_decision(_signal(), mtf, confluence)
    assert result["direction"] == "WAIT"
    assert result["entry"] is None and result["stop_loss"] is None
    assert result["take_profits"] == []


def test_master_blocks_low_confluence():
    mtf, confluence = _evidence()
    confluence["scores"]["BUY"] = 4
    result = apply_master_decision(_signal(), mtf, confluence)
    assert result["direction"] == "WAIT"


def test_master_blocks_high_news_risk():
    mtf, confluence = _evidence()
    signal = _signal()
    signal["strategy_context"]["news_risk"]["risk"] = "high"
    assert apply_master_decision(signal, mtf, confluence)["direction"] == "WAIT"


def test_master_keeps_wait_as_wait():
    mtf, confluence = _evidence()
    signal = _signal("WAIT")
    assert apply_master_decision(signal, mtf, confluence)["master_decision"]["status"] == "no_setup"


def test_master_fails_closed_when_news_calendar_is_unavailable():
    mtf, confluence = _evidence()
    signal = _signal()
    signal["strategy_context"]["news_risk"] = {
        "status": "unavailable", "risk": "unknown",
        "reason": "No verified calendar feed is configured.",
    }
    result = apply_master_decision(signal, mtf, confluence)
    assert result["direction"] == "WAIT"
    assert result["master_decision"]["checks"]["news_feed_verified"] is False
    assert result["entry"] is None
