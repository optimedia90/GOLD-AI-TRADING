import os
import csv
import ipaddress
import secrets
from io import StringIO
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi import HTTPException, Query

from app.mt5_market_data import TIMEFRAMES, connection_status, reconnect_diagnostics, get_candles, get_historical_candles, get_tick, get_symbol_specification, get_account_snapshot, calculate_position_size
from app.indicators import calculate_indicators
from app.signals import generate_signal, analyze_multi_timeframe, build_confluence_analysis
from app.signal_history import init_db, record_signal, resolve_outcomes, list_history, history_stats, init_shadow_db, record_shadow_assessment, resolve_shadow_outcomes, shadow_history_stats, list_shadow_history, risk_monitor_stats, update_journal_entry
from app.strategy_context import analyze_strategy_context
from app.advanced_strategy import analyze_advanced_strategy
from app.phase3_analysis import build_phase3_analysis
from app.strategy_profiles import list_strategy_profiles, evaluate_strategy_profile, compare_strategy_profiles
from app.intelligence import build_intelligence_report
from app.market_sessions import get_market_session
from app.news_calendar import list_calendar_events
from app.llm_provider import get_llm_status, generate_llm_answer
from app.agents import build_agent_report
from app.assistant import answer_market_question
from app.backtesting import build_monte_carlo_report, run_backtest, run_backtest_v2, build_validation_report, build_walk_forward_report, build_strategy_diagnostics, build_strategy_comparison, build_walk_forward_strategy_comparison
from app.paper_trading import init_paper_account, get_account as get_paper_account, list_positions as list_paper_positions, list_ledger as list_paper_ledger, list_closed_positions as list_paper_history, open_position as open_paper_position, close_position as close_paper_position, reset_account as reset_paper_account


def _cors_origins() -> list[str]:
    raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(
    title="Gold AI Trading API",
    version="0.1.0",
    description=(
        "Local development API. Read-only MT5 market data, rule-based signals, "
        "SQLite signal history and outcome tracking. Broker execution is disabled."
    ),
    docs_url="/docs",
    redoc_url=None,
)

init_db()
init_shadow_db()
init_paper_account()

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "Authorization"],
)

def _remote_access_allowed(host: str | None, authorization: str, access_token: str) -> bool:
    """Allow loopback development by default; require a bearer token remotely."""
    if host in {"testclient", "localhost", "127.0.0.1", "::1"}:
        return True
    try:
        if host and ipaddress.ip_address(host).is_loopback:
            return True
    except ValueError:
        pass
    if not access_token:
        return False
    expected = "Bearer " + access_token
    return secrets.compare_digest(authorization, expected)


@app.middleware("http")
async def require_remote_access_token(request, call_next):
    if request.url.path != "/health" and request.method != "OPTIONS":
        host = request.client.host if request.client else None
        token = os.getenv("API_ACCESS_TOKEN", "").strip()
        authorization = request.headers.get("authorization", "")
        if not _remote_access_allowed(host, authorization, token):
            status_code = 503 if not token else 401
            message = (
                "Remote API access is disabled. Configure API_ACCESS_TOKEN before binding the API to a non-loopback interface."
                if not token else "A valid Bearer token is required for remote API access."
            )
            return JSONResponse(status_code=status_code, content={"detail": message})
    return await call_next(request)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith("/api/") or request.url.path in {"/health", "/docs", "/openapi.json"}:
        response.headers.setdefault("Cache-Control", "no-store")
    return response



@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Liveness endpoint; confirms only that the API process is responding."""
    return {"status": "ok", "service": "gold-ai-trading-api", "version": "0.1.0"}


@app.get("/api/v1/system/status", tags=["system"])
async def system_status() -> dict[str, Any]:
    """Report actual integration state without pretending unavailable services are online."""
    calendar = list_calendar_events(days_ahead=1)
    calendar_state = calendar.get("status")
    news_state = "connected" if calendar_state == "ok" else (
        "stale" if calendar_state == "stale" else "not_connected"
    )
    return {
        "api": {"status": "online", "version": "0.1.0"},
        "market_data": connection_status(),
        "database": {"status": "connected", "engine": "SQLite", "purpose": "signal_history"},
        "ai_inference": get_llm_status(),
        "news": {
            "status": news_state,
            "provider": calendar.get("provider"),
            "message": calendar.get("message"),
        },
        "broker_execution": {
            "status": "disabled",
            "mode": "signal_only",
            "orders_enabled": False,
        },
    }



def _fresh_paper_tick() -> dict[str, Any]:
    tick = get_tick("XAUUSD")
    freshness = tick.get("freshness") or {}
    if tick.get("status") != "ok" or freshness.get("is_fresh") is not True:
        raise HTTPException(status_code=409, detail="Paper trading requires a fresh XAUUSD MT5 quote. No simulated order was opened or closed.")
    if not isinstance(tick.get("bid"), (int, float)) or not isinstance(tick.get("ask"), (int, float)):
        raise HTTPException(status_code=503, detail="A valid XAUUSD bid/ask quote is unavailable.")
    return tick


def _refresh_paper_stops(tick: dict[str, Any]) -> None:
    """Simulate SL/TP exits using the executable side of a fresh quote."""
    for position in list_paper_positions().get("positions", []):
        side = position["direction"]
        market_exit = float(tick["bid"]) if side == "BUY" else float(tick["ask"])
        sl, tp = float(position["stop_loss"]), float(position["take_profit"])
        if (side == "BUY" and market_exit <= sl) or (side == "SELL" and market_exit >= sl):
            close_paper_position(int(position["id"]), market_exit, "stop_loss")
        elif (side == "BUY" and market_exit >= tp) or (side == "SELL" and market_exit <= tp):
            close_paper_position(int(position["id"]), market_exit, "take_profit")


@app.get("/api/v1/paper-trading/account", tags=["paper-trading"])
async def paper_trading_account() -> dict[str, Any]:
    tick = get_tick("XAUUSD")
    freshness = tick.get("freshness") or {}
    fresh = tick.get("status") == "ok" and freshness.get("is_fresh") is True
    if fresh:
        _refresh_paper_stops(tick)
    mark = (float(tick["bid"]) + float(tick["ask"])) / 2 if fresh else None
    return {
        **get_paper_account(mark),
        "quote": {"status": "fresh" if fresh else "stale_or_unavailable",
                  "bid": tick.get("bid"), "ask": tick.get("ask"),
                  "tick_time": tick.get("time"), "age_seconds": freshness.get("age_seconds")},
    }


@app.get("/api/v1/paper-trading/positions", tags=["paper-trading"])
async def paper_trading_positions() -> dict[str, Any]:
    tick = get_tick("XAUUSD")
    freshness = tick.get("freshness") or {}
    fresh = tick.get("status") == "ok" and freshness.get("is_fresh") is True
    if fresh:
        _refresh_paper_stops(tick)
    mark = (float(tick["bid"]) + float(tick["ask"])) / 2 if fresh else None
    return {**list_paper_positions(mark), "quote_status": "fresh" if fresh else "stale_or_unavailable"}


@app.get("/api/v1/paper-trading/history", tags=["paper-trading"])
async def paper_trading_history(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    return list_paper_history(limit)


@app.get("/api/v1/paper-trading/ledger", tags=["paper-trading"])
async def paper_trading_ledger(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    return list_paper_ledger(limit)


@app.post("/api/v1/paper-trading/positions", tags=["paper-trading"])
async def paper_trading_open(payload: dict[str, Any]) -> dict[str, Any]:
    direction = str(payload.get("direction", "")).upper()
    if direction not in {"BUY", "SELL"}:
        raise HTTPException(status_code=422, detail="direction must be BUY or SELL.")
    try:
        stop_loss = float(payload.get("stop_loss"))
        take_profit = float(payload.get("take_profit"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Valid stop_loss and take_profit are required.")
    tick = _fresh_paper_tick()
    fill_price = float(tick["ask"]) if direction == "BUY" else float(tick["bid"])
    try:
        result = open_paper_position(direction, stop_loss, take_profit, fill_price)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {**result, "fill": {"price": fill_price, "side": "ask" if direction == "BUY" else "bid",
                               "tick_time": tick.get("time"), "spread": tick.get("spread")}}


@app.post("/api/v1/paper-trading/positions/{position_id}/close", tags=["paper-trading"])
async def paper_trading_close(position_id: int) -> dict[str, Any]:
    tick = _fresh_paper_tick()
    positions = list_paper_positions().get("positions", [])
    position = next((p for p in positions if int(p["id"]) == position_id), None)
    if position is None:
        raise HTTPException(status_code=404, detail="Open paper position not found.")
    exit_price = float(tick["bid"]) if position["direction"] == "BUY" else float(tick["ask"])
    try:
        return {**close_paper_position(position_id, exit_price, "manual"),
                "fill": {"price": exit_price, "tick_time": tick.get("time")}}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/paper-trading/reset", tags=["paper-trading"])
async def paper_trading_reset() -> dict[str, Any]:
    try:
        return reset_paper_account()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/v1/market-data/session", tags=["market-data"])
async def market_data_session() -> dict[str, Any]:
    """Return indicative DST-aware FX sessions; not broker-specific gold hours."""
    return get_market_session()


@app.get("/api/v1/market-data/diagnostics", tags=["market-data", "system"])
async def market_data_diagnostics(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
) -> dict[str, Any]:
    """Combine API, MT5 terminal, broker quote freshness and reconnect diagnostics."""
    terminal = connection_status()
    tick = get_tick(symbol)
    freshness = tick.get("freshness") or {}
    terminal_connected = terminal.get("connected") is True
    tick_fresh = tick.get("status") == "ok" and freshness.get("is_fresh") is True
    session = get_market_session()
    return {
        "status": "ok",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "api": {"status": "online"},
        "mt5_terminal": {
            "status": terminal.get("status", "unknown"),
            "connected": terminal_connected,
            "provider": terminal.get("provider", "MetaTrader 5"),
            "server": terminal.get("server"),
            "message": terminal.get("message"),
        },
        "broker_quote": {
            "status": "fresh" if tick_fresh else freshness.get("status", tick.get("status", "unavailable")),
            "symbol": symbol,
            "connected": tick.get("status") == "ok",
            "is_fresh": tick_fresh,
            "bid": tick.get("bid"),
            "ask": tick.get("ask"),
            "spread": tick.get("spread"),
            "tick_time": tick.get("time"),
            "age_seconds": freshness.get("age_seconds"),
            "max_age_seconds": freshness.get("max_age_seconds", 120),
            "message": freshness.get("reason") or tick.get("message"),
            "source": tick.get("source", "MetaTrader 5 terminal"),
        },
        "reconnect": reconnect_diagnostics(),
        "market_session": session,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
    }


@app.get("/api/v1/news/calendar", tags=["news"])
async def news_calendar(
    days: int = Query(default=7, ge=1, le=30),
) -> dict[str, Any]:
    """Return validated events from the operator-supplied local calendar file."""
    return list_calendar_events(days_ahead=days)


@app.get("/api/v1/market-data/candles", tags=["market-data"])
async def market_data_candles(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    count: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    """Read historical candles from the locally running MT5 terminal. No trading actions."""
    normalized_timeframe = timeframe.upper()
    if normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )
    return get_candles(symbol, normalized_timeframe, count)


@app.get("/api/v1/market-data/tick", tags=["market-data"])
async def market_data_tick(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
) -> dict[str, Any]:
    """Return the latest lightweight MT5 bid/ask tick; read-only, no order execution."""
    return get_tick(symbol)






@app.get("/api/v1/account/snapshot", tags=["account"])
async def account_snapshot() -> dict[str, Any]:
    """Read current MT5 account equity, balance and floating P/L; never trades."""
    return get_account_snapshot()
@app.get("/api/v1/market-data/symbol-specification", tags=["market-data"])
async def market_data_symbol_specification(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
) -> dict[str, Any]:
    """Read broker tick, contract and volume specifications for risk calculations."""
    return get_symbol_specification(symbol)

@app.get("/api/v1/market-data/indicators", tags=["market-data"])
async def market_data_indicators(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    count: int = Query(default=200, ge=30, le=500),
) -> dict[str, Any]:
    """Calculate technical indicators from real MT5 candles; this endpoint never trades."""
    normalized_timeframe = timeframe.upper()
    if normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )

    market_data = get_candles(symbol, normalized_timeframe, count)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "symbol": symbol,
            "timeframe": normalized_timeframe,
            "message": market_data.get("message", "MT5 market data is unavailable."),
            "count": 0,
            "indicators": [],
        }

    calculated = calculate_indicators(market_data["candles"])
    return {
        **calculated,
        "symbol": symbol,
        "timeframe": normalized_timeframe,
        "source": market_data.get("source", "MetaTrader 5 terminal"),
        "latest_candle": market_data["candles"][-1],
        "latest": calculated["indicators"][-1] if calculated["indicators"] else None,
    }



@app.get("/api/v1/market-data/multi-timeframe", tags=["market-data"])
async def market_data_multi_timeframe(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
) -> dict[str, Any]:
    """Compare M5/M15/H1/H4 biases using completed MT5 candles; read-only."""
    timeframes = ("M5", "M15", "H1", "H4")
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    sources: dict[str, str | None] = {}
    for timeframe in timeframes:
        market_data = get_candles(symbol, timeframe, 200)
        sources[timeframe] = market_data.get("source")
        candles_by_timeframe[timeframe] = (
            market_data.get("candles", []) if market_data.get("status") == "ok" else []
        )
    analysis = analyze_multi_timeframe(candles_by_timeframe, timeframes)
    return {
        **analysis, "symbol": symbol, "source_by_timeframe": sources,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }


@app.get("/api/v1/strategy/advanced", tags=["strategy"])
async def advanced_strategy_analysis(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
) -> dict[str, Any]:
    """Return Phase 2 strategy context from completed MT5 candles; shadow-only."""
    normalized_timeframe = timeframe.upper()
    if normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )
    sources: dict[str, str | None] = {}
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    for tf in ("M5", "M15", "H1", "H4"):
        data = get_candles(symbol, tf, 200)
        sources[tf] = data.get("source")
        candles_by_timeframe[tf] = data.get("candles", []) if data.get("status") == "ok" else []
    primary = candles_by_timeframe.get(normalized_timeframe, [])
    completed = primary[:-1] if primary else []
    if not completed:
        return {
            "status": "unavailable", "symbol": symbol, "timeframe": normalized_timeframe,
            "message": "Completed MT5 candles are unavailable.",
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }
    return {
        **analyze_advanced_strategy(completed, candles_by_timeframe, completed[-1].get("time")),
        "symbol": symbol, "timeframe": normalized_timeframe,
        "source_by_timeframe": sources,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }


@app.get("/api/v1/strategy/profiles", tags=["strategy"])
async def strategy_profiles() -> dict[str, Any]:
    """List transparent strategy presets and their thresholds; no execution."""
    return list_strategy_profiles()


@app.get("/api/v1/agents/analysis", tags=["agents"])
async def specialist_agent_analysis(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
) -> dict[str, Any]:
    """Run the deterministic specialist pipeline without recording a signal or placing orders."""
    normalized = timeframe.upper()
    if normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe: {normalized}")

    primary = get_candles(symbol, normalized, count=200)
    if primary.get("status") != "ok":
        return {
            "status": "unavailable", "symbol": symbol, "timeframe": normalized,
            "message": primary.get("message", "MT5 market data is unavailable."),
            "agents": [],
            "master_controller": {"status": "unavailable", "autonomous_workers": False, "broker_execution": False},
        }

    candles = primary.get("candles", [])
    signal = generate_signal(candles)
    signal["symbol"] = symbol
    signal["timeframe"] = normalized
    context = analyze_strategy_context(candles[:-1], signal.get("candle_time"))

    timeframes = ("M5", "M15", "H1", "H4")
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    for tf in timeframes:
        response = primary if tf == normalized else get_candles(symbol, tf, count=200)
        candles_by_timeframe[tf] = response.get("candles", []) if response.get("status") == "ok" else []
    if normalized not in candles_by_timeframe:
        candles_by_timeframe[normalized] = candles

    multi_timeframe = analyze_multi_timeframe(
        candles_by_timeframe,
        timeframes=tuple(dict.fromkeys((*timeframes, normalized))),
    )
    confluence = build_confluence_analysis(
        multi_timeframe,
        signal.get("market_structure") or {},
        signal.get("support_resistance_liquidity") or {},
        signal.get("order_blocks_fvg") or {},
        signal.get("premium_discount") or {},
    )
    return build_agent_report(signal, context, multi_timeframe, confluence)


@app.get("/api/v1/signals/latest", tags=["signals"])
async def latest_signal(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    strategy_profile: str = Query(default="balanced", pattern=r"^(conservative|balanced|aggressive)$"),
) -> dict[str, Any]:
    """Assess the last completed MT5 candle with transparent rules; never executes trades."""
    normalized_timeframe = timeframe.upper()
    if normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )


    # A connected terminal can still expose a cached quote while the market is closed.
    # Require an actually fresh broker tick before generating or recording a signal.
    tick_data = get_tick(symbol)
    tick_freshness = tick_data.get("freshness") or {}
    if tick_data.get("status") != "ok" or tick_freshness.get("is_fresh") is not True:
        freshness_status = tick_freshness.get("status", "unavailable")
        reason = (
            tick_freshness.get("reason")
            or tick_data.get("message")
            or "A fresh MT5 quote is required before signal generation."
        )
        return {
            "status": "blocked",
            "symbol": symbol,
            "timeframe": normalized_timeframe,
            "message": reason,
            "market_data": {
                "status": freshness_status,
                "tick_time": tick_data.get("time"),
                "age_seconds": tick_freshness.get("age_seconds"),
                "max_age_seconds": tick_freshness.get("max_age_seconds", 120),
                "source": tick_data.get("source", "MetaTrader 5 terminal"),
            },
            "signal": {
                "status": "no_trade",
                "direction": "WAIT",
                "reason": "Signal generation is blocked until a fresh broker quote is available.",
                "entry": None,
                "stop_loss": None,
                "take_profits": [],
                "confidence": 0,
                "risk_reward": None,
            },
            "history_recorded": False,
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
        }

    market_data = get_candles(symbol, normalized_timeframe, 200)
    if market_data.get("status") != "ok":
        return {
            "status": "unavailable",
            "symbol": symbol,
            "timeframe": normalized_timeframe,
            "source": market_data.get("source"),
            "message": market_data.get("message", "MT5 market data is unavailable."),
            "signal": {
                "status": "no_trade", "direction": "WAIT",
                "reason": "Live market data is unavailable.",
                "entry": None, "stop_loss": None, "take_profits": [],
                "confidence": 0, "risk_reward": None,
            },
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }

    # MT5 candle position 0 is still forming; only completed candles can resolve outcomes.
    completed_candles = market_data["candles"][:-1]
    resolve_outcomes(symbol, normalized_timeframe, completed_candles)
    resolve_shadow_outcomes(symbol, normalized_timeframe, completed_candles)
    signal = generate_signal(market_data["candles"])
    signal["strategy_context"] = analyze_strategy_context(
        completed_candles, signal.get("candle_time")
    )

    # Shadow-mode integration: calculate confluence alongside the existing signal.
    # It is exposed for review but does not yet override BUY/SELL direction.
    timeframes = ("M5", "M15", "H1", "H4")
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    sources: dict[str, str | None] = {}
    for tf in timeframes:
        if tf == normalized_timeframe:
            tf_data = market_data
        else:
            tf_data = get_candles(symbol, tf, 200)
        sources[tf] = tf_data.get("source")
        candles_by_timeframe[tf] = (
            tf_data.get("candles", []) if tf_data.get("status") == "ok" else []
        )

    multi_timeframe = analyze_multi_timeframe(candles_by_timeframe, timeframes)
    confluence = build_confluence_analysis(
        multi_timeframe,
        signal.get("market_structure", {}),
        signal.get("support_resistance_liquidity", {}),
        signal.get("order_blocks_fvg", {}),
        signal.get("premium_discount", {}),
    )
    signal["multi_timeframe"] = multi_timeframe
    signal["confluence"] = confluence
    signal["strategy_profile"] = evaluate_strategy_profile(
        strategy_profile, confluence, multi_timeframe, signal.get("strategy_context", {})
    )
    signal["strategy_profile_comparison"] = compare_strategy_profiles(
        confluence, multi_timeframe, signal.get("strategy_context", {})
    )
    signal["confluence_filter_mode"] = "shadow"
    signal["confluence_filter_applied"] = False

    history_id = record_signal(symbol, normalized_timeframe, signal)
    shadow_history_id = record_shadow_assessment(symbol, normalized_timeframe, signal)
    signal["shadow_candidate"] = {
        "strategy": "SELL + approximate New York UTC session",
        "mode": "shadow_only",
        "history_id": shadow_history_id,
        "applied_to_baseline": False,
    }
    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": normalized_timeframe,
        "source": market_data.get("source", "MetaTrader 5 terminal"),
        "signal": signal,
        "history_id": history_id,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }





@app.get("/api/v1/signals/shadow-stats", tags=["signals"])
async def signals_shadow_stats(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None),
) -> dict[str, Any]:
    """Return isolated outcomes for the SELL + approximate New York shadow candidate."""
    normalized = timeframe.upper() if timeframe else None
    if normalized and normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}")
    return {"status": "ok", **shadow_history_stats(symbol=symbol, timeframe=normalized)}


@app.get("/api/v1/signals/shadow-history", tags=["signals"])
async def signals_shadow_history(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    """Return recorded candidate eligibility and outcomes; no broker execution."""
    normalized = timeframe.upper() if timeframe else None
    if normalized and normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe: {normalized}")
    items = list_shadow_history(symbol=symbol, timeframe=normalized, limit=limit)
    return {"status": "ok", "items": items, "count": len(items),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "shadow_only"}}




@app.get("/api/v1/risk/position-size", tags=["risk"])
async def risk_position_size(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    direction: str = Query(default="BUY", pattern=r"^(BUY|SELL)$"),
    entry: float = Query(gt=0),
    stop_loss: float = Query(gt=0),
    risk_percent: float = Query(default=1.0, gt=0, le=10),
) -> dict[str, Any]:
    """Calculate volume with MT5 broker P/L conversion; this endpoint never sends orders."""
    return calculate_position_size(symbol, direction, entry, stop_loss, risk_percent)


@app.get("/api/v1/risk/monitor", tags=["risk"])
async def risk_monitor(
    risk_per_trade_percent: float = Query(default=1.0, gt=0, le=10),
    daily_loss_limit_percent: float = Query(default=3.0, gt=0, le=100),
    max_drawdown_limit_r: float = Query(default=10.0, gt=0, le=1000),
    max_consecutive_losses: int = Query(default=3, ge=1, le=20),
) -> dict[str, Any]:
    """Report estimated guardrail status from closed signal outcomes; no enforcement."""
    return risk_monitor_stats(
        risk_per_trade_percent=risk_per_trade_percent,
        daily_loss_limit_percent=daily_loss_limit_percent,
        max_drawdown_limit_r=max_drawdown_limit_r,
        max_consecutive_losses=max_consecutive_losses,
    )

@app.post("/api/v1/assistant/ask", tags=["assistant"])
async def assistant_ask(payload: dict[str, Any]) -> dict[str, Any]:
    """Answer market questions from current deterministic assessment and local history."""
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        raise HTTPException(status_code=422, detail="question must be non-empty text.")
    if len(question) > 1000:
        raise HTTPException(status_code=422, detail="question must be 1000 characters or fewer.")
    symbol = payload.get("symbol", "XAUUSD")
    timeframe = payload.get("timeframe", "M15")
    profile = payload.get("strategy_profile", "balanced")
    if not isinstance(symbol, str) or not __import__("re").fullmatch(r"[A-Za-z0-9._-]{3,20}", symbol):
        raise HTTPException(status_code=422, detail="Invalid symbol.")
    if not isinstance(timeframe, str) or timeframe.upper() not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail="Unsupported timeframe.")
    if profile not in {"conservative", "balanced", "aggressive"}:
        raise HTTPException(status_code=422, detail="Unsupported strategy profile.")
    live = await latest_signal(symbol, timeframe.upper(), profile)
    if live.get("status") != "ok":
        return {"status": "unavailable", "message": live.get("message", "Market data is unavailable."),
                "broker_execution": {"enabled": False, "orders_enabled": False}}
    stats = history_stats(symbol=symbol, timeframe=timeframe.upper())
    result = answer_market_question(question.strip(), live["signal"], stats)
    llm_result = await generate_llm_answer(
        question.strip(),
        {
            "symbol": symbol,
            "timeframe": timeframe.upper(),
            "signal": live["signal"],
            "history_stats": stats,
            "deterministic_explanation": result.get("response"),
        },
    )
    if llm_result:
        result = llm_result
    return {"status": "ok", "question": question.strip(), "symbol": symbol,
            "timeframe": timeframe.upper(), **result}


@app.get("/api/v1/intelligence/insights", tags=["intelligence"])
async def intelligence_insights(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    strategy_profile: str = Query(default="balanced", pattern=r"^(conservative|balanced|aggressive)$"),
    history_limit: int = Query(default=250, ge=1, le=500),
) -> dict[str, Any]:
    """Explain the current deterministic assessment and summarize locally recorded outcomes."""
    live = await latest_signal(symbol, timeframe, strategy_profile)
    if live.get("status") != "ok":
        return {
            "status": "unavailable",
            "message": live.get("message", "Current market assessment is unavailable."),
            "symbol": symbol,
            "timeframe": timeframe.upper(),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
        }
    normalized = timeframe.upper()
    history = list_history(symbol=symbol, timeframe=normalized, limit=history_limit)
    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": normalized,
        **build_intelligence_report(live["signal"], history),
    }


@app.get("/api/v1/signals/history", tags=["signals"])
async def signals_history(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    """Return persisted signal assessments and their TP1/SL outcome state."""
    normalized_timeframe = timeframe.upper() if timeframe else None
    if normalized_timeframe and normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )
    items = list_history(symbol=symbol, timeframe=normalized_timeframe, limit=limit)
    return {"status": "ok", "items": items, "count": len(items)}


@app.patch("/api/v1/signals/history/{signal_id}/journal", tags=["signals"])
async def update_signal_journal(signal_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    """Save manual review notes for a signal; outcome and broker execution remain untouched."""
    try:
        item = update_journal_entry(signal_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if item is None:
        raise HTTPException(status_code=404, detail="Signal history record not found.")
    return {
        "status": "ok",
        "item": item,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }


@app.get("/api/v1/signals/stats", tags=["signals"])
async def signals_stats(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None),
) -> dict[str, Any]:
    """Return measured outcomes. Net P/L is price points, not account currency."""
    normalized_timeframe = timeframe.upper() if timeframe else None
    if normalized_timeframe and normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )
    return {"status": "ok", **history_stats(symbol=symbol, timeframe=normalized_timeframe)}



def _run_historical_backtest(symbol: str, timeframe: str, days: int, spread_price: float, slippage_price: float) -> dict[str, Any]:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    market_data = get_historical_candles(symbol, timeframe, start, end)
    if market_data.get("status") != "ok":
        return {"status": market_data.get("status", "unavailable"), "message": market_data.get("message", "Historical MT5 data is unavailable."), "symbol": symbol, "timeframe": timeframe, "days_requested": days, "data": market_data, "broker_execution": {"enabled": False, "orders_enabled": False}}
    report = run_backtest(market_data["candles"], symbol=symbol, timeframe=timeframe, spread_price=spread_price, slippage_price=slippage_price)
    report["data_source"] = {"provider": market_data["source"], "timezone": market_data["timezone"], "requested_start": market_data["requested_start"], "requested_end": market_data["requested_end"], "first_candle_time": market_data["first_candle_time"], "last_candle_time": market_data["last_candle_time"], "candles_received": market_data["count"], "history_note": "Only history available from the connected broker/MT5 terminal is returned."}
    report["days_requested"] = days
    return report


@app.get("/api/v1/backtesting/run", tags=["backtesting"])
async def historical_backtest_run(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=730, ge=1, le=730),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
) -> dict[str, Any]:
    """Run a read-only historical simulation on available MT5 candles; never places orders."""
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Backtesting supports M5, M15, H1 and H4.")
    return _run_historical_backtest(symbol, normalized, days, spread_price, slippage_price)




@app.get("/api/v1/backtesting/v2", tags=["backtesting"])
async def historical_backtest_v2(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=730, ge=1, le=730),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    commission_price: float = Query(default=0.0, ge=0),
    break_even: bool = Query(default=True),
    trailing_stop: bool = Query(default=True),
) -> dict[str, Any]:
    """Run scaled TP1/TP2/TP3 management simulation; read-only and never places orders."""
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Backtesting supports M5, M15, H1 and H4.")
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    market_data = get_historical_candles(symbol, normalized, start, end)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "message": market_data.get("message", "Historical MT5 data is unavailable."),
            "symbol": symbol, "timeframe": normalized, "days_requested": days,
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }
    report = run_backtest_v2(
        market_data["candles"], symbol=symbol, timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
        commission_price=commission_price, enable_break_even=break_even,
        enable_trailing_stop=trailing_stop,
    )
    report["data_source"] = {
        "provider": market_data["source"], "timezone": market_data["timezone"],
        "requested_start": market_data["requested_start"],
        "requested_end": market_data["requested_end"],
        "first_candle_time": market_data["first_candle_time"],
        "last_candle_time": market_data["last_candle_time"],
        "candles_received": market_data["count"],
        "history_note": "Only history available from the connected broker/MT5 terminal is returned.",
    }
    report["days_requested"] = days
    return report


@app.get("/api/v1/backtesting/monte-carlo", tags=["backtesting"])
async def historical_backtest_monte_carlo(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=730, ge=1, le=730),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    commission_price: float = Query(default=0.0, ge=0),
    simulations: int = Query(default=1000, ge=100, le=10000),
) -> dict[str, Any]:
    """Bootstrap historical closed-trade R multiples; no broker orders."""
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Backtesting supports M5, M15, H1 and H4.")
    end = datetime.now(timezone.utc)
    market_data = get_historical_candles(symbol, normalized, end - timedelta(days=days), end)
    if market_data.get("status") != "ok":
        return {"status": market_data.get("status", "unavailable"),
                "message": market_data.get("message", "Historical MT5 data is unavailable."),
                "broker_execution": {"enabled": False, "orders_enabled": False}}
    report = run_backtest_v2(
        market_data["candles"], symbol=symbol, timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
        commission_price=commission_price,
    )
    monte_carlo = build_monte_carlo_report(report.get("trades", []), simulations=simulations)
    return {
        "status": monte_carlo["status"], "symbol": symbol, "timeframe": normalized,
        "days_requested": days, "monte_carlo": monte_carlo,
        "backtest_metrics": report.get("metrics", {}),
        "data_source": {"provider": market_data.get("source"),
                        "candles_received": market_data.get("count")},
        "broker_execution": {"enabled": False, "orders_enabled": False,
                             "mode": "historical_simulation_only"},
    }


@app.get("/api/v1/backtesting/validation", tags=["backtesting"])
async def historical_strategy_validation(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    days: int = Query(default=90, ge=30, le=365),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
) -> dict[str, Any]:
    """Compare M5/M15/H1/H4 and chronological out-of-sample results; read-only."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    timeframes = ("M5", "M15", "H1", "H4")
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    sources: dict[str, Any] = {}
    for timeframe in timeframes:
        market_data = get_historical_candles(symbol, timeframe, start, end)
        sources[timeframe] = {
            "status": market_data.get("status"),
            "provider": market_data.get("source"),
            "count": market_data.get("count", 0),
            "first_candle_time": market_data.get("first_candle_time"),
            "last_candle_time": market_data.get("last_candle_time"),
            "message": market_data.get("message"),
        }
        candles_by_timeframe[timeframe] = (
            market_data.get("candles", []) if market_data.get("status") == "ok" else []
        )
    report = build_validation_report(
        candles_by_timeframe, symbol=symbol,
        spread_price=spread_price, slippage_price=slippage_price,
    )
    report["days_requested"] = days
    report["data_sources"] = sources
    report["validation_method"] = {
        "split": "70% chronological in-sample / 30% out-of-sample",
        "timeframes": list(timeframes),
        "direction_breakdown": ["BUY", "SELL"],
        "minimum_validation_candles": 64,
    }
    return report








@app.get("/api/v1/backtesting/strategy-comparison/walk-forward", tags=["backtesting"])
async def historical_walk_forward_strategy_comparison(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=90, ge=30, le=365),
    folds: int = Query(default=4, ge=2, le=6),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    commission_price: float = Query(default=0.0, ge=0),
) -> dict[str, Any]:
    """Compare fixed filters across chronological unseen MT5 windows."""
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Comparison supports M5, M15, H1 and H4.")
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    market_data = get_historical_candles(symbol, normalized, start, end)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "message": market_data.get("message", "Historical MT5 data is unavailable."),
            "symbol": symbol, "timeframe": normalized,
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }
    report = build_walk_forward_strategy_comparison(
        market_data["candles"], symbol=symbol, timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
        commission_price=commission_price, fold_count=folds,
    )
    report["days_requested"] = days
    report["data_source"] = {
        "provider": market_data.get("source"), "count": market_data.get("count", 0),
        "first_candle_time": market_data.get("first_candle_time"),
        "last_candle_time": market_data.get("last_candle_time"),
    }
    return report

@app.get("/api/v1/backtesting/strategy-comparison", tags=["backtesting"])
async def historical_strategy_comparison(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=90, ge=7, le=365),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    commission_price: float = Query(default=0.0, ge=0),
) -> dict[str, Any]:
    """Compare predeclared historical filters with optional round-turn commission equivalent."""
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Comparison supports M5, M15, H1 and H4.")
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    market_data = get_historical_candles(symbol, normalized, start, end)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "message": market_data.get("message", "Historical MT5 data is unavailable."),
            "symbol": symbol, "timeframe": normalized,
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }
    result = build_strategy_comparison(
        market_data["candles"], symbol=symbol, timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
        commission_price=commission_price,
    )
    result["days_requested"] = days
    result["data_source"] = {
        "provider": market_data.get("source"),
        "count": market_data.get("count", 0),
        "first_candle_time": market_data.get("first_candle_time"),
        "last_candle_time": market_data.get("last_candle_time"),
    }
    return result

@app.get("/api/v1/backtesting/diagnostics", tags=["backtesting"])
async def historical_strategy_diagnostics(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=90, ge=7, le=365),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
) -> dict[str, Any]:
    """Break down historical simulated outcomes by direction, UTC session and regime."""
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Diagnostics supports M5, M15, H1 and H4.")
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    market_data = get_historical_candles(symbol, normalized, start, end)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "message": market_data.get("message", "Historical MT5 data is unavailable."),
            "symbol": symbol, "timeframe": normalized,
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }
    report = build_strategy_diagnostics(
        market_data["candles"], symbol=symbol, timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
    )
    report["days_requested"] = days
    report["data_source"] = {
        "provider": market_data.get("source"),
        "count": market_data.get("count", 0),
        "first_candle_time": market_data.get("first_candle_time"),
        "last_candle_time": market_data.get("last_candle_time"),
    }
    return report

@app.get("/api/v1/backtesting/walk-forward", tags=["backtesting"])
async def historical_walk_forward(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    days: int = Query(default=90, ge=30, le=365),
    folds: int = Query(default=4, ge=2, le=6),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
) -> dict[str, Any]:
    """Run sequential chronological walk-forward tests across M5/M15/H1/H4; read-only."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    timeframes = ("M5", "M15", "H1", "H4")
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    sources: dict[str, Any] = {}
    for timeframe in timeframes:
        market_data = get_historical_candles(symbol, timeframe, start, end)
        sources[timeframe] = {
            "status": market_data.get("status"),
            "provider": market_data.get("source"),
            "count": market_data.get("count", 0),
            "first_candle_time": market_data.get("first_candle_time"),
            "last_candle_time": market_data.get("last_candle_time"),
            "message": market_data.get("message"),
        }
        candles_by_timeframe[timeframe] = (
            market_data.get("candles", []) if market_data.get("status") == "ok" else []
        )
    report = build_walk_forward_report(
        candles_by_timeframe,
        symbol=symbol,
        spread_price=spread_price,
        slippage_price=slippage_price,
        fold_count=folds,
    )
    report["days_requested"] = days
    report["data_sources"] = sources
    report["broker_execution"] = {
        "enabled": False, "orders_enabled": False, "mode": "walk_forward_simulation_only"
    }
    return report



@app.get("/api/v1/backtesting/cost-sensitivity", tags=["backtesting"])
async def historical_cost_sensitivity(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    days: int = Query(default=90, ge=30, le=365),
) -> dict[str, Any]:
    """Run an explicit M15 cost stress grid; scenario costs are illustrative, not broker quotes."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    market_data = get_historical_candles(symbol, "M15", start, end)
    if market_data.get("status") != "ok":
        return {"status": market_data.get("status", "unavailable"), "message": market_data.get("message", "Historical MT5 data is unavailable."), "broker_execution": {"enabled": False, "orders_enabled": False}}
    scenarios = []
    for spread in (0.0, 0.10, 0.20, 0.30):
        for slippage in (0.0, 0.05, 0.10):
            report = run_backtest(market_data["candles"], symbol=symbol, timeframe="M15", spread_price=spread, slippage_price=slippage)
            scenarios.append({"spread_price": spread, "slippage_price": slippage, **report["metrics"]})
    return {
        "status": "ok", "symbol": symbol, "timeframe": "M15", "days_requested": days,
        "data_source": market_data.get("source"), "candle_count": market_data.get("count", 0),
        "scenario_note": "Illustrative XAUUSD price-unit stress grid only; replace with measured account-specific MT5 spread, slippage and commission. Not a broker quote or optimizer.",
        "scenarios": scenarios,
        "monthly_performance_zero_cost": run_backtest(market_data["candles"], symbol=symbol, timeframe="M15")["monthly_performance"],
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_simulation_only"},
    }


@app.get("/api/v1/backtesting/export", tags=["backtesting"])
async def historical_backtest_export(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=730, ge=1, le=730),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
) -> Response:
    """Export simulated trade ledger as CSV. No broker orders."""
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Backtesting supports M5, M15, H1 and H4.")
    report = _run_historical_backtest(symbol, normalized, days, spread_price, slippage_price)
    if report.get("status") != "ok":
        raise HTTPException(status_code=503, detail=report.get("message", "Backtest data unavailable."))
    output = StringIO()
    columns = ["symbol", "timeframe", "direction", "signal_time", "entry_time", "exit_time", "entry", "stop_loss", "take_profit", "exit_price", "outcome", "pnl_points", "risk_points", "r_multiple", "spread_price", "slippage_price"]
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(report["trades"])
    filename = f"backtest_{symbol}_{normalized}_{days}d.csv"
    return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/v1/analysis/phase3", tags=["intelligence"])
async def phase3_advanced_ai_analysis(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    strategy_profile: str = Query(default="balanced", pattern=r"^(conservative|balanced|aggressive)$"),
) -> dict[str, Any]:
    """Return Phase 3 explainable analysis and historical comparisons; shadow-only."""
    normalized = timeframe.upper()
    if normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}")
    live = await latest_signal(symbol, normalized, strategy_profile)
    if live.get("status") != "ok":
        return {"status": "unavailable", "message": live.get("message", "Market data is unavailable."), "symbol": symbol, "timeframe": normalized, "broker_execution": {"enabled": False, "orders_enabled": False}}
    market_data = get_candles(symbol, normalized, 500)
    candles = market_data.get("candles", [])[:-1] if market_data.get("status") == "ok" else []
    if len(candles) < 60:
        return {"status": "insufficient_data", "symbol": symbol, "timeframe": normalized, "message": "At least 60 completed candles are required for Phase 3 analysis.", "broker_execution": {"enabled": False, "orders_enabled": False}}
    history = list_history(symbol=symbol, timeframe=normalized, limit=500)
    analysis = build_phase3_analysis(live["signal"], candles, history)
    comparison = build_strategy_comparison(candles, symbol=symbol, timeframe=normalized)
    walk_forward = build_walk_forward_strategy_comparison(candles, symbol=symbol, timeframe=normalized)
    return {**analysis, "strategy_performance_comparison": comparison, "walk_forward_comparison": walk_forward, "symbol": symbol, "timeframe": normalized, "source": market_data.get("source", "MetaTrader 5 terminal"), "strategy_profile": strategy_profile, "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only_shadow_analysis"}}


@app.get("/api/v1/backtesting/phase4", tags=["backtesting"])
async def phase4_historical_backtest(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=365, ge=30, le=730),
    spread_price: float = Query(default=0.20, ge=0),
    slippage_price: float = Query(default=0.05, ge=0),
    commission_price: float = Query(default=0.0, ge=0),
    swap_long_price_per_lot: float = Query(default=0.0, ge=0),
    swap_short_price_per_lot: float = Query(default=0.0, ge=0),
    lot_size: float = Query(default=0.01, gt=0, le=100),
    max_open_trades: int = Query(default=3, ge=1, le=10),
    monte_carlo_simulations: int = Query(default=1000, ge=100, le=10000),
) -> dict[str, Any]:
    """Phase 4 portfolio simulation; costs are explicit price-unit assumptions, never broker orders."""
    from app.phase4_backtesting import run_phase4_backtest, optimize_phase4_parameters
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Phase 4 supports M5, M15, H1 and H4.")
    end = datetime.now(timezone.utc)
    market_data = get_historical_candles(symbol, normalized, end - timedelta(days=days), end)
    if market_data.get("status") != "ok":
        return {"status": market_data.get("status", "unavailable"),
                "message": market_data.get("message", "Historical MT5 data is unavailable."),
                "symbol": symbol, "timeframe": normalized,
                "broker_execution": {"enabled": False, "orders_enabled": False}}
    candles = market_data.get("candles", [])
    report = run_phase4_backtest(
        candles, symbol=symbol, timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
        commission_price=commission_price,
        swap_long_price_per_lot=swap_long_price_per_lot,
        swap_short_price_per_lot=swap_short_price_per_lot,
        lot_size=lot_size, max_open_trades=max_open_trades,
        monte_carlo_simulations=monte_carlo_simulations,
    )
    report["optimization"] = optimize_phase4_parameters(
        candles, symbol=symbol, timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
        commission_price=commission_price,
        swap_long_price_per_lot=swap_long_price_per_lot,
        swap_short_price_per_lot=swap_short_price_per_lot,
        lot_size=lot_size, max_open_trades=max_open_trades,
    )
    report["days_requested"] = days
    report["data_source"] = {
        "provider": market_data.get("source"), "timezone": market_data.get("timezone"),
        "count": market_data.get("count", 0),
        "first_candle_time": market_data.get("first_candle_time"),
        "last_candle_time": market_data.get("last_candle_time"),
        "history_note": "Only history available from the connected MT5 terminal is used.",
    }
    return report

@app.get("/api/v1/backtesting/phase4/validation-suite", tags=["backtesting"])
async def phase4_validation_suite(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    spread_price: float = Query(default=0.20, ge=0),
    slippage_price: float = Query(default=0.05, ge=0),
    commission_price: float = Query(default=0.0, ge=0),
    swap_long_price_per_lot: float = Query(default=0.0),
    swap_short_price_per_lot: float = Query(default=0.0),
    lot_size: float = Query(default=0.01, gt=0, le=100),
    max_open_trades: int = Query(default=1, ge=1, le=10),
    monte_carlo_simulations: int = Query(default=1000, ge=100, le=10000),
) -> dict[str, Any]:
    """Run independent 90/180/365-day tests plus risk and management diagnostics."""
    from app.phase4_validation import build_phase4_validation_report

    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Phase 4 supports M5, M15, H1 and H4.")
    end = datetime.now(timezone.utc)
    periods = {}
    for days in (90, 180, 365):
        market_data = get_historical_candles(
            symbol, normalized, end - timedelta(days=days), end
        )
        if market_data.get("status") != "ok":
            periods[str(days)] = {
                "status": market_data.get("status", "unavailable"),
                "message": market_data.get("message", "Historical MT5 data unavailable."),
                "candle_count": market_data.get("count", 0),
            }
            continue
        candles = market_data.get("candles", [])
        report = build_phase4_validation_report(
            candles, symbol=symbol, timeframe=normalized,
            spread_price=spread_price, slippage_price=slippage_price,
            commission_price=commission_price,
            swap_long_price_per_lot=swap_long_price_per_lot,
            swap_short_price_per_lot=swap_short_price_per_lot,
            lot_size=lot_size, max_open_trades=max_open_trades,
            monte_carlo_simulations=monte_carlo_simulations,
        )
        report["days_requested"] = days
        report["data_source"] = {
            "provider": market_data.get("source"),
            "timezone": market_data.get("timezone"),
            "count": market_data.get("count", 0),
            "first_candle_time": market_data.get("first_candle_time"),
            "last_candle_time": market_data.get("last_candle_time"),
        }
        periods[str(days)] = report

    # These are broker-reported reference values only. Commission and swap
    # remain explicit operator inputs; no cost is inferred or fabricated.
    symbol_spec = get_symbol_specification(symbol)
    tick = get_tick(symbol)
    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": normalized,
        "periods": periods,
        "broker_reference": {
            "symbol_specification": symbol_spec,
            "latest_quote": tick if tick.get("status") == "ok" else {
                "status": tick.get("status"), "message": tick.get("message")
            },
            "cost_calibration_note": (
                "Spread reference comes from the current bid/ask quote. "
                "Commission and swap are not available as reliable per-trade "
                "cost assumptions from this endpoint; enter measured broker "
                "values explicitly. Do not treat symbol tick value as a fee."
            ),
        },
        "cost_inputs": {
            "spread_price": spread_price, "slippage_price": slippage_price,
            "commission_price_round_turn": commission_price,
            "swap_long_price_per_lot_per_rollover": swap_long_price_per_lot,
            "swap_short_price_per_lot_per_rollover": swap_short_price_per_lot,
            "lot_size": lot_size,
        },
        "broker_execution": {
            "enabled": False, "orders_enabled": False,
            "mode": "historical_validation_only",
        },
    }


@app.get("/", include_in_schema=False)
async def root() -> JSONResponse:
    return JSONResponse(
        {
            "service": "Gold AI Trading API",
            "health": "/health",
            "system_status": "/api/v1/system/status",
            "api_docs": "/docs",
        }
    )
