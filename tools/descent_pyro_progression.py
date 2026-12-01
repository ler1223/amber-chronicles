"""Прогрессирующие прозрения Пиромантки: бонус ветки растёт с уровнем жары.

Правило: если ветка добавляет числовой бонус, на 1/2/3 уровне он идёт по
кривой (урон +2/+3/+5, горение +1/+2/+3, щит +3/+4/+6 и т.д.), а не одним
и тем же числом. На последнем уровне ветка получает тематический райдер
(поджог, уязвимость, шипы), который заодно добавляет карте тег.

Запуск:
    python tools/descent_pyro_progression.py --dry   # только отчёт
    python tools/descent_pyro_progression.py         # записать data/deck/cards.json
"""
import argparse
import collections
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")

# Числовые операции, которые масштабируются. heat/detonate/radius/range/step
# не трогаем: это цена или бинарная форма ветки, а не растущая награда.
CURVES = {
    "damage": {1: [1, 2, 3], 2: [2, 3, 5], 3: [3, 5, 8], 4: [4, 6, 10],
               5: [5, 8, 13], 6: [6, 9, 14]},
    "burn": {1: [1, 2, 3], 2: [2, 3, 4], 3: [3, 4, 6], 4: [4, 6, 8]},
    "block": {1: [1, 2, 3], 2: [2, 3, 5], 3: [3, 4, 6], 4: [4, 6, 8],
              5: [5, 7, 10]},
    "vulnerable": {1: [1, 2, 3], 2: [2, 3, 4], 3: [3, 4, 6]},
    "weak": {1: [1, 1, 2], 2: [2, 2, 3], 3: [3, 3, 5]},
    "mark": {1: [1, 2, 3], 2: [2, 3, 4], 3: [3, 4, 6]},
    "draw": {1: [1, 1, 2], 2: [2, 2, 3]},
    "plus": {2: [2, 3, 5], 3: [3, 5, 8], 4: [4, 6, 9], 5: [5, 7, 10],
             6: [6, 9, 14], 7: [7, 10, 15], 8: [8, 12, 18]},
    "heal": {1: [1, 2, 3], 2: [2, 3, 5], 3: [3, 4, 6], 4: [4, 6, 9]},
    "thorns": {1: [1, 2, 3], 2: [2, 3, 4], 3: [3, 4, 6]},
    "counter": {1: [1, 1, 2], 2: [2, 3, 4], 3: [3, 4, 6]},
    "pull": {1: [1, 1, 2], 2: [2, 2, 3]},
    "push": {1: [1, 1, 2], 2: [2, 2, 3]},
}

NUM_OPS = {"damage", "burn", "block", "vulnerable", "weak", "mark", "draw",
           "thorns", "counter", "heal", "pull", "push"}

RIDER_ORDER = ("damage", "burn", "block", "draw", "vulnerable", "weak",
               "mark", "plus", "pull", "push", "heal", "thorns", "counter")

RIDER_CANDIDATES = {
    "damage": ("burn", "vulnerable", "weak"),
    "plus": ("mark", "burn", "vulnerable"),
    "burn": ("vulnerable", "weak", "mark"),
    "block": ("counter", "thorns", "block"),
    "draw": ("draw", "damage", "block"),
    "vulnerable": ("burn", "weak", "mark"),
    "weak": ("burn", "vulnerable", "mark"),
    "mark": ("mark", "damage", "burn"),
    "pull": ("burn", "vulnerable", "weak"),
    "push": ("burn", "vulnerable", "weak"),
    "heal": ("block", "counter", "draw"),
    "thorns": ("damage", "block", "burn"),
    "counter": ("damage", "block", "burn"),
}

SAFE_TARGETS = {"self", "none", "hand_retain", "hand_other",
                "cell_any", "cell_step", "cell_dash"}


def entries(main):
    """Плоский список числовых бонусов: (ключ, словарь, поле)."""
    out = []

    def walk_do(do, prefix=""):
        for op in do or []:
            if op.get("insight"):
                continue             # райдер прозрения не участвует в кривой
            kind = op.get("op")
            if kind in NUM_OPS and isinstance(op.get("n"), int):
                out.append((prefix + kind, op, "n"))
            if kind in ("aoe_adjacent", "aoe_radius"):
                walk_do(op.get("do"), prefix + "aoe_")
            for cond in op.get("if") or []:
                if isinstance(cond.get("plus"), int):
                    out.append((prefix + "plus", cond, "plus"))
                walk_do(cond.get("do"), prefix + "if_")

    walk_do(main.get("do"))
    for cond in main.get("if") or []:
        if isinstance(cond.get("plus"), int):
            out.append(("plus", cond, "plus"))
        walk_do(cond.get("do"), "if_")
    return out


def sums(main):
    total = collections.Counter()
    for key, op, field in entries(main):
        total[key] += op[field]
    return total


def curve_for(key, first, levels):
    base_key = key.rsplit("_", 1)[-1]
    table = CURVES.get(base_key)
    if not table:
        return None
    curve = table.get(first)
    if curve is None:
        step = max(1, round(first * 0.5))
        curve = [first, first + step, first + 2 * step]
    if levels == 1:
        return [curve[0]]
    if levels == 2:
        middle = curve[1]
        return [curve[0], middle if middle > curve[0] else curve[2]]
    return curve[:levels]


def distribute(main, key, diff):
    ops = [e for e in entries(main) if e[0] == key]
    if not ops:
        return False
    q, r = divmod(abs(diff), len(ops))
    sign = 1 if diff > 0 else -1
    for j, (_key, op, field) in enumerate(ops):
        op[field] += sign * (q + (1 if j < r else 0))
    return True


def op_types(main):
    found = set()

    def walk(x):
        if isinstance(x, dict):
            if x.get("op"):
                found.add(x["op"])
            for value in x.values():
                if isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(x, list):
            for value in x:
                walk(value)

    walk(main)
    return found


def has_condition(main):
    return bool(main.get("if")) or any(
        op.get("if") for op in main.get("do") or [] if isinstance(op, dict))


def condition_kinds(main):
    kinds = set()
    for cond in main.get("if") or []:
        kind = (cond.get("when") or {}).get("k")
        if kind:
            kinds.add(kind)
    return kinds


def signature(op):
    if op.get("op") == "aoe_adjacent":
        sub = (op.get("do") or [{}])[0]
        return ("aoe", sub.get("op"))
    return (op.get("op"),)


def signatures(main):
    return {signature(op) for op in main.get("do") or []}


def rider_op(kind, target):
    """Один тематический райдер; для себя/руки/клетки — только безопасные эффекты."""
    if target in SAFE_TARGETS:
        if kind in ("burn", "vulnerable", "weak"):
            return {"op": "aoe_adjacent", "do": [{"op": kind, "n": 1}]}
        if kind in ("damage", "draw", "mark", "pull", "push", "heal"):
            return {"op": "block", "n": 2}
        if kind == "block":
            return {"op": "counter", "n": 1}
        if kind == "counter":
            return {"op": "thorns", "n": 1}
        if kind == "thorns":
            return {"op": "counter", "n": 1}
        return None
    return {
        "damage": {"op": "damage", "n": 2},
        "burn": {"op": "burn", "n": 1},
        "vulnerable": {"op": "vulnerable", "n": 1},
        "weak": {"op": "weak", "n": 1},
        "mark": {"op": "mark", "n": 2},
        "draw": {"op": "draw", "n": 1},
        "block": {"op": "counter", "n": 1},
        "counter": {"op": "counter", "n": 1},
        "thorns": {"op": "thorns", "n": 1},
        "heal": {"op": "block", "n": 2},
        "pull": {"op": "burn", "n": 1},
        "push": {"op": "burn", "n": 1},
    }.get(kind)


def add_rider(option, base_levels, scaled, log, cid, label):
    if not scaled:
        return
    levels = option["levels"]
    last, prev = levels[-1]["main"], levels[-2]["main"]
    base_last, base_prev = base_levels[-1]["main"], base_levels[-2]["main"]
    if any(isinstance(op, dict) and op.get("insight") for op in last.get("do") or []):
        return                       # райдер уже стоит
    branch_new = (op_types(last) - op_types(prev)) - (op_types(base_last) - op_types(base_prev))
    if branch_new:
        return                       # на 3-м уровне уже есть качественный апгрейд ветки
    if has_condition(last) and not has_condition(prev) and not (
            has_condition(base_last) and not has_condition(base_prev)):
        return
    normalized = {key.rsplit("_", 1)[-1] for key in scaled}
    role = next((k for k in RIDER_ORDER if k in normalized), None)
    conds = condition_kinds(last) - condition_kinds(base_last)
    if "series" in conds:
        role = "draw"
    elif "burning" in conds:
        role = "mark"
    if not role:
        return
    target = last.get("target")
    seen = {signature(op) for op in last.get("do") or []}
    for kind in RIDER_CANDIDATES.get(role, (role,)):
        rider = rider_op(kind, target)
        if rider and signature(rider) not in seen:
            rider["insight"] = 1
            last.setdefault("do", []).append(rider)
            log.append(("rider", cid, label, role, rider))
            return


def process(cid, card, base_levels, log):
    for tier in card.get("growth") or []:
        for option in tier.get("options") or []:
            levels = option.get("levels") or []
            if len(levels) < 2 or len(levels) != len(base_levels):
                continue
            first = sums(levels[0].get("main") or {})
            base_first = sums(base_levels[0].get("main") or {})
            deltas = {k: first[k] - base_first[k] for k in first}
            positive = {k: v for k, v in deltas.items() if v > 0}
            if not positive:
                continue
            scaled = {k: v for k, v in positive.items() if curve_for(k, v, len(levels))}
            changes = []
            for i, level in enumerate(levels):
                main = level.get("main") or {}
                current = sums(main)
                base = sums(base_levels[i].get("main") or {})
                prev_current = sums(levels[i - 1].get("main") or {}) if i else None
                prev_base = sums(base_levels[i - 1].get("main") or {}) if i else None
                for key, first_value in positive.items():
                    curve = curve_for(key, first_value, len(levels))
                    if not curve or current[key] - base[key] <= 0:
                        continue
                    if i and prev_current[key] - prev_base[key] <= 0:
                        continue         # бонус появился только на этом уровне — это райдер
                    target = base[key] + curve[i]
                    diff = target - current[key]
                    if diff > 0:
                        distribute(main, key, diff)
                        changes.append((key, i, current[key], current[key] + diff))
            if changes:
                log.append(("scale", cid, option.get("label"), changes))
            if scaled:
                add_rider(option, base_levels, scaled, log, cid, option.get("label"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry", action="store_true", help="только показать отчёт")
    args = parser.parse_args()

    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    log = []
    for cid, card in data["cards"].items():
        if not cid.startswith("p_"):
            continue
        base_levels = card.get("levels") or []
        if len(base_levels) < 2:
            continue
        process(cid, card, base_levels, log)

    if args.dry:
        for row in log:
            if row[0] == "scale":
                _, cid, label, changes = row
                print(cid, "|", label, "|", ", ".join(
                    f"{key}[{i}] {old}->{new}" for key, i, old, new in changes))
            else:
                _, cid, label, role, rider = row
                print(cid, "|", label, "| райдер", role, "->",
                      json.dumps(rider, ensure_ascii=False))
    print(f"Изменено записей: {len([r for r in log if r[0] == 'scale'])} кривых, "
          f"{len([r for r in log if r[0] == 'rider'])} райдеров")
    if args.dry:
        return
    with open(PATH, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
