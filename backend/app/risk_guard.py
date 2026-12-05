"""Persistent, fail-closed signal risk guard. No broker execution."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

def _db_path() -> Path:
    configured = os.getenv("RISK_GUARD_DB_PATH", "").strip()
    return Path(configured) if configured else Path("data") / "risk_guard.sqlite3"

def _connect():
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.execute("CREATE TABLE IF NOT EXISTS risk_guard_state (id INTEGER PRIMARY KEY CHECK(id=1), kill_switch INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("INSERT OR IGNORE INTO risk_guard_state (id, kill_switch) VALUES (1, 0)")
    conn.commit()
    return conn

def get_risk_guard_state() -> dict[str, Any]:
    try:
        with _connect() as conn:
            row = conn.execute("SELECT kill_switch, updated_at FROM risk_guard_state WHERE id=1").fetchone()
        if row is None:
            return {"status": "unavailable", "reason": "Risk guard state row is missing."}
        return {"status": "ok", "kill_switch_enabled": bool(row[0]), "updated_at": row[1],
                "daily_loss_limit_percent": float(os.getenv("DAILY_LOSS_LIMIT_PERCENT", "3.0")),
                "broker_execution": {"enabled": False, "orders_enabled": False}}
    except Exception as exc:
        return {"status": "unavailable", "reason": str(exc), "kill_switch_enabled": True,
                "broker_execution": {"enabled": False, "orders_enabled": False}}

def set_kill_switch(enabled: bool) -> dict[str, Any]:
    with _connect() as conn:
        conn.execute("UPDATE risk_guard_state SET kill_switch=?, updated_at=CURRENT_TIMESTAMP WHERE id=1", (int(enabled),))
    return get_risk_guard_state()

def evaluate_signal_risk(account: dict[str, Any]) -> dict[str, Any]:
    state = get_risk_guard_state()
    if state.get("status") != "ok":
        return {"allowed": False, "reason": "Risk guard state unavailable; fail-closed.", "status": "blocked"}
    if state["kill_switch_enabled"]:
        return {"allowed": False, "reason": "Emergency kill switch is enabled.", "status": "blocked"}
    if account.get("status") != "ok":
        return {"allowed": False, "reason": "MT5 account snapshot unavailable; risk cannot be verified.", "status": "blocked"}
    loss = account.get("daily_loss_percent_estimate")
    if loss is None:
        return {"allowed": False, "reason": "Daily account P/L unavailable; daily loss limit cannot be verified.", "status": "blocked"}
    try:
        loss = float(loss)
        limit = float(os.getenv("DAILY_LOSS_LIMIT_PERCENT", "3.0"))
    except (TypeError, ValueError):
        return {"allowed": False, "reason": "Invalid daily loss guard configuration.", "status": "blocked"}
    if not (0 <= limit <= 100) or not (loss >= 0):
        return {"allowed": False, "reason": "Invalid daily loss data or configuration.", "status": "blocked"}
    if loss >= limit:
        return {"allowed": False, "reason": f"Daily loss limit reached ({loss:.2f}% >= {limit:.2f}%).", "status": "blocked",
                "daily_loss_percent": loss, "daily_loss_limit_percent": limit}
    return {"allowed": True, "status": "ok", "daily_loss_percent": loss,
            "daily_loss_limit_percent": limit, "kill_switch_enabled": False}
