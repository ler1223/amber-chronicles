"""Пересмотр печатей Наёмника 25.12.2026: переработки, новые печати, редкости."""
from deck import model as M
from deck.battle import finish
from grove import merc_cards as MC
from grove.run import Journey, SEALS
from sim.grid import cheb
from tests.test_grove_merc_hunter import make_battle, play, held, put


def damage_events(b, unit=None, kind=None):
    out = [e for e in b.c.events if e.get("t") == "damage"]
    if unit is not None:
        out = [e for e in out if e["unit"] is unit]
    if kind is not None:
        out = [e for e in out if e["kind"] == kind]
    return out


def test_seal_pool_counts_and_rarities():
    assert len(MC.SEALS) == 51
    assert sum(1 for key in MC.SEALS if MC.SEALS[key][0] == 1) == 7
    assert MC.SEALS["gm_s_riposte"][0] == 1
    assert MC.SEALS["gm_s_crack"][0] == 1
    assert MC.SEALS["gm_s_shove"][0] == 1
    for key in ("gm_s_token_double", "gm_s_order_charge", "gm_s_series_finish",
                "gm_s_flip_return", "gm_s_veil_shell", "gm_s_veil_hit", "gm_s_charge_edge",
                "gm_s_strength_fury", "gm_s_charge_spark"):
        assert key in MC.SEALS and key in SEALS
    j = Journey(None, 5, "merc")
    j.cleared = {1, 2, 3}
    j.start(4)
    defs = j.run.defs
    assert len([c for c in MC.CARDS if MC.fits(M.Card(c, defs), "gm_s_token_double")]) == 6
    assert len([c for c in MC.CARDS if MC.fits(M.Card(c, defs), "gm_s_order_charge")]) == 17
    assert len([c for c in MC.CARDS if MC.fits(M.Card(c, defs), "gm_s_flip_return")]) == 6


def test_reworked_attack_and_move_seals():
    j, b = make_battle("merc", ["gm_step"], marks={"gm_step": ["gm_s_charge_guard"]})
    c = held(b, "gm_step")
    target = next(t for t in b.targets(c, "main") if cheb(t, b.hero.cell) >= 2)
    play(b, "gm_step", target)
    assert b.hero.ds["charge"] == 1

    j, b = make_battle("merc", ["gm_step"], energy=9, momentum=4,
                       marks={"gm_step": ["gm_s_burst"]})
    b.draw_pile.extend(M.Card("gm_guard", b.run.defs) for _ in range(3))
    c = held(b, "gm_step")
    before = len(b.hand)
    target = next(t for t in b.targets(c, "main") if cheb(t, b.hero.cell) >= 2)
    play(b, "gm_step", target)
    assert len(b.hand) == before - 1 + 2                      # ушла карта, пришли две

    j, b = make_battle("merc", ["gm_step"], marks={"gm_step": ["gm_s_no_stop"]})
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    c = held(b, "gm_step")
    start = a.cell
    target = None
    for p in b.targets(c, "main"):
        if cheb(p, a.cell) != 1:
            continue
        dx = (1 if a.cell[0] > p[0] else -1 if a.cell[0] < p[0] else 0)
        dy = (1 if a.cell[1] > p[1] else -1 if a.cell[1] < p[1] else 0)
        behind = (a.cell[0] + dx, a.cell[1] + dy)
        if b.free(behind, exclude=a) and behind != p:
            target = p
            break
    assert target is not None
    play(b, "gm_step", target)
    assert a.cell != start


def test_token_double_order_flip_and_charge_spark():
    j, b = make_battle("merc", ["gm_crimson_rite"], marks={"gm_crimson_rite": ["gm_s_token_double"]})
    play(b, "gm_crimson_rite")
    assert sum(c.cid == "gm_tok_hit" for c in b.hand) == 3

    j, b = make_battle("merc", ["gm_drill_1", "gm_strike"], energy=9,
                       marks={"gm_drill_1": ["gm_s_order_charge"]})
    assert "Выполнив Приказ" in held(b, "gm_drill_1").text("main")
    play(b, "gm_drill_1")
    play(b, "gm_strike", b.foes()[0])
    assert b.hero.ds["charge"] == 2 and b.hero.ds["momentum"] == 1

    j, b = make_battle("merc", ["gm_windup", "gm_warmup"], energy=9,
                       marks={"gm_windup": ["gm_s_flip_return"]})
    play(b, "gm_windup")
    play(b, "gm_warmup")
    assert b.hero.shield == 6 and b.hero.ds["charge"] == 1

    j, b = make_battle("merc", ["gm_breath"], marks={"gm_breath": ["gm_s_flip_return"]})
    play(b, "gm_breath")
    assert b.hero.shield == 6 and b.hero.ds["charge"] == 1

    j, b = make_battle("merc", ["gm_guard"], marks={"gm_guard": ["gm_s_charge_spark"]})
    play(b, "gm_guard")
    assert b.hero.ds["charge"] == 1
    j, b = make_battle("merc", ["gm_guard"], energy=9, marks={"gm_guard": ["gm_s_charge_spark"]})
    b.hero.ds["charge"] = 1
    play(b, "gm_guard")
    assert b.hero.ds["charge"] == 1                             # уже есть Заряд — не копится


def test_resource_spend_seals_and_hits():
    j, b = make_battle("merc", ["gm_guard"], marks={"gm_guard": ["gm_s_veil_shell"]})
    b.hero.ds["silver"] = 1
    play(b, "gm_guard")
    assert b.hero.shield == 9                                  # 5 база + 4 за Вуаль
    # +1 Вуаль за каждое получение защиты (Стойка), поэтому 0+2

    j, b = make_battle("merc", ["gm_strike"], marks={"gm_strike": ["gm_s_veil_hit"]})
    b.hero.ds["silver"] = 1
    foe = b.foes()[0]
    play(b, "gm_strike", foe)
    assert 100 - foe.hp == 12 and b.hero.ds["silver"] == 0
    assert [e["multi"] for e in damage_events(b, foe, "melee")] == [(1, 2), (2, 2)]

    j, b = make_battle("merc", ["gm_strike"], marks={"gm_strike": ["gm_s_charge_edge"]})
    b.hero.ds["charge"] = 1
    foe = b.foes()[0]
    play(b, "gm_strike", foe)
    assert 100 - foe.hp == 9 and b.hero.ds["charge"] == 0

    j, b = make_battle("merc", ["gm_strike"], marks={"gm_strike": ["gm_s_strength_fury"]})
    b.hero.ds["strength"] = 2
    foe = b.foes()[0]
    play(b, "gm_strike", foe)
    assert 100 - foe.hp == 16                                  # два удара по 6 + 2 Мощи

    j, b = make_battle("merc", ["gm_strike", "gm_strike", "gm_strike"])
    foe = b.foes()[0]
    cards = [c for c in b.hand if c.cid == "gm_strike"]
    j.marks = {cards[2].uid: [{"key": "gm_s_series_finish", "partner": None}]}
    j.refresh_pyro()
    cards = [c for c in b.hand if c.cid == "gm_strike"]
    for card in cards:
        finish(b.play(card, "main", foe))
    assert 100 - foe.hp == 24                                  # 6 + 6 + (6 × 2)


def test_push_collision_spread_and_ruin_seals():
    j, b = make_battle("merc", ["gm_ram"], marks={"gm_ram": ["gm_s_scatter", "gm_s_crush_push"]})
    h, a, z = b.hero, b.foes()[0], b.foes()[1]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (1, 2))
    put(b, a, (2, 2))
    put(b, z, (4, 2))
    play(b, "gm_ram", a)
    assert 100 - a.hp == 9 and 100 - z.hp == 6                 # таран 3 + столкновение 3 + разброс 3 / столкновение 3 + разброс 3
    assert a.ds["fracture"] == 2 and z.ds["fracture"] == 1

    j, b = make_battle("merc", ["gm_strike"], marks={"gm_strike": ["gm_s_first_break"]})
    h, a, z = b.hero, b.foes()[0], b.foes()[1]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (1, 2))
    put(b, a, (2, 2))
    put(b, z, (3, 2))
    a.ds["fracture"] = 2
    play(b, "gm_strike", a)
    assert a.ds["fracture"] == 2 and z.ds["fracture"] == 1

    j, b = make_battle("merc", ["gm_strike"], marks={"gm_strike": ["gm_s_ruin"]})
    h, a, z = b.hero, b.foes()[0], b.foes()[1]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (1, 2))
    put(b, a, (2, 2))
    put(b, z, (3, 2))
    a.ds["fracture"] = 3
    play(b, "gm_strike", a)
    assert 100 - a.hp == 18 and 100 - z.hp == 12
    assert b.hero.shield == 4 and a.ds["fracture"] == 3


def test_execute_blood_seal_and_double_counter():
    j, b = make_battle("merc", ["gm_strike"], energy=9, marks={"gm_strike": ["gm_s_execute"]})
    a = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    a.hp, a.max_hp = 10, 100
    play(b, "gm_strike", a)
    assert not a.alive and b.energy == 9                       # 9 − 1 за карту + 1 за добивание

    j, b = make_battle("merc", ["gm_strike"], marks={"gm_strike": ["gm_s_blood_seal"]})
    a = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    a.ds["bleed"] = 4
    play(b, "gm_strike", a)
    assert 100 - a.hp == 10 and a.ds["bleed"] == 2

    j, b = make_battle("merc", ["gm_guard"], shield=15, marks={"gm_guard": ["gm_s_double"]})
    play(b, "gm_guard")
    assert b.hero.ds["counter"] == 2 and b.hero.ds.get("counter_aoe_turn") == b.turn
