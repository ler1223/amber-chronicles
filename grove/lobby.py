"""Выбор героя и сборка стартовой колоды для Большой вылазки."""
from functools import lru_cache
from pathlib import Path
import pygame
from deck.screens.rendering import wide_layout
from ui import theme as T
from .panels import (Page, GroveInspector, GREEN, GOLD, PAPER, DIM, button,
                     draw_face, draw_art_slice, frame, lines, pixel_target, draw_backdrop,
                     compact_surface, ease_scroll)
from .roster import NAMES


def fit_line(text, size, width):
    if T.font(size).size(text)[0] <= width:
        return text
    while text and T.font(size).size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


@lru_cache(maxsize=12)
def portrait(hero, size):
    path = Path(__file__).resolve().parents[1] / "assets/ui/hero_menu" / (hero+"-scene.png")
    img = pygame.image.load(str(path))
    factor = min(img.get_width()/size[0], img.get_height()/size[1])
    crop = pygame.Rect(0, 0, round(size[0]*factor), round(size[1]*factor))
    crop.center = img.get_rect().center
    return pygame.transform.scale(img.subsurface(crop), size)


@lru_cache(maxsize=16)
def hero_portrait(hero, size):
    """Лицо героя из его портрета в галерее Рощи для панели боя."""
    crop = {"pyro": (122, 115), "merc": (178, 100), "hunter": (200, 112)}.get(hero, (122, 115))
    face = portrait(hero, (480, 720)).subsurface((*crop, 148, 148))
    tile = pygame.Surface((size, size), pygame.SRCALPHA)
    tile.blit(pygame.transform.smoothscale(face, tile.get_size()), (0, 0))
    mask = pygame.Surface(tile.get_size(), pygame.SRCALPHA)
    radius = size // 2 - 1
    pygame.draw.circle(mask, "white", mask.get_rect().center, radius)
    tile.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    border = {"pyro": (185, 92, 32), "merc": (186, 148, 82), "hunter": (111, 160, 112)}.get(hero, (185, 92, 32))
    pygame.draw.circle(tile, border, tile.get_rect().center, radius, max(1, size // 32))
    return tile


@lru_cache(maxsize=8)
def pyro_portrait(size):
    return hero_portrait("pyro", size)


class Gallery(Page):
    def __init__(self, game):
        super().__init__(game, "Лунная роща", "", list(NAMES))
        self.select(self.options.index(game.journey.hero))
        self.relayout(1280, 800)

    def relayout(self, width, height):
        self.mid = width//2
        step = min(420, (width-64)//4)
        self.tiles = [pygame.Rect(self.mid+(i-2)*step+6, 142, step-12, 392) for i in range(4)]
        self.CONFIRM = pygame.Rect(self.tiles[-1].right-255, 621, 239, 57)
        self.puzzle_rect = pygame.Rect(self.tiles[-1].right-230, 38, 230, 42)
        self.short_rect = pygame.Rect(self.tiles[-1].right-458, 38, 218, 42)
        self.book_rect = pygame.Rect(self.tiles[0].left, 38, 232, 42)
        self.lab_rect = pygame.Rect(self.book_rect.x, 88, self.book_rect.w, 34)

    def book(self, shortcut=""):
        from .elf_lobby import CardBook
        self.game.scene = CardBook(self.game, self.options[self.index], lambda: setattr(self.game, "scene", self),
                                   shortcut=shortcut)

    def start_lab(self):
        self.game.card_lab(hero=self.options[self.index])

    def hit(self, pos):
        if self.CONFIRM.collidepoint(pos):
            return "confirm"
        if self.puzzle_rect.collidepoint(pos):
            return "puzzle"
        if self.short_rect.collidepoint(pos):
            return "short"
        if self.book_rect.collidepoint(pos):
            return "book"
        if self.lab_rect.collidepoint(pos):
            return "lab"
        return next((i for i,r in enumerate(self.tiles) if r.collidepoint(pos)), None)

    def confirm(self):
        self.game.choose_hero(self.options[self.index])

    def start_puzzle(self):
        self.game.puzzle(hero=self.options[self.index])

    def start_short(self):
        self.game.short_run(hero=self.options[self.index])

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.confirm()
            elif ev.key == pygame.K_p:
                self.start_puzzle()
            elif ev.key == pygame.K_b:
                self.start_short()
            elif ev.key == pygame.K_v:
                self.start_lab()
            elif ev.key == pygame.K_c:
                self.book(getattr(ev, "unicode", ""))
            elif ev.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):
                self.select((self.index + (-1 if ev.key == pygame.K_LEFT else 1))%4)
            elif pygame.K_1 <= ev.key <= pygame.K_4:
                self.select(ev.key-pygame.K_1)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed_button = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed_button = self.pressed_button, None
            if key is not None and key == self.hit(ev.pos):
                if key == "confirm" or key == self.index:
                    self.confirm()
                elif key == "puzzle":
                    self.start_puzzle()
                elif key == "short":
                    self.start_short()
                elif key == "book":
                    self.book()
                elif key == "lab":
                    self.start_lab()
                else:
                    self.select(key)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        small = compact_surface(surf)
        draw_backdrop(surf, "swamp", camp=True)
        button(surf, self.book_rect, "Карты героев · C", hot=self.hit(self.mouse) == "book", size=17)
        button(surf, self.lab_rect, "Полигон карт · V", hot=self.hit(self.mouse) == "lab", size=16)
        T.text(surf, self.title, ((self.book_rect.right + self.short_rect.left)//2, 55), 36, PAPER, True, center=True, shadow=True)
        T.text(surf, "Три школы и Большая вылазка   ·   выбери героя", (self.mid, 100), 21 if not small else 22, GOLD, center=True)
        hot = self.hit(self.mouse)
        button(surf, self.puzzle_rect, "Загадка Рощи · P", hot == "puzzle", size=16 if not small else 17)
        button(surf, self.short_rect, "Короткий забег · B", hot == "short", size=16 if not small else 17)
        for i, (hero, tile) in enumerate(zip(self.options, self.tiles)):
            j = self.game.profiles[hero]
            r = tile.move(0, -9 if self.index == i else -4 if hot == i else 0)
            frame(surf, r)
            art = pygame.Rect(r.x + 5, r.y + 5, r.w - 10, 278)
            target, dest = pixel_target(surf, art)
            target.blit(portrait(hero, dest.size), dest)
            if self.index == i or hot == i:
                pygame.draw.rect(surf, GOLD if self.index == i else GREEN, r, 2, 6)
            T.text(surf, NAMES[hero], (r.centerx, r.y + 304), 25, GOLD if self.index == i else PAPER, True, center=True)
            cleared = len(j.cleared & {1, 2, 3})
            in_run = j.phase in ("battle", "reward", "draft", "between")
            progress = f"В пути   ·   Побед {j.run.fight}" if in_run else f"Пройдено школ: {cleared}/3"
            T.text(surf, progress, (r.centerx, r.y + 340), 16 if not small else 17, GREEN if in_run else PAPER, True, center=True)
            if not in_run:
                nxt = "Большая вылазка открыта" + (f"   ·   рекорд {j.record}" if j.record else "")
                T.text(surf, nxt, (r.centerx, r.y + 365), 14 if not small else 15, GOLD, center=True)
        j = self.game.profiles[self.options[self.index]]
        rect = pygame.Rect(self.tiles[0].x, 558, self.tiles[-1].right - self.tiles[0].x, 161)
        frame(surf, rect)
        T.text(surf, "Школы: " + "   ·   ".join(s.theme for s in j.schools), (rect.x + 22, 580), 21 if not small else 22, GOLD, True)
        hero = j.data["heroes"]["heroes"][j.hero]
        lines(surf, hero.get("rule") or hero["about"], rect.x + 22, 623, rect.w - 300, 17 if not small else 18, PAPER)
        button(surf, self.CONFIRM, "К герою · Enter", hot == "confirm", size=19 if not small else 21)
        T.text(surf, "1–4 — герой   ·   Enter — к герою   ·   B — Короткий забег   ·   P — Загадка   ·   V — полигон",
               (self.mid, 759), 15 if not small else 17, DIM, center=True)


class Workshop(Page):
    """Стартовая колода по схеме LoR: слева крупная сетка, справа колонка выбранной десятки."""

    def __init__(self, game, school, starter):
        super().__init__(game, "Стартовая колода", "", [])
        self.school, self.original = school, starter
        j = game.journey
        self.basic = set(j.data["heroes"]["heroes"][j.hero]["basic"].values())
        self.cards = {k: game.card(k) for k in j.catalogue()}
        self.deck = list(starter or j.trails[-1].starter)
        self.filters = [("Все", list(self.cards))]
        self.filters.extend((s.theme, [k for k in s.cards if k in self.cards]) for s in j.schools)
        self.filters.append(("Нейтральные", j.data["cards"]["neutral"]))
        self.group = self.page = 0
        self.message = ""
        self.hover_card = self.hover_uid = None
        self.hover_age = self.clock = 0
        self.mouse = (0, 0)
        self.pressed_button = None
        self.reading = None
        self.width = 1280
        self.controls = {}
        self.collection = []
        self.deck_rows = []
        self.rects = {}
        self.scroll = self.scroll_target = 0.0
        self.max_scroll = 0
        self.relayout(1280, 800)

    def update(self, dt):
        self.clock += dt
        self.scroll = ease_scroll(self.scroll, max(0.0, min(float(self.max_scroll), self.scroll_target)), dt)
        self.relayout(self.width, 800)
        if self.reading:
            self.hover_card = self.hover_uid = None
            self.hover_age = 0
            return
        found = None
        for rect, key, card in self.collection:
            if rect.clip(self.grid_view).collidepoint(self.mouse):
                found = (card, tuple(m["key"] for m in self.game.journey.slots(card)))
                break
        uid = found[0].uid if found else None
        if uid != self.hover_uid:
            self.hover_uid, self.hover_age = uid, 0
            self.hover_card = found
        elif found:
            self.hover_card = found
            self.hover_age += dt

    def relayout(self, width, height):
        self.width = width
        right_w = max(310, min(420, round(width * 0.27)))
        self.panel_x = width - 24 - right_w
        self.panel_y = 104
        self.panel_w = right_w
        self.panel_h = 622
        self.left_x = 24
        self.left_right = self.panel_x - 16
        self.left_w = self.left_right - self.left_x
        bw = (self.panel_w - 28) // 2
        self.controls = {
            "back": (pygame.Rect(self.left_x, 12, 144, 38), "Назад · Esc"),
            "clear": (pygame.Rect(self.panel_x + 10, self.panel_y + self.panel_h - 98, bw, 32), "Убрать все"),
            "reset": (pygame.Rect(self.panel_x + 18 + bw, self.panel_y + self.panel_h - 98, bw, 32), "Базовая колода"),
            "done": (pygame.Rect(self.panel_x + 10, self.panel_y + self.panel_h - 50, self.panel_w - 20, 40), "К блистеру · Enter"),
        }
        fw = (self.left_w - 4 * 6) // 5
        for i, (name, _) in enumerate(self.filters):
            self.controls[("filter", i)] = (pygame.Rect(self.left_x + i * (fw + 6), 62, fw, 32), name)
        self.prev_rect = pygame.Rect(self.left_right - 142, 16, 38, 32)
        self.next_rect = pygame.Rect(self.left_right - 38, 16, 38, 32)
        self.page_rect = pygame.Rect(self.left_right - 100, 16, 58, 32)
        gap = 8
        cols = max(1, min(8, (self.left_w + gap) // (196 + gap)))
        cw = min(196, (self.left_w - gap * (cols - 1)) // cols)
        self.cols, self.card_w, self.gap = cols, cw, gap
        self.card_h = round(cw * 1.5)
        self.rows = 2
        self.grid_view = pygame.Rect(self.left_x, 108, self.left_w, 600)
        pool = self.filters[self.group][1]
        rows = max(0, (len(pool) + cols - 1) // cols)
        total_h = rows * self.card_h + max(0, rows - 1) * gap
        self.max_scroll = max(0, total_h - self.grid_view.h)
        self.scroll_target = max(0.0, min(float(self.max_scroll), self.scroll_target))
        self.scroll = max(0.0, min(float(self.max_scroll), self.scroll))
        offset = round(self.scroll)
        self.rects = {}
        for key, (r, _) in self.controls.items():
            self.rects[key] = r
        self.rects["prev"] = self.prev_rect
        self.rects["next"] = self.next_rect
        self.collection = []
        stride = self.card_h + gap
        first_row = max(0, offset // stride)
        last_row = min(rows, (offset + self.grid_view.h) // stride + 2)
        for row in range(first_row, last_row):
            count = min(cols, len(pool) - row * cols)
            if count <= 0:
                continue
            row_w = count * cw + gap * (count - 1)
            row_x = self.left_x + (self.left_w - row_w) // 2
            for col in range(count):
                i = row * cols + col
                r = pygame.Rect(row_x + col * (cw + gap), self.grid_view.y + row * stride - offset, cw, self.card_h)
                self.collection.append((r, ("add", pool[i]), self.cards[pool[i]]))
        self.deck_rows = []
        row_h = 38
        for i, cid in enumerate(self.deck[:10]):
            r = pygame.Rect(self.panel_x + 10, self.panel_y + 44 + i * (row_h + 2), self.panel_w - 20, row_h)
            self.deck_rows.append((r, ("remove", i), self.cards[cid]))

    def pages(self):
        return getattr(self, "page_count", 1)

    def faces(self):
        yield from self.collection
        yield from self.deck_rows

    def hit(self, pos):
        for key, (r, _) in self.controls.items():
            if r.collidepoint(pos):
                return key
        if self.prev_rect.collidepoint(pos):
            return "prev"
        if self.next_rect.collidepoint(pos):
            return "next"
        if self.grid_view.collidepoint(pos):
            return next((key for r, key, _ in self.collection if r.clip(self.grid_view).collidepoint(pos)), None)
        return next((key for r, key, _ in self.deck_rows if r.collidepoint(pos)), None)

    def inspect(self):
        for r, key, card in self.collection:
            if r.clip(self.grid_view).collidepoint(self.mouse):
                self.reading = GroveInspector(self.game, card)
                self.cancel_pointer()
                return
        for row, key, card in self.deck_rows:
            if row.collidepoint(self.mouse):
                self.reading = GroveInspector(self.game, card)
                self.cancel_pointer()
                return

    def activate(self, key):
        self.message = ""
        if isinstance(key, tuple) and key and key[0] == "filter":
            self.group, self.page = key[1], 0
            self.scroll = self.scroll_target = 0.0
        elif key == "prev":
            self.scroll_target = max(0.0, self.scroll_target - self.grid_view.h * 0.82)
        elif key == "next":
            self.scroll_target = min(float(self.max_scroll), self.scroll_target + self.grid_view.h * 0.82)
        elif key == "clear":
            self.deck.clear()
        elif key == "reset":
            self.deck = list(self.game.journey.trails[-1].starter)
        elif key in ("done", "back"):
            if key == "done" and len(self.deck) != 10:
                self.message = "Нужно ровно 10 карт"
                return
            self.game.choose_school(starter=tuple(self.deck) if key == "done" else self.original)
            self.game.scene.select(self.school)
        elif isinstance(key, tuple) and key and key[0] == "remove":
            if 0 <= key[1] < len(self.deck):
                self.deck.pop(key[1])
        elif isinstance(key, tuple) and key and key[0] == "add":
            cid = key[1]
            if len(self.deck) >= 10:
                self.message = "Сначала убери карту из колоды"
            elif self.deck.count(cid) >= (2 if cid in self.basic else 1):
                self.message = "Лимит копий этой карты"
            else:
                self.deck.append(cid)

    def handle(self, ev):
        if self.reading:
            return super().handle(ev)
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                self.inspect()
            else:
                self.activate({pygame.K_LEFT: "prev", pygame.K_RIGHT: "next", pygame.K_ESCAPE: "back",
                               pygame.K_RETURN: "done", pygame.K_KP_ENTER: "done"}.get(ev.key))
        elif ev.type == pygame.MOUSEWHEEL:
            self.cancel_pointer()
            self.scroll_target = max(0.0, min(float(self.max_scroll), self.scroll_target - ev.y * 128))
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            if ev.button == 3:
                self.inspect()
            elif ev.button == 1:
                self.pressed_button = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed_button = self.pressed_button, None
            if key is not None and key == self.hit(ev.pos):
                self.activate(key)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        small = compact_surface(surf)
        draw_backdrop(surf, self.game.journey.chapter, camp=True)
        hot = self.hit(self.mouse)
        fs = (lambda n: round(n * 1.18)) if small else (lambda n: n)
        panel = pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h)
        frame(surf, panel)
        for key, (r, label) in self.controls.items():
            if key == "done":
                continue
            active = isinstance(key, tuple) and key[0] == "filter" and key[1] == self.group
            button(surf, r, label, key == hot or active, size=fs(14 if isinstance(key, tuple) else 15))
        # Заголовок и пагинация
        T.text(surf, self.title + " · " + NAMES[self.game.journey.hero], (self.left_x + 164, 17), fs(24), PAPER, True)
        button(surf, self.prev_rect, "‹", self.prev_rect.collidepoint(self.mouse),
               on=self.max_scroll > 0 and self.scroll_target > 0.5, size=fs(18))
        button(surf, self.next_rect, "›", self.next_rect.collidepoint(self.mouse),
               on=self.max_scroll > 0 and self.scroll_target < self.max_scroll - 0.5, size=fs(18))
        T.text(surf, f"Карт {len(self.filters[self.group][1])}", self.page_rect.center, fs(15), GOLD, True, center=True)
        previous = surf.get_clip()
        surf.set_clip(self.grid_view.clip(previous))
        for r, key, card in self.collection:
            vis = r.clip(self.grid_view)
            if not vis.collidepoint(self.grid_view.center) and not r.colliderect(self.grid_view):
                continue
            draw_face(surf, r, card, journey=self.game.journey)
            if vis.collidepoint(self.mouse) or key == hot:
                pygame.draw.rect(surf, GOLD, r.inflate(4, 4), 2, border_radius=5)
            cid = key[1]
            if cid in self.deck:
                n = self.deck.count(cid)
                p = (r.right - 18, r.y + 18)
                pygame.draw.circle(surf, (25, 53, 43), p, 15)
                pygame.draw.circle(surf, GREEN, p, 15, 2)
                T.text(surf, str(n), p, 15, PAPER, True, center=True)
        surf.set_clip(previous)
        T.scroll_track(surf, self.grid_view, self.scroll, self.max_scroll)
        # Правая колонка колоды
        T.text(surf, f"Колода   ·   {len(self.deck)} / 10", (self.panel_x + 12, self.panel_y + 8), fs(20), GOLD, True)
        for r, key, card in self.deck_rows:
            hovered = r.collidepoint(self.mouse)
            if hovered:
                pygame.draw.rect(surf, (36, 64, 51), r, border_radius=5)
            mini = pygame.Rect(r.x + 3, r.y + 2, 54, 34)
            draw_art_slice(surf, mini, card)
            cxy = (r.x + 13, r.y + 12)
            pygame.draw.circle(surf, (18, 28, 25), cxy, 8)
            pygame.draw.circle(surf, GOLD, cxy, 8, 1)
            cost = "X" if card.d.get("x_cost") else str(card.cost_label)
            T.text(surf, cost, cxy, 11, PAPER, True, center=True)
            T.text(surf, fit_line(card.name, fs(15), r.right - (r.x + 65) - 18), (r.x + 65, r.y + 10),
                   fs(15), GOLD if hovered else PAPER, True)
            T.text(surf, "×", (r.right - 14, r.centery), fs(17), GOLD if hovered else DIM, True, center=True)
        if not self.deck:
            T.text(surf, "Колода пуста — выбери 10 карт слева", (panel.centerx, self.panel_y + 300), 18, DIM, center=True)
        if self.message:
            T.text(surf, self.message, (panel.centerx, self.panel_y + self.panel_h - 122), fs(14), GOLD, True, center=True)
        else:
            T.text(surf, "Клик: слева добавить, в колоде убрать", (panel.centerx, self.panel_y + self.panel_h - 122),
                   fs(13), DIM, center=True)
        done = self.controls["done"][0]
        button(surf, done, "К блистеру · Enter", done.collidepoint(self.mouse), on=len(self.deck) == 10,
               size=fs(17))
        hint = "Наведи на карту · крупный просмотр     Shift или ПКМ · все теги     Колесо · прокрутка"
        T.text(surf, hint, (self.left_x + 20, 744), fs(15), PAPER, True, shadow=True)
        if self.hover_card and self.hover_age > 0.22 and not self.reading:
            card, marks = self.hover_card
            rect = pygame.Rect(0, 0, 244, 366)
            rect.y = 128
            rect.x = self.left_x + 6 if self.mouse[0] >= self.left_x + self.left_w // 2 else self.left_right - 258
            frame(surf, pygame.Rect(rect.x - 8, rect.y - 8, rect.w + 16, rect.h + 38))
            draw_face(surf, rect, card, marks, journey=self.game.journey)
            T.text(surf, card.name, (rect.centerx, rect.bottom + 10), 16, GOLD, True, center=True, shadow=True)
        if self.reading:
            self.reading.draw(surf, self.mouse)
