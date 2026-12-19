"""Экраны короткого забега: старт, награда, бой и итог."""
from collections import Counter
import math

import pygame

from deck import model as M
from deck.screens.rendering import full_card_text, wide_layout
from ui import theme as T
from .panels import (DIM, GOLD, GREEN, PAPER, button, card_grid, draw_backdrop,
                     draw_face, frame, lines)
from .puzzle import fit_text
from .roster import NAMES
from .screens import GroveFightScreen
from .short_run import ShortJourney, short_ideas


FEATURE_TEXT = {
    "reeds": "Камыши — укрытие от выстрелов; горят и передают огонь",
    "oil": "Масло — скользко и вспыхивает",
    "poison": "Ядовитая лужа — травит в начале хода",
    "fog": "Туман — выстрелы по стоящему в нём бьют вполсилы",
    "briar": "Тернии — колют и держат на входе",
    "cracks": "Трещины — взрываются под врагом",
}
PROP_TEXT = {
    "barrel_oil": "Бочка с маслом — разливает масло, от огня вспыхивает",
    "barrel_powder": "Бочка с порохом — взрывается от огня или толчка",
    "boulder": "Валун — укрытие и удар при столкновении",
}


def feature_summary(node):
    counts = Counter()
    order = []
    props = {}
    for f in node.get("features", ()):
        if f.get("kind") == "prop":
            key = ("prop", f.get("object"))
        else:
            key = ("haz", f.get("kind"))
        if key not in counts:
            order.append(key)
        counts[key] += 1
    out = []
    for key in order:
        kind, value = key
        n = counts[key]
        label = (PROP_TEXT if kind == "prop" else FEATURE_TEXT).get(value, value)
        out.append(label + (f" ×{n}" if n > 1 else ""))
    return out


def draw_route_strip(surf, route, area, *, cleared=0, current=None, failed=False):
    frame(surf, area)
    n = len(route)
    gap = 8
    w = (area.w - 20 - (n - 1) * gap) // n
    h = area.h - 20
    for i, node in enumerate(route):
        r = pygame.Rect(area.x + 10 + i * (w + gap), area.y + 10, w, h)
        kind = node.get("kind")
        if i < cleared:
            accent, fill = GREEN, (22, 50, 41)
        elif i == current and failed:
            accent, fill = (232, 128, 106), (61, 33, 30)
        elif i == current:
            accent, fill = GOLD, (57, 50, 31)
        else:
            accent = GOLD if kind == "boss" else (231, 158, 102) if kind == "elite" else (111, 133, 116)
            fill = (18, 32, 30)
        T.frame(surf, r, 236, accent=accent, fill=fill, corners=False, radius=6)
        label = f"{i + 1}. {node['title']}"
        T.text(surf, fit_text(label, 14, r.w - 16, True), (r.x + 9, r.y + 5), 14,
               PAPER if i == current else GREEN if i < cleared else accent, True)
        tag = "страж" if kind == "boss" else "элита" if kind == "elite" else node.get("family", "бой")
        T.text(surf, fit_text(tag, 11, r.w - 16), (r.x + 9, r.y + 24), 11,
               DIM if i != current else PAPER)


def enemy_preview_rows(short, node):
    out = []
    for eid, _ in node["enemies"]:
        d = short.data["enemies"]["enemies"].get(eid, {})
        role = d.get("role_name") or ""
        tactic = d.get("tactic") or ""
        tail = " · ".join(x for x in (role, tactic) if x)
        out.append((d.get("name", eid), tail))
    return out


def draw_idea_cards(surf, game, ids, area):
    cards = [game.card(cid) for cid in ids]
    grid = card_grid(cards, area, max_width=102)
    for r, card in grid:
        draw_face(surf, r, card)
        pygame.draw.rect(surf, (103, 105, 84), r.inflate(4, 4), 1, border_radius=5)


class ShortStart:
    """Старт короткого забега: маршрут, три идеи сборки и выбор одной."""

    def __init__(self, game, short):
        self.game, self.short = game, short
        self.hero = short.short_hero
        self.hero_name = NAMES.get(self.hero, self.hero)
        self.ideas = short_ideas(self.hero)
        self.mouse = (0, 0)
        self.pressed = None
        self.time = 0.0
        self.width = 1280
        self.relayout(1280, 800)

    def relayout(self, width, height=800):
        self.width = width
        self.x = width // 2 - 600
        self.back_rect = pygame.Rect(self.x, 22, 158, 42)
        self.new_rect = pygame.Rect(self.x + 975, 22, 225, 42)
        self.route_area = pygame.Rect(self.x + 40, 104, 1120, 64)
        self.rows = [pygame.Rect(self.x + 40, 184 + i * 174, 1120, 164) for i in range(3)]

    def update(self, dt):
        self.time += dt

    def cancel_pointer(self):
        self.pressed = None

    def hit(self, pos):
        if self.back_rect.collidepoint(pos):
            return "back"
        if self.new_rect.collidepoint(pos):
            return "new"
        for i, r in enumerate(self.rows):
            if r.collidepoint(pos):
                return ("idea", i)
        return None

    def choose(self, index):
        if not (0 <= index < len(self.ideas)):
            return
        self.short.choose_idea(index)
        self.game.short_battle()

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            self.cancel_pointer()
            if ev.key == pygame.K_ESCAPE:
                self.game.leave_short()
            elif ev.key == pygame.K_r:
                self.game.short_run(hero=self.hero)
            elif ev.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.choose(ev.key - pygame.K_1)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed = self.pressed, None
            if key is not None and key == self.hit(ev.pos):
                if key == "back":
                    self.game.leave_short()
                elif key == "new":
                    self.game.short_run(hero=self.hero)
                elif isinstance(key, tuple) and key[0] == "idea":
                    self.choose(key[1])

    def draw(self, surf):
        w, _ = wide_layout(surf)
        self.relayout(w, 800)
        draw_backdrop(surf, "swamp", camp=True)
        hot = self.hit(self.mouse)
        button(surf, self.back_rect, "В меню · Esc", hot == "back")
        button(surf, self.new_rect, "Другой маршрут · R", hot == "new", size=16)
        T.text(surf, f"КОРОТКИЙ ЗАБЕГ · {self.hero_name.upper()}", (w // 2, 18), 12, GOLD, True,
               center=True, shadow=True)
        T.text(surf, f"Маршрут № {self.short.short_seed}", (w // 2, 49), 34, PAPER, True,
               center=True, shadow=True)
        T.text(surf, "Пять боёв · сборка с нуля · три семейства врагов · элита и страж · без сохранения",
               (w // 2, 86), 15, GREEN, center=True, shadow=True)
        draw_route_strip(surf, self.short.short_route, self.route_area, cleared=0, current=None)
        for i, (r, idea) in enumerate(zip(self.rows, self.ideas)):
            active = hot == ("idea", i) or self.pressed == ("idea", i)
            T.frame(surf, r, 242, accent=GOLD if active else (103, 105, 84),
                    fill=(40, 42, 29) if active else (17, 31, 28), corners=False, radius=8)
            if active:
                pygame.draw.rect(surf, GOLD, (r.x, r.y, 5, r.h))
            bx = r.x + 22
            T.frame(surf, pygame.Rect(bx, r.y + 22, 34, 34), 240, accent=GOLD, fill=(50, 44, 29),
                    corners=False, radius=17)
            T.text(surf, str(i + 1), (bx + 17, r.y + 39), 18, GOLD, True, center=True)
            tx = bx + 52
            T.text(surf, idea["name"], (tx, r.y + 14), 24, GOLD if active else PAPER, True)
            lines(surf, idea["desc"], tx, r.y + 50, 535, 15, PAPER)
            names = " · ".join(self.game.card(cid).name for cid in idea["cards"])
            T.text(surf, fit_text("Карты: " + names, 14, 552, True), (tx, r.y + 126), 14, GREEN)
            draw_idea_cards(surf, self.game, idea["cards"],
                            pygame.Rect(r.right - 342, r.y + 8, 326, 148))
        T.text(surf, "Клик или 1–3 — выбрать идею и начать · R — другой маршрут · Esc — в меню",
               (w // 2, 760), 14, PAPER, center=True, shadow=True)


class ShortReward:
    """Награда после боя: три карты и понятная следующая угроза."""

    def __init__(self, game, short):
        self.game, self.short = game, short
        self.offers = short.reward_offers()
        self.next_index = short.short_stage + 1
        self.next_node = short.short_route[self.next_index]
        self.cards = {cid: game.card(cid) for cid in self.offers}
        self.mouse = (0, 0)
        self.pressed = None
        self.time = 0.0
        self.width = 1280
        self.relayout(1280, 800)

    def relayout(self, width, height=800):
        self.width = width
        self.x = width // 2 - 600
        self.back_rect = pygame.Rect(self.x, 22, 158, 42)
        self.route_area = pygame.Rect(self.x + 40, 98, 1120, 64)
        self.card_w, self.card_h = 218, 327
        self.card_rects = [pygame.Rect(self.x + 50 + i * 244, 176, self.card_w, self.card_h)
                           for i in range(3)]
        self.info_panel = pygame.Rect(self.x + 40, 518, 738, 170)
        self.threat_panel = pygame.Rect(self.x + 792, 176, 368, 512)

    def update(self, dt):
        self.time += dt

    def cancel_pointer(self):
        self.pressed = None

    def hit(self, pos):
        if self.back_rect.collidepoint(pos):
            return "back"
        for i, r in enumerate(self.card_rects):
            if r.collidepoint(pos):
                return ("card", i)
        return None

    def take(self, index):
        if not (0 <= index < len(self.offers)):
            return
        self.short.take_reward(self.offers[index])
        self.game.short_battle()

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            self.cancel_pointer()
            if ev.key == pygame.K_ESCAPE:
                self.game.short_leave_confirm()
            elif ev.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.take(ev.key - pygame.K_1)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed = self.pressed, None
            if key is not None and key == self.hit(ev.pos):
                if key == "back":
                    self.game.short_leave_confirm()
                elif isinstance(key, tuple) and key[0] == "card":
                    self.take(key[1])

    def hovered(self):
        for i, r in enumerate(self.card_rects):
            if r.collidepoint(self.mouse):
                return i
        return None

    def draw(self, surf):
        w, _ = wide_layout(surf)
        self.relayout(w, 800)
        draw_backdrop(surf, "swamp", camp=True)
        hot = self.hit(self.mouse)
        button(surf, self.back_rect, "В меню · Esc", hot == "back")
        T.text(surf, f"КОРОТКИЙ ЗАБЕГ · {NAMES.get(self.short.short_hero, self.short.short_hero).upper()}",
               (w // 2, 18), 12, GOLD, True, center=True, shadow=True)
        T.text(surf, f"Бой {self.short.short_stage + 1} пройден · выбери карту", (w // 2, 46), 30, PAPER, True,
               center=True, shadow=True)
        T.text(surf, "Награда из трёх карт · следующая угроза уже известна · забег не сохраняется",
               (w // 2, 82), 15, GREEN, center=True, shadow=True)
        draw_route_strip(surf, self.short.short_route, self.route_area,
                         cleared=self.short.short_stage + 1, current=self.next_index)
        hover = self.hovered()
        chosen = hot[1] if isinstance(hot, tuple) else None
        for i, (r, cid) in enumerate(zip(self.card_rects, self.offers)):
            card = self.cards[cid]
            active = hover == i or chosen == i
            dest = r.move(0, -10 if active else 0)
            draw_face(surf, dest, card)
            pygame.draw.rect(surf, GOLD if active else (103, 105, 84), dest.inflate(5, 5),
                             3 if active else 1, border_radius=7)
            pygame.draw.circle(surf, (28, 42, 37), (r.centerx, r.y - 18), 12)
            pygame.draw.circle(surf, GOLD if active else (120, 140, 125), (r.centerx, r.y - 18), 12, 2)
            T.text(surf, str(i + 1), (r.centerx, r.y - 18), 14, PAPER if not active else GOLD, True, center=True)
        # Пояснение к наведённой карте и состав колоды
        p = self.info_panel
        frame(surf, p)
        card = self.cards[self.offers[hover]] if hover is not None else None
        if card is not None:
            T.text(surf, card.name, (p.x + 18, p.y + 12), 21, GOLD, True)
            lines(surf, M.plain(full_card_text(card)), p.x + 18, p.y + 42, p.w - 36, 14,
                  PAPER, bottom=p.bottom - 34)
        else:
            T.text(surf, "Наведи на карту, чтобы прочитать эффект", (p.x + 18, p.y + 20), 17, PAPER, True)
            lines(surf, "Клик или 1–3 — взять карту. Новые карты сразу входят в колоду и помогают "
                        "ответить на следующую угрозу; можно брать инструменты под среду.",
                  p.x + 18, p.y + 52, p.w - 36, 14, DIM)
        T.text(surf, f"Колода: {len(self.short.short_deck_ids)} карт · Идея: {self.short.short_idea['name']}",
               (p.x + 18, p.bottom - 28), 14, GREEN, True)

        # Панель следующей угрозы
        q = self.threat_panel
        frame(surf, q)
        kind = "страж" if self.next_node["kind"] == "boss" else "элита" if self.next_node["kind"] == "elite" else "бой"
        T.text(surf, f"ВПЕРЕДИ · {kind.upper()}", (q.x + 18, q.y + 14), 12, GOLD, True)
        T.text(surf, fit_text(self.next_node["title"], 22, q.w - 32, True), (q.x + 18, q.y + 34), 22, PAPER, True)
        T.text(surf, f"{self.next_node['family']} · {self.next_index + 1}-й бой из 5",
               (q.x + 18, q.y + 64), 14, GREEN)
        y = q.y + 92
        for name, tail in enemy_preview_rows(self.short, self.next_node):
            T.text(surf, fit_text(name, 16, q.w - 32, True), (q.x + 18, y), 16, PAPER, True)
            y += 20
            if tail:
                y = lines(surf, tail, q.x + 18, y, q.w - 36, 13, (232, 170, 110))
            y += 6
        y += 4
        pygame.draw.line(surf, (75, 88, 76), (q.x + 18, y), (q.right - 18, y), 1)
        y += 10
        T.text(surf, "СРЕДА", (q.x + 18, y), 12, GOLD, True)
        y += 19
        for text in feature_summary(self.next_node):
            y = lines(surf, "• " + text, q.x + 18, y, q.w - 36, 13, PAPER)
            y += 2
        y += 6
        lines(surf, self.next_node["hint"], q.x + 18, y, q.w - 36, 13, DIM, bottom=q.bottom - 10)
        T.text(surf, "Клик или 1–3 — взять карту · Esc — выйти из забега", (w // 2, 760), 14, PAPER,
               center=True, shadow=True)


class ShortResult:
    """Итог короткого забега: статистика, маршрут, колода и быстрый повтор."""

    def __init__(self, game, short):
        self.game, self.short = game, short
        self.won = short.phase == "won"
        self.hero_name = NAMES.get(short.short_hero, short.short_hero)
        totals = short.short_totals
        self.wins = int(totals.get("wins", 0))
        self.turns = int(totals.get("turns", 0))
        self.damage = int(totals.get("damage", 0))
        self.taken = int(totals.get("taken", 0))
        self.played = int(totals.get("played", 0))
        last = short.short_last or {}
        self.hp = int(last.get("hp", short.short_hp or 0))
        self.max_hp = max(1, int(last.get("max_hp", short.max_hp())))
        self.primary = "new" if self.won else "retry"
        self.secondary = "retry" if self.won else "new"
        self.deck_cards = [game.card(cid) for cid in short.short_deck_ids]
        self.mouse = (0, 0)
        self.pressed = None
        self.time = 0.0
        self.width = 1280
        self.relayout(1280, 800)

    def relayout(self, width, height=800):
        self.width = width
        self.x = width // 2 - 600
        self.route_area = pygame.Rect(self.x + 40, 130, 1120, 64)
        self.panel = pygame.Rect(self.x + 70, 208, 1060, 410)
        self.stats_area = pygame.Rect(self.panel.x + 26, self.panel.y + 44, 400, 340)
        self.deck_area = pygame.Rect(self.panel.x + 468, self.panel.y + 36, 560, 360)
        self.buttons = {
            "new": pygame.Rect(self.x + 190, 646, 320, 54),
            "retry": pygame.Rect(self.x + 528, 646, 295, 54),
            "menu": pygame.Rect(self.x + 841, 652, 175, 42),
        }

    def update(self, dt):
        self.time += dt

    def cancel_pointer(self):
        self.pressed = None

    def hit(self, pos):
        return next((key for key, r in self.buttons.items() if r.collidepoint(pos)), None)

    def activate(self, key):
        if key == "new":
            self.game.short_run(hero=self.short.short_hero)
        elif key == "retry":
            self.game.short_run(seed=self.short.short_seed, hero=self.short.short_hero)
        elif key == "menu":
            self.game.leave_short()

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            self.cancel_pointer()
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.activate(self.primary)
            elif ev.key == pygame.K_r:
                self.activate(self.secondary)
            elif ev.key == pygame.K_ESCAPE:
                self.activate("menu")
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed = self.pressed, None
            if key is not None and key == self.hit(ev.pos):
                self.activate(key)

    def draw_stats(self, surf):
        p = self.panel
        T.text(surf, "ИТОГ ЗАБЕГА", (p.x + 26, p.y + 16), 12, (196, 172, 128), True)
        rows = (
            ("Боёв пройдено", f"{self.wins}/5", GREEN if self.won else PAPER),
            ("Ходов всего", str(self.turns), PAPER),
            ("Нанесено урона", str(self.damage), GOLD),
            ("Получено урона", str(self.taken), (233, 144, 126) if self.taken else GREEN),
            ("Сыграно карт", str(self.played), PAPER),
            ("Здоровье", f"{self.hp}/{self.max_hp}", GREEN if self.hp > 0 else (233, 144, 126)),
        )
        area = self.stats_area
        gap_x, gap_y = 12, 10
        tile_w = (area.w - gap_x) // 2
        tile_h = (area.h - 2 * gap_y) // 3
        for i, (label, value, color) in enumerate(rows):
            row, col = divmod(i, 2)
            tile = pygame.Rect(area.x + col * (tile_w + gap_x), area.y + row * (tile_h + gap_y),
                               tile_w, tile_h)
            frame(surf, tile)
            T.text(surf, label, (tile.x + 12, tile.y + 9), 13, (198, 178, 145))
            T.text(surf, value, (tile.x + 12, tile.y + 31), 27, color, True, shadow=True)

    def draw_deck(self, surf):
        p = self.panel
        dx = p.x + 438
        pygame.draw.line(surf, (73, 80, 68), (dx, p.y + 16), (dx, p.bottom - 16), 1)
        T.text(surf, "КОЛОДА ЗАБЕГА", (p.x + 466, p.y + 16), 12, (196, 172, 128), True)
        T.text(surf, f"{len(self.deck_cards)} карт · {self.short.short_idea['name']}",
               (p.right - 24, p.y + 16), 12, GREEN, True)
        for r, card in card_grid(self.deck_cards, self.deck_area, max_width=88):
            draw_face(surf, r, card)
            pygame.draw.rect(surf, (103, 105, 84), r.inflate(4, 4), 1, border_radius=5)

    def draw(self, surf):
        w, _ = wide_layout(surf)
        self.relayout(w, 800)
        draw_backdrop(surf, "swamp", camp=True)
        cx = w // 2
        kicker = "ЗАБЕГ ПРОЙДЕН" if self.won else "ЗАБЕГ ОБОРВАН"
        T.text(surf, kicker, (cx, 28), 13, GOLD if self.won else (222, 164, 146), True,
               center=True, shadow=True)
        title = "Победа" if self.won else "Поражение"
        T.text(surf, title, (cx, 64), 44, (250, 224, 170) if self.won else (233, 172, 152), True,
               center=True, shadow=True)
        T.text(surf, f"Маршрут № {self.short.short_seed} · {self.hero_name} · {self.short.short_idea['name']}",
               (cx, 106), 16, PAPER, center=True, shadow=True)
        current = None if self.won else self.short.short_stage
        draw_route_strip(surf, self.short.short_route, self.route_area,
                         cleared=self.wins, current=current, failed=not self.won)
        frame(surf, self.panel)
        self.draw_stats(surf)
        self.draw_deck(surf)
        hot = self.hit(self.mouse)
        labels = {
            "new": "Новый забег · Enter" if self.primary == "new" else "Новый забег · R",
            "retry": "Повторить маршрут · Enter" if self.primary == "retry" else "Повторить маршрут · R",
            "menu": "В меню · Esc",
        }
        for key in ("new", "retry", "menu"):
            r = self.buttons[key]
            size = 17 if key != "menu" else 16
            while size > 13 and T.font(size, True).size(labels[key])[0] > r.w - 18:
                size -= 1
            button(surf, r, labels[key], hot == key, size=size)
        T.text(surf, "Забег не сохраняется: можно сразу начать новый или повторить тот же маршрут.",
               (cx, 752), 14, DIM, center=True, shadow=True)


class ShortFight(GroveFightScreen):
    def draw_intro(self, surf):
        sk = self.skin
        surf.native.fill((8, 7, 6))
        j = self.game.journey
        node = j.current_node()
        k = min(1.0, self.intro_t / 0.4)
        col = tuple(int(c * k) for c in sk.p["title"])
        sk.text(surf, "Короткий забег", (self.W // 2, self.H // 2 - 48), 24, col, center=True, title=True)
        sk.text(surf, node["title"], (self.W // 2, self.H // 2 - 8), 40, col, center=True, title=True)
        sk.text(surf, f"Бой {j.short_stage + 1} из 5 · {NAMES.get(j.hero, j.hero)} · {node['family']}",
                (self.W // 2, self.H // 2 + 34), 17,
                tuple(int(c * k) for c in sk.p["dim"]), center=True)
        for i in range(3):
            a = 0.5 + 0.5 * math.sin(self.intro_t * 5 - i * 0.9)
            pygame.draw.circle(surf, tuple(int(c * a * k) for c in sk.p["accent"]),
                               (self.W // 2 - 16 + i * 16, self.H // 2 + 68), 3)

    def journal_hint_visible(self):
        return False

    def mechanics_lines(self):
        rows = super().mechanics_lines()
        j = self.game.journey
        node = j.current_node()
        rows.append((f"Короткий забег · бой {j.short_stage + 1}/5", True))
        rows.append((f"Среда: {node['env_short']}", True))
        return rows

    def handle(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            blocked = (self.busy or self.help_open or self.inspect is not None
                       or self.seal_inspect is not None or self.sel is not None
                       or self.drag or self.press or self.board_press
                       or getattr(self, "pick", None) is not None
                       or getattr(self, "prayer", None) is not None
                       or self.relic_choice is not None
                       or getattr(self, "shot_pick", None) is not None
                       or getattr(self, "chain_pick", None) is not None)
            if not blocked:
                self.game.short_leave_confirm()
                return
        super().handle(ev)
