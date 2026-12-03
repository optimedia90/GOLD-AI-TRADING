import pytest

from app.phase4_backtesting import (
    _simulate,
    optimize_phase4_parameters,
    run_phase4_backtest,
)


def candles(count=120, step=0.1):
    rows = []
    price = 2300.0
    for i in range(count):
        close = price + step
        rows.append({
            "time": f"2026-01-{1 + i // 24:02d}T{i % 24:02d}:00:00+00:00",
            "open": price, "high": close + 0.2, "low": price - 0.2,
            "close": close,
        })
        price = close
    return rows


def test_phase4_requires_sufficient_candles():
    result = run_phase4_backtest(candles(20))
    assert result["status"] == "insufficient_data"
    assert result["broker_execution"]["orders_enabled"] is False


def test_phase4_rejects_negative_costs():
    with pytest.raises(ValueError):
        _simulate(
            candles(), symbol="XAUUSD", timeframe="M15",
            spread_price=-0.1, slippage_price=0, commission_price=0,
            swap_long_price_per_lot=0, swap_short_price_per_lot=0,
            lot_size=0.01, max_open_trades=2, break_even=True,
            trailing=True, trailing_atr_multiple=1.0,
        )


def test_phase4_optimizer_has_minimum_data_guard():
    result = optimize_phase4_parameters(
        candles(100), symbol="XAUUSD", timeframe="M15",
        spread_price=0.2, slippage_price=0.05, commission_price=0,
        swap_long_price_per_lot=0, swap_short_price_per_lot=0,
        lot_size=0.01, max_open_trades=2,
    )
    assert result["status"] == "insufficient_data"
    assert result["minimum_candles"] == 160


def test_phase4_records_explicit_execution_safety():
    result = run_phase4_backtest(candles(), monte_carlo_simulations=100)
    assert result["status"] == "ok"
    assert result["broker_execution"]["orders_enabled"] is False
    assert result["cost_model"]["lot_size"] == 0.01
    assert "same_candle_priority" in result["assumptions"]
