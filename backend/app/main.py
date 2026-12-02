import os
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi import HTTPException, Query

from app.mt5_market_data import TIMEFRAMES, connection_status, get_candles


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
