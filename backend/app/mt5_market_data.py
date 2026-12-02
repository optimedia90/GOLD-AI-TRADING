"""Read-only MetaTrader 5 market-data adapter.

This module never submits, modifies, or closes orders. It only reads terminal
connection state and historical candles from a locally installed MT5 terminal.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


TIMEFRAMES = {
    "M1": "TIMEFRAME_M1",
    "M5": "TIMEFRAME_M5",
    "M15": "TIMEFRAME_M15",
    "H1": "TIMEFRAME_H1",
    "H4": "TIMEFRAME_H4",
}
DEFAULT_SYMBOL = "XAUUSD"


def _load_mt5():
    try:
        import MetaTrader5 as mt5
        return mt5
    except ImportError:
        return None


def connection_status() -> dict[str, Any]:
    mt5 = _load_mt5()
    if mt5 is None:
        return {
            "status": "not_installed",
            "provider": "MetaTrader 5",
            "message": "Install the MetaTrader5 Python package in the backend virtual environment.",
        }

    initialized = False
    try:
        initialized = bool(mt5.initialize())
        if not initialized:
            return {
                "status": "not_connected",
                "provider": "MetaTrader 5",
                "message": str(mt5.last_error()),
            }
        terminal = mt5.terminal_info()
        account = mt5.account_info()
        if terminal is None or account is None:
            return {
                "status": "terminal_ready",
                "provider": "MetaTrader 5",
                "message": "Terminal initialized; account session is not available.",
            }
        return {
            "status": "connected",
            "provider": "MetaTrader 5",
            "message": "Read-only market data connection is ready.",
            "server": getattr(account, "server", None),
            "connected": bool(getattr(terminal, "connected", False)),
        }
    except Exception as exc:
        return {
            "status": "error",
            "provider": "MetaTrader 5",
            "message": str(exc),
        }
    finally:
        if initialized:
            mt5.shutdown()


def get_candles(symbol: str, timeframe: str, count: int) -> dict[str, Any]:
    mt5 = _load_mt5()
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed.", "candles": []}

    initialized = False
    try:
        initialized = bool(mt5.initialize())
        if not initialized:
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

        candles = []
        for row in rates:
            candles.append({
                "time": datetime.fromtimestamp(int(row["time"]), tz=timezone.utc).isoformat(),
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "tick_volume": int(row["tick_volume"]),
                "spread": int(row["spread"]),
                "real_volume": int(row["real_volume"]),
            })
        return {
            "status": "ok",
            "symbol": symbol,
            "timeframe": timeframe,
            "count": len(candles),
            "source": "MetaTrader 5 terminal",
            "candles": candles,
        }
    except Exception as exc:
        return {"status": "error", "message": str(exc), "candles": []}
    finally:
        if initialized:
            mt5.shutdown()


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

    initialized = False
    try:
        initialized = bool(mt5.initialize())
        if not initialized:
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

        # MT5 returns epoch seconds. Sort and deduplicate timestamps defensively.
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
        return {
            "status": "ok" if candles else "empty",
            "symbol": symbol, "timeframe": timeframe, "count": len(candles),
            "source": "MetaTrader 5 terminal",
            "timezone": "UTC",
            "requested_start": start_utc.isoformat(),
            "requested_end": end_utc.isoformat(),
            "first_candle_time": candles[0]["time"] if candles else None,
            "last_candle_time": candles[-1]["time"] if candles else None,
            "candles": candles,
        }
    except Exception as exc:
        return {"status": "error", "message": str(exc), "candles": []}
    finally:
        if initialized:
            mt5.shutdown()
