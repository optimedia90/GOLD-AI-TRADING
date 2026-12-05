from app import paper_trading as paper


def setup_function():
    pass


def test_paper_account_starts_with_fixed_virtual_configuration(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "_db_path", lambda: tmp_path / "paper.db")
    paper.init_paper_account()
    account = paper.get_account()["account"]
    assert account["balance"] == 1000
    assert account["currency"] == "USDT"
    assert account["leverage"] == 100
    assert account["fixed_lot"] == 0.01
    assert account["execution_mode"] == "simulated_only"
    assert account["broker_orders_enabled"] is False


def test_open_and_close_paper_buy_updates_balance_and_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "_db_path", lambda: tmp_path / "paper.db")
    paper.init_paper_account()
    opened = paper.open_position("BUY", 1995, 2010, 2000)
    assert opened["position"]["lot"] == 0.01
    assert opened["position"]["entry"] == 2000
    assert opened["position"]["risk_amount"] == 5
    assert opened["position"]["margin_used"] == 20
    closed = paper.close_position(opened["position"]["id"], 2004, "manual")
    assert closed["position"]["realized_pnl"] == 4
    assert closed["account"]["balance"] == 1004
    assert [row["event"] for row in paper.list_ledger()["ledger"]] == ["CLOSE", "OPEN"]


def test_paper_account_rejects_risk_over_half_percent_and_second_open(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "_db_path", lambda: tmp_path / "paper.db")
    paper.init_paper_account()
    try:
        paper.open_position("BUY", 1994, 2010, 2000)
        assert False, "risk above $5 should be rejected"
    except ValueError as exc:
        assert "0.5%" in str(exc)
    first = paper.open_position("SELL", 2005, 1990, 2000)
    try:
        paper.open_position("BUY", 1995, 2010, 2000)
        assert False, "second open position should be rejected"
    except ValueError as exc:
        assert "one open" in str(exc)


def test_paper_account_validates_directional_stop_and_target(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "_db_path", lambda: tmp_path / "paper.db")
    paper.init_paper_account()
    try:
        paper.open_position("BUY", 2005, 2010, 2000)
        assert False, "invalid BUY stop should be rejected"
    except ValueError as exc:
        assert "BUY" in str(exc)


def test_reset_requires_flat_account_and_restores_initial_balance(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "_db_path", lambda: tmp_path / "paper.db")
    paper.init_paper_account()
    pos = paper.open_position("BUY", 1995, 2010, 2000)["position"]
    try:
        paper.reset_account()
        assert False, "reset with open position should be rejected"
    except ValueError as exc:
        assert "Close all" in str(exc)
    paper.close_position(pos["id"], 2001)
    result = paper.reset_account()
    assert result["account"]["balance"] == 1000
