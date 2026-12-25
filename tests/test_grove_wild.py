"""Ветка Эльфа — отдельный маршрут, долгие бои, сборки и новые карты."""
from collections import Counter

import pygame
import pytest

from deck import cardface as CF, model as M
from deck.battle import finish
from grove.content import UNIVERSAL
from grove.elf_game import ElfGame, WildFight
from grove.elf_lobby import CardBook, ElfHome, TrialHall
from grove.run import Journey
from grove.screens import GroveGame
from grove.table import Opening
from grove.trails import LANDS, free_plan
from grove.voyage import Voyage, SPECS
from grove.wild_battle import WildBattle
from grove.wild_cards import CARDS
from grove.wild_route import OPENINGS, WAVES
from tests.test_expedition import ED
from tests.test_grove_fixes import finish_draft, paint, ready_pygame


def start(path=None, seed=2):
    j = Journey(path, seed)
    j.start(4, draft=True, wild=True)
    finish_draft(Voyage(j))
    j.voyage["active"] = []
    return j


@pytest.mark.parametrize("cid", CARDS)
def test_all_cards_play_and_resolve(cid):
    ready_pygame()
    j = start()
    b = WildBattle(ED, j)
    b.energy = 20
    b.hero.ds["fae"] = 6
    foe = b.foes()[0]
    foe.hp = foe.max_hp = 300
    b.c._place(foe, next(p for p in b.c.grid.cells if b.free(p)
                         and max(abs(x-y) for x, y in zip(p, b.hero.cell)) == 2 and b.los(b.hero.cell, p)), 0)
    b.garden.summon_beast("wolf")
    finish(b.garden.plant({"plant": "thorn_seed"}, None))
    c = b.token(cid)
    b.hand = [c, b.token(UNIVERSAL), b.token("e_basic_defense")]
    assert CF.illustration(c.base["ill"], (65, 65))
    CF.face(c, width=172)
    finish(b.play(c, "main", b.targets(c, "main")[0]))
    assert c.uses
    if c.base["type"] == "power":
        assert b.active_power(cid)
    finish(b.end_turn())


def test_launch_is_opt_in_and_old_profiles_stay_random(tmp_path):
    j = Journey(tmp_path / "old.json", 7)
    GroveGame(j, ED).draft()
    baseline = set(j.catalogue())
    assert not baseline.intersection(CARDS)
    old = Journey(j.path)
    assert old.free_blocks == free_plan(j.seed)
    game = ElfGame(old, ED)
    game.draft()
    assert set(old.catalogue()) == baseline.union(CARDS)
    assert tuple(block.land for block in old.free_blocks) == LANDS
    assert old.free_blocks == Journey(j.path).free_blocks
    other = Journey(None, 7, "hunter")
    ElfGame(other, ED).draft()
    assert other.free_blocks == free_plan(7) and not set(other.catalogue()).intersection(CARDS)


def test_packs_and_album_roundtrip(tmp_path):
    j = Journey(tmp_path / "elf.json", 19)
    game = ElfGame(j, ED)
    game.draft()
    v = Voyage(j)
    v.choose_global(v.s["choices"][0])
    assert len({p["theme"] for p in v.s["packs"]}) == 3
    for i, pack in enumerate(v.s["packs"]):
        items = v.reveal(i)["items"]
        assert set(OPENINGS[pack["theme"]]) <= {a["cid"] for a in items}
        assert all(a["rank"] == j.run.defs[a["cid"]]["rarity"] for a in items)
        assert sum(a["rank"] >= 2 for a in items) >= 2
        assert len(Opening(game.scene, i).cards) == 5
    c = j.run.attach_card(M.Card("w_wild", j.run.defs))
    j.run.album.append(c)
    v.change(c, j.run.deck[0])
    for tier, (n, take, minimum) in enumerate(SPECS):
        v.give_pack(tier, "plain")
        items = v.reveal(-1)["items"]
        assert len(set(a["cid"] for a in items)) == n
        assert all(a["rank"] == j.run.defs[a["cid"]]["rarity"] for a in items)
        assert sum("beast" in M.card_tag_ids(j.run.defs[a["cid"]]) for a in items) >= n // 2
        assert all(r >= m for r, m in zip(sorted([a["rank"] for a in items], reverse=True), minimum))
    loaded = Journey(j.path)
    assert loaded.run.deck[0].cid == "w_wild"
    assert loaded.voyage["packs"] == j.voyage["packs"]


@pytest.mark.parametrize("stage", WAVES)
def test_survival_requires_explicit_exit_and_pays_once(stage):
    j = start()
    j.stage = stage
    b = WildBattle(ED, j)
    b.hero.hp = b.hero.max_hp = 5000
    b.escape()
    assert not b.result
    for u in list(b.foes()):
        b.hurt(u, 9999, b.hero)
    assert not b.result
    for turn in range(WAVES[stage]):
        assert not b.exit_open
        finish(b.end_turn())
        assert b.foes()
    assert b.exit_open
    for turn in range(3):
        finish(b.end_turn())
    assert any(f.ds["strength"] for f in b.foes())
    b.escape()
    assert b.result == "victory"
    j.complete_battle(b)
    assert j.voyage["income"] >= 50
    assert j.voyage["packs"][-1]["tier"] >= 3
    with pytest.raises(ValueError):
        j.complete_battle(b)


def test_boss_warning_and_grave_counterplay():
    seen = set()
    for seed in range(40):
        j = start(seed=seed)
        for stage in (4, 9):
            j.stage = stage
            b = WildBattle(ED, j)
            b.turn = 2
            b.warn_boss()
            boss, name, dmg = b.ritual
            seen.add(boss.eid)
            assert b.hero.cell in b.danger
            before = b.hero.hp
            finish(b.env_resolve())
            assert b.hero.hp < before and not b.danger
        if len(seen) == 6:
            break
    assert len(seen) == 6
    boss.hp = boss.max_hp // 2
    b.turn = 3
    b.warn_boss()
    assert b.hero.cell in b.danger
    b.c._place(b.hero, next(p for p in b.c.grid.cells if b.free(p) and p not in b.danger), 0)
    before = b.hero.hp
    finish(b.env_resolve())
    assert b.hero.hp == before
    j.stage = 5
    b = WildBattle(ED, j)
    spot = next(p for p in b.c.grid.cells if b.free(p))
    b.graves = {b.hero.cell: ("skeleton", 1), spot: ("skeleton", 1)}
    finish(b.env_resolve())
    assert not b.graves
    assert [u.cell for u in b.foes() if getattr(u, "risen", False)] == [spot]


def test_crypt_wave_graves_and_defeat():
    j = start()
    j.stage = 6
    b = WildBattle(ED, j)
    spot = next(p for p in b.c.grid.cells if b.free(p))
    from deck.boss_rules import spawn
    skeleton = spawn(b, b.edefs["skeleton"], spot, "skeleton")
    b.hurt(skeleton, 9999, b.hero)
    assert spot in b.graves
    b.turn += 1
    finish(b.env_resolve())
    risen = next(f for f in b.foes() if f.cell == spot)
    assert risen.hp == risen.max_hp // 2
    b.hurt(risen, 9999, b.hero)
    assert spot not in b.graves
    burned = spawn(b, b.edefs["skeleton"], spot, "skeleton")
    burned.ds["burn"] = 1
    b.hurt(burned, 9999, b.hero)
    assert not burned.alive and spot not in b.graves
    b.hurt(b.hero, 9999, b.foes()[0])
    assert b.result == "defeat" and not b.exit_open


def test_trials_and_book(tmp_path):
    ready_pygame()
    j = start(tmp_path / "hall.json")
    game = ElfGame(j, ED)
    assert isinstance(game.scene, ElfHome)
    game.scene.book()
    book = game.scene
    assert isinstance(book, CardBook)
    assert Counter(c.rarity for c in book.pool) == {0:3, 1:25, 2:52, 3:39, 4:27, 5:16}
    book.activate(5)
    paint(book)
    book.relayout(1280, 800)
    assert book.inspect_face(("face", 0))
    paint(book)
    game.open_trials(game.home)
    assert isinstance(game.scene, TrialHall)
    game.scene.key(pygame.K_UP)
    paint(game.scene)
    j.run.deck[0] = j.run.attach_card(M.Card("w_ward", j.run.defs))
    j.run.album.append(j.run.deck[0])
    for stage in (4, 9, 14):
        j.stage = stage
        j.capture_boss_chip()
    game.trials()
    hall = game.scene
    hall.activate("pin")
    hall.activate("rename")
    hall.handle(pygame.event.Event(pygame.TEXTINPUT, text="Моя стая"))
    hall.key(pygame.K_LEFT)
    hall.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    paint(hall, (1920, 880))
    hall.activate("start")
    assert game.scene.b.run.deck[0].cid == "w_ward"
    game.scene.b.result = "defeat"
    game.battle_over(game.scene.b)
    assert game.journey == j
    saved = Journey(j.path)
    assert saved.chips[-1]["title"] == "Моя стая" and saved.chips[-1]["pinned"]
    assert saved.chips[-1]["records"]["endless"]["attempts"] == 1


def test_deck_search_swap_and_pin(tmp_path):
    ready_pygame()
    j = start(tmp_path / "table.json")
    game = ElfGame(j, ED)
    game.table("deck")
    table = game.scene
    old = j.run.deck[0]
    new = j.run.attach_card(M.Card("w_wild", j.run.defs))
    j.run.album.append(new)
    table.do("query")
    table.handle(pygame.event.Event(pygame.TEXTINPUT, text=new.name.lower()[:7]))
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert new in table.grid_order() and old not in table.grid_order()
    table.v._mark(old, "eternal")
    table.do("transfer")
    table.move_cards(swap=(old, new))
    assert table.v.keys(new) == {"eternal"} and not j.slots(old)
    assert not table.undo_stack
    for stage in (4, 9, 14, 19, 24):
        j.stage = stage
        chip = j.capture_boss_chip()
        if stage < 10:
            chip["pinned"] = True
    assert [c["stage"] for c in j.chips] == [4, 9, 24]


def test_two_chapters_save_rewards_and_exit_control(tmp_path):
    ready_pygame()
    j = start(tmp_path / "route.json")
    for stage in range(10):
        assert j.stage == stage and j.chapter == LANDS[stage//5].id
        game = ElfGame(j, ED)
        b = WildBattle(ED, j)
        if stage in WAVES:
            b.hero.hp = 5000
            for _ in range(b.duration):
                finish(b.end_turn())
            screen = WildFight(game, b)
            if stage < 5:
                screen.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
            else:
                for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                    screen.handle(pygame.event.Event(event, pos=screen.exit_rect.center, button=1))
            assert b.result == "victory"
        else:
            b.result = "victory"
        game.battle_over(b)
        v = Voyage(j)
        if stage in (4, 9):
            assert len(v.s["choices"]) == 3 and v.s["packs"][-1]["tier"] == 3 + stage//5
            v.choose_global(v.s["choices"][0])
        while v.s["pending"]:
            v.take_seals(v.s["pending"][0]["keys"][:1])
        v.collect(0, [0])
        branches = j.branch_options()
        j.leave_camp(branches[-1] if branches else None)
        j = Journey(j.path)
    assert j.stage == 10 and len(j.voyage["vault"]) == 3
    assert [c["stage"] for c in j.chips] == [4, 9]
