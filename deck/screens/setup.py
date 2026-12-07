"""Подготовка к спуску: герой, сложность, веха и фокус.

Экран последовательно ведёт по четырём шагам и только собирает параметры
забега; запуск остаётся за ``game.open_starter``. Арт пока заглушечный:
существующие рамки героев, панели и текст.
"""
import inspect
from collections import Counter

import pygame

from ui import theme as T

from .. import focus as F
from .. import hero_menu_art as HM
from .. import milestones as MS
from .. import model as M
from .rewards import ChoiceScreen
from .rendering import backdrop, wide_layout
from . import common

DIFFICULTY_LABELS = {
    "easy": "Обычный · карты за победу",
    "normal": "Нормальный · блистеры",
}
FOCUS_LOCKED = "Фокус откроется на вехе 3."


def _takes_positional(callback):
    """Принимает ли обратный вызов хотя бы один позиционный аргумент."""
    try:
        params = inspect.signature(callback).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
               for p in params)


class RunSetupScreen:
    """Параметры нового забега. Возврат к герою передаёт текущий выбор в лагерь."""

    def __init__(self, game, hero, variant, difficulty, milestone, focus, back):
        self.game = game
        self.hero = hero
        self.variant = variant
        self.difficulty = difficulty if difficulty in DIFFICULTY_LABELS else "easy"
        profile = getattr(game, "profile", None) or {}
        self.max_milestone = MS.clamp(profile.get("max_milestone", MS.DEFAULT))
        start = profile.get("last_milestone", MS.DEFAULT) if milestone is None else milestone
        self.milestone = min(MS.clamp(start), self.max_milestone)
        self.focus = F.normalize(focus) if MS.has_unlock(self.milestone, "focus") else None
        self.back = back
        self.mouse = (0, 0)
        self.t = 0.0
        self._style_cache = None

        self.hero_btn = pygame.Rect(0, 0, 0, 0)
        self.diff_rects = {"easy": pygame.Rect(0, 0, 0, 0), "normal": pygame.Rect(0, 0, 0, 0)}
        self.prev_rect = pygame.Rect(0, 0, 0, 0)
        self.ms_rect = pygame.Rect(0, 0, 0, 0)
        self.next_rect = pygame.Rect(0, 0, 0, 0)
        self.focus_rect = pygame.Rect(0, 0, 0, 0)
        self.start_rect = pygame.Rect(0, 0, 0, 0)
        self.back_rect = pygame.Rect(0, 0, 0, 0)

    # ---------- состояние ----------

    @property
    def focus_available(self):
        return MS.has_unlock(self.milestone, "focus")

    def update(self, dt):
        self.t += dt

    def set_difficulty(self, value):
        if value in DIFFICULTY_LABELS:
            self.difficulty = value
        return self.difficulty

    def toggle_difficulty(self):
        self.difficulty = "normal" if self.difficulty == "easy" else "easy"
        return self.difficulty

    def cycle_milestone(self, step=1):
        """Только открытые вехи; после последней — снова первая."""
        span = self.max_milestone - MS.DEFAULT + 1
        if span > 1:
            self.milestone = MS.DEFAULT + (self.milestone - MS.DEFAULT + step) % span
        return self.milestone

    def focus_label(self):
        if not self.focus:
            return "Фокус: не выбран"
        value = self.focus["value"]
        if self.focus["kind"] == "tag":
            return f"Фокус: {M.tag_label(value)}"
        return f"Фокус: {M.CARD_RARITY_NAME.get(value, value)}"

    def hero_data(self):
        data = getattr(self.game, "data", None) or {}
        heroes = (data.get("heroes") or {}).get("heroes") or {}
        return heroes.get(self.hero) or {}

    def variant_data(self):
        return (self.hero_data().get("passives") or {}).get(self.variant) or {}

    def _focus_options(self):
        """6 самых частых тегов героя и 4 редкости — как в HeroSelect._focus_options.

        Подписи в одну строку: ChoiceScreen на 1280 иначе раскладывает десять
        двухстрочных вариантов в четыре ряда и выходит за нижний край.
        """
        data = getattr(self.game, "data", None) or {}
        cards = data.get("cards") or {}
        h = self.hero_data()
        ids = set(h.get("starter", ())) | set(h.get("rewards", ()))
        for group in (h.get("rewards_by_variant") or {}).values():
            ids.update(group or ())
        for group in (h.get("starter_by_variant") or {}).values():
            ids.update(group or ())
        ids.update(cards.get("neutral", ()))
        counts = Counter()
        for cid in ids:
            d = (cards.get("cards") or {}).get(cid)
            if d:
                counts.update(M.card_tag_ids(d))
        tags = [tag for tag, n in counts.most_common()
                if n >= 3 and tag not in ("unique", "exhaust", "retain",
                                          "ephemeral", "finale", "unactivatable")][:6]
        opts = [(f"{M.tag_label(tag)} · тег", None, {"kind": "tag", "value": tag})
                for tag in tags]
        for rarity in (1, 2, 3, 4):
            opts.append((f"{M.CARD_RARITY_NAME[rarity]} · редкость", None,
                         {"kind": "rarity", "value": rarity}))
        return opts

    # ---------- переходы ----------

    def _leave(self, where=None):
        if self.back is None:
            return
        if where is not None and _takes_positional(self.back):
            self.back(where)
        else:
            self.back()

    def change_hero(self):
        self._leave("hero")

    def go_back(self):
        self._leave()

    def open_focus(self):
        if not self.focus_available:
            return False

        def picked(value):
            self.focus = value
            self.game.scene = self

        self.game.scene = ChoiceScreen(
            self.game, "Фокус забега",
            "Выберите тег или редкость: двойной вес в обычных блистерах и наградах. "
            "Особые паки не затрагиваются.",
            self._focus_options(), picked,
            skip=lambda: setattr(self.game, "scene", self), skip_label="Назад")
        return True

    def start(self):
        focus = self.focus if self.focus_available else None
        return self.game.open_starter(self.hero, self.variant, self.difficulty,
                                      milestone=self.milestone, focus=focus)

    # ---------- ввод ----------

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.hero_btn.collidepoint(ev.pos):
                self.change_hero()
            elif self.diff_rects["easy"].collidepoint(ev.pos):
                self.set_difficulty("easy")
            elif self.diff_rects["normal"].collidepoint(ev.pos):
                self.set_difficulty("normal")
            elif self.prev_rect.collidepoint(ev.pos):
                self.cycle_milestone(-1)
            elif self.next_rect.collidepoint(ev.pos) or self.ms_rect.collidepoint(ev.pos):
                self.cycle_milestone(1)
            elif self.focus_available and self.focus_rect.collidepoint(ev.pos):
                self.open_focus()
            elif self.start_rect.collidepoint(ev.pos):
                self.start()
            elif self.back_rect.collidepoint(ev.pos):
                self.go_back()
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.go_back()
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.start()
            elif ev.key == pygame.K_n:
                self.toggle_difficulty()
            elif ev.key == pygame.K_v:
                self.cycle_milestone(1)
            elif ev.key == pygame.K_f:
                self.open_focus()

    # ---------- отрисовка ----------

    def _style(self):
        if self._style_cache is None:
            try:
                self._style_cache = HM.skin(self.hero)
            except Exception:
                self._style_cache = HM.skin("merc")
        return self._style_cache

    def _button(self, surf, rect, label, primary=False):
        style = self._style()
        if primary:
            common.primary_button(surf, rect, label, self.mouse, style=style)
        else:
            common.back_button(surf, rect, label, self.mouse, style=style)

    def _arrow(self, surf, rect, glyph, enabled):
        common.back_button(surf, rect, glyph, self.mouse, enabled=enabled, style=self._style())

    def _panel(self, surf, rect, number, title):
        T.frame(surf, rect, 240, accent=T.AMBER, fill=common.PANEL_FILL)
        T.badge(surf, str(number), (rect.x + 26, rect.y + 24), 14)
        T.text(surf, title, (rect.x + 48, rect.y + 13), 19, T.AMBER, True)

    def _hint(self, surf, label, right, y):
        T.text(surf, label, (right - T.font(14).size(label)[0], y), 14, T.TEXT_DIM)

    def _first_line(self, text, size, width):
        lines = T.wrap(text, size, width)
        return lines[0] if lines else ""

    def draw_hero(self, surf, r):
        self._panel(surf, r, 1, "Герой")
        hero = self.hero_data()
        name = hero.get("name", self.hero)
        T.text(surf, name, (r.x + 24, r.y + 44), 24, T.AMBER, True)
        idea = hero.get("about") or hero.get("rule") or "Герой без описания."
        text_w = max(180, r.w - 410)
        for i, line in enumerate(T.wrap(idea, 15, text_w)[:2]):
            T.text(surf, line, (r.x + 24, r.y + 76 + i * 19), 15, T.TEXT)
        variant = self.variant_data()
        if variant:
            line = f"Вариант: {variant.get('name', '')}"
            if variant.get("desc"):
                line += f" — {variant['desc']}"
        elif hero.get("passives"):
            line = "Вариант не выбран"
        else:
            line = "У героя нет вариантов"
        T.text(surf, self._first_line(line, 14, text_w), (r.x + 24, r.y + 118), 14, T.TEXT_DIM)

        port = pygame.Rect(r.right - 126, r.y + 26, 92, 92)
        if self.hero in HM.SCENES:
            img = self._style().art("portrait")
            if img is not None:
                surf.blit(pygame.transform.smoothscale(img, port.size), port.topleft)
            else:
                T.text(surf, "арт: портрет", port.center, 14, T.TEXT_DIM, center=True)
        else:
            T.frame(surf, port, 240, accent=T.AMBER_DIM, fill=(16, 14, 12))
            T.text(surf, name[:1].upper(), port.center, 34, T.AMBER, True, center=True)

        self.hero_btn = pygame.Rect(r.right - 374, r.y + 52, 230, 40)
        self._button(surf, self.hero_btn, "Сменить героя")

    def draw_difficulty(self, surf, r):
        self._panel(surf, r, 2, "Сложность")
        self._hint(surf, "N — сменить", r.right - 24, r.y + 16)
        bw = (r.w - 60) // 2
        y = r.y + 48
        self.diff_rects = {
            "easy": pygame.Rect(r.x + 24, y, bw, 44),
            "normal": pygame.Rect(r.x + 36 + bw, y, bw, 44),
        }
        for key in ("easy", "normal"):
            rect = self.diff_rects[key]
            chosen = self.difficulty == key
            HM.control(surf, rect, self._style(), chosen=chosen, hot=rect.collidepoint(self.mouse))
            label = ("●  " if chosen else "") + DIFFICULTY_LABELS[key]
            T.text(surf, label, rect.center, 17, T.AMBER if chosen else T.TEXT, chosen, center=True)

    def draw_milestone(self, surf, r):
        self._panel(surf, r, 3, "Веха")
        self._hint(surf, "V — сменить", r.right - 24, r.y + 16)
        y = r.y + 48
        self.prev_rect = pygame.Rect(r.x + 24, y, 44, 44)
        self.ms_rect = pygame.Rect(r.x + 76, y, 178, 44)
        self.next_rect = pygame.Rect(r.x + 262, y, 44, 44)
        self._arrow(surf, self.prev_rect, "<", self.max_milestone > MS.DEFAULT)
        T.frame(surf, self.ms_rect, 245, accent=T.AMBER, fill=(48, 36, 24))
        T.text(surf, f"Веха {self.milestone}", self.ms_rect.center, 18, T.AMBER, True, center=True)
        self._arrow(surf, self.next_rect, ">", self.max_milestone > MS.DEFAULT)

        cfg = MS.get(self.milestone)
        x = r.x + 330
        w = r.right - 24 - x
        T.text(surf, f"{self.milestone} · {cfg['name']}", (x, r.y + 40), 20, T.AMBER, True)
        T.text(surf, self._first_line(f"Вызов: {cfg['challenge']}", 14, w), (x, r.y + 76),
               14, T.TEXT)
        T.text(surf, self._first_line(f"Новое: {cfg['opportunity']}", 14, w), (x, r.y + 100),
               14, T.TEXT)
        special = {3: "tag", 4: "rare_only", 5: "legendary_only"}.get(self.milestone)
        if special and self.difficulty == "normal":
            offer = M.BLISTER_INFO[special]
            T.text(surf, f"{offer['name']} у торговца · {offer['price']} золота",
                   (x, r.y + 124), 14, T.TEXT_DIM)

    def draw_focus(self, surf, r):
        self._panel(surf, r, 4, "Фокус")
        if self.focus_available:
            text = "Тег или редкость получает двойной вес в обычных блистерах и наградах."
            for i, line in enumerate(T.wrap(text, 15, r.w - 400)[:2]):
                T.text(surf, line, (r.x + 24, r.y + 48 + i * 20), 15, T.TEXT)
            self.focus_rect = pygame.Rect(r.right - 360, r.y + 30, 336, 44)
            self._button(surf, self.focus_rect, f"{self.focus_label()} · F")
        else:
            self.focus_rect = pygame.Rect(0, 0, 0, 0)
            T.text(surf, FOCUS_LOCKED, (r.x + 24, r.y + 48), 15, T.TEXT_DIM)

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        backdrop(surf, 150, full=True)
        common.title(surf, "Подготовка к спуску", "Четыре шага перед входом в подземелье",
                     width=sw, y=26)

        width = min(980, sw - 64)
        x = (sw - width) // 2
        hero = pygame.Rect(x, 86, width, 142)
        diff = pygame.Rect(x, hero.bottom + 12, width, 110)
        ms = pygame.Rect(x, diff.bottom + 12, width, 150)
        focus = pygame.Rect(x, ms.bottom + 12, width, 100)
        self.draw_hero(surf, hero)
        self.draw_difficulty(surf, diff)
        self.draw_milestone(surf, ms)
        self.draw_focus(surf, focus)

        name = self.hero_data().get("name", self.hero)
        bits = [name, DIFFICULTY_LABELS[self.difficulty], f"Веха {self.milestone}"]
        if self.focus_available and self.focus:
            bits.append(self.focus_label())
        summary = pygame.Rect(x, focus.bottom + 12, width, 42)
        T.frame(surf, summary, 218, corners=False)
        T.text(surf, " · ".join(bits), summary.center, 16, T.TEXT, center=True)

        self.back_rect = pygame.Rect(sw // 2 - 300, sh - 64, 200, 46)
        self.start_rect = pygame.Rect(sw // 2 - 80, sh - 66, 380, 50)
        self._button(surf, self.back_rect, "Назад · Esc")
        self._button(surf, self.start_rect, "Спуститься · Enter", primary=True)
