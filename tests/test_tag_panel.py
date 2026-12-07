"""Shift в просмотре карты: слева виден полный список тегов, включая скрытые."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

import deck.model as M  # noqa: E402
import deck.ui as U  # noqa: E402
from deck.screens import rendering as R  # noqa: E402
from ui import theme as T  # noqa: E402


def test_inspector_shows_seal_panel():
    data = M.load()["cards"]
    card = M.Card("p_bolt", {"p_bolt": data["cards"]["p_bolt"]}, seal="echo")
    panels = U.Inspector(card).panels()
    titles = [title for title, _, _ in panels]
    assert any("Эхо" in title for title in titles)


def test_shift_panel_lists_hidden_tags(monkeypatch):
    pygame.init()
    pygame.display.set_mode((T.SCREEN_W, T.SCREEN_H))
    data = M.load()["cards"]
    card = M.Card("p_bolt", {"p_bolt": data["cards"]["p_bolt"]})
    options = [o["label"] for o in data["cards"]["p_bolt"]["growth"][0]["options"]]
    card.pick(options.index("Последний уголь"))
    assert "Изгнание" in card.tags

    monkeypatch.setattr(R, "shift_held", lambda: True)
    surf = pygame.Surface((T.SCREEN_W, T.SCREEN_H))
    surf.fill((0, 0, 0))
    U.Inspector(card, pinned=True).draw_tags(surf, pygame.Rect(320, 28, 360, 540))
    assert surf.get_at((20, 52))[:3] != (0, 0, 0)
