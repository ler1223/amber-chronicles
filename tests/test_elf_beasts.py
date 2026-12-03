"""Эльф: медведь, вепрь и карты вокруг стаи."""
import json
import os

from deck import model as M
from deck.battle import Battle, finish
from tests.test_expedition import ED

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VFX = json.load(open(os.path.join(ROOT, "data", "vfx.json"), encoding="utf-8"))["skills"]
NEW = ["e_bear_guard", "e_boar_charge", "e_beast_rite", "e_beast_whistle",
       "e_beast_pack", "e_beast_spirit", "e_beast_roots"]


def put(u, cell):
    u.cell = u.prev_cell = tuple(cell)


def battle(cid):
    data = M.load()
    run = M.Run(data=data, seed=61, hero="elf")
    b = Battle(ED, run, run.fights[0], seed=61)
    h, foe = b.hero, b.foes()[0]
    put(h, (2, 2))
    put(foe, (3, 2))
    foe.hp = foe.max_hp = 99
    b.hand = [M.Card(cid, run.defs)]
    b.energy = 9
    return b, h, foe, b.hand[0]


def play(b, card, target):
    finish(b.play(card, "main", target))


def test_new_cards_are_in_rewards_and_have_vfx():
    data = M.load()
    cards = data["cards"]["cards"]
    rewards = set(data["heroes"]["heroes"]["elf"]["rewards"])
    for cid in NEW:
        assert cid in rewards
        assert cards[cid]["main"].get("vfx") in VFX, cid
    from deck.fae import BEASTS
    assert "bear" in BEASTS and "boar" in BEASTS


def test_bear_gives_block_at_end_of_turn():
    b, h, foe, card = battle("e_bear_guard")
    play(b, card, h)
    assert b.garden.beasts["bear"].hp == 14
    finish(b.garden.end_turn())
    assert h.shield >= 4


def test_boar_charges_adjacent_enemy():
    b, h, foe, card = battle("e_boar_charge")
    play(b, card, h)
    boar = b.garden.beasts["boar"]
    put(boar, (2, 3))
    hp = foe.hp
    finish(b.garden.end_turn())
    assert foe.hp < hp


def test_beast_rite_buffs_and_draws_first_beast():
    b, h, foe, rite = battle("e_beast_rite")
    play(b, rite, h)
    assert b.has_mod("beast_rite")
    bear = M.Card("e_bear_guard", b.run.defs)
    b.hand = [bear]
    play(b, bear, h)
    assert b.garden.beasts["bear"].hp == 16
    assert b.hand                    # первый зверь за ход берёт карту


def test_whistle_summons_random_beast():
    b, h, foe, card = battle("e_beast_whistle")
    play(b, card, h)
    assert len(b.garden.beasts) == 1


def test_pack_summons_two_beasts():
    b, h, foe, card = battle("e_beast_pack")
    play(b, card, h)
    assert set(b.garden.beasts) == {"wolf", "boar"}


def test_spirit_heals_when_beast_dies():
    b, h, foe, card = battle("e_beast_spirit")
    play(b, card, h)
    h.hp = 40
    h.ds["fae"] = 0
    b.garden.summon_beast("wolf")
    wolf = b.garden.beasts["wolf"]
    wolf.alive = False
    b.garden.beast_died(wolf)
    assert h.hp == 44
    assert h.ds["fae"] == 1


def test_roots_buff_beasts():
    b, h, foe, roots = battle("e_beast_roots")
    b.garden.summon_beast("bear")
    hp = b.garden.beasts["bear"].hp
    play(b, roots, h)
    assert b.garden.beasts["bear"].hp == hp + 2
