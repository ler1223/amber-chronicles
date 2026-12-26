"""Тактический слой ИИ Рощи: выбор намерения, обход опасных клеток, фланг и стрелки."""
from deck.battle import finish
from sim.grid import cheb
from tests.test_grove_opposition import fight
from tests.test_grove_merc_hunter import put


def test_free_golem_prefers_clean_hit_over_charge_through_ally():
    b = fight(["free_golem", "slag_slave"])
    g, a = b.foes()
    put(b, a, (1, 3))
    b.choose_intent(g)
    assert g.intent["kind"] == "melee"
    assert g.intent["name"] == "Сокрушить"


def test_frost_shaman_attacks_instead_of_wasting_full_cycle():
    b = fight(["frost_shaman", "frost_wolf"])
    sh = b.foes()[0]
    b.choose_intent(sh)
    assert sh.intent["kind"] == "zone"
    assert sh.intent["name"] == "Стужа"
    assert b.hero.cell in sh.intent["cells"]


def test_ranged_enemy_shoots_when_row_volley_misses():
    b = fight(["poacher"])
    p = b.foes()[0]
    b.hero.hp = b.hero.max_hp = 900
    put(b, b.hero, (0, 3))
    spot = next(c for c in b.c.grid.cells
                if b.free(c, exclude=p) and c[1] != b.hero.cell[1]
                and 2 <= cheb(c, b.hero.cell) <= 5 and b.los(c, b.hero.cell))
    put(b, p, spot)
    p.cyc = 0                       # цикл начинается с залпа вдоль ряда, который не заденет героя
    b.choose_intent(p)
    assert p.intent["kind"] == "shot"
    assert p.intent["name"] == "Выстрел"


def test_melee_walks_around_fire_and_traps():
    b = fight(["raider"])
    u = b.foes()[0]
    b.hero.hp = b.hero.max_hp = 900
    put(b, b.hero, (0, 3))
    put(b, u, (2, 3))
    b.set_surface((1, 3), "fire")
    b.traps[(1, 4)] = 4
    b.choose_intent(u)
    path = b.enemy_move_to(u, lambda p: cheb(p, b.hero.cell) <= 1,
                           lambda p: cheb(p, b.hero.cell))
    assert path
    assert all(b.c.grid.get(p).hazard != "fire" and p not in b.traps for p in path)
    assert cheb(path[-1], b.hero.cell) <= 1


def test_melee_enemies_spread_to_different_sides_of_hero():
    b = fight(["raider", "raider", "raider"])
    b.hero.hp = b.hero.max_hp = 900
    foes = b.foes()
    for idx, cell in enumerate(((3, 3), (4, 3), (3, 4))):
        put(b, foes[idx], cell)
    for u in foes:
        b.choose_intent(u)
        finish(b.act(u))
        b.hero.hp = b.hero.max_hp
        b.hero.shield = 0
    cells = [u.cell for u in foes]
    assert all(cheb(c, b.hero.cell) <= 1 for c in cells), cells
    assert len({((c[0] > b.hero.cell[0]) - (c[0] < b.hero.cell[0]),
                 (c[1] > b.hero.cell[1]) - (c[1] < b.hero.cell[1])) for c in cells}) >= 2


def test_archer_seeks_safe_firing_spot_away_from_fire():
    b = fight(["poacher"])
    u = b.foes()[0]
    b.hero.hp = b.hero.max_hp = 900
    put(b, b.hero, (0, 3))
    put(b, u, (1, 3))                 # слишком близко для keep_range 3 и в клетке огня
    b.set_surface((1, 3), "fire")
    finish(b.take_firing_spot(u, 5))
    assert b.c.grid.get(u.cell).hazard != "fire"
    assert cheb(u.cell, b.hero.cell) >= 3
    assert cheb(u.cell, b.hero.cell) <= 5 and b.los(u.cell, b.hero.cell)


def test_every_enemy_intent_choice_is_from_its_own_moves():
    for ids in (["banshee"], ["skeleton_archer", "skeleton"], ["bog_hag", "raider"], ["free_golem"]):
        b = fight(ids)
        for u in b.foes():
            names = {m["name"] for m in u.edef.get("cycle", [])}
            if u.intent and u.intent.get("name") in names:
                assert u.intent["kind"] in {m["kind"] for m in u.edef["cycle"]}
