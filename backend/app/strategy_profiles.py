"""Configurable, explainable strategy profiles. Advisory only; never executes trades."""
from __future__ import annotations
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


def list_strategy_profiles() -> dict[str, Any]:
    """Return documented thresholds; callers cannot mutate the internal definitions."""
    return {"status": "ok", "profiles": {
        name: {**settings, "allowed_volatility": list(settings["allowed_volatility"])}
        for name, settings in PROFILES.items()
    }, "mode": "advisory_only_no_signal_override"}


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
    score = confluence.get("scores", {}).get(side, 0) if side else 0
    adx = strategy_context.get("trend_strength", {}).get("adx_14")
    volatility = strategy_context.get("volatility_regime", {}).get("label", "unknown")
    aligned = multi_timeframe.get("alignment") == "aligned"
    checks = [
        {"name": "directional_confluence", "passed": bool(side and score >= settings["minimum_confluence"]),
         "actual": score, "required": settings["minimum_confluence"]},
        {"name": "trend_strength", "passed": adx is not None and adx >= settings["minimum_adx"],
         "actual": adx, "required": settings["minimum_adx"]},
        {"name": "timeframe_alignment", "passed": aligned if settings["require_timeframe_alignment"] else True,
         "actual": multi_timeframe.get("alignment", "unknown"),
         "required": "aligned" if settings["require_timeframe_alignment"] else "not_required"},
        {"name": "volatility_regime", "passed": volatility in settings["allowed_volatility"],
         "actual": volatility, "required": settings["allowed_volatility"]},
    ]
    news = strategy_context.get("news_risk", {})
    passed = all(item["passed"] for item in checks)
    raw_contributions = confluence.get("contributions", {})
    directional_breakdown = {
        component: {
            "points": values.get(side, 0) if side else 0,
            "opposing_points": values.get("SELL" if side == "BUY" else "BUY", 0) if side else 0,
        }
        for component, values in raw_contributions.items()
    }
    directional_breakdown["profile_gate"] = {
        "points": score, "required_points": settings["minimum_confluence"],
        "passed": bool(side and score >= settings["minimum_confluence"]),
    }
    return {
        "status": "review_candidate" if passed and news.get("status") == "ok" else
                  "manual_review_required" if passed else "criteria_not_met",
        "profile": key, "label": settings["label"], "direction_context": direction,
        "checks": checks, "passed_checks": sum(item["passed"] for item in checks),
        "total_checks": len(checks),
        "confluence_breakdown": directional_breakdown,
        "profile_thresholds": {
            "minimum_confluence": settings["minimum_confluence"],
            "minimum_adx": settings["minimum_adx"],
            "require_timeframe_alignment": settings["require_timeframe_alignment"],
            "allowed_volatility": list(settings["allowed_volatility"]),
        },
        "news_gate": {"status": news.get("status", "unavailable"),
                      "risk": news.get("risk", "unknown"),
                      "blocks_clearance": news.get("status") != "ok"},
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
