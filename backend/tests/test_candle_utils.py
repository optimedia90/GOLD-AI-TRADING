from datetime import datetime, timedelta, timezone

from app.candle_utils import get_completed_candles
from app.signals import generate_signal


def test_completed_candle_helper_keeps_last_bar_after_weekend_close():
    candles = [{"time": "2026-12-11T22:00:00+00:00"}, {"time": "2026-12-11T23:00:00+00:00"}]
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

    assert get_completed_candles(candles, "H1", now=now) == candles


def test_completed_candle_helper_excludes_current_forming_bar():
    candles = [{"time": "2026-12-13T11:00:00+00:00"}, {"time": "2026-12-13T12:00:00+00:00"}]
    now = datetime(2026, 12, 13, 12, 30, tzinfo=timezone.utc)

    assert get_completed_candles(candles, "H1", now=now) == candles[:1]


def test_completed_candle_helper_fails_closed_for_naive_timestamp():
    candles = [{"time": "2026-12-13T09:00:00+00:00"}, {"time": "2026-12-13T10:00:00"}]
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

    assert get_completed_candles(candles, "H1", now=now) == candles[:1]


def test_generate_signal_can_assess_last_known_completed_candle():
    candles = []
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    price = 2300.0
    for index in range(40):
        close = price + (0.2 if index % 2 == 0 else -0.1)
        candles.append({
            "time": (start + timedelta(hours=index)).isoformat(),
            "open": price, "high": max(price, close) + 0.5,
            "low": min(price, close) - 0.5, "close": close,
        })
        price = close
    current = generate_signal(candles, forming_candle_present=False)
    previous = generate_signal(candles)

    assert current["candle_time"] == candles[-1]["time"]
    assert previous["candle_time"] == candles[-2]["time"]
