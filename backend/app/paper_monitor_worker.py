"""Background scheduler and health state for isolated paper-trade SL/TP monitoring."""

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any

from app.paper_monitor import monitor_open_trades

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
        _monitor_state["running"] = False
        if _monitor_state["last_status"] == "waiting_for_first_cycle":
            _monitor_state["last_status"] = "stopped_before_first_cycle"
        logger.info("Paper SL/TP monitor worker stopped")
