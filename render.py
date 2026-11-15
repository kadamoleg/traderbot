"""Форматирование сообщений для Telegram (HTML) с поддержкой языков."""

import html

import i18n
import market

CLASS_ORDER = ["crypto", "stock", "index", "forex", "commodity", "etf"]


def esc(text):
    return html.escape(str(text), quote=False)


def usd(value):
    if value >= 1000:
        return f"{value:,.0f}".replace(",", " ")
    if value >= 1:
        return f"{value:,.2f}".replace(",", " ")
    return f"{value:.6f}".rstrip("0").rstrip(".")


def stamp(now, lang="ru"):
    return f"{now.day} {i18n.month(lang, now.month)} {now.year}, {now:%H:%M} MSK"


def _reason(lang, item):
    """Причина приходит как (ключ, параметры) — переводим на месте."""
    if isinstance(item, (tuple, list)) and len(item) == 2:
        key, params = item
        return i18n.reason(lang, key, **(params or {}))
    return str(item)


def market_section(analyses, lang="ru"):
    lines = [i18n.t(lang, "market")]
    for asset_class in CLASS_ORDER:
        group = [item for item in analyses if item["class"] == asset_class]
        if not group:
            continue
        up = sum(1 for item in group if item["change_pct"] > 0)
        down = sum(1 for item in group if item["change_pct"] < 0)
        movers = sorted(group, key=lambda item: abs(item["change_pct"]), reverse=True)[:3]
        movers_text = " · ".join(
            f"{item['label'].split(' (')[0]} {item['change_pct']:+.1f}%" for item in movers
        )
        lines.append(
            f"<b>{i18n.t(lang, asset_class)}</b> ({len(group)}): ↑{up} ↓{down}\n"
            f"  {movers_text}"
        )
    return "\n".join(lines)


def _side_word(lang, side):
    return i18n.t(lang, "long_word" if side == "long" else "short_word")


def setups_section(candidates, cfg, lang="ru"):
    if not candidates:
        return i18n.t(lang, "setups_none", score=cfg.get("min_score", 55))
    lines = [i18n.t(lang, "setups_title")]
    for item in candidates:
        trade = item["trade"]
        arrow = ("🟢 " + _side_word(lang, "long")) if trade["side"] == "long" else (
            "🔴 " + _side_word(lang, "short")
        )
        lines.append(i18n.t(
            lang, "setups_line",
            arrow=arrow, label=esc(item["label"]), score=item["score"],
            entry=market.fmt_price(trade["entry"]), stop=market.fmt_price(trade["stop"]),
            tp1=market.fmt_price(trade["tp1"]), tp2=market.fmt_price(trade["tp2"]),
        ))
    return "\n".join(lines)


def trade_section(analysis, cfg, lang="ru"):
    trade = analysis["trade"]
    side = trade["side"]
    arrow = i18n.t(lang, "long_arrow" if side == "long" else "short_arrow")
    risk_pct = trade["risk_per_unit"] / trade["entry"] * 100.0
    sign = "−" if side == "long" else "+"

    rule = trade.get("stop_rule")
    if isinstance(rule, dict):
        params = {k: v for k, v in rule.items() if k not in ("key", "note")}
        rule_text = i18n.reason(lang, "rule_" + rule.get("key", "atr"), **params)
        if rule.get("note"):
            rule_text += ", " + i18n.reason(lang, "rule_min_stop", pct=rule["note"] * 100)
    else:
        rule_text = str(rule or "")

    lines = [
        i18n.t(lang, "trade_title", label=esc(analysis["label"]), arrow=arrow),
        "",
        i18n.t(lang, "entry", price=market.fmt_price(trade["entry"])),
        i18n.t(lang, "stop", price=market.fmt_price(trade["stop"]), sign=sign,
               pct=risk_pct, rule=esc(rule_text)),
        i18n.t(lang, "tp1", price=market.fmt_price(trade["tp1"]), r=trade["rr"][0]),
        i18n.t(lang, "tp2", price=market.fmt_price(trade["tp2"]), r=trade["rr"][1]),
        "",
        i18n.t(lang, "size", qty=trade["qty"], notional=usd(trade["notional"])),
        i18n.t(lang, "risk", risk=trade["risk_usd"], pct=float(cfg.get("risk_pct", 1.0)),
               equity=usd(float(cfg.get("equity_usd", 1000)))),
        "",
        i18n.t(lang, "score", score=analysis["score"]),
    ]
    for reason in (analysis.get("reasons") or [])[:6]:
        lines.append("• " + esc(_reason(lang, reason)))
    warnings = analysis.get("warnings") or []
    if warnings:
        lines.append("")
        lines.append(i18n.t(lang, "risks_title"))
        for warning in warnings[:4]:
            lines.append("• " + esc(_reason(lang, warning)))
    if trade.get("fee_pct") is not None:
        lines.append(i18n.t(lang, "fee", fee=trade["fee_pct"]))
    lines.append("")
    lines.append(i18n.t(lang, "stop_note"))
    return "\n".join(lines)


def positions_section(positions, lang="ru"):
    if not positions:
        return i18n.t(lang, "positions_none")
    lines = [i18n.t(lang, "positions_title")]
    for row in positions:
        side = "🟢 " + _side_word(lang, row.get("side", "long")) if row.get("side", "long") == "long" \
            else "🔴 " + _side_word(lang, "short")
        label = esc(row.get("label") or row["key"])
        if row.get("external"):
            pnl = row.get("pnl_pct")
            size = row.get("size")
            entry = row.get("entry")
            price = row.get("price")
            extras = []
            if size:
                extras.append(f"{size:.6g}")
            if pnl is not None:
                extras.append(f"{pnl:+.2f}%")
            tail = (" · " + " · ".join(extras)) if extras else ""
            lines.append(
                f"🔗 {side} <b>{label}</b> · {esc(row.get('venue') or 'Upscale')}\n"
                f"  {i18n.t(lang, 'external_entry')} "
                f"${market.fmt_price(entry) if entry else '?'} · "
                f"{i18n.t(lang, 'external_now')} "
                f"${market.fmt_price(price) if price else '?'}{tail}"
            )
            continue
        origin = i18n.t(lang, "manual") if row.get("origin") == "manual" else i18n.t(lang, "bot")
        state = i18n.t(lang, "tp1_taken") if row["status"] == "partial" else i18n.t(lang, "in_work")
        lines.append(
            f"{side} <b>{label}</b> · {origin}\n"
            f"  ${market.fmt_price(row['entry'])} · ${market.fmt_price(row['stop'])} · "
            f"TP1 ${market.fmt_price(row['tp1'])} · TP2 ${market.fmt_price(row['tp2'])} — {state}"
        )
    return "\n".join(lines)


def stats_section(stats, lang="ru"):
    if not stats.get("trades"):
        return i18n.t(lang, "stats_none")
    return i18n.t(lang, "stats_title") + "\n" + i18n.t(
        lang, "stats_body",
        trades=stats["trades"], wins=stats["wins"], losses=stats["losses"],
        winrate=stats["winrate"], total_r=stats["total_r"], avg_r=stats["avg_r"],
    )


def news_section(items, hours, lang="ru"):
    if not items:
        return i18n.t(lang, "news_empty")
    lines = [i18n.t(lang, "news_title", hours=hours)]
    for item in items:
        mark = " · " + ",".join(item["coins"][:3]) if item.get("coins") else ""
        tone = "🟢" if item.get("sentiment", 0) > 0 else ("🔴" if item.get("sentiment", 0) < 0 else "▫️")
        title = esc(item["title"])
        if len(title) > 170:
            title = title[:167] + "…"
        link = item.get("link") or ""
        head = f'<a href="{esc(link)}">{title}</a>' if link else title
        lines.append(f"{tone} [{esc(item['source'])}] {head}{esc(mark)}")
    return "\n".join(lines)


def prop_block(risk, lang="ru"):
    if not risk:
        return ""
    lines = [i18n.t(lang, "prop_title")]
    lines.append(i18n.t(
        lang, "prop_equity",
        equity=usd(risk["equity"]), loss=usd(risk["daily_loss"]),
        limit=usd(risk["daily_limit"]), headroom=usd(risk["daily_headroom"]),
    ))
    lines.append(i18n.t(lang, "prop_stopout", headroom=usd(risk["total_headroom"])))
    if risk.get("consistency_ratio") is not None and risk.get("consistency_limit"):
        mark = "✅" if risk.get("consistency_met") else "⚠️"
        lines.append(i18n.t(
            lang, "prop_consistency", mark=mark,
            ratio=risk["consistency_ratio"] * 100, limit=risk["consistency_limit"] * 100,
        ))
    return "\n".join(lines)


def cooldown_block(keys, lang="ru"):
    if not keys:
        return ""
    return i18n.t(lang, "cooldown", keys=esc(", ".join(sorted(keys)[:6])))


def main_keyboard(lang="ru"):
    return {"inline_keyboard": [[
        {"text": i18n.t(lang, "kb_top5"), "callback_data": "top5"},
        {"text": i18n.t(lang, "kb_positions"), "callback_data": "positions"},
        {"text": i18n.t(lang, "kb_refresh"), "callback_data": "refresh"},
        {"text": i18n.t(lang, "kb_csv"), "callback_data": "csv"},
    ]]}


def reply_keyboard(lang="ru"):
    rows = [
        [i18n.t(lang, "kb_summary"), i18n.t(lang, "kb_setups")],
        [i18n.t(lang, "kb_pos"), i18n.t(lang, "kb_log")],
        [i18n.t(lang, "kb_account"), i18n.t(lang, "kb_help")],
        [i18n.t(lang, "kb_pay")],
    ]
    return {
        "keyboard": [[{"text": label} for label in row] for row in rows],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def commands_menu(lang="ru"):
    keys = [
        ("now", "cmd_now"), ("top5", "cmd_top5"), ("positions", "cmd_positions"),
        ("account", "cmd_account"), ("csv", "cmd_csv"), ("news", "cmd_news"),
        ("stats", "cmd_stats"), ("coins", "cmd_coins"), ("sync", "cmd_sync"),
        ("connect", "cmd_connect"),
        ("pay", "cmd_pay"), ("status", "cmd_status"), ("lang", "cmd_lang"),
        ("help", "cmd_help"),
    ]
    return [{"command": name, "description": i18n.t(lang, key)} for name, key in keys]


def paywall_block(kind, price, days, lang="ru"):
    head_key = {"expired": "paywall_expired", "blocked": "paywall_blocked"}.get(
        kind, "paywall_need"
    )
    return i18n.t(lang, head_key) + "\n\n" + i18n.t(lang, "paywall_body", price=price, days=days)


def subscribe_button(url, lang="ru"):
    return {"inline_keyboard": [[{"text": i18n.t(lang, "pay_button"), "url": url}]]}


def subscription_status(kind, days_left, until_text="", lang="ru"):
    if kind == "admin":
        return i18n.t(lang, "sub_admin")
    if kind == "paid":
        text = i18n.t(lang, "sub_paid", days=days_left)
        return text + (f"\n{until_text}" if until_text else "")
    if kind == "trial":
        return i18n.t(lang, "sub_trial", days=days_left)
    return i18n.t(lang, "sub_expired")


def daily(analyses, news_items, candidates, cfg, now, hours, open_pos, stats,
          errors=None, problems=None, paused=0, skip_reason=None, prop=None, compact=None,
          cooled=None, lang="ru"):
    report_cfg = cfg.get("report") or {}
    if compact is None:
        compact = (report_cfg.get("style") or "full") == "compact"
    if not report_cfg.get("show_skipped", False):
        paused = 0
    if not report_cfg.get("show_errors", False):
        errors = None
        problems = None
    show_disclaimer = bool(report_cfg.get("show_disclaimer", False))

    parts = [i18n.t(lang, "daily_title", stamp=stamp(now, lang)), ""]
    if not compact:
        parts.append(market_section(analyses, lang))
        parts.append("")
    parts.append(news_section(news_items[:3] if compact else news_items, hours, lang))
    parts.append("")
    if skip_reason:
        parts.append(i18n.t(lang, "no_trade", reason=esc(skip_reason)))
    elif candidates:
        parts.append(trade_section(candidates[0], cfg, lang))
        if len(candidates) > 1 and not compact:
            parts.append("")
            parts.append(setups_section(candidates[1:], cfg, lang))
    else:
        parts.append(setups_section([], cfg, lang))
    parts.append("")
    if compact:
        paper = [row for row in open_pos if not row.get("external")]
        external = len(open_pos) - len(paper)
        parts.append(i18n.t(lang, "positions_compact", paper=len(paper), external=external))
    else:
        parts.append(positions_section(open_pos, lang))
    parts.append("")
    parts.append(stats_section(stats, lang))
    if cooled:
        parts.append("")
        parts.append(cooldown_block(cooled, lang))
    if prop:
        parts.append("")
        parts.append(prop_block(prop, lang))
    if paused:
        parts.append("")
        parts.append(i18n.t(lang, "paused", count=paused))
    if problems:
        parts.append("")
        parts.append(i18n.t(lang, "problems", list=esc(", ".join(problems[:12]))))
    if errors:
        parts.append(i18n.t(lang, "errors", list=esc(", ".join(errors[:8]))))
    if show_disclaimer:
        parts.append("")
        parts.append(i18n.t(lang, "disclaimer"))
    return "\n".join(parts)[:4000]


def evening(analyses, open_pos, stats, prop, news_items, cfg, now, lang="ru"):
    parts = [i18n.t(lang, "evening_title", stamp=stamp(now, lang)), ""]
    parts.append(market_section(analyses, lang))
    parts.append("")
    parts.append(positions_section(open_pos, lang))
    parts.append("")
    parts.append(stats_section(stats, lang))
    if prop:
        parts.append("")
        parts.append(prop_block(prop, lang))
    if news_items:
        parts.append("")
        parts.append(news_section(news_items[:3], 12, lang))
    return "\n".join(parts)[:4000]


def position_event(event, lang="ru"):
    position = event["position"]
    rr1, rr2 = position.get("rr", [1.5, 2.5])
    side = _side_word(lang, position.get("side", "long"))
    label = position.get("label") or position["key"]
    if event["type"] == "tp1":
        return i18n.t(
            lang, "event_tp1", label=esc(label), side=side,
            tp1=market.fmt_price(position["tp1"]), r=rr1,
            entry=market.fmt_price(position["entry"]),
        )
    if event["type"] == "closed":
        emoji = "✅" if position["r"] > 0 else "🛑"
        return i18n.t(
            lang, "event_closed", emoji=emoji, label=esc(label), side=side,
            reason=esc(position.get("reason") or ""), r=position["r"],
        )
    return None


def near_stop_event(event, lang="ru"):
    position = event["position"]
    side = _side_word(lang, position.get("side", "long"))
    return i18n.t(
        lang, "event_near_stop",
        label=esc(position.get("label") or position["key"]), side=side,
        price=market.fmt_price(event.get("price")), stop=market.fmt_price(position["stop"]),
        gap=event.get("distance_pct") or 0.0,
    )


def lang_keyboard():
    """Выбор языка."""
    return {"inline_keyboard": [[
        {"text": "🇷🇺 Русский", "callback_data": "lang:ru"},
        {"text": "🇬🇧 English", "callback_data": "lang:en"},
    ]]}
