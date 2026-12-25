import pygame
import pytest

from deck import model as M
from grove import merc_cards as MC
from grove.run import Journey
from grove.screens import GroveFightScreen, GroveGame
from tests.test_expedition import ED
from tests.test_grove_fixes import paint, ready_pygame
from tests.test_grove_merc_hunter import held, make_battle, nearby_free, put
from ui import grove_merc_spells as GMS


def screen_for(cards, *, volume=False):
    ready_pygame()
    j, b = make_battle("merc", cards, foe_hp=500)
    g = GroveGame(j, ED, "oak")
    g.sync_ground = True
    g.volume_enabled = volume
    s = g.scene = GroveFightScreen(g, b)
    paint(s)
    return j, b, g, s


def test_every_mercenary_card_has_visual():
    j = Journey(None, 11, "merc")
    j.start(4)
    seen = set()
    for cid, d in MC.CARDS.items():
        card = M.Card(cid, j.run.defs)
        style = GMS.visual_for(card, d["main"].get("vfx"))
        assert style.startswith("m_") and style in GMS.STYLE_INFO, (cid, style)
        seen.add(style)
    assert len(seen) >= 8


def test_every_style_creates_particles_and_overlay():
    _, b, _, s = screen_for(["gm_strike"])
    hero, foe = b.hero, b.foes()[0]
    for style in GMS.STYLE_INFO:
        mob = style.startswith("mob_")
        event = dict(
            unit=foe if mob else hero,
            target=hero if mob else foe,
            center=hero.cell if mob else foe.cell,
            skill="test",
            visual=style,
        )
        GMS.LAST_ERROR = None
        duration = GMS.cast(s.view, event)
        assert duration > 0, style
        assert GMS.LAST_ERROR is None, style
        assert s.battle_fx.effects, style
        for _ in range(15):
            s.update(.02)
        assert s.view.elf_particles is not None and s.view.elf_particles.n > 0, style
        paint(s)
        s.view.elf_particles.clear()
        s.battle_fx.effects.clear()


@pytest.mark.parametrize("volume", [False, True])
def test_live_mercenary_card_effects(volume):
    cards = [("gm_strike", "m_slash"), ("gm_guard", "m_guard"), ("gm_windup", "m_war_cry"),
             ("gm_shoulder", "m_shield_bash"), ("gm_quake", "m_quake")]
    _, b, _, s = screen_for([cid for cid, _ in cards], volume=volume)
    b.energy = 99
    for cid, style in cards:
        card = held(b, cid)
        assert GMS.visual_for(card, card.d["main"].get("vfx")) == style
        if s.view.elf_particles is not None:
            s.view.elf_particles.clear()
        s.battle_fx.effects.clear()
        s.fire(card, "main", b.targets(card, "main")[0])
        max_parts = max_overlay = 0
        for _ in range(80):
            s.update(.025)
            if not s.busy and max_parts and max_overlay:
                break
            if s.view.elf_particles is not None:
                max_parts = max(max_parts, s.view.elf_particles.n)
            max_overlay = max(max_overlay, len(s.battle_fx.effects))
            if s.battle_fx.effects:
                paint(s)
        assert max_parts > 0, cid
        assert max_overlay > 0, cid
        assert not s.busy, cid


@pytest.mark.parametrize("mode", ["melee", "zone", "shot"])
def test_enemy_action_has_visual_effect(mode):
    _, b, _, s = screen_for(["gm_strike"])
    foe = b.foes()[0]
    for other in b.foes()[1:]:
        other.hp = 0
        other.alive = False
    if mode == "melee":
        put(b, foe, nearby_free(b, foe, 1, 0))
        foe.intent = dict(kind="melee", name="Рубящий удар", dmg=5)
    elif mode == "zone":
        it = dict(kind="zone", name="Плевок", shape="target", r=1, dmg=5)
        it["cells"] = b.zone_cells(foe, it)
        foe.intent = it
    else:
        foe.intent = dict(kind="shot", name="Сгусток", dmg=5, range=6)
    hp = b.hero.hp
    s.run_job(b.end_turn())
    max_parts = max_overlay = 0
    for _ in range(140):
        s.update(.025)
        if s.view.elf_particles is not None:
            max_parts = max(max_parts, s.view.elf_particles.n)
        max_overlay = max(max_overlay, len(s.battle_fx.effects))
        if s.battle_fx.effects:
            paint(s)
    assert b.hero.hp < hp
    assert max_parts > 0
    assert max_overlay > 0
