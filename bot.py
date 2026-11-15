"""Телеграм-бот: ежедневная сводка по крипте, сырью и акциям, сетапы в обе стороны.

Запуск:
    python bot.py              — бот со сводкой по расписанию
    python bot.py --dry-run    — один расчёт и вывод в консоль, без Telegram
    python bot.py --once       — отправить сводку сейчас и выйти
"""

import argparse
import json
import os
import re
import sys
import threading
import time
import traceback
import socket
import urllib.error
import uuid
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import access
import critic
import exchanges
import i18n
import instruments
import journal
import market
import news
import payments
import pipeline
import render
import signals
import store
import sync
import lessons

CONFIG_PATH = "config.json"
STATE_PATH = "data/state.json"
LOG_PATH = "bot.log"
MSK = timezone(timedelta(hours=3))
USER_AGENT = "crypto-trader-bot/1.2"

DEFAULTS = {
    "telegram_token": "",
    "chat_id": "",
    "quote": "USDT",
    "equity_usd": 1000,
    "risk_pct": 1.0,
    "min_score": 60,
    "min_rr": 1.5,
    "atr_mult": 1.2,
    "rr": [1.5, 2.5],
    "max_positions": 5,
    "daily_time": "09:00",
    "check_minutes": 30,
    "news_hours": 24,
    "news_limit": 6,
    "workers": 8,
    "timeframes": {
        "crypto": {"trend": "1d", "entry": "4h"},
        "equity": {"trend": "1d", "entry": "1h"},
    },
    "sources": news.DEFAULT_SOURCES,
}

FREE_COMMANDS = {"/start", "/help", "/pay", "/status", "/lang"}

TEXT_COMMANDS = {
    "💳 Подписка": "/pay",
    "📊 Сводка": "/now",
    "🎯 Сетапы": "/top5",
    "📈 Позиции": "/positions",
    "📄 Дневник": "/csv",
    "🏦 Счёт": "/account",
    "❓ Помощь": "/help",
}


HELP = """<b>Мультирыночный бот</b>

Следит за криптой (Binance), сырьём и акциями (Yahoo) в обе стороны — лонг и шорт.
Каждый день в {time} MSK присылает: обзор рынка, новости, сделки дня с готовыми
стопом и целями, открытые бумажные позиции и статистику.

/now — сводка прямо сейчас
/trade — только сетапы
/news — только новости
/positions — открытые позиции (включая реальные с Upscale)
/sync — подтянуть позиции и счёт с Upscale
/top5 — пять лучших сетапов
/csv — выгрузить дневник сделок файлом
/stats — статистика в R
/coins — сколько инструментов и порог
/add SOL long 150 140 — добавить свою сделку (вход, стоп)
/add SOL short 150 160 135 125 — то же с целями TP1 и TP2
/close SOL 152 — закрыть свою сделку (цена необязательна)
/help — эта справка

Ордера не отправляются: сделки пишутся в бумажный журнал, бот сам следит за стопом
и целями и сообщает, когда они сработали."""


def load_config():
    """Читает конфиг: сначала из переменной окружения, потом из файла."""
    cfg = dict(DEFAULTS)

    # 1. Полный конфиг из переменной окружения (для Railway)
    env_config = os.environ.get("CONFIG_JSON")
    if env_config:
        try:
            data = json.loads(env_config)
            if isinstance(data, dict):
                cfg.update(data)
                print("Конфиг загружен из переменной CONFIG_JSON", flush=True)
            else:
                raise SystemExit("CONFIG_JSON должен быть JSON-объектом { ... }")
        except json.JSONDecodeError as exc:
            raise SystemExit(f"CONFIG_JSON не является валидным JSON: {exc}")
    else:
        # 2. Обычный файл (локальный запуск)
        path = os.path.abspath(CONFIG_PATH)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"config.json не читается как JSON: {exc.msg}\n"
                    f"строка {exc.lineno}, колонка {exc.colno} — проверьте запятые, кавычки и скобки.\n"
                    f"Файл: {path}"
                )
            except OSError as exc:
                raise SystemExit(f"config.json не открывается: {exc}")
            if not isinstance(data, dict):
                raise SystemExit("config.json должен содержать объект в фигурных скобках { ... }")
            cfg.update(data)

    # 3. Возможность переопределить токен и chat_id отдельно
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if token:
        cfg["telegram_token"] = token
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if chat:
        cfg["chat_id"] = chat

    return cfg


def state():
    data = store.load(STATE_PATH, {}) or {}
    data.setdefault("chat_id", "")
    data.setdefault("last_daily", "")
    data.setdefault("last_evening", "")
    data.setdefault("last_expiry_notice", "")
    data.setdefault("seen_news", [])
    data.setdefault("last_update_id", 0)
    data.setdefault("pending", [])
    return data


def save_state(data):
    data["seen_news"] = data["seen_news"][-500:]
    store.save(STATE_PATH, data)


def now_msk():
    return datetime.now(MSK)


def lang_of(chat_id, cfg):
    """Язык пользователя: его выбор, иначе язык по умолчанию из конфига."""
    user = access.get(chat_id) or {}
    lang = user.get("lang") or (cfg.get("lang") or i18n.DEFAULT_LANG)
    return i18n.normalize(lang)


_LOG_LOCK = threading.Lock()

# коды Windows/posix, которыми ОС сообщает «сети нет»
NETWORK_ERRNOS = {10050, 10051, 10060, 10061, 10065, 11001, 101, 113, 51}


def is_network_error(exc):
    """Отличить «нет сети» от «Telegram отказал»."""
    if isinstance(exc, urllib.error.URLError):
        reason = getattr(exc, "reason", None)
        code = getattr(reason, "errno", None)
        if code in NETWORK_ERRNOS:
            return True
        return isinstance(reason, OSError) and not getattr(reason, "errno", None)
    if isinstance(exc, OSError):
        return getattr(exc, "errno", None) in NETWORK_ERRNOS
    return False


def log(message, quiet=False):
    """Строка в bot.log и, если не quiet, в консоль."""
    line = f"{now_msk():%Y-%m-%d %H:%M:%S}  {message}"
    try:
        with _LOG_LOCK:
            if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 2_000_000:
                try:
                    os.replace(LOG_PATH, LOG_PATH + ".1")
                except OSError:
                    pass
            with open(LOG_PATH, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
    except OSError:
        pass
    if not quiet:
        print(line, flush=True)


def network_hint():
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    if proxy:
        return f"прокси {proxy} — проверьте, что он работает"
    return "если у вас VPN или прокси для Telegram — проверьте, что он включён; " \
           "можно задать переменную HTTPS_PROXY"


# --------------------------------------------------------------------------- telegram


def tg_call(token, method, params, timeout=40):
    url = f"https://api.telegram.org/bot{token}/{method}"
    body = urllib.parse.urlencode(params).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not payload.get("ok"):
        raise RuntimeError(payload.get("description", "telegram error"))
    return payload.get("result")


def queue_add(chat_id, text):
    """Сохранить сообщение, чтобы дослать его, когда вернётся сеть."""
    st = state()
    pending = st.get("pending") or []
    pending.append({"text": text, "at": int(time.time()), "chat_id": str(chat_id)})
    st["pending"] = pending[-20:]
    save_state(st)


def queue_flush(token, chat_id):
    """Дослать отложенные сообщения. True, если очередь пуста."""
    st = state()
    pending = list(st.get("pending") or [])
    if not pending:
        return True
    left = []
    for item in pending:
        target = item.get("chat_id") or chat_id
        try:
            tg_call(token, "sendMessage", {
                "chat_id": target, "text": item["text"],
                "parse_mode": "HTML", "disable_web_page_preview": "true",
            })
            log(f"дослано отложенное сообщение от {time.strftime('%H:%M', time.localtime(item['at']))}")
        except Exception as exc:
            if is_network_error(exc):
                left.append(item)
                left.extend(pending[pending.index(item) + 1:])
                break
            log(f"отложенное сообщение отброшено: {type(exc).__name__}: {exc}")
    st = state()
    st["pending"] = left
    save_state(st)
    return not left


def send(token, chat_id, text, queue_on_fail=True, markup=None):
    if not token or not chat_id:
        log("нет токена или chat_id — сообщение не отправлено")
        return False
    params = {
        "chat_id": chat_id, "text": text,
        "parse_mode": "HTML", "disable_web_page_preview": "true",
    }
    if markup:
        params["reply_markup"] = json.dumps(markup, ensure_ascii=False)
    try:
        tg_call(token, "sendMessage", params)
        return True
    except Exception as exc:
        if is_network_error(exc):
            if queue_on_fail:
                queue_add(chat_id, text)
            log(f"сети нет ({type(exc).__name__}: {getattr(exc, 'reason', exc)}) — "
                f"сообщение в очереди; {network_hint()}")
        else:
            log(f"telegram: {type(exc).__name__}: {exc}")
        return False


def send_document(token, chat_id, path, caption=""):
    """Отправить файл (CSV) в чат."""
    boundary = "----dsh" + uuid.uuid4().hex
    parts = []
    for name, value in (("chat_id", str(chat_id)), ("caption", caption)):
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
        f'filename="{os.path.basename(path)}"\r\nContent-Type: text/csv\r\n\r\n'.encode("utf-8")
    )
    with open(path, "rb") as handle:
        parts.append(handle.read())
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)
    url = f"https://api.telegram.org/bot{token}/sendDocument"
    request = urllib.request.Request(
        url, data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8")).get("ok")


# --------------------------------------------------------------------------- report


def legacy_owner(cfg):
    """Кому принадлежат старые записи без owner — первому администратору."""
    admins = (cfg.get("access") or {}).get("admin_ids") or []
    return str(admins[0]) if admins else None


def market_data(cfg):
    """Общая часть сводки: инструменты, новости, анализ. Считается один раз."""
    st = state()
    instrument_list, problems = instruments.build(cfg)
    items, _rest, news_errors = news.collect(
        cfg.get("sources") or news.DEFAULT_SOURCES,
        hours=int(cfg["news_hours"]),
        limit=int(cfg["news_limit"]),
        seen=set(st["seen_news"]),
        per_source=int(cfg.get("news_per_source", 2)),
        prefer_coins={item["key"] for item in instrument_list},
        tickers={item["key"] for item in instrument_list},
    )
    analyses, errors, paused = signals.analyze_all(
        instrument_list, cfg, items, workers=int(cfg.get("workers", 8))
    )
    log(f"анализ: {len(analyses)} инструментов, ошибок {len(errors)}, пауза {paused}", quiet=True)
    return {
        "analyses": analyses,
        "news": items,
        "news_errors": news_errors,
        "problems": problems,
        "errors": errors,
        "paused": paused,
        "now": now_msk(),
    }


def compose(data, cfg, chat_id, lang="ru"):
    """Личная часть: позиции этого человека, его счёт, его кандидаты."""
    owner = str(chat_id) if chat_id else None
    legacy = legacy_owner(cfg)

    open_now = journal.open_positions(owner=owner, legacy=legacy)
    held = {row.get("key") for row in open_now}
    candidates = signals.pick_trades(data["analyses"], cfg, limit=5, exclude=held)

    cooldown_minutes = int(cfg.get("news_cooldown_minutes", 0) or 0)
    cooled = set()
    if cooldown_minutes and data["news"]:
        border = time.time() - cooldown_minutes * 60
        for item in data["news"]:
            if item["stamp"] >= border:
                cooled.update(item["coins"])
        if cooled:
            candidates = [row for row in candidates if row["key"] not in cooled]

    if candidates and cfg.get("critic_enabled", True):
        candidates = critic.filter_candidates(candidates, open_now, cfg)
        candidates = candidates[:3]

    paper = [row for row in open_now if not row.get("external")]
    limit_hit = len(paper) >= int(cfg["max_positions"])
    skip_reason = ("note_limit", {"n": int(cfg["max_positions"])}) if limit_hit else None
    if limit_hit:
        candidates = []

    day_risk = journal.daily_risk(owner=owner, legacy=legacy, cfg=cfg)
    if day_risk.get("blocked") and candidates:
        skip_reason = ("note_daily_limit", {
            "limit": day_risk["daily_limit_r"],
            "used": round(day_risk["daily_limit_r"] - day_risk["headroom_r"], 1),
        })
        candidates = []

    payload = {
        "analyses": data["analyses"],
        "news": data["news"],
        "candidates": candidates,
        "now": data["now"],
        "open_now": open_now,
        "stats": journal.stats(owner=owner, legacy=legacy),
        "errors": data["errors"],
        "problems": data["problems"],
        "paused": data["paused"],
        "skip_reason": skip_reason,
        "prop": sync.account_risk(cfg, chat_id),
        "cooled": cooled if cooldown_minutes else set(),
        "day_risk": day_risk,
    }
    payload["text"] = render_report(payload, cfg, lang)
    return payload


def render_report(report, cfg, lang):
    """Собрать текст сводки из уже посчитанных данных."""
    return render.daily(
        analyses=report["analyses"],
        news_items=report["news"],
        candidates=report["candidates"],
        cfg=cfg,
        now=report["now"],
        hours=int(cfg["news_hours"]),
        open_pos=report["open_now"],
        stats=report["stats"],
        errors=report["errors"],
        problems=report["problems"],
        paused=report["paused"],
        skip_reason=report["skip_reason"],
        prop=report["prop"],
        cooled=report["cooled"] or None,
        lang=lang,
    )


def build_report(cfg, lang="ru", chat_id=None, mark_seen=False):
    """Полный отчёт для одного человека (команда /now и подобные)."""
    data = market_data(cfg)
    report = compose(data, cfg, chat_id, lang)
    if mark_seen:
        mark_news_seen(data["news"])
    return report


def mark_news_seen(items):
    st = state()
    st["seen_news"] = st["seen_news"] + [item["id"] for item in items]
    save_state(st)


def run_daily(cfg, token, chat_id=None, record=True):
    """Одна аналитика — каждому своя сводка: его позиции, его счёт, его язык."""
    data = market_data(cfg)
    targets = access.active_chats(cfg)
    if not targets and chat_id:
        targets = [str(chat_id)]
    delivered = False
    for target in targets:
        lang = lang_of(target, cfg)
        report = compose(data, cfg, target, lang)
        if send(token, target, report["text"], markup=render.main_keyboard(lang)):
            delivered = True
        if record and report["candidates"]:
            best = report["candidates"][0]
            interval = instruments.timeframes(cfg, best["class"])["entry"]
            position = journal.add(
                best["trade"], best["score"], interval=interval, owner=target
            )
            if position:
                side = i18n.t(
                    lang, "long_word" if position["side"] == "long" else "short_word"
                )
                send(token, target, i18n.t(
                    lang, "journal_added",
                    side=side, label=render.esc(position["label"]),
                    entry=market.fmt_price(position["entry"]),
                ))
    if delivered:
        mark_news_seen(data["news"])
    return delivered


def check_positions(cfg, token, chat_id):
    legacy = legacy_owner(cfg)
    for target in access.active_chats(cfg) or [str(chat_id)]:
        lang = lang_of(target, cfg)
        for event in journal.check(cfg, owner=target, legacy=legacy):
            if event["type"] == "error":
                continue
            if event["type"] == "near_stop":
                send(token, target, render.near_stop_event(event, lang))
                continue

            message = render.position_event(event, lang)
            if message:
                send(token, target, message)

            # Работа над ошибками: фиксируем закрытие (стоп / TP)
            if event["type"] in ("closed", "tp1"):
                try:
                    pos = event.get("position") or {}
                    reason = pos.get("reason") or event["type"]
                    lesson = lessons.record_close(pos, reason=reason)
                    # Краткий разбор только по стопам
                    if lesson and lesson.get("is_stop"):
                        notes = lesson.get("notes") or []
                        text = "📚 <b>Разбор стопа</b>\n" + "\n".join(
                            "• " + render.esc(n) for n in notes[:4]
                        )
                        send(token, target, text)
                except Exception as exc:
                    log(f"lessons: {type(exc).__name__}: {exc}", quiet=True)


def evening_data(cfg):
    """Общая часть вечернего итога."""
    instrument_list, _problems = instruments.build(cfg)
    analyses, _errors, _paused = signals.analyze_all(
        instrument_list, cfg, None, workers=int(cfg.get("workers", 8))
    )
    st = state()
    items, _rest, _news_errors = news.collect(
        cfg.get("sources") or news.DEFAULT_SOURCES,
        hours=12,
        limit=3,
        seen=set(st["seen_news"]),
        per_source=1,
    )
    return {"analyses": analyses, "news": items, "now": now_msk()}


def render_evening(data, cfg, chat_id, lang="ru"):
    owner = str(chat_id) if chat_id else None
    legacy = legacy_owner(cfg)
    return render.evening(
        analyses=data["analyses"],
        open_pos=journal.open_positions(owner=owner, legacy=legacy),
        stats=journal.stats(owner=owner, legacy=legacy),
        prop=sync.account_risk(cfg, chat_id),
        news_items=data["news"],
        cfg=cfg,
        now=data["now"],
        lang=lang,
    )


def handle_callback(cfg, token, chat_id, data):
    lang = lang_of(chat_id, cfg)
    if data.startswith("lang:"):
        chosen = data.split(":", 1)[1]
        access.set_lang(chat_id, chosen)
        lang = i18n.normalize(chosen)
        send(token, chat_id, i18n.t(lang, "lang_changed"), markup=render.reply_keyboard(lang))
        return
    if data == "positions":
        owner = str(chat_id)
        legacy = legacy_owner(cfg)
        sync.sync_positions(cfg, chat_id)
        send(token, chat_id, render.positions_section(
            journal.open_positions(owner=owner, legacy=legacy), lang))
    elif data == "top5":
        send(token, chat_id, i18n.t(lang, "analyzing"))
        instrument_list, _problems = instruments.build(cfg)
        analyses, _errors, _paused = signals.analyze_all(
            instrument_list, cfg, None, workers=int(cfg.get("workers", 8))
        )
        owner = str(chat_id)
        held = {row.get("key") for row in journal.open_positions(owner=owner, legacy=legacy_owner(cfg))}
        top = signals.pick_trades(
            analyses, cfg, limit=5,
            exclude=held,
            max_per_side=5,
        )
        send(token, chat_id, render.setups_section(top, cfg, lang))

        # Сразу в журнал — бот следит за стопом и TP
        added = []
        for cand in top:
            interval = instruments.timeframes(cfg, cand["class"])["entry"]
            position = journal.add(
                cand["trade"], cand["score"], interval=interval, owner=owner
            )
            if position:
                added.append(position)
        if len(added) == 1:
            pos = added[0]
            side = i18n.t(lang, "long_word" if pos["side"] == "long" else "short_word")
            send(token, chat_id, i18n.t(
                lang, "journal_added",
                side=side,
                label=render.esc(pos["label"]),
                entry=market.fmt_price(pos["entry"]),
            ))
        elif len(added) > 1:
            labels = ", ".join(render.esc(p["label"]) for p in added)
            send(token, chat_id, i18n.t(lang, "journal_added_multi", list=labels))


# --------------------------------------------------------------------------- commands


def send_paywall(cfg, token, chat_id, kind):
    lang = lang_of(chat_id, cfg)
    if not payments.enabled(cfg):
        send(token, chat_id, i18n.t(lang, "pay_off"))
        return
    try:
        url, amount, days = payments.create(cfg, chat_id)
        send(token, chat_id, render.paywall_block(kind, amount, days, lang),
             markup=render.subscribe_button(url, lang))
    except Exception as exc:
        log(f"счёт не создан: {type(exc).__name__}: {exc}")
        send(token, chat_id, i18n.t(lang, "invoice_failed"))


def handle_command(cfg, token, chat_id, text):
    command = text.strip().split()[0].lower().split("@")[0]
    lang = lang_of(chat_id, cfg)

    if command not in FREE_COMMANDS and not access.is_active(chat_id, cfg):
        send_paywall(cfg, token, chat_id, access.status(chat_id, cfg)[1])
        return

    if command in ("/pay", "/subscribe"):
        if access.is_active(chat_id, cfg):
            send(token, chat_id, i18n.t(lang, "already_active"))
            return
        send_paywall(cfg, token, chat_id, access.status(chat_id, cfg)[1])
        return

    if command == "/lang":
        access.set_lang(chat_id, lang)
        send(token, chat_id, i18n.t(lang, "lang_prompt"), markup=render.lang_keyboard())
        return

    if command == "/status":
        kind = access.status(chat_id, cfg)[1]
        left = access.status(chat_id, cfg)[2]
        user = access.get(chat_id) or {}
        until = ""
        if user.get("paid_until"):
            until = time.strftime("%d.%m.%Y", time.localtime(user["paid_until"]))
        send(token, chat_id, render.subscription_status(kind, left, until, lang),
             markup=render.reply_keyboard(lang))
        return

    if command in ("/start", "/help"):
        access.ensure(
            chat_id,
            trial_days=int((cfg.get("access") or {}).get("trial_days") or 0),
            lang=access.get_lang(chat_id) or lang,
        )
        kind = access.status(chat_id, cfg)[1]
        left = access.status(chat_id, cfg)[2]
        status_line = render.subscription_status(kind, left, "", lang)
        send(token, chat_id,
             status_line + "\n\n" + i18n.t(lang, "help", time=cfg.get("daily_time", "09:00")),
             markup=render.reply_keyboard(lang))
    elif command == "/now":
        send(token, chat_id, i18n.t(lang, "analyzing"))
        send(token, chat_id, build_report(cfg, lang, chat_id)["text"],
             markup=render.main_keyboard(lang))
    elif command == "/trade":
        send(token, chat_id, i18n.t(lang, "analyzing"))
        instrument_list, _problems = instruments.build(cfg)
        analyses, _errors, _paused = signals.analyze_all(
            instrument_list, cfg, None, workers=int(cfg.get("workers", 8))
        )
        candidates = signals.pick_trades(
            analyses, cfg, limit=3,
            exclude={row.get("key") for row in journal.open_positions()},
        )
        if candidates:
            send(token, chat_id, render.trade_section(candidates[0], cfg, lang))
            if len(candidates) > 1:
                send(token, chat_id, render.setups_section(candidates[1:], cfg, lang))
        else:
            send(token, chat_id, render.setups_section([], cfg, lang))
    elif command == "/news":
        st = state()
        items, _rest, errors = news.collect(
            cfg.get("sources") or news.DEFAULT_SOURCES,
            hours=int(cfg["news_hours"]),
            limit=int(cfg["news_limit"]),
            seen=set(st["seen_news"]),
            per_source=int(cfg.get("news_per_source", 2)),
        )
        send(token, chat_id, render.news_section(items, int(cfg["news_hours"]), lang))
        if items:
            st["seen_news"] = st["seen_news"] + [item["id"] for item in items]
            save_state(st)
        if errors:
            send(token, chat_id, i18n.t(lang, "news_errors", list=render.esc(", ".join(errors))))
    elif command in ("/add", "/addpos"):
        handle_add(cfg, token, chat_id, text, lang)
    elif command == "/close":
        handle_close(token, chat_id, text, lang)
    elif command in ("/connect", "/disconnect"):
        handle_connection(cfg, token, chat_id, text, lang)
    elif command == "/accounts":
        venues = access.get_venues(chat_id)
        if not venues:
            send(token, chat_id, i18n.t(lang, "accounts_empty"))
        else:
            lines = [i18n.t(lang, "accounts_title")]
            for name in venues:
                lines.append("• " + render.esc(venue_label(name)))
            send(token, chat_id, "\n".join(lines))
    elif command == "/csv":
        path, count = journal.export_csv(
            owner=str(chat_id), legacy=legacy_owner(cfg))
        send(token, chat_id, i18n.t(lang, "csv_sent", count=count))
        try:
            send_document(token, chat_id, path, caption=i18n.t(lang, "csv_caption"))
        except Exception as exc:
            send(token, chat_id, i18n.t(lang, "csv_fail", error=type(exc).__name__))
    elif command == "/top5":
        handle_callback(cfg, token, chat_id, "top5")
    elif command == "/account":
        summary = sync.account_summary(cfg, chat_id)
        risk = sync.account_risk(cfg, chat_id)
        if not summary.get("ok"):
            send(token, chat_id, i18n.t(
                lang, "account_missing", reason=render.esc(summary.get("message", ""))))
        else:
            lines = [
                i18n.t(lang, "account_title", short=summary["account"][:8]),
                i18n.t(lang, "account_line",
                       equity=render.usd(summary["equity"] or 0),
                       balance=render.usd(summary.get("balance") or 0)),
            ]
            if risk:
                lines.append(i18n.t(
                    lang, "account_daily",
                    loss=render.usd(risk["daily_loss"]), limit=render.usd(risk["daily_limit"]),
                    headroom=render.usd(risk["daily_headroom"]),
                ))
                lines.append(i18n.t(lang, "account_stopout",
                                    headroom=render.usd(risk["total_headroom"])))
            send(token, chat_id, "\n".join(lines), markup=render.main_keyboard(lang))
    elif command == "/positions":
        owner = str(chat_id)
        legacy = legacy_owner(cfg)
        result = sync.sync_positions(cfg, chat_id)
        message = render.positions_section(
            journal.open_positions(owner=owner, legacy=legacy), lang)
        if not result.get("ok") and result.get("message"):
            message += "\n\n" + i18n.t(
                lang, "positions_real_note", reason=render.esc(result["message"]))
        send(token, chat_id, message, markup=render.main_keyboard(lang))
    elif command == "/sync":
        send(token, chat_id, i18n.t(lang, "sync_running"))
        result = sync.sync_positions(cfg, chat_id)
        if result.get("ok"):
            message = i18n.t(lang, "sync_done", count=result["count"])
            if result.get("closed"):
                names = ", ".join(
                    render.esc(row.get("label") or row["key"]) for row in result["closed"]
                )
                message += "\n" + i18n.t(lang, "sync_closed", names=names)
            summary = sync.account_summary(cfg, chat_id)
            if summary.get("ok") and summary.get("equity") is not None:
                message += "\n" + i18n.t(lang, "sync_equity", equity=summary["equity"])
            send(token, chat_id, message)
        else:
            send(token, chat_id, i18n.t(lang, "sync_failed",
                                        reason=render.esc(result.get("message", ""))))
    elif command == "/stats":
        send(token, chat_id, render.stats_section(
            journal.stats(owner=str(chat_id), legacy=legacy_owner(cfg)), lang))
    elif command == "/coins":
        instrument_list, problems = instruments.build(cfg)
        counts = {}
        for item in instrument_list:
            counts[item["class"]] = counts.get(item["class"], 0) + 1
        lines = [i18n.t(lang, "coins_title")]
        for asset_class in render.CLASS_ORDER:
            if counts.get(asset_class):
                lines.append(f"{i18n.t(lang, asset_class)}: {counts[asset_class]}")
        lines.append(i18n.t(lang, "coins_total", total=len(instrument_list),
                            score=cfg["min_score"]))
        if problems:
            lines.append(i18n.t(lang, "coins_problems", list=render.esc(", ".join(problems[:6]))))
        send(token, chat_id, "\n".join(lines))
    elif command == "/grant" and access.is_admin(chat_id, cfg):
        parts = text.split()
        if len(parts) >= 3 and parts[1].lstrip("-").isdigit() and parts[2].isdigit():
            until = access.grant(parts[1], int(parts[2]))
            send(token, chat_id, i18n.t(
                lang, "admin_granted",
                date=time.strftime("%d.%m.%Y", time.localtime(until))))
        else:
            send(token, chat_id, i18n.t(lang, "admin_grant_usage"))
    elif command == "/revoke" and access.is_admin(chat_id, cfg):
        parts = text.split()
        ok = bool(parts[1:]) and access.revoke(parts[1])
        send(token, chat_id, i18n.t(lang, "admin_revoked" if ok else "admin_not_found"))
    elif command == "/lessons":
        send(token, chat_id, lessons.summary_text(lang))
    elif command == "/users" and access.is_admin(chat_id, cfg):
        stats = access.stats()
        send(token, chat_id, i18n.t(
            lang, "admin_report",
            total=stats["total"], paid=stats["paid"], trial=stats["trial"],
            expired=stats["expired"], revenue=stats["revenue_usdt"],
            pending=len(payments.pending()),

        ))
    else:
        send(token, chat_id, i18n.t(lang, "not_understood"))


# --------------------------------------------------------------------------- manual positions


SIDE_WORDS = {
    "long": "long", "лонг": "long", "buy": "long", "купить": "long",
    "short": "short", "шорт": "short", "sell": "short", "продать": "short",
}


def _num(value):
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _find_instrument(cfg, key):
    """Найти инструмент в списке наблюдения или на бирже (BTC, AMZN и т.п.)."""
    instrument_list, _problems = instruments.build(cfg)
    wanted = key.strip().upper()
    for item in instrument_list:
        if item["key"].upper() == wanted or item["symbol"].upper() == wanted:
            return item

    try:
        if f"{wanted}USDT" in set(market.binance_pairs()):
            return {
                "key": wanted, "label": wanted, "class": "crypto",
                "provider": "binance", "symbol": f"{wanted}USDT",
            }
    except Exception:
        pass

    candidate = {
        "key": wanted, "label": wanted, "class": "stock",
        "provider": "yahoo", "symbol": wanted,
    }
    try:
        if len(market.bars(candidate, "1d", 5)) >= 2:
            return candidate
    except Exception:
        return None
    return None


def handle_connection(cfg, token, chat_id, message, lang="ru"):
    """Подключение площадок: /connect <площадка> <ключи>, /disconnect."""
    parts = message.split()
    command = parts[0].lower()

    if command == "/disconnect":
        venue = parts[1].lower() if len(parts) > 1 else None
        removed = access.clear_venue(chat_id, venue)
        send(token, chat_id, i18n.t(
            lang, "disconnect_ok" if removed else "disconnect_none",
            venues=", ".join(venue_label(name) for name in removed),
        ))
        return

    if len(parts) < 2:
        send(token, chat_id, i18n.t(lang, "connect_usage"))
        return

    venue = parts[1].lower()
    args = parts[2:]
    if venue.startswith("usk_"):  # короткая форма: /connect usk_...
        args = [parts[1]] + parts[2:]
        venue = "upscale"

    if venue == "upscale":
        if not args or not args[0].startswith("usk_"):
            send(token, chat_id, i18n.t(lang, "connect_usage"))
            return
        access.set_venue(chat_id, "upscale", {
            "api_key": args[0], "account_id": args[1] if len(args) > 1 else "",
        })
    elif venue in exchanges.VENUES:
        fields = exchanges.VENUES[venue]["fields"]
        if len(args) < len(fields):
            send(token, chat_id, i18n.t(lang, "connect_usage"))
            return
        access.set_venue(chat_id, venue, dict(zip(fields, args)))
    else:
        send(token, chat_id, i18n.t(lang, "connect_unknown", venue=render.esc(venue)))
        return

    result = sync.sync_positions(cfg, chat_id)
    status = (result.get("venues") or {}).get(venue) or {}
    if status.get("ok"):
        send(token, chat_id, i18n.t(
            lang, "connect_ok_venue",
            venue=render.esc(venue_label(venue)),
            count=status.get("count", 0),
        ))
    else:
        send(token, chat_id, i18n.t(
            lang, "connect_bad_venue",
            venue=render.esc(venue_label(venue)),
            reason=render.esc(status.get("error") or result.get("message") or ""),
        ))


def venue_label(venue):
    if venue == "upscale":
        return "Upscale"
    return (exchanges.VENUES.get(venue) or {}).get("label", venue)


def handle_add(cfg, token, chat_id, message, lang="ru"):
    parts = message.split()[1:]
    if len(parts) < 4:
        send(token, chat_id, i18n.t(lang, "add_usage"))
        return

    key, side_raw, entry_raw, stop_raw = parts[:4]
    side = SIDE_WORDS.get(side_raw.lower())
    entry = _num(entry_raw)
    stop = _num(stop_raw)
    if not side:
        send(token, chat_id, i18n.t(lang, "add_side", value=render.esc(side_raw)))
        return
    if entry is None or stop is None:
        send(token, chat_id, i18n.t(lang, "add_numbers"))
        return

    tp1 = tp2 = qty = None
    for token_part in parts[4:]:
        lowered = token_part.lower()
        if lowered.startswith("qty="):
            qty = _num(token_part.split("=", 1)[1])
        elif tp1 is None:
            tp1 = _num(token_part)
        elif tp2 is None:
            tp2 = _num(token_part)

    instrument = _find_instrument(cfg, key)
    if not instrument:
        send(token, chat_id, i18n.t(lang, "add_not_found", value=render.esc(key)))
        return

    interval = instruments.timeframes(cfg, instrument["class"])["entry"]
    position, error = journal.add_manual(
        instrument, side, entry, stop, tp1=tp1, tp2=tp2, qty=qty, cfg=cfg,
        interval=interval, owner=str(chat_id),
    )
    if error:
        send(token, chat_id, i18n.t(lang, "add_duplicate", reason=render.esc(error)))
        return

    side_text = ("🟢 " + i18n.t(lang, "long_word")) if side == "long" else (
        "🔴 " + i18n.t(lang, "short_word")
    )
    send(token, chat_id, i18n.t(
        lang, "add_ok",
        side=side_text, label=render.esc(position["label"]),
        entry=market.fmt_price(position["entry"]), stop=market.fmt_price(position["stop"]),
        tp1=market.fmt_price(position["tp1"]), tp2=market.fmt_price(position["tp2"]),
        r1=position["rr"][0], r2=position["rr"][1], key=render.esc(position["key"]),
    ))


def handle_close(token, chat_id, message, lang="ru"):
    parts = message.split()[1:]
    if not parts:
        send(token, chat_id, i18n.t(lang, "close_usage"))
        return
    query = parts[0]
    price = _num(parts[1]) if len(parts) > 1 else None
    row = journal.close_manual(query, price, owner=str(chat_id), legacy=legacy_owner(cfg))
    if not row:
        send(token, chat_id, i18n.t(lang, "close_not_found", value=render.esc(query)))
        return
    send(token, chat_id, i18n.t(
        lang, "close_ok",
        label=render.esc(row.get("label") or row["key"]), r=row["r"],
    ))


# --------------------------------------------------------------------------- loop


def scheduler(cfg, token, chat_id):
    while True:
        try:
            st = state()
            now = now_msk()
            today = now.strftime("%Y-%m-%d")
            if now.strftime("%H:%M") >= cfg["daily_time"] and st.get("last_daily") != today:
                if run_daily(cfg, token, chat_id):
                    st = state()
                    st["last_daily"] = today
                    save_state(st)
                else:
                    log("сводка не ушла — повторю на следующем круге", quiet=True)
            evening_time = cfg.get("evening_time")
            if evening_time and now.strftime("%H:%M") >= evening_time and st.get("last_evening") != today:
                data = evening_data(cfg)
                texts = {}
                delivered = False
                for target in access.active_chats(cfg) or [str(chat_id)]:
                    lang = lang_of(target, cfg)
                    if lang not in texts:
                        texts[lang] = render_evening(data, cfg, target, lang)
                    if send(token, target, texts[lang], markup=render.reply_keyboard(lang)):
                        delivered = True
                if delivered:
                    st = state()
                    st["last_evening"] = today
                    save_state(st)
            check_positions(cfg, token, chat_id)
            if payments.enabled(cfg):
                try:
                    for payer, amount in payments.check(cfg):
                        lang = lang_of(payer, cfg)
                        kind = access.status(payer, cfg)[1]
                        left = access.status(payer, cfg)[2]
                        send(token, payer,
                             i18n.t(lang, "payment_received", amount=amount) + "\n"
                             + render.subscription_status(kind, left, "", lang))
                except Exception as exc:
                    log(f"сверка счетов: {type(exc).__name__}", quiet=True)
            st = state()
            if st.get("last_expiry_notice") != today:
                for user in access.expiring(3):
                    lang = lang_of(user["chat_id"], cfg)
                    send(token, user["chat_id"], i18n.t(lang, "expiry_notice"))
                st = state()
                st["last_expiry_notice"] = today
                save_state(st)
            synced = sync.sync_positions(cfg)
            if synced.get("ok") and synced.get("closed"):
                for target in access.active_chats(cfg) or [str(chat_id)]:
                    lang = lang_of(target, cfg)
                    for row in synced["closed"]:
                        send(token, target, i18n.t(
                            lang, "closed_on_venue",
                            label=render.esc(row.get("label") or row["key"])))
            queue_flush(token, chat_id)
        except Exception:
            log("сбой в планировщике: " + traceback.format_exc().strip().replace("\n", " | "), quiet=True)
        time.sleep(max(60, int(cfg.get("check_minutes", 30)) * 60))


def set_commands(token):
    """Меню команд в кнопке «/» — отдельно для русского и английского."""
    for lang in ("ru", "en"):
        params = {"commands": json.dumps(render.commands_menu(lang), ensure_ascii=False)}
        if lang == "en":
            params["language_code"] = "en"
        try:
            tg_call(token, "setMyCommands", params)
        except Exception as exc:
            log(f"меню команд ({lang}) не обновилось: {type(exc).__name__}", quiet=True)
    log("меню команд обновлено", quiet=True)


def text_commands():
    """Подписи кнопок обоих языков -> команды."""
    mapping = {}
    for lang in i18n.LANGUAGES:
        mapping[i18n.t(lang, "kb_summary")] = "/now"
        mapping[i18n.t(lang, "kb_setups")] = "/top5"
        mapping[i18n.t(lang, "kb_pos")] = "/positions"
        mapping[i18n.t(lang, "kb_log")] = "/csv"
        mapping[i18n.t(lang, "kb_account")] = "/account"
        mapping[i18n.t(lang, "kb_help")] = "/help"
        mapping[i18n.t(lang, "kb_pay")] = "/pay"
    return mapping


def poll(cfg, token):
    log("Бот запущен. Ctrl+C — остановить.")
    set_commands(token)
    offset = state().get("last_update_id", 0)
    delay = 3
    failures = 0
    while True:
        try:
            updates = tg_call(
                token, "getUpdates",
                {"timeout": 25, "offset": offset + 1,
                 "allowed_updates": '["message","callback_query"]'},
                timeout=45,
            )
        except Exception as exc:
            failures += 1
            if is_network_error(exc):
                log(f"сети нет, повтор через {delay} с ({network_hint()})", quiet=failures > 1)
            else:
                log(f"polling: {type(exc).__name__}: {exc}", quiet=failures > 3)
            time.sleep(delay)
            delay = min(delay * 2, 300)
            continue
        if failures:
            log(f"связь восстановлена после {failures} ошибок")
            failures = 0
        delay = 3
        queue_flush(token, state().get("chat_id", ""))
        for update in updates or []:
            offset = max(offset, int(update.get("update_id", 0)))
            st = state()
            st["last_update_id"] = offset
            callback = update.get("callback_query")
            if callback:
                chat_id = str(((callback.get("message") or {}).get("chat") or {}).get("id", ""))
                try:
                    tg_call(token, "answerCallbackQuery", {"callback_query_id": callback.get("id")})
                except Exception:
                    pass
                if chat_id and callback.get("data"):
                    handle_callback(cfg, token, chat_id, callback["data"])
                continue
            message = update.get("message") or {}
            chat_id = str((message.get("chat") or {}).get("id", ""))
            text = message.get("text", "")
            if chat_id and chat_id != st.get("chat_id"):
                st["chat_id"] = chat_id
                print(f"chat_id сохранён: {chat_id}")
            save_state(st)
            if chat_id:
                author = message.get("from") or {}
                detected = "en" if str(author.get("language_code") or "").startswith("en") else "ru"
                access.ensure(
                    chat_id,
                    username=author.get("username") or "",
                    name=author.get("first_name") or "",
                    trial_days=int((cfg.get("access") or {}).get("trial_days") or 0),
                    lang=detected,
                )
            if chat_id and text and text.strip().lower().startswith(("/connect", "/disconnect")):
                try:
                    tg_call(token, "deleteMessage", {
                        "chat_id": chat_id, "message_id": message.get("message_id"),
                    })
                except Exception:
                    pass
            if chat_id and text:
                handle_command(cfg, token, chat_id, text_commands().get(text.strip(), text))


def render_plain(text):
    plain = re.sub(r'<a href="([^"]+)">([^<]*)</a>', r"\2 (\1)", text)
    plain = re.sub(r"<[^>]+>", "", plain)
    return plain.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


def check_connection(cfg):
    """Быстрая диагностика: DNS, TCP до Telegram, токен, прокси."""
    print("1) DNS api.telegram.org:", end=" ")
    try:
        address = socket.getaddrinfo("api.telegram.org", 443, proto=socket.IPPROTO_TCP)[0][4][0]
        print("ок,", address)
    except Exception as exc:
        print("ошибка:", type(exc).__name__, exc)

    print("2) TCP 443:", end=" ")
    try:
        with socket.create_connection(("api.telegram.org", 443), timeout=8):
            print("ок")
    except Exception as exc:
        print("ошибка:", type(exc).__name__, exc, "— сеть или VPN отключены")

    print("3) токен:", end=" ")
    token = cfg.get("telegram_token", "")
    if not token:
        print("не задан в config.json")
    else:
        try:
            me = tg_call(token, "getMe", {}, timeout=10)
            print("ок, @" + str(me.get("username")))
        except Exception as exc:
            print("ошибка:", type(exc).__name__, exc)

    print("4) прокси:", os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or "не задан")


def main():
    global CONFIG_PATH
    parser = argparse.ArgumentParser(description="Мультирыночный бот: сводка и сетапы")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--check", action="store_true", help="проверить сеть и токен")
    parser.add_argument("--lang", default="", help="язык отчёта: ru или en")
    parser.add_argument("--config", default=CONFIG_PATH)
    args = parser.parse_args()

    CONFIG_PATH = args.config
    cfg = load_config()

    if args.check:
        check_connection(cfg)
        return

    if args.dry_run:
        started = time.time()
        admins = (cfg.get("access") or {}).get("admin_ids") or []
        who = str(admins[0]) if admins else (cfg.get("chat_id") or None)
        lang = args.lang or i18n.normalize(cfg.get("lang"))

        pipe = pipeline.run_pipeline(cfg, chat_id=who)
        print("=== Пайплайн (роли) ===", file=sys.stderr)
        print(pipeline.stages_summary(pipe["stages"], lang), file=sys.stderr)
        print(f"время пайплайна: {pipe['elapsed_sec']} с\n", file=sys.stderr)

        report = build_report(cfg, lang, who)
        print(render_plain(report["text"]))
        print(f"\n[расчёт занял {time.time() - started:.1f} с]", file=sys.stderr)
        return

    token = cfg.get("telegram_token", "")
    if not token:
        print("Нет telegram_token в config.json — см. README.", file=sys.stderr)
        sys.exit(2)
    chat_id = cfg.get("chat_id") or state().get("chat_id", "")
    if not chat_id:
        print("chat_id ещё не известен: напишите боту /start в Telegram.", file=sys.stderr)
        poll(cfg, token)
        return

    if args.once:
        run_daily(cfg, token, chat_id)
        return

    threading.Thread(target=scheduler, args=(cfg, token, chat_id), daemon=True).start()
    poll(cfg, token)


if __name__ == "__main__":
    main()
