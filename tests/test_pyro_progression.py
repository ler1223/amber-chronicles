"""Прозрения Пиромантки: только числовой рост, без усилений на 3-м уровне, все ветки разные."""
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
    found = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("insight"):
                found.append(x)
            for value in x.values():
                walk(value)
        elif isinstance(x, list):
            for value in x:
                walk(value)

    walk(main)
    return found


def identity(option, base):
    """Видимое лицо ветки: форма, операции, условия, цена и верхние флаги."""
    out = []
    for i, level in enumerate(option["levels"]):
        main, ref = level["main"], base[i]["main"]
        ops, conds = [], []

        def walk(x):
            if isinstance(x, dict):
                if x.get("op"):
                    ops.append(x["op"])
                    if x["op"] == "detonate":
                        ops.append("det:" + str(x.get("n")))
                for cond in x.get("if") or []:
                    conds.append(str((cond.get("when") or {}).get("k")))
                for key, value in x.items():
                    if key in ("do", "if", "power"):
                        walk(value)
            elif isinstance(x, list):
                for value in x:
                    walk(value)

        walk(main)
        top = tuple(sorted(
            str(key) + "=" + str(value) for key, value in option.items()
            if key not in ("label", "levels", "tags") and not isinstance(value, (dict, list))))
        out.append((main.get("target"), main.get("radius"), main.get("step"), main.get("range"),
                    tuple(sorted(ops)), tuple(sorted(set(conds))), level.get("heat"), top))
    return tuple(out)


def final_identity(option, base):
    """Что видно на 3-м уровне: набор цифр, формы, условий и цены."""
    level, ref = option["levels"][-1], base[-1]
    got, was = P.sums(level["main"]), P.sums(ref["main"])
    scaled = tuple(sorted(key for key in set(got) | set(was) if got[key] - was[key] > 0))
    ops, conditions = [], []

    def walk(x):
        if isinstance(x, dict):
            if x.get("op"):
                ops.append(x["op"])
                if x["op"] == "detonate":
                    ops.append("det:" + str(x.get("n")) + "/" + str(x.get("r")))
            for cond in x.get("if") or []:
                conditions.append(str((cond.get("when") or {}).get("k")))
            for key, value in x.items():
                if key in ("do", "if", "power"):
                    walk(value)
        elif isinstance(x, list):
            for value in x:
                walk(value)

    walk(level["main"])
    top = tuple(sorted(
        str(key) + "=" + str(value) for key, value in option.items()
        if key not in ("label", "levels", "tags") and not isinstance(value, (dict, list))))
    main = level["main"]
    return (scaled, tuple(sorted(ops)), tuple(sorted(set(conditions))), main.get("target"),
            main.get("radius"), main.get("step"), main.get("range"), level.get("heat"), top)


def test_final_levels_are_distinct():
    for cid, card in pyro_level_cards():
        base = card["levels"]
        seen = {}
        for opt in options_with_levels(card):
            key = final_identity(opt, base)
            assert key not in seen, (cid, seen.get(key), opt["label"])
            seen[key] = opt["label"]


def test_numeric_bonuses_grow_with_heat():
    for cid, card in pyro_level_cards():
        base = card["levels"]
        for opt in options_with_levels(card):
            first, prev, last = deltas(opt, base, 0), deltas(opt, base, -2), deltas(opt, base, -1)
            for key, value in first.items():
                if value <= 0 or key.rsplit("_", 1)[-1] not in P.CURVES:
                    continue
                if last.get(key, 0) <= 0 or prev.get(key, 0) <= 0:
                    continue
                assert last[key] > first[key], (cid, opt["label"], key, first[key], last[key])


def test_pilot_branches_are_numeric_only():
    base = CARDS["p_bolt"]["levels"]
    opt = option("p_bolt", "Тлеющий заряд")
    assert [deltas(opt, base, i)["damage"] for i in range(3)] == [2, 3, 5]
    assert not insight_ops(opt["levels"][-1]["main"])

    base = CARDS["p_chain"]["levels"]
    opt = option("p_chain", "Слабое место")
    assert [deltas(opt, base, i)["vulnerable"] for i in range(3)] == [1, 2, 3]
    assert not insight_ops(opt["levels"][-1]["main"])

    base = CARDS["p_wall"]["levels"]
    opt = option("p_wall", "Раскалённая броня")
    assert [deltas(opt, base, i)["block"] for i in range(3)] == [3, 4, 6]
    assert not insight_ops(opt["levels"][-1]["main"])

    base = CARDS["p_lance"]["levels"]
    opt = option("p_lance", "В связку")
    assert [deltas(opt, base, i)["plus"] for i in range(3)] == [6, 9, 14]
    assert not insight_ops(opt["levels"][-1]["main"])


def test_shape_branches_pay_extra_heat():
    for (cid, label), extra in P.PRICE.items():
        opt = option(cid, label)
        base = CARDS[cid]["levels"]
        assert [level["heat"] for level in opt["levels"]] == [
            ref["heat"] + extra for ref in base], (cid, label)


def test_no_level3_riders_anywhere():
    for _cid, card in pyro_level_cards():
        for opt in options_with_levels(card):
            for level in opt["levels"]:
                assert not insight_ops(level["main"]), (card.get("name"), opt["label"])


def test_all_branches_of_a_card_are_distinct():
    for cid, card in pyro_level_cards():
        base = card["levels"]
        seen = {}
        for opt in options_with_levels(card):
            key = identity(opt, base)
            assert key not in seen, (cid, seen.get(key), opt["label"])
            seen[key] = opt["label"]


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
