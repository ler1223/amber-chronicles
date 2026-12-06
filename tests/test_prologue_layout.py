"""Фиксированная карта пролога: типы узлов, бои только на боевых узлах, корректные связи слоёв."""
import random

from deck.prologue import LAYOUTS, generate_fixed, layout_for


CFG = {"pools": {
    "battle": [{"name": "Стражник", "maps": ["field"], "enemies": ["grunt"]}],
    "elite": [{"name": "Ветеран", "maps": ["field"], "enemies": ["veteran"]}],
    "boss": [{"name": "Хозяин", "maps": ["field"], "enemies": ["master"]}],
}}


def test_layouts_match_fixed_types():
    assert LAYOUTS[1] == [["battle"], ["camp"], ["stairs"]]
    assert LAYOUTS[2] == [["battle"], ["elite"], ["shop"], ["stairs"]]
    assert LAYOUTS[3] == [["battle"], ["boss"]]


def test_generate_fixed_types_fights_and_links():
    combat = ("battle", "elite", "boss")
    for depth in (1, 2, 3):
        layout = layout_for(depth)
        nodes = generate_fixed(CFG, random.Random(depth), layout)
        layers = {}
        for n in nodes.values():
            layers.setdefault(n["layer"], []).append(n)
        assert len(layers) == len(layout)
        for i, kinds in enumerate(layout):
            assert [n["type"] for n in layers[i]] == kinds
            assert all((n["type"] in combat) == ("fight" in n) for n in layers[i])
        last = len(layout) - 1
        for i in range(last):
            for n in layers[i]:
                assert n["next"]
                for nid in n["next"]:
                    assert nid in nodes and nodes[nid]["layer"] == i + 1
        assert all(n["next"] == [] for n in layers[last])


def test_layout_for_unknown_depth_is_none():
    assert layout_for(4) is None
