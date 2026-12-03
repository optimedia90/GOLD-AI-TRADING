"""Phase 10 account-risk calculations. Pure helpers; no broker execution."""
from __future__ import annotations

import math
from typing import Any


def _finite(value: Any, name: str, *, minimum: float | None = None) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric.")
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite.")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return number


def calculate_position_size(
    *, balance: float, risk_percent: float, entry: float, stop_loss: float,
    tick_size: float, tick_value: float, volume_min: float, volume_max: float,
    volume_step: float, direction: str = "BUY", conversion_rate: float = 1.0,
) -> dict[str, Any]:
    """Calculate conservative lot size from broker tick economics.

    tick_value is in symbol profit currency per tick per lot. conversion_rate
    converts that currency into account currency. Caller must provide a
    verified conversion; no FX rate is guessed.
    """
    balance = _finite(balance, "balance", minimum=0.0000001)
    risk_percent = _finite(risk_percent, "risk_percent", minimum=0.0000001)
    entry = _finite(entry, "entry")
    stop_loss = _finite(stop_loss, "stop_loss")
    tick_size = _finite(tick_size, "tick_size", minimum=0.0000001)
    tick_value = _finite(tick_value, "tick_value", minimum=0.0000001)
    volume_min = _finite(volume_min, "volume_min", minimum=0.0000001)
    volume_max = _finite(volume_max, "volume_max", minimum=volume_min)
    volume_step = _finite(volume_step, "volume_step", minimum=0.0000001)
    conversion_rate = _finite(conversion_rate, "conversion_rate", minimum=0.0000001)
    direction = direction.upper()
    if direction not in {"BUY", "SELL"}:
        raise ValueError("direction must be BUY or SELL.")
    distance = abs(entry - stop_loss)
    if distance <= 0:
        raise ValueError("Entry and stop-loss must be different.")
    risk_budget = balance * risk_percent / 100.0
    ticks = distance / tick_size
    risk_per_lot = ticks * tick_value * conversion_rate
    raw_lots = risk_budget / risk_per_lot
    # Round down to broker step: never round a requested risk budget upward.
    steps = math.floor((raw_lots + 1e-12) / volume_step)
    lots = round(steps * volume_step, 8)
    valid = volume_min <= lots <= volume_max
    estimated_risk = lots * risk_per_lot if valid else None
    return {
        "status": "ok" if valid else "below_minimum_or_above_maximum",
        "direction": direction, "entry": entry, "stop_loss": stop_loss,
        "stop_distance_price": distance, "stop_distance_ticks": round(ticks, 8),
        "risk_budget_account_currency": round(risk_budget, 8),
        "risk_per_lot_account_currency": round(risk_per_lot, 8),
        "raw_lots": round(raw_lots, 8), "recommended_lots": lots if valid else None,
        "estimated_risk_account_currency": round(estimated_risk, 8) if estimated_risk is not None else None,
        "estimated_risk_percent": round(estimated_risk / balance * 100, 6) if estimated_risk is not None else None,
        "broker_volume": {"minimum": volume_min, "maximum": volume_max, "step": volume_step},
        "account_currency_conversion_rate": conversion_rate,
        "conversion_note": "Conversion is caller-supplied and must be verified; no rate is inferred.",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "calculation_only"},
    }


def assess_risk_limits(
    *, daily_loss_percent: float | None, weekly_loss_percent: float | None,
    drawdown_percent: float | None, consecutive_losses: int | None,
    open_positions: int | None, risk_per_trade_percent: float,
    daily_limit_percent: float, weekly_limit_percent: float,
    max_drawdown_percent: float, max_consecutive_losses: int,
    max_concurrent_trades: int,
) -> dict[str, Any]:
    """Evaluate limits using supplied measurements; unknown values stay unknown."""
    limits = {
        "daily_loss": (daily_loss_percent, daily_limit_percent),
        "weekly_loss": (weekly_loss_percent, weekly_limit_percent),
        "drawdown": (drawdown_percent, max_drawdown_percent),
    }
    checks = {}
    breaches = []
    warnings = []
    for name, (actual, limit) in limits.items():
        limit_value = _finite(limit, name + "_limit", minimum=0.0000001)
        if actual is None:
            checks[name] = {"status": "unknown", "actual_percent": None, "limit_percent": limit_value}
            warnings.append(name + " measurement unavailable.")
        else:
            actual_value = _finite(actual, name + "_percent", minimum=0)
            breached = actual_value >= limit_value
            checks[name] = {"status": "breached" if breached else "within_limit",
                            "actual_percent": actual_value, "limit_percent": limit_value}
            if breached:
                breaches.append(name)
    if consecutive_losses is None:
        checks["consecutive_losses"] = {"status": "unknown", "actual": None, "limit": max_consecutive_losses}
        warnings.append("consecutive_losses measurement unavailable.")
    else:
        consecutive_value = int(_finite(consecutive_losses, "consecutive_losses", minimum=0))
        if consecutive_value >= max_consecutive_losses:
            breaches.append("consecutive_losses")
        checks["consecutive_losses"] = {"status": "breached" if consecutive_value >= max_consecutive_losses else "within_limit",
                                        "actual": consecutive_value, "limit": max_consecutive_losses}
    if open_positions is None:
        checks["concurrent_trades"] = {"status": "unknown", "actual": None, "limit": max_concurrent_trades}
        warnings.append("open_positions measurement unavailable.")
    else:
        open_count = int(_finite(open_positions, "open_positions", minimum=0))
        if open_count >= max_concurrent_trades:
            breaches.append("maximum_concurrent_trades")
        checks["concurrent_trades"] = {"status": "breached" if open_count >= max_concurrent_trades else "within_limit",
                                       "actual": open_count, "limit": max_concurrent_trades}
    return {
        "status": "blocked" if breaches else "caution" if warnings else "within_limits",
        "breaches": list(dict.fromkeys(breaches)), "warnings": warnings,
        "checks": checks, "risk_per_trade_percent": risk_per_trade_percent,
        "policy": "Advisory diagnostics only; no orders are blocked, changed or closed.",
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }


def build_exposure_diagnostics(positions: list[dict[str, Any]], *, max_concurrent_trades: int = 3) -> dict[str, Any]:
    """Summarize actual open MT5 position exposure without estimating stop risk."""
    by_symbol: dict[str, dict[str, float | int]] = {}
    total_profit = 0.0
    total_volume = 0.0
    for position in positions:
        symbol = str(position.get("symbol") or "UNKNOWN")
        row = by_symbol.setdefault(symbol, {"positions": 0, "buy_lots": 0.0, "sell_lots": 0.0, "floating_pnl": 0.0})
        volume = _finite(position.get("volume", 0), "position.volume", minimum=0)
        side = "buy_lots" if int(position.get("type", -1)) == 0 else "sell_lots"
        row["positions"] += 1
        row[side] = float(row[side]) + volume
        pnl = float(position.get("profit", 0) or 0) + float(position.get("swap", 0) or 0)
        row["floating_pnl"] = float(row["floating_pnl"]) + pnl
        total_profit += pnl
        total_volume += volume
    count = len(positions)
    return {
        "open_positions": count, "max_concurrent_trades": max_concurrent_trades,
        "capacity_status": "at_limit" if count >= max_concurrent_trades else "within_limit",
        "gross_lots": round(total_volume, 8), "floating_pnl_plus_swap": round(total_profit, 2),
        "by_symbol": by_symbol,
        "stop_risk_account_currency": None,
        "stop_risk_note": "Not estimated unless each position has a valid stop and broker-converted tick economics.",
        "correlation_risk": {"status": "not_computed", "reason": "Reliable synchronized return series for all open symbols are required; symbol names alone are insufficient."},
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }


def build_risk_analytics(*, risk_reward: float | None, spread_price: float | None,
                         stop_distance_price: float | None, atr_price: float | None,
                         swap_per_lot: float | None = None, lots: float | None = None,
                         holding_days: float | None = None) -> dict[str, Any]:
    """Price-normalized spread and volatility diagnostics plus disclosed swap estimate."""
    spread_ratio = None
    if spread_price is not None and stop_distance_price is not None and stop_distance_price > 0:
        spread_ratio = spread_price / stop_distance_price
    atr_ratio = None
    if atr_price is not None and stop_distance_price is not None and stop_distance_price > 0:
        atr_ratio = atr_price / stop_distance_price
    swap_estimate = None
    if swap_per_lot is not None and lots is not None and holding_days is not None:
        swap_estimate = float(swap_per_lot) * float(lots) * float(holding_days)
    return {
        "risk_reward": risk_reward,
        "spread_to_stop_ratio": round(spread_ratio, 6) if spread_ratio is not None else None,
        "spread_risk": "high" if spread_ratio is not None and spread_ratio >= 0.10 else "moderate" if spread_ratio is not None and spread_ratio >= 0.03 else "low" if spread_ratio is not None else "unknown",
        "atr_to_stop_ratio": round(atr_ratio, 6) if atr_ratio is not None else None,
        "volatility_risk": "high" if atr_ratio is not None and atr_ratio >= 2 else "moderate" if atr_ratio is not None and atr_ratio >= 1 else "low" if atr_ratio is not None else "unknown",
        "estimated_swap_cost": round(swap_estimate, 8) if swap_estimate is not None else None,
        "swap_note": "Estimate excludes broker triple-rollover rules and account-currency conversion unless supplied in swap_per_lot.",
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }
