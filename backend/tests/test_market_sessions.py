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


def test_session_overlap_is_explicitly_distinguished_from_single_session():
    result = get_market_session(datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc))

    assert result["status"] == "open"
    assert result["session_state"] == "overlap"
    assert result["session"] == "London / New York Overlap"
    assert result["market_status_label"] == "Indicative FX market open"


def test_session_open_boundary_is_inclusive_and_close_boundary_is_exclusive():
    opening = get_market_session(datetime(2026, 12, 7, 8, 0, tzinfo=timezone.utc))
    closing = get_market_session(datetime(2026, 12, 7, 17, 0, tzinfo=timezone.utc))

    assert "London" in opening["active_sessions"]
    assert "London" not in closing["active_sessions"]


def test_local_clocks_are_available_even_when_global_fx_market_is_closed():
    result = get_market_session(datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc))

    assert result["status"] == "closed"
    assert set(result["local_session_times"]) == {"Sydney", "Tokyo", "London", "New York"}
    assert result["session_state"] == "closed"


def test_new_york_session_uses_summer_dst_offset():
    result = get_market_session(datetime(2026, 7, 6, 13, 0, tzinfo=timezone.utc))

    assert result["status"] == "open"
    assert "New York" in result["active_sessions"]
    assert result["new_york_time"].endswith("-04:00")
