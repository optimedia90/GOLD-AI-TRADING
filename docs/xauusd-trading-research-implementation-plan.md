# XAUUSD Trading Research Engine — Audit and Implementation Plan

## Confirmed scope

- Market: XAUUSD only.
- Research horizon: request up to 10 years, but only use data that the connected MT5 broker actually supplies and that passes timestamp/OHLC/continuity checks.
- Mode: historical research and paper trading only.
- Hard safety invariant: broker execution disabled; no order-placement adapter, endpoint, or live execution workflow may be introduced.
- No strategy may be called profitable or production-ready from in-sample results alone.

## Existing repository audit (branch: feature/smc-chart-analysis-panel)

### Existing foundations to reuse
- Read-only MT5 candle adapter in `backend/app/mt5_market_data.py`.
- Existing deterministic signal backtest and scaled exit simulator in `backend/app/backtesting.py`.
- Existing SMC multi-timeframe simulator in `backend/app/smc_backtesting.py`.
- Existing validation, chronological walk-forward, fixed-filter comparison, cost diagnostics, and Monte Carlo utilities.
- Existing indicator calculations, paper account/risk limits, signal history, and loss analysis.
- Existing tests for MT5 history, backtesting, SMC backtesting, Monte Carlo, and API routes.

### Gaps confirmed in current code
1. Most standard backtesting API routes cap the requested horizon at 730 days; SMC is capped at 365 days. The current API cannot request the user's 10-year horizon.
2. MT5 historical retrieval currently calls `copy_rates_range` once for the full range. The result reflects broker/terminal history availability; there is no guarantee of ten years of complete candles.
3. The historical response sorts/deduplicates timestamps but does not yet publish a complete coverage/continuity report suitable for certifying a ten-year dataset.
4. Existing strategy simulation is centered on the current rule signal engine, scaled exits, and SMC. There is no independent, versioned strategy catalogue for book-derived trend, breakout, mean-reversion, volatility, and price-action hypotheses.
5. Existing diagnostics classify outcomes by a limited set of descriptive factors. A common per-trade evidence snapshot across strategies is still needed.
6. Existing book/knowledge ingestion and source-attributed concept records are not implemented.

## Architecture and implementation phases

### Phase 0 — Audit and safety contract (documented)
- Preserve current signal, SMC, paper-trading, and history behavior.
- Keep order execution disabled in every new response.
- Do not silently substitute synthetic candles for missing broker history.
- Record dataset provider, exact range, timestamps, candle count, timeframe, gaps, duplicate count, and validation status.

### Phase 1 — Trading knowledge base
- Build an original, source-attributed concept catalogue from legally usable material: user-owned notes, public-domain/openly licensed material, and concise original summaries.
- Do not store or reproduce full copyrighted books without permission.
- Normalize each concept into: hypothesis, market regime, timeframe, entry rule, invalidation, stop, exit, risk constraints, required features, known limitations, source and version.
- Treat book concepts as hypotheses, not proven edges.
- Keep retrieval/explanations separate from the deterministic strategy engine; LLM text must never create or modify executable strategy rules.

### Phase 2 — Versioned XAUUSD strategy catalogue
Initial independent hypotheses:
- Trend: EMA pullback/crossover, ADX trend filter, Turtle-style channel breakout.
- Breakout: prior range high/low and volatility expansion.
- Mean reversion: Bollinger/RSI extremes with explicit range-regime filter.
- Price action/SMC: BOS/CHoCH, liquidity sweep, OB/FVG retest.
- Session: London/New York opening-range hypotheses with DST-aware session definitions.
Each strategy gets fixed, testable rules and immutable version IDs. No automatic parameter optimization in the first pass.

### Phase 3 — Historical data quality and 10-year coverage
- Add bounded/chunked MT5 historical retrieval rather than one unbounded request.
- Start with H1/H4 for a 10-year coverage assessment; evaluate lower timeframes separately because M5/M15 ten-year history can be very large and may not be retained by the broker.
- Validate timezone-aware UTC timestamps, strict ordering, duplicate bars, finite OHLC, OHLC consistency, missing intervals, and first/last available candle.
- Distinguish market closures/weekends from unexplained missing bars; do not label all time gaps as data errors.
- Report actual coverage and refuse to claim a 10-year test if the source cannot supply it.
- Never forward-fill or fabricate missing OHLC candles.

### Phase 4 — Unified backtest engine
- Reuse the current conservative execution assumptions where valid: completed-candle signal, next-candle entry, adverse spread/slippage, conservative same-bar SL/TP ordering.
- Add explicit commission/swap modelling only when broker-specific values and conversion units are known; otherwise mark costs as unmodelled.
- Support one-position-at-a-time and a documented risk model.
- Store trade-level feature snapshots at decision time to prevent hindsight leakage.

### Phase 5 — Validation and robustness
- Chronological in-sample/out-of-sample split.
- Expanding/rolling walk-forward evaluation.
- Multiple market regimes and sub-period reports.
- Spread/slippage/commission stress tests.
- Monte Carlo trade-sequence resampling.
- Report trade count, win rate, expectancy, profit factor, max drawdown, average R, losing streak, exposure, and fold consistency.
- Flag small samples and multiple-testing/selection bias; no single metric ranks a strategy by itself.

### Phase 6 — Research dashboard and AI explanation
- Strategy catalogue, source/concept cards, dataset coverage, run history, side-by-side results, trade ledger, and validation warnings.
- AI may explain measured evidence and limitations, but may not fabricate metrics, infer missing features, or silently change strategy rules.
- A strategy can be marked research candidate only after predeclared validation gates; otherwise WAIT / insufficient evidence.

### Phase 7 — Paper-only observation
- Run approved research candidates in shadow/paper mode.
- Compare paper outcomes with historical validation.
- Require manual review before changing any active signal rules.
- Maintain broker execution disabled permanently for this project scope.

## Research acceptance gates (initial defaults; tune only through documented review)

- Dataset must pass OHLC and timestamp validation; coverage must be explicitly stated.
- At least 100 closed trades for a preliminary descriptive review; 300+ preferred before stronger comparisons. These are sample-size gates, not guarantees.
- Positive out-of-sample expectancy after modelled costs.
- Profit factor above 1 after costs, with drawdown and fold consistency reviewed.
- No strategy is accepted solely on win rate or an in-sample optimized parameter set.
- A failed or underpowered test remains visible as failed/insufficient; it is not hidden.

## Immediate implementation order

1. Implement a historical coverage audit and bounded MT5 range retrieval with tests.
2. Extend research endpoints only after data-volume and memory bounds are explicit.
3. Add a versioned strategy interface and first independent baselines (trend, breakout, mean reversion).
4. Add shared trade evidence snapshots and comparison reports.
5. Connect the dashboard after API contracts and backend tests stabilize.

## Non-negotiable safety

Every new API response that describes research or paper activity must explicitly report:
```json
{
  "broker_execution": {
    "enabled": false,
    "orders_enabled": false,
    "mode": "historical_research_or_paper_only"
  }
}
```
No code in this plan authorizes live order placement, broker credentials, or automatic execution.
