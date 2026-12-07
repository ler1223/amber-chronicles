"""Лагерь у входа: последовательный вход в «Спуск».

Главный экран показывает героя, текущую веху, фокус и разделы. Выбор героя
вынесен в отдельный шаг, подготовка к спуску — в RunSetupScreen. Арт пока
заглушечный: рамки, портрет героя и текст.
"""
import pygame

from ui import theme as T
from ui import audio, illustrations

from .. import cardface as CF
from .. import milestones as MS
from .. import model as M
from .hero import HeroSelect, HeroPickerScreen
from .rendering import backdrop, wide_layout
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
        self._setup = None
        self.trials_rect = pygame.Rect(0, 0, 0, 0)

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
        self.game.scene = self
        if where == "hero":
            self.open_hero(from_setup=True)

    def open_hero(self, from_setup=False):
        self.game.scene = HeroPickerScreen(self, from_setup)

    def open_placeholder(self, title, body):
        from .placeholder import PlaceholderScreen
        self.game.scene = PlaceholderScreen(
            self.game, title, body, back=lambda: setattr(self.game, "scene", self))

    def open_trials(self):
        from .placeholder import TrialsScreen
        self.game.scene = TrialsScreen(self)

    # ---------- отрисовка ----------

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        backdrop(surf, 139, full=True)
        T.heading(surf, "Лагерь у входа", (sw // 2, 26), center=True)
        T.text(surf, "Выберите героя и подготовьте спуск", (sw // 2, 68), 16, T.TEXT_DIM, center=True)
        total, gap = 1188, 24
        x0 = (sw - total) // 2
        top, h = 110, sh - 190
        left = pygame.Rect(x0, top, 360, h)
        mid = pygame.Rect(left.right + gap, top, 420, h)
        right = pygame.Rect(mid.right + gap, top, 360, h)
        self.draw_hero_panel(surf, left)
        self.draw_run_panel(surf, mid)
        self.draw_sections(surf, right)
        T.footer_hint(surf, "Esc — меню", sw - 20, sh - 10)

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
        resource = f"Энергия {hero['energy']}"
        if hero["mechanic"] == "heat":
            resource = f"Жар {hero['heat_start']}"
        elif hero["mechanic"] == "idols":
            resource = "Бесплатные свитки"
        T.text(surf, f"HP {hero['hp']} · {resource}",
               (r.x + 22, r.y + 260), 15, T.TEXT_DIM)
        T.text(surf, "Стартовые карты", (r.x + 22, r.y + 292), 14, T.TEXT_DIM)
        ids = hero.get("starter_by_variant", {}).get(self.variant[self.pick]) or hero["starter"]
        starter = list(dict.fromkeys(ids))[:3]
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
        art = pygame.Rect(r.x + 20, r.y + 52, r.w - 40, 185)
        surf.blit(illustrations.get("act_0", "act", art.size, hd=True), art.topleft)
        pygame.draw.rect(surf, T.AMBER_DIM, art, 1)
        caption = pygame.Rect(art.x + 8, art.bottom - 31, 160, 24)
        T.frame(surf, caption, 236, corners=False)
        T.text(surf, "арт: фон лагеря", caption.center, 14, T.TEXT_DIM, center=True)
        T.text(surf, f"Веха {self.milestone} · {cfg['name']}", (r.x + 22, art.bottom + 18),
               23, T.AMBER, True)
        mode = "Нормальный · блистеры" if self.difficulty == "normal" else "Обычный · карты за победу"
        focus = "Фокус: нет"
        if self.focus and self.milestone >= 3:
            value = self.focus["value"]
            label = M.tag_label(value) if self.focus["kind"] == "tag" else M.CARD_RARITY_NAME[value]
            focus = f"Фокус: {label}"
        lines = (mode, focus, "3 главы · 9 этажей", "Финал · последний страж спуска")
        for i, line in enumerate(lines):
            T.text(surf, line, (r.x + 22, art.bottom + 64 + i * 31), 17, T.TEXT)
        self.go = pygame.Rect(r.x + 22, r.bottom - (108 if self.saved else 64), r.w - 44, 44)
        HM.button(surf, self.go, "Начать спуск · Enter", self.mouse, HM.skin(self.pick), primary=True)
        if self.saved:
            self.cont = pygame.Rect(r.x + 22, r.bottom - 56, r.w - 44, 38)
            HM.button(surf, self.cont, "Продолжить забег · C", self.mouse, HM.skin(self.pick))

    def draw_sections(self, surf, r):
        T.frame(surf, r, 240, accent=T.AMBER, fill=(24, 20, 16))
        T.text(surf, "Разделы", (r.x + 20, r.y + 14), 18, T.AMBER, True)
        self.chronicle_rect = pygame.Rect(r.x + 22, r.y + 56, r.w - 44, 38)
        HM.button(surf, self.chronicle_rect, "Хроника", self.mouse, HM.skin(self.pick))
        self.codex_rect = pygame.Rect(r.x + 22, r.y + 102, r.w - 44, 38)
        HM.button(surf, self.codex_rect, "Кодекс · F2", self.mouse, HM.skin(self.pick))
        self.trials_rect = pygame.Rect(r.x + 22, r.y + 148, r.w - 44, 38)
        HM.button(surf, self.trials_rect, "Испытания", self.mouse, HM.skin(self.pick))
        self.settings_rect = self.trials_rect.move(0, 46)
        HM.button(surf, self.settings_rect, "Настройки", self.mouse, HM.skin(self.pick))
        self.sound_rect = self.settings_rect.move(0, 46)
        HM.button(surf, self.sound_rect, f"Звук · {audio.volume_text()} · F10", self.mouse,
                  HM.skin(self.pick))
        self.atlas_rect = self.codex_rect

    # ---------- ввод ----------

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.hero_btn.collidepoint(ev.pos):
                self.open_hero()
            elif self.chronicle_rect.collidepoint(ev.pos):
                self.open_placeholder("Хроника", ["Здесь будет летопись завершённых спусков.",
                                                 "Герои, глубина и вехи каждого забега."])
            elif self.codex_rect.collidepoint(ev.pos):
                self.game.open_atlas()
            elif self.trials_rect.collidepoint(ev.pos):
                self.open_trials()
            elif self.settings_rect.collidepoint(ev.pos):
                self.game.open_pause()
                self.game.pause.choose("settings")
            elif self.sound_rect.collidepoint(ev.pos):
                if getattr(self.game, "sound", None) is not None:
                    self.game.sound.toggle()
            elif self.go.collidepoint(ev.pos):
                self.open_hero()
            elif self.saved and self.cont.collidepoint(ev.pos):
                self.game.continue_run()
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.open_pause()
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.open_hero()
            elif ev.key == pygame.K_h:
                self.open_hero()
            elif ev.key == pygame.K_c and self.saved:
                self.game.continue_run()
            elif ev.key == pygame.K_F2:
                self.game.open_atlas()
            elif ev.key == pygame.K_t:
                self.game.open_sandbox()
            elif ev.key == pygame.K_r:
                self.start_endless()
            elif ev.key == pygame.K_z:
                self.start_replacement()
