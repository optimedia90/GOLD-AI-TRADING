import pytest

from app.phase10_risk import (
    calculate_position_size,
    assess_risk_limits,
    build_exposure_diagnostics,
    build_risk_analytics,
)


def test_position_size_rounds_down_to_volume_step_and_caps_risk():
    result = calculate_position_size(
        balance=10000, risk_percent=1, entry=2000, stop_loss=1990,
        tick_size=0.1, tick_value=1, volume_min=0.01, volume_max=100,
        volume_step=0.01, direction="BUY",
    )
    assert result["status"] == "ok"
    assert result["recommended_lots"] == 1.0
    assert result["estimated_risk_account_currency"] == 100.0


def test_position_size_rejects_minimum_lot_that_exceeds_budget():
    result = calculate_position_size(
        balance=100, risk_percent=0.1, entry=2000, stop_loss=1990,
        tick_size=0.1, tick_value=1, volume_min=0.01, volume_max=100,
        volume_step=0.01,
    )
    assert result["status"] == "below_minimum_or_above_maximum"
    assert result["recommended_lots"] is None


def test_position_size_requires_explicit_valid_conversion_and_direction():
    with pytest.raises(ValueError):
        calculate_position_size(
            balance=1000, risk_percent=1, entry=100, stop_loss=99,
            tick_size=0.1, tick_value=1, volume_min=0.01, volume_max=10,
            volume_step=0.01, conversion_rate=0,
        )
    with pytest.raises(ValueError):
        calculate_position_size(
            balance=1000, risk_percent=1, entry=100, stop_loss=99,
            tick_size=0.1, tick_value=1, volume_min=0.01, volume_max=10,
            volume_step=0.01, direction="SIDEWAYS",
        )


def test_risk_limits_detect_daily_weekly_drawdown_and_position_breaches():
    result = assess_risk_limits(
        daily_loss_percent=3, weekly_loss_percent=7, drawdown_percent=12,
        consecutive_losses=3, open_positions=3, risk_per_trade_percent=1,
        daily_limit_percent=3, weekly_limit_percent=6, max_drawdown_percent=10,
        max_consecutive_losses=3, max_concurrent_trades=3,
    )
    assert result["status"] == "blocked"
    assert set(result["breaches"]) == {
        "daily_loss", "weekly_loss", "drawdown", "consecutive_losses",
        "maximum_concurrent_trades",
    }


def test_unknown_risk_measurements_are_not_assumed_safe():
    result = assess_risk_limits(
        daily_loss_percent=None, weekly_loss_percent=None, drawdown_percent=None,
        consecutive_losses=None, open_positions=0, risk_per_trade_percent=1,
        daily_limit_percent=3, weekly_limit_percent=6, max_drawdown_percent=10,
        max_consecutive_losses=3, max_concurrent_trades=3,
    )
    assert result["status"] == "caution"
    assert len(result["warnings"]) == 4
    assert result["checks"]["consecutive_losses"]["status"] == "unknown"


def test_exposure_groups_open_positions_without_guessing_stop_risk_or_correlation():
    result = build_exposure_diagnostics([
        {"symbol": "XAUUSD", "type": 0, "volume": 0.1, "profit": 5, "swap": -1},
        {"symbol": "XAUUSD", "type": 1, "volume": 0.2, "profit": -2, "swap": 0},
        {"symbol": "XAGUSD", "type": 0, "volume": 0.3, "profit": 1, "swap": 0},
    ])
    assert result["open_positions"] == 3
    assert result["by_symbol"]["XAUUSD"]["buy_lots"] == pytest.approx(0.1)
    assert result["by_symbol"]["XAUUSD"]["sell_lots"] == pytest.approx(0.2)
    assert result["stop_risk_account_currency"] is None
    assert result["correlation_risk"]["status"] == "not_computed"


def test_risk_analytics_normalizes_spread_and_volatility_to_stop_distance():
    result = build_risk_analytics(
        risk_reward=2.5, spread_price=0.2, stop_distance_price=2,
        atr_price=3, swap_per_lot=-4, lots=0.5, holding_days=2,
    )
    assert result["spread_to_stop_ratio"] == pytest.approx(0.1)
    assert result["spread_risk"] == "high"
    assert result["atr_to_stop_ratio"] == pytest.approx(1.5)
    assert result["volatility_risk"] == "moderate"
    assert result["estimated_swap_cost"] == -4
    assert result["broker_execution"]["enabled"] is False


def test_unknown_open_positions_are_not_assumed_safe():
    result = assess_risk_limits(
        daily_loss_percent=0, weekly_loss_percent=0, drawdown_percent=0,
        consecutive_losses=0, open_positions=None, risk_per_trade_percent=1,
        daily_limit_percent=3, weekly_limit_percent=6, max_drawdown_percent=10,
        max_consecutive_losses=3, max_concurrent_trades=3,
    )
    assert result["status"] == "caution"
    assert result["checks"]["concurrent_trades"]["status"] == "unknown"
    assert "open_positions measurement unavailable." in result["warnings"]
