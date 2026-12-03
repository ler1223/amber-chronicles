"""Анимации Пиромантки: одна способность — один образ на всех уровнях."""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import deck.model as M  # noqa: E402

DATA = M.load()
CARDS = DATA["cards"]["cards"]
VFX = json.load(open(os.path.join(ROOT, "data", "vfx.json"), encoding="utf-8"))["skills"]
SKILLS = json.load(open(os.path.join(ROOT, "data", "skills.json"), encoding="utf-8"))

CANON = {
    "p_bolt": "_fire_arrow",
    "p_fireball": "fireball",
    "p_lance": "_fire_lance",
    "p_whip": "_fire_whip",
    "p_wall": "flame_wall",
    "p_ward": "powder_plate",
    "p_meteor": "e_meteor",
    "p_sun": "_sun_core",
    "p_kindle": "e_fireball",
    "p_ember": "cinder_field",
    "p_chain": "chain_lightning",
    "p_fire_rain": "e_meteor",
}


def nodes(card):
    if card.get("main"):
        yield card["main"]
    for level in card.get("levels") or []:
        if level.get("main"):
            yield level["main"]
    for tier in card.get("growth") or []:
        for option in tier.get("options") or []:
            if option.get("main"):
                yield option["main"]
            for level in option.get("levels") or []:
                if level.get("main"):
                    yield level["main"]


def test_pyro_identity_families():
    for cid, vfx in CANON.items():
        for main in nodes(CARDS[cid]):
            assert main.get("vfx") == vfx, (cid, main.get("vfx"), vfx)


def test_pyro_identity_recipes_exist_and_animate():
    for vfx in ("_fire_arrow", "_fire_lance", "_fire_whip"):
        assert vfx in VFX, vfx
    for cid, vfx in CANON.items():
        assert vfx in VFX, (cid, vfx)
        assert not SKILLS.get(vfx, {}).get("channel"), (cid, vfx)


def test_fire_arrow_is_an_arrow_not_a_meteor():
    assert VFX["_fire_arrow"]["travel"]["head"] == "fire_dart"
    assert "arrow" in VFX["_fire_arrow"]["travel"]["ribbon"]
