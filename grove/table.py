"""Стол похода. Вскрытие на основе штатного BlisterOpeningScreen."""

from functools import lru_cache

import pygame
from deck import model as M
from deck.screens.blisters import BlisterOpeningScreen, draw_blister_pack, _blister_table
from deck.screens.rendering import wide_layout
from ui import theme as T
from .imprints import GLOBALS, RUNES, PAIRS, RESONANCES
from .panels import (
    Page,
    GroveInspector,
    GREEN,
    GOLD,
    PAPER,
    DIM,
    pixel_target,
    card_grid,
    draw_face,
    draw_seal,
    frame,
    lines,
)
from .run import SEALS
from .voyage import Voyage, TIERS, ART, KINDS, PRICES, SPECS

COLORS = (PAPER, GREEN, (126, 190, 255), (220, 164, 255), GOLD)
TABS = dict(packs="Блистеры", bag="Сумка", wax="Печати", hero="Герой", shop="Торговец", book="Резонансы")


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


def button(surf, rect, text, hot=False, *, size=17):
    wash(surf, rect.inflate(28, 16), (12, 10, 7), 232)
    if hot:
        wash(surf, rect.inflate(12, 7), (134, 91, 36), 175)
        x, y = rect.center
        for sign in (-1, 1):
            px = x + sign * (rect.w // 2 - 6)
            pygame.draw.polygon(surf, GOLD, [(px - 4, y), (px, y - 3), (px + 4, y), (px, y + 3)])
    T.text(surf, text, rect.center, size, GOLD if hot else PAPER, True, center=True, shadow=True)


def pack_label(surf, r, tier):
    box = pygame.Rect(0, 0, r.w - 28, 42)
    box.center = r.centerx, r.y + round(r.h * 0.85)
    T.frame(surf, box, 255, accent=COLORS[tier], fill=(32, 26, 25), corners=False)
    n, take, _ = SPECS[tier]
    T.text(surf, f"{n} КАРТ", (box.centerx, box.centery), 18, COLORS[tier], True, center=True)


class Opening(BlisterOpeningScreen):
    def __init__(self, table, index):
        self.table, self.slot = table, index
        pack = table.v.reveal(index)
        self.pack = pack
        cards = [table.game.card(item["cid"]) for item in pack["items"]]
        super().__init__(table.game, ART[pack["tier"]], cards)
        self.cards = cards
        for c, item in zip(cards, pack["items"]):
            c.base = dict(c.base, rarity=min(4, item["rank"]))
            c._d = None
        self.reading = self.pressed = None
        self.selected = set()
        self.msg = ""
        self.relayout(1280, 800)

    def relayout(self, w, h):
        self.w = w
        self.pack_rect = pygame.Rect(w // 2 - 140, 198, 280, 394)
        self.done_rect = pygame.Rect(w // 2 - 156, 689, 312, 51)
        self.quick = pygame.Rect(w - 233, 713, 210, 41)
        step = min(236, (w - 54) // len(self.cards))
        self.tiles = []
        for i, c in enumerate(self.cards):
            r = pygame.Rect(0, 0, step - 13, round((step - 13) * 1.5))
            r.center = w // 2 + round((i - (len(self.cards) - 1) / 2) * step), 378
            self.tiles.append(r)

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

    def handle(self, ev):
        if self.reading:
            return Page.handle(self, ev)
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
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
            try:
                cards = self.table.v.collect(self.slot, self.selected)
            except ValueError as ex:
                self.msg = str(ex)
                return
            self.table.msg = (
                "В сумке · " + ", ".join(c.name for c in cards) if cards else "Карты обменены на золото"
            )
            self.table.offset = 0
            if not self.table.s["packs"]:
                self.table.tab = "bag"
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
        name, desc = KINDS[kind]
        if self.stage in ("opening", "closed"):
            super().draw(surf)
            if self.stage == "closed":
                pack_label(surf, self.pack_rect, tier)
            T.frame(surf, pygame.Rect(w // 2 - 531, 7, 1062, 104), 255, fill=(17, 33, 32), corners=False)
            min_rank = SPECS[tier][2]
            guarantee = f"   ·   Гарантия ранга {min_rank[0]} или выше × {len(min_rank)}" if min_rank else ""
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
                        f"Цена {c.cost}\n" + " · ".join(M.tag_label(tag) for tag in c.tag_ids[:3]),
                        r.x + 9,
                        r.centery - 48,
                        r.w - 18,
                        15,
                        PAPER,
                    )
            else:
                draw_face(surf, r, c, item["wax"])
            label = ("I", "II", "III", "IV", "V")[item["rank"] - 1]
            if i in self.selected:
                label = "В сумку  ·  " + label if not item["wax"] and kind != "pair" else label
            if kind == "pair":
                label += f" · Пара {i//2+1}" if i // 2 * 2 + 1 < len(self.cards) else " · Одна"
            if kind != "blind" and item["wax"]:
                label += " · " + RUNES[item["wax"][0]][1]
            T.text(surf, label, (r.centerx, r.bottom + 23), 15, COLORS[item["rank"] - 1], True, center=True)
        n = self.pack["take"] - len(self.selected)
        T.text(
            surf,
            self.msg
            or f"Выбрано {len(self.selected)} из {self.pack['take']}    ·    За свободные места +{5*n} золота",
            (w // 2, 624),
            20,
            GOLD,
            center=True,
        )
        T.text(
            surf,
            "Клик · выбрать    Shift · осмотр    Esc · вернуться к столу",
            (w // 2, 662),
            16,
            PAPER,
            center=True,
        )
        button(surf, self.done_rect, "В сумку · Enter" if self.selected else "Обменять на золото", hot == "take")
        if self.reading:
            self.reading.draw(surf, self.mouse)


class Table(Page):
    def __init__(self, game, tab="packs"):
        super().__init__(game, "", "", [])
        self.j = game.journey
        self.v = Voyage(self.j)
        self.s, self.r = self.v.s, self.v.r
        self.drag = self.origin = None
        self.undo_stack = []
        self.tab = tab
        self.offset = self.bottom = 0
        self.msg = ""
        self.selected = set()
        self.picked = self.host = self.partner = None
        self.relayout(1280, 800)

    @property
    def forced(self):
        return bool(self.s["choices"] or self.s["pending"])

    def cancel_pointer(self):
        super().cancel_pointer()
        self.origin = self.drag = self.grab = None

    def moving(self):
        if not self.origin or not isinstance(self.pressed_button, tuple):
            return
        if pygame.Vector2(self.origin).distance_to(self.mouse) < 6:
            return
        kind, uid = self.pressed_button
        if kind == "card" and self.tab == "bag" or kind == "wax":
            self.drag = self.pressed_button
            self.picked = self.partner = None
            self.msg = ""

    def card(self, uid):
        return next(c for c in self.r.album if c.uid == uid)

    def destination(self):
        if not self.drag or self.drag[0] != "card":
            return None
        src = self.card(self.drag[1])
        area = self.reserve_area if src in self.r.deck else self.deck_area
        if not area.collidepoint(self.mouse):
            return None
        key = self.hit(self.mouse)
        target = self.card(key[1]) if isinstance(key, tuple) and key[0] == "card" else None
        return src, target

    def move_card(self, src, dst=None):
        before = self.r.deck[:]
        if dst and src in before:
            src, dst = dst, src
        self.v.change(src, dst)
        self.undo_stack.append((before, self.offset, self.bottom))
        self.picked = None
        if src in self.r.deck:
            self.bottom = self.r.deck.index(src) // self.n * self.n
        back = dst or (src if src in before else None)
        if back:
            reserve = [c for c in self.r.album if c not in self.r.deck]
            self.offset = reserve.index(back) // self.n * self.n
        self.msg = (
            f"«{src.name}» вместо «{dst.name}»" if dst else f"«{src.name}» " + ("в сумке" if back else "в колоде")
        )

    def draw_drag(self, surf):
        if not self.drag:
            return
        kind, i = self.drag
        x, y = self.mouse
        if kind == "wax":
            draw_seal(surf, self.s["stock"][i], (x, y - 18), 86)
            return
        c = self.card(i)
        # Anchor to the pressed pixel even when the target or page changes.
        rect = self.grab.move(x - self.origin[0], y - self.origin[1]).inflate(8, 12).move(0, -5)
        wash(surf, rect.move(5, 9).inflate(52, 54), (7, 4, 3), 235)
        draw_face(
            surf, rect, c, self.v.keys(c), opacity=148 if self.destination() and self.destination()[1] else 240
        )

    def draw_zones(self, surf):
        dest = self.destination()
        for area, lower in ((self.reserve_area, False), (self.deck_area, True)):
            active = bool(dest and not dest[1] and (dest[0] in self.r.deck) != lower)
            hot = area.collidepoint(self.mouse) and self.picked and (self.picked in self.r.deck) != lower
            color = GREEN if active or hot else GOLD
            r = pygame.Rect(area.right - 93, area.y + 16, 80, area.h - 32)
            wash(surf, pygame.Rect(r.x - 12, r.centery - 48, 104, 96), (17, 11, 6), 214)
            if active or hot:
                wash(surf, pygame.Rect(r.x - 18, r.centery - 58, 116, 116), (55, 121, 88), 140)
            x, y = r.center
            pygame.draw.line(surf, color, (x - 12, y - 12), (x + 12, y - 12), 3)
            if lower:
                pygame.draw.line(surf, color, (x, y - 24), (x, y), 3)
            T.text(
                surf, "В колоду" if lower else "В сумку", (x, y + 20), 15, color, True, center=True, shadow=True
            )
            if not lower and not self.upper:
                T.text(surf, "Сюда можно вернуть лишние карты", (area.centerx - 45, y), 19, DIM, center=True)
        if not self.drag:
            return
        if not dest:
            return "Отпусти на карте другого ряда для обмена или на свободном месте для переноса. Esc · отмена"
        src, dst = dest
        if dst:
            return f"Обменять «{src.name}» и «{dst.name}»"
        if src in self.r.deck:
            return (
                "Вернуть в сумку"
                if len(self.r.deck) > 10
                else "В колоде нужно 10 карт. Перенеси на карту в сумке для обмена."
            )
        return f"Добавить «{src.name}» в колоду   ·   Карт станет {len(self.r.deck)+1}"

    def change_tab(self, tab):
        self.cancel_pointer()
        self.undo_stack.clear()
        self.tab = tab
        self.picked = self.host = self.partner = None
        self.offset = self.bottom = 0
        self.msg = ""
        self.selected.clear()

    def relayout(self, width, height):
        if getattr(self, "w", width) != width:
            self.cancel_pointer()
        self.w = width
        self.n = max(10, (width - 149) // 101) if self.tab == "bag" else max(10, (width - 64) // 140)
        self.bottom -= self.bottom % self.n
        if self.tab in ("bag", "wax"):
            self.offset -= self.offset % self.n
        self.rects = {}
        self.controls = {}
        self.faces = []
        self.pieces = []

        def control(key, x, y, w, label, h=40):
            self.controls[key] = label
            self.rects[key] = pygame.Rect(x, y, w, h)

        if self.forced:
            keys = self.s["choices"] or self.s["pending"][0]["keys"]
            step = min(328, (width - 60) // len(keys))
            for i, k in enumerate(keys):
                self.rects["pick", k] = pygame.Rect(
                    width // 2 - step * len(keys) // 2 + i * step + 6, 172, step - 12, 382
                )
            control("take", width // 2 - 138, 642, 276, "Забрать · Enter", 52)
            return
        for i, (tab, name) in enumerate(
            (k, v) for k, v in TABS.items() if not (k == "shop" and self.j.phase == "draft")
        ):
            control(tab, 25 + i * 159, 75, 151, name)
        control(
            "leave", width - 261, 72, 235, "В бой · Enter" if self.j.phase != "reward" else "К костру · Esc", 46
        )
        if self.tab in ("packs", "shop"):
            stock = self.s["packs"] if self.tab == "packs" else self.s["shop"]
            self.pieces = stock[self.offset : self.offset + 5]
            step = min(276, (width - 60) // max(1, len(self.pieces)))
            for i, item in enumerate(self.pieces):
                if item is not None:
                    self.rects["pack", i + self.offset] = pygame.Rect(
                        width // 2 - step * len(self.pieces) // 2 + i * step + 15, 177, step - 30, 348
                    )
            if self.tab == "shop":
                control("reroll", width // 2 - 134, 625, 268, "Обновить · 15 золота")
            if len(stock) > 5:
                control("prev", 35, 608, 123, "‹ Назад")
                control("next", width - 158, 608, 123, "Далее ›")
        elif self.tab in ("bag", "wax"):
            deck = self.r.deck
            reserve = [c for c in self.r.album if c not in deck]
            self.upper = reserve if self.tab == "bag" else deck + reserve
            self.offset = min(self.offset, max(0, len(self.upper) - 1) // self.n * self.n)
            if self.tab == "bag":
                self.reserve_area = pygame.Rect(15, 155, width - 30, 229)
                self.deck_area = pygame.Rect(15, 442, width - 30, 229)
                if self.undo_stack:
                    control("undo", 28, 678, 210, "Отменить · Ctrl+Z")
                for name, row, y in (("upper", self.upper, 121), ("lower", deck, 394)):
                    if len(row) > self.n:
                        control(name + "prev", width - 234, y, 96, "‹ Назад", 32)
                        control(name + "next", width - 130, y, 104, "Далее ›", 32)
                self.bottom = min(self.bottom, max(0, len(deck) - 1) // self.n * self.n)
            for y, row, off in [(162, self.upper, self.offset), (449, deck, self.bottom)]:
                if y == 449 and self.tab == "wax":
                    break
                for rect, c in card_grid(
                    row[off : off + self.n],
                    pygame.Rect(26, y, width - (149 if self.tab == "bag" else 52), 213),
                    139,
                ):
                    self.rects["card", c.uid] = rect
                    self.faces.append((rect, c))
            if self.tab == "wax":
                stock = self.s["stock"]
                self.bottom = min(self.bottom, max(0, len(stock) - 1) // self.n * self.n)
                for i, key in enumerate(stock[self.bottom : self.bottom + self.n]):
                    self.rects["wax", self.bottom + i] = pygame.Rect(
                        28 + i * ((width - 56) // self.n), 446, (width - 56) // self.n - 4, 114
                    )
                if self.host:
                    for i, m in enumerate(self.j.slots(self.host)[self.slot : self.slot + 5]):
                        control(("extract", self.slot + i), 27 + i * 180, 598, 174, SEALS[m["key"]].name)
                    control("socket", width - 305, 595, 277, f"Гнездо · {self.v.socket_price(self.host)} зол.")
            elif self.picked:
                control("toggle", width - 500, 678, 210, "В сумку" if self.picked in deck else "Добавить в колоду")
                if self.picked in reserve and self.j.phase != "draft":
                    control("burn", width - 278, 678, 238, "Сжечь · 30 золота")
        elif self.tab == "hero":
            for i, key in enumerate(self.s["vault"]):
                self.rects["global", key] = pygame.Rect(
                    30 + (i % 3) * ((width - 60) // 3), 145 + (i // 3) * 123, (width - 75) // 3, 114
                )

    slot = 0

    def hit(self, pos):
        return next((k for k, r in self.rects.items() if r.collidepoint(pos)), None)

    def inspect(self):
        for r, c in self.faces:
            if r.collidepoint(self.mouse):
                self.reading = GroveInspector(self.game, c)
                self.cancel_pointer()
                return

    def page_by(self, d):
        if self.tab == "packs":
            self.offset = max(0, min(self.offset + d * 5, max(0, len(self.s["packs"]) - 1) // 5 * 5))
        elif self.tab in ("bag", "wax"):
            if self.mouse[1] < 402:
                self.offset = max(0, self.offset + d * self.n)
            elif self.tab == "wax" and self.mouse[1] > 573 and self.host:
                self.slot = max(0, min(self.slot + d * 5, max(0, len(self.j.slots(self.host)) - 1) // 5 * 5))
            else:
                self.bottom = max(0, self.bottom + d * self.n)

    def handle(self, ev):
        if self.reading:
            return super().handle(ev)
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        self.relayout(self.w, 800)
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
            start, drag, dest = self.pressed_button, self.drag, self.destination()
            end = self.hit(ev.pos)
            self.cancel_pointer()
            if dest:
                try:
                    self.move_card(*dest)
                except ValueError as exc:
                    self.msg = str(exc)
                self.relayout(self.w, 800)
            elif drag:
                if drag[0] == "wax" and isinstance(end, tuple) and end[0] == "card":
                    self.activate(start)
                    self.activate(end)
            elif start is not None and start == end:
                self.activate(end)
            elif start is None and self.tab == "bag" and self.picked and not self.forced:
                area = self.reserve_area if self.picked in self.r.deck else self.deck_area
                if area.collidepoint(ev.pos):
                    self.activate("toggle")
        elif ev.type == pygame.MOUSEWHEEL and not self.forced:
            self.page_by(-ev.y)
            self.relayout(self.w, 800)
        elif (
            ev.type == pygame.KEYDOWN
            and ev.key == pygame.K_z
            and getattr(ev, "mod", 0) & pygame.KMOD_CTRL
            and self.tab == "bag"
            and self.undo_stack
        ):
            self.activate("undo")
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                self.inspect()
            elif ev.key == pygame.K_ESCAPE:
                if self.picked is not None or self.partner:
                    self.picked = self.partner = None
                    self.msg = ""
                elif not self.forced and self.j.phase == "reward":
                    self.game.camp()
                else:
                    self.game.heroes()
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.activate("take" if self.forced else "leave")
            elif self.forced and pygame.K_1 <= ev.key <= pygame.K_5:
                choices = self.s["choices"] or self.s["pending"][0]["keys"]
                if ev.key - pygame.K_1 < len(choices):
                    self.activate(("pick", choices[ev.key - pygame.K_1]))
            elif not self.forced and ev.key in (pygame.K_LEFT, pygame.K_RIGHT):
                self.page_by(1 if ev.key == pygame.K_RIGHT else -1)

    def activate(self, key):
        self.msg = ""
        try:
            self.do(key)
        except ValueError as e:
            self.msg = str(e)
        self.relayout(self.w, 800)

    def do(self, key):
        if key in TABS:
            self.change_tab(key)
        elif key == "take":
            if self.s["choices"]:
                if not self.selected:
                    raise ValueError("Выбери печать героя")
                self.v.choose_global(next(iter(self.selected)))
            else:
                self.v.take_seals(sorted(self.selected))
            self.selected.clear()
        elif key == "leave":
            if self.j.phase == "reward":
                self.game.camp()
            else:
                self.v.launch()
                self.game.battle()
        elif key == "undo":
            self.r.deck, self.offset, self.bottom = self.undo_stack.pop()
            self.picked = None
            self.j.save()
            self.msg = "Изменение отменено"
        elif key in ("upperprev", "uppernext", "lowerprev", "lowernext"):
            d = self.n if key.endswith("next") else -self.n
            if key.startswith("upper"):
                self.offset = max(0, self.offset + d)
            else:
                self.bottom = max(0, self.bottom + d)
        elif key == "reroll":
            self.v.market(True)
        elif key in ("prev", "next"):
            self.page_by(1 if key == "next" else -1)
        elif key == "socket":
            self.v.socket(self.host)
        elif key in ("toggle", "burn"):
            if key == "burn":
                self.v.burn(self.picked)
                self.undo_stack.clear()
            else:
                self.move_card(self.picked)
            self.picked = None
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
            elif kind == "pack":
                if self.tab == "shop":
                    self.v.buy(i)
                    self.msg = "Покупка в разделе «Блистеры»"
                else:
                    self.game.scene = Opening(self, i)
            elif kind == "global":
                self.v.toggle(i)
            elif kind == "extract":
                self.v.extract(self.host, i)
                self.slot = 0
            elif kind == "wax":
                self.picked = self.s["stock"][i]
                self.partner = None
            elif kind == "card":
                c = next(c for c in self.r.album if c.uid == i)
                if self.tab == "bag":
                    if self.picked and (self.picked in self.r.deck) != (c in self.r.deck):
                        add, old = (self.picked, c) if c in self.r.deck else (c, self.picked)
                        self.move_card(add, old)
                        self.picked = None
                    else:
                        self.picked = None if self.picked is c else c
                elif self.partner:
                    self.v.install(self.partner, self.picked, c)
                    self.partner = self.picked = None
                elif self.picked in PAIRS or self.picked == "fusion":
                    self.partner = self.host = c
                    self.msg = (
                        "Выбери вторую карту"
                        if self.picked != "fusion"
                        else "Выбери карту сумки без печатей. Она исчезнет навсегда!"
                    )
                else:
                    self.host, self.slot = c, 0
                    if self.picked:
                        self.v.install(c, self.picked)
                        self.picked = None

    def draw(self, surf):
        w, h = wide_layout(surf)
        self.relayout(w, h)
        _blister_table(surf, w, h, 210)
        hot = self.hit(self.mouse)
        title = "Сборы" if self.j.phase == "draft" else f"Круг {self.j.cycle+1}   ·   Побед {self.r.fight}"
        T.text(surf, title + "   /   " + self.r.hero_name, (30, 20), 26, PAPER, True)
        T.text(
            surf,
            f"Колода {len(self.r.deck)}    Сумка {len(self.r.album)-len(self.r.deck)}    Блистеры {len(self.s['packs'])}    Золото {self.r.gold}",
            (w - 609, 27),
            18,
            GOLD,
            True,
        )
        for key, label in self.controls.items():
            button(surf, self.rects[key], label, key == hot or key == self.tab, size=15)
        hint = ""
        if self.forced:
            row = None if self.s["choices"] else self.s["pending"][0]
            text = "Печать героя   ·   выбери одну" if not row else f"Печати   ·   выбери {row['take']}"
            if row and "uid" in row:
                text = "Адаптация  ·  " + next(c.name for c in self.r.album if c.uid == row["uid"])
            T.text(surf, text, (w // 2, 112), 27, GOLD, True, center=True)
            for k in self.s["choices"] or row["keys"]:
                r = self.rects["pick", k]
                name, body = GLOBALS[k] if not row else (SEALS[k].name, SEALS[k].text)
                wash(surf, r.inflate(90, 110), (12, 8, 6), 232)
                lit = k in self.selected or hot == ("pick", k)
                if lit:
                    wash(
                        surf,
                        pygame.Rect(r.centerx - 100, r.y - 16, 200, 200),
                        GREEN if k in self.selected else GOLD,
                    )
                draw_seal(surf, k if row else "hero_" + k, (r.centerx, r.y + 82), 136 if lit else 120)
                y = lines(surf, name, r.x + 17, r.y + 164, r.w - 34, 20, GOLD, True)
                lines(surf, body, r.x + 17, y + 14, r.w - 34, 17, PAPER)
                if k in self.selected:
                    T.text(surf, "Выбрано", (r.centerx, r.bottom + 10), 17, GREEN, True, center=True)
            hint = "1–5 или клик для выбора   ·   Enter подтвердить"
            if self.j.phase == "draft":
                hint = "Затем открой три блистера и замени базовые карты в сумке. Школу выбирать не нужно."
        elif self.tab in ("packs", "shop"):
            if not self.pieces:
                T.text(surf, "Все блистеры открыты. Загляни в сумку.", (w // 2, 363), 25, GOLD, True, center=True)
            for i, item in enumerate(self.pieces):
                if item is None:
                    continue
                key = ("pack", i + self.offset)
                rect = self.rects[key]
                if isinstance(item, str):
                    draw_seal(surf, "forge" if item == "global" else "relay", rect.center, 168)
                    name = "Печать героя · 120" if item == "global" else "Печати 2 из 5 · 60"
                    color = GOLD
                else:
                    tier = item if self.tab == "shop" else item["tier"]
                    draw_blister_pack(surf, rect, ART[tier], self.r, hot == key)
                    pack_label(surf, rect, tier)
                    color = COLORS[tier]
                    name = TIERS[tier]
                    if self.tab == "shop":
                        name += " · " + str(PRICES[tier])
                    else:
                        T.text(surf, KINDS[item["kind"]][0], (rect.centerx, 585), 16, PAPER, center=True)
                        if hot == key:
                            hint = KINDS[item["kind"]][1]
                T.text(surf, name, (rect.centerx, 554), 19, color, True, center=True)
            if not hint:
                hint = (
                    "Клик по набору · купить за золото"
                    if self.tab == "shop"
                    else "Открой блистер. Выбранные карты попадут в сумку."
                )
        elif self.tab in ("bag", "wax"):
            wax = self.tab == "wax"
            drag_hint = None if wax else self.draw_zones(surf)
            name = "Все карты" if wax else "Сумка"
            T.text(
                surf,
                f"{name}   ·   {len(self.upper)}    /    Страница {1+self.offset//self.n} из {max(1,(len(self.upper)+self.n-1)//self.n)}",
                (31, 126),
                18,
                GOLD,
                True,
            )
            attacks = sum(c.d.get("type") == "attack" for c in self.r.deck)
            moves = sum(c.d["main"].get("target") == "cell_step" for c in self.r.deck)
            subtitle = f"В бою   ·   Атаки {attacks}   ·   Шаги {moves}   ·   Страница {1+self.bottom//self.n} из {max(1,(len(self.r.deck)+self.n-1)//self.n)}"
            T.text(
                surf, f"Печати в запасе  ·  {len(self.s['stock'])}" if wax else subtitle, (31, 407), 18, GOLD, True
            )
            for r, c in self.faces:
                if self.drag == ("card", c.uid):
                    dest = self.destination()
                    if dest and dest[1]:
                        other = dest[1]
                        draw_face(surf, lit_card(surf, r, True), other, self.v.keys(other), opacity=214)
                    else:
                        wash(surf, r, (14, 9, 6), 175)
                    continue
                selected = c is self.picked or c is self.host
                if selected or hot == ("card", c.uid) and (not self.drag or wax or self.destination()):
                    r = lit_card(surf, r, selected or bool(self.drag))
                keys = tuple(m["key"] for m in self.j.slots(c))
                draw_face(surf, r, c, keys)
                if wax:
                    T.text(
                        surf,
                        f"{len(keys)} / {self.v.capacity(c)}" + ("   ·   в бою" if c in self.r.deck else ""),
                        (r.centerx, r.bottom + 11),
                        14,
                        GREEN,
                        center=True,
                    )
            hint = (
                drag_hint or "На карту — обмен. На свободное место — перенос. Колесо листает ряд. Shift · осмотр."
            )
            if not wax and self.picked:
                hint = "Теперь выбери карту другого ряда для обмена. Повторный клик отменяет выбор."
            if wax:
                hint = "Перетащи печать на карту. Для снятия выбери карту и нажми название печати. Колесо листает ряд."
                for i, k in enumerate(self.s["stock"][self.bottom : self.bottom + self.n]):
                    key = ("wax", self.bottom + i)
                    r = self.rects[key]
                    lit = hot == key or self.picked == k
                    if lit:
                        wash(surf, pygame.Rect(r.centerx - 53, r.y - 19, 106, 106), GOLD)
                    if self.drag != key:
                        draw_seal(surf, k, (r.centerx, r.y + 33), 76 if lit else 65)
                    lines(surf, SEALS[k].name, r.x + 6, r.y + 69, r.w - 10, 14, GOLD)
                    if hot == key or self.picked == k:
                        hint = SEALS[k].name + " · " + SEALS[k].text
                if self.host:
                    T.text(
                        surf,
                        self.host.name + "  ·  Снятие за 25 золота   ·   Клик по имени печати",
                        (32, 565),
                        16,
                        DIM,
                    )
                if self.partner:
                    x = next((r.center for r, c in self.faces if c is self.partner), (w // 2, 388))
                    pygame.draw.line(surf, GREEN, x, self.mouse, 3)
        elif self.tab == "hero":
            for k in self.s["vault"]:
                r = self.rects["global", k]
                wash(surf, r.inflate(85, 40), (12, 8, 6), 238)
                if hot == ("global", k):
                    wash(surf, r.inflate(60, 28), (118, 77, 32), 144)
                name, body = GLOBALS[k]
                active = k in self.s["active"]
                T.text(
                    surf,
                    name + ("   ·   активна" if active else ""),
                    (r.x + 14, r.y + 10),
                    18,
                    GREEN if active else GOLD,
                    True,
                )
                lines(surf, body, r.x + 14, r.y + 42, r.w - 28, 16, PAPER)
            hint = f"Активны {len(self.s['active'])} из {self.v.limit}. Клик включает или отключает печать. Стражи открывают места до пяти."
        else:
            for i, (pair, (name, body)) in enumerate(RESONANCES.items()):
                r = pygame.Rect(45, 144 + i * 88, w - 90, 81)
                wash(surf, r.inflate(64, 34), (12, 8, 6), 215)
                known = name in self.s["discoveries"]
                T.text(
                    surf, name if known else "Не открыто", (r.x + 17, r.y + 23), 19, GREEN if known else DIM, True
                )
                T.text(surf, " + ".join(RUNES[k][1] for k in pair), (r.x + 305, r.y + 12), 18, GOLD)
                T.text(
                    surf, body if known else "Поставь обе печати на одну карту.", (r.x + 305, r.y + 43), 16, PAPER
                )
        self.draw_drag(surf)
        lines(surf, self.msg or hint, 181, 735, w - 210, 17, GOLD if self.msg else PAPER)
        if self.reading:
            self.reading.draw(surf, self.mouse)
