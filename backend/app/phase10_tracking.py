"""Persistent Phase 10 risk tracking and synchronized portfolio statistics.

Equity drawdown is measured only from the first saved snapshot onward. It does
not invent a historical account high-water mark before monitoring began.
"""
from __future__ import annotations

import hashlib
import math
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "phase10_tracking.sqlite3"


def _db_path() -> Path:
    return Path(os.getenv("GOLD_RISK_TRACKING_DB", str(_DEFAULT_DB))).expanduser()


def init_tracking_db() -> None:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS equity_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_key TEXT NOT NULL,
                captured_at TEXT NOT NULL,
                balance REAL NOT NULL,
                equity REAL NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_equity_account_time ON equity_snapshots(account_key, captured_at)")
        conn.commit()


def _account_key(account: dict[str, Any]) -> str:
    # Keep broker login/account identifiers out of the persisted table.
    raw = str(account.get("server") or "unknown") + "|" + str(account.get("login") or "unknown")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def record_equity_snapshot(account: dict[str, Any]) -> dict[str, Any]:
    if account.get("status") != "ok" or account.get("equity") is None or account.get("balance") is None:
        return {"status": "unavailable", "drawdown_percent": None, "message": "A valid MT5 balance/equity snapshot is required."}
    init_tracking_db()
    now = datetime.now(timezone.utc).isoformat()
    key = _account_key(account)
    path = _db_path()
    with sqlite3.connect(path) as conn:
        # Avoid inflating history when the dashboard polls repeatedly within a minute.
        last = conn.execute(
            "SELECT captured_at FROM equity_snapshots WHERE account_key=? ORDER BY id DESC LIMIT 1", (key,)
        ).fetchone()
        should_insert = True
        if last:
            try:
                previous = datetime.fromisoformat(last[0])
                should_insert = (datetime.now(timezone.utc) - previous).total_seconds() >= 60
            except (TypeError, ValueError):
                should_insert = True
        if should_insert:
            conn.execute(
                "INSERT INTO equity_snapshots(account_key,captured_at,balance,equity) VALUES(?,?,?,?)",
                (key, now, float(account["balance"]), float(account["equity"])),
            )
        rows = conn.execute(
            "SELECT captured_at,equity FROM equity_snapshots WHERE account_key=? ORDER BY id ASC", (key,)
        ).fetchall()
        conn.commit()
    peak = max((float(row[1]) for row in rows), default=float(account["equity"]))
    current = float(account["equity"])
    dd = max(0.0, (peak - current) / peak * 100.0) if peak > 0 else None
    return {
        "status": "ok", "drawdown_percent": round(dd, 6) if dd is not None else None,
        "peak_equity": round(peak, 2), "current_equity": round(current, 2),
        "snapshots_recorded": len(rows), "tracking_started_at": rows[0][0] if rows else now,
        "last_snapshot_at": rows[-1][0] if rows else now,
        "scope": "since_tracking_started",
        "note": "Peak-to-current equity drawdown from persisted snapshots. Historical equity before tracking began is not available.",
    }


def calculate_portfolio_correlation(candles_by_symbol: dict[str, list[dict[str, Any]]], *, min_observations: int = 30) -> dict[str, Any]:
    """Pearson correlation of aligned completed-candle close-to-close returns."""
    closes: dict[str, dict[str, float]] = {}
    for symbol, candles in candles_by_symbol.items():
        points: dict[str, float] = {}
        for candle in candles:
            if candle.get("is_closed") is False:
                continue
            try:
                stamp, close = str(candle["time"]), float(candle["close"])
                if math.isfinite(close) and close > 0:
                    points[stamp] = close
            except (KeyError, TypeError, ValueError):
                continue
        closes[symbol] = points
    symbols = sorted(closes)
    pairs = []
    matrix: dict[str, dict[str, float | None]] = {s: {} for s in symbols}
    for symbol in symbols:
        matrix[symbol][symbol] = 1.0 if len(closes[symbol]) >= min_observations + 1 else None
    for i, left in enumerate(symbols):
        for right in symbols[i + 1:]:
            common = sorted(set(closes[left]).intersection(closes[right]))
            returns_left, returns_right = [], []
            for previous, current in zip(common, common[1:]):
                if closes[left][previous] > 0 and closes[right][previous] > 0:
                    returns_left.append(closes[left][current] / closes[left][previous] - 1.0)
                    returns_right.append(closes[right][current] / closes[right][previous] - 1.0)
            corr = None
            if len(returns_left) >= min_observations:
                mean_l = sum(returns_left) / len(returns_left)
                mean_r = sum(returns_right) / len(returns_right)
                cov = sum((a-mean_l)*(b-mean_r) for a,b in zip(returns_left,returns_right))
                var_l = sum((a-mean_l)**2 for a in returns_left)
                var_r = sum((b-mean_r)**2 for b in returns_right)
                if var_l > 0 and var_r > 0:
                    corr = max(-1.0, min(1.0, cov / math.sqrt(var_l * var_r)))
            matrix[left][right] = round(corr, 5) if corr is not None else None
            matrix[right][left] = round(corr, 5) if corr is not None else None
            pairs.append({
                "symbols": [left, right], "correlation": round(corr, 5) if corr is not None else None,
                "observations": len(returns_left),
                "risk": "high_positive" if corr is not None and corr >= 0.80 else "moderate_positive" if corr is not None and corr >= 0.50 else "negative" if corr is not None and corr <= -0.50 else "low_or_mixed" if corr is not None else "unknown",
            })
    return {
        "status": "ok" if pairs and any(p["correlation"] is not None for p in pairs) else "insufficient_data",
        "method": "Pearson correlation of synchronized completed M15 close-to-close returns",
        "minimum_observations": min_observations, "symbols": symbols,
        "correlation_matrix": matrix, "pairs": pairs,
        "note": "Correlation measures co-movement, not causation; it is not a substitute for position stop-risk aggregation.",
    }


def calculate_consecutive_loss_streak(closed_trades: list[dict[str, Any]]) -> dict[str, Any]:
    ordered = sorted(closed_trades, key=lambda item: str(item.get("closed_at") or ""))
    current = 0
    for trade in reversed(ordered):
        pnl = trade.get("net_pnl")
        if pnl is None:
            break
        if float(pnl) < 0:
            current += 1
        else:
            break
    return {
        "status": "ok" if ordered else "insufficient_history",
        "current_consecutive_losses": current if ordered else None,
        "closed_trades_analyzed": len(ordered),
        "latest_closed_at": ordered[-1].get("closed_at") if ordered else None,
        "basis": "Actual broker closed-position net P/L including profit, commission, swap and fee.",
    }
