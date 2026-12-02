"""Анимации Пиромантки: один образ на способность, одинаковый на всех уровнях.

Огненная стрела остаётся стрелой, копьё — копьём, плеть — плетью; на уровнях
меняются цифры и масштаб удара, но не сама природа эффекта.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = os.path.join(ROOT, "data", "deck", "cards.json")

CANON = {
    "p_bolt": "_fire_arrow",
    "p_fireball": "fireball",
    "p_lance": "_fire_lance",
    "p_whip": "_fire_whip",
    "p_wall": "flame_wall",
    "p_ward": "powder_plate",
    "p_flash": "flashover",
    "p_stride": "blink",
    "p_ashstep": "blink",
    "p_ember": "cinder_field",
    "p_chain": "chain_lightning",
    "p_fire_rain": "e_meteor",
    "p_meteor": "e_meteor",
    "p_sun": "_sun_core",
    "p_grenade": "grenade",
    "p_keg": "powder_keg",
    "p_geyser": "geyser",
    "p_oil": "oil_flask",
    "p_smoke": "ash_veil",
    "p_breath": "phoenix",
    "p_sacrifice": "flashpoint",
    "p_flame_armor": "powder_plate",
    "p_burnout": "flashover",
    "p_blaze": "flashover",
    "p_barrier": "flame_wall",
    "p_cool": "frost_guard",
    "p_stoke": "fan_flames",
    "p_phoenix": "phoenix",
    "p_ash_eater": "phoenix",
    "p_spark_forge": "flame_wall",
    "p_heart": "phoenix",
    "p_living_embers": "e_raise",
    "p_spirit_circle": "e_raise",
    "p_furnace_draft": "e_lash",
    "p_stoke_embers": "ash_veil",
    "p_ash_cover": "ash_veil",
    "p_forge_patience": "powder_plate",
    "p_kindle": "e_fireball",
    "p_sparks": "fuse",
    "p_czn_soulfire": "e_fireball",
    "p_czn_black_hole": "e_gravity",
    "p_czn_rising_dragon": "e_flame_breath",
    "p_czn_call_response": "fan_flames",
    "p_czn_encore": "e_fireball",
    "p_czn_brand": "e_meteor",
    "p_czn_echo_abyss": "geyser",
    "p_czn_soliloquy": "fuse",
    "p_czn_unity": "fuse",
}

# Точечные несоответствия имени и эффекта у других героев.
OTHER = {
    "h_ballista_fire": "aimed_shot",
    "h_czn_draw_release": "fletching",
    "h_dark_reload": "fletching",
    "h_rng_tactical": "vanish",
    "h_smoke_screen": "ash_veil",
    "h_snare_net": "net",
    "h_bloodlust": "undying_rage",
    "m_czn_wolves_dome": "shield_wall",
}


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
    data = json.load(open(CARDS, encoding="utf-8"))
    changed = 0
    for cid, vfx in {**CANON, **OTHER}.items():
        card = data["cards"].get(cid)
        if not card:
            continue
        for node in nodes(card):
            if node is not None:
                node["vfx"] = vfx
        changed += 1
    with open(CARDS, "w", encoding="utf-8", newline="\r\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Единый образ способности: {changed} карт")


if __name__ == "__main__":
    main()
