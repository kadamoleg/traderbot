python -c @"
content = r'''\"\"\"Мульти-рольный пайплайн анализа.\"\"\"
from __future__ import annotations
import time
from typing import Any
import critic
import instruments
import journal
import news as news_mod
import signals
import store

def run_pipeline(cfg, chat_id=None, news_items=None):
    t0 = time.time()
    stages = {}
    owner = str(chat_id) if chat_id else None
    legacy = _legacy_owner(cfg)

    instrument_list, problems = instruments.build(cfg)
    stages[\"scanner\"] = {
        \"instruments\": len(instrument_list),
        \"problems\": len(problems),
        \"note\": f\"в работе {len(instrument_list)} инструментов\",
    }

    if news_items is None:
        st = store.load(\"data/state.json\", {}) or {}
        seen = set(st.get(\"seen_news\") or [])
        news_items, _rest, news_errors = news_mod.collect(
            cfg.get(\"sources\") or news_mod.DEFAULT_SOURCES,
            hours=int(cfg.get(\"news_hours\", 24)),
            limit=int(cfg.get(\"news_limit\", 6)),
            seen=seen,
            per_source=int(cfg.get(\"news_per_source\", 2)),
            prefer_coins={item[\"key\"] for item in instrument_list},
            tickers={item[\"key\"] for item in instrument_list},
        )
    else:
        news_errors = []
    stages[\"scanner\"][\"news\"] = len(news_items)

    analyses, errors, paused = signals.analyze_all(
        instrument_list, cfg, news_items, workers=int(cfg.get(\"workers\", 8))
    )
    with_trade = sum(1 for a in analyses if a.get(\"trade\"))
    stages[\"analyst\"] = {
        \"analyzed\": len(analyses),
        \"with_setup\": with_trade,
        \"errors\": len(errors),
        \"paused\": paused,
        \"note\": f\"сетапов после скоринга: {with_trade}\",
    }

    open_now = journal.open_positions(owner=owner, legacy=legacy)
    held = {row.get(\"key\") for row in open_now}
    day_risk = journal.daily_risk(owner=owner, legacy=legacy, cfg=cfg)
    paper = [row for row in open_now if not row.get(\"external\")]
    max_pos = int(cfg.get(\"max_positions\", 5))
    limit_hit = len(paper) >= max_pos
    stages[\"risk\"] = {
        \"open_positions\": len(paper),
        \"max_positions\": max_pos,
        \"day_headroom_r\": day_risk[\"headroom_r\"],
        \"day_blocked\": day_risk[\"blocked\"],
        \"limit_hit\": limit_hit,
        \"note\": f\"дневной остаток {day_risk['headroom_r']:.1f}R, позиций {len(paper)}/{max_pos}\",
    }

    raw_candidates = signals.pick_trades(
        analyses, cfg, limit=8, exclude=held,
        max_per_side=int(cfg.get(\"max_per_side\", 2)),
    )
    cooled = set()
    cooldown_minutes = int(cfg.get(\"news_cooldown_minutes\", 0) or 0)
    if cooldown_minutes and news_items:
        border = time.time() - cooldown_minutes * 60
        for item in news_items:
            if item.get(\"stamp\", 0) >= border:
                cooled.update(item.get(\"coins\") or [])
        if cooled:
            raw_candidates = [c for c in raw_candidates if c[\"key\"] not in cooled]

    if cfg.get(\"critic_enabled\", True) and raw_candidates:
        after_critic = critic.filter_candidates(raw_candidates, open_now, cfg)
    else:
        after_critic = raw_candidates
        for c in after_critic:
            c.setdefault(\"critique\", {\"verdict\": \"ok\", \"notes\": [], \"penalty\": 0})

    rejected = len(raw_candidates) - len(after_critic)
    stages[\"critic\"] = {
        \"before\": len(raw_candidates),
        \"after\": len(after_critic),
        \"rejected\": rejected,
        \"note\": f\"отклонено критиком: {rejected}, прошло: {len(after_critic)}\",
    }

    candidates = after_critic[:3]
    if limit_hit:
        candidates = []
        stages[\"decision\"] = {\"chosen\": 0, \"note\": f\"лимит {max_pos} позиций исчерпан\"}
    elif day_risk[\"blocked\"]:
        candidates = []
        stages[\"decision\"] = {\"chosen\": 0, \"note\": f\"дневной лимит риска исчерпан ({day_risk['daily_limit_r']:.0f}R)\"}
    else:
        stages[\"decision\"] = {
            \"chosen\": len(candidates),
            \"note\": (f\"финальные сетапы: {', '.join(c['key'] for c in candidates)}\" if candidates else \"подходящих сетапов нет\"),
        }

    return {
        \"stages\": stages, \"analyses\": analyses, \"candidates\": candidates,
        \"day_risk\": day_risk, \"open_now\": open_now, \"news\": news_items,
        \"errors\": errors, \"problems\": problems, \"paused\": paused,
        \"cooled\": cooled, \"elapsed_sec\": round(time.time() - t0, 1),
    }

def stages_summary(stages, lang=\"ru\"):
    order = (\"scanner\", \"analyst\", \"risk\", \"critic\", \"decision\")
    labels = {\"ru\": {\"scanner\": \"Сканер\", \"analyst\": \"Аналитик\", \"risk\": \"Риск\", \"critic\": \"Критик\", \"decision\": \"Решение\"},
              \"en\": {\"scanner\": \"Scanner\", \"analyst\": \"Analyst\", \"risk\": \"Risk\", \"critic\": \"Critic\", \"decision\": \"Decision\"}}
    L = labels.get(lang) or labels[\"ru\"]
    return \"\\n\".join(f\"• {L.get(k, k)}: {(stages.get(k) or {}).get('note') or ''}\" for k in order)

def _legacy_owner(cfg):
    admins = (cfg.get(\"access\") or {}).get(\"admin_ids\") or []
    return str(admins[0]) if admins else None
'''
open('pipeline.py', 'w', encoding='utf-8').write(content)
print('pipeline.py written', len(content), 'bytes')
"@