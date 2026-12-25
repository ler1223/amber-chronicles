"""Окна торговца: выбор карты для копии и предпросмотр слияния."""
from math import ceil

import pygame

from ui import theme as T
from .panels import (
    DIM,
    GOLD,
    GREEN,
    PAPER,
    button,
    draw_face,
    frame,
    lines,
)


def _shade(surf, rect=None, alpha=215):
    target = surf.native if hasattr(surf, "native") else surf
    if rect is None:
        area = target.get_rect()
    else:
        area = surf.rect(rect) if hasattr(surf, "rect") else pygame.Rect(rect)
        area = area.clip(target.get_rect())
    if area.w <= 0 or area.h <= 0:
        return
    veil = pygame.Surface(area.size, pygame.SRCALPHA)
    veil.fill((7, 5, 4, alpha))
    target.blit(veil, area)


def _fit(text, size, width):
    if T.font(size).size(text)[0] <= width:
        return text
    while text and T.font(size).size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


class CardPicker:
    """Сетка карт с ценой и подтверждением; используется для копии и слияния."""

    def __init__(self, title, subtitle, cards, *, price_fn=None, why_fn=None, confirm_word="Выбрать",
                 immediate=False, blocked_click=True, kind=""):
        self.title, self.subtitle = title, subtitle
        self.cards = list(cards)
        self.price_fn, self.why_fn = price_fn, why_fn
        self.confirm_word = confirm_word
        self.immediate = immediate
        self.blocked_click = blocked_click
        self.kind = kind
        self.entries = []
        for card in self.cards:
            price = price_fn(card) if price_fn else None
            why = why_fn(card) if why_fn else None
            self.entries.append((card, price, why))
        self.page = 0
        self.selected = None
        self.msg = ""
        self.mouse = (0, 0)
        self.rects = {}
        self.cells = []
        self.w = 1280
        self.relayout(1280)

    def relayout(self, width):
        self.w = width
        self.panel = pygame.Rect(max(20, (width - 1160) // 2), 78, min(1160, width - 40), 644)
        self.grid = pygame.Rect(self.panel.x + 18, self.panel.y + 74, self.panel.w - 36, 486)
        self.cols = max(5, min(8, (self.grid.w + 10) // 150))
        self.rows = 2
        self.per_page = self.cols * self.rows
        self.pages = max(1, ceil(len(self.cards) / self.per_page))
        self.page = max(0, min(self.page, self.pages - 1))
        gap = 10
        cw = (self.grid.w - gap * (self.cols - 1)) // self.cols
        ch = (self.grid.h - gap * (self.rows - 1)) // self.rows
        self.cells = []
        start = self.page * self.per_page
        for n in range(self.per_page):
            idx = start + n
            if idx >= len(self.entries):
                break
            row, col = divmod(n, self.cols)
            cell = pygame.Rect(self.grid.x + col * (cw + gap), self.grid.y + row * (ch + gap), cw, ch)
            face_w = min(cw - 4, max(60, round((ch - 30) / 1.5)))
            face_h = round(face_w * 1.5)
            face = pygame.Rect(0, 0, face_w, face_h)
            face.midtop = (cell.centerx, cell.y + 2)
            self.cells.append((cell, face, idx, *self.entries[idx]))
        self.rects = {}
        self.confirm_rect = pygame.Rect(self.panel.right - 250, self.panel.bottom - 58, 226, 42)
        self.cancel_rect = pygame.Rect(self.panel.right - 500, self.panel.bottom - 58, 236, 42)
        if not self.immediate:
            self.rects["confirm"] = self.confirm_rect
        self.rects["cancel"] = self.cancel_rect
        if self.pages > 1:
            self.rects["prev"] = pygame.Rect(self.panel.x + 18, self.panel.bottom - 58, 44, 42)
            self.rects["next"] = pygame.Rect(self.panel.x + 68, self.panel.bottom - 58, 44, 42)

    def card_at(self, pos):
        for cell, _face, idx, _card, _price, _why in self.cells:
            if cell.collidepoint(pos):
                return idx
        return None

    def _turn(self, delta):
        if self.pages > 1:
            self.page = max(0, min(self.pages - 1, self.page + delta))
            self.relayout(self.w)

    def handle(self, ev, mouse):
        self.mouse = mouse
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                return ("cancel", None)
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if not self.immediate and self.selected is not None:
                    return ("confirm", self.entries[self.selected][0])
                return None
            if ev.key in (pygame.K_LEFT, pygame.K_PAGEUP):
                self._turn(-1)
            elif ev.key in (pygame.K_RIGHT, pygame.K_PAGEDOWN):
                self._turn(1)
            return None
        if ev.type == pygame.MOUSEWHEEL:
            self._turn(-1 if ev.y > 0 else 1)
            return None
        if ev.type != pygame.MOUSEBUTTONDOWN:
            return None
        if ev.button == 3:
            idx = self.card_at(mouse)
            if idx is not None:
                return ("inspect", self.entries[idx][0])
            return ("cancel", None)
        if ev.button != 1:
            return None
        if self.rects.get("cancel") and self.rects["cancel"].collidepoint(mouse):
            return ("cancel", None)
        if not self.immediate and self.rects.get("confirm") and self.rects["confirm"].collidepoint(mouse):
            if self.selected is not None:
                return ("confirm", self.entries[self.selected][0])
            return None
        if self.rects.get("prev") and self.rects["prev"].collidepoint(mouse):
            self._turn(-1)
            return None
        if self.rects.get("next") and self.rects["next"].collidepoint(mouse):
            self._turn(1)
            return None
        idx = self.card_at(mouse)
        if idx is None:
            return None
        card, _price, why = self.entries[idx]
        if self.immediate:
            if why and self.blocked_click:
                self.msg = why
                return None
            return ("pick", card)
        if why:
            self.msg = why
            return None
        self.selected = idx
        self.msg = ""
        return None

    def draw(self, surf, mouse):
        self.mouse = mouse
        _shade(surf, None, 215)
        frame(surf, self.panel)
        T.text(surf, self.title, (self.panel.x + 24, self.panel.y + 14), 26, GOLD, True)
        T.text(surf, _fit(self.subtitle, 15, self.panel.w - 48), (self.panel.x + 24, self.panel.y + 46), 15, PAPER)
        hovered = None
        for cell, face, idx, card, price, why in self.cells:
            hot = cell.collidepoint(mouse)
            selected = idx == self.selected
            if hot:
                hovered = (card, price, why)
            draw_face(surf, face, card)
            if why:
                _shade(surf, face, 150)
            if selected:
                pygame.draw.rect(surf, GREEN, face.inflate(6, 6), 3, border_radius=5)
            elif hot:
                pygame.draw.rect(surf, GOLD, face.inflate(4, 4), 2, border_radius=5)
            label_y = cell.bottom - 21
            if why:
                T.text(surf, _fit(why, 11, cell.w - 4), (cell.centerx, label_y), 11, (222, 178, 132), center=True)
            elif price is not None:
                T.text(surf, f"{price} зол.", (cell.centerx, label_y), 15,
                       GREEN if not selected else GOLD, True, center=True)
        if self.pages > 1:
            button(surf, self.rects["prev"], "‹", self.rects["prev"].collidepoint(mouse),
                   on=self.page > 0, size=20)
            button(surf, self.rects["next"], "›", self.rects["next"].collidepoint(mouse),
                   on=self.page < self.pages - 1, size=20)
            T.text(surf, f"{self.page + 1} / {self.pages}", (self.panel.x + 124, self.panel.bottom - 46),
                   15, PAPER, True)
        if hovered is not None:
            card, price, why = hovered
            info = f"«{card.name}»"
            if why:
                info += f" · {why}"
            elif price is not None:
                info += f" · {price} золота"
        else:
            info = self.msg or self.subtitle
        info_x = self.panel.x + (182 if self.pages > 1 else 24)
        info_w = max(80, self.cancel_rect.x - 12 - info_x)
        T.text(surf, _fit(info, 15, info_w), (info_x, self.panel.bottom - 42),
               15, GOLD if self.msg else PAPER)
        button(surf, self.cancel_rect, "Отмена · Esc", self.cancel_rect.collidepoint(mouse), size=16)
        if not self.immediate:
            on = self.selected is not None
            label = self.confirm_word
            if on:
                price = self.entries[self.selected][1]
                if price is not None:
                    label += f" · {price} зол."
            button(surf, self.confirm_rect, label, on and self.confirm_rect.collidepoint(mouse),
                   on=on, size=16)


class FusionDialog:
    """Предпросмотр результата слияния с подтверждением или отказом."""

    def __init__(self, host, partner, *, preview=None, why=None, kind="service", cost=0, gold=0,
                 host_marks=(), partner_marks=(), title="Слияние", subtitle="", note=""):
        self.host, self.partner = host, partner
        self.preview = preview
        self.blocked = why
        self.kind = kind
        self.cost = int(cost or 0)
        self.gold = int(gold or 0)
        self.host_marks = tuple(host_marks or ())
        self.partner_marks = tuple(partner_marks or ())
        self.title = title
        self.subtitle = subtitle
        self.note = note
        self.mouse = (0, 0)
        self.rects = {}
        self.w = 1280
        self.relayout(1280)

    @property
    def reason(self):
        if self.blocked:
            return self.blocked
        if self.cost and self.gold < self.cost:
            return f"Не хватает золота: нужно {self.cost}, есть {self.gold}"
        return None

    @property
    def allowed(self):
        return self.preview is not None and self.reason is None

    def relayout(self, width):
        self.w = width
        self.panel = pygame.Rect(max(20, (width - 1080) // 2), 104, min(1080, width - 40), 592)
        p = self.panel
        self.result_rect = pygame.Rect(p.x + 42, p.y + 112, 204, 306)
        self.host_rect = pygame.Rect(p.x + 300, p.y + 86, 108, 162)
        self.partner_rect = pygame.Rect(p.x + 436, p.y + 86, 108, 162)
        self.confirm_rect = pygame.Rect(p.right - 250, p.bottom - 60, 224, 44)
        self.cancel_rect = pygame.Rect(p.right - 500, p.bottom - 60, 236, 44)
        self.rects = {"cancel": self.cancel_rect}
        if self.preview is not None:
            self.rects["confirm"] = self.confirm_rect

    def handle(self, ev, mouse):
        self.mouse = mouse
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                return "cancel"
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.allowed:
                return "confirm"
            return None
        if ev.type != pygame.MOUSEBUTTONDOWN:
            return None
        if ev.button == 3:
            return "cancel"
        if ev.button == 1:
            if self.cancel_rect.collidepoint(mouse):
                return "cancel"
            if self.preview is not None and self.confirm_rect.collidepoint(mouse) and self.allowed:
                return "confirm"
        return None

    def draw(self, surf, mouse):
        self.mouse = mouse
        _shade(surf, None, 225)
        frame(surf, self.panel)
        p = self.panel
        T.text(surf, self.title, (p.x + 42, p.y + 16), 28, GOLD, True)
        if self.subtitle:
            T.text(surf, _fit(self.subtitle, 15, p.w - 84), (p.x + 42, p.y + 50), 15, PAPER)
        T.text(surf, "Результат", (self.result_rect.x, self.result_rect.y - 22), 14, GOLD, True)
        if self.preview is not None:
            draw_face(surf, self.result_rect, self.preview, self.host_marks)
            for i, line in enumerate(T.wrap(self.preview.name, 15, self.result_rect.w + 24, True)[:2]):
                T.text(surf, line, (self.result_rect.centerx, self.result_rect.bottom + 8 + i * 18),
                       15, PAPER, True, center=True)
        else:
            frame(surf, self.result_rect)
            T.text(surf, "—", self.result_rect.center, 30, DIM, True, center=True)
        T.text(surf, "Основа", (self.host_rect.centerx, self.host_rect.y - 20), 12, GREEN, True, center=True)
        T.text(surf, "Вторая", (self.partner_rect.centerx, self.partner_rect.y - 20), 12, GOLD, True, center=True)
        draw_face(surf, self.host_rect, self.host, self.host_marks)
        draw_face(surf, self.partner_rect, self.partner, self.partner_marks)
        T.text(surf, "+", ((self.host_rect.right + self.partner_rect.x) // 2, self.host_rect.centery),
               22, GOLD, True, center=True)
        T.text(surf, _fit(self.host.name, 12, self.host_rect.w + 8),
               (self.host_rect.centerx, self.host_rect.bottom + 6), 12, PAPER, center=True)
        T.text(surf, _fit(self.partner.name, 12, self.partner_rect.w + 8),
               (self.partner_rect.centerx, self.partner_rect.bottom + 6), 12, PAPER, center=True)
        tx = p.x + 580
        tw = p.right - tx - 28
        if self.preview is not None:
            T.text(surf, _fit(self.preview.name, 22, tw), (tx, p.y + 84), 22, PAPER, True)
            lines(surf, f"Основа: «{self.host.name}»\nВторая: «{self.partner.name}»",
                  tx, p.y + 120, tw, 15, PAPER)
            notes = "Печати основы останутся на результате."
            if self.kind == "mix":
                notes += "\nВторая карта исчезнет."
            else:
                notes += "\nПечати и связи второй карты вернутся в запас."
            if self.note:
                notes += "\n" + self.note
            lines(surf, notes, tx, p.y + 186, tw, 15, DIM)
        if self.reason:
            lines(surf, self.reason, tx, p.y + 278, tw, 18, GOLD, True)
        cancel_label = "Отмена · Esc" if self.preview is not None else "Назад · Esc"
        button(surf, self.cancel_rect, cancel_label, self.cancel_rect.collidepoint(mouse), size=16)
        if self.preview is not None:
            label = "Слить"
            if self.kind == "service":
                label += f" · {self.cost} зол."
            button(surf, self.confirm_rect, label,
                   self.allowed and self.confirm_rect.collidepoint(mouse), on=self.allowed, size=16)
