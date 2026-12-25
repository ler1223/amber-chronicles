"""Наёмник с Якорем (Haru) и Охотница с Путами (Chizuru)."""
from deck import model as M
from deck.battle import finish
from sim.grid import cheb
from tests.test_grove_merc_hunter import held, make_battle, put


def test_anchor_grows_buffs_calls_and_caps():
    j, b = make_battle("merc", ["gm_anchor_shot", "gm_anchor_lift", "gm_anchor_call", "gm_anchor_tow"],
                       energy=15)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 200
    anchor = held(b, "gm_anchor_shot")
    assert b.damage_preview(anchor, "main") == [7]
    finish(b.play(anchor, "main", foe))
    assert foe.hp == 193 and b.temper[anchor.uid] == 2

    finish(b.play(held(b, "gm_anchor_lift"), "main", h))
    assert b.temper[anchor.uid] == 4 and h.shield >= 3

    finish(b.play(held(b, "gm_anchor_call"), "main", h))
    assert anchor in b.hand
    assert b.damage_preview(anchor, "main") == [11]
    hp = foe.hp
    finish(b.play(anchor, "main", foe))
    assert hp - foe.hp == 11 and b.temper[anchor.uid] == 6

    for pile in (b.used, b.discard):
        if anchor in pile:
            pile.remove(anchor)
    b.receive_card(anchor)
    b.temper[anchor.uid] = 19
    b.energy = 15
    hp = foe.hp
    finish(b.play(anchor, "main", foe))
    assert hp - foe.hp == 26 and b.temper[anchor.uid] == 20


def test_anchor_tow_pulls_and_fractures():
    j, b = make_battle("merc", ["gm_anchor_tow"], energy=9)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (2, 5))
    foe.hp = foe.max_hp = 100
    card = held(b, "gm_anchor_tow")
    assert foe in b.targets(card, "main")
    finish(b.play(card, "main", foe))
    assert cheb(foe.cell, h.cell) == 1 and foe.ds["fracture"] >= 1


def test_chizuru_bind_payoffs_and_empower():
    j, b = make_battle("hunter", ["gh_chizuru_shackles", "gh_chizuru_oni",
                                  "gh_chizuru_shadow", "gh_chizuru_eclipse"], energy=15)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 100
    finish(b.play(held(b, "gh_chizuru_shackles"), "main", foe))
    assert foe.hp == 97 and foe.ds["bind"] == 2
    finish(b.play(held(b, "gh_chizuru_oni"), "main", foe))
    assert foe.hp == 93 and foe.ds["bind"] == 3
    assert any(key[1] == "bind" for key in (h.ds.get("card_damage_buffs") or {}))
    shadow = held(b, "gh_chizuru_shadow")
    hp = foe.hp
    finish(b.play(shadow, "main", foe))
    assert hp - foe.hp == 2 + 2 * 3 + 4
    assert foe.ds["bind"] == 0


def test_chizuru_eclipse_binds_area_and_cap():
    j, b = make_battle("hunter", ["gh_chizuru_eclipse"], energy=9)
    h, foes = b.hero, b.foes()
    for f in foes[2:]:
        f.alive = False
    first, second = foes[:2]
    for f in (first, second):
        f.hp = f.max_hp = 100
        f.ds["bind"] = 9       # проверка потолка 10
    put(b, h, (2, 2))
    put(b, first, (3, 3))
    put(b, second, (3, 4))
    card = held(b, "gh_chizuru_eclipse")
    cells = [p for p in b.targets(card, "main")
             if cheb(p, first.cell) <= 1 and cheb(p, second.cell) <= 1]
    assert cells
    finish(b.play(card, "main", cells[0]))
    assert first.ds["bind"] == 10 and second.ds["bind"] == 10
    assert first.hp == 97 and second.hp == 97


def test_bind_tag_and_status_known():
    from grove.panels import GROVE_TAG_INFO, grove_lookup
    assert M.lookup("Путы") and M.lookup("Путы", "g")
    assert "Путы" in M.TAG_INFO and "Путы" in GROVE_TAG_INFO
    assert grove_lookup("Путы") and grove_lookup("Путы", "g")
