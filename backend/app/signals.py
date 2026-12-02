"""Rule-based, read-only signal assessment from completed MT5 candles.

This is a transparent technical setup filter, not an AI prediction or trading advice.
It never places, modifies, or closes broker orders.
"""
from __future__ import annotations

from typing import Any

from app.indicators import calculate_indicators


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
        "method": "Rule-based EMA(9/21) + RSI(14) + Bollinger(20,2) + ATR(14)",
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
