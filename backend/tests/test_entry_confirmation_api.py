from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_entry_confirmation_endpoint_uses_candles_only_and_never_requests_live_tick(monkeypatch):
    import app.main as main

    candles = []
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for index in range(90):
        base = 2300 + (index % 9) * 0.15
        candles.append({
            "time": (start + timedelta(hours=index)).isoformat(),
            "open": base, "high": base + 1.0, "low": base - 1.0,
            "close": base + 0.1,
        })

    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "source": "test MT5 candles", "candles": candles,
    })
    monkeypatch.setattr(main, "get_tick", lambda symbol: (_ for _ in ()).throw(
        AssertionError("entry confirmation must not require a live tick")
    ))
    monkeypatch.setattr(main, "get_risk_guard_state", lambda: {
        "status": "ok", "kill_switch_enabled": False,
    })
    monkeypatch.setattr(main, "get_paper_account", lambda: {
        "status": "ok", "balance": 10000, "risk_percent": 0.5,
        "daily_loss_limit_percent": 2.0, "daily_loss_percent": 0.0,
        "open_positions": 0,
    })

    response = client.get("/api/v1/setups/entry-confirmation?symbol=XAUUSD")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["symbol"] == "XAUUSD"
    assert payload["timeframe"] == "H1"
    assert payload["historical_only"] is True
    assert payload["trade_ready"] is False
    assert payload["direction"] == "WAIT"
    assert payload["data_freshness"]["status"] == "stale_or_invalid"
    assert payload["checks"]["fresh_h1_candle"] is False
    assert payload["paper_trade_created"] is False
    assert payload["risk"]["risk_per_trade_percent"] == 0.5
    assert payload["risk"]["daily_loss_limit_percent"] == 2.0
    assert payload["broker_execution"]["orders_enabled"] is False
