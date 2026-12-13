"""SQLite persistence for rule-based signal assessments and TP1/SL outcomes.

This module records technical assessments only. It does not place or manage broker orders.
P/L is stored in XAUUSD price points, not account-currency money.
"""
from __future__ import annotations

import json
import math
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
                journal_notes TEXT NOT NULL DEFAULT '',
                setup_quality INTEGER,
                entry_review TEXT NOT NULL DEFAULT '',
                exit_review TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, timeframe, candle_time)
            )
        """)
        # Backward-compatible migration for databases created before the trade journal.
        existing_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(signal_history)")
        }
        for column, definition in {
            "journal_notes": "TEXT NOT NULL DEFAULT ''",
            "setup_quality": "INTEGER",
            "entry_review": "TEXT NOT NULL DEFAULT ''",
            "exit_review": "TEXT NOT NULL DEFAULT ''",
        }.items():
            if column not in existing_columns:
                connection.execute(
                    f"ALTER TABLE signal_history ADD COLUMN {column} {definition}"
                )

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


def update_journal_entry(signal_id: int, updates: dict[str, Any]) -> dict[str, Any] | None:
    """Update user-authored journal fields for an existing signal; never changes trade outcomes."""
    limits = {"journal_notes": 2000, "entry_review": 1000, "exit_review": 1000}
    values: dict[str, Any] = {}
    for field, max_length in limits.items():
        if field in updates:
            value = updates[field]
            if not isinstance(value, str):
                raise ValueError(f"{field} must be text.")
            if len(value) > max_length:
                raise ValueError(f"{field} must be {max_length} characters or fewer.")
            values[field] = value.strip()
    if "setup_quality" in updates:
        quality = updates["setup_quality"]
        if quality is not None and (
            isinstance(quality, bool) or not isinstance(quality, int) or not 1 <= quality <= 5
        ):
            raise ValueError("setup_quality must be an integer from 1 to 5, or null.")
        values["setup_quality"] = quality
    if not values:
        raise ValueError("At least one journal field is required.")

    with _database() as connection:
        row = connection.execute(
            "SELECT id FROM signal_history WHERE id=?", (signal_id,)
        ).fetchone()
        if row is None:
            return None
        assignments = ", ".join(f"{field}=?" for field in values)
        connection.execute(
            f"UPDATE signal_history SET {assignments} WHERE id=?",
            (*values.values(), signal_id),
        )
        updated = connection.execute(
            "SELECT * FROM signal_history WHERE id=?", (signal_id,)
        ).fetchone()
    item = dict(updated)
    item["indicators"] = json.loads(item.pop("indicators_json") or "{}")
    return item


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
                SUM(CASE WHEN outcome='win' AND pnl_points IS NOT NULL THEN 1 ELSE 0 END) AS wins,
                SUM(CASE WHEN outcome='loss' AND pnl_points IS NOT NULL THEN 1 ELSE 0 END) AS losses,
                SUM(CASE WHEN outcome IN ('win','loss') AND pnl_points IS NULL THEN 1 ELSE 0 END) AS incomplete_outcomes,
                SUM(CASE WHEN outcome='pending' THEN 1 ELSE 0 END) AS pending,
                SUM(CASE WHEN outcome='no_trade' THEN 1 ELSE 0 END) AS no_trade,
                COALESCE(SUM(CASE WHEN outcome IN ('win','loss') AND pnl_points IS NOT NULL THEN pnl_points ELSE 0 END), 0) AS net_points
            FROM signal_history
        """ + where, params).fetchone()
        trade_filter = where + (" AND " if where else " WHERE ") + "outcome IN ('win','loss') AND pnl_points IS NOT NULL"
        trades = connection.execute("""
            SELECT direction, entry, stop_loss, pnl_points, candle_time
            FROM signal_history
        """ + trade_filter + " ORDER BY candle_time ASC", params).fetchall()
    wins, losses = int(row["wins"] or 0), int(row["losses"] or 0)
    closed = wins + losses
    r_values: list[float] = []
    r_by_direction = {"BUY": [], "SELL": []}
    for trade in trades:
        try:
            risk = abs(float(trade["entry"]) - float(trade["stop_loss"]))
            pnl_points = float(trade["pnl_points"])
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(risk) or not math.isfinite(pnl_points) or risk <= 0:
            continue
        r_multiple = pnl_points / risk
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
        "incomplete_outcomes": int(row["incomplete_outcomes"] or 0),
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



def loss_analysis_stats(symbol: str | None = None, timeframe: str | None = None) -> dict[str, Any]:
    """Describe recorded losing assessments and repeated patterns without claiming causation."""
    clauses, params = ["outcome='loss'", "pnl_points IS NOT NULL"], []
    if symbol:
        clauses.append("symbol=?")
        params.append(symbol)
    if timeframe:
        clauses.append("timeframe=?")
        params.append(timeframe)
    where = " WHERE " + " AND ".join(clauses)
    with _database() as connection:
        rows = connection.execute("""
            SELECT id, symbol, timeframe, candle_time, resolved_candle_time,
                   direction, entry, stop_loss, take_profit_1, pnl_points,
                   reason, method, indicators_json
            FROM signal_history
        """ + where + " ORDER BY COALESCE(resolved_candle_time,candle_time) ASC,id ASC", params).fetchall()
        sequence_rows = connection.execute("""
            SELECT outcome FROM signal_history
        """ + " WHERE " + " AND ".join(
            [clause for clause in clauses if clause != "outcome='loss'"]
            + ["outcome IN ('win','loss')", "pnl_points IS NOT NULL"]
        ) + " ORDER BY COALESCE(resolved_candle_time,candle_time) ASC,id ASC",
            params,
        ).fetchall()

    losses = [dict(row) for row in rows]
    by_direction: dict[str, dict[str, Any]] = {}
    by_timeframe: dict[str, dict[str, Any]] = {}
    by_method: dict[str, dict[str, Any]] = {}
    reason_groups: dict[str, dict[str, Any]] = {}
    indicator_keys: set[str] = set()
    enriched = []
    current_streak = max_streak = 0
    for sequence_row in sequence_rows:
        if sequence_row["outcome"] == "loss":
            current_streak += 1
            max_streak = max(max_streak, current_streak)
        else:
            current_streak = 0

    def add_group(groups: dict[str, dict[str, Any]], key: str, pnl: float) -> None:
        item = groups.setdefault(key, {"trades": 0, "net_points": 0.0, "average_loss_points": 0.0})
        item["trades"] += 1
        item["net_points"] += pnl

    for row in losses:
        pnl = float(row["pnl_points"])
        direction = str(row["direction"] or "UNKNOWN")
        timeframe_value = str(row["timeframe"] or "UNKNOWN")
        method = str(row["method"] or "unspecified")
        add_group(by_direction, direction, pnl)
        add_group(by_timeframe, timeframe_value, pnl)
        add_group(by_method, method, pnl)
        reason = " ".join(str(row["reason"] or "").lower().split())
        if reason:
            group = reason_groups.setdefault(reason[:240], {"count": 0, "net_points": 0.0})
            group["count"] += 1
            group["net_points"] += pnl
        try:
            indicators = json.loads(row["indicators_json"] or "{}")
        except (TypeError, ValueError):
            indicators = {}
        if isinstance(indicators, dict):
            indicator_keys.update(str(key) for key in indicators)
        try:
            risk = abs(float(row["entry"]) - float(row["stop_loss"]))
            r_multiple = pnl / risk if math.isfinite(risk) and risk > 0 else None
        except (TypeError, ValueError, OverflowError):
            r_multiple = None
        enriched.append({
            "signal_id": int(row["id"]), "symbol": row["symbol"],
            "timeframe": timeframe_value, "direction": direction,
            "candle_time": row["candle_time"],
            "resolved_candle_time": row["resolved_candle_time"],
            "pnl_points": round(pnl, 5),
            "r_multiple": round(r_multiple, 4) if r_multiple is not None and math.isfinite(r_multiple) else None,
            "method": method, "reason": str(row["reason"] or "")[:240],
            "indicator_keys": sorted(indicators) if isinstance(indicators, dict) else [],
        })

    def finalize(groups: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        for item in groups.values():
            item["net_points"] = round(item["net_points"], 5)
            item["average_loss_points"] = round(item["net_points"] / item["trades"], 5)
        return groups

    repeated_reasons = [
        {"reason": key, "count": value["count"], "net_points": round(value["net_points"], 5)}
        for key, value in reason_groups.items() if value["count"] > 1
    ]
    repeated_reasons.sort(key=lambda item: (-item["count"], item["net_points"]))
    recent = list(reversed(enriched[-20:]))
    return {
        "status": "ok",
        "basis": "persisted_sqlite_tp1_sl_loss_records",
        "losses_analyzed": len(losses),
        "sample_warning": "Fewer than 30 losing outcomes; descriptive only." if len(losses) < 30 else None,
        "by_direction": finalize(by_direction),
        "by_timeframe": finalize(by_timeframe),
        "by_method": finalize(by_method),
        "repeated_reasons": repeated_reasons[:10],
        "loss_streak": {"current": current_streak, "maximum_in_loaded_history": max_streak,
                        "note": "Calculated from the chronological sequence of all valid closed outcomes in the selected history."},
        "evidence_coverage": {
            "records_with_indicator_data": sum(bool(item["indicator_keys"]) for item in enriched),
            "indicator_keys_available": sorted(indicator_keys),
            "note": "Only fields actually persisted with each signal are reported; missing BOS/CHoCH, liquidity, OB/FVG or session context is not inferred."
        },
        "recent_losses": recent,
        "interpretation": "Descriptive correlations only. Repeated reason text or grouping does not prove a cause; validate hypotheses on separate historical data.",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }


def init_shadow_db() -> None:
    """Create isolated shadow-strategy ledger; it never shares execution/order tables."""
    with _database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS shadow_signal_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                candle_time TEXT NOT NULL,
                baseline_direction TEXT NOT NULL,
                candidate_direction TEXT NOT NULL,
                candidate_eligible INTEGER NOT NULL DEFAULT 0,
                session_utc TEXT NOT NULL,
                entry REAL,
                stop_loss REAL,
                take_profit_1 REAL,
                outcome TEXT NOT NULL DEFAULT 'filtered'
                    CHECK(outcome IN ('pending','win','loss','filtered')),
                exit_price REAL,
                pnl_points REAL,
                resolved_candle_time TEXT,
                reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol,timeframe,candle_time)
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_shadow_history_time "
            "ON shadow_signal_history(symbol,timeframe,candle_time)"
        )


def record_shadow_assessment(symbol: str, timeframe: str, signal: dict[str, Any]) -> int | None:
    """Record the fixed SELL + approximate New York UTC candidate beside baseline."""
    from datetime import datetime

    candle_time = signal.get("candle_time")
    if not candle_time:
        return None
    try:
        stamp = datetime.fromisoformat(str(candle_time).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return None
        hour = stamp.astimezone(__import__("datetime").timezone.utc).hour
    except (TypeError, ValueError):
        return None
    session = "New York" if 13 <= hour < 21 else (
        "Asia" if hour < 7 else "London" if hour < 13 else "Rollover"
    )
    baseline_direction = signal.get("direction", "WAIT")
    eligible = baseline_direction == "SELL" and session == "New York"
    take_profits = signal.get("take_profits") or []
    tp1 = take_profits[0].get("price") if take_profits else None
    valid_setup = eligible and signal.get("entry") is not None and signal.get("stop_loss") is not None and tp1 is not None
    outcome = "pending" if valid_setup else "filtered"
    reason = (
        "Candidate accepted: baseline SELL during approximate New York UTC session."
        if valid_setup else
        "Filtered: candidate requires a valid baseline SELL setup during 13:00–20:59 UTC."
    )
    with _database() as connection:
        connection.execute("""
            INSERT INTO shadow_signal_history (
                symbol,timeframe,candle_time,baseline_direction,candidate_direction,
                candidate_eligible,session_utc,entry,stop_loss,take_profit_1,
                outcome,reason
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(symbol,timeframe,candle_time) DO NOTHING
        """, (
            symbol,timeframe,candle_time,baseline_direction,
            "SELL" if valid_setup else "WAIT",int(valid_setup),session,
            signal.get("entry") if valid_setup else None,
            signal.get("stop_loss") if valid_setup else None,
            tp1 if valid_setup else None,outcome,reason,
        ))
        row = connection.execute(
            "SELECT id FROM shadow_signal_history WHERE symbol=? AND timeframe=? AND candle_time=?",
            (symbol,timeframe,candle_time),
        ).fetchone()
        return int(row["id"]) if row else None


def resolve_shadow_outcomes(symbol: str, timeframe: str, completed_candles: list[dict[str, Any]]) -> int:
    """Resolve eligible shadow setups against later completed candles, SL-first."""
    resolved = 0
    with _database() as connection:
        rows = connection.execute("""
            SELECT * FROM shadow_signal_history
            WHERE symbol=? AND timeframe=? AND outcome='pending'
            ORDER BY candle_time ASC
        """,(symbol,timeframe)).fetchall()
        for row in rows:
            sl,tp = row["stop_loss"],row["take_profit_1"]
            for candle in completed_candles:
                if candle.get("time","") <= row["candle_time"]:
                    continue
                high,low=float(candle["high"]),float(candle["low"])
                hit_sl,hit_tp=high>=sl,low<=tp
                if not hit_sl and not hit_tp:
                    continue
                outcome,exit_price=("loss",float(sl)) if hit_sl else ("win",float(tp))
                pnl=float(row["entry"])-exit_price
                connection.execute("""
                    UPDATE shadow_signal_history SET outcome=?,exit_price=?,pnl_points=?,resolved_candle_time=?
                    WHERE id=? AND outcome='pending'
                """,(outcome,exit_price,round(pnl,5),candle["time"],row["id"]))
                resolved+=1
                break
    return resolved


def shadow_history_stats(symbol: str | None = None, timeframe: str | None = None) -> dict[str, Any]:
    clauses,params=[],[]
    if symbol:
        clauses.append("symbol=?");params.append(symbol)
    if timeframe:
        clauses.append("timeframe=?");params.append(timeframe)
    where=" WHERE "+" AND ".join(clauses) if clauses else ""
    with _database() as connection:
        rows=connection.execute(
            "SELECT * FROM shadow_signal_history"+where+" ORDER BY candle_time ASC",params
        ).fetchall()
    eligible=[row for row in rows if row["candidate_eligible"]]
    closed=[row for row in eligible if row["outcome"] in {"win","loss"}]
    wins=sum(row["outcome"]=="win" for row in closed)
    r_values=[]
    for row in closed:
        risk=abs(float(row["entry"])-float(row["stop_loss"]))
        if risk>0 and row["pnl_points"] is not None:
            r_values.append(float(row["pnl_points"])/risk)
    gross_profit=sum(v for v in r_values if v>0)
    gross_loss=abs(sum(v for v in r_values if v<0))
    cumulative=peak=drawdown=0.0
    for value in r_values:
        cumulative+=value;peak=max(peak,cumulative);drawdown=max(drawdown,peak-cumulative)
    return {
        "candidate":"SELL + approximate New York UTC session",
        "assessments":len(rows),"eligible_signals":len(eligible),
        "filtered_assessments":len(rows)-len(eligible),
        "pending":sum(row["outcome"]=="pending" for row in eligible),
        "closed_trades":len(closed),"wins":wins,"losses":len(closed)-wins,
        "win_rate_percent":round(wins/len(closed)*100,2) if closed else None,
        "net_points":round(sum(float(row["pnl_points"] or 0) for row in closed),5),
        "net_r":round(sum(r_values),5) if r_values else 0.0,
        "expectancy_r":round(sum(r_values)/len(r_values),5) if r_values else None,
        "profit_factor_r":round(gross_profit/gross_loss,5) if gross_loss else (None if not gross_profit else "infinite"),
        "max_drawdown_r":round(drawdown,5),
        "sample_warning":"Fewer than 30 closed shadow trades; descriptive only." if len(closed)<30 else None,
        "session_definition":"Approximate UTC 13:00–20:59; daylight-saving changes are not applied.",
        "broker_execution":{"enabled":False,"orders_enabled":False,"mode":"shadow_only"},
    }


def list_shadow_history(symbol: str | None = None, timeframe: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    clauses,params=[],[]
    if symbol:
        clauses.append("symbol=?");params.append(symbol)
    if timeframe:
        clauses.append("timeframe=?");params.append(timeframe)
    where=" WHERE "+" AND ".join(clauses) if clauses else ""
    with _database() as connection:
        rows=connection.execute(
            "SELECT * FROM shadow_signal_history"+where+" ORDER BY candle_time DESC LIMIT ?",
            (*params,max(1,min(int(limit),500)))
        ).fetchall()
    return [dict(row) for row in rows]


def risk_monitor_stats(
    risk_per_trade_percent: float = 1.0,
    daily_loss_limit_percent: float = 3.0,
    max_drawdown_limit_r: float = 10.0,
    max_consecutive_losses: int = 3,
) -> dict[str, Any]:
    """Estimate risk guardrail status from closed signal outcomes, not broker fills."""
    from datetime import datetime, timezone

    today = datetime.now(timezone.utc).date().isoformat()
    with _database() as connection:
        rows = connection.execute("""
            SELECT direction, entry, stop_loss, pnl_points, resolved_candle_time
            FROM signal_history
            WHERE outcome IN ('win','loss') AND pnl_points IS NOT NULL
            ORDER BY COALESCE(resolved_candle_time, candle_time) ASC, id ASC
        """).fetchall()

    all_r: list[float] = []
    today_r: list[float] = []
    loss_streak = 0
    current_loss_streak = 0
    for row in rows:
        try:
            risk = abs(float(row["entry"]) - float(row["stop_loss"]))
            if risk <= 0:
                continue
            value = float(row["pnl_points"]) / risk
        except (TypeError, ValueError):
            continue
        all_r.append(value)
        resolved = str(row["resolved_candle_time"] or "")
        if resolved[:10] == today:
            today_r.append(value)
    cumulative = peak = max_drawdown = 0.0
    for value in all_r:
        cumulative += value
        peak = max(peak, cumulative)
        max_drawdown = max(max_drawdown, peak - cumulative)
        if value < 0:
            current_loss_streak += 1
            loss_streak = max(loss_streak, current_loss_streak)
        else:
            current_loss_streak = 0

    daily_net_r = sum(today_r)
    estimated_daily_loss_percent = max(0.0, -daily_net_r * risk_per_trade_percent)
    daily_limit_reached = estimated_daily_loss_percent >= daily_loss_limit_percent
    drawdown_reached = max_drawdown >= max_drawdown_limit_r
    loss_streak_reached = current_loss_streak >= max_consecutive_losses
    return {
        "status": "ok",
        "basis": "closed_signal_outcomes_estimate_not_broker_account_equity",
        "date_utc": today,
        "risk_per_trade_percent": risk_per_trade_percent,
        "daily_loss_limit_percent": daily_loss_limit_percent,
        "max_drawdown_limit_r": max_drawdown_limit_r,
        "max_consecutive_losses_limit": max_consecutive_losses,
        "today": {
            "closed_signals": len(today_r),
            "net_r": round(daily_net_r, 4),
            "estimated_loss_percent": round(estimated_daily_loss_percent, 4),
            "daily_loss_limit_reached": daily_limit_reached,
        },
        "all_time": {
            "closed_signals": len(all_r),
            "max_drawdown_r": round(max_drawdown, 4),
            "max_loss_streak": loss_streak,
            "current_loss_streak": current_loss_streak,
            "max_drawdown_limit_reached": drawdown_reached,
            "loss_streak_limit_reached": loss_streak_reached,
        },
        "guardrail_status": "review_required" if daily_limit_reached or drawdown_reached or loss_streak_reached else "within_configured_thresholds",
        "enforcement": "monitor_only_no_signal_block_or_order_lockout",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
