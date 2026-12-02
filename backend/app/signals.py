"""Rule-based, read-only signal assessment from completed MT5 candles.

This is a transparent technical setup filter, not an AI prediction or trading advice.
It never places, modifies, or closes broker orders.
"""
from __future__ import annotations

from typing import Any

from app.indicators import calculate_indicators


def detect_market_structure(candles: list[dict[str, Any]], swing_length: int = 2) -> dict[str, Any]:
    """Detect confirmed swing points and HH/HL/LH/LL structure from closed candles."""
    if swing_length < 1:
        raise ValueError("swing_length must be at least 1")
    if len(candles) < 2 * swing_length + 3:
        return {"status": "insufficient_data", "trend": "unknown", "swing_highs": [],
                "swing_lows": [], "high_structure": "unknown", "low_structure": "unknown",
                "bos": None, "choch": None}

    highs = [float(c["high"]) for c in candles]
    lows = [float(c["low"]) for c in candles]
    swing_highs: list[dict[str, Any]] = []
    swing_lows: list[dict[str, Any]] = []
    for i in range(swing_length, len(candles) - swing_length):
        hw = highs[i - swing_length:i + swing_length + 1]
        lw = lows[i - swing_length:i + swing_length + 1]
        if highs[i] == max(hw) and hw.count(highs[i]) == 1:
            swing_highs.append({"index": i, "time": candles[i].get("time"), "price": highs[i]})
        if lows[i] == min(lw) and lw.count(lows[i]) == 1:
            swing_lows.append({"index": i, "time": candles[i].get("time"), "price": lows[i]})

    high_structure = "unknown"
    low_structure = "unknown"
    if len(swing_highs) >= 2:
        a, b = swing_highs[-2]["price"], swing_highs[-1]["price"]
        high_structure = "HH" if b > a else "LH" if b < a else "EQH"
    if len(swing_lows) >= 2:
        a, b = swing_lows[-2]["price"], swing_lows[-1]["price"]
        low_structure = "HL" if b > a else "LL" if b < a else "EQL"

    trend = "ranging"
    if high_structure == "HH" and low_structure == "HL":
        trend = "bullish"
    elif high_structure == "LH" and low_structure == "LL":
        trend = "bearish"

    prior_trend = "unknown"
    if len(swing_highs) >= 3 and len(swing_lows) >= 3:
        ph, nh = swing_highs[-3]["price"], swing_highs[-2]["price"]
        pl, nl = swing_lows[-3]["price"], swing_lows[-2]["price"]
        if nh > ph and nl > pl:
            prior_trend = "bullish"
        elif nh < ph and nl < pl:
            prior_trend = "bearish"

    last_close = float(candles[-1]["close"])
    bos = None
    choch = None
    if swing_highs and last_close > swing_highs[-1]["price"]:
        bos = {"direction": "bullish", "level": swing_highs[-1]["price"]}
        if prior_trend == "bearish":
            choch = {"direction": "bullish", "level": swing_highs[-1]["price"]}
    elif swing_lows and last_close < swing_lows[-1]["price"]:
        bos = {"direction": "bearish", "level": swing_lows[-1]["price"]}
        if prior_trend == "bullish":
            choch = {"direction": "bearish", "level": swing_lows[-1]["price"]}

    return {"status": "ok", "trend": trend, "swing_highs": swing_highs[-5:],
            "swing_lows": swing_lows[-5:], "high_structure": high_structure,
            "low_structure": low_structure, "bos": bos, "choch": choch}


def detect_support_resistance_and_liquidity(
    candles: list[dict[str, Any]],
    swing_length: int = 2,
    tolerance: float = 0.15,
) -> dict[str, Any]:
    """Find recent pivot zones, equal highs/lows, and close-confirmed liquidity sweeps.

    A sweep requires the candle wick to cross a prior confirmed swing and its
    close to return back through that level. Tolerance is in instrument price
    units (not pips); callers should calibrate it to the symbol and timeframe.
    """
    if tolerance < 0:
        raise ValueError("tolerance cannot be negative")
    structure = detect_market_structure(candles, swing_length)
    if structure["status"] != "ok":
        return {"status": "insufficient_data", "support": [], "resistance": [],
                "equal_highs": [], "equal_lows": [], "liquidity_sweep": None}

    highs = structure["swing_highs"]
    lows = structure["swing_lows"]
    last = candles[-1]
    close, high, low = float(last["close"]), float(last["high"]), float(last["low"])

    def zones(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"price": round(float(p["price"]), 5), "time": p["time"]}
                for p in points[-3:]]

    equal_highs = []
    for i, first in enumerate(highs):
        for second in highs[i + 1:]:
            if abs(float(first["price"]) - float(second["price"])) <= tolerance:
                equal_highs.append({
                    "level": round((float(first["price"]) + float(second["price"])) / 2, 5),
                    "touches": 2,
                })
    equal_lows = []
    for i, first in enumerate(lows):
        for second in lows[i + 1:]:
            if abs(float(first["price"]) - float(second["price"])) <= tolerance:
                equal_lows.append({
                    "level": round((float(first["price"]) + float(second["price"])) / 2, 5),
                    "touches": 2,
                })

    sweep = None
    # The current completed candle is excluded from pivot candidates by the
    # confirmed-pivot detector, preventing the candle from defining its own level.
    prior_high = highs[-1] if highs else None
    prior_low = lows[-1] if lows else None
    if prior_high and high > float(prior_high["price"]) and close < float(prior_high["price"]):
        sweep = {"type": "buy_side", "level": float(prior_high["price"]),
                 "wick_extreme": high, "close": close, "confirmation": "wick_above_close_below"}
    elif prior_low and low < float(prior_low["price"]) and close > float(prior_low["price"]):
        sweep = {"type": "sell_side", "level": float(prior_low["price"]),
                 "wick_extreme": low, "close": close, "confirmation": "wick_below_close_above"}

    return {
        "status": "ok",
        "support": zones(lows),
        "resistance": zones(highs),
        "equal_highs": equal_highs[-5:],
        "equal_lows": equal_lows[-5:],
        "liquidity_sweep": sweep,
        "tolerance_price_units": tolerance,
    }


def generate_signal(candles: list[dict[str, Any]]) -> dict[str, Any]:
    # MT5 position 0 is the currently-forming candle. Assess the last completed bar.
    if len(candles) < 30:
        return {
            "status": "insufficient_data",
            "direction": "WAIT",
            "reason": "At least 30 candles are required to warm up the indicators.",
            "entry": None, "stop_loss": None, "take_profits": [],
            "confidence": 0, "risk_reward": None,
        }

    completed = candles[:-1]
    indicators = calculate_indicators(completed)
    if indicators["status"] != "ok" or not indicators["indicators"]:
        return {
            "status": "insufficient_data",
            "direction": "WAIT",
            "reason": "Indicator warm-up is incomplete.",
            "entry": None, "stop_loss": None, "take_profits": [],
            "confidence": 0, "risk_reward": None,
        }

    candle = completed[-1]
    values = indicators["indicators"][-1]
    close = float(candle["close"])
    ema9, ema21 = values["ema_9"], values["ema_21"]
    rsi, atr = values["rsi_14"], values["atr_14"]
    upper, lower = values["bb_upper"], values["bb_lower"]

    if any(value is None for value in (ema9, ema21, rsi, atr, upper, lower)) or atr <= 0:
        direction, reason = "WAIT", "Indicator values are not valid for a setup."
    elif ema9 > ema21 and close > ema9 and 50 <= rsi <= 68 and close < upper:
        direction, reason = "BUY", "Completed candle confirms EMA9 above EMA21, price above EMA9, RSI in bullish range, and price below the upper Bollinger band."
    elif ema9 < ema21 and close < ema9 and 32 <= rsi <= 50 and close > lower:
        direction, reason = "SELL", "Completed candle confirms EMA9 below EMA21, price below EMA9, RSI in bearish range, and price above the lower Bollinger band."
    else:
        direction, reason = "WAIT", "The completed candle does not meet all trend, RSI, and volatility filters."

    result: dict[str, Any] = {
        "status": "setup" if direction in {"BUY", "SELL"} else "no_trade",
        "direction": direction,
        "reason": reason,
        "candle_time": candle["time"],
        "entry": close if direction in {"BUY", "SELL"} else None,
        "stop_loss": None,
        "take_profits": [],
        "confidence": 0,
        "risk_reward": "1:1 / 1:2 / 1:3" if direction in {"BUY", "SELL"} else None,
        "indicators": {
            "ema_9": round(float(ema9), 5),
            "ema_21": round(float(ema21), 5),
            "rsi_14": round(float(rsi), 2),
            "atr_14": round(float(atr), 5),
        },
        "market_structure": detect_market_structure(completed),
        "support_resistance_liquidity": detect_support_resistance_and_liquidity(completed),
        "method": "Rule-based EMA(9/21) + RSI(14) + Bollinger(20,2) + ATR(14) + confirmed swing structure",
        "is_ai_prediction": False,
        "is_trade_recommendation": False,
    }

    if direction in {"BUY", "SELL"}:
        risk = float(atr) * 1.5
        sign = 1 if direction == "BUY" else -1
        result["stop_loss"] = round(close - sign * risk, 5)
        result["take_profits"] = [
            {"level": f"TP{multiple}", "price": round(close + sign * risk * multiple, 5)}
            for multiple in (1, 2, 3)
        ]
        # A rule checklist score, deliberately not described as model probability.
        score = 2 + int((direction == "BUY" and rsi >= 55) or (direction == "SELL" and rsi <= 45))
        score += int(abs(float(ema9) - float(ema21)) >= float(atr) * 0.1)
        result["confidence"] = round(score / 4 * 100)

    return result
