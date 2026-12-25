from deck.model import Card
from deck.relic_choice import RelicChoice
from grove.forecast import forecast_play
from grove import hunter_cards, merc_cards
from grove.voyage_battle import VoyageBattle
from tests.test_grove_voyage import draft, ED
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put


def fight(*cards, **kwargs):
    return make_battle("merc" if cards[0].startswith("gm_") else "hunter", cards, energy=30, **kwargs)[1]


def test_focus_pierces_and_forecast_is_isolated():
    b = fight("gh_focus_ring", "gh_quiver", "gh_shot_aim")
    a, c = b.foes()
    put(b, c, (2, 3))
    b.discard.append(Card("gh_trap", b.run.defs))
    play(b, "gh_focus_ring")
    assert b.hero.ds["focus"] and b.double_attacks == 1
    assert "gh_focus_ring" not in [x.cid for x in b.powers]
    play(b, "gh_quiver")
    assert held(b, "gh_trap") and "gh_quiver" not in [x.cid for x in b.powers]
    preview = forecast_play(b, held(b, "gh_shot_aim"), "main", a)
    assert len(preview) == 2 and a.hp == c.hp == 100
    play(b, "gh_shot_aim", a)
    assert c.hp == 96 and a.hp < 100 and not b.hero.ds["focus"]
    for u in (a, c):
        assert preview[b.c.units.index(u)][0] == 100 - u.hp


def test_spikes_keep_moving_and_catch_forced_step():
    b = fight("gh_cover", "gh_spike_trap",
              marks={"gh_spike_trap": ["gh_s_trap_power"]})
    play(b, "gh_cover")
    assert "gh_cover" in [x.cid for x in b.powers]
    play(b, "gh_spike_trap", (3, 3))
    assert b.traps == {(2, 3): 6, (3, 3): 6, (4, 3): 6}
    a = b.foes()[0]
    finish(b.push(b.hero, a, 2))
    # Две ловушки по 6 и шаг с двумя стаками после первой.
    assert a.cell == (3, 3) and a.hp == 87 and a.ds["bleed"] == 4
    assert a.ds["mark"] == 0 and not a.ds["root"] and b.hero.shield == 10


def test_pit_and_ambush():
    b = fight("gh_master_trap", "gh_pit")
    a, c = b.foes()
    put(b, c, (4, 3))
    play(b, "gh_master_trap", (2, 4))
    play(b, "gh_pit", (2, 3))
    assert b.traps[(2, 4)] == 12 and b.traps[(2, 3)] == 6
    assert "gh_master_trap" not in [x.cid for x in b.powers]
    finish(b.push(b.hero, a, 2))
    assert a.hp == 94 and a.ds["root"] and c.cell == (3, 3)


def test_snare_pulls_through_trap_and_master_hits_only_rooted():
    b = fight("gh_trap", "gh_snare_shot", "gh_master_trap")
    a, c = b.foes()
    put(b, a, (4, 3))
    play(b, "gh_trap", (2, 3))
    play(b, "gh_snare_shot", a)
    assert a.cell == (2, 3) and a.hp == 92 and a.ds["root"] == 1
    assert not b.traps
    forecast = forecast_play(b, held(b, "gh_master_trap"), "main", (2, 4))
    assert forecast[b.c.units.index(a)][0] == 6 and a.hp == 92
    play(b, "gh_master_trap", (2, 4))
    assert (a.hp, c.hp) == (86, 100) and b.traps[(2, 4)] == 12


def test_charged_shot_repeats_only_on_last_energy():
    for energy, loss in ((2, 16), (3, 8)):
        b = fight("gh_field_rng_charged")
        b.energy = energy
        a = b.foes()[0]
        play(b, "gh_field_rng_charged", a)
        assert 100 - a.hp == loss and b.energy == energy - 2


def test_echo_marks_whole_line_when_triggered():
    b = fight("gh_shot", "gh_shot", "gh_echo_chase")
    a, c = b.foes()
    put(b, c, (3, 3))
    play(b, "gh_shot", a)
    assert held(b, "gh_echo_chase")
    play(b, "gh_shot", a)
    assert (a.hp, c.hp) == (87, 97)
    assert a.ds["mark"] == c.ds["mark"] == 2
    assert b.energy == 29  # Цепочка бесплатна, переход ко второму врагу даёт энергию.


def test_quiver_bottom_counts_itself_before_play():
    b = fight("gh_field_11", "gh_step", "gh_shot")
    play(b, "gh_field_11")
    assert sorted(c.cid for c in b.hand) == ["arrow", "gh_shot", "gh_step"]
    assert b.energy == 29
    b = fight("gh_field_11", "gh_step")
    b.energy = 1
    job = b.play(held(b, "gh_field_11"), "main", b.hero)
    choice = next(event for event in job if isinstance(event, RelicChoice))
    assert {cid for _, cid in choice.options} == {
        cid for cid, d in hunter_cards.TOKENS.items() if d["cost"] == 1}
    try:
        job.send("arrow_hook")
    except StopIteration:
        pass
    finish(job)
    assert len(b.hand) == 2 and held(b, "arrow_hook").cost == b.energy == 1


def test_blood_and_transfer():
    b = fight("gh_bloodmoon", "gh_alpha", "gh_shot", "gh_shot")
    a, c = b.foes()
    play(b, "gh_alpha", a)
    assert "gh_alpha" in [x.cid for x in b.powers]
    play(b, "gh_bloodmoon", a)
    assert "gh_bloodmoon" not in [x.cid for x in b.powers]
    assert (a.ds["bleed"], a.ds["mark"], b.hero.ds["hunt"]) == (2, 2, 0)
    a.hp = 1
    b.discard.append(Card("gh_mark_shot", b.run.defs))
    play(b, "gh_shot", a)
    assert not a.alive and c.ds["mark"] == 2 and held(b, "gh_mark_shot")


def test_hunt_switch_target_and_seal():
    b = fight("gh_pack", "gh_shot", "gh_set_shot", focus=True,
              marks={"gh_shot": ["gh_s_double_aim"]})
    a, c = b.foes()
    b.discard.append(Card("gh_step", b.run.defs))
    play(b, "gh_pack")
    assert held(b, "gh_step") and "gh_pack" not in [x.cid for x in b.powers]
    play(b, "gh_shot", a)
    assert b.hero.ds["hunt"] == 0
    before = b.energy
    c.ds["mark"] = 2
    b.discard.append(Card("gh_aim", b.run.defs))
    b.draw_pile.append(Card("gh_step", b.run.defs))
    play(b, "gh_set_shot", c)
    assert b.energy == before and held(b, "gh_aim") and held(b, "gh_step")


def test_watch_and_voluntary_movement():
    b = fight("gh_watch", "gh_big_scope", "gh_track")
    a = b.foes()[0]
    play(b, "gh_watch")
    play(b, "gh_big_scope", a)
    play(b, "gh_track")
    assert b.techniques.track and held(b, "arrow_signal")
    finish(b.push(b.hero, a, 1))
    assert a.hp == 100
    finish(b.walk(a, [(1, 3)]))
    assert a.hp < 100 and not b.techniques.watch
    finish(b.start_player_turn())
    assert b.hero.ds["focus"] and not b.techniques.track


def test_evasion_and_decoy():
    b = fight("gh_escape", "gh_shadow_step")
    a = b.foes()[0]
    b.discard.append(Card("gh_step", b.run.defs))
    play(b, "gh_escape")
    assert held(b, "gh_step") and b.hero.ds["evasion"] == 1
    assert "gh_escape" not in [x.cid for x in b.powers]
    hp = b.hero.hp
    finish(b.strike(a, b.hero, 7))
    assert b.hero.hp == hp and not b.hero.ds["evasion"]
    a.intent = {"kind": "melee", "dmg": 7}
    old, hp = b.hero.cell, b.hero.hp
    play(b, "gh_shadow_step")
    assert b.techniques.decoy == old and b.techniques.bait() is a
    finish(b.act(a))
    assert b.hero.hp == hp and b.techniques.decoy is None


def test_counter_and_anvil():
    b = fight("gm_counter_stance", "gm_anvil", "gm_rampart")
    for cid in ("gm_counter_stance", "gm_anvil", "gm_rampart"):
        play(b, cid)
    a, c = b.foes()
    start_a, start_c = a.cell, c.cell
    finish(b.strike(a, b.hero, 2))
    finish(b.react())
    # Наковальня срабатывает раз за ход: Надлом 2 и 3 урона первому ударившему
    assert a.ds["fracture"] == 2 and a.hp == 97 and c.ds["fracture"] == 0
    # Ответная стойка отталкивает первого полностью закрытого на 2 и даёт контратаку
    assert a.cell != start_a and c.cell == start_c and b.hero.ds["counter"] == 1
    finish(b.strike(c, b.hero, 2))
    finish(b.react())
    assert c.hp == 96 and b.hero.ds["counter"] == 0
    finish(b.start_player_turn())
    assert b.hero.shield == 11 and b.hero.ds["counter"] == 1


def test_collision_and_salvage():
    b = fight("gm_hammerfall", "gm_fault", "gm_harvest")
    a, c = b.foes()
    put(b, c, (2, 3))
    play(b, "gm_hammerfall", a)
    play(b, "gm_fault")
    play(b, "gm_harvest")
    energy = b.energy
    b.discard.extend([Card("gm_strike", b.run.defs), Card("gm_step", b.run.defs)])
    a.ds["fracture"] = 1
    a.hp = 1
    finish(b.push(b.hero, a, 1))
    assert not a.alive and c.hp <= 94 and b.energy == energy + 2
    assert held(b, "gm_step") and held(b, "gm_strike")


def test_pursuit_and_intercept():
    b = fight("gm_pursue", "gm_hold_line")
    a = b.foes()[0]
    play(b, "gm_pursue")
    play(b, "gm_hold_line")
    b.discard.append(Card("gm_step", b.run.defs))
    finish(b.push(b.hero, a, 2))
    assert b.hero.ds["momentum"] == 2 and held(b, "gm_step")
    finish(b.walk(a, [(2, 3), (1, 3), (1, 4)]))
    assert a.hp == 95 and a.cell == (1, 3)


def test_march_bastion_and_power_seal():
    b = fight("gm_march", "gm_bastion", "gm_guard", marks={"gm_march": ["gm_s_first_step"]})
    play(b, "gm_march")
    assert b.hero.ds["momentum"] == 3
    play(b, "gm_bastion")
    play(b, "gm_guard")
    finish(b.walk(b.hero, [(0, 2), (0, 1)]))
    assert b.hero.shield == 13 and b.hero.ds["thorns"] == 2


def test_pin_uses_mark_before_attack():
    b = fight("gh_shot", "gh_mark_shot", marks={"gh_shot": ["gh_s_pin"], "gh_mark_shot": ["gh_s_pin"]})
    a, c = b.foes()
    a.ds["mark"] = 2
    play(b, "gh_shot", a)
    play(b, "gh_mark_shot", c)
    assert a.ds["root"] == 1 and not c.ds["root"]


def test_inertia_choice_and_backhand():
    b = fight("gm_inertia", "gm_backhand", momentum=3)
    a = b.foes()[0]
    card = held(b, "gm_inertia")
    assert forecast_play(b, card, "main", a)
    job = b.play(card, "main", a)
    for event in job:
        if isinstance(event, RelicChoice):
            finish_after = event.options[-1][1]
            try:
                job.send(finish_after)
            except StopIteration:
                break
    assert b.hero.cell == (1, 3) and not b.hero.ds["momentum"]
    put(b, a, (2, 3))
    play(b, "gm_backhand", a)
    assert a.cell == (0, 3)


def test_voyage_power_pool_and_play():
    for hero, module in (("hunter", hunter_cards), ("merc", merc_cards)):
        j, v = draft(hero)
        for _ in range(3):
            v.collect(0, [])
        v.launch()
        powers = [cid for cid, d in module.CARDS.items() if d["type"] == "power"]
        assert set(powers) <= set(j.catalogue())
        b = VoyageBattle(ED, j)
        b.energy = 60
        for cid in powers:
            c = Card(cid, j.run.defs)
            b.hand = [c]
            if c.d["main"]["target"] == "enemy":
                put(b, b.foes()[0], (b.hero.cell[0] + 1, b.hero.cell[1]))
            play(b, cid)
            assert c in b.powers and c in b.exhaust
