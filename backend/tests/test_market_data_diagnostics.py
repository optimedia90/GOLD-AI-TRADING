from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_market_data_diagnostics_separates_terminal_connection_from_quote_freshness(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "connection_status", lambda: {
        "status": "connected",
        "provider": "MetaTrader 5",
        "server": "MetaQuotes-Demo",
        "connected": True,
        "message": "Terminal is connected.",
    })
    monkeypatch.setattr(main, "get_tick", lambda symbol: {
        "status": "ok",
        "symbol": symbol,
        "bid": 4200.1,
        "ask": 4200.3,
        "spread": 0.2,
        "time": "2026-12-05T10:00:00+00:00",
        "source": "test feed",
        "freshness": {
            "status": "stale",
            "is_fresh": False,
            "age_seconds": 900,
            "max_age_seconds": 120,
            "reason": "Quote is older than allowed threshold.",
        },
    })
    monkeypatch.setattr(main, "reconnect_diagnostics", lambda: {
        "attempts": 2,
        "last_attempt_at": "2026-12-05T09:00:00+00:00",
        "last_result": "connected",
        "last_error": None,
        "policy": "test policy",
        "scope": "current API process lifetime",
    })
    monkeypatch.setattr(main, "get_market_session", lambda: {
        "status": "closed", "session": "Market Closed",
    })

    response = client.get("/api/v1/market-data/diagnostics?symbol=XAUUSD")

    assert response.status_code == 200
    payload = response.json()
    assert payload["api"]["status"] == "online"
    assert payload["mt5_terminal"]["connected"] is True
    assert payload["mt5_terminal"]["server"] == "MetaQuotes-Demo"
    assert payload["broker_quote"]["connected"] is True
    assert payload["broker_quote"]["is_fresh"] is False
    assert payload["broker_quote"]["age_seconds"] == 900
    assert payload["reconnect"]["attempts"] == 2
    assert payload["market_session"]["status"] == "closed"
    assert payload["broker_execution"]["enabled"] is False
    assert payload["broker_execution"]["orders_enabled"] is False


def test_market_data_diagnostics_handles_unavailable_mt5_and_quote(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "connection_status", lambda: {
        "status": "not_connected", "connected": False,
        "provider": "MetaTrader 5", "message": "Terminal disconnected.",
    })
    monkeypatch.setattr(main, "get_tick", lambda symbol: {
        "status": "not_connected", "message": "Terminal disconnected.",
    })
    monkeypatch.setattr(main, "reconnect_diagnostics", lambda: {
        "attempts": 1, "last_attempt_at": None, "last_result": "failed",
        "last_error": "terminal unavailable",
    })
    monkeypatch.setattr(main, "get_market_session", lambda: {"status": "unknown"})

    response = client.get("/api/v1/market-data/diagnostics")

    assert response.status_code == 200
    payload = response.json()
    assert payload["mt5_terminal"]["connected"] is False
    assert payload["broker_quote"]["connected"] is False
    assert payload["broker_quote"]["is_fresh"] is False
    assert payload["broker_quote"]["status"] == "not_connected"
    assert payload["broker_execution"]["orders_enabled"] is False
