from app.phase10_tracking import (
    calculate_portfolio_correlation,
    calculate_consecutive_loss_streak,
    record_equity_snapshot,
)


def _candles(values):
    return [
        {"time": f"2026-01-01T00:{i:02d}:00+00:00", "close": value, "is_closed": True}
        for i, value in enumerate(values)
    ]


def test_portfolio_correlation_uses_aligned_completed_returns():
    a = [100, 101, 102, 103, 104, 105, 106, 107]
    b = [200, 202, 204, 206, 208, 210, 212, 214]
    result = calculate_portfolio_correlation(
        {"XAUUSD": _candles(a), "XAGUSD": _candles(b)}, min_observations=5
    )
    assert result["status"] == "ok"
    assert result["pairs"][0]["correlation"] == 1.0
    assert result["pairs"][0]["observations"] == 7


def test_portfolio_correlation_excludes_forming_candles_and_insufficient_history():
    candles = _candles([100, 101, 102, 103])
    candles[-1]["is_closed"] = False
    result = calculate_portfolio_correlation(
        {"XAUUSD": candles, "XAGUSD": _candles([200, 202, 204, 206])},
        min_observations=3,
    )
    assert result["status"] == "insufficient_data"
    assert result["pairs"][0]["correlation"] is None


def test_equity_drawdown_persists_high_water_mark_and_scopes_history(tmp_path, monkeypatch):
    monkeypatch.setenv("GOLD_RISK_TRACKING_DB", str(tmp_path / "risk.sqlite3"))
    first = record_equity_snapshot({"status": "ok", "server": "demo", "balance": 1000, "equity": 1000})
    assert first["status"] == "ok"
    assert first["drawdown_percent"] == 0
    # Force the second snapshot to be inserted by aging the first row.
    import sqlite3
    with sqlite3.connect(tmp_path / "risk.sqlite3") as conn:
        conn.execute("UPDATE equity_snapshots SET captured_at='2020-01-01T00:00:00+00:00'")
        conn.commit()
    second = record_equity_snapshot({"status": "ok", "server": "demo", "balance": 950, "equity": 900})
    assert second["drawdown_percent"] == 10
    assert second["peak_equity"] == 1000
    assert second["snapshots_recorded"] == 2
    assert second["scope"] == "since_tracking_started"


def test_consecutive_loss_streak_counts_only_trailing_losses():
    result = calculate_consecutive_loss_streak([
        {"closed_at": "2026-01-01T00:00:00+00:00", "net_pnl": -5},
        {"closed_at": "2026-01-02T00:00:00+00:00", "net_pnl": 3},
        {"closed_at": "2026-01-03T00:00:00+00:00", "net_pnl": -1},
        {"closed_at": "2026-01-04T00:00:00+00:00", "net_pnl": -2},
    ])
    assert result["current_consecutive_losses"] == 2
    assert result["closed_trades_analyzed"] == 4
