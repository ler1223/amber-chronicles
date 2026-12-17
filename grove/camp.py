"""Интерактивная стоянка между встречами Рощи."""
from functools import lru_cache
from math import cos, sin
from pathlib import Path

import pygame

from deck.screens.rendering import wide_layout
from ui import theme as T
from .panels import GOLD, GREEN, PAPER, DIM, frame, lines, pixel_target, compact_surface, button
from .trails import ENCOUNTER_HINTS, FREE_HINTS, LANDS
from .voyage import Voyage


ART = Path(__file__).resolve().parents[1] / "assets/illustrations/hd/grove_oak_camp.png"
KETTLE_HEAL = 2

# Области заданы в пикселях исходной иллюстрации. Базовый лагерь школ/испытаний.
OBJECTS = (
    ("cards", "Полевой дневник", (237, 473, 377, 176)),
    ("seals", "Печать на пергаменте", (1140, 558, 381, 118)),
    ("road", "Указатель", (1308, 205, 121, 186)),
    ("tea", "Согреть чай", (776, 387, 92, 82)),
    ("fire", "Подбросить ветку", (706, 469, 235, 113)),
    ("lights", "Вспугнуть светлячков", (722, 181, 262, 96)),
    ("lantern", "Фонарь", (498, 165, 62, 103)),
)

# Большая вылазка: только осмысленные точки входа без дублей.
VOYAGE_OBJECTS = (
    ("cards", "Добыча и торговец", (237, 473, 377, 176)),
    ("seals", "Колода и печати", (1140, 558, 381, 118)),
    ("lantern", "Знаки героя", (498, 165, 62, 103)),
    ("tea", "Кипятить котелок", (690, 345, 265, 243)),
    ("road", "В путь", (1308, 205, 121, 186)),
)


@lru_cache(maxsize=1)
def source():
    return pygame.image.load(str(ART))


@lru_cache(maxsize=2)
def scaled(size):
    return pygame.transform.scale(source(), size)


@lru_cache(maxsize=48)
def halo_tex(size, color, strength):
    w, h = size
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    layers = 18
    for i in range(layers):
        frac = 1.0 - i / layers
        r = pygame.Rect(0, 0, max(2, round(w * frac)), max(2, round(h * frac)))
        r.center = (w // 2, h // 2)
        alpha = round(strength * ((i + 1) / layers) ** 1.8)
        pygame.draw.ellipse(surf, (*color, alpha), r)
    return surf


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
        self.heal_amount = 0
        self.hover_amt = {}
        self.width = 0
        self.height = 0
        self.relayout(1280, 800)

    def _scaled_source_rect(self, x, y, rw, rh):
        w, h = source().get_size()
        sx, sy = self.background.w / w, self.background.h / h
        return pygame.Rect(self.background.x + round(x * sx), self.background.y + round(y * sy),
                           round(rw * sx), round(rh * sy))

    def relayout(self, width, height):
        self.width, self.height = width, height
        w, h = source().get_size()
        # При очень широком окне ограничиваем обрезку сверху и снизу.
        scale = max(height / h, min(width, height * 2.45) / w)
        self.background = pygame.Rect(0, 0, max(width, round(w * scale)), round(h * scale))
        self.background.center = width // 2, height // 2
        specs = VOYAGE_OBJECTS if self.j.voyage else OBJECTS
        self.regions = []
        for key, name, box in specs:
            self.regions.append((key, name, self._scaled_source_rect(*box)))
        self.lights_rect = self._scaled_source_rect(722, 181, 262, 96)
        self.fire_rect = self._scaled_source_rect(706, 469, 235, 113)
        self.pot_rect = self._scaled_source_rect(776, 387, 92, 82)
        self.trials_rect = pygame.Rect(24, height - 96, 190, 38)
        self.focus = max(0, min(self.focus, len(self.regions) - 1))
        for key, _, _ in self.regions:
            self.hover_amt.setdefault(key, 0.0)

    def objects(self):
        return self.regions

    def hit(self, pos):
        return next((key for key, _, rect in self.objects() if rect.collidepoint(pos)), None)

    def cancel_pointer(self):
        self.pressed = None
        self.leaving = False

    def _kettle_token(self):
        return f"{self.j.attempt}:{self.j.cycle}:{self.j.stage}"

    def brew_kettle(self):
        j = self.j
        token = self._kettle_token()
        if getattr(j, "camp_kettle", None) == token:
            self.message = "Чай уже заварен на этом привале."
            return
        if j.run.hp >= j.run.max_hp:
            self.message = "Здоровье уже полное — чай подождёт."
            return
        healed = min(KETTLE_HEAL, j.run.max_hp - j.run.hp)
        j.run.hp += healed
        j.camp_kettle = token
        j.save()
        self.heal_amount = healed
        self.message = f"Горячий чай: +{healed} HP"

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
        if key == "tea":
            self.brew_kettle()
            return
        if self.j.voyage:
            if key in ("cards", "seals", "lantern"):
                self.game.camp_activity({"lantern": "hero"}.get(key, key))
            return
        if key in ("cards", "seals"):
            if key in self.j.camp_pending:
                self.game.camp_activity(key)
            else:
                self.message = "Записи разобраны." if key == "cards" else "Свежих оттисков нет."
        else:
            self.message = {"fire": "Искры взлетели над углями.",
                            "lights": "Один светлячок сел на рукав.",
                            "lantern": "В стекле фонаря отражается луна."}.get(key, "")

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
                if keys:
                    self.activate(keys[self.focus])
            elif ev.key in (pygame.K_c, pygame.K_p, pygame.K_END, pygame.K_k):
                if ev.key == pygame.K_k:
                    self.activate("tea")
                else:
                    self.activate({pygame.K_c: "cards", pygame.K_p: "seals", pygame.K_END: "road"}[ev.key])

    def update(self, dt):
        self.time += dt
        self.age += dt
        keys = [key for key, _, _ in self.objects()]
        active = self.hit(self.mouse) if self.mouse else (keys[self.focus] if keys else None)
        k = min(1.0, dt * 13)
        for key in keys:
            cur = self.hover_amt.get(key, 0.0)
            target = 1.0 if key == active else 0.0
            self.hover_amt[key] = cur + (target - cur) * k
        if self.age > 3 and not self.leaving:
            self.message = ""

    def _wash(self, surf, rect, color, strength):
        strength = max(0, min(100, round(strength / 4) * 4))
        if strength <= 0:
            return
        target, dest = pixel_target(surf, rect)
        target.blit(halo_tex(dest.size, color, strength), dest)

    def _draw_ambient(self, surf):
        t = self.time
        lr = self.lights_rect
        if lr is not None:
            for i in range(10):
                ph = i * 1.31
                x = lr.centerx + sin(t * .22 + ph) * lr.w * .33 + sin(t * .47 + ph * 2) * 9
                y = lr.centery + cos(t * .19 + ph * 1.7) * lr.h * .28 + sin(t * .33 + ph) * 4
                glow = .5 + .5 * sin(t * 1.5 + ph * 2.4)
                if glow > .22:
                    pygame.draw.circle(surf, (58, 84, 42), (round(x), round(y)), 3)
                    col = (140 + round(70 * glow), 188 + round(42 * glow), 78 + round(70 * glow))
                    pygame.draw.circle(surf, col, (round(x), round(y)), 2)
                    if glow > .78:
                        pygame.draw.circle(surf, (250, 255, 205), (round(x), round(y)), 1)
        fr = self.fire_rect
        if fr is not None:
            for i in range(8):
                f = (t * .56 + i / 8) % 1
                if f > .84:
                    continue
                x = fr.centerx + sin(i * 4.1 + f * 7) * fr.w * .24 * (.3 + f)
                y = fr.bottom - fr.h * .14 - f * fr.h * .95
                col = T.mix((255, 224, 130), (145, 62, 22), f)
                d = 2 if f < .5 else 1
                pygame.draw.rect(surf, col, (round(x), round(y), d, d))

    def _draw_brew(self, surf):
        if self.effect != "tea" or self.age >= 1.8:
            return
        pr = self.pot_rect
        k = self.age
        for i in range(12):
            f = (k * 1.15 + i / 12) % 1
            x = pr.centerx + sin(i * 2.4 + k * 4) * pr.w * .3
            y = pr.top + pr.h * .22 - f * pr.h * 1.5
            r = max(1, round(4 * (1 - f) + 1))
            col = T.mix((252, 244, 204), (102, 130, 106), min(1.0, f * 1.15))
            pygame.draw.circle(surf, (55, 77, 61), (round(x), round(y)), r + 1)
            pygame.draw.circle(surf, col, (round(x), round(y)), r)
        if self.heal_amount:
            fade = min(1.0, max(0.0, 1.0 - max(0.0, k - .55) / 1.1))
            if fade > .02:
                col = T.mix((33, 48, 37), GREEN, fade)
                T.text(surf, f"+{self.heal_amount} HP",
                       (pr.centerx, pr.top - 18 - round(min(1.0, k) * 24)),
                       23, col, True, center=True, shadow=True)

    def _label_info(self, key, name, branches, next_name):
        j = self.j
        if j.voyage:
            if key == "cards":
                return "Добыча и торговец", f"Блистеры: {len(j.voyage['packs'])} · лавка", True
            if key == "seals":
                return "Колода и печати", "сборка колоды", True
            if key == "lantern":
                return "Знаки героя", "активные знаки и резонансы", True
            if key == "tea":
                used = getattr(j, "camp_kettle", None) == self._kettle_token()
                return "Кипятить котелок", "уже заварен" if used else f"+{KETTLE_HEAL} HP за привал", True
            if key == "road":
                return "В путь", "выбор пути" if branches else next_name, True
            return name, "", False
        ready = key in j.camp_pending or (key == "road" and not j.camp_pending)
        if ready:
            label = {"cards": "Изучить приём", "seals": "Взять трофей", "road": "В путь"}.get(key, name)
            if key == "cards" and j.packets:
                label = "Карты блистера" if j.packet_open else "Выбрать блистер"
            return label, ("завершить привал" if key == "road" else "награда за бой"), True
        if key == "tea":
            used = getattr(j, "camp_kettle", None) == self._kettle_token()
            return "Согреть чай", "уже заварен" if used else f"+{KETTLE_HEAL} HP за привал", False
        return name, "", False

    def _draw_plaque(self, surf, rect, title, subtitle, amt, key, small, width, height):
        size = 18 if not small else 20
        sub_size = 13 if not small else 15
        pad_x, pad_y = 14, 7
        tw = T.font(size, True).size(title)[0]
        sw = T.font(sub_size).size(subtitle)[0] if subtitle else 0
        box_w = max(tw, sw) + pad_x * 2
        box_h = pad_y * 2 + size + 4 + (sub_size + 3 if subtitle else 0)
        cx = rect.centerx
        if key == "lantern":
            x = cx - box_w // 2
            y = rect.bottom + 14
            below = True
        else:
            x = cx - box_w // 2
            y = rect.y - 14 - box_h
            below = False
        x = max(10, min(width - 10 - box_w, x))
        if below:
            if y + box_h > height - 54:
                y = rect.y - 14 - box_h
                below = False
        elif y < 112:
            y = rect.bottom + 14
            below = True
        y -= round(2 * amt)
        box = pygame.Rect(x, y, box_w, box_h)
        fill = T.mix((21, 27, 22), (43, 33, 19), amt)
        accent = T.mix((118, 99, 66), GOLD, amt)
        T.frame(surf, box, 242, accent=accent, fill=fill, corners=True, radius=9)
        if amt > .04:
            pygame.draw.rect(surf, accent, box.inflate(-4, -4), 1, border_radius=7)
        T.text(surf, title, (box.centerx, box.y + pad_y + size // 2 + 1), size,
               T.mix((241, 231, 207), (255, 228, 164), amt), True, center=True, shadow=True)
        if subtitle:
            T.text(surf, subtitle, (box.centerx, box.y + pad_y + size + 4 + sub_size // 2 + 1),
                   sub_size, T.mix((170, 187, 171), (226, 215, 185), amt), center=True)
        px = max(box.x + 16, min(box.right - 16, rect.centerx))
        if below:
            tri = [(px, box.y + 1), (px - 6, box.y - 7), (px + 6, box.y - 7)]
        else:
            tri = [(px, box.bottom - 1), (px - 6, box.bottom + 7), (px + 6, box.bottom + 7)]
        pygame.draw.polygon(surf, accent, tri)
        return box

    def draw(self, surf):
        width, height = wide_layout(surf)
        small = compact_surface(surf)
        if (width, height) != (self.width, self.height):
            self.relayout(width, height)
        target, dest = pixel_target(surf, self.background)
        target.blit(scaled(dest.size), dest)
        j = self.j
        branches = j.branch_options()
        next_name = j.sortie.route[j.stage+1][1]
        title = " / ".join(branches) if branches else next_name
        keys = [key for key, _, _ in self.objects()]
        hot_key = self.hit(self.mouse) if self.mouse else (keys[self.focus] if keys else None)

        self._draw_ambient(surf)
        for key, _, rect in self.objects():
            amt = min(1.0, self.hover_amt.get(key, 0.0))
            if self.effect == key and self.age < 1.15:
                amt = max(amt, (1.0 - self.age / 1.15) * .9)
            if key == "tea" and self.effect == "tea" and self.age < 1.8:
                amt = max(amt, .3)
            if key == hot_key:
                amt = max(amt, .55)
            if amt > .03:
                self._wash(surf, rect.inflate(34, 28), (255, 196, 106), 22 + 62 * amt)

        frame(surf, pygame.Rect(24, 21, 400 if j.level == 4 else 390, 85))
        if j.level == 4:
            land = j.current_land
            total = len(j.free_blocks) or len(LANDS)
            progress = (f"Круг {j.cycle+1}   ·   Земля {j.stage//5+1}/{total}"
                        f"   ·   {land.name if land else ''}   ·   Бой {j.stage%5+1}/5")
            progress_size = 20 if not small else 22
            while progress_size > 13 and T.font(progress_size, True).size(progress)[0] > 360:
                progress_size -= 1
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
        if j.voyage and j.voyage.get("wild"):
            from .wild_route import next_hint
            tip = next_hint(j) or tip
        lines(surf, tip, width-685, 59, 640, 15 if not small else 17, PAPER, bottom=105)

        for key, name, rect in self.objects():
            ttl, sub, always = self._label_info(key, name, branches, next_name)
            amt = min(1.0, self.hover_amt.get(key, 0.0))
            if key == hot_key:
                amt = max(amt, .72)
            if not (always or key == hot_key or amt > .03):
                continue
            self._draw_plaque(surf, rect, ttl, sub, amt, key, small, width, height)
            if (not j.voyage and key in ("fire", "lights")
                    and self.effect == key and self.age < 1.4):
                for n in range(16):
                    tt = self.age - n * .035
                    if 0 < tt < .85:
                        x = rect.centerx + round(sin(n * 7 + tt * 4) * (10 + tt * 54))
                        y = rect.centery - round(tt * (90 + n * 6))
                        color = (227, 255, 124) if key == "lights" else (255, 172, 54)
                        pygame.draw.rect(surf, color, (x, y, 4, 4))

        if self.effect == "tea":
            self._draw_brew(surf)
        if self.message:
            frame(surf, pygame.Rect(width//2-368, 138, 736, 48))
            T.text(surf, self.message, (width//2, 162), 17 if not small else 19, PAPER, center=True)
        button(surf, self.trials_rect, "Стражи · T",
               bool(self.mouse and self.trials_rect.collidepoint(self.mouse)), size=16 if not small else 17)
        tip = "Tab · выбор     Enter · действие"
        if j.voyage:
            tip = (f"Золото {j.run.gold}   ·   За следующий бой {Voyage(j).next_income_text()}"
                   f"   ·   Блистеры {len(j.voyage['packs'])}   ·   Tab · выбор     Enter · действие")
        T.text(surf, tip, (width//2, 778),
               16 if not small else 18, PAPER, center=True, shadow=True)
