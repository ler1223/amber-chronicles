"""Экран победы после боя Рощи и статистика боя."""
import pygame

from deck import cardface as CF, gfx as G
from deck.battle import finish
from ui import theme as T
from grove.camp import Camp
from grove.panels import DeckJournal
from grove.run import Journey
from grove.screens import GroveGame
from grove.victory import VictoryScreen
from tests.test_expedition import ED
from tests.test_grove_expansion import add, battle


def paint(scene, size=(1280, 800)):
    pygame.font.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((16, 16))
    canvas = G.Canvas(pygame.Surface(size))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        scene.draw(canvas)
    return canvas.native


def key(scene, code):
    scene.handle(pygame.event.Event(pygame.KEYDOWN, key=code))


def test_battle_stats_track_damage_shield_heal_kills_and_cards():
    _, b = battle()
    b.garden = None
    b.hand = []
    hero = b.hero
    hero.hp = hero.max_hp = 100
    for foe in b.foes():
        foe.hp = foe.max_hp = 400
        foe.shield = 0
    start = dict(b.battle_stats)
    target = b.foes()[0]

    total_hp = sum(f.hp for f in b.foes())
    b.hurt(target, 40, hero, "spell")
    after_hp = sum(max(0, f.hp) for f in b.foes())
    assert b.battle_stats["damage"] - start["damage"] == total_hp - after_hp > 0

    hero.shield = 15
    hp_before = hero.hp
    b.hurt(hero, 25, target, "spell")
    assert b.battle_stats["blocked"] - start["blocked"] == 15
    assert b.battle_stats["taken"] - start["taken"] == hp_before - hero.hp > 0

    hero.hp = 20
    healed = b.heal_hero(10)
    assert healed > 0 and b.battle_stats["healed"] - start["healed"] == healed

    card = add(b, "e_basic_defense")
    b.hand = [card]
    b.energy = 20
    before_played = b.battle_stats["played"]
    finish(b.play(card, "main", b.targets(card, "main")[0]))
    assert b.battle_stats["played"] == before_played + 1

    victim = b.foes()[0]
    victim.hp = 1
    victim.shield = 0
    before_kills = b.battle_stats["kills"]
    b.hurt(victim, 999, hero, "spell")
    assert b.battle_stats["kills"] == before_kills + 1


def test_victory_screen_shows_stats_and_continues_to_camp(tmp_path):
    path = tmp_path / "victory.json"
    j = Journey(path, seed=11)
    j.start(1, 1)
    game = GroveGame(j, ED, "oak")
    game.resume()
    b = game.scene.b
    b.hero.hp = 41
    b.turn = 5
    b.battle_stats.update(damage=57, taken=12, blocked=9, healed=4, played=8, kills=2)
    b.result = "victory"
    game.battle_over(b)

    assert isinstance(game.scene, VictoryScreen)
    s = game.scene.summary
    assert (s.turns, s.damage, s.taken, s.blocked, s.healed, s.played, s.kills) == (
        5, 57, 12, 9, 4, 8, 2)
    assert (s.hp, s.max_hp) == (41, 62)
    assert not s.final and s.kind == "battle" and s.level == 1 and s.stage == 0
    assert j.phase == "reward"
    loaded = Journey(path)
    assert loaded.phase == "reward" and tuple(loaded.camp_heal) == (41, 51)

    for size in ((960, 600), (3440, 1440), (3140, 1440), (1280, 800)):
        paint(game.scene, size)
    assert pygame.Rect(0, 0, 1280, 800).contains(game.scene.panel)
    assert pygame.Rect(0, 0, 1280, 800).contains(game.scene.CONTINUE)

    for event, pos in ((pygame.MOUSEBUTTONDOWN, (10, 10)),
                       (pygame.MOUSEBUTTONUP, (10, 10))):
        game.scene.handle(pygame.event.Event(event, pos=pos, button=1))
    assert isinstance(game.scene, VictoryScreen)

    center = game.scene.CONTINUE.center
    for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.scene.handle(pygame.event.Event(event, pos=center, button=1))
    assert isinstance(game.scene, Camp)


def test_final_boss_victory_goes_to_results(tmp_path):
    j = Journey(tmp_path / "final.json", seed=11)
    j.start(1, 1)
    j.stage = len(j.sortie.route) - 1
    j.phase = "battle"
    j.save()
    game = GroveGame(j, ED, "oak")
    game.resume()
    b = game.scene.b
    b.hero.hp = b.hero.max_hp
    b.turn = 9
    b.battle_stats.update(damage=140, kills=1)
    b.result = "victory"
    game.battle_over(b)

    assert isinstance(game.scene, VictoryScreen) and game.scene.summary.final
    assert game.scene.summary.kind == "boss"
    assert j.phase == "won"
    paint(game.scene)
    paint(game.scene, (3440, 1440))
    key(game.scene, pygame.K_SPACE)
    assert isinstance(game.scene, DeckJournal)
    assert game.scene.title == "Страж повержен"
