from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.historical_data_audit import audit_historical_candles
from app.main import app


client = TestClient(app)


def test_audit_reports_observed_range_and_unclassified_gaps():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(hours=4)
    candles = [
        {"time": start.isoformat(), "open": 2000, "high": 2002, "low": 1999, "close": 2001},
        {"time": (start + timedelta(hours=1)).isoformat(), "open": 2001, "high": 2003, "low": 2000, "close": 2002},
        {"time": (start + timedelta(hours=4)).isoformat(), "open": 2002, "high": 2004, "low": 2001, "close": 2003},
    ]

    report = audit_historical_candles(
        {"status": "ok", "symbol": "XAUUSD", "source": "test MT5", "candles": candles},
        "H1", start, end,
    )

    assert report["quality_status"] == "valid_bars_with_unclassified_gaps"
    assert report["candle_count"] == 3
    assert report["large_gap_count"] == 1
    assert report["range_edges"]["start_edge_observed"] is True
    assert report["range_edges"]["end_edge_observed"] is True
    assert "weekends" in " ".join(report["limitations"])
    assert report["broker_execution"]["orders_enabled"] is False


def test_audit_flags_invalid_ohlc_without_repairing_candles():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = [{
        "time": start.isoformat(), "open": 2000, "high": 1990,
        "low": 1995, "close": 2001,
    }]

    report = audit_historical_candles(
        {"source": "test MT5", "candles": candles}, "H4",
        start, start + timedelta(hours=4),
    )

    assert report["quality_status"] == "invalid"
    assert report["invalid_ohlc_count"] == 1
    assert report["candle_count"] == 1


def test_audit_reports_no_data_explicitly():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    report = audit_historical_candles(
        {"status": "empty", "candles": []}, "H1",
        start, start + timedelta(days=365),
    )

    assert report["quality_status"] == "no_data"
    assert report["candle_count"] == 0
    assert report["first_candle_time"] is None


def test_research_coverage_endpoint_requests_xauusd_h1_history(monkeypatch):
    import app.main as main

    captured = {}

    def fake_history(symbol, timeframe, start, end):
        captured.update(symbol=symbol, timeframe=timeframe, start=start, end=end)
        return {
            "status": "ok", "symbol": symbol, "source": "test MT5",
            "chunks_requested": 41, "chunks_succeeded": 41,
            "candles": [{
                "time": start.isoformat(), "open": 2000,
                "high": 2002, "low": 1999, "close": 2001,
            }],
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    response = client.get("/api/v1/research/data-coverage?timeframe=H1&years=10")

    assert response.status_code == 200
    payload = response.json()
    assert captured["symbol"] == "XAUUSD"
    assert captured["timeframe"] == "H1"
    assert captured["start"].tzinfo is not None
    assert payload["years_requested"] == 10
    assert payload["retrieval"]["chunks_succeeded"] == 41
    assert payload["broker_execution"]["orders_enabled"] is False
    assert "candles" not in payload


def test_research_coverage_endpoint_only_accepts_h1_and_h4():
    response = client.get("/api/v1/research/data-coverage?timeframe=M15&years=10")
    assert response.status_code == 422


def test_research_coverage_endpoint_caps_horizon_at_ten_years():
    response = client.get("/api/v1/research/data-coverage?timeframe=H4&years=11")
    assert response.status_code == 422

def test_audit_does_not_treat_candles_far_before_requested_range_as_start_coverage():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    old_candle_time = start - timedelta(days=30)
    candles = [{
        "time": old_candle_time.isoformat(), "open": 2000,
        "high": 2002, "low": 1999, "close": 2001,
    }]

    report = audit_historical_candles(
        {"source": "test MT5", "candles": candles}, "H1",
        start, start + timedelta(days=1),
    )

    assert report["range_edges"]["start_edge_observed"] is False
    assert report["range_edges"]["end_edge_observed"] is False


def test_audit_does_not_treat_candles_far_after_requested_range_as_end_coverage():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    future_candle_time = start + timedelta(days=30)
    candles = [{
        "time": future_candle_time.isoformat(), "open": 2000,
        "high": 2002, "low": 1999, "close": 2001,
    }]

    report = audit_historical_candles(
        {"source": "test MT5", "candles": candles}, "H1",
        start, start + timedelta(days=1),
    )

    assert report["range_edges"]["start_edge_observed"] is False
    assert report["range_edges"]["end_edge_observed"] is False

