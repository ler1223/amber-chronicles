"""Солнечное ядро: пиксельное солнце вместо канала метеора и видимое Изгнание в тексте."""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

import deck.model as M  # noqa: E402
from game.battle_scene import BattleScene  # noqa: E402
from sim.data import GameData  # noqa: E402
from ui import pixfx_sim as S  # noqa: E402
from ui import theme as T  # noqa: E402

DATA = M.load()["cards"]["cards"]
VFX = json.load(open(os.path.join(ROOT, "data", "vfx.json"), encoding="utf-8"))


def mains(card):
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


def test_sun_core_uses_its_own_vfx():
    for main in mains(DATA["p_sun"]):
        assert main.get("vfx") == "_sun_core", main


def test_sun_core_recipe_and_pixels_exist():
    spec = VFX["skills"]["_sun_core"]
    assert spec["impact"] in VFX["effects"]
    assert spec["release"] in VFX["effects"]
    frames = S.sun(24, 2, 0)
    assert len(frames) == 2
    assert any(frame[..., 3].any() for frame in frames)
    assert frames[0][12, 12, 3] == 255          # ядро солнца непрозрачное


def test_sun_core_pixel_path_runs():
    pygame.init()
    pygame.display.set_mode((T.SCREEN_W, T.SCREEN_H))
    scene = BattleScene(GameData(), 0)
    scene.phase = "battle"
    hero = scene.combat.heroes()[0]
    sk = {"target": "enemy", "effects": [{"type": "damage"}], "radius": 1}
    ctx = {"caster": scene.view.unit_pos(hero), "target": (500, 300), "target_ground": (500, 330),
           "cells": [(500, 330), (588, 330)], "tier": 0}
    assert scene.view.pix.handles("_sun_core")
    spec, _ = scene.view.skill_spec("_sun_core", sk)
    assert spec["impact"] == "meteor_impact"
    assert scene.view.pix.skill(hero, sk, spec, ctx, (255, 200, 80), True, 1, 0, "_sun_core") == 0.62
    scene.view.pix.spells.sun_burst(500, 330, 1.05, 1.9)   # взрыв в воздухе, не от земли


def test_exhaust_insight_is_shown_in_level_text():
    card = M.Card("p_bolt", {"p_bolt": DATA["p_bolt"]})
    options = [o["label"] for o in DATA["p_bolt"]["growth"][0]["options"]]
    card.pick(options.index("Последний уголь"))
    assert card.d.get("exhaust") is True
    assert "Изгнание" in M.phrase(card.levels[0]["main"], card.d.get("exhaust"))
