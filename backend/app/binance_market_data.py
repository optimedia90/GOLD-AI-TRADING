"""Read-only Binance Spot public market-data adapter for BTCUSDT."""
from __future__ import annotations
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from datetime import datetime, timezone

BASE_URL = "https://data-api.binance.vision/api/v3"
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
    try:
        payload = _request("/ticker/price", {"symbol":"BTCUSDT"})
        return {"status":"ok","symbol":"BTCUSDT","price":float(payload["price"]),
                "source":"Binance Spot public API",
                "broker_execution":{"enabled":False,"orders_enabled":False,"mode":"read_only"}}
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
        for row in rows:
            candles.append({
                "time":datetime.fromtimestamp(int(row[0])/1000,tz=timezone.utc).isoformat(),
                "open":float(row[1]),"high":float(row[2]),"low":float(row[3]),"close":float(row[4]),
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
