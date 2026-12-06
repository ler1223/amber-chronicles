"""Экраны «Спуска»: бой (поле нынешней игры + живая рука карт), награда, прозрение, карта этажа, торговец,
колода, итог.

Управление в бою: тянуть карту на цель (ЛКМ — основное за энергию, ПКМ — простое бесплатно; от карты тянется
стрелка) или кликнуть карту и затем цель. ПКМ/Esc — отмена. Space или кнопка — конец хода. 1–9 — карта,
Shift+1–9 — её простое действие.
"""
import math
import os
import random
from collections import Counter
from time import perf_counter

import pygame

from sim.combat import ENEMY
from sim.grid import cheb
from ui import audio, settings, widgets
from ui.stop_scene import Scenery, chest_image, has_layers, shop_layers, shop_offers_left
from ui import projection as P
from ui import theme as T
from ui.battle_view import FR, BattleView, Fx, fit
from ui.elf_stars import Constellation
from ui.field_life import FieldLife
from ui.vfx_textures import make_textures

from . import blister_art as BA
from . import cardface as CF
from . import elf_ui as ELF
from . import hero_menu_art as HM
from . import hero_resources as HR
from . import map_style
from . import milestones as MS
from . import gfx as G
from . import model as M
from . import skin as SK
from .battle import BallistaShot
from .party import HERO_NAMES, PartyRun
from .elf_flight import FaeFlight
from .hints import Hints, Plain
from .idols import MEANING_ICON, SPEC, IdolCast
from .terrain import Ground
from .relic_choice import RelicChoice
from .hand import HandView, Sprite as HandSprite


CW, CH = CF.DW, CF.DH
PREP_BUDGET = .006


def wide_layout(surf):
    """Логическая ширина сцены под окно: на 21:9 используем поля, а не оставляем их чёрными."""
    if not G.is_canvas(surf):
        return T.SCREEN_W, T.SCREEN_H
    nw, nh = surf.native.get_size()
    w = max(T.SCREEN_W, round(T.SCREEN_H * nw / max(1, nh)))
    surf.set_layout(w, T.SCREEN_H)
    return w, T.SCREEN_H
HOLD_T = 0.35                    # удержание карты без движения — подробный вид
TYPE_COL = {"attack": (190, 80, 60), "skill": (70, 120, 190), "power": (150, 90, 200)}
INTENT_COL = {"melee": (255, 110, 90), "zone": (255, 80, 60), "shot": (255, 170, 80), "block": (130, 170, 255),
              "aim": (255, 220, 110), "heal": (130, 230, 140), "roar": (220, 140, 255), "charge": (255, 90, 60),
              "pull": (120, 200, 255), "guard": (130, 170, 255), "rally": (255, 150, 90), "veil": (190, 190, 220),
              "curse": (200, 150, 255), "hex": (200, 150, 255), "drown": (120, 160, 255), "summon": (200, 230, 140)}


def wrap(s, size, w):
    return T.wrap(s, size, w)


def draw_card(surf, r, card, mouse=None, main_ok=True, alt_ok=True, hot=False, chosen=None):
    """Карта в прямоугольник r: лицо из deck/cardface.py (основное сверху, простое снизу вверх ногами)."""
    CF.blit_card(surf, r, card, main_ok, alt_ok, hot)


_dims = {}
_EYE_CACHE = {}


def dim(surf, alpha):
    """Затемнить весь экран (в родном разрешении — одной готовой поверхностью)."""
    tgt = surf.native if G.is_canvas(surf) else surf
    key = tgt.get_size()                                  # одна тёмная поверхность — меняется только прозрачность
    d = _dims.get(key)
    if d is None:
        d = pygame.Surface(tgt.get_size())
        d.fill((8, 6, 4))
        _dims.clear()
        _dims[key] = d
    d.set_alpha(alpha)
    tgt.blit(d, (0, 0))


def shift_held():
    return bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)


def title_text(surf, s, pos, size, color):
    """Заголовок в выбранном шрифте и в родном разрешении."""
    if G.is_canvas(surf):
        img = CF.title_font(max(6, round(size * surf.S))).render(s, True, color)
        x, y = surf.pt(pos)
        surf.native.blit(img, (round(x), round(y)))
    else:
        surf.blit(CF.title_font(size).render(s, True, color), pos)


def full_card_text(card, lit=()):
    """Полное описание карты без обрезки: основное, свойства и простое применение."""
    from . import model as M
    d = card.d
    preview = card.preview or {}
    main = M.phrase(d["main"], d.get("exhaust"), lit, preview=preview.get("main"), tags=card.tags)
    extra = M.card_extras(d, lit, card.tags)
    alt = ""
    if CF.has_alt(card):
        alt = "*Простое*: " + M.phrase(d["alt"], preview=preview.get("alt"))
    exhaust = M.exhaust_limit(M.card_rules(d))
    rule = f"*Изгнание {exhaust}*." if exhaust and exhaust > 1 else ""
    parts = []
    for p in (main, extra, rule, alt):
        p = p.strip()
        if p and p != "—":
            parts.append(p if p.endswith((".", "!", "?", "…", ":")) else p + ".")
    return "\n".join(parts)


class Inspector:
    """Подробный вид карты в духе CZN: крупная карта (наклон за мышью) и справа — стопка тёмных плашек ключевых
    слов, простого применения, роста и дара. Два режима: удержание (ЛКМ без движения — пока держишь) и чтение
    (Shift закрепляет: мышь свободна, наведение на выделенное слово на карте — подсказка, плашка подсвечена)."""

    CW = 360                                  # ширина крупной карты (логические единицы)
    PW = 310                                  # ширина плашек

    def __init__(self, card, anchor_x=None, state=None, pinned=False):
        self.card = card
        self.anchor_x = anchor_x
        self.state = state or (True, True, False, None, frozenset())   # main_ok, alt_ok, hot, heat, lit
        self.pinned = pinned
        self.mouse = None                     # мышь в режиме чтения (фон её не видит)
        self.rects = []                       # [(rect, название плашки)]
        self.card_rect = pygame.Rect(0, 0, 0, 0)
        self.made_rects = []                  # [(rect, карта)] — карты, которые эта создаёт (слева)
        self.stack = []                       # путь просмотра: прежние карты (назад — ПКМ / Backspace)
        self.back_rect = None
        self.W = T.SCREEN_W

    PV = 210                                  # ширина карточки «Создаёт» слева

    def made(self):
        """Карты, которые создаёт открытая карта (как в CZN — видны слева, можно открыть)."""
        from . import model as M
        out = []
        for cid in M.created_ids(self.card.d):
            d = M.card_def(cid)
            if d is not None:
                out.append(M.Card(cid, {cid: d}))
        return out

    def open_card(self, card):
        """Перейти к созданной карте (прежняя — в путь, назад — ПКМ или Backspace)."""
        self.stack.append((self.card, self.state, self.anchor_x))
        self.card = card
        self.state = (True, True, False, None, frozenset())
        self.anchor_x = None

    def wheel(self, dy):
        """Колесо в режиме чтения: уровень (цена в жаре) открытой карты Пиромантки."""
        return CF.wheel_level(self.card, dy)

    def back(self):
        if not self.stack:
            return False
        self.card, self.state, self.anchor_x = self.stack.pop()
        return True

    def click(self, pos, button=1):
        """Клик в режиме чтения: по созданной карте — открыть её; ПКМ или «назад» — вернуться. True — обработан."""
        if button == 3:
            return self.back()
        if self.back_rect is not None and self.back_rect.collidepoint(pos):
            return self.back()
        lv = CF.level_at(self.card, self.card_rect, pos)
        if lv is not None:                                          # кружок уровня — сменить цену
            CF.set_level(self.card, lv)
            return True
        for r, c in self.made_rects:
            if r.collidepoint(pos):
                self.open_card(c)
                return True
        return False

    def panels(self):
        from . import model as M
        c = self.card
        d = c.d
        out = [(name, expl, CF.GOLD) for name, expl in M.keywords(c)]
        cat = {"basic": "Базовая", "neutral": "Нейтральная", "hero": "Классовая",
               "token": "Служебная"}.get(c.category, c.category)
        out.insert(0, ("Редкость", " · ".join(dict.fromkeys((c.rarity_name, cat))),
                       M.CARD_RARITY_COLOR.get(c.rarity, M.CARD_RARITY_COLOR[1])))
        from . import cardart
        if cardart.available() and cardart.text_clipped(c, *self.state):
            out.insert(1, ("Полное описание", full_card_text(c, self.state[4]), (236, 228, 212)))
        if c.spirit_rank_name:
            out.append((f"Слияние · ранг {c.spirit_rank_name}", M.TAG_INFO["Слияние"], CF.GOLD))
        retained = M.retain_phrase(d)
        if retained:
            out.append(("При сохранении", retained, (150, 230, 160)))
        if CF.has_alt(c):
            out.append(("Простое — бесплатно", M.phrase(d["alt"]) + " Не считается сыгранной картой.",
                        (150, 230, 160)))
        g = c.growth_next()
        if g:
            opts = ", ".join(label for label, _ in c.options())
            if c.insight_ready():
                state = "Прозрение готово — выберите ветку после боя."
            else:
                state = (f"Шанс {M.INSIGHT_CHANCE * 100:.1f}% за основное применение; "
                         f"гарантия через {max(0, M.INSIGHT_PITY - c.insight_misses)} применений.")
            out.append(("Рост карты", state + (f" Варианты: {opts}." if opts else ""), (255, 214, 120)))
        if c.divine:
            gd = c.divine
            out.append((f"Дар: {gd['name']}", f"{gd['title'].capitalize()}. {gd['about']}",
                        tuple(gd.get("color", (200, 180, 255)))))
        return out

    def panel_h(self, text):
        th = CF.title_font(20).get_height()
        return 12 + th + 4 + CF.rich(CF._MEASURE, text, pygame.Rect(0, 0, self.PW - 30, 10), 15, (0, 0, 0),
                                     left=True) + 12

    def columns(self):
        """Плашки по колонкам: [[(название, текст, цвет)], ...] — сколько влезает по высоте."""
        cols, cur, y = [], [], 28
        for p in self.panels():
            h = self.panel_h(p[1]) + 8
            if cur and y + h > T.SCREEN_H - 28:
                cols.append(cur)
                cur, y = [], 28
            cur.append(p)
            y += h
        if cur:
            cols.append(cur)
        return cols

    def layout(self, ncols=1, left=0):
        w = self.CW
        h = round(w * CF.FH / CF.FW)
        cx = self.anchor_x if self.anchor_x is not None else self.W // 2 - self.PW // 2 * ncols + left // 2
        cx = max(w // 2 + 16 + left, min(self.W - w // 2 - (self.PW + 10) * ncols - 22, cx))
        r = pygame.Rect(0, 0, w, h)
        r.midtop = (cx, 28)
        return r

    def contains(self, pos):
        return self.card_rect.collidepoint(pos) or any(r.collidepoint(pos) for r, _ in self.rects) or \
            any(r.collidepoint(pos) for r, _ in self.made_rects) or \
            (self.back_rect is not None and self.back_rect.collidepoint(pos))

    def _panel(self, surf, x, y, title, text, col, hot=False):
        """Плашка: тёмный сланец, цветная полоска слева, заголовок капителями, текст PT Serif."""
        w = self.PW
        th = CF.title_font(20).get_height()
        body_h = CF.rich(CF._MEASURE, text, pygame.Rect(0, 0, w - 30, 10), 15, (0, 0, 0), left=True)
        h = 12 + th + 4 + body_h + 12
        r = pygame.Rect(x, y, w, h)
        pygame.draw.rect(surf, (14, 13, 18), r, border_radius=6)
        pygame.draw.rect(surf, T.mix(col, (0, 0, 0), 0.25) if hot else (92, 80, 64), r, 2 if hot else 1,
                         border_radius=6)
        pygame.draw.rect(surf, col, (r.x, r.y + 6, 4, r.h - 12))
        title_text(surf, title, (r.x + 16, r.y + 8), 20, col)
        CF.rich(surf, text, pygame.Rect(r.x + 16, r.y + 12 + th, w - 30, body_h), 15, (226, 220, 208), left=True)
        return r

    def word_at(self, mouse):
        """Выделенное слово карты под мышью: (экранный rect, слово, стиль) или None."""
        from . import cardart
        if not cardart.available() or not self.card_rect.collidepoint(mouse):
            return None
        r = self.card_rect
        k = r.w / CF.FW
        for b, word, st in cardart.word_boxes(self.card, *self.state):
            sr = pygame.Rect(round(r.x + b.x * k), round(r.y + b.y * k), max(1, round(b.w * k)),
                             max(1, round(b.h * k)))
            if sr.inflate(4, 4).collidepoint(mouse):
                return sr, word, st
        return None

    def draw(self, surf, mouse):
        from . import model as M
        self.W = wide_layout(surf)[0] if G.is_canvas(surf) else T.SCREEN_W
        dim(surf, 150)
        cols = self.columns()
        made = self.made()
        r = self.layout(len(cols), left=(self.PV + 24) if made else 0)
        self.card_rect = r
        tilt = None                                                     # крупный вид — ровный (поворот — в руке)
        main_ok, alt_ok, hot, heat, lit = self.state
        sh = pygame.Rect(r.x + 10, r.y + 14, r.w, r.h)                  # тень под картой
        pygame.draw.rect(surf, (0, 0, 0), sh, border_radius=18)
        pygame.draw.rect(surf, (10, 8, 6), r, border_radius=14)        # непрозрачная подложка: фон не просвечивает
        CF.blit_card(surf, r, self.card, main_ok, alt_ok, False, heat=heat, lit=lit, tilt=tilt)
        hover = self.word_at(mouse) if self.pinned else None
        info = M.lookup(hover[1], hover[2]) if hover else None
        # плашки — справа (или слева, если справа нет места)
        self.rects = []
        for i, column in enumerate(cols):                               # колонки плашек — справа от карты
            x = r.right + 18 + i * (self.PW + 10)
            y = r.y
            for title, text, col in column:
                pr = self._panel(surf, x, y, title, text, col, hot=bool(info and info[0] == title))
                self.rects.append((pr, title))
                y = pr.bottom + 8
        if hover is not None:                                           # слово под мышью
            hr = hover[0]
            pygame.draw.line(surf, (255, 240, 180), (hr.x, hr.bottom), (hr.right, hr.bottom), 2)
            if info:
                tx = min(mouse[0] + 18, self.W - self.PW - 8)
                ty = min(mouse[1] + 20, T.SCREEN_H - 120)
                self._panel(surf, tx, ty, info[0], info[1], (255, 240, 180), hot=True)
        self.draw_made(surf, made, r, mouse)
        self.draw_tags(surf, r)
        if self.stack:                                                  # открыта созданная карта — путь назад
            prev = self.stack[-1][0]
            label = f"← Назад: {prev.name}"
            bw = max(160, T.font(15, True).size(label)[0] + 30)
            self.back_rect = pygame.Rect(r.centerx - bw // 2, r.bottom + 30, bw, 34)
            hot = self.back_rect.collidepoint(mouse)
            pygame.draw.rect(surf, (40, 32, 24) if not hot else (70, 54, 34), self.back_rect, border_radius=8)
            pygame.draw.rect(surf, (230, 200, 140) if hot else (140, 118, 90), self.back_rect, 2, border_radius=8)
            T.text(surf, label, self.back_rect.center, 15, (250, 236, 210), True, center=True)
        else:
            self.back_rect = None
        hint = ("наведите на выделенное слово — описание · клик по карте слева — открыть" +
                (" · ПКМ или Backspace — назад" if self.stack else "") +
                " · Shift — все теги · Esc или клик мимо — закрыть"
                if self.pinned and made else
                "наведите на выделенное слово — описание · ПКМ или Backspace — назад"
                " · Shift — все теги · Esc — закрыть"
                if self.stack else
                "наведите на выделенное слово — описание · Shift — все теги · Esc или клик мимо — закрыть"
                if self.pinned else
                "отпустите — закрыть · Shift — закрепить, читать слова и теги")
        if self.card.levels:
            hint = "колесо или клик по кружку — уровень (цена в жаре) · " + hint
        T.text(surf, hint, (16, T.SCREEN_H - 26), 13, (210, 200, 180), shadow=True)

    def draw_tags(self, surf, r):
        """Shift в просмотре: слева — все теги карты, включая скрытые за «+N»."""
        if not shift_held():
            return
        from . import model as M
        tags = list(dict.fromkeys(self.card.tags)) or ["Нет тегов"]
        x = 10
        limit = min((mr.left for mr, _ in self.made_rects), default=r.x - 26)
        w = max(120, min(210, limit - x - 12))
        line_h = 21
        box = pygame.Rect(x, r.y, w, min(42 + line_h * len(tags), T.SCREEN_H - r.y - 22))
        pygame.draw.rect(surf, (12, 11, 15), box, border_radius=7)
        pygame.draw.rect(surf, (92, 80, 64), box, 1, border_radius=7)
        title_text(surf, "ВСЕ ТЕГИ", (x + 12, r.y + 8), 18, (255, 216, 140))
        for i, tag in enumerate(tags):
            y = r.y + 36 + i * line_h
            if y + line_h > box.bottom:
                break
            rule = tag != "Нет тегов" and M.tag_id(tag) in M.RULE_TAGS
            T.text(surf, f"• {tag}", (x + 12, y), 15, (255, 170, 120) if rule else (150, 205, 255))

    def draw_made(self, surf, made, r, mouse):
        """Слева от карты — карты, которые она создаёт: подпись «Создаёт», клик — открыть."""
        self.made_rects = []
        if not made:
            return
        gap = 24
        y = r.y + 42
        available = T.SCREEN_H - y - 24 - gap * (len(made) - 1)
        h = min(round(self.PV * CF.FH / CF.FW), available // len(made))
        w = round(h * CF.FW / CF.FH)
        x = r.x - 24 - (self.PV + w) // 2
        title_text(surf, "Создаёт", (x + 4, y - 32), 18, (150, 220, 255))
        for c in made:
            cr = pygame.Rect(x, y, w, h)
            hot = cr.collidepoint(mouse)
            sh = cr.move(6, 8)
            pygame.draw.rect(surf, (0, 0, 0), sh, border_radius=12)
            CF.blit_card(surf, cr.inflate(16, 22) if hot else cr, c, True, True, hot)
            if hot:
                pygame.draw.rect(surf, (150, 220, 255), cr.inflate(22, 28), 3, border_radius=14)
            self.made_rects.append((cr, c))
            y = cr.bottom + gap


def reading_event(screen, ev, card_under):
    """Shift над картой — закрепить чтение (Inspector); пока Shift зажат, слева видны все теги.
    Закрыть — Esc или клик мимо. True — событие съедено."""
    r = getattr(screen, "reading", None)
    if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
        if r is not None:
            r.pinned = True
            r.mouse = screen.mouse
        else:
            c = card_under()
            if c is not None:
                screen.reading = Inspector(c, pinned=True)
                screen.reading.mouse = screen.mouse
        return True
    if r is None:
        return False
    if ev.type == pygame.MOUSEWHEEL:
        r.wheel(ev.y)
    elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_BACKSPACE:
        r.back()
    elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
        screen.reading = None
    elif ev.type == pygame.MOUSEBUTTONDOWN and r.click(ev.pos, ev.button):
        pass
    elif ev.type == pygame.MOUSEBUTTONDOWN and not r.contains(ev.pos):
        screen.reading = None
    elif ev.type == pygame.MOUSEMOTION:
        r.mouse = ev.pos                                 # фон (карты позади) мышь не видит
    return True


def card_detail(surf, card, heat=None, mouse=None):
    """Режим чтения карты (как по Shift) — для экранов вне боя и тестов."""
    Inspector(card, state=(True, True, False, heat, frozenset()), pinned=True).draw(
        surf, mouse or (wide_layout(surf)[0] // 2, T.SCREEN_H // 2))


def _changes(a, b):
    """Что меняет прозрение: стороны карты, текст которых стал другим — [(сторона, новый текст)]."""
    from . import model as M
    out = []
    la, lb = a.levels, b.levels
    if lb:
        for i, L in enumerate(lb):
            old = M.phrase(la[i]["main"]) if i < len(la) else ""
            new = M.phrase(L["main"])
            if new != old or (i < len(la) and la[i]["heat"] != L["heat"]):
                out.append((f"жар {L['heat']}", new))
    elif M.phrase(a.d["main"], a.d.get("exhaust")) != M.phrase(b.d["main"], b.d.get("exhaust")):
        out.append(("основное", M.phrase(b.d["main"], b.d.get("exhaust"))))
    if not lb and a.d.get("cost") != b.d.get("cost"):
        out.append(("цена", f"{{{b.d.get('cost')}}} энерг."))
    if M.phrase(a.d["alt"]) != M.phrase(b.d["alt"]):
        out.append(("простое", M.phrase(b.d["alt"])))
    if M.card_extras(a.d) != M.card_extras(b.d):
        out.append(("свойство", M.card_extras(b.d)))
    return out


def model_res():
    """Качество моделек «Спуска»: 32, 64 или 128 (настройка sprite_res; 16 там — как 32)."""
    from ui import settings
    bits = settings.SETTINGS.get("sprite_res", 32)
    return 128 if bits >= 128 else 64 if bits >= 64 else 32


def sk_wrap(sk, text, size, width):
    """Перенос строк по ширине шрифта скина (тем же, каким текст будет нарисован)."""
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if cur and sk.size(t, size)[0] > width:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


_ITEM_IMG = {}
_ITEM_SCALED = {}


def item_icon(surf, r, center, size, alpha=255):
    """Свой значок предмета (assets/ui/items/<id>.png, лист DC7) — чётко, в родном разрешении. False — его нет."""
    iid = r.get("id")
    if iid not in _ITEM_IMG:
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "ui", "items",
                         f"{iid}.png")
        try:
            _ITEM_IMG[iid] = pygame.image.load(p).convert_alpha() if os.path.exists(p) else None
        except pygame.error:
            _ITEM_IMG[iid] = None
    img = _ITEM_IMG[iid]
    if img is None:
        return False
    if hasattr(surf, "blit_hd"):
        surf.blit_hd(img, center, 0.0, size / img.get_width(), alpha=alpha)
    else:
        key = (iid, size, alpha // 8 * 8)
        sm = _ITEM_SCALED.get(key)
        if sm is None:
            sm = pygame.transform.smoothscale(img, (size, size))
            sm.set_alpha(key[2])
            if len(_ITEM_SCALED) > 128:
                _ITEM_SCALED.clear()
            _ITEM_SCALED[key] = sm
        surf.blit(sm, (center[0] - size // 2, center[1] - size // 2))
    return True


def draw_item_icon(surf, item, center, size):
    if item_icon(surf, item, center, size):
        return
    img = CF.art(item.get("icon", ""), size)
    if img is not None:
        surf.blit(img, img.get_rect(center=center))
    else:
        T.text(surf, item["name"][:1], center, size // 2, T.AMBER, True, center=True)


class Bag:
    """Сумка предметов (deck/items.py): полоска значков — рамка по редкости, счётчик, подсказка; окно со всеми
    предметами — I или клик по значкам (в бою, на карте этажа, у торговца)."""

    def __init__(self):
        self.open = False
        self.rects = []
        self.first_row = 0

    def event(self, ev):
        """True — событие съедено сумкой."""
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_i:
                self.open = not self.open
                return True
            if self.open and ev.key == pygame.K_ESCAPE:
                self.open = False
                return True
        elif self.open and ev.type == pygame.MOUSEWHEEL:
            self.first_row = max(0, self.first_row - ev.y)
            return True
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            if self.open:
                self.open = False
                return True
            if ev.button == 1 and any(r.collidepoint(ev.pos) for r, _ in self.rects):
                self.open = True
                return True
        return self.open and ev.type in (pygame.MOUSEBUTTONUP, pygame.MOUSEWHEEL)

    @staticmethod
    def counter(run, r, battle):
        from .items import counter_of
        return counter_of(run, r, battle)

    def bar(self, surf, run, pos, mouse, battle=None, right=False):
        """Значки предметов в ряд от pos (right — ряд кончается в pos); под мышью — подсказка."""
        from .items import RARITY_COLOR, RARITY_NAME
        sk = SK.use(getattr(run, "hero_id", "merc"))
        items = list(getattr(run, "relics", []))
        per_row = 14
        x0, y = pos
        if right:
            x0 -= 34 * min(per_row, max(1, len(items)))
        self.rects = []
        if battle is not None and items:
            tray = pygame.Rect(x0 - 4, y - 4, 34 * min(len(items), per_row) + 4,
                               34 * ((len(items) + per_row - 1) // per_row) + 4)
            T.frame(surf, tray, 235, corners=False)
        tip = None
        for i, r in enumerate(items):
            x = x0 + 34 * (i % per_row)
            yy = y + 34 * (i // per_row)
            rect = pygame.Rect(x, yy, 30, 30)
            col = RARITY_COLOR.get(r.get("rarity"), (210, 170, 100))
            spent = r.get("mods", {}).get("revive") and getattr(run, "relic_state", {}).get("revived")
            sk.badge(surf, rect.center, 13, "", tuple(int(c * 0.55) for c in col) if spent else col)
            img = None if item_icon(surf, r, rect.center, 26, 90 if spent else 255) else CF.art(r.get("icon", ""), 22)
            if img is not None:
                if spent:
                    img = img.copy()
                    img.set_alpha(90)
                surf.blit(img, (x + 4, yy + 4))
            elif not _ITEM_IMG.get(r.get("id")):
                sk.text(surf, r["name"][0], rect.center, 15, sk.p["title"], center=True, title=True)
            n = self.counter(run, r, battle)
            if n:
                sk.text(surf, str(n), (rect.right - 1, rect.bottom - 7), 12, (255, 240, 200), center=True, title=True)
            self.rects.append((rect, r))
            if rect.collidepoint(mouse) and not self.open:
                tip = (r, rect)
        if tip:
            r, rect = tip
            n = self.counter(run, r, battle)
            from .items import about
            lines = sk_wrap(sk, about(r, run), 13, 290)
            extra = f"Счёт: {n or 0} из {r['count']}" if r.get("count") else ""
            box = T.tooltip_box(rect, (320, 52 + 18 * len(lines) + (18 if extra else 0)),
                                pygame.Rect(10, 70, surf.get_width() - 20, T.SCREEN_H - 80))
            sk.panel(surf, box, 246, cut=8)
            sk.text(surf, r["name"], (box.x + 14, box.y + 8), 15, RARITY_COLOR.get(r.get("rarity"), sk.p["title"]),
                    title=True)
            sk.text(surf, RARITY_NAME.get(r.get("rarity"), "") + " · I — сумка", (box.x + 14, box.y + 28), 11,
                    sk.p["dim"], outline=False)
            for i, ln in enumerate(lines):
                sk.text(surf, ln, (box.x + 14, box.y + 46 + i * 18), 13, sk.p["text"], outline=False)
            if extra:
                sk.text(surf, extra, (box.x + 14, box.y + 46 + len(lines) * 18), 12, (255, 220, 150), outline=False)

    def draw(self, surf, run, battle=None):
        """Окно сумки: все предметы с описанием, редкостью и счётчиками."""
        if not self.open:
            return
        from .items import RARITY_COLOR, RARITY_NAME
        sk = SK.use(getattr(run, "hero_id", "merc"))
        dim(surf, 150)
        items = list(getattr(run, "relics", []))
        cols = 2
        cw, ch = 520, 92
        rows = max(1, (len(items) + cols - 1) // cols)
        visible = min(rows, 6)
        r = pygame.Rect(0, 0, cols * cw + 60, 110 + visible * ch)
        r.center = (surf.get_width() // 2, T.SCREEN_H // 2 - 20)
        sk.panel(surf, r, 250, accent=True)
        sk.text(surf, f"Сумка · предметов: {len(items)}" +
                (f"/{run.item_limit}" if getattr(run, "item_limit", None) else ""),
                (r.centerx, r.y + 28), 24, sk.p["title"], center=True, title=True)
        sk.text(surf, "Предметы срабатывают сами, когда выполнено их условие. Закрыть — I, Esc или клик",
                (r.centerx, r.y + 56), 13, sk.p["dim"], center=True, outline=False)
        if not items:
            sk.text(surf, "Пока пусто: предметы дают алтарь, элита, страж лестницы и торговец.",
                    (r.centerx, r.y + 110), 15, sk.p["text"], center=True, outline=False)
            return
        self.first_row = min(self.first_row, rows - visible)
        start = self.first_row * cols
        for i, it in enumerate(items[start:start + visible * cols]):
            x = r.x + 30 + (i % cols) * cw
            y = r.y + 84 + (i // cols) * ch
            col = RARITY_COLOR.get(it.get("rarity"), (210, 170, 100))
            sk.badge(surf, (x + 22, y + 24), 20, "", col)
            img = None if item_icon(surf, it, (x + 22, y + 24), 36) else CF.art(it.get("icon", ""), 30)
            if img is not None:
                surf.blit(img, (x + 7, y + 9))
            sk.text(surf, it["name"], (x + 52, y + 2), 17, col, title=True)
            tag = RARITY_NAME.get(it.get("rarity"), "")
            n = self.counter(run, it, battle)
            if it.get("count"):
                tag += f" · счёт {n or 0} из {it['count']}"
            if it.get("mods", {}).get("revive") and getattr(run, "relic_state", {}).get("revived"):
                tag += " · уже сработал"
            sk.text(surf, tag, (x + 52 + sk.size(it["name"], 17, True)[0] + 10, y + 6), 12, sk.p["dim"], outline=False)
            from .items import about
            for k, ln in enumerate(sk_wrap(sk, about(it, run), 13, cw - 80)[:3]):
                sk.text(surf, ln, (x + 52, y + 26 + k * 17), 13, sk.p["text"], outline=False)
        if len(items) > visible * cols:
            T.scroll_track(surf, pygame.Rect(r.x + 10, r.y + 84, r.w - 24, visible * ch),
                           self.first_row * ch, (rows - visible) * ch)
            sk.text(surf, "Колесо — прокрутка", (r.centerx, r.bottom - 22), 13, sk.p["dim"],
                    center=True, outline=False)


def relic_bar(surf, run, pos, mouse):
    """Совместимость: значки предметов без окна сумки."""
    Bag().bar(surf, run, pos, mouse)


def button(surf, r, label, mouse, on=True, primary=False, accent=None):
    return widgets.button(surf, r, label, mouse, on, accent, primary=primary)


class BattleScreen:
    """Бой: поле, рука, намерения, журнал."""

    PLANT_BLOOM_TIME = .62

    def __init__(self, game, battle):
        self.game = game
        self.b = battle
        self.shown_energy = ELF.energy_fraction(battle.energy, battle.max_energy)
        self.shown_heat = battle.hero.ds.get("heat", 0)
        self.shown_steps = float(battle.walk_left)
        self.W, self.H = T.SCREEN_W, T.SCREEN_H
        self._fit_w = 0
        self.combat = battle.c
        self.view = BattleView(game.gd)
        self.view.simple = True
        self.view.hero_scale = 1.0
        self.view.num_boost, self.view.num_dy = 6, -34    # цифры урона крупнее и всплывают от фигурки, не под табличкой
        self.view.reset(self.combat, foreground=9)
        self.fit_board()
        self._light_props()
        self.life = FieldLife(random.randrange(1 << 30))  # своё зерно: случайность забега не трогаем
        from .terrain import theme_of
        if theme_of(self.combat) == "swamp":              # трава, живность, облака болота — только на болоте
            self.life.setup(self.view, self.combat)
        self.view.life = self.life
        self.view.crisp = True                           # подсказки и кольца у ног — чётким слоем (deck/hints.py)
        self.hints = Hints()
        self.garden_rows = []
        self._state_cache = {}                           # состояние карт: can_play/цель не считаются по 3 раза
        self._state_sig = None
        self._panel_cache = {}                           # верх/бок/механика: меняются редко — не рисуем каждый кадр
        self._warm_i = 0                                 # лица карт под мышью собираем заранее, по одному за кадр
        self._warm_zoom = 1
        self._ui_bg_surf = None                          # фон интерфейса (панели + рука) для кадров без наведения
        self._ui_bg_key = None
        self.ui_self_cleared = True                      # слой ui чистит и рисует сама сцена (не каждый кадр)
        self.ui_dirty = True
        self.ui_static_dirty = True
        self._gpu_static_key = None
        self.units_dirty = True                          # на кадре интерфейса мир можно не перерисовывать
        self._units_ready = False
        self._ui_t = -1.0
        self._ui_mouse = None
        self._ui_sig = None
        self.plant_blooms = []
        self.fae_actor = battle.fae_actor()
        self.fae_flight = FaeFlight(self.fae_actor.ds["fae"]) if self.fae_actor is not None else None
        self.elf_energy = battle.garden is not None
        self.ground = Ground()                           # земля: HD-пиксель с рельефом (deck/terrain.py)
        self.ground.prepare(self.combat, self.view.painter)
        self._world_src = None                           # что уже лежит в мировом слое (для OpenGL-загрузки)
        self._world_size = None
        self._world_decor = None
        self.world_dirty = True
        self.view.height_at = self.ground.height_at      # декор, трава, вороны — на буграх
        if self.life.ready:                               # сразу посчитать траву: первый кадр боя без рывка
            self.life.prepare(self.view)
        self.phase = "battle"
        self.selected = battle.hero
        self.selected_units = [battle.hero]
        self.targeting = None
        self.hover_cell = None
        self.dragging = False
        self.picked = None
        self.mouse = (0, 0)
        self.paused = False
        self.slowmo = False
        self.pick = None
        self.job = None
        self.wait = 0.0
        self.wait_for_hand_discard = False
        self.chain_show = None             # карта, которую Цепочка играет сама: крупный показ
        self.chain_t = 0.0
        self.chain_dur = 0.0
        self.chain_pick = None             # (карта, режим): Цепочка ждёт выбора цели игроком
        self.chain_send = None
        self.chain_send_ready = False
        self.relic_choice = None
        self.relic_choice_offset = 0
        self.relic_choice_hits = []
        self.sel = None                    # (карта, режим): выбрана кликом или тянется
        self.hand_picks = []
        self.press = None                  # (карта, кнопка, точка) — нажали на карту, ещё не ясно: клик или тяга
        self.press_t = 0.0                 # сколько держат нажатой без движения
        self.inspect = None                # Inspector: удержание или закреплённое чтение (Shift)
        self.discard_pick = []             # Адажио: выбранные в руке карты для сброса
        self.pick = None                   # подошли на клетку, а рядом несколько врагов: (карта, сторона, клетка, враги)
        self.shot_pick = None               # цель залпа выбрана, ждём выбор орудия
        self.prayer = None                 # Жрец: свиток на статуе, ждём цель — (карта, статуя, варианты)
        self.drag = False                  # карту тянут мышью
        self.end_rect = pygame.Rect(T.SCREEN_W - 200, T.SCREEN_H - 70, 180, 50)
        self.hand_area = pygame.Rect(150, T.SCREEN_H - CH - 26, T.SCREEN_W - 150 - 230, CH + 26)
        self.deck_pile_rect = None
        self.discard_pile_rect = None
        self._card_scale = 1.0
        self.hv = HandView((CW, CH), (60, T.SCREEN_H - 30), (T.SCREEN_W - 240, T.SCREEN_H - 40))
        self.hv.face = self.card_face
        self.hv.face_tilt = lambda c, st, tilt, zoom=1.0: CF.face(c, *st, tilt=tilt, width=self.face_w(zoom), inverted=True)
        self._S = 1.0                      # масштаб окна (холста) — лица карт рисуются под него
        self.hv.glow = lambda c, st: bool(st[4]) and st[0]   # условие выполнено и основное играется
        self.hv.lead_glow = lambda c, st: c.uid in getattr(self.b, "lead_discounts", ())  # «Наведение»: скидка
        self.hv.back = CF.back(battle.run.hero_id) if hasattr(battle.run, "hero_id") else None
        self.zone_t = 0.0
        self.toast = None
        self.merge = None                  # текущая анимация сборки оружия
        self.merge_queue = []               # подготовленные следующие сборки
        self.merge_deferred = []            # ввод, отложенный до конца сборки
        self.attach_show = None            # (карта-прививка, имя хоста, сколько секунд показывать)
        self.intro_t = 0.0                 # заставка до готовой земли
        self._intro_frames = 0
        self.shown_t = None                # когда бой проявился
        self.help_open = False             # справка по управлению (? / H / F1)
        self.bag = Bag()                   # сумка предметов (I или клик по значкам)
        from ui import settings
        self.ui_hidden = bool(settings.SETTINGS.get("descent_hide_ui", False))
        try:                                           # базовые лица руки — заранее: иначе арт грузится посреди боя
            for c in self.b.hand:
                self.hv.face(c, self.state_of(c), 1.0)
        except Exception:
            pass   # Tab: только карты, энергия, намерения
        self.log_open = False              # журнал в панели героя (L)
        self._state_tips = []

    def _light_props(self):
        """Декор вокруг доски без старой пиксельной карты земли (её здесь не рисуют — земля своя, deck/terrain):
        только расстановка по рельефу клеток — вход в бой без лишней секунды."""
        pr = self.view.painter
        cache = {}
        tmc = {}
        raw = pr._terrain_map

        def terrain_map(combat):                          # рельеф клеток — заново, только если он поменялся
            key = tuple(c.base_terrain if c.terrain == "ice_floor" and c.base_terrain else c.terrain
                        for c in combat.grid.cells.values())
            if tmc.get("key") != key:
                tmc["key"], tmc["val"] = key, raw(combat)
            return tmc["val"]
        pr._terrain_map = terrain_map

        def props(combat):
            tm, names = pr._terrain_map(combat)
            key = tm.tobytes()
            if key not in cache:
                cache.clear()
                cache[key] = pr._place_props(combat, tm, names, pr.style(combat), pr.palette(combat))
            return cache[key]
        pr.props = props

    def fit_board(self):
        """Доска — между боковыми панелями и над рукой: карты в покое не закрывают поле."""
        P.fit(158, 92, self.W - 278, self.H - getattr(getattr(self, "hv", None), "ch", CH) - 18,
              avoid=[(self.W - 262, 14, 248, 250)])
        self.view._ground = None

    def relayout(self, w, h):
        """Широкий экран: поле — в центре, панели — в боковых полях, рука — во всю ширину."""
        if w == self.W and h == self.H and self._fit_w == w:
            return
        self.W, self.H = w, h
        self.view.fx_bounds = (0, 0, w, h)
        self.end_rect = pygame.Rect(w - 200, h - 70, 180, 50)
        scale = 1.12 if w >= 1500 else 1.0
        if scale != self._card_scale:
            self._card_scale = scale
            self.hv.cw, self.hv.ch = round(CW * scale), round(CH * scale)
            self.hv.cache.clear()
        self.hand_area = pygame.Rect(220, h - self.hv.ch - 26, w - 220 - 260, self.hv.ch + 26)
        self.hv.draw_pos = (60, h - 30)
        self.hv.discard_pos = (w - 240, h - 40)
        self.fit_board()
        self._fit_w = w

    # ---------- такт ----------

    @property
    def busy(self):
        return self.job is not None or self.b.pending_discard > 0 or self.merge is not None

    def run_job(self, gen):
        self.job = gen
        self.wait = 0.0
        self.wait_for_hand_discard = False

    ANIM = 0.85                                        # всё, что показывает бой, — чуть медленнее (плавнее)

    def update(self, dt):
        self.intro_t += dt
        if not self.ready():                           # заставка: земля ещё строится — бой стоит
            return
        if not self.b.pending_discard and self.discard_pick:
            self.discard_pick = []
        real = dt
        dt = dt * self.ANIM
        if self.chain_show is not None:
            self.chain_t += real
            if self.chain_t >= self.chain_dur:
                self.chain_show = None
        over = {}
        for u in self.combat.units:                 # шаги фигурок: бой реального времени здесь не идёт
            if u.move_t < 1.0:
                nt = u.move_t + dt / max(0.01, u.move_dur)
                if nt >= 1.0:                       # остаток кадра — следующему шагу (без запинки)
                    over[u.id] = (nt - 1.0) * u.move_dur
                u.move_t = min(1.0, nt)
        moving = any(u.move_t < 1.0 for u in self.combat.units if u.alive)
        discarding = self.wait_for_hand_discard and bool(self.hv.flying)
        if self.job is not None and not (moving or discarding) and self.chain_pick is None and self.relic_choice is None:
            self.wait_for_hand_discard = False
            self.wait -= dt
            if self.wait <= 0:
                try:
                    if self.chain_send_ready:
                        act = self.job.send(self.chain_send)
                        self.chain_send_ready = False
                    else:
                        act = next(self.job)
                    if isinstance(act, RelicChoice):
                        if act.options:
                            self.relic_choice = act
                            self.relic_choice_offset = 0
                            self.relic_choice_hits = []
                        self.wait = 0.0
                    elif act and act[0] == "chain_card":      # Цепочка: сначала показать карту, потом эффект
                        self.chain_show, self.chain_t, self.chain_dur = act[2], 0.0, max(0.35, act[1])
                        self.wait = max(0.45, act[1]) + 0.06
                    elif act and act[0] == "chain_choice":  # не-атака: игрок сам выбирает цель
                        self.chain_pick = (act[1], act[2])
                        self.chain_show = None
                        self.sel = (act[1], act[2])
                        self.wait = 0.0
                    elif act and act[0] == "impact":        # эффект выпущен — ждём попадания, потом урон
                        self.wait = min(1.4, self.pump()) + 0.02
                    elif act and act[0] == "move":          # шаг пути — сразу следующий, с остатком кадра
                        u = act[2]
                        u.move_t = min(0.9, over.get(u.id, 0.0) / max(0.01, u.move_dur))
                        self.wait = 0.0
                    elif act and act[0] == "hand_discard":   # сначала карты долетают до сброса
                        self.wait_for_hand_discard = True
                    else:
                        self.wait = (act[1] if act else 0.0) + 0.06
                except StopIteration:
                    self.job = None
                    self.chain_pick = None
                    self.chain_send_ready = False
        if self.b.zone_fx:
            self.zone_t = 0.6
            self._zone_cells = self.b.zone_fx[0]
            self.b.zone_fx = None
        if self.job is None and self.merge is None and self.b.garden is not None \
                and self.b.garden.pending_assemblies:
            self.run_job(self.b.garden.flush_assemblies())
        self.zone_t = max(0.0, self.zone_t - dt)
        self.pump()
        self.ambient(dt)
        self.life.update(real, self.combat)
        self.view.update(dt, dt)
        target = ELF.energy_fraction(self.b.energy, self.b.max_energy)
        self.shown_energy += (target - self.shown_energy) * (1 - math.exp(-12 * real))
        if abs(target - self.shown_energy) < .002:
            self.shown_energy = target
        if self.b.mech == "heat":
            self.shown_heat += (self.b.hero.ds["heat"] - self.shown_heat) * (1 - math.exp(-9 * real))
        if self.b.idols is not None:
            step_delta = self.b.walk_left - self.shown_steps
            self.shown_steps += step_delta if abs(step_delta) < .02 else step_delta * (1 - math.exp(-13 * real))
        if self.fae_flight is not None:
            self.set_fae_visual_count(self.fae_actor.ds["fae"] if self.fae_actor.alive else 0)
            self.fae_flight.update(real, self.view.feet_pos(self.fae_actor))
            self.plant_blooms = [(plant, left - real) for plant, left in self.plant_blooms if left > real]
        dt = real
        if self.press and not self.drag and self.press[1] == 1 and self.inspect is None:   # держат без движения
            self.press_t += dt
            if self.press_t >= HOLD_T:
                card = self.press[0]
                sp = self.hv.sprites.get(card.uid)
                self.inspect = Inspector(card, sp.x if sp else None, self.state_of(card))
        if self.inspect is not None:
            root = self.inspect.stack[0][0] if self.inspect.stack else self.inspect.card
            if root not in self.b.hand:                       # сыграли или сбросили — чтение закрыть
                self.inspect = None
            elif not self.inspect.stack:                      # открыта созданная карта — её состояние своё
                self.inspect.state = self.state_of(self.inspect.card)
        hv = self.hv                                  # рука: состав, раскладка, пружины
        hv.sync(self.b.hand)
        far = (-9999, -9999)                          # открыт крупный вид — рука не следит за мышью
        hand_mouse = far if self.inspect is not None else self.mouse
        hv.hover = None if (self.drag or self.busy or self.inspect is not None) else hv.hit(self.mouse)
        lift = self.sel and self.sel[0].d[self.sel[1]]["target"] != "self" and \
            (not self.drag or self.mouse[1] < self.hand_area.y)
        if self.drag and self.sel:                    # прицельная карта над рукой — встаёт, тянется стрелка
            hv.drag = None if lift else self.sel[0].uid
        hv.lifted = self.sel[0].uid if self.sel and (lift or not self.drag) else None
        aiming = (self.sel and self.sel[0].d[self.sel[1]]["target"] != "self") or self.prayer or self.pick
        hv.sink = bool(aiming) and self.mouse[1] < self.hand_area.y + 40 and hv.hover is None
        hv.layout(self.hand_order(), self.hand_area, hand_mouse, effect_uid=self.b.hand_effect_uid)
        hv.update(dt, hand_mouse)
        if self.job is None and self.wait <= 0:      # во время розыгрыша лица не пересобираем — не крадём кадр
            hv.process_pending()
        self.update_merge(dt)
        if self.toast:
            self.toast = (self.toast[0], self.toast[1] - dt)
            if self.toast[1] <= 0:
                self.toast = None
        if getattr(self.b, "attach_reveal", None) is not None:
            card, host = self.b.attach_reveal
            self.b.attach_reveal = None
            self.attach_show = (card, host, 1.6)
        if self.attach_show:
            card, host, left = self.attach_show
            left -= dt
            self.attach_show = (card, host, left) if left > 0 else None
        if self.b.result and self.job is None:
            self.game.battle_over(self.b)

    # ---------- эффекты механик (vfx_skills.md, «Спуск») ----------

    ALT_FX = {"block": "shield_small", "push": "wind_gust", "mark": "reveal_fx", "card": "refresh_fx",
              "poison": "venom_coat", "buff": "buff_good"}

    def pump(self):
        """Разобрать события боя: свои эффекты механик — здесь, остальное — полю. Возвращает время до попадания."""
        rest = []
        for e in self.combat.events:                      # эффекты механик и простых действий — свои
            if e.get("t") == "deck_fx":
                self.deck_fx(e)
            else:
                self.life.on_event(e, self.view)
                rest.append(e)
        self.combat.events.clear()
        return self.view.consume(rest) or 0.0

    STATUS_FX = {"fire": "status_fire", "poison": "status_poison", "ice": "status_ice", "water": "status_water",
                 "weak": "curse_hit", "vulnerable": "curse_hit", "hex": "curse_hit", "rally": "buff_good",
                 "veil": "reveal_fx", "bleed": "slash_hit", "counter": "parry_stance", "fae": "buff_good"}
    STATUS_WORD = {"fire": ("Горит!", (255, 150, 70)), "poison": ("Отравлен", (150, 230, 90)),
                   "ice": ("Мороз", (170, 220, 255)), "water": ("Мокрый", (120, 180, 255)),
                   "weak": ("Слабость", (200, 160, 255)), "vulnerable": ("Уязвимость", (255, 140, 200)),
                   "hex": ("Сглаз", (200, 150, 255)), "rally": ("Сила!", (255, 170, 90)),
                   "veil": ("Туман", (200, 200, 230)), "bleed": ("Кровь!", (235, 70, 70)),
                   "counter": ("Контратака", (255, 210, 150)), "fae": ("Феи!", (160, 240, 180))}

    def shake(self, amount, stop=0.0):
        sc = self.view.vfx.screen
        sc.shake = max(sc.shake, amount)
        if stop:
            sc.hitstop = max(sc.hitstop, stop)

    def pile_pos(self, dest):
        rect = self.deck_pile_rect if dest == "draw" else self.discard_pile_rect
        if rect is not None:
            return rect.center
        return self.hv.draw_pos if dest == "draw" else self.hv.discard_pos

    def parts_fly(self, e):
        """Рубашки частей летят от героя к колоде и сбросу; ввод не блокируют."""
        u = e.get("unit") or self.b.hero
        x, y = self.view.unit_pos(u)
        parts = e.get("parts") or []
        dests = e.get("dests") or []
        for i, (card, dest) in enumerate(zip(parts, dests)):
            sp = HandSprite(card, (x + (i - 1) * 14, y - 26))
            sp.back_only = True
            sp.age = 1.0
            sp.s = 0.55
            sp.order = 200 + i
            sp.fly = (self.pile_pos(dest), 0.38 + i * 0.04, 0.38 + i * 0.04, True)
            self.hv.flying.append(sp)

    def prepare_merge(self, parts, weapon, unit, dur):
        point = (self.hand_area.centerx, self.hand_area.centery - 18)
        sprites = []
        n = max(1, len(parts))
        for i, card in enumerate(parts):
            sp = self.hv.sprites.pop(card.uid, None)
            if sp is None:
                sp = next((x for x in self.hv.flying if x.card.uid == card.uid), None)
                if sp is not None:
                    self.hv.flying.remove(sp)
            if sp is None:
                sp = HandSprite(card, (point[0], point[1] + 34))
            sp.back_only = False
            sp.fly = None
            sp.alpha = 255
            sp.s = max(0.55, min(1.0, sp.s))
            sp.ts = 0.9
            sp.order = 300 + i
            ang = -math.pi / 2 + 2 * math.pi * i / n
            sp.merge_off = (round(math.cos(ang) * 34), round(math.sin(ang) * 34))
            sprites.append(sp)
        return {"t": 0.0, "dur": max(0.35, dur), "point": point, "parts": sprites,
                "weapon": weapon, "weapon_sp": None, "revealed": False}

    def begin_merge(self, item):
        self.merge = item
        for sp in item["parts"]:
            tx, ty = item["point"]
            ox, oy = getattr(sp, "merge_off", (0, 0))
            sp.fly = ((tx + ox, ty + oy), item["dur"], item["dur"], False)
            self.hv.flying.append(sp)

    def queue_merge(self, e):
        item = self.prepare_merge(e.get("parts") or [], e.get("weapon"), e.get("unit"), e.get("dur", 0.75))
        if self.merge is None:
            self.begin_merge(item)
        else:
            self.merge_queue.append(item)

    def finish_merge(self):
        item = self.merge
        for sp in item["parts"]:
            if sp in self.hv.flying:
                self.hv.flying.remove(sp)
        wsp = item["weapon_sp"] or self.hv.sprites.get(item["weapon"].uid)
        if wsp is not None:
            wsp.merge_hold = False
            wsp.alpha = 255
            wsp.back_only = False
            wsp.age = 1.0
        self.merge = None
        if self.merge_queue:
            self.begin_merge(self.merge_queue.pop(0))
        else:
            deferred, self.merge_deferred = self.merge_deferred, []
            for ev in deferred:
                self.handle(ev)

    def update_merge(self, dt):
        if self.merge is None:
            return
        m = self.merge
        m["t"] += dt
        if m["weapon_sp"] is None:
            wsp = self.hv.sprites.get(m["weapon"].uid)
            if wsp is not None:
                m["weapon_sp"] = wsp
                wsp.merge_hold = True
                wsp.x, wsp.y = m["point"]
                wsp.tx, wsp.ty = m["point"]
                wsp.alpha = 0
                wsp.s = 0.55
                wsp.ts = 0.55
        if not m["revealed"] and m["t"] >= m["dur"] * 0.72:
            m["revealed"] = True
            self.view.fx.append(Fx("ring", 0.45, x=m["point"][0], y=m["point"][1],
                                   r0=10, r1=86, color=(255, 220, 140)))
            if m["weapon_sp"] is not None:
                m["weapon_sp"].merge_hold = False
                m["weapon_sp"].back_only = False
                m["weapon_sp"].age = 1.0
                m["weapon_sp"].alpha = 255
                m["weapon_sp"].s = 1.0
                m["weapon_sp"].ts = 1.0
        if m["t"] >= m["dur"]:
            self.finish_merge()

    def set_fae_visual_count(self, count):
        from ui import elf_spells

        flight = self.fae_flight
        before = len(flight.arrivals)
        if count == before:
            return
        hero, view = self.fae_actor, self.view
        feet = pygame.Vector2(view.feet_pos(hero))
        # Use the most recent model bounds, anchored to the hero's current feet.
        rect = next((r for r, unit in view.sprite_rects if unit is hero), None)
        if rect is not None:
            rect = rect.copy()
        else:
            sprite = view.scaled(view.sprite_of(hero), view.depth(hero))
            rect = sprite.get_rect()
        rect.midbottom = feet
        if count > before:
            for slot in range(before, count):
                origin = flight._position(slot, rect, 0)
                dest = flight._position(slot, rect, flight.MOTION)
                elf_spells.fairy_transition(view, origin, dest, slot, arriving=True)
        else:
            for slot in range(count, before):
                pos = flight._position(slot, rect, flight.t - flight.arrivals[slot])
                elf_spells.fairy_transition(view, pos, pos, slot, arriving=False)
        flight.set_count(count)

    def deck_fx(self, e):
        v = self.view
        vx = v.vfx
        k = e["kind"]
        u = e.get("unit")
        if k == "fae_count":
            if self.fae_flight is not None:
                self.set_fae_visual_count(e["count"])
        elif k == "plant_mature":
            self.plant_blooms.append((u, self.PLANT_BLOOM_TIME))
        elif k == "alt":                                   # простое действие — скромно
            what = e["what"]
            fx, fy = v.feet_pos(u)
            if what == "step":
                vx.emit("dust", fx, fy, count=10)
            elif what == "heat":
                hx, hy = v.unit_pos(u)
                vx.emit("sparks_up", hx, hy, count=10)
                vx.emit("embers", hx, hy - 6, count=6)
            elif what == "strike":
                pass                                       # выпад фигурки — событие удара
            else:
                tgt = e.get("target") if what in ("push", "mark", "poison") and e.get("target") else u
                vx.play(self.ALT_FX.get(what, "buff_good"), v._ctx(u, tgt))
        elif k == "momentum_step":                         # Разгон: послеобраз и пыль из-под ног
            v.add_ghost(u, 0.3 + 0.05 * e["n"], (255, 170, 90))
            fx, fy = v.feet_pos(u)
            vx.emit("dust", fx, fy, count=4 + 2 * e["n"])
            if e["n"] >= 3:
                vx.emit("speed_lines", fx, fy - 20, count=4)
        elif k == "momentum_hit":                          # удар с разгона: кольцо, искры, стоп-кадр
            n = e["n"]
            x, y = v.unit_pos(u)
            gx, gy = v.feet_pos(u)
            vx.emit("shock_ring_big" if n >= 4 else "shock_ring", gx, gy, count=1)
            vx.emit("hit_sparks", x, y, count=8 + 4 * n)
            self.shake(3 + 2 * n, 0.04 + 0.02 * n)
        elif k == "heat_gain":
            x, y = v.unit_pos(u)
            vx.emit("sparks_up", x, y, count=6 + 3 * max(0, e.get("n", 1)))
        elif k == "heat_cool":
            x, y = v.unit_pos(u)
            vx.emit("steam", x, y, count=10)
        elif k == "overheat":                              # перегрев — взрыв на ней
            vx.play("fire_explosion", v._ctx(u, u))
            self.shake(10, 0.08)
        elif k == "roar":                                  # рёв — ударная волна от врага
            gx, gy = v.feet_pos(u)
            v.fx.append(Fx("ring", 0.7, x=gx, y=gy, r0=10, r1=60 * e.get("r", 3), color=(220, 140, 255)))
            self.shake(5)
        elif k == "elf_effect":
            from ui import elf_spells
            ctx = v._ctx(u, e.get("target") or u)
            ctx["empowered"] = e.get("empowered", False)
            elf_spells.play(v, e["look"], ctx)
        elif k == "portal":                                # призыв — портал на месте появления
            vx.play("portal_fx", v._ctx(center=e["cell"]))
        elif k == "shake":
            self.shake(e.get("n", 8), 0.06)
        elif k == "tier":                                  # Жрец: действие высокой ступени — подпись и тряска
            from .idols import TIER_COLOR
            q = e.get("q", 2)
            v.float_text(u, e["name"], TIER_COLOR.get(q, (255, 255, 255)), 14 + 3 * q, ttl=1.4 + 0.2 * q, dy=-40)
            gx, gy = v.feet_pos(u)
            v.fx.append(Fx("ring", 0.5 + 0.15 * q, x=gx, y=gy, r0=12, r1=40 * q, color=TIER_COLOR.get(q, (255, 255, 255))))
            if q >= 3:
                self.shake(4 * (q - 1), 0.05 * (q - 1))
            if q >= 4:
                v.fx.append(Fx("banner", 1.6, s=e["name"], color=TIER_COLOR[4]))
        elif k == "phase":                                 # босс меняет фазу — баннер и тряска
            v.fx.append(Fx("banner", 2.2, s=f"{u.name}: «{e['name']}»", color=(255, 190, 110)))
            self.shake(12, 0.1)
        elif k == "relic":                                 # реликвия сработала
            v.float_text(u, e["name"], (170, 220, 255), 14, ttl=1.2, dy=-28)
        elif k == "curse":                                 # «Тина» и утащенные карты
            if e.get("n"):
                x, y = v.unit_pos(u)
                vx.emit("poison_bubbles", x, y, count=10)
        elif k == "echo":                                  # Отклик: вспышка на герое
            vx.play("buff_good", v._ctx(u, u))
        elif k == "dot":                                   # тик горения / яда — вспышка на фигурке
            x, y = v.unit_pos(u)
            if e["el"] == "burn":
                vx.play("hit_fire", v._ctx(target=u))
                vx.emit("fire_burst", x, y, count=6 + 2 * min(6, e.get("n", 1)))
                vx.emit("embers", x, y - 10, count=8)
            elif e["el"] == "bleed":
                vx.emit("red_splash", x, y, count=6 + min(10, e.get("n", 1)))
            else:
                vx.play("hit_poison", v._ctx(target=u))
                vx.emit("poison_bubbles", x, y, count=6 + min(8, e.get("n", 1)))
                vx.emit("toxic_puff", x, y - 6, count=3)
        elif k == "status":                                # наложили состояние — короткий эффект и слово
            el = e.get("el")
            if el in self.STATUS_FX:
                vx.play(self.STATUS_FX[el], v._ctx(target=u))
            word = self.STATUS_WORD.get(el)
            if word:
                v.float_text(u, word[0], word[1], 13, ttl=0.9, dy=-14)
        elif k == "power":                                 # Сила сыграна / сработала — фиолетовое кольцо и имя
            gx, gy = v.feet_pos(u)
            v.fx.append(Fx("ring", 0.6, x=gx, y=gy, r0=10, r1=70, color=(200, 150, 255)))
            v.float_text(u, e["name"], (215, 175, 255), 14, ttl=1.1, dy=-34)
        elif k == "exhaust":                                # Изгнание — карта рассыпается дымом
            x, y = v.unit_pos(u)
            vx.emit("smoke_puffs", x, y - 20, count=6)
        elif k == "parts_fly":
            self.parts_fly(e)
        elif k == "merge_weapon":
            self.queue_merge(e)
        elif k == "created":                                # Создать карту — искорки над героем
            x, y = v.unit_pos(u)
            vx.emit("sparkle_trail", x, y - 24, count=8)
        elif k == "counter":                                # Контратака — стойка и ответ
            vx.play("parry_stance", v._ctx(u, e.get("target") or u))
        elif k == "react":                                 # реакции стихий — заметно
            x, y = v.unit_pos(u)
            what = e["what"]
            if what == "steam":
                vx.emit("steam", x, y, count=22)
                vx.emit("steam_fb", x, y - 8, count=4)
                v.float_text(u, "Пар!", (225, 225, 230), 15, ttl=1.0, dy=-16)
            elif what == "shock":
                vx.play("hit_storm", v._ctx(target=u))
                vx.emit("hit_sparks", x, y, count=18)
                v.float_text(u, "Разряд ×2!", (255, 240, 120), 16, ttl=1.1, dy=-16)
                self.shake(6, 0.06)
            elif what == "ice":
                vx.play("ice_burst", v._ctx(target=u))
                vx.emit("ice_shards", x, y, count=14)
                v.float_text(u, "Лёд!", (170, 230, 255), 16, ttl=1.1, dy=-16)
                self.shake(4, 0.04)
            elif what == "flare":
                vx.play("fire_explosion", v._ctx(target=u))
                v.float_text(u, "Вспышка!", (255, 180, 90), 16, ttl=1.0, dy=-16)
                self.shake(6, 0.05)

    def ambient(self, dt):
        """Постоянное: аура состояний по числу стаков; угли вокруг Пиромантки по жару, у порога — пламя."""
        b = self.b
        v = self.view
        for u in self.combat.units:
            if not u.alive or u.obj:
                continue
            ds = u.ds
            if ds.get("burn", 0) >= 2:
                for _ in range(v._rate(("d_burn", u.id), 0.8 * min(6, ds["burn"]), dt)):
                    v.vfx.emit("fire_tongues", *v.feet_pos(u), count=1)
            if ds.get("poison", 0) >= 2:
                for _ in range(v._rate(("d_pois", u.id), 0.5 * min(6, ds["poison"]), dt)):
                    v.vfx.emit("toxic_puff", *v.unit_pos(u), count=1)
            if ds.get("frost", 0) >= 3:
                for _ in range(v._rate(("d_frost", u.id), 0.4 * min(9, ds["frost"]), dt)):
                    v.vfx.emit("ice_bits", *v.unit_pos(u), count=1)
            if ds.get("weak") or ds.get("vulnerable"):
                for _ in range(v._rate(("d_curse", u.id), 1.5, dt)):
                    v.vfx.emit("curse_smoke", *v.feet_pos(u), count=1)
        h = b.hero
        if not h.alive or b.mech != "heat":
            return
        heat = h.ds["heat"]
        over = b.hero_def.get("overheat", 8)
        self._ember = getattr(self, "_ember", 0.0) + dt * (1.5 + 2.2 * heat)
        if self._ember >= 1:
            n = int(self._ember)
            self._ember -= n
            fx, fy = self.view.feet_pos(h)
            self.view.vfx.emit("heat_embers", fx, fy - 10, count=n)
        if heat >= over - 1:
            self._tongue = getattr(self, "_tongue", 0.0) + dt * (3 if heat <= over else 7)
            if self._tongue >= 1:
                self._tongue -= 1
                fx, fy = self.view.feet_pos(h)
                self.view.vfx.emit("fire_tongues", fx, fy, count=1)

    # ---------- ввод ----------

    def cell_at(self, pos):
        wx, wy = self.view.uncam(pos)
        return P.screen_to_cell(wx, wy, self.combat.grid.w, self.combat.grid.h)

    def pick_target_unit(self, pos, units, reach=0):
        unit = self.view.pick_unit(pos, lambda v: v in units, reach=reach)
        if unit is not None:
            return unit
        cell = self.cell_at(pos)
        return next((u for u in units if u.cell == cell), None)

    def target_at(self, pos, sel=None):
        """Цель под курсором для выбранной карты: юнит (по фигурке или клетке) или клетка."""
        sel = sel or self.sel
        if not sel:
            return None
        card, mode = sel
        use = card.d[mode]
        ts = self.b.targets(card, mode)
        if use["target"] in M.HAND_TARGETS:
            uid = self.hv.hit(pos, exclude=card.uid)
            return next((c for c in ts if c.uid == uid), None)
        if pos[1] >= self.hand_area.y + 30:
            return None
        hero = self.b.card_actor(card)
        if hero is not None and use.get("allow_stay") and hero.cell in ts and self.pick_target_unit(pos, [hero]) is hero:
            return hero.cell
        if self.shot_pick and self.shot_pick[:2] == sel:
            victim = self.shot_pick[2]
            if victim not in ts:
                return None
            shooters = self.b.ballista_shooters(victim, use.get("range", 6))
            shooter = self.pick_target_unit(pos, shooters, reach=10)
            return BallistaShot(shooter, victim) if shooter is not None else None
        if card.d[mode]["target"] == "statue":            # свиток Жреца: статуя под курсором (фигурка или клетка)
            if self.prayer is not None:
                return self.prayer_target(pos)
            st = self.view.pick_unit(pos, lambda v: v in ts, reach=10)
            if st is None:
                cell = self.cell_at(pos)
                st = next((x for x in ts if x.cell == cell), None)
            return st
        if card.d[mode]["target"] == "reach":             # подход: важна клетка под курсором, а не фигурка —
            cell = self.cell_at(pos)                      # иначе за врага и между врагами не встать
            if cell is None:
                return self.view.pick_unit(pos, lambda v: v in ts, reach=0) if pos[1] < self.hand_area.y else None
            spots = self.b.reach_spots(card, mode)
            if cell in spots:
                foes = spots[cell]
                return (cell, foes[0] if len(foes) == 1 else None)
            return next((t for t in ts if hasattr(t, "cell") and t.cell == cell), None)
        u = self.view.pick_unit(pos, lambda v: v in ts)
        if u is not None:
            return u
        cell = self.cell_at(pos)
        if cell is None:
            return None
        if card.d[mode]["target"] == "reach":             # подойти: клетка рядом с врагом — (клетка, враг)
            spots = self.b.reach_spots(card, mode)
            if cell in spots:
                foes = spots[cell]
                return (cell, foes[0] if len(foes) == 1 else None)
        for t in ts:
            if (t.cell if hasattr(t, "cell") else t) == cell:
                return t
        return None

    def select(self, card, mode):
        if self.busy or self.b.result:
            return
        ts = self.b.targets(card, mode)
        if not ts:
            self.toast = (self.unplayable_reason(card, mode), 1.2)
            return
        self.shot_pick = None
        self.hand_picks.clear()
        actor = self.b.card_actor(card)
        if card.d[mode]["target"] == "self" and ts == [actor]:
            self.fire(card, mode, actor)
            return
        self.sel = (card, mode)

    def unplayable_reason(self, card, mode):
        b = self.b
        if b.attacks_locked(card):
            return "Глухая оборона закрывает карты атаки"
        if mode == "main" and not b.can_afford(card):
            return "Не хватает ресурса для розыгрыша"
        target = card.d[mode].get("target")
        if target == "ballista_place" and b.ballista_locked(card):
            return "Установка этой карты уже на поле"
        if target == "ballista_fire":
            if not b.ballistas:
                return "Сначала поставьте баллисту"
            if not any(unit.charge for unit in b.ballistas):
                return "Сначала зарядите баллисту"
            return "На линиях баллисты сейчас нет цели"
        if target == "copy_hand":
            return "В руке нужна другая карта, которую можно скопировать"
        if target in ("hand_retain", "hand_other"):
            return "В руке недостаточно подходящих карт"
        return "Нет доступной цели"

    def choose_hand_target(self, card, mode, target):
        if target in self.hand_picks:
            self.hand_picks.remove(target)
            return
        self.hand_picks.append(target)
        if len(self.hand_picks) == card.d[mode].get("count", 1):
            chosen = tuple(self.hand_picks) if len(self.hand_picks) > 1 else target
            self.hand_picks.clear()
            if self.chain_pick is not None:
                self.chain_choose(chosen)
            else:
                self.fire(card, mode, chosen)

    def chain_choose(self, target):
        """Игрок выбрал цель для не-атаки, которую разыграла Цепочка."""
        if self.chain_pick is None:
            return
        self.hand_picks.clear()
        self.chain_pick = None
        self.chain_send = target
        self.chain_send_ready = True
        self.sel = None
        self.wait = 0.0

    def fire(self, card, mode, target):
        """Сыграть: карта летит к цели и гаснет, бой отыгрывает её."""
        self.sel = None
        self.hand_picks.clear()
        self.drag = False
        self.hv.drag = None
        v = self.view
        aim = (target.statue if isinstance(target, IdolCast) else target.ballista if isinstance(target, BallistaShot)
               else target[1] if self.b.is_spot(target) else target)
        if isinstance(aim, tuple) and aim and isinstance(aim[0], M.Card):
            aim = aim[-1]
        if isinstance(aim, M.Card):
            sprite = self.hv.sprites.get(aim.uid)
            pos = self.hv.rect_of(sprite).center if sprite is not None else self.mouse
        else:
            x, y = v.cam(v.feet_pos(aim)) if hasattr(aim, "cell") else v.cam(T.cell_feet(aim))
            pos = (x, y - 40)
        self.hv.played(card, pos)
        self.pick = None
        self.shot_pick = None
        self.prayer = None
        self.run_job(self.b.play(card, mode, target))

    def ready(self):
        """Бой показан: земля построена (или рисуем на обычной поверхности — тесты, снимки)."""
        return self.ground.img is not None or not getattr(self, "_canvas_seen", False)

    def open_pile(self, key):
        """Открыть стопку боя: deck / used / discard / exhaust."""
        from .piles import PileScreen
        self.game.scene = PileScreen(self.game, self, key)

    def handle(self, ev):
        if not self.ready():
            if hasattr(ev, "pos"):
                self.mouse = ev.pos
            return
        if self.merge is not None:                       # сборка: ввод замирает, действие не отменяем
            if ev.type in (pygame.MOUSEBUTTONUP, pygame.KEYDOWN):
                self.merge_deferred.append(ev)
            return
        if self.relic_choice is not None:
            self.handle_relic_choice(ev)
            return
        if self.b.pending_discard:                            # Адажио: выбор карт для сброса
            if ev.type == pygame.MOUSEMOTION:
                self.mouse = ev.pos
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                uid = self.hv.hit(ev.pos)
                card = next((c for c in self.b.hand if c.uid == uid), None)
                if card is not None:
                    if card in self.discard_pick:
                        self.discard_pick.remove(card)
                    elif len(self.discard_pick) < self.b.pending_discard:
                        self.discard_pick.append(card)
                    need = min(self.b.pending_discard, len(self.b.hand))
                    if len(self.discard_pick) >= need:
                        self.resolve_player_discard(tuple(self.discard_pick))
                        self.discard_pick = []
            return
        if self.chain_pick is not None:                       # Цепочка ждёт выбора цели для не-атаки
            if ev.type == pygame.MOUSEMOTION:
                self.mouse = ev.pos
                self.hover_cell = self.cell_at(ev.pos)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                card, mode = self.chain_pick
                target = self.target_at(ev.pos, (card, mode))
                if target is not None:
                    if card.d[mode]["target"] in M.HAND_TARGETS:
                        self.choose_hand_target(card, mode, target)
                    else:
                        self.chain_choose(target)
                elif ev.pos[1] < self.hand_area.y:
                    self.toast = (f"«{card.name}»: выберите подсвеченную цель", 1.2)
            return
        if self.ui_event(ev):
            return
        if ((ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3) or
                (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE)) and (
                self.shot_pick or (self.sel and self.sel[0].d[self.sel[1]]["target"] in M.HAND_TARGETS)):
            self.sel = self.press = self.shot_pick = None
            self.hand_picks.clear()
            self.drag = False
            self.hv.drag = None
            return
        if ev.type == pygame.MOUSEMOTION and self.inspect is not None and self.inspect.pinned:
            self.inspect.mouse = ev.pos                      # читают карту — мышь только для чтения,
            return                                           # рука и поле её не видят
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
            self.hover_cell = self.cell_at(ev.pos)
            if self.press and not self.drag and math.dist(ev.pos, self.press[2]) > 10 and not self.busy:
                self.inspect = None                          # повели — это перетаскивание, а не осмотр
                card, button, _ = self.press                 # тянут карту — играется сторона, что сверху;
                self.drag = True                             # цель проверяется только при отпускании
                self.sel = (card, self.hv.mode(card.uid))
                self.hv.start_drag(card.uid, ev.pos)
        elif ev.type == pygame.MOUSEWHEEL and self.inspect is not None:
            self.inspect.wheel(ev.y)                          # читают карту — уровень открытой карты
            return
        elif ev.type == pygame.MOUSEWHEEL:
            card = (self.sel[0] if self.drag and self.sel else                     # тянут — её; иначе та,
                    next((c for c in self.b.hand if c.uid == self.hv.hit(self.mouse)), None)   # что под мышью
                    or (self.sel[0] if self.sel else None))
            if card is not None and card.levels:                  # уровень карты: колесо вверх — сильнее
                card.manual = True
                card.lvl = max(0, min(len(card.levels) - 1, card.lvl + (1 if ev.y > 0 else -1)))
                if self.sel and self.sel[0] is card:
                    self.hand_picks.clear()
                    self.sel = (card, self.sel[1])
            return
        elif ev.type == pygame.MOUSEBUTTONDOWN and self.inspect is not None and self.inspect.pinned:
            if self.inspect.click(ev.pos, ev.button):        # созданная карта — открыть; ПКМ — назад
                return
            if not self.inspect.contains(ev.pos):            # клик мимо — закрыть чтение
                self.inspect = None
            return
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3 and (self.drag or self.press):
            card = self.sel[0] if self.drag and self.sel else self.press[0] if self.press else None
            if card is None or card.d["alt"].get("target") == "none":    # нечего поворачивать (свиток) — отмена
                self.drag = False
                self.hv.drag = None
                self.press = None
                self.sel = None
                self.prayer = None
                return
            self.hv.flip(card.uid)                           # тянут — повернуть её же
            if self.drag:
                self.sel = (card, self.hv.mode(card.uid))
            return
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            self.mouse = ev.pos
            if not self.ui_hidden and ev.button == 1:
                if self.deck_pile_rect is not None and self.deck_pile_rect.collidepoint(ev.pos):
                    self.open_pile("deck")
                    return
                if self.discard_pile_rect is not None and self.discard_pile_rect.collidepoint(ev.pos):
                    self.open_pile("discard")
                    return
            if self.end_rect.collidepoint(ev.pos) and ev.button == 1:
                self.end_turn()
                return
            uid = self.hv.hit(ev.pos)
            card = next((c for c in self.b.hand if c.uid == uid), None)
            if self.sel and not self.busy and self.sel[0].d[self.sel[1]]["target"] in M.HAND_TARGETS:
                target = self.target_at(ev.pos)
                if target is not None:
                    self.choose_hand_target(*self.sel, target)
                    return
            if card is not None and ev.button == 3:          # ПКМ — повернуть карту
                if card.d["alt"].get("target") == "none":    # простого нет (свиток Жреца) — не переворачивать
                    self.toast = ("У этой карты нет простого применения", 1.2)
                    return
                self.hv.flip(card.uid)
                if self.sel and self.sel[0] is card:
                    self.sel = (card, self.hv.mode(card.uid)) if self.b.targets(card, self.hv.mode(card.uid)) else None
                return
            if card is not None and not self.busy:
                self.press = (card, ev.button, ev.pos)
                self.press_t = 0.0
                return
            if ev.button == 3:
                self.sel = None
                self.prayer = None
                return
            if self.prayer and not self.busy:                    # Жрец: цель для свитка на статуе
                t = self.prayer_target(ev.pos)
                if t is not None:
                    self.fire(self.prayer[0], "main", t)
                elif ev.pos[1] < self.hand_area.y:
                    self.prayer = None
                    self.sel = None
                return
            if self.b.idols is not None and not self.sel and not self.busy:     # Жрец: клик по клетке — идти
                cell = self.cell_at(ev.pos)
                if cell in self.b.walk_cells():
                    self.run_job(self.b.hero_walk(cell))
                    return
            if self.pick and not self.busy:                     # кого бить с выбранной клетки
                card, mode, cell, foes = self.pick
                f = self.view.pick_unit(ev.pos, lambda v: v in foes)
                if f is None:
                    f = next((x for x in foes if x.cell == self.cell_at(ev.pos)), None)
                self.pick = None
                if f is not None:
                    self.fire(card, mode, (cell, f))
                return
            if self.sel and not self.busy:
                t = self.target_at(ev.pos)
                if t is None and not self.shot_pick and ev.pos[1] < self.hand_area.y:
                    t = self.b.auto_target(*self.sel)
                if t is not None and not self.ask_pick(*self.sel, t):
                    self.fire(*self.sel, t)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            self.mouse = ev.pos
            if self.inspect is not None and not self.inspect.pinned:      # отпустили после осмотра — закрыть
                self.inspect = None
                self.press = None
                return
            if self.drag and self.sel:                       # отпустили тянутую карту — только тут она играется
                card, mode = self.sel
                if card.d[mode]["target"] in M.HAND_TARGETS and self.b.targets(card, mode):
                    target = self.target_at(ev.pos)
                    self.drag = False
                    self.hv.drag = None
                    if target is not None:
                        self.choose_hand_target(card, mode, target)
                    self.press = None
                    return
                if not self.b.targets(card, mode):
                    self.toast = (self.unplayable_reason(card, mode), 1.4)
                elif card.d[mode]["target"] == "self" and self.b.targets(card, mode) == [self.b.card_actor(card)]:
                    if ev.pos[1] < self.hand_area.y:
                        self.fire(card, mode, self.b.card_actor(card))
                else:
                    t = self.target_at(ev.pos)
                    if t is None and ev.pos[1] < self.hand_area.y:      # атаку просто разыграли — ближайшему
                        t = self.b.auto_target(card, mode)
                    if self.ask_pick(card, mode, t):
                        self.drag = False
                        self.hv.drag = None
                        return
                    if t is not None:
                        self.fire(card, mode, t)
                self.drag = False
                self.hv.drag = None
                if self.sel and self.sel[0] is card:
                    self.sel = None
                    self.shot_pick = None
            elif self.press:                                 # клик: выбрать карту, цель — следующим кликом
                card, button, _ = self.press
                if self.sel and self.sel[0] is card:
                    self.sel = None
                else:
                    self.select(card, self.hv.mode(card.uid))
            self.press = None
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):          # Shift — закрепить чтение и показать все теги
                if self.inspect is not None:
                    self.inspect.pinned = True
                    self.inspect.mouse = self.mouse
                    self.press = None
                elif not self.drag:
                    uid = self.hv.hit(self.mouse)
                    card = next((c for c in self.b.hand if c.uid == uid), None)
                    if card is not None:
                        sp = self.hv.sprites.get(uid)
                        self.inspect = Inspector(card, sp.x if sp else None, self.state_of(card), pinned=True)
                        self.inspect.mouse = self.mouse
                return
            if ev.key == pygame.K_BACKSPACE and self.inspect is not None and self.inspect.back():
                return
            if ev.key == pygame.K_ESCAPE and self.inspect is not None:
                self.inspect = None
                return
            if ev.key == pygame.K_ESCAPE:
                self.sel = None
                self.pick = None
                self.prayer = None
            elif ev.key in (pygame.K_SPACE, pygame.K_e):
                self.end_turn()
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                i = ev.key - pygame.K_1
                if i < len(self.b.hand):
                    c = self.hand_order()[i]
                    if pygame.key.get_mods() & pygame.KMOD_SHIFT:       # Shift+цифра — повернуть
                        self.hv.flip(c.uid)
                    else:
                        self.select(c, self.hv.mode(c.uid))

    def prayer_target(self, pos):
        """Свиток лежит на статуе: цель под курсором среди вариантов бога (враг — по фигурке, клетка — по земле)."""
        card, st, opts = self.prayer
        units = [o for o in opts if hasattr(o, "cell")]
        if units:
            u = self.view.pick_unit(pos, lambda v: v in units, reach=8)
            if u is not None:
                return IdolCast(st, u)
        cell = self.cell_at(pos)
        if cell is None:
            return None
        if cell in opts:
            return IdolCast(st, cell)
        u = next((o for o in units if o.cell == cell), None)
        return IdolCast(st, u) if u is not None else None

    def ask_prayer(self, card, st):
        """Свиток положили на статую: без выбора — играется сразу; иначе ждём цель (подсветка — её досягаемость)."""
        opts = self.b.idols.choices(st, card.d["meaning"])
        if opts is None:
            self.fire(card, "main", IdolCast(st, None))
            return True
        if not opts:
            self.toast = (f"{st.god['name']}: некуда — нет цели в досягаемости", 1.6)
            return True
        self.prayer = (card, st, opts)
        self.sel = (card, "main")
        return True

    def ask_pick(self, card, mode, t):
        """Подошли на клетку, а рядом несколько врагов — спросить, кого бить. True — ждём клика."""
        if isinstance(t, IdolCast):                           # Жрец: цель свитка выбрана — играть
            self.fire(card, "main", t)
            return True
        if card.d[mode]["target"] == "statue" and t is not None and getattr(t, "statue", None):
            return self.ask_prayer(card, t)
        if card.d[mode]["target"] == "ballista_fire" and t is not None and not isinstance(t, BallistaShot):
            shooters = self.b.ballista_shooters(t, card.d[mode].get("range", 6))
            if len(shooters) == 1:
                self.fire(card, mode, BallistaShot(shooters[0], t))
            elif shooters:
                self.shot_pick = (card, mode, t)
                self.sel = (card, mode)
            return bool(shooters)
        if isinstance(t, tuple) and len(t) == 2 and isinstance(t[0], tuple) and t[1] is None:
            self.pick = (card, mode, t[0], self.b.reach_spots(card, mode)[t[0]])
            self.sel = (card, mode)
            self.toast = ("Рядом несколько врагов — кликните, кого бить", 2.0)
            return True
        return False

    def aim(self):
        """Цель под мышью — или, если тянут атаку над полем мимо врагов, та, кого она ударит сама.
        Возвращает (цель, сама ли)."""
        if not self.sel:
            return None, False
        t = self.target_at(self.mouse)
        if t is not None:
            return t, False
        card, mode = self.sel
        if self.drag and self.mouse[1] < self.hand_area.y:
            t = self.b.auto_target(card, mode)
            return t, t is not None
        return None, False

    def end_turn(self):
        if self.busy or self.b.result:
            return
        self.sel = None
        self.hand_picks.clear()
        self.shot_pick = None
        self.run_job(self.b.end_turn())

    # ---------- земля ----------

    def ground_hook(self, ov):
        """На пиксельной земле — только то, что лежит на ней: тени облаков, круги на воде, капканы."""
        self.life.draw_ground(ov)
        for p in self.b.traps:                           # капканы Охотницы
            r = FR(p)
            pygame.draw.circle(ov, (40, 30, 20, 220), r.center, r.w // 3)
            pygame.draw.circle(ov, (230, 200, 130, 255), r.center, r.w // 3, 3)
            for a in range(0, 360, 45):
                v = pygame.math.Vector2(1, 0).rotate(a)
                pygame.draw.line(ov, (230, 200, 130, 255), (r.centerx + v.x * r.w // 6, r.centery + v.y * r.w // 6),
                                 (r.centerx + v.x * r.w // 3, r.centery + v.y * r.w // 3), 2)

    def feet(self, u):
        """Где стоит фигурка — в клетках земли (с учётом шага)."""
        return self.view.ground_pos(u)

    def collect_idols(self, h, pulse):
        """Жрец: шаги, статуи (кольцо цвета бога), досягаемость при свитке, варианты цели, топь, тучи, нити."""
        b = self.b
        idols = b.idols
        for m in idols.mud:                                    # топь Велеса
            h.zone([m], (110, 90, 50), 90, 160, 1.5, glow=False)
        for cell, _t in idols.clouds:                          # грозовые тучи
            h.blob(P.cell_ground(cell), 0.55, 0.3, (20, 30, 60), 150)
            h.ring(P.cell_ground(cell), 0.42, (150, 190, 255), int(150 + 80 * pulse), 2, squash=0.55)
        seen = set()
        for f in b.foes():                                     # нити Мокоши
            mate = getattr(f, "bound_to", None)
            if f.ds.get("bound") and mate is not None and mate.alive and (mate.id, f.id) not in seen:
                seen.add((f.id, mate.id))
                h.line(self.feet(f), self.feet(mate), (210, 170, 240), 200, 2, dash=0.18)
        for st in idols.statues:
            col = tuple(st.god["color"])
            h.ring(self.feet(st), 0.4, col, 230, 2.2, squash=0.55)
            if st.rod:
                h.ring(self.feet(st), 2.4, (170, 210, 255), int(60 + 60 * pulse), 1.4, glow=False, squash=1.0)
        if self.prayer is not None:                            # цель свитка: досягаемость статуи и варианты
            card, st, opts = self.prayer
            col = tuple(st.god["color"])
            h.zone(idols.reach(st), col, 26, 140, 1.5, glow=False)
            for o in opts:
                if hasattr(o, "cell"):
                    h.ring(self.feet(o), 0.48, col, int(160 + 80 * pulse), 2.4, squash=0.55)
                else:
                    h.cell(o, col, 40, 170, 0.12, 1.5)
            t = self.prayer_target(self.mouse)
            if t is not None and t.tgt is not None:
                c0 = self.feet(t.tgt) if hasattr(t.tgt, "cell") else P.cell_ground(t.tgt)
                h.line(self.feet(st), c0, col, 230, 2.5)
            return
        if self.sel and self.sel[0].d[self.sel[1]].get("target") == "statue":   # свиток в руке: статуи и досягаемость
            card = self.sel[0]
            ts = b.targets(card, "main")
            hov = self.target_at(self.mouse)
            for st in ts:
                h.ring(self.feet(st), 0.55, (255, 240, 200), int(140 + 100 * pulse), 2.4, squash=0.55)
            if hov is not None and getattr(hov, "statue", None):
                h.zone(idols.reach(hov), tuple(hov.god["color"]), 30, 170, 1.5, glow=False)
            return
        if not self.busy and b.walk_left > 0:                  # шаги Жреца
            h.zone(list(b.walk_cells()), (150, 230, 170), 22, 120, 1.2, glow=False)

    def collect_hints(self, h):
        """Подсказки на поле — чётким слоем (deck/hints.py): зоны врагов, дальность и цели карты, путь, кольца."""
        b = self.b
        ms = pygame.time.get_ticks() // 33 * 33                 # подсказки обновляются 30 раз в секунду
        pulse = 0.5 + 0.5 * math.sin(ms / 180)
        hero = b.hero
        grid = self.combat.grid
        alpha = 115 if self.sel else 70
        for x in range(grid.w + 1):
            h.line((x, 0), (x, grid.h), (223, 199, 144), alpha, 1.3, glow=False)
        for y in range(grid.h + 1):
            h.line((0, y), (grid.w, y), (223, 199, 144), alpha, 1.3, glow=False)
        if self.relic_choice is not None:
            pointed = next((value for r, value in self.relic_choice_hits if r.collidepoint(self.mouse)), None)
            hot_cell = self.relic_choice_cell(pointed)
            for _, value in self.relic_choice.options:
                cell = self.relic_choice_cell(value)
                if cell is not None:
                    h.cell(cell, T.SELECT, fill=65 if cell == hot_cell else 30, width=2.5, glow=True)
        c = lambda p: P.cell_ground(p)                    # noqa: E731 — центр клетки
        self.life.collect(h)                              # тени облаков и птиц, круги на воде
        if b.idols is not None:
            self.collect_idols(h, pulse)
        seen = set()
        for f in b.foes():                                     # Связанные нити эльфа
            mate = getattr(f, "soul_link_to", None)
            if f.ds.get("soul_link") and mate is not None and mate.alive and (mate.id, f.id) not in seen:
                seen.add((f.id, mate.id))
                h.line(self.feet(f), self.feet(mate), (210, 180, 240), 220, 2, dash=0.14)
        SURF = {"poison": (120, 220, 80), "fire": (255, 130, 50), "oil": (150, 110, 50), "fog": (190, 200, 210),
                "briar": (110, 160, 70), "cracks": (210, 170, 120)}
        for pos, cell in self.combat.grid.cells.items():  # покрытия поля (docs/descent_field.md)
            col = SURF.get(cell.hazard)
            if col is None:
                continue
            h.zone([pos], col, int((50 if cell.hazard in ("poison", "fire") else 38) + 25 * pulse), 0, glow=False)
            if cell.hazard in ("poison", "fire"):
                for i in range(3):                        # пузыри / угли
                    q = (pos[0] + 0.2 + 0.3 * ((pos[0] * 7 + i * 5) % 3), pos[1] + 0.25 + 0.25 * i)
                    h.ring(q, 0.05 + 0.02 * math.sin(ms / 300 + i), col, 200, 1.2, glow=False)
            elif cell.hazard == "cracks":                 # трещина: кольца по заряду
                for i in range(b.cracks_at(pos)):
                    h.ring((pos[0] + 0.5, pos[1] + 0.5), 0.12 + 0.07 * i, col, 210, 1.4, glow=False)
        if b.env_now:                                     # природа: что случится в ход врагов
            e = b.env_now
            col = (150, 200, 255) if e["kind"] == "gust" else (255, 110, 40)
            h.zone(e["cells"], col, int(40 + 40 * pulse), 230, 2.0)
        if b.garden is not None:                          # фейные кольца эльфа — мягкая зелёная зона
            for ring in b.garden.rings:
                h.zone(list(ring["cells"]), (130, 225, 150), int(22 + 18 * pulse), 140, 1.2, glow=False)
            for wind in b.garden.winds:                    # ветреная зона: выстрелы вполсилы
                h.zone(list(wind["cells"]), (165, 215, 255), int(24 + 16 * pulse), 130, 1.4, glow=False)
            for cloud in b.garden.clouds:                  # пыльцевое облако: слабость и феи
                h.zone(list(cloud["cells"]), (225, 220, 120), int(18 + 14 * pulse), 120, 1.4, glow=False)
            if not self.ui_hidden:
                plant = next((u for rect, u in self.garden_rows if u.alive and rect.collidepoint(self.mouse)), None)
                if plant is not None:
                    h.cell(plant.cell, ELF.MINT, fill=65, width=2.3, glow=True)
        for p, _n in b.traps.items():                    # капканы Охотницы: кольцо с зубьями
            cc = c(p)
            h.ring(cc, 0.26, (235, 205, 140), 240, 2.0, glow=False, fill=90, squash=0.9)
            for a in range(0, 360, 45):
                va = math.radians(a)
                h.line((cc[0] + math.cos(va) * 0.13, cc[1] + math.sin(va) * 0.12),
                       (cc[0] + math.cos(va) * 0.26, cc[1] + math.sin(va) * 0.234), (235, 205, 140), 230, 1.5, glow=False)
        for u in self.combat.units:                       # мягкая тень и кольцо: свои — голубые, враги — красные
            if not u.alive:
                continue
            fp = self.feet(u)
            rr = 0.42 if u.boss else 0.34
            h.blob((fp[0], fp[1] + 0.02), rr * 1.05, rr * 0.5, (0, 0, 0), 150)
            if u.obj:
                continue
            col = (120, 196, 255) if u.team != ENEMY else (255, 96, 76)
            if u.boss or u.elite:
                h.ring(fp, rr + 0.08, (240, 200, 80) if u.boss else (210, 215, 225), 210, 1.4, glow=False, squash=0.5)
            h.ring(fp, rr, col, 220, 1.8, glow=False, squash=0.5)
        hov = self.view.pick_unit(self.mouse) if not self.sel and self.mouse[1] < self.hand_area.y else None
        if hov is not None and hov.alive:                 # под курсором — белое кольцо
            h.ring(self.feet(hov), 0.46 + 0.03 * math.sin(ms / 120), (255, 255, 255), 230, 2.2,
                   squash=0.55)
        for u in b.foes():                                # намерения: зоны и линии
            it = u.intent or {}
            k = it.get("kind")
            target = b.enemy_target(u)
            if k == "zone":
                h.zone(b.zone_hit_cells(it), (255, 70, 50), int(45 + 45 * pulse), 235, 2.5)
            elif k == "charge":                           # линия рывка — отмечена заранее
                h.zone(it.get("cells", []), (255, 110, 60), int(40 + 40 * pulse), 230, 2.5)
            elif k == "pull":                             # досягаемость утягивания
                h.zone(b.fire_zone(u, it), (90, 170, 255), int(18 + 16 * pulse), 150, 1.5, glow=False)
                if target is not None and b.in_fire_zone(u, it):
                    h.line(self.feet(u), self.feet(target), (120, 200, 255), 230, 3)
            elif k == "shot":                             # зона обстрела: стрелок стоит и бьёт сюда
                h.zone(b.fire_zone(u, it), (255, 160, 70), int(22 + 18 * pulse), 170, 1.5, glow=False)
                if target is not None and b.in_fire_zone(u, it):
                    h.line(self.feet(u), self.feet(target), (255, 170, 80), 230, 3)
        if b.mech == "momentum" and hero.ds["momentum"] and hero.alive:     # разгон — свечение под героем
            k = hero.ds["momentum"] / max(1, b.hero_def.get("momentum_max", 5))
            h.ring(self.feet(hero), 0.42 + 0.2 * k, (255, 180, 90), int(120 + 100 * k * pulse), 2.2, squash=0.55)
        for u in b.foes():                                # прицел стрелка — красная нить к герою
            target = b.enemy_target(u)
            if u.ds["aim"] > 1 and target is not None and target.alive:
                h.line(self.feet(u), self.feet(target), (255, 50, 50), int(110 + 140 * pulse), 3)
                h.ring(self.feet(target), 0.3, (255, 70, 70), 220, 2)
        if self.zone_t > 0:
            h.zone(getattr(self, "_zone_cells", []), (255, 200, 120), int(200 * self.zone_t / 0.6), 0)
        for cue in self.view.vfx.cues:
            if isinstance(cue, Constellation):
                alpha = cue.flash_alpha(self.view.vfx.time)
                if alpha:
                    for cell in cue.cells:
                        h.cell(cell, (173, 112, 255), fill=alpha, edge=0, inset=.035)
        if hov is not None and hov.team == ENEMY and hov.alive:     # куда дойдёт враг
            h.zone(b.paths(hov, hov.speed), (255, 130, 100), 34, 150, 1.5, glow=False)
        if self.sel:
            card, mode = self.sel
            hero = b.card_actor(card)
            if hero is None:
                return
            u = card.d[mode]
            if u["target"] in M.HAND_TARGETS:
                return
            range_cells, targets = b.range_cells(card, mode), b.targets(card, mode)
            reach_spots = b.reach_spots(card, mode) if u["target"] == "reach" else {}
            h.zone(range_cells, (255, 205, 120), 30, 170, 1.5, glow=False)   # дальность — всегда
            for t in targets:
                h.cell(t.cell if hasattr(t, "cell") else t, (255, 230, 120), 50, 210, 0.1, 2)
            if u["target"] == "self" and targets and u.get("radius_fae"):
                ops = u.get("do", ())
                conditions = u.get("if", ()) if mode == "main" else ()
                primary = b.area_ops_radius(ops, (), None, {})
                radius = b.area_ops_radius(ops, conditions, None, {"card": card})
                if radius > primary:
                    cells = set(b.c.grid.in_radius(hero.cell, radius)) & b.c.grid.cells.keys()
                    h.zone(cells, (255, 140, 60), 30, 160, 1.5)
                if primary:
                    cells = set(b.c.grid.in_radius(hero.cell, primary)) & b.c.grid.cells.keys()
                    h.zone(cells, (255, 140, 60), 70, 230, 2.5)
            if u["target"] == "reach":                    # куда можно встать рядом с врагом
                for q in reach_spots:
                    h.ring(c(q), 0.12, (120, 220, 255), 230, 2, fill=120, glow=False)
            if u["target"] == "ballista_fire":
                victim = self.shot_pick[2] if self.shot_pick else None
                shooters = (b.ballista_shooters(victim, u.get("range", 6)) if victim is not None
                            else [unit for unit in b.ballistas if unit.charge])
                for shooter in shooters:
                    h.ring(self.feet(shooter), 0.49, (255, 215, 132), 230, 2.5, squash=0.55)
                    if victim is not None:
                        h.line(self.feet(shooter), self.feet(victim), (255, 206, 115), 130, 2, glow=False)
            if self.pick:                                  # рядом несколько — кого бить?
                pp = 0.5 + 0.5 * math.sin(ms / 140)
                h.cell(self.pick[2], (120, 220, 255), 60, 240, 0.04, 3, glow=True)
                for f in self.pick[3]:
                    h.ring(self.feet(f), 0.5, (255, 120, 80), int(120 + 120 * pp), 3)
            t, auto = self.aim()
            shot_origin = t.ballista if isinstance(t, BallistaShot) else None
            if shot_origin is not None:
                t = t.victim
            spot = isinstance(t, tuple) and len(t) == 2 and isinstance(t[0], tuple)
            if spot:                                       # встать сюда: клетка и тот, кого ударит
                if t[1] is not None:
                    h.ring(self.feet(t[1]), 0.48, (255, 230, 120), 240, 3)
                t = t[0]
            if t is not None:
                p = t.cell if hasattr(t, "cell") else t
                h.cell(p, (255, 250, 210), 40, 250, 0.0, 3, glow=True)
                if auto:                                   # отпустят где угодно — ударит сюда
                    pp = 0.5 + 0.5 * math.sin(ms / 140)
                    h.ring(self.feet(t) if hasattr(t, "cell") else c(p), 0.55, (255, 120, 80), int(120 + 120 * pp), 3)
                if u["target"] == "area":                  # область удара вокруг выбранной клетки
                    h.zone([q for q in b.c.grid.in_radius(p, b.effect_radius(u)) if q in b.c.grid.cells],
                           (255, 140, 60), 70, 230, 2.5)
                elif u["target"] == "enemy" and u.get("line_fae") and b.pierces(u):
                    h.zone(b.piercing_cells(t, u.get("range", 6)), (255, 140, 60), 70, 230, 2.5)
                elif u["target"] == "ballista_place":
                    for ray, victim in b.ballista_lines(origin=p):
                        color = (255, 206, 115) if victim is not None else (165, 184, 200)
                        h.zone(ray, color, 28, 145, 1.2, glow=False)
                elif u["target"] == "ballista_fire":
                    shooters = [shot_origin] if shot_origin else b.ballista_shooters(t, u.get("range", 6))
                    for shooter in shooters:
                        h.line(self.feet(shooter), self.feet(t), (255, 206, 115), 245, 3.5)
                path = None
                if u["target"] == "cell_step":
                    path = b.paths(hero, b.move_value(u, "step", card)).get(p)
                elif u["target"] == "cell_dash":
                    path = b.dash_paths(u.get("dash", 1)).get(p)
                elif u["target"] == "reach":
                    reach = b.paths(hero, u.get("reach", 1))
                    if spot:
                        path = reach.get(p)
                    else:
                        near = [q for q in reach if cheb(q, p) <= 1]
                        if near:
                            path = reach[min(near, key=lambda q: len(reach[q]))]
                if path:
                    h.path([self.feet(hero)] + [c(q) for q in path], (170, 255, 190), 235, 3)
        elif self.hover_cell and self.combat.grid.in_bounds(self.hover_cell) and self.mouse[1] < self.hand_area.y:
            h.cell(self.hover_cell, T.AMBER, 54, 220, 0.0, 2.5)     # клетка под курсором

    # ---------- отрисовка ----------

    def refresh_damage_previews(self):
        """Обновить зелёные числа на картах в руке под текущие баффы героя."""
        if getattr(self, "_preview_sig", None) == getattr(self, "_state_sig", None):
            return
        self._preview_sig = self._state_sig
        for c in getattr(self.game.run, "deck", []):
            c.preview = None
            c.preview_cost = None
        for c in self.b.hand:
            c.preview = {"main": self.b.damage_preview(c, "main"),
                         "alt": self.b.damage_preview(c, "alt")}
            c.preview_cost = self.b.effective_cost(c)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        self._refresh_state()
        self.refresh_damage_previews()
        v = self.view
        if v._cpu_tex is None:
            v._cpu_tex = make_textures()
        self.hints.clear()
        self.collect_hints(self.hints)
        if G.is_canvas(surf):
            self._canvas_seen = True
            if self._S != surf.S:                          # окно сменило размер — лица карт под новый
                self._S = surf.S
                self.hv.cache.clear()
                self.hv.zoom = max(1.4, 330 / (CW * surf.S))    # под мышью — не меньше ~330 пикселей в ширину
            v.painter.props(self.combat)                   # декор вокруг доски (и место травы) — по рельефу
            # Заставка — один кадр, затем земля строится синхронно, пока видно название боя.
            first = self._intro_frames == 0 and not getattr(self.game, "sync_ground", False)
            self._intro_frames += 1
            if not first and self.ground.img is None:
                self.warm()                                # заодно — всё, что иначе грузилось бы посреди боя
            ground = None if first else self.ground.surface(surf, self.combat, v.painter, self.life.decal_list(),
                                                            wait=True)
            if ground is None:
                self.draw_intro(surf)
                return
            if self.shown_t is None:
                self.shown_t = self.intro_t
            surf.native.blit(ground, (0, 0))
            self.hints.draw(surf)
            surf.pixel = True                              # фигурки, трава, декор — прямо в родное разрешение,
            try:                                           # пиксели арта — ближайшие (без слоя и растяжения кадра)
                v._draw_world(surf, self)
            finally:
                surf.pixel = False
            v.vfx.draw_cpu(surf.native, v._cpu_tex, v._cpu_cache, props=v.props, scale=surf.S,
                           offset=(surf.ox, surf.oy))
        else:                                              # обычная поверхность (тесты, снимки) — всё в один кадр
            surf.fill(T.BG)
            self.life.bake(v, self.combat)
            v.draw_world(surf, self)
            self.hints.draw(Plain(surf))
            for img, r in v.unit_blits:
                surf.blit(img, r)
            v.vfx.draw_cpu(surf, v._cpu_tex, v._cpu_cache, props=v.props)
        self.draw_ui_overlay(surf)

    def draw_ui_dynamic(self, surf):
        """Поле поверх фона: цветы, фея, HP, намерения и цифры урона."""
        v = self.view
        for plant, left in self.plant_blooms:
            x, y = v.feet_pos(plant)
            img = v.scaled(v.sprite_of(plant), v.depth(plant)).copy()
            img.set_alpha(round(255 * min(1, left / .28)))
            surf.blit(img, (round(x - img.get_width() / 2), round(y - img.get_height() + 4)))
        if self.fae_flight is not None and self.fae_actor.alive:
            hero = self.fae_actor
            rect = next((r for r, unit in v.sprite_rects if unit is hero), None)
            if rect is not None:
                self.fae_flight.draw(surf, self.skin, rect, v.anim(hero).facing)
        v.icon_tips = []                                   # полоски HP и цифры урона — на чётком слое
        v._fc = self.forecast()
        for u in self.combat.units:                       # HP и состояния — видны и при скрытом интерфейсе
            if u.alive:
                self.draw_unit_hud(surf, u, v._fc)
        self.draw_intents(surf)
        self.draw_idol_intents(surf)
        v._draw_fx(surf)                                   # цифры урона — поверх табличек намерений

    def draw_ui_top(self, surf):
        """Верхние мелочи поверх руки: сброс, цепочка, глаз, подсказка, тост, чтение, мешок."""
        if self.b.pending_discard:
            self.draw_discard_choice(surf)
        self.draw_chain_show(surf)
        self.draw_eye(surf)
        if not self.ui_hidden:
            self.draw_tip(surf)
        if self.toast and not self.ui_hidden:
            T.text(surf, self.toast[0], (self.W // 2 - 140, self.H - 230), 18, (255, 200, 120), True,
                   center=True, shadow=True)
        if self.inspect is not None:                      # осмотр карты (удержание) или чтение (Shift)
            self.inspect.draw(surf, self.inspect.mouse or self.mouse)
        self.draw_help(surf)
        self.bag.draw(surf, self.game.run, self.b)
        if self.relic_choice is not None:
            self.draw_relic_choice(surf)

    def draw_ui_overlay(self, surf):
        """Интерфейс боя без земли и фигурок — для OpenGL-слоя или общей отрисовки."""
        self.draw_ui_dynamic(surf)
        if not self.ui_hidden:
            self._draw_panels(surf)
        self.draw_hand(surf)
        self.draw_ui_top(surf)

    def _blit_ui_bg(self, surf, skip=None):
        """Панели и рука — готовым фоном; карта под мышью рисуется поверх отдельно."""
        key = (self._state_sig[:-1], self.ui_hidden, self.help_open,
               len(self.b.draw_pile), len(self.b.discard), skip, self.hv.face_epoch)
        bg = self._ui_bg_surf
        if bg is None or bg.get_size() != surf.native.get_size():
            bg = self._ui_bg_surf = pygame.Surface(surf.native.get_size(), pygame.SRCALPHA)
            self._ui_bg_key = None
        if key != self._ui_bg_key:
            self._ui_bg_key = key
            bg.fill((0, 0, 0, 0))
            canvas = G.Canvas(bg)
            if not self.ui_hidden:
                self._draw_panels(canvas)
            self.draw_hand(canvas, energy=False, skip=skip, flying=False)
        surf.native.blit(bg, (0, 0))

    def draw_ui_fast(self, surf):
        self._blit_ui_bg(surf)
        self.draw_hand_energy(surf)
        self.draw_ui_dynamic(surf)
        self.draw_ui_top(surf)

    def _hand_animating(self):
        """Карты ещё выезжают/летят: рука живая, фон интерфейса пока не кэшируем."""
        if self.hv.flying:
            return True
        return any(not sp.fly and sp.age < 0.25 for sp in self.hv.sprites.values())

    def _ui_due(self):
        """Интерфейс в покое не перерисовывается; при наведении — 60 раз в секунду, в бою — каждый кадр."""
        b = self.b
        if self._ui_sig is None or self._state_sig != self._ui_sig:
            return True
        active = (b.enemy_phase or b.result is not None or self.job is not None or self.wait > 0
                  or self.inspect is not None or self.sel or self.hv.drag or self.hv.hover or self.hv.lifted
                  or self.hand_picks or self.discard_pick or self.chain_show
                  or self.relic_choice is not None or self.mouse != self._ui_mouse
                  or self._hand_animating())
        # В покое рука и панели стоят, но колба/подсказки/HP живут: дешёвый слой 60 раз в секунду.
        return self.hv.t - self._ui_t >= 1 / 60

    def draw_layers(self, world, ui, units=None, ui_static=None):
        """OpenGL: земля и фигурки — в world/units, частицы — на видеокарте, интерфейс — в ui."""
        w, h = world.get_size()
        gpu_ui = hasattr(ui, "gpu")
        ui_s = getattr(ui, "S", 1.0)
        if ui_s != self._S:
            self._S = ui_s
            self.hv.cache.clear()
            self.hv.zoom = max(1.4, 330 / (CW * ui_s))
        self.relayout(w, h)
        self._refresh_state()
        due = self._ui_due()                                # интерфейс — 60 Гц; фигурки и эффекты — каждый кадр
        self.ui_dirty = due and not gpu_ui
        v = self.view
        v.painter.props(self.combat)
        world_canvas = G.Canvas(world)
        world_canvas.set_layout(w, h)
        ground = self.ground.surface(world_canvas, self.combat, v.painter, self.life.decal_list(), wait=True)
        if ground is None:
            world.fill(T.BG)
            intro = ui if gpu_ui else G.Canvas(ui)
            with G.native(intro):
                self.draw_intro(intro)
            return
        if due:                                         # заставка ещё шла — интерфейс рисуем на первом кадре боя
            self._ui_t, self._ui_mouse = self.hv.t, self.mouse
            self._ui_sig = self._state_sig
            self.refresh_damage_previews()
            self.hints.clear()
            self.collect_hints(self.hints)
            if not gpu_ui:
                ui.fill((0, 0, 0, 0))
        v._prepare_props(self)
        decor = v._decor_surface(world.get_size())
        if ground is not self._world_src or world.get_size() != self._world_size or decor is not self._world_decor:
            world.fill(T.BG)                            # земля не меняется — не грузим мир в GL каждый кадр
            world.blit(ground, (0, 0))
            world.blit(decor, (0, 0))
            self._world_src, self._world_size, self._world_decor = ground, world.get_size(), decor
            self.world_dirty = True
        else:
            self.world_dirty = False
        # GPU-интерфейс перерисовывается каждый кадр, но это не повод замораживать фигурки:
        # покачивание, выстрелы и эффекты живут в units и должны обновляться всегда.
        skip_world = (not gpu_ui) and due and self._units_ready
        self.units_dirty = not skip_world
        if units is None:
            units = pygame.Surface(world.get_size(), pygame.SRCALPHA)
        if not skip_world:
            units.fill((0, 0, 0, 0))
            v.gl_camera = True
            v.plant_layer = True                        # трава вокруг доски уже нарисована — не рисуем её второй раз
            try:
                v._draw_world(units, self)
            finally:
                v.plant_layer = False
                self._units_ready = True
        if gpu_ui:
            skey = (self._state_sig[:-1], self.ui_hidden, self.help_open,
                    len(self.b.draw_pile), len(self.b.discard))
            if skey != self._gpu_static_key and ui_static is not None:
                self._gpu_static_key = skey
                ui_static.set_layout(w, h)
                with G.native(ui_static):
                    self._draw_panels(ui_static)
                    self.draw_hand(ui_static, energy=False, chrome=True, cards=False)
                self.ui_static_dirty = True
            else:
                self.ui_static_dirty = False
            self.ui_dirty = due
            if due:
                ui.set_layout(w, h)
                with G.native(ui):
                    self.hints.draw(ui)
                    self.draw_ui_dynamic(ui)
                    self.draw_hand_energy(ui)
                    self.draw_hand(ui, energy=False, chrome=False, cards=True)
                    self.draw_ui_top(ui)
        elif due:
            ui_canvas = G.Canvas(ui)
            ui_canvas.set_layout(w, h)
            hover = self.hv.drag or self.hv.lifted or self.hv.hover
            intro = any(not sp.fly and sp.age < 0.25 for sp in self.hv.sprites.values())
            flying = list(self.hv.flying)
            other = bool(self.inspect is not None or self.sel or self.hand_picks or self.discard_pick
                         or self.chain_show or self.relic_choice is not None or intro)
            with G.native(ui_canvas):
                if other:
                    self.hints.draw(Plain(ui_canvas))
                    self.draw_ui_overlay(ui_canvas)
                elif hover or flying:
                    self._blit_ui_bg(ui_canvas, skip=hover)
                    self.hints.draw(Plain(ui_canvas))
                    self.draw_hand_energy(ui_canvas)
                    self.draw_ui_dynamic(ui_canvas)
                    if hover:
                        self.hv.draw(ui_canvas, self.state_of, only=hover)
                    for sp in flying:
                        self.hv.draw(ui_canvas, self.state_of, only=sp.card.uid)
                    self.draw_ui_top(ui_canvas)
                else:
                    self._blit_ui_bg(ui_canvas)
                    self.hints.draw(Plain(ui_canvas))
                    self.draw_hand_energy(ui_canvas)
                    self.draw_ui_dynamic(ui_canvas)
                    self.draw_ui_top(ui_canvas)

    @property
    def vfx(self):
        return self.view.vfx

    def plane(self):
        return None

    def glow_layer(self):
        return self.view.glow_layer()

    def lab_frame(self):
        return self.view.lab_frame()

    def gpu_particles(self):
        self.view.gl_camera = True
        return self.view.gpu_particles()

    def complete_relic_choice(self, value):
        self.relic_choice = None
        self.chain_send = value
        self.chain_send_ready = True

    def resolve_player_discard(self, cards):
        current = self.job

        def job():
            yield from self.b.resolve_discard_gen(cards)
            if current is not None:
                yield from current

        self.run_job(job())

    def handle_relic_choice(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            limit = max(0, len(self.relic_choice.options) - 6)
            self.relic_choice_offset = max(0, min(limit, self.relic_choice_offset - ev.y))
            self.relic_choice_hits = []
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.complete_relic_choice(None)
            elif pygame.K_1 <= ev.key <= pygame.K_6:
                index = self.relic_choice_offset + ev.key - pygame.K_1
                if index < len(self.relic_choice.options):
                    self.complete_relic_choice(self.relic_choice.options[index][1])
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for rect, value in self.relic_choice_hits:
                if rect.collidepoint(ev.pos):
                    self.complete_relic_choice(value)
                    return
            clicked = self.cell_at(ev.pos)
            if clicked is not None:
                for _, value in self.relic_choice.options:
                    if self.relic_choice_cell(value) == clicked:
                        self.complete_relic_choice(value)
                        return

    def relic_choice_cell(self, value):
        p = getattr(value, "cell", value)
        if isinstance(p, tuple) and len(p) == 2 and all(type(x) is int for x in p) and self.b.c.grid.get(p):
            return p
        return None

    def draw_relic_choice(self, surf):
        choice = self.relic_choice
        visible = choice.options[self.relic_choice_offset:self.relic_choice_offset + 6]
        panel = pygame.Rect(self.W - 486, 128, 440, 138 + 44 * len(visible))
        T.frame(surf, panel, 248, accent=T.AMBER)
        for i, line in enumerate(T.wrap(choice.prompt, 17, panel.w - 30)):
            T.text(surf, line, (panel.x + 16, panel.y + 14 + 20 * i), 17, T.AMBER, True)
        self.relic_choice_hits = []
        if len(choice.options) > 6:
            first = self.relic_choice_offset + 1
            T.text(surf, f"{first}–{first + len(visible) - 1} из {len(choice.options)} · колесо",
                   (panel.x + 16, panel.bottom - 70), 12, T.TEXT_DIM)
        for i, (label, value) in enumerate(visible):
            rect = pygame.Rect(panel.x + 14, panel.y + 74 + 44 * i, panel.w - 28, 38)
            button(surf, rect, f"{i + 1}. {label}", self.mouse)
            self.relic_choice_hits.append((rect, value))
        decline = pygame.Rect(panel.x + 14, panel.bottom - 50, panel.w - 28, 38)
        button(surf, decline, "Пропустить (Esc)", self.mouse)
        self.relic_choice_hits.append((decline, None))
        if self.shown_t is not None and G.is_canvas(surf):  # бой проявляется из темноты заставки
            k = (self.intro_t - self.shown_t) / 0.5
            if k < 1:
                dim(surf, int(255 * (1 - k) ** 1.5))

    def warm(self):
        """Во время заставки: лица карт колоды, картинки и значки интерфейса, шрифты, спрайты — заранее,
        чтобы в бою ничего не грузилось с диска и не собиралось в первый раз (это и давало подлагивания)."""
        seen = set()
        for c in list(self.b.draw_pile) + list(self.b.hand) + list(getattr(self.game.run, "deck", [])):
            if id(c) in seen:
                continue
            seen.add(id(c))
            for st in ((True, True, False, None, False), (False, True, False, None, False),
                       (True, True, False, None, True)):
                try:
                    CF.face(c, *st, width=self.face_w(), inverted=True)
                except Exception:                          # лицо карты — не повод не начать бой
                    break
        sk = self.skin
        for name in ("corner", "edge", "fill", "portrait", "orb", "button", "ribbon", "divider", "medallion",
                     "badge", "pip_on", "pip_off"):
            sk.art(name)
        for key in list(self.INTENT_ICON.values()) + [s[1] for s in self.STATES] + ["s_shield"]:
            sk.icon(key, 24)
        for size in (11, 12, 13, 14, 15, 16, 18):
            T.font(size)
            T.font(size, True)
        for u in self.combat.units:
            for flip in (False, True):
                self.view.sprite_of(u, flip)

    def draw_intro(self, surf):
        """Заставка боя, пока строится земля: тьма, название боя, этаж."""
        sk = self.skin
        surf.native.fill((8, 7, 6))
        b = self.b
        last = getattr(self.game.run, "last_floor", False)
        tag = ("босс главы" if last else "страж лестницы") if b.fight.get("boss") else             "элита" if b.fight.get("elite") else "бой"
        seal = f" · {b.seals[0].edef.get('seal_name', 'печать')}" if getattr(b, "seals", None) else ""
        k = min(1.0, self.intro_t / 0.4)
        col = tuple(int(c * k) for c in sk.p["title"])
        sk.text(surf, b.fight["name"], (self.W // 2, self.H // 2 - 18), 40, col, center=True, title=True)
        sk.text(surf, f"Этаж {self.game.run.depth} · {tag}{seal}", (self.W // 2, self.H // 2 + 26), 17,
                tuple(int(c * k) for c in sk.p["dim"]), center=True)
        for i in range(3):                                 # три огонька — идёт
            a = 0.5 + 0.5 * math.sin(self.intro_t * 5 - i * 0.9)
            pygame.draw.circle(surf, tuple(int(c * a * k) for c in sk.p["accent"]),
                               (self.W // 2 - 16 + i * 16, self.H // 2 + 62), 3)

    def forecast(self):
        """Прогноз урона выбранной карты по врагу под курсором: {индекс юнита: (урон, добьёт)}."""
        if not self.sel:
            return None
        card, mode = self.sel
        t = self.target_at(self.mouse)
        shot_origin = t.ballista if isinstance(t, BallistaShot) else None
        if shot_origin is not None:
            t = t.victim
        hero = self.b.card_actor(card)
        if t is None or not hasattr(t, "cell") or hero is None or t is hero:
            return None
        dmg = 0
        for op in card.d[mode].get("do", []):
            if op["op"] == "damage":
                dmg += self.b.hit_value(hero, t, op["n"])
            elif op["op"] == "body_slam":
                dmg += self.b.hit_value(hero, t, hero.shield + op.get("n", 0))
            elif op["op"] == "ballista_fire":
                shooters = self.b.ballista_shooters(t, card.d[mode].get("range", 6))
                if shot_origin is not None or len(shooters) == 1:
                    dmg += self.b.ballista_damage(op, t, ballista=shot_origin or shooters[0])
        if not dmg:
            return None
        return {self.combat.units.index(t): (dmg, dmg >= t.hp + t.shield)}

    # ---------- интерфейс (deck/skin.py: свой у героя, чётко в родном разрешении) ----------

    @property
    def skin(self):
        return SK.use(getattr(self.b.run, "hero_id", "merc"))

    INTENT_ICON = {"melee": "i_melee", "shot": "i_shot", "zone": "i_zone", "block": "i_block", "aim": "i_aim",
                   "heal": "i_heal", "roar": "i_roar", "charge": "i_charge", "pull": "i_pull", "guard": "i_guard",
                   "rally": "i_rally", "veil": "i_veil", "curse": "i_curse", "hex": "i_hex", "drown": "i_drown",
                   "summon": "i_summon"}
    # состояния значками: ключ, значок, цвет, слово для словаря
    STATES = [("momentum", "s_momentum", (255, 180, 90), "Разгон"), ("strength", "s_strength", (255, 150, 90), "Мощь"),
              ("weak", "s_weak", (200, 160, 255), "Слабость"), ("vulnerable", "s_vulnerable", (255, 140, 200), "Уязвимость"),
              ("burn", "s_burn", (255, 130, 60), "Горение"), ("poison", "s_poison", (150, 230, 90), "Яд"),
              ("wet", "s_wet", (120, 180, 255), "Мокрый"), ("thorns", "s_thorns", (170, 220, 120), "Шипы"),
              ("rage", "s_rage", (255, 90, 70), "Раж"), ("frost", "s_frost", (170, 220, 255), "Мороз"),
              ("stun", "s_stun", (255, 230, 120), "Оглушение"), ("focus", "s_focus", (255, 220, 120), "Фокус"),
              ("aim", "s_mark", (255, 120, 90), "Прицел"), ("veil", "s_veil", (190, 190, 225), "Туман"),
              ("mark", "s_mark", (255, 215, 110), "Метка"),
              ("bleed", "s_bleed", (235, 70, 70), "Кровотечение"), ("counter", "s_counter", (255, 210, 150), "Контратака"),
              ("fracture", "s_fracture", (230, 190, 140), "Надлом"),
              ("evasion", "s_evasion", (190, 225, 255), "Уворот"),
              ("hunt", "s_mark", (255, 170, 90), "Преследование")]

    def intent_value(self, u, it):
        """Число на табличке медальона: урон, защита, сила…"""
        k = it.get("kind")
        if k in ("melee", "zone", "pull"):
            return self.b.intent_damage(u) or None
        if k == "shot":
            return self.b.intent_damage(u) if self.b.in_fire_zone(u, it) else "—"
        if k == "charge":
            target = self.b.enemy_target(u)
            return self.b.hit_value(u, target, it.get("dmg", 0)) if target is not None else None
        if k == "aim":
            return f"×{it.get('mult', 2)}"
        if k in ("block", "heal", "guard"):
            return it.get("n", 0)
        if k == "rally":
            return f"+{it.get('n', 1)}"
        if k in ("roar",):
            return it.get("weak", 1)
        if k in ("curse", "hex", "drown"):
            return it.get("n", 1)
        return None

    def draw_intents(self, surf):
        """Намерения — медальоны над головами: значок, число; название — над медальоном при наведении."""
        v = self.view
        sk = self.skin
        e = self.b.env_now
        if e:                                                  # природа: подпись над героем
            fx, fy = v.cam(v.feet_pos(self.b.hero))
            arrow = {(1, 0): " →", (-1, 0): " ←", (0, 1): " ↓", (0, -1): " ↑"}.get(e.get("dir"), "")
            col = (170, 215, 255) if e["kind"] == "gust" else (255, 160, 90)
            sk.text(surf, e["name"] + arrow, (fx, fy - v.unit_h(self.b.hero) - 40), 15, col, center=True, title=True)
        hov = v.pick_unit(self.mouse) if self.mouse[1] < self.hand_area.y else None
        t = self.hv.t
        for u in self.b.foes():
            it = u.intent
            fx, fy = v.cam(v.feet_pos(u))
            bar_y = fy - v.unit_h(u) - 2 - 4.5                 # верх полоски HP (draw_unit_hud)
            states = [s for s in self.state_badges(u) if s[3] != "Защита"]
            top = bar_y - (52 if states else 36)                # медальон с табличкой — над значками состояний
            if it:
                k = it["kind"]
                col = INTENT_COL.get(k, T.TEXT)
                bob = 1.5 * math.sin(t * 2 + u.id)
                sk.medallion(surf, (fx, top + bob), 20, self.INTENT_ICON.get(k, "i_melee"), col,
                             self.intent_value(u, it), t)
                if u is hov:
                    sk.text(surf, it["name"], (fx, top - 30), 15, col, center=True, title=True)
            if u is self.b.prey:                               # Метка добычи
                sk.badge(surf, (fx - 30, top + 4), 11, "s_mark", (255, 215, 110), "+3")

    def draw_unit_hud(self, surf, u, fc=None):
        """Над фигуркой: полоска здоровья (гладкая, с делениями), щит значком, состояния значками, прогноз."""
        v = self.view
        sk = self.skin
        fx, fy = v.cam(v.feet_pos(u))
        top = fy - v.unit_h(u)
        if getattr(u, "statue", None):                  # статуя Жреца: медальон намерения, без полоски
            return
        if u.obj:
            if self.b.garden is not None and getattr(u, "plant_id", None) and not self.ui_hidden:
                hot = self.hover_cell == u.cell or any(p is u and r.collidepoint(self.mouse)
                                                       for r, p in self.garden_rows)
                ELF.draw_plant(surf, sk, self.b.garden, u, fx, top, hot)
            if u.hp >= u.max_hp and u.team == 0:
                return
            r = pygame.Rect(0, 0, 40, 6)
            r.center = (fx, top + 10)
            self.hp_bar(surf, r, u.hp, u.max_hp, col=(200, 180, 150))
            if u in self.b.ballistas:
                col = (236, 205, 130) if u.charge else (150, 149, 140)
                sk.badge(surf, (fx, top - 8), 10, "s_ballista", col, f"{u.charge}/{u.charge_max}")
            return
        bw = 62 if u.boss else 52
        r = pygame.Rect(0, 0, bw, 9)
        r.center = (fx, top - 2)
        hero = u.team != ENEMY
        k = max(0.0, u.hp / max(1, u.max_hp))
        col = (90, 180, 255) if hero else T.mix((235, 70, 55), (130, 215, 90), k)
        f = (fc or {}).get(self.combat.units.index(u)) if fc else None
        self.hp_bar(surf, r, u.hp, u.max_hp, u.shield, col=col, ticks=True,
                    lost=(f[0] if f else 0), kill=bool(f and f[1]), t=self.hv.t)
        if u.shield:
            sk.badge(surf, (r.x - 9, r.centery), 9, "s_shield", (150, 190, 255), u.shield)
        states = [s for s in self.state_badges(u) if s[3] != "Защита"]
        x = fx - (len(states[:5]) - 1) * 10
        for icon, scol, n, _w in states[:5]:
            sk.badge(surf, (x, r.y - 12), 8, icon, scol, n)
            x += 20
        if f:                                                  # прогноз — справа от полоски, не под намерением
            s = "добьёт" if f[1] else f"−{f[0]}"
            sk.text(surf, s, (r.right + 6 + sk.size(s, 14, True)[0] / 2, r.centery), 14,
                    (255, 120, 90) if f[1] else (255, 230, 150), center=True, title=True)

    def draw_idol_intents(self, surf):
        """Жрец: над статуей — медальон её свитка-намерения (смысл, число); при наведении — название."""
        b = self.b
        if b.idols is None:
            return
        v = self.view
        sk = self.skin
        hov = v.pick_unit(self.mouse) if self.mouse[1] < self.hand_area.y else None
        for st in b.idols.statues:
            m, name, n = b.idols.intent_of(st)
            fx, fy = v.cam(v.feet_pos(st))
            top = fy - v.unit_h(st) - 30
            col = tuple(st.god["color"])
            sk.medallion(surf, (fx, top + 1.5 * math.sin(self.hv.t * 2 + st.id)), 14, MEANING_ICON[m], col,
                         n if n else None, self.hv.t)
            lv = b.idols.level(st)
            if lv:                                             # уровень бога — значком у медальона
                sk.badge(surf, (fx + 20, top - 12), 8, "", col)
                sk.text(surf, str(lv), (fx + 20, top - 12), 11, (255, 250, 235), center=True, title=True)
            if st is hov:
                sk.text(surf, f"{st.god['name']}: {name}", (fx, top - 28), 15, col, center=True, title=True)

    def mechanics_lines(self):
        """Короткие правила элит и боссов, которые всегда видны в шапке."""
        b = self.b
        out = []
        for u in getattr(b, "seals", []) or []:
            d = u.edef or {}
            short = d.get("seal_short") or d.get("seal_about", "")
            if short:
                out.append((f"Элита · {d.get('seal_name', 'Печать')}: {short}", False))
        short = getattr(b, "boss_rule_short", "")
        if short:
            out.append((f"Босс · {getattr(b, 'boss_rule_name', 'Босс')}: {short}", False))
        if not out:                                        # элита без печати: её главная фишка из описания
            shown = 0
            for u in b.foes():
                d = u.edef or {}
                if not (d.get("elite") or d.get("boss")):
                    continue
                text = (d.get("about_base") or d.get("about") or "").strip()
                for prefix in ("Элита.", "Босс.", "Элита:", "Босс:"):
                    if text.startswith(prefix):
                        text = text[len(prefix):].strip()
                        break
                first = text.split(".")[0].strip()
                if not first:
                    continue
                tag = "Босс" if d.get("boss") else "Элита"
                out.append((f"{tag} · {u.name}: {first}", False))
                shown += 1
                if shown >= 2:
                    break
        state = getattr(b, "boss_rule_state", "")
        name = getattr(b, "boss_rule_name", "")
        if state and name and state.startswith(name + ": "):
            state = state[len(name) + 2:]
        if state:
            out.append((f"Сейчас: {state}", True))
        return out

    def draw_mechanics(self, surf):
        """Отдельная плашка по центру сверху: главная особенность элиты/босса."""
        lines = self.mechanics_lines()
        if not lines:
            return
        sk = self.skin
        max_w = max(320, min(760, self.W - 560))
        wrapped = []
        for text, dim in lines:
            parts = T.wrap(text, 14, max_w - 36)
            wrapped.append((parts, dim))
        widths = [sk.size(p, 14, not dim)[0] for parts, dim in wrapped for p in parts]
        w = min(max_w, max(widths) + 40) if widths else max_w
        h = sum(len(parts) * 20 for parts, _ in wrapped) + 14
        r = pygame.Rect((self.W - w) // 2, 84, w, h)
        sk.panel(surf, r, 236, accent=True)
        y = r.y + 8
        for parts, dim in wrapped:
            for part in parts:
                color = (205, 180, 135) if dim else (245, 200, 110)
                sk.text(surf, part, (r.centerx, y), 14, color, center=True, title=not dim)
                y += 20

    def _draw_panels(self, surf):
        """Верх, список врагов и механика — редко меняющиеся панели: кэш на состояние боя."""
        if not (G.is_canvas(surf) and surf.identity):
            self.draw_top(surf)
            self.draw_side(surf)
            self.draw_mechanics(surf)
            return
        key = (self._state_sig[:-1], self.help_open, self.ui_hidden)
        img = self._panel_cache.get("all")
        if img is None or img[0] != key or img[1].get_size() != surf.native.get_size():
            if img is None or img[1].get_size() != surf.native.get_size():
                img = (key, pygame.Surface(surf.native.get_size(), pygame.SRCALPHA))
            else:
                img = (key, img[1])
                img[1].fill((0, 0, 0, 0))
            self.draw_top(img[1])
            self.draw_side(img[1])
            self.draw_mechanics(img[1])
            self._panel_cache["all"] = img
        src = img[1]
        w = src.get_width()
        for area in (pygame.Rect(0, 0, w, 150), pygame.Rect(w - 280, 0, 280, 330),
                     pygame.Rect(w // 2 - 390, 76, 780, 120)):
            area = area.clip(src.get_rect())
            surf.native.blit(src, area.topleft, area=area)

    def draw_top(self, surf):
        """Слева сверху — плашка этажа: название боя, ход, золото; реликвии рядом."""
        b = self.b
        sk = self.skin
        last = getattr(self.game.run, "last_floor", False)
        tag = (" · босс главы" if last else " · страж лестницы") if b.fight.get("boss") else \
            " · элита" if b.fight.get("elite") else ""
        title = f"{b.fight['name']}{tag}"
        w = max(sk.size(title, 21, True)[0], 200) + 36
        r = pygame.Rect(12, 10, min(w, self.W - 300), 68 if b.garden is not None else 60)
        sk.panel(surf, r, 228, accent=True)
        sk.text(surf, title, (r.x + 18, r.y + 7), 21, sk.p["title"], title=True)
        sk.text(surf, f"Этаж {self.game.run.depth} · ход {b.turn}", (r.x + 18, r.y + 35), 14, sk.p["dim"])
        gx = r.x + 18 + sk.size(f"Этаж {self.game.run.depth} · ход {b.turn}", 14)[0] + 18
        pygame.draw.circle(surf, (120, 84, 20), (gx + 6, r.y + 45), 7)
        pygame.draw.circle(surf, (250, 206, 92), (gx + 6, r.y + 45), 6)
        pygame.draw.circle(surf, (255, 240, 170), (gx + 4, r.y + 43), 2)
        sk.text(surf, str(self.game.run.gold), (gx + 17, r.y + 35), 14, (250, 214, 120))
        self.bag.bar(surf, self.game.run, (r.x + 6, r.bottom + 8), self.mouse, battle=self.b)   # предметы
        hr = self.help_rect
        hot = hr.collidepoint(self.mouse) or self.help_open
        sk.badge(surf, hr.center, 15, "", sk.p["accent"] if hot else (150, 130, 110))
        sk.text(surf, "?", hr.center, 20, sk.p["title"] if hot else sk.p["dim"], center=True, title=True)

    @property
    def help_rect(self):
        return pygame.Rect(self.W - 302, 20, 30, 30)

    @property
    def eye_rect(self):
        return pygame.Rect(self.W - 340, 20, 30, 30)

    def draw_eye(self, surf):
        """Значок-глаз рядом с «?»: скрыть интерфейс боя (Tab). Скрыт — глаз закрыт."""
        sk = self.skin
        r = self.eye_rect
        hot = r.collidepoint(self.mouse)
        col = sk.p["accent"] if hot else (150, 130, 110)
        ink = sk.p["title"] if hot else sk.p["dim"]
        key = (self.ui_hidden, hot, tuple(ink), tuple(col), sk.id)
        img = _EYE_CACHE.get(key)
        if img is None:
            img = pygame.Surface((36, 36), pygame.SRCALPHA)
            cv = G.Canvas(img)
            cv.set_layout(36, 36)
            sk.badge(cv, (18, 18), 15, "", col)
            pts_top = [(9 + i, 18 - round(5 * math.sin(math.pi * i / 18))) for i in range(19)]
            pygame.draw.lines(cv, ink, False, pts_top, 2)
            if self.ui_hidden:
                for dx in (-5, 0, 5):
                    pygame.draw.line(cv, ink, (18 + dx, 19), (18 + dx * 1.3, 23), 2)
            else:
                pts_bot = [(9 + i, 18 + round(5 * math.sin(math.pi * i / 18))) for i in range(19)]
                pygame.draw.lines(cv, ink, False, pts_bot, 2)
                pygame.draw.circle(cv, ink, (18, 18), 3)
            if len(_EYE_CACHE) > 24:
                _EYE_CACHE.clear()
            _EYE_CACHE[key] = img
        surf.blit(img, (r.centerx - 18, r.centery - 18))
        if hot:
            sk.text(surf, "Показать интерфейс (Tab)" if self.ui_hidden else "Скрыть интерфейс (Tab)",
                    (r.centerx, r.bottom + 12), 13, sk.p["text"], center=True)

    def toggle_ui(self):
        from ui import settings
        self.ui_hidden = not self.ui_hidden
        settings.SETTINGS["descent_hide_ui"] = self.ui_hidden
        if getattr(self.game, "save_settings", True):
            settings.save()

    @property
    def log_rect(self):
        return pygame.Rect(self.W - 262 + 12, 14 + 132, 224, 20)

    def state_badges(self, u):
        """[(значок, цвет, число, слово)] — состояния фигурки."""
        ds = u.ds
        out = []
        for key, icon, col, word in self.STATES:
            n = ds.get(key, 0)
            if key == "aim":
                n = n if n > 1 else 0
            if n:
                out.append((icon, col, n if not isinstance(n, bool) else "", word))
        if u.shield:
            out.insert(0, ("s_shield", (150, 190, 255), u.shield, "Защита"))
        if u is self.b.hero and self.b.stance:
            name, _, color = M.FIELD_STANCES[self.b.stance]
            out.insert(0, (f"s_stance_{self.b.stance}", color, "", name))
        return out

    def draw_side(self, surf):
        """Панель героя: портрет, имя, здоровье, состояния значками; журнал — свёрнут (L)."""
        b = self.b
        sk = self.skin
        h = b.hero
        edge_space = 10 if b.garden is not None else 0
        r = pygame.Rect(self.W - 262, 14, 248, 156 + edge_space + (118 if self.log_open else 0))
        sk.panel(surf, r, 236, accent=True)
        pc = (r.x + (44 if edge_space else 40), r.y + 42)
        portrait_skin = HM.skin("priest") if getattr(h, "art_sprite", None) == "volkhv" else sk
        port = portrait_skin.art("portrait")
        native, S, pt = SK.ctx(surf)
        if b.mech == "fae":
            size = round(60 * S)
            img = ELF.portrait((size, size))
        else:
            img = None
        if img is None and port is not None:
            img = SK._remember(("portrait", portrait_skin.id, round(60 * S)),
                               lambda: pygame.transform.smoothscale(port, (round(60 * S), round(60 * S))))
        if img is not None:
            x, y = pt(pc)
            native.blit(img, (round(x - img.get_width() / 2), round(y - img.get_height() / 2)))
        else:
            sk.badge(surf, pc, 22, "", sk.p["accent"])
            sk.text(surf, h.name[:1], pc, 26, sk.p["title"], center=True, title=True)
        sk.text(surf, h.name, (r.x + 72, r.y + 12), 20, sk.p["title"], title=True)
        bar = pygame.Rect(r.x + 72, r.y + 40, r.w - 86, 16)          # здоровье: тёмный жёлоб, красная полоса
        self.hp_bar(surf, bar, h.hp, h.max_hp, h.shield)
        sk.text(surf, f"{max(0, h.hp)} / {h.max_hp}", bar.center, 13, (255, 244, 236), center=True)
        if b.idols is not None:                                # Жрец: уровни богов пантеона
            gl = "  ".join(f"{st.god['name']} {b.idols.level(st)}" for st in b.idols.statues)
            sk.text(surf, gl, (r.x + 72, r.y + 62), 11, sk.p["dim"], outline=False)
        if b.idols is None:
            resource = f"Жар {h.ds['heat']}" if b.mech == "heat" else f"Энергия {b.energy}/{b.max_energy}"
            sk.text(surf, resource, (r.x + 74, r.y + 63), 14, T.TEXT)
        x = r.x + 26
        y = r.y + 96
        self._state_tips = []
        states = self.state_badges(h) + [("s_power", (200, 150, 255), "", f"Сила: {c.name}") for c in b.powers]
        if b.double_attacks:
            states.insert(0, ("s_power", (255, 220, 120), b.double_attacks, "Двойной залп"))
        for icon, col, n, word in states[:8]:
            sk.badge(surf, (x, y), 13, icon, col, n)
            self._state_tips.append((pygame.Rect(x - 15, y - 15, 30, 30), word, n))
            x += 30
        lr = self.log_rect
        hot = lr.collidepoint(self.mouse)
        col = sk.p["accent"] if hot else sk.p["dim"]
        tx, ty = lr.x + 9, lr.y + 9                        # стрелка: вниз — открыт, вправо — свёрнут
        pygame.draw.polygon(surf, col, [(tx - 5, ty - 3), (tx + 5, ty - 3), (tx, ty + 3)] if self.log_open else
                            [(tx - 3, ty - 5), (tx + 3, ty), (tx - 3, ty + 5)])
        sk.text(surf, "Журнал  (L)", (lr.x + 20, lr.y), 13, col, outline=False)
        if self.log_open:
            yy = lr.bottom + 4
            lines = []
            for text, col in b.log[-14:]:
                for ln in wrap(text, 12, r.w - 30):
                    lines.append((ln, col))
            for ln, col in lines[-7:]:
                sk.text(surf, ln, (r.x + 16, yy), 12, col, outline=False)
                yy += 15

    def hp_bar(self, surf, r, hp, mx, shield=0, col=(206, 52, 44), ticks=False, lost=0, kill=False, t=0.0):
        native, S, pt = SK.ctx(surf)
        nr = pygame.Rect(*[round(v) for v in pt(r.topleft)], round(r.w * S), round(r.h * S))
        k = max(0.0, min(1.0, hp / max(1, mx)))
        key = ("hp", nr.size, round(k * 200), bool(shield), tuple(col), ticks)

        def make():
            out = pygame.Surface(nr.size, pygame.SRCALPHA)
            c = max(2, nr.h // 3)
            out.blit(SK.apply_mask(SK.vgrad(nr.w, nr.h, [(0, (12, 8, 8)), (1, (34, 22, 20))]),
                                   SK.mask(nr.size, SK.chamfer(nr.w, nr.h, c))), (0, 0))
            fw = max(0, round((nr.w - 4) * k))
            if fw > 2:
                g = SK.vgrad(fw, nr.h - 4, [(0, SK.lighter(col, 0.45)), (0.45, col), (1, SK.darker(col, 0.45))])
                out.blit(SK.apply_mask(g, SK.mask((fw, nr.h - 4), SK.chamfer(fw, nr.h - 4, max(1, c - 2)))), (2, 2))
            if ticks:                                          # деления по 10%
                for i in range(1, 10):
                    x = 2 + (nr.w - 4) * i / 10
                    pygame.draw.aaline(out, (12, 8, 6), (x, nr.h * (0.25 if i != 5 else 0.12)), (x, nr.h - 2),
                                       max(1, round(S * 0.6)))
            pts = SK.chamfer(nr.w - 1, nr.h - 1, c)
            for a_, b_ in zip(pts, pts[1:] + pts[:1]):
                pygame.draw.aaline(out, (150, 190, 255) if shield else (90, 66, 50), a_, b_, max(1, round(S)))
            return out
        native.blit(SK._remember(key, make), nr.topleft)
        if shield:                                             # щит — светлая полоса по верху
            sw = round(min(nr.w - 4, (nr.w - 4) * shield / max(1, mx)))
            pygame.draw.rect(native, (236, 242, 255), (nr.x + 2, nr.y + 1, sw, max(1, round(2 * S))))
        if lost or kill:                                       # прогноз удара — мигающий отрезок
            x1 = nr.x + 2 + (nr.w - 4) * k
            x0 = nr.x + 2 if kill else nr.x + 2 + (nr.w - 4) * max(0.0, (hp + shield - lost) / max(1, mx))
            if x1 - x0 >= 1:
                pulse = 0.55 + 0.45 * math.sin(t * 8)
                c2 = T.mix((255, 240, 160), (255, 255, 255), pulse)
                pygame.draw.rect(native, c2, (round(x0), nr.y + 2, max(2, round(x1 - x0)), nr.h - 4))

    def face_w(self, zoom=1.0):
        """Ширина лица карты в пикселях экрана: в покое или под мышью (крупно) — текст пишется в этом размере."""
        return round(CW * self._card_scale * self._S * zoom)

    def card_face(self, card, st, zoom=1.0):
        return CF.face(card, *st, width=self.face_w(zoom), inverted=True)

    def _refresh_state(self):
        """Пока бой не изменился, карты не пересчитывают цели заново каждый кадр."""
        b = self.b
        units = tuple((u.id, u.cell, u.alive, u.hp, u.shield, repr(u.intent),
                       tuple(sorted((k, v) for k, v in u.ds.items()
                                    if isinstance(v, (int, float, bool, str))))) for u in b.c.units)
        hazards = tuple(sorted((p, c.hazard) for p, c in b.c.grid.cells.items() if c.hazard))
        sig = (b.turn, b.energy, b.played, tuple(c.uid for c in b.hand), units, hazards,
               b.result is not None,
               b.hero.ds.get("heat"), b.hero.ds.get("fae"), b.hero.ds.get("momentum"),
               getattr(self.game.run, "gold", 0),
               self.sel[0].uid if self.sel else None, self.hv.hover)
        if sig != self._state_sig:
            self._state_sig = sig
            self._state_cache.clear()

    def state_of(self, c):
        hit = self._state_cache.get(c.uid)
        if hit is not None:
            return hit
        b = self.b
        sel_uid = self.sel[0].uid if self.sel else None
        hit = self._state_cache[c.uid] = (
            b.can_play(c, "main"), b.can_play(c, "alt"), c.uid in (self.hv.hover, sel_uid),
            b.hero.ds["heat"] if c.levels else None, b.lit(c))
        return hit

    def can_play_cached(self, c, mode):
        """can_play на время одного кадра: несколько панелей спрашивают одно и то же."""
        key = (c.uid, mode)
        hit = self._state_cache.get(key)
        if hit is None:
            hit = self._state_cache[key] = self.b.can_play(c, mode)
        return hit


    def hint_text(self):
        """Подсказка по текущему действию — над рукой."""
        b = self.b
        if b.result:
            return None
        if self.chain_pick:
            card, mode = self.chain_pick
            tg = card.d[mode]["target"]
            what = "клетку" if tg in ("cell_step", "cell_dash", "cell_any") else \
                "область" if tg == "area" else "цель"
            return f"Цепочка: выберите {what} для «{card.name}»"
        if self.busy:
            return "Ход врагов…" if b.enemy_phase else None
        if self.prayer:
            card, st, _ = self.prayer
            spec = SPEC[st.statue][card.d["meaning"]]
            return f"{st.god['name']} — {spec[1]}: {spec[2]} · выберите цель · ПКМ — отмена"
        if self.pick:
            return "Рядом несколько врагов — щёлкните, кого ударить"
        if self.shot_pick:
            return "Выберите баллисту для залпа · ПКМ — отмена"
        if self.sel:
            card, mode = self.sel
            tg = card.d[mode]["target"]
            if tg == "statue":
                return "Отпустите свиток на статую — наведите на статую, и видно, что сделает её бог"
            if tg == "reach":
                return "Выберите клетку, куда встать (можно зайти врагу за спину) · ПКМ — повернуть карту"
            if tg == "cell_step":
                if card.d[mode].get("allow_stay"):
                    return "Выберите клетку для шага или щёлкните по герою, чтобы остаться"
                return "Выберите клетку для шага"
            if tg == "copy_hand":
                return "Выберите карту в руке для копирования · ПКМ — отмена"
            if tg in M.HAND_TARGETS:
                need = card.d[mode].get("count", 1)
                return f"Выберите карты в руке ({len(self.hand_picks)}/{need}) · ПКМ — отмена"
            if tg == "ballista_fire":
                return "Выберите цель залпа на подсвеченной линии"
            if tg == "self":
                if self.b.ballistas and M.can_buff_ballista(card.d[mode]):
                    return "Выберите героя или баллисту для усиления"
                return "Отпустите над полем — сыграть" if self.drag else "Щёлкните по полю — сыграть"
            if self.drag:
                return "Отпустите над целью · без цели — ударит ближайшего · ПКМ — повернуть карту"
            return "Выберите цель · ПКМ — повернуть карту"
        if b.idols is not None and b.walk_left > 0:
            return f"Кликните клетку — пройти (шагов: {b.walk_left}) · тяните свиток на статую"
        if not any(self.can_play_cached(c, "main") or self.can_play_cached(c, "alt") for c in b.hand):
            return "Ходов больше нет — Space: конец хода"
        return None

    def draw_attachment_label(self, surf):
        """Названия прививок под курсором. Сами прививки рисуются на лице карты."""
        garden = getattr(self.b, "garden", None)
        uid = self.hv.hover
        grafts = garden.attachments.get(uid) if garden else None
        sp = self.hv.sprites.get(uid)
        if not grafts or sp is None:
            return
        r = self.hv.rect_of(sp)
        label = " · ".join(att["card"].name for att in grafts)
        w = T.font(13, True).size(label)[0] + 20
        x = max(6, min(r.centerx - w // 2, self.W - w - 6))
        tab = pygame.Rect(x, max(6, r.top - 29), w, 25)
        pygame.draw.rect(surf, (34, 28, 18), tab, border_radius=7)
        pygame.draw.rect(surf, self.skin.p["accent"], tab, 1, border_radius=7)
        T.text(surf, label, tab.center, 13, self.skin.p["title"], True, center=True)

    def draw_attachment_reveal(self, surf):
        """Короткий показ прививки справа — не перекрывает поле и центр."""
        if not self.attach_show:
            return
        card = self.attach_show[0]
        w = 140
        h = round(w * CF.FH / CF.FW)
        x = self.W - 24 - w
        if self.chain_show is not None:                       # цепочка занимает правый край — встаём левее
            x -= 175 + 30
        r = pygame.Rect(x, 205, w, h)
        if r.bottom > self.hand_area.y - 8:
            r.y = max(176, self.hand_area.y - 8 - h)
        T.frame(surf, r.inflate(18, 28), 245, accent=self.skin.p["accent"])
        CF.blit_card(surf, r, card, hot=True)
        T.text(surf, "Прививка", (r.centerx, r.y - 20), 12, self.skin.p["title"],
               True, center=True, shadow=True)
        T.text(surf, "сработала", (r.centerx, r.bottom + 10), 11, self.skin.p["dim"], center=True,
               shadow=True)

    def hand_order(self):
        return self.b.hand

    def _draw_hand_cached(self, surf, skip=None, flying=True):
        """Рука рисуется прямо: пять карт дешевле, чем большой прозрачный слой с ними."""
        self.hv.draw(surf, self.state_of, skip=skip, flying=flying)

    def draw_hand_energy(self, surf):
        """Колба энергии (или жар, бусы, энергия эльфа) — меняется каждый кадр, поэтому вне общего слоя руки."""
        b = self.b
        sk = self.skin
        ex, ey = 70, T.SCREEN_H - 112
        if b.mech == "heat":
            HR.heat(surf, sk, (ex, ey - 10), b.hero.ds["heat"], b.hero_def.get("overheat", 8),
                    self.shown_heat, self.hv.t)
        elif b.idols is not None:
            HR.beads(surf, sk, (ex, ey - 10), b.walk_left, b.walk_max, self.shown_steps, self.hv.t)
        elif self.elf_energy:
            ELF.draw_energy(surf, sk, ex, ey - 24, b.energy, b.max_energy,
                            fraction=self.shown_energy, t=self.hv.t)
        else:
            self.draw_energy_orb(surf, sk, (ex, ey))
            sk.text(surf, "энергия", (ex, ey - 48), 15, T.AMBER, center=True, title=True)

    def draw_hand(self, surf, energy=True, skip=None, flying=True, chrome=True, cards=True):
        b = self.b
        sk = self.skin
        if self._warm_i < len(b.hand) and self.hv.face is not None:
            card = b.hand[self._warm_i]
            st = self.state_of(card)
            self.hv.face(card, (st[0], st[1], True, st[3], st[4]), 1.4 if self._warm_zoom else 1.0)
            if not self._warm_zoom:
                self._warm_i += 1
            self._warm_zoom = not self._warm_zoom
        ex, ey = 70, T.SCREEN_H - 112                    # энергия (или жар) и стопки
        if chrome:
            sk.tray(surf, self.H - 220, self.H, alpha=68)
        if energy:
            self.draw_hand_energy(surf)
        if self.ui_hidden:                                    # скрыт интерфейс: только карты и энергия
            self.deck_pile_rect = self.discard_pile_rect = None
            if cards:
                self._draw_hand_cached(surf, skip=skip, flying=flying)
            return
        if chrome:
            self.draw_mechanic(surf, 14, ey - 168)
            self.deck_pile_rect = self.pile(surf, (60, self.H - 34), len(b.draw_pile), "колода")
            self.discard_pile_rect = self.pile(surf, (self.W - 240, self.H - 40), len(b.discard),
                                               "сброс", side=-1)
        if cards:
            self.draw_attachment_label(surf)
            self._draw_hand_cached(surf, skip=skip, flying=flying)
            self.draw_attachment_reveal(surf)
        if self.sel and self.sel[0].d[self.sel[1]]["target"] in M.HAND_TARGETS:
            target = self.target_at(self.mouse)
            native = surf.native if G.is_canvas(surf) else surf
            for card in b.targets(*self.sel):
                sprite = self.hv.sprites.get(card.uid)
                if sprite is not None:
                    rect = self.hv.rect_of(sprite).inflate(4, 4)
                    rect = surf.rect(rect) if G.is_canvas(surf) else rect
                    pygame.draw.rect(native, T.SELECT, rect,
                                     width=3 if card is target or card in self.hand_picks else 1, border_radius=8)
        if self.sel and self.sel[0].d[self.sel[1]]["target"] != "self" and self.mouse[1] < self.hand_area.y + 20:
            t, auto = self.aim()                              # без стрелки: цель видна по подсветке на поле
            ok = t is not None
            label = ("основное" if self.sel[1] == "main" else "простое") + (
                ": ближайший" if auto else ": цель" if ok else "")
            sk.text(surf, label, (self.mouse[0] + 18, self.mouse[1] + 12), 14,
                    (255, 225, 110) if ok else sk.p["dim"])
        sk.button(surf, self.end_rect, "Конец хода", self.end_rect.collidepoint(self.mouse),
                  on=not self.busy and not b.result, size=19, glow=False)

    def draw_discard_choice(self, surf):
        """Подсказка и подсветка выбранных карт для сброса (Адажио)."""
        need = min(self.b.pending_discard, len(self.b.hand))
        for c in self.discard_pick:
            sp = self.hv.sprites.get(c.uid)
            if sp is not None:
                pygame.draw.rect(surf, T.SELECT, self.hv.rect_of(sp).inflate(7, 7), 3, border_radius=8)
        text = f"Сбросьте карты: {len(self.discard_pick)}/{need} · клик по карте — выбрать"
        w = T.font(15, True).size(text)[0] + 38
        r = pygame.Rect((self.W - w) // 2, self.hand_area.top - 42, w, 36)
        T.frame(surf, r, 245, accent=T.SELECT)
        T.text(surf, text, r.center, 15, T.TEXT, True, center=True)

    def draw_chain_show(self, surf):
        """Показ карты, которую только что сыграла Цепочка: справа, не перекрывая центр."""
        c = self.chain_show
        if c is None:
            return
        dur = max(0.35, self.chain_dur)
        t = min(max(0.0, self.chain_t), dur)
        k = min(1.0, t / 0.12, max(0.0, (dur - t) / 0.18))
        if k <= 0.01:
            return
        w = round((175 + 6 * min(1.0, t / 0.16)) * (0.96 + 0.04 * k))
        h = round(w * CF.FH / CF.FW)
        cr = pygame.Rect(0, 0, w, h)
        cr.topright = (self.W - 24, 205)
        if cr.bottom > self.hand_area.y - 8:
            cr.y = max(176, self.hand_area.y - 8 - h)
        pr = pygame.Rect(cr.x - 18, cr.y - 34, cr.w + 36, cr.h + 70)
        T.frame(surf, pr, 238, accent=(130, 255, 165), fill=(18, 14, 11))
        T.text(surf, "ЦЕПОЧКА", (cr.centerx, pr.y + 8), 20, (130, 255, 170), True,
               center=True, shadow=True)
        T.text(surf, "играет сама · бесплатно", (cr.centerx, pr.bottom - 24), 13, (200, 225, 200),
               center=True, shadow=True)
        CF.blit_card(surf, cr, c, main_ok=True, alt_ok=False, hot=True, alpha=int(255 * k),
                     lit=("chain",))

    def draw_energy_orb(self, surf, sk, center):
        HR.liquid_orb(surf, sk, center, self.b.energy, self.b.max_energy, self.shown_energy, self.hv.t)

    def draw_mechanic(self, surf, x, y):
        """Особенность героя — плашкой над энергией: разгон, пассивка Охотницы, жар и перегрев."""
        b = self.b
        sk = self.skin
        ds = b.hero.ds
        lines = []
        if b.garden is not None:
            bottom = min(y + 62, self.hand_area.top - 8)
            top, self.garden_rows = ELF.draw_garden(surf, sk, b.garden, x, bottom, self.mouse, self.hover_cell)
            return top
        if b.mech == "momentum":
            mx = b.hero_def.get("momentum_max", 5)
            r = pygame.Rect(x, y, 160, 50)
            sk.panel(surf, r, 228)
            sk.text(surf, "Разгон" + (" · не гаснет" if ds["keep_mom"] else ""), (r.x + 14, r.y + 5), 15,
                    sk.p["title"], title=True)
            sk.text(surf, f"+{ds['momentum']}", (r.right - 14, r.y + 5), 15, sk.p["text"], right=True, title=True)
            sk.pips(surf, r.x + 14, r.y + 30, mx, ds["momentum"], w=(r.w - 28 - 4 * (mx - 1)) / mx, h=10, gap=4)
            return r.y
        if b.mech == "hunter":
            lines = []
            for mod, label in (("hunter_range", "Дальний выстрел"),
                               ("hunter_mark", "Метка добычи"),
                               ("hunter_quiver", "Колчан"),
                               ("hunter_chain", "Цепная реакция")):
                if b.has_mod(mod):
                    lines.append((label, sk.p["title"]))
            if b.prey is not None:
                lines.append((f"Добыча: {b.prey.name}", (255, 220, 120)))
            if ds["ranged_bonus"]:
                lines.append((f"Азарт: дальние +{ds['ranged_bonus']}", sk.p["text"]))
            if ds["focus"]:
                lines.append(("Следующий выстрел ×2", (255, 220, 120)))
            if not lines:
                lines = [("Охотница", sk.p["title"])]
        elif b.mech == "heat":
            hd = b.hero_def
            lines = [("Жар: " + ("ПЕРЕГРЕВ в конце хода!" if ds["heat"] > hd.get("overheat", 8)
                                 else f"перегрев выше {hd.get('overheat', 8)}"),
                      (255, 120, 80) if ds["heat"] > hd.get("overheat", 8) else (255, 190, 130))]
            if ds["heat_regen"]:
                lines.append((f"Сердце феникса: +{ds['heat_regen']} жара за ход", sk.p["text"]))
            if ds["heat"] <= hd.get("overheat", 8) and not ds["heat_regen"] and b.turn > 1:
                return
        if not lines:
            return
        lines = [(ln, col) for s, col in lines for ln in wrap(s, 13, 150)]   # узко: правее начинается рука
        w = max(sk.size(s, 13)[0] for s, _ in lines) + 30
        r = pygame.Rect(x, y + 50 - len(lines) * 18 - 12, w, len(lines) * 18 + 12)
        sk.panel(surf, r, 228)
        for i, (s, col) in enumerate(lines):
            sk.text(surf, s, (r.x + 14, r.y + 5 + i * 18), 14 if i == 0 else 13, col, title=i == 0)
        return r.y

    def pile(self, surf, pos, n, label, side=1):
        x, y = pos
        hit = pygame.Rect(x - 26, y - 52, 84, 76)
        bk = self.hv.back
        for k in range(min(3, max(1, n))):
            r = pygame.Rect(x - 16 + k * 2, y - 22 - k * 2, 32, 48)
            if bk is not None and n:                                   # стопка рубашкой вверх
                if G.is_canvas(surf):
                    surf.blit_hd(bk, r.center, 0, r.w / bk.get_width())
                else:
                    surf.blit(pygame.transform.smoothscale(bk, r.size), r)
                continue
            pygame.draw.rect(surf, (52, 38, 26) if n else (30, 24, 20), r, border_radius=4)
            pygame.draw.rect(surf, T.PANEL_EDGE, r, 1, border_radius=4)
        self.skin.badge(surf, (x + 24 * side, y - 6), 11, "", self.skin.p["accent"])
        self.skin.text(surf, str(n), (x + 24 * side, y - 6), 13, (255, 246, 230), center=True, title=True)
        self.skin.text(surf, label, (x + 2, y + 13), 11, self.skin.p["dim"], center=True)
        return hit

    def tip_box(self, surf, lines, anchor, width=320):
        """Подсказка в панели героя: [(текст, цвет, заголовок?)] у точки anchor."""
        sk = self.skin
        out = []
        for s, col, head in lines:
            for ln in wrap(s, 15 if head else 13, width):
                out.append((ln, col, head))
        w = max(sk.size(s, 15 if hd else 13, hd)[0] for s, _, hd in out) + 30
        h = sum(22 if hd else 17 for _, _, hd in out) + 18
        x = min(anchor[0] + 18, self.W - w - 8)
        y = max(8, anchor[1] - h - 10)
        box = pygame.Rect(x, y, w, h)
        sk.panel(surf, box, 246, cut=8)
        yy = y + 9
        for s, col, hd in out:
            sk.text(surf, s, (x + 15, yy), 15 if hd else 13, col, title=hd, outline=False)
            yy += 22 if hd else 17

    def draw_tip(self, surf):
        for r, word, n in getattr(self, "_state_tips", []):            # значок состояния героя под мышью
            if r.collidepoint(self.mouse):
                pc = next((c for c in self.b.powers if word == f"Сила: {c.name}"), None)
                info = (word, M.plain(M.power_text(pc.d["main"]["power"]))) if pc is not None else M.lookup(word)
                name, text = info if info else (word, "")
                self.tip_box(surf, [(f"{name} {n}" if n not in ("", True) else name, self.skin.p["title"], True)] +
                             ([(text, self.skin.p["text"], False)] if text else []), self.mouse, 260)
                return
        idols = self.b.idols
        if idols is not None and self.mouse[1] < self.hand_area.y:
            st, card = None, None
            if self.prayer:                                   # свиток лежит на статуе — что сделает
                card, st, _ = self.prayer
            elif self.sel and self.sel[0].d[self.sel[1]].get("target") == "statue":
                t = self.view.pick_unit(self.mouse, lambda v: getattr(v, "statue", None), reach=10)
                if t is None:                                 # или клетка статуи под мышью
                    cell = self.cell_at(self.mouse)
                    t = next((x for x in idols.statues if x.cell == cell), None)
                if t is not None:
                    st, card = t, self.sel[0]
            if st is not None:
                sk = self.skin
                col = tuple(st.god["color"])
                lines = [(t, col if head else sk.p["text"], head) for t, head in idols.cast_lines(st, card)]
                v = self.view
                x, y = v.cam(v.feet_pos(st))
                self.tip_box(surf, lines, (x + 30, y - v.unit_h(st) - 40), 360)
                return
            u = self.view.pick_unit(self.mouse)
            if u is not None and getattr(u, "statue", None) and not self.sel:
                sk = self.skin
                col = tuple(u.god["color"])
                lines = [(t, col if head else sk.p["text"], head) for t, head in idols.describe(u)]
                self.tip_box(surf, lines, self.mouse, 380)
                return
        u = self.view.pick_unit(self.mouse)
        if u in self.b.ballistas and self.mouse[1] < self.hand_area.y and not self.sel:
            sk = self.skin
            lines = [(u.name, (236, 205, 130), True),
                     (f"Прочность {u.hp}/{u.max_hp} · Заряды {u.charge}/{u.charge_max}", sk.p["text"], False),
                     ("В начале хода +1 заряд, картой +2. Для залпа выберите цель на прямой линии.",
                      sk.p["text"], False)]
            buffs = (("Мощь", u.ds["strength"]), ("Дальний урон", u.ds["ranged_bonus"]),
                     ("К следующему залпу", u.ds.get("shot_empower")), ("Удвоенные залпы", u.ds.get("double_attacks")))
            bonus = [f"{name} +{n}" for name, n in buffs if n]
            if u.ds["focus"]:
                bonus.append("Фокус")
            if u.ds.get("double_next"):
                bonus.append("Следующий залп ×2")
            if bonus:
                lines.insert(2, (" · ".join(bonus), sk.p["title"], False))
            self.tip_box(surf, lines, self.mouse, 270)
            return
        if u is None or not u.alive or u.team != ENEMY or self.sel or self.mouse[1] > self.hand_area.y:
            return
        if any(isinstance(cue, Constellation) for cue in self.view.vfx.cues):
            return
        sk = self.skin
        d = u.edef or {}
        it = u.intent or {}
        lines = [(u.name, (255, 160, 130), True),
                 (f"HP {u.hp}/{u.max_hp}" + (f", защита {u.shield}" if u.shield else "") + f", ход {u.speed} кл.",
                  sk.p["text"], False)]
        st = [f"{w.lower()} {n}" if n not in ("", True) else w.lower() for _, _, n, w in self.state_badges(u)
              if w != "Защита"]
        if st:
            lines.append((" · ".join(st), (255, 210, 150), False))
        expl = {"melee": "подойдёт и ударит, если дотянется — отойди дальше его хода или защищайся",
                "shot": "стоит и стреляет по подсвеченной зоне (дальность и обзор) — выйди из неё или "
                        "спрячься за укрытие; вне зоны он только перебегает",
                "zone": "удар по отмеченным клеткам — уйди из зоны",
                "block": "получит защиту", "aim": "займёт позицию и прицелится: следующий выстрел сильнее",
                "heal": "вылечит раненого союзника", "roar": "слабость герою рядом",
                "charge": "рывок по отмеченной линии: кто на ней — получит удар и толчок; уйди с линии",
                "pull": "утянет героя к себе (дальность и обзор, как у стрелка) и ударит",
                "guard": "защита всем своим рядом", "rally": "сила всем своим рядом",
                "veil": "уйдёт в туман: картами издали не достать, только вплотную или по области",
                "curse": "подложит «Тину» в сброс: мусорная карта, отскрести стоит 1 энергию",
                "hex": "сглаз: на следующий ход меньше карт", "drown": "утащит карты из колоды до конца боя",
                "summon": "призовёт подмогу"}.get(it.get("kind"), "")
        if it:
            lines.append((f"{it['name']} — {expl}", INTENT_COL.get(it.get("kind"), sk.p["text"]), False))
        if d.get("about"):
            lines.append((d["about"], sk.p["dim"], False))
        if d.get("boss_rule_text"):
            lines.append((d["boss_rule_text"], (245, 200, 110), False))
        if d.get("seal_about"):
            lines.append((d["seal_about"], (245, 200, 110), False))
        self.tip_box(surf, lines, self.mouse)

    def draw_help(self, surf):
        """Справка по управлению (? или H/F1)."""
        if not self.help_open:
            return
        sk = self.skin
        dim(surf, 120)
        rows = [("Сыграть карту", "тяните карту на цель и отпустите — или щёлкните карту, затем цель"),
                ("Без цели", "атака, отпущенная где угодно, бьёт ближайшего врага"),
                ("Повернуть карту", "ПКМ (и на лету, пока тянете): сверху — простое применение за 0"),
                ("Подробно", "держите карту нажатой; Shift — читать, наводя на слова"),
                ("Уровень карты", "колесо мыши над картой (Пиромантка)"),
                ("Враг", "наведите — намерение, ход и куда дойдёт"),
                ("Конец хода", "Space или кнопка справа внизу"),
                ("Намерения", "Красный — атака, синий — защита, зелёный — лечение"),
                ("Журнал", "L — развернуть в панели героя"),
                ("Предметы", "I или клик по значкам под названием боя — сумка"),
                ("Скрыть интерфейс", "Tab или глаз рядом с «?» — останутся карты, энергия, намерения, HP и состояния"),
                ("Esc", "закрыть чтение или снять выбор; выйти из боя нельзя"),
                ("Справка", "H, F1 или «?» — закрыть: любой клик, Esc")]
        r = pygame.Rect(0, 0, 720, 70 + len(rows) * 34)
        r.center = (self.W // 2, self.H // 2 - 40)
        sk.panel(surf, r, 250, accent=True)
        sk.text(surf, "Управление", (r.centerx, r.y + 26), 24, sk.p["title"], center=True, title=True)
        y = r.y + 58
        for k, v in rows:
            sk.text(surf, k, (r.x + 28, y), 15, sk.p["accent"], title=True)
            sk.text(surf, v, (r.x + 200, y + 1), 14, sk.p["text"], outline=False)
            y += 34

    def ui_event(self, ev):
        """Справка, сумка и журнал: True — событие съедено."""
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_TAB:
            self.toggle_ui()
            return True
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.eye_rect.collidepoint(ev.pos):
            self.toggle_ui()
            return True
        if not self.help_open and not self.ui_hidden and self.bag.event(ev):
            return True
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_h, pygame.K_F1):
                self.help_open = not self.help_open
                return True
            if self.help_open and ev.key == pygame.K_ESCAPE:
                self.help_open = False
                return True
            if ev.key == pygame.K_l:
                self.log_open = not self.log_open
                return True
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.help_open:
                self.help_open = False
                return True
            if self.help_rect.collidepoint(ev.pos):
                self.help_open = True
                return True
            if self.log_rect.collidepoint(ev.pos):
                self.log_open = not self.log_open
                return True
        return False

class ChoiceScreen:
    """Выбор между боями: награда (карта из 3), прозрение (1 из 2 веток), костёр."""

    def __init__(self, game, title, sub, options, on_pick, skip=None, back=None, *, relics=False, bg=None):
        self.game = game
        self.title, self.sub = title, sub
        self.options = options               # [(подпись, карта или None, значение)]
        self.on_pick = on_pick
        self.skip = skip
        self.back = back                     # снимок поля под затемнением
        self.mouse = (0, 0)
        self.rects = []
        self.skip_rect = None
        self.relics = relics
        self.bg = bg
        self.scenery = Scenery() if bg and has_layers(bg) else None

    def update(self, dt):
        if self.scenery:
            self.scenery.update(dt)

    def card_under(self):
        return next((c for (r, _), (_, c, _) in zip(self.rects, self.options) if c is not None
                     and r.collidepoint(self.mouse)), None)

    def handle(self, ev):
        if reading_event(self, ev, self.card_under):
            return
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            if self.skip:
                self.skip()
            else:
                self.game.open_pause()
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:                    # колесо над картой Пиромантки — её уровень
            CF.wheel_level(self.card_under(), ev.y)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for (r, val), (_, card, _) in zip(self.rects, self.options):
                if card is not None and r.collidepoint(ev.pos) and CF.level_at(card, r, ev.pos) is not None:
                    CF.set_level(card, CF.level_at(card, r, ev.pos))       # кружок уровня — не выбор карты
                    return
            for r, val in self.rects:
                if r.collidepoint(ev.pos):
                    self.on_pick(val)
                    return
            if self.skip_rect and self.skip_rect.collidepoint(ev.pos):
                self.skip()
            elif self.scenery:
                self.scenery.touch(ev.pos)

    def draw(self, surf):
        sw = wide_layout(surf)[0]
        if self.bg:
            self.draw_camp(surf, sw)
            return
        if self.back is not None:
            if G.is_canvas(surf):                           # кадр боя уже в родном разрешении
                surf.native.blit(self.back, (0, 0))
            else:
                surf.blit(self.back, (0, 0))
            dim(surf, 190)
        else:
            backdrop(surf, 200)
        cx = sw // 2
        T.frame(surf, pygame.Rect(24, 78, sw - 48, 96), 228, corners=False)
        T.heading(surf, self.title, (cx, 110), center=True)
        if self.sub:
            T.text(surf, self.sub, (cx, 150), 15, T.TEXT_DIM, center=True)
        n = len(self.options)
        big = any(card is not None for _, card, _ in self.options)
        tall = any("\n" in (label or "") for label, _, _ in self.options)
        k = 1.35 if sw < 1500 else 1.55
        w = int(CW * k) if big else 340 if tall or self.relics else 300
        h = int(CH * k) if big else 230 if self.relics else 110 if tall else 90
        gap = 16
        cols = max(1, min(n, (sw - 32 + gap) // (w + gap)))
        rows = (n + cols - 1) // cols
        panel_top = 188 if rows > 1 else 220
        x0 = cx - (cols * w + (cols - 1) * gap) // 2
        self.rects = []
        for i, (label, card, val) in enumerate(self.options):
            row, col = divmod(i, cols)
            r = pygame.Rect(x0 + col * (w + gap), panel_top + row * (h + gap), w, h)
            hot = r.collidepoint(self.mouse)
            if card is not None:
                draw_card(surf, r, card, hot=hot)
                T.text(surf, card.rarity_name, (r.centerx, r.bottom + 35), 12,
                       M.CARD_RARITY_COLOR.get(card.rarity, T.TEXT_DIM), center=True)
                if label:
                    nameplate = pygame.Rect(r.x, r.top - 40, r.w, 34)
                    T.frame(surf, nameplate, 244, accent=T.AMBER, corners=False)
                    T.text(surf, label, nameplate.center, 16, T.AMBER, True, center=True)
            elif self.relics:
                from .items import RARITY_COLOR, RARITY_NAME, about
                color = RARITY_COLOR.get(val.get("rarity"), T.AMBER)
                T.frame(surf, r, 245, accent=T.SELECT if hot else color,
                        fill=(60, 44, 26) if hot else (40, 30, 22))
                draw_item_icon(surf, val, (r.centerx, r.y + 49), 72)
                y = r.y + 96
                for line in T.wrap(val["name"], 19, r.w - 28, True):
                    T.text(surf, line, (r.centerx, y), 19, T.TEXT, True, center=True)
                    y += 22
                T.text(surf, RARITY_NAME.get(val.get("rarity"), "").capitalize(),
                       (r.centerx, y), 14, color, center=True)
                for i, line in enumerate(T.wrap(about(val, self.game.run), 15, r.w - 28)):
                    T.text(surf, line, (r.centerx, y + 24 + i * 19), 15, T.TEXT, center=True)
            elif "\n" in label:                              # заголовок и пояснение (дар бога)
                head, rest = label.split("\n", 1)
                hot = r.collidepoint(self.mouse)
                T.frame(surf, r, 245, accent=T.SELECT if hot else T.AMBER, fill=(60, 44, 26) if hot else (40, 30, 22))
                T.text(surf, head, (r.centerx, r.y + 22), 19, T.AMBER, True, center=True)
                for i, ln in enumerate(T.wrap(rest, 15, r.w - 30)[:4]):
                    T.text(surf, ln, (r.centerx, r.y + 50 + i * 20), 15, T.TEXT, center=True)
            else:
                button(surf, r, label, self.mouse, primary=True)
            self.rects.append((r, val))
        if self.skip:
            skip_y = min(T.SCREEN_H - 88, panel_top + rows * (h + gap) + 52)
            self.skip_rect = pygame.Rect(cx - 110, skip_y, 220, 46)
            button(surf, self.skip_rect, "Пропустить", self.mouse)
        if big:
            lv = any(card is not None and card.levels for _, card, _ in self.options)
            T.footer_hint(surf, "Shift — читать" + (" · колесо — уровень" if lv else ""), sw - 20, T.SCREEN_H - 10)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)

    def draw_camp(self, surf, width):
        run = self.game.run
        style = map_style.for_run(run)
        if self.scenery:
            self.scenery.draw(surf, self.bg, self.mouse)
        else:
            backdrop(surf, 30, self.bg, full=True)
        _stop_title(surf, style, self.title, f"Здоровье · {run.hp}/{run.max_hp}" +
                    (f"  ·  {self.sub}" if self.sub else ""))
        w = min(width - 64, 650)
        panel = pygame.Rect((width - w) // 2, T.SCREEN_H - 112, w, 88)
        T.frame(surf, panel, 237, accent=style.trim, fill=style.bottom)
        self.rects = []
        button_w = min(294, (panel.w - 36 - (len(self.options) - 1) * 14) // len(self.options))
        left = panel.centerx - (len(self.options) * (button_w + 14) - 14) // 2
        for i, (label, _, value) in enumerate(self.options):
            rect = pygame.Rect(left + i * (button_w + 14), panel.y + 20, button_w, 48)
            button(surf, rect, label, self.mouse, primary=value == "rest", accent=style.trim)
            self.rects.append((rect, value))


class GodBranchScreen:
    """Жрец: бог вырос — выбор ауры. Видно, какой бог (знак, имя, цвет), его уровень, что уже взято, и две ауры
    крупными плашками цвета бога. Клик или 1/2."""

    def __init__(self, game, god, level, options, on_pick, back=None):
        self.game = game
        self.god = god                         # словарь бога (data/deck/gods.json)
        self.level = level
        self.options = options                 # [(значение, заголовок, описание)]
        self.on_pick = on_pick
        self.back = back
        self.mouse = (0, 0)
        self.rects = []
        self.t = 0.0

    def update(self, dt):
        self.t += dt

    def handle(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.open_pause()
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, val in self.rects:
                if r.collidepoint(ev.pos):
                    self.on_pick(val)
                    return
        elif ev.type == pygame.KEYDOWN and pygame.K_1 <= ev.key <= pygame.K_9:
            i = ev.key - pygame.K_1
            if i < len(self.options):
                self.on_pick(self.options[i][0])

    def taken(self):
        from .idols import BRANCHES
        run = self.game.run
        auras = BRANCHES[self.god["id"]]["a"]
        return [auras[i][0] for k, i in run.god_picks.get(self.god["id"], []) if k == "a" and i < len(auras)]

    def draw(self, surf):
        from . import cardart
        if self.back is not None:
            if G.is_canvas(surf):
                surf.native.blit(self.back, (0, 0))
            else:
                surf.blit(self.back, (0, 0))
            dim(surf, 200)
        else:
            backdrop(surf, 205)
        sk = SK.use("priest")
        g = self.god
        col = tuple(g.get("color", (220, 200, 160)))
        cx = wide_layout(surf)[0] // 2
        # знак бога: сияние его цвета, медальон, вымпел
        pulse = 0.5 + 0.5 * math.sin(self.t * 2.2)
        glow = pygame.Surface((240, 240), pygame.SRCALPHA)
        for k in range(8):                                    # мягкое сияние: круги накладываются с прозрачностью
            ring = pygame.Surface((240, 240), pygame.SRCALPHA)
            pygame.draw.circle(ring, (*col, int(14 + 10 * pulse)), (120, 120), 62 + k * 7)
            glow.blit(ring, (0, 0))
        surf.blit(glow, (cx - 120, 150 - 120))
        sk.badge(surf, (cx, 150), 62, "", col)
        icon = cardart.icon(f"god_{g['id']}", 96)
        if icon is not None:
            surf.blit(icon, (cx - icon.get_width() // 2, 150 - icon.get_height() // 2))
        else:
            sk.text(surf, g["name"][0], (cx, 150), 56, (255, 250, 235), center=True, title=True)
        sk.text(surf, g["name"], (cx, 238), 38, col, center=True, title=True)
        sk.text(surf, g.get("title", "").capitalize(), (cx, 274), 17, sk.p["dim"], center=True)
        lv = f"Уровень {self.level}"                    # лента уровня
        w = sk.size(lv, 20, True)[0] + 60
        rr = pygame.Rect(cx - w // 2, 296, w, 34)
        sk.ribbon(surf, rr, "")
        sk.text(surf, lv, rr.center, 20, (255, 246, 220), center=True, title=True)
        sk.text(surf, f"Бог вырос: числа его действий +{self.level}. Выберите ауру — она действует в каждом бою, "
                      "пока стоит его статуя.", (cx, 350), 15, sk.p["text"], center=True)
        took = self.taken()
        if took:
            sk.text(surf, "Уже есть: " + " · ".join(took), (cx, 374), 14, col, center=True)
        # ауры — крупные плашки цвета бога
        n = len(self.options)
        pw, ph, gap = 430, 190, 50
        x0 = cx - (n * pw + (n - 1) * gap) // 2
        self.rects = []
        for i, (val, head, desc) in enumerate(self.options):
            r = pygame.Rect(x0 + i * (pw + gap), 410, pw, ph)
            hot = r.collidepoint(self.mouse)
            if hot:
                pygame.draw.rect(surf, col, r.inflate(14, 14), 4, border_radius=18)
            sk.panel(surf, r, 246, accent=True)
            band = pygame.Rect(r.x + 10, r.y + 10, r.w - 20, 50)
            bs = pygame.Surface(band.size, pygame.SRCALPHA)
            bs.fill((*col, 70 if hot else 45))
            surf.blit(bs, band.topleft)
            pygame.draw.rect(surf, col, band, 2, border_radius=6)
            name = head.split(":", 1)[-1].strip()
            sk.text(surf, name, band.center, 24, (255, 250, 235), center=True, title=True)
            sk.text(surf, "аура", (band.right - 30, band.y - 2), 11, col, center=True)
            text = desc[:1].upper() + desc[1:] + "."
            for k, ln in enumerate(sk_wrap(sk, text, 17, pw - 50)[:5]):
                sk.text(surf, ln, (r.centerx, r.y + 84 + k * 26), 17, sk.p["text"], center=True)
            key = pygame.Rect(0, 0, 34, 34)
            key.center = (r.centerx, r.bottom - 26)
            sk.badge(surf, key.center, 15, "", col if hot else (130, 120, 110))
            sk.text(surf, str(i + 1), key.center, 17, (255, 250, 235), center=True, title=True)
            self.rects.append((r, val))
        sk.text(surf, "Клик или клавиша с номером — выбрать", (cx, T.SCREEN_H - 30), 13, sk.p["dim"], center=True)


class EndScreen:
    def __init__(self, game, won, text, title=None):
        self.game = game
        self.won = won
        self.text = text
        self.title = title
        self.mouse = (0, 0)
        self.btn = pygame.Rect(0, 0, 240, 48)
        self.menu = self.btn.copy()
        self.party = isinstance(game.run, PartyRun)
        if self.party:
            portraits = [HM.skin(hid).art("party_portrait") for hid in game.run.hero_ids]
        else:
            portraits = [HM.skin(game.run.hero_id).art("portrait") or game.hero_img()]
        self.portraits = [pygame.transform.smoothscale(img, (100, 100)) for img in portraits]

    def update(self, dt):
        pass

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.open_pause()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.menu.collidepoint(ev.pos):
            self.game.new_run()
        elif (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.btn.collidepoint(ev.pos)) or \
                (ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_r)):
            run = self.game.run
            self.game.new_run()
            if self.party:
                self.game.open_party()
            elif getattr(run, "boss_rush", False):
                self.game.start_boss_rush(run.hero_id, run.variant, run.difficulty)
            else:
                self.game.open_starter(run.hero_id, run.variant, run.difficulty)

    def draw(self, surf):
        sw = wide_layout(surf)[0]
        run = self.game.run
        backdrop(surf, 112, ("act_0" if self.party else chapter_art(run, "camp") or "act_0"), full=True)
        cx = sw // 2
        T.frame(surf, pygame.Rect(cx - 374, 148, 748, 488), 244)
        self.btn.center = (cx - 130, 582)
        self.menu.center = (cx + 130, 582)
        for i, img in enumerate(self.portraits):
            x = cx + (2 * i + 1 - len(self.portraits)) * 52
            surf.blit(img, img.get_rect(center=(x, 226)))
        name = " ? ".join(HERO_NAMES[hid] for hid in run.hero_ids) if self.party else run.hero_name
        title = self.title or ("Глава пройдена!" if self.won else "Спуск завершён")
        T.heading(surf, title, (cx, 306), center=True)
        for i, line in enumerate(self.text):
            T.text(surf, line, (cx, 390 + i * 26), 17, T.TEXT_DIM, center=True)
        T.text(surf, name, (cx, 344), 18, T.TEXT, True, center=True)
        summary = (f"Этаж {run.depth} · Бои {run.fight} · Карт {len(run.deck)} · "
                   f"Прозрения {sum(c.tier for c in run.deck)} · Золото {run.gold}")
        T.text(surf, summary, (cx, 516), 17, T.AMBER, center=True)
        button(surf, self.menu, "В главное меню", self.mouse)
        button(surf, self.btn, "Новый забег  (Enter)", self.mouse, primary=True)


class PauseMenu:
    """Пауза поверх текущего экрана: продолжить, выйти из забега, выйти из игры."""

    FONT_ROWS = 4

    def __init__(self, game, options):
        self.game = game
        self.options = options                  # [(подпись, действие)]
        self.mouse = (0, 0)
        self.rects = []
        self.show_settings = False
        self.confirm_abandon = False
        self.font_offset = 0
        self.font_track = None

    def update(self, dt):
        pass

    def choose(self, key):
        if key == "settings":
            self.show_settings = True
            self.rects = []
            selected = tuple(settings.DESCENT_FONTS).index(CF.title_style())
            self.scroll_fonts(selected - self.font_offset)
        elif key == "back_settings":
            self.show_settings = False
            self.rects = []
            self.font_track = None
        elif key == "fps_limit":
            settings.cycle_fps()
            self.game.fps_changed = True
        elif key in settings.DESCENT_FONTS:
            if getattr(self.game, "save_settings", True):
                settings.put("descent_font", key)
            else:
                settings.SETTINGS["descent_font"] = key
            selected = tuple(settings.DESCENT_FONTS).index(key)
            if selected < self.font_offset or selected >= self.font_offset + self.FONT_ROWS:
                self.scroll_fonts(selected - self.font_offset)
        elif key == "resume":
            self.game.pause = None
        elif key in ("abandon", "cancel_abandon"):
            self.confirm_abandon = key == "abandon"
            self.rects = []
        elif key == "confirm_abandon":
            self.game.pause = None
            self.game.abandon_run()
        elif key == "menu":
            self.game.pause = None
            self.game.new_run()
        elif key == "quit":
            self.game.quit_requested = True

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL and self.show_settings:
            self.scroll_fonts(-ev.y)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.show_settings and self.font_track and self.font_track.collidepoint(ev.pos):
                fraction = (ev.pos[1] - self.font_track.y) / self.font_track.h
                self.scroll_fonts(round(fraction * self.font_max_offset) - self.font_offset)
                return
            for r, key in self.rects:
                if r.collidepoint(ev.pos):
                    self.choose(key)
                    return
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                self.choose("cancel_abandon" if self.confirm_abandon else "back_settings" if self.show_settings else "resume")
            elif self.show_settings and ev.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP, pygame.K_PAGEDOWN):
                self.scroll_fonts({pygame.K_UP: -1, pygame.K_DOWN: 1,
                                   pygame.K_PAGEUP: -self.FONT_ROWS, pygame.K_PAGEDOWN: self.FONT_ROWS}[ev.key])
            elif self.show_settings and ev.key in (pygame.K_f, pygame.K_LEFT, pygame.K_RIGHT):
                self.choose("fps_limit")
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                i = ev.key - pygame.K_1
                options = self.visible_options()
                if i < len(options):
                    self.choose(options[i][1])

    @property
    def font_max_offset(self):
        return max(0, len(settings.DESCENT_FONTS) - self.FONT_ROWS)

    def scroll_fonts(self, delta):
        self.font_offset = max(0, min(self.font_max_offset, self.font_offset + delta))
        self.rects = []

    def visible_options(self):
        if self.confirm_abandon:
            return [("Вернуться", "cancel_abandon"), ("Выйти из забега", "confirm_abandon")]
        if not self.show_settings:
            return self.options
        return [(name, key) for key, (name, _) in settings.DESCENT_FONTS.items()] + [("Назад · Esc", "back_settings")]

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        dim(surf, 175)
        if self.show_settings:
            self.draw_font_settings(surf, sw, sh)
            return
        w = 420
        options = self.visible_options()
        h = 104 + len(options) * 58
        box = pygame.Rect(sw // 2 - w // 2, sh // 2 - h // 2, w, h)
        T.frame(surf, box, 248, accent=T.AMBER)
        T.text(surf, "Завершить забег?" if self.confirm_abandon else "Пауза", (box.centerx, box.y + 20), 30, T.AMBER, True, center=True)
        T.text(surf, "Сохранение забега будет удалено" if self.confirm_abandon else "Esc — продолжить", (box.centerx, box.y + 56), 13, T.TEXT_DIM, center=True)
        self.rects = []
        y = box.y + 82
        for label, key in options:
            r = pygame.Rect(box.x + 28, y, box.w - 56, 46)
            button(surf, r, label, self.mouse, primary=key in ("resume", "cancel_abandon"),
                   accent=(205, 87, 67) if key in ("abandon", "confirm_abandon") else None)
            self.rects.append((r, key))
            y += 58

    def draw_font_settings(self, surf, sw, sh):
        box = pygame.Rect(0, 0, 624, 540)
        box.center = sw // 2, sh // 2
        T.frame(surf, box, 248, accent=T.AMBER)
        T.text(surf, "Настройки «Спуска»", (box.centerx, box.y + 29), 27, T.AMBER, True, center=True)
        T.text(surf, "Шрифт карт · колесо или ↑ ↓ · предел кадров — F / ← →", (box.centerx, box.y + 60),
               16, T.TEXT_DIM, center=True)
        options = list(settings.DESCENT_FONTS.items())
        self.rects = []
        for i, (style, (name, _)) in enumerate(options[self.font_offset:self.font_offset + self.FONT_ROWS]):
            r = pygame.Rect(box.x + 26, box.y + 84 + i * 76, box.w - 71, 66)
            selected = style == CF.title_style()
            accent = T.AMBER if selected or r.collidepoint(self.mouse) else T.PANEL_EDGE
            T.frame(surf, r, 245, accent=accent)
            T.text(surf, name + (" · выбран" if selected else ""), (r.x + 14, r.y + 4), 15, T.TEXT_DIM)
            with T.use_fonts(style, lambda size, bold: CF.font(size, bold, style=style)):
                T.text(surf, "Чернозёмная топь · Лунная стрела", (r.x + 15, r.y + 28), 23, T.TEXT, True)
            self.rects.append((r, style))
        self.font_track = pygame.Rect(box.right - 33, box.y + 84, 12, self.FONT_ROWS * 76 - 10)
        pygame.draw.rect(surf, (31, 23, 18), self.font_track, border_radius=5)
        thumb = self.font_track.copy()
        thumb.h = round(thumb.h * min(1, self.FONT_ROWS / len(options)))
        thumb.y += round((self.font_track.h - thumb.h) * self.font_offset / max(1, self.font_max_offset))
        pygame.draw.rect(surf, T.AMBER_DIM, thumb, border_radius=5)
        fps = pygame.Rect(box.x + 26, box.y + 400, box.w - 71, 46)
        label = f"Максимум FPS · {settings.fps_label()}"
        button(surf, fps, label, self.mouse, primary=settings.SETTINGS.get("fps_limit") != 60)
        T.text(surf, "60 · 144 · без ограничений · F / ← →", (fps.x + 12, fps.y + 44), 11, T.TEXT_DIM)
        self.rects.append((fps, "fps_limit"))
        back = pygame.Rect(box.centerx - 94, box.bottom - 58, 188, 37)
        button(surf, back, "Назад · Esc", self.mouse)
        self.rects.append((back, "back_settings"))


# ---------- карта этажа ----------

NODE_COLORS = {"battle": (200, 85, 70), "elite": (230, 150, 40), "boss": (170, 70, 210), "camp": (80, 185, 105),
               "shop": (225, 200, 80), "altar": (150, 170, 255), "chest": (235, 190, 110),
               "workshop": (190, 160, 130), "tag_altar": (185, 145, 255)}
NODE_NAMES = {"battle": "Бой", "elite": "Элита", "boss": "Страж лестницы", "camp": "Костёр", "shop": "Торговец",
              "altar": "Алтарь", "chest": "Сундук", "workshop": "Мастерская", "tag_altar": "Алтарь тегов"}
NODE_GLYPH = {"altar": "thread", "chest": "event", "workshop": "anvil", "tag_altar": "thread"}       # сундук — медальон находки карты похода
GOLD = (240, 200, 80)


_SHADES = {}


def _shade(size, dim):
    """Затемняющая накладка — одна на размер и прозрачность, а не новый Surface каждый кадр."""
    key = (size, int(dim))
    s = _SHADES.get(key)
    if s is None:
        s = pygame.Surface(size, pygame.SRCALPHA)
        s.fill((6, 8, 10, int(dim)))
        if len(_SHADES) > 4:
            _SHADES.clear()
        _SHADES[key] = s
    return s


def chapter_art(run, kind):
    """Фон главы для «Спуска»: болото/кузни, пока есть свои сцены."""
    at = run.chapter_at() if run is not None else None
    if not at:
        return None
    from ui import illustrations as IL

    chapter = at[1].get("id") or ("swamp" if at[0] == 0 else None)
    iid = f"{kind}_{chapter}"
    return iid if chapter and (has_layers(iid) or IL.has_hd(iid) or IL.has(iid)) else None


def _stop_title(surf, style, title, subtitle):
    w = min(T.SCREEN_W - 40, max(256, T.font(16).size(subtitle)[0] + 48))
    panel = pygame.Rect(20, 20, w, 76)
    T.frame(surf, panel, 227, accent=style.trim, fill=style.bottom)
    T.heading(surf, title, (panel.x + 16, panel.y + 6))
    T.text(surf, subtitle, (panel.x + 16, panel.y + 47), 15, T.TEXT)


_BACKDROP = {}


def backdrop(surf, dim=190, iid="act_0", full=False):
    """Фон: иллюстрация болота (как у карты похода), притушенная. Готовый фон кэшируется."""
    if G.is_canvas(surf):
        size = surf.native.get_size()
    else:
        size = (T.SCREEN_W, T.SCREEN_H)
    key = (iid, dim, full, size)
    base = _BACKDROP.get(key)
    if base is None:
        base = pygame.Surface(size)
        base.fill(T.BG)
        try:
            from ui import illustrations as IL
            isz = size if full else (size[0], size[0] * 2 // 3)
            img = IL.get(iid, "act", isz, hd=True)
            if img.get_size() != isz:                       # заполнить кадр без полос, сохранив пропорции
                iw, ih = img.get_size()
                k = max(isz[0] / max(1, iw), isz[1] / max(1, ih))
                nw, nh = round(iw * k), round(ih * k)
                img = pygame.transform.smoothscale(img, (nw, nh))
                base.blit(img, ((size[0] - nw) // 2, (size[1] - nh) // 2))
            else:
                base.blit(img, (0, (size[1] - img.get_height()) // 2))
        except Exception:                              # нет картинки — просто тёмный фон
            pass
        base.blit(_shade(size, dim), (0, 0))
        if len(_BACKDROP) > 6:
            _BACKDROP.clear()
        _BACKDROP[key] = base
    (surf.native if G.is_canvas(surf) else surf).blit(base, (0, 0))


def run_header(surf, run, title, sub=None, width=None):
    width = width or T.SCREEN_W
    T.text(surf, title, (24, 14), 28, T.TEXT, True)
    if sub:
        T.text(surf, sub, (26, 52), 15, T.TEXT_DIM)
    g = f"Золото: {run.gold}"
    T.text(surf, g, (width - 26 - T.font(22, True).size(g)[0], 16), 22, GOLD, True)
    hp = f"HP {run.hp}/{run.max_hp}"
    T.text(surf, hp, (width - 26 - T.font(18, True).size(hp)[0], 46), 18, (230, 120, 110), True)


class MapScreen:
    """Этаж: ряды узлов слева направо, тропы, медальоны и подписи — как на карте похода."""

    gpu_ui = False                                     # много мелких точек травления — пока CPU-холст

    def __init__(self, game):
        self.game = game
        self.bag = Bag()
        self.mouse = (0, 0)
        self.clock = 0.0
        self.pos = {}
        self.deck_rect = pygame.Rect(T.SCREEN_W - 260, T.SCREEN_H - 66, 236, 44)
        self.pack_rect = pygame.Rect(T.SCREEN_W - 260, T.SCREEN_H - 120, 236, 44)
        self.seal_rect = pygame.Rect(T.SCREEN_W - 260, T.SCREEN_H - 174, 236, 44)
        self.bag_rect = pygame.Rect(T.SCREEN_W - 520 - 12 - 220, T.SCREEN_H - 66, 220, 44)
        self.sound_rect = pygame.Rect(24, 76, 214, 28)
        self.atlas_rect = pygame.Rect(248, 76, 166, 28)
        self.toast = None
        self.W = 0
        self.rad = {}
        self.relayout(T.SCREEN_W)

    def health_text(self):
        run = self.game.run
        return f"Здоровье · {run.hp}/{run.max_hp}"

    def draw_avatar(self, surf, board, x, y):
        img = self.game.hero_img()
        bob = int(2 * math.sin(self.clock * 3))
        surf.blit(img, (max(board.left + 5, x - img.get_width() // 2), y + 10 - img.get_height() + bob))

    def camp_hint(self):
        run = self.game.run
        extra = "или прозрение карты" if run.uses_blisters else "или удалить карту"
        if run.hp >= run.max_hp:
            return "Здоровье полное · " + extra.removeprefix("или ")
        heal = min(run.max_hp - run.hp, int(run.max_hp * 0.3))
        return f"Отдохнуть (+{heal} HP) {extra}"

    def relayout(self, w):
        if w == self.W:
            return
        self.W = w
        self.deck_rect = pygame.Rect(w - 260, T.SCREEN_H - 66, 236, 44)
        self.pack_rect = pygame.Rect(w - 260, T.SCREEN_H - 120, 236, 44)
        self.seal_rect = pygame.Rect(w - 260, T.SCREEN_H - 174, 236, 44)
        self.bag_rect = pygame.Rect(w - 492, T.SCREEN_H - 66, 220, 44)
        self.board = pygame.Rect(40, 110, w - 80, 450)
        fl = self.game.run.floor
        layers = max(n["layer"] for n in fl.nodes.values()) + 1
        x0, x1, y0, y1 = 110, w - 110, self.board.y + 50, self.board.bottom - 10
        self.pos = {n["id"]: (x0 + (x1 - x0) * n["layer"] / max(1, layers - 1),
                              y0 + (y1 - y0) * (n["idx"] + 0.5) / n["count"])
                    for n in fl.nodes.values()}

    def update(self, dt):
        self.clock += dt
        if self.toast:
            self.toast = (self.toast[0], self.toast[1] - dt)
            if self.toast[1] <= 0:
                self.toast = None

    def node_at(self, pos):
        for nid, p in self.pos.items():
            if math.dist(p, pos) <= max(28, self.rad.get(nid, 28) + 3):
                return nid
        return None

    def handle(self, ev):
        if self.bag.event(ev):
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.sound_rect.collidepoint(ev.pos):
                if getattr(self.game, "sound", None) is not None:
                    self.game.sound.toggle()
                return
            if self.atlas_rect.collidepoint(ev.pos):
                self.game.open_atlas()
                return
            if self.game.run.uses_blisters and self.pack_rect.collidepoint(ev.pos):
                self.game.open_blisters()
                return
            if (self.game.run.has_unlock("seals") and getattr(self.game.run, "seals", None)
                    and self.seal_rect.collidepoint(ev.pos)):
                self.game.open_seals()
                return
            if self.deck_rect.collidepoint(ev.pos):
                self.game.show_deck()
                return
            if self.bag_rect.collidepoint(ev.pos):
                self.bag.open = True
                return
            nid = self.node_at(ev.pos)
            if nid and nid in self.game.run.floor.available():
                self.game.enter_node(nid)
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.open_pause()
            elif ev.key == pygame.K_d:
                self.game.show_deck()
            elif ev.key == pygame.K_a:
                self.game.open_atlas()
            elif ev.key == pygame.K_b and self.game.run.uses_blisters:
                self.game.open_blisters()
            elif (ev.key == pygame.K_p and self.game.run.has_unlock("seals")
                  and getattr(self.game.run, "seals", None)):
                self.game.open_seals()
            elif ev.key == pygame.K_m:
                self.toggle_res()
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                opts = sorted(self.game.run.floor.available(), key=lambda n: self.pos[n][1])
                i = ev.key - pygame.K_1
                if i < len(opts):
                    self.game.enter_node(opts[i])

    def draw(self, surf):
        from ui import map_art as MA
        self.relayout(wide_layout(surf)[0])
        w = self.W
        run = self.game.run
        fl = run.floor
        style = map_style.for_run(run)
        board = self.board
        sk = map_style.backdrop(surf, style, board)
        chapter = run.chapter_at()
        if chapter:
            _, info, floor = chapter
            title = f"{info['name']} · этаж {floor + 1} из {len(info['floors'])}"
            if run.floor_name:
                title += f" — {run.floor_name}"
        else:
            title = f"Подземелье · этаж {fl.depth}"
        hk, dk = run.scale()
        mode = f" · веха {getattr(run, 'milestone', 1)}" if not isinstance(run, PartyRun) else ""
        if getattr(run, "difficulty", "easy") == "normal":
            mode += f" · предметы {len(run.relics)}/{run.item_limit}"
        T.frame(surf, pygame.Rect(12, 6, w - 24, 65), 230, corners=False)
        T.heading(surf, title, (24, 10))
        sk.text(surf, f"Выберите путь · враги этажа: HP ×{hk:.2f}, урон ×{dk:.2f}{mode}", (26, 51), 14, sk.p["text"])
        sk.text(surf, f"Золото · {run.gold}", (w - 26, 15), 20, GOLD, title=True, right=True)
        sk.text(surf, self.health_text(), (w - 26, 46), 16, sk.p["text"], right=True)
        self.bag.bar(surf, run, (w - 40, 74), self.mouse, right=True)
        map_style.button(surf, sk, self.sound_rect, f"Звук: {audio.volume_text()} · F10", self.mouse)
        map_style.button(surf, sk, self.atlas_rect, "Атлас · A", self.mouse)
        avail = set(fl.available())
        if G.is_canvas(surf) and any(fl.nodes[nid]["type"] == "shop" for nid in avail):
            art = chapter_art(run, "shop")
            if art and has_layers(art):
                shop_layers(art, surf.native.get_size())
        visited = set(fl.path)
        rs = 1.0 if w < 1500 else 1.18
        rad = {nid: int((30 if n["type"] == "boss" else 25 if n["type"] == "elite" else 22) * rs)
               for nid, n in fl.nodes.items()}
        self.rad = rad
        self.node_bounds = {}
        if not fl.node:
            for nid in avail:
                MA.draw_trail(surf, (board.left + 28, board.centery), self.pos[nid], "open", self.clock,
                              12, rad[nid], palette=style.trail)
        for n in fl.nodes.values():
            for nxt in n["next"]:
                if n["id"] in visited and nxt in visited:
                    state = "done"
                elif n["id"] == fl.node and nxt in avail:
                    state = "open"
                else:
                    state = "future"
                MA.draw_trail(surf, self.pos[n["id"]], self.pos[nxt], state, self.clock, rad[n["id"]], rad[nxt],
                              palette=style.trail)
        hover = self.node_at(self.mouse)
        keys = {nid: i + 1 for i, nid in enumerate(sorted(avail, key=lambda n: self.pos[n][1]))}
        for n in fl.nodes.values():
            nid = n["id"]
            x, y = self.pos[nid]
            state = "here" if nid == fl.node else "open" if nid in avail else "done" if nid in visited else "future"
            col = NODE_COLORS[n["type"]]
            col = SK.mix(col, style.accent, .28)
            r = MA.draw_node(surf, (x, y), NODE_GLYPH.get(n["type"], n["type"]), col, state, self.clock,
                             palette=style.node, radius=rad[nid])
            if nid == hover and state != "future":
                pygame.draw.circle(surf, (255, 240, 200), (int(x), int(y)), r + 5, 2)
            label = n["fight"]["name"] if n.get("fight") and n["type"] != "battle" else NODE_NAMES[n["type"]]
            half_label = T.font(14, n["type"] == "boss").size(label)[0] // 2 + 22
            caption_x = min(board.right - half_label, max(board.left + half_label, x))
            MA.ribbon(surf, label, (caption_x, y + r + 5), col, n["type"] == "boss", dim=state == "future",
                      palette=style.ribbon)
            node_rect = pygame.Rect(x - r, y - r, 2 * r, 2 * r)
            ribbon_rect = pygame.Rect(caption_x - half_label, y + r + 5, 2 * half_label, 22)
            self.node_bounds[nid] = node_rect.union(ribbon_rect)
            if state == "open" and nid in keys:
                bx, by = int(x - r - 4), int(y - r - 4)
                pygame.draw.circle(surf, style.bottom, (bx, by), 11)
                pygame.draw.circle(surf, style.accent, (bx, by), 11, 2)
                T.text(surf, str(keys[nid]), (bx, by), 15, style.accent, True, center=True)
        if fl.node:
            x, y = self.pos[fl.node]
            x -= 34
        else:
            x, y = board.left + 27, board.centery
        self.draw_avatar(surf, board, x, y)
        self.draw_deck_strip(surf)
        if run.has_unlock("seals") and getattr(run, "seals", None):
            map_style.button(surf, sk, self.seal_rect, f"Печати ({len(run.seals)}) · P", self.mouse)
        if run.uses_blisters:
            map_style.button(surf, sk, self.pack_rect, f"Блистеры ({len(run.blisters)}) · B", self.mouse,
                             primary=bool(run.blisters))
            BA.blit(surf, "icon_blister", pygame.Rect(self.pack_rect.x + 9, self.pack_rect.y + 8, 28, 28))
        deck_label = (f"Альбом ({len(run.album)}) · D" if run.uses_blisters
                      else f"Колода ({len(run.deck)}) · D")
        map_style.button(surf, sk, self.deck_rect, deck_label, self.mouse, primary=True)
        limit = f"/{run.item_limit}" if getattr(run, "item_limit", None) else ""
        map_style.button(surf, sk, self.bag_rect, f"Сумка ({len(run.relics)}{limit}) · I", self.mouse)
        if hover and not self.bag.open:
            self.tip(surf, fl.nodes[hover])
        if self.toast:
            T.text(surf, self.toast[0], (w // 2, 640), 22, (255, 220, 140), True, center=True, shadow=True)
        self.bag.draw(surf, run)

    def toggle_res(self):
        """Переключить комплект моделей «Спуска»."""
        from ui import settings
        resolutions = (32, 64, 128)
        settings.SETTINGS["sprite_res"] = resolutions[(resolutions.index(model_res()) + 1) % len(resolutions)]
        if getattr(self.game, "save_settings", True):
            settings.save()
        r = model_res()
        self.toast = (f"Модели {r}×{r}", 2.0)

    def draw_deck_strip(self, surf):
        run = self.game.run
        T.frame(surf, pygame.Rect(26, 568, self.W - 52, 69), 238, corners=False)
        T.text(surf, f"Убито врагов: {run.kills} · выиграно боёв: {run.fight}",
               (44, 576), 15, T.TEXT, True, shadow=True)
        ready = [c for c in run.deck if c.growth_next()]
        ordered = sorted(ready, key=lambda c: c.insight_progress(), reverse=True)
        near = list({c.name: c for c in reversed(ordered)}.values())
        near.sort(key=lambda c: c.insight_progress(), reverse=True)
        near = near[:3]
        if near:
            T.text(surf, f"Прозрение: {M.INSIGHT_CHANCE * 100:.1f}% за применение, "
                         f"гарантия на {M.INSIGHT_PITY}-м. Ближе всего: " + ", ".join(
                f"{c.name} {('готово' if c.insight_ready() else str(c.insight_misses) + '/' + str(M.INSIGHT_PITY))}"
                for c in near), (44, 600), 14, (255, 220, 140), shadow=True)

    def tip(self, surf, n):
        run = self.game.run
        edefs = run.data["enemies"]["enemies"]
        lines = [(NODE_NAMES[n["type"]], NODE_COLORS[n["type"]])]
        if n.get("fight"):
            f = n["fight"]
            lines.append((f["name"], T.TEXT))
            counts = {}
            for e in f["enemies"]:
                counts[edefs[e]["name"]] = counts.get(edefs[e]["name"], 0) + 1
            lines += [(f"{k} ×{v}" if v > 1 else k, T.TEXT_DIM) for k, v in counts.items()]
            lo, hi = run.gold_range(n["type"])
            if run.uses_blisters:
                trophy = (" · редкий блистер" if n["type"] == "elite" else
                          " · эпический блистер" if n["type"] == "boss" else "")
                lines.append((f"Награда: {lo}–{hi} золота{trophy}", GOLD))
            else:
                lines.append((f"Награда: карта из трёх, {lo}–{hi} золота", GOLD))
            if n["type"] == "boss":
                lines.append(("После — спуск на следующий этаж и отдых", (180, 230, 180)))
        elif n["type"] == "camp":
            lines.append((self.camp_hint(), T.TEXT_DIM))
        elif n["type"] == "shop":
            lines.append(("Блистеры, предметы, лечебное зелье" if run.uses_blisters
                          else "Карты, предметы, удаление карты, лечебное зелье", T.TEXT_DIM))
        elif n["type"] in ("chest", "altar"):
            lines.append(("Предмет на выбор: 1 из 3", T.TEXT_DIM))
        elif n["type"] == "workshop":
            lines.append(("Улучшить простое применение карты: 1 из 3", T.TEXT_DIM))
        elif n["type"] == "tag_altar":
            lines.append(("Наложить тег на карту: 1 из 3 карт, 1 из 3 тегов", T.TEXT_DIM))
        lines = [(line, col) for s, col in lines for line in T.wrap(s, 15, 320)]
        w = max(T.font(15, True).size(s)[0] for s, _ in lines) + 24
        anchor = self.node_bounds[n["id"]]
        box = T.tooltip_box(anchor, (w, len(lines) * 19 + 12), pygame.Rect(12, 108, self.W - 24, T.SCREEN_H - 120))
        T.frame(surf, box, 245)
        for i, (s, col) in enumerate(lines):
            T.text(surf, s, (box.x + 10, box.y + 6 + i * 19), 15, col, i == 0)


class DeckScreen:
    """Колода сеткой — крупные карты, колесо прокручивает, под мышью карта увеличивается. Просмотр (back) или
    выбор карты (on_pick — удалить у торговца или у костра)."""

    def __init__(self, game, title, cards, back, on_pick=None, sub=None):
        self.game = game
        self.title = title
        self.sub = sub
        self.cards = cards
        self.back = back
        self.on_pick = on_pick
        self.mouse = (0, 0)
        self.rects = []
        self.scroll = 0
        self.scroll_drag = widgets.ScrollDrag()
        self.scroll_track = None
        self.W = T.SCREEN_W
        self.back_rect = pygame.Rect(T.SCREEN_W // 2 - 110, T.SCREEN_H - 60, 220, 46)

    def update(self, dt):
        pass

    def layout(self):
        k = 1.12 if self.W < 1500 else 1.3
        w, h = int(CW * k), int(CH * k)
        per = max(1, (self.W - 60) // (w + 14))
        x0 = (self.W - per * (w + 14) + 14) // 2
        rows = -(-len(self.cards) // per)
        top = 96
        view_h = T.SCREEN_H - 76 - top
        self.max_scroll = max(0, rows * (h + 16) - view_h)
        self.scroll = max(0, min(self.scroll, self.max_scroll))
        return [(pygame.Rect(x0 + (i % per) * (w + 14), top + (i // per) * (h + 16) - self.scroll, w, h), c)
                for i, c in enumerate(self.cards)]

    def card_under(self):
        return next((c for r, c in self.rects if r.collidepoint(self.mouse) and 90 < self.mouse[1] < T.SCREEN_H - 70),
                    None)

    def handle(self, ev):
        if reading_event(self, ev, self.card_under):
            return
        drag = self.scroll_drag.handle(ev, {"cards": self.scroll_track})
        if drag is not None:
            self.scroll = drag[1]
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll -= ev.y * 90
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.back_rect.collidepoint(ev.pos):
                self.back()
                return
            hb = getattr(self, "hover_big", None)
            if hb is not None and CF.level_at(hb[1], hb[0], ev.pos) is not None:   # кружок уровня — не выбор
                CF.set_level(hb[1], CF.level_at(hb[1], hb[0], ev.pos))
                return
            for r, c in self.rects:
                if r.collidepoint(ev.pos) and self.on_pick and 90 < ev.pos[1] < T.SCREEN_H - 70:
                    self.on_pick(c)
                    return
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_d):
            self.back()

    def draw(self, surf):
        self.W = wide_layout(surf)[0]
        self.back_rect.center = (self.W // 2, T.SCREEN_H - 37)
        backdrop(surf, 215)
        self.rects = self.layout()
        clip = pygame.Rect(0, 90, self.W, T.SCREEN_H - 160)
        surf.set_clip(clip)
        hover = None
        for r, c in self.rects:
            if r.bottom < clip.top or r.top > clip.bottom:
                continue
            CF.blit_card(surf, r, c)
            caption = c.rarity_name
            if self.title == "Прозрение у костра":
                caption = f"№{c.uid} · {c.insight_misses}/{M.INSIGHT_PITY} промахов"
            T.text(surf, caption, (r.centerx, r.bottom + 6), 13,
                   M.CARD_RARITY_COLOR.get(c.rarity, T.TEXT_DIM), center=True)
            if getattr(self, "reading", None) is None and r.collidepoint(self.mouse) and clip.collidepoint(self.mouse):
                hover = (r, c)
        surf.set_clip(None)
        self.hover_big = None
        if hover:                                        # под мышью — крупно, в полном разрешении
            r, c = hover
            big = pygame.Rect(0, 0, 300, round(300 * CF.FH / CF.FW))
            big.center = r.center
            big.clamp_ip(pygame.Rect(8, 8, self.W - 16, T.SCREEN_H - 16))
            self.hover_big = (big, c)
            sh = pygame.Surface(big.size, pygame.SRCALPHA)
            pygame.draw.rect(sh, (0, 0, 0, 140), sh.get_rect(), border_radius=22)
            surf.blit(sh, big.move(8, 10))
            CF.blit_card(surf, big, c, hot=self.on_pick is not None)
        T.heading(surf, self.title, (self.W // 2, 30), center=True)
        if self.sub:
            T.text(surf, self.sub, (self.W // 2, 62), 15, T.TEXT_DIM, center=True)
        self.scroll_track = T.scroll_track(surf, clip.inflate(-20, 0), self.scroll, self.max_scroll)
        T.footer_hint(surf, "Shift — читать · колесо — прокрутка", self.W - 16, T.SCREEN_H - 20)
        button(surf, self.back_rect, "Назад (Esc)", self.mouse)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)


class ChestScreen(ChoiceScreen):
    """Open a map chest, then take one of its cards."""

    def __init__(self, game, offer):
        run = game.run
        bg = chapter_art(run, "camp") or "camp_swamp"
        first = 3 if bg.endswith("_forge") else 0
        self.variant = first + run.rng.randrange(3)
        self.open_time = None
        self.chest_rect = None
        super().__init__(game, "Сундук", "", [("", card, card) for card in offer], self.take,
                         skip=game.to_map, bg=bg)

    def take(self, card):
        if self.game.run.take(card):
            self.game.to_map(f"Из сундука · {card.name}")

    def update(self, dt):
        super().update(dt)
        if self.open_time is not None:
            self.open_time = min(1.0, self.open_time + dt)

    def handle(self, ev):
        if self.open_time is not None and self.open_time >= .78:
            super().handle(ev)
        elif ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif self.open_time is None and (
            ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
            and self.chest_rect and self.chest_rect.collidepoint(ev.pos)
            or ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE)
        ):
            self.open_time = 0.0
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.open_pause()

    def draw(self, surf):
        width, height = wide_layout(surf)
        if self.scenery:
            self.scenery.draw(surf, self.bg, self.mouse, bare=True)
            dx, dy = self.scenery.ground_offset
        else:
            backdrop(surf, 40, self.bg, full=True)
            dx, dy = 0, 0
        style = map_style.for_run(self.game.run)
        time = self.open_time
        ready = time is not None and time >= .78
        hint = "Щёлкните по сундуку, чтобы открыть" if time is None else (
            "Выберите одну карту" if self.options else "Сундук пуст")
        _stop_title(surf, style, self.title, hint)
        cx, floor = round(width / 2 + dx), round(height - 114 + dy)
        chest_w = min(502, width // 2)
        closed = chest_image(self.variant, "closed", chest_w)
        opened = chest_image(self.variant, "open", chest_w)
        sprite = closed if time is None or time < .12 else opened
        chest = sprite.get_rect(midbottom=(cx, floor))
        self.chest_rect = closed.get_bounding_rect().move(chest.topleft)
        shadow = pygame.Surface((chest_w, 32), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (7, 9, 11, 116), shadow.get_rect())
        surf.blit(shadow, shadow.get_rect(center=(cx, floor - 4)))
        hinge = round(opened.get_height() * .51)
        if sprite is opened and time < .38:
            portion = (time - .12) / .26
            lid = opened.subsurface((0, 0, opened.get_width(), hinge))
            lid = pygame.transform.smoothscale(lid, (lid.get_width(), max(1, round(hinge * portion))))
            surf.blit(lid, (chest.x, chest.y + hinge - lid.get_height()))
            surf.blit(opened, (chest.x, chest.y + hinge), (0, hinge, chest.w, chest.h - hinge))
        else:
            surf.blit(sprite, chest)

        self.rects = []
        self.skip_rect = None
        if time is not None and time >= .37:
            t = min(1.0, (time - .37) / .41)
            ease = 1 - (1 - t) ** 3
            cw, ch = 192, 280
            for i, (_, card, value) in enumerate(self.options):
                slot = i - (len(self.options) - 1) / 2
                rect = pygame.Rect(0, 0, round(38 + (cw - 38) * ease), round(56 + (ch - 56) * ease))
                rect.center = (round(cx + slot * (33 + 182 * ease)),
                               round((chest.y + hinge) * (1 - ease) + (280 + 13 * abs(slot) + dy) * ease))
                CF.blit_card(surf, rect, card, hot=ready and rect.collidepoint(self.mouse),
                             alpha=round(85 + 170 * ease))
                if ready:
                    self.rects.append((rect, value))
            if not ready and t < .4:
                edge = hinge + round(chest.h * .12)
                surf.blit(opened, (chest.x, chest.y + edge), (0, edge, chest.w, chest.h - edge))
        if ready:
            self.skip_rect = pygame.Rect(width // 2 - 103, height - 78, 206, 44)
            button(surf, self.skip_rect, "Пропустить (Esc)" if self.options else "Уйти (Esc)",
                   self.mouse, accent=style.trim)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)


_PACK_CACHE = {}


def _mix_color(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _pack_art(tier, run, size):
    """Процедурный вид блистера: фольга, полоска отрыва, рубашка героя и тиснение."""
    key = (tier, run.hero_id, size)
    hit = _PACK_CACHE.get(key)
    if hit is not None:
        return hit
    w, h = max(1, size[0]), max(1, size[1])
    info = M.BLISTER_INFO[tier]
    accent = info["color"]
    body = pygame.Surface((w, h), pygame.SRCALPHA)
    dark = _mix_color((24, 20, 18), accent, .18)
    for y in range(h):
        t = y / max(1, h - 1)
        col = _mix_color(dark, _mix_color(accent, (18, 14, 20), .28), t)
        pygame.draw.line(body, col, (0, y), (w, y))
    # диагональная фольга
    for x in range(-h, w + h, max(10, w // 12)):
        pygame.draw.line(body, (*_mix_color(accent, (255, 255, 255), .55), 26),
                         (x, 0), (x - h, h), max(2, w // 60))
    # рубашка героя как крупная эмблема
    back = CF.back(run.hero_id)
    inner = pygame.Rect(round(w * .12), round(h * .27), round(w * .76), round(h * .46))
    if back is not None:
        img = pygame.transform.smoothscale(back, inner.size)
        img = img.copy()
        img.set_alpha(132)
        body.blit(img, inner)
        shade = pygame.Surface(inner.size, pygame.SRCALPHA)
        shade.fill((*accent, 72))
        body.blit(shade, inner)
    # рамка и тиснение
    pygame.draw.rect(body, (*accent, 255), (6, 6, w - 12, h - 12), max(1, w // 80), border_radius=12)
    pygame.draw.rect(body, (255, 238, 190, 120), (11, 11, w - 22, h - 22), 1, border_radius=9)
    # Рифление запаянного края входит в сам рисунок пака.
    strip = pygame.Rect(10, 9, w - 20, max(12, h // 16))
    for x in range(strip.left, strip.right, max(3, w // 50)):
        pygame.draw.line(body, accent, (x, strip.top), (x + 1, strip.bottom))
    # верхние надписи
    T.text(body, "СПУСК", (w // 2, strip.bottom + max(5, h // 55)), max(9, w // 13), (255, 232, 176),
           True, center=True, shadow=True)
    T.text(body, info["short"].upper(), (w // 2, strip.bottom + max(19, h // 24)), max(8, w // 19),
           (255, 255, 255), True, center=True, shadow=True)
    # эмблема
    cards_n = int(info.get("cards", M.BLISTER_CARDS))
    cy = round(h * .56)
    pygame.draw.circle(body, (18, 14, 16, 210), (w // 2, cy), max(12, w // 8))
    pygame.draw.circle(body, (*accent, 255), (w // 2, cy), max(12, w // 8), max(2, w // 50))
    T.text(body, str(cards_n), (w // 2, cy), max(13, w // 7), (255, 244, 210), True, center=True)
    # низ
    T.text(body, "1 КАРТА" if cards_n == 1 else f"{cards_n} КАРТЫ",
           (w // 2, h - max(14, h // 18)), max(8, w // 18), (255, 238, 190),
           True, center=True)
    T.text(body, run.hero_name, (w // 2, h - max(4, h // 40)), max(7, w // 25), (245, 225, 190),
           center=True)
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h), border_radius=max(7, w // 18))
    body.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    _PACK_CACHE[key] = body
    if len(_PACK_CACHE) > 24:
        _PACK_CACHE.clear()
    return body


def draw_blister_pack(surf, r, tier, run, hot=False, alpha=255, tear=0, direction=1, flight=0, cap_top=None,
                      seam_light=None):
    dest, body = BA.target(surf, r)
    shadow = BA.shadow((body.w, max(16, body.h // 11)))
    if alpha != 255:
        shadow = shadow.copy()
        shadow.set_alpha(alpha)
    dest.blit(shadow, shadow.get_rect(center=(body.centerx, body.bottom - 2)))
    image = BA.scaled("pack_" + tier, body.size)
    procedural = image is None
    if procedural:
        image = _pack_art(tier, run, body.size)
    if tear:
        cap_y = body.y if cap_top is None else BA.target(surf, r.move(0, cap_top - r.y))[1].y
        BA.draw_torn(dest, image, body, tear, direction, flight, cap_y, alpha, seam_light)
    else:
        if alpha < 255:
            image = image.copy()
            image.set_alpha(alpha)
        dest.blit(image, body)
    if hot and not tear:
        phase = (pygame.time.get_ticks() % 1600) / 850
        if phase < 1:
            # Две узкие грани пересекают только середину фольги.
            x = r.x + round(r.w * (.18 + .63 * phase))
            glint = pygame.Rect(x, r.y + round(r.h * .17), max(5, r.w // 12), round(r.h * .57))
            native, bounds = BA.target(surf, glint)
            film = pygame.Surface(bounds.size, pygame.SRCALPHA)
            pygame.draw.polygon(film, (255, 242, 205, 40), [(bounds.w - 1, 0), (bounds.w - 1, bounds.h // 4),
                                (1, bounds.h - 1), (0, bounds.h * 3 // 4)])
            native.blit(film, bounds)
    if alpha == 255 and not procedural:
        cards_n = int(M.BLISTER_INFO[tier].get("cards", M.BLISTER_CARDS))
        label = "1 КАРТА" if cards_n == 1 else f"{cards_n} КАРТЫ"
        T.text(surf, label, (r.centerx, r.y + round(r.h * .85)),
               max(13, r.w // 14), (255, 238, 199), True, center=True, shadow=True)


def _blister_table(surf, w, h, dim):
    if not BA.blit(surf, "bg_pack_table", pygame.Rect(0, 0, w, h)):
        backdrop(surf, dim)


def _pack_label(surf, panel, tier, hot, price=None, sold=False, affordable=True):
    info = M.BLISTER_INFO[tier]
    accent = _mix_color(info["color"], (255, 240, 211), .38)
    T.frame(surf, panel, 242 if hot else 228, accent=accent, fill=(28, 24, 26), corners=False)
    cx, y = panel.centerx, panel.y
    T.text(surf, "Тир · " + info["short"], (cx, y + 16), 18, accent, True, center=True)
    T.text(surf, "Редкость карты", (cx, y + 38), 13, T.TEXT_DIM, center=True)
    odds = [(rarity, chance) for rarity, chance in info["odds"] if chance]
    for i, (rarity, chance) in enumerate(odds):
        col = _mix_color(M.CARD_RARITY_COLOR[rarity], (255, 250, 230), .23)
        T.text(surf, f"{M.CARD_RARITY_NAME[rarity]} {chance}%", (cx, y + 57 + 18 * i), 14, col, center=True)
    lines = T.wrap(M.blister_guarantee_text(tier), 13, panel.w - 14)
    for i, line in enumerate(lines):
        T.text(surf, line, (cx, y + 135 + 18 * i), 13, T.TEXT, center=True)
    if price is not None:
        color = T.TEXT_DIM if sold else T.AMBER if affordable else (220, 145, 130)
        T.text(surf, "Продано" if sold else f"{price} золота", (cx, panel.bottom - 17), 16,
               color, True, center=True)


class ShopScreen:
    """Торговец: 3 карты (обычный) или блистеры (нормальный), предметы и зелье."""

    def __init__(self, game):
        self.game = game
        run = game.run
        self.art = chapter_art(run, "shop")
        self.scenery = Scenery() if self.art and has_layers(self.art) else None
        self.cfg = run.data["enemies"]["shop"]
        self.normal = run.uses_blisters
        self.stock = [] if self.normal else run.shop_stock()
        self.blisters = []
        if self.normal:
            self.blisters = [(tier, M.BLISTER_INFO[tier]["price"]) for tier in M.BLISTER_TIERS]
            if run.has_unlock("tag_blister") and run.blister_available("tag"):
                self.blisters.append(("tag", M.BLISTER_INFO["tag"]["price"]))
            if (run.has_unlock("rare_blister") and "rare_only" not in run.special_bought
                    and run.blister_available("rare_only")):
                self.blisters.append(("rare_only", M.BLISTER_INFO["rare_only"]["price"]))
            if (run.has_unlock("legendary_blister") and "legendary_only" not in run.special_bought
                    and run.blister_available("legendary_only")):
                self.blisters.append(("legendary_only", M.BLISTER_INFO["legendary_only"]["price"]))
        self._stock_ready = 0
        self._stock_width = None
        self.sold = set()
        self.potion = True
        self.mouse = (0, 0)
        self.rects = []
        self.pack_rects = []
        self.remove_rect = pygame.Rect(T.SCREEN_W // 2 - 480, 520, 300, 56)
        self.potion_rect = pygame.Rect(T.SCREEN_W // 2 - 150, 520, 300, 56)
        self.bag = Bag()
        offer = run.relic_offer(2, "shop") if hasattr(run, "relic_offer") else []
        lo, hi = self.cfg.get("relic_price", [110, 140])
        k = {"common": 0.8, "uncommon": 1.0, "rare": 1.35, "shop": 0.9}
        self.items = [[r, int(run.rng.randint(lo, hi) * k.get(r.get("rarity"), 1.0)),
                       pygame.Rect(T.SCREEN_W // 2 + 180, 520 + 62 * i, 300, 52)] for i, r in enumerate(offer)]
        self.leave_rect = pygame.Rect(T.SCREEN_W // 2 - 110, T.SCREEN_H - 80, 220, 50)
        self.toast = None

    def update(self, dt):
        if self.scenery:
            self.scenery.update(dt)
        if self.toast:
            self.toast = (self.toast[0], self.toast[1] - dt)
            if self.toast[1] <= 0:
                self.toast = None

    def buy(self, i):
        run = self.game.run
        if i in self.sold:
            return False
        card, price = self.stock[i]
        if run.gold < price:
            self.toast = ("Не хватает золота", 1.2)
            return False
        if run.take(card) is False:
            self.toast = ("Уникальная карта уже есть в колоде", 1.2)
            return False
        run.gold -= price
        self.sold.add(i)
        return True

    def buy_blister(self, tier):
        if tier == "tag":
            return self.buy_tag_pack()
        run = self.game.run
        if tier in self.sold:
            return False
        if tier in M.SPECIAL_BLISTER_TIERS and tier in run.special_bought:
            self.toast = ("Такой пак уже куплен за этот забег", 1.4)
            return False
        if not run.blister_available(tier):
            self.toast = ("В пуле не хватает карт для этого пака", 1.4)
            return False
        price = M.BLISTER_INFO[tier]["price"]
        if run.gold < price:
            self.toast = ("Не хватает золота", 1.2)
            return False
        run.gold -= price
        run.add_blister(tier)
        if tier in M.SPECIAL_BLISTER_TIERS and tier != "tag":
            run.special_bought.add(tier)
        self.sold.add(tier)
        self.toast = (f"Куплен {M.BLISTER_INFO[tier]['name'].lower()} · открыть на карте", 1.6)
        return True

    def _tag_pack_options(self):
        run = self.game.run
        counts = Counter()
        for cid in run.blister_pool():
            d = run.defs.get(cid)
            if d:
                counts.update(M.card_tag_ids(d))
        tags = [tag for tag, n in counts.most_common()
                if n >= 3 and tag not in ("unique", "exhaust", "retain",
                                          "ephemeral", "finale", "unactivatable")]
        return run.rng.sample(tags, min(3, len(tags)))

    def open_tag_pack(self, tag, price):
        run = self.game.run
        cards = run.roll_tag_blister(tag)
        if len(cards) < 3:
            self.game.scene = self
            self.toast = ("Для этого тега слишком мало карт", 1.6)
            return False
        if run.gold < price:
            self.game.scene = self
            self.toast = ("Не хватает золота", 1.2)
            return False
        run.gold -= price
        run.album.extend(cards)
        run._mark_heat_payment(cards)
        run.new_cards.update(c.uid for c in cards)
        self.sold.add("tag")
        self.game.autosave()
        self.game.scene = BlisterOpeningScreen(self.game, "tag", cards, return_scene=self)
        return True

    def buy_tag_pack(self):
        run = self.game.run
        if "tag" in self.sold:
            return False
        price = M.BLISTER_INFO["tag"]["price"]
        if run.gold < price:
            self.toast = ("Не хватает золота", 1.2)
            return False
        if run.focus and run.focus["kind"] == "tag":
            if not run.blister_available("tag"):
                self.toast = ("В пуле не хватает карт этого тега", 1.4)
                return False
            return self.open_tag_pack(run.focus["value"], price)
        tags = self._tag_pack_options()
        if not tags:
            self.toast = ("Нет тегов с достаточным пулом", 1.4)
            return False

        def taken(tag):
            self.open_tag_pack(tag, price)

        self.game.scene = ChoiceScreen(
            self.game, "Теговый блистер",
            "Выберите тег пака — все три карты будут с этим тегом.",
            [(M.tag_label(tag), None, tag) for tag in tags], taken,
            skip=lambda: setattr(self.game, "scene", self))
        return True

    @property
    def relic(self):
        """Совместимость: первый непроданный предмет."""
        return next((it[0] for it in self.items if it[0] is not None), None)

    def buy_relic(self, i=None):
        run = self.game.run
        if i is None:
            i = next((k for k, it in enumerate(self.items) if it[0] is not None), None)
        if i is None or self.items[i][0] is None or run.gold < self.items[i][1]:
            return False
        if getattr(run, "item_limit", None) and len(run.relics) >= run.item_limit:
            self._replace_relic(i)
            return False
        r, price, _ = self.items[i]
        run.gold -= price
        run.relics.append(r)
        self.toast = (f"Предмет: {r['name']}", 1.6)
        self.items[i][0] = None
        return True

    def _replace_relic(self, i):
        run = self.game.run
        r, price, _ = self.items[i]
        if run.gold < price:
            self.toast = ("Не хватает золота", 1.2)
            return

        def done(old):
            run.gold -= price
            run.relics.remove(old)
            run.relics.append(r)
            self.items[i][0] = None
            self.toast = (f"Предмет: {r['name']} (вместо «{old['name']}»)", 1.8)
            self.game.scene = self

        self.game.scene = ChoiceScreen(self.game, "Сумка полна",
                                       f"Слотов {run.item_limit}: выберите предмет, который заменить",
                                       [(x["name"], None, x) for x in run.relics], done,
                                       skip=lambda: setattr(self.game, "scene", self), relics=True)

    def drink(self):
        run = self.game.run
        price = self.cfg["potion_price"]
        if not self.potion or run.gold < price or run.hp >= run.max_hp:
            return False
        run.gold -= price
        run.hp = min(run.max_hp, run.hp + self.cfg["potion_heal"])
        self.potion = False
        return True

    def card_under(self):
        return next((self.stock[i][0] for r, i in self.rects if r.collidepoint(self.mouse)), None)

    def handle(self, ev):
        if self.bag.event(ev):
            return
        if reading_event(self, ev, self.card_under):
            return
        run = self.game.run
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:                    # колесо над картой Пиромантки — уровень
            CF.wheel_level(self.card_under(), ev.y)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, i in self.rects:
                c = self.stock[i][0]
                if r.collidepoint(ev.pos) and CF.level_at(c, r, ev.pos) is not None:
                    CF.set_level(c, CF.level_at(c, r, ev.pos))   # кружок уровня — не покупка
                    return
            for r, i in self.rects:
                if r.collidepoint(ev.pos):
                    self.buy(i)
                    return
            for r, tier in getattr(self, "pack_rects", ()):
                if r.collidepoint(ev.pos):
                    self.buy_blister(tier)
                    return
            if not self.normal and self.remove_rect.collidepoint(ev.pos) and run.gold >= run.remove_price:
                self.game.pick_remove(back=self, paid=True)
            elif any(it[2].collidepoint(ev.pos) for it in self.items):
                self.buy_relic(next(k for k, it in enumerate(self.items) if it[2].collidepoint(ev.pos)))
            elif self.potion_rect.collidepoint(ev.pos):
                self.drink()
            elif self.leave_rect.collidepoint(ev.pos):
                self.game.to_map()
            elif self.scenery:
                self.scenery.touch(ev.pos)
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.to_map()

    def draw(self, surf):
        sw = wide_layout(surf)[0]
        cx = sw // 2
        canvas = G.is_canvas(surf)
        run = self.game.run
        style = map_style.for_run(run)
        if self.scenery:
            try:
                layers = shop_layers(self.art, surf.native.get_size()) if canvas else None
                if canvas and layers is None:
                    backdrop(surf, 55, self.art, full=True)
                    self.scenery.prop_rect = None
                elif layers == ():
                    backdrop(surf, 45, self.art, full=True)
                else:
                    self.scenery.draw(surf, self.art, self.mouse, layers=layers)
            except (OSError, pygame.error):
                backdrop(surf, 45, self.art, full=True)
        elif self.art:
            backdrop(surf, 45, self.art, full=True)
        else:
            backdrop(surf, 200)
        _stop_title(surf, style, "Торговец", f"Золото · {run.gold}     Здоровье · {run.hp}/{run.max_hp}")
        motion = self.scenery.ground_offset if self.scenery else (0, 0)
        move_x, move_y = round(motion[0]), round(motion[1])
        side = min(300, sw // 6 + 20)
        inset = max(25, (sw - 1680) // 2)
        services_x = sw - inset - side + move_x
        y0 = 301 + move_y
        T.text(surf, "Предметы", (services_x + side // 2, y0 - 28), 20, style.paper, True,
               center=True, shadow=True)
        T.text(surf, "Услуги", (services_x + side // 2, 537 + move_y), 20, style.paper, True,
               center=True, shadow=True)
        n = len(self.blisters) if self.normal else len(self.stock)
        gap = max(16, min(50, (sw - 1160) // 5))
        cards_left = shop_offers_left(sw) + move_x
        area = services_x - cards_left - 26
        offers_center = cards_left + area // 2
        if self.normal:
            T.text(surf, "Блистеры", (offers_center, 268 + move_y), 20, style.paper, True,
                   center=True, shadow=True)
        cw = min(232, (area - gap * max(0, n - 1)) // max(1, n))
        stock_width = round(cw * surf.S) if canvas else cw
        if stock_width != self._stock_width:
            self._stock_width, self._stock_ready = stock_width, 0
        ch = round(cw * 1.46)
        distance = cw + gap
        self.remove_rect = pygame.Rect(services_x, 558 + move_y, side, 55)
        self.potion_rect = pygame.Rect(services_x, 627 + move_y, side, 55)
        for i, it in enumerate(self.items):
            it[2] = pygame.Rect(services_x, y0 + 113 * i, side, 103)
        self.leave_rect = pygame.Rect(services_x, T.SCREEN_H - 72 + move_y, side, 46)
        self.rects = []
        self.pack_rects = []
        deadline = perf_counter() + PREP_BUDGET
        if self.normal:
            for i, (tier, price) in enumerate(self.blisters):
                place = i - (n - 1) / 2
                pw = min(cw - 24, 178)
                r = pygame.Rect(0, 0, pw, round(pw * 720 / 512))
                r.midbottom = (round(offers_center + place * distance), 515 + move_y)
                panel = pygame.Rect(r.centerx - cw // 2, r.bottom + 12, cw, 203)
                offer = r.union(panel)
                sold = (tier in self.sold or (tier in M.SPECIAL_BLISTER_TIERS
                                              and tier != "tag" and tier in run.special_bought))
                hot = offer.collidepoint(self.mouse) and not sold
                draw_blister_pack(surf, r, tier, run, hot=hot, alpha=100 if sold else 255)
                _pack_label(surf, panel, tier, hot, price, sold, affordable=run.gold >= price)
                self.pack_rects.append((offer, tier))
        else:
            for i, (card, price) in enumerate(self.stock):
                place = i - (n - 1) / 2
                top = min(462, T.SCREEN_H - ch - 56) - round(abs(place) * 33) + move_y
                r = pygame.Rect(round(offers_center + place * distance - cw / 2), top, cw, ch)
                sold = i in self.sold
                hot = r.collidepoint(self.mouse) and not sold
                tilt = ((self.mouse[0] - r.centerx) / r.w * 2, (self.mouse[1] - r.centery) / r.h * 2) if hot else (0, 0)
                if i < self._stock_ready or not canvas or perf_counter() < deadline:
                    CF.blit_card(surf, r, card, hot=hot, alpha=100 if sold else 255, tilt=tilt)
                    self._stock_ready = max(self._stock_ready, i + 1)
                else:
                    T.frame(surf, r, 230, accent=style.trim, fill=style.bottom)
                    T.text(surf, card.name, r.center, 17, T.TEXT, True, center=True)
                price_box = pygame.Rect(r.centerx - 60, r.bottom + 5, 120, 25)
                T.frame(surf, price_box, 230, accent=style.trim, fill=style.bottom, corners=False)
                T.text(surf, "продано" if sold else f"{price} золота", price_box.center, 15,
                       T.TEXT_DIM if sold else (style.accent if run.gold >= price else (200, 110, 100)),
                       True, center=True)
                self.rects.append((r, i))
        if not self.normal:
            button(surf, self.remove_rect, f"Удалить карту — {run.remove_price}", self.mouse,
                   on=run.gold >= run.remove_price, accent=style.accent)
        pp = self.cfg["potion_price"]
        button(surf, self.potion_rect, f"Зелье +{self.cfg['potion_heal']} HP — {pp}" if self.potion else "Зелье продано",
               self.mouse, on=self.potion and run.gold >= pp and run.hp < run.max_hp, accent=style.accent)
        for rl, price, rr in self.items:
            if rl is None:
                button(surf, rr, "Продано", self.mouse, on=False)
                continue
            affordable = run.gold >= price
            hovered = rr.collidepoint(self.mouse)
            T.frame(surf, rr, 243 if hovered else 221, accent=style.accent if hovered else style.trim,
                    fill=style.bottom)
            draw_item_icon(surf, rl, (rr.x + 44, rr.centery), 64)
            lines = T.wrap(rl["name"], 17, rr.w - 94, True)
            for i, line in enumerate(lines):
                T.text(surf, line, (rr.x + 84, rr.y + 16 + 20 * i), 17,
                       T.TEXT if affordable else T.TEXT_DIM, True)
            T.text(surf, f"{price} золота", (rr.x + 84, rr.bottom - 30), 15, style.accent, True)
        hot = next((it for it in self.items if it[0] is not None and it[2].collidepoint(self.mouse)), None)
        if hot is not None:
            from .items import RARITY_NAME, about
            rl, _, rr = hot
            lines = T.wrap(f"{rl['name']} ({RARITY_NAME.get(rl.get('rarity'), '')}): {about(rl, run)}", 16, 372)
            tip = T.tooltip_box(rr, (400, 21 + 18 * len(lines)),
                                pygame.Rect(12, max(104, y0), sw - 24, T.SCREEN_H - max(104, y0) - 12))
            T.frame(surf, tip, 242, accent=style.trim, fill=style.bottom)
            for k, ln in enumerate(lines):
                T.text(surf, ln, (tip.x + 14, tip.y + 10 + 18 * k), 16, T.TEXT)
        self.bag.bar(surf, run, (sw - 40, 84), self.mouse, right=True)
        button(surf, self.leave_rect, "Уйти (Esc)", self.mouse, primary=True, accent=style.accent)
        self.bag.draw(surf, run)
        if self.toast:
            T.text(surf, self.toast[0], (cx, 214 if self.normal else 337), 18, (255, 190, 135),
                   True, center=True, shadow=True)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)


class BlisterScreen:
    """Закрытые блистеры: лежат в инвентаре, открываются с карты в любой момент."""

    def __init__(self, game, back=None):
        self.game = game
        self.back = back
        self.mouse = (0, 0)
        self.scroll = 0
        self.rects = []
        self.back_rect = pygame.Rect(T.SCREEN_W // 2 - 110, T.SCREEN_H - 62, 220, 44)
        self.toast = None

    def update(self, dt):
        pass

    def draw(self, surf):
        run = self.game.run
        self.W = wide_layout(surf)[0]
        _blister_table(surf, self.W, T.SCREEN_H, 215)
        T.heading(surf, "Блистеры", (self.W // 2, 32), center=True)
        T.text(surf, "Купите у торговца или получите с элиты и стража. Карты видны после вскрытия.",
               (self.W // 2, 67), 15, T.TEXT, center=True, shadow=True)
        self.back_rect.center = (self.W // 2, T.SCREEN_H - 40)
        self.rects = []
        if not run.blisters:
            T.text(surf, "Закрытых блистеров нет", (self.W // 2, 330), 24, T.TEXT, True, center=True)
            T.text(surf, "Загляните к торговцу или победите элиту / стража", (self.W // 2, 366), 16,
                   T.TEXT_DIM, center=True)
        else:
            cw, ch = (196, 276) if self.W < 1500 else (224, 315)
            step = cw + 78
            per = min(len(run.blisters), max(1, (self.W - 80) // step))
            rows = -(-len(run.blisters) // per)
            row_h = ch + 195
            clip = pygame.Rect(0, 96, self.W, T.SCREEN_H - 180)
            self.max_scroll = max(0, rows * row_h - clip.h)
            self.scroll = max(0, min(self.scroll, self.max_scroll))
            top = clip.top + max(8, (clip.h - rows * row_h) // 2)
            previous_clip = surf.get_clip()
            surf.set_clip(clip.clip(previous_clip))
            for i, tier in enumerate(run.blisters):
                count = min(per, len(run.blisters) - (i // per) * per)
                cx = self.W // 2 + round((i % per - (count - 1) / 2) * step)
                r = pygame.Rect(cx - cw // 2, top + (i // per) * row_h - self.scroll, cw, ch)
                panel = pygame.Rect(r.x - 20, r.bottom + 14, cw + 40, 170)
                visible = r.union(panel).clip(clip)
                if not visible:
                    continue
                hot = visible.collidepoint(self.mouse)
                draw_blister_pack(surf, r, tier, run, hot=hot)
                _pack_label(surf, panel, tier, hot)
                self.rects.append((visible, i))
            surf.set_clip(previous_clip)
            T.scroll_track(surf, clip.inflate(-24, 0), self.scroll, self.max_scroll)
            if self.max_scroll:
                T.footer_hint(surf, "Колесо — прокрутка", self.W - 20, self.back_rect.bottom)
        button(surf, self.back_rect, "Назад (Esc)", self.mouse)
        if self.toast:
            T.text(surf, self.toast, (self.W // 2, T.SCREEN_H - 92), 17, (255, 190, 135), True,
                   center=True, shadow=True)

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll -= ev.y * 90
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_b):
            self.game.scene = self.back or self.game.scene
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.back_rect.collidepoint(ev.pos):
                self.game.scene = self.back or self.game.scene
                return
            for r, i in self.rects:
                if r.collidepoint(ev.pos):
                    self.open_pack(i)
                    return

    def open_pack(self, index):
        run = self.game.run
        got = run.open_blister(index=index)
        if got is None:
            self.toast = "В пуле не хватает карт для этого пака"
            return
        tier, cards = got
        self.game.autosave()
        self.game.scene = BlisterOpeningScreen(self.game, tier, cards, return_scene=self)


class BlisterOpeningScreen:
    """Вскрытие как реального пака: карты выходят по одной, клик убирает текущую в альбом."""

    def __init__(self, game, tier, cards, return_scene=None):
        self.game = game
        self.tier = tier
        self.cards = sorted(cards, key=lambda c: (c.rarity, c.uid))
        self.return_scene = return_scene
        self.stage = "closed" if self.cards else "done"
        self.t = 0.0
        self.index = 0
        self.collected = []
        self.mouse = (0, 0)
        self.pack_rect = pygame.Rect(0, 0, 280, 390)
        self.tear = 0.0
        self.direction = 1
        self.grip_x = None
        self.grip_start = 0.0
        self.card_rect = pygame.Rect(0, 0, 204, 306)
        self.done_rect = pygame.Rect(0, 0, 230, 46)
        self.toast = None

    def update(self, dt):
        self.t += dt
        if self.stage == "opening" and self.t >= self._snap_time() + .53:
            self.stage, self.t = "show", 0.0
        elif self.stage == "leaving" and self.t >= .26:
            if self.index < len(self.cards):
                self.collected.append(self.cards[self.index])
            self.index += 1
            if self.index >= len(self.cards):
                self.stage, self.t = "done", 0.0
            else:
                self.stage, self.t = "show", 0.0

    def finish(self):
        self.game.scene = self.return_scene or self.game.scene

    def take_current(self):
        if self.stage == "show" and self.t >= self._flip_time():
            self.stage, self.t = "leaving", 0.0

    def _flip_time(self):
        return .30 if self.cards[self.index].rarity == 4 else .22

    def _snap_time(self):
        return .32 * (1 - self.tear)

    def _pull(self, x):
        if self.grip_x is None:
            return
        far_edge = self.pack_rect.right if self.direction == 1 else self.pack_rect.left
        span = max(self.pack_rect.w * .35, abs(far_edge - self.grip_x))
        delta = (x - self.grip_x) * self.direction / span
        self.tear = min(1.0, max(self.tear, self.grip_start + delta * (1 - self.grip_start)))
        if self.tear >= .88:
            self.grip_x = None
            self.stage, self.t = "opening", 0.0

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
            if self.stage == "closed":
                self._pull(ev.pos[0])
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            if self.stage == "closed":
                self._pull(ev.pos[0])
            self.grip_x = None
        elif ev.type == pygame.WINDOWFOCUSLOST:
            self.grip_x = None
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.stage == "closed":
                grip = self.pack_rect.inflate(20, 0)
                grip.y -= round(self.pack_rect.h * .16 * self.tear)
                grip.height = self.pack_rect.y + round(self.pack_rect.h * .24) - grip.y
                if grip.collidepoint(ev.pos):
                    self.grip_x, self.grip_start = ev.pos[0], self.tear
                    if not self.tear:
                        self.direction = 1 if self.grip_x <= grip.centerx else -1
                return
            if self.stage == "opening":
                self.stage, self.t = "show", 0.0
                return
            if self.stage == "show" and self.card_rect.collidepoint(ev.pos):
                self.take_current()
                return
            if self.stage == "done" and self.done_rect.collidepoint(ev.pos):
                self.finish()
                return
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                if self.stage == "closed":
                    self.grip_x = None
                    self.stage, self.t = "opening", 0.0
                elif self.stage == "opening":
                    self.stage, self.t = "show", 0.0
                elif self.stage == "show":
                    self.take_current()
                elif self.stage == "done":
                    self.finish()
            elif ev.key == pygame.K_ESCAPE:
                if self.stage == "done":
                    self.finish()
                else:
                    self.collected = list(self.cards)
                    self.index = len(self.cards)
                    self.stage, self.t = "done", 0.0

    def draw(self, surf):
        w, h = wide_layout(surf)
        _blister_table(surf, w, h, 205)
        info = M.BLISTER_INFO[self.tier]
        T.text(surf, f"Вскрытие · {info['name']}", (w // 2, 30), 27, T.AMBER, True, center=True, shadow=True)
        odds = f"Редкость карты · {M.blister_odds_text(self.tier)} · {M.blister_guarantee_text(self.tier)}"
        box = pygame.Rect(0, 0, T.font(15).size(odds)[0] + 30, 34)
        box.center = w // 2, 69
        T.frame(surf, box, 240, corners=False)
        T.text(surf, odds, box.center, 15, T.TEXT, center=True)
        cx = w // 2
        self.pack_rect = pygame.Rect(cx - 140, 198, 280, 394)
        cw = 252 if w < 1500 else 280
        self.card_rect = pygame.Rect(0, 0, cw, round(cw * CF.FH / CF.FW))
        self.card_rect.center = (cx, 396)
        if self.stage == "closed":
            hot = self.pack_rect.collidepoint(self.mouse)
            draw_blister_pack(surf, self.pack_rect, self.tier, self.game.run, hot=hot,
                              tear=self.tear, direction=self.direction, seam_light=self._seam_light())
            if not self.tear:
                seam_y = self.pack_rect.y + round(self.pack_rect.h * BA.SEAM)
                for x, sign in ((self.pack_rect.left, 1), (self.pack_rect.right - 1, -1)):
                    pygame.draw.lines(surf, (244, 215, 164), False,
                                      [(x, seam_y - 3), (x + sign * 6, seam_y), (x, seam_y + 3)], 2)
            prompt = "Зажмите верхний угол и потяните вдоль шва"
            if self.tear:
                prompt = "Тяните вправо" if self.direction == 1 else "Тяните влево"
            T.text(surf, prompt, (cx, h - 108), 18,
                   T.AMBER, True, center=True, shadow=True)
            T.text(surf, "Пробел — вскрыть", (cx, h - 78), 14, T.TEXT, center=True, shadow=True)
            return
        if self.stage == "opening":
            tear = min(1.0, self.tear + self.t / .32)
            elapsed = max(0.0, self.t - self._snap_time())
            flight = min(1.0, elapsed / .34)
            release = min(1.0, elapsed / .53)
            ease = release * release * (3 - 2 * release)
            pack = self.pack_rect.move(0, round((self.card_rect.h + 30) * ease))
            previous = surf.get_clip()
            if elapsed:
                mouth = pack.y + round(pack.h * (BA.SEAM + .02))
                surf.set_clip(previous.clip(pygame.Rect(0, 0, w, mouth)))
                self._back(surf, self.card_rect.move(0, round(60 * (1 - ease))), 1)
                surf.set_clip(previous)
            draw_blister_pack(surf, pack, self.tier, self.game.run, tear=tear, direction=self.direction,
                              flight=flight, cap_top=self.pack_rect.y, alpha=round(255 * min(1.0, (1 - ease) * 2)),
                              seam_light=self._seam_light(release))
            return
        if self.stage in ("show", "leaving"):
            card = self.cards[self.index]
            self._card_frame(surf, card)
            if self.stage == "show":
                label = f"Карта {self.index + 1} из {len(self.cards)}"
                T.text(surf, label, (cx, 142), 17, T.AMBER, True, center=True)
                T.text(surf, "Щёлкните по карте — она уйдёт в альбом", (cx, h - 100), 15,
                       (210, 225, 190), center=True)
                if card is self.cards[-1] and card.rarity >= max(info["guarantees"], default=0):
                    T.text(surf, "гарантия пака", (cx, h - 76), 13, (255, 220, 140), center=True)
        if self.stage == "done":
            self._collected(surf, cx, h)
        elif self.stage != "closed":
            self._thumbnails(surf, h)

    def _seam_light(self, release=0.0):
        rarity = self.cards[-1].rarity
        return rarity, M.CARD_RARITY_COLOR[rarity], release

    def _back(self, surf, rect, width):
        dest, bounds = BA.target(surf, rect)
        back = BA.card_back(self.game.run.hero_id, bounds.size)
        size = (max(2, round(bounds.w * width)), bounds.h)
        if back is None:
            r = pygame.Rect(0, 0, *size)
            r.center = bounds.center
            T.frame(dest, r, 235, accent=(140, 120, 85), fill=(34, 28, 22), corners=False)
            return
        image = back if size == bounds.size else pygame.transform.scale(back, size)
        dest.blit(image, image.get_rect(center=bounds.center))

    def _card_frame(self, surf, card):
        rect = self.card_rect
        if self.stage == "leaving":
            q = min(1.0, self.t / .26)
            CF.blit_card(surf, rect.move(-round(118 * q), round(62 * q)), card, alpha=round(255 * (1 - q)))
            return
        duration = self._flip_time()
        p = min(1.0, self.t / duration)
        if self.index:
            rect = rect.move(0, round(30 * (1 - p)))
        # Золотая карта задерживается ребром перед вспышкой.
        hold = .08 if card.rarity == 4 else 0
        turn = max(0, min(.5, self.t / .22)) + max(0, (self.t - .11 - hold) / .22)
        width = abs(math.cos(math.pi * min(1, turn)))
        if turn <= .5:
            self._back(surf, rect, width)
            return
        if p < 1:
            dest, bounds = BA.target(surf, rect)
            face = CF.face(card, width=bounds.w)
            image = pygame.transform.scale(face, (max(2, round(bounds.w * width)), bounds.h))
            dest.blit(image, image.get_rect(center=bounds.center))
            return
        age = self.t - duration
        if age < .28:
            fx = pygame.Rect(0, 0, round(rect.h * 1.65), rect.h + 56)
            fx.center = rect.center
            strength = (65, 138, 220, 255)[card.rarity - 1]
            BA.blit(surf, "fx_rarity_sheet", fx, round(strength * (1 - age / .28)), cell=card.rarity - 1)
        CF.blit_card(surf, rect, card, hot=rect.collidepoint(self.mouse))
        if age < .28:
            self._sparkles(surf, rect, card.rarity, age / .28)
        T.text(surf, card.rarity_name, (rect.centerx, rect.bottom + 19), 16,
               M.CARD_RARITY_COLOR.get(card.rarity, T.TEXT_DIM), True, center=True, shadow=True)

    def _thumbnails(self, surf, h):
        if not self.collected:
            return
        T.text(surf, "В альбоме", (40, h - 158), 13, T.TEXT_DIM)
        for i, card in enumerate(self.collected[:3]):
            r = pygame.Rect(40 + i * 62, h - 138, 56, 84)
            CF.blit_card(surf, r, card, alpha=225)
        T.text(surf, f"{len(self.collected)}/{len(self.cards)}", (40, h - 48), 12, T.TEXT_DIM)

    def _collected(self, surf, cx, h):
        cw = 150
        ch = round(cw * CF.FH / CF.FW)
        total = len(self.cards) * cw + (len(self.cards) - 1) * 18
        x0 = cx - total // 2
        for i, card in enumerate(self.cards):
            r = pygame.Rect(x0 + i * (cw + 18), 250, cw, ch)
            CF.blit_card(surf, r, card, alpha=235)
            T.text(surf, card.rarity_name, (r.centerx, r.bottom + 8), 13,
                   M.CARD_RARITY_COLOR.get(card.rarity, T.TEXT_DIM), center=True)
        T.text(surf, "Все карты в альбоме", (cx, 540), 20, (175, 225, 175), True, center=True)
        T.text(surf, "Их можно взять в колоду через «Альбом»", (cx, 570), 14, T.TEXT_DIM, center=True)
        self.done_rect = pygame.Rect(cx - 115, h - 76, 230, 46)
        button(surf, self.done_rect, "Готово", self.mouse, primary=True)

    def _sparkles(self, surf, r, rarity, p):
        for i in range((2, 6, 12, 18)[rarity - 1]):
            side = 1 if i % 2 else -1
            x = r.centerx + side * (r.w / 2 + 6 + (12 + i % 5 * 4) * p)
            y = r.y + r.h * ((i * .382 + .16) % 1) - 16 * p
            length = max(1, round((2 + rarity) * (1 - p)))
            color = (245, 190, 100) if rarity == 4 and i % 3 else M.CARD_RARITY_COLOR[rarity]
            pygame.draw.line(surf, color, (round(x), round(y)), (round(x + side * length), round(y - length)), 2)


class AlbumScreen:
    """Альбом и колода: крупные карты слева, компактный список колоды справа, постоянный просмотр."""

    gpu_ui = False                                     # много карт/текста: CPU-холст пока быстрее

    def __init__(self, game, back=None):
        self.game = game
        self.back = back
        self.mouse = (0, 0)
        self.scroll_album = 0
        self.scroll_deck = 0
        self.scroll_drag = widgets.ScrollDrag()
        self.tracks = {}
        self.filter = "all"
        self.kind = "all"
        self.rarity = 0
        self.tag_filter = None
        self.search = ""
        self.search_active = False
        self.search_rect = pygame.Rect(0, 0, 180, 24)
        self.toast = None
        self.toast_t = 0.0
        self.reading = None
        self.preview_card = next(iter(self.available()), None)
        self.preview_tag_rects = []
        self.album_rects = []
        self.deck_rects = []
        self.filter_rects = []
        self.preset_rects = []
        self.stats = None
        self.back_rect = pygame.Rect(T.SCREEN_W // 2 - 110, T.SCREEN_H - 56, 220, 44)
        self.pack_rect = pygame.Rect(T.SCREEN_W // 2 - 390, T.SCREEN_H - 56, 250, 44)

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t = max(0.0, self.toast_t - dt)
            if self.toast_t <= 0:
                self.toast = None

    def say(self, text, sec=1.6):
        self.toast, self.toast_t = text, sec

    def set_tag_filter(self, tag):
        """Тег на карте — фильтр «все карты с этим тегом»; повторный клик снимает."""
        tag = M.tag_id(tag)
        self.tag_filter = None if self.tag_filter == tag else tag
        self.scroll_album = 0
        self.say("Все карты без фильтра" if self.tag_filter is None else f"Тег: {M.tag_label(tag)}")

    def clear_filters(self):
        self.filter, self.kind, self.rarity = "all", "all", 0
        self.tag_filter, self.search = None, ""
        self.scroll_album = 0
        self.say("Фильтры сброшены")

    def available(self):
        run = self.game.run
        cards = run.album
        if self.filter == "hero":
            cards = [c for c in cards if c.category in ("hero", "basic")]
        elif self.filter == "neutral":
            cards = [c for c in cards if c.category == "neutral"]
        if self.kind != "all":
            cards = [c for c in cards if c.d.get("type") == self.kind]
        if self.rarity:
            cards = [c for c in cards if c.rarity == self.rarity]
        if self.tag_filter:
            cards = [c for c in cards if self.tag_filter in c.tag_ids]
        term = self.search.strip().lower()
        if term:
            cards = [c for c in cards if term in c.name.lower() or
                     any(term in M.tag_label(tag).lower() for tag in c.tag_ids)]
        return sorted(cards, key=lambda c: (c in run.deck, c.name, c.rarity, c.tier, c.uid))

    def _panels(self, w):
        top, bottom = 124, T.SCREEN_H - 70
        margin, gap = 20, 12
        if w < 1500:
            preview_w, deck_w, card_w = 300, 400, 160
        else:
            preview_w, deck_w, card_w = 340, 440, 180
        album_w = max(420, w - margin * 2 - gap * 2 - preview_w - deck_w)
        album = pygame.Rect(margin, top, album_w, bottom - top)
        deck = pygame.Rect(album.right + gap, top, deck_w, bottom - top)
        preview = pygame.Rect(deck.right + gap, top, preview_w, bottom - top)
        return album, deck, preview, card_w

    def _layout(self, w):
        album_panel, deck_panel, preview_panel, card_w = self._panels(w)
        card_w = min(card_w, (album_panel.w - 46) // 3)
        card_h = round(card_w * CF.FH / CF.FW)
        gap = 8
        per_a = max(1, (album_panel.w - 30 + gap) // (card_w + gap))
        content_a = pygame.Rect(album_panel.x + 10, album_panel.y + 76, album_panel.w - 30, album_panel.h - 86)
        content_d = pygame.Rect(deck_panel.x + 10, deck_panel.y + 92, deck_panel.w - 30, deck_panel.h - 202)
        album = self.available()
        deck = sorted(self.game.run.deck, key=lambda c: (c.name, c.rarity, c.tier, c.uid))
        rows_a = -(-len(album) // per_a)
        row_h = 64
        self.max_album = max(0, rows_a * (card_h + 20) - content_a.h)
        self.scroll_album = max(0, min(self.scroll_album, self.max_album))
        self.max_deck = max(0, len(deck) * row_h - content_d.h)
        self.scroll_deck = max(0, min(self.scroll_deck, self.max_deck))
        album_rects = [(pygame.Rect(content_a.x + (i % per_a) * (card_w + gap),
                                    content_a.y + (i // per_a) * (card_h + 20) - self.scroll_album,
                                    card_w, card_h), c) for i, c in enumerate(album)]
        deck_rects = [(pygame.Rect(content_d.x, content_d.y + i * row_h - self.scroll_deck,
                                   content_d.w, row_h - 4), c) for i, c in enumerate(deck)]
        self.content_a, self.content_d, self.preview_panel = content_a, content_d, preview_panel
        self.card_w, self.card_h = card_w, card_h
        return album_panel, deck_panel, preview_panel, content_a, content_d, album_rects, deck_rects

    def card_under(self):
        if getattr(self, "content_a", None) and self.content_a.collidepoint(self.mouse):
            for r, c in self.album_rects:
                if r.collidepoint(self.mouse):
                    return c
        if getattr(self, "content_d", None) and self.content_d.collidepoint(self.mouse):
            for r, c in self.deck_rects:
                if r.collidepoint(self.mouse):
                    return c
        return None

    def handle(self, ev):
        if reading_event(self, ev, self.card_under):
            return
        drag = self.scroll_drag.handle(ev, self.tracks)
        if drag is not None:
            key, offset = drag
            if key == "album":
                self.scroll_album = offset
            else:
                self.scroll_deck = offset
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            if getattr(self, "preview_panel", None) is not None and self.preview_panel.collidepoint(self.mouse):
                return
            over_deck = getattr(self, "deck_panel", None) is not None and self.deck_panel.collidepoint(self.mouse)
            if over_deck:
                self.scroll_deck -= ev.y * 90
            else:
                self.scroll_album -= ev.y * 90
        elif ev.type == pygame.KEYDOWN and self.search_active:
            if ev.key == pygame.K_ESCAPE:
                self.search = ""
                self.search_active = False
            elif ev.key == pygame.K_RETURN:
                self.search_active = False
            elif ev.key == pygame.K_BACKSPACE:
                self.search = self.search[:-1]
            elif ev.unicode and ev.unicode.isprintable() and len(self.search) < 18:
                self.search += ev.unicode
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_d):
                self.game.scene = self.back or self.game.scene
            elif ev.key == pygame.K_b:
                self.game.open_blisters()
            elif ev.key == pygame.K_SLASH:
                self.search_active = True
            elif ev.key == pygame.K_f:
                self.filter = {"all": "hero", "hero": "neutral", "neutral": "all"}[self.filter]
            elif ev.key == pygame.K_t:
                order = ("all", "attack", "skill", "power")
                self.kind = order[(order.index(self.kind) + 1) % len(order)]
            elif ev.key == pygame.K_r:
                self.rarity = (self.rarity + 1) % 5
            elif ev.key == pygame.K_u:
                self.set_tag_filter("unique")
            elif ev.key == pygame.K_g:
                tags = list(dict.fromkeys(self.preview_card.tag_ids)) if self.preview_card else []
                if tags:
                    i = tags.index(self.tag_filter) + 1 if self.tag_filter in tags else 0
                    self.set_tag_filter(tags[i % len(tags)])
            elif ev.key == pygame.K_c:
                self.clear_filters()
            elif ev.key == pygame.K_HOME:
                self.scroll_album = 0
            elif ev.key == pygame.K_END:
                self.scroll_album = getattr(self, "max_album", 0)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.search_rect.collidepoint(ev.pos):
                self.search_active = not self.search_active
                return
            if self.search_active:
                self.search_active = False
                return
            if self.back_rect.collidepoint(ev.pos):
                self.game.scene = self.back or self.game.scene
                return
            if self.pack_rect.collidepoint(ev.pos):
                self.game.open_blisters()
                return
            for r, action, slot in self.preset_rects:
                if r.collidepoint(ev.pos):
                    if action == "save":
                        self.game.run.save_deck_preset(slot)
                        self.game.autosave()
                        self.say(f"Колода сохранена в пресет {slot.upper()}")
                    elif self.game.run.load_deck_preset(slot):
                        self.game.autosave()
                        self.say(f"Колода взята из пресета {slot.upper()}")
                    else:
                        self.say("Пресет пуст или в нём меньше 12 карт")
                    return
            for r, kind, value in self.filter_rects:
                if r.collidepoint(ev.pos):
                    if kind == "filter":
                        self.filter = value
                    elif kind == "kind":
                        self.kind = value
                    else:
                        self.rarity = value
                    return
            for r, tag in self.preview_tag_rects:
                if r.collidepoint(ev.pos):
                    self.set_tag_filter(tag)
                    return
            for r, c in self.album_rects:
                if r.collidepoint(ev.pos):
                    if not self.content_a.collidepoint(ev.pos):
                        continue
                    if c in self.game.run.deck:
                        self.say("Эта копия уже в колоде")
                    elif self.game.run.add_to_deck(c):
                        self.game.run.new_cards.discard(c.uid)
                        self.game.autosave()
                    else:
                        self.say("Единственная карта уже в колоде")
                    return
            for r, c in self.deck_rects:
                if r.collidepoint(ev.pos):
                    if not self.content_d.collidepoint(ev.pos):
                        continue
                    if self.game.run.remove_from_deck(c):
                        self.game.autosave()
                    else:
                        self.say(f"В колоде минимум {M.MIN_DECK} карт")
                    return

    def draw(self, surf):
        run = self.game.run
        self.W = wide_layout(surf)[0]
        self.album_panel, self.deck_panel, self.preview_panel, content_a, content_d, self.album_rects, \
            self.deck_rects = self._layout(self.W)
        backdrop(surf, 215)
        title = "Альбом" + (f" · {M.tag_label(self.tag_filter)}" if self.tag_filter else "")
        T.heading(surf, title, (self.W // 2, 26), center=True)
        T.text(surf, f"{run.hero_name} · в колоде {len(run.deck)} · минимум {M.MIN_DECK} · максимум не ограничен",
               (self.W // 2, 58), 14, T.TEXT_DIM, center=True)
        T.text(surf, "Колесо — прокрутка · клик — взять/убрать · / поиск · G тег · U единственные · C сброс",
               (self.W // 2, 82), 13, (185, 205, 220), center=True)
        T.frame(surf, self.album_panel, 235, accent=(150, 195, 235), fill=(20, 18, 16))
        T.frame(surf, self.deck_panel, 235, accent=T.AMBER, fill=(22, 18, 15))
        T.text(surf, f"Альбом · {len(run.album)}", (self.album_panel.x + 14, self.album_panel.y + 10),
               18, (175, 215, 245), True)
        T.text(surf, f"показано {len(self.available())}", (self.album_panel.x + 150, self.album_panel.y + 12),
               12, T.TEXT_DIM)
        self._draw_search(surf)
        self.stats = run.deck_stats()
        T.text(surf, f"Колода · {self.stats['count']}", (self.deck_panel.x + 14, self.deck_panel.y + 8), 18,
               T.AMBER, True)
        T.text(surf, "Клик — убрать", (self.deck_panel.right - 160, self.deck_panel.y + 12), 13,
               T.TEXT_DIM)
        T.text(surf, f"ср. {self.stats['average']:.1f} · атаки {self.stats['types'].get('attack', 0)}"
                     f" · защита {self.stats['tags'].get('block', 0)}"
                     f" · силы {self.stats['types'].get('power', 0)}",
               (self.deck_panel.x + 14, self.deck_panel.y + 31), 13, T.TEXT_DIM)
        self._draw_presets(surf)
        self._draw_deck_stats(surf)
        self._filters(surf)
        under = self.card_under()
        if under is not None:
            self.preview_card = under
        if not self.album_rects:
            empty = "По этим фильтрам карт нет" if run.album else "Альбом пуст"
            T.text(surf, empty, content_a.center, 16, T.TEXT_DIM, center=True)
        if not run.deck:
            T.text(surf, "Колода пуста", content_d.center, 16, T.TEXT_DIM, center=True)
        self._draw_grid(surf, self.album_rects, content_a)
        self._draw_deck_list(surf, self.deck_rects, content_d)
        self.tracks["album"] = T.scroll_track(surf, content_a.move(10, 0), self.scroll_album, self.max_album)
        self.tracks["deck"] = T.scroll_track(surf, content_d.move(10, 0), self.scroll_deck, self.max_deck)
        self._draw_preview(surf, run)
        if self.toast:
            T.text(surf, self.toast, (self.W // 2, 108), 15, (255, 185, 135), True,
                   center=True, shadow=True)
        self.pack_rect = pygame.Rect(self.W // 2 - 390, T.SCREEN_H - 54, 250, 42)
        self.back_rect = pygame.Rect(self.W // 2 - 110, T.SCREEN_H - 54, 220, 42)
        button(surf, self.pack_rect, f"Блистеры ({len(run.blisters)}) · B", self.mouse)
        button(surf, self.back_rect, "Назад (Esc)", self.mouse, primary=True)
        if self.reading is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)

    def _filters(self, surf):
        x, y = self.album_panel.x + 10, self.album_panel.y + 40
        labels = (("all", "Все"), ("hero", "Герой"), ("neutral", "Нейтрал"))
        self.filter_rects = []
        for key, label in labels:
            r = pygame.Rect(x, y, 83 if key == "neutral" else 64, 26)
            button(surf, r, label, self.mouse, primary=self.filter == key, accent=(150, 200, 240))
            self.filter_rects.append((r, "filter", key))
            x = r.right + 5
        names = ["все", "обыч.", "необыч.", "редкая", "легенд."]
        r = pygame.Rect(x + 4, y, 160, 26)
        button(surf, r, f"Редк.: {names[self.rarity]}", self.mouse, primary=bool(self.rarity),
               accent=(150, 200, 240))
        self.filter_rects.append((r, "rarity", (self.rarity + 1) % 5))
        kinds = (("all", "все"), ("attack", "атака"), ("skill", "умение"), ("power", "сила"))
        r = pygame.Rect(x + 170, y, 96, 26)
        button(surf, r, "Тип: " + dict(kinds)[self.kind], self.mouse, primary=self.kind != "all",
               accent=(150, 200, 240))
        order = [key for key, _ in kinds]
        self.filter_rects.append((r, "kind", order[(order.index(self.kind) + 1) % len(order)]))

    def _draw_search(self, surf):
        r = pygame.Rect(self.album_panel.right - 192, self.album_panel.y + 6, 182, 24)
        self.search_rect = r
        T.frame(surf, r, 238, accent=T.SELECT if self.search_active else (95, 84, 66),
                fill=(30, 25, 20), corners=False)
        text = self.search or "Имя или тег"
        if self.search_active:
            text += "|"
        T.text(surf, text, (r.x + 8, r.y + 4), 12,
               T.TEXT if self.search or self.search_active else T.TEXT_DIM)

    def _draw_presets(self, surf):
        self.preset_rects = []
        x, y = self.deck_panel.x + 10, self.deck_panel.y + 52
        for slot in ("a", "b"):
            for action, label in (("save", f"Сохр. {slot.upper()}"), ("load", f"Взять {slot.upper()}")):
                r = pygame.Rect(x, y, 88, 32)
                saved = slot in self.game.run.deck_presets
                if saved and action == "save":
                    label = f"{slot.upper()} · записан"
                button(surf, r, label, self.mouse, primary=saved and action == "load",
                       accent=(170, 150, 100))
                self.preset_rects.append((r, action, slot))
                x += 94

    def _draw_deck_stats(self, surf):
        s = self.stats or {"costs": {}, "warnings": [], "top_tags": []}
        panel = self.deck_panel
        footer = panel.bottom - 101
        pygame.draw.line(surf, (75, 62, 45), (panel.x + 10, footer), (panel.right - 10, footer))
        T.text(surf, f"Стоимость · ср. {s.get('average', 0):.1f}", (panel.x + 14, footer + 5), 13,
               T.TEXT_DIM)
        counts = []
        for cost in range(5):
            counts.append(s["costs"].get(cost, 0))
        counts.append(sum(n for cost, n in s["costs"].items() if cost >= 5))
        top = max(counts) or 1
        bx = panel.x + 14
        for cost, n in enumerate(counts):
            h = max(2, round(24 * n / top)) if n else 2
            r = pygame.Rect(bx + cost * 30, footer + 44 - h, 20, h)
            pygame.draw.rect(surf, (190, 150, 80) if n else (55, 46, 35), r)
            T.text(surf, str(cost) if cost < 5 else "5+", (r.centerx, footer + 57), 12, T.TEXT_DIM,
                   center=True)
        warnings = s.get("warnings") or []
        if warnings:
            line = "⚠ " + " · ".join(warnings[:2])
            color = (240, 150, 110)
        elif s.get("top_tags"):
            line = "Теги: " + " · ".join(f"{name} {n}" for name, n in s["top_tags"])
            color = T.TEXT_DIM
        else:
            line = "Добавьте карты в колоду"
            color = T.TEXT_DIM
        for k, ln in enumerate(T.wrap(line, 13, panel.w - 28)[:2]):
            T.text(surf, ln, (panel.x + 14, panel.bottom - 32 + k * 14), 13, color)

    def _draw_grid(self, surf, rects, clip_rect):
        surf.set_clip(clip_rect)
        for r, c in rects:
            if r.bottom < clip_rect.top or r.top > clip_rect.bottom:
                continue
            hot = r.collidepoint(self.mouse)
            CF.blit_card(surf, r, c, hot=hot)
            if c in self.game.run.deck:
                badge = pygame.Rect(r.x + 5, r.y + 4, 82, 23)
                T.frame(surf, badge, 245, accent=T.AMBER, corners=False)
                T.text(surf, "в колоде", badge.center, 13, T.TEXT, True, center=True)
            elif c.uid in self.game.run.new_cards:
                badge = pygame.Rect(r.right - 38, r.y + 4, 34, 15)
                T.frame(surf, badge, 242, accent=(255, 220, 120), fill=(105, 70, 25), corners=False)
                T.text(surf, "NEW", badge.center, 9, (255, 240, 190), True, center=True)
            progress = f" · {c.insight_misses}/{M.INSIGHT_PITY}" if c.growth_next() else ""
            T.text(surf, c.rarity_name + progress, (r.centerx, r.bottom + 6), 12,
                   M.CARD_RARITY_COLOR.get(c.rarity, T.TEXT_DIM), center=True)
            if c.growth_next() is not None:
                pct = c.insight_progress()
                bar = pygame.Rect(r.x + 4, r.bottom + 15, r.w - 8, 3)
                pygame.draw.rect(surf, (45, 38, 30), bar)
                pygame.draw.rect(surf, (255, 210, 120), (bar.x, bar.y, round(bar.w * pct), bar.h))
        surf.set_clip(None)

    def _draw_deck_list(self, surf, rects, clip_rect):
        surf.set_clip(clip_rect)
        for r, c in rects:
            if r.bottom < clip_rect.top or r.top > clip_rect.bottom:
                continue
            hot = r.collidepoint(self.mouse)
            T.frame(surf, r, 242 if hot else 220, accent=T.AMBER if hot else (92, 74, 48),
                    fill=(40, 31, 22) if hot else (26, 22, 18), corners=False)
            thumb = pygame.Rect(r.x + 6, r.y + 4, 36, 54)
            CF.blit_card(surf, thumb, c)
            tx = r.x + 50
            tw = r.w - 62
            lines = T.wrap(c.name, 14, tw, True)[:2]
            for k, line in enumerate(lines):
                T.text(surf, line, (tx, r.y + 5 + k * 17), 14, T.TEXT, True)
            meta = f"{c.rarity_name} · {c.cost_label}"
            T.text(surf, meta, (tx, r.bottom - 19), 11,
                   M.CARD_RARITY_COLOR.get(c.rarity, T.TEXT_DIM))
            if c.growth_next() is not None:
                pct = c.insight_progress()
                bar = pygame.Rect(tx, r.bottom - 6, tw, 2)
                pygame.draw.rect(surf, (45, 38, 30), bar)
                pygame.draw.rect(surf, (255, 210, 120), (bar.x, bar.y, round(bar.w * pct), bar.h))
        surf.set_clip(None)

    def _draw_preview(self, surf, run):
        panel = self.preview_panel
        T.frame(surf, panel, 235, accent=(190, 170, 120), fill=(24, 20, 16))
        T.text(surf, "Просмотр", (panel.centerx, panel.y + 12), 17, T.AMBER, True, center=True)
        card = self.preview_card
        self.preview_tag_rects = []
        if card is None:
            T.text(surf, "Здесь появится первая карта", panel.center, 15, T.TEXT_DIM, center=True)
            return
        max_w = panel.w - 28
        max_h = panel.h - 92
        w = min(max_w, round(max_h * CF.FW / CF.FH))
        h = round(w * CF.FH / CF.FW)
        r = pygame.Rect(0, 0, w, h)
        r.centerx = panel.centerx
        r.y = panel.y + 42
        CF.blit_card(surf, r, card)
        from . import cardart
        if cardart.available():
            k = r.w / CF.FW
            for b, word, st in cardart.word_boxes(card):
                tag = M.tag_id(word)
                if st != "g" or tag not in card.tag_ids:
                    continue
                sr = pygame.Rect(round(r.x + b.x * k), round(r.y + b.y * k),
                                 max(1, round(b.w * k)), max(1, round(b.h * k)))
                self.preview_tag_rects.append((sr, tag))
                if sr.collidepoint(self.mouse):
                    pygame.draw.rect(surf, (255, 240, 180), sr.inflate(3, 3), 1, border_radius=4)
        in_deck = card in run.deck
        if getattr(card, "party_shared", False):
            hint = "Общая карта отряда · её играет любой герой"
        else:
            hint = "Копия в колоде" if in_deck else "Свободная копия"
        if self.preview_tag_rects:
            hint += " · клик по тегу — фильтр"
        T.text(surf, hint, (panel.centerx, panel.bottom - 24), 12, (210, 220, 190), center=True)


class StarterDeckScreen:
    """Своя стартовая колода: 6 базовых + 4 карты 1 тира (в нормальном режиме — 12 карт).

    Компоновка: слева — собранная колода со счётчиками ×N, справа сверху — герой и пассивка,
    справа снизу — доступные карты 1 тира. Shift над картой открывает её как в забеге.
    """

    def __init__(self, game, hero, variant=None, difficulty="easy", milestone=None, focus=None):
        self.game = game
        self.data = game.data
        self.hero = hero
        self.variant = variant
        self.difficulty = difficulty
        self.milestone = milestone
        self.focus = focus
        self.h = self.data["heroes"]["heroes"][hero]
        self.basic = M.basic_starter(self.data, hero)
        self.extra = (self.basic[:1] + self.basic[2:3]) if difficulty == "normal" else []
        self.pool = [M.Card(cid, self.data["cards"]["cards"]) for cid in M.tier1_pool(self.data, hero)]
        self.pool.sort(key=lambda c: (c.name, c.cid))
        self.selected = []
        self.mouse = (0, 0)
        self.scroll = 0
        self.rects = []
        self.deck_rects = []
        self.reading = None
        self.W, self.H = T.SCREEN_W, T.SCREEN_H
        self.canvas = None
        self.card_w = 132
        self.card_h = round(self.card_w * CF.FH / CF.FW)
        self.confirm_rect = pygame.Rect(T.SCREEN_W - 300, T.SCREEN_H - 58, 270, 44)
        self.back_rect = pygame.Rect(320, T.SCREEN_H - 58, 210, 44)
        self.toast = None
        self.toast_t = 0.0
        self.max_scroll = 0

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t = max(0.0, self.toast_t - dt)
            if self.toast_t <= 0:
                self.toast = None

    @property
    def ready(self):
        return len(self.selected) == 4

    def _leave(self):
        if self.canvas is not None:
            self.canvas.reset_layout()
            self.canvas = None

    def finish(self):
        if not self.ready:
            return False
        self._leave()
        self.game.start_run(self.hero, self.variant, starter=self.basic + self.extra + self.selected,
                            difficulty=self.difficulty, milestone=self.milestone, focus=self.focus)
        return True

    def deck_ids(self):
        return self.basic + self.extra + self.selected

    def deck_counts(self):
        out = {}
        order = []
        for cid in self.deck_ids():
            if cid not in out:
                out[cid] = 0
                order.append(cid)
            out[cid] += 1
        return [(cid, out[cid]) for cid in order]

    def card_under(self):
        for r, c in self.deck_rects + self.rects:
            if r.collidepoint(self.mouse):
                return c
        return None

    def layout(self):
        gap = 9
        x0 = self.right_x + 12
        top = 326
        per = max(4, (self.right_w - 24) // (self.card_w + gap))
        rows = -(-len(self.pool) // per)
        view_h = self.H - 58 - top
        self.max_scroll = max(0, rows * (self.card_h + 8) - view_h)
        self.scroll = max(0, min(self.scroll, self.max_scroll))
        self.rects = [(pygame.Rect(x0 + (i % per) * (self.card_w + gap),
                                   top + (i // per) * (self.card_h + 8) - self.scroll,
                                   self.card_w, self.card_h), c)
                      for i, c in enumerate(self.pool)]

    def handle(self, ev):
        if reading_event(self, ev, self.card_under):
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll -= ev.y * 100
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self._leave()
                self.game.new_run()
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.finish()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.back_rect.collidepoint(ev.pos):
                self._leave()
                self.game.new_run()
                return
            if self.confirm_rect.collidepoint(ev.pos):
                self.finish()
                return
            for r, c in self.deck_rects:
                if r.collidepoint(ev.pos):
                    if c.cid in self.selected:
                        self.selected.remove(c.cid)
                    else:
                        self.toast = ("Базовые карты уже закреплены", 1.2)
                        self.toast_t = 1.2
                    return
            for r, c in self.rects:
                if r.collidepoint(ev.pos) and 300 < ev.pos[1] < T.SCREEN_H - 62:
                    if len(self.selected) >= 4:
                        self.toast = ("Уже выбраны 4 карты · щёлкните по карте в колоде, чтобы убрать", 1.4)
                        self.toast_t = 1.4
                    elif M.deck_limit_reached(c.cid, self.data["cards"]["cards"], self.deck_ids()):
                        self.toast = ("Достигнут предел копий этой карты", 1.4)
                        self.toast_t = 1.4
                    else:
                        self.selected.append(c.cid)
                    return

    def draw(self, surf):
        if G.is_canvas(surf):                                   # широкий экран: используем боковые поля
            self.canvas = surf
            nw, nh = surf.native.get_size()
            self.W = max(T.SCREEN_W, round(T.SCREEN_H * nw / max(1, nh)))
            self.H = T.SCREEN_H
            surf.set_layout(self.W, self.H)
        else:
            self.W, self.H = T.SCREEN_W, T.SCREEN_H
        self.card_w = 132 if self.W < 1500 else 150
        self.card_h = round(self.card_w * CF.FH / CF.FW)
        self.left_w = 300 if self.W < 1500 else 350
        self.right_x = 16 + self.left_w + 18
        self.right_w = self.W - self.right_x - 18
        self.back_rect = pygame.Rect(self.right_x, self.H - 58, 210, 44)
        self.confirm_rect = pygame.Rect(self.W - 300, self.H - 58, 270, 44)
        backdrop(surf, 205)
        T.text(surf, f"Стартовая колода · {self.h['name']}", (self.W // 2, 22), 27, T.AMBER,
               True, center=True, shadow=True)
        passive = (self.h.get("passives") or {}).get(self.variant, {})
        sub = " · ".join(x for x in (passive.get("name", ""), f"базовых: {len(self.basic) + len(self.extra)}",
                                     f"выбрано: {len(self.selected)}/4") if x)
        T.text(surf, sub, (self.W // 2, 53), 14, T.TEXT_DIM, center=True)

        # ---------- слева: собранная колода ----------
        lr = pygame.Rect(16, 76, self.left_w, self.H - 150)
        T.frame(surf, lr, 232, accent=T.AMBER, fill=(24, 19, 15))
        T.text(surf, f"Колода  {len(self.deck_ids())}", (lr.x + 14, lr.y + 8), 18, T.AMBER, True)
        T.text(surf, "повторяющиеся карты показаны как ×N", (lr.x + 14, lr.y + 32), 11, T.TEXT_DIM)
        self.deck_rects = []
        cw = 74 if self.left_w < 330 else 88
        ch = round(cw * CF.FH / CF.FW)
        for i, (cid, n) in enumerate(self.deck_counts()):
            c = M.Card(cid, self.data["cards"]["cards"])
            r = pygame.Rect(lr.x + 14 + (i % 3) * (cw + 10), lr.y + 58 + (i // 3) * (ch + 8), cw, ch)
            CF.blit_card(surf, r, c)
            if n > 1:
                T.text(surf, f"×{n}", (r.right - 8, r.bottom - 16), 14, T.AMBER, True, center=True)
            self.deck_rects.append((r, c))
        if not self.selected:
            T.text(surf, "Добавьте 4 карты из 1 тира", (lr.centerx, lr.bottom - 24), 12, T.TEXT_DIM, center=True)
        T.text(surf, "Клик по карте колоды — убрать выбранную копию", (lr.centerx, lr.bottom - 8), 10,
               T.TEXT_DIM, center=True)

        # ---------- справа сверху: герой и пассивка ----------
        tr = pygame.Rect(self.right_x, 76, self.right_w, 178)
        T.frame(surf, tr, 232, accent=(200, 180, 110), fill=(24, 20, 16))
        img = self.game.hero_img(self.h.get("art_sprite", self.h["sprite"]), 1.15)
        surf.blit(img, (tr.x + 16, tr.y + 18))
        T.text(surf, self.h["name"], (tr.x + 130, tr.y + 12), 24, T.AMBER, True)
        if passive:
            T.text(surf, passive.get("name", ""), (tr.x + 130, tr.y + 42), 16, (255, 220, 140), True)
            desc = passive.get("desc", "")
        else:
            desc = ""
        about = self.h.get("about", "")
        rule = self.h.get("rule", "")
        tx = tr.x + 130
        tw = tr.right - tx - 18
        lines = T.wrap(about, 13, tw)[:2] + (T.wrap(desc, 13, tw)[:2] if desc else [])
        for i, ln in enumerate(lines[:4]):
            T.text(surf, ln, (tx, tr.y + 68 + i * 16), 13, T.TEXT_DIM)
        for i, ln in enumerate(T.wrap(rule, 12, tw)[:2]):
            T.text(surf, ln, (tx, tr.bottom - 38 + i * 14), 12, (200, 190, 170))

        # ---------- справа снизу: доступные карты ----------
        br = pygame.Rect(self.right_x, 264, self.right_w, self.H - 330)
        T.frame(surf, br, 232, accent=(120, 170, 220), fill=(20, 18, 16))
        T.text(surf, "Доступные карты · 1 тир", (br.x + 14, br.y + 8), 16, (150, 210, 255), True)
        T.text(surf, "Клик — добавить · Shift — читать · колесо — прокрутка",
               (br.x + 14, br.y + 28), 13, T.TEXT_DIM)
        self.layout()
        clip = pygame.Rect(br.x + 8, br.y + 46, br.w - 16, br.h - 52)
        surf.set_clip(clip)
        for r, c in self.rects:
            if r.bottom < clip.top or r.top > clip.bottom:
                continue
            CF.blit_card(surf, r, c)
            n = self.selected.count(c.cid)
            if n:
                T.text(surf, f"×{n}", (r.right - 8, r.bottom - 16), 14, T.AMBER, True, center=True)
        surf.set_clip(None)
        T.scroll_track(surf, clip, self.scroll, self.max_scroll)

        if self.toast:
            T.text(surf, self.toast[0], (self.W // 2, self.H - 88), 14, (255, 180, 120),
                   center=True, shadow=True)
        button(surf, self.back_rect, "Назад (Esc)", self.mouse)
        button(surf, self.confirm_rect, "В подземелье" if self.ready else f"Выберите ещё {4 - len(self.selected)}",
               self.mouse, on=self.ready, primary=True)
        if self.reading is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)


class NormalModeIntro:
    """Короткое объяснение нормального режима: золото → блистеры → альбом → колода."""

    ROWS = (
        ("Золото", "Обычный бой даёт золото; карточной награды после него больше нет."),
        ("Блистеры", "Элита даёт редкий блистер, страж — эпический. Ещё паки продаёт торговец."),
        ("Вскрытие", "Закрытые блистеры открываются отдельной кнопкой · B, когда удобно."),
        ("Альбом", "Вскрытые карты попадают в альбом. В колоду берутся конкретные копии вручную."),
        ("Колода", "Минимум 12 карт, максимума нет. Собирай колоду под следующего противника."),
        ("Костёр", "Костёр даёт отдых или прозрение карты; магазин продаёт паки и предметы."),
    )

    def __init__(self, game, hero, variant=None, difficulty="normal", milestone=None, focus=None):
        self.game = game
        self.hero = hero
        self.variant = variant
        self.difficulty = difficulty
        self.milestone = milestone
        self.focus = focus
        self.mouse = (0, 0)
        self.btn = pygame.Rect(T.SCREEN_W // 2 - 120, T.SCREEN_H - 82, 240, 46)

    def update(self, dt):
        pass

    def done(self):
        from ui import settings
        settings.SETTINGS["descent_normal_intro"] = True
        if getattr(self.game, "save_settings", True):
            settings.save()
        self.game.open_starter(self.hero, self.variant, self.difficulty, milestone=self.milestone,
                               focus=self.focus)

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
            self.done()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.btn.collidepoint(ev.pos):
            self.done()

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        backdrop(surf, 208)
        cx = sw // 2
        T.text(surf, "Нормальный режим", (cx, 54), 36, T.AMBER, True, center=True, shadow=True)
        T.text(surf, "Блистеры, альбом и своя колода", (cx, 96), 17, T.TEXT_DIM, center=True)
        panel = pygame.Rect(cx - 390, 132, 780, 450)
        T.frame(surf, panel, 240, accent=(190, 165, 110), fill=(24, 20, 16))
        y = panel.y + 24
        for i, (head, text) in enumerate(self.ROWS):
            circle = (panel.x + 34, y + 17)
            pygame.draw.circle(surf, (52, 40, 25), circle, 15)
            pygame.draw.circle(surf, (210, 175, 105), circle, 15, 1)
            T.text(surf, str(i + 1), circle, 14, (255, 225, 160), True, center=True)
            T.text(surf, head, (panel.x + 62, y), 17, T.AMBER, True)
            for k, line in enumerate(T.wrap(text, 15, panel.w - 96)[:2]):
                T.text(surf, line, (panel.x + 62, y + 23 + k * 19), 14, T.TEXT)
            y += 67
        T.text(surf, "Это короткое объяснение показывается один раз.", (cx, panel.bottom - 24), 12,
               T.TEXT_DIM, center=True)
        self.btn.center = (cx, sh - 56)
        button(surf, self.btn, "Понятно", self.mouse, primary=True)


class HeroSelect:
    """Выбор героя перед спуском: у каждого своя механика; у Охотницы стиль задают карты-улучшения."""

    def __init__(self, game):
        self.game = game
        self.data = game.data
        self.order = self.data["heroes"]["order"]
        self.heroes = self.data["heroes"]["heroes"]
        self.pick = self.order[0]
        self.variant = {hid: next(iter(h.get("passives") or {}), None) for hid, h in self.heroes.items()}
        self.mouse = (0, 0)
        self.hits = []
        self.go = pygame.Rect(0, 0, 454, 48)
        self.cont = pygame.Rect(0, 0, 264, 42)
        self.sound_rect = pygame.Rect(0, 0, 211, 38)
        self.atlas_rect = pygame.Rect(0, 0, 193, 42)
        self.sandbox_rect = pygame.Rect(0, 0, 193, 38)
        self.party_rect = pygame.Rect(0, 0, 138, 30)
        self.rush_rect = pygame.Rect(0, 0, 324, 36)
        self.diff_rect = pygame.Rect(0, 0, 365, 34)
        self.milestone_rect = pygame.Rect(229, 24, 110, 38)
        self.focus_rect = pygame.Rect(0, 0, 90, 38)
        self.focus = None
        self.difficulty = "easy"
        self.max_milestone = MS.clamp(game.profile.get("max_milestone", MS.DEFAULT))
        self.milestone = min(MS.clamp(game.profile.get("last_milestone", MS.DEFAULT)),
                             self.max_milestone)
        self.saved = game.has_save()

    def update(self, dt):
        pass

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.atlas_rect.collidepoint(ev.pos):
                self.game.open_atlas()
                return
            if self.sandbox_rect.collidepoint(ev.pos):
                self.game.open_sandbox()
                return
            if self.party_rect.collidepoint(ev.pos):
                self.game.open_party()
                return
            if self.rush_rect.collidepoint(ev.pos):
                self.start_rush()
                return
            if self.diff_rect.collidepoint(ev.pos):
                self.difficulty = "normal" if self.difficulty == "easy" else "easy"
                return
            if self.milestone_rect.collidepoint(ev.pos):
                self.cycle_milestone()
                return
            if self.milestone >= 3 and self.focus_rect.collidepoint(ev.pos):
                self.open_focus()
                return
            if self.sound_rect.collidepoint(ev.pos):
                if getattr(self.game, "sound", None) is not None:
                    self.game.sound.toggle()
                return
            if self.go.collidepoint(ev.pos):
                self.start()
                return
            if self.saved and self.cont.collidepoint(ev.pos):
                self.game.continue_run()
                return
            for r, what in reversed(self.hits):          # варианты лежат внутри карточки героя — они первыми
                if r.collidepoint(ev.pos):
                    if what[0] == "hero" and what[1] != self.pick:
                        self.focus = None
                    self.pick = what[1]
                    if what[0] == "variant":
                        self.variant[what[1]] = what[2]
                    elif what[0] == "elf_theme":
                        if getattr(self.game, "save_settings", True):
                            settings.put("elf_theme", what[2])
                        else:
                            settings.SETTINGS["elf_theme"] = what[2]
                    return
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.open_pause()
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.start()
            elif ev.key == pygame.K_t:
                self.game.open_sandbox()
            elif ev.key == pygame.K_r:
                self.start_rush()
            elif ev.key == pygame.K_n:
                self.difficulty = "normal" if self.difficulty == "easy" else "easy"
            elif ev.key == pygame.K_v:
                self.cycle_milestone()
            elif ev.key == pygame.K_f and self.milestone >= 3:
                self.open_focus()
            elif ev.key == pygame.K_c and self.saved:
                self.game.continue_run()
            elif pygame.K_1 <= ev.key <= pygame.K_9 and ev.key - pygame.K_1 < len(self.order):
                self.pick = self.order[ev.key - pygame.K_1]

    def cycle_milestone(self):
        if self.max_milestone <= MS.DEFAULT:
            return
        n = self.milestone + 1
        if n > self.max_milestone:
            n = MS.DEFAULT
        self.milestone = n

    def _focus_options(self):
        h = self.heroes[self.pick]
        ids = set(h.get("starter", ())) | set(h.get("rewards", ()))
        for group in (h.get("rewards_by_variant") or {}).values():
            ids.update(group or ())
        for group in (h.get("starter_by_variant") or {}).values():
            ids.update(group or ())
        ids.update(self.data["cards"].get("neutral", ()))
        counts = Counter()
        for cid in ids:
            d = self.data["cards"]["cards"].get(cid)
            if d:
                counts.update(M.card_tag_ids(d))
        tags = [tag for tag, n in counts.most_common()
                if n >= 3 and tag not in ("unique", "exhaust", "retain",
                                          "ephemeral", "finale", "unactivatable")][:6]
        opts = [(f"{M.tag_label(tag)}\nТег · двойной вес", None,
                 {"kind": "tag", "value": tag}) for tag in tags]
        for rarity in (1, 2, 3, 4):
            opts.append((f"{M.CARD_RARITY_NAME[rarity]}\nРедкость · двойной вес", None,
                         {"kind": "rarity", "value": rarity}))
        return opts

    def open_focus(self):
        if self.milestone < 3:
            return

        def picked(focus):
            self.focus = focus
            self.game.scene = self

        self.game.scene = ChoiceScreen(
            self.game, "Фокус забега",
            "Выберите тег или редкость: двойной вес в обычных блистерах и наградах. "
            "Особые паки не затрагиваются.",
            self._focus_options(), picked, skip=lambda: setattr(self.game, "scene", self))

    def focus_label(self):
        if not self.focus:
            return "Фокус"
        value = self.focus["value"]
        if self.focus["kind"] == "tag":
            label = M.tag_label(value)
            return f"Ф: {label[:5] + '.' if len(label) > 6 else label}"
        short = {1: "Обыч.", 2: "Необыч.", 3: "Редк.", 4: "Лег."}
        return f"Ф: {short.get(value, value)}"

    def start(self):
        self.game.open_starter(self.pick, self.variant.get(self.pick), self.difficulty,
                               milestone=self.milestone, focus=self.focus)

    def start_rush(self):
        self.game.start_boss_rush(self.pick, self.variant.get(self.pick), self.difficulty)

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        neutral = HM.skin("merc")
        self.go.center = (sw // 2, sh - 39)
        self.cont.midright = (sw - 28, sh - 39)
        self.sound_rect.topright = (sw - 28, 24)
        self.atlas_rect.midleft = (28, sh - 39)
        self.sandbox_rect.midleft = (28, 24)
        self.milestone_rect.midleft = (229, 24)
        self.rush_rect.midright = (sw - 28, sh - 77)
        self.party_rect.midbottom = (sw // 2, self.go.top - 4)
        self.diff_rect.midleft = (28, sh - 76)
        backdrop(surf, 139, full=True)
        title = pygame.Rect(sw // 2 - 291, 15, 582, 53)
        HM.banner(surf, title, "Кто спустится в подземелье?", neutral, 29)
        HM.button(surf, self.sound_rect, f"Звук: {audio.volume_text()} · F10", self.mouse, neutral)
        HM.button(surf, self.atlas_rect, "Атлас · F2", self.mouse, neutral)
        HM.button(surf, self.sandbox_rect, "Полигон · T", self.mouse, neutral)
        HM.button(surf, self.milestone_rect, f"Веха {self.milestone}", self.mouse, neutral)
        self.focus_rect.topright = (sw - 250, 24)
        if self.milestone >= 3:
            HM.button(surf, self.focus_rect, self.focus_label(), self.mouse, neutral)
        HM.button(surf, self.diff_rect, f"{'Нормальный · блистеры' if self.difficulty == 'normal' else 'Обычный · карты за победу'} · N",
                  self.mouse, neutral)
        self.hits = []
        n = len(self.order)
        gap = 16
        w = min(320, (sw - 48 - (n - 1) * gap) // n)
        x0 = (sw - n * w - (n - 1) * gap) // 2
        hint = None
        cfg = MS.get(self.milestone)
        milestone_hint = None
        if self.milestone_rect.collidepoint(self.mouse):
            milestone_hint = (f"Веха {self.milestone}: {cfg['name']}",
                              f"{cfg['about']}  Открыто до вехи {self.max_milestone}. V — сменить.",
                              neutral, self.milestone_rect)
        focus_hint = None
        if self.milestone >= 3 and self.focus_rect.collidepoint(self.mouse):
            focus_hint = ("Фокус забега",
                          f"{self.focus_label()}. Двойной вес в обычных блистерах и наградах; "
                          "особые паки не затрагиваются. F — выбрать.",
                          neutral, self.focus_rect)
        for i, hid in enumerate(self.order):
            h = self.heroes[hid]
            r = pygame.Rect(x0 + i * (w + gap), 78 if hid == self.pick else 87, w, 438)
            style = HM.skin(hid)
            state = "selected" if hid == self.pick else "hover" if r.collidepoint(self.mouse) else "idle"
            HM.blit_frame(surf, HM.frame(hid, r.size, state, style), r.topleft)
            if hid == self.pick:
                pygame.draw.rect(surf, T.AMBER, r, 3, border_radius=8)
                marker = pygame.Rect(r.x + 10, r.y + 10, 88, 26)
                T.frame(surf, marker, 244, accent=T.AMBER, corners=False)
                T.text(surf, "Выбран", marker.center, 15, T.AMBER, True, center=True)
            self.hits.append((r, ("hero", hid)))
            if hid not in HM.SCENES:
                img = self.game.hero_img(h.get("art_sprite", h["sprite"]), 1.6)
                surf.blit(img, img.get_rect(midbottom=(r.centerx, r.y + HM.SCENE_HEIGHT)))
            ribbon = pygame.Rect(r.x + 11, r.y + 183, r.w - 22, 38)
            HM.banner(surf, ribbon, h["name"], style, 24)
            T.text(surf, f"HP {h['hp']} · " + ("жар вместо энергии" if h.get("mechanic") == "heat"
                                              else "свитки без цены" if h.get("mechanic") == "idols"
                                              else f"энергия {h.get('energy', 3)}"),
                   (r.centerx, r.y + 230), 14, style.p["dim"], center=True)
            pygame.draw.line(surf, style.p["metal"][1], (r.x + 16, r.y + 246), (r.right - 16, r.y + 246))
            passives = h.get("passives")
            if passives:
                compact = len(passives) > 3
                step = 39 if compact else 62
                y = r.bottom - 22 - step * len(passives)
                for k, (pid, p) in enumerate(passives.items()):
                    pr = pygame.Rect(r.x + 14, y + k * step, w - 28, step - 6)
                    on = self.variant[hid] == pid
                    hot = pr.collidepoint(self.mouse)
                    HM.control(surf, pr, style, chosen=on, hot=hot)
                    T.text(surf, p["name"], pr.center, 15, T.AMBER if on else T.TEXT, True, center=True)
                    if hot:
                        hint = (p["name"], p["desc"], style, pr)
                    self.hits.append((pr, ("variant", hid, pid)))
            else:                                               # стартовые карты — лица
                seen = list(dict.fromkeys(h["starter"]))[:5]
                total = len(seen)
                cw = min(70, (w - 24) // total - 6)
                ch = int(cw * CF.FH / CF.FW)
                caption = r.bottom - (126 if hid == "elf" else 27)
                y = caption - 12 - ch
                sx = r.centerx - (total * (cw + 6) - 6) // 2
                for k, cid in enumerate(seen):
                    cr = pygame.Rect(sx + k * (cw + 6), y, cw, ch)
                    CF.blit_card(surf, cr, M.Card(cid, self.game.run_defs()))
                T.text(surf, "стартовые карты", (r.centerx, caption), 12, (210, 195, 179), center=True)
                if hid == "elf":
                    self.draw_elf_themes(surf, r, style)
        h = self.heroes[self.pick]
        details = pygame.Rect(x0, 536, sw - 2 * x0, 150)
        T.frame(surf, details, 244, accent=T.AMBER)
        T.text(surf, h["name"], (details.x + 20, details.y + 9), 23, T.AMBER, True)
        body = pygame.Rect(details.x + 20, details.y + 44, details.w // 3 - 32, 96)
        HM.paragraph(surf, h["about"], body, 17, T.TEXT, minimum=15)
        rule = pygame.Rect(body.right + 26, details.y + 18, details.right - body.right - 50, 116)
        variant = (h.get("passives") or {}).get(self.variant[self.pick])
        description = h["rule"] + ("  " + variant["name"] + " · " + variant["desc"] if variant else "")
        HM.paragraph(surf, description, rule, 17, T.TEXT, minimum=15)
        label = f"Начать спуск: {h['name']}"
        if h.get("passives"):
            label += f" · {h['passives'][self.variant[self.pick]]['name']}"
        HM.button(surf, self.rush_rect, "Испытание · все стражи · R", self.mouse, neutral)
        HM.button(surf, self.party_rect, "Отряд", self.mouse, neutral)
        HM.button(surf, self.go, label, self.mouse, HM.skin(self.pick), primary=True)
        if self.saved:                                     # сохранённый забег — продолжить
            HM.button(surf, self.cont, "Продолжить забег (C)", self.mouse, neutral)
        hint = hint or milestone_hint or focus_hint
        if hint:
            HM.tooltip(surf, *hint, pygame.Rect(0, 0, sw, sh))

    def draw_elf_themes(self, surf, card, style):
        T.text(surf, "Интерфейс эльфа", (card.centerx, card.bottom - 106), 15, style.p["title"], True,
               center=True)
        for i, (theme, title) in enumerate((("grove", "Роща светлячков"), ("moon", "Сад лунных бутонов"))):
            r = pygame.Rect(card.x + 19, card.bottom - 90 + i * 34, card.w - 38, 30)
            chosen = settings.SETTINGS["elf_theme"] == theme
            HM.control(surf, r, style, chosen=chosen, hot=r.collidepoint(self.mouse))
            T.text(surf, title, r.center, 14, style.p["title"] if chosen else T.TEXT, True, center=True)
            self.hits.append((r, ("elf_theme", "elf", theme)))
