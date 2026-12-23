"""Rule-based, read-only signal assessment from completed MT5 candles.

This is a transparent technical setup filter, not an AI prediction or trading advice.
It never places, modifies, or closes broker orders.
"""
from __future__ import annotations

from typing import Any
import math

from app.indicators import calculate_indicators
from app.candle_utils import get_completed_candles


def prior_atr(candles: list[dict[str, Any]], index: int, period: int = 14) -> float | None:
    """Simple true-range average strictly before the evaluated bar."""
    if index < period + 1:
        return None
    try:
        ranges = []
        for i in range(index - period, index):
            h, l, p = float(candles[i]["high"]), float(candles[i]["low"]), float(candles[i-1]["close"])
            if not all(math.isfinite(v) and v > 0 for v in (h, l, p)) or h < l:
                return None
            ranges.append(max(h-l, abs(h-p), abs(l-p)))
        value = sum(ranges) / period
        return value if value > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def cluster_levels(points: list[dict[str, Any]], tolerance: float) -> list[dict[str, Any]]:
    groups = []
    for price in sorted(float(p["price"]) for p in points):
        if groups and price - groups[-1][0] <= tolerance:
            groups[-1].append(price)
        else:
            groups.append([price])
    return [{"low": g[0], "high": g[-1], "level": sum(g)/len(g), "touches": len(g)}
            for g in groups]


def detect_market_regime(candles: list[dict[str, Any]]) -> dict[str, Any]:
    atr = prior_atr(candles, len(candles))
    baseline = prior_atr(candles, len(candles)-14)
    if atr is None or baseline is None:
        return {"status": "insufficient_data", "label": "unknown"}
    structure = detect_market_structure(candles)
    ratio = atr / baseline
    label = ("high_volatility" if ratio >= 1.5 else
             "trending" if structure.get("trend") in {"bullish", "bearish"} else "ranging")
    return {"status": "ok", "label": label, "atr_ratio": round(ratio, 4), "advisory_only": True}


def detect_price_action(candles: list[dict[str, Any]]) -> dict[str, Any]:
    """Advisory patterns from the latest two completed bars only."""
    if len(candles) < 2:
        return {"status": "insufficient_data", "patterns": []}
    try:
        po, ph, pl, pc = (float(candles[-2][k]) for k in ("open", "high", "low", "close"))
        o, h, l, c = (float(candles[-1][k]) for k in ("open", "high", "low", "close"))
    except (KeyError, TypeError, ValueError):
        return {"status": "invalid_data", "patterns": []}
    if not all(math.isfinite(v) and v > 0 for v in (po, ph, pl, pc, o, h, l, c)) or not (pl <= min(po, pc) <= max(po, pc) <= ph and l <= min(o, c) <= max(o, c) <= h):
        return {"status": "invalid_data", "patterns": []}
    patterns = []
    body = abs(c - o)
    span = h - l
    if pc < po and c > o and o <= pc and c >= po:
        patterns.append("bullish_engulfing")
    if pc > po and c < o and o >= pc and c <= po:
        patterns.append("bearish_engulfing")
    if span > 0 and body > 0 and body <= span / 3:
        if min(o, c) - l >= 2 * body and h - max(o, c) <= span * 0.2:
            patterns.append("bullish_pin_bar")
        if h - max(o, c) >= 2 * body and min(o, c) - l <= span * 0.2:
            patterns.append("bearish_pin_bar")
    if h < ph and l > pl:
        patterns.append("inside_bar")
    return {"status": "ok", "patterns": patterns, "time": candles[-1].get("time"),
            "advisory_only": True}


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
            swing_highs.append({"index": i, "time": candles[i].get("time"), "confirmed_index": i + swing_length, "price": highs[i]})
        if lows[i] == min(lw) and lw.count(lows[i]) == 1:
            swing_lows.append({"index": i, "time": candles[i].get("time"), "confirmed_index": i + swing_length, "price": lows[i]})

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
    prior_close = float(candles[-2]["close"])
    bos = None
    choch = None
    # Both confirmation closes must occur after the pivot became knowable.
    eligible_highs = [p for p in swing_highs if p["confirmed_index"] < len(candles) - 2]
    eligible_lows = [p for p in swing_lows if p["confirmed_index"] < len(candles) - 2]
    if eligible_highs and last_close > eligible_highs[-1]["price"]:
        bos = {"direction": "bullish", "level": eligible_highs[-1]["price"]}
        if prior_trend == "bearish":
            choch = {"direction": "bullish", "level": eligible_highs[-1]["price"]}
    elif eligible_lows and last_close < eligible_lows[-1]["price"]:
        bos = {"direction": "bearish", "level": eligible_lows[-1]["price"]}
        if prior_trend == "bullish":
            choch = {"direction": "bearish", "level": eligible_lows[-1]["price"]}

    bos_validation = {"status": "not_present", "confirmation_closes": 0, "required_closes": 2}
    if bos:
        level = float(bos["level"])
        if bos["direction"] == "bullish":
            closes = int(last_close > level) + int(prior_close > level)
            candle_range = max(float(candles[-1]["high"]) - float(candles[-1]["low"]), 1e-9)
            close_location = (last_close - float(candles[-1]["low"])) / candle_range
        else:
            closes = int(last_close < level) + int(prior_close < level)
            candle_range = max(float(candles[-1]["high"]) - float(candles[-1]["low"]), 1e-9)
            close_location = (float(candles[-1]["high"]) - last_close) / candle_range
        bos_validation = {
            "status": "confirmed" if closes == 2 and close_location >= 0.6 else "weak",
            "confirmation_closes": closes, "required_closes": 2,
            "close_location_fraction": round(close_location, 4),
            "rule": "two consecutive completed closes beyond swing level and latest close in outer 40% of candle",
        }

    if bos and len(candles) >= 3:
        earlier = float(candles[-3]["close"])
        level = bos["level"]
        repeated = (earlier > level and prior_close > level if bos["direction"] == "bullish" else earlier < level and prior_close < level)
        if repeated:
            bos_validation["status"] = "repeated"
    # MSS is an advisory reversal candidate, not a second independent signal.
    mss = None
    atr = prior_atr(candles, len(candles)-1)
    body = last_close - float(candles[-1].get("open", last_close))
    displacement = (body if choch and choch["direction"] == "bullish" else -body)
    if choch and bos_validation["status"] == "confirmed" and atr is not None and displacement >= 0.8 * atr:
        mss = {**choch, "confirmation": "two_closes_and_directional_displacement",
               "displacement_atr": round(displacement / atr, 4),
               "time": candles[-1].get("time")}
    return {"status": "ok", "trend": trend, "mss": mss, "swing_highs": swing_highs[-5:],
            "swing_lows": swing_lows[-5:], "high_structure": high_structure,
            "low_structure": low_structure, "bos": bos, "choch": choch,
            "bos_validation": bos_validation}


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
    sweep_candidates = []
    # The current completed candle is excluded from pivot candidates by the
    # confirmed-pivot detector, preventing the candle from defining its own level.
    prior_high = highs[-1] if highs else None
    prior_low = lows[-1] if lows else None
    if prior_high and high > float(prior_high["price"]) and close < float(prior_high["price"]):
        sweep = {"type": "buy_side", "level": float(prior_high["price"]),
                 "wick_extreme": high, "close": close, "confirmation": "wick_above_close_below"}
    if sweep:
        sweep_candidates.append(sweep)
    if prior_low and low < float(prior_low["price"]) and close > float(prior_low["price"]):
        sell_sweep = {"type": "sell_side", "level": float(prior_low["price"]),
                 "wick_extreme": low, "close": close, "confirmation": "wick_below_close_above"}

        sweep_candidates.append(sell_sweep)
        if sweep is None:
            sweep = sell_sweep

    sweep_validation = {"status": "not_present", "rule": "wick crosses confirmed pivot and close returns beyond it"}
    if sweep:
        candle_range = max(high - low, 1e-9)
        rejection_fraction = ((high - close) / candle_range if sweep["type"] == "buy_side"
                              else (close - low) / candle_range)
        sweep_validation = {
            "status": "confirmed" if rejection_fraction >= 0.6 else "weak",
            "rejection_fraction": round(rejection_fraction, 4),
            "rule": "wick crosses prior confirmed swing, close returns beyond level, rejection closes in outer 40% of candle",
        }

    if sweep and len(candles) >= 16:
        ranges = [max(float(candles[i]["high"]) - float(candles[i]["low"]),
                      abs(float(candles[i]["high"]) - float(candles[i-1]["close"])),
                      abs(float(candles[i]["low"]) - float(candles[i-1]["close"])))
                  for i in range(len(candles)-15, len(candles)-1)]
        atr = sum(ranges) / 14
        if math.isfinite(atr) and atr > 0:
            sweep_validation["penetration_atr"] = round(abs(sweep["wick_extreme"] - sweep["level"]) / atr, 4)
            sweep_validation["prior_atr"] = round(atr, 5)
            if abs(sweep["wick_extreme"] - sweep["level"]) < 0.1 * atr:
                sweep_validation["status"] = "weak"
    if len(sweep_candidates) > 1:
        sweep = None
        sweep_validation = {"status": "ambiguous", "rule": "both sides swept in one candle"}

    return {
        "status": "ok",
        "sweep_candidates": sweep_candidates,
        "support_clusters": cluster_levels(lows, max(tolerance, 0.15 * (prior_atr(candles, len(candles)-1) or 0))),
        "resistance_clusters": cluster_levels(highs, max(tolerance, 0.15 * (prior_atr(candles, len(candles)-1) or 0))),
        "support": zones(lows),
        "resistance": zones(highs),
        "equal_highs": equal_highs[-5:],
        "equal_lows": equal_lows[-5:],
        "liquidity_sweep": sweep,
        "sweep_validation": sweep_validation,
        "tolerance_price_units": tolerance,
    }


def detect_order_blocks_and_fvg(
    candles: list[dict[str, Any]],
    lookback: int = 50,
    displacement_atr_multiple: float = 0.8,
) -> dict[str, Any]:
    """Detect displacement-backed OB/FVG candidates with freshness and invalidation.

    Mitigation is measured from candles after zone creation. A partial revisit
    records penetration; a full mitigation traverses the entire zone. OBs are
    invalidated by a completed close beyond the far edge. These are technical
    candidate zones, not proof of institutional order flow.
    """
    if lookback < 3:
        raise ValueError("lookback must be at least 3")
    if displacement_atr_multiple < 0:
        raise ValueError("displacement_atr_multiple cannot be negative")
    data = candles[-lookback:]
    if len(data) < 3:
        return {"status": "insufficient_data", "bullish_order_blocks": [],
                "bearish_order_blocks": [], "bullish_fvgs": [], "bearish_fvgs": []}

    def true_range(index: int) -> float:
        candle = data[index]
        previous_close = float(data[index - 1]["close"]) if index else float(candle["close"])
        high, low = float(candle["high"]), float(candle["low"])
        return max(high - low, abs(high - previous_close), abs(low - previous_close))

    def atr_before(index: int, period: int = 14) -> float | None:
        if index < period:
            return None
        values = [true_range(pos) for pos in range(index - period, index)]
        return sum(values) / len(values) if values else None

    def zone_state(low: float, high: float, later: list[dict[str, Any]], bullish: bool,
                   kind: str) -> dict[str, Any]:
        penetration = 0.0
        first_touch = None
        invalidated = False
        for candle in later:
            candle_low, candle_high = float(candle["low"]), float(candle["high"])
            overlap = max(0.0, min(high, candle_high) - max(low, candle_low))
            if overlap > 0:
                if first_touch is None:
                    first_touch = candle.get("time")
                zone_width = max(high - low, 1e-12)
                if kind == "fvg":
                    # Bullish gaps fill from above; bearish gaps fill from below.
                    depth = (high - max(low, candle_low)) if bullish else (min(high, candle_high) - low)
                    penetration = max(penetration, min(1.0, max(0.0, depth) / zone_width))
                else:
                    penetration = max(penetration, min(1.0, overlap / zone_width))
            close = float(candle["close"])
            if kind == "ob":
                if (bullish and close < low) or (not bullish and close > high):
                    invalidated = True
            else:
                if (bullish and close <= low) or (not bullish and close >= high):
                    invalidated = True
        fully_mitigated = penetration >= 0.999
        return {
            "mitigated": fully_mitigated,
            "partially_mitigated": penetration > 0 and not fully_mitigated,
            "mitigation_percent": round(penetration * 100, 1),
            "first_retest_time": first_touch,
            "invalidated": invalidated,
            "fresh": penetration == 0 and not invalidated,
        }

    bullish_obs: list[dict[str, Any]] = []
    bearish_obs: list[dict[str, Any]] = []
    bullish_fvgs: list[dict[str, Any]] = []
    bearish_fvgs: list[dict[str, Any]] = []

    for i in range(1, len(data)):
        previous, impulse = data[i - 1], data[i]
        prev_open, prev_close = float(previous["open"]), float(previous["close"])
        imp_open, imp_close = float(impulse["open"]), float(impulse["close"])
        impulse_body = abs(imp_close - imp_open)
        atr_value = atr_before(i)
        displacement_valid = (
            atr_value is None or impulse_body >= atr_value * displacement_atr_multiple
        )
        if (prev_close < prev_open and imp_close > imp_open
                and imp_close > float(previous["high"]) and displacement_valid):
            low, high = float(previous["low"]), float(previous["high"])
            state = zone_state(low, high, data[i + 1:], True, "ob")
            bullish_obs.append({
                "time": previous.get("time"), "low": round(low, 5),
                "high": round(high, 5), "index": i - 1,
                "age_bars": len(data) - 1 - (i - 1),
                "displacement_body": round(impulse_body, 5),
                "displacement_atr": round(impulse_body / atr_value, 2) if atr_value else None,
                "displacement_validation": "passed" if atr_value else "not_scored_insufficient_history",
                **state,
            })
        elif (prev_close > prev_open and imp_close < imp_open
              and imp_close < float(previous["low"]) and displacement_valid):
            low, high = float(previous["low"]), float(previous["high"])
            state = zone_state(low, high, data[i + 1:], False, "ob")
            bearish_obs.append({
                "time": previous.get("time"), "low": round(low, 5),
                "high": round(high, 5), "index": i - 1,
                "age_bars": len(data) - 1 - (i - 1),
                "displacement_body": round(impulse_body, 5),
                "displacement_atr": round(impulse_body / atr_value, 2) if atr_value else None,
                "displacement_validation": "passed" if atr_value else "not_scored_insufficient_history",
                **state,
            })

    for i in range(2, len(data)):
        first, third = data[i - 2], data[i]
        first_high, first_low = float(first["high"]), float(first["low"])
        third_high, third_low = float(third["high"]), float(third["low"])
        if third_low > first_high:
            low, high = first_high, third_low
            state = zone_state(low, high, data[i + 1:], True, "fvg")
            bullish_fvgs.append({
                "time": third.get("time"), "low": round(low, 5),
                "high": round(high, 5), "index": i,
                "age_bars": len(data) - 1 - i, **state,
            })
        elif third_high < first_low:
            low, high = third_high, first_low
            state = zone_state(low, high, data[i + 1:], False, "fvg")
            bearish_fvgs.append({
                "time": third.get("time"), "low": round(low, 5),
                "high": round(high, 5), "index": i,
                "age_bars": len(data) - 1 - i, **state,
            })

    for group in (bullish_obs, bearish_obs, bullish_fvgs, bearish_fvgs):
        for zone in group:
            zone["width_price"] = round(zone["high"] - zone["low"], 5)
            creation = zone["index"] + (1 if group is bullish_obs or group is bearish_obs else 0)
            baseline = prior_atr(data, creation)
            bullish = group is bullish_obs or group is bullish_fvgs
            if group is bullish_obs or group is bearish_obs:
                prior = detect_market_structure(data[:creation])
                pivots = prior["swing_highs" if bullish else "swing_lows"]
                close = float(data[creation]["close"])
                zone["structure_linked"] = bool(pivots and (close > pivots[-1]["price"] if bullish else close < pivots[-1]["price"]))
            else:
                middle = data[creation-1]
                middle_atr = prior_atr(data, creation-1)
                body = float(middle["close"]) - float(middle["open"])
                zone["impulse_displacement_atr"] = round((body if bullish else -body) / middle_atr, 4) if middle_atr else None
                zone["impulse_validation"] = "unscored" if middle_atr is None else "passed" if (body if bullish else -body) >= displacement_atr_multiple * middle_atr else "weak"
            zone["width_atr"] = round(zone["width_price"] / baseline, 4) if baseline else None
            zone["strength_status"] = ("unscored" if baseline is None else
                "weak" if zone["width_price"] < 0.1 * baseline else "passed")
            zone["quality_state"] = ("invalidated" if zone["invalidated"] else
                                     "mitigated" if zone["mitigated"] else
                                     "retested" if zone["partially_mitigated"] else "fresh")
    return {
        "status": "ok",
        "bullish_order_blocks": bullish_obs[-5:],
        "bearish_order_blocks": bearish_obs[-5:],
        "bullish_fvgs": bullish_fvgs[-5:],
        "bearish_fvgs": bearish_fvgs[-5:],
        "parameters": {"lookback": len(data), "displacement_atr_multiple": displacement_atr_multiple},
        "method": "Opposing-candle break with ATR displacement check when history permits; three-candle FVG; post-creation mitigation and close invalidation",
    }


def detect_premium_discount(
    candles: list[dict[str, Any]],
    lookback: int = 50,
) -> dict[str, Any]:
    """Locate the latest close within a recent high-low dealing range."""
    if lookback < 2:
        raise ValueError("lookback must be at least 2")
    data = candles[-lookback:]
    if not data:
        return {"status": "insufficient_data", "range_high": None, "range_low": None,
                "equilibrium": None, "zone": "unknown", "position_percent": None}
    structure = detect_market_structure(data)
    highs, lows = structure["swing_highs"], structure["swing_lows"]
    confirmed = bool(highs and lows and highs[-1]["price"] > lows[-1]["price"])
    range_high = highs[-1]["price"] if confirmed else max(float(c["high"]) for c in data)
    range_low = lows[-1]["price"] if confirmed else min(float(c["low"]) for c in data)
    close = float(data[-1]["close"])
    span = range_high - range_low
    if span <= 0:
        return {"status": "invalid_range", "range_high": range_high, "range_low": range_low,
                "equilibrium": range_low, "zone": "unknown", "position_percent": None}
    equilibrium = (range_high + range_low) / 2
    position = (close - range_low) / span * 100
    zone = "discount" if close < equilibrium else "premium" if close > equilibrium else "equilibrium"
    return {
        "status": "ok", "range_high": round(range_high, 5),
        "range_low": round(range_low, 5), "equilibrium": round(equilibrium, 5),
        "zone": zone, "position_percent": round(position, 2),
        "lookback": len(data),
        "range_source": "confirmed_swings" if confirmed else "rolling_extrema",
        "outside_range": not range_low <= close <= range_high,
    }


TIMEFRAME_ROLES = {"D1": "macro", "H4": "direction", "H1": "confirmation",
                   "M15": "setup", "M5": "timing"}


def strategy_alignment(rows: dict[str, Any], direction: str, strategy: str) -> dict[str, Any]:
    """Research-only strategy checks; never override the existing master gate."""
    required = ("H4", "H1", "M15", "M5")
    if direction not in {"BUY", "SELL"} or strategy not in {"continuation", "reversal"}:
        return {"status": "invalid_request", "aligned": False}
    if any(rows.get(tf, {}).get("status") != "ok" or not rows[tf].get("last_completed_candle_time")
           or rows[tf].get("trend") not in {"bullish", "bearish", "mixed", "ranging"} for tf in required):
        return {"status": "insufficient_data", "aligned": False}
    bias = "bullish" if direction == "BUY" else "bearish"
    if strategy == "continuation":
        aligned = all(rows[tf]["trend"] == bias for tf in required)
    else:
        aligned = (rows["M15"]["trend"] == bias and rows["M5"]["trend"] == bias
                   and rows["H1"]["trend"] == bias and rows["H4"]["trend"] != bias
                   and (rows["M15"].get("mss") or {}).get("direction") == bias)
    return {"status": "ok", "aligned": aligned, "advisory_only": True}


def analyze_multi_timeframe(
    candles_by_timeframe: dict[str, list[dict[str, Any]]],
    timeframes: tuple[str, ...] = ("M5", "M15", "H1", "H4"),
) -> dict[str, Any]:
    """Summarize EMA and swing-structure bias across supplied timeframes."""
    analyses: dict[str, Any] = {}
    for timeframe in timeframes:
        candles = candles_by_timeframe.get(timeframe, [])
        if len(candles) < 30:
            analyses[timeframe] = {"status": "insufficient_data", "trend": "unknown",
                                   "structure_trend": "unknown", "ema_bias": "unknown"}
            continue
        completed = get_completed_candles(candles, timeframe)
        if len(completed) < 30:
            analyses[timeframe] = {"status": "insufficient_data", "trend": "unknown",
                                   "structure_trend": "unknown", "ema_bias": "unknown"}
            continue
        indicator_result = calculate_indicators(completed)
        structure = detect_market_structure(completed)
        ema_bias = "unknown"
        if indicator_result.get("status") == "ok" and indicator_result.get("indicators"):
            values = indicator_result["indicators"][-1]
            fast, slow = values.get("ema_9"), values.get("ema_21")
            if fast is not None and slow is not None:
                ema_bias = "bullish" if fast > slow else "bearish" if fast < slow else "neutral"
        structure_trend = structure.get("trend", "unknown")
        if ema_bias == structure_trend and ema_bias in {"bullish", "bearish"}:
            trend = ema_bias
        elif ema_bias in {"bullish", "bearish"} and structure_trend == "ranging":
            trend = ema_bias
        elif structure_trend in {"bullish", "bearish"} and ema_bias == "unknown":
            trend = structure_trend
        else:
            trend = "mixed" if ema_bias != "unknown" or structure_trend != "unknown" else "unknown"
        analyses[timeframe] = {
            "status": "ok", "trend": trend, "ema_bias": ema_bias,
            "structure_trend": structure_trend,
            "bos": structure.get("bos"), "choch": structure.get("choch"),
            "mss": structure.get("mss"),
            "last_completed_candle_time": completed[-1].get("time"),
        }

    higher = [analyses.get(tf, {}).get("trend", "unknown") for tf in ("H1", "H4")]
    lower = [analyses.get(tf, {}).get("trend", "unknown") for tf in ("M5", "M15")]
    known_higher = [trend for trend in higher if trend in {"bullish", "bearish"}]
    known_lower = [trend for trend in lower if trend in {"bullish", "bearish"}]
    if len(known_higher) == 2 and known_higher[0] == known_higher[1]:
        higher_bias = known_higher[0]
    else:
        higher_bias = "mixed" if known_higher else "unknown"
    if len(known_lower) == 2 and known_lower[0] == known_lower[1]:
        lower_bias = known_lower[0]
    else:
        lower_bias = "mixed" if known_lower else "unknown"
    alignment = "aligned" if higher_bias == lower_bias and higher_bias in {"bullish", "bearish"} else "conflict"
    score = sum(1 for item in analyses.values() if item["trend"] == higher_bias and higher_bias in {"bullish", "bearish"})
    return {
        "status": "ok" if any(item["status"] == "ok" for item in analyses.values()) else "insufficient_data",
        "timeframes": analyses, "higher_timeframe_bias": higher_bias,
        "timeframe_roles": TIMEFRAME_ROLES,
        "macro_bias": analyses.get("D1", {}).get("trend", "unknown"),
        "strategy_alignment": {strategy: {direction: strategy_alignment(analyses, direction, strategy)
            for direction in ("BUY", "SELL")} for strategy in ("continuation", "reversal")},
        "lower_timeframe_bias": lower_bias, "alignment": alignment,
        "confluence_score": score, "max_confluence_score": len(timeframes),
        "score_type": "timeframe agreement count, not probability",
    }



# Zone-quality limits used only for confluence scoring. Entry confirmation has
# separate mandatory BOS, sweep, retest, timeframe, and risk gates.
MAX_CONFLUENCE_ZONE_AGE_BARS = 20
MAX_CONFLUENCE_ZONE_MITIGATION_PERCENT = 50.0


def _is_eligible_confluence_zone(zone: Any) -> bool:
    """Return whether a zone is recent, uninvalidated, and not deeply mitigated."""
    if not isinstance(zone, dict) or zone.get("mitigated", False) or zone.get("invalidated", False):
        return False

    if zone.get("strength_status") == "weak" or zone.get("impulse_validation") == "weak":
        return False
    age_bars = zone.get("age_bars")
    mitigation_percent = zone.get("mitigation_percent")
    if (isinstance(age_bars, bool) or not isinstance(age_bars, (int, float))
            or isinstance(mitigation_percent, bool)
            or not isinstance(mitigation_percent, (int, float))):
        return False

    return (
        0 <= age_bars <= MAX_CONFLUENCE_ZONE_AGE_BARS
        and 0 <= mitigation_percent <= MAX_CONFLUENCE_ZONE_MITIGATION_PERCENT
    )


def build_confluence_analysis(
    multi_timeframe: dict[str, Any],
    market_structure: dict[str, Any],
    liquidity: dict[str, Any],
    order_blocks_fvg: dict[str, Any],
    premium_discount: dict[str, Any],
) -> dict[str, Any]:
    """Score directional agreement across independent technical context.

    This is a transparent checklist score, not a probability or standalone trade signal.
    Maximum score per direction is 10.
    """
    scores = {"BUY": 0, "SELL": 0}
    reasons: dict[str, list[str]] = {"BUY": [], "SELL": []}
    contributions: dict[str, dict[str, int]] = {
        "higher_timeframe": {"BUY": 0, "SELL": 0},
        "lower_timeframe": {"BUY": 0, "SELL": 0},
        "market_structure": {"BUY": 0, "SELL": 0},
        "break_of_structure": {"BUY": 0, "SELL": 0},
        "liquidity_sweep": {"BUY": 0, "SELL": 0},
        "order_block_fvg": {"BUY": 0, "SELL": 0},
        "premium_discount": {"BUY": 0, "SELL": 0},
    }

    def award(component: str, direction: str, points: int, reason: str) -> None:
        scores[direction] += points
        contributions[component][direction] = points
        reasons[direction].append(reason)

    higher = multi_timeframe.get("higher_timeframe_bias")
    lower = multi_timeframe.get("lower_timeframe_bias")
    if higher in {"bullish", "bearish"}:
        direction = "BUY" if higher == "bullish" else "SELL"
        award("higher_timeframe", direction, 2, f"H1/H4 bias is {higher}")
    if lower in {"bullish", "bearish"}:
        direction = "BUY" if lower == "bullish" else "SELL"
        award("lower_timeframe", direction, 1, f"M5/M15 bias is {lower}")

    trend = market_structure.get("trend")
    if trend in {"bullish", "bearish"}:
        direction = "BUY" if trend == "bullish" else "SELL"
        award("market_structure", direction, 2, f"Market structure is {trend}")

    event = market_structure.get("choch") or market_structure.get("bos")
    event_validation = market_structure.get("bos_validation", {})
    if (isinstance(event, dict) and event.get("direction") in {"bullish", "bearish"}
            and event_validation.get("status", "confirmed") == "confirmed"):
        direction = "BUY" if event["direction"] == "bullish" else "SELL"
        label = "CHoCH" if market_structure.get("choch") else "BOS"
        award("break_of_structure", direction, 1, f"{label} confirms {event['direction']} direction")

    sweep = liquidity.get("liquidity_sweep")
    sweep_validation = liquidity.get("sweep_validation", {})
    if isinstance(sweep, dict) and sweep_validation.get("status", "confirmed") == "confirmed":
        if sweep.get("type") == "sell_side":
            award("liquidity_sweep", "BUY", 2, "Sell-side liquidity sweep confirmed")
        elif sweep.get("type") == "buy_side":
            award("liquidity_sweep", "SELL", 2, "Buy-side liquidity sweep confirmed")

    bullish_zones = order_blocks_fvg.get("bullish_order_blocks", []) + order_blocks_fvg.get("bullish_fvgs", [])
    bearish_zones = order_blocks_fvg.get("bearish_order_blocks", []) + order_blocks_fvg.get("bearish_fvgs", [])
    if any(_is_eligible_confluence_zone(zone) for zone in bullish_zones):
        award(
            "order_block_fvg", "BUY", 1,
            "A recent bullish order-block/FVG candidate is uninvalidated and no more than 50% mitigated",
        )
    if any(_is_eligible_confluence_zone(zone) for zone in bearish_zones):
        award(
            "order_block_fvg", "SELL", 1,
            "A recent bearish order-block/FVG candidate is uninvalidated and no more than 50% mitigated",
        )

    zone = premium_discount.get("zone") if not premium_discount.get("outside_range") else None
    if zone == "discount":
        award("premium_discount", "BUY", 1, "Price is in the discount half of the dealing range")
    elif zone == "premium":
        award("premium_discount", "SELL", 1, "Price is in the premium half of the dealing range")

    buy_score, sell_score = scores["BUY"], scores["SELL"]
    timeframe_conflict = (
        higher in {"bullish", "bearish"}
        and lower in {"bullish", "bearish"}
        and higher != lower
    )
    if timeframe_conflict:
        direction = "WAIT"
        reasons["BUY"].append("Higher and lower timeframe biases conflict; setup vetoed")
        reasons["SELL"].append("Higher and lower timeframe biases conflict; setup vetoed")
    elif buy_score >= 5 and buy_score - sell_score >= 2:
        direction = "BUY"
    elif sell_score >= 5 and sell_score - buy_score >= 2:
        direction = "SELL"
    else:
        direction = "WAIT"

    winning_score = max(buy_score, sell_score)
    strength = "strong" if winning_score >= 8 else "moderate" if winning_score >= 5 else "weak"
    return {
        "status": "ok",
        "direction": direction,
        "scores": scores,
        "max_score": 10,
        "strength": strength,
        "contributions": contributions,
        "reasons": reasons,
        "conflict": buy_score > 0 and sell_score > 0,
        "score_type": "weighted technical checklist, not probability or win-rate",
        "is_standalone_trade_signal": False,
    }


def generate_signal(candles: list[dict[str, Any]], forming_candle_present: bool = True) -> dict[str, Any]:
    # MT5 position 0 is the currently-forming candle. Assess the last completed bar.
    if len(candles) < 30:
        return {
            "status": "insufficient_data",
            "direction": "WAIT",
            "reason": "At least 30 candles are required to warm up the indicators.",
            "entry": None, "stop_loss": None, "take_profits": [],
            "confidence": 0, "risk_reward": None,
        }

    completed = candles[:-1] if forming_candle_present else list(candles)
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
        "price_action": detect_price_action(completed),
        "market_regime": detect_market_regime(completed),
        "market_structure": detect_market_structure(completed),
        "support_resistance_liquidity": detect_support_resistance_and_liquidity(completed),
        "order_blocks_fvg": detect_order_blocks_and_fvg(completed),
        "premium_discount": detect_premium_discount(completed),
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
