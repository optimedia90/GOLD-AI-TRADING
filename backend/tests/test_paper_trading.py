import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from app import paper_trading as paper


@pytest.fixture
def isolated_paper_db(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_TRADING_DB_PATH", str(tmp_path / "paper.db"))
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "risk.db"))
    monkeypatch.setenv("DAILY_LOSS_LIMIT_PERCENT", "2.0")
    paper.init_paper_db()


def test_account_requires_explicit_starting_balance(isolated_paper_db):
    assert paper.get_account()["status"] == "not_initialized"
    account = paper.create_account(10000, "USD", 0.5, 2)
    assert account["balance"] == 10000
    assert account["mode"] == "paper_only"


def test_position_sizing_and_spread_slippage_fill(isolated_paper_db):
    paper.create_account(10000, "USD", 0.5, 2)
    result = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020, 2, 0.5)
    trade = result["trade"]
    assert trade["entry"] == pytest.approx(2001.5)
    assert trade["risk_amount"] == pytest.approx(50)
    assert trade["units"] == pytest.approx(50 / 11.5)
    assert result["risk_reward"] > 1


def test_rejects_bad_risk_direction_and_second_open_position(isolated_paper_db):
    paper.create_account(10000)
    with pytest.raises(ValueError):
        paper.open_trade("XAUUSD", "BUY", 2000, 2001, 2020)
    paper.open_trade("XAUUSD", "SELL", 2000, 2010, 1980)
    with pytest.raises(ValueError, match="Only one open"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)


def test_close_trade_updates_balance_and_journal(isolated_paper_db):
    paper.create_account(10000, risk_percent=0.5)
    opened = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    closed = paper.close_trade(opened["trade"]["id"], 2020, spread_price=2)
    assert closed["trade"]["status"] == "closed"
    assert closed["trade"]["pnl"] == pytest.approx(95)
    assert closed["account"]["balance"] == pytest.approx(10095)


def test_cannot_close_trade_twice(isolated_paper_db):
    paper.create_account(10000)
    opened = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    paper.close_trade(opened["trade"]["id"], 2010)
    with pytest.raises(ValueError, match="already closed"):
        paper.close_trade(opened["trade"]["id"], 2020)


def test_account_cannot_reset_after_trade_history_exists(isolated_paper_db):
    paper.create_account(10000)
    paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    with pytest.raises(ValueError, match="reset is disabled"):
        paper.create_account(20000)


def test_daily_loss_limit_blocks_new_trades(isolated_paper_db):
    paper.create_account(10000, risk_percent=0.5, daily_loss_limit_percent=2)
    opened = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    paper.close_trade(opened["trade"]["id"], 1900)
    with pytest.raises(ValueError, match="Daily paper loss limit"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)


def test_rejects_reward_below_one_r(isolated_paper_db):
    paper.create_account(10000)
    with pytest.raises(ValueError, match="at least 1:1"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2005)



def test_migrates_legacy_account_schema_without_reset(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy-paper.db"
    monkeypatch.setenv("PAPER_TRADING_DB_PATH", str(db_path))
    with sqlite3.connect(db_path) as conn:
        conn.execute("""CREATE TABLE paper_account (
            id INTEGER PRIMARY KEY CHECK(id=1), balance REAL NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        conn.execute(
            "INSERT INTO paper_account (id,balance,created_at,updated_at) VALUES (1,1000,'old','old')"
        )

    paper.init_paper_db()
    with pytest.raises(ValueError, match="reset is disabled"):
        paper.create_account(10000, "AUD", 0.5, 2)
    account = paper.get_account()

    assert account["balance"] == 1000
    assert account["starting_balance"] == 1000
    assert account["currency"] == "USD"
    assert account["risk_percent"] == 0.5
    assert account["daily_loss_limit_percent"] == 2
    assert account["open_positions"] == 0
    assert account["closed_trades"] == 0


def test_account_rejects_risk_above_locked_cap(isolated_paper_db):
    with pytest.raises(ValueError, match="0.5%"):
        paper.create_account(10000, "AUD", 0.51, 2)


def test_account_rejects_daily_limit_above_locked_cap(isolated_paper_db):
    with pytest.raises(ValueError, match="2.0%"):
        paper.create_account(10000, "AUD", 0.5, 2.01)


def test_direct_open_trade_rejects_non_xauusd_symbol(isolated_paper_db):
    paper.create_account(10000, "AUD", 0.5, 2)
    with pytest.raises(ValueError, match="XAUUSD only"):
        paper.open_trade("XAGUSD", "BUY", 30, 29, 32)


def test_open_trade_records_virtual_lot_and_aud_risk(isolated_paper_db):
    paper.create_account(10000, "AUD", 0.5, 2)
    result = paper.open_trade(
        "XAUUSD", "BUY", 2000, 1990, 2020,
        volume_lots=0.01, estimated_risk_aud=15.55,
    )
    assert result["trade"]["volume_lots"] == pytest.approx(0.01)
    assert result["trade"]["risk_amount"] == pytest.approx(15.55)


def test_empty_existing_account_cannot_be_reset(isolated_paper_db):
    paper.create_account(10000, "AUD")
    with pytest.raises(ValueError, match="reset is disabled"):
        paper.create_account(20000, "AUD")
    assert paper.get_account()["balance"] == 10000


def test_aud_absolute_risk_cap(isolated_paper_db):
    paper.create_account(20000, "AUD")
    with pytest.raises(ValueError, match="risk budget"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020, estimated_risk_aud=51)
    assert paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]["risk_amount"] == 50


def test_concurrent_entries_allow_only_one(isolated_paper_db):
    paper.create_account(10000, "AUD")
    barrier = Barrier(2)
    def attempt():
        barrier.wait(timeout=5)
        try:
            paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
            return True
        except ValueError as exc:
            assert "Only one open" in str(exc)
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert sum(results) == 1
    assert paper.get_account()["open_positions"] == 1


def test_daily_loss_uses_start_of_day_balance(isolated_paper_db):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    paper.close_trade(trade["id"], 1990)
    assert paper.get_account()["daily_loss_percent"] == pytest.approx(0.5)


def test_planned_risk_cannot_exceed_remaining_daily_budget(isolated_paper_db):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    paper.close_trade(trade["id"], 1965)
    assert paper.get_account()["daily_loss_percent"] == pytest.approx(1.75)
    with pytest.raises(ValueError, match="remaining daily"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    assert paper.get_account()["open_positions"] == 0


def test_kill_switch_blocks_entry_but_not_exit(isolated_paper_db):
    from app.risk_guard import set_kill_switch
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    set_kill_switch(True)
    paper.close_trade(trade["id"], 2000)
    with pytest.raises(ValueError, match="kill switch"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)


def test_signal_identity_survives_trade_close(isolated_paper_db):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020,
                             signal_candle_time="2026-12-10T10:00:00Z")["trade"]
    paper.close_trade(trade["id"], 2000)
    with pytest.raises(ValueError, match="already opened"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020,
                         signal_candle_time="2026-12-10T15:30:00+05:30")


def test_global_daily_limit_blocks_remaining_budget(isolated_paper_db, monkeypatch):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    paper.close_trade(trade["id"], 1990)
    monkeypatch.setenv("DAILY_LOSS_LIMIT_PERCENT", "0.75")
    with pytest.raises(ValueError, match="remaining daily"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    monkeypatch.setenv("DAILY_LOSS_LIMIT_PERCENT", "0.5")
    with pytest.raises(ValueError, match="Daily paper loss limit"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)


def test_combined_risk_uses_global_limit_and_fails_closed(isolated_paper_db, monkeypatch):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    paper.close_trade(trade["id"], 1990)
    paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    account = paper.get_account()
    monkeypatch.setenv("DAILY_LOSS_LIMIT_PERCENT", "1")
    result = paper.evaluate_daily_paper_risk(account, -60, 1)
    assert result["daily_loss_percent"] == pytest.approx(1.1)
    assert result["remaining_daily_risk"] == 0
    assert result["entry_allowed"] is False
    assert paper.evaluate_daily_paper_risk(account, 0, 0)["status"] == "unavailable"
    assert paper.evaluate_daily_paper_risk(account, float("nan"), 1)["status"] == "unavailable"


def test_combined_risk_respects_kill_switch(isolated_paper_db):
    from app.risk_guard import set_kill_switch
    paper.create_account(10000, "AUD")
    assert paper.evaluate_daily_paper_risk(paper.get_account(), 0, 0)["entry_allowed"] is True
    set_kill_switch(True)
    assert paper.evaluate_daily_paper_risk(paper.get_account(), 0, 0)["entry_allowed"] is False


def test_nonpositive_exit_preserves_open_trade(isolated_paper_db):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    with pytest.raises(ValueError, match="exit fill"):
        paper.close_trade(trade["id"], 1, spread_price=4)
    assert paper.get_trade(trade["id"])["status"] == "open"
    assert paper.get_account()["balance"] == 10000


def test_nonfinite_entry_fill_rejected(isolated_paper_db):
    paper.create_account(10000, "AUD")
    with pytest.raises(ValueError):
        paper.open_trade("XAUUSD", "BUY", 1e308, 1990, 2020, slippage_price=1e308)
    assert paper.get_account()["open_positions"] == 0


@pytest.mark.parametrize("direction,stop,target,exit_price", [
    ("BUY", 1990, 2020, 2020), ("SELL", 2010, 1980, 1980)
])
def test_verified_contract_pnl(isolated_paper_db, direction, stop, target, exit_price):
    paper.create_account(10000, "AUD")
    evidence = {"status": "ok", "contract_size": 100, "audusd_bid": 0.5, "volume_lots": 0.01}
    trade = paper.open_trade("XAUUSD", direction, 2000, stop, target,
                             volume_lots=0.01, estimated_risk_aud=20,
                             verified_sizing=evidence)["trade"]
    assert trade["units"] == pytest.approx(2)
    assert trade["entry_fx_rate"] == pytest.approx(0.5)
    quote = lambda symbol: {"status": "ok", "bid": 0.6, "ask": 0.625, "age_seconds": 1}
    closed = paper.close_trade(trade["id"], exit_price, quote_provider=quote)["trade"]
    assert closed["pnl"] == pytest.approx(32)
    assert closed["exit_fx_rate"] == pytest.approx(0.625)


def test_verified_contract_rejects_understated_risk(isolated_paper_db):
    paper.create_account(10000, "AUD")
    evidence = {"status": "ok", "contract_size": 100, "audusd_bid": 0.5, "volume_lots": 0.01}
    with pytest.raises(ValueError, match="Independent AUD ledger risk mismatch"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020,
                         volume_lots=0.01, estimated_risk_aud=10, verified_sizing=evidence)
    assert paper.get_account()["open_positions"] == 0


def test_daily_breach_survives_recovery_and_reinitialization(isolated_paper_db):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    risk = paper.evaluate_daily_paper_risk(paper.get_account(), -210, 1)
    assert risk["daily_breach_locked"] is True
    paper.close_trade(trade["id"], 2000)
    paper.init_paper_db()
    risk = paper.evaluate_daily_paper_risk(paper.get_account(), 0, 0)
    assert risk["daily_breach_locked"] is True
    assert risk["remaining_daily_risk"] == 0
    assert risk["entry_allowed"] is False
    with pytest.raises(ValueError, match="locked"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)


def test_daily_breach_utc_rollover(isolated_paper_db, monkeypatch):
    paper.create_account(10000, "AUD")
    with paper._connect() as conn:
        paper._daily_latch(conn, "2026-12-21", 2.1, 2)
    monkeypatch.setattr(paper, "_utc_day", lambda: "2026-12-21")
    with pytest.raises(ValueError, match="locked"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    monkeypatch.setattr(paper, "_utc_day", lambda: "2026-12-22")
    assert paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["status"] == "ok"


def test_realized_breach_persisted_on_close(isolated_paper_db):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    paper.close_trade(trade["id"], 1950)
    with paper._connect() as conn:
        assert conn.execute("SELECT loss_percent FROM paper_daily_breaches WHERE day=?", (paper._utc_day(),)).fetchone()[0] == pytest.approx(2.5)


def test_concurrent_entries_blocked_by_daily_latch(isolated_paper_db):
    paper.create_account(10000, "AUD")
    with paper._connect() as conn:
        paper._daily_latch(conn, paper._utc_day(), 2.1, 2)
    def attempt(_):
        with pytest.raises(ValueError, match="locked"):
            paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(attempt, range(2)))
    assert paper.get_account()["open_positions"] == 0


def test_kill_switch_serializes_with_entry(isolated_paper_db):
    from app import risk_guard
    from threading import Event
    paper.create_account(10000, "AUD")
    started = Event()
    def attempt():
        started.set()
        with pytest.raises(ValueError, match="kill switch"):
            paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with risk_guard._paper_safety_lock:
            future = pool.submit(attempt)
            assert started.wait(5)
            risk_guard.set_kill_switch(True)
        future.result(timeout=5)
    assert paper.get_account()["open_positions"] == 0


def test_verified_manual_entry_uses_server_sizing(isolated_paper_db, monkeypatch):
    from app import mt5_market_data
    paper.create_account(10000, "AUD")
    def sizing(direction, entry, stop, balance, currency, risk):
        assert (direction, entry, stop, balance, currency, risk) == ("BUY", 2001, 1991, 10000, "AUD", 0.5)
        return {"status": "ok", "contract_size": 100, "audusd_bid": 0.5,
                "volume_lots": 0.01, "estimated_risk_aud": 20}
    monkeypatch.setattr(mt5_market_data, "calculate_paper_xauusd_position_size", sizing)
    trade = paper.open_verified_manual_trade("XAUUSD", "BUY", 2000, 1991, 2020, 2)["trade"]
    assert trade["risk_amount"] == pytest.approx(20)
    assert trade["units"] == pytest.approx(2)


def test_verified_manual_entry_blocks_unavailable_sizing(isolated_paper_db, monkeypatch):
    from app import mt5_market_data
    paper.create_account(10000, "AUD")
    monkeypatch.setattr(mt5_market_data, "calculate_paper_xauusd_position_size",
                        lambda *args: {"status": "blocked", "reason": "Stale FX"})
    with pytest.raises(ValueError, match="Stale FX"):
        paper.open_verified_manual_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    assert paper.get_account()["open_positions"] == 0


def test_dynamic_fx_stale_preserves_open_trade(isolated_paper_db):
    paper.create_account(10000, "AUD")
    evidence = {"status": "ok", "contract_size": 100, "audusd_bid": 0.5, "volume_lots": 0.01}
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020,
                             volume_lots=0.01, estimated_risk_aud=20,
                             verified_sizing=evidence)["trade"]
    with pytest.raises(ValueError, match="Fresh AUDUSD"):
        paper.close_trade(trade["id"], 1990, quote_provider=lambda _: {
            "status": "ok", "bid": 0.4, "ask": 0.41, "age_seconds": 121})
    assert paper.get_trade(trade["id"])["status"] == "open"
    assert paper.get_account()["balance"] == 10000
    pnl, rate = paper.value_paper_trade(trade, 1990, lambda _: {
        "status": "ok", "bid": 0.4, "ask": 0.41, "age_seconds": 1})
    assert pnl == pytest.approx(-25)
    assert rate == pytest.approx(0.4)


def test_flat_equity_reference_persists(isolated_paper_db):
    paper.create_account(10000, "AUD")
    paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    paper.init_paper_db()
    with paper._connect() as conn:
        row = conn.execute("SELECT equity,source FROM paper_daily_equity WHERE day=?",
                           (paper._utc_day(),)).fetchone()
        assert row["equity"] == 10000
        assert row["source"] == "flat_utc_start"


def test_missing_overnight_reference_fails_closed(isolated_paper_db):
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    with paper._connect() as conn:
        conn.execute("UPDATE paper_trades SET entry_time=? WHERE id=?",
                     ("2000-01-01T00:00:00+00:00", trade["id"]))
        conn.execute("DELETE FROM paper_daily_equity")
    risk = paper.evaluate_daily_paper_risk(paper.get_account(), -10, 1)
    assert risk["entry_allowed"] is False
    assert risk["reason"] == "overnight_equity_reference_missing"
    paper.close_trade(trade["id"], 2000)
    with pytest.raises(ValueError, match="Overnight UTC equity"):
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)


def test_midnight_capture_and_close_latch(isolated_paper_db, monkeypatch):
    from datetime import datetime, timezone
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 23, 0, 0, 2, tzinfo=timezone.utc)
    paper.create_account(10000, "AUD")
    evidence = {"status": "ok", "contract_size": 100, "audusd_bid": 0.5, "volume_lots": 0.01}
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020,
                             volume_lots=0.01, estimated_risk_aud=20,
                             verified_sizing=evidence)["trade"]
    with paper._connect() as conn:
        conn.execute("UPDATE paper_trades SET entry_time=? WHERE id=?",
                     ("2026-12-22T23:00:00+00:00", trade["id"]))
        conn.execute("DELETE FROM paper_daily_equity")
    monkeypatch.setattr(paper, "datetime", Clock)
    fx = {"status": "ok", "bid": 0.5, "ask": 0.5, "age_seconds": 3,
          "time": "2026-12-22T23:59:59+00:00"}
    gold = {**fx, "bid": 2010, "ask": 2011}
    assert not paper.capture_midnight_equity(trade["id"], {**gold, "time": "2026-12-23T00:00:01+00:00"}, fx)
    assert paper.capture_midnight_equity(trade["id"], gold, fx)
    paper.init_paper_db()
    with paper._connect() as conn:
        assert conn.execute("SELECT equity FROM paper_daily_equity WHERE day='2026-12-23'").fetchone()[0] == pytest.approx(10020)
    paper.close_trade(trade["id"], 1900, quote_provider=lambda _: fx)
    with paper._connect() as conn:
        assert conn.execute("SELECT loss_percent FROM paper_daily_breaches WHERE day='2026-12-23'").fetchone()[0] == pytest.approx(220 / 10020 * 100)


def test_cross_process_mutex_blocks_writer(isolated_paper_db):
    import subprocess
    import sys
    from app import risk_guard
    paper.create_account(10000, "AUD")
    script = ("from app.risk_guard import set_kill_switch; "
              "set_kill_switch(True); print('done', flush=True)")
    @risk_guard.serialize_paper_safety
    def hold():
        child = subprocess.Popen([sys.executable, "-c", script],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            with pytest.raises(subprocess.TimeoutExpired):
                child.communicate(timeout=0.5)
            return child
        except BaseException:
            child.kill()
            child.communicate()
            raise
    child = hold()
    try:
        out, err = child.communicate(timeout=20)
        assert child.returncode == 0, err
        assert "done" in out
        with pytest.raises(ValueError, match="kill switch"):
            paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()


def test_midnight_worker_reports_persisted_reference(isolated_paper_db):
    from app.paper_monitor_worker import midnight_snapshot_cycle
    paper.create_account(10000, "AUD")
    assert midnight_snapshot_cycle() == "flat_start"
    paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    assert midnight_snapshot_cycle() == "persisted"


def test_two_process_entries_only_one_wins(isolated_paper_db):
    import subprocess
    import sys
    paper.create_account(10000, "AUD")
    script = """
from app import paper_trading as p
try:
    p.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    print("OPENED")
except ValueError as exc:
    print("BLOCKED", exc)
"""
    children = []
    try:
        for _ in range(2):
            children.append(subprocess.Popen([sys.executable, "-c", script],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        outputs = [child.communicate(timeout=30) for child in children]
        assert all(child.returncode == 0 for child in children), outputs
        assert sum("OPENED" in out for out, _ in outputs) == 1
        assert sum("BLOCKED Only one open" in out for out, _ in outputs) == 1
        assert paper.get_account()["open_positions"] == 1
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.communicate()


@pytest.mark.parametrize("direction,stop,target,exit_price", [
    ("BUY", 1990, 2020, 2020), ("SELL", 2010, 1980, 1980)])
def test_isolated_aud_account_round_trip(isolated_paper_db, direction, stop, target, exit_price):
    paper.create_account(10000, "AUD")
    evidence = {"status": "ok", "contract_size": 100, "audusd_bid": 0.5, "volume_lots": 0.02}
    trade = paper.open_trade("XAUUSD", direction, 2000, stop, target,
        volume_lots=0.02, estimated_risk_aud=40, verified_sizing=evidence)["trade"]
    assert trade["risk_amount"] == pytest.approx(40)
    result = paper.close_trade(trade["id"], exit_price, quote_provider=lambda _: {
        "status": "ok", "bid": 0.5, "ask": 0.5, "age_seconds": 1})
    assert result["account"]["balance"] == pytest.approx(10080)
    assert result["broker_execution"]["orders_enabled"] is False


def test_midnight_worker_missing_reference(isolated_paper_db, monkeypatch):
    from datetime import datetime, timezone
    from app import paper_monitor_worker as worker
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 23, 1, 0, tzinfo=timezone.utc)
    paper.create_account(10000, "AUD")
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)["trade"]
    with paper._connect() as conn:
        conn.execute("UPDATE paper_trades SET entry_time=? WHERE id=?",
                     ("2026-12-22T23:00:00+00:00", trade["id"]))
        conn.execute("DELETE FROM paper_daily_equity")
    monkeypatch.setattr(worker, "datetime", Clock)
    assert worker.midnight_snapshot_cycle() == "missing_boundary_reference"


def test_fx_provider_exception_preserves_open_trade(isolated_paper_db):
    paper.create_account(10000, "AUD")
    evidence = {"status": "ok", "contract_size": 100, "audusd_bid": 0.5, "volume_lots": 0.01}
    trade = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020,
        volume_lots=0.01, estimated_risk_aud=20, verified_sizing=evidence)["trade"]
    def unavailable(symbol):
        raise RuntimeError("FX feed disconnected")
    with pytest.raises(ValueError, match="Fresh AUDUSD"):
        paper.close_trade(trade["id"], 2010, quote_provider=unavailable)
    assert paper.get_trade(trade["id"])["status"] == "open"
    assert paper.get_account()["balance"] == 10000
