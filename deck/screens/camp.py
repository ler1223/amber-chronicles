"""Лагерь у входа: последовательный вход в «Спуск».

Главный экран показывает героя, текущую веху, фокус и разделы. Выбор героя
вынесен в отдельный шаг, подготовка к спуску — в RunSetupScreen. Арт пока
заглушечный: рамки, портрет героя и текст.
"""
import pygame

from ui import theme as T
from ui import audio

from .. import cardface as CF
from .. import milestones as MS
from .. import model as M
from ..ui import HeroSelect, backdrop, button, wide_layout
from .. import hero_menu_art as HM


class CampScreen(HeroSelect):
    """Новый вход. Наследует HeroSelect ради совместимости тестов и быстрых клавиш."""

    def __init__(self, game):
        super().__init__(game)
        self.mode = "camp"
        self.hero_btn = pygame.Rect(0, 0, 0, 0)
        self.chronicle_rect = pygame.Rect(0, 0, 0, 0)
        self.codex_rect = pygame.Rect(0, 0, 0, 0)
        self.settings_rect = pygame.Rect(0, 0, 0, 0)
        self.hero_back_rect = pygame.Rect(0, 0, 0, 0)
        self.hero_ok_rect = pygame.Rect(0, 0, 0, 0)
        self.hero_rects = []
        self.variant_rects = []
        self._setup = None

    # ---------- переходы ----------

    def open_setup(self):
        from .setup import RunSetupScreen
        self._setup = RunSetupScreen(
            self.game, self.pick, self.variant.get(self.pick), self.difficulty,
            self.milestone, self.focus, back=self._setup_back)
        self.game.scene = self._setup

    def _setup_back(self, where=None):
        """Вернуться в лагерь, сохранив выбранные в подготовке параметры."""
        s = self._setup
        if s is not None:
            self.pick = s.hero
            self.variant[s.hero] = s.variant
            self.difficulty = s.difficulty
            self.milestone = s.milestone
            self.focus = s.focus
            self._setup = None
        self.mode = "hero" if where == "hero" else "camp"
        self.game.scene = self

    def open_placeholder(self, title, body):
        from .placeholder import PlaceholderScreen
        self.game.scene = PlaceholderScreen(
            self.game, title, body, back=lambda: setattr(self.game, "scene", self))

    def open_trials(self):
        """Пока заглушка: отряд и boss rush остаются отдельными кнопками."""
        self.open_placeholder("Испытания", "Boss rush, отряд и полигон скоро будут здесь.")

    def start(self):
        """Совместимость: быстрый старт без экрана подготовки."""
        super().start()

    # ---------- отрисовка ----------

    def draw(self, surf):
        if self.mode == "hero":
            self.draw_hero_picker(surf)
            return
        sw, sh = wide_layout(surf)
        backdrop(surf, 139, full=True)
        T.heading(surf, "Лагерь у входа", (sw // 2, 26), center=True)
        T.text(surf, "Выберите героя и подготовьте спуск", (sw // 2, 68), 16, T.TEXT_DIM, center=True)
        total, gap = 1164, 24
        x0 = (sw - total) // 2
        top, h = 110, sh - 190
        left = pygame.Rect(x0, top, 360, h)
        mid = pygame.Rect(left.right + gap, top, 420, h)
        right = pygame.Rect(mid.right + gap, top, 360, h)
        self.draw_hero_panel(surf, left)
        self.draw_run_panel(surf, mid)
        self.draw_sections(surf, right)
        T.footer_hint(surf, "F2 — кодекс · T — полигон · F10 — звук", sw - 20, sh - 10)

    def draw_hero_panel(self, surf, r):
        hero = self.heroes[self.pick]
        T.frame(surf, r, 240, accent=T.AMBER, fill=(24, 20, 16))
        T.text(surf, "Герой", (r.x + 20, r.y + 14), 18, T.AMBER, True)
        port = pygame.Rect(r.x + 22, r.y + 52, 150, 190)
        T.frame(surf, port, 232, accent=(150, 120, 80), fill=(16, 14, 12))
        img = self.game.hero_img(hero.get("art_sprite", hero["sprite"]), 1.4)
        if img is not None:
            k = min(port.w / img.get_width(), port.h / img.get_height())
            size = (max(1, round(img.get_width() * k)), max(1, round(img.get_height() * k)))
            img = pygame.transform.smoothscale(img, size)
            surf.blit(img, img.get_rect(center=port.center))
        T.text(surf, hero["name"], (port.right + 18, r.y + 60), 24, T.AMBER, True)
        idea = hero.get("about", "")
        for i, line in enumerate(T.wrap(idea, 15, r.w - 210)[:5]):
            T.text(surf, line, (port.right + 18, r.y + 96 + i * 20), 15, T.TEXT)
        T.text(surf, f"HP {hero['hp']} · энергия {hero.get('energy', 3)}",
               (r.x + 22, r.y + 260), 15, T.TEXT_DIM)
        T.text(surf, "Стартовые карты", (r.x + 22, r.y + 292), 14, T.TEXT_DIM)
        starter = list(dict.fromkeys(hero.get("starter", ())))[:3]
        cw = 78
        ch = round(cw * CF.FH / CF.FW)
        for i, cid in enumerate(starter):
            cr = pygame.Rect(r.x + 22 + i * (cw + 8), r.y + 312, cw, ch)
            CF.blit_card(surf, cr, M.Card(cid, self.game.run_defs()))
        self.hero_btn = pygame.Rect(r.x + 22, r.bottom - 54, r.w - 44, 36)
        HM.button(surf, self.hero_btn, "Сменить героя · H", self.mouse, HM.skin(self.pick))

    def draw_run_panel(self, surf, r):
        T.frame(surf, r, 240, accent=T.AMBER, fill=(24, 20, 16))
        T.text(surf, "Спуск", (r.x + 20, r.y + 14), 18, T.AMBER, True)
        cfg = MS.get(self.milestone)
        lines = [
            f"Веха {self.milestone}: {cfg['name']}",
            f"Сложность: {'Нормальный · блистеры' if self.difficulty == 'normal' else 'Обычный · карты за победу'}",
            f"Фокус: {self.focus_label() if self.focus else 'нет'}",
        ]
        y = r.y + 56
        for line in lines:
            T.text(surf, line, (r.x + 22, y), 16, T.TEXT)
            y += 24
        y += 8
        T.text(surf, "Маршрут: 3 главы · 9 этажей", (r.x + 22, y), 14, T.TEXT)
        y += 20
        T.text(surf, "Финал: последний страж спуска", (r.x + 22, y), 14, T.TEXT)
        y += 28
        if cfg["challenge"] != "—":
            T.text(surf, "Вызов", (r.x + 22, y), 14, T.TEXT_DIM)
            y += 20
            for line in T.wrap(cfg["challenge"], 14, r.w - 44)[:2]:
                T.text(surf, line, (r.x + 22, y), 14, T.TEXT)
                y += 18
            y += 6
        if cfg["opportunity"] != "—":
            T.text(surf, "Новое", (r.x + 22, y), 14, T.TEXT_DIM)
            y += 20
            for line in T.wrap(cfg["opportunity"], 14, r.w - 44)[:2]:
                T.text(surf, line, (r.x + 22, y), 14, T.TEXT)
                y += 18
        self.go = pygame.Rect(r.x + 22, r.bottom - 58, r.w - 44, 44)
        HM.button(surf, self.go, "Начать спуск · Enter", self.mouse, HM.skin(self.pick), primary=True)
        if self.saved:
            self.cont = pygame.Rect(r.x + 22, r.bottom - 112, r.w - 44, 38)
            HM.button(surf, self.cont, "Продолжить забег · C", self.mouse, HM.skin(self.pick))

    def draw_sections(self, surf, r):
        T.frame(surf, r, 240, accent=T.AMBER, fill=(24, 20, 16))
        T.text(surf, "Разделы", (r.x + 20, r.y + 14), 18, T.AMBER, True)
        self.chronicle_rect = pygame.Rect(r.x + 22, r.y + 56, r.w - 44, 38)
        HM.button(surf, self.chronicle_rect, "Хроника", self.mouse, HM.skin(self.pick))
        self.codex_rect = pygame.Rect(r.x + 22, r.y + 102, r.w - 44, 38)
        HM.button(surf, self.codex_rect, "Кодекс · F2", self.mouse, HM.skin(self.pick))
        self.party_rect = pygame.Rect(r.x + 22, r.y + 148, r.w - 44, 38)
        HM.button(surf, self.party_rect, "Отряд", self.mouse, HM.skin(self.pick))
        self.rush_rect = pygame.Rect(r.x + 22, r.y + 194, r.w - 44, 38)
        HM.button(surf, self.rush_rect, "Boss rush · R", self.mouse, HM.skin(self.pick))
        self.settings_rect = pygame.Rect(r.x + 22, r.y + 246, r.w - 44, 38)
        HM.button(surf, self.settings_rect, "Настройки", self.mouse, HM.skin(self.pick))
        T.text(surf, "Хроника пока пуста", (r.x + 22, r.y + 314), 14, T.TEXT_DIM)
        T.text(surf, f"Кодекс: 0 / {len(self.game.data['cards']['cards'])} карт",
               (r.x + 22, r.y + 338), 14, T.TEXT_DIM)
        T.text(surf, "Первый спуск заполнит летопись", (r.x + 22, r.y + 362), 13, T.TEXT_DIM)
        self.sound_rect = pygame.Rect(r.x + 22, r.bottom - 48, r.w - 44, 30)
        HM.button(surf, self.sound_rect, f"Звук: {audio.volume_text()} · F10", self.mouse,
                  HM.skin(self.pick))
        self.atlas_rect = self.codex_rect

    def draw_hero_picker(self, surf):
        sw, sh = wide_layout(surf)
        backdrop(surf, 139, full=True)
        T.heading(surf, "Кто спустится?", (sw // 2, 22), center=True)
        T.text(surf, "Выберите героя. Подготовка к спуску — следующий шаг.",
               (sw // 2, 62), 16, T.TEXT_DIM, center=True)
        n = len(self.order)
        gap = 16
        w = min(300, (sw - 48 - (n - 1) * gap) // n)
        x0 = (sw - n * w - (n - 1) * gap) // 2
        self.hero_rects = []
        for i, hid in enumerate(self.order):
            h = self.heroes[hid]
            r = pygame.Rect(x0 + i * (w + gap), 92 if hid == self.pick else 100, w, 420)
            style = HM.skin(hid)
            state = "selected" if hid == self.pick else "hover" if r.collidepoint(self.mouse) else "idle"
            HM.blit_frame(surf, HM.frame(hid, r.size, state, style), r.topleft)
            if hid == self.pick:
                pygame.draw.rect(surf, T.AMBER, r, 3, border_radius=8)
            img = self.game.hero_img(h.get("art_sprite", h["sprite"]), 1.5)
            if img is not None:
                surf.blit(img, img.get_rect(midbottom=(r.centerx, r.y + HM.SCENE_HEIGHT)))
            ribbon = pygame.Rect(r.x + 11, r.y + 170, r.w - 22, 36)
            HM.banner(surf, ribbon, h["name"], style, 22)
            for i, line in enumerate(T.wrap(h.get("about", ""), 13, w - 24)[:2]):
                T.text(surf, line, (r.centerx, r.y + 218 + i * 16), 13, T.TEXT_DIM, center=True)
            self.hero_rects.append((r, hid))
        hero = self.heroes[self.pick]
        variants = hero.get("passives") or {}
        self.variant_rects = []
        vy = 536
        T.text(surf, "Вариант героя", (sw // 2, vy - 28), 16, T.AMBER, True, center=True)
        if variants:
            vw = min(260, (sw - 80 - (len(variants) - 1) * 12) // len(variants))
            vx = sw // 2 - (len(variants) * (vw + 12) - 12) // 2
            for i, (pid, p) in enumerate(variants.items()):
                r = pygame.Rect(vx + i * (vw + 12), vy, vw, 38)
                on = self.variant.get(self.pick) == pid
                HM.control(surf, r, HM.skin(self.pick), chosen=on, hot=r.collidepoint(self.mouse))
                T.text(surf, p["name"], r.center, 14, T.AMBER if on else T.TEXT, True, center=True)
                self.variant_rects.append((r, pid))
        self.hero_back_rect = pygame.Rect(sw // 2 - 240, sh - 62, 210, 44)
        self.hero_ok_rect = pygame.Rect(sw // 2 + 30, sh - 62, 210, 44)
        button(surf, self.hero_back_rect, "Назад", self.mouse)
        button(surf, self.hero_ok_rect, "Выбрать", self.mouse, primary=True)

    # ---------- ввод ----------

    def handle(self, ev):
        if self.mode == "hero":
            self.handle_hero_picker(ev)
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.hero_btn.collidepoint(ev.pos):
                self.mode = "hero"
            elif self.chronicle_rect.collidepoint(ev.pos):
                self.open_placeholder("Хроника", "Летопись спусков появится здесь.")
            elif self.codex_rect.collidepoint(ev.pos):
                self.open_placeholder("Кодекс", "Коллекция карт, тегов и стражей появится здесь.")
            elif self.party_rect.collidepoint(ev.pos):
                self.game.open_party()
            elif self.rush_rect.collidepoint(ev.pos):
                self.start_rush()
            elif self.settings_rect.collidepoint(ev.pos):
                self.game.open_pause()
            elif self.sound_rect.collidepoint(ev.pos):
                if getattr(self.game, "sound", None) is not None:
                    self.game.sound.toggle()
            elif self.go.collidepoint(ev.pos):
                self.open_setup()
            elif self.saved and self.cont.collidepoint(ev.pos):
                self.game.continue_run()
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.open_pause()
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.open_setup()
            elif ev.key == pygame.K_h:
                self.mode = "hero"
            elif ev.key == pygame.K_c and self.saved:
                self.game.continue_run()
            elif ev.key == pygame.K_F2:
                self.open_placeholder("Кодекс", "Коллекция карт, тегов и стражей появится здесь.")
            elif ev.key == pygame.K_t:
                self.game.open_sandbox()
            elif ev.key == pygame.K_r:
                self.start_rush()

    def handle_hero_picker(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.hero_back_rect.collidepoint(ev.pos):
                self.mode = "camp"
                return
            if self.hero_ok_rect.collidepoint(ev.pos):
                self.mode = "camp"
                return
            for r, pid in self.variant_rects:
                if r.collidepoint(ev.pos):
                    self.variant[self.pick] = pid
                    return
            for r, hid in self.hero_rects:
                if r.collidepoint(ev.pos):
                    if hid != self.pick:
                        self.focus = None
                    self.pick = hid
                    return
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_h):
                self.mode = "camp"
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.mode = "camp"
