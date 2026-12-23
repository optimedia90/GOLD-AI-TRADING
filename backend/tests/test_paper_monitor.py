import sqlite3

import pytest

from app import paper_trading as paper
from app.paper_monitor import monitor_open_trades


@pytest.fixture
def paper_db(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_TRADING_DB_PATH", str(tmp_path / "paper.db"))
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "risk.db"))
    paper.init_paper_db()
    paper.create_account(10000, "AUD", 0.5, 2)


def quote(bid, ask=None, age=1.0, status="ok"):
    ask = bid if ask is None else ask
    return {
        "status": status, "bid": bid, "ask": ask,
        "spread": ask - bid, "age_seconds": age,
    }


def test_buy_take_profit_closes_at_bid_and_records_reason(paper_db):
    opened = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    result = monitor_open_trades(
        quote_provider=lambda _symbol: quote(2020, 2020.2)
    )

    assert result["closed_positions"] == 1
    trade = paper.get_trade(opened["trade"]["id"])
    assert trade["status"] == "closed"
    assert trade["exit_price"] == pytest.approx(2020)
    assert trade["exit_reason"] == "take_profit"


def test_buy_stop_loss_closes_at_bid(paper_db):
    opened = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    result = monitor_open_trades(
        quote_provider=lambda _symbol: quote(1989.8, 1990.0)
    )

    assert result["closed_positions"] == 1
    trade = paper.get_trade(opened["trade"]["id"])
    assert trade["exit_price"] == pytest.approx(1989.8)
    assert trade["exit_reason"] == "stop_loss"


def test_sell_take_profit_closes_at_ask(paper_db):
    opened = paper.open_trade("XAUUSD", "SELL", 2000, 2010, 1980)
    result = monitor_open_trades(
        quote_provider=lambda _symbol: quote(1979.8, 1980.0)
    )

    assert result["closed_positions"] == 1
    trade = paper.get_trade(opened["trade"]["id"])
    assert trade["exit_price"] == pytest.approx(1980)
    assert trade["exit_reason"] == "take_profit"


def test_stale_quote_never_closes_position(paper_db):
    opened = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    result = monitor_open_trades(
        quote_provider=lambda _symbol: {
            **quote(2025, 2025.2, age=500), "status": "stale"
        }
    )

    assert result["closed_positions"] == 0
    assert result["skipped"][0]["reason"] == "quote_not_fresh_or_unavailable"
    assert paper.get_trade(opened["trade"]["id"])["status"] == "open"


def test_invalid_or_future_quote_never_closes_position(paper_db):
    opened = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    result = monitor_open_trades(
        quote_provider=lambda _symbol: quote(2025, 2025.2, age=-1)
    )

    assert result["closed_positions"] == 0
    assert result["skipped"][0]["reason"] == "invalid_or_stale_quote"
    assert paper.get_trade(opened["trade"]["id"])["status"] == "open"


def test_monitor_does_not_close_when_price_is_between_levels(paper_db):
    opened = paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    result = monitor_open_trades(
        quote_provider=lambda _symbol: quote(2005, 2005.2)
    )

    assert result["closed_positions"] == 0
    assert result["still_open"] == 1
    assert paper.get_trade(opened["trade"]["id"])["status"] == "open"


def test_monitor_validates_slippage(paper_db):
    with pytest.raises(ValueError, match="slippage_price"):
        monitor_open_trades(slippage_price=-0.1, quote_provider=lambda _symbol: quote(2000))


def test_legacy_trade_table_migrates_exit_reason(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy.db"
    monkeypatch.setenv("PAPER_TRADING_DB_PATH", str(db_path))
    with sqlite3.connect(db_path) as conn:
        conn.execute("""CREATE TABLE paper_account (
            id INTEGER PRIMARY KEY CHECK(id=1), balance REAL NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE paper_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
            direction TEXT NOT NULL, entry REAL NOT NULL, stop_loss REAL NOT NULL,
            take_profit REAL NOT NULL, exit_price REAL, units REAL NOT NULL,
            risk_amount REAL NOT NULL, pnl REAL, status TEXT NOT NULL,
            entry_time TEXT NOT NULL, exit_time TEXT, notes TEXT NOT NULL DEFAULT '')""")

    paper.init_paper_db()
    columns = {row[1] for row in sqlite3.connect(db_path).execute("PRAGMA table_info(paper_trades)")}
    assert "exit_reason" in columns


@pytest.mark.parametrize("direction, bid, ask", [("BUY", 1995, 1995.2), ("SELL", 2004.8, 2005)])
def test_daily_risk_includes_floating_loss(paper_db, direction, bid, ask):
    paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    paper.close_trade(1, 1990)
    paper.open_trade("XAUUSD", direction, 2000,
                     1990 if direction == "BUY" else 2010,
                     2020 if direction == "BUY" else 1980)
    risk = monitor_open_trades(quote_provider=lambda _: quote(bid, ask))["daily_risk"]
    assert risk["status"] == "ok"
    assert risk["floating_pnl"] == pytest.approx(-24.875)
    assert risk["daily_total_pnl"] == pytest.approx(-74.875)
    assert risk["daily_loss_percent"] == pytest.approx(0.74875)
    assert risk["entry_allowed"] is False


def test_daily_risk_unavailable_with_stale_quote(paper_db):
    paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    risk = monitor_open_trades(quote_provider=lambda _: quote(1995, age=500))["daily_risk"]
    assert risk["status"] == "unavailable"
    assert risk["entry_allowed"] is False
