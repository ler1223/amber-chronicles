"""Меню Эльфа, просмотр колод и испытания без вложенного выбора стража."""
import pygame

from deck import model as M
from deck.screens.rendering import wide_layout
from ui import theme as T
from ui.sprites import SpriteBank
from .imprints import GLOBALS, decorate
from .lobby import fit_line, portrait
from .notes import NoteEditor, draw_note_mark
from .panels import (Page, GroveInspector, GREEN, GOLD, PAPER, DIM, button, card_grid,
                     draw_face, frame, lines, pixel_target, draw_backdrop)
from .trials import TRIAL_ORDER, TRIAL_BOSSES, TRIAL_ENEMIES, chip_cards, record_text, medal_text
from .wild_cards import CARDS


def tile(surf, rect, selected, hot):
    T.frame(surf, rect, 247, accent=GOLD if selected else GREEN if hot else (93, 111, 95),
            fill=(48, 47, 31) if selected else (29, 55, 47) if hot else (15, 32, 31),
            corners=False, radius=7)


class Menu(Page):
    def __init__(self, game, back):
        super().__init__(game, "", "", [], back)
        self.j = game.journey
        self.boxes = {}
        self.relayout(1280, 800)

    def relayout(self, width, height):
        self.x = width // 2 - 600
        self.boxes["back"] = pygame.Rect(self.x, 25, 148, 42)

    def hit(self, pos):
        return next((k for k, r in self.boxes.items() if r.collidepoint(pos)), None)

    def handle(self, ev):
        if self.reading:
            return super().handle(ev)
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.back()
            elif ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                self.inspect_face(self.hit(self.mouse))
            else:
                self.key(ev.key)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed_button = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            hit = self.hit(ev.pos)
            pressed, self.pressed_button = self.pressed_button, None
            if hit is not None and hit == pressed:
                if hit == "back":
                    self.back()
                elif not self.inspect_face(hit):
                    self.activate(hit)

    def inspect_face(self, hit):
        if isinstance(hit, tuple) and hit[0] == "face":
            c, marks = self.cards[hit[1]]
            self.reading = GroveInspector(self.game, c, preview=marks)
            return True

    def clear_faces(self):
        self.boxes = {k: v for k, v in self.boxes.items() if not isinstance(k, tuple) or k[0] != "face"}

    def draw_reader(self, surf):
        if isinstance(self.reading, GroveInspector):
            self.reading.draw(surf, self.mouse)
        elif self.reading:
            self.reading.draw(surf)

    def draw_cards(self, surf, area):
        self.clear_faces()
        for i, (rect, (c, marks)) in enumerate(card_grid(self.cards, area, max_width=171)):
            self.boxes["face", i] = rect
            if rect.collidepoint(self.mouse):
                rect = rect.inflate(10, 15).move(0,-5)
                pygame.draw.rect(surf, (8, 15, 14), rect.move(4, 8), border_radius=10)
            draw_face(surf, rect, c, marks)

    def header(self, surf, title):
        self.relayout(*wide_layout(surf))
        draw_backdrop(surf, "swamp", camp=True)
        button(surf, self.boxes["back"], "Назад · Esc", self.hit(self.mouse) == "back")
        T.text(surf, title, (self.x+600, 46), 32, PAPER, True, center=True, shadow=True)


class ElfHome(Menu):
    def __init__(self, game):
        self.rows = []
        super().__init__(game, game.heroes)
        j = self.j
        self.active = j.phase in ("draft", "between", "battle", "reward")
        if self.active:
            name = j.current_land.name if j.current_land else j.sortie.name
            phase = {"draft": "Сборы", "between": "Новый круг", "battle": "Бой", "reward": "Привал"}[j.phase]
            self.rows.append(("Продолжить", f"{name}   ·   {phase}   ·   Побед {j.run.fight}", game.resume))
        elif j.phase in ("won", "lost"):
            self.rows.append(("Итоги вылазки", f"{j.sortie.name}   ·   Побед {j.run.fight}", game.result))
        self.rows.extend([
            ("Короткий забег", "5 боёв   ·   три семейства врагов   ·   элита и страж   ·   среда болота", self.short),
            ("Большая вылазка", "Пять глав   ·   Волны, элиты и стражи", self.start),
            ("Загадка Рощи", "5 выборов из 3 карт   ·   один сложный бой   ·   без меты", self.puzzle),
            ("Испытания и сборки", f"Сохранено колод   {len(j.chips)}/3   ·   {len(TRIAL_ORDER)} стражей", self.hall),
            ("Полигон карт", "Любые карты героя и нейтралы в бою   ·   заметки для правок", self.lab),
            ("Карты героев", "Все редкости   ·   Поиск по имени и тегу", self.book),
            ("Учебные тропы", "Сад и феи   ·   Связь   ·   Сборка оружия", self.schools),
        ])
        self.relayout(1280, 800)

    def start(self):
        if self.active:
            from .panels import Option
            self.game.page("Начать заново?", "Текущий поход будет заменён. Сохранённые сборки останутся.",
                           [Option("Вернуться", "Продолжить выбор.", self.game.home),
                            Option("Начать новую вылазку", "Текущая колода будет потеряна.", self.game.draft)],
                           self.game.home)
        else:
            self.game.draft()

    def short(self):
        self.game.short_run()

    def puzzle(self):
        self.game.puzzle()

    def schools(self):
        self.game.expeditions()
        self.game.scene.select(min(2, self.j.unlocked-1))

    def hall(self):
        self.game.open_trials(self.game.home)

    def book(self):
        self.game.scene = CardBook(self.game)

    def lab(self):
        self.game.card_lab(self.j.hero)

    def relayout(self, width, height):
        super().relayout(width, height)
        n = len(self.rows)
        if n > 7:
            top, gap, h = 148, 4, 64
        elif n > 6:
            top, gap, h = 168, 5, 68
        elif n > 5:
            top, gap, h = 176, 7, 76
        else:
            top, gap, h = 183, 13, 94
        for i in range(n):
            self.boxes[i] = pygame.Rect(self.x+535, top + i*(h + gap), 630, h)

    def activate(self, hit):
        self.rows[hit][2]()

    def key(self, key):
        if key in (pygame.K_DOWN, pygame.K_UP):
            self.index = (self.index + (1 if key == pygame.K_DOWN else -1)) % len(self.rows)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.activate(self.index)
        elif key == pygame.K_t:
            self.hall()
        elif key == pygame.K_v:
            self.lab()

    def draw(self, surf):
        self.header(surf, "Лунная роща")
        x = self.x
        r = pygame.Rect(x+35, 108, 456, 602)
        frame(surf, r)
        target, dest = pixel_target(surf, r.inflate(-12, -12))
        target.blit(portrait("elf", dest.size), dest)
        T.text(surf, "Эльф", (x+535, 106), 39, GOLD, True, shadow=True)
        T.text(surf, f"Рекорд   ·   Стражей за поход {self.j.record}", (x+840, 126), 17, PAPER, shadow=True)
        hot = self.hit(self.mouse)
        tight = len(self.rows) > 5
        very = len(self.rows) > 6
        for i, (title, info, _) in enumerate(self.rows):
            r = self.boxes[i]
            tile(surf, r, self.index == i, hot == i)
            T.text(surf, title, (r.x+24, r.y + (8 if very else 10 if tight else 13)),
                   20 if very else 22 if tight else 23, GOLD if i == self.index else PAPER, True)
            T.text(surf, info, (r.x+24, r.y + (32 if very else 40 if tight else 54)),
                   14 if very else 15 if tight else 17, GREEN)
            T.text(surf, "›", (r.right-35, r.centery), 36, GOLD, True, center=True)
        T.text(surf, "↑ ↓   выбор   ·   Enter   открыть   ·   T   испытания   ·   V   полигон", (x+600, 757),
               17, PAPER, center=True, shadow=True)


class TrialHall(Menu):
    def __init__(self, game):
        super().__init__(game, game._leave_trials)
        self.sprites = SpriteBank()
        self.chips = list(reversed(self.j.chips))
        self.boss = TRIAL_ORDER.index(game._trial_boss_id) if game._trial_boss_id in TRIAL_ORDER else 0
        self.edit = None
        self.select(next((i for i, c in enumerate(self.chips) if c["id"] == game._trial_chip_id), 0))

    def select(self, index):
        self.clear_faces()
        self.index = 0
        self.cards = []
        self.chip = None
        if self.chips:
            self.index = index % len(self.chips)
            self.chip = c = self.chips[self.index]
            self.cards = chip_cards(c, self.j.data["cards"]["cards"], self.j.data["gods"]["gods"])
            props = (c.get("voyage") or {}).get("props", {})
            for card, marks in self.cards:
                if c.get("voyage"):
                    decorate(card, card.base, set(marks), props.get(str(card.uid), {}).get("rank"))

    def relayout(self, width, height):
        super().relayout(width, height)
        x = self.x
        for i in range(len(self.j.chips)):
            self.boxes["chip", i] = pygame.Rect(x+12, 161+112*i, 262, 100)
        for i in range(len(TRIAL_ORDER)):
            self.boxes["boss", i] = pygame.Rect(x+916, 148 + 60*i, 272, 56)
        self.boxes["start"] = pygame.Rect(x+913, 655, 278, 52)
        self.boxes["rename"] = pygame.Rect(x+12, 521, 262, 40)
        self.boxes["pin"] = pygame.Rect(x+12, 573, 262, 40)

    def handle(self, ev):
        if self.edit is None:
            return super().handle(ev)
        if ev.type == pygame.TEXTINPUT:
            self.edit = (self.edit + ev.text)[:21]
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.edit = None
            elif ev.key == pygame.K_BACKSPACE:
                self.edit = self.edit[:-1]
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.chip["title"] = self.edit.strip()
                self.j.save()
                self.edit = None

    def activate(self, hit):
        if isinstance(hit, tuple):
            if hit[0] == "chip":
                self.select(hit[1])
            else:
                self.boss = hit[1]
        elif self.chip:
            if hit == "start":
                self.game.start_trial(self.chip["id"], TRIAL_ORDER[self.boss])
            elif hit == "rename":
                self.edit = self.chip.get("title", "")
            elif hit == "pin" and self.may_pin():
                self.chip["pinned"] = not self.chip.get("pinned")
                self.j.save()

    def may_pin(self):
        return self.chip.get("pinned") or sum(bool(c.get("pinned")) for c in self.chips) < 2

    def key(self, key):
        if key in (pygame.K_UP, pygame.K_DOWN):
            self.select(self.index + (1 if key == pygame.K_DOWN else -1))
        elif key in (pygame.K_LEFT, pygame.K_RIGHT):
            self.boss = (self.boss + (1 if key == pygame.K_RIGHT else -1)) % len(TRIAL_ORDER)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.activate("start")

    def draw(self, surf):
        self.header(surf, "Испытания и сборки")
        x, hot = self.x, self.hit(self.mouse)
        for dx, w, name in [(0, 286, "Мои сборки"), (300, 590, "Колода"), (904, 296, "Испытания")]:
            frame(surf, pygame.Rect(x+dx, 99, w, 625))
            T.text(surf, name, (x+dx+18, 115), 22, GOLD, True)
        for i, chip in enumerate(self.chips):
            r = self.boxes["chip", i]
            tile(surf, r, self.index == i, hot == ("chip", i))
            label = chip.get("title") or chip["boss"]
            T.text(surf, fit_line(label, 17, 211), (r.x+12, r.y+13), 17, PAPER, True)
            T.text(surf, f"Бой {chip['stage']+1}   ·   Карт {len(chip['deck'])}", (r.x+12, r.y+44), 15, GREEN)
            T.text(surf, "Закреплена" if chip.get("pinned") else f"Круг {chip['cycle']+1}",
                   (r.x+12, r.y+67), 14, GOLD if chip.get("pinned") else DIM)
        if self.chip:
            button(surf, self.boxes["rename"], "Переименовать", hot == "rename")
            button(surf, self.boxes["pin"], "Открепить" if self.chip.get("pinned") else "Закрепить",
                   hot == "pin", on=self.may_pin())
            self.draw_cards(surf, pygame.Rect(x+314, 160, 562, 440))
            signs = (self.chip.get("voyage") or {}).get("active", ())
            names = ", ".join(GLOBALS[k][0] for k in signs)
            lines(surf, "Знаки героя · " + (names or "нет"), x+320, 620, 550, 16, GREEN)
            T.text(surf, "Клик по карте или Shift — осмотр", (x+320, 683), 15, DIM)
        else:
            lines(surf, "Здесь появятся твои колоды перед боями со стражами.", x+18, 170, 245, 18, PAPER)
            T.text(surf, "Дойди до первого стража", (x+595, 330), 26, GOLD, True, center=True)
            lines(surf, "Перед пятым боем Большой вылазки игра запомнит колоду, печати и знаки. "
                  "Даже после поражения ты сможешь испытать эту сборку.", x+365, 375, 468, 18, PAPER)
        lines(surf, "Последние 3 сборки. Можно закрепить две, чтобы сохранить их.", x+18, 628, 251, 15, DIM)
        for i, bid in enumerate(TRIAL_ORDER):
            r = self.boxes["boss", i]
            meta = TRIAL_BOSSES[bid]
            tile(surf, r, self.boss == i, hot == ("boss", i))
            img = self.sprites.get([TRIAL_ENEMIES[meta["enemy"]]["sprite"]], "enemy", GOLD, boss=True, height=38)
            surf.blit(img, img.get_rect(center=(r.x+26, r.centery)))
            rec = (self.chip or {}).get("records", {}).get(bid)
            T.text(surf, meta["title"], (r.x+52, r.y+3), 15, PAPER, True)
            T.text(surf, meta["tag"], (r.x+52, r.y+21), 12, GOLD)
            T.text(surf, record_text(bid, rec), (r.x+52, r.y+38), 12, GREEN if rec else DIM)
        bid = TRIAL_ORDER[self.boss]
        meta = TRIAL_BOSSES[bid]
        lines(surf, meta.get("hall", meta["about"]), x+921, 512, 265, 13, PAPER, bottom=620)
        rec = self.j.trial_records.get(bid)
        if rec:
            lines(surf, "Общий рекорд · " + (medal_text(bid, rec) or record_text(bid, rec)), x+921, 628, 262, 13, GREEN)
        button(surf, self.boxes["start"], "Начать · Enter", hot == "start", on=bool(self.chip))
        T.text(surf, "Полное здоровье   ·   Без реликвий   ·   Испытание не меняет забег", (x+600, 762),
               16, PAPER, center=True, shadow=True)
        self.draw_reader(surf)
        if self.edit is not None:
            frame(surf, pygame.Rect(x+305, 290, 590, 172))
            T.text(surf, "Название сборки", (x+336, 312), 22, GOLD, True)
            T.text(surf, self.edit + "│", (x+336, 358), 21, PAPER)
            T.text(surf, "Enter   сохранить     ·     Esc   отменить", (x+336, 411), 16, GREEN)


class CardBook(Menu):
    def __init__(self, game, hero=None, back=None, *, shortcut=""):
        super().__init__(game, back or game.home)
        self.shortcut = shortcut
        self.note_editor = None
        self.choose_hero(hero or self.j.hero)

    def open_note(self, card):
        if card is not None:
            self.note_editor = NoteEditor(self.game.card_notes, card, self.hero)

    def finish_note(self, result):
        if result == "save" and self.note_editor is not None and self.note_editor.text.strip():
            self.note_editor.save()
        self.note_editor = None

    def choose_hero(self, hero):
        from .run import Journey
        from .faerie_cards import CARDS as faerie
        self.hero = hero
        source = Journey(None, 1, hero)
        defs = source.data["cards"]["cards"]
        neutral = set(source.data["cards"]["neutral"])
        pool = dict.fromkeys(source.catalogue())
        if hero == "elf":
            defs = {**defs, **CARDS}
            pool.update(dict.fromkeys([*faerie, *CARDS]))
        self.pool = [M.Card(k, defs) for k in pool if k not in neutral]
        for card in self.pool:
            card.heat_payment = hero == "pyro"
        self.rank, self.page, self.query = 0, 0, ""
        self.refresh()

    def refresh(self):
        self.clear_faces()
        pool = [c for c in self.pool if (not self.rank or c.rarity == self.rank)
                and self.query.casefold() in " ".join([c.name, *c.tags, *c.tag_ids, c.text("main")]).casefold()]
        self.total = len(pool)
        self.pages = max(1, (self.total + 13)//14)
        self.page %= self.pages
        pool.sort(key=lambda c: (c.rarity, c.name))
        self.cards = [(c, ()) for c in pool[self.page*14:self.page*14+14]]

    def relayout(self, width, height):
        super().relayout(width, height)
        from .roster import NAMES
        for i, hero in enumerate(NAMES):
            self.boxes[hero] = pygame.Rect(self.x+488+i*180, 25, 172, 42)
        for i in range(6):
            self.boxes[i] = pygame.Rect(self.x+i*148, 100, 140, 42)
        self.boxes["clear"] = pygame.Rect(self.x+1152, 100, 48, 42)
        self.boxes["prev"] = pygame.Rect(self.x+391, 702, 124, 42)
        self.boxes["next"] = pygame.Rect(self.x+685, 702, 124, 42)

    def handle(self, ev):
        if self.note_editor is not None:
            result = self.note_editor.handle(ev)
            if result in ("save", "cancel"):
                self.finish_note(result)
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3:
            card = None
            if isinstance(self.reading, GroveInspector) and getattr(self.reading, "card", None) is not None:
                card = self.reading.card
            else:
                hit = self.hit(ev.pos)
                if isinstance(hit, tuple) and hit[0] == "face":
                    card = self.cards[hit[1]][0]
            if card is not None:
                self.open_note(card)
            return
        if self.reading:
            return super().handle(ev)
        # SDL следом за клавишей открытия присылает её же как ввод в поиск.
        if self.shortcut and ev.type in (pygame.KEYDOWN, pygame.KEYUP, pygame.TEXTINPUT):
            shortcut, self.shortcut = self.shortcut, ""
            if ev.type == pygame.TEXTINPUT and ev.text == shortcut:
                return
        if ev.type == pygame.TEXTINPUT:
            self.query = (self.query + ev.text)[:17]
            self.page = 0
            self.refresh()
        elif ev.type == pygame.MOUSEWHEEL:
            self.activate("prev" if ev.y > 0 else "next")
        else:
            super().handle(ev)

    def key(self, key):
        if key == pygame.K_BACKSPACE:
            self.query = self.query[:-1]
            self.refresh()
        elif key in (pygame.K_LEFT, pygame.K_RIGHT):
            self.activate("prev" if key == pygame.K_LEFT else "next")

    def activate(self, hit):
        from .roster import NAMES
        if hit in NAMES:
            self.choose_hero(hit)
            return
        if isinstance(hit, int):
            self.rank, self.page = hit, 0
        elif hit == "clear":
            self.query, self.page = "", 0
        else:
            self.page += 1 if hit == "next" else -1
        self.refresh()

    def draw(self, surf):
        from .roster import NAMES
        self.header(surf, "")
        hot, x = self.hit(self.mouse), self.x
        T.text(surf, "Карты героев", (x+185, 29), 28, PAPER, True)
        for hero, name in NAMES.items():
            button(surf, self.boxes[hero], name, hero == self.hero or hot == hero, size=17)
        for i, title in enumerate(("Все", "Обычные", "Необычные", "Редкие", "Эпические", "Легендарные")):
            button(surf, self.boxes[i], title, i == self.rank or hot == i, size=16)
        frame(surf, pygame.Rect(x+890, 100, 256, 42))
        T.text(surf, self.query or "Имя, тег или эффект", (x+905, 110), 16, PAPER if self.query else DIM)
        button(surf, self.boxes["clear"], "×", hot == "clear")
        self.draw_cards(surf, pygame.Rect(x, 159, 1200, 523))
        for i, (card, _marks) in enumerate(self.cards):
            rect = self.boxes.get(("face", i))
            if rect is not None and self.game.card_notes.has(card.cid):
                draw_note_mark(surf, rect)
        if not self.cards:
            T.text(surf, "Карт не найдено", (x+600, 400), 24, PAPER, True, center=True)
        T.text(surf, f"Найдено карт   {self.total}", (x, 711), 17, GOLD, True)
        button(surf, self.boxes["prev"], "‹ Назад", hot == "prev")
        button(surf, self.boxes["next"], "Далее ›", hot == "next")
        T.text(surf, f"{self.page+1} / {self.pages}", (x+600, 724), 19, PAPER, True, center=True)
        T.text(surf, "ПКМ по карте — заметка", (x+600, 762), 14, DIM, center=True)
        self.draw_reader(surf)
        if self.note_editor is not None:
            self.note_editor.draw(surf, surf.get_width(), surf.get_height(), self.mouse)
