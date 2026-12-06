"""Экран-заглушка нового входа: создание, отрисовка на 1280×800 и возврат назад."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from deck.screens import common  # noqa: E402
from deck.screens.placeholder import PlaceholderScreen  # noqa: E402
from ui import theme as T  # noqa: E402


pygame.init()
pygame.display.set_mode((1280, 800))
SURFACE = pygame.Surface((1280, 800))


class FakeGame:
    """Минимум, который нужен экрану: сцена и пауза."""

    def __init__(self):
        self.scene = None
        self.pauses = 0

    def open_pause(self):
        self.pauses += 1


def make_screen():
    calls = []
    game = FakeGame()
    screen = PlaceholderScreen(
        game,
        "Хроника",
        ["Летопись ещё пишется.", "Скоро здесь появятся записи о спусках."],
        back=lambda: calls.append("back"),
    )
    return game, screen, calls


def esc():
    return pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="\x1b", mod=0)


def test_placeholder_creates_and_draws_1280x800():
    game, screen, calls = make_screen()
    assert screen.title == "Хроника" and len(screen.lines) == 2
    screen.update(1 / 60)                      # игровой цикл зовёт update у любой сцены
    screen.draw(SURFACE)
    assert screen.back_rect.w > 0 and screen.back_rect.h > 0
    assert SURFACE.get_rect().contains(screen.back_rect)
    assert SURFACE.get_at(screen.back_rect.center)[:3] != T.BG
    screen.draw(SURFACE)                       # повторная отрисовка не ломает состояние
    assert calls == []


def test_placeholder_back_on_escape():
    game, screen, calls = make_screen()
    screen.draw(SURFACE)
    assert screen.handle(esc()) is True
    assert calls == ["back"]


def test_placeholder_back_on_button_click():
    game, screen, calls = make_screen()
    screen.draw(SURFACE)
    pos = screen.back_rect.center
    screen.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
    assert screen.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1)) is True
    assert calls == ["back"]


def test_placeholder_without_back_opens_pause():
    game = FakeGame()
    screen = PlaceholderScreen(game, "Кодекс", "Коллекция карт скоро появится.")
    screen.draw(SURFACE)
    screen.handle(esc())
    assert game.pauses == 1


def test_common_helpers_draw_without_art():
    surf = pygame.Surface((1280, 800))
    surf.fill(T.BG)
    assert common.title(surf, "Подготовка", "Шаг 3", width=1280).bottom > 0
    common.panel(surf, pygame.Rect(40, 150, 520, 220), "Панель", ["Первая строка.", "Вторая строка."])
    assert len(common.step_bar(surf, 1280, common.STEPS, 2)) == 4
    assert common.primary_button(surf, pygame.Rect(500, 500, 200, 44), "Дальше", (510, 510)) is True
    assert common.back_button(surf, pygame.Rect(300, 500, 160, 44), "Назад", (0, 0)) is False
    assert common.primary_button(
        surf, pygame.Rect(500, 560, 200, 44), "Недоступно", (510, 570), enabled=False
    ) is False
