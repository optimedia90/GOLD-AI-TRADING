from app.risk_guard import evaluate_signal_risk, get_risk_guard_state, set_kill_switch


def test_kill_switch_persists_and_blocks(tmp_path, monkeypatch):
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "guard.sqlite3"))
    assert get_risk_guard_state()["kill_switch_enabled"] is False
    state = set_kill_switch(True)
    assert state["kill_switch_enabled"] is True
    result = evaluate_signal_risk({
        "status": "ok", "daily_loss_percent_estimate": 0.2
    })
    assert result["allowed"] is False
    assert "kill switch" in result["reason"].lower()


def test_daily_loss_limit_blocks_at_threshold(tmp_path, monkeypatch):
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "guard.sqlite3"))
    monkeypatch.setenv("DAILY_LOSS_LIMIT_PERCENT", "2")
    result = evaluate_signal_risk({
        "status": "ok", "daily_loss_percent_estimate": 2.0
    })
    assert result["allowed"] is False
    assert result["daily_loss_limit_percent"] == 2.0


def test_unavailable_account_or_daily_pnl_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "guard.sqlite3"))
    assert evaluate_signal_risk({"status": "not_connected"})["allowed"] is False
    assert evaluate_signal_risk({"status": "ok", "daily_loss_percent_estimate": None})["allowed"] is False


def test_daily_loss_below_limit_allows_risk_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "guard.sqlite3"))
    monkeypatch.setenv("DAILY_LOSS_LIMIT_PERCENT", "2")
    result = evaluate_signal_risk({
        "status": "ok", "daily_loss_percent_estimate": 1.99
    })
    assert result["allowed"] is True


def test_daily_loss_limit_above_locked_cap_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "guard.sqlite3"))
    monkeypatch.setenv("DAILY_LOSS_LIMIT_PERCENT", "2.01")
    assert get_risk_guard_state()["status"] == "unavailable"
    assert evaluate_signal_risk({"status": "ok", "daily_loss_percent_estimate": 0.1})["allowed"] is False


def test_invalid_daily_loss_limit_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "guard.sqlite3"))
    monkeypatch.setenv("DAILY_LOSS_LIMIT_PERCENT", "not-a-number")
    assert get_risk_guard_state()["status"] == "unavailable"
