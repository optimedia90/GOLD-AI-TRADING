# Phase 16.3 — Final QA

Branch: `feature/phase15-validation-shadow-stability`

## Automated checks

| Area | Current coverage | Evidence / command |
|---|---|---|
| Backend tests | Automated | `cd backend && python -m pytest -q` |
| API tests | FastAPI TestClient coverage, including validation, readiness and safety invariants | `backend/tests/test_main.py`, `backend/tests/test_phase16_qa.py` |
| Security checks | JWT/API-key/RBAC/rate-limit and security-header tests | `backend/tests/test_security.py`, `backend/tests/test_phase16_qa.py` |
| Data validation | Historical candle filtering and shadow-trade validation tests | `backend/tests/test_phase15_validation.py`, `backend/tests/test_phase16_qa.py` |
| Frontend quality | ESLint and production build in frontend CI; no component test runner currently configured | `cd frontend && npm run lint && npm run build` |
| Browser tests | Manual smoke test required; automated browser runner is not configured yet | See manual checklist below |
| MT5 integration | Windows terminal-dependent; Linux CI intentionally excludes MetaTrader5 | See MT5 checklist below |
| Failure recovery | SQLite backup/restore tests exist; process restart and MT5 reconnect need runtime verification | `backend/tests/test_infrastructure.py` |

## Safety invariants

- Broker execution and order placement must remain disabled.
- MT5 checks must use read-only calls; never submit, modify, or close an order.
- Use synthetic/test candles for validation tests.
- Never put API keys, passwords, access tokens, or account identifiers in test logs or screenshots.

## Browser smoke checklist

1. Start backend with `python -m uvicorn app.main:app --reload`.
2. Start frontend with `cd frontend && npm run dev`.
3. Open the dashboard and confirm it renders without a blank page or console errors.
4. Navigate Dashboard, AI Signals, Advanced Strategy, Phase 3 AI Analysis, Phase 15 Validation, Live Chart, Signal History, Performance, Backtesting, News & Calendar, Risk Management, AI Assistant and Settings.
5. Switch M1, M5, M15, H1 and H4 where timeframe controls are present.
6. Stop the backend and confirm the UI displays an offline/unavailable state rather than stale data as live.
7. Restart the backend and confirm the UI recovers without a full browser refresh.
8. Resize to desktop and mobile widths; confirm navigation and primary panels remain usable.

## MT5 read-only integration checklist (Windows + logged-in terminal)

1. Confirm MetaTrader5 Python package is installed in the backend virtual environment.
2. Confirm the MT5 terminal is open and logged in to a demo account.
3. Check `/api/v1/system/status` and confirm market-data connection state is truthful.
4. Check symbol availability and read-only tick/candle endpoints for XAUUSD.
5. Verify UTC timestamps, positive bid/ask/price values, and OHLC invariants.
6. Close terminal/network temporarily; confirm status changes to unavailable/not_connected.
7. Reopen terminal/network; confirm reconnect and fresh tick timestamps.
8. Confirm broker execution remains disabled and no order is created.

## Exit criteria

- Backend pytest suite passes.
- Frontend lint and production build pass on the feature branch.
- API safety and data validation tests pass.
- Browser smoke checklist is completed and recorded.
- MT5 read-only connection/disconnection/recovery checklist is completed on the user's Windows machine.
- Backup restore tests pass and live databases remain unchanged.

Do not mark Phase 16.3 complete while browser or Windows MT5 checks remain unverified.
