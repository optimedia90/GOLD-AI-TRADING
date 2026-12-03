from datetime import datetime, timezone

import pytest

from app import phase15_validation as p15


def candle(i, close):
    return {"time": f"2026-01-{1+i//24:02d}T{i%24:02d}:00:00+00:00",
            "open": close-0.2, "high": close+0.5, "low": close-0.5, "close": close}


def test_historical_validation_reports_chronological_split_and_regime_coverage():
    rows = [candle(i, 2000 + i * 0.2 + ((-1) ** i) * 0.1) for i in range(120)]
    report = p15.build_historical_validation(rows, [1.0, -0.5, 0.25], monte_carlo_runs=100)
    assert report["status"] == "ok"
    assert report["out_of_sample"]["holdout_is_last"] is True
    assert report["trade_distribution"]["sample_size"] == 3
    assert report["sample_size_check"]["adequate_for_descriptive_review"] is False
    assert report["broker_execution"]["orders_enabled"] is False


def test_historical_validation_requires_minimum_history():
    report = p15.build_historical_validation([candle(i, 2000+i) for i in range(10)])
    assert report["status"] == "insufficient_data"


def test_parameter_bounds_are_validated():
    with pytest.raises(ValueError):
        p15.build_historical_validation([candle(i, 2000+i) for i in range(60)], walk_forward_folds=0)


def test_shadow_record_is_idempotent_and_never_places_orders(monkeypatch, tmp_path):
    monkeypatch.setattr(p15, "_db_path", lambda: tmp_path / "phase15.db")
    p15.init_phase15_db()
    signal = {"direction":"BUY","candle_time":"2026-01-01T00:00:00+00:00",
              "stop_loss":1995,"take_profits":[{"price":2010}]}
    first = p15.record_shadow_signal(symbol="XAUUSD",timeframe="M15",signal=signal,
                                     entry_price=2000,entry_time="2026-01-01T00:15:00+00:00")
    second = p15.record_shadow_signal(symbol="XAUUSD",timeframe="M15",signal=signal,
                                      entry_price=2000,entry_time="2026-01-01T00:15:00+00:00")
    assert first["status"] == "created"
    assert second["status"] == "duplicate"
    assert first["broker_execution"]["orders_enabled"] is False


def test_shadow_reconciliation_stop_has_priority_and_duplicate_candle_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setattr(p15, "_db_path", lambda: tmp_path / "phase15.db")
    p15.init_phase15_db()
    signal = {"direction":"BUY","candle_time":"2026-01-01T00:00:00+00:00",
              "stop_loss":1995,"take_profits":[{"price":2005}]}
    p15.record_shadow_signal(symbol="XAUUSD",timeframe="M15",signal=signal,
                             entry_price=2000,entry_time="2026-01-01T00:15:00+00:00")
    bar = {"time":"2026-01-01T00:30:00+00:00","open":2000,"high":2006,"low":1994,"close":2001}
    result = p15.reconcile_shadow_candle(symbol="XAUUSD",timeframe="M15",candle=bar)
    duplicate = p15.reconcile_shadow_candle(symbol="XAUUSD",timeframe="M15",candle=bar)
    assert result["resolved"] == 1
    assert duplicate["duplicate"] is True
    assert p15.shadow_status()["trades"][0]["outcome"] == "loss"


def test_stability_report_checks_sqlite_integrity(monkeypatch, tmp_path):
    monkeypatch.setattr(p15, "_db_path", lambda: tmp_path / "phase15.db")
    report = p15.stability_report()
    assert report["database"]["integrity"] == "ok"
    assert report["status"] == "ok"
