"""Выбор отряда, костёр и интерфейс боя."""
import pygame

from ui import theme as T

from . import cardface as CF, elf_ui as ELF, gfx as G, hero_menu_art as HM, save, skin as SK
from .party import HERO_NAMES, ROUTE, SAVE_COUNT, SAVE_LIMIT, STARTERS, SavingThrow
from .ui import BattleScreen, backdrop, wide_layout


COLORS = {"merc": (255, 181, 108), "hunter": (123, 212, 255), "elf": (149, 235, 169)}
SUCCESS = (255, 218, 91)
FAILURE = (194, 139, 255)


class PartySelect:
    def __init__(self, game, back):
        self.game = game
        self.back = back
        self.picks = set()
        self.mouse = (0, 0)
        self.hits = {}
        self.buttons = {}
        self.saved = save.current(game.party_save_path, mode="party")
        self.load_failed = False

    def update(self, dt):
        pass

    def toggle(self, hid):
        if hid in self.picks:
            self.picks.remove(hid)
        elif len(self.picks) < 2:
            self.picks.add(hid)

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.scene = self.back
            elif ev.key == pygame.K_RETURN and len(self.picks) == 2:
                self.game.start_party(self.picks)
            elif pygame.K_1 <= ev.key <= pygame.K_3:
                self.toggle(tuple(STARTERS)[ev.key - pygame.K_1])
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for hid, rect in self.hits.items():
                if rect.collidepoint(ev.pos):
                    self.toggle(hid)
                    return
            for key, rect in self.buttons.items():
                if not rect.collidepoint(ev.pos):
                    continue
                if key == "start" and len(self.picks) == 2:
                    self.game.start_party(self.picks)
                elif key == "continue":
                    self.load_failed = not self.game.continue_party()
                elif key == "back":
                    self.game.scene = self.back
                return

    def draw(self, surf):
        w, h = wide_layout(surf)
        backdrop(surf, 139, full=True)
        sk = HM.skin("merc")
        HM.banner(surf, pygame.Rect(w // 2 - 200, 30, 400, 56), "Отряд", sk, 32)
        T.text(surf, f"Выберите двух героев · {len(self.picks)}/2", (w // 2, 114), 21, T.TEXT, center=True)
        width, gap = min(280, (w - 72) // 3), 16
        left = (w - 3 * width - 2 * gap) // 2
        self.hits.clear()
        for i, hid in enumerate(STARTERS):
            hero = self.game.data["heroes"]["heroes"][hid]
            rect = pygame.Rect(left + i * (width + gap), 151, width, 310)
            self.hits[hid] = rect
            style = HM.skin(hid)
            selected = hid in self.picks
            state = "selected" if selected else "hover" if rect.collidepoint(self.mouse) else "idle"
            HM.blit_frame(surf, HM.frame(hid, rect.size, state, style), rect.topleft)
            if hid not in HM.SCENES:
                img = self.game.hero_img(hero.get("art_sprite", hero["sprite"]), 1.6)
                surf.blit(img, img.get_rect(midbottom=(rect.centerx, rect.y + HM.SCENE_HEIGHT)))
            HM.banner(surf, pygame.Rect(rect.x + 10, rect.y + 183, width - 20, 40), HERO_NAMES[hid], style, 24)
            T.text(surf, f"{hero['hp']} HP · 8 карт", (rect.centerx, rect.y + 249), 16, T.TEXT, center=True)
            if selected:
                T.text(surf, "В отряде", (rect.centerx, rect.y + 280), 15, COLORS[hid], center=True)
        start = pygame.Rect(w // 2 - 130, 500, 260, 46)
        back = pygame.Rect(28, h - 68, 166, 42)
        self.buttons = {"start": start, "back": back}
        sk.button(surf, start, "Новый забег" if self.saved else "В бой", hover=start.collidepoint(self.mouse),
                  on=len(self.picks) == 2, primary=True, size=17)
        HM.button(surf, back, "Назад", self.mouse, sk)
        if self.saved:
            resume = start.move(0, 56)
            self.buttons["continue"] = resume
            HM.button(surf, resume, "Продолжить отряд", self.mouse, sk)
        if self.load_failed:
            T.text(surf, "Сохранение отряда не читается", (w // 2, 632), 17, FAILURE, center=True)


class PartyCamp:
    def __init__(self, game):
        self.game = game
        self.mouse = (0, 0)
        self.go = pygame.Rect(0, 0, 260, 46)
        self.menu = pygame.Rect(28, 0, 166, 42)
        self.toast = None

    def update(self, dt):
        if self.toast is not None:
            msg, left = self.toast
            self.toast = (msg, left - dt) if left > dt else None

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.new_run()
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.game.leave_party_camp()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.go.collidepoint(ev.pos):
                self.game.leave_party_camp()
            elif self.menu.collidepoint(ev.pos):
                self.game.new_run()

    def draw(self, surf):
        w, h = wide_layout(surf)
        run = self.game.run
        sk = HM.skin("merc")
        backdrop(surf, 165, full=True)
        HM.banner(surf, pygame.Rect(w // 2 - 170, 114, 340, 56), "Костёр", sk, 32)
        for i, (hid, hp) in enumerate(run.hp_by_hero.items()):
            hero = run.hero_defs[hid]
            maximum = hero["hp"]
            status = f"{hp}/{maximum} HP" if hp else f"Возвращается с {maximum // 2}/{maximum} HP"
            T.text(surf, f"{HERO_NAMES[hid]} · {status}", (w // 2, 220 + 38 * i), 20, COLORS[hid], center=True)
        T.text(surf, f"Следующий бой {run.fight + 1} из {len(ROUTE)} · {run.current_fight['name']}",
               (w // 2, 344), 18, T.TEXT, center=True)
        self.go.center = (w // 2, 405)
        self.menu.bottom = h - 26
        HM.button(surf, self.go, "Дальше", self.mouse, sk, primary=True)
        HM.button(surf, self.menu, "В меню", self.mouse, sk)
        if self.toast:
            T.text(surf, self.toast[0], (w // 2, 470), 16, FAILURE, center=True)


class PartyBattleScreen(BattleScreen):
    def __init__(self, game, battle):
        super().__init__(game, battle)
        self.flash = None
        self.elf_energy = False
        self.hv.face_tilt = self.tilted_face
        self.selected_units = battle.living_heroes()

    def update(self, dt):
        if self.flash:
            color, left = self.flash
            self.flash = (color, left - dt) if left > dt else None
        super().update(dt)

    def deck_fx(self, event):
        if event["kind"] == "saving_throw":
            col = SUCCESS if event["success"] else FAILURE
            self.flash = (col, .32)
            self.view.float_text(event["unit"], "Успех" if event["success"] else "Провал", col, size=22)
        else:
            super().deck_fx(event)

    def draw(self, surf):
        super().draw(surf)
        if self.flash:
            color, left = self.flash
            native = surf.native if G.is_canvas(surf) else surf
            overlay = pygame.Surface(native.get_size(), pygame.SRCALPHA)
            overlay.fill((*color, round(86 * left / .32)))
            native.blit(overlay, (0, 0))

    def collect_hints(self, hints):
        actor = self.b.card_actor(self.sel[0]) if self.sel else None
        if actor is None:
            super().collect_hints(hints)
        else:
            with self.b.acting_as(actor):
                super().collect_hints(hints)
        for hid, unit in self.b.heroes.items():
            if unit.alive:
                hints.ring(self.feet(unit), .38, COLORS[hid], 230, 2, squash=.55)
        if not self.ui_hidden:
            for hid, unit, rect, _ in self.hero_panels():
                if unit.alive and (rect.collidepoint(self.mouse) or unit is actor):
                    hints.ring(self.feet(unit), .51, COLORS[hid], 255, 3, squash=.55)

    def draw_unit_hud(self, surf, unit, fc=None):
        if self.ui_hidden or unit not in self.b.heroes.values():
            super().draw_unit_hud(surf, unit, fc)

    def card_face(self, card, state, zoom=1.0):
        return self.tilted_face(card, state, None, zoom)

    def tilted_face(self, card, state, tilt, zoom=1.0):
        face = CF.face(card, *state, tilt=tilt, width=self.face_w(zoom)).copy()
        hid = card.party_owner
        if hid not in self.b.heroes:
            return face
        w, h = face.get_size()
        center = (round(w * .14), round(h * .27))
        radius = max(7, round(w * .06))
        pygame.draw.circle(face, (18, 19, 24), center, radius + 2)
        pygame.draw.circle(face, COLORS[hid], center, radius, width=2)
        idx = "↻" if isinstance(card, SavingThrow) else self.b.heroes[hid].name[0]
        label = T.font(max(11, radius + 2), True).render(idx, True, COLORS[hid])
        face.blit(label, label.get_rect(center=center))
        return face

    @property
    def skin(self):
        return SK.use("merc")

    def draw_top(self, surf):
        sk = self.skin
        title = self.b.fight["name"]
        width = max(218, sk.size(title, 21, True)[0] + 36)
        rect = pygame.Rect(12, 10, width, 60)
        sk.panel(surf, rect, 228, accent=True)
        sk.text(surf, title, (30, 17), 21, sk.p["title"], title=True)
        sk.text(surf, f"Бой {self.b.run.fight + 1}/{len(ROUTE)} · ход {self.b.turn}", (30, 45), 14, sk.p["dim"])
        sk.badge(surf, self.help_rect.center, 15, "", sk.p["accent"])
        sk.text(surf, "?", self.help_rect.center, 20, sk.p["title"], center=True, title=True)

    @property
    def log_rect(self):
        return pygame.Rect(self.W - 204, 14, 190, 30)

    def hero_badges(self, unit):
        badges = [badge for badge in self.state_badges(unit)
                  if badge[3] not in ("Разгон", "Преследование")]
        for key, icon, name in (("ranged_bonus", "i_shot", "Дальний урон"),
                                ("evasion", "i_guard", "Уклонение"),
                                ("hex", "s_weak", "Сглаз"),
                                ("root", "s_frost", "Корни")):
            if n := unit.ds.get(key, 0):
                badges.append((icon, COLORS[unit.party_id], n, name))
        return badges

    def hero_panels(self):
        bottom = self.H - 178
        panels = []
        for hid, unit in reversed(list(self.b.heroes.items())):
            badges = self.hero_badges(unit) if unit.alive else []
            rows = (len(badges) + 6) // 7
            height = 82 + max(2, rows) * 25
            rect = pygame.Rect(14, bottom - height, 192, height)
            panels.append((hid, unit, rect, badges))
            bottom = rect.top - 8
        return list(reversed(panels))

    def draw_side(self, surf):
        self._state_tips = []
        for hid, unit, rect, badges in self.hero_panels():
            self.draw_hero_panel(surf, hid, unit, rect, badges)
        sk = self.skin
        log = self.log_rect
        sk.button(surf, log, "Журнал · L", hover=log.collidepoint(self.mouse), size=14, glow=False)
        if self.log_open:
            lines = [(line, col) for msg, col in self.b.log[-6:] for line in T.wrap(msg, 13, 228)][-8:]
            journal = pygame.Rect(log.right - 252, log.bottom + 6, 252, 22 + 17 * len(lines))
            sk.panel(surf, journal, 235)
            for i, (msg, col) in enumerate(lines):
                sk.text(surf, msg, (journal.x + 12, journal.y + 10 + i * 17), 13, col)

    def draw_hero_panel(self, surf, hid, unit, rect, badges):
        sk = SK.use(hid)
        color = COLORS[hid]
        hot = rect.collidepoint(self.mouse) or (self.sel and self.b.card_actor(self.sel[0]) is unit)
        sk.panel(surf, rect, 245 if hot else 229, accent=bool(hot), cut=6)
        native, scale, pt = SK.ctx(surf)
        portrait_size = (round(36 * scale),) * 2
        art = sk.art("portrait")
        if hid == "elf":
            portrait = ELF.portrait(portrait_size)
        elif art is not None:
            portrait = SK._remember(("party-portrait", hid, portrait_size),
                                    lambda: pygame.transform.smoothscale(art, portrait_size))
        else:
            portrait = None
        center = rect.x + 28, rect.y + 29
        if portrait is None:
            sk.badge(surf, center, 15, "", color, unit.name[0])
        else:
            if not unit.alive:
                portrait = portrait.copy()
                portrait.set_alpha(104)
            native.blit(portrait, portrait.get_rect(center=pt(center)))
        x, y = rect.x + 53, rect.y + 9
        sk.text(surf, unit.name, (x, y), 17, color, title=True)
        bar = pygame.Rect(x, y + 23, rect.right - x - 10, 14)
        self.hp_bar(surf, bar, unit.hp, unit.max_hp, unit.shield, col=color)
        hp = f"{unit.hp}/{unit.max_hp} HP" if unit.alive else "Пал"
        sk.text(surf, hp, bar.center, 11, sk.p["text"], center=True)
        if not unit.alive:
            self.draw_save_pips(surf, sk, rect, self.b.saves[hid])
            return
        ds = unit.ds
        hero_def = self.b.run.hero_defs[hid]
        resource = ""
        if hid == "merc":
            resource = f"Разгон {ds['momentum']}/{hero_def.get('momentum_max', 5)}"
        elif hid == "elf":
            with self.b.acting_as(unit):
                resource = f"Феи {ds['fae']}/{self.b.fae_cap()}"
        elif ds["hunt"]:
            resource = f"Преследование {ds['hunt']}"
        if resource:
            sk.text(surf, resource, (rect.x + 12, rect.y + 57), 14, color, title=True)
            if ds["keep_mom"]:
                sk.text(surf, "сохранён", (rect.right - 11, rect.y + 58), 12, sk.p["dim"], right=True)
        for i, (icon, tint, n, name) in enumerate(badges):
            row, col = divmod(i, 7)
            center = rect.x + 19 + col * 25, rect.y + 91 + row * 25
            sk.badge(surf, center, 9, icon, tint, n)
            self._state_tips.append((pygame.Rect(0, 0, 24, 24).move(center[0] - 12, center[1] - 12), name, n))

    def draw_save_pips(self, surf, sk, rect, state):
        label = "До костра" if state.failures == SAVE_LIMIT else f"Спасброски {state.remaining}/{SAVE_COUNT}"
        sk.text(surf, label, (rect.centerx, rect.y + 60), 14, sk.p["text"], center=True)
        native, scale, pt = SK.ctx(surf)
        for name, color, n, x in (("Успех", SUCCESS, state.successes, rect.x + 51),
                                  ("Провал", FAILURE, state.failures, rect.right - 51)):
            sk.text(surf, name, (x, rect.y + 81), 11, color, center=True)
            for i in range(SAVE_LIMIT):
                pygame.draw.circle(native, color, pt((x + (i - 1) * 15, rect.y + 100)),
                                   max(2, round(4 * scale)), 0 if i < n else max(1, round(scale)))

    def draw_mechanic(self, surf, x, y):
        pass

    def unplayable_reason(self, card, mode):
        if not isinstance(card, SavingThrow) and card.party_owner in self.b.saves:
            return "Владелец карты пал"
        return super().unplayable_reason(card, mode)
