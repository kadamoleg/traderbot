"""Работа над ошибками: разбор стопов и штрафы к похожим сетапам."""
from __future__ import annotations
import time
from collections import Counter
import store

LESSONS_PATH = "data/lessons.json"

def _load():
    data = store.load(LESSONS_PATH, {}) or {}
    data.setdefault("events", [])
    data.setdefault("patterns", {})
    return data

def _save(data):
    data["events"] = (data.get("events") or [])[-200:]
    store.save(LESSONS_PATH, data)

def record_close(position, reason=None):
    if not position:
        return None
    r = float(position.get("r") or 0)
    close_reason = reason or position.get("reason") or ""
    side = position.get("side") or "long"
    asset_class = position.get("class") or "crypto"
    score = int(position.get("score") or 0)
    warnings = position.get("warnings") or []
    warn_keys = []
    for w in warnings:
        if isinstance(w, (list, tuple)) and w:
            warn_keys.append(str(w[0]))
        elif isinstance(w, str):
            warn_keys.append(w)
    reason_l = str(close_reason).lower()
    is_stop = r < 0 or "stop" in reason_l or "стоп" in reason_l
    event = {
        "id": position.get("id") or f"{position.get('key')}-{int(time.time())}",
        "key": position.get("key"),
        "label": position.get("label") or position.get("key"),
        "side": side,
        "class": asset_class,
        "score": score,
        "r": round(r, 3),
        "reason": close_reason,
        "is_stop": bool(is_stop),
        "warnings": warn_keys[:8],
        "opened_at": position.get("opened_at"),
        "closed_at": position.get("closed_at") or int(time.time() * 1000),
        "at": int(time.time()),
    }
    notes = []
    if is_stop:
        notes.append(f"стоп по {event['label']} ({side}), R={event['r']}")
        if score >= 85:
            notes.append("высокий score не спас")
        if "trend_up_short" in warn_keys or "trend_down_long" in warn_keys:
            notes.append("вход против старшего тренда")
        if not warn_keys:
            notes.append("явных предупреждений не было")
    else:
        notes.append(f"закрытие {event['label']} R={event['r']}")
    event["notes"] = notes
    data = _load()
    data["events"].append(event)
    data["patterns"] = _rebuild_patterns(data["events"])
    _save(data)
    return event

def _rebuild_patterns(events):
    stops = [e for e in events if e.get("is_stop")][-50:]
    if not stops:
        return {"stop_count": 0, "penalties": {}, "summary": "стопов ещё не было"}
    by_side = Counter(e["side"] for e in stops)
    by_class = Counter(e.get("class") or "crypto" for e in stops)
    by_warning = Counter()
    high_score = 0
    for e in stops:
        if int(e.get("score") or 0) >= 85:
            high_score += 1
        for w in e.get("warnings") or []:
            by_warning[w] += 1
    penalties = {}
    total = len(stops)
    for side, cnt in by_side.items():
        if cnt / total >= 0.6 and total >= 3:
            penalties[f"side:{side}"] = 8 + min(12, cnt)
    for cls, cnt in by_class.items():
        if cnt / total >= 0.5 and total >= 3:
            penalties[f"class:{cls}"] = 5 + min(10, cnt)
    for w, cnt in by_warning.most_common(5):
        if cnt >= 2:
            penalties[f"warn:{w}"] = 5 + min(10, cnt * 2)
    if high_score >= 2 and high_score / total >= 0.4:
        penalties["high_score_fragile"] = 6
    parts = [f"стопов в выборке: {total}"]
    if by_side:
        top_side, n = by_side.most_common(1)[0]
        parts.append(f"чаще стопается {top_side} ({n}/{total})")
    if by_warning:
        top_w, n = by_warning.most_common(1)[0]
        parts.append(f"частый флаг: {top_w} ({n})")
    return {
        "stop_count": total,
        "by_side": dict(by_side),
        "by_class": dict(by_class),
        "by_warning": dict(by_warning.most_common(8)),
        "high_score_stops": high_score,
        "penalties": penalties,
        "summary": "; ".join(parts),
        "updated_at": int(time.time()),
    }

def get_penalties():
    return dict((_load().get("patterns") or {}).get("penalties") or {})

def apply_to_critique(analysis, base_penalty=0):
    penalties = get_penalties()
    if not penalties:
        return 0, []
    extra = 0
    notes = []
    trade = analysis.get("trade") or {}
    side = trade.get("side") or analysis.get("side") or ""
    asset_class = analysis.get("class") or trade.get("class") or ""
    score = int(analysis.get("score") or 0)
    if side and penalties.get(f"side:{side}"):
        p = penalties[f"side:{side}"]
        extra += p
        notes.append(f"урок: {side} часто стопался (+{p})")
    if asset_class and penalties.get(f"class:{asset_class}"):
        p = penalties[f"class:{asset_class}"]
        extra += p
        notes.append(f"урок: класс {asset_class} часто стопался (+{p})")
    warn_keys = []
    for w in analysis.get("warnings") or []:
        if isinstance(w, (list, tuple)) and w:
            warn_keys.append(str(w[0]))
        elif isinstance(w, str):
            warn_keys.append(w)
    for w in warn_keys:
        key = f"warn:{w}"
        if key in penalties:
            p = penalties[key]
            extra += p
            notes.append(f"урок: флаг {w} часто перед стопом (+{p})")
    if score >= 85 and penalties.get("high_score_fragile"):
        p = penalties["high_score_fragile"]
        extra += p
        notes.append(f"урок: высокий score не гарантия (+{p})")
    return extra, notes

def summary_text(lang="ru", limit=5):
    data = _load()
    patterns = data.get("patterns") or {}
    events = [e for e in (data.get("events") or []) if e.get("is_stop")][-limit:]
    if not patterns.get("stop_count"):
        return "Уроков пока нет — стоп-лоссов в журнале не зафиксировано."
    lines = ["📚 <b>Работа над ошибками</b>", patterns.get("summary") or ""]
    if patterns.get("penalties"):
        lines.append("Активные штрафы к новым сетапам:")
        for k, v in list(patterns["penalties"].items())[:6]:
            lines.append(f"• {k}: +{v}")
    if events:
        lines.append("")
        lines.append("Последние стопы:")
        for e in reversed(events):
            note = (e.get("notes") or [""])[0]
            lines.append(f"• {e.get('label')} {e.get('side')} R={e.get('r')} — {note}")
    return "\n".join(lines)