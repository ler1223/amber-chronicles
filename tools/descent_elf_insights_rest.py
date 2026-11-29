"""Прозрения для оставшихся карт эльфа (первый массовый проход).

Скрипт генерирует по пять веток для каждой оставшейся карты: усиление,
два условия, цена и «дикая» ветка под роль карты. Имена веток — базовое
название карты плюс старый ярлык, чтобы потом было удобно переименовать
вручную после игровых тестов.

Запуск: python tools/descent_elf_insights_rest.py
"""
import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")

# category: attack | control | defense | move | plant | beast | weapon | link | quietus | graft
CATEGORY = {
    "e_eclipse": "control",
    "e_astral_step": "move",
    "e_thorn_seed": "plant",
    "e_moon_flower": "plant",
    "e_world_tree": "plant",
    "e_thorn_garden": "plant",
    "e_hunting_vine": "plant",
    "e_living_hedge": "plant",
    "e_glowing_moss": "plant",
    "e_mushroom_web": "plant",
    "e_moon_wolf": "beast",
    "e_owl_herald": "beast",
    "e_snake_guard": "beast",
    "e_deer_guide": "beast",
    "e_moon_scythe": "weapon",
    "e_light_shadow": "weapon",
    "e_dawn_blade": "weapon",
    "e_storm_spear": "weapon",
    "e_star_rain": "attack",
    "e_ariadne_thread": "link",
    "e_moon_bridge": "link",
    "e_constellation": "link",
    "e_link_break": "link",
    "e_guiding_star": "attack",
    "e_dew": "defense",
    "e_fallen_leaf": "quietus",
    "e_star_ash": "quietus",
    "e_crusher_root": "plant",
    "e_mirage": "move",
    "e_sleep_mist": "control",
    "e_last_star": "attack",
    "e_grove_gift": "plant",
    "e_sleeping_bud": "plant",
    "e_symbiosis": "graft",
    "e_ivy_graft": "graft",
    "e_thorn_graft": "graft",
    "e_moon_moss": "graft",
    "e_parasite_flower": "graft",
    "e_link_knot": "link",
    "e_link_echo": "link",
    "e_link_ward": "link",
    "e_link_round": "link",
    "e_link_trade": "link",
    "e_quiet_rustle": "quietus",
    "e_silent_song": "quietus",
    "e_faded_star": "quietus",
    "e_stillness": "quietus",
    "e_last_breath": "quietus",
}

LABELS = {
    "plant": ["Рост", "Дар сада", "Порог фей", "Жертва", "Дикий побег"],
    "beast": ["Альфа", "Дар сада", "Порог фей", "Жертва", "Дикий зов"],
    "weapon": ["Заточка", "Быстрая сборка", "Грань оружия", "Цена", "Знак"],
    "link": ["Узы", "Дар сада", "Связь", "Цена", "Эхо"],
    "quietus": ["Тишина", "Дар сада", "Порог фей", "Цена", "Отголосок"],
    "graft": ["Привой", "Дар сада", "Порог фей", "Сгорание", "Мутация"],
    "attack": ["Удар", "Дар сада", "Порог фей", "Цена", "Эхо"],
    "control": ["Воля", "Дар сада", "Порог фей", "Цена", "Морок"],
    "defense": ["Щит", "Дар сада", "Порог фей", "Цена", "Ветер"],
    "move": ["Шаг", "Дар сада", "Порог фей", "Цена", "Ветер"],
}


def walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


def clone(main):
    return copy.deepcopy(main)


def add(main, *ops):
    main.setdefault("do", []).extend(copy.deepcopy(list(ops)))
    return main


def add_if(main, when, ops, **kw):
    cond = {"when": when, "do": copy.deepcopy(list(ops))}
    cond.update(kw)
    main.setdefault("if", []).append(cond)
    return main


def bump(main, dmg=0, block=0, heal=0, fae=0, draw=0, step=0, danger=0):
    if step and "step" in main:
        main["step"] = int(main.get("step", 1)) + step
    if danger and "range" in main:
        main["range"] = int(main["range"]) + danger
    for op in walk(main):
        kind = op.get("op")
        if kind == "damage" and dmg:
            op["n"] = op.get("n", 0) + dmg
        elif kind == "block" and block:
            op["n"] = op.get("n", 0) + block
        elif kind == "heal" and heal:
            op["n"] = op.get("n", 0) + heal
        elif kind == "fae" and fae:
            op["n"] = op.get("n", 0) + fae
        elif kind == "draw" and draw:
            op["n"] = op.get("n", 0) + draw
    return main


def is_selfish(main):
    return main.get("target") in ("self", "plant", "area", "cell_step", "cell_dash")


def cond_ops(cat, main, kind="garden"):
    """Небольшой бонус условия, уместный роли карты."""
    if cat == "plant":
        return ([{"op": "grow_all_plants", "n": 1}] if kind == "garden" else
                [{"op": "grow_random_plant", "n": 2}])
    if cat == "beast":
        return ([{"op": "beast_buff", "hp": 2, "damage": 1}] if kind == "garden" else
                [{"op": "beast_buff", "hp": 3, "damage": 2}])
    if cat == "link":
        return ([{"op": "fae", "n": 1}, {"op": "block", "n": 2}] if kind == "garden" else
                [{"op": "fae", "n": 1}, {"op": "block", "n": 3}])
    if cat == "quietus":
        return ([{"op": "draw", "n": 1}, {"op": "block", "n": 2}] if kind == "garden" else
                [{"op": "fae", "n": 1}, {"op": "block", "n": 3}])
    if cat in ("defense", "move"):
        return [{"op": "block", "n": 4}]
    if cat in ("attack", "control"):
        if is_selfish(main):
            return [{"op": "all_foes", "do": [{"op": "weak", "n": 1}]}]
        return [{"op": "damage", "n": 3}, {"op": "vulnerable", "n": 1}]
    return [{"op": "fae", "n": 1}, {"op": "block", "n": 2}]


def price_effect(cat, main):
    if cat == "plant":
        return [{"op": "grow_all_plants", "n": 2}]
    if cat == "beast":
        return [{"op": "beast_buff", "hp": 4, "damage": 2, "heal": 2}]
    if cat == "link":
        return [{"op": "fae", "n": 2}, {"op": "draw", "n": 2}]
    if cat == "quietus":
        return [{"op": "draw", "n": 2}, {"op": "block", "n": 4}]
    if cat in ("defense", "move"):
        return [{"op": "block", "n": 7}, {"op": "evasion", "n": 3}]
    if cat in ("attack", "control"):
        if is_selfish(main):
            return [{"op": "all_foes", "do": [{"op": "vulnerable", "n": 1}]}]
        return [{"op": "damage", "n": 5}, {"op": "root", "n": 1}]
    return [{"op": "fae", "n": 2}, {"op": "draw", "n": 1}]


def wild_effect(cat, main, cid):
    if cat == "plant":
        if cid == "e_sleeping_bud":
            return [{"op": "draw", "n": 2}, {"op": "block", "n": 3}]
        return [{"op": "plant", "plant": "glowing_moss", "n": 1, "grow_fae": 4,
                 "plant_name": "Дикий побег", "grow_text": 2}]
    if cat == "beast":
        return [{"op": "beast_buff", "hp": 4, "damage": 2, "heal": 2}]
    if cat == "link":
        return ([{"op": "soul_link", "n": 2}] if main.get("target") == "enemy" else
                [{"op": "draw", "n": 2}, {"op": "fae", "n": 2}])
    if cat == "quietus":
        return [{"op": "draw", "n": 2}, {"op": "fae", "n": 2}]
    if cat in ("defense", "move"):
        return [{"op": "fort", "n": 1}]
    if cat in ("attack", "control"):
        if cid == "e_eclipse":
            return [{"op": "all_foes", "do": [{"op": "weak", "n": 2}]}]
        if cid == "e_last_star":
            return [{"op": "all_foes", "do": [{"op": "stun"}]}]
        if cid == "e_sleep_mist":
            return [{"op": "all_foes", "do": [{"op": "sleep_weak", "n": 3}]}]
        if cid in ("e_star_rain",):
            return [{"op": "all_foes", "do": [{"op": "vulnerable", "n": 1}]}]
        return [{"op": "kill_echo", "n": 5}]
    if cat == "weapon":
        return []
    if cat == "graft":
        return []
    return [{"op": "draw", "n": 2}]


def upgrade(cat, main, cid, card):
    if cat == "weapon":
        main["weapon_mods"] = dict(main.get("weapon_mods") or {})
        main["weapon_mods"]["damage"] = int(main["weapon_mods"].get("damage", 0)) + 4
        return main
    if cat == "graft":
        for op in walk(main):
            if op.get("op") == "attach":
                op["bonus"] = dict(op.get("bonus") or {})
                op["bonus"]["fae"] = int(op["bonus"].get("fae", 0)) + 1
                op["bonus"]["block"] = int(op["bonus"].get("block", 0)) + 2
        return main
    if cat == "plant":
        if cid == "e_sleeping_bud":
            return main
        for op in walk(main):
            if op.get("op") == "plant":
                main["fae_bonus"] = dict(main.get("fae_bonus") or {})
                main["fae_bonus"]["growth"] = int(main["fae_bonus"].get("growth", 0)) + 1
                op["grow_fae"] = max(1, int(op.get("grow_fae", 4)) - 1)
        return main
    if cat == "beast":
        for op in walk(main):
            if op.get("op") == "beast":
                op["stats"] = dict(op.get("stats") or {})
                op["stats"]["hp"] = int(op["stats"].get("hp", 0)) + 2
                op["stats"]["dmg"] = int(op["stats"].get("dmg", 0)) + 2
        return main
    return bump(main, dmg=3, block=3, heal=2, fae=1, draw=1, step=1)


def weapon_options(card, labels, cid):
    base = clone(card["main"])
    base_name = card["name"]
    mods = base.get("weapon_mods") or {}
    parts = {
        "e_moon_scythe": ["e_part_scythe_arc", "e_part_scythe_blade"],
        "e_light_shadow": ["e_part_light_light", "e_part_light_shadow"],
        "e_dawn_blade": ["e_part_dawn_hilt", "e_part_dawn_blade"],
        "e_storm_spear": ["e_part_storm_shaft", "e_part_storm_tip"],
    }.get(cid)

    def opt(label, patch, extra=None, text=None):
        m = clone(base)
        m.update(patch)
        if text:
            add(m, {"op": "note", "text": text})
        data = {"label": label, "name": f"{base_name}: {label}", "main": m}
        data.update(extra or {})
        return data

    second = {"assemble_min": 2}
    if parts:
        second["parts"] = parts
    return [
        opt(labels[0], {"weapon_mods": {**mods, "damage": int(mods.get("damage", 0)) + 4}},
            text="Оружие: +4 урона."),
        opt(labels[1], second, text="Собрать оружие из двух частей."),
        opt(labels[2], {"weapon_mods": {**mods, "vulnerable": 1, "root": 1}},
            text="Оружие: уязвимость 1 и корни 1."),
        opt(labels[3], {"weapon_mods": {**mods, "damage": 6, "vulnerable": 1}},
            {"cost": int(card["cost"]) + 1}, text="Оружие: +6 урона и уязвимость 1."),
        opt(labels[4], {"weapon_mods": {**mods, "stun": 1, "draw": 1, "fae": 2}},
            text="Оружие: оглушение 1, карта и 2 феи."),
    ]


def graft_options(card, labels, cid):
    base = clone(card["main"])
    base_name = card["name"]

    def burst_ops(which):
        table = {
            "e_symbiosis": (
                [{"op": "fae", "n": 3}, {"op": "draw", "n": 2}, {"op": "block", "n": 4}],
                [{"op": "fae", "n": 4}, {"op": "draw", "n": 3}, {"op": "energy", "n": 1}],
            ),
            "e_ivy_graft": (
                [{"op": "block", "n": 12}, {"op": "fae", "n": 2}],
                [{"op": "block", "n": 14}, {"op": "fae", "n": 2}, {"op": "thorns", "n": 2}],
            ),
            "e_thorn_graft": (
                [{"op": "damage", "n": 10}, {"op": "root", "n": 2}],
                [{"op": "damage", "n": 12}, {"op": "aoe_target", "r": 1,
                                             "do": [{"op": "root", "n": 1}]}],
            ),
            "e_moon_moss": (
                [{"op": "fae", "n": 3}, {"op": "block", "n": 4}, {"op": "heal", "n": 4}],
                [{"op": "fae", "n": 4}, {"op": "draw", "n": 2}],
            ),
            "e_parasite_flower": (
                [{"op": "damage", "n": 8}, {"op": "heal", "n": 6}, {"op": "root", "n": 1}],
                [{"op": "damage", "n": 10}, {"op": "heal", "n": 8}, {"op": "vulnerable", "n": 1}],
            ),
        }
        return table[cid][which]

    def attach_with_bonus(extra_bonus):
        m = clone(base)
        for op in walk(m):
            if op.get("op") == "attach":
                op["bonus"] = {**(op.get("bonus") or {}), **extra_bonus}
        return m

    def attach_with_burst(ops, text):
        m = clone(base)
        for op in walk(m):
            if op.get("op") == "attach":
                op["burst"] = {"ops": ops, "text": text}
        return m

    return [
        {"label": labels[0], "name": f"{base_name}: {labels[0]}",
         "main": attach_with_bonus({"fae": 1, "block": 2})},
        {"label": labels[1], "name": f"{base_name}: {labels[1]}", "main": attach_with_bonus({"block": 4})},
        {"label": labels[2], "name": f"{base_name}: {labels[2]}", "main": attach_with_bonus({"fae": 2})},
        {"label": labels[3], "name": f"{base_name}: {labels[3]}",
         "main": attach_with_burst(burst_ops(0), "Прививка сгорела: мощный разовый эффект"),
         "cost": int(card["cost"]) + 1},
        {"label": labels[4], "name": f"{base_name}: {labels[4]}",
         "main": attach_with_burst(burst_ops(1), "Прививка сгорела: мутация")},
    ]


def build(card, cat, labels, cid):
    base = card["main"]
    base_name = card["name"]
    if cat == "weapon":
        return weapon_options(card, labels, cid)
    if cat == "graft":
        return graft_options(card, labels, cid)
    if cid == "e_sleeping_bud":
        reactions = [
            ("Ветвь фей", [{"op": "fae", "n": 3, "per": {"what": "fae", "k": 1, "div": 4}}], {}),
            ("Ветвь добора", [{"op": "fae", "n": 1}, {"op": "draw", "n": 1}, {"op": "block", "n": 3}], {}),
            ("Ветвь стаи", [{"op": "fae", "n": 1}, {"op": "beast_buff", "hp": 2, "damage": 1}], {}),
            ("Ветвь шипов", [{"op": "damage", "n": 4}, {"op": "root", "n": 1}, {"op": "fae", "n": 1}], {}),
            ("Ветвь цветения", [{"op": "draw", "n": 2}, {"op": "fae", "n": 2}, {"op": "block", "n": 3}],
             {"plant_repeats": 2}),
        ]
        out = []
        for i, (label, reaction, extra) in enumerate(reactions):
            m = clone(base)
            m["do"] = [{"op": "note", "text": f"Когда растение созревает: {label.lower()}."}]
            data = {"label": labels[i], "name": f"{base_name}: {labels[i]}", "main": m,
                    "reactions": {"plant_matured": reaction}}
            data.update(extra)
            out.append(data)
        return out
    out = []

    # 1. Усиление
    m = upgrade(cat, clone(base), cid, card)
    out.append(("усиление", m, {}))

    # 2. Условие «Сад»
    m = clone(base)
    add_if(m, {"k": "garden"}, cond_ops(cat, m, "garden"))
    out.append(("условие сада", m, {}))

    # 3. Условие «Феи» / «Связь»
    m = clone(base)
    add_if(m, {"k": "fae", "n": 6}, cond_ops(cat, m, "fae"))
    if cat == "link":
        add_if(m, {"k": "linked_hand", "n": 1}, cond_ops(cat, m, "link"))
    out.append(("условие фей", m, {}))

    # 4. Цена: изгнание для обычных, +1 цена для уже изгоняемых
    m = clone(base)
    extra = price_effect(cat, m)
    add(m, *extra)
    rules = card.get("rules") or ()
    has_exhaust = any(r == "exhaust" or str(r).startswith("exhaust_") for r in rules)
    if not has_exhaust:
        out.append(("цена изгнание", m, {"exhaust": True}))
    else:
        out.append(("цена +1", m, {"cost": int(card["cost"]) + 1}))

    # 5. Дикая ветка
    m = clone(base)
    wild = wild_effect(cat, m, cid)
    extra_wild = {}
    if cat == "plant" and cid != "e_sleeping_bud":
        for op in walk(m):
            if op.get("op") == "plant":
                op["bonus"] = dict(op.get("bonus") or {})
                op["bonus"]["damage"] = int(op["bonus"].get("damage", 0)) + 4
                op["bonus"]["root_all"] = 1
                op["bonus"]["draw"] = int(op["bonus"].get("draw", 0)) + 1
    elif cat == "quietus":
        reactions = dict(card.get("reactions") or {})
        q = list(reactions.get("quietus") or [])
        q += [{"op": "damage", "n": 4}, {"op": "root", "n": 1}, {"op": "draw", "n": 1}]
        reactions["quietus"] = q
        extra_wild["reactions"] = reactions
        add(m, {"op": "note", "text": "Тишина при сбросе: 4 урона, корни 1 и карта."})
    elif cat == "beast":
        for op in walk(m):
            if op.get("op") == "beast":
                op["stats"] = dict(op.get("stats") or {})
                op["stats"]["root_all"] = True
                op["stats"]["dmg"] = int(op.get("stats", {}).get("dmg", 0)) + 2
    elif cat == "graft":
        for op in walk(m):
            if op.get("op") == "attach":
                op["burst"] = {"ops": wild, "text": "Прививка сгорела: новый эффект"}
    elif cat == "weapon":
        m["weapon_mods"] = {"damage": 4, "stun": 1, "vulnerable": 1}
    else:
        if cid == "e_moon_bridge":
            wild = [{"op": "wind_zone", "n": 2}]
        add(m, *wild)
    out.append(("дикая", m, extra_wild))

    assert len(out) == 5
    options = [
        {"label": labels[i], "name": f"{base_name}: {labels[i]}", "main": m, **extra}
        for i, (_, m, extra) in enumerate(out)
    ]
    seen = set()
    for option in options:
        key = json.dumps(option["main"], sort_keys=True, ensure_ascii=False)
        if key in seen:
            option["main"].setdefault("do", []).append(
                {"op": "note", "text": f"Прозрение: {option['label']}."})
            key = json.dumps(option["main"], sort_keys=True, ensure_ascii=False)
        seen.add(key)
    return options


def main():
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    cards = data["cards"]
    for cid, cat in CATEGORY.items():
        card = cards[cid]
        labels = LABELS[cat]
        opts = build(card, cat, labels, cid)
        card["growth"][0]["options"] = opts
        print(f"{cid}: {card['name']} — {len(opts)} веток")
    with open(PATH, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
