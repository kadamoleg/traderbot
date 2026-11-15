"""Технический анализ и сетапы в обе стороны: long и short.

Скоринг симметричный: одно и то же состояние рынка даёт плюсы лонгу и минусы
шорту (и наоборот). Направление выбирается по большему счёту.
"""

import instruments
import market
import news as news_mod
import ta


def _both_scores(price, close4, ema50_1d, ema200_1d, ema20_4h, ema50_4h, rsi4, rsi4_prev,
                 bb_mid, don_high, don_low, volz, slope, daily_change, last_bar, atr4,
                 news_score, mentions):
    """Счёт лонга и шорта. Причины — ключи перевода, а не текст."""
    long_score = 50
    short_score = 50
    long_reasons, long_warnings = [], []
    short_reasons, short_warnings = [], []

    if price > ema50_1d:
        long_score += 10
        long_reasons.append(("above_ema50", {}))
    else:
        short_score += 10
        short_reasons.append(("below_ema50", {}))

    if ema50_1d > ema200_1d:
        long_score += 8
        long_reasons.append(("ema50_above", {}))
        short_warnings.append(("trend_up_short", {}))
    else:
        short_score += 8
        short_reasons.append(("ema50_below", {}))
        long_warnings.append(("trend_down_long", {}))

    if slope is not None:
        if slope > 0:
            long_score += 5
            long_reasons.append(("slope_up", {"slope": slope}))
        elif slope < 0:
            short_score += 5
            short_reasons.append(("slope_down", {"slope": slope}))

    if close4 > don_high:
        long_score += 12
        long_reasons.append(("breakout_high", {"level": market.fmt_price(don_high)}))
    elif close4 > ema20_4h and abs(close4 - ema20_4h) < 0.6 * atr4:
        long_score += 6
        long_reasons.append(("pullback_up", {}))

    if close4 < don_low:
        short_score += 12
        short_reasons.append(("breakdown_low", {"level": market.fmt_price(don_low)}))
    elif close4 < ema20_4h and abs(close4 - ema20_4h) < 0.6 * atr4:
        short_score += 6
        short_reasons.append(("pullback_down", {}))

    if close4 < ema50_4h:
        long_score -= 6
        long_warnings.append(("below_ema50_tf", {}))
    if close4 > ema50_4h:
        short_score -= 6
        short_warnings.append(("above_ema50_tf", {}))

    if 50 <= rsi4 <= 70:
        long_score += 6
        long_reasons.append(("rsi_up_zone", {"rsi": rsi4}))
    elif rsi4 > 78:
        long_score -= 12
        long_warnings.append(("rsi_overbought", {"rsi": rsi4}))
    elif rsi4 < 35:
        long_score -= 6
        long_warnings.append(("rsi_weak", {"rsi": rsi4}))

    if 30 <= rsi4 <= 50:
        short_score += 6
        short_reasons.append(("rsi_down_zone", {"rsi": rsi4}))
    elif rsi4 < 22:
        short_score -= 12
        short_warnings.append(("rsi_oversold", {"rsi": rsi4}))
    elif rsi4 > 65:
        short_score -= 6
        short_warnings.append(("rsi_bounce", {"rsi": rsi4}))

    if rsi4_prev is not None:
        if rsi4 > rsi4_prev:
            long_score += 3
        elif rsi4 < rsi4_prev:
            short_score += 3

    if bb_mid is not None:
        if close4 > bb_mid:
            long_score += 3
        else:
            short_score += 3

    if volz > 1.0:
        long_score += 5
        short_score += 5
        long_reasons.append(("volume", {"z": volz}))
        short_reasons.append(("volume", {"z": volz}))

    if mentions and news_score > 0:
        long_score += 5
        long_reasons.append(("news_positive", {"count": mentions}))
        short_score -= 8
        short_warnings.append(("news_against_short", {}))
    elif mentions and news_score < 0:
        short_score += 5
        short_reasons.append(("news_negative", {"count": mentions}))
        long_score -= 8
        long_warnings.append(("news_against_long", {}))

    if daily_change >= 1.0:
        long_score += 3
        short_score -= 12
        short_warnings.append(("daily_up", {"change": daily_change}))
    elif daily_change <= -1.0:
        short_score += 3
        long_score -= 12
        long_warnings.append(("daily_down", {"change": daily_change}))

    if last_bar["close"] < last_bar["open"] and (last_bar["open"] - last_bar["close"]) > 0.8 * atr4:
        long_score -= 6
        long_warnings.append(("bearish_bar", {}))
    if last_bar["close"] > last_bar["open"] and (last_bar["close"] - last_bar["open"]) > 0.8 * atr4:
        short_score -= 6
        short_warnings.append(("bullish_bar", {}))

    return (
        max(0, min(92, long_score)), max(0, min(92, short_score)),
        long_reasons, long_warnings, short_reasons, short_warnings,
    )


def _build_trade(side, instrument, price, atr4, swing_low, swing_high, cfg):
    risk_mult = float(cfg.get("atr_mult", 1.2))
    rr1, rr2 = cfg.get("rr", [1.5, 2.5])
    risk_usd = float(cfg.get("equity_usd", 1000)) * float(cfg.get("risk_pct", 1.0)) / 100.0
    min_stop = float((instrument.get("venue") or {}).get("min_stop") or 0.0)

    if side == "long":
        stop = price - max(risk_mult * atr4, price * 0.008)
        rule = {"key": "atr", "mult": risk_mult}
        if swing_low and stop < swing_low < price and (price - swing_low) <= 2.0 * atr4:
            stop = swing_low * 0.997
            rule = {"key": "swing_low", "level": market.fmt_price(swing_low)}
        if min_stop and (price - stop) / price < min_stop:
            stop = price * (1.0 - min_stop)
            rule["note"] = min_stop
        risk = price - stop
        tp1 = price + float(rr1) * risk
        tp2 = price + float(rr2) * risk
    else:
        stop = price + max(risk_mult * atr4, price * 0.008)
        rule = {"key": "atr", "mult": risk_mult}
        if swing_high and price < swing_high < stop and (swing_high - price) <= 2.0 * atr4:
            stop = swing_high * 1.003
            rule = {"key": "swing_high", "level": market.fmt_price(swing_high)}
        if min_stop and (stop - price) / price < min_stop:
            stop = price * (1.0 + min_stop)
            rule["note"] = min_stop
        risk = stop - price
        tp1 = price - float(rr1) * risk
        tp2 = price - float(rr2) * risk

    if risk <= 0:
        return None

    return {
        "symbol": instrument["symbol"],
        "key": instrument["key"],
        "label": instrument["label"],
        "class": instrument["class"],
        "side": side,
        "entry": price,
        "stop": stop,
        "stop_rule": rule,
        "tp1": tp1,
        "tp2": tp2,
        "risk_per_unit": risk,
        "risk_pct_of_price": risk / price * 100.0,
        "qty": risk_usd / risk,
        "notional": risk_usd / risk * price,
        "risk_usd": risk_usd,
        "rr": [float(rr1), float(rr2)],
        "atr": atr4,
        "fee_pct": (instrument.get("venue") or {}).get("fee_pct"),
        "venue": (instrument.get("venue") or {}).get("name"),
    }


def analyze(instrument, cfg, news_items=None):
    news_items = news_items or []
    venue = instrument.get("venue") or {}
    if venue and not venue.get("tradable", True):
        raise RuntimeError("рынок закрыт или на паузе на площадке")
    tfs = instruments.timeframes(cfg, instrument["class"])

    daily_raw = market.bars(instrument, tfs["trend"], 320)
    intraday_raw = market.bars(instrument, tfs["entry"], 320)
    daily = ta.closed(daily_raw)
    intraday = ta.closed(intraday_raw)

    if len(daily) < 210 or len(intraday) < 60:
        raise RuntimeError("мало истории")

    c1 = ta.closes(daily)
    c4 = ta.closes(intraday)
    price = float(intraday_raw[-1]["close"])
    prev_close = c1[-1]
    if not prev_close:
        raise RuntimeError("нет предыдущего закрытия")
    change_pct = (price - prev_close) / prev_close * 100.0
    if venue.get("price"):
        price = float(venue["price"])
    if venue.get("change_pct") is not None:
        change_pct = float(venue["change_pct"])

    ema50_1d = ta.ema(c1, 50)
    ema200_1d = ta.ema(c1, 200)
    ema20_4h = ta.ema(c4, 20)
    ema50_4h = ta.ema(c4, 50)
    rsi4 = ta.rsi(c4, 14)
    rsi4_prev = ta.rsi(c4[:-1], 14)
    atr4 = ta.atr(intraday, 14)
    _low, bb_mid, _high = ta.bollinger(c4, 20, 2.0)
    don_high, don_low = ta.donchian(intraday, 20)
    volz = ta.volume_z(intraday, 20)
    slope = ta.slope_pct(c1, 10)
    swing_low = ta.swing_low(intraday, 10)
    swing_high = ta.swing_high(intraday, 10)

    if None in (ema50_1d, ema200_1d, ema20_4h, ema50_4h, rsi4, atr4, don_high, don_low):
        raise RuntimeError("не хватает индикаторов")
    if volz is None:  # у индексов и форекса объём часто нулевой
        volz = 0.0

    news_score, mentions = (0, 0)
    if news_items:
        news_score, mentions = news_mod.coin_sentiment(news_items, instrument["key"])

    long_score, short_score, l_reasons, l_warnings, s_reasons, s_warnings = _both_scores(
        price, c4[-1], ema50_1d, ema200_1d, ema20_4h, ema50_4h, rsi4, rsi4_prev,
        bb_mid, don_high, don_low, volz, slope, change_pct, intraday[-1], atr4,
        news_score, mentions,
    )

    # ставка финансирования: где переплачивают, там тесно
    funding = venue.get("funding")
    if funding:
        if funding > 0.0005:
            long_score -= 5
            short_score += 3
            l_warnings.append(f"фандинг {funding * 100:+.3f}% — лонги переплачивают")
        elif funding < -0.0005:
            short_score -= 5
            long_score += 3
            s_warnings.append(f"фандинг {funding * 100:+.3f}% — шорты переплачивают")
        long_score = max(0, min(92, long_score))
        short_score = max(0, min(92, short_score))

    min_score = int(cfg.get("min_score", 55))
    side = None
    score = max(long_score, short_score)
    if long_score >= short_score and long_score >= min_score:
        side = "long"
        score = long_score
    elif short_score > long_score and short_score >= min_score:
        side = "short"
        score = short_score

    note = None
    if side is None:
        note = ("note_no_setup", {})
    elif side == "long" and change_pct <= -4.0:
        note = ("note_long_dump", {"change": change_pct})
        side = None
    elif side == "short" and change_pct >= 4.0:
        note = ("note_short_pump", {"change": change_pct})
        side = None

    trade = None
    if side:
        late = (
            (side == "long" and (price - c4[-1]) > 1.2 * atr4)
            or (side == "short" and (c4[-1] - price) > 1.2 * atr4)
        )
        if late:
            note = ("note_late", {})
        else:
            trade = _build_trade(side, instrument, price, atr4, swing_low, swing_high, cfg)

    reasons = s_reasons if side == "short" else l_reasons
    warnings = s_warnings if side == "short" else l_warnings

    return {
        "key": instrument["key"],
        "label": instrument["label"],
        "class": instrument["class"],
        "symbol": instrument["symbol"],
        "price": price,
        "change_pct": change_pct,
        "volume_usd": float(intraday_raw[-1]["volume"]) * price,
        "score": score,
        "score_long": long_score,
        "score_short": short_score,
        "direction": side,
        "reasons": reasons,
        "warnings": warnings,
        "trade": trade,
        "note": note,
        "news": {"score": news_score, "mentions": mentions},
        "indicators": {
            "ema50_1d": ema50_1d,
            "ema200_1d": ema200_1d,
            "ema20_4h": ema20_4h,
            "rsi4": rsi4,
            "atr4": atr4,
            "don_high": don_high,
            "don_low": don_low,
            "volz": volz,
            "slope": slope,
        },
    }


def analyze_all(instrument_list, cfg, news_items=None, workers=6):
    """Разобрать все инструменты параллельно: (результаты, ошибки, закрытые на паузе)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    results = []
    errors = []
    skipped = 0
    alive = []
    for inst in instrument_list:
        venue = inst.get("venue") or {}
        if venue and not venue.get("tradable", True):
            skipped += 1
            continue
        alive.append(inst)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(analyze, inst, cfg, news_items): inst for inst in alive}
        for future in as_completed(futures):
            inst = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                errors.append(f"{inst['label']}: {type(exc).__name__}: {str(exc)[:60]}")
    results.sort(key=lambda item: item["score"], reverse=True)
    return results, errors, skipped


def pick_trades(analyses, cfg, limit=3, exclude=None, max_per_side=2):
    """Лучшие сетапы. max_per_side — чтобы не набрать пять correlated-альтов в одну сторону."""
    exclude = exclude or set()
    max_per_side = int(cfg.get("max_per_side", max_per_side)) if cfg else max_per_side
    candidates = [
        item for item in analyses
        if item.get("trade") and item["key"] not in exclude
    ]
    candidates.sort(key=lambda item: (item["score"], item.get("volume_usd", 0)), reverse=True)
    picked = []
    long_taken = 0
    short_taken = 0
    for item in candidates:
        if item["direction"] == "long" and long_taken >= max_per_side:
            continue
        if item["direction"] == "short" and short_taken >= max_per_side:
            continue
        picked.append(item)
        if item["direction"] == "long":
            long_taken += 1
        else:
            short_taken += 1
        if len(picked) >= limit:
            break
    return picked
