"""Нейтральные карты: теги, простые вспомогательные роли и билдообразующие исключения."""
import json
from pathlib import Path

from deck import model as M
from deck.battle import finish
from deck.relic_choice import RelicChoice
from tests.test_deck import hero_battle, put
from tests.test_grove_merc_hunter import make_battle

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "deck" / "cards.json").read_text(encoding="utf-8"))
BUILD_AROUND = {"body_slam", "charge", "blood_sweep", "battle_rage",
                "n_dual_form", "n_form_harmony", "n_nia_decibel"}


def test_all_neutral_cards_have_tags_and_branch_choices():
    assert len(DATA["neutral"]) == 35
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


def play_choice(b, card, pick=0, target=None):
    """Разыграть карту, отвечая на RelicChoice выбранным вариантом."""
    if target is None:
        target = b.targets(card, "main")[0]
    gen = b.play(card, "main", target)
    send = None
    while True:
        try:
            event = gen.send(send)
        except StopIteration:
            break
        if isinstance(event, RelicChoice):
            send = event.options[min(pick, len(event.options) - 1)][1]
        else:
            send = None


def test_form_seed_creates_chosen_forms():
    b, _ = hero_battle("hunter")
    h = b.hero
    seed = M.Card("n_form_seed", b.run.defs)
    b.hand = [seed]
    b.energy = 9
    play_choice(b, seed, pick=2)
    forms = [c for c in b.hand if c.cid == "n_form_square"]
    assert len(forms) == 2
    assert all(c.cost == 0 and c.d.get("token") and c.d.get("form_token") for c in forms)
    tri = M.Card("n_form_triangle", b.run.defs)
    b.hand = [tri]
    finish(b.play(tri, "main", h))
    assert h.shield == 2
    buffs = h.ds.get("card_damage_buffs") or {}
    assert any(key[2] == "attack" and value >= 2 for key, value in buffs.items())
    h.hp = h.max_hp - 5
    b.energy = 0
    circ = M.Card("n_form_circle", b.run.defs)
    b.hand = [circ]
    finish(b.play(circ, "main", h))
    assert b.energy == 1 and h.hp == h.max_hp - 4


def test_dual_creation_duplicates_each_second_form():
    b, _ = hero_battle("hunter")
    dual = M.Card("n_dual_form", b.run.defs)
    b.hand = [dual]
    b.energy = 9
    play_choice(b, dual, pick=0)
    assert dual in b.powers and b.has_mod("form_duplicate")
    assert sum(c.cid == "n_form_circle" for c in b.hand) == 1
    seed = M.Card("n_form_seed", b.run.defs)
    b.hand.append(seed)
    play_choice(b, seed, pick=0)
    assert sum(c.cid == "n_form_circle" for c in b.hand) == 4
    assert b.form_count == 3


def test_form_convergence_replaces_only_form_tokens():
    b, _ = hero_battle("hunter")
    circle = M.Card("n_form_circle", b.run.defs)
    tri = M.Card("n_form_triangle", b.run.defs)
    conv = M.Card("n_form_convergence", b.run.defs)
    keep = M.Card("n_czn_rally", b.run.defs)
    draw = M.Card("strike", b.run.defs)
    b.hand = [circle, tri, conv, keep]
    b.draw_pile = [draw]
    b.discard = []
    b.energy = 9
    play_choice(b, conv, pick=1)
    forms = [c for c in b.hand if c.d.get("form_token")]
    assert len(forms) == 2 and all(c.cid == "n_form_triangle" for c in forms)
    assert keep in b.hand and draw in b.hand


def test_form_harmony_doubles_effects_only_on_allin():
    for energy, mult in ((2, 2), (9, 1)):
        b, _ = hero_battle("hunter")
        h, foe = b.hero, b.foes()[0]
        for f in b.foes()[1:]:
            f.alive = False
        put(b, h, (2, 2))
        put(b, foe, (3, 2))
        foe.hp = foe.max_hp = 99
        h.max_hp, h.hp = 80, 70
        card = M.Card("n_form_harmony", b.run.defs)
        b.hand = [card]
        b.energy = energy
        b.draw_pile = [M.Card("strike", b.run.defs), M.Card("defend", b.run.defs)]
        b.discard = []
        finish(b.play(card, "main", foe))
        assert 99 - foe.hp == 4 * mult
        assert h.shield == 3 * mult
        assert h.hp == 70 + 2 * mult
        assert len(b.hand) == mult


def test_cassius_order_creates_quest_trigger_and_exhausts():
    b, _ = hero_battle("hunter")
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 50
    order = M.Card("n_cassius_order", b.run.defs)
    b.hand = [order]
    b.energy = 9
    finish(b.play(order, "main", h))
    token = next(c for c in b.hand if c.cid == "n_order_hunt")
    assert "retain" in M.card_rules(token.d) and "unactivatable" in M.card_rules(token.d)
    assert not b.targets(token, "main") and not b.targets(token, "alt")
    strike = M.Card("strike", b.run.defs)
    b.hand = [token, strike]
    b.energy = 9
    hp = foe.hp
    finish(b.play(strike, "main", foe))
    assert foe.hp == hp - 6 - 5
    assert token not in b.hand and token in b.exhaust


def test_cassius_shuffle_redraws_non_retained_hand():
    b, _ = hero_battle("hunter")
    shuffle = M.Card("n_cassius_shuffle", b.run.defs)
    keep = M.Card("n_form_convergence", b.run.defs)
    a, c = M.Card("strike", b.run.defs), M.Card("defend", b.run.defs)
    drawn = [M.Card(cid, b.run.defs) for cid in ("strike", "defend", "strike")]
    b.hand = [shuffle, keep, a, c]
    b.draw_pile = list(drawn)
    b.discard = []
    b.energy = 9
    finish(b.play(shuffle, "main", b.hero))
    assert keep in b.hand and a not in b.hand and c not in b.hand
    assert a in b.discard and c in b.discard
    assert all(x in b.hand for x in drawn)
    assert len(b.hand) == 4


def test_cassius_dice_three_faces(monkeypatch):
    for idx in (0, 1, 2):
        b, _ = hero_battle("hunter")
        h, foe = b.hero, b.foes()[0]
        for f in b.foes()[1:]:
            f.alive = False
        put(b, h, (2, 2))
        put(b, foe, (3, 2))
        foe.hp = foe.max_hp = 50
        dice = M.Card("n_cassius_dice", b.run.defs)
        extra = M.Card("strike", b.run.defs)
        b.hand = [dice]
        b.draw_pile = [extra]
        b.discard = []
        b.energy = 9
        monkeypatch.setattr(b.rng, "choice", lambda seq: seq[idx])
        finish(b.play(dice, "main", h))
        if idx == 0:
            assert b.energy == 9 and extra in b.hand
        elif idx == 1:
            assert h.shield == 5
        else:
            assert foe.hp == 45


def test_cassius_joker_selects_from_top_window():
    b, _ = hero_battle("hunter")
    joker = M.Card("n_cassius_joker", b.run.defs)
    cards = [M.Card(cid, b.run.defs) for cid in ("strike", "defend", "strike", "defend", "strike")]
    b.hand = [joker]
    b.draw_pile = list(cards)
    b.discard = []
    b.energy = 9
    play_choice(b, joker, pick=1)
    assert cards[3] in b.hand and cards[4] not in b.hand
    assert cards[0] in b.draw_pile and len(b.draw_pile) == 4


def test_nia_proc_plays_affordable_top_card_and_skips_expensive():
    b, _ = hero_battle("hunter")
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 50
    proc = M.Card("n_nia_proc", b.run.defs)
    attack = M.Card("strike", b.run.defs)
    b.hand = [proc]
    b.draw_pile = [attack]
    b.discard = []
    b.energy = 9
    finish(b.play(proc, "main", h))
    assert foe.hp == 44 and attack in b.used and attack not in b.hand

    b2, _ = hero_battle("hunter")
    proc2 = M.Card("n_nia_proc", b2.run.defs)
    expensive = M.Card("m_rising", b2.run.defs)
    assert expensive.cost >= 3
    b2.hand = [proc2]
    b2.draw_pile = [expensive]
    b2.energy = 9
    finish(b2.play(proc2, "main", b2.hero))
    assert expensive in b2.draw_pile and expensive not in b2.used


def test_nia_curiosity_takes_one_and_discards_rest(monkeypatch):
    b, _ = hero_battle("hunter")
    curiosity = M.Card("n_nia_curiosity", b.run.defs)
    pool = [M.Card(cid, b.run.defs) for cid in ("strike", "defend", "strike", "defend")]
    b.hand = [curiosity]
    b.draw_pile = list(pool)
    b.discard = []
    b.energy = 9
    monkeypatch.setattr(b.rng, "sample", lambda seq, k: [pool[2], pool[0], pool[1]])
    play_choice(b, curiosity, pick=1)
    assert pool[0] in b.hand
    assert pool[2] in b.discard and pool[1] in b.discard
    assert pool[3] in b.draw_pile
    assert pool[2] not in b.draw_pile and pool[0] not in b.draw_pile


def test_nia_mute_discards_highest_cost_and_scales_damage():
    b, _ = hero_battle("hunter")
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 50
    mute = M.Card("n_nia_mute", b.run.defs)
    cheap = M.Card("strike", b.run.defs)
    expensive = M.Card("n_form_harmony", b.run.defs)
    other = M.Card("defend", b.run.defs)
    assert expensive.cost == 2
    b.hand = [mute, cheap, expensive, other]
    b.energy = 9
    finish(b.play(mute, "main", h))
    assert h.shield == 3
    assert expensive in b.discard and cheap in b.hand and other in b.hand
    assert foe.hp == 50 - (3 + 2 * 2)


def test_nia_decibel_triggers_on_shuffle_once_per_turn():
    b, _ = hero_battle("hunter")
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 50
    power = M.Card("n_nia_decibel", b.run.defs)
    b.hand = [power]
    b.energy = 9
    b.draw_pile = []
    b.discard = [M.Card("strike", b.run.defs)]
    finish(b.play(power, "main", h))
    assert power in b.powers and b.energy == 8
    b.draw(1)
    finish(b.react())
    assert foe.hp == 46 and b.energy == 9
    b.discard.append(M.Card("strike", b.run.defs))
    b.draw_pile = []
    b.draw(1)
    finish(b.react())
    assert foe.hp == 46 and b.energy == 9
