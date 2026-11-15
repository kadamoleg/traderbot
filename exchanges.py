"""Read-only коннекторы бирж: только чтение балансов и позиций.

Ключи создаются с правами «только чтение», без вывода и торговли.
Ни один вызов здесь не отправляет ордера.
"""

import base64
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "crypto-trader-bot/1.6"

VENUES = {
    "binance": {"label": "Binance", "fields": ("api_key", "api_secret")},
    "bybit": {"label": "Bybit", "fields": ("api_key", "api_secret")},
    "okx": {"label": "OKX", "fields": ("api_key", "api_secret", "passphrase")},
}

_OFFSETS = {}


def _http(url, headers=None, timeout=25):
    request = urllib.request.Request(url, headers={**{"User-Agent": USER_AGENT}, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:200]
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc


# ---------------------------------------------------------------- Binance

def _binance_time_offset():
    if "binance" not in _OFFSETS:
        try:
            server = _http("https://api.binance.com/api/v3/time")["serverTime"] / 1000.0
            _OFFSETS["binance"] = server - time.time()
        except Exception:
            _OFFSETS["binance"] = 0.0
    return _OFFSETS["binance"]


def _binance_signed(path, api_key, api_secret):
    stamp = int((time.time() + _binance_time_offset()) * 1000)
    query = f"timestamp={stamp}&recvWindow=10000"
    signature = hmac.new(api_secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    return _http(f"https://api.binance.com{path}?{query}&signature={signature}",
                 {"X-MBX-APIKEY": api_key})


def binance(creds):
    api_key = creds.get("api_key", "")
    api_secret = creds.get("api_secret", "")
    if not api_key or not api_secret:
        return {"ok": False, "error": "нет ключа и секрета"}

    account = _binance_signed("/api/v3/account", api_key, api_secret)
    holdings = [
        row for row in account.get("balances", [])
        if float(row.get("free", 0)) + float(row.get("locked", 0)) > 0
    ]

    records = []
    for row in holdings:
        asset = row["asset"]
        size = float(row.get("free", 0)) + float(row.get("locked", 0))
        if asset in ("USDT", "USDC", "BUSD", "FDUSD"):
            continue
        price = None
        try:
            price = float(_http(
                f"https://api.binance.com/api/v3/ticker/price?symbol={asset}USDT"
            )["price"])
        except Exception:
            pass
        records.append({
            "key": asset,
            "label": f"{asset}/USDT",
            "symbol": f"{asset}USDT",
            "class": "crypto",
            "side": "long",
            "entry": None,
            "size": size,
            "price": price,
            "notional": (price or 0) * size,
            "pnl_pct": None,
        })
    return {"ok": True, "records": records, "error": None}


# ---------------------------------------------------------------- Bybit

def _bybit_signed(path, params, api_key, api_secret):
    stamp = str(int(time.time() * 1000))
    query = urllib.parse.urlencode(params, doseq=True)
    sign = hmac.new(
        api_secret.encode(), (stamp + api_key + "5000" + query).encode(), hashlib.sha256
    ).hexdigest()
    payload = _http(
        f"https://api.bybit.com{path}?{query}",
        {
            "X-BAPI-API-KEY": api_key,
            "X-BAPI-TIMESTAMP": stamp,
            "X-BAPI-SIGN": sign,
            "X-BAPI-RECV-WINDOW": "5000",
        },
    )
    if payload.get("retCode") != 0:
        raise RuntimeError(f"bybit: {payload.get('retMsg')}")
    return payload.get("result") or {}


def bybit(creds):
    api_key = creds.get("api_key", "")
    api_secret = creds.get("api_secret", "")
    if not api_key or not api_secret:
        return {"ok": False, "error": "нет ключа и секрета"}

    result = _bybit_signed("/v5/position/list", {"category": "linear", "settleCoin": "USDT"},
                           api_key, api_secret)
    records = []
    for row in result.get("list") or []:
        size = float(row.get("size") or 0)
        if size <= 0:
            continue
        side = "long" if row.get("side", "").lower() == "buy" else "short"
        entry = float(row.get("avgPrice") or 0) or None
        price = float(row.get("markPrice") or 0) or None
        pnl_pct = None
        if entry and price:
            pnl_pct = (price - entry) / entry * 100.0
            if side == "short":
                pnl_pct = -pnl_pct
        records.append({
            "key": row.get("symbol", "").replace("USDT", ""),
            "label": row.get("symbol"),
            "symbol": row.get("symbol"),
            "class": "crypto",
            "side": side,
            "entry": entry,
            "size": size,
            "price": price,
            "notional": float(row.get("positionValue") or 0) or None,
            "pnl_pct": pnl_pct,
        })
    return {"ok": True, "records": records, "error": None}


# ---------------------------------------------------------------- OKX

def _okx_signed(path, params, api_key, api_secret, passphrase):
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
    query = ("?" + urllib.parse.urlencode(params)) if params else ""
    message = stamp + "GET" + path + query
    sign = base64.b64encode(
        hmac.new(api_secret.encode(), message.encode(), hashlib.sha256).digest()
    ).decode()
    payload = _http(
        f"https://www.okx.com{path}{query}",
        {
            "OK-ACCESS-KEY": api_key,
            "OK-ACCESS-SIGN": sign,
            "OK-ACCESS-TIMESTAMP": stamp,
            "OK-ACCESS-PASSPHRASE": passphrase,
        },
    )
    if payload.get("code") not in ("0", 0):
        raise RuntimeError(f"okx: {payload.get('msg')}")
    return payload.get("data") or []


def okx(creds):
    api_key = creds.get("api_key", "")
    api_secret = creds.get("api_secret", "")
    passphrase = creds.get("passphrase", "")
    if not all((api_key, api_secret, passphrase)):
        return {"ok": False, "error": "нужны ключ, секрет и passphrase"}

    data = _okx_signed("/api/v5/account/positions", {"instType": "SWAP"},
                       api_key, api_secret, passphrase)
    records = []
    for row in data:
        size = abs(float(row.get("pos") or 0))
        if size <= 0:
            continue
        side = "long" if row.get("posSide", "long") in ("long", "net") and float(
            row.get("pos") or 0) > 0 else "short"
        entry = float(row.get("avgPx") or 0) or None
        price = float(row.get("markPx") or 0) or None
        pnl_pct = None
        if entry and price:
            pnl_pct = (price - entry) / entry * 100.0
            if side == "short":
                pnl_pct = -pnl_pct
        records.append({
            "key": (row.get("instId") or "").split("-")[0],
            "label": row.get("instId"),
            "symbol": row.get("instId"),
            "class": "crypto",
            "side": side,
            "entry": entry,
            "size": size,
            "price": price,
            "notional": float(row.get("notionalUsd") or 0) or None,
            "pnl_pct": pnl_pct,
        })
    return {"ok": True, "records": records, "error": None}


FETCHERS = {"binance": binance, "bybit": bybit, "okx": okx}


def fetch(venue, creds):
    """Позиции и холдинги на бирже. Возвращает {ok, records, error}."""
    handler = FETCHERS.get(venue)
    if not handler:
        return {"ok": False, "error": f"площадка {venue} не поддерживается", "records": []}
    try:
        return handler(creds)
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}", "records": []}
