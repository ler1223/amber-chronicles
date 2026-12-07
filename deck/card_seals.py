"""Печати карт «Спуска»: второй слой после прозрения.

Простые печати добавляют карте малый эффект, условные — требуют состояния,
особые — редкие правила. Совместимость считается по текущему состоянию карты:
печать ставится только на карту с уже выбранным прозрением.

Пока в бою реализованы простые печати; условные и особые помечены
`implemented=False` и не должны предлагаться, пока не готовы их эффекты.
"""
import copy

ENEMY_TARGETS = {"enemy", "reach", "area"}
DAMAGE_OPS = {"damage", "damage_nearest", "damage_rooted", "body_slam", "execute_below",
              "aoe_adjacent", "aoe_radius", "aoe_target", "splash", "ricochet", "detonate"}
BLOCK_OPS = {"block", "block_double", "fort", "next_block"}
DRAW_OPS = {"draw", "next_draw"}
DEBUFF_OPS = {"vulnerable", "weak", "weak_nearest", "burn", "burn_all", "mark", "fracture",
              "poison", "bleed", "stun", "root", "sleep_weak", "trap"}
SUMMON_OPS = {"fae", "fae_ring", "beast", "plant"}
AOE_OPS = {"aoe_adjacent", "aoe_radius", "all_foes", "splash"}

SEALS = {
    "draw": {"name": "Добор", "kind": "simple", "text": "Возьмите 1 карту.", "implemented": True},
    "vulnerable": {"name": "Уязвимость", "kind": "simple", "text": "Наложите 1 уязвимость.", "implemented": True},
    "block": {"name": "Защита", "kind": "simple", "text": "Получите 2 защиты.", "implemented": True},
    "push": {"name": "Толчок", "kind": "simple", "text": "Оттолкните цель на 1.", "implemented": True},
    "burn3": {"name": "Горение 3", "kind": "simple", "text": "Подожгите цель на 3.", "implemented": True},
    "mark3": {"name": "Метка 3", "kind": "simple", "text": "Пометьте цель на 3.", "implemented": True},
    "first_light": {"name": "Первый свет", "kind": "conditional", "text": "Первая карта за ход: +3 к основному эффекту. Нельзя играть простые действия.", "implemented": True},
    "wounded": {"name": "По раненому", "kind": "conditional", "text": "По цели с HP ниже половины: урон ×1.5.", "implemented": True},
    "echo": {"name": "Эхо", "kind": "conditional", "text": "Если предыдущая карта была с тем же тегом: повторите эффект на другую цель. +1 к цене.", "implemented": True},
    "tlet": {"name": "Тлеющий", "kind": "conditional", "text": "Если цель под вашим дебаффом: +2 и дебафф не спадает. +1 к цене.", "implemented": True},
    "sacrifice": {"name": "Жертва", "kind": "conditional", "text": "Изгнать другую карту из руки: эта стоит 0.", "implemented": True},
    "echo_exhaust": {"name": "Отголосок", "kind": "conditional", "text": "Карта получает Изгнание; в начале следующего хода верните её в руку. Раз за бой.", "implemented": True},
    "clone": {"name": "Двойник", "kind": "special", "text": "Первый раз за бой скопируйте карту в руку.", "implemented": True},
    "brand": {"name": "Клеймо", "kind": "special", "text": "Если цель умерла от карты, эффект повторяется на случайном враге.", "implemented": True},
    "tide": {"name": "Прилив", "kind": "special", "text": "При розыгрыше: +1 энергия.", "implemented": True},
}


def _iter_dicts(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from _iter_dicts(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _iter_dicts(value)


def _use_flags(use):
    ops, targets = set(), set()
    for item in _iter_dicts(use):
        op = item.get("op")
        if isinstance(op, str):
            ops.add(op)
        target = item.get("target")
        if isinstance(target, str):
            targets.add(target)
    target = use.get("target") if isinstance(use, dict) else None
    enemy = (target in ENEMY_TARGETS or bool(targets & ENEMY_TARGETS)
             or bool(ops & (DAMAGE_OPS | DEBUFF_OPS | {"push", "pull", "all_foes",
                                                        "aoe_adjacent", "aoe_radius"})))
    aoe = (target == "area" or "area" in targets or bool(ops & AOE_OPS))
    single = target == "enemy" and not aoe and "reach" not in targets
    plain_damage = any(
        item.get("op") == "damage"
        and ((isinstance(item.get("n"), (int, float)) and item["n"] > 0) or item.get("per"))
        for item in _iter_dicts(use)
    )
    numeric = any(
        item.get("op") in {"damage", "block", "heal"}
        and ((isinstance(item.get("n"), (int, float)) and item["n"] > 0) or item.get("per"))
        for item in _iter_dicts(use)
    )
    return {
        "enemy": enemy,
        "aoe": aoe,
        "single": single,
        "damage": bool(ops & DAMAGE_OPS),
        "plain_damage": plain_damage,
        "scaling_damage": plain_damage or "body_slam" in ops,
        "block": bool(ops & BLOCK_OPS),
        "draw": bool(ops & DRAW_OPS),
        "summon": bool(ops & SUMMON_OPS) or target in {"plant", "plant_ally"}
                  or bool(targets & {"plant", "plant_ally"}),
        "numeric": numeric,
    }


def can_receive(card):
    """Печать ставится только на карту с выбранным прозрением; не на токены."""
    if card.category == "token" or card.cid.startswith("t_"):
        return False
    if getattr(card, "tier", 0) < 1:
        return False
    if card.base.get("no_insight"):
        return False
    return True


def _flags(card):
    d = card.d
    use = d.get("main") or {}
    flags = _use_flags(use)
    flags["power"] = d.get("type") == "power" or bool(use.get("power"))
    flags["scroll"] = bool(d.get("meaning")) or card.cid.startswith("sc_")
    flags["tags"] = bool(card.tag_ids)
    flags["cost"] = d.get("cost", 0)
    return flags


def compatible(card, seal_id):
    """Сработает ли печать на текущем состоянии карты."""
    if seal_id not in SEALS or not can_receive(card):
        return False
    f = _flags(card)
    if seal_id == "draw":
        return True
    if seal_id == "block":
        return True
    if seal_id == "sacrifice":
        return f["cost"] > 0
    if seal_id == "tide":
        return True
    if f["power"]:
        return False
    if f["summon"] or f["scroll"]:
        return False
    if seal_id == "vulnerable":
        return f["enemy"]
    if seal_id == "push":
        return f["enemy"]
    if seal_id == "burn3":
        return f["enemy"]
    if seal_id == "mark3":
        return f["enemy"]
    if seal_id == "first_light":
        return f["numeric"]
    if seal_id == "wounded":
        return f["scaling_damage"]
    if seal_id == "echo":
        return f["enemy"] and f["single"] and f["tags"]
    if seal_id == "tlet":
        return f["enemy"] and f["scaling_damage"]
    if seal_id == "echo_exhaust":
        return True
    if seal_id == "clone":
        return True
    if seal_id == "brand":
        return f["damage"] and f["enemy"] and f["single"]
    return False


def available(card, only_implemented=True):
    """Все совместимые печати; по умолчанию только те, чьи эффекты уже в бою."""
    return [sid for sid, info in SEALS.items()
            if compatible(card, sid) and (info["implemented"] or not only_implemented)]


def _simple_op(seal_id, use):
    aoe = _use_flags(use)["aoe"]
    if seal_id == "draw":
        return {"op": "draw", "n": 1}
    if seal_id == "vulnerable":
        return {"op": "vulnerable", "n": 1}
    if seal_id == "block":
        return {"op": "block", "n": 2}
    if seal_id == "push":
        return {"op": "push", "n": 1}
    if seal_id == "burn3":
        return {"op": "burn", "n": 2 if aoe else 3}
    if seal_id == "mark3":
        return {"op": "mark", "n": 2 if aoe else 3}
    return None


def _add_op(use, op):
    use = dict(use)
    use["do"] = list(use.get("do", [])) + [copy.deepcopy(op)]
    return use


def apply_seal(d, seal_id):
    """Добавить простую печать к основному применению (и всем уровням)."""
    if seal_id not in SEALS or SEALS[seal_id]["kind"] != "simple" or not SEALS[seal_id]["implemented"]:
        return d
    d = dict(d)
    if isinstance(d.get("main"), dict):
        op = _simple_op(seal_id, d["main"])
        if op:
            d["main"] = _add_op(d["main"], op)
    if d.get("levels"):
        levels = []
        for level in d["levels"]:
            level = dict(level)
            op = _simple_op(seal_id, level.get("main") or {})
            if op and isinstance(level.get("main"), dict):
                level["main"] = _add_op(level["main"], op)
            levels.append(level)
        d["levels"] = levels
    return d


def label(seal_id):
    info = SEALS.get(seal_id)
    return info["name"] if info else ""


def text(seal_id):
    info = SEALS.get(seal_id)
    return info["text"] if info else ""


SOURCE_WEIGHTS = {
    "elite": {"simple": 70, "conditional": 30, "special": 0},
    "boss": {"simple": 40, "conditional": 50, "special": 10},
    "altar": {"simple": 50, "conditional": 40, "special": 10},
}


def roll(card, rng, source="elite", count=3):
    """2–3 совместимые печати для карты; пока только с готовыми эффектами."""
    pool = available(card)
    if not pool:
        return []
    weights = SOURCE_WEIGHTS.get(source, SOURCE_WEIGHTS["elite"])
    out = []
    while pool and len(out) < count:
        kind_weights = [weights.get(SEALS[sid]["kind"], 0) for sid in pool]
        if sum(kind_weights) <= 0:
            kind_weights = [1] * len(pool)
        pick = rng.choices(pool, weights=kind_weights, k=1)[0]
        out.append(pick)
        pool.remove(pick)
    return out
