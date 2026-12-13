from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

import app.main as main


client = TestClient(main.app)


def test_dashboard_indicators_structure_and_specialist_share_latest_completed_candle(monkeypatch):
    start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(days=3)
    candles = []
    price = 2300.0
    for index in range(60):
        close = price + (0.25 if index % 3 else -0.1)
        candles.append({
            "time": (start + timedelta(hours=index)).isoformat(),
            "open": price, "high": max(price, close) + 0.8,
            "low": min(price, close) - 0.8, "close": close,
            "tick_volume": 10, "spread": 20, "real_volume": 0,
        })
        price = close
    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "source": "test MT5", "candles": candles[-count:],
    })
    monkeypatch.setattr(main, "build_agent_report", lambda signal, context, mtf, confluence: {
        "status": "ok", "signal_candle_time": signal.get("candle_time"),
    })

    indicators = client.get("/api/v1/market-data/indicators?symbol=XAUUSD&timeframe=H1&count=60").json()
    structure = client.get("/api/v1/market-data/structure?symbol=XAUUSD&timeframe=H1&count=60").json()
    specialist = client.get("/api/v1/agents/analysis?symbol=XAUUSD&timeframe=H1").json()

    expected = candles[-1]["time"]
    assert indicators["latest_completed_candle_time"] == expected
    assert indicators["latest"]["time"] == expected
    assert structure["latest_completed_candle_time"] == expected
    assert specialist["latest_completed_candle_time"] == expected
    assert specialist["signal_candle_time"] == expected
