# Gold AI Trading API

This is the first backend foundation for the Gold AI Trading workspace.

## Current scope

- FastAPI application with a liveness endpoint.
- Explicit system integration status.
- Read-only MetaTrader 5 connection status and historical candle endpoint.
- Local frontend CORS allowlist.
- SQLite persistence for completed-candle signal assessments (BUY, SELL and WAIT).
- TP1/SL outcome tracking from subsequent completed MT5 candles, with conservative stop-first handling if both levels touch in one candle.
- History and measured statistics endpoints. P/L is reported in price points, not account-currency money.
- Broker execution remains disabled. No trading or broker credentials are accepted.

The API can read historical candles only when the Windows machine has the MetaTrader 5 desktop terminal installed, signed in to the broker, and the `MetaTrader5` Python package installed in the backend virtual environment. It does not provide account balances, news, AI inference, or broker execution. The status endpoint reports these integrations as disconnected until they are genuinely implemented and tested.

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

Expected: API online; database connected (SQLite); market data depends on the local MT5 terminal; AI inference and news disconnected; broker execution disabled.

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

This service is a local development API only. Do not add broker passwords, API keys, or account credentials to frontend code, Git, or chat. No broker order-placement endpoint exists; paper-trade endpoints write only to the isolated SQLite virtual ledger.

Indicator warm-up periods return `null` until enough real candles exist. The API labels the result `insufficient_data` until all configured indicators are available. These are deterministic technical calculations, not predictions or trading recommendations.


## Signal history database

SQLite is used for the local development history store; no database server is required. By default the file is created at `backend/data/signals.db`. Set `SIGNAL_DB_PATH` to override the location (absolute path or path relative to the backend directory). The database is created automatically when the API starts.

Each symbol/timeframe/completed-candle combination is stored once. BUY/SELL setups remain pending until a later completed candle touches TP1 or SL. WAIT assessments are stored as `no_trade` and are excluded from the closed-trade win-rate denominator. If a single OHLC candle touches both SL and TP1, the resolver conservatively records SL first because OHLC data cannot establish intrabar ordering.

The reported net P/L is a price-point measure only. It is not USD/USDT account profit, does not include spread, commission, swaps, slippage, contract size, or position sizing. A result is not evidence of a profitable strategy; collect data and backtest before considering any execution integration.


## Economic news calendar

Set `ECONOMIC_CALENDAR_PROVIDER=fxmacrodata` in `backend/.env` to use the public USD release calendar without an API key. The free feed is limited to USD events and may be delayed by 15 minutes. The adapter accepts only events with an explicit release time and a recognized impact level; date-only, unknown-impact, incomplete, empty, or unavailable responses keep news risk `unknown` (fail-closed). Provider responses, including partial responses, are cached for 15 minutes to protect the free API quota; partial responses remain unverified and keep risk unknown.

Use `ECONOMIC_CALENDAR_PROVIDER=fmp` only when the FMP Economic Calendar endpoint is enabled for the account, or `local` for an operator-maintained JSON calendar. Do not interpret an empty feed as a clear news window.


## Autonomous paper trading (XAUUSD only)

Autonomous entries are opt-in and disabled by default. To enable the virtual paper-entry worker, add this to the local `backend/.env` file (never commit secrets):

```dotenv
PAPER_AUTO_TRADING_ENABLED=true
PAPER_AUTO_TRADING_INTERVAL_SECONDS=15
```

Restart the backend after changing the setting. The worker evaluates XAUUSD every 15 seconds and opens a virtual position only when **both** the master decision and the independent SMC entry-confirmation checks approve the same direction. It requires completed M5/M15/H1/H4 data, confirmed BOS, a directional liquidity sweep, an order-block/FVG retest, aligned timeframes, a clear risk guard, verified news risk, a fresh quote no older than 120 seconds, and valid stop/target levels. It uses no more than 0.5% virtual-account risk, a maximum 2% daily-loss limit, one open paper position, and at most one entry per H1 candle. The second target (2R) is used for the simulated exit plan.

The existing paper monitor continues to manage virtual SL/TP exits. Check worker state at `GET /api/v1/paper/auto/status`. If a required feed or safety check is unavailable, the worker records a blocked cycle and does not create a trade. In particular, an FXMacroData `partial_unverified` or `unknown` news state blocks entries; do not bypass this gate to force trades.

This worker imports only the virtual paper ledger. `broker_execution.enabled=false` and `orders_enabled=false` remain hard-coded; no real broker order is submitted.
