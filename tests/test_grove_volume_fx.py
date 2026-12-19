import pygame
import pytest

from grove.screens import GroveFightScreen, GroveGame
from tests.test_expedition import ED
from tests.test_grove_fixes import paint, ready_pygame
from tests.test_grove_merc_hunter import held, make_battle


def fight(j, b):
    ready_pygame()
    game = GroveGame(j, ED, "oak")
    game.sync_ground = True
    screen = game.scene = GroveFightScreen(game, b)
    paint(screen)
    return screen


def toggle(screen):
    screen.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F3))


def test_toggle_in_flight_preserves_action_and_persists_between_fights():
    j, b = make_battle("hunter", ["gh_shot"], focus=True)
    screen = fight(j, b)
    card = held(b, "gh_shot")
    target = b.targets(card, "main")[0]
    screen.fire(card, "main", target)
    screen.update(.04)
    before = screen.job, screen.wait, target.hp, b.energy, j.run.rng.getstate()
    assert not screen.game.volume_enabled and screen.arrows
    toggle(screen)
    assert screen.game.volume_enabled
    paint(screen, (1920, 900))
    for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        screen.handle(pygame.event.Event(event, pos=screen.fx_rect.center, button=1))
    assert not screen.game.volume_enabled
    assert before == (screen.job, screen.wait, target.hp, b.energy, j.run.rng.getstate())
    toggle(screen)
    for _ in range(60):
        screen.update(.025)
    assert target.hp == 90
    assert not screen.volume_fx.effects
    assert GroveFightScreen(screen.game, b).game.volume_enabled


@pytest.mark.parametrize("hero,cid,expected", [
    ("merc", "gm_strike", {"slash", "burst", "debris"}),
    ("merc", "gm_guard", {"dome"}),
    ("hunter", "gh_snipe", {"beam", "burst"}),
    ("hunter", "gh_trap", {"spiral"}),
    ("pyro", "gp_wind", {"meteor", "spiral", "burst", "debris"}),
])
def test_live_effects(hero, cid, expected):
    if hero == "pyro":
        from tests.test_grove_pyromancer import fight as pyro_fight
        b = pyro_fight("wind", "coal", heat=12)
        j = b.journey
    else:
        j, b = make_battle(hero, [cid])
    screen = fight(j, b)
    toggle(screen)
    card = held(b, cid)
    screen.fire(card, "main", (2, 3) if hero == "pyro" else b.targets(card, "main")[0])
    seen = set()
    for _ in range(85):
        screen.update(.025)
        active = {draw.__name__ for start, duration, draw, args in screen.volume_fx.effects
                  if start <= screen.view.clock < start + duration}
        if active - seen:
            paint(screen)
            seen.update(active)
    assert expected <= seen
    if hero == "pyro":
        assert "slash" not in seen
    assert not screen.volume_fx.effects
