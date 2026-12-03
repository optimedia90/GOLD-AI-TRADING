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


def test_phase4_charges_exit_cost_on_closed_fractions(monkeypatch):
    from app import phase4_backtesting as phase4

    rows = candles(40)
    rows[31].update({"open": 100.0, "high": 101.5, "low": 99.5, "close": 101.2})
    rows[32].update({"open": 101.2, "high": 101.4, "low": 99.9, "close": 100.2})
    calls = {"count": 0}

    def fake_signal(_window):
        calls["count"] += 1
        if calls["count"] == 1:
            return {
                "direction": "BUY", "candle_time": rows[30]["time"],
                "stop_loss": 98.0,
                "take_profits": [{"price": 101.0}, {"price": 102.0}, {"price": 103.0}],
                "indicators": {"atr_14": 1.0},
            }
        return {"direction": "WAIT"}

    monkeypatch.setattr(phase4, "generate_signal", fake_signal)
    result = phase4._simulate(
        rows, symbol="XAUUSD", timeframe="M15", spread_price=0.2,
        slippage_price=0.05, commission_price=0.0,
        swap_long_price_per_lot=0.0, swap_short_price_per_lot=0.0,
        lot_size=0.01, max_open_trades=1, break_even=True,
        trailing=False, trailing_atr_multiple=1.0,
    )
    closed = [trade for trade in result["trades"] if trade["outcome"] in {"win", "loss"}]
    assert len(closed) == 1
    assert closed[0]["closed_fraction"] == pytest.approx(1.0)
    assert closed[0]["exit_cost_price"] == pytest.approx(0.15)
    assert closed[0]["net_pnl_price"] == pytest.approx(closed[0]["realized"] - 0.15)


@pytest.mark.parametrize(
    ("stop", "atr", "expected_reason"),
    [
        (101.0, 1.0, "stop_wrong_side_or_gap"),
        (100.0, 2.0, "risk_below_minimum_atr"),
    ],
)
def test_phase4_rejects_invalid_or_too_tight_stops(monkeypatch, stop, atr, expected_reason):
    from app import phase4_backtesting as phase4

    rows = candles(40)
    rows[31].update({"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.1})

    def fake_signal(_window):
        return {
            "direction": "BUY", "candle_time": rows[30]["time"],
            "stop_loss": stop,
            "take_profits": [{"price": 102.0}, {"price": 103.0}, {"price": 104.0}],
            "indicators": {"atr_14": atr},
        }

    monkeypatch.setattr(phase4, "generate_signal", fake_signal)
    result = phase4._simulate(
        rows, symbol="XAUUSD", timeframe="M15", spread_price=0.2,
        slippage_price=0.05, commission_price=0.0,
        swap_long_price_per_lot=0.0, swap_short_price_per_lot=0.0,
        lot_size=0.01, max_open_trades=1, break_even=True,
        trailing=False, trailing_atr_multiple=1.0,
    )
    assert result["entry_diagnostics"]["rejected"][expected_reason] > 0
    assert result["metrics"]["total_trades"] == 0


def test_phase4_rejects_targets_not_in_directional_order(monkeypatch):
    from app import phase4_backtesting as phase4

    rows = candles(40)
    rows[31].update({"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.1})

    def fake_signal(_window):
        return {
            "direction": "BUY", "candle_time": rows[30]["time"],
            "stop_loss": 98.0,
            "take_profits": [{"price": 103.0}, {"price": 102.0}, {"price": 104.0}],
            "indicators": {"atr_14": 1.0},
        }

    monkeypatch.setattr(phase4, "generate_signal", fake_signal)
    result = phase4._simulate(
        rows, symbol="XAUUSD", timeframe="M15", spread_price=0.2,
        slippage_price=0.05, commission_price=0.0,
        swap_long_price_per_lot=0.0, swap_short_price_per_lot=0.0,
        lot_size=0.01, max_open_trades=1, break_even=True,
        trailing=False, trailing_atr_multiple=1.0,
    )
    assert result["entry_diagnostics"]["rejected"]["invalid_signal_levels"] > 0
    assert result["metrics"]["total_trades"] == 0


@pytest.mark.parametrize(
    ("spread", "trailing_multiple"),
    [
        (float("nan"), 1.0),
        (float("inf"), 1.0),
        (0.1, 0.0),
    ],
)
def test_phase4_rejects_non_finite_costs_and_invalid_trailing_multiple(spread, trailing_multiple):
    with pytest.raises(ValueError):
        _simulate(
            candles(), symbol="XAUUSD", timeframe="M15",
            spread_price=spread, slippage_price=0, commission_price=0,
            swap_long_price_per_lot=0, swap_short_price_per_lot=0,
            lot_size=0.01, max_open_trades=1, break_even=True,
            trailing=True, trailing_atr_multiple=trailing_multiple,
        )


def test_phase4_accepts_negative_swap_as_broker_credit():
    result = _simulate(
        candles(), symbol="XAUUSD", timeframe="M15",
        spread_price=0.1, slippage_price=0.02, commission_price=0.0,
        swap_long_price_per_lot=-0.5, swap_short_price_per_lot=-0.25,
        lot_size=0.01, max_open_trades=1, break_even=True,
        trailing=False, trailing_atr_multiple=1.0,
    )
    assert result["status"] == "ok"


def test_phase4_holdout_entry_gate_skips_indicator_warmup(monkeypatch):
    from app import phase4_backtesting as phase4

    rows = candles(50)
    observed_signal_times = []

    def fake_signal(window):
        observed_signal_times.append(window[-1]["time"])
        return {"direction": "WAIT"}

    monkeypatch.setattr(phase4, "generate_signal", fake_signal)
    phase4._simulate(
        rows, symbol="XAUUSD", timeframe="M15", spread_price=0.0,
        slippage_price=0.0, commission_price=0.0,
        swap_long_price_per_lot=0.0, swap_short_price_per_lot=0.0,
        lot_size=0.01, max_open_trades=1, break_even=True,
        trailing=False, trailing_atr_multiple=1.0, entry_start_index=40,
    )
    assert observed_signal_times
    assert observed_signal_times[0] == rows[40]["time"]
    assert all(stamp >= rows[40]["time"] for stamp in observed_signal_times)
