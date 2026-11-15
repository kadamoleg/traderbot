"""Исполнитель сделок на Upscale: расчёт размера, проверка просадки, отправка ордера.

По умолчанию ничего не отправляет — печатает тикет. Отправка только с флагом --send.

    python trade.py account
    python trade.py plan BTC long --risk 100 --stop 1.5
    python trade.py open BTC long --risk 100 --stop 1.5 --send
    python trade.py positions
    python trade.py close <positionId>
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid

import bot
import upscale

FP9 = 1_000_000_000
BASE = "https://api.upscale.trade"


def to_fp9(value):
    """Человеческое число -> строка fp9."""
    return str(int(round(float(value) * FP9)))


def from_fp9(raw):
    if raw is None:
        return None
    return float(raw) / FP9


def api(method, path, token, body=None, idem=None):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "crypto-trader-bot/1.4",
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
        headers["x-idempotency-key"] = idem or str(uuid.uuid4())
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
            return response.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"{method} {path} -> {exc.code}: {detail}") from exc


# ---------------------------------------------------------------- состояние счёта


def context(cfg):
    token = (cfg.get("upscale") or {}).get("api_key", "").strip()
    if not token:
        raise SystemExit("в config.json нет upscale.api_key")
    import sync

    account_id, account, note = sync.resolve_account(token, (cfg.get("upscale") or {}).get("account_id"))
    if not account_id:
        raise SystemExit(note or "счёт не найден")
    risk = account.get("riskStatus") or {}
    equity = from_fp9(risk.get("currentEquity"))
    balance = from_fp9(risk.get("currentBalance"))
    day_start = from_fp9(risk.get("dayStartEquity"))
    initial = from_fp9(account.get("initialAccountBalance"))
    daily_pct = float(account.get("maxDailyDrawdown") or 0)
    total_pct = float(account.get("maxTotalDrawdown") or 0)

    daily_limit = initial * daily_pct / 100.0
    daily_loss = max(0.0, day_start - equity)
    total_stop = from_fp9(account.get("maxDrawdownStop")) or (initial - initial * total_pct / 100.0)

    positions = upscale.positions(account_id, token) or []
    used_margin = sum(from_fp9(row.get("margin")) or 0.0 for row in positions)

    return {
        "token": token,
        "account_id": account_id,
        "account": account,
        "equity": equity,
        "balance": balance,
        "day_start": day_start,
        "initial": initial,
        "daily_limit": daily_limit,
        "daily_loss": daily_loss,
        "daily_headroom": daily_limit - daily_loss,
        "total_stop": total_stop,
        "total_headroom": equity - total_stop,
        "used_margin": used_margin,
        "free_margin": equity - used_margin,
        "positions": positions,
        "note": note,
    }


def find_market(token, account_id, symbol):
    markets = upscale.markets(account_id, token)
    wanted = symbol.upper()
    for market in markets:
        config = market["config"]
        if config["baseAsset"].upper() == wanted or config["ticker"].upper() == wanted:
            return market
    raise SystemExit(f"нет рынка {symbol} на площадке")


def market_flags(market):
    settings = market.get("settings") or {}
    schedule = market.get("schedule") or {}
    problems = []
    if settings.get("isClosed"):
        problems.append("рынок закрыт")
    if settings.get("isPaused") or schedule.get("inPause"):
        problems.append("торговля на паузе")
    if settings.get("isCloseOnly"):
        problems.append("только закрытие")
    return problems


# ---------------------------------------------------------------- план сделки


def build_plan(cfg, ctx, market, side, risk_usd, stop_pct, rr, leverage_cap):
    config = market["config"]
    settings = market.get("settings") or {}
    price = from_fp9((market.get("state") or {}).get("indexPrice"))
    if not price:
        raise SystemExit("нет цены у рынка")

    min_stop = from_fp9(settings.get("minStopTriggerDistanceRatio")) or 0.0
    stop_pct = max(stop_pct, min_stop * 100.0)
    if stop_pct <= 0:
        raise SystemExit("стоп должен быть больше нуля")

    risk_distance = price * stop_pct / 100.0
    notional = risk_usd / (stop_pct / 100.0)

    max_leverage = upscale.max_leverage(market) or 5
    leverage = max(1.0, min(float(leverage_cap), float(max_leverage)))
    margin = notional / leverage

    if side == "long":
        stop = price - risk_distance
        take = price + risk_distance * rr
    else:
        stop = price + risk_distance
        take = price - risk_distance * rr

    return {
        "market": market,
        "marketId": market["id"],
        "ticker": config["ticker"],
        "base": config["baseAsset"].upper(),
        "side": side,
        "price": price,
        "stop": stop,
        "take": take,
        "stop_pct": stop_pct,
        "rr": rr,
        "risk_usd": risk_usd,
        "notional": notional,
        "leverage": leverage,
        "margin": margin,
        "size": notional / price,
    }


def validate(ctx, plan, market):
    problems = market_flags(market)
    if problems:
        return problems

    if plan["margin"] > ctx["free_margin"] * 0.95:
        problems.append(
            f"маржа {plan['margin']:.2f} больше свободной {ctx['free_margin']:.2f}"
        )

    if plan["risk_usd"] > ctx["daily_headroom"]:
        problems.append(
            f"риск {plan['risk_usd']:.2f} больше остатка дневной просадки "
            f"{ctx['daily_headroom']:.2f}"
        )
    elif plan["risk_usd"] > ctx["daily_headroom"] * 0.5:
        problems.append(
            f"риск {plan['risk_usd']:.2f} — больше половины остатка дневной просадки "
            f"{ctx['daily_headroom']:.2f}: второй такой убыток подряд почти наверняка "
            f"сожжёт день"
        )

    if plan["risk_usd"] > ctx["total_headroom"] * 0.25:
        problems.append(
            f"риск {plan['risk_usd']:.2f} больше четверти остатка общей просадки "
            f"{ctx['total_headroom']:.2f}"
        )
    return problems


def render(ctx, plan, problems):
    lines = [
        f"Счёт {ctx['account_id'][:8]}… equity ${ctx['equity']:.2f} "
        f"(balance ${ctx['balance']:.2f})",
        f"Дневная просадка: потеряно ${ctx['daily_loss']:.2f} из ${ctx['daily_limit']:.2f}, "
        f"остаток ${ctx['daily_headroom']:.2f}",
        f"Общая просадка: остаток ${ctx['total_headroom']:.2f}",
        f"Свободная маржа: ${ctx['free_margin']:.2f}",
        "",
        f"ТИКЕТ  {plan['side'].upper()} {plan['ticker']}",
        f"  цена входа      ${plan['price']:.6g}",
        f"  стоп            ${plan['stop']:.6g}  ({plan['stop_pct']:.2f}%)",
        f"  тейк            ${plan['take']:.6g}  ({plan['rr']:g}R)",
        f"  размер          {plan['size']:.6g} {plan['base']} "
        f"(notional ${plan['notional']:.2f})",
        f"  плечо           {plan['leverage']:.0f}x",
        f"  маржа           ${plan['margin']:.2f}",
        f"  риск при стопе  ${plan['risk_usd']:.2f}",
    ]
    if problems:
        lines.append("")
        lines.append("⚠️ ЗАМЕЧАНИЯ:")
        for problem in problems:
            lines.append("  - " + problem)
    return "\n".join(lines)


def order_body(plan, account_id):
    return {
        "accountId": account_id,
        "marketId": plan["marketId"],
        "type": "market",
        "direction": plan["side"],
        "amount": to_fp9(plan["margin"]),
        "leverage": to_fp9(plan["leverage"]),
        "stopTriggerPrice": to_fp9(plan["stop"]),
        "takeTriggerPrice": to_fp9(plan["take"]),
        "expectedAmount": "0",
    }


# ---------------------------------------------------------------- команды


def main():
    parser = argparse.ArgumentParser(description="Исполнитель сделок Upscale")
    parser.add_argument("command", choices=["account", "plan", "open", "positions", "close"])
    parser.add_argument("symbol", nargs="?")
    parser.add_argument("side", nargs="?")
    parser.add_argument("position_id", nargs="?")
    parser.add_argument("--risk", type=float, help="риск в USDT")
    parser.add_argument("--stop", type=float, default=1.5, help="стоп в процентах, по умолчанию 1.5")
    parser.add_argument("--rr", type=float, default=1.5, help="тейк в R, по умолчанию 1.5")
    parser.add_argument("--leverage", type=float, default=5.0, help="плечо (ограничено рынком)")
    parser.add_argument("--send", action="store_true", help="действительно отправить ордер")
    parser.add_argument("--json", action="store_true", help="машинный вывод")
    parser.add_argument("--config", default="config.json")
    args = parser.parse_args()

    bot.CONFIG_PATH = args.config
    cfg = bot.load_config()
    ctx = context(cfg)

    if args.command == "account":
        payload = {key: ctx[key] for key in (
            "account_id", "equity", "balance", "day_start", "daily_limit", "daily_loss",
            "daily_headroom", "total_headroom", "used_margin", "free_margin",
        )}
        payload["positions"] = len(ctx["positions"])
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    if args.command == "positions":
        for row in ctx["positions"]:
            size = from_fp9(row.get("size"))
            notional = from_fp9(row.get("notional"))
            print(f"{row['idx']}  {row.get('direction'):<5} size {size:.6g}  notional ${notional:.2f}")
        return

    if args.command == "close":
        if not args.position_id:
            raise SystemExit("нужен positionId (см. trade.py positions)")
        wanted = args.position_id.strip()
        position = None
        for row in ctx["positions"]:
            if str(row.get("idx")).startswith(wanted) or str(row.get("idx")) == wanted:
                position = row
                break
        if position is None:
            raise SystemExit(f"открытая позиция {wanted} не найдена")

        markets = upscale.markets(ctx["account_id"], ctx["token"])
        market = next((item for item in markets if item.get("id") == position.get("market")), None)
        if market is None:
            raise SystemExit("рынок позиции не найден")
        size = abs(from_fp9(position.get("size")) or 0.0)

        body = {
            "accountId": ctx["account_id"],
            "marketId": market["id"],
            "type": "take",
            "direction": position.get("direction"),
            "amount": to_fp9(size),
            "positionId": position["idx"],
            "triggerPrice": "0",
        }
        print(f"ЗАКРЫТИЕ {market['config']['ticker']} {position.get('direction')} "
              f"размер {size:.6g}")
        print(json.dumps(body, ensure_ascii=False, indent=2))
        if not args.send:
            print("\n(тикет только показан; добавьте --send, чтобы закрыть)")
            return
        status, result = api("POST", "/orders", ctx["token"], body, idem=str(uuid.uuid4()))
        print(f"\nордер на закрытие отправлен: HTTP {status}")
        print(json.dumps(result, ensure_ascii=False, indent=2)[:600])
        return

    if not args.symbol or not args.side or args.side not in ("long", "short"):
        raise SystemExit("формат: trade.py plan|open ТИКЕР long|short --risk 100 [--stop 1.5]")

    market = find_market(ctx["token"], ctx["account_id"], args.symbol)
    risk_usd = args.risk if args.risk is not None else ctx["equity"] * float(
        (cfg.get("risk_pct") or 1.0)
    ) / 100.0
    plan = build_plan(cfg, ctx, market, args.side, risk_usd, args.stop, args.rr, args.leverage)
    problems = validate(ctx, plan, market)

    if args.json:
        print(json.dumps({
            "plan": {key: plan[key] for key in (
                "ticker", "side", "price", "stop", "take", "stop_pct", "rr",
                "risk_usd", "notional", "leverage", "margin", "size",
            )},
            "problems": problems,
            "order": order_body(plan, ctx["account_id"]),
        }, ensure_ascii=False, indent=2))
    else:
        print(render(ctx, plan, problems))

    if args.command != "open":
        return

    if problems:
        raise SystemExit("\nне отправляю: есть замечания выше")
    if not args.send:
        print("\n(тикет только показан; добавьте --send, чтобы отправить)")
        return

    body = order_body(plan, ctx["account_id"])
    status, result = api("POST", "/orders", ctx["token"], body, idem=str(uuid.uuid4()))
    print(f"\nордер отправлен: HTTP {status}")
    print(json.dumps(result, ensure_ascii=False, indent=2)[:800])


if __name__ == "__main__":
    CONFIG_PATH = "config.json"
    main()
