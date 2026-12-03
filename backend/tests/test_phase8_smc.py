from datetime import datetime, timedelta, timezone

from app.phase8_smc import build_smc_analysis


def _candles(count=80):
    rows = []
    price = 2300.0
    start = datetime(2026, 12, 3, tzinfo=timezone.utc)
    for i in range(count):
        # Deterministic alternating swings with a mild upward drift.
        base = price + (0.35 if i % 2 == 0 else -0.18)
        high = base + (1.2 if i % 6 == 0 else 0.55)
        low = base - (1.1 if i % 5 == 0 else 0.45)
        close = base + (0.35 if i % 3 else -0.25)
        rows.append({
            "time": (start + timedelta(hours=i)).isoformat(),
            "open": round(price, 5), "high": round(max(high, close), 5),
            "low": round(min(low, close), 5), "close": round(close, 5),
        })
        price = close
    return rows


def test_phase8_returns_all_smc_domains_and_execution_stays_disabled():
    candles = _candles()
    mtf = {
        "status": "ok", "higher_timeframe_bias": "bullish",
        "lower_timeframe_bias": "bullish", "alignment": "aligned",
        "timeframes": {"H1": {"trend": "bullish"}, "H4": {"trend": "bullish"}},
    }
    session = {"status": "ok", "session": "London", "active_sessions": ["London"], "utc_hour": 8, "new_york_local_time": "03:00"}
    result = build_smc_analysis(candles, multi_timeframe=mtf, session_context=session)

    assert result["status"] == "ok"
    assert result["market_structure"]["external"]["status"] == "ok"
    assert result["market_structure"]["internal"]["status"] == "ok"
    assert "buy_side_liquidity" in result["liquidity"]
    assert "sell_side_liquidity" in result["liquidity"]
    assert "inducement_candidate" in result["liquidity"]
    assert "liquidity_targets" in result["liquidity"]
    assert "bullish" in result["order_blocks"]
    assert "bearish" in result["order_blocks"]
    assert "bullish" in result["fair_value_gaps"]
    assert "bearish" in result["fair_value_gaps"]
    assert result["premium_discount"]["dealing_range"]["equilibrium"] is not None
    assert result["session_liquidity"]["primary_session"] == "London"
    assert result["session_liquidity"]["kill_zone_candidates"] == ["London"]
    assert "latest_session_ranges" in result["session_liquidity"]["recent_ranges"]
    assert result["session_liquidity"]["recent_ranges"]["latest_session_ranges"]
    assert result["multi_timeframe_alignment"]["aligned"] is True
    assert result["broker_execution"] == {
        "enabled": False, "orders_enabled": False, "mode": "signal_only"
    }


def test_phase8_short_history_is_explicitly_unavailable_not_fabricated():
    result = build_smc_analysis(_candles(8))
    assert result["status"] == "insufficient_data"
    assert result["market_structure"]["status"] == "insufficient_data"
    assert result["liquidity"]["status"] == "insufficient_data"


def test_phase8_rejects_unreasonable_lookback():
    import pytest
    with pytest.raises(ValueError):
        build_smc_analysis(_candles(), lookback=9)
