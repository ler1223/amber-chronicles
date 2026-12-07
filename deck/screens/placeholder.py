"""Экран-заглушка будущих разделов «Спуска»: заголовок, текст и возврат назад."""
import pygame

from ui import theme as T

from . import common
from .rendering import wide_layout, backdrop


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
        w, h = wide_layout(surf)
        backdrop(surf, 175, full=True)
        common.title(surf, self.title, "Раздел в разработке", width=w)
        panel = pygame.Rect(0, 0, min(760, max(320, w - 96)), min(280, 150 + 26 * len(self.lines)))
        panel.center = (w // 2, h // 2 + 6)
        common.panel(surf, panel, title="арт: летопись", body=self.lines)
        self.back_rect = pygame.Rect(0, 0, min(260, w - 80), 46)
        self.back_rect.midbottom = (w // 2, h - 64)
        common.back_button(surf, self.back_rect, "Назад (Esc)", self.mouse)
        T.footer_hint(surf, "Esc — вернуться", w - 20, h - 10)
        return self.back_rect


class TrialsScreen(PlaceholderScreen):
    def __init__(self, camp):
        super().__init__(camp.game, "Испытания", back=camp)
        self.camp = camp
        self.actions = []

    def draw(self, surf):
        w, h = wide_layout(surf)
        backdrop(surf, 160, full=True)
        common.title(surf, self.title, width=w, y=84)
        self.actions = []
        rows = [("Отряд", "Два героя в одном спуске", self.game.open_party),
                ("Бездна · R", "Бесконечный спуск: блистеры, элиты, босс каждые 7 узлов",
                 lambda: self.game.start_endless(self.camp.pick, self.camp.variant.get(self.camp.pick))),
                ("Замена · Z", "Та же Бездна, но после боя новая карта обязана заменить старую",
                 lambda: self.game.start_replacement(self.camp.pick, self.camp.variant.get(self.camp.pick))),
                ("Полигон · T", "Выберите колоду и противников для пробного боя", self.game.open_sandbox)]
        if self.game.has_endless_save():
            rows.insert(1, ("Продолжить забег", "Вернуться к сохранённой Бездне или Замене",
                            self.game.continue_endless))
        panel = pygame.Rect(0, 0, 664, 96 + 92 * len(rows))
        panel.center = (w // 2, h // 2)
        common.panel(surf, panel)
        for i, (name, description, action) in enumerate(rows):
            r = pygame.Rect(panel.x + 24, panel.y + 24 + i * 92, panel.w - 48, 44)
            common.back_button(surf, r, name, self.mouse)
            T.text(surf, description, (r.centerx, r.bottom + 16), 16, T.TEXT_DIM, center=True)
            self.actions.append((r, action))
        self.back_rect = pygame.Rect(w // 2 - 128, h - 90, 256, 44)
        common.back_button(surf, self.back_rect, "Назад (Esc)", self.mouse)

    def handle(self, ev):
        if super().handle(ev):
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for rect, action in self.actions:
                if rect.collidepoint(ev.pos):
                    action()
                    return
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_r:
                self.camp.start_endless()
            elif ev.key == pygame.K_z:
                self.game.start_replacement(self.camp.pick, self.camp.variant.get(self.camp.pick))
            elif ev.key == pygame.K_t:
                self.game.open_sandbox()
