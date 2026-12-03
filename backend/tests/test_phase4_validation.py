from app.phase4_validation import build_trade_risk_diagnostics


def test_risk_diagnostics_calculate_consecutive_losses_and_utc_daily_totals():
    trades = [
        {"outcome": "loss", "r_multiple": -1.0, "exit_time": "2026-01-01T10:00:00+00:00"},
        {"outcome": "loss", "r_multiple": -0.5, "exit_time": "2026-01-01T11:00:00+00:00"},
        {"outcome": "win", "r_multiple": 1.2, "exit_time": "2026-01-02T10:00:00+00:00"},
        {"outcome": "open", "r_multiple": None, "exit_time": None},
    ]
    result = build_trade_risk_diagnostics(trades)
    assert result["max_consecutive_losses"] == 2
    assert result["max_consecutive_wins"] == 1
    assert result["trading_days_with_closed_trades"] == 2
    assert result["worst_daily_net_r"] == -1.5
    assert result["best_daily_net_r"] == 1.2
    assert result["negative_days"] == 1
    assert result["timezone"] == "UTC"


def test_risk_diagnostics_empty_trades_are_safe():
    result = build_trade_risk_diagnostics([])
    assert result["max_consecutive_losses"] == 0
    assert result["worst_daily_net_r"] is None
    assert result["daily_net_r"] == []



def test_management_comparison_reports_four_predeclared_modes(monkeypatch):
    from app import phase4_validation as validation

    seen = []

    def fake_simulate(*args, **kwargs):
        seen.append((kwargs["break_even"], kwargs["trailing"]))
        return {"status": "ok", "trades": [], "metrics": {"closed_trades": 0}}

    def fake_run(*args, **kwargs):
        return {
            "status": "ok", "trades": [], "metrics": {},
            "monte_carlo": {"status": "ok"},
            "cost_model": {"spread_price": kwargs["spread_price"]},
        }

    monkeypatch.setattr(validation, "_simulate", fake_simulate)
    monkeypatch.setattr(validation, "run_phase4_backtest", fake_run)
    report = validation.build_phase4_validation_report(
        [], symbol="XAUUSD", timeframe="M15",
        spread_price=0.2, slippage_price=0.05, commission_price=0.0,
        swap_long_price_per_lot=0.0, swap_short_price_per_lot=0.0,
        lot_size=0.01, max_open_trades=1, monte_carlo_simulations=1000,
    )
    assert seen == [(False, False), (True, False), (False, True), (True, True)]
    assert len(report["management_comparison"]) == 4
    assert report["broker_execution"]["orders_enabled"] is False
