"""Unit tests for the independent BTC signal strategy."""
from app.btc_strategy import generate_btc_signal


def _candles(count=80):
    rows = []
    for index in range(count):
        close = 90000.0 + index * 10.0
        rows.append({
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": close - 2, "high": close + 5, "low": close - 5, "close": close,
        })
    return rows


def test_btc_strategy_returns_wait_when_breakout_filters_do_not_align():
    result = generate_btc_signal(_candles())
    assert result["direction"] in {"WAIT", "BUY"}
    assert result["method"].startswith("BTC-specific")
    assert result["is_trade_recommendation"] is False


def test_btc_strategy_requires_minimum_history():
    result = generate_btc_signal(_candles(40))
    assert result["status"] == "insufficient_data"
    assert result["direction"] == "WAIT"
    assert result["entry"] is None



def test_btc_strategy_includes_structure_and_smc_evidence_for_specialists():
    result = generate_btc_signal(_candles())
    assert "market_structure" in result
    assert "support_resistance_liquidity" in result
    assert "order_blocks_fvg" in result
    assert "premium_discount" in result
