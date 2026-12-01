"""Прозрения Жреца: комбинации действий на одном свитке.

Не количество карт, а новые сочетания смыслов: двойной смысл, ступень,
повтор, хор и связка через другую статую.

Запуск: python tools/descent_priest_insights.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")

NAMES = {"attack": "Атака", "defense": "Защита", "move": "Движение",
         "curse": "Проклятие", "gift": "Дар", "summon": "Призыв"}
ROMAN = ("I", "II", "III", "IV")
OTHER = {"attack": "curse", "curse": "attack", "defense": "gift",
         "gift": "defense", "move": "summon", "summon": "move"}


def act(m, q=1, n=1):
    out = {"m": m}
    if q > 1:
        out["q"] = q
    if n > 1:
        out["n"] = n
    return out


def combo_text(acts, then=()):
    parts = []
    for a in acts:
        s = f"*{NAMES[a['m']]}*"
        if a.get("q", 1) > 1:
            s += " " + ROMAN[min(a["q"], 4) - 1]
        if a.get("n", 1) > 1:
            s += f" ×{a['n']}"
        parts.append(s)
    out = ", затем ".join(parts)
    for step in then:
        out += f", затем *{NAMES[step['m']]}* другой статуей"
    return out + "."


def options(card):
    m = card["meaning"]
    other = OTHER[m]
    return [
        {"label": f"{NAMES[m]} и {NAMES[other]}",
         "main": {"target": "statue", "say": combo_text([act(m), act(other)])},
         "acts": [act(m), act(other)], "then": [], "chorus": False},
        {"label": f"{NAMES[m]} II",
         "main": {"target": "statue", "say": combo_text([act(m, q=2)])},
         "acts": [act(m, q=2)], "then": [], "chorus": False},
        {"label": f"{NAMES[m]} ×2",
         "main": {"target": "statue", "say": combo_text([act(m, n=2)])},
         "acts": [act(m, n=2)], "then": [], "chorus": False},
        {"label": f"Хор: {NAMES[m]}",
         "main": {"target": "statue", "say": combo_text([act(m)]) + " Все статуи."},
         "acts": [act(m)], "then": [], "chorus": True},
        {"label": f"{NAMES[m]} через статую",
         "main": {"target": "statue", "say": combo_text([act(m)], [{"m": other, "who": "other"}])},
         "acts": [act(m)], "then": [{"m": other, "who": "other"}], "chorus": False},
    ]


def main():
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    cards = data["cards"]
    changed = 0
    for cid, card in cards.items():
        if not cid.startswith("sc_") or not card.get("meaning") or card.get("category") != "hero":
            continue
        card["growth"] = [{"uses": 3, "options": options(card)}]
        changed += 1
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Обновлены свитки: {changed}")


if __name__ == "__main__":
    main()
