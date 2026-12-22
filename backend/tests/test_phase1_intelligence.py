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


def test_prior_atr_excludes_evaluated_bar():
    candles = [bar(100, 105, 95, 100)] * 15 + [bar(100, 150, 50, 100)]
    assert signals.prior_atr(candles, 15) == 10
    assert signals.prior_atr(candles, 14) is None


def test_tiny_sweep_is_weak(monkeypatch):
    monkeypatch.setattr(signals, "detect_market_structure", lambda *a: {
        "status": "ok", "swing_highs": [{"price": 110, "time": "a"}], "swing_lows": []
    })
    candles = [bar(100, 105, 95, 100)] * 15 + [bar(100, 110.5, 95, 100)]
    assert signals.detect_support_resistance_and_liquidity(candles)["sweep_validation"]["status"] == "weak"


def test_weak_zone_excluded():
    assert not signals._is_eligible_confluence_zone({
        "age_bars": 1, "mitigation_percent": 0, "strength_status": "weak"
    })


def test_level_clusters_do_not_chain():
    result = signals.cluster_levels([{"price": p} for p in (100, 101, 102)], 1)
    assert [g["touches"] for g in result] == [2, 1]


def test_regime_requires_history():
    assert signals.detect_market_regime([bar(100, 105, 95, 100)] * 15)["status"] == "insufficient_data"


def test_flat_structure_regime():
    assert signals.detect_market_regime([bar(100, 105, 95, 100)] * 40)["label"] == "ranging"


def test_strategy_alignment_missing_data():
    assert not signals.strategy_alignment({}, "BUY", "continuation")["aligned"]


def test_strategy_alignment_distinguishes_reversal():
    rows = {tf: {"status": "ok", "trend": "bullish", "last_completed_candle_time": "t"}
            for tf in ("M5", "M15", "H1", "H4")}
    assert signals.strategy_alignment(rows, "BUY", "continuation")["aligned"]
    rows["H4"]["trend"] = "bearish"
    rows["M15"]["mss"] = {"direction": "bullish"}
    assert signals.strategy_alignment(rows, "BUY", "reversal")["aligned"]
    assert not signals.strategy_alignment(rows, "BUY", "continuation")["aligned"]


def test_weak_fvg_impulse_excluded():
    assert not signals._is_eligible_confluence_zone({
        "age_bars": 1, "mitigation_percent": 0, "impulse_validation": "weak"
    })


def test_swing_range_outside_price(monkeypatch):
    monkeypatch.setattr(signals, "detect_market_structure", lambda *a: {
        "swing_highs": [{"price": 110}], "swing_lows": [{"price": 90}]
    })
    result = signals.detect_premium_discount([bar(100, 120, 95, 115)])
    assert result["range_source"] == "confirmed_swings"
    assert result["outside_range"]


def test_master_rejects_ambiguous_sweep():
    from app.master_decision import apply_master_decision
    result = apply_master_decision({"direction": "BUY", "market_structure": {
        "bos_validation": {"status": "confirmed"}}, "support_resistance_liquidity": {
        "sweep_validation": {"status": "ambiguous"}}}, {}, {})
    assert not result["master_decision"]["checks"]["smc_events_not_weak"]
    assert result["direction"] == "WAIT"


def test_live_validation_fresh_stale_and_future():
    from datetime import datetime, timezone, timedelta
    from app.candle_utils import validate_live_candles
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    def row(minutes):
        return {**bar(100, 105, 95, 100), "time": (now + timedelta(minutes=minutes)).isoformat()}
    assert validate_live_candles([row(-15), row(0)], "M15", now)["status"] == "fresh"
    assert validate_live_candles([row(-45)], "M15", now)["status"] == "stale"
    assert validate_live_candles([row(-15), row(1)], "M15", now)["status"] == "invalid"
    assert validate_live_candles([row(-15), row(-15)], "M15", now)["status"] == "invalid"


def test_live_validation_invalid_ohlc():
    from datetime import datetime, timezone
    from app.candle_utils import validate_live_candles
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    row = {**bar(100, 99, 95, 100), "time": "2026-01-01T11:45:00Z"}
    assert validate_live_candles([row], "M15", now)["status"] == "invalid"


def test_confirmed_pivot_not_visible_before_right_bars():
    candles = [bar(100, h, 90, 100) for h in (101,102,110,103,104,105,106)]
    assert not signals.detect_market_structure(candles[:4])["swing_highs"]
    result = signals.detect_market_structure(candles)
    assert result["swing_highs"][0]["confirmed_index"] == 4
