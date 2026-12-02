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


def _structure_candles(high_points, low_points, last_close=100.0):
    candles = []
    for index in range(16):
        close = last_close if index == 15 else 100.0
        candles.append({
            "time": f"2026-12-01T00:{index:02d}:00+00:00",
            "open": close,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
        })
    for index, price in high_points.items():
        candles[index]["high"] = price
    for index, price in low_points.items():
        candles[index]["low"] = price
    candles[-1]["high"] = max(candles[-1]["high"], last_close)
    candles[-1]["low"] = min(candles[-1]["low"], last_close)
    return candles


def test_market_structure_detects_higher_highs_and_higher_lows():
    from app.signals import detect_market_structure

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
    )

    result = detect_market_structure(candles)

    assert result["status"] == "ok"
    assert result["high_structure"] == "HH"
    assert result["low_structure"] == "HL"
    assert result["trend"] == "bullish"


def test_market_structure_detects_lower_highs_and_lower_lows():
    from app.signals import detect_market_structure

    candles = _structure_candles(
        {3: 107.0, 7: 106.0, 11: 105.0},
        {5: 97.0, 9: 96.0, 13: 95.0},
    )

    result = detect_market_structure(candles)

    assert result["high_structure"] == "LH"
    assert result["low_structure"] == "LL"
    assert result["trend"] == "bearish"


def test_market_structure_flags_bullish_break_of_structure():
    from app.signals import detect_market_structure

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
        last_close=108.0,
    )

    result = detect_market_structure(candles)

    assert result["bos"] == {"direction": "bullish", "level": 107.0}


def test_market_structure_requires_enough_candles():
    from app.signals import detect_market_structure

    result = detect_market_structure(_candles(6))

    assert result["status"] == "insufficient_data"
    assert result["trend"] == "unknown"
