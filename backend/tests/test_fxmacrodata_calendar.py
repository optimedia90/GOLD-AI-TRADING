import json
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse
from urllib.error import HTTPError

from app import fxmacrodata_calendar


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_fxmacrodata_calendar_uses_public_usd_endpoint_and_normalizes(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["headers"] = request.headers
        return FakeResponse({
            "currency": "USD",
            "data_quality": {"known_source_gap": False, "source_monitoring_complete": True},
            "data": [{
                "announcement_datetime_utc": "2026-12-16T13:30:00+00:00",
                "time_announced": True,
                "event_importance": "high",
                "name": "Consumer Price Index",
                "calendar_event_id": "usd_cpi_1",
                "values": {"previous": "0.2"},
            }],
        })

    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", fake_urlopen)
    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=7, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    query = parse_qs(urlparse(captured["url"]).query)
    assert urlparse(captured["url"]).path == "/v1/calendar/usd"
    assert query == {"start_date": ["2026-12-16"], "end_date": ["2026-12-23"], "limit": ["500"]}
    assert captured["timeout"] == 8
    assert result["status"] == "ok"
    assert result["provider"] == "FXMacroData"
    assert result["events"][0]["currency"] == "USD"
    assert result["events"][0]["impact"] == "high"
    assert result["events"][0]["title"] == "Consumer Price Index"
    assert result["events"][0]["time"] == "2026-12-16T13:30:00+00:00"


def test_fxmacrodata_date_only_or_unknown_impact_makes_feed_partial(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", lambda *args, **kwargs: FakeResponse({
        "data": [{
            "announcement_datetime": "2026-12-16T00:00:00+00:00",
            "announcement_date": "2026-12-16",
            "time_announced": False,
            "event_importance": "high",
            "name": "Date only event",
        }, {
            "announcement_datetime_utc": "2026-12-16T13:30:00+00:00",
            "time_announced": True,
            "event_importance": "unknown",
            "name": "Unknown impact event",
        }],
    }))

    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "partial_unverified"
    assert result["invalid_event_count"] == 1
    assert result["date_only_event_count"] == 1
    assert result["date_only_events"][0]["date"] == "2026-12-16"
    assert result["date_only_events"][0]["time_announced"] is False
    assert "time" not in result["date_only_events"][0]
    assert result["events"] == []


def test_fxmacrodata_known_source_gap_makes_feed_partial(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", lambda *args, **kwargs: FakeResponse({
        "data_quality": {"known_source_gap": True, "source_monitoring_complete": True},
        "data": [{
            "announcement_datetime_utc": "2026-12-16T13:30:00+00:00",
            "time_announced": True,
            "event_importance": "high",
            "name": "Payrolls",
        }],
    }))

    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "partial_unverified"
    assert result["count"] == 1


def test_fxmacrodata_http_error_never_returns_clear_calendar(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})

    def fail(*args, **kwargs):
        raise HTTPError("https://api.fxmacrodata.com/v1/calendar", 429, "limited", {}, None)

    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", fail)
    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "rate_limited"
    assert result["events"] == []


def test_fxmacrodata_provider_event_is_used_by_news_risk_assessment(monkeypatch):
    from app import news_calendar

    monkeypatch.setenv("ECONOMIC_CALENDAR_PROVIDER", "fxmacrodata")
    monkeypatch.setattr(news_calendar, "list_fxmacrodata_calendar_events", lambda **kwargs: {
        "status": "ok",
        "provider": "FXMacroData",
        "events": [{
            "time": "2026-12-16T12:15:00+00:00",
            "currency": "USD",
            "impact": "high",
            "title": "CPI",
        }],
    })

    result = news_calendar.assess_news_risk("2026-12-16T12:00:00+00:00")

    assert result["status"] == "ok"
    assert result["risk"] == "high"
    assert result["provider"] == "FXMacroData"
    assert result["events"][0]["title"] == "CPI"


def test_fxmacrodata_partial_feed_keeps_news_risk_unknown(monkeypatch):
    from app import news_calendar

    monkeypatch.setenv("ECONOMIC_CALENDAR_PROVIDER", "fxmacrodata")
    monkeypatch.setattr(news_calendar, "list_fxmacrodata_calendar_events", lambda **kwargs: {
        "status": "partial_unverified",
        "provider": "FXMacroData",
        "events": [{"time": "2026-12-16T12:15:00+00:00", "currency": "USD",
                    "impact": "high", "title": "CPI"}],
        "message": "Coverage is incomplete.",
    })

    result = news_calendar.assess_news_risk("2026-12-16T12:00:00+00:00")

    assert result["status"] == "partial_unverified"
    assert result["risk"] == "unknown"



def test_calendar_listing_dispatches_to_fxmacrodata(monkeypatch):
    from app import news_calendar

    monkeypatch.setenv("ECONOMIC_CALENDAR_PROVIDER", "fxmacrodata")
    expected = {"status": "ok", "provider": "FXMacroData", "events": []}
    monkeypatch.setattr(news_calendar, "list_fxmacrodata_calendar_events", lambda **kwargs: expected)

    result = news_calendar.list_calendar_events(days_ahead=3)

    assert result is expected


def test_fxmacrodata_partial_response_is_cached_but_remains_unverified(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    calls = {"count": 0}

    def fake_urlopen(*args, **kwargs):
        calls["count"] += 1
        return FakeResponse({
            "data": [{
                "announcement_datetime": "2026-12-16T00:00:00+00:00",
                "time_announced": False,
                "event_importance": "high",
                "name": "Date-only Treasury auction",
            }],
        })

    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", fake_urlopen)
    first = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )
    second = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 1, tzinfo=timezone.utc)
    )

    assert first["status"] == "partial_unverified"
    assert second["status"] == "partial_unverified"
    assert second["cache"] == "hit"
    assert calls["count"] == 1


def test_fxmacrodata_missing_quality_metadata_keeps_feed_unverified(monkeypatch):
    from app import news_calendar

    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", lambda *args, **kwargs: FakeResponse({
        "data": [{
            "announcement_datetime_utc": "2026-12-16T13:30:00+00:00",
            "time_announced": True,
            "event_importance": "high",
            "name": "CPI",
        }],
    }))

    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "partial_unverified"

    monkeypatch.setenv("ECONOMIC_CALENDAR_PROVIDER", "fxmacrodata")
    monkeypatch.setattr(news_calendar, "list_fxmacrodata_calendar_events", lambda **kwargs: result)
    risk = news_calendar.assess_news_risk("2026-12-16T12:00:00+00:00")

    assert risk["status"] == "partial_unverified"
    assert risk["risk"] == "unknown"



def test_fxmacrodata_row_count_mismatch_keeps_feed_partial(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", lambda *args, **kwargs: FakeResponse({
        "data_quality": {
            "known_source_gap": False,
            "source_monitoring_complete": True,
        },
        "total_rows": 2,
        "has_more": False,
        "data": [{
            "announcement_datetime_utc": "2026-12-16T13:30:00+00:00",
            "time_announced": True,
            "event_importance": "high",
            "name": "CPI",
        }],
    }))

    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "partial_unverified"
    assert result["count"] == 1
    assert result["total_rows"] == 2



def test_fxmacrodata_date_only_treasury_auction_is_preserved_without_fake_time(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", lambda *args, **kwargs: FakeResponse({
        "data_quality": {"known_source_gap": False, "source_monitoring_complete": True},
        "total_rows": 1,
        "has_more": False,
        "data": [{
            "announcement_datetime": 1797483600,
            "announcement_date": "2026-12-17",
            "time_announced": False,
            "release_time_status": "not_announced",
            "event_importance": "high",
            "name": "20-Year Bond Reopening Auction",
            "calendar_event_id": "auction-1",
        }],
    }))

    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "partial_unverified"
    assert result["count"] == 0
    assert result["date_only_event_count"] == 1
    assert result["date_only_events"][0]["title"] == "20-Year Bond Reopening Auction"
    assert result["date_only_events"][0]["date"] == "2026-12-17"
    assert "time" not in result["date_only_events"][0]
    assert result["invalid_event_count"] == 0


def test_fxmacrodata_total_rows_mismatch_is_reported_and_keeps_feed_partial(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", lambda *args, **kwargs: FakeResponse({
        "data_quality": {"known_source_gap": False, "source_monitoring_complete": True},
        "total_rows": 38,
        "has_more": False,
        "data": [{
            "announcement_datetime_utc": "2026-12-16T13:30:00+00:00",
            "time_announced": True,
            "event_importance": "high",
            "name": "CPI",
        }],
    }))

    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "partial_unverified"
    assert result["returned_row_count"] == 1
    assert result["total_rows"] == 38
    assert result["row_count_mismatch"] is True


def test_fxmacrodata_missing_time_announced_flag_is_rejected(monkeypatch):
    monkeypatch.setattr(fxmacrodata_calendar, "_CACHE", {})
    monkeypatch.setattr(fxmacrodata_calendar, "urlopen", lambda *args, **kwargs: FakeResponse({
        "data_quality": {"known_source_gap": False, "source_monitoring_complete": True},
        "data": [{
            "announcement_datetime_utc": "2026-12-16T13:30:00+00:00",
            "event_importance": "high",
            "name": "CPI",
        }],
    }))

    result = fxmacrodata_calendar.list_fxmacrodata_calendar_events(
        days_ahead=1, now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "partial_unverified"
    assert result["invalid_event_count"] == 1
    assert result["events"] == []
