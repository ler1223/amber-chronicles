"""Выбор отряда, карта этажа, костёр и интерфейс боя."""
import math

import pygame

from ui import theme as T

from . import cardart, gfx as G, hero_menu_art as HM, save, skin as SK
from .party import HERO_NAMES, SAVE_COUNT, SAVE_LIMIT, STARTERS, SavingThrow
from .ui import BattleScreen, MapScreen, backdrop, chapter_art, wide_layout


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
        T.text(surf, "Общая колода · маршрут этажей · блистеры и альбом", (w // 2, 138), 14, T.TEXT_DIM,
               center=True)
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
        sk.button(surf, start, "Новый забег", hover=start.collidepoint(self.mouse),
                  on=len(self.picks) == 2, primary=True, size=17)
        HM.button(surf, back, "Назад", self.mouse, sk)
        if self.saved:
            resume = start.move(0, 56)
            self.buttons["continue"] = resume
            HM.button(surf, resume, "Продолжить отряд", self.mouse, sk)
        if self.load_failed:
            T.text(surf, "Сохранение отряда не читается", (w // 2, 632), 17, FAILURE, center=True)


class PartyMapScreen(MapScreen):
    """Карта этажа отряда: два героя на маршруте и здоровье каждого в шапке."""

    def health_text(self):
        run = self.game.run
        return " · ".join(f"{HERO_NAMES[hid]} {hp}/{run.hero_defs[hid]['hp']}"
                          for hid, hp in run.hp_by_hero.items())

    def draw_avatar(self, surf, board, x, y):
        run = self.game.run
        images = []
        for hid in run.hero_ids:
            hero = run.hero_defs[hid]
            img = self.game.hero_img(hero.get("art_sprite", hero["sprite"]), .58)
            if run.hp_by_hero[hid] <= 0:
                img = pygame.transform.grayscale(img)
            images.append(img)
        bob = int(2 * math.sin(self.clock * 3))
        gap = min(img.get_width() for img in images) - 8 if images else 0
        for i, img in enumerate(images):
            offset = round((i - (len(images) - 1) / 2) * gap)
            left = max(board.left + 5, min(board.right - img.get_width() - 5,
                                           x + offset - img.get_width() // 2))
            surf.blit(img, (left, y + 10 - img.get_height() + bob))

    def camp_hint(self):
        return "Отдых: +30% живых и павший встаёт с 50% HP, или прозрение карты"


class PartyCamp:
    """Костёр отряда: отдых, возврат павших или прозрение карты."""

    def __init__(self, game):
        self.game = game
        self.mouse = (0, 0)
        self.rest = pygame.Rect(0, 0, 330, 46)
        self.insight = pygame.Rect(0, 0, 330, 46)
        self.go = pygame.Rect(0, 0, 260, 46)
        self.toast = None

    def update(self, dt):
        if self.toast is not None:
            msg, left = self.toast
            self.toast = (msg, left - dt) if left > dt else None

    def can_insight(self):
        return any(c.growth_next() for c in self.game.run.album)

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.open_pause()
            elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.game.leave_party_camp()
            elif ev.key == pygame.K_1 and self.game.run.can_rest():
                self.game.party_camp_rest()
            elif ev.key == pygame.K_2 and self.can_insight():
                self.game.party_camp_insight()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.rest.collidepoint(ev.pos) and self.game.run.can_rest():
                self.game.party_camp_rest()
            elif self.insight.collidepoint(ev.pos) and self.can_insight():
                self.game.party_camp_insight()
            elif self.go.collidepoint(ev.pos):
                self.game.leave_party_camp()

    def draw(self, surf):
        w, h = wide_layout(surf)
        run = self.game.run
        sk = HM.skin("merc")
        backdrop(surf, 165, chapter_art(run, "camp") or "act_0", full=True)
        HM.banner(surf, pygame.Rect(w // 2 - 170, 76, 340, 56), "Костёр", sk, 32)
        T.text(surf, "Отряд у огня: можно отдохнуть или увидеть новую ветвь карты.",
               (w // 2, 146), 16, T.TEXT_DIM, center=True)
        for i, (hid, hp) in enumerate(run.hp_by_hero.items()):
            maximum = run.hero_defs[hid]["hp"]
            if hp:
                status = f"{hp}/{maximum} HP"
            else:
                status = f"Пал · встанет с {max(1, maximum // 2)}/{maximum} HP"
            T.text(surf, f"{HERO_NAMES[hid]} · {status}", (w // 2, 196 + 32 * i), 20, COLORS[hid],
                   center=True, bold=True)
        T.text(surf, f"Этаж {run.depth} · {run.floor_name} · выиграно боёв: {run.fight}",
               (w // 2, 276), 16, T.TEXT, center=True)
        self.rest.center = (w // 2, 344)
        self.insight.center = (w // 2, 402)
        self.go.center = (w // 2, 488)
        can_rest, can_insight = run.can_rest(), self.can_insight()
        if can_rest:
            HM.button(surf, self.rest, "Отдохнуть · +30% живых, павшие с 50%", self.mouse, sk, primary=True)
        else:
            self._dim_button(surf, self.rest, "Отдохнуть · здоровье полное")
        if can_insight:
            HM.button(surf, self.insight, "Прозрение карты из альбома", self.mouse, sk)
        else:
            self._dim_button(surf, self.insight, "Прозрение · готовых карт нет")
        HM.button(surf, self.go, "Дальше", self.mouse, sk, primary=not can_rest and not can_insight)
        T.text(surf, "1 — отдых · 2 — прозрение · Enter — дальше", (w // 2, 540), 14, T.TEXT_DIM,
               center=True)
        if self.toast:
            T.text(surf, self.toast[0], (w // 2, 590), 16, FAILURE, center=True)

    def _dim_button(self, surf, rect, label):
        sk = HM.skin("merc")
        sk.button(surf, rect, label, on=False, size=17)


class PartyBattleScreen(BattleScreen):
    def __init__(self, game, battle):
        super().__init__(game, battle)
        self.flash = None
        self.elf_energy = False
        self.hv.group_by_owner = True
        self.selected_units = battle.living_heroes()

    def handle(self, ev):
        if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not self.ui_hidden
                and not self.busy and not self.b.result):
            for _hid, unit, rect, _badges in self.hero_panels():
                if unit.alive and rect.collidepoint(ev.pos):
                    self.b.set_shared_actor(unit)
                    self.toast = (f"Общая карта · исполнитель: {unit.name}", 1.6)
                    return
        super().handle(ev)

    def select(self, card, mode):
        """Общая нейтральная карта сначала только выбирается: исполнителя можно сменить кликом по герою."""
        if getattr(card, "party_shared", False) and not self.busy and not self.b.result:
            if not self.b.targets(card, mode):
                self.toast = (self.unplayable_reason(card, mode), 1.2)
                return
            self.shot_pick = None
            self.hand_picks.clear()
            self.sel = (card, mode)
            actor = self.b.card_actor(card)
            self.toast = (f"Общая карта · {actor.name} · клик по герою сменит исполнителя", 2.2)
            return
        super().select(card, mode)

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

    def hand_order(self):
        order = {hid: i for i, hid in enumerate(self.b.heroes)}
        return sorted(self.b.hand, key=lambda card: order.get(card.party_owner, len(order)))

    def draw_energy_orb(self, surf, sk, center):
        native, scale, pt = SK.ctx(surf)
        size = round(116 * scale)
        crystal = SK._remember(("party-energy", size), lambda: pygame.transform.smoothscale(
            cardart.img("ui", "party_energy.png"), (size, size)))
        def depleted():
            dark = pygame.transform.grayscale(crystal)
            dark.fill((78, 92, 103, 255), special_flags=pygame.BLEND_RGBA_MULT)
            return dark
        dest = crystal.get_rect(center=pt(center))
        native.blit(SK._remember(("party-energy-empty", size), depleted), dest)
        fill = round(size * max(0, min(1, self.shown_energy)))
        if fill:
            native.blit(crystal, (dest.x, dest.bottom - fill), (0, size - fill, size, fill))
        sk.text(surf, f"{self.b.energy}/{self.b.max_energy}", center, 26, (248, 255, 249),
                center=True, title=True)

    @property
    def skin(self):
        return SK.use("merc")

    def draw_top(self, surf):
        sk = self.skin
        sk.badge(surf, self.help_rect.center, 15, "", sk.p["accent"])
        sk.text(surf, "?", self.help_rect.center, 20, sk.p["title"], center=True, title=True)

    @property
    def log_rect(self):
        return pygame.Rect(self.W - 204, 14, 190, 30)

    def hero_badges(self, unit):
        badges = [b for b in self.state_badges(unit) if b[0] != "s_momentum" and b[3] != "Преследование"]
        for key, icon, name in (("ranged_bonus", "i_shot", "Дальний урон"),
                                ("evasion", "i_guard", "Уклонение"),
                                ("hex", "s_weak", "Сглаз"),
                                ("root", "s_frost", "Корни"),
                                ("keep_mom", "s_momentum", "Разгон сохранён")):
            if n := unit.ds.get(key, 0):
                badges.append((icon, COLORS[unit.party_id], n, name))
        return badges

    def hero_panels(self):
        panels = []
        for i, (hid, unit) in enumerate(self.b.heroes.items()):
            badges = self.hero_badges(unit) if unit.alive else []
            overflow = max(0, len(self.stack_slots(badges)) - 4)
            height = 109 + 24 * ((overflow + 9) // 10) if unit.alive else 147
            rect = pygame.Rect(14 + i * 300, 10, 300, height)
            panels.append((hid, unit, rect, badges))
        return panels

    @staticmethod
    def stack_slots(badges):
        spare = (-len(badges)) % 8
        slots = []
        for icon, tint, n, name in badges:
            count = n if isinstance(n, int) and n > 0 else 1
            expand = icon != "s_shield" and count - 1 <= spare   # защита — одним значком с числом
            if expand:
                spare -= count - 1
            slots.extend([(icon, tint, None if expand else n, name, n)] * (count if expand else 1))
        return slots

    def draw_side(self, surf):
        self._state_tips = []
        panels = self.hero_panels()
        frame = panels[0][2].union(panels[-1][2])
        native, scale, pt = SK.ctx(surf)
        w, h = round(frame.w * scale), round(frame.h * scale)
        def ribbon():
            bevel = round(19 * scale)
            points = ((bevel, 0), (w - 1, 0), (w - 1 - bevel, h - 1), (0, h - 1))
            metal = SK.vgrad(w, h, [(0, (231, 219, 180)), (.15, (113, 109, 91)),
                                     (.72, (73, 72, 65)), (1, (188, 169, 128))])
            metal = SK.apply_mask(metal, SK.mask((w, h), points))
            inset = max(2, round(2 * scale))
            iw, ih = w - 2 * inset, h - 2 * inset
            plate = SK.vgrad(iw, ih, [(0, (46, 49, 48)), (.3, (20, 25, 28)),
                                      (.77, (32, 35, 38)), (1, (17, 19, 20))])
            plate = SK.apply_mask(plate, SK.mask((iw, ih), ((bevel, 0), (iw, 0),
                                                             (iw - bevel, ih), (0, ih))))
            metal.blit(plate, (inset, inset))
            return metal
        native.blit(SK._remember(("party-ribbon", w, h), ribbon), pt(frame.topleft))
        for hid, unit, rect, badges in panels:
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
        native, scale, pt = SK.ctx(surf)
        x, y = rect.topleft
        w, h = round(287 * scale), round(57 * scale)
        def banner():
            art = sk.art("party_portrait")
            source = pygame.Rect(0, 0, art.get_width(), round(art.get_width() * h / w))
            source.centery = round(art.get_height() * (.34 if hid == "elf" else .42))
            strip = pygame.transform.smoothscale(art.subsurface(source), (w, h))
            if not unit.alive:
                strip = pygame.transform.grayscale(strip)
            shade = SK.vgrad(w, h, [(0, (247, 244, 239)), (.52, (255, 255, 255)),
                                     (1, (166, 162, 162))])
            strip.blit(shade, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
            bevel = round(10 * scale)
            mask = SK.mask((w, h), ((bevel, 0), (w, 0), (w - bevel, h), (0, h)))
            return SK.apply_mask(strip.convert_alpha(), mask)
        image = SK._remember(("party-banner", hid, w, h, unit.alive), banner)
        native.blit(image, pt((x + 9, y + 25)))
        pygame.draw.line(native, color if hot else SK.darker(color, .2),
                         pt((x + 19, y + 25)), pt((x + 9, y + 81)), max(1, round(2 * scale)))
        pygame.draw.line(native, SK.darker(color, .4), pt((x + 10, y + 82)),
                         pt((x + 285, y + 82)), max(1, round(scale)))
        sk.text(surf, unit.name, (x + 23, y + 44), 18, (251, 246, 232), title=True)
        bar = pygame.Rect(x + 21, y + 4, rect.w - 26, 19)
        self.hp_bar(surf, bar, unit.hp, unit.max_hp, unit.shield, col=(75, 181, 116))
        hp = f"{unit.hp}/{unit.max_hp} HP" if unit.alive else "Пал"
        sk.text(surf, hp, bar.center, 15, sk.p["text"], center=True, title=True)
        if not unit.alive:
            self.draw_save_pips(surf, sk, rect, self.b.saves[hid])
            return
        resource, charge, cap = self.passive_charge(hid, unit)
        sk.text(surf, resource, (x + 12, y + 88), 13, (232, 225, 209), title=True)
        pips_x = 23 + sk.size(resource, 13, True)[0]
        spacing = min(12, (178 - pips_x) / cap)
        for i in range(cap):
            point = pt((x + pips_x + i * spacing, y + 95))
            radius = max(2, round(min(4, spacing * .38) * scale))
            pygame.draw.circle(native, color if i < charge else (129, 128, 120), point, radius,
                               0 if i < charge else max(1, round(scale)))
            if i < charge and radius >= 3:
                pygame.draw.circle(native, SK.lighter(color, .65),
                                   (point[0] - radius // 3, point[1] - radius // 3), max(1, radius // 3))
        pygame.draw.line(native, (112, 108, 94), pt((x + 185, y + 87)), pt((x + 185, y + 104)))
        for i, (icon, tint, value, name, n) in enumerate(self.stack_slots(badges)):
            if i < 4:
                center = x + 199 + i * 22, y + 95
            else:
                row, col = divmod(i - 4, 10)
                center = x + 23 + col * 25, y + 118 + row * 24
            sk.badge(surf, center, 9, icon, tint, value)
            self._state_tips.append((pygame.Rect(center[0] - 11, center[1] - 11, 22, 22), name, n))

    def passive_charge(self, hid, unit):
        if hid == "merc":
            return "Разгон", unit.ds["momentum"], self.b.run.hero_defs[hid].get("momentum_max", 5)
        if hid == "hunter":
            return "Преследование", unit.ds["hunt"], 5
        return "Феи", unit.ds["fae"], self.b.fae_cap()

    def draw_save_pips(self, surf, sk, rect, state):
        label = "До костра" if state.failures == SAVE_LIMIT else f"Спасброски {state.remaining}/{SAVE_COUNT}"
        sk.text(surf, label, (rect.centerx, rect.y + 94), 16, sk.p["text"], center=True)
        native, scale, pt = SK.ctx(surf)
        for name, color, n, x in (("Успех", SUCCESS, state.successes, rect.x + 51),
                                  ("Провал", FAILURE, state.failures, rect.right - 51)):
            sk.text(surf, name, (x, rect.y + 115), 14, color, center=True)
            for i in range(SAVE_LIMIT):
                pygame.draw.circle(native, color, pt((x + (i - 1) * 15, rect.y + 134)),
                                   max(2, round(4 * scale)), 0 if i < n else max(1, round(scale)))

    def draw_mechanic(self, surf, x, y):
        pass

    def unplayable_reason(self, card, mode):
        if not isinstance(card, SavingThrow) and card.party_owner in self.b.saves:
            return "Владелец карты пал"
        return super().unplayable_reason(card, mode)
