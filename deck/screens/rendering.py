import os
import pygame
from ui import settings, widgets
from ui.stop_scene import has_layers
from ui import theme as T
from .. import cardface as CF
from .. import gfx as G
from .. import model as M
from .. import skin as SK


GOLD = (240, 200, 80)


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
              "curse": (200, 150, 255), "hex": (200, 150, 255), "drown": (120, 160, 255), "summon": (200, 230, 140),
              "idle": (170, 180, 170)}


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
    from .. import model as M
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
        from .. import model as M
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
        from .. import model as M
        c = self.card
        d = c.d
        out = [(name, expl, CF.GOLD) for name, expl in M.keywords(c)]
        cat = {"basic": "Базовая", "neutral": "Нейтральная", "hero": "Классовая",
               "token": "Служебная"}.get(c.category, c.category)
        out.insert(0, ("Редкость", " · ".join(dict.fromkeys((c.rarity_name, cat))),
                       M.CARD_RARITY_COLOR.get(c.rarity, M.CARD_RARITY_COLOR[1])))
        if c.seal:
            from .. import card_seals
            out.insert(1, (f"Печать: {card_seals.label(c.seal)}", card_seals.text(c.seal),
                           (255, 196, 110)))
        from .. import cardart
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

    def lookup(self, word, style="k"):
        from .. import model as M
        return M.lookup(word, style)

    def word_at(self, mouse):
        """Выделенное слово карты под мышью: (экранный rect, слово, стиль) или None."""
        from .. import cardart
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
        from .. import model as M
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
        info = self.lookup(hover[1], hover[2]) if hover else None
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
        from .. import model as M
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
    toggle = getattr(r, "toggle_target", None)
    if toggle is not None:
        new = toggle(ev)
        if new is not None:
            new.mouse = getattr(screen, "mouse", None)
            screen.reading = new
            return True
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
    from .. import model as M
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
        from ..items import counter_of
        return counter_of(run, r, battle)

    def bar(self, surf, run, pos, mouse, battle=None, right=False):
        """Значки предметов в ряд от pos (right — ряд кончается в pos); под мышью — подсказка."""
        from ..items import RARITY_COLOR, RARITY_NAME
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
            from ..items import about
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
        from ..items import RARITY_COLOR, RARITY_NAME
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
            from ..items import about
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
