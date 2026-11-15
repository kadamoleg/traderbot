"""Тест английского языка: рендер, команды, причины, рассылка."""

import json
import os
import time

import access
import bot
import i18n
import market
import render
import signals

TEST_USERS = "data/test_i18n_users.json"
if os.path.exists(TEST_USERS):
    os.unlink(TEST_USERS)
access.USERS_PATH = TEST_USERS

ok = []


def check(name, condition, detail=""):
    print(("  OK   " if condition else "  FAIL ") + name + ("" if condition else " " + str(detail)))
    ok.append(bool(condition))


cfg = {
    "access": {"trial_days": 3, "price_usdt": 13, "days": 30, "admin_ids": ["999"]},
    "payments": {"token": "", "asset": "USDT"},
    "daily_time": "09:00",
    "news_hours": 24,
    "risk_pct": 2.0,
    "equity_usd": 10000,
    "min_score": 60,
}

analysis = {
    "key": "BTC", "label": "BTC/USDT", "class": "crypto", "price": 75000.0,
    "change_pct": -1.2, "score": 80, "direction": "short",
    "reasons": [("above_ema50", {}), ("slope_up", {"slope": 2.4}), ("volume", {"z": 3.1})],
    "warnings": [("trend_up_short", {})],
    "trade": {
        "symbol": "BTCUSDT", "key": "BTC", "label": "BTC/USDT", "class": "crypto",
        "side": "short", "entry": 75000.0, "stop": 76200.0,
        "stop_rule": {"key": "atr", "mult": 1.2},
        "tp1": 73200.0, "tp2": 72000.0, "risk_per_unit": 1200.0,
        "risk_pct_of_price": 1.6, "qty": 0.0041, "notional": 307.0,
        "risk_usd": 200.0, "rr": [1.5, 2.5], "atr": 900.0,
        "fee_pct": 0.008, "venue": "upscale",
    },
}

print("1) причины без языка в коде")
long_score, short_score, reasons, long_warnings, short_reasons, short_warnings = signals._both_scores(
    100.0, 101.0, 95.0, 90.0, 99.0, 97.0, 60.0, 58.0, 98.0, 103.0, 97.0,
    1.5, 2.0, 0.5, {"open": 100.0, "close": 101.0}, 1.0, 0, 0,
)
check("причины — кортежи", all(isinstance(item, tuple) for item in reasons), reasons[:2])
check("параметры внутри", any(params for _, params in reasons))

print("\n2) перевод причин")
ru_text = i18n.reason("ru", "above_ema50")
en_text = i18n.reason("en", "above_ema50")
check("ru и en различаются", ru_text != en_text, (ru_text, en_text))
check("английский текст", "price above" in en_text, en_text)
check("параметр подставлен", "2.4" in i18n.reason("en", "slope_up", slope=2.4))

print("\n3) сводка на двух языках")
payload = {
    "analyses": [analysis], "news": [], "candidates": [analysis],
    "now": bot.now_msk(), "open_now": [], "stats": {"trades": 0},
    "errors": [], "problems": [], "paused": 0, "skip_reason": None,
    "prop": {"equity": 10000.0, "daily_limit": 500.0, "daily_loss": 0.0,
             "daily_headroom": 500.0, "total_headroom": 1200.0,
             "consistency_ratio": 0.5, "consistency_limit": 0.30, "consistency_met": False},
    "cooled": set(),
}
ru_report = bot.render_report(payload, cfg, "ru")
en_report = bot.render_report(payload, cfg, "en")
check("русская сводка", "Сделка дня" in ru_report)
check("английская сводка", "Trade of the day" in en_report)
check("английский стоп", "Stop:" in en_report)
check("английские причины", "price above the daily EMA50" in en_report)
check("английские риски", "against the trend" in en_report)
check("правило 30% на английском", "30% rule" in en_report)
check("в английской нет русских букв в подписях", "Сделка" not in en_report and "Стоп" not in en_report)

print("\n4) кнопки и меню")
check("кнопки en", render.main_keyboard("en")["inline_keyboard"][0][0]["text"] == "Top-5 setups")
check("клавиатура en", render.reply_keyboard("en")["keyboard"][0][0]["text"] == "📊 Digest")
menu_en = render.commands_menu("en")
check("меню en", menu_en[0]["description"] == "Market digest now", menu_en[0])
check("выбор языка", len(render.lang_keyboard()["inline_keyboard"][0]) == 2)

print("\n5) подписка и статусы")
check("paywall en", "Subscription expired" in render.paywall_block("expired", 13, 30, "en"))
check("статус en", "Subscription active" in render.subscription_status("paid", 12, "", "en"))
check("триал en", "Trial period" in render.subscription_status("trial", 2, "", "en"))

print("\n6) хранение языка")
access.ensure("111", trial_days=3, lang="en")
check("язык при регистрации", access.get_lang("111") == "en")
access.set_lang("111", "ru")
check("смена языка", access.get_lang("111") == "ru")
access.set_lang("111", "en")
check("обратно", access.get_lang("111") == "en")

print("\n7) подписи кнопок распознаются на обоих языках")
mapping = bot.text_commands()
check("русская подпись", mapping.get("📊 Сводка") == "/now")
check("английская подпись", mapping.get("📊 Digest") == "/now")
check("всего подписей", len(mapping) == 14, len(mapping))

print("\n8) команда отвечает на языке пользователя")
sent = []
bot.send = lambda token, chat_id, text, queue_on_fail=True, markup=None: sent.append(text) or True
bot.handle_command(cfg, "T", "111", "/help")
check("справка на английском", sent and "Multi-market bot" in sent[0], sent[:1])
sent.clear()
access.set_lang("111", "ru")
bot.handle_command(cfg, "T", "111", "/help")
check("справка на русском", sent and "Мультирыночный бот" in sent[0])

print("\n9) callback смены языка")
sent.clear()
bot.handle_callback(cfg, "T", "111", "lang:en")
check("язык переключён кнопкой", access.get_lang("111") == "en")
check("подтверждение на английском", sent and "English" in sent[0], sent[:1])

if os.path.exists(TEST_USERS):
    os.unlink(TEST_USERS)

print()
print(f"итог: {sum(ok)} ok, {len(ok) - sum(ok)} fail")
