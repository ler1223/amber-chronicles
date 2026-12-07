"""Альбом: клик по тегу на карте и быстрые клавиши фильтров."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from deck import model as M  # noqa: E402
from deck.game import DescentGame  # noqa: E402
from deck.ui import AlbumScreen  # noqa: E402
from tests.test_expedition_ui import SCREEN  # noqa: E402


def test_album_tag_click_filters_and_keyboard_resets():
    game = DescentGame(seed=3)
    game.start_run("merc", route=["swamp", "forge", "crypt"])
    run = game.run
    unique = next(cid for cid, d in run.defs.items() if d.get("unique") and not d.get("deck_unique"))
    card = M.Card(unique, run.defs)
    run.album.append(card)

    album = AlbumScreen(game, None)
    game.scene = album
    album.search = card.name
    album.draw(SCREEN)
    album.mouse = album.album_rects[0][0].center
    album.draw(SCREEN)
    tag_boxes = [(r, tag) for r, tag in album.preview_tag_rects if tag == "unique"]
    assert tag_boxes
    box, _ = tag_boxes[0]
    album.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=box.center))
    assert album.tag_filter == "unique"
    shown = album.available()
    assert shown and all("unique" in c.tag_ids for c in shown)

    album.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c))
    assert album.tag_filter is None and album.search == ""
    album.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_u))
    assert album.tag_filter == "unique"
    album.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SLASH))
    assert album.search_active


def test_unique_tag_is_searchable_by_its_visible_name():
    game = DescentGame(seed=3)
    game.start_run("merc", route=["swamp", "forge", "crypt"])
    run = game.run
    unique = next(cid for cid, d in run.defs.items() if d.get("unique") and not d.get("deck_unique"))
    run.album.append(M.Card(unique, run.defs))
    album = AlbumScreen(game, None)
    album.search = "единственная"
    assert unique in {c.cid for c in album.available()}
