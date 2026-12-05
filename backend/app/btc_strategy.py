"""Independent BTCUSD. breakout signal strategy (read-only, signal-only)."""
from __future__ import annotations

from typing import Any
from math import isfinite
from app.signals import (
    detect_market_structure,
    detect_support_resistance_and_liquidity,
    detect_order_blocks_and_fvg,
    detect_premium_discount,
)


def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def _atr(candles: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(candles) < period + 1:
        return None
    ranges = []
    for index in range(1, len(candles)):
        high = float(candles[index]["high"])
        low = float(candles[index]["low"])
        previous_close = float(candles[index - 1]["close"])
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    return sum(ranges[-period:]) / period


def _rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) <= period:
        return None
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(change, 0.0) for change in changes[-period:]]
    losses = [max(-change, 0.0) for change in changes[-period:]]
    average_gain = sum(gains) / period
    average_loss = sum(losses) / period
    if average_loss == 0:
        return 100.0 if average_gain > 0 else 50.0
    return 100.0 - (100.0 / (1.0 + average_gain / average_loss))


def generate_btc_signal(candles: list[dict[str, Any]]) -> dict[str, Any]:
    """Assess BTC using EMA20/50 trend + 20-bar breakout + RSI and ATR filters."""
    if len(candles) < 70:
        return {
            "status": "insufficient_data", "direction": "WAIT",
            "reason": "BTC strategy needs at least 70 Binance Spot candles.",
            "entry": None, "stop_loss": None, "take_profits": [],
            "confidence": 0, "risk_reward": None,
            "method": "BTC EMA20/50 + 20-bar breakout + RSI14 + ATR14",
            "indicators": {},
        }

    completed = candles[:-1]
    closes = [float(row["close"]) for row in completed]
    if not all(isfinite(value) for value in closes):
        return {
            "status": "invalid_data", "direction": "WAIT",
            "reason": "BTC candle data contains invalid prices.",
            "entry": None, "stop_loss": None, "take_profits": [],
            "confidence": 0, "risk_reward": None,
            "method": "BTC EMA20/50 + 20-bar breakout + RSI14 + ATR14",
            "indicators": {},
        }

    ema20, ema50 = _ema(closes, 20), _ema(closes, 50)
    atr, rsi = _atr(completed), _rsi(closes)
    candle = completed[-1]
    close = closes[-1]
    previous_window = completed[-21:-1]
    range_high = max(float(row["high"]) for row in previous_window)
    range_low = min(float(row["low"]) for row in previous_window)

    direction, reason = "WAIT", "BTC breakout, trend and momentum conditions are not aligned."
    if ema20 is not None and ema50 is not None and atr is not None and atr > 0 and rsi is not None:
        if close > range_high and ema20 > ema50 and 55 <= rsi <= 75:
            direction, reason = "BUY", "Completed BTC candle closed above the prior 20-candle high, EMA20 is above EMA50, and RSI confirms bullish momentum."
        elif close < range_low and ema20 < ema50 and 25 <= rsi <= 45:
            direction, reason = "SELL", "Completed BTC candle closed below the prior 20-candle low, EMA20 is below EMA50, and RSI confirms bearish momentum."

    structure = detect_market_structure(completed)
    liquidity = detect_support_resistance_and_liquidity(
        completed, tolerance=max(atr or 0.0, 1e-9) * 0.15
    )
    zones = detect_order_blocks_and_fvg(completed)
    premium_discount = detect_premium_discount(completed)

    result: dict[str, Any] = {
        "status": "setup" if direction in {"BUY", "SELL"} else "no_trade",
        "direction": direction, "reason": reason, "candle_time": candle.get("time"),
        "entry": close if direction in {"BUY", "SELL"} else None,
        "stop_loss": None, "take_profits": [], "confidence": 0,
        "risk_reward": "1:1 / 1:2 / 1:3" if direction in {"BUY", "SELL"} else None,
        "indicators": {
            "ema_20": round(float(ema20), 5) if ema20 is not None else None,
            "ema_50": round(float(ema50), 5) if ema50 is not None else None,
            "rsi_14": round(float(rsi), 2) if rsi is not None else None,
            "atr_14": round(float(atr), 5) if atr is not None else None,
            "breakout_high_20": round(range_high, 5),
            "breakout_low_20": round(range_low, 5),
        },
        "method": "BTC-specific EMA(20/50) trend + 20-completed-candle breakout + RSI(14) momentum + ATR(14) volatility",
        "market_structure": structure,
        "support_resistance_liquidity": liquidity,
        "order_blocks_fvg": zones,
        "premium_discount": premium_discount,
        "is_ai_prediction": False, "is_trade_recommendation": False,
    }
    if direction in {"BUY", "SELL"}:
        risk = float(atr) * 2.0
        sign = 1 if direction == "BUY" else -1
        result["stop_loss"] = round(close - sign * risk, 5)
        result["take_profits"] = [
            {"level": f"TP{multiple}", "price": round(close + sign * risk * multiple, 5)}
            for multiple in (1, 2, 3)
        ]
        result["confidence"] = 75
    return result
