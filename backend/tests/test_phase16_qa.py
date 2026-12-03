"""Phase 16.3 final QA invariants for API readiness, security headers and market data safety."""
import math

from fastapi.testclient import TestClient

from app.main import app
from app.phase15_validation import _valid_candles

client = TestClient(app)


def test_readiness_reports_database_and_keeps_execution_disabled():
    response = client.get("/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["database"]["status"] == "connected"
    assert payload["database"]["integrity"] == "ok"
    assert payload["broker_execution"] == {"enabled": False, "orders_enabled": False}


def test_api_security_headers_are_present():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"


def test_invalid_api_query_returns_stable_validation_envelope():
    response = client.get("/api/v1/market-data/candles?symbol=XAUUSD&timeframe=M15&count=not-a-number")
    assert response.status_code == 422
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["error"]["code"] == "request_validation_error"
    assert payload["error"]["fields"]


def test_infrastructure_and_metrics_never_enable_broker_orders():
    infrastructure = client.get("/api/v1/system/infrastructure")
    metrics = client.get("/api/v1/system/metrics")
    assert infrastructure.status_code == 200
    assert metrics.status_code == 200
    assert infrastructure.json()["broker_execution"] == {"enabled": False, "orders_enabled": False}
    assert metrics.json()["broker_execution"] == {"enabled": False, "orders_enabled": False}


def test_candle_validation_drops_nonfinite_invalid_and_duplicate_rows():
    candles = [
        {"time": "2026-12-01T00:00:00+00:00", "open": 100, "high": 103, "low": 99, "close": 102},
        {"time": "2026-12-01T00:00:00+00:00", "open": 100, "high": 103, "low": 99, "close": 102},
        {"time": "2026-12-01T00:01:00+00:00", "open": 100, "high": 99, "low": 98, "close": 102},
        {"time": "2026-12-01T00:02:00+00:00", "open": 100, "high": math.inf, "low": 99, "close": 101},
        {"time": "2026-12-01T00:03:00+00:00", "open": 100, "high": 104, "low": 98, "close": 103},
    ]
    result = _valid_candles(candles)
    assert [row["time"] for row in result] == [
        "2026-12-01T00:00:00+00:00",
        "2026-12-01T00:03:00+00:00",
    ]
    assert all(math.isfinite(value) for row in result for key, value in row.items() if key != "time")
    assert all(row["high"] >= max(row["open"], row["close"], row["low"]) for row in result)
    assert all(row["low"] <= min(row["open"], row["close"], row["high"]) for row in result)
