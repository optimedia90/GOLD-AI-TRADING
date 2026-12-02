"""SQLite persistence for rule-based signal assessments and TP1/SL outcomes.

This module records technical assessments only. It does not place or manage broker orders.
P/L is stored in XAUUSD price points, not account-currency money.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any


def _db_path() -> Path:
    configured = os.getenv("SIGNAL_DB_PATH", "data/signals.db")
    path = Path(configured)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[1] / path
    return path


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


@contextmanager
def _database():
    connection = _connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    with _database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS signal_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                candle_time TEXT NOT NULL,
                direction TEXT NOT NULL CHECK(direction IN ('BUY', 'SELL', 'WAIT')),
                signal_status TEXT NOT NULL,
                entry REAL,
                stop_loss REAL,
                take_profit_1 REAL,
                confidence INTEGER NOT NULL DEFAULT 0,
                indicators_json TEXT NOT NULL DEFAULT '{}',
                reason TEXT NOT NULL DEFAULT '',
                method TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL DEFAULT 'no_trade'
                    CHECK(outcome IN ('pending', 'win', 'loss', 'no_trade')),
                exit_price REAL,
                pnl_points REAL,
                resolved_candle_time TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, timeframe, candle_time)
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_signal_history_created "
            "ON signal_history(created_at DESC)"
        )


def record_signal(symbol: str, timeframe: str, signal: dict[str, Any]) -> int | None:
    candle_time = signal.get("candle_time")
    if not candle_time:
        return None

    direction = signal.get("direction", "WAIT")
    if direction not in {"BUY", "SELL", "WAIT"}:
        direction = "WAIT"
    take_profits = signal.get("take_profits") or []
    tp1 = take_profits[0].get("price") if take_profits else None
    is_trade_setup = direction in {"BUY", "SELL"} and signal.get("entry") is not None and signal.get("stop_loss") is not None and tp1 is not None
    outcome = "pending" if is_trade_setup else "no_trade"

    with _database() as connection:
        connection.execute("""
            INSERT INTO signal_history (
                symbol, timeframe, candle_time, direction, signal_status,
                entry, stop_loss, take_profit_1, confidence, indicators_json,
                reason, method, outcome
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol, timeframe, candle_time) DO NOTHING
        """, (
            symbol, timeframe, candle_time, direction, signal.get("status", "unknown"),
            signal.get("entry"), signal.get("stop_loss"), tp1,
            int(signal.get("confidence") or 0),
            json.dumps(signal.get("indicators") or {}, separators=(",", ":")),
            signal.get("reason", ""), signal.get("method", ""), outcome,
        ))
        row = connection.execute(
            "SELECT id FROM signal_history WHERE symbol=? AND timeframe=? AND candle_time=?",
            (symbol, timeframe, candle_time),
        ).fetchone()
        return int(row["id"]) if row else None


def resolve_outcomes(symbol: str, timeframe: str, completed_candles: list[dict[str, Any]]) -> int:
    """Resolve open setups against later completed candles; if SL and TP1 both touch,
    conservatively count the stop loss first because intrabar order is unknown.
    """
    resolved = 0
    with _database() as connection:
        rows = connection.execute("""
            SELECT * FROM signal_history
            WHERE symbol=? AND timeframe=? AND outcome='pending'
            ORDER BY candle_time ASC
        """, (symbol, timeframe)).fetchall()

        for row in rows:
            direction = row["direction"]
            sl = row["stop_loss"]
            tp = row["take_profit_1"]
            if sl is None or tp is None:
                continue
            later = [c for c in completed_candles if c.get("time", "") > row["candle_time"]]
            for candle in later:
                high, low = float(candle["high"]), float(candle["low"])
                hit_sl = low <= sl if direction == "BUY" else high >= sl
                hit_tp = high >= tp if direction == "BUY" else low <= tp
                if not hit_sl and not hit_tp:
                    continue
                if hit_sl:  # conservative tie-break if both levels occur in one OHLC candle
                    outcome, exit_price = "loss", float(sl)
                else:
                    outcome, exit_price = "win", float(tp)
                entry = float(row["entry"])
                pnl_points = exit_price - entry if direction == "BUY" else entry - exit_price
                connection.execute("""
                    UPDATE signal_history
                    SET outcome=?, exit_price=?, pnl_points=?, resolved_candle_time=?
                    WHERE id=? AND outcome='pending'
                """, (outcome, exit_price, round(pnl_points, 5), candle["time"], row["id"]))
                resolved += 1
                break
    return resolved


def list_history(symbol: str | None = None, timeframe: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    clauses, params = [], []
    if symbol:
        clauses.append("symbol=?")
        params.append(symbol)
    if timeframe:
        clauses.append("timeframe=?")
        params.append(timeframe)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with _database() as connection:
        rows = connection.execute(
            "SELECT * FROM signal_history" + where + " ORDER BY candle_time DESC LIMIT ?",
            (*params, max(1, min(int(limit), 500))),
        ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["indicators"] = json.loads(item.pop("indicators_json") or "{}")
        result.append(item)
    return result


def history_stats(symbol: str | None = None, timeframe: str | None = None) -> dict[str, Any]:
    """Return measured TP1/SL performance; R metrics use initial entry-to-stop risk."""
    clauses, params = [], []
    if symbol:
        clauses.append("symbol=?")
        params.append(symbol)
    if timeframe:
        clauses.append("timeframe=?")
        params.append(timeframe)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with _database() as connection:
        row = connection.execute("""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN outcome='win' THEN 1 ELSE 0 END) AS wins,
                SUM(CASE WHEN outcome='loss' THEN 1 ELSE 0 END) AS losses,
                SUM(CASE WHEN outcome='pending' THEN 1 ELSE 0 END) AS pending,
                SUM(CASE WHEN outcome='no_trade' THEN 1 ELSE 0 END) AS no_trade,
                COALESCE(SUM(CASE WHEN outcome IN ('win','loss') THEN pnl_points ELSE 0 END), 0) AS net_points
            FROM signal_history
        """ + where, params).fetchone()
        trades = connection.execute("""
            SELECT direction, entry, stop_loss, pnl_points, candle_time
            FROM signal_history
        """ + where + " AND outcome IN ('win','loss')" if where else """
            SELECT direction, entry, stop_loss, pnl_points, candle_time
            FROM signal_history WHERE outcome IN ('win','loss')
        """ + " ORDER BY candle_time ASC", params).fetchall()
    wins, losses = int(row["wins"] or 0), int(row["losses"] or 0)
    closed = wins + losses
    r_values: list[float] = []
    r_by_direction = {"BUY": [], "SELL": []}
    for trade in trades:
        risk = abs(float(trade["entry"]) - float(trade["stop_loss"]))
        if risk <= 0 or trade["pnl_points"] is None:
            continue
        r_multiple = float(trade["pnl_points"]) / risk
        r_values.append(r_multiple)
        if trade["direction"] in r_by_direction:
            r_by_direction[trade["direction"]].append(r_multiple)

    cumulative_r = 0.0
    peak_r = 0.0
    max_drawdown_r = 0.0
    for value in r_values:
        cumulative_r += value
        peak_r = max(peak_r, cumulative_r)
        max_drawdown_r = max(max_drawdown_r, peak_r - cumulative_r)

    gross_profit_r = sum(value for value in r_values if value > 0)
    gross_loss_r = abs(sum(value for value in r_values if value < 0))
    profit_factor = (
        round(gross_profit_r / gross_loss_r, 4)
        if gross_loss_r > 0 else (None if gross_profit_r == 0 else "infinite")
    )

    def direction_stats(values: list[float]) -> dict[str, Any]:
        direction_wins = sum(value > 0 for value in values)
        return {
            "closed_trades": len(values),
            "wins": direction_wins,
            "losses": sum(value < 0 for value in values),
            "win_rate_percent": round(direction_wins / len(values) * 100, 2) if values else None,
            "average_r": round(sum(values) / len(values), 4) if values else None,
        }

    return {
        "total_assessments": int(row["total"] or 0),
        "wins": wins,
        "losses": losses,
        "pending": int(row["pending"] or 0),
        "no_trade": int(row["no_trade"] or 0),
        "closed_trades": closed,
        "win_rate_percent": round(wins / closed * 100, 2) if closed else None,
        "net_points": round(float(row["net_points"] or 0), 5),
        "pnl_unit": "price_points_not_account_currency",
        "r_metrics": {
            "valid_closed_trades": len(r_values),
            "average_r": round(sum(r_values) / len(r_values), 4) if r_values else None,
            "profit_factor": profit_factor,
            "max_drawdown_r": round(max_drawdown_r, 4),
            "net_r": round(sum(r_values), 4),
            "buy": direction_stats(r_by_direction["BUY"]),
            "sell": direction_stats(r_by_direction["SELL"]),
            "drawdown_basis": "chronological_closed_trade_r_multiples",
        },
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
