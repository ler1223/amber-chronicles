"""Наёмник: пассивка «Натиск» стала картой-улучшением.

У героя одна база — Разгон, толчки и столкновения. «Натиск» теперь Сила,
которую нужно найти и сыграть. Запуск: python tools/descent_merc_upgrades.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = os.path.join(ROOT, "data", "deck", "cards.json")
HEROES = os.path.join(ROOT, "data", "deck", "heroes.json")


def main():
    cards = json.load(open(CARDS, encoding="utf-8"))
    heroes = json.load(open(HEROES, encoding="utf-8"))

    heroes["_doc"] = ("Герои «Спуска» (docs/descent.md). У каждого своя механика, без общего шаблона: "
                      "Наёмник — Разгон, толчки и столкновения, стиль задаёт карта «Натиск»; "
                      "Охотница — метка и добивание, стиль задают карты-улучшения; "
                      "Пиромантка — жар вместо энергии, карты с уровнями за 1–3 жара; Волхв — статуи и свитки; "
                      "Эльф — феи, растения, звери и прививки.")
    hero = heroes["heroes"]["merc"]
    for key in ("passives", "starter_by_variant", "rewards_by_variant", "reward_guarantee"):
        hero.pop(key, None)
    hero["about"] = "Ближний бой, разгон, толчки и столкновения."
    hero["rule"] = ("Разгон: каждая клетка за ход даёт +1 к урону следующего удара (до 5). "
                    "Пассивок нет. «Натиск» — карта-улучшение: толчок даёт +1 Разгон, "
                    "столкновения бьют сильнее.")
    rewards = list(hero.get("rewards") or [])
    if "m_up_press" not in rewards:
        rewards.insert(0, "m_up_press")
    hero["rewards"] = rewards

    cards["cards"]["m_up_press"] = {
        "name": "Натиск",
        "type": "power",
        "cost": 2,
        "rarity": 2,
        "category": "hero",
        "art": "gift_giant_slayer",
        "ill": ["croc_legend", 0.5, 0.63, 0.55],
        "tags": ["Удар", "Толчок"],
        "main": {"target": "self", "do": [], "power": {"mod": "merc_press"}, "vfx": "e_war_cry"},
        "alt": {"target": "none", "do": []},
        "growth": [],
        "no_insight": True,
    }

    with open(CARDS, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(cards, f, ensure_ascii=False, indent=1)
    with open(HEROES, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(heroes, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("Наёмник: пассивка убрана, добавлена карта «Натиск»")


if __name__ == "__main__":
    main()
