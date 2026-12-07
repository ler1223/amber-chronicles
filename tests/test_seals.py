import json
import os
import random

from deck import model as M
from deck import save as S
from deck import card_seals


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = json.load(open(os.path.join(ROOT, "data", "deck", "cards.json"), encoding="utf-8"))


def card(cid, picks=None, seal=None):
    return M.Card(cid, DATA["cards"], picks=picks or [], seal=seal)


def test_seal_requires_insight():
    assert not card_seals.can_receive(card("p_bolt"))
    assert card_seals.can_receive(card("p_bolt", picks=[0]))
    assert not card_seals.can_receive(card("m_up_press"))
    assert not card_seals.can_receive(card("t_tlen"))


def test_simple_seal_burn_single_target():
    c = card("p_bolt", picks=[0], seal="burn3")
    assert {"op": "burn", "n": 3} in c.d["main"]["do"]
    assert "Горение 3" in c.text("main")


def test_simple_seal_burn_aoe_is_two():
    c = card("p_fireball", picks=[0], seal="burn3")
    assert {"op": "burn", "n": 2} in c.d["main"]["do"]
    assert "Горение 2" in c.text("main")


def test_simple_seal_mark_aoe_is_two():
    c = card("p_fireball", picks=[0], seal="mark3")
    assert {"op": "mark", "n": 2} in c.d["main"]["do"]


def test_simple_draw_and_block():
    assert {"op": "draw", "n": 1} in card("p_bolt", picks=[0], seal="draw").d["main"]["do"]
    assert {"op": "block", "n": 2} in card("p_bolt", picks=[0], seal="block").d["main"]["do"]


def test_target_seals_not_on_power_or_zero_cost():
    power = card("battle_rage", picks=[0])
    assert not card_seals.compatible(power, "burn3")
    assert card_seals.compatible(power, "draw")
    zero = card("h_backstep", picks=[0])
    assert not card_seals.compatible(zero, "sacrifice")
    assert card_seals.compatible(zero, "draw")


def test_echo_needs_single_target_and_tag():
    assert card_seals.compatible(card("p_bolt", picks=[0]), "echo")
    assert not card_seals.compatible(card("p_fireball", picks=[0]), "echo")


def test_available_lists_all_implemented_seals():
    ids = card_seals.available(card("p_bolt", picks=[0]))
    assert "draw" in ids and "burn3" in ids
    assert "first_light" in ids and "tide" in ids
    assert all(card_seals.SEALS[sid]["implemented"] for sid in ids)


def test_seal_survives_save_load():
    c = card("p_bolt", picks=[0], seal="burn3")
    back = S.card_from(S.card_to(c), DATA["cards"], {})
    assert back.seal == "burn3"
    assert {"op": "burn", "n": 3} in back.d["main"]["do"]


def test_run_seals_survive_save_load():
    data = M.load()
    run = M.Run(data=data, seed=1, hero="merc")
    run.seals = ["burn3"]
    back = S.run_from(data, S.run_to(run))
    assert back.seals == ["burn3"]


def test_roll_returns_compatible_implemented():
    c = card("p_bolt", picks=[0])
    opts = card_seals.roll(c, random.Random(1), "elite")
    assert 2 <= len(opts) <= 3
    assert all(card_seals.compatible(c, sid) for sid in opts)
    assert all(card_seals.SEALS[sid]["implemented"] for sid in opts)
    assert card_seals.roll(card("p_bolt"), random.Random(1), "elite") == []


def _insight_card(run, seal_id=None):
    for c in run.deck:
        if c.growth_next() is None:
            continue
        c.picks = [0]
        c._d = None
        if seal_id is None or card_seals.compatible(c, seal_id):
            return c
    raise AssertionError("нет карты с прозрением")


def _game_with_seals(seed=4):
    from deck import profile as P
    from deck.game import DescentGame

    g = DescentGame(seed=seed)
    g.save_settings = False
    g.profile = P.default()
    g.profile["max_milestone"] = 2
    g.profile["last_milestone"] = 2
    g.start_run("pyro")
    return g


def test_seals_require_milestone_two():
    from deck import profile as P
    from deck.game import DescentGame

    g = DescentGame(seed=4)
    g.save_settings = False
    g.profile = P.default()
    g.start_run("pyro")
    assert not g.run.has_unlock("seals")
    assert "seals" not in g.run.milestone_cfg["unlocks"]


def test_offer_seal_card_then_choice():
    from deck.ui import ChoiceScreen, DeckScreen, MapScreen

    g = _game_with_seals()
    card = _insight_card(g.run)
    g.offer_seal("elite")
    assert isinstance(g.scene, DeckScreen)
    g.scene.on_pick(card)
    assert isinstance(g.scene, ChoiceScreen)
    assert len(g.scene.options) == 3
    sid = g.scene.options[0][2]
    g.scene.on_pick(sid)
    assert card.seal == sid
    assert isinstance(g.scene, MapScreen)


def test_inventory_seal_applies_to_compatible_card():
    from deck.ui import ChoiceScreen, DeckScreen, MapScreen

    g = _game_with_seals()
    card = _insight_card(g.run, "mark3")
    g.run.seals = ["mark3"]
    g.open_seals()
    assert isinstance(g.scene, ChoiceScreen)
    g.scene.on_pick("mark3")
    assert isinstance(g.scene, DeckScreen)
    g.scene.on_pick(card)
    assert card.seal == "mark3"
    assert g.run.seals == []
    assert isinstance(g.scene, MapScreen)
