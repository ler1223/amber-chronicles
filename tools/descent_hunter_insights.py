"""Точечные правки прозрений Охотницы.

«Полный колчан» имел две одинаковые ветки — «Выжидание» и «Тень охотника».
Тень становится темповой: меньше стрел, зато добор.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")


def main():
    data = json.load(open(PATH, encoding="utf-8"))
    card = data["cards"]["h_fill"]
    for option in card["growth"][0]["options"]:
        if option.get("label") == "Тень охотника":
            option["name"] = "Тень охотника"
            option["main"] = {
                "target": "self",
                "do": [
                    {"op": "add_card", "n": 2, "card": "arrow"},
                    {"op": "draw", "n": 2},
                ],
                "vfx": "fletching",
            }
            break
    with open(PATH, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("Охотница: «Тень охотника» больше не дублирует «Выжидание»")


if __name__ == "__main__":
    main()
