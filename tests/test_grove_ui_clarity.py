import pygame
import pytest

from deck import cardface as CF, gfx as G
from ui import theme as T
from grove.lobby import Workshop
from grove.panels import seal_kind
from grove.run import Journey
from grove.screens import GroveFightScreen, GroveGame
from grove.table import Table
from grove.trails import FREE
from grove.voyage import Voyage
from tests.test_expedition import ED


def paint(scene, size=(1280, 800)):
    pygame.font.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((16, 16))
    canvas = G.Canvas(pygame.Surface(size))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        scene.draw(canvas)
    return canvas.native


def make_draft(tmp_path, name="draft.json", hero="elf", seed=11):
    j = Journey(tmp_path / name, seed, hero)
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)
    return j


def open_draft(tmp_path, name="open.json"):
    j = make_draft(tmp_path, name)
    g = GroveGame(j, ED, "oak")
    g.resume()
    t = g.scene
    t.selected.add(j.voyage["choices"][0])
    t.activate("take")
    return j, g, t


def test_terms_and_big_expedition_name():
    assert FREE.theme == "Большая вылазка"
    assert seal_kind("red") == "Руна"
    assert seal_kind("heavy") == "Руна"
    assert seal_kind("care") == "Печать"
    j = Journey(None, 11)
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)
    v = Voyage(j)
    v.choose_global(v.s["choices"][0])
    assert any(item.startswith("Знак героя · ") for item in j.history)


def test_draft_leave_requires_confirmation_with_basic_deck(tmp_path):
    j, g, t = open_draft(tmp_path)
    while t.s["packs"]:
        t.v.collect(0, [0])
    t.relayout(1280, 800)
    t.change_tab("bag")
    t.relayout(1280, 800)
    assert t.tab == "deck" and t.all_basic()
    t.activate("leave")
    assert t.confirm_leave and j.phase == "draft"
    assert t.leave_rects
    paint(t)
    t.activate("leave_no")
    assert not t.confirm_leave and t.tab == "deck"
    reserve = next(c for c in t.r.album if c not in t.r.deck)
    t.activate(("card", reserve.uid))
    assert reserve in t.r.deck and len(t.r.deck) == 11 and not t.all_basic()
    t.activate("leave")
    assert j.phase == "battle" and isinstance(g.scene, GroveFightScreen)


def test_wax_marks_compatible_cards_and_feedback(tmp_path):
    j, g, t = open_draft(tmp_path, "wax.json")
    while t.s["packs"]:
        t.v.collect(0, [0])
    t.s["stock"] = ["heavy", "red", "satellite"]
    t.change_tab("wax")
    t.relayout(1280, 800)
    assert t.tab == "deck"
    t.activate(("seal", 0))
    assert t.seal_key == "heavy"
    attacks = [c for c in t.r.album if "damage" in {op["op"] for op in c.d["main"]["do"]}]
    others = [c for c in t.r.album if "damage" not in {op["op"] for op in c.d["main"]["do"]}]
    assert attacks and others
    host = attacks[0]
    assert t.seal_state(host, "heavy")[0]
    ok, reason = t.seal_state(others[0], "heavy")
    assert not ok and "не подходит" in reason
    positions = [i for i, c in enumerate(t.grid_cards) if t.seal_state(c, "heavy")[0]]
    blocked = [i for i, c in enumerate(t.grid_cards) if not t.seal_state(c, "heavy")[0]]
    assert positions and (not blocked or max(positions) < min(blocked))
    t.activate(("filter", 1))
    t.relayout(1280, 800)
    host = next(c for _, c in t.faces if t.seal_state(c, "heavy")[0])
    paint(t)
    t.activate(("card", host.uid))
    assert "heavy" in t.v.keys(host)
    assert t.msg.startswith("Руна установлена")
    assert t.stamp is not None
    t.update(1.0)
    assert t.stamp is None
    assert "уже" in t.seal_state(host, "heavy")[1]


def test_table_tabs_and_workshop_render_on_compact_and_normal(tmp_path):
    j, g, t = open_draft(tmp_path, "tabs.json")
    while t.s["packs"]:
        t.v.collect(0, [0])
    t.s["stock"] = ["heavy", "red"]
    t.s["vault"] = ["fifth", "elf", "walk"]
    t.s["active"] = ["fifth"]
    t.s["discoveries"] = ["Шёпот"]
    j.run.fight = 10
    for size in ((1280, 800), (960, 600)):
        for tab in ("deck", "loot", "hero"):
            t.change_tab(tab)
            t.relayout(1280, 800)
            if tab == "deck":
                t.seal_key = "heavy"
            paint(t, size)
        t.change_tab("bag")
        t.relayout(1280, 800)
        t.activate("leave")
        paint(t, size)
    ws = Workshop(GroveGame(Journey(tmp_path / "ws.json", 11), ED, "oak"), 0, FREE.starter)
    rect, _, _ = next(ws.faces())
    ws.mouse = rect.center
    ws.update(0.02)
    ws.update(0.3)
    assert ws.hover_card is not None
    paint(ws, (960, 600))


def test_loot_shop_and_hero_tiles_work(tmp_path):
    j, g, t = open_draft(tmp_path, "loot.json")
    g.journey.phase = "reward"
    g.journey.voyage["packs"].clear()
    v = t.v
    v.market()
    v.r.gold = 300
    t.change_tab("loot")
    t.relayout(1280, 800)
    pack_i = next(i for i, item in enumerate(t.s["shop"]) if isinstance(item, int))
    before_packs = len(t.s["packs"])
    t.activate(("shop", pack_i))
    assert len(t.s["packs"]) == before_packs + 1 and t.s["shop"][pack_i] is None
    paint(t)
    seal_i = next(i for i, item in enumerate(t.s["shop"]) if item == "seals")
    t.activate(("shop", seal_i))
    assert t.forced and t.s["pending"]
    paint(t)
    t.selected.add(t.s["pending"][0]["keys"][0])
    t.selected.add(t.s["pending"][0]["keys"][1])
    t.activate("take")
    assert not t.forced and len(t.s["stock"]) >= 2
    # Знаки героя: выключить активный и включить другой.
    t.change_tab("hero")
    t.s["vault"] = ["fifth", "walk"]
    t.s["active"] = ["fifth"]
    t.relayout(1280, 800)
    paint(t)
    t.activate(("global", "fifth"))
    t.activate(("global", "walk"))
    assert t.s["active"] == ["walk"]
    # Мастерская: клик по карте и по строке колоды.
    ws = Workshop(GroveGame(Journey(tmp_path / "ws2.json", 11), ED, "oak"), 0, FREE.starter)
    ws.relayout(1280, 800)
    ws.activate(("remove", 0))
    assert len(ws.deck) == 9
    candidate = next((r, k, c) for r, k, c in ws.collection if c.cid not in ws.deck)
    ws.activate(candidate[1])
    assert candidate[2].cid in ws.deck
    assert len(ws.deck) == 10


@pytest.mark.parametrize("size", [(960, 600), (3440, 1440), (3140, 1440)])
def test_key_screens_render_compact_and_wide(tmp_path, size):
    j = Journey(tmp_path / f"map{size[0]}.json", 11)
    j.cleared = {1, 2, 3}
    g = GroveGame(j, ED, "oak")
    g.heroes()
    paint(g.scene, size)
    g.expeditions()
    paint(g.scene, size)
    j.start(4, draft=True)
    g.resume()
    t = g.scene
    t.selected.add(j.voyage["choices"][0])
    t.activate("take")
    paint(t, size)
    while t.s["packs"]:
        p = t.v.reveal(0)
        t.v.collect(0, list(range(p["take"])))
    t.change_tab("bag")
    t.relayout(1280, 800)
    paint(t, size)
    t.activate("leave")
    paint(t, size)
    j.phase = "reward"
    j.stage = 2
    j.camp_heal = (30, 40)
    g.camp()
    paint(g.scene, size)
