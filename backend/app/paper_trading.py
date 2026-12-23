"""Virtual paper-trading ledger. Uses a separate SQLite database and never connects to a broker."""
from __future__ import annotations

import math
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.risk_guard import get_risk_guard_state, serialize_paper_safety


def _db_path() -> Path:
    configured = os.getenv("PAPER_TRADING_DB_PATH", "").strip()
    return Path(configured) if configured else Path(__file__).resolve().parents[1] / "data" / "paper_trading.db"


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _positive(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a positive number.")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a positive number.") from None
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} must be a positive number.")
    return number


def _nonnegative(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a non-negative number.")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a non-negative number.") from None
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{label} must be a non-negative number.")
    return number


def init_paper_db() -> None:
    with _connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS paper_account (
            id INTEGER PRIMARY KEY CHECK(id=1), currency TEXT NOT NULL,
            starting_balance REAL NOT NULL, balance REAL NOT NULL,
            risk_percent REAL NOT NULL, daily_loss_limit_percent REAL NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS paper_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
            direction TEXT NOT NULL CHECK(direction IN ('BUY','SELL')),
            entry REAL NOT NULL, stop_loss REAL NOT NULL, take_profit REAL NOT NULL,
            exit_price REAL, units REAL NOT NULL, risk_amount REAL NOT NULL,
            pnl REAL, status TEXT NOT NULL CHECK(status IN ('open','closed')),
            entry_time TEXT NOT NULL, exit_time TEXT, notes TEXT NOT NULL DEFAULT '',
            exit_reason TEXT NOT NULL DEFAULT 'manual')""")
        # Migrate databases created by earlier paper-account prototypes. CREATE TABLE IF NOT
        # EXISTS does not add columns, so upgrade the legacy four-column account in place.
        account_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(paper_account)").fetchall()
        }
        migrations = {
            "currency": "TEXT NOT NULL DEFAULT 'USD'",
            "starting_balance": "REAL NOT NULL DEFAULT 1000",
            "risk_percent": "REAL NOT NULL DEFAULT 0.5",
            "daily_loss_limit_percent": "REAL NOT NULL DEFAULT 2.0",
        }
        for column, definition in migrations.items():
            if column not in account_columns:
                conn.execute(f"ALTER TABLE paper_account ADD COLUMN {column} {definition}")
        trade_columns = {row["name"] for row in conn.execute("PRAGMA table_info(paper_trades)").fetchall()}
        if "exit_reason" not in trade_columns:
            conn.execute("ALTER TABLE paper_trades ADD COLUMN exit_reason TEXT NOT NULL DEFAULT 'manual'")
        if "volume_lots" not in trade_columns:
            conn.execute("ALTER TABLE paper_trades ADD COLUMN volume_lots REAL")
        for column in ("contract_size", "entry_fx_rate", "exit_fx_rate"):
            if column not in trade_columns:
                conn.execute(f"ALTER TABLE paper_trades ADD COLUMN {column} REAL")
        conn.execute("""CREATE TABLE IF NOT EXISTS paper_daily_equity (
            day TEXT PRIMARY KEY, equity REAL NOT NULL, recorded_at TEXT NOT NULL,
            source TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS paper_daily_breaches (
            day TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, loss_percent REAL NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_paper_trades_status ON paper_trades(status,id)")
        conn.execute("""CREATE TABLE IF NOT EXISTS paper_signal_entries (
            symbol TEXT NOT NULL, candle_time TEXT NOT NULL, trade_id INTEGER NOT NULL,
            PRIMARY KEY(symbol,candle_time))""")


def _utc_day() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _daily_latch(conn: sqlite3.Connection, day: str, loss: float, limit: float) -> bool:
    if loss >= limit:
        conn.execute("INSERT OR IGNORE INTO paper_daily_breaches(day, recorded_at, loss_percent) VALUES (?,?,?)",
                     (day, _now(), loss))
    return conn.execute("SELECT 1 FROM paper_daily_breaches WHERE day=?", (day,)).fetchone() is not None


@serialize_paper_safety
def create_account(starting_balance: Any, currency: str = "USD",
                   risk_percent: Any = 0.5, daily_loss_limit_percent: Any = 2.0) -> dict[str, Any]:
    balance = _positive(starting_balance, "starting_balance")
    risk = _positive(risk_percent, "risk_percent")
    daily_limit = _positive(daily_loss_limit_percent, "daily_loss_limit_percent")
    if risk > 0.5:
        raise ValueError("risk_percent cannot exceed the locked 0.5% paper-trading limit.")
    if daily_limit > 2.0:
        raise ValueError("daily_loss_limit_percent cannot exceed the locked 2.0% limit.")
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
        raise ValueError("currency must be a 3-letter code.")
    now = _now()
    with _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        account = conn.execute("SELECT id FROM paper_account WHERE id=1").fetchone()
        if account:
            raise ValueError("Account already exists; reset is disabled to preserve the journal. An audited migration is required.")
        conn.execute("""INSERT INTO paper_account
            (id,currency,starting_balance,balance,risk_percent,daily_loss_limit_percent,created_at,updated_at)
            VALUES (1,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET currency=excluded.currency,
            starting_balance=excluded.starting_balance,balance=excluded.balance,
            risk_percent=excluded.risk_percent,daily_loss_limit_percent=excluded.daily_loss_limit_percent,
            updated_at=excluded.updated_at""",
            (currency.upper(), balance, balance, risk, daily_limit, now, now))
    return get_account()


def get_account() -> dict[str, Any]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM paper_account WHERE id=1").fetchone()
        if row is None:
            return {"status": "not_initialized", "message": "Create a virtual account before opening paper trades.",
                    "broker_execution": {"enabled": False, "orders_enabled": False}}
        open_count = conn.execute("SELECT COUNT(*) FROM paper_trades WHERE status='open'").fetchone()[0]
        closed = conn.execute("SELECT COUNT(*) FROM paper_trades WHERE status='closed'").fetchone()[0]
        daily_loss_percent = _daily_loss_percent(conn, float(row["balance"]))
        realized = conn.execute("SELECT COALESCE(SUM(pnl),0) FROM paper_trades WHERE status='closed' AND substr(exit_time,1,10)=?", (datetime.now(timezone.utc).date().isoformat(),)).fetchone()[0]
    result = dict(row)
    result.update(status="ok", open_positions=int(open_count), closed_trades=int(closed),
                  daily_loss_percent=round(daily_loss_percent, 4), daily_realized_pnl=float(realized),
                  mode="paper_only", broker_execution={"enabled": False, "orders_enabled": False})
    return result


def _day_equity_reference(conn, day, balance_reference):
    """Exact flat-start reference; never invent a midnight mark for carried trades."""
    row = conn.execute("SELECT equity FROM paper_daily_equity WHERE day=?", (day,)).fetchone()
    if row is not None:
        return _positive(row["equity"], "day equity")
    carried = conn.execute("""SELECT 1 FROM paper_trades
        WHERE substr(entry_time,1,10) < ?
        AND (exit_time IS NULL OR substr(exit_time,1,10) >= ?) LIMIT 1""", (day, day)).fetchone()
    if carried:
        return None
    reference = _positive(balance_reference, "day equity")
    conn.execute("INSERT OR IGNORE INTO paper_daily_equity VALUES (?,?,?,?)",
                 (day, reference, _now(), "flat_utc_start"))
    return reference


@serialize_paper_safety
def capture_midnight_equity(trade_id, xau_quote, fx_quote):
    """Capture a bounded pre-midnight mark, never a later price as midnight.
    The monitor may capture during the first five seconds of the new UTC day.
    """
    now = datetime.now(timezone.utc)
    boundary = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if not 0 <= (now - boundary).total_seconds() <= 5:
        return False
    try:
        for quote in (xau_quote, fx_quote):
            stamp = datetime.fromisoformat(str(quote["time"]).replace("Z", "+00:00"))
            if stamp.tzinfo is None or not 0 <= (boundary - stamp).total_seconds() <= 5:
                return False
            if quote["status"] != "ok" or not 0 <= float(quote["age_seconds"]) <= 10:
                return False
            if _positive(quote["ask"], "ask") < _positive(quote["bid"], "bid"):
                return False
        day = boundary.date().isoformat()
        with _connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            trades = conn.execute("SELECT * FROM paper_trades WHERE status='open'").fetchall()
            if len(trades) != 1 or trades[0]["id"] != trade_id:
                return False
            trade = trades[0]
            if trade["contract_size"] is None or trade["entry_time"][:10] >= day:
                return False
            if conn.execute("SELECT 1 FROM paper_trades WHERE status='closed' AND substr(exit_time,1,10)=?", (day,)).fetchone():
                return False
            balance = conn.execute("SELECT balance FROM paper_account WHERE id=1").fetchone()[0]
            price = float(xau_quote["bid" if trade["direction"] == "BUY" else "ask"])
            pnl, _ = value_paper_trade(trade, price, lambda _: fx_quote)
            equity = _positive(float(balance) + pnl, "midnight equity")
            conn.execute("INSERT OR IGNORE INTO paper_daily_equity VALUES (?,?,?,?)",
                         (day, equity, now.isoformat(), "pre_midnight_quotes_5s"))
            return True
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def _daily_loss_percent(conn: sqlite3.Connection, balance: float) -> float:
    today = datetime.now(timezone.utc).date().isoformat()
    row = conn.execute("""SELECT COALESCE(SUM(pnl),0) AS pnl FROM paper_trades
        WHERE status='closed' AND substr(exit_time,1,10)=?""", (today,)).fetchone()
    pnl = float(row["pnl"] or 0)
    reference = balance - pnl
    if not math.isfinite(reference) or reference <= 0 or not math.isfinite(pnl):
        return 100.0
    return max(0.0, -pnl / reference * 100)


@serialize_paper_safety
def evaluate_daily_paper_risk(account: dict[str, Any], floating_pnl: float, valued_positions: int) -> dict[str, Any]:
    """Fail closed unless all open positions are valued; never authorizes a second position."""
    blocked = {"status": "unavailable", "entry_allowed": False}
    guard = get_risk_guard_state()
    if account.get("status") != "ok" or guard.get("status") != "ok":
        return blocked
    try:
        count = int(account["open_positions"])
        realized = float(account["daily_realized_pnl"])
        reference = float(account["balance"]) - realized
        floating = float(floating_pnl)
        limits = (float(account["daily_loss_limit_percent"]), float(guard["daily_loss_limit_percent"]))
        if count < 0 or count != valued_positions or (count == 0 and floating != 0):
            return blocked
        if not all(math.isfinite(v) for v in (reference, realized, floating, *limits)) or reference <= 0 or not all(0 < v <= 2 for v in limits):
            return blocked
        total = realized + floating
        loss = max(0.0, -total / reference * 100)
        limit = min(limits)
        with _connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            day = _utc_day()
            reference = _day_equity_reference(conn, day, reference)
            if reference is None:
                return {**blocked, "reason": "overnight_equity_reference_missing"}
            total = float(account["balance"]) + floating - reference
            loss = max(0.0, -total / reference * 100)
            latched = _daily_latch(conn, day, loss, limit)
        return {"status": "ok", "daily_breach_locked": latched, "floating_pnl": floating, "daily_total_pnl": total,
                "daily_loss_percent": loss, "daily_loss_limit_percent": limit,
                "remaining_daily_risk": 0.0 if latched else max(0.0, reference * (limit - loss) / 100),
                "entry_allowed": not latched and count == 0 and loss < limit and guard.get("kill_switch_enabled") is False}
    except (KeyError, TypeError, ValueError, OverflowError):
        return blocked


@serialize_paper_safety
def open_trade(symbol: str, direction: str, entry: Any, stop_loss: Any,
               take_profit: Any, spread_price: Any = 0.0, slippage_price: Any = 0.0,
               notes: str = "", volume_lots: Any = None,
               estimated_risk_aud: Any = None, *, signal_candle_time: str | None = None, verified_sizing: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(symbol, str) or symbol.strip().upper() != "XAUUSD":
        raise ValueError("GOLD AI paper trading is restricted to XAUUSD only.")
    if signal_candle_time is not None:
        stamp = datetime.fromisoformat(signal_candle_time.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("Signal candle timestamp must include timezone.")
        signal_candle_time = stamp.astimezone(timezone.utc).isoformat()
    lots = _positive(volume_lots, "volume_lots") if volume_lots is not None else None
    risk_override = _positive(estimated_risk_aud, "estimated_risk_aud") if estimated_risk_aud is not None else None
    direction = str(direction).upper()
    if direction not in {"BUY", "SELL"}:
        raise ValueError("direction must be BUY or SELL.")
    raw_entry = _positive(entry, "entry")
    sl = _positive(stop_loss, "stop_loss")
    tp = _positive(take_profit, "take_profit")
    spread = _nonnegative(spread_price, "spread_price")
    slippage = _nonnegative(slippage_price, "slippage_price")
    if not isinstance(notes, str) or len(notes) > 1000:
        raise ValueError("notes must be text of 1000 characters or fewer.")
    # Simulated market fill: half-spread plus adverse slippage.
    fill_adjustment = spread / 2 + slippage
    fill = raw_entry + fill_adjustment if direction == "BUY" else raw_entry - fill_adjustment
    risk_distance = fill - sl if direction == "BUY" else sl - fill
    reward_distance = tp - fill if direction == "BUY" else fill - tp
    if not all(math.isfinite(v) and v > 0 for v in (fill, risk_distance, reward_distance)):
        raise ValueError("Stop Loss and Take Profit must be on the correct side of the simulated entry.")
    rr = reward_distance / risk_distance
    if rr < 1.0:
        raise ValueError("Take Profit must provide at least 1:1 risk/reward.")
    with _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        account = conn.execute("SELECT * FROM paper_account WHERE id=1").fetchone()
        if account is None:
            raise ValueError("Create a virtual paper account first.")
        guard = get_risk_guard_state()
        if guard.get("status") != "ok" or guard.get("kill_switch_enabled") is not False:
            raise ValueError("Risk guard unavailable or kill switch enabled; entry blocked.")
        if signal_candle_time is not None and conn.execute(
            "SELECT 1 FROM paper_signal_entries WHERE symbol=? AND candle_time=?",
            ("XAUUSD", signal_candle_time),
        ).fetchone():
            raise ValueError("A paper entry was already opened for this signal candle.")
        account_risk = float(account["risk_percent"])
        daily_limit = float(account["daily_loss_limit_percent"])
        balance = float(account["balance"])
        if not math.isfinite(account_risk) or not 0 < account_risk <= 0.5:
            raise ValueError("Paper account risk configuration is invalid or exceeds 0.5%; entry blocked.")
        if not math.isfinite(daily_limit) or not 0 < daily_limit <= 2.0:
            raise ValueError("Paper account daily loss configuration is invalid or exceeds 2%; entry blocked.")
        global_limit = float(guard.get("daily_loss_limit_percent", float("nan")))
        if not math.isfinite(global_limit) or not 0 < global_limit <= 2:
            raise ValueError("Global daily risk configuration is invalid; entry blocked.")
        daily_limit = min(daily_limit, global_limit)
        if not math.isfinite(balance) or balance <= 0:
            raise ValueError("Paper account balance is invalid; entry blocked.")
        if conn.execute("SELECT COUNT(*) FROM paper_trades WHERE status='open'").fetchone()[0]:
            raise ValueError("Only one open paper position is allowed.")
        if conn.execute("SELECT 1 FROM paper_daily_breaches WHERE day=?", (_utc_day(),)).fetchone():
            raise ValueError("Daily paper loss limit locked for this UTC day.")
        if _daily_loss_percent(conn, balance) >= daily_limit:
            raise ValueError("Daily paper loss limit reached; new trades are blocked.")
        risk_budget = balance * account_risk / 100
        if str(account["currency"]).upper() == "AUD":
            risk_budget = min(risk_budget, 50.0)
        risk_amount = risk_override if risk_override is not None else risk_budget
        contract_units = None
        if verified_sizing is not None:
            if account["currency"] != "AUD" or lots is None or risk_override is None or verified_sizing.get("status") != "ok":
                raise ValueError("Verified AUD sizing is required.")
            contract = _positive(verified_sizing.get("contract_size"), "contract_size")
            fx = _positive(verified_sizing.get("audusd_bid"), "audusd_bid")
            if not math.isclose(lots, _positive(verified_sizing.get("volume_lots"), "verified lots"), rel_tol=1e-9):
                raise ValueError("Verified lot size mismatch.")
            contract_units = lots * contract / fx
            independent = risk_distance * contract_units
            if not math.isfinite(independent) or not math.isclose(independent, risk_override, rel_tol=0.001, abs_tol=0.000001):
                raise ValueError("Independent AUD ledger risk mismatch.")
            risk_amount = max(independent, risk_override)
        if risk_amount > risk_budget + 1e-8:
            raise ValueError("Calculated AUD risk exceeds the paper account's 0.5% risk budget.")
        daily_loss = _daily_loss_percent(conn, balance)
        # Reconstruct day-start balance from realized P/L before reserving new risk.
        today = datetime.now(timezone.utc).date().isoformat()
        pnl = conn.execute("SELECT COALESCE(SUM(pnl),0) FROM paper_trades WHERE status='closed' AND substr(exit_time,1,10)=?", (today,)).fetchone()[0]
        day_start = balance - float(pnl)
        reference = _day_equity_reference(conn, _utc_day(), day_start)
        if reference is None:
            raise ValueError("Overnight UTC equity reference unavailable; new entries blocked.")
        daily_loss = max(0.0, (reference - balance) / reference * 100)
        remaining = reference * max(0.0, daily_limit - daily_loss) / 100
        if risk_amount > remaining + 1e-8:
            raise ValueError("Planned risk exceeds remaining daily paper loss budget.")
        units = contract_units if contract_units is not None else risk_amount / risk_distance
        cursor = conn.execute("""INSERT INTO paper_trades
            (symbol,direction,entry,stop_loss,take_profit,units,risk_amount,volume_lots,status,entry_time,notes)
            VALUES (?,?,?,?,?,?,?,?, 'open',?,?)""",
            (symbol.strip().upper(), direction, fill, sl, tp, units, risk_amount, lots, _now(), notes.strip()))
        trade_id = int(cursor.lastrowid)
        if verified_sizing is not None:
            conn.execute("UPDATE paper_trades SET contract_size=?,entry_fx_rate=? WHERE id=?", (contract, fx, trade_id))
        if signal_candle_time is not None:
            conn.execute("INSERT INTO paper_signal_entries VALUES (?,?,?)",
                         ("XAUUSD", signal_candle_time, trade_id))
    return {"status": "ok", "trade": get_trade(trade_id), "risk_reward": round(rr, 4),
            "fill_model": "entry adjusted by half spread plus adverse slippage",
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "paper_only"}}


def open_verified_manual_trade(symbol, direction, entry, stop_loss, take_profit,
                               spread_price=0.0, slippage_price=0.0, notes=""):
    """Server-side sizing for AUD manual entries; no client sizing evidence."""
    from app.mt5_market_data import calculate_paper_xauusd_position_size
    account = get_account()
    if account.get("status") != "ok" or account.get("currency") != "AUD":
        raise ValueError("Verified manual entry requires an AUD paper account.")
    if str(symbol).upper() != "XAUUSD":
        raise ValueError("Only XAUUSD is supported.")
    direction = str(direction).upper()
    raw = _positive(entry, "entry")
    adjustment = _nonnegative(spread_price, "spread_price") / 2 + _nonnegative(slippage_price, "slippage_price")
    fill = raw + adjustment if direction == "BUY" else raw - adjustment
    sizing = calculate_paper_xauusd_position_size(direction, fill, _positive(stop_loss, "stop_loss"),
                                                   account["balance"], "AUD", account["risk_percent"])
    if sizing.get("status") != "ok":
        raise ValueError(sizing.get("reason", "Verified manual sizing unavailable."))
    return open_trade(symbol, direction, entry, stop_loss, take_profit, spread_price,
                      slippage_price, notes, volume_lots=sizing["volume_lots"],
                      estimated_risk_aud=sizing["estimated_risk_aud"], verified_sizing=sizing)


def get_trade(trade_id: int) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM paper_trades WHERE id=?", (trade_id,)).fetchone()
    return dict(row) if row else None


def value_paper_trade(trade, price, quote_provider=None):
    """Return P&L and conversion rate; legacy trades retain their original units."""
    points = price - float(trade["entry"]) if trade["direction"] == "BUY" else float(trade["entry"]) - price
    if trade["contract_size"] is None:
        return points * float(trade["units"]), None
    from app.mt5_market_data import get_tick
    quote = (quote_provider or get_tick)("AUDUSD")
    try:
        age = float(quote["age_seconds"])
        bid = _positive(quote["bid"], "AUDUSD bid")
        ask = _positive(quote["ask"], "AUDUSD ask")
        if quote["status"] != "ok" or not 0 <= age <= 120 or ask < bid:
            raise ValueError("Invalid FX quote")
    except (KeyError, TypeError, ValueError):
        raise ValueError("Fresh AUDUSD quote required for paper valuation.") from None
    usd = points * _positive(trade["volume_lots"], "lots") * _positive(trade["contract_size"], "contract size")
    rate = ask if usd >= 0 else bid
    return usd / rate, rate


@serialize_paper_safety
def close_trade(trade_id: int, exit_price: Any, spread_price: Any = 0.0,
                slippage_price: Any = 0.0, exit_reason: str = "manual", *, quote_provider=None) -> dict[str, Any]:
    raw_exit = _positive(exit_price, "exit_price")
    if not isinstance(exit_reason, str) or exit_reason not in {"manual", "stop_loss", "take_profit"}:
        raise ValueError("exit_reason must be manual, stop_loss or take_profit.")
    spread = _nonnegative(spread_price, "spread_price")
    slippage = _nonnegative(slippage_price, "slippage_price")
    with _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        trade = conn.execute("SELECT * FROM paper_trades WHERE id=?", (trade_id,)).fetchone()
        if trade is None:
            raise ValueError("Paper trade not found.")
        if trade["status"] != "open":
            raise ValueError("Paper trade is already closed.")
        direction = trade["direction"]
        fill_adjustment = spread / 2 + slippage
        fill = raw_exit - fill_adjustment if direction == "BUY" else raw_exit + fill_adjustment
        points = fill - float(trade["entry"]) if direction == "BUY" else float(trade["entry"]) - fill
        if not math.isfinite(fill) or fill <= 0:
            raise ValueError("Simulated exit fill must be finite and positive.")
        pnl, exit_fx = value_paper_trade(trade, fill, quote_provider)
        if not math.isfinite(pnl):
            raise ValueError("Simulated P&L must be finite.")
        account = conn.execute("SELECT balance FROM paper_account WHERE id=1").fetchone()
        new_balance = float(account["balance"]) + pnl
        if not math.isfinite(new_balance):
            raise ValueError("Resulting paper balance must be finite.")
        now = _now()
        conn.execute("UPDATE paper_trades SET exit_price=?,pnl=?,status='closed',exit_time=?,exit_reason=?,exit_fx_rate=? WHERE id=?",
                     (fill, pnl, now, exit_reason, exit_fx, trade_id))
        conn.execute("UPDATE paper_account SET balance=?,updated_at=? WHERE id=1", (new_balance, now))
        limits = conn.execute("SELECT daily_loss_limit_percent FROM paper_account WHERE id=1").fetchone()
        guard = get_risk_guard_state()
        limit = float(limits[0])
        if guard.get("status") == "ok":
            global_limit = float(guard.get("daily_loss_limit_percent", limit))
            if math.isfinite(global_limit) and 0 < global_limit <= 2:
                limit = min(limit, global_limit)
        day = now[:10]
        realized = conn.execute("SELECT COALESCE(SUM(pnl),0) FROM paper_trades WHERE status='closed' AND substr(exit_time,1,10)=?", (day,)).fetchone()[0]
        reference = _day_equity_reference(conn, day, new_balance - float(realized))
        if reference is not None:
            loss = max(0.0, (reference - new_balance) / reference * 100)
            _daily_latch(conn, day, loss, limit)
    return {"status": "ok", "trade": get_trade(trade_id), "account": get_account(),
            "fill_model": "exit adjusted by half spread plus adverse slippage",
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "paper_only"}}


def list_trades(status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    if status not in {None, "open", "closed"}:
        raise ValueError("status must be open or closed.")
    with _connect() as conn:
        if status:
            rows = conn.execute("SELECT * FROM paper_trades WHERE status=? ORDER BY id DESC LIMIT ?",
                                (status, max(1, min(int(limit), 500)))).fetchall()
        else:
            rows = conn.execute("SELECT * FROM paper_trades ORDER BY id DESC LIMIT ?",
                                (max(1, min(int(limit), 500)),)).fetchall()
    return [dict(row) for row in rows]
