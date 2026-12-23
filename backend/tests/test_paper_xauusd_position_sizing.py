from datetime import datetime, timezone, timedelta
from types import SimpleNamespace

import pytest

from app import mt5_market_data


@pytest.fixture
def sizing_setup(monkeypatch):
    now = datetime.now(timezone.utc)

    quotes = {
        "XAUUSD": {
            "status": "ok",
            "age_seconds": 1,
            "time": now.isoformat(),
            "bid": 3000.0,
            "ask": 3000.2,
        },
        "AUDUSD": {
            "status": "ok",
            "age_seconds": 1,
            "time": now.isoformat(),
            "bid": 0.64,
            "ask": 0.6401,
        },
    }

    calls = []

    def calculator(order_type, symbol, volume, entry, stop):
        calls.append((order_type, symbol, volume, entry, stop))
        return -1000.0 * volume

    info = SimpleNamespace(
        trade_contract_size=100.0,
        currency_profit="USD",
        volume_min=0.01,
        volume_max=100.0,
        volume_step=0.01,
    )

    fake_mt5 = SimpleNamespace(
        ORDER_TYPE_BUY=0,
        ORDER_TYPE_SELL=1,
        account_info=lambda: SimpleNamespace(
            currency="USD",
            balance=100000.0,
            equity=100000.0,
        ),
        symbol_info=lambda symbol: info,
        order_calc_profit=calculator,
    )

    monkeypatch.setattr(
        mt5_market_data, "get_tick",
        lambda symbol: quotes[symbol],
    )
    monkeypatch.setattr(
        mt5_market_data, "_load_mt5",
        lambda: fake_mt5,
    )
    monkeypatch.setattr(
        mt5_market_data, "_ensure_initialized",
        lambda mt5: True,
    )

    return quotes, calls, fake_mt5


@pytest.mark.parametrize(
    ("direction", "entry", "stop", "expected_order"),
    [
        ("BUY", 3000.0, 2990.0, 0),
        ("SELL", 3000.0, 3010.0, 1),
    ],
)
def test_paper_sizing_respects_aud_risk_budget(
    sizing_setup, direction, entry, stop, expected_order
):
    quotes, calls, fake_mt5 = sizing_setup

    result = mt5_market_data.calculate_paper_xauusd_position_size(
        direction=direction,
        entry=entry,
        stop_loss=stop,
        paper_balance=10000.0,
        paper_currency="AUD",
        risk_percent=0.5,
    )

    assert result["status"] == "ok"
    assert result["symbol"] == "XAUUSD"
    assert result["direction"] == direction
    assert result["risk_budget_aud"] == 50.0
    assert result["estimated_risk_aud"] <= 50.0
    assert result["volume_lots"] == 0.03
    assert calls[0][0] == expected_order
    assert result["broker_execution"]["orders_enabled"] is False


def test_sizing_uses_paper_balance_not_mt5_equity(sizing_setup):
    result = mt5_market_data.calculate_paper_xauusd_position_size(
        "BUY", 3000.0, 2990.0, 10000.0, "AUD", 0.5
    )

    assert result["status"] == "ok"
    assert result["risk_budget_aud"] == 50.0


def test_sizing_blocks_unsynchronized_quotes(sizing_setup):
    quotes, calls, _ = sizing_setup

    quotes["AUDUSD"]["time"] = (
        datetime.now(timezone.utc) + timedelta(seconds=10)
    ).isoformat()

    result = mt5_market_data.calculate_paper_xauusd_position_size(
        "BUY", 3000.0, 2990.0, 10000.0, "AUD", 0.5
    )

    assert result["status"] == "blocked"
    assert "synchronized" in result["reason"].lower()
    assert calls == []


def test_sizing_blocks_when_minimum_lot_exceeds_risk_budget(sizing_setup):
    quotes, calls, fake_mt5 = sizing_setup

    fake_mt5.symbol_info = lambda symbol: SimpleNamespace(trade_contract_size=1000.0, currency_profit="USD", volume_min=0.01, volume_max=100.0, volume_step=0.01)
    fake_mt5.order_calc_profit = (
        lambda order_type, symbol, volume, entry, stop: -10000.0 * volume
    )

    result = mt5_market_data.calculate_paper_xauusd_position_size(
        "BUY", 3000.0, 2990.0, 10000.0, "AUD", 0.5
    )

    assert result["status"] == "blocked"
    assert "minimum" in result["reason"].lower()
    assert result["minimum_volume_risk_aud"] > 50.0


@pytest.mark.parametrize("bad_result", [None, 0.0, 10.0, float("nan")])
def test_sizing_blocks_invalid_minimum_volume_calculation(
    sizing_setup, bad_result
):
    quotes, calls, fake_mt5 = sizing_setup
    original_calculator = fake_mt5.order_calc_profit

    def invalid_minimum_calculator(order_type, symbol, volume, entry, stop):
        if volume == 0.01:
            return bad_result
        return original_calculator(
            order_type, symbol, volume, entry, stop
        )

    fake_mt5.order_calc_profit = invalid_minimum_calculator

    result = mt5_market_data.calculate_paper_xauusd_position_size(
        "BUY", 3000.0, 2990.0, 10000.0, "AUD", 0.5
    )

    assert result["status"] == "blocked"
    assert "minimum-volume" in result["reason"].lower()


@pytest.mark.parametrize("factor", [0.5, 2.0])
def test_sizing_blocks_independent_contract_mismatch(sizing_setup, factor):
    _, _, mt5 = sizing_setup
    mt5.order_calc_profit = lambda order_type, symbol, volume, entry, stop: -1000 * volume * factor
    result = mt5_market_data.calculate_paper_xauusd_position_size("BUY", 3000, 2990, 10000, "AUD", 0.5)
    assert result["status"] == "blocked"
    assert "disagrees" in result["reason"]


def test_sizing_blocks_final_volume_mismatch(sizing_setup):
    _, _, mt5 = sizing_setup
    mt5.order_calc_profit = lambda order_type, symbol, volume, entry, stop: -1000 * volume * (0.5 if volume == 0.03 else 1)
    result = mt5_market_data.calculate_paper_xauusd_position_size("BUY", 3000, 2990, 10000, "AUD", 0.5)
    assert result["status"] == "blocked"
    assert "final" in result["reason"]
