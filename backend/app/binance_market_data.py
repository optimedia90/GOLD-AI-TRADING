"""Read-only Binance Spot public market-data adapter for BTCUSDT."""
from __future__ import annotations
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from datetime import datetime, timezone
from threading import Lock
from time import monotonic
from math import isfinite

BASE_URL = "https://data-api.binance.vision/api/v3"
# The browser polls the read-only quote endpoint four times per second. Reuse
# one exchange response briefly so we do not make a new outbound HTTP request
# for every browser poll or exhaust the public API during dashboard use.
_TICKER_CACHE_TTL_SECONDS = 0.4
_ticker_cache_lock = Lock()
_ticker_cache: dict | None = None
_ticker_cache_at = 0.0
INTERVALS = {"M1":"1m","M5":"5m","M15":"15m","M30":"30m","H1":"1h","H4":"4h","D1":"1d"}

def _request(path: str, params: dict) -> object:
    request = Request(BASE_URL + path + "?" + urlencode(params),
                      headers={"Accept":"application/json","User-Agent":"GoldAITrading/1.0"})
    try:
        with urlopen(request, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise RuntimeError(f"Binance market-data request failed: {exc}") from exc

def get_binance_ticker() -> dict:
    global _ticker_cache, _ticker_cache_at
    now = monotonic()
    with _ticker_cache_lock:
        if _ticker_cache is not None and now - _ticker_cache_at < _TICKER_CACHE_TTL_SECONDS:
            return dict(_ticker_cache)
        try:
            payload = _request("/ticker/price", {"symbol":"BTCUSDT"})
            price = float(payload["price"])
            if not (price > 0):
                raise ValueError("Binance returned a non-positive BTC price.")
            result = {"status":"ok","symbol":"BTCUSDT","price":price,
                      "source":"Binance Spot public API",
                      "broker_execution":{"enabled":False,"orders_enabled":False,"mode":"read_only"}}
            _ticker_cache = result
            _ticker_cache_at = monotonic()
            return dict(result)
        except (RuntimeError, KeyError, TypeError, ValueError) as exc:
            return {"status":"unavailable","symbol":"BTCUSDT","message":str(exc),
                    "source":"Binance Spot public API",
                    "broker_execution":{"enabled":False,"orders_enabled":False,"mode":"read_only"}}

def get_binance_candles(timeframe: str, count: int = 200) -> dict:
    interval = INTERVALS.get(timeframe.upper())
    if not interval:
        return {"status":"unsupported_timeframe","symbol":"BTCUSDT","timeframe":timeframe,
                "candles":[],"message":f"Unsupported Binance timeframe: {timeframe}"}
    try:
        rows = _request("/klines", {"symbol":"BTCUSDT","interval":interval,"limit":min(max(int(count),1),500)})
        candles = []
        previous_timestamp = None
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) < 9:
                raise ValueError("Binance returned a malformed kline row.")
            stamp = int(row[0])
            ohlc = {
                "open": float(row[1]), "high": float(row[2]),
                "low": float(row[3]), "close": float(row[4]),
            }
            if not all(isfinite(value) and value > 0 for value in ohlc.values()):
                raise ValueError("Binance returned non-finite or non-positive OHLC values.")
            if ohlc["high"] < max(ohlc["open"], ohlc["close"], ohlc["low"]):
                raise ValueError("Binance returned inconsistent candle high.")
            if ohlc["low"] > min(ohlc["open"], ohlc["close"], ohlc["high"]):
                raise ValueError("Binance returned inconsistent candle low.")
            if previous_timestamp is not None and stamp <= previous_timestamp:
                raise ValueError("Binance candles are not strictly chronological.")
            previous_timestamp = stamp
            candles.append({
                "time":datetime.fromtimestamp(stamp/1000,tz=timezone.utc).isoformat(),
                **ohlc,
                "tick_volume":float(row[5]),"volume":float(row[5]),"spread":0.0,
                "close_time":datetime.fromtimestamp(int(row[6])/1000,tz=timezone.utc).isoformat(),
                "trade_count":int(row[8]),
            })
        return {"status":"ok" if candles else "empty","symbol":"BTCUSDT","timeframe":timeframe.upper(),
                "source":"Binance Spot public API","count":len(candles),"candles":candles,
                "broker_execution":{"enabled":False,"orders_enabled":False,"mode":"read_only"}}
    except (RuntimeError, KeyError, TypeError, ValueError, IndexError) as exc:
        return {"status":"unavailable","symbol":"BTCUSDT","timeframe":timeframe.upper(),
                "source":"Binance Spot public API","count":0,"candles":[],"message":str(exc),
                "broker_execution":{"enabled":False,"orders_enabled":False,"mode":"read_only"}}
