import math
import pygame
from ui.stop_scene import Scenery, chest_image, has_layers
from ui import theme as T
from .. import card_seals
from .. import cardface as CF
from .. import map_style
from .. import gfx as G
from .. import model as M
from .. import seal_art
from .. import skin as SK
from .rendering import (
    CW, CH, wide_layout, draw_card, dim, reading_event, sk_wrap, draw_item_icon, button,
    chapter_art, _stop_title, backdrop,
)


class ChoiceScreen:
    """Выбор между боями: награда (карта из 3), прозрение (1 из 2 веток), костёр."""

    def __init__(self, game, title, sub, options, on_pick, skip=None, back=None, *, relics=False, bg=None, skip_label="Пропустить"):
        self.game = game
        self.title, self.sub = title, sub
        self.options = options               # [(подпись, карта или None, значение)]
        self.on_pick = on_pick
        self.skip_label = skip_label
        self.skip = skip
        self.back = back                     # снимок поля под затемнением
        self.mouse = (0, 0)
        self.rects = []
        self.skip_rect = None
        self.relics = relics
        self.bg = bg
        self.scenery = Scenery() if bg and has_layers(bg) else None

    def update(self, dt):
        if self.scenery:
            self.scenery.update(dt)

    def card_under(self):
        return next((c for (r, _), (_, c, _) in zip(self.rects, self.options) if c is not None
                     and r.collidepoint(self.mouse)), None)

    def handle(self, ev):
        if reading_event(self, ev, self.card_under):
            return
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            if self.skip:
                self.skip()
            else:
                self.game.open_pause()
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:                    # колесо над картой Пиромантки — её уровень
            CF.wheel_level(self.card_under(), ev.y)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for (r, val), (_, card, _) in zip(self.rects, self.options):
                if card is not None and r.collidepoint(ev.pos) and CF.level_at(card, r, ev.pos) is not None:
                    CF.set_level(card, CF.level_at(card, r, ev.pos))       # кружок уровня — не выбор карты
                    return
            for r, val in self.rects:
                if r.collidepoint(ev.pos):
                    self.on_pick(val)
                    return
            if self.skip_rect and self.skip_rect.collidepoint(ev.pos):
                self.skip()
            elif self.scenery:
                self.scenery.touch(ev.pos)

    def draw(self, surf):
        sw = wide_layout(surf)[0]
        if self.bg:
            self.draw_camp(surf, sw)
            return
        if self.back is not None:
            if G.is_canvas(surf):                           # кадр боя уже в родном разрешении
                surf.native.blit(self.back, (0, 0))
            else:
                surf.blit(self.back, (0, 0))
            dim(surf, 190)
        else:
            backdrop(surf, 200)
        cx = sw // 2
        T.frame(surf, pygame.Rect(cx - min(sw - 48, 1120) // 2, 60, min(sw - 48, 1120), 102), 228, corners=False)
        T.heading(surf, self.title, (cx, 92), center=True)
        if self.sub:
            for i, line in enumerate(T.wrap(self.sub, 16, min(sw - 96, 1060))):
                T.text(surf, line, (cx, 128 + i * 19), 16, T.TEXT_DIM, center=True)
        n = len(self.options)
        big = any(card is not None for _, card, _ in self.options)
        tall = any("\n" in (label or "") for label, _, _ in self.options)
        seal_options = any(isinstance(val, str) and val in card_seals.SEALS
                           for _, _, val in self.options)
        k = 1.35 if sw < 1500 else 1.55
        w = int(CW * k) if big else 340 if tall or self.relics else 300
        h = int(CH * k) if big else 230 if self.relics else 228 if seal_options else 152 if tall else 90
        gap = 16
        cols = max(1, min(n, (sw - 32 + gap) // (w + gap)))
        rows = (n + cols - 1) // cols
        panel_top = 188 if rows > 1 else 220
        x0 = cx - (cols * w + (cols - 1) * gap) // 2
        self.rects = []
        for i, (label, card, val) in enumerate(self.options):
            row, col = divmod(i, cols)
            r = pygame.Rect(x0 + col * (w + gap), panel_top + row * (h + gap), w, h)
            hot = r.collidepoint(self.mouse)
            if card is not None:
                draw_card(surf, r, card, hot=hot)
                T.text(surf, card.rarity_name, (r.centerx, r.bottom + 20), 14,
                       M.CARD_RARITY_COLOR.get(card.rarity, T.TEXT_DIM), center=True)
                if label:
                    nameplate = pygame.Rect(r.x, r.top - 40, r.w, 34)
                    T.frame(surf, nameplate, 244, accent=T.AMBER, corners=False)
                    T.text(surf, label, nameplate.center, 16, T.AMBER, True, center=True)
            elif self.relics:
                from ..items import RARITY_COLOR, RARITY_NAME, about
                color = RARITY_COLOR.get(val.get("rarity"), T.AMBER)
                T.frame(surf, r, 245, accent=T.SELECT if hot else color,
                        fill=(60, 44, 26) if hot else (40, 30, 22))
                draw_item_icon(surf, val, (r.centerx, r.y + 49), 72)
                y = r.y + 96
                for line in T.wrap(val["name"], 19, r.w - 28, True):
                    T.text(surf, line, (r.centerx, y), 19, T.TEXT, True, center=True)
                    y += 22
                T.text(surf, RARITY_NAME.get(val.get("rarity"), "").capitalize(),
                       (r.centerx, y), 14, color, center=True)
                for i, line in enumerate(T.wrap(about(val, self.game.run), 15, r.w - 28)):
                    T.text(surf, line, (r.centerx, y + 24 + i * 19), 15, T.TEXT, center=True)
            elif "\n" in label:                              # заголовок и пояснение (дар бога, печать)
                head, rest = label.split("\n", 1)
                hot = r.collidepoint(self.mouse)
                T.frame(surf, r, 245, accent=T.SELECT if hot else T.AMBER, fill=(60, 44, 26) if hot else (40, 30, 22))
                is_seal = isinstance(val, str) and val in card_seals.SEALS
                wax = seal_art.icon(val, 76) if is_seal else None
                if wax is not None:
                    surf.blit(wax, wax.get_rect(center=(r.centerx, r.y + 52)))
                T.text(surf, head, (r.centerx, r.y + (104 if wax is not None else 22)), 19,
                       T.AMBER, True, center=True)
                top = r.y + (132 if wax is not None else 50)
                for i, ln in enumerate(T.wrap(rest, 15, r.w - 30)[:4]):
                    T.text(surf, ln, (r.centerx, top + i * 20), 15, T.TEXT, center=True)
            else:
                button(surf, r, label, self.mouse)
            self.rects.append((r, val))
        if self.skip:
            skip_y = min(T.SCREEN_H - 88, panel_top + rows * (h + gap) + 52)
            self.skip_rect = pygame.Rect(cx - 110, skip_y, 220, 46)
            button(surf, self.skip_rect, self.skip_label + " · Esc", self.mouse)
        if big:
            lv = any(card is not None and card.levels for _, card, _ in self.options)
            T.footer_hint(surf, "Shift — читать" + (" · колесо — уровень" if lv else ""), sw - 20, T.SCREEN_H - 10)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)

    def draw_camp(self, surf, width):
        run = self.game.run
        style = map_style.for_run(run)
        if self.scenery:
            self.scenery.draw(surf, self.bg, self.mouse)
        else:
            backdrop(surf, 30, self.bg, full=True)
        _stop_title(surf, style, self.title, f"Здоровье · {run.hp}/{run.max_hp}" +
                    (f"  ·  {self.sub}" if self.sub else ""))
        w = min(width - 64, 650)
        panel = pygame.Rect((width - w) // 2, T.SCREEN_H - 112, w, 88)
        T.frame(surf, panel, 237, accent=style.trim, fill=style.bottom)
        self.rects = []
        button_w = min(294, (panel.w - 36 - (len(self.options) - 1) * 14) // len(self.options))
        left = panel.centerx - (len(self.options) * (button_w + 14) - 14) // 2
        for i, (label, _, value) in enumerate(self.options):
            rect = pygame.Rect(left + i * (button_w + 14), panel.y + 20, button_w, 48)
            button(surf, rect, label, self.mouse, primary=value == "rest", accent=style.trim)
            self.rects.append((rect, value))


class GodBranchScreen:
    """Жрец: бог вырос — выбор ауры. Видно, какой бог (знак, имя, цвет), его уровень, что уже взято, и две ауры
    крупными плашками цвета бога. Клик или 1/2."""

    def __init__(self, game, god, level, options, on_pick, back=None):
        self.game = game
        self.god = god                         # словарь бога (data/deck/gods.json)
        self.level = level
        self.options = options                 # [(значение, заголовок, описание)]
        self.on_pick = on_pick
        self.back = back
        self.mouse = (0, 0)
        self.rects = []
        self.t = 0.0

    def update(self, dt):
        self.t += dt

    def handle(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.open_pause()
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, val in self.rects:
                if r.collidepoint(ev.pos):
                    self.on_pick(val)
                    return
        elif ev.type == pygame.KEYDOWN and pygame.K_1 <= ev.key <= pygame.K_9:
            i = ev.key - pygame.K_1
            if i < len(self.options):
                self.on_pick(self.options[i][0])

    def taken(self):
        from ..idols import BRANCHES
        run = self.game.run
        auras = BRANCHES[self.god["id"]]["a"]
        return [auras[i][0] for k, i in run.god_picks.get(self.god["id"], []) if k == "a" and i < len(auras)]

    def draw(self, surf):
        from .. import cardart
        if self.back is not None:
            if G.is_canvas(surf):
                surf.native.blit(self.back, (0, 0))
            else:
                surf.blit(self.back, (0, 0))
            dim(surf, 200)
        else:
            backdrop(surf, 205)
        sk = SK.use("priest")
        g = self.god
        col = tuple(g.get("color", (220, 200, 160)))
        cx = wide_layout(surf)[0] // 2
        # знак бога: сияние его цвета, медальон, вымпел
        pulse = 0.5 + 0.5 * math.sin(self.t * 2.2)
        glow = pygame.Surface((240, 240), pygame.SRCALPHA)
        for k in range(8):                                    # мягкое сияние: круги накладываются с прозрачностью
            ring = pygame.Surface((240, 240), pygame.SRCALPHA)
            pygame.draw.circle(ring, (*col, int(14 + 10 * pulse)), (120, 120), 62 + k * 7)
            glow.blit(ring, (0, 0))
        surf.blit(glow, (cx - 120, 150 - 120))
        sk.badge(surf, (cx, 150), 62, "", col)
        icon = cardart.icon(f"god_{g['id']}", 96)
        if icon is not None:
            surf.blit(icon, (cx - icon.get_width() // 2, 150 - icon.get_height() // 2))
        else:
            sk.text(surf, g["name"][0], (cx, 150), 56, (255, 250, 235), center=True, title=True)
        sk.text(surf, g["name"], (cx, 238), 38, col, center=True, title=True)
        sk.text(surf, g.get("title", "").capitalize(), (cx, 274), 17, sk.p["dim"], center=True)
        lv = f"Уровень {self.level}"                    # лента уровня
        w = sk.size(lv, 20, True)[0] + 60
        rr = pygame.Rect(cx - w // 2, 296, w, 34)
        sk.ribbon(surf, rr, "")
        sk.text(surf, lv, rr.center, 20, (255, 246, 220), center=True, title=True)
        sk.text(surf, f"Бог вырос: числа его действий +{self.level}. Выберите ауру — она действует в каждом бою, "
                      "пока стоит его статуя.", (cx, 350), 15, sk.p["text"], center=True)
        took = self.taken()
        if took:
            sk.text(surf, "Уже есть: " + " · ".join(took), (cx, 374), 14, col, center=True)
        # ауры — крупные плашки цвета бога
        n = len(self.options)
        pw, ph, gap = 430, 190, 50
        x0 = cx - (n * pw + (n - 1) * gap) // 2
        self.rects = []
        for i, (val, head, desc) in enumerate(self.options):
            r = pygame.Rect(x0 + i * (pw + gap), 410, pw, ph)
            hot = r.collidepoint(self.mouse)
            if hot:
                pygame.draw.rect(surf, col, r.inflate(14, 14), 4, border_radius=18)
            sk.panel(surf, r, 246, accent=True)
            band = pygame.Rect(r.x + 10, r.y + 10, r.w - 20, 50)
            bs = pygame.Surface(band.size, pygame.SRCALPHA)
            bs.fill((*col, 70 if hot else 45))
            surf.blit(bs, band.topleft)
            pygame.draw.rect(surf, col, band, 2, border_radius=6)
            name = head.split(":", 1)[-1].strip()
            sk.text(surf, name, band.center, 24, (255, 250, 235), center=True, title=True)
            sk.text(surf, "аура", (band.right - 30, band.y - 2), 11, col, center=True)
            text = desc[:1].upper() + desc[1:] + "."
            for k, ln in enumerate(sk_wrap(sk, text, 17, pw - 50)[:5]):
                sk.text(surf, ln, (r.centerx, r.y + 84 + k * 26), 17, sk.p["text"], center=True)
            key = pygame.Rect(0, 0, 34, 34)
            key.center = (r.centerx, r.bottom - 26)
            sk.badge(surf, key.center, 15, "", col if hot else (130, 120, 110))
            sk.text(surf, str(i + 1), key.center, 17, (255, 250, 235), center=True, title=True)
            self.rects.append((r, val))
        sk.text(surf, "Клик или клавиша с номером — выбрать", (cx, T.SCREEN_H - 30), 13, sk.p["dim"], center=True)


class ChestScreen(ChoiceScreen):
    """Open a map chest, then take one of its cards."""

    def __init__(self, game, offer):
        run = game.run
        bg = chapter_art(run, "camp") or "camp_swamp"
        first = 3 if bg.endswith("_forge") else 0
        self.variant = first + run.rng.randrange(3)
        self.open_time = None
        self.chest_rect = None
        super().__init__(game, "Сундук", "", [("", card, card) for card in offer], self.take,
                         skip=game.to_map, bg=bg)

    def take(self, card):
        if self.game.run.take(card):
            self.game.to_map(f"Из сундука · {card.name}")

    def update(self, dt):
        super().update(dt)
        if self.open_time is not None:
            self.open_time = min(1.0, self.open_time + dt)

    def handle(self, ev):
        if self.open_time is not None and self.open_time >= .78:
            super().handle(ev)
        elif ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif self.open_time is None and (
            ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
            and self.chest_rect and self.chest_rect.collidepoint(ev.pos)
            or ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE)
        ):
            self.open_time = 0.0
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.open_pause()

    def draw(self, surf):
        width, height = wide_layout(surf)
        if self.scenery:
            self.scenery.draw(surf, self.bg, self.mouse, bare=True)
            dx, dy = self.scenery.ground_offset
        else:
            backdrop(surf, 40, self.bg, full=True)
            dx, dy = 0, 0
        style = map_style.for_run(self.game.run)
        time = self.open_time
        ready = time is not None and time >= .78
        hint = "Щёлкните по сундуку, чтобы открыть" if time is None else (
            "Выберите одну карту" if self.options else "Сундук пуст")
        _stop_title(surf, style, self.title, hint)
        cx, floor = round(width / 2 + dx), round(height - 114 + dy)
        chest_w = min(502, width // 2)
        closed = chest_image(self.variant, "closed", chest_w)
        opened = chest_image(self.variant, "open", chest_w)
        sprite = closed if time is None or time < .12 else opened
        chest = sprite.get_rect(midbottom=(cx, floor))
        self.chest_rect = closed.get_bounding_rect().move(chest.topleft)
        shadow = pygame.Surface((chest_w, 32), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (7, 9, 11, 116), shadow.get_rect())
        surf.blit(shadow, shadow.get_rect(center=(cx, floor - 4)))
        hinge = round(opened.get_height() * .51)
        if sprite is opened and time < .38:
            portion = (time - .12) / .26
            lid = opened.subsurface((0, 0, opened.get_width(), hinge))
            lid = pygame.transform.smoothscale(lid, (lid.get_width(), max(1, round(hinge * portion))))
            surf.blit(lid, (chest.x, chest.y + hinge - lid.get_height()))
            surf.blit(opened, (chest.x, chest.y + hinge), (0, hinge, chest.w, chest.h - hinge))
        else:
            surf.blit(sprite, chest)

        self.rects = []
        self.skip_rect = None
        if time is not None and time >= .37:
            t = min(1.0, (time - .37) / .41)
            ease = 1 - (1 - t) ** 3
            cw, ch = 192, 280
            for i, (_, card, value) in enumerate(self.options):
                slot = i - (len(self.options) - 1) / 2
                rect = pygame.Rect(0, 0, round(38 + (cw - 38) * ease), round(56 + (ch - 56) * ease))
                rect.center = (round(cx + slot * (33 + 182 * ease)),
                               round((chest.y + hinge) * (1 - ease) + (280 + 13 * abs(slot) + dy) * ease))
                CF.blit_card(surf, rect, card, hot=ready and rect.collidepoint(self.mouse),
                             alpha=round(85 + 170 * ease))
                if ready:
                    self.rects.append((rect, value))
            if not ready and t < .4:
                edge = hinge + round(chest.h * .12)
                surf.blit(opened, (chest.x, chest.y + edge), (0, edge, chest.w, chest.h - edge))
        if ready:
            self.skip_rect = pygame.Rect(width // 2 - 103, height - 78, 206, 44)
            button(surf, self.skip_rect, "Пропустить (Esc)" if self.options else "Уйти (Esc)",
                   self.mouse, accent=style.trim)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)
