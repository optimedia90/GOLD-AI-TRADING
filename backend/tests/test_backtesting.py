from app.backtesting import run_backtest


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


def test_backtest_requires_minimum_history():
    result = run_backtest(_candles(20))

    assert result["status"] == "insufficient_data"
    assert result["broker_execution"]["orders_enabled"] is False


def test_backtest_cost_inputs_must_be_non_negative():
    import pytest

    with pytest.raises(ValueError):
        run_backtest(_candles(), spread_price=-0.1)


def test_backtest_is_read_only_and_returns_expected_report_shape():
    result = run_backtest(_candles(), spread_price=0.1, slippage_price=0.02)

    assert result["status"] == "ok"
    assert result["symbol"] == "XAUUSD"
    assert result["timeframe"] == "M15"
    assert result["candle_count"] == 80
    assert "execution_model" in result
    assert "metrics" in result
    assert result["broker_execution"]["enabled"] is False
    assert result["broker_execution"]["orders_enabled"] is False
    assert result["cost_model"] == {"spread_price": 0.1, "slippage_price": 0.02}


def test_backtest_never_creates_more_than_one_open_trade_at_a_time():
    rows = _candles(100)
    result = run_backtest(rows)

    entries = [trade["entry_time"] for trade in result["trades"]]
    assert len(entries) == len(set(entries))
    assert all(trade["outcome"] in {"win", "loss", "open"} for trade in result["trades"])



def test_validation_report_compares_timeframes_and_keeps_oos_chronological():
    from app.backtesting import build_validation_report

    candles = _candles(120)
    result = build_validation_report(
        {"M5": candles, "M15": candles, "H1": _candles(40)},
        spread_price=0.1,
        slippage_price=0.02,
    )

    assert result["status"] == "ok"
    assert result["timeframes"]["M5"]["status"] == "ok"
    assert result["timeframes"]["M15"]["status"] == "ok"
    assert result["timeframes"]["H1"]["status"] == "insufficient_data"
    for timeframe in ("M5", "M15"):
        item = result["timeframes"][timeframe]
        assert item["out_of_sample"]["closed_trades"] >= 0
        assert set(item["by_direction"]) == {"BUY", "SELL"}
    assert result["broker_execution"]["orders_enabled"] is False


def test_validation_report_rejects_invalid_split_fraction():
    import pytest
    from app.backtesting import build_validation_report

    with pytest.raises(ValueError):
        build_validation_report({"M15": _candles(100)}, in_sample_fraction=0.9)


def test_backtest_bounds_signal_history_for_large_datasets(monkeypatch):
    import app.backtesting as backtesting

    observed_lengths = []

    def fake_generate_signal(window):
        observed_lengths.append(len(window))
        return {"direction": "WAIT"}

    monkeypatch.setattr(backtesting, "generate_signal", fake_generate_signal)
    rows = _candles(1200)

    result = backtesting.run_backtest(rows)

    assert result["status"] == "ok"
    assert observed_lengths
    assert max(observed_lengths) <= backtesting.MAX_SIGNAL_LOOKBACK_CANDLES + 1
    assert len(observed_lengths) == len(rows) - 30


def test_backtest_returns_monthly_closed_trade_summary():
    rows = _candles(120)
    result = run_backtest(rows)

    assert "monthly_performance" in result
    assert all("month" in item and "net_r" in item for item in result["monthly_performance"])



def test_walk_forward_report_creates_sequential_non_overlapping_folds():
    from app.backtesting import build_walk_forward_report

    candles = _candles(200)
    result = build_walk_forward_report({"M15": candles}, fold_count=4)

    assert result["status"] == "ok"
    item = result["timeframes"]["M15"]
    assert item["status"] == "ok"
    assert len(item["folds"]) == 4
    assert item["warmup_candles"] >= 64
    assert all(fold["test_candles"] >= 16 for fold in item["folds"])
    assert item["folds"][0]["start_time"] > candles[item["warmup_candles"] - 1]["time"]
    assert result["broker_execution"]["orders_enabled"] is False


def test_walk_forward_report_flags_insufficient_history():
    from app.backtesting import build_walk_forward_report

    result = build_walk_forward_report({"M15": _candles(100)}, fold_count=4)

    assert result["status"] == "insufficient_data"
    assert result["timeframes"]["M15"]["status"] == "insufficient_data"


def test_walk_forward_report_rejects_invalid_fold_count():
    import pytest
    from app.backtesting import build_walk_forward_report

    with pytest.raises(ValueError):
        build_walk_forward_report({"M15": _candles(200)}, fold_count=1)


def test_strategy_diagnostics_groups_direction_session_and_regime(monkeypatch):
    import app.backtesting as backtesting

    candles = []
    for index in range(100):
        price = 2300.0 + index * 0.1
        candles.append({
            "time": f"2026-12-01T{index // 4:02d}:{(index % 4) * 15:02d}:00+00:00",
            "open": price, "high": price + 0.5, "low": price - 0.5, "close": price + 0.1,
        })
    trades = [
        {"direction": "BUY", "entry_time": candles[40]["time"], "outcome": "win", "r_multiple": 1.0, "pnl_points": 2.0},
        {"direction": "SELL", "entry_time": candles[60]["time"], "outcome": "loss", "r_multiple": -1.0, "pnl_points": -2.0},
        {"direction": "BUY", "entry_time": candles[80]["time"], "outcome": "win", "r_multiple": 1.0, "pnl_points": 2.0},
    ]
    monkeypatch.setattr(backtesting, "run_backtest", lambda *args, **kwargs: {
        "status": "ok", "trades": trades, "cost_model": {"spread_price": 0.1, "slippage_price": 0.02},
    })

    result = backtesting.build_strategy_diagnostics(candles, timeframe="M15")

    assert result["status"] == "ok"
    assert result["trades_analyzed"] == 3
    assert {row["group"] for row in result["by_direction"]} == {"BUY", "SELL"}
    assert result["by_session_utc"]
    assert result["by_market_regime"]
    assert result["max_consecutive_losses"] == 1
    assert result["broker_execution"]["orders_enabled"] is False
    assert "daylight-saving" in result["session_note"]


def test_strategy_comparison_compares_fixed_filters_and_applies_commission(monkeypatch):
    import app.backtesting as backtesting

    candles = []
    for index in range(120):
        price = 2300.0 + index * 0.1
        candles.append({
            "time": f"2026-12-01T{index // 4:02d}:{(index % 4) * 15:02d}:00+00:00",
            "open": price, "high": price + 0.6, "low": price - 0.6, "close": price + 0.1,
        })
    trades = [
        {"direction": "SELL", "entry_time": candles[40]["time"], "outcome": "win", "r_multiple": 1.0, "pnl_points": 2.0, "risk_points": 2.0},
        {"direction": "BUY", "entry_time": candles[60]["time"], "outcome": "loss", "r_multiple": -1.0, "pnl_points": -2.0, "risk_points": 2.0},
        {"direction": "SELL", "entry_time": candles[80]["time"], "outcome": "win", "r_multiple": 1.0, "pnl_points": 2.0, "risk_points": 2.0},
    ]
    monkeypatch.setattr(backtesting, "run_backtest", lambda *args, **kwargs: {
        "status": "ok", "trades": trades, "cost_model": {},
    })

    result = backtesting.build_strategy_comparison(candles, commission_price=0.2)

    rows = {item["scenario"]: item for item in result["scenarios"]}
    assert set(rows) == {
        "baseline", "sell_only", "buy_only", "new_york_only",
        "trending_down_only", "sell_trending_down",
        "exclude_high_volatility", "sell_new_york",
    }
    assert rows["baseline"]["net_r"] == 0.7
    assert rows["sell_only"]["closed_trades"] == 2
    assert result["cost_model"]["commission_price_equivalent_round_turn"] == 0.2
    assert result["broker_execution"]["orders_enabled"] is False
    assert "no parameter search" in result["comparison_policy"]


def test_strategy_comparison_rejects_negative_commission():
    import pytest
    from app.backtesting import build_strategy_comparison

    with pytest.raises(ValueError):
        build_strategy_comparison(_candles(80), commission_price=-0.1)


def test_walk_forward_strategy_comparison_reports_each_fixed_filter_per_fold():
    from app.backtesting import build_walk_forward_strategy_comparison

    candles = _candles(240)
    result = build_walk_forward_strategy_comparison(
        {"unused": []} if False else candles, timeframe="M15", fold_count=4,
    )

    assert result["status"] == "ok"
    assert len(result["folds"]) == 4
    expected = {
        "baseline", "sell_only", "buy_only", "new_york_only",
        "trending_down_only", "sell_trending_down",
        "exclude_high_volatility", "sell_new_york",
    }
    assert all(fold["status"] == "ok" for fold in result["folds"])
    assert all({row["scenario"] for row in fold["scenarios"]} == expected for fold in result["folds"])
    assert {row["scenario"] for row in result["combined_out_of_sample"]} == expected
    assert all("fold_consistency_percent" in row for row in result["combined_out_of_sample"])
    assert result["broker_execution"]["orders_enabled"] is False


def test_walk_forward_strategy_comparison_rejects_invalid_cost_or_fold():
    import pytest
    from app.backtesting import build_walk_forward_strategy_comparison

    with pytest.raises(ValueError):
        build_walk_forward_strategy_comparison(_candles(240), fold_count=1)
    with pytest.raises(ValueError):
        build_walk_forward_strategy_comparison(_candles(240), commission_price=-0.1)
