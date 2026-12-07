"""Полигон «Спуска»: тестовый бой с выбором героя, колоды и противников.

Экран не зависит от забега: его можно открыть с выбора героя, из `descent.py --sandbox`
или клавишей T. После боя возвращает в полигон, а не в награды.
"""
import random
from collections import Counter

import pygame

from ui import theme as T

from . import cardface as CF
from . import boss_rules
from . import model as M
from .sandbox_seals import SandboxSealScreen
from .ui import backdrop, button, wide_layout

CARD_W = 128
CARD_GAP = 10
GRID_TOP = 132
GRID_BOTTOM = 88
MAX_DECK = 40
MAX_ENEMIES = 6
COPY_LIMIT = 3
DECK_TARGET = 22
DEFAULT_ENEMIES = ("old_tooth", "mosquito_swarm", "mosquito_swarm")
HERO_PREFIX = {"merc": "m_", "hunter": "h_", "pyro": "p_", "priest": "sc_", "elf": "e_"}
HERO_ORDER = {"merc": 0, "hunter": 1, "pyro": 2, "priest": 3, "elf": 4, "neutral": 5, "basic": 6, "other": 7}


def short(s, n):
    s = str(s)
    return s if len(s) <= n else s[:max(1, n - 1)].rstrip() + "…"


def card_owner(card):
    d = card.d
    if d.get("category") == "neutral":
        return "neutral"
    if d.get("category") == "basic":
        return "basic"
    for hid, prefix in HERO_PREFIX.items():
        if card.cid.startswith(prefix):
            return hid
    return d.get("owner") or "other"


def badge(surf, center, n, col=T.SELECT):
    pygame.draw.circle(surf, (24, 20, 16), center, 11)
    pygame.draw.circle(surf, col, center, 11, 1)
    T.text(surf, str(n), center, 13, col, True, center=True)


def filter_button(surf, r, label, mouse, active=False):
    """Кнопка-фильтр с явным выбранным состоянием (в отличие от обычной кнопки)."""
    hot = r.collidepoint(mouse)
    if active:
        T.frame(surf, r, 246, accent=T.SELECT, fill=(60, 44, 26))
    else:
        T.frame(surf, r, 234, accent=T.SELECT if hot else T.PANEL_EDGE,
                fill=(34, 27, 20) if hot else (24, 20, 16))
    T.text(surf, label, r.center, 16, T.SELECT if active else T.TEXT if hot else T.TEXT_DIM,
           active, center=True)


class SandboxScreen:
    """Главный экран полигона: герой, пассивка, колода и противники."""

    def __init__(self, game):
        self.game = game
        self.back = None
        self.data = game.data
        self.heroes = self.data["heroes"]["heroes"]
        self.order = self.data["heroes"]["order"]
        self.hero_id = self.order[0]
        self.variant = self._first_variant()
        self.deck_presets = []
        self.deck_preset = None
        self.deck = []
        self.seal_cards = {}                              # Card по cid: печати для отладочного экрана
        self.boss_presets = self._boss_presets()
        self.boss_preset = self.boss_presets[0] if self.boss_presets else None
        self.map_id = self.boss_preset["map"] if self.boss_preset else None
        self.fight_name = self.boss_preset["name"] if self.boss_preset else None
        self.env = dict(self.boss_preset.get("env") or {}) if self.boss_preset else {}
        self.enemies = list(self.boss_preset["enemies"]) if self.boss_preset else \
            [e for e in DEFAULT_ENEMIES if e in self.data["enemies"]["enemies"]]
        self.seed = getattr(game, "seed", None) or 1
        self.mouse = (0, 0)
        self.buttons = []
        self.toast = None
        self.toast_t = 0.0
        self.W = T.SCREEN_W
        self._build_deck_presets()

    def _starter(self):
        return [cid for cid in self.heroes[self.hero_id].get("starter", [])
                if cid in self.data["cards"]["cards"]]

    def _first_variant(self):
        return next(iter(self.heroes[self.hero_id].get("passives") or {}), None)

    def _build_deck_presets(self):
        defs = self.data["cards"]["cards"]
        starter = self._starter()
        used = set(starter)
        names = {defs[cid].get("name", cid) for cid in starter}
        prefix = HERO_PREFIX.get(self.hero_id, "")
        extra = []
        for cid, d in defs.items():
            if not cid.startswith(prefix) or cid in used:
                continue
            if d.get("token") or d.get("status") or d.get("battle_only") or cid in M.BALLISTA_COMMANDS:
                continue
            if d.get("name", cid) in names:
                continue
            extra.append(cid)
        extra.sort(key=lambda cid: (defs[cid].get("rarity", 0), defs[cid].get("cost", 0), defs[cid].get("name", "")))
        advanced = starter + extra[:max(0, DECK_TARGET - len(starter))]
        self.deck_presets = [
            {"id": "start", "name": "Старт", "deck": starter, "about": "стартовая колода героя"},
            {"id": "campaign", "name": "Поход", "deck": advanced, "about": "старт + классовые карты"},
        ]
        self.deck_preset = self.deck_presets[0]["id"]
        self.deck = list(self.deck_presets[0]["deck"])

    def _boss_presets(self):
        edefs = self.data["enemies"]["enemies"]
        out = []
        for ci, ch in enumerate(self.data["enemies"].get("chapters") or []):
            for fi, fl in enumerate(ch["floors"]):
                for p in fl["pools"].get("boss", []):
                    enemies = list(p.get("enemies") or [])
                    if not enemies:
                        continue
                    boss = next((e for e in enemies if edefs.get(e, {}).get("boss")), enemies[0])
                    maps = p.get("maps") or []
                    out.append({"id": f"{ci}_{fi}", "name": p["name"], "map": maps[0] if maps else None,
                                "enemies": enemies, "boss": boss, "chapter": ch["name"], "floor": fl["name"],
                                "rule": boss_rules.RULES.get(boss, {}).get("name", ""),
                                "env": dict(p.get("env") or {})})
        return out

    def select_deck(self, pid):
        preset = next((p for p in self.deck_presets if p["id"] == pid), None)
        if preset is None:
            return
        self.deck_preset = pid
        self.deck = list(preset["deck"])
        self.say(f"Колода: {preset['name']}")

    def select_boss(self, preset):
        self.boss_preset = preset
        self.enemies = list(preset["enemies"])
        self.map_id = preset["map"]
        self.fight_name = preset["name"]
        self.env = dict(preset.get("env") or {})
        self.say(f"Босс: {preset['name']}")

    def say(self, text, sec=2.0):
        self.toast = text
        self.toast_t = sec

    def pick_hero(self, hid):
        if hid == self.hero_id:
            return
        self.hero_id = hid
        self.variant = self._first_variant()
        self.seal_cards.clear()
        self._build_deck_presets()
        self.say(f"Колода: {self.heroes[hid]['name']} · {self.deck_presets[0]['name']}")

    def reset(self):
        self.variant = self._first_variant()
        self.seal_cards.clear()
        self._build_deck_presets()
        if self.boss_presets:
            self.select_boss(self.boss_presets[0])
        self.say("Полигон сброшен")

    def can_start(self):
        return bool(self.deck) and bool(self.enemies)

    def start(self):
        if not self.can_start():
            self.say("Нужны хотя бы одна карта и один противник")
            return
        self.game.start_sandbox_battle(self)

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t -= dt
            if self.toast_t <= 0:
                self.toast = None

    def leave(self):
        if self.back is not None:
            self.game.scene = self.back
        else:
            self.game.new_run()

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for rect, action, payload in reversed(self.buttons):
                if not rect.collidepoint(ev.pos):
                    continue
                if action == "hero":
                    self.pick_hero(payload)
                elif action == "variant":
                    self.variant = payload
                elif action == "deck_preset":
                    self.select_deck(payload)
                elif action == "boss":
                    self.select_boss(payload)
                elif action == "deck":
                    self.game.scene = SandboxDeckScreen(self)
                elif action == "seals":
                    self.game.scene = SandboxSealScreen(self)
                elif action == "custom_enemies":
                    self.game.scene = SandboxEnemyScreen(self)
                elif action == "reset":
                    self.reset()
                elif action == "seed":
                    self.seed = random.randrange(1, 1_000_000)
                    self.say(f"Seed: {self.seed}")
                elif action == "start":
                    self.start()
                elif action == "back":
                    self.leave()
                return
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.leave()
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.start()
            elif ev.key == pygame.K_r:
                self.reset()
            elif ev.key == pygame.K_t:
                self.seed = random.randrange(1, 1_000_000)
                self.say(f"Seed: {self.seed}")

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        self.W = sw
        self.buttons = []
        backdrop(surf, 205, full=True)
        T.text(surf, "Тестовый бой", (sw // 2, 26), 30, T.AMBER, True, center=True)
        T.text(surf, "Все карты и печати открыты · выбери бой и жми «В бой»",
               (sw // 2, 60), 14, T.TEXT_DIM, center=True)

        self._draw_heroes(surf, sw)
        self._draw_variants(surf, sw)
        top, bottom = 202, sh - 116
        left_w = int(sw * 0.58)
        left = pygame.Rect(30, top, left_w, bottom - top)
        right = pygame.Rect(left.right + 16, top, sw - left.right - 46, bottom - top)
        self._draw_deck_panel(surf, left)
        self._draw_enemy_panel(surf, right)
        self._draw_bottom(surf, sw, sh)
        if self.toast:
            tw = T.font(17, True).size(self.toast)[0] + 44
            r = pygame.Rect(sw // 2 - tw // 2, sh - 106, tw, 38)
            T.frame(surf, r, 244, accent=T.AMBER, fill=(38, 30, 20))
            T.text(surf, self.toast, r.center, 17, T.TEXT, True, center=True)

    def _draw_heroes(self, surf, sw):
        n = len(self.order)
        gap = 10
        w = min(220, (sw - 60 - (n - 1) * gap) // n)
        x0 = (sw - (n * w + (n - 1) * gap)) // 2
        for i, hid in enumerate(self.order):
            r = pygame.Rect(x0 + i * (w + gap), 88, w, 52)
            h = self.heroes[hid]
            filter_button(surf, r, h["name"], self.mouse, active=hid == self.hero_id)
            self.buttons.append((r, "hero", hid))

    def _draw_variants(self, surf, sw):
        h = self.heroes[self.hero_id]
        passives = h.get("passives") or {}
        if not passives:
            T.text(surf, "У героя нет пассивки на выбор", (sw // 2, 160), 14, T.TEXT_DIM, center=True)
            return
        gap = 8
        w = 160
        x0 = (sw - (len(passives) * w + (len(passives) - 1) * gap)) // 2
        for i, (pid, p) in enumerate(passives.items()):
            r = pygame.Rect(x0 + i * (w + gap), 152, w, 34)
            filter_button(surf, r, p["name"], self.mouse, active=self.variant == pid)
            self.buttons.append((r, "variant", pid))

    def _draw_deck_panel(self, surf, r):
        T.frame(surf, r, 236, accent=T.PANEL_EDGE, fill=(24, 20, 16))
        preset = next((p for p in self.deck_presets if p["id"] == self.deck_preset), None)
        title = f"Колода · {preset['name']}" if preset else f"Колода · своя ({len(self.deck)})"
        T.text(surf, title, (r.x + 18, r.y + 12), 20, T.TEXT, True)
        sub = f"{preset['about']} · {len(self.deck)} карт" if preset else "Своя колода — можно менять вручную"
        T.text(surf, sub, (r.x + 18, r.y + 38), 12, T.TEXT_DIM)
        if self.deck_presets:
            n = len(self.deck_presets[:2])
            gap = 8
            pw = (r.w - 36 - (n - 1) * gap) // max(1, n)
            for i, p in enumerate(self.deck_presets[:2]):
                br = pygame.Rect(r.x + 18 + i * (pw + gap), r.y + 58, pw, 32)
                filter_button(surf, br, p["name"], self.mouse, active=self.deck_preset == p["id"])
                self.buttons.append((br, "deck_preset", p["id"]))
        counts = Counter(self.deck)
        defs = self.data["cards"]["cards"]
        items = sorted(counts.items(), key=lambda kv: (HERO_ORDER.get(card_owner(M.Card(kv[0], defs)), 9),
                                                       defs.get(kv[0], {}).get("name", kv[0])))
        if not items:
            T.text(surf, "Пусто — добавь карты", (r.centerx, r.y + 120), 15, T.TEXT_DIM, center=True)
        else:
            line_h = 19
            rows = max(1, (r.h - 196) // line_h)
            per_col = rows if len(items) > rows else len(items)
            cols = 2 if len(items) > rows else 1
            col_w = (r.w - 36) // cols
            for i, (cid, n) in enumerate(items):
                col, row = divmod(i, per_col)
                if col >= cols:
                    T.text(surf, f"… ещё {len(items) - cols * per_col}", (r.x + 18, r.y + 100 + per_col * line_h),
                           12, T.TEXT_DIM)
                    break
                name = short(defs.get(cid, {}).get("name", cid), max(12, col_w // 8))
                x = r.x + 18 + col * col_w
                y = r.y + 100 + row * line_h
                T.text(surf, f"{name} ×{n}", (x, y), 14, T.TEXT)
        br = pygame.Rect(r.x + 18, r.bottom - 48, 230, 34)
        button(surf, br, "Изменить вручную", self.mouse)
        self.buttons.append((br, "deck", None))
        seals = pygame.Rect(br.right + 10, br.y, 120, 34)
        button(surf, seals, "Печати", self.mouse)
        self.buttons.append((seals, "seals", None))

    def _draw_enemy_panel(self, surf, r):
        T.frame(surf, r, 236, accent=T.PANEL_EDGE, fill=(24, 20, 16))
        custom = self.boss_preset is None
        title = f"Свои противники · {len(self.enemies)}" if custom else "Босс"
        T.text(surf, title, (r.x + 18, r.y + 12), 20, T.TEXT, True)
        T.text(surf, "Готовые бои: страж, свита и арена уже собраны" if not custom else
               "Выбраны вручную; нажми на босса, чтобы вернуть готовый бой",
               (r.x + 18, r.y + 38), 12, T.TEXT_DIM)
        if not self.boss_presets:
            T.text(surf, "Нет готовых боссов", (r.centerx, r.y + 120), 15, T.TEXT_DIM, center=True)
        else:
            y = r.y + 58
            for p in self.boss_presets:
                rr = pygame.Rect(r.x + 14, y, r.w - 28, 56)
                selected = self.boss_preset is not None and self.boss_preset["id"] == p["id"]
                T.frame(surf, rr, 228, accent=T.SELECT if selected else T.PANEL_EDGE,
                        fill=(38, 30, 20) if selected else (22, 18, 14))
                T.text(surf, short(p["name"], 34), (rr.x + 12, rr.y + 6), 16,
                       T.TEXT if selected else T.TEXT_DIM, True)
                T.text(surf, f"{p['chapter']} · {p['floor']} · {len(p['enemies'])} врага",
                       (rr.x + 12, rr.y + 26), 11, T.TEXT_DIM)
                if p["rule"]:
                    T.text(surf, short(p["rule"], 30), (rr.x + 12, rr.y + 40), 11, T.AMBER, True)
                self.buttons.append((rr, "boss", p))
                y += 60
                if y > r.bottom - 70:
                    break
        br = pygame.Rect(r.x + 18, r.bottom - 48, r.w - 36, 34)
        label = "Свои противники…" if not custom else f"Изменить своих ({len(self.enemies)})"
        button(surf, br, label, self.mouse)
        self.buttons.append((br, "custom_enemies", None))

    def _draw_bottom(self, surf, sw, sh):
        back = pygame.Rect(30, sh - 58, 150, 42)
        seed = pygame.Rect(196, sh - 58, 210, 42)
        start = pygame.Rect(sw - 250, sh - 58, 220, 46)
        button(surf, back, "Назад (Esc)", self.mouse)
        button(surf, seed, f"Seed: {self.seed} (T)", self.mouse)
        button(surf, start, "В бой", self.mouse, on=self.can_start(), primary=True)
        self.buttons += [(back, "back", None), (seed, "seed", None), (start, "start", None)]


class SandboxDeckScreen:
    """Редактор колоды: все карты сеткой, ЛКМ добавляет копию, ПКМ убирает."""

    def __init__(self, parent):
        self.parent = parent
        self.game = parent.game
        self.data = parent.data
        self.hero_id = parent.hero_id
        self.hero = parent.heroes[self.hero_id]
        self.deck = parent.deck
        self.defs = self.data["cards"]["cards"]
        self.cards = [M.Card(cid, self.defs) for cid in self.defs]
        self.filter = "picked"
        self.changed = False
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.max_scroll = 0
        self.card_rects = []
        self.filter_rects = []
        self.buttons = []
        self.mouse = (0, 0)
        self.toast = None
        self.toast_t = 0.0
        self.W = T.SCREEN_W

    def say(self, text, sec=2.0):
        self.toast = text
        self.toast_t = sec

    def filters(self):
        return [("all", "Все"), ("picked", "Выбранные")] + \
               [(hid, self.data["heroes"]["heroes"][hid]["name"]) for hid in self.data["heroes"]["order"]] + \
               [("neutral", "Нейтральные"), ("basic", "Базовые")]

    def filtered(self):
        if self.filter == "picked":
            picked = set(self.deck)
            cards = [c for c in self.cards if c.cid in picked]
        else:
            cards = self.cards if self.filter == "all" else [c for c in self.cards if card_owner(c) == self.filter]
        return sorted(cards, key=lambda c: (HERO_ORDER.get(card_owner(c), 9), -int(c.rarity), c.name))

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t -= dt
            if self.toast_t <= 0:
                self.toast = None
        if abs(self.scroll_target - self.scroll) < 0.35:
            self.scroll = self.scroll_target
        else:
            self.scroll += (self.scroll_target - self.scroll) * min(1.0, dt * 18)

    def add(self, cid):
        d = self.defs.get(cid) or {}
        if len(self.deck) >= MAX_DECK:
            self.say(f"В колоде уже {MAX_DECK} карт")
            return
        limit = 1 if (d.get("deck_unique") or d.get("unique")) else COPY_LIMIT
        if self.deck.count(cid) >= limit:
            self.say(f"«{d.get('name', cid)}» — не больше {limit}")
            return
        self.deck.append(cid)
        self.changed = True
        self.parent.deck_preset = None

    def remove(self, cid):
        if cid in self.deck:
            self.deck.remove(cid)
            self.changed = True
            self.parent.deck_preset = None

    def card_at(self, pos):
        return next((c for r, c in self.card_rects if r.collidepoint(pos)), None)

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll_target -= ev.y * 90
            self.scroll_target = max(0.0, min(self.scroll_target, float(self.max_scroll)))
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            for r, key, _ in self.filter_rects:
                if r.collidepoint(ev.pos):
                    self.filter = key
                    self.scroll = self.scroll_target = 0.0
                    return
            for r, action in self.buttons:
                if r.collidepoint(ev.pos):
                    if action == "done":
                        self.parent.deck = self.deck
                        self.game.scene = self.parent
                    elif action == "starter":
                        self.deck[:] = self.parent._starter()
                        self.parent.deck_preset = self.parent.deck_presets[0]["id"]
                        self.changed = False
                        self.say("Колода заменена стартовой")
                    return
            card = self.card_at(ev.pos)
            if card is not None:
                if ev.button == 1:
                    self.add(card.cid)
                else:
                    self.remove(card.cid)
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.parent.deck = self.deck
            self.game.scene = self.parent

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        self.W = sw
        backdrop(surf, 208, full=True)
        T.text(surf, f"Колода: {self.hero['name']}", (sw // 2, 24), 28, T.AMBER, True, center=True)
        T.text(surf, "ЛКМ +1 копия · ПКМ −1 · до 3 копий; уникальные — одна", (sw // 2, 56), 13, T.TEXT_DIM,
               center=True)
        self._draw_filters(surf, sw)
        self._grid(surf)
        self._draw_bottom(surf, sw, sh)
        if self.toast:
            tw = T.font(17, True).size(self.toast)[0] + 44
            r = pygame.Rect(sw // 2 - tw // 2, sh - 104, tw, 36)
            T.frame(surf, r, 244, accent=T.AMBER, fill=(38, 30, 20))
            T.text(surf, self.toast, r.center, 17, T.TEXT, True, center=True)

    def _draw_filters(self, surf, sw):
        items = self.filters()
        gap = 6
        w = min(124, (sw - 60 - (len(items) - 1) * gap) // len(items))
        x0 = (sw - (len(items) * w + (len(items) - 1) * gap)) // 2
        self.filter_rects = []
        for i, (key, label) in enumerate(items):
            r = pygame.Rect(x0 + i * (w + gap), 78, w, 32)
            filter_button(surf, r, label, self.mouse, active=self.filter == key)
            self.filter_rects.append((r, key, label))

    def _grid(self, surf):
        cards = self.filtered()
        if not cards:
            self.card_rects = []
            self.max_scroll = 0
            T.text(surf, "Пусто — открой «Все» или другую вкладку", (self.W // 2, GRID_TOP + 60),
                   16, T.TEXT_DIM, center=True)
            return
        ch = round(CARD_W * CF.FH / CF.FW)
        cols = max(3, (self.W - 48) // (CARD_W + CARD_GAP))
        rows = (len(cards) + cols - 1) // cols
        pitch = ch + CARD_GAP
        view_h = T.SCREEN_H - GRID_TOP - GRID_BOTTOM
        self.max_scroll = max(0, rows * pitch - view_h)
        self.scroll_target = max(0.0, min(self.scroll_target, float(self.max_scroll)))
        self.scroll = max(0.0, min(self.scroll, float(self.max_scroll)))
        x0 = (self.W - (cols * CARD_W + (cols - 1) * CARD_GAP)) // 2
        offset = int(self.scroll)
        first_row = max(0, offset // pitch)
        last_row = min(rows, (offset + view_h) // pitch + 1)
        counts = Counter(self.deck)
        self.card_rects = []
        clip = pygame.Rect(0, GRID_TOP, self.W, T.SCREEN_H - GRID_TOP - GRID_BOTTOM)
        surf.set_clip(clip)
        for row in range(first_row, last_row):
            for col in range(cols):
                i = row * cols + col
                if i >= len(cards):
                    break
                card = cards[i]
                r = pygame.Rect(x0 + col * (CARD_W + CARD_GAP), GRID_TOP + row * pitch - offset, CARD_W, ch)
                if r.bottom < GRID_TOP or r.top > clip.bottom:
                    continue
                surf.blit(self._thumb(card), r.topleft)
                n = counts.get(card.cid, 0)
                if n:
                    pygame.draw.rect(surf, T.SELECT, r, 2, border_radius=6)
                    badge(surf, (r.right - 14, r.top + 14), n)
                self.card_rects.append((r, card))
        surf.set_clip(None)
        hover = next((c for r, c in self.card_rects if r.collidepoint(self.mouse)), None)
        if hover is not None:
            big = pygame.Rect(0, 0, 300, round(300 * CF.FH / CF.FW))
            big.center = self.mouse
            big.clamp_ip(pygame.Rect(8, 8, self.W - 16, T.SCREEN_H - 16))
            CF.blit_card(surf, big, hover, hot=True)

    def _thumb(self, card):
        h = round(CARD_W * CF.FH / CF.FW)
        key = ("sandbox", card.cid, card.lvl, CARD_W, h)
        img = self.game.atlas_thumbs.get(key)
        if img is not None:
            self.game.atlas_thumbs.move_to_end(key)
            return img
        img = CF.face(card, width=CARD_W)
        if img.get_size() != (CARD_W, h):
            img = pygame.transform.smoothscale(img, (CARD_W, h))
        self.game.atlas_thumbs[key] = img
        if len(self.game.atlas_thumbs) > 160:
            self.game.atlas_thumbs.popitem(last=False)
        return img

    def _draw_bottom(self, surf, sw, sh):
        T.text(surf, f"В колоде {len(self.deck)} / {MAX_DECK}", (30, sh - 50), 16, T.TEXT)
        starter = pygame.Rect(sw - 500, sh - 60, 200, 46)
        done = pygame.Rect(sw - 280, sh - 60, 240, 46)
        button(surf, starter, "Стартовая колода", self.mouse)
        button(surf, done, "Готово (Enter)", self.mouse, primary=True)
        self.buttons = [(starter, "starter"), (done, "done")]


class SandboxEnemyScreen:
    """Редактор противников: список всех врагов, ЛКМ добавляет, ПКМ убирает."""

    def __init__(self, parent):
        self.parent = parent
        self.game = parent.game
        self.data = parent.data
        self.enemies = parent.enemies
        self.edefs = self.data["enemies"]["enemies"]
        self.filter = "picked"
        self.changed = False
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.max_scroll = 0
        self.rows = []
        self.filter_rects = []
        self.buttons = []
        self.mouse = (0, 0)
        self.toast = None
        self.toast_t = 0.0
        self.W = T.SCREEN_W

    def say(self, text, sec=2.0):
        self.toast = text
        self.toast_t = sec

    def filters(self):
        return [("all", "Все"), ("picked", "Выбранные"), ("normal", "Обычные"),
                ("elite", "Элиты"), ("boss", "Боссы")]

    def filtered(self):
        if self.filter == "picked":
            return [(eid, self.edefs[eid]) for eid in dict.fromkeys(self.enemies) if eid in self.edefs]
        items = sorted(self.edefs.items(), key=lambda kv: (bool(kv[1].get("boss")), bool(kv[1].get("elite")),
                                                           kv[1].get("name", kv[0])))
        if self.filter == "normal":
            items = [x for x in items if not x[1].get("elite") and not x[1].get("boss")]
        elif self.filter == "elite":
            items = [x for x in items if x[1].get("elite") and not x[1].get("boss")]
        elif self.filter == "boss":
            items = [x for x in items if x[1].get("boss")]
        return items

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t -= dt
            if self.toast_t <= 0:
                self.toast = None
        if abs(self.scroll_target - self.scroll) < 0.35:
            self.scroll = self.scroll_target
        else:
            self.scroll += (self.scroll_target - self.scroll) * min(1.0, dt * 18)

    def add(self, eid):
        if len(self.enemies) >= MAX_ENEMIES:
            self.say(f"Не больше {MAX_ENEMIES} противников")
            return
        if self.enemies.count(eid) >= COPY_LIMIT:
            self.say(f"«{self.edefs[eid].get('name', eid)}» — не больше {COPY_LIMIT}")
            return
        self.enemies.append(eid)
        self.changed = True
        self.parent.boss_preset = None
        self.parent.map_id = None
        self.parent.fight_name = None

    def remove(self, eid):
        if eid in self.enemies:
            self.enemies.remove(eid)
            self.changed = True
            self.parent.boss_preset = None
            self.parent.map_id = None
            self.parent.fight_name = None

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll_target -= ev.y * 80
            self.scroll_target = max(0.0, min(self.scroll_target, float(self.max_scroll)))
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            for r, key, _ in self.filter_rects:
                if r.collidepoint(ev.pos):
                    self.filter = key
                    self.scroll = self.scroll_target = 0.0
                    return
            for r, action in self.buttons:
                if r.collidepoint(ev.pos):
                    if action == "done":
                        self.parent.enemies = self.enemies
                        self.game.scene = self.parent
                    elif action == "clear":
                        self.enemies.clear()
                        self.changed = True
                        self.parent.boss_preset = None
                        self.parent.map_id = None
                        self.parent.fight_name = None
                        self.say("Список противников очищен")
                    return
            for r, eid in self.rows:
                if r.collidepoint(ev.pos):
                    if ev.button == 1:
                        self.add(eid)
                    else:
                        self.remove(eid)
                    return
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.parent.enemies = self.enemies
            self.game.scene = self.parent

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        self.W = sw
        backdrop(surf, 208, full=True)
        T.text(surf, "Противники", (sw // 2, 24), 28, T.AMBER, True, center=True)
        T.text(surf, "ЛКМ +1 · ПКМ −1 · до 6 врагов; элиты и боссы идут со своими правилами",
               (sw // 2, 56), 13, T.TEXT_DIM, center=True)
        self._draw_filters(surf, sw)
        self._draw_list(surf, sh)
        self._draw_bottom(surf, sw, sh)
        if self.toast:
            tw = T.font(17, True).size(self.toast)[0] + 44
            r = pygame.Rect(sw // 2 - tw // 2, sh - 104, tw, 36)
            T.frame(surf, r, 244, accent=T.AMBER, fill=(38, 30, 20))
            T.text(surf, self.toast, r.center, 17, T.TEXT, True, center=True)

    def _draw_filters(self, surf, sw):
        items = self.filters()
        gap = 8
        w = 150
        x0 = (sw - (len(items) * w + (len(items) - 1) * gap)) // 2
        self.filter_rects = []
        for i, (key, label) in enumerate(items):
            r = pygame.Rect(x0 + i * (w + gap), 78, w, 32)
            filter_button(surf, r, label, self.mouse, active=self.filter == key)
            self.filter_rects.append((r, key, label))

    def _draw_list(self, surf, sh):
        top, bottom = 128, sh - 88
        row_h, gap = 56, 4
        items = self.filtered()
        if not items:
            self.rows = []
            self.max_scroll = 0
            T.text(surf, "Пусто — открой «Все» или другую вкладку", (self.W // 2, top + 60),
                   16, T.TEXT_DIM, center=True)
            return
        total = len(items) * (row_h + gap)
        self.max_scroll = max(0, total - (bottom - top))
        self.scroll_target = max(0.0, min(self.scroll_target, float(self.max_scroll)))
        self.scroll = max(0.0, min(self.scroll, float(self.max_scroll)))
        x = 30
        w = self.W - 60
        offset = int(self.scroll)
        counts = Counter(self.enemies)
        self.rows = []
        for i, (eid, d) in enumerate(items):
            y = top + i * (row_h + gap) - offset
            if y + row_h < top or y > bottom:
                continue
            r = pygame.Rect(x, y, w, row_h)
            n = counts.get(eid, 0)
            T.frame(surf, r, 228, accent=T.SELECT if n else T.PANEL_EDGE,
                    fill=(34, 27, 20) if n else (22, 18, 14))
            T.text(surf, short(d.get("name", eid), 42), (r.x + 16, r.y + 7), 16, T.TEXT, True)
            tags = []
            if d.get("boss"):
                tags.append("босс")
            if d.get("elite"):
                tags.append("элита")
            if d.get("seal_name"):
                tags.append(d["seal_name"])
            if eid in boss_rules.RULES:
                tags.append(boss_rules.RULES[eid]["name"])
            line = f"HP {d.get('hp', '?')}" + (" · " + " · ".join(tags) if tags else "")
            T.text(surf, line, (r.x + 16, r.y + 28), 12, T.AMBER if d.get("seal_name") else T.TEXT_DIM)
            about = short(d.get("about", ""), max(20, (r.w - 240) // 7))
            if about:
                T.text(surf, about, (r.x + 16, r.y + 43), 11, T.TEXT_DIM)
            if n:
                badge(surf, (r.right - 28, r.centery), n)
            self.rows.append((r, eid))

    def _draw_bottom(self, surf, sw, sh):
        T.text(surf, f"Выбрано {len(self.enemies)} / {MAX_ENEMIES}", (30, sh - 50), 16, T.TEXT)
        clear = pygame.Rect(sw - 500, sh - 60, 180, 46)
        done = pygame.Rect(sw - 300, sh - 60, 260, 46)
        button(surf, clear, "Очистить", self.mouse)
        button(surf, done, "Готово (Enter)", self.mouse, primary=True)
        self.buttons = [(clear, "clear"), (done, "done")]


def build_battle(game, setup):
    """Собрать забег и бой из выбора полигона. Возвращает (run, fight, ошибка)."""
    data = game.data
    defs = data["cards"]["cards"]
    edefs = data["enemies"]["enemies"]
    deck = [cid for cid in setup.deck if cid in defs]
    if not deck:
        return None, None, "Колода пуста — добавь карты."
    enemies = [eid for eid in setup.enemies if eid in edefs][:MAX_ENEMIES]
    if not enemies:
        return None, None, "Выбери хотя бы одного противника."
    heroes = data["heroes"]["heroes"]
    hero = setup.hero_id if setup.hero_id in heroes else next(iter(heroes))
    run = M.Run(data=data, seed=setup.seed, hero=hero, variant=setup.variant, starter=deck,
                all_unlocked=True)
    run.hp = run.max_hp
    for card in run.deck:                                # отладочные печати полигона едут в бой
        src = (getattr(setup, "seal_cards", None) or {}).get(card.cid)
        if src is not None and src.seal:
            card.seal = src.seal
            card._d = None
    maps = [e["id"] for e in game.gd.encounters if e.get("map")]
    map_id = getattr(setup, "map_id", None)
    if map_id not in maps:
        map_id = "slime_court" if "slime_court" in maps else (maps[0] if maps else None)
    if map_id is None:
        return None, None, "Нет карты для тестового боя."
    fight = {"name": getattr(setup, "fight_name", None) or "Тестовый бой", "map": map_id,
             "enemies": enemies,
             "elite": any(edefs[e].get("elite") for e in enemies),
             "boss": any(edefs[e].get("boss") for e in enemies)}
    if getattr(setup, "env", None):
        fight["env"] = dict(setup.env)
    return run, fight, None
