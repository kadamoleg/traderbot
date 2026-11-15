"""Критик сетапов."""
from __future__ import annotations

def critique(analysis, open_positions=None, cfg=None):
    cfg = cfg or {}
    open_positions = open_positions or []
    notes = []
    score_penalty = 0
    trade = analysis.get("trade")
    if not trade:
        return {"verdict": "reject", "notes": ["нет рассчитанной сделки"], "penalty": 100}
    side = trade.get("side", "long")
    entry = float(trade.get("entry") or 0)
    stop = float(trade.get("stop") or 0)
    risk_pct = abs(entry - stop) / entry * 100.0 if entry else 0
    min_stop_pct = float(cfg.get("critic_min_stop_pct", 0.6))
    if risk_pct < min_stop_pct:
        notes.append(f"стоп слишком близко ({risk_pct:.2f}% < {min_stop_pct}%)")
        score_penalty += 15
    change = float(analysis.get("change_pct") or 0)
    if side == "long" and change >= 3.5:
        notes.append(f"уже выросло на {change:+.1f}% за сутки — вход поздний")
        score_penalty += 12
    if side == "short" and change <= -3.5:
        notes.append(f"уже упало на {change:+.1f}% за сутки — вход поздний")
        score_penalty += 12
    news_info = analysis.get("news") or {}
    news_score = int(news_info.get("score") or 0)
    mentions = int(news_info.get("mentions") or 0)
    if mentions and side == "long" and news_score < 0:
        notes.append("новостной фон отрицательный")
        score_penalty += 10
    if mentions and side == "short" and news_score > 0:
        notes.append("новостной фон положительный — против шорта")
        score_penalty += 10
    same_side = sum(1 for p in open_positions if p.get("side") == side and p.get("status") in ("open", "partial"))
    max_same = int(cfg.get("max_per_side", 2))
    if same_side >= max_same:
        notes.append(f"уже {same_side} позиций в ту же сторону (лимит {max_same})")
        score_penalty += 20
    for w in (analysis.get("warnings") or [])[:3]:
        if isinstance(w, (tuple, list)) and len(w) == 2:
            key = w[0]
            if key in ("rsi_overbought", "rsi_oversold", "trend_up_short", "trend_down_long", "news_against_long", "news_against_short", "daily_up", "daily_down"):
                notes.append(f"исходный анализ: {key}")
                score_penalty += 5
    try:
        import lessons
        extra, lesson_notes = lessons.apply_to_critique(analysis)
        score_penalty += extra
        notes.extend(lesson_notes)
    except Exception:
        pass
    if score_penalty >= 35:
        verdict = "reject"
    elif score_penalty >= 15:
        verdict = "caution"
    else:
        verdict = "ok"
    return {"verdict": verdict, "notes": notes, "penalty": score_penalty}

def filter_candidates(candidates, open_positions=None, cfg=None):
    result = []
    for item in candidates:
        critique_result = critique(item, open_positions, cfg)
        item = dict(item)
        item["critique"] = critique_result
        if critique_result["verdict"] == "reject":
            continue
        if critique_result["penalty"]:
            item["score"] = max(0, item.get("score", 0) - critique_result["penalty"] // 2)
        result.append(item)
    result.sort(key=lambda x: x.get("score", 0), reverse=True)
    return result
