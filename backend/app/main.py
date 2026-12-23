import os
import asyncio
from contextlib import asynccontextmanager, suppress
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

from app.mt5_market_data import TIMEFRAMES, connection_status, get_candles, get_historical_candles, get_tick, get_symbol_specification, get_account_snapshot, calculate_position_size, get_open_positions_snapshot
from app.indicators import calculate_indicators
from app.signals import generate_signal, analyze_multi_timeframe, build_confluence_analysis, detect_market_structure, detect_support_resistance_and_liquidity, detect_order_blocks_and_fvg, detect_premium_discount
from app.btc_strategy import generate_btc_signal
from app.master_decision import apply_master_decision
from app.risk_guard import get_risk_guard_state, set_kill_switch, evaluate_signal_risk
from app.binance_market_data import get_binance_candles, get_binance_ticker
from app.signal_history import init_db, record_signal, resolve_outcomes, list_history, history_stats, init_shadow_db, record_shadow_assessment, resolve_shadow_outcomes, shadow_history_stats, list_shadow_history, risk_monitor_stats, update_journal_entry, loss_analysis_stats
from app.paper_trading import init_paper_db, create_account as create_paper_account, get_account as get_paper_account, open_trade as open_paper_trade, open_verified_manual_trade, close_trade as close_paper_trade, list_trades as list_paper_trades
from app.paper_monitor import monitor_open_trades
from app.paper_monitor_worker import run_paper_monitor_worker, get_paper_monitor_status, paper_monitor_enabled
from app.paper_auto_trader import run_paper_auto_trader_worker, get_paper_auto_trader_status, paper_auto_trader_enabled
from app.strategy_context import analyze_strategy_context
from app.strategy_profiles import list_strategy_profiles, evaluate_strategy_profile, compare_strategy_profiles
from app.intelligence import build_intelligence_report
from app.market_sessions import get_market_session
from app.news_calendar import list_calendar_events
from app.llm_provider import get_llm_status, generate_llm_answer
from app.agents import build_agent_report
from app.entry_confirmation import analyze_entry_confirmation
from app.candle_utils import get_completed_candles
from app.smc_backtesting import run_smc_backtest
from app.assistant import answer_market_question
from app.btc_backtesting import run_btc_backtest
from app.backtesting import build_monte_carlo_report, run_backtest, run_backtest_v2, build_validation_report, build_walk_forward_report, build_strategy_diagnostics, build_strategy_comparison, build_walk_forward_strategy_comparison
from app.research_knowledge import list_research_knowledge
from app.historical_data_audit import audit_historical_candles
from app.xauusd_strategy_research import run_xauusd_strategy_research, run_xauusd_strategy_validation, run_xauusd_strategy_cost_sensitivity


def _cors_origins() -> list[str]:
    raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def app_lifespan(application: FastAPI):
    """Run isolated paper position monitoring and the opt-in paper-entry worker."""
    background_tasks = []
    if paper_monitor_enabled():
        background_tasks.append(asyncio.create_task(run_paper_monitor_worker()))
    if paper_auto_trader_enabled():
        background_tasks.append(asyncio.create_task(run_paper_auto_trader_worker()))
    try:
        yield
    finally:
        for task in background_tasks:
            task.cancel()
        for task in background_tasks:
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(
    title="Gold AI Trading API",
    version="0.1.0",
    description=(
        "Local development API. Read-only MT5 market data, rule-based signals, "
        "SQLite signal history and outcome tracking. Broker execution is disabled."
    ),
    docs_url="/docs",
    redoc_url=None,
    lifespan=app_lifespan,
)

init_db()
init_shadow_db()
init_paper_db()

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


@app.get("/api/v1/research/knowledge", tags=["research"])
async def research_knowledge_catalogue() -> dict[str, Any]:
    """Return original, source-attributed XAUUSD research concepts; no signals or orders."""
    return list_research_knowledge()


@app.get("/api/v1/research/data-coverage", tags=["research"])
async def research_data_coverage(
    timeframe: str = Query(default="H1"),
    years: int = Query(default=10, ge=1, le=10),
) -> dict[str, Any]:
    """Audit broker-supplied XAUUSD H1/H4 history; never fills missing candles."""
    normalized = timeframe.upper()
    if normalized not in {"H1", "H4"}:
        raise HTTPException(status_code=422, detail="Ten-year coverage audit supports H1 and H4 only.")
    end = datetime.now(timezone.utc)
    start = end.replace(year=end.year - years)
    market_data = get_historical_candles("XAUUSD", normalized, start, end)
    if market_data.get("status") not in {"ok", "empty"}:
        return {
            "status": market_data.get("status", "unavailable"),
            "symbol": "XAUUSD",
            "timeframe": normalized,
            "years_requested": years,
            "message": market_data.get("message", "MT5 historical data is unavailable."),
            "broker_execution": {
                "enabled": False,
                "orders_enabled": False,
                "mode": "historical_research_only",
            },
        }
    report = audit_historical_candles(market_data, normalized, start, end)
    report["years_requested"] = years
    report["retrieval"] = {
        "chunks_requested": market_data.get("chunks_requested", 0),
        "chunks_succeeded": market_data.get("chunks_succeeded", 0),
        "note": market_data.get("retrieval_note"),
    }
    return report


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


@app.get("/api/v1/market-data/diagnostics", tags=["market-data"])
async def market_data_diagnostics(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="H1"),
) -> dict[str, Any]:
    """Separate terminal connectivity, historical candle availability and fresh quote validation."""
    normalized = timeframe.upper()
    if normalized not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )

    is_btc = symbol.upper() in {"BTCUSD", "BTCUSD.", "BTCUSDT"}
    terminal = {"status": "connected", "provider": "Binance Spot"} if is_btc else connection_status()
    diagnostics_candle_limit = 200
    market_data = (
        get_binance_candles(normalized, diagnostics_candle_limit)
        if is_btc else get_candles(symbol, normalized, diagnostics_candle_limit)
    )
    candles = market_data.get("candles", []) if market_data.get("status") == "ok" else []
    completed = get_completed_candles(candles, normalized) if candles else []
    latest = completed[-1] if completed else None
    candle_age_seconds = None
    candle_status = "unavailable"
    if latest and latest.get("time"):
        try:
            candle_time = datetime.fromisoformat(str(latest["time"]).replace("Z", "+00:00"))
            if candle_time.tzinfo is None:
                raise ValueError("Candle timestamp has no timezone.")
            candle_age_seconds = round((datetime.now(timezone.utc) - candle_time.astimezone(timezone.utc)).total_seconds(), 2)
            interval_seconds = {
                "M1": 60, "M2": 120, "M3": 180, "M4": 240, "M5": 300,
                "M6": 360, "M10": 600, "M12": 720, "M15": 900, "M20": 1200,
                "M30": 1800, "H1": 3600, "H2": 7200, "H3": 10800,
                "H4": 14400, "H6": 21600, "H8": 28800, "H12": 43200, "D1": 86400,
                "W1": 604800, "MN1": 2592000,
            }[normalized]
            candle_status = "fresh" if 0 <= candle_age_seconds <= interval_seconds * 2 else "stale"
        except (TypeError, ValueError, OverflowError):
            candle_status = "invalid_timestamp"

    quote = get_binance_ticker() if is_btc else get_tick(symbol)
    quote_status = quote.get("status", "unavailable")
    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": normalized,
        "terminal": terminal,
        "historical_candles": {
            "status": "available" if latest else market_data.get("status", "unavailable"),
            "provider": market_data.get("source", "Binance Spot" if is_btc else "MetaTrader 5 terminal"),
            "count": len(completed),
            "requested_count": diagnostics_candle_limit,
            "returned_candle_count": len(candles),
            "completed_candle_count": len(completed),
            "forming_candle_excluded": len(candles) > len(completed),
            "latest_completed_candle_time": latest.get("time") if latest else None,
            "age_seconds": candle_age_seconds,
            "freshness": candle_status,
            "message": market_data.get("message"),
        },
        "live_quote": {
            "status": quote_status,
            "price": quote.get("price"),
            "bid": quote.get("bid"),
            "ask": quote.get("ask"),
            "age_seconds": quote.get("age_seconds"),
            "message": quote.get("message"),
        },
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
    }


@app.get("/api/v1/market-data/session", tags=["market-data"])
async def market_data_session() -> dict[str, Any]:
    """Return indicative DST-aware FX sessions; not broker-specific gold hours."""
    return get_market_session()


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
    if symbol.upper() in {"BTCUSD", "BTCUSD.", "BTCUSDT"}:
        return get_binance_candles(normalized_timeframe, count)
    return get_candles(symbol, normalized_timeframe, count)


@app.get("/api/v1/market-data/candles/history", tags=["market-data"])
async def market_data_candle_history(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    start: datetime = Query(...),
    end: datetime = Query(...),
) -> dict[str, Any]:
    """Read an earlier bounded MT5 candle range for chart history pagination; read-only."""
    normalized_timeframe = timeframe.upper()
    if normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(status_code=422, detail="start and end must include a timezone.")
    start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    if start_utc >= end_utc:
        raise HTTPException(status_code=422, detail="start must be earlier than end.")
    if (end_utc - start_utc) > timedelta(days=730):
        raise HTTPException(status_code=422, detail="Historical chart range cannot exceed 730 days.")
    return get_historical_candles(symbol, normalized_timeframe, start_utc, end_utc)


@app.get("/api/v1/market-data/tick", tags=["market-data"])
def market_data_tick(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
) -> dict[str, Any]:
    """Return the latest read-only quote from Binance Spot for BTC or MT5 for broker symbols."""
    if symbol.upper() in {"BTCUSD", "BTCUSD.", "BTCUSDT"}:
        return get_binance_ticker()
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

    market_data = (get_binance_candles(normalized_timeframe, count)
                   if symbol.upper() in {"BTCUSD", "BTCUSD.", "BTCUSDT"}
                   else get_candles(symbol, normalized_timeframe, count))
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "symbol": symbol,
            "timeframe": normalized_timeframe,
            "message": market_data.get("message", "MT5 market data is unavailable."),
            "count": 0,
            "indicators": [],
        }

    completed = get_completed_candles(market_data["candles"], normalized_timeframe)
    calculated = calculate_indicators(completed)
    return {
        **calculated,
        "symbol": symbol,
        "timeframe": normalized_timeframe,
        "source": market_data.get("source", "MetaTrader 5 terminal"),
        "latest_candle": completed[-1] if completed else None,
        "latest": calculated["indicators"][-1] if calculated["indicators"] else None,
        "latest_completed_candle_time": completed[-1].get("time") if completed else None,
        "completed_candle_count": len(completed),
        "forming_candle_excluded": len(completed) < len(market_data["candles"]),
    }



@app.get("/api/v1/market-data/structure", tags=["market-data"])
async def market_data_structure(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    count: int = Query(default=200, ge=10, le=500),
) -> dict[str, Any]:
    """Return historical SMC context from completed candles; no fresh tick or trade execution required."""
    normalized_timeframe = timeframe.upper()
    if normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )

    is_btc = symbol.upper() in {"BTCUSD", "BTCUSD.", "BTCUSDT"}
    market_data = (get_binance_candles(normalized_timeframe, count)
                   if is_btc else get_candles(symbol, normalized_timeframe, count))
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "symbol": symbol,
            "timeframe": normalized_timeframe,
            "message": market_data.get("message", "Historical candles are unavailable."),
            "structure": {"status": "unavailable"},
            "liquidity": {"status": "unavailable"},
            "zones": {"status": "unavailable"},
            "premium_discount": {"status": "unavailable"},
            "historical_only": True,
            "trade_ready": False,
        }

    all_candles = market_data.get("candles", [])
    completed = get_completed_candles(all_candles, normalized_timeframe)
    # SMC context needs enough completed bars for stable swing structure and
    # displacement/ATR-based zone analysis. Ten bars are not sufficient.
    if len(completed) < 30:
        return {
            "status": "insufficient_data",
            "symbol": symbol,
            "timeframe": normalized_timeframe,
            "message": "At least 30 completed candles are required for structure analysis.",
            "structure": {"status": "insufficient_data"},
            "liquidity": {"status": "insufficient_data"},
            "zones": {"status": "insufficient_data"},
            "premium_discount": {"status": "insufficient_data"},
            "completed_candles": len(completed),
            "historical_only": True,
            "trade_ready": False,
        }

    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": normalized_timeframe,
        "source": market_data.get("source", "MetaTrader 5 historical candles"),
        "completed_candles": len(completed),
        "latest_completed_candle_time": completed[-1].get("time"),
        "structure": detect_market_structure(completed),
        "liquidity": detect_support_resistance_and_liquidity(completed),
        "zones": detect_order_blocks_and_fvg(completed),
        "premium_discount": detect_premium_discount(completed),
        "historical_only": True,
        "trade_ready": False,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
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
        market_data = (get_binance_candles(timeframe, 200)
                       if symbol.upper() in {"BTCUSD", "BTCUSD.", "BTCUSDT"}
                       else get_candles(symbol, timeframe, 200))
        sources[timeframe] = market_data.get("source")
        candles_by_timeframe[timeframe] = (
            market_data.get("candles", []) if market_data.get("status") == "ok" else []
        )
    analysis = analyze_multi_timeframe(candles_by_timeframe, timeframes)
    return {
        **analysis, "symbol": symbol, "source_by_timeframe": sources,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }


@app.get("/api/v1/strategy/profiles", tags=["strategy"])
async def strategy_profiles() -> dict[str, Any]:
    """List transparent strategy presets and their thresholds; no execution."""
    return list_strategy_profiles()


@app.get("/api/v1/setups/entry-confirmation", tags=["setups"])
async def smc_entry_confirmation(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
) -> dict[str, Any]:
    """Build a conservative H1 SMC setup from completed candles; never opens a trade."""
    normalized_symbol = symbol.upper()
    is_btc = normalized_symbol in {"BTCUSD", "BTCUSD.", "BTCUSDT"}
    timeframes = ("M5", "M15", "H1", "H4")
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    sources: dict[str, str | None] = {}
    for tf in timeframes:
        response = (
            get_binance_candles(tf, 200) if is_btc
            else get_candles(symbol, tf, count=200)
        )
        sources[tf] = response.get("source")
        candles_by_timeframe[tf] = (
            response.get("candles", []) if response.get("status") == "ok" else []
        )
    risk_state = get_risk_guard_state()
    paper_account = get_paper_account()
    result = analyze_entry_confirmation(candles_by_timeframe, risk_state, paper_account)
    result.update({
        "symbol": symbol,
        "data_sources": sources,
        "historical_only": True,
        "trade_ready": False,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "paper_only"},
    })
    if any(not candles_by_timeframe.get(tf) for tf in timeframes):
        result["status"] = "unavailable"
        result["direction"] = "WAIT"
        result["paper_setup_eligible"] = False
        result["reason"] = "One or more required timeframe candle feeds are unavailable."
        result["plan"] = {
            "entry_reference": None, "stop_loss": None, "take_profits": [],
            "price_basis": "historical completed candles only",
        }
    return result


@app.get("/api/v1/agents/analysis", tags=["agents"])
async def specialist_agent_analysis(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
) -> dict[str, Any]:
    """Run the deterministic specialist pipeline on completed historical candles only.

    This analysis endpoint deliberately does not require a live tick. It is
    informational and never creates a signal-history record or submits orders.
    The separate live-signal endpoint retains its fresh-quote validation.
    """
    normalized = timeframe.upper()
    if normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe: {normalized}")

    is_btc = symbol.upper() in {"BTCUSD", "BTCUSD.", "BTCUSDT"}
    primary = (
        get_binance_candles(normalized, 200)
        if is_btc
        else get_candles(symbol, normalized, count=200)
    )
    if primary.get("status") != "ok":
        return {
            "status": "unavailable",
            "symbol": symbol,
            "timeframe": normalized,
            "message": primary.get("message", "Historical candle data is unavailable."),
            "data_source": primary.get("source"),
            "historical_only": True,
            "trade_ready": False,
            "agents": [],
            "master_controller": {
                "status": "unavailable",
                "autonomous_workers": False,
                "broker_execution": False,
            },
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
        }

    candles = primary.get("candles", [])
    completed = get_completed_candles(candles, normalized)
    if len(completed) < 30:
        return {
            "status": "insufficient_data",
            "symbol": symbol,
            "timeframe": normalized,
            "message": "At least 30 completed candles are required for specialist analysis.",
            "data_source": primary.get("source"),
            "completed_candles": len(completed),
            "latest_completed_candle_time": completed[-1].get("time") if completed else None,
            "historical_only": True,
            "trade_ready": False,
            "agents": [],
            "master_controller": {
                "status": "unavailable",
                "autonomous_workers": False,
                "broker_execution": False,
            },
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
        }

    signal = generate_btc_signal(candles) if is_btc else generate_signal(completed, forming_candle_present=False)
    signal["symbol"] = symbol
    signal["timeframe"] = normalized
    context = analyze_strategy_context(completed, signal.get("candle_time"))

    timeframes = ("M5", "M15", "H1", "H4")
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    for tf in timeframes:
        response = (
            primary
            if tf == normalized
            else (get_binance_candles(tf, 200) if is_btc else get_candles(symbol, tf, count=200))
        )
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
    signal["strategy_context"] = context
    signal = apply_master_decision(signal, multi_timeframe, confluence)
    report = build_agent_report(signal, context, multi_timeframe, confluence)
    report.update({
        "data_source": primary.get("source", "historical candles"),
        "completed_candles": len(completed),
        "latest_completed_candle_time": completed[-1].get("time"),
        "historical_only": True,
        "trade_ready": False,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
    })
    return report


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

    # BTC uses the live Binance public ticker; MT5 symbols retain the 120-second quote gate.
    is_btc = symbol.upper() in {"BTCUSD", "BTCUSD.", "BTCUSDT"}
    tick_data = get_binance_ticker() if is_btc else get_tick(symbol)
    if tick_data.get("status") != "ok":
        return {
            "status": "unavailable",
            "symbol": symbol,
            "timeframe": normalized_timeframe,
            "message": tick_data.get(
                "message", "Fresh MT5 quote unavailable. Signal generation blocked."
            ),
            "tick_status": tick_data.get("status"),
            "tick_age_seconds": tick_data.get("age_seconds"),
            "signal": {
                "status": "no_trade",
                "direction": "WAIT",
                "reason": "Fresh market quote validation failed. No signal generated.",
                "entry": None,
                "stop_loss": None,
                "take_profits": [],
                "confidence": 0,
                "risk_reward": None,
            },
            "broker_execution": {
                "enabled": False,
                "orders_enabled": False,
                "mode": "signal_only",
            },
        }

    global_guard = get_risk_guard_state()
    if global_guard.get("status") != "ok" or global_guard.get("kill_switch_enabled"):
        reason = ("Emergency kill switch is enabled." if global_guard.get("kill_switch_enabled")
                  else "Risk guard state unavailable; fail-closed.")
        return {
            "status": "ok", "symbol": symbol, "timeframe": normalized_timeframe,
            "signal": {"status": "no_trade", "direction": "WAIT", "reason": reason,
                       "entry": None, "stop_loss": None, "take_profits": [],
                       "confidence": 0, "risk_reward": None,
                       "risk_guard": {"allowed": False, "status": "blocked", "reason": reason}},
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
        }
    # Gold/MT5 signal approvals require verified account risk and an inactive kill switch.
    if not is_btc:
        account_risk = evaluate_signal_risk(get_account_snapshot())
        if not account_risk.get("allowed"):
            blocked_signal = {
                "status": "no_trade", "direction": "WAIT",
                "reason": account_risk.get("reason", "Risk guard blocked signal generation."),
                "entry": None, "stop_loss": None, "take_profits": [],
                "confidence": 0, "risk_reward": None,
                "risk_guard": account_risk,
            }
            return {
                "status": "ok", "symbol": symbol, "timeframe": normalized_timeframe,
                "signal": blocked_signal,
                "risk_guard": account_risk,
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
            }

    market_data = (get_binance_candles(normalized_timeframe, 200)
                   if is_btc else get_candles(symbol, normalized_timeframe, 200))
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

    # Exclude only a genuinely active candle; during market closure the final row may be complete.
    completed_candles = get_completed_candles(market_data["candles"], normalized_timeframe)
    resolve_outcomes(symbol, normalized_timeframe, completed_candles)
    resolve_shadow_outcomes(symbol, normalized_timeframe, completed_candles)
    signal = (
        generate_btc_signal(market_data["candles"])
        if is_btc
        else generate_signal(completed_candles, forming_candle_present=False)
    )
    signal["strategy_context"] = analyze_strategy_context(
        completed_candles, signal.get("candle_time")
    )

    # Enforced master-controller integration: confluence and timeframe checks
    # determine whether a baseline BUY/SELL is approved or converted to WAIT.
    timeframes = ("M5", "M15", "H1", "H4") if is_btc else ("M5", "M15", "H1", "H4", "D1")
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    sources: dict[str, str | None] = {}
    for tf in timeframes:
        if tf == normalized_timeframe:
            tf_data = market_data
        else:
            tf_data = (get_binance_candles(tf, 200) if is_btc else get_candles(symbol, tf, 200))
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
    # Final deterministic controller validates all specialist evidence.
    from app.candle_utils import validate_live_candles
    freshness = {tf: validate_live_candles(rows, tf) for tf, rows in candles_by_timeframe.items()}
    freshness[normalized_timeframe] = validate_live_candles(market_data["candles"], normalized_timeframe)
    signal["live_data_validation"] = freshness
    signal["setup_role"] = "primary" if normalized_timeframe == "M15" else "research"
    signal = apply_master_decision(signal, multi_timeframe, confluence)
    if not is_btc and signal.get("direction") in {"BUY", "SELL"}:
        fresh = all(row["status"] == "fresh" for row in freshness.values())
        timing = multi_timeframe.get("timeframes", {}).get("M5", {}).get("trend")
        aligned = timing == ("bullish" if signal["direction"] == "BUY" else "bearish")
        checks = signal["master_decision"]["checks"]
        checks.update(live_candles_fresh=fresh, primary_m15=normalized_timeframe == "M15", m5_timing_aligned=aligned)
        signal["master_decision"].update(passed=sum(checks.values()), total=len(checks))
        if not all(checks.values()):
            signal["master_decision"].update(status="blocked", final_direction="WAIT")
            signal.update(direction="WAIT", status="no_trade", entry=None, stop_loss=None,
                          take_profits=[], confidence=0, risk_reward=None,
                          reason="Live freshness, M15 setup or M5 timing validation failed.")
    signal["strategy_profile"] = evaluate_strategy_profile(
        strategy_profile, confluence, multi_timeframe, signal.get("strategy_context", {})
    )
    signal["strategy_profile_comparison"] = compare_strategy_profiles(
        confluence, multi_timeframe, signal.get("strategy_context", {})
    )
    signal["confluence_filter_mode"] = "enforced"
    signal["confluence_filter_applied"] = True

    # Gold position sizing is a broker-native 1% equity-risk calculation only.
    # It is advisory metadata: no order is submitted and BTC Spot is not treated as an MT5 CFD.
    if not is_btc and signal.get("direction") in {"BUY", "SELL"} and signal.get("entry") is not None and signal.get("stop_loss") is not None:
        try:
            risk_percent = float(os.getenv("RISK_PER_TRADE_PERCENT", "1.0"))
            if not (0 < risk_percent <= 1.0):
                raise ValueError("RISK_PER_TRADE_PERCENT must be greater than 0 and no more than 1.0.")
            signal["position_sizing"] = calculate_position_size(
                symbol, signal["direction"], float(signal["entry"]),
                float(signal["stop_loss"]), risk_percent
            )
        except (TypeError, ValueError) as exc:
            signal["position_sizing"] = {
                "status": "configuration_error", "message": str(exc),
                "recommended_volume_lots": None,
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only_calculation"},
            }
    elif is_btc:
        signal["position_sizing"] = {
            "status": "not_applicable",
            "message": "BTC signal uses Binance Spot data; no Vantage BTC CFD contract specification is assumed.",
            "recommended_volume_lots": None,
        }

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




@app.get("/api/v1/risk/open-positions", tags=["risk"])
async def risk_open_positions() -> dict[str, Any]:
    """Read current open MT5 positions and broker-calculated stop-loss exposure; no orders."""
    return get_open_positions_snapshot()

@app.get("/api/v1/risk/guard", tags=["risk"])
async def risk_guard_status() -> dict[str, Any]:
    """Return persistent emergency stop and daily-loss guard state."""
    return get_risk_guard_state()


@app.post("/api/v1/risk/guard/kill-switch", tags=["risk"])
async def risk_guard_kill_switch(payload: dict[str, Any]) -> dict[str, Any]:
    """Enable/disable the persistent signal and paper-entry emergency stop."""
    enabled = payload.get("enabled")
    if not isinstance(enabled, bool):
        raise HTTPException(status_code=422, detail="enabled must be a boolean.")
    return set_kill_switch(enabled)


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

@app.get("/api/v1/signals/loss-analysis", tags=["signals"])
async def signals_loss_analysis(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None),
) -> dict[str, Any]:
    """Describe recorded losing outcomes and evidence coverage; no causal claims or orders."""
    normalized_timeframe = timeframe.upper() if timeframe else None
    if normalized_timeframe and normalized_timeframe not in TIMEFRAMES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}",
        )
    return loss_analysis_stats(symbol=symbol, timeframe=normalized_timeframe)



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


@app.get("/api/v1/backtesting/btc", tags=["backtesting"])
async def btc_historical_backtest(
    timeframe: str = Query(default="M15"),
    count: int = Query(default=500, ge=72, le=500),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    fee_rate: float = Query(default=0.0, ge=0, lt=1),
) -> dict[str, Any]:
    """Run BTCUSDT Binance Spot simulation; never routes orders to Binance or MT5."""
    normalized = timeframe.upper()
    if normalized not in {"M1", "M5", "M15", "M30", "H1", "H4", "D1"}:
        raise HTTPException(status_code=422, detail="Unsupported BTC backtest timeframe.")
    market_data = get_binance_candles(normalized, count)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "symbol": "BTCUSDT", "timeframe": normalized,
            "message": market_data.get("message", "Binance Spot candle data unavailable."),
            "data_source": "Binance Spot public API",
            "broker_execution": {"enabled": False, "orders_enabled": False},
        }
    report = run_btc_backtest(
        market_data["candles"], timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
        fee_rate=fee_rate,
    )
    report["data_source"] = {
        "provider": market_data.get("source"),
        "candles_received": market_data.get("count", 0),
        "first_candle_time": market_data["candles"][0].get("time"),
        "last_candle_time": market_data["candles"][-1].get("time"),
        "history_note": "Limited to the most recent Binance Spot klines returned by the public API.",
    }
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




@app.get("/api/v1/backtesting/smc", tags=["backtesting"])
async def historical_smc_backtest(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    days: int = Query(default=90, ge=1, le=365),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
) -> dict[str, Any]:
    """Run H1 SMC entry-confirmation simulation using completed M5/M15/H1/H4 candles only."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    candles_by_timeframe: dict[str, list[dict[str, Any]]] = {}
    sources: dict[str, Any] = {}
    for timeframe in ("M5", "M15", "H1", "H4"):
        market_data = get_historical_candles(symbol, timeframe, start, end)
        if market_data.get("status") != "ok":
            return {
                "status": market_data.get("status", "unavailable"),
                "message": market_data.get("message", f"Historical {timeframe} candles are unavailable."),
                "symbol": symbol, "timeframe": "H1", "days_requested": days,
                "data_source": sources,
                "historical_only": True, "trade_ready": False, "paper_trade_created": False,
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_smc_simulation_only"},
            }
        candles_by_timeframe[timeframe] = get_completed_candles(market_data.get("candles", []), timeframe)
        sources[timeframe] = {
            "provider": market_data.get("source"),
            "timezone": market_data.get("timezone"),
            "candles_received": market_data.get("count", len(market_data.get("candles", []))),
            "first_candle_time": market_data.get("first_candle_time"),
            "last_candle_time": candles_by_timeframe[timeframe][-1].get("time") if candles_by_timeframe[timeframe] else None,
        }
    report = run_smc_backtest(
        candles_by_timeframe, symbol=symbol,
        spread_price=spread_price, slippage_price=slippage_price,
    )
    report["days_requested"] = days
    report["data_source"] = sources
    return report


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


@app.get("/api/v1/paper/monitor/status", tags=["paper-trading"])
async def paper_monitor_status() -> dict[str, Any]:
    """Report background paper-monitor health without running a monitoring cycle."""
    return get_paper_monitor_status()


@app.get("/api/v1/paper/auto/status", tags=["paper-trading"])
async def paper_auto_trader_status() -> dict[str, Any]:
    """Report autonomous paper-entry worker state; never triggers an entry."""
    return get_paper_auto_trader_status()


@app.get("/api/v1/paper/account", tags=["paper-trading"])
async def paper_account_get() -> dict[str, Any]:
    """Return the isolated virtual account; no broker account data is used."""
    return get_paper_account()


@app.post("/api/v1/paper/account", tags=["paper-trading"])
async def paper_account_create(payload: dict[str, Any]) -> dict[str, Any]:
    """Initialize a virtual account. Starting balance must be explicitly supplied."""
    try:
        account = create_paper_account(
            payload.get("starting_balance"),
            payload.get("currency", "USD"),
            payload.get("risk_percent", 0.5),
            payload.get("daily_loss_limit_percent", 2.0),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "account": account,
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "paper_only"}}


@app.post("/api/v1/paper/trades", tags=["paper-trading"])
async def paper_trade_open(payload: dict[str, Any]) -> dict[str, Any]:
    """Open one simulated position using risk-based virtual units, never broker lots."""
    try:
        account = get_paper_account()
        opener = open_verified_manual_trade if account.get("currency") == "AUD" else open_paper_trade
        result = opener(
            payload.get("symbol", "XAUUSD"), payload.get("direction"),
            payload.get("entry"), payload.get("stop_loss"), payload.get("take_profit"),
            payload.get("spread_price", 0.0), payload.get("slippage_price", 0.0),
            payload.get("notes", ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return result


@app.get("/api/v1/paper/trades", tags=["paper-trading"])
async def paper_trade_list(
    status: str | None = Query(default=None, pattern=r"^(open|closed)$"),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    """List virtual positions and closed paper-trade journal entries."""
    items = list_paper_trades(status, limit)
    return {"status": "ok", "items": items,
            "count": len(items),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "paper_only"}}


@app.post("/api/v1/paper/trades/{trade_id}/close", tags=["paper-trading"])
async def paper_trade_close(trade_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    """Close a virtual position at a simulated exit price; never sends broker orders."""
    try:
        return close_paper_trade(
            trade_id, payload.get("exit_price"),
            payload.get("spread_price", 0.0), payload.get("slippage_price", 0.0),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/paper/monitor", tags=["paper-trading"])
async def paper_trade_monitor(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run one fresh-quote SL/TP monitoring cycle for open virtual positions only."""
    data = payload or {}
    try:
        return monitor_open_trades(
            symbol=data.get("symbol"),
            slippage_price=data.get("slippage_price", 0.0),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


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

@app.get("/api/v1/research/strategy-comparison", tags=["research"])
async def xauusd_research_strategy_comparison(
    timeframe: str = Query(default="H1"),
    years: int = Query(default=10, ge=1, le=10),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    commission_price: float = Query(default=0.0, ge=0),
) -> dict[str, Any]:
    """Run independent XAUUSD strategy hypotheses on broker history; never submits orders."""
    normalized = timeframe.upper()
    if normalized not in {"H1", "H4"}:
        raise HTTPException(status_code=422, detail="Strategy research supports H1 and H4 only.")
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=365.25 * years)
    market_data = get_historical_candles("XAUUSD", normalized, start, end)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "symbol": "XAUUSD", "timeframe": normalized, "years_requested": years,
            "message": market_data.get("message", "MT5 historical data is unavailable."),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_research_only"},
        }
    completed_candles = get_completed_candles(market_data.get("candles", []), normalized)
    try:
        report = run_xauusd_strategy_research(
            completed_candles, timeframe=normalized, years_requested=years,
            spread_price=spread_price, slippage_price=slippage_price,
            commission_price=commission_price,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    for strategy in report.get("strategies", []):
        strategy["trade_count_including_open"] = len(strategy.pop("trades", []))
    report["data_source"] = {
        "provider": market_data.get("source"),
        "count": len(completed_candles),
        "returned_candle_count": len(market_data.get("candles", [])),
        "forming_candle_excluded": len(completed_candles) < len(market_data.get("candles", [])),
        "first_candle_time": completed_candles[0].get("time") if completed_candles else None,
        "last_candle_time": completed_candles[-1].get("time") if completed_candles else None,
        "chunks_requested": market_data.get("chunks_requested"),
        "chunks_succeeded": market_data.get("chunks_succeeded"),
    }
    report["broker_execution"] = {
        "enabled": False, "orders_enabled": False, "mode": "historical_research_only"
    }
    return report




@app.get("/api/v1/research/strategy-validation", tags=["research"])
async def xauusd_research_strategy_validation(
    timeframe: str = Query(default="H1"),
    years: int = Query(default=10, ge=1, le=10),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    commission_price: float = Query(default=0.0, ge=0),
    train_fraction: float = Query(default=0.70, ge=0.5, le=0.85),
    folds: int = Query(default=5, ge=2, le=8),
) -> dict[str, Any]:
    """Run chronological XAUUSD holdout and fixed-rule walk-forward validation."""
    normalized = timeframe.upper()
    if normalized not in {"H1", "H4"}:
        raise HTTPException(status_code=422, detail="Strategy validation supports H1 and H4 only.")
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=365.25 * years)
    market_data = get_historical_candles("XAUUSD", normalized, start, end)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "symbol": "XAUUSD", "timeframe": normalized, "years_requested": years,
            "message": market_data.get("message", "MT5 historical data is unavailable."),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_research_only"},
        }
    completed_candles = get_completed_candles(market_data.get("candles", []), normalized)
    try:
        report = run_xauusd_strategy_validation(
            completed_candles, timeframe=normalized,
            spread_price=spread_price, slippage_price=slippage_price,
            commission_price=commission_price, train_fraction=train_fraction,
            fold_count=folds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report["years_requested"] = years
    report["data_source"] = {
        "provider": market_data.get("source"),
        "count": len(completed_candles),
        "returned_candle_count": len(market_data.get("candles", [])),
        "forming_candle_excluded": len(completed_candles) < len(market_data.get("candles", [])),
        "first_candle_time": completed_candles[0].get("time") if completed_candles else None,
        "last_candle_time": completed_candles[-1].get("time") if completed_candles else None,
        "chunks_requested": market_data.get("chunks_requested"),
        "chunks_succeeded": market_data.get("chunks_succeeded"),
    }
    report["broker_execution"] = {
        "enabled": False, "orders_enabled": False, "mode": "historical_research_only"
    }
    return report


@app.get("/api/v1/research/strategy-cost-sensitivity", tags=["research"])
async def xauusd_research_strategy_cost_sensitivity(
    timeframe: str = Query(default="H1"),
    years: int = Query(default=10, ge=1, le=10),
    commission_price: float = Query(default=0.0, ge=0),
    folds: int = Query(default=5, ge=2, le=8),
) -> dict[str, Any]:
    """Stress fixed XAUUSD strategies under illustrative spread/slippage scenarios."""
    normalized = timeframe.upper()
    if normalized not in {"H1", "H4"}:
        raise HTTPException(status_code=422, detail="Cost sensitivity supports H1 and H4 only.")
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=365.25 * years)
    market_data = get_historical_candles("XAUUSD", normalized, start, end)
    if market_data.get("status") != "ok":
        return {
            "status": market_data.get("status", "unavailable"),
            "symbol": "XAUUSD", "timeframe": normalized, "years_requested": years,
            "message": market_data.get("message", "MT5 historical data is unavailable."),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_research_only"},
        }
    completed_candles = get_completed_candles(market_data.get("candles", []), normalized)
    try:
        report = run_xauusd_strategy_cost_sensitivity(
            completed_candles, timeframe=normalized,
            commission_price=commission_price, fold_count=folds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report["years_requested"] = years
    report["data_source"] = {
        "provider": market_data.get("source"),
        "count": len(completed_candles),
        "returned_candle_count": len(market_data.get("candles", [])),
        "forming_candle_excluded": len(completed_candles) < len(market_data.get("candles", [])),
        "first_candle_time": completed_candles[0].get("time") if completed_candles else None,
        "last_candle_time": completed_candles[-1].get("time") if completed_candles else None,
        "chunks_requested": market_data.get("chunks_requested"),
        "chunks_succeeded": market_data.get("chunks_succeeded"),
    }
    report["broker_execution"] = {
        "enabled": False, "orders_enabled": False, "mode": "historical_research_only"
    }
    return report
