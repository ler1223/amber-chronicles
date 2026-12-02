"""Охотница: пассивки убраны, их идеи стали картами-улучшениями.

Четыре прежних стиля (дальность, метка, колчан, цепочка) теперь Силы,
которые нужно найти и сыграть. У героини одна база: метка добычи, дистанция
и добивание. Запуск: python tools/descent_hunter_upgrades.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = os.path.join(ROOT, "data", "deck", "cards.json")
HEROES = os.path.join(ROOT, "data", "deck", "heroes.json")

UPGRADES = {
    "h_up_range": {
        "name": "Дальний выстрел", "art": "item_bow", "ill": ["ferryman", 0.47, 0.47, 0.5],
        "tags": ["Выстрел"], "mod": "hunter_range", "vfx": "focus",
    },
    "h_up_mark": {
        "name": "Метка добычи", "art": "gift_prey", "ill": ["magpie_nest", 0.5, 0.5, 0.5],
        "tags": ["Метка"], "mod": "hunter_mark", "vfx": "hunter_mark",
    },
    "h_up_quiver": {
        "name": "Колчан", "art": "arrow_piercing", "ill": ["smith_cart", 0.53, 0.53, 0.5],
        "tags": ["Создание", "Выстрел"], "mod": "hunter_quiver", "vfx": "fletching",
    },
    "h_up_chain": {
        "name": "Цепная реакция", "art": "gift_prey", "ill": ["plague_village", 0.53, 0.49, 0.7],
        "tags": ["Цепочка", "Комбо"], "mod": "hunter_chain", "vfx": "barrage",
    },
}


def main():
    with open(CARDS, encoding="utf-8") as f:
        cards = json.load(f)
    with open(HEROES, encoding="utf-8") as f:
        heroes = json.load(f)

    heroes["_doc"] = ("Герои «Спуска» (docs/descent.md). У каждого своя механика, без общего шаблона: "
                      "Наёмник — Разгон; Охотница — метка и добивание, стиль задают карты-улучшения; "
                      "Пиромантка — жар вместо энергии, карты с уровнями за 1–3 жара; Волхв — статуи и свитки; "
                      "Эльф — феи, растения, звери и прививки.")
    hero = heroes["heroes"]["hunter"]
    for key in ("passives", "starter_by_variant", "rewards_by_variant", "reward_guarantee"):
        hero.pop(key, None)
    hero["about"] = "Дальний бой: метит добычу, держит дистанцию и добивает."
    hero["rule"] = ("Пассивок нет. Стиль задают карты-улучшения: дальний выстрел, метка, "
                    "колчан или цепочка.")
    starter = list(hero.get("starter") or [])
    if "h_marking" not in starter:
        starter.append("h_marking")
    hero["starter"] = starter
    rewards = list(hero.get("rewards") or [])
    for cid in UPGRADES:
        if cid not in rewards:
            rewards.insert(0, cid)
    hero["rewards"] = rewards

    defs = cards["cards"]
    for cid, spec in UPGRADES.items():
        defs[cid] = {
            "name": spec["name"],
            "type": "power",
            "cost": 2,
            "rarity": 2,
            "category": "hero",
            "art": spec["art"],
            "ill": spec["ill"],
            "tags": spec["tags"],
            "main": {
                "target": "self",
                "do": [],
                "power": {"mod": spec["mod"]},
                "vfx": spec["vfx"],
            },
            "alt": {"target": "none", "do": []},
            "growth": [],
            "no_insight": True,
        }

    with open(CARDS, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(cards, f, ensure_ascii=False, indent=1)
    with open(HEROES, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(heroes, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("Охотница: пассивки убраны, добавлены карты-улучшения")


if __name__ == "__main__":
    main()
