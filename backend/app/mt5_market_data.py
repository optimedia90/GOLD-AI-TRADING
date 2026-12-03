"""Read-only MetaTrader 5 market-data adapter.

Keeps one MT5 terminal session alive for the backend process to avoid the
initialize/shutdown cost on every rapid chart poll. All terminal calls are
serialized because the MetaTrader5 Python API is process-global.
This module never submits, modifies, or closes orders.
"""
from __future__ import annotations

import atexit
import hashlib
from datetime import datetime, timezone
from threading import RLock
from time import monotonic
from typing import Any

TIMEFRAME_SECONDS = {"M1": 60, "M5": 300, "M15": 900, "H1": 3600, "H4": 14400}

TIMEFRAMES = {
    "M1": "TIMEFRAME_M1",
    "M5": "TIMEFRAME_M5",
    "M15": "TIMEFRAME_M15",
    "H1": "TIMEFRAME_H1",
    "H4": "TIMEFRAME_H4",
}
DEFAULT_SYMBOL = "XAUUSD"

_mt5_lock = RLock()
_mt5_module: Any = None
_mt5_initialized = False
_last_tick_by_symbol: dict[str, dict[str, Any]] = {}
_next_initialize_at = 0.0
_initialize_backoff_seconds = 1.0


def _load_mt5():
    try:
        import MetaTrader5 as mt5
        return mt5
    except ImportError:
        return None


def _ensure_initialized(mt5: Any) -> bool:
    """Initialize once per loaded MT5 module; keep the session for process life."""
    global _mt5_module, _mt5_initialized, _next_initialize_at, _initialize_backoff_seconds
    if _mt5_module is not mt5:
        _mt5_module = mt5
        _mt5_initialized = False
    if _mt5_initialized:
        # MetaTrader5.initialize() can remain cached as successful after the
        # terminal loses its broker connection. Re-check the terminal before
        # reusing the process-global session.
        terminal_info_fn = getattr(mt5, "terminal_info", None)
        if callable(terminal_info_fn):
            try:
                terminal = terminal_info_fn()
                if terminal is not None and getattr(terminal, "connected", True) is not False:
                    _next_initialize_at = 0.0
                    _initialize_backoff_seconds = 1.0
                    return True
            except Exception:
                pass
            try:
                mt5.shutdown()
            except Exception:
                pass
            _mt5_initialized = False
        else:
            # Lightweight test doubles and compatible adapters may not expose
            # terminal_info; preserve the previous initialized-session path.
            return True

    now = monotonic()
    if now < _next_initialize_at:
        return False

    try:
        _mt5_initialized = bool(mt5.initialize())
    except Exception:
        _mt5_initialized = False

    if not _mt5_initialized:
        _next_initialize_at = now + _initialize_backoff_seconds
        _initialize_backoff_seconds = min(30.0, _initialize_backoff_seconds * 2.0)
        return False

    _next_initialize_at = 0.0
    _initialize_backoff_seconds = 1.0

    terminal_info_fn = getattr(mt5, "terminal_info", None)
    if callable(terminal_info_fn):
        try:
            terminal = terminal_info_fn()
            if terminal is None or getattr(terminal, "connected", True) is False:
                _mt5_initialized = False
                return False
        except Exception:
            _mt5_initialized = False
            return False

    return True


def _shutdown_mt5() -> None:
    global _mt5_initialized
    with _mt5_lock:
        if _mt5_initialized and _mt5_module is not None:
            try:
                _mt5_module.shutdown()
            except Exception:
                pass
        _mt5_initialized = False


atexit.register(_shutdown_mt5)


def _last_tick_health(symbol: str = DEFAULT_SYMBOL) -> dict[str, Any]:
    previous = _last_tick_by_symbol.get(symbol)
    if not previous:
        return {"status": "no_tick_yet", "symbol": symbol, "tick_age_ms": None, "last_tick_time": None}
    try:
        tick_time = datetime.fromisoformat(str(previous["time"]))
        if tick_time.tzinfo is None:
            tick_time = tick_time.replace(tzinfo=timezone.utc)
        raw_age_ms = int((datetime.now(timezone.utc) - tick_time).total_seconds() * 1000)
        age_ms = max(0, raw_age_ms)
        timestamp_suspect = raw_age_ms < -5000
    except (KeyError, TypeError, ValueError):
        return {"status": "unknown", "symbol": symbol, "tick_age_ms": None, "last_tick_time": None}
    return {
        "status": "stale" if age_ms > 5000 or timestamp_suspect else "live",
        "symbol": symbol,
        "tick_age_ms": age_ms,
        "timestamp_suspect": timestamp_suspect,
        "last_tick_time": previous.get("time"),
    }


def connection_status() -> dict[str, Any]:
    mt5 = _load_mt5()
    if mt5 is None:
        return {
            "status": "not_installed",
            "provider": "MetaTrader 5",
            "message": "Install the MetaTrader5 Python package in the backend virtual environment.",
        }

    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {
                    "status": "not_connected",
                    "provider": "MetaTrader 5",
                    "message": str(mt5.last_error()),
                    "connected": False,
                    "default_symbol": DEFAULT_SYMBOL,
                    "tick_feed": _last_tick_health(DEFAULT_SYMBOL),
                }
            terminal = mt5.terminal_info()
            account = mt5.account_info()
            if terminal is None or account is None:
                return {
                    "status": "terminal_ready",
                    "provider": "MetaTrader 5",
                    "message": "Terminal initialized; account session is not available.",
                    "connected": False,
                }
            terminal_connected = bool(getattr(terminal, "connected", False))
            if not terminal_connected:
                return {
                    "status": "not_connected",
                    "provider": "MetaTrader 5",
                    "message": "MT5 terminal is open but is not connected to the broker server.",
                    "server": getattr(account, "server", None),
                    "connected": False,
                }
            symbol_info = mt5.symbol_info(DEFAULT_SYMBOL)
            tick_health = _last_tick_health(DEFAULT_SYMBOL)
            return {
                "status": "connected",
                "provider": "MetaTrader 5",
                "message": "Read-only market data connection is ready.",
                "server": getattr(account, "server", None),
                "connected": True,
                "default_symbol": DEFAULT_SYMBOL,
                "symbol_available": symbol_info is not None,
                "tick_feed": tick_health,
            }
        except Exception as exc:
            return {
                "status": "error",
                "provider": "MetaTrader 5",
                "message": str(exc),
                "connected": False,
            }


def get_candles(symbol: str, timeframe: str, count: int) -> dict[str, Any]:
    mt5 = _load_mt5()
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed.", "candles": []}
    if timeframe not in TIMEFRAMES:
        return {"status": "invalid_timeframe", "message": "Unsupported timeframe.", "candles": []}

    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {"status": "not_connected", "message": str(mt5.last_error()), "candles": []}
            timeframe_constant = getattr(mt5, TIMEFRAMES[timeframe])
            if not mt5.symbol_select(symbol, True):
                return {
                    "status": "symbol_unavailable",
                    "message": f"Symbol {symbol} is not available in Market Watch. Check the broker's exact symbol name.",
                    "candles": [],
                }
            rates = mt5.copy_rates_from_pos(symbol, timeframe_constant, 0, count)
            if rates is None:
                return {"status": "data_unavailable", "message": str(mt5.last_error()), "candles": []}
            # MT5 position results are normalized by epoch; deduplicate defensively.
            by_time: dict[int, dict[str, Any]] = {}
            for row in rates:
                stamp = int(row["time"])
                by_time[stamp] = {
                    "time": datetime.fromtimestamp(stamp, tz=timezone.utc).isoformat(),
                    "open": float(row["open"]), "high": float(row["high"]),
                    "low": float(row["low"]), "close": float(row["close"]),
                    "tick_volume": int(row["tick_volume"]), "spread": int(row["spread"]),
                    "real_volume": int(row["real_volume"]),
                }
            candles = [by_time[key] for key in sorted(by_time)]
            now_epoch = datetime.now(timezone.utc).timestamp()
            seconds = TIMEFRAME_SECONDS[timeframe]
            for index, candle in enumerate(candles):
                open_epoch = int(datetime.fromisoformat(candle["time"]).timestamp())
                candle["is_closed"] = open_epoch + seconds <= now_epoch
                candle["is_current"] = not candle["is_closed"] and index == len(candles) - 1
            gaps = sum(
                1 for left, right in zip(candles, candles[1:])
                if (datetime.fromisoformat(right["time"]) - datetime.fromisoformat(left["time"])).total_seconds() > seconds * 1.5
            )
            latest_age_ms = (
                max(0, int((now_epoch - (int(datetime.fromisoformat(candles[-1]["time"]).timestamp()) + seconds)) * 1000))
                if candles else None
            )
            candle_feed_status = "stale" if latest_age_ms is not None and latest_age_ms > seconds * 2500 else "live"
            return {
                "status": "ok" if candles else "empty", "symbol": symbol, "timeframe": timeframe,
                "count": len(candles), "source": "MetaTrader 5 terminal", "timezone": "UTC",
                "latest_candle_age_ms": latest_age_ms, "candle_feed_status": candle_feed_status,
                "duplicate_count_removed": len(rates) - len(candles), "gap_count": gaps,
                "gap_note": "Large time gaps can represent normal broker market closures.",
                "first_candle_time": candles[0]["time"] if candles else None,
                "last_candle_time": candles[-1]["time"] if candles else None,
                "forming_candle": candles[-1] if candles and not candles[-1]["is_closed"] else None,
                "candles": candles,
            }
        except Exception as exc:
            return {"status": "error", "message": str(exc), "candles": []}


def get_historical_candles(
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Fetch a bounded UTC date range from MT5; read-only and chronologically normalized."""
    if timeframe not in TIMEFRAMES:
        return {"status": "invalid_timeframe", "message": "Unsupported timeframe.", "candles": []}
    if start.tzinfo is None or end.tzinfo is None:
        return {"status": "invalid_date_range", "message": "start and end must be timezone-aware.", "candles": []}
    start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    if start_utc >= end_utc:
        return {"status": "invalid_date_range", "message": "start must be earlier than end.", "candles": []}

    mt5 = _load_mt5()
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed.", "candles": []}

    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {"status": "not_connected", "message": str(mt5.last_error()), "candles": []}
            if not mt5.symbol_select(symbol, True):
                return {
                    "status": "symbol_unavailable",
                    "message": f"Symbol {symbol} is not available in Market Watch. Check the broker's exact symbol name.",
                    "candles": [],
                }
            rates = mt5.copy_rates_range(
                symbol, getattr(mt5, TIMEFRAMES[timeframe]), start_utc, end_utc
            )
            if rates is None:
                return {"status": "data_unavailable", "message": str(mt5.last_error()), "candles": []}
            by_time: dict[int, dict[str, Any]] = {}
            for row in rates:
                stamp = int(row["time"])
                by_time[stamp] = {
                    "time": datetime.fromtimestamp(stamp, tz=timezone.utc).isoformat(),
                    "open": float(row["open"]), "high": float(row["high"]),
                    "low": float(row["low"]), "close": float(row["close"]),
                    "tick_volume": int(row["tick_volume"]), "spread": int(row["spread"]),
                    "real_volume": int(row["real_volume"]),
                }
            candles = [by_time[key] for key in sorted(by_time)]
            now_epoch = datetime.now(timezone.utc).timestamp()
            seconds = TIMEFRAME_SECONDS[timeframe]
            for index, candle in enumerate(candles):
                open_epoch = int(datetime.fromisoformat(candle["time"]).timestamp())
                candle["is_closed"] = open_epoch + seconds <= now_epoch
                candle["is_current"] = not candle["is_closed"] and index == len(candles) - 1
            gaps = sum(
                1 for left, right in zip(candles, candles[1:])
                if (datetime.fromisoformat(right["time"]) - datetime.fromisoformat(left["time"])).total_seconds() > seconds * 1.5
            )
            return {
                "status": "ok" if candles else "empty",
                "symbol": symbol, "timeframe": timeframe, "count": len(candles),
                "source": "MetaTrader 5 terminal", "timezone": "UTC",
                "duplicate_count_removed": len(rates) - len(candles), "gap_count": gaps,
                "gap_note": "Large time gaps can represent normal broker market closures.",
                "requested_start": start_utc.isoformat(), "requested_end": end_utc.isoformat(),
                "first_candle_time": candles[0]["time"] if candles else None,
                "last_candle_time": candles[-1]["time"] if candles else None,
                "forming_candle": candles[-1] if candles and not candles[-1]["is_closed"] else None,
                "candles": candles,
            }
        except Exception as exc:
            return {"status": "error", "message": str(exc), "candles": []}



def get_symbol_specification(symbol: str) -> dict[str, Any]:
    """Read broker symbol contract/volume specifications; never trades."""
    mt5 = _load_mt5()
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed."}
    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {"status": "not_connected", "message": str(mt5.last_error())}
            if not mt5.symbol_select(symbol, True):
                return {"status": "symbol_unavailable", "message": f"Symbol {symbol} is not available in Market Watch."}
            info = mt5.symbol_info(symbol)
            if info is None:
                return {"status": "data_unavailable", "message": str(mt5.last_error())}
            def number(name: str, default: float = 0.0) -> float:
                try:
                    return float(getattr(info, name, default) or default)
                except (TypeError, ValueError):
                    return default
            point = number("point")
            tick_size = number("trade_tick_size")
            tick_value = number("trade_tick_value")
            tick_profit = number("trade_tick_value_profit", tick_value) or tick_value
            tick_loss = number("trade_tick_value_loss", tick_value) or tick_value
            conservative_tick_value = abs(tick_loss or tick_value or tick_profit)
            value_per_point = conservative_tick_value * point / tick_size if point > 0 and tick_size > 0 and conservative_tick_value > 0 else None
            return {
                "status": "ok" if value_per_point is not None else "incomplete_specification",
                "symbol": symbol, "digits": int(number("digits")), "point": point or None,
                "trade_tick_size": tick_size or None, "trade_tick_value": tick_value or None,
                "trade_tick_value_profit": tick_profit or None, "trade_tick_value_loss": tick_loss or None,
                "value_per_point_per_lot": value_per_point, "volume_min": number("volume_min") or None,
                "volume_max": number("volume_max") or None, "volume_step": number("volume_step") or None,
                "contract_size": number("trade_contract_size") or None,
                "currency_base": getattr(info, "currency_base", None),
                "currency_profit": getattr(info, "currency_profit", None),
                "currency_margin": getattr(info, "currency_margin", None),
                "trade_mode": getattr(info, "trade_mode", None), "source": "MetaTrader 5 symbol_info",
                "value_note": "Derived from broker tick values and tick size; verify account-currency conversion and contract details.",
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
            }
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

def get_tick(symbol: str) -> dict[str, Any]:
    """Return the latest broker quote using the persistent read-only MT5 session."""
    mt5 = _load_mt5()
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed."}
    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {"status": "not_connected", "message": str(mt5.last_error())}
            if not mt5.symbol_select(symbol, True):
                return {
                    "status": "symbol_unavailable",
                    "message": f"Symbol {symbol} is not available in Market Watch.",
                }
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                return {"status": "data_unavailable", "message": str(mt5.last_error())}
            bid = float(tick.bid or 0.0)
            ask = float(tick.ask or 0.0)
            last = float(getattr(tick, "last", 0.0) or 0.0)
            # OTC FX/metal feeds commonly leave last=0; use the bid as the chart price.
            price = last if last > 0 else bid
            if price <= 0:
                return {"status": "data_unavailable", "message": "MT5 returned an empty bid/ask quote."}
            time_msc = int(getattr(tick, "time_msc", 0) or 0)
            timestamp = time_msc / 1000 if time_msc > 0 else int(tick.time)
            tick_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
            raw_age_ms = int((datetime.now(timezone.utc) - tick_time).total_seconds() * 1000)
            age_ms = max(0, raw_age_ms)
            timestamp_suspect = raw_age_ms < -5000
            feed_state = "stale" if age_ms > 5000 or timestamp_suspect else "live"
            result = {
                "status": "ok", "symbol": symbol, "price": price,
                "bid": bid, "ask": ask, "spread": round(ask - bid, 10) if bid and ask else None,
                "time": tick_time.isoformat(),
                "time_msc": time_msc or None,
                "tick_age_ms": age_ms,
                "feed_status": feed_state,
                "is_stale": feed_state == "stale",
                "timestamp_suspect": timestamp_suspect,
                "source": "MetaTrader 5 terminal",
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
            }
            _last_tick_by_symbol[symbol] = {
                "time": tick_time.isoformat(), "time_msc": time_msc or None,
                "tick_age_ms": age_ms, "feed_status": feed_state,
            }
            return result
        except Exception as exc:
            return {"status": "error", "message": str(exc)}



def get_account_snapshot() -> dict[str, Any]:
    """Read account balance/equity/margin from the active MT5 session; never trades."""
    mt5 = _load_mt5()
    if mt5 is None:
        return {
            "status": "unavailable",
            "message": "MetaTrader5 package is not installed.",
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
        }
    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {
                    "status": "not_connected", "message": str(mt5.last_error()),
                    "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
                }
            account = mt5.account_info()
            if account is None:
                return {
                    "status": "account_unavailable", "message": str(mt5.last_error()),
                    "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
                }

            def number(name: str) -> float | None:
                value = getattr(account, name, None)
                try:
                    return float(value) if value is not None else None
                except (TypeError, ValueError):
                    return None

            balance = number("balance")
            equity = number("equity")
            floating_profit = number("profit")
            margin = number("margin")
            margin_free = number("margin_free")
            margin_level = number("margin_level")
            now_utc = datetime.now(timezone.utc)
            day_start_utc = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
            daily_realized_pnl = None
            daily_deals_count = None
            daily_pnl_error = None
            weekly_realized_pnl = None
            weekly_deals_count = None
            weekly_pnl_error = None
            week_start_utc = (now_utc - __import__("datetime").timedelta(days=now_utc.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
            def _deal_net(deals: Any) -> float:
                return sum(
                    float(getattr(deal, "profit", 0.0) or 0.0)
                    + float(getattr(deal, "commission", 0.0) or 0.0)
                    + float(getattr(deal, "swap", 0.0) or 0.0)
                    + float(getattr(deal, "fee", 0.0) or 0.0)
                    for deal in deals
                )
            try:
                deals = mt5.history_deals_get(day_start_utc, now_utc)
                if deals is not None:
                    daily_deals_count = len(deals)
                    daily_realized_pnl = round(_deal_net(deals), 2)
                else:
                    daily_pnl_error = str(mt5.last_error())
            except Exception as history_exc:
                daily_pnl_error = str(history_exc)
            try:
                week_deals = mt5.history_deals_get(week_start_utc, now_utc)
                if week_deals is not None:
                    weekly_deals_count = len(week_deals)
                    weekly_realized_pnl = round(_deal_net(week_deals), 2)
                else:
                    weekly_pnl_error = str(mt5.last_error())
            except Exception as history_exc:
                weekly_pnl_error = str(history_exc)
            day_start_balance = (
                round(balance - daily_realized_pnl, 2)
                if balance is not None and daily_realized_pnl is not None else None
            )
            daily_total_pnl = (
                round(daily_realized_pnl + floating_profit, 2)
                if daily_realized_pnl is not None and floating_profit is not None else None
            )
            daily_loss_percent = (
                round(max(0.0, -daily_total_pnl) / day_start_balance * 100, 4)
                if daily_total_pnl is not None and day_start_balance is not None and day_start_balance > 0 else None
            )
            week_start_balance = (
                round(balance - weekly_realized_pnl, 2)
                if balance is not None and weekly_realized_pnl is not None else None
            )
            weekly_total_pnl = (
                round(weekly_realized_pnl + floating_profit, 2)
                if weekly_realized_pnl is not None and floating_profit is not None else None
            )
            weekly_loss_percent = (
                round(max(0.0, -weekly_total_pnl) / week_start_balance * 100, 4)
                if weekly_total_pnl is not None and week_start_balance is not None and week_start_balance > 0 else None
            )
            return {
                "status": "ok",
                "source": "MetaTrader 5 account_info",
                "currency": getattr(account, "currency", None),
                "tracking_account_key": hashlib.sha256((str(getattr(account, "server", "") or "") + "|" + str(getattr(account, "login", "") or "")).encode("utf-8")).hexdigest(),
                "server": getattr(account, "server", None),
                "balance": balance,
                "equity": equity,
                "floating_profit": floating_profit,
                "daily_realized_pnl": daily_realized_pnl,
                "daily_deals_count": daily_deals_count,
                "daily_total_pnl": daily_total_pnl,
                "day_start_balance_estimate": day_start_balance,
                "daily_loss_percent_estimate": daily_loss_percent,
                "daily_pnl_error": daily_pnl_error,
                "weekly_realized_pnl": weekly_realized_pnl,
                "weekly_deals_count": weekly_deals_count,
                "weekly_total_pnl": weekly_total_pnl,
                "week_start_balance_estimate": week_start_balance,
                "weekly_loss_percent_estimate": weekly_loss_percent,
                "weekly_pnl_error": weekly_pnl_error,
                "weekly_pnl_timezone": "UTC",
                "daily_pnl_timezone": "UTC",
                "margin_used": margin,
                "free_margin": margin_free,
                "margin_level_percent": margin_level,
                "leverage": int(getattr(account, "leverage", 0) or 0) or None,
                "snapshot_time": datetime.now(timezone.utc).isoformat(),
                "data_note": "Live account snapshot. Floating P/L is broker-reported account-currency value.",
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
            }
        except Exception as exc:
            return {
                "status": "error", "message": str(exc),
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
            }

def get_closed_trade_streak(lookback_days: int = 365) -> dict[str, Any]:
    """Calculate the current loss streak from completed broker positions, not signal outcomes."""
    mt5 = _load_mt5()
    safe = {"broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"}}
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed.", **safe}
    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {"status": "not_connected", "message": str(mt5.last_error()), **safe}
            now = datetime.now(timezone.utc)
            start = now - __import__("datetime").timedelta(days=lookback_days)
            deals = mt5.history_deals_get(start, now)
            if deals is None:
                return {"status": "data_unavailable", "message": str(mt5.last_error()), **safe}
            positions_now = mt5.positions_get()
            if positions_now is None:
                return {"status": "data_unavailable", "message": "Open positions could not be read to distinguish partial closes.", **safe}
            open_ids = {int(getattr(p, "identifier", getattr(p, "ticket", 0)) or 0) for p in positions_now}
            grouped: dict[int, dict[str, Any]] = {}
            entry_out = int(getattr(mt5, "DEAL_ENTRY_OUT", 1))
            entry_out_by = int(getattr(mt5, "DEAL_ENTRY_OUT_BY", 3))
            for deal in deals:
                position_id = int(getattr(deal, "position_id", 0) or 0)
                if not position_id:
                    continue
                row = grouped.setdefault(position_id, {"net_pnl": 0.0, "closed_at": None, "has_exit": False})
                row["net_pnl"] += (
                    float(getattr(deal, "profit", 0.0) or 0.0)
                    + float(getattr(deal, "commission", 0.0) or 0.0)
                    + float(getattr(deal, "swap", 0.0) or 0.0)
                    + float(getattr(deal, "fee", 0.0) or 0.0)
                )
                if int(getattr(deal, "entry", -1)) in {entry_out, entry_out_by}:
                    row["has_exit"] = True
                    stamp = int(getattr(deal, "time", 0) or 0)
                    row["closed_at"] = max(stamp, int(row["closed_at"] or 0))
            closed = []
            for position_id, row in grouped.items():
                if row["has_exit"] and position_id not in open_ids and row["closed_at"]:
                    closed.append({
                        "position_id": position_id,
                        "net_pnl": round(float(row["net_pnl"]), 8),
                        "closed_at": datetime.fromtimestamp(int(row["closed_at"]), tz=timezone.utc).isoformat(),
                    })
            closed.sort(key=lambda item: item["closed_at"])
            current_streak = 0
            for trade in reversed(closed):
                if trade["net_pnl"] < 0:
                    current_streak += 1
                else:
                    break
            return {
                "status": "ok" if closed else "insufficient_history",
                "current_consecutive_losses": current_streak if closed else None,
                "closed_positions_analyzed": len(closed),
                "lookback_days": lookback_days,
                "latest_closed_at": closed[-1]["closed_at"] if closed else None,
                "basis": "Broker history grouped by position ID; net P/L includes profit, commission, swap and fee. Partial positions still open are excluded.",
                **safe,
            }
        except Exception as exc:
            return {"status": "error", "message": str(exc), **safe}


def get_open_positions() -> dict[str, Any]:
    """Read open MT5 positions for exposure diagnostics; never changes positions."""
    mt5 = _load_mt5()
    safe = {"broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"}}
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed.", **safe}
    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {"status": "not_connected", "message": str(mt5.last_error()), **safe}
            rows = mt5.positions_get()
            if rows is None:
                return {"status": "data_unavailable", "message": str(mt5.last_error()), **safe}
            positions = []
            for p in rows:
                positions.append({
                    "ticket": int(getattr(p, "ticket", 0) or 0),
                    "symbol": str(getattr(p, "symbol", "")),
                    "type": int(getattr(p, "type", -1)),
                    "volume": float(getattr(p, "volume", 0.0) or 0.0),
                    "price_open": float(getattr(p, "price_open", 0.0) or 0.0),
                    "price_current": float(getattr(p, "price_current", 0.0) or 0.0),
                    "sl": float(getattr(p, "sl", 0.0) or 0.0),
                    "tp": float(getattr(p, "tp", 0.0) or 0.0),
                    "profit": float(getattr(p, "profit", 0.0) or 0.0),
                    "swap": float(getattr(p, "swap", 0.0) or 0.0),
                    "time": int(getattr(p, "time", 0) or 0),
                    "comment": str(getattr(p, "comment", "") or ""),
                })
            return {"status": "ok", "count": len(positions), "positions": positions,
                    "source": "MetaTrader5 positions_get", **safe}
        except Exception as exc:
            return {"status": "error", "message": str(exc), **safe}
