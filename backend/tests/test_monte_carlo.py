from app.backtesting import build_monte_carlo_report


def _trades():
    return [
        {"outcome": "win", "r_multiple": 2.0},
        {"outcome": "loss", "r_multiple": -1.0},
        {"outcome": "win", "r_multiple": 1.5},
        {"outcome": "loss", "r_multiple": -1.0},
        {"outcome": "win", "r_multiple": 1.0},
        {"outcome": "open", "r_multiple": 0.5},
    ]


def test_monte_carlo_is_reproducible_and_excludes_open_trades():
    first = build_monte_carlo_report(_trades(), simulations=200, seed=7)
    second = build_monte_carlo_report(_trades(), simulations=200, seed=7)

    assert first == second
    assert first["status"] == "ok"
    assert first["sample_trades"] == 5
    assert first["simulations"] == 200
    assert 0 <= first["probability_of_negative_net_r_percent"] <= 100
    assert first["broker_execution"]["orders_enabled"] is False


def test_monte_carlo_requires_minimum_closed_sample():
    result = build_monte_carlo_report(_trades()[:4])

    assert result["status"] == "insufficient_data"
    assert result["minimum_required"] == 5


def test_monte_carlo_rejects_out_of_range_simulation_count():
    import pytest
    with pytest.raises(ValueError):
        build_monte_carlo_report(_trades(), simulations=99)
