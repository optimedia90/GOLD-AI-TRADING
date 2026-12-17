from datetime import datetime, timedelta, timezone

from app import paper_auto_trader as auto


def _setup_approved_cycle(monkeypatch, tmp_path, *, quote_age=1, news_status="ok", news_risk="none"):
    monkeypatch.setenv("PAPER_AUTO_TRADING_ENABLED", "true")
    monkeypatch.setenv("PAPER_AUTO_TRADER_STATE_DB_PATH", str(tmp_path / "auto-state.sqlite3"))
    account = {
        "status": "ok", "open_positions": 0, "currency": "AUD", "risk_percent": 0.5,
        "daily_loss_limit_percent": 2.0, "daily_loss_percent": 0.0, "balance": 10000,
    }
    now = datetime.now(timezone.utc)
    timeframe_minutes = {"M5": 5, "M15": 15, "H1": 60, "H4": 240}
    rows_by_tf = {}
    for timeframe, step_minutes in timeframe_minutes.items():
        latest = now - timedelta(minutes=step_minutes)
        rows_by_tf[timeframe] = [
            {
                "time": (latest - timedelta(minutes=step_minutes * (39 - index))).isoformat(),
                "open": 101, "high": 102, "low": 100, "close": 101.5,
            }
            for index in range(40)
        ]
    candle_time = rows_by_tf["H1"][-1]["time"]
    monkeypatch.setattr(auto, "get_paper_account", lambda: account)
    monkeypatch.setattr(auto, "get_risk_guard_state", lambda: {
        "status": "ok", "kill_switch_enabled": False,
    })
    monkeypatch.setattr(auto, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "candles": rows_by_tf[timeframe],
    })
    monkeypatch.setattr(auto, "get_completed_candles", lambda candles, timeframe: candles)
    monkeypatch.setattr(auto, "generate_signal", lambda candles, forming_candle_present=False: {
        "direction": "BUY", "candle_time": candle_time,
        "market_structure": {}, "support_resistance_liquidity": {},
        "order_blocks_fvg": {}, "premium_discount": {},
    })
    monkeypatch.setattr(auto, "analyze_strategy_context", lambda candles, candle_time: {
        "news_risk": {"status": news_status, "risk": news_risk},
    })
    monkeypatch.setattr(auto, "analyze_multi_timeframe", lambda candles, timeframes: {
        "status": "ok", "alignment": "aligned",
    })
    monkeypatch.setattr(auto, "build_confluence_analysis", lambda *args: {"direction": "BUY"})
    monkeypatch.setattr(auto, "apply_master_decision", lambda signal, mtf, confluence, **kwargs: {
        **signal, "direction": "BUY", "master_decision": {"status": "approved"},
    })
    monkeypatch.setattr(auto, "analyze_entry_confirmation", lambda candles, risk, paper: {
        "paper_setup_eligible": True, "direction": "BUY",
        "reason": "all SMC checks passed",
        "checks": {"confirmed_bos": True, "directional_liquidity_sweep": True},
        "plan": {"stop_loss": 100.0, "take_profits": [102.0, 104.0]},
    })
    monkeypatch.setattr(auto, "get_tick", lambda symbol: {
        "status": "ok", "bid": 100.9, "ask": 101.1, "age_seconds": quote_age,
    })
    monkeypatch.setattr(auto, "calculate_paper_xauusd_position_size", lambda *args, **kwargs: {"status": "ok", "volume_lots": 0.01, "estimated_risk_aud": 15.55})
    opened = []
    monkeypatch.setattr(auto, "open_paper_trade", lambda *args, **kwargs: (
        opened.append((args, kwargs)) or {
            "trade": {"id": 7, "symbol": "XAUUSD", "direction": "BUY"},
            "risk_reward": 2.0,
        }
    ))
    return opened, candle_time


def test_auto_paper_trader_is_opt_in_by_default(monkeypatch):
    monkeypatch.delenv("PAPER_AUTO_TRADING_ENABLED", raising=False)
    result = auto.run_auto_paper_trade_cycle()
    assert result["status"] == "disabled"
    assert result["trade_created"] is False
    assert result["broker_execution"]["orders_enabled"] is False


def test_auto_paper_trader_blocks_unverified_news(monkeypatch, tmp_path):
    opened, _ = _setup_approved_cycle(
        monkeypatch, tmp_path, news_status="partial_unverified", news_risk="unknown",
    )
    result = auto.run_auto_paper_trade_cycle()
    assert result["status"] == "blocked"
    assert "News risk" in result["reason"]
    assert opened == []


def test_auto_paper_trader_blocks_stale_quotes(monkeypatch, tmp_path):
    opened, _ = _setup_approved_cycle(monkeypatch, tmp_path, quote_age=121)
    result = auto.run_auto_paper_trade_cycle()
    assert result["status"] == "blocked"
    assert "120 seconds" in result["reason"]
    assert opened == []


def test_auto_paper_trader_opens_only_virtual_trade_after_all_gates(monkeypatch, tmp_path):
    opened, candle_time = _setup_approved_cycle(monkeypatch, tmp_path)
    result = auto.run_auto_paper_trade_cycle()
    assert result["status"] == "ok"
    assert result["trade_created"] is True
    assert result["trade"]["id"] == 7
    assert len(opened) == 1
    args, kwargs = opened[0]
    assert args[:4] == ("XAUUSD", "BUY", 101.0, 100.0)
    assert args[4] == 104.0  # second target (2R)
    assert abs(kwargs["spread_price"] - 0.2) < 1e-8
    assert kwargs["volume_lots"] == 0.01
    assert kwargs["estimated_risk_aud"] == 15.55
    assert result["broker_execution"] == {
        "enabled": False, "orders_enabled": False, "mode": "paper_only",
    }
    assert auto._already_traded_this_candle("XAUUSD", candle_time) is True
