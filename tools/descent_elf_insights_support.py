"""Новые прозрения эльфа, пакет «оставшиеся генераторы и добор».

Звёздный колодец, Утренняя звезда, Двулист, Компас рощи, Парные звёзды.
Запуск: python tools/descent_elf_insights_support.py — обновляет growth в data/deck/cards.json.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")


def fae(n, **kw):
    return {"op": "fae", "n": n, **kw}


def draw(n=1):
    return {"op": "draw", "n": n}


def block(n, **kw):
    return {"op": "block", "n": n, **kw}


OPTIONS = {
    "e_star_well": [
        {
            "label": "Колодец бездны",
            "exhaust": True,
            "main": {"target": "self", "do": [fae(7), draw(2)]},
        },
        {
            "label": "Колодец пустоты",
            "main": {
                "target": "self", "do": [fae(2), draw(1)],
                "if": [{"when": {"k": "fae_max", "n": 0}, "do": [fae(4), draw(1)]}],
            },
        },
        {
            "label": "Колодец сада",
            "main": {
                "target": "self", "do": [fae(3), draw(1)],
                "if": [{"when": {"k": "garden"}, "do": [{"op": "grow_all_plants", "n": 1}]}],
            },
        },
        {
            "label": "Колодец эха",
            "main": {
                "target": "self",
                "do": [fae(3), fae(0, per={"what": "played", "k": 1}), draw(1)],
            },
        },
        {
            "label": "Колодец силы",
            "main": {"target": "self", "do": [fae(4), draw(1), {"op": "energy", "n": 1}]},
        },
    ],
    "e_morning_star": [
        {
            "label": "Первая звезда",
            "main": {
                "target": "self", "do": [fae(2), draw(1)],
                "if": [{"when": {"k": "first"}, "do": [fae(3), draw(1), {"op": "energy", "n": 1}]}],
            },
        },
        {
            "label": "Ранний луч",
            "main": {
                "target": "self",
                "do": [{"op": "fae", "n": 5, "per": {"what": "played", "k": -1}, "min": 1}, draw(1)],
            },
        },
        {
            "label": "Звезда полудня",
            "main": {
                "target": "self", "do": [fae(2), draw(1)],
                "if": [{"when": {"k": "position", "from": 1, "to": 2},
                        "do": [fae(2), draw(1)]}],
            },
        },
        {
            "label": "Звезда заката",
            "main": {
                "target": "self", "do": [fae(2), draw(1)],
                "if": [{"when": {"k": "series", "n": 4},
                        "do": [fae(1), draw(1), {"op": "energy", "n": 1}]}],
            },
        },
        {
            "label": "Звезда дара",
            "main": {
                "target": "self", "do": [fae(2), draw(1)],
                "if": [{"when": {"k": "first"}, "do": [fae(1), block(5)]}],
            },
        },
    ],
    "e_twoleaf": [
        {
            "label": "Трилистник",
            "rules": ["exhaust_3"],
            "main": {
                "target": "self",
                "do": [{"op": "fae", "n": 1, "per": {"what": "uses", "k": 1}}, draw(1)],
            },
        },
        {
            "label": "Двулист-выбор",
            "main": {
                "target": "self",
                "do": [fae(2), draw(2), {"op": "discard_choose", "n": 1}],
            },
        },
        {
            "label": "Двулист-сила",
            "main": {
                "target": "self", "no_ballista": True,
                "do": [{"op": "strength", "n": 1}, block(2), fae(1)],
            },
        },
        {
            "label": "Двулист-рост",
            "main": {
                "target": "self",
                "do": [{"op": "fae", "n": 0, "per": {"what": "uses", "k": 1}},
                       {"op": "block", "n": 0, "per": {"what": "uses", "k": 1}}, draw(1)],
            },
        },
        {
            "label": "Двулист-финал",
            "rules": [],
            "exhaust": True,
            "main": {"target": "self", "do": [fae(5), draw(2), {"op": "energy", "n": 1}]},
        },
    ],
    "e_grove_compass": [
        {
            "label": "Компас фей",
            "main": {
                "target": "self", "do": [fae(2), draw(1)],
                "if": [{"when": {"k": "had_lead"}, "do": [draw(1)]}],
            },
        },
        {
            "label": "Компас охотника",
            "main": {
                "target": "self", "do": [draw(2)],
                "if": [{"when": {"k": "had_lead"}, "do": [fae(2), draw(1)]}],
            },
        },
        {
            "label": "Компас жертвы",
            "exhaust": True,
            "main": {"target": "self", "do": [draw(3), fae(3), {"op": "energy", "n": 1}]},
        },
        {
            "label": "Компас связи",
            "main": {
                "target": "self", "do": [fae(1), draw(1)],
                "if": [{"when": {"k": "linked_hand", "n": 1}, "do": [fae(1)]}],
            },
        },
        {
            "label": "Компас пустоты",
            "main": {
                "target": "self", "do": [fae(1), draw(1)],
                "if": [{"when": {"k": "hand_max", "n": 0}, "do": [fae(1), draw(2)]}],
            },
        },
    ],
    "e_twin_stars": [
        {
            "label": "Тройные звёзды",
            "main": {
                "target": "self", "do": [fae(2), draw(1)],
                "if": [{"when": {"k": "linked_hand", "n": 1}, "do": [fae(3)]}],
            },
        },
        {
            "label": "Звёздный хор",
            "main": {
                "target": "self",
                "do": [fae(1), fae(0, per={"what": "hand_tag:linked", "k": 1}), draw(1)],
            },
        },
        {
            "label": "Звёздная роща",
            "main": {
                "target": "self", "do": [fae(2), draw(1)],
                "if": [{"when": {"k": "garden"}, "do": [{"op": "grow_random_plant", "n": 1}]}],
            },
        },
        {
            "label": "Парная жертва",
            "exhaust": True,
            "main": {
                "target": "self",
                "do": [fae(0, per={"what": "hand_tag:linked", "k": 3}), draw(2)],
            },
        },
        {
            "label": "Звёздный обмен",
            "main": {
                "target": "self",
                "do": [fae(3), draw(2), {"op": "discard_choose", "n": 1}],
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
