"""Точечные правки прозрений Наёмника: убрать одинаковые ветки CZN."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")


def main():
    data = json.load(open(PATH, encoding="utf-8"))
    cards = data["cards"]

    card = cards["m_czn_overpower"]
    for option in card["growth"][0]["options"]:
        if option.get("label") == "Оборона":
            option["main"] = {
                "target": "self",
                "do": [
                    {"op": "block", "n": 10},
                    {"op": "aoe_adjacent", "do": [{"op": "push", "n": 1}]},
                    {"op": "fort", "n": 1},
                ],
                "vfx": "shield_wall",
            }

    card = cards["m_czn_ice_wall"]
    for option in card["growth"][0]["options"]:
        if option.get("label") == "Щит-крышка":
            option["main"] = {
                "target": "self",
                "do": [{"op": "block", "n": 10}, {"op": "counter", "n": 3}],
                "vfx": "shield_wall",
            }

    with open(PATH, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("Наёмник: «Оборона» и «Щит-крышка» больше не дублируют базовые ветки")


if __name__ == "__main__":
    main()
