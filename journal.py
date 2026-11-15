"""Бумажный журнал: позиции в обе стороны, автоотслеживание стопа и целей, статистика в R."""

import pathlib
import time

import market
import store

JOURNAL_PATH = "data/journal.json"


def _load():
    data = store.load(JOURNAL_PATH, {}) or {}
    data.setdefault("positions", [])
    data.setdefault("closed", [])
    return data


def _save(data):
    store.save(JOURNAL_PATH, data)


def _belongs(row, owner, legacy=None):
    """Строка принадлежит пользователю. Старые записи без owner — администратору."""
    if owner is None:
        return True
    row_owner = row.get("owner")
    if row_owner is None:
        return legacy is not None and str(owner) == str(legacy)
    return str(row_owner) == str(owner)


def open_positions(owner=None, legacy=None):
    return [
        row for row in _load()["positions"]
        if row["status"] in ("open", "partial") and _belongs(row, owner, legacy)
    ]


def all_positions(owner=None, legacy=None):
    return [row for row in _load()["positions"] if _belongs(row, owner, legacy)]


def add(trade, score, interval="4h", owner=None):
    data = _load()
    for row in data["positions"]:
        if row["status"] in ("open", "partial") and row["symbol"] == trade["symbol"] \
                and _belongs(row, owner):
            return None
    position = {
        "id": f"{trade['symbol']}-{int(time.time())}",
        "symbol": trade["symbol"],
        "key": trade["key"],
        "label": trade["label"],
        "class": trade["class"],
        "provider": "binance" if trade["class"] == "crypto" else "yahoo",
        "interval": interval,
        "side": trade["side"],
        "entry": trade["entry"],
        "stop": trade["stop"],
        "tp1": trade["tp1"],
        "tp2": trade["tp2"],
        "qty": trade["qty"],
        "risk_usd": trade["risk_usd"],
        "rr": trade["rr"],
        "score": score,
        "opened_at": int(time.time() * 1000),
        "origin": "bot",
        "owner": str(owner) if owner is not None else None,
        "status": "open",
        "tp1_hit": False,
        "r": 0.0,
        "closed_at": None,
        "reason": None,
    }
    data["positions"].append(position)
    _save(data)
    return position


def _close(position, reason, r_value):
    position["status"] = "closed"
    position["reason"] = reason
    position["r"] = round(r_value, 3)
    position["closed_at"] = int(time.time() * 1000)


def check(cfg=None, owner=None, legacy=None):
    """Пройти по свечам с момента входа: стоп, цели и приближение к стопу."""
    data = _load()
    events = []
    changed = False
    for position in data["positions"]:
        if position["status"] not in ("open", "partial"):
            continue
        if not _belongs(position, owner, legacy):
            continue
        if position.get("external"):
            continue  # реальные позиции ведёт площадка, стопы у них свои
        rr1, rr2 = position.get("rr", [1.5, 2.5])
        instrument = {
            "symbol": position["symbol"],
            "provider": position.get("provider", "binance"),
        }
        try:
            bars = market.bars_since(
                instrument, position.get("interval", "4h"), position["opened_at"], limit=500
            )
        except Exception as exc:
            events.append({"type": "error", "position": position, "text": type(exc).__name__})
            continue

        price = None
        try:
            price = market.quote(
                {"symbol": position["symbol"], "provider": position.get("provider", "binance")}
            )["last"]
        except Exception:
            price = bars[-1]["close"] if bars else None

        is_long = position.get("side", "long") == "long"
        for bar in bars:
            if bar["t"] <= position["opened_at"]:
                continue
            hit_stop = bar["low"] <= position["stop"] if is_long else bar["high"] >= position["stop"]
            hit_tp1 = bar["high"] >= position["tp1"] if is_long else bar["low"] <= position["tp1"]
            hit_tp2 = bar["high"] >= position["tp2"] if is_long else bar["low"] <= position["tp2"]

            if hit_stop:
                if position["status"] == "partial":
                    _close(position, "безубыток после TP1", 0.5 * rr1)
                else:
                    _close(position, "стоп", -1.0)
                events.append({"type": "closed", "position": position})
                changed = True
                break
            if not position["tp1_hit"] and hit_tp1:
                position["tp1_hit"] = True
                position["status"] = "partial"
                position["stop"] = position["entry"]
                position["r"] = round(0.5 * rr1, 3)
                events.append({"type": "tp1", "position": position})
                changed = True
            if position["tp1_hit"] and hit_tp2:
                _close(position, "TP2", 0.5 * rr1 + 0.5 * rr2)
                events.append({"type": "closed", "position": position})
                changed = True
                break
        # приближение к стопу: предупредить один раз, пока не отойдём
        if price and position["status"] in ("open", "partial") and not position.get("tp1_hit"):
            threshold = float((cfg or {}).get("alert_stop_pct", 0.4)) / 100.0
            stop = position.get("stop") or 0
            if stop:
                gap = (price - stop) / price if is_long else (stop - price) / price
                if 0 <= gap <= threshold and not position.get("near_stop_alerted"):
                    position["near_stop_alerted"] = True
                    events.append({
                        "type": "near_stop",
                        "position": position,
                        "price": price,
                        "distance_pct": gap * 100.0,
                    })
                    changed = True
                elif gap > threshold * 2 and position.get("near_stop_alerted"):
                    position["near_stop_alerted"] = False
                    changed = True
    if changed:
        _save(data)
    return events


def stats(owner=None, legacy=None):
    data = _load()
    closed = [row for row in data.get("closed", []) if _belongs(row, owner, legacy)] + [
        row for row in data["positions"]
        if row["status"] == "closed" and not row.get("external") and _belongs(row, owner, legacy)
    ]
    total = len(closed)
    if not total:
        return {"trades": 0, "wins": 0, "losses": 0, "winrate": 0.0, "total_r": 0.0, "avg_r": 0.0}
    wins = sum(1 for row in closed if row["r"] > 0)
    losses = sum(1 for row in closed if row["r"] <= 0)
    total_r = sum(row["r"] for row in closed)
    return {
        "trades": total,
        "wins": wins,
        "losses": losses,
        "winrate": wins / total * 100.0,
        "total_r": total_r,
        "avg_r": total_r / total,
    }


def daily_risk(owner=None, legacy=None, cfg=None):
    """Риск за сегодня: реализованный R + открытый риск."""
    cfg = cfg or {}
    daily_limit_r = float(cfg.get("daily_loss_limit_r", 3.0))
    now = time.time()
    msk_offset = 3 * 3600
    day_start = int((now + msk_offset) // 86400) * 86400 - msk_offset

    data = _load()
    closed_today = []
    for row in data.get("closed", []) + [
        r for r in data["positions"]
        if r.get("status") == "closed" and not r.get("external")
    ]:
        if not _belongs(row, owner, legacy):
            continue
        closed_at = row.get("closed_at") or 0
        if closed_at > 1e12:
            closed_at = closed_at / 1000.0
        if closed_at >= day_start:
            closed_today.append(row)

    realized_r = sum(float(row.get("r") or 0) for row in closed_today)

    open_rows = [
        row for row in data["positions"]
        if row.get("status") in ("open", "partial")
        and not row.get("external")
        and _belongs(row, owner, legacy)
    ]
    open_risk_r = 0.0
    for row in open_rows:
        open_risk_r += 0.5 if row.get("tp1_hit") else 1.0

    used = max(0.0, -realized_r) + open_risk_r
    headroom = max(0.0, daily_limit_r - used)

    return {
        "realized_r": round(realized_r, 2),
        "open_risk_r": round(open_risk_r, 2),
        "open_count": len(open_rows),
        "daily_limit_r": daily_limit_r,
        "headroom_r": round(headroom, 2),
        "blocked": headroom < 1.0,
    }

def add_manual(instrument, side, entry, stop, tp1=None, tp2=None, qty=None, cfg=None,
               interval="4h", owner=None):
    """Добавить сделку, открытую вручную (реальную или свою)."""
    data = _load()
    for row in data["positions"]:
        if row["status"] in ("open", "partial") and row["symbol"] == instrument["symbol"] \
                and _belongs(row, owner):
            return None, f"по {instrument['key']} уже есть открытая позиция"

    entry = float(entry)
    stop = float(stop)
    if entry <= 0 or stop <= 0:
        return None, "цены должны быть положительными"
    if side == "long" and stop >= entry:
        return None, "у лонга стоп должен быть ниже входа"
    if side == "short" and stop <= entry:
        return None, "у шорта стоп должен быть выше входа"

    risk = abs(entry - stop)
    rr1, rr2 = (cfg or {}).get("rr", [1.5, 2.5])
    if tp1 is None:
        tp1 = entry + rr1 * risk if side == "long" else entry - rr1 * risk
    if tp2 is None:
        tp2 = entry + rr2 * risk if side == "long" else entry - rr2 * risk
    tp1 = float(tp1)
    tp2 = float(tp2)

    if qty is None:
        risk_usd = float((cfg or {}).get("equity_usd", 1000)) * float((cfg or {}).get("risk_pct", 1.0)) / 100.0
        qty = risk_usd / risk
    else:
        qty = float(qty)
        risk_usd = qty * risk

    position = {
        "id": f"{instrument['symbol']}-{int(time.time())}",
        "symbol": instrument["symbol"],
        "key": instrument["key"],
        "label": instrument["label"],
        "class": instrument["class"],
        "provider": instrument["provider"],
        "interval": interval,
        "side": side,
        "entry": entry,
        "stop": stop,
        "tp1": tp1,
        "tp2": tp2,
        "qty": qty,
        "risk_usd": risk_usd,
        "rr": [round(abs(tp1 - entry) / risk, 2), round(abs(tp2 - entry) / risk, 2)],
        "score": None,
        "opened_at": int(time.time() * 1000),
        "origin": "manual",
        "owner": str(owner) if owner is not None else None,
        "status": "open",
        "tp1_hit": False,
        "r": 0.0,
        "closed_at": None,
        "reason": None,
    }
    data["positions"].append(position)
    _save(data)
    return position, None


def close_manual(query, price=None, owner=None, legacy=None):
    """Закрыть позицию вручную: по id, тикеру или символу."""
    data = _load()
    query = str(query).strip()
    for row in data["positions"]:
        if row["status"] not in ("open", "partial"):
            continue
        if not _belongs(row, owner, legacy):
            continue
        keys = {row["id"].lower(), str(row.get("key", "")).lower(), str(row.get("symbol", "")).lower()}
        if query.lower() not in keys:
            continue
        if price is not None:
            risk = abs(row["entry"] - row["stop"]) or 1e-12
            move = (float(price) - row["entry"]) if row.get("side", "long") == "long" else (row["entry"] - float(price))
            row["r"] = round(move / risk, 3)
        _close(row, "закрыто вручную", row.get("r", 0.0))
        _save(data)
        return row
    return None


def upsert_external(records, owner=None, venue=None):
    """Обновить реальные позиции с площадки. Возвращает закрытые (исчезли со счёта)."""
    data = _load()
    by_id = {row["id"]: row for row in data["positions"]}
    seen = set()
    for record in records:
        seen.add(record["id"])
        if owner is not None:
            record["owner"] = str(owner)
        if venue:
            record["venue"] = venue
        row = by_id.get(record["id"])
        if row is None:
            row = {
                "status": "open",
                "origin": "upscale",
                "external": True,
                "tp1": None,
                "tp2": None,
                "stop": None,
                "tp1_hit": False,
                "r": 0.0,
                "rr": [0.0, 0.0],
                "score": None,
                "closed_at": None,
                "reason": None,
                "provider": "binance" if record["class"] == "crypto" else "yahoo",
                "interval": "4h",
            }
            row.update(record)
            data["positions"].append(row)
        else:
            if row.get("status") == "closed":
                continue
            for field in ("entry", "size", "notional", "margin", "price", "pnl_pct", "side"):
                if record.get(field) is not None:
                    row[field] = record[field]

    closed = []
    for row in data["positions"]:
        if not row.get("external") or row.get("status") not in ("open", "partial"):
            continue
        if not _belongs(row, owner):
            continue
        if venue and (row.get("venue") or "Upscale") != venue:
            continue
        if row["id"] not in seen:
            row["status"] = "closed"
            row["reason"] = "закрыто на площадке"
            row["closed_at"] = int(time.time() * 1000)
            closed.append(row)
    _save(data)
    return closed


def export_csv(path="data/journal.csv", owner=None, legacy=None):
    """Выгрузить журнал в CSV: и бумажные, и реальные позиции."""
    import csv
    import datetime

    data = _load()
    rows = []
    for row in data["positions"]:
        if not _belongs(row, owner, legacy):
            continue
        rows.append({
            "id": row.get("id"),
            "key": row.get("key"),
            "label": row.get("label"),
            "class": row.get("class"),
            "side": row.get("side"),
            "origin": row.get("origin", "bot"),
            "status": row.get("status"),
            "entry": row.get("entry"),
            "stop": row.get("stop"),
            "tp1": row.get("tp1"),
            "tp2": row.get("tp2"),
            "size": row.get("size") or row.get("qty"),
            "price": row.get("price"),
            "pnl_pct": round(row["pnl_pct"], 4) if row.get("pnl_pct") is not None else None,
            "r": row.get("r"),
            "score": row.get("score"),
            "opened_at": row.get("opened_at"),
            "closed_at": row.get("closed_at"),
            "reason": row.get("reason"),
        })
    folder = pathlib.Path(path).parent
    folder.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else [
            "id", "key", "label", "class", "side", "origin", "status", "entry", "stop",
            "tp1", "tp2", "size", "price", "pnl_pct", "r", "score", "opened_at",
            "closed_at", "reason",
        ])
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path, len(rows)
