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
    _, b = make_battle("merc", ["gm_veil_guard", "gm_veil_guard", "gm_veil_guard",
                                "gm_veil_guard", "gm_slam"], energy=12)
    hero, a = b.hero, solo(b)
    assert hero.ds["silver"] == 0
    for i in range(1, 5):
        play(b, "gm_veil_guard")
        assert hero.ds["silver"] == min(3, i)
    assert hero.shield == 20
    # body_slam: 3 + до 16 защиты = 19; Вуаль 3 даёт +60% = 30.
    slam_preview = b.damage_preview(held(b, "gm_slam"), "main")
    assert slam_preview == [30]
    play(b, "gm_slam", a)
    assert 100 - a.hp == slam_preview[0]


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
    _, b = make_battle("merc", ["gm_silver_edge", "gm_slam"], energy=6)
    hero, a = b.hero, solo(b)
    edge = held(b, "gm_silver_edge")
    hero.ds["silver"] = 1
    assert b.damage_preview(edge, "main") == [5]
    hero.ds["silver"] = 3
    assert b.damage_preview(edge, "main") == [11]
    play(b, "gm_silver_edge", a)
    assert (100 - a.hp, hero.ds["silver"]) == (11, 3)

    _, b = make_battle("merc", ["gm_blood_guard"], energy=4)
    hero, a = b.hero, solo(b)
    play(b, "gm_blood_guard", a)
    assert (a.ds["bleed"], hero.shield, hero.ds["silver"]) == (2, 4, 1)

    _, b = make_battle("merc", ["gm_fracture_ward"], energy=4)
    hero, a = b.hero, solo(b)
    a.ds["fracture"] = 1
    play(b, "gm_fracture_ward", a)
    assert (100 - a.hp, a.ds["fracture"], hero.shield, hero.ds["counter"], hero.ds["silver"]) == (3, 2, 4, 1, 1)

    _, b = make_battle("merc", ["gm_veil_step"], energy=4)
    hero = b.hero
    play(b, "gm_veil_step")
    assert (hero.shield, hero.ds["silver"]) == (3, 1)
    assert hero.ds["momentum"] >= 1

    _, b = make_battle("merc", ["gm_push_wave"], energy=4)
    hero, a = b.hero, solo(b)
    hero.ds["silver"] = 1
    play(b, "gm_push_wave", a)
    assert (100 - a.hp, hero.shield, hero.ds["silver"]) == (2, 3, 2)


def test_merc_roster_wave_distribution_and_veil_tag():
    cards = MC.CARDS
    assert len(cards) == 174
    assert Counter(d["type"] for d in cards.values()) == {"attack": 63, "skill": 91, "power": 20}
    assert Counter(d["rarity"] for d in cards.values()) == {1: 33, 2: 59, 3: 46, 4: 28, 5: 8}
    veil_cards = [cid for cid, d in cards.items() if "Вуаль" in M.card_tags(d)]
    assert len(veil_cards) >= 16
    assert M.lookup("Вуаль") and M.lookup("Вуаль", "g")
    for cid in ("gm_veil_guard", "gm_silver_surge", "gm_silver_verdict", "gm_veil_blessing"):
        c = M.Card(cid, cards)
        assert c.text("main") and c.d["main"].get("vfx") and c.cost >= 1
