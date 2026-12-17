import json
from datetime import datetime, timezone
from urllib.error import HTTPError
from io import BytesIO

from app import fmp_calendar


def test_fmp_calendar_normalizes_events_and_caches(monkeypatch):
    fmp_calendar._CACHE.clear()
    monkeypatch.setenv("FMP_API_KEY", "test-key")
    payload = [{
        "date": "2026-12-09 13:30:00", "country": "US",
        "event": "CPI", "currency": "USD", "impact": "High",
        "previous": 2.8, "estimate": 2.9, "actual": None,
    }]
    calls = []

    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps(payload).encode()

    def fake_urlopen(request, timeout):
        calls.append((request.full_url, timeout))
        return Response()

    monkeypatch.setattr(fmp_calendar, "urlopen", fake_urlopen)
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)

    first = fmp_calendar.list_fmp_calendar_events(1, now)
    second = fmp_calendar.list_fmp_calendar_events(1, now)

    assert first["status"] == "ok"
    assert first["provider"] == "FMP"
    assert first["events"][0]["time"] == "2026-12-09T13:30:00+00:00"
    assert first["events"][0]["forecast"] == 2.9
    assert second["cache"] == "hit"
    assert len(calls) == 1


def test_fmp_calendar_missing_key_is_not_configured(monkeypatch):
    monkeypatch.delenv("FMP_API_KEY", raising=False)
    result = fmp_calendar.list_fmp_calendar_events()
    assert result["status"] == "not_configured"
    assert result["events"] == []


def test_fmp_basic_plan_restriction_is_not_clear_calendar(monkeypatch):
    fmp_calendar._CACHE.clear()
    monkeypatch.setenv("FMP_API_KEY", "test-key")

    def denied(request, timeout):
        raise HTTPError(request.full_url, 402, "Plan restricted", {}, BytesIO(b"upgrade required"))

    monkeypatch.setattr(fmp_calendar, "urlopen", denied)
    result = fmp_calendar.list_fmp_calendar_events()

    assert result["status"] == "plan_restricted"
    assert result["http_status"] == 402
    assert result["events"] == []


def test_fmp_invalid_events_are_counted_and_not_included(monkeypatch):
    fmp_calendar._CACHE.clear()
    monkeypatch.setenv("FMP_API_KEY", "test-key")

    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps([
                {"date": "2026-12-09 13:30:00", "event": "CPI",
                 "currency": "USD", "impact": "High"},
                {"date": "bad-date", "event": "Bad", "currency": "USD", "impact": "High"},
            ]).encode()

    monkeypatch.setattr(fmp_calendar, "urlopen", lambda request, timeout: Response())
    result = fmp_calendar.list_fmp_calendar_events(
        1, datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    )

    assert result["status"] == "partial_unverified"
    assert result["count"] == 1
    assert result["invalid_event_count"] == 1
    assert "risk remains unknown" in result["message"]


def test_fmp_partial_calendar_keeps_news_risk_unknown(monkeypatch):
    from app import news_calendar

    monkeypatch.setenv("ECONOMIC_CALENDAR_PROVIDER", "fmp")
    monkeypatch.setattr(news_calendar, "list_fmp_calendar_events", lambda **kwargs: {
        "status": "partial_unverified",
        "provider": "FMP",
        "events": [{
            "time": "2026-12-09T12:15:00+00:00",
            "currency": "USD",
            "impact": "high",
            "title": "CPI",
        }],
        "message": "Invalid event rows were excluded.",
    })

    result = news_calendar.assess_news_risk("2026-12-09T12:00:00+00:00")

    assert result["status"] == "partial_unverified"
    assert result["risk"] == "unknown"
