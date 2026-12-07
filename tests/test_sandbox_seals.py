"""Полигон: отладочный экран печатей."""
import os
import sys
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from deck import card_seals  # noqa: E402
from deck import model as M  # noqa: E402
from deck.sandbox import SandboxScreen, build_battle  # noqa: E402
from deck.sandbox_seals import SandboxSealScreen  # noqa: E402
from test_expedition import ED  # noqa: E402

DATA = M.load()


class FakeGame:
    data = DATA
    gd = ED
    seed = 3
    atlas_thumbs = {}

    def __init__(self):
        self.scene = None


def make_screen():
    pygame.init()
    pygame.display.set_mode((1280, 800))
    game = FakeGame()
    parent = SandboxScreen(game)
    game.scene = parent
    screen = SandboxSealScreen(parent)
    return game, parent, screen


def click(screen, pos):
    screen.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": 1}))


def draw(screen):
    surf = pygame.Surface((1280, 800))
    screen.draw(surf)
    return surf


def test_screen_lists_unique_deck_cards_and_all_seals():
    _, parent, screen = make_screen()
    cids = [c.cid for c in screen.deck_cards()]
    assert len(cids) == len(set(cids))
    assert set(cids) == set(parent.deck)
    assert len(screen.seal_ids) == 15
    assert set(screen.seal_ids) == set(card_seals.SEALS)


def test_draw_1280_shows_cards_and_all_seals():
    _, _, screen = make_screen()
    draw(screen)
    assert screen.card_rects
    assert len(screen.seal_rects) == 15
    assert {sid for _, sid in screen.seal_rects} == set(card_seals.SEALS)
    assert all(0 <= r.x and r.right <= 1280 and 0 <= r.y and r.bottom <= 800
               for r, _ in screen.seal_rects)


def test_select_seal_then_click_card_installs_it_without_insight():
    _, parent, screen = make_screen()
    parent.deck = ["strike", "defend"]
    draw(screen)

    seal_rect = next(r for r, sid in screen.seal_rects if sid == "burn3")
    click(screen, seal_rect.center)
    assert screen.sel_seal == "burn3"

    card = next(c for c in screen.deck_cards() if c.cid == "strike")
    assert card.tier == 0 and card.seal is None
    assert not card_seals.compatible(card, "burn3")      # без прозрения правила запрещают
    assert screen.compatible(card, "burn3")              # полигон игнорирует этот гейт

    card_rect = next(r for r, c in screen.card_rects if c.cid == "strike")
    click(screen, card_rect.center)
    assert card.seal == "burn3"
    assert card._d is None
    assert {"op": "burn", "n": 3} in card.d["main"]["do"]


def test_remove_seal_from_selected_card():
    _, parent, screen = make_screen()
    parent.deck = ["strike"]
    card = screen.deck_cards()[0]
    screen.set_seal(card, "burn3")
    draw(screen)
    clear = next(r for r, action in screen.buttons if action == "clear")
    click(screen, clear.center)
    assert card.seal is None
    assert card._d is None
    assert {"op": "burn", "n": 3} not in card.d["main"]["do"]


def test_compatibility_ignores_installed_seal():
    _, parent, screen = make_screen()
    parent.deck = ["defend"]
    card = screen.deck_cards()[0]
    assert not screen.compatible(card, "burn3")
    screen.set_seal(card, "burn3")
    assert card.seal == "burn3"
    assert not screen.compatible(card, "burn3")           # печать не делает карту совместимой сама с собой
    assert screen.compatible(card, "draw")


def test_escape_returns_to_parent_and_keeps_deck():
    game, parent, screen = make_screen()
    before = list(parent.deck)
    screen.handle(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    assert game.scene is parent
    assert parent.deck == before
    assert all(isinstance(cid, str) for cid in parent.deck)


def test_sandbox_button_opens_seal_screen():
    game, parent, _ = make_screen()
    draw(parent)
    rect = next(r for r, action, _ in parent.buttons if action == "seals")
    parent.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": rect.center, "button": 1}))
    assert isinstance(game.scene, SandboxSealScreen)
    assert game.scene.parent is parent


def test_seal_reaches_sandbox_battle_deck():
    game, parent, screen = make_screen()
    parent.deck = ["strike", "defend"]
    card = next(c for c in screen.deck_cards() if c.cid == "strike")
    screen.set_seal(card, "burn3")
    run, _, err = build_battle(game, parent)
    assert err is None
    sealed = [c for c in run.deck if c.cid == "strike"]
    assert sealed and all(c.seal == "burn3" for c in sealed)
    assert all(c.seal is None for c in run.deck if c.cid != "strike")
