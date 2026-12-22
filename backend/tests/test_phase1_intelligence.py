from app import signals


def test_dual_sweep_is_not_directional(monkeypatch):
    monkeypatch.setattr(signals, "detect_market_structure", lambda *a: {
        "status": "ok", "swing_highs": [{"price": 110, "time": "a"}],
        "swing_lows": [{"price": 90, "time": "b"}],
    })
    result = signals.detect_support_resistance_and_liquidity([
        {"high": 112, "low": 88, "close": 100}
    ])
    assert result["liquidity_sweep"] is None
    assert result["sweep_validation"]["status"] == "ambiguous"
    assert len(result["sweep_candidates"]) == 2


def test_mtf_requires_completed_bar_minimum(monkeypatch):
    monkeypatch.setattr(signals, "get_completed_candles", lambda *a: [])
    result = signals.analyze_multi_timeframe({"M5": [{}] * 30})
    assert result["timeframes"]["M5"]["status"] == "insufficient_data"


def bar(o, h, l, c):
    return {"open": o, "high": h, "low": l, "close": c}


def test_price_action_engulfing():
    result = signals.detect_price_action([bar(105, 106, 99, 100), bar(99, 108, 98, 107)])
    assert "bullish_engulfing" in result["patterns"]


def test_price_action_inside_bar():
    result = signals.detect_price_action([bar(100, 110, 90, 105), bar(101, 108, 95, 103)])
    assert "inside_bar" in result["patterns"]


def test_price_action_pin_bar():
    result = signals.detect_price_action([bar(100, 110, 90, 105), bar(106, 109, 95, 108)])
    assert "bullish_pin_bar" in result["patterns"]


def test_price_action_invalid_ohlc():
    assert signals.detect_price_action([bar(100, 110, 90, 105), bar(106, 109, 95, 120)])["status"] == "invalid_data"


def test_pivot_confirmation_index():
    candles = [bar(100, h, 90, 100) for h in (101, 102, 110, 103, 104, 105, 106)]
    result = signals.detect_market_structure(candles)
    assert result["swing_highs"][0]["confirmed_index"] == 4


def test_sweep_atr_excludes_current_bar(monkeypatch):
    monkeypatch.setattr(signals, "detect_market_structure", lambda *a: {
        "status": "ok", "swing_highs": [{"price": 110, "time": "a"}], "swing_lows": []
    })
    candles = [bar(100, 105, 95, 100)] * 15 + [bar(100, 115, 95, 100)]
    result = signals.detect_support_resistance_and_liquidity(candles)
    assert result["sweep_validation"]["prior_atr"] == 10
    assert result["sweep_validation"]["penetration_atr"] == 0.5


def test_fvg_zone_metadata():
    result = signals.detect_order_blocks_and_fvg([bar(100, 102, 99, 101), bar(102, 108, 101, 107), bar(108, 111, 105, 110)])
    zone = result["bullish_fvgs"][0]
    assert zone["width_price"] == 3
    assert zone["quality_state"] == "fresh"
