from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

import app.main as main


client = TestClient(main.app)


def _history(count, step_minutes):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    price = 2300.0
    for index in range(count):
        close = price + (0.2 if index % 2 == 0 else -0.1)
        rows.append({
            "time": (start + timedelta(minutes=index * step_minutes)).isoformat(),
            "open": price, "high": max(price, close) + 0.5,
            "low": min(price, close) - 0.5, "close": close,
            "tick_volume": 10, "spread": 20, "real_volume": 0,
        })
        price = close
    return rows


def test_smc_backtest_endpoint_loads_all_timeframes_without_live_tick(monkeypatch):
    sizes = {"M5": (1000, 5), "M15": (400, 15), "H1": (80, 60), "H4": (40, 240)}
    calls = []

    def fake_history(symbol, timeframe, start, end):
        calls.append(timeframe)
        rows = _history(*sizes[timeframe])
        return {
            "status": "ok", "source": "test MT5", "timezone": "UTC",
            "count": len(rows), "candles": rows,
            "first_candle_time": rows[0]["time"], "last_candle_time": rows[-1]["time"],
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    monkeypatch.setattr(main, "get_tick", lambda *_: (_ for _ in ()).throw(AssertionError("live tick must not be used")))

    response = client.get("/api/v1/backtesting/smc?days=30&spread_price=0.1&slippage_price=0.02")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert set(calls) == {"M5", "M15", "H1", "H4"}
    assert payload["historical_only"] is True
    assert payload["trade_ready"] is False
    assert payload["broker_execution"]["orders_enabled"] is False
    assert payload["cost_model"] == {"spread_price": 0.1, "slippage_price": 0.02}
