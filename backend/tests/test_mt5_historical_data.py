from datetime import datetime, timezone
from types import SimpleNamespace

from app import mt5_market_data


def test_historical_loader_rejects_naive_datetime():
    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15", datetime(2025, 1, 1), datetime(2025, 1, 2, tzinfo=timezone.utc)
    )

    assert result["status"] == "invalid_date_range"


def test_historical_loader_rejects_reversed_date_range():
    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15",
        datetime(2025, 1, 2, tzinfo=timezone.utc),
        datetime(2025, 1, 1, tzinfo=timezone.utc),
    )

    assert result["status"] == "invalid_date_range"


def test_historical_loader_sorts_and_deduplicates_mt5_rates(monkeypatch):
    rates = [
        {"time": 1735689660, "open": 2, "high": 3, "low": 1, "close": 2.5, "tick_volume": 20, "spread": 10, "real_volume": 0},
        {"time": 1735689600, "open": 1, "high": 2, "low": 0, "close": 1.5, "tick_volume": 10, "spread": 8, "real_volume": 0},
        {"time": 1735689600, "open": 1, "high": 2, "low": 0, "close": 1.6, "tick_volume": 11, "spread": 8, "real_volume": 0},
    ]
    fake = SimpleNamespace(
        TIMEFRAME_M15=15,
        initialize=lambda: True,
        shutdown=lambda: None,
        symbol_select=lambda symbol, enabled: True,
        copy_rates_range=lambda *args: rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)

    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15",
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 1, 2, tzinfo=timezone.utc),
    )

    assert result["status"] == "ok"
    assert result["count"] == 2
    assert result["candles"][0]["close"] == 1.6
    assert result["candles"][0]["time"] < result["candles"][1]["time"]
    assert result["timezone"] == "UTC"
