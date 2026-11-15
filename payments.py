"""Оплата через CryptoBot (@CryptoBot, Crypto Pay API).

Счёт создаётся в USDT, оплата проверяется опросом getInvoices.
Ключ создаётся в @CryptoBot → Crypto Pay → Create App.
"""

import json
import time
import urllib.error
import urllib.request

import access
import store

INVOICES_PATH = "data/invoices.json"
PROD_URL = "https://pay.crypt.bot/api/"
TEST_URL = "https://testnet-pay.crypt.bot/api/"


class PaymentError(RuntimeError):
    pass


def _settings(cfg):
    pay = cfg.get("payments") or {}
    acc = cfg.get("access") or {}
    return {
        "token": (pay.get("token") or "").strip(),
        "testnet": bool(pay.get("testnet")),
        "asset": pay.get("asset") or "USDT",
        "price": float(acc.get("price_usdt") or 13.0),
        "days": int(acc.get("days") or 30),
    }


def enabled(cfg):
    return bool(_settings(cfg)["token"])


def _call(cfg, method, payload, timeout=30):
    settings = _settings(cfg)
    if not settings["token"]:
        raise PaymentError("не задан payments.token")
    base = TEST_URL if settings["testnet"] else PROD_URL
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        base + method,
        data=body,
        headers={
            "Crypto-Pay-API-Token": settings["token"],
            "Content-Type": "application/json",
            "User-Agent": "crypto-trader-bot/1.5",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise PaymentError(f"HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:200]}") from exc
    except Exception as exc:
        raise PaymentError(f"{type(exc).__name__}: {exc}") from exc
    if not data.get("ok"):
        raise PaymentError(str(data.get("error") or "ошибка CryptoBot"))
    return data.get("result")


def _load():
    data = store.load(INVOICES_PATH, {}) or {}
    data.setdefault("items", [])
    return data


def _save(data):
    store.save(INVOICES_PATH, data)


def create(cfg, chat_id, username=""):
    """Создать счёт на подписку. Возвращает (url, сумма, дни)."""
    settings = _settings(cfg)
    days = settings["days"]
    amount = settings["price"]
    result = _call(cfg, "createInvoice", {
        "asset": settings["asset"],
        "amount": f"{amount:.2f}",
        "description": f"Доступ к боту на {days} дней",
        "payload": str(chat_id),
        "expires_in": 3600,
        "allow_comments": False,
        "allow_anonymous": False,
    })
    data = _load()
    data["items"].append({
        "invoice_id": str(result.get("invoice_id")),
        "chat_id": str(chat_id),
        "username": username,
        "amount": amount,
        "created": int(time.time()),
        "status": result.get("status") or "active",
        "url": result.get("bot_invoice_url") or result.get("mini_app_invoice_url"),
    })
    _save(data)
    link = result.get("bot_invoice_url") or result.get("mini_app_invoice_url") or ""
    return link, amount, days


def pending():
    return [item for item in _load()["items"] if item.get("status") == "active"]


def check(cfg):
    """Проверить активные счета. Возвращает список оплаченных (chat_id, сумма)."""
    items = pending()
    if not items:
        return []
    settings = _settings(cfg)
    ids = ",".join(item["invoice_id"] for item in items)
    result = _call(cfg, "getInvoices", {"invoice_ids": ids, "count": len(items)})
    paid = []
    data = _load()
    by_id = {str(row["invoice_id"]): row for row in data["items"]}
    for invoice in (result.get("items") or []):
        invoice_id = str(invoice.get("invoice_id"))
        row = by_id.get(invoice_id)
        if not row or row.get("status") != "active":
            continue
        status = invoice.get("status")
        if status == "paid":
            row["status"] = "paid"
            row["paid_at"] = int(time.time())
            amount = float(invoice.get("amount") or row.get("amount") or 0)
            access.grant(row["chat_id"], settings["days"], paid_usdt=amount, invoice_id=invoice_id)
            paid.append((row["chat_id"], amount))
        elif status in ("expired", "deleted"):
            row["status"] = status
    _save(data)
    return paid
