"""Новые прозрения эльфа: сад, щит, кровь, феи и Наведение."""
from deck import model as M
from deck.battle import finish
from test_deck import card, hero_battle, put


def variant(b, cid, idx):
    c = M.Card(cid, b.run.defs, picks=[idx])
    b.hand.append(c)
    return c


def plant(b, sid="thorn_seed"):
    p = next(p for p in b.c.grid.cells if b.free(p))
    return b.garden.spawn_plant(sid, p, 0)


def test_thorn_grove_scales_with_the_garden():
    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    plant(b)
    attack = variant(b, "e_basic_attack", 2)
    b.energy = 9
    hp = foe.hp
    finish(b.play(attack, "main", foe))
    assert hp - foe.hp == 5 + 2                                   # 1 растение


def test_grove_path_feeds_fae_and_block():
    b, _ = hero_battle("elf")
    h = b.hero
    plant(b)
    path = variant(b, "e_basic_move", 1)
    b.energy = 9
    h.ds["fae"] = 0
    h.shield = 0
    finish(b.play(path, "main", b.targets(path, "main")[0]))
    assert h.ds["fae"] == 2 and h.shield >= 3


def test_firefly_garden_grows_a_plant_on_retain():
    b, _ = hero_battle("elf")
    p = plant(b)
    firefly = variant(b, "e_firefly", 2)
    finish(b.card_event("retained", firefly))
    assert p.growth == 1


def test_firefly_roi_draws_more_with_a_small_hand():
    b, _ = hero_battle("elf")
    firefly = variant(b, "e_firefly", 1)
    b.hand = [firefly]
    b.energy = 9
    b.hero.ds["fae"] = 0
    finish(b.play(firefly, "main", b.hero))
    assert b.hero.ds["fae"] == 3                                  # +1 база и +2 за малую руку


def test_moon_double_shield_and_full_moon_gate():
    b, _ = hero_battle("elf")
    h = b.hero
    double = variant(b, "e_moon_shield", 2)
    h.shield = 8
    b.energy = 9
    finish(b.play(double, "main", h))
    assert h.shield == 16

    b2, _ = hero_battle("elf")
    h2 = b2.hero
    full = M.Card("e_basic_defense", b2.run.defs, picks=[4])
    b2.hand.append(full)
    h2.ds["fae"] = 7
    assert not b2.targets(full, "main")                           # без 8 фей не разыгрывается
    h2.ds["fae"] = 8
    h2.shield = 0
    b2.energy = 9
    finish(b2.play(full, "main", h2))
    assert h2.shield == 20 and h2.ds["fae"] == 8                  # феи не сжигаются


def test_blood_thorn_and_sacrifice_thorn_prices():
    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    blood = variant(b, "e_basic_attack", 3)
    b.energy = 9
    hp0, foe_hp0 = h.hp, foe.hp
    finish(b.play(blood, "main", foe))
    assert blood.cost == 0 and h.hp == hp0 - 4 and foe_hp0 - foe.hp == 6

    b2, _ = hero_battle("elf")
    h2, foe2 = b2.hero, b2.foes()[0]
    put(b2, foe2, (h2.cell[0] + 1, h2.cell[1]))
    foe2.shield = 0
    h2.ds["fae"] = 8
    sac = variant(b2, "e_basic_attack", 4)
    b2.energy = 9
    foe_hp = foe2.hp
    finish(b2.play(sac, "main", foe2))
    assert h2.ds["fae"] == 0 and foe_hp - foe2.hp == 5 + 2 * 8
    assert "exhaust" in M.card_rules(sac.d)


def test_moon_sacrifice_spends_all_fae_for_counter():
    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    h.ds["fae"] = 8
    h.shield = 0
    sac = variant(b, "e_moon_shield", 4)
    b.energy = 9
    finish(b.play(sac, "main", h))
    assert h.ds["fae"] == 0
    assert h.shield == 6 + 2 * 8
    assert h.ds["counter"] == 4


def test_star_path_has_lead_and_moon_path_is_capped():
    b, _ = hero_battle("elf")
    star = variant(b, "e_basic_move", 4)
    assert "lead" in M.card_rules(star.d) and "Наведение" in star.tags
    assert b.move_value(star.d["main"], "step", star) == 2

    moon = variant(b, "e_basic_move", 0)
    b.hero.ds["fae"] = 10
    assert b.move_value(moon.d["main"], "step", moon) == 5        # шаг ограничен пятёркой


def test_discard_cost_does_not_lock_an_empty_hand():
    b, _ = hero_battle("elf")
    shadows = variant(b, "e_basic_move", 3)
    b.hand = [shadows]
    b.energy = 9
    finish(b.play(shadows, "main", b.targets(shadows, "main")[0]))
    assert b.pending_discard == 0                                 # сбрасывать нечего — очередь не зависает


def test_moon_blade_burns_only_two_fae():
    _, run = hero_battle("elf")
    blade = M.Card("e_basic_attack", run.defs, picks=[0])
    assert M.fae_burn_value(blade.d["main"], "attack") == 2
    assert "^-2" in M.card_extras(blade.d)


def test_every_new_elf_insight_plays_without_errors():
    ids = ("e_basic_attack", "e_basic_defense", "e_basic_move", "e_firefly", "e_moon_shield")
    for cid in ids:
        for idx in range(5):
            b, _ = hero_battle("elf")
            h, foe = b.hero, b.foes()[0]
            b.energy = 9
            h.ds["fae"] = 10
            h.shield = 8
            put(b, foe, (h.cell[0] + 1, h.cell[1]))
            foe.hp = foe.max_hp = 99
            foe.shield = 0
            c = M.Card(cid, b.run.defs, picks=[idx])
            b.hand = [c]
            targets = b.targets(c, "main")
            assert targets, (cid, idx, c.name)
            finish(b.play(c, "main", targets[0]))

