import pygame
import pytest
from deck.battle import finish
from deck import model as M, bot
from grove.imprints import GLOBALS, RUNES, PAIRS
from grove.run import Journey
from grove.screens import GroveGame
from grove.table import Table, Opening
from grove.voyage import Voyage, KINDS, SPECS
from grove.voyage_battle import VoyageBattle
from tests.test_expedition import ED


def draft(hero="elf", path=None):
    j = Journey(path, 11, hero)
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)
    v = Voyage(j)
    assert len(set(v.s["choices"])) == 3
    v.choose_global(v.s["choices"][0])
    assert len(v.s["packs"]) == 3
    return j, v


@pytest.mark.parametrize("hero", ["elf", "hunter", "merc", "pyro"])
def test_all_packs_and_guarantees(hero, tmp_path):
    j, v = draft(hero, tmp_path / "run.json")
    for tier, (n, take, minimum) in enumerate(SPECS):
        v.give_pack(tier, "plain")
        p = v.reveal(-1)
        assert len(p["items"]) == n and p["take"] == take
        assert all(
            rank >= required
            for rank, required in zip(sorted((entry["rank"] for entry in p["items"]), reverse=True), minimum)
        )
        v.collect(-1, [0])
    for kind in KINDS:
        v.give_pack(4, kind)
        p = v.reveal(-1)
        assert p == Voyage(Journey(j.path)).reveal(-1)
        cards = v.collect(-1, range(p["take"]))
        if kind == "pair":
            assert j.slots(cards[0])[-1]["partner"] == cards[1].uid
        if kind == "mix":
            assert len(cards) == 1 and cards[0].base["fusion"]
    loaded = Journey(j.path)
    assert [(c.uid, c.cid) for c in loaded.run.album] == [(c.uid, c.cid) for c in j.run.album]
    assert all(c in loaded.run.album for c in loaded.run.deck)
    assert loaded.voyage == j.voyage


@pytest.mark.parametrize("width", [1280, 1911])
def test_draft_mouse_and_resumption(width, tmp_path):
    j = Journey(tmp_path / "game.json", 3)
    j.cleared = {1, 2, 3}
    g = GroveGame(j, ED, "oak")

    def click(rect, mod=0):
        for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            g.scene.handle(pygame.event.Event(event, pos=rect.center, button=1, mod=mod))

    g.scene.relayout(width, 800)
    click(g.scene.regions[3])
    click(g.scene.CONFIRM)
    assert isinstance(g.scene, Table) and j.phase == "draft"
    g.scene.relayout(width, 800)
    click(g.scene.rects["pick", j.voyage["choices"][0]])
    click(g.scene.rects["take"])
    for _ in range(3):
        click(g.scene.rects["pack", 0])
        assert isinstance(g.scene, Opening)
        g.scene.relayout(width, 800)
        r = g.scene.pack_rect
        g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(r.left + 8, r.top + 20), button=1))
        g.scene.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=(r.right, r.top + 20)))
        g.scene.update(1)
        assert g.scene.stage == "fan"
        for rect in g.scene.tiles[: g.scene.pack["take"]]:
            click(rect)
        click(g.scene.done_rect)
    g = GroveGame(Journey(j.path), ED, "oak")
    g.resume()
    g.scene.relayout(width, 800)
    click(g.scene.rects["deck"])
    card = next(c for c in g.run.album if c not in g.run.deck)
    click(g.scene.rects["card", card.uid])
    assert card in g.scene.hand and card not in g.run.deck
    click(g.scene.rects["card", card.uid], pygame.KMOD_CTRL)
    assert card in g.run.deck and len(g.run.deck) == 11
    click(g.scene.rects["leave"])
    assert isinstance(g.scene.b, VoyageBattle)
    assert bot.play_battle(g.scene.b, turns=65) == "victory"
    g.battle_over(g.scene.b)
    from grove.victory import VictoryScreen
    assert isinstance(g.scene, VictoryScreen)
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert 20 <= g.run.gold <= 30
    g.camp_activity("cards")
    assert len(g.scene.s["packs"]) == 1


def test_seals_and_persistent_costs(tmp_path):
    j, v = draft("merc", tmp_path / "marks.json")
    c, other = v.r.deck[:2]
    v.s["stock"] = ["red", "silent", "spark", "satellite"]
    v.install(c, "red")
    assert "linked" in M.card_rules(c.d) and "linked" not in other.tag_ids
    with pytest.raises(ValueError):
        v.install(c, "silent")
    v.r.gold = 10000
    for _ in range(6):
        before = v.socket_price(c)
        v.socket(c)
        assert v.socket_price(c) > before
    assert v.capacity(c) > 5
    v.install(c, "silent")
    v.install(c, "spark")
    v.install(c, "satellite", other)
    assert "Шёпот" in v.s["discoveries"]
    gold = v.r.gold
    v.extract(c, 2)
    assert v.r.gold == gold - 25 and "fire" not in c.tag_ids
    other_j = Journey(j.path)
    assert other_j.slots(other_j.run.deck[0])[-1]["partner"] == other.uid
    assert other_j.voyage["stock"] == ["spark"]
    assert other_j.run.gold == gold - 25


def test_economy_and_cycles(tmp_path):
    j, v = draft(path=tmp_path / "cycle.json")
    for _ in range(3):
        v.collect(0, [])
    v.launch()
    for i in range(51):
        b = VoyageBattle(ED, j)
        b.result = "victory"
        j.complete_battle(b)
        if j.phase == "won":
            j.continue_cycle()
        j = Journey(j.path)
        v = Voyage(j)
        if v.s["choices"]:
            v.choose_global(v.s["choices"][0])
        while v.s["pending"]:
            v.take_seals(v.s["pending"][0]["keys"][:1])
        if j.phase == "between":
            v.launch()
        else:
            j.leave_camp()
    assert j.cycle == 2 and j.record == 10 and v.limit == 5
    assert v.r.fight == 51 and len(v.s["packs"]) == 51 and v.r.gold > 0
    assert len(v.s["active"]) == 3
    v.market()
    gold = v.r.gold
    v.buy(3)
    v.take_seals(v.s["pending"][0]["keys"][:2])
    assert v.r.gold == gold - 60
    with pytest.raises(ValueError):
        v.buy(3)


def test_seal_repeat_and_cost():
    j, v = draft("hunter")
    for _ in range(3):
        v.collect(0, [])
    v.launch()
    v.s["active"] = []
    c = v.r.deck[0]
    for key in ("perfect", "return", "temper", "spark", "light"):
        v._mark(c, key)
    v.refresh()
    b = VoyageBattle(ED, j)
    if c not in b.hand:
        b.draw_pile.remove(c)
        b.receive_card(c)
    assert b.effective_cost(c) == 0
    foe = b.foes()[0]
    foe.cell = next(
        p
        for p in b.c.grid.cells
        if b.free(p) and b.los(b.hero.cell, p) and max(abs(x - y) for x, y in zip(p, b.hero.cell)) == 2
    )
    foe.hp = foe.max_hp = 100
    foe.edef = dict(foe.edef, armor=0, cap=None, share=False)
    foe.shield = 0
    finish(b.play(c, "main", foe))
    assert c in b.hand and b.bonus[c.uid] == 4
    assert foe.ds["burn"] == 4 and foe.hp == 92
    finish(b.play(c, "main", foe))
    assert c not in b.hand and b.bonus[c.uid] == 6


@pytest.mark.parametrize("width", [1280, 1911])
def test_drag_deck_and_undo(width, tmp_path):
    j, v = draft(path=tmp_path / "drag.json")
    while v.s["packs"]:
        v.reveal(0)
        v.collect(0, [0])
    t = Table(GroveGame(j, ED, "oak"), "bag")
    t.relayout(width, 800)

    def mouse(event, pos):
        t.handle(pygame.event.Event(event, pos=pos, button=1))

    def drop_card(uid, pos, cancel=False):
        start = t.rects[("card", uid)].center
        mouse(pygame.MOUSEBUTTONDOWN, start)
        mouse(pygame.MOUSEMOTION, pos)
        assert t.drag == ("card", uid)
        if cancel:
            t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        mouse(pygame.MOUSEBUTTONUP, pos)
        assert not t.drag

    old = t.r.deck[:]
    c = next(x for x in t.r.album if x not in t.r.deck)
    t.activate(("filter", 2))
    t.relayout(width, 800)
    assert ("card", c.uid) in t.rects
    target = old[3]
    row = t.rects[("deckrow", target.uid)].center
    drop_card(c.uid, row, cancel=True)
    assert t.r.deck == old
    drop_card(c.uid, (2, 2))
    assert t.r.deck == old
    drop_card(c.uid, row)
    assert t.r.deck == old[:3] + [c] + old[4:]
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z, mod=pygame.KMOD_CTRL))
    assert t.r.deck == old
    # Перетаскивание карты на свободную часть панели колоды добавляет её.
    drop_card(c.uid, (t.panel_x + 4, t.panel_y + 3))
    assert t.r.deck == old + [c] and len(Journey(j.path).run.deck) == 11
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z, mod=pygame.KMOD_CTRL))
    assert t.r.deck == old
    # Перетаскивание строки колоды на карту сумки меняет их местами.
    start = t.rects[("deckrow", target.uid)].center
    dest = t.rects[("card", c.uid)].center
    mouse(pygame.MOUSEBUTTONDOWN, start)
    mouse(pygame.MOUSEMOTION, dest)
    assert t.drag == ("deckrow", target.uid)
    mouse(pygame.MOUSEBUTTONUP, dest)
    assert t.r.deck == old[:3] + [c] + old[4:]
    # Минимум колоды: кнопка × не даёт убрать карту из десяти.
    t.activate(("remove", t.r.deck[1].uid))
    assert len(t.r.deck) == 10 and "10" in t.msg
    # Сортировка и фильтры не меняют состав колоды.
    t.activate("sort")
    t.activate(("filter", 1))
    t.relayout(width, 800)
    assert t.r.deck == old[:3] + [c] + old[4:]
    v.launch()
    assert len(Journey(j.path).run.deck) == 10


@pytest.mark.parametrize("width", [1280, 1911])
def test_fire_drag_and_save(width, tmp_path):
    j, v = draft(path=tmp_path / "burn.json")
    t = Table(GroveGame(j, ED, "oak"), "bag")
    for i in range(22):
        v.r.album.append(M.Card("e_moon_arrow", v.r.defs))
    v.r.gold = 0
    v.change(v.r.album[-1])
    t.relayout(width, 800)

    def mouse(event, pos):
        t.handle(pygame.event.Event(event, pos=pos, button=1))

    def drag_row_to_burn(card):
        start = t.rects[("deckrow", card.uid)].center
        end = t.burn_rect.center
        mouse(pygame.MOUSEBUTTONDOWN, start)
        mouse(pygame.MOUSEMOTION, end)
        assert t.drag == ("deckrow", card.uid)
        mouse(pygame.MOUSEBUTTONUP, end)

    c = max(v.r.deck, key=lambda card: v.burn_value(card))
    value = v.burn_value(c)
    assert len(v.r.deck) == 11
    drag_row_to_burn(c)
    assert t.confirm_burn == [c] and v.r.gold == 0 and c in v.r.deck
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert t.confirm_burn is None and v.r.gold == 0
    drag_row_to_burn(c)
    t.activate("burn_yes")
    assert len(v.r.deck) == 10 and c not in v.r.album and v.r.gold == value
    with pytest.raises(ValueError):
        v.burn(c)
    with pytest.raises(ValueError):
        v.burn(v.r.deck[0])
    other = Journey(j.path)
    assert other.run.gold == value and c.uid not in [o.uid for o in other.run.album]
    assert len(other.run.deck) == 10


@pytest.mark.parametrize("width", [1280, 1911])
def test_reading_pages_and_drag_across_pages(width, tmp_path):
    j, v = draft(path=tmp_path / "pages.json")
    for _ in range(25):
        v.r.album.append(M.Card("e_moon_arrow", v.r.defs))
    t = Table(GroveGame(j, ED, "oak"), "bag")
    t.relayout(width, 800)
    assert len(t.grid_cards_all) == len(t.r.album) and t.grid_max > 0
    seen = []
    for _ in range(40):
        t.relayout(width, 800)
        seen.extend(c.uid for rect, c in t.faces)
        if t.grid_scroll >= t.grid_max - 0.5:
            break
        t.activate("page_next")
        for _ in range(4):
            t.update(0.05)
    assert set(seen) == {c.uid for c in t.r.album}
    t.activate(("filter", 2))
    t.relayout(width, 800)
    assert t.grid_max > 0
    t.grid_scroll = t.grid_target = 0.0
    t.relayout(width, 800)
    t.mouse = (t.left_x + t.left_w // 2, 300)
    t.handle(pygame.event.Event(pygame.MOUSEWHEEL, y=-1))
    assert t.grid_target > 0 and t.grid_scroll == 0
    t.update(0.05)
    assert 0 < t.grid_scroll <= t.grid_target
    for _ in range(30):
        t.update(0.05)
    assert abs(t.grid_scroll - t.grid_target) < 0.5
    t.grid_scroll = t.grid_target = 0.0
    t.relayout(width, 800)
    src = t.faces[0][1]
    target = v.r.deck[4]
    start = t.rects[("card", src.uid)].center
    dest = t.rects[("deckrow", target.uid)].center
    t.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=start))
    t.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=dest))
    assert t.drag == ("card", src.uid)
    t.handle(pygame.event.Event(pygame.MOUSEWHEEL, y=1))
    t.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=dest))
    assert v.r.deck[4] is src


@pytest.mark.parametrize("width", [1280, 1911])
def test_hand_pages_transfer_undo_and_fire(width, tmp_path):
    j, v = draft(path=tmp_path / "hand.json")
    cards = [M.Card("e_moon_arrow", v.r.defs) for _ in range(9)]
    v.r.album.extend(cards)
    t = Table(GroveGame(j, ED, "oak"), "bag")
    t.relayout(width, 800)
    t.activate(("filter", 2))
    t.relayout(width, 800)
    assert len(t.faces) == 9

    def mouse(event, pos, mod=0):
        t.handle(pygame.event.Event(event, button=1, pos=pos, mod=mod))

    def select_click(card):
        pos = t.rects[("card", card.uid)].center
        mouse(pygame.MOUSEBUTTONDOWN, pos)
        mouse(pygame.MOUSEBUTTONUP, pos)

    select_click(cards[0])
    select_click(cards[1])
    assert t.hand == cards[:2]
    select_click(cards[1])
    assert t.hand == [cards[0]]
    select_click(cards[1])
    assert t.hand == cards[:2]
    deck = v.r.deck[:]
    t.activate("group_add")
    assert v.r.deck == deck + cards[:2] and not t.hand
    t.activate("undo")
    assert v.r.deck == deck
    select_click(cards[0])
    select_click(cards[1])
    assert t.hand == cards[:2]
    gold = v.r.gold
    total = v.burn_total(cards[:2])
    t.activate("group_burn")
    assert t.confirm_burn == cards[:2]
    t.activate("burn_no")
    assert t.confirm_burn is None and t.hand == cards[:2] and v.r.gold == gold
    t.activate("group_burn")
    t.activate("burn_yes")
    assert not t.hand and not t.undo_stack
    saved = Journey(j.path)
    assert saved.run.gold == gold + total
    assert not {c.uid for c in cards[:2]} & {c.uid for c in saved.run.album}


def test_plain_click_selects_and_ctrl_click_moves_card_between_deck_and_bag(tmp_path):
    j, v = draft(path=tmp_path / "swap.json")
    while v.s["packs"]:
        v.collect(0, [0])
    v.launch()
    extra = next(c for c in v.r.album if c not in v.r.deck)
    v.change(extra)
    t = Table(GroveGame(j, ED, "oak"), "deck")
    t.relayout(1280, 800)

    def click(card, mod=0):
        pos = t.rects[("card", card.uid)].center
        for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            t.handle(pygame.event.Event(event, button=1, pos=pos, mod=mod))

    deck_card = next(c for c in t.grid_cards if c in t.r.deck)
    click(deck_card)
    assert deck_card in t.hand and deck_card in t.r.deck and len(t.r.deck) == 11
    click(deck_card, pygame.KMOD_CTRL)
    assert deck_card not in t.r.deck and deck_card not in t.hand and len(t.r.deck) == 10
    click(deck_card)
    assert deck_card in t.hand and deck_card not in t.r.deck
    click(deck_card, pygame.KMOD_CTRL)
    assert deck_card in t.r.deck and deck_card not in t.hand and len(t.r.deck) == 11


def test_reject_entire_hand(tmp_path, monkeypatch):
    j, v = draft(path=tmp_path / "atomic.json")
    cards = [M.Card("e_moon_arrow", v.r.defs) for _ in range(3)]
    v.r.album.extend(cards)
    original = v.r.deck[:]
    with monkeypatch.context() as m:
        m.setitem(v.r.defs["e_moon_arrow"], "unique", True)
        with pytest.raises(ValueError):
            v.change_many(cards)
    assert v.r.deck == original
    v.change(cards[0])
    gold = v.r.gold
    for action in (v.change_many, v.burn_many):
        with pytest.raises(ValueError):
            action(v.r.deck[:2])
        with pytest.raises(ValueError):
            action([cards[1], cards[1]])
    assert v.r.deck == original + cards[:1] and v.r.gold == gold
    assert all(c in v.r.album for c in cards)


def test_burn_dismantles_pairs_without_free_extraction(tmp_path):
    j, v = draft(path=tmp_path / "pair.json")
    c = M.Card("e_moon_arrow", v.r.defs)
    v.r.album.append(c)
    host = v.r.deck[0]
    v.s["stock"] = ["satellite", "silent"]
    v.install(host, "satellite", c)
    v.install(c, "silent")
    v.prop(c)["rank"] = 5
    gold = v.r.gold
    assert v.burn(c) == 20
    assert v.r.gold == gold + 20
    assert str(c.uid) not in v.s["props"] and c.uid not in j.marks
    assert not j.slots(host) and v.s["stock"] == ["satellite"]
    assert Journey(j.path).voyage["stock"] == ["satellite"]
