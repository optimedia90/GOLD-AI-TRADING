"""Independent, deterministic XAUUSD strategy research simulator.

Research-only: completed candles, next-bar-open entries, ATR stops, fixed-R targets,
adverse costs, conservative same-bar stop priority, and no broker execution.
"""
from __future__ import annotations

from math import isfinite, sqrt
import random
from typing import Any

STRATEGY_SPECS = (
    {
        "id": "ema_pullback_v1",
        "name": "EMA trend pullback",
        "family": "trend_following",
        "rules": "BUY when EMA20 > EMA50 and close crosses above EMA20; SELL is inverse. Stop 2x ATR(14), target 2R.",
        "status": "research_candidate",
    },
    {
        "id": "donchian_breakout_v1",
        "name": "Donchian 20-bar breakout",
        "family": "breakout",
        "rules": "BUY on close above the prior 20-bar high; SELL below prior 20-bar low. Current candle excluded. Stop 2x ATR(14), target 2R.",
        "status": "research_candidate",
    },
    {
        "id": "bollinger_rsi_reversion_v1",
        "name": "Bollinger + RSI mean reversion",
        "family": "mean_reversion",
        "rules": "BUY below lower 20-bar, 2-standard-deviation band with RSI(14) < 30; SELL above upper band with RSI(14) > 70. Stop 2x ATR(14), target 2R. No regime filter in v1.",
        "status": "exploratory_no_regime_filter",
    },
)

def _ema(values: list[float], period: int) -> list[float]:
    alpha = 2.0 / (period + 1.0)
    result: list[float] = []
    current = values[0] if values else 0.0
    for value in values:
        current = alpha * value + (1.0 - alpha) * current
        result.append(current)
    return result

def _indicators(candles: list[dict[str, Any]]) -> dict[str, list[float | None]]:
    closes = [float(c["close"]) for c in candles]
    highs = [float(c["high"]) for c in candles]
    lows = [float(c["low"]) for c in candles]
    ema20, ema50 = _ema(closes, 20), _ema(closes, 50)
    tr: list[float] = []
    for i, candle in enumerate(candles):
        prev = closes[i - 1] if i else closes[i]
        tr.append(max(highs[i] - lows[i], abs(highs[i] - prev), abs(lows[i] - prev)))
    atr: list[float | None] = [None] * len(candles)
    for i in range(13, len(candles)):
        atr[i] = sum(tr[i - 13:i + 1]) / 14.0
    rsi: list[float | None] = [None] * len(candles)
    for i in range(14, len(candles)):
        changes = [closes[j] - closes[j - 1] for j in range(i - 13, i + 1)]
        gains = sum(max(v, 0.0) for v in changes) / 14.0
        losses = sum(max(-v, 0.0) for v in changes) / 14.0
        rsi[i] = 100.0 if losses == 0 else 100.0 - 100.0 / (1.0 + gains / losses)
    bb_mid: list[float | None] = [None] * len(candles)
    bb_upper: list[float | None] = [None] * len(candles)
    bb_lower: list[float | None] = [None] * len(candles)
    for i in range(19, len(candles)):
        window = closes[i - 19:i + 1]
        mean = sum(window) / 20.0
        variance = sum((v - mean) ** 2 for v in window) / 20.0
        deviation = sqrt(variance)
        bb_mid[i], bb_upper[i], bb_lower[i] = mean, mean + 2 * deviation, mean - 2 * deviation
    return {"ema20": ema20, "ema50": ema50, "atr14": atr, "rsi14": rsi,
            "bb_upper": bb_upper, "bb_lower": bb_lower,
            "highs": highs, "lows": lows, "closes": closes}

def _direction(strategy_id: str, i: int, data: dict[str, list[Any]]) -> str | None:
    close = data["closes"][i]
    if strategy_id == "ema_pullback_v1":
        if data["ema20"][i] > data["ema50"][i] and close > data["ema20"][i] and data["closes"][i - 1] <= data["ema20"][i - 1]:
            return "BUY"
        if data["ema20"][i] < data["ema50"][i] and close < data["ema20"][i] and data["closes"][i - 1] >= data["ema20"][i - 1]:
            return "SELL"
    elif strategy_id == "donchian_breakout_v1" and i >= 20:
        prior_high = max(data["highs"][i - 20:i])
        prior_low = min(data["lows"][i - 20:i])
        if close > prior_high:
            return "BUY"
        if close < prior_low:
            return "SELL"
    elif strategy_id == "bollinger_rsi_reversion_v1":
        rsi = data["rsi14"][i]
        if rsi is not None and close < data["bb_lower"][i] and rsi < 30:
            return "BUY"
        if rsi is not None and close > data["bb_upper"][i] and rsi > 70:
            return "SELL"
    return None

def _simulate(
    candles: list[dict[str, Any]], strategy_id: str, symbol: str, timeframe: str,
    spread_price: float, slippage_price: float, commission_price: float,
    start_index: int = 51,
) -> dict[str, Any]:
    data = _indicators(candles)
    trades: list[dict[str, Any]] = []
    next_entry_index = max(51, start_index)
    i = max(51, start_index)
    while i < len(candles) - 1:
        if i < next_entry_index:
            i += 1
            continue
        direction = _direction(strategy_id, i, data)
        atr = data["atr14"][i]
        if direction is None or atr is None or not isfinite(atr) or atr <= 0:
            i += 1
            continue
        sign = 1.0 if direction == "BUY" else -1.0
        entry_raw = float(candles[i + 1]["open"])
        entry = entry_raw + sign * (spread_price / 2.0 + slippage_price)
        risk = 2.0 * atr
        stop = entry - sign * risk
        target = entry + sign * 2.0 * risk
        exit_price = None
        exit_time = None
        outcome = "open"
        exit_index = len(candles) - 1
        for j in range(i + 1, len(candles)):
            high, low = float(candles[j]["high"]), float(candles[j]["low"])
            hit_stop = low <= stop if direction == "BUY" else high >= stop
            hit_target = high >= target if direction == "BUY" else low <= target
            if hit_stop:
                exit_price = stop - sign * (spread_price / 2.0 + slippage_price)
                outcome, exit_time, exit_index = "loss", candles[j].get("time"), j
                break
            if hit_target:
                exit_price = target - sign * (spread_price / 2.0 + slippage_price)
                outcome, exit_time, exit_index = "win", candles[j].get("time"), j
                break
        pnl = ((exit_price - entry) * sign - commission_price) if exit_price is not None else None
        trades.append({
            "strategy_id": strategy_id, "symbol": symbol, "timeframe": timeframe,
            "direction": direction, "signal_time": candles[i].get("time"),
            "entry_time": candles[i + 1].get("time"), "exit_time": exit_time,
            "entry": round(entry, 5), "stop_loss": round(stop, 5),
            "take_profit": round(target, 5), "exit_price": round(exit_price, 5) if exit_price is not None else None,
            "outcome": outcome, "pnl_price": round(pnl, 5) if pnl is not None else None,
            "risk_price": round(risk, 5),
            "r_multiple": round(pnl / risk, 5) if pnl is not None else None,
        })
        next_entry_index = exit_index + 1
        i = next_entry_index

    closed = [t for t in trades if t["outcome"] in {"win", "loss"}]
    r_values = [float(t["r_multiple"]) for t in closed]
    wins = sum(r > 0 for r in r_values)
    gross_win = sum(r for r in r_values if r > 0)
    gross_loss = abs(sum(r for r in r_values if r < 0))
    equity = peak = max_dd = 0.0
    losing_streak = max_losing_streak = 0
    monthly: dict[str, dict[str, float | int]] = {}
    for trade, r in zip(closed, r_values):
        equity += r
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
        if r < 0:
            losing_streak += 1
            max_losing_streak = max(max_losing_streak, losing_streak)
        else:
            losing_streak = 0
        month = str(trade["exit_time"] or "")[:7] or "unknown"
        bucket = monthly.setdefault(month, {"trades": 0, "net_r": 0.0})
        bucket["trades"] += 1
        bucket["net_r"] += r
    metrics = {
        "signals": len(trades), "closed_trades": len(closed),
        "open_trades": len(trades) - len(closed), "wins": wins,
        "losses": len(closed) - wins,
        "win_rate_percent": round(wins / len(closed) * 100, 2) if closed else None,
        "expectancy_r": round(sum(r_values) / len(r_values), 5) if r_values else None,
        "profit_factor": round(gross_win / gross_loss, 5) if gross_loss else ("infinite" if gross_win else None),
        "net_r": round(sum(r_values), 5),
        "max_drawdown_r": round(max_dd, 5),
        "max_consecutive_losses": max_losing_streak,
        "sample_warning": "Fewer than 30 closed trades; statistics are descriptive only." if len(closed) < 30 else None,
    }
    return {
        "strategy_id": strategy_id, "status": "ok", "metrics": metrics,
        "monthly": [{"month": month, "trades": values["trades"], "net_r": round(float(values["net_r"]), 5)}
                    for month, values in sorted(monthly.items())],
        "trades": trades,
    }

def run_xauusd_strategy_research(
    candles: list[dict[str, Any]], timeframe: str = "H1", years_requested: int = 10,
    spread_price: float = 0.0, slippage_price: float = 0.0, commission_price: float = 0.0,
) -> dict[str, Any]:
    """Run predeclared strategies independently on one chronological XAUUSD dataset."""
    if timeframe not in {"H1", "H4"}:
        raise ValueError("Research timeframe must be H1 or H4.")
    costs = (spread_price, slippage_price, commission_price)
    if any(not isfinite(float(v)) or float(v) < 0 for v in costs):
        raise ValueError("Research costs must be finite and non-negative.")
    normalized: list[dict[str, Any]] = []
    previous_time = None
    for candle in candles:
        stamp = candle.get("time")
        if not isinstance(stamp, str):
            raise ValueError("Every candle must have a timestamp.")
        values = [float(candle[k]) for k in ("open", "high", "low", "close")]
        if not all(isfinite(v) for v in values):
            raise ValueError("Candle OHLC must be finite.")
        o, h, l, c = values
        if l <= 0 or h < max(o, c, l) or l > min(o, c, h):
            raise ValueError("Candle OHLC is inconsistent.")
        if previous_time is not None and stamp <= previous_time:
            raise ValueError("Candles must be strictly chronological and unique.")
        previous_time = stamp
        normalized.append(candle)
    if len(normalized) < 100:
        return {
            "status": "insufficient_data", "symbol": "XAUUSD", "timeframe": timeframe,
            "candle_count": len(normalized), "strategies": [],
            "message": "At least 100 valid chronological candles are required.",
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "research_only"},
        }
    reports = [
        _simulate(normalized, spec["id"], "XAUUSD", timeframe,
                  spread_price, slippage_price, commission_price)
        for spec in STRATEGY_SPECS
    ]
    ranked = sorted(
        reports,
        key=lambda item: (
            item["metrics"]["expectancy_r"] is not None,
            item["metrics"]["expectancy_r"] if item["metrics"]["expectancy_r"] is not None else float("-inf"),
        ),
        reverse=True,
    )
    rank_by_id = {item["strategy_id"]: index + 1 for index, item in enumerate(ranked)}
    specs = {item["id"]: item for item in STRATEGY_SPECS}
    for report in reports:
        report["name"] = specs[report["strategy_id"]]["name"]
        report["family"] = specs[report["strategy_id"]]["family"]
        report["rules"] = specs[report["strategy_id"]]["rules"]
        report["status"] = specs[report["strategy_id"]]["status"]
        report["rank_by_in_sample_expectancy"] = rank_by_id[report["strategy_id"]]
    return {
        "status": "ok", "symbol": "XAUUSD", "timeframe": timeframe,
        "years_requested": years_requested, "candle_count": len(normalized),
        "first_candle_time": normalized[0].get("time"),
        "last_candle_time": normalized[-1].get("time"),
        "cost_model": {"spread_price": spread_price, "slippage_price": slippage_price,
                       "commission_price_round_trip": commission_price},
        "entry_model": "signal on completed candle; entry at next candle open with adverse spread/slippage",
        "exit_model": "ATR(14) x 2 stop; fixed 2R target; same-candle stop has priority; open trades excluded from closed-trade metrics",
        "ranking_basis": "in-sample expectancy R only; not a recommendation or proof of edge",
        "strategies": reports,
        "limitations": [
            "The three strategies are explicit research hypotheses, not proven profitable systems.",
            "The Bollinger/RSI v1 has no range-regime filter and is exploratory.",
            "This first version reports full-sample results; chronological out-of-sample and walk-forward validation are separate required gates before any strategy selection.",
            "Costs are user-supplied price-unit assumptions; defaults are zero and must be replaced with measured broker costs.",
            "Broker history coverage and unclassified gaps remain inherited limitations; no bars are synthesized.",
        ],
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_research_only"},
    }



def _public_metrics(report: dict[str, Any]) -> dict[str, Any]:
    """Return only aggregate metrics; never expose individual simulated trades."""
    return dict(report["metrics"])


def _block_bootstrap_summary(report: dict[str, Any], iterations: int = 300,
                            block_size: int = 10) -> dict[str, Any]:
    """Estimate trade-sequence uncertainty with a reproducible moving-block bootstrap.

    This resamples contiguous blocks of closed-trade R values to retain some
    short-range clustering. It is a sensitivity diagnostic, not a forecast or
    a formal confidence interval; longer-range dependence may remain.
    """
    values = [
        float(trade["r_multiple"])
        for trade in report.get("trades", [])
        if trade.get("outcome") in {"win", "loss"} and trade.get("r_multiple") is not None
    ]
    if len(values) < 30:
        return {
            "status": "insufficient_trades",
            "closed_trades": len(values),
            "message": "At least 30 closed trades are required for bootstrap diagnostics.",
        }
    rng = random.Random(20261214)
    sample_size = len(values)
    block = min(max(1, int(block_size)), sample_size)
    net_samples: list[float] = []
    drawdown_samples: list[float] = []
    for _ in range(iterations):
        sample: list[float] = []
        while len(sample) < sample_size:
            start = rng.randrange(sample_size)
            sample.extend(values[(start + offset) % sample_size] for offset in range(block))
        sample = sample[:sample_size]
        equity = peak = max_drawdown = 0.0
        for value in sample:
            equity += value
            peak = max(peak, equity)
            max_drawdown = max(max_drawdown, peak - equity)
        net_samples.append(equity)
        drawdown_samples.append(max_drawdown)
    net_samples.sort()
    drawdown_samples.sort()

    def percentile(samples: list[float], value: float) -> float:
        index = min(len(samples) - 1, max(0, int((len(samples) - 1) * value)))
        return round(samples[index], 5)

    return {
        "status": "ok",
        "method": "moving_block_bootstrap_trade_R",
        "iterations": iterations,
        "block_size_trades": block,
        "closed_trades": sample_size,
        "net_r_percentiles": {
            "p05": percentile(net_samples, 0.05),
            "p50": percentile(net_samples, 0.50),
            "p95": percentile(net_samples, 0.95),
        },
        "max_drawdown_r_percentiles": {
            "p50": percentile(drawdown_samples, 0.50),
            "p95": percentile(drawdown_samples, 0.95),
        },
        "probability_positive_net_percent": round(
            sum(value > 0 for value in net_samples) / iterations * 100.0, 2
        ),
        "warning": (
            "Resampling diagnostic only; not a forecast or formal confidence interval. "
            "Block bootstrap preserves only limited local trade dependence."
        ),
    }


def _validation_gate(metrics: dict[str, Any], positive_folds: int, fold_count: int,
                     costs: tuple[float, float, float]) -> dict[str, Any]:
    """Apply a conservative research gate; never equate a pass with profitability."""
    cost_values = tuple(float(value) for value in costs)
    costs_configured = any(value > 0 for value in cost_values)
    expectancy = metrics.get("expectancy_r")
    profit_factor = metrics.get("profit_factor")
    closed_trades = int(metrics.get("closed_trades") or 0)
    enough_folds = fold_count > 0 and positive_folds >= (fold_count * 4 + 4) // 5
    checks = {
        "minimum_100_closed_oos_trades": closed_trades >= 100,
        "positive_oos_expectancy": isinstance(expectancy, (int, float)) and expectancy > 0,
        "profit_factor_above_1": isinstance(profit_factor, (int, float)) and profit_factor > 1.0,
        "at_least_80_percent_positive_walk_forward_folds": enough_folds,
    }
    passed = all(checks.values())
    if not costs_configured:
        status = "costs_not_configured"
    elif passed:
        status = "provisional_candidate_costs_unverified"
    else:
        status = "not_qualified"
    return {
        "status": status,
        "checks": checks,
        "positive_walk_forward_folds": positive_folds,
        "walk_forward_fold_count": fold_count,
        "cost_assumptions": "nonzero user-supplied values; broker-measured accuracy is not verified" if costs_configured else "zero-cost baseline; cannot qualify a strategy",
        "warning": "Research gate only. A provisional candidate is not proof of future profitability and is not authorization for live trading.",
    }


def run_xauusd_strategy_validation(
    candles: list[dict[str, Any]], timeframe: str = "H1",
    spread_price: float = 0.0, slippage_price: float = 0.0,
    commission_price: float = 0.0, train_fraction: float = 0.70,
    fold_count: int = 5,
) -> dict[str, Any]:
    """Chronological holdout plus expanding-history walk-forward, with fixed rules.

    No parameter fitting occurs in this version. Each test window is evaluated
    only after its start, while prior candles are retained solely for indicator
    warm-up. No future candles are passed to a fold's simulator.
    """
    if timeframe not in {"H1", "H4"}:
        raise ValueError("Research timeframe must be H1 or H4.")
    costs = (spread_price, slippage_price, commission_price)
    if any(not isfinite(float(v)) or float(v) < 0 for v in costs):
        raise ValueError("Research costs must be finite and non-negative.")
    if not isfinite(float(train_fraction)) or not 0.5 <= train_fraction <= 0.85:
        raise ValueError("Train fraction must be between 0.5 and 0.85.")
    if isinstance(fold_count, bool) or not isinstance(fold_count, int) or not 2 <= fold_count <= 8:
        raise ValueError("Fold count must be between 2 and 8.")
    # Reuse the strict timestamp/OHLC validator and reject short histories.
    baseline = run_xauusd_strategy_research(
        candles, timeframe, 1, spread_price, slippage_price, commission_price
    )
    if baseline["status"] != "ok":
        return {
            "status": baseline["status"], "symbol": "XAUUSD", "timeframe": timeframe,
            "candle_count": len(candles), "strategies": [],
            "message": baseline.get("message", "Insufficient chronological history."),
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "research_only"},
        }
    split = int(len(candles) * train_fraction)
    if split < 100 or len(candles) - split < 100:
        return {
            "status": "insufficient_data", "symbol": "XAUUSD", "timeframe": timeframe,
            "candle_count": len(candles), "strategies": [],
            "message": "At least 100 candles are required in both train and holdout windows.",
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "research_only"},
        }

    strategies = []
    for spec in STRATEGY_SPECS:
        strategy_id = spec["id"]
        train = _simulate(candles[:split], strategy_id, "XAUUSD", timeframe,
                          spread_price, slippage_price, commission_price)
        holdout = _simulate(candles, strategy_id, "XAUUSD", timeframe,
                            spread_price, slippage_price, commission_price,
                            start_index=split)
        available = len(candles) - split
        fold_size = available // fold_count
        folds = []
        for fold_index in range(fold_count):
            fold_start = split + fold_index * fold_size
            fold_end = (split + (fold_index + 1) * fold_size
                        if fold_index < fold_count - 1 else len(candles))
            if fold_end - fold_start < 30:
                continue
            # Prefix ends at this fold's end; earlier candles are warm-up only.
            fold_report = _simulate(
                candles[:fold_end], strategy_id, "XAUUSD", timeframe,
                spread_price, slippage_price, commission_price,
                start_index=fold_start,
            )
            folds.append({
                "fold": fold_index + 1,
                "test_start": candles[fold_start].get("time"),
                "test_end": candles[fold_end - 1].get("time"),
                "test_candles": fold_end - fold_start,
                "metrics": _public_metrics(fold_report),
            })
        positive_folds = sum(
            1 for fold in folds if (fold["metrics"]["net_r"] or 0) > 0
        )
        holdout_metrics = _public_metrics(holdout)
        strategies.append({
            "strategy_id": strategy_id,
            "name": spec["name"],
            "family": spec["family"],
            "rules": spec["rules"],
            "train": _public_metrics(train),
            "out_of_sample": holdout_metrics,
            "out_of_sample_bootstrap": _block_bootstrap_summary(holdout),
            "walk_forward_folds": folds,
            "walk_forward_positive_folds": positive_folds,
            "walk_forward_fold_count": len(folds),
            "research_gate": _validation_gate(
                holdout_metrics, positive_folds, len(folds),
                (spread_price, slippage_price, commission_price),
            ),
        })

    return {
        "status": "ok", "symbol": "XAUUSD", "timeframe": timeframe,
        "candle_count": len(candles), "train_fraction": train_fraction,
        "split_time": candles[split].get("time"),
        "train_candles": split, "out_of_sample_candles": len(candles) - split,
        "fold_count_requested": fold_count,
        "cost_model": {"spread_price": spread_price, "slippage_price": slippage_price,
                       "commission_price_round_trip": commission_price},
        "validation_method": "chronological 70/30 holdout plus expanding-history sequential test folds; fixed strategy rules; no parameter optimization",
        "selection_policy": "No automatic strategy selection. Require adequate trade samples, positive out-of-sample expectancy, acceptable drawdown, and stable walk-forward folds after realistic costs.",
        "strategies": strategies,
        "limitations": [
            "A single chronological holdout and fixed-rule walk-forward are validation evidence, not proof of future profitability.",
            "The strategies are not parameter-optimized or trained in this version.",
            "Unclassified historical data gaps remain; no synthetic candles are created.",
            "Zero costs are illustrative only; provide measured broker spread, slippage and commission.",
        ],
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_research_only"},
    }

COST_STRESS_SCENARIOS = (
    {"id": "zero_cost_baseline", "spread_price": 0.0, "slippage_price": 0.0},
    {"id": "low_cost_stress", "spread_price": 0.10, "slippage_price": 0.03},
    {"id": "moderate_cost_stress", "spread_price": 0.20, "slippage_price": 0.05},
    {"id": "high_cost_stress", "spread_price": 0.30, "slippage_price": 0.10},
)


def run_xauusd_strategy_cost_sensitivity(
    candles: list[dict[str, Any]], timeframe: str = "H1",
    commission_price: float = 0.0, train_fraction: float = 0.70,
    fold_count: int = 5,
) -> dict[str, Any]:
    """Compare fixed XAUUSD strategies across explicit illustrative cost stresses.

    Spread/slippage levels are price-unit scenarios, not broker quotes. Commission
    is a separate round-trip price-equivalent input and defaults to zero only
    because broker contract conversion is account-specific.
    """
    if not isfinite(float(commission_price)) or float(commission_price) < 0:
        raise ValueError("Commission must be finite and non-negative.")
    scenario_reports = []
    for scenario in COST_STRESS_SCENARIOS:
        report = run_xauusd_strategy_validation(
            candles, timeframe=timeframe,
            spread_price=scenario["spread_price"],
            slippage_price=scenario["slippage_price"],
            commission_price=commission_price,
            train_fraction=train_fraction, fold_count=fold_count,
        )
        if report.get("status") != "ok":
            return {
                "status": report.get("status", "unavailable"),
                "symbol": "XAUUSD", "timeframe": timeframe,
                "candle_count": len(candles),
                "message": report.get("message", "Insufficient history for cost sensitivity."),
                "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "research_only"},
            }
        scenario_reports.append({
            "scenario_id": scenario["id"],
            "cost_model": {
                "spread_price": scenario["spread_price"],
                "slippage_price": scenario["slippage_price"],
                "commission_price_round_trip": commission_price,
            },
            "strategies": [{
                "strategy_id": strategy["strategy_id"],
                "name": strategy["name"],
                "out_of_sample": strategy["out_of_sample"],
                "out_of_sample_bootstrap": strategy["out_of_sample_bootstrap"],
                "walk_forward_positive_folds": strategy["walk_forward_positive_folds"],
                "walk_forward_fold_count": strategy["walk_forward_fold_count"],
                "research_gate": strategy["research_gate"],
            } for strategy in report["strategies"]],
        })

    by_strategy = []
    for spec in STRATEGY_SPECS:
        rows = []
        for scenario in scenario_reports:
            result = next(item for item in scenario["strategies"] if item["strategy_id"] == spec["id"])
            rows.append({
                "scenario_id": scenario["scenario_id"],
                "cost_model": scenario["cost_model"],
                "out_of_sample": result["out_of_sample"],
                "out_of_sample_bootstrap": result["out_of_sample_bootstrap"],
                "walk_forward_positive_folds": result["walk_forward_positive_folds"],
                "walk_forward_fold_count": result["walk_forward_fold_count"],
                "research_gate_status": result["research_gate"]["status"],
            })
        by_strategy.append({
            "strategy_id": spec["id"], "name": spec["name"],
            "family": spec["family"], "scenarios": rows,
        })

    return {
        "status": "ok", "symbol": "XAUUSD", "timeframe": timeframe,
        "candle_count": len(candles),
        "scenario_count": len(scenario_reports),
        "scenarios": scenario_reports,
        "strategy_sensitivity": by_strategy,
        "scenario_note": (
            "Spread and slippage are illustrative price-unit stress assumptions, "
            "not measured broker costs or estimates. Commission is a separate "
            "round-trip price-equivalent input; zero means commission is not modeled. "
            "Replace all assumptions with broker-measured values before judging an edge."
        ),
        "selection_policy": "No automatic strategy selection; compare out-of-sample expectancy, profit factor, drawdown and walk-forward stability across all cost scenarios.",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "historical_research_only"},
    }
