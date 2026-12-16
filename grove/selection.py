"""Карта вылазок и стол с блистерами. Предметы и их зоны используют один масштаб."""
from functools import lru_cache
from math import sin
from pathlib import Path

import pygame

from deck.screens.rendering import wide_layout
from ui import theme as T
from .panels import (Page, GOLD, PAPER, GREEN, DIM, button, card_grid, draw_face,
                     frame, lines, pixel_target, compact_surface)

LANDMARKS = ((194, 210, 345, 312), (550, 176, 333, 330),
             (926, 171, 365, 354), (1324, 170, 345, 358))
PACKS = ((345, 195, 302, 430), (738, 195, 306, 430), (1131, 195, 312, 430))
SCROLL = (1548, 449, 147, 100)
CASTLE = (815, 85, 151, 87)
ART = Path(__file__).resolve().parents[1] / "assets/illustrations/hd"


@lru_cache(maxsize=2)
def background(packets, size):
    name = "grove_packets.png" if packets else "grove_trail_map.png"
    return pygame.transform.scale(pygame.image.load(str(ART / name)), size)


class Selection(Page):
    def __init__(self, game, title, lead, options, back=None, *, packets=False):
        super().__init__(game, title, lead, options, back)
        self.packets = packets
        self.edit_deck = None
        self.preview = False
        self.trinket_until = 0
        self.time = 0
        self.relayout(1280, 800)

    def relayout(self, width, height):
        self.width = width
        self.mid = width // 2
        w = max(width, round(height * 1.77))
        h = max(height, min(round(w / 2), round(height * 1.08)))
        self.scene_rect = pygame.Rect((width-w)//2, height-h, w, h)
        def place(x, y, rw, rh):
            return pygame.Rect(self.scene_rect.x + round(x*w/1774), height-h + round(y*h/887),
                               round(rw*w/1774), round(rh*h/887))
        self.regions = [place(*obj) for obj in (PACKS if self.packets else LANDMARKS)]
        self.trinket = place(*(SCROLL if self.packets else CASTLE))
        self.trials_button = pygame.Rect(width - 252, 76 if self.edit_deck else 24, 230, 44)
        self.CONFIRM = pygame.Rect(self.mid+342, 645, 222, 54)
        self.deck_button = pygame.Rect(self.mid+342, 708, 222, 38)
        self.BACK = pygame.Rect(22, 24, 136, 40)
        self.editor = pygame.Rect(width-252, 24, 230, 44)
        self.close = pygame.Rect(self.mid+380, 100, 158, 40)

    def layout(self):
        return [(r.union(self.caption(i)), i) for i, r in enumerate(self.regions)]

    def caption(self, i):
        r = pygame.Rect(0, 0, 252, 42 if self.packets else 64)
        r.center = self.regions[i].centerx, 564 if self.packets else 506
        r.x = max(6, min(r.x, self.width-r.w-6))
        return r

    def collection_faces(self, op):
        if not self.preview:
            return []
        return card_grid(op.collection, pygame.Rect(self.mid-535, 154, 1070, 520), max_width=174)

    def hit(self, pos):
        if self.preview:
            if self.close.collidepoint(pos):
                return "close"
            return next((("face", i) for i, (r, _) in enumerate(self.collection_faces(self.current()))
                         if r.collidepoint(pos)), None)
        if self.edit_deck and self.editor.collidepoint(pos):
            return "edit"
        if self.trials_button.collidepoint(pos):
            return "trials"
        if self.back and self.BACK.collidepoint(pos):
            return "back"
        if self.current().collection and self.deck_button.collidepoint(pos):
            return "deck"
        if self.CONFIRM.collidepoint(pos):
            return "confirm"
        if self.trinket.collidepoint(pos):
            return "trinket"
        return next((i for r, i in self.layout() if r.collidepoint(pos)), None)

    def handle(self, ev):
        if self.reading:
            return super().handle(ev)
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            self.cancel_pointer()
            if ev.key == pygame.K_t and not self.preview:
                self.game.open_trials(back=lambda: setattr(self.game, "scene", self))
            elif ev.key == pygame.K_e and self.edit_deck and not self.preview:
                self.edit_deck(self.index)
            elif ev.key == pygame.K_d and self.current().collection:
                self.preview = not self.preview
            elif self.preview and ev.key == pygame.K_ESCAPE:
                self.preview = False
            elif not self.preview or ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                super().handle(ev)
        elif ev.type == pygame.MOUSEWHEEL and not self.preview:
            super().handle(ev)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed_button = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed_button = self.pressed_button, None
            if key is None or key != self.hit(ev.pos):
                return
            if isinstance(key, int):
                self.select(key)
            elif key == "trinket":
                self.trinket_until = self.time + 3
            elif key == "edit":
                self.edit_deck(self.index)
            elif key == "trials":
                self.game.open_trials(back=lambda: setattr(self.game, "scene", self))
            elif key == "confirm":
                self.confirm()
            elif key == "back":
                self.back()
            elif key in ("deck", "close"):
                self.preview = not self.preview
            else:
                self.inspect()

    def update(self, dt):
        self.time += dt

    def trail(self, surf, route):
        x, y = self.mid + 350, 608
        small = getattr(self, "compact", False)
        if len(route) >= 20 and len(route) % 5 == 0:
            groups = len(route) // 5
            step, gap = (9, 16) if groups > 3 else (11, 20)
            total = groups * 4 * step + (groups - 1) * gap
            x = self.mid + 437 - total // 2
            places = []
            cursor = x
            for group in range(groups):
                for n in range(5):
                    places.append((round(cursor + n * step), y))
                cursor += 4 * step + gap
            for group in range(groups):
                start, end = group * 5, group * 5 + 5
                pygame.draw.line(surf, DIM, (places[start][0], y), (places[end - 1][0], y), 1)
            hovered = None
            for i, (kind, name) in enumerate(route):
                point = places[i]
                color = GOLD if kind == "boss" else (238, 142, 90) if kind == "elite" else GREEN
                radius = 7 if kind == "boss" else 5 if kind == "elite" else 4
                radius = max(3, radius - (1 if groups > 3 else 0))
                pygame.draw.circle(surf, (20, 36, 30), point, radius + 1)
                pygame.draw.circle(surf, color, point, radius, 0 if kind != "battle" else 2)
                if abs(self.mouse[0] - point[0]) <= 8 and abs(self.mouse[1] - point[1]) <= 12:
                    hovered = (i, kind, name)
            if hovered:
                i, kind, name = hovered
                suffix = " · страж" if kind == "boss" else " · элита" if kind == "elite" else ""
                if name.startswith("Случайная") or name.startswith("Случайный"):
                    text = f"Земля {i // 5 + 1} · {i % 5 + 1}-й бой{suffix}"
                else:
                    text = f"Земля {i // 5 + 1} · {name}{suffix}"
            else:
                text = f"{groups} земель по 5 боёв · {groups} стражей"
            T.text(surf, text, (self.mid + 437, 626), 14 if not small else 15, PAPER, center=True)
            return
        step = 208 / max(1, len(route) - 1)
        pygame.draw.line(surf, DIM, (x, y), (x + 208, y))
        for i, (kind, name) in enumerate(route):
            point = (round(x + i * step), y)
            color = GOLD if kind == "boss" else (238, 142, 90) if kind == "elite" else GREEN
            pygame.draw.circle(surf, color, point, 6 if kind == "boss" else 4)
            if abs(self.mouse[0] - point[0]) < step / 2 and abs(self.mouse[1] - y) < 14:
                text = f"{i + 1} · {name}"
                T.text(surf, text, (self.mid + 437, 630), 14 if not small else 15, PAPER, center=True)

    def draw(self, surf):
        self.compact = compact_surface(surf)
        self.relayout(*wide_layout(surf))
        target, dest = pixel_target(surf, self.scene_rect)
        target.blit(background(self.packets, dest.size), dest)
        hot = self.hit(self.mouse)
        mid = self.mid
        small = self.compact
        if self.preview:
            self.draw_preview(surf, hot)
            return
        T.text(surf, self.title, (mid, 43), 34 if not small else 36, PAPER, True, center=True, shadow=True)
        if hot == "trinket" or self.trinket_until > self.time:
            message = "Развернуть свиток" if self.packets else "Рассмотреть замок"
            if self.trinket_until > self.time:
                message = ("«У каждого костра ты можешь выбрать другую школу»"
                           if self.packets else "В окнах замка по очереди зажигаются огни.")
            frame(surf, pygame.Rect(mid-344, 78, 688, 42))
            T.text(surf, message, (mid,99), 16, PAPER, center=True)
        if self.edit_deck:
            button(surf, self.editor, "Собрать колоду · E", hot == "edit", size=17 if not small else 18)
        button(surf, self.trials_button, "Стражи · T", hot == "trials", size=17 if not small else 18)
        if self.back:
            label = "Герои · Esc" if self.back == self.game.heroes else "Назад · Esc"
            button(surf, self.BACK, label, hot == "back", size=17 if not small else 18)
        for i, option in enumerate(self.options):
            r = self.caption(i)
            active = i == self.index
            tone = GOLD if active else GREEN if hot == i else DIM
            if not self.packets:
                r.height = max(r.height, 64)
            if active or hot == i:
                x = self.regions[i].centerx
                y = self.regions[i].top - 15 + round(4*sin(self.time*4))
                pygame.draw.polygon(surf, tone, [(x-10,y-7),(x+10,y-7),(x,y+6)])
            if hot == i:
                r.y += 2 if self.pressed_button == i else -4
            T.frame(surf, r, 238, accent=tone, fill=(51,47,30) if active else (18,28,30),
                    corners=False, radius=5)
            name = option.title.split(" · ")[0]
            T.text(surf, name, (r.centerx, r.y + (15 if self.packets else 9)), 21 if small else 19,
                   tone if active else PAPER, True, center=True)
            if not self.packets:
                state = option.label.split(" · ")[-1]
                T.text(surf, f"{len(option.route)} боёв   ·   {state}", (r.centerx, r.y + 40), 17 if small else 15,
                       GREEN if option.action else DIM, center=True)
        op = self.current()
        box = pygame.Rect(mid-585, 603 if self.packets else 570, 1170, 0)
        box.height = 758-box.y
        frame(surf, box)
        left = box.x+22
        T.text(surf, op.title if self.packets else op.label, (left,box.y+13), 23 if not small else 25, GOLD, True)
        lines(surf, op.text, left, box.y+50, 870, 17 if not small else 18, PAPER)
        lines(surf, self.lead, left, 707, 880, 15 if not small else 17, GREEN)
        if op.route:
            self.trail(surf, op.route)
        button(surf, self.CONFIRM, op.button, hot == "confirm", on=bool(op.action), size=19 if not small else 21)
        if op.collection:
            button(surf, self.deck_button, "Стартовая колода · D", hot == "deck", size=16 if not small else 18)
        hint = "Выбери блистер" if self.packets else "Выбери место на карте"
        T.text(surf, hint + "   ·   ← →  выбор   ·   Enter  подтвердить",
               (mid,778), 16 if not small else 18, PAPER, center=True, shadow=True)

    def draw_preview(self, surf, hot):
        mid = self.mid
        frame(surf, pygame.Rect(mid-560, 82, 1120, 630))
        T.text(surf, "Стартовая колода    ·    Клик или Shift для осмотра", (mid-530,108), 20, GOLD, True)
        button(surf, self.close, "Закрыть · Esc", hot == "close")
        for r, (card, marks) in self.collection_faces(self.current()):
            draw_face(surf, r, card, marks, journey=self.game.journey)
        if self.reading:
            self.reading.draw(surf, self.mouse)
