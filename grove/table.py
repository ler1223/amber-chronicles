"""Стол похода: три рабочих экрана (Колода, Добыча, Герой) и вскрытие блистеров."""

from functools import lru_cache
from pathlib import Path
from math import sin, cos, ceil, pi

import pygame
from deck import cardface as CF
from deck import model as M
from deck.screens.blisters import BlisterOpeningScreen, draw_blister_pack, _blister_table
from deck.screens.rendering import wide_layout
from ui import theme as T
from .imprints import GLOBALS, SIGN_OWNER, RUNES, PAIRS, RESONANCES, decorate, seal_meta
from .panels import (
    Page,
    GroveInspector,
    SealInspector,
    seal_entries,
    GREEN,
    GOLD,
    PAPER,
    DIM,
    pixel_target,
    draw_face,
    draw_seal,
    frame,
    lines,
    compact_surface,
    seal_kind,
    wrap_text,
    draw_art_slice,
    ease_scroll,
)
from .run import SEALS, fits
from .voyage import (
    Voyage, TIERS, ART, KINDS, PRICES, SPECS, PRICE_REMOVE, CARD_PRICES, PRICE_COPY, PRICE_FUSION,
)
from .shop_ui import CardPicker, FusionDialog

COLORS = (PAPER, GREEN, (126, 190, 255), (220, 164, 255), GOLD)
ROMAN = ("I", "II", "III", "IV", "V")
TABS = dict(deck="Колода", loot="Добыча", hero="Герой")
ALIASES = {
    "bag": "deck", "wax": "deck", "seals": "deck",
    "packs": "loot", "shop": "loot", "cards": "loot",
    "book": "hero",
}
SORTS = ("Сначала сумка", "По энергии", "По редкости", "По печатям")
FILTERS = ("Все", "В колоде", "В сумке")


@lru_cache(maxsize=48)
def soft_light(size, color, strength):
    # Feathered pigment on wood, rendered at the window's native resolution.
    mask = pygame.Surface((96, 64), pygame.SRCALPHA)
    mask.fill((*color, 0))
    for i in range(16):
        pygame.draw.rect(
            mask, (*color, round(strength * (i + 1) / 16)), (i, i, 96 - 2 * i, 64 - 2 * i), border_radius=18 - i
        )
    return pygame.transform.smoothscale(mask, size)


def wash(surf, rect, color, strength=160):
    target, dest = pixel_target(surf, rect)
    target.blit(soft_light(dest.size, color, strength), dest)


def lit_card(surf, rect, chosen=False):
    wash(surf, rect.inflate(60, 70), GREEN if chosen else GOLD, 205)
    return rect.inflate(8, 12).move(0, -5)


def button(surf, rect, text, hot=False, *, on=True, size=17):
    fill = (55, 84, 65) if on and hot else (29, 49, 43) if on else (20, 27, 25)
    border = GOLD if on and hot else (111, 127, 101) if on else (72, 83, 74)
    pygame.draw.rect(surf, fill, rect, border_radius=6)
    pygame.draw.rect(surf, border, rect, 2 if hot and on else 1, border_radius=6)
    if on and hot:
        pygame.draw.line(surf, (236, 214, 154), (rect.x + 9, rect.y + 3), (rect.right - 9, rect.y + 3), 1)
    tone = GOLD if hot and on else PAPER if on else DIM
    T.text(surf, text, rect.center, size, tone, True, center=True, shadow=True)


def pack_label(surf, r, tier):
    box = pygame.Rect(0, 0, r.w - 28, 42)
    box.center = r.centerx, r.y + round(r.h * 0.85)
    T.frame(surf, box, 255, accent=COLORS[tier], fill=(32, 26, 25), corners=False)
    n, take, _ = SPECS[tier]
    T.text(surf, f"{n} КАРТ", (box.centerx, box.centery), 18, COLORS[tier], True, center=True)


def small_panel(surf, rect, fill=(24, 42, 37), border=(96, 114, 98)):
    pygame.draw.rect(surf, fill, rect, border_radius=7)
    pygame.draw.rect(surf, border, rect, 1, border_radius=7)


@lru_cache(maxsize=64)
def choice_sigil_layer(size, accent, bright):
    """Орнаментальный медальон-компас под крупной печатью или знаком героя."""
    w, h = size
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    cx, cy = w / 2, h / 2
    radius = min(w, h) * 0.49
    dim = tuple(int(c * 0.55) for c in accent)
    hi = tuple(min(255, int(c * 1.08)) for c in accent)
    line = max(1, round(radius * 0.018))
    pygame.draw.circle(surf, (*dim, 170), (round(cx), round(cy)), round(radius * 0.97), line)
    pygame.draw.circle(surf, (*hi, 225 if bright else 170), (round(cx), round(cy)),
                       round(radius * 0.86), max(1, round(radius * 0.024)))
    arc_rect = pygame.Rect(cx - radius * 0.75, cy - radius * 0.75,
                           radius * 1.5, radius * 1.5)
    for k in range(24):
        a0 = k * pi / 12 + 0.025
        pygame.draw.arc(surf, (*dim, 160), arc_rect, a0, a0 + pi / 18,
                        max(1, round(radius * 0.02)))
    for k in range(12):
        ang = k * pi / 6
        long = k % 3 == 0
        r0 = radius * (0.88 if long else 0.91)
        r1 = radius * (0.985 if long else 0.965)
        pygame.draw.line(surf, (*hi, 210 if long else 130),
                         (cx + r0 * cos(ang), cy + r0 * sin(ang)),
                         (cx + r1 * cos(ang), cy + r1 * sin(ang)),
                         max(1, round(radius * (0.026 if long else 0.016))))
    for ang in (0, pi / 2, pi, 3 * pi / 2):
        px, py = cx + radius * 0.92 * cos(ang), cy + radius * 0.92 * sin(ang)
        d = radius * 0.06
        pygame.draw.polygon(surf, (*hi, 240 if bright else 190),
                            [(px, py - d), (px + d * 0.55, py), (px, py + d), (px - d * 0.55, py)])
    for ang in (pi / 4, 3 * pi / 4, 5 * pi / 4, 7 * pi / 4):
        px, py = cx + radius * 0.74 * cos(ang), cy + radius * 0.74 * sin(ang)
        pygame.draw.circle(surf, (*hi, 170), (round(px), round(py)), max(2, round(radius * 0.018)))
    return surf


def fit_text(text, size, width):
    """Обрезает строку по ширине многоточием."""
    if T.font(size).size(text)[0] <= width:
        return text
    while text and T.font(size).size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


def wrapped_lines(surf, text, x, y, width, size, color=PAPER, bold=False, bottom=None, max_lines=None):
    """Рисует перенос строк без служебной подмены «Подробнее — Shift»."""
    wrapped = [line for p in str(text).splitlines() for line in wrap_text(surf, p, size, width, bold)]
    limit = len(wrapped) if max_lines is None else min(max_lines, len(wrapped))
    if bottom is not None:
        limit = min(limit, max(0, (bottom - y) // (size + 6)))
    shown = wrapped[:limit]
    if len(wrapped) > limit and shown:
        shown[-1] = shown[-1].rstrip(".,") + "…"
    for line in shown:
        T.text(surf, line, (x, y), size, color, bold)
        y += size + 6
    return y


class Opening(BlisterOpeningScreen):
    def __init__(self, table, index):
        self.table, self.slot = table, index
        pack = table.v.reveal(index)
        self.pack = pack
        cards = [table.game.card(item["cid"]) for item in pack["items"]]
        super().__init__(table.game, ART[pack["tier"]], cards)
        self.cards = cards
        for c, item in zip(cards, pack["items"]):
            # Редкость карты постоянна; rank остаётся уровнем экземпляра в подписи и гнёздах.
            c._d = None
            wax = tuple(item["wax"])
            if wax:
                decorate(c, c.base, set(wax))
                table.v.preview_card(c, keys=set(wax), prop={})
        self.reading = self.pressed = None
        self.fusion_dialog = None
        self.selected = set()
        self.msg = ""
        self.relayout(1280, 800)

    def relayout(self, w, h):
        self.w = w
        scale = 1.0 + min(0.32, max(0.0, (w - 1280) / 1900))
        self.pack_w = round(280 * scale)
        self.pack_h = round(394 * scale)
        self.pack_y = 198 if scale <= 1.01 else 150
        self.card_cw = 252 if w < 1500 else round(min(320, 280 * (scale + 0.1)))
        self.card_cy = 396
        n = max(1, len(self.cards))
        card_w = min(316, max(170, (w - 74 - 14 * (n - 1)) // n))
        card_h = round(card_w * 1.5)
        step = card_w + 14
        total = step * (n - 1) + card_w
        center_y = 388
        left = w // 2 - total // 2 + card_w // 2
        self.tiles = []
        for i in range(n):
            r = pygame.Rect(0, 0, card_w, card_h)
            r.center = left + i * step, center_y
            self.tiles.append(r)
        self.fan_bottom = self.tiles[0].bottom if self.tiles else center_y
        self.label_y = self.fan_bottom + 16
        self.info_y = max(624, self.label_y + 20)
        self.hint_y = self.info_y + 26
        done_y = min(716, max(686, self.hint_y + 12))
        self.done_rect = pygame.Rect(w // 2 - 156, done_y, 312, 46)
        self.quick = pygame.Rect(w - 253, 698, 230, 42)

    def _seam_light(self, release=0.0):
        rarity = max(c.rarity for c in self.cards)
        return rarity, M.CARD_RARITY_COLOR[rarity], release

    def cancel_pointer(self):
        self.grip_x = self.pressed = None

    def hit(self, pos):
        if self.done_rect.collidepoint(pos):
            return "take"
        return next((i for i, r in enumerate(self.tiles) if r.collidepoint(pos)), None)

    def update(self, dt):
        super().update(dt)
        if self.stage == "show":
            self.stage, self.t = "fan", 0.0

    def confirm_mix(self):
        try:
            cards = self.table.v.collect(self.slot, self.selected)
        except ValueError as ex:
            self.fusion_dialog.blocked = str(ex)
            return
        self.fusion_dialog = None
        self.table.after_pack(cards)
        self.table.relayout(self.w, 800)
        self.game.scene = self.table

    def handle(self, ev):
        if self.reading:
            return Page.handle(self, ev)
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if self.fusion_dialog:
            res = self.fusion_dialog.handle(ev, self.mouse)
            if res == "cancel":
                self.fusion_dialog = None
                self.msg = ""
            elif res == "confirm":
                self.confirm_mix()
            return
        if self.stage != "fan":
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                self.game.scene = self.table
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.quick.collidepoint(ev.pos):
                self.stage, self.t = "fan", 1.0
            else:
                super().handle(ev)
            return
        key = None
        if ev.type == pygame.MOUSEBUTTONDOWN:
            if ev.button == 1:
                self.pressed = self.hit(ev.pos)
            elif ev.button == 3:
                self.inspect()
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            start, self.pressed = self.pressed, None
            if start == self.hit(ev.pos) or isinstance(start, int) and self.done_rect.collidepoint(ev.pos):
                key = start
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.scene = self.table
            elif ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                self.inspect()
            elif ev.key == pygame.K_RETURN:
                key = "take"
            elif pygame.K_1 <= ev.key < pygame.K_1 + len(self.cards):
                key = ev.key - pygame.K_1
        if key == "take":
            if self.pack["kind"] == "mix" and len(self.selected) == 2:
                preview, why = self.table.v.mix_preview(self.slot, self.selected)
                chosen = sorted(self.selected)
                host, partner = self.cards[chosen[0]], self.cards[chosen[1]]
                host_marks = self.pack["items"][chosen[0]]["wax"]
                partner_marks = self.pack["items"][chosen[1]]["wax"]
                self.fusion_dialog = FusionDialog(
                    host, partner, preview=preview, why=why, kind="mix",
                    host_marks=host_marks, partner_marks=partner_marks,
                    subtitle="Алхимический блистер")
                self.fusion_dialog.relayout(self.w)
                return
            try:
                cards = self.table.v.collect(self.slot, self.selected)
            except ValueError as ex:
                self.msg = str(ex)
                return
            self.table.after_pack(cards)
            self.table.relayout(self.w, 800)
            self.game.scene = self.table
        elif isinstance(key, int):
            self.msg = ""
            if key in self.selected:
                self.selected.remove(key)
            elif len(self.selected) < self.pack["take"]:
                self.selected.add(key)
            else:
                self.msg = "Сними выбор с одной из карт"

    def inspect(self):
        i = self.hit(self.mouse)
        if isinstance(i, int) and self.pack["kind"] != "blind":
            self.reading = GroveInspector(self.game, self.cards[i], preview=self.pack["items"][i]["wax"])
            self.cancel_pointer()

    def draw(self, surf):
        w, h = wide_layout(surf)
        self.relayout(w, h)
        kind, tier = self.pack["kind"], self.pack["tier"]
        name, desc = self.table.v.pack_info(kind)
        if self.stage in ("opening", "closed"):
            super().draw(surf)
            if self.stage == "closed":
                pack_label(surf, self.pack_rect, tier)
            T.frame(surf, pygame.Rect(w // 2 - 531, 7, 1062, 104), 255, fill=(17, 33, 32), corners=False)
            min_rank = SPECS[tier][2]
            if min_rank:
                n = len(min_rank)
                word = "карта" if n == 1 else "карты" if n < 5 else "карт"
                guarantee = f"   ·   Гарантия: минимум {n} {word} ранга {ROMAN[min_rank[0] - 1]}+"
            else:
                guarantee = ""
            T.text(surf, f"{TIERS[tier]} блистер   ·   {name}", (w // 2, 34), 25, COLORS[tier], True, center=True)
            T.text(
                surf,
                f"Карт {len(self.cards)}   ·   Выбери {self.pack['take']}" + guarantee,
                (w // 2, 63),
                17,
                GOLD,
                center=True,
            )
            T.text(surf, desc, (w // 2, 89), 16, PAPER, center=True)
            button(surf, self.quick, "Открыть сразу", self.quick.collidepoint(self.mouse))
            return
        _blister_table(surf, w, h, 210)
        T.text(surf, name + "   ·   " + TIERS[tier], (w // 2, 53), 31, COLORS[tier], True, center=True)
        T.text(surf, desc, (w // 2, 103), 19, PAPER, center=True)
        hot = self.hit(self.mouse)
        for i, (rect, c, item) in enumerate(zip(self.tiles, self.cards, self.pack["items"])):
            t = min(1, max(0, (self.t - 0.045 * i) / 0.25))
            r = rect.move(0, round(46 * (1 - t) ** 2) - (13 if i in self.selected else 5 if hot == i else 0))
            if i in self.selected or hot == i:
                r = lit_card(surf, r, i in self.selected)
            if t < 0.45 or kind == "blind":
                self._back(surf, r, 1)
                if kind == "blind":
                    frame(surf, pygame.Rect(r.x, r.centery - 57, r.w, 114))
                    lines(
                        surf,
                        f"Цена {c.cost_label}\n" + " · ".join(M.tag_label(tag) for tag in c.tag_ids[:3]),
                        r.x + 9,
                        r.centery - 48,
                        r.w - 18,
                        15,
                        PAPER,
                    )
            else:
                draw_face(surf, r, c, item["wax"], journey=self.table.j)
            label = ROMAN[item["rank"] - 1]
            if i in self.selected:
                label = "В сумку  ·  " + label if not item["wax"] and kind != "pair" else label
            if kind == "pair":
                label += f" · Пара {i//2+1}" if i // 2 * 2 + 1 < len(self.cards) else " · Одна"
            if kind != "blind" and item["wax"]:
                label += " · " + seal_meta(item["wax"][0])[1]
            T.text(surf, label, (rect.centerx, self.label_y + 6), 15, COLORS[item["rank"] - 1], True, center=True)
        refund = self.table.v.opening_refund(self.pack, self.selected)
        T.text(
            surf,
            self.msg
            or f"Выбрано {len(self.selected)} из {self.pack['take']}    ·    За свободные места +{refund} золота",
            (w // 2, self.info_y),
            20,
            GOLD,
            center=True,
        )
        T.text(
            surf,
            "Клик · выбрать    Shift · осмотр    Esc · вернуться к столу",
            (w // 2, self.hint_y),
            16,
            PAPER,
            center=True,
        )
        button(surf, self.done_rect, "В сумку · Enter" if self.selected else "Обменять на золото", hot == "take")
        if self.fusion_dialog:
            self.fusion_dialog.relayout(w)
            self.fusion_dialog.draw(surf, self.mouse)
        if self.reading:
            self.reading.draw(surf, self.mouse)


@lru_cache(maxsize=1)
def brazier_art():
    return pygame.image.load(
        str(Path(__file__).resolve().parents[1] / "assets/illustrations/hd/grove_brazier.png")
    )


@lru_cache(maxsize=8)
def brazier(size):
    return pygame.transform.smoothscale(brazier_art(), (size, size))


class Table(Page):
    def __init__(self, game, tab="packs"):
        super().__init__(game, "", "", [])
        self.j = game.journey
        self.v = Voyage(self.j)
        self.s, self.r = self.v.s, self.v.r
        self.tab = ALIASES.get(tab, tab)
        if self.tab not in TABS:
            self.tab = "loot"
        self.drag = self.origin = self.grab = None
        self.undo_stack = []
        self.confirm_burn = self.confirm_leave = self.hovered = None
        self.clock = self.hover_age = self.burst = 0
        self.sort_mode = 0
        self.filter = 0
        self.grid_scroll = self.grid_target = 0.0
        self.grid_max = 0
        self.deck_scroll = self.deck_target = 0.0
        self.deck_max = 0
        self.seal_scroll = self.seal_target = 0.0
        self.seal_max = 0
        self.pack_sel = 0
        self.pack_shift = 0.0
        self.burn_scroll = 0.0
        self.offset = self.bottom = 0
        self.msg = ""
        self.selected = set()
        self.hand = []
        self.seal_key = None
        self.host = None
        self.seal_reading = None
        self.partner = None
        self.picker = None
        self.fusion_dialog = None
        self.fusion_host = None
        self._display_cards = {}
        self.card_shop_cells = []
        self.service_rects = {}
        self.slot = 0
        self.stamp = None
        self.glow = {}
        self.compact = False
        self.leave_rects = {}
        self.rects = {}
        self.controls = {}
        self.faces = []
        self.grid_cards = []
        self.deck_rows = []
        self.host_rows = []
        self.seal_tiles = []
        self.sign_tiles = []
        self.shop_cells = []
        self.burn_start = 0
        self.pressed_button = None
        self.mouse = (0, 0)
        self.relayout(1280, 800)

    @property
    def forced(self):
        return bool(self.s["choices"] or self.s["pending"])

    def cancel_pointer(self):
        super().cancel_pointer()
        self.origin = self.drag = self.grab = None

    def update(self, dt):
        self.clock += dt
        self.grid_scroll = ease_scroll(self.grid_scroll, max(0.0, min(float(self.grid_max), self.grid_target)), dt)
        self.deck_scroll = ease_scroll(self.deck_scroll, max(0.0, min(float(self.deck_max), self.deck_target)), dt)
        self.seal_scroll = ease_scroll(self.seal_scroll, max(0.0, min(float(self.seal_max), self.seal_target)), dt)
        if abs(self.grid_scroll - self.grid_target) < 0.05:
            self.grid_scroll = self.grid_target
        if abs(self.deck_scroll - self.deck_target) < 0.05:
            self.deck_scroll = self.deck_target
        if abs(self.seal_scroll - self.seal_target) < 0.05:
            self.seal_scroll = self.seal_target
        self.burn_scroll = ease_scroll(self.burn_scroll, float(self.burn_start), dt)
        self.pack_shift = ease_scroll(self.pack_shift, 0.0, dt, rate=14.0)
        if abs(self.pack_shift) < 0.02:
            self.pack_shift = 0.0
        self.burst = max(0, self.burst - dt)
        if self.stamp and self.clock >= self.stamp[2]:
            self.stamp = None
        if self.glow:
            self.glow = {uid: until for uid, until in self.glow.items() if until > self.clock}
        hot = self.hit(self.mouse)
        if hot != self.hovered or self.origin or self.reading or self.confirm_burn or self.confirm_leave:
            self.hovered, self.hover_age = hot, 0
        else:
            self.hover_age += dt

    # --- общие помощники ---

    def seal_state(self, c, key):
        """Можно ли поставить эту печать на карту. Возвращает (можно, причина)."""
        if c not in self.r.album:
            return False, "Карты нет в сумке"
        if key in self.v.keys(c):
            return False, "Эта печать уже стоит на карте"
        if not fits(c, key):
            return False, "Карта не подходит для этой печати"
        if key == "fusion":
            why = self.v.fuse_block(c)
            if why:
                return False, why
        if key in PAIRS or key == "fusion":
            if not any(other is not c for other in self.r.album):
                return False, "Нужна вторая карта"
        if key != "fusion" and len(self.j.slots(c)) >= self.v.capacity(c):
            return False, "Нет свободного гнезда — купи гнездо"
        return True, ""

    def display_card(self, cid):
        card = self._display_cards.get(cid)
        if card is None:
            card = M.Card(cid, self.r.defs, uid=0)
            self._display_cards[cid] = card
        return card

    def all_basic(self):
        return all(c.category == "basic" for c in self.r.deck)

    def draft_steps(self):
        choosing = bool(self.s["choices"])
        vault_ready = not choosing and len(self.s["vault"]) > 0
        opened = 0 if choosing else max(0, 3 - len(self.s["packs"]))
        packs_done = not choosing and not self.s["packs"]
        basics = sum(c.category == "basic" for c in self.r.deck)
        return [
            ("1. Знак героя", vault_ready, ""),
            ("2. Блистеры", packs_done, f"{opened}/3"),
            ("3. Колода", basics < 10, f"базовых {basics}"),
        ]

    def glow_card(self, c, seconds=0.75):
        if c is not None:
            self.glow[c.uid] = self.clock + seconds

    def stamp_seal(self, key, card_uid, seconds=0.75):
        self.stamp = (key, card_uid, self.clock + seconds, self.clock)

    def active_seal(self):
        if self.tab != "deck":
            return None
        if self.drag and self.drag[0] == "seal":
            return self.s["stock"][self.drag[1]]
        return self.seal_key

    @staticmethod
    def cost_key(c):
        cost = c.preview_cost if c.preview_cost is not None else c.cost
        return cost if isinstance(cost, (int, float)) else 99

    def ordered(self, cards):
        deck_uids = {c.uid for c in self.r.deck}
        album_index = {c.uid: i for i, c in enumerate(self.r.album)}
        mode = self.sort_mode
        if mode == 0:
            return sorted(cards, key=lambda c: (c.uid in deck_uids, album_index.get(c.uid, 0)))
        if mode == 1:
            return sorted(cards, key=lambda c: (self.cost_key(c), c.name))
        if mode == 2:
            return sorted(cards, key=lambda c: (-self.v.rank(c), c.name))
        return sorted(cards, key=lambda c: (-len(self.j.slots(c)), c.name))

    def grid_order(self):
        cards = list(self.r.album)
        deck_uids = {c.uid for c in self.r.deck}
        if self.filter == 1:
            cards = [c for c in cards if c.uid in deck_uids]
        elif self.filter == 2:
            cards = [c for c in cards if c.uid not in deck_uids]
        cards = self.ordered(cards)
        if self.seal_key in SEALS:
            cards = sorted(cards, key=lambda c: not self.seal_state(c, self.seal_key)[0])
        return cards

    def deck_order(self):
        return sorted(self.r.deck, key=lambda c: (self.cost_key(c), c.name, c.uid))

    def clear_hand(self):
        self.hand.clear()

    def after_pack(self, cards):
        if not self.s["packs"]:
            if self.j.phase == "draft":
                self.tab = "deck"
                self.msg = "Блистеры открыты. Замени базовые карты: выбери карту в сумке и карту в колоде — и в путь."
            else:
                self.msg = "Блистеры открыты. Новые карты ждут в «Колоде»."
            self.filter = 0
        else:
            self.msg = "В сумке · " + ", ".join(c.name for c in cards) if cards else "Карты обменены на золото"
        self.offset = 0
        self.pack_sel = 0
        self.pack_shift = 0.0
        self.grid_scroll = self.grid_target = 0.0
        self.deck_scroll = self.deck_target = 0.0
        self.seal_scroll = self.seal_target = 0.0

    # --- раскладка ---

    def control(self, key, x, y, w, label, h=32):
        self.controls[key] = label
        self.rects[key] = pygame.Rect(x, y, w, h)

    def relayout(self, width, height):
        if getattr(self, "last_width", width) != width:
            self.cancel_pointer()
        self.last_width = width
        self.w = width
        if self.host is not None and self.host not in self.r.album:
            self.host = None
        if self.partner is not None and self.partner not in self.r.album:
            self.partner = None
        if self.seal_key not in SEALS:
            self.seal_key = None
        self.rects = {}
        self.controls = {}
        self.faces = []
        self.grid_cards = []
        self.deck_rows = []
        self.host_rows = []
        self.seal_tiles = []
        self.sign_tiles = []
        self.shop_cells = []
        self.card_shop_cells = []
        self.service_rects = {}
        self.leave_rects = {
            "leave_no": pygame.Rect(width // 2 - 336, 472, 276, 52),
            "leave_yes": pygame.Rect(width // 2 + 42, 472, 306, 52),
        } if self.confirm_leave else {}
        if self.confirm_burn:
            self.rects["burn_no"] = pygame.Rect(width // 2 - 24, 510, 166, 52)
            self.rects["burn_yes"] = pygame.Rect(width // 2 + 162, 510, 223, 52)
        if self.forced:
            keys = self.s["choices"] or self.s["pending"][0]["keys"]
            n = max(1, len(keys))
            col_w = min(540, (width - 80 - 18 * (n - 1)) // n)
            total = col_w * n + 18 * (n - 1)
            x0 = (width - total) // 2
            for i, k in enumerate(keys):
                self.rects[("pick", k)] = pygame.Rect(x0 + i * (col_w + 18), 150, col_w, 498)
            self.control("take", width // 2 - 170, 662, 340, "Забрать · Enter", 48)
            return
        for i, (key, label) in enumerate(TABS.items()):
            self.control(key, 24 + i * 190, 62, 180, label, 34)
        self.control(
            "leave", width - 240, 62, 216,
            "В бой · Enter" if self.j.phase != "reward" else "К костру · Esc", 38
        )
        if self.tab == "deck":
            self.layout_deck(width)
        elif self.tab == "loot":
            self.layout_loot(width)
        else:
            self.layout_hero(width)
        if self.picker is not None:
            self.picker.relayout(width)
        if self.fusion_dialog is not None:
            self.fusion_dialog.relayout(width)

    def layout_deck(self, width):
        self.panel_w = max(290, min(410, round(width * 0.22)))
        self.panel_x = width - 20 - self.panel_w
        self.panel_y = 102
        self.panel_h = 624
        self.left_x = 24
        self.left_right = self.panel_x - 14
        self.left_w = self.left_right - self.left_x
        fx = self.left_x + 182
        for i, name in enumerate(FILTERS):
            wbtn = (52, 88, 88)[i]
            self.control(("filter", i), fx, 104, wbtn, name, 28)
            fx += wbtn + 5
        self.control("sort", fx + 4, 104, 152, SORTS[self.sort_mode], 28)
        if self.undo_stack:
            self.control("undo", self.left_right - 148, 104, 140, "Отменить · Ctrl+Z", 28)
        cards = self.grid_order()
        self.grid_cards_all = cards
        self.gap = 5
        avail = max(120, self.left_w - 14)
        self.cols, self.card_w = 1, min(176, avail)
        for c in range(1, 9):
            w = min(176, (avail - self.gap * (c - 1)) // c)
            if w >= 160:
                self.cols, self.card_w = c, w
        self.card_h = round(self.card_w * 1.5)
        self.grid_top = 138
        self.grid_view = pygame.Rect(self.left_x, self.grid_top, self.left_w, 534)
        rows = max(1, ceil(len(cards) / self.cols)) if cards else 1
        total_h = rows * self.card_h + max(0, rows - 1) * self.gap
        self.grid_max = max(0, total_h - self.grid_view.h)
        self.grid_target = max(0.0, min(float(self.grid_max), self.grid_target))
        self.grid_scroll = max(0.0, min(float(self.grid_max), self.grid_scroll))
        offset = round(self.grid_scroll)
        self.faces = []
        self.grid_cards = []
        for i, c in enumerate(cards):
            row, col = divmod(i, self.cols)
            x = self.left_x + col * (self.card_w + self.gap)
            y = self.grid_top + row * (self.card_h + self.gap) - offset
            rect = pygame.Rect(x, y, self.card_w, self.card_h)
            vis = rect.clip(self.grid_view)
            if vis.w <= 0 or vis.h <= 0:
                continue
            self.rects[("card", c.uid)] = vis
            self.faces.append((rect, c))
            self.grid_cards.append(c)
        # Правая панель: колода со скроллом и фрагментами иллюстраций
        deck = self.deck_order()
        self.row_h = 43
        self.row_step = 46
        self.thumb_w, self.thumb_h = 56, 37
        self.deck_top = 138
        self.deck_view = pygame.Rect(self.panel_x + 8, self.deck_top, self.panel_w - 24, 422)
        total_h = len(deck) * self.row_step - 3 if deck else 0
        self.deck_max = max(0, total_h - self.deck_view.h)
        self.deck_target = max(0.0, min(float(self.deck_max), self.deck_target))
        self.deck_scroll = max(0.0, min(float(self.deck_max), self.deck_scroll))
        doff = round(self.deck_scroll)
        start = max(0, doff // self.row_step)
        stop = min(len(deck), start + (self.deck_view.h + doff - start * self.row_step) // self.row_step + 2)
        for idx in range(start, stop):
            c = deck[idx]
            y = self.deck_top + idx * self.row_step - doff
            row = pygame.Rect(self.panel_x + 10, y, self.panel_w - 34, self.row_h)
            if row.bottom < self.deck_view.top or row.top > self.deck_view.bottom:
                continue
            remove = pygame.Rect(row.right - 22, y + 11, 20, 20)
            for n, mark in enumerate(self.j.slots(c)[:3]):
                cx = remove.x - 8 - n * 19
                cy = row.centery
                sr = pygame.Rect(cx - 10, cy - 10, 20, 20).clip(self.deck_view)
                if sr.w > 0 and sr.h > 0:
                    self.rects[("rowseal", c.uid, n)] = sr
            self.rects[("remove", c.uid)] = remove.clip(self.deck_view)
            self.rects[("deckrow", c.uid)] = row.clip(self.deck_view)
            self.deck_rows.append((row, c, remove))
        # Нижняя секция правой панели: запас печатей или действия карты
        self.lower_y = 566
        self.lower_h = 152
        lower_x = self.panel_x + 10
        lower_w = self.panel_w - 20
        self.lower_rect = pygame.Rect(lower_x, self.lower_y, lower_w, self.lower_h)
        if self.host:
            slots = self.j.slots(self.host)
            self.host_slots = list(enumerate(slots[:6]))
            row_h = 20 if len(slots) > 4 else 23
            y = self.lower_y + 28
            for i, mark in self.host_slots:
                full = pygame.Rect(lower_x + 4, y, lower_w - 8, row_h)
                btn_w = 72
                info = pygame.Rect(full.x, y, full.w - btn_w - 4, row_h)
                btn = pygame.Rect(full.right - btn_w, y, btn_w, row_h)
                self.host_rows.append((info, btn, i, mark["key"]))
                self.rects[("hostseal", i)] = info
                self.rects[("extract", i)] = btn
                y += row_h + 2
            socket_y = max(y + 2, self.lower_y + self.lower_h - 30)
            self.rects["socket"] = pygame.Rect(lower_x + 4, min(socket_y, self.lower_y + self.lower_h - 28), lower_w - 8, 26)
            self.rects["close_host"] = pygame.Rect(lower_x + lower_w - 26, self.lower_y + 4, 22, 22)
        else:
            stock = self.s["stock"]
            self.seal_tile_w = 78 if self.panel_w < 360 else 88
            self.seal_gap = 6
            self.seal_step = self.seal_tile_w + self.seal_gap
            self.seal_view = pygame.Rect(lower_x + 4, self.lower_y + 28, lower_w - 8, self.lower_h - 42)
            total_w = len(stock) * self.seal_step - self.seal_gap if stock else 0
            self.seal_max = max(0, total_w - self.seal_view.w)
            self.seal_target = max(0.0, min(float(self.seal_max), self.seal_target))
            self.seal_scroll = max(0.0, min(float(self.seal_max), self.seal_scroll))
            soff = round(self.seal_scroll)
            for idx, key in enumerate(stock):
                x = lower_x + 4 + idx * self.seal_step - soff
                r = pygame.Rect(x, self.seal_view.y, self.seal_tile_w, self.seal_view.h)
                vis = r.clip(self.seal_view)
                if vis.w <= 0 or vis.h <= 0:
                    continue
                self.rects[("seal", idx)] = vis
                self.seal_tiles.append((r, key, idx))
            self.seal_prev_rect = pygame.Rect(lower_x + lower_w - 54, self.lower_y + 2, 22, 22)
            self.seal_next_rect = pygame.Rect(lower_x + lower_w - 28, self.lower_y + 2, 22, 22)
            if self.seal_max > 0:
                self.rects["seal_prev"] = self.seal_prev_rect
                self.rects["seal_next"] = self.seal_next_rect
        # Нижняя строка действий
        self.action_y = 680
        self.burn_rect = pygame.Rect(self.left_right - 118, self.action_y, 118, 36)
        self.rects["burn"] = self.burn_rect
        if self.hand:
            bx = self.left_x + 122
            total = None
            try:
                total = self.v.burn_total(self.hand)
            except ValueError:
                total = None
            in_deck = self.hand[0] in self.r.deck
            if not in_deck:
                self.rects["group_add"] = pygame.Rect(bx, self.action_y, 154, 34)
                bx += 160
            elif len(self.r.deck) - len(self.hand) >= 10:
                self.rects["group_remove"] = pygame.Rect(bx, self.action_y, 146, 34)
                bx += 152
            if total is not None:
                self.rects["group_burn"] = pygame.Rect(bx, self.action_y, 180, 34)

    def layout_loot(self, width):
        draft = self.j.phase == "draft"
        self.loot_draft = draft
        self.pack_sel = max(0, min(self.pack_sel, max(0, len(self.s["packs"]) - 1)))
        if draft:
            area = pygame.Rect(24, 106, width - 48, 612)
            self.packs_area = area
            self.shop_area = None
        else:
            left_w = max(300, min(430, round(width * 0.25)))
            self.packs_area = pygame.Rect(24, 106, left_w, 612)
            shop_x = self.packs_area.right + 16
            self.shop_area = pygame.Rect(shop_x, 106, width - 20 - shop_x, 612)
        area = self.packs_area
        self.packs = len(self.s["packs"])
        if self.packs:
            avail_h = 456 if draft else 430
            avail_w = area.w - 44
            pack_h = min(avail_h, round(avail_w / 0.71))
            pack_w = round(pack_h * 0.71)
            pack_w = min(pack_w, avail_w)
            pack_h = round(pack_w / 0.71)
            self.loot_pack_rect = pygame.Rect(0, 0, pack_w, pack_h)
            self.loot_pack_rect.midtop = (area.centerx, 156)
            self.rects[("pack", self.pack_sel)] = self.loot_pack_rect
            self.pack_prev_rect = pygame.Rect(self.loot_pack_rect.x + 6, self.loot_pack_rect.centery - 20, 40, 48)
            self.pack_next_rect = pygame.Rect(self.loot_pack_rect.right - 46, self.loot_pack_rect.centery - 20, 40, 48)
            if self.packs > 1:
                self.rects["pack_prev"] = self.pack_prev_rect
                self.rects["pack_next"] = self.pack_next_rect
        else:
            self.loot_pack_rect = None
        if self.shop_area:
            self.reroll_rect = pygame.Rect(self.shop_area.right - 190, 108, 178, 30)
            self.rects["reroll"] = self.reroll_rect
            area = self.shop_area
            x0 = area.x + 116
            avail = max(120, self.reroll_rect.x - 8 - x0)
            gap = 6
            w1 = min(170, max(90, avail // 3))
            w2 = min(250, max(110, avail - gap - w1))
            self.service_rects = {
                "copy": pygame.Rect(x0, 108, w1, 30),
                "fusion": pygame.Rect(x0 + w1 + gap, 108, w2, 30),
            }
            for name, rect in self.service_rects.items():
                self.rects["service_" + name] = rect
            offers = [(i, item) for i, item in enumerate(self.s["shop"]) if item is not None]
            card_offers = [(i, item) for i, item in enumerate(self.s.get("card_shop") or []) if item is not None]
            content = pygame.Rect(area.x + 4, 148, area.w - 8, 548)
            cols = 4 if area.w >= 760 else 2
            total = len(offers) + len(card_offers)
            rows = max(1, ceil(max(1, total) / cols))
            gap = 12
            cw = (content.w - gap * (cols - 1)) // cols
            ch = (content.h - gap * (rows - 1)) // rows
            cells = []
            for n in range(total):
                row, col = divmod(n, cols)
                cells.append(pygame.Rect(content.x + col * (cw + gap), content.y + row * (ch + gap), cw, ch))
            for (idx, item), cell in zip(offers, cells):
                self.rects[("shop", idx)] = cell
                self.shop_cells.append((cell, idx, item))
            for (idx, item), cell in zip(card_offers, cells[len(offers):]):
                cid = item.get("cid") if isinstance(item, dict) else item
                if cid not in self.r.defs:
                    continue
                card = self.display_card(cid)
                self.rects[("card_shop", idx)] = cell
                self.card_shop_cells.append((cell, idx, item, card))

    def layout_hero(self, width):
        self.sign_panel_w = max(320, min(520, round(width * 0.27)))
        self.sign_panel_x = width - 20 - self.sign_panel_w
        self.sign_panel_y = 102
        self.sign_panel_h = 624
        self.sign_left_x = 24
        self.sign_right = self.sign_panel_x - 14
        self.sign_left_w = self.sign_right - self.sign_left_x
        cols = 4 if self.sign_left_w >= 1050 else 3
        keys = list(self.s["vault"])
        per_page = cols * 3
        self.sign_pages = max(1, ceil(len(keys) / per_page))
        self.sign_page = min(getattr(self, "sign_page", 0), self.sign_pages-1)
        if self.sign_pages > 1:
            self.rects["sign_page"] = pygame.Rect(self.sign_left_x+334, 99, 144, 34)
            keys = keys[self.sign_page*per_page:(self.sign_page+1)*per_page]
        rows = max(1, ceil(len(keys) / cols)) if keys else 1
        gap = 10
        top = 138
        avail_h = 588
        row_h = min(210, max(110, (avail_h - gap * (rows - 1)) // rows))
        total_h = rows * row_h + gap * (rows - 1)
        y0 = top + max(0, (avail_h - total_h) // 2)
        tw = (self.sign_left_w - gap * (cols - 1)) // cols
        for i, key in enumerate(keys):
            row, col = divmod(i, cols)
            count = min(cols, len(keys) - row * cols)
            row_w = count * tw + gap * (count - 1)
            row_x = self.sign_left_x + (self.sign_left_w - row_w) // 2
            r = pygame.Rect(row_x + col * (tw + gap), y0 + row * (row_h + gap), tw, row_h)
            self.rects[("global", key)] = r
            self.sign_tiles.append((r, key))

    # --- геометрия мыши ---

    def hit(self, pos):
        return next((k for k, r in self.rects.items() if r.collidepoint(pos)), None)

    def card_at(self, pos):
        for r, c in self.faces:
            if r.clip(self.grid_view).collidepoint(pos):
                return c
        for row, c, _ in self.deck_rows:
            if row.clip(self.deck_view).collidepoint(pos):
                return c
        return None

    def inspect(self):
        if self.tab == "deck":
            hot = self.hit(self.mouse)
            if isinstance(hot, tuple) and hot and hot[0] in ("seal", "hostseal", "rowseal"):
                if hot[0] == "seal":
                    key = self.s["stock"][hot[1]]
                    entries = seal_entries(self.j, keys=self.s["stock"])
                    self.reading = None
                    self.seal_reading = SealInspector(
                        self.game, entries, title="ПЕЧАТИ В ЗАПАСЕ",
                        subtitle=f"В запасе: {len(self.s['stock'])}", highlight=key,
                        on_pick=self._pick_stock_seal)
                    self.cancel_pointer()
                    return
                if hot[0] == "hostseal" and self.host is not None:
                    entries = seal_entries(self.j, card=self.host)
                    if entries:
                        slots = self.j.slots(self.host)
                        key = slots[hot[1]]["key"] if hot[1] < len(slots) else None
                        self.reading = None
                        self.seal_reading = SealInspector(
                            self.game, entries, title="ПЕЧАТИ", subtitle=self.host.name, card=self.host,
                            highlight=key, back_tags=True)
                        self.cancel_pointer()
                        return
                if hot[0] == "rowseal":
                    c = next((x for x in self.r.album if x.uid == hot[1]), None)
                    if c is not None:
                        entries = seal_entries(self.j, card=c)
                        slots = self.j.slots(c)
                        key = slots[hot[2]]["key"] if hot[2] < len(slots) else None
                        if entries:
                            self.reading = None
                            self.seal_reading = SealInspector(
                                self.game, entries, title="ПЕЧАТИ", subtitle=c.name, card=c,
                                highlight=key, back_tags=True)
                            self.cancel_pointer()
                            return
        c = self.card_at(self.mouse)
        if c is not None:
            # Shift по карте сначала открывает обычное описание (теги, текст, ключевые слова);
            # крупные карточки печатей открываются по T (или кнопке внизу).
            self.seal_reading = None
            self.reading = GroveInspector(self.game, c)
            self.cancel_pointer()

    def _pick_stock_seal(self, key):
        if key in self.s["stock"]:
            self.seal_key = key
            self.host = None
            self.partner = None
            self.clear_hand()
            self.filter = 0
            self.grid_scroll = self.grid_target = 0.0
            self.msg = ""
            self.relayout(self.w, 800)

    def drop_zone(self, pos):
        if self.tab != "deck":
            return None
        if self.burn_rect.collidepoint(pos):
            return ("burn", None)
        if pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h).collidepoint(pos):
            key = self.hit(pos)
            if isinstance(key, tuple) and key[0] == "deckrow":
                return ("deckrow", next((c for row, c, _ in self.deck_rows if c.uid == key[1]), None))
            return ("deck", None)
        key = self.hit(pos)
        if isinstance(key, tuple) and key[0] == "card":
            return ("card", next((c for r, c in self.faces if c.uid == key[1]), None))
        if self.grid_view.collidepoint(pos):
            return ("grid", None)
        return None

    # --- действия модели ---

    def change_tab(self, tab):
        tab = ALIASES.get(tab, tab)
        if tab not in TABS:
            return
        self.cancel_pointer()
        self.confirm_leave = None
        self.stamp = None
        self.picker = None
        self.fusion_dialog = None
        self.fusion_host = None
        self.undo_stack.clear()
        self.tab = tab
        self.clear_hand()
        self.seal_key = None
        self.host = self.partner = None
        self.selected.clear()
        self.msg = ""
        self.pack_shift = 0.0
        self.burn_scroll = 0.0
        self.grid_scroll = self.grid_target = 0.0
        self.deck_scroll = self.deck_target = 0.0
        self.seal_scroll = self.seal_target = 0.0
        self.filter = 0
        self.reading_offsets = (0, 0)
        self.slot = 0

    def move_cards(self, add=None, remove=None, swap=None):
        before = list(self.r.deck)
        if swap is not None:
            a, b = swap
            if a in self.r.deck:
                a, b = b, a
            self.v.change(a, b)
        elif add is not None:
            self.v.change(add)
        else:
            self.v.change(remove)
        self.undo_stack.append(before)
        if add is not None:
            self.glow_card(add)
            self.msg = f"«{add.name}» в колоде · {len(self.r.deck)}"
        elif remove is not None:
            self.glow_card(remove)
            self.msg = f"«{remove.name}» в сумке · {len(self.r.deck)}"
        else:
            a, b = swap
            self.glow_card(a)
            self.glow_card(b)
            self.msg = f"«{a.name}» вместо «{b.name}»"

    def add_to_deck(self, c):
        self.move_cards(add=c)

    def remove_from_deck(self, c):
        self.move_cards(remove=c)

    def swap_cards(self, a, b):
        self.move_cards(swap=(a, b))

    def toggle_hand(self, c):
        self.msg = ""
        if self.hand and (self.hand[0] in self.r.deck) != (c in self.r.deck):
            self.hand.clear()
        if c in self.hand:
            self.hand.remove(c)
        else:
            self.hand.append(c)

    def start_burn(self, cards):
        cards = list(cards)
        self.v.burn_total(cards)
        self.confirm_burn = cards
        self.burn_start = 0
        self.burn_scroll = 0.0

    def install_seal(self, card, key=None, partner=None):
        key = key or self.seal_key
        if key not in SEALS:
            return False
        if key in PAIRS or key == "fusion":
            if partner is None:
                ok, reason = self.seal_state(card, key)
                if not ok:
                    raise ValueError(reason)
                self.partner = card
                self.host = card
                self.seal_key = key
                self.msg = (
                    "Выбери вторую карту"
                    if key != "fusion"
                    else "Выбери вторую карту — результат покажу перед слиянием"
                )
                return True
            host = partner
            if key == "fusion":
                self.open_fusion_dialog(host, card, kind="rune", key=key)
                return True
            self.v.install(host, key, card)
            self.stamp_seal(key, host.uid)
            self.msg = f"{seal_kind(key)} установлена · «{SEALS[key].name}» на «{host.name}»"
            self.partner = None
            self.seal_key = None
            self.host = host
            return True
        ok, reason = self.seal_state(card, key)
        if not ok:
            raise ValueError(reason)
        self.v.install(card, key)
        self.stamp_seal(key, card.uid)
        self.msg = f"{seal_kind(key)} установлена · «{SEALS[key].name}» на «{card.name}»"
        self.host = card
        self.seal_key = None
        self.partner = None
        return True

    def open_fusion_dialog(self, host, partner, *, kind, key=None, cost=0):
        why = self.v.fuse_pair_reason(host, partner, require_album=True)
        preview = None if why else self.v.fuse_preview(host, partner)
        if preview is None and not why:
            why = "Слияние невозможно"
        subtitle = ""
        if kind == "service":
            subtitle = f"Услуга торговца · {cost} золота"
        elif kind == "rune":
            subtitle = "Руна «Слияние» · бесплатно"
        host_marks = [m for m in self.j.slots(host) if m.get("partner") != partner.uid]
        note = ""
        if host in self.r.deck and partner in self.r.deck:
            note = "Обе карты в колоде: колода уменьшится на 1."
        elif partner in self.r.deck and host not in self.r.deck:
            note = "Результат встанет в колоду на место второй карты."
        elif host in self.r.deck:
            note = "Результат останется в колоде на месте основы."
        dialog = FusionDialog(
            host, partner, preview=preview, why=why, kind=kind, cost=cost, gold=self.r.gold,
            host_marks=host_marks, partner_marks=self.j.slots(partner),
            subtitle=subtitle, note=note)
        dialog.key = key
        self.fusion_dialog = dialog
        self.fusion_dialog.relayout(self.w)
        self.msg = ""

    def confirm_fusion_dialog(self):
        dialog = self.fusion_dialog
        if dialog is None:
            return
        try:
            if dialog.kind == "rune":
                host, partner = dialog.host, dialog.partner
                self.v.install(host, "fusion", partner)
                self.stamp_seal("fusion", host.uid)
                self.msg = f"Слияние: «{partner.name}» → «{host.name}»"
                self.partner = None
                self.seal_key = None
                self.host = host
                self.fusion_dialog = None
                self.glow_card(host)
            elif dialog.kind == "service":
                host, partner = dialog.host, dialog.partner
                self.v.buy_fusion(host, partner)
                self.msg = f"Слияние · «{partner.name}» → «{host.name}» · −{PRICE_FUSION} золота"
                self.fusion_dialog = None
                self.picker = None
                self.fusion_host = None
                self.glow_card(host)
        except ValueError as ex:
            dialog.blocked = str(ex)
            dialog.gold = self.r.gold
        self.relayout(self.w, 800)

    def handle_fusion_dialog(self, ev):
        result = self.fusion_dialog.handle(ev, self.mouse)
        if result == "cancel":
            kind = self.fusion_dialog.kind
            self.fusion_dialog = None
            if kind == "rune":
                self.msg = "Выбери вторую карту — результат покажу перед слиянием"
            self.relayout(self.w, 800)
        elif result == "confirm":
            self.confirm_fusion_dialog()

    def open_copy_picker(self):
        cards = list(self.r.album)
        cards.sort(key=lambda c: (c.rarity, self.cost_key(c), c.name))
        self.picker = CardPicker(
            "Копия карты", "Копия чистая: без печатей, гнёзд и прокачки", cards,
            price_fn=self.v.copy_price, why_fn=self.v.copy_block,
            confirm_word="Скопировать", kind="copy")
        self.picker.relayout(self.w)

    def open_fusion_picker(self):
        cards = list(self.r.album)
        cards.sort(key=lambda c: (c not in self.r.deck, c.rarity, self.cost_key(c), c.name))
        self.picker = CardPicker(
            "Слияние", f"Услуга торговца · {PRICE_FUSION} золота · выбери первую карту", cards,
            why_fn=self.v.fuse_block, immediate=True, blocked_click=True, kind="fusion_host")
        self.fusion_host = None
        self.picker.relayout(self.w)

    def handle_picker(self, ev):
        result = self.picker.handle(ev, self.mouse)
        if result is None:
            return
        action, card = result
        if action == "inspect":
            self.reading = GroveInspector(self.game, card)
            return
        if action == "cancel":
            self.picker = None
            self.fusion_host = None
            self.relayout(self.w, 800)
            return
        if action == "pick":
            if self.picker.kind == "fusion_host":
                self.fusion_host = card
                rest = [c for c in self.r.album if c is not card]
                rest.sort(key=lambda c: (c not in self.r.deck, c.rarity, self.cost_key(c), c.name))
                self.picker = CardPicker(
                    "Слияние", "Выбери вторую карту — результат покажу перед подтверждением", rest,
                    why_fn=lambda c: self.v.fuse_pair_reason(card, c, require_album=True),
                    immediate=True, blocked_click=False, kind="fusion_partner")
                self.picker.relayout(self.w)
            elif self.picker.kind == "fusion_partner" and self.fusion_host is not None:
                self.open_fusion_dialog(self.fusion_host, card, kind="service", cost=PRICE_FUSION)
            return
        if action == "confirm":
            try:
                if self.picker.kind == "copy":
                    price = self.v.copy_price(card)
                    made = self.v.copy_card(card)
                    self.msg = f"Копия · «{made.name}» · −{price} золота"
                self.picker = None
                self.relayout(self.w, 800)
            except ValueError as ex:
                self.picker.msg = str(ex)

    def do(self, key):
        if key == "sign_page":
            self.sign_page = (self.sign_page+1) % self.sign_pages
        elif key in TABS or (isinstance(key, str) and key in ALIASES):
            self.change_tab(key)
        elif key == "take":
            if self.s["choices"]:
                if not self.selected:
                    raise ValueError("Выбери знак героя")
                self.v.choose_global(next(iter(self.selected)))
                self.msg = "Знак героя выбран. Открой три блистера и собери колоду."
            else:
                self.v.take_seals(sorted(self.selected))
                self.msg = "Награда получена"
            self.selected.clear()
        elif key == "leave":
            if self.j.phase == "draft" and self.all_basic():
                self.confirm_leave = True
                self.pressed_button = None
                return
            self.launch_from_table()
        elif key == "leave_yes":
            if self.confirm_leave:
                self.confirm_leave = None
                self.launch_from_table()
        elif key == "leave_no":
            self.confirm_leave = None
            self.change_tab("deck")
            self.msg = "Замени базовые карты: выбери карту в сумке и карту в колоде."
        elif key == "undo":
            self.r.deck, = (self.undo_stack.pop(),)
            self.v.refresh()
            self.clear_hand()
            self.j.save()
            self.msg = "Изменение отменено"
        elif isinstance(key, tuple) and key[0] == "filter":
            self.filter = key[1]
            self.grid_target = self.grid_scroll = 0.0
        elif key == "sort":
            self.sort_mode = (self.sort_mode + 1) % len(SORTS)
            self.grid_target = self.grid_scroll = 0.0
            self.deck_target = self.deck_scroll = 0.0
        elif key in ("page_prev", "page_next"):
            step = self.grid_view.h * 0.82
            self.grid_target = max(0.0, min(float(self.grid_max), self.grid_target + (step if key == "page_next" else -step)))
        elif key in ("deck_prev", "deck_next"):
            step = self.deck_view.h * 0.82
            self.deck_target = max(0.0, min(float(self.deck_max), self.deck_target + (step if key == "deck_next" else -step)))
        elif key in ("seal_prev", "seal_next"):
            step = self.seal_step * 1.15
            self.seal_target = max(0.0, min(float(self.seal_max), self.seal_target + (step if key == "seal_next" else -step)))
        elif key == "pack_prev":
            if self.packs:
                self.pack_sel = (self.pack_sel - 1) % self.packs
                self.pack_shift = -1.0
        elif key == "pack_next":
            if self.packs:
                self.pack_sel = (self.pack_sel + 1) % self.packs
                self.pack_shift = 1.0
        elif key == "reroll":
            self.v.market(True)
            self.msg = "Товары обновлены"
        elif key == "service_copy":
            self.open_copy_picker()
        elif key == "service_fusion":
            self.open_fusion_picker()
        elif key == "close_host":
            self.host = None
            self.partner = None
            self.slot = 0
        elif key == "socket":
            if not self.host:
                raise ValueError("Выбери карту в колоде")
            self.v.socket(self.host)
            self.glow_card(self.host)
            self.msg = f"Гнездо куплено · «{self.host.name}»"
        elif key in ("burn",):
            if self.hand:
                self.start_burn(self.hand)
            else:
                raise ValueError("Выдели карты (клик по картам) или перетащи карту в жаровню")
        elif key == "group_clear":
            self.clear_hand()
        elif key == "group_add":
            cards = list(self.hand)
            before = list(self.r.deck)
            self.v.change_many(cards)
            self.undo_stack.append(before)
            for c in cards:
                self.glow_card(c)
            self.msg = f"В колоду · {len(cards)} карт(ы) · колода {len(self.r.deck)}"
            self.clear_hand()
        elif key == "group_remove":
            cards = list(self.hand)
            before = list(self.r.deck)
            self.v.change_many(cards)
            self.undo_stack.append(before)
            for c in cards:
                self.glow_card(c)
            self.msg = f"В сумку · {len(cards)} карт(ы) · колода {len(self.r.deck)}"
            self.clear_hand()
        elif key == "group_burn":
            self.start_burn(self.hand)
        elif key == "burn_yes" and self.confirm_burn:
            cards = list(self.confirm_burn)
            gain = self.v.burn_many(cards)
            self.confirm_burn = None
            for c in cards:
                if self.host is c:
                    self.host = None
            self.clear_hand()
            self.msg = f"Сожжено карт — {len(cards)}   ·   +{gain} золота" if len(cards) > 1 else f"«{cards[0].name}» сгорела   ·   +{gain} золота"
            if self.hand and any(c in self.hand for c in cards):
                self.hand = [c for c in self.hand if c not in cards]
            self.undo_stack.clear()
            self.burst = 0.8
        elif key == "burn_no":
            self.confirm_burn = None
        elif isinstance(key, tuple) and key and key[0] == "rowseal":
            uid, n = key[1], key[2]
            c = next((x for x in self.r.album if x.uid == uid), None)
            if c is not None:
                entries = seal_entries(self.j, card=c)
                slots = self.j.slots(c)
                mark = slots[n] if n < len(slots) else None
                if entries:
                    self.reading = None
                    self.seal_reading = SealInspector(
                        self.game, entries, title="ПЕЧАТИ", subtitle=c.name, card=c,
                        highlight=mark["key"] if mark else None, back_tags=True)
                    self.cancel_pointer()
            return
        elif isinstance(key, tuple):
            kind, i = key
            if kind == "pick":
                n = 1 if self.s["choices"] else self.s["pending"][0]["take"]
                if i in self.selected:
                    self.selected.remove(i)
                else:
                    if len(self.selected) == n:
                        self.selected.clear()
                    self.selected.add(i)
            elif kind == "hostseal":
                if self.host is not None:
                    entries = seal_entries(self.j, card=self.host)
                    if entries:
                        mark = self.j.slots(self.host)[i] if i < len(self.j.slots(self.host)) else None
                        self.reading = None
                        self.seal_reading = SealInspector(
                            self.game, entries, title="ПЕЧАТИ", subtitle=self.host.name, card=self.host,
                            highlight=mark["key"] if mark else None, back_tags=True)
                        self.cancel_pointer()
                        return
            elif kind == "card":
                c = next((x for x in self.r.album if x.uid == i), None)
                if c is None:
                    return
                if self.tab != "deck":
                    return
                if self.seal_key and self.partner is not None:
                    self.install_seal(c, self.seal_key, self.partner)
                    return
                if self.seal_key:
                    self.install_seal(c)
                    return
                if c in self.r.deck:
                    self.remove_from_deck(c)
                else:
                    self.add_to_deck(c)
            elif kind == "deckrow":
                c = next((x for x in self.r.deck if x.uid == i), None)
                if c is None:
                    return
                if self.seal_key and self.partner is not None:
                    self.install_seal(c, self.seal_key, self.partner)
                    return
                if self.seal_key:
                    self.install_seal(c)
                    return
                self.host = c
                self.slot = 0
                self.partner = None
            elif kind == "remove":
                c = next((x for x in self.r.deck if x.uid == i), None)
                if c is None:
                    return
                self.remove_from_deck(c)
            elif kind == "seal":
                stock = self.s["stock"]
                if not 0 <= i < len(stock):
                    return
                self.seal_key = stock[i]
                self.partner = None
                self.host = None
                self.clear_hand()
                self.filter = 0
                self.grid_scroll = self.grid_target = 0.0
                self.msg = ""
            elif kind == "extract":
                if not self.host:
                    return
                slots = self.j.slots(self.host)
                if not 0 <= i < len(slots):
                    return
                seal_key = slots[i]["key"]
                self.v.extract(self.host, i)
                self.stamp_seal(seal_key, self.host.uid)
                self.glow_card(self.host)
                self.msg = f"{seal_kind(seal_key)} снята · «{SEALS[seal_key].name}» · −{PRICE_REMOVE} золота"
                self.slot = 0
            elif kind == "pack":
                self.game.scene = Opening(self, i)
            elif kind == "shop":
                self.v.buy(i)
                self.msg = "Покупка в разделе «Блистеры»" if self.tab == "loot" else "Покупка"
            elif kind == "card_shop":
                card = self.v.buy_card(i)
                self.msg = f"Куплено · «{card.name}»"
            elif kind == "global":
                self.v.toggle(i)

    def activate(self, key):
        self.msg = ""
        try:
            self.do(key)
        except ValueError as e:
            self.msg = str(e)
        self.relayout(self.w, 800)

    def leave_prompt(self, ev):
        if (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE
                or ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3):
            self.confirm_leave = None
            self.change_tab("deck")
            self.msg = "Замени базовые карты: выбери карту в сумке и карту в колоде."
            return
        if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.activate("leave_yes")
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed_button = next((k for k, r in self.leave_rects.items() if r.collidepoint(ev.pos)), None)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key = next((k for k, r in self.leave_rects.items() if r.collidepoint(ev.pos)), None)
            if key and key == self.pressed_button:
                self.activate(key)
            self.pressed_button = None

    def burn_prompt(self, ev):
        if ev.type == pygame.MOUSEWHEEL:
            self.burn_start = max(0, min(self.burn_start - ev.y, len(self.confirm_burn) - 7))
            return
        if (
            ev.type == pygame.KEYDOWN
            and ev.key == pygame.K_ESCAPE
            or ev.type == pygame.MOUSEBUTTONDOWN
            and ev.button == 3
        ):
            self.confirm_burn = None
            self.cancel_pointer()
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_RETURN:
            self.activate("burn_yes")
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed_button = next((k for k in ("burn_no", "burn_yes") if self.rects.get(k, pygame.Rect(0, 0, 0, 0)).collidepoint(ev.pos)), None)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key = next((k for k in ("burn_no", "burn_yes") if self.rects.get(k, pygame.Rect(0, 0, 0, 0)).collidepoint(ev.pos)), None)
            if key == self.pressed_button:
                self.activate(key)
            self.cancel_pointer()

    def launch_from_table(self):
        if self.j.phase == "reward":
            self.game.camp()
        else:
            self.v.launch()
            self.game.battle()

    # --- ввод ---

    def moving(self):
        if not self.origin or not isinstance(self.pressed_button, tuple):
            return
        if pygame.Vector2(self.origin).distance_to(self.mouse) < 6:
            return
        kind, i = self.pressed_button
        if kind == "card" and self.tab == "deck":
            c = next((x for x in self.grid_cards if x.uid == i), None)
            if c is not None:
                self.clear_hand()
                self.drag = ("card", i)
                self.host = None if self.seal_key is None else self.host
                self.msg = ""
        elif kind == "deckrow" and self.tab == "deck":
            if any(c.uid == i for _, c, _ in self.deck_rows):
                self.clear_hand()
                self.drag = ("deckrow", i)
                self.seal_key = None
                self.msg = ""
        elif kind == "seal" and self.tab == "deck":
            if 0 <= i < len(self.s["stock"]):
                self.drag = ("seal", i)
                self.clear_hand()
                self.seal_key = self.s["stock"][i]
                self.host = None
                self.partner = None
                self.msg = ""

    def drop_cards(self, drag, zone):
        kind, uid = drag
        card = next((x for x in self.r.album if x.uid == uid), None)
        if card is None or zone is None:
            return
        zkind, target = zone
        if zkind == "burn":
            self.start_burn([card])
            return
        if kind == "card":
            if zkind == "deckrow" and target is not None and card not in self.r.deck:
                self.swap_cards(card, target)
            elif zkind in ("deck", "deckrow"):
                if card not in self.r.deck:
                    self.add_to_deck(card)
            elif zkind == "card" and target is not None:
                if (card in self.r.deck) != (target in self.r.deck):
                    self.swap_cards(card, target)
            elif zkind == "grid" and card in self.r.deck:
                self.remove_from_deck(card)
        elif kind == "deckrow":
            if zkind == "card" and target is not None and target not in self.r.deck:
                self.swap_cards(card, target)
            elif zkind == "grid":
                self.remove_from_deck(card)
        elif kind == "seal":
            if zkind == "card" and target is not None:
                self.install_seal(target, self.s["stock"][drag[1]])

    def _show_seals_for(self, card, highlight=None):
        entries = seal_entries(self.j, card=card)
        self.reading = None
        if not entries:
            self.seal_reading = None
            return False
        self.seal_reading = SealInspector(
            self.game, entries, title="ПЕЧАТИ", subtitle=card.name, card=card,
            highlight=highlight, back_tags=True)
        return True

    def _show_card_info(self, card):
        self.seal_reading = None
        self.reading = GroveInspector(self.game, card)

    def handle(self, ev):
        if self.seal_reading:
            if hasattr(ev, "pos"):
                self.seal_reading.mouse = ev.pos
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    self.seal_reading = None
                elif ev.key == pygame.K_t and self.seal_reading.card is not None:
                    card = self.seal_reading.card
                    self._show_card_info(card)
                elif ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                    pass
                return
            if ev.type == pygame.MOUSEBUTTONDOWN:
                if ev.button == 1:
                    picked = self.seal_reading.pick(ev.pos)
                    if picked == "tags" and self.seal_reading.card is not None:
                        card = self.seal_reading.card
                        self._show_card_info(card)
                    elif isinstance(picked, str) and picked in SEALS and self.seal_reading.on_pick is not None:
                        callback = self.seal_reading.on_pick
                        self.seal_reading = None
                        callback(picked)
                    elif not self.seal_reading.contains(ev.pos):
                        self.seal_reading = None
                elif ev.button == 3:
                    self.seal_reading = None
                return
            if ev.type == pygame.MOUSEWHEEL:
                self.seal_reading.wheel(ev.y)
            return
        if self.reading:
            if (ev.type == pygame.KEYDOWN and ev.key == pygame.K_t
                    and isinstance(self.reading, GroveInspector)
                    and self._show_seals_for(self.reading.card)):
                return
            seals_rect = getattr(self.reading, "seals_rect", None)
            if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and seals_rect
                    and seals_rect.collidepoint(ev.pos)
                    and isinstance(self.reading, GroveInspector)
                    and self._show_seals_for(self.reading.card)):
                return
            return super().handle(ev)
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        self.relayout(self.w, 800)
        if self.fusion_dialog:
            return self.handle_fusion_dialog(ev)
        if self.picker:
            return self.handle_picker(ev)
        if self.confirm_burn:
            return self.burn_prompt(ev)
        if self.confirm_leave:
            return self.leave_prompt(ev)
        if ev.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            self.moving()
        if self.drag and ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.cancel_pointer()
            return
        if ev.type == pygame.MOUSEBUTTONDOWN:
            if ev.button == 1:
                self.origin = ev.pos
                self.pressed_button = self.hit(ev.pos)
                self.grab = self.rects.get(self.pressed_button)
            elif ev.button == 3:
                if self.origin:
                    self.cancel_pointer()
                else:
                    self.inspect()
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            start, drag = self.pressed_button, self.drag
            end_key = self.hit(ev.pos)
            mask = getattr(ev, "mod", 0)
            if not mask and pygame.display.get_init():
                try:
                    mask = pygame.key.get_mods()
                except pygame.error:
                    mask = 0
            zone = self.drop_zone(ev.pos) if drag else None
            self.cancel_pointer()
            if drag:
                try:
                    self.drop_cards(drag, zone)
                except ValueError as exc:
                    self.msg = str(exc)
                self.relayout(self.w, 800)
                return
            if start is not None and start == end_key:
                if (isinstance(start, tuple) and start[0] == "card"
                        and self.tab == "deck" and not self.seal_key):
                    c = next((x for x in self.grid_cards if x.uid == start[1]), None)
                    if c is not None:
                        if mask & pygame.KMOD_CTRL:
                            self.hand = [x for x in self.hand if x is not c]
                            if self.host is c:
                                self.host = None
                                self.partner = None
                                self.slot = 0
                            self.activate(("card", c.uid))
                        else:
                            self.toggle_hand(c)
                            if c in self.hand:
                                self.host = c
                                self.partner = None
                                self.slot = 0
                            elif self.host is c:
                                self.host = None
                                self.partner = None
                                self.slot = 0
                            self.relayout(self.w, 800)
                    return
                self.activate(start)
        elif ev.type == pygame.MOUSEWHEEL and not self.forced:
            if self.tab == "deck":
                mx, my = self.mouse
                if self.panel_x - 4 <= mx <= self.panel_x + self.panel_w and my >= 120:
                    if my >= self.lower_y and not self.host:
                        self.seal_target = max(0.0, min(float(self.seal_max),
                                                       self.seal_target - ev.y * self.seal_step))
                    elif my < self.lower_y:
                        self.deck_target = max(0.0, min(float(self.deck_max), self.deck_target - ev.y * 92))
                elif self.left_x - 8 <= mx <= self.left_right and my >= self.grid_top - 20:
                    self.grid_target = max(0.0, min(float(self.grid_max), self.grid_target - ev.y * 138))
            elif self.tab == "loot":
                if self.packs:
                    self.activate("pack_next" if ev.y < 0 else "pack_prev")
        elif (
            ev.type == pygame.KEYDOWN
            and ev.key == pygame.K_z
            and getattr(ev, "mod", 0) & pygame.KMOD_CTRL
            and self.undo_stack
            and not self.forced
        ):
            self.activate("undo")
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                self.inspect()
            elif ev.key == pygame.K_ESCAPE:
                if self.seal_key is not None or self.partner is not None:
                    self.seal_key = self.partner = None
                    self.msg = ""
                elif self.hand:
                    self.clear_hand()
                    self.host = None
                    self.partner = None
                    self.slot = 0
                    self.msg = ""
                elif self.host is not None:
                    self.host = None
                    self.msg = ""
                elif not self.forced and self.j.phase == "reward":
                    self.game.camp()
                elif self.j.phase in ("draft", "between"):
                    self.game.home()
                elif self.forced:
                    return
                else:
                    self.game.heroes()
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.activate("take" if self.forced else "leave")
            elif self.forced and pygame.K_1 <= ev.key <= pygame.K_5:
                choices = self.s["choices"] or self.s["pending"][0]["keys"]
                if ev.key - pygame.K_1 < len(choices):
                    self.activate(("pick", choices[ev.key - pygame.K_1]))
            elif not self.forced and ev.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEDOWN, pygame.K_PAGEUP):
                if ev.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    d = 1 if ev.key == pygame.K_RIGHT else -1
                    if self.tab == "deck":
                        self.activate("page_next" if d > 0 else "page_prev")
                    elif self.tab == "loot" and self.packs:
                        self.activate("pack_next" if d > 0 else "pack_prev")
                elif self.tab == "deck":
                    d = 1 if ev.key in (pygame.K_DOWN, pygame.K_PAGEDOWN) else -1
                    self.deck_target = max(0.0, min(float(self.deck_max), self.deck_target + d * 92))

    # --- отрисовка ---

    def draw_stamp(self, surf):
        if not self.stamp or self.clock >= self.stamp[2]:
            return
        key, uid, until, start = self.stamp
        rect = self.rects.get(("card", uid))
        if not rect:
            row = next((r for r, c, _ in self.deck_rows if c.uid == uid), None)
            rect = row
        if not rect:
            return
        progress = min(1.0, max(0.0, (self.clock - start) / max(0.01, until - start)))
        if rect.w > 120:
            size = round(78 + 26 * progress)
            center = rect.center
            wash(surf, rect.inflate(26, 26), GREEN if progress < 0.6 else GOLD, int(200 * (1 - progress * 0.65)))
            draw_seal(surf, key, center, size, -8)
        else:
            draw_seal(surf, key, (rect.x + 32, rect.centery), 24, -8)

    def draw_leave_confirm(self, surf):
        w = self.w
        wash(surf, pygame.Rect(-w // 2, -380, w * 2, 1560), (7, 5, 4), 228)
        T.text(surf, "В колоде только базовые карты", (w // 2, 236), 32, GOLD, True, center=True)
        lines(
            surf,
            "Блистеры открыты, но ни одна карта не заменила базовую: в колоде всё ещё 10 базовых карт. "
            "Замени хотя бы одну карту в «Колоде» — или всё равно выйди в бой.",
            w // 2 - 430, 306, 860, 19, PAPER,
        )
        T.text(
            surf,
            "Базовые карты слабее карт из блистеров: без замены первый бой будет труднее.",
            (w // 2, 408), 17, DIM, center=True,
        )
        no, yes = self.leave_rects["leave_no"], self.leave_rects["leave_yes"]
        button(surf, no, "К колоде · Esc", no.collidepoint(self.mouse), size=17)
        button(surf, yes, "Всё равно в бой · Enter", yes.collidepoint(self.mouse), size=17)

    def draw_confirm(self, surf):
        cards = self.confirm_burn or []
        if not cards:
            return
        w = self.w
        wash(surf, pygame.Rect(-w // 2, -380, w * 2, 1560), (7, 5, 4), 235)
        if len(cards) > 1:
            x = w // 2
            total = self.v.burn_total(cards)
            self.draw_fan(surf, cards, x - 260, 352, 128)
            T.text(surf, f"Сжечь карты ({len(cards)})?", (x - 22, 140), 29, GOLD, True)
            view = pygame.Rect(x - 32, 188, 570, 214)
            previous = surf.get_clip()
            surf.set_clip(view.clip(previous))
            first = max(0, int(self.burn_scroll))
            for idx in range(first, min(len(cards), first + 9)):
                c = cards[idx]
                y = round(194 + 30 * (idx - self.burn_scroll))
                if y + 22 < view.y or y > view.bottom:
                    continue
                T.text(surf, c.name, (x - 22, y), 18, PAPER, True)
                T.text(surf, f"+{self.v.burn_value(c)}", (x + 350, y), 18, GOLD, True)
            surf.set_clip(previous)
            if len(cards) > 7:
                T.text(surf, f"Колесо · {self.burn_start+1}–{self.burn_start+7} из {len(cards)}",
                       (x - 22, 405), 16, GOLD)
            T.text(surf, f"Золото   {self.r.gold}  +  {total}  =  {self.r.gold + total}", (x - 22, 434), 21, GREEN, True)
            marks = sum(len(self.j.slots(c)) for c in cards)
            lines(
                surf,
                f"Карты исчезнут до конца вылазки. Сгорит печатей — {marks}. Связанные печати оставшихся карт вернутся в запас.",
                x - 22, 470, 510, 15, PAPER,
            )
            for key, text in (("burn_no", "Отмена · Esc"), ("burn_yes", f"Сжечь · +{total} зол.")):
                button(surf, self.rects[key], text, self.rects[key].collidepoint(self.mouse), size=16)
            return
        c = cards[0]
        r = pygame.Rect(w // 2 - 330, 203, 244, 366)
        draw_face(surf, r, c, self.j.slots(c), journey=self.j)
        T.text(surf, "Сжечь карту?", (w // 2 - 22, 235), 30, GOLD, True)
        lines(surf, c.name, w // 2 - 22, 290, 417, 20, PAPER, True)
        n = self.v.burn_value(c)
        T.text(surf, f"Золото   {self.r.gold}  +  {n}  =  {self.r.gold + n}", (w // 2 - 22, 334), 22, GREEN, True)
        marks = [SEALS[m["key"]].name for m in self.j.slots(c)]
        details = "Карта исчезнет до конца вылазки."
        if marks:
            details += (" Вместе с ней сгорит печать «" + marks[0] + "»." if len(marks) == 1
                        else f" Сгорят и печати ({len(marks)}).")
        if self.j.linked_to(c):
            details += " Связанные печати других карт вернутся в запас."
        lines(surf, details, w // 2 - 22, 386, 440, 17, PAPER)
        for key, text in (("burn_no", "Отмена · Esc"), ("burn_yes", f"Сжечь · +{n} зол.")):
            button(surf, self.rects[key], text, self.rects[key].collidepoint(self.mouse), size=16)

    def draw_fan(self, surf, cards, x, y, width):
        visible = cards[-6:]
        n = len(visible)
        step = min(width * 0.56, width * 1.95 / max(1, n - 1)) if n > 1 else 0
        tilt = min(13, 28 / max(1, n - 1)) if n > 1 else 0
        for i, c in enumerate(visible):
            pos = i - (n - 1) / 2
            rect = pygame.Rect(0, 0, width, round(width * 1.5))
            rect.center = (round(x + pos * step), round(y + abs(pos) * width * 0.09))
            target, dest = pixel_target(surf, rect)
            face = pygame.Surface(dest.size, pygame.SRCALPHA)
            draw_face(face, face.get_rect(), c, self.j.slots(c), journey=self.j)
            rotated = pygame.transform.rotozoom(face, -pos * tilt, 1)
            target.blit(rotated, rotated.get_rect(center=dest.center))
        if n > 1:
            T.text(surf, f"×{len(cards)}", (x, y + int(width * 0.6)), 17, PAPER, True, center=True, shadow=True)

    def draw_drag(self, surf):
        if not self.drag:
            return
        kind, i = self.drag
        x, y = self.mouse
        if kind == "seal":
            key = self.s["stock"][i]
            draw_seal(surf, key, (x, y - 18), 84, -8)
            return
        c = next((card for card in self.r.album if card.uid == i), None)
        if c is None:
            return
        dest = self.drop_zone(self.mouse)
        rect = pygame.Rect(0, 0, 86, 129)
        rect.center = (x, y - 12)
        if dest and dest[0] == "burn":
            wash(surf, rect.inflate(30, 30), (255, 160, 60), 190)
        elif dest and dest[0] in ("card", "deckrow"):
            wash(surf, rect.inflate(30, 30), GREEN, 160)
        draw_face(surf, rect, c, self.j.slots(c), opacity=225, journey=self.j)

    def draw_hint(self, surf, text, color=PAPER):
        lines(surf, text, 24, 734, self.w - 48, 16, color)

    def draw(self, surf):
        self.compact = compact_surface(surf)
        w, h = wide_layout(surf)
        self.relayout(w, h)
        _blister_table(surf, w, h, 210)
        hot = self.hit(self.mouse)
        fs = (lambda n: round(n * 1.18)) if self.compact else (lambda n: n)
        draft = self.j.phase == "draft"
        title = "Сборы перед походом" if draft else f"Круг {self.j.cycle+1}   ·   Побед {self.r.fight}"
        T.text(surf, title + "   /   " + self.r.hero_name, (24, 12), fs(24), PAPER, True)
        if draft:
            steps = self.draft_steps()
            current = next((i for i, step in enumerate(steps) if not step[1]), len(steps))
            x = 24
            for i, (label, done, extra) in enumerate(steps):
                text = label + (f" · {extra}" if extra else "") + (" · готово" if done else "")
                color = GREEN if done else GOLD if i == current else DIM
                T.text(surf, text, (x, 44), fs(14), color, True)
                x += T.font(fs(14), True).size(text)[0]
                if i < len(steps) - 1:
                    T.text(surf, "→", (x + 8, 44), fs(14), DIM, True)
                    x += 26
        if self.tab in ("deck", "hero") or self.forced:
            counters = (
                f"Колода {len(self.r.deck)}    Сумка {len(self.r.album)-len(self.r.deck)}"
                f"    Блистеры {len(self.s['packs'])}    Золото {self.r.gold}"
            )
        elif not self.loot_draft:
            counters = (
                f"Колода {len(self.r.deck)}    Сумка {len(self.r.album)-len(self.r.deck)}"
                f"    Блистеры {len(self.s['packs'])}    Золото {self.r.gold}"
            )
        else:
            counters = f"Блистеры {len(self.s['packs'])}    Золото {self.r.gold}"
        cw = T.font(fs(17), True).size(counters)[0] + 28
        T.text(surf, counters, (w - 24 - cw, 18), fs(17), GOLD, True)
        for key, label in self.controls.items():
            r = self.rects.get(key)
            if not r:
                continue
            enabled = bool(self.selected) if key == "take" else True
            active = key == self.tab or (isinstance(key, tuple) and key[0] == "filter" and key[1] == self.filter)
            button(surf, r, label, active or key == hot, on=enabled,
                   size=fs(13) if isinstance(key, tuple) and key[0] == "filter" else fs(15))
        if self.forced:
            self.draw_forced(surf, hot, fs)
            self.draw_stamp(surf)
            if self.reading:
                self.reading.draw(surf, self.mouse)
            if self.seal_reading:
                self.seal_reading.draw(surf)
            return
        hint = ""
        if self.tab == "deck":
            hint = self.draw_deck(surf, hot, fs)
        elif self.tab == "loot":
            hint = self.draw_loot(surf, hot, fs)
        else:
            hint = self.draw_hero(surf, hot, fs)
        self.draw_drag(surf)
        self.draw_stamp(surf)
        text = self.msg or hint
        if text:
            self.draw_hint(surf, text, GOLD if self.msg else PAPER)
        if self.confirm_burn:
            self.draw_confirm(surf)
        elif self.confirm_leave:
            self.draw_leave_confirm(surf)
        if self.picker:
            self.picker.draw(surf, self.mouse)
        if self.fusion_dialog:
            self.fusion_dialog.draw(surf, self.mouse)
        if self.reading:
            self.reading.draw(surf, self.mouse)
        if self.seal_reading:
            self.seal_reading.draw(surf)

    def draw_forced(self, surf, hot, fs):
        row = None if self.s["choices"] else self.s["pending"][0]
        if row and "uid" in row:
            text = "Адаптация   ·   " + next(c.name for c in self.r.album if c.uid == row["uid"])
            kicker = "Выбери новую печать"
        elif not row:
            text = "Знак героя"
            kicker = "Выбери один знак"
        else:
            text = "Награда"
            kicker = f"Выбери {row['take']}"
        cx = self.w // 2
        T.text(surf, text, (cx, 88), fs(29), GOLD, True, center=True, shadow=True)
        T.text(surf, kicker.upper(), (cx, 116), fs(12), (196, 172, 128), True, center=True)
        line_y = 134
        half = min(self.w // 2 - 60, 220)
        pygame.draw.line(surf, (111, 87, 57), (cx - half, line_y), (cx - 28, line_y), 1)
        pygame.draw.line(surf, (111, 87, 57), (cx + 28, line_y), (cx + half, line_y), 1)
        for dx in (-half, 0, half):
            d = 4
            pygame.draw.polygon(surf, (218, 183, 118),
                                [(cx + dx, line_y - d), (cx + dx + d, line_y),
                                 (cx + dx, line_y + d), (cx + dx - d, line_y)])
        keys = self.s["choices"] or row["keys"]
        for idx, k in enumerate(keys):
            r = self.rects["pick", k]
            name, body = GLOBALS[k] if not row else (SEALS[k].name, SEALS[k].text)
            selected = k in self.selected
            hovered = hot == ("pick", k)
            border = (246, 213, 143) if selected else (212, 176, 111) if hovered else (116, 92, 61)
            fill = (43, 33, 25) if selected else (34, 28, 23) if hovered else (25, 21, 19)
            if selected or hovered:
                wash(surf, r.inflate(32, 28), (241, 195, 116) if selected else (178, 140, 91),
                     94 if selected else 46)
            T.frame(surf, r, 247, accent=border, fill=fill, corners=True, radius=13)
            # Тонкая внутренняя рамка и тёплый блик сверху.
            pygame.draw.rect(surf, T.mix(border, fill, 0.58), r.inflate(-12, -12), 1, border_radius=9)
            # Номер выбора — без кружка-плашки: тонкая черта и цифра.
            nx, ny = r.x + 28, r.y + 22
            pygame.draw.line(surf, border, (nx - 10, ny + 4), (nx - 10, ny + 29), 2)
            T.text(surf, str(idx + 1), (nx + 2, ny), fs(20), border, True, shadow=True)
            if selected:
                tag = "ВЫБРАНО"
                tw = T.font(fs(12), True).size(tag)[0]
                tx = r.right - 28 - tw
                T.text(surf, tag, (tx, r.y + 27), fs(12), border, True, shadow=True)
                pygame.draw.line(surf, border, (tx - 22, r.y + 34), (tx - 8, r.y + 34), 2)
            # Светящийся медальон с печатью/знаком.
            kind_label = ("ЛИЧНЫЙ ЗНАК" if k in SIGN_OWNER else "ОБЩИЙ ЗНАК") if not row else seal_kind(k).upper()
            kind_color = (238, 205, 148) if kind_label == "ПЕЧАТЬ" else (211, 222, 211)
            icon = min(180, int(r.w * 0.42), int(r.h * 0.34))
            center = (r.centerx, r.y + 126)
            halo_size = round(icon * 1.36)
            halo_rect = pygame.Rect(0, 0, halo_size, halo_size)
            halo_rect.center = center
            accent = (249, 219, 154) if selected else (222, 186, 121) if hovered else (179, 148, 99)
            target, dest = pixel_target(surf, halo_rect)
            target.blit(choice_sigil_layer(dest.size, accent, selected or hovered), dest)
            draw_seal(surf, k if row else "hero_" + k, center, icon, -8 if selected else -5)
            # Тип награды между короткими линиями.
            ky = r.y + 247
            kw = T.font(fs(13), True).size(kind_label)[0]
            T.text(surf, kind_label, (r.centerx, ky), fs(13), kind_color, True, center=True)
            gap = 12
            pygame.draw.line(surf, T.mix(kind_color, fill, 0.55),
                             (r.centerx - kw // 2 - gap - 44, ky + 2),
                             (r.centerx - kw // 2 - gap, ky + 2), 1)
            pygame.draw.line(surf, T.mix(kind_color, fill, 0.55),
                             (r.centerx + kw // 2 + gap, ky + 2),
                             (r.centerx + kw // 2 + gap + 44, ky + 2), 1)
            # Название и описание.
            title_y = r.y + 264
            T.text(surf, fit_text(name, fs(25), r.w - 56), (r.centerx, title_y), fs(25),
                   (250, 224, 170) if selected else PAPER, True, center=True, shadow=True)
            div_y = r.y + 302
            half_w = min(120, r.w // 3)
            pygame.draw.line(surf, T.mix(border, fill, 0.4), (r.centerx - half_w, div_y),
                             (r.centerx - 10, div_y), 1)
            pygame.draw.line(surf, T.mix(border, fill, 0.4), (r.centerx + 10, div_y),
                             (r.centerx + half_w, div_y), 1)
            pygame.draw.polygon(surf, T.mix(border, fill, 0.15),
                                [(r.centerx, div_y - 4), (r.centerx + 4, div_y),
                                 (r.centerx, div_y + 4), (r.centerx - 4, div_y)])
            wrapped_lines(surf, body, r.x + 32, r.y + 318, r.w - 64, fs(17),
                          (239, 231, 213) if selected or hovered else (222, 214, 199),
                          bottom=r.bottom - 30)
            # Маленький орнамент внизу карточки.
            pygame.draw.line(surf, T.mix(border, fill, 0.55), (r.centerx - 42, r.bottom - 22),
                             (r.centerx - 7, r.bottom - 22), 1)
            pygame.draw.line(surf, T.mix(border, fill, 0.55), (r.centerx + 7, r.bottom - 22),
                             (r.centerx + 42, r.bottom - 22), 1)
            pygame.draw.polygon(surf, T.mix(border, fill, 0.25),
                                [(r.centerx, r.bottom - 26), (r.centerx + 4, r.bottom - 22),
                                 (r.centerx, r.bottom - 18), (r.centerx - 4, r.bottom - 22)])
        take = self.rects.get("take")
        if take:
            on = bool(self.selected)
            take_hot = take.collidepoint(self.mouse) and on
            fill = (83, 61, 35) if take_hot else (52, 39, 25) if on else (26, 24, 22)
            border = (250, 220, 147) if take_hot else (205, 170, 105) if on else (86, 78, 66)
            T.frame(surf, take, 255, accent=border, fill=fill, corners=True, radius=9)
            T.text(surf, "Забрать · Enter", take.center, fs(17),
                   (255, 238, 194) if take_hot else GOLD if on else DIM, True, center=True, shadow=True)
        hint = "Клик или 1–5 · выбери награду, затем «Забрать · Enter»"
        if self.j.phase == "draft" and not row:
            hint = "Шаг 1 из 3: выбери знак героя. Дальше — три блистера и сборка колоды."
        T.text(surf, hint, (self.w // 2, 740), fs(16), (223, 214, 198), True, center=True, shadow=True)

    def draw_deck(self, surf, hot, fs):
        x0 = self.left_x
        T.text(surf, f"Карты   ·   {len(self.r.album)}", (x0, 107), fs(20), GOLD, True)
        # Сетка карт (плавная прокрутка)
        active_seal = self.active_seal()
        if not self.grid_cards_all:
            T.text(surf, "Здесь пока нет карт", (self.left_x + self.left_w // 2, 390), 22, DIM, center=True)
        previous = surf.get_clip()
        surf.set_clip(self.grid_view.clip(previous))
        for r, c in self.faces:
            if self.drag == ("card", c.uid):
                wash(surf, r, (14, 9, 6), 170)
                continue
            hovered = hot == ("card", c.uid)
            selected = c in self.hand
            is_host = c is self.host
            if (selected or hovered or is_host) and not self.drag:
                r = lit_card(surf, r, selected)
            elif self.drag and self.tab == "deck":
                zone = self.drop_zone(self.mouse)
                if zone and ((zone[0] == "card" and zone[1] is c) or zone[0] == "deckrow" and zone[1] is c):
                    wash(surf, r.inflate(20, 22), GREEN if (zone and zone[0] == "card") else GOLD, 180)
            keys = self.j.slots(c)
            draw_face(surf, r, c, keys, journey=self.j)
            if self.glow.get(c.uid, 0) > self.clock:
                pygame.draw.rect(surf, GOLD, r.inflate(8, 8), 3, border_radius=5)
            if selected:
                pygame.draw.rect(surf, GREEN, r.inflate(5, 5), 3, border_radius=6)
            elif is_host:
                pygame.draw.rect(surf, GREEN, r.inflate(4, 4), 2, border_radius=5)
            if active_seal in SEALS:
                ok = self.seal_state(c, active_seal)[0]
                if ok:
                    pygame.draw.rect(surf, GREEN, r.inflate(4, 4), 2, border_radius=5)
                else:
                    wash(surf, r, (12, 9, 7), 155)
            elif hovered and not selected:
                pygame.draw.rect(surf, GOLD, r.inflate(4, 4), 2, border_radius=5)
            if selected:
                p = (r.x + 16, r.bottom - 16)
                pygame.draw.circle(surf, (25, 53, 43), p, 13)
                pygame.draw.circle(surf, GREEN, p, 13, 2)
                T.text(surf, str(self.hand.index(c) + 1), p, 14, PAPER, True, center=True)
            if c in self.r.deck:
                badge = pygame.Rect(r.right - 80, r.y + 5, 75, 19)
                pygame.draw.rect(surf, (25, 53, 43), badge, border_radius=4)
                pygame.draw.rect(surf, GREEN, badge, 1, border_radius=4)
                T.text(surf, "В колоде", badge.center, 12, GREEN, True, center=True)
            elif self.j.phase == "draft" and c.category != "basic":
                badge = pygame.Rect(r.right - 58, r.y + 5, 53, 19)
                pygame.draw.rect(surf, (25, 50, 41), badge, border_radius=4)
                pygame.draw.rect(surf, GREEN, badge, 1, border_radius=4)
                T.text(surf, "Новая", badge.center, 12, GREEN, True, center=True)
        surf.set_clip(previous)
        T.scroll_track(surf, pygame.Rect(self.left_x, self.grid_top, self.left_w, self.grid_view.h),
                       self.grid_scroll, self.grid_max)
        # Правая панель: колода со скроллом и фрагментами иллюстраций
        panel = pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h)
        frame(surf, panel)
        T.text(surf, f"Колода   ·   {len(self.r.deck)}", (self.panel_x + 12, 109), fs(20), GOLD, True)
        if not self.deck_rows and not self.r.deck:
            T.text(surf, "Колода пуста", (panel.centerx, 300), 19, DIM, center=True)
        previous = surf.get_clip()
        surf.set_clip(self.deck_view.clip(previous))
        for row, c, remove in self.deck_rows:
            vis = row.clip(self.deck_view)
            hover_row = vis.collidepoint(self.mouse)
            if hover_row:
                pygame.draw.rect(surf, (33, 56, 47), row, border_radius=5)
            if c is self.host:
                pygame.draw.rect(surf, (38, 68, 54), row, border_radius=5)
                pygame.draw.rect(surf, GREEN, row, 1, border_radius=5)
            if self.glow.get(c.uid, 0) > self.clock:
                pygame.draw.rect(surf, GOLD, row, 2, border_radius=5)
            art = pygame.Rect(row.x + 24, row.y + 3, self.thumb_w, self.thumb_h)
            draw_art_slice(surf, art, c)
            cy = row.centery
            cost = c.cost_label
            cxy = (row.x + 13, cy)
            pygame.draw.circle(surf, (18, 28, 25), cxy, 9)
            pygame.draw.circle(surf, GOLD, cxy, 9, 1)
            T.text(surf, str(cost), cxy, 12, PAPER, True, center=True)
            marks = self.j.slots(c)
            icon_space = min(3, len(marks)) * 19 + (5 if len(marks) > 3 else 0)
            if marks:
                for n, mark in enumerate(marks[:3]):
                    draw_seal(surf, mark["key"], (remove.x - 8 - n * 19, cy), 17)
                if len(marks) > 3:
                    T.text(surf, f"+{len(marks)-3}", (remove.x - 8 - 3 * 19, cy - 8), 11, DIM, center=True)
            name_x = row.x + 85
            name_w = remove.x - name_x - (icon_space + 4 if marks else 2)
            T.text(surf, fit_text(c.name, 15, max(34, name_w)), (name_x, cy - 15), 15,
                   GOLD if hover_row or c is self.host else PAPER, True)
            sockets = f"Гнёзда {len(marks)}/{self.v.capacity(c)}"
            T.text(surf, sockets, (name_x, cy + 2), 11, DIM)
            if remove.clip(self.deck_view).collidepoint(self.mouse):
                button(surf, remove, "×", True, size=14)
            else:
                T.text(surf, "×", remove.center, 16, DIM, True, center=True)
        surf.set_clip(previous)
        if self.deck_max > 0:
            T.scroll_track(surf, self.deck_view, self.deck_scroll, self.deck_max)
        # Нижняя секция
        lr = self.lower_rect
        pygame.draw.line(surf, (92, 111, 94), (self.panel_x + 10, lr.y - 4), (self.panel_x + self.panel_w - 10, lr.y - 4))
        if self.host:
            h = self.host
            T.text(surf, f"Карта · {fit_text(h.name, fs(17), self.panel_w - 62)}", (lr.x + 4, lr.y + 3), fs(17), GREEN, True)
            button(surf, self.rects["close_host"], "×", self.rects["close_host"].collidepoint(self.mouse), size=14)
            if not self.host_slots:
                T.text(surf, "Печатей нет · свободные гнёзда", (lr.x + 4, lr.y + 40), 14, DIM)
            for info_rect, btn_rect, i, key in self.host_rows:
                hot_info = info_rect.collidepoint(self.mouse)
                if hot_info:
                    pygame.draw.rect(surf, (37, 66, 53), info_rect, border_radius=4)
                draw_seal(surf, key, (info_rect.x + 10, info_rect.centery), 16, -8)
                T.text(surf, fit_text(SEALS[key].name, 12, info_rect.w - 24),
                       (info_rect.x + 24, info_rect.y + 4), 12, GOLD if hot_info else PAPER, True)
                button(surf, btn_rect, f"Снять · {PRICE_REMOVE}з", btn_rect.collidepoint(self.mouse), size=11)
            socket = self.rects["socket"]
            button(surf, socket, f"Гнездо · {self.v.socket_price(h)} зол.", socket.collidepoint(self.mouse), size=14)
        else:
            stock = self.s["stock"]
            if self.seal_key in SEALS:
                ok_n = sum(1 for c in self.r.album if self.seal_state(c, self.seal_key)[0])
                title = f"{seal_kind(self.seal_key)}: «{SEALS[self.seal_key].name}»"
                T.text(surf, fit_text(title, fs(15), self.panel_w - 120), (lr.x + 4, lr.y + 4), fs(15), GOLD, True)
                label = f"Подходит: {ok_n}"
                lw = T.font(14, True).size(label)[0] + 6
                T.text(surf, label, (lr.right - lw, lr.y + 5), 14, GREEN if ok_n else GOLD, True)
                if not ok_n:
                    T.text(surf, "Нет подходящих карт — выбери другую.", (lr.x + 4, lr.y + 31), 13, PAPER)
            else:
                T.text(surf, f"Печати в запасе   ·   {len(stock)}", (lr.x + 4, lr.y + 4), fs(15), GOLD, True)
            if self.seal_max > 0:
                for key, rect, enabled in (("seal_prev", self.seal_prev_rect, self.seal_target > 0.5),
                                           ("seal_next", self.seal_next_rect, self.seal_target < self.seal_max - 0.5)):
                    button(surf, rect, "‹" if key == "seal_prev" else "›",
                           rect.collidepoint(self.mouse), on=enabled, size=14)
            if not stock:
                wrapped_lines(surf, "Запас пуст. Печати приходят из наград, блистеров и лавки.",
                              lr.x + 4, lr.y + 38, lr.w - 8, 14, DIM, bottom=lr.bottom - 4)
            previous = surf.get_clip()
            surf.set_clip(self.seal_view.clip(previous))
            for r, key, idx in self.seal_tiles:
                selected = key == self.seal_key
                hovered = hot == ("seal", idx)
                fill = (40, 72, 57) if selected else (33, 56, 47) if hovered else (26, 42, 38)
                border = GOLD if selected or hovered else (96, 114, 98)
                small_panel(surf, r, fill, border)
                draw_seal(surf, key, (r.centerx, r.y + 27), 46 if r.h < 105 else 50, -8)
                nm = SEALS[key].name
                for li, line in enumerate(T.wrap(nm, 11, r.w - 6)[:2]):
                    T.text(surf, line, (r.centerx, r.y + (r.h - 38) + li * 13), 11, GOLD if selected else PAPER, center=True)
                T.text(surf, seal_kind(key), (r.centerx, r.bottom - 14), 10, GREEN, center=True)
            surf.set_clip(previous)
            if self.seal_max > 0:
                track = pygame.Rect(self.seal_view.x, self.lower_y + self.lower_h - 8, self.seal_view.w, 4)
                pygame.draw.rect(surf, (78, 97, 82), track, border_radius=2)
                tw = max(20, round(track.w * track.w / (track.w + self.seal_max)))
                tx = track.x + round((track.w - tw) * self.seal_scroll / self.seal_max)
                pygame.draw.rect(surf, GOLD, pygame.Rect(tx, track.y, tw, 4), border_radius=2)
        # Нижняя строка действий слева
        if self.hand:
            self.draw_fan(surf, self.hand, self.left_x + 34, self.action_y + 19, 34)
            T.text(surf, f"Выбрано: {len(self.hand)}", (self.left_x + 76, self.action_y + 9), fs(15), GREEN, True)
        elif self.host:
            T.text(surf, f"Карта «{fit_text(self.host.name, fs(15), 300)}» — действия в панели справа", (self.left_x, self.action_y + 9),
                   fs(15), PAPER, True, shadow=True)
        elif self.j.phase == "draft":
            basics = sum(c.category == "basic" for c in self.r.deck)
            T.text(surf, f"Базовых карт в колоде: {basics}   ·   замени их картами из сумки", (self.left_x, self.action_y + 9),
                   fs(15), GOLD, True, shadow=True)
        for key in ("group_add", "group_remove", "group_burn"):
            r = self.rects.get(key)
            if r:
                label = {"group_add": f"В колоду ({len(self.hand)})", "group_remove": f"В сумку ({len(self.hand)})",
                         "group_burn": "Сжечь"}[key]
                button(surf, r, label, r.collidepoint(self.mouse), size=fs(14))
        br = self.burn_rect
        burn_hot = br.collidepoint(self.mouse)
        button(surf, br, "Сжечь", burn_hot, size=fs(15))
        # Подсказка
        hovered_card = self.card_at(self.mouse)
        if self.drag:
            zone = self.drop_zone(self.mouse)
            if self.drag[0] == "seal":
                key = self.s["stock"][self.drag[1]]
                if zone and zone[0] == "card" and zone[1] is not None:
                    ok, reason = self.seal_state(zone[1], key)
                    return (f"Установить «{SEALS[key].name}» на «{zone[1].name}»" if ok
                            else f"Не подходит для «{zone[1].name}»: {reason}")
                return "Отпусти печать на совместимой карте. Esc · отмена."
            if self.drag[0] == "card":
                card = next((x for x in self.r.album if x.uid == self.drag[1]), None)
                if zone and zone[0] == "burn":
                    try:
                        return f"Сжечь «{card.name}» за {self.v.burn_total([card])} золота · потребуется подтверждение"
                    except ValueError as exc:
                        return str(exc)
                if zone and zone[0] == "deckrow" and zone[1] is not None:
                    return f"Обменять «{card.name}» и «{zone[1].name}»"
                if zone and zone[0] in ("deck", "grid"):
                    if card in self.r.deck:
                        return ("Вернуть в сумку" if len(self.r.deck) > 10
                                else "В колоде нужно минимум 10 карт. Перетащи на карту сумки для обмена.")
                    return f"Добавить «{card.name}» в колоду"
                if zone and zone[0] == "card" and zone[1] is not None:
                    return f"Обменять «{card.name}» и «{zone[1].name}»"
                return "Отпусти на карте другого ряда для обмена, на панель колоды или в жаровню. Esc · отмена."
            if self.drag[0] == "deckrow":
                card = next((x for x in self.r.deck if x.uid == self.drag[1]), None)
                if zone and zone[0] == "burn":
                    try:
                        return f"Сжечь «{card.name}» за {self.v.burn_total([card])} золота · потребуется подтверждение"
                    except ValueError as exc:
                        return str(exc)
                if zone and zone[0] == "card" and zone[1] is not None and zone[1] not in self.r.deck:
                    return f"Обменять «{card.name}» и «{zone[1].name}»"
                return "Верни карту в сумку, обменяй на карту сумки или сожги."
        if self.confirm_burn or self.confirm_leave:
            return ""
        if br.collidepoint(self.mouse):
            if self.hand:
                try:
                    return f"Сжечь выбранные карты ({len(self.hand)}) за {self.v.burn_total(self.hand)} золота · потребуется подтверждение"
                except ValueError as exc:
                    return str(exc)
            return "Перетащи карту в жаровню или выдели карты кликом, затем нажми «Сжечь»."
        if active_seal in SEALS:
            hint = f"{seal_kind(active_seal)} «{SEALS[active_seal].name}»: {SEALS[active_seal].text}"
            return hint + "   ·   Клик по совместимой карте ставит, Esc · снять выбор."
        if isinstance(hot, tuple) and hot and hot[0] == "rowseal":
            c = next((x for x in self.r.album if x.uid == hot[1]), None)
            if c is not None:
                slots = self.j.slots(c)
                if hot[2] < len(slots):
                    key = slots[hot[2]]["key"]
                    return (f"Печать «{SEALS[key].name}»: {SEALS[key].text}   ·   "
                            "Клик или Shift — крупное описание всех печатей карты")
        if isinstance(hot, tuple) and hot and hot[0] == "hostseal" and self.host is not None:
            slots = self.j.slots(self.host)
            if hot[1] < len(slots):
                key = slots[hot[1]]["key"]
                return (f"Печать «{SEALS[key].name}»: {SEALS[key].text}   ·   "
                        "Клик или Shift — крупное описание всех печатей карты")
        if isinstance(hot, tuple) and hot and hot[0] == "seal":
            key = self.s["stock"][hot[1]]
            return (f"Печать «{SEALS[key].name}»: {SEALS[key].text}   ·   "
                    "Клик — выбрать для наложения, Shift — описание всех печатей в запасе")
        if hovered_card is not None:
            state = "в колоде" if hovered_card in self.r.deck else "в сумке"
            marks = len(self.j.slots(hovered_card))
            return f"«{hovered_card.name}» · {state} · печатей {marks}/{self.v.capacity(hovered_card)} · ПКМ или Shift — осмотр"
        if isinstance(hot, tuple) and hot and hot[0] == "deckrow":
            c = next((x for x in self.r.deck if x.uid == hot[1]), None)
            if c:
                return f"«{c.name}» · клик — действия карты, × — убрать из колоды, перетаскивание — обмен или возврат"
        return ("Колесо мыши листает карты, колоду и запас печатей. Клик — выбрать карту и открыть её печати и гнёзда, "
                "Ctrl+клик — в колоду или сумку, Shift по печати — крупное описание, Esc — снять выбор.")

    def draw_loot(self, surf, hot, fs):
        draft = self.loot_draft
        hint = ""
        area = self.packs_area
        if draft:
            T.text(surf, f"Твои блистеры   ·   {len(self.s['packs'])}", (area.x, 108), fs(20), GOLD, True)
        else:
            frame(surf, pygame.Rect(area.x - 6, 102, area.w + 12, 624))
            T.text(surf, f"Твои блистеры   ·   {len(self.s['packs'])}", (area.x + 6, 109), fs(20), GOLD, True)
        if not self.packs:
            lines(surf, "Блистеров пока нет. Загляни к торговцу или продолжай поход.", area.x + 14, 330, area.w - 28, 18, DIM)
        else:
            pack = self.s["packs"][self.pack_sel]
            r = self.loot_pack_rect
            slide = round(self.pack_shift * min(190.0, area.w * 0.4))
            view = pygame.Rect(area.x, 104, area.w, 596)
            previous = surf.get_clip() if slide else None
            if slide:
                surf.set_clip(view.clip(previous))
                r = r.move(slide, 0)
            draw_blister_pack(surf, r, ART[pack["tier"]], self.r, hot == ("pack", self.pack_sel))
            pack_label(surf, r, pack["tier"])
            T.text(surf, f"{TIERS[pack['tier']]}   ·   {pack.get('theme') or KINDS[pack['kind']][0]}", (r.centerx, r.bottom + 18),
                   19, COLORS[pack["tier"]], True, center=True, shadow=True)
            T.text(surf, f"Блистер {self.pack_sel+1} из {len(self.s['packs'])}   ·   карт {SPECS[pack['tier']][0]}, выбери {SPECS[pack['tier']][1]}",
                   (r.centerx, r.bottom + 45), 15, PAPER, center=True, shadow=True)
            if slide:
                surf.set_clip(previous)
            if len(self.s["packs"]) > 1:
                button(surf, self.pack_prev_rect, "‹", self.pack_prev_rect.collidepoint(self.mouse), size=22)
                button(surf, self.pack_next_rect, "›", self.pack_next_rect.collidepoint(self.mouse), size=22)
            if hot == ("pack", self.pack_sel):
                name, desc = self.v.pack_info(pack["kind"])
                hint = f"Открыть блистер · {name}: {desc}"
                if pack.get("theme"):
                    from .wild_route import OPENINGS
                    hint = "Внутри · " + " + ".join(self.r.defs[k]["name"] for k in OPENINGS[pack["theme"]])
            else:
                hint = "Клик по блистеру — вскрыть. Колесо или стрелки листают блистеры."
        if draft:
            return hint if self.packs else "Открой блистеры или собери колоду."
        shop = self.shop_area
        frame(surf, pygame.Rect(shop.x - 6, 102, shop.w + 12, 624))
        T.text(surf, "Торговец", (shop.x + 6, 109), fs(20), GOLD, True)
        for name, label in (("copy", f"Копия · {PRICE_COPY} зол."),
                            ("fusion", f"Слияние · {PRICE_FUSION} зол.")):
            rect = self.service_rects.get(name)
            if rect:
                button(surf, rect, label, rect.collidepoint(self.mouse), size=fs(13))
        button(surf, self.reroll_rect, "Обновить · 15 зол.", self.reroll_rect.collidepoint(self.mouse), size=fs(14))
        if not self.shop_cells and not self.card_shop_cells:
            lines(surf, "Все товары куплены. Возвращайся после следующего боя или обнови ассортимент.", shop.x + 30, 340, shop.w - 60, 18, DIM)
        for cell, idx, item in self.shop_cells:
            hovered = hot == ("shop", idx)
            small_panel(surf, cell, (34, 54, 46) if hovered else (27, 44, 39), GOLD if hovered else (96, 114, 98))
            if isinstance(item, str):
                key = "forge" if item == "global" else "relay"
                if item == "global":
                    title, sub, price = "Знак героя", "Выбор одного из трёх", 120
                else:
                    title, sub, price = "Две печати", "Выбор двух из пяти", 60
                group_h = min(300, cell.h - 40)
                icon = min(150, int(cell.w * 0.55), int(group_h * 0.55))
                top = cell.y + (cell.h - group_h) // 2
                draw_seal(surf, key, (cell.centerx, top + icon // 2 + 4), icon, -8)
                T.text(surf, title, (cell.centerx, top + icon + 22), fs(20), GOLD, True, center=True)
                T.text(surf, sub, (cell.centerx, top + icon + 50), fs(14), PAPER, center=True)
                T.text(surf, f"{price} золота", (cell.centerx, top + icon + 76), fs(17), GREEN, True, center=True)
                if hovered:
                    hint = ("Случайный знак героя: выбери один из трёх. Действует до конца похода."
                            if item == "global" else "Две случайные печати на карты из запаса. Выбери две из пяти.")
            else:
                tier = item
                art_h = min(int(cell.h * 0.72), round((cell.w - 28) / 0.71))
                art_w = round(art_h * 0.71)
                group_h = art_h + 44
                top = cell.y + max(10, (cell.h - group_h) // 2)
                art = pygame.Rect(0, 0, art_w, art_h)
                art.midtop = (cell.centerx, top)
                draw_blister_pack(surf, art, ART[tier], self.r, hovered)
                pack_label(surf, art, tier)
                T.text(surf, f"{TIERS[tier]}   ·   {PRICES[tier]} зол.", (cell.centerx, art.bottom + 14), fs(18),
                       COLORS[tier], True, center=True)
                if hovered:
                    hint = f"{TIERS[tier]} блистер · {KINDS['plain'][1]} Цена {PRICES[tier]} золота."
        for cell, idx, entry, card in self.card_shop_cells:
            hovered = hot == ("card_shop", idx)
            small_panel(surf, cell, (34, 54, 46) if hovered else (27, 44, 39), GOLD if hovered else (96, 114, 98))
            face_w = min(cell.w - 20, 176, max(80, round((cell.h - 62) / 1.5)))
            face_h = round(face_w * 1.5)
            face = pygame.Rect(0, 0, face_w, face_h)
            face.midtop = (cell.centerx, cell.y + max(8, (cell.h - 58 - face_h) // 2))
            draw_face(surf, face, card)
            price = int(entry.get("price", CARD_PRICES[max(0, min(4, card.rarity - 1))])) if isinstance(entry, dict) \
                else CARD_PRICES[max(0, min(4, card.rarity - 1))]
            tier = max(0, min(4, card.rarity - 1))
            T.text(surf, f"{price} зол.", (cell.centerx, cell.bottom - 24), fs(16),
                   COLORS[tier] if self.r.gold >= price else DIM, True, center=True)
            if hovered:
                hint = f"«{card.name}» · {TIERS[tier]} · {price} золота"
        if hot == "service_copy":
            hint = f"Копия своей карты за {PRICE_COPY} золота: чистая, без печатей и гнёзд."
        elif hot == "service_fusion":
            hint = f"Слияние двух карт за {PRICE_FUSION} золота · предпросмотр результата."
        if not hint:
            hint = "Клик по товару — купить за золото."
        return hint

    def draw_hero(self, surf, hot, fs):
        x0 = self.sign_left_x
        T.text(surf, "Знаки героя", (x0, 108), fs(20), GOLD, True)
        active = self.s["active"]
        limit = self.v.limit
        shown = min(len(active), limit)
        if self.sign_pages > 1:
            button(surf, self.rects["sign_page"], f"Знаки {self.sign_page+1}/{self.sign_pages}  ›",
                   hot == "sign_page", size=15)
        T.text(surf, f"выбрано {shown} из {limit}", (x0 + 168, 110), fs(16), GREEN if active else PAPER, True)
        pips_x = self.sign_right - 150
        T.text(surf, "слоты", (pips_x - 54, 110), fs(14), DIM)
        for i in range(5):
            p = (pips_x + i * 24, 120)
            if i < shown:
                pygame.draw.circle(surf, GREEN, p, 8)
            elif i < limit:
                pygame.draw.circle(surf, GOLD, p, 8, 2)
            else:
                pygame.draw.circle(surf, (95, 108, 95), p, 8, 1)
        for r, key in self.sign_tiles:
            on = key in active
            hovered = hot == ("global", key)
            fill = (38, 70, 55) if on else (25, 42, 38)
            border = GREEN if on else (100, 116, 97)
            if hovered:
                fill = (50, 88, 67) if on else (34, 56, 48)
                border = GOLD
            small_panel(surf, r, fill, border)
            if on:
                pygame.draw.rect(surf, GREEN, r, 2, border_radius=7)
            icon = min(126, max(60, r.h - 34), int(r.w * 0.31))
            draw_seal(surf, "hero_" + key, (r.x + icon // 2 + 16, r.centery), icon, -6)
            tx = r.x + icon + 30
            tw = r.right - tx - 12
            name, body = GLOBALS[key]
            T.text(surf, fit_text(name, fs(19), tw), (tx, r.y + 10), fs(19), GREEN if on else GOLD, True)
            T.text(surf, "Активен" if on else "Выключен", (tx, r.y + 34), fs(14), GREEN if on else DIM, True)
            wrapped_lines(surf, body, tx, r.y + 56, tw, fs(15), PAPER, bottom=r.bottom - 6)
        # Панель резонансов
        panel = pygame.Rect(self.sign_panel_x, self.sign_panel_y, self.sign_panel_w, self.sign_panel_h)
        frame(surf, panel)
        T.text(surf, "Резонансы печатей", (panel.x + 12, self.sign_panel_y + 8), fs(20), GOLD, True)
        rx = panel.x + 12
        rw = panel.w - 24
        top = self.sign_panel_y + 42
        bottom = self.sign_panel_y + self.sign_panel_h - 10
        n = len(RESONANCES)
        gap = 6
        rh = (bottom - top - gap * (n - 1)) // n
        for i, (pair, (name, body)) in enumerate(RESONANCES.items()):
            r = pygame.Rect(rx, top + i * (rh + gap), rw, rh)
            known = name in self.s["discoveries"]
            small_panel(surf, r, (32, 58, 48) if known else (24, 39, 34), GREEN if known else (86, 101, 87))
            icon = min(48 if self.sign_panel_w < 400 else 58, rh - 18)
            draw_seal(surf, pair[0], (r.x + 10 + icon // 2, r.centery), icon, -6)
            T.text(surf, "+", (r.x + 18 + icon, r.centery), 16, GOLD, True, center=True)
            draw_seal(surf, pair[1], (r.x + 30 + icon + icon // 2, r.centery), icon, -6)
            if not known:
                wash(surf, pygame.Rect(r.x + 6, r.centery - icon // 2 - 4, icon * 2 + 34, icon + 8), (13, 10, 9), 160)
            tx = r.x + 38 + icon * 2
            tw = r.right - tx - 8
            T.text(surf, name if known else "Не открыто", (tx, r.y + 5), fs(16), GREEN if known else GOLD, True)
            pair_txt = " + ".join(seal_meta(k)[1] for k in pair)
            T.text(surf, fit_text(pair_txt, fs(13), tw), (tx, r.y + 26), fs(13), GOLD)
            wrapped_lines(surf, body if known else "Поставь обе печати на одну карту — резонанс откроется.",
                          tx, r.y + 45, tw, fs(13), PAPER, bottom=r.bottom - 3)
        if isinstance(hot, tuple) and hot and hot[0] == "global":
            key = hot[1]
            return f"Знак героя «{GLOBALS[key][0]}»: {'активен' if key in active else 'выключен'} · клик переключает. Слотов {limit} из 5."
        return "Клик по плитке включает или выключает знак героя. Стражи открывают слоты до пяти."
