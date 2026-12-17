# GOLD AI — XAUUSD Hybrid Intelligence (Locked Requirements)

Status: approved product scope; implementation must proceed phase by phase.
Base branch: `feature/smc-chart-analysis-panel`.
Implementation branches must not change the base branch directly.

## 1. Locked operating configuration

| Setting | Required value |
|---|---|
| Instrument | XAUUSD only |
| Learning architecture | Hybrid: deterministic rules + machine learning |
| Decision vocabulary | BUY / SELL / WAIT |
| Analysis timeframes | M1, M5, M15, H1, H4, D1 |
| Execution mode | Paper only |
| Paper account target | 10,000 AUD |
| Maximum initial risk per trade | 0.5% = 50 AUD |
| Daily loss limit | 2% = 200 AUD |
| Maximum concurrent open positions | 1 |
| Broker execution | Permanently disabled |
| Broker orders | Permanently disabled |

The existing paper account and its database must be inspected and backed up before any account/configuration migration. Do not recreate, reset, or overwrite an existing account or trade journal to make it match the target values. If existing values differ, report the difference and require an explicit, audited migration plan.

## 2. Timeframe responsibilities

- D1: broad macro structure and regime context; never a standalone entry trigger.
- H4: primary higher-timeframe directional context.
- H1: trend/structure confirmation.
- M15: primary setup and entry-decision timeframe.
- M5: execution/timing confirmation.
- M1: optional microstructure/timing evidence; cannot override M5/M15/H1/H4 or risk gates.

A strategy may define a documented subset/weighting of timeframe evidence. A blanket requirement that every timeframe always has the same direction is not the target architecture. Missing, stale, incomplete, or contradictory required evidence must be handled explicitly per strategy and fail closed where required; no gate may be silently bypassed.

## 3. Decision architecture

### Layer A — deterministic strategy engine
Evidence may include candle anatomy/patterns, price action, chart patterns, SMC (structure/BOS/CHoCH/liquidity/OB/FVG/premium-discount), indicators, market regime, sessions, and strategy-specific MTF rules.

### Layer B — validated ML engine
ML may estimate setup quality/probability and regime only from reproducible, point-in-time features. It must use chronological train/validation/test splits, walk-forward evaluation, cost-adjusted results, calibration checks, and versioned artifacts. No leakage from future candles or future trade outcomes is permitted.

### Final decision gate
A BUY/SELL requires an eligible deterministic strategy candidate, validated ML evidence according to the strategy's acceptance policy, fresh/complete data, valid price/risk levels, and every mandatory account/risk check. Otherwise output WAIT with machine-readable reasons. ML can never override stale-data protection, strategy invalidation, kill switch, position limits, or risk limits. If ML is unavailable, deterministic fallback is allowed only where explicitly configured and still subject to all mandatory gates.

## 4. Strategy library target

Build and validate independent strategies rather than treating strategy profiles as learned models:
1. SMC reversal
2. SMC continuation
3. Price-action pullback
4. Engulfing confirmation
5. Breakout retest
6. EMA trend pullback
7. RSI divergence
8. Range reversal
9. Liquidity grab
10. Session-based setup

Each strategy must define its eligible regime, timeframe roles, entry trigger, confirmation, stop placement, target/exit logic, invalidation, costs, and no-trade conditions. Conservative/Balanced/Aggressive profiles remain configuration/threshold profiles, not ML models.

## 5. Risk and accounting invariants

- Maximum planned initial loss is 50 AUD per trade, calculated from the actual AUD paper-account equity/balance basis selected by the risk policy.
- Daily realized + unrealized loss must stop new entries at 200 AUD / 2% of the defined daily reference balance.
- One open position maximum.
- Position sizing must use verified XAUUSD contract specifications, tick size/value, account-currency conversion, spread, slippage, and commission assumptions. If any required conversion/specification is unavailable, block the trade.
- Risk calculations must be independently rechecked immediately before paper-ledger entry.
- Account state and trade history must not be reset or overwritten by initialization/migration.
- Broker execution and order submission remain disabled in code, configuration, and tests.

## 6. Phased implementation and exit gates

### Phase 0 — safety and baseline
Record current account values, open/closed trade counts, database locations, broker flags, MT5 quote/candle freshness, dependency/test baseline, and current risk configuration. Back up databases before migrations. Resolve the 3% risk-guard vs 2% paper-account discrepancy through a single authoritative policy without changing account data. Add tests proving paper-only behavior and risk caps.

Exit gate: baseline report captured; account preserved; broker flags false; risk policy consistent; baseline and new tests pass.

### Phase 1 — price intelligence
Add dedicated candle anatomy/pattern, price-action, chart-pattern, rejection, and market-regime modules. Patterns must be confirmed on completed candles and expose evidence/invalidations, not just names.

### Phase 2 — strategy intelligence
Implement the ten strategy definitions as independent, testable strategy modules/registrations. Add strategy-specific MTF roles and performance tracking.

### Phase 3 — advanced backtesting
Extend existing backtesting with realistic bid/ask, spread, slippage, commission, contract specs, AUD sizing/conversion, daily loss path, partial exits, trailing stops, walk-forward and Monte Carlo, and regime-level metrics. Avoid look-ahead and survivorship leakage.

### Phase 4 — hybrid ML
Build point-in-time feature generation, labels, chronological datasets, XGBoost/LightGBM training, inference, calibration, out-of-sample validation, and a model registry. Unvalidated/missing models cannot approve ML-dependent setups.

### Phase 5 — self-learning
Review every closed paper trade, update strategy statistics, identify degradation, train candidate models, compare against the incumbent, and promote only through explicit validation gates. No automatic promotion from in-sample performance.

### Phase 6 — decision intelligence
Combine deterministic evidence, strategy selection, regime, MTF, calibrated ML output, and mandatory risk checks into explainable BUY/SELL/WAIT decisions.

### Phase 7 — paper forward testing
Run XAUUSD analysis and paper entries only; monitor fills/cost assumptions, open risk, daily loss, strategy/model performance, and data health. No broker execution.

## 7. Mandatory acceptance tests

- Invalid/missing historical data => WAIT.
- Stale MT5 quote or required stale candle => block.
- Incomplete candle => never used as a confirmed signal.
- Unconfirmed candle/chart pattern => no pattern signal.
- MTF conflict => strategy-specific evaluation; no blind all-timeframe bypass.
- Invalid/missing SL or non-positive risk/reward => block.
- Planned risk > 50 AUD / 0.5% => block.
- Daily loss >= 200 AUD / 2% => stop new entries.
- Existing open paper position => block new entry.
- Missing/unavailable ML => deterministic fallback only if policy permits; all mandatory gates remain active.
- Unvalidated ML model => cannot approve an ML-dependent setup.
- Account/database initialization => preserves existing account and journal.
- Every API/worker/trade path => XAUUSD only.
- Broker execution and broker orders => always false; tests must prove no broker order path is invoked.

## 8. Engineering rules

- Preserve existing modules and public API contracts unless a tested migration is required.
- Prefer extending existing research/backtesting/strategy modules over duplicating them.
- Use isolated feature branches and draft PRs for material changes.
- Do not claim a phase is complete until its acceptance tests pass in the project environment.
- Never loosen a failed gate merely to manufacture a trade.
- Every decision should report evidence, missing checks, strategy/model versions, data timestamps, and a human-readable WAIT reason.
