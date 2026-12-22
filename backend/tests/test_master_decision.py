import pytest

from app.master_decision import apply_master_decision


def _signal(direction="BUY"):
    return {
        "status": "setup", "direction": direction, "entry": 100.0,
        "stop_loss": 98.0,
        "take_profits": [{"level": "TP1", "price": 102.0}],
        "confidence": 75, "risk_reward": "1:1",
        "market_structure": {"status": "ok", "bos_validation": {"status": "not_present"}},
        "support_resistance_liquidity": {"status": "ok", "sweep_validation": {"status": "not_present"}},
        "strategy_context": {
            "news_risk": {"status": "ok", "risk": "low"},
            "volatility_regime": {"status": "ok", "label": "normal"},
        },
    }


def _evidence():
    timeframe_rows = {
        tf: {"status": "ok", "trend": "bullish", "last_completed_candle_time": "2026-12-10T10:00:00+00:00"}
        for tf in ("M5", "M15", "H1", "H4")
    }
    return (
        {"status": "ok", "timeframes": timeframe_rows,
         "alignment": "aligned", "higher_timeframe_bias": "bullish",
         "lower_timeframe_bias": "bullish"},
        {"direction": "BUY", "scores": {"BUY": 7, "SELL": 2}},
    )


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


def test_master_blocks_incomplete_timeframe_data():
    mtf, confluence = _evidence()
    mtf["timeframes"]["H4"]["status"] = "insufficient_data"
    result = apply_master_decision(_signal(), mtf, confluence)
    assert result["direction"] == "WAIT"
    assert result["master_decision"]["checks"]["timeframe_data_complete"] is False


def test_master_blocks_weak_bos_confirmation():
    mtf, confluence = _evidence()
    signal = _signal()
    signal["market_structure"]["bos_validation"] = {"status": "weak"}
    result = apply_master_decision(signal, mtf, confluence)
    assert result["direction"] == "WAIT"
    assert result["master_decision"]["checks"]["smc_events_not_weak"] is False


def test_master_blocks_weak_liquidity_sweep():
    mtf, confluence = _evidence()
    signal = _signal()
    signal["support_resistance_liquidity"]["sweep_validation"] = {"status": "weak"}
    result = apply_master_decision(signal, mtf, confluence)
    assert result["direction"] == "WAIT"


def test_master_blocks_invalid_stop_or_target():
    mtf, confluence = _evidence()
    signal = _signal()
    signal["stop_loss"] = 101.0
    result = apply_master_decision(signal, mtf, confluence)
    assert result["direction"] == "WAIT"
    assert result["master_decision"]["checks"]["risk_levels_valid_minimum_1r"] is False


def test_master_blocks_less_than_one_r_reward():
    mtf, confluence = _evidence()
    signal = _signal()
    signal["take_profits"][0]["price"] = 101.5
    result = apply_master_decision(signal, mtf, confluence)
    assert result["direction"] == "WAIT"


@pytest.mark.parametrize("score", [None, "invalid", float("nan"), float("inf"), True, -1])
def test_master_blocks_invalid_confluence_score(score):
    mtf, confluence = _evidence()
    confluence["scores"]["BUY"] = score
    assert apply_master_decision(_signal(), mtf, confluence)["direction"] == "WAIT"


@pytest.mark.parametrize("volatility", [{}, {"status": "unavailable"}, {"status": "ok", "label": "unknown"}, {"status": "ok", "label": "extreme"}])
def test_master_blocks_unverified_volatility(volatility):
    mtf, confluence = _evidence()
    signal = _signal()
    signal["strategy_context"]["volatility_regime"] = volatility
    assert apply_master_decision(signal, mtf, confluence)["direction"] == "WAIT"


def test_master_blocks_missing_news_risk_label():
    mtf, confluence = _evidence()
    signal = _signal()
    signal["strategy_context"]["news_risk"] = {"status": "ok"}
    assert apply_master_decision(signal, mtf, confluence)["direction"] == "WAIT"
