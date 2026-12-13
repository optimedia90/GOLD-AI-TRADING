from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.xauusd_strategy_research import STRATEGY_SPECS, run_xauusd_strategy_research
from app.main import app


client = TestClient(app)


def _candles(count=180):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    result = []
    price = 2000.0
    for i in range(count):
        # Deterministic gentle trend with a repeating pullback.
        drift = 0.18 if (i // 18) % 2 == 0 else -0.12
        price += drift + (0.25 if i % 9 == 0 else -0.08)
        result.append({
            "time": (start + timedelta(hours=i)).isoformat(),
            "open": price - 0.1, "high": price + 0.8,
            "low": price - 0.8, "close": price,
        })
    return result


def test_research_runs_each_predeclared_strategy_independently():
    report = run_xauusd_strategy_research(_candles(), timeframe="H1", years_requested=1)
    assert report["status"] == "ok"
    assert report["symbol"] == "XAUUSD"
    assert {item["strategy_id"] for item in report["strategies"]} == {
        item["id"] for item in STRATEGY_SPECS
    }
    assert all("metrics" in item and "trades" in item for item in report["strategies"])
    assert report["broker_execution"]["orders_enabled"] is False
    assert "out-of-sample" in " ".join(report["limitations"])


def test_research_requires_supported_timeframe_and_valid_costs():
    with pytest.raises(ValueError, match="H1 or H4"):
        run_xauusd_strategy_research(_candles(), timeframe="M15")
    with pytest.raises(ValueError, match="finite and non-negative"):
        run_xauusd_strategy_research(_candles(), spread_price=-0.1)


def test_research_rejects_duplicate_or_out_of_order_candles():
    candles = _candles()
    candles[70] = dict(candles[69])
    with pytest.raises(ValueError, match="strictly chronological"):
        run_xauusd_strategy_research(candles)


def test_research_reports_insufficient_history_without_fake_trades():
    report = run_xauusd_strategy_research(_candles(80))
    assert report["status"] == "insufficient_data"
    assert report["strategies"] == []
    assert report["broker_execution"]["orders_enabled"] is False


def test_research_endpoint_loads_ten_year_xauusd_h4_and_hides_trade_ledger(monkeypatch):
    import app.main as main

    captured = {}

    def fake_history(symbol, timeframe, start, end):
        captured.update(symbol=symbol, timeframe=timeframe, start=start, end=end)
        return {
            "status": "ok", "symbol": symbol, "source": "test MT5",
            "count": len(_candles()), "candles": _candles(),
            "first_candle_time": _candles()[0]["time"],
            "last_candle_time": _candles()[-1]["time"],
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    response = client.get("/api/v1/research/strategy-comparison?timeframe=H4&years=10")
    assert response.status_code == 200
    payload = response.json()
    assert captured["symbol"] == "XAUUSD"
    assert captured["timeframe"] == "H4"
    assert (captured["end"] - captured["start"]).days >= 3651
    assert payload["data_source"]["provider"] == "test MT5"
    assert len(payload["strategies"]) == 3
    assert all("trades" not in item for item in payload["strategies"])
    assert payload["broker_execution"]["orders_enabled"] is False


def test_research_endpoint_rejects_unsupported_timeframe_and_horizon():
    assert client.get("/api/v1/research/strategy-comparison?timeframe=M15").status_code == 422
    assert client.get("/api/v1/research/strategy-comparison?years=11").status_code == 422
