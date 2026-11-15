"""Новостная лента: RSS-источники, теги по монетам, без повторов."""

import hashlib
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

USER_AGENT = "crypto-trader-bot/1.0 (+local)"

DEFAULT_SOURCES = [
    {
        "name": "CoinDesk",
        "url": "https://www.coindesk.com/arc/outboundfeeds/rss/"
    },
    {
        "name": "Cointelegraph",
        "url": "https://cointelegraph.com/rss"
    },
    {
        "name": "The Block",
        "url": "https://www.theblock.co/rss.xml"
    },
    {
        "name": "Decrypt",
        "url": "https://decrypt.co/feed"
    },
    {
        "name": "The Defiant",
        "url": "https://thedefiant.io/api/feed"
    },
    {
        "name": "Bitcoin Magazine",
        "url": "https://bitcoinmagazine.com/.rss/full/"
    },
    {
        "name": "CNBC Markets",
        "url": "https://www.cnbc.com/id/100003114/device/rss/rss.html"
    },
    {
        "name": "MarketWatch",
        "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories"
    },
    {
        "name": "Investing.com",
        "url": "https://www.investing.com/rss/news_25.rss"
    }
]

# ключевые слова монет: тикер и полное имя
COIN_WORDS = {
    "BTC": ["btc", "bitcoin", "биткоин"],
    "ETH": ["eth", "ethereum", "ether", "эфир"],
    "SOL": ["sol", "solana", "солана"],
    "BNB": ["bnb", "binance coin", "binance"],
    "XRP": ["xrp", "ripple", "рипл"],
    "ADA": ["ada", "cardano", "кардано"],
    "DOGE": ["doge", "dogecoin", "догикоин"],
    "AVAX": ["avax", "avalanche"],
    "LINK": ["chainlink"],
    "TON": ["toncoin", "ton network"],
    "TRX": ["trx", "tron"],
    "DOT": ["polkadot"],
    "LTC": ["ltc", "litecoin"],
    "MATIC": ["polygon", "matic network"],
    "SUI": ["sui"],
    "ARB": ["arbitrum"],
    "OP": ["optimism"],
    "NEAR": ["near protocol", "nearprotocol"],
    "APT": ["aptos"],
    "INJ": ["injective"],
}

BULLISH = [
    "surge", "soar", "rally", "gain", "jump", "record high", "all-time high", "ath",
    "bullish", "breakout", "inflow", "approve", "approval", "partnership", "adoption",
    "buyback", "upgrade", "etf", "institutional", "рост", "рекорд", "одобрен",
]
BEARISH = [
    "plunge", "crash", "drop", "fall", "slump", "sink", "bearish", "hack", "exploit",
    "lawsuit", "ban", "outflow", "delist", "bankruptcy", "fraud", "liquidation",
    "selloff", "sell-off", "падение", "взлом", "запрет", "иск",
]


def _fetch(url, timeout=15):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _text(node, tag):
    found = node.find(tag)
    if found is None or found.text is None:
        return ""
    return found.text.strip()


def _published(entry):
    raw = _text(entry, "pubDate") or _text(entry, "published") or _text(entry, "updated")
    if not raw:
        return None
    try:
        return parsedate_to_datetime(raw).timestamp()
    except (TypeError, ValueError):
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return time.mktime(time.strptime(raw[:19], "%Y-%m-%dT%H:%M:%S"))
        except ValueError:
            continue
    return None


def _items(xml_bytes):
    root = ET.fromstring(xml_bytes)
    entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for entry in entries:
        link = _text(entry, "link")
        if not link:
            node = entry.find("{http://www.w3.org/2005/Atom}link")
            if node is not None:
                link = node.get("href", "")
        title = _text(entry, "title")
        if title:
            yield {
                "title": re.sub(r"\s+", " ", title).strip(),
                "link": link,
                "published": _published(entry),
            }


def coins_in(text, tickers=None):
    """Монеты в заголовке: имена — в нижнем регистре, тикеры — только капсом."""
    lowered = text.lower()
    found = []
    for coin, words in COIN_WORDS.items():
        for word in words:
            if re.search(r"\b" + re.escape(word) + r"\b", lowered):
                found.append(coin)
                break
    for ticker in tickers or ():
        if ticker in found or len(ticker) < 2:  # S и W ловят "U.S." и подобное
            continue
        if re.search(r"\b" + re.escape(ticker) + r"\b", text):
            found.append(ticker)
    return found


def sentiment(text):
    lowered = text.lower()
    bull = sum(1 for word in BULLISH if word in lowered)
    bear = sum(1 for word in BEARISH if word in lowered)
    if bull > bear:
        return 1
    if bear > bull:
        return -1
    return 0


MACRO_SOURCES = {"CNBC Markets", "MarketWatch", "Investing.com", "BBC Business"}


def _pick(items, limit, per_source, prefer):
    """Отбор: сначала новости про наши монеты, не больше per_source с одной ленты."""
    picked = []
    counts = {}
    ordered = sorted(
        items,
        key=lambda item: (0 if set(item.get("coins") or []) & prefer else 1, -item["stamp"]),
    )
    for item in ordered:
        if len(picked) >= limit:
            break
        source = item["source"]
        if counts.get(source, 0) >= per_source:
            continue
        picked.append(item)
        counts[source] = counts.get(source, 0) + 1
    # хотя бы одна макро-новость: общий рынок важен и для акций, и для крипты
    if picked and limit > 1 and not any(item["source"] in MACRO_SOURCES for item in picked):
        spare = next(
            (item for item in ordered
             if item["source"] in MACRO_SOURCES and item not in picked),
            None,
        )
        if spare:
            picked[-1] = spare
    return picked


def collect(sources, hours=24, limit=8, seen=None, per_source=2, prefer_coins=None,
            tickers=None):
    """Свежие новости без повторов. prefer_coins — тикеры, про которые важнее показать."""

    seen = seen if seen is not None else set()
    prefer = {str(coin).upper() for coin in (prefer_coins or set())}
    cutoff = time.time() - hours * 3600
    collected = []
    errors = []
    for source in sources:
        try:
            raw = _fetch(source["url"])
            for item in _items(raw):
                stamp = item["published"] or time.time()
                if stamp < cutoff:
                    continue
                item_id = hashlib.sha1(item["link"].encode("utf-8", "ignore")).hexdigest()[:16]
                if item_id in seen:
                    continue
                text = item["title"]
                item["id"] = item_id
                item["stamp"] = stamp
                item["source"] = source["name"]
                item["coins"] = coins_in(text, tickers)
                item["sentiment"] = sentiment(text)
                collected.append(item)
        except Exception as exc:
            errors.append(f"{source['name']}: {type(exc).__name__}")
    collected.sort(key=lambda item: item["stamp"], reverse=True)
    picked = _pick(collected, limit, per_source, prefer)
    rest = [item for item in collected if item not in picked]
    return picked, rest, errors


def coin_sentiment(items, coin, hours=24):
    """Суммарный тон новостей по монете: (счёт, сколько упоминаний)."""
    cutoff = time.time() - hours * 3600
    score = 0
    mentions = 0
    for item in items:
        if item.get("stamp", 0) < cutoff:
            continue
        if coin in item.get("coins", []):
            mentions += 1
            score += item.get("sentiment", 0)
    return score, mentions
