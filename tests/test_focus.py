import pytest

from deck import focus
from deck import model as M
from deck import save as S


DATA = M.load()


def test_focus_normalize_and_match():
    assert focus.normalize({"kind": "tag", "value": "fire"}) == {"kind": "tag", "value": "fire"}
    assert focus.normalize({"kind": "rarity", "value": 3}) == {"kind": "rarity", "value": 3}
    assert focus.normalize({"kind": "rarity", "value": 9}) is None
    assert focus.matches({"kind": "tag", "value": "fire"}, 2, {"fire", "burn"})
    assert not focus.matches({"kind": "tag", "value": "fire"}, 2, {"mark"})
    assert focus.matches({"kind": "rarity", "value": 3}, 3, ())
    assert focus.weight({"kind": "tag", "value": "fire"}, 2, {"fire"}) == 2.0
    assert focus.weight({"kind": "tag", "value": "fire"}, 2, {"mark"}) == 1.0


def test_focus_requires_milestone_three():
    run = M.Run(data=DATA, seed=1, hero="pyro", milestone=2,
                focus={"kind": "tag", "value": "fire"})
    assert run.focus is None
    run = M.Run(data=DATA, seed=1, hero="pyro", milestone=3,
                focus={"kind": "tag", "value": "fire"})
    assert run.focus == {"kind": "tag", "value": "fire"}
    assert run.focus_matches("p_bolt")


def test_focus_survives_save_load():
    run = M.Run(data=DATA, seed=1, hero="pyro", milestone=3,
                focus={"kind": "tag", "value": "fire"})
    run.special_bought = {"rare_only"}
    back = S.run_from(DATA, S.run_to(run))
    assert back.focus == {"kind": "tag", "value": "fire"}
    assert back.special_bought == {"rare_only"}


def test_rare_and_legendary_packs():
    run = M.Run(data=DATA, seed=1, hero="pyro", difficulty="normal", milestone=4)
    rare = run.roll_blister("rare_only")
    assert len(rare) == 3
    assert all(c.rarity == 3 for c in rare)
    leg = run.roll_blister("legendary_only")
    assert len(leg) == 1
    assert leg[0].rarity == 4


def test_tag_pack_only_focus_tag():
    run = M.Run(data=DATA, seed=1, hero="pyro", difficulty="normal", milestone=3,
                focus={"kind": "tag", "value": "fire"})
    cards = run.roll_blister("tag")
    assert len(cards) == 3
    assert all("fire" in M.card_tag_ids(run.defs[c.cid]) for c in cards)


def test_focus_does_not_affect_special_packs():
    plain = M.Run(data=DATA, seed=1, hero="pyro", difficulty="normal", milestone=4)
    focused = M.Run(data=DATA, seed=1, hero="pyro", difficulty="normal", milestone=4,
                    focus={"kind": "tag", "value": "fire"})
    assert [c.cid for c in plain.roll_blister("rare_only")] == \
           [c.cid for c in focused.roll_blister("rare_only")]
    assert [c.cid for c in plain.roll_blister("legendary_only")] == \
           [c.cid for c in focused.roll_blister("legendary_only")]


def test_deep_focus_guarantees_focus_card():
    run = M.Run(data=DATA, seed=1, hero="pyro", difficulty="normal", milestone=5,
                focus={"kind": "tag", "value": "fire"})
    assert run.has_unlock("deep_focus")
    cards = run.roll_blister("basic")
    assert any(run.focus_matches(c.cid) for c in cards)


def test_focus_screen_sets_focus():
    from deck.game import DescentGame
    from deck.ui import ChoiceScreen, HeroSelect

    g = DescentGame(seed=1)
    g.save_settings = False
    g.profile = {"version": 1, "max_milestone": 3, "last_milestone": 3,
                 "wins": 0, "best_depth": 0}
    hs = HeroSelect(g)
    hs.milestone = 3
    hs.open_focus()
    assert isinstance(g.scene, ChoiceScreen) and g.scene.options
    option = g.scene.options[0][2]
    g.scene.on_pick(option)
    assert hs.focus == option
    assert g.scene is hs
    assert hs.focus_label() != "Фокус"
