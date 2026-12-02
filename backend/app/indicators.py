"""Deterministic technical indicators calculated from real OHLC candles.

No forecasting, AI inference, or order execution is performed here.
"""
from __future__ import annotations

from math import sqrt
from typing import Any


def _ema(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) < period:
        return result
    current = sum(values[:period]) / period
    result[period - 1] = current
    alpha = 2.0 / (period + 1)
    for index in range(period, len(values)):
        current = values[index] * alpha + current * (1.0 - alpha)
        result[index] = current
    return result


def _rsi(values: list[float], period: int = 14) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return result
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    avg_gain = sum(max(change, 0.0) for change in changes[:period]) / period
    avg_loss = sum(max(-change, 0.0) for change in changes[:period]) / period

    def value(gain: float, loss: float) -> float:
        if loss == 0:
            return 100.0 if gain > 0 else 50.0
        relative_strength = gain / loss
        return 100.0 - (100.0 / (1.0 + relative_strength))

    result[period] = value(avg_gain, avg_loss)
    for index in range(period + 1, len(values)):
        change = changes[index - 1]
        avg_gain = (avg_gain * (period - 1) + max(change, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0.0)) / period
        result[index] = value(avg_gain, avg_loss)
    return result


def _atr(candles: list[dict[str, Any]], period: int = 14) -> list[float | None]:
    result: list[float | None] = [None] * len(candles)
    if len(candles) <= period:
        return result
    true_ranges: list[float] = []
    for index, candle in enumerate(candles):
        high = float(candle["high"])
        low = float(candle["low"])
        previous_close = float(candles[index - 1]["close"]) if index else float(candle["close"])
        true_ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    current = sum(true_ranges[1:period + 1]) / period
    result[period] = current
    for index in range(period + 1, len(candles)):
        current = (current * (period - 1) + true_ranges[index]) / period
        result[index] = current
    return result


def _bollinger(values: list[float], period: int = 20, deviations: float = 2.0):
    middle: list[float | None] = [None] * len(values)
    upper: list[float | None] = [None] * len(values)
    lower: list[float | None] = [None] * len(values)
    for index in range(period - 1, len(values)):
        window = values[index - period + 1:index + 1]
        average = sum(window) / period
        variance = sum((item - average) ** 2 for item in window) / period
        width = deviations * sqrt(variance)
        middle[index] = average
        upper[index] = average + width
        lower[index] = average - width
    return middle, upper, lower


def calculate_indicators(candles: list[dict[str, Any]]) -> dict[str, Any]:
    """Return aligned EMA(9/21), RSI(14), ATR(14), and Bollinger(20,2) series."""
    if not candles:
        return {"status": "insufficient_data", "count": 0, "indicators": []}

    closes = [float(candle["close"]) for candle in candles]
    ema9 = _ema(closes, 9)
    ema21 = _ema(closes, 21)
    rsi14 = _rsi(closes, 14)
    atr14 = _atr(candles, 14)
    bb_mid, bb_upper, bb_lower = _bollinger(closes, 20, 2.0)

    rows = []
    for index, candle in enumerate(candles):
        rows.append({
            "time": candle["time"],
            "ema_9": ema9[index],
            "ema_21": ema21[index],
            "rsi_14": rsi14[index],
            "atr_14": atr14[index],
            "bb_middle": bb_mid[index],
            "bb_upper": bb_upper[index],
            "bb_lower": bb_lower[index],
        })

    latest = rows[-1]
    ready = all(latest[key] is not None for key in (
        "ema_9", "ema_21", "rsi_14", "atr_14", "bb_middle", "bb_upper", "bb_lower"
    ))
    return {
        "status": "ok" if ready else "insufficient_data",
        "count": len(rows),
        "method": "EMA standard; RSI Wilder; ATR Wilder; Bollinger 20-period population standard deviation, 2 deviations",
        "indicators": rows,
    }
