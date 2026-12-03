from datetime import datetime, timezone

import pytest

from app.phase7_signal_lifecycle import build_signal_lifecycle


def _signal(direction="BUY"):
    return {
        "direction": direction,
        "candle_time": "2026-12-03T10:00:00+00:00",
        "reason": "Completed candle confirms technical setup.",
        "entry": 100.0 if direction == "BUY" else 100.0,
        "stop_loss": 98.0 if direction == "BUY" else 102.0,
        "take_profits": [
            {"level": "TP1", "price": 102.0 if direction == "BUY" else 98.0},
            {"level": "TP2", "price": 104.0 if direction == "BUY" else 96.0},
            {"level": "TP3", "price": 106.0 if direction == "BUY" else 94.0},
        ],
        "indicators": {"ema_9": 101, "ema_21": 100, "rsi_14": 58, "atr_14": 1.2},
        "market_structure": {"trend": "bullish" if direction == "BUY" else "bearish"},
        "multi_timeframe": {"higher_timeframe_bias": "bullish" if direction == "BUY" else "bearish"},
        "support_resistance_liquidity": {},
        "strategy_context": {"session": {"session": "New York"}},
        "confluence": {"conflict": False},
    }


def test_buy_explanation_contains_agreeing_factors_and_actual_rr():
    result = build_signal_lifecycle(
        _signal(), "M15", now=datetime(2026, 12, 3, 10, 5, tzinfo=timezone.utc)
    )
    assert result["quality"]["quality_status"] == "supported"
    assert result["explanation"]["risk_to_reward"] == [
        {"target": "TP1", "ratio": 1.0},
        {"target": "TP2", "ratio": 2.0},
        {"target": "TP3", "ratio": 3.0},
    ]
    assert result["lifecycle"]["status"] == "active"


def test_sell_explanation_calculates_directional_rr():
    result = build_signal_lifecycle(
        _signal("SELL"), "M15", now=datetime(2026, 12, 3, 10, 5, tzinfo=timezone.utc)
    )
    assert [item["ratio"] for item in result["explanation"]["risk_to_reward"]] == [1.0, 2.0, 3.0]


def test_wait_is_no_trade_and_has_no_expiry():
    result = build_signal_lifecycle(
        _signal("WAIT"), "M15", now=datetime(2026, 12, 3, 10, 5, tzinfo=timezone.utc)
    )
    assert result["lifecycle"]["status"] == "no_trade"
    assert result["protection"]["no_trade"] is True
    assert result["lifecycle"]["expires_at"] is None


def test_signal_expires_after_configured_completed_bar_window():
    result = build_signal_lifecycle(
        _signal(), "M15", now=datetime(2026, 12, 3, 10, 46, tzinfo=timezone.utc)
    )
    assert result["lifecycle"]["status"] == "expired"
    assert result["lifecycle"]["expiry_bars"] == 3
    assert result["protection"]["no_trade"] is True


def test_conflicting_evidence_is_exposed_not_hidden():
    signal = _signal()
    signal["multi_timeframe"]["higher_timeframe_bias"] = "bearish"
    result = build_signal_lifecycle(
        signal, "M15", now=datetime(2026, 12, 3, 10, 5, tzinfo=timezone.utc)
    )
    assert result["quality"]["quality_status"] == "conflicted"
    assert result["protection"]["conflict_detected"] is True


def test_invalid_timeframe_and_expiry_configuration_are_rejected():
    with pytest.raises(ValueError):
        build_signal_lifecycle(_signal(), "M30")
    with pytest.raises(ValueError):
        build_signal_lifecycle(_signal(), "M15", expiry_bars=0)
