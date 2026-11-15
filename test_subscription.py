"""Тест подписки: доступ, триал, оплата, рассылка."""

import json
import os
import pathlib
import time

import access
import bot
import payments
import render

ok = []


def check(name, condition, detail=""):
    print(("  OK   " if condition else "  FAIL ") + name + ("" if condition else " " + str(detail)))
    ok.append(bool(condition))


TEST_USERS = "data/test_users.json"
TEST_INVOICES = "data/test_invoices.json"
for path in (TEST_USERS, TEST_INVOICES):
    if os.path.exists(path):
        os.unlink(path)
access.USERS_PATH = TEST_USERS
payments.INVOICES_PATH = TEST_INVOICES

cfg = {
    "access": {"trial_days": 3, "price_usdt": 13, "days": 30, "admin_ids": ["999"]},
    "payments": {"token": "test-token", "testnet": True, "asset": "USDT"},
}

print("1) триал и статусы")
user = access.ensure("111", username="buyer", name="Buyer", trial_days=3)
check("пользователь создан", user["chat_id"] == "111")
check("триал активен", access.is_active("111", cfg))
check("вид доступа trial", access.status("111", cfg)[1] == "trial")
check("дней осталось 3", access.status("111", cfg)[2] == 3)

print("\n2) админ всегда активен")
check("админ активен", access.is_active("999", cfg))
check("вид admin", access.status("999", cfg)[1] == "admin")

print("\n3) истечение триала")
data = access._load()
data["users"]["111"]["trial_until"] = int(time.time()) - 10
access._save(data)
check("после срока закрыт", not access.is_active("111", cfg))
check("вид expired", access.status("111", cfg)[1] == "expired")

print("\n4) выдача доступа")
until = access.grant("111", 30, paid_usdt=13.0, invoice_id="42")
check("подписка активна", access.is_active("111", cfg))
check("вид paid", access.status("111", cfg)[1] == "paid")
check("срок ~30 дней", 29 <= access.status("111", cfg)[2] <= 30, access.status("111", cfg))
check("платёж записан", access.get("111")["total_paid_usdt"] == 13.0)

print("\n5) статистика и рассылка")
stats = access.stats()
check("всего 1 (админ не в базе)", stats["total"] == 1, stats)
check("с подпиской 1", stats["paid"] == 1, stats)
check("выручка 13", stats["revenue_usdt"] == 13.0, stats)
chats = access.active_chats(cfg)
check("в рассылке админ и подписчик", set(chats) == {"111", "999"}, chats)

print("\n6) счёт CryptoBot (сеть подменена)")


def fake_call(cfg_, method, payload, timeout=30):
    if method == "createInvoice":
        return {"invoice_id": 555, "status": "active",
                "bot_invoice_url": "https://t.me/CryptoBot?start=IV555"}
    if method == "getInvoices":
        return {"items": [{"invoice_id": 555, "status": "paid", "amount": "13"}]}
    raise AssertionError(method)


payments._call = fake_call
url, amount, days = payments.create(cfg, "222", username="second")
check("ссылка на оплату есть", url.startswith("https://t.me/"))
check("сумма 13", amount == 13.0)
check("срок 30", days == 30)
check("счёт в очереди", len(payments.pending()) == 1)

print("\n7) сверка оплаты")
paid = payments.check(cfg)
check("оплата найдена", paid == [("222", 13.0)], paid)
check("доступ выдан плательщику", access.is_active("222", cfg))
check("счёт закрыт", len(payments.pending()) == 0)

print("\n8) повторная сверка не дублирует")
check("повторно пусто", payments.check(cfg) == [])

print("\n9) гейт: без доступа только оплата")
sent = []
bot.send = lambda token, chat_id, text, queue_on_fail=True, markup=None: sent.append(text) or True
bot.tg_call = lambda *args, **kwargs: True
access.revoke("111")
bot.handle_command(cfg, "T", "111", "/now")
check("пришёл paywall", sent and ("Подписка" in sent[0] or "Доступ" in sent[0]), sent[:1])
sent.clear()
bot.handle_command(cfg, "T", "111", "/help")
check("справка доступна без подписки", sent and "/now" in sent[0])

print("\n10) отрисовка")
check("paywall содержит цену", "13" in render.paywall_block("expired", 13, 30))
check("кнопка оплаты", render.subscribe_button("https://t.me/x")["inline_keyboard"][0][0]["url"].startswith("https://"))
check("статус админа", "Администратор" in render.subscription_status("admin", None))

for path in (TEST_USERS, TEST_INVOICES):
    if os.path.exists(path):
        os.unlink(path)

print()
print(f"итог: {sum(ok)} ok, {len(ok) - sum(ok)} fail")
