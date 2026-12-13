import asyncio

import pytest

from app import paper_monitor_worker as worker


def test_worker_repeats_cycles_and_stops_cleanly(monkeypatch):
    calls = []
    monkeypatch.setattr(worker, "_interval_seconds", lambda: 0.001)
    monkeypatch.setattr(
        worker,
        "monitor_open_trades",
        lambda: calls.append("cycle") or {"closed_positions": 0, "skipped": []},
    )

    async def exercise():
        task = asyncio.create_task(worker.run_paper_monitor_worker())
        await asyncio.sleep(0.015)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(exercise())
    assert len(calls) >= 1


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("2", 2.0), ("0", 5.0), ("61", 5.0), ("invalid", 5.0)],
)
def test_monitor_interval_is_bounded(monkeypatch, raw, expected):
    monkeypatch.setenv("PAPER_MONITOR_INTERVAL_SECONDS", raw)
    assert worker._interval_seconds() == expected



def test_worker_publishes_last_cycle_health(monkeypatch):
    calls = []
    monkeypatch.setattr(worker, "_interval_seconds", lambda: 0.001)
    monkeypatch.setattr(
        worker,
        "monitor_open_trades",
        lambda: calls.append("cycle") or {
            "checked_positions": 2,
            "closed_positions": 1,
            "skipped": [{"symbol": "XAUUSD"}],
        },
    )

    async def exercise():
        task = asyncio.create_task(worker.run_paper_monitor_worker())
        # Let the worker coroutine run its startup reset before reading health state.
        await asyncio.sleep(0)
        for _ in range(100):
            status = worker.get_paper_monitor_status()
            if status["last_status"] == "success" and status["last_cycle_completed_at"]:
                break
            await asyncio.sleep(0.002)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(exercise())
    status = worker.get_paper_monitor_status()
    assert calls
    assert status["worker_state"] == "stopped"
    assert status["last_status"] == "success"
    assert status["last_checked_positions"] == 2
    assert status["last_closed_positions"] == 1
    assert status["last_skipped_positions"] == 1
    assert status["last_quote_status"] == "stale_or_unavailable"
    assert status["last_cycle_started_at"] is not None
    assert status["last_cycle_completed_at"] is not None
    assert status["broker_execution"] == {"enabled": False, "orders_enabled": False}


def test_monitor_status_reports_disabled_without_starting_worker(monkeypatch):
    monkeypatch.setenv("PAPER_MONITOR_ENABLED", "false")
    status = worker.get_paper_monitor_status()
    assert status["enabled"] is False
    assert status["worker_state"] == "disabled"
    assert status["mode"] == "paper_only"
    assert status["broker_execution"]["orders_enabled"] is False
