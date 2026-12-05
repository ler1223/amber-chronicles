"""OpenGL-слои «Спуска»: мир, фигурки и интерфейс рисуются раздельно; CPU-путь остаётся запасным."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from deck.game import DescentGame  # noqa: E402
from tests.test_expedition_ui import SCREEN  # noqa: E402  (нужен display для конвертации картинок)


def test_battle_splits_world_units_and_ui_layers():
    game = DescentGame(seed=4)
    game.start_run("merc", route=["swamp", "forge", "crypt"])
    game.enter_node(game.run.floor.available()[0])
    for _ in range(3):
        game.update(1 / 30)
    world = pygame.Surface((1280, 800))
    ui = pygame.Surface((1280, 800), pygame.SRCALPHA)
    units = pygame.Surface((1280, 800), pygame.SRCALPHA)
    game.draw_layers(world, ui, units)
    assert world.get_bounding_rect().w > 0          # земля и декор
    assert units.get_bounding_rect().w > 0          # герой и враги
    assert ui.get_bounding_rect().w > 0             # рука, панели, намерения
    assert game.vfx is not None


def test_gl_intro_fallback_draws_into_ui_canvas():
    game = DescentGame(seed=4)
    game.start_run("merc", route=["swamp", "forge", "crypt"])
    game.enter_node(game.run.floor.available()[0])
    game.scene.ground.surface = lambda *a, **k: None
    world = pygame.Surface((1280, 800))
    ui = pygame.Surface((1280, 800), pygame.SRCALPHA)
    game.draw_layers(world, ui)
    assert ui.get_bounding_rect().w > 0
