# Dashboard Refresh, Signal Reliability and Paper-Autonomy Plan

## Scope and safety boundary

This workstream improves the existing signal-only GOLD AI Trading platform. The first autonomous execution target is a deterministic paper-trading simulator only. It must not call MT5 order placement, modify, or close APIs. Broker execution remains disabled.

## Phase 1 — Dashboard responsiveness and truthful feed state

- Reduce redundant MT5 tick polling; retain one in-flight request per chart.
- Distinguish terminal connectivity, historical candle availability, and a fresh live quote.
- Show quote age, request latency, last candle timestamp, provider, and explicit stale/unavailable states.
- Avoid presenting a connected terminal as proof of a tradable live quote.
- Profile candle, tick, indicator, signal, and specialist-analysis request latency separately.
- Move to a shared market-data refresh/cache layer before adding more polling consumers.
- Preserve chart history, timeframe switching, resize behavior, and indicator alignment.

## Phase 2 — UX redesign

- Establish a responsive dashboard grid for desktop, laptop, and tablet.
- Make the price/feed status, active symbol/timeframe, signal decision, and risk state the primary hierarchy.
- Collapse specialist modules into a compact summary with expandable detail; distinguish not-run, blocked, stale, failed, and completed states.
- Add visible loading skeletons, last-updated timestamps, retry actions, and actionable error messages.
- Keep historical-candle mode visually distinct from live-tick mode.
- Improve chart controls, spacing, typography, contrast, and mobile navigation without hiding risk warnings.

## Phase 3 — Signal and risk correctness gates

- Make missing, stale, malformed, or unverifiable market/news inputs fail closed.
- Correct daily loss accounting using a broker-day equity baseline and separate realized/floating P&L.
- Enforce valid position-size/risk calculations before a signal can be paper-executed.
- Align volatility, session, and news policy between strategy profile and master decision.
- Record every blocked decision with a machine-readable reason.
- Keep confidence labelled as a rule/checklist score, not a probability.

## Phase 4 — Autonomous paper trading

- Add a separate paper execution service and ledger; never reuse MT5 order endpoints.
- Use deterministic fills with configurable spread, slippage, commission, swap, and gap handling.
- Enforce per-trade risk, max concurrent positions, daily loss limit, max drawdown, cooldown, and kill switch.
- Persist orders, fills, positions, equity, fees, and decision snapshots.
- Support restart recovery, idempotency, and duplicate-signal prevention.
- Provide pause/resume controls and a clear PAPER MODE banner.
- Add tests proving that paper execution cannot reach broker execution code.

## Phase 5 — Validation and release

- Unit, integration, and property tests for risk, stale feeds, malformed news, and paper fills.
- Live/backtest decision parity tests on timestamped historical inputs.
- Frontend lint/build and backend test suite.
- Run a shadow/paper soak test and review drawdown, expectancy, rejected trades, latency, and data outages.
- Do not enable real-money execution as part of this workstream.

## Acceptance criteria

1. A terminal-connected but tick-stale state can never be displayed as a live quote.
2. Chart refresh is responsive without high-frequency request flooding.
3. Every unavailable or blocked analysis module reports a reason and last update.
4. Paper orders are generated only from validated, risk-approved signals.
5. The paper ledger survives backend restarts and prevents duplicate entries.
6. Automated tests demonstrate zero broker order calls in paper mode.
7. Existing MT5 broker execution remains disabled.
