from datetime import datetime, timezone

from app.candle_utils import get_completed_candles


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
