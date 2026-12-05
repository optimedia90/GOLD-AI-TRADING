from datetime import datetime, timezone

from app.market_sessions import get_market_session


def test_london_new_york_overlap_is_detected_with_dst_aware_zones():
    result = get_market_session(datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc))

    assert result["status"] == "open"
    assert result["session"] == "London / New York Overlap"
    assert result["active_sessions"] == ["London", "New York"]
    assert "daylight-saving" in result["timezone_basis"]


def test_asia_session_detects_sydney_and_tokyo():
    result = get_market_session(datetime(2026, 12, 7, 2, 0, tzinfo=timezone.utc))

    assert result["status"] == "open"
    assert result["session"] == "Asia"
    assert set(result["active_sessions"]) == {"Sydney", "Tokyo"}


def test_forex_weekend_close_uses_new_york_friday_cutoff():
    result = get_market_session(datetime(2026, 12, 4, 22, 30, tzinfo=timezone.utc))

    assert result["status"] == "closed"
    assert result["session"] == "Market Closed"
    assert result["active_sessions"] == []


def test_forex_market_remains_closed_before_sunday_new_york_open():
    result = get_market_session(datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc))

    assert result["status"] == "closed"
    assert result["session"] == "Market Closed"


def test_session_rejects_naive_datetime():
    try:
        get_market_session(datetime(2026, 12, 7, 14, 0))
    except ValueError as exc:
        assert "timezone-aware" in str(exc)
    else:
        raise AssertionError("naive datetime should be rejected")
