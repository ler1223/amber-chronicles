import pytest

from deck import model as M
from deck.battle import finish
from grove.combat import GroveBattle
from grove.pyro_cards import CARDS, SEALS
from grove.run import Journey
from grove.trials import TrialJourney, TRIAL_BOSSES
from grove.voyage import Voyage
from grove.voyage_battle import VoyageBattle
from test_deck import put
from tests.test_expedition import ED


def school(level=1, path=None):
    j = Journey(path, 5, "pyro")
    j.cleared = {1, 2, 3}
    j.start(level)
    return j


def test_trial_chip_marks_neutral_cards_for_heat():
    j = school()
    j.run.deck.append(M.Card("brace", j.run.defs))
    j.stage = len(j.sortie.route) - 1
    trial = TrialJourney(j, j.capture_boss_chip(), next(iter(TRIAL_BOSSES)))
    assert all(c.uses_heat for c in trial.run.deck)


def test_basic_alternate_is_reusable_heat():
    b = GroveBattle(ED, school())
    assert b.hero.ds["heat"] == 4
    c = next(c for c in b.hand if c.cid in ("p_bolt", "p_ward", "p_stride"))
    finish(b.play(c, "alt", b.targets(c, "alt")[0]))
    assert b.hero.ds["heat"] == 5
    assert c in b.used and c not in b.exhaust
    finish(b.end_turn())
    assert b.hero.ds["heat"] == 7


def fight(*ids, heat=4, marks=None):
    j = school()
    j.custom = True
    j.run.album = j.run.deck = [M.Card("gp_" + key, j.run.defs) for key in ids]
    j.run._mark_heat_payment(j.run.deck)
    for c in j.run.deck:
        j.marks[c.uid] = [{"key": "gp_" + key, "partner": None} for key in (marks or {}).get(c.cid[3:], ())]
    j.refresh_pyro()
    b = GroveBattle(ED, j)
    b.hero.ds["heat"] = heat
    for x, e in enumerate(b.foes(), 2):
        put(b, e, (x, 3))
        e.hp = e.max_hp = 100
    return b


def held(b, key):
    return next(c for c in b.hand if c.cid == "gp_" + key)


def play(b, key, target=None, mode="main"):
    c = held(b, key)
    ts = b.targets(c, mode)
    assert ts
    finish(b.play(c, mode, target if target is not None else ts[0]))
    assert c not in b.hand or "finale" in M.card_rules(c.d)


@pytest.mark.parametrize("level,tag", [(1, "Перегрев"), (2, "Топка"), (3, "Ритуал")])
def test_schools_rewards_and_reload(level, tag, tmp_path):
    j = school(level, tmp_path / "pyro.json")
    assert j.sortie.theme == tag and len(j.run.deck) == 10
    assert len(set(j.sortie.cards)) == 7
    assert all(c.uses_heat for c in j.run.deck)
    loaded = Journey(j.path)
    assert [c.d for c in loaded.run.deck] == [c.d for c in j.run.deck]
    b = GroveBattle(ED, loaded)
    assert set(c.cid for c in b.hand) == set(j.sortie.opening)
    assert "gp_sun" in loaded.card_pool()
    assert "gp_sun" in loaded.offers()
    assert set(loaded.offers()) <= set(loaded.card_pool()) | {"skip"}
    loaded.reward_step = "seals"
    assert set(loaded.offers()) - {"skip"} <= SEALS.keys()


@pytest.mark.parametrize("cid", CARDS)
def test_all_spells_play_and_pay_heat(cid):
    key = cid[3:]
    b = fight(key, "coal", heat=12)
    c = held(b, key)
    assert c.text("main") and c.d["main"]["vfx"] and c.uses_heat
    play(b, key, (2, 3) if c.d["main"]["target"] == "area" else None)
    assert 0 <= b.hero.ds["heat"] <= 20
    if "balance" in c.d["main"]:
        assert len(b.rituals) == 1
        assert [e.hp for e in b.foes()] == [100, 100]
        finish(b.start_player_turn())
        if key == "mouth":
            from grove import pyro
            assert b.rituals[0].damage == 26
            finish(pyro.trigger(b))
        assert not b.rituals and any(e.hp < 100 for e in b.foes())


@pytest.mark.parametrize("heat,early,remaining", [(9, False, [91, 100]), (10, False, [86, 86]), (9, True, [86, 86])])
def test_heat_threshold_before_payment(heat, early, remaining):
    b = fight("white", heat=heat, marks={"white": ["early"]} if early else {})
    for e in b.foes():
        e.shield = 5
    play(b, "white")
    assert b.hero.ds["heat"] == heat - 4
    assert [e.hp for e in b.foes()] == remaining
    if early or heat == 10:
        assert all(e.shield == 5 for e in b.foes())


def test_fuel_exhausts_only_chosen_card_and_scales_payoff():
    b = fight("furnace", "coal", "spear", "squall", heat=7, marks={"coal": ["brick"]})
    victim = held(b, "coal")
    play(b, "furnace", victim)
    assert victim in b.exhaust and victim in b.run.deck
    assert (b.fuel_spent, b.hero.shield, b.hero.ds["heat"]) == (1, 4, 9)
    assert b.damage_preview(held(b, "spear"), "main") == [11]
    play(b, "spear")
    play(b, "squall")
    assert [e.hp for e in b.foes()] == [80, 91]


def test_ritual_hits_current_occupants_after_regen():
    b = fight("eruption", heat=6)
    play(b, "eruption", (2, 3))
    first, second = b.foes()
    put(b, first, (2, 0))
    put(b, second, (3, 4))
    finish(b.start_player_turn())
    assert (first.hp, second.hp, b.hero.ds["heat"]) == (100, 76, 0)
    assert not b.rituals


def test_ritual_resolution_yields_typed_wait_not_float():
    b = fight("eruption", heat=6)
    play(b, "eruption", (2, 3))
    steps = list(b.start_player_turn())
    assert ("wait", .2) in steps
    assert all(step is None or isinstance(step, tuple) for step in steps)


def test_failed_ritual_never_retries_or_drains_remaining_heat():
    b = fight("eruption")
    play(b, "eruption", (2, 3))
    finish(b.start_player_turn())
    assert not b.rituals and b.hero.ds["heat"] == 4
    finish(b.start_player_turn())
    assert b.hero.ds["heat"] == 6 and all(e.hp == 100 for e in b.foes())


def test_real_ritual_opening_and_forecast():
    from grove.pyro import forecast
    b = GroveBattle(ED, school(3))
    play(b, "eruption", (3, 3))
    assert forecast(b) == 4
    play(b, "breath")
    ward = next(c for c in b.hand if c.cid == "p_ward")
    finish(b.play(ward, "alt", b.hero))
    assert forecast(b) == 6
    finish(b.end_turn())
    assert not b.rituals and b.turn == 2 and b.hero.ds["heat"] == 0


def test_legacy_pyro_deck_survives_and_new_rewards_use_heat(tmp_path):
    j = school(2, tmp_path / "old.json")
    j.run.variant = "ash"
    j.run.album = j.run.deck = [M.Card(k, j.run.defs) for k in (
        "p_bolt", "p_bolt", "p_ward", "p_stride", "p_stride", "p_tl_make",
        "p_tl_taste", "p_tl_feast", "p_tl_blight", "p_tl_rite")]
    j.marks = {j.run.deck[5].uid: [dict(key="ashfall", partner=None)]}
    j.save()
    loaded = Journey(j.path)
    assert loaded.marks == j.marks
    assert [c.cid for c in loaded.run.deck] == [c.cid for c in j.run.deck]
    assert len(GroveBattle(ED, loaded).hand) == 5
    loaded.phase = "reward"
    loaded.accept("gp_sun")
    assert next(c for c in loaded.run.deck if c.cid == "gp_sun").uses_heat


def test_ritual_seals_stack_and_change_payment_and_geometry():
    b = fight("eruption", heat=8, marks={"eruption": ["advance", "rift", "patience"]})
    first, second = b.foes()
    put(b, second, (3, 4))
    play(b, "eruption", (2, 3))
    assert b.hero.ds["heat"] == 5 and b.rituals[0].cost == 5
    finish(b.start_player_turn())
    assert (first.hp, second.hp, b.hero.ds["heat"]) == (28, 100, 2)


@pytest.mark.parametrize("keys,heat,hp", [
    ([], 8, [88, 88]), (["lens"], 8, [64, 100]), (["draft"], 5, [93, 93]),
    (["lens", "draft"], 6, [73, 100]), (["edge"], 12, [82, 82]),
])
def test_sun_and_seals(keys, heat, hp):
    b = fight("sun", heat=heat, marks={"sun": keys})
    c = held(b, "sun")
    b.hero.ds["heat"] = 3
    assert not b.targets(c, "main")
    b.hero.ds["heat"] = heat
    assert b.damage_preview(c, "main") == [100 - hp[0]]
    play(b, "sun")
    assert [e.hp for e in b.foes()] == hp
    assert b.hero.ds["heat"] == (0 if "draft" in keys else heat - 8)


def test_alt_seals_and_retained_sun():
    b = fight("sun", "coal", marks={"sun": ["crucible"], "coal": ["fan"]})
    play(b, "coal", mode="alt")
    assert b.hero.ds["heat"] == 6 and not b.fuel_spent
    finish(b.end_turn())
    assert held(b, "sun") in b.hand
    play(b, "sun", mode="alt")
    assert b.hero.ds["heat"] == 11 and not b.exhaust


def test_voyage_packs_isolation_and_seals(tmp_path):
    j = Journey(tmp_path / "draft.json", 7, "pyro")
    j.start(4, draft=True)
    v = Voyage(j)
    assert not {"fifth", "weave", "chaos"} & set(v.s["choices"])
    v.choose_global(v.s["choices"][0])
    assert SEALS.keys() <= set(v.pool())
    assert not {"perfect", "still", "split", "last", "wake", "delay", "void"} & set(v.pool())
    for _ in range(3):
        p = v.reveal(0)
        choices = [i for i, item in enumerate(p["items"]) if item["cid"] in p["opening"]]
        assert len(choices) == 2
        v.collect(0, choices)
    c = next(c for c in j.run.album if c.cid == "gp_sun")
    v.s["stock"].append("gp_lens")
    v.install(c, "gp_lens")
    loaded = Journey(j.path)
    assert loaded.card_by_uid(c.uid).d["main"]["target"] == "enemy"
    assert all(c.uses_heat for c in loaded.run.album)
    assert not (CARDS.keys() & Journey(None, 5, "elf").data["cards"]["cards"].keys())
    assert not (CARDS.keys() & M.load()["cards"]["cards"].keys())
    assert len(CARDS) == len({tuple(d["ill"]) for d in CARDS.values()}) == 171
    assert len(SEALS) == 76 and len(v.pool()) == 96
    assert VoyageBattle(ED, loaded).hero.ds["heat"] == 4
