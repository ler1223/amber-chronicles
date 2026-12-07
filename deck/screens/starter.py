import pygame
from ui import settings
from ui import theme as T
from .. import cardface as CF
from .. import gfx as G
from .. import model as M
from .rendering import wide_layout, reading_event, button, backdrop


class StarterDeckScreen:
    """Своя стартовая колода: 6 базовых + 4 карты 1 тира (в нормальном режиме — 12 карт).

    Компоновка: слева — собранная колода со счётчиками ×N, справа сверху — герой и пассивка,
    справа снизу — доступные карты 1 тира. Shift над картой открывает её как в забеге.
    """

    def __init__(self, game, hero, variant=None, difficulty="easy", milestone=None, focus=None, back=None):
        self.game = game
        self.back = back
        self.data = game.data
        self.hero = hero
        self.variant = variant
        self.difficulty = difficulty
        self.milestone = milestone
        self.focus = focus
        self.h = self.data["heroes"]["heroes"][hero]
        self.basic = M.basic_starter(self.data, hero)
        self.extra = (self.basic[:1] + self.basic[2:3]) if difficulty == "normal" else []
        self.pool = [M.Card(cid, self.data["cards"]["cards"]) for cid in M.tier1_pool(self.data, hero)]
        self.pool.sort(key=lambda c: (c.name, c.cid))
        self.selected = []
        self.mouse = (0, 0)
        self.scroll = 0
        self.rects = []
        self.deck_rects = []
        self.reading = None
        self.W, self.H = T.SCREEN_W, T.SCREEN_H
        self.canvas = None
        self.card_w = 132
        self.card_h = round(self.card_w * CF.FH / CF.FW)
        self.confirm_rect = pygame.Rect(T.SCREEN_W - 300, T.SCREEN_H - 58, 270, 44)
        self.back_rect = pygame.Rect(320, T.SCREEN_H - 58, 210, 44)
        self.toast = None
        self.toast_t = 0.0
        self.max_scroll = 0

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t = max(0.0, self.toast_t - dt)
            if self.toast_t <= 0:
                self.toast = None

    @property
    def ready(self):
        return len(self.selected) == 4

    def _leave(self):
        if self.canvas is not None:
            self.canvas.reset_layout()
            self.canvas = None

    def finish(self):
        if not self.ready:
            return False
        self._leave()
        self.game.start_run(self.hero, self.variant, starter=self.basic + self.extra + self.selected,
                            difficulty=self.difficulty, milestone=self.milestone, focus=self.focus)
        return True

    def deck_ids(self):
        return self.basic + self.extra + self.selected

    def deck_counts(self):
        out = {}
        order = []
        for cid in self.deck_ids():
            if cid not in out:
                out[cid] = 0
                order.append(cid)
            out[cid] += 1
        return [(cid, out[cid]) for cid in order]

    def card_under(self):
        for r, c in self.deck_rects + self.rects:
            if r.collidepoint(self.mouse):
                return c
        return None

    def layout(self):
        gap = 9
        x0 = self.right_x + 12
        top = 326
        per = max(4, (self.right_w - 24) // (self.card_w + gap))
        rows = -(-len(self.pool) // per)
        view_h = self.H - 58 - top
        self.max_scroll = max(0, rows * (self.card_h + 8) - view_h)
        self.scroll = max(0, min(self.scroll, self.max_scroll))
        self.rects = [(pygame.Rect(x0 + (i % per) * (self.card_w + gap),
                                   top + (i // per) * (self.card_h + 8) - self.scroll,
                                   self.card_w, self.card_h), c)
                      for i, c in enumerate(self.pool)]

    def handle(self, ev):
        if reading_event(self, ev, self.card_under):
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll -= ev.y * 100
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self._leave()
                if self.back is None:
                    self.game.new_run()
                else:
                    self.game.scene = self.back
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.finish()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.back_rect.collidepoint(ev.pos):
                self._leave()
                if self.back is None:
                    self.game.new_run()
                else:
                    self.game.scene = self.back
                return
            if self.confirm_rect.collidepoint(ev.pos):
                self.finish()
                return
            for r, c in self.deck_rects:
                if r.collidepoint(ev.pos):
                    if c.cid in self.selected:
                        self.selected.remove(c.cid)
                    else:
                        self.toast = ("Базовые карты уже закреплены", 1.2)
                        self.toast_t = 1.2
                    return
            for r, c in self.rects:
                if r.collidepoint(ev.pos) and 300 < ev.pos[1] < T.SCREEN_H - 62:
                    if len(self.selected) >= 4:
                        self.toast = ("Уже выбраны 4 карты · щёлкните по карте в колоде, чтобы убрать", 1.4)
                        self.toast_t = 1.4
                    elif M.deck_limit_reached(c.cid, self.data["cards"]["cards"], self.deck_ids()):
                        self.toast = ("Достигнут предел копий этой карты", 1.4)
                        self.toast_t = 1.4
                    else:
                        self.selected.append(c.cid)
                    return

    def draw(self, surf):
        if G.is_canvas(surf):                                   # широкий экран: используем боковые поля
            self.canvas = surf
            nw, nh = surf.native.get_size()
            self.W = max(T.SCREEN_W, round(T.SCREEN_H * nw / max(1, nh)))
            self.H = T.SCREEN_H
            surf.set_layout(self.W, self.H)
        else:
            self.W, self.H = T.SCREEN_W, T.SCREEN_H
        self.card_w = 132 if self.W < 1500 else 150
        self.card_h = round(self.card_w * CF.FH / CF.FW)
        self.left_w = 300 if self.W < 1500 else 350
        self.right_x = 16 + self.left_w + 18
        self.right_w = self.W - self.right_x - 18
        self.back_rect = pygame.Rect(self.right_x, self.H - 58, 210, 44)
        self.confirm_rect = pygame.Rect(self.W - 300, self.H - 58, 270, 44)
        backdrop(surf, 205)
        T.text(surf, f"Стартовая колода · {self.h['name']}", (self.W // 2, 22), 27, T.AMBER,
               True, center=True, shadow=True)
        passive = (self.h.get("passives") or {}).get(self.variant, {})
        sub = " · ".join(x for x in (passive.get("name", ""), f"базовых: {len(self.basic) + len(self.extra)}",
                                     f"выбрано: {len(self.selected)}/4") if x)
        T.text(surf, sub, (self.W // 2, 53), 14, T.TEXT_DIM, center=True)

        # ---------- слева: собранная колода ----------
        lr = pygame.Rect(16, 76, self.left_w, self.H - 150)
        T.frame(surf, lr, 232, accent=T.AMBER, fill=(24, 19, 15))
        T.text(surf, f"Колода  {len(self.deck_ids())}", (lr.x + 14, lr.y + 8), 18, T.AMBER, True)
        T.text(surf, "повторяющиеся карты показаны как ×N", (lr.x + 14, lr.y + 32), 11, T.TEXT_DIM)
        self.deck_rects = []
        cw = 74 if self.left_w < 330 else 88
        ch = round(cw * CF.FH / CF.FW)
        for i, (cid, n) in enumerate(self.deck_counts()):
            c = M.Card(cid, self.data["cards"]["cards"])
            r = pygame.Rect(lr.x + 14 + (i % 3) * (cw + 10), lr.y + 58 + (i // 3) * (ch + 8), cw, ch)
            CF.blit_card(surf, r, c)
            if n > 1:
                T.text(surf, f"×{n}", (r.right - 8, r.bottom - 16), 14, T.AMBER, True, center=True)
            self.deck_rects.append((r, c))
        if not self.selected:
            T.text(surf, "Добавьте 4 карты из 1 тира", (lr.centerx, lr.bottom - 24), 12, T.TEXT_DIM, center=True)
        T.text(surf, "Клик по карте колоды — убрать выбранную копию", (lr.centerx, lr.bottom - 8), 10,
               T.TEXT_DIM, center=True)

        # ---------- справа сверху: герой и пассивка ----------
        tr = pygame.Rect(self.right_x, 76, self.right_w, 178)
        T.frame(surf, tr, 232, accent=(200, 180, 110), fill=(24, 20, 16))
        img = self.game.hero_img(self.h.get("art_sprite", self.h["sprite"]), 1.15)
        surf.blit(img, (tr.x + 16, tr.y + 18))
        T.text(surf, self.h["name"], (tr.x + 130, tr.y + 12), 24, T.AMBER, True)
        if passive:
            T.text(surf, passive.get("name", ""), (tr.x + 130, tr.y + 42), 16, (255, 220, 140), True)
            desc = passive.get("desc", "")
        else:
            desc = ""
        about = self.h.get("about", "")
        rule = self.h.get("rule", "")
        tx = tr.x + 130
        tw = tr.right - tx - 18
        lines = T.wrap(about, 13, tw)[:2] + (T.wrap(desc, 13, tw)[:2] if desc else [])
        for i, ln in enumerate(lines[:4]):
            T.text(surf, ln, (tx, tr.y + 68 + i * 16), 13, T.TEXT_DIM)
        for i, ln in enumerate(T.wrap(rule, 12, tw)[:2]):
            T.text(surf, ln, (tx, tr.bottom - 38 + i * 14), 12, (200, 190, 170))

        # ---------- справа снизу: доступные карты ----------
        br = pygame.Rect(self.right_x, 264, self.right_w, self.H - 330)
        T.frame(surf, br, 232, accent=(120, 170, 220), fill=(20, 18, 16))
        T.text(surf, "Доступные карты · 1 тир", (br.x + 14, br.y + 8), 16, (150, 210, 255), True)
        T.text(surf, "Клик — добавить · Shift — читать · колесо — прокрутка",
               (br.x + 14, br.y + 28), 13, T.TEXT_DIM)
        self.layout()
        clip = pygame.Rect(br.x + 8, br.y + 46, br.w - 16, br.h - 52)
        surf.set_clip(clip)
        for r, c in self.rects:
            if r.bottom < clip.top or r.top > clip.bottom:
                continue
            CF.blit_card(surf, r, c)
            n = self.selected.count(c.cid)
            if n:
                T.text(surf, f"×{n}", (r.right - 8, r.bottom - 16), 14, T.AMBER, True, center=True)
        surf.set_clip(None)
        T.scroll_track(surf, clip, self.scroll, self.max_scroll)

        if self.toast:
            T.text(surf, self.toast[0], (self.W // 2, self.H - 88), 14, (255, 180, 120),
                   center=True, shadow=True)
        button(surf, self.back_rect, "Назад (Esc)", self.mouse)
        button(surf, self.confirm_rect, "В подземелье" if self.ready else f"Выберите ещё {4 - len(self.selected)}",
               self.mouse, on=self.ready, primary=True)
        if self.reading is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)


class NormalModeIntro:
    """Короткое объяснение нормального режима: золото → блистеры → альбом → колода."""

    ROWS = (
        ("Золото", "Обычный бой даёт золото; карточной награды после него больше нет."),
        ("Блистеры", "Элита даёт редкий блистер, страж — эпический. Ещё паки продаёт торговец."),
        ("Вскрытие", "Закрытые блистеры открываются отдельной кнопкой · B, когда удобно."),
        ("Альбом", "Вскрытые карты попадают в альбом. В колоду берутся конкретные копии вручную."),
        ("Колода", "Минимум 12 карт, максимума нет. Собирай колоду под следующего противника."),
        ("Костёр", "Костёр даёт отдых или прозрение карты; магазин продаёт паки и предметы."),
    )

    def __init__(self, game, hero, variant=None, difficulty="normal", milestone=None, focus=None, back=None):
        self.game = game
        self.back = back
        self.hero = hero
        self.variant = variant
        self.difficulty = difficulty
        self.milestone = milestone
        self.focus = focus
        self.mouse = (0, 0)
        self.btn = pygame.Rect(T.SCREEN_W // 2 - 120, T.SCREEN_H - 82, 240, 46)

    def update(self, dt):
        pass

    def done(self):
        from ui import settings
        settings.SETTINGS["descent_normal_intro"] = True
        if getattr(self.game, "save_settings", True):
            settings.save()
        self.game.open_starter(self.hero, self.variant, self.difficulty, milestone=self.milestone,
                               focus=self.focus)

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            if self.back is None:
                self.game.new_run()
            else:
                self.game.scene = self.back
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE):
            self.done()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.btn.collidepoint(ev.pos):
            self.done()

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        backdrop(surf, 208)
        cx = sw // 2
        T.text(surf, "Нормальный режим", (cx, 54), 36, T.AMBER, True, center=True, shadow=True)
        T.text(surf, "Блистеры, альбом и своя колода", (cx, 96), 17, T.TEXT_DIM, center=True)
        panel = pygame.Rect(cx - 390, 132, 780, 450)
        T.frame(surf, panel, 240, accent=(190, 165, 110), fill=(24, 20, 16))
        y = panel.y + 24
        for i, (head, text) in enumerate(self.ROWS):
            circle = (panel.x + 34, y + 17)
            pygame.draw.circle(surf, (52, 40, 25), circle, 15)
            pygame.draw.circle(surf, (210, 175, 105), circle, 15, 1)
            T.text(surf, str(i + 1), circle, 14, (255, 225, 160), True, center=True)
            T.text(surf, head, (panel.x + 62, y), 17, T.AMBER, True)
            for k, line in enumerate(T.wrap(text, 15, panel.w - 96)[:2]):
                T.text(surf, line, (panel.x + 62, y + 23 + k * 19), 14, T.TEXT)
            y += 67
        T.text(surf, "Esc — назад к подготовке", (cx, panel.bottom - 24), 14,
               T.TEXT_DIM, center=True)
        self.btn.center = (cx, sh - 56)
        button(surf, self.btn, "Понятно", self.mouse, primary=True)
