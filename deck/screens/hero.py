from collections import Counter
import pygame
from ui import audio, settings
from ui import theme as T
from .. import cardface as CF
from .. import hero_menu_art as HM
from .. import milestones as MS
from .. import model as M
from .rendering import wide_layout, backdrop, button
from .rewards import ChoiceScreen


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
        self.endless_saved = game.has_endless_save()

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
                self.start_endless()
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
                self.start_endless()
            elif ev.key == pygame.K_z:
                self.start_replacement()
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

    def start_endless(self, continue_saved=True):
        if continue_saved and self.game.has_endless_save() and self.game.continue_endless():
            return
        self.game.start_endless(self.pick, self.variant.get(self.pick))

    def start_replacement(self):
        self.game.start_replacement(self.pick, self.variant.get(self.pick))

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
        rush_hint = None
        if self.rush_rect.collidepoint(self.mouse):
            verb = "продолжить" if self.endless_saved else "начать"
            rush_hint = ("Бездна",
                         "Бесконечный спуск: блистеры, элиты и страж каждые 7 узлов. "
                         f"Сложность растёт с дистанцией. R — {verb}. Z — замена карт.",
                         neutral, self.rush_rect)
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
        HM.button(surf, self.rush_rect, "Продолжить · R" if self.endless_saved else "Бездна · R",
                  self.mouse, neutral)
        HM.button(surf, self.party_rect, "Отряд", self.mouse, neutral)
        HM.button(surf, self.go, label, self.mouse, HM.skin(self.pick), primary=True)
        if self.saved:                                     # сохранённый забег — продолжить
            HM.button(surf, self.cont, "Продолжить забег (C)", self.mouse, neutral)
        hint = hint or milestone_hint or focus_hint or rush_hint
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


class HeroPickerScreen(HeroSelect):
    """Выбор героя и его варианта до подтверждения подготовки."""

    def __init__(self, camp, from_setup=False):
        super().__init__(camp.game)
        self.camp = camp
        self.pick = camp.pick
        self.variant = camp.variant.copy()
        self.from_setup = from_setup
        self.hero_rects = []
        self.variant_rects = []
        self.hero_back_rect = self.hero_ok_rect = pygame.Rect(0, 0, 0, 0)

    def leave(self, confirmed):
        if confirmed:
            self.camp.pick = self.pick
            self.camp.variant = self.variant
        if confirmed or self.from_setup:
            self.camp.open_setup()
        else:
            self.game.scene = self.camp

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.leave(False)
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.leave(True)
            elif ev.key in (pygame.K_LEFT, pygame.K_RIGHT):
                step = 1 if ev.key == pygame.K_RIGHT else -1
                self.pick = self.order[(self.order.index(self.pick) + step) % len(self.order)]
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.hero_back_rect.collidepoint(ev.pos):
                self.leave(False)
            elif self.hero_ok_rect.collidepoint(ev.pos):
                self.leave(True)
            else:
                for r, hid in self.hero_rects:
                    if r.collidepoint(ev.pos):
                        self.pick = hid
                        return
                for r, pid in self.variant_rects:
                    if r.collidepoint(ev.pos):
                        self.variant[self.pick] = pid
                        return
                if self.pick == "elf":
                    for r, (_, _, theme) in self.hits:
                        if r.collidepoint(ev.pos):
                            if getattr(self.game, "save_settings", True):
                                settings.put("elf_theme", theme)
                            else:
                                settings.SETTINGS["elf_theme"] = theme

    def draw(self, surf):
        sw, sh = wide_layout(surf)
        backdrop(surf, 139, full=True)
        T.heading(surf, "Кто спустится?", (sw // 2, 22), center=True)
        T.text(surf, "Выберите героя. Подготовка к спуску — следующий шаг.",
               (sw // 2, 62), 16, T.TEXT_DIM, center=True)
        n = len(self.order)
        gap = 16
        w = min(300, (sw - 48 - (n - 1) * gap) // n)
        x0 = (sw - n * w - (n - 1) * gap) // 2
        self.hero_rects = []
        for i, hid in enumerate(self.order):
            h = self.heroes[hid]
            r = pygame.Rect(x0 + i * (w + gap), 92 if hid == self.pick else 100, w, 325)
            style = HM.skin(hid)
            state = "selected" if hid == self.pick else "hover" if r.collidepoint(self.mouse) else "idle"
            HM.blit_frame(surf, HM.frame(hid, r.size, state, style), r.topleft)
            if hid == self.pick:
                pygame.draw.rect(surf, T.AMBER, r, 3, border_radius=8)
            img = self.game.hero_img(h.get("art_sprite", h["sprite"]), 1.5)
            if img is not None:
                surf.blit(img, img.get_rect(midbottom=(r.centerx, r.y + HM.SCENE_HEIGHT)))
            ribbon = pygame.Rect(r.x + 11, r.y + 170, r.w - 22, 36)
            HM.banner(surf, ribbon, h["name"], style, 22)
            for j, line in enumerate(T.wrap(h.get("about", ""), 15, w - 30)[:5]):
                T.text(surf, line, (r.centerx, r.y + 221 + j * 19), 15, T.TEXT, center=True)
            self.hero_rects.append((r, hid))
        hero = self.heroes[self.pick]
        variants = hero.get("passives") or {}
        self.variant_rects = []
        vy = 477
        if variants:
            T.text(surf, "Пантеон" if self.pick == "priest" else "Вариант героя", (sw // 2, vy - 28), 16, T.AMBER, True, center=True)
        if variants:
            vw = min(260, (sw - 80 - (len(variants) - 1) * 12) // len(variants))
            vx = sw // 2 - (len(variants) * (vw + 12) - 12) // 2
            for i, (pid, p) in enumerate(variants.items()):
                r = pygame.Rect(vx + i * (vw + 12), vy, vw, 38)
                on = self.variant.get(self.pick) == pid
                HM.control(surf, r, HM.skin(self.pick), chosen=on, hot=r.collidepoint(self.mouse))
                T.text(surf, p["name"], r.center, 14, T.AMBER if on else T.TEXT, True, center=True)
                self.variant_rects.append((r, pid))
        details = pygame.Rect(x0, 546, sw - 2 * x0, 158)
        T.frame(surf, details, 238, accent=T.AMBER_DIM)
        T.text(surf, hero["name"], (details.x + 22, details.y + 16), 24, T.AMBER, True)
        variant = variants.get(self.variant.get(self.pick), {})
        desc = variant.get("desc") or hero.get("rule") or hero["about"]
        HM.paragraph(surf, desc, pygame.Rect(details.x + 22, details.y + 52,
                     details.w - 440, 94), 17, T.TEXT, minimum=14)
        ids = hero.get("starter_by_variant", {}).get(self.variant.get(self.pick)) or hero["starter"]
        defs = self.game.run_defs()
        T.text(surf, "Стартовые карты", (details.right - 330, details.y + 16), 16, T.AMBER, True)
        for i, cid in enumerate(dict.fromkeys(ids)):
            if i == 3:
                break
            T.text(surf, defs[cid]["name"], (details.right - 330, details.y + 53 + i * 27), 16, T.TEXT)
        if self.pick == "elf":
            self.hits = []
            self.draw_elf_themes(surf, pygame.Rect(sw // 2 - 180, 425, 360, 116), HM.skin("elf"))
        self.hero_back_rect = pygame.Rect(sw // 2 - 240, sh - 62, 210, 44)
        self.hero_ok_rect = pygame.Rect(sw // 2 + 30, sh - 62, 210, 44)
        button(surf, self.hero_back_rect, "Назад", self.mouse)
        button(surf, self.hero_ok_rect, "Выбрать", self.mouse, primary=True)

