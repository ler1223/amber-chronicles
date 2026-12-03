"""Новые теги: [Надлом], «Разгон → Мощь», [Тлен] и [Ритм]."""
import json
import os

from deck import model as M
from deck.battle import Battle, finish
from tests.test_expedition import ED

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VFX = json.load(open(os.path.join(ROOT, "data", "vfx.json"), encoding="utf-8"))["skills"]
MERC = [
    "m_fr_break", "m_fr_sledge", "m_fr_corner", "m_fr_hammerer", "m_fr_brittle", "m_fr_split",
    "m_fr_collapse", "m_fr_ruin", "m_acc_boost", "m_acc_heavy_step", "m_acc_breath", "m_acc_convert",
    "m_acc_bonebreaker", "m_acc_tread", "m_acc_unstoppable", "m_acc_hammerblade", "m_acc_charge",
]
PYRO = [
    "p_tl_make", "p_tl_blight", "p_tl_taste", "p_tl_rite", "p_tl_nothing", "p_tl_cleanse", "p_tl_vein",
    "p_tl_promise", "p_tl_feast", "p_tl_pyre", "p_rh_pickup", "p_rh_chord", "p_rh_tremolo", "p_rh_flame",
    "p_rh_pause", "p_rh_reprise", "p_rh_coda", "p_rh_crescendo", "p_rh_final", "p_rh_symphony",
]


def put(u, cell):
    u.cell = u.prev_cell = tuple(cell)


def battle(cid, hero="merc", *, heat=9):
    data = M.load()
    run = M.Run(data=data, seed=61, hero=hero)
    b = Battle(ED, run, run.fights[0], seed=61)
    h, foe = b.hero, b.foes()[0]
    b.prey = None
    put(h, (2, 2))
    put(foe, (3, 2))
    foe.hp = foe.max_hp = 99
    h.ds["heat"] = heat
    b.hand = [M.Card(cid, run.defs)]
    if hero == "pyro":
        b.hand[0].heat_payment = True
    b.energy = 9
    return b, h, foe, b.hand[0]


def play(b, card, target):
    finish(b.play(card, "main", target))


def test_new_cards_are_in_rewards_and_have_tags():
    data = M.load()
    cards = data["cards"]["cards"]
    heroes = data["heroes"]["heroes"]
    assert set(MERC) <= set(heroes["merc"]["rewards"])
    assert set(PYRO) <= set(heroes["pyro"]["rewards"])
    assert "Надлом" in cards["m_fr_break"]["tags"]
    assert "Тлен" in cards["p_tl_make"]["tags"]
    assert "Ритм" in cards["p_rh_pickup"]["tags"]
    assert "Ритм" in cards["p_czn_encore"]["tags"]
    for cid in MERC:
        assert cards[cid]["owner"] == "merc"
        assert cards[cid]["main"].get("vfx") in VFX, cid
    for cid in PYRO:
        assert cards[cid]["owner"] == "pyro"
        assert cards[cid]["main"].get("vfx") in VFX, cid


def test_fracture_collision_consumes_one_stack():
    b, h, foe, _ = battle("m_fr_break")
    foe.ds["fracture"] = 3
    b.c.grid.get((4, 2)).passable = False
    finish(b.push(h, foe, 2))
    assert foe.hp == 90          # 6 урона столкновения + 3 Надлома
    assert foe.ds["fracture"] == 2


def test_fracture_payoff_clears_stacks():
    b, h, foe, card = battle("m_fr_split")
    foe.ds["fracture"] = 5
    play(b, card, foe)
    assert foe.hp == 85          # 4 + 2×5
    assert foe.ds["fracture"] == 0


def test_momentum_converts_to_strength():
    b, h, foe, card = battle("m_acc_convert")
    h.ds["momentum"] = 4
    play(b, card, h)
    assert h.ds["momentum"] == 2
    assert h.ds["strength"] == 2


def test_tlen_is_unactivatable_and_retained():
    data = M.load()
    d = data["cards"]["cards"]["t_tlen"]
    rules = M.card_rules(d)
    assert "unactivatable" in rules
    assert "retain" in rules
    b, h, foe, card = battle("t_tlen", "pyro")
    assert b.targets(card, "main") == []
    assert "tlen" in card.tag_ids


def test_tlen_exhaust_payoff():
    b, h, foe, card = battle("p_tl_cleanse", "pyro")
    b.add_tokens("t_tlen", 2)
    b.hand.append(card)
    b.hero.ds["heat"] = 5
    play(b, card, h)
    assert len([c for c in b.exhaust if c.cid == "t_tlen"]) == 2
    assert h.ds["heat"] == 6      # 5 − 1 + 2


def test_tlen_promise_transforms_generated_tlen():
    b, h, foe, card = battle("p_tl_promise", "pyro")
    play(b, card, h)
    assert b.has_mod("tlen_transmute")
    b.add_tokens("t_tlen", 2)
    assert all(c.cid == "t_tlen_ember" for c in b.hand if "tlen" in c.tag_ids)


def test_rhythm_coda_repeats_last_attack():
    b, h, foe, first = battle("p_rh_flame", "pyro")
    play(b, first, foe)
    assert foe.hp == 95
    coda = M.Card("p_rh_coda", b.run.defs)
    coda.heat_payment = True
    b.hand.append(coda)
    play(b, coda, foe)
    assert foe.hp == 91


def test_rhythm_discount_and_repeat_flags():
    b, h, foe, pickup = battle("p_rh_pickup", "pyro")
    play(b, pickup, h)
    assert b.rhythm_free
    flame = M.Card("p_rh_flame", b.run.defs)
    flame.heat_payment = True
    b.hand.append(flame)
    assert b.effective_cost(flame) == 0
    play(b, flame, foe)
    assert not b.rhythm_free

    b2, h2, foe2, pause = battle("p_rh_pause", "pyro")
    play(b2, pause, h2)
    assert b2.rhythm_repeat
    flame2 = M.Card("p_rh_flame", b2.run.defs)
    flame2.heat_payment = True
    b2.hand.append(flame2)
    play(b2, flame2, foe2)
    assert foe2.hp == 91          # 4 урона дважды


def test_power_mods_and_step_strength():
    b, h, foe, card = battle("m_acc_tread")
    play(b, card, h)
    finish(b.power_fire("step"))
    assert h.ds["strength"] == 1
    finish(b.power_fire("step"))
    assert h.ds["strength"] == 1  # Раз за ход

    b2, h2, foe2, card2 = battle("m_fr_hammerer")
    play(b2, card2, h2)
    sledge = M.Card("m_fr_sledge", b2.run.defs)
    b2.hand.append(sledge)
    play(b2, sledge, foe2)
    assert foe2.ds["fracture"] == 2   # 1 от удара + 1 от Силы
