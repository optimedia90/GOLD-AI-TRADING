from app.btc_backtesting import run_btc_backtest


def _candles(count=90):
    rows = []
    for index in range(count):
        close = 90000.0 + index * 10.0
        rows.append({
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": close - 2, "high": close + 5, "low": close - 5, "close": close,
        })
    return rows


def test_btc_backtest_requires_minimum_history():
    report = run_btc_backtest(_candles(50))
    assert report["status"] == "insufficient_data"
    assert report["symbol"] == "BTCUSDT"
    assert report["broker_execution"]["orders_enabled"] is False


def test_btc_backtest_reports_spot_source_and_cost_assumptions():
    report = run_btc_backtest(
        _candles(), timeframe="M15", spread_price=2.0,
        slippage_price=1.0, fee_rate=0.0005,
    )
    assert report["status"] == "ok"
    assert report["data_source"] == "Binance Spot public API"
    assert report["cost_model"]["spread_price"] == 2.0
    assert report["cost_model"]["slippage_price"] == 1.0
    assert report["cost_model"]["fee_rate_round_trip"] == 0.0005
    assert "not a Vantage BTCUSD CFD" in report["limitations"][0]
    assert report["broker_execution"]["orders_enabled"] is False


def test_btc_backtest_rejects_negative_costs():
    import pytest
    with pytest.raises(ValueError):
        run_btc_backtest(_candles(), spread_price=-1.0)
