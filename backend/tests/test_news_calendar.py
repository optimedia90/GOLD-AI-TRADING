import json
import os
from datetime import datetime, timezone

from app.news_calendar import assess_news_risk, list_calendar_events


def test_calendar_unconfigured_is_explicitly_unavailable(monkeypatch):
    monkeypatch.delenv("ECONOMIC_CALENDAR_JSON", raising=False)
    result = assess_news_risk("2026-12-02T12:00:00+00:00")
    assert result["status"] == "unavailable"
    assert result["risk"] == "unknown"


def test_calendar_flags_nearby_high_impact_usd_event(tmp_path, monkeypatch):
    path = tmp_path / "calendar.json"
    path.write_text(json.dumps({"events": [
        {"time": "2026-12-02T12:15:00+00:00", "currency": "USD",
         "impact": "high", "title": "Inflation release"},
        {"time": "2026-12-02T12:10:00+00:00", "currency": "EUR",
         "impact": "high", "title": "Euro event"},
        {"time": "2026-12-02T14:00:00+00:00", "currency": "USD",
         "impact": "high", "title": "Outside window"},
    ]}), encoding="utf-8")
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))

    result = assess_news_risk("2026-12-02T12:00:00+00:00")

    assert result["status"] == "ok"
    assert result["risk"] == "high"
    assert len(result["events"]) == 1
    assert result["events"][0]["title"] == "Inflation release"


def test_calendar_invalid_feed_returns_error_not_clearance(tmp_path, monkeypatch):
    path = tmp_path / "invalid.json"
    path.write_text("{broken", encoding="utf-8")
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))
    result = assess_news_risk("2026-12-02T12:00:00+00:00")
    assert result["status"] == "error"
    assert result["risk"] == "unknown"


def test_calendar_listing_returns_only_valid_events_and_reports_freshness(tmp_path, monkeypatch):
    path = tmp_path / "calendar.json"
    path.write_text(json.dumps({"events": [
        {"time": "2026-12-03T12:30:00+00:00", "currency": "USD",
         "impact": "high", "title": "CPI", "forecast": "0.2%"},
        {"time": "2026-12-20T12:30:00+00:00", "currency": "USD",
         "impact": "high", "title": "Outside horizon"},
        {"time": "invalid", "currency": "USD", "impact": "high", "title": "Bad time"},
    ]}), encoding="utf-8")
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))
    monkeypatch.setenv("ECONOMIC_CALENDAR_MAX_AGE_HOURS", "100000")
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

    result = list_calendar_events(days_ahead=7, now=now)

    assert result["status"] == "ok"
    assert result["count"] == 1
    assert result["invalid_event_count"] == 1
    assert result["events"][0]["title"] == "CPI"
    assert result["events"][0]["forecast"] == "0.2%"


def test_calendar_listing_marks_old_file_stale(tmp_path, monkeypatch):
    path = tmp_path / "calendar.json"
    path.write_text(json.dumps({"events": []}), encoding="utf-8")
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))
    monkeypatch.setenv("ECONOMIC_CALENDAR_MAX_AGE_HOURS", "1")
    now = datetime.now(timezone.utc)
    old_time = now.timestamp() - 7200
    os.utime(path, (old_time, old_time))

    result = list_calendar_events(days_ahead=7, now=now)

    assert result["status"] == "stale"
    assert result["count"] == 0


def test_calendar_listing_unconfigured_is_not_event_free(monkeypatch):
    monkeypatch.delenv("ECONOMIC_CALENDAR_JSON", raising=False)

    result = list_calendar_events()

    assert result["status"] == "not_configured"
    assert result["events"] == []


def test_stale_calendar_is_unknown_risk_not_a_clear_window(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    import os

    path = tmp_path / "calendar.json"
    path.write_text(json.dumps({"events": []}), encoding="utf-8")
    now = datetime.now(timezone.utc)
    old_time = now.timestamp() - 7200
    os.utime(path, (old_time, old_time))
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))
    monkeypatch.setenv("ECONOMIC_CALENDAR_MAX_AGE_HOURS", "1")

    result = assess_news_risk(now.isoformat())

    assert result["status"] == "stale"
    assert result["risk"] == "unknown"


def test_fmp_empty_calendar_keeps_news_risk_unknown(monkeypatch):
    from app import news_calendar

    monkeypatch.setenv("ECONOMIC_CALENDAR_PROVIDER", "fmp")
    monkeypatch.setattr(news_calendar, "list_fmp_calendar_events", lambda **kwargs: {
        "status": "ok", "provider": "FMP", "events": [], "count": 0,
    })

    result = assess_news_risk("2026-12-09T12:00:00+00:00")

    assert result["status"] == "empty_unverified"
    assert result["risk"] == "unknown"



def test_fmp_uses_existing_finance_calendar_api_key_name(monkeypatch):
    from urllib.parse import parse_qs, urlparse
    from app import fmp_calendar

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"[]"

    monkeypatch.delenv("FMP_API_KEY", raising=False)
    monkeypatch.setenv("FINANCE_CALENDAR_API_KEY", "test-fmp-key")
    monkeypatch.setattr(fmp_calendar, "_CACHE", {})
    captured = {}

    def fake_urlopen(request, timeout):
        captured["query"] = parse_qs(urlparse(request.full_url).query)
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(fmp_calendar, "urlopen", fake_urlopen)

    result = fmp_calendar.list_fmp_calendar_events(
        days_ahead=1,
        now=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc),
    )

    assert result["status"] == "ok"
    assert captured["query"]["apikey"] == ["test-fmp-key"]
    assert captured["timeout"] == 8



def test_fxmacrodata_partial_feed_exposes_date_only_high_impact_without_clearing_risk(monkeypatch):
    from app import news_calendar

    monkeypatch.setenv("ECONOMIC_CALENDAR_PROVIDER", "fxmacrodata")
    monkeypatch.setattr(news_calendar, "list_fxmacrodata_calendar_events", lambda **kwargs: {
        "status": "partial_unverified",
        "provider": "FXMacroData",
        "message": "Provider row count mismatch.",
        "events": [],
        "date_only_events": [{
            "date": "2026-12-17",
            "currency": "USD",
            "impact": "high",
            "title": "20-Year Bond Reopening Auction",
            "time_announced": False,
            "release_time_status": "not_announced",
        }],
    })

    result = assess_news_risk("2026-12-17T12:00:00+00:00")

    assert result["status"] == "partial_unverified"
    assert result["risk"] == "unknown"
    assert result["observed_risk"] == "high"
    assert result["date_only_events"][0]["title"] == "20-Year Bond Reopening Auction"
    assert result["date_only_events"][0]["time_announced"] is False
    assert "time" not in result["date_only_events"][0]
    assert result["events"] == []


def test_fxmacrodata_partial_feed_keeps_exact_time_and_date_only_observations_separate(monkeypatch):
    from app import news_calendar

    monkeypatch.setenv("ECONOMIC_CALENDAR_PROVIDER", "fxmacrodata")
    monkeypatch.setattr(news_calendar, "list_fxmacrodata_calendar_events", lambda **kwargs: {
        "status": "partial_unverified",
        "provider": "FXMacroData",
        "message": "Provider row count mismatch.",
        "events": [{
            "time": "2026-12-17T12:10:00+00:00",
            "currency": "USD",
            "impact": "high",
            "title": "Core PCE",
            "time_announced": True,
        }],
        "date_only_events": [{
            "date": "2026-12-17",
            "currency": "USD",
            "impact": "medium",
            "title": "Treasury Bill Auction",
            "time_announced": False,
            "release_time_status": "not_announced",
        }],
    })

    result = assess_news_risk("2026-12-17T12:00:00+00:00")

    assert result["status"] == "partial_unverified"
    assert result["risk"] == "unknown"
    assert result["observed_risk"] == "high"
    assert result["events"][0]["title"] == "Core PCE"
    assert result["events"][0]["minutes_from_candle"] == 10.0
    assert result["date_only_events"][0]["title"] == "Treasury Bill Auction"
    assert "time" not in result["date_only_events"][0]
