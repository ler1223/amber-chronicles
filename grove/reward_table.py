"""Стол наград Рощи. Предложения и экземпляры колоды видны одновременно."""

import pygame

from deck import model as M
from deck.screens.rendering import wide_layout
from ui import theme as T
from .content import PARTNER_SEALS
from .panels import (DIM, GOLD, GREEN, PAPER, GroveInspector, button as draw_button, draw_backdrop, card_grid,
                     draw_face, draw_seal, frame, lines, wrap_text)
from .run import SEALS, fits
from .roster import NAMES
from .trails import ENCOUNTER_HINTS, FREE_HINTS, LESSON_TIPS, SCHOOLS


def fit_text(text, size, width):
    if T.font(size).size(text)[0] <= width:
        return text
    while text and T.font(size).size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


class RewardTable:
    SKIP = pygame.Rect(1080, 29, 158, 41)
    ACTION = pygame.Rect(950, 668, 274, 48)
    GRID = pygame.Rect(48, 305, 862, 397)

    def __init__(self, game, keys, options):
        self.game = game
        self.j = game.journey
        self.reveal = 0.0
        self.keys = keys
        self.options = options
        self.index = 0
        self.mouse = (0, 0)
        self.reading = self.pressed = self.host = self.keyboard_card = None
        self.dragging = False
        self.armed = False
        self.returning = None
        self.rebound = {}
        self.rebind_source = None
        self.receipt = None
        self.step = "choose"
        self.slot = 0
        self.deck = list(self.j.run.deck)
        self.extra_width = 0
        self.leaving = False
        self.option_rects = []
        self.relayout(1280, 800)

    def relayout(self, width, height):
        self.extra_width = width - 1280
        self.width = width
        self.SKIP = pygame.Rect(width - 30 - 300, 24, 300, 44)
        self.right_w = max(360, min(470, round(width * 0.25)))
        self.right_x = width - 24 - self.right_w
        self.right_y = 132
        self.right_h = 600
        self.deck_panel = pygame.Rect(24, 132, self.right_x - 16 - 24, 600)
        self.GRID = pygame.Rect(self.deck_panel.x + 12, self.deck_panel.y + 48,
                                self.deck_panel.w - 24, self.deck_panel.h - 58)
        self.ACTION = pygame.Rect(self.right_x + 12, self.right_y + self.right_h - 46, self.right_w - 24, 42)
        self.grid_top = self.right_y + 32
        self.cell_gap = 8
        self.cell_w = (self.right_w - 12 - self.cell_gap) // 2
        self.cell_h = 224
        self.card_w = min(134, self.cell_w - 24, int((self.cell_h - 22) / 1.5))
        self.grid_bottom = self.grid_top + 2 * self.cell_h + self.cell_gap
        self.desc_rect = pygame.Rect(self.right_x + 12, self.grid_bottom + 5, self.right_w - 24,
                                     self.ACTION.top - self.grid_bottom - 10)
        self.option_rects = []
        for i in range(len(self.keys)):
            row, col = divmod(i, 2)
            self.option_rects.append(pygame.Rect(
                self.right_x + 8 + col * (self.cell_w + self.cell_gap),
                self.grid_top + row * (self.cell_h + self.cell_gap),
                self.cell_w, self.cell_h,
            ))
        self.slot_row_y = self.desc_rect.y + 2

    def activities(self):
        return (("cards", "Блистер" if self.j.packets else "Полевой дневник", pygame.Rect(38, 92, 176, 33)),
                ("seals", "Трофейный оттиск", pygame.Rect(224, 92, 176, 33)))

    def exit(self):
        if self.game.camp_theme:
            self.game.camp()
            return
        if self.j.camp_pending and not self.leaving:
            self.leaving = True
        else:
            self.game.leave_camp()

    @property
    def key(self):
        return self.keys[self.index]

    def select(self, index):
        self.index = index % len(self.keys)
        self.host = self.keyboard_card = self.pressed = None
        self.dragging = False
        self.slot = 0
        self.step = "choose"
        self.armed = True
        self.returning = None
        self.rebound.clear()
        self.rebind_source = None

    def layout(self):
        return [(rect, i) for i, rect in enumerate(self.option_rects)]

    def cards(self):
        return card_grid(self.deck, self.GRID, max_width=220)

    def offer_under_mouse(self):
        if self.armed:
            return self.options[self.index]
        return next((self.options[i] for rect, i in self.layout() if rect.collidepoint(self.mouse)), self.options[self.index])

    def incompatible(self, card):
        key = self.key
        if self.step in ("partner", "rebind"):
            return "Для этого партнёра нужна другая карта со Связью."
        if not self.j.is_seal_offer(key):
            return "Для связанной карты в колоде нет нового партнёра."
        marks = self.j.slots(card)
        if any(m["key"] == key for m in marks):
            return "На карте уже есть эта печать."
        if not fits(card, key) and not (key == "mute_knot" and any(m["key"] == "sewn_silence" for m in marks)):
            if key.startswith("gp_"):
                return "Печать не подходит этой карте."
            return f"Нужен тег «{M.tag_label(SEALS[key].tag)}»."
        if key == "mute_knot" and not any(c is not card and "linked" in M.card_rules(c.d) for c in self.deck):
            return "Нужна другая карта со Связью."
        return "Текущая печать нужна для связанного эффекта."

    def target_at(self, pos):
        return next((c for r,c in self.cards() if r.collidepoint(pos)), None)

    def targets(self):
        if self.step == "rebind":
            source = self.rebind_source
            needs_link = self.j.needs_linked_partner(source, self.host)
            return [c for c in [self.options[self.index].card, *self.deck]
                    if c not in (source, self.host) and (not needs_link or "linked" in M.card_rules(c.d))]
        if self.step == "partner":
            return [c for c in self.deck if c is not self.host and
                    (self.key == "bond" or "linked" in M.card_rules(c.d))]
        if self.j.is_seal_offer(self.key):
            return self.options[self.index].hosts
        if self.key == "relic":
            return ()
        return [c for c in self.deck if self.game.can_exchange(self.key, c)]

    def finish_host(self):
        if self.key in PARTNER_SEALS:
            self.step = "partner"
            self.keyboard_card = None
        elif self.j.is_seal_offer(self.key):
            self.game.take(self.key, self.host, replace=self.slot)
        else:
            self.rebind_source = next((c for c in self.j.linked_to(self.host) if c.uid not in self.rebound), None)
            if self.rebind_source:
                self.step = "rebind"
                self.keyboard_card = None
            else:
                self.game.take(self.key, outgoing=self.host, rebind=self.rebound)

    def apply_to(self, card):
        if card not in self.targets():
            return
        if self.step == "rebind":
            self.rebound[self.rebind_source.uid] = "new" if card is self.options[self.index].card else card.uid
            self.finish_host()
            return
        if self.step == "partner":
            self.game.take(self.key, self.host, card, replace=self.slot)
            return
        self.host = card
        self.slot = 0
        marks = self.j.slots(card)
        if self.last_step(card) or (marks and (not self.j.is_seal_offer(self.key) or not self.j.adds_slot(card))):
            if self.j.is_seal_offer(self.key):
                self.slot = self.j.replaceable_slots(card, self.key)[0]
            self.step = "replace"
        else:
            self.finish_host()

    def last_step(self, card):
        def moves(item):
            return item.d["main"]["target"] in ("cell_step", "cell_dash")
        return (self.j.reward_step == "cards" and moves(card)
                and not moves(self.options[self.index].card)
                and not any(moves(other) for other in self.deck if other is not card))

    def confirm(self):
        if not self.armed:
            self.select(self.index)
        elif self.step == "replace":
            self.finish_host()
        elif self.keyboard_card:
            self.apply_to(self.keyboard_card)
        elif self.step in ("partner", "rebind"):
            self.keyboard_card = next(iter(self.targets()), None)
        elif not self.j.is_seal_offer(self.key):
            self.game.take(self.key)
        else:
            targets = self.targets()
            if targets:
                self.keyboard_card = targets[0]

    def slot_rect(self, i):
        slots = self.j.replaceable_slots(self.host, self.key) if self.host else [i]
        n = max(1, len(slots))
        idx = slots.index(i) if i in slots else 0
        gap = 6
        w = min(220, (self.right_w - 24 - gap * (n - 1)) // n)
        return pygame.Rect(self.right_x + 12 + idx * (w + gap), self.slot_row_y, w, 30)

    def preview_marks(self, card):
        marks = [m["key"] for m in self.j.slots(card)]
        if self.j.is_seal_offer(self.key) and self.step != "partner" and card in self.targets():
            if marks and not self.j.adds_slot(card):
                slot = self.slot if card is self.host else self.j.replaceable_slots(card, self.key)[0]
                marks[slot] = self.key
            else:
                marks.append(self.key)
        return tuple(marks)

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.WINDOWFOCUSLOST:
            self.cancel_pointer()
            return
        if self.reading:
            r = self.reading
            toggle = getattr(r, "toggle_target", None)
            if toggle is not None:
                new = toggle(ev)
                if new is not None:
                    new.mouse = self.mouse
                    self.reading = new
                    return
            if ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_LSHIFT, pygame.K_RSHIFT):
                    self.reading = None
                elif ev.key == pygame.K_BACKSPACE:
                    r.back()
            elif ev.type == pygame.MOUSEWHEEL:
                r.wheel(ev.y)
            elif ev.type == pygame.MOUSEBUTTONDOWN:
                if ev.button == 3 and isinstance(r, SealInspector):
                    self.reading = None
                elif not r.click(ev.pos, ev.button) and not r.contains(ev.pos):
                    self.reading = None
            return
        if self.j.camp_pending is not None:
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_END or (not self.keys and ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
                                               and not self.keyboard_card):
                    self.exit()
                    return
                if ev.key == pygame.K_ESCAPE and self.leaving:
                    self.leaving = False
                    return
                if ev.key in (pygame.K_c, pygame.K_p):
                    self.game.camp_activity("cards" if ev.key == pygame.K_c else "seals")
                    return
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.pressed is not None:
                start = self.pressed
                if self.SKIP.collidepoint(start) and self.SKIP.collidepoint(ev.pos):
                    self.cancel_pointer()
                    self.exit()
                    return
                for step, _, rect in self.activities():
                    if rect.collidepoint(start) and rect.collidepoint(ev.pos) and step in self.j.camp_pending:
                        self.cancel_pointer()
                        self.game.camp_activity(step)
                        return
        if not self.keys:
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self.pressed = ev.pos
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                card = self.target_at(ev.pos)
                if card and self.pressed is not None and self.target_at(self.pressed) is card:
                    self.reading = GroveInspector(self.game, card)
                self.pressed = None
            elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_TAB and self.deck:
                i = self.deck.index(self.keyboard_card) if self.keyboard_card in self.deck else -1
                self.keyboard_card = self.deck[(i+1) % len(self.deck)]
            elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                card = self.target_at(self.mouse) or self.keyboard_card
                if card:
                    self.reading = GroveInspector(self.game, card)
            return
        if ev.type == pygame.KEYDOWN:
            if getattr(ev, "repeat", False):
                return
            if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                self.cancel_pointer()
                card = self.target_at(self.mouse) or self.keyboard_card or self.offer_under_mouse().card
                if card:
                    self.reading = GroveInspector(self.game, card, preview=self.preview_marks(card))
            elif ev.key == pygame.K_ESCAPE:
                if self.game.camp_theme and not self.armed:
                    self.game.camp()
                else:
                    self.back()
            elif ev.key == pygame.K_END:
                self.game.take("skip")
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.confirm()
            elif ev.key in (pygame.K_LEFT, pygame.K_RIGHT):
                delta = 1 if ev.key == pygame.K_RIGHT else -1
                if self.step == "replace" and self.j.is_seal_offer(self.key):
                    slots = self.j.replaceable_slots(self.host, self.key)
                    self.slot = slots[(slots.index(self.slot)+delta) % len(slots)]
                else:
                    self.select(self.index+delta)
            elif ev.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_TAB):
                targets = self.targets()
                if targets:
                    i = targets.index(self.keyboard_card) if self.keyboard_card in targets else -1
                    self.keyboard_card = targets[(i+(-1 if ev.key == pygame.K_UP else 1)) % len(targets)]
            elif pygame.K_1 <= ev.key < pygame.K_1+len(self.keys):
                self.select(ev.key-pygame.K_1)
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3:
            self.back()
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            offer = self.offer_index(ev.pos)
            if offer is not None and self.step != "rebind":
                self.select(offer)
            self.pressed = ev.pos
        elif ev.type == pygame.MOUSEMOTION and self.pressed is not None:
            if self.offer_index(self.pressed) is not None and self.step == "choose":
                self.dragging = self.dragging or pygame.Vector2(self.pressed).distance_to(ev.pos) > 5
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.pressed is not None:
            start = self.pressed
            offer = self.offer_index(start)
            moved = self.dragging or pygame.Vector2(start).distance_to(ev.pos) > 5
            self.pressed = None
            self.dragging = False
            if offer is not None and self.step == "choose" and moved:
                card = self.target_at(ev.pos)
                if card in self.targets():
                    self.apply_to(card)
                elif not self.j.is_seal_offer(self.key) and self.ACTION.collidepoint(ev.pos):
                    self.game.take(self.key)
                else:
                    self.returning = (pygame.Vector2(ev.pos), pygame.Vector2(start), .20)
                return
            if self.SKIP.collidepoint(start) and self.SKIP.collidepoint(ev.pos):
                self.game.take("skip")
            elif self.step == "replace" and self.j.is_seal_offer(self.key) and any(
                    self.slot_rect(i).collidepoint(start) and self.slot_rect(i).collidepoint(ev.pos)
                    for i in self.j.replaceable_slots(self.host, self.key)):
                self.slot = next(i for i in self.j.replaceable_slots(self.host, self.key)
                                 if self.slot_rect(i).collidepoint(ev.pos))
            elif self.ACTION.collidepoint(start) and self.ACTION.collidepoint(ev.pos):
                self.confirm()
            elif self.step == "rebind" and offer == self.index and self.offer_index(ev.pos) == offer:
                self.apply_to(self.options[self.index].card)
            else:
                card = self.target_at(ev.pos)
                if card is not None and not moved and self.target_at(start) is card:
                    if self.armed and card in self.targets() and self.step != "replace":
                        self.apply_to(card)
                    else:
                        self.reading = GroveInspector(self.game, card)

    def offer_index(self, pos):
        return next((i for rect, i in self.layout() if rect.collidepoint(pos)), None)

    def cancel_pointer(self):
        if self.dragging and self.pressed is not None:
            self.returning = (pygame.Vector2(self.mouse), pygame.Vector2(self.pressed), .20)
        self.pressed = None
        self.dragging = False

    def back(self):
        self.cancel_pointer()
        if self.step == "rebind" and self.rebound:
            uid = next(reversed(self.rebound))
            del self.rebound[uid]
            self.finish_host()
        elif self.step in ("partner", "rebind") and self.j.slots(self.host):
            self.step = "replace"
            self.keyboard_card = None
        else:
            self.select(self.index)
            self.armed = False

    def update(self, dt):
        self.reveal += dt
        if self.receipt:
            text, remaining = self.receipt
            self.receipt = (text, remaining-dt) if remaining > dt else None
        if self.returning:
            start, end, remaining = self.returning
            self.returning = (start, end, remaining-dt) if remaining > dt else None

    def _fit_lines(self, surf, text, x, y, width, size, color, bottom, bold=False):
        wrapped = [line for p in str(text).splitlines() for line in wrap_text(surf, p, size, width, bold)]
        limit = max(0, (bottom - y) // (size + 5))
        if len(wrapped) > limit and limit:
            wrapped = wrapped[:limit]
            wrapped[-1] = wrapped[-1].rstrip(".,") + "…"
        for n, line in enumerate(wrapped[:limit]):
            T.text(surf, line, (x, y + n * (size + 5)), size, color, bold)
        return y + min(len(wrapped), limit) * (size + 5)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        draw_backdrop(surf, self.j.chapter, camp=True)
        is_card = self.j.reward_step == "cards"
        T.text(surf, f"{self.j.sortie.name}   /   Бой {self.j.stage+1} из {len(self.j.sortie.route)}",
               (38, 17), 16, GOLD, True)
        packet = is_card and self.j.packets and "cards" in (self.j.camp_pending or ())
        title = "Блистер · " + self.j.schools[self.j.school-1].theme if packet else "Привал"
        T.text(surf, title, (36, 40), 26 if packet else 36, PAPER, True)
        if is_card and self.j.level < 4 and self.j.stage in (0, 2):
            tip = LESSON_TIPS[self.j.school-1][self.j.stage//2] if self.j.hero == "elf" else self.j.sortie.lesson
        elif not is_card and self.j.sortie.route[self.j.stage][0] != "battle":
            tip = "На карте с одной печатью открывается второе гнездо."
        elif is_card and "seals" in (self.j.camp_pending or ()):
            tip = "У костра есть трофейный оттиск."
        else:
            tip = "Осмотри колоду перед выходом · F1"
        recovery = self.j.camp_heal
        if recovery and recovery[0] != recovery[1]:
            healing = f"{recovery[0]} → {recovery[1]} HP"
            if packet:
                T.text(surf, healing, (367, 17), 15, GREEN)
            else:
                T.text(surf, "Перевязала раны · " + healing, (240, 52), 17, GREEN)
        upcoming = self.j.sortie.route[self.j.stage+1][1]
        branches = self.j.branch_options()
        route = "Развилка · " + " / ".join(branches) if branches else "Далее · " + upcoming
        route_width = max(120, self.SKIP.left - 531)
        y = lines(surf, route, 515, 23, route_width, 17, PAPER)
        hints = FREE_HINTS if self.j.level == 4 else ENCOUNTER_HINTS
        lines(surf, "Выбери угрозу и трофей у выхода." if branches else hints.get(upcoming, tip),
              515, y + 1, route_width, 15, DIM, bottom=91)
        if self.receipt:
            lines(surf, self.receipt[0], 510, 100, 430 + self.extra_width, 15, GOLD, True)
        exit_label = "Уйти без оставшихся наград" if self.leaving else "Дальше по тропе · End"
        if self.game.camp_theme:
            exit_label = "К костру · End"
        draw_button(surf, self.SKIP, exit_label, self.SKIP.collidepoint(self.mouse), size=17)
        pending = self.j.camp_pending or ()
        for step, label, rect in self.activities():
            draw_button(surf, rect, label, step in pending and step == self.j.reward_step, on=step in pending)
        if self.keys and not self.receipt:
            relic = " · Реликвия вместо печати" if "relic" in self.keys else ""
            source = {"swamp": "Отпечаток в смоле", "crypt": "Узел погребальной нити",
                      "forge": "Клеймо на остывшем металле", "pass": "Морозный оттиск на льду",
                      "steppe": "След на камне под грозой"}[self.j.chapter]
            text = "Какой приём из полевых записей запомнить?" if is_card else source + relic
            if packet:
                text = "Возьми одну карту из блистера. Перетащи её на карту в колоде для обмена."
            lines(surf, text, 420, 98, 790 + self.extra_width, 15, DIM)
        # Панель колоды слева
        frame(surf, self.deck_panel)
        T.text(surf, f"Твоя колода  ·  {len(self.deck)}", (self.deck_panel.x + 18, self.deck_panel.y + 8),
               22, PAPER, True)
        if not self.keys:
            T.text(surf, "На этом привале все возможности использованы." if not pending
                   else "Для этого оттиска в колоде пока нет подходящих карт.",
                   (self.deck_panel.x + 350, self.deck_panel.y + 13), 16, DIM)
        for rect, card in self.cards():
            draw_face(surf, rect, card, self.j.slots(card), journey=self.j)
            if rect.collidepoint(self.mouse) or card is self.keyboard_card:
                pygame.draw.rect(surf, GOLD, rect.inflate(4, 4), 2, border_radius=5)
        if not self.keys:
            if self.reading:
                self.reading.draw(surf, self.mouse)
            T.text(surf, "Клик или Shift · рассмотреть карту", (48, 746), 15, DIM)
            return
        if self.step == "partner":
            hint = f"Выбери партнёра для «{self.host.name}»"
        elif self.step == "replace" and self.last_step(self.host):
            hint = "Ты отдаёшь последнюю карту с основным шагом"
        elif self.step == "rebind":
            hint = f"Перепривяжи «{self.rebind_source.name}»"
        elif self.key == "relic":
            hint = "Реликвия действует на весь забег"
        elif self.armed:
            hint = "Положи карту на замену или добавь в колоду" if is_card else "Перенеси печать на подсвеченную карту"
        else:
            hint = "Выбери награду · своя карта открывает осмотр"
        T.text(surf, hint, (self.deck_panel.x + 280, self.deck_panel.y + 12), 17, GREEN)
        targets = self.targets()
        hover = self.target_at(self.mouse) or self.keyboard_card
        card_rects = dict((card.uid, rect) for rect, card in self.cards())
        anchor = self.rebind_source if self.step == "rebind" else self.host if self.step == "partner" else None
        if anchor and hover in targets:
            points = [card_rects.get(anchor.uid), card_rects.get(hover.uid)]
            if all(points):
                source, dest = points
                y = min(source.top, dest.top) - 5
                pygame.draw.lines(surf, GREEN, False,
                                  (source.midtop, (source.centerx, y), (dest.centerx, y), dest.midtop), 3)
        for rect, card in self.cards():
            marks = tuple(m["key"] for m in self.j.slots(card))
            draw_face(surf, rect, card, marks, journey=self.j)
            if self.armed and card not in targets and self.key != "relic" and card is not self.host and card is not anchor:
                T.frame(surf, rect, 78, accent=(69, 78, 73), corners=False, radius=4, fill=(9, 21, 21))
            elif card is hover or card is self.host:
                pygame.draw.rect(surf, GOLD, rect.inflate(5, 5), 3, border_radius=5)
            elif self.armed and (self.j.is_seal_offer(self.key) or self.step == "rebind"):
                pygame.draw.rect(surf, GREEN, rect.inflate(3, 3), 2, border_radius=5)
        # Правая колонка: выбор награды
        frame(surf, pygame.Rect(self.right_x, self.right_y, self.right_w, self.right_h))
        T.text(surf, f"Награда   ·   выбери   ·   {self.index+1} из {len(self.keys)}",
               (self.right_x + 12, self.right_y + 7), 16, GOLD, True)
        for rect, i in self.layout():
            op, key = self.options[i], self.keys[i]
            active = i == self.index and self.armed
            hovered = rect.collidepoint(self.mouse) or i == self.index
            border = GOLD if active else (212, 176, 111) if hovered else (103, 86, 64)
            fill = (46, 36, 26) if active else (35, 28, 22) if hovered else (24, 20, 18)
            T.frame(surf, rect, 250, accent=border, fill=fill, corners=False, radius=8)
            if hovered:
                pygame.draw.line(surf, T.mix(border, fill, 0.55), (rect.x + 12, rect.y + 5),
                                 (rect.right - 12, rect.y + 5), 1)
            if self.j.is_seal_offer(key):
                draw_seal(surf, key, (rect.centerx, rect.y + rect.h // 2 - 12), min(112, rect.w - 34), -10)
                T.text(surf, fit_text(op.title, 14, rect.w - 12), (rect.centerx, rect.bottom - 22), 14,
                       GREEN if hovered else PAPER, True, center=True)
            elif op.card:
                face = pygame.Rect(0, 0, self.card_w, round(self.card_w * 1.5))
                face.midtop = (rect.centerx, rect.y + 5)
                if packet and self.reveal < .48:
                    t = min(1, max(0, (self.reveal - i * .065) / .26))
                    face.y += round(5 * (1 - t) ** 3)
                    if t == 0:
                        face = None
                if face:
                    draw_face(surf, face, op.card)
                T.text(surf, fit_text(op.title, 13, rect.w - 10), (rect.centerx, rect.bottom - 19), 13,
                       GREEN if hovered else PAPER, True, center=True)
            else:
                T.text(surf, fit_text(op.title, 17, rect.w - 16), (rect.centerx, rect.centery - 14), 17,
                       GOLD, True, center=True)
                T.text(surf, fit_text(op.label, 13, rect.w - 16), (rect.centerx, rect.centery + 10), 13,
                       PAPER, center=True)
            if active:
                pygame.draw.line(surf, GOLD, (rect.x + 10, rect.bottom - 4), (rect.right - 10, rect.bottom - 4), 3)
        op = self.options[self.index]
        subject = self.host if self.step != "choose" else hover
        desc = self.desc_rect
        if subject:
            caption = "Карта в твоей колоде"
            if is_card:
                caption = "В твоей колоде"
                if self.armed and self.step != "rebind" and subject in targets:
                    caption = f"Вместо неё · {op.card.name}"
            elif self.j.is_seal_offer(self.key) and self.step != "partner":
                caption = "После наложения" if subject in targets else "В твоей колоде"
            T.text(surf, caption, (desc.x, desc.y), 15, GREEN, True)
            marks = self.game.seal_label(subject)
            if self.j.is_seal_offer(self.key) and self.step == "choose" and subject not in targets:
                info = self.incompatible(subject)
            else:
                info = marks or ("Свободное гнездо" if self.j.is_seal_offer(self.key) else "Без печати")
                if self.armed and self.j.is_seal_offer(self.key) and subject in targets and self.j.adds_slot(subject):
                    info += " · Получит вторую печать"
                elif self.armed and self.j.is_seal_offer(self.key) and subject in targets and marks:
                    info = "Под замену: " + info
                elif self.step == "replace":
                    info = "Уйдёт вместе с картой: " + info
            self._fit_lines(surf, info, desc.x, desc.y + 22, desc.w, 14, PAPER, desc.bottom)
            if self.step == "replace" and self.j.is_seal_offer(self.key):
                for i in self.j.replaceable_slots(subject, self.key):
                    rect = self.slot_rect(i)
                    allowed = i in self.j.replaceable_slots(subject, self.key)
                    title = ("✓ " if i == self.slot else "") + SEALS[self.j.slots(subject)[i]["key"]].name
                    draw_button(surf, rect, title, i == self.slot, on=allowed, size=13)
        elif self.j.is_seal_offer(self.key):
            T.text(surf, f"Подходящие карты   {len(targets)} / {len(self.deck)}", (desc.x, desc.y), 15, GREEN, True)
            self._fit_lines(surf, op.text, desc.x, desc.y + 22, desc.w, 14, PAPER, desc.bottom)
        elif is_card:
            self._fit_lines(surf, op.text, desc.x, desc.y + 4, desc.w, 14, PAPER, desc.bottom)
        else:
            self._fit_lines(surf, op.text, desc.x, desc.y + 2, desc.w, 14, PAPER, desc.bottom)
        button = "Добавить в колоду" if is_card else "Взять реликвию" if self.key == "relic" else "Выбрать карту"
        if not self.armed:
            button = "Выбрать награду"
        elif self.step == "replace":
            button = "Заменить печать" if self.j.is_seal_offer(self.key) else "Подтвердить обмен"
        elif self.step in ("partner", "rebind"):
            button = "Выбрать партнёра"
        elif self.keyboard_card:
            button = "Наложить печать" if self.j.is_seal_offer(self.key) else "Обменять карту"
        draw_button(surf, self.ACTION, button, self.ACTION.collidepoint(self.mouse), size=17)
        T.text(surf, "1–4 · награда     Tab · карта     Enter · выбор     Shift · осмотр", (self.deck_panel.x + 20, 746), 15, DIM)
        ghost = self.mouse if self.dragging else None
        if self.returning and ghost is None:
            start, end, remaining = self.returning
            ghost = start.lerp(end, 1 - remaining / .20)
        if ghost is not None and self.j.is_seal_offer(self.key):
            draw_seal(surf, self.key, ghost, 74, -12)
        elif ghost is not None and op.card:
            rect = pygame.Rect(0, 0, 85, 128)
            rect.center = ghost
            draw_face(surf, rect, op.card)
        if self.reading:
            self.reading.draw(surf, self.mouse)
