"""Source-attributed, original trading research concepts.

This catalogue stores concise hypotheses and test specifications, not copyrighted
book text and not executable trading rules. Strategies remain unvalidated until
the independent research engine tests them on verified historical data.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

KNOWLEDGE_VERSION = "2026.12.1"

_CONCEPTS: tuple[dict[str, Any], ...] = (
    {
        "id": "trend_ema_pullback_v1",
        "category": "trend_following",
        "name": "EMA Trend and Pullback",
        "hypothesis": "Directional trades aligned with a higher-timeframe trend may have better follow-through than countertrend entries.",
        "concepts": ["trend identification", "moving-average direction", "pullback entry", "higher-timeframe confirmation"],
        "candidate_rules": [
            "Define trend using completed-candle EMA structure on H4/H1.",
            "Wait for a pullback and a completed-candle continuation trigger on M15.",
            "Place invalidation beyond a predeclared swing or volatility-based level.",
        ],
        "required_features": ["ema_9", "ema_21", "atr_14", "swing_structure", "timeframe_alignment"],
        "source_references": [
            {"title": "Technical Analysis of the Financial Markets", "author": "John J. Murphy", "use": "Trend and moving-average analysis"},
            {"title": "Trading Systems and Methods", "author": "Perry J. Kaufman", "use": "Systematic trend-system design and evaluation"},
        ],
        "testing_status": "hypothesis_only",
        "limitations": ["Moving averages lag.", "Sideways markets can create repeated false signals.", "No profitability claim is made."],
    },
    {
        "id": "turtle_channel_breakout_v1",
        "category": "breakout",
        "name": "Donchian Channel Breakout",
        "hypothesis": "A close beyond a predeclared prior range may capture persistent directional moves, while false breakouts remain a key risk.",
        "concepts": ["range breakout", "Donchian channels", "trend persistence", "volatility-aware risk"],
        "candidate_rules": [
            "Calculate prior N-candle high/low without including the signal candle.",
            "Enter only after a completed-candle close beyond the prior channel.",
            "Use a separately specified ATR or structure stop and a fixed exit policy.",
        ],
        "required_features": ["prior_channel_high", "prior_channel_low", "atr_14", "completed_candle"],
        "source_references": [
            {"title": "Way of the Turtle", "author": "Curtis M. Faith", "use": "Rules-based trend following and breakout-system principles"},
            {"title": "Trend Following", "author": "Michael W. Covel", "use": "Trend-following framework and risk discipline"},
        ],
        "testing_status": "hypothesis_only",
        "limitations": ["Breakouts can fail in ranges.", "Entry/exit look-ahead must be prevented.", "Historical results may be regime-dependent."],
    },
    {
        "id": "bollinger_rsi_mean_reversion_v1",
        "category": "mean_reversion",
        "name": "Bollinger and RSI Mean Reversion",
        "hypothesis": "In a demonstrably range-bound regime, unusually extended price and momentum conditions may revert toward a central value.",
        "concepts": ["range regime", "Bollinger Bands", "RSI", "mean reversion"],
        "candidate_rules": [
            "Require a predeclared range-regime filter before evaluating reversal signals.",
            "Record Bollinger upper, middle and lower bands and RSI at decision time.",
            "Define a completed-candle reversal trigger and invalidation before testing.",
        ],
        "required_features": ["bb_upper", "bb_middle", "bb_lower", "rsi_14", "adx_14_or_regime"],
        "source_references": [
            {"title": "Bollinger on Bollinger Bands", "author": "John Bollinger", "use": "Volatility bands and interpretation"},
            {"title": "New Concepts in Technical Trading Systems", "author": "J. Welles Wilder Jr.", "use": "RSI and volatility-based indicator foundations"},
        ],
        "testing_status": "hypothesis_only",
        "limitations": ["Mean reversion can fail during strong trends.", "Band touches alone are not entry signals.", "Regime filter must be tested without hindsight."],
    },
    {
        "id": "atr_volatility_risk_v1",
        "category": "risk_management",
        "name": "ATR Volatility and Position Risk",
        "hypothesis": "Volatility-scaled stops and fixed fractional risk may make trade risk more comparable across changing gold volatility.",
        "concepts": ["ATR", "stop distance", "fixed fractional risk", "position sizing"],
        "candidate_rules": [
            "Calculate ATR only from candles available at the decision timestamp.",
            "Specify stop distance as a fixed, versioned ATR multiple or structure rule.",
            "Calculate hypothetical position risk from contract specifications and account currency only when conversion is verified.",
        ],
        "required_features": ["atr_14", "entry_price", "stop_price", "tick_size", "tick_value", "account_currency"],
        "source_references": [
            {"title": "New Concepts in Technical Trading Systems", "author": "J. Welles Wilder Jr.", "use": "ATR and volatility measurement"},
            {"title": "Trade Your Way to Financial Freedom", "author": "Van K. Tharp", "use": "Position sizing and risk-of-ruin concepts"},
        ],
        "testing_status": "research_component",
        "limitations": ["ATR does not predict direction.", "Broker contract and currency conversion must be verified.", "This catalogue does not submit orders."],
    },
    {
        "id": "smc_structure_liquidity_retest_v1",
        "category": "price_action_smc",
        "name": "Structure, Liquidity and Retest",
        "hypothesis": "A directional structure break followed by a liquidity event and a defined retest may provide a testable price-action setup.",
        "concepts": ["BOS/CHoCH", "liquidity sweep", "order block", "fair value gap", "multi-timeframe alignment"],
        "candidate_rules": [
            "Define swing points and structure breaks using completed candles only.",
            "Record the exact liquidity pool and sweep timestamp.",
            "Define OB/FVG creation, mitigation and invalidation mechanically.",
            "Require a predeclared higher-timeframe alignment and next-candle entry model.",
        ],
        "required_features": ["bos", "choch", "liquidity_sweep", "order_block", "fair_value_gap", "timeframe_alignment"],
        "source_references": [
            {"title": "Project-defined SMC hypothesis", "author": "GOLD AI Research", "use": "Explicitly versioned rules derived from the existing project SMC engine; not attributed to a book"},
        ],
        "testing_status": "existing_engine_requires_extended_validation",
        "limitations": ["SMC terminology is not universally standardized.", "Every pattern definition must be deterministic.", "Existing SMC backtest is a baseline, not proof of an edge."],
    },
    {
        "id": "session_opening_range_v1",
        "category": "session",
        "name": "London and New York Opening Range",
        "hypothesis": "A break of a precisely defined session opening range may behave differently by session and volatility regime.",
        "concepts": ["session range", "opening range breakout", "DST-aware session boundaries", "volatility regime"],
        "candidate_rules": [
            "Use timezone-aware, daylight-saving-aware session boundaries.",
            "Build the opening range from completed candles only.",
            "Test breakout and failed-breakout variants as separate hypotheses.",
        ],
        "required_features": ["session_id", "session_open_utc", "opening_range_high", "opening_range_low", "atr_14"],
        "source_references": [
            {"title": "Project-defined session hypothesis", "author": "GOLD AI Research", "use": "Original session research specification"},
        ],
        "testing_status": "hypothesis_only",
        "limitations": ["Session times vary with daylight saving and broker conventions.", "Holiday and early-close handling is required.", "UTC hour buckets are not sufficient for final validation."],
    },
)

def list_research_knowledge() -> dict[str, Any]:
    """Return a defensive copy of the source-attributed concept catalogue."""
    return {
        "status": "ok",
        "market_scope": ["XAUUSD"],
        "knowledge_version": KNOWLEDGE_VERSION,
        "concept_count": len(_CONCEPTS),
        "concepts": deepcopy(list(_CONCEPTS)),
        "policy": {
            "content_policy": "Original concise concept notes and bibliographic references only; no full copyrighted book text.",
            "execution_policy": "Research hypotheses only; catalogue entries do not generate signals or place orders.",
            "validation_policy": "Every hypothesis requires independent historical, cost-aware, out-of-sample and walk-forward validation.",
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "research_only"},
        },
    }
