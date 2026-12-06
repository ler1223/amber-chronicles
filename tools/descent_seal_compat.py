"""Аудит совместимости печатей с картами «Спуска».

Первый проход: правила по флагам карты, отчёт docs/descent_seal_compat.md.
Игровые данные не меняет. Запуск: python tools/descent_seal_compat.py
"""
import os
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from deck import model as M

OUT = os.path.join(ROOT, "docs", "descent_seal_compat.md")

DAMAGE_OPS = {"damage", "damage_nearest", "damage_rooted", "body_slam", "execute_below",
              "aoe_adjacent", "aoe_radius", "aoe_target", "splash", "ricochet", "detonate"}
BLOCK_OPS = {"block", "block_double", "fort", "next_block"}
DEBUFF_OPS = {"vulnerable", "weak", "weak_nearest", "burn", "burn_all", "mark", "fracture",
              "poison", "bleed", "stun", "root", "sleep_weak", "trap"}
SUMMON_OPS = {"fae", "fae_ring", "beast", "plant"}
DRAW_OPS = {"draw", "next_draw"}
ENEMY_TARGETS = {"enemy", "reach", "area"}

SEALS = [
    ("draw", "Добор", "простая"),
    ("vulnerable", "Уязвимость", "простая"),
    ("block", "Защита", "простая"),
    ("push", "Толчок", "простая"),
    ("burn3", "Горение 3", "простая"),
    ("mark3", "Метка 3", "простая"),
    ("first_light", "Первый свет", "условная"),
    ("wounded", "По раненому", "условная"),
    ("echo", "Эхо", "условная"),
    ("tlet", "Тлеющий", "условная"),
    ("sacrifice", "Жертва", "условная"),
    ("echo_exhaust", "Отголосок", "условная"),
    ("clone", "Двойник", "особая"),
    ("brand", "Клеймо", "особая"),
    ("tide", "Прилив", "особая"),
]
SEAL_NAME = {sid: name for sid, name, _ in SEALS}


def iter_dicts(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from iter_dicts(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from iter_dicts(value)


def walk_ops(obj, ops, targets):
    for item in iter_dicts(obj):
        op = item.get("op")
        if isinstance(op, str):
            ops.add(op)
        target = item.get("target")
        if isinstance(target, str):
            targets.add(target)


def card_uses(d):
    """Все варианты основного применения: база, уровни жары, ветки прозрений."""
    uses = []
    if isinstance(d.get("main"), dict):
        uses.append(d["main"])
    for level in d.get("levels") or []:
        if isinstance(level, dict) and isinstance(level.get("main"), dict):
            uses.append(level["main"])
    for growth in d.get("growth") or []:
        if not isinstance(growth, dict):
            continue
        for option in growth.get("options") or []:
            if not isinstance(option, dict):
                continue
            if isinstance(option.get("main"), dict):
                uses.append(option["main"])
            for level in option.get("levels") or []:
                if isinstance(level, dict) and isinstance(level.get("main"), dict):
                    uses.append(level["main"])
    echo = d.get("echo") or {}
    if isinstance(echo, dict) and isinstance(echo.get("do"), list):
        uses.append({"target": "enemy", "do": echo["do"]})
    return uses


def use_caps(use):
    ops, targets = set(), set()
    walk_ops(use, ops, targets)
    target = use.get("target") if isinstance(use, dict) else None
    enemy_ops = DAMAGE_OPS | DEBUFF_OPS | {"pull", "push", "all_foes", "aoe_adjacent",
                                           "aoe_radius", "damage_nearest"}
    enemy = (target in ENEMY_TARGETS or bool(targets & ENEMY_TARGETS)
             or bool(ops & enemy_ops))
    aoe = (target == "area" or "area" in targets
           or bool(ops & {"aoe_adjacent", "aoe_radius", "all_foes", "splash"}))
    single = target == "enemy" and not aoe and "reach" not in targets
    numeric = any(
        item.get("op") in {"damage", "block", "heal"}
        and ((isinstance(item.get("n"), (int, float)) and item["n"] > 0) or item.get("per"))
        for item in iter_dicts(use)
    )
    return {
        "enemy": enemy,
        "aoe": aoe,
        "single": single,
        "damage": bool(ops & DAMAGE_OPS),
        "block": bool(ops & BLOCK_OPS),
        "draw": bool(ops & DRAW_OPS),
        "summon": bool(ops & SUMMON_OPS) or target in {"plant", "plant_ally"}
                  or bool(targets & {"plant", "plant_ally"}),
        "numeric": numeric,
    }


def card_info(cid, d):
    uses = card_uses(d)
    variants = [use_caps(use) for use in uses]
    tags = set()
    try:
        tags = set(M.card_tag_ids(d))
    except Exception:
        pass
    cost = d.get("cost", 0)
    if not isinstance(cost, (int, float)):
        cost = 0
    is_power = d.get("type") == "power" or any(
        isinstance(use, dict) and use.get("power") for use in uses)
    is_token = d.get("category") == "token" or cid.startswith("t_") or bool(d.get("token"))
    is_scroll = bool(d.get("meaning")) or cid.startswith("sc_") or any(
        isinstance(use, dict) and use.get("target") == "statue" for use in uses)
    base = variants[0] if variants else {
        "enemy": False, "aoe": False, "single": False, "damage": False,
        "block": False, "draw": False, "summon": False, "numeric": False,
    }
    info = {
        "id": cid,
        "name": d.get("name", cid),
        "type": d.get("type", ""),
        "cost": cost,
        "tags": tags,
        "is_power": is_power,
        "is_token": is_token,
        "is_scroll": is_scroll,
        "is_summon": base["summon"],
        "enemy": base["enemy"],
        "aoe": base["aoe"],
        "single": base["single"],
        "damage": base["damage"],
        "block": base["block"],
        "draw": base["draw"],
        "numeric": base["numeric"],
        "can_insight": bool(d.get("growth")) and not d.get("no_insight"),
        "variants": variants,
        "targets": sorted({t for use in uses for t in _targets(use)}),
        "uses": uses,
    }
    info["seal_eligible"] = info["can_insight"] and not info["is_token"]
    return info


def _targets(use):
    out = set()
    for item in iter_dicts(use):
        target = item.get("target")
        if isinstance(target, str):
            out.add(target)
    return out


def compatible(seal_id, info):
    if info["is_token"]:
        return False
    if seal_id == "draw":
        return True
    if seal_id == "block":
        return True
    if seal_id == "sacrifice":
        return info["cost"] > 0
    if seal_id == "tide":
        return True
    if info["is_power"]:
        return False
    if info["is_summon"] or info["is_scroll"]:
        return False
    if seal_id == "vulnerable":
        return info["enemy"]
    if seal_id == "push":
        return info["enemy"]
    if seal_id == "burn3":
        return info["enemy"]
    if seal_id == "mark3":
        return info["enemy"]
    if seal_id == "first_light":
        return info["numeric"]
    if seal_id == "wounded":
        return info["damage"]
    if seal_id == "echo":
        return info["enemy"] and info["single"] and bool(info["tags"])
    if seal_id == "tlet":
        return info["enemy"]
    if seal_id == "echo_exhaust":
        return True
    if seal_id == "clone":
        return True
    if seal_id == "brand":
        return info["damage"] and info["enemy"]
    return False


def compatible_list(info):
    return [sid for sid, _, _ in SEALS if compatible(sid, info)]


def variant_sets(info):
    """Наборы печатей по каждому варианту карты — для поиска неоднородностей."""
    out = []
    for variant in info["variants"]:
        merged = dict(info)
        merged.update(variant)
        out.append(tuple(sid for sid, _, _ in SEALS if compatible(sid, merged)))
    return out


def group_of(cid, d):
    if cid.startswith("m_"):
        return "Наёмник"
    if cid.startswith("h_"):
        return "Охотница"
    if cid.startswith("p_"):
        return "Пиромантка"
    if cid.startswith("sc_"):
        return "Волхв"
    if cid.startswith("e_"):
        return "Эльф"
    if d.get("category") == "neutral":
        return "Нейтральные"
    if d.get("category") == "basic":
        return "Базовые"
    if d.get("category") == "token" or cid.startswith("t_"):
        return "Токены"
    return "Другие"


def flags_of(info):
    flags = []
    if info["is_power"]:
        flags.append("сила")
    if info["aoe"]:
        flags.append("AoE")
    if info["is_summon"]:
        flags.append("призыв")
    if info["is_scroll"]:
        flags.append("свиток")
    if info["is_token"]:
        flags.append("токен")
    if not info["can_insight"] and not info["is_token"]:
        flags.append("без прозрений")
    if info["cost"] == 0:
        flags.append("0-cost")
    if len(set(variant_sets(info))) > 1:
        flags.append("варианты")
    return flags


def main():
    data = M.load()["cards"]["cards"]
    cards = []
    for cid, d in data.items():
        info = card_info(cid, d)
        info["group"] = group_of(cid, d)
        info["seals"] = compatible_list(info)
        info["flags"] = flags_of(info)
        cards.append(info)

    groups = defaultdict(list)
    for card in cards:
        groups[card["group"]].append(card)
    order = ["Наёмник", "Охотница", "Пиромантка", "Волхв", "Эльф", "Нейтральные", "Базовые", "Токены", "Другие"]
    groups = {name: sorted(groups.get(name, []), key=lambda c: c["name"]) for name in order if groups.get(name)}

    counts = Counter()
    for card in cards:
        counts["всего"] += 1
        if card["is_power"]:
            counts["силы"] += 1
        if card["is_summon"]:
            counts["призывы"] += 1
        if card["is_scroll"]:
            counts["свитки"] += 1
        if card["is_token"]:
            counts["токены"] += 1
        if card["aoe"]:
            counts["AoE"] += 1
        if card["cost"] == 0:
            counts["0-cost"] += 1
        if not card["can_insight"] and not card["is_token"]:
            counts["без прозрений"] += 1
        if not card["seal_eligible"]:
            counts["печать недоступна"] += 1
        if card["seal_eligible"] and not card["seals"]:
            counts["без печатей"] += 1
        if card["seal_eligible"] and 0 < len(card["seals"]) < 3:
            counts["меньше 3 печатей"] += 1
        if "варианты" in card["flags"]:
            counts["разные варианты"] += 1

    no_seals = [c for c in cards if c["seal_eligible"] and not c["seals"]]
    no_insight = [c for c in cards if not c["can_insight"] and not c["is_token"]]
    few_seals = [c for c in cards if c["seal_eligible"] and 0 < len(c["seals"]) < 3]
    inconsistent = [c for c in cards if "варианты" in c["flags"]]
    aoe_debuff = [c for c in cards if c["aoe"] and "burn3" in c["seals"]]
    zero_draw = [c for c in cards if c["cost"] == 0 and "draw" in c["seals"]]
    power_tide = [c for c in cards if c["is_power"] and "tide" in c["seals"]]

    lines = []
    lines.append("# Совместимость печатей с картами «Спуска»")
    lines.append("")
    lines.append("Первый проход аудита. Правила — по флагам карты, без изменения игровых данных.")
    lines.append("")
    lines.append("## Правила")
    lines.append("")
    lines.append("- **Простые:** добор 1, уязвимость 1, защита 2, толчок 1, горение 3, метка 3.")
    lines.append("- **Условные:** первый свет, по раненому, эхо, тлеющий, жертва, отголосок.")
    lines.append("- **Особые:** двойник, клеймо, прилив.")
    lines.append("- Печать ставится только на карту с уже выбранным прозрением (tier ≥ 1).")
    lines.append("- Карты без веток прозрения и токены печать не получают.")
    lines.append("- Target-печати не предлагаются силам, self-картам, призывам и свиткам.")
    lines.append("- «Первый свет» — только картам с числовым эффектом; «Жертва» — только при цене > 0.")
    lines.append("- «Эхо» — только одиночная цель-враг с тегом, не AoE.")
    lines.append("- «Отголосок» и «Двойник» — не на силы.")
    lines.append("- AoE: простые дебаффы накладываются на всех задетых врагов; горение 2 и метка 2 вместо 3.")
    lines.append("")
    lines.append("## Сводка")
    lines.append("")
    for key in ("всего", "силы", "призывы", "свитки", "токены", "AoE", "0-cost",
                "без прозрений", "печать недоступна", "без печатей",
                "меньше 3 печатей", "разные варианты"):
        lines.append(f"- {key}: **{counts[key]}**")
    lines.append("")
    lines.append("## Требуют ручного просмотра")
    lines.append("")
    lines.append("### Карты, которые не могут получить печать")
    if no_insight:
        lines.append("**Без прозрений:**")
        for card in no_insight:
            lines.append(f"- `{card['id']}` — {card['name']} ({card['type']}, {', '.join(card['flags'])})")
    if no_seals:
        lines.append("**Совместимых печатей нет:**")
        for card in no_seals:
            lines.append(f"- `{card['id']}` — {card['name']} ({card['type']}, {', '.join(card['flags'])})")
    if not no_insight and not no_seals:
        lines.append("Нет.")
    lines.append("")
    lines.append("### Меньше трёх печатей")
    if few_seals:
        for card in few_seals:
            lines.append(f"- `{card['id']}` — {card['name']}: {', '.join(SEAL_NAME[s] for s in card['seals'])}")
    else:
        lines.append("Нет.")
    lines.append("")
    lines.append("### Разные наборы по вариантам карты")
    if inconsistent:
        for card in inconsistent:
            lines.append(f"- `{card['id']}` — {card['name']} ({', '.join(card['flags'])})")
    else:
        lines.append("Нет.")
    lines.append("")
    lines.append("### Горячие комбо")
    lines.append("")
    if aoe_debuff:
        lines.append("**AoE + дебафф-печати (горение 2, метка 2):**")
        for card in aoe_debuff[:40]:
            lines.append(f"- `{card['id']}` — {card['name']}")
        if len(aoe_debuff) > 40:
            lines.append(f"- …и ещё {len(aoe_debuff) - 40}")
        lines.append("")
    if zero_draw:
        lines.append("**0-cost + добор:**")
        for card in zero_draw[:20]:
            lines.append(f"- `{card['id']}` — {card['name']}")
        lines.append("")
    if power_tide:
        lines.append("**Силы + Прилив:**")
        for card in power_tide[:20]:
            lines.append(f"- `{card['id']}` — {card['name']}")
        lines.append("")
    lines.append("## Карты по героям")
    lines.append("")
    for group, items in groups.items():
        lines.append(f"### {group}")
        lines.append("")
        lines.append("| ID | Карта | Тип | Цена | Цели | Флаги | Совместимые печати |")
        lines.append("|---|---|---|---|---|---|---|")
        for card in items:
            if not card["can_insight"]:
                seals = "— (нет прозрений)"
            else:
                seals = ", ".join(SEAL_NAME[s] for s in card["seals"]) or "—"
            targets = ", ".join(card["targets"]) or "—"
            flags = ", ".join(card["flags"]) or "—"
            lines.append(f"| `{card['id']}` | {card['name']} | {card['type']} | {card['cost']} | {targets} | {flags} | {seals} |")
        lines.append("")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"cards: {counts['всего']}")
    print(f"no insight: {counts['без прозрений']}")
    print(f"seal unavailable: {counts['печать недоступна']}")
    print(f"no seals: {counts['без печатей']}")
    print(f"few seals: {counts['меньше 3 печатей']}")
    print(f"inconsistent: {counts['разные варианты']}")
    print(f"aoe debuff: {len(aoe_debuff)}")
    print(f"report: {OUT}")


if __name__ == "__main__":
    main()
