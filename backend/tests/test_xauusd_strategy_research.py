from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.xauusd_strategy_research import STRATEGY_SPECS, run_xauusd_strategy_research, run_xauusd_strategy_validation, run_xauusd_strategy_cost_sensitivity
from app.main import app


client = TestClient(app)


def _candles(count=180):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    result = []
    price = 2000.0
    for i in range(count):
        # Deterministic gentle trend with a repeating pullback.
        drift = 0.18 if (i // 18) % 2 == 0 else -0.12
        price += drift + (0.25 if i % 9 == 0 else -0.08)
        result.append({
            "time": (start + timedelta(hours=i)).isoformat(),
            "open": price - 0.1, "high": price + 0.8,
            "low": price - 0.8, "close": price,
        })
    return result


def test_research_runs_each_predeclared_strategy_independently():
    report = run_xauusd_strategy_research(_candles(), timeframe="H1", years_requested=1)
    assert report["status"] == "ok"
    assert report["symbol"] == "XAUUSD"
    assert {item["strategy_id"] for item in report["strategies"]} == {
        item["id"] for item in STRATEGY_SPECS
    }
    assert all("metrics" in item and "trades" in item for item in report["strategies"])
    assert report["broker_execution"]["orders_enabled"] is False
    assert "out-of-sample" in " ".join(report["limitations"])


def test_research_requires_supported_timeframe_and_valid_costs():
    with pytest.raises(ValueError, match="H1 or H4"):
        run_xauusd_strategy_research(_candles(), timeframe="M15")
    with pytest.raises(ValueError, match="finite and non-negative"):
        run_xauusd_strategy_research(_candles(), spread_price=-0.1)


def test_research_rejects_duplicate_or_out_of_order_candles():
    candles = _candles()
    candles[70] = dict(candles[69])
    with pytest.raises(ValueError, match="strictly chronological"):
        run_xauusd_strategy_research(candles)


def test_research_reports_insufficient_history_without_fake_trades():
    report = run_xauusd_strategy_research(_candles(80))
    assert report["status"] == "insufficient_data"
    assert report["strategies"] == []
    assert report["broker_execution"]["orders_enabled"] is False


def test_research_endpoint_loads_ten_year_xauusd_h4_and_hides_trade_ledger(monkeypatch):
    import app.main as main

    captured = {}

    def fake_history(symbol, timeframe, start, end):
        captured.update(symbol=symbol, timeframe=timeframe, start=start, end=end)
        return {
            "status": "ok", "symbol": symbol, "source": "test MT5",
            "count": len(_candles()), "candles": _candles(),
            "first_candle_time": _candles()[0]["time"],
            "last_candle_time": _candles()[-1]["time"],
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    response = client.get("/api/v1/research/strategy-comparison?timeframe=H4&years=10")
    assert response.status_code == 200
    payload = response.json()
    assert captured["symbol"] == "XAUUSD"
    assert captured["timeframe"] == "H4"
    assert (captured["end"] - captured["start"]).days >= 3651
    assert payload["data_source"]["provider"] == "test MT5"
    assert len(payload["strategies"]) == 3
    assert all("trades" not in item for item in payload["strategies"])
    assert payload["broker_execution"]["orders_enabled"] is False


def test_research_endpoint_rejects_unsupported_timeframe_and_horizon():
    assert client.get("/api/v1/research/strategy-comparison?timeframe=M15").status_code == 422
    assert client.get("/api/v1/research/strategy-comparison?years=11").status_code == 422



def test_chronological_validation_separates_holdout_and_walk_forward_windows():
    candles = _candles(500)
    report = run_xauusd_strategy_validation(
        candles, timeframe="H1", train_fraction=0.70, fold_count=5
    )
    assert report["status"] == "ok"
    assert report["train_candles"] == 350
    assert report["out_of_sample_candles"] == 150
    assert report["split_time"] == candles[350]["time"]
    assert report["broker_execution"]["orders_enabled"] is False
    assert len(report["strategies"]) == 3
    for strategy in report["strategies"]:
        folds = strategy["walk_forward_folds"]
        assert len(folds) == 5
        assert folds[0]["test_start"] == candles[350]["time"]
        assert folds[-1]["test_end"] == candles[-1]["time"]
        assert "trades" not in strategy["out_of_sample"]



def test_validation_gate_never_qualifies_zero_cost_baseline():
    from app.xauusd_strategy_research import _validation_gate

    metrics = {
        "closed_trades": 500,
        "expectancy_r": 0.1,
        "profit_factor": 1.2,
    }
    result = _validation_gate(metrics, positive_folds=4, fold_count=5, costs=(0, 0, 0))
    assert result["status"] == "costs_not_configured"
    assert result["checks"]["minimum_100_closed_oos_trades"] is True


def test_validation_gate_marks_costed_results_provisional_not_live_approved():
    from app.xauusd_strategy_research import _validation_gate

    metrics = {
        "closed_trades": 500,
        "expectancy_r": 0.1,
        "profit_factor": 1.2,
    }
    result = _validation_gate(metrics, positive_folds=4, fold_count=5, costs=(0.2, 0.05, 0.01))
    assert result["status"] == "provisional_candidate_costs_unverified"
    assert "not authorization for live trading" in result["warning"]


def test_validation_gate_rejects_unstable_or_negative_out_of_sample_results():
    from app.xauusd_strategy_research import _validation_gate

    metrics = {
        "closed_trades": 500,
        "expectancy_r": -0.01,
        "profit_factor": 0.98,
    }
    result = _validation_gate(metrics, positive_folds=2, fold_count=5, costs=(0.2, 0.05, 0.01))
    assert result["status"] == "not_qualified"
    assert result["checks"]["positive_oos_expectancy"] is False
    assert result["checks"]["at_least_80_percent_positive_walk_forward_folds"] is False


def test_chronological_validation_rejects_bad_split_and_fold_count():
    candles = _candles(500)
    with pytest.raises(ValueError, match="Train fraction"):
        run_xauusd_strategy_validation(candles, train_fraction=0.9)
    with pytest.raises(ValueError, match="Fold count"):
        run_xauusd_strategy_validation(candles, fold_count=1)


def test_validation_endpoint_loads_xauusd_history_and_returns_only_aggregate_metrics(monkeypatch):
    import app.main as main

    captured = {}

    def fake_history(symbol, timeframe, start, end):
        captured.update(symbol=symbol, timeframe=timeframe, start=start, end=end)
        data = _candles(500)
        return {
            "status": "ok", "symbol": symbol, "source": "test MT5",
            "count": len(data), "candles": data,
            "first_candle_time": data[0]["time"], "last_candle_time": data[-1]["time"],
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    response = client.get(
        "/api/v1/research/strategy-validation?timeframe=H4&years=10&folds=5"
    )
    assert response.status_code == 200
    payload = response.json()
    assert captured["symbol"] == "XAUUSD"
    assert captured["timeframe"] == "H4"
    assert payload["status"] == "ok"
    assert payload["data_source"]["provider"] == "test MT5"
    assert len(payload["strategies"]) == 3
    assert all("trades" not in strategy["out_of_sample"] for strategy in payload["strategies"])
    for strategy in payload["strategies"]:
        bootstrap = strategy["out_of_sample_bootstrap"]
        assert bootstrap["status"] in {"ok", "insufficient_trades"}
        if bootstrap["status"] == "insufficient_trades":
            assert bootstrap["closed_trades"] < 30
        else:
            assert bootstrap["closed_trades"] >= 30
    assert payload["broker_execution"]["orders_enabled"] is False
    assert client.get("/api/v1/research/strategy-validation?timeframe=M15").status_code == 422


def test_cost_sensitivity_compares_four_explicit_scenarios_without_auto_selection():
    report = run_xauusd_strategy_cost_sensitivity(_candles(500), timeframe="H1", fold_count=2)
    assert report["status"] == "ok"
    assert report["scenario_count"] == 4
    assert [item["scenario_id"] for item in report["scenarios"]] == [
        "zero_cost_baseline", "low_cost_stress", "moderate_cost_stress", "high_cost_stress"
    ]
    assert len(report["strategy_sensitivity"]) == 3
    for strategy in report["strategy_sensitivity"]:
        assert len(strategy["scenarios"]) == 4
        assert strategy["scenarios"][0]["research_gate_status"] == "costs_not_configured"
    assert report["broker_execution"]["orders_enabled"] is False
    assert "not measured broker costs" in report["scenario_note"]


def test_cost_sensitivity_endpoint_loads_xauusd_history_and_returns_aggregates(monkeypatch):
    import app.main as main

    captured = {}

    def fake_history(symbol, timeframe, start, end):
        data = _candles(500)
        captured.update(symbol=symbol, timeframe=timeframe, start=start, end=end)
        return {
            "status": "ok", "symbol": symbol, "source": "test MT5",
            "count": len(data), "candles": data,
            "first_candle_time": data[0]["time"], "last_candle_time": data[-1]["time"],
            "chunks_requested": 1, "chunks_succeeded": 1,
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    response = client.get("/api/v1/research/strategy-cost-sensitivity?timeframe=H4&years=10&folds=2")
    assert response.status_code == 200
    payload = response.json()
    assert captured["symbol"] == "XAUUSD"
    assert captured["timeframe"] == "H4"
    assert payload["data_source"]["provider"] == "test MT5"
    assert payload["scenario_count"] == 4
    assert all("trades" not in strategy for scenario in payload["scenarios"] for strategy in scenario["strategies"])
    assert payload["broker_execution"]["orders_enabled"] is False


def test_cost_sensitivity_endpoint_rejects_bad_timeframe_and_commission():
    assert client.get("/api/v1/research/strategy-cost-sensitivity?timeframe=M15").status_code == 422
    assert client.get("/api/v1/research/strategy-cost-sensitivity?commission_price=-0.1").status_code == 422



def test_block_bootstrap_reports_reproducible_trade_sequence_risk():
    from app.xauusd_strategy_research import _block_bootstrap_summary

    report = {
        "trades": [
            {
                "outcome": "win" if index % 3 == 0 else "loss",
                "r_multiple": 2.0 if index % 3 == 0 else -1.0,
            }
            for index in range(90)
        ]
    }
    first = _block_bootstrap_summary(report, iterations=100, block_size=10)
    second = _block_bootstrap_summary(report, iterations=100, block_size=10)
    assert first == second
    assert first["status"] == "ok"
    assert first["method"] == "moving_block_bootstrap_trade_R"
    assert first["iterations"] == 100
    assert first["closed_trades"] == 90
    assert 0 <= first["probability_positive_net_percent"] <= 100
    assert "not a forecast" in first["warning"]


def test_block_bootstrap_requires_minimum_closed_trade_sample():
    from app.xauusd_strategy_research import _block_bootstrap_summary

    result = _block_bootstrap_summary({
        "trades": [{"outcome": "win", "r_multiple": 2.0}] * 29
    })
    assert result["status"] == "insufficient_trades"
    assert result["closed_trades"] == 29



def test_validation_endpoint_excludes_current_forming_h1_candle(monkeypatch):
    import app.main as main

    completed = _candles(500)
    current_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    forming = {
        "time": current_hour.isoformat(),
        "open": 2500.0, "high": 2501.0, "low": 2499.0, "close": 2500.5,
    }
    received = completed + [forming]

    def fake_history(symbol, timeframe, start, end):
        return {
            "status": "ok", "symbol": symbol, "source": "test MT5",
            "count": len(received), "candles": received,
            "first_candle_time": received[0]["time"],
            "last_candle_time": received[-1]["time"],
            "chunks_requested": 1, "chunks_succeeded": 1,
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    response = client.get(
        "/api/v1/research/strategy-validation?timeframe=H1&years=1&folds=2"
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["candle_count"] == 500
    assert payload["data_source"]["returned_candle_count"] == 501
    assert payload["data_source"]["count"] == 500
    assert payload["data_source"]["forming_candle_excluded"] is True
