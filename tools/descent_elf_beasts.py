"""Эльф: два новых зверя и карты вокруг стаи.

Медведь-хранитель даёт защиту в конце хода, вепрь-таран бьёт и толкает.
Запускать после остальных генераторов карт.
"""
import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data", "deck")
P_CARDS = os.path.join(D, "cards.json")
P_HEROES = os.path.join(D, "heroes.json")
NOALT = {"target": "none", "do": []}
SEQ = 0


def op(name, n=None, **kw):
    o = {"op": name}
    if n is not None:
        o["n"] = n
    o.update(kw)
    return o


def use(target, do=None, **kw):
    u = {"target": target, "do": list(do or [])}
    u.update(kw)
    return u


def ill_from(cards, cid, dx, dy):
    global SEQ
    SEQ += 1
    i = SEQ
    src = list(cards[cid]["ill"])
    return [src[0],
            round(min(0.98, max(0.02, src[1] + dx + (i % 9) * 0.007)), 4),
            round(min(0.98, max(0.02, src[2] + dy + (i // 9) * 0.009)), 4),
            src[3]]


def add_op(main, *ops):
    x = copy.deepcopy(main)
    x["do"] = list(x.get("do", [])) + list(ops)
    return x


def add_if(main, cond):
    x = copy.deepcopy(main)
    x["if"] = list(x.get("if", [])) + [cond]
    return x


def beast_stats(main, hp=2, dmg=1):
    x = copy.deepcopy(main)

    def walk(o):
        if isinstance(o, dict):
            if o.get("op") == "beast":
                stats = o.setdefault("stats", {})
                stats["hp"] = stats.get("hp", 0) + hp
                stats["dmg"] = stats.get("dmg", 0) + dmg
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(x)
    return x


def growth(main, labels):
    return [{"uses": 3, "options": [
        {"label": labels[0], "name": labels[0], "main": beast_stats(main)},
        {"label": labels[1], "name": labels[1], "main": add_op(main, op("draw", 1))},
        {"label": labels[2], "name": labels[2], "main": add_op(main, op("beast_buff", hp=2, heal=2))},
        {"label": labels[3], "name": labels[3],
         "main": add_if(main, {"when": {"k": "series", "n": 2}, "do": [op("draw", 1)]})},
        {"label": labels[4], "name": labels[4], "main": add_op(main, op("grow_all_plants", 1))},
    ]}]


def add(cards, cid, src, name, main, tags, *, cost, typ, rarity, labels):
    cards[cid] = {
        "ill": ill_from(cards, src, 0.05, 0.02),
        "art": cards[src].get("art"),
        "name": name,
        "cost": cost,
        "type": typ,
        "main": main,
        "alt": copy.deepcopy(NOALT),
        "tags": list(tags),
        "category": "hero",
        "rarity": rarity,
        "fixed_rarity": rarity,
        "owner": "elf",
        "growth": growth(main, labels),
    }


def main():
    data = json.load(open(P_CARDS, encoding="utf-8"))
    cards = data["cards"]
    ids = []

    add(cards, "e_bear_guard", "e_moon_wolf", "Медведь-хранитель",
        use("self", [op("beast", beast="bear", beast_name="Медведь-хранитель", text="Медведь-хранитель."),
                     op("note", text="Медведь: 14 HP; в конце хода даёт герою 4 защиты.")],
            vfx="summon_warrior"),
        ["Зверь", "Призыв"], cost=2, typ="skill", rarity=3,
        labels=["Толстая шкура", "Медвежий оберег", "Лесной исполин", "Медведь и стая", "Сон в берлоге"])
    ids.append("e_bear_guard")

    add(cards, "e_boar_charge", "e_moon_wolf", "Вепрь-таран",
        use("self", [op("beast", beast="boar", beast_name="Вепрь-таран", text="Вепрь-таран."),
                     op("note", text="Вепрь: 10 HP; в конце хода бьёт ближайшего на 4 и толкает 1.")],
            vfx="e_shield_push"),
        ["Зверь", "Призыв", "Толчок"], cost=2, typ="skill", rarity=3,
        labels=["Длинный разбег", "Тяжёлый клык", "Таран и пыль", "Вепрь и стая", "Ярость вепря"])
    ids.append("e_boar_charge")

    add(cards, "e_beast_rite", "e_forest_pact", "Звериный обряд",
        use("self", [op("beast_buff", hp=2, damage=1)], vfx="e_war_cry",
            power={"mod": "beast_rite"}),
        ["Зверь", "Клич"], cost=2, typ="power", rarity=3,
        labels=["Древний обряд", "Обряд и карта", "Обряд и щит", "Обряд и стая", "Обряд и корни"])
    ids.append("e_beast_rite")

    add(cards, "e_beast_whistle", "e_owl_herald", "Свисток",
        use("self", [op("beast", beast="random", text="Случайный зверь."),
                     op("note", text="Призвать случайного зверя, которого ещё нет на поле.")],
            vfx="e_raise"),
        ["Зверь", "Призыв", "Создание"], cost=1, typ="skill", rarity=2,
        labels=["Громкий свист", "Свист и карта", "Свист и защита", "Свист и стая", "Свист и корни"])
    ids.append("e_beast_whistle")

    add(cards, "e_beast_pack", "e_moon_wolf", "Стая",
        use("self", [op("beast", beast="wolf", beast_name="Лунный волк", text="Лунный волк."),
                     op("beast", beast="boar", beast_name="Вепрь-таран", text="Вепрь-таран."),
                     op("note", text="Призвать волка и вепря.")], vfx="summon_warrior"),
        ["Зверь", "Призыв", "Создание"], cost=2, typ="skill", rarity=3,
        labels=["Большая стая", "Стая и карта", "Стая и защита", "Стая и вой", "Стая и корни"])
    ids.append("e_beast_pack")

    add(cards, "e_beast_spirit", "e_forest_pact", "Дух леса",
        use("self", vfx="e_raise", power={"mod": "beast_spirit"}),
        ["Зверь", "Клич"], cost=2, typ="power", rarity=3,
        labels=["Сильный дух", "Дух и карта", "Дух и защита", "Дух и стая", "Дух и корни"])
    ids.append("e_beast_spirit")

    add(cards, "e_beast_roots", "e_snake_guard", "Корни и клыки",
        use("self", [op("beast_buff", hp=2, heal=2, damage=1), op("grow_all_plants", 1)],
            vfx="rejuvenate"),
        ["Зверь", "Призыв"], cost=1, typ="skill", rarity=2,
        labels=["Глубокие корни", "Корни и карта", "Корни и щит", "Корни и стая", "Корни и клык"])
    ids.append("e_beast_roots")

    heroes = json.load(open(P_HEROES, encoding="utf-8"))
    h = heroes["heroes"]["elf"]
    h["rewards"] = list(dict.fromkeys(h.get("rewards", []) + ids))
    for pool in (h.get("rewards_by_variant") or {}).values():
        pool[:] = list(dict.fromkeys(pool + ids))

    json.dump(data, open(P_CARDS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(heroes, open(P_HEROES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Новые карты Эльфа:", len(ids), "—", ", ".join(ids))


if __name__ == "__main__":
    main()
