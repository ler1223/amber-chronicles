"""Полигон карт «Лунной рощи»: проверка любых карт в бою и заметки для правок.

Режим не пишет в основной забег: LabJourney живёт только на время боя.
В бою: C — список всех карт (положить любую в руку), N — заметка к наведённой карте,
Esc — вернуться в полигон. Заметки сохраняются в save/grove_card_notes.json и .md.
"""
from collections import Counter
from copy import deepcopy
import math
from types import SimpleNamespace

import pygame

from deck import model as M, cardface as CF
from deck.battle import HAND_MAX
from ui import theme as T
from . import content as C, czn_selected as CZN, faerie_cards as FAERIE, wild_cards as WILD
from . import pyro_cards as P, merc_cards as MC, hunter_cards as HC
from .notes import CardNotes, NoteEditor, draw_note_mark
from .panels import (DIM, GOLD, GREEN, PAPER, button, draw_backdrop, draw_face, frame, lines,
                     wrap_text)
from .roster import NAMES
from .run import Journey
from .screens import GroveFightScreen
from .voyage import Voyage, fresh
from deck.screens.rendering import wide_layout

LAB_MAX_DECK = 40
LAB_DUMMY = "lab_dummy"
LAB_FOE_CELLS = ((10, 3), (9, 2), (9, 4), (11, 2), (11, 4), (10, 5))
LAB_ENEMIES = {
    LAB_DUMMY: {
        "name": "Манекен",
        "sprite": "slime",
        "hp": 999,
        "speed": 0,
        "cycle": [{"kind": "idle", "name": "Ждёт"}],
        "tactic": "Мишень",
        "about": "Тестовая мишень Полигона: 999 HP, не двигается и не атакует. Для визуала и проверки карт.",
    },
}

_LAB_CACHE = None


def lab_catalogue():
    """Все определения карт Рощи, пулы по героям (карты героя + нейтралы + токены)."""
    global _LAB_CACHE
    if _LAB_CACHE is not None:
        return _LAB_CACHE
    journeys = {hero: Journey(None, 1, hero) for hero in NAMES}
    defs = {}
    for j in journeys.values():
        defs.update(deepcopy(j.data["cards"]["cards"]))
    defs.update(deepcopy(WILD.CARDS))
    tokens = frozenset(cid for cid, d in defs.items()
                       if d.get("token") or d.get("category") == "token")
    neutral = frozenset(journeys["elf"].data["cards"]["neutral"])
    pools, starters = {}, {}
    for hero, j in journeys.items():
        ids = set(j.catalogue())
        if hero == "elf":
            ids |= set(FAERIE.CARDS) | set(FAERIE.TOKENS) | set(CZN.ELF_CARDS)
            ids |= set(CZN.ELF_TOKENS) | set(C.CARDS) | set(WILD.CARDS)
        elif hero == "pyro":
            ids |= set(P.CARDS) | set(P.HYBRIDS)
        elif hero == "merc":
            ids |= set(MC.CARDS)
        elif hero == "hunter":
            ids |= set(HC.CARDS) | set(HC.TOKENS)
        ids |= set(tokens)
        pools[hero] = tuple(cid for cid in ids if cid in defs)
        starters[hero] = tuple(cid for cid in j.data["heroes"]["heroes"][hero].get("starter", ())
                               if cid in defs)
    enemies = deepcopy(journeys["elf"].data["enemies"]["enemies"])
    enemies.update(deepcopy(LAB_ENEMIES))
    _LAB_CACHE = {"defs": defs, "pools": pools, "tokens": tokens, "neutral": neutral,
                  "starters": starters, "enemies": enemies}
    return _LAB_CACHE


def lab_starter(hero):
    cat = lab_catalogue()
    ids = list(cat["starters"].get(hero) or ())
    if ids:
        return ids
    return [cid for cid in cat["pools"].get(hero, ())[:10]]


class LabJourney(Journey):
    """Временный забег Полигона: выбранные карты и противники, без сохранения."""

    def __init__(self, hero, deck_ids, enemy_ids=None, *, seed=1):
        hero = hero if hero in NAMES else "elf"
        super().__init__(None, seed=seed, hero=hero)
        cat = lab_catalogue()
        self.data["cards"]["cards"].update(deepcopy(cat["defs"]))
        self.data["enemies"]["enemies"].update(deepcopy(cat["enemies"]))
        self.lab = True
        deck = [cid for cid in deck_ids if cid in self.data["cards"]["cards"]]
        self.lab_deck = tuple(deck)
        enemies = [eid for eid in (enemy_ids or ())
                   if eid in self.data["enemies"]["enemies"]]
        self.lab_enemies = tuple(enemies[:6]) or (LAB_DUMMY,)
        self.path = None
        self.seed = int(seed)
        self.attempt = 1
        self.level, self.school, self.cycle, self.stage = 4, 4, 0, 0
        self.phase = "battle"
        self.custom = True
        self.legacy = False
        self.packets = self.packet_open = False
        self.camp_pending = self.camp_heal = self.camp_kettle = None
        self.reward_step = "cards"
        self.branches = {}
        self.build_counts = {}
        self.cleared = set()
        self.record = 0
        self.history = []
        self.shown = {}
        self.marks = {}
        self.chips = []
        self.trial_records = {}
        self.trials_unlocked = False
        self._sortie = SimpleNamespace(name="Полигон карт", chapter="swamp",
                                       route=(("battle", "Полигон карт"),))
        self._lesson = SimpleNamespace(
            theme="Полигон карт",
            lesson="Любые карты в бою. C — карта в руку, N — заметка к наведённой карте, "
                   "Esc — вернуться в полигон.",
            opening=())
        run = M.Run(data=self.data, seed=self.seed, hero=hero, starter=list(deck) or None,
                    route=["swamp"], milestone=1)
        run.scale = lambda: (1.0, 1.0)
        run.deck = [M.Card(cid, run.defs) for cid in deck]
        run.album = list(run.deck)
        run.gold = 0
        run.relics = []
        run.relic_state = {}
        run.fight = run.kills = 0
        run.depth = 1
        run.hp = run.max_hp
        run.hero_name = NAMES[hero]
        if hero == "pyro":
            run._mark_heat_payment(run.deck)
        self.run = run
        self.voyage = fresh()
        Voyage(self).refresh()

    @property
    def sortie(self):
        return self._sortie

    @property
    def starting_lesson(self):
        return self._lesson

    def fight(self):
        edefs = self.data["enemies"]["enemies"]
        enemies = [(eid, LAB_FOE_CELLS[i % len(LAB_FOE_CELLS)])
                   for i, eid in enumerate(self.lab_enemies)]
        return {
            "name": "Полигон карт",
            "map": "ex_slime_throne",
            "hero": (2, 3),
            "enemies": enemies,
            "boss": any(edefs.get(eid, {}).get("boss") for eid, _ in enemies),
            "elite": any(edefs.get(eid, {}).get("elite") for eid, _ in enemies),
        }

    def save(self):
        return None


class LabCardBrowser:
    """Общий каталог карт для экрана Полигона и списка «Карты в руку» в бою."""

    CARD_W = 124
    CARD_GAP = 9

    def __init__(self, game, hero):
        self.game = game
        self.data = lab_catalogue()
        self.hero = hero if hero in NAMES else "elf"
        self.cards = {}
        self.filter = "all"
        self.query = ""
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.max_scroll = 0
        self.rects = []
        self.area = pygame.Rect(0, 0, 0, 0)
        self.items = ()
        self.rebuild()

    @property
    def notes(self):
        return self.game.card_notes

    def set_hero(self, hero):
        if hero not in NAMES or hero == self.hero:
            return
        self.hero = hero
        self.scroll = self.scroll_target = 0.0
        self.rebuild()

    def card(self, cid):
        if cid not in self.cards:
            self.cards[cid] = M.Card(cid, self.data["defs"])
        return self.cards[cid]

    def kind(self, cid):
        if cid in self.data["tokens"]:
            return "tokens"
        if cid in self.data["neutral"]:
            return "neutral"
        return "hero"

    def filters(self):
        return (("all", "Все"), ("hero", NAMES.get(self.hero, self.hero)),
                ("neutral", "Нейтралы"), ("tokens", "Токены"), ("noted", "С заметками"))

    def set_filter(self, key):
        self.filter = key
        self.scroll = self.scroll_target = 0.0
        self.rebuild()

    def set_query(self, query):
        self.query = str(query)[:30]
        self.scroll = self.scroll_target = 0.0
        self.rebuild()

    def rebuild(self):
        kind_of = {"hero": 0, "neutral": 1, "tokens": 2}
        q = self.query.strip().casefold()
        out = []
        for cid in self.data["pools"].get(self.hero, ()):
            kind = self.kind(cid)
            if self.filter in ("hero", "neutral", "tokens") and kind != self.filter:
                continue
            if self.filter == "noted" and not self.notes.has(cid):
                continue
            card = self.card(cid)
            if q:
                hay = " ".join((card.name, *card.tags, *card.tag_ids, card.text("main"))).casefold()
                if q not in hay:
                    continue
            out.append(cid)
        out.sort(key=lambda cid: (kind_of.get(self.kind(cid), 3), self.card(cid).rarity,
                                  self.card(cid).name.casefold(), cid))
        self.items = tuple(out)
        self.rects = []
        self.scroll = self.scroll_target = 0.0
        self.max_scroll = 0

    def update(self, dt):
        if abs(self.scroll_target - self.scroll) < 0.35:
            self.scroll = self.scroll_target
        else:
            self.scroll += (self.scroll_target - self.scroll) * min(1.0, dt * 18)

    def wheel(self, dy):
        self.scroll_target = max(0.0, min(self.scroll_target - dy * 90, float(self.max_scroll)))

    def hit(self, pos):
        return next((cid for r, cid in self.rects if r.collidepoint(pos)), None)

    def draw(self, surf, area, mouse, counts=None, card_w=None, show_notes=False):
        self.area = pygame.Rect(area)
        self.rects = []
        cards = self.items
        if not cards:
            self.max_scroll = 0
            return None
        card_w = int(card_w or self.CARD_W)
        gap = self.CARD_GAP
        cols = max(1, (self.area.w + gap) // (card_w + gap))
        card_h = round(card_w * CF.FH / CF.FW)
        rows = (len(cards) + cols - 1) // cols
        pitch = card_h + gap
        self.max_scroll = max(0, rows * pitch - gap - self.area.h)
        self.scroll_target = max(0.0, min(self.scroll_target, float(self.max_scroll)))
        self.scroll = max(0.0, min(self.scroll, float(self.max_scroll)))
        x0 = self.area.x + (self.area.w - (cols * card_w + (cols - 1) * gap)) // 2
        offset = int(round(self.scroll))
        first_row = max(0, offset // pitch)
        last_row = min(rows, (offset + self.area.h) // pitch + 1)
        hover = None
        previous = surf.get_clip()
        surf.set_clip(self.area.clip(previous))
        counts = counts or {}
        for row in range(first_row, last_row):
            for col in range(cols):
                i = row * cols + col
                if i >= len(cards):
                    break
                cid = cards[i]
                r = pygame.Rect(x0 + col * (card_w + gap), self.area.y + row * pitch - offset,
                                card_w, card_h)
                if r.bottom < self.area.y or r.top > self.area.bottom:
                    continue
                self.rects.append((r, cid))
                draw_face(surf, r, self.card(cid), ())
                if r.collidepoint(mouse):
                    hover = cid
                    pygame.draw.rect(surf, GOLD, r.inflate(4, 4), 2, border_radius=5)
                n = counts.get(cid, 0)
                if n:
                    _badge(surf, (r.right - 13, r.y + 13), f"×{n}" if n > 1 else "1", selected=True)
                if self.notes.has(cid):
                    draw_note_mark(surf, r)
        surf.set_clip(previous)
        if self.max_scroll:
            T.scroll_track(surf, pygame.Rect(self.area.right - 4, self.area.y, 4, self.area.h),
                           self.scroll, self.max_scroll)
        return hover

    def big_preview(self, surf, mouse, cid, bounds=None, width=258):
        if cid is None:
            return
        card = self.card(cid)
        ch = round(width * CF.FH / CF.FW)
        r = pygame.Rect(0, 0, width, ch)
        r.midtop = (mouse[0] + 22, mouse[1] - ch // 2)
        if bounds is not None:
            if r.right > bounds.right - 8:
                r.right = mouse[0] - 22
            r.x = max(bounds.x + 8, min(r.x, bounds.right - r.w - 8))
            r.y = max(bounds.y + 8, min(r.y, bounds.bottom - r.h - 8))
        CF.blit_card(surf, r, card, hot=True)


def _badge(surf, center, label, selected=False):
    col = GOLD if selected else (200, 210, 200)
    w = max(22, T.font(12, True).size(label)[0] + 10)
    r = pygame.Rect(0, 0, w, 18)
    r.center = center
    pygame.draw.rect(surf, (22, 27, 24), r, border_radius=5)
    pygame.draw.rect(surf, col, r, 1, border_radius=5)
    T.text(surf, label, r.center, 12, col, True, center=True)


def _tab_button(surf, rect, label, active, hot, size=16):
    T.frame(surf, rect, 246, accent=GOLD if active else (120, 133, 108) if hot else (84, 99, 84),
            fill=(54, 67, 44) if active else (34, 49, 43) if hot else (25, 38, 35),
            corners=False, radius=5)
    T.text(surf, label, rect.center, size, GOLD if active else PAPER if hot else (205, 214, 198),
           active, center=True)


def _short(text, size, width):
    text = str(text)
    if T.font(size).size(text)[0] <= width:
        return text
    while text and T.font(size).size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


class LabScreen:
    """Экран Полигона: герой, колода из любых его карт и нейтралов, противник."""

    def __init__(self, game, hero=None):
        self.game = game
        self.hero = hero if hero in NAMES else (
            game.journey.hero if game.journey.hero in NAMES else "elf")
        self.browser = LabCardBrowser(game, self.hero)
        self.deck = lab_starter(self.hero)
        self.enemies = []
        self.seed = 1
        self.mouse = (0, 0)
        self.hover = None
        self.buttons = []
        self.search_rect = pygame.Rect(0, 0, 0, 0)
        self.clear_query_rect = pygame.Rect(0, 0, 0, 0)
        self.search_focus = False
        self.note_editor = None
        self.toast = None
        self.toast_t = 0.0
        self.W, self.H = T.SCREEN_W, T.SCREEN_H
        self.grid_area = pygame.Rect(0, 0, 0, 0)

    def say(self, text, sec=2.0):
        self.toast = text
        self.toast_t = sec

    def update(self, dt):
        self.browser.update(dt)
        if self.toast_t > 0:
            self.toast_t -= dt
            if self.toast_t <= 0:
                self.toast = None

    def pick_hero(self, hero):
        if hero == self.hero or hero not in NAMES:
            return
        self.hero = hero
        self.browser.set_hero(hero)
        self.deck = lab_starter(hero)
        self.say(f"Герой: {NAMES[hero]} · колода заменена стартовой")

    def add(self, cid):
        if len(self.deck) >= LAB_MAX_DECK:
            self.say(f"В колоде уже {LAB_MAX_DECK} карт")
            return
        self.deck.append(cid)
        card = self.browser.card(cid)
        self.say(f"{card.name} ×{self.deck.count(cid)}")

    def remove(self, cid):
        if cid in self.deck:
            self.deck.remove(cid)
            self.say(f"Убрана: {self.browser.card(cid).name}")

    def set_starter(self):
        self.deck = lab_starter(self.hero)
        self.say("Колода заменена стартовой")

    def clear_deck(self):
        self.deck.clear()
        self.say("Колода очищена")

    def can_start(self):
        return bool(self.deck)

    def start(self):
        if not self.can_start():
            self.say("Колода пуста — добавь хотя бы одну карту")
            return
        self.game.start_lab_battle(self)

    def open_enemies(self):
        self.game.scene = LabEnemyScreen(self)

    def open_note(self, cid):
        if cid is not None:
            self.note_editor = NoteEditor(self.game.card_notes, self.browser.card(cid), self.hero)

    def enemy_label(self):
        if not self.enemies:
            return "Манекен"
        defs = lab_catalogue()["enemies"]
        names = [defs.get(eid, {}).get("name", eid) for eid in self.enemies]
        return names[0] if len(names) == 1 else f"{names[0]} +{len(names) - 1}"

    def handle(self, ev):
        if self.note_editor is not None:
            result = self.note_editor.handle(ev)
            if result == "save":
                if self.note_editor.text.strip():
                    self.note_editor.save()
                    self.say(f"Заметка сохранена · {self.note_editor.name}")
                else:
                    self.say("Пустая заметка не сохранена")
                self.note_editor = None
                self.browser.rebuild()
            elif result == "cancel":
                self.note_editor = None
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.browser.wheel(ev.y)
        elif ev.type == pygame.TEXTINPUT:
            if self.search_focus:
                self.browser.set_query(self.browser.query + ev.text)
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                if self.search_focus:
                    if self.browser.query:
                        self.browser.set_query("")
                    self.search_focus = False
                else:
                    self.game.leave_lab()
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.start()
            elif ev.key == pygame.K_BACKSPACE and self.search_focus:
                self.browser.set_query(self.browser.query[:-1])
            elif ev.key == pygame.K_n:
                cid = self.browser.hit(self.mouse)
                if cid is not None:
                    self.open_note(cid)
            elif pygame.K_1 <= ev.key <= pygame.K_4:
                hero = list(NAMES)[ev.key - pygame.K_1]
                self.pick_hero(hero)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            for r, action, payload in reversed(self.buttons):
                if r.collidepoint(ev.pos):
                    if action == "back":
                        self.game.leave_lab()
                    elif action == "hero":
                        self.pick_hero(payload)
                    elif action == "filter":
                        self.browser.set_filter(payload)
                    elif action == "search":
                        self.search_focus = True
                    elif action == "clear_query":
                        self.browser.set_query("")
                        self.search_focus = False
                    elif action == "starter":
                        self.set_starter()
                    elif action == "clear":
                        self.clear_deck()
                    elif action == "enemies":
                        self.open_enemies()
                    elif action == "start":
                        self.start()
                    elif action == "note":
                        self.open_note(payload)
                    return
            if self.search_rect.collidepoint(ev.pos):
                self.search_focus = True
                return
            cid = self.browser.hit(ev.pos)
            if cid is not None:
                if ev.button == 1:
                    self.add(cid)
                else:
                    self.remove(cid)
                return
            if not self.search_rect.collidepoint(ev.pos):
                self.search_focus = False

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        self.W, self.H = sw, sh
        self.buttons = []
        draw_backdrop(surf, "swamp", camp=True)
        mouse = self.mouse
        back = pygame.Rect(24, 18, 146, 38)
        button(surf, back, "Назад · Esc", back.collidepoint(mouse))
        self.buttons.append((back, "back", None))
        T.text(surf, "Полигон карт", (sw // 2, 14), 30, PAPER, True, center=True, shadow=True)
        T.text(surf, "Любые карты героя и нейтралы · в бою: C — карта в руку, N — заметка · заметки сохраняются",
               (sw // 2, 50), 14, GREEN, center=True, shadow=True)
        # Герои
        tab_w, gap = 168, 8
        x0 = (sw - (len(NAMES) * tab_w + (len(NAMES) - 1) * gap)) // 2
        for i, hid in enumerate(NAMES):
            r = pygame.Rect(x0 + i * (tab_w + gap), 76, tab_w, 36)
            _tab_button(surf, r, NAMES[hid], hid == self.hero, r.collidepoint(mouse), 16)
            self.buttons.append((r, "hero", hid))
        right_w = 352
        left = pygame.Rect(24, 124, sw - 24 - right_w - 12 - 24, sh - 124 - 18)
        right = pygame.Rect(sw - 24 - right_w, 124, right_w, sh - 124 - 18)
        self._draw_cards_panel(surf, left, mouse)
        self._draw_deck_panel(surf, right, mouse)
        if self.toast:
            tw = T.font(16, True).size(self.toast)[0] + 42
            r = pygame.Rect(sw // 2 - tw // 2, sh - 66, tw, 36)
            T.frame(surf, r, 246, accent=GOLD, fill=(34, 30, 20), corners=False, radius=6)
            T.text(surf, self.toast, r.center, 16, PAPER, True, center=True)
        if self.note_editor is not None:
            self.note_editor.draw(surf, sw, sh, mouse)

    def _draw_cards_panel(self, surf, rect, mouse):
        T.frame(surf, rect, 240, accent=(103, 105, 84), fill=(18, 26, 23), corners=False, radius=8)
        T.text(surf, f"Карты · {NAMES[self.hero]} и нейтралы", (rect.x + 16, rect.y + 10), 17, GOLD, True)
        # Фильтры и поиск
        filters = self.browser.filters()
        x = rect.x + 14
        y = rect.y + 40
        for key, label in filters:
            w = max(64, T.font(13, True).size(label)[0] + 20)
            r = pygame.Rect(x, y, w, 29)
            _tab_button(surf, r, label, self.browser.filter == key, r.collidepoint(mouse), 13)
            self.buttons.append((r, "filter", key))
            x += w + 6
        search_w = max(170, rect.right - x - 14)
        if search_w >= 170:
            self.search_rect = pygame.Rect(rect.right - 14 - search_w, y, search_w, 29)
            T.frame(surf, self.search_rect, 246, accent=(126, 145, 112) if self.search_focus else (82, 96, 82),
                    fill=(11, 18, 15), corners=False, radius=5)
            q = self.browser.query or "поиск по названию/тексту"
            T.text(surf, q, (self.search_rect.x + 9, y + 6), 13,
                   PAPER if self.browser.query else DIM)
            if self.browser.query:
                cr = pygame.Rect(self.search_rect.right - 24, y + 4, 21, 21)
                T.text(surf, "×", cr.center, 16, GOLD, True, center=True)
                self.clear_query_rect = cr
                self.buttons.append((cr, "clear_query", None))
        self.search_rect = getattr(self, "search_rect", pygame.Rect(0, 0, 0, 0))
        grid = pygame.Rect(rect.x + 12, rect.y + 78, rect.w - 24, rect.h - 90)
        self.grid_area = grid
        self.hover = self.browser.draw(surf, grid, mouse, counts=Counter(self.deck), show_notes=True)
        # Кнопка заметки к наведённой карте
        if self.hover is not None:
            nr = pygame.Rect(rect.right - 128, rect.y + 10, 114, 26)
            button(surf, nr, "Заметка · N", nr.collidepoint(mouse), size=13)
            self.buttons.append((nr, "note", self.hover))

    def _draw_deck_panel(self, surf, rect, mouse):
        T.frame(surf, rect, 240, accent=(103, 105, 84), fill=(18, 26, 23), corners=False, radius=8)
        T.text(surf, f"Колода · {len(self.deck)} / {LAB_MAX_DECK}", (rect.x + 16, rect.y + 12), 18, GOLD, True)
        b1 = pygame.Rect(rect.x + 14, rect.y + 42, 158, 30)
        b2 = pygame.Rect(rect.x + 180, rect.y + 42, rect.w - 194, 30)
        button(surf, b1, "Стартовая", b1.collidepoint(mouse), on=self.can_start(), size=14)
        button(surf, b2, "Очистить", b2.collidepoint(mouse), on=self.can_start(), size=14)
        self.buttons += [(b1, "starter", None), (b2, "clear", None)]
        counts = Counter(self.deck)
        items = sorted(counts.items(), key=lambda kv: (self.browser.kind(kv[0]),
                                                       self.browser.card(kv[0]).name.casefold()))
        list_top = rect.y + 82
        list_bottom = rect.bottom - 208
        if not items:
            T.text(surf, "Пусто — кликни по карте слева", (rect.centerx, list_top + 40), 15, DIM, center=True)
        else:
            line_h = 18
            rows = max(1, (list_bottom - list_top) // line_h)
            per_col = rows if len(items) > rows else len(items)
            cols = 2 if len(items) > rows else 1
            col_w = (rect.w - 28) // cols
            for i, (cid, n) in enumerate(items):
                col, row = divmod(i, per_col)
                x = rect.x + 14 + col * col_w
                y = list_top + row * line_h
                if col >= cols or y + line_h > list_bottom + 2:
                    if col == 0:
                        T.text(surf, f"… ещё {len(items) - per_col}", (x, y), 12, DIM)
                    break
                name = _short(self.browser.card(cid).name, 13, col_w - 32)
                T.text(surf, f"{name} ×{n}", (x, y + 1), 13, PAPER)
        # Подсказка/заметка наведённой карты
        info = pygame.Rect(rect.x + 14, rect.bottom - 196, rect.w - 28, 86)
        T.frame(surf, info, 226, accent=(76, 91, 78), fill=(13, 21, 18), corners=False, radius=6)
        if self.hover is not None:
            card = self.browser.card(self.hover)
            T.text(surf, _short(card.name, 15, info.w - 20), (info.x + 9, info.y + 6), 15, GOLD, True)
            note = self.game.card_notes.text(self.hover)
            if note:
                last = note.splitlines()[-1]
                for i, line in enumerate(wrap_text(surf, last, 12, info.w - 18)[:3]):
                    T.text(surf, line, (info.x + 9, info.y + 27 + i * 16), 12, (196, 207, 185))
            else:
                T.text(surf, "Заметок нет · N или «Заметка»", (info.x + 9, info.y + 28), 12, DIM)
                T.text(surf, "ЛКМ — добавить в колоду · ПКМ — убрать", (info.x + 9, info.y + 46), 12, DIM)
        else:
            T.text(surf, "Наведи карту слева, чтобы прочитать", (info.x + 9, info.y + 20), 13, DIM)
            T.text(surf, "ЛКМ — +1 в колоду · ПКМ — убрать копию", (info.x + 9, info.y + 42), 13, DIM)
        # Противник и старт
        enemy = pygame.Rect(rect.x + 14, rect.bottom - 100, rect.w - 28, 36)
        button(surf, enemy, f"Противник: {_short(self.enemy_label(), 16, enemy.w - 24)}",
               enemy.collidepoint(mouse), size=15)
        self.buttons.append((enemy, "enemies", None))
        start = pygame.Rect(rect.x + 14, rect.bottom - 56, rect.w - 28, 42)
        button(surf, start, "В бой · Enter", start.collidepoint(mouse), on=self.can_start(), size=18)
        self.buttons.append((start, "start", None))


class LabEnemyScreen:
    """Выбор противников Полигона: манекен или любые враги/элиты/боссы Рощи."""

    def __init__(self, parent):
        self.parent = parent
        self.game = parent.game
        self.data = lab_catalogue()
        self.edefs = self.data["enemies"]
        self.filter = "all"
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.max_scroll = 0
        self.mouse = (0, 0)
        self.rows = []
        self.filter_rects = []
        self.buttons = []
        self.toast = None
        self.toast_t = 0.0
        self.W, self.H = T.SCREEN_W, T.SCREEN_H

    def say(self, text, sec=1.8):
        self.toast = text
        self.toast_t = sec

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t -= dt
            if self.toast_t <= 0:
                self.toast = None
        self.scroll += (self.scroll_target - self.scroll) * min(1.0, dt * 18)

    def filters(self):
        return (("all", "Все"), ("normal", "Обычные"), ("elite", "Элиты"), ("boss", "Боссы"))

    def filtered(self):
        items = [(eid, d) for eid, d in self.edefs.items() if eid != LAB_DUMMY]
        if self.filter == "normal":
            items = [(e, d) for e, d in items if not d.get("elite") and not d.get("boss")]
        elif self.filter == "elite":
            items = [(e, d) for e, d in items if d.get("elite") and not d.get("boss")]
        elif self.filter == "boss":
            items = [(e, d) for e, d in items if d.get("boss")]
        return sorted(items, key=lambda kv: (bool(kv[1].get("boss")), bool(kv[1].get("elite")),
                                             str(kv[1].get("name", kv[0])).casefold()))

    def selected_dummy(self):
        return not self.parent.enemies

    def pick_dummy(self):
        self.parent.enemies = []
        self.say("Противник: Манекен (999 HP, не атакует)")

    def toggle(self, eid):
        enemies = self.parent.enemies
        if eid in enemies:
            enemies.remove(eid)
            self.say("Убран: " + self.edefs[eid].get("name", eid))
        else:
            if len(enemies) >= 6:
                self.say("Не больше 6 противников")
                return
            enemies.append(eid)
            self.say("Добавлен: " + self.edefs[eid].get("name", eid))

    def done(self):
        self.game.scene = self.parent

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll_target = max(0.0, min(self.scroll_target - ev.y * 80, float(self.max_scroll)))
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.done()
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.done()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            for r, key, _ in self.filter_rects:
                if r.collidepoint(ev.pos):
                    self.filter = key
                    self.scroll = self.scroll_target = 0.0
                    return
            for r, action in self.buttons:
                if r.collidepoint(ev.pos):
                    if action == "dummy":
                        self.pick_dummy()
                    elif action == "clear":
                        self.parent.enemies.clear()
                        self.say("Список противников очищен")
                    elif action == "done":
                        self.done()
                    return
            for r, eid in self.rows:
                if r.collidepoint(ev.pos):
                    self.toggle(eid)
                    return

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        self.W, self.H = sw, sh
        self.filter_rects, self.buttons, self.rows = [], [], []
        draw_backdrop(surf, "swamp", camp=True)
        back = pygame.Rect(24, 18, 160, 38)
        button(surf, back, "Назад · Esc", back.collidepoint(self.mouse))
        self.buttons.append((back, "done"))
        T.text(surf, "Противники Полигона", (sw // 2, 16), 30, PAPER, True, center=True, shadow=True)
        T.text(surf, "Манекен — для визуала и цифр; враг, элита или босс — для настоящего боя",
               (sw // 2, 54), 14, GREEN, center=True, shadow=True)
        # Манекен
        dummy = pygame.Rect(24, 90, sw - 48, 54)
        T.frame(surf, dummy, 240, accent=GOLD if self.selected_dummy() else (103, 105, 84),
                fill=(36, 44, 31) if self.selected_dummy() else (20, 29, 25), corners=False, radius=8)
        T.text(surf, "Манекен · 999 HP · не двигается и не атакует", (dummy.x + 18, dummy.y + 8), 17,
               GOLD if self.selected_dummy() else PAPER, True)
        T.text(surf, "Лучший выбор, чтобы спокойно проверить карту, визуал и связки", (dummy.x + 18, dummy.y + 31),
               12, GREEN if self.selected_dummy() else DIM)
        if self.selected_dummy():
            T.text(surf, "выбран", (dummy.right - 76, dummy.y + 18), 14, GOLD, True)
        self.buttons.append((dummy, "dummy"))
        # Фильтры
        x = 24
        for key, label in self.filters():
            r = pygame.Rect(x, 158, 132, 32)
            _tab_button(surf, r, label, self.filter == key, r.collidepoint(self.mouse), 14)
            self.filter_rects.append((r, key, label))
            x += 140
        # Выбранные
        chosen = self.parent.enemies
        T.text(surf, f"Выбрано: {len(chosen)} / 6", (sw - 24 - 180, 164), 15, GOLD, True)
        if chosen:
            txt = ", ".join(_short(self.edefs.get(eid, {}).get("name", eid), 14, 140) for eid in chosen)
            T.text(surf, _short(txt, 12, sw - 420), (24, sh - 62), 12, GREEN)
        # Список
        top, bottom = 202, sh - 86
        row_h, gap = 54, 4
        items = self.filtered()
        if not items:
            self.rows = []
            self.max_scroll = 0
            T.text(surf, "В этой вкладке пусто", (sw // 2, top + 60), 16, DIM, center=True)
        else:
            total = len(items) * (row_h + gap)
            self.max_scroll = max(0, total - (bottom - top))
            self.scroll_target = max(0.0, min(self.scroll_target, float(self.max_scroll)))
            self.scroll = max(0.0, min(self.scroll, float(self.max_scroll)))
            offset = int(round(self.scroll))
            counts = Counter(chosen)
            for i, (eid, d) in enumerate(items):
                y = top + i * (row_h + gap) - offset
                if y + row_h < top or y > bottom:
                    continue
                r = pygame.Rect(24, y, sw - 48, row_h)
                n = counts.get(eid, 0)
                T.frame(surf, r, 230, accent=GOLD if n else (90, 103, 86),
                        fill=(34, 42, 30) if n else (20, 29, 25), corners=False, radius=6)
                T.text(surf, _short(d.get("name", eid), 17, sw - 260), (r.x + 14, r.y + 7), 16,
                       GOLD if n else PAPER, True)
                tags = []
                if d.get("boss"):
                    tags.append("босс")
                if d.get("elite"):
                    tags.append("элита")
                if d.get("role_name"):
                    tags.append(d["role_name"])
                if d.get("tactic"):
                    tags.append(d["tactic"])
                line = f"HP {d.get('hp', '?')}" + (" · " + " · ".join(tags) if tags else "")
                T.text(surf, _short(line, 12, sw - 220), (r.x + 14, r.y + 30), 12,
                       GOLD if d.get("boss") else GREEN if d.get("elite") else DIM)
                if n:
                    _badge(surf, (r.right - 28, r.centery), f"×{n}" if n > 1 else "1", True)
                self.rows.append((r, eid))
            if self.max_scroll:
                T.scroll_track(surf, pygame.Rect(sw - 18, top, 5, bottom - top), self.scroll, self.max_scroll)
        clear = pygame.Rect(sw - 380, sh - 60, 150, 40)
        done = pygame.Rect(sw - 220, sh - 60, 196, 42)
        button(surf, clear, "Очистить", clear.collidepoint(self.mouse), on=bool(chosen), size=15)
        button(surf, done, "Готово · Enter", done.collidepoint(self.mouse), size=16)
        self.buttons += [(clear, "clear"), (done, "done")]
        if self.toast:
            tw = T.font(15, True).size(self.toast)[0] + 36
            r = pygame.Rect(sw // 2 - tw // 2, sh - 62, tw, 32)
            T.frame(surf, r, 246, accent=GOLD, fill=(34, 30, 20), corners=False, radius=6)
            T.text(surf, self.toast, r.center, 15, PAPER, True, center=True)


class LabFight(GroveFightScreen):
    """Бой Полигона: те же правила Рощи + выдача любой карты в руку и заметки."""

    note_overlay_self_drawn = True

    def __init__(self, game, battle):
        super().__init__(game, battle)
        self.browser = game.card_lab_browser()
        self.picker = None
        self.picker_hover = None
        self.picker_search = False
        self.note_editor = None
        self.note_from_picker = False
        self.lab_buttons = {}
        self.lab_pressed = None
        self.browser.hero = battle.journey.hero
        self.browser.rebuild()

    def ready(self):
        return super().ready()

    def journal_hint_visible(self):
        return False

    def draw_intro(self, surf):
        sk = self.skin
        surf.native.fill((8, 7, 6))
        k = min(1.0, self.intro_t / 0.4)
        col = tuple(int(c * k) for c in sk.p["title"])
        sk.text(surf, "Полигон карт", (self.W // 2, self.H // 2 - 34), 40, col, center=True, title=True)
        hero = NAMES.get(self.b.journey.hero, self.b.journey.hero)
        enemies = self.b.journey.lab_enemies
        names = []
        for eid in enemies:
            d = self.b.journey.data["enemies"]["enemies"].get(eid, {})
            names.append(d.get("name", eid))
        sk.text(surf, f"{hero} · {len(self.b.run.deck)} карт · {', '.join(names)}",
                (self.W // 2, self.H // 2 + 18), 17,
                tuple(int(c * k) for c in sk.p["dim"]), center=True)
        for i in range(3):
            a = 0.5 + 0.5 * math.sin(self.intro_t * 5 - i * 0.9)
            pygame.draw.circle(surf, tuple(int(c * a * k) for c in sk.p["accent"]),
                               (self.W // 2 - 16 + i * 16, self.H // 2 + 58), 3)

    def _can_leave(self):
        return (not self.busy and not self.drag and not self.sel and self.inspect is None
                and self.seal_inspect is None and self.help_open is False and self.relic_choice is None
                and self.picker is None and self.note_editor is None
                and not getattr(self, "pick", None) and not getattr(self, "prayer", None)
                and not getattr(self, "chain_pick", None) and not getattr(self, "shot_pick", None))

    def _hovered_hand_card(self):
        if self.mouse[1] < self.hand_area.y:
            return None
        uid = self.hv.hit(self.mouse)
        return next((c for c in self.b.hand if c.uid == uid), None)

    def open_note(self, card, *, from_picker=False):
        if card is None:
            return
        self.note_editor = NoteEditor(self.game.card_notes, card, self.b.journey.hero)
        self.note_from_picker = from_picker

    def finish_note(self, result):
        if result == "save" and self.note_editor is not None:
            if self.note_editor.text.strip():
                self.note_editor.save()
                self.toast = (f"Заметка сохранена · {self.note_editor.name}", 1.4)
            self.browser.rebuild()
        was_picker = self.note_from_picker
        self.note_editor = None
        self.note_from_picker = False
        if not was_picker:
            self.picker = None

    def open_picker(self):
        self.picker = self.browser
        self.picker_search = False
        self.note_from_picker = False

    def close_picker(self):
        self.picker = None
        self.picker_search = False

    def give_card(self, cid):
        b = self.b
        if len(b.hand) >= HAND_MAX:
            self.toast = ("Рука полна — разыграй карту или закончи ход", 1.6)
            return False
        card = b.run.attach_card(M.Card(cid, b.run.defs))
        card.manual = False
        card.heat_payment = b.mech == "heat" and not card.levels and (card.cost > 0 or bool(card.d.get("x_cost")))
        b.receive_card(card)
        b.fx("created", unit=b.hero, uid=card.uid)
        return True

    def _lab_button_at(self, pos):
        for key, rect in self.lab_buttons.items():
            if rect.collidepoint(pos):
                return key
        return None

    def _handle_picker(self, ev):
        br = self.picker
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            br.wheel(ev.y)
        elif ev.type == pygame.TEXTINPUT:
            if self.picker_search:
                br.set_query(br.query + ev.text)
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                if self.picker_search and br.query:
                    br.set_query("")
                else:
                    self.close_picker()
            elif ev.key == pygame.K_BACKSPACE and self.picker_search:
                br.set_query(br.query[:-1])
            elif ev.key == pygame.K_c:
                self.close_picker()
            elif ev.key == pygame.K_n:
                cid = br.hit(self.mouse)
                if cid is not None:
                    self.open_note(br.card(cid), from_picker=True)
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.picker_hover is not None:
                if self.give_card(self.picker_hover):
                    self.close_picker()
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            for r, action, payload in reversed(getattr(self, "picker_buttons", [])):
                if r.collidepoint(ev.pos):
                    if action == "close":
                        self.close_picker()
                    elif action == "filter":
                        br.set_filter(payload)
                    elif action == "search":
                        self.picker_search = True
                    elif action == "clear_query":
                        br.set_query("")
                        self.picker_search = False
                    elif action == "note" and payload is not None:
                        self.open_note(br.card(payload), from_picker=True)
                    elif action == "note_hover" and self.picker_hover is not None:
                        self.open_note(br.card(self.picker_hover), from_picker=True)
                    return
            if getattr(self, "picker_search_rect", pygame.Rect(0, 0, 0, 0)).collidepoint(ev.pos):
                self.picker_search = True
                return
            cid = br.hit(ev.pos)
            if cid is not None:
                if ev.button == 1:
                    if self.give_card(cid):
                        self.close_picker()
                elif ev.button == 3:
                    self.open_note(br.card(cid), from_picker=True)
                return
            self.picker_search = False

    def handle(self, ev):
        if not self.ready():
            return super().handle(ev)
        if self.note_editor is not None:
            result = self.note_editor.handle(ev)
            if result in ("save", "cancel"):
                self.finish_note(result)
            return
        if self.picker is not None:
            self._handle_picker(ev)
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE and self._can_leave():
                self.game.leave_lab_battle()
                return
            if ev.key == pygame.K_c and not self.busy and self.inspect is None:
                self.open_picker()
                return
            if ev.key == pygame.K_n and not self.busy:
                if self.inspect is not None:
                    self.open_note(self.inspect.card)
                    return
                card = self._hovered_hand_card()
                if card is not None:
                    self.open_note(card)
                else:
                    self.open_picker()
                return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            action = self._lab_button_at(ev.pos)
            if action == "leave":
                self.lab_pressed = action
                return
            if action == "cards":
                self.open_picker()
                return
            if action == "note":
                card = self._hovered_hand_card()
                if card is not None:
                    self.open_note(card)
                else:
                    self.open_picker()
                return
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            if self.lab_pressed == "leave" and self._lab_button_at(ev.pos) == "leave":
                self.lab_pressed = None
                self.game.leave_lab_battle()
                return
            self.lab_pressed = None
        super().handle(ev)

    def draw(self, surf):
        GroveFightScreen.draw(self, surf)
        if not self.ready():
            return
        self._draw_lab_bar(surf)
        if self.picker is not None:
            self._draw_picker(surf)
        if self.note_editor is not None:
            self.note_editor.draw(surf, self.W, self.H, self.mouse)

    def _draw_lab_bar(self, surf):
        if self.ui_hidden or self.help_open:
            self.lab_buttons = {}
            return
        W = self.W
        leave = pygame.Rect(16, 12, 172, 36)
        cards = pygame.Rect(W // 2 - 192, 12, 180, 36)
        note = pygame.Rect(W // 2 - 4, 12, 196, 36)
        busy = self.busy or self.note_editor is not None
        button(surf, leave, "В полигон · Esc", leave.collidepoint(self.mouse) and not busy, size=14)
        button(surf, cards, "Карты в руку · C", cards.collidepoint(self.mouse) and not busy,
               on=not busy, size=14)
        button(surf, note, "Заметки · N", note.collidepoint(self.mouse) and not busy, on=not busy, size=14)
        self.lab_buttons = {"leave": leave, "cards": cards, "note": note}

    def _draw_picker(self, surf):
        br = self.picker
        W, H = self.W, self.H
        cover = pygame.Surface((W, H), pygame.SRCALPHA)
        cover.fill((4, 9, 7, 178))
        surf.blit(cover, (0, 0))
        panel = pygame.Rect(52, 40, W - 104, H - 80)
        T.frame(surf, panel, 248, accent=GOLD, fill=(17, 26, 22), corners=False, radius=10)
        T.text(surf, "Карты в руку", (panel.x + 22, panel.y + 12), 23, GOLD, True)
        T.text(surf, f"{NAMES.get(br.hero, br.hero)} · ЛКМ — положить в руку · ПКМ или N — заметка · Esc — закрыть",
               (panel.x + 190, panel.y + 19), 13, GREEN)
        close = pygame.Rect(panel.right - 128, panel.y + 10, 112, 30)
        note_btn = pygame.Rect(close.x - 146, panel.y + 10, 136, 30)
        button(surf, note_btn, "Заметка · N", note_btn.collidepoint(self.mouse),
               on=self.picker_hover is not None, size=13)
        button(surf, close, "Закрыть · Esc", close.collidepoint(self.mouse), size=13)
        self.picker_buttons = [(close, "close", None), (note_btn, "note_hover", None)]
        y = panel.y + 48
        x = panel.x + 16
        for key, label in br.filters():
            w = max(62, T.font(13, True).size(label)[0] + 20)
            r = pygame.Rect(x, y, w, 28)
            _tab_button(surf, r, label, br.filter == key, r.collidepoint(self.mouse), 13)
            self.picker_buttons.append((r, "filter", key))
            x += w + 6
        search_w = max(180, panel.right - x - 16)
        self.picker_search_rect = pygame.Rect(panel.right - 16 - search_w, y, search_w, 28)
        T.frame(surf, self.picker_search_rect, 246, accent=(126, 145, 112) if self.picker_search else (82, 96, 82),
                fill=(10, 17, 14), corners=False, radius=5)
        q = br.query or "поиск карты"
        T.text(surf, q, (self.picker_search_rect.x + 9, y + 5), 13, PAPER if br.query else DIM)
        if br.query:
            cr = pygame.Rect(self.picker_search_rect.right - 24, y + 3, 22, 22)
            T.text(surf, "×", cr.center, 16, GOLD, True, center=True)
            self.picker_buttons.append((cr, "clear_query", None))
            self.picker_search_rect = self.picker_search_rect
        grid = pygame.Rect(panel.x + 14, panel.y + 86, panel.w - 28, panel.h - 150)
        self.picker_hover = br.draw(surf, grid, self.mouse, show_notes=True)
        if self.picker_hover is not None:
            card = br.card(self.picker_hover)
            # заметка наведённой карты внизу
            foot = pygame.Rect(panel.x + 14, panel.bottom - 56, panel.w - 28, 42)
            T.frame(surf, foot, 232, accent=(76, 91, 78), fill=(12, 20, 17), corners=False, radius=5)
            note = self.game.card_notes.text(self.picker_hover)
            line = f"{card.name}: " + (note.splitlines()[-1] if note else "заметок нет")
            T.text(surf, _short(line, 14, foot.w - 20), (foot.x + 10, foot.y + 11), 14,
                   GOLD if note else DIM)
            br.big_preview(surf, self.mouse, self.picker_hover, panel)
        else:
            T.text(surf, "Наведи карту · ПКМ или N — записать замечание", (panel.centerx, panel.bottom - 36), 14, DIM,
                   center=True)

