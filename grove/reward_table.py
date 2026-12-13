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

    def relayout(self, width, height):
        self.extra_width = width - 1280
        self.SKIP = type(self).SKIP.move(self.extra_width-104, 0).inflate(208, 0)
        self.ACTION = type(self).ACTION.move(self.extra_width, 0)
        self.GRID = type(self).GRID.copy()
        self.GRID.w += self.extra_width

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
        width = (1204 + self.extra_width - 12*(len(self.keys)-1)) // max(1, len(self.keys))
        return [(pygame.Rect(38+i*(width+12), 134, width, 112), i) for i in range(len(self.keys))]

    def cards(self):
        return card_grid(self.deck, self.GRID)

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
        return pygame.Rect(950 + self.extra_width, 555+44*i, 274, 40)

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
            if ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_LSHIFT, pygame.K_RSHIFT):
                    self.reading = None
                elif ev.key == pygame.K_BACKSPACE:
                    self.reading.back()
            elif ev.type == pygame.MOUSEWHEEL:
                self.reading.wheel(ev.y)
            elif ev.type == pygame.MOUSEBUTTONDOWN:
                if not self.reading.click(ev.pos, ev.button) and not self.reading.contains(ev.pos):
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
                self.slot = (ev.pos[1]-555)//44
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

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        draw_backdrop(surf, self.j.chapter, camp=True)
        extra = self.extra_width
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
        route_width = self.SKIP.left - 531
        y = lines(surf, route, 515, 23, route_width, 17, PAPER)
        hints = FREE_HINTS if self.j.level == 4 else ENCOUNTER_HINTS
        lines(surf, "Выбери угрозу и трофей у выхода." if branches else hints.get(upcoming, tip),
              515, y+1, route_width, 15, DIM, bottom=91)
        if self.receipt:
            lines(surf, self.receipt[0], 510, 100, 430+extra, 15, GOLD, True)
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
                      "forge": "Клеймо на остывшем металле"}[self.j.chapter]
            text = "Какой приём из полевых записей запомнить?" if is_card else source + relic
            if packet:
                text = "Возьми одну карту из блистера. Перетащи её на карту в колоде для обмена."
            lines(surf, text, 420, 99, 790+extra, 16, DIM)
        if not self.keys:
            frame(surf, pygame.Rect(30, 251, 1210+extra, 473))
            T.text(surf, "Колода у костра", (48, 265), 20, PAPER, True)
            text = "На этом привале все возможности использованы." if not pending else "Для этого оттиска в колоде пока нет подходящих карт."
            T.text(surf, text, (270, 266), 17, DIM)
            for rect, card in self.cards():
                draw_face(surf, rect, card, tuple(m["key"] for m in self.j.slots(card)))
                if rect.collidepoint(self.mouse) or card is self.keyboard_card:
                    pygame.draw.rect(surf, GOLD, rect.inflate(4,4), 2)
            if self.reading:
                self.reading.draw(surf, self.mouse)
            return
        for rect, i in self.layout():
            op, key = self.options[i], self.keys[i]
            active = i == self.index and self.armed
            T.frame(surf, rect, 246, accent=GOLD if active else (89, 117, 101),
                    fill=(28, 44, 41), corners=False, radius=5)
            if self.j.is_seal_offer(key):
                draw_seal(surf, key, (rect.x+46, rect.centery), 73, -10)
            elif op.card:
                face = pygame.Rect(rect.x+8, rect.y+5, 68, 102)
                if packet and self.reveal < .48:
                    t = min(1, max(0, (self.reveal-i*.065)/.26))
                    face.y += round(5*(1-t)**3)
                    if t == 0:
                        face = None
                if face:
                    draw_face(surf, face, op.card)
            x = rect.x + (85 if is_card else 91 if op.card or self.j.is_seal_offer(key) else 16)
            label = op.label
            if is_card:
                family = "Нейтральная" if key in self.j.data["cards"]["neutral"] else NAMES[self.j.hero]
                resource = "Жар" if self.j.hero == "pyro" else "Энергия"
                label = f"{family}   ·   {resource} {op.card.cost}"
            T.text(surf, label, (x, rect.y+13), 14, GREEN)
            end = lines(surf, op.title, x, rect.y+35, rect.right-x-9, 18, PAPER, True)
            excerpt = wrap_text(surf, op.text, 14, rect.right-x-18)
            count = max(0, (rect.bottom-6-end)//18)
            for n, line in enumerate(excerpt[:count]):
                if n == count-1 and len(excerpt) > count:
                    line = line.rstrip(".,") + "…"
                T.text(surf, line, (x, end+n*18), 14, DIM)
            if active:
                pygame.draw.line(surf, GOLD, (rect.x+9,rect.bottom-4),(rect.right-9,rect.bottom-4),3)

        frame(surf, pygame.Rect(30, 251, 897+extra, 473))
        frame(surf, pygame.Rect(936+extra, 251, 303, 473))
        T.text(surf, f"Твоя колода  ·  {len(self.deck)}", (49, 258), 24, PAPER, True)
        targets = self.targets()
        hint = "Выбери награду · своя карта открывает осмотр"
        if self.armed:
            hint = "Положи карту на замену или добавь в колоду" if is_card else "Перенеси печать на подсвеченную карту"
        if self.step == "partner":
            hint = f"Выбери партнёра для «{self.host.name}»"
        elif self.step == "replace" and self.last_step(self.host):
            hint = "Ты отдаёшь последнюю карту с основным шагом"
        elif self.step == "rebind":
            hint = f"Перепривяжи «{self.rebind_source.name}»"
        elif self.key == "relic":
            hint = "Реликвия действует на весь забег"
        T.text(surf, hint, (346, 265), 17, GREEN)
        hover = self.target_at(self.mouse) or self.keyboard_card
        card_rects = dict((card.uid, rect) for rect, card in self.cards())
        anchor = self.rebind_source if self.step == "rebind" else self.host if self.step == "partner" else None
        if anchor and hover in targets:
            points = [card_rects.get(anchor.uid), card_rects.get(hover.uid)]
            if all(points):
                source, dest = points
                y = min(source.top, dest.top)-5
                pygame.draw.lines(surf, GREEN, False,
                                  (source.midtop, (source.centerx, y), (dest.centerx, y), dest.midtop), 3)
        for rect, card in self.cards():
            marks = tuple(m["key"] for m in self.j.slots(card))
            draw_face(surf, rect, card, marks)
            if self.armed and card not in targets and self.key != "relic" and card is not self.host and card is not anchor:
                T.frame(surf, rect, 78, accent=(69,78,73), corners=False, radius=4, fill=(9, 21, 21))
            elif card is hover or card is self.host:
                pygame.draw.rect(surf, GOLD, rect.inflate(5,5), 3, border_radius=5)
            elif self.armed and (self.j.is_seal_offer(self.key) or self.step == "rebind"):
                pygame.draw.rect(surf, GREEN, rect.inflate(3,3), 2, border_radius=5)
        op = self.options[self.index]
        subject = self.host if self.step != "choose" else hover
        if is_card:
            card = subject or self.offer_under_mouse().card
            caption = "Карта награды"
            if subject:
                caption = "В твоей колоде"
                if self.armed and self.step != "rebind" and subject in targets:
                    caption = f"Вместо неё · {op.card.name}"
            lines(surf, caption, 950+extra, 263, 274, 15, GREEN, True)
            marks = tuple(m["key"] for m in self.j.slots(card))
            draw_face(surf, pygame.Rect(989+extra, 307, 194, 291), card, marks)
        elif subject and self.j.is_seal_offer(self.key) and self.step != "partner":
            caption = "После наложения" if subject in targets else "В твоей колоде"
            T.text(surf, caption, (1087+extra, 274), 17, GREEN, True, center=True)
            draw_face(surf, pygame.Rect(1017+extra, 286, 140, 210), subject, self.preview_marks(subject))
        else:
            y = lines(surf, op.title, 952+extra, 267, 269, 22, GOLD, True)
            lines(surf, op.text, 952+extra, y+7, 267, 16, PAPER, bottom=493)
            pygame.draw.line(surf, (104,127,107), (951+extra,494),(1223+extra,494))
        if subject:
            y = lines(surf, self.j.card_label(subject), 952+extra, 605 if is_card else 504, 267, 17, GREEN, True)
            if self.step == "replace" and self.j.is_seal_offer(self.key):
                for i, mark in enumerate(self.j.slots(subject)):
                    rect = self.slot_rect(i)
                    allowed = i in self.j.replaceable_slots(subject, self.key)
                    title = ("✓ " if i == self.slot else "") + SEALS[mark["key"]].name
                    draw_button(surf, rect, title, i==self.slot, on=allowed, size=15)
            else:
                marks = self.game.seal_label(subject)
                info = marks or ("Свободное гнездо" if self.j.is_seal_offer(self.key) else "Без печати")
                if self.step == "replace":
                    info = "Уйдёт вместе с картой: "+info
                elif self.j.is_seal_offer(self.key) and self.step == "choose":
                    if subject not in targets:
                        info = self.incompatible(subject)
                    elif self.j.adds_slot(subject):
                        info += " · Получит вторую печать"
                    elif marks:
                        info = "Под замену: "+info
                lines(surf, info, 952+extra, y+5, 269, 15, DIM, bottom=self.ACTION.top)
        elif self.j.is_seal_offer(self.key):
            lines(surf, f"Подходящие карты   {len(targets)} / {len(self.deck)}", 952+extra, 508, 269, 17, GREEN, True)
        button = "Добавить в колоду" if is_card else "Взять реликвию" if self.key == "relic" else "Выбрать карту"
        if not self.armed:
            button = "Выбрать награду"
        elif self.step == "replace":
            button = "Заменить печать" if self.j.is_seal_offer(self.key) else "Подтвердить обмен"
        elif self.step in ("partner", "rebind"):
            button = "Выбрать партнёра"
        elif self.keyboard_card:
            button = "Наложить печать" if self.j.is_seal_offer(self.key) else "Обменять карту"
        draw_button(surf, self.ACTION, button, self.ACTION.collidepoint(self.mouse), size=18)
        T.text(surf, "1–4 · награда     Tab · карта     Enter · выбор     Shift · осмотр", (270, 746), 15, DIM)
        ghost = self.mouse if self.dragging else None
        if self.returning and ghost is None:
            start, end, remaining = self.returning
            ghost = start.lerp(end, 1-remaining/.20)
        if ghost is not None and self.j.is_seal_offer(self.key):
            draw_seal(surf, self.key, ghost, 74, -12)
        elif ghost is not None and op.card:
            rect = pygame.Rect(0, 0, 85, 128)
            rect.center = ghost
            draw_face(surf, rect, op.card)
        if self.reading:
            self.reading.draw(surf, self.mouse)
