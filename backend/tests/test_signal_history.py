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
