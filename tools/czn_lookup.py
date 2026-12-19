# -*- coding: utf-8 -*-
"""Поиск по справочнику CZN: карты, эффекты, персонажи.

Данные:
  data/czn/cards.json       — 979 строк каталога (базовые карты + эпифании);
  data/czn/effects.json     — 158 эффектов/тегов/уникальных механик с RU-пояснениями;
  data/czn/characters.json  — 38 бойцов: класс, атрибут, суть механики.

Примеры:
  python tools/czn_lookup.py
  python tools/czn_lookup.py --chars
  python tools/czn_lookup.py --char Tressa
  python tools/czn_lookup.py --char Tressa --all
  python tools/czn_lookup.py --trait Quietus
  python tools/czn_lookup.py --search "Agony"
  python tools/czn_lookup.py --effects "Ravage"
  python tools/czn_lookup.py --free
  python tools/czn_lookup.py --adapted
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data", "czn")


def _load(filename, key=None):
    with open(os.path.join(DATA_DIR, filename), encoding="utf-8") as f:
        data = json.load(f)
    return data[key] if key else data


def load_cards():
    return _load("cards.json", "cards")


def load_effects():
    return _load("effects.json", "effects")


def load_combatants():
    return _load("characters.json", "combatants")


def combatant_map():
    return {c["name"]: c for c in load_combatants()}


def traits(card):
    return [t.strip() for t in str(card.get("traits") or "").replace("\u200b", "").split(",") if t.strip()]


def _cost_label(c):
    unit = "EP" if c["slot"] in ("Ego Skill", "Partners") else "AP"
    return f"{c['cost']} {unit}"


def is_adapted(card):
    return bool(card.get("adapted_as"))


def find_character(name, cards=None):
    """Найти персонажа/партнёра без учёта регистра. Возвращает имя из каталога или None."""
    cards = cards if cards is not None else load_cards()
    names = {c["character"] for c in cards}
    low = name.strip().lower()
    for n in names:
        if n.lower() == low:
            return n
    return None


def search_cards(query="", character=None, trait=None, base_only=False, include_epiphanies=True, free_only=False):
    cards = load_cards()
    q = (query or "").strip().lower()
    t = (trait or "").strip().lower()
    ch = find_character(character, cards) if character else None
    if character and not ch:
        return []
    out = []
    for c in cards:
        if c.get("variant") != "Base":
            if base_only or not include_epiphanies:
                continue
        if ch and c["character"] != ch:
            continue
        if free_only and is_adapted(c):
            continue
        if t and t not in [x.lower() for x in traits(c)]:
            continue
        if q:
            hay = " ".join(str(c.get(k, "")) for k in ("character", "name", "effect", "traits", "slot", "type")).lower()
            if q not in hay:
                continue
        out.append(c)
    return out


def search_effects(query=""):
    effects = load_effects()
    q = (query or "").strip().lower()
    if not q:
        return effects
    return [e for e in effects if q in " ".join(str(e.get(k, "")) for k in ("name", "ru", "text", "owner", "type")).lower()]


def _card_line(c, prefix=""):
    tr = ", ".join(traits(c))
    tr = f" [{tr}]" if tr else ""
    ad = f" -> {', '.join(c['adapted_as'])}" if is_adapted(c) else ""
    return f"{prefix}{c['name']} · {_cost_label(c)} · {c['type']} · {c['rarity']}{tr}{ad}\n{prefix}   {c['effect']}"


def _print_summary():
    cards = load_cards()
    effects = load_effects()
    chars = load_combatants()
    base = [c for c in cards if c["variant"] == "Base"]
    epi = [c for c in cards if c["variant"] != "Base"]
    partners = {c["character"] for c in base if c["slot"] == "Partners"}
    print(f"Каталог CZN: {len(cards)} строк = {len(base)} базовых карт + {len(epi)} эпифаний.")
    print(f"Бойцов: {len(chars)}, партнёров с картами: {len(partners)}, эффектов/тегов: {len(effects)}.")
    print(f"Отмечено adapted_as (перенесено в «Спуск»): {sum(1 for c in cards if is_adapted(c))} строк.")
    print()
    print("Примеры:")
    print("  python tools/czn_lookup.py --chars")
    print("  python tools/czn_lookup.py --char Tressa [--all]")
    print("  python tools/czn_lookup.py --trait Quietus [--all]")
    print("  python tools/czn_lookup.py --search \"Agony\"")
    print("  python tools/czn_lookup.py --effects \"Ravage\"")
    print("  python tools/czn_lookup.py --free [--char Tressa]")
    print("  python tools/czn_lookup.py --adapted")


def _print_chars():
    for c in sorted(load_combatants(), key=lambda x: x["name"]):
        uniq = f" | {', '.join(c.get('uniques') or [])}" if c.get("uniques") else ""
        print(f"{c['name']} — {c['class']}/{c['attribute']}{uniq}")
        print(f"   {c['mechanics']}")


def _print_char(name, show_all=False):
    cards = load_cards()
    actual = find_character(name, cards)
    if not actual:
        print(f"Не найден персонаж: {name}")
        return
    info = combatant_map().get(actual)
    if info:
        print(f"=== {actual} — {info['class']}/{info['attribute']} ===")
        print(info["mechanics"])
        if info.get("uniques"):
            print("Ключевые термины:", ", ".join(info["uniques"]))
    else:
        print(f"=== {actual} — партнёр (Ego Skill) ===")
    mine = [c for c in cards if c["character"] == actual]
    base = [c for c in mine if c["variant"] == "Base"]
    for slot in ("Basic Card", "Signature Cards", "Ego Skill", "Partners"):
        rows = [c for c in base if c["slot"] == slot]
        if not rows:
            continue
        print(f"\n-- {slot} --")
        for c in rows:
            print(_card_line(c))
            variants = [v for v in mine if v["variant"] != "Base" and v["name"] == c["name"]]
            if variants and not show_all:
                print(f"   эпифании: {len(variants)} (показать: --all)")
            if show_all:
                for v in sorted(variants, key=lambda x: int(x["variant"].split()[-1])):
                    print(_card_line(v, prefix="   "))
    extra = [c for c in mine if c["variant"] != "Base" and c["name"] not in {b["name"] for b in base}]
    if show_all and extra:
        print("\n-- Прочие строки с тем же именем источника --")
        for c in extra:
            print(_card_line(c))


def _print_trait(tag, show_all=False):
    rows = search_cards(trait=tag)
    if not rows:
        print(f"Тег «{tag}» не найден. Доступные: см. data/czn/cards.json / docs/czn_mechanics.md")
        return
    base = [c for c in rows if c["variant"] == "Base"]
    show = rows if show_all else (base or rows)
    print(f"Тег {tag}: {len(rows)} строк ({len(base)} базовых). Показано {len(show)}; --all — все эпифании.")
    for c in show:
        v = "" if c["variant"] == "Base" else f" · {c['variant']}"
        tr = ", ".join(traits(c))
        ad = f" -> {', '.join(c['adapted_as'])}" if is_adapted(c) else ""
        print(f"{c['character']} — {c['name']}{v} · {_cost_label(c)} · {c['type']} · {c['rarity']}"
              f"{' [' + tr + ']' if tr else ''}{ad}\n   {c['effect']}")


def _print_search(query, limit=60):
    rows = search_cards(query=query)
    rows.sort(key=lambda c: (c["variant"] != "Base", c["character"], c["name"]))
    print(f"Карты по запросу «{query}»: {len(rows)}")
    for c in rows[:limit]:
        v = "" if c["variant"] == "Base" else f" [{c['variant']}]"
        print(f"- {c['character']} — {c['name']}{v} ({c['slot']}, {_cost_label(c)}): {c['effect']}")
    if len(rows) > limit:
        print(f"  ... ещё {len(rows) - limit}; уточните запрос.")
    eff = search_effects(query)
    print(f"\nЭффекты по запросу «{query}»: {len(eff)}")
    for e in eff[:30]:
        owner = f" ({e['owner']})" if e.get("owner") else ""
        print(f"- {e['name']} [{e['type']}]{owner}: {e['ru']}")
    if len(eff) > 30:
        print(f"  ... ещё {len(eff) - 30}; уточните запрос.")


def _print_effects(query=""):
    eff = search_effects(query)
    print(f"Эффекты/теги CZN: {len(eff)}" + (f" по запросу «{query}»" if query else ""))
    for e in eff:
        owner = f" · {e['owner']}" if e.get("owner") else ""
        print(f"\n{e['name']} [{e['type']}, {e['group']}{owner}]\n   {e['ru']}\n   EN: {e['text']}")


def _print_free(character=None):
    rows = search_cards(character=character, free_only=True)
    base = [c for c in rows if c["variant"] == "Base"]
    scope = f" персонажа {character}" if character else ""
    print(f"Не перенесённые базовые карты{scope}: {len(base)}")
    for c in base:
        print(f"- {c['character']} — {c['name']} ({c['slot']}, {_cost_label(c)}, {c['type']}): {c['effect']}")


def _print_adapted():
    cards = load_cards()
    rows = [c for c in cards if is_adapted(c)]
    print(f"Строк каталога с adapted_as: {len(rows)}")
    for c in rows:
        print(f"- {c['character']} — {c['name']} ({c['variant']}) -> {', '.join(c['adapted_as'])}")


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Справочник CZN: карты, механики, персонажи")
    ap.add_argument("--char", help="показать персонажа и его карты")
    ap.add_argument("--all", action="store_true", help="показать все эпифании/все строки")
    ap.add_argument("--chars", action="store_true", help="список бойцов с механиками")
    ap.add_argument("--trait", help="карты с указанным тегом (traits)")
    ap.add_argument("--search", help="поиск по картам и эффектам")
    ap.add_argument("--effects", nargs="?", const="", default=None, help="словарь эффектов (можно указать слово)")
    ap.add_argument("--free", action="store_true", help="базовые карты без adapted_as (ещё не перенесены)")
    ap.add_argument("--adapted", action="store_true", help="что уже перенесено в «Спуск»")
    a = ap.parse_args(argv)

    if a.free:
        _print_free(a.char)
    elif a.chars:
        _print_chars()
    elif a.char:
        _print_char(a.char, a.all)
    elif a.trait:
        _print_trait(a.trait, a.all)
    elif a.search:
        _print_search(a.search)
    elif a.effects is not None:
        _print_effects(a.effects)
    elif a.adapted:
        _print_adapted()
    else:
        _print_summary()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
