"""Точечные исправления Рощи: печать «Последнее слово», выкуп блистера, порог оружия, Силы, доход, гнёзда, Shift."""
import json
from pathlib import Path

import pygame

from deck import cardface as CF, gfx as G, model as M
from deck.battle import finish
from grove.panels import (GroveInspector, SealInspector, prepare_inspector,
                          draw_seal, seal_effect_notes, seal_entries, seal_kind, seal_marks, stamped)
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
    assert v.next_income_text() == "+100"
    j.stage = 23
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
    v.r.gold = 40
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


def test_shift_in_table_deck_column_shows_card_then_t_shows_seals():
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
    # Shift сначала открывает обычное описание карты, а не список печатей.
    assert isinstance(table.reading, GroveInspector) and table.seal_reading is None
    headings = [h for h, _, _ in table.reading._sections()]
    assert "Печати" in headings
    section = next(items for h, items, _ in table.reading._sections() if h == "Печати")
    titles = {title for title, _, _ in section}
    assert {SEALS["care"].name, SEALS["red"].name} <= titles
    # T открывает крупные карточки печатей.
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t))
    assert isinstance(table.seal_reading, SealInspector) and table.reading is None
    entries = table.seal_reading.entries
    assert [key for key, _ in entries] == ["care", "red"]
    assert table.seal_reading.card is card
    # Повторный T возвращает к описанию карты.
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t))
    assert table.seal_reading is None and isinstance(table.reading, GroveInspector)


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
    piles.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t))
    assert isinstance(piles.reading, SealInspector)
    assert [key for key, _ in piles.reading.entries] == ["care"]
    piles.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t))
    assert isinstance(piles.reading, GroveInspector)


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


def test_veteran_devour_and_memory_stacks_count_in_preview_and_notes():
    ready_pygame()
    j, v = draft()
    finish_draft(v)
    card = M.Card("e_moon_arrow", j.run.defs)
    j.run.album.insert(0, card)
    j.run.deck.append(card)
    partner = next(c for c in j.run.deck if c is not card)
    j.marks[card.uid] = [
        {"key": "veteran", "partner": None},
        {"key": "devour", "partner": None},
        {"key": "memory", "partner": None},
        {"key": "prism", "partner": partner.uid},
    ]
    v.refresh()
    j.phase = "battle"
    game = GroveGame(j, ED, "oak")
    game.battle()
    scene = game.scene
    b = scene.b
    b.hand = [card]
    b.energy = 9
    b.hero.ds["fae"] = 0
    foe = b.foes()[0]
    for other in b.foes()[1:]:
        other.hp = 0
    foe.hp = foe.max_hp = 100
    foe.shield = 0
    hc = b.hero.cell
    foe.cell = next(p for p in b.c.grid.cells
                    if b.free(p) and max(abs(p[0] - hc[0]), abs(p[1] - hc[1])) == 1)
    foe.edef = dict(foe.edef or {}, armor=0, cap=None, share=False, spikes=0, retaliate=0)
    assert j.seal_stacks(card, "veteran") == 0 and j.seal_stacks(card, "devour") == 0
    base = b.damage_preview(card, "main")[0]

    v.s["props"][str(card.uid)].update({"damage": 7, "stacks": {"veteran": 3, "devour": 2}})
    assert j.seal_stacks(card, "veteran") == 3 and j.seal_stacks(card, "devour") == 2
    assert b.damage_preview(card, "main")[0] == base + 7
    assert seal_marks(j, card)[:2] == (("veteran", 3), ("devour", 2))
    assert scene.card_face_key(card)[1] == ("veteran", "devour", "memory", "prism")
    old_key = scene.card_face_key(card)
    v.s["props"][str(card.uid)]["stacks"]["veteran"] = 4
    assert scene.card_face_key(card) == old_key      # счётчик стаков — только в осмотре по Shift
    assert j.seal_stacks(card, "veteran") == 4
    v.s["props"][str(card.uid)]["stacks"]["veteran"] = 3

    # Убийство картой даёт стак Пожирателя (+2 к урону навсегда).
    foe.hp = 1
    finish(b.play(card, "main", foe))
    assert not foe.alive
    assert v.s["props"][str(card.uid)]["damage"] == 9
    assert j.seal_stacks(card, "devour") == 3
    # Награда после боя: Ветеран +1 за бой с розыгрышем, Память сохраняет четверть бонуса.
    class FinishedBattle:
        played_ids = {card.uid}
        bonus = {card.uid: 8}

    v.reward(FinishedBattle())
    props = v.s["props"][str(card.uid)]
    assert props["damage"] == 12
    assert props["stacks"] == {"veteran": 4, "devour": 3}
    assert props["memory"] == 2
    assert j.seal_stacks(card, "veteran") == 4
    notes = seal_effect_notes(j, card, "veteran")
    assert any("Стаки: 4" in line and "+4 урона" in line for line in notes)
    notes = seal_effect_notes(j, card, "memory")
    assert "Сохранено: +2 урона." in notes


def _open_devour_battle():
    ready_pygame()
    j, v = draft("merc")
    finish_draft(v)
    card = M.Card("gm_finisher", j.run.defs)
    j.run.album.insert(0, card)
    j.run.deck.append(card)
    j.marks[card.uid] = [{"key": "devour", "partner": None}]
    v.refresh()
    j.phase = "battle"
    game = GroveGame(j, ED, "oak")
    game.battle()
    b = game.scene.b
    b.hand = [card]
    b.energy = 9
    return j, v, b, card


def _prep_foe(b, foe, cell, hp):
    foe.cell = cell
    foe.hp = foe.max_hp = hp
    foe.shield = 0
    foe.edef = dict(foe.edef or {}, armor=0, cap=None, share=False, spikes=0, retaliate=0)


def test_devour_counts_push_collision_kill():
    """Пожиратель срабатывает, когда карта добивает врага толчком о стену."""
    j, v, b, card = _open_devour_battle()
    foe = b.foes()[0]
    for other in b.foes()[1:]:
        other.hp = other.max_hp = 0
    hc = b.hero.cell
    wall = None
    for p in b.c.grid.cells:
        if not b.free(p) or p == hc:
            continue
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == dy == 0:
                    continue
                mid = (p[0] - dx, p[1] - dy)
                if mid != hc and not b.free(mid):
                    continue
                if not b.free((p[0] + dx, p[1] + dy), exclude=foe):
                    wall = (mid, p)
                    break
            if wall:
                break
        if wall:
            break
    assert wall is not None
    mid, cell = wall
    b.c._place(b.hero, mid, 0.0)
    _prep_foe(b, foe, cell, b.damage_preview(card, "main")[0] + 1)
    finish(b.play(card, "main", foe))
    assert not foe.alive
    assert v.s["props"][str(card.uid)]["damage"] == 2
    assert j.seal_stacks(card, "devour") == 1


def test_devour_counts_kills_by_echo_repeat():
    """Пожиратель считает убийства повторной копией карты (Эхо/пятая карта)."""
    j, v, b, card = _open_devour_battle()
    foes = b.foes()[:2]
    for other in b.foes()[2:]:
        other.hp = other.max_hp = 0
    hc = b.hero.cell
    spots = [p for p in b.c.grid.cells
             if b.free(p) and 1 <= max(abs(p[0] - hc[0]), abs(p[1] - hc[1])) <= 2]
    _prep_foe(b, foes[0], spots[0], 1)
    _prep_foe(b, foes[1], spots[1], 1)
    b.active.add("fifth")
    b.serial = 4                                  # следующая основная карта повторяется
    finish(b.play(card, "main", foes[0]))
    assert not foes[0].alive and not foes[1].alive
    assert v.s["props"][str(card.uid)]["damage"] == 4
    assert j.seal_stacks(card, "devour") == 2


def test_fae_threshold_and_linked_hand_preview():
    from tests.test_grove_expansion import battle as grove_battle, add as add_grove_card
    _, b = grove_battle(4)
    arrow = add_grove_card(b, "e_moon_arrow")
    b.hero.ds["fae"] = 5
    assert b.damage_preview(arrow, "main") == [11]      # порог 6 ещё не достигнут
    b.hero.ds["fae"] = 6
    assert b.damage_preview(arrow, "main") == [21]      # 6 базово + 3 феи × 3 урона
    roar = add_grove_card(b, "e_fae_roar")
    b.hero.ds["fae"] = 5
    assert b.damage_preview(roar, "main") == [18]       # урон внутри aoe_radius тоже виден
    b.hero.ds["fae"] = 6
    assert b.damage_preview(roar, "main") == [38]       # 8 + 6×2 + 6 фей × 3

    # Условие linked_hand не должно считать саму разыгрываемую карту в руке.
    thread = M.Card("e_ariadne_thread", b.run.defs)
    b.hero.ds["fae"] = 0
    b.hand = [thread]
    assert b.damage_preview(thread, "main") == [5]
    partner = M.Card("e_twin_stars", b.run.defs)
    b.hand = [thread, partner]
    assert b.damage_preview(thread, "main") == [9]


def test_prism_and_granted_tags_are_described_in_grove_inspector():
    j, v = draft()
    finish_draft(v)
    card = M.Card("e_moon_arrow", j.run.defs)
    j.run.album.insert(0, card)
    j.run.deck.append(card)
    partner = next(c for c in j.run.deck if c is not card and any(
        t not in M.RULE_TAGS and t not in ("unique", "unactivatable") for t in c.tag_ids))
    j.marks[card.uid] = [{"key": "red", "partner": None}, {"key": "prism", "partner": partner.uid}]
    j.marks[partner.uid] = [{"key": "care", "partner": None}]
    v.refresh()
    copied = list(dict.fromkeys(
        M.tag_label(t) for t in partner.tag_ids
        if t not in M.RULE_TAGS and t not in ("unique", "unactivatable")))
    assert copied and set(copied) <= set(card.tags)
    red_notes = seal_effect_notes(j, card, "red")
    assert any("Даёт теги: Связь" in line for line in red_notes)
    prism_notes = seal_effect_notes(j, card, "prism", partner=partner)
    assert any("Партнёр — " + j.card_label(partner) in line for line in prism_notes)
    assert any("Копирует теги партнёра: " + ", ".join(copied) in line for line in prism_notes)
    assert j.linked_to(partner) == [card]

    class FakeGame:
        journey = j

    sections = GroveInspector(FakeGame(), card, pinned=True)._sections()
    seals_section = next(items for heading, items, _ in sections if heading == "Печати")
    seal_body = {title: body for title, body, _ in seals_section}
    assert any("Копирует теги партнёра" in body for body in seal_body.values())
    assert any("Даёт теги: Связь" in body for body in seal_body.values())
    tags_section = next(items for heading, items, _ in sections if heading == "Теги карты")
    assert set(copied) <= {title for title, _, _ in tags_section}
    partner_sections = GroveInspector(FakeGame(), partner, pinned=True)._sections()
    linked = next(items for heading, items, _ in partner_sections if heading == "Связи и резонансы")
    assert ("Связанная карта", j.card_label(card)) in {(title, body) for title, body, _ in linked}
    seal = SealInspector(FakeGame(), seal_entries(j, card=partner), card=partner)
    assert j.card_label(card) in seal.links


def test_battle_shift_opens_description_and_t_switches_to_seals():
    ready_pygame()
    j, v = draft()
    finish_draft(v)
    card = M.Card("e_moon_arrow", j.run.defs)
    j.run.album.insert(0, card)
    j.run.deck.append(card)
    j.marks[card.uid] = [{"key": "veteran", "partner": None}, {"key": "devour", "partner": None}]
    v.s["props"][str(card.uid)] = {"damage": 7, "stacks": {"veteran": 3, "devour": 2}}
    v.refresh()
    j.phase = "battle"
    game = GroveGame(j, ED, "oak")
    game.battle()
    fight = game.scene
    fight.b.hand = [card]
    fight.hv.hit = lambda pos: card.uid
    fight.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LSHIFT))
    prepare_inspector(fight, "inspect")
    assert isinstance(fight.inspect, GroveInspector) and fight.seal_inspect is None
    sections = fight.inspect._sections()
    seal_body = {title: body for heading, items, _ in sections if heading == "Печати"
                 for title, body, _ in items}
    assert any("Стаки: 3" in body and "+3 урона" in body for body in seal_body.values())
    assert any("Стаки: 2" in body and "+4 урона" in body for body in seal_body.values())

    fight.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t))
    assert isinstance(fight.seal_inspect, SealInspector) and fight.inspect is None
    assert [key for key, _ in fight.seal_inspect.entries] == ["veteran", "devour"]
    assert fight.seal_inspect.card is card
    paint(fight)
    assert fight.seal_inspect.tags_rect is not None
    fight.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                    pos=fight.seal_inspect.tags_rect.center))
    assert isinstance(fight.inspect, GroveInspector) and fight.seal_inspect is None
    paint(fight)
    assert fight.inspect.seals_rect is not None
    fight.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                    pos=fight.inspect.seals_rect.center))
    assert isinstance(fight.seal_inspect, SealInspector) and fight.inspect is None


def test_face_seals_hide_counts_while_shift_inspectors_keep_them():
    ready_pygame()
    j, v = draft()
    finish_draft(v)
    card = M.Card("e_moon_arrow", j.run.defs)
    j.run.album.insert(0, card)
    j.run.deck.append(card)
    j.marks[card.uid] = [{"key": "veteran", "partner": None}, {"key": "devour", "partner": None}]
    v.s["props"][str(card.uid)] = {"damage": 6, "stacks": {"veteran": 3, "devour": 2}}
    v.refresh()
    img = pygame.Surface((120, 180), pygame.SRCALPHA)
    img.fill((20, 30, 25))
    with_counts = stamped(img, [("veteran", 3), ("devour", 2)])
    without_counts = stamped(img, ["veteran", "devour"])
    assert pygame.image.tobytes(with_counts, "RGBA") == pygame.image.tobytes(without_counts, "RGBA")
    plain = pygame.Surface((40, 40), pygame.SRCALPHA)
    draw_seal(plain, "veteran", (20, 20), 32)
    marked = pygame.Surface((40, 40), pygame.SRCALPHA)
    draw_seal(marked, "veteran", (20, 20), 32, count=3)
    assert pygame.image.tobytes(plain, "RGBA") != pygame.image.tobytes(marked, "RGBA")

    game = GroveGame(j, ED, "oak")
    label = game.seal_label(card)
    assert SEALS["veteran"].name in label and "×" not in label and "3" not in label

    class FakeGame:
        journey = j

    sections = GroveInspector(FakeGame(), card, pinned=True)._sections()
    titles = [title for heading, items, _ in sections if heading == "Печати"
              for title, _, _ in items]
    assert f"{SEALS['veteran'].name} ×3" in titles
    assert f"{SEALS['devour'].name} ×2" in titles
    assert seal_marks(j, card) == (("veteran", 3), ("devour", 2))
    assert SealInspector(FakeGame(), seal_entries(j, card=card), card=card).entries


def test_battle_hud_merges_fae_grows_orb_and_hides_stage_and_journal(monkeypatch):
    ready_pygame()
    from deck import elf_ui as ELF
    scene, b, _cards = voyage_fight(("e_moon_arrow",), energy=3)
    b.hero.ds["fae"] = 6
    assert scene.show_journal is False
    assert scene.side_height() == 134 + ELF.garden_height(b.garden) - 14
    assert scene.side_height() > 134
    assert not scene.ui_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_l))
    assert scene.log_open is False
    assert not scene.ui_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                  pos=scene.log_rect.center))
    assert scene.log_open is False

    garden_calls = []
    original_garden = ELF.draw_garden

    def spy_garden(surf, sk, garden, x, bottom, mouse, hovered, **kwargs):
        garden_calls.append(kwargs)
        return original_garden(surf, sk, garden, x, bottom, mouse, hovered, **kwargs)

    texts = []
    original_text = scene.skin.text

    def spy_text(surf, text, *args, **kwargs):
        texts.append(str(text))
        return original_text(surf, text, *args, **kwargs)

    monkeypatch.setattr(ELF, "draw_garden", spy_garden)
    monkeypatch.setattr(scene.skin, "text", spy_text)
    paint(scene)
    assert garden_calls and all(call.get("embedded") for call in garden_calls)
    assert garden_calls[0].get("width") == 248
    assert not any("Журнал" in text for text in texts)
    assert not any("Комариная топь" in text or "Круг 1" in text for text in texts)
    assert any("Феи" in text for text in texts)

    energy_sizes = []
    original_energy = ELF.draw_energy

    def spy_energy(surf, sk, x, y, value, maximum, **kwargs):
        energy_sizes.append(kwargs.get("size"))
        return original_energy(surf, sk, x, y, value, maximum, **kwargs)

    monkeypatch.setattr(ELF, "draw_energy", spy_energy)
    with T.use_fonts(CF.title_style(), CF.font):
        scene.draw_hand_energy(pygame.Surface((1280, 800), pygame.SRCALPHA))
    assert energy_sizes == [168]
