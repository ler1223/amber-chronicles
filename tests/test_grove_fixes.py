"""Точечные исправления Рощи: печать «Последнее слово», выкуп блистера, порог оружия, Силы, доход, гнёзда, Shift."""
import json
from pathlib import Path

import pygame

from deck import cardface as CF, gfx as G, model as M
from deck.battle import finish
from grove.panels import GroveInspector, SealInspector, seal_kind
from grove.run import Journey, SEALS
from grove.screens import GroveGame, GrovePiles
from grove.table import Table
from grove.voyage import Voyage
from grove.voyage_battle import VoyageBattle
from grove.lobby import Workshop
from grove.trails import FREE
from ui import theme as T
from tests.test_expedition import ED
from tests.test_grove_voyage import draft


def ready_pygame():
    pygame.font.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((16, 16))


def paint(scene, size=(1280, 800)):
    ready_pygame()
    canvas = G.Canvas(pygame.Surface(size))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        scene.draw(canvas)
    return canvas.native


def finish_draft(v):
    while v.s["choices"]:
        v.choose_global(v.s["choices"][0])
    while v.s["packs"]:
        v.collect(0, [0])
    v.launch()


def test_last_rune_plays_free_card_even_without_energy():
    j, v = draft()
    b = VoyageBattle(ED, j)
    card = b.run.attach_card(M.Card("e_basic_defense", b.run.defs))
    b.hand = [card]
    b.runes[card.uid] = {"last"}
    b.energy = 0
    b.battle_stats["played"] = 0
    finish(b.end_turn())
    assert b.battle_stats["played"] == 1


def test_blister_skips_refund_max_untaken_card_value():
    j, v = draft()
    ids = ["e_basic_attack", "e_basic_defense", "e_basic_move", "e_moon_arrow", "e_thorn_seed"]
    items = [dict(cid=cid, rank=rank, wax=[], extra=0)
             for cid, rank in zip(ids, (1, 2, 4, 5, 3))]
    v.s["packs"].append(dict(tier=2, kind="plain", take=2, items=items))
    v.r.gold = 0
    v.collect(len(v.s["packs"]) - 1, [0])
    # Остались ранги 2,4,5,3; максимум — 5-й ранг (20 золота) за одно пропущенное место.
    assert v.r.gold == 20


def test_income_forecast_for_next_battle():
    j, v = draft(path=None)
    j.stage = 0
    assert v.next_income_text() == "+20–30"
    j.stage = 3
    assert v.next_income_text() == "+100"
    j.stage = 13
    assert v.next_income_text() == "+150"


def test_blueprints_have_no_fake_weapon_threshold():
    data = json.loads((Path(__file__).resolve().parents[1] / "data/deck/cards.json").read_text(encoding="utf-8"))
    cards = data["cards"]
    for cid in ("e_moon_scythe", "e_light_shadow", "e_dawn_blade", "e_storm_spear"):
        card = cards[cid]
        mains = [card["main"], *(opt["main"] for opt in card["growth"][0]["options"])]
        for main in mains:
            assert M.fae_threshold(main) is None
            assert "получает порог" not in M.plain(M.phrase(main))
            assert "fae_burn" not in main and "fae_bonus" not in main
    weapon = cards["e_weapon_scythe"]["main"]
    assert M.fae_threshold(weapon) == 8
    assert "Порог 8" in M.plain(M.phrase(weapon))


def paint_capture(scene, capture_text=None, size=(1280, 800)):
    ready_pygame()
    canvas = G.Canvas(pygame.Surface(size))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        if capture_text is None:
            scene.draw(canvas)
        else:
            original = T.text

            def spy(surf, text, *args, **kwargs):
                capture_text.append(str(text))
                return original(surf, text, *args, **kwargs)

            T.text = spy
            try:
                scene.draw(canvas)
            finally:
                T.text = original
    return canvas.native


def test_click_card_opens_host_actions_in_place_of_stock():
    j, v = draft()
    finish_draft(v)
    v.s["stock"] = ["moon", "forge"]
    game = GroveGame(j, ED, "oak")
    table = Table(game, "deck")
    table.relayout(1280, 800)
    card = next(c for c in table.grid_cards if c in table.r.deck)
    j.marks[card.uid] = [{"key": "care", "partner": None}, {"key": "red", "partner": None}]
    v.refresh()
    table.relayout(1280, 800)
    assert ("seal", 0) in table.rects and "socket" not in table.rects
    pos = table.rects[("card", card.uid)].center

    def click(at):
        for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            table.handle(pygame.event.Event(event, button=1, pos=at))

    click(pos)
    assert table.host is card and card in table.hand
    assert ("hostseal", 0) in table.rects and "socket" in table.rects and ("seal", 0) not in table.rects
    click(pos)
    assert table.host is None and not table.hand
    assert ("seal", 0) in table.rects and "socket" not in table.rects


def test_seal_stock_click_and_shift_gallery():
    ready_pygame()
    j, v = draft()
    finish_draft(v)
    v.s["stock"] = ["moon", "forge", "last"]
    game = GroveGame(j, ED, "oak")
    table = Table(game, "deck")
    table.relayout(1280, 800)
    tile = table.rects[("seal", 1)]
    for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        table.handle(pygame.event.Event(event, button=1, pos=tile.center))
    assert table.seal_key == "forge"
    table.mouse = tile.center
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LSHIFT))
    assert isinstance(table.seal_reading, SealInspector)
    assert [key for key, _ in table.seal_reading.entries] == ["moon", "forge", "last"]
    assert table.seal_reading.highlight == "forge"
    paint(table)
    target = next(rect for rect, key in table.seal_reading.rects if key == "last")
    table.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=target.center))
    assert table.seal_reading is None and table.seal_key == "last"


def test_host_and_row_seals_open_gallery_and_extract_button_works():
    ready_pygame()
    j, v = draft()
    finish_draft(v)
    card = j.run.deck[0]
    j.marks[card.uid] = [{"key": "care", "partner": None}, {"key": "red", "partner": None}]
    v.refresh()
    v.s["stock"] = ["moon"]
    table = Table(GroveGame(j, ED, "oak"), "deck")
    table.relayout(1280, 800)

    def click(at, button=1):
        for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            table.handle(pygame.event.Event(event, button=button, pos=at))

    row = next(r for r, c, _ in table.deck_rows if c is card)
    click(row.center)
    assert table.host is card
    seal_row = table.rects[("hostseal", 0)]
    click(seal_row.center)
    assert isinstance(table.seal_reading, SealInspector)
    assert [key for key, _ in table.seal_reading.entries] == ["care", "red"]
    paint(table)
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert table.seal_reading is None and table.host is card
    remove = table.rects[("extract", 0)]
    click(remove.center)
    assert [m["key"] for m in j.slots(card)] == ["red"] and "moon" in v.s["stock"]

    badge = table.rects[("rowseal", card.uid, 0)]
    click(badge.center)
    assert isinstance(table.seal_reading, SealInspector)
    assert [key for key, _ in table.seal_reading.entries] == ["red"]


def test_inspector_and_deck_show_socket_count():
    ready_pygame()
    j, v = draft()
    finish_draft(v)
    card = j.run.deck[0]
    j.marks[card.uid] = [{"key": "care", "partner": None}]
    v.refresh()
    game = GroveGame(j, ED, "oak")
    table = Table(game, "deck")
    table.relayout(1280, 800)
    assert table.deck_rows
    ins = GroveInspector(game, card)
    with T.use_fonts(CF.title_style(), CF.font):
        sections = ins._sections()
    bodies = {title: body for _, items, _ in sections for title, body, _ in items}
    expected = f"{len(j.slots(card))}/{v.capacity(card)}"
    assert bodies["Гнёзда"] == expected

    calls = []
    paint_capture(table, calls)
    assert f"Гнёзда {expected}" in calls


def test_shift_in_table_deck_column_shows_seals():
    j, v = draft()
    finish_draft(v)
    card = j.run.deck[0]
    j.marks[card.uid] = [{"key": "care", "partner": None}, {"key": "red", "partner": None}]
    v.refresh()
    table = Table(GroveGame(j, ED, "oak"), "deck")
    table.relayout(1280, 800)
    row = next(r for r, c, _ in table.deck_rows if c is card)
    table.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=row.center))
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LSHIFT))
    assert isinstance(table.seal_reading, SealInspector)
    entries = table.seal_reading.entries
    assert [key for key, _ in entries] == ["care", "red"]
    assert table.seal_reading.card is card
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t))
    assert table.seal_reading is None and isinstance(table.reading, GroveInspector)
    headings = [h for h, _, _ in table.reading._sections()]
    assert "Печати" in headings
    section = next(items for h, items, _ in table.reading._sections() if h == "Печати")
    titles = {title for title, _, _ in section}
    assert {SEALS["care"].name, SEALS["red"].name} <= titles
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t))
    assert isinstance(table.seal_reading, SealInspector) and table.reading is None


def test_workshop_shift_in_deck_column_opens_inspector():
    j = Journey(None, 11)
    game = GroveGame(j, ED, "oak")
    ws = Workshop(game, 0, FREE.starter)
    ws.relayout(1280, 800)
    row, _, card = ws.deck_rows[0]
    ws.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=row.center))
    ws.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LSHIFT))
    assert isinstance(ws.reading, GroveInspector)
    assert ws.reading.card is card


def test_battle_pile_shift_uses_grove_inspector():
    ready_pygame()
    j, v = draft()
    finish_draft(v)
    j.phase = "battle"
    game = GroveGame(j, ED, "oak")
    game.battle()
    fight = game.scene
    card = fight.b.draw_pile[0]
    j.marks[card.uid] = [{"key": "care", "partner": None}]
    v.refresh()
    piles = GrovePiles(game, fight, "deck")
    canvas = G.Canvas(pygame.Surface((1280, 800)))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        piles.draw(canvas)
    row = next(r for r, c in piles.rects if c is card)
    piles.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=row.center))
    piles.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LSHIFT))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        piles.draw(canvas)
    assert isinstance(piles.reading, GroveInspector)
    assert piles.reading.marks() == ("care",)
    assert "Печати" in [h for h, _, _ in piles.reading._sections()]


def test_elite_reward_uses_unified_seal_label():
    ready_pygame()
    j, v = draft()
    finish_draft(v)
    j.stage = 2

    class Battle:
        played_ids = set()
        bonus = {}

    j.phase = "reward"
    v.reward(Battle())
    row = v.s["pending"][0]
    kinds = [seal_kind(k) for k in row["keys"]]
    assert kinds == ["Печать", "Печать", "Печать"]
    game = GroveGame(j, ED, "oak")
    table = Table(game, "deck")
    table.relayout(1280, 800)
    calls = []
    paint_capture(table, calls)
    upper = [text.upper() for text in calls]
    assert "ПЕЧАТЬ" in upper and "РУНА" not in upper


def test_linked_cards_draw_thread_visuals(tmp_path):
    ready_pygame()
    j = Journey(tmp_path / "links.json", 11)
    j.start(1)
    game = GroveGame(j, ED, "oak")
    game.resume()
    scene = game.scene
    battle = scene.b
    battle.hand = [battle.run.attach_card(M.Card(cid, battle.run.defs))
                   for cid in ("e_twin_stars", "e_ariadne_thread", "e_moon_bridge")]
    paint(scene)
    paint(scene)
    for _ in range(35):
        scene.update(.04)
    paint(scene)
    calls = []
    polygons = []
    circles = []
    canvas = G.Canvas(pygame.Surface((1280, 800)))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        original_lines = pygame.draw.lines
        original_polygon = pygame.draw.polygon
        original_circle = pygame.draw.circle

        def capture_lines(surf, color, closed, points, width=1):
            calls.append((tuple(color), len(points), width))
            return original_lines(surf, color, closed, points, width)

        def capture_polygon(surf, color, points, width=0):
            polygons.append(tuple(color))
            return original_polygon(surf, color, points, width)

        def capture_circle(surf, color, center, radius, width=0):
            circles.append(tuple(color))
            return original_circle(surf, color, center, radius, width)

        pygame.draw.lines = capture_lines
        pygame.draw.polygon = capture_polygon
        pygame.draw.circle = capture_circle
        try:
            scene.draw(canvas)
        finally:
            pygame.draw.lines = original_lines
            pygame.draw.polygon = original_polygon
            pygame.draw.circle = original_circle
    assert ((69, 41, 10), 33, 12) in calls
    assert any(color == (143, 88, 21) and npoints == 33 for color, npoints, _ in calls)
    assert ((231, 170, 49), 33, 3) in calls
    assert polygons.count((223, 155, 43)) >= 18
    assert polygons.count((255, 221, 123)) >= 18
    assert polygons.count((66, 38, 8)) >= 18
    assert (73, 43, 10) in circles
    assert not {(95, 58, 14), (202, 132, 31), (255, 210, 105), (255, 253, 225)} & set(circles)


def voyage_fight(cids, energy=0):
    j, v = draft()
    finish_draft(v)
    j.phase = "battle"
    game = GroveGame(j, ED, "oak")
    game.battle()
    scene = game.scene
    b = scene.b
    cards = [b.run.attach_card(M.Card(cid, b.run.defs)) for cid in cids]
    b.hand = cards
    b.energy = energy
    b.draw_pile = []
    b.discard = []
    b.used = []
    for _ in range(4):
        paint(scene)
    for _ in range(40):
        scene.update(.04)
        paint(scene)
    return scene, b, cards


def face_lum(face):
    return sum(pygame.transform.average_color(face)[:3])


def test_automatic_free_card_keeps_other_hand_cards_dim():
    """Бесплатная авто-карта (Последнее слово/Пробуждение/Рефлекс) не делает остальную руку играбельной."""
    scene, b, cards = voyage_fight(
        ("e_basic_defense", "e_moon_arrow", "e_thorn_seed", "e_moon_wolf", "e_basic_defense"), energy=0)
    auto = cards[0]
    assert all(scene.state_of(c)[:2] == (False, False) for c in b.hand)
    seen = set()
    scene.run_job(b.automatic(auto))
    for _ in range(160):
        scene.update(.04)
        paint(scene)
        seen.update(scene.state_of(c)[:2] for c in b.hand)
        if scene.job is None and scene.wait <= 0 and not scene.hv._pending:
            break
    assert auto not in b.hand
    assert not b._free_cast and b._free_cast_card is None
    assert (True, False) not in seen and (True, True) not in seen
    for c in b.hand:
        assert not b.can_play(c, "main")
        assert scene.state_of(c)[:2] == (False, False)
    card = b.hand[0]
    drawn = scene.hv._last_face[(card.uid, 1.0)]
    bright = CF.face(card, True, False, False, None, (), width=scene.face_w(1.0), inverted=True)
    assert face_lum(drawn) + 20 < face_lum(bright)


def test_hand_dims_immediately_after_energy_spent_without_hover():
    scene, b, cards = voyage_fight(("e_basic_defense",) * 4, energy=1)
    card = cards[0]
    assert scene.state_of(card)[:2] == (True, False)
    bright = scene.hv._last_face[(card.uid, 1.0)]
    b.energy = 0
    paint(scene)                                         # один кадр, без наведения и без update
    assert scene.state_of(card)[:2] == (False, False)
    dim = scene.hv._last_face[(card.uid, 1.0)]
    assert dim is not bright
    assert face_lum(dim) + 20 < face_lum(bright)
