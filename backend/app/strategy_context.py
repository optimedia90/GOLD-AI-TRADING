"""Additional deterministic strategy context; read-only and non-predictive."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any


def _true_ranges(candles: list[dict[str, Any]]) -> list[float]:
    result = []
    for i, candle in enumerate(candles):
        high, low = float(candle["high"]), float(candle["low"])
        previous = float(candles[i - 1]["close"]) if i else float(candle["close"])
        result.append(max(high - low, abs(high - previous), abs(low - previous)))
    return result


def _adx(candles: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(candles) < period * 2 + 1:
        return None
    plus_dm, minus_dm, tr = [], [], _true_ranges(candles)
    for i in range(1, len(candles)):
        up = float(candles[i]["high"]) - float(candles[i - 1]["high"])
        down = float(candles[i - 1]["low"]) - float(candles[i]["low"])
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
    dx = []
    for end in range(period, len(tr)):
        start = end - period + 1
        total = sum(tr[start:end + 1])
        if total <= 0:
            continue
        positive = 100 * sum(plus_dm[start - 1:end]) / total
        negative = 100 * sum(minus_dm[start - 1:end]) / total
        denom = positive + negative
        dx.append(100 * abs(positive - negative) / denom if denom else 0.0)
    if len(dx) < period:
        return None
    return round(sum(dx[-period:]) / period, 2)


def _utc_session(candle_time: str | None) -> dict[str, Any]:
    try:
        stamp = datetime.fromisoformat(str(candle_time).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("timezone required")
        hour = stamp.astimezone(timezone.utc).hour
    except (TypeError, ValueError):
        return {"status": "unavailable", "session": "unknown", "utc_hour": None,
                "note": "Candle timestamp must include a timezone."}
    session = "Asia" if hour < 7 else "London" if hour < 13 else "New York" if hour < 21 else "Rollover"
    return {"status": "ok", "session": session, "utc_hour": hour,
            "overlap": "London-New York" if 13 <= hour < 16 else None,
            "timezone": "UTC", "note": "Fixed UTC windows; daylight-saving changes are not applied."}


def analyze_strategy_context(candles: list[dict[str, Any]], candle_time: str | None = None) -> dict[str, Any]:
    """ADX trend strength, ATR volatility regime, UTC session and news-feed availability."""
    session = _utc_session(candle_time or (candles[-1].get("time") if candles else None))
    if len(candles) < 40:
        return {"status": "insufficient_data",
                "trend_strength": {"status": "insufficient_data", "adx_14": None, "label": "unknown"},
                "volatility_regime": {"status": "insufficient_data", "atr_14": None, "label": "unknown"},
                "session": session,
                "news_risk": {"status": "unavailable", "risk": "unknown", "reason": "No economic calendar feed is connected."}}
    adx = _adx(candles)
    ranges = _true_ranges(candles)
    atr = sum(ranges[-14:]) / 14
    rolling = [sum(ranges[max(0, end - 14):end]) / 14
               for end in range(max(14, len(ranges) - 50), len(ranges) + 1)]
    if len(rolling) < 10:
        percentile, volatility = None, "unknown"
    else:
        percentile = round(sum(value <= atr for value in rolling) / len(rolling) * 100, 1)
        volatility = "low" if percentile <= 20 else "high" if percentile >= 80 else "normal"
    strength = "unknown" if adx is None else "strong" if adx >= 25 else "developing" if adx >= 20 else "weak"
    return {
        "status": "ok" if adx is not None else "insufficient_data",
        "trend_strength": {"status": "ok" if adx is not None else "insufficient_data",
                           "adx_14": adx, "label": strength,
                           "thresholds": {"weak_below": 20, "developing_from": 20, "strong_from": 25}},
        "volatility_regime": {"status": "ok" if percentile is not None else "insufficient_data",
                              "atr_14": round(atr, 6), "percentile": percentile, "label": volatility,
                              "method": "14-bar mean true range ranked against recent rolling values."},
        "session": session,
        "news_risk": {"status": "unavailable", "risk": "unknown",
                      "reason": "No economic calendar feed is connected; do not assume event-free conditions."},
        "mode": "context_only_no_signal_override",
    }
