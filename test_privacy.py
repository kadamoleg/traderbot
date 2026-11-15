"""Тест приватности: у каждого свой счёт и свой журнал."""

import os

import access
import bot
import journal
import store
import sync

TEST_USERS = "data/test_priv_users.json"
if os.path.exists(TEST_USERS):
    os.unlink(TEST_USERS)
access.USERS_PATH = TEST_USERS

TEST_JOURNAL = "data/test_privacy_journal.json"
if os.path.exists(TEST_JOURNAL):
    os.unlink(TEST_JOURNAL)
journal.JOURNAL_PATH = TEST_JOURNAL

ok = []


def check(name, condition, detail=""):
    print(("  OK   " if condition else "  FAIL ") + name + ("" if condition else " " + str(detail)))
    ok.append(bool(condition))


cfg = {
    "access": {"trial_days": 3, "admin_ids": ["111"]},
    "payments": {"token": ""},
    "upscale": {"api_key": "usk_owner_key", "account_id": "acc-owner"},
    "news_hours": 24,
    "max_positions": 5,
    "min_score": 60,
}

print("1) ключи: личный, админский, отсутствующий")
access.ensure("111", trial_days=3)
access.ensure("222", trial_days=3)
check("у админа берётся ключ из конфига", sync._token(cfg, "111") == "usk_owner_key")
check("у чужого без ключа доступа нет", sync._token(cfg, "222") == "", sync._token(cfg, "222"))

access.set_upscale("222", "usk_1_personal_key", "acc-222")
check("личный ключ применяется", sync._token(cfg, "222") == "usk_1_personal_key")
check("личный счёт применяется", sync._wanted_account(cfg, "222") == "acc-222")
check("админ не задет", sync._token(cfg, "111") == "usk_owner_key")

print("\n2) изоляция журнала")
trade = {
    "symbol": "BTCUSDT", "key": "BTC", "label": "BTC/USDT", "class": "crypto",
    "side": "long", "entry": 75000.0, "stop": 74000.0, "tp1": 76500.0, "tp2": 77500.0,
    "risk_per_unit": 1000.0, "risk_pct_of_price": 1.3, "qty": 0.01, "notional": 750.0,
    "risk_usd": 10.0, "rr": [1.5, 2.5], "atr": 800.0,
}
journal.add(trade, 80, owner="111")
instrument = {"key": "ETH", "label": "ETH/USDT", "symbol": "ETHUSDT",
              "class": "crypto", "provider": "binance"}
journal.add_manual(instrument, "long", 2300.0, 2250.0, cfg=cfg, owner="222")

check("у админа одна позиция", len(journal.open_positions(owner="111", legacy="111")) == 1)
check("у второго — своя", len(journal.open_positions(owner="222", legacy="111")) == 1)
check("позиции не пересекаются",
      journal.open_positions(owner="222", legacy="111")[0]["key"] == "ETH")
check("статистика своя у каждого",
      journal.stats(owner="222", legacy="111")["trades"] == 0)

print("\n3) старые записи без owner")
data = journal._load()
data["positions"].append({
    "id": "legacy-1", "key": "SOL", "label": "SOL/USDT", "symbol": "SOLUSDT",
    "class": "crypto", "side": "long", "entry": 100.0, "stop": 95.0,
    "tp1": 110.0, "tp2": 120.0, "qty": 1.0, "status": "open", "r": 0.0,
    "origin": "bot", "rr": [1.5, 2.5],
})
journal._save(data)
check("старая позиция видна админу", len(journal.open_positions(owner="111", legacy="111")) == 2)
check("и не видна второму", len(journal.open_positions(owner="222", legacy="111")) == 1)

print("\n4) /connect и /disconnect")
sent = []
bot.send = lambda token, chat_id, text, queue_on_fail=True, markup=None: sent.append(text) or True
access.clear_upscale("222")
bot.handle_command(cfg, "T", "222", "/connect usk_1_new_key acc-999")
check("ключ сохранён", access.get_upscale("222")["api_key"] == "usk_1_new_key")
check("account_id сохранён", access.get_upscale("222")["account_id"] == "acc-999")
check("ответ содержит инструкцию или подтверждение", bool(sent), sent[:1])
sent.clear()
bot.handle_command(cfg, "T", "222", "/disconnect")
check("ключ удалён", access.get_upscale("222") == {})
check("ответ про отключение", sent and "Отключено" in sent[0], sent[:1])

print("\n5) сводка без своего счёта")
report = bot.compose(
    {"analyses": [], "news": [], "news_errors": [], "problems": [],
     "errors": [], "paused": 0, "now": bot.now_msk()},
    cfg, "222", "ru",
)
check("блок счёта пуст", report["prop"] is None)
check("позиции второго не смешаны", len(report["open_now"]) == 1, len(report["open_now"]))

if os.path.exists(TEST_JOURNAL):
    os.unlink(TEST_JOURNAL)
if os.path.exists(TEST_USERS):
    os.unlink(TEST_USERS)

print()
print(f"итог: {sum(ok)} ok, {len(ok) - sum(ok)} fail")
