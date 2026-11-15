"""Переводы: все пользовательские строки в одном месте.

Ключи нейтральны, язык выбирается на рендере: одна и та же сводка
считается один раз, а текст собирается под каждого пользователя.
"""

LANGUAGES = ("ru", "en")
DEFAULT_LANG = "ru"

UI = {
    "ru": {
        "months": ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"],
        "lang_name": "Русский",
        "market": "📊 <b>Рынок</b>",
        "crypto": "Крипта",
        "stock": "Акции",
        "index": "Индексы",
        "forex": "Форекс",
        "commodity": "Сырьё и металлы",
        "etf": "ETF",
        "setups_title": "🎯 <b>Сетапы дня</b>",
        "setups_none": "🎯 <b>Сетапов нет</b>\nНи один инструмент не набрал {score}/100 в обе стороны.",
        "setups_line": "{arrow} <b>{label}</b> · {score}/100\n  вход ${entry} · стоп ${stop} · TP1 ${tp1} · TP2 ${tp2}",
        "trade_title": "🏆 <b>Сделка дня: {label}</b> — {arrow}",
        "long_arrow": "🟢 <b>ЛОНГ</b>",
        "short_arrow": "🔴 <b>ШОРТ</b>",
        "long_word": "лонг",
        "short_word": "шорт",
        "entry": "Вход: <b>${price}</b>",
        "stop": "Стоп: <b>${price}</b> ({sign}{pct:.2f}%) — {rule}",
        "tp1": "TP1: <b>${price}</b> (+{r:g}R, закрыть 50%)",
        "tp2": "TP2: <b>${price}</b> (+{r:g}R)",
        "size": "Размер: <b>{qty:.6g}</b> ед. (${notional})",
        "risk": "Риск: ${risk:.2f} = {pct:g}% от ${equity}",
        "score": "Оценка сетапа: <b>{score}/100</b>",
        "risks_title": "⚠️ <b>Риски сетапа</b>",
        "fee": "Комиссия площадки: {fee:.3f}% за сторону.",
        "stop_note": "Стоп — это ордер, а не гарантия: в резком движении он может исполниться хуже.",
        "positions_title": "📈 <b>Открытые позиции</b>",
        "positions_none": "📈 <b>Открытые позиции</b>\nНет. Добавить свою: /add SOL long 150 140",
        "positions_compact": "📈 Позиции: {paper} бумажных, {external} реальных",
        "in_work": "в работе",
        "tp1_taken": "TP1 взят, безубыток",
        "manual": "✍️ вручную",
        "bot": "🤖 бот",
        "external_now": "сейчас",
        "external_entry": "вход",
        "stats_title": "📉 <b>Статистика бумажных сделок</b>",
        "stats_none": "📉 <b>Статистика</b>\nСделок ещё не было.",
        "stats_body": "Сделок: {trades} · прибыльных: {wins} · убыточных: {losses}\nWinrate: {winrate:.0f}% · суммарно {total_r:+.2f}R · в среднем {avg_r:+.2f}R",
        "news_title": "📰 <b>Новости за {hours} ч</b>",
        "news_empty": "📰 <b>Новости</b>\nСвежих новостей нет или источники недоступны.",
        "prop_title": "🏦 <b>Счёт Upscale</b>",
        "prop_equity": "equity ${equity} · дневная просадка ${loss} из ${limit} (остаток ${headroom})",
        "prop_stopout": "до стоп-аута: ${headroom}",
        "prop_consistency": "{mark} правило 30%: {ratio:.0f}% при лимите {limit:.0f}%",
        "cooldown": "⏳ Пропущены из-за свежих новостей: {keys}",
        "paused": "⏸ Закрыто или на паузе на площадке: {count} инструментов",
        "problems": "⚠️ Недоступные тикеры: {list}",
        "errors": "⚠️ Ошибки данных: {list}",
        "disclaimer": "<i>Не инвестиционная рекомендация.</i>",
        "daily_title": "🌅 <b>Сводка рынка</b> · {stamp}",
        "evening_title": "🌙 <b>Итог дня</b> · {stamp}",
        "no_trade": "🎯 <b>Сделки дня нет</b>\n{reason}",
        "event_tp1": "✅ <b>{label}</b> ({side}): TP1 ${tp1} взят.\nЗакрыто 50% (+{r:g}R), стоп остатка в безубытке ${entry}.",
        "event_closed": "{emoji} <b>{label}</b> ({side}): закрыто — {reason}.\nРезультат: {r:+.2f}R по бумажной сделке.",
        "event_near_stop": "⚠️ <b>{label}</b> ({side}) подходит к стопу: цена ${price} · стоп ${stop} ({gap:.2f}% запаса). Решение за вами.",
        "cooldown_keys": "Пропущены из-за свежих новостей: {keys}",
        "kb_top5": "Топ-5 сетапов",
        "kb_positions": "Позиции",
        "kb_refresh": "Обновить",
        "kb_csv": "Дневник CSV",
        "kb_summary": "📊 Сводка",
        "kb_setups": "🎯 Сетапы",
        "kb_pos": "📈 Позиции",
        "kb_log": "📄 Дневник",
        "kb_account": "🏦 Счёт",
        "kb_help": "❓ Помощь",
        "kb_pay": "💳 Подписка",
        "lang_changed": "Язык переключён на русский.",
        "paywall_expired": "⌛ <b>Подписка закончилась</b>",
        "paywall_blocked": "🚫 <b>Доступ закрыт</b>",
        "paywall_need": "🔒 <b>Нужна подписка</b>",
        "paywall_body": "Доступ: <b>{price:g} USDT</b> на {days} дней.\nОплата в USDT через CryptoBot — кнопка ниже, ссылка живёт час.\nПосле оплаты доступ включится автоматически в течение пяти минут.",
        "pay_button": "💳 Оплатить USDT",
        "sub_admin": "👑 <b>Администратор</b> — доступ без ограничений.",
        "sub_paid": "✅ <b>Подписка активна</b> · осталось {days} дн.",
        "sub_trial": "🎁 <b>Пробный период</b> · осталось {days} дн.",
        "sub_expired": "⌛ <b>Подписка закончилась</b>",
        "help_pay": "💳 Подписка",
        "help_status": "Мой доступ",
        "cmd_now": "Сводка рынка сейчас",
        "cmd_top5": "Пять лучших сетапов",
        "cmd_positions": "Открытые позиции",
        "cmd_account": "Счёт и запас просадки",
        "cmd_csv": "Дневник сделок файлом",
        "cmd_news": "Только новости",
        "cmd_stats": "Статистика в R",
        "cmd_coins": "Что под наблюдением",
        "cmd_sync": "Подтянуть счёт с Upscale",
        "cmd_connect": "Подключить счёт",
        "cmd_pay": "Подписка",
        "cmd_status": "Мой доступ",
        "cmd_lang": "Сменить язык",
        "cmd_help": "Справка",
        "payment_received": "✅ Оплата {amount:g} USDT получена.",
        "expiry_notice": "⏳ Подписка заканчивается через пару дней. Продлить: /pay",
        "closed_on_venue": "🔗 <b>{label}</b> закрыта на площадке.",
        "journal_added": "📝 В журнал записан {side} <b>{label}</b> от ${entry}. Слежу за стопом и целями.",
        "journal_added_multi": "📝 В журнал добавлено: {list}. Слежу за стопами и целями.",
        "connect_usage": (
            "Подключение счёта. Один раз на площадку:\n\n"
            "<code>/connect upscale usk_...</code> — проп-фирма Upscale\n"
            "<code>/connect binance KEY SECRET</code> — Binance\n"
            "<code>/connect bybit KEY SECRET</code> — Bybit\n"
            "<code>/connect okx KEY SECRET PASSPHRASE</code> — OKX\n\n"
            "Ключи бирж создавайте с правами <b>только на чтение</b>, без вывода и торговли.\n"
            "Сообщение с ключами удаляется из чата сразу после обработки.\n"
            "/accounts — что подключено, /disconnect — отключить."
        ),
        "connect_unknown": "Площадка «{venue}» не поддерживается. Список: /connect",
        "connect_ok_venue": "✅ {venue} подключён. Позиций найдено: {count}.",
        "connect_bad_venue": "⚠️ {venue}: ключ сохранён, но площадка не ответила — {reason}",
        "disconnect_ok": "🔌 Отключено: {venues}.",
        "disconnect_none": "Нечего отключать — площадки не подключены.",
        "accounts_title": "🔗 <b>Подключённые площадки</b>",
        "accounts_empty": "Площадки не подключены. /connect — инструкция.",
        "help": (
            "<b>Мультирыночный бот</b>\n\n"
            "Следит за криптой (Binance), сырьём и акциями (Yahoo) в обе стороны — лонг и шорт.\n"
            "Каждый день в {time} MSK присылает: обзор рынка, новости, сделки дня с готовыми "
            "стопом и целями, открытые бумажные позиции и статистику.\n\n"
            "/now — сводка прямо сейчас\n"
            "/top5 — пять лучших сетапов\n"
            "/positions — открытые позиции (включая реальные с Upscale)\n"
            "/account — счёт и запас просадки\n"
            "/csv — дневник сделок файлом\n"
            "/news — только новости\n"
            "/stats — статистика в R\n"
            "/coins — что под наблюдением\n"
            "/sync — подтянуть счёт с Upscale\n"
            "/pay — подписка\n"
            "/status — мой доступ\n"
            "/lang — сменить язык\n"
            "/help — эта справка\n\n"
            "Ордера не отправляются: сделки пишутся в бумажный журнал, бот сам следит за стопом "
            "и целями и сообщает, когда они сработали."
        ),
        "analyzing": "⏳ Считаю…",
        "not_understood": "Не понял команду. /help — что умею.",
        "csv_sent": "📄 Дневник: {count} записей",
        "csv_fail": "⚠️ Не смог отправить файл: {error}",
        "csv_caption": "Дневник сделок",
        "account_title": "🏦 <b>Счёт</b> {short}…",
        "account_line": "equity ${equity} · balance ${balance}",
        "account_daily": "дневная просадка ${loss} из ${limit} · остаток ${headroom}",
        "account_stopout": "до стоп-аута ${headroom}",
        "account_missing": "⚠️ {reason}",
        "add_usage": "Формат: <code>/add ТИКЕР long|short ВХОД СТОП [TP1] [TP2] [qty=0.5]</code>\nНапример: <code>/add SOL long 150 140</code>\nЦели можно не указывать — посчитаю от 1.5R и 2.5R.",
        "add_side": "Не понял направление «{value}». Нужно long или short.",
        "add_numbers": "Вход и стоп должны быть числами.",
        "add_not_found": "Не нашёл «{value}» в списке. /coins покажет, что есть.",
        "add_duplicate": "Не добавил: {reason}.",
        "add_ok": "✍️ Записал вручную: {side} <b>{label}</b>\nвход ${entry} · стоп ${stop}\nTP1 ${tp1} (+{r1:g}R) · TP2 ${tp2} (+{r2:g}R)\nСлежу за ней так же, как за своими. Закрыть: /close {key}",
        "close_usage": "Формат: <code>/close ТИКЕР [цена]</code>\nНапример: <code>/close SOL 152.4</code>",
        "close_ok": "✅ Закрыл вручную <b>{label}</b>: {r:+.2f}R.",
        "close_not_found": "Не нашёл открытую позицию по «{value}». /positions — список.",
        "pay_off": "🔒 Доступ закрыт, а приём оплаты ещё не настроен. Напишите администратору.",
        "invoice_failed": "⚠️ Не смог выставить счёт. Попробуйте позже.",
        "already_active": "Подписка уже активна. /status — сколько осталось.",
        "lang_prompt": "Выберите язык / Choose a language",
        "lang_changed": "Язык переключён на русский.",
        "admin_granted": "✅ Доступ выдан до {date}",
        "admin_grant_usage": "Формат: /grant &lt;chat_id&gt; &lt;дней&gt;",
        "admin_revoked": "🚫 Доступ отозван.",
        "admin_not_found": "Не нашёл такого пользователя.",
        "admin_report": "👥 Пользователей: {total}\n✅ С подпиской: {paid}\n🎁 На триале: {trial}\n⌛ Без доступа: {expired}\n💵 Выручка: {revenue:g} USDT\n🧾 Неоплаченных счетов: {pending}",
    },
    "en": {
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "lang_name": "English",
        "market": "📊 <b>Market</b>",
        "crypto": "Crypto",
        "stock": "Stocks",
        "index": "Indices",
        "forex": "Forex",
        "commodity": "Commodities",
        "etf": "ETF",
        "setups_title": "🎯 <b>Setups of the day</b>",
        "setups_none": "🎯 <b>No setups</b>\nNothing scored {score}/100 on either side.",
        "setups_line": "{arrow} <b>{label}</b> · {score}/100\n  entry ${entry} · stop ${stop} · TP1 ${tp1} · TP2 ${tp2}",
        "trade_title": "🏆 <b>Trade of the day: {label}</b> — {arrow}",
        "long_arrow": "🟢 <b>LONG</b>",
        "short_arrow": "🔴 <b>SHORT</b>",
        "long_word": "long",
        "short_word": "short",
        "entry": "Entry: <b>${price}</b>",
        "stop": "Stop: <b>${price}</b> ({sign}{pct:.2f}%) — {rule}",
        "tp1": "TP1: <b>${price}</b> (+{r:g}R, close 50%)",
        "tp2": "TP2: <b>${price}</b> (+{r:g}R)",
        "size": "Size: <b>{qty:.6g}</b> units (${notional})",
        "risk": "Risk: ${risk:.2f} = {pct:g}% of ${equity}",
        "score": "Setup score: <b>{score}/100</b>",
        "risks_title": "⚠️ <b>Setup risks</b>",
        "fee": "Venue fee: {fee:.3f}% per side.",
        "stop_note": "A stop is an order, not a promise: in a fast market it can fill worse.",
        "positions_title": "📈 <b>Open positions</b>",
        "positions_none": "📈 <b>Open positions</b>\nNone. Add your own: /add SOL long 150 140",
        "positions_compact": "📈 Positions: {paper} paper, {external} real",
        "in_work": "running",
        "tp1_taken": "TP1 hit, breakeven",
        "manual": "✍️ manual",
        "bot": "🤖 bot",
        "external_now": "now",
        "external_entry": "entry",
        "stats_title": "📉 <b>Paper trade stats</b>",
        "stats_none": "📉 <b>Stats</b>\nNo trades yet.",
        "stats_body": "Trades: {trades} · wins: {wins} · losses: {losses}\nWinrate: {winrate:.0f}% · total {total_r:+.2f}R · avg {avg_r:+.2f}R",
        "news_title": "📰 <b>News, last {hours} h</b>",
        "news_empty": "📰 <b>News</b>\nNo fresh news or the sources are down.",
        "prop_title": "🏦 <b>Upscale account</b>",
        "prop_equity": "equity ${equity} · daily drawdown ${loss} of ${limit} (left ${headroom})",
        "prop_stopout": "to stop-out: ${headroom}",
        "prop_consistency": "{mark} 30% rule: {ratio:.0f}% against the {limit:.0f}% cap",
        "cooldown": "⏳ Skipped on fresh news: {keys}",
        "paused": "⏸ Closed or paused on the venue: {count} instruments",
        "problems": "⚠️ Unavailable tickers: {list}",
        "errors": "⚠️ Data errors: {list}",
        "disclaimer": "<i>Not investment advice.</i>",
        "daily_title": "🌅 <b>Market digest</b> · {stamp}",
        "evening_title": "🌙 <b>Day summary</b> · {stamp}",
        "no_trade": "🎯 <b>No trade today</b>\n{reason}",
        "event_tp1": "✅ <b>{label}</b> ({side}): TP1 ${tp1} hit.\nClosed 50% (+{r:g}R), stop on the rest moved to breakeven ${entry}.",
        "event_closed": "{emoji} <b>{label}</b> ({side}): closed — {reason}.\nResult: {r:+.2f}R on the paper trade.",
        "event_near_stop": "⚠️ <b>{label}</b> ({side}) is close to the stop: price ${price} · stop ${stop} ({gap:.2f}% left). Your call.",
        "cooldown_keys": "Skipped on fresh news: {keys}",
        "kb_top5": "Top-5 setups",
        "kb_positions": "Positions",
        "kb_refresh": "Refresh",
        "kb_csv": "Journal CSV",
        "kb_summary": "📊 Digest",
        "kb_setups": "🎯 Setups",
        "kb_pos": "📈 Positions",
        "kb_log": "📄 Journal",
        "kb_account": "🏦 Account",
        "kb_help": "❓ Help",
        "kb_pay": "💳 Subscribe",
        "lang_changed": "Language switched to English.",
        "paywall_expired": "⌛ <b>Subscription expired</b>",
        "paywall_blocked": "🚫 <b>Access blocked</b>",
        "paywall_need": "🔒 <b>Subscription required</b>",
        "paywall_body": "Access: <b>{price:g} USDT</b> for {days} days.\nPaid in USDT via CryptoBot — button below, the link lives one hour.\nAfter payment access turns on automatically within five minutes.",
        "pay_button": "💳 Pay USDT",
        "sub_admin": "👑 <b>Administrator</b> — unlimited access.",
        "sub_paid": "✅ <b>Subscription active</b> · {days} days left.",
        "sub_trial": "🎁 <b>Trial period</b> · {days} days left.",
        "sub_expired": "⌛ <b>Subscription expired</b>",
        "help_pay": "Subscribe",
        "help_status": "My access",
        "cmd_now": "Market digest now",
        "cmd_top5": "Five best setups",
        "cmd_positions": "Open positions",
        "cmd_account": "Account and drawdown room",
        "cmd_csv": "Trade journal as a file",
        "cmd_news": "News only",
        "cmd_stats": "Stats in R",
        "cmd_coins": "What is watched",
        "cmd_sync": "Sync account from Upscale",
        "cmd_connect": "Connect an account",
        "cmd_pay": "Subscription",
        "cmd_status": "My access",
        "cmd_lang": "Switch language",
        "cmd_help": "Help",
        "payment_received": "✅ Payment of {amount:g} USDT received.",
        "expiry_notice": "⏳ Your subscription ends in a couple of days. Renew: /pay",
        "closed_on_venue": "🔗 <b>{label}</b> was closed on the venue.",
        "journal_added": "📝 Paper position logged: {side} <b>{label}</b> at ${entry}. Tracking the stop and targets.",
        "journal_added_multi": "📝 Added to journal: {list}. Tracking stops and targets.",
        "connect_usage": (
            "Connect an account. Once per venue:\n\n"
            "<code>/connect upscale usk_...</code> — Upscale prop firm\n"
            "<code>/connect binance KEY SECRET</code> — Binance\n"
            "<code>/connect bybit KEY SECRET</code> — Bybit\n"
            "<code>/connect okx KEY SECRET PASSPHRASE</code> — OKX\n\n"
            "Create exchange keys with <b>read-only</b> permissions, no withdrawals and no trading.\n"
            "The message with keys is deleted from the chat right after processing.\n"
            "/accounts — what is connected, /disconnect — remove."
        ),
        "connect_unknown": "Venue “{venue}” is not supported. See /connect",
        "connect_ok_venue": "✅ {venue} connected. Positions found: {count}.",
        "connect_bad_venue": "⚠️ {venue}: key saved, but the venue did not answer — {reason}",
        "disconnect_ok": "🔌 Disconnected: {venues}.",
        "disconnect_none": "Nothing to disconnect — no venues connected.",
        "accounts_title": "🔗 <b>Connected venues</b>",
        "accounts_empty": "No venues connected. /connect for instructions.",
        "help": (
            "<b>Multi-market bot</b>\n\n"
            "Watches crypto (Binance), commodities and stocks (Yahoo) both ways — long and short.\n"
            "Every day at {time} MSK it sends a market overview, news, the trade of the day with "
            "a ready stop and targets, open paper positions and stats.\n\n"
            "/now — market digest right now\n"
            "/top5 — five best setups\n"
            "/positions — open positions (including real Upscale ones)\n"
            "/account — account and drawdown room\n"
            "/csv — trade journal as a file\n"
            "/news — news only\n"
            "/stats — stats in R\n"
            "/coins — what is watched\n"
            "/sync — sync the account from Upscale\n"
            "/pay — subscription\n"
            "/status — my access\n"
            "/lang — switch language\n"
            "/help — this help\n\n"
            "No orders are sent: trades go to a paper journal, and the bot tracks the stop and "
            "targets itself, reporting when they fire."
        ),
        "analyzing": "⏳ Working…",
        "not_understood": "I did not get that. /help — what I can do.",
        "csv_sent": "📄 Journal: {count} rows",
        "csv_fail": "⚠️ Could not send the file: {error}",
        "csv_caption": "Trade journal",
        "account_title": "🏦 <b>Account</b> {short}…",
        "account_line": "equity ${equity} · balance ${balance}",
        "account_daily": "daily drawdown ${loss} of ${limit} · left ${headroom}",
        "account_stopout": "to stop-out ${headroom}",
        "account_missing": "⚠️ {reason}",
        "add_usage": "Format: <code>/add TICKER long|short ENTRY STOP [TP1] [TP2] [qty=0.5]</code>\nExample: <code>/add SOL long 150 140</code>\nTargets are optional — I compute them at 1.5R and 2.5R.",
        "add_side": "Unknown direction “{value}”. Use long or short.",
        "add_numbers": "Entry and stop must be numbers.",
        "add_not_found": "“{value}” is not in the list. /coins shows what is watched.",
        "add_duplicate": "Not added: {reason}.",
        "add_ok": "✍️ Added manually: {side} <b>{label}</b>\nentry ${entry} · stop ${stop}\nTP1 ${tp1} (+{r1:g}R) · TP2 ${tp2} (+{r2:g}R)\nTracking it like my own. Close: /close {key}",
        "close_usage": "Format: <code>/close TICKER [price]</code>\nExample: <code>/close SOL 152.4</code>",
        "close_ok": "✅ Closed manually <b>{label}</b>: {r:+.2f}R.",
        "close_not_found": "No open position for “{value}”. /positions shows the list.",
        "pay_off": "🔒 Access is closed and payments are not configured yet. Contact the administrator.",
        "invoice_failed": "⚠️ Could not create an invoice. Try again later.",
        "already_active": "Subscription is already active. /status shows how long is left.",
        "lang_prompt": "Выберите язык / Choose a language",
        "lang_changed": "Language switched to English.",
        "admin_granted": "✅ Access granted until {date}",
        "admin_grant_usage": "Format: /grant &lt;chat_id&gt; &lt;days&gt;",
        "admin_revoked": "🚫 Access revoked.",
        "admin_not_found": "No such user.",
        "admin_report": "👥 Users: {total}\n✅ Paid: {paid}\n🎁 Trial: {trial}\n⌛ No access: {expired}\n💵 Revenue: {revenue:g} USDT\n🧾 Unpaid invoices: {pending}",
    },
}

# причины сетапа: ключ -> шаблон
REASONS = {
    "ru": {
        "above_ema50": "цена выше EMA50 на дневках",
        "below_ema50": "цена ниже EMA50 на дневках",
        "ema50_above": "EMA50 выше EMA200 — тренд вверх",
        "ema50_below": "EMA50 ниже EMA200 — тренд вниз",
        "slope_up": "дневной наклон +{slope:.1f}% за 10 баров",
        "slope_down": "дневной наклон {slope:.1f}% за 10 баров",
        "breakout_high": "пробой 20-барного максимума {level}",
        "breakdown_low": "пробой 20-барного минимума {level}",
        "pullback_up": "откат к EMA20 на рабочем ТФ — вход по тренду",
        "pullback_down": "подъём к EMA20 на рабочем ТФ — вход по тренду вниз",
        "below_ema50_tf": "цена под EMA50 на рабочем ТФ — структура слабая",
        "above_ema50_tf": "цена над EMA50 на рабочем ТФ — структура бычья",
        "trend_up_short": "дневной тренд ещё вверх — шорт против тренда",
        "trend_down_long": "дневной тренд ещё вниз — лонг против тренда",
        "rsi_up_zone": "RSI {rsi:.0f} — есть запас хода вверх",
        "rsi_down_zone": "RSI {rsi:.0f} — есть запас хода вниз",
        "rsi_overbought": "RSI {rsi:.0f} — перекупленность",
        "rsi_oversold": "RSI {rsi:.0f} — перепроданность",
        "rsi_weak": "RSI {rsi:.0f} — слабость",
        "rsi_bounce": "RSI {rsi:.0f} — сильный отскок",
        "volume": "объём выше среднего на {z:.1f}σ",
        "news_positive": "новостной фон положительный ({count})",
        "news_negative": "новостной фон отрицательный ({count})",
        "news_against_short": "новостной фон положительный — против шорта",
        "news_against_long": "новостной фон отрицательный — против лонга",
        "daily_up": "за сутки {change:+.1f}% — шорт против движения",
        "daily_down": "за сутки {change:+.1f}% — лонг идёт против движения",
        "bearish_bar": "последняя свеча крупная медвежья",
        "bullish_bar": "последняя свеча крупная бычья",
        "funding_high": "фандинг {rate:+.3f}% — лонги переплачивают",
        "funding_low": "фандинг {rate:+.3f}% — шорты переплачивают",
        "rule_atr": "{mult:g}×ATR(14) на рабочем ТФ",
        "rule_swing_low": "под минимумом 10 баров ({level})",
        "rule_swing_high": "над максимумом 10 баров ({level})",
        "rule_min_stop": "расширен до минимума площадки {pct:.2f}%",
        "note_no_setup": "ни лонг, ни шорт не набрали порог",
        "note_long_dump": "за сутки {change:+.1f}% — лонг против такого падения не берём",
        "note_short_pump": "за сутки {change:+.1f}% — шорт против такого роста не берём",
        "note_late": "цена уже далеко ушла от базы — вход поздний, пропускаем",
        "note_limit": "лимит открытых позиций ({n}) исчерпан — новые не берём",
    },
    "en": {
        "above_ema50": "price above the daily EMA50",
        "below_ema50": "price below the daily EMA50",
        "ema50_above": "EMA50 above EMA200 — uptrend",
        "ema50_below": "EMA50 below EMA200 — downtrend",
        "slope_up": "daily slope +{slope:.1f}% over 10 bars",
        "slope_down": "daily slope {slope:.1f}% over 10 bars",
        "breakout_high": "breakout above the 20-bar high {level}",
        "breakdown_low": "breakdown below the 20-bar low {level}",
        "pullback_up": "pullback to EMA20 on the working timeframe — trend entry",
        "pullback_down": "rally to EMA20 on the working timeframe — downtrend entry",
        "below_ema50_tf": "price under the working-timeframe EMA50 — weak structure",
        "above_ema50_tf": "price over the working-timeframe EMA50 — bullish structure",
        "trend_up_short": "daily trend still up — short against the trend",
        "trend_down_long": "daily trend still down — long against the trend",
        "rsi_up_zone": "RSI {rsi:.0f} — room to run up",
        "rsi_down_zone": "RSI {rsi:.0f} — room to run down",
        "rsi_overbought": "RSI {rsi:.0f} — overbought",
        "rsi_oversold": "RSI {rsi:.0f} — oversold",
        "rsi_weak": "RSI {rsi:.0f} — weak",
        "rsi_bounce": "RSI {rsi:.0f} — strong bounce",
        "volume": "volume {z:.1f}σ above average",
        "news_positive": "positive news tone ({count})",
        "news_negative": "negative news tone ({count})",
        "news_against_short": "positive news tone — against a short",
        "news_against_long": "negative news tone — against a long",
        "daily_up": "{change:+.1f}% today — short against the move",
        "daily_down": "{change:+.1f}% today — long against the move",
        "bearish_bar": "last bar is a large bearish candle",
        "bullish_bar": "last bar is a large bullish candle",
        "funding_high": "funding {rate:+.3f}% — longs pay a premium",
        "funding_low": "funding {rate:+.3f}% — shorts pay a premium",
        "rule_atr": "{mult:g}×ATR(14) on the working timeframe",
        "rule_swing_low": "below the 10-bar low ({level})",
        "rule_swing_high": "above the 10-bar high ({level})",
        "rule_min_stop": "widened to the venue minimum {pct:.2f}%",
        "note_no_setup": "neither side reached the score threshold",
        "note_long_dump": "{change:+.1f}% today — no long against such a drop",
        "note_short_pump": "{change:+.1f}% today — no short against such a rally",
        "note_late": "price already ran from the base — entry is late, skipping",
        "note_limit": "open position limit ({n}) reached — no new ones",
    },
}


def normalize(lang):
    return lang if lang in LANGUAGES else DEFAULT_LANG


def t(lang, key, **kwargs):
    """Строка интерфейса на нужном языке."""
    lang = normalize(lang)
    template = (UI.get(lang) or {}).get(key)
    if template is None:
        template = UI[DEFAULT_LANG].get(key, key)
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return template
    return template


def reason(lang, name, /, **kwargs):
    """Причина сетапа на нужном языке (имя ключа — только позиционно)."""
    lang = normalize(lang)
    template = (REASONS.get(lang) or {}).get(name)
    if template is None:
        template = REASONS[DEFAULT_LANG].get(name, name)
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return template
    return template


def month(lang, number):
    months = (UI.get(normalize(lang)) or {}).get("months") or UI[DEFAULT_LANG]["months"]
    return months[number - 1]
