"""Background scheduler and health state for isolated paper-trade SL/TP monitoring."""

import asyncio
import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Any

from app.paper_monitor import monitor_open_trades
from app.paper_trading import list_trades, capture_midnight_equity, _connect
from app.mt5_market_data import get_tick
from app.risk_guard import serialize_paper_safety

logger = logging.getLogger(__name__)

_monitor_state: dict[str, Any] = {
    "running": False,
    "started_at": None,
    "last_cycle_started_at": None,
    "last_cycle_completed_at": None,
    "last_status": "not_started",
    "last_error": None,
    "last_checked_positions": 0,
    "last_closed_positions": 0,
    "last_skipped_positions": 0,
    "last_quote_status": "unknown",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def paper_monitor_enabled() -> bool:
    return os.getenv("PAPER_MONITOR_ENABLED", "true").strip().lower() not in {
        "0", "false", "no", "off",
    }


def get_paper_monitor_status() -> dict[str, Any]:
    """Return in-process worker health; this endpoint never triggers a monitor cycle."""
    enabled = paper_monitor_enabled()
    return {
        "enabled": enabled,
        "worker_state": "running" if enabled and _monitor_state["running"] else (
            "stopped" if enabled else "disabled"
        ),
        **_monitor_state,
        "interval_seconds": _interval_seconds(),
        "mode": "paper_only",
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }


def _interval_seconds() -> float:
    raw = os.getenv("PAPER_MONITOR_INTERVAL_SECONDS", "5")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = 5.0
    if not 1.0 <= value <= 60.0:
        value = 5.0
    return value


@serialize_paper_safety
def midnight_snapshot_cycle():
    """Read-only quote capture; report missing marks without inventing prices."""
    now = datetime.now(timezone.utc)
    day = now.date().isoformat()
    with _connect() as conn:
        if conn.execute("SELECT 1 FROM paper_daily_equity WHERE day=?", (day,)).fetchone():
            return "persisted"
        carried = conn.execute("""SELECT 1 FROM paper_trades WHERE substr(entry_time,1,10) < ?
            AND (exit_time IS NULL OR substr(exit_time,1,10) >= ?) LIMIT 1""", (day, day)).fetchone()
    if not carried:
        return "flat_start"
    if now.hour == 0 and now.minute == 0 and now.second < 5:
        trades = list_trades(status="open", limit=2)
        if len(trades) == 1 and capture_midnight_equity(trades[0]["id"], get_tick("XAUUSD"), get_tick("AUDUSD")):
            return "captured"
        return "waiting_for_valid_boundary_quotes"
    return "missing_boundary_reference"


async def _midnight_worker():
    while True:
        try:
            _monitor_state["midnight_status"] = await asyncio.to_thread(midnight_snapshot_cycle)
        except Exception:
            _monitor_state["midnight_status"] = "unavailable"
            logger.exception("Midnight equity snapshot unavailable")
        now = datetime.now(timezone.utc)
        boundary = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elapsed = (now - boundary).total_seconds()
        delay = 0.5 if elapsed < 5 else min(30.0, max(0.1, (boundary + timedelta(days=1) - now).total_seconds()))
        await asyncio.sleep(delay)


async def run_paper_monitor_worker() -> None:
    """Monitor virtual positions periodically; stale quotes never trigger a virtual close."""
    interval = _interval_seconds()
    _monitor_state.update({
        "running": True,
        "started_at": _utc_now(),
        "last_cycle_started_at": None,
        "last_cycle_completed_at": None,
        "last_status": "waiting_for_first_cycle",
        "last_error": None,
        "last_checked_positions": 0,
        "last_closed_positions": 0,
        "last_skipped_positions": 0,
        "last_quote_status": "unknown",
    })
    logger.info("Paper SL/TP monitor worker enabled (interval=%ss)", interval)
    midnight_task = asyncio.create_task(_midnight_worker())
    try:
        while True:
            await asyncio.sleep(interval)
            _monitor_state["last_cycle_started_at"] = _utc_now()
            try:
                result = await asyncio.to_thread(monitor_open_trades)
                skipped = result.get("skipped") or []
                closed = int(result.get("closed_positions", 0))
                _monitor_state.update({
                    "last_cycle_completed_at": _utc_now(),
                    "last_status": "success",
                    "last_error": None,
                    "last_checked_positions": int(result.get("checked_positions", 0)),
                    "last_closed_positions": closed,
                    "last_skipped_positions": len(skipped),
                    "last_quote_status": "stale_or_unavailable" if skipped else "accepted_or_no_positions",
                })
                if closed:
                    logger.info("Paper monitor closed %s virtual position(s)", closed)
                elif skipped:
                    logger.warning(
                        "Paper monitor skipped %s position(s): quote unavailable or invalid",
                        len(skipped),
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _monitor_state.update({
                    "last_cycle_completed_at": _utc_now(),
                    "last_status": "error",
                    "last_error": str(exc)[:500],
                    "last_quote_status": "unknown",
                })
                logger.exception("Paper SL/TP monitor cycle failed; worker will retry")
    finally:
        midnight_task.cancel()
        await asyncio.gather(midnight_task, return_exceptions=True)
        _monitor_state["running"] = False
        if _monitor_state["last_status"] == "waiting_for_first_cycle":
            _monitor_state["last_status"] = "stopped_before_first_cycle"
        logger.info("Paper SL/TP monitor worker stopped")
