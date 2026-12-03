from app.strategy_context import analyze_strategy_context


def _candles(count=100, direction=1):
    rows = []
    close = 2300.0
    for index in range(count):
        previous = close
        close += direction * 0.35
        rows.append({
            "time": f"2026-12-02T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": previous,
            "high": max(previous, close) + 0.1,
            "low": min(previous, close) - 0.1,
            "close": close,
        })
    return rows


def test_strategy_context_returns_adx_atr_session_and_explicit_news_unavailable(monkeypatch):
    # Keep this strategy-context unit test deterministic; provider freshness and
    # network behavior are covered by the news-calendar tests.
    from app import strategy_context

    monkeypatch.setattr(
        strategy_context,
        "assess_news_risk",
        lambda _timestamp: {"status": "unavailable", "risk": "unknown"},
    )
    candles = _candles()
    result = analyze_strategy_context(candles, "2026-12-02T14:30:00+00:00")

    assert result["trend_strength"]["status"] == "ok"
    assert result["trend_strength"]["adx_14"] is not None
    assert result["volatility_regime"]["status"] == "ok"
    assert result["volatility_regime"]["atr_14"] > 0
    assert result["session"]["session"] == "New York"
    assert result["news_risk"]["status"] == "unavailable"
    assert result["mode"] == "context_only_no_signal_override"


def test_strategy_context_marks_insufficient_history():
    result = analyze_strategy_context(_candles(20), "2026-12-02T08:00:00+00:00")

    assert result["status"] == "insufficient_data"
    assert result["trend_strength"]["adx_14"] is None
    assert result["volatility_regime"]["label"] == "unknown"
    assert result["session"]["session"] == "London"


def test_strategy_context_rejects_naive_timestamp_for_session():
    result = analyze_strategy_context(_candles(), "2026-12-02T14:30:00")

    assert result["session"]["status"] == "unavailable"
    assert result["session"]["session"] == "unknown"


def test_strategy_context_identifies_utc_session_boundaries():
    cases = [
        ("2026-12-02T03:00:00+00:00", "Asia"),
        ("2026-12-02T09:00:00+00:00", "London"),
        ("2026-12-02T15:00:00+00:00", "New York"),
        ("2026-12-02T22:00:00+00:00", "Rollover"),
    ]
    for timestamp, expected in cases:
        result = analyze_strategy_context(_candles(), timestamp)
        assert result["session"]["session"] == expected
