"""Анимации атак Пиромантки: у каждой атаки есть готовый эффект из библиотеки."""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import deck.model as M  # noqa: E402

DATA = M.load()
VFX = json.load(open(os.path.join(ROOT, "data", "vfx.json"), encoding="utf-8"))["skills"]
SKILLS = json.load(open(os.path.join(ROOT, "data", "skills.json"), encoding="utf-8"))

OFFENSIVE = {"damage", "body_slam", "burn", "ignite", "detonate", "burn_all",
             "chain", "splash", "aoe_adjacent", "aoe_radius", "all_foes",
             "damage_nearest", "damage_rooted", "garden_aoe", "kill_echo",
             "spirit_ignite"}


def pyro_cards():
    return {cid: card for cid, card in DATA["cards"]["cards"].items() if cid.startswith("p_")}


def mains(card):
    """Все основные применения карты: база, уровни жары и ветки прозрений."""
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


def hits(main):
    def walk(x):
        if isinstance(x, dict):
            if x.get("op") in OFFENSIVE and not (x["op"] == "ignite" and not x.get("n")):
                return True
            return any(walk(v) for v in x.values())
        if isinstance(x, list):
            return any(walk(v) for v in x)
        return False
    return walk(main)


def test_pyro_attacks_have_vfx():
    for cid, card in pyro_cards().items():
        if card.get("type") != "attack":
            continue
        for main in mains(card):
            assert main.get("vfx"), (cid, main.get("target"))


def test_pyro_offensive_skills_have_vfx():
    for cid, card in pyro_cards().items():
        if card.get("type") == "attack":
            continue
        for main in mains(card):
            if hits(main):
                assert main.get("vfx"), (cid, main.get("target"))


def test_pyro_vfx_has_recipe():
    for cid, card in pyro_cards().items():
        for main in mains(card):
            vfx = main.get("vfx")
            if vfx:
                assert vfx in VFX, (cid, vfx)


def test_every_pyro_stage_has_animated_vfx():
    for cid, card in pyro_cards().items():
        for main in mains(card):
            vfx = main.get("vfx")
            assert vfx, (cid, main.get("target"))
            assert vfx in VFX, (cid, vfx)
            assert not SKILLS.get(vfx, {}).get("channel"), (cid, vfx)


def test_meteor_stages_use_ready_meteor_not_ultimate_channel():
    for main in mains(pyro_cards()["p_meteor"]):
        assert main["vfx"] == "e_meteor"


def test_furnace_draft_uses_pull_animation():
    for main in mains(pyro_cards()["p_furnace_draft"]):
        assert main["vfx"] == "e_lash"
