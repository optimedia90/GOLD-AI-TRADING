"""Advanced, deterministic strategy context for XAUUSD; shadow-only and non-executing."""
from __future__ import annotations

from datetime import datetime, time, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.news_calendar import assess_news_risk
from app.strategy_context import analyze_strategy_context
from app.signals import (
    detect_market_structure,
    detect_support_resistance_and_liquidity,
    detect_order_blocks_and_fvg,
    detect_premium_discount,
    analyze_multi_timeframe,
    build_confluence_analysis,
)

_SESSIONS = {
    "Asia": ("Asia/Tokyo", time(9, 0), time(18, 0)),
    "London": ("Europe/London", time(8, 0), time(17, 0)),
    "New York": ("America/New_York", time(8, 0), time(17, 0)),
}


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return None
        return stamp.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def assess_session_strategy(candle_time: str | None) -> dict[str, Any]:
    """Use IANA time zones so London/New York session windows follow DST."""
    stamp = _parse_timestamp(candle_time)
    if stamp is None:
        return {"status": "unavailable", "session": "unknown", "active_sessions": [],
                "strategy": "no_trade", "reason": "A timezone-aware candle timestamp is required."}

    active: list[str] = []
    local_times: dict[str, str] = {}
    try:
        for name, (zone_name, start, end) in _SESSIONS.items():
            local = stamp.astimezone(ZoneInfo(zone_name))
            local_times[name] = local.isoformat()
            if start <= local.time().replace(tzinfo=None) < end:
                active.append(name)
    except ZoneInfoNotFoundError:
        return {"status": "unavailable", "session": "unknown", "active_sessions": [],
                "strategy": "no_trade", "reason": "IANA timezone database unavailable; install tzdata."}

    if "London" in active and "New York" in active:
        session, strategy = "London-New York overlap", "primary_trend_and_breakout"
    elif "London" in active:
        session, strategy = "London", "trend_and_liquidity"
    elif "New York" in active:
        session, strategy = "New York", "momentum_and_reversal"
    elif "Asia" in active:
        session, strategy = "Asia", "range_and_liquidity_observation"
    else:
        session, strategy = "Rollover / off-session", "no_trade"

    return {
        "status": "ok", "session": session, "active_sessions": active,
        "strategy": strategy, "trade_window": bool(active),
        "local_session_times": local_times,
        "windows": {"Asia": "09:00-18:00 Asia/Tokyo",
                    "London": "08:00-17:00 Europe/London",
                    "New York": "08:00-17:00 America/New_York"},
        "timezone_policy": "IANA timezone database; daylight-saving aware",
    }


def _zone_quality(zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enriched = []
    for zone in zones:
        fresh = bool(zone.get("fresh")) and not zone.get("invalidated", False)
        displacement = zone.get("displacement_atr")
        score = 0
        if fresh:
            score += 2
        if not zone.get("mitigated", False) and not zone.get("invalidated", False):
            score += 1
        if isinstance(displacement, (int, float)) and displacement >= 1.0:
            score += 1
        enriched.append({**zone, "quality_score": score, "quality_max": 4,
                         "quality_label": "high" if score >= 3 else "moderate" if score == 2 else "low"})
    return enriched


def analyze_advanced_strategy(
    candles: list[dict[str, Any]],
    candles_by_timeframe: dict[str, list[dict[str, Any]]] | None = None,
    candle_time: str | None = None,
) -> dict[str, Any]:
    """Combine all Phase 2 context into an auditable checklist, never a standalone signal."""
    if candle_time is None and candles:
        candle_time = candles[-1].get("time")
    if len(candles) < 40:
        return {"status": "insufficient_data", "components": {},
                "readiness": {"status": "unknown", "reasons": ["At least 40 completed candles are required."]},
                "mode": "shadow_only_no_signal_override"}

    structure = detect_market_structure(candles)
    liquidity = detect_support_resistance_and_liquidity(candles)
    zones = detect_order_blocks_and_fvg(candles)
    premium_discount = detect_premium_discount(candles)
    multi = analyze_multi_timeframe(candles_by_timeframe or {})
    confluence = build_confluence_analysis(multi, structure, liquidity, zones, premium_discount)
    news = assess_news_risk(candle_time)
    session = assess_session_strategy(candle_time)
    context = analyze_strategy_context(candles, candle_time)

    choch = structure.get("choch")
    choch_validation = {
        "status": "not_present" if not choch else (
            "confirmed" if structure.get("bos_validation", {}).get("status") == "confirmed" else "weak"
        ),
        "rule": "CHoCH must also satisfy the two-completed-close BOS confirmation rule.",
    }
    bullish_obs = _zone_quality(zones.get("bullish_order_blocks", []))
    bearish_obs = _zone_quality(zones.get("bearish_order_blocks", []))
    bullish_fvgs = _zone_quality(zones.get("bullish_fvgs", []))
    bearish_fvgs = _zone_quality(zones.get("bearish_fvgs", []))
    zones = {**zones, "bullish_order_blocks": bullish_obs, "bearish_order_blocks": bearish_obs,
             "bullish_fvgs": bullish_fvgs, "bearish_fvgs": bearish_fvgs}

    news_risk = news.get("risk", "unknown")
    blockers: list[str] = []
    cautions: list[str] = []
    if news_risk == "high":
        blockers.append("High-impact USD news is inside the configured event window.")
    elif news_risk in {"medium", "low"}:
        cautions.append(f"{news_risk.title()}-impact USD news is inside the configured event window.")
    elif news_risk == "unknown":
        cautions.append("News calendar is unavailable or invalid; news clearance cannot be assumed.")

    if session.get("status") != "ok":
        cautions.append("Session could not be determined.")
    elif not session.get("trade_window"):
        blockers.append("Outside the defined Asia, London and New York trading windows.")

    # Cross-component consistency gates: missing or conflicting inputs never become clearance.
    timeframe_rows = multi.get("timeframes", {})
    required_timeframes = ("M5", "M15", "H1", "H4")
    missing_timeframes = [
        tf for tf in required_timeframes
        if timeframe_rows.get(tf, {}).get("status") != "ok"
    ]
    if missing_timeframes:
        blockers.append("Incomplete multi-timeframe data: " + ", ".join(missing_timeframes) + ".")
    if multi.get("alignment") != "aligned":
        blockers.append("Higher/lower timeframe alignment is conflicting or unknown.")
    adx_value = context.get("trend_strength", {}).get("adx_14")
    atr_value = context.get("volatility_regime", {}).get("atr_14")
    if not isinstance(adx_value, (int, float)):
        blockers.append("ADX(14) is unavailable; trend strength cannot be confirmed.")
    if not isinstance(atr_value, (int, float)) or atr_value <= 0:
        blockers.append("ATR(14) is unavailable or invalid; volatility cannot be assessed.")
    if structure.get("trend") not in {"bullish", "bearish"}:
        cautions.append("Market structure is weak, ranging or unknown.")
    if confluence.get("direction") == "WAIT" or confluence.get("strength") == "weak":
        blockers.append("Confluence is weak or directional evidence is conflicting; WAIT.")
    if news.get("status") != "ok" or news_risk == "unknown":
        blockers.append("News feed is unavailable, stale or incomplete; WAIT until reviewed.")
    elif news_risk == "high":
        blockers.append("High-impact USD news is inside the configured event window.")
    elif news_risk == "medium":
        blockers.append("Medium-impact USD news is inside the configured event window; manual review required.")
    if session.get("status") != "ok" or not session.get("trade_window"):
        blockers.append("Session is unavailable or outside configured trading hours.")

    # Deduplicate while preserving the first explanatory reason.
    blockers = list(dict.fromkeys(blockers))
    cautions = list(dict.fromkeys(cautions))
    readiness = "blocked" if blockers else "caution" if cautions else "manual_review"
    decision = "WAIT" if blockers or cautions else "MANUAL_REVIEW"
    return {
        "status": "ok",
        "components": {
            "market_structure": structure,
            "choch_validation": choch_validation,
            "liquidity": liquidity,
            "order_blocks_fvg": zones,
            "premium_discount": premium_discount,
            "multi_timeframe": multi,
            "confluence": confluence,
            "trend_strength_volatility_news": {
                "trend_strength": context.get("trend_strength", {}),
                "volatility_regime": context.get("volatility_regime", {}),
                "news_risk": news,
            },
            "session_strategy": session,
        },
        "readiness": {"status": readiness, "decision": decision, "blockers": blockers,
                      "cautions": cautions, "is_trade_signal": False,
                      "policy": "Incomplete, stale, weak or conflicting context always returns WAIT; a clean checklist still requires human review."},
        "mode": "shadow_only_no_signal_override",
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }
