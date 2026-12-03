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
