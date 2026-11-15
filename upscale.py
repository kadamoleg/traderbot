"""Upscale Public API: рынки, цены, правила торговли.

Ключ не нужен для списка рынков: /v2/markets отдаёт площадку целиком
(инструменты, индексную цену, комиссии, плечи, расписание).
Ключ `usk_...` нужен только для счёта и позиций.

Числа в API — fp9: строка "1000000000000" означает 1000.0.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.upscale.trade"
FP9 = 1_000_000_000.0
USER_AGENT = "crypto-trader-bot/1.3"
_CACHE = {}
_TIMEOUT = 30


class UpscaleError(RuntimeError):
    pass


def _get(path, token=None, timeout=_TIMEOUT):
    url = BASE + path
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:200]
        raise UpscaleError(f"{path}: HTTP {exc.code} {detail}") from exc
    except Exception as exc:
        raise UpscaleError(f"{path}: {type(exc).__name__}: {exc}") from exc
    return json.loads(body) if body else None


def fp9(value):
    """fp9-строка или число → float."""
    if value is None:
        return None
    return float(value) / FP9


def markets(account_id=None, token=None, ttl=60):
    """Список рынков площадки. Кэш на минуту."""
    key = ("markets", account_id or "")
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    path = "/v2/markets"
    if account_id:
        path += "?" + urllib.parse.urlencode({"accountId": account_id})
    data = _get(path, token)
    _CACHE[key] = (time.time(), data)
    return data


def account_id_from_key(token):
    """Первый счёт с включённым API (для цен и позиций)."""
    accounts = _get("/accounts/with-risk-status", token) or []
    for item in accounts:
        if item.get("apiTrading") and item.get("status") == "active":
            return item.get("accountId"), item
    return None, None


def positions(account_id, token):
    return _get(f"/positions/{account_id}/active", token) or []


def equity(account_id, token):
    accounts = _get("/accounts/with-risk-status", token) or []
    for item in accounts:
        if item.get("accountId") == account_id:
            return fp9((item.get("riskStatus") or {}).get("currentEquity"))
    return None


# ---------------------------------------------------------------- классификация

CLASS_BY_TICKER = {}
for _ticker in ("US500", "NAS100", "US30", "US2000", "GER40", "EU50", "KR200", "JP225"):
    CLASS_BY_TICKER[_ticker] = "index"
for _ticker in ("EUR", "GBP", "AUD", "NZD", "USD", "USDCAD", "USDCHF", "USDJPY"):
    CLASS_BY_TICKER[_ticker] = "forex"
for _ticker in ("XAU", "XAG", "WTI", "NATGAS", "HG"):
    CLASS_BY_TICKER[_ticker] = "commodity"


def market_class(market):
    config = market["config"]
    if config["category"] == "crypto":
        return "crypto"
    return CLASS_BY_TICKER.get(config["baseAsset"], "stock")


def is_tradable(market):
    settings = market.get("settings") or {}
    schedule = market.get("schedule") or {}
    if settings.get("isClosed") or settings.get("isPaused") or settings.get("isCloseOnly"):
        return False
    return not schedule.get("inPause")


def fee_pct(market):
    fee = (market.get("settings") or {}).get("fee")
    return fp9(fee) * 100.0 if fee else None


def min_stop_ratio(market):
    value = (market.get("settings") or {}).get("minStopTriggerDistanceRatio")
    return fp9(value) or 0.0


def max_leverage(market):
    table = (market.get("settings") or {}).get("maxLeverageByAccount") or {}
    values = [fp9(v) for v in table.values() if v]
    return max(values) if values else None


def snapshot(market):
    """Цена и суточное изменение по данным самой площадки."""
    state = market.get("state") or {}
    change = market.get("change") or {}
    price = fp9(state.get("indexPrice"))
    previous = change.get("initialPrice")
    delta = None
    if price and previous:
        delta = (price - float(previous)) / float(previous) * 100.0
    return {"price": price, "change_pct": delta, "funding": fp9(state.get("fundingRate"))}


# ---------------------------------------------------------------- карта свечей

STOCK_YAHOO = {"SKHY": "000660.KS", "SMSN": "005930.KS", "HYUNDAI": "005380.KS"}
INDEX_YAHOO = {
    "US500": "^GSPC", "NAS100": "^NDX", "US30": "^DJI", "US2000": "^RUT",
    "GER40": "^GDAXI", "EU50": "^STOXX50E", "KR200": "069500.KS", "JP225": "^N225",
}
COMMODITY_YAHOO = {"XAU": "GC=F", "XAG": "SI=F", "WTI": "CL=F", "NATGAS": "NG=F", "HG": "HG=F"}


def candle_symbol(market):
    """Откуда брать свечи для инструмента площадки: (провайдер, тикер)."""
    config = market["config"]
    base = config["baseAsset"].upper()
    market_type = market_class(market)
    if market_type == "crypto":
        return "binance", f"{base}USDT"
    if market_type == "index":
        return "yahoo", INDEX_YAHOO.get(base, base)
    if market_type == "commodity":
        return "yahoo", COMMODITY_YAHOO.get(base, base)
    if market_type == "forex":
        return "yahoo", f"{base.replace('/', '')}=X"
    return "yahoo", STOCK_YAHOO.get(base, base)
