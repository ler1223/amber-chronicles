"""Новые прозрения эльфа: генераторы фей, кольца, пыльца, короны и заветы."""
from deck import model as M
from deck.battle import finish
from test_deck import hero_battle, put


def variant(b, cid, idx):
    c = M.Card(cid, b.run.defs, picks=[idx])
    b.energy = 9
    b.hand = [c]
    return c


def plant(b, sid="thorn_seed"):
    p = next(p for p in b.c.grid.cells if b.free(p))
    return b.garden.spawn_plant(sid, p, 0)


def test_call_fae_insights_scale_and_exhaust():
    b, _ = hero_battle("elf")
    chorus = variant(b, "e_call_fae", 0)
    b.hand = [chorus, M.Card("e_firefly", b.run.defs), M.Card("e_pollen", b.run.defs)]
    b.hero.ds["fae"] = 0
    finish(b.play(chorus, "main", b.hero))
    assert b.hero.ds["fae"] == 3                              # +1 база и +1 за каждую фею в руке

    b, _ = hero_battle("elf")
    storm = variant(b, "e_call_fae", 1)
    b.played = 2
    b.hero.ds["fae"] = 0
    finish(b.play(storm, "main", b.hero))
    assert b.hero.ds["fae"] == 3                              # +1 и +1 за две сыгранные карты

    b, _ = hero_battle("elf")
    lonely = variant(b, "e_call_fae", 2)
    b.hero.ds["fae"] = 0
    finish(b.play(lonely, "main", b.hero))
    assert b.hero.ds["fae"] == 4                              # +1 и +3 за пустую руку

    b, _ = hero_battle("elf")
    p = plant(b)
    grove = variant(b, "e_call_fae", 3)
    b.hero.ds["fae"] = 0
    finish(b.play(grove, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and p.growth == 1

    b, _ = hero_battle("elf")
    great = variant(b, "e_call_fae", 4)
    b.hero.ds["fae"] = 0
    finish(b.play(great, "main", b.hero))
    assert b.hero.ds["fae"] == 5 and any(c.cid == "e_call_fae" for c in b.exhaust)


def test_ring_bank_draw_and_attack_bonus():
    b, _ = hero_battle("elf")
    ring = variant(b, "e_fae_ring", 0)
    finish(b.play(ring, "main", b.targets(ring, "main")[0]))
    r = b.garden.rings[0]
    put(b, b.hero, r["cell"])
    b.hero.ds["fae"] = 0
    finish(b.garden.turn_start())
    assert b.hero.ds["fae"] == 0 and r["stored"] == 2         # кольцо копит, а не отдаёт
    r["turns"] = 1
    finish(b.garden.end_turn())
    assert b.hero.ds["fae"] == 2 and not b.garden.rings

    b, _ = hero_battle("elf")
    spring = variant(b, "e_fae_ring", 1)
    finish(b.play(spring, "main", b.targets(spring, "main")[0]))
    r = b.garden.rings[0]
    put(b, b.hero, r["cell"])
    b.hero.ds["fae"] = 0
    b.draw_pile.insert(0, M.Card("e_firefly", b.run.defs))
    before = len(b.hand)
    finish(b.garden.turn_start())
    assert b.hero.ds["fae"] == 2 and len(b.hand) >= before     # +2 феи и карта

    b, _ = hero_battle("elf")
    rage = variant(b, "e_fae_ring", 3)
    finish(b.play(rage, "main", b.targets(rage, "main")[0]))
    r = b.garden.rings[0]
    put(b, b.hero, r["cell"])
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    b.hero.ds["fae"] = 0
    attack = M.Card("e_basic_attack", b.run.defs)
    b.hand = [attack]
    b.energy = 9
    hp = foe.hp
    finish(b.play(attack, "main", foe))
    assert hp - foe.hp == 5 + 3                               # +3 от кольца-ярости


def test_pollen_rai_spores_cloud_feed_and_final():
    b, _ = hero_battle("elf")
    h = b.hero
    for i, foe in enumerate(b.foes()[:2]):
        put(b, foe, (h.cell[0] + 1, h.cell[1] + i))
    rai = variant(b, "e_pollen", 0)
    b.hero.ds["fae"] = 0
    finish(b.play(rai, "main", h))
    assert b.hero.ds["fae"] == 4                              # +2 и +1 за двух врагов вплотную

    b, _ = hero_battle("elf")
    h = b.hero
    foes = b.foes()[:2]
    for i, foe in enumerate(foes):
        put(b, foe, (h.cell[0] + 1 + i, h.cell[1]))
    spores = variant(b, "e_pollen", 1)
    b.hero.ds["fae"] = 0
    finish(b.play(spores, "main", h))
    assert all(f.ds["weak"] == 1 and f.ds["poison"] == 2 for f in foes)

    b, _ = hero_battle("elf")
    h = b.hero
    cloud = variant(b, "e_pollen", 2)
    finish(b.play(cloud, "main", h))
    foe = b.foes()[0]
    put(b, foe, h.cell)
    b.hero.ds["fae"] = 0
    finish(b.garden.turn_start())
    assert foe.ds["weak"] >= 1 and b.hero.ds["fae"] >= 1

    b, _ = hero_battle("elf")
    p = plant(b)
    feed = variant(b, "e_pollen", 3)
    b.hero.ds["fae"] = 0
    finish(b.play(feed, "main", p))
    assert b.hero.ds["fae"] == 2 and p.growth == 2
    assert p.max_hp >= 4 and p.plant_bonus["damage"] == 2

    b, _ = hero_battle("elf")
    last = variant(b, "e_pollen", 4)
    b.hero.ds["fae"] = 0
    finish(b.play(last, "main", b.hero))
    assert b.hero.ds["fae"] == 3 and any(c.cid == "e_pollen" for c in b.exhaust)


def test_crown_chorus_oblivion_pack_and_healing():
    b, _ = hero_battle("elf")
    chorus = variant(b, "e_fae_crown", 1)
    finish(b.play(chorus, "main", b.hero))
    b.hero.ds["fae"] = 0
    finish(b.power_fire("play", card=M.Card("e_firefly", b.run.defs)))
    assert b.hero.ds["fae"] == 1                              # Корона хора: игра [Фея] даёт фею

    b, _ = hero_battle("elf")
    oblivion = variant(b, "e_fae_crown", 2)
    finish(b.play(oblivion, "main", b.hero))
    b.hero.ds["fae"] = 10
    b.hero.shield = 0
    b.gain_fae(3)
    assert b.hero.ds["fae"] == 13 and b.hero.shield == 6      # избыток сверх 10 — 2 защиты/фея
    b.hero.ds["fae"] = 15
    b.hero.shield = 0
    b.gain_fae(2)
    assert b.hero.ds["fae"] == 15 and b.hero.shield == 4      # предел 15, избыток ×2 в защиту

    b, _ = hero_battle("elf")
    wolf = b.garden.summon_beast("wolf", bonus=0)
    pack = variant(b, "e_fae_crown", 3)
    finish(b.play(pack, "main", b.hero))
    b.hero.ds["fae"] = 0
    finish(b.power_fire("turn"))
    assert wolf.max_hp >= 10 and wolf.dmg >= 5                # +2 HP и +1 урон

    b, _ = hero_battle("elf")
    h = b.hero
    h.hp = h.max_hp - 10
    heal = variant(b, "e_fae_crown", 4)
    finish(b.play(heal, "main", h))
    foe = min(b.foes(), key=lambda f: (abs(f.cell[0] - h.cell[0]) + abs(f.cell[1] - h.cell[1]), f.hp))
    before = h.hp
    finish(b.power_fire("turn"))
    assert h.hp == min(h.max_hp, before + 4) and foe.ds["weak"] >= 2


def test_forest_pact_grove_pack_fae_and_tree():
    b, _ = hero_battle("elf")
    p = plant(b)
    grove = variant(b, "e_forest_pact", 0)
    finish(b.play(grove, "main", b.hero))
    b.hero.ds["fae"] = 0
    finish(b.power_fire("turn"))
    assert b.hero.ds["fae"] == 1 and p.growth == 1

    b, _ = hero_battle("elf")
    wolf = b.garden.summon_beast("wolf", bonus=0)
    wolf.hp = 2
    pack = variant(b, "e_forest_pact", 1)
    finish(b.play(pack, "main", b.hero))
    finish(b.power_fire("turn"))
    assert wolf.hp >= 4 and wolf.dmg >= 5

    b, _ = hero_battle("elf")
    h = b.hero
    h.hp = h.max_hp - 10
    fay = variant(b, "e_forest_pact", 3)
    finish(b.play(fay, "main", h))
    b.hero.ds["fae"] = 0
    finish(b.apply(h, [{"op": "heal", "n": 3}], None))
    assert b.hero.ds["fae"] == 1                              # +1 фея за 3 любого лечения

    b, _ = hero_battle("elf")
    p = plant(b)
    tree = variant(b, "e_forest_pact", 4)
    h = b.hero
    h.hp = h.max_hp - 10
    h.ds["fae"] = 9
    before = h.hp
    finish(b.play(tree, "main", h))
    finish(b.power_fire("turn"))
    assert tree.cost == 3
    assert h.hp == min(h.max_hp, before + 6) and p.growth == 1


def test_every_generator_batch_insight_plays_without_errors():
    ids = ("e_call_fae", "e_fae_ring", "e_pollen", "e_fae_crown", "e_forest_pact")
    for cid in ids:
        for idx in range(5):
            b, _ = hero_battle("elf")
            b.energy = 9
            b.hero.ds["fae"] = 10
            b.hero.hp = max(1, b.hero.max_hp - 5)
            plant(b)
            b.garden.summon_beast("wolf", bonus=0)
            c = M.Card(cid, b.run.defs, picks=[idx])
            b.hand = [c]
            targets = b.targets(c, "main")
            assert targets, (cid, idx, c.name)
            finish(b.play(c, "main", targets[0]))
            finish(b.start_player_turn())
