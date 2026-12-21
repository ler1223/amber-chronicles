import pygame
import pytest

from deck import cardface as CF, gfx as G, model as M
from ui import theme as T
from grove.lobby import Workshop
from grove.panels import DeckJournal, GroveInspector, Option, grove_lookup, grove_tag_info, seal_kind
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
    assert seal_kind("red") == "Печать"
    assert seal_kind("heavy") == "Печать"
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
    reserve = next(c for c in t.r.album if c not in t.r.deck and c.category != "basic")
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
    assert t.msg.startswith("Печать установлена")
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


def test_deck_column_uses_artwork_crops(tmp_path, monkeypatch):
    import grove.table as table_mod
    j, g, t = open_draft(tmp_path, "art.json")
    while t.s["packs"]:
        t.v.collect(0, [0])
    t.change_tab("deck")
    t.relayout(1280, 800)
    assert t.thumb_w >= 48 and t.thumb_h >= 30
    row_card = next(c for _, c, _ in t.deck_rows if c.d.get("ill"))
    img = CF.illustration(row_card.d["ill"], (t.thumb_w, t.thumb_h))
    assert img is not None and img.get_size() == (t.thumb_w, t.thumb_h)
    calls = []
    original = table_mod.draw_art_slice
    def spy(surf, rect, card):
        calls.append((rect.size, card.uid))
        return original(surf, rect, card)
    monkeypatch.setattr(table_mod, "draw_art_slice", spy)
    paint(t)
    assert calls and any(size == (t.thumb_w, t.thumb_h) for size, _ in calls)


def test_forced_choices_use_styled_cards(tmp_path):
    j = make_draft(tmp_path, "styled.json")
    g = GroveGame(j, ED, "oak")
    g.resume()
    t = g.scene
    key = t.s["choices"][0]
    t.selected.add(key)
    t.relayout(1280, 800)
    paint(t)
    paint(t, (3440, 1440))
    assert key in t.selected


def test_inspector_separates_sections_and_explains_every_tag(tmp_path):
    pygame.font.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((16, 16))
    j = Journey(tmp_path / "inspect.json", 11)
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)
    card = M.Card("e_star_ash", j.run.defs)
    partner = j.run.deck[0]
    j.marks[card.uid] = [
        {"key": "red", "partner": partner.uid},
        {"key": "silent", "partner": None},
    ]
    class FakeGame:
        journey = j
    ins = GroveInspector(FakeGame(), card, pinned=True)
    sections = ins._sections()
    headings = [heading for heading, _, _ in sections]
    assert headings.index("Печати") < headings.index("Связи и резонансы")
    assert headings.index("Связи и резонансы") < headings.index("Теги карты")
    assert headings.index("Теги карты") < headings.index("Ключевые слова")
    tag_items = next(items for heading, items, _ in sections if heading == "Теги карты")
    tags = {title: body for title, body, _ in tag_items}
    for label in card.tags:
        assert tags.get(label), label
    assert "сбрасывает остальные карты Связи" in tags["Связь"]
    assert "разыграй её основное действие бесплатно" in tags["Тишина"]
    assert "Своего эффекта у резонанса нет" not in grove_tag_info("Резонанс")
    missing = [(cid, label) for cid in j.catalogue() if cid in j.run.defs
               for label in M.Card(cid, j.run.defs).tags if not grove_tag_info(label)]
    assert not missing
    assert "сбрасывает остальные карты Связи" in grove_lookup("Связь", "g")[1]
    assert "разыграй её основное действие" in grove_lookup("Тишина", "k")[1]
    assert "Порог" in [title for title, _, _ in ins.panels()]
    with T.use_fonts(CF.title_style(), CF.font):
        assert len(ins.columns()) <= 3
        surf = pygame.Surface((1280, 800))
        canvas = G.Canvas(surf)
        with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
            ins.draw(canvas, (900, 500))


def test_inspector_layout_fits_and_hides_growth(tmp_path):
    pygame.font.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((16, 16))
    j = Journey(tmp_path / "inspect-layout.json", 11)
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)

    class FakeGame:
        journey = j

    for cid in ("e_basic_defense", "charge"):
        card = M.Card(cid, j.run.defs)
        j.marks[card.uid] = [{"key": "light", "partner": None}]
        ins = GroveInspector(FakeGame(), card, pinned=True)
        sections = ins._sections()
        titles = [title for _, items, _ in sections for title, _, _ in items]
        assert "Рост карты" not in titles
        development = [items for heading, items, _ in sections if heading == "Развитие"]
        if development:
            assert [title for title, _, _ in development[0]] == ["Простое — бесплатно"]
        with T.use_fonts(CF.title_style(), CF.font):
            for column in ins.columns():
                y = 28
                for _, text, _ in column:
                    y += (22 if text is None else ins.panel_h(text)) + 8
                assert y - 8 <= T.SCREEN_H - 20


def test_elite_mechanics_banner_is_raised_above_field():
    pygame.font.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((16, 16))
    j = Journey(None, 11)
    j.start(1)
    j.stage = 3
    j.phase = "battle"
    g = GroveGame(j, ED, "oak")
    g.battle()
    scene = g.scene
    scene.relayout(1911, 800)
    assert scene.mechanics_lines()
    surf = pygame.Surface((1911, 800))
    with T.use_fonts(CF.title_style(), CF.font):
        scene.draw_mechanics(surf)
    r = scene._mechanics_rect
    assert r.top < 60 and r.bottom <= 82


def test_smooth_scrolling_in_table_workshop_and_journal(tmp_path):
    j, g, t = open_draft(tmp_path, "scroll.json")
    for _ in range(15):
        t.r.album.append(M.Card("e_moon_arrow", t.r.defs))
    t.change_tab("deck")
    t.s["stock"] = ["heavy", "red", "satellite", "seed", "moon", "dew", "thread", "care"]
    t.relayout(1280, 800)
    assert t.grid_max > 0 and t.deck_max > 0 and t.seal_max > 0
    # Плавная прокрутка сетки карт.
    t.mouse = (t.left_x + t.left_w // 2, t.grid_top + 80)
    t.handle(pygame.event.Event(pygame.MOUSEWHEEL, y=-1))
    assert t.grid_target > 0 and t.grid_scroll == 0
    t.update(0.05)
    assert 0 < t.grid_scroll < t.grid_target
    # Плавная прокрутка колонки колоды.
    t.mouse = (t.panel_x + 20, t.deck_top + 60)
    t.handle(pygame.event.Event(pygame.MOUSEWHEEL, y=-1))
    assert t.deck_target > 0 and t.deck_scroll == 0
    t.update(0.05)
    assert 0 < t.deck_scroll < t.deck_target
    # Плавная прокрутка запаса печатей.
    t.mouse = (t.panel_x + 20, t.lower_y + 60)
    t.handle(pygame.event.Event(pygame.MOUSEWHEEL, y=-1))
    assert t.seal_target > 0 and t.seal_scroll == 0
    t.update(0.05)
    assert 0 < t.seal_scroll < t.seal_target
    # Плавная смена блистера.
    t.s["packs"] = [{"tier": 0, "kind": "plain"}, {"tier": 1, "kind": "plain"}]
    t.change_tab("loot")
    t.relayout(1280, 800)
    t.activate("pack_next")
    assert t.pack_sel == 1 and t.pack_shift == 1.0
    t.update(0.05)
    assert 0 < t.pack_shift < 1.0
    paint(t)
    # Мастерская: та же плавная прокрутка каталога.
    ws = Workshop(GroveGame(Journey(tmp_path / "ws-scroll.json", 11), ED, "oak"), 0, FREE.starter)
    ws.relayout(1280, 800)
    assert ws.max_scroll > 0
    ws.handle(pygame.event.Event(pygame.MOUSEWHEEL, y=-1))
    assert ws.scroll_target > 0 and ws.scroll == 0
    ws.update(0.05)
    assert 0 < ws.scroll < ws.scroll_target
    # Дневник: история усилений прокручивается плавно.
    journal = DeckJournal(g, [Option("Карта", "Описание", lambda: None)], lambda: None)
    journal.hist_max, journal.hist_target, journal.hist_scroll = 300, 120.0, 0.0
    journal.update(0.05)
    assert 0 < journal.hist_scroll < journal.hist_target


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
