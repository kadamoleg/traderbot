"""Самотест: проверяем все девять доработок без сети и без Telegram."""

import json
import os
import pathlib
import sys

import bot
import journal
import news
import render
import signals
import store

PASSED = []
FAILED = []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"  OK   {name}")
    else:
        FAILED.append(name)
        print(f"  FAIL {name} {detail}")


def trade(side="long", key="BTC", label="BTC/USDT", entry=75000.0, stop=74000.0):
    risk = abs(entry - stop)
    return {
        "symbol": "BTCUSDT", "key": key, "label": label, "class": "crypto", "side": side,
        "entry": entry, "stop": stop, "stop_rule": "1.2×ATR",
        "tp1": entry + 1.5 * risk if side == "long" else entry - 1.5 * risk,
        "tp2": entry + 2.5 * risk if side == "long" else entry - 2.5 * risk,
        "risk_per_unit": risk, "risk_pct_of_price": risk / entry * 100,
        "qty": 0.01, "notional": 750.0, "risk_usd": 50.0, "rr": [1.5, 2.5],
        "atr": 400.0, "fee_pct": 0.008, "venue": "upscale",
    }


def analysis(key, side, score, cls="crypto"):
    return {
        "key": key, "label": f"{key}/USDT", "class": cls, "symbol": f"{key}USDT",
        "price": 100.0, "change_pct": 1.0, "volume_usd": 1_000_000.0,
        "score": score, "score_long": score, "score_short": 0, "direction": side,
        "reasons": ["тест"], "warnings": [], "trade": trade(side, key),
        "note": None, "news": {"score": 0, "mentions": 0}, "indicators": {},
    }


cfg = bot.load_config()

print("\n1) чистый хвост отчёта")
analyses = [analysis("BTC", "long", 80), analysis("ETH", "short", 70)]
text = render.daily(
    analyses=analyses, news_items=[], candidates=[analysis("BTC", "long", 80)],
    cfg=cfg, now=bot.now_msk(), hours=24, open_pos=[], stats=journal.stats(),
    errors=["X: мало истории"], problems=["Y: нет пары"], paused=10,
    prop={"equity": 10000.0, "daily_limit": 500.0, "daily_loss": 100.0,
          "daily_headroom": 400.0, "total_headroom": 1200.0,
          "consistency_ratio": 0.52, "consistency_limit": 0.30, "consistency_met": False},
)
check("нет строки про паузу", "на паузе" not in text)
check("нет строки про ошибки", "Ошибки данных" not in text)
check("есть блок счёта", "Счёт Upscale" in text)
check("видно правило 30%", "правило 30%: 52%" in text)

print("\n2) компактный режим")
compact = render.daily(
    analyses=analyses, news_items=[], candidates=[analysis("BTC", "long", 80)],
    cfg=cfg, now=bot.now_msk(), hours=24,
    open_pos=[{"key": "A", "external": True, "status": "open", "side": "long",
               "entry": 1, "stop": 1, "tp1": 1, "tp2": 1, "label": "A", "pnl_pct": 0.0,
               "price": 1}],
    stats=journal.stats(), compact=True,
)
check("компакт короче полного", len(compact) < len(text))
check("компакт без таблицы рынка", "Крипта (" not in compact)

print("\n3) вечерний итог")
evening = render.evening(analyses, [], journal.stats(), None, [], cfg, bot.now_msk())
check("заголовок вечера", "Итог дня" in evening)

print("\n4) кнопки")
keyboard = render.main_keyboard()
check("4 кнопки", len(keyboard["inline_keyboard"][0]) == 4)
check("кнопки сериализуются", isinstance(json.dumps(keyboard), str))

print("\n5) корреляционный фильтр")
many = [analysis("A", "long", 90), analysis("B", "long", 89), analysis("C", "long", 88),
        analysis("D", "short", 87), analysis("E", "short", 86), analysis("F", "short", 85)]
picked = signals.pick_trades(many, cfg, limit=6, max_per_side=2)
check("не больше 2 в одну сторону",
      sum(1 for item in picked if item["direction"] == "long") <= 2
      and sum(1 for item in picked if item["direction"] == "short") <= 2)

print("\n6) алерты у стопа")
TEST_JOURNAL = "data/test_selftest_journal.json"
if os.path.exists(TEST_JOURNAL):
    os.unlink(TEST_JOURNAL)
journal.JOURNAL_PATH = TEST_JOURNAL
position, _error = journal.add_manual(
    {"key": "TEST", "label": "TEST/USDT", "symbol": "TESTSYM", "class": "crypto",
     "provider": "binance"},
    "long", 100.0, 99.0, cfg=cfg,
)
journal.mark_alert_reset = None  # нет такой функции — просто проверяем ниже
import market

market.quote = lambda instrument: {"last": 99.3, "change_pct": 0.0, "high": 0, "low": 0,
                                   "volume_usd": 0}
market.bars_since = lambda instrument, interval, since_ms, limit=500: []
events = journal.check({"alert_stop_pct": 0.4})
near = [event for event in events if event["type"] == "near_stop"]
check("сработал алерт приближения", len(near) == 1, str(events))
check("алерт содержит дистанцию", near and near[0]["distance_pct"] < 0.4)
second = [event for event in journal.check({"alert_stop_pct": 0.4}) if event["type"] == "near_stop"]
check("повторно не спамит", len(second) == 0)

print("\n7) CSV-экспорт")
path, count = journal.export_csv("data/test_journal.csv")
check("файл создан", pathlib.Path(path).exists())
check("записей больше нуля", count >= 1)
os.unlink(path)
if os.path.exists(TEST_JOURNAL):
    os.unlink(TEST_JOURNAL)

print("\n8) кулдаун по новостям")
import time

real = {
    "instruments_build": bot.instruments.build,
    "news_collect": bot.news.collect,
    "analyze_all": bot.signals.analyze_all,
    "sync_positions": bot.sync.sync_positions,
    "account_risk": bot.sync.account_risk,
}
bot.instruments.build = lambda cfg=None: ([{"key": "BTC"}, {"key": "ETH"}], [])
bot.news.collect = lambda *args, **kwargs: (
    [{"id": "1", "title": "BTC news", "source": "X", "coins": ["BTC"],
      "stamp": time.time() - 60, "sentiment": 1}], [], [])
bot.signals.analyze_all = lambda items, cfg, news_items=None, workers=8: (
    [analysis("BTC", "long", 80), analysis("ETH", "long", 70)], [], 0)
bot.sync.sync_positions = lambda cfg, chat_id=None: {"ok": True, "count": 0, "closed": []}
bot.sync.account_risk = lambda cfg, chat_id=None: None

report = bot.build_report(cfg)
keys = [item["key"] for item in report["candidates"]]
check("BTC убран из-за свежей новости", "BTC" not in keys, str(keys))
check("ETH остался", "ETH" in keys, str(keys))
check("cooled заполнен", "BTC" in report.get("cooled", set()))

for name, func in real.items():
    if name == "instruments_build":
        bot.instruments.build = func
    elif name == "news_collect":
        bot.news.collect = func
    elif name == "analyze_all":
        bot.signals.analyze_all = func
    elif name == "sync_positions":
        bot.sync.sync_positions = func
    elif name == "account_risk":
        bot.sync.account_risk = func

print("\n9) кнопки уходят в Telegram")
sent_params = {}


def fake_tg_call(token, method, params, timeout=40):
    sent_params["method"] = method
    sent_params["params"] = params
    return {"ok": True}


bot.tg_call = fake_tg_call
bot.send("T", "1", "привет", markup=render.main_keyboard())
check("reply_markup в запросе", "reply_markup" in sent_params["params"])
check("parse_mode HTML", sent_params["params"].get("parse_mode") == "HTML")

print("\n" + "=" * 40)
print(f"итог: {len(PASSED)} ok, {len(FAILED)} fail")
if FAILED:
    print("провалились:", ", ".join(FAILED))
    sys.exit(1)
