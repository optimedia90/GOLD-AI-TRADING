"""Strictly gated autonomous paper-entry worker for XAUUSD.

This module can only write to the isolated SQLite paper ledger. It never imports
or invokes broker order APIs. Every entry requires the master decision and the
independent SMC entry-confirmation gate to approve the same direction.
"""
from __future__ import annotations

import asyncio
import logging
import math
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.candle_utils import get_completed_candles
from app.entry_confirmation import analyze_entry_confirmation
from app.master_decision import apply_master_decision
from app.mt5_market_data import calculate_paper_xauusd_position_size, get_candles, get_tick
from app.paper_trading import (
    get_account as get_paper_account,
    open_trade as open_paper_trade,
)
from app.risk_guard import get_risk_guard_state
from app.signals import (
    analyze_multi_timeframe,
    build_confluence_analysis,
    generate_signal,
)
from app.strategy_context import analyze_strategy_context

logger = logging.getLogger(__name__)
_REQUIRED_TIMEFRAMES = ("M5", "M15", "H1", "H4")
_TIMEFRAME_MAX_AGE_SECONDS = {"M5": 600, "M15": 1800, "H1": 7200, "H4": 28800}
_state: dict[str, Any] = {
    "running": False,
    "started_at": None,
    "last_cycle_at": None,
    "last_status": "not_started",
    "last_reason": None,
    "last_trade_id": None,
    "last_error": None,
}


def paper_auto_trader_enabled() -> bool:
    """Autonomous entries are opt-in and remain paper-only."""
    return os.getenv("PAPER_AUTO_TRADING_ENABLED", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }

def paper_news_check_skipped() -> bool:
    """Allow the operator to skip calendar gating for paper trades only."""
    return os.getenv("PAPER_AUTO_TRADING_SKIP_NEWS_CHECK", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }


def _interval_seconds() -> float:
    try:
        value = float(os.getenv("PAPER_AUTO_TRADING_INTERVAL_SECONDS", "15"))
    except (TypeError, ValueError):
        value = 15.0
    return value if math.isfinite(value) and 5 <= value <= 120 else 15.0


def _state_db_path() -> Path:
    configured = os.getenv("PAPER_AUTO_TRADER_STATE_DB_PATH", "").strip()
    return Path(configured) if configured else (
        Path(__file__).resolve().parents[1] / "data" / "paper_auto_trader_state.sqlite3"
    )


def _latest_candle_freshness(rows: list[dict[str, Any]], timeframe: str) -> tuple[bool, str | None]:
    if not rows:
        return False, f"{timeframe} has no completed candle."
    raw_time = rows[-1].get("time")
    try:
        stamp = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("timezone missing")
        age = (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()
    except (TypeError, ValueError, OverflowError):
        return False, f"{timeframe} latest candle timestamp is invalid."
    maximum = _TIMEFRAME_MAX_AGE_SECONDS[timeframe]
    if age < 0 or age > maximum:
        return False, f"{timeframe} latest completed candle is future-dated or stale ({age:.0f}s; max {maximum}s)."
    return True, None


def _already_traded_this_candle(symbol: str, candle_time: str) -> bool:
    path = _state_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=10) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS auto_paper_entries (
            symbol TEXT PRIMARY KEY,
            h1_candle_time TEXT NOT NULL,
            trade_id INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )""")
        row = conn.execute(
            "SELECT h1_candle_time FROM auto_paper_entries WHERE symbol=?",
            (symbol,),
        ).fetchone()
    return bool(row and row[0] == candle_time)


def _record_opened_trade(symbol: str, candle_time: str, trade_id: int) -> None:
    path = _state_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=10) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS auto_paper_entries (
            symbol TEXT PRIMARY KEY,
            h1_candle_time TEXT NOT NULL,
            trade_id INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )""")
        conn.execute(
            """INSERT INTO auto_paper_entries(symbol,h1_candle_time,trade_id,created_at)
               VALUES(?,?,?,?)
               ON CONFLICT(symbol) DO UPDATE SET
               h1_candle_time=excluded.h1_candle_time,
               trade_id=excluded.trade_id,
               created_at=excluded.created_at""",
            (symbol, candle_time, int(trade_id), datetime.now(timezone.utc).isoformat()),
        )


def get_paper_auto_trader_status() -> dict[str, Any]:
    enabled = paper_auto_trader_enabled()
    return {
        "enabled": enabled,
        "worker_state": "running" if enabled and _state["running"] else (
            "stopped" if enabled else "disabled"
        ),
        **_state,
        "interval_seconds": _interval_seconds(),
        "mode": "paper_only",
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }


def run_auto_paper_trade_cycle(symbol: str = "XAUUSD") -> dict[str, Any]:
    """Evaluate one cycle and open at most one strictly approved virtual position."""
    broker = {"enabled": False, "orders_enabled": False, "mode": "paper_only"}
    if not paper_auto_trader_enabled():
        return {"status": "disabled", "reason": "PAPER_AUTO_TRADING_ENABLED is not true.",
                "trade_created": False, "broker_execution": broker}
    if symbol != "XAUUSD":
        return {"status": "blocked", "reason": "Autonomous paper entries are restricted to XAUUSD.",
                "trade_created": False, "broker_execution": broker}

    account = get_paper_account()
    if account.get("status") != "ok":
        return {"status": "blocked", "reason": "Virtual paper account is not initialized.",
                "trade_created": False, "broker_execution": broker}
    if str(account.get("currency", "")).upper() != "AUD":
        return {"status": "blocked", "reason": "Paper account must be AUD-denominated.",
                "trade_created": False, "broker_execution": broker}
    try:
        paper_risk = float(account.get("risk_percent"))
        paper_daily_limit = float(account.get("daily_loss_limit_percent"))
        paper_daily_loss = float(account.get("daily_loss_percent"))
        paper_balance = float(account.get("balance"))
    except (TypeError, ValueError):
        return {"status": "blocked", "reason": "Paper account risk or balance fields are invalid.",
                "trade_created": False, "broker_execution": broker}
    if not all(math.isfinite(v) for v in (paper_risk, paper_daily_limit, paper_daily_loss, paper_balance)):
        return {"status": "blocked", "reason": "Paper account contains non-finite risk values.",
                "trade_created": False, "broker_execution": broker}
    if not 0 < paper_risk <= 0.5 or not 0 < paper_daily_limit <= 2.0 or paper_balance <= 0:
        return {"status": "blocked", "reason": "Paper account configuration exceeds locked risk limits.",
                "trade_created": False, "broker_execution": broker}
    if paper_daily_loss < 0 or paper_daily_loss >= paper_daily_limit:
        return {"status": "blocked", "reason": "Paper daily loss limit reached or invalid; new entries blocked.",
                "trade_created": False, "broker_execution": broker}
    if int(account.get("open_positions", 0)) != 0:
        return {"status": "blocked", "reason": "A paper position is already open.",
                "trade_created": False, "broker_execution": broker}

    risk_guard = get_risk_guard_state()
    if risk_guard.get("status") != "ok" or risk_guard.get("kill_switch_enabled") is not False:
        return {"status": "blocked", "reason": "Risk guard unavailable or kill switch enabled.",
                "trade_created": False, "broker_execution": broker}

    raw_by_tf: dict[str, list[dict[str, Any]]] = {}
    for timeframe in _REQUIRED_TIMEFRAMES:
        response = get_candles(symbol, timeframe, 200)
        if response.get("status") != "ok":
            return {"status": "blocked", "reason": f"{timeframe} market data unavailable.",
                    "timeframe": timeframe, "trade_created": False, "broker_execution": broker}
        rows = response.get("candles")
        if not isinstance(rows, list) or not rows:
            return {"status": "blocked", "reason": f"{timeframe} candles are empty.",
                    "timeframe": timeframe, "trade_created": False, "broker_execution": broker}
        raw_by_tf[timeframe] = rows

    completed_by_tf = {
        timeframe: get_completed_candles(rows, timeframe)
        for timeframe, rows in raw_by_tf.items()
    }
    for timeframe in _REQUIRED_TIMEFRAMES:
        fresh, reason = _latest_candle_freshness(completed_by_tf[timeframe], timeframe)
        if not fresh:
            return {"status": "blocked", "reason": reason, "timeframe": timeframe,
                    "trade_created": False, "broker_execution": broker}
    h1 = completed_by_tf["H1"]
    if len(h1) < 40:
        return {"status": "blocked", "reason": "At least 40 completed H1 candles are required.",
                "trade_created": False, "broker_execution": broker}
    candle_time = h1[-1].get("time")
    if not isinstance(candle_time, str) or not candle_time:
        return {"status": "blocked", "reason": "Latest H1 candle timestamp is missing.",
                "trade_created": False, "broker_execution": broker}
    if _already_traded_this_candle(symbol, candle_time):
        return {"status": "blocked", "reason": "A paper entry was already opened for this H1 candle.",
                "h1_candle_time": candle_time, "trade_created": False, "broker_execution": broker}

    baseline = generate_signal(h1, forming_candle_present=False)
    context = analyze_strategy_context(h1, baseline.get("candle_time"))
    mtf = analyze_multi_timeframe(raw_by_tf, _REQUIRED_TIMEFRAMES)
    confluence = build_confluence_analysis(
        mtf,
        baseline.get("market_structure", {}),
        baseline.get("support_resistance_liquidity", {}),
        baseline.get("order_blocks_fvg", {}),
        baseline.get("premium_discount", {}),
    )
    baseline["strategy_context"] = context
    skip_news_check = paper_news_check_skipped()
    approved_signal = apply_master_decision(
        baseline, mtf, confluence, skip_news_check=skip_news_check,
    )
    master = approved_signal.get("master_decision") or {}
    if master.get("status") != "approved":
        return {"status": "blocked", "reason": approved_signal.get("reason", "Master decision did not approve the setup."),
                "master_decision": master, "trade_created": False, "broker_execution": broker}

    confirmation = analyze_entry_confirmation(raw_by_tf, risk_guard, account)
    if not confirmation.get("paper_setup_eligible") or confirmation.get("direction") not in {"BUY", "SELL"}:
        return {"status": "blocked", "reason": confirmation.get("reason", "SMC entry confirmation failed."),
                "entry_confirmation": confirmation, "trade_created": False, "broker_execution": broker}
    direction = confirmation["direction"]
    if direction != approved_signal.get("direction"):
        return {"status": "blocked", "reason": "Master decision and SMC entry confirmation directions disagree.",
                "trade_created": False, "broker_execution": broker}

    news = context.get("news_risk") or {}
    if not skip_news_check and (
        news.get("status") != "ok" or str(news.get("risk", "unknown")).lower() in {
            "unknown", "high", "critical",
        }
    ):
        return {"status": "blocked", "reason": "News risk is not verified and clear.",
                "news_risk": news, "trade_created": False, "broker_execution": broker}

    quote = get_tick(symbol)
    if quote.get("status") != "ok":
        return {"status": "blocked", "reason": "Fresh executable-side quote is unavailable.",
                "quote_status": quote.get("status"), "trade_created": False, "broker_execution": broker}
    try:
        bid, ask = float(quote["bid"]), float(quote["ask"])
        age = float(quote["age_seconds"])
    except (KeyError, TypeError, ValueError):
        return {"status": "blocked", "reason": "Quote fields are invalid.",
                "trade_created": False, "broker_execution": broker}
    spread = ask - bid
    if not all(math.isfinite(value) for value in (bid, ask, age, spread)) or bid <= 0 or ask < bid or age < 0 or age > 120:
        return {"status": "blocked", "reason": "Quote is invalid or older than 120 seconds.",
                "trade_created": False, "broker_execution": broker}

    plan = confirmation.get("plan") or {}
    stop = plan.get("stop_loss")
    targets = plan.get("take_profits") or []
    if stop is None or len(targets) < 2:
        return {"status": "blocked", "reason": "A validated stop and 2R target are required.",
                "trade_created": False, "broker_execution": broker}
    # Size from the AUD paper balance using broker-native XAUUSD stop P/L and
    # a fresh AUDUSD conversion. MT5 demo equity is never used as the risk budget.
    mid = (bid + ask) / 2.0
    simulated_entry = mid + spread / 2.0 if direction == "BUY" else mid - spread / 2.0
    sizing = calculate_paper_xauusd_position_size(
        direction, simulated_entry, float(stop), paper_balance,
        account["currency"], paper_risk,
    )
    if sizing.get("status") != "ok":
        return {"status": "blocked", "reason": sizing.get("reason", "AUD paper position sizing failed."),
                "position_sizing": sizing, "trade_created": False, "broker_execution": broker}
    # Ledger stores AUD risk and virtual lot size; P/L is modeled in AUD using
    # the entry-time AUD risk-per-price-unit, without any broker order execution.
    result = open_paper_trade(
        symbol, direction, mid, stop, targets[1],
        spread_price=spread,
        volume_lots=sizing["volume_lots"],
        estimated_risk_aud=sizing["estimated_risk_aud"],
        signal_candle_time=candle_time,
        notes=f"Autonomous paper entry; {sizing['volume_lots']} lots; estimated risk {sizing['estimated_risk_aud']} AUD; H1 candle {candle_time}; master decision and SMC confirmation approved; news_check_skipped={skip_news_check}.",
    )
    trade = result.get("trade") or {}
    _record_opened_trade(symbol, candle_time, int(trade["id"]))
    return {
        "status": "ok", "trade_created": True, "trade": trade,
        "risk_reward": result.get("risk_reward"),
        "h1_candle_time": candle_time,
        "master_decision": master,
        "entry_confirmation_checks": confirmation.get("checks"),
        "news_risk": news,
        "news_check_skipped": skip_news_check,
        "mode": "paper_only", "broker_execution": broker,
    }


async def run_paper_auto_trader_worker() -> None:
    """Periodically evaluate XAUUSD; every failed check leaves the ledger untouched."""
    _state.update({
        "running": True, "started_at": datetime.now(timezone.utc).isoformat(),
        "last_cycle_at": None, "last_status": "waiting_for_first_cycle",
        "last_reason": None, "last_trade_id": None, "last_error": None,
    })
    interval = _interval_seconds()
    logger.info("Autonomous XAUUSD paper-entry worker started (interval=%ss)", interval)
    try:
        while True:
            await asyncio.sleep(interval)
            _state["last_cycle_at"] = datetime.now(timezone.utc).isoformat()
            try:
                result = await asyncio.to_thread(run_auto_paper_trade_cycle)
                trade = result.get("trade") or {}
                _state.update({
                    "last_status": result.get("status"),
                    "last_reason": result.get("reason"),
                    "last_trade_id": trade.get("id"),
                    "last_error": None,
                })
                if result.get("trade_created"):
                    logger.warning("Autonomous PAPER trade opened: %s", trade.get("id"))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _state.update({"last_status": "error", "last_reason": None,
                               "last_error": str(exc)[:500]})
                logger.exception("Autonomous paper-entry cycle failed closed")
    finally:
        _state["running"] = False
        logger.info("Autonomous XAUUSD paper-entry worker stopped")
