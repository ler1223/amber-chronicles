"""Cross-card behaviour of the two Grove heroes."""
import pytest

from grove import pyro, pyro_hand
from tests.test_grove_merc_hunter import make_battle, play, held, finish, put


def battle(*ids, **kw):
    hero = "merc" if ids[0].startswith("gm_") else "pyro"
    b = make_battle(hero, ids, **kw)[1]
    if b.forge:
        b.run._mark_heat_payment(b.hand)
        assert all(c.uses_heat for c in b.hand)
        b.hero.ds["heat"] = 20
    return b


def test_bridge_and_reserve_need_cards():
    b = battle("gm_bridge", "gm_lance", "gm_deploy", "gm_reserve", "gm_reprise")
    play(b, "gm_bridge")
    assert b.techniques.position(held(b, "gm_lance")) == 2
    play(b, "gm_deploy")
    play(b, "gm_reprise")
    assert b.techniques.rank == 2
    play(b, "gm_reserve")
    assert b.techniques.rank == 2 and not b.company.reserve
    assert b.energy == 6


def test_veteran_and_temporary_type():
    b = battle("gm_veteran", "gm_retrain", "gm_lance")
    play(b, "gm_veteran")
    c = held(b, "gm_lance")
    play(b, "gm_retrain")
    assert c.d["type"] != "attack"
    finish(b.start_player_turn())
    assert c.d["type"] == "attack" and b.techniques.position(c) == 3


def test_provocation_does_not_spend_normal_intent():
    b = battle("gm_duel_law", "gm_drill_hit_back", "gm_drill_hit_back")
    enemy = b.foes()[0]
    intent = dict(enemy.intent)
    play(b, "gm_duel_law")
    play(b, "gm_drill_hit_back", enemy)
    assert b.energy == 7 and enemy.intent == intent and enemy.hp < 100
    enemy.ds["stun"] = 1
    hp = enemy.hp
    play(b, "gm_drill_hit_back", enemy)
    assert b.energy == 6 and enemy.hp == hp


def test_crimson_rite_tokens_and_flurry_transfer():
    b = battle("gm_crimson_rite", "gm_drill_flurry", "gm_drill_leech")
    enemy, other = b.foes()[:2]
    b.hero.hp -= 10
    hp = b.hero.hp
    play(b, "gm_crimson_rite")
    assert sum(c.cid == "gm_tok_hit" for c in b.hand) == 2
    assert b.hero.ds["bleed"] == 0
    play(b, "gm_drill_flurry", enemy)
    assert enemy.ds["bleed"] == 0 and other.ds["bleed"] == 4
    play(b, "gm_drill_leech", other)
    assert other.hp == 96 and b.hero.hp == hp + 2


def test_oath_keeps_bleed_and_amplifies_it():
    b = battle("gm_fervour", "gm_bind")
    enemy = b.foes()[0]
    play(b, "gm_fervour")
    play(b, "gm_bind", enemy)
    assert enemy.ds["bleed"] == 3
    b.tick_start(enemy)
    assert enemy.ds["bleed"] == 3


def test_barrier_blocks_charge_until_next_turn():
    b = battle("gm_barricade", "gm_lance", "gm_return")
    a, z = b.foes()
    x, y = b.hero.cell
    put(b, z, (x+2, y))
    p = (x+3, y)
    play(b, "gm_barricade", p)
    assert not b.c.grid.passable(p)
    finish(b.start_player_turn())
    assert p in b.targets(held(b, "gm_lance"), "main")
    play(b, "gm_lance", p)
    assert a.hp <= 97 and z.hp <= 94 and b.hero.cell == p
    play(b, "gm_return")
    assert b.hero.cell == (x, y) and b.hero.shield >= 9


def test_two_banners_survive_activation_and_move():
    b = battle("gm_drill_3", "gm_drill_acc_breath", "gm_drill_temper", "gm_standard")
    for cid in ("gm_drill_3", "gm_drill_acc_breath", "gm_drill_temper", "gm_standard"):
        play(b, cid)
    assert len(b.field_tiles) == 2
    assert set(b.company.banners) == set(b.field_tiles)
    assert "3" not in b.company.banners.values()


def test_excess_heat_survives_and_shield_can_pay_for_it():
    b = battle("gp_insulate", shield=6)
    play(b, "gp_insulate")
    b.hero.ds["heat"] = 12
    hp = b.hero.hp
    for _ in b.end_turn():
        if b.hero.hp < hp:
            break
    assert b.hero.hp == hp-2 and not b.hero.shield
    assert b.hero.ds["heat"] >= 12


def test_charged_ritual_merges_and_can_be_repositioned():
    b = battle("gp_confluence", "gp_mouth", "gp_gate", "gp_migrate")
    enemy = b.foes()[0]
    play(b, "gp_confluence")
    play(b, "gp_mouth", enemy.cell)
    play(b, "gp_gate", enemy.cell)
    r, = b.rituals
    assert r.damage == 35 and r.cost == 4
    play(b, "gp_migrate", b.hero.cell)
    finish(b.start_player_turn())
    assert r.damage == 47 and enemy.hp == 100
    heat = b.hero.ds["heat"]
    finish(pyro.trigger(b))
    assert not b.rituals and enemy.hp == 53 and enemy.ds["burn"] == 3
    assert b.hero.ds["heat"] == heat-4


def test_ritual_waits_for_a_target():
    b = battle("gp_gate")
    play(b, "gp_gate", (3, 0))
    finish(b.start_player_turn())
    assert len(b.rituals) == 1
    enemy = b.foes()[0]
    put(b, enemy, next(p for p in b.rituals[0].cells if b.free(p)))
    finish(b.start_player_turn())
    assert not b.rituals and enemy.hp == 84


def test_fire_explodes_only_once():
    b = battle("gp_firepool", "gp_detonate")
    enemy = b.foes()[0]
    play(b, "gp_firepool", enemy.cell)
    assert enemy.ds["burn"] == 3
    n = len(b.forge.burning())
    assert n >= 3
    play(b, "gp_detonate")
    assert enemy.hp == 100-4*n and not b.forge.burning()


def test_fire_trail_and_absorption():
    b = battle("gp_firepath", "gp_inhale")
    b.hero.ds["heat"] = 5
    start = b.hero.cell
    play(b, "gp_firepath", (2, 3))
    assert len(b.forge.fires) >= 3 and start in b.forge.fires
    play(b, "gp_inhale")
    assert not b.forge.fires and b.hero.ds["heat"] >= 6


def test_hybrid_can_be_held_or_spent():
    b = battle("gp_hybrid")
    pyro_hand.summon(b, pyro_hand.EMBER)
    pyro_hand.summon(b, pyro_hand.ASH)
    play(b, "gp_hybrid")
    token = held(b, "t_spirit_ash_ember")
    b.hero.hp -= 10
    hp = b.hero.hp
    finish(b.card_event("retained", token))
    assert b.hero.hp == hp+2
    play(b, token.cid)
    assert all(f.ds["burn"] == 4 for f in b.foes())
    assert token in b.exhaust


@pytest.mark.parametrize("key", ["gp_temper", "gp_chime_21"])
def test_tempering_survives_shield_expiry(key):
    b = battle(key, "gp_white")
    c = held(b, "gp_white")
    cost = b.effective_cost(c)
    play(b, key)
    if key == "gp_chime_21":
        b.hero.shield = 5
        finish(b.start_player_turn())
    assert not b.hero.shield and b.effective_cost(c) == cost-1


def test_rhythm_repeats_once_for_free():
    b = battle("gp_chime_7", "gp_chime_7", "gp_reverse")
    enemy = b.foes()[0]
    for _ in range(2):
        play(b, "gp_chime_7", enemy)
    heat = b.hero.ds["heat"]
    play(b, "gp_reverse")
    assert enemy.hp == 92 and len(b.forge.records) == 2
    assert b.hero.ds["heat"] == heat - 3
    finish(b.start_player_turn())
    assert not b.forge.records


def test_fire_seal_and_blood_seal_follow_current_state():
    from tests.test_grove_pyromancer import fight
    b = battle("gm_strike", marks={"gm_strike": ["gm_s_gorge"]})
    foe = b.foes()[0]
    foe.ds["bleed"] = 4
    play(b, "gm_strike", foe)
    assert b.hero.ds["bleed"] == 0 and foe.ds["bleed"] == 6
    b = fight("chime_7", "firepool", heat=8, marks={"chime_7": ["waiting_power"]})
    play(b, "gp_firepool", b.hero.cell)
    play(b, "gp_chime_7")
    assert b.foes()[0].hp == 98 - 3*min(5, len(b.forge.burning()))


def test_living_forge_merges_then_upgrades():
    from tests.test_grove_pyromancer import fight
    b = fight("living_forge", "chime_10", "core", heat=10)
    play(b, "gp_living_forge")
    play(b, "gp_chime_10")
    b.hero.shield = 5
    finish(b.start_player_turn())
    assert held(b, "gp_core").rank == 3 and b.hero.shield == 0


@pytest.mark.parametrize("hero,sign,cid", [
    ("merc", "merc_scar", "gm_guard_up"),
    ("pyro", "pyro_cinders", "gp_firepool"),
])
def test_voyage_signs_trigger_once(hero, sign, cid):
    from tests.test_grove_sign_tracker import _voyage_battle
    from deck.model import Card
    b = _voyage_battle(hero, [sign])
    c = b.run.attach_card(Card(cid, b.run.defs))
    b.hand.insert(0, c)
    if b.forge:
        b.run._mark_heat_payment([c])
        play(b, cid, b.hero.cell)
        assert b.hero.ds["heat"] == 3
    else:
        guard = b.run.attach_card(Card("gm_guard", b.run.defs))
        b.hand.insert(0, guard)
        play(b, cid)          # создаёт «Жетон щита»
        play(b, "gm_guard")   # получает защиту — жетон тратится, знак срабатывает
        assert b.hero.shield == 14
    assert b.sign_status(sign)[1] == "used"
    assert not b.sign(sign, True, draw=1)


def test_fuel_returns_from_exhaust_only_once():
    b = battle("gp_furnace", "gp_coal", "gp_salvage")
    c = held(b, "gp_coal")
    play(b, "gp_furnace", c)
    assert c in b.exhaust and c in b.forge.fuel
    play(b, "gp_salvage")
    assert c in b.hand and c not in b.exhaust and not b.forge.fuel


def test_tlen_can_feed_two_different_powers():
    b = battle("gp_waste", "gp_chime_25", "gp_chime_7")
    play(b, "gp_waste")
    play(b, "gp_chime_25")
    heat = b.hero.ds["heat"]
    from deck.model import Card
    finish(b.exhaust_card(Card("t_tlen", b.run.defs)))
    assert b.forge.ashes == 1 and b.hero.ds["heat"] == heat+1
    assert ("kiln", 2) in b.field_tiles.values()
    play(b, "gp_chime_7")
    assert b.foes()[0].hp == 97
