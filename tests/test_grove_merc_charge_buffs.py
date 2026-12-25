"""Наёмник: Заряд, Мощь, карты на карты в руке и ранги по триггерам."""
from deck import model as M
from deck.battle import finish
from grove import merc_cards as MC
from grove.combat import GroveBattle
from grove.forecast import forecast_play
from grove.run import Journey
from tests.test_expedition import ED
from tests.test_grove_merc_hunter import held, make_battle, play, put


def test_retired_cards_leave_pools_but_keep_definitions():
    assert len(MC.CARDS) == 205 and len(MC.pool_ids()) == 166
    assert MC.RETIRED <= set(MC.CARDS) and not (MC.RETIRED & set(MC.pool_ids()))
    j = Journey(None, 5, "merc")
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)
    assert not (set(MC.RETIRED) & set(j.catalogue()))
    assert not (set(MC.RETIRED) & set(j.data["heroes"]["heroes"]["merc"]["rewards"]))
    lessons, _, _ = MC.campaign()
    for lesson in lessons:
        assert not (set(MC.RETIRED) & set(lesson.cards))
        assert not (set(MC.RETIRED) & set(lesson.support))
    _, b = make_battle("merc", ["gm_veil_guard"], energy=3)
    play(b, "gm_veil_guard")
    assert b.hero.shield == 4


def test_hand_buff_targets_only_attacks_and_playable_cost_cards():
    _, b = make_battle("merc", ["gm_mentor", "gm_guard", "gm_strike", "gm_hatchet",
                                "gm_inspire"], energy=9)
    mentor = held(b, "gm_mentor")
    targets = b.targets(mentor, "main")
    assert {c.cid for c in targets} == {"gm_strike", "gm_hatchet"}
    assert "gm_guard" not in {c.cid for c in targets}
    inspire = held(b, "gm_inspire")
    cost_targets = b.targets(inspire, "main")
    assert "gm_hatchet" not in {c.cid for c in cost_targets}
    assert {"gm_guard", "gm_strike"}.issubset({c.cid for c in cost_targets})
    # Без подходящей цели карта всё ещё играется простым применением.
    _, b = make_battle("merc", ["gm_mentor", "gm_guard"], energy=9)
    assert not b.targets(held(b, "gm_mentor"), "main")
    play(b, "gm_mentor", mode="alt")
    assert b.hero.shield == 2


def test_hand_buffs_preview_damage_and_consume_until_played():
    _, b = make_battle("merc", ["gm_mentor", "gm_sharpen", "gm_double_swing",
                                "gm_inspire", "gm_strike"], energy=9)
    h, a = b.hero, b.foes()[0]
    a.hp = a.max_hp = 200
    strike = held(b, "gm_strike")

    play(b, "gm_mentor", strike)
    assert h.ds["strength"] == 1 and b.temper[strike.uid] == 3
    assert b.damage_preview(strike, "main") == [10]

    play(b, "gm_sharpen", strike)
    assert b.card_mult_next[strike.uid] == 50
    assert b.damage_preview(strike, "main") == [14]

    play(b, "gm_double_swing", strike)
    assert b.card_hits_next[strike.uid] == 1
    assert h.ds["momentum"] == 1
    assert b.damage_preview(strike, "main") == [(16, 2)]

    play(b, "gm_inspire", strike)
    assert b.card_discount[strike.uid] == 2
    assert b.effective_cost(strike) == 0

    preview = forecast_play(b, strike, "main", a)
    assert preview[b.c.units.index(a)][0] == 32 and a.hp == 200

    play(b, "gm_strike", a)
    assert 200 - a.hp == 32
    assert b.temper[strike.uid] == 3
    assert strike.uid not in b.card_mult_next and strike.uid not in b.card_hits_next
    assert strike.uid not in b.card_discount

    # Длительность «до конца боя» сохраняется у другой копии и между розыгрышами.
    _, b = make_battle("merc", ["gm_war_cry", "gm_strike", "gm_strike"], energy=9)
    war = held(b, "gm_war_cry")
    first = held(b, "gm_strike")
    second = next(c for c in b.hand if c.cid == "gm_strike" and c is not first)
    war.rank = 3
    play(b, "gm_war_cry", first)
    assert b.temper[first.uid] == 3 and b.card_hits_next[first.uid] == 1
    assert b.temper.get(second.uid, 0) == 0
    play(b, "gm_strike", b.foes()[0])
    assert b.temper[first.uid] == 3 and first.uid not in b.card_hits_next
    assert "×{2}" in M.phrase(first.d["main"], preview=[(9, 2)], tags=first.tags)


def test_charge_hits_spend_charge_and_strength_conversion():
    j, b = make_battle("merc", ["gm_discharger", "gm_focus_charge"], energy=9)
    h, a = b.hero, b.foes()[0]
    a.hp = a.max_hp = 200
    h.ds["charge"] = 3
    discharge = held(b, "gm_discharger")
    assert b.damage_preview(discharge, "main") == [(4, 4)]
    play(b, "gm_discharger", a)
    assert h.ds["charge"] == 0 and h.ds["strength"] == 1
    assert 200 - a.hp == 16

    j, b = make_battle("merc", ["gm_focus_charge"], energy=9)
    h = b.hero
    h.ds["charge"] = 2
    play(b, "gm_focus_charge")
    assert (h.shield, h.ds["strength"], h.ds["charge"]) == (4, 2, 0)

    j, b = make_battle("merc", ["gm_focus_charge"], energy=9)
    h = b.hero
    play(b, "gm_focus_charge")
    assert (h.shield, h.ds["strength"], h.ds["charge"]) == (4, 0, 0)


def test_accumulator_power_charge_and_might_once_per_turn():
    j, b = make_battle("merc", ["gm_accumulator", "gm_focus_charge"], energy=9)
    h = b.hero
    play(b, "gm_accumulator")
    assert h.ds["charge"] == 1 and "gm_accumulator" in [c.cid for c in b.powers]
    finish(b.power_fire("turn"))
    assert h.ds["charge"] == 2

    play(b, "gm_focus_charge")
    # 2 Заряда ушли в Сосредоточение (+2 Мощи), Накопитель дал ещё +1 Мощи за трату.
    assert (h.ds["charge"], h.ds["strength"]) == (0, 3)
    h.ds["charge"] = 1
    finish(b.power_fire("charge_spent"))
    assert h.ds["strength"] == 3
    b.turn += 1
    finish(b.power_fire("charge_spent"))
    assert h.ds["strength"] == 4


def test_ranked_charge_blade_levels_on_charge_spent_and_resets():
    j, b = make_battle("merc", ["gm_charge_blade", "gm_focus_charge", "gm_focus_charge",
                                "gm_focus_charge", "gm_strike"], energy=9)
    h = b.hero
    blade = held(b, "gm_charge_blade")
    assert blade.rank == 1
    h.ds["charge"] = 2
    play(b, "gm_focus_charge")
    assert blade.rank == 2
    assert "5 урона" in blade.text("main")
    h.ds["charge"] = 1
    play(b, "gm_focus_charge")
    assert blade.rank == 2                       # раз за ход
    b.turn += 1
    h.ds["charge"] = 1
    play(b, "gm_focus_charge")
    assert blade.rank == 3
    assert "6 урона" in blade.text("main") and "ещё +1 удар" in blade.text("main")
    b.finish_into_run()
    assert blade.rank == 1


def test_ranked_war_cry_levels_on_hand_buff_and_resets_at_battle_start():
    j, b = make_battle("merc", ["gm_war_cry", "gm_sharpen", "gm_double_swing",
                                "gm_strike", "gm_strike"], energy=9)
    war = held(b, "gm_war_cry")
    strike = held(b, "gm_strike")
    assert war.rank == 1
    play(b, "gm_sharpen", strike)
    assert war.rank == 2
    play(b, "gm_double_swing", strike)
    assert war.rank == 2                         # раз за ход
    b.turn += 1
    play(b, "gm_war_cry", strike)
    assert war.rank == 3
    b.finish_into_run()
    assert war.rank == 1
    # Незавершённый бой тоже не должен протаскивать ранг в следующий.
    war.rank = 3
    b2 = GroveBattle(ED, j)
    assert next(c for c in b2.run.deck if c.cid == "gm_war_cry").rank == 1


def test_live_hand_buff_choice_and_tuple_preview_in_fight_screen():
    from grove.screens import GroveFightScreen, GroveGame
    from tests.test_grove_fixes import paint, ready_pygame
    ready_pygame()
    j, b = make_battle("merc", ["gm_mentor", "gm_strike"], foe_hp=500)
    g = GroveGame(j, ED, "oak")
    g.sync_ground = True
    g.volume_enabled = False
    s = g.scene = GroveFightScreen(g, b)
    paint(s)
    b.energy = 99
    mentor = held(b, "gm_mentor")
    strike = held(b, "gm_strike")
    assert strike in b.targets(mentor, "main")
    s.fire(mentor, "main", strike)
    for _ in range(90):
        if not s.busy:
            break
        s.update(.025)
        paint(s)
    assert not s.busy and b.temper[strike.uid] == 3 and b.hero.ds["strength"] == 1
    preview = b.damage_preview(strike, "main")
    strike.preview = {"main": preview, "alt": []}
    assert "@{10}" in M.phrase(strike.d["main"], preview=preview, tags=strike.tags)
    paint(s)
