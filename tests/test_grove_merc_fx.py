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


def test_mercenary_custom_visuals_only_where_needed():
    j = Journey(None, 11, "merc")
    j.start(4)
    expected = {
        "gm_guard": "m_guard",
        "gm_shoulder": "m_shield_bash",
        "gm_frac_cut": "m_blood",
        "gm_quake": "m_quake",
        "gm_stamp": "m_quake",
        "gm_hook": "m_hook",
        "gm_bridge": "m_focus",
    }
    for cid, d in MC.CARDS.items():
        card = M.Card(cid, j.run.defs)
        style = GMS.visual_for(card, d["main"].get("vfx"))
        assert style is None or style in GMS.STYLES, (cid, style)
        if cid in expected:
            assert style == expected[cid], (cid, style)
    # Родные эффекты (росчерк клинка, стойка щитом, ауры, лёд) не переопределяются.
    for cid in ("gm_strike", "gm_hammerfall", "gm_windup", "gm_warmup", "gm_rampart",
                "gm_frost_charge_iii", "gm_ram", "gm_step"):
        card = M.Card(cid, j.run.defs)
        assert GMS.visual_for(card, card.d["main"].get("vfx")) is None, cid


def test_every_custom_style_creates_particles():
    _, b, _, s = screen_for(["gm_strike"])
    hero, foe = b.hero, b.foes()[0]
    for style in GMS.STYLES:
        event = dict(unit=hero, target=foe, center=foe.cell, radius=1, skill="test", visual=style)
        GMS.LAST_ERROR = None
        duration = GMS.cast(s.view, event)
        assert duration > 0, style
        assert GMS.LAST_ERROR is None, style
        if s.view.elf_particles is not None:
            s.view.elf_particles.clear()
        max_parts = 0
        for _ in range(24):
            s.update(.02)
            if s.view.elf_particles is not None:
                max_parts = max(max_parts, s.view.elf_particles.n)
        assert max_parts > 0, style
        paint(s)


@pytest.mark.parametrize("volume", [False, True])
def test_live_mercenary_card_effects(volume):
    cards = ["gm_strike", "gm_guard", "gm_windup", "gm_shoulder", "gm_quake",
             "gm_frac_cut", "gm_hook", "gm_bridge"]
    custom = {"gm_guard", "gm_shoulder", "gm_quake", "gm_frac_cut", "gm_hook", "gm_bridge"}
    for cid in cards:
        _, b, _, s = screen_for([cid, "gm_strike"], volume=volume)
        b.energy = 99
        card = held(b, cid)
        ts = b.targets(card, "main")
        target = ts[0]
        if cid == "gm_quake":
            from sim.grid import cheb
            target = min(ts, key=lambda c: cheb(c, b.foes()[0].cell))
        if s.view.elf_particles is not None:
            s.view.elf_particles.clear()
        s.fire(card, "main", target)
        max_parts = 0
        for _ in range(90):
            s.update(.025)
            if not s.busy and max_parts:
                break
            if s.view.elf_particles is not None:
                max_parts = max(max_parts, s.view.elf_particles.n)
            if max_parts:
                paint(s)
        assert not s.busy, cid
        if cid in custom:
            assert max_parts > 0, cid
            assert GMS.LAST_ERROR is None, (cid, GMS.LAST_ERROR)


@pytest.mark.parametrize("mode", ["melee", "zone", "shot"])
def test_enemy_action_has_pixel_effect(mode):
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
    max_parts = 0
    for _ in range(160):
        s.update(.025)
        if s.view.elf_particles is not None:
            max_parts = max(max_parts, s.view.elf_particles.n)
        if max_parts:
            paint(s)
    assert b.hero.hp < hp
    assert max_parts > 0
