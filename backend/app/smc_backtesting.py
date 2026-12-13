"""Historical SMC entry-confirmation simulation; no live or broker execution."""
from __future__ import annotations

from bisect import bisect_right
from datetime import datetime, timedelta, timezone
import math
from typing import Any

from app.candle_utils import TIMEFRAME_SECONDS
from app.entry_confirmation import build_entry_confirmation
from app.signals import analyze_multi_timeframe

TIMEFRAMES = ("M5", "M15", "H1", "H4")
MAX_LOOKBACK = 300


def _utc(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _valid_history(candles: list[dict[str, Any]]) -> bool:
    previous = None
    for candle in candles:
        stamp = _utc(candle.get("time"))
        try:
            values = [float(candle[key]) for key in ("open", "high", "low", "close")]
        except (KeyError, TypeError, ValueError):
            return False
        if stamp is None or any(not math.isfinite(value) for value in values):
            return False
        open_price, high, low, close = values
        if low > min(open_price, close) or high < max(open_price, close) or low > high:
            return False
        if previous is not None and stamp <= previous:
            return False
        previous = stamp
    return True


def run_smc_backtest(
    candles_by_timeframe: dict[str, list[dict[str, Any]]],
    symbol: str = "XAUUSD",
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
) -> dict[str, Any]:
    """Test H1 BOS + liquidity sweep + OB/FVG retest with M5/M15/H1/H4 alignment.

    A setup is evaluated only after its H1 candle has closed. Entry is the next
    H1 open with adverse spread/slippage. TP2 (2R) or SL exits the full position;
    if both are touched in one OHLC candle, SL is assumed first.
    """
    if (
        not math.isfinite(spread_price)
        or not math.isfinite(slippage_price)
        or spread_price < 0
        or slippage_price < 0
    ):
        raise ValueError("Backtest spread and slippage must be finite, non-negative numbers.")
    histories = {tf: list(candles_by_timeframe.get(tf) or []) for tf in TIMEFRAMES}
    h1 = histories["H1"]
    broker = {"enabled": False, "orders_enabled": False, "mode": "historical_smc_simulation_only"}
    if any(not _valid_history(rows) for rows in histories.values() if rows):
        return {"status": "invalid_data", "message": "Historical candle rows must have ordered UTC timestamps and valid OHLC values.",
                "symbol": symbol, "timeframe": "H1", "trades": [], "metrics": {},
                "historical_only": True, "trade_ready": False, "paper_trade_created": False, "broker_execution": broker}
    if any(len(histories[tf]) < 30 for tf in TIMEFRAMES) or len(h1) < 42:
        return {"status": "insufficient_data", "message": "At least 30 candles per timeframe and 42 H1 candles are required.",
                "symbol": symbol, "timeframe": "H1", "candles_by_timeframe": {tf: len(rows) for tf, rows in histories.items()},
                "trades": [], "metrics": {}, "historical_only": True, "trade_ready": False, "broker_execution": broker}

    stamps = {tf: [_utc(row["time"]) for row in rows] for tf, rows in histories.items()}
    paper_account = {
        "status": "ok", "balance": 10000.0, "risk_percent": 0.5,
        "daily_loss_limit_percent": 2.0, "daily_loss_percent": 0.0,
        "open_positions": 0,
    }
    risk_guard = {"status": "ok", "kill_switch_enabled": False}
    trades: list[dict[str, Any]] = []
    next_available_index = 0

    for signal_index in range(40, len(h1) - 1):
        if signal_index < next_available_index:
            continue
        signal_candle = h1[signal_index]
        signal_open_time = stamps["H1"][signal_index]
        as_of = signal_open_time + timedelta(seconds=TIMEFRAME_SECONDS["H1"])
        h1_window = h1[max(0, signal_index - MAX_LOOKBACK + 1):signal_index + 1]
        mtf_window: dict[str, list[dict[str, Any]]] = {}
        for tf in TIMEFRAMES:
            end_index = bisect_right(stamps[tf], as_of - timedelta(seconds=TIMEFRAME_SECONDS[tf]))
            mtf_window[tf] = histories[tf][max(0, end_index - MAX_LOOKBACK):end_index]

        mtf = analyze_multi_timeframe(mtf_window, TIMEFRAMES)
        confirmation = build_entry_confirmation(
            h1_window, mtf, risk_guard, paper_account,
        )
        if not confirmation.get("paper_setup_eligible"):
            continue

        direction = confirmation.get("direction")
        plan = confirmation.get("plan") or {}
        reference = plan.get("entry_reference")
        stop_reference = plan.get("stop_loss")
        if direction not in {"BUY", "SELL"} or reference is None or stop_reference is None:
            continue
        next_candle = h1[signal_index + 1]
        sign = 1.0 if direction == "BUY" else -1.0
        adverse_cost = spread_price / 2.0 + slippage_price
        entry = float(next_candle["open"]) + sign * adverse_cost
        risk_distance = abs(float(reference) - float(stop_reference))
        if not risk_distance > 0:
            continue
        stop = float(stop_reference)
        if (entry - stop) * sign <= 0:
            continue
        risk_distance = abs(entry - stop)
        target = entry + sign * risk_distance * 2.0
        exit_price = None
        exit_trigger_price = None
        exit_time = None
        outcome = "open"
        exit_index = len(h1) - 1
        for index in range(signal_index + 1, len(h1)):
            candle = h1[index]
            high, low = float(candle["high"]), float(candle["low"])
            hit_stop = low <= stop if direction == "BUY" else high >= stop
            hit_target = high >= target if direction == "BUY" else low <= target
            if hit_stop:
                outcome, exit_trigger_price, exit_index = "loss", stop, index
                exit_price = stop - sign * adverse_cost
                exit_time = candle.get("time")
                break
            if hit_target:
                outcome, exit_trigger_price, exit_index = "win", target, index
                exit_price = target - sign * adverse_cost
                exit_time = candle.get("time")
                break
        pnl = ((float(exit_price) - entry) * sign) if exit_price is not None else None
        trades.append({
            "symbol": symbol, "timeframe": "H1", "direction": direction,
            "signal_time": signal_candle.get("time"), "entry_time": next_candle.get("time"),
            "exit_time": exit_time, "entry": round(entry, 5), "stop_loss": round(stop, 5),
            "take_profit": round(target, 5), "exit_trigger_price": round(exit_trigger_price, 5) if exit_trigger_price is not None else None,
            "exit_price": round(exit_price, 5) if exit_price is not None else None,
            "outcome": outcome, "pnl_points": round(pnl, 5) if pnl is not None else None,
            "risk_points": round(risk_distance, 5),
            "r_multiple": round(pnl / risk_distance, 5) if pnl is not None else None,
            "checks": confirmation.get("checks", {}),
            "entry_model": "next H1 candle open plus adverse spread/slippage",
        })
        next_available_index = exit_index + 1

    closed = [trade for trade in trades if trade["outcome"] in {"win", "loss"}]
    r_values = [float(trade["r_multiple"]) for trade in closed]
    wins = sum(value > 0 for value in r_values)
    gross_profit = sum(value for value in r_values if value > 0)
    gross_loss = abs(sum(value for value in r_values if value < 0))
    equity = peak = max_drawdown = 0.0
    for value in r_values:
        equity += value
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    metrics = {
        "total_setups": len(trades), "closed_trades": len(closed),
        "open_trades": sum(trade["outcome"] == "open" for trade in trades),
        "wins": wins, "losses": len(closed) - wins,
        "win_rate_percent": round(wins / len(closed) * 100, 2) if closed else None,
        "net_r": round(sum(r_values), 5),
        "expectancy_r": round(sum(r_values) / len(r_values), 5) if r_values else None,
        "profit_factor_r": round(gross_profit / gross_loss, 5) if gross_loss else (None if not gross_profit else "infinite"),
        "max_drawdown_r": round(max_drawdown, 5),
        "net_points": round(sum(float(t["pnl_points"]) for t in closed), 5),
        "metrics_basis": "closed H1 trades only; full exit at 2R or SL; open trades excluded",
    }
    return {
        "status": "ok", "symbol": symbol, "timeframe": "H1",
        "candles_by_timeframe": {tf: len(rows) for tf, rows in histories.items()},
        "first_candle_time": h1[0].get("time"), "last_candle_time": h1[-1].get("time"),
        "execution_model": "completed H1 SMC setup; next H1 open entry; 2R target; SL checked before TP",
        "cost_model": {"spread_price": spread_price, "slippage_price": slippage_price},
        "strategy": "BOS + directional liquidity sweep + OB/FVG retest + M5/M15/H1/H4 alignment",
        "metrics": metrics, "trades": trades,
        "risk_model": {"risk_per_trade_percent_cap": 0.5, "daily_loss_limit_percent_cap": 2.0, "account_currency_pnl": False, "daily_loss_path_simulated": False, "commission_modeled": False},
        "historical_only": True, "trade_ready": False, "paper_trade_created": False,
        "broker_execution": broker,
    }
