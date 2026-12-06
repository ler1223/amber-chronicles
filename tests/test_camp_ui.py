import pygame

from deck.game import DescentGame
from deck.screens.camp import CampScreen
from deck.party_ui import PartySelect
from deck.ui import HeroSelect
from tests.test_expedition_ui import SCREEN


def test_camp_is_the_new_entry_and_subclasses_hero_select():
    g = DescentGame(seed=2)
    assert isinstance(g.scene, CampScreen)
    assert isinstance(g.scene, HeroSelect)
    g.draw(SCREEN)
    assert g.scene.mode == "camp"


def test_camp_hero_picker_selects_a_hero():
    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.mode = "hero"
    g.draw(SCREEN)
    rect, hid = next((r, h) for r, h in g.scene.hero_rects if h != g.scene.pick)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert g.scene.pick == hid
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.scene.mode == "camp"


def test_camp_goes_to_sequential_setup():
    from deck.screens.setup import RunSetupScreen
    from deck.ui import StarterDeckScreen

    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.go.center))
    assert isinstance(g.scene, RunSetupScreen)
    g.draw(SCREEN)
    g.scene.start()
    assert isinstance(g.scene, StarterDeckScreen)


def test_setup_back_preserves_camp_choices():
    g = DescentGame(seed=2)
    g.draw(SCREEN)
    camp = g.scene
    camp.max_milestone = 2
    g.profile["max_milestone"] = 2
    camp.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=camp.go.center))
    setup = g.scene
    setup.set_difficulty("normal")
    setup.cycle_milestone()
    setup.go_back()
    assert g.scene is camp
    assert camp.difficulty == "normal"
    assert camp.milestone == 2


def test_camp_opens_placeholder_sections():
    from deck.screens.placeholder import PlaceholderScreen

    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.chronicle_rect.center))
    assert isinstance(g.scene, PlaceholderScreen)


def test_camp_codex_opens_atlas_and_survives_update():
    from deck.atlas import CardAtlasScreen

    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.codex_rect.center))
    assert isinstance(g.scene, CardAtlasScreen)
    g.update(1 / 60)
    g.draw(SCREEN)
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.scene.mode == "camp"


def test_camp_f2_opens_atlas_and_updates():
    from deck.atlas import CardAtlasScreen

    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2))
    assert isinstance(g.scene, CardAtlasScreen)
    g.update(1 / 60)
    g.draw(SCREEN)
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.scene.mode == "camp"


def test_camp_party_button_keeps_old_entry():
    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.party_rect.center))
    assert isinstance(g.scene, PartySelect)
