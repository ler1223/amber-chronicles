"""Нейтральные карты: теги, простые вспомогательные роли и билдообразующие исключения."""
import json
from pathlib import Path

from deck import model as M
from deck.battle import finish
from tests.test_deck import hero_battle, put
from tests.test_grove_merc_hunter import make_battle

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "deck" / "cards.json").read_text(encoding="utf-8"))
BUILD_AROUND = {"body_slam", "charge", "blood_sweep", "battle_rage"}


def test_all_neutral_cards_have_tags_and_branch_choices():
    assert len(DATA["neutral"]) == 23
    for cid in DATA["neutral"]:
        d = DATA["cards"][cid]
        assert d.get("tags"), cid
        assert set(d["tags"]) <= set(M.TAG_IDS_BY_LABEL), (cid, d["tags"])
        assert len(d["growth"][0]["options"]) == 5, cid


def test_support_neutrals_have_no_special_conditions():
    for cid in set(DATA["neutral"]) - BUILD_AROUND:
        main = DATA["cards"][cid]["main"]
        assert not main.get("if") and not main.get("power") and not main.get("echo"), cid


def test_build_around_cards_have_strong_conditions_and_rewards():
    defs = M.load()["cards"]["cards"]
    body = defs["body_slam"]["main"]
    assert body["do"][0]["op"] == "body_slam" and body["if"][0]["when"] == {"k": "shielded", "n": 10}
    assert body["if"][0]["plus"] == 5 and body["if"][0]["do"][0]["op"] == "push"
    charge = defs["charge"]["main"]
    assert charge["if"][0]["when"] == {"k": "wall"} and charge["if"][0]["plus"] == 8
    assert charge["if"][0]["do"][0]["op"] == "stun"
    sweep = defs["blood_sweep"]["main"]
    assert sweep["if"][0]["when"] == {"k": "hurt"} and sweep["if"][0]["plus"] == 8
    rage = defs["battle_rage"]["main"]
    assert rage["power"]["when"] == {"k": "hurt"}
    assert rage["power"]["do"] == [{"op": "resource", "n": 2}, {"op": "draw", "n": 1}]


def test_body_slam_payoff_needs_shield_ten():
    b, _ = hero_battle("hunter")
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 99
    card = M.Card("body_slam", b.run.defs)
    b.hand = [card]
    b.energy = 9
    h.shield = 0
    assert b.damage_preview(card, "main") == [3]
    h.shield = 10
    assert b.damage_preview(card, "main") == [18]
    finish(b.play(card, "main", foe))
    assert foe.hp == 81 and foe.cell != (3, 2)


def test_charge_doubles_and_stuns_at_wall():
    b, _ = hero_battle("hunter")
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    wall_x = b.c.grid.w - 1
    put(b, h, (wall_x - 3, 2))
    put(b, foe, (wall_x, 2))
    foe.hp = foe.max_hp = 99
    card = M.Card("charge", b.run.defs)
    b.hand = [card]
    b.energy = 9
    finish(b.play(card, "main", foe))
    assert foe.hp == 80 and foe.ds["stun"]          # 8+8 за стену + 3 от столкновения


def test_blood_sweep_rewards_low_hp_once_for_all_targets():
    b, _ = hero_battle("hunter")
    h, f1, f2 = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    h.max_hp, h.hp = 80, 39
    put(b, h, (2, 2))
    put(b, f1, (3, 2))
    put(b, f2, (1, 2))
    f1.hp = f2.hp = 99
    card = M.Card("blood_sweep", b.run.defs)
    b.hand = [card]
    b.energy = 9
    finish(b.play(card, "main", h))
    assert h.hp == 40 and (f1.hp, f2.hp) == (83, 83)

    b, _ = hero_battle("hunter")
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    h.max_hp, h.hp = 80, 60
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 99
    card = M.Card("blood_sweep", b.run.defs)
    b.hand = [card]
    b.energy = 9
    finish(b.play(card, "main", h))
    assert h.hp == 57 and foe.hp == 91


def test_battle_rage_engine_runs_only_when_hurt():
    b, _ = hero_battle("hunter")
    h = b.hero
    for f in b.foes()[1:]:
        f.alive = False
    h.max_hp, h.hp = 80, 30
    card = M.Card("battle_rage", b.run.defs)
    b.hand = [card]
    b.energy = 9
    finish(b.play(card, "main", h))
    assert card in b.powers and card in b.exhaust
    b.energy = 0
    hand = len(b.hand)
    finish(b.power_fire("turn"))
    assert b.energy == 2 and len(b.hand) == hand + 1
    h.hp = 60
    b.energy = 0
    hand = len(b.hand)
    finish(b.power_fire("turn"))
    assert b.energy == 0 and len(b.hand) == hand


def test_battle_rage_resource_is_heat_for_pyromancer():
    j, b = make_battle("pyro", ["battle_rage"])
    card = b.hand[0]
    b.hero.max_hp, b.hero.hp = 80, 30
    finish(b.play(card, "main", b.hero))
    heat = b.hero.ds["heat"]
    b.hero.ds["heat"] = 3
    finish(b.power_fire("turn"))
    assert b.hero.ds["heat"] == 5
