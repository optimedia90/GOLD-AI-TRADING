from app.advanced_strategy import assess_session_strategy, analyze_advanced_strategy


def _candles(count=100):
    rows = []
    close = 2300.0
    for index in range(count):
        previous = close
        close += 0.2 if index % 2 == 0 else -0.1
        rows.append({
            "time": f"2026-12-02T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": previous, "high": max(previous, close) + 0.5,
            "low": min(previous, close) - 0.5, "close": close,
        })
    return rows


def test_session_strategy_is_daylight_saving_aware():
    london_winter = assess_session_strategy("2026-01-15T09:00:00+00:00")
    london_summer = assess_session_strategy("2026-07-15T08:00:00+00:00")
    assert london_winter["status"] == "ok"
    assert "London" in london_winter["active_sessions"]
    assert "London" in london_summer["active_sessions"]
    assert london_winter["timezone_policy"].endswith("daylight-saving aware")


def test_session_strategy_marks_rollover_as_no_trade():
    result = assess_session_strategy("2026-12-02T22:30:00+00:00")
    assert result["session"] == "Rollover / off-session"
    assert result["strategy"] == "no_trade"
    assert result["trade_window"] is False


def test_session_strategy_rejects_naive_timestamp():
    result = assess_session_strategy("2026-12-02T12:00:00")
    assert result["status"] == "unavailable"


def test_advanced_strategy_exposes_all_phase_two_components(monkeypatch):
    monkeypatch.delenv("ECONOMIC_CALENDAR_JSON", raising=False)
    monkeypatch.setattr("app.advanced_strategy.assess_news_risk", lambda _: {
        "status": "unavailable", "risk": "unknown", "source": "test",
        "reason": "No test calendar configured.",
    })
    candles = _candles()
    result = analyze_advanced_strategy(candles, {}, candles[-1]["time"])
    components = result["components"]
    assert result["status"] == "ok"
    assert "market_structure" in components
    assert "choch_validation" in components
    assert "liquidity" in components
    assert "order_blocks_fvg" in components
    assert "premium_discount" in components
    assert "multi_timeframe" in components
    assert "confluence" in components
    assert "session_strategy" in components
    assert result["mode"] == "shadow_only_no_signal_override"
    assert result["broker_execution"]["orders_enabled"] is False


def test_advanced_strategy_does_not_claim_news_clearance_without_feed(monkeypatch):
    monkeypatch.delenv("ECONOMIC_CALENDAR_JSON", raising=False)
    monkeypatch.setattr("app.advanced_strategy.assess_news_risk", lambda _: {
        "status": "unavailable", "risk": "unknown", "source": "test",
        "reason": "No test calendar configured.",
    })
    candles = _candles()
    result = analyze_advanced_strategy(candles, {}, candles[-1]["time"])
    assert result["readiness"]["status"] == "blocked"
    assert result["readiness"]["decision"] == "WAIT"
    assert any("News feed is unavailable" in item for item in result["readiness"]["blockers"])


def test_advanced_strategy_requires_minimum_history():
    result = analyze_advanced_strategy(_candles(20))
    assert result["status"] == "insufficient_data"
