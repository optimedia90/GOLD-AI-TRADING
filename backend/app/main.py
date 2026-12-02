import os
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi import HTTPException, Query

from app.mt5_market_data import TIMEFRAMES, connection_status, get_candles
from app.indicators import calculate_indicators
from app.signals import generate_signal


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
        "Local development API foundation. Market data, AI inference, "
        "database and broker execution are intentionally not connected."
    ),
    docs_url="/docs",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Liveness endpoint; confirms only that the API process is responding."""
    return {"status": "ok", "service": "gold-ai-trading-api", "version": "0.1.0"}


@app.get("/api/v1/system/status", tags=["system"])
async def system_status() -> dict[str, Any]:
    """Report actual integration state without pretending unavailable services are online."""
    return {
        "api": {"status": "online", "version": "0.1.0"},
        "market_data": connection_status(),
        "database": {"status": "not_configured"},
        "ai_inference": {"status": "not_connected", "provider": None},
        "news": {"status": "not_connected", "provider": None},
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



@app.get("/api/v1/signals/latest", tags=["signals"])
async def latest_signal(
    symbol: str = Query(default="XAUUSD", min_length=3, max_length=20, pattern=r"^[A-Za-z0-9._-]+$"),
    timeframe: str = Query(default="M15"),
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

    signal = generate_signal(market_data["candles"])
    return {
        "status": "ok",
        "symbol": symbol,
        "timeframe": normalized_timeframe,
        "source": market_data.get("source", "MetaTrader 5 terminal"),
        "signal": signal,
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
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
