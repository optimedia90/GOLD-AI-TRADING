from fastapi.testclient import TestClient

from app.main import app
from app import main, paper_trading


client = TestClient(app)


def _fresh_tick():
    return {
        "status": "ok", "bid": 2000.0, "ask": 2000.2, "spread": 0.2,
        "time": "2026-12-05T10:00:00+00:00",
        "freshness": {"is_fresh": True, "status": "fresh", "age_seconds": 1},
    }


def test_paper_api_opens_and_closes_only_simulated_positions(tmp_path, monkeypatch):
    monkeypatch.setattr(paper_trading, "_db_path", lambda: tmp_path / "paper.db")
    paper_trading.init_paper_account()
    monkeypatch.setattr(main, "get_tick", lambda symbol: _fresh_tick())
    opened = client.post("/api/v1/paper-trading/positions", json={
        "direction": "BUY", "stop_loss": 1996, "take_profit": 2010,
    })
    assert opened.status_code == 200
    payload = opened.json()
    assert payload["position"]["lot"] == 0.01
    assert payload["fill"]["price"] == 2000.2
    assert payload["execution_mode"] == "simulated_only"
    assert payload["broker_orders_enabled"] is False
    position_id = payload["position"]["id"]
    closed = client.post(f"/api/v1/paper-trading/positions/{position_id}/close")
    assert closed.status_code == 200
    assert closed.json()["position"]["status"] == "closed"


def test_paper_api_refuses_to_open_without_fresh_market_quote(tmp_path, monkeypatch):
    monkeypatch.setattr(paper_trading, "_db_path", lambda: tmp_path / "paper.db")
    paper_trading.init_paper_account()
    stale = _fresh_tick()
    stale["freshness"] = {"is_fresh": False, "status": "stale", "age_seconds": 900}
    monkeypatch.setattr(main, "get_tick", lambda symbol: stale)
    response = client.post("/api/v1/paper-trading/positions", json={
        "direction": "BUY", "stop_loss": 1995, "take_profit": 2010,
    })
    assert response.status_code == 409
    assert client.get("/api/v1/paper-trading/positions").json()["positions"] == []


def test_paper_account_endpoint_never_reports_broker_execution_enabled(tmp_path, monkeypatch):
    monkeypatch.setattr(paper_trading, "_db_path", lambda: tmp_path / "paper.db")
    paper_trading.init_paper_account()
    monkeypatch.setattr(main, "get_tick", lambda symbol: _fresh_tick())
    response = client.get("/api/v1/paper-trading/account")
    assert response.status_code == 200
    payload = response.json()
    assert payload["account"]["balance"] == 1000
    assert payload["account"]["broker_orders_enabled"] is False
