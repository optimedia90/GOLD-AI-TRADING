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


def test_shadow_candidate_records_only_sell_during_approximate_new_york_session(tmp_path, monkeypatch):
    import app.signal_history as history
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "shadow.db"))
    history.init_shadow_db()
    base = {
        "candle_time": "2026-12-02T14:15:00+00:00",
        "direction": "SELL", "entry": 2300.0, "stop_loss": 2310.0,
        "take_profits": [{"price": 2280.0}],
    }

    eligible_id = history.record_shadow_assessment("XAUUSD", "M15", base)
    filtered_id = history.record_shadow_assessment("XAUUSD", "M15", {
        **base, "candle_time": "2026-12-02T12:15:00+00:00",
    })

    rows = history.list_shadow_history("XAUUSD", "M15")
    assert eligible_id is not None and filtered_id is not None
    assert {row["outcome"] for row in rows} == {"pending", "filtered"}
    assert sum(row["candidate_eligible"] for row in rows) == 1


def test_shadow_candidate_resolves_sell_tp_and_sl_conservatively(tmp_path, monkeypatch):
    import app.signal_history as history
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "shadow-resolve.db"))
    history.init_shadow_db()
    history.record_shadow_assessment("XAUUSD", "M15", {
        "candle_time": "2026-12-02T14:15:00+00:00",
        "direction": "SELL", "entry": 2300.0, "stop_loss": 2310.0,
        "take_profits": [{"price": 2280.0}],
    })

    resolved = history.resolve_shadow_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-02T14:30:00+00:00", "high": 2305.0, "low": 2285.0},
        {"time": "2026-12-02T14:45:00+00:00", "high": 2311.0, "low": 2275.0},
    ])

    rows = history.list_shadow_history("XAUUSD", "M15")
    assert resolved == 1
    assert rows[0]["outcome"] == "loss"
    assert rows[0]["exit_price"] == 2310.0


def test_shadow_stats_reports_pending_and_sample_warning(tmp_path, monkeypatch):
    import app.signal_history as history
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "shadow-stats.db"))
    history.init_shadow_db()
    history.record_shadow_assessment("XAUUSD", "M15", {
        "candle_time": "2026-12-02T14:15:00+00:00",
        "direction": "SELL", "entry": 2300.0, "stop_loss": 2310.0,
        "take_profits": [{"price": 2280.0}],
    })

    result = history.shadow_history_stats("XAUUSD", "M15")

    assert result["eligible_signals"] == 1
    assert result["pending"] == 1
    assert result["closed_trades"] == 0
    assert result["sample_warning"].startswith("Fewer than 30")
    assert result["broker_execution"]["orders_enabled"] is False



def test_risk_monitor_estimates_daily_loss_drawdown_and_loss_streak(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "risk-monitor.db"))
    store.init_db()
    today = datetime.now(timezone.utc).date().isoformat()
    with store._database() as connection:
        connection.executemany("""
            INSERT INTO signal_history (
                symbol,timeframe,candle_time,direction,signal_status,
                entry,stop_loss,take_profit_1,confidence,indicators_json,
                reason,method,outcome,exit_price,pnl_points,resolved_candle_time
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, [
            ("XAUUSD","M15",f"{today}T09:00:00+00:00","BUY","setup",100.0,98.0,104.0,80,"{}","test","test","loss",98.0,-2.0,f"{today}T09:15:00+00:00"),
            ("XAUUSD","M15",f"{today}T09:15:00+00:00","SELL","setup",100.0,102.0,96.0,80,"{}","test","test","loss",102.0,-2.0,f"{today}T09:30:00+00:00"),
        ])

    result = store.risk_monitor_stats(
        risk_per_trade_percent=1.0,
        daily_loss_limit_percent=2.0,
        max_drawdown_limit_r=2.0,
        max_consecutive_losses=2,
    )

    assert result["today"]["closed_signals"] == 2
    assert result["today"]["net_r"] == -2.0
    assert result["today"]["estimated_loss_percent"] == 2.0
    assert result["today"]["daily_loss_limit_reached"] is True
    assert result["all_time"]["max_drawdown_r"] == 2.0
    assert result["all_time"]["max_loss_streak"] == 2
    assert result["all_time"]["current_loss_streak"] == 2
    assert result["all_time"]["loss_streak_limit_reached"] is True
    assert result["all_time"]["max_drawdown_limit_reached"] is True
    assert result["guardrail_status"] == "review_required"
    assert result["broker_execution"]["orders_enabled"] is False


def test_risk_monitor_empty_history_is_within_thresholds(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "risk-empty.db"))
    store.init_db()

    result = store.risk_monitor_stats()

    assert result["today"]["closed_signals"] == 0
    assert result["today"]["estimated_loss_percent"] == 0.0
    assert result["all_time"]["max_drawdown_r"] == 0.0
    assert result["guardrail_status"] == "within_configured_thresholds"
    assert result["enforcement"] == "monitor_only_no_signal_block_or_order_lockout"



def test_journal_fields_persist_without_changing_signal_outcome(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "journal.db"))
    store.init_db()
    signal_id = store.record_signal("XAUUSD", "M15", _signal())
    updated = store.update_journal_entry(signal_id, {
        "journal_notes": "Waited for retest",
        "setup_quality": 4,
        "entry_review": "Entry after confirmation",
        "exit_review": "TP1 reached",
    })

    assert updated["journal_notes"] == "Waited for retest"
    assert updated["setup_quality"] == 4
    assert updated["entry_review"] == "Entry after confirmation"
    assert updated["exit_review"] == "TP1 reached"
    assert updated["outcome"] == "pending"
    assert store.list_history()[0]["journal_notes"] == "Waited for retest"


def test_journal_rejects_invalid_quality_and_unknown_signal(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "journal-validation.db"))
    store.init_db()
    signal_id = store.record_signal("XAUUSD", "M15", _signal())

    with pytest.raises(ValueError):
        store.update_journal_entry(signal_id, {"setup_quality": 6})
    assert store.update_journal_entry(9999, {"journal_notes": "missing"}) is None


def test_init_db_migrates_existing_signal_history_table(tmp_path, monkeypatch):
    import sqlite3

    db_path = tmp_path / "legacy.db"
    monkeypatch.setenv("SIGNAL_DB_PATH", str(db_path))
    with sqlite3.connect(db_path) as connection:
        connection.execute("""
            CREATE TABLE signal_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                candle_time TEXT NOT NULL,
                direction TEXT NOT NULL,
                signal_status TEXT NOT NULL,
                entry REAL, stop_loss REAL, take_profit_1 REAL,
                confidence INTEGER NOT NULL DEFAULT 0,
                indicators_json TEXT NOT NULL DEFAULT '{}',
                reason TEXT NOT NULL DEFAULT '',
                method TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL DEFAULT 'no_trade',
                exit_price REAL, pnl_points REAL, resolved_candle_time TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol,timeframe,candle_time)
            )
        """)
    store.init_db()
    columns = {row["name"] for row in store._connect().execute("PRAGMA table_info(signal_history)")}
    assert {"journal_notes", "setup_quality", "entry_review", "exit_review"} <= columns

def test_history_stats_excludes_resolved_records_without_pnl(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "incomplete-outcomes.db"))
    store.init_db()
    first_id = store.record_signal("XAUUSD", "M15", _signal("BUY", "2026-12-01T10:00:00+00:00"))
    second_id = store.record_signal("XAUUSD", "M15", _signal("SELL", "2026-12-01T10:15:00+00:00"))

    with store._database() as connection:
        connection.execute(
            "UPDATE signal_history SET outcome='win', pnl_points=NULL WHERE id=?",
            (first_id,),
        )
        connection.execute(
            "UPDATE signal_history SET outcome='loss', pnl_points=-2.0 WHERE id=?",
            (second_id,),
        )

    stats = store.history_stats("XAUUSD", "M15")

    assert stats["wins"] == 0
    assert stats["losses"] == 1
    assert stats["closed_trades"] == 1
    assert stats["incomplete_outcomes"] == 1
    assert stats["win_rate_percent"] == 0.0
    assert stats["net_points"] == -2.0
    assert stats["r_metrics"]["valid_closed_trades"] == 1


def test_loss_analysis_groups_recorded_losses_and_reports_evidence_limits(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "loss-analysis.db"))
    store.init_db()
    buy_id = store.record_signal("XAUUSD", "M5", _signal("BUY", "2026-12-01T10:00:00+00:00"))
    sell_id = store.record_signal("XAUUSD", "M15", _signal("SELL", "2026-12-01T10:15:00+00:00"))
    win_id = store.record_signal("XAUUSD", "M5", _signal("BUY", "2026-12-01T10:30:00+00:00"))
    last_loss_id = store.record_signal("XAUUSD", "M5", _signal("BUY", "2026-12-01T10:45:00+00:00"))
    with store._database() as connection:
        connection.execute(
            "UPDATE signal_history SET outcome='loss', pnl_points=-2, resolved_candle_time=?, "
            "reason=?, method=?, indicators_json=? WHERE id=?",
            ("2026-12-01T10:05:00+00:00", "BOS failed after retest", "smc_rules",
             '{"rsi_14":72,"trend":"bearish"}', buy_id),
        )
        connection.execute(
            "UPDATE signal_history SET outcome='loss', pnl_points=-3, resolved_candle_time=?, "
            "reason=?, method=?, indicators_json=? WHERE id=?",
            ("2026-12-01T10:20:00+00:00", "BOS failed after retest", "smc_rules",
             '{"rsi_14":68}', sell_id),
        )
        connection.execute(
            "UPDATE signal_history SET outcome='win', pnl_points=2, resolved_candle_time=? WHERE id=?",
            ("2026-12-01T10:35:00+00:00", win_id),
        )
        connection.execute(
            "UPDATE signal_history SET outcome='loss', pnl_points=-1, resolved_candle_time=?, indicators_json='{}' WHERE id=?",
            ("2026-12-01T10:50:00+00:00", last_loss_id),
        )

    report = store.loss_analysis_stats("XAUUSD")
    assert report["losses_analyzed"] == 3
    assert report["by_direction"]["BUY"]["trades"] == 2
    assert report["by_timeframe"]["M15"]["net_points"] == -3.0
    assert report["by_method"]["smc_rules"]["trades"] == 2
    assert report["repeated_reasons"][0]["count"] == 2
    assert report["loss_streak"]["current"] == 1
    assert report["loss_streak"]["maximum_in_loaded_history"] == 2
    assert report["evidence_coverage"]["records_with_indicator_data"] == 2
    assert report["sample_warning"].startswith("Fewer than 30")
    assert report["broker_execution"]["orders_enabled"] is False


def test_loss_analysis_excludes_wins_and_supports_empty_history(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "loss-analysis-empty.db"))
    store.init_db()
    store.record_signal("XAUUSD", "M15", _signal("BUY"))
    report = store.loss_analysis_stats()
    assert report["losses_analyzed"] == 0
    assert report["by_direction"] == {}
    assert report["recent_losses"] == []
    assert report["loss_streak"]["current"] == 0


def test_loss_analysis_filters_symbol_and_timeframe(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "loss-analysis-filter.db"))
    store.init_db()
    first = store.record_signal("XAUUSD", "M5", _signal("BUY"))
    second = store.record_signal("BTCUSDT", "M15", _signal("BUY", "2026-12-01T10:15:00+00:00"))
    with store._database() as connection:
        connection.executemany(
            "UPDATE signal_history SET outcome='loss',pnl_points=-1 WHERE id=?",
            [(first,), (second,)],
        )
    report = store.loss_analysis_stats("XAUUSD", "M5")
    assert report["losses_analyzed"] == 1
    assert report["recent_losses"][0]["symbol"] == "XAUUSD"
