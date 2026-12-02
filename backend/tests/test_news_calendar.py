import json
from datetime import datetime, timezone

import pytest

from app import news_calendar
from app.news_calendar import assess_news_risk


def test_calendar_unconfigured_is_explicitly_unavailable(monkeypatch):
    monkeypatch.delenv("ECONOMIC_CALENDAR_JSON", raising=False)
    monkeypatch.delenv("FINANCE_CALENDAR_API_KEY", raising=False)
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
    monkeypatch.delenv("FINANCE_CALENDAR_API_KEY", raising=False)
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))

    result = assess_news_risk("2026-12-02T12:00:00+00:00")

    assert result["status"] == "ok"
    assert result["risk"] == "high"
    assert len(result["events"]) == 1
    assert result["events"][0]["title"] == "Inflation release"


def test_calendar_invalid_feed_returns_error_not_clearance(tmp_path, monkeypatch):
    path = tmp_path / "invalid.json"
    path.write_text("{broken", encoding="utf-8")
    monkeypatch.delenv("FINANCE_CALENDAR_API_KEY", raising=False)
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))
    result = assess_news_risk("2026-12-02T12:00:00+00:00")
    assert result["status"] == "error"
    assert result["risk"] == "unknown"


def test_finance_calendar_api_maps_high_impact_usd_event(monkeypatch):
    monkeypatch.setenv("FINANCE_CALENDAR_API_KEY", "test-secret")
    monkeypatch.delenv("ECONOMIC_CALENDAR_JSON", raising=False)
    news_calendar._calendar_cache.update({"key": None, "expires": 0.0, "payload": None})
    now = datetime.now(timezone.utc).replace(microsecond=0)
    event_time = now.isoformat()
    payload = {
        "from": now.date().isoformat(), "to": now.date().isoformat(),
        "count": 1, "truncated": False, "more_on_paid_plans": 0,
        "events": [{
            "id": "test-event", "series_code": "us-cpi", "name": "US CPI",
            "country": "US", "category": "economic-indicators", "impact": "high",
            "date": now.date().isoformat(), "release_at_utc": event_time,
            "time_precision": "minute", "all_day": False, "status": "confirmed",
            "source_url": "https://www.bls.gov/",
        }],
    }

    class FakeResponse:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps(payload).encode()

    captured = {}
    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = request.headers
        return FakeResponse()

    monkeypatch.setattr(news_calendar, "urlopen", fake_urlopen)
    result = assess_news_risk(event_time)

    assert result["status"] == "ok"
    assert result["risk"] == "high"
    assert result["source"] == "Finance Calendar API"
    assert result["events"][0]["title"] == "US CPI"
    assert "pair=XAUUSD" in captured["url"]
    assert "test-secret" not in captured["url"]


def test_finance_calendar_incomplete_response_never_clears_news(monkeypatch):
    monkeypatch.setenv("FINANCE_CALENDAR_API_KEY", "test-secret")
    news_calendar._calendar_cache.update({"key": None, "expires": 0.0, "payload": None})
    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {"events": [], "truncated": True, "more_on_paid_plans": 2}

    class FakeResponse:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps(payload).encode()

    monkeypatch.setattr(news_calendar, "urlopen", lambda request, timeout: FakeResponse())
    result = assess_news_risk(now.isoformat())
    assert result["status"] == "partial"
    assert result["risk"] == "unknown"


def test_finance_calendar_missing_release_time_is_not_clearance(monkeypatch):
    monkeypatch.setenv("FINANCE_CALENDAR_API_KEY", "test-secret")
    news_calendar._calendar_cache.update({"key": None, "expires": 0.0, "payload": None})
    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {"events": [{
        "name": "FOMC decision", "country": "US", "impact": "high",
        "date": now.date().isoformat(), "release_at_utc": None, "all_day": True,
    }], "truncated": False, "more_on_paid_plans": 0}

    class FakeResponse:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps(payload).encode()

    monkeypatch.setattr(news_calendar, "urlopen", lambda request, timeout: FakeResponse())
    result = assess_news_risk(now.isoformat())
    assert result["risk"] == "unknown"
    assert result["uncertain_events"]
