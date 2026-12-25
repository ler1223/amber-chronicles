"""Наёмник: Серебряная вуаль копится от защиты и усиливает атаки от защиты."""
from collections import Counter

from deck import model as M
from grove import merc_cards as MC
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put


def solo(b, pos=None):
    hero = b.hero
    a = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, a, pos or (hero.cell[0] + 1, hero.cell[1]))
    a.max_hp = a.hp = 100
    a.shield = 0
    return a


def test_silver_veil_stacks_and_boosts_shield_attacks():
    _, b = make_battle("merc", ["gm_guard", "gm_guard", "gm_guard",
                                "gm_guard", "gm_slam"], energy=12)
    hero, a = b.hero, solo(b)
    assert hero.ds["silver"] == 0
    for i in range(1, 5):
        play(b, "gm_guard")
        assert hero.ds["silver"] == min(3, i)
    assert hero.shield == 20
    # body_slam: 3 + до 16 защиты = 19; Вуаль 3 даёт +60% = 30.
    slam_preview = b.damage_preview(held(b, "gm_slam"), "main")
    assert slam_preview == [30]
    play(b, "gm_slam", a)
    assert 100 - a.hp == slam_preview[0]


def test_veil_guard_spends_existing_veil_for_counter():
    _, b = make_battle("merc", ["gm_veil_guard", "gm_veil_guard"], energy=4)
    hero = b.hero
    play(b, "gm_veil_guard")
    assert (hero.shield, hero.ds["silver"], hero.ds["counter"]) == (4, 1, 0)
    play(b, "gm_veil_guard")
    assert (hero.shield, hero.ds["silver"], hero.ds["counter"]) == (12, 1, 1)


def test_silver_surge_and_blessing_consume_veil():
    _, b = make_battle("merc", ["gm_silver_surge", "gm_veil_blessing", "gm_slam"], energy=8)
    hero, a = b.hero, solo(b)
    hero.ds["silver"] = 3
    play(b, "gm_silver_surge")
    assert (100 - a.hp, hero.ds["silver"]) == (16, 0)

    hero.ds["silver"] = 2
    shield = hero.shield
    play(b, "gm_veil_blessing")
    assert (hero.shield - shield, hero.ds["silver"]) == (6, 0)


def test_silver_conditions_bridges_and_other_schools():
    _, b = make_battle("merc", ["gm_silver_edge"], energy=4)
    hero, a = b.hero, solo(b)
    hero.ds["silver"] = 1
    play(b, "gm_silver_edge", a)
    assert (100 - a.hp, a.ds["fracture"], hero.ds["silver"]) == (4, 1, 0)

    _, b = make_battle("merc", ["gm_blood_guard"], energy=4)
    hero, a = b.hero, solo(b)
    hero.ds["silver"] = 1
    play(b, "gm_blood_guard", a)
    assert (a.ds["bleed"], hero.shield, hero.ds["counter"], hero.ds["silver"]) == (4, 4, 1, 1)

    _, b = make_battle("merc", ["gm_fracture_ward"], energy=4)
    hero, a = b.hero, solo(b)
    a.ds["fracture"] = 1
    play(b, "gm_fracture_ward", a)
    assert (100 - a.hp, a.ds["fracture"], hero.shield, hero.ds["counter"], hero.ds["silver"]) == (3, 3, 4, 1, 1)

    _, b = make_battle("merc", ["gm_veil_step"], energy=4)
    hero = b.hero
    far = [(9, 5), (9, 4), (9, 3), (9, 2)]
    for f, p in zip(b.foes(), far):
        if b.free(p):
            put(b, f, p)
    adjacent = any(abs(f.cell[0] - hero.cell[0]) <= 1 and abs(f.cell[1] - hero.cell[1]) <= 1
                   for f in b.foes() if f.alive)
    play(b, "gm_veil_step")
    assert hero.ds["momentum"] >= 1
    assert hero.ds["silver"] == (1 if adjacent else 0)

    _, b = make_battle("merc", ["gm_push_wave"], energy=4)
    hero, a = b.hero, solo(b)
    spot = None
    for p, cell in b.c.grid.cells.items():
        if not cell.passable:
            continue
        wall = b.c.grid.get((p[0] + 1, p[1]))
        back = b.c.grid.get((p[0] - 1, p[1]))
        if wall is not None and not wall.passable and back is not None and b.free((p[0] - 1, p[1])):
            spot = (p, (p[0] - 1, p[1]))
            break
    assert spot
    put(b, a, spot[0])
    put(b, hero, spot[1])
    a.hp = a.max_hp = 100
    hero.ds["silver"] = 1
    play(b, "gm_push_wave", a)
    # 2 урона + 3 от столкновения; блок 3 даёт защиту и ещё 1 Вуаль
    assert (100 - a.hp, hero.shield, hero.ds["silver"]) == (5, 3, 2)


def test_merc_roster_wave_distribution_and_veil_tag():
    cards = MC.CARDS
    assert len(cards) == 205
    assert Counter(d["type"] for d in cards.values()) == {"attack": 68, "skill": 111, "power": 26}
    assert Counter(d["rarity"] for d in cards.values()) == {1: 33, 2: 63, 3: 57, 4: 43, 5: 9}
    assert Counter(d["rarity"] for d in (c for cid, c in cards.items() if cid in MC.pool_ids())) == {
        1: 27, 2: 46, 3: 48, 4: 37, 5: 8}
    veil_cards = [cid for cid, d in cards.items() if "Вуаль" in M.card_tags(d)]
    assert len(veil_cards) >= 16
    assert M.lookup("Вуаль") and M.lookup("Вуаль", "g")
    for cid in ("gm_veil_guard", "gm_silver_surge", "gm_silver_verdict", "gm_veil_blessing"):
        c = M.Card(cid, cards)
        assert c.text("main") and c.d["main"].get("vfx") and c.cost >= 1
