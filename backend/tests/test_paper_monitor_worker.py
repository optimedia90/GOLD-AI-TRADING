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
