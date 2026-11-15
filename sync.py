"""Синхронизация с площадками: Upscale и биржи.

Только чтение: ордера не отправляются. Ключи бирж — с правами только на чтение.
"""

import os

import access
import exchanges
import journal
import upscale


def _token(cfg, chat_id=None):
    """Ключ Upscale. Ключ из конфига — только для администратора."""
    personal = (access.get_venue(chat_id, "upscale").get("api_key") if chat_id else "") or ""
    if personal.strip():
        return personal.strip()
    if chat_id is None or access.is_admin(chat_id, cfg):
        settings = cfg.get("upscale") or {}
        return (settings.get("api_key") or os.environ.get("UPSCALE_API_KEY") or "").strip()
    return ""


def _wanted_account(cfg, chat_id=None):
    personal = (access.get_venue(chat_id, "upscale").get("account_id") if chat_id else "") or ""
    if personal.strip():
        return personal.strip()
    if chat_id is None or access.is_admin(chat_id, cfg):
        settings = cfg.get("upscale") or {}
        return (settings.get("account_id") or os.environ.get("UPSCALE_ACCOUNT_ID") or "").strip()
    return ""


def resolve_account(token, wanted=None):
    """Найти счёт Upscale. Возвращает (account_id, account, note)."""
    accounts = upscale._get("/accounts/with-risk-status", token) or []
    by_id = {item.get("accountId"): item for item in accounts}

    if wanted and wanted in by_id:
        return wanted, by_id[wanted], None

    for account in accounts:
        if account.get("status") == "active" and account.get("apiTrading"):
            note = None
            if wanted:
                note = f"account_id {wanted} не найден у ключа, взял активный {account['accountId']}"
            return account["accountId"], account, note

    for account in accounts:
        if account.get("status") == "active":
            return account["accountId"], account, "у активного счёта не включён API Trading"

    return None, None, "у ключа нет активных счетов"


# ---------------------------------------------------------------- Upscale

def _upscale_records(token, account_id):
    markets = upscale.markets(account_id, token)
    by_id = {item.get("id"): item for item in markets}
    rows = upscale.positions(account_id, token) or []
    records = []
    for position in rows:
        market = by_id.get(position.get("market"))
        if not market:
            continue
        config = market["config"]
        size = abs(upscale.fp9(position.get("size")) or 0.0)
        notional = upscale.fp9(position.get("notional")) or 0.0
        entry = notional / size if size else None
        price = upscale.fp9((market.get("state") or {}).get("indexPrice"))
        side = position.get("direction", "long")
        pnl_pct = None
        if entry and price:
            pnl_pct = (price - entry) / entry * 100.0
            if side == "short":
                pnl_pct = -pnl_pct
        records.append({
            "id": f"upscale:{position.get('idx')}",
            "key": config["baseAsset"].upper(),
            "label": config["ticker"],
            "symbol": config["ticker"],
            "class": upscale.market_class(market),
            "side": side,
            "entry": entry,
            "size": size,
            "notional": notional,
            "margin": upscale.fp9(position.get("margin")),
            "price": price,
            "pnl_pct": pnl_pct,
            "opened_at": position.get("openedAt"),
        })
    return records, account_id


def sync_positions(cfg, chat_id=None):
    """Подтянуть позиции со всех подключённых площадок пользователя."""
    owner = str(chat_id) if chat_id else None
    venues = dict(access.get_venues(chat_id)) if chat_id else {}
    if not venues and chat_id and access.is_admin(chat_id, cfg):
        settings = cfg.get("upscale") or {}
        if settings.get("api_key"):
            venues["upscale"] = {"api_key": settings["api_key"],
                                 "account_id": settings.get("account_id", "")}
    if not venues:
        return {"ok": False, "count": 0, "closed": [],
                "message": "нет подключённых площадок — /connect", "venues": {}}

    total = 0
    closed_all = []
    status = {}

    for venue, creds in venues.items():
        if venue == "upscale":
            token = (creds.get("api_key") or "").strip()
            if not token:
                status[venue] = {"ok": False, "error": "нет ключа"}
                continue
            try:
                account_id, _account, note = resolve_account(
                    token, (creds.get("account_id") or "").strip() or None
                )
                if not account_id:
                    raise RuntimeError(note or "счёт не найден")
                records, account_id = _upscale_records(token, account_id)
                closed = journal.upsert_external(records, owner=owner, venue="Upscale")
                total += len(records)
                closed_all.extend(closed)
                status[venue] = {"ok": True, "count": len(records), "account": account_id}
            except Exception as exc:
                status[venue] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}
            continue

        meta = exchanges.VENUES.get(venue)
        if not meta:
            status[venue] = {"ok": False, "error": "площадка не поддерживается"}
            continue
        result = exchanges.fetch(venue, creds)
        if not result.get("ok"):
            status[venue] = {"ok": False, "error": result.get("error")}
            continue
        label = meta["label"]
        records = []
        for row in result.get("records") or []:
            row["id"] = f"{venue}:{row.get('symbol')}:{row.get('side')}"
            row["opened_at"] = row.get("opened_at")
            records.append(row)
        closed = journal.upsert_external(records, owner=owner, venue=label)
        total += len(records)
        closed_all.extend(closed)
        status[venue] = {"ok": True, "count": len(records)}

    ok = any(item.get("ok") for item in status.values())
    errors = [f"{exchanges.VENUES[name]['label']}: {item['error']}"
              for name, item in status.items()
              if not item.get("ok") and item.get("error") and name in exchanges.VENUES]
    return {
        "ok": ok,
        "count": total,
        "closed": closed_all,
        "account": (status.get("upscale") or {}).get("account"),
        "venues": status,
        "message": "; ".join(errors) if errors else None,
    }


# ---------------------------------------------------------------- счёт Upscale

def account_summary(cfg, chat_id=None):
    """Equity счёта Upscale — для проверки ключа."""
    token = _token(cfg, chat_id)
    if not token:
        return {"ok": False, "message": "счёт Upscale не подключён — /connect"}
    try:
        account_id, account, note = resolve_account(token, _wanted_account(cfg, chat_id))
        if not account_id:
            return {"ok": False, "message": note or "счёт не найден"}
        risk = account.get("riskStatus") or {}
        return {
            "ok": True,
            "account": account_id,
            "equity": upscale.fp9(risk.get("currentEquity")),
            "balance": upscale.fp9(risk.get("currentBalance")),
            "status": account.get("status"),
            "note": note,
        }
    except Exception as exc:
        return {"ok": False, "message": f"{type(exc).__name__}: {str(exc)[:140]}"}


def account_risk(cfg, chat_id=None):
    """Правила Upscale: дневная и общая просадка, правило 30%."""
    token = _token(cfg, chat_id)
    if not token:
        return None
    try:
        account_id, account, _note = resolve_account(token, _wanted_account(cfg, chat_id))
        if not account_id:
            return None
        risk = account.get("riskStatus") or {}
        equity = upscale.fp9(risk.get("currentEquity")) or 0.0
        day_start = upscale.fp9(risk.get("dayStartEquity")) or equity
        initial = upscale.fp9(account.get("initialAccountBalance")) or equity
        daily_pct = float(account.get("maxDailyDrawdown") or 0)
        total_pct = float(account.get("maxTotalDrawdown") or 0)
        daily_limit = initial * daily_pct / 100.0
        daily_loss = max(0.0, day_start - equity)
        total_stop = upscale.fp9(account.get("maxDrawdownStop")) or (
            initial - initial * total_pct / 100.0
        )
        return {
            "account_id": account_id,
            "equity": equity,
            "daily_limit": daily_limit,
            "daily_loss": daily_loss,
            "daily_headroom": daily_limit - daily_loss,
            "daily_pct": daily_pct,
            "total_headroom": equity - total_stop,
            "total_pct": total_pct,
            "consistency_ratio": upscale.fp9(risk.get("consistencyRuleRatio")),
            "consistency_limit": upscale.fp9(risk.get("consistencyRuleLimit")),
            "consistency_met": bool(risk.get("consistencyRuleMet")),
        }
    except Exception:
        return None
