"""Иконки печатей: файлы на месте и попадают на лицо карты."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from deck import card_seals  # noqa: E402
from deck import cardface as CF  # noqa: E402
from deck import model as M  # noqa: E402
from deck import seal_art  # noqa: E402

pygame.init()
pygame.display.set_mode((1280, 800))


def test_every_seal_has_an_icon():
    assert len(card_seals.SEALS) == 15
    for sid in card_seals.SEALS:
        assert seal_art.path(sid).exists(), sid
        icon = seal_art.icon(sid, 64)
        assert icon is not None and icon.get_size() == (64, 64)


def test_seal_tilt_is_stable_and_bounded():
    angle = seal_art.tilt("echo", 7, "p_bolt")
    assert seal_art.tilt("echo", 7, "p_bolt") == angle
    assert -30 <= angle <= 30
    assert any(seal_art.tilt("echo", uid, "p_bolt") != angle for uid in range(8, 24))


def test_rotated_badge_keeps_icon():
    badge = seal_art.badge("echo", 104, 27)
    assert badge is not None
    assert badge.get_width() >= 104 and badge.get_height() >= 104


def test_seal_reward_draws_icons():
    from types import SimpleNamespace
    from deck.screens.rewards import ChoiceScreen
    options = [(f"{card_seals.label(s)}\n{card_seals.text(s)}", None, s)
               for s in ("echo", "brand", "tide")]
    screen = ChoiceScreen(SimpleNamespace(), "Печать", "", options, lambda _v: None)
    surf = pygame.Surface((1280, 800))
    screen.draw(surf)
    assert len(screen.rects) == 3


def test_card_face_shows_seal_without_changing_data():
    data = M.load()["cards"]
    card = M.Card("p_bolt", {"p_bolt": data["cards"]["p_bolt"]}, picks=[0], seal="echo")
    with_seal = CF.face(card, width=256)
    card.seal = None
    card._d = None
    plain = CF.face(card, width=256)
    assert pygame.image.tobytes(with_seal, "RGBA") != pygame.image.tobytes(plain, "RGBA")
