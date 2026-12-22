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
