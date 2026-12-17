from app.entry_confirmation import (
    build_entry_confirmation,
    _normalize_mtf_direction,
    _is_current_zone_retest,
    _build_mtf_alignment,
)


def _candles(count=80):
    rows = []
    for index in range(count):
        base = 2300 + (index % 7) * 0.2
        rows.append({
            "time": f"2026-12-01T{index:02d}:00:00+00:00",
            "open": base, "high": base + 1, "low": base - 1,
            "close": base + 0.1,
        })
    return rows


def test_entry_confirmation_fails_closed_when_bos_and_retest_are_missing():
    result = build_entry_confirmation(
        _candles(),
        {"status": "ok", "timeframes": {
            tf: {"status": "ok", "trend": "ranging"} for tf in ("M5", "M15", "H1", "H4")
        }},
        {"status": "ok", "kill_switch_enabled": False},
        {"status": "ok", "balance": 10000, "risk_percent": 0.5,
         "daily_loss_limit_percent": 2, "daily_loss_percent": 0, "open_positions": 0},
    )
    assert result["direction"] == "WAIT"
    assert result["paper_setup_eligible"] is False
    assert result["plan"]["entry_reference"] is None
    assert result["paper_trade_created"] is False
    assert result["broker_execution"]["orders_enabled"] is False


def test_entry_confirmation_blocks_when_kill_switch_enabled():
    result = build_entry_confirmation(
        _candles(),
        {"status": "ok", "timeframes": {}},
        {"status": "ok", "kill_switch_enabled": True},
        {"status": "ok", "balance": 10000, "risk_percent": 0.5,
         "daily_loss_limit_percent": 2, "daily_loss_percent": 0, "open_positions": 0},
    )
    assert result["direction"] == "WAIT"
    assert result["checks"]["risk_guard_clear"] is False


def test_entry_confirmation_requires_paper_account_and_daily_loss_state():
    result = build_entry_confirmation(
        _candles(),
        {"status": "ok", "timeframes": {}},
        {"status": "ok", "kill_switch_enabled": False},
        {"status": "not_initialized"},
    )
    assert result["direction"] == "WAIT"
    assert result["checks"]["paper_account_ready"] is False
    assert result["risk"]["risk_budget"] is None



def test_entry_confirmation_enforces_hard_paper_risk_caps():
    result = build_entry_confirmation(
        _candles(),
        {"status": "ok", "timeframes": {}},
        {"status": "ok", "kill_switch_enabled": False},
        {"status": "ok", "balance": 10000, "risk_percent": 1.0,
         "daily_loss_limit_percent": 5.0, "daily_loss_percent": 0.0, "open_positions": 0},
    )
    assert result["checks"]["risk_policy_within_limits"] is False
    assert result["risk"]["max_allowed_risk_per_trade_percent"] == 0.5
    assert result["risk"]["daily_loss_limit_percent"] == 2.0
    assert result["risk"]["risk_budget"] == 50.0
    assert result["paper_setup_eligible"] is False



def test_mtf_bullish_trend_normalizes_to_buy():
    assert _normalize_mtf_direction("bullish") == "BUY"


def test_mtf_bearish_trend_normalizes_to_sell():
    assert _normalize_mtf_direction("bearish") == "SELL"


def test_mtf_buy_and_sell_values_are_supported():
    assert _normalize_mtf_direction("BUY") == "BUY"
    assert _normalize_mtf_direction("SELL") == "SELL"


def test_mtf_unknown_or_mixed_trend_does_not_align():
    assert _normalize_mtf_direction("mixed") == "WAIT"
    assert _normalize_mtf_direction("ranging") == "WAIT"
    assert _normalize_mtf_direction("unknown") == "WAIT"
    assert _normalize_mtf_direction(None) == "WAIT"



def test_current_partial_zone_retest_is_accepted():
    zone = {
        "first_retest_time": "2026-12-17T04:00:00+00:00",
        "mitigated": False,
        "invalidated": False,
        "partially_mitigated": True,
    }

    assert _is_current_zone_retest(zone, "2026-12-17T04:00:00+00:00") is True


def test_old_zone_retest_is_rejected():
    zone = {
        "first_retest_time": "2026-12-17T03:00:00+00:00",
        "mitigated": False,
        "invalidated": False,
    }

    assert _is_current_zone_retest(zone, "2026-12-17T04:00:00+00:00") is False


def test_fully_mitigated_zone_retest_is_rejected():
    zone = {
        "first_retest_time": "2026-12-17T04:00:00+00:00",
        "mitigated": True,
        "invalidated": False,
    }

    assert _is_current_zone_retest(zone, "2026-12-17T04:00:00+00:00") is False


def test_invalidated_zone_retest_is_rejected():
    zone = {
        "first_retest_time": "2026-12-17T04:00:00+00:00",
        "mitigated": False,
        "invalidated": True,
    }

    assert _is_current_zone_retest(zone, "2026-12-17T04:00:00+00:00") is False


def test_mtf_diagnostics_show_consensus_without_bos():
    rows = {
        tf: {"status": "ok", "trend": "bearish"}
        for tf in ("M5", "M15", "H1", "H4")
    }

    aligned, trade_aligned, diagnostic_direction, available = (
        _build_mtf_alignment(rows, ("M5", "M15", "H1", "H4"), "WAIT")
    )

    assert aligned == ["M5", "M15", "H1", "H4"]
    assert diagnostic_direction == "SELL"
    assert available is True
    assert trade_aligned is False


def test_mtf_trade_alignment_still_requires_bos_direction():
    rows = {
        tf: {"status": "ok", "trend": "bearish"}
        for tf in ("M5", "M15", "H1", "H4")
    }

    aligned, trade_aligned, diagnostic_direction, available = (
        _build_mtf_alignment(rows, ("M5", "M15", "H1", "H4"), "SELL")
    )

    assert aligned == ["M5", "M15", "H1", "H4"]
    assert diagnostic_direction == "SELL"
    assert available is True
    assert trade_aligned is True


def test_mtf_conflict_does_not_report_full_alignment():
    rows = {
        "M5": {"status": "ok", "trend": "bullish"},
        "M15": {"status": "ok", "trend": "bearish"},
        "H1": {"status": "ok", "trend": "bearish"},
        "H4": {"status": "ok", "trend": "bearish"},
    }

    aligned, trade_aligned, diagnostic_direction, available = (
        _build_mtf_alignment(rows, ("M5", "M15", "H1", "H4"), "SELL")
    )

    assert aligned == ["M15", "H1", "H4"]
    assert diagnostic_direction == "SELL"
    assert available is True
    assert trade_aligned is False
