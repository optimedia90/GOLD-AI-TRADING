"""Phase 4 portfolio backtesting with explicit costs and guarded optimization.

All prices/costs are expressed in instrument price units unless noted. This is
a deterministic historical simulator only; it never connects to order execution.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any

from app.signals import generate_signal
from app.backtesting import build_monte_carlo_report

LOOKBACK = 300
ALLOCATIONS = (0.40, 0.30, 0.30)
MIN_STOP_RISK_ATR_MULTIPLE = 0.10


def _stamp(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed
    except (TypeError, ValueError):
        return None


def _simulate(
    candles: list[dict[str, Any]], *, symbol: str, timeframe: str,
    spread_price: float, slippage_price: float, commission_price: float,
    swap_long_price_per_lot: float, swap_short_price_per_lot: float,
    lot_size: float, max_open_trades: int, break_even: bool,
    trailing: bool, trailing_atr_multiple: float,
    entry_start_index: int = 30,
) -> dict[str, Any]:
    numeric_inputs = {
        "spread_price": spread_price,
        "slippage_price": slippage_price,
        "commission_price": commission_price,
        "swap_long_price_per_lot": swap_long_price_per_lot,
        "swap_short_price_per_lot": swap_short_price_per_lot,
        "lot_size": lot_size,
        "trailing_atr_multiple": trailing_atr_multiple,
    }
    if any(not math.isfinite(float(value)) for value in numeric_inputs.values()):
        raise ValueError("All price, cost, lot-size and trailing inputs must be finite numbers.")
    if min(spread_price, slippage_price, commission_price) < 0:
        raise ValueError("Spread, slippage and commission inputs must be non-negative.")
    # Swap may be a debit or a credit depending on broker and instrument.
    if lot_size <= 0 or not 1 <= max_open_trades <= 10:
        raise ValueError("lot_size must be positive and max_open_trades must be 1..10.")
    if trailing_atr_multiple <= 0:
        raise ValueError("trailing_atr_multiple must be greater than zero.")
    if len(candles) < 32:
        return {"status": "insufficient_data", "trades": [], "metrics": {},
                "message": "At least 32 completed candles are required.",
                "broker_execution": {"enabled": False, "orders_enabled": False}}

    active: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []
    max_active_positions = 0
    rejected_entries = {"invalid_signal_levels": 0, "stop_wrong_side_or_gap": 0,
                        "risk_below_minimum_atr": 0, "invalid_atr": 0}
    for index in range(30, len(candles)):
        candle = candles[index]
        high, low, close = float(candle["high"]), float(candle["low"]), float(candle["close"])
        # Manage positions that existed before this candle. Stop has priority
        # over targets when OHLC cannot reveal intrabar ordering.
        survivors = []
        for trade in active:
            direction, sign = trade["direction"], trade["sign"]
            stop = trade["stop"]
            hit_stop = low <= stop if direction == "BUY" else high >= stop
            if hit_stop:
                trade["realized"] += (stop - trade["entry"]) * sign * trade["remaining"]
                trade["exit_cost_price"] += (spread_price / 2.0 + slippage_price) * trade["remaining"]
                trade["closed_fraction"] += trade["remaining"]
                trade["remaining"] = 0.0
                trade["exit_price"] = stop
                trade["exit_time"] = candle.get("time")
                trade["outcome"] = "loss" if trade["realized"] < 0 else "win"
            else:
                for target_no, fraction in enumerate(ALLOCATIONS, start=1):
                    if trade["remaining"] <= 1e-9 or target_no in trade["filled"]:
                        continue
                    target = trade["targets"][target_no - 1]
                    reached = high >= target if direction == "BUY" else low <= target
                    if not reached:
                        continue
                    filled = min(fraction, trade["remaining"])
                    trade["realized"] += (target - trade["entry"]) * sign * filled
                    trade["exit_cost_price"] += (spread_price / 2.0 + slippage_price) * filled
                    trade["remaining"] -= filled
                    trade["closed_fraction"] += filled
                    trade["filled"].append(target_no)
                    if target_no == 1 and break_even:
                        trade["stop"] = trade["entry"]
                    elif target_no == 2 and break_even:
                        trade["stop"] = trade["targets"][0]
                if trade["remaining"] <= 1e-9:
                    trade["outcome"] = "win"
                    trade["exit_price"] = trade["targets"][2]
                    trade["exit_time"] = candle.get("time")
                else:
                    if trailing and trade["filled"] and trade["atr"] > 0:
                        candidate = close - sign * trade["atr"] * trailing_atr_multiple
                        trade["stop"] = max(trade["stop"], candidate) if direction == "BUY" else min(trade["stop"], candidate)
                    survivors.append(trade)

            if trade["outcome"] in {"win", "loss"}:
                # Exit-side costs are accrued at each partial or final fill.
                entry_dt, exit_dt = _stamp(trade["entry_time"]), _stamp(trade["exit_time"])
                rollovers = max(0, (exit_dt.date() - entry_dt.date()).days) if entry_dt and exit_dt else 0
                swap_rate = swap_long_price_per_lot if direction == "BUY" else swap_short_price_per_lot
                swap = swap_rate * lot_size * rollovers
                trade["swap_cost_price"] = round(swap, 6)
                trade["commission_cost_price"] = round(commission_price, 6)
                trade["net_pnl_price"] = round(trade["realized"] - trade["exit_cost_price"] - commission_price - swap, 6)
                trade["r_multiple"] = round(trade["net_pnl_price"] / trade["initial_risk"], 6)
                trade["remaining_fraction"] = round(trade["remaining"], 4)
                trades.append(trade)
        active = survivors

        # Generate signal from data through the just-completed candle only.
        if index < max(30, entry_start_index - 1) or index >= len(candles) - 1 or len(active) >= max_open_trades:
            continue
        window_start = max(0, index - LOOKBACK + 1)
        signal = generate_signal(candles[window_start:index + 1])
        direction = signal.get("direction")
        if direction not in {"BUY", "SELL"}:
            continue
        sign = 1.0 if direction == "BUY" else -1.0
        next_open = float(candles[index + 1]["open"])
        entry = next_open + sign * (spread_price / 2.0 + slippage_price)
        try:
            raw_stop = float(signal["stop_loss"])
            raw_targets = [float(item["price"]) for item in (signal.get("take_profits") or [])[:3]]
            atr = float((signal.get("indicators") or {}).get("atr_14") or 0.0)
        except (KeyError, TypeError, ValueError, OverflowError):
            rejected_entries["invalid_signal_levels"] += 1
            continue
        if (len(raw_targets) != 3
                or any(not math.isfinite(value) for value in [entry, raw_stop, *raw_targets])
                or any((target - entry) * sign <= 0 for target in raw_targets)
                or any((raw_targets[i + 1] - raw_targets[i]) * sign <= 0 for i in range(2))):
            rejected_entries["invalid_signal_levels"] += 1
            continue
        # The executable next-open entry must still be on the safe side of the
        # original stop. This also rejects gaps through the stop at entry.
        if (direction == "BUY" and raw_stop >= entry) or (direction == "SELL" and raw_stop <= entry):
            rejected_entries["stop_wrong_side_or_gap"] += 1
            continue
        risk = abs(entry - raw_stop)
        if not math.isfinite(atr) or atr <= 0:
            rejected_entries["invalid_atr"] += 1
            continue
        if risk < atr * MIN_STOP_RISK_ATR_MULTIPLE:
            rejected_entries["risk_below_minimum_atr"] += 1
            continue
        active.append({
            "symbol": symbol, "timeframe": timeframe, "direction": direction,
            "signal_time": signal.get("candle_time"), "entry_time": candles[index + 1].get("time"),
            "entry": round(entry, 6), "initial_stop": round(raw_stop, 6),
            "stop": raw_stop, "targets": raw_targets, "initial_risk": risk,
            "atr": atr,
            "remaining": 1.0, "closed_fraction": 0.0, "realized": 0.0,
            "exit_cost_price": 0.0, "filled": [],
            "outcome": "open", "sign": sign,
        })
        max_active_positions = max(max_active_positions, len(active))

    # Mark remaining positions at last close, but exclude them from closed-trade
    # performance statistics to avoid treating unrealized PnL as a result.
    for trade in active:
        last = float(candles[-1]["close"])
        trade["unrealized_pnl_price"] = round(
            (last - trade["entry"]) * trade["sign"] * trade["remaining"], 6)
        trade["outcome"] = "open"
        trade["remaining_fraction"] = round(trade["remaining"], 4)
        trade["r_multiple"] = None
        trades.append(trade)

    closed = [t for t in trades if t["outcome"] in {"win", "loss"}]
    rs = [float(t["r_multiple"]) for t in closed]
    wins = sum(value > 0 for value in rs)
    gross_win, gross_loss = sum(v for v in rs if v > 0), abs(sum(v for v in rs if v < 0))
    equity = peak = drawdown = 0.0
    for value in rs:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return {
        "status": "ok", "symbol": symbol, "timeframe": timeframe,
        "candle_count": len(candles), "trades": trades,
        "entry_diagnostics": {"rejected": rejected_entries,
                              "minimum_stop_risk_atr_multiple": MIN_STOP_RISK_ATR_MULTIPLE},
        "metrics": {
            "total_trades": len(trades), "closed_trades": len(closed),
            "open_trades": len(trades) - len(closed), "wins": wins,
            "losses": len(closed) - wins,
            "win_rate_percent": round(wins / len(closed) * 100, 2) if closed else None,
            "net_pnl_price": round(sum(float(t["net_pnl_price"]) for t in closed), 6),
            "net_r": round(sum(rs), 6),
            "expectancy_r": round(sum(rs) / len(rs), 6) if rs else None,
            "profit_factor_r": round(gross_win / gross_loss, 6) if gross_loss else (None if not gross_win else "infinite"),
            "max_drawdown_r": round(drawdown, 6),
            "max_simultaneous_positions": max_active_positions,
            "max_open_trades_limit": max_open_trades,
            "statistics_include_open_positions": False,
        },
        "assumptions": {
            "entry": "next candle open plus adverse half-spread and slippage",
            "target_allocation": {"TP1": 0.4, "TP2": 0.3, "TP3": 0.3},
            "same_candle_priority": "existing stop before targets; ambiguous stop/target collision resolves as stop",
            "break_even": break_even, "trailing_stop": trailing,
            "trailing_atr_multiple": trailing_atr_multiple,
            "commission": "commission_price is a full round-turn price-unit charge per trade",
            "swap": "daily calendar-date rollover approximation; per-lot price-unit rate multiplied by lot size",
            "spread": "half-spread applied adversely on entry and exit for remaining size",
            "limitations": ["No tick-level intrabar ordering; OHLC ambiguity is resolved conservatively.",
                           "Swap triple-day rules, broker-specific contract conversions and holiday calendars are not modelled.",
                           "Price-unit costs must be calibrated to the symbol contract and broker specification."],
        },
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_simulation_only"},
    }


def run_phase4_backtest(
    candles: list[dict[str, Any]], *, symbol: str = "XAUUSD", timeframe: str = "M15",
    spread_price: float = 0.20, slippage_price: float = 0.05,
    commission_price: float = 0.0, swap_long_price_per_lot: float = 0.0,
    swap_short_price_per_lot: float = 0.0, lot_size: float = 0.01,
    max_open_trades: int = 3, monte_carlo_simulations: int = 1000,
) -> dict[str, Any]:
    report = _simulate(
        candles, symbol=symbol, timeframe=timeframe, spread_price=spread_price,
        slippage_price=slippage_price, commission_price=commission_price,
        swap_long_price_per_lot=swap_long_price_per_lot,
        swap_short_price_per_lot=swap_short_price_per_lot, lot_size=lot_size,
        max_open_trades=max_open_trades, break_even=True, trailing=True,
        trailing_atr_multiple=1.0,
    )
    if report["status"] != "ok":
        return report
    report["monte_carlo"] = build_monte_carlo_report(
        report["trades"], simulations=monte_carlo_simulations)
    report["cost_model"] = {
        "spread_price": spread_price, "slippage_price": slippage_price,
        "commission_price_round_turn": commission_price,
        "swap_long_price_per_lot_per_rollover": swap_long_price_per_lot,
        "swap_short_price_per_lot_per_rollover": swap_short_price_per_lot,
        "lot_size": lot_size,
    }
    return report


def optimize_phase4_parameters(
    candles: list[dict[str, Any]], *, symbol: str, timeframe: str,
    spread_price: float, slippage_price: float, commission_price: float,
    swap_long_price_per_lot: float, swap_short_price_per_lot: float,
    lot_size: float, max_open_trades: int,
) -> dict[str, Any]:
    """Small predeclared grid; choose on first 70%, report once on final 30%."""
    if len(candles) < 160:
        return {"status": "insufficient_data", "minimum_candles": 160,
                "message": "At least 160 candles are required for guarded train/test optimization."}
    split = int(len(candles) * 0.70)
    train, test = candles[:split], candles[split:]
    candidates = []
    for be in (False, True):
        for trail in (False, True):
            for multiple in (1.0, 1.5, 2.0):
                result = _simulate(
                    train, symbol=symbol, timeframe=timeframe,
                    spread_price=spread_price, slippage_price=slippage_price,
                    commission_price=commission_price,
                    swap_long_price_per_lot=swap_long_price_per_lot,
                    swap_short_price_per_lot=swap_short_price_per_lot,
                    lot_size=lot_size, max_open_trades=max_open_trades,
                    break_even=be, trailing=trail, trailing_atr_multiple=multiple,
                )
                metrics = result.get("metrics", {})
                candidates.append({
                    "parameters": {"break_even": be, "trailing_stop": trail,
                                   "trailing_atr_multiple": multiple},
                    "train_closed_trades": metrics.get("closed_trades", 0),
                    "train_net_r": metrics.get("net_r", 0.0),
                    "train_expectancy_r": metrics.get("expectancy_r"),
                })
    # Minimum sample guard; if all candidates have too few closed trades,
    # return no selected parameters rather than optimize noise.
    eligible = [c for c in candidates if c["train_closed_trades"] >= 20]
    if not eligible:
        return {"status": "insufficient_training_sample", "train_candles": len(train),
                "test_candles": len(test), "minimum_closed_train_trades": 20,
                "candidate_count": len(candidates), "selected_parameters": None,
                "policy": "No parameters selected; insufficient training trades."}
    selected = max(eligible, key=lambda c: (c["train_expectancy_r"] or float("-inf"), c["train_net_r"]))
    params = selected["parameters"]
    # Retain pre-test candles only as indicator warm-up. No positions are
    # carried from training and no training-period entries are permitted.
    warmup = train[-LOOKBACK:]
    holdout_with_warmup = warmup + test
    out = _simulate(
        holdout_with_warmup, symbol=symbol, timeframe=timeframe, spread_price=spread_price,
        slippage_price=slippage_price, commission_price=commission_price,
        swap_long_price_per_lot=swap_long_price_per_lot,
        swap_short_price_per_lot=swap_short_price_per_lot, lot_size=lot_size,
        max_open_trades=max_open_trades, break_even=params["break_even"],
        trailing=params["trailing_stop"], trailing_atr_multiple=params["trailing_atr_multiple"],
        entry_start_index=len(warmup),
    )
    return {
        "status": "ok", "split": "70% chronological train / 30% untouched test",
        "train_candles": len(train), "test_candles": len(test),
        "candidate_count": len(candidates), "eligible_candidate_count": len(eligible),
        "selected_parameters": params, "training_selection": selected,
        "out_of_sample_metrics": out.get("metrics", {}),
        "overfitting_controls": [
            "Fixed, predeclared 12-combination parameter grid; no expanding search.",
            "Parameters selected using training segment only.",
            "Final chronological 30% segment is evaluated once and is not used for selection.",
            "At least 20 closed training trades required before selecting parameters.",
            "No claim of future profitability; repeat validation on fresh unseen data.",
        ],
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }


def build_phase9_analytics(trades: list[dict[str, Any]]) -> dict[str, Any]:
    """Detailed descriptive analytics from closed simulated trades only."""
    from collections import defaultdict
    from datetime import datetime
    from zoneinfo import ZoneInfo

    closed = [t for t in trades if t.get("outcome") in {"win", "loss"}
              and t.get("r_multiple") is not None]
    ordered = sorted(closed, key=lambda t: str(t.get("exit_time") or t.get("entry_time") or ""))
    def stamp(trade: dict[str, Any]) -> datetime | None:
        value = trade.get("exit_time") or trade.get("entry_time") or trade.get("signal_time")
        return _stamp(value)
    def bucket_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
        values = [float(t["r_multiple"]) for t in rows]
        wins = [v for v in values if v > 0]
        losses = [v for v in values if v < 0]
        gross_loss = abs(sum(losses))
        return {
            "trades": len(rows), "wins": len(wins), "losses": len(losses),
            "win_rate_percent": round(len(wins) / len(rows) * 100, 2) if rows else None,
            "net_r": round(sum(values), 5),
            "expectancy_r": round(sum(values) / len(values), 5) if values else None,
            "profit_factor_r": round(sum(wins) / gross_loss, 5) if gross_loss else (None if not wins else "infinite"),
        }
    daily: dict[str, list[dict[str, Any]]] = defaultdict(list)
    monthly: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sessions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    directions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    equity, peak, max_dd = 0.0, 0.0, 0.0
    equity_curve, drawdown_curve = [], []
    max_streak = current_streak = 0
    max_win_streak = current_win_streak = 0
    for trade in ordered:
        dt = stamp(trade)
        if dt:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            utc = dt.astimezone(timezone.utc)
            daily[utc.strftime("%Y-%m-%d")].append(trade)
            monthly[utc.strftime("%Y-%m")].append(trade)
            hour = utc.hour
            session = "Asia" if 0 <= hour < 7 else "London" if 7 <= hour < 12 else "New York" if 12 <= hour < 17 else "Late"
            sessions[session].append(trade)
        directions[str(trade.get("direction") or "UNKNOWN")].append(trade)
        value = float(trade["r_multiple"])
        equity += value
        peak = max(peak, equity)
        dd = peak - equity
        max_dd = max(max_dd, dd)
        equity_curve.append({"time": trade.get("exit_time") or trade.get("entry_time"), "trade": len(equity_curve) + 1, "equity_r": round(equity, 5)})
        drawdown_curve.append({"time": trade.get("exit_time") or trade.get("entry_time"), "trade": len(drawdown_curve) + 1, "drawdown_r": round(dd, 5)})
        if value < 0:
            current_streak += 1
            current_win_streak = 0
            max_streak = max(max_streak, current_streak)
        elif value > 0:
            current_win_streak += 1
            current_streak = 0
            max_win_streak = max(max_win_streak, current_win_streak)
        else:
            current_streak = current_win_streak = 0
    values = [float(t["r_multiple"]) for t in ordered]
    wins = [v for v in values if v > 0]
    losses = [v for v in values if v < 0]
    return {
        "status": "ok", "closed_trades": len(ordered),
        "average_win_r": round(sum(wins) / len(wins), 5) if wins else None,
        "average_loss_r": round(sum(losses) / len(losses), 5) if losses else None,
        "max_consecutive_losses": max_streak, "current_consecutive_losses": current_streak,
        "max_consecutive_wins": max_win_streak,
        "equity_curve": equity_curve, "drawdown_curve": drawdown_curve,
        "daily_performance": [{"period": k, **bucket_summary(v)} for k, v in sorted(daily.items())],
        "monthly_performance": [{"period": k, **bucket_summary(v)} for k, v in sorted(monthly.items())],
        "session_performance": [{"session_utc": k, **bucket_summary(v)} for k, v in sorted(sessions.items())],
        "direction_performance": [{"direction": k, **bucket_summary(v)} for k, v in sorted(directions.items())],
        "analytics_basis": "Closed trades only, ordered by exit time; R-multiple equity is not account-currency equity.",
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }
