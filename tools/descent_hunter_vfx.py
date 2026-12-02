"""Охотница: закрыть пустые стадии готовыми эффектами.

Если у карты уже есть vfx — он копируется во все её ветки и уровни.
Если нет — эффект выбирается по роли: выстрел, залп, капкан, яд, лечение,
колчан, уклонение, метка, Сила. Запуск: python tools/descent_hunter_vfx.py --dry
"""
import argparse
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = os.path.join(ROOT, "data", "deck", "cards.json")
VFX = os.path.join(ROOT, "data", "vfx.json")


def effect_for(cid, card, main):
    """Готовый эффект по роли карты."""
    text = (cid + " " + card.get("name", "")).lower()
    typ = card.get("type")
    target = (main or {}).get("target")
    if typ == "attack":
        if "blood" in text or "кров" in text:
            return "blood_strike"
        if target == "area":
            return "rain_of_arrows"
        if any(word in text for word in ("execute", "finish", "final", "lethal", "dead", "казн", "добить", "смерт", "финал")):
            return "headshot"
        return "aimed_shot"
    if typ == "power":
        return "hunting_horn" if ("hunt" in text or "азарт" in text or "big_game" in text) else "focus"
    if any(word in text for word in ("poison", "toxic", "ядов", "токс")):
        return "poison_cloud"
    if any(word in text for word in ("herb", "heal", "трав", "леч")):
        return "healing_potion"
    if any(word in text for word in ("trap", "snare", "net", "pit", "капкан", "сет", "яма", "облав")):
        if "wolf" in text or "яма" in text:
            return "wolf_pit"
        if "spike" in text or "шип" in text:
            return "spike_trap"
        if "net" in text or "сет" in text or "snare" in text:
            return "net"
        return "bear_trap"
    if any(word in text for word in ("quiver", "arrow", "колчан", "стрел", "fletch")):
        return "fletching"
    if any(word in text for word in ("dodge", "vanish", "shadow", "stealth", "уклон", "тень", "заросл", "след")):
        return "vanish"
    if any(word in text for word in ("mark", "метк", "hunt", "гон")):
        return "hunter_mark"
    return "focus"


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
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    data = json.load(open(CARDS, encoding="utf-8"))
    recipes = json.load(open(VFX, encoding="utf-8"))["skills"]
    changed = []
    for cid, card in data["cards"].items():
        if not cid.startswith("h_"):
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
            if args.limit and len(changed) >= args.limit:
                break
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
