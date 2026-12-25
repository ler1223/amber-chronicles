"""Проверки полевых механик и выдачи «Большой вылазки»."""
import pytest

from grove.elf_lobby import CardBook
from grove.forecast import forecast_play
from grove.imprints import PERSONAL
from sim.grid import cheb
from tests.test_grove_merc_hunter import (
    Journey, Voyage, held, make_battle, play, finish,
)
from tests.test_grove_volume_fx import fight
from tests.test_grove_pyromancer import fight as pyro_fight


@pytest.mark.parametrize("hero,seals", [("elf", 62), ("merc", 71), ("hunter", 71), ("pyro", 96)])
def test_cardbook_and_draft(hero, seals):
    j = Journey(None, 14, hero)
    j.start(4, draft=True)
    b = CardBook.__new__(CardBook)
    b.refresh = lambda: None
    b.choose_hero(hero)
    assert len({c.cid for c in b.pool}) == {"elf": 162, "merc": 166, "hunter": 212, "pyro": 180}[hero]
    v = Voyage(j)
    assert len(v.pool()) == seals
    assert len(PERSONAL[hero]) == (8 if hero == "elf" else 11)
    if hero != "elf":
        from grove.arsenal import opening_pairs
        for sign in PERSONAL[hero]:
            pairs = opening_pairs(hero, hero + "_" + sign, v.rng)
            assert all(k in j.catalogue() for pair in pairs if pair for k in pair)
        v.choose_global(v.s["choices"][0])
        for i in range(3):
            p = v.reveal(i)
            assert set(p["opening"]) <= {x["cid"] for x in p["items"]}


def test_order_only_next_main():
    _, b = make_battle("merc", ["gm_drill_1", "gm_strike", "gm_guard"])
    foe = b.foes()[0]
    play(b, "gm_drill_1")
    play(b, "gm_strike")
    assert 100 - foe.hp == 6 + 2 and b.techniques.order is None
    _, b = make_battle("merc", ["gm_drill_1", "gm_strike", "gm_guard"])
    foe = b.foes()[0]
    play(b, "gm_drill_1")
    play(b, "gm_guard")
    play(b, "gm_strike")
    assert 100 - foe.hp == 6


def test_crimson_moon_waits_for_switch_and_preserves_wound():
    _, b = make_battle("hunter", ["gh_field_25", "gh_shot", "gh_shot", "gh_shot", "gh_shot"])
    a, z = b.foes()[:2]
    a.ds["bleed"] = 5
    play(b, "gh_field_25")
    play(b, "gh_shot", a)
    hp = a.hp
    forecast = forecast_play(b, held(b, "gh_shot"), "main", z)
    assert a.hp == hp and forecast[b.c.units.index(a)][0] == 5
    play(b, "gh_shot", z)
    assert a.ds["bleed"] == 5 and a.hp == hp - 5
    play(b, "gh_shot", a)
    hp = a.hp
    play(b, "gh_shot", z)
    assert a.hp == hp


@pytest.mark.parametrize("hero,cid,stat,n", [
    ("merc", "gm_drill_acc_breath", "fracture", 3),
    ("hunter", "gh_field_sniper_grow", "mark", 3),
    ("pyro", "gp_chime_10", "burn", 2),
])
def test_enter_once(hero, cid, stat, n):
    if hero == "pyro":
        b = pyro_fight(cid[3:])
        j = b.journey
    else:
        j, b = make_battle(hero, [cid])
    b.hero.ds["heat"] = 6
    enemy = b.foes()[0]
    p = next(p for p in b.targets(held(b, cid), "main") if cheb(enemy.cell, p) == 1)
    play(b, cid, p)
    assert p in b.field_tiles
    screen = fight(j, b)
    from tests.test_grove_volume_fx import paint
    paint(screen)
    finish(b.walk(enemy, [p]))
    assert enemy.ds[stat] == n and bool(b.field_tiles) == (hero == "merc")


def test_kiln_grows_and_opens_for_both_sides():
    b = pyro_fight("chime_10", "chime_23", heat=6)
    enemy = b.foes()[0]
    p = next(p for p in b.targets(held(b, "gp_chime_10"), "main")
             if cheb(b.hero.cell, p) == cheb(enemy.cell, p) == 1)
    play(b, "gp_chime_10", p)
    finish(b.start_player_turn())
    assert b.field_tiles[p] == ("kiln", 3)
    b.hero.ds["heat"] = 6
    screen = fight(b.journey, b)
    screen.hv.hover = held(b, "gp_chime_23").uid
    from tests.test_grove_volume_fx import paint
    paint(screen)
    effects = {}
    forecast_play(b, held(b, "gp_chime_23"), "main", b.hero, effects=effects)
    assert (b.c.units.index(enemy), "Горение", 3) in effects["status"]
    play(b, "gp_chime_23")
    assert b.hero.ds["heat"] == 7 and enemy.ds["burn"] == 3 and not b.field_tiles


def test_rhythm_attack_repeat():
    b = pyro_fight("chime_7", "chime_3", heat=6)
    enemy = b.foes()[0]
    play(b, "gp_chime_7", enemy)
    play(b, "gp_chime_3", enemy)
    assert enemy.hp == 96 and enemy.ds["burn"] == 2


@pytest.mark.parametrize("hero,cid,step,kind", [
    ("merc", "gm_drill_stand", "gm_drill_runner", "flag"),
    ("hunter", "gh_field_rng_repose", "gh_step", "lure"),
    ("pyro", "gp_chime_23", "gp_chime_12", "kiln"),
])
def test_held_trail_lays_once_then_can_be_reclaimed(hero, cid, step, kind):
    b = (pyro_fight(cid[3:], step[3:], step[3:], heat=8) if hero == "pyro"
         else make_battle(hero, [cid, step, step])[1])
    start = b.hero.cell
    assert "retain" in held(b, cid).d["rules"]
    p = next(p for p in b.targets(held(b, step), "main") if cheb(start, p) == 1)
    play(b, step, p)
    assert b.field_tiles == {start: (kind, 2)}
    play(b, step, start)
    assert bool(b.field_tiles) == (kind == "flag")


def test_push_onto_banner():
    _, b = make_battle("merc", ["gm_drill_acc_breath", "gm_drill_ram"])
    enemy = b.foes()[0]
    cell = tuple(2*x-y for x, y in zip(enemy.cell, b.hero.cell))
    for other in b.foes()[1:]:
        if other.cell == cell:
            b.c._place(other, next(p for p in b.c.grid.cells if b.free(p)), 0.)
    assert cell in b.targets(held(b, "gm_drill_acc_breath"), "main")
    play(b, "gm_drill_acc_breath", cell)
    play(b, "gm_drill_ram", enemy)
    assert cell in b.field_tiles and enemy.ds["fracture"] >= 3
