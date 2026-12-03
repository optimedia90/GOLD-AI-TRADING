import os
import sqlite3
import csv
from collections import deque
from time import perf_counter
from io import StringIO
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi import HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder

from app.mt5_market_data import TIMEFRAMES, connection_status, get_candles, get_historical_candles, get_tick, get_symbol_specification, get_account_snapshot, get_open_positions, get_closed_trade_streak
from app.indicators import calculate_indicators
from app.signals import generate_signal, analyze_multi_timeframe, build_confluence_analysis
from app.phase7_signal_lifecycle import build_signal_lifecycle
from app.phase8_smc import build_smc_analysis
from app.phase10_risk import calculate_position_size, assess_risk_limits, build_exposure_diagnostics, build_risk_analytics
from app.phase10_tracking import record_equity_snapshot, calculate_portfolio_correlation
from app.phase11_journal import init_trade_journal, create_trade, update_trade, list_trades, build_trade_analytics, export_csv, build_pdf_report
from app.signal_history import init_db, record_signal, resolve_outcomes, list_history, history_stats, init_shadow_db, record_shadow_assessment, resolve_shadow_outcomes, shadow_history_stats, list_shadow_history, risk_monitor_stats, update_journal_entry, database_health
from app.strategy_context import analyze_strategy_context
from app.advanced_strategy import analyze_advanced_strategy
from app.strategy_profiles import list_strategy_profiles, evaluate_strategy_profile, compare_strategy_profiles
from app.intelligence import build_intelligence_report
from app.phase3_analysis import build_phase3_analysis
from app.assistant import answer_market_question
from app.phase13_ai import answer_with_optional_llm, provider_status as ai_provider_status, monthly_usage as ai_monthly_usage
from app.phase14_orchestrator import run_orchestration, orchestration_health, list_orchestration_audit
from app.phase15_validation import (init_phase15_db, build_historical_validation, record_shadow_signal, reconcile_shadow_candle, shadow_status, stability_report)
from app.security import (authenticate_password, enforce_rate_limit, request_identity, security_enabled, validate_security_configuration, write_audit_event, ROLE_LEVELS)
from app.infrastructure import configure_logging, backup_all_databases, verify_restore_backup, error_snapshot
import logging
from app.news_calendar import assess_news_risk
from app.backtesting import build_monte_carlo_report, run_backtest, run_backtest_v2, build_validation_report, build_walk_forward_report, build_strategy_diagnostics, build_strategy_comparison, build_walk_forward_strategy_comparison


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
init_trade_journal()
init_phase15_db()
configure_logging()
validate_security_configuration()

# Bounded in-process request telemetry; intentionally excludes query strings and payloads.
_request_metrics: deque[dict[str, Any]] = deque(maxlen=500)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Keep existing detail compatibility while adding a predictable error envelope."""
    detail = exc.detail if isinstance(exc.detail, (str, int, float, bool, type(None), dict, list)) else str(exc.detail)
    message = detail if isinstance(detail, str) else "Request could not be completed."
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "status": "error",
            "detail": jsonable_encoder(detail),
            "error": {
                "code": "http_" + str(exc.status_code),
                "message": message,
            },
        },
    )


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return stable 422 validation details without echoing submitted payload values."""
    errors = [
        {
            "location": [str(part) for part in item.get("loc", [])],
            "message": str(item.get("msg", "Invalid value")),
            "type": str(item.get("type", "value_error")),
        }
        for item in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "status": "error",
            "detail": "Request validation failed.",
            "error": {
                "code": "request_validation_error",
                "message": "One or more request fields are invalid.",
                "fields": errors,
            },
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a stable, non-sensitive error shape for unexpected server failures."""
    logging.getLogger("gold_ai.api").exception("Unhandled API exception", extra={"method":request.method,"path":request.url.path,"error_type":type(exc).__name__})
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "detail": "Unexpected server error. Check backend logs for diagnostics.",
            "error": {"code": "internal_server_error", "message": "Request could not be completed."},
        },
    )


@app.middleware("http")
async def phase16_security_middleware(request: Request, call_next):
    identity = None
    try:
        enforce_rate_limit(request)
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"status":"error","detail":exc.detail})
    if os.getenv("HTTPS_ONLY", "false").lower() in {"1","true","yes","on"}:
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if request.url.scheme != "https" and request.url.hostname not in local_hosts:
            return JSONResponse(status_code=426, content={"status":"error","detail":"HTTPS is required."})
    if security_enabled() and request.url.path.startswith("/api/v1/") and request.url.path != "/api/v1/auth/token":
        try:
            identity = request_identity(request)
            method = request.method.upper()
            required_role = "viewer" if method in {"GET","HEAD","OPTIONS"} else "operator" if method in {"POST","PATCH","PUT"} else "admin"
            if ROLE_LEVELS.get(str(identity.get("role")), 0) < ROLE_LEVELS[required_role]:
                return JSONResponse(status_code=403, content={"status":"error","detail":"Insufficient role permissions."})
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"status":"error","detail":exc.detail})
    response = await call_next(request)
    write_audit_event(request, response.status_code, identity)
    return response


@app.middleware("http")
async def add_security_headers(request, call_next):
    started = perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.path.startswith("/api/") or request.url.path in {"/health", "/health/ready", "/docs", "/openapi.json"}:
            response.headers.setdefault("Cache-Control", "no-store")
        return response
    finally:
        _request_metrics.append({
            "path": request.url.path,
            "method": request.method,
            "status_code": status_code,
            "duration_ms": round((perf_counter() - started) * 1000, 2),
        })


# Keep CORS outermost so even rate-limit/auth error responses include CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "Authorization", "X-API-Key", "X-Request-ID"],
)



@app.post("/api/v1/auth/token", tags=["security"])
async def create_access_token(payload: dict[str, Any]) -> dict[str, Any]:
    """Exchange configured administrator credentials for a short-lived signed token."""
    username = str(payload.get("username", ""))
    password = str(payload.get("password", ""))
    if not username or not password or len(username) > 200 or len(password) > 1024:
        raise HTTPException(status_code=400, detail="Username and password are required.")
    token = authenticate_password(username, password)
    return {"access_token": token, "token_type": "bearer", "expires_in": 1800,
            "role": "admin", "broker_execution": {"enabled": False, "orders_enabled": False}}


@app.get("/api/v1/auth/me", tags=["security"])
async def current_identity(request: Request) -> dict[str, Any]:
    """Return the authenticated subject and role when enforcement is enabled."""
    if not security_enabled():
        return {"authenticated": False, "mode": "local_development_auth_disabled"}
    identity = request_identity(request)
    return {"authenticated": True, "subject": identity["sub"], "role": identity["role"]}


@app.get("/api/v1/system/infrastructure", tags=["system"])
async def infrastructure_status() -> dict[str, Any]:
    """Report local logging/error monitoring capabilities and process metrics."""
    return {"status":"ok","logging":{"format":"json","destination":"stdout_stderr"},
            "error_monitoring":error_snapshot(),"performance":await system_metrics(),
            "broker_execution":{"enabled":False,"orders_enabled":False}}


@app.post("/api/v1/system/backup", tags=["system"])
async def create_database_backup() -> dict[str, Any]:
    """Create online consistent backups of available SQLite databases."""
    try:
        return backup_all_databases()
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=500,detail="Database backup failed.") from exc


@app.post("/api/v1/system/backup/verify-restore", tags=["system"])
async def verify_database_restore(payload: dict[str, Any]) -> dict[str, Any]:
    """Verify a backup by restoring it to an isolated temporary SQLite file."""
    backup_file=str(payload.get("backup_file",""))
    if not backup_file or len(backup_file)>2048:
        raise HTTPException(status_code=422,detail="backup_file path is required.")
    try:
        return verify_restore_backup(backup_file)
    except (OSError, ValueError, sqlite3.Error) as exc:
        raise HTTPException(status_code=422,detail="Backup restore verification failed.") from exc


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Liveness endpoint; confirms only that the API process is responding."""
    return {"status": "ok", "service": "gold-ai-trading-api", "version": "0.1.0"}


@app.get("/health/ready", tags=["system"])
async def readiness() -> dict[str, Any]:
    """Readiness checks the persistent store separately from process liveness."""
    database = database_health()
    ready = database.get("status") == "connected"
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "not_ready",
            "database": database,
            "broker_execution": {"enabled": False, "orders_enabled": False},
        },
    )


@app.get("/api/v1/system/metrics", tags=["system"])
async def system_metrics() -> dict[str, Any]:
    """Expose a bounded rolling snapshot of API request latency and status counts."""
    samples = list(_request_metrics)
    durations = sorted(item["duration_ms"] for item in samples)
    count = len(samples)
    percentile_index = max(0, min(count - 1, int((count - 1) * 0.95))) if count else 0
    return {
        "status": "ok",
        "window": "last_500_requests",
        "sample_count": count,
        "average_duration_ms": round(sum(durations) / count, 2) if count else None,
        "p95_duration_ms": durations[percentile_index] if count else None,
        "max_duration_ms": durations[-1] if count else None,
        "status_counts": {
            str(code): sum(1 for item in samples if item["status_code"] == code)
            for code in sorted({item["status_code"] for item in samples})
        },
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }




@app.get("/api/v1/phase15/stability", tags=["phase15"])
async def phase15_stability() -> dict[str, Any]:
    """SQLite integrity, persisted shadow recovery and duplicate-candle guard status."""
    return {**stability_report(), "market_data_connection": connection_status()}


@app.get("/api/v1/phase15/shadow", tags=["phase15"])
async def phase15_shadow_status(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    """Read persisted virtual positions; no broker order access."""
    return shadow_status(limit)


@app.post("/api/v1/phase15/historical/validate", tags=["phase15"])
async def phase15_historical_validate(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate supplied historical OHLC candles and optional closed-trade R multiples."""
    candles = payload.get("candles")
    if not isinstance(candles, list):
        raise HTTPException(status_code=422, detail="candles must be an array of OHLC records.")
    try:
        return build_historical_validation(
            candles, payload.get("trades_r"),
            walk_forward_folds=int(payload.get("walk_forward_folds", 4)),
            monte_carlo_runs=int(payload.get("monte_carlo_runs", 1000)),
            seed=int(payload.get("seed", 1501)),
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/phase15/shadow/step", tags=["phase15"])
async def phase15_shadow_step(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
) -> dict[str, Any]:
    """Read completed MT5 candles, create at most one virtual signal and reconcile prior virtual trades."""
    normalized = timeframe.upper()
    if normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe. Allowed: {', '.join(TIMEFRAMES)}")
    market = get_candles(symbol, normalized, 200)
    if market.get("status") != "ok" or len(market.get("candles", [])) < 32:
        return {"status":"unavailable","message":"Insufficient completed MT5 candles for shadow step.",
                "broker_execution":{"enabled":False,"orders_enabled":False}}
    candles = market["candles"]
    completed = candles[:-1] if len(candles) > 1 else []
    if len(completed) < 31:
        return {"status":"insufficient_data","broker_execution":{"enabled":False,"orders_enabled":False}}
    last = completed[-1]
    reconciliation = reconcile_shadow_candle(symbol=symbol,timeframe=normalized,candle=last)
    signal = generate_signal(completed[-300:])
    entry = signal.get("entry")
    if not isinstance(entry,(int,float)):
        entry = float(last["close"])
    recorded = record_shadow_signal(symbol=symbol,timeframe=normalized,signal=signal,
                                    entry_price=float(entry),entry_time=str(last["time"]))
    return {"status":"ok","symbol":symbol,"timeframe":normalized,"source":market.get("source"),
            "last_completed_candle":last.get("time"),"signal":signal,
            "shadow_record":recorded,"reconciliation":reconciliation,
            "virtual_only":True,"broker_execution":{"enabled":False,"orders_enabled":False}}


@app.get("/api/v1/system/status", tags=["system"])
async def system_status() -> dict[str, Any]:
    """Report actual integration state without pretending unavailable services are online."""
    return {
        "api": {"status": "online", "version": "0.1.0"},
        "market_data": connection_status(),
        "database": {**database_health(), "purpose": "signal_history"},
        "ai_inference": {**ai_provider_status(), "monthly_usage": ai_monthly_usage()},
        "news": {"status": "not_connected", "provider": "XOOMAR free USD economic calendar", "mode": "no_api_key", "live_status": "checked_on_calendar_request"},
        "broker_execution": {
            "status": "disabled",
            "mode": "signal_only",
            "orders_enabled": False,
        },
    }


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


@app.get("/api/v1/market-data/candles/range", tags=["market-data"])
async def market_data_candles_range(
    start: datetime = Query(..., description="Timezone-aware ISO-8601 start timestamp"),
    end: datetime = Query(..., description="Timezone-aware ISO-8601 end timestamp"),
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
) -> dict[str, Any]:
    """Load a bounded historical MT5 candle range in UTC; read-only."""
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
    if (end_utc - start_utc) > timedelta(days=366):
        raise HTTPException(status_code=422, detail="Historical candle range cannot exceed 366 days.")
    return get_historical_candles(symbol, normalized_timeframe, start_utc, end_utc)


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



@app.get("/api/v1/market-data/context", tags=["market-data"])
async def market_data_context(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
) -> dict[str, Any]:
    """Return explainable session and rule-based sentiment from MT5 candles; read-only."""
    normalized = timeframe.upper()
    if normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}")
    market = get_candles(symbol, normalized, 200)
    if market.get("status") != "ok" or not market.get("candles"):
        return {"status": "unavailable", "symbol": symbol, "timeframe": normalized,
                "message": market.get("message", "MT5 candle data is unavailable."),
                "sentiment": {"status": "unavailable", "label": "Not calculated"},
                "session": {"status": "unavailable", "label": "Unavailable"},
                "source": market.get("source")}
    candles = market["candles"]
    completed = candles[:-1] if len(candles) > 1 else candles
    context = analyze_strategy_context(completed, completed[-1].get("time"))
    indicator_data = calculate_indicators(completed)
    latest = indicator_data.get("indicators", [])[-1] if indicator_data.get("indicators") else {}
    ema9, ema21, rsi = latest.get("ema_9"), latest.get("ema_21"), latest.get("rsi_14")
    if ema9 is None or ema21 is None or rsi is None:
        sentiment = {"status": "insufficient_data", "label": "Insufficient data", "score": None,
                     "method": "EMA 9/21 and RSI 14 rule-based context; not an AI prediction."}
    else:
        score = (1 if ema9 > ema21 else -1 if ema9 < ema21 else 0) + (1 if rsi > 55 else -1 if rsi < 45 else 0)
        label = "Bullish" if score == 2 else "Bearish" if score == -2 else "Neutral"
        sentiment = {"status": "ok", "label": label, "score": score,
                     "ema_trend": "bullish" if ema9 > ema21 else "bearish" if ema9 < ema21 else "flat",
                     "rsi_14": round(float(rsi), 2),
                     "method": "Rule-based EMA 9/21 and RSI 14; descriptive context, not predictive."}
    session = context.get("session", {})
    session_view = {**session, "label": session.get("session", "Unknown")}
    return {"status": "ok", "symbol": symbol, "timeframe": normalized,
            "source": market.get("source", "MetaTrader 5 terminal"),
            "last_completed_candle": completed[-1].get("time"),
            "sentiment": sentiment, "session": session_view,
            "trend_strength": context.get("trend_strength", {}),
            "volatility_regime": context.get("volatility_regime", {}),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"}}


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


@app.get("/api/v1/news/calendar", tags=["news"])
async def news_calendar(
    window_minutes: int = Query(default=10080, ge=1, le=10080),
    pre_event_minutes: int = Query(default=30, ge=0, le=1440),
    post_event_minutes: int = Query(default=30, ge=0, le=1440),
) -> dict[str, Any]:
    """Return verified macro events with countdown and pre/post-event risk context."""
    now = datetime.now(timezone.utc)
    report = assess_news_risk(now.isoformat(), window_minutes=window_minutes,
                              pre_event_minutes=pre_event_minutes,
                              post_event_minutes=post_event_minutes)
    return {
        **report, "as_of": now.isoformat(), "window_minutes": window_minutes,
        "forecast_available": report.get("forecast_available", False),
        "timezone": "UTC", "broker_execution": {"enabled": False, "orders_enabled": False},
    }


@app.get("/api/v1/news/provider", tags=["news"])
async def news_provider_status() -> dict[str, Any]:
    """Expose provider configuration status, never secret API-key values."""
    provider = os.getenv("ECONOMIC_CALENDAR_PROVIDER", "auto").strip().lower()
    return {
        "provider": provider, "supported_providers": ["auto", "xoomar", "local_json", "finance_api", "disabled"],
        "local_json_configured": bool(os.getenv("ECONOMIC_CALENDAR_JSON", "").strip()),
        "api_key_configured": bool(os.getenv("FINANCE_CALENDAR_API_KEY", "").strip()),
        "status": "configured" if provider in {"xoomar", "auto"} or (provider == "local_json" and os.getenv("ECONOMIC_CALENDAR_JSON")) or (provider == "finance_api" and os.getenv("FINANCE_CALENDAR_API_URL")) else "check_configuration",
        "secrets_exposed": False,
    }


@app.get("/api/v1/strategy/advanced", tags=["strategy"])
async def advanced_strategy_analysis(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
) -> dict[str, Any]:
    """Return all Phase 2 strategy context from completed MT5 candles; shadow-only."""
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
    analysis = analyze_advanced_strategy(completed, candles_by_timeframe, completed[-1].get("time"))
    tick = get_tick(symbol)
    tick_fresh = (
        tick.get("status") == "ok"
        and tick.get("feed_status") == "live"
        and tick.get("is_stale") is False
    )
    if not tick_fresh:
        readiness = analysis.setdefault("readiness", {})
        blockers = list(readiness.get("blockers", []))
        blockers.append("MT5 quote feed is unavailable or stale; WAIT until a fresh tick is received.")
        readiness["blockers"] = list(dict.fromkeys(blockers))
        readiness["status"] = "blocked"
        readiness["decision"] = "WAIT"
        readiness["is_trade_signal"] = False
    return {
        **analysis,
        "symbol": symbol, "timeframe": normalized_timeframe,
        "source_by_timeframe": sources,
        "tick_feed": {
            "status": tick.get("feed_status", tick.get("status", "unavailable")),
            "tick_age_ms": tick.get("tick_age_ms"),
            "last_tick_time": tick.get("time"),
        },
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }


@app.get("/api/v1/strategy/profiles", tags=["strategy"])
async def strategy_profiles() -> dict[str, Any]:
    """List transparent strategy presets and their thresholds; no execution."""
    return list_strategy_profiles()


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

    tick = get_tick(symbol)
    tick_fresh = (
        tick.get("status") == "ok"
        and tick.get("feed_status") == "live"
        and tick.get("is_stale") is False
    )
    if not tick_fresh:
        return {
            "status": "ok",
            "symbol": symbol,
            "timeframe": normalized_timeframe,
            "source": market_data.get("source", "MetaTrader 5 terminal"),
            "message": "Signal blocked because the MT5 quote feed is unavailable or stale.",
            "signal": {
                "status": "blocked",
                "direction": "WAIT",
                "reason": (
                    "MT5 tick feed is stale; a fresh MT5 tick is required before a signal can be considered."
                    if tick.get("is_stale") or tick.get("feed_status") == "stale"
                    else "MT5 tick feed is unavailable; a fresh MT5 tick is required before a signal can be considered."
                ),
                "entry": None,
                "stop_loss": None,
                "take_profits": [],
                "confidence": 0,
                "risk_reward": None,
            },
            "tick_feed": {
                "status": tick.get("feed_status", tick.get("status", "unavailable")),
                "tick_age_ms": tick.get("tick_age_ms"),
                "last_tick_time": tick.get("time"),
            },
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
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
    advanced_strategy = analyze_advanced_strategy(
        completed_candles, candles_by_timeframe, signal.get("candle_time")
    )
    signal["advanced_strategy"] = advanced_strategy
    confluence = build_confluence_analysis(
        multi_timeframe,
        signal.get("market_structure", {}),
        signal.get("support_resistance_liquidity", {}),
        signal.get("order_blocks_fvg", {}),
        signal.get("premium_discount", {}),
    )
    signal["multi_timeframe"] = multi_timeframe
    smc_completed_by_timeframe = {
        tf: (values[:-1] if values else [])
        for tf, values in candles_by_timeframe.items()
    }
    smc_multi_timeframe = analyze_multi_timeframe(smc_completed_by_timeframe, timeframes)
    signal["smc"] = build_smc_analysis(
        completed_candles,
        multi_timeframe=smc_multi_timeframe,
        session_context=signal.get("strategy_context", {}).get("session", {}),
    )
    signal["confluence"] = confluence
    signal["strategy_profile"] = evaluate_strategy_profile(
        strategy_profile, confluence, multi_timeframe, signal.get("strategy_context", {})
    )
    signal["strategy_profile_comparison"] = compare_strategy_profiles(
        confluence, multi_timeframe, signal.get("strategy_context", {})
    )
    signal["symbol"] = symbol
    signal["phase7"] = build_signal_lifecycle(signal, normalized_timeframe)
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





@app.get("/api/v1/market-data/open-positions", tags=["market-data"])
async def market_data_open_positions() -> dict[str, Any]:
    """Read open MT5 positions for risk diagnostics; never manages them."""
    return get_open_positions()


@app.get("/api/v1/risk/assessment", tags=["risk"])
async def risk_assessment(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    entry: float | None = Query(default=None, gt=0, allow_inf_nan=False),
    stop_loss: float | None = Query(default=None, gt=0, allow_inf_nan=False),
    direction: str = Query(default="BUY", pattern="^(BUY|SELL)$"),
    risk_percent: float = Query(default=1.0, gt=0, le=10, allow_inf_nan=False),
    conversion_rate: float | None = Query(default=None, gt=0, allow_inf_nan=False),
    daily_limit_percent: float = Query(default=3.0, gt=0, le=100),
    weekly_limit_percent: float = Query(default=6.0, gt=0, le=100),
    max_drawdown_percent: float = Query(default=10.0, gt=0, le=100),
    max_consecutive_losses: int = Query(default=3, ge=1, le=20),
    max_concurrent_trades: int = Query(default=3, ge=1, le=50),
    weekly_loss_percent: float | None = Query(default=None, ge=0, le=100),
    drawdown_percent: float | None = Query(default=None, ge=0, le=100),
    consecutive_losses: int | None = Query(default=None, ge=0, le=1000),
    spread_price: float | None = Query(default=None, ge=0, allow_inf_nan=False),
    atr_price: float | None = Query(default=None, gt=0, allow_inf_nan=False),
    risk_reward: float | None = Query(default=None, gt=0, allow_inf_nan=False),
) -> dict[str, Any]:
    """Read-only account, open exposure and broker-aware sizing diagnostics."""
    account = get_account_snapshot()
    spec = get_symbol_specification(symbol)
    live_quote = get_tick(symbol)
    if spread_price is None and live_quote.get("status") == "ok" and not live_quote.get("is_stale"):
        spread_price = live_quote.get("spread")
    open_data = get_open_positions()
    positions_available = open_data.get("status") == "ok"
    positions = open_data.get("positions", []) if positions_available else []
    # Persist periodic equity snapshots; drawdown is explicitly scoped to monitoring start.
    equity_tracking = record_equity_snapshot(account)
    actual_streak = get_closed_trade_streak() if consecutive_losses is None else None
    measured_streak = consecutive_losses if consecutive_losses is not None else (
        actual_streak.get("current_consecutive_losses") if actual_streak and actual_streak.get("status") == "ok" else None
    )
    measured_drawdown = drawdown_percent if drawdown_percent is not None else equity_tracking.get("drawdown_percent")
    exposure = build_exposure_diagnostics(positions, max_concurrent_trades=max_concurrent_trades)
    # Correlation is computed only when at least two open symbols have enough aligned,
    # completed M15 bars. Never infer correlation from instrument names.
    correlation_symbols = sorted({str(p.get("symbol")) for p in positions if p.get("symbol")})
    correlation_data = {}
    if positions_available and len(correlation_symbols) >= 2:
        for correlation_symbol in correlation_symbols:
            candle_result = get_candles(correlation_symbol, "M15", 500)
            if candle_result.get("status") == "ok":
                correlation_data[correlation_symbol] = candle_result.get("candles", [])
    correlation = calculate_portfolio_correlation(correlation_data)
    exposure["correlation_risk"] = correlation
    if not positions_available:
        exposure.update({"status": "unavailable", "open_positions": None, "gross_lots": None,
                         "floating_pnl_plus_swap": None, "by_symbol": {},
                         "data_error": open_data.get("message") or "MT5 open positions could not be read."})
    daily_loss = account.get("daily_loss_percent_estimate") if account.get("status") == "ok" else None
    limits = assess_risk_limits(
        daily_loss_percent=daily_loss, weekly_loss_percent=(weekly_loss_percent if weekly_loss_percent is not None else account.get("weekly_loss_percent_estimate") if account.get("status") == "ok" else None),
        drawdown_percent=measured_drawdown, consecutive_losses=measured_streak,
        open_positions=len(positions) if positions_available else None, risk_per_trade_percent=risk_percent,
        daily_limit_percent=daily_limit_percent, weekly_limit_percent=weekly_limit_percent,
        max_drawdown_percent=max_drawdown_percent, max_consecutive_losses=max_consecutive_losses,
        max_concurrent_trades=max_concurrent_trades,
    )
    sizing = None
    sizing_error = None
    if entry is not None and stop_loss is not None and spec.get("status") == "ok" and account.get("status") == "ok":
        try:
            sizing = calculate_position_size(
                balance=account["balance"], risk_percent=risk_percent, entry=entry,
                stop_loss=stop_loss, tick_size=spec["trade_tick_size"],
                tick_value=abs(spec.get("trade_tick_value_loss") or spec.get("trade_tick_value") or spec.get("trade_tick_value_profit") or 0),
                volume_min=spec["volume_min"], volume_max=spec["volume_max"],
                volume_step=spec["volume_step"], direction=direction,
                conversion_rate=(conversion_rate if conversion_rate is not None else
                    1.0 if str(spec.get("currency_profit") or "").upper() == str(account.get("currency") or "").upper() and spec.get("currency_profit") else None),
            )
        except (ValueError, TypeError, KeyError) as exc:
            sizing_error = str(exc)
    elif entry is not None or stop_loss is not None:
        sizing_error = "Complete entry and stop-loss plus live account and complete broker symbol specification are required."
    analytics = build_risk_analytics(
        risk_reward=risk_reward,
        spread_price=spread_price,
        stop_distance_price=abs(entry - stop_loss) if entry is not None and stop_loss is not None else None,
        atr_price=atr_price,
    )
    return {
        "status": "ok", "symbol": symbol, "account": account,
        "symbol_specification": spec, "open_positions": open_data,
        "position_sizing": sizing, "position_sizing_error": sizing_error,
        "risk_limits": limits, "exposure": exposure, "risk_analytics": analytics, "live_quote": live_quote,
        "equity_drawdown_tracking": equity_tracking, "actual_closed_trade_streak": actual_streak,
        "portfolio_correlation": correlation,
        "input_measurement_notes": {
            "weekly_loss_percent": "Caller-supplied override." if weekly_loss_percent is not None else "Estimated from MT5 week-to-date deal history plus floating P/L; UTC Monday baseline.",
            "drawdown_percent": "Caller-supplied override." if drawdown_percent is not None else equity_tracking.get("note", "Equity tracking unavailable."),
            "consecutive_losses": "Caller-supplied override." if consecutive_losses is not None else (actual_streak.get("basis") if actual_streak else "Broker closed-position history unavailable."),
            "concurrent_trades": "Live MT5 open-position snapshot; unknown when MT5 is unavailable.",
            "conversion_rate": "Caller-supplied conversion factor; automatically 1.0 only when broker profit currency matches account currency. Otherwise sizing is unavailable until a verified rate is supplied.",
            "tick_value_for_sizing": "Broker loss-side tick value is preferred; falls back to generic then profit-side tick value only when loss-side value is unavailable.",
            "portfolio_correlation": correlation.get("method", "Unavailable") + "; only synchronized completed candles are used.",
        },
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only_diagnostics"},
    }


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
    market_data = get_candles(symbol, timeframe.upper(), 500)
    candles = market_data.get("candles", [])[:-1] if market_data.get("status") == "ok" else []
    history = list_history(symbol=symbol, timeframe=timeframe.upper(), limit=500)
    intelligence = build_intelligence_report(live["signal"], history, candles)
    backtest = {}
    if any(term in question.casefold() for term in ("backtest", "back testing", "historical simulation", "strategy performance")) and len(candles) >= 32:
        backtest = run_backtest(candles, symbol=symbol, timeframe=timeframe.upper())
    deterministic = answer_market_question(question.strip(), live["signal"], stats,
                                           intelligence=intelligence, backtest=backtest)
    llm = answer_with_optional_llm(question.strip(), {
        "symbol": symbol, "timeframe": timeframe.upper(),
        "signal": live["signal"], "intelligence": intelligence,
        "history_stats": stats, "backtest": backtest,
    })
    if llm.get("used"):
        deterministic.update({"response": llm["response"], "mode": "optional_grounded_llm",
                              "llm": {key: llm.get(key) for key in ("provider", "model", "prompt_version", "usage", "cost")}})
    else:
        deterministic["llm_fallback_reason"] = llm.get("reason")
    return {"status": "ok", "question": question.strip(), "symbol": symbol,
            "timeframe": timeframe.upper(), **deterministic}


@app.get("/api/v1/assistant/provider", tags=["assistant"])
async def assistant_provider_status() -> dict[str, Any]:
    """Expose optional model configuration and aggregate estimated usage, never secrets."""
    return {"provider": ai_provider_status(), "monthly_usage": ai_monthly_usage(),
            "deterministic_fallback": True,
            "api_key_exposed": False,
            "broker_execution": {"enabled": False, "orders_enabled": False}}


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
    market_data = get_candles(symbol, normalized, 500)
    candles = market_data.get("candles", [])[:-1] if market_data.get("status") == "ok" else []
    return {
        "status": "ok", "symbol": symbol, "timeframe": normalized,
        **build_intelligence_report(live["signal"], history, candles),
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


@app.post("/api/v1/trade-journal/from-signal/{signal_id}", tags=["trade-journal"])
async def import_signal_to_trade_journal(signal_id: int) -> dict[str, Any]:
    """Copy an AI signal outcome into the journal, explicitly labelled as simulation."""
    rows = list_history(limit=500)
    signal = next((item for item in rows if int(item.get("id", -1)) == signal_id), None)
    if signal is None:
        raise HTTPException(status_code=404, detail="Signal history record not found.")
    if signal.get("direction") not in {"BUY", "SELL"} or signal.get("entry") is None:
        raise HTTPException(status_code=422, detail="Only BUY/SELL signals with an entry can be journaled.")
    entry = float(signal["entry"]); stop = signal.get("stop_loss")
    pnl = signal.get("pnl_points")
    risk = abs(entry-float(stop)) if stop is not None else 0
    net_r = float(pnl)/risk if pnl is not None and risk > 0 else None
    payload = {
        "signal_id": signal_id, "symbol": signal.get("symbol"), "direction": signal.get("direction"),
        "entry": entry, "stop_loss": stop, "targets": signal.get("take_profits") or [],
        "exit_price": signal.get("exit_price"), "exit_reason": signal.get("outcome_detail",{}).get("resolution_rule","") if isinstance(signal.get("outcome_detail"),dict) else "",
        "opened_at": signal.get("candle_time"), "closed_at": signal.get("resolved_candle_time"),
        "strategy": signal.get("method") or "AI signal", "timeframe": signal.get("timeframe"),
        "session": (signal.get("indicators") or {}).get("session",""),
        "signal_explanation": signal.get("reason",""), "net_r": net_r,
        "net_pnl": None, "record_type": "signal_simulation",
        "notes": "Imported from AI Signal History. This is a simulated signal outcome, not a verified MT5 execution."
    }
    try:
        item = create_trade(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status":"ok","item":item,"record_type":"signal_simulation","broker_execution":{"enabled":False,"orders_enabled":False}}


@app.get("/api/v1/trade-journal/compare", tags=["trade-journal"])
async def compare_trade_journal_periods(
    current_start: str = Query(..., min_length=10, max_length=40),
    current_end: str = Query(..., min_length=10, max_length=40),
    previous_start: str = Query(..., min_length=10, max_length=40),
    previous_end: str = Query(..., min_length=10, max_length=40),
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
) -> dict[str, Any]:
    try:
        dates=[datetime.fromisoformat(v.replace("Z","+00:00")) for v in (current_start,current_end,previous_start,previous_end)]
    except ValueError as exc:
        raise HTTPException(status_code=422,detail="Comparison dates must be ISO-8601.") from exc
    if dates[0]>=dates[1] or dates[2]>=dates[3]:
        raise HTTPException(status_code=422,detail="Each comparison period must have a valid chronological range.")
    current=build_trade_analytics(list_trades(symbol=symbol,start=current_start,end=current_end,limit=5000))
    previous=build_trade_analytics(list_trades(symbol=symbol,start=previous_start,end=previous_end,limit=5000))
    return {"status":"ok","current_period":{"start":current_start,"end":current_end,"analytics":current},
            "previous_period":{"start":previous_start,"end":previous_end,"analytics":previous},
            "changes":{"closed_trades":current["closed_trades"]-previous["closed_trades"],
                       "net_r":round(current["net_r"]-previous["net_r"],5),
                       "win_rate_percentage_points":round((current["win_rate_percent"] or 0)-(previous["win_rate_percent"] or 0),2)},
            "note":"Comparison uses journaled closed trades with recorded Net R only."}


@app.post("/api/v1/trade-journal", tags=["trade-journal"])
async def create_trade_journal_entry(payload: dict[str, Any]) -> dict[str, Any]:
    """Create a manual or verified execution journal record; no broker order is sent."""
    try:
        item = create_trade(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "item": item, "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only_journal"}}


@app.patch("/api/v1/trade-journal/{trade_id}", tags=["trade-journal"])
async def patch_trade_journal_entry(trade_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        item = update_trade(trade_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if item is None:
        raise HTTPException(status_code=404, detail="Trade journal record not found.")
    return {"status": "ok", "item": item, "broker_execution": {"enabled": False, "orders_enabled": False}}


@app.get("/api/v1/trade-journal", tags=["trade-journal"])
async def get_trade_journal(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None, max_length=10),
    limit: int = Query(default=500, ge=1, le=5000),
) -> dict[str, Any]:
    items = list_trades(symbol=symbol, timeframe=timeframe.upper() if timeframe else None, limit=limit)
    return {"status": "ok", "items": items, "count": len(items), "analytics": build_trade_analytics(items),
            "broker_execution": {"enabled": False, "orders_enabled": False}}


@app.get("/api/v1/trade-journal/analytics", tags=["trade-journal"])
async def get_trade_journal_analytics(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None, max_length=10),
    limit: int = Query(default=5000, ge=1, le=5000),
) -> dict[str, Any]:
    items = list_trades(symbol=symbol, timeframe=timeframe.upper() if timeframe else None, limit=limit)
    return {"status": "ok", **build_trade_analytics(items)}


@app.get("/api/v1/trade-journal/export.csv", tags=["trade-journal"])
async def export_trade_journal_csv(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None, max_length=10),
) -> Response:
    items = list_trades(symbol=symbol, timeframe=timeframe.upper() if timeframe else None, limit=5000)
    return Response(content=export_csv(items), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="gold-ai-trade-journal.csv"'})


@app.get("/api/v1/trade-journal/report.pdf", tags=["trade-journal"])
async def export_trade_journal_pdf(
    symbol: str | None = Query(default=None, min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str | None = Query(default=None, max_length=10),
) -> Response:
    items = list_trades(symbol=symbol, timeframe=timeframe.upper() if timeframe else None, limit=5000)
    analytics = build_trade_analytics(items)
    try:
        content = build_pdf_report(items, analytics)
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="PDF reporting requires reportlab in the backend environment.") from exc
    return Response(content=content, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="gold-ai-performance-report.pdf"'})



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




@app.get("/api/v1/backtesting/phase4", tags=["backtesting"])
async def phase4_historical_backtest(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    days: int = Query(default=365, ge=30, le=730),
    spread_price: float = Query(default=0.20, ge=0, allow_inf_nan=False),
    slippage_price: float = Query(default=0.05, ge=0, allow_inf_nan=False),
    commission_price: float = Query(default=0.0, ge=0, allow_inf_nan=False),
    swap_long_price_per_lot: float = Query(default=0.0, allow_inf_nan=False),
    swap_short_price_per_lot: float = Query(default=0.0, allow_inf_nan=False),
    lot_size: float = Query(default=0.01, gt=0, le=100, allow_inf_nan=False),
    max_open_trades: int = Query(default=3, ge=1, le=10),
    monte_carlo_simulations: int = Query(default=1000, ge=100, le=10000),
    start_date: str | None = Query(default=None, max_length=40),
    end_date: str | None = Query(default=None, max_length=40),
    starting_balance: float = Query(default=10000.0, gt=0, le=100000000, allow_inf_nan=False),
    risk_percent: float = Query(default=1.0, gt=0, le=10, allow_inf_nan=False),
    tick_size: float = Query(default=0.01, gt=0, allow_inf_nan=False),
    tick_value_per_lot: float = Query(default=1.0, gt=0, allow_inf_nan=False),
) -> dict[str, Any]:
    """Phase 9 portfolio simulation with custom dates and risk sizing reference; never broker orders."""
    from app.phase4_backtesting import run_phase4_backtest, optimize_phase4_parameters, build_phase9_analytics
    normalized = timeframe.upper()
    if normalized not in {"M5", "M15", "H1", "H4"}:
        raise HTTPException(status_code=422, detail="Phase 4 supports M5, M15, H1 and H4.")
    end = datetime.now(timezone.utc)
    try:
        requested_end = datetime.fromisoformat(end_date.replace("Z", "+00:00")) if end_date else end
        requested_start = datetime.fromisoformat(start_date.replace("Z", "+00:00")) if start_date else requested_end - timedelta(days=days)
        if requested_start.tzinfo is None:
            requested_start = requested_start.replace(tzinfo=timezone.utc)
        if requested_end.tzinfo is None:
            requested_end = requested_end.replace(tzinfo=timezone.utc)
        requested_start, requested_end = requested_start.astimezone(timezone.utc), requested_end.astimezone(timezone.utc)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="start_date and end_date must be valid ISO-8601 timestamps.") from exc
    if requested_start >= requested_end or (requested_end - requested_start).days > 730:
        raise HTTPException(status_code=422, detail="Date range must be chronological and no longer than 730 days.")
    market_data = get_historical_candles(symbol, normalized, requested_start, requested_end)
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
    if report.get("status") == "ok":
        report["phase9_analytics"] = build_phase9_analytics(report.get("trades", []))
        risk_budget = starting_balance * risk_percent / 100.0
        risk_rows = []
        for trade in report.get("trades", []):
            distance = abs(float(trade.get("entry", 0)) - float(trade.get("initial_stop", trade.get("stop", 0))))
            units = distance / tick_size
            suggested_lots = risk_budget / (units * tick_value_per_lot) if units > 0 else None
            risk_rows.append({"entry_time": trade.get("entry_time"), "direction": trade.get("direction"),
                              "stop_distance_price": round(distance, 6),
                              "risk_budget": round(risk_budget, 2),
                              "indicative_lot_size": round(suggested_lots, 4) if suggested_lots is not None else None})
        report["risk_sizing_reference"] = {
            "starting_balance": starting_balance, "risk_percent": risk_percent,
            "risk_budget_per_trade": round(risk_budget, 2), "tick_size": tick_size,
            "tick_value_per_lot": tick_value_per_lot, "trade_estimates": risk_rows,
            "note": "Indicative sizing only. The portfolio simulation still uses fixed lot_size; confirm MT5 contract and profit-currency details."
        }
    report["optimization"] = optimize_phase4_parameters(
        candles, symbol=symbol, timeframe=normalized,
        spread_price=spread_price, slippage_price=slippage_price,
        commission_price=commission_price,
        swap_long_price_per_lot=swap_long_price_per_lot,
        swap_short_price_per_lot=swap_short_price_per_lot,
        lot_size=lot_size, max_open_trades=max_open_trades,
    )
    report["days_requested"] = days
    report["requested_date_range"] = {"start": requested_start.isoformat(), "end": requested_end.isoformat()}
    report["data_source"] = {
        "provider": market_data.get("source"), "timezone": market_data.get("timezone"),
        "count": market_data.get("count", 0),
        "first_candle_time": market_data.get("first_candle_time"),
        "last_candle_time": market_data.get("last_candle_time"),
        "history_note": "Only history available from the connected MT5 terminal is used.",
    }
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


@app.get("/api/v1/orchestration/health", tags=["orchestration"])
async def phase14_orchestration_health() -> dict[str, Any]:
    """Return the configured analytical bot roster and orchestration safeguards."""
    return orchestration_health()


@app.get("/api/v1/orchestration/audit", tags=["orchestration"])
async def phase14_orchestration_audit(
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    """Return recent append-only multi-bot decision audit records."""
    items = list_orchestration_audit(limit)
    return {"status": "ok", "items": items, "count": len(items),
            "broker_execution": {"enabled": False, "orders_enabled": False}}


@app.get("/api/v1/orchestration/run", tags=["orchestration"])
async def phase14_run_orchestration(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    strategy_profile: str = Query(default="balanced", pattern=r"^(conservative|balanced|aggressive)$"),
    timeout_seconds: float = Query(default=1.5, ge=0.1, le=10.0),
) -> dict[str, Any]:
    """Run independent analytical bots over one completed-candle signal snapshot."""
    normalized = timeframe.upper()
    if normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}")
    live = await latest_signal(symbol, normalized, strategy_profile)
    if live.get("status") != "ok":
        return {"status": "unavailable", "message": live.get("message", "Market data unavailable."),
                "symbol": symbol, "timeframe": normalized, "decision": "WAIT",
                "broker_execution": {"enabled": False, "orders_enabled": False}}
    signal = live.get("signal") or {}
    market_data = get_candles(symbol, normalized, 500)
    candles = market_data.get("candles", [])[:-1] if market_data.get("status") == "ok" else []
    history = list_history(symbol=symbol, timeframe=normalized, limit=500)
    phase3 = build_phase3_analysis(signal, candles, history) if len(candles) >= 60 else {
        "status": "insufficient_data", "false_signal_detection": {},
        "strategy_confluence": {}, "message": "At least 60 completed candles are required for full validation."
    }
    positions_result = get_open_positions()
    positions = positions_result.get("positions") if positions_result.get("status") == "ok" else None
    portfolio_context = {
        "positions": positions,
        "gross_lots": round(sum(float(item.get("volume", 0) or 0) for item in positions), 4) if positions is not None else None,
        "warnings": [] if positions is not None else ["MT5 open-position snapshot unavailable"],
        "performance": {
            "closed_trades": sum(1 for item in history if item.get("outcome") in {"win", "loss"}),
            "wins": sum(1 for item in history if item.get("outcome") == "win"),
            "losses": sum(1 for item in history if item.get("outcome") == "loss"),
            "source": "local recorded signal outcomes, not verified broker fills",
        },
    }
    account = get_account_snapshot()
    specification = get_symbol_specification(symbol)
    equity_tracking = record_equity_snapshot(account)
    streak_data = get_closed_trade_streak()
    risk_sizing = None
    risk_warnings = []
    direction = signal.get("direction")
    entry, stop_loss = signal.get("entry"), signal.get("stop_loss")
    if direction in {"BUY", "SELL"} and entry is not None and stop_loss is not None and account.get("status") == "ok" and specification.get("status") == "ok":
        try:
            profit_currency = str(specification.get("currency_profit") or "").upper()
            account_currency = str(account.get("currency") or "").upper()
            conversion = 1.0 if profit_currency and profit_currency == account_currency else None
            risk_sizing = calculate_position_size(
                balance=account["balance"], risk_percent=1.0, entry=entry, stop_loss=stop_loss,
                tick_size=specification["trade_tick_size"],
                tick_value=abs(specification.get("trade_tick_value_loss") or specification.get("trade_tick_value") or specification.get("trade_tick_value_profit") or 0),
                volume_min=specification["volume_min"], volume_max=specification["volume_max"],
                volume_step=specification["volume_step"], direction=direction, conversion_rate=conversion,
            )
        except (ValueError, TypeError, KeyError) as exc:
            risk_warnings.append("Position sizing unavailable: " + str(exc))
    else:
        risk_warnings.append("Live account, broker specification or actionable entry/stop is unavailable.")
    limits = assess_risk_limits(
        daily_loss_percent=account.get("daily_loss_percent_estimate") if account.get("status") == "ok" else None,
        weekly_loss_percent=account.get("weekly_loss_percent_estimate") if account.get("status") == "ok" else None,
        drawdown_percent=equity_tracking.get("drawdown_percent"),
        consecutive_losses=streak_data.get("current_consecutive_losses") if streak_data.get("status") == "ok" else None,
        open_positions=len(positions) if positions is not None else None,
        risk_per_trade_percent=1.0, daily_limit_percent=3.0, weekly_limit_percent=6.0,
        max_drawdown_percent=10.0, max_consecutive_losses=3, max_concurrent_trades=3,
    )
    risk_context = {
        "status": "ok" if risk_sizing and risk_sizing.get("status") == "ok" and limits.get("status") == "within_limits" else "breached" if limits.get("status") == "blocked" else "unknown",
        "position_sizing": risk_sizing, "limits": limits,
        "warnings": risk_warnings + list(limits.get("warnings") or []),
        "basis": "Live MT5 account and broker specification; 1% indicative risk; measured limits remain unknown when data is unavailable.",
    }
    session_context = (signal.get("strategy_context") or {}).get("session_context", {})
    context = {
        "symbol": symbol, "timeframe": normalized, "strategy_profile": strategy_profile,
        "signal": signal, "candles": candles, "phase3": phase3,
        "confluence": phase3.get("strategy_confluence", {}),
        "risk_context": risk_context, "portfolio_context": portfolio_context,
        "session_context": session_context,
        "market_data_source": market_data.get("source", "MetaTrader 5 terminal"),
        "snapshot_time": datetime.now(timezone.utc).isoformat(),
    }
    result = run_orchestration(context, timeout_seconds=timeout_seconds)
    return {**result, "symbol": symbol, "timeframe": normalized,
            "baseline_signal": signal, "phase3": phase3,
            "portfolio_source_status": positions_result.get("status"),
            "market_data_source": market_data.get("source", "MetaTrader 5 terminal")}


@app.get("/api/v1/analysis/phase3", tags=["intelligence"])
async def phase3_advanced_ai_analysis(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    strategy_profile: str = Query(default="balanced", pattern=r"^(conservative|balanced|aggressive)$"),
) -> dict[str, Any]:
    """Return Phase 3 explainable analysis and fixed-filter historical comparisons; shadow-only."""
    normalized = timeframe.upper()
    if normalized not in TIMEFRAMES:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe. Allowed values: {', '.join(TIMEFRAMES)}")
    live = await latest_signal(symbol, normalized, strategy_profile)
    if live.get("status") != "ok":
        return {"status": "unavailable", "message": live.get("message", "Market data is unavailable."),
                "symbol": symbol, "timeframe": normalized,
                "broker_execution": {"enabled": False, "orders_enabled": False}}
    market_data = get_candles(symbol, normalized, 500)
    candles = market_data.get("candles", [])[:-1] if market_data.get("status") == "ok" else []
    if len(candles) < 60:
        return {"status": "insufficient_data", "symbol": symbol, "timeframe": normalized,
                "message": "At least 60 completed candles are required for Phase 3 analysis.",
                "broker_execution": {"enabled": False, "orders_enabled": False}}
    history = list_history(symbol=symbol, timeframe=normalized, limit=500)
    analysis = build_phase3_analysis(live["signal"], candles, history)
    comparison = build_strategy_comparison(candles, symbol=symbol, timeframe=normalized)
    walk_forward = build_walk_forward_strategy_comparison(candles, symbol=symbol, timeframe=normalized)
    return {
        **analysis,
        "strategy_performance_comparison": comparison,
        "walk_forward_comparison": walk_forward,
        "symbol": symbol, "timeframe": normalized,
        "source": market_data.get("source", "MetaTrader 5 terminal"),
        "strategy_profile": strategy_profile,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only_shadow_analysis"},
    }



@app.get("/api/v1/backtesting/phase4/validation-suite", tags=["backtesting"])
async def phase4_validation_suite(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
    spread_price: float = Query(default=0.20, ge=0, allow_inf_nan=False),
    slippage_price: float = Query(default=0.05, ge=0, allow_inf_nan=False),
    commission_price: float = Query(default=0.0, ge=0, allow_inf_nan=False),
    swap_long_price_per_lot: float = Query(default=0.0, allow_inf_nan=False),
    swap_short_price_per_lot: float = Query(default=0.0, allow_inf_nan=False),
    lot_size: float = Query(default=0.01, gt=0, le=100, allow_inf_nan=False),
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
