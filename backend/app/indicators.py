"""Deterministic technical indicators calculated from real OHLC candles.

No forecasting, AI inference, or order execution is performed here. VWAP is
only emitted when broker real-volume values are present and positive.
"""
from __future__ import annotations

from math import sqrt
from datetime import datetime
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
        return 100.0 - (100.0 / (1.0 + gain / loss))

    result[period] = value(avg_gain, avg_loss)
    for index in range(period + 1, len(values)):
        change = changes[index - 1]
        avg_gain = (avg_gain * (period - 1) + max(change, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0.0)) / period
        result[index] = value(avg_gain, avg_loss)
    return result


def _true_ranges(candles: list[dict[str, Any]]) -> list[float]:
    ranges = []
    for index, candle in enumerate(candles):
        high, low = float(candle["high"]), float(candle["low"])
        previous_close = float(candles[index - 1]["close"]) if index else float(candle["close"])
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    return ranges


def _wilder(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return result
    current = sum(values[1:period + 1]) / period
    result[period] = current
    for index in range(period + 1, len(values)):
        current = (current * (period - 1) + values[index]) / period
        result[index] = current
    return result


def _atr(candles: list[dict[str, Any]], period: int = 14) -> list[float | None]:
    return _wilder(_true_ranges(candles), period)


def _adx(candles: list[dict[str, Any]], period: int = 14) -> tuple[list[float | None], list[float | None], list[float | None]]:
    size = len(candles)
    plus_dm = [0.0] * size
    minus_dm = [0.0] * size
    for index in range(1, size):
        up = float(candles[index]["high"]) - float(candles[index - 1]["high"])
        down = float(candles[index - 1]["low"]) - float(candles[index]["low"])
        plus_dm[index] = up if up > down and up > 0 else 0.0
        minus_dm[index] = down if down > up and down > 0 else 0.0
    smooth_tr = _wilder(_true_ranges(candles), period)
    smooth_plus = _wilder(plus_dm, period)
    smooth_minus = _wilder(minus_dm, period)
    plus_di: list[float | None] = [None] * size
    minus_di: list[float | None] = [None] * size
    dx = [0.0] * size
    for index in range(size):
        tr = smooth_tr[index]
        if tr is None or tr <= 0 or smooth_plus[index] is None or smooth_minus[index] is None:
            continue
        plus_di[index] = 100.0 * smooth_plus[index] / tr
        minus_di[index] = 100.0 * smooth_minus[index] / tr
        denominator = (plus_di[index] or 0.0) + (minus_di[index] or 0.0)
        dx[index] = 100.0 * abs((plus_di[index] or 0.0) - (minus_di[index] or 0.0)) / denominator if denominator else 0.0
    adx: list[float | None] = [None] * size
    first = period * 2 - 1
    if size <= first:
        return adx, plus_di, minus_di
    current = sum(dx[period:first + 1]) / period
    adx[first] = current
    for index in range(first + 1, size):
        current = ((current * (period - 1)) + dx[index]) / period
        adx[index] = current
    return adx, plus_di, minus_di


def _bollinger(values: list[float], period: int = 20, deviations: float = 2.0):
    middle: list[float | None] = [None] * len(values)
    upper: list[float | None] = [None] * len(values)
    lower: list[float | None] = [None] * len(values)
    for index in range(period - 1, len(values)):
        window = values[index - period + 1:index + 1]
        average = sum(window) / period
        variance = sum((item - average) ** 2 for item in window) / period
        width = deviations * sqrt(variance)
        middle[index], upper[index], lower[index] = average, average + width, average - width
    return middle, upper, lower


def _macd(values: list[float], fast: int = 12, slow: int = 26, signal_period: int = 9):
    fast_line, slow_line = _ema(values, fast), _ema(values, slow)
    macd_line: list[float | None] = [
        (fast_line[i] - slow_line[i]) if fast_line[i] is not None and slow_line[i] is not None else None
        for i in range(len(values))
    ]
    valid = [value for value in macd_line if value is not None]
    signal_valid = _ema(valid, signal_period)
    signal_line: list[float | None] = [None] * len(values)
    cursor = 0
    for index, value in enumerate(macd_line):
        if value is not None:
            signal_line[index] = signal_valid[cursor]
            cursor += 1
    histogram = [
        (macd_line[i] - signal_line[i]) if macd_line[i] is not None and signal_line[i] is not None else None
        for i in range(len(values))
    ]
    return macd_line, signal_line, histogram


def _vwap(candles: list[dict[str, Any]]) -> list[float | None]:
    volumes = []
    for candle in candles:
        try:
            volume = float(candle.get("real_volume", 0) or 0)
        except (TypeError, ValueError):
            volume = 0.0
        volumes.append(volume)
    if not volumes or any(volume <= 0 for volume in volumes):
        return [None] * len(candles)
    cumulative_pv = cumulative_volume = 0.0
    active_session = None
    result: list[float | None] = []
    for candle, volume in zip(candles, volumes):
        # Reset at UTC date boundaries so the line is a session/day VWAP,
        # rather than a cumulative average across unrelated trading days.
        stamp = datetime.fromisoformat(str(candle["time"]).replace("Z", "+00:00"))
        session = stamp.date()
        if session != active_session:
            cumulative_pv = cumulative_volume = 0.0
            active_session = session
        typical = (float(candle["high"]) + float(candle["low"]) + float(candle["close"])) / 3.0
        cumulative_pv += typical * volume
        cumulative_volume += volume
        result.append(cumulative_pv / cumulative_volume if cumulative_volume else None)
    return result


def calculate_indicators(candles: list[dict[str, Any]]) -> dict[str, Any]:
    """Return aligned EMA, RSI, MACD, ATR, ADX, Bollinger and reliable-volume VWAP series."""
    if not candles:
        return {"status": "insufficient_data", "count": 0, "indicators": [], "vwap_available": False}

    closes = [float(candle["close"]) for candle in candles]
    emas = {period: _ema(closes, period) for period in (9, 20, 50, 100, 200)}
    rsi14 = _rsi(closes, 14)
    atr14 = _atr(candles, 14)
    adx14, plus_di, minus_di = _adx(candles, 14)
    macd_line, macd_signal, macd_histogram = _macd(closes)
    bb_mid, bb_upper, bb_lower = _bollinger(closes, 20, 2.0)
    vwap = _vwap(candles)
    ema21 = _ema(closes, 21)  # compatibility series for existing clients

    rows = []
    for index, candle in enumerate(candles):
        rows.append({
            "time": candle["time"],
            **{f"ema_{period}": series[index] for period, series in emas.items()},
            # Backward-compatible alias for the previous chart client.
            "ema_21": ema21[index],
            "rsi_14": rsi14[index],
            "macd": macd_line[index],
            "macd_signal": macd_signal[index],
            "macd_histogram": macd_histogram[index],
            "atr_14": atr14[index],
            "adx_14": adx14[index],
            "plus_di_14": plus_di[index],
            "minus_di_14": minus_di[index],
            "bb_middle": bb_mid[index],
            "bb_upper": bb_upper[index],
            "bb_lower": bb_lower[index],
            "vwap": vwap[index],
        })

    latest = rows[-1]
    # Core signal indicators can be ready before the long EMA/ADX warm-up.
    # Keep the longer-period series aligned and nullable until enough candles exist.
    required = ("ema_9", "ema_20", "ema_21", "rsi_14", "macd", "macd_signal", "atr_14", "bb_middle", "bb_upper", "bb_lower")
    ready = all(latest[key] is not None for key in required)
    return {
        "status": "ok" if ready else "insufficient_data",
        "count": len(rows),
        "method": "EMA standard; RSI/ATR/ADX Wilder; MACD 12/26/9; Bollinger 20-period population standard deviation, 2 deviations; VWAP uses broker real_volume only",
        "vwap_available": any(row["vwap"] is not None for row in rows),
        "volume_source": "broker_real_volume" if any(row["vwap"] is not None for row in rows) else None,
        "indicators": rows,
    }
