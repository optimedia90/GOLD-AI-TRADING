"""SQLite persistence for rule-based signal assessments and TP1/SL outcomes.

This module records technical assessments only. It does not place or manage broker orders.
P/L is stored in XAUUSD price points, not account-currency money.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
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
            "take_profits_json": "TEXT NOT NULL DEFAULT '[]'",
            "touch_sequence_json": "TEXT NOT NULL DEFAULT '[]'",
            "lifecycle_status": "TEXT NOT NULL DEFAULT 'unknown'",
            "expires_at": "TEXT",
            "invalidation_json": "TEXT NOT NULL DEFAULT '{}'",
            "lifecycle_updated_at": "TEXT",
            "outcome_detail": "TEXT NOT NULL DEFAULT '{}'",
        }.items():
            if column not in existing_columns:
                connection.execute(
                    f"ALTER TABLE signal_history ADD COLUMN {column} {definition}"
                )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_signal_history_created "
            "ON signal_history(created_at DESC)"
        )
        connection.execute("PRAGMA user_version = 2")


def database_health() -> dict[str, Any]:
    """Check the actual SQLite file and schema; never report connected by assumption."""
    path = _db_path()
    try:
        with _database() as connection:
            check = connection.execute("PRAGMA quick_check").fetchone()
            integrity = str(check[0]) if check else "unknown"
            tables = {
                row["name"] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            required = {"signal_history", "shadow_signal_history"}
            missing = sorted(required - tables)
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            counts = {}
            for table in sorted(required & tables):
                counts[table] = int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        healthy = integrity.lower() == "ok" and not missing
        return {
            "status": "connected" if healthy else "degraded",
            "engine": "SQLite",
            "path": str(path),
            "exists": path.is_file(),
            "integrity": integrity,
            "schema_version": version,
            "missing_tables": missing,
            "record_counts": counts,
        }
    except (sqlite3.Error, OSError) as exc:
        return {
            "status": "error",
            "engine": "SQLite",
            "path": str(path),
            "exists": path.is_file(),
            "integrity": "unavailable",
            "message": str(exc),
        }


def backup_database(destination: str | None = None) -> dict[str, Any]:
    """Create a consistent SQLite backup using SQLite's online backup API."""
    source_path = _db_path()
    if not source_path.is_file():
        raise FileNotFoundError(f"Signal database does not exist: {source_path}")
    if destination:
        backup_path = Path(destination).expanduser().resolve()
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        backup_path = source_path.parent / "backups" / f"signals_{stamp}.db"
    if backup_path == source_path.resolve():
        raise ValueError("Backup destination must not be the live database file.")
    if backup_path.exists():
        raise FileExistsError(f"Backup destination already exists: {backup_path}")
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(f"{source_path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    target = sqlite3.connect(backup_path, timeout=10)
    try:
        source.backup(target)
        integrity = target.execute("PRAGMA quick_check").fetchone()
        if not integrity or str(integrity[0]).lower() != "ok":
            raise sqlite3.DatabaseError("Backup integrity check failed.")
    finally:
        target.close()
        source.close()
    return {
        "status": "ok", "backup_path": str(backup_path),
        "size_bytes": backup_path.stat().st_size,
        "integrity": "ok", "source_path": str(source_path),
    }


def restore_database(backup_source: str) -> dict[str, Any]:
    """Restore a validated backup atomically, first preserving the current database."""
    source_path = Path(backup_source).expanduser().resolve()
    live_path = _db_path().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {source_path}")
    if source_path == live_path:
        raise ValueError("Restore source must be different from the live database.")
    live_path.parent.mkdir(parents=True, exist_ok=True)
    check_source = sqlite3.connect(f"{source_path.as_uri()}?mode=ro", uri=True, timeout=10)
    try:
        integrity = check_source.execute("PRAGMA quick_check").fetchone()
        tables = {row[0] for row in check_source.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        required = {"signal_history", "shadow_signal_history"}
        if not integrity or str(integrity[0]).lower() != "ok" or not required.issubset(tables):
            raise sqlite3.DatabaseError("Restore source failed integrity or required-schema validation.")
    finally:
        check_source.close()

    preserved = backup_database() if live_path.is_file() else None
    temporary_path = live_path.with_name(live_path.name + ".restore.tmp")
    if temporary_path.exists():
        temporary_path.unlink()
    source = sqlite3.connect(f"{source_path.as_uri()}?mode=ro", uri=True, timeout=10)
    target = sqlite3.connect(temporary_path, timeout=10)
    try:
        source.backup(target)
        result = target.execute("PRAGMA quick_check").fetchone()
        if not result or str(result[0]).lower() != "ok":
            raise sqlite3.DatabaseError("Restored temporary database failed integrity check.")
    except Exception:
        target.close()
        source.close()
        if temporary_path.exists():
            temporary_path.unlink()
        raise
    else:
        target.close()
        source.close()
    os.replace(temporary_path, live_path)
    return {
        "status": "ok", "restored_from": str(source_path),
        "database_path": str(live_path),
        "pre_restore_backup": preserved.get("backup_path") if preserved else None,
        "integrity": "ok",
    }


def record_signal(symbol: str, timeframe: str, signal: dict[str, Any]) -> int | None:
    """Persist one completed-candle assessment and its complete Phase 7 lifecycle metadata."""
    candle_time = signal.get("candle_time")
    if not candle_time:
        return None

    direction = signal.get("direction", "WAIT")
    if direction not in {"BUY", "SELL", "WAIT"}:
        direction = "WAIT"
    take_profits = signal.get("take_profits") or []
    tp1 = take_profits[0].get("price") if take_profits else None
    phase7 = signal.get("phase7") or {}
    lifecycle = phase7.get("lifecycle") or {}
    invalidation = lifecycle.get("invalidation") or {}
    is_trade_setup = direction in {"BUY", "SELL"} and signal.get("entry") is not None and signal.get("stop_loss") is not None and tp1 is not None
    outcome = "pending" if is_trade_setup else "no_trade"

    with _database() as connection:
        connection.execute("""
            INSERT INTO signal_history (
                symbol, timeframe, candle_time, direction, signal_status,
                entry, stop_loss, take_profit_1, confidence, indicators_json,
                reason, method, outcome, take_profits_json, touch_sequence_json,
                lifecycle_status, expires_at, invalidation_json, lifecycle_updated_at,
                outcome_detail
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?, ?, ?, '{}')
            ON CONFLICT(symbol, timeframe, candle_time) DO NOTHING
        """, (
            symbol, timeframe, candle_time, direction, signal.get("status", "unknown"),
            signal.get("entry"), signal.get("stop_loss"), tp1,
            int(signal.get("confidence") or 0),
            json.dumps(signal.get("indicators") or {}, separators=(",", ":")),
            signal.get("reason", ""), signal.get("method", ""), outcome,
            json.dumps(take_profits, separators=(",", ":")),
            lifecycle.get("status", "unknown"), lifecycle.get("expires_at"),
            json.dumps(invalidation, separators=(",", ":")),
            datetime.now(timezone.utc).isoformat(),
        ))
        row = connection.execute(
            "SELECT id FROM signal_history WHERE symbol=? AND timeframe=? AND candle_time=?",
            (symbol, timeframe, candle_time),
        ).fetchone()
        return int(row["id"]) if row else None


def resolve_outcomes(symbol: str, timeframe: str, completed_candles: list[dict[str, Any]]) -> int:
    """Track target touch order, expiry and close-based invalidation using later closed candles.

    If SL and one or more targets occur in the same OHLC candle, SL wins because
    intrabar ordering cannot be inferred from OHLC data. A signal is a win only
    after its furthest configured target is reached; earlier targets remain partial.
    """
    resolved = 0
    now = datetime.now(timezone.utc).isoformat()
    with _database() as connection:
        rows = connection.execute("""
            SELECT * FROM signal_history
            WHERE symbol=? AND timeframe=? AND outcome='pending'
            ORDER BY candle_time ASC
        """, (symbol, timeframe)).fetchall()

        for row in rows:
            direction = row["direction"]
            sl = row["stop_loss"]
            entry = row["entry"]
            try:
                targets = json.loads(row["take_profits_json"] or "[]")
            except (TypeError, json.JSONDecodeError):
                targets = []
            targets = [item for item in targets if isinstance(item, dict) and item.get("price") is not None]
            if sl is None or entry is None or not targets:
                continue
            sequence = json.loads(row["touch_sequence_json"] or "[]")
            touched = {item.get("target") for item in sequence}
            later = [c for c in completed_candles if c.get("time", "") > row["candle_time"]]
            expiry = row["expires_at"]
            final_outcome = None
            exit_price = None
            resolved_time = None
            detail: dict[str, Any] = {}

            for candle in later:
                high, low = float(candle["high"]), float(candle["low"])
                close = float(candle.get("close", (high + low) / 2))
                hit_sl = low <= float(sl) if direction == "BUY" else high >= float(sl)
                touched_now = []
                for index, target in enumerate(targets, start=1):
                    label = str(target.get("level") or f"TP{index}")
                    price = float(target["price"])
                    hit = high >= price if direction == "BUY" else low <= price
                    if hit and label not in touched:
                        touched_now.append((index, label, price))
                if hit_sl:
                    final_outcome, exit_price, resolved_time = "loss", float(sl), candle["time"]
                    detail = {
                        "resolution_rule": "stop_first_when_same_candle_is_ambiguous",
                        "ambiguous_same_candle_targets": [label for _, label, _ in touched_now],
                        "targets_touched_before_stop": sorted(touched),
                    }
                    break
                for index, label, price in touched_now:
                    sequence.append({"target": label, "price": price, "candle_time": candle["time"], "sequence": len(sequence) + 1})
                    touched.add(label)
                # The final configured target closes the shadow outcome.
                final_label = str(targets[-1].get("level") or f"TP{len(targets)}")
                if final_label in touched:
                    final_outcome, exit_price, resolved_time = "win", float(targets[-1]["price"]), candle["time"]
                    detail = {"resolution_rule": "final_configured_target_reached", "targets_touched": sorted(touched)}
                    break
                if expiry and candle["time"] >= expiry:
                    final_outcome, exit_price, resolved_time = "no_trade", close, candle["time"]
                    detail = {"resolution_rule": "expired_before_final_target", "targets_touched": sorted(touched)}
                    break
                invalidation = json.loads(row["invalidation_json"] or "{}")
                invalidation_price = invalidation.get("price")
                if invalidation_price is not None:
                    invalidated = close <= float(invalidation_price) if direction == "BUY" else close >= float(invalidation_price)
                    if invalidated:
                        final_outcome, exit_price, resolved_time = "loss", float(invalidation_price), candle["time"]
                        detail = {"resolution_rule": "completed_candle_close_beyond_invalidation", "targets_touched": sorted(touched)}
                        break

            if final_outcome:
                pnl_points = (
                    float(exit_price) - float(entry)
                    if direction == "BUY" else float(entry) - float(exit_price)
                )
                connection.execute("""
                    UPDATE signal_history
                    SET outcome=?, exit_price=?, pnl_points=?, resolved_candle_time=?,
                        touch_sequence_json=?, lifecycle_status=?, lifecycle_updated_at=?,
                        outcome_detail=?
                    WHERE id=? AND outcome='pending'
                """, (
                    final_outcome, exit_price, round(pnl_points, 5), resolved_time,
                    json.dumps(sequence, separators=(",", ":")),
                    "expired" if final_outcome == "no_trade" else "resolved",
                    now, json.dumps(detail, separators=(",", ":")), row["id"],
                ))
                resolved += 1
            else:
                lifecycle_status = "active"
                if expiry and later and later[-1].get("time", "") >= expiry:
                    lifecycle_status = "expired"
                connection.execute("""
                    UPDATE signal_history
                    SET touch_sequence_json=?, lifecycle_status=?, lifecycle_updated_at=?
                    WHERE id=? AND outcome='pending'
                """, (
                    json.dumps(sequence, separators=(",", ":")),
                    lifecycle_status, now, row["id"],
                ))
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
        item["take_profits"] = json.loads(item.pop("take_profits_json", "[]") or "[]")
        item["touch_sequence"] = json.loads(item.pop("touch_sequence_json", "[]") or "[]")
        item["invalidation"] = json.loads(item.pop("invalidation_json", "{}") or "{}")
        item["outcome_detail"] = json.loads(item.pop("outcome_detail", "{}") or "{}")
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
                SUM(CASE WHEN outcome='win' THEN 1 ELSE 0 END) AS wins,
                SUM(CASE WHEN outcome='loss' THEN 1 ELSE 0 END) AS losses,
                SUM(CASE WHEN outcome='pending' THEN 1 ELSE 0 END) AS pending,
                SUM(CASE WHEN outcome='no_trade' THEN 1 ELSE 0 END) AS no_trade,
                COALESCE(SUM(CASE WHEN outcome IN ('win','loss') THEN pnl_points ELSE 0 END), 0) AS net_points
            FROM signal_history
        """ + where, params).fetchone()
        trade_filter = where + (" AND " if where else " WHERE ") + "outcome IN ('win','loss')"
        trades = connection.execute("""
            SELECT direction, entry, stop_loss, pnl_points, candle_time
            FROM signal_history
        """ + trade_filter + " ORDER BY candle_time ASC", params).fetchall()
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
                take_profits_json TEXT NOT NULL DEFAULT '[]',
                touch_sequence_json TEXT NOT NULL DEFAULT '[]',
                UNIQUE(symbol,timeframe,candle_time)
            )
        """)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(shadow_signal_history)")}
        for column in ("take_profits_json", "touch_sequence_json"):
            if column not in columns:
                connection.execute(
                    f"ALTER TABLE shadow_signal_history ADD COLUMN {column} TEXT NOT NULL DEFAULT '[]'"
                )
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
                outcome,reason,take_profits_json,touch_sequence_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(symbol,timeframe,candle_time) DO NOTHING
        """, (
            symbol,timeframe,candle_time,baseline_direction,
            "SELL" if valid_setup else "WAIT",int(valid_setup),session,
            signal.get("entry") if valid_setup else None,
            signal.get("stop_loss") if valid_setup else None,
            tp1 if valid_setup else None,outcome,reason,
            json.dumps([{"level": item.get("level", f"TP{index + 1}"), "price": item.get("price")}
                        for index, item in enumerate(take_profits)
                        if isinstance(item, dict) and item.get("price") is not None] if valid_setup else []),
            "[]",
        ))
        row = connection.execute(
            "SELECT id FROM shadow_signal_history WHERE symbol=? AND timeframe=? AND candle_time=?",
            (symbol,timeframe,candle_time),
        ).fetchone()
        return int(row["id"]) if row else None


def resolve_shadow_outcomes(symbol: str, timeframe: str, completed_candles: list[dict[str, Any]]) -> int:
    """Track ordered TP1/TP2/TP3 touches and resolve only at SL or final target.

    If SL and any target occur in one OHLC candle, intrabar order is unknowable;
    record the ambiguity and conservatively resolve SL first.
    """
    resolved = 0
    with _database() as connection:
        rows = connection.execute("""
            SELECT * FROM shadow_signal_history
            WHERE symbol=? AND timeframe=? AND outcome='pending'
            ORDER BY candle_time ASC
        """, (symbol, timeframe)).fetchall()
        for row in rows:
            sl = float(row["stop_loss"])
            targets = json.loads(row["take_profits_json"] or "[]")
            if not targets and row["take_profit_1"] is not None:
                targets = [{"level": "TP1", "price": float(row["take_profit_1"])}]
            sequence = json.loads(row["touch_sequence_json"] or "[]")
            touched = {item.get("level") for item in sequence if item.get("event") == "target_touch"}
            for candle in completed_candles:
                candle_time = candle.get("time", "")
                if candle_time <= row["candle_time"]:
                    continue
                high, low = float(candle["high"]), float(candle["low"])
                hit_sl = high >= sl
                newly_hit = []
                for target in targets:
                    level = str(target.get("level", "TP"))
                    price = float(target["price"])
                    if level in touched:
                        continue
                    if low <= price:
                        newly_hit.append((level, price))
                if hit_sl:
                    sequence.append({
                        "event": "stop_loss_touch", "price": sl,
                        "candle_time": candle_time,
                        "ambiguous_same_candle_targets": [level for level, _ in newly_hit],
                        "resolution_rule": "stop_first_when_intrabar_order_is_unknown",
                    })
                    entry = float(row["entry"])
                    pnl = entry - sl
                    connection.execute("""
                        UPDATE shadow_signal_history
                        SET outcome='loss',exit_price=?,pnl_points=?,resolved_candle_time=?,
                            touch_sequence_json=?
                        WHERE id=? AND outcome='pending'
                    """, (sl, round(pnl, 5), candle_time,
                          json.dumps(sequence, separators=(",", ":")), row["id"]))
                    resolved += 1
                    break
                if newly_hit:
                    for level, price in newly_hit:
                        sequence.append({
                            "event": "target_touch", "level": level,
                            "price": price, "candle_time": candle_time,
                            "sequence_note": "OHLC proves level was touched; intrabar order between targets is unknown",
                        })
                        touched.add(level)
                    last_target = newly_hit[-1]
                    is_final_target = bool(targets) and all(
                        str(item.get("level", "TP")) in touched for item in targets
                    )
                    if is_final_target:
                        entry = float(row["entry"])
                        pnl = entry - last_target[1]
                        connection.execute("""
                            UPDATE shadow_signal_history
                            SET outcome='win',exit_price=?,pnl_points=?,resolved_candle_time=?,
                                touch_sequence_json=?
                            WHERE id=? AND outcome='pending'
                        """, (last_target[1], round(pnl, 5), candle_time,
                              json.dumps(sequence, separators=(",", ":")), row["id"]))
                        resolved += 1
                        break
            else:
                if sequence != json.loads(row["touch_sequence_json"] or "[]"):
                    connection.execute("""
                        UPDATE shadow_signal_history SET touch_sequence_json=?
                        WHERE id=? AND outcome='pending'
                    """, (json.dumps(sequence, separators=(",", ":")), row["id"]))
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
