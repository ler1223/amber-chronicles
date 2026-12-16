import math
import pygame
from ui import theme as T
from .. import blister_art as BA
from .. import cardface as CF
from .. import model as M
from .rendering import wide_layout, dim, button, backdrop


_PACK_CACHE = {}


def _mix_color(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _pack_art(tier, run, size):
    """Процедурный вид блистера: фольга, полоска отрыва, рубашка героя и тиснение."""
    key = (tier, run.hero_id, size)
    hit = _PACK_CACHE.get(key)
    if hit is not None:
        return hit
    w, h = max(1, size[0]), max(1, size[1])
    info = M.BLISTER_INFO[tier]
    accent = info["color"]
    body = pygame.Surface((w, h), pygame.SRCALPHA)
    dark = _mix_color((24, 20, 18), accent, .18)
    for y in range(h):
        t = y / max(1, h - 1)
        col = _mix_color(dark, _mix_color(accent, (18, 14, 20), .28), t)
        pygame.draw.line(body, col, (0, y), (w, y))
    # диагональная фольга
    for x in range(-h, w + h, max(10, w // 12)):
        pygame.draw.line(body, (*_mix_color(accent, (255, 255, 255), .55), 26),
                         (x, 0), (x - h, h), max(2, w // 60))
    # рубашка героя как крупная эмблема
    back = CF.back(run.hero_id)
    inner = pygame.Rect(round(w * .12), round(h * .27), round(w * .76), round(h * .46))
    if back is not None:
        img = pygame.transform.smoothscale(back, inner.size)
        img = img.copy()
        img.set_alpha(132)
        body.blit(img, inner)
        shade = pygame.Surface(inner.size, pygame.SRCALPHA)
        shade.fill((*accent, 72))
        body.blit(shade, inner)
    # рамка и тиснение
    pygame.draw.rect(body, (*accent, 255), (6, 6, w - 12, h - 12), max(1, w // 80), border_radius=12)
    pygame.draw.rect(body, (255, 238, 190, 120), (11, 11, w - 22, h - 22), 1, border_radius=9)
    # Рифление запаянного края входит в сам рисунок пака.
    strip = pygame.Rect(10, 9, w - 20, max(12, h // 16))
    for x in range(strip.left, strip.right, max(3, w // 50)):
        pygame.draw.line(body, accent, (x, strip.top), (x + 1, strip.bottom))
    # верхние надписи
    T.text(body, "СПУСК", (w // 2, strip.bottom + max(5, h // 55)), max(9, w // 13), (255, 232, 176),
           True, center=True, shadow=True)
    T.text(body, info["short"].upper(), (w // 2, strip.bottom + max(19, h // 24)), max(8, w // 19),
           (255, 255, 255), True, center=True, shadow=True)
    # эмблема
    cards_n = int(info.get("cards", M.BLISTER_CARDS))
    cy = round(h * .56)
    pygame.draw.circle(body, (18, 14, 16, 210), (w // 2, cy), max(12, w // 8))
    pygame.draw.circle(body, (*accent, 255), (w // 2, cy), max(12, w // 8), max(2, w // 50))
    T.text(body, str(cards_n), (w // 2, cy), max(13, w // 7), (255, 244, 210), True, center=True)
    # низ
    T.text(body, "1 КАРТА" if cards_n == 1 else f"{cards_n} КАРТЫ",
           (w // 2, h - max(14, h // 18)), max(8, w // 18), (255, 238, 190),
           True, center=True)
    T.text(body, run.hero_name, (w // 2, h - max(4, h // 40)), max(7, w // 25), (245, 225, 190),
           center=True)
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h), border_radius=max(7, w // 18))
    body.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    _PACK_CACHE[key] = body
    if len(_PACK_CACHE) > 24:
        _PACK_CACHE.clear()
    return body


def draw_blister_pack(surf, r, tier, run, hot=False, alpha=255, tear=0, direction=1, flight=0, cap_top=None,
                      seam_light=None):
    dest, body = BA.target(surf, r)
    shadow = BA.shadow((body.w, max(16, body.h // 11)))
    if alpha != 255:
        shadow = shadow.copy()
        shadow.set_alpha(alpha)
    dest.blit(shadow, shadow.get_rect(center=(body.centerx, body.bottom - 2)))
    image = BA.scaled("pack_" + tier, body.size)
    procedural = image is None
    if procedural:
        image = _pack_art(tier, run, body.size)
    if tear:
        cap_y = body.y if cap_top is None else BA.target(surf, r.move(0, cap_top - r.y))[1].y
        BA.draw_torn(dest, image, body, tear, direction, flight, cap_y, alpha, seam_light)
    else:
        if alpha < 255:
            image = image.copy()
            image.set_alpha(alpha)
        dest.blit(image, body)
    if hot and not tear:
        phase = (pygame.time.get_ticks() % 1600) / 850
        if phase < 1:
            # Две узкие грани пересекают только середину фольги.
            x = r.x + round(r.w * (.18 + .63 * phase))
            glint = pygame.Rect(x, r.y + round(r.h * .17), max(5, r.w // 12), round(r.h * .57))
            native, bounds = BA.target(surf, glint)
            film = pygame.Surface(bounds.size, pygame.SRCALPHA)
            pygame.draw.polygon(film, (255, 242, 205, 40), [(bounds.w - 1, 0), (bounds.w - 1, bounds.h // 4),
                                (1, bounds.h - 1), (0, bounds.h * 3 // 4)])
            native.blit(film, bounds)
    if alpha == 255 and not procedural:
        cards_n = int(M.BLISTER_INFO[tier].get("cards", M.BLISTER_CARDS))
        label = "1 КАРТА" if cards_n == 1 else f"{cards_n} КАРТЫ"
        T.text(surf, label, (r.centerx, r.y + round(r.h * .85)),
               max(13, r.w // 14), (255, 238, 199), True, center=True, shadow=True)


def _blister_table(surf, w, h, dim):
    if not BA.blit(surf, "bg_pack_table", pygame.Rect(0, 0, w, h)):
        backdrop(surf, dim)


def _pack_label(surf, panel, tier, hot, price=None, sold=False, affordable=True):
    info = M.BLISTER_INFO[tier]
    accent = _mix_color(info["color"], (255, 240, 211), .38)
    T.frame(surf, panel, 242 if hot else 228, accent=accent, fill=(28, 24, 26), corners=False)
    cx, y = panel.centerx, panel.y
    T.text(surf, "Тир · " + info["short"], (cx, y + 16), 18, accent, True, center=True)
    T.text(surf, "Редкость карты", (cx, y + 38), 13, T.TEXT_DIM, center=True)
    odds = [(rarity, chance) for rarity, chance in info["odds"] if chance]
    for i, (rarity, chance) in enumerate(odds):
        col = _mix_color(M.CARD_RARITY_COLOR[rarity], (255, 250, 230), .23)
        T.text(surf, f"{M.CARD_RARITY_NAME[rarity]} {chance}%", (cx, y + 57 + 18 * i), 14, col, center=True)
    lines = T.wrap(M.blister_guarantee_text(tier), 13, panel.w - 14)
    for i, line in enumerate(lines):
        T.text(surf, line, (cx, y + 135 + 18 * i), 13, T.TEXT, center=True)
    if price is not None:
        color = T.TEXT_DIM if sold else T.AMBER if affordable else (220, 145, 130)
        T.text(surf, "Продано" if sold else f"{price} золота", (cx, panel.bottom - 17), 16,
               color, True, center=True)


class BlisterScreen:
    """Закрытые блистеры: лежат в инвентаре, открываются с карты в любой момент."""

    def __init__(self, game, back=None):
        self.game = game
        self.back = back
        self.mouse = (0, 0)
        self.scroll = 0
        self.rects = []
        self.back_rect = pygame.Rect(T.SCREEN_W // 2 - 110, T.SCREEN_H - 62, 220, 44)
        self.toast = None

    def update(self, dt):
        pass

    def draw(self, surf):
        run = self.game.run
        self.W = wide_layout(surf)[0]
        _blister_table(surf, self.W, T.SCREEN_H, 215)
        T.heading(surf, "Блистеры", (self.W // 2, 32), center=True)
        T.text(surf, "Купите у торговца или получите с элиты и стража. Карты видны после вскрытия.",
               (self.W // 2, 67), 15, T.TEXT, center=True, shadow=True)
        self.back_rect.center = (self.W // 2, T.SCREEN_H - 40)
        self.rects = []
        if not run.blisters:
            T.text(surf, "Закрытых блистеров нет", (self.W // 2, 330), 24, T.TEXT, True, center=True)
            T.text(surf, "Загляните к торговцу или победите элиту / стража", (self.W // 2, 366), 16,
                   T.TEXT_DIM, center=True)
        else:
            cw, ch = (196, 276) if self.W < 1500 else (224, 315)
            step = cw + 78
            per = min(len(run.blisters), max(1, (self.W - 80) // step))
            rows = -(-len(run.blisters) // per)
            row_h = ch + 195
            clip = pygame.Rect(0, 96, self.W, T.SCREEN_H - 180)
            self.max_scroll = max(0, rows * row_h - clip.h)
            self.scroll = max(0, min(self.scroll, self.max_scroll))
            top = clip.top + max(8, (clip.h - rows * row_h) // 2)
            previous_clip = surf.get_clip()
            surf.set_clip(clip.clip(previous_clip))
            for i, tier in enumerate(run.blisters):
                count = min(per, len(run.blisters) - (i // per) * per)
                cx = self.W // 2 + round((i % per - (count - 1) / 2) * step)
                r = pygame.Rect(cx - cw // 2, top + (i // per) * row_h - self.scroll, cw, ch)
                panel = pygame.Rect(r.x - 20, r.bottom + 14, cw + 40, 170)
                visible = r.union(panel).clip(clip)
                if not visible:
                    continue
                hot = visible.collidepoint(self.mouse)
                draw_blister_pack(surf, r, tier, run, hot=hot)
                _pack_label(surf, panel, tier, hot)
                self.rects.append((visible, i))
            surf.set_clip(previous_clip)
            T.scroll_track(surf, clip.inflate(-24, 0), self.scroll, self.max_scroll)
            if self.max_scroll:
                T.footer_hint(surf, "Колесо — прокрутка", self.W - 20, self.back_rect.bottom)
        button(surf, self.back_rect, "Назад (Esc)", self.mouse)
        if self.toast:
            T.text(surf, self.toast, (self.W // 2, T.SCREEN_H - 92), 17, (255, 190, 135), True,
                   center=True, shadow=True)

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll -= ev.y * 90
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_b):
            self.game.scene = self.back or self.game.scene
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.back_rect.collidepoint(ev.pos):
                self.game.scene = self.back or self.game.scene
                return
            for r, i in self.rects:
                if r.collidepoint(ev.pos):
                    self.open_pack(i)
                    return

    def open_pack(self, index):
        run = self.game.run
        got = run.open_blister(index=index)
        if got is None:
            self.toast = "В пуле не хватает карт для этого пака"
            return
        tier, cards = got
        self.game.autosave()
        self.game.scene = BlisterOpeningScreen(self.game, tier, cards, return_scene=self)


class BlisterOpeningScreen:
    """Вскрытие как реального пака: карты выходят по одной, клик убирает текущую в альбом."""

    def __init__(self, game, tier, cards, return_scene=None):
        self.game = game
        self.tier = tier
        self.cards = sorted(cards, key=lambda c: (c.rarity, c.uid))
        self.return_scene = return_scene
        self.stage = "closed" if self.cards else "done"
        self.t = 0.0
        self.index = 0
        self.collected = []
        self.mouse = (0, 0)
        self.pack_rect = pygame.Rect(0, 0, 280, 390)
        self.pack_w, self.pack_h, self.pack_y = 280, 394, 198
        self.card_cw = None
        self.card_cy = 396
        self.tear = 0.0
        self.direction = 1
        self.grip_x = None
        self.grip_start = 0.0
        self.card_rect = pygame.Rect(0, 0, 204, 306)
        self.done_rect = pygame.Rect(0, 0, 230, 46)
        self.toast = None

    def update(self, dt):
        self.t += dt
        if self.stage == "opening" and self.t >= self._snap_time() + .53:
            self.stage, self.t = "show", 0.0
        elif self.stage == "leaving" and self.t >= .26:
            if self.index < len(self.cards):
                self.collected.append(self.cards[self.index])
            self.index += 1
            if self.index >= len(self.cards):
                self.stage, self.t = "done", 0.0
            else:
                self.stage, self.t = "show", 0.0

    def finish(self):
        self.game.scene = self.return_scene or self.game.scene

    def take_current(self):
        if self.stage == "show" and self.t >= self._flip_time():
            self.stage, self.t = "leaving", 0.0

    def _flip_time(self):
        return .30 if self.cards[self.index].rarity == 4 else .22

    def _snap_time(self):
        return .32 * (1 - self.tear)

    def _pull(self, x):
        if self.grip_x is None:
            return
        far_edge = self.pack_rect.right if self.direction == 1 else self.pack_rect.left
        span = max(self.pack_rect.w * .35, abs(far_edge - self.grip_x))
        delta = (x - self.grip_x) * self.direction / span
        self.tear = min(1.0, max(self.tear, self.grip_start + delta * (1 - self.grip_start)))
        if self.tear >= .88:
            self.grip_x = None
            self.stage, self.t = "opening", 0.0

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
            if self.stage == "closed":
                self._pull(ev.pos[0])
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            if self.stage == "closed":
                self._pull(ev.pos[0])
            self.grip_x = None
        elif ev.type == pygame.WINDOWFOCUSLOST:
            self.grip_x = None
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.stage == "closed":
                grip = self.pack_rect.inflate(20, 0)
                grip.y -= round(self.pack_rect.h * .16 * self.tear)
                grip.height = self.pack_rect.y + round(self.pack_rect.h * .24) - grip.y
                if grip.collidepoint(ev.pos):
                    self.grip_x, self.grip_start = ev.pos[0], self.tear
                    if not self.tear:
                        self.direction = 1 if self.grip_x <= grip.centerx else -1
                return
            if self.stage == "opening":
                self.stage, self.t = "show", 0.0
                return
            if self.stage == "show" and self.card_rect.collidepoint(ev.pos):
                self.take_current()
                return
            if self.stage == "done" and self.done_rect.collidepoint(ev.pos):
                self.finish()
                return
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                if self.stage == "closed":
                    self.grip_x = None
                    self.stage, self.t = "opening", 0.0
                elif self.stage == "opening":
                    self.stage, self.t = "show", 0.0
                elif self.stage == "show":
                    self.take_current()
                elif self.stage == "done":
                    self.finish()
            elif ev.key == pygame.K_ESCAPE:
                if self.stage == "done":
                    self.finish()
                else:
                    self.collected = list(self.cards)
                    self.index = len(self.cards)
                    self.stage, self.t = "done", 0.0

    def draw(self, surf):
        w, h = wide_layout(surf)
        _blister_table(surf, w, h, 205)
        info = M.BLISTER_INFO[self.tier]
        T.text(surf, f"Вскрытие · {info['name']}", (w // 2, 30), 27, T.AMBER, True, center=True, shadow=True)
        odds = f"Редкость карты · {M.blister_odds_text(self.tier)} · {M.blister_guarantee_text(self.tier)}"
        box = pygame.Rect(0, 0, T.font(15).size(odds)[0] + 30, 34)
        box.center = w // 2, 69
        T.frame(surf, box, 240, corners=False)
        T.text(surf, odds, box.center, 15, T.TEXT, center=True)
        cx = w // 2
        self.pack_rect = pygame.Rect(cx - self.pack_w // 2, self.pack_y, self.pack_w, self.pack_h)
        cw = self.card_cw or (252 if w < 1500 else 280)
        self.card_rect = pygame.Rect(0, 0, cw, round(cw * CF.FH / CF.FW))
        self.card_rect.center = (cx, self.card_cy)
        if self.stage == "closed":
            hot = self.pack_rect.collidepoint(self.mouse)
            draw_blister_pack(surf, self.pack_rect, self.tier, self.game.run, hot=hot,
                              tear=self.tear, direction=self.direction, seam_light=self._seam_light())
            if not self.tear:
                seam_y = self.pack_rect.y + round(self.pack_rect.h * BA.SEAM)
                for x, sign in ((self.pack_rect.left, 1), (self.pack_rect.right - 1, -1)):
                    pygame.draw.lines(surf, (244, 215, 164), False,
                                      [(x, seam_y - 3), (x + sign * 6, seam_y), (x, seam_y + 3)], 2)
            prompt = "Зажмите верхний угол и потяните вдоль шва"
            if self.tear:
                prompt = "Тяните вправо" if self.direction == 1 else "Тяните влево"
            T.text(surf, prompt, (cx, h - 108), 18,
                   T.AMBER, True, center=True, shadow=True)
            T.text(surf, "Пробел — вскрыть", (cx, h - 78), 14, T.TEXT, center=True, shadow=True)
            return
        if self.stage == "opening":
            tear = min(1.0, self.tear + self.t / .32)
            elapsed = max(0.0, self.t - self._snap_time())
            flight = min(1.0, elapsed / .34)
            release = min(1.0, elapsed / .53)
            ease = release * release * (3 - 2 * release)
            pack = self.pack_rect.move(0, round((self.card_rect.h + 30) * ease))
            previous = surf.get_clip()
            if elapsed:
                mouth = pack.y + round(pack.h * (BA.SEAM + .02))
                surf.set_clip(previous.clip(pygame.Rect(0, 0, w, mouth)))
                self._back(surf, self.card_rect.move(0, round(60 * (1 - ease))), 1)
                surf.set_clip(previous)
            draw_blister_pack(surf, pack, self.tier, self.game.run, tear=tear, direction=self.direction,
                              flight=flight, cap_top=None, alpha=round(255 * min(1.0, (1 - ease) * 2)),
                              seam_light=self._seam_light(release))
            return
        if self.stage in ("show", "leaving"):
            card = self.cards[self.index]
            self._card_frame(surf, card)
            if self.stage == "show":
                label = f"Карта {self.index + 1} из {len(self.cards)}"
                T.text(surf, label, (cx, 142), 17, T.AMBER, True, center=True)
                T.text(surf, "Щёлкните по карте — она уйдёт в альбом", (cx, h - 100), 15,
                       (210, 225, 190), center=True)
                if card is self.cards[-1] and card.rarity >= max(info["guarantees"], default=0):
                    T.text(surf, "гарантия пака", (cx, h - 76), 13, (255, 220, 140), center=True)
        if self.stage == "done":
            self._collected(surf, cx, h)
        elif self.stage != "closed":
            self._thumbnails(surf, h)

    def _seam_light(self, release=0.0):
        rarity = self.cards[-1].rarity
        return rarity, M.CARD_RARITY_COLOR[rarity], release

    def _back(self, surf, rect, width):
        dest, bounds = BA.target(surf, rect)
        back = BA.card_back(self.game.run.hero_id, bounds.size)
        size = (max(2, round(bounds.w * width)), bounds.h)
        if back is None:
            r = pygame.Rect(0, 0, *size)
            r.center = bounds.center
            T.frame(dest, r, 235, accent=(140, 120, 85), fill=(34, 28, 22), corners=False)
            return
        image = back if size == bounds.size else pygame.transform.scale(back, size)
        dest.blit(image, image.get_rect(center=bounds.center))

    def _card_frame(self, surf, card):
        rect = self.card_rect
        if self.stage == "leaving":
            q = min(1.0, self.t / .26)
            CF.blit_card(surf, rect.move(-round(118 * q), round(62 * q)), card, alpha=round(255 * (1 - q)))
            return
        duration = self._flip_time()
        p = min(1.0, self.t / duration)
        if self.index:
            rect = rect.move(0, round(30 * (1 - p)))
        # Золотая карта задерживается ребром перед вспышкой.
        hold = .08 if card.rarity == 4 else 0
        turn = max(0, min(.5, self.t / .22)) + max(0, (self.t - .11 - hold) / .22)
        width = abs(math.cos(math.pi * min(1, turn)))
        if turn <= .5:
            self._back(surf, rect, width)
            return
        if p < 1:
            dest, bounds = BA.target(surf, rect)
            face = CF.face(card, width=bounds.w)
            image = pygame.transform.scale(face, (max(2, round(bounds.w * width)), bounds.h))
            dest.blit(image, image.get_rect(center=bounds.center))
            return
        age = self.t - duration
        if age < .28:
            fx = pygame.Rect(0, 0, round(rect.h * 1.65), rect.h + 56)
            fx.center = rect.center
            strength = (65, 138, 220, 255)[card.rarity - 1]
            BA.blit(surf, "fx_rarity_sheet", fx, round(strength * (1 - age / .28)), cell=card.rarity - 1)
        CF.blit_card(surf, rect, card, hot=rect.collidepoint(self.mouse))
        if age < .28:
            self._sparkles(surf, rect, card.rarity, age / .28)
        T.text(surf, card.rarity_name, (rect.centerx, rect.bottom + 19), 16,
               M.CARD_RARITY_COLOR.get(card.rarity, T.TEXT_DIM), True, center=True, shadow=True)

    def _thumbnails(self, surf, h):
        if not self.collected:
            return
        T.text(surf, "В альбоме", (40, h - 158), 13, T.TEXT_DIM)
        for i, card in enumerate(self.collected[:3]):
            r = pygame.Rect(40 + i * 62, h - 138, 56, 84)
            CF.blit_card(surf, r, card, alpha=225)
        T.text(surf, f"{len(self.collected)}/{len(self.cards)}", (40, h - 48), 12, T.TEXT_DIM)

    def _collected(self, surf, cx, h):
        cw = 150
        ch = round(cw * CF.FH / CF.FW)
        total = len(self.cards) * cw + (len(self.cards) - 1) * 18
        x0 = cx - total // 2
        for i, card in enumerate(self.cards):
            r = pygame.Rect(x0 + i * (cw + 18), 250, cw, ch)
            CF.blit_card(surf, r, card, alpha=235)
            T.text(surf, card.rarity_name, (r.centerx, r.bottom + 8), 13,
                   M.CARD_RARITY_COLOR.get(card.rarity, T.TEXT_DIM), center=True)
        T.text(surf, "Все карты в альбоме", (cx, 540), 20, (175, 225, 175), True, center=True)
        T.text(surf, "Их можно взять в колоду через «Альбом»", (cx, 570), 14, T.TEXT_DIM, center=True)
        self.done_rect = pygame.Rect(cx - 115, h - 76, 230, 46)
        button(surf, self.done_rect, "Готово", self.mouse, primary=True)

    def _sparkles(self, surf, r, rarity, p):
        for i in range((2, 6, 12, 18)[rarity - 1]):
            side = 1 if i % 2 else -1
            x = r.centerx + side * (r.w / 2 + 6 + (12 + i % 5 * 4) * p)
            y = r.y + r.h * ((i * .382 + .16) % 1) - 16 * p
            length = max(1, round((2 + rarity) * (1 - p)))
            color = (245, 190, 100) if rarity == 4 and i % 3 else M.CARD_RARITY_COLOR[rarity]
            pygame.draw.line(surf, color, (round(x), round(y)), (round(x + side * length), round(y - length)), 2)
