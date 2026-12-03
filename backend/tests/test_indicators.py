from datetime import datetime, timedelta, timezone

from app.indicators import calculate_indicators


def _candles(count=260, with_real_volume=True):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    price = 2000.0
    for index in range(count):
        price += 0.15 if index % 3 else -0.04
        rows.append({
            "time": (start + timedelta(minutes=index)).isoformat(),
            "open": price - 0.1,
            "high": price + 0.4,
            "low": price - 0.5,
            "close": price,
            "tick_volume": 100 + index,
            "real_volume": 10 + index if with_real_volume else 0,
        })
    return rows


def test_indicator_engine_returns_requested_ema_macd_adx_and_bollinger():
    result = calculate_indicators(_candles())
    latest = result["indicators"][-1]

    assert result["status"] == "ok"
    for key in ("ema_9", "ema_20", "ema_50", "ema_100", "ema_200"):
        assert latest[key] is not None
    for key in ("rsi_14", "macd", "macd_signal", "macd_histogram", "atr_14", "adx_14"):
        assert latest[key] is not None
    assert latest["bb_upper"] >= latest["bb_middle"] >= latest["bb_lower"]


def test_vwap_requires_positive_broker_real_volume():
    available = calculate_indicators(_candles(with_real_volume=True))
    unavailable = calculate_indicators(_candles(with_real_volume=False))

    assert available["vwap_available"] is True
    assert available["indicators"][-1]["vwap"] is not None
    assert unavailable["vwap_available"] is False
    assert unavailable["indicators"][-1]["vwap"] is None
