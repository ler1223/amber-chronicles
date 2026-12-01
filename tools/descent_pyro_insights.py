"""Пилотные прозрения Пиромантки: 6 базовых карт.

Правило пилота: цена в жаре может расти; сила покупается жаром, условием, изгнанием
или сжиганием карты из руки. Потеря HP остаётся только у отдельных тематических карт,
не в массовом пуле.

Запуск: python tools/descent_pyro_insights.py
"""
import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")


def _level_levels(card):
    return copy.deepcopy(card.get("levels") or [])


def _main_do(main):
    return main.setdefault("do", [])


def _find(main, kind):
    return next((o for o in _main_do(main) if o.get("op") == kind), None)


def _bump(main, kind, n):
    op = _find(main, kind)
    if op is None:
        op = {"op": kind, "n": 0}
        _main_do(main).append(op)
    op["n"] = op.get("n", 0) + n
    return op


def _add_if(main, when, *, plus=0, do=None):
    entries = main.setdefault("if", [])
    entry = {"when": when}
    if plus:
        entry["plus"] = plus
    if do:
        entry["do"] = do
    entries.append(entry)


def _levels(card, mutate):
    out = []
    for i, level in enumerate(_level_levels(card)):
        level = copy.deepcopy(level)
        mutate(level, i)
        out.append(level)
    return out


def _branch(label, card, mutate, *, exhaust=False):
    option = {"label": label, "levels": _levels(card, mutate)}
    if exhaust:
        option["exhaust"] = True
    return option


def _heat_cost(level, _i, n=1):
    level["heat"] = max(0, level.get("heat", 0) + n)


def _damage(level, _i, n=2):
    _bump(level["main"], "damage", n)


def _burn(level, _i, n=1):
    _bump(level["main"], "burn", n)


def _block(level, _i, n=2):
    _bump(level["main"], "block", n)


# ---------- p_bolt ----------

def p_bolt(card):
    def hot(level, i):
        _damage(level, i, 1)
        if i:
            _burn(level, i, 1)

    def ash(level, i):
        _add_if(level["main"], {"k": "burning"}, plus=5)

    def volley(level, i):
        _add_if(level["main"], {"k": "series", "n": 2}, plus=4, do=[{"op": "draw", "n": 1}])

    def charged(level, i):
        _heat_cost(level, i, 1)
        _damage(level, i, 2)

    def last(level, i):
        _damage(level, i, 3)
        _burn(level, i, 1)

    return [
        _branch("Раскалённая стрела", card, hot),
        _branch("Пепельный след", card, ash),
        _branch("Залп", card, volley),
        _branch("Тлеющий заряд", card, charged),
        _branch("Последний уголь", card, last, exhaust=True),
    ]


# ---------- p_ward ----------

def p_ward(card):
    def strong(level, i):
        _block(level, i, 2)

    def around(level, i):
        _add_if(level["main"], {"k": "surrounded"}, do=[{"op": "block", "n": 4}])

    def thorns(level, i):
        _bump(level["main"], "thorns", 2)

    def smoke(level, i):
        _bump(level["main"], "block", -1)
        _main_do(level["main"]).append(
            {"op": "aoe_adjacent", "do": [{"op": "weak", "n": 1}]})

    def bastion(level, i):
        _block(level, i, 4)

    return [
        _branch("Крепкий щит", card, strong),
        _branch("Щит в окружении", card, around),
        _branch("Пламенный ответ", card, thorns),
        _branch("Дымная стойка", card, smoke),
        _branch("Пепельный бастион", card, bastion, exhaust=True),
    ]


# ---------- p_stride ----------

def p_stride(card):
    def step(level, i):
        level["main"]["step"] = level["main"].get("step", 1) + 1

    def trail(level, i):
        _main_do(level["main"]).append(
            {"op": "aoe_adjacent", "do": [{"op": "burn", "n": 1}]})

    def series(level, i):
        _add_if(level["main"], {"k": "series", "n": 2}, do=[{"op": "draw", "n": 1}])

    def smoke(level, i):
        _block(level, i, 4)

    def hot(level, i):
        _heat_cost(level, i, 1)
        level["main"]["step"] = level["main"].get("step", 1) + 1

    return [
        _branch("Лёгкий шаг", card, step),
        _branch("Жаркий след", card, trail),
        _branch("Шаг в серию", card, series),
        _branch("Дымный шаг", card, smoke),
        _branch("Горячий шаг", card, hot),
    ]


# ---------- p_fireball ----------

def p_fireball(card):
    def core(level, i):
        _damage(level, i, 2)
        if i:
            _burn(level, i, 1)

    def ash(level, i):
        _add_if(level["main"], {"k": "burning"}, plus=5)

    def wide(level, i):
        level["main"]["radius"] = level["main"].get("radius", 1) + 1
        _damage(level, i, -1)

    def charged(level, i):
        _heat_cost(level, i, 1)
        _damage(level, i, 2)

    def last(level, i):
        _damage(level, i, 3)
        _burn(level, i, 1)

    return [
        _branch("Раскалённое ядро", card, core),
        _branch("Пепельный след", card, ash),
        _branch("Широкий разрыв", card, wide),
        _branch("Тлеющий заряд", card, charged),
        _branch("Последний уголёк", card, last, exhaust=True),
    ]


# ---------- p_flash ----------

def p_flash(card):
    def flash(level, i):
        _bump(level["main"], "detonate", 1)

    def wide(level, i):
        op = _find(level["main"], "detonate")
        if op is not None:
            op["r"] = op.get("r", 4) + 1

    def smoke(level, i):
        _block(level, i, [4, 6, 8][min(i, 2)])

    def series(level, i):
        _add_if(level["main"], {"k": "series", "n": 2}, do=[{"op": "draw", "n": 1}])

    def last(level, i):
        _bump(level["main"], "detonate", 2)

    return [
        _branch("Вспышка", card, flash),
        _branch("Широкий взрыв", card, wide),
        _branch("Дым после вспышки", card, smoke),
        _branch("В серию", card, series),
        _branch("Последняя вспышка", card, last, exhaust=True),
    ]


# ---------- p_meteor ----------

def p_meteor(card):
    def heavy(level, i):
        _damage(level, i, 2)

    def burning(level, i):
        _add_if(level["main"], {"k": "burning"}, plus=6)

    def wide(level, i):
        level["main"]["radius"] = level["main"].get("radius", 1) + 1
        _damage(level, i, -2)

    def charged(level, i):
        _heat_cost(level, i, 1)
        _damage(level, i, 3)

    def last(level, i):
        _damage(level, i, 5)
        _burn(level, i, 1)

    return [
        _branch("Тяжёлый метеор", card, heavy),
        _branch("Пепельный след", card, burning),
        _branch("Широкий обвал", card, wide),
        _branch("Обвал жара", card, charged),
        _branch("Последний метеор", card, last, exhaust=True),
    ]


BUILDERS = {
    "p_bolt": p_bolt,
    "p_ward": p_ward,
    "p_stride": p_stride,
    "p_fireball": p_fireball,
    "p_flash": p_flash,
    "p_meteor": p_meteor,
}


def main():
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    cards = data["cards"]
    for cid, build in BUILDERS.items():
        card = cards[cid]
        growth = card.get("growth") or [{"uses": 3, "options": []}]
        growth[0]["options"] = build(card)
        card["growth"] = growth
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Обновлены прозрения: {', '.join(BUILDERS)}")


if __name__ == "__main__":
    main()
