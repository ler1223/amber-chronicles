"""Новые прозрения эльфа, пакет «атаки и контроль».

Лунная стрела, Сон, Терновый суд, Нить судьбы, Рёв фей.
Запуск: python tools/descent_elf_insights_attacks.py — обновляет growth в data/deck/cards.json.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")


def fae(n, **kw):
    return {"op": "fae", "n": n, **kw}


def draw(n=1):
    return {"op": "draw", "n": n}


def dmg(n, **kw):
    return {"op": "damage", "n": n, **kw}


def root(n=1):
    return {"op": "root", "n": n}


OPTIONS = {
    "e_moon_arrow": [
        {
            "label": "Луна в зените",
            "main": {
                "target": "enemy", "range": 6,
                "do": [dmg(8, per={"what": "fae", "k": 1})],
                "fae_burn": 2, "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "line_fae": 6, "pierce": True,
            },
        },
        {
            "label": "Охотничья стрела",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(6, per={"what": "fae", "k": 1})],
                "fae_burn": 2, "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [{"when": {"k": "wounded"}, "mult": 2, "do": [{"op": "vulnerable", "n": 1}]}],
            },
        },
        {
            "label": "Стрела рощи",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(5, per={"what": "garden", "k": 2})],
                "if": [{"when": {"k": "garden"}, "do": [root(1)]}],
            },
        },
        {
            "label": "Стрела-эхо",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(6, per={"what": "fae", "k": 1}), {"op": "kill_echo", "n": 6}],
                "fae_burn": 2, "fae_bonus": {"damage": 3}, "fae_thr": 6,
            },
        },
        {
            "label": "Пронизывающая стрела",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(5)],
                "pierce": True, "fae_burn": 0,
                "if": [{"when": {"k": "fae", "n": 6}, "do": [{"op": "vulnerable", "n": 1}]}],
            },
        },
    ],
    "e_sleep": [
        {
            "label": "Колыбельная",
            "main": {
                "target": "enemy", "range": 4,
                "do": [{"op": "stun"}],
                "if": [{"when": {"k": "weakened"}, "do": [draw(1)]}],
                "fae_burn": 0,
            },
        },
        {
            "label": "Ужасный сон",
            "main": {
                "target": "enemy", "range": 4,
                "do": [{"op": "weak", "n": 2}, {"op": "vulnerable", "n": 1}],
                "if": [{"when": {"k": "fae", "n": 6}, "do": [{"op": "stun"}]}],
                "fae_burn": 0,
            },
        },
        {
            "label": "Сонный вихрь",
            "main": {
                "target": "self",
                "do": [{"op": "aoe_radius", "r": 2, "do": [{"op": "weak", "n": 1}]}],
                "if": [{"when": {"k": "fae", "n": 6},
                        "do": [{"op": "aoe_radius", "r": 2, "do": [{"op": "stun"}]}]}],
                "fae_burn": 0,
            },
        },
        {
            "label": "Сон наяву",
            "main": {
                "target": "enemy", "range": 4,
                "do": [{"op": "stun"}, {"op": "sleep_weak", "n": 3}],
                "fae_burn": 0,
            },
        },
        {
            "label": "Сонный приговор",
            "cost": 2,
            "exhaust": True,
            "main": {
                "target": "self",
                "do": [{"op": "all_foes", "do": [{"op": "weak", "n": 2}, {"op": "vulnerable", "n": 2}]}],
            },
        },
    ],
    "e_thorn_court": [
        {
            "label": "Терновый приговор",
            "main": {
                "target": "enemy", "range": 4,
                "do": [dmg(7, per={"what": "fae", "k": 1}), root(2)],
                "fae_burn": 3, "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [{"when": {"k": "rooted"}, "plus": 2}],
            },
        },
        {
            "label": "Суд рощи",
            "main": {
                "target": "enemy", "range": 4,
                "do": [dmg(5, per={"what": "garden", "k": 2}), root(1)],
            },
        },
        {
            "label": "Кровоточащий суд",
            "main": {
                "target": "enemy", "range": 4,
                "do": [dmg(5, per={"what": "fae", "k": 1}), root(1), {"op": "vulnerable", "n": 1}],
                "fae_burn": 3, "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [{"when": {"k": "fae", "n": 6},
                        "do": [{"op": "aoe_target", "r": 1, "do": [root(1)]}]}],
            },
        },
        {
            "label": "Терновый обмен",
            "main": {
                "target": "enemy", "range": 4,
                "do": [dmg(8), root(2), {"op": "discard_choose", "n": 1}],
            },
        },
        {
            "label": "Урожай корней",
            "main": {
                "target": "self",
                "do": [{"op": "damage_rooted", "n": 10, "per": {"what": "fae", "k": 3}}],
                "fae_burn": 0,
            },
        },
    ],
    "e_fate_thread": [
        {
            "label": "Нить обрыва",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(8, per={"what": "fae", "k": 1})],
                "fae_burn": 4, "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [{"when": {"k": "fae", "n": 6},
                        "do": [{"op": "execute_below", "n": 40}]}],
            },
        },
        {
            "label": "Нить времени",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(8, per={"what": "fae", "k": 1})],
                "fae_burn": 4, "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [
                    {"when": {"k": "full_hp"}, "mult": 2},
                    {"when": {"k": "fae", "n": 6}, "do": [{"op": "execute_below", "n": 30}]},
                ],
            },
        },
        {
            "label": "Нить связи",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(8, per={"what": "fae", "k": 1})],
                "fae_burn": 4, "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [{"when": {"k": "linked_hand", "n": 1}, "plus": 5, "do": [draw(1)]}],
            },
        },
        {
            "label": "Нить рощи",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(8, per={"what": "fae", "k": 1}), {"op": "garden_aoe", "n": 6, "r": 1}],
                "fae_burn": 4, "fae_bonus": {"damage": 3}, "fae_thr": 6,
            },
        },
        {
            "label": "Связанные нити",
            "main": {
                "target": "enemy", "range": 5,
                "do": [dmg(6, per={"what": "fae", "k": 1}), {"op": "soul_link", "n": 2}],
                "fae_burn": 2, "fae_bonus": {"damage": 3}, "fae_thr": 6,
            },
        },
    ],
    "e_fae_roar": [
        {
            "label": "Рёв стаи",
            "main": {
                "target": "self",
                "do": [{"op": "aoe_radius", "r": 2,
                        "do": [dmg(8, per={"what": "fae", "k": 2})]}],
                "fae_burn": "all", "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [{"when": {"k": "fae", "n": 6},
                        "do": [{"op": "aoe_radius", "r": 2, "do": [{"op": "vulnerable", "n": 1}]}]}],
            },
        },
        {
            "label": "Рёв рощи",
            "main": {
                "target": "self",
                "do": [{"op": "aoe_radius", "r": 1,
                        "do": [dmg(8, per={"what": "fae", "k": 2})]},
                       {"op": "garden_aoe", "n": 6, "r": 1}],
                "fae_burn": "all", "fae_bonus": {"damage": 3}, "fae_thr": 6,
            },
        },
        {
            "label": "Рёв ужаса",
            "main": {
                "target": "self",
                "do": [{"op": "aoe_radius", "r": 2, "do": [dmg(6), {"op": "weak", "n": 1}, {"op": "stun"}]}],
                "fae_burn": 0,
            },
        },
        {
            "label": "Рёв эха",
            "main": {
                "target": "self",
                "do": [{"op": "aoe_radius", "r": 1,
                        "do": [dmg(8, per={"what": "fae", "k": 2})]}],
                "fae_burn": "all", "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [{"when": {"k": "foes_max", "n": 1}, "do": [fae(3), draw(1)]}],
            },
        },
        {
            "label": "Рёв жертвы",
            "exhaust": True,
            "main": {
                "target": "self",
                "do": [{"op": "aoe_radius", "r": 2,
                        "do": [dmg(10), {"op": "vulnerable", "n": 2}]}],
                "fae_burn": 0,
            },
        },
    ],
}


def main():
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    cards = data["cards"]
    for cid, options in OPTIONS.items():
        card = cards[cid]
        growth = card.setdefault("growth", [{"uses": 3, "options": []}])
        for option in options:
            option.setdefault("name", option["label"])
        growth[0]["options"] = options
        assert len({o["label"] for o in options}) == 5, cid
        print(f"{cid}: {card['name']} — " + ", ".join(o["label"] for o in options))
    with open(PATH, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
