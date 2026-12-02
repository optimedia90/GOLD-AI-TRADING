from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint_reports_api_liveness():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "gold-ai-trading-api",
        "version": "0.1.0",
    }


def test_system_status_does_not_claim_unconnected_services_are_online():
    response = client.get("/api/v1/system/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["api"]["status"] == "online"
    assert payload["market_data"]["status"] in {"not_connected", "not_installed", "connected", "terminal_ready"}
    assert payload["database"]["status"] == "not_configured"
    assert payload["ai_inference"]["status"] == "not_connected"
    assert payload["news"]["status"] == "not_connected"
    assert payload["broker_execution"]["status"] == "disabled"
    assert payload["broker_execution"]["orders_enabled"] is False



def test_market_data_rejects_unsupported_timeframe():
    response = client.get("/api/v1/market-data/candles?symbol=XAUUSD&timeframe=M30&count=10")

    assert response.status_code == 422


def test_market_data_candles_endpoint_has_bounded_count():
    response = client.get("/api/v1/market-data/candles?symbol=XAUUSD&timeframe=M15&count=501")

    assert response.status_code == 422
