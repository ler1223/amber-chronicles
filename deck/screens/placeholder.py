"""Экран-заглушка будущих разделов «Спуска»: заголовок, текст и возврат назад."""
import pygame

from ui import theme as T

from . import common


DEFAULT_LINES = (
    "Раздел ещё готовится.",
    "Скоро здесь появится новая страница «Спуска».",
)


class PlaceholderScreen:
    """Пустой раздел без арта: тёмная панель с 2–4 строками и кнопка «Назад (Esc)».

    back — вызываемый объект, который возвращает прежнюю сцену. Если он не
    передан, Esc и кнопка зовут game.open_pause, когда такой метод есть.
    """

    def __init__(self, game, title, body=None, back=None):
        self.game = game
        self.title = str(title)
        self.lines = self._lines(body)
        self.body = "\n".join(self.lines)
        self.back = back
        self.mouse = (-1, -1)
        self.back_rect = pygame.Rect(0, 0, 0, 0)

    @staticmethod
    def _lines(body):
        if body is None:
            return list(DEFAULT_LINES)
        raw = body.splitlines() if isinstance(body, str) else list(body)
        lines = [str(line).strip() for line in raw if line is not None and str(line).strip()]
        return lines[:4] if lines else list(DEFAULT_LINES)

    def update(self, dt):
        pass

    def leave(self):
        """Вернуться назад: вызвать back, иначе — открыть паузу. True — переход был."""
        if callable(self.back):
            self.back()
            return True
        if self.back is not None:                 # допускаем готовую сцену вместо лямбды
            self.game.scene = self.back
            return True
        pause = getattr(self.game, "open_pause", None)
        if callable(pause):
            pause()
            return True
        return False

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.back_rect.collidepoint(ev.pos):
                return self.leave()
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            return self.leave()
        return False

    def draw(self, surf):
        w, h = surf.get_width(), surf.get_height()
        surf.fill(T.BG)
        common.title(surf, self.title, "Раздел в разработке", width=w)
        panel = pygame.Rect(0, 0, min(760, max(320, w - 96)), min(280, 150 + 26 * len(self.lines)))
        panel.center = (w // 2, h // 2 + 6)
        common.panel(surf, panel, title="Скоро", body=self.lines)
        self.back_rect = pygame.Rect(0, 0, min(260, w - 80), 46)
        self.back_rect.midbottom = (w // 2, h - 64)
        common.back_button(surf, self.back_rect, "Назад (Esc)", self.mouse)
        T.footer_hint(surf, "Esc — вернуться", w - 20, h - 10)
        return self.back_rect
