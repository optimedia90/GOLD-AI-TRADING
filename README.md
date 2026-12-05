# GOLD AI Trading

A local-first XAUUSD research dashboard using React + Vite, FastAPI, SQLite and a read-only MetaTrader 5 data adapter.

## Safety model

- Broker order placement is disabled. The application reads MT5 market/account data only.
- Signals are deterministic rule-based assessments, not AI predictions or financial advice.
- The confidence field is a checklist score, not a probability.
- Backtests are candle-based simulations. Same-candle stop/target ambiguity is resolved conservatively where documented.
- News/event risk is unavailable until a trusted economic-calendar provider is configured.
- Risk monitor alerts are advisory only; they do not block signals or lock a broker account.

## Requirements

- Windows for the official MetaTrader5 Python package and an installed, logged-in MT5 terminal.
- Python 3.11+ recommended.
- Node.js LTS and npm.
- MT5 terminal connected to a broker demo account for market data. Do not enable live execution; no execution adapter is provided.

## Run backend

From the repository root in PowerShell:

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
$env:CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open the liveness endpoint at `http://127.0.0.1:8000/health` and API documentation at `http://127.0.0.1:8000/docs`.

The backend uses `backend/data/signals.db` by default. Set `SIGNAL_DB_PATH` to an absolute path outside the repository for a persistent local database, for example:

```powershell
$env:SIGNAL_DB_PATH = "C:\GoldAIData\signals.db"
```

## Run frontend

In a second PowerShell terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Vite defaults to `http://localhost:5173`. If the API runs elsewhere, create `frontend/.env.local`:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Restart Vite after changing environment variables.

## Data and backup

SQLite signal history is local runtime data and is intentionally ignored by Git. Do not delete `backend/data` if it contains records you want to keep. Back up the database while the backend is stopped, or use SQLite's online backup API:

```powershell
cd backend
python -c "import sqlite3; src=sqlite3.connect('data/signals.db'); dst=sqlite3.connect('data/signals-backup.db'); src.backup(dst); dst.close(); src.close()"
```

Store backups outside the repository for production use. Test restoration on a separate copy before relying on a backup.

For a verified timestamped backup with retention (default 30 files), run:

```powershell
cd backend
python scripts/backup_database.py --keep 30
```

By default, backups are written to `%USERPROFILE%\\.gold-ai-trading\\backups` on Windows. Override the location with `SIGNAL_DB_BACKUP_DIR`. To automate it, create a Windows Task Scheduler task that runs your backend virtual environment's `python.exe` with argument `scripts\\backup_database.py --keep 30` and working directory set to `backend`.

## Verification

Run backend tests:

```powershell
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Run frontend production build:

```powershell
cd frontend
npm ci
npm run build
```

## Optional local AI inference (Ollama)

The assistant remains deterministic and rule-based unless a local Ollama model is explicitly configured. To enable the optional local model, start Ollama and set these backend environment variables:

```powershell
$env:LLM_PROVIDER = "ollama"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
$env:OLLAMA_MODEL = "<exact model name from ollama list>"
```

The adapter accepts loopback HTTP only, checks that the configured model is installed, and falls back to the deterministic assistant if Ollama is unavailable. Model output is explanatory only; it does not change the signal engine, represent calibrated probabilities or place orders. Do not expose Ollama directly to the public internet.

## Optional economic calendar feed

The strategy context can read an operator-supplied local JSON calendar file. This is an adapter, not an automatic provider subscription. Set `ECONOMIC_CALENDAR_JSON` in the backend environment to a trusted, regularly refreshed file. The default maximum file age is 24 hours; override it with `ECONOMIC_CALENDAR_MAX_AGE_HOURS`. The calendar endpoint flags older files as stale:

```json
{
  "events": [
    {
      "time": "2026-12-02T13:30:00+00:00",
      "currency": "USD",
      "impact": "high",
      "title": "Example USD economic release"
    }
  ]
}
```

For XAUUSD the adapter currently evaluates USD events within 30 minutes of the candle timestamp. Timestamps must include a timezone. Missing, malformed or stale files must be treated as unknown risk, never as an event-free calendar. Verify provider licensing, source accuracy, refresh cadence and event revisions before operational use.

## Important endpoint groups

- `/api/v1/market-data/*`: read-only MT5 candles (M1/M5/M15/H1/H4/D1), tick, indicators, symbol and account information. The `/api/v1/market-data/session` endpoint reports indicative DST-aware global FX sessions; it does not represent broker-specific XAUUSD hours, holidays or maintenance breaks.
- `/api/v1/news/calendar`: lists events from the operator-supplied local calendar file, reports file freshness and never invents sample events.
- `/api/v1/signals/*`: deterministic signal assessments, history and journal.
- `/api/v1/intelligence/insights`: explainable rule checks and descriptive historical diagnostics.
- `/api/v1/assistant/ask`: deterministic market-context explanations, optionally assisted by a configured local Ollama model.
- `/api/v1/agents/analysis`: runs 12 deterministic specialist analysis modules against completed MT5 candles without recording a signal. These are one-request analysis modules, not independent autonomous worker processes.
- `/api/v1/backtesting/*`: historical simulations, validation, walk-forward and cost diagnostics.
- `/api/v1/risk/monitor`: advisory monitoring from recorded signal outcomes.
- `/api/v1/risk/position-size`: broker-native volume estimate using MT5 `order_calc_profit` and the connected account currency. This is a calculation only; no order is submitted.

## Remote API access guard

The API allows loopback development clients by default. Requests from non-loopback client addresses are rejected unless `API_ACCESS_TOKEN` is configured and sent as an HTTP Bearer token. Keep this token private and inject it through the backend environment; never commit it or put it in a public frontend bundle. This is a basic remote-access guard, not a replacement for full user authentication, roles, TLS or a hardened reverse proxy.

## Production deployment checklist

Before exposing the API beyond localhost:
1. Add full user authentication and authorization / roles for every non-public endpoint.
2. Terminate TLS at a trusted reverse proxy; restrict CORS to exact production frontend origins.
3. Add rate limiting, request-size limits, structured logs, alerting and secret management.
4. Configure durable storage, automated encrypted backups and tested restore procedures.
5. Add an economic-calendar provider only after source, timezone, update cadence and outage handling are defined.
6. Run the full backend test suite, frontend build, API smoke tests and MT5 disconnection/reconnection tests.
7. Keep order execution disabled. Do not expose this research API directly to the public internet without the security controls above.
