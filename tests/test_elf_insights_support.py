"""Новые прозрения эльфа: колодцы, утренняя звезда, двулист, компас и парные звёзды."""
from deck import model as M
from deck.battle import finish
from test_deck import hero_battle


def variant(b, cid, idx, hand=None):
    c = M.Card(cid, b.run.defs, picks=[idx])
    b.energy = 9
    b.hand = list(hand or []) + [c]
    return c


def plant(b, sid="thorn_seed"):
    p = next(p for p in b.c.grid.cells if b.free(p))
    return b.garden.spawn_plant(sid, p, 0)


def test_star_well_variants():
    b, _ = hero_battle("elf")
    well = variant(b, "e_star_well", 1)
    b.hero.ds["fae"] = 0
    finish(b.play(well, "main", b.hero))
    assert b.hero.ds["fae"] == 6 and len(b.hand) == 2           # пустота: +6 и 2 карты

    b, _ = hero_battle("elf")
    p = plant(b)
    well = variant(b, "e_star_well", 2)
    b.hero.ds["fae"] = 0
    finish(b.play(well, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and p.growth == 1

    b, _ = hero_battle("elf")
    well = variant(b, "e_star_well", 3)
    b.played = 2
    b.hero.ds["fae"] = 0
    finish(b.play(well, "main", b.hero))
    assert b.hero.ds["fae"] == 5                               # 3 базы и 2 за сыгранные карты

    b, _ = hero_battle("elf")
    well = variant(b, "e_star_well", 4)
    b.hero.ds["fae"] = 0
    b.energy = 2
    finish(b.play(well, "main", b.hero))
    assert b.hero.ds["fae"] == 4 and b.energy == 1             # +4 феи и +1 энергия

    b, _ = hero_battle("elf")
    well = variant(b, "e_star_well", 0)
    b.hero.ds["fae"] = 0
    finish(b.play(well, "main", b.hero))
    assert b.hero.ds["fae"] == 7 and any(c.cid == "e_star_well" for c in b.exhaust)


def test_morning_star_order_matters():
    b, _ = hero_battle("elf")
    star = variant(b, "e_morning_star", 0)
    b.played = 0
    b.hero.ds["fae"] = 0
    b.energy = 2
    finish(b.play(star, "main", b.hero))
    assert b.hero.ds["fae"] == 5 and b.energy == 1             # первая: +5 фей и энергия

    b, _ = hero_battle("elf")
    star = variant(b, "e_morning_star", 1)
    b.played = 2
    b.hero.ds["fae"] = 0
    finish(b.play(star, "main", b.hero))
    assert b.hero.ds["fae"] == 3                               # 5 − 2 за прошлые карты

    b, _ = hero_battle("elf")
    star = variant(b, "e_morning_star", 2)
    b.played = 1
    b.hero.ds["fae"] = 0
    finish(b.play(star, "main", b.hero))
    assert b.hero.ds["fae"] == 4                               # вторая карта хода: +4

    b, _ = hero_battle("elf")
    star = variant(b, "e_morning_star", 3)
    b.played = 4
    b.hero.ds["fae"] = 0
    b.energy = 2
    finish(b.play(star, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and b.energy == 1             # поздняя карта: +3 и энергия

    b, _ = hero_battle("elf")
    star = variant(b, "e_morning_star", 4)
    b.played = 0
    b.hero.ds["fae"] = 0
    b.hero.shield = 0
    finish(b.play(star, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and b.hero.shield == 5


def test_twoleaf_buffs_and_exile_rules():
    b, _ = hero_battle("elf")
    leaf = variant(b, "e_twoleaf", 0)
    leaf.uses = 2
    b.hero.ds["fae"] = 0
    finish(b.play(leaf, "main", b.hero))
    assert b.hero.ds["fae"] == 4 and M.exhaust_limit(M.card_rules(leaf.d)) == 3

    b, _ = hero_battle("elf")
    leaf = variant(b, "e_twoleaf", 1)
    b.hero.ds["fae"] = 0
    finish(b.play(leaf, "main", b.hero))
    assert b.hero.ds["fae"] == 2 and b.pending_discard == 1

    b, _ = hero_battle("elf")
    leaf = variant(b, "e_twoleaf", 2)
    b.hero.ds["fae"] = 0
    b.hero.shield = 0
    finish(b.play(leaf, "main", b.hero))
    assert b.hero.ds["fae"] == 1 and b.hero.shield == 2 and b.hero.ds["strength"] == 1

    b, _ = hero_battle("elf")
    leaf = variant(b, "e_twoleaf", 3)
    leaf.uses = 2
    b.hero.ds["fae"] = 0
    b.hero.shield = 0
    finish(b.play(leaf, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and b.hero.shield == 3        # растёт с каждым применением

    b, _ = hero_battle("elf")
    leaf = variant(b, "e_twoleaf", 4)
    b.hero.ds["fae"] = 0
    b.energy = 2
    finish(b.play(leaf, "main", b.hero))
    assert b.hero.ds["fae"] == 5 and b.energy == 2 and any(c.cid == "e_twoleaf" for c in b.exhaust)


def test_compass_variants():
    b, _ = hero_battle("elf")
    compass = variant(b, "e_grove_compass", 4)
    b.hero.ds["fae"] = 0
    finish(b.play(compass, "main", b.hero))
    assert b.hero.ds["fae"] == 2 and len(b.hand) == 3          # пустая рука: +2 феи и 3 карты

    b, _ = hero_battle("elf")
    link = M.Card("e_twin_stars", b.run.defs)
    compass = variant(b, "e_grove_compass", 3, hand=[link])
    b.hero.ds["fae"] = 0
    finish(b.play(compass, "main", b.hero))
    assert b.hero.ds["fae"] == 2                               # +1 база и +1 за Связь

    b, _ = hero_battle("elf")
    compass = variant(b, "e_grove_compass", 1)
    b.lead_discounts = {compass.uid}
    b.hero.ds["fae"] = 0
    finish(b.play(compass, "main", b.hero))
    assert b.hero.ds["fae"] == 2 and len(b.hand) == 3          # скидка: 2 феи и 3 карты

    b, _ = hero_battle("elf")
    compass = variant(b, "e_grove_compass", 2)
    b.hero.ds["fae"] = 0
    b.energy = 2
    finish(b.play(compass, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and b.energy == 2 and any(c.cid == "e_grove_compass" for c in b.exhaust)

    b, _ = hero_battle("elf")
    compass = variant(b, "e_grove_compass", 0)
    b.hero.ds["fae"] = 0
    finish(b.play(compass, "main", b.hero))
    assert b.hero.ds["fae"] == 2


def test_twin_stars_variants():
    b, _ = hero_battle("elf")
    link = M.Card("e_twin_stars", b.run.defs)
    stars = variant(b, "e_twin_stars", 0, hand=[link])
    b.hero.ds["fae"] = 0
    finish(b.play(stars, "main", b.hero))
    assert b.hero.ds["fae"] == 5                               # +2 и +3 за Связь

    b, _ = hero_battle("elf")
    links = [M.Card("e_twin_stars", b.run.defs), M.Card("e_twin_stars", b.run.defs)]
    stars = variant(b, "e_twin_stars", 1, hand=links)
    b.hero.ds["fae"] = 0
    finish(b.play(stars, "main", b.hero))
    assert b.hero.ds["fae"] == 3                               # +1 база и +1 за каждую Связь

    b, _ = hero_battle("elf")
    p = plant(b)
    stars = variant(b, "e_twin_stars", 2)
    b.hero.ds["fae"] = 0
    finish(b.play(stars, "main", b.hero))
    assert b.hero.ds["fae"] == 2 and p.growth == 1

    b, _ = hero_battle("elf")
    links = [M.Card("e_twin_stars", b.run.defs), M.Card("e_grove_compass", b.run.defs)]
    stars = variant(b, "e_twin_stars", 3, hand=links)
    b.hero.ds["fae"] = 0
    finish(b.play(stars, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and any(c.cid == "e_twin_stars" for c in b.exhaust)

    b, _ = hero_battle("elf")
    stars = variant(b, "e_twin_stars", 4)
    b.hero.ds["fae"] = 0
    finish(b.play(stars, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and b.pending_discard == 1


def test_every_support_batch_insight_plays_without_errors():
    ids = ("e_star_well", "e_morning_star", "e_twoleaf", "e_grove_compass", "e_twin_stars")
    for cid in ids:
        for idx in range(5):
            b, _ = hero_battle("elf")
            b.energy = 9
            b.hero.ds["fae"] = 3
            plant(b)
            c = M.Card(cid, b.run.defs, picks=[idx])
            b.hand = [c]
            targets = b.targets(c, "main")
            assert targets, (cid, idx, c.name)
            finish(b.play(c, "main", targets[0]))
