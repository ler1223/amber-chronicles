"""Переработка Охотницы: меньше Сил, низкоранговые карты и простые теги Метка/Цепочка/Яд."""
from collections import Counter

from deck import model as M
from deck.model import Card
from grove import hunter_cards as HC
from grove.forecast import forecast_play
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put


def test_hunter_roster_rebalanced_by_rarity_and_type():
    cards = HC.CARDS
    assert len(cards) == 212
    assert Counter(d["type"] for d in cards.values()) == {"attack": 77, "skill": 111, "power": 24}
    powers = {cid for cid, d in cards.items() if d["type"] == "power"}
    assert {"gh_virulence", "gh_sentry", "gh_boil", "gh_neuro", "gh_tips", "gh_breath", "gh_plague"} <= powers
    assert len(powers) == 24
    assert Counter(d["rarity"] for d in cards.values()) == {1: 35, 2: 72, 3: 58, 4: 36, 5: 11}
    # На I ранге только активные карты, на II единственная Сила — ранняя «Укрытие».
    assert all(d["type"] != "power" for d in cards.values() if d["rarity"] == 1)
    assert [cid for cid, d in cards.items() if d["rarity"] <= 2 and d["type"] == "power"] == ["gh_cover"]
    for rank in (1, 2, 3, 4):
        assert {"attack", "skill"} <= {d["type"] for d in cards.values() if d["rarity"] == rank}
    assert all(cards[cid]["rarity"] <= 2 and cards[cid]["cost"] >= 1
               for cid in ("gh_venom_shot", "gh_toxin", "gh_chain_shot",
                           "gh_chain_mark", "gh_chain_dodge", "gh_venom_volley"))
    assert cards["gh_plague_shot"]["rarity"] == 4 and cards["gh_plague_shot"]["cost"] >= 1


def test_new_tags_are_visible_on_cards():
    for cid, tag in (("gh_venom_shot", "Яд"), ("gh_tripwire", "Метка"),
                     ("gh_chain_shot", "Цепочка"), ("gh_chain_shot", "Резонанс")):
        assert tag in M.card_tags(HC.CARDS[cid])


def test_low_rank_chain_cards_auto_play():
    _, b = make_battle("hunter", ["gh_shot", "gh_shot", "gh_chain_shot"], energy=4)
    a, c = b.foes()
    play(b, "gh_shot", a)
    play(b, "gh_shot", c)
    assert "gh_chain_shot" in [x.cid for x in b.used]
    assert (100 - a.hp) + (100 - c.hp) == 13

    _, b = make_battle("hunter", ["gh_mark_shot", "gh_scope", "gh_chain_mark"], energy=4)
    a, c = b.foes()
    play(b, "gh_mark_shot", a)
    play(b, "gh_scope", c)
    assert "gh_chain_mark" in [x.cid for x in b.used]
    assert (a.ds["mark"], c.ds["mark"]) == (2, 3) and a.hp == 92

    _, b = make_battle("hunter", ["gh_trap", "gh_slip", "gh_chain_dodge"], energy=4)
    play(b, "gh_trap")
    play(b, "gh_slip")
    assert "gh_chain_dodge" in [x.cid for x in b.used]
    assert b.hero.shield == 3 and b.hero.ds["evasion"] == 2


def test_venom_arrows_and_plague_line():
    _, b = make_battle("hunter", ["gh_venom_shot", "gh_venom_shot"], energy=6)
    a = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, a, (4, 2))
    a.max_hp = a.hp = 100
    play(b, "gh_venom_shot")
    play(b, "arrow_venom", a)
    assert (100 - a.hp, a.ds["poison"]) == (0, 3)
    play(b, "arrow_venom", a)
    assert (100 - a.hp, a.ds["poison"]) == (0, 6)

    _, b = make_battle("hunter", ["gh_plague_shot"], energy=3)
    a, z = b.foes()
    put(b, b.hero, (3, 2))
    put(b, z, (5, 2))
    z.ds["poison"] = 4
    put(b, a, (4, 2))
    a.max_hp = a.hp = 100
    a.ds["poison"] = 2
    play(b, "gh_plague_shot", a)
    assert (a.hp, a.ds["poison"], z.ds["poison"]) == (100, 2, 6)


def test_toxin_draws_and_poison_ignores_shield_on_tick():
    _, b = make_battle("hunter", ["gh_toxin"], energy=3)
    a = b.foes()[0]
    b.draw_pile.append(Card("gh_shot", b.run.defs))
    play(b, "gh_toxin", a)
    assert a.ds["poison"] == 3 and "gh_shot" in [c.cid for c in b.hand]

    a.max_hp = a.hp = 100
    a.shield = 10
    finish(b.tick_start(a))
    assert (a.hp, a.shield, a.ds["poison"]) == (97, 10, 2)


def test_venom_volley_area_and_poison_forecast():
    _, b = make_battle("hunter", ["gh_venom_volley"], energy=3)
    a, c = b.foes()
    for f in b.foes()[2:]:
        f.alive = False
    put(b, b.hero, (2, 3))
    put(b, a, (1, 2))
    put(b, c, (1, 3))
    a.max_hp = a.hp = c.max_hp = c.hp = 100
    play(b, "gh_venom_volley", (1, 2))
    assert a.hp == c.hp == 100 and a.ds["poison"] + c.ds["poison"] == 15

    _, b = make_battle("hunter", ["gh_venom_shot"], energy=3)
    a = b.foes()[0]
    play(b, "gh_venom_shot")
    effects = {}
    forecast_play(b, held(b, "arrow_venom"), "main", a, effects=effects)
    assert (b.c.units.index(a), "Яд", 3) in effects["status"]


def test_tripwire_and_quiver_are_active_cards():
    _, b = make_battle("hunter", ["gh_tripwire", "gh_shot"], energy=3)
    a = b.foes()[0]
    b.draw_pile.append(Card("gh_step", b.run.defs))
    play(b, "gh_tripwire", a)
    assert a.ds["mark"] == 2 and "gh_step" in [c.cid for c in b.hand]
    assert "gh_tripwire" not in [c.cid for c in b.powers]

    _, b = make_battle("hunter", ["gh_quiver", "gh_shot"], energy=3)
    b.draw_pile.extend([Card("gh_aim", b.run.defs), Card("gh_scope", b.run.defs)])
    b.discard.append(Card("gh_trap", b.run.defs))
    play(b, "gh_quiver")
    hand = [c.cid for c in b.hand]
    assert "gh_trap" in hand and {"gh_aim", "gh_scope"} <= set(hand)
    assert "gh_quiver" not in [c.cid for c in b.powers]
