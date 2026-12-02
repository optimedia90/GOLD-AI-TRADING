from app.backtesting import run_backtest_v2
def _candles(count=80):
    rows = []
    price = 2300.0
    for index in range(count):
        previous = price
        price += 0.2 if index % 2 == 0 else -0.1
        rows.append({
            "time": f"2026-12-01T00:{index:02d}:00+00:00",
            "open": previous, "high": max(previous, price) + 0.5,
            "low": min(previous, price) - 0.5, "close": price,
            "spread": 20,
        })
    return rows



def _setup(_candles):
    return {
        "direction": "BUY",
        "candle_time": "2026-12-01T00:29:00+00:00",
        "stop_loss": 2298.0,
        "take_profits": [
            {"level": "TP1", "price": 2302.0},
            {"level": "TP2", "price": 2304.0},
            {"level": "TP3", "price": 2306.0},
        ],
        "indicators": {"atr_14": 1.0},
    }


def test_v2_scales_three_targets_and_reports_costs(monkeypatch):
    import app.backtesting as module
    monkeypatch.setattr(module, "generate_signal", _setup)
    rows = _candles(34)
    for row in rows:
        row.update(open=2300.0, high=2307.0, low=2299.0, close=2305.0)
    result = run_backtest_v2(rows, start_index=29, commission_price=0.1)

    assert result["status"] == "ok"
    trade = result["trades"][0]
    assert [fill["target"] for fill in trade["target_fills"]] == [1, 2, 3]
    assert trade["remaining_fraction"] == 0.0
    assert trade["outcome"] == "win"
    assert trade["pnl_points"] == 3.7
    assert result["management_model"]["target_allocation"] == {"TP1": 0.4, "TP2": 0.3, "TP3": 0.3}
    assert result["broker_execution"]["orders_enabled"] is False


def test_v2_stop_has_priority_when_stop_and_targets_touch_same_candle(monkeypatch):
    import app.backtesting as module
    monkeypatch.setattr(module, "generate_signal", _setup)
    rows = _candles(34)
    for row in rows:
        row.update(open=2300.0, high=2307.0, low=2297.0, close=2302.0)
    result = run_backtest_v2(rows, start_index=29)

    trade = result["trades"][0]
    assert trade["outcome"] == "loss"
    assert trade["target_fills"] == []
    assert trade["pnl_points"] == -2.0


def test_v2_moves_stop_to_break_even_after_tp1(monkeypatch):
    import app.backtesting as module
    monkeypatch.setattr(module, "generate_signal", _setup)
    rows = _candles(35)
    for row in rows:
        row.update(open=2300.0, high=2301.0, low=2299.0, close=2300.5)
    rows[30].update(high=2302.5, low=2299.5, close=2301.0)
    rows[31].update(high=2301.0, low=2299.5, close=2300.0)
    result = run_backtest_v2(rows, start_index=29, enable_trailing_stop=False)

    trade = result["trades"][0]
    assert trade["target_fills"][0]["target"] == 1
    assert trade["outcome"] == "win"
    assert trade["pnl_points"] == 0.8
    assert trade["current_stop_loss"] == 2300.0


def test_v2_rejects_negative_commission():
    import pytest
    with pytest.raises(ValueError):
        run_backtest_v2(_candles(), commission_price=-0.01)
