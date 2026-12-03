"""Extended Phase 4 validation and risk diagnostics; simulation only."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.phase4_backtesting import _simulate, run_phase4_backtest


def build_trade_risk_diagnostics(trades: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [t for t in trades if t.get("outcome") in {"win", "loss"}]
    closed.sort(key=lambda t: str(t.get("exit_time") or ""))
    current_win = current_loss = max_win = max_loss = 0
    daily: dict[str, float] = defaultdict(float)
    for trade in closed:
        value = float(trade.get("r_multiple") or 0.0)
        stamp = str(trade.get("exit_time") or "")[:10]
        if stamp:
            daily[stamp] += value
        if value > 0:
            current_win += 1
            current_loss = 0
        elif value < 0:
            current_loss += 1
            current_win = 0
        else:
            current_win = current_loss = 0
        max_win = max(max_win, current_win)
        max_loss = max(max_loss, current_loss)
    daily_values = list(daily.values())
    return {
        "max_consecutive_wins": max_win,
        "max_consecutive_losses": max_loss,
        "trading_days_with_closed_trades": len(daily),
        "worst_daily_net_r": round(min(daily_values), 6) if daily_values else None,
        "best_daily_net_r": round(max(daily_values), 6) if daily_values else None,
        "negative_days": sum(value < 0 for value in daily_values),
        "daily_net_r": [
            {"date_utc": day, "net_r": round(value, 6)}
            for day, value in sorted(daily.items())
        ],
        "timezone": "UTC",
        "note": "Daily values aggregate closed-trade R by UTC exit date; they are not account-currency daily equity drawdown.",
    }


def build_phase4_validation_report(
    candles: list[dict[str, Any]], *, symbol: str, timeframe: str,
    spread_price: float, slippage_price: float, commission_price: float,
    swap_long_price_per_lot: float, swap_short_price_per_lot: float,
    lot_size: float, max_open_trades: int, monte_carlo_simulations: int,
) -> dict[str, Any]:
    configs = [
        ("fixed_stop", False, False),
        ("break_even_only", True, False),
        ("trailing_only", False, True),
        ("break_even_and_trailing", True, True),
    ]
    comparisons = []
    for name, break_even, trailing in configs:
        report = _simulate(
            candles, symbol=symbol, timeframe=timeframe,
            spread_price=spread_price, slippage_price=slippage_price,
            commission_price=commission_price,
            swap_long_price_per_lot=swap_long_price_per_lot,
            swap_short_price_per_lot=swap_short_price_per_lot,
            lot_size=lot_size, max_open_trades=max_open_trades,
            break_even=break_even, trailing=trailing,
            trailing_atr_multiple=1.0,
        )
        comparisons.append({
            "configuration": name,
            "parameters": {"break_even": break_even, "trailing_stop": trailing,
                           "trailing_atr_multiple": 1.0},
            "metrics": report.get("metrics", {}),
            "risk_diagnostics": build_trade_risk_diagnostics(report.get("trades", [])),
        })
    baseline = run_phase4_backtest(
        candles, symbol=symbol, timeframe=timeframe,
        spread_price=spread_price, slippage_price=slippage_price,
        commission_price=commission_price,
        swap_long_price_per_lot=swap_long_price_per_lot,
        swap_short_price_per_lot=swap_short_price_per_lot,
        lot_size=lot_size, max_open_trades=max_open_trades,
        monte_carlo_simulations=monte_carlo_simulations,
    )
    return {
        "status": baseline.get("status", "unavailable"),
        "symbol": symbol, "timeframe": timeframe,
        "candle_count": len(candles),
        "baseline": {
            "metrics": baseline.get("metrics", {}),
            "risk_diagnostics": build_trade_risk_diagnostics(baseline.get("trades", [])),
            "monte_carlo": baseline.get("monte_carlo", {}),
        },
        "management_comparison": comparisons,
        "comparison_policy": "Four predeclared management configurations are reported side-by-side; this endpoint does not select a winner.",
        "cost_model": baseline.get("cost_model", {}),
        "broker_execution": {"enabled": False, "orders_enabled": False,
                             "mode": "historical_validation_only"},
    }
