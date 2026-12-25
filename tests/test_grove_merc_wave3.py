"""Наёмник: волна 3 — Заряды, Тренировочный столб, выбор и контратаки CZN."""
from deck import model as M
from deck.battle import finish
from deck.relic_choice import RelicChoice
from sim.grid import cheb
from tests.test_grove_merc_hunter import held, make_battle, play, put


def drive(gen, choice=None):
    send = None
    while True:
        try:
            event = gen.send(send)
        except StopIteration:
            break
        if isinstance(event, RelicChoice):
            send = choice(event.options) if choice else event.options[0][1]
        else:
            send = None


def play_choice(b, cid, choice, target=None):
    card = held(b, cid)
    ts = b.targets(card, "main")
    assert ts, (cid, card.text("main"))
    drive(b.play(card, "main", target if target is not None else ts[0]), choice)


def free_near(b, cell, exclude=()):
    return next(p for p in b.c.grid.in_radius(cell, 1)
                if p != cell and p not in exclude and b.c.grid.get(p) is not None
                and b.c.grid.get(p).passable and b.free(p))


def wall_spot(b):
    for p, cell in b.c.grid.cells.items():
        if not cell.passable:
            continue
        wall = b.c.grid.get((p[0] + 1, p[1]))
        back = b.c.grid.get((p[0] - 1, p[1]))
        if wall is not None and not wall.passable and back is not None and b.free((p[0] - 1, p[1])):
            return p, (p[0] - 1, p[1])


def test_charges_up_down_and_energy_power():
    _, b = make_battle("merc", ["gm_warming_up", "gm_charge_energy"], energy=9)
    h = b.hero
    warming = held(b, "gm_warming_up")
    b.lead_discounts = {warming.uid}
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    before = len(b.hand)
    play(b, "gm_warming_up")
    assert (h.ds["charge"], len(b.hand)) == (2, before)             # скидка: ещё 1 Заряд и добор
    play(b, "gm_charge_energy")
    assert (h.ds["charge"], h.shield) == (2, 4)                     # 2 + 2 (кап 3) − 1 = 2
    assert any(c.cid == "gm_guard" for c in b.hand)

    _, b = make_battle("merc", ["gm_charge_energy_v", "gm_charge_energy"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.hp = a.max_hp = 100
    play(b, "gm_charge_energy_v")
    finish(b.start_player_turn())
    assert h.ds["charge"] == 1
    hp, energy = a.hp, b.energy
    play(b, "gm_charge_energy")                                    # тратит 1 Заряд → Сила бьёт рядом
    assert h.ds["charge"] == 2
    assert hp - a.hp == 4 and b.energy == energy


def test_power_charge_plants_post_and_feeding_bursts_it():
    _, b = make_battle("merc", ["gm_power_charge", "gm_strike", "gm_strike", "gm_guard"], energy=12)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (2, 4))
    a.hp = a.max_hp = 100
    cell = next(p for p in b.targets(held(b, "gm_power_charge"), "main") if cheb(p, a.cell) == 1)
    play(b, "gm_power_charge", cell)
    assert a.hp == 96
    assert b.field_tiles[cell] == ("post", 1)
    put(b, h, free_near(b, cell))
    put(b, a, free_near(b, cell, exclude=(h.cell,)))
    a.hp = a.max_hp = 100
    b.company.posts[cell] = 2
    b.field_tiles[cell] = ("post", 2)
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    before_hand = len(b.hand)
    drive(b.play(held(b, "gm_strike"), "main", a), lambda options: options[0][1])
    assert b.company.posts.get(cell) is None and b.field_tiles.get(cell) is None
    assert len(b.hand) == before_hand - 1                           # сыграл 1, скормил 1, добрал 1
    assert h.ds["charge"] == 3                                      # 1 от кормления + 2 от взрыва
    assert a.hp == 100 - 6 - 5 and a.ds["fracture"] == 2             # удар 6 + взрыв столба 5


def test_overpower_and_warming_iv_choices():
    _, b = make_battle("merc", ["gm_overpower_ii"], energy=9)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, z, (8, 8))
    play(b, "gm_overpower_ii")
    assert h.shield == 10 and a.ds["weak"] == 2 and z.ds["weak"] == 0

    _, b = make_battle("merc", ["gm_overpower_ii"], energy=9)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, z, (8, 8))
    play_choice(b, "gm_overpower_ii", lambda options: options[1][1])
    assert h.shield == 0 and a.ds["weak"] == 2 and z.ds["vulnerable"] == 1

    _, b = make_battle("merc", ["gm_warming_up_iv"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    play(b, "gm_warming_up_iv")
    assert (h.ds["charge"], h.ds["momentum"]) == (2, 2)

    _, b = make_battle("merc", ["gm_warming_up_iv", "gm_strike"], energy=9)
    h = b.hero
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    before = len(b.hand)
    play_choice(b, "gm_warming_up_iv", lambda options: options[1][1])
    assert h.ds["charge"] == 1 and len(b.hand) == before            # добор 1
    assert b.effective_cost(held(b, "gm_strike")) == 0              # 1 − 2


def test_frost_ice_and_wolves_counter_variants():
    _, b = make_battle("merc", ["gm_frost_charge_v"], energy=9)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, z, (4, 2))
    a.hp = a.max_hp = 100
    z.hp = z.max_hp = 100
    play(b, "gm_frost_charge_v")
    assert h.ds["counter"] == 2
    finish(b.counter_strike(a))
    assert a.hp <= 96 and z.hp <= 96 and a.ds["vulnerable"] == 2 and z.ds["vulnerable"] == 2

    _, b = make_battle("merc", ["gm_ice_fragment_v"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.hp = a.max_hp = 100
    card = held(b, "gm_ice_fragment_v")
    b.lead_discounts = {card.uid}
    play(b, "gm_ice_fragment_v")
    assert h.ds["counter"] == 3                                     # 2 + 1 со скидкой
    finish(b.counter_strike(a))
    assert a.ds["fracture"] == 1 and h.ds["silver"] == 1
    finish(b.counter_strike(a))
    assert h.ds["silver"] == 1                                      # Вуаль раз за ход

    _, b = make_battle("merc", ["gm_wolves_dome_v"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.hp = a.max_hp = 100
    play(b, "gm_wolves_dome_v")
    finish(b.start_player_turn())
    assert h.ds["counter"] == 2
    finish(b.counter_strike(a))
    assert h.ds["silver"] == 1 and a.hp <= 96


def test_anchor_tow_and_wind_charge_v():
    _, b = make_battle("merc", ["gm_anchor_tow", "gm_anchor_shot"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (4, 2))
    a.hp = a.max_hp = 100
    anchor = held(b, "gm_anchor_shot")
    play(b, "gm_anchor_tow", a)
    assert cheb(a.cell, h.cell) == 1 and a.ds["fracture"] == 1
    assert b.temper[anchor.uid] == 2 and h.ds["charge"] == 1

    _, b = make_battle("merc", ["gm_wind_charge_v"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    cell, back = wall_spot(b)
    put(b, h, back)
    put(b, a, cell)
    a.hp = a.max_hp = 100
    play(b, "gm_wind_charge_v")
    assert h.ds["charge"] == 1 and h.ds["momentum"] == 1
    assert a.hp < 100
