"""Phase 7 signal lifecycle and explainability helpers.

Pure, deterministic metadata only. No broker orders are created or managed.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

_TIMEFRAME_MINUTES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60, "H4": 240}


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return None
        return stamp.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def build_signal_lifecycle(
    signal: dict[str, Any],
    timeframe: str,
    *,
    now: datetime | None = None,
    expiry_bars: int = 3,
) -> dict[str, Any]:
    """Attach auditable quality, explanation, invalidation and expiry metadata."""
    if expiry_bars < 1:
        raise ValueError("expiry_bars must be at least 1")
    tf = timeframe.upper()
    if tf not in _TIMEFRAME_MINUTES:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    direction = str(signal.get("direction", "WAIT")).upper()
    if direction not in {"BUY", "SELL", "WAIT"}:
        direction = "WAIT"
    indicators = signal.get("indicators") or {}
    structure = signal.get("market_structure") or {}
    liquidity = signal.get("support_resistance_liquidity") or {}
    mtf = signal.get("multi_timeframe") or {}
    context = signal.get("strategy_context") or {}
    confluence = signal.get("confluence") or {}
    entry = signal.get("entry")
    stop = signal.get("stop_loss")
    targets = signal.get("take_profits") or []

    agrees: list[str] = []
    disagrees: list[str] = []
    unknown: list[str] = []

    ema9, ema21 = indicators.get("ema_9"), indicators.get("ema_21")
    if ema9 is not None and ema21 is not None:
        bias = "BUY" if ema9 > ema21 else "SELL" if ema9 < ema21 else "NEUTRAL"
        (agrees if bias == direction else disagrees if bias != "NEUTRAL" else unknown).append(
            f"EMA 9/21 bias: {bias}"
        )
    else:
        unknown.append("EMA 9/21 unavailable")

    rsi = indicators.get("rsi_14")
    if rsi is not None:
        momentum = "BUY" if float(rsi) >= 50 else "SELL"
        (agrees if momentum == direction else disagrees).append(f"RSI(14) momentum: {float(rsi):.2f}")
    else:
        unknown.append("RSI(14) unavailable")

    structure_bias = structure.get("trend")
    if structure_bias in {"bullish", "bearish"}:
        structure_direction = "BUY" if structure_bias == "bullish" else "SELL"
        (agrees if structure_direction == direction else disagrees).append(
            f"Market structure: {structure_bias}"
        )
    else:
        unknown.append("Market structure direction not confirmed")

    mtf_bias = mtf.get("higher_timeframe_bias")
    if mtf_bias in {"bullish", "bearish"}:
        mtf_direction = "BUY" if mtf_bias == "bullish" else "SELL"
        (agrees if mtf_direction == direction else disagrees).append(
            f"H1/H4 bias: {mtf_bias}"
        )
    else:
        unknown.append("Higher-timeframe bias unavailable or mixed")

    sweep = liquidity.get("liquidity_sweep")
    if isinstance(sweep, dict) and liquidity.get("sweep_validation", {}).get("status") == "confirmed":
        sweep_direction = "BUY" if sweep.get("type") == "sell_side" else "SELL"
        (agrees if sweep_direction == direction else disagrees).append(
            f"Confirmed {sweep.get('type')} liquidity sweep"
        )
    else:
        unknown.append("No confirmed liquidity sweep")

    atr = indicators.get("atr_14")
    if atr is not None and float(atr) > 0:
        unknown.append(f"Volatility measured: ATR(14) {float(atr):.5f}; regime gate reported separately")
    else:
        unknown.append("ATR(14) unavailable")

    session = (context.get("session") or {}).get("session", "unknown")
    if session == "unknown":
        unknown.append("Trading session unavailable")
    else:
        unknown.append(f"Session context: {session}; informational, not an execution permission")

    if direction == "WAIT":
        agrees.append("No complete directional setup; WAIT is the protected no-trade state")

    risk = abs(float(entry) - float(stop)) if entry is not None and stop is not None else None
    rr = []
    if risk and risk > 0 and direction in {"BUY", "SELL"}:
        for target in targets:
            price = target.get("price") if isinstance(target, dict) else None
            if price is not None:
                reward = (float(price) - float(entry)) * (1 if direction == "BUY" else -1)
                rr.append({
                    "target": target.get("level", f"TP{len(rr)+1}"),
                    "ratio": round(reward / risk, 3),
                })

    candle_time = _parse_time(signal.get("candle_time"))
    expires_at = (
        candle_time + timedelta(minutes=_TIMEFRAME_MINUTES[tf] * expiry_bars)
        if candle_time and direction in {"BUY", "SELL"} else None
    )
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    lifecycle_status = "no_trade" if direction == "WAIT" else "active"
    expiry_reason = None
    if expires_at and current >= expires_at:
        lifecycle_status = "expired"
        expiry_reason = f"Signal expired after {expiry_bars} completed {tf} bars."

    invalidation = None
    if stop is not None and direction in {"BUY", "SELL"}:
        invalidation = {
            "type": "completed_candle_close_beyond_stop",
            "price": float(stop),
            "rule": (
                "Invalidate BUY if a completed candle closes at or below stop-loss."
                if direction == "BUY" else
                "Invalidate SELL if a completed candle closes at or above stop-loss."
            ),
        }

    quality = {
        "agreeing_factors": agrees,
        "disagreeing_factors": disagrees,
        "unknown_or_unconfirmed_factors": unknown,
        "agreement_count": len(agrees),
        "disagreement_count": len(disagrees),
        "quality_status": (
            "conflicted" if disagrees else
            "supported" if len(agrees) >= 3 and direction in {"BUY", "SELL"} else
            "insufficient_confirmation"
        ),
        "note": "Checklist evidence, not a probability or guaranteed outcome.",
    }
    return {
        "lifecycle": {
            "status": lifecycle_status,
            "entry_confirmation": {
                "confirmed": direction in {"BUY", "SELL"} and bool(signal.get("candle_time")),
                "basis": "Signal rules evaluate the last completed MT5 candle; the currently-forming candle is excluded.",
                "confirmation_candle_time": signal.get("candle_time"),
                "requires_fresh_quote_for_live_readiness": True,
            },
            "expiry_bars": expiry_bars,
            "expires_at": expires_at.isoformat() if expires_at else None,
            "expiry_reason": expiry_reason,
            "invalidation": invalidation,
            "closed_candle_only": True,
        },
        "quality": quality,
        "explanation": {
            "why": signal.get("reason", "No setup reason supplied."),
            "agreeing_indicators_and_factors": agrees,
            "disagreeing_factors": disagrees,
            "unconfirmed_factors": unknown,
            "risk_to_reward": rr,
            "risk_price_distance": round(risk, 5) if risk else None,
            "entry_invalidation": invalidation,
            "expiry": expires_at.isoformat() if expires_at else None,
        },
        "protection": {
            "duplicate_key": f"{signal.get('symbol', '')}:{tf}:{signal.get('candle_time', '')}:{direction}",
            "duplicate_policy": "One assessment per symbol/timeframe/completed-candle; persistence layer enforces uniqueness.",
            "conflict_detected": bool(confluence.get("conflict")) or bool(disagrees),
            "no_trade": direction == "WAIT" or lifecycle_status in {"expired", "invalidated"},
            "closed_candle_confirmation": True,
        },
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
