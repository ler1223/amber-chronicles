"""Прозрения Пиромантки растут с уровнем жары, а не дублируют один и тот же бонус."""
import copy
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import descent_pyro_progression as P  # noqa: E402

DATA = json.load(open(os.path.join(ROOT, "data", "deck", "cards.json"), encoding="utf-8"))
CARDS = DATA["cards"]


def pyro_level_cards():
    for cid, card in CARDS.items():
        if cid.startswith("p_") and len(card.get("levels") or []) >= 2:
            yield cid, card


def options_with_levels(card):
    for tier in card.get("growth") or []:
        for option in tier.get("options") or []:
            if len(option.get("levels") or []) == len(card["levels"]):
                yield option


def deltas(option, base, i):
    got = P.sums(option["levels"][i]["main"])
    ref = P.sums(base[i]["main"])
    return {key: got[key] - ref[key] for key in set(got) | set(ref)}


def option(cid, label):
    return next(o for o in CARDS[cid]["growth"][0]["options"] if o.get("label") == label)


def insight_ops(main):
    return [op for op in main.get("do") or [] if isinstance(op, dict) and op.get("insight")]


def test_numeric_bonuses_grow_with_heat():
    for cid, card in pyro_level_cards():
        base = card["levels"]
        for opt in options_with_levels(card):
            first, prev, last = deltas(opt, base, 0), deltas(opt, base, -2), deltas(opt, base, -1)
            for key, value in first.items():
                if value <= 0 or key.rsplit("_", 1)[-1] not in P.CURVES:
                    continue
                if last.get(key, 0) <= 0 or prev.get(key, 0) <= 0:
                    continue          # бонус снят или появился только на 3-м уровне
                assert last[key] > first[key], (cid, opt["label"], key, first[key], last[key])


def test_pilot_branches_are_progressive():
    base = CARDS["p_bolt"]["levels"]
    opt = option("p_bolt", "Тлеющий заряд")
    dmg = [deltas(opt, base, i)["damage"] for i in range(3)]
    assert dmg == [2, 3, 5], dmg
    assert any(op["op"] == "vulnerable" for op in insight_ops(opt["levels"][-1]["main"]))

    base = CARDS["p_chain"]["levels"]
    opt = option("p_chain", "Слабое место")
    vuln = [deltas(opt, base, i)["vulnerable"] for i in range(3)]
    assert vuln == [1, 2, 3], vuln
    assert any(op["op"] == "burn" for op in insight_ops(opt["levels"][-1]["main"]))

    base = CARDS["p_wall"]["levels"]
    opt = option("p_wall", "Раскалённая броня")
    block = [deltas(opt, base, i)["block"] for i in range(3)]
    assert block == [3, 4, 6], block
    assert any(op["op"] == "counter" for op in insight_ops(opt["levels"][-1]["main"]))

    base = CARDS["p_lance"]["levels"]
    opt = option("p_lance", "В связку")
    plus = [deltas(opt, base, i)["plus"] for i in range(3)]
    assert plus == [6, 9, 14], plus
    assert any(op["op"] == "draw" for op in insight_ops(opt["levels"][-1]["main"]))


def test_riders_are_safe_for_self_and_hand_targets():
    for cid, card in pyro_level_cards():
        for opt in options_with_levels(card):
            last = opt["levels"][-1]["main"]
            target = last.get("target")
            for op in insight_ops(last):
                if target not in P.SAFE_TARGETS:
                    continue
                if op["op"] == "aoe_adjacent":
                    assert all(sub.get("op") in ("burn", "vulnerable", "weak")
                               for sub in op.get("do") or []), (cid, opt["label"], op)
                else:
                    assert op["op"] in ("block", "counter", "thorns", "draw"), (
                        cid, opt["label"], target, op)


def test_progression_tool_is_idempotent():
    data = copy.deepcopy(CARDS)
    first, second = [], []
    for cid, card in data.items():
        if not cid.startswith("p_"):
            continue
        base = card.get("levels") or []
        if len(base) < 2:
            continue
        P.process(cid, card, base, first)
    for cid, card in data.items():
        if not cid.startswith("p_"):
            continue
        base = card.get("levels") or []
        if len(base) < 2:
            continue
        P.process(cid, card, base, second)
    assert not first              # данные уже прогрессированы
    assert not second             # повторный проход ничего не меняет
