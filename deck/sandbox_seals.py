"""Отладочный экран печатей полигона.

Слева — уникальные карты текущей колоды, справа — все печати из
`deck.card_seals.SEALS`. Печать ставится в два клика: выбрать печать,
затем карту. В полигоне разрешена установка на любую не-токен карту,
даже без прозрения и без проверки совместимости.
"""
import copy

import pygame

from ui import theme as T

from . import card_seals
from . import model as M
from . import seal_art
from .ui import backdrop, button, wide_layout

KIND_NAME = {"simple": "простая", "conditional": "условная", "special": "особая"}
DIM_TEXT = (112, 102, 88)
WARN = (205, 136, 112)


def short(s, n):
    s = str(s)
    return s if len(s) <= n else s[:max(1, n - 1)].rstrip() + "…"


class _DebugCard:
    """Обёртка для card_seals.compatible: полигон игнорирует гейт прозрения."""

    def __init__(self, card):
        self._card = card

    @property
    def tier(self):
        return max(1, self._card.tier)

    @property
    def base(self):
        base = self._card.base
        if not base.get("no_insight"):
            return base
        base = dict(base)
        base.pop("no_insight", None)
        return base

    def __getattr__(self, name):
        return getattr(self._card, name)


class SandboxSealScreen:
    """Редактор печатей: карты полигона слева, все печати справа."""

    def __init__(self, parent):
        self.parent = parent
        self.game = parent.game
        self.data = parent.data
        self.defs = self.data["cards"]["cards"]
        self.seals = card_seals.SEALS
        self.seal_ids = list(self.seals)
        self.sel_seal = None
        self.sel_cid = None
        self.card_rects = []
        self.seal_rects = []
        self.buttons = []
        self.cards_rect = pygame.Rect(0, 0, 0, 0)
        self.mouse = (0, 0)
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.max_scroll = 0
        self.toast = None
        self.toast_t = 0.0
        self.W = T.SCREEN_W
        self._compat_cache = {}

    def say(self, text, sec=2.0):
        self.toast = text
        self.toast_t = sec

    def deck_cards(self):
        """Уникальные карты текущей колоды; объекты живут на родительском экране."""
        cache = getattr(self.parent, "seal_cards", None)
        if cache is None:
            cache = {}
            self.parent.seal_cards = cache
        cards, seen = [], set()
        for cid in self.parent.deck:
            if cid in seen or cid not in self.defs:
                continue
            seen.add(cid)
            card = cache.get(cid)
            if card is None:
                card = cache[cid] = M.Card(cid, self.defs)
            cards.append(card)
        return cards

    def selected_card(self):
        if self.sel_cid is None:
            return None
        return next((c for c in self.deck_cards() if c.cid == self.sel_cid), None)

    def can_seal(self, card):
        """Полигон: любая не-токен карта, без требования прозрения."""
        return card is not None and card.category != "token" and not card.cid.startswith("t_")

    def compatible(self, card, sid):
        """Совместимость по правилам печатей, но без гейта прозрения и без текущей печати."""
        if card is None or sid not in card_seals.SEALS:
            return False
        key = (card.uid, sid)
        if key not in self._compat_cache:
            probe = copy.copy(card)
            probe.seal = None
            probe._d = None
            self._compat_cache[key] = card_seals.compatible(_DebugCard(probe), sid)
        return self._compat_cache[key]

    def select_seal(self, sid):
        if sid not in card_seals.SEALS:
            return
        self.sel_seal = None if self.sel_seal == sid else sid

    def set_seal(self, card, sid):
        if sid not in card_seals.SEALS:
            return False
        if not self.can_seal(card):
            self.say("На токены печать не ставится")
            return False
        name = card.base.get("name", card.cid)
        card.seal = sid
        card._d = None
        self.sel_cid = card.cid
        self.say(f"«{name}»: печать «{card_seals.label(sid)}»")
        return True

    def clear_seal(self, card=None):
        card = card if card is not None else self.selected_card()
        if card is None:
            self.say("Сначала выбери карту")
            return False
        if not card.seal:
            self.say("У выбранной карты нет печати")
            return False
        was = card_seals.label(card.seal)
        name = card.base.get("name", card.cid)
        card.seal = None
        card._d = None
        self.say(f"«{name}»: печать «{was}» снята")
        return True

    def pick_card(self, card):
        self.sel_cid = card.cid
        if self.sel_seal:
            self.set_seal(card, self.sel_seal)

    def back(self):
        self.game.scene = self.parent

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t -= dt
            if self.toast_t <= 0:
                self.toast = None
        if abs(self.scroll_target - self.scroll) < 0.35:
            self.scroll = self.scroll_target
        else:
            self.scroll += (self.scroll_target - self.scroll) * min(1.0, dt * 18)

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            if self.cards_rect.collidepoint(self.mouse):
                self.scroll_target -= ev.y * 70
                self.scroll_target = max(0.0, min(self.scroll_target, float(self.max_scroll)))
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, action in self.buttons:
                if not r.collidepoint(ev.pos):
                    continue
                if action == "back":
                    self.back()
                elif action == "clear":
                    self.clear_seal()
                return
            for r, sid in self.seal_rects:
                if r.collidepoint(ev.pos):
                    self.select_seal(sid)
                    return
            for r, card in self.card_rects:
                if r.collidepoint(ev.pos):
                    self.pick_card(card)
                    return
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.back()

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        self.W = sw
        self.buttons = []
        backdrop(surf, 208, full=True)
        T.text(surf, "Печати полигона", (sw // 2, 24), 30, T.AMBER, True, center=True)
        T.text(surf, "Выбери печать справа, затем карту слева · в полигоне печать ставится даже без прозрения",
               (sw // 2, 58), 13, T.TEXT_DIM, center=True)

        top, bottom = 92, sh - 120
        left_w = min(430, max(340, int(sw * 0.32)))
        left = pygame.Rect(30, top, left_w, bottom - top)
        right = pygame.Rect(left.right + 16, top, sw - left.right - 46, bottom - top)
        self._draw_cards(surf, left)
        self._draw_seals(surf, right)
        self._draw_bottom(surf, sw, sh)
        if self.toast:
            tw = T.font(17, True).size(self.toast)[0] + 44
            r = pygame.Rect(sw // 2 - tw // 2, sh - 112, tw, 36)
            T.frame(surf, r, 244, accent=T.AMBER, fill=(38, 30, 20))
            T.text(surf, self.toast, r.center, 17, T.TEXT, True, center=True)

    def _draw_cards(self, surf, r):
        T.frame(surf, r, 236, accent=T.PANEL_EDGE, fill=(24, 20, 16))
        cards = self.deck_cards()
        T.text(surf, f"Карты полигона · {len(cards)}", (r.x + 16, r.y + 10), 18, T.TEXT, True)
        T.text(surf, "по одной на cid · текущая печать", (r.x + 16, r.y + 34), 11, T.TEXT_DIM)

        view = pygame.Rect(r.x + 12, r.y + 56, r.w - 24, r.h - 66)
        self.cards_rect = view
        if not cards:
            self.card_rects = []
            self.max_scroll = 0
            T.text(surf, "Колода пуста — вернись и добавь карты", view.center, 14, T.TEXT_DIM, center=True)
            return

        row_h, gap = 40, 4
        rows_visible = max(1, view.h // (row_h + gap))
        two_cols = len(cards) > rows_visible
        per_col = (len(cards) + 1) // 2 if two_cols else len(cards)
        cols = 2 if two_cols else 1
        total = per_col * (row_h + gap) - gap
        self.max_scroll = max(0, total - view.h)
        self.scroll_target = max(0.0, min(self.scroll_target, float(self.max_scroll)))
        self.scroll = max(0.0, min(self.scroll, float(self.max_scroll)))
        col_w = (view.w - gap) // cols if cols == 2 else view.w
        offset = int(self.scroll)

        self.card_rects = []
        surf.set_clip(view)
        for i, card in enumerate(cards):
            col, row = divmod(i, per_col)
            if col >= cols:
                break
            cr = pygame.Rect(view.x + col * (col_w + gap), view.y + row * (row_h + gap) - offset,
                             col_w, row_h)
            if cr.bottom < view.y or cr.top > view.bottom:
                continue
            selected = card.cid == self.sel_cid
            hot = cr.collidepoint(self.mouse)
            token = not self.can_seal(card)
            if selected:
                accent, fill = T.SELECT, (42, 33, 21)
            elif hot:
                accent, fill = T.AMBER_DIM, (32, 25, 19)
            elif card.seal:
                accent, fill = T.AMBER, (27, 22, 17)
            else:
                accent, fill = T.PANEL_EDGE, (22, 18, 14)
            if token:
                accent = T.PANEL_EDGE
            T.frame(surf, cr, 226, accent=accent, fill=fill)
            name_col = DIM_TEXT if token else T.TEXT
            T.text(surf, short(card.name, max(8, (col_w - 16) // 7)),
                   (cr.x + 8, cr.y + 4), 13, name_col, True)
            seal_col = DIM_TEXT if token else (T.AMBER if card.seal else T.TEXT_DIM)
            seal_label = card_seals.label(card.seal) if card.seal else "—"
            T.text(surf, short(f"Печать: {seal_label}", max(8, (col_w - 16) // 6)),
                   (cr.x + 8, cr.y + 22), 10, seal_col)
            self.card_rects.append((cr, card))
        surf.set_clip(None)
        self._scrollbar(surf, view)

    def _scrollbar(self, surf, view):
        if self.max_scroll <= 0:
            return
        track = pygame.Rect(view.right - 3, view.y, 4, view.h)
        pygame.draw.rect(surf, (18, 15, 12), track, border_radius=2)
        frac = view.h / max(1, view.h + self.max_scroll)
        thumb_h = max(24, int(view.h * frac))
        y = view.y + int((view.h - thumb_h) * (self.scroll / max(1, self.max_scroll)))
        pygame.draw.rect(surf, T.AMBER_DIM, pygame.Rect(track.x, y, track.w, thumb_h), border_radius=2)

    def _draw_seals(self, surf, r):
        T.frame(surf, r, 236, accent=T.PANEL_EDGE, fill=(24, 20, 16))
        T.text(surf, f"Все печати · {len(self.seal_ids)}", (r.x + 16, r.y + 10), 18, T.TEXT, True)
        T.text(surf, "класс и текст · приглушённые в бою не сработают",
               (r.x + 16, r.y + 34), 11, T.TEXT_DIM)

        card = self.selected_card()
        cols = 3
        rows = (len(self.seal_ids) + cols - 1) // cols
        gap = 8
        tile_w = (r.w - 24 - (cols - 1) * gap) // cols
        avail = r.h - 58
        tile_h = (avail - (rows - 1) * gap) // max(1, rows)
        self.seal_rects = []
        for i, sid in enumerate(self.seal_ids):
            info = card_seals.SEALS[sid]
            col, row = divmod(i, rows)
            tr = pygame.Rect(r.x + 12 + col * (tile_w + gap), r.y + 50 + row * (tile_h + gap),
                             tile_w, tile_h)
            compat = self.compatible(card, sid) if card is not None else None
            implemented = bool(info.get("implemented"))
            dimmed = not implemented or (card is not None and not compat)
            if sid == self.sel_seal:
                accent, fill = T.SELECT, (48, 38, 20)
            elif dimmed:
                accent, fill = T.PANEL_EDGE, (19, 16, 13)
            elif compat:
                accent, fill = T.HEAL, (25, 32, 23)
            else:
                accent, fill = T.PANEL_EDGE, (23, 19, 15)
            if not dimmed and tr.collidepoint(self.mouse):
                accent = T.AMBER if sid != self.sel_seal else T.SELECT
            T.frame(surf, tr, 228, accent=accent, fill=fill)

            name_col = T.TEXT if sid == self.sel_seal else (DIM_TEXT if dimmed else T.TEXT)
            kind = KIND_NAME.get(info["kind"], info["kind"])
            T.text(surf, short(info["name"], max(8, (tile_w - 86) // 8)),
                   (tr.x + 9, tr.y + 5), 14, name_col, True)
            T.text(surf, kind, (tr.right - 9 - T.font(10).size(kind)[0], tr.y + 8), 10,
                   DIM_TEXT if dimmed else T.AMBER_DIM)
            wax = seal_art.icon(sid, 42)
            text_w = max(60, tile_w - (70 if wax is not None else 18))
            for j, line in enumerate(T.wrap(info["text"], 10, text_w)[:4]):
                T.text(surf, line, (tr.x + 9, tr.y + 23 + j * 12), 10,
                       DIM_TEXT if dimmed else T.TEXT_DIM)
            if wax is not None:
                surf.blit(wax, wax.get_rect(center=(tr.right - 29, tr.centery + 3)))

            note, note_col = "", 0
            if not implemented:
                note, note_col = "в бою не сработает", WARN
            elif card is not None and not compat:
                note, note_col = "в бою не сработает", WARN
            elif card is not None and card.seal == sid:
                note, note_col = "уже стоит", T.SELECT
            elif card is not None:
                note, note_col = "совместима", T.HEAL
            if note:
                T.text(surf, note, (tr.x + 9, tr.bottom - 15), 10, note_col)
            self.seal_rects.append((tr, sid))

    def _draw_bottom(self, surf, sw, sh):
        card = self.selected_card()
        back = pygame.Rect(30, sh - 58, 160, 42)
        clear = pygame.Rect(206, sh - 58, 220, 42)
        button(surf, back, "Назад (Esc)", self.mouse)
        button(surf, clear, "Снять печать", self.mouse, on=bool(card and card.seal))
        self.buttons = [(back, "back"), (clear, "clear")]
        if card is None:
            info = "Карта не выбрана"
        else:
            seal = card_seals.label(card.seal) if card.seal else "—"
            info = f"Карта: {short(card.name, 26)} · Печать: {seal}"
        T.text(surf, info, (444, sh - 46), 14, T.TEXT if card else T.TEXT_DIM)
