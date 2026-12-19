"""Охотница в Роще: возврат цепочек/резонанса и разные роли атак."""
from deck import model as M
from deck.battle import finish
from grove import hunter_cards as HC
from tests.test_grove_merc_hunter import held, make_battle, play, put


def hunter_battle(cards, **kw):
    return make_battle("hunter", cards, energy=30, **kw)[1]


def test_new_hunter_attacks_exist_and_have_roles():
    expected = {
        "gh_echo_shot", "gh_echo_chase", "gh_echo_second", "gh_echo_third",
        "gh_echo_volley", "gh_echo_final", "gh_pierce_line", "gh_volley_fan",
        "gh_final_verdict", "gh_mark_heart", "gh_bleed_shot", "gh_evade_shot",
    }
    assert expected <= set(HC.CARDS)
    assert all(HC.CARDS[cid]["type"] == "attack" for cid in expected)
    assert len(HC.CARDS) == 75
    for cid in expected:
        c = M.Card(cid, HC.CARDS)
        assert c.cost >= 1 and c.base["ill"][0] and c.d["main"].get("vfx")


def test_echo_chain_auto_plays_from_hand():
    b = hunter_battle(["gh_shot", "gh_shot", "gh_echo_shot"])
    a, c = b.foes()[:2]
    play(b, "gh_shot", a)
    play(b, "gh_shot", c)
    assert "gh_echo_shot" in [x.cid for x in b.used]

    b = hunter_battle(["gh_mark_shot", "gh_chase_shot", "gh_echo_chase"])
    a, c = b.foes()[:2]
    b.hero.ds["hunt"] = 2
    play(b, "gh_mark_shot", a)
    play(b, "gh_chase_shot", c)
    assert "gh_echo_chase" in [x.cid for x in b.used]

    b = hunter_battle(["gh_mark_shot", "gh_scope", "gh_echo_second"])
    a, c = b.foes()[:2]
    play(b, "gh_mark_shot", a)
    play(b, "gh_scope", c)
    assert "gh_echo_second" in [x.cid for x in b.used]

    b = hunter_battle(["gh_aim", "gh_aim", "gh_echo_third"], focus=True)
    play(b, "gh_aim")
    play(b, "gh_aim")
    assert "gh_echo_third" in [x.cid for x in b.used]

    b = hunter_battle(["gh_echo_shot", "gh_echo_chase", "gh_echo_final"])
    a, c = b.foes()[:2]
    play(b, "gh_echo_shot", a)
    play(b, "gh_echo_chase", c)
    assert "gh_echo_final" in [x.cid for x in b.used]


def test_echo_volley_repeats_on_shot_resonance():
    b = hunter_battle(["gh_shot", "gh_shot", "gh_echo_volley"])
    a, c = b.foes()[:2]
    play(b, "gh_shot", a)
    play(b, "gh_shot", c)
    hp = a.hp
    play(b, "gh_echo_volley", a)
    assert hp - a.hp == 8


def test_piercing_line_and_area_volley_roles():
    b = hunter_battle(["gh_pierce_line"])
    h, a, c = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    row = h.cell[1]
    cells = [p for p in sorted(b.c.grid.cells)
             if p[1] == row and p[0] > h.cell[0] and b.c.grid.get(p).passable and b.free(p)]
    put(b, a, cells[0])
    put(b, c, cells[1])
    finish(b.play(held(b, "gh_pierce_line"), "main", a))
    assert (a.hp, c.hp) == (95, 95) and a.ds["bleed"] == c.ds["bleed"] == 2

    b = hunter_battle(["gh_volley_fan"])
    h, a, c = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 3))
    put(b, a, (1, 2))
    put(b, c, (1, 3))
    a.ds["mark"] = 1
    finish(b.play(held(b, "gh_volley_fan"), "main", (1, 2)))
    assert (a.hp, c.hp) == (93, 96) and a.ds["mark"] == c.ds["mark"] == 0


def test_finisher_mark_spend_bleed_and_evasion_roles():
    for hp, mark, loss in ((99, 0, 4), (40, 0, 10), (99, 2, 10), (40, 2, 16)):
        b = hunter_battle(["gh_final_verdict"])
        h, a = b.hero, b.foes()[0]
        for f in b.foes()[1:]:
            f.alive = False
        put(b, h, (2, 2))
        put(b, a, (4, 2))
        a.max_hp, a.hp, a.ds["mark"] = 99, hp, mark
        finish(b.play(held(b, "gh_final_verdict"), "main", a))
        assert hp - a.hp == loss and a.ds["mark"] == 0

    for marks, loss in ((0, 2), (2, 8), (3, 11)):
        b = hunter_battle(["gh_mark_heart"])
        h, a = b.hero, b.foes()[0]
        for f in b.foes()[1:]:
            f.alive = False
        put(b, h, (2, 2))
        put(b, a, (4, 2))
        a.max_hp, a.hp, a.ds["mark"] = 99, 99, marks
        finish(b.play(held(b, "gh_mark_heart"), "main", a))
        assert 99 - a.hp == loss and a.ds["mark"] == 0

    for bleed, loss, after in ((0, 3, 2), (2, 8, 4)):
        b = hunter_battle(["gh_bleed_shot"])
        h, a = b.hero, b.foes()[0]
        for f in b.foes()[1:]:
            f.alive = False
        put(b, h, (2, 2))
        put(b, a, (4, 2))
        a.max_hp, a.hp, a.ds["bleed"] = 99, 99, bleed
        finish(b.play(held(b, "gh_bleed_shot"), "main", a))
        assert 99 - a.hp == loss and a.ds["bleed"] == after

    b = hunter_battle(["gh_evade_shot"])
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    h.ds["evasion"] = 1
    put(b, h, (2, 2))
    put(b, a, (4, 2))
    a.max_hp, a.hp = 99, 99
    finish(b.play(held(b, "gh_evade_shot"), "main", a))
    assert 99 - a.hp == 11 and h.ds["evasion"] == 0 and a.ds["stun"]
