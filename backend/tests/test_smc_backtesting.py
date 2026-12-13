from datetime import datetime, timedelta, timezone

import pytest

from app.smc_backtesting import run_smc_backtest


def _rows(count, step_minutes):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    price = 2300.0
    for index in range(count):
        stamp = start + timedelta(minutes=index * step_minutes)
        close = price + (0.2 if index % 2 == 0 else -0.1)
        rows.append({
            "time": stamp.isoformat(), "open": price,
            "high": max(price, close) + 0.5, "low": min(price, close) - 0.5,
            "close": close,
        })
        price = close
    return rows


def test_smc_backtest_fails_closed_when_timeframe_history_is_missing():
    result = run_smc_backtest({"H1": _rows(80, 60)})

    assert result["status"] == "insufficient_data"
    assert result["trade_ready"] is False
    assert result["broker_execution"]["orders_enabled"] is False


def test_smc_backtest_reports_historical_simulation_without_broker_execution():
    data = {
        "M5": _rows(1000, 5), "M15": _rows(400, 15),
        "H1": _rows(80, 60), "H4": _rows(100, 240),
    }
    result = run_smc_backtest(data, spread_price=0.1, slippage_price=0.02)

    assert result["status"] == "ok"
    assert result["timeframe"] == "H1"
    assert result["historical_only"] is True
    assert result["trade_ready"] is False
    assert result["broker_execution"]["enabled"] is False
    assert result["broker_execution"]["orders_enabled"] is False
    assert result["cost_model"] == {"spread_price": 0.1, "slippage_price": 0.02}



@pytest.mark.parametrize(
    ("spread_price", "slippage_price"),
    [
        (float("nan"), 0.0),
        (float("inf"), 0.0),
        (0.0, float("nan")),
        (0.0, float("inf")),
        (-0.01, 0.0),
        (0.0, -0.01),
    ],
)
def test_smc_backtest_rejects_non_finite_or_negative_costs(spread_price, slippage_price):
    with pytest.raises(ValueError, match="finite, non-negative"):
        run_smc_backtest(
            {},
            spread_price=spread_price,
            slippage_price=slippage_price,
        )
