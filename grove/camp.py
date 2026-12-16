"""Интерактивная стоянка между встречами Рощи."""
from functools import lru_cache
from math import sin
from pathlib import Path

import pygame

from deck.screens.rendering import wide_layout
from ui import theme as T
from .panels import GOLD, GREEN, PAPER, DIM, frame, lines, pixel_target, compact_surface, button
from .trails import ENCOUNTER_HINTS, FREE_HINTS
from .voyage import Voyage


ART = Path(__file__).resolve().parents[1] / "assets/illustrations/hd/grove_oak_camp.png"
# Области заданы в пикселях исходной иллюстрации.
OBJECTS = (
    ("cards", "Полевой дневник", (237, 473, 377, 176)),
    ("seals", "Печать на пергаменте", (1140, 558, 381, 118)),
    ("road", "Указатель", (1308, 205, 121, 186)),
    ("tea", "Согреть чай", (776, 387, 92, 82)),
    ("fire", "Подбросить ветку", (706, 469, 235, 113)),
    ("lights", "Вспугнуть светлячков", (722, 181, 262, 96)),
    ("lantern", "Фонарь", (498, 165, 62, 103)),
)


@lru_cache(maxsize=1)
def source():
    return pygame.image.load(str(ART))


@lru_cache(maxsize=2)
def scaled(size):
    return pygame.transform.scale(source(), size)


class Camp:
    def __init__(self, game, receipt=""):
        self.game = game
        self.j = game.journey
        self.mouse = None
        self.pressed = None
        self.focus = 0
        self.leaving = False
        self.time = self.age = 0
        self.message = receipt
        self.effect = None
        self.relayout(1280, 800)

    def relayout(self, width, height):
        self.width = width
        w, h = source().get_size()
        # При очень широком окне ограничиваем обрезку сверху и снизу.
        scale = max(height / h, min(width, height * 2.45) / w)
        self.background = pygame.Rect(0, 0, max(width, round(w * scale)), round(h * scale))
        self.background.center = width // 2, height // 2
        sx, sy = self.background.w / w, self.background.h / h
        objects = OBJECTS
        if self.j.voyage:
            objects += (("bag","Сумка",(203,655,185,124)),("shop","Лавка",(1345,408,104,144)))
        self.regions = [
            (key, name, pygame.Rect(self.background.x + round(x * sx),
                                    self.background.y + round(y * sy),
                                    round(rw * sx), round(rh * sy)))
            for key, name, (x, y, rw, rh) in objects
        ]
        self.trials_rect = pygame.Rect(24, height - 96, 190, 38)

    def objects(self):
        return self.regions

    def hit(self, pos):
        return next((key for key, _, rect in self.objects() if rect.collidepoint(pos)), None)

    def cancel_pointer(self):
        self.pressed = None
        self.leaving = False

    def activate(self, key):
        self.age = 0
        self.effect = key
        if key == "road":
            if self.j.camp_pending and not self.leaving:
                self.leaving = True
                self.message = "Есть неиспользованные награды. Нажми ещё раз, чтобы уйти."
            else:
                self.game.leave_camp()
            return
        self.leaving = False
        if self.j.voyage and key in ("cards","seals","fire","lantern","tea","bag","shop"):
            self.game.camp_activity({"fire":"bag","lantern":"shop","tea":"hero"}.get(key,key))
            return
        if key in ("cards", "seals"):
            if key in self.j.camp_pending:
                self.game.camp_activity(key)
            else:
                self.message = "Записи разобраны." if key == "cards" else "Свежих оттисков нет."
        else:
            self.message = {"tea": "От котелка пахнет мятой.",
                            "fire": "Искры взлетели над углями.",
                            "lights": "Один светлячок сел на рукав.",
                            "lantern": "В стекле фонаря отражается луна."}[key]

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
            for i, (_, _, rect) in enumerate(self.objects()):
                if rect.collidepoint(ev.pos):
                    self.focus = i
                    break
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed = "trials" if self.trials_rect.collidepoint(ev.pos) else self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            start, self.pressed = self.pressed, None
            if start == "trials" and self.trials_rect.collidepoint(ev.pos):
                self.game.open_trials(back=lambda: setattr(self.game, "scene", self))
            elif start and start == self.hit(ev.pos):
                self.activate(start)
        elif ev.type == pygame.KEYDOWN:
            keys = [key for key, _, _ in self.objects()]
            if ev.key == pygame.K_t:
                self.game.open_trials(back=lambda: setattr(self.game, "scene", self))
                return
            if ev.key == pygame.K_ESCAPE:
                self.cancel_pointer()
                self.message = ""
            elif ev.key in (pygame.K_TAB, pygame.K_RIGHT, pygame.K_LEFT):
                self.cancel_pointer()
                self.message = ""
                self.focus = (self.focus + (-1 if ev.key == pygame.K_LEFT else 1)) % len(keys)
                self.mouse = None
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.activate(keys[self.focus])
            elif ev.key in (pygame.K_c, pygame.K_p, pygame.K_END):
                self.activate({pygame.K_c:"cards", pygame.K_p:"seals", pygame.K_END:"road"}[ev.key])

    def update(self, dt):
        self.time += dt
        self.age += dt
        if self.age > 3 and not self.leaving:
            self.message = ""

    def draw(self, surf):
        width, height = wide_layout(surf)
        small = compact_surface(surf)
        if width != self.width:
            self.relayout(width, height)
        target, dest = pixel_target(surf, self.background)
        target.blit(scaled(dest.size), dest)
        j = self.j
        branches = j.branch_options()
        next_name = j.sortie.route[j.stage+1][1]
        title = " / ".join(branches) if branches else next_name
        frame(surf, pygame.Rect(24, 21, 400 if j.level == 4 else 390, 85))
        if j.level == 4:
            progress = f"Круг {j.cycle+1}   ·   Земля {j.stage//5+1} из 3   ·   Бой {j.stage%5+1}/5"
            progress_size = 20 if not small else 22
        else:
            progress = f"Привал   ·   {j.stage+1} из {len(j.sortie.route)}"
            progress_size = 22 if not small else 24
        T.text(surf, progress, (42, 30), progress_size, PAPER, True)
        before = j.camp_heal[0] if j.camp_heal else j.run.hp
        hp = f"{before} → {j.run.hp}" if before != j.run.hp else str(j.run.hp)
        T.text(surf, f"{hp} / {j.run.max_hp} HP    ·    Карт {len(j.run.deck)}", (42, 69), 17 if not small else 19, GREEN)
        frame(surf, pygame.Rect(width-704, 21, 680, 85))
        T.text(surf, "Далее · "+title, (width-685, 31), 20 if not small else 22, GOLD, True)
        hints = FREE_HINTS if j.level == 4 else ENCOUNTER_HINTS
        tip = "Выбор пути на выходе" if branches else hints.get(next_name, "Осмотри колоду перед выходом · F1")
        lines(surf, tip, width-685, 59, 640, 15 if not small else 17, PAPER, bottom=105)
        activities = {"cards": f"Добыча · блистеры {len(j.voyage['packs'])}", "seals": "Печати",
                      "lantern": "Торговец", "tea": "Знаки героя", "fire": "Колода и печати"} if j.voyage else {}
        for i, (key, name, rect) in enumerate(self.objects()):
            hot = self.hit(self.mouse) == key if self.mouse else i == self.focus
            ready = key in j.camp_pending or (key == "road" and not j.camp_pending)
            ready = ready or key in activities
            if ready or hot:
                x, y = rect.centerx, rect.y - 7
                radius = 7 if hot else 5
                pygame.draw.polygon(surf, GOLD if hot else (196, 168, 108),
                                    [(x-radius-1, y-radius-2), (x+radius+1, y-radius-2), (x, y+2)])
                label = {"cards": "Изучить приём", "seals": "Взять трофей", "road": "В путь"}.get(key, name) if ready else name
                if key in activities:
                    label = activities[key]
                elif ready and key == "cards" and j.packets:
                    label = "Карты блистера" if j.packet_open else "Выбрать блистер"
                x = max(124, min(width - 124, x))
                label_y = y - 27 if y > 141 else rect.bottom + 23
                size = (19 if small else 18) if hot else (16 if small else 15)
                color = PAPER if hot else (236, 228, 202)
                T.text(surf, label, (x, label_y), size, color, True, center=True, shadow=True)
            if self.effect == key and self.age < 1.4 and key in ("fire", "lights", "tea"):
                for n in range(16):
                    t = self.age - n*.035
                    if 0 < t < .85:
                        x = rect.centerx + round(sin(n*7+t*4)*(10+t*54))
                        y = rect.centery - round(t*(90+n*6))
                        color = PAPER if key=="tea" else (227,255,124) if key=="lights" else (255,172,54)
                        pygame.draw.rect(surf, color, (x,y,4,4))
        if self.message:
            frame(surf, pygame.Rect(width//2-368, 138, 736, 48))
            T.text(surf, self.message, (width//2,162), 17 if not small else 19, PAPER, center=True)
        button(surf, self.trials_rect, "Стражи · T",
               bool(self.mouse and self.trials_rect.collidepoint(self.mouse)), size=16 if not small else 17)
        tip = "Tab · предмет     Enter · действие"
        if j.voyage:
            tip = f"Золото {j.run.gold}   ·   За следующий бой {Voyage(j).next_income_text()}   ·   Блистеры {len(j.voyage['packs'])}   ·   Tab · предмет"
        T.text(surf, tip, (width//2, 778),
               16 if not small else 18, PAPER, center=True, shadow=True)
