"""Background scheduler for isolated paper-trade SL/TP monitoring."""

import asyncio
import logging
import os

from app.paper_monitor import monitor_open_trades

logger = logging.getLogger(__name__)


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
    """Monitor virtual positions periodically until the application shuts down.

    The first cycle runs after one interval, allowing the API to finish startup.
    Quotes are still validated by monitor_open_trades; stale or unavailable
    prices never trigger a virtual close.
    """
    interval = _interval_seconds()
    logger.info("Paper SL/TP monitor worker enabled (interval=%ss)", interval)
    while True:
        await asyncio.sleep(interval)
        try:
            result = await asyncio.to_thread(monitor_open_trades)
            if result.get("closed_positions", 0):
                logger.info(
                    "Paper monitor closed %s virtual position(s)",
                    result["closed_positions"],
                )
            elif result.get("skipped"):
                logger.warning(
                    "Paper monitor skipped %s position(s): quote unavailable or invalid",
                    len(result["skipped"]),
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Paper SL/TP monitor cycle failed; worker will retry")
