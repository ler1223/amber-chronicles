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
    j = Journey(tmp_path / "game.json", 11)
    j.cleared = {1, 2, 3}
    g = GroveGame(j, ED, "oak")

    def click(rect):
        for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            g.scene.handle(pygame.event.Event(event, pos=rect.center, button=1))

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
    click(g.scene.rects["bag"])
    card = g.scene.upper[0]
    old = g.run.deck[0]
    click(g.scene.rects["card", card.uid])
    click(g.scene.rects["card", old.uid])
    assert card in g.run.deck and old in g.run.album and old not in g.run.deck
    click(g.scene.rects["leave"])
    assert isinstance(g.scene.b, VoyageBattle)
    assert bot.play_battle(g.scene.b, turns=65) == "victory"
    g.battle_over(g.scene.b)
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
    for i in range(31):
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
    assert j.cycle == 2 and j.record == 6 and v.limit == 5
    assert v.r.fight == 31 and len(v.s["packs"]) == 31 and v.r.gold > 0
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

    def at(c):
        return t.rects["card", c.uid].center

    def mouse(event, pos):
        t.handle(pygame.event.Event(event, pos=pos, button=1))

    def drop(c, pos, cancel=False):
        mouse(pygame.MOUSEBUTTONDOWN, at(c))
        mouse(pygame.MOUSEMOTION, pos)
        assert t.drag == ("card", c.uid)
        if cancel:
            t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        mouse(pygame.MOUSEBUTTONUP, pos)
        assert not t.drag

    old = t.r.deck[:]
    c = t.upper[0]
    t.activate("lowernext")
    assert t.bottom == t.n and t.offset == 0
    drop(c, at(old[3]), True)
    drop(c, (0, 0))
    assert t.r.deck == old
    drop(c, at(old[3]))
    assert t.r.deck == old[:3] + [c] + old[4:]
    drop(c, at(old[3]))
    assert t.r.deck == old
    t.activate(("lowerpage", 0))
    back = t.rects["to_bag"].center
    drop(old[1], back)
    assert t.r.deck == old and "10" in t.msg
    drop(c, t.rects["to_deck"].center)
    assert t.r.deck == old + [c] and len(Journey(j.path).run.deck) == 11
    drop(c, back)
    assert t.r.deck == old
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z, mod=pygame.KMOD_CTRL))
    assert t.r.deck == old + [c]
    v.launch()
    assert len(Journey(j.path).run.deck) == 11


@pytest.mark.parametrize("width", [1280, 1911])
def test_fire_drag_and_save(width, tmp_path):
    j, v = draft(path=tmp_path / "burn.json")
    t = Table(GroveGame(j, ED, "oak"), "bag")
    for i in range(22):
        v.r.album.append(M.Card("e_moon_arrow", v.r.defs))
    v.r.gold = 0
    v.change(v.r.album[-1])
    t.relayout(width, 800)

    def click(a, b=None):
        t.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=t.rects[a].center))
        t.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=t.rects[b or a].center))

    assert t.spread and len(t.faces) == 2 * t.n
    assert all(rect.width >= 245 for rect, card in t.faces)
    click("density")
    assert len(t.faces) == len(v.r.album)
    initial = v.r.deck[:]
    click("sort")
    click("density")
    assert v.r.deck == initial
    c = v.r.deck[2]
    click(("lowerpage", t.ordered(t.r.deck).index(c) // t.n))
    click(("card", c.uid), "burn")
    assert t.confirm_burn is c and v.r.gold == 0 and c in v.r.deck
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert t.confirm_burn is None and v.r.gold == 0
    click(("card", c.uid), "burn")
    click("burn_yes")
    assert len(v.r.deck) == 10 and c not in v.r.album and v.r.gold == 3
    with pytest.raises(ValueError):
        v.burn(c)
    with pytest.raises(ValueError):
        v.burn(v.r.deck[0])
    other = Journey(j.path)
    assert other.run.gold == 3 and c.uid not in [o.uid for o in other.run.album]
    assert len(other.run.deck) == 10


@pytest.mark.parametrize("width", [1280, 1911])
def test_reading_pages_and_drag_across_pages(width, tmp_path):
    j, v = draft(path=tmp_path / "pages.json")
    for _ in range(25):
        v.r.album.append(M.Card("e_moon_arrow", v.r.defs))
    t = Table(GroveGame(j, ED, "oak"), "bag")
    t.relayout(width, 800)
    t.mouse = t.reserve_area.center
    wheel = pygame.event.Event(pygame.MOUSEWHEEL, y=-1)
    seen = []
    for off in range(0, len(t.upper), t.n):
        assert (t.offset, t.bottom) == (off, 0)
        assert ("upperpage", off // t.n) in t.rects
        seen.extend(c.uid for rect, c in t.faces if t.reserve_area.contains(rect))
        t.handle(wheel)
    assert seen == [c.uid for c in t.upper]
    assert t.offset == off
    t.activate("density")
    t.activate("density")
    assert t.offset == off
    src = t.upper[off]
    pos = t.rects["card", src.uid].center
    t.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    t.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=t.deck_area.center))
    t.handle(wheel)
    assert t.bottom == t.n and t.offset == off
    target = t.rects["card", v.r.deck[t.n].uid].center
    t.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=target))
    assert v.r.deck[t.n] is src


@pytest.mark.parametrize("width", [1280, 1911])
def test_hand_pages_transfer_undo_and_fire(width, tmp_path):
    j, v = draft(path=tmp_path / "hand.json")
    cards = [M.Card("e_moon_arrow", v.r.defs) for _ in range(9)]
    v.r.album.extend(cards)
    t = Table(GroveGame(j, ED, "oak"), "bag")
    t.relayout(width, 800)

    def mouse(event, pos):
        t.handle(pygame.event.Event(event, button=1, pos=pos))

    def click(key):
        p = t.rects[key].center
        mouse(pygame.MOUSEBUTTONDOWN, p)
        mouse(pygame.MOUSEBUTTONUP, p)

    def drag(src, dst):
        mouse(pygame.MOUSEBUTTONDOWN, t.rects[src].center)
        pos = t.rects[dst].center
        mouse(pygame.MOUSEMOTION, pos)
        mouse(pygame.MOUSEBUTTONUP, pos)

    auto = t.n
    for _ in range(5):
        click("more")
    assert t.n == 6 and Journey(j.path).voyage["page_size"] == 6
    assert len(t.faces) == 12
    for rect, c in t.faces:
        assert (t.reserve_area if c in cards else t.deck_area).contains(rect)
        assert t.hit(rect.center) == ("card", c.uid)
    click("auto_count")
    assert t.n == auto
    click("fewer")
    assert t.n == 2
    for i in [0, 1, 1, 1]:
        click(("card", cards[i].uid))
    click("uppernext")
    click(("card", cards[2].uid))
    assert t.hand == cards[:3]
    deck = v.r.deck[:]
    drag(("hand", t.picked.uid), ("card", deck[0].uid))
    assert v.r.deck == deck + cards[:3] and not t.hand
    click("undo")
    assert v.r.deck == deck
    click("upperprev")
    click(("card", cards[0].uid))
    click(("card", cards[1].uid))
    gold = v.r.gold
    total = v.burn_total(cards[:2])
    drag(("card", cards[0].uid), "burn")
    click("burn_no")
    assert t.hand == cards[:2] and v.r.gold == gold
    click("burn")
    click("burn_yes")
    assert not t.hand and not t.undo_stack
    saved = Journey(j.path)
    assert saved.run.gold == gold + total
    assert not {c.uid for c in cards[:2]} & {c.uid for c in saved.run.album}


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
