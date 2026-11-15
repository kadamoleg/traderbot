"""Единый доступ к данным: Binance для крипты, Yahoo Finance для акций, ETF и сырья.

Инструмент — словарь {"key", "label", "class", "provider", "symbol"}.
Провайдер возвращает одинаковые бары: {t, open, high, low, close, volume}.
"""

import json
import os
import threading
import time
import urllib.parse
import urllib.request

BINANCE_BASES = ("https://api.binance.com", "https://data-api.binance.vision")
BYBIT_BASE = "https://api.bybit.com"
YAHOO_BASES = ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com")
USER_AGENT = "Mozilla/5.0 (compatible; crypto-trader-bot/1.1)"

_CACHE = {}
_YAHOO_LOCK = threading.Lock()
_YAHOO_LAST = [0.0]
YAHOO_MIN_INTERVAL = 0.25


def _json(bases, path, timeout=25):
    error = None
    for base in bases:
        for _ in range(2):
            try:
                request = urllib.request.Request(base + path, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except Exception as exc:
                error = exc
                time.sleep(0.4)
    raise RuntimeError(f"{path}: {type(error).__name__}: {error}")


def _disk(name, ttl, producer):
    """Кэш на диск: списки пар меняются раз в сутки, тянуть их каждый раз дорого."""
    path = os.path.join("data", f"{name}.json")
    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
        if time.time() - payload.get("at", 0) < ttl:
            return payload["value"]
    except Exception:
        pass
    value = producer()
    try:
        os.makedirs("data", exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"at": time.time(), "value": value}, handle)
    except OSError:
        pass
    return value


def _cached(key, ttl, producer):
    hit = _CACHE.get(key)
    now = time.time()
    if hit and now - hit[0] < ttl:
        return hit[1]
    value = producer()
    _CACHE[key] = (now, value)
    return value


def _yahoo_pause():
    with _YAHOO_LOCK:
        gap = time.time() - _YAHOO_LAST[0]
        if gap < YAHOO_MIN_INTERVAL:
            time.sleep(YAHOO_MIN_INTERVAL - gap)
        _YAHOO_LAST[0] = time.time()


# --------------------------------------------------------------------------- binance


def binance_pairs():
    """Все торгуемые пары к USDT. Кэш на 6 часов."""

    def produce():
        payload = _json(BINANCE_BASES, "/api/v3/exchangeInfo", timeout=40)
        return sorted(
            row["symbol"]
            for row in payload["symbols"]
            if row.get("quoteAsset") == "USDT" and row.get("status") == "TRADING"
        )

    return _disk("cache_binance_pairs", 6 * 3600, lambda: _cached("pairs", 6 * 3600, produce))


BYBIT_INTERVALS = {"1h": "60", "4h": "240", "1d": "D"}


def _bybit_json(path, timeout=25):
    request = urllib.request.Request(BYBIT_BASE + path, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if payload.get("retCode") != 0:
        raise RuntimeError(f"bybit: {payload.get('retMsg')}")
    return payload["result"]


def bybit_symbols():
    """Все спотовые пары Bybit к USDT."""

    def produce():
        result = _bybit_json("/v5/market/instruments-info?category=spot&limit=1000")
        rows = result.get("list") or []
        return sorted(
            row["symbol"] for row in rows if row.get("symbol", "").endswith("USDT")
        )

    return _disk("cache_bybit_pairs", 6 * 3600, lambda: _cached("bybit_pairs", 6 * 3600, produce))


def _bybit_bars(symbol, interval, limit):
    code = BYBIT_INTERVALS.get(interval, "240")
    result = _bybit_json(
        f"/v5/market/kline?category=spot&symbol={symbol}&interval={code}&limit={limit}"
    )
    rows = result.get("list") or []
    bars = []
    for row in rows:  # bybit отдаёт новые первыми
        bars.append({
            "t": int(row[0]),
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "volume": float(row[5]),
        })
    bars.sort(key=lambda bar: bar["t"])
    return bars


def _binance_bars(symbol, interval, limit):
    rows = _json(BINANCE_BASES, f"/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}")
    return [
        {
            "t": int(row[0]),
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "volume": float(row[5]),
        }
        for row in rows
    ]


def _binance_quote(symbol):
    row = _json(BINANCE_BASES, f"/api/v3/ticker/24hr?symbol={symbol}")
    return {
        "last": float(row["lastPrice"]),
        "change_pct": float(row["priceChangePercent"]),
        "high": float(row["highPrice"]),
        "low": float(row["lowPrice"]),
        "volume_usd": float(row["quoteVolume"]),
    }


# --------------------------------------------------------------------------- yahoo

YAHOO_RANGES = {"1h": ("60m", "3mo"), "4h": ("60m", "3mo"), "1d": ("1d", "3y")}


def _parse_yahoo(block, limit):
    stamps = block.get("timestamp") or []
    quote_block = ((block.get("indicators") or {}).get("quote") or [{}])[0]
    opens = quote_block.get("open") or []
    highs = quote_block.get("high") or []
    lows = quote_block.get("low") or []
    closes = quote_block.get("close") or []
    volumes = quote_block.get("volume") or []
    bars = []
    for index, stamp in enumerate(stamps):
        try:
            close = closes[index]
            if close is None:
                continue
            bars.append(
                {
                    "t": int(stamp) * 1000,
                    "open": float(opens[index] or close),
                    "high": float(highs[index] or close),
                    "low": float(lows[index] or close),
                    "close": float(close),
                    "volume": float(volumes[index] or 0),
                }
            )
        except (IndexError, TypeError, ValueError):
            continue
    if not bars:
        raise RuntimeError("yahoo: нет пригодных баров")
    return bars[-limit:]


def _yahoo_bars(symbol, interval, limit):
    yahoo_interval, span = YAHOO_RANGES[interval]
    _yahoo_pause()
    path = (
        f"/v8/finance/chart/{urllib.parse.quote(symbol)}"
        f"?range={span}&interval={yahoo_interval}&includePrePost=false"
    )
    payload = _json(YAHOO_BASES, path, timeout=25)
    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        raise RuntimeError("yahoo: пустой ответ")
    return _parse_yahoo(result[0], limit)


def _yahoo_quote(symbol):
    """Суточное изменение считаем по двум последним дневным закрытиям.

    chartPreviousClose в ответе относится к началу запрошенного диапазона,
    поэтому для range=5d он даёт пятидневное движение, а не суточное.
    """
    _yahoo_pause()
    path = f"/v8/finance/chart/{urllib.parse.quote(symbol)}?range=10d&interval=1d"
    payload = _json(YAHOO_BASES, path, timeout=25)
    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        raise RuntimeError("yahoo: пустой ответ")
    block = result[0]
    meta = block.get("meta") or {}
    bars = _parse_yahoo(block, 10)
    closes = [bar["close"] for bar in bars]
    last = float(meta.get("regularMarketPrice") or closes[-1])
    previous = closes[-2] if len(closes) >= 2 else None
    if previous in (None, 0):
        previous = meta.get("chartPreviousClose") or meta.get("previousClose")
    if not previous:
        raise RuntimeError("yahoo: нет предыдущего закрытия")
    return {
        "last": last,
        "change_pct": (last - float(previous)) / float(previous) * 100.0,
        "high": float(meta.get("regularMarketDayHigh") or last),
        "low": float(meta.get("regularMarketDayLow") or last),
        "volume_usd": float(meta.get("regularMarketVolume") or 0),
    }


# --------------------------------------------------------------------------- api


def bars(instrument, interval, limit=320):
    key = (instrument["symbol"], interval, limit)
    ttl = 120 if instrument["provider"] == "binance" else 600

    def produce():
        if instrument["provider"] == "binance":
            return _binance_bars(instrument["symbol"], interval, limit)
        if instrument["provider"] == "bybit":
            return _bybit_bars(instrument["symbol"], interval, limit)
        return _yahoo_bars(instrument["symbol"], interval, limit)

    return _cached(key, ttl, produce)


def bars_since(instrument, interval, since_ms, limit=500):
    """Бары с момента открытия позиции (без кэша)."""
    if instrument["provider"] == "binance":
        rows = _json(
            BINANCE_BASES,
            f"/api/v3/klines?symbol={instrument['symbol']}&interval={interval}"
            f"&startTime={int(since_ms)}&limit={limit}",
        )
        return [
            {
                "t": int(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            }
            for row in rows
        ]
    if instrument["provider"] == "bybit":
        return _bybit_bars(instrument["symbol"], interval, limit)
    return [bar for bar in _yahoo_bars(instrument["symbol"], interval, limit) if bar["t"] >= since_ms]


def quote(instrument):
    key = ("q", instrument["symbol"])
    ttl = 60 if instrument["provider"] == "binance" else 300

    def produce():
        if instrument["provider"] == "binance":
            return _binance_quote(instrument["symbol"])
        return _yahoo_quote(instrument["symbol"])

    return _cached(key, ttl, produce)


def fmt_price(value):
    if value >= 1000:
        return f"{value:,.2f}".replace(",", " ")
    if value >= 100:
        return f"{value:.2f}"
    if value >= 1:
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return f"{value:.6f}".rstrip("0").rstrip(".")
