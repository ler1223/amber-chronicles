import pygame

from deck import gfx, model, skin
from deck.battle import Battle
from deck.game import DescentGame
from deck.hero_resources import _ORB_CACHE, liquid_orb
from deck.ui import BattleScreen


def test_energy_orb_wave_keeps_animating():
    pygame.init()
    pygame.display.set_mode((400, 400))
    canvas = gfx.Canvas(pygame.Surface((600, 600)))
    canvas.set_layout(600, 600)
    sk = skin.use("hunter")
    _ORB_CACHE.clear()
    liquid_orb(canvas, sk, (100, 100), 1, 3, .33, 0.0)
    first = pygame.image.tobytes(canvas.native, "RGBA")
    liquid_orb(canvas, sk, (100, 100), 1, 3, .33, .2)
    second = pygame.image.tobytes(canvas.native, "RGBA")
    assert first != second


def test_forge_arena_has_no_swamp_bushes_in_the_foreground():
    pygame.init()
    pygame.display.set_mode((1280, 800))
    game = DescentGame(seed=1)
    run = model.Run(game.data, seed=1, hero="merc", difficulty="easy", route=["forge"])
    boss = next(n for n in run.floor.nodes.values() if n["type"] == "boss")
    battle = Battle(game.gd, run, boss["fight"], seed=1)
    screen = BattleScreen(game, battle)
    props = screen.view.painter.props(screen.combat)
    assert all(kind != "bush" for _gx, _gy, kind, *_rest in props)
