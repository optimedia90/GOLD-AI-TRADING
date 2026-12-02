"""Deterministic historical simulator for the existing rule-based signal engine.

Uses completed candles only, enters at the next candle open, and resolves a
same-candle TP/SL collision conservatively as a stop loss. No broker orders.
"""
from __future__ import annotations

from typing import Any

from app.signals import generate_signal


# Keep indicator warm-up bounded so multi-month M5 validation stays tractable.
# 300 bars cover the engine's 50-bar structure/liquidity windows plus EMA warm-up.
MAX_SIGNAL_LOOKBACK_CANDLES = 300


def run_backtest(
    candles: list[dict[str, Any]],
    symbol: str = "XAUUSD",
    timeframe: str = "M15",
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
    start_index: int = 29,
) -> dict[str, Any]:
    if spread_price < 0 or slippage_price < 0:
        raise ValueError("spread_price and slippage_price cannot be negative")
    if len(candles) < 32:
        return {
            "status": "insufficient_data", "symbol": symbol, "timeframe": timeframe,
            "candles": len(candles), "trades": [], "metrics": {},
            "message": "At least 32 candles are required.",
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }

    trades: list[dict[str, Any]] = []
    next_available_index = 0
    first_signal_index = max(29, int(start_index))
    for signal_index in range(first_signal_index, len(candles) - 1):
        if signal_index < next_available_index:
            continue

        # The final element is treated as the forming candle by generate_signal.
        # Thus the signal can see data only through signal_index.
        window_start = max(0, signal_index - MAX_SIGNAL_LOOKBACK_CANDLES + 1)
        signal = generate_signal(candles[window_start:signal_index + 2])
        direction = signal.get("direction")
        if direction not in {"BUY", "SELL"}:
            continue

        signal_close = float(candles[signal_index]["close"])
        raw_entry = float(candles[signal_index + 1]["open"])
        adverse_cost = spread_price / 2.0 + slippage_price
        entry = raw_entry + adverse_cost if direction == "BUY" else raw_entry - adverse_cost
        original_sl = float(signal["stop_loss"])
        original_tp = float(signal["take_profits"][0]["price"])
        risk = abs(signal_close - original_sl)
        reward = abs(original_tp - signal_close)
        if risk <= 0 or reward <= 0:
            continue

        sign = 1.0 if direction == "BUY" else -1.0
        stop_loss = entry - sign * risk
        take_profit = entry + sign * reward
        exit_price = None
        exit_time = None
        outcome = "open"
        exit_index = len(candles) - 1

        for index in range(signal_index + 1, len(candles)):
            candle = candles[index]
            high, low = float(candle["high"]), float(candle["low"])
            if direction == "BUY":
                hit_sl, hit_tp = low <= stop_loss, high >= take_profit
            else:
                hit_sl, hit_tp = high >= stop_loss, low <= take_profit

            if hit_sl:
                outcome, exit_price, exit_index = "loss", stop_loss, index
                exit_time = candle.get("time")
                break
            if hit_tp:
                outcome, exit_price, exit_index = "win", take_profit, index
                exit_time = candle.get("time")
                break

        pnl = (exit_price - entry) * sign if exit_price is not None else None
        r_multiple = pnl / risk if pnl is not None else None
        trades.append({
            "symbol": symbol, "timeframe": timeframe, "direction": direction,
            "signal_time": signal.get("candle_time"), "entry_time": candles[signal_index + 1].get("time"),
            "exit_time": exit_time, "entry": round(entry, 5),
            "stop_loss": round(stop_loss, 5), "take_profit": round(take_profit, 5),
            "exit_price": round(exit_price, 5) if exit_price is not None else None,
            "outcome": outcome, "pnl_points": round(pnl, 5) if pnl is not None else None,
            "risk_points": round(risk, 5), "r_multiple": round(r_multiple, 5) if r_multiple is not None else None,
            "spread_price": spread_price, "slippage_price": slippage_price,
        })
        next_available_index = exit_index + 1

    closed = [trade for trade in trades if trade["outcome"] in {"win", "loss"}]
    r_values = [float(trade["r_multiple"]) for trade in closed]
    wins = sum(value > 0 for value in r_values)
    gross_profit = sum(value for value in r_values if value > 0)
    gross_loss = abs(sum(value for value in r_values if value < 0))
    cumulative = peak = drawdown = 0.0
    for value in r_values:
        cumulative += value
        peak = max(peak, cumulative)
        drawdown = max(drawdown, peak - cumulative)

    monthly: dict[str, dict[str, float | int]] = {}
    for trade in closed:
        stamp = trade.get("exit_time") or trade.get("entry_time") or trade.get("signal_time")
        month = str(stamp)[:7] if stamp else "unknown"
        bucket = monthly.setdefault(month, {"trades": 0, "wins": 0, "losses": 0, "net_r": 0.0, "net_points": 0.0})
        bucket["trades"] += 1
        bucket["wins"] += int(trade["outcome"] == "win")
        bucket["losses"] += int(trade["outcome"] == "loss")
        bucket["net_r"] += float(trade["r_multiple"] or 0.0)
        bucket["net_points"] += float(trade["pnl_points"] or 0.0)
    monthly_performance = [
        {**values, "month": month, "net_r": round(float(values["net_r"]), 5), "net_points": round(float(values["net_points"]), 5),
         "win_rate_percent": round(int(values["wins"]) / int(values["trades"]) * 100, 2) if values["trades"] else None}
        for month, values in sorted(monthly.items())
    ]

    metrics = {
        "total_signals": len(trades),
        "closed_trades": len(closed),
        "open_trades": sum(trade["outcome"] == "open" for trade in trades),
        "wins": wins,
        "losses": len(closed) - wins,
        "win_rate_percent": round(wins / len(closed) * 100, 2) if closed else None,
        "net_points": round(sum(float(t["pnl_points"]) for t in closed), 5),
        "net_r": round(sum(r_values), 5),
        "expectancy_r": round(sum(r_values) / len(r_values), 5) if r_values else None,
        "profit_factor_r": round(gross_profit / gross_loss, 5) if gross_loss else (None if not gross_profit else "infinite"),
        "max_drawdown_r": round(drawdown, 5),
        "metrics_basis": "closed simulated trades; TP1 target; one position at a time",
    }
    return {
        "status": "ok", "symbol": symbol, "timeframe": timeframe,
        "candle_count": len(candles),
        "first_candle_time": candles[0].get("time"),
        "last_candle_time": candles[-1].get("time"),
        "execution_model": "signal on completed candle; next candle open entry; adverse spread/slippage; SL checked before TP",
        "cost_model": {"spread_price": spread_price, "slippage_price": slippage_price},
        "trades": trades, "metrics": metrics, "monthly_performance": monthly_performance,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_simulation_only"},
    }



def _trade_summary(trades: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [trade for trade in trades if trade.get("outcome") in {"win", "loss"}]
    values = [float(trade["r_multiple"]) for trade in closed if trade.get("r_multiple") is not None]
    wins = sum(value > 0 for value in values)
    gross_profit = sum(value for value in values if value > 0)
    gross_loss = abs(sum(value for value in values if value < 0))
    return {
        "closed_trades": len(values),
        "wins": wins,
        "losses": len(values) - wins,
        "win_rate_percent": round(wins / len(values) * 100, 2) if values else None,
        "net_r": round(sum(values), 5),
        "expectancy_r": round(sum(values) / len(values), 5) if values else None,
        "profit_factor_r": round(gross_profit / gross_loss, 5) if gross_loss else (None if not gross_profit else "infinite"),
        "sample_warning": "Small sample: treat as descriptive only." if len(values) < 30 else None,
    }


def build_validation_report(
    candles_by_timeframe: dict[str, list[dict[str, Any]]],
    symbol: str = "XAUUSD",
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
    in_sample_fraction: float = 0.70,
) -> dict[str, Any]:
    """Compare timeframes and chronological in/out-of-sample results.

    The out-of-sample run retains earlier candles only as indicator warm-up context;
    signal generation starts at the split index to prevent training-period trades
    from leaking into the test metrics.
    """
    if not 0.5 <= in_sample_fraction <= 0.85:
        raise ValueError("in_sample_fraction must be between 0.50 and 0.85")

    results: dict[str, Any] = {}
    for timeframe, candles in candles_by_timeframe.items():
        if len(candles) < 64:
            results[timeframe] = {
                "status": "insufficient_data", "candle_count": len(candles),
                "message": "At least 64 candles are required for validation.",
            }
            continue

        split_index = max(32, min(len(candles) - 2, int(len(candles) * in_sample_fraction)))
        in_sample = run_backtest(
            candles[:split_index + 1], symbol, timeframe, spread_price, slippage_price,
        )
        out_sample = run_backtest(
            candles, symbol, timeframe, spread_price, slippage_price,
            start_index=split_index,
        )
        full = run_backtest(candles, symbol, timeframe, spread_price, slippage_price)

        side_summary: dict[str, Any] = {}
        for side in ("BUY", "SELL"):
            side_summary[side] = _trade_summary(
                [trade for trade in full["trades"] if trade["direction"] == side]
            )

        results[timeframe] = {
            "status": "ok",
            "candle_count": len(candles),
            "split_index": split_index,
            "in_sample": _trade_summary(in_sample["trades"]),
            "out_of_sample": _trade_summary(out_sample["trades"]),
            "full_period": full["metrics"],
            "by_direction": side_summary,
            "first_candle_time": candles[0].get("time"),
            "last_candle_time": candles[-1].get("time"),
        }

    valid = [item for item in results.values() if item.get("status") == "ok"]
    return {
        "status": "ok" if valid else "insufficient_data",
        "symbol": symbol,
        "timeframes": results,
        "comparison_note": "Out-of-sample trades start after the chronological split; earlier candles are used only as indicator warm-up context.",
        "cost_model": {"spread_price": spread_price, "slippage_price": slippage_price},
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "validation_only"},
    }


def build_walk_forward_report(
    candles_by_timeframe: dict[str, list[dict[str, Any]]],
    symbol: str = "XAUUSD",
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
    fold_count: int = 4,
    warmup_fraction: float = 0.40,
) -> dict[str, Any]:
    """Evaluate sequential unseen windows after a historical indicator warm-up.

    Each fold is tested strictly forward in time. Earlier candles are context only;
    each fold starts flat and any trade still open at that fold's end is excluded
    from closed-trade metrics. No parameters are optimized on these folds.
    """
    if not 2 <= fold_count <= 6:
        raise ValueError("fold_count must be between 2 and 6")
    if not 0.25 <= warmup_fraction <= 0.70:
        raise ValueError("warmup_fraction must be between 0.25 and 0.70")
    if spread_price < 0 or slippage_price < 0:
        raise ValueError("spread_price and slippage_price cannot be negative")

    results: dict[str, Any] = {}
    for timeframe, candles in candles_by_timeframe.items():
        warmup_count = max(64, int(len(candles) * warmup_fraction))
        test_count = len(candles) - warmup_count
        if test_count < fold_count * 16:
            results[timeframe] = {
                "status": "insufficient_data",
                "candle_count": len(candles),
                "warmup_candles": min(warmup_count, len(candles)),
                "required_test_candles": fold_count * 16,
                "message": "Not enough candles for the warm-up period and requested walk-forward folds.",
            }
            continue

        fold_trades: list[dict[str, Any]] = []
        folds: list[dict[str, Any]] = []
        for fold_index in range(fold_count):
            start_index = warmup_count + (test_count * fold_index // fold_count)
            end_index = warmup_count + (test_count * (fold_index + 1) // fold_count)
            fold_candles = candles[:end_index]
            report = run_backtest(
                fold_candles,
                symbol=symbol,
                timeframe=timeframe,
                spread_price=spread_price,
                slippage_price=slippage_price,
                start_index=start_index,
            )
            trades = report.get("trades", [])
            fold_trades.extend(trades)
            folds.append({
                "fold": fold_index + 1,
                "start_time": candles[start_index].get("time"),
                "end_time": candles[end_index - 1].get("time"),
                "test_candles": end_index - start_index,
                "open_trades_excluded_from_metrics": sum(t.get("outcome") == "open" for t in trades),
                **_trade_summary(trades),
            })

        results[timeframe] = {
            "status": "ok",
            "candle_count": len(candles),
            "warmup_candles": warmup_count,
            "test_candles": test_count,
            "fold_count": fold_count,
            "folds": folds,
            "combined_out_of_sample": _trade_summary(fold_trades),
            "first_candle_time": candles[0].get("time"),
            "last_candle_time": candles[-1].get("time"),
        }

    valid = [item for item in results.values() if item.get("status") == "ok"]
    return {
        "status": "ok" if valid else "insufficient_data",
        "symbol": symbol,
        "method": "chronological expanding warm-up followed by sequential, non-overlapping out-of-sample folds",
        "fold_count": fold_count,
        "warmup_fraction": warmup_fraction,
        "timeframes": results,
        "interpretation_note": "Each fold starts flat. Open trades at a fold boundary are excluded from closed-trade metrics. Folds are descriptive tests, not parameter optimization or proof of future profitability.",
        "cost_model": {"spread_price": spread_price, "slippage_price": slippage_price},
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "walk_forward_simulation_only"},
    }



def _diagnostic_group_summary(trades: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for trade in trades:
        label = str(trade.get(key) or "unknown")
        groups.setdefault(label, []).append(trade)
    rows = []
    for label, items in sorted(groups.items()):
        summary = _trade_summary(items)
        values = [float(t["r_multiple"]) for t in items if t.get("outcome") in {"win", "loss"} and t.get("r_multiple") is not None]
        cumulative = peak = drawdown = 0.0
        current_streak = max_loss_streak = 0
        for value in values:
            cumulative += value
            peak = max(peak, cumulative)
            drawdown = max(drawdown, peak - cumulative)
            if value < 0:
                current_streak += 1
                max_loss_streak = max(max_loss_streak, current_streak)
            else:
                current_streak = 0
        rows.append({
            "group": label,
            **summary,
            "max_drawdown_r": round(drawdown, 5),
            "max_consecutive_losses": max_loss_streak,
        })
    return rows


def build_strategy_diagnostics(
    candles: list[dict[str, Any]],
    symbol: str = "XAUUSD",
    timeframe: str = "M15",
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
) -> dict[str, Any]:
    """Describe historical outcomes by side, UTC session and simple volatility/trend regime."""
    from datetime import datetime
    from statistics import median
    from app.indicators import calculate_indicators

    report = run_backtest(
        candles, symbol=symbol, timeframe=timeframe,
        spread_price=spread_price, slippage_price=slippage_price,
    )
    if report.get("status") != "ok":
        return {
            "status": report.get("status", "insufficient_data"),
            "symbol": symbol, "timeframe": timeframe,
            "message": report.get("message", "Insufficient candles for diagnostics."),
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }

    indicator_rows = calculate_indicators(candles).get("indicators", [])
    atr_values = [float(row["atr_14"]) if row.get("atr_14") is not None else None for row in indicator_rows]
    enriched = []
    for trade in report["trades"]:
        entry_time = trade.get("entry_time")
        candle_index = next((i for i, candle in enumerate(candles) if candle.get("time") == entry_time), None)
        if candle_index is None:
            continue
        candle = candles[candle_index]
        try:
            stamp = datetime.fromisoformat(str(entry_time).replace("Z", "+00:00"))
            hour = stamp.hour
            session = "Asia" if 0 <= hour < 7 else "London" if 7 <= hour < 13 else "New York" if 13 <= hour < 21 else "Rollover"
        except (TypeError, ValueError):
            session = "unknown"

        row = indicator_rows[candle_index] if candle_index < len(indicator_rows) else {}
        ema9, ema21, atr = row.get("ema_9"), row.get("ema_21"), row.get("atr_14")
        recent_atr = [value for value in atr_values[max(0, candle_index - 50):candle_index] if value is not None]
        high_volatility = bool(atr is not None and recent_atr and float(atr) > median(recent_atr) * 1.5)
        if high_volatility:
            regime = "high_volatility"
        elif ema9 is not None and ema21 is not None and atr and abs(float(ema9) - float(ema21)) >= 0.15 * float(atr):
            regime = "trending_up" if float(ema9) > float(ema21) else "trending_down"
        else:
            regime = "ranging_or_unclear"

        enriched.append({
            **trade,
            "session_utc": session,
            "market_regime": regime,
        })

    closed = [trade for trade in enriched if trade.get("outcome") in {"win", "loss"}]
    values = [float(t["r_multiple"]) for t in closed if t.get("r_multiple") is not None]
    losing_streak = current = 0
    for value in values:
        if value < 0:
            current += 1
            losing_streak = max(losing_streak, current)
        else:
            current = 0

    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": timeframe,
        "metrics": _trade_summary(enriched),
        "by_direction": _diagnostic_group_summary(enriched, "direction"),
        "by_session_utc": _diagnostic_group_summary(enriched, "session_utc"),
        "by_market_regime": _diagnostic_group_summary(enriched, "market_regime"),
        "max_consecutive_losses": losing_streak,
        "trades_analyzed": len(enriched),
        "session_note": "Sessions are approximate UTC hour buckets (Asia 00–07, London 07–13, New York 13–21, Rollover 21–24); daylight-saving changes are not applied.",
        "regime_note": "Regime is a descriptive EMA(9/21)-to-ATR and ATR-median heuristic, not a formal ADX or volatility model.",
        "cost_model": report.get("cost_model"),
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_diagnostics_only"},
    }


def build_strategy_comparison(
    candles: list[dict[str, Any]],
    symbol: str = "XAUUSD",
    timeframe: str = "M15",
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
    commission_price: float = 0.0,
    start_index: int = 29,
) -> dict[str, Any]:
    """Compare fixed, predeclared trade filters; does not optimize or alter live signals.

    commission_price is a round-turn commission converted to the same XAUUSD
    price-unit equivalent used by pnl_points. Broker-specific conversion must
    be supplied by the caller; zero is not a claim that commission is absent.
    """
    from datetime import datetime
    from statistics import median
    from app.indicators import calculate_indicators

    if min(spread_price, slippage_price, commission_price) < 0:
        raise ValueError("Cost inputs cannot be negative")
    report = run_backtest(
        candles, symbol=symbol, timeframe=timeframe,
        spread_price=spread_price, slippage_price=slippage_price,
        start_index=start_index,
    )
    if report.get("status") != "ok":
        return {
            "status": report.get("status", "insufficient_data"),
            "message": report.get("message", "Insufficient candles for comparison."),
            "symbol": symbol, "timeframe": timeframe,
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }

    indicator_rows = calculate_indicators(candles).get("indicators", [])
    atr_values = [float(row["atr_14"]) if row.get("atr_14") is not None else None for row in indicator_rows]
    enriched = []
    for trade in report["trades"]:
        if trade.get("outcome") not in {"win", "loss"}:
            continue
        entry_time = trade.get("entry_time")
        index = next((i for i, candle in enumerate(candles) if candle.get("time") == entry_time), None)
        if index is None:
            continue
        try:
            hour = datetime.fromisoformat(str(entry_time).replace("Z", "+00:00")).hour
            session = "Asia" if hour < 7 else "London" if hour < 13 else "New York" if hour < 21 else "Rollover"
        except (TypeError, ValueError):
            session = "unknown"
        row = indicator_rows[index] if index < len(indicator_rows) else {}
        ema9, ema21, atr = row.get("ema_9"), row.get("ema_21"), row.get("atr_14")
        recent_atr = [v for v in atr_values[max(0, index - 50):index] if v is not None]
        if atr is not None and recent_atr and float(atr) > median(recent_atr) * 1.5:
            regime = "high_volatility"
        elif ema9 is not None and ema21 is not None and atr and abs(float(ema9) - float(ema21)) >= 0.15 * float(atr):
            regime = "trending_up" if float(ema9) > float(ema21) else "trending_down"
        else:
            regime = "ranging_or_unclear"
        net_points = float(trade.get("pnl_points") or 0.0) - commission_price
        risk_points = float(trade.get("risk_points") or 0.0)
        net_trade = {
            **trade,
            "session_utc": session,
            "market_regime": regime,
            "gross_pnl_points": trade.get("pnl_points"),
            "commission_price_equivalent": commission_price,
            "pnl_points": round(net_points, 5),
            "r_multiple": round(net_points / risk_points, 5) if risk_points > 0 else None,
        }
        enriched.append(net_trade)

    scenarios = [
        ("baseline", "All baseline trades", lambda t: True),
        ("sell_only", "SELL signals only", lambda t: t["direction"] == "SELL"),
        ("buy_only", "BUY signals only", lambda t: t["direction"] == "BUY"),
        ("new_york_only", "New York UTC session only", lambda t: t["session_utc"] == "New York"),
        ("trending_down_only", "Trending-down regime only", lambda t: t["market_regime"] == "trending_down"),
        ("sell_trending_down", "SELL + trending-down", lambda t: t["direction"] == "SELL" and t["market_regime"] == "trending_down"),
        ("exclude_high_volatility", "Exclude high-volatility trades", lambda t: t["market_regime"] != "high_volatility"),
        ("sell_new_york", "SELL + New York session", lambda t: t["direction"] == "SELL" and t["session_utc"] == "New York"),
    ]
    results = []
    for key, label, predicate in scenarios:
        selected = [trade for trade in enriched if predicate(trade)]
        values = [float(t["r_multiple"]) for t in selected if t.get("r_multiple") is not None]
        summary = _trade_summary(selected)
        cumulative = peak = drawdown = 0.0
        for value in values:
            cumulative += value
            peak = max(peak, cumulative)
            drawdown = max(drawdown, peak - cumulative)
        summary.update({
            "scenario": key,
            "label": label,
            "max_drawdown_r": round(drawdown, 5),
            "minimum_sample_met": len(values) >= 30,
            "sample_warning": "Fewer than 30 closed trades; do not compare as reliable evidence." if len(values) < 30 else None,
        })
        results.append(summary)

    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": timeframe,
        "candle_count": len(candles),
        "trades_analyzed": len(enriched),
        "scenarios": results,
        "comparison_policy": "Predeclared fixed filters only; no parameter search, no automatic strategy change, and no claim of future profitability.",
        "cost_model": {
            "spread_price": spread_price,
            "slippage_price": slippage_price,
            "commission_price_equivalent_round_turn": commission_price,
            "commission_note": "Commission is applied only when supplied in XAUUSD price-unit equivalent. Confirm broker lot-size and account-currency conversion before using a non-zero value.",
        },
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "offline_strategy_comparison_only"},
    }


def build_walk_forward_strategy_comparison(
    candles: list[dict[str, Any]],
    symbol: str = "XAUUSD",
    timeframe: str = "M15",
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
    commission_price: float = 0.0,
    fold_count: int = 4,
    warmup_fraction: float = 0.40,
) -> dict[str, Any]:
    """Evaluate the same fixed strategy filters independently in sequential OOS folds."""
    if not 2 <= fold_count <= 6:
        raise ValueError("fold_count must be between 2 and 6")
    if not 0.25 <= warmup_fraction <= 0.70:
        raise ValueError("warmup_fraction must be between 0.25 and 0.70")
    if min(spread_price, slippage_price, commission_price) < 0:
        raise ValueError("Cost inputs cannot be negative")

    warmup_count = max(64, int(len(candles) * warmup_fraction))
    test_count = len(candles) - warmup_count
    if test_count < fold_count * 16:
        return {
            "status": "insufficient_data",
            "symbol": symbol,
            "timeframe": timeframe,
            "candle_count": len(candles),
            "warmup_candles": min(warmup_count, len(candles)),
            "required_test_candles": fold_count * 16,
            "message": "Not enough candles for warm-up and requested strategy-comparison folds.",
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }

    fold_reports: list[dict[str, Any]] = []
    scenario_trades: dict[str, list[dict[str, Any]]] = {}
    scenario_labels: dict[str, str] = {}
    for fold_index in range(fold_count):
        start_index = warmup_count + (test_count * fold_index // fold_count)
        end_index = warmup_count + (test_count * (fold_index + 1) // fold_count)
        result = build_strategy_comparison(
            candles[:end_index],
            symbol=symbol,
            timeframe=timeframe,
            spread_price=spread_price,
            slippage_price=slippage_price,
            commission_price=commission_price,
            start_index=start_index,
        )
        if result.get("status") != "ok":
            fold_reports.append({
                "fold": fold_index + 1,
                "start_time": candles[start_index].get("time"),
                "end_time": candles[end_index - 1].get("time"),
                "test_candles": end_index - start_index,
                "status": result.get("status"),
                "message": result.get("message"),
                "scenarios": [],
            })
            continue

        for scenario in result["scenarios"]:
            key = scenario["scenario"]
            scenario_trades.setdefault(key, [])
            scenario_labels[key] = scenario["label"]
            # Re-run the same filter predicate on this fold's already cost-adjusted trades.
        # Reconstruct the closed trade cohort from baseline; use the exact same
        # predeclared predicates as build_strategy_comparison.
        baseline = result.get("_internal_trades")
        if baseline is None:
            # Internal trades are intentionally not part of the public response;
            # derive cohort from the simulator and the same fold boundaries.
            raw = run_backtest(
                candles[:end_index], symbol=symbol, timeframe=timeframe,
                spread_price=spread_price, slippage_price=slippage_price,
                start_index=start_index,
            )
            baseline = raw.get("trades", [])
        # Build scenario metrics from the result rows, then aggregate per fold.
        fold_reports.append({
            "fold": fold_index + 1,
            "start_time": candles[start_index].get("time"),
            "end_time": candles[end_index - 1].get("time"),
            "test_candles": end_index - start_index,
            "status": "ok",
            "scenarios": result["scenarios"],
        })

    scenario_keys = (
        "baseline", "sell_only", "buy_only", "new_york_only",
        "trending_down_only", "sell_trending_down",
        "exclude_high_volatility", "sell_new_york",
    )
    combined: dict[str, list[dict[str, Any]]] = {key: [] for key in scenario_keys}
    for fold in fold_reports:
        if fold.get("status") != "ok":
            continue
        for row in fold.get("scenarios", []):
            key = row["scenario"]
            # Aggregate sufficient statistics from each fold rather than summing
            # rounded fold metrics; _trade_summary expects individual trade rows.
            # Each row includes aggregate values, so use weighted summaries below.
            pass

    combined_rows = []
    for key in scenario_keys:
        rows = [
            row for fold in fold_reports if fold.get("status") == "ok"
            for row in fold.get("scenarios", []) if row.get("scenario") == key
        ]
        closed = sum(int(row.get("closed_trades", 0)) for row in rows)
        wins = sum(int(row.get("wins", 0)) for row in rows)
        net_r = round(sum(float(row.get("net_r", 0.0)) for row in rows), 5)
        gross_profit = sum(
            float(row.get("net_r", 0.0)) if float(row.get("net_r", 0.0)) > 0 else 0.0
            for row in rows
        )
        # Profit factor cannot be reconstructed from net R; recompute from fold
        # profit factor and net R is mathematically insufficient. Report a
        # conservative aggregate from per-fold gross-profit/loss estimates.
        gross_wins = gross_losses = 0.0
        for row in rows:
            pf = row.get("profit_factor_r")
            net = float(row.get("net_r", 0.0))
            if isinstance(pf, (int, float)) and pf > 0:
                loss = max(0.0, (pf * net - net) / (pf - 1)) if pf != 1 else 0.0
                gross_losses += loss
                gross_wins += loss * float(pf)
            elif net > 0:
                gross_wins += net
            elif net < 0:
                gross_losses += abs(net)
        pf_total = round(gross_wins / gross_losses, 5) if gross_losses > 0 else ("infinite" if gross_wins > 0 else None)
        expectancy = round(net_r / closed, 5) if closed else None
        combined_rows.append({
            "scenario": key,
            "label": next((row.get("label") for row in rows), key),
            "closed_trades": closed,
            "wins": wins,
            "losses": closed - wins,
            "win_rate_percent": round(wins / closed * 100, 2) if closed else None,
            "net_r": net_r,
            "expectancy_r": expectancy,
            "profit_factor_r": pf_total,
            "minimum_sample_met": closed >= 30,
            "sample_warning": "Fewer than 30 closed trades; descriptive only." if closed < 30 else None,
            "positive_folds": sum(float(row.get("net_r", 0.0)) > 0 for row in rows),
            "tested_folds": len(rows),
        })

    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": timeframe,
        "candle_count": len(candles),
        "warmup_candles": warmup_count,
        "test_candles": test_count,
        "fold_count": fold_count,
        "method": "chronological expanding warm-up followed by sequential non-overlapping OOS windows",
        "folds": fold_reports,
        "combined_out_of_sample": combined_rows,
        "interpretation_note": "Filters are fixed before testing. No parameter search or automatic strategy changes. Each fold starts flat; costs are applied per simulated trade. Combined profit factor is reconstructed from rounded fold summaries and is approximate.",
        "cost_model": {
            "spread_price": spread_price,
            "slippage_price": slippage_price,
            "commission_price_equivalent_round_turn": commission_price,
        },
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "walk_forward_strategy_comparison_only"},
    }
