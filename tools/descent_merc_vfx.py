"""Наёмник: закрыть пустые стадии готовыми эффектами.

Если у карты уже есть vfx — он копируется во все её ветки.
Если нет — эффект выбирается по роли: удар, щит, кровь, молот, разгон,
стойка, клич. Запуск: python tools/descent_merc_vfx.py --dry
"""
import argparse
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = os.path.join(ROOT, "data", "deck", "cards.json")
VFX = os.path.join(ROOT, "data", "vfx.json")


def effect_for(cid, card, main):
    text = (cid + " " + card.get("name", "")).lower()
    typ = card.get("type")
    target = (main or {}).get("target")
    if typ == "attack":
        if "blood" in text or "кров" in text:
            return "blood_strike"
        if any(word in text for word in ("hammer", "quake", "kegel", "pin", "crush", "разлом", "молот", "кегель", "прижать")):
            return "ram_collapse"
        if any(word in text for word in ("shield", "shelter", "counter", "riposte", "щит", "укрыт", "контр")):
            return "shield_bash"
        if target in ("area", "self") and any(word in text for word in ("sweep", "storm", "overpower", "пересил", "вихр")):
            return "whirlwind"
        if target in ("reach", "cell_step", "cell_dash") or any(word in text for word in ("rush", "charge", "разбег", "рыв")):
            return "charge"
        return "power_strike"
    if typ == "power":
        if any(word in text for word in ("rage", "frenzy", "blood", "ярост", "кров")):
            return "undying_rage"
        if any(word in text for word in ("battle", "plan", "rally", "leader", "war", "cry", "план", "клич", "строй")):
            return "war_song"
        return "taunt"
    if any(word in text for word in ("frost", "ice", "мороз", "лед")):
        return "e_avalanche" if target == "area" else "e_frost_ward"
    if any(word in text for word in ("stance", "guard", "brace", "wall", "rampart", "receive", "stand",
                                     "стойк", "оборон", "уперет", "вал", "принять")):
        return "shield_wall"
    if any(word in text for word in ("rally", "plan", "battle", "trophy", "клич", "план", "трофей")):
        return "war_song"
    if any(word in text for word in ("charge", "rush", "натиск", "разбег")):
        return "charge"
    return "guard_ally"


def nodes(card):
    yield card.get("main")
    for level in card.get("levels") or []:
        yield level.get("main")
    for tier in card.get("growth") or []:
        for option in tier.get("options") or []:
            yield option.get("main")
            for level in option.get("levels") or []:
                yield level.get("main")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()

    data = json.load(open(CARDS, encoding="utf-8"))
    recipes = json.load(open(VFX, encoding="utf-8"))["skills"]
    changed = []
    for cid, card in data["cards"].items():
        if not cid.startswith("m_"):
            continue
        base = (card.get("main") or {}).get("vfx")
        fallback = base or effect_for(cid, card, card.get("main"))
        assert fallback in recipes, (cid, fallback)
        added = 0
        for main in nodes(card):
            if main and not main.get("vfx"):
                main["vfx"] = fallback
                added += 1
        if added:
            changed.append((cid, card.get("name"), fallback, added))
    if args.dry:
        for row in changed:
            print(*row)
    print(f"Карт обновлено: {len(changed)}, стадий: {sum(r[3] for r in changed)}")
    if args.dry:
        return
    with open(CARDS, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
