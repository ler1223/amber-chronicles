"""Пилот прозрений Пиромантки: 5 веток, без массовой потери HP."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import deck.model as M  # noqa: E402

DATA = M.load()
PILOT = ("p_bolt", "p_ward", "p_stride", "p_fireball", "p_flash", "p_meteor")


def test_pilot_has_five_named_branches():
    for cid in PILOT:
        card = DATA["cards"]["cards"][cid]
        options = card["growth"][0]["options"]
        assert len(options) == 5, cid
        labels = [o["label"] for o in options]
        assert len(set(labels)) == 5, (cid, labels)
        assert all(label.strip() for label in labels), cid


def test_pilot_levels_match_base_tiers():
    for cid in PILOT:
        card = DATA["cards"]["cards"][cid]
        base = card["levels"]
        for option in card["growth"][0]["options"]:
            levels = option.get("levels") or []
            assert len(levels) == len(base), (cid, option["label"])
            for level, base_level in zip(levels, base):
                assert isinstance(level.get("heat"), int) and level["heat"] >= 0
                assert level.get("main", {}).get("target")


def test_heat_is_used_as_a_price():
    for cid in ("p_bolt", "p_stride", "p_fireball", "p_meteor"):
        card = DATA["cards"]["cards"][cid]
        base = card["levels"]
        assert any(
            any(level["heat"] > base_level["heat"] for level, base_level in zip(option["levels"], base))
            for option in card["growth"][0]["options"]
        ), cid


def test_pilot_branches_are_playable_and_avoid_hp_cost():
    for cid in PILOT:
        for pick in range(5):
            card = M.Card(cid, DATA["cards"]["cards"], picks=[pick])
            text = card.text("main")
            assert text and text != "—", (cid, pick)
            raw = str(card.d.get("levels"))
            assert "lose_hp" not in raw, (cid, pick)
