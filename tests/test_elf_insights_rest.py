"""Массовый проход прозрений эльфа: структура и проигрываемость оставшихся карт."""
import json

from deck import model as M
from deck.battle import finish
from test_deck import hero_battle, put

DONE = {
    "e_basic_attack", "e_basic_defense", "e_basic_move", "e_firefly", "e_moon_shield",
    "e_call_fae", "e_fae_ring", "e_pollen", "e_fae_crown", "e_forest_pact",
    "e_star_well", "e_morning_star", "e_twoleaf", "e_grove_compass", "e_twin_stars",
    "e_moon_arrow", "e_sleep", "e_thorn_court", "e_fate_thread", "e_fae_roar",
}


def remaining(run):
    return {cid: d for cid, d in run.defs.items()
            if cid.startswith("e_") and d.get("growth") and d.get("category") != "token"
            and cid not in DONE}


def test_all_remaining_cards_have_five_named_distinct_branches():
    run = M.Run(seed=1, hero="elf")
    cards = remaining(run)
    assert len(cards) == 65
    for cid, d in cards.items():
        opts = d["growth"][0]["options"]
        assert len(opts) == 5, cid
        assert len({o["label"] for o in opts}) == 5, cid
        assert len({o["name"] for o in opts}) == 5, cid
        assert len({json.dumps(o["main"], sort_keys=True, ensure_ascii=False) for o in opts}) == 5, cid


def test_remaining_insights_play_without_errors():
    run = M.Run(seed=1, hero="elf")
    for cid, d in remaining(run).items():
        for idx in range(5):
            c = M.Card(cid, run.defs, picks=[idx])
            if "unactivatable" in M.card_rules(c.d):
                continue
            b, _ = hero_battle("elf")
            b.energy = 9
            b.hero.ds["fae"] = 6
            b.hero.hp = max(1, b.hero.max_hp - 5)
            b.hand = [c]
            main = c.d["main"]
            target = main.get("target")
            if target == "plant":
                b.hand.append(M.Card("e_firefly", b.run.defs))
            elif target == "plant_ally":
                p = next(x for x in b.c.grid.cells if b.free(x))
                b.garden.spawn_plant("thorn_seed", p, 0)
            elif target == "hand_attach":
                b.hand.append(M.Card("e_basic_attack", b.run.defs))
            elif target in ("hand_link", "hand_other"):
                b.hand.append(M.Card("e_twin_stars", b.run.defs))
            elif target in ("enemy", "area"):
                put(b, b.foes()[0], (b.hero.cell[0] + 1, b.hero.cell[1]))
            targets = b.targets(c, "main")
            assert targets, (cid, idx, c.name, target)
            finish(b.play(c, "main", targets[0]))
            finish(b.start_player_turn())
