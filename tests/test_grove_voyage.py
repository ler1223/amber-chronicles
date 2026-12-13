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
    drop(c, at(old[3]), True)
    drop(c, (0, 0))
    assert t.r.deck == old
    drop(c, at(old[3]))
    assert t.r.deck == old[:3] + [c] + old[4:]
    drop(c, at(old[3]))
    assert t.r.deck == old
    back = (width - 50, t.reserve_area.centery)
    drop(old[1], back)
    assert t.r.deck == old and "10" in t.msg
    drop(c, (width - 50, t.deck_area.centery))
    assert t.r.deck == old + [c] and len(Journey(j.path).run.deck) == 11
    drop(c, back)
    assert t.r.deck == old
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z, mod=pygame.KMOD_CTRL))
    assert t.r.deck == old + [c]
    v.launch()
    assert len(Journey(j.path).run.deck) == 11
