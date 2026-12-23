from datetime import datetime, timezone
from types import SimpleNamespace

from app import mt5_market_data


def test_historical_loader_rejects_naive_datetime():
    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15", datetime(2025, 1, 1), datetime(2025, 1, 2, tzinfo=timezone.utc)
    )

    assert result["status"] == "invalid_date_range"


def test_historical_loader_rejects_reversed_date_range():
    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15",
        datetime(2025, 1, 2, tzinfo=timezone.utc),
        datetime(2025, 1, 1, tzinfo=timezone.utc),
    )

    assert result["status"] == "invalid_date_range"


def test_historical_loader_sorts_and_deduplicates_mt5_rates(monkeypatch):
    rates = [
        {"time": 1735689660, "open": 2, "high": 3, "low": 1, "close": 2.5, "tick_volume": 20, "spread": 10, "real_volume": 0},
        {"time": 1735689600, "open": 1, "high": 2, "low": 0.5, "close": 1.5, "tick_volume": 10, "spread": 8, "real_volume": 0},
        {"time": 1735689600, "open": 1, "high": 2, "low": 0.5, "close": 1.6, "tick_volume": 11, "spread": 8, "real_volume": 0},
    ]
    fake = SimpleNamespace(
        TIMEFRAME_M15=15,
        initialize=lambda: True,
        shutdown=lambda: None,
        symbol_select=lambda symbol, enabled: True,
        copy_rates_range=lambda *args: rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)

    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15",
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 1, 2, tzinfo=timezone.utc),
    )

    assert result["status"] == "ok"
    assert result["count"] == 2
    assert result["duplicate_candles_removed"] == 1
    assert result["candles"][0]["close"] == 1.6
    assert result["candles"][0]["time"] < result["candles"][1]["time"]
    assert result["timezone"] == "UTC"

def test_mt5_session_is_reused_between_market_requests(monkeypatch):
    calls = {"initialize": 0, "shutdown": 0, "candles": 0}
    rates = [{
        "time": 1735689600, "open": 1, "high": 2, "low": 0.5,
        "close": 1.5, "tick_volume": 10, "spread": 8, "real_volume": 0,
    }]
    fake = SimpleNamespace(
        TIMEFRAME_M1=1,
        initialize=lambda: calls.__setitem__("initialize", calls["initialize"] + 1) or True,
        shutdown=lambda: calls.__setitem__("shutdown", calls["shutdown"] + 1),
        symbol_select=lambda symbol, enabled: True,
        copy_rates_from_pos=lambda *args: calls.__setitem__("candles", calls["candles"] + 1) or rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    first = mt5_market_data.get_candles("XAUUSD", "M1", 2)
    second = mt5_market_data.get_candles("XAUUSD", "M1", 2)

    assert first["status"] == "ok"
    assert second["status"] == "ok"
    assert calls["initialize"] == 1
    assert calls["candles"] == 2
    assert calls["shutdown"] == 0

    mt5_market_data._shutdown_mt5()
    assert calls["shutdown"] == 1




def test_symbol_specification_derives_conservative_point_value(monkeypatch):
    info = SimpleNamespace(
        point=0.01, trade_tick_size=0.01, trade_tick_value=1.0,
        trade_tick_value_profit=1.0, trade_tick_value_loss=1.2,
        digits=2, volume_min=0.01, volume_max=100.0, volume_step=0.01,
        trade_contract_size=100.0, currency_base="XAU", currency_profit="USD",
        currency_margin="USD", trade_mode=4,
    )
    fake = SimpleNamespace(
        initialize=lambda: True, symbol_select=lambda symbol, enabled: True,
        symbol_info=lambda symbol: info, last_error=lambda: (0, "ok"), shutdown=lambda: None,
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_symbol_specification("XAUUSD")

    assert result["status"] == "ok"
    assert result["value_per_point_per_lot"] == 1.2
    assert result["volume_step"] == 0.01
    assert result["currency_profit"] == "USD"
    assert result["broker_execution"]["orders_enabled"] is False
    mt5_market_data._shutdown_mt5()


def test_account_snapshot_includes_utc_daily_realized_and_floating_pnl(monkeypatch):
    from types import SimpleNamespace

    account = SimpleNamespace(
        balance=990.0, equity=1002.0, profit=12.0, margin=50.0,
        margin_free=952.0, margin_level=2004.0, currency="USD",
        server="Demo", leverage=500,
    )
    deals = [
        SimpleNamespace(type=0, profit=-8.0, commission=-1.0, swap=0.0, fee=0.0),
        SimpleNamespace(type=1, profit=3.0, commission=-0.5, swap=0.0, fee=0.0),
    ]
    fake = SimpleNamespace(
        initialize=lambda: True,
        account_info=lambda: account,
        history_deals_get=lambda start, end: deals,
        last_error=lambda: (0, "ok"),
        shutdown=lambda: None,
        DEAL_TYPE_BUY=0, DEAL_TYPE_SELL=1, DEAL_TYPE_BALANCE=2,
        DEAL_TYPE_CREDIT=3, DEAL_TYPE_CHARGE=4, DEAL_TYPE_CORRECTION=5,
        DEAL_TYPE_BONUS=6, DEAL_TYPE_COMMISSION=7, DEAL_TYPE_COMMISSION_DAILY=8,
        DEAL_TYPE_COMMISSION_MONTHLY=9, DEAL_TYPE_COMMISSION_AGENT_DAILY=10,
        DEAL_TYPE_COMMISSION_AGENT_MONTHLY=11, DEAL_TYPE_INTEREST=12,
        DEAL_TYPE_BUY_CANCELED=13, DEAL_TYPE_SELL_CANCELED=14,
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_account_snapshot()

    assert result["status"] == "ok"
    assert result["daily_realized_pnl"] == -6.5
    assert result["daily_total_pnl"] == 5.5
    assert result["day_start_balance_estimate"] == 996.5
    assert result["daily_loss_percent_estimate"] == 0.0
    assert result["daily_deals_count"] == 2
    assert result["daily_pnl_timezone"] == "UTC"
    assert result["broker_execution"]["orders_enabled"] is False
    mt5_market_data._shutdown_mt5()


def test_account_snapshot_excludes_balance_deposit_from_trading_pnl(monkeypatch):
    from types import SimpleNamespace

    account = SimpleNamespace(
        balance=100000.0, equity=100000.0, profit=0.0, margin=0.0,
        margin_free=100000.0, margin_level=0.0, currency="USD",
        server="Demo", leverage=100,
    )
    deals = [SimpleNamespace(type=2, profit=100000.0, commission=0.0, swap=0.0, fee=0.0)]
    fake = SimpleNamespace(
        initialize=lambda: True,
        account_info=lambda: account,
        history_deals_get=lambda start, end: deals,
        last_error=lambda: (0, "ok"),
        shutdown=lambda: None,
        DEAL_TYPE_BUY=0, DEAL_TYPE_SELL=1, DEAL_TYPE_BALANCE=2,
        DEAL_TYPE_CREDIT=3, DEAL_TYPE_CHARGE=4, DEAL_TYPE_CORRECTION=5,
        DEAL_TYPE_BONUS=6, DEAL_TYPE_COMMISSION=7, DEAL_TYPE_COMMISSION_DAILY=8,
        DEAL_TYPE_COMMISSION_MONTHLY=9, DEAL_TYPE_COMMISSION_AGENT_DAILY=10,
        DEAL_TYPE_COMMISSION_AGENT_MONTHLY=11, DEAL_TYPE_INTEREST=12,
        DEAL_TYPE_BUY_CANCELED=13, DEAL_TYPE_SELL_CANCELED=14,
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_account_snapshot()

    assert result["status"] == "ok"
    assert result["daily_deals_count"] == 1
    assert result["daily_trading_deals_count"] == 0
    assert result["daily_realized_pnl"] == 0.0
    assert result["daily_total_pnl"] == 0.0
    assert result["day_start_balance_estimate"] == 100000.0
    assert result["daily_loss_percent_estimate"] == 0.0
    assert result["broker_execution"]["orders_enabled"] is False
    mt5_market_data._shutdown_mt5()


def test_mt5_reinitializes_after_terminal_disconnect(monkeypatch):
    state = {"connected": True, "initialize": 0, "shutdown": 0}
    def initialize():
        state["initialize"] += 1
        if state["initialize"] >= 2:
            state["connected"] = True
        return True
    fake = SimpleNamespace(
        initialize=initialize,
        terminal_info=lambda: SimpleNamespace(connected=state["connected"]),
        shutdown=lambda: state.__setitem__("shutdown", state["shutdown"] + 1),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    assert mt5_market_data._ensure_initialized(fake) is True
    state["connected"] = False
    assert mt5_market_data._ensure_initialized(fake) is True
    assert state["initialize"] == 2
    assert state["shutdown"] == 1
    mt5_market_data._shutdown_mt5()


def test_connection_status_never_reports_connected_when_terminal_flag_is_false(monkeypatch):
    fake = SimpleNamespace(
        initialize=lambda: True,
        terminal_info=lambda: SimpleNamespace(connected=False),
        account_info=lambda: SimpleNamespace(server="Demo"),
        last_error=lambda: (10004, "No connection"),
        shutdown=lambda: None,
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.connection_status()

    assert result["status"] == "not_connected"
    assert result["connected"] is False
    mt5_market_data._shutdown_mt5()


def test_broker_native_position_size_uses_account_currency_and_rounds_down(monkeypatch):
    account = SimpleNamespace(equity=1000.0, currency="USDT")
    info = SimpleNamespace(volume_min=0.01, volume_max=10.0, volume_step=0.01)
    fake = SimpleNamespace(
        ORDER_TYPE_BUY=0,
        initialize=lambda: True,
        symbol_select=lambda symbol, enabled: True,
        account_info=lambda: account,
        symbol_info=lambda symbol: info,
        order_calc_profit=lambda order_type, symbol, volume, entry, stop: -10.0 * volume,
        last_error=lambda: (0, "ok"),
        shutdown=lambda: None,
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.calculate_position_size("XAUUSD", "BUY", 4000.0, 3990.0, 1.0)

    assert result["status"] == "ok"
    assert result["account_currency"] == "USDT"
    assert result["risk_budget"] == 10.0
    assert result["recommended_volume_lots"] == 1.0
    assert result["estimated_risk_amount"] == 10.0
    assert result["broker_execution"]["orders_enabled"] is False
    mt5_market_data._shutdown_mt5()


def test_broker_native_position_size_rejects_wrong_side_stop_without_mt5(monkeypatch):
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: None)

    result = mt5_market_data.calculate_position_size("XAUUSD", "BUY", 4000.0, 4001.0, 1.0)

    assert result["status"] == "invalid_stop"


def test_mt5_retries_after_initialize_succeeds_but_terminal_is_disconnected(monkeypatch):
    state = {"connected": False, "initialize": 0, "shutdown": 0}

    def initialize():
        state["initialize"] += 1
        if state["initialize"] == 2:
            state["connected"] = True
        return True

    fake = SimpleNamespace(
        initialize=initialize,
        terminal_info=lambda: SimpleNamespace(connected=state["connected"]),
        shutdown=lambda: state.__setitem__("shutdown", state["shutdown"] + 1),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    # A successful initialize() is not enough if the broker connection is down.
    assert mt5_market_data._ensure_initialized(fake) is False
    assert mt5_market_data._mt5_initialized is False
    assert state["shutdown"] == 1

    # The next request must perform a fresh initialize() and can recover.
    assert mt5_market_data._ensure_initialized(fake) is True
    assert state["initialize"] == 2
    assert state["shutdown"] == 1

    mt5_market_data._shutdown_mt5()


def test_live_candles_are_sorted_and_duplicate_timestamps_use_latest_rate(monkeypatch):
    rates = [
        {"time": 1735689660, "open": 2, "high": 4, "low": 1, "close": 3, "tick_volume": 20, "spread": 10, "real_volume": 0},
        {"time": 1735689600, "open": 1, "high": 3, "low": 0.5, "close": 2, "tick_volume": 10, "spread": 8, "real_volume": 0},
        {"time": 1735689600, "open": 1, "high": 3, "low": 0.5, "close": 2.5, "tick_volume": 11, "spread": 8, "real_volume": 0},
    ]
    fake = SimpleNamespace(
        TIMEFRAME_M1=1, initialize=lambda: True, shutdown=lambda: None,
        terminal_info=lambda: SimpleNamespace(connected=True),
        symbol_select=lambda symbol, enabled: True,
        copy_rates_from_pos=lambda *args: rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_candles("XAUUSD", "M1", 10)

    assert result["status"] == "ok"
    assert result["count"] == 2
    assert result["candles"][0]["close"] == 2.5
    assert result["candles"][0]["time"] < result["candles"][1]["time"]
    mt5_market_data._shutdown_mt5()


def test_live_candles_reject_inconsistent_ohlc(monkeypatch):
    rates = [{
        "time": 1735689600, "open": 1, "high": 1.5, "low": 0.5,
        "close": 2, "tick_volume": 10, "spread": 8, "real_volume": 0,
    }]
    fake = SimpleNamespace(
        TIMEFRAME_M1=1, initialize=lambda: True, shutdown=lambda: None,
        terminal_info=lambda: SimpleNamespace(connected=True),
        symbol_select=lambda symbol, enabled: True,
        copy_rates_from_pos=lambda *args: rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_candles("XAUUSD", "M1", 10)

    assert result["status"] == "invalid_data"
    assert result["candles"] == []
    mt5_market_data._shutdown_mt5()


def test_live_candles_reject_non_finite_ohlc(monkeypatch):
    rates = [{
        "time": 1735689600, "open": 1, "high": float("nan"), "low": 0.5,
        "close": 1.2, "tick_volume": 10, "spread": 8, "real_volume": 0,
    }]
    fake = SimpleNamespace(
        TIMEFRAME_M1=1, initialize=lambda: True, shutdown=lambda: None,
        terminal_info=lambda: SimpleNamespace(connected=True),
        symbol_select=lambda symbol, enabled: True,
        copy_rates_from_pos=lambda *args: rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_candles("XAUUSD", "M1", 10)

    assert result["status"] == "invalid_data"
    assert result["candles"] == []
    mt5_market_data._shutdown_mt5()

def _fake_tick_terminal(timestamp_seconds):
    tick = SimpleNamespace(
        bid=3770.0, ask=3770.15, last=0.0,
        time=int(timestamp_seconds),
        time_msc=int(timestamp_seconds * 1000),
    )
    return SimpleNamespace(
        initialize=lambda: True,
        terminal_info=lambda: SimpleNamespace(connected=True),
        symbol_select=lambda symbol, enabled: True,
        symbol_info_tick=lambda symbol: tick,
        last_error=lambda: (0, "ok"),
        shutdown=lambda: None,
    )


def test_tick_timestamp_offset_is_explicit_and_restores_freshness(monkeypatch):
    monkeypatch.delenv("MT5_SERVER_UTC_OFFSET_SECONDS", raising=False)
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).timestamp()
    fake = _fake_tick_terminal(now + 7200)
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    monkeypatch.setenv("MT5_TICK_TIMESTAMP_OFFSET_SECONDS", "-7200")
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_tick("XAUUSD")

    assert result["status"] == "ok"
    assert result["timestamp_offset_seconds"] == -7200
    assert result["age_seconds"] >= 0
    assert result["age_seconds"] <= 120
    assert result["broker_execution"]["orders_enabled"] is False
    mt5_market_data._shutdown_mt5()


def test_tick_future_timestamp_remains_blocked_without_explicit_offset(monkeypatch):
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).timestamp()
    fake = _fake_tick_terminal(now + 7200)
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    monkeypatch.delenv("MT5_TICK_TIMESTAMP_OFFSET_SECONDS", raising=False)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_tick("XAUUSD")

    assert result["status"] == "stale"
    assert result["age_seconds"] < 0
    assert result["timestamp_offset_seconds"] == 0
    mt5_market_data._shutdown_mt5()


def test_tick_rejects_invalid_timestamp_offset_configuration(monkeypatch):
    monkeypatch.delenv("MT5_SERVER_UTC_OFFSET_SECONDS", raising=False)
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).timestamp()
    fake = _fake_tick_terminal(now)
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    monkeypatch.setenv("MT5_TICK_TIMESTAMP_OFFSET_SECONDS", "two-hours")
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_tick("XAUUSD")

    assert result["status"] == "configuration_error"
    assert "must be an integer" in result["message"]
    mt5_market_data._shutdown_mt5()



def test_historical_loader_fetches_long_ranges_in_bounded_chunks(monkeypatch):
    calls = []

    def copy_rates_range(symbol, timeframe, start, end):
        calls.append((start, end))
        stamp = int(start.timestamp()) + 60
        return [{
            "time": stamp, "open": 1.0, "high": 2.0, "low": 0.5,
            "close": 1.5, "tick_volume": 10, "spread": 8, "real_volume": 0,
        }]

    fake = SimpleNamespace(
        TIMEFRAME_M15=15,
        initialize=lambda: True,
        shutdown=lambda: None,
        symbol_select=lambda symbol, enabled: True,
        copy_rates_range=copy_rates_range,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15",
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 4, 5, tzinfo=timezone.utc),
    )

    assert result["status"] == "ok"
    assert len(calls) == 2
    assert result["chunks_requested"] == 2
    assert result["chunks_succeeded"] == 2
    assert result["count"] == 2
    assert result["candles"][0]["time"] < result["candles"][1]["time"]
    mt5_market_data._shutdown_mt5()


def test_historical_loader_fails_closed_when_any_chunk_fails(monkeypatch):
    calls = {"count": 0}

    def copy_rates_range(*args):
        calls["count"] += 1
        if calls["count"] == 2:
            return None
        return [{
            "time": 1735689660, "open": 1.0, "high": 2.0, "low": 0.5,
            "close": 1.5, "tick_volume": 10, "spread": 8, "real_volume": 0,
        }]

    fake = SimpleNamespace(
        TIMEFRAME_M15=15,
        initialize=lambda: True,
        shutdown=lambda: None,
        symbol_select=lambda symbol, enabled: True,
        copy_rates_range=copy_rates_range,
        last_error=lambda: (10004, "history unavailable"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15",
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 4, 5, tzinfo=timezone.utc),
    )

    assert result["status"] == "data_unavailable"
    assert result["candles"] == []
    assert result["chunks_requested"] == 2
    assert result["chunks_succeeded"] == 1
    mt5_market_data._shutdown_mt5()



def test_historical_loader_rejects_inconsistent_ohlc(monkeypatch):
    rates = [{
        "time": 1735689600, "open": 2.0, "high": 1.5, "low": 1.0,
        "close": 2.5, "tick_volume": 10, "spread": 8, "real_volume": 0,
    }]
    fake = SimpleNamespace(
        TIMEFRAME_H1=16385,
        initialize=lambda: True,
        shutdown=lambda: None,
        symbol_select=lambda symbol, enabled: True,
        copy_rates_range=lambda *args: rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "H1",
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 1, 2, tzinfo=timezone.utc),
    )

    assert result["status"] == "invalid_data"
    assert result["candles"] == []
    mt5_market_data._shutdown_mt5()


def test_historical_loader_rejects_non_finite_ohlc(monkeypatch):
    rates = [{
        "time": 1735689600, "open": 2.0, "high": float("inf"), "low": 1.0,
        "close": 2.5, "tick_volume": 10, "spread": 8, "real_volume": 0,
    }]
    fake = SimpleNamespace(
        TIMEFRAME_H1=16385,
        initialize=lambda: True,
        shutdown=lambda: None,
        symbol_select=lambda symbol, enabled: True,
        copy_rates_range=lambda *args: rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "H1",
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 1, 2, tzinfo=timezone.utc),
    )

    assert result["status"] == "invalid_data"
    assert result["candles"] == []
    mt5_market_data._shutdown_mt5()


def test_historical_loader_applies_verified_mt5_server_utc_offset(monkeypatch):
    rates = [{
        # Broker-server wall time: 2025-01-01 02:01:00 at UTC+2.
        "time": 1735696860, "open": 1.0, "high": 2.0, "low": 0.5,
        "close": 1.5, "tick_volume": 10, "spread": 8, "real_volume": 0,
    }]
    fake = SimpleNamespace(
        TIMEFRAME_M15=15,
        initialize=lambda: True,
        shutdown=lambda: None,
        symbol_select=lambda symbol, enabled: True,
        copy_rates_range=lambda *args: rates,
        last_error=lambda: (0, "ok"),
    )
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    monkeypatch.setenv("MT5_SERVER_UTC_OFFSET_SECONDS", "7200")
    mt5_market_data._mt5_module = None
    mt5_market_data._mt5_initialized = False

    result = mt5_market_data.get_historical_candles(
        "XAUUSD", "M15",
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 1, 2, tzinfo=timezone.utc),
    )

    assert result["status"] == "ok"
    assert result["candles"][0]["time"] == "2025-01-01T00:01:00+00:00"
    mt5_market_data._shutdown_mt5()


def test_nonpositive_ohlc_rejected_by_both_loaders(monkeypatch):
    for low in (0, -1):
        rates = [{"time": 1735689600, "open": 1, "high": 2, "low": low,
                  "close": 1.5, "tick_volume": 10, "spread": 8, "real_volume": 0}]
        fake = SimpleNamespace(
            TIMEFRAME_M1=1, TIMEFRAME_M15=15, initialize=lambda: True,
            shutdown=lambda: None, terminal_info=lambda: SimpleNamespace(connected=True),
            symbol_select=lambda *args: True, copy_rates_from_pos=lambda *args: rates,
            copy_rates_range=lambda *args: rates, last_error=lambda: (0, "ok"),
        )
        monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
        mt5_market_data._mt5_module = None
        mt5_market_data._mt5_initialized = False
        try:
            live = mt5_market_data.get_candles("XAUUSD", "M1", 10)
            historical = mt5_market_data.get_historical_candles(
                "XAUUSD", "M15", datetime(2025, 1, 1, tzinfo=timezone.utc),
                datetime(2025, 1, 2, tzinfo=timezone.utc))
            for result in (live, historical):
                assert result["status"] == "invalid_data"
                assert result["candles"] == []
        finally:
            mt5_market_data._shutdown_mt5()


def test_candle_timestamp_rejects_future_and_out_of_range(monkeypatch):
    monkeypatch.setenv("MT5_SERVER_UTC_OFFSET_SECONDS", "0")
    rates = [{"time": 4102444800, "open": 2, "high": 3, "low": 1,
              "close": 2, "tick_volume": 1, "spread": 1, "real_volume": 0}]
    fake = SimpleNamespace(TIMEFRAME_M1=1, initialize=lambda: True,
        shutdown=lambda: None, symbol_select=lambda *args: True,
        copy_rates_from_pos=lambda *args: rates, copy_rates_range=lambda *args: rates,
        last_error=lambda: (0, "ok"))
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    mt5_market_data._shutdown_mt5()
    try:
        assert mt5_market_data.get_candles("XAUUSD", "M1", 1)["status"] == "invalid_data"
        rates[0]["time"] = 1735689540
        result = mt5_market_data.get_historical_candles("XAUUSD", "M1",
            datetime(2025, 1, 1, tzinfo=timezone.utc), datetime(2025, 1, 2, tzinfo=timezone.utc))
        assert result["status"] == "invalid_data"
        assert result["candles"] == []
    finally:
        mt5_market_data._shutdown_mt5()


def test_tick_bounded_clock_skew(monkeypatch):
    from datetime import timedelta
    fixed = datetime(2025, 1, 1, tzinfo=timezone.utc)
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed
    monkeypatch.setattr(mt5_market_data, "datetime", FixedDatetime)
    monkeypatch.setenv("MT5_SERVER_UTC_OFFSET_SECONDS", "0")
    monkeypatch.setenv("MT5_TICK_TIMESTAMP_OFFSET_SECONDS", "0")
    for skew, expected in [(0.321, "ok"), (0.5, "ok"), (0.501, "stale"), (-121, "stale")]:
        fake = _fake_tick_terminal((fixed + timedelta(seconds=skew)).timestamp())
        monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
        mt5_market_data._shutdown_mt5()
        try:
            result = mt5_market_data.get_tick("XAUUSD")
            assert result["status"] == expected
            if expected == "ok":
                assert result["age_seconds"] == 0
                assert result["timestamp_skew_seconds"] > 0
            assert result["broker_execution"]["orders_enabled"] is False
        finally:
            mt5_market_data._shutdown_mt5()
