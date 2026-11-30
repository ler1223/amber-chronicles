"""Алтарь тегов: тег на карту, три карты/три тега, сохранение."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deck import model as M  # noqa: E402
from deck import save as SV  # noqa: E402
from deck.game import DescentGame  # noqa: E402

DATA = M.load()
DEFS = DATA["cards"]["cards"]
GODS = DATA["gods"]["gods"]


class Dummy:
    def __init__(self, run):
        self.run = run

    _tag_altar_tags = DescentGame._tag_altar_tags
    _tag_altar_cards = DescentGame._tag_altar_cards


def fresh_run():
    return M.Run(seed=1, hero="merc", starter=["strike", "defend"] * 5)


def test_card_gets_one_altar_tag_and_keeps_effect():
    run = fresh_run()
    card = run.deck[0]
    tag = next(t for t in M.ALTAR_TAGS if t not in card.tag_ids)
    assert card.add_tag(tag) is True
    assert tag in card.tag_ids
    assert tag in card.d["tags"]
    assert card.added_tags == (tag,)
    assert card.add_tag("fire" if tag != "fire" else "strike") is False


def test_altar_offers_three_distinct_cards_and_three_tags():
    game = Dummy(fresh_run())
    cards = DescentGame._tag_altar_cards(game)
    assert 1 <= len(cards) <= 3
    assert len({c.cid for c in cards}) == len(cards)
    assert all(not c.added_tags for c in cards)
    tags = DescentGame._tag_altar_tags(game, cards[0])
    assert 1 <= len(tags) <= 3
    assert all(t not in cards[0].tag_ids for t in tags)
    assert all(t in M.ALTAR_TAGS for t in tags)
    assert any(t in M.ALTAR_PRIORITY_TAGS for t in tags)


def test_rule_tag_grants_actual_rule():
    run = fresh_run()
    retain = M.Card("strike", DEFS)
    assert retain.add_tag("retain")
    assert "retain" in M.card_rules(retain.d)
    exhaust = M.Card("defend", DEFS)
    assert exhaust.add_tag("exhaust_2")
    assert "exhaust_2" in M.card_rules(exhaust.d)
    assert M.exhaust_limit(M.card_rules(exhaust.d)) == 2
    broken = M.Card("strike", DEFS)
    assert broken.add_tag("unactivatable") is False


def test_altar_tag_survives_save_and_load():
    run = fresh_run()
    card = run.deck[0]
    tag = next(t for t in M.ALTAR_TAGS if t not in card.tag_ids)
    card.add_tag(tag)
    back = SV.card_from(SV.card_to(card), DEFS, GODS)
    assert back.added_tags == card.added_tags
    assert tag in back.tag_ids


def test_tag_altar_node_has_weight_and_rule_tags():
    run = fresh_run()
    assert run.floor_cfg["weights"]["tag_altar"] > 0
    assert "unique" not in M.ALTAR_TAGS
    assert "unactivatable" not in M.ALTAR_TAGS
    assert {"retain", "exhaust", "chain", "resonance"} <= set(M.ALTAR_TAGS)


def test_tag_altar_has_map_presentation():
    from deck.ui import NODE_COLORS, NODE_GLYPH, NODE_NAMES
    assert "tag_altar" in NODE_COLORS
    assert "tag_altar" in NODE_NAMES
    assert "tag_altar" in NODE_GLYPH
