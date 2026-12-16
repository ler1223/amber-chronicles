"""Точечные исправления Рощи: руна «Последнее слово», выкуп блистера, порог оружия, Силы, доход, гнёзда, Shift."""
import json
from pathlib import Path

import pygame

from deck import cardface as CF, gfx as G, model as M
from deck.battle import finish
from grove.imprints import RUNES
from grove.panels import GroveInspector, seal_kind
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
    assert isinstance(table.reading, GroveInspector)
    assert table.reading.marks() == ("care", "red")
    headings = [h for h, _, _ in table.reading._sections()]
    assert "Печати и руны" in headings
    section = next(items for h, items, _ in table.reading._sections() if h == "Печати и руны")
    titles = {title for title, _, _ in section}
    assert {SEALS["care"].name, SEALS["red"].name} <= titles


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
    assert "Печати и руны" in [h for h, _, _ in piles.reading._sections()]


def test_elite_reward_shows_native_seals_as_seals():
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
    assert kinds.count("Печать") == 1 and kinds.count("Руна") == 2
    assert all((k in RUNES) == (kind == "Руна") for k, kind in zip(row["keys"], kinds))
    game = GroveGame(j, ED, "oak")
    table = Table(game, "deck")
    table.relayout(1280, 800)
    calls = []
    paint_capture(table, calls)
    upper = [text.upper() for text in calls]
    assert "ПЕЧАТЬ" in upper and "РУНА" in upper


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
    canvas = G.Canvas(pygame.Surface((1280, 800)))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        original_lines = pygame.draw.lines
        original_polygon = pygame.draw.polygon

        def capture_lines(surf, color, closed, points, width=1):
            calls.append((tuple(color), len(points), width))
            return original_lines(surf, color, closed, points, width)

        def capture_polygon(surf, color, points, width=0):
            polygons.append(tuple(color))
            return original_polygon(surf, color, points, width)

        pygame.draw.lines = capture_lines
        pygame.draw.polygon = capture_polygon
        try:
            scene.draw(canvas)
        finally:
            pygame.draw.lines = original_lines
            pygame.draw.polygon = original_polygon
    assert ((69, 41, 10), 33, 12) in calls
    assert any(color == (143, 88, 21) and npoints == 33 for color, npoints, _ in calls)
    assert ((231, 170, 49), 33, 3) in calls
    assert polygons.count((223, 155, 43)) >= 18
    assert polygons.count((255, 221, 123)) >= 18
    assert polygons.count((66, 38, 8)) >= 18
