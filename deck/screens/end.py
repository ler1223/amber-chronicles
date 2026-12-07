import pygame
from ui import settings
from ui import theme as T
from .. import cardface as CF
from .. import milestones as MS
from .. import hero_menu_art as HM
from ..party import HERO_NAMES, PartyRun
from .rendering import wide_layout, dim, button, chapter_art, backdrop


class EndScreen:
    def __init__(self, game, won, text, title=None):
        self.game = game
        self.won = won
        self.text = text
        self.title = title
        self.mouse = (0, 0)
        self.btn = pygame.Rect(0, 0, 240, 48)
        self.menu = self.btn.copy()
        self.party = isinstance(game.run, PartyRun)
        if self.party:
            portraits = [HM.skin(hid).art("party_portrait") for hid in game.run.hero_ids]
        else:
            portraits = [HM.skin(game.run.hero_id).art("portrait") or game.hero_img()]
        self.portraits = [pygame.transform.smoothscale(img, (100, 100)) for img in portraits]

    def update(self, dt):
        pass

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.new_run()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.menu.collidepoint(ev.pos):
            self.game.new_run()
        elif (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.btn.collidepoint(ev.pos)) or \
                (ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_r)):
            run = self.game.run
            self.game.new_run()
            if self.party:
                self.game.open_party()
            elif getattr(run, "endless", False):
                self.game.start_endless(run.hero_id, run.variant, getattr(run, "replace_mode", False))
            else:
                camp = self.game.scene
                camp.pick = run.hero_id
                camp.variant[run.hero_id] = run.variant
                camp.difficulty = run.difficulty
                camp.open_hero()

    def draw(self, surf):
        sw = wide_layout(surf)[0]
        run = self.game.run
        backdrop(surf, 112, ("act_0" if self.party else chapter_art(run, "camp") or "act_0"), full=True)
        cx = sw // 2
        T.frame(surf, pygame.Rect(cx - 430, 64, 860, 652), 244)
        self.btn.center = (cx - 130, 658)
        self.menu.center = (cx + 130, 658)
        for i, img in enumerate(self.portraits):
            x = cx + (2 * i + 1 - len(self.portraits)) * 52
            surf.blit(img, img.get_rect(center=(x, 142)))
        name = " и ".join(HERO_NAMES[hid] for hid in run.hero_ids) if self.party else run.hero_name
        title = self.title or ("Глава пройдена!" if self.won else "Спуск завершён")
        T.heading(surf, title, (cx, 228), center=True)
        for i, line in enumerate(self.text):
            T.text(surf, line, (cx, 307 + i * 26), 17, T.TEXT_DIM, center=True)
        T.text(surf, name, (cx, 269), 18, T.TEXT, True, center=True)
        if getattr(run, "endless", False):
            summary = (f"Этаж {run.endless_cycle + 1} · узлов {run.endless_distance} · Бои {run.fight} · "
                       f"Карт {len(run.deck)} · Прозрения {sum(c.tier for c in run.deck)} · Золото {run.gold}")
        else:
            summary = (f"Этаж {run.depth} · Бои {run.fight} · Карт {len(run.deck)} · "
                       f"Прозрения {sum(c.tier for c in run.deck)} · Золото {run.gold}")
        T.text(surf, summary, (cx, 454), 17, T.AMBER, center=True)
        uses = {}
        for card in run.deck:
            uses[card.name] = uses.get(card.name, 0) + card.uses
        top = sorted((name for name in uses if uses[name]), key=uses.get, reverse=True)[:3]
        if top:
            T.text(surf, "Чаще всего сыграны", (cx, 502), 15, T.TEXT_DIM, center=True)
            T.text(surf, " · ".join(f"{name} ×{uses[name]}" for name in top), (cx, 531),
                   18, T.TEXT, True, center=True)
        chapter = getattr(run, "chapter_name", "") or ""
        if self.party:
            progress = chapter
        elif getattr(run, "endless", False):
            mode = "Замена" if getattr(run, "replace_mode", False) else "Бездна"
            progress = f"{mode} · этаж {run.endless_cycle + 1} · сложность {int(run.endless_difficulty() * 100)}%"
        else:
            milestone = getattr(run, "milestone", MS.DEFAULT)
            progress = f"{chapter}  ·  Веха {milestone} — {MS.get(milestone)['name']}"
        T.text(surf, progress, (cx, 585), 16, T.AMBER, center=True)
        button(surf, self.menu, "В лагерь", self.mouse)
        button(surf, self.btn, "Новый забег  (Enter)", self.mouse, primary=True)


class PauseMenu:
    """Пауза поверх текущего экрана: продолжить, выйти из забега, выйти из игры."""

    FONT_ROWS = 4

    def __init__(self, game, options):
        self.game = game
        self.options = options                  # [(подпись, действие)]
        self.mouse = (0, 0)
        self.rects = []
        self.show_settings = False
        self.confirm_abandon = False
        self.font_offset = 0
        self.font_track = None

    def update(self, dt):
        pass

    def choose(self, key):
        if key == "settings":
            self.show_settings = True
            self.rects = []
            selected = tuple(settings.DESCENT_FONTS).index(CF.title_style())
            self.scroll_fonts(selected - self.font_offset)
        elif key == "back_settings":
            self.show_settings = False
            self.rects = []
            self.font_track = None
        elif key == "fps_limit":
            settings.cycle_fps()
            self.game.fps_changed = True
        elif key in ("sprite_res", "world_filter", "bloom", "flash", "fx_alpha"):
            settings.cycle(key)
            if getattr(self.game, "save_settings", True):
                settings.save()
            self.rects = []
        elif key in settings.DESCENT_FONTS:
            if getattr(self.game, "save_settings", True):
                settings.put("descent_font", key)
            else:
                settings.SETTINGS["descent_font"] = key
            selected = tuple(settings.DESCENT_FONTS).index(key)
            if selected < self.font_offset or selected >= self.font_offset + self.FONT_ROWS:
                self.scroll_fonts(selected - self.font_offset)
        elif key == "resume":
            self.game.pause = None
        elif key in ("abandon", "cancel_abandon"):
            self.confirm_abandon = key == "abandon"
            self.rects = []
        elif key == "confirm_abandon":
            self.game.pause = None
            self.game.abandon_run()
        elif key == "menu":
            self.game.pause = None
            self.game.new_run()
        elif key == "quit":
            self.game.quit_requested = True

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL and self.show_settings:
            self.scroll_fonts(-ev.y)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.show_settings and self.font_track and self.font_track.collidepoint(ev.pos):
                fraction = (ev.pos[1] - self.font_track.y) / self.font_track.h
                self.scroll_fonts(round(fraction * self.font_max_offset) - self.font_offset)
                return
            for r, key in self.rects:
                if r.collidepoint(ev.pos):
                    self.choose(key)
                    return
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                self.choose("cancel_abandon" if self.confirm_abandon else "back_settings" if self.show_settings else "resume")
            elif self.show_settings and ev.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP, pygame.K_PAGEDOWN):
                self.scroll_fonts({pygame.K_UP: -1, pygame.K_DOWN: 1,
                                   pygame.K_PAGEUP: -self.FONT_ROWS, pygame.K_PAGEDOWN: self.FONT_ROWS}[ev.key])
            elif self.show_settings and ev.key in (pygame.K_f, pygame.K_LEFT, pygame.K_RIGHT):
                self.choose("fps_limit")
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                i = ev.key - pygame.K_1
                options = self.visible_options()
                if i < len(options):
                    self.choose(options[i][1])

    @property
    def font_max_offset(self):
        return max(0, len(settings.DESCENT_FONTS) - self.FONT_ROWS)

    def scroll_fonts(self, delta):
        self.font_offset = max(0, min(self.font_max_offset, self.font_offset + delta))
        self.rects = []

    def visible_options(self):
        if self.confirm_abandon:
            return [("Вернуться", "cancel_abandon"), ("Выйти из забега", "confirm_abandon")]
        if not self.show_settings:
            return self.options
        return [(name, key) for key, (name, _) in settings.DESCENT_FONTS.items()] + [("Назад · Esc", "back_settings")]

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        dim(surf, 175)
        if self.show_settings:
            self.draw_font_settings(surf, sw, sh)
            return
        w = 420
        options = self.visible_options()
        h = 104 + len(options) * 58
        box = pygame.Rect(sw // 2 - w // 2, sh // 2 - h // 2, w, h)
        T.frame(surf, box, 248, accent=T.AMBER)
        T.text(surf, "Завершить забег?" if self.confirm_abandon else "Пауза", (box.centerx, box.y + 20), 30, T.AMBER, True, center=True)
        T.text(surf, "Сохранение забега будет удалено" if self.confirm_abandon else "Esc — продолжить", (box.centerx, box.y + 56), 13, T.TEXT_DIM, center=True)
        self.rects = []
        y = box.y + 82
        for label, key in options:
            r = pygame.Rect(box.x + 28, y, box.w - 56, 46)
            button(surf, r, label, self.mouse, primary=key in ("resume", "cancel_abandon"),
                   accent=(205, 87, 67) if key in ("abandon", "confirm_abandon") else None)
            self.rects.append((r, key))
            y += 58

    def draw_font_settings(self, surf, sw, sh):
        box = pygame.Rect(0, 0, 980, 620)
        box.center = sw // 2, sh // 2
        T.frame(surf, box, 248, accent=T.AMBER)
        T.text(surf, "Настройки «Спуска»", (box.centerx, box.y + 28), 27, T.AMBER, True, center=True)
        T.text(surf, "Клик — переключить · шрифт — колесо/↑↓ · FPS — F/←→", (box.centerx, box.y + 58),
               15, T.TEXT_DIM, center=True)

        left = pygame.Rect(box.x + 26, box.y + 108, 430, self.FONT_ROWS * 76 - 10)
        right = pygame.Rect(box.x + 490, box.y + 108, box.w - 516, 6 * 54 - 8)
        T.text(surf, "Шрифт карт", (left.x, box.y + 82), 18, T.AMBER, True)
        T.text(surf, "Графика и производительность", (right.x, box.y + 82), 18, T.AMBER, True)

        options = list(settings.DESCENT_FONTS.items())
        self.rects = []
        for i, (style, (name, _)) in enumerate(options[self.font_offset:self.font_offset + self.FONT_ROWS]):
            r = pygame.Rect(left.x, left.y + i * 76, left.w - 24, 66)
            selected = style == CF.title_style()
            accent = T.AMBER if selected or r.collidepoint(self.mouse) else T.PANEL_EDGE
            T.frame(surf, r, 245, accent=accent)
            T.text(surf, name + (" · выбран" if selected else ""), (r.x + 14, r.y + 4), 15, T.TEXT_DIM)
            with T.use_fonts(style, lambda size, bold: CF.font(size, bold, style=style)):
                T.text(surf, "Чернозёмная топь", (r.x + 15, r.y + 28), 23, T.TEXT, True)
            self.rects.append((r, style))
        self.font_track = pygame.Rect(left.right - 14, left.y, 12, left.h)
        pygame.draw.rect(surf, (31, 23, 18), self.font_track, border_radius=5)
        thumb = self.font_track.copy()
        thumb.h = round(thumb.h * min(1, self.FONT_ROWS / len(options)))
        thumb.y += round((self.font_track.h - thumb.h) * self.font_offset / max(1, self.font_max_offset))
        pygame.draw.rect(surf, T.AMBER_DIM, thumb, border_radius=5)

        rows = [
            ("sprite_res", "Модели"),
            ("world_filter", "Резкость мира"),
            ("bloom", "Свечение"),
            ("flash", "Вспышки"),
            ("fx_alpha", "Эффекты боя"),
            ("fps_limit", "Максимум FPS"),
        ]
        for i, (key, title) in enumerate(rows):
            r = pygame.Rect(right.x, right.y + i * 54, right.w, 46)
            value = settings.fps_label() if key == "fps_limit" else settings.label(key)
            button(surf, r, f"{title} · {value}", self.mouse,
                   primary=key == "fps_limit" and settings.SETTINGS.get("fps_limit") != 60)
            self.rects.append((r, key))

        back = pygame.Rect(box.centerx - 94, box.bottom - 58, 188, 37)
        button(surf, back, "Назад · Esc", self.mouse)
        self.rects.append((back, "back_settings"))


# ---------- карта этажа ----------
