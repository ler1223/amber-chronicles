"""Охотница без пассивок: одна база, карты-улучшения и анимации на всех стадиях."""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import deck.model as M  # noqa: E402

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


def hunter_cards():
    return {cid: card for cid, card in CARDS.items() if cid.startswith("h_")}


def profile(card, option):
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in sorted(x.items()) if k not in ("vfx", "name")}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return x

    merged = {k: clean(v) for k, v in card.items() if k in ("main", "power", "cost", "type")}
    merged.update({k: clean(v) for k, v in option.items() if k != "label"})
    return json.dumps(merged, ensure_ascii=False, sort_keys=True)


def test_hunter_has_no_passives_and_one_starter():
    hero = DATA["heroes"]["heroes"]["hunter"]
    for key in ("passives", "starter_by_variant", "rewards_by_variant", "reward_guarantee"):
        assert key not in hero, key
    run = M.Run(data=DATA, seed=1, hero="hunter")
    assert len(run.deck) == 12
    assert "h_marking" in {c.cid for c in run.deck}


def test_hunter_upgrade_cards_are_rewards():
    hero = DATA["heroes"]["heroes"]["hunter"]
    for cid, mod in (("h_up_range", "hunter_range"), ("h_up_mark", "hunter_mark"),
                     ("h_up_quiver", "hunter_quiver"), ("h_up_chain", "hunter_chain")):
        card = CARDS[cid]
        assert card["type"] == "power" and card["main"]["power"]["mod"] == mod
        assert card["no_insight"]
        assert cid in hero["rewards"]


def test_every_hunter_stage_has_animated_vfx():
    for cid, card in hunter_cards().items():
        for main in nodes(card):
            vfx = main.get("vfx")
            assert vfx, (cid, main.get("target"))
            assert vfx in VFX, (cid, vfx)
            assert not SKILLS.get(vfx, {}).get("channel"), (cid, vfx)


def test_hunter_insights_are_distinct():
    for cid, card in hunter_cards().items():
        growth = card.get("growth") or []
        if not growth:
            continue
        seen = {}
        for option in growth[0].get("options") or []:
            key = profile(card, option)
            assert key not in seen, (cid, seen.get(key), option.get("label"))
            seen[key] = option.get("label")
