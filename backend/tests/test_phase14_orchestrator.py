import time

from app import phase14_orchestrator as orch


def context(direction="BUY"):
    signal = {
        "direction": direction, "entry": 2000.0, "stop_loss": 1995.0,
        "take_profits": [2005.0, 2010.0],
        "indicators": {"ema_9": 2002.0, "ema_21": 2000.0, "rsi_14": 58.0},
        "market_structure": {"trend": "bullish", "bos": "confirmed", "choch": None},
        "multi_timeframe": {"alignment": "aligned", "higher_timeframe_bias": "bullish", "lower_timeframe_bias": "bullish"},
        "support_resistance_liquidity": {"liquidity_sweep": {"type": "sell_side"}},
        "order_blocks_fvg": {"bullish_order_blocks": [{"fresh": True}], "bearish_order_blocks": [],
                              "bullish_fvgs": [], "bearish_fvgs": []},
        "premium_discount": {"zone": "discount"},
        "strategy_context": {"trend_strength": {"label": "strong"}, "volatility_regime": {"label": "normal"},
                             "news_risk": {"status": "ok", "risk": "low"}},
    }
    return {
        "symbol": "XAUUSD", "timeframe": "M15", "signal": signal,
        "confluence": {"quality_score": 85, "strategy_votes": []},
        "phase3": {"false_signal_detection": {"status": "ok", "risk_label": "low", "flags": []}},
        "risk_context": {"status": "ok", "position_sizing": {"status": "ok", "lots": 0.01},
                         "limits": {"status": "within_limits"}, "warnings": []},
        "portfolio_context": {"positions": [], "gross_lots": 0.0, "warnings": []},
        "session_context": {"session": "London"},
    }


def test_phase14_registry_contains_all_13_independent_analytical_bots():
    result = orch.orchestration_health()
    assert result["status"] == "ok"
    assert len(result["bots"]) == 13
    assert {item["bot_id"] for item in result["bots"]} == set(orch.BOT_NAMES)
    assert result["error_isolation"] is True


def test_phase14_directional_decision_needs_weighted_consensus_and_risk_clearance(monkeypatch, tmp_path):
    monkeypatch.setattr(orch, "_audit_path", lambda: tmp_path / "audit.db")
    result = orch.run_orchestration(context(), timeout_seconds=1.0)
    assert result["decision"] == "BUY", {"bots": [(x["bot_id"], x["status"], x["vote"], x["warnings"]) for x in result["bots"]], "audit": result["audit"], "warnings": result["warnings"]}
    assert result["audit"]["baseline_direction"] == "BUY"
    assert len(result["bots"]) == 13
    assert result["broker_execution"]["orders_enabled"] is False
    assert len(orch.list_orchestration_audit(10)) == 1


def test_phase14_baseline_wait_cannot_be_upgraded(monkeypatch, tmp_path):
    monkeypatch.setattr(orch, "_audit_path", lambda: tmp_path / "audit.db")
    result = orch.run_orchestration(context("WAIT"))
    assert result["decision"] == "WAIT"
    assert any("Baseline signal is WAIT" in warning for warning in result["warnings"])


def test_phase14_unknown_risk_vetoes_directional_approval(monkeypatch, tmp_path):
    monkeypatch.setattr(orch, "_audit_path", lambda: tmp_path / "audit.db")
    payload = context()
    payload["risk_context"] = {"status": "unknown", "position_sizing": None,
                               "limits": {"status": "caution"}, "warnings": ["No live sizing"]}
    result = orch.run_orchestration(payload)
    assert result["decision"] == "WAIT"
    risk = next(item for item in result["bots"] if item["bot_id"] == "risk")
    assert risk["status"] == "blocked"


def test_phase14_timeout_isolated_and_audited(monkeypatch, tmp_path):
    monkeypatch.setattr(orch, "_audit_path", lambda: tmp_path / "audit.db")
    original = orch._BOTS["trend"]
    def slow(_):
        time.sleep(0.2)
        return original(context())
    monkeypatch.setitem(orch._BOTS, "trend", slow)
    result = orch.run_orchestration(context(), timeout_seconds=0.05)
    trend = next(item for item in result["bots"] if item["bot_id"] == "trend")
    assert trend["status"] == "timeout"
    assert result["decision"] == "WAIT"
    assert len(orch.list_orchestration_audit(10)) == 1
