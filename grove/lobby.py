"""Выбор героя и сборка стартовой колоды для Большой вылазки."""
from functools import lru_cache
from pathlib import Path
import pygame
from deck.screens.rendering import wide_layout
from ui import theme as T
from .panels import (Page, GroveInspector, GREEN, GOLD, PAPER, DIM, button,
                     draw_face, frame, lines, pixel_target, draw_backdrop, compact_surface)
from .roster import NAMES


@lru_cache(maxsize=12)
def portrait(hero, size):
    path = Path(__file__).resolve().parents[1] / "assets/ui/hero_menu" / (hero+"-scene.png")
    img = pygame.image.load(str(path))
    factor = min(img.get_width()/size[0], img.get_height()/size[1])
    crop = pygame.Rect(0, 0, round(size[0]*factor), round(size[1]*factor))
    crop.center = img.get_rect().center
    return pygame.transform.scale(img.subsurface(crop), size)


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

    def hit(self, pos):
        if self.CONFIRM.collidepoint(pos):
            return "confirm"
        return next((i for i,r in enumerate(self.tiles) if r.collidepoint(pos)), None)

    def confirm(self):
        self.game.choose_hero(self.options[self.index])

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.confirm()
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
                else:
                    self.select(key)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        small = compact_surface(surf)
        draw_backdrop(surf, "swamp", camp=True)
        T.text(surf, self.title, (self.mid, 51 if small else 55), 42, PAPER, True, center=True, shadow=True)
        T.text(surf, "Три школы → Большая вылазка   ·   выбери героя", (self.mid, 100), 21 if not small else 22, GOLD, center=True)
        hot = self.hit(self.mouse)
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
            progress = f"В пути   ·   Побед {j.run.fight}" if in_run else f"Школы {cleared}/3 → Большая вылазка"
            T.text(surf, progress, (r.centerx, r.y + 340), 16 if not small else 17, GREEN if in_run else PAPER, True, center=True)
            if not in_run:
                if cleared >= 3:
                    nxt = "Открыта Большая вылазка" + (f"   ·   рекорд {j.record}" if j.record else "")
                else:
                    nxt = "Дальше: " + j.trails[cleared].name
                T.text(surf, nxt, (r.centerx, r.y + 365), 14 if not small else 15, GOLD if cleared >= 3 else DIM, center=True)
        j = self.game.profiles[self.options[self.index]]
        rect = pygame.Rect(self.tiles[0].x, 558, self.tiles[-1].right - self.tiles[0].x, 161)
        frame(surf, rect)
        T.text(surf, "Школы: " + "   ·   ".join(s.theme for s in j.schools), (rect.x + 22, 580), 21 if not small else 22, GOLD, True)
        hero = j.data["heroes"]["heroes"][j.hero]
        lines(surf, hero.get("rule") or hero["about"], rect.x + 22, 623, rect.w - 300, 17 if not small else 18, PAPER)
        button(surf, self.CONFIRM, "К герою · Enter", hot == "confirm", size=19 if not small else 21)
        T.text(surf, "1–4   ·   выбор героя   ·   у каждого героя свои школы и сохранение",
               (self.mid, 759), 16 if not small else 18, DIM, center=True)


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
        self.relayout(1280, 800)

    def update(self, dt):
        self.clock += dt
        if self.reading:
            self.hover_card = self.hover_uid = None
            self.hover_age = 0
            return
        found = None
        for rect, key, card in self.collection:
            if rect.collidepoint(self.mouse):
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
        cols, cw = 1, 160
        for c in range(8, 0, -1):
            w = (self.left_w - gap * (c - 1)) // c
            if w >= 158:
                cols, cw = c, min(188, w)
                break
        self.cols, self.card_w, self.gap = cols, cw, gap
        self.card_h = round(cw * 1.5)
        self.rows = 2
        self.count = cols * 2
        self.grid_h = self.rows * self.card_h + gap
        self.grid_y = 104 + max(0, (604 - self.grid_h) // 2)
        self.rects = {}
        for key, (r, _) in self.controls.items():
            self.rects[key] = r
        self.rects["prev"] = self.prev_rect
        self.rects["next"] = self.next_rect
        pool = self.filters[self.group][1]
        pages = max(1, (len(pool) + self.count - 1) // self.count)
        self.page = max(0, min(self.page, pages - 1))
        self.page_count = pages
        start = self.page * self.count
        visible = pool[start:start + self.count]
        self.collection = []
        for i, cid in enumerate(visible):
            row, col = divmod(i, cols)
            count = min(cols, len(visible) - row * cols)
            row_w = count * cw + gap * (count - 1)
            row_x = self.left_x + (self.left_w - row_w) // 2
            r = pygame.Rect(row_x + col * (cw + gap), self.grid_y + row * (self.card_h + gap), cw, self.card_h)
            self.collection.append((r, ("add", cid), self.cards[cid]))
        self.deck_rows = []
        row_h = 38
        for i, cid in enumerate(self.deck[:10]):
            r = pygame.Rect(self.panel_x + 10, self.panel_y + 46 + i * (row_h + 2), self.panel_w - 20, row_h)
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
        return next((key for r, key, _ in self.faces() if r.collidepoint(pos)), None)

    def inspect(self):
        for r, key, card in self.collection:
            if r.collidepoint(self.mouse):
                self.reading = GroveInspector(self.game, card)
                self.cancel_pointer()
                return

    def activate(self, key):
        self.message = ""
        if isinstance(key, tuple) and key and key[0] == "filter":
            self.group, self.page = key[1], 0
        elif key == "prev":
            self.page = (self.page - 1) % self.pages()
        elif key == "next":
            self.page = (self.page + 1) % self.pages()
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
            self.activate("next" if ev.y < 0 else "prev")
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
        button(surf, self.prev_rect, "‹", self.prev_rect.collidepoint(self.mouse), on=self.page > 0, size=fs(18))
        button(surf, self.next_rect, "›", self.next_rect.collidepoint(self.mouse), on=self.page < self.pages() - 1, size=fs(18))
        T.text(surf, f"{self.page+1} / {self.pages()}", self.page_rect.center, fs(16), GOLD, True, center=True)
        for r, key, card in self.collection:
            draw_face(surf, r, card)
            if r.collidepoint(self.mouse) or key == hot:
                pygame.draw.rect(surf, GOLD, r.inflate(4, 4), 2, border_radius=5)
            cid = key[1]
            if cid in self.deck:
                n = self.deck.count(cid)
                p = (r.right - 18, r.y + 18)
                pygame.draw.circle(surf, (25, 53, 43), p, 15)
                pygame.draw.circle(surf, GREEN, p, 15, 2)
                T.text(surf, str(n), p, 15, PAPER, True, center=True)
        # Правая колонка колоды
        T.text(surf, f"Колода   ·   {len(self.deck)} / 10", (self.panel_x + 12, self.panel_y + 8), fs(20), GOLD, True)
        for r, key, card in self.deck_rows:
            hovered = r.collidepoint(self.mouse)
            if hovered:
                pygame.draw.rect(surf, (36, 64, 51), r, border_radius=5)
            mini = pygame.Rect(r.x + 4, r.y + 1, 24, 36)
            draw_face(surf, mini, card)
            marks = self.game.journey.slots(card)
            T.text(surf, card.name, (r.x + 36, r.y + 10), fs(15), GOLD if hovered else PAPER, True)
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
        hint = "Наведи на карту · крупный просмотр     Shift или ПКМ · все теги     Колесо · страницы"
        T.text(surf, hint, (self.left_x + 20, 744), fs(15), PAPER, True, shadow=True)
        if self.hover_card and self.hover_age > 0.22 and not self.reading:
            card, marks = self.hover_card
            rect = pygame.Rect(0, 0, 244, 366)
            rect.y = 128
            rect.x = self.left_x + 6 if self.mouse[0] >= self.left_x + self.left_w // 2 else self.left_right - 258
            frame(surf, pygame.Rect(rect.x - 8, rect.y - 8, rect.w + 16, rect.h + 38))
            draw_face(surf, rect, card, marks)
            T.text(surf, card.name, (rect.centerx, rect.bottom + 10), 16, GOLD, True, center=True, shadow=True)
        if self.reading:
            self.reading.draw(surf, self.mouse)
