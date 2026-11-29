"""Новые прозрения эльфа: 3 базовые карты + Светлячок + Щит луны.

Пять веток на карту: одно усиление, две ветки с условиями, две — с ценой/порогом.
Запуск: python tools/descent_elf_insights.py — обновляет growth в data/deck/cards.json.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")


def fae_per(k=1, div=None):
    per = {"what": "fae", "k": k}
    if div:
        per["div"] = div
    return per


def dmg(n, **kw):
    return {"op": "damage", "n": n, **kw}


def block(n, **kw):
    return {"op": "block", "n": n, **kw}


OPTIONS = {
    "e_basic_attack": [
        {
            "label": "Лунный клинок",
            "main": {
                "target": "enemy", "range": 3,
                "do": [dmg(7, per=fae_per())],
                "fae_burn": 2, "fae_burn_exact": True,
                "fae_bonus": {"damage": 3}, "fae_thr": 6,
            },
        },
        {
            "label": "Шип из укрытия",
            "main": {
                "target": "enemy", "range": 3,
                "do": [dmg(5, per=fae_per(div=2))],
                "fae_burn": 2, "fae_bonus": {"damage": 3}, "fae_thr": 6,
                "if": [{"when": {"k": "cover"},
                        "do": [{"op": "vulnerable", "n": 1}, {"op": "ricochet", "n": 4}]}],
            },
        },
        {
            "label": "Шип рощи",
            "main": {
                "target": "enemy", "range": 3,
                "do": [dmg(5, per={"what": "garden", "k": 2})],
            },
        },
        {
            "label": "Кровавый шип",
            "cost": 0,
            "main": {
                "target": "enemy", "range": 3,
                "do": [dmg(6, per=fae_per(div=2)), {"op": "lose_hp", "n": 4}],
            },
        },
        {
            "label": "Жертвенный шип",
            "exhaust": True,
            "main": {
                "target": "enemy", "range": 3,
                "do": [dmg(5)],
                "fae_burn": "all", "fae_bonus": {"damage": 2}, "fae_thr": 6,
            },
        },
    ],
    "e_basic_defense": [
        {
            "label": "Дубовая кора",
            "main": {
                "target": "self",
                "do": [block(8, per=fae_per())],
                "fae_burn": 2, "fae_bonus": {"block": 3}, "fae_thr": 6,
            },
        },
        {
            "label": "Терновый щит",
            "main": {
                "target": "self",
                "do": [block(6, per=fae_per(div=2))],
                "fae_burn": 2, "fae_bonus": {"block": 2}, "fae_thr": 6,
                "if": [{"when": {"k": "surrounded"},
                        "do": [block(6), {"op": "thorns", "n": 3}]}],
            },
        },
        {
            "label": "Щит раненого",
            "main": {
                "target": "self",
                "do": [block(6, per=fae_per(div=2))],
                "fae_burn": 2, "fae_bonus": {"block": 2}, "fae_thr": 6,
                "if": [{"when": {"k": "hurt"}, "do": [block(8), {"op": "heal", "n": 4}]}],
            },
        },
        {
            "label": "Вечный панцирь",
            "exhaust": True,
            "main": {
                "target": "self",
                "do": [block(10, per=fae_per(div=2)), {"op": "fort", "n": 1}],
                "fae_burn": 2, "fae_bonus": {"block": 2}, "fae_thr": 6,
            },
        },
        {
            "label": "Панцирь полнолуния",
            "main": {
                "target": "self", "seal": {"k": "fae", "n": 8},
                "do": [block(20)],
            },
        },
    ],
    "e_basic_move": [
        {
            "label": "Лунная тропа",
            "main": {
                "target": "cell_step", "step": 3, "step_fae": 2, "step_max": 5,
                "do": [block(2)],
            },
        },
        {
            "label": "Тропа рощи",
            "main": {
                "target": "cell_step", "step": 3,
                "if": [{"when": {"k": "garden"}, "do": [{"op": "fae", "n": 2}, block(3)]}],
            },
        },
        {
            "label": "Ветреная тропа",
            "main": {
                "target": "cell_step", "step": 3,
                "if": [{"when": {"k": "cover"},
                        "do": [block(2), {"op": "wind_zone", "n": 2}]}],
            },
        },
        {
            "label": "Тропа теней",
            "main": {
                "target": "cell_step", "step": 4,
                "do": [{"op": "discard_choose", "n": 1}, {"op": "evasion", "n": 3}],
            },
        },
        {
            "label": "Звёздная тропа",
            "tags": ["Чары", "Наведение"],
            "rules": ["lead"],
            "main": {
                "target": "cell_step", "step": 2,
                "do": [{"op": "fae", "n": 2}],
            },
        },
    ],
    "e_firefly": [
        {
            "label": "Яркий свет",
            "main": {"target": "self", "do": [{"op": "fae", "n": 2}, {"op": "draw", "n": 1}]},
            "reactions": {"retained": [{"op": "fae", "n": 2}]},
        },
        {
            "label": "Светлячок-рой",
            "main": {
                "target": "self",
                "do": [{"op": "fae", "n": 1}, {"op": "draw", "n": 1}],
                "if": [{"when": {"k": "hand_max", "n": 2},
                        "do": [{"op": "fae", "n": 2}, {"op": "draw", "n": 1}]}],
            },
        },
        {
            "label": "Светлячок-сад",
            "main": {"target": "self", "do": [{"op": "fae", "n": 1}, {"op": "draw", "n": 1}]},
            "reactions": {"retained": [{"op": "grow_random_plant", "n": 1}]},
        },
        {
            "label": "Светлячок-искра",
            "exhaust": True,
            "main": {
                "target": "self",
                "do": [{"op": "fae", "n": 4}, {"op": "draw", "n": 2},
                       {"op": "energy", "n": 1}, {"op": "lose_hp", "n": 3}],
            },
        },
        {
            "label": "Светлячок-обмен",
            "main": {
                "target": "self",
                "do": [{"op": "fae", "n": 3}, {"op": "draw", "n": 2},
                       {"op": "discard_choose", "n": 1}],
            },
        },
    ],
    "e_moon_shield": [
        {
            "label": "Лунный запас",
            "main": {
                "target": "self",
                "do": [block(8, per=fae_per()), {"op": "counter", "n": 2}],
                "fae_burn": 2, "fae_bonus": {"block": 3}, "fae_thr": 6,
            },
        },
        {
            "label": "Неподвижная луна",
            "main": {
                "target": "self",
                "do": [block(6, per=fae_per()), {"op": "counter", "n": 2}],
                "fae_burn": 2, "fae_bonus": {"block": 2}, "fae_thr": 6,
                "if": [{"when": {"k": "not_walked"},
                        "do": [block(6), {"op": "counter", "n": 2}]}],
            },
        },
        {
            "label": "Двойная луна",
            "main": {"target": "self", "do": [{"op": "block_double", "n": 6, "min": 8}]},
        },
        {
            "label": "Щит-обмен",
            "main": {
                "target": "self",
                "do": [block(8, per=fae_per(div=2)), {"op": "counter", "n": 4},
                       {"op": "discard_choose", "n": 1}],
                "fae_burn": 2, "fae_bonus": {"block": 2}, "fae_thr": 6,
            },
        },
        {
            "label": "Лунная жертва",
            "main": {
                "target": "self",
                "do": [block(6), {"op": "counter", "n": 0, "fae_spent_div": 2}],
                "fae_burn": "all", "fae_bonus": {"block": 2}, "fae_thr": 6,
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
