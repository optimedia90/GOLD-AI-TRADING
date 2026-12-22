from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app.main as main
import app.mt5_market_data as market_data

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def isolate_mt5_timestamp_offsets(monkeypatch):
    """Synthetic UTC ticks must not inherit live broker offsets."""
    monkeypatch.setenv("MT5_SERVER_UTC_OFFSET_SECONDS", "0")
    monkeypatch.setenv("MT5_TICK_TIMESTAMP_OFFSET_SECONDS", "0")


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)


def _install_fake_mt5(monkeypatch, *, bid=2000.0, ask=2000.2, age_seconds=30):
    fixed_now = FrozenDateTime.now(timezone.utc)
    quote_timestamp = fixed_now.timestamp() - age_seconds
    fake_mt5 = SimpleNamespace(
        symbol_select=lambda symbol, enabled: True,
        symbol_info_tick=lambda symbol: SimpleNamespace(
            bid=bid,
            ask=ask,
            last=0.0,
            time=int(quote_timestamp),
            time_msc=int(quote_timestamp * 1000),
        ),
    )
    monkeypatch.setattr(market_data, "_load_mt5", lambda: fake_mt5)
    monkeypatch.setattr(market_data, "_ensure_initialized", lambda mt5: True)
    monkeypatch.setattr(market_data, "datetime", FrozenDateTime)


def test_get_tick_accepts_quote_within_freshness_window(monkeypatch):
    _install_fake_mt5(monkeypatch, age_seconds=30)

    result = market_data.get_tick("XAUUSD")

    assert result["status"] == "ok"
    assert result["age_seconds"] == 30
    assert result["max_age_seconds"] == 120
    assert result["broker_execution"]["orders_enabled"] is False


def test_get_tick_rejects_quote_older_than_120_seconds(monkeypatch):
    _install_fake_mt5(monkeypatch, age_seconds=121)

    result = market_data.get_tick("XAUUSD")

    assert result["status"] == "stale"
    assert result["age_seconds"] == 121
    assert "Signal generation is blocked" in result["message"]


@pytest.mark.parametrize("skew", [0.1, 0.201, 0.489, 0.5])
def test_get_tick_accepts_small_future_clock_skew(monkeypatch, skew):
    _install_fake_mt5(monkeypatch, age_seconds=-skew)

    result = market_data.get_tick("XAUUSD")

    assert result["status"] == "ok"
    assert result["age_seconds"] == 0
    assert result["timestamp_skew_seconds"] == pytest.approx(skew, abs=0.002)
    assert result["future_skew_tolerance_seconds"] == 0.5


def test_get_tick_rejects_future_clock_skew_over_500ms(monkeypatch):
    _install_fake_mt5(monkeypatch, age_seconds=-0.501)

    result = market_data.get_tick("XAUUSD")

    assert result["status"] == "stale"
    assert result["timestamp_skew_seconds"] == pytest.approx(0.501, abs=0.002)


def test_get_tick_rejects_future_timestamp(monkeypatch):
    _install_fake_mt5(monkeypatch, age_seconds=-1)

    result = market_data.get_tick("XAUUSD")

    assert result["status"] == "stale"
    assert result["age_seconds"] == -1


@pytest.mark.parametrize(
    ("bid", "ask"),
    [
        (0.0, 2000.2),
        (2000.2, 2000.1),
    ],
)
def test_get_tick_rejects_invalid_bid_ask(monkeypatch, bid, ask):
    _install_fake_mt5(monkeypatch, bid=bid, ask=ask, age_seconds=10)

    result = market_data.get_tick("XAUUSD")

    assert result["status"] == "data_unavailable"
    assert "invalid bid/ask" in result["message"]


def test_latest_signal_returns_wait_without_processing_stale_quote(monkeypatch):
    monkeypatch.setattr(main, "get_tick", lambda symbol: {
        "status": "stale",
        "age_seconds": 121,
        "message": "stale test quote",
    })
    monkeypatch.setattr(
        main,
        "get_candles",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("Candles must not be fetched for a stale quote")
        ),
    )

    response = client.get("/api/v1/signals/latest?symbol=XAUUSD&timeframe=M15")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert payload["tick_status"] == "stale"
    assert payload["signal"]["direction"] == "WAIT"
    assert payload["signal"]["status"] == "no_trade"
    assert payload["broker_execution"]["orders_enabled"] is False


def test_agent_analysis_uses_historical_candles_without_checking_live_tick(monkeypatch):
    candles = [
        {
            "time": f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
            "open": 2000.0 + index,
            "high": 2001.0 + index,
            "low": 1999.0 + index,
            "close": 2000.5 + index,
        }
        for index in range(20)
    ]
    monkeypatch.setattr(main, "get_candles", lambda symbol, timeframe, count: {
        "status": "ok", "source": "test MT5 historical candles", "candles": candles,
    })
    monkeypatch.setattr(
        main,
        "get_tick",
        lambda symbol: (_ for _ in ()).throw(
            AssertionError("Historical specialist analysis must not request a live tick")
        ),
    )

    response = client.get("/api/v1/agents/analysis?symbol=XAUUSD&timeframe=M15")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "insufficient_data"
    assert payload["completed_candles"] == 20
    assert payload["historical_only"] is True
    assert payload["agents"] == []
    assert payload["master_controller"]["broker_execution"] is False


def test_tick_uses_canonical_server_offset_instead_of_legacy_tick_offset(monkeypatch):
    fixed_now = FrozenDateTime.now(timezone.utc)
    quote_timestamp = fixed_now.timestamp() + 7200
    fake_mt5 = SimpleNamespace(
        symbol_select=lambda symbol, enabled: True,
        symbol_info_tick=lambda symbol: SimpleNamespace(
            bid=2000.0, ask=2000.2, last=0.0,
            time=int(quote_timestamp), time_msc=int(quote_timestamp * 1000),
        ),
    )
    monkeypatch.setattr(market_data, "_load_mt5", lambda: fake_mt5)
    monkeypatch.setattr(market_data, "_ensure_initialized", lambda mt5: True)
    monkeypatch.setattr(market_data, "datetime", FrozenDateTime)
    monkeypatch.setenv("MT5_SERVER_UTC_OFFSET_SECONDS", "7200")
    monkeypatch.setenv("MT5_TICK_TIMESTAMP_OFFSET_SECONDS", "-3600")

    result = market_data.get_tick("XAUUSD")

    assert result["status"] == "ok"
    assert result["timestamp_offset_seconds"] == -7200
    assert result["age_seconds"] == 0
