"""Новые прозрения эльфа, пакет «генераторы и силы фей».

Зов фей, Фейное кольцо, Пыльца, Корона фей, Лесной завет.
Запуск: python tools/descent_elf_insights_generators.py — обновляет growth в data/deck/cards.json.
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


def note(text):
    return {"op": "note", "text": text}


OPTIONS = {
    "e_call_fae": [
        {
            "label": "Зов хора",
            "main": {
                "target": "self",
                "do": [fae(1), fae(0, per={"what": "hand_tag:fae", "k": 1}), draw(1)],
            },
        },
        {
            "label": "Грозовой зов",
            "main": {
                "target": "self",
                "do": [fae(1), fae(0, per={"what": "played", "k": 1}), draw(1)],
            },
        },
        {
            "label": "Одинокий зов",
            "main": {
                "target": "self",
                "do": [fae(1), draw(1)],
                "if": [{"when": {"k": "hand_max", "n": 1}, "do": [fae(3), draw(1)]}],
            },
        },
        {
            "label": "Зов рощи",
            "main": {
                "target": "self",
                "do": [fae(1), draw(1)],
                "if": [{"when": {"k": "garden"},
                        "do": [fae(2), {"op": "grow_random_plant", "n": 1}]}],
            },
        },
        {
            "label": "Великий зов",
            "exhaust": True,
            "main": {"target": "self", "do": [fae(5), draw(1)]},
        },
    ],
    "e_fae_ring": [
        {
            "label": "Кольцо-клад",
            "main": {
                "target": "cell_any", "range": 4,
                "do": [fae(1), {"op": "fae_ring", "n": 3, "bank": True}],
            },
        },
        {
            "label": "Кольцо-родник",
            "main": {
                "target": "cell_any", "range": 4,
                "do": [fae(1), {"op": "fae_ring", "n": 3, "draw": 1}],
            },
        },
        {
            "label": "Кольцо-сад",
            "main": {
                "target": "cell_any", "range": 4,
                "do": [fae(1), {"op": "fae_ring", "n": 3, "grow": 1, "gain": 1, "thr": 99}],
            },
        },
        {
            "label": "Кольцо-ярость",
            "main": {
                "target": "cell_any", "range": 4,
                "do": [fae(1), {"op": "fae_ring", "n": 3, "attack": 3}],
            },
        },
        {
            "label": "Кольцо-слабость",
            "main": {
                "target": "cell_any", "range": 4,
                "do": [fae(1), {"op": "fae_ring", "n": 3, "weak": 1}],
            },
        },
    ],
    "e_pollen": [
        {
            "label": "Пыльца-рой",
            "main": {
                "target": "self",
                "do": [fae(2), fae(0, per={"what": "foes_near", "k": 1})],
            },
        },
        {
            "label": "Споры",
            "main": {
                "target": "self",
                "do": [fae(1), {"op": "aoe_radius", "r": 2,
                                "do": [{"op": "weak", "n": 1}, {"op": "poison", "n": 2}]}],
            },
        },
        {
            "label": "Пыльцевое облако",
            "main": {
                "target": "self",
                "do": [fae(1), {"op": "pollen_cloud", "n": 2, "r": 2, "weak": 1, "fae": 1}],
            },
        },
        {
            "label": "Пыльца-корм",
            "main": {
                "target": "plant_ally",
                "do": [fae(2), {"op": "plant_buff", "growth": 2, "hp": 2, "damage": 2}],
            },
        },
        {
            "label": "Последняя пыльца",
            "exhaust": True,
            "main": {
                "target": "self",
                "do": [fae(3), {"op": "aoe_radius", "r": 2,
                                "do": [{"op": "weak", "n": 2}, {"op": "poison", "n": 2}]}],
            },
        },
    ],
    "e_fae_crown": [
        {
            "label": "Корона зари",
            "main": {
                "target": "self", "do": [],
                "power": {"on": "turn", "do": [
                    fae(2),
                    note("За каждую фею сверх 5 — 1 защита в начале хода."),
                    note("Первая трата 3+ фей берёт карту; при 6 феях — ещё уязвимость 1."),
                ]},
            },
        },
        {
            "label": "Корона хора",
            "main": {
                "target": "self", "do": [],
                "power": {
                    "on": "turn", "do": [fae(1), note("За каждую фею сверх 5 — 1 защита в начале хода.")],
                    "crown_draw": 0, "crown_vuln": 0,
                    "also": [{"on": "play", "tag": "fae", "do": [fae(1)]}],
                },
            },
        },
        {
            "label": "Корона забвения",
            "main": {
                "target": "self", "do": [],
                "power": {
                    "on": "turn", "do": [
                        fae(1),
                        note("За каждую фею сверх 5 — 1 защита в начале хода."),
                        note("Предел фей 15; избыток сверх 10 даёт 2 защиты за фею."),
                    ],
                    "crown_draw": 0, "crown_vuln": 0,
                    "fae_cap": 15, "fae_overflow_block": 2,
                },
            },
        },
        {
            "label": "Корона стаи",
            "main": {
                "target": "self", "do": [],
                "power": {
                    "on": "turn", "do": [
                        fae(1), {"op": "beast_buff", "hp": 2, "damage": 1},
                        note("За каждую фею сверх 5 — 1 защита в начале хода."),
                    ],
                    "crown_draw": 0, "crown_vuln": 0,
                },
            },
        },
        {
            "label": "Корона лечения",
            "main": {
                "target": "self", "do": [],
                "power": {
                    "on": "turn", "do": [{"op": "heal", "n": 4}, {"op": "weak_nearest", "n": 2}],
                    "crown_block": 0, "crown_draw": 0, "crown_vuln": 0,
                },
            },
        },
    ],
    "e_forest_pact": [
        {
            "label": "Завет рощи",
            "main": {
                "target": "self", "do": [],
                "power": {"on": "turn", "do": [fae(1), {"op": "grow_all_plants", "n": 1}],
                          "forest_heal": 0, "forest_block": 0},
            },
        },
        {
            "label": "Завет стаи",
            "main": {
                "target": "self", "do": [],
                "power": {"on": "turn", "do": [fae(1), {"op": "beast_buff", "heal": 2, "damage": 1}],
                          "forest_heal": 0, "forest_block": 0},
            },
        },
        {
            "label": "Завет корней",
            "main": {
                "target": "self", "do": [],
                "power": {
                    "on": "turn", "do": [fae(1)],
                    "also": [{"on": "turn", "when": {"k": "fae", "n": 6},
                              "do": [block(5), {"op": "thorns", "n": 2}]}],
                    "forest_heal": 0, "forest_block": 0,
                },
            },
        },
        {
            "label": "Завет фей",
            "main": {
                "target": "self", "do": [],
                "power": {
                    "on": "turn", "do": [{"op": "heal", "n": 0, "per": {"what": "fae", "k": 1, "div": 3}},
                                         note("Любое лечение: +1 фея за каждые 3.")],
                    "heal_fae": 3, "forest_heal": 0, "forest_block": 0,
                },
            },
        },
        {
            "label": "Завет древа",
            "cost": 3,
            "main": {
                "target": "self", "do": [],
                "power": {
                    "on": "turn", "do": [
                        fae(2),
                        {"op": "heal", "n": 0, "per": {"what": "fae", "k": 2, "div": 3}},
                        {"op": "grow_all_plants", "n": 1},
                    ],
                    "forest_heal": 0, "forest_block": 0,
                },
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
