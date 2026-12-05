from app import binance_market_data as provider


def test_binance_candles_normalize_public_klines(monkeypatch):
    row = [1796466600000, "43658.89", "44909.43", "42021.81", "44409.00",
           "12.5", 1796467499999, "100", 42, "6", "50", "0"]
    monkeypatch.setattr(provider, "_request", lambda path, params: [row])
    result = provider.get_binance_candles("M15", 200)
    assert result["status"] == "ok"
    assert result["symbol"] == "BTCUSDT"
    assert result["source"] == "Binance Spot public API"
    assert result["candles"][0]["open"] == 43658.89
    assert result["candles"][0]["tick_volume"] == 12.5
    assert result["broker_execution"]["orders_enabled"] is False


def test_binance_candles_return_unavailable_on_provider_error(monkeypatch):
    def fail(*args):
        raise RuntimeError("offline")
    monkeypatch.setattr(provider, "_request", fail)
    result = provider.get_binance_candles("M15", 200)
    assert result["status"] == "unavailable"
    assert result["candles"] == []


def test_binance_ticker_returns_public_price(monkeypatch):
    monkeypatch.setattr(provider, "_request", lambda *args: {"symbol": "BTCUSDT", "price": "42545.62"})
    result = provider.get_binance_ticker()
    assert result["status"] == "ok"
    assert result["price"] == 42545.62
    assert result["broker_execution"]["orders_enabled"] is False



def test_binance_ticker_reuses_short_lived_cache(monkeypatch):
    calls = []
    provider._ticker_cache = None
    provider._ticker_cache_at = 0.0

    def fake_request(*args):
        calls.append(args)
        return {"symbol": "BTCUSDT", "price": "42545.62"}

    monkeypatch.setattr(provider, "_request", fake_request)
    first = provider.get_binance_ticker()
    second = provider.get_binance_ticker()

    assert first["price"] == second["price"] == 42545.62
    assert len(calls) == 1

    # Leave no cached test quote for other tests in this process.
    provider._ticker_cache = None
    provider._ticker_cache_at = 0.0
