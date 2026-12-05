"""Охотница: увороты и лечение вместо прямых щитов."""
import json
import os

from deck import model as M
from deck.battle import Battle, finish
from tests.test_expedition import ED

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VFX = json.load(open(os.path.join(ROOT, "data", "vfx.json"), encoding="utf-8"))["skills"]
NEW = ["h_ev_slip", "h_ev_riposte", "h_ev_bloodtrail", "h_ev_trophy", "h_ev_patience"]


def put(u, cell):
    u.cell = u.prev_cell = tuple(cell)


def battle(cid):
    data = M.load()
    run = M.Run(data=data, seed=61, hero="hunter")
    b = Battle(ED, run, run.fights[0], seed=61)
    h, foe = b.hero, b.foes()[0]
    b.prey = None
    put(h, (2, 2))
    put(foe, (3, 2))
    foe.hp = foe.max_hp = 99
    b.hand = [M.Card(cid, run.defs)]
    b.energy = 9
    return b, h, foe, b.hand[0]


def play(b, card, target):
    finish(b.play(card, "main", target))


def test_evasion_stacks_and_makes_attacks_miss():
    b, h, foe, _ = battle("h_ev_slip")
    h.ds["evasion"] = 2
    hp = h.hp
    b.hurt(h, 10, foe, "melee")
    b.hurt(h, 10, foe, "melee")
    assert h.hp == hp
    assert h.ds["evasion"] == 0
    b.hurt(h, 10, foe, "melee")
    assert h.hp == hp - 10


def test_reworked_cards_have_no_block():
    data = M.load()["cards"]["cards"]
    for cid in ("h_dodge", "h_brush", "h_chain_guard", "h_trail", "h_rng_repose", "h_rng_tactical"):
        ops = json.dumps(data[cid]["main"], ensure_ascii=False)
        assert '"op": "block"' not in ops, cid


def test_dodge_grants_evasion_not_shield():
    b, h, foe, card = battle("h_dodge")
    h.shield = 0
    play(b, card, b.targets(card, "main")[0])
    assert h.shield == 0
    assert h.ds["evasion"] == 1


def test_riposte_spends_evasion_for_damage():
    b, h, foe, card = battle("h_ev_riposte")
    h.ds["evasion"] = 2
    play(b, card, foe)
    assert foe.hp == 90
    assert h.ds["evasion"] == 0


def test_bloodtrail_heals_on_marked_target():
    b, h, foe, card = battle("h_ev_bloodtrail")
    h.hp = 50
    foe.ds["mark"] = 2
    play(b, card, foe)
    assert h.hp == 53


def test_trophy_heals_on_kill():
    b, h, foe, card = battle("h_ev_trophy")
    play(b, card, h)
    h.hp = 50
    foe.hp = 0
    finish(b.power_fire("kill"))
    assert h.hp == 53


def test_patience_heals_if_evasion_left():
    b, h, foe, card = battle("h_ev_patience")
    play(b, card, h)
    h.hp = 50
    h.ds["evasion"] = 2
    finish(b.power_fire("end"))
    assert h.hp == 54
    h.hp = 50
    h.ds["evasion"] = 0
    finish(b.power_fire("end"))
    assert h.hp == 50


def test_herbs_are_better_when_enemies_are_far():
    b, h, foe, card = battle("h_herbs")
    h.hp = 50
    put(foe, (7, 7))
    play(b, card, h)
    assert h.hp == 57


def test_new_cards_are_in_rewards_and_have_vfx():
    data = M.load()
    cards = data["cards"]["cards"]
    rewards = set(data["heroes"]["heroes"]["hunter"]["rewards"])
    for cid in NEW:
        assert cid in rewards
        assert cards[cid]["main"].get("vfx") in VFX, cid
