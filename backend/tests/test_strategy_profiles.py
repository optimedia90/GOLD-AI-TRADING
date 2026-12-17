import pytest

from app.strategy_profiles import evaluate_strategy_profile, list_strategy_profiles


def _context(news_status="unavailable", news_risk="unknown"):
    return (
        {"direction": "BUY", "scores": {"BUY": 8, "SELL": 1}},
        {"alignment": "aligned"},
        {
            "trend_strength": {"adx_14": 28},
            "volatility_regime": {"label": "normal"},
            "news_risk": {"status": news_status, "risk": news_risk},
        },
    )


def test_profile_catalog_exposes_three_documented_presets():
    result = list_strategy_profiles()
    assert set(result["profiles"]) == {"conservative", "balanced", "aggressive"}
    assert result["mode"] == "advisory_only_no_signal_override"


def test_balanced_profile_passes_technical_checks_but_requires_news_review():
    result = evaluate_strategy_profile("balanced", *_context())
    assert result["passed_checks"] == 4
    assert result["status"] == "manual_review_required"
    assert result["news_gate"]["blocks_clearance"] is True
    assert result["broker_execution"]["orders_enabled"] is False


def test_conservative_profile_rejects_weak_confluence():
    confluence, mtf, context = _context()
    confluence["scores"]["BUY"] = 6
    result = evaluate_strategy_profile("conservative", confluence, mtf, context)
    assert result["status"] == "criteria_not_met"
    assert result["checks"][0]["passed"] is False


def test_aggressive_profile_does_not_require_alignment_but_checks_volatility():
    confluence, mtf, context = _context()
    mtf["alignment"] = "conflict"
    context["trend_strength"]["adx_14"] = 17
    context["volatility_regime"]["label"] = "high"
    result = evaluate_strategy_profile("aggressive", confluence, mtf, context)
    assert result["checks"][2]["passed"] is True
    assert result["checks"][3]["passed"] is True


def test_unknown_profile_is_rejected():
    with pytest.raises(ValueError):
        evaluate_strategy_profile("martingale", *_context())


def test_profile_returns_directional_confluence_breakdown_and_thresholds():
    confluence, mtf, context = _context(news_status="ok", news_risk="none")
    confluence["contributions"] = {
        "higher_timeframe": {"BUY": 2, "SELL": 0},
        "lower_timeframe": {"BUY": 1, "SELL": 0},
        "market_structure": {"BUY": 2, "SELL": 0},
        "break_of_structure": {"BUY": 1, "SELL": 0},
        "liquidity_sweep": {"BUY": 2, "SELL": 0},
        "order_block_fvg": {"BUY": 0, "SELL": 1},
        "premium_discount": {"BUY": 0, "SELL": 0},
    }
    result = evaluate_strategy_profile("balanced", confluence, mtf, context)

    assert result["confluence_breakdown"]["higher_timeframe"]["points"] == 2
    assert result["confluence_breakdown"]["order_block_fvg"]["opposing_points"] == 1
    assert result["confluence_breakdown"]["profile_gate"]["required_points"] == 6
    assert result["profile_thresholds"]["minimum_adx"] == 20
    assert result["status"] == "review_candidate"


def test_high_impact_news_blocks_strategy_clearance_even_when_technical_checks_pass():
    result = evaluate_strategy_profile("balanced", *_context("ok", "high"))
    assert result["status"] == "news_risk_blocked"
    assert result["news_gate"]["blocks_clearance"] is True
    assert "High-impact" in result["news_gate"]["reason"]


def test_medium_impact_news_requires_manual_review():
    result = evaluate_strategy_profile("balanced", *_context("ok", "medium"))
    assert result["status"] == "manual_review_required"
    assert result["news_gate"]["blocks_clearance"] is True


@pytest.mark.parametrize("risk", ["none", "low"])
def test_no_or_low_impact_news_allows_review_candidate_not_execution(risk):
    result = evaluate_strategy_profile("balanced", *_context("ok", risk))
    assert result["status"] == "review_candidate"
    assert result["news_gate"]["blocks_clearance"] is False
    assert result["broker_execution"]["orders_enabled"] is False


@pytest.mark.parametrize("score", [float("nan"), float("inf"), -1, 11, "8", True])
def test_invalid_confluence_score_fails_closed(score):
    confluence, mtf, context = _context("ok", "none")
    confluence["scores"]["BUY"] = score
    result = evaluate_strategy_profile("balanced", confluence, mtf, context)
    assert result["checks"][0]["passed"] is False
    assert result["input_validation"]["confluence_score_valid"] is False
    assert result["status"] == "criteria_not_met"


@pytest.mark.parametrize("adx", [float("nan"), float("inf"), -1, 101, "28", True])
def test_invalid_adx_fails_closed(adx):
    confluence, mtf, context = _context("ok", "none")
    context["trend_strength"]["adx_14"] = adx
    result = evaluate_strategy_profile("balanced", confluence, mtf, context)
    assert result["checks"][1]["passed"] is False
    assert result["input_validation"]["adx_valid"] is False
    assert result["status"] == "criteria_not_met"


def test_wait_direction_marks_directional_breakdown_unavailable():
    confluence, mtf, context = _context()
    confluence["direction"] = "WAIT"
    confluence["contributions"] = {
        "higher_timeframe": {"BUY": 2, "SELL": 3},
        "order_block_fvg": {"BUY": 1, "SELL": 1},
    }

    result = evaluate_strategy_profile("balanced", confluence, mtf, context)

    assert result["direction_context"] == "WAIT"
    assert result["confluence_breakdown"]["higher_timeframe"]["points"] is None
    assert result["confluence_breakdown"]["higher_timeframe"]["opposing_points"] is None
    assert result["confluence_breakdown"]["profile_gate"]["points"] is None
    assert result["input_validation"]["confluence_score_valid"] is False
    assert result["input_validation"]["confluence_score_status"] == "unavailable_direction_wait"
    assert result["broker_execution"]["orders_enabled"] is False



def test_partial_date_only_high_impact_news_is_visible_and_keeps_profile_blocked():
    confluence, mtf, context = _context("partial_unverified", "unknown")
    context["news_risk"]["observed_risk"] = "high"
    context["news_risk"]["date_only_events"] = [{
        "date": "2026-12-17",
        "currency": "USD",
        "impact": "high",
        "title": "20-Year Bond Reopening Auction",
        "time_announced": False,
        "release_time_status": "not_announced",
    }]

    result = evaluate_strategy_profile("balanced", confluence, mtf, context)

    assert result["status"] == "manual_review_required"
    assert result["news_gate"]["blocks_clearance"] is True
    assert result["news_gate"]["risk"] == "unknown"
    assert result["news_gate"]["observed_risk"] == "high"
    assert result["news_gate"]["date_only_events"][0]["title"] == "20-Year Bond Reopening Auction"
    assert "release timing is unverified" in result["news_gate"]["reason"]
    assert result["broker_execution"]["orders_enabled"] is False
