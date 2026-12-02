# Gold AI Trading API

This is the first backend foundation for the Gold AI Trading workspace.

## Current scope

- FastAPI application with a liveness endpoint.
- Explicit system integration status.
- Read-only MetaTrader 5 connection status and historical candle endpoint.
- Local frontend CORS allowlist.
- Broker execution remains disabled. No trading or broker credentials are accepted.

The API can read historical candles only when the Windows machine has the MetaTrader 5 desktop terminal installed, signed in to the broker, and the `MetaTrader5` Python package installed in the backend virtual environment. It does not provide generated signals, account balances, news, AI analysis, or database persistence yet. The status endpoint reports these integrations as disconnected until they are genuinely implemented and tested.

## Run locally (Windows PowerShell)

From the repository root:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

If PowerShell blocks virtual-environment activation, run the server with:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Verify

- Health: http://127.0.0.1:8000/health
- System status: http://127.0.0.1:8000/api/v1/system/status
- API docs: http://127.0.0.1:8000/docs

Expected: API online; market data, database, AI inference and news disconnected; broker execution disabled.

## Read-only MT5 market data

Keep the Vantage MT5 desktop terminal open and signed in. Install dependencies after pulling the latest changes:

```powershell
python -m pip install -r requirements.txt
```

Endpoints:

- `GET /api/v1/system/status` — reports the current terminal connection state.
- `GET /api/v1/market-data/candles?symbol=XAUUSD&timeframe=M15&count=100` — reads up to 500 historical candles. Supported timeframes: M1, M5, M15, H1, H4.
- `GET /api/v1/market-data/indicators?symbol=XAUUSD&timeframe=M15&count=200` — calculates EMA 9/21, RSI 14, ATR 14, and Bollinger Bands (20, 2) from the returned MT5 candles. Requires 30–500 candles.

If the broker uses a symbol suffix (for example, `XAUUSD.` or `XAUUSDm`), use the exact symbol shown in MT5 Market Watch. The API does not log in with credentials or submit orders.

## Safety boundary

This service is a local development API only. Do not add broker passwords, API keys, or account credentials to frontend code, Git, or chat. No order-placement endpoint exists.

Indicator warm-up periods return `null` until enough real candles exist. The API labels the result `insufficient_data` until all configured indicators are available. These are deterministic technical calculations, not predictions or trading recommendations.
