# GOLD AI Trading

A local-first XAUUSD research dashboard using React + Vite, FastAPI, SQLite and a read-only MetaTrader 5 data adapter.

## Safety model

- Broker order placement is disabled. The application reads MT5 market/account data only.
- Signals are deterministic rule-based assessments, not AI predictions or financial advice.
- The confidence field is a checklist score, not a probability.
- Backtests are candle-based simulations. Same-candle stop/target ambiguity is resolved conservatively where documented.
- USD news/event risk uses a free no-key calendar feed by default; stale, missing or incomplete data is treated as unknown and blocks clearance.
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

## Verification

Run backend tests:

```powershell
cd backend
python -m pip install pytest
python -m pytest -q
```

Run frontend production build:

```powershell
cd frontend
npm ci
npm run build
```

## Free economic calendar (no API key)

The Phase 2 strategy engine uses the XOOMAR public USD economic-calendar endpoint by default. No paid subscription, account key or API key is required. The feed aggregates scheduled releases from official sources including BLS, BEA, Census, the Federal Reserve, Department of Labor and Treasury. The no-key limit is 10 requests per minute; the backend caches responses and uses ETag revalidation.

- Provider documentation and attribution: https://xoomar.com/markets/api/calendar
- The adapter requests high-importance USD releases and checks the configured 30-minute window around the completed candle.
- The dashboard shows the feed source, last update, nearby events and risk status.
- The feed is not a full consensus calendar: forecast/consensus values are not supplied. Do not assume an empty or stale response proves there is no market risk.
- If the free provider is unavailable or its update is older than 36 hours, news risk is marked unknown and the Advanced Strategy Engine returns WAIT.
- An operator-maintained local JSON file can be used as an offline override by setting `ECONOMIC_CALENDAR_JSON`. Timestamps must include a timezone and the file must be refreshed by the operator.

## Backtest entry validation

Phase 4 historical simulation validates every proposed entry against the executable next-candle price before admitting a trade:

- Stop-loss must remain on the adverse side of the executable entry; gaps through the stop are rejected.
- Initial stop distance must be at least 0.10 × ATR(14); missing or invalid ATR is rejected rather than producing an unstable R denominator.
- All three targets must be favorable and strictly ordered in the trade direction.
- Rejected entry counts are returned in `entry_diagnostics`; they are not silently included in performance metrics.

These guards reduce malformed or artificially inflated R-multiples. They do not make candle-based backtests equivalent to tick-level execution or establish live-trading readiness.

## Phase 4 historical backtesting and validation

The Phase 4 simulator is a deterministic, candle-based research engine:

- TP1 / TP2 / TP3 partial exits use fixed 40% / 30% / 30% allocations.
- Break-even management can move the stop to entry after TP1 and lock TP1 after TP2.
- ATR trailing updates after a completed candle and applies from the next candle.
- Spread and slippage are adverse price-unit costs; commission is an explicit round-turn price-unit input.
- Long and short swap inputs are explicit per-lot rollover assumptions. The simulator uses a calendar-date rollover approximation; broker triple-swap schedules and contract-specific conversions are not modelled.
- Monte Carlo bootstraps closed-trade R multiples with a fixed seed; it describes sequence risk, not future returns.
- A predeclared parameter grid selects only on the first 70% chronological training segment and reports once on the final 30% holdout. The final training candles are retained only as indicator warm-up for holdout signals; no training positions are carried and holdout entries begin at the first test candle. At least 20 closed training trades are required before selecting parameters.
- The Phase 4.1 validation suite runs independent 90 / 180 / 365-day samples and compares fixed-stop, break-even-only, trailing-only, and combined management, with risk and Monte Carlo diagnostics.
- Entry validation rejects wrong-side/gapped stops, invalid target order, invalid ATR, non-finite inputs and stop distances below the configured ATR floor.

All price-unit costs must be calibrated against the instrument's contract and broker statement. OHLC candles cannot reveal exact intrabar ordering; stop-first handling is conservative, not tick-level execution. Open trades are excluded from closed-trade performance metrics. These simulations do not establish production readiness or future profitability.

## Phase 3 explainable signal intelligence

The `/api/v1/analysis/phase3` endpoint and Phase 3 dashboard combine deterministic, inspectable analysis:

- Weighted strategy-family confluence from EMA, RSI, market structure, multi-timeframe alignment, liquidity sweeps, active OB/FVG zones and premium/discount location. The score is evidence agreement, not probability or win rate.
- Descriptive market-regime classification using recent completed-candle directional efficiency and Phase 2 ADX/ATR context.
- Historical candle-body analogues with a minimum-sample warning and signal-direction favorable/adverse counts. This is a simple pattern analogue, not a predictive model.
- False-signal caution flags for timeframe conflict, unconfirmed BOS, high volatility, opposing votes, high or unknown news risk, weak confluence and non-trending conditions.
- Plain-language supporting/opposing evidence and risk explanations.
- Fixed-filter and walk-forward strategy comparisons using historical simulation only.

All Phase 3 outputs are shadow-only. They do not override the baseline signal or authorize broker orders. Historical samples are descriptive, and small samples must not be interpreted as a performance guarantee.

## Phase 7 signal lifecycle and Phase 8 Smart Money Concepts

The latest-signal endpoint includes a Phase 7 lifecycle assessment and Phase 8 SMC context:

- Signal lifecycle metadata records the last completed candle, entry confirmation basis, timeframe-based expiry, close-based invalidation rule, agreement/disagreement evidence and per-target risk-to-reward.
- SQLite signal history stores the configured TP ladder, target touch sequence, lifecycle status, expiry timestamp, invalidation metadata and outcome-resolution details. Existing databases are migrated additively; existing history is retained.
- Forward outcome tracking is direction-aware for BUY and SELL. Partial targets are recorded in order; the configured final target is required for a win. If stop and target levels occur in the same OHLC candle, stop-first is used and the ambiguous target levels are retained in the outcome detail.
- Expiry and close-based invalidation are evaluated against subsequent completed candles. OHLC history cannot reveal the true intrabar sequence; this remains a conservative shadow assessment, not a broker fill simulation.
- SMC context includes external/internal swing structure, BOS/CHoCH, equal highs/lows, buy-side/sell-side liquidity pools, sweeps, interpretive inducement candidates, nearby liquidity targets, bullish/bearish OB and FVG zones, mitigation/freshness/invalidation, premium/discount dealing range, DST-aware New York kill-zone context and completed-candle multi-timeframe alignment.
- SMC zones are deterministic price-action heuristics. They do not prove institutional orders, and session windows are contextual rather than trade triggers.
- The AI Signals workspace exposes Phase 7 quality/lifecycle and Phase 8 SMC details. These remain advisory/shadow analysis; they do not override baseline signals or enable execution.

Broker execution remains disabled. All lifecycle and SMC outputs are research context, not financial advice or guaranteed trade outcomes.

## Important endpoint groups

- `/api/v1/market-data/*`: read-only MT5 candles, tick, indicators, symbol and account information.
- `/api/v1/news/calendar`: upcoming USD macro events from the no-key calendar adapter; stale or unavailable feeds return unknown risk rather than a clear schedule.
- `/api/v1/signals/*`: deterministic signal assessments, history and journal.
- `/api/v1/intelligence/insights`: explainable rule checks and descriptive historical diagnostics.
- `/api/v1/assistant/ask`: deterministic market-context explanations; not an external LLM.
- `/api/v1/backtesting/*`: historical simulations, validation, walk-forward and cost diagnostics.
- `/api/v1/risk/*`: advisory risk monitoring and position-size support.

## Phase 6 market data and charting foundation

The Phase 6 implementation is being built on the existing read-only MT5 adapter and chart workspace. Current additions include:

- Supported chart timeframes are M1, M5, M15, H1 and H4.
- `GET /api/v1/market-data/candles` returns chronologically sorted, de-duplicated OHLC bars with UTC timestamps, forming/closed candle flags, stale-candle age/status, duplicate-removal count and a gap count. Large gaps can be normal broker market closures and must not automatically be treated as missing data.
- `GET /api/v1/market-data/candles/range?symbol=XAUUSD&timeframe=M15&start=2026-12-01T00:00:00Z&end=2026-12-02T00:00:00Z` loads a bounded timezone-aware historical range (maximum 366 days).
- `GET /api/v1/market-data/tick` exposes live bid, ask, spread, UTC tick timestamp and freshness. Future-dated ticks beyond the allowed clock-skew tolerance are marked stale.
- Technical calculations now include EMA 9/20/50/100/200, RSI(14), MACD(12/26/9), ATR(14), ADX(14), Bollinger Bands(20,2) and VWAP only when broker real-volume data is positive. VWAP resets at UTC date boundaries; tick volume is not substituted for real volume.
- Live Chart controls expose the expanded indicator set, tick-volume display, current/bid/ask quote levels and read-only signal entry/SL/TP overlays. Historical range loading is available from the chart workspace.
- Smart-money overlays render valid order-block/FVG zones, support/resistance, equal-high/low liquidity pools, liquidity sweeps, and BOS/CHoCH levels from the existing strategy-analysis API.
- The dashboard chart uses Lightweight Charts with candlesticks, volume, crosshair, time/price axes, zoom and pan. The dedicated Live Chart workspace also includes crosshair, zoom and pan controls.

The Phase 6 foundation is implemented, but it is not marked production-complete until the full chart/backend integration, responsive review and final acceptance test pass. No live broker execution is enabled.

## Production deployment checklist

Before exposing the API beyond localhost:
1. Add authentication and authorization for every non-public endpoint.
2. Terminate TLS at a trusted reverse proxy; restrict CORS to exact production frontend origins.
3. Add rate limiting, request-size limits, structured logs, alerting and secret management.
4. Configure durable storage, automated encrypted backups and tested restore procedures.
5. Re-verify the free calendar provider contract, UTC timestamps, update cadence, attribution and outage handling before relying on news clearance.
6. Run the full backend test suite, frontend build, API smoke tests and MT5 disconnection/reconnection tests.
7. Keep order execution disabled. Do not expose this research API directly to the public internet without the security controls above.

## Phase 5 operational health and SQLite maintenance

The backend exposes:
- `GET /health`: API process liveness only.
- `GET /health/ready`: readiness based on a real SQLite integrity/schema check.
- `GET /api/v1/system/status`: live MT5 terminal state plus actual SQLite health.
- `GET /api/v1/system/metrics`: bounded rolling request-latency/status counters (last 500 requests; in-memory and reset on restart).

MT5 tick responses include `tick_age_ms`, `feed_status` (`live` / `stale`) and `is_stale`. A stale quote is not represented as a fresh feed. Failed MT5 initialization uses bounded exponential retry backoff (1–30 seconds) rather than retrying on every chart poll. All MT5 integration remains read-only; broker order execution remains disabled.

### Signal database backup and restore

Run these commands from the `backend` directory:

```powershell
python backup_database.py backup
python backup_database.py backup --destination data/manual-backup.db
python backup_database.py restore data/backups/signals_YYYYMMDDTHHMMSS.ffffffZ.db
```

Backups use SQLite's online backup API and are checked with `PRAGMA quick_check`. Restore validates the source schema and integrity, creates a pre-restore backup of the current database, writes a temporary database, verifies it, and then atomically replaces the live file. **Stop the FastAPI backend before restore**, especially on Windows, so no process holds the SQLite file open. Keep backup files outside source control and protect them as they contain local signal history and journal notes.

These health/metrics values are operational diagnostics, not a guarantee of broker uptime or profitable signals. Request metrics are process-local and are cleared when the backend restarts.

- HTTP and request-validation failures return a consistent error envelope while retaining the existing `detail` field for frontend compatibility.
- Settings displays live backend/database readiness, MT5 symbol and last-tick freshness, plus the bounded API latency snapshot.
- The dashboard and module registry no longer display fabricated agent health percentages, bot counts as running workers, or simulated agent activity. They identify modules as reference-only until actual workers and telemetry are implemented.
- A failed Advanced Strategy or Phase 3 refresh clears old results rather than presenting stale analysis as current.



## Phase 9 — Backtesting, Analytics, Monte Carlo and Optimization

The Phase 4 portfolio simulator is extended with Phase 9 reporting:
- Optional custom ISO date range (maximum 730 days) in addition to lookback days.
- Configurable starting balance and risk percentage, with per-trade indicative lot sizing from stop distance, tick size and tick value. This is a sizing reference; the historical portfolio simulator still uses the explicit fixed lot-size input.
- Closed-trade average win/loss, consecutive win/loss streaks, UTC daily and monthly summaries, UTC session summaries, BUY-vs-SELL comparison, and R-multiple equity/drawdown curves.
- Monte Carlo now includes maximum losing-streak percentiles alongside final R and drawdown distributions.
- Existing fixed management comparison (fixed stop, break-even, ATR trailing and combined variants), bounded parameter grid, and chronological train/holdout optimization remain in place.

The API endpoint `GET /api/v1/backtesting/phase4` accepts `start_date`, `end_date`, `starting_balance`, `risk_percent`, `tick_size`, and `tick_value_per_lot` in addition to existing symbol, timeframe, costs, lot size, position cap and Monte Carlo controls. Use ISO-8601 timestamps for dates. All output is historical simulation only; no broker order is submitted. Account-currency sizing must be calibrated to the connected broker's contract specification and profit-currency conversion.


## Phase 10 — Account Information and Risk Management

Phase 10 adds read-only account and exposure diagnostics:
- Account snapshot reports balance, equity, floating P/L, account currency, used/free margin, margin level, leverage, and UTC daily and Monday-to-date weekly realized-plus-floating P/L estimates from MT5 deal history.
- Broker symbol specification exposes point, tick size/value (including profit/loss tick values), contract size, profit/margin currencies, minimum/maximum volume and volume step.
- `GET /api/v1/market-data/open-positions` (via the account risk assessment) reads open MT5 positions without modifying them.
- `GET /api/v1/risk/assessment` combines account, symbol specification, open-position exposure, configurable guardrail thresholds, risk/reward, spread-to-stop and ATR-to-stop diagnostics.
- The position-size engine rounds down to broker volume step and refuses a size below minimum or above maximum. Profit-currency to account-currency conversion must be explicitly verified; the API does not invent an exchange rate.
- Exposure summaries report open positions, gross lots, buy/sell lots by symbol, and floating P/L plus swap. Stop-risk and correlation risk remain explicitly unavailable unless reliable stop economics and synchronized return series are supplied.
- Daily and weekly loss use UTC deal-history estimates plus floating P/L. Peak-to-equity drawdown and consecutive closed-loss streak remain caller-supplied unless a reliable persisted/equity-history source is available. Unknown measurements are warnings, not assumed-safe values; an unspecified loss streak is never treated as zero. Position sizing prefers the broker's loss-side tick value and only assumes a 1:1 conversion when symbol profit currency exactly matches account currency; otherwise a verified conversion rate is required.
- The Risk Management page now includes a Phase 10 assessment refresh, open exposure by symbol, guardrail status and broker-aware suggested sizing based on a fresh XAUUSD quote and the configured stop distance.

All account and position reads are read-only. Risk-limit status is advisory in the current signal-only system: it does not block, submit, modify or close broker orders. Correlation analysis requires synchronized multi-symbol return history; it is not inferred from symbol names or current position direction.

### Phase 10 follow-up — portfolio risk tracking

- **Portfolio correlation:** the risk assessment now calculates pairwise Pearson correlation from synchronized, completed M15 close-to-close returns for symbols that currently have open MT5 positions. It requires at least 30 aligned returns per pair; missing/short histories remain unavailable rather than being guessed. Correlation is a co-movement diagnostic, not stop-risk aggregation.
- **Peak drawdown:** the API persists periodic account equity snapshots in `backend/data/phase10_tracking.sqlite3` (override with `GOLD_RISK_TRACKING_DB`). Peak-to-current drawdown is calculated from the persisted high-water mark **since tracking started**. It cannot reconstruct pre-installation account peaks. Snapshots are rate-limited to one per account per minute.
- **Actual consecutive losses:** MT5 deal history is grouped by position ID, and net P/L includes profit, commission, swap and fees. Positions that remain open are excluded so partial closes are not treated as completed trades. The current trailing loss streak is unknown when broker history or open-position data is unavailable.
- The Risk Management page displays all three measurements and the pairwise correlation table. The risk endpoint still treats these as advisory diagnostics; no order is placed, modified, blocked or closed.
- Endpoint: `GET /api/v1/risk/assessment`. Broker execution remains disabled and signal-only mode is unchanged.

## Phase 11 — Performance Analytics & Trade Journal

- Added a dedicated SQLite `trade_journal` table with optional Signal ID, symbol, BUY/SELL, entry, stop, target ladder, exit, exit reason, opened/closed timestamps, calculated holding duration, strategy, timeframe, session, volatility, market regime, original signal explanation, notes, net R, net P/L, commission, swap and record type.
- `POST /api/v1/trade-journal` creates a manual/verified journal entry; `PATCH /api/v1/trade-journal/{id}` records exit details and final results. These endpoints never send broker orders.
- `POST /api/v1/trade-journal/from-signal/{signal_id}` imports an AI signal-history record and explicitly labels it `signal_simulation`; imported signals are not represented as actual MT5 fills.
- `GET /api/v1/trade-journal` returns records plus analytics. `GET /api/v1/trade-journal/analytics` returns win rate, profit factor, expectancy, net/average R, max drawdown in R, consecutive win/loss streaks, equity curve, trade distribution, daily/weekly/monthly results and breakdowns by direction, strategy, timeframe, session, volatility and market regime.
- `GET /api/v1/trade-journal/compare` compares two historical periods using the same journal-only Net R basis.
- `GET /api/v1/trade-journal/export.csv` exports journal records. `GET /api/v1/trade-journal/report.pdf` generates a PDF summary and recent trade table (ReportLab dependency).
- Frontend: new **Trade Journal** workspace includes manual record creation, close details, AI signal import, performance metrics, equity curve table, trade distribution, monthly results, analytics breakdowns, CSV export and PDF report.
- Performance metrics include only closed records with a recorded Net R. They do not infer actual profit from an AI signal or a target touch. Historical comparisons and exports use the same explicit journal data source.
- Broker execution remains disabled; journal functions are record-keeping only.

### Phase 11 metric definitions and limitations

- Win rate counts trades with Net R greater than zero as wins; zero-R records are neither wins nor losses.
- Profit factor is gross positive R divided by absolute gross negative R. It is shown as infinite when there are gains but no losses.
- Expectancy and average R are mean recorded Net R per closed trade. Maximum drawdown is measured on cumulative R from the journal sample's starting point, not account-currency equity.
- A monthly heatmap is represented as monthly Net R buckets; daily/weekly/monthly tables are UTC/date-string grouped from the recorded close timestamps.
- Manual execution records require the user to supply actual net R and net P/L; the system does not claim broker verification without a broker execution integration.

## Phase 12 — Economic Calendar & News Risk

- The News & Calendar workspace now uses live backend calendar data rather than demo event rows. The backend supports provider selection through `ECONOMIC_CALENDAR_PROVIDER`: `auto`, `xoomar`, `local_json`, `finance_api`, or `disabled`.
- `auto` uses a configured local JSON calendar when `ECONOMIC_CALENDAR_JSON` is set; otherwise it uses the no-key XOOMAR free calendar adapter. `local_json` requires an events array. `finance_api` requires `FINANCE_CALENDAR_API_URL` and optionally uses server-side `FINANCE_CALENDAR_API_KEY` as Bearer and X-API-Key headers. The generic finance API adapter expects an `events` or `data` JSON array with event time, title, impact, country/currency, source, previous, forecast and actual fields.
- Provider requests are cached for 15 minutes. Provider health, freshness, update timestamp, attribution and API-key configuration status are exposed without returning secret values. A provider error, stale feed, unsupported provider or missing timestamp yields unknown risk rather than a false all-clear.
- Event normalization classifies FOMC/rate decisions, CPI, PCE, NFP/payrolls, unemployment, GDP, retail sales and PPI when the provider event title contains recognizable terms. Event details include UTC event time, country, currency, impact, previous, forecast, actual, agency/source URL and event category when supplied.
- `GET /api/v1/news/calendar` accepts `window_minutes`, `pre_event_minutes` and `post_event_minutes`. It returns countdown minutes, before/after phase, high-impact event context, data freshness, provider health and USD/XAUUSD relevance context. Defaults for the pre/post windows are 30 minutes.
- `GET /api/v1/news/provider` reports provider selection and configuration status without exposing secrets.
- The frontend calendar shows event countdown/phase, country, currency, impact, previous, forecast, actual, source, feed freshness, provider health and a high-impact warning. Times are returned in UTC and rendered in the browser's local timezone.
- After-event monitoring is represented by the event phase and post-event window. ATR-based volatility regime remains a separate completed-candle measure; it must not be interpreted as causal proof that an event caused a price move.
- News risk is informational/advisory. No broker orders are submitted, modified or blocked. Missing or unknown impact is not silently downgraded to low risk.


## Phase 13 — Market Intelligence, Explanation Engine & Assistant

- The intelligence report combines descriptive market regime (30 completed candles), ADX trend-strength context, RSI/MACD momentum readings when present, ATR volatility regime, liquidity sweeps and active OB/FVG candidates, premium/discount location, and M5/M15/H1/H4 confluence supplied by the live signal.
- Strategy comparison is an evidence-vote comparison across EMA trend, RSI momentum, market structure, multi-timeframe alignment, liquidity sweep, OB/FVG and premium/discount. Missing evidence does not earn points. The score is agreement weight, not probability or win rate.
- Historical analogues compare the last five candle-body directions with prior windows at >=80% similarity and report subsequent five-candle descriptive outcomes. Fewer than five matches are sample-gated and never interpreted as a forecast.
- The explanation payload returns supporting evidence, conflicting strategy votes, WAIT/no-trade reason, deterministic risk warnings and evidence-source/candle-count metadata.
- The assistant handles signal/structure/strategy explanations, regime/momentum/liquidity questions, historical performance context and backtest summaries. Backtest questions run the local historical simulator over available completed candles; summary metrics include closed trades, win rate, Net R, expectancy and max drawdown with the simulator's execution/cost caveats.
- Optional LLM adapter is disabled by default. To enable, configure `AI_PROVIDER=openai_compatible`, `AI_API_BASE_URL` (OpenAI-compatible base URL, e.g. `https://api.openai.com/v1`), `AI_API_KEY`, and `AI_MODEL` in the backend environment. The key remains server-side. If the provider is disabled, misconfigured, unavailable or returns invalid output, deterministic answers remain the fallback.
- Prompt version is `gold-assistant-v1.0`. The adapter passes only the question and selected market/history/backtest context, instructs the model to treat inputs as data, requires unknowns to remain unknown, limits output length, strips HTML-like tags, and provides no broker/order tools. LLM output is still untrusted explanatory text and should be checked against the structured evidence.
- Monthly usage telemetry stores token counts and estimated USD cost in SQLite. Configure `AI_INPUT_USD_PER_1K_TOKENS` and `AI_OUTPUT_USD_PER_1K_TOKENS` for estimates. Zero rates do not mean the service is free; provider billing remains authoritative.
- Read-only endpoints: `GET /api/v1/assistant/provider` (safe provider/config status and monthly usage), `POST /api/v1/assistant/ask`, and `GET /api/v1/intelligence/insights`.
- All outputs are descriptive and advisory. Historical analogues do not establish causation, backtests do not predict future performance, and broker execution remains disabled.


## Phase 14 — Multi-Bot Intelligence & Orchestration

The Phase 14 orchestration service registers 13 independent, request-driven analytical workers:

1. Trend Bot — EMA trend and ADX strength context.
2. Structure Bot — market-structure trend, BOS and CHoCH context.
3. Liquidity Bot — confirmed buy-side/sell-side sweep context.
4. OB/FVG Bot — active, unmitigated order-block and fair-value-gap zones.
5. Indicator Bot — EMA 9/21 and RSI(14) agreement.
6. MTF Bot — higher/lower timeframe directional alignment.
7. Volatility Bot — ATR volatility regime and caution warnings.
8. Session Bot — timezone-aware session context; never a directional trigger.
9. News Bot — macro-event risk and feed-health warnings; unknown is not treated as clear.
10. Entry/Exit Bot — entry, stop and target-plan integrity.
11. Risk Bot — live broker-aware indicative sizing and measured guardrail checks. Missing sizing or risk measurements veto a directional orchestration decision.
12. Validation Bot — baseline direction, weighted confluence and Phase 3 false-signal warnings.
13. Portfolio Bot — current MT5 open exposure plus locally recorded signal performance (not broker-fill performance).

### Standard worker contract and orchestration

- Every worker receives the same immutable request snapshot: symbol, timeframe, baseline signal, completed candles, Phase 3 analysis, confluence, risk, portfolio and session context.
- Every worker returns a normalized schema: bot ID/name, health status, BUY/SELL/WAIT vote, confidence, configured weight, evidence, warnings, details, duration and broker-execution-disabled flag.
- Workers execute concurrently in isolated futures. A per-worker timeout (default 1.5 seconds, configurable up to 10 seconds) and exception boundary prevent one worker error from aborting the other results. Timed-out workers are cancelled where possible and marked `timeout`.
- Weighted directional evidence is calculated as configured bot weight × confidence. Neutral/context-only workers do not add directional votes. The final BUY/SELL requires the baseline signal to agree, at least four directional workers, at least 60% normalized winning vote share and at least 15% margin between sides.
- Baseline WAIT, incomplete broker-aware risk sizing, breached/unknown risk limits, validation vetoes, high false-signal risk, insufficient evidence or conflicting opinions suppress directional approval and return WAIT. The orchestrator cannot upgrade a baseline WAIT.
- These thresholds are conservative policy defaults, not trained weights or calibrated win probabilities. Confidence is evidence agreement only.
- The audit ledger stores UTC run ID/time, symbol/timeframe, SHA-256 input digest, each worker result, conflicts, weighted totals, vetoes, thresholds, timeout settings and final decision in the existing SQLite database. Audit records contain worker evidence and derived risk sizing, not raw API credentials. The ledger is append-only through the exposed API.
- `GET /api/v1/orchestration/health` lists configured worker capabilities; it is a registry, not persistent daemon health. `GET /api/v1/orchestration/run?symbol=XAUUSD&timeframe=M15` runs a fresh analysis snapshot. `GET /api/v1/orchestration/audit?limit=50` reads recent audit records.
- The AI Bots Control page runs the orchestration on demand and displays bot votes, evidence, warnings, execution duration, conflicts, aggregation policy and audit history.
- No autonomous background bots, model-based agents, broker orders or order-management functions are introduced. All workers are deterministic and read-only; broker execution remains disabled.


## Phase 16.1 security

See [Phase 16 Security Guide](docs/PHASE16_SECURITY.md) for authentication, role-based access, API-key handling, CORS, rate limiting, HTTPS, secret management, audit logging and production configuration. Authentication enforcement remains disabled for local development until the frontend sign-in integration is ready; production configuration fails closed if required security settings are absent.
