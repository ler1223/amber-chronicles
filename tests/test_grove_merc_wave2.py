"""Наёмник: волна 2 — активная трата Вуали, ветки Поединка, Лавина и клятва."""
from deck import model as M
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put


def wall_spot(b, hero=True):
    for p, cell in b.c.grid.cells.items():
        if not cell.passable:
            continue
        wall = b.c.grid.get((p[0] + 1, p[1]))
        back = b.c.grid.get((p[0] - 1, p[1]))
        if wall is not None and not wall.passable and back is not None and b.free((p[0] - 1, p[1])):
            return p, (p[0] - 1, p[1])
    return None


def test_veil_cards_spend_existing_veil_for_control():
    # Серебряный рубеж без Вуали просто даёт 4 защиты и копит 1 Вуаль
    _, b = make_battle("merc", ["gm_veil_hold"], energy=4)
    hero = b.hero
    foe = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    p = next(p for p in b.c.grid.in_radius(hero.cell, 1)
             if p != hero.cell and b.c.grid.get(p) is not None and b.c.grid.get(p).passable and b.free(p))
    put(b, foe, p)
    start = foe.cell
    play(b, "gm_veil_hold")
    assert (hero.shield, hero.ds["silver"], foe.cell) == (4, 1, start)

    # С Вуалью до карты — тратит 1 и толкает соседа
    _, b = make_battle("merc", ["gm_veil_hold"], energy=4)
    hero = b.hero
    foe = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    p = next(p for p in b.c.grid.in_radius(hero.cell, 1)
             if p != hero.cell and b.c.grid.get(p) is not None and b.c.grid.get(p).passable and b.free(p))
    put(b, foe, p)
    start = foe.cell
    hero.ds["silver"] = 1
    play(b, "gm_veil_hold")
    assert foe.cell != start and hero.ds["silver"] == 1

    # Серебряный оберег: снятие дебаффа даёт Вуаль и карту
    _, b = make_battle("merc", ["gm_veil_cleanse"], energy=4)
    hero = b.hero
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    hero.ds["weak"] = 2
    hero.ds["vulnerable"] = 2
    play(b, "gm_veil_cleanse")
    assert not hero.ds["weak"] and not hero.ds["vulnerable"]
    assert hero.ds["silver"] == 2 and any(c.cid == "gm_guard" for c in b.hand)


def test_duelist_duel_and_crowd_branches():
    # Один на один: ещё 4 урона и контратака
    _, b = make_battle("merc", ["gm_duelist"], energy=4)
    hero = b.hero
    foe = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    p = next(p for p in b.c.grid.in_radius(hero.cell, 1)
             if p != hero.cell and b.c.grid.get(p) is not None and b.c.grid.get(p).passable and b.free(p))
    put(b, foe, p)
    foe.hp = foe.max_hp = 100
    play(b, "gm_duelist", foe)
    assert 100 - foe.hp == 8 and hero.ds["counter"] == 1

    # В окружении: толчок 2 и добор
    _, b = make_battle("merc", ["gm_duelist"], energy=4)
    hero = b.hero
    foes = b.foes()
    cells = [p for p in b.c.grid.in_radius(hero.cell, 1)
             if p != hero.cell and b.c.grid.get(p) is not None and b.c.grid.get(p).passable and b.free(p)]
    for f, p in zip(foes, cells):
        put(b, f, p)
    target = foes[0]
    target.hp = target.max_hp = 100
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    start = target.cell
    play(b, "gm_duelist", target)
    assert 100 - target.hp >= 4 and target.cell != start
    assert any(c.cid == "gm_guard" for c in b.hand) and hero.ds["counter"] == 0


def test_silver_verdict_splash_and_refund():
    _, b = make_battle("merc", ["gm_silver_verdict"], energy=6)
    hero = b.hero
    a, c = b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    spots = [p for p in b.c.grid.in_radius(hero.cell, 2)
             if p != hero.cell and b.c.grid.get(p) is not None and b.c.grid.get(p).passable and b.free(p)]
    put(b, a, spots[0])
    q = next(p for p in b.c.grid.in_radius(a.cell, 1)
             if p != a.cell and b.c.grid.get(p) is not None and b.c.grid.get(p).passable and b.free(p))
    put(b, c, q)
    a.hp = a.max_hp = 10
    c.hp = c.max_hp = 100
    hero.ds["silver"] = 2
    play(b, "gm_silver_verdict", a)
    assert not a.alive and c.hp == 100 - 8
    assert hero.ds["silver"] == 1


def test_avalanche_collision_and_iron_oath():
    _, b = make_battle("merc", ["gm_avalanche"], energy=6)
    hero = b.hero
    foe = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    spot = wall_spot(b)
    assert spot
    cell, back = spot
    put(b, foe, cell)
    put(b, hero, back)
    foe.hp = foe.max_hp = 100
    play(b, "gm_avalanche", foe.cell)
    assert foe.ds["fracture"] == 2 and foe.hp < 94

    _, b = make_battle("merc", ["gm_iron_oath"], energy=6)
    hero = b.hero
    foes = b.foes()
    cells = [p for p in b.c.grid.in_radius(hero.cell, 1)
             if p != hero.cell and b.c.grid.get(p) is not None and b.c.grid.get(p).passable and b.free(p)]
    for f, p in zip(foes, cells):
        put(b, f, p)
    hero.ds["silver"] = 3
    play(b, "gm_iron_oath")
    assert hero.shield == 8 + 9 and hero.ds["counter"] == 3 and hero.ds["silver"] == 0
    assert all(f.ds["stun"] for f in foes)
