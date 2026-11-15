"""Реестр инструментов: крипта на Binance, акции/ETF/сырьё на Yahoo.

Каждый инструмент обязан существовать на бирже: пара проверяется по списку
торгуемых USDT-пар Binance, тикеры Yahoo проверяются при первом запросе баров.
"""

import market

# --- крипта: тикер как на Binance, пары к USDT
CRYPTO = """
ACE ACH AEVO ALT ANKR APE API3 AR ARKM ATOM AUCTION BEAMX BEL BICO BIGTIME BLUR BOME BSV
CAKE CATI CFX CHZ CKB COMP CYBER DASH DODOX DUSK DYM EDU EGLD ENA ENJ ENS ETHFI FET FIL GAS GMT GMX
GRT HBAR HMSTR ICP ID ILV IMX INJ IOST JASMY JOE JTO LINEA LPT LQTY LSK MANA MANTA MASK MAV METIS MON
NEO ONDO ONG ORDI PENDLE PEOPLE POLYX PYTH RATS ROSE RSR RUNE SAGA SAND SEI SPELL SSV STRK STX TRB
UMA USTC VET W WLD WOO XAI YGG ZETA ZRX
""".split()

# тикеры, которые на Binance торгуются под другим именем
CRYPTO_ALIASES = {"RATS": "1000RATS", "DODOX": "DODO", "BEAMX": "BEAMX"}

# --- сырьё и металлы (фьючерсы Yahoo)
COMMODITY = {
    "BZ": ("BZ=F", "Brent"),
    "CL": ("CL=F", "WTI"),
    "XAU": ("GC=F", "золото"),
    "COPPER": ("HG=F", "медь"),
    "XPT": ("PL=F", "платина"),
    "XPD": ("PA=F", "палладий"),
}

# --- ETF и индексы
ETF = ["QQQ", "SPY", "EWY", "EWJ"]

# --- акции (тикер Yahoo → подпись)
STOCK = {
    "SPCX": ("SPCX", "SPCX"),
    "CRCL": ("CRCL", "Circle"),
    "MSTR": ("MSTR", "Strategy"),
    "MU": ("MU", "Micron"),
    "INTC": ("INTC", "Intel"),
    "COIN": ("COIN", "Coinbase"),
    "HOOD": ("HOOD", "Robinhood"),
    "AAOI": ("AAOI", "AAOI"),
    "AMZN": ("AMZN", "Amazon"),
    "PLTR": ("PLTR", "Palantir"),
    "SAMSUNG": ("005930.KS", "Samsung"),
    "QCOM": ("QCOM", "Qualcomm"),
    "AAPL": ("AAPL", "Apple"),
    "SNDK": ("SNDK", "SanDisk"),
    "AXTI": ("AXTI", "AXT"),
    "SKHYNIX": ("000660.KS", "SK Hynix"),
    "TSM": ("TSM", "TSMC"),
    "TSLA": ("TSLA", "Tesla"),
    "META": ("META", "Meta"),
    "LLY": ("LLY", "Eli Lilly"),
    "JPM": ("JPM", "JPMorgan"),
}

# тикеры без биржевого символа
NO_TICKER = {"OPENAI": "частная компания, тикера нет"}


def _crypto_symbol(key, pairs_set):
    for candidate in (f"{key}USDT", f"{CRYPTO_ALIASES.get(key, key)}USDT"):
        if candidate in pairs_set:
            return candidate
    return None


def build_upscale(cfg):
    """Вселенная из проп-фирмы Upscale: 156 рынков, цена с площадки."""
    import os

    import upscale

    settings = cfg.get("upscale") or {}
    token = (settings.get("api_key") or os.environ.get("UPSCALE_API_KEY") or "").strip() or None
    account = settings.get("account_id") or os.environ.get("UPSCALE_ACCOUNT_ID") or None

    try:
        data = upscale.markets(account, token)
    except Exception as exc:
        return [], [f"Upscale недоступен: {type(exc).__name__}: {exc}"]

    try:
        pairs = set(market.binance_pairs())
    except Exception:
        pairs = set()
    try:
        bybit_pairs = set(market.bybit_symbols())
    except Exception:
        bybit_pairs = set()

    def resolve_crypto(base):
        """Свечи: Binance → Bybit → Yahoo. 1000PEPE ищется и как PEPE."""
        names = [base]
        if base.startswith("1000") and len(base) > 4:
            names.insert(0, base[4:])
        for name in names:
            if f"{name}USDT" in pairs:
                return "binance", f"{name}USDT"
        for name in names:
            if f"{name}USDT" in bybit_pairs:
                return "bybit", f"{name}USDT"
        return "yahoo", f"{base}-USD"

    only = [str(item).upper() for item in ((cfg.get("universe") or {}).get("only") or [])]
    instruments = []
    problems = []

    for item in data:
        config = item["config"]
        base = config["baseAsset"].upper()
        if only and base not in only and config["ticker"].upper() not in only:
            continue
        provider, symbol = upscale.candle_symbol(item)
        if provider == "binance" and symbol not in pairs:
            provider, symbol = resolve_crypto(base)
        snap = upscale.snapshot(item)
        instruments.append({
            "key": base,
            "label": config["ticker"],
            "class": upscale.market_class(item),
            "provider": provider,
            "symbol": symbol,
            "venue": {
                "name": "upscale",
                "market_id": item.get("id"),
                "ticker": config["ticker"],
                "price": snap["price"],
                "change_pct": snap["change_pct"],
                "funding": snap["funding"],
                "fee_pct": upscale.fee_pct(item),
                "min_stop": upscale.min_stop_ratio(item),
                "max_leverage": upscale.max_leverage(item),
                "tradable": upscale.is_tradable(item),
            },
        })

    return instruments, problems


def build(cfg=None):
    """Собрать реестр. Возвращает (инструменты, проблемы)."""
    cfg = cfg or {}
    if str(cfg.get("universe_source") or "manual").lower() == "upscale":
        return build_upscale(cfg)
    universe = cfg.get("universe") or {}
    crypto = [str(item).upper() for item in (universe.get("crypto") or CRYPTO)]
    commodity = universe.get("commodity") or COMMODITY
    etf = [str(item).upper() for item in (universe.get("etf") or ETF)]
    stock = universe.get("stock") or STOCK

    instruments = []
    problems = []

    try:
        pairs = market.binance_pairs()
        pairs_set = set(pairs)
    except Exception as exc:
        pairs_set = None
        problems.append(f"Binance недоступен: {type(exc).__name__}")

    for key in crypto:
        if pairs_set is None:
            instruments.append(
                {"key": key, "label": key, "class": "crypto", "provider": "binance",
                 "symbol": f"{key}USDT"}
            )
            continue
        symbol = _crypto_symbol(key, pairs_set)
        if not symbol:
            problems.append(f"{key}: нет пары к USDT на Binance")
            continue
        instruments.append(
            {"key": key, "label": key, "class": "crypto", "provider": "binance", "symbol": symbol}
        )

    for key, value in commodity.items():
        symbol, label = value if isinstance(value, (list, tuple)) else (value, key)
        instruments.append(
            {"key": key, "label": f"{key} ({label})", "class": "commodity",
             "provider": "yahoo", "symbol": symbol}
        )

    for key in etf:
        instruments.append(
            {"key": key, "label": key, "class": "etf", "provider": "yahoo", "symbol": key}
        )

    for key, value in stock.items():
        symbol, label = value if isinstance(value, (list, tuple)) else (value, key)
        instruments.append(
            {"key": key, "label": f"{label} ({key})" if label != key else key,
             "class": "stock", "provider": "yahoo", "symbol": symbol}
        )

    return instruments, problems


def timeframes(cfg, asset_class):
    """Таймфреймы по классу актива: у акций 4ч свечи не совпадают с сессией."""
    table = cfg.get("timeframes") or {}
    if asset_class == "crypto":
        return table.get("crypto", {"trend": "1d", "entry": "4h"})
    return table.get("equity", {"trend": "1d", "entry": "1h"})
