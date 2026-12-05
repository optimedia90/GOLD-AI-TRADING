from datetime import datetime, timedelta, timezone

import pytest

from app.mt5_market_data import assess_tick_freshness


NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


def test_tick_is_fresh_within_threshold():
    result = assess_tick_freshness(4200.1, 4200.3, NOW - timedelta(seconds=30), now=NOW)

    assert result["status"] == "fresh"
    assert result["is_fresh"] is True
    assert result["age_seconds"] == 30


def test_tick_is_stale_after_threshold():
    result = assess_tick_freshness(4200.1, 4200.3, NOW - timedelta(seconds=121), now=NOW)

    assert result["status"] == "stale"
    assert result["is_fresh"] is False
    assert result["max_age_seconds"] == 120


@pytest.mark.parametrize(
    ("bid", "ask"),
    [(0, 4200.3), (-1, 4200.3), (4200.3, 4200.1), (float("nan"), 4200.3), (4200.1, float("inf"))],
)
def test_tick_rejects_invalid_quote_prices(bid, ask):
    result = assess_tick_freshness(bid, ask, NOW, now=NOW)

    assert result["status"] == "invalid"
    assert result["is_fresh"] is False


def test_tick_rejects_naive_timestamp():
    result = assess_tick_freshness(4200.1, 4200.3, datetime(2026, 12, 5, 12, 0), now=NOW)

    assert result["status"] == "invalid"
    assert "timezone-aware" in result["reason"]


def test_tick_rejects_timestamp_too_far_in_future():
    result = assess_tick_freshness(4200.1, 4200.3, NOW + timedelta(seconds=10), now=NOW)

    assert result["status"] == "invalid"
    assert "future" in result["reason"]


def test_naive_current_time_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        assess_tick_freshness(4200.1, 4200.3, NOW, now=datetime(2026, 12, 5, 12, 0))
