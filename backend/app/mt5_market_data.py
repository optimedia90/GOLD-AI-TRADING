"""Read-only MetaTrader 5 market-data adapter.

Keeps one MT5 terminal session alive for the backend process to avoid the
initialize/shutdown cost on every rapid chart poll. All terminal calls are
serialized because the MetaTrader5 Python API is process-global.
This module never submits, modifies, or closes orders.
"""
from __future__ import annotations

import atexit
import math
import os
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Any

TIMEFRAMES = {
    "M1": "TIMEFRAME_M1",
    "M5": "TIMEFRAME_M5",
    "M15": "TIMEFRAME_M15",
    "H1": "TIMEFRAME_H1",
    "H4": "TIMEFRAME_H4",
    "D1": "TIMEFRAME_D1",
}
DEFAULT_SYMBOL = "XAUUSD"


def _get_mt5_server_utc_offset_seconds() -> int:
    """Verified offset where MT5 server time = UTC + offset."""
    raw = os.getenv("MT5_SERVER_UTC_OFFSET_SECONDS", "0").strip()
    try:
        offset = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "MT5_SERVER_UTC_OFFSET_SECONDS must be an integer number of seconds."
        ) from exc
    if abs(offset) > 86400:
        raise ValueError(
            "MT5_SERVER_UTC_OFFSET_SECONDS must be between -86400 and 86400."
        )
    return offset


_mt5_lock = RLock()
_mt5_module: Any = None
_mt5_initialized = False


def _load_mt5():
    try:
        import MetaTrader5 as mt5
        return mt5
    except ImportError:
        return None


def _ensure_initialized(mt5: Any) -> bool:
    """Keep a healthy terminal session and attempt one reconnect after a drop."""
    global _mt5_module, _mt5_initialized
    if _mt5_module is not mt5:
        _mt5_module = mt5
        _mt5_initialized = False

    terminal_info = getattr(mt5, "terminal_info", None)
    if _mt5_initialized:
        # The official MT5 API can remain initialized after the terminal loses
        # its broker connection. Do not equate initialize() with a live feed.
        if not callable(terminal_info):
            return True
        try:
            terminal = terminal_info()
            if terminal is not None and bool(getattr(terminal, "connected", False)):
                return True
        except Exception:
            pass
        try:
            mt5.shutdown()
        except Exception:
            pass
        _mt5_initialized = False

    try:
        _mt5_initialized = bool(mt5.initialize())
        if not _mt5_initialized:
            return False
        if callable(terminal_info):
            terminal = terminal_info()
            if terminal is None or not bool(getattr(terminal, "connected", False)):
                # initialize() can succeed while the terminal is still
                # disconnected. Tear down that half-open session so the next
                # request can make a genuine fresh initialization attempt.
                try:
                    mt5.shutdown()
                except Exception:
                    pass
                _mt5_initialized = False
                return False
        return True
    except Exception:
        if _mt5_initialized:
            try:
                mt5.shutdown()
            except Exception:
                pass
        _mt5_initialized = False
        return False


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
                }
            terminal = mt5.terminal_info()
            account = mt5.account_info()
            if terminal is None:
                return {
                    "status": "not_connected",
                    "provider": "MetaTrader 5",
                    "message": "MT5 terminal information is unavailable.",
                    "connected": False,
                }
            if not bool(getattr(terminal, "connected", False)):
                return {
                    "status": "not_connected",
                    "provider": "MetaTrader 5",
                    "message": "MT5 terminal is initialized but not connected to the broker.",
                    "connected": False,
                    "server": getattr(account, "server", None) if account is not None else None,
                }
            if account is None:
                return {
                    "status": "terminal_ready",
                    "provider": "MetaTrader 5",
                    "message": "Terminal is connected; account information is unavailable.",
                    "connected": True,
                }
            return {
                "status": "connected",
                "provider": "MetaTrader 5",
                "message": "Read-only market data connection is ready.",
                "server": getattr(account, "server", None),
                "connected": True,
            }
        except Exception as exc:
            return {"status": "error", "provider": "MetaTrader 5", "message": str(exc)}


def get_candles(symbol: str, timeframe: str, count: int) -> dict[str, Any]:
    mt5 = _load_mt5()
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed.", "candles": []}
    if timeframe not in TIMEFRAMES:
        return {"status": "invalid_timeframe", "message": "Unsupported timeframe.", "candles": []}

    server_offset_seconds = _get_mt5_server_utc_offset_seconds()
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
            by_time: dict[int, dict[str, Any]] = {}
            for row in rates:
                stamp = int(row["time"])
                ohlc = {
                    "open": float(row["open"]), "high": float(row["high"]),
                    "low": float(row["low"]), "close": float(row["close"]),
                }
                if not all(math.isfinite(value) and value > 0 for value in ohlc.values()):
                    return {"status": "invalid_data", "message": "MT5 returned non-finite or non-positive OHLC values.", "candles": []}
                if (
                    ohlc["high"] < max(ohlc["open"], ohlc["close"], ohlc["low"])
                    or ohlc["low"] > min(ohlc["open"], ohlc["close"], ohlc["high"])
                ):
                    return {"status": "invalid_data", "message": "MT5 returned inconsistent OHLC values.", "candles": []}
                utc_stamp = stamp - server_offset_seconds
                if utc_stamp <= 0 or utc_stamp > datetime.now(timezone.utc).timestamp():
                    return {"status": "invalid_data", "message": "MT5 candle timestamp is invalid or in the future.", "candles": []}
                by_time[stamp] = {
                    "time": datetime.fromtimestamp(utc_stamp, tz=timezone.utc).isoformat(),
                    **ohlc,
                    "tick_volume": int(row["tick_volume"]), "spread": int(row["spread"]),
                    "real_volume": int(row["real_volume"]),
                }
            candles = [by_time[key] for key in sorted(by_time)]
            return {
                "status": "ok" if candles else "empty", "symbol": symbol, "timeframe": timeframe,
                "count": len(candles), "source": "MetaTrader 5 terminal", "candles": candles,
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

    server_offset_seconds = _get_mt5_server_utc_offset_seconds()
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
            # Keep long research requests bounded at the terminal API boundary.
            # MT5 may return fewer bars than requested because broker history and
            # terminal "Max bars in chart" settings are authoritative.
            chunk_days = 90
            cursor = start_utc
            rates: list[Any] = []
            chunks_requested = 0
            while cursor < end_utc:
                chunk_end = min(cursor + timedelta(days=chunk_days), end_utc)
                chunk_rates = mt5.copy_rates_range(
                    symbol,
                    getattr(mt5, TIMEFRAMES[timeframe]),
                    cursor + timedelta(seconds=server_offset_seconds),
                    chunk_end + timedelta(seconds=server_offset_seconds),
                )
                chunks_requested += 1
                if chunk_rates is None:
                    return {
                        "status": "data_unavailable",
                        "message": f"MT5 history retrieval failed for UTC range {cursor.isoformat()} to {chunk_end.isoformat()}: {mt5.last_error()}",
                        "candles": [],
                        "chunks_requested": chunks_requested,
                        "chunks_succeeded": chunks_requested - 1,
                    }
                rates.extend(chunk_rates)
                cursor = chunk_end

            by_time: dict[int, dict[str, Any]] = {}
            for row in rates:
                stamp = int(row["time"])
                ohlc = {
                    "open": float(row["open"]), "high": float(row["high"]),
                    "low": float(row["low"]), "close": float(row["close"]),
                }
                if not all(math.isfinite(value) and value > 0 for value in ohlc.values()):
                    return {"status": "invalid_data", "message": "MT5 historical data contains non-finite OHLC values.", "candles": []}
                if (
                    ohlc["low"] < 0
                    or ohlc["high"] < max(ohlc["open"], ohlc["close"], ohlc["low"])
                    or ohlc["low"] > min(ohlc["open"], ohlc["close"], ohlc["high"])
                ):
                    return {"status": "invalid_data", "message": "MT5 historical data contains inconsistent OHLC values.", "candles": []}
                utc_stamp = stamp - server_offset_seconds
                if utc_stamp <= 0 or not start_utc.timestamp() <= utc_stamp <= min(end_utc.timestamp(), datetime.now(timezone.utc).timestamp()):
                    return {"status": "invalid_data", "message": "MT5 historical candle timestamp is outside the requested UTC range.", "candles": []}
                by_time[stamp] = {
                    "time": datetime.fromtimestamp(utc_stamp, tz=timezone.utc).isoformat(),
                    **ohlc,
                    "tick_volume": int(row["tick_volume"]), "spread": int(row["spread"]),
                    "real_volume": int(row["real_volume"]),
                }
            candles = [by_time[key] for key in sorted(by_time)]
            return {
                "status": "ok" if candles else "empty",
                "symbol": symbol, "timeframe": timeframe, "count": len(candles),
                "duplicate_candles_removed": len(rates) - len(candles),
                "source": "MetaTrader 5 terminal", "timezone": "UTC",
                "requested_start": start_utc.isoformat(), "requested_end": end_utc.isoformat(),
                "first_candle_time": candles[0]["time"] if candles else None,
                "last_candle_time": candles[-1]["time"] if candles else None,
                "chunks_requested": chunks_requested,
                "chunks_succeeded": chunks_requested,
                "retrieval_note": "Chunked MT5 range retrieval completed; actual historical coverage is limited to bars supplied by the connected broker and terminal settings.",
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
            conservative_tick_value = max(abs(tick_value), abs(tick_profit), abs(tick_loss))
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


def calculate_paper_xauusd_position_size(
    direction: str, entry: float, stop_loss: float,
    paper_balance: float, paper_currency: str, risk_percent: float,
) -> dict[str, Any]:
    """Size an XAUUSD paper position from the virtual AUD account, never MT5 equity.

    Broker-native P/L is returned in the connected MT5 account currency. This
    implementation requires that currency to be USD and converts the loss to
    AUD using the conservative AUDUSD bid. Both market quotes must be fresh.
    """
    try:
        direction = str(direction).upper()
        entry = float(entry)
        stop_loss = float(stop_loss)
        balance = float(paper_balance)
        risk_percent = float(risk_percent)
        if direction not in {"BUY", "SELL"}:
            raise ValueError("direction must be BUY or SELL")
        if not all(math.isfinite(v) and v > 0 for v in (entry, stop_loss, balance, risk_percent)):
            raise ValueError("paper sizing inputs must be finite positive numbers")
        if str(paper_currency).upper() != "AUD" or risk_percent > 0.5:
            raise ValueError("paper sizing requires AUD currency and risk no greater than 0.5%")
        if (direction == "BUY" and stop_loss >= entry) or (direction == "SELL" and stop_loss <= entry):
            raise ValueError("stop loss is on the wrong side of entry")

        xau_quote = get_tick("XAUUSD")
        fx_quote = get_tick("AUDUSD")

        if xau_quote.get("status") != "ok" or fx_quote.get("status") != "ok":
            return {
                "status": "blocked",
                "reason": "Fresh XAUUSD and AUDUSD quotes are required for AUD paper sizing.",
                "broker_execution": {"enabled": False, "orders_enabled": False},
            }

        xau_age = float(xau_quote.get("age_seconds", float("inf")))
        fx_age = float(fx_quote.get("age_seconds", float("inf")))

        if not all(math.isfinite(v) and 0 <= v <= 120 for v in (xau_age, fx_age)):
            return {
                "status": "blocked",
                "reason": "XAUUSD or AUDUSD quote is stale or invalid.",
                "broker_execution": {"enabled": False, "orders_enabled": False},
            }

        xau_time = datetime.fromisoformat(
            str(xau_quote.get("time", "")).replace("Z", "+00:00")
        )
        fx_time = datetime.fromisoformat(
            str(fx_quote.get("time", "")).replace("Z", "+00:00")
        )

        if xau_time.tzinfo is None or fx_time.tzinfo is None:
            return {
                "status": "blocked",
                "reason": "Quote timestamps must include timezone information.",
                "broker_execution": {"enabled": False, "orders_enabled": False},
            }

        quote_time_difference = abs((xau_time - fx_time).total_seconds())

        if quote_time_difference > 5:
            return {
                "status": "blocked",
                "reason": "XAUUSD and AUDUSD quotes are not synchronized.",
                "quote_time_difference_seconds": round(quote_time_difference, 3),
                "broker_execution": {"enabled": False, "orders_enabled": False},
            }

        mt5 = _load_mt5()
        if mt5 is None:
            return {"status": "blocked", "reason": "MetaTrader5 calculator is unavailable."}
        with _mt5_lock:
            if not _ensure_initialized(mt5):
                return {"status": "blocked", "reason": "MT5 connection unavailable for paper risk calculation."}
            account = mt5.account_info()
            info = mt5.symbol_info("XAUUSD")
            if account is None or info is None:
                return {"status": "blocked", "reason": "MT5 account currency or XAUUSD contract specification unavailable."}
            broker_currency = str(getattr(account, "currency", "") or "").upper()
            if broker_currency != "USD":
                return {"status": "blocked", "reason": "AUD conversion currently supports USD-denominated MT5 P/L only."}
            order_type = getattr(mt5, "ORDER_TYPE_BUY" if direction == "BUY" else "ORDER_TYPE_SELL", None)
            calculator = getattr(mt5, "order_calc_profit", None)
            if order_type is None or not callable(calculator):
                return {"status": "blocked", "reason": "Broker-native P/L calculator unavailable."}
            volume_min = float(getattr(info, "volume_min", 0) or 0)
            volume_max = float(getattr(info, "volume_max", 0) or 0)
            volume_step = float(getattr(info, "volume_step", 0) or 0)
            if not all(math.isfinite(v) and v > 0 for v in (volume_min, volume_max, volume_step)) or volume_max < volume_min:
                return {"status": "blocked", "reason": "XAUUSD broker volume specification is invalid."}
            loss_one_lot_usd = calculator(order_type, "XAUUSD", 1.0, entry, stop_loss)
            if loss_one_lot_usd is None or not math.isfinite(float(loss_one_lot_usd)) or float(loss_one_lot_usd) >= 0:
                return {"status": "blocked", "reason": "Broker did not return a valid adverse stop-loss calculation."}
            audusd_bid = float(fx_quote.get("bid", 0) or 0)
            if not math.isfinite(audusd_bid) or audusd_bid <= 0:
                return {"status": "blocked", "reason": "AUDUSD bid is invalid; USD-to-AUD conversion unavailable."}
            contract_size = float(getattr(info, "trade_contract_size", 0) or 0)
            profit_currency = str(getattr(info, "currency_profit", "") or "").upper()
            if not math.isfinite(contract_size) or contract_size <= 0 or profit_currency != "USD":
                return {"status": "blocked", "reason": "USD XAUUSD contract specification unavailable or invalid."}
            independent_loss_usd = abs(entry - stop_loss) * contract_size
            if not math.isfinite(independent_loss_usd) or not math.isclose(
                independent_loss_usd, abs(float(loss_one_lot_usd)), rel_tol=0.001, abs_tol=0.01
            ):
                return {"status": "blocked", "reason": "Independent contract risk disagrees with broker-native one-lot risk."}
            loss_one_lot_aud = max(independent_loss_usd, abs(float(loss_one_lot_usd))) / audusd_bid
            budget_aud = min(balance * risk_percent / 100.0, 50.0)
            raw_lots = budget_aud / loss_one_lot_aud
            lots = math.floor((raw_lots + 1e-12) / volume_step) * volume_step
            decimals = min(8, max(0, len(str(volume_step).split(".")[-1])))
            lots = round(lots, decimals)
            min_loss_usd = calculator(
                order_type, "XAUUSD", volume_min, entry, stop_loss
            )

            if min_loss_usd is None:
                return {
                    "status": "blocked",
                    "reason": "Minimum-volume broker risk calculation unavailable.",
                    "broker_execution": {"enabled": False, "orders_enabled": False},
                }

            min_loss_usd = float(min_loss_usd)

            if not math.isfinite(min_loss_usd) or min_loss_usd >= 0:
                return {
                    "status": "blocked",
                    "reason": "Minimum-volume broker risk calculation is invalid.",
                    "broker_execution": {"enabled": False, "orders_enabled": False},
                }

            min_loss_aud = abs(min_loss_usd) / audusd_bid
            if lots < volume_min:
                return {"status": "blocked", "reason": "Minimum XAUUSD volume would exceed the AUD paper risk budget.",
                        "minimum_volume_lots": volume_min, "minimum_volume_risk_aud": round(min_loss_aud, 4),
                        "risk_budget_aud": round(budget_aud, 2)}
            if lots > volume_max:
                return {"status": "blocked", "reason": "Calculated paper volume exceeds broker maximum."}
            actual_usd = calculator(order_type, "XAUUSD", lots, entry, stop_loss)
            if actual_usd is None or not math.isfinite(float(actual_usd)) or float(actual_usd) >= 0:
                return {"status": "blocked", "reason": "Final broker P/L calculation failed."}
            independent_actual_usd = independent_loss_usd * lots
            if not math.isclose(independent_actual_usd, abs(float(actual_usd)), rel_tol=0.001, abs_tol=0.01):
                return {"status": "blocked", "reason": "Independent contract risk disagrees with final broker-native risk."}
            actual_aud = max(independent_actual_usd, abs(float(actual_usd))) / audusd_bid
            if actual_aud > budget_aud + 1e-8:
                return {"status": "blocked", "reason": "Rounded XAUUSD volume exceeds the AUD paper risk budget."}
            return {"status": "ok", "symbol": "XAUUSD", "direction": direction,
                    "volume_lots": lots, "estimated_risk_aud": round(actual_aud, 6),
                    "risk_budget_aud": round(budget_aud, 2),
                    "loss_per_lot_usd": round(abs(float(loss_one_lot_usd)), 6),
                    "audusd_bid": audusd_bid, "xau_quote_age_seconds": xau_age,
                    "audusd_quote_age_seconds": fx_age, "broker_account_currency": broker_currency,
                    "sizing_source": "Independent contract calculation + MT5 order_calc_profit + AUDUSD bid; paper balance only",
                    "independent_risk_aud": round(independent_actual_usd / audusd_bid, 6),
                    "contract_size": contract_size,
                    "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only_calculation"}}
    except (TypeError, ValueError, OverflowError) as exc:
        return {"status": "blocked", "reason": f"Invalid paper sizing inputs: {exc}",
                "broker_execution": {"enabled": False, "orders_enabled": False}}
    except Exception as exc:
        return {"status": "blocked", "reason": f"Paper sizing failed closed: {exc}",
                "broker_execution": {"enabled": False, "orders_enabled": False}}


def calculate_position_size(
    symbol: str,
    direction: str,
    entry: float,
    stop_loss: float,
    risk_percent: float,
) -> dict[str, Any]:
    """Calculate volume with MT5's account-currency P/L calculator; never sends orders."""
    direction = direction.upper()
    if direction not in {"BUY", "SELL"}:
        return {"status": "invalid_direction", "message": "direction must be BUY or SELL."}
    if not all(math.isfinite(value) and value > 0 for value in (entry, stop_loss, risk_percent)):
        return {"status": "invalid_input", "message": "Entry, stop loss and risk percent must be positive finite numbers."}
    if risk_percent > 10:
        return {"status": "invalid_input", "message": "risk_percent must not exceed 10%."}
    if direction == "BUY" and stop_loss >= entry:
        return {"status": "invalid_stop", "message": "For BUY, stop_loss must be below entry."}
    if direction == "SELL" and stop_loss <= entry:
        return {"status": "invalid_stop", "message": "For SELL, stop_loss must be above entry."}

    mt5 = _load_mt5()
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed."}

    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {"status": "not_connected", "message": str(mt5.last_error())}
            if not mt5.symbol_select(symbol, True):
                return {"status": "symbol_unavailable", "message": f"Symbol {symbol} is not available in Market Watch."}
            account = mt5.account_info()
            info = mt5.symbol_info(symbol)
            if account is None or info is None:
                return {"status": "account_or_symbol_unavailable", "message": str(mt5.last_error())}

            equity = float(getattr(account, "equity", 0.0) or 0.0)
            currency = getattr(account, "currency", None)
            volume_min = float(getattr(info, "volume_min", 0.0) or 0.0)
            volume_max = float(getattr(info, "volume_max", 0.0) or 0.0)
            volume_step = float(getattr(info, "volume_step", 0.0) or 0.0)
            if equity <= 0 or volume_min <= 0 or volume_max < volume_min or volume_step <= 0:
                return {
                    "status": "incomplete_specification",
                    "message": "MT5 account equity or broker volume limits are unavailable.",
                    "account_currency": currency,
                }

            order_type_name = "ORDER_TYPE_BUY" if direction == "BUY" else "ORDER_TYPE_SELL"
            order_type = getattr(mt5, order_type_name, None)
            calculator = getattr(mt5, "order_calc_profit", None)
            if order_type is None or not callable(calculator):
                return {
                    "status": "calculation_unavailable",
                    "message": "This MT5 adapter does not expose broker-native order_calc_profit.",
                }

            one_lot_pnl = calculator(order_type, symbol, 1.0, float(entry), float(stop_loss))
            if one_lot_pnl is None:
                return {"status": "calculation_unavailable", "message": str(mt5.last_error())}
            loss_per_lot = abs(float(one_lot_pnl))
            if not math.isfinite(loss_per_lot) or loss_per_lot <= 0:
                return {"status": "invalid_broker_calculation", "message": "Broker returned no positive stop-loss risk for one lot."}

            risk_amount = equity * risk_percent / 100.0
            raw_lots = risk_amount / loss_per_lot
            rounded_lots = math.floor((raw_lots + 1e-12) / volume_step) * volume_step
            decimals = min(8, max(0, len(str(volume_step).split(".")[-1])))
            rounded_lots = round(rounded_lots, decimals)

            result = {
                "symbol": symbol,
                "direction": direction,
                "entry": float(entry),
                "stop_loss": float(stop_loss),
                "risk_percent": float(risk_percent),
                "account_equity": equity,
                "account_currency": currency,
                "risk_budget": round(risk_amount, 2),
                "loss_per_lot_at_stop": round(loss_per_lot, 8),
                "raw_volume_lots": round(raw_lots, 8),
                "volume_min": volume_min,
                "volume_max": volume_max,
                "volume_step": volume_step,
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only_calculation"},
                "calculation_source": "MetaTrader 5 order_calc_profit; broker account currency",
            }
            if rounded_lots < volume_min:
                min_lot_pnl = calculator(order_type, symbol, volume_min, float(entry), float(stop_loss))
                result.update({
                    "status": "below_minimum",
                    "message": "Risk budget is smaller than the broker minimum volume can support.",
                    "recommended_volume_lots": None,
                    "minimum_volume_risk": round(abs(float(min_lot_pnl)), 2) if min_lot_pnl is not None else None,
                    "estimated_risk_amount": None,
                })
                return result
            if rounded_lots > volume_max:
                result.update({
                    "status": "above_maximum",
                    "message": "Calculated volume exceeds broker maximum; no volume is recommended.",
                    "recommended_volume_lots": None,
                    "estimated_risk_amount": None,
                })
                return result

            actual_pnl = calculator(order_type, symbol, rounded_lots, float(entry), float(stop_loss))
            if actual_pnl is None:
                return {"status": "calculation_unavailable", "message": str(mt5.last_error())}
            estimated_risk = abs(float(actual_pnl))
            result.update({
                "status": "ok",
                "recommended_volume_lots": rounded_lots,
                "estimated_risk_amount": round(estimated_risk, 2),
                "estimated_risk_percent": round(estimated_risk / equity * 100.0, 4),
            })
            return result
        except Exception as exc:
            return {"status": "error", "message": str(exc)}



def get_tick(symbol: str) -> dict[str, Any]:
    """Return the latest MT5 quote only when it is fresh; read-only."""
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
            # OTC FX/metal feeds commonly leave last=0; use bid as chart price.
            price = last if last > 0 else bid

            if not all(math.isfinite(v) for v in (bid, ask, last, price)) or bid <= 0 or ask <= 0 or price <= 0 or ask < bid:
                return {
                    "status": "data_unavailable",
                    "message": "MT5 returned an invalid bid/ask quote.",
                }

            time_msc = int(getattr(tick, "time_msc", 0) or 0)
            raw_timestamp = time_msc / 1000 if time_msc > 0 else int(getattr(tick, "time", 0) or 0)
            if raw_timestamp <= 0:
                return {
                    "status": "data_unavailable",
                    "message": "MT5 returned a quote without a valid timestamp.",
                }

            # Prefer the shared, independently verified MT5 server offset.
            # Legacy tick-only correction remains supported when the shared
            # setting is not configured.
            if "MT5_SERVER_UTC_OFFSET_SECONDS" in os.environ:
                timestamp_offset_seconds = -_get_mt5_server_utc_offset_seconds()
            else:
                raw_offset = os.getenv("MT5_TICK_TIMESTAMP_OFFSET_SECONDS", "0").strip()
                try:
                    timestamp_offset_seconds = int(raw_offset)
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        "MT5_TICK_TIMESTAMP_OFFSET_SECONDS must be an integer number of seconds."
                    ) from exc
                if abs(timestamp_offset_seconds) > 86400:
                    raise ValueError(
                        "MT5_TICK_TIMESTAMP_OFFSET_SECONDS must be between -86400 and 86400."
                    )

            timestamp = raw_timestamp + timestamp_offset_seconds
            quote_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
            age_seconds = (datetime.now(timezone.utc) - quote_time).total_seconds()

            # Allow only a tightly bounded 500ms clock skew.
            # Preserve the measured skew, but expose a non-negative age
            # to downstream consumers such as the paper monitor.
            future_skew_tolerance_seconds = 0.5
            timestamp_skew_seconds = max(0.0, -age_seconds)
            reported_age_seconds = (
                0.0
                if -future_skew_tolerance_seconds <= age_seconds < 0
                else age_seconds
            )

            quote_data = {
                "symbol": symbol,
                "price": price,
                "bid": bid,
                "ask": ask,
                "spread": round(ask - bid, 10),
                "time": quote_time.isoformat(),
                "time_msc": time_msc or None,
                "raw_time_msc": time_msc or None,
                "timestamp_offset_seconds": timestamp_offset_seconds,
                "age_seconds": round(reported_age_seconds, 2),
                "timestamp_skew_seconds": round(timestamp_skew_seconds, 3),
                "max_age_seconds": 120,
                "future_skew_tolerance_seconds": future_skew_tolerance_seconds,
                "source": "MetaTrader 5 terminal",
                "broker_execution": {
                    "enabled": False,
                    "orders_enabled": False,
                    "mode": "read_only",
                },
            }

            if age_seconds < -future_skew_tolerance_seconds or age_seconds > 120:
                return {
                    "status": "stale",
                    "message": "MT5 quote is stale or has a future timestamp. Signal generation is blocked.",
                    **quote_data,
                }

            return {"status": "ok", **quote_data}
        except ValueError as exc:
            message = str(exc)
            if message.startswith((
                "MT5_TICK_TIMESTAMP_OFFSET_SECONDS",
                "MT5_SERVER_UTC_OFFSET_SECONDS",
            )):
                return {"status": "configuration_error", "message": message}
            return {"status": "data_unavailable", "message": f"Invalid MT5 quote data: {message}"}
        except (OverflowError, OSError, TypeError) as exc:
            return {"status": "data_unavailable", "message": f"Invalid MT5 quote data: {exc}"}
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
            daily_trading_deals_count = None
            daily_pnl_error = None
            try:
                deals = mt5.history_deals_get(day_start_utc, now_utc)
                if deals is not None:
                    daily_deals_count = len(deals)
                    buy_type = getattr(mt5, "DEAL_TYPE_BUY", None)
                    sell_type = getattr(mt5, "DEAL_TYPE_SELL", None)
                    trading_types = {value for value in (buy_type, sell_type) if value is not None}
                    pnl_type_names = (
                        "DEAL_TYPE_COMMISSION", "DEAL_TYPE_COMMISSION_DAILY",
                        "DEAL_TYPE_COMMISSION_MONTHLY", "DEAL_TYPE_COMMISSION_AGENT_DAILY",
                        "DEAL_TYPE_COMMISSION_AGENT_MONTHLY", "DEAL_TYPE_CHARGE",
                        "DEAL_TYPE_INTEREST",
                    )
                    pnl_types = {
                        getattr(mt5, name) for name in pnl_type_names
                        if getattr(mt5, name, None) is not None
                    }
                    known_type_names = (
                        "DEAL_TYPE_BUY", "DEAL_TYPE_SELL", "DEAL_TYPE_BALANCE",
                        "DEAL_TYPE_CREDIT", "DEAL_TYPE_CHARGE", "DEAL_TYPE_CORRECTION",
                        "DEAL_TYPE_BONUS", "DEAL_TYPE_COMMISSION",
                        "DEAL_TYPE_COMMISSION_DAILY", "DEAL_TYPE_COMMISSION_MONTHLY",
                        "DEAL_TYPE_COMMISSION_AGENT_DAILY",
                        "DEAL_TYPE_COMMISSION_AGENT_MONTHLY", "DEAL_TYPE_INTEREST",
                        "DEAL_TYPE_BUY_CANCELED", "DEAL_TYPE_SELL_CANCELED",
                    )
                    known_types = {
                        getattr(mt5, name) for name in known_type_names
                        if getattr(mt5, name, None) is not None
                    }
                    trading_pnl = 0.0
                    trading_deal_count = 0
                    for deal in deals:
                        deal_type = getattr(deal, "type", None)
                        if deal_type not in known_types:
                            daily_pnl_error = (
                                "MT5 history contains a missing or unsupported deal type; "
                                "daily P/L cannot be verified."
                            )
                            break
                        deal_net = (
                            float(getattr(deal, "profit", 0.0) or 0.0)
                            + float(getattr(deal, "commission", 0.0) or 0.0)
                            + float(getattr(deal, "swap", 0.0) or 0.0)
                            + float(getattr(deal, "fee", 0.0) or 0.0)
                        )
                        if deal_type in trading_types | pnl_types:
                            trading_pnl += deal_net
                        if deal_type in trading_types:
                            trading_deal_count += 1
                    if daily_pnl_error is None:
                        daily_trading_deals_count = trading_deal_count
                        daily_realized_pnl = round(trading_pnl, 2)
                else:
                    daily_pnl_error = str(mt5.last_error())
            except Exception as history_exc:
                daily_pnl_error = str(history_exc)

            # Deposits, withdrawals, credits and bonuses change account balance,
            # but are not trading profit. Remove only realized trading P/L from
            # current balance to estimate the capital basis for today's loss.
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
            return {
                "status": "ok",
                "source": "MetaTrader 5 account_info",
                "currency": getattr(account, "currency", None),
                "server": getattr(account, "server", None),
                "balance": balance,
                "equity": equity,
                "floating_profit": floating_profit,
                "daily_realized_pnl": daily_realized_pnl,
                "daily_deals_count": daily_deals_count,
                "daily_trading_deals_count": daily_trading_deals_count,
                "daily_total_pnl": daily_total_pnl,
                "day_start_balance_estimate": day_start_balance,
                "daily_loss_percent_estimate": daily_loss_percent,
                "daily_pnl_error": daily_pnl_error,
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



def get_open_positions_snapshot() -> dict[str, Any]:
    """Read current MT5 positions and estimate stop-loss exposure in account currency.

    Positions without a stop loss are reported as unprotected; their downside risk
    is deliberately not fabricated or treated as zero. This function never trades.
    """
    mt5 = _load_mt5()
    if mt5 is None:
        return {"status": "unavailable", "message": "MetaTrader5 package is not installed.",
                "positions": [], "broker_execution": {"enabled": False, "orders_enabled": False}}
    with _mt5_lock:
        try:
            if not _ensure_initialized(mt5):
                return {"status": "not_connected", "message": str(mt5.last_error()),
                        "positions": [], "broker_execution": {"enabled": False, "orders_enabled": False}}
            account = mt5.account_info()
            if account is None:
                return {"status": "account_unavailable", "message": str(mt5.last_error()),
                        "positions": [], "broker_execution": {"enabled": False, "orders_enabled": False}}
            positions = mt5.positions_get()
            if positions is None:
                return {"status": "positions_unavailable", "message": str(mt5.last_error()),
                        "positions": [], "broker_execution": {"enabled": False, "orders_enabled": False}}
            buy_type = getattr(mt5, "POSITION_TYPE_BUY", 0)
            sell_type = getattr(mt5, "POSITION_TYPE_SELL", 1)
            calc_profit = getattr(mt5, "order_calc_profit", None)
            items = []
            known_risk = 0.0
            unknown_risk_count = 0
            for position in positions:
                p_type = getattr(position, "type", None)
                direction = "BUY" if p_type == buy_type else "SELL" if p_type == sell_type else "UNKNOWN"
                volume = float(getattr(position, "volume", 0.0) or 0.0)
                entry = float(getattr(position, "price_open", 0.0) or 0.0)
                stop = float(getattr(position, "sl", 0.0) or 0.0)
                symbol = str(getattr(position, "symbol", ""))
                risk = None
                risk_status = "unprotected_stop_missing"
                if direction in {"BUY", "SELL"} and volume > 0 and entry > 0 and stop > 0:
                    order_type = getattr(mt5, "ORDER_TYPE_BUY" if direction == "BUY" else "ORDER_TYPE_SELL", None)
                    if callable(calc_profit) and order_type is not None:
                        estimate = calc_profit(order_type, symbol, volume, entry, stop)
                        if estimate is not None:
                            risk = round(abs(float(estimate)), 2)
                            if math.isfinite(risk):
                                known_risk += risk
                                risk_status = "estimated_to_stop_loss"
                            else:
                                risk = None
                                risk_status = "risk_calculation_invalid"
                        else:
                            risk_status = "risk_calculation_unavailable"
                    else:
                        risk_status = "risk_calculation_unavailable"
                else:
                    risk_status = "position_data_invalid" if direction == "UNKNOWN" or volume <= 0 or entry <= 0 else risk_status
                if risk is None:
                    unknown_risk_count += 1
                items.append({
                    "ticket": getattr(position, "ticket", None), "symbol": symbol,
                    "direction": direction, "volume_lots": volume,
                    "entry_price": entry, "stop_loss": stop or None,
                    "take_profit": float(getattr(position, "tp", 0.0) or 0.0) or None,
                    "floating_profit": float(getattr(position, "profit", 0.0) or 0.0),
                    "risk_to_stop_loss": risk, "risk_status": risk_status,
                })
            return {
                "status": "ok", "count": len(items),
                "account_currency": getattr(account, "currency", None),
                "known_stop_loss_risk": round(known_risk, 2),
                "unknown_risk_positions": unknown_risk_count,
                "positions": items,
                "risk_note": "Known risk is broker order_calc_profit exposure to each recorded stop loss. Missing stops or failed calculations remain unknown, not zero.",
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
            }
        except Exception as exc:
            return {"status": "error", "message": str(exc), "positions": [],
                    "broker_execution": {"enabled": False, "orders_enabled": False}}
