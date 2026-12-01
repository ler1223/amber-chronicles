"""Анимации атак Пиромантки: добираем vfx там, где карта бьёт, но эффект не задан.

Используются только готовые эффекты игры (data/vfx.json + data/skills.json):
снаряды и взрывы Expedition, огненные вспышки Пиромантки.
Запуск: python tools/descent_pyro_vfx.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "deck", "cards.json")

VFX = {
    "p_blaze": "flashover",                # Пожар: волна огня по всем врагам
    "p_stride": "flashover",               # Огненный шаг: ожог соседних клеток
    "p_czn_soulfire": "e_fireball",        # Танец души: огненный снаряд
    "p_czn_black_hole": "e_gravity",       # Чёрная дыра: притяжение бездны
    "p_czn_rising_dragon": "e_flame_breath",   # Восходящий дракон: огненное дыхание
    "p_czn_call_response": "fan_flames",   # Зов и ответ: ответная вспышка пламени
    "p_czn_encore": "e_fireball",          # На бис: повторный огненный снаряд
    "p_sun": "_sun_core",                  # Солнечное ядро: пиксельное солнце в центре площади
}

FORCE = {"p_sun"}                          # уже стоявший meteor — это канал ульты, а не каст карты

OFFENSIVE = {"damage", "body_slam", "burn", "ignite", "detonate", "burn_all",
             "chain", "splash", "aoe_adjacent", "aoe_radius", "all_foes",
             "damage_nearest", "damage_rooted", "garden_aoe", "kill_echo",
             "spirit_ignite"}


def offensive(x):
    if isinstance(x, dict):
        if x.get("op") in OFFENSIVE:
            return True
        return any(offensive(v) for v in x.values())
    if isinstance(x, list):
        return any(offensive(v) for v in x)
    return False


def fix(main, vfx, force=False):
    if main and (force or (offensive(main) and not main.get("vfx"))):
        main["vfx"] = vfx


def fix_card(card, vfx, force=False):
    if not vfx:
        return
    fix(card.get("main"), vfx, force)
    for level in card.get("levels") or []:
        fix(level.get("main"), vfx, force)
    for tier in card.get("growth") or []:
        for option in tier.get("options") or []:
            fix(option.get("main"), vfx, force)
            for level in option.get("levels") or []:
                fix(level.get("main"), vfx, force)


def main():
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    changed = 0
    for cid, vfx in VFX.items():
        card = data["cards"].get(cid)
        if not card:
            continue
        before = json.dumps(card, ensure_ascii=False, sort_keys=True)
        fix_card(card, vfx, force=cid in FORCE)
        after = json.dumps(card, ensure_ascii=False, sort_keys=True)
        if after != before:
            changed += 1
    with open(PATH, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Обновлены анимации: {changed} карт")


if __name__ == "__main__":
    main()
