from app.signals import generate_signal


def _candles(count=80):
    candles = []
    close = 2300.0
    for index in range(count):
        close += 0.20 if index % 2 == 0 else -0.15
        candles.append({
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": close - 0.02,
            "high": close + 0.35,
            "low": close - 0.35,
            "close": close,
            "tick_volume": 100,
            "spread": 15,
            "real_volume": 0,
        })
    return candles


def test_signal_requires_indicator_warmup():
    result = generate_signal(_candles(20))

    assert result["status"] == "insufficient_data"
    assert result["direction"] == "WAIT"
    assert result["entry"] is None


def test_signal_output_never_claims_ai_prediction_or_trade_execution():
    result = generate_signal(_candles())

    assert result["direction"] in {"BUY", "SELL", "WAIT"}
    assert result["is_ai_prediction"] is False
    assert result["is_trade_recommendation"] is False
    assert "indicators" in result
