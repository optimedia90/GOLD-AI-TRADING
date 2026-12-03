import json
from datetime import datetime, timezone

from app import news_calendar
from app.news_calendar import assess_news_risk, _assess_events, _normalize_free_events


def test_free_calendar_normalizes_official_release_fields():
    payload = {"data": [{
        "source": "bls", "eventName": "Consumer Price Index",
        "importance": "high", "scheduledAt": "2026-12-10T13:30:00Z",
        "canonicalUrl": "https://example.com/cpi",
    }]}
    events = _normalize_free_events(payload)
    assert events[0]["title"] == "Consumer Price Index"
    assert events[0]["impact"] == "high"
    assert events[0]["currency"] == "USD"


def test_free_calendar_marks_nearby_high_impact_event():
    stamp = datetime(2026, 12, 10, 13, 20, tzinfo=timezone.utc)
    events = [{"time": "2026-12-10T13:30:00Z", "title": "CPI",
               "impact": "high", "agency": "bls"}]
    result = _assess_events(events, stamp, 30, "test free calendar")
    assert result["status"] == "ok"
    assert result["risk"] == "high"
    assert result["events"][0]["minutes_from_candle"] == 10.0


def test_incomplete_free_calendar_never_returns_clearance():
    stamp = datetime(2026, 12, 10, 13, 20, tzinfo=timezone.utc)
    result = _assess_events([], stamp, 30, "test", complete=False)
    assert result["status"] == "partial"
    assert result["risk"] == "unknown"


def test_local_json_calendar_remains_available(tmp_path, monkeypatch):
    path = tmp_path / "calendar.json"
    path.write_text(json.dumps({"events": [{
        "time": "2026-12-02T12:15:00+00:00", "currency": "USD",
        "impact": "high", "title": "Inflation release",
    }]}), encoding="utf-8")
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))
    result = assess_news_risk("2026-12-02T12:00:00+00:00")
    assert result["status"] == "ok"
    assert result["risk"] == "high"
    assert result["source"] == "local JSON calendar"


def test_invalid_local_calendar_returns_unknown_not_clearance(tmp_path, monkeypatch):
    path = tmp_path / "invalid.json"
    path.write_text("{broken", encoding="utf-8")
    monkeypatch.setenv("ECONOMIC_CALENDAR_JSON", str(path))
    result = assess_news_risk("2026-12-02T12:00:00+00:00")
    assert result["status"] == "error"
    assert result["risk"] == "unknown"


def test_free_calendar_uses_no_api_key_and_caches_response(monkeypatch):
    monkeypatch.delenv("ECONOMIC_CALENDAR_JSON", raising=False)
    news_calendar._cache.update({"key": None, "expires": 0.0, "payload": None, "etag": None})
    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {
        "updatedAt": now.isoformat(),
        "data": [{
            "source": "bls", "eventName": "US CPI", "importance": "high",
            "scheduledAt": now.isoformat(), "canonicalUrl": "https://www.bls.gov/",
        }],
    }

    class FakeHeaders(dict):
        pass

    class FakeResponse:
        headers = FakeHeaders({"ETag": '"test-etag"'})
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps(payload).encode()

    calls = []
    def fake_urlopen(request, timeout):
        calls.append(request)
        return FakeResponse()

    monkeypatch.setattr(news_calendar, "urlopen", fake_urlopen)
    first = assess_news_risk(now.isoformat())
    second = assess_news_risk(now.isoformat())
    assert first["status"] == "ok"
    assert first["risk"] == "high"
    assert first["source"] == "XOOMAR free official-source calendar"
    assert second["status"] == "ok"
    assert len(calls) == 1
    assert "X-Api-Key" not in calls[0].headers


def test_stale_free_calendar_never_clears_news(monkeypatch):
    monkeypatch.delenv("ECONOMIC_CALENDAR_JSON", raising=False)
    monkeypatch.setattr(news_calendar, "_fetch_free_calendar", lambda stamp: {
        "updatedAt": "2020-01-01T00:00:00Z", "data": [],
    })
    result = assess_news_risk("2026-12-02T12:00:00+00:00")
    assert result["status"] == "stale"
    assert result["risk"] == "unknown"
