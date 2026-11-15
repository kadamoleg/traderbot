"""Доступ к боту: триал, подписка, выдача и отзыв.

Пользователь определяется по chat_id. Статус вычисляется на чтение:
admin (из config) — активен всегда, paid_until в будущем — подписка,
trial_until в будущем — триал, иначе доступ закрыт.
"""

import time

import store

USERS_PATH = "data/users.json"


def _load():
    data = store.load(USERS_PATH, {}) or {}
    data.setdefault("users", {})
    return data


def _save(data):
    store.save(USERS_PATH, data)


def _key(chat_id):
    return str(chat_id)


def get(chat_id):
    return _load()["users"].get(_key(chat_id))


def ensure(chat_id, username="", name="", trial_days=3, lang=""):
    """Создать пользователя с триалом, если его ещё нет."""
    data = _load()
    key = _key(chat_id)
    if key in data["users"]:
        user = data["users"][key]
        if username:
            user["username"] = username
        if name:
            user["name"] = name
        if lang and not user.get("lang"):
            user["lang"] = lang
        _save(data)
        return user
    now = int(time.time())
    user = {
        "chat_id": key,
        "username": username,
        "name": name,
        "created": now,
        "trial_until": now + int(trial_days) * 86400 if trial_days else 0,
        "paid_until": 0,
        "total_paid_usdt": 0.0,
        "blocked": False,
        "lang": lang or "",
        "invoices": [],
    }
    data["users"][key] = user
    _save(data)
    return user


def is_admin(chat_id, cfg):
    admins = (cfg.get("access") or {}).get("admin_ids") or []
    return _key(chat_id) in {str(item) for item in admins}


def status(chat_id, cfg):
    """(активен, вид доступа, дней осталось)."""
    if is_admin(chat_id, cfg):
        return True, "admin", None
    user = get(chat_id)
    if not user or user.get("blocked"):
        return False, "blocked", 0
    now = time.time()
    paid = float(user.get("paid_until") or 0)
    trial = float(user.get("trial_until") or 0)
    if paid > now:
        return True, "paid", int((paid - now) // 86400) + 1
    if trial > now:
        return True, "trial", int((trial - now) // 86400) + 1
    return False, "expired", 0


def is_active(chat_id, cfg):
    return status(chat_id, cfg)[0]


def grant(chat_id, days, paid_usdt=0.0, invoice_id=None):
    """Продлить подписку на days дней (продлевает от текущего срока)."""
    data = _load()
    key = _key(chat_id)
    user = data["users"].get(key)
    if user is None:
        user = ensure(chat_id, trial_days=0)
        data = _load()
        user = data["users"][key]
    now = int(time.time())
    base = max(now, int(user.get("paid_until") or 0))
    user["paid_until"] = base + int(days) * 86400
    if paid_usdt:
        user["total_paid_usdt"] = round(float(user.get("total_paid_usdt") or 0) + float(paid_usdt), 2)
    if invoice_id:
        user.setdefault("invoices", []).append({
            "invoice_id": str(invoice_id),
            "amount": float(paid_usdt or 0),
            "at": now,
        })
    _save(data)
    return user["paid_until"]


def revoke(chat_id):
    data = _load()
    user = data["users"].get(_key(chat_id))
    if not user:
        return False
    user["paid_until"] = 0
    user["trial_until"] = 0
    user["blocked"] = True
    _save(data)
    return True


def unblock(chat_id):
    data = _load()
    user = data["users"].get(_key(chat_id))
    if not user:
        return False
    user["blocked"] = False
    _save(data)
    return True


def active_chats(cfg):
    """Кому рассылать сводку."""
    data = _load()
    chats = []
    for key in data["users"]:
        if is_active(key, cfg):
            chats.append(key)
    for admin in (cfg.get("access") or {}).get("admin_ids") or []:
        if str(admin) not in chats:
            chats.append(str(admin))
    return chats


def stats():
    data = _load()
    users = data["users"]
    now = time.time()
    paid = sum(1 for user in users.values() if float(user.get("paid_until") or 0) > now)
    trial = sum(
        1 for user in users.values()
        if float(user.get("trial_until") or 0) > now and float(user.get("paid_until") or 0) <= now
    )
    revenue = sum(float(user.get("total_paid_usdt") or 0) for user in users.values())
    return {
        "total": len(users),
        "paid": paid,
        "trial": trial,
        "expired": len(users) - paid - trial,
        "revenue_usdt": round(revenue, 2),
    }


def expiring(days=3):
    """Кто закончится в ближайшие дни — для напоминания."""
    data = _load()
    now = time.time()
    border = now + int(days) * 86400
    out = []
    for user in data["users"].values():
        paid = float(user.get("paid_until") or 0)
        if now < paid <= border:
            out.append(user)
    return out


def set_lang(chat_id, lang):
    """Сохранить выбранный язык."""
    data = _load()
    user = data["users"].get(_key(chat_id))
    if not user:
        return False
    user["lang"] = "en" if str(lang).lower().startswith("en") else "ru"
    _save(data)
    return True


def get_lang(chat_id):
    user = get(chat_id) or {}
    return user.get("lang") or ""


def set_upscale(chat_id, api_key, account_id=""):
    """Привязать личный ключ Upscale к пользователю."""
    data = _load()
    user = data["users"].get(_key(chat_id))
    if user is None:
        return False
    user["upscale"] = {
        "api_key": (api_key or "").strip(),
        "account_id": (account_id or "").strip(),
    }
    _save(data)
    return True


def _venues(chat_id):
    """Все подключённые площадки пользователя."""
    user = get(chat_id) or {}
    venues = dict(user.get("venues") or {})
    legacy = user.get("upscale") or {}
    if legacy.get("api_key") and "upscale" not in venues:
        venues["upscale"] = legacy
    return venues


def set_venue(chat_id, venue, creds):
    """Привязать площадку: upscale, binance, bybit, okx."""
    data = _load()
    user = data["users"].get(_key(chat_id))
    if user is None:
        return False
    venues = dict(user.get("venues") or {})
    venues[venue] = {key: (value or "").strip() for key, value in creds.items()}
    user["venues"] = venues
    if venue == "upscale":
        user["upscale"] = venues[venue]
    _save(data)
    return True


def get_venues(chat_id):
    return _venues(chat_id)


def get_venue(chat_id, venue):
    return _venues(chat_id).get(venue) or {}


def clear_venue(chat_id, venue=None):
    """Отключить одну площадку или все."""
    data = _load()
    user = data["users"].get(_key(chat_id))
    if not user:
        return []
    venues = dict(user.get("venues") or {})
    removed = list(venues) if venue is None else [venue]
    for name in removed:
        venues.pop(name, None)
    user["venues"] = venues
    user.pop("upscale", None)
    _save(data)
    return [name for name in removed if name]


def get_upscale(chat_id):
    """Личный ключ Upscale (совместимость)."""
    return get_venue(chat_id, "upscale")


def clear_upscale(chat_id):
    data = _load()
    user = data["users"].get(_key(chat_id))
    if not user:
        return False
    user.pop("upscale", None)
    _save(data)
    return True


def connected_users():
    """Кто подключил личный счёт."""
    data = _load()
    return [
        user for user in data["users"].values()
        if (user.get("upscale") or {}).get("api_key") or (user.get("venues") or {})
    ]
