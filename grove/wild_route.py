"""Правила первых двух земель нового похода Эльфа."""
from collections import Counter

from deck import model as M

WAVES = {1: 4, 3: 5, 6: 5, 8: 6}
OPENINGS = {
    "Стая": ("e_moon_wolf", "f_trail"),
    "Сад": ("e_thorn_seed", "w_rain"),
    "Связь": ("e_twin_stars", "e_fallen_leaf"),
    "Оружие": ("e_moon_scythe", "g_sort"),
    "Феи": ("e_call_fae", "e_moon_arrow"),
}
THEMES = {"plant", "beast", "assembly", "linked", "step", "trap", "quietus", "retain"}
SPECIAL = {"road", "mirror", "lost", "mix"}


def opening_packs(v):
    themes = v.rng.sample(list(OPENINGS), 3)
    for theme in themes:
        v.s["packs"].append(dict(tier=1, kind="plain", theme=theme))


def focus_tags(deck):
    counts = Counter(t for c in deck for t in c.tag_ids if t in THEMES and c.rarity)
    if not counts:
        return {"fae"} if any(c.rarity and "fae" in c.tag_ids for c in deck) else set()
    return {t for t, n in counts.most_common(2) if n >= counts.most_common(1)[0][1] / 2}


def offer(v, pack, pool, size, minimum):
    """Два места из пяти под сборку, остальные свободны. Редкость принадлежит карте."""
    defs = v.r.defs
    result = list(OPENINGS.get(pack.get("theme"), ()))
    required = list(minimum)
    for cid in result:
        if required and defs[cid]["rarity"] >= required[0]:
            required.pop(0)
    focus = focus_tags(v.r.deck)
    tags = {k: set(M.card_tag_ids(defs[k])) for k in pool}
    tiers = ((68, 24, 7, 1, 0), (40, 40, 17, 3, 0), (17, 34, 36, 12, 1),
             (6, 20, 42, 28, 4), (0, 9, 33, 42, 16))
    for i in range(len(result), size):
        floor = required.pop(0) if required else 1
        choices = [k for k in pool if k not in result and defs[k]["rarity"] >= floor]
        if focus and i < size // 2:
            choices = [k for k in choices if tags[k] & focus] or choices
            if i == size // 2 - 1:
                bridges = [k for k in choices if tags[k] & focus and (tags[k] & THEMES) - focus]
                choices = bridges or choices
        by_rank = {}
        for k in choices:
            by_rank.setdefault(defs[k]["rarity"], []).append(k)
        ranks = list(by_rank)
        weights = [tiers[pack["tier"]][rank-1] for rank in ranks]
        rank = v.rng.choices(ranks, weights if any(weights) else None)[0]
        result.append(v.rng.choice(by_rank[rank]))
    # Voyage применяет гарантии редкости к первым позициям перед перемешиванием.
    return sorted(result, key=lambda k: defs[k]["rarity"], reverse=True)


def wave_bonus(battle):
    return min(3, max(0, battle.turn - 1 - battle.duration)) if getattr(battle, "duration", 0) else 0


def next_hint(j):
    stage = j.stage + 1
    if stage in WAVES:
        return f"Волны · Выход после {WAVES[stage]}-го хода. Ещё 3 хода дадут улучшенный блистер."
    if stage in (4, 9):
        return "Страж · Следи за отмеченными клетками. Перед боем сохранится сборка."
    if stage == 5:
        return "Склеп · Займи могилу павшего врага, чтобы сорвать его воскрешение."
