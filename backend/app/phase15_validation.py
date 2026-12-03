"""Phase 15 validation, shadow-trade ledger and service stability diagnostics.

Research and virtual tracking only. This module has no broker execution capability.
"""
from __future__ import annotations

import json
import math
import os
import random
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median, pstdev
from typing import Any

_LOCK = threading.RLock()
TIMEFRAME_MINUTES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60, "H4": 240}


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db_path() -> Path:
    configured = os.getenv("SIGNAL_DB_PATH", "").strip()
    if configured:
        return Path(configured).expanduser().resolve().with_name("phase15_shadow.db")
    return Path(__file__).resolve().parents[1] / "data" / "phase15_shadow.db"


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

@contextmanager
def _session():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_phase15_db() -> None:
    with _LOCK, _session() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS shadow_trades (
          id TEXT PRIMARY KEY, symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
          direction TEXT NOT NULL, signal_time TEXT NOT NULL, entry_time TEXT NOT NULL,
          entry REAL NOT NULL, stop_loss REAL NOT NULL, take_profit REAL NOT NULL,
          status TEXT NOT NULL, exit_time TEXT, exit_price REAL, outcome TEXT,
          r_multiple REAL, last_candle_time TEXT, created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL, UNIQUE(symbol,timeframe,signal_time,direction)
        );
        CREATE INDEX IF NOT EXISTS idx_phase15_shadow_status ON shadow_trades(status,entry_time);
        CREATE TABLE IF NOT EXISTS shadow_candles (
          symbol TEXT NOT NULL, timeframe TEXT NOT NULL, candle_time TEXT NOT NULL,
          fingerprint TEXT NOT NULL, received_at TEXT NOT NULL,
          PRIMARY KEY(symbol,timeframe,candle_time)
        );
        CREATE TABLE IF NOT EXISTS stability_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL,
          event_time TEXT NOT NULL, details_json TEXT NOT NULL
        );
        """)


def _valid_candles(candles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    seen = set()
    for row in candles:
        try:
            stamp = str(row["time"])
            values = {key: float(row[key]) for key in ("open", "high", "low", "close")}
            if not all(math.isfinite(v) for v in values.values()):
                continue
            if values["high"] < max(values["open"], values["close"], values["low"]):
                continue
            if values["low"] > min(values["open"], values["close"], values["high"]):
                continue
            if stamp in seen:
                continue
            seen.add(stamp)
            rows.append({"time": stamp, **values})
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    rows.sort(key=lambda item: item["time"])
    return rows


def _regime(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) < 20:
        return {"regime": "insufficient_data", "trend": "unknown", "volatility": "unknown",
                "efficiency_ratio": None, "range_percent": None, "sample_size": len(rows)}
    closes = [r["close"] for r in rows]
    net = abs(closes[-1] - closes[0])
    path = sum(abs(closes[i] - closes[i-1]) for i in range(1, len(closes)))
    er = net / path if path else 0.0
    returns = [abs(closes[i] / closes[i-1] - 1) for i in range(1, len(closes)) if closes[i-1]]
    vol = mean(returns) if returns else 0.0
    span = (max(r["high"] for r in rows) - min(r["low"] for r in rows)) / max(abs(closes[-1]), 1e-12)
    trend = "trending" if er >= 0.38 else "ranging" if er <= 0.20 else "mixed"
    volatility = "high" if vol >= 0.0015 else "low" if vol <= 0.00035 else "normal"
    return {"regime": trend + "_" + volatility, "trend": trend, "volatility": volatility,
            "efficiency_ratio": round(er, 6), "mean_abs_return": round(vol, 8),
            "range_percent": round(span * 100, 6), "sample_size": len(rows)}


def _trade_stats(values: list[float]) -> dict[str, Any]:
    n = len(values)
    wins = sum(v > 0 for v in values)
    losses = sum(v < 0 for v in values)
    gross_win = sum(v for v in values if v > 0)
    gross_loss = abs(sum(v for v in values if v < 0))
    return {
        "sample_size": n, "wins": wins, "losses": losses,
        "win_rate_percent": round(wins / n * 100, 2) if n else None,
        "net_r": round(sum(values), 4), "mean_r": round(mean(values), 5) if n else None,
        "median_r": round(median(values), 5) if n else None,
        "profit_factor": round(gross_win / gross_loss, 4) if gross_loss else (None if not gross_win else "infinite"),
        "sample_warning": "Small sample: treat statistics as descriptive only." if n < 30 else None,
    }


def _sma_sensitivity(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Transparent SMA crossover proxy; not the production signal strategy."""
    closes = [row["close"] for row in rows]
    grid = [(5, 20), (5, 35), (9, 21), (9, 34), (14, 34), (14, 55)]
    results = []
    for fast, slow in grid:
        if len(closes) <= slow + 2:
            continue
        position = 0
        entry = None
        outcomes = []
        for i in range(slow - 1, len(closes)):
            fast_avg = sum(closes[i-fast+1:i+1]) / fast
            slow_avg = sum(closes[i-slow+1:i+1]) / slow
            next_position = 1 if fast_avg > slow_avg else -1 if fast_avg < slow_avg else 0
            if position and next_position != position and entry is not None:
                outcomes.append((closes[i] - entry) * position)
                entry = None
            if next_position and next_position != position:
                entry = closes[i]
            position = next_position
        if position and entry is not None:
            outcomes.append((closes[-1] - entry) * position)
        results.append({
            "fast_period": fast, "slow_period": slow,
            "closed_proxy_trades": len(outcomes),
            "net_price_points": round(sum(outcomes), 6),
            "win_rate_percent": round(sum(x > 0 for x in outcomes) / len(outcomes) * 100, 2) if outcomes else None,
        })
    return {
        "status": "diagnostic_proxy",
        "method": "Predeclared SMA crossover grid; close-to-close price points, no costs, no production signal engine.",
        "configurations": results,
        "warning": "This sensitivity screen is not equivalent to tuning or validating the production strategy.",
    }


def build_historical_validation(candles: list[dict[str, Any]], trades_r: list[float] | None = None,
                                *, walk_forward_folds: int = 4, monte_carlo_runs: int = 1000,
                                seed: int = 1501) -> dict[str, Any]:
    rows = _valid_candles(candles)
    if not 1 <= walk_forward_folds <= 10 or not 100 <= monte_carlo_runs <= 10000:
        raise ValueError("walk_forward_folds must be 1..10 and monte_carlo_runs 100..10000.")
    if len(rows) < 40:
        return {"status": "insufficient_data", "candle_count": len(rows),
                "minimum_candles": 40, "broker_execution": {"enabled": False, "orders_enabled": False}}
    # Non-overlapping chronological slices expose regime changes across the sample.
    chunk = max(20, len(rows) // walk_forward_folds)
    regimes = []
    for start in range(0, len(rows), chunk):
        segment = rows[start:start + chunk]
        if len(segment) >= 20:
            regimes.append({"start": segment[0]["time"], "end": segment[-1]["time"],
                            **_regime(segment)})
    regimes_seen = {item["regime"] for item in regimes}
    values = [float(v) for v in (trades_r or []) if isinstance(v, (int, float)) and math.isfinite(float(v))]
    stats = _trade_stats(values)
    rng = random.Random(seed)
    mc_final = []
    if values:
        for _ in range(monte_carlo_runs):
            equity = 0.0
            for _ in values:
                equity += rng.choice(values)
            mc_final.append(equity)
    mc = {
        "runs": monte_carlo_runs if values else 0,
        "seed": seed,
        "final_net_r_p05": round(sorted(mc_final)[int((len(mc_final)-1)*0.05)], 4) if mc_final else None,
        "final_net_r_median": round(median(mc_final), 4) if mc_final else None,
        "final_net_r_p95": round(sorted(mc_final)[int((len(mc_final)-1)*0.95)], 4) if mc_final else None,
        "method": "With-replacement bootstrap of supplied closed-trade R multiples; not a forecast.",
    }
    split = int(len(rows) * 0.70)
    train, test = rows[:split], rows[split:]
    # Walk-forward folds are chronological and never shuffle future candles into training.
    folds = []
    for i in range(1, walk_forward_folds + 1):
        train_end = max(20, int(len(rows) * (0.5 + 0.4 * (i-1) / max(1, walk_forward_folds-1))))
        test_end = min(len(rows), train_end + max(1, len(rows)//(walk_forward_folds*5)))
        if test_end > train_end:
            folds.append({"fold": i, "train_candles": train_end,
                          "test_candles": test_end-train_end,
                          "train_end": rows[train_end-1]["time"],
                          "test_start": rows[train_end]["time"],
                          "test_end": rows[test_end-1]["time"]})
    return {
        "status": "ok", "candle_count": len(rows), "regime_segments": regimes,
        "regime_coverage": {"regimes_observed": sorted(regimes_seen),
                            "trending": any("trending" in x for x in regimes_seen),
                            "ranging": any("ranging" in x for x in regimes_seen),
                            "high_volatility": any("high" in x for x in regimes_seen),
                            "low_volatility": any("low" in x for x in regimes_seen),
                            "stability_note": "Regime coverage is descriptive; absent regimes need additional history."},
        "walk_forward": {"folds": folds, "chronological": True},
        "out_of_sample": {"training_candles": len(train), "holdout_candles": len(test),
                          "split_percent": 70, "holdout_is_last": True},
        "trade_distribution": stats,
        "sample_size_check": {"closed_trades": len(values), "minimum_recommended": 30,
                              "adequate_for_descriptive_review": len(values) >= 30},
        "monte_carlo": mc,
        "parameter_sensitivity": _sma_sensitivity(rows),
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }


def record_shadow_signal(*, symbol: str, timeframe: str, signal: dict[str, Any],
                         entry_price: float, entry_time: str) -> dict[str, Any]:
    direction = signal.get("direction")
    if direction not in {"BUY", "SELL"}:
        return {"status": "no_trade", "reason": "Signal direction is WAIT or invalid."}
    try:
        stop = float(signal["stop_loss"])
        targets = signal.get("take_profits") or []
        target = float(targets[0]["price"] if isinstance(targets[0], dict) else targets[0])
        entry = float(entry_price)
    except (IndexError, KeyError, TypeError, ValueError):
        return {"status": "rejected", "reason": "Entry, stop-loss or first take-profit is missing."}
    if not all(math.isfinite(v) for v in (entry, stop, target)) or (direction == "BUY" and not stop < entry < target) or (direction == "SELL" and not target < entry < stop):
        return {"status": "rejected", "reason": "Virtual trade levels are invalid."}
    signal_time = str(signal.get("candle_time") or entry_time)
    trade_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{symbol}|{timeframe}|{signal_time}|{direction}"))
    now = _utc()
    with _LOCK, _connect() as conn:
        cur = conn.execute("""INSERT OR IGNORE INTO shadow_trades
          (id,symbol,timeframe,direction,signal_time,entry_time,entry,stop_loss,take_profit,status,last_candle_time,created_at,updated_at)
          VALUES (?,?,?,?,?,?,?,?,?,'open',?,?,?)""",
          (trade_id,symbol,timeframe,direction,signal_time,entry_time,entry,stop,target,entry_time,now,now))
        inserted = cur.rowcount == 1
        row = conn.execute("SELECT * FROM shadow_trades WHERE id=?", (trade_id,)).fetchone()
    return {"status": "created" if inserted else "duplicate", "trade": dict(row),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "virtual_only"}}


def reconcile_shadow_candle(*, symbol: str, timeframe: str, candle: dict[str, Any]) -> dict[str, Any]:
    rows = _valid_candles([candle])
    if not rows:
        return {"status": "invalid_candle", "resolved": 0, "duplicate": False}
    c = rows[0]
    fingerprint = json.dumps([c[k] for k in ("open","high","low","close")], separators=(",",":"))
    now = _utc()
    resolved = 0
    with _LOCK, _connect() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO shadow_candles VALUES (?,?,?,?,?)",
                           (symbol,timeframe,c["time"],fingerprint,now))
        if cur.rowcount == 0:
            prior = conn.execute("SELECT fingerprint FROM shadow_candles WHERE symbol=? AND timeframe=? AND candle_time=?",
                                 (symbol,timeframe,c["time"])).fetchone()
            if prior and prior["fingerprint"] != fingerprint:
                conn.execute("INSERT INTO stability_events(event_type,event_time,details_json) VALUES (?,?,?)",
                             ("duplicate_candle_conflict",now,json.dumps({"symbol":symbol,"timeframe":timeframe,"time":c["time"]})))
            return {"status":"duplicate_candle","resolved":0,"duplicate":True}
        open_trades = conn.execute("SELECT * FROM shadow_trades WHERE symbol=? AND timeframe=? AND status='open' AND entry_time<?",
                                   (symbol,timeframe,c["time"])).fetchall()
        for trade in open_trades:
            direction = trade["direction"]
            stop_hit = c["low"] <= trade["stop_loss"] if direction == "BUY" else c["high"] >= trade["stop_loss"]
            target_hit = c["high"] >= trade["take_profit"] if direction == "BUY" else c["low"] <= trade["take_profit"]
            if not (stop_hit or target_hit):
                conn.execute("UPDATE shadow_trades SET last_candle_time=?,updated_at=? WHERE id=?",
                             (c["time"],now,trade["id"]))
                continue
            # Conservative same-candle ambiguity: stop wins if both levels touched.
            outcome = "loss" if stop_hit else "win"
            exit_price = trade["stop_loss"] if stop_hit else trade["take_profit"]
            risk = abs(trade["entry"] - trade["stop_loss"])
            reward = (exit_price - trade["entry"]) * (1 if direction == "BUY" else -1)
            r_multiple = reward / risk if risk else None
            conn.execute("""UPDATE shadow_trades SET status='closed',exit_time=?,exit_price=?,outcome=?,
              r_multiple=?,last_candle_time=?,updated_at=? WHERE id=?""",
              (c["time"],exit_price,outcome,r_multiple,c["time"],now,trade["id"]))
            resolved += 1
    return {"status":"ok","resolved":resolved,"duplicate":False,
            "same_candle_policy":"stop_loss_first","broker_execution":{"enabled":False,"orders_enabled":False}}


def shadow_status(limit: int = 100) -> dict[str, Any]:
    init_phase15_db()
    with _LOCK, _connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM shadow_trades ORDER BY created_at DESC LIMIT ?",(max(1,min(500,limit)),))]
        counts = {r["status"]:r["n"] for r in conn.execute("SELECT status,COUNT(*) n FROM shadow_trades GROUP BY status")}
        events = [dict(r) for r in conn.execute("SELECT event_type,event_time,details_json FROM stability_events ORDER BY id DESC LIMIT 20")]
    return {"status":"ok","trades":rows,"counts":counts,"recent_stability_events":events,
            "recovery":{"open_virtual_trades_recovered":counts.get("open",0),"persistent_store":"sqlite"},
            "broker_execution":{"enabled":False,"orders_enabled":False}}


def record_stability_event(event_type: str, details: dict[str, Any] | None = None) -> None:
    init_phase15_db()
    with _LOCK, _connect() as conn:
        conn.execute("INSERT INTO stability_events(event_type,event_time,details_json) VALUES (?,?,?)",
                     (str(event_type)[:80],_utc(),json.dumps(details or {},default=str)[:4000]))


def stability_report() -> dict[str, Any]:
    init_phase15_db()
    db = _db_path()
    with _LOCK, _connect() as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        table_counts = {name:conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                        for name in ("shadow_trades","shadow_candles","stability_events")}
        last_event = conn.execute("SELECT event_time FROM stability_events ORDER BY id DESC LIMIT 1").fetchone()
    return {"status":"ok" if integrity=="ok" else "degraded","database":{"integrity":integrity,"counts":table_counts,"path_configured":bool(os.getenv("SIGNAL_DB_PATH")),"last_event":last_event[0] if last_event else None},
            "duplicate_candle_guard":"unique(symbol,timeframe,candle_time)",
            "restart_recovery":"open virtual trades persist in SQLite and are loaded on status request",
            "long_running_service":"process uptime and reconnect attempts are monitored by existing system health endpoints; MT5 reconnect state remains authoritative",
            "broker_execution":{"enabled":False,"orders_enabled":False}}
