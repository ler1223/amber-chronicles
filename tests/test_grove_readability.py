"""Читаемость боя: HP на земле, активные плашки только по наведению/выбору, фейд и силуэты."""
import pygame

from deck import elf_ui as ELF
from deck import gfx as G
from deck.game import DescentGame
from deck.ui import BattleScreen
from sim.combat import ENEMY
from test_deck import hero_battle, put
from tests.test_expedition import ED
from tests.test_grove_fixes import paint, ready_pygame


def _screen():
    battle, run = hero_battle("elf")
    game = DescentGame(seed=1, gd=ED)
    game.run = run
    return battle, BattleScreen(game, battle)


def _paint(scene, n=4):
    img = None
    for _ in range(n):
        img = paint(scene)
    return img


def _clear_foes(battle):
    for u in list(battle.c.units):
        if u is not battle.hero and not u.obj:
            battle.c.units.remove(u)


def _spawn_enemy(battle, eid, cell):
    d = battle.edefs[eid]
    proto = dict(ED.enemies[d["sprite"]])
    u = battle.c._spawn(ENEMY, d["sprite"], proto, cell)
    battle._setup(u, d, eid=eid)
    put(battle, u, cell)
    return u


def test_ground_hud_is_drawn_before_units_and_plates_are_active_only():
    battle, screen = _screen()
    ready_pygame()
    order = []
    original_ground = screen.draw_ground_hud
    original_unit = screen.view._draw_unit

    def ground(surf):
        order.append("ground")
        return original_ground(surf)

    def unit(surf, u, selected, scene):
        order.append(("unit", u.id))
        return original_unit(surf, u, selected, scene)

    screen.draw_ground_hud = ground
    screen.view._draw_unit = unit
    _paint(screen)
    assert order and order[0] == "ground"
    assert any(step != "ground" and step[0] == "unit" for step in order[1:])
    foe = battle.foes()[0]
    assert battle.hero in screen.active_units()
    assert foe not in screen.active_units()

    surface = pygame.Surface((1280, 800))
    calls = []
    screen.hp_bar = lambda *args, **kwargs: calls.append((args, kwargs))
    screen._active_units = set()
    screen.draw_unit_hud(surface, foe)
    assert calls == []
    screen._active_units = {foe}
    screen.draw_unit_hud(surface, foe)
    assert len(calls) == 1
    screen._active_units = None


def test_plant_growth_panel_only_on_hover(monkeypatch):
    battle, screen = _screen()
    ready_pygame()
    cell = next(p for p in battle.c.grid.cells if battle.free(p))
    plant = battle.garden.spawn_plant("moon_flower", cell, 2)
    calls = []
    monkeypatch.setattr(ELF, "draw_plant", lambda *args: calls.append(args[-1]))
    screen.mouse = (0, 0)
    _paint(screen)
    assert calls == []
    rect = next((r for r, u in screen.view.sprite_rects if u is plant), None)
    assert rect is not None
    screen.mouse = rect.center
    _paint(screen, 2)
    assert calls
    assert plant in screen.active_units()


def test_hidden_ally_gets_silhouette_and_hovered_boss_peeks_through():
    battle, screen = _screen()
    ready_pygame()
    _clear_foes(battle)
    put(battle, battle.hero, (2, 3))
    boss = _spawn_enemy(battle, "frost_giant", (6, 3))
    put(battle, battle.hero, (2, 3))
    owl = battle.garden.summon_beast("owl")
    assert owl is not None
    put(battle, owl, (6, 2))
    screen.mouse = (0, 0)
    _paint(screen)
    hidden = {u.id for u, active in screen.view._sil_plan if not active}
    assert owl.id in hidden
    assert screen.view.world_overlays, "скрытый союзник должен получить силуэт поверх босса"
    # наводим на босса: он становится полупрозрачным (peek), а союзник остаётся видимым
    boss_rect = next((r for r, u in screen.view.sprite_rects if u is boss), None)
    assert boss_rect is not None
    screen.mouse = boss_rect.center
    _paint(screen, 2)
    assert boss.id in screen.view._fade_ids
    assert boss in screen.active_units()
    assert owl.id in {u.id for u, _active in screen.view._sil_plan}
    # плашка босса появилась (активна), сам босс приглушён, но силуэт союзника поверх остался
    assert any(u is owl for u, active in screen.view._sil_plan if not active)
