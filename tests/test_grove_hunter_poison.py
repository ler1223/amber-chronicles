"""Охотница: Яд вскипает на 5+, растёт от выстрелов и активируется картами."""
from deck import model as M
from grove import hunter_cards as HC
from grove.forecast import forecast_play
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put


def solo(b, pos=(4, 2)):
    a = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, a, pos)
    a.max_hp = a.hp = 100
    a.shield = 0
    return a


def test_poison_bursts_at_five_and_shots_grow_it():
    _, b = make_battle("hunter", ["gh_venom_shot", "gh_venom_shot"], energy=6)
    a = solo(b)
    play(b, "gh_venom_shot", a)
    assert (100 - a.hp, a.ds["poison"]) == (2, 2)
    play(b, "gh_venom_shot", a)
    assert (100 - a.hp, a.ds["poison"]) == (6, 5)

    # 5 стаков вскипают: двойной урон мимо защиты, затем половина стаков.
    a.hp, a.shield = 100, 10
    finish(b.tick_start(a))
    assert (a.hp, a.shield, a.ds["poison"]) == (90, 10, 2)

    # До 5 стаков яд тикает обычно и теряет 1 стак.
    a.hp, a.shield, a.ds["poison"] = 100, 10, 4
    finish(b.tick_start(a))
    assert (a.hp, a.shield, a.ds["poison"]) == (96, 10, 3)

    # Попадание выстрела по отравленному добавляет +1 Яд.
    _, b = make_battle("hunter", ["gh_shot"], energy=3)
    a = solo(b)
    a.ds["poison"] = 2
    hp = a.hp
    play(b, "gh_shot", a)
    assert (hp - a.hp, a.ds["poison"]) == (5, 3)

    # Вирулентность усиливает рост до +2 Яда за выстрел.
    _, b = make_battle("hunter", ["gh_virulence", "gh_shot"], energy=5)
    a = solo(b)
    play(b, "gh_virulence")
    assert [c.cid for c in b.powers] == ["gh_virulence"]
    a.ds["poison"] = 2
    play(b, "gh_shot", a)
    assert a.ds["poison"] == 4


def test_poison_catalysts_cleanse_and_mark_bridge():
    _, b = make_battle("hunter", ["gh_corrode"], energy=4)
    a = solo(b)
    a.ds["poison"] = 4
    a.shield = 10
    play(b, "gh_corrode", a)
    assert (100 - a.hp, a.shield, a.ds["poison"]) == (8, 10, 0)

    _, b = make_battle("hunter", ["gh_antidote"], energy=4)
    a = solo(b)
    a.ds["poison"] = 3
    play(b, "gh_antidote", a)
    assert (b.hero.shield, a.ds["poison"]) == (10, 0)

    _, b = make_battle("hunter", ["gh_scope", "gh_infect_mark"], energy=6)
    a = solo(b)
    play(b, "gh_scope", a)
    assert a.ds["mark"] == 3
    play(b, "gh_infect_mark", a)
    assert (a.ds["mark"], a.ds["poison"]) == (0, 6)


def test_poison_bleed_chain_and_area_bridges():
    _, b = make_battle("hunter", ["gh_septic_shot", "gh_septic_shot"], energy=6)
    a = solo(b)
    play(b, "gh_septic_shot", a)
    assert (100 - a.hp, a.ds["bleed"], a.ds["poison"]) == (2, 1, 1)
    play(b, "gh_septic_shot", a)
    assert (100 - a.hp, a.ds["bleed"], a.ds["poison"]) == (8, 2, 3)

    _, b = make_battle("hunter", ["gh_toxin", "gh_venom_shot", "gh_venom_chain"], energy=8)
    a, c = b.foes()
    play(b, "gh_toxin", a)
    play(b, "gh_venom_shot", c)
    assert "gh_venom_chain" in [x.cid for x in b.used]
    assert a.ds["poison"] + c.ds["poison"] == 8

    _, b = make_battle("hunter", ["gh_plague_cloud"], energy=4)
    a, c = b.foes()
    for f in b.foes()[2:]:
        f.alive = False
    put(b, b.hero, (2, 3))
    put(b, a, (1, 2))
    put(b, c, (1, 3))
    play(b, "gh_plague_cloud", (1, 2))
    assert (a.ds["poison"], a.ds["weak"], c.ds["poison"], c.ds["weak"]) == (2, 1, 2, 1)

    _, b = make_battle("hunter", ["gh_epidemic"], energy=4)
    a, c = b.foes()
    for f in b.foes()[2:]:
        f.alive = False
    put(b, a, (2, 2))
    put(b, c, (2, 3))
    a.ds["poison"] = 5
    play(b, "gh_epidemic", a)
    assert (a.ds["poison"], c.ds["poison"]) == (6, 2)


def test_toxic_toll_and_poison_forecast():
    _, b = make_battle("hunter", ["gh_toxic_toll"], energy=4)
    a = solo(b)
    a.ds["poison"] = 5
    play(b, "gh_toxic_toll", a)
    assert (100 - a.hp, a.ds["poison"]) == (7, 6)

    _, b = make_battle("hunter", ["gh_corrode"], energy=4)
    a = solo(b)
    a.ds["poison"] = 4
    effects = {}
    preview = forecast_play(b, held(b, "gh_corrode"), "main", a, effects=effects)
    assert preview[b.c.units.index(a)][0] == 8 and a.ds["poison"] == 4
    assert (b.c.units.index(a), "Яд", -4) in effects["status"]


def test_poison_tag_and_new_cards_are_registered():
    assert "Яд" in M.card_tags(HC.CARDS["gh_corrode"])
    assert "Яд" in M.card_tags(HC.CARDS["gh_antidote"])
    assert "Цепочка" in M.card_tags(HC.CARDS["gh_venom_chain"])
    assert len(HC.CARDS) == 91
    assert {"gh_corrode", "gh_epidemic", "gh_virulence", "gh_antidote"} <= set(HC.CARDS)
