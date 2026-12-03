from app.phase4_backtesting import build_phase9_analytics
from app.backtesting import build_monte_carlo_report


def _trades():
    return [
        {"outcome": "win", "r_multiple": 1.5, "direction": "BUY", "entry_time": "2026-11-02T08:00:00+00:00", "exit_time": "2026-11-02T09:00:00+00:00"},
        {"outcome": "loss", "r_multiple": -1.0, "direction": "SELL", "entry_time": "2026-11-02T13:00:00+00:00", "exit_time": "2026-11-02T14:00:00+00:00"},
        {"outcome": "loss", "r_multiple": -1.0, "direction": "SELL", "entry_time": "2026-11-03T13:00:00+00:00", "exit_time": "2026-11-03T14:00:00+00:00"},
        {"outcome": "win", "r_multiple": 2.0, "direction": "BUY", "entry_time": "2026-12-01T08:00:00+00:00", "exit_time": "2026-12-01T09:00:00+00:00"},
        {"outcome": "open", "r_multiple": None, "direction": "BUY", "entry_time": "2026-12-02T08:00:00+00:00"},
    ]


def test_phase9_analytics_reports_daily_monthly_session_direction_and_curves():
    result = build_phase9_analytics(_trades())
    assert result["closed_trades"] == 4
    assert result["average_win_r"] == 1.75
    assert result["average_loss_r"] == -1.0
    assert result["max_consecutive_losses"] == 2
    assert len(result["equity_curve"]) == len(result["drawdown_curve"]) == 4
    assert {item["period"] for item in result["daily_performance"]} == {"2026-11-02", "2026-11-03", "2026-12-01"}
    assert {item["period"] for item in result["monthly_performance"]} == {"2026-11", "2026-12"}
    assert {item["direction"] for item in result["direction_performance"]} == {"BUY", "SELL"}
    assert result["broker_execution"]["orders_enabled"] is False


def test_phase9_analytics_ignores_open_trades():
    result = build_phase9_analytics(_trades())
    assert result["closed_trades"] == 4
    assert sum(item["trades"] for item in result["daily_performance"]) == 4


def test_monte_carlo_includes_losing_streak_distribution():
    result = build_monte_carlo_report(_trades() + [{"outcome": "win", "r_multiple": 0.5}], simulations=100, seed=7)
    assert result["status"] == "ok"
    streaks = result["max_losing_streak_percentiles"]
    assert 0 <= streaks["p50"] <= streaks["p75"] <= streaks["p95"]
    assert streaks["maximum_observed"] >= streaks["p95"]
