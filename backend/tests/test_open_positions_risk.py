from types import SimpleNamespace

from app import mt5_market_data


class FakeMT5:
    POSITION_TYPE_BUY = 0
    POSITION_TYPE_SELL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1

    def __init__(self, positions):
        self._positions = positions

    def account_info(self):
        return SimpleNamespace(currency="USD")

    def positions_get(self):
        return self._positions

    def order_calc_profit(self, order_type, symbol, volume, entry, stop):
        direction = 1 if order_type == self.ORDER_TYPE_BUY else -1
        return (stop - entry) * volume * 100 * direction

    def last_error(self):
        return (0, "ok")


def test_open_positions_reports_broker_calculated_stop_risk(monkeypatch):
    fake = FakeMT5([
        SimpleNamespace(ticket=7, symbol="XAUUSD", type=0, volume=0.1,
                        price_open=4000.0, sl=3990.0, tp=4020.0, profit=5.0)
    ])
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    monkeypatch.setattr(mt5_market_data, "_ensure_initialized", lambda _mt5: True)

    result = mt5_market_data.get_open_positions_snapshot()

    assert result["status"] == "ok"
    assert result["count"] == 1
    assert result["known_stop_loss_risk"] == 100.0
    assert result["unknown_risk_positions"] == 0
    assert result["positions"][0]["risk_status"] == "estimated_to_stop_loss"
    assert result["broker_execution"]["orders_enabled"] is False


def test_open_positions_never_treats_missing_stop_as_zero_risk(monkeypatch):
    fake = FakeMT5([
        SimpleNamespace(ticket=8, symbol="XAUUSD", type=1, volume=0.1,
                        price_open=4000.0, sl=0.0, tp=3980.0, profit=-2.0)
    ])
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    monkeypatch.setattr(mt5_market_data, "_ensure_initialized", lambda _mt5: True)

    result = mt5_market_data.get_open_positions_snapshot()

    assert result["status"] == "ok"
    assert result["known_stop_loss_risk"] == 0.0
    assert result["unknown_risk_positions"] == 1
    assert result["positions"][0]["risk_to_stop_loss"] is None
    assert result["positions"][0]["risk_status"] == "unprotected_stop_missing"


def test_open_positions_fails_closed_when_positions_api_returns_none(monkeypatch):
    fake = FakeMT5(None)
    monkeypatch.setattr(mt5_market_data, "_load_mt5", lambda: fake)
    monkeypatch.setattr(mt5_market_data, "_ensure_initialized", lambda _mt5: True)

    result = mt5_market_data.get_open_positions_snapshot()

    assert result["status"] == "positions_unavailable"
    assert result["positions"] == []
