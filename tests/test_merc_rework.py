"""Наёмник без пассивки: Разгон и столкновения — база, «Натиск» — карта-улучшение."""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import deck.model as M  # noqa: E402
from deck.battle import Battle, finish  # noqa: E402
from test_expedition import ED  # noqa: E402

DATA = M.load()
CARDS = DATA["cards"]["cards"]
VFX = json.load(open(os.path.join(ROOT, "data", "vfx.json"), encoding="utf-8"))["skills"]
SKILLS = json.load(open(os.path.join(ROOT, "data", "skills.json"), encoding="utf-8"))


def nodes(card):
    if card.get("main"):
        yield card["main"]
    for level in card.get("levels") or []:
        if level.get("main"):
            yield level["main"]
    for tier in card.get("growth") or []:
        for option in tier.get("options") or []:
            if option.get("main"):
                yield option["main"]
            for level in option.get("levels") or []:
                if level.get("main"):
                    yield level["main"]


def merc_cards():
    return {cid: card for cid, card in CARDS.items() if cid.startswith("m_")}


def test_merc_has_no_passives():
    hero = DATA["heroes"]["heroes"]["merc"]
    for key in ("passives", "starter_by_variant", "rewards_by_variant", "reward_guarantee"):
        assert key not in hero, key
    run = M.Run(data=DATA, seed=1, hero="merc")
    assert run.variant is None
    assert len(run.deck) == 12
    assert "m_up_press" in hero["rewards"]


def test_merc_press_is_an_upgrade_card():
    card = CARDS["m_up_press"]
    assert card["type"] == "power"
    assert card["main"]["power"]["mod"] == "merc_press"
    assert card["no_insight"]


def test_merc_press_works_when_played():
    run = M.Run(data=DATA, seed=1, hero="merc")
    b = Battle(ED, run, run.fights[0], seed=1)
    upgrade = M.Card("m_up_press", run.defs)
    b.hand.append(upgrade)
    b.energy = 9
    finish(b.play(upgrade, "main", b.hero))
    assert b.has_mod("merc_press")
    assert "толчок" in M.Card("m_up_press", run.defs).text("main").lower()

    h = b.hero
    foe = b.foes()[0]
    b.energy = 9
    foe.cell = foe.prev_cell = (h.cell[0] + 1, h.cell[1])
    ring = M.Card("m_ring", run.defs)
    b.hand.append(ring)
    finish(b.play(ring, "main", h))
    assert h.ds["momentum"] >= 1          # толчок дал Разгон


def test_every_merc_stage_has_animated_vfx():
    for cid, card in merc_cards().items():
        for main in nodes(card):
            vfx = main.get("vfx")
            assert vfx, (cid, main.get("target"))
            assert vfx in VFX, (cid, vfx)
            assert not SKILLS.get(vfx, {}).get("channel"), (cid, vfx)


def test_merc_insights_are_distinct():
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in sorted(x.items()) if k not in ("vfx", "name")}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return x

    for cid, card in merc_cards().items():
        growth = card.get("growth") or []
        if not growth:
            continue
        seen = {}
        for option in growth[0].get("options") or []:
            merged = {k: clean(v) for k, v in card.items() if k in ("main", "cost", "type")}
            merged.update({k: clean(v) for k, v in option.items() if k != "label"})
            key = json.dumps(merged, ensure_ascii=False, sort_keys=True)
            assert key not in seen, (cid, seen.get(key), option.get("label"))
            seen[key] = option.get("label")
