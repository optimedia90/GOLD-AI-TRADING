"""Fresh-quote-only SL/TP monitor for virtual paper positions.

This module only reads market quotes and updates the isolated paper ledger.
It never imports or invokes broker order functions.
"""
from __future__ import annotations

import math
from typing import Any, Callable

from app.mt5_market_data import get_tick
from app.risk_guard import serialize_paper_safety
from app.paper_trading import close_trade, list_trades, get_account, evaluate_daily_paper_risk, value_paper_trade, capture_midnight_equity


@serialize_paper_safety
def monitor_open_trades(
    symbol: str | None = None,
    slippage_price: float = 0.0,
    quote_provider: Callable[[str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one monitoring cycle; stale/unavailable quotes fail closed."""
    try:
        slippage = float(slippage_price)
    except (TypeError, ValueError):
        raise ValueError("slippage_price must be a non-negative finite number.") from None
    if not math.isfinite(slippage) or slippage < 0:
        raise ValueError("slippage_price must be a non-negative finite number.")
    if symbol is not None and (
        not isinstance(symbol, str) or not symbol.strip() or len(symbol.strip()) > 20
    ):
        raise ValueError("symbol must be 1-20 characters.")

    provider = quote_provider or get_tick
    trades = list_trades(status="open", limit=500)
    if symbol:
        normalized = symbol.strip().upper()
        trades = [trade for trade in trades if trade["symbol"].upper() == normalized]

    quotes: dict[str, dict[str, Any]] = {}
    closed: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    floating_pnl = 0.0
    valued_positions = 0
    for trade in trades:
        trade_symbol = trade["symbol"]
        if trade_symbol not in quotes:
            try:
                quotes[trade_symbol] = provider(trade_symbol)
            except Exception as exc:
                quotes[trade_symbol] = {"status": "error", "message": str(exc)}
        quote = quotes[trade_symbol]
        status = quote.get("status")
        if status != "ok":
            skipped.append({
                "trade_id": trade["id"], "symbol": trade_symbol,
                "reason": "quote_not_fresh_or_unavailable",
                "quote_status": status, "message": quote.get("message"),
            })
            continue

        try:
            bid = float(quote["bid"])
            ask = float(quote["ask"])
            age = float(quote["age_seconds"])
            spread = float(quote.get("spread", ask - bid))
        except (KeyError, TypeError, ValueError):
            bid = ask = age = spread = float("nan")
        if (
            not all(math.isfinite(value) for value in (bid, ask, age, spread))
            or bid <= 0 or ask < bid or ask <= 0
            or age < 0 or age > 120 or spread < 0
        ):
            skipped.append({
                "trade_id": trade["id"], "symbol": trade_symbol,
                "reason": "invalid_or_stale_quote",
            })
            continue

        direction = trade["direction"]
        # Positions close at the executable side: bid for BUY, ask for SELL.
        executable_price = bid if direction == "BUY" else ask
        if symbol is None and trade.get("contract_size") is not None:
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)
            if now.hour == 0 and now.minute == 0 and now.second < 5:
                try:
                    capture_midnight_equity(trade["id"], quote, provider("AUDUSD"))
                except Exception:
                    # Missing boundary evidence leaves the day blocked.
                    pass
        stop = float(trade["stop_loss"])
        target = float(trade["take_profit"])
        exit_reason = None
        if direction == "BUY":
            if executable_price <= stop:
                exit_reason = "stop_loss"
            elif executable_price >= target:
                exit_reason = "take_profit"
        else:
            if executable_price >= stop:
                exit_reason = "stop_loss"
            elif executable_price <= target:
                exit_reason = "take_profit"

        if exit_reason is None:
            points = executable_price - float(trade['entry']) if direction == 'BUY' else float(trade['entry']) - executable_price
            try:
                pnl, _ = value_paper_trade(trade, executable_price, provider)
                floating_pnl += pnl
            except ValueError as exc:
                skipped.append({"trade_id": trade["id"], "reason": "valuation_unavailable", "message": str(exc)})
                continue
            valued_positions += 1
            continue

        # close_trade expects a mid-price and applies half-spread in the adverse
        # direction. Passing the midpoint makes its simulated fill equal bid/ask.
        mid_price = (bid + ask) / 2.0
        try:
            result = close_trade(
                int(trade["id"]), mid_price, spread_price=spread,
                slippage_price=slippage, exit_reason=exit_reason, quote_provider=provider,
            )
            closed.append({
                "trade_id": trade["id"], "symbol": trade_symbol,
                "exit_reason": exit_reason, "trade": result["trade"],
                "account": result["account"],
            })
        except ValueError as exc:
            skipped.append({
                "trade_id": trade["id"], "symbol": trade_symbol,
                "reason": "close_rejected", "message": str(exc),
            })

    account = get_account()
    risk = {"status": "unavailable", "entry_allowed": False}
    if symbol is None and not skipped:
        risk = evaluate_daily_paper_risk(account, floating_pnl, valued_positions)
    return {
        "daily_risk": risk,
        "status": "ok",
        "checked_positions": len(trades),
        "closed_positions": len(closed),
        "closed": closed,
        "skipped": skipped,
        "still_open": max(0, len(trades) - len(closed) - len(skipped)),
        "monitoring_mode": "one_cycle_fresh_quote_only",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "paper_only"},
    }
