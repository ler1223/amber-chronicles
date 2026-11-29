"""Новые прозрения эльфа: атаки, сон, корни, нити и рёв."""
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


def test_moon_arrow_variants():
    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    arrow = variant(b, "e_moon_arrow", 0)
    b.hero.ds["fae"] = 0
    hp = foe.hp
    finish(b.play(arrow, "main", foe))
    assert hp - foe.hp == 8

    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    foe.max_hp = 40
    foe.hp = 15
    arrow = variant(b, "e_moon_arrow", 1)
    b.hero.ds["fae"] = 0
    hp = foe.hp
    finish(b.play(arrow, "main", foe))
    assert hp - foe.hp == 12 and foe.ds["vulnerable"] == 1      # раненый: ×2 и уязвимость

    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    plant(b)
    arrow = variant(b, "e_moon_arrow", 2)
    hp = foe.hp
    finish(b.play(arrow, "main", foe))
    assert hp - foe.hp == 7 and foe.ds["root"] == 1              # 5 + 2 за растение и корни

    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    foe.hp = 3
    foe.edef = dict(foe.edef or {})
    foe.edef.pop("on_death", None)
    others = [f for f in b.foes() if f is not foe]
    put(b, others[0], (h.cell[0] + 2, h.cell[1]))
    others[0].shield = 0
    for extra in b.foes():
        if extra is not foe and extra is not others[0]:
            extra.alive = False
            extra.hp = 0
    arrow = variant(b, "e_moon_arrow", 3)
    b.hero.ds["fae"] = 0
    ohp = others[0].hp
    finish(b.play(arrow, "main", foe))
    assert not foe.alive and ohp - others[0].hp == 6            # эхо по второму врагу

    b, _ = hero_battle("elf")
    h = b.hero
    foes = b.foes()[:2]
    put(b, foes[0], (h.cell[0] + 1, h.cell[1]))
    put(b, foes[1], (h.cell[0] + 2, h.cell[1]))
    for f in foes:
        f.shield = 0
    arrow = variant(b, "e_moon_arrow", 4)
    b.hero.ds["fae"] = 6
    hp1, hp2 = foes[0].hp, foes[1].hp
    finish(b.play(arrow, "main", foes[0]))
    assert hp1 - foes[0].hp >= 5 and hp2 - foes[1].hp == 5      # пробивает линию
    assert foes[0].ds["vulnerable"] == 1 and foes[1].ds["vulnerable"] == 1


def test_sleep_variants():
    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    lullaby = variant(b, "e_sleep", 0)
    b.pending_discard = 0
    foe.ds["weak"] = 1
    finish(b.play(lullaby, "main", foe))
    assert foe.ds["stun"] and len(b.hand) >= 1                  # слабый враг — карта

    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    nightmare = variant(b, "e_sleep", 1)
    b.hero.ds["fae"] = 6
    finish(b.play(nightmare, "main", foe))
    assert foe.ds["weak"] == 2 and foe.ds["vulnerable"] == 1 and foe.ds["stun"]

    b, _ = hero_battle("elf")
    h = b.hero
    foes = b.foes()[:2]
    for i, foe in enumerate(foes):
        put(b, foe, (h.cell[0] + 1, h.cell[1] + i))
    whirl = variant(b, "e_sleep", 2)
    b.hero.ds["fae"] = 6
    finish(b.play(whirl, "main", h))
    assert all(f.ds["weak"] >= 1 and f.ds["stun"] for f in foes)

    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    awake = variant(b, "e_sleep", 3)
    finish(b.play(awake, "main", foe))
    assert foe.ds["stun"] and foe.ds["sleep_weak"] == 3

    b, _ = hero_battle("elf")
    h = b.hero
    foes = b.foes()[:2]
    for i, foe in enumerate(foes):
        put(b, foe, (h.cell[0] + 1, h.cell[1] + i))
    verdict = variant(b, "e_sleep", 4)
    finish(b.play(verdict, "main", h))
    assert verdict.cost == 2 and all(f.ds["weak"] == 2 and f.ds["vulnerable"] == 2 for f in foes)
    assert any(c.cid == "e_sleep" for c in b.exhaust)


def test_thorn_court_variants():
    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.ds["root"] = 1
    sentence = variant(b, "e_thorn_court", 0)
    b.hero.ds["fae"] = 0
    hp = foe.hp
    finish(b.play(sentence, "main", foe))
    assert hp - foe.hp == 9 and foe.ds["root"] >= 2             # 7 + 2 по корням

    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    plant(b)
    grove = variant(b, "e_thorn_court", 1)
    hp = foe.hp
    finish(b.play(grove, "main", foe))
    assert hp - foe.hp == 7 and foe.ds["root"] == 1             # 5 + 2 за растение

    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    bleeding = variant(b, "e_thorn_court", 2)
    b.hero.ds["fae"] = 6
    finish(b.play(bleeding, "main", foe))
    assert foe.ds["vulnerable"] == 1 and foe.ds["root"] >= 1

    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    trade = variant(b, "e_thorn_court", 3)
    b.hand = [trade, M.Card("e_firefly", b.run.defs)]
    finish(b.play(trade, "main", foe))
    assert trade.name == "Терновый обмен" and b.pending_discard == 1 and foe.ds["root"] == 2

    b, _ = hero_battle("elf")
    h = b.hero
    rooted, free = b.foes()[:2]
    rooted.ds["root"] = 1
    free.ds["root"] = 0
    for i, foe in enumerate((rooted, free)):
        put(b, foe, (h.cell[0] + 1, h.cell[1] + i))
        foe.shield = 0
    harvest = variant(b, "e_thorn_court", 4)
    b.hero.ds["fae"] = 2
    rhp, fhp = rooted.hp, free.hp
    finish(b.play(harvest, "main", h))
    assert rhp - rooted.hp == 10 + 3 * 2 and free.hp == fhp     # только под корнями


def test_fate_thread_variants():
    b, _ = hero_battle("elf")
    h, foe = b.hero, b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    time = variant(b, "e_fate_thread", 1)
    b.hero.ds["fae"] = 0
    hp = foe.hp
    finish(b.play(time, "main", foe))
    assert hp - foe.hp == 16                                    # полное HP: ×2

    b, _ = hero_battle("elf")
    link = M.Card("e_twin_stars", b.run.defs)
    thread = variant(b, "e_fate_thread", 2)
    b.hand = [thread, link]
    b.hero.ds["fae"] = 0
    foe = b.foes()[0]
    hp = foe.hp
    finish(b.play(thread, "main", foe))
    assert hp - foe.hp == 13                                    # +5 за Связь

    b, _ = hero_battle("elf")
    h = b.hero
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 2, h.cell[1]))
    cell = next((x for x in ((foe.cell[0] + 1, foe.cell[1]), (foe.cell[0], foe.cell[1] + 1),
                             (foe.cell[0] - 1, foe.cell[1])) if b.free(x)), None)
    assert cell is not None
    b.garden.spawn_plant("thorn_seed", cell, 0)
    thread = variant(b, "e_fate_thread", 3)
    b.hero.ds["fae"] = 0
    hp = foe.hp
    finish(b.play(thread, "main", foe))
    assert hp - foe.hp == 14                                    # 8 + 6 вокруг растения

    b, _ = hero_battle("elf")
    h = b.hero
    first, second = b.foes()[:2]
    put(b, first, (h.cell[0] + 1, h.cell[1]))
    put(b, second, (h.cell[0] + 1, h.cell[1] + 1))
    for f in (first, second):
        f.shield = 0
    link = variant(b, "e_fate_thread", 4)
    b.hero.ds["fae"] = 0
    finish(b.play(link, "main", first))
    assert getattr(first, "soul_link_to", None) is second
    hp2 = second.hp
    b.hurt(first, 6, b.hero, "spell")
    assert hp2 - second.hp == 3                                 # половина урона связанному


def test_fae_roar_variants():
    b, _ = hero_battle("elf")
    h = b.hero
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 2, h.cell[1]))
    foe.max_hp = foe.hp = 100
    roar = variant(b, "e_fae_roar", 0)
    b.hero.ds["fae"] = 6
    finish(b.play(roar, "main", h))
    assert foe.ds["vulnerable"] == 1

    b, _ = hero_battle("elf")
    h = b.hero
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.max_hp = foe.hp = 100
    cell = next((x for x in ((foe.cell[0] + 1, foe.cell[1]), (foe.cell[0], foe.cell[1] + 1),
                             (foe.cell[0] - 1, foe.cell[1])) if b.free(x)), None)
    assert cell is not None
    b.garden.spawn_plant("thorn_seed", cell, 0)
    roar = variant(b, "e_fae_roar", 1)
    b.hero.ds["fae"] = 0
    hp = foe.hp
    finish(b.play(roar, "main", h))
    assert hp - foe.hp >= 8                                     # рёв + сад

    b, _ = hero_battle("elf")
    h = b.hero
    foes = b.foes()[:2]
    for i, foe in enumerate(foes):
        put(b, foe, (h.cell[0] + 1, h.cell[1] + i))
    horror = variant(b, "e_fae_roar", 2)
    finish(b.play(horror, "main", h))
    assert all(f.ds["weak"] >= 1 and f.ds["stun"] for f in foes)

    b, _ = hero_battle("elf")
    h = b.hero
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    for extra in b.foes()[1:]:
        extra.alive = False
        extra.hp = 0
    echo = variant(b, "e_fae_roar", 3)
    b.hero.ds["fae"] = 0
    finish(b.play(echo, "main", h))
    assert b.hero.ds["fae"] >= 3 and len(b.hand) >= 1           # после рёва остался один враг

    b, _ = hero_battle("elf")
    h = b.hero
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.shield = 0
    sacrifice = variant(b, "e_fae_roar", 4)
    b.hero.ds["fae"] = 10
    hp = foe.hp
    finish(b.play(sacrifice, "main", h))
    assert hp - foe.hp == 10 and foe.ds["vulnerable"] == 2 and b.hero.ds["fae"] == 10
    assert any(c.cid == "e_fae_roar" for c in b.exhaust)


def test_every_attack_batch_insight_plays_without_errors():
    ids = ("e_moon_arrow", "e_sleep", "e_thorn_court", "e_fate_thread", "e_fae_roar")
    for cid in ids:
        for idx in range(5):
            b, _ = hero_battle("elf")
            b.energy = 9
            b.hero.ds["fae"] = 6
            plant(b)
            foe = b.foes()[0]
            put(b, foe, (b.hero.cell[0] + 1, b.hero.cell[1]))
            c = M.Card(cid, b.run.defs, picks=[idx])
            b.hand = [c]
            targets = b.targets(c, "main")
            assert targets, (cid, idx, c.name)
            finish(b.play(c, "main", targets[0]))
