"""Configurable, explainable strategy profiles. Advisory only; never executes trades."""
from __future__ import annotations

from math import isfinite
from typing import Any

PROFILES: dict[str, dict[str, Any]] = {
    "conservative": {
        "label": "Conservative", "minimum_confluence": 8, "minimum_adx": 25,
        "require_timeframe_alignment": True, "allowed_volatility": ["normal"],
    },
    "balanced": {
        "label": "Balanced", "minimum_confluence": 6, "minimum_adx": 20,
        "require_timeframe_alignment": True, "allowed_volatility": ["low", "normal"],
    },
    "aggressive": {
        "label": "Aggressive", "minimum_confluence": 5, "minimum_adx": 15,
        "require_timeframe_alignment": False, "allowed_volatility": ["low", "normal", "high"],
    },
}


def _bounded_number(value: Any, minimum: float, maximum: float) -> float | None:
    """Accept finite numeric evidence only; reject bools, strings, NaN and infinity."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if isfinite(number) and minimum <= number <= maximum else None


def list_strategy_profiles() -> dict[str, Any]:
    """Return documented thresholds; callers cannot mutate the internal definitions."""
    return {
        "status": "ok",
        "profiles": {
            name: {**settings, "allowed_volatility": list(settings["allowed_volatility"])}
            for name, settings in PROFILES.items()
        },
        "mode": "advisory_only_no_signal_override",
    }


def evaluate_strategy_profile(
    profile: str,
    confluence: dict[str, Any],
    multi_timeframe: dict[str, Any],
    strategy_context: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate context against a profile without generating or changing a trade signal."""
    key = str(profile).strip().lower()
    if key not in PROFILES:
        raise ValueError(f"Unknown strategy profile. Choose one of: {', '.join(PROFILES)}")

    settings = PROFILES[key]
    direction = confluence.get("direction", "WAIT")
    side = direction if direction in {"BUY", "SELL"} else None
    raw_scores = confluence.get("scores", {})
    raw_score = raw_scores.get(side) if side and isinstance(raw_scores, dict) else None
    score = _bounded_number(raw_score, 0, 10)
    adx = _bounded_number(
        strategy_context.get("trend_strength", {}).get("adx_14"), 0, 100
    )
    volatility = strategy_context.get("volatility_regime", {}).get("label", "unknown")
    alignment = multi_timeframe.get("alignment", "unknown")
    aligned = alignment == "aligned"

    checks = [
        {
            "name": "directional_confluence",
            "passed": bool(side and score is not None and score >= settings["minimum_confluence"]),
            "actual": score,
            "required": settings["minimum_confluence"],
        },
        {
            "name": "trend_strength",
            "passed": adx is not None and adx >= settings["minimum_adx"],
            "actual": adx,
            "required": settings["minimum_adx"],
        },
        {
            "name": "timeframe_alignment",
            "passed": aligned if settings["require_timeframe_alignment"] else True,
            "actual": alignment,
            "required": "aligned" if settings["require_timeframe_alignment"] else "not_required",
        },
        {
            "name": "volatility_regime",
            "passed": volatility in settings["allowed_volatility"],
            "actual": volatility,
            "required": list(settings["allowed_volatility"]),
        },
    ]

    news = strategy_context.get("news_risk", {})
    news_status = str(news.get("status", "unavailable")).lower()
    news_risk = str(news.get("risk", "unknown")).lower()
    known_news_risk = news_risk in {"none", "low", "medium", "high"}
    news_clear = news_status == "ok" and known_news_risk and news_risk in {"none", "low"}
    passed = all(item["passed"] for item in checks)

    if not passed:
        status = "criteria_not_met"
    elif news_status == "ok" and news_risk == "high":
        status = "news_risk_blocked"
    elif news_clear:
        status = "review_candidate"
    else:
        status = "manual_review_required"

    raw_contributions = confluence.get("contributions", {})
    if not isinstance(raw_contributions, dict):
        raw_contributions = {}
    directional_breakdown = {}
    for component, values in raw_contributions.items():
        if not isinstance(values, dict):
            continue
        directional_breakdown[str(component)] = {
            "points": _bounded_number(values.get(side), 0, 10) if side else None,
            "opposing_points": _bounded_number(
                values.get("SELL" if side == "BUY" else "BUY"), 0, 10
            ) if side else None,
        }
    directional_breakdown["profile_gate"] = {
        "points": score,
        "required_points": settings["minimum_confluence"],
        "passed": checks[0]["passed"],
    }

    observed_news_risk = str(news.get("observed_risk", "unknown")).lower()
    news_reason = (
        "High-impact USD event in the configured event window; clearance is blocked."
        if news_status == "ok" and news_risk == "high"
        else "Medium-impact USD event requires manual review."
        if news_status == "ok" and news_risk == "medium"
        else "A date-only or nearby high-impact USD event was observed, but feed coverage or release timing is unverified; clearance remains blocked."
        if not news_clear and observed_news_risk == "high"
        else "News feed is unavailable, stale, invalid, or risk is unknown; manual review is required."
        if not news_clear
        else "Configured calendar reports no or low-impact USD event in the configured event window."
    )

    return {
        "status": status,
        "profile": key,
        "label": settings["label"],
        "direction_context": direction,
        "checks": checks,
        "passed_checks": sum(item["passed"] for item in checks),
        "total_checks": len(checks),
        "confluence_breakdown": directional_breakdown,
        "profile_thresholds": {
            "minimum_confluence": settings["minimum_confluence"],
            "minimum_adx": settings["minimum_adx"],
            "require_timeframe_alignment": settings["require_timeframe_alignment"],
            "allowed_volatility": list(settings["allowed_volatility"]),
        },
        "news_gate": {
            "status": news_status,
            "risk": news_risk,
            "observed_risk": str(news.get("observed_risk", "unknown")).lower(),
            "date_only_events": (
                news.get("date_only_events", [])[:20]
                if isinstance(news.get("date_only_events", []), list) else []
            ),
            "blocks_clearance": not news_clear,
            "reason": news_reason,
        },
        "input_validation": {
            "confluence_score_valid": score is not None,
            "confluence_score_status": (
                "valid" if score is not None
                else "unavailable_direction_wait" if side is None
                else "invalid_or_missing"
            ),
            "adx_valid": adx is not None,
            "numeric_policy": "finite numeric values only; confluence 0-10 and ADX 0-100",
        },
        "disclaimer": "Rule checklist only; not probability, trade advice, or an order. News must be reviewed separately.",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }


def compare_strategy_profiles(
    confluence: dict[str, Any],
    multi_timeframe: dict[str, Any],
    strategy_context: dict[str, Any],
) -> dict[str, Any]:
    """Compare all presets against one identical market snapshot; no trade execution."""
    results = {
        name: evaluate_strategy_profile(name, confluence, multi_timeframe, strategy_context)
        for name in PROFILES
    }
    return {
        "status": "ok",
        "profiles": results,
        "comparison_note": "Same completed-candle snapshot and same inputs for every profile; advisory checklist only.",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
