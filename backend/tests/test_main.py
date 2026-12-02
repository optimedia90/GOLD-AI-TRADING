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
    assert payload["market_data"]["status"] == "not_connected"
    assert payload["database"]["status"] == "not_configured"
    assert payload["ai_inference"]["status"] == "not_connected"
    assert payload["news"]["status"] == "not_connected"
    assert payload["broker_execution"]["status"] == "disabled"
    assert payload["broker_execution"]["orders_enabled"] is False
