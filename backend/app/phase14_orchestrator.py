"""Phase 14 multi-bot analysis orchestration.

All bots are deterministic, read-only analytical workers. Results are isolated,
time-bounded, normalized and audited. This module cannot place broker orders.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


BOT_WEIGHTS = {
    "trend": 1.0, "structure": 1.25, "liquidity": 0.8, "ob_fvg": 0.8,
    "indicator": 0.75, "mtf": 1.25, "volatility": 0.65, "session": 0.45,
    "news": 1.0, "entry_exit": 0.9, "risk": 1.4, "validation": 1.5,
    "portfolio": 0.9,
}
BOT_NAMES = {
    "trend": "Trend Bot", "structure": "Structure Bot", "liquidity": "Liquidity Bot",
    "ob_fvg": "OB/FVG Bot", "indicator": "Indicator Bot", "mtf": "MTF Bot",
    "volatility": "Volatility Bot", "session": "Session Bot", "news": "News Bot",
    "entry_exit": "Entry/Exit Bot", "risk": "Risk Bot", "validation": "Validation Bot",
    "portfolio": "Portfolio Bot",
}
_audit_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _vote(value: Any) -> str:
    return value if value in {"BUY", "SELL", "WAIT"} else "WAIT"


def _bot_result(bot_id: str, vote: str = "WAIT", confidence: int = 0,
                evidence: list[str] | None = None, warnings: list[str] | None = None,
                status: str = "ok", details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "bot_id": bot_id, "bot_name": BOT_NAMES[bot_id], "status": status,
        "vote": _vote(vote), "confidence": max(0, min(100, int(confidence))),
        "weight": BOT_WEIGHTS[bot_id], "evidence": [str(x.get("reason", x)) if isinstance(x, dict) else str(x) for x in (evidence or [])[:12]],
        "warnings": [str(x.get("reason", x)) if isinstance(x, dict) else str(x) for x in (warnings or [])[:12]], "details": details or {},
        "broker_execution": {"enabled": False, "orders_enabled": False},
    }


def _trend(c: dict[str, Any]) -> dict[str, Any]:
    indicators = _dict(c.get("indicators")); context = _dict(c.get("strategy_context"))
    strength = _dict(context.get("trend_strength"))
    a, b = indicators.get("ema_9"), indicators.get("ema_21")
    direction = "BUY" if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a > b else "SELL" if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a < b else "WAIT"
    label = strength.get("label", "unknown")
    conf = 75 if label == "strong" else 55 if label == "moderate" else 35
    if direction == "WAIT": conf = 0
    return _bot_result("trend", direction, conf, [f"EMA9={a}; EMA21={b}", f"ADX strength={label}"],
                       ["Trend strength unavailable or weak"] if label in {"unknown", "weak"} else [],
                       "ok" if direction != "WAIT" else "insufficient_data")


def _structure(c: dict[str, Any]) -> dict[str, Any]:
    s = _dict(c.get("market_structure")); trend = s.get("trend")
    vote = "BUY" if trend == "bullish" else "SELL" if trend == "bearish" else "WAIT"
    return _bot_result("structure", vote, 75 if vote != "WAIT" else 0,
                       [f"Structure trend={trend}", f"BOS={s.get('bos', 'unknown')}", f"CHoCH={s.get('choch', 'unknown')}"],
                       [] if vote != "WAIT" else ["No confirmed directional structure"],
                       "ok" if vote != "WAIT" else "insufficient_data", s)


def _liquidity(c: dict[str, Any]) -> dict[str, Any]:
    item = _dict(_dict(c.get("support_resistance_liquidity")).get("liquidity_sweep"))
    kind = item.get("type")
    vote = "BUY" if kind == "sell_side" else "SELL" if kind == "buy_side" else "WAIT"
    return _bot_result("liquidity", vote, 70 if vote != "WAIT" else 0,
                       [f"Liquidity sweep={kind or 'not observed'}"],
                       [] if vote != "WAIT" else ["No confirmed liquidity sweep"], "ok" if vote != "WAIT" else "insufficient_data", item)


def _ob_fvg(c: dict[str, Any]) -> dict[str, Any]:
    zones = _dict(c.get("order_blocks_fvg"))
    def active(keys: tuple[str, ...]) -> int:
        return sum(1 for key in keys for z in zones.get(key, []) if isinstance(z, dict) and not z.get("mitigated") and not z.get("invalidated"))
    bull = active(("bullish_order_blocks", "bullish_fvgs")); bear = active(("bearish_order_blocks", "bearish_fvgs"))
    vote = "BUY" if bull > 0 and bear == 0 else "SELL" if bear > 0 and bull == 0 else "WAIT"
    return _bot_result("ob_fvg", vote, 65 if vote != "WAIT" else 0,
                       [f"Active bullish zones={bull}", f"Active bearish zones={bear}"],
                       ["Zone evidence is mixed or unavailable"] if vote == "WAIT" else [],
                       "ok" if vote != "WAIT" else "insufficient_data", {"bullish": bull, "bearish": bear})


def _indicator(c: dict[str, Any]) -> dict[str, Any]:
    i = _dict(c.get("indicators")); rsi = i.get("rsi_14"); a, b = i.get("ema_9"), i.get("ema_21")
    vote = "BUY" if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a > b and isinstance(rsi, (int, float)) and 50 <= rsi <= 68 else "SELL" if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a < b and isinstance(rsi, (int, float)) and 32 <= rsi < 50 else "WAIT"
    return _bot_result("indicator", vote, 65 if vote != "WAIT" else 0,
                       [f"EMA9={a}; EMA21={b}", f"RSI14={rsi}"],
                       ["EMA/RSI confirmation incomplete"] if vote == "WAIT" else [],
                       "ok" if vote != "WAIT" else "insufficient_data")


def _mtf(c: dict[str, Any]) -> dict[str, Any]:
    m = _dict(c.get("multi_timeframe")); align = m.get("alignment")
    h, l = m.get("higher_timeframe_bias"), m.get("lower_timeframe_bias")
    vote = "BUY" if align == "aligned" and h == "bullish" and l == "bullish" else "SELL" if align == "aligned" and h == "bearish" and l == "bearish" else "WAIT"
    return _bot_result("mtf", vote, 80 if vote != "WAIT" else 0,
                       [f"Alignment={align}", f"Higher={h}; lower={l}"],
                       [] if vote != "WAIT" else ["Multi-timeframe confirmation absent or conflicting"],
                       "ok" if vote != "WAIT" else "insufficient_data", m)


def _volatility(c: dict[str, Any]) -> dict[str, Any]:
    v = _dict(_dict(c.get("strategy_context")).get("volatility_regime")); label = v.get("label", "unknown")
    warnings = ["High volatility: reduce confidence and review stop distance"] if label == "high" else []
    return _bot_result("volatility", "WAIT", 0, [f"ATR volatility regime={label}"], warnings,
                       "ok" if label != "unknown" else "insufficient_data", v)


def _session(c: dict[str, Any]) -> dict[str, Any]:
    s = _dict(c.get("session_context")) or _dict(_dict(c.get("strategy_context")).get("session_context"))
    label = s.get("session", s.get("active_session", "unknown"))
    return _bot_result("session", "WAIT", 0, [f"Session context={label}"],
                       ["Session context is contextual, not a directional trigger"] if label == "unknown" else [],
                       "ok" if label != "unknown" else "insufficient_data", s)


def _news(c: dict[str, Any]) -> dict[str, Any]:
    n = _dict(_dict(c.get("strategy_context")).get("news_risk")) or _dict(c.get("news_risk"))
    risk, status = n.get("risk", "unknown"), n.get("status", "unknown")
    warning = []
    if status != "ok" or risk == "unknown": warning.append("News feed unavailable, stale or unknown; no clearance assumed")
    elif risk in {"high", "elevated"}: warning.append("High macro-event risk window")
    return _bot_result("news", "WAIT", 0, [f"News risk={risk}; feed status={status}"], warning,
                       "ok" if status == "ok" else "degraded", n)


def _entry_exit(c: dict[str, Any]) -> dict[str, Any]:
    s = _dict(c.get("signal")); direction = _vote(s.get("direction"))
    entry, stop, targets = s.get("entry"), s.get("stop_loss"), s.get("take_profits") or []
    valid = direction in {"BUY", "SELL"} and isinstance(entry, (int, float)) and isinstance(stop, (int, float)) and bool(targets)
    if valid: valid = stop < entry if direction == "BUY" else stop > entry
    return _bot_result("entry_exit", direction if valid else "WAIT", 70 if valid else 0,
                       [f"Entry={entry}; SL={stop}; targets={len(targets)}"],
                       [] if valid else ["Entry/SL/TP plan incomplete or stop is on the wrong side"],
                       "ok" if valid else "insufficient_data")


def _risk(c: dict[str, Any]) -> dict[str, Any]:
    r = _dict(c.get('risk_context')); sizing = _dict(r.get('position_sizing'))
    limits = _dict(r.get('limits')); warnings = list(r.get('warnings') or [])
    guardrail = limits.get('status', 'unknown')
    sizing_ok = sizing.get('status') == 'ok'
    breached = guardrail == 'breached' or r.get('status') == 'breached'
    unknown = r.get('status') != 'ok' or not sizing_ok or guardrail in {'unknown', 'unavailable'}
    if unknown: warnings.append('Broker-aware position sizing or risk-limit measurements are incomplete; directional approval withheld')
    if breached: warnings.append('One or more measured broker risk limits are breached')
    status = 'blocked' if breached or unknown else 'ok'
    evidence = [f"Risk snapshot={r.get('status', 'unknown')}", f"Position sizing={sizing.get('status', 'unavailable')}", f"Risk limits={guardrail}"]
    return _bot_result('risk', 'WAIT', 0, evidence, warnings, status, r)


def _validation(c: dict[str, Any]) -> dict[str, Any]:
    s = _dict(c.get("signal")); confluence = _dict(c.get("confluence")); direction = _vote(s.get("direction"))
    score = confluence.get("quality_score")
    phase3 = _dict(c.get("phase3"))
    flags = phase3.get("false_signal_detection") or phase3.get("false_signal_diagnostics") or {}
    critical = (bool(flags.get("critical_flags")) or flags.get("status") == "blocked"
                or (flags.get("risk_label") == "high" and direction in {"BUY", "SELL"}))
    if direction not in {"BUY", "SELL"} or critical: vote = "WAIT"
    elif isinstance(score, (int, float)) and score >= 60: vote = direction
    else: vote = "WAIT"
    warnings = list(flags.get("flags") or [])
    if not isinstance(score, (int, float)) or score < 60: warnings.append("Confluence score below 60 or unavailable")
    return _bot_result("validation", vote, int(score or 0) if vote != "WAIT" else 0,
                       [f"Baseline signal={direction}", f"Confluence score={score}"],
                       warnings, "blocked" if critical else "ok" if vote != "WAIT" else "degraded", flags)


def _portfolio(c: dict[str, Any]) -> dict[str, Any]:
    p = _dict(c.get("portfolio_context")); positions = p.get("positions")
    if positions is None: return _bot_result("portfolio", "WAIT", 0, ["Open positions unavailable"],
                                             ["Portfolio exposure cannot be cleared"], "degraded")
    performance = _dict(p.get("performance"))
    return _bot_result("portfolio", "WAIT", 0,
                       [f"Open positions={len(positions)}", f"Gross lots={p.get('gross_lots', 'unknown')}",
                        f"Recorded closed signals={performance.get('closed_trades', 'unknown')}"],
                       list(p.get("warnings") or []), "ok",
                       {"open_positions": len(positions), "gross_lots": p.get("gross_lots"),
                        "performance": performance})


_BOTS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "trend": _trend, "structure": _structure, "liquidity": _liquidity,
    "ob_fvg": _ob_fvg, "indicator": _indicator, "mtf": _mtf,
    "volatility": _volatility, "session": _session, "news": _news,
    "entry_exit": _entry_exit, "risk": _risk, "validation": _validation,
    "portfolio": _portfolio,
}


def _audit_path() -> Path:
    raw = os.getenv("SIGNAL_DB_PATH", "data/signals.db")
    path = Path(raw)
    if not path.is_absolute(): path = Path(__file__).resolve().parents[1] / path
    return path


def _write_audit(record: dict[str, Any]) -> None:
    path = _audit_path(); path.parent.mkdir(parents=True, exist_ok=True)
    with _audit_lock, sqlite3.connect(path, timeout=10) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS orchestration_audit (
            run_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, symbol TEXT NOT NULL,
            timeframe TEXT NOT NULL, input_digest TEXT NOT NULL, decision TEXT NOT NULL,
            confidence REAL NOT NULL, bots_json TEXT NOT NULL, conflicts_json TEXT NOT NULL,
            audit_json TEXT NOT NULL)""")
        db.execute("""INSERT INTO orchestration_audit
            (run_id,created_at,symbol,timeframe,input_digest,decision,confidence,bots_json,conflicts_json,audit_json)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (record["run_id"], record["created_at"], record["symbol"], record["timeframe"],
             record["input_digest"], record["decision"], record["confidence"],
             json.dumps(record["bots"], separators=(",", ":"), default=str),
             json.dumps(record["conflicts"], separators=(",", ":"), default=str),
             json.dumps(record["audit"], separators=(",", ":"), default=str)))


def run_orchestration(context: dict[str, Any], *, timeout_seconds: float = 1.5,
                      minimum_directional_bots: int = 4) -> dict[str, Any]:
    """Run each analytical worker independently and aggregate only valid evidence."""
    run_id = str(uuid.uuid4()); started = time.perf_counter()
    symbol = str(context.get("symbol", "XAUUSD")); timeframe = str(context.get("timeframe", "M15"))
    payload = dict(context)
    payload.setdefault("signal", {})
    signal_snapshot = _dict(payload.get("signal"))
    # Standardize the common worker envelope from the same baseline signal snapshot.
    for field in ("indicators", "strategy_context", "market_structure", "multi_timeframe",
                  "support_resistance_liquidity", "order_blocks_fvg", "premium_discount"):
        payload.setdefault(field, signal_snapshot.get(field, {}))
    input_digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    executor = ThreadPoolExecutor(max_workers=len(_BOTS), thread_name_prefix="gold-bot")
    futures = {name: executor.submit(fn, payload) for name, fn in _BOTS.items()}
    results = []
    for name, future in futures.items():
        bot_started = time.perf_counter()
        try:
            item = future.result(timeout=max(0.05, min(float(timeout_seconds), 10.0)))
            item["duration_ms"] = round((time.perf_counter() - bot_started) * 1000, 2)
        except FutureTimeout:
            future.cancel()
            item = _bot_result(name, status="timeout", warnings=["Bot exceeded its execution deadline"])
            item["duration_ms"] = round(max(0.05, timeout_seconds) * 1000, 2)
        except Exception as exc:
            item = _bot_result(name, status="error", warnings=[f"Isolated worker error: {type(exc).__name__}"])
            item["duration_ms"] = round((time.perf_counter() - bot_started) * 1000, 2)
        results.append(item)
    executor.shutdown(wait=False, cancel_futures=True)

    signal = _dict(payload.get("signal")); baseline = _vote(signal.get("direction"))
    weighted = {"BUY": 0.0, "SELL": 0.0}; eligible = []
    vetoes = []
    for item in results:
        if item["bot_id"] in {"risk", "validation"} and item["status"] == "blocked":
            vetoes.extend(item["warnings"] or [f"{item['bot_name']} veto"])
        if item["status"] not in {"ok", "degraded"}: continue
        if item["vote"] in weighted and item["confidence"] >= 50:
            contribution = item["weight"] * item["confidence"] / 100
            weighted[item["vote"]] += contribution
            eligible.append(item["bot_id"])
    total = weighted["BUY"] + weighted["SELL"]
    buy_share = weighted["BUY"] / total if total else 0.0
    sell_share = weighted["SELL"] / total if total else 0.0
    conflicts = [{"bot_id": item["bot_id"], "vote": item["vote"], "weight": item["weight"],
                  "evidence": item["evidence"]} for item in results if item["vote"] in {"BUY", "SELL"}]
    margin = abs(buy_share - sell_share)
    winner = "BUY" if weighted["BUY"] > weighted["SELL"] else "SELL" if weighted["SELL"] > weighted["BUY"] else "WAIT"
    if vetoes or baseline == "WAIT" or len(eligible) < minimum_directional_bots or total <= 0 or max(buy_share, sell_share) < 0.60 or margin < 0.15:
        decision = "WAIT"
    else:
        decision = winner
    confidence = round(max(buy_share, sell_share) * 100, 2) if total else 0.0
    warnings = sorted({warning for item in results for warning in item["warnings"]})
    if baseline == "WAIT": warnings.append("Baseline signal is WAIT; orchestration cannot upgrade it.")
    if vetoes: warnings.append("Risk/validation veto: directional decision suppressed.")
    if len(eligible) < minimum_directional_bots: warnings.append("Insufficient independent directional bot evidence.")
    record = {
        "run_id": run_id, "created_at": _now(), "symbol": symbol, "timeframe": timeframe,
        "input_digest": input_digest, "decision": decision, "confidence": confidence,
        "bots": results, "conflicts": conflicts,
        "audit": {"baseline_direction": baseline, "weighted_votes": weighted,
                  "eligible_directional_bots": eligible, "vetoes": vetoes,
                  "minimum_directional_bots": minimum_directional_bots,
                  "decision_threshold": 0.60, "minimum_vote_margin": 0.15,
                  "timeout_seconds": timeout_seconds,
                  "total_duration_ms": round((time.perf_counter() - started) * 1000, 2),
                  "policy": "Conservative advisory aggregation; baseline WAIT and risk/validation veto cannot be overridden.",
                  "broker_execution": {"enabled": False, "orders_enabled": False}},
    }
    try: _write_audit(record)
    except Exception as exc: record["audit"]["persistence_warning"] = type(exc).__name__
    return {"status": "ok", **record, "warnings": warnings,
            "bot_health": [{"bot_id": item["bot_id"], "status": item["status"],
                            "duration_ms": item["duration_ms"]} for item in results],
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"}}


def orchestration_health() -> dict[str, Any]:
    return {"status": "ok", "bots": [{"bot_id": key, "name": BOT_NAMES[key],
            "weight": BOT_WEIGHTS[key], "worker": "independent", "enabled": True}
            for key in _BOTS], "timeout_seconds_default": 1.5,
            "error_isolation": True, "broker_execution": {"enabled": False, "orders_enabled": False}}


def list_orchestration_audit(limit: int = 50) -> list[dict[str, Any]]:
    path = _audit_path()
    if not path.exists(): return []
    with sqlite3.connect(path, timeout=10) as db:
        db.row_factory = sqlite3.Row
        try:
            rows = db.execute("SELECT * FROM orchestration_audit ORDER BY created_at DESC LIMIT ?", (max(1, min(int(limit), 200)),)).fetchall()
        except sqlite3.OperationalError:
            return []
    return [{"run_id": row["run_id"], "created_at": row["created_at"], "symbol": row["symbol"],
             "timeframe": row["timeframe"], "input_digest": row["input_digest"],
             "decision": row["decision"], "confidence": row["confidence"],
             "bots": json.loads(row["bots_json"]), "conflicts": json.loads(row["conflicts_json"]),
             "audit": json.loads(row["audit_json"])} for row in rows]
