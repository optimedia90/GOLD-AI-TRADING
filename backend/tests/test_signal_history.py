from app import signal_history as store


def _signal(direction="BUY", candle_time="2026-12-01T10:00:00+00:00"):
    return {
        "status": "setup" if direction != "WAIT" else "no_trade",
        "direction": direction,
        "candle_time": candle_time,
        "entry": 100.0 if direction != "WAIT" else None,
        "stop_loss": 98.0 if direction == "BUY" else 102.0 if direction == "SELL" else None,
        "take_profits": [{"level": "TP1", "price": 102.0 if direction == "BUY" else 98.0}] if direction != "WAIT" else [],
        "confidence": 75,
        "indicators": {"rsi_14": 55},
        "reason": "test",
        "method": "test rules",
    }


def test_signal_is_saved_once_and_wait_is_not_counted_as_trade(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    first = store.record_signal("XAUUSD", "M15", _signal())
    duplicate = store.record_signal("XAUUSD", "M15", _signal())
    store.record_signal("XAUUSD", "M15", _signal("WAIT", "2026-12-01T10:15:00+00:00"))

    assert first == duplicate
    stats = store.history_stats()
    assert stats["total_assessments"] == 2
    assert stats["pending"] == 1
    assert stats["no_trade"] == 1


def test_buy_setup_resolves_at_tp1(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal())
    resolved = store.resolve_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-01T10:15:00+00:00", "high": 101.5, "low": 99.5},
        {"time": "2026-12-01T10:30:00+00:00", "high": 102.2, "low": 100.5},
    ])

    assert resolved == 1
    stats = store.history_stats()
    assert stats["wins"] == 1
    assert stats["win_rate_percent"] == 100.0
    assert stats["net_points"] == 2.0


def test_stop_loss_wins_if_both_levels_touch_same_candle(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal())
    store.resolve_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-01T10:15:00+00:00", "high": 103, "low": 97},
    ])

    item = store.list_history()[0]
    assert item["outcome"] == "loss"
    assert item["pnl_points"] == -2.0


def test_sell_setup_resolves_at_tp1(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal("SELL"))
    store.resolve_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-01T10:15:00+00:00", "high": 99.5, "low": 97.8},
    ])

    item = store.list_history()[0]
    assert item["outcome"] == "win"
    assert item["pnl_points"] == 2.0


def test_buy_setup_resolves_at_stop_loss(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal("BUY"))
    resolved = store.resolve_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-01T10:15:00+00:00", "high": 100.5, "low": 97.8},
    ])

    item = store.list_history()[0]
    assert resolved == 1
    assert item["outcome"] == "loss"
    assert item["exit_price"] == 98.0
    assert item["pnl_points"] == -2.0


def test_sell_setup_resolves_at_stop_loss(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal("SELL"))
    resolved = store.resolve_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-01T10:15:00+00:00", "high": 102.2, "low": 99.5},
    ])

    item = store.list_history()[0]
    assert resolved == 1
    assert item["outcome"] == "loss"
    assert item["exit_price"] == 102.0
    assert item["pnl_points"] == -2.0


def test_setup_stays_pending_when_no_level_is_touched(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal())
    resolved = store.resolve_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-01T10:15:00+00:00", "high": 101.5, "low": 99.0},
        {"time": "2026-12-01T10:30:00+00:00", "high": 101.8, "low": 99.2},
    ])

    item = store.list_history()[0]
    assert resolved == 0
    assert item["outcome"] == "pending"
    assert item["pnl_points"] is None


def test_candles_at_or_before_signal_time_are_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal())
    resolved = store.resolve_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-01T09:45:00+00:00", "high": 103.0, "low": 97.0},
        {"time": "2026-12-01T10:00:00+00:00", "high": 103.0, "low": 97.0},
        {"time": "2026-12-01T10:15:00+00:00", "high": 101.0, "low": 99.0},
    ])

    item = store.list_history()[0]
    assert resolved == 0
    assert item["outcome"] == "pending"


def test_resolved_setup_is_not_resolved_twice(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal())
    candles = [
        {"time": "2026-12-01T10:15:00+00:00", "high": 102.2, "low": 100.5},
    ]

    first_resolution = store.resolve_outcomes("XAUUSD", "M15", candles)
    second_resolution = store.resolve_outcomes("XAUUSD", "M15", candles)

    assert first_resolution == 1
    assert second_resolution == 0
    assert store.history_stats()["wins"] == 1


def test_history_stats_reports_r_metrics_profit_factor_and_drawdown(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "test.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal("BUY", "2026-12-01T10:00:00+00:00"))
    store.record_signal("XAUUSD", "M15", _signal("SELL", "2026-12-01T10:15:00+00:00"))

    store.resolve_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-01T10:15:00+00:00", "high": 102.2, "low": 100.5},
        {"time": "2026-12-01T10:30:00+00:00", "high": 102.2, "low": 99.5},
    ])

    stats = store.history_stats("XAUUSD", "M15")
    metrics = stats["r_metrics"]
    assert stats["closed_trades"] == 2
    assert metrics["valid_closed_trades"] == 2
    assert metrics["average_r"] == 0.0
    assert metrics["profit_factor"] == 1.0
    assert metrics["max_drawdown_r"] == 1.0
    assert metrics["net_r"] == 0.0
    assert metrics["buy"]["win_rate_percent"] == 100.0
    assert metrics["sell"]["win_rate_percent"] == 0.0
    assert stats["broker_execution"]["orders_enabled"] is False
