from app.phase3_analysis import (
    build_phase3_analysis,
    build_strategy_confluence,
    classify_market_regime,
    detect_false_signal_risk,
    recognize_historical_patterns,
)


def _candles(count=100, direction=1):
    rows = []
    price = 2300.0
    for index in range(count):
        move = direction * (0.5 if index % 5 else 0.2)
        next_price = price + move
        rows.append({
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": price, "high": max(price, next_price) + 0.15,
            "low": min(price, next_price) - 0.15, "close": next_price,
        })
        price = next_price
    return rows


def test_market_regime_returns_descriptive_classification():
    result = classify_market_regime(_candles(), {"trend_strength": {"label": "strong"},
                                                 "volatility_regime": {"label": "normal"}})
    assert result["status"] == "ok"
    assert result["regime"].endswith("_normal_volatility")
    assert result["basis"].startswith("30 completed candles")


def test_confluence_score_uses_votes_and_is_bounded():
    signal = {
        "direction": "BUY",
        "indicators": {"ema_9": 10, "ema_21": 9, "rsi_14": 57},
        "market_structure": {"trend": "bullish", "high_structure": "HH", "low_structure": "HL"},
        "multi_timeframe": {"higher_timeframe_bias": "bullish", "lower_timeframe_bias": "bullish",
                            "alignment": "aligned"},
        "support_resistance_liquidity": {"liquidity_sweep": {"type": "sell_side"}},
        "order_blocks_fvg": {"bullish_order_blocks": [{"fresh": True}], "bearish_order_blocks": [],
                             "bullish_fvgs": [], "bearish_fvgs": []},
        "premium_discount": {"zone": "discount"},
        "strategy_context": {"trend_strength": {"label": "strong"}},
    }
    result = build_strategy_confluence(signal)
    assert result["quality_score"] == 100
    assert result["quality_label"] == "high"
    assert len(result["strategy_votes"]) == 7


def test_historical_pattern_recognition_is_sample_gated():
    result = recognize_historical_patterns(_candles(100))
    assert result["status"] == "ok"
    assert result["minimum_matches"] == 5
    assert "descriptive" in result["sample_warning"] or result["matches"] < 5


def test_false_signal_detection_flags_timeframe_conflict():
    signal = {"direction": "BUY", "multi_timeframe": {"alignment": "conflict"},
              "strategy_context": {"news_risk": {"status": "ok", "risk": "low"}}}
    confluence = {"opposing_weight": 0, "quality_score": 70}
    result = detect_false_signal_risk(signal, confluence, {"volatility": "normal"})
    assert result["risk_score"] == 25
    assert result["flags"][0]["code"] == "timeframe_conflict"


def test_phase3_report_always_explains_and_never_enables_execution():
    signal = {"direction": "WAIT", "strategy_context": {}}
    result = build_phase3_analysis(signal, _candles(), [])
    assert result["status"] == "ok"
    assert result["signal_explanation"]["headline"].startswith("WAIT:")
    assert result["broker_execution"]["orders_enabled"] is False
    assert result["mode"] == "shadow_only_no_signal_override"


def test_false_signal_detection_flags_unknown_news_and_weak_confluence():
    signal = {
        "direction": "BUY",
        "strategy_context": {"news_risk": {"status": "unknown", "risk": "unknown"}},
    }
    result = detect_false_signal_risk(
        signal, {"opposing_weight": 0, "quality_score": 35},
        {"volatility": "normal", "trend_state": "trending"},
    )
    codes = {item["code"] for item in result["flags"]}
    assert "news_context_unknown" in codes
    assert "weak_weighted_confluence" in codes


def test_historical_analogues_report_directional_favorable_share():
    result = recognize_historical_patterns(_candles(100, direction=1), direction="BUY")
    assert result["direction"] == "BUY"
    assert result["favorable_matches"] == result["matches"]
    assert result["favorable_share_percent"] == 100.0
