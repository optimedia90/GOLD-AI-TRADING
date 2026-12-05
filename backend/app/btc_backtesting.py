"""BTCUSDT Binance-Spot historical simulator; never submits exchange orders."""
from __future__ import annotations

from typing import Any
from app.btc_strategy import generate_btc_signal


def run_btc_backtest(
    candles: list[dict[str, Any]],
    timeframe: str = "M15",
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
    fee_rate: float = 0.0,
) -> dict[str, Any]:
    """Simulate BTC signals on completed candles with next-open entries.

    Costs are explicit price units plus a round-trip fee rate. Binance Spot
    candles are indicative; this is not a Vantage CFD execution simulation.
    """
    if min(spread_price, slippage_price, fee_rate) < 0 or fee_rate >= 1:
        raise ValueError("Costs must be non-negative and fee_rate must be below 1.")
    if len(candles) < 72:
        return {
            "status": "insufficient_data", "symbol": "BTCUSDT", "timeframe": timeframe,
            "candles": len(candles), "trades": [], "metrics": {},
            "message": "At least 72 Binance candles are required.",
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }

    trades: list[dict[str, Any]] = []
    excluded_short_signals = 0
    next_available = 0
    for signal_index in range(70, len(candles) - 1):
        if signal_index < next_available:
            continue
        signal = generate_btc_signal(candles[:signal_index + 2])
        direction = signal.get("direction")
        # Binance Spot is long-only; a SELL signal cannot open a short.
        if direction == "SELL":
            excluded_short_signals += 1
            continue
        if direction != "BUY":
            continue
        sign = 1.0
        raw_entry = float(candles[signal_index + 1]["open"])
        entry = raw_entry + sign * (spread_price / 2.0 + slippage_price)
        raw_sl = float(signal["stop_loss"])
        targets = signal.get("take_profits") or []
        if not targets:
            continue
        stop = raw_sl
        target = float(targets[0]["price"])
        risk = abs(entry - stop)
        if risk <= 0 or (target - entry) * sign <= 0:
            continue

        outcome, exit_price, exit_time = "open", None, None
        exit_index = len(candles) - 1
        for index in range(signal_index + 1, len(candles)):
            candle = candles[index]
            high, low = float(candle["high"]), float(candle["low"])
            hit_sl = low <= stop if direction == "BUY" else high >= stop
            hit_tp = high >= target if direction == "BUY" else low <= target
            if hit_sl:  # conservative when SL and TP occur in the same candle
                outcome, exit_price, exit_index = "loss", stop, index
                exit_time = candle.get("time")
                break
            if hit_tp:
                outcome, exit_price, exit_index = "win", target, index
                exit_time = candle.get("time")
                break

        pnl = (exit_price - entry) * sign if exit_price is not None else None
        gross_r = pnl / risk if pnl is not None else None
        fee_cost = (entry + exit_price) * fee_rate if exit_price is not None else None
        net_pnl = pnl - fee_cost if pnl is not None and fee_cost is not None else None
        trades.append({
            "symbol": "BTCUSDT", "timeframe": timeframe, "direction": direction,
            "signal_time": signal.get("candle_time"),
            "entry_time": candles[signal_index + 1].get("time"),
            "exit_time": exit_time, "entry": round(entry, 5),
            "stop_loss": round(stop, 5), "take_profit": round(target, 5),
            "exit_price": round(exit_price, 5) if exit_price is not None else None,
            "outcome": outcome, "gross_pnl_price": round(pnl, 5) if pnl is not None else None,
            "fee_cost_price": round(fee_cost, 5) if fee_cost is not None else None,
            "net_pnl_price": round(net_pnl, 5) if net_pnl is not None else None,
            "gross_r_multiple": round(gross_r, 5) if gross_r is not None else None,
            "spread_price": spread_price, "slippage_price": slippage_price,
            "fee_rate_round_trip": fee_rate,
        })
        next_available = exit_index + 1

    closed = [t for t in trades if t["outcome"] in {"win", "loss"}]
    net_values = [float(t["net_pnl_price"] or 0.0) for t in closed]
    wins = sum(v > 0 for v in net_values)
    gross_profit = sum(v for v in net_values if v > 0)
    gross_loss = abs(sum(v for v in net_values if v < 0))
    return {
        "status": "ok", "symbol": "BTCUSDT", "timeframe": timeframe,
        "candle_count": len(candles), "first_candle_time": candles[0].get("time"),
        "last_candle_time": candles[-1].get("time"),
        "execution_model": "BTC Spot BUY-only simulation; SELL signals excluded because Spot does not open shorts; next candle open entry; adverse spread/slippage; SL before TP",
        "cost_model": {"spread_price": spread_price, "slippage_price": slippage_price,
                       "fee_rate_round_trip": fee_rate},
        "trades": trades,
        "metrics": {
            "total_signals": len(trades), "excluded_short_signals": excluded_short_signals,
            "closed_trades": len(closed),
            "open_trades": sum(t["outcome"] == "open" for t in trades),
            "wins": wins, "losses": len(closed) - wins,
            "win_rate_percent": round(wins / len(closed) * 100, 2) if closed else None,
            "net_pnl_price": round(sum(net_values), 5),
            "profit_factor": round(gross_profit / gross_loss, 5) if gross_loss else (None if not gross_profit else "infinite"),
            "metrics_basis": "closed BTCUSDT Spot simulation; TP1 only; one position at a time; price-unit P/L",
        },
        "data_source": "Binance Spot public API",
        "limitations": [
            "This is not a Vantage BTCUSD CFD backtest or execution-price simulation.",
            "Price-unit P/L is not account-currency P/L; contract size, lot size and FX conversion are not assumed.",
            "Supply realistic spread, slippage and fee assumptions before interpreting results.",
        ],
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_simulation_only"},
    }
