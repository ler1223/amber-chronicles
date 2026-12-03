import pygame
import pytest

from deck import cardface, gfx
from deck.game import DescentGame
from deck.ui import Inspector
from ui import settings, theme


@pytest.mark.parametrize("size", [(1280, 800), (1920, 800), (960, 600)])
def test_item_rows_and_skip_hitbox(size):
    pygame.init()
    pygame.display.set_mode((1280, 800))
    game = DescentGame(seed=4)
    game.start_run(difficulty="normal")
    game.offer_relics(3, "Сундук", game.to_map)
    screen = game.scene
    canvas = gfx.Canvas(pygame.Surface(size))
    with gfx.native(canvas):
        game.draw(canvas)
    assert len({rect.top for rect, _ in screen.rects}) == 1
    assert canvas.content().contains(canvas.rect(screen.skip_rect))
    assert all(rect.bottom < screen.skip_rect.top for rect, _ in screen.rects)
    screen.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=screen.skip_rect.center))
    assert game.scene is not screen


def test_camp_album_and_targetless_alt():
    game = DescentGame(seed=1)
    game.start_run(difficulty="normal")
    game.enter_again_camp()
    assert "rest" not in [value for _, _, value in game.scene.options]
    game.show_deck()
    assert set(game.scene.available()) == set(game.run.album)
    assert game.scene.preview_card in game.run.album
    card = game.run.deck[0]
    card.upgrade_alt({"target": "none", "do": [{"op": "block", "n": 2}]})
    assert any("Простое" in title for title, _, _ in Inspector(card).panels())


def test_symbol_fallback_has_visible_ink():
    pygame.font.init()
    for style in settings.DESCENT_FONTS:
        for bold in (False, True):
            font = cardface.font(16, bold, style=style)
            for char in "АяЁ−←→↑↓×·":
                assert font.render(char, True, theme.TEXT).get_bounding_rect(), (style, bold, char)


def test_album_scroll_drag_and_atlas_search():
    pygame.init()
    display = pygame.display.set_mode((1280, 800))
    game = DescentGame(seed=5)
    game.start_run(difficulty="normal")
    game.show_deck()
    album = game.scene
    game.draw(display)
    track, thumb, maximum = album.tracks["album"]
    album.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=thumb.center))
    album.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=track.bottomright))
    assert album.scroll_album == maximum and album.scroll_deck == 0
    album.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=track.bottomright))
    game.open_atlas()
    atlas = game.scene
    game.draw(display)
    atlas.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=atlas.search_rect.center))
    for char in "удар":
        atlas.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UNKNOWN, unicode=char))
    assert atlas.filtered()
    assert all("удар" in c.name.casefold() for c in atlas.filtered())


def test_full_bag_choice_and_tooltip_at_screen_edge():
    pygame.init()
    surf = pygame.display.set_mode((1280, 800))
    game = DescentGame(seed=7)
    game.start_run(difficulty="normal")
    game.run.relics = game.run.relic_offer(6, "chest")
    assert len(game.run.relics) == game.run.item_limit
    game.offer_relics(3, "Алтарь", game.to_map)
    game.scene.on_pick(game.scene.options[0][2])
    game.draw(surf)
    rects = [rect for rect, _ in game.scene.rects]
    assert len(rects) == 6 and all(surf.get_rect().contains(rect) for rect in rects)
    assert all(not rect.collidelistall(rects[:i]) for i, rect in enumerate(rects))
    assert all(rect.bottom < game.scene.skip_rect.top for rect in rects)
    anchor = pygame.Rect(1180, 165, 88, 88)
    box = theme.tooltip_box(anchor, (320, 108), surf.get_rect().inflate(-16, -16))
    assert surf.get_rect().contains(box) and not box.colliderect(anchor)
