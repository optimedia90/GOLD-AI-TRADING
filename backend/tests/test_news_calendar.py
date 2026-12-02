import json
from app.news_calendar import assess_news_risk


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
