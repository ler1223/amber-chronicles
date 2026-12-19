"""Эксперимент с подземельями. Запуск, обзор, контакт, награды и камера."""
import math

import numpy as np
import pygame as pg
import pytest

from deck import model as M
from deck.battle import finish
from grove.dungeon import DungeonBattle, SIGHT, generate
from grove.dungeon_foes import (GLADE_ENEMIES, GLADE_GUARDIAN, GLADE_POOL,
                                RUINS_ENEMIES, RUINS_GUARDIAN, RUINS_POOL)
from grove.dungeon_screen import DungeonGame
from grove.run import Journey
from grove.voyage import Voyage
from sim.grid import cheb
from tests.test_expedition import ED
from tests.test_grove_fixes import finish_draft, paint, ready_pygame
from ui import pixsim
from ui import projection as P


def battle(seed=5, hero="pyro", stage=0):
    j = Journey(None, seed, hero)
    j.start(4, draft=True)
    j.stage = stage
    return DungeonBattle(ED, j)


def clear_visible(b):
    for _ in range(10):
        if not b.foes():
            return
        for foe in list(b.foes()):
            b.die(foe)
    assert not b.foes()


def enter(b, cell):
    b.c._place(b.hero, cell, 0)
    b._enter(b.hero, cell)


@pytest.mark.parametrize("hero", ["elf", "pyro"])
def test_layout_reproducible_connected_and_local(hero):
    shapes = set()
    j = Journey(None, 5, hero)
    j.start(4, draft=True)
    for stage in range(25):
        j.stage = stage
        b = DungeonBattle(ED, j)
        f = b.floor
        shapes.add(tuple(f.rows))
        assert generate(j, j.fight()) == f
        assert len(b.foes()) in (3, 4)
        assert 7 <= len(f.enemies) <= 10
        assert b.guardian not in b.foes()
        assert len(f.doors) == len(f.chests) == 2
        assert len(set(q for _, q in f.enemies)) == len(f.enemies)
        grid = b.c.grid
        todo, reached = [f.start], {f.start}
        while todo:
            for cell, _ in grid.neighbors(todo.pop()):
                if cell not in reached:
                    todo.append(cell)
                    reached.add(cell)
        assert reached == {p for p in grid.cells if grid.passable(p)}
        assert {f.exit, f.guard, *f.doors, *f.chests} <= reached
        assert max(cheb(f.start, p) for p in b.visible) <= SIGHT
        assert next(e for e in ED.encounters if e["id"] == b.fight["map"])["map"] != f.rows
    assert len(shapes) > 20


def test_free_walk_stops_at_contact_and_does_not_count_as_card_steps():
    b = battle()
    before = b.hero.cell, b.walked, b.played, b.turn, b.hero.ds["heat"]
    door = min(b.floor.doors)
    assert not b.explore_paths()
    finish(b.explore(door))
    assert b.hero.cell == before[0]
    clear_visible(b)
    assert not b.result and door in b.explore_paths()
    memory = set(b.seen)
    finish(b.explore(door))
    assert b.hero.cell == door and door not in b.floor.doors
    assert b.foes() and all(u.intent for u in b.foes())
    assert not b.explore_paths()
    assert memory < b.seen and b.seen - b.visible
    assert (b.walked, b.played, b.turn, b.hero.ds["heat"]) == before[1:]


def test_hidden_foes_are_asleep_and_immune_to_field_spell():
    b = battle()
    enemy = b.guardian
    state = enemy.cell, enemy.hp
    assert enemy.intent is None
    spell = M.Card("gp_sun", b.run.defs)
    spell.heat_payment = True
    b.hero.ds["heat"] = 12
    b.receive_card(spell)
    finish(b.play(spell, "main", b.hero))
    finish(b.end_turn())
    assert (enemy.cell, enemy.hp) == state and enemy.intent is None
    assert not b.result
    area = M.Card("gp_eruption", b.run.defs)
    area.heat_payment = True
    b.hero.ds["heat"] = 12
    assert set(b.targets(area, "main")) <= b.visible - b.floor.doors


def test_guard_and_exit_order_optional_branch_and_both_chests():
    b = battle()
    gold = b.run.gold
    heal, = [p for p, k in b.floor.chests.items() if k == "heal"]
    stash, = [p for p, k in b.floor.chests.items() if k == "gold"]
    b.hero.hp -= 20
    hp = b.hero.hp
    enter(b, heal)
    assert b.hero.hp == hp + 12
    enter(b, stash)
    enter(b, stash)
    assert not b.floor.chests and b.loot == 30
    enter(b, b.floor.exit)
    assert b.guard_awake and not b.result
    enter(b, b.floor.start)
    b.die(b.guardian)
    assert b.exit_open and not b.result
    enter(b, b.floor.exit)
    assert b.result == "victory" and any(u.alive and u is not b.hero for u in b.c.units)
    b.finish_into_run()
    assert b.run.gold == gold + 30


def test_boss_rules_activate_on_discovery():
    b = battle(stage=4)
    assert not b.guard_awake
    enter(b, next(p for p, _ in b.c.grid.neighbors(b.guardian.cell) if b.free(p)))
    assert b.guard_awake and b.guardian.intent
    if b.guardian.eid == "kvaks":
        assert b.guardian.heart.alive


def test_glade_biome_roles_tactics_and_no_resists():
    b = battle()
    assert b.floor.biome == "glade"
    assert b.guardian.eid == GLADE_GUARDIAN
    assert not any("resist" in spec for spec in GLADE_ENEMIES.values())
    visible = b.foes()
    assert 3 <= len(visible) <= 4 and all(u.eid in GLADE_POOL for u in visible)
    # на входе в первую поляну встречаются все четыре роли
    assert {GLADE_ENEMIES[u.eid]["role_name"] for u in visible} == {"Громила", "Скирмишер", "Поддержка", "Артиллерия"}
    by = {u.eid: u for u in visible}
    assert by["glade_boar"].intent["kind"] == "charge" and by["glade_boar"].intent["name"] == "Таран клыками"
    assert by["glade_beetle"].intent["kind"] == "charge" and by["glade_beetle"].intent["name"] == "Огненный наскок"
    assert by["glade_archer"].intent["kind"] == "zone" and by["glade_archer"].intent["name"] == "Пристрельный выстрел"
    assert by["glade_shaman"].intent["name"] == "Брызги трясины" and by["glade_shaman"].edef["smart"] == "shaman"
    # после первых двух биомов сохраняется прежняя каменная стилистика
    j = Journey(None, 5, "pyro")
    j.start(4, draft=True)
    j.stage = 10
    assert DungeonBattle(ED, j).floor.biome == "stone"


def test_glade_guardian_wakes_with_roots_intent():
    b = battle(stage=4)
    assert b.floor.biome == "glade" and b.guardian.eid == GLADE_GUARDIAN
    spot = next(p for p in b.c.grid.in_radius(b.guardian.cell, 2) if b.free(p) and p != b.hero.cell)
    enter(b, spot)
    assert b.guard_awake and b.guardian.cell in b.visible
    assert b.guardian.intent["kind"] == "zone" and b.guardian.intent["name"] == "Корни-путы"


def test_ruins_biome_roles_tactics_and_guardian():
    b = battle(stage=5)
    assert b.floor.biome == "ruins" and b.guardian.eid == RUINS_GUARDIAN
    assert not any("resist" in spec for spec in RUINS_ENEMIES.values())
    visible = b.foes()
    assert 3 <= len(visible) <= 4 and all(u.eid in RUINS_POOL for u in visible)
    assert {RUINS_ENEMIES[u.eid]["role_name"] for u in visible} == {"Контролёр", "Амбашер", "Громила", "Артиллерия"}
    by = {u.eid: u for u in visible}
    assert by["ruins_banshee"].intent["kind"] == "zone" and by["ruins_banshee"].intent["shape"] == "cross"
    assert by["ruins_archer"].intent["kind"] == "zone" and by["ruins_archer"].intent["shape"] == "beam"
    assert by["ruins_golem"].intent["kind"] == "charge"
    assert by["ruins_ghoul"].edef.get("steal") is True
    # страж руин просыпается с «Обвалом плит»
    b9 = battle(stage=9)
    assert b9.floor.biome == "ruins" and b9.guardian.eid == RUINS_GUARDIAN
    spot = next(p for p in b9.c.grid.in_radius(b9.guardian.cell, 2) if b9.free(p) and p != b9.hero.cell)
    enter(b9, spot)
    assert b9.guard_awake and b9.guardian.intent["name"] == "Обвал плит"
    j = Journey(None, 5, "pyro")
    j.start(4, draft=True)
    j.stage = 10
    assert DungeonBattle(ED, j).floor.biome == "stone"


def test_cards_and_end_turn_are_locked_during_exploration():
    b = battle()
    clear_visible(b)
    assert b.exploring and not b.foes()
    card = b.hand[0]
    state = (list(b.hand), b.turn, b.energy, b.hero.hp, b.hero.cell, b.walked, b.played)
    finish(b.play(card, "main", b.hero))
    finish(b.end_turn())
    assert (list(b.hand), b.turn, b.energy, b.hero.hp, b.hero.cell, b.walked, b.played) == state


def test_screen_locks_hand_during_exploration(tmp_path):
    ready_pygame()
    game = DungeonGame(Journey(tmp_path / "dungeon_explore.json", 5), ED, "oak")
    game.heroes()
    game.choose_hero("pyro")
    j = game.journey
    finish_draft(Voyage(j))
    game.battle()
    scene, b = game.scene, game.scene.b
    paint(scene)
    clear_visible(b)
    for _ in range(25):
        scene.update(.05)
    assert b.exploring
    card = b.hand[0]
    scene.select(card, "main")
    assert scene.sel is None and scene.toast and "Вне боя" in scene.toast[0]
    hand, turn = list(b.hand), b.turn
    scene.end_turn()
    assert b.turn == turn and list(b.hand) == hand
    assert scene.toast and "Разведка" in scene.toast[0]
    surf = paint(scene)
    assert surf.get_size() == (1280, 800)


def test_camera_round_trip_and_restoration():
    normal = P.project(3.5, 6.5)
    with P.diamond_view(510, -70, 76):
        for x, y, z in ((1.2, 4.5, 0), (12, 9.5, 1.25)):
            assert P.unproject(*P.project(x, y, z)[:2], z) == pytest.approx((x, y))
    assert P.project(3.5, 6.5) == normal


@pytest.mark.parametrize("angle", [0.0, math.radians(30), math.pi / 2, math.radians(135), math.pi])
def test_rotated_camera_round_trip_and_pixel_projection(angle):
    with P.diamond_view(510, -70, 76, angle):
        for x, y, z in ((1.2, 4.5, 0), (12, 9.5, 1.25), (10.5, 9.0, .3)):
            assert P.unproject(*P.project(x, y, z)[:2], z) == pytest.approx((x, y))
        assert P.ground_ys() == 0.5
        sx, sy, k = P.project(7.25, 6.5, .4)
        mx, my, mk = pixsim.project_many(np.array([7.25]), np.array([6.5]), np.array([.4]))
        assert (float(mx[0]), float(my[0]), float(mk[0])) == pytest.approx((sx, sy, k))
    assert P.diamond_state() is None


def test_camera_rotation_keys_and_pointer(tmp_path):
    ready_pygame()
    game = DungeonGame(Journey(tmp_path / "dungeon_rot.json", 5), ED, "oak")
    game.heroes()
    game.choose_hero("pyro")
    j = game.journey
    finish_draft(Voyage(j))
    game.battle()
    scene, b = game.scene, game.scene.b
    for _ in range(4):
        scene.update(.05)
    paint(scene)
    scene.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_e, unicode="e"))
    assert scene.turn == 1
    for _ in range(40):
        scene.update(.05)
    assert scene.yaw == pytest.approx(math.pi / 2)
    with scene.camera():
        hero = b.hero
        assert scene.cell_at(P.cell_screen(hero.cell)) == hero.cell
        for p in list(b.seen)[:8]:
            x, y = P.cell_screen(p)
            assert P.screen_to_cell(x, y, b.c.grid.w, b.c.grid.h) == p or not b.c.grid.passable(p)
    paint(scene, (1600, 900))
    scene.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_q, unicode="q"))
    assert scene.turn == 0
    for _ in range(40):
        scene.update(.05)
    assert scene.yaw == pytest.approx(0.0, abs=1e-3)


def test_screen_click_zoom_pan_and_reward_save(tmp_path):
    ready_pygame()
    path = tmp_path / "dungeon.json"
    game = DungeonGame(Journey(path, 5), ED, "oak")
    game.heroes()
    game.choose_hero("pyro")
    j = game.journey
    finish_draft(Voyage(j))
    game.battle()
    scene, b = game.scene, game.scene.b
    paint(scene)
    assert all(unit.cell in b.visible for _, unit in scene.view.sprite_rects)
    scene.handle(pg.event.Event(pg.MOUSEWHEEL, y=1))
    scene.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=2, pos=(400, 200)))
    scene.handle(pg.event.Event(pg.MOUSEMOTION, pos=(430, 210), rel=(30, 10), buttons=(0, 1, 0)))
    scene.handle(pg.event.Event(pg.MOUSEBUTTONUP, button=2, pos=(430, 210)))
    assert scene.width == 100 and scene.offset == (30, 10)
    clear_visible(b)
    for _ in range(30):
        scene.update(.05)
    door = min(b.floor.doors)
    with scene.camera():
        x, y = P.cell_screen(door)
    pos = round(x), round(y-scene.width*40/96)
    assert scene.cell_at(pos) == door
    for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
        scene.handle(pg.event.Event(kind, button=1, pos=pos))
    for _ in range(80):
        scene.update(.05)
    assert b.hero.cell == door and scene.offset == (0, 0)
    paint(scene, (1600, 900))
    b.die(b.guardian)
    enter(b, b.floor.exit)
    j.complete_battle(b)
    saved = Journey(j.path, hero="pyro")
    assert saved.phase == "reward" and saved.voyage["packs"]
    assert saved.path.name == "dungeon_pyro.json"
