"""Стол похода. Вскрытие на основе штатного BlisterOpeningScreen."""

from functools import lru_cache
from pathlib import Path
from math import sin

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
    compact_surface,
    seal_kind,
)
from .run import SEALS, fits
from .voyage import Voyage, TIERS, ART, KINDS, PRICES, SPECS

COLORS = (PAPER, GREEN, (126, 190, 255), (220, 164, 255), GOLD)
ROMAN = ("I", "II", "III", "IV", "V")
TABS = dict(packs="Блистеры", bag="Сумка", wax="Печати", hero="Знаки героя", shop="Торговец", book="Резонансы")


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
            self.table.offset = 0
            if not self.table.s["packs"]:
                self.table.tab = "bag"
                self.table.msg = (
                    "Блистеры открыты. Замени базовые карты: выбери карту сумки и карту колоды — и в путь."
                )
            else:
                self.table.msg = (
                    "В сумке · " + ", ".join(c.name for c in cards) if cards else "Карты обменены на золото"
                )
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
                        f"Цена {c.cost}\n" + " · ".join(M.tag_label(tag) for tag in c.tag_ids[:3]),
                        r.x + 9,
                        r.centery - 48,
                        r.w - 18,
                        15,
                        PAPER,
                    )
            else:
                draw_face(surf, r, c, item["wax"])
            label = ROMAN[item["rank"] - 1]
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
        self.drag = self.origin = None
        self.undo_stack = []
        self.confirm_burn = self.confirm_leave = self.hovered = None
        self.clock = self.hover_age = self.burst = 0
        self.sort_mode = 0
        self.large = True
        self.hand = []
        self.burn_start = 0
        self.reading_offsets = (0, 0)
        self.tab = tab
        self.offset = self.bottom = 0
        self.msg = ""
        self.selected = set()
        self.picked = self.host = self.partner = None
        self.stamp = None
        self.glow = {}
        self.compact = False
        self.leave_rects = {}
        self.relayout(1280, 800)

    @property
    def forced(self):
        return bool(self.s["choices"] or self.s["pending"])

    def cancel_pointer(self):
        super().cancel_pointer()
        self.origin = self.drag = self.grab = None

    def update(self, dt):
        self.clock += dt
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

    def seal_state(self, c, key):
        """Можно ли поставить эту печать или руну на карту. Возвращает (можно, причина)."""
        if c not in self.r.album:
            return False, "Карты нет в сумке"
        if key in self.v.keys(c):
            return False, "Эта печать уже стоит на карте"
        if not fits(c, key):
            return False, "Карта не подходит для этой печати"
        if key in PAIRS or key == "fusion":
            if not any(other is not c for other in self.r.album):
                return False, "Нужна вторая карта"
        if key != "fusion" and len(self.j.slots(c)) >= self.v.capacity(c):
            return False, "Нет свободного гнезда — купи гнездо"
        return True, ""

    def all_basic(self):
        return all(c.category == "basic" for c in self.r.deck)

    def wax_key(self):
        if self.tab != "wax":
            return None
        if self.drag and self.drag[0] == "wax":
            return self.s["stock"][self.drag[1]]
        return self.picked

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

    def ordered(self, row):
        if self.sort_mode == 1:
            return sorted(row, key=lambda c: (c.cost, c.name))
        if self.sort_mode == 2:
            return sorted(row, key=lambda c: (-self.v.rank(c), c.name))
        if self.sort_mode == 3:
            return sorted(row, key=lambda c: (-len(self.j.slots(c)), c.name))
        return row

    def clear_hand(self):
        self.hand.clear()
        self.picked = None

    def choose_card(self, c):
        if self.hand and (self.picked in self.r.deck) != (c in self.r.deck):
            if len(self.hand) > 1:
                self.move_card(self.picked)
            else:
                self.move_card(self.picked, c)
            return
        if c in self.hand:
            self.hand.remove(c)
        else:
            self.hand.append(c)
        self.picked = self.hand[-1] if self.hand else None

    def draw_fan(self, surf, cards, x, y, width):
        visible = cards[-6:]
        n = len(visible)
        step = min(width * 0.56, width * 1.95 / max(1, n - 1))
        tilt = min(13, 28 / max(1, n - 1))
        for i, c in enumerate(visible):
            pos = i - (n - 1) / 2
            rect = pygame.Rect(0, 0, width, round(width * 1.5))
            rect.center = (round(x + pos * step), round(y + abs(pos) * width * 0.09))
            target, dest = pixel_target(surf, rect)
            face = pygame.Surface(dest.size, pygame.SRCALPHA)
            draw_face(face, face.get_rect(), c, self.v.keys(c))
            rotated = pygame.transform.rotozoom(face, -pos * tilt, 1)
            target.blit(rotated, rotated.get_rect(center=dest.center))
        if n > 1:
            T.text(surf, f"×{len(cards)}", (x, y + int(width * 0.6)), 19, PAPER, True, center=True, shadow=True)

    def draw_group_confirm(self, surf):
        x = self.w // 2
        total = self.v.burn_total(self.hand)
        wash(surf, pygame.Rect(x - 720, -160, 1440, 1080), (12, 8, 6), 253)
        self.draw_fan(surf, self.hand, x - 255, 352, 134)
        T.text(surf, f"Сжечь карты ({len(self.hand)})?", (x - 22, 140), 29, GOLD, True)
        for i, c in enumerate(self.hand[self.burn_start : self.burn_start + 7]):
            y = 194 + 30 * i
            T.text(surf, c.name, (x - 22, y), 18, PAPER, True)
            T.text(surf, f"+{self.v.burn_value(c)}", (x + 350, y), 18, GOLD, True)
        if len(self.hand) > 7:
            T.text(
                surf,
                f"Колесо · {self.burn_start+1}–{self.burn_start+7} из {len(self.hand)}",
                (x - 22, 405),
                16,
                GOLD,
            )
        T.text(surf, f"Золото   {self.r.gold}  +  {total}  =  {self.r.gold+total}", (x - 22, 434), 21, GREEN, True)
        count = sum(len(self.j.slots(c)) for c in self.hand)
        lines(
            surf,
            f"Карты исчезнут до конца вылазки. Сгорит печатей — {count}. Связанные печати оставшихся карт вернутся в запас.",
            x - 22,
            470,
            510,
            15,
            PAPER,
        )
        for key, text in [("burn_no", "Отмена · Esc"), ("burn_yes", f"Сжечь · +{total} зол.")]:
            button(surf, self.rects[key], text, self.hit(self.mouse) == key)

    def burn_prompt(self, ev):
        if ev.type == pygame.MOUSEWHEEL:
            self.burn_start = max(0, min(self.burn_start - ev.y, len(self.hand) - 7))
            return
        if (
            ev.type == pygame.KEYDOWN
            and ev.key == pygame.K_ESCAPE
            or ev.type == pygame.MOUSEBUTTONDOWN
            and ev.button == 3
        ):
            self.confirm_burn = None
            self.cancel_pointer()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed_button = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key = self.hit(ev.pos)
            if key == self.pressed_button and key in ("burn_yes", "burn_no"):
                self.activate(key)
            self.cancel_pointer()

    def draw_fire(self, surf, hot):
        zone = self.rects["burn"]
        cx, cy = zone.center
        held = self.card(self.drag[1]) if self.drag else self.picked
        size = 110 if hot else 91
        pulse = int(18 * sin(self.clock * 7) + 10 * sin(self.clock * 13))
        wash(surf, zone.inflate(34, 22), (174, 69, 12), (165 if hot else 80) + pulse)
        target, dest = pixel_target(surf, pygame.Rect(cx - size // 2, cy - size // 2 - 10, size, size))
        target.blit(brazier(dest.w), dest)
        for i in range(10 if hot or self.burst else 4):
            t = (self.clock * (0.55 + i * 0.04) + i * 0.31) % 1
            pygame.draw.circle(
                surf,
                (255, 200 - 65 * int(t * 2), 72),
                (round(cx + 18 * sin(i * 7 + 3 * t)), round(cy - 21 - t * 44)),
                1 + int(t < 0.25),
            )
        label = "Сжечь"
        if held:
            try:
                label = f"+{self.v.burn_total(self.hand or [held])} зол."
            except ValueError:
                label = "Мин. 10"
        T.text(surf, label, (cx, cy + 44), 16, GOLD, True, center=True, shadow=True)
        if self.burst:
            t = 1 - self.burst / 0.8
            for i in range(8):
                x = cx + int(35 * sin(i * 4) * t)
                y = cy - int(125 * t * (1.9 - t)) + i * 3
                pygame.draw.circle(surf, GOLD, (x, y), 4)
                pygame.draw.circle(surf, PAPER, (x - 1, y - 1), 2)
        if hot:
            if not held:
                return "Перетащи карту в жаровню или сначала выбери её. Перед сжиганием появится подтверждение."
            try:
                name = f"карты ({len(self.hand)})" if len(self.hand) > 1 else f"«{held.name}»"
                return (
                    f"Сжечь {name} за {self.v.burn_total(self.hand or [held])} золота · потребуется подтверждение"
                )
            except ValueError as exc:
                return str(exc)

    def draw_confirm(self, surf):
        c = self.confirm_burn
        x = self.w // 2
        wash(surf, pygame.Rect(-self.w // 2, -380, self.w * 2, 1560), (7, 5, 4), 226)
        if len(self.hand) > 1:
            return self.draw_group_confirm(surf)
        r = pygame.Rect(x - 318, 203, 244, 366)
        draw_face(surf, r, c, self.v.keys(c))
        T.text(surf, "Сжечь карту?", (x - 22, 235), 30, GOLD, True)
        lines(surf, c.name, x - 22, 290, 417, 20, PAPER, True)
        n = self.v.burn_value(c)
        T.text(surf, f"Золото   {self.r.gold}  +  {n}  =  {self.r.gold+n}", (x - 22, 334), 22, GREEN, True)
        marks = [SEALS[m["key"]].name for m in self.j.slots(c)]
        details = "Карта исчезнет до конца вылазки."
        if marks:
            details += (
                " Вместе с ней сгорит печать «" + marks[0] + "»."
                if len(marks) == 1
                else f" Сгорят и печати ({len(marks)})."
            )
        if self.j.linked_to(c):
            details += " Связанные печати других карт вернутся в запас."
        lines(surf, details, x - 22, 386, 440, 17, PAPER)
        for key, text in [("burn_no", "Отмена · Esc"), ("burn_yes", f"Сжечь · +{n} зол.")]:
            button(surf, self.rects[key], text, self.hit(self.mouse) == key)

    def draw_zoom(self, surf, hot):
        if self.hover_age < 0.23 or self.hovered != hot or self.drag or self.origin or self.reading:
            return
        if not isinstance(hot, tuple) or hot[0] != "card":
            return
        c = self.card(hot[1])
        src = self.rects[hot]
        r = pygame.Rect(0, 0, 244, 366)
        r.centery = max(315, min(487, src.centery))
        r.x = src.right + 20 if src.centerx < self.w // 2 else src.left - 264
        wash(surf, r.inflate(117, 160), (9, 6, 5), 248)
        draw_face(surf, r, c, self.v.keys(c))
        rank = self.v.rank(c)
        name = TIERS[rank - 1] if rank else "Базовая"
        T.text(
            surf,
            f"{name}   ·   Печати {len(self.j.slots(c))}/{self.v.capacity(c)}",
            (r.centerx, r.bottom + 17),
            16,
            GOLD,
            True,
            center=True,
            shadow=True,
        )

    @property
    def spread(self):
        return self.tab == "bag" and self.large and not self.forced

    def layout_spread(self, deck, control):
        mid = self.w // 2
        self.reserve_area = pygame.Rect(18, 161, mid - 84, 442)
        self.deck_area = self.reserve_area.move(mid + 48, 0)
        self.rects["burn"] = pygame.Rect(mid - 58, 329, 116, 132)
        self.rects["to_deck"] = pygame.Rect(mid - 58, 209, 116, 89)
        self.rects["to_bag"] = pygame.Rect(mid - 58, 492, 116, 89)
        self.bottom = min(self.bottom, max(0, len(deck) - 1) // self.n * self.n)
        self.spreads = []
        for side, area, cards, off in (
            ("upper", self.reserve_area, self.upper, self.offset),
            ("lower", self.deck_area, deck, self.bottom),
        ):
            pages = max(1, (len(cards) + self.n - 1) // self.n)
            current = off // self.n
            self.spreads.append((side, area, len(cards), off, pages))
            # Keep the last page at the same scale as a complete one.
            size = min(284, (area.w - 16 * (self.n - 1)) // self.n)
            visible = cards[off : off + self.n]
            cols = self.n
            if size < 138:
                cols = (self.n + 1) // 2
                size = min(138, (area.w - 16 * (cols - 1)) // cols)
            for i, c in enumerate(visible):
                row, col = divmod(i, cols)
                count = min(cols, len(visible) - row * cols)
                left = area.centerx - ((size + 16) * count - 16) // 2
                rect = pygame.Rect(left + col * (size + 16), 0, size, round(size * 1.5))
                rect.centery = area.centery + (row * 224 - 112 if len(visible) > cols else 0)
                self.rects["card", c.uid] = rect
                self.faces.append((rect, c))
            for suffix, x in (("prev", area.left), ("next", area.right - 116)):
                self.rects[side + suffix] = pygame.Rect(x, 610, 116, 50)
            count = min(pages, 7)
            first = max(0, min(current - count // 2, pages - count))
            for i in range(count):
                self.rects[side + "page", first + i] = pygame.Rect(area.centerx - count * 21 + i * 42, 612, 42, 46)
        control(
            "sort",
            mid - 335,
            673,
            216,
            ("Без сортировки", "По энергии", "По редкости", "По печатям")[self.sort_mode],
        )
        control("density", mid + 119, 673, 216, "Компактный вид")
        control("fewer", mid - 111, 673, 42, "−")
        control("more", mid + 69, 673, 42, "+")
        self.rects["auto_count"] = pygame.Rect(mid - 67, 673, 134, 40)
        if self.undo_stack:
            control("undo", 25, 673, 213, "Отменить · Ctrl+Z")
        if self.picked:
            control(
                "toggle", self.w - 295, 673, 265, "Вернуть в сумку" if self.picked in deck else "Добавить в колоду"
            )

    def draw_spread(self, surf, hot):
        held = self.card(self.drag[1]) if self.drag else self.picked
        page_size = self.s.get("page_size")
        count_label = f"По {self.n} карт" if page_size else f"Авто · {self.n}"
        button(surf, self.rects["auto_count"], count_label, hot == "auto_count", size=15 if page_size else 16)
        for side, area, total, off, pages in self.spreads:
            bag = side == "upper"
            title = "Сумка" if bag else "Колода"
            color = GREEN if not bag else GOLD
            wash(surf, pygame.Rect(area.x - 36, 113, area.w + 72, 60), (10, 9, 5), 219)
            T.text(surf, f"{title}   ·   {total}", (area.x + 13, 124), 24, color, True, shadow=True)
            if total:
                label = f"Карты {off+1}–{min(off+self.n,total)}    ·    Стр. {1+off//self.n} из {pages}"
                T.text(surf, label, (area.right - 148, 141), 17, PAPER, True, center=True, shadow=True)
            else:
                T.text(surf, "Сумка пуста", (area.centerx, area.centery - 22), 24, GOLD, True, center=True)
                T.text(
                    surf,
                    "Новые карты из блистеров появятся здесь",
                    (area.centerx, area.centery + 20),
                    17,
                    PAPER,
                    center=True,
                )
            wash(surf, pygame.Rect(area.x - 42, 595, area.w + 84, 80), (12, 8, 4), 205)
            for suffix, label, sign in (("prev", "Назад", -1), ("next", "Далее", 1)):
                key = side + suffix
                box = self.rects[key]
                enabled = 0 <= off // self.n + sign < pages
                tint = GOLD if enabled else (111, 100, 83)
                if enabled and hot == key:
                    wash(surf, box.inflate(16, 6), (160, 94, 34), 195)
                    tint = PAPER
                x, y = box.center
                x += sign * 43
                pygame.draw.lines(
                    surf, tint, False, [(x - sign * 8, y - 10), (x + sign * 2, y), (x - sign * 8, y + 10)], 3
                )
                T.text(surf, label, (box.centerx - sign * 8, y), 18, tint, True, center=True, shadow=True)
            for key, box in self.rects.items():
                if not isinstance(key, tuple) or key[0] != side + "page":
                    continue
                active = key[1] == off // self.n
                if active or hot == key:
                    wash(surf, box.inflate(10, 8), (146, 86, 32), 220)
                T.text(
                    surf,
                    str(key[1] + 1),
                    box.center,
                    22 if active else 18,
                    GOLD if active else PAPER,
                    True,
                    center=True,
                    shadow=True,
                )
                if active:
                    x, y = box.center
                    pygame.draw.polygon(surf, GOLD, [(x - 12, y + 17), (x, y + 14), (x + 12, y + 17), (x, y + 20)])
        for key, label, sign in (("to_deck", "В колоду", 1), ("to_bag", "В сумку", -1)):
            box = self.rects[key]
            x, y = box.center
            valid = held and (held in self.r.deck) == (sign == -1)
            tint = GREEN if valid else GOLD
            wash(surf, box.inflate(9, 8), (49, 94, 66) if valid or hot == key else (15, 10, 7), 215)
            pygame.draw.rect(
                surf, GREEN if valid or hot == key else (101, 112, 91), box.inflate(2, 2), 2 if valid or hot == key else 1,
                border_radius=7,
            )
            y -= 12
            pygame.draw.line(surf, tint, (x - 24 * sign, y), (x + 24 * sign, y), 3)
            pygame.draw.lines(
                surf, tint, False, [(x + 14 * sign, y - 8), (x + 25 * sign, y), (x + 14 * sign, y + 8)], 3
            )
            T.text(surf, label, (x, y + 25), 17, tint, True, center=True, shadow=True)
        if self.drag:
            dest = self.destination()
            if dest and dest[1]:
                return f"Обменять «{held.name}» и «{dest[1].name}»"
            if dest:
                return "Вернуть в сумку" if held in self.r.deck else "Добавить в колоду"
            return "На карту — обмен. На стрелку — перенос. Колесо листает страницы под курсором."
        if hot in ("more", "fewer", "auto_count"):
            return "Число карт на странице: − и + (2–6). Кнопка с числом включает и выключает «Авто»."
        if hot == "density":
            return "Компактный вид показывает всю сумку и колоду рядами без страниц."
        if self.hand:
            return "Клик по карте меняет выбор. Перетащи веер на другую сторону или в жаровню. Esc · снять выбор."
        return "Клик по карте сумки и карте колоды меняет их местами. Перетаскивание — на свободное место. Shift · осмотр."

    def moving(self):
        if not self.origin or not isinstance(self.pressed_button, tuple):
            return
        if pygame.Vector2(self.origin).distance_to(self.mouse) < 6:
            return
        kind, uid = self.pressed_button
        if kind in ("card", "hand") and self.tab == "bag" or kind == "wax":
            self.drag = ("card", uid) if kind == "hand" else self.pressed_button
            if kind == "wax" or self.card(uid) not in self.hand:
                self.clear_hand()
            self.partner = None
            self.msg = ""

    def card(self, uid):
        return next(c for c in self.r.album if c.uid == uid)

    def destination(self):
        if not self.drag or self.drag[0] != "card":
            return None
        if self.rects["burn"].collidepoint(self.mouse):
            return None
        src = self.card(self.drag[1])
        if self.spread and self.hit(self.mouse) == ("to_bag" if src in self.r.deck else "to_deck"):
            return src, None
        area = self.reserve_area if src in self.r.deck else self.deck_area
        if not area.collidepoint(self.mouse):
            return None
        key = self.hit(self.mouse)
        target = self.card(key[1]) if len(self.hand) < 2 and isinstance(key, tuple) and key[0] == "card" else None
        return src, target

    def move_card(self, src, dst=None):
        before = self.r.deck[:]
        group = list(self.hand) if len(self.hand) > 1 else []
        if group:
            src, dst = group[0], None
        if dst and src in before:
            src, dst = dst, src
        if group:
            self.v.change_many(group)
        else:
            self.v.change(src, dst)
        self.undo_stack.append((before, self.offset, self.bottom))
        self.clear_hand()
        if src in self.r.deck:
            self.bottom = self.ordered(self.r.deck).index(src) // self.n * self.n
        back = dst or (src if src in before else None)
        if back:
            reserve = [c for c in self.r.album if c not in self.r.deck]
            self.offset = self.ordered(reserve).index(back) // self.n * self.n
        self.msg = (
            f"«{src.name}» вместо «{dst.name}»" if dst else f"«{src.name}» " + ("в сумке" if back else "в колоде")
        )
        self.glow_card(src)
        self.glow_card(dst)

        if group:
            self.msg = f"Перенесено карт — {len(group)} · " + ("в сумку" if back else "в колоду")
            for c in group:
                self.glow_card(c)

    def draw_drag(self, surf):
        if not self.drag:
            return
        kind, i = self.drag
        x, y = self.mouse
        if kind == "wax":
            draw_seal(surf, self.s["stock"][i], (x, y - 18), 86)
            return
        c = self.card(i)
        if len(self.hand) > 1:
            self.draw_fan(surf, self.hand, max(120, min(self.w - 120, x)), y - 86 if y > 160 else y + 86, 72)
            return
        # Anchor to the pressed pixel even when the target or page changes.
        rect = self.grab.move(x - self.origin[0], y - self.origin[1]).inflate(8, 12).move(0, -5)
        wash(surf, rect.move(5, 9).inflate(52, 54), (7, 4, 3), 235)
        draw_face(
            surf,
            rect,
            c,
            self.v.keys(c),
            opacity=(
                115
                if self.hit(self.mouse) in ("burn", "to_deck", "to_bag")
                else 148 if self.destination() and self.destination()[1] else 240
            ),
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
        self.confirm_leave = None
        self.stamp = None
        self.undo_stack.clear()
        self.tab = tab
        self.clear_hand()
        self.reading_offsets = (0, 0)
        self.picked = self.host = self.partner = None
        self.offset = self.bottom = 0
        self.msg = ""
        self.selected.clear()

    def relayout(self, width, height):
        if getattr(self, "w", width) != width:
            self.cancel_pointer()
        self.w = width
        self.n = max(10, (width - 64) // 140)
        if self.tab == "bag":
            self.n = (
                max(2, min(6, self.s.get("page_size") or (width // 2 - 68) // 265))
                if self.large
                else 2 * ((width - 139) // 79)
            )
        self.bottom -= self.bottom % self.n
        if self.tab in ("bag", "wax"):
            self.offset -= self.offset % self.n
        self.rects = {}
        self.controls = {}
        self.faces = []
        self.pieces = []
        self.leave_rects = {
            "leave_no": pygame.Rect(width // 2 - 336, 472, 276, 52),
            "leave_yes": pygame.Rect(width // 2 + 42, 472, 306, 52),
        } if self.confirm_leave else {}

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
            elif not self.s["packs"]:
                control("open_bag", width // 2 - 170, 430, 340, "Собрать колоду →", 54)
            if len(stock) > 5:
                control("prev", 35, 608, 123, "‹ Назад")
                control("next", width - 158, 608, 123, "Далее ›")
        elif self.tab in ("bag", "wax"):
            deck = self.ordered(self.r.deck) if self.tab == "bag" else self.r.deck
            reserve = [c for c in self.r.album if c not in deck]
            if self.tab == "bag":
                reserve = self.ordered(reserve)
            self.upper = reserve if self.tab == "bag" else deck + reserve
            if self.tab == "wax" and self.picked:
                self.upper = sorted(self.upper, key=lambda c: not self.seal_state(c, self.picked)[0])
            self.offset = min(self.offset, max(0, len(self.upper) - 1) // self.n * self.n)
            if self.tab == "bag":
                self.rects["burn"] = pygame.Rect(width - 124, 340, 112, 119)
                if len(self.hand) > 1:
                    self.rects["hand", self.picked.uid] = pygame.Rect(8, 717, 150, 82)
                if self.confirm_burn:
                    self.rects["burn_no"] = pygame.Rect(width // 2 - 24, 510, 166, 52)
                    self.rects["burn_yes"] = pygame.Rect(width // 2 + 162, 510, 223, 52)
                    if len(self.hand) > 1:
                        for k in ("burn_no", "burn_yes"):
                            self.rects[k].y = 554
                if self.spread:
                    self.layout_spread(deck, control)
                    return
                criterion = ("Без сортировки", "По энергии", "По редкости", "По печатям")[self.sort_mode]
                control("sort", width // 2 - 222, 119, 218, criterion, 35)
                control("density", width // 2 + 12, 119, 202, "Крупный вид", 35)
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
                if self.picked not in deck or len(deck) - len(self.hand) >= 10:
                    control("offer_fire", width - 278, 678, 238, f"Сжечь · +{self.v.burn_total(self.hand)} зол.")
        elif self.tab == "hero":
            for i, key in enumerate(self.s["vault"]):
                self.rects["global", key] = pygame.Rect(
                    30 + (i % 3) * ((width - 60) // 3), 148 + (i // 3) * 124, (width - 75) // 3, 116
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
            over_reserve = self.mouse[0] < self.w // 2 if self.spread else self.mouse[1] < 402
            if over_reserve:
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
        if self.confirm_burn:
            return self.burn_prompt(ev)
        if self.confirm_leave:
            return self.leave_prompt(ev)
        if ev.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            self.moving()
        if self.drag and ev.type == pygame.KEYDOWN and ev.key not in (pygame.K_LEFT, pygame.K_RIGHT):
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
            if drag and drag[0] == "card" and end == "burn":
                self.picked = self.card(drag[1])
                if not self.hand:
                    self.hand = [self.picked]
                self.activate("burn")
            elif dest:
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
                    self.clear_hand()
                    self.partner = None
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

    def leave_prompt(self, ev):
        if (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE
                or ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3):
            self.confirm_leave = None
            self.change_tab("bag")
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

    def launch_from_table(self):
        if self.j.phase == "reward":
            self.game.camp()
        else:
            self.v.launch()
            self.game.battle()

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
            self.change_tab("bag")
            self.msg = "Замени базовые карты: выбери карту в сумке и карту в колоде."
        elif key == "open_bag":
            self.change_tab("bag")
        elif key == "undo":
            self.r.deck, self.offset, self.bottom = self.undo_stack.pop()
            self.clear_hand()
            self.j.save()
            self.msg = "Изменение отменено"
        elif isinstance(key, tuple) and key[0] in ("upperpage", "lowerpage"):
            if key[0] == "upperpage":
                self.offset = key[1] * self.n
            else:
                self.bottom = key[1] * self.n
        elif key in ("to_deck", "to_bag"):
            if not self.picked or (self.picked in self.r.deck) != (key == "to_bag"):
                raise ValueError("Сначала выбери карту " + ("в сумке" if key == "to_deck" else "в колоде"))
            self.move_card(self.picked)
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
        elif key in ("more", "fewer", "auto_count"):
            if key == "auto_count":
                self.s.pop("page_size", None)
            else:
                self.s["page_size"] = max(2, min(6, self.n + (1 if key == "more" else -1)))
            self.j.save()
        elif key == "sort":
            self.sort_mode = (self.sort_mode + 1) % 4
            self.offset = self.bottom = 0
            self.reading_offsets = (0, 0)
        elif key == "density":
            if self.large:
                self.reading_offsets = (self.offset, self.bottom)
            else:
                # Restore the reading position unless the overview changed pages.
                left, right = self.reading_offsets
                if left // self.n == self.offset // self.n:
                    self.offset = left
                if right // self.n == self.bottom // self.n:
                    self.bottom = right
            self.large = not self.large
            if self.large and self.picked:
                if self.picked in self.r.deck:
                    self.bottom = self.ordered(self.r.deck).index(self.picked)
                else:
                    self.offset = self.upper.index(self.picked)
        elif key in ("burn", "offer_fire"):
            if not self.picked:
                raise ValueError("Выбери карту или перенеси её в жаровню")
            self.v.burn_total(self.hand)
            self.burn_start = 0
            self.confirm_burn = self.picked
        elif key == "burn_yes" and self.confirm_burn:
            c = self.confirm_burn
            gain = self.v.burn_many(self.hand)
            label = f"Сожжено карт — {len(self.hand)}" if len(self.hand) > 1 else f"«{c.name}» сгорела"
            self.confirm_burn = None
            self.clear_hand()
            self.msg = f"{label}   ·   +{gain} золота"
            self.undo_stack.clear()
            self.burst = 0.8
        elif key == "burn_no":
            self.confirm_burn = None
        elif key == "toggle":
            self.move_card(self.picked)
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
                key = self.j.slots(self.host)[i]["key"]
                self.v.extract(self.host, i)
                self.stamp_seal(key, self.host.uid)
                self.msg = f"{seal_kind(key)} снята · «{SEALS[key].name}» · −25 золота"
                self.slot = 0
            elif kind == "wax":
                self.picked = self.s["stock"][i]
                self.partner = None
                self.host = None
            elif kind == "hand":
                self.clear_hand()
            elif kind == "card":
                c = next(c for c in self.r.album if c.uid == i)
                if self.tab == "bag":
                    self.choose_card(c)
                elif self.partner:
                    host = self.partner
                    key = self.picked
                    self.v.install(host, key, c)
                    self.stamp_seal(key, host.uid)
                    if key == "fusion":
                        self.msg = f"Слияние: «{c.name}» поглощена картой «{host.name}»"
                    else:
                        self.msg = f"{seal_kind(key)} установлена · «{SEALS[key].name}» на «{host.name}»"
                    self.partner = self.picked = None
                elif self.picked in PAIRS or self.picked == "fusion":
                    ok, reason = self.seal_state(c, self.picked)
                    if not ok:
                        raise ValueError(reason)
                    self.partner = self.host = c
                    self.msg = (
                        "Выбери вторую карту"
                        if self.picked != "fusion"
                        else "Выбери карту сумки без печатей. Она исчезнет навсегда!"
                    )
                elif self.picked:
                    ok, reason = self.seal_state(c, self.picked)
                    if not ok:
                        raise ValueError(reason)
                    key = self.picked
                    self.v.install(c, key)
                    self.stamp_seal(key, c.uid)
                    self.msg = f"{seal_kind(key)} установлена · «{SEALS[key].name}» на «{c.name}»"
                    self.host, self.slot = c, 0
                    self.picked = None
                else:
                    self.host, self.slot = c, 0

    def draw_stamp(self, surf):
        if not self.stamp or self.clock >= self.stamp[2]:
            return
        key, uid, until, start = self.stamp
        rect = self.rects.get(("card", uid))
        if not rect:
            return
        progress = min(1.0, max(0.0, (self.clock - start) / max(0.01, until - start)))
        size = round(78 + 26 * progress)
        wash(surf, rect.inflate(26, 26), GREEN if progress < 0.6 else GOLD, int(200 * (1 - progress * 0.65)))
        # Печать всплывает над картой и рассеивается.
        draw_seal(surf, key, rect.center, size, -8)

    def draw_leave_confirm(self, surf):
        w = self.w
        wash(surf, pygame.Rect(-w // 2, -380, w * 2, 1560), (7, 5, 4), 228)
        T.text(surf, "В колоде только базовые карты", (w // 2, 236), 32, GOLD, True, center=True)
        lines(
            surf,
            "Блистеры открыты, но ни одна карта не заменила базовую: в колоде всё ещё 10 базовых карт. "
            "Замени хотя бы одну карту в «Сумке» — или всё равно выйди в бой.",
            w // 2 - 430,
            306,
            860,
            19,
            PAPER,
        )
        T.text(
            surf,
            "Базовые карты слабее карт из блистеров: без замены первый бой будет труднее.",
            (w // 2, 408),
            17,
            DIM,
            center=True,
        )
        no, yes = self.leave_rects["leave_no"], self.leave_rects["leave_yes"]
        button(surf, no, "К сумке · Esc", no.collidepoint(self.mouse), size=17)
        button(surf, yes, "Всё равно в бой · Enter", yes.collidepoint(self.mouse), size=17)

    def draw(self, surf):
        self.compact = compact_surface(surf)
        w, h = wide_layout(surf)
        self.relayout(w, h)
        _blister_table(surf, w, h, 210)
        hot = self.hit(self.mouse)
        fs = (lambda n: round(n * 1.18)) if self.compact else (lambda n: n)
        draft = self.j.phase == "draft"
        title = "Сборы перед походом" if draft else f"Круг {self.j.cycle+1}   ·   Побед {self.r.fight}"
        T.text(surf, title + "   /   " + self.r.hero_name, (30, 20), fs(26), PAPER, True)
        if self.tab in ("bag", "wax") and not self.forced:
            counters = f"Блистеры {len(self.s['packs'])}    Золото {self.r.gold}"
        else:
            counters = (
                f"Колода {len(self.r.deck)}    Сумка {len(self.r.album)-len(self.r.deck)}"
                f"    Блистеры {len(self.s['packs'])}    Золото {self.r.gold}"
            )
        cw = T.font(18, True).size(counters)[0]
        T.text(surf, counters, (w - 30 - cw, 27), 18, GOLD, True)
        if draft:
            steps = self.draft_steps()
            current = next((i for i, step in enumerate(steps) if not step[1]), len(steps))
            x = 30
            for i, (label, done, extra) in enumerate(steps):
                text = label + (f" · {extra}" if extra else "") + (" · готово" if done else "")
                color = GREEN if done else GOLD if i == current else DIM
                T.text(surf, text, (x, 53), fs(14), color, True)
                x += T.font(fs(14), True).size(text)[0]
                if i < len(steps) - 1:
                    T.text(surf, "→", (x + 9, 53), fs(14), DIM, True)
                    x += 28
        for key, label in self.controls.items():
            enabled = bool(self.selected) if key == "take" else True
            button(
                surf,
                self.rects[key],
                label,
                key == hot or key == self.tab,
                on=enabled,
                size=fs(15),
            )
        hint = ""
        if self.forced:
            row = None if self.s["choices"] else self.s["pending"][0]
            if row and "uid" in row:
                text = "Адаптация  ·  " + next(c.name for c in self.r.album if c.uid == row["uid"])
            elif not row:
                text = "Знак героя   ·   выбери один"
            else:
                text = f"Награда   ·   выбери {row['take']}"
            T.text(surf, text, (w // 2, 112), fs(27), GOLD, True, center=True)
            keys = self.s["choices"] or row["keys"]
            for idx, k in enumerate(keys):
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
                if k in self.selected:
                    pygame.draw.rect(surf, GREEN, r.inflate(4, 4), 3, border_radius=8)
                number = str(idx + 1)
                badge = (r.x + 16, r.y + 16)
                pygame.draw.circle(surf, (22, 43, 36), badge, 14)
                pygame.draw.circle(surf, GOLD, badge, 14, 1)
                T.text(surf, number, badge, 15, PAPER, True, center=True)
                if row:
                    T.text(surf, seal_kind(k), (r.centerx, r.y + 150), fs(15),
                           GREEN if k in RUNES else GOLD, center=True)
                y = lines(surf, name, r.x + 17, r.y + (172 if row else 154), r.w - 34, 20, GOLD, True)
                lines(surf, body, r.x + 17, y + 11, r.w - 34, 17, PAPER)
                if k in self.selected:
                    T.text(surf, "Выбрано", (r.centerx, r.bottom + 8), 17, GREEN, True, center=True)
            hint = "Клик или 1–5 · выбери награду, затем «Забрать · Enter»"
            if draft and not row:
                hint = "Шаг 1 из 3: выбери знак героя. Дальше — три блистера и сборка колоды."
        elif self.tab in ("packs", "shop"):
            if not self.pieces:
                msg = (
                    "Блистеры открыты. Собери колоду в «Сумке»."
                    if self.tab == "packs"
                    else "Всё куплено. Возвращайся после следующего боя."
                )
                T.text(surf, msg, (w // 2, 330), fs(25), GOLD, True, center=True)
            for i, item in enumerate(self.pieces):
                if item is None:
                    continue
                key = ("pack", i + self.offset)
                rect = self.rects[key]
                if isinstance(item, str):
                    draw_seal(surf, "forge" if item == "global" else "relay", rect.center, 168)
                    name = "Знак героя · 120" if item == "global" else "Печати · 2 из 5 · 60"
                    if hot == key:
                        hint = (
                            "Знак героя: выбери один из трёх. Действует до конца похода."
                            if item == "global"
                            else "Две случайные печати на карты из запаса."
                        )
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
                        T.text(surf, KINDS[item["kind"]][0], (rect.centerx, 585), fs(16), PAPER, center=True)
                        if hot == key:
                            hint = KINDS[item["kind"]][1]
                T.text(surf, name, (rect.centerx, 554), fs(19), color, True, center=True)
            if not hint:
                hint = (
                    "Клик по набору · купить за золото"
                    if self.tab == "shop"
                    else "Открой блистер. Выбранные карты попадут в сумку, затем замени базу в «Сумке»."
                )
            if self.tab == "packs" and not self.pieces:
                hint = "Нажми «Собрать колоду →», чтобы заменить базовые карты."
        elif self.tab in ("bag", "wax"):
            wax = self.tab == "wax"
            drag_hint = None if wax else self.draw_spread(surf, hot) if self.spread else self.draw_zones(surf)
            waxkey = self.wax_key() if wax else None
            if not self.spread:
                if wax:
                    title = f"Печати на картах   ·   {len(self.upper)}"
                    if len(self.upper) > self.n:
                        title += f"     {1+self.offset//self.n} / {(len(self.upper)+self.n-1)//self.n}"
                    T.text(surf, title, (31, 126), fs(18), GOLD, True)
                    if waxkey in SEALS:
                        ok_n = sum(1 for c in self.r.album if self.seal_state(c, waxkey)[0])
                        info = f"{seal_kind(waxkey)} «{SEALS[waxkey].name}»   ·   Подходит карт: {ok_n}"
                        if not ok_n:
                            info = f"{seal_kind(waxkey)} «{SEALS[waxkey].name}»   ·   Нет подходящих карт"
                        T.text(surf, info, (31, 407), fs(17), GREEN if ok_n else GOLD, True)
                    else:
                        T.text(surf, f"Печати и руны в запасе   ·   {len(self.s['stock'])}", (31, 407), fs(18), GOLD, True)
                else:
                    title = f"Сумка   ·   {len(self.upper)}"
                    if len(self.upper) > self.n:
                        title += f"     {1+self.offset//self.n} / {(len(self.upper)+self.n-1)//self.n}"
                    T.text(surf, title, (31, 126), fs(18), GOLD, True)
                    if draft:
                        basics = sum(c.category == "basic" for c in self.r.deck)
                        subtitle = (
                            f"Колода   ·   {len(self.r.deck)}       Базовых {basics}   ·   "
                            f"Новых {len(self.r.deck) - basics}"
                        )
                    else:
                        attacks = sum(c.d.get("type") == "attack" for c in self.r.deck)
                        moves = sum(c.d["main"].get("target") == "cell_step" for c in self.r.deck)
                        subtitle = f"Колода   ·   {len(self.r.deck)}       Атаки {attacks}   ·   Шаги {moves}"
                    if len(self.r.deck) > self.n:
                        subtitle += f"     {1+self.bottom//self.n} / {(len(self.r.deck)+self.n-1)//self.n}"
                    T.text(surf, subtitle, (31, 407), fs(18), GOLD, True)
            for r, c in self.faces:
                if self.drag and len(self.hand) > 1 and c in self.hand:
                    draw_face(surf, r, c, self.v.keys(c), opacity=85)
                    continue
                if self.drag == ("card", c.uid):
                    dest = self.destination()
                    if dest and dest[1]:
                        other = dest[1]
                        draw_face(surf, lit_card(surf, r, True), other, self.v.keys(other), opacity=214)
                    else:
                        wash(surf, r, (14, 9, 6), 175)
                    continue
                selected = c in self.hand or c is self.picked or c is self.host
                wax_ok = True
                if wax and waxkey in SEALS:
                    wax_ok = self.seal_state(c, waxkey)[0]
                if selected or hot == ("card", c.uid) and (not self.drag or wax or self.destination()):
                    r = lit_card(surf, r, selected or bool(self.drag))
                keys = tuple(m["key"] for m in self.j.slots(c))
                draw_face(surf, r, c, keys)
                if self.glow.get(c.uid, 0) > self.clock:
                    pygame.draw.rect(surf, GOLD, r.inflate(8, 8), 3, border_radius=5)
                if c in self.hand:
                    p = (r.right - 15, r.top + 16)
                    pygame.draw.circle(surf, (25, 53, 43), p, 15)
                    pygame.draw.circle(surf, GREEN, p, 15, 2)
                    T.text(surf, str(self.hand.index(c) + 1), p, 15, PAPER, True, center=True)
                if not wax and draft and c in self.upper and c.category != "basic":
                    badge = pygame.Rect(r.right - 61, r.y + 5, 56, 20)
                    pygame.draw.rect(surf, (25, 50, 41), badge, border_radius=4)
                    pygame.draw.rect(surf, GREEN, badge, 1, border_radius=4)
                    T.text(surf, "Новая", badge.center, 12, GREEN, True, center=True)
                if wax:
                    if waxkey in SEALS:
                        if wax_ok:
                            pygame.draw.rect(surf, GREEN, r.inflate(4, 4), 2, border_radius=4)
                        else:
                            wash(surf, r, (12, 9, 7), 165)
                    T.text(
                        surf,
                        f"{len(keys)} / {self.v.capacity(c)}" + ("   ·   в бою" if c in self.r.deck else ""),
                        (r.centerx, r.bottom + 11),
                        fs(14),
                        GREEN if wax_ok else DIM,
                        center=True,
                    )
            hint = (
                drag_hint or "На карту — обмен. На свободное место — перенос. Колесо листает ряд. Shift · осмотр."
            )
            if not wax and self.picked and not self.spread:
                hint = "Выбери ещё карты в этом ряду или перетащи выбранные в другой ряд. Esc · снять выбор."
            if not wax and draft and not self.drag and not self.picked and not self.hand:
                hint = "Шаг 3: замени базовые карты — выбери карту сумки и карту колоды или перетащи на свободное место."
            if self.drag and len(self.hand) > 1:
                count = len(self.hand)
                new_size = len(self.r.deck) + (-count if self.picked in self.r.deck else count)
                hint = (
                    f"Выбрано карт — {count}. Перетащи на другую сторону без обмена. В колоде станет {new_size}."
                    if new_size >= 10
                    else "В колоде должно остаться хотя бы 10 карт. Уменьши выбор."
                )
            if wax:
                hover_seal = None
                for i, k in enumerate(self.s["stock"][self.bottom : self.bottom + self.n]):
                    key = ("wax", self.bottom + i)
                    r = self.rects[key]
                    lit = hot == key or self.picked == k
                    if lit:
                        wash(surf, pygame.Rect(r.centerx - 53, r.y - 19, 106, 106), GOLD)
                    if self.drag != key:
                        draw_seal(surf, k, (r.centerx, r.y + 33), 76 if lit else 65)
                    lines(surf, SEALS[k].name, r.x + 6, r.y + 66, r.w - 10, fs(14), GOLD)
                    T.text(surf, seal_kind(k), (r.x + 6, r.y + 87), fs(12), GREEN if k in RUNES else DIM)
                    if hot == key:
                        hover_seal = k
                active = hover_seal or waxkey
                if active in SEALS:
                    hint = f"{seal_kind(active)} «{SEALS[active].name}»: {SEALS[active].text}"
                    if self.drag:
                        hovered = hot if isinstance(hot, tuple) and hot[0] == "card" else None
                        if hovered:
                            hc = self.card(hovered[1])
                            ok, reason = self.seal_state(hc, active)
                            hint = (
                                f"Установить «{SEALS[active].name}» на «{hc.name}»"
                                if ok
                                else f"Не подходит для «{hc.name}»: {reason}"
                            )
                        else:
                            hint = "Отпусти печать на подсвеченной карте. Esc · отмена."
                    else:
                        ok_n = sum(1 for c in self.r.album if self.seal_state(c, active)[0])
                        if not ok_n:
                            hint = (
                                f"{seal_kind(active).capitalize()} «{SEALS[active].name}»: нет подходящих карт — "
                                "выбери другую карту или купи гнездо."
                            )
                        hint += "   ·   Клик по совместимой карте ставит, Esc · снять выбор."
                else:
                    hint = (
                        "Выбери печать или руну в запасе, затем совместимую карту — или перетащи печать на карту. "
                        "Колесо листает ряд."
                    )
                if self.host:
                    T.text(
                        surf,
                        f"{self.host.name}  ·  печатей {len(self.j.slots(self.host))}/{self.v.capacity(self.host)}"
                        "  ·  снятие 25 золота",
                        (32, 566),
                        fs(16),
                        DIM,
                    )
                if self.partner:
                    x = next((r.center for r, c in self.faces if c is self.partner), (w // 2, 388))
                    pygame.draw.line(surf, GREEN, x, self.mouse, 3)
        elif self.tab == "hero":
            active_count, limit = len(self.s["active"]), self.v.limit
            T.text(surf, "Знаки героя", (31, 121), fs(20), GOLD, True)
            shown = min(active_count, limit)
            T.text(surf, f"выбрано {shown} из {limit}", (208, 124), fs(16), GREEN if active_count else PAPER, True)
            T.text(surf, "слоты", (w - 298, 124), fs(14), DIM)
            for i in range(5):
                p = (w - 222 + i * 24, 132)
                if i < shown:
                    pygame.draw.circle(surf, GREEN, p, 8)
                elif i < limit:
                    pygame.draw.circle(surf, GOLD, p, 8, 2)
                else:
                    pygame.draw.circle(surf, (95, 108, 95), p, 8, 1)
            for k in self.s["vault"]:
                r = self.rects["global", k]
                active = k in self.s["active"]
                fill = (37, 68, 54) if active else (26, 43, 39)
                border = GREEN if active else (101, 117, 97)
                if hot == ("global", k):
                    fill = (49, 86, 66) if active else (35, 57, 49)
                    border = GOLD
                pygame.draw.rect(surf, fill, r, border_radius=7)
                pygame.draw.rect(surf, border, r, 2 if active or hot == ("global", k) else 1, border_radius=7)
                draw_seal(surf, "hero_" + k, (r.x + 52, r.centery), 74)
                name, body = GLOBALS[k]
                T.text(surf, name, (r.x + 100, r.y + 11), fs(19), GREEN if active else GOLD, True)
                badge = "Активен" if active else "Выключен"
                bsize = fs(14)
                bw = T.font(bsize, True).size(badge)[0]
                T.text(surf, badge, (r.right - 14 - bw, r.y + 15), bsize, GREEN if active else DIM, True)
                lines(surf, body, r.x + 100, r.y + 42, r.w - 114, fs(16), PAPER)
            hint = (
                f"Знаки героя: активны {active_count} из {limit}. Клик по плитке включает или выключает знак. "
                "Стражи открывают слоты до пяти."
            )
        else:
            T.text(surf, "Резонансы печатей", (31, 121), fs(20), GOLD, True)
            gap = 16
            cw = (w - 60 - gap) // 2
            ch = 160
            for i, (pair, (name, body)) in enumerate(RESONANCES.items()):
                col, row = i % 2, i // 2
                r = pygame.Rect(30 + col * (cw + gap), 148 + row * (ch + 14), cw, ch)
                known = name in self.s["discoveries"]
                pygame.draw.rect(surf, (32, 57, 48) if known else (23, 38, 34), r, border_radius=7)
                pygame.draw.rect(surf, GREEN if known else (90, 105, 91), r, 2 if known else 1, border_radius=7)
                draw_seal(surf, pair[0], (r.x + 46, r.y + 62), 62)
                T.text(surf, "+", (r.x + 86, r.y + 50), 22, GOLD, True, center=True)
                draw_seal(surf, pair[1], (r.x + 126, r.y + 62), 62)
                if not known:
                    wash(surf, pygame.Rect(r.x + 12, r.y + 28, 148, 68), (13, 10, 9), 160)
                T.text(surf, name if known else "Не открыто", (r.x + 180, r.y + 16), fs(20), GREEN if known else GOLD, True)
                T.text(surf, " + ".join(RUNES[k][1] for k in pair), (r.x + 180, r.y + 45), fs(16), GOLD)
                lines(
                    surf,
                    body if known else "Поставь обе печати на одну карту — резонанс откроется.",
                    r.x + 180,
                    r.y + 76,
                    r.w - 198,
                    fs(16),
                    PAPER,
                )
            hint = "Резонанс открывается сам, когда обе печати стоят на одной карте. Найденные резонансы сохраняются."
        fire_hint = None
        if self.tab == "bag" and not self.forced:
            fire_hint = self.draw_fire(surf, hot == "burn")
        self.draw_drag(surf)
        focus = (
            self.card(hot[1])
            if isinstance(hot, tuple) and hot[0] == "card"
            else (None if self.msg else self.picked)
        )
        if (
            self.spread
            and hot not in ("more", "fewer", "auto_count")
            and focus
            and not self.drag
            and not self.confirm_burn
            and not fire_hint
        ):
            text = " ".join(focus.text("main").split())
            wash(surf, pygame.Rect(90, 697, w + 90, 125), (10, 8, 6), 235)
            lines(surf, f"{focus.name}   ·   {text}", 181, 724, w - 210, 19, PAPER, bottom=799)
        else:
            lines(
                surf,
                fire_hint or self.msg or hint,
                181,
                735,
                w - 210,
                17,
                GOLD if self.msg or fire_hint else PAPER,
            )
        if len(self.hand) > 1 and not self.drag and not self.confirm_burn and not self.confirm_leave:
            self.draw_fan(surf, self.hand, 83, 750, 44)
        self.draw_stamp(surf)
        if self.confirm_burn:
            self.draw_confirm(surf)
        elif self.confirm_leave:
            self.draw_leave_confirm(surf)
        elif self.tab in ("bag", "wax") and not self.forced and not self.spread:
            self.draw_zoom(surf, hot)
        if self.reading:
            self.reading.draw(surf, self.mouse)
