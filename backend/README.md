# Gold AI Trading API

This is the first backend foundation for the Gold AI Trading workspace.

## Current scope

- FastAPI application with a liveness endpoint.
- Explicit system integration status.
- Local frontend CORS allowlist.
- Broker execution remains disabled. No trading or broker credentials are accepted.

The API does **not** provide live prices, signals, account balances, news, AI analysis, or database persistence yet. The status endpoint reports these integrations as disconnected until they are genuinely implemented and tested.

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

## Safety boundary

This service is a local development API only. Do not add broker passwords, API keys, or account credentials to frontend code, Git, or chat. No order-placement endpoint exists.
