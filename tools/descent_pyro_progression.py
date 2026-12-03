"""Прогрессирующие прозрения Пиромантки: только цифры, без усиления на 3-м уровне.

Правило: бонус ветки растёт с уровнем жары по кривой (урон +2/+3/+5,
горение +1/+2/+3, щит +3/+4/+6 и т.д.). Никаких новых эффектов на 3-м
уровне: ветки различаются набором цифр, ценой в жаре и тегами.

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

# Ветки, которые покупают форму (радиус/дальность) ценой +1 жара.
PRICE = {
    ("p_oil", "Дым"): 1,                 # контроль сверх уязвимости и горения
    ("p_oil", "Длинный след"): 1,        # большая площадь
    ("p_grenade", "Дальний жар"): 1,     # большая площадь
    ("p_keg", "Дальний жар"): 1,         # дальше бросок
}


def strip_riders(x):
    """Убрать старые качественные усиления 3-го уровня, если они остались в данных."""
    if isinstance(x, dict):
        return {k: strip_riders(v) for k, v in x.items() if k != "insight"}
    if isinstance(x, list):
        return [strip_riders(v) for v in x if not (isinstance(v, dict) and v.get("insight"))]
    return x


def entries(main):
    """Плоский список числовых бонусов: (ключ, словарь, поле)."""
    out = []

    def walk_do(do, prefix=""):
        for op in do or []:
            if op.get("insight"):
                continue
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


def process(cid, card, base_levels, log):
    for tier in card.get("growth") or []:
        for option in tier.get("options") or []:
            levels = option.get("levels") or []
            if len(levels) < 2 or len(levels) != len(base_levels):
                continue
            for level in levels:
                if level.get("main"):
                    level["main"] = strip_riders(level["main"])
            first = sums(levels[0].get("main") or {})
            base_first = sums(base_levels[0].get("main") or {})
            positive = {k: first[k] - base_first[k] for k in first if first[k] - base_first[k] > 0}
            extra = PRICE.get((cid, option.get("label")), 0)
            if not positive and not extra:
                continue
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
                        continue
                    target = base[key] + curve[i]
                    diff = target - current[key]
                    if diff > 0:
                        distribute(main, key, diff)
                        changes.append((key, i, current[key], current[key] + diff))
            if extra:
                for i, level in enumerate(levels):
                    if level.get("heat") == base_levels[i].get("heat"):
                        level["heat"] += extra
                        changes.append(("heat", i, level["heat"] - extra, level["heat"]))
            if changes:
                log.append((cid, option.get("label"), changes))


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
        for cid, label, changes in log:
            print(cid, "|", label, "|", ", ".join(
                f"{key}[{i}] {old}->{new}" for key, i, old, new in changes))
    print(f"Обновлено веток: {len(log)}")
    if args.dry:
        return
    with open(PATH, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
