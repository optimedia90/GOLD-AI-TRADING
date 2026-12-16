from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint_reports_api_liveness():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "gold-ai-trading-api",
        "version": "0.1.0",
    }


def test_system_status_does_not_claim_unconnected_services_are_online():
    response = client.get("/api/v1/system/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["api"]["status"] == "online"
    assert payload["market_data"]["status"] in {"not_connected", "not_installed", "connected", "terminal_ready"}
    assert payload["database"]["status"] == "connected"
    assert payload["database"]["engine"] == "SQLite"
    assert payload["ai_inference"]["status"] in {"not_connected", "not_configured"}
    assert payload["news"]["status"] == "not_connected"
    assert payload["broker_execution"]["status"] == "disabled"
    assert payload["broker_execution"]["orders_enabled"] is False



def test_market_data_rejects_unsupported_timeframe():
    response = client.get("/api/v1/market-data/candles?symbol=XAUUSD&timeframe=M30&count=10")

    assert response.status_code == 422


def test_market_data_candles_endpoint_has_bounded_count():
    response = client.get("/api/v1/market-data/candles?symbol=XAUUSD&timeframe=M15&count=501")

    assert response.status_code == 422



def test_historical_chart_candles_endpoint_uses_mt5_range(monkeypatch):
    import app.main as main

    expected = {"status": "ok", "symbol": "XAUUSD", "timeframe": "M15", "source": "test MT5", "count": 1, "candles": []}
    captured = {}
    def fake_history(symbol, timeframe, start, end):
        captured.update(symbol=symbol, timeframe=timeframe, start=start, end=end)
        return expected
    monkeypatch.setattr(main, "get_historical_candles", fake_history)

    response = client.get("/api/v1/market-data/candles/history?symbol=XAUUSD&timeframe=M15&start=2026-11-30T00:00:00Z&end=2026-12-01T00:00:00Z")

    assert response.status_code == 200
    assert response.json()["source"] == "test MT5"
    assert captured["timeframe"] == "M15"
    assert captured["start"].tzinfo is not None
    assert captured["end"] > captured["start"]


def test_historical_chart_candles_endpoint_rejects_unsupported_timeframe():
    response = client.get("/api/v1/market-data/candles/history?timeframe=M30&start=2026-11-30T00:00:00Z&end=2026-12-01T00:00:00Z")
    assert response.status_code == 422


def test_historical_chart_candles_endpoint_rejects_ranges_over_two_years():
    response = client.get("/api/v1/market-data/candles/history?timeframe=M15&start=2020-01-01T00:00:00Z&end=2023-01-01T00:00:00Z")
    assert response.status_code == 422


def test_historical_chart_candles_endpoint_rejects_naive_timestamps():
    response = client.get("/api/v1/market-data/candles/history?timeframe=M15&start=2026-11-30T00:00:00&end=2026-12-01T00:00:00")
    assert response.status_code == 422


def test_indicator_endpoint_rejects_unsupported_timeframe():
    response = client.get("/api/v1/market-data/indicators?symbol=XAUUSD&timeframe=M30&count=100")

    assert response.status_code == 422


def test_indicator_endpoint_requires_warmup_candle_count():
    response = client.get("/api/v1/market-data/indicators?symbol=XAUUSD&timeframe=M15&count=20")

    assert response.status_code == 422


def test_indicator_calculation_returns_aligned_series_and_warmup_values():
    from app.indicators import calculate_indicators

    candles = []
    for index in range(40):
        close = 2000.0 + index
        candles.append({
            "time": f"2026-01-01T00:{index:02d}:00+00:00",
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "tick_volume": 100 + index,
            "spread": 10,
            "real_volume": 0,
        })

    result = calculate_indicators(candles)

    assert result["count"] == 40
    assert result["status"] == "ok"
    assert len(result["indicators"]) == 40
    assert result["indicators"][7]["ema_9"] is None
    assert result["indicators"][8]["ema_9"] is not None
    assert result["indicators"][-1]["ema_21"] is not None
    assert result["indicators"][-1]["rsi_14"] == 100.0
    assert result["indicators"][-1]["atr_14"] is not None
    assert result["indicators"][-1]["bb_upper"] > result["indicators"][-1]["bb_middle"]
    assert result["indicators"][-1]["bb_lower"] < result["indicators"][-1]["bb_middle"]



def test_latest_signal_exposes_confluence_in_shadow_mode(monkeypatch):
    import app.main as main

    candles = []
    close = 2000.0
    for index in range(80):
        previous = close
        close += 0.8
        candles.append({
            "time": f"2026-12-{1 + index // 24:02d}T{index % 24:02d}:00:00+00:00",
            "open": previous,
            "high": close + 0.2,
            "low": previous - 0.2,
            "close": close,
        })

    monkeypatch.setattr(
        main, "get_candles",
        lambda symbol, timeframe, count: {
            "status": "ok", "candles": candles, "source": "test"
        },
    )
    monkeypatch.setattr(main, "get_tick", lambda symbol: {
        "status": "ok",
        "symbol": symbol,
        "price": 2064.0,
        "bid": 2063.9,
        "ask": 2064.1,
        "spread": 0.2,
        "time": "2026-12-05T10:00:00+00:00",
        "age_seconds": 1.0,
        "max_age_seconds": 120,
        "broker_execution": {
            "enabled": False,
            "orders_enabled": False,
            "mode": "read_only",
        },
    })
    monkeypatch.setattr(
        main, "generate_signal",
        lambda data, forming_candle_present=True: {
            "status": "setup", "direction": "BUY", "reason": "test setup",
            "entry": 2064.0, "stop_loss": 2060.0, "take_profits": [],
            "confidence": 75, "market_structure": {"trend": "unknown"},
            "support_resistance_liquidity": {}, "order_blocks_fvg": {},
            "premium_discount": {},
        },
    )
    monkeypatch.setattr(main, "resolve_outcomes", lambda *args: None)
    monkeypatch.setattr(main, "record_signal", lambda *args: 123)

    monkeypatch.setattr(main, "get_account_snapshot", lambda: {"status": "ok", "daily_loss_percent_estimate": 0.0})

    response = client.get("/api/v1/signals/latest?symbol=XAUUSD&timeframe=M15")

    assert response.status_code == 200
    payload = response.json()
    signal = payload["signal"]
    # The master controller now enforces confluence; a baseline BUY without
    # matching timeframe and specialist evidence must be blocked to WAIT.
    assert signal["direction"] == "WAIT"
    assert signal["master_decision"]["status"] == "blocked"
    assert signal["master_decision"]["candidate_direction"] == "BUY"
    assert signal["master_decision"]["checks"]["confluence_direction"] is False
    assert signal["multi_timeframe"]["status"] == "ok"
    assert signal["confluence"]["direction"] == "WAIT"
    assert signal["confluence_filter_mode"] == "enforced"
    assert signal["confluence_filter_applied"] is True
    assert payload["broker_execution"]["orders_enabled"] is False


def test_backtest_endpoint_rejects_unsupported_timeframe():
    response = client.get("/api/v1/backtesting/run?timeframe=M1")

    assert response.status_code == 422


def test_backtest_endpoint_limits_history_to_two_years():
    response = client.get("/api/v1/backtesting/run?days=731")

    assert response.status_code == 422


def test_backtest_endpoint_returns_simulation_and_data_source(monkeypatch):
    import app.main as main

    candles = []
    price = 2300.0
    for index in range(80):
        previous = price
        price += 0.2 if index % 2 == 0 else -0.1
        candles.append({
            "time": f"2026-12-01T00:{index:02d}:00+00:00",
            "open": previous, "high": max(previous, price) + 0.5,
            "low": min(previous, price) - 0.5, "close": price,
        })
    monkeypatch.setattr(main, "get_historical_candles", lambda *args: {
        "status": "ok", "source": "test MT5", "timezone": "UTC",
        "requested_start": "2024-12-01T00:00:00+00:00",
        "requested_end": "2026-12-01T00:00:00+00:00",
        "first_candle_time": candles[0]["time"],
        "last_candle_time": candles[-1]["time"],
        "count": len(candles), "candles": candles,
    })

    response = client.get("/api/v1/backtesting/run?timeframe=M15&days=730")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["data_source"]["provider"] == "test MT5"
    assert payload["data_source"]["timezone"] == "UTC"
    assert payload["candle_count"] == 80
    assert payload["broker_execution"]["orders_enabled"] is False


def test_backtest_csv_export_returns_csv(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "get_historical_candles", lambda *args: {
        "status": "ok", "source": "test MT5", "timezone": "UTC",
        "requested_start": "2024-12-01T00:00:00+00:00",
        "requested_end": "2026-12-01T00:00:00+00:00",
        "first_candle_time": "2026-01-01T00:00:00+00:00",
        "last_candle_time": "2026-01-01T01:00:00+00:00",
        "count": 80, "candles": [
            {"time": f"2026-01-01T00:{i:02d}:00+00:00", "open": 2000+i, "high": 2001+i, "low": 1999+i, "close": 2000.5+i}
            for i in range(80)
        ],
    })

    response = client.get("/api/v1/backtesting/export?timeframe=H1&days=30")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "symbol,timeframe,direction" in response.text


def test_strategy_validation_endpoint_compares_timeframes_and_reports_sources(monkeypatch):
    import app.main as main

    candles = []
    price = 2300.0
    for index in range(120):
        previous = price
        price += 0.2 if index % 2 == 0 else -0.1
        candles.append({
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": previous, "high": max(previous, price) + 0.5,
            "low": min(previous, price) - 0.5, "close": price,
        })

    def fake_history(symbol, timeframe, start, end):
        rows = candles if timeframe in {"M5", "M15", "H1", "H4"} else []
        return {
            "status": "ok" if rows else "unavailable", "source": "test MT5",
            "count": len(rows), "candles": rows,
            "first_candle_time": rows[0]["time"] if rows else None,
            "last_candle_time": rows[-1]["time"] if rows else None,
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    response = client.get("/api/v1/backtesting/validation?days=30&spread_price=0.1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert set(payload["timeframes"]) == {"M5", "M15", "H1", "H4"}
    assert payload["data_sources"]["M15"]["provider"] == "test MT5"
    assert payload["validation_method"]["split"].startswith("70% chronological")
    assert payload["broker_execution"]["orders_enabled"] is False


def test_strategy_validation_endpoint_rejects_days_outside_supported_range():
    response = client.get("/api/v1/backtesting/validation?days=10")

    assert response.status_code == 422



def test_cost_sensitivity_endpoint_returns_stress_grid_and_monthly_data(monkeypatch):
    import app.main as main

    candles = []
    price = 2300.0
    for index in range(120):
        previous = price
        price += 0.2 if index % 2 == 0 else -0.1
        candles.append({"time": f"2026-12-{1 + index // 24:02d}T{index % 24:02d}:00:00+00:00", "open": previous, "high": max(previous, price) + 0.5, "low": min(previous, price) - 0.5, "close": price})
    monkeypatch.setattr(main, "get_historical_candles", lambda *args: {"status": "ok", "source": "test MT5", "count": len(candles), "candles": candles})

    response = client.get("/api/v1/backtesting/cost-sensitivity?days=30")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert len(payload["scenarios"]) == 12
    assert payload["scenario_note"].startswith("Illustrative")
    assert isinstance(payload["monthly_performance_zero_cost"], list)
    assert payload["broker_execution"]["orders_enabled"] is False



def test_walk_forward_endpoint_returns_fold_reports_and_data_sources(monkeypatch):
    import app.main as main

    candles = []
    price = 2300.0
    for index in range(200):
        previous = price
        price += 0.2 if index % 2 == 0 else -0.1
        candles.append({
            "time": f"2026-12-{1 + index // 24:02d}T{index % 24:02d}:00:00+00:00",
            "open": previous, "high": max(previous, price) + 0.5,
            "low": min(previous, price) - 0.5, "close": price,
        })

    def fake_history(symbol, timeframe, start, end):
        return {
            "status": "ok", "source": "test MT5", "count": len(candles),
            "candles": candles, "first_candle_time": candles[0]["time"],
            "last_candle_time": candles[-1]["time"],
        }

    monkeypatch.setattr(main, "get_historical_candles", fake_history)
    response = client.get("/api/v1/backtesting/walk-forward?days=30&folds=4")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["fold_count"] == 4
    assert payload["timeframes"]["M15"]["status"] == "ok"
    assert len(payload["timeframes"]["M15"]["folds"]) == 4
    assert payload["data_sources"]["M15"]["provider"] == "test MT5"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_walk_forward_endpoint_rejects_invalid_fold_count():
    response = client.get("/api/v1/backtesting/walk-forward?folds=1")

    assert response.status_code == 422


def test_strategy_diagnostics_endpoint_returns_read_only_report(monkeypatch):
    import app.main as main

    candles = [
        {"time": f"2026-12-01T{index // 4:02d}:{(index % 4) * 15:02d}:00+00:00",
         "open": 2300 + index * 0.1, "high": 2301 + index * 0.1,
         "low": 2299 + index * 0.1, "close": 2300.5 + index * 0.1}
        for index in range(100)
    ]
    monkeypatch.setattr(main, "get_historical_candles", lambda *args: {
        "status": "ok", "source": "test MT5", "count": len(candles),
        "candles": candles, "first_candle_time": candles[0]["time"],
        "last_candle_time": candles[-1]["time"],
    })
    monkeypatch.setattr(main, "build_strategy_diagnostics", lambda *args, **kwargs: {
        "status": "ok", "metrics": {"closed_trades": 0},
        "by_direction": [], "by_session_utc": [], "by_market_regime": [],
        "broker_execution": {"enabled": False, "orders_enabled": False},
    })

    response = client.get("/api/v1/backtesting/diagnostics?timeframe=M15&days=30")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["data_source"]["provider"] == "test MT5"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_strategy_diagnostics_rejects_unsupported_timeframe():
    response = client.get("/api/v1/backtesting/diagnostics?timeframe=M1")

    assert response.status_code == 422


def test_strategy_comparison_endpoint_returns_fixed_scenarios(monkeypatch):
    import app.main as main

    candles = [
        {"time": f"2026-12-01T{index // 4:02d}:{(index % 4) * 15:02d}:00+00:00",
         "open": 2300 + index * 0.1, "high": 2301 + index * 0.1,
         "low": 2299 + index * 0.1, "close": 2300.5 + index * 0.1}
        for index in range(100)
    ]
    monkeypatch.setattr(main, "get_historical_candles", lambda *args: {
        "status": "ok", "source": "test MT5", "count": len(candles),
        "candles": candles, "first_candle_time": candles[0]["time"],
        "last_candle_time": candles[-1]["time"],
    })
    monkeypatch.setattr(main, "build_strategy_comparison", lambda *args, **kwargs: {
        "status": "ok", "scenarios": [{"scenario": "baseline", "closed_trades": 10}],
        "broker_execution": {"enabled": False, "orders_enabled": False},
    })

    response = client.get(
        "/api/v1/backtesting/strategy-comparison?timeframe=M15&days=30&commission_price=0.1"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["data_source"]["provider"] == "test MT5"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_strategy_comparison_endpoint_rejects_unsupported_timeframe():
    response = client.get("/api/v1/backtesting/strategy-comparison?timeframe=M1")

    assert response.status_code == 422


def test_walk_forward_strategy_comparison_endpoint_returns_fold_reports(monkeypatch):
    import app.main as main

    candles = [
        {"time": f"2026-12-01T{index // 4:02d}:{(index % 4) * 15:02d}:00+00:00",
         "open": 2300 + index * 0.1, "high": 2301 + index * 0.1,
         "low": 2299 + index * 0.1, "close": 2300.5 + index * 0.1}
        for index in range(200)
    ]
    monkeypatch.setattr(main, "get_historical_candles", lambda *args: {
        "status": "ok", "source": "test MT5", "count": len(candles),
        "candles": candles, "first_candle_time": candles[0]["time"],
        "last_candle_time": candles[-1]["time"],
    })
    monkeypatch.setattr(main, "build_walk_forward_strategy_comparison", lambda *args, **kwargs: {
        "status": "ok", "folds": [{"fold": 1, "scenarios": []}],
        "combined_out_of_sample": [{"scenario": "baseline", "net_r": 1.0}],
        "broker_execution": {"enabled": False, "orders_enabled": False},
    })

    response = client.get(
        "/api/v1/backtesting/strategy-comparison/walk-forward?timeframe=M15&days=30&folds=4"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["data_source"]["provider"] == "test MT5"
    assert payload["combined_out_of_sample"][0]["scenario"] == "baseline"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_walk_forward_strategy_comparison_endpoint_rejects_bad_timeframe():
    response = client.get(
        "/api/v1/backtesting/strategy-comparison/walk-forward?timeframe=M1"
    )

    assert response.status_code == 422


def test_shadow_signal_stats_endpoint_returns_isolated_candidate_metrics():
    response = client.get("/api/v1/signals/shadow-stats?symbol=XAUUSD&timeframe=M15")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["candidate"] == "SELL + approximate New York UTC session"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_shadow_signal_history_endpoint_is_read_only():
    response = client.get("/api/v1/signals/shadow-history?symbol=XAUUSD&timeframe=M15&limit=10")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert isinstance(payload["items"], list)
    assert payload["broker_execution"]["mode"] == "shadow_only"

def test_market_data_tick_endpoint_returns_read_only_quote(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "get_tick", lambda symbol: {
        "status": "ok", "symbol": symbol, "price": 3629.38,
        "bid": 3629.28, "ask": 3629.48, "spread": 0.2,
        "time": "2026-12-02T10:00:00+00:00", "time_msc": 1796205600000,
        "source": "test MT5",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
    })

    response = client.get("/api/v1/market-data/tick?symbol=XAUUSD")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["price"] == 3629.38
    assert payload["bid"] < payload["ask"]
    assert payload["broker_execution"]["orders_enabled"] is False


def test_market_data_tick_endpoint_rejects_invalid_symbol():
    response = client.get("/api/v1/market-data/tick?symbol=bad%20symbol")

    assert response.status_code == 422




def test_symbol_specification_endpoint_returns_broker_contract_values(monkeypatch):
    import app.main as main

    expected = {
        "status": "ok", "symbol": "XAUUSD", "point": 0.01,
        "trade_tick_size": 0.01, "trade_tick_value": 1.0,
        "value_per_point_per_lot": 1.0, "volume_min": 0.01,
        "volume_max": 100.0, "volume_step": 0.01, "currency_profit": "USD",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
    }
    monkeypatch.setattr(main, "get_symbol_specification", lambda symbol: {**expected, "symbol": symbol})
    response = client.get("/api/v1/market-data/symbol-specification?symbol=XAUUSD")
    assert response.status_code == 200
    payload = response.json()
    assert payload["value_per_point_per_lot"] == 1.0
    assert payload["volume_step"] == 0.01
    assert payload["currency_profit"] == "USD"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_symbol_specification_endpoint_rejects_invalid_symbol():
    response = client.get("/api/v1/market-data/symbol-specification?symbol=!!")
    assert response.status_code == 422



def test_risk_monitor_endpoint_returns_read_only_guardrail_estimate(monkeypatch):
    import app.main as main

    expected = {
        "status": "ok",
        "basis": "closed_signal_outcomes_estimate_not_broker_account_equity",
        "date_utc": "2026-12-02",
        "today": {
            "closed_signals": 2, "net_r": -3.0,
            "estimated_loss_percent": 3.0, "daily_loss_limit_reached": True,
        },
        "all_time": {
            "closed_signals": 10, "max_drawdown_r": 5.0,
            "max_loss_streak": 3, "max_drawdown_limit_reached": False,
        },
        "guardrail_status": "review_required",
        "enforcement": "monitor_only_no_signal_block_or_order_lockout",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
    }
    monkeypatch.setattr(main, "risk_monitor_stats", lambda **kwargs: expected)

    response = client.get("/api/v1/risk/monitor?risk_per_trade_percent=1&daily_loss_limit_percent=3")

    assert response.status_code == 200
    payload = response.json()
    assert payload["guardrail_status"] == "review_required"
    assert payload["today"]["estimated_loss_percent"] == 3.0
    assert payload["enforcement"] == "monitor_only_no_signal_block_or_order_lockout"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_risk_monitor_endpoint_rejects_invalid_thresholds():
    response = client.get("/api/v1/risk/monitor?risk_per_trade_percent=0&daily_loss_limit_percent=3")

    assert response.status_code == 422


def test_account_snapshot_endpoint_returns_read_only_account_values(monkeypatch):
    import app.main as main

    expected = {
        "status": "ok", "source": "test MT5 account_info", "currency": "USD",
        "server": "Demo-Server", "balance": 1000.0, "equity": 1012.5,
        "floating_profit": 12.5, "margin_used": 50.0, "free_margin": 962.5,
        "margin_level_percent": 2025.0, "leverage": 500,
        "snapshot_time": "2026-12-02T10:00:00+00:00",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
    }
    monkeypatch.setattr(main, "get_account_snapshot", lambda: expected)

    response = client.get("/api/v1/account/snapshot")

    assert response.status_code == 200
    payload = response.json()
    assert payload["balance"] == 1000.0
    assert payload["equity"] == 1012.5
    assert payload["floating_profit"] == 12.5
    assert payload["currency"] == "USD"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_account_snapshot_endpoint_reports_unavailable_without_fabricating_values(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "get_account_snapshot", lambda: {
        "status": "not_connected", "message": "terminal unavailable",
        "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "read_only"},
    })

    response = client.get("/api/v1/account/snapshot")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "not_connected"
    assert "balance" not in payload
    assert payload["broker_execution"]["orders_enabled"] is False


def test_market_session_endpoint_returns_backend_session_context(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "get_market_session", lambda: {
        "status": "open",
        "session": "London / New York Overlap",
        "active_sessions": ["London", "New York"],
        "timezone_basis": "IANA time zones with daylight-saving transitions",
        "limitations": ["Indicative sessions only."],
    })

    response = client.get("/api/v1/market-data/session")

    assert response.status_code == 200
    payload = response.json()
    assert payload["session"] == "London / New York Overlap"
    assert payload["active_sessions"] == ["London", "New York"]


def test_d1_is_a_supported_live_market_data_timeframe():
    from app.mt5_market_data import TIMEFRAMES

    assert TIMEFRAMES["D1"] == "TIMEFRAME_D1"


def test_broker_native_position_size_endpoint_is_read_only(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "calculate_position_size", lambda symbol, direction, entry, stop_loss, risk_percent: {
        "status": "ok",
        "symbol": symbol,
        "direction": direction,
        "recommended_volume_lots": 0.02,
        "account_currency": "USDT",
        "broker_execution": {"enabled": False, "orders_enabled": False},
    })

    response = client.get(
        "/api/v1/risk/position-size?symbol=XAUUSD&direction=BUY&entry=4000&stop_loss=3990&risk_percent=1"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["recommended_volume_lots"] == 0.02
    assert payload["account_currency"] == "USDT"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_news_calendar_endpoint_returns_provider_state(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "list_calendar_events", lambda days_ahead: {
        "status": "not_configured",
        "provider": None,
        "events": [],
        "days_ahead": days_ahead,
    })

    response = client.get("/api/v1/news/calendar?days=14")

    assert response.status_code == 200
    assert response.json()["status"] == "not_configured"
    assert response.json()["days_ahead"] == 14


def test_remote_access_requires_bearer_token_but_loopback_remains_local():
    from app.main import _remote_access_allowed

    assert _remote_access_allowed("127.0.0.1", "", "") is True
    assert _remote_access_allowed("::1", "", "") is True
    assert _remote_access_allowed("testclient", "", "") is True
    assert _remote_access_allowed("203.0.113.10", "", "") is False
    assert _remote_access_allowed("203.0.113.10", "Bearer wrong", "secret") is False
    assert _remote_access_allowed("203.0.113.10", "Bearer secret", "secret") is True


def test_specialist_analysis_uses_historical_candles_without_live_tick(monkeypatch):
    import app.main as main

    candles = [
        {
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": 2000.0 + index,
            "high": 2001.0 + index,
            "low": 1999.0 + index,
            "close": 2000.5 + index,
        }
        for index in range(80)
    ]
    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "source": "test MT5 historical candles", "candles": candles,
    })
    monkeypatch.setattr(main, "get_tick", lambda symbol: (_ for _ in ()).throw(
        AssertionError("specialist historical analysis must not require a live tick")
    ))
    monkeypatch.setattr(main, "generate_signal", lambda rows, forming_candle_present=True: {
        "status": "no_trade", "direction": "WAIT",
        "reason": "Historical candle checklist did not produce a setup.",
        "candle_time": candles[-1]["time"],
        "indicators": {"ema_9": 2070.0, "ema_21": 2065.0, "rsi_14": 51.0, "atr_14": 2.0},
        "market_structure": {"status": "ok", "trend": "ranging", "high_structure": "LH", "low_structure": "HL"},
        "support_resistance_liquidity": {"status": "ok", "support": [], "resistance": [], "equal_highs": [], "equal_lows": []},
        "order_blocks_fvg": {"status": "ok", "bullish_order_blocks": [], "bearish_order_blocks": [], "bullish_fvgs": [], "bearish_fvgs": []},
        "premium_discount": {"status": "ok", "zone": "discount"},
    })
    monkeypatch.setattr(main, "analyze_strategy_context", lambda rows, candle_time: {
        "trend_strength": {"status": "ok", "label": "normal"},
        "volatility_regime": {"status": "ok", "label": "normal", "atr_14": 2.0},
        "news_risk": {"status": "unavailable", "risk": "unknown", "reason": "Calendar not connected."},
    })
    monkeypatch.setattr(main, "analyze_multi_timeframe", lambda *args, **kwargs: {
        "status": "ok", "higher_timeframe_bias": "mixed", "lower_timeframe_bias": "mixed",
        "alignment": "conflict", "timeframes": {},
    })
    monkeypatch.setattr(main, "build_confluence_analysis", lambda *args: {
        "status": "ok", "scores": {"BUY": 1, "SELL": 0},
    })
    monkeypatch.setattr(main, "apply_master_decision", lambda signal, *args: signal)

    response = client.get("/api/v1/agents/analysis?symbol=XAUUSD&timeframe=H1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["summary"]["total"] == 12
    assert len(payload["agents"]) == 12
    assert payload["data_source"] == "test MT5 historical candles"
    assert payload["completed_candles"] == 80
    assert payload["latest_completed_candle_time"] == candles[-1]["time"]
    assert payload["historical_only"] is True
    assert payload["trade_ready"] is False
    assert payload["broker_execution"]["orders_enabled"] is False


def test_specialist_analysis_requires_minimum_completed_candles(monkeypatch):
    import app.main as main

    candles = [
        {"time": f"2026-12-01T{index:02d}:00:00+00:00",
         "open": 2000, "high": 2001, "low": 1999, "close": 2000}
        for index in range(20)
    ]
    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "source": "test MT5", "candles": candles,
    })
    monkeypatch.setattr(main, "get_tick", lambda symbol: (_ for _ in ()).throw(
        AssertionError("historical specialist analysis must not require a live tick")
    ))

    response = client.get("/api/v1/agents/analysis?symbol=XAUUSD&timeframe=H1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "insufficient_data"
    assert payload["completed_candles"] == 20
    assert payload["agents"] == []
    assert payload["trade_ready"] is False
    assert payload["broker_execution"]["orders_enabled"] is False


def test_specialist_analysis_endpoint_reports_unavailable_without_mt5(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "not_connected", "message": "MT5 terminal is not connected."
    })

    response = client.get("/api/v1/agents/analysis?symbol=XAUUSD&timeframe=M15")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert payload["agents"] == []
    assert payload["master_controller"]["broker_execution"] is False



def test_btc_signal_endpoint_uses_independent_strategy(monkeypatch):
    import app.main as main

    candles = [
        {"time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
         "open": 90000 + index * 10, "high": 90020 + index * 10,
         "low": 89990 + index * 10, "close": 90010 + index * 10}
        for index in range(80)
    ]
    monkeypatch.setattr(main, "get_tick", lambda symbol: {
        "status": "ok", "symbol": symbol, "age_seconds": 1,
        "broker_execution": {"enabled": False, "orders_enabled": False},
    })
    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "symbol": symbol, "timeframe": timeframe,
        "source": "test MT5", "candles": candles,
    })
    # BTC signal routes use Binance providers, not the MT5 tick/candle helpers.
    monkeypatch.setattr(main, "get_binance_ticker", lambda: {
        "status": "ok", "symbol": "BTCUSDT", "price": 90000,
        "age_seconds": 1,
        "broker_execution": {"enabled": False, "orders_enabled": False},
    })
    monkeypatch.setattr(main, "get_binance_candles", lambda timeframe, count: {
        "status": "ok", "symbol": "BTCUSDT", "timeframe": timeframe,
        "source": "test Binance", "candles": candles,
    })
    monkeypatch.setattr(main, "generate_btc_signal", lambda rows: {
        "status": "no_trade", "direction": "WAIT",
        "reason": "BTC strategy test result", "entry": None,
        "stop_loss": None, "take_profits": [], "confidence": 0,
        "risk_reward": None, "method": "BTC breakout strategy",
        "indicators": {},
    })

    response = client.get("/api/v1/signals/latest?symbol=BTCUSD.&timeframe=M15")

    assert response.status_code == 200
    payload = response.json()
    assert payload["symbol"] == "BTCUSD."
    assert payload["signal"]["method"] == "BTC breakout strategy"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_btc_candles_endpoint_uses_binance_provider(monkeypatch):
    import app.main as main

    expected = {
        "status": "ok", "symbol": "BTCUSDT", "timeframe": "M15",
        "source": "Binance Spot public API", "count": 1, "candles": [],
    }
    captured = {}
    def fake_binance(timeframe, count):
        captured.update(timeframe=timeframe, count=count)
        return expected
    monkeypatch.setattr(main, "get_binance_candles", fake_binance)

    response = client.get("/api/v1/market-data/candles?symbol=BTCUSDT&timeframe=M15&count=25")

    assert response.status_code == 200
    assert response.json() == expected
    assert captured == {"timeframe": "M15", "count": 25}


def test_btc_tick_endpoint_uses_binance_public_ticker(monkeypatch):
    import app.main as main

    expected = {
        "status": "ok", "symbol": "BTCUSDT", "price": 42545.62,
        "source": "Binance Spot public API",
    }
    monkeypatch.setattr(main, "get_binance_ticker", lambda: expected)

    response = client.get("/api/v1/market-data/tick?symbol=BTCUSDT")

    assert response.status_code == 200
    assert response.json() == expected


def test_btc_backtest_endpoint_uses_binance_spot_and_never_enables_orders(monkeypatch):
    import app.main as main

    candles = [
        {"time": f"2026-12-01T00:{i:02d}:00+00:00", "open": 90000+i,
         "high": 90005+i, "low": 89995+i, "close": 90001+i}
        for i in range(80)
    ]
    monkeypatch.setattr(main, "get_binance_candles", lambda timeframe, count: {
        "status": "ok", "source": "Binance Spot public API",
        "count": len(candles), "candles": candles,
    })
    response = client.get("/api/v1/backtesting/btc?timeframe=M15&count=80")
    assert response.status_code == 200
    payload = response.json()
    assert payload["symbol"] == "BTCUSDT"
    assert payload["data_source"]["provider"] == "Binance Spot public API"
    assert payload["broker_execution"]["orders_enabled"] is False



def test_risk_guard_api_exposes_and_toggles_persistent_kill_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("RISK_GUARD_DB_PATH", str(tmp_path / "api-guard.sqlite3"))
    status = client.get("/api/v1/risk/guard")
    assert status.status_code == 200
    assert status.json()["kill_switch_enabled"] is False

    enabled = client.post("/api/v1/risk/guard/kill-switch", json={"enabled": True})
    assert enabled.status_code == 200
    assert enabled.json()["kill_switch_enabled"] is True

    disabled = client.post("/api/v1/risk/guard/kill-switch", json={"enabled": False})
    assert disabled.status_code == 200
    assert disabled.json()["kill_switch_enabled"] is False


def test_risk_guard_api_rejects_non_boolean_kill_switch_value():
    response = client.post("/api/v1/risk/guard/kill-switch", json={"enabled": "yes"})
    assert response.status_code == 422


def test_latest_gold_signal_fails_closed_when_account_risk_is_unavailable(monkeypatch):
    import app.main as main

    # Supply a fresh quote so this test reaches the account-risk gate rather than
    # depending on the developer machine's live MT5 terminal state.
    monkeypatch.setattr(main, "get_tick", lambda symbol: {
        "status": "ok", "symbol": symbol, "bid": 2000.0, "ask": 2000.2,
        "age_seconds": 1, "max_age_seconds": 120,
    })
    monkeypatch.setattr(main, "get_account_snapshot", lambda: {
        "status": "not_connected", "message": "MT5 offline"
    })
    response = client.get("/api/v1/signals/latest?symbol=XAUUSD&timeframe=M15")
    assert response.status_code == 200
    payload = response.json()
    assert payload["signal"]["direction"] == "WAIT"
    assert payload["signal"]["entry"] is None
    assert "account snapshot unavailable" in payload["signal"]["reason"].lower()


def test_market_data_structure_returns_completed_candle_smc_without_live_tick(monkeypatch):
    import app.main as main

    candles = []
    for index in range(32):
        base = 2300 + (index % 8) * 0.4
        candles.append({
            "time": f"2026-12-01T00:{index:02d}:00+00:00",
            "open": base,
            "high": base + 1.0 + (index % 3) * 0.1,
            "low": base - 1.0 - (index % 2) * 0.1,
            "close": base + (0.25 if index % 2 else -0.2),
            "tick_volume": 100,
            "spread": 15,
            "real_volume": 0,
        })
    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "source": "test MT5", "candles": candles,
    })
    monkeypatch.setattr(main, "get_tick", lambda symbol: (_ for _ in ()).throw(
        AssertionError("historical SMC endpoint must not require a live tick")
    ))

    response = client.get("/api/v1/market-data/structure?symbol=XAUUSD&timeframe=M15&count=100")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["source"] == "test MT5"
    assert payload["completed_candles"] == 32
    assert payload["latest_completed_candle_time"] == candles[-1]["time"]
    assert payload["structure"]["status"] == "ok"
    assert payload["liquidity"]["status"] == "ok"
    assert payload["zones"]["status"] == "ok"
    assert payload["premium_discount"]["status"] == "ok"
    assert payload["historical_only"] is True
    assert payload["trade_ready"] is False
    assert payload["broker_execution"]["orders_enabled"] is False


def test_market_data_structure_fails_closed_with_too_few_completed_candles(monkeypatch):
    import app.main as main

    candles = [
        {"time": f"2026-12-01T00:{index:02d}:00+00:00",
         "open": 2000, "high": 2001, "low": 1999, "close": 2000}
        for index in range(10)
    ]
    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "source": "test MT5", "candles": candles,
    })

    response = client.get("/api/v1/market-data/structure?symbol=XAUUSD&timeframe=M15")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "insufficient_data"
    assert payload["completed_candles"] == 10
    assert payload["trade_ready"] is False

def test_market_data_diagnostics_separates_terminal_candles_and_live_quote(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import app.main as main

    candle_time = (datetime.now(timezone.utc) - timedelta(hours=4)).isoformat()
    captured = {}
    def fake_get_candles(symbol, timeframe, count):
        captured.update(symbol=symbol, timeframe=timeframe, count=count)
        return {
            "status": "ok", "source": "MetaTrader 5 terminal", "count": 1,
            "candles": [{
                "time": candle_time, "open": 2300.0, "high": 2310.0,
                "low": 2290.0, "close": 2305.0,
            }],
        }
    monkeypatch.setattr(main, "connection_status", lambda: {
        "status": "connected", "connected": True, "provider": "MetaTrader 5"
    })
    monkeypatch.setattr(main, "get_candles", fake_get_candles)
    monkeypatch.setattr(main, "get_tick", lambda symbol: {
        "status": "stale", "message": "MT5 quote is stale.",
        "age_seconds": 14400,
    })

    response = client.get("/api/v1/market-data/diagnostics?symbol=XAUUSD&timeframe=H1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["terminal"]["status"] == "connected"
    assert payload["historical_candles"]["status"] == "available"
    assert payload["historical_candles"]["freshness"] == "stale"
    assert payload["historical_candles"]["count"] == 1
    assert payload["historical_candles"]["requested_count"] == 200
    assert payload["historical_candles"]["returned_candle_count"] == 1
    assert payload["historical_candles"]["completed_candle_count"] == 1
    assert payload["historical_candles"]["forming_candle_excluded"] is False
    assert captured == {"symbol": "XAUUSD", "timeframe": "H1", "count": 200}
    assert payload["live_quote"]["status"] == "stale"
    assert payload["broker_execution"]["enabled"] is False
    assert payload["broker_execution"]["orders_enabled"] is False


def test_market_data_diagnostics_rejects_unsupported_timeframe():
    response = client.get("/api/v1/market-data/diagnostics?symbol=XAUUSD&timeframe=M30X")

    assert response.status_code == 422




def test_research_knowledge_endpoint_returns_xauusd_source_attributed_hypotheses():
    response = client.get("/api/v1/research/knowledge")

    assert response.status_code == 200
    payload = response.json()
    assert payload["market_scope"] == ["XAUUSD"]
    assert payload["concept_count"] >= 5
    assert payload["policy"]["broker_execution"]["enabled"] is False
    assert payload["policy"]["broker_execution"]["orders_enabled"] is False
    assert any(item["category"] == "breakout" for item in payload["concepts"])
    assert all(item["source_references"] for item in payload["concepts"])
