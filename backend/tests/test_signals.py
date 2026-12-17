from app.signals import generate_signal


def _candles(count=80):
    candles = []
    close = 2300.0
    for index in range(count):
        close += 0.20 if index % 2 == 0 else -0.15
        candles.append({
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": close - 0.02,
            "high": close + 0.35,
            "low": close - 0.35,
            "close": close,
            "tick_volume": 100,
            "spread": 15,
            "real_volume": 0,
        })
    return candles


def test_signal_requires_indicator_warmup():
    result = generate_signal(_candles(20))

    assert result["status"] == "insufficient_data"
    assert result["direction"] == "WAIT"
    assert result["entry"] is None


def test_signal_output_never_claims_ai_prediction_or_trade_execution():
    result = generate_signal(_candles())

    assert result["direction"] in {"BUY", "SELL", "WAIT"}
    assert result["is_ai_prediction"] is False
    assert result["is_trade_recommendation"] is False
    assert "indicators" in result


def _structure_candles(high_points, low_points, last_close=100.0):
    candles = []
    for index in range(16):
        close = last_close if index == 15 else 100.0
        candles.append({
            "time": f"2026-12-01T00:{index:02d}:00+00:00",
            "open": close,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
        })
    for index, price in high_points.items():
        candles[index]["high"] = price
    for index, price in low_points.items():
        candles[index]["low"] = price
    candles[-1]["high"] = max(candles[-1]["high"], last_close)
    candles[-1]["low"] = min(candles[-1]["low"], last_close)
    return candles


def test_market_structure_detects_higher_highs_and_higher_lows():
    from app.signals import detect_market_structure

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
    )

    result = detect_market_structure(candles)

    assert result["status"] == "ok"
    assert result["high_structure"] == "HH"
    assert result["low_structure"] == "HL"
    assert result["trend"] == "bullish"


def test_market_structure_detects_lower_highs_and_lower_lows():
    from app.signals import detect_market_structure

    candles = _structure_candles(
        {3: 107.0, 7: 106.0, 11: 105.0},
        {5: 97.0, 9: 96.0, 13: 95.0},
    )

    result = detect_market_structure(candles)

    assert result["high_structure"] == "LH"
    assert result["low_structure"] == "LL"
    assert result["trend"] == "bearish"


def test_market_structure_flags_bullish_break_of_structure():
    from app.signals import detect_market_structure

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
        last_close=108.0,
    )

    result = detect_market_structure(candles)

    assert result["bos"] == {"direction": "bullish", "level": 107.0}


def test_bos_validation_marks_single_close_as_weak():
    from app.signals import detect_market_structure

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
        last_close=108.0,
    )
    result = detect_market_structure(candles)

    assert result["bos_validation"]["status"] == "weak"
    assert result["bos_validation"]["confirmation_closes"] == 1


def test_bos_validation_requires_two_closes_and_strong_close_location():
    from app.signals import detect_market_structure

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
        last_close=108.0,
    )
    candles[-2].update({"open": 107.2, "high": 108.5, "low": 107.1, "close": 108.0})
    candles[-1].update({"open": 107.3, "high": 108.6, "low": 107.2, "close": 108.4})
    result = detect_market_structure(candles)

    assert result["bos_validation"]["status"] == "confirmed"
    assert result["bos_validation"]["confirmation_closes"] == 2


def test_market_structure_requires_enough_candles():
    from app.signals import detect_market_structure

    result = detect_market_structure(_candles(6))

    assert result["status"] == "insufficient_data"
    assert result["trend"] == "unknown"


def test_support_resistance_returns_recent_confirmed_pivot_zones():
    from app.signals import detect_support_resistance_and_liquidity

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
    )

    result = detect_support_resistance_and_liquidity(candles)

    assert result["status"] == "ok"
    assert result["support"][-1]["price"] == 97.0
    assert result["resistance"][-1]["price"] == 107.0


def test_equal_highs_are_grouped_within_price_tolerance():
    from app.signals import detect_support_resistance_and_liquidity

    candles = _structure_candles(
        {3: 105.0, 7: 105.08, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
    )

    result = detect_support_resistance_and_liquidity(candles, tolerance=0.1)

    assert result["equal_highs"]
    assert result["equal_highs"][0]["touches"] == 2
    assert abs(result["equal_highs"][0]["level"] - 105.04) < 1e-8


def test_buy_side_liquidity_sweep_requires_wick_above_and_close_below():
    from app.signals import detect_support_resistance_and_liquidity

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
    )
    candles[-1].update({"high": 108.0, "low": 99.0, "close": 106.5})

    result = detect_support_resistance_and_liquidity(candles)

    assert result["liquidity_sweep"]["type"] == "buy_side"
    assert result["liquidity_sweep"]["level"] == 107.0


def test_sell_side_liquidity_sweep_requires_wick_below_and_close_above():
    from app.signals import detect_support_resistance_and_liquidity

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
    )
    candles[-1].update({"high": 101.0, "low": 94.0, "close": 96.5})

    result = detect_support_resistance_and_liquidity(candles)

    assert result["liquidity_sweep"]["type"] == "sell_side"
    assert result["liquidity_sweep"]["level"] == 96.0


def test_liquidity_sweep_with_weak_rejection_is_not_scored_as_confirmed():
    from app.signals import detect_support_resistance_and_liquidity

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
    )
    candles[-1].update({"high": 108.0, "low": 99.0, "close": 106.8})
    result = detect_support_resistance_and_liquidity(candles)

    assert result["liquidity_sweep"]["type"] == "buy_side"
    assert result["sweep_validation"]["status"] == "weak"


def test_liquidity_sweep_is_not_confirmed_if_close_stays_beyond_level():
    from app.signals import detect_support_resistance_and_liquidity

    candles = _structure_candles(
        {3: 105.0, 7: 106.0, 11: 107.0},
        {5: 95.0, 9: 96.0, 13: 97.0},
    )
    candles[-1].update({"high": 108.0, "low": 100.0, "close": 107.5})

    result = detect_support_resistance_and_liquidity(candles)

    assert result["liquidity_sweep"] is None


def test_bullish_order_block_detected_before_upward_displacement():
    from app.signals import detect_order_blocks_and_fvg

    candles = [
        {"time": "t0", "open": 101, "high": 102, "low": 99, "close": 100},
        {"time": "t1", "open": 100, "high": 104, "low": 100, "close": 103},
        {"time": "t2", "open": 103, "high": 105, "low": 102, "close": 104},
    ]

    result = detect_order_blocks_and_fvg(candles)

    assert result["status"] == "ok"
    assert result["bullish_order_blocks"][0]["low"] == 99
    assert result["bullish_order_blocks"][0]["high"] == 102


def test_bearish_order_block_detected_before_downward_displacement():
    from app.signals import detect_order_blocks_and_fvg

    candles = [
        {"time": "t0", "open": 100, "high": 102, "low": 99, "close": 101},
        {"time": "t1", "open": 101, "high": 101, "low": 97, "close": 98},
        {"time": "t2", "open": 98, "high": 99, "low": 96, "close": 97},
    ]

    result = detect_order_blocks_and_fvg(candles)

    assert result["bearish_order_blocks"][0]["low"] == 99
    assert result["bearish_order_blocks"][0]["high"] == 102


def test_bullish_fvg_detected_between_non_overlapping_candle_ranges():
    from app.signals import detect_order_blocks_and_fvg

    candles = [
        {"time": "t0", "open": 100, "high": 101, "low": 99, "close": 100},
        {"time": "t1", "open": 102, "high": 105, "low": 102, "close": 104},
        {"time": "t2", "open": 103, "high": 105, "low": 102, "close": 104},
    ]

    result = detect_order_blocks_and_fvg(candles)

    assert result["bullish_fvgs"][0]["low"] == 101
    assert result["bullish_fvgs"][0]["high"] == 102


def test_bearish_fvg_detected_between_non_overlapping_candle_ranges():
    from app.signals import detect_order_blocks_and_fvg

    candles = [
        {"time": "t0", "open": 100, "high": 102, "low": 99, "close": 101},
        {"time": "t1", "open": 98, "high": 98, "low": 95, "close": 96},
        {"time": "t2", "open": 97, "high": 98, "low": 95, "close": 96},
    ]

    result = detect_order_blocks_and_fvg(candles)

    assert result["bearish_fvgs"][0]["low"] == 98
    assert result["bearish_fvgs"][0]["high"] == 99


def test_premium_discount_identifies_discount_and_equilibrium():
    from app.signals import detect_premium_discount

    candles = [
        {"high": 110, "low": 90, "close": 95},
        {"high": 108, "low": 92, "close": 95},
    ]

    discount = detect_premium_discount(candles)
    equilibrium = detect_premium_discount([{"high": 110, "low": 90, "close": 100}])

    assert discount["zone"] == "discount"
    assert discount["equilibrium"] == 100
    assert equilibrium["zone"] == "equilibrium"


def test_premium_discount_identifies_premium():
    from app.signals import detect_premium_discount

    result = detect_premium_discount([
        {"high": 110, "low": 90, "close": 106},
        {"high": 109, "low": 91, "close": 108},
    ])

    assert result["zone"] == "premium"
    assert result["position_percent"] > 50


def _trend_candles(count=80, direction=1):
    candles = []
    close = 2000.0
    for index in range(count):
        previous = close
        close += direction * 0.8
        candles.append({
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": previous, "high": max(previous, close) + 0.2,
            "low": min(previous, close) - 0.2, "close": close,
        })
    return candles


def test_multi_timeframe_analysis_confirms_aligned_bullish_bias():
    from app.signals import analyze_multi_timeframe

    data = {tf: _trend_candles(direction=1) for tf in ("M5", "M15", "H1", "H4")}

    result = analyze_multi_timeframe(data)

    assert result["higher_timeframe_bias"] == "bullish"
    assert result["lower_timeframe_bias"] == "bullish"
    assert result["alignment"] == "aligned"
    assert result["confluence_score"] == 4


def test_multi_timeframe_analysis_detects_higher_lower_timeframe_conflict():
    from app.signals import analyze_multi_timeframe

    data = {
        "M5": _trend_candles(direction=-1),
        "M15": _trend_candles(direction=-1),
        "H1": _trend_candles(direction=1),
        "H4": _trend_candles(direction=1),
    }

    result = analyze_multi_timeframe(data)

    assert result["higher_timeframe_bias"] == "bullish"
    assert result["lower_timeframe_bias"] == "bearish"
    assert result["alignment"] == "conflict"


def test_multi_timeframe_analysis_marks_missing_data_unknown():
    from app.signals import analyze_multi_timeframe

    result = analyze_multi_timeframe({"M5": _trend_candles(20)})

    assert result["status"] == "insufficient_data"
    assert result["timeframes"]["M5"]["trend"] == "unknown"
    assert result["higher_timeframe_bias"] == "unknown"



def test_confluence_analysis_scores_aligned_bullish_context():
    from app.signals import build_confluence_analysis

    result = build_confluence_analysis(
        {"higher_timeframe_bias": "bullish", "lower_timeframe_bias": "bullish"},
        {"trend": "bullish", "bos": {"direction": "bullish"}, "choch": None},
        {"liquidity_sweep": {"type": "sell_side"}},
        {"bullish_order_blocks": [{"mitigated": False, "invalidated": False,
                                   "age_bars": 2, "mitigation_percent": 0.0}],
         "bullish_fvgs": []},
        {"zone": "discount"},
    )

    assert result["direction"] == "BUY"
    assert result["scores"] == {"BUY": 10, "SELL": 0}
    assert result["strength"] == "strong"
    assert result["is_standalone_trade_signal"] is False
    assert result["score_type"].endswith("not probability or win-rate")


def test_confluence_analysis_waits_when_directional_evidence_conflicts():
    from app.signals import build_confluence_analysis

    result = build_confluence_analysis(
        {"higher_timeframe_bias": "bullish", "lower_timeframe_bias": "bearish"},
        {"trend": "bearish", "bos": {"direction": "bearish"}, "choch": None},
        {"liquidity_sweep": {"type": "buy_side"}},
        {"bullish_order_blocks": [], "bullish_fvgs": []},
        {"zone": "equilibrium"},
    )

    assert result["direction"] == "WAIT"
    assert result["scores"]["BUY"] == 2
    assert result["scores"]["SELL"] == 6
    assert result["conflict"] is True


def test_confluence_analysis_does_not_create_direction_from_missing_context():
    from app.signals import build_confluence_analysis

    result = build_confluence_analysis({}, {}, {}, {}, {})

    assert result["direction"] == "WAIT"
    assert result["scores"] == {"BUY": 0, "SELL": 0}
    assert result["strength"] == "weak"
    assert result["is_standalone_trade_signal"] is False


def test_fvg_tracks_partial_mitigation_and_freshness():
    from app.signals import detect_order_blocks_and_fvg

    candles = [
        {"time": "a", "open": 100, "high": 101, "low": 99, "close": 100},
        {"time": "b", "open": 102, "high": 105, "low": 102, "close": 104},
        {"time": "c", "open": 103, "high": 105, "low": 102, "close": 104},
        {"time": "d", "open": 102.2, "high": 102.5, "low": 101.5, "close": 102.2},
    ]

    result = detect_order_blocks_and_fvg(candles)
    zone = result["bullish_fvgs"][0]

    assert zone["partially_mitigated"] is True
    assert zone["mitigated"] is False
    assert zone["mitigation_percent"] == 50.0
    assert zone["fresh"] is False
    assert zone["first_retest_time"] == "d"


def test_fvg_full_fill_and_close_through_marks_zone_invalidated():
    from app.signals import detect_order_blocks_and_fvg

    candles = [
        {"time": "a", "open": 100, "high": 101, "low": 99, "close": 100},
        {"time": "b", "open": 102, "high": 105, "low": 102, "close": 104},
        {"time": "c", "open": 103, "high": 105, "low": 102, "close": 104},
        {"time": "d", "open": 101, "high": 101.5, "low": 100, "close": 100.5},
    ]

    zone = detect_order_blocks_and_fvg(candles)["bullish_fvgs"][0]

    assert zone["mitigated"] is True
    assert zone["mitigation_percent"] == 100.0
    assert zone["invalidated"] is True
    assert zone["fresh"] is False


def test_order_block_reports_freshness_when_not_retested():
    from app.signals import detect_order_blocks_and_fvg

    candles = [
        {"time": "a", "open": 101, "high": 102, "low": 99, "close": 100},
        {"time": "b", "open": 100, "high": 104, "low": 100, "close": 103},
        {"time": "c", "open": 103, "high": 105, "low": 102, "close": 104},
    ]

    zone = detect_order_blocks_and_fvg(candles)["bullish_order_blocks"][0]

    assert zone["fresh"] is True
    assert zone["mitigated"] is False
    assert zone["invalidated"] is False
    assert zone["age_bars"] == 2


def test_invalidated_zones_do_not_add_confluence_points():
    from app.signals import build_confluence_analysis

    result = build_confluence_analysis(
        {}, {}, {},
        {"bullish_order_blocks": [{"mitigated": False, "invalidated": True,
                                    "age_bars": 2, "mitigation_percent": 0.0}],
         "bullish_fvgs": []},
        {},
    )

    assert result["scores"]["BUY"] == 0



def test_confluence_zone_allows_fresh_and_shallow_first_retest():
    from app.signals import build_confluence_analysis

    zones = {
        "bullish_order_blocks": [
            {"mitigated": False, "invalidated": False, "age_bars": 20,
             "mitigation_percent": 50.0},
        ],
        "bullish_fvgs": [],
    }

    result = build_confluence_analysis({}, {}, {}, zones, {})

    assert result["scores"]["BUY"] == 1
    assert "no more than 50% mitigated" in result["reasons"]["BUY"][0]


def test_confluence_zone_rejects_deeply_mitigated_old_or_unknown_zones():
    from app.signals import build_confluence_analysis

    zones = {
        "bullish_order_blocks": [
            {"mitigated": False, "invalidated": False, "age_bars": 3,
             "mitigation_percent": 50.1},
            {"mitigated": False, "invalidated": False, "age_bars": 21,
             "mitigation_percent": 10.0},
            {"mitigated": False, "invalidated": False},
        ],
        "bullish_fvgs": [],
    }

    result = build_confluence_analysis({}, {}, {}, zones, {})

    assert result["scores"]["BUY"] == 0


def test_confluence_zone_rejects_fully_mitigated_even_if_not_invalidated():
    from app.signals import build_confluence_analysis

    zones = {
        "bearish_order_blocks": [
            {"mitigated": True, "invalidated": False, "age_bars": 1,
             "mitigation_percent": 100.0},
        ],
        "bearish_fvgs": [],
    }

    result = build_confluence_analysis({}, {}, {}, zones, {})

    assert result["scores"]["SELL"] == 0
