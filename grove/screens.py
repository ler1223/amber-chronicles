"""Бой Эльфа и переходы между страницами Рощи."""
from bisect import bisect_left
from functools import partial
from math import cos, pi, sin

import pygame

from deck import cardface as CF, elf_ui as ELF, gfx as G, model as M
from deck.piles import PileScreen
from deck.screens.battle import BattleScreen
from deck.screens.rendering import INTENT_COL, full_card_text, dim
from ui import projection as P, theme as T
from .combat import GroveBattle
from .forecast import forecast_play
from .volume_fx import VolumeFX
from . import arsenal, enemy_view, field_tips, impact, pyro, pyro_hand
from .expansion import choose, cell_name
from sim.grid import cheb
from .run import LATE_CARDS, SEALS
from .trails import LANDS, PACKET_ANCHORS, FREE_HINTS, SCHOOLS, TRAILS, STARTING_MARKS
from .content import PARTNER_SEALS
from .panels import (DeckJournal, Page, Option, GroveInspector, GREEN, GOLD, PAPER, DIM,
                     stamped, prepare_inspector, draw_face, draw_seal, frame, lines, card_grid,
                     SealInspector, seal_entries, seal_marks, wrap_text, pixel_target)
from .reward_table import RewardTable
from .notes import NoteEditor, draw_note_mark
from .camp import Camp
from .selection import Selection
from .table import Table
from .imprints import GLOBALS
from .voyage_battle import VoyageBattle
from .roster import NAMES
from .trials import (TRIAL_BOSSES, TRIAL_ORDER, TrialJourney, chip_cards, evaluate_trial,
                     medal_text as trial_medal_text,
                     record_text as trial_record_text, update_trial_record)
from .victory import VictoryScreen, battle_summary
from .lobby import Gallery, Workshop, hero_portrait
from .run import Journey


_RING = tuple((cos(2 * pi * i / 12), sin(2 * pi * i / 12)) for i in range(12))


def _chain_ring(center, tangent, half_len, half_wid):
    nx, ny = -tangent.y, tangent.x
    return [
        (center.x + tangent.x * ux * half_len + nx * uy * half_wid,
         center.y + tangent.y * ux * half_len + ny * uy * half_wid)
        for ux, uy in _RING
    ]





def _draw_gold_chain(surf, left, right, t, index):
    """Золотая цепь из центра верхней части одной карты в центр верхней части другой."""
    span = left.distance_to(right)
    if span < 2:
        return
    lift = 19 + min(23, span * .13)

    def point(frac):
        frac = max(0.0, min(1.0, frac))
        p = left.lerp(right, frac)
        wave = sin(pi * frac)
        p.y -= (wave ** .78) * lift + 1.8 * sin(t * 4.4 + frac * 7.5 + index * 1.9) * wave
        return p

    steps = 32
    points = [point(i / steps) for i in range(steps + 1)]
    traveled = [0.0]
    for a, b in zip(points, points[1:]):
        traveled.append(traveled[-1] + a.distance_to(b))
    total = traveled[-1]
    if total < 2:
        return

    pulse = .5 + .5 * sin(t * 4.6 + index * 1.7)
    pygame.draw.lines(surf, (69, 41, 10), False, points, 12)
    pygame.draw.lines(surf, (143, 88, 21), False, points, 7 + round(pulse * 2))
    pygame.draw.lines(surf, (231, 170, 49), False, points, 3)
    pygame.draw.aalines(surf, (255, 229, 140), False, points)

    spacing = 13.5
    count = max(3, round(total / spacing))
    step = total / count
    phase = (t * .46 + index * .29) % 1.0
    half_len = min(9.0, step * .68)
    half_wid = half_len * .56
    for k in range(count):
        s = (k + phase) * step
        i = max(0, min(len(traveled) - 2, bisect_left(traveled, s) - 1))
        seg = traveled[i + 1] - traveled[i]
        mix = (s - traveled[i]) / seg if seg > 1e-6 else 0.0
        center = points[i].lerp(points[i + 1], mix)
        tangent = points[i + 1] - points[i]
        if tangent.length_squared() < 1e-6:
            tangent = pygame.Vector2(1, 0)
        else:
            tangent = tangent.normalize()
        pygame.draw.polygon(surf, (66, 38, 8), _chain_ring(center, tangent, half_len + 1.3, half_wid + 1.3))
        pygame.draw.polygon(surf, (223, 155, 43), _chain_ring(center, tangent, half_len, half_wid))
        pygame.draw.polygon(surf, (255, 221, 123), _chain_ring(center, tangent, half_len * .66, half_wid * .50))
        pygame.draw.polygon(surf, (79, 47, 11), _chain_ring(center, tangent, half_len * .43, half_wid * .25))


class GrovePiles(PileScreen):
    def handle(self, ev):
        prepare_inspector(self, "reading")
        super().handle(ev)

    def draw_card(self, surf, rect, card, hot=False):
        draw_face(surf, rect, card, tuple(m["key"] for m in self.game.journey.slots(card)),
                  journey=self.game.journey, battle=getattr(self, "b", None))

    def _tabs(self):
        super()._tabs()
        self.tab_rects = [(rect, key, label.replace("Колода", "Добор") if key == "deck" else label)
                          for rect, key, label in self.tab_rects]

    def draw(self, surf):
        prepare_inspector(self, "reading")
        super().draw(surf)


class GroveFightScreen(BattleScreen):
    draw_pile_label = "добор"
    show_journal = False
    energy_orb_size = 168

    def __init__(self, game, battle):
        self.enemy_numbers = {}
        self.roster_offset = 0
        self.board_press = None
        self.proc_cues = []
        self.arrows = []
        self.contacts = []
        super().__init__(game, battle)
        self.view.multi_strikes = True
        self.volume_fx = VolumeFX(self.view)
        self.fx_pressed = False
        self.hv.face_tilt = self.tilted_face
        self.hv.face_key = self.card_face_key
        self.hv.focus_fx = self.hand_light
        self.seal_inspect = None
        self.note_editor = None
        self.sign_panel_rect = None
        self.sign_slots = []
        self.sign_tip_rect = None

    def hand_light(self, card, active, lead, glowing):
        source = self.sel[0].uid if self.sel else self.hv.hover
        if self.sel and source == card.uid:
            return (255, 188, 74)
        if card in self.hand_picks:
            return (255, 188, 74)
        if self.sel and self.sel[0] is not card:
            sel_card, sel_mode = self.sel
            if (sel_card.d[sel_mode].get("target") in M.HAND_TARGETS
                    and card in self.b.targets(sel_card, sel_mode)):
                if card.uid == getattr(self.hv, "target", None):
                    return (255, 238, 180)
                return (232, 198, 120)
        if getattr(self.b, "opposition", None):
            color, _ = enemy_view.card_warning(self.b.opposition, card)
            if color:
                return color
        if active:
            return (106, 235, 222)
        if lead:
            return (255, 126, 78) if source is not None and source != card.uid else (130, 255, 160)
        if glowing:
            return (255, 206, 100)

    def card_face(self, card, st, zoom=1.0):
        return self.tilted_face(card, st, None, zoom)

    def card_face_key(self, card):
        return (id(card.d), tuple(m["key"] for m in self.game.journey.slots(card)))

    def tilted_face(self, card, st, tilt, zoom=1.0):
        # Запас разрешения для наклона, вращения и плавного подъёма карты.
        width = max(512, min(768, self.face_w(zoom)))
        base = CF.face(card, *st, tilt=tilt, width=width, inverted=True)
        marks = self.game.journey.slots(card)
        return stamped(base, tuple(m["key"] for m in marks)) if marks else base

    def _show_seals_for_card(self, card):
        entries = seal_entries(self.game.journey, card=card, battle=self.b)
        if not entries:
            return False
        self.inspect = None
        self.seal_inspect = SealInspector(
            self.game, entries, title="ПЕЧАТИ", subtitle=card.name, card=card, back_tags=True)
        self.seal_inspect.mouse = self.mouse
        return True

    def _show_card_inspect(self, card):
        self.seal_inspect = None
        self.inspect = GroveInspector(self.game, card, state=self.state_of(card), pinned=True)
        self.inspect.mouse = self.mouse

    def _note_hovered_hand_card(self):
        if getattr(self, "mouse", (0, 0))[1] < self.hand_area.y:
            return None
        uid = self.hv.hit(self.mouse)
        return next((c for c in self.b.hand if c.uid == uid), None)

    def open_note(self, card):
        if card is not None:
            self.note_editor = NoteEditor(self.game.card_notes, card, self.b.journey.hero)

    def finish_note(self, result):
        if result == "save" and self.note_editor is not None:
            if self.note_editor.text.strip():
                self.note_editor.save()
                self.toast = (f"Заметка сохранена · {self.note_editor.name}", 1.5)
            else:
                self.toast = ("Пустая заметка не сохранена", 1.4)
        self.note_editor = None

    def draw_intro(self, surf):
        trial_id = getattr(self.game.journey, "trial_id", None)
        if not trial_id:
            return super().draw_intro(surf)
        sk = self.skin
        surf.native.fill((8, 7, 6))
        b = self.b
        k = min(1.0, self.intro_t / 0.4)
        col = tuple(int(c * k) for c in sk.p["title"])
        sk.text(surf, b.fight["name"], (self.W // 2, self.H // 2 - 18), 40, col, center=True, title=True)
        subtitle = "Испытание · " + TRIAL_BOSSES[trial_id]["tag"]
        sk.text(surf, subtitle, (self.W // 2, self.H // 2 + 26), 17,
                tuple(int(c * k) for c in sk.p["dim"]), center=True)
        for i in range(3):
            a = 0.5 + 0.5 * sin(self.intro_t * 5 - i * 0.9)
            pygame.draw.circle(surf, tuple(int(c * a * k) for c in sk.p["accent"]),
                               (self.W // 2 - 16 + i * 16, self.H // 2 + 62), 3)

    def mechanics_lines(self):
        rows = super().mechanics_lines()
        if getattr(self.b, "opposition", None):
            alerts = list(dict.fromkeys(enemy_view.status(self.b.opposition)))
            if alerts:
                rows.append((" · ".join(alerts), False))
        tech = getattr(self.b, "techniques", None)
        if tech:
            if self.b.journey.hero == "merc":
                card = self.sel[0] if self.sel and self.sel[1] == "main" else next(
                    (c for c in self.b.hand if c.uid == self.hv.hover), None)
                status = f"{tech.TYPES[tech.series_type]} · Серия {tech.rank}" if tech.rank else "Начало серии"
                if card:
                    status += f"  →  {tech.TYPES.get(card.d['type'], card.d['type'])} · Серия {tech.position(card)}"
                status += f" · Вуаль {min(3, self.b.hero.ds.get('silver', 0))}/3"
                status += f" · Заряд {min(3, self.b.hero.ds.get('charge', 0))}/3"
                if self.b.hero.ds.get("counter") or self.b.hero.ds.get("counter_plus"):
                    status += f" · Контратака {self.b.attack_value(self.b.hero, self.b.counter_damage())}"
                rows.append((status, False))
                if self.b.company.next_rank:
                    rows.append((f"Следующая · Серия {self.b.company.next_rank}", True))
                elif self.b.company.bridge:
                    rows.append(("Продолжение любым типом", True))
                if tech.order:
                    o = tech.order
                    label = (f"{o.get('kind')} → {o.get('text')}" if isinstance(o, dict)
                             else " → ".join(o))
                    rows.append(("Приказ · " + label, True))
            else:
                prev = tech.last_shot
                label = "—" if prev is None else "мишень" if prev.eid == "gh_dummy" else f"№{self.number(prev)}"
                status = f"Цель {label} · смены {min(tech.switches, 2)}/2"
                rows.append((status, False))
                if any(c.cid == "gh_moon" for c in self.b.run.deck):
                    phase = ("Новолуние", "Полумесяц", "Полнолуние")[tech.moon // 3]
                    rows.append((f"{phase} · {tech.moon}/6", tech.moon >= 3))
            if tech.hold:
                rows.append((f"Рубеж · удар на {3+self.b.hero.shield//2} при сближении", True))
            if tech.watch and tech.watch.alive:
                ready = tech.visible(tech.watch.cell)
                state = "в зоне выстрела" if ready else "вне зоны выстрела"
                rows.append((f"На мушке · {tech.watch.name} {state}", ready))
            if tech.decoy is not None:
                bait = tech.bait()
                rows.append(("Тень · " + (bait.name if bait else "нет цели"), bool(bait)))
        elif self.b.journey.hero == "pyro":
            if self.b.forge.records:
                rows.append(("Ритм · " + " → ".join(c.name for c, _ in self.b.forge.records), True))
            over = self.b.hero.ds["heat"] - 8
            if over > 0 and not self.b.items.mod("overheat_burn"):
                guard = self.b.hero.shield if self.b.forge.active("insulate") else 0
                rows.append((f"Перегрев · −{max(0, over*2-guard)} HP", False))
            tlen = sum(c.cid == "t_tlen" for c in self.b.hand)
            if tlen:
                rows.append((f"Тлен в руке · {tlen}", True))
        return rows

    def draw_mechanics(self, surf):
        """Плашка правил элиты/босса в верхней полосе, чтобы не закрывать поле боя."""
        lines = self.mechanics_lines()
        if not lines:
            return
        sk = self.skin
        b = self.b
        last = getattr(self.game.run, "last_floor", False)
        if getattr(self.game.journey, "trial_id", None):
            tag = " · испытание"
        else:
            tag = (" · босс главы" if last else " · страж лестницы") if b.fight.get("boss") else \
                " · элита" if b.fight.get("elite") else ""
        title = f"{b.fight['name']}{tag}"
        title_w = min(max(sk.size(title, 21, True)[0], 200) + 36, self.W - 640)
        left_bound = 278 + title_w + 14
        active = len(self.b.v.s["active"]) if isinstance(self.b, VoyageBattle) else 0
        icons_left = max(340, 328 + max(0, active - 1) * 40) + 12
        right_bound = self.W - icons_left
        gap = right_bound - left_bound
        max_w = max(320, min(760, self.W - 560))
        in_header = gap >= 200
        if in_header:
            max_w = min(max_w, gap)
        wrapped = []
        for text, dim in lines:
            wrapped.append((T.wrap(text, 14, max_w - 36), dim))
        widths = [sk.size(part, 14, not dim)[0] for parts, dim in wrapped for part in parts]
        w = min(max_w, max(widths) + 40) if widths else max_w
        h = sum(len(parts) * 20 for parts, _ in wrapped) + 14
        if in_header:
            top_h = 68 if b.garden is not None else 60
            y = 10 + max(0, (top_h - h) // 2)
            r = pygame.Rect(left_bound + max(0, (gap - w) // 2), y, w, h)
        else:
            r = pygame.Rect((self.W - w) // 2, 84, w, h)
        self._mechanics_rect = r
        sk.panel(surf, r, 236, accent=True)
        y = r.y + 17
        for parts, dim in wrapped:
            for part in parts:
                color = (205, 180, 135) if dim else (245, 200, 110)
                sk.text(surf, part, (r.centerx, y), 14, color, center=True, title=not dim)
                y += 20

    def enemy_tip_rows(self, u):
        rows = super().enemy_tip_rows(u)
        d = u.edef or {}
        if d.get("role_name"):
            extra = f"Роль: {d['role_name']}"
            if d.get("tactic"):
                extra += f" · Тактика: {d['tactic']}"
            rows.insert(1, (extra, (192, 218, 170), False))
        if getattr(self.b, "opposition", None):
            detail = self.b.opposition.description(u)
            if detail:
                rows = [r for r in rows if r[0] != d.get("about")]
                rows.insert(1, (detail, (255, 210, 135), False))
        return rows

    def hint_text(self):
        b = self.b
        if getattr(b, "opposition", None) and not self.busy:
            warning = enemy_view.hint(self, b.opposition)
            if warning:
                return warning
        if self.b.rituals and not self.sel:
            heat = pyro.forecast(b)
            forecast = [f"К началу хода {heat} жара"]
            for r in b.rituals:
                if not r.ready(b):
                    forecast.append(f"{r.card.name} · {r.damage} за {r.cost} · " +
                                    ("вручную" if r.charge else "ждёт врага"))
                    continue
                enough = heat >= r.cost
                forecast.append(f"{r.card.name} −{r.cost}" if enough else f"{r.card.name} сорвётся (нужно {r.cost})")
                if enough:
                    heat -= r.cost
            return " · ".join(forecast)
        if self.end_rect.collidepoint(self.mouse) and not self.busy and not self.sel:
            kept = [c.name for c in self.b.hand if "retain" in M.card_rules(c.d)
                    or c.uid in self.b.temporary_retain or self.b.protect_from_link(c)]
            return "В руке останутся " + ", ".join(kept) if kept else "Карты из руки уйдут в сброс"
        uid = self.sel[0].uid if self.sel else self.hv.hover
        card = next((c for c in self.b.hand if c.uid == uid), None)
        if card and not self.sel:
            light = self.b.held_light.get(card.uid, 0)
            if isinstance(self.b,VoyageBattle):
                light += self.b.bonus.get(card.uid,0)+self.b.v.s["props"].get(str(card.uid),{}).get("damage",0)
            label = self.game.seal_label(card)
            if card.cid.startswith("gp_"):
                label = " · ".join(filter(None, (*self.spell_details(card), label)))
            if card.base.get("alloy"):
                label = " · ".join(filter(None, (self.b.alloy.counters(card.cid), label)))
            if isinstance(self.b, VoyageBattle):
                extra = []
                if card in self.b.bonds:
                    extra.append("Близнец · "+self.b.bonds[card].name)
                if card in self.b.grafts:
                    extra.append("Прививка памяти")
                if card in self.b.backward:
                    extra.append("Обратная нить")
                if "Прорастание" in card.tag_ids or getattr(card, "living", False):
                    extra.append(f"Рост {self.b.ages.get(card.uid,0)}/3")
                if card.cid.startswith("e_part_") and "hopper" in self.b.garden.beasts:
                    extra.append("Перетащи на кузнечика, чтобы передать деталь")
                label = " · ".join(filter(None,[label,*extra]))
            if self.b.protect_from_link(card):
                duration = self.b.link_knots[card.uid]-self.b.turn+1
                label += (" · " if label else "") + f"Узел на запястье · ходов защиты {duration}"
            partners = self.game.journey.linked_to(card)
            if partners:
                label += (" · " if label else "") + "Связана с " + ", ".join(c.name for c in partners)
            if label or light:
                return " · ".join(filter(None, (label, f"+{light} урона" if light else "")))

        if not card and not self.sel and self.b.alloy.progress:
            return "Сплав · " + self.b.alloy.counters()
        return super().hint_text()

    def field_tip_rows(self, pos):
        cell = self.cell_at(pos)
        if cell is not None and field_tips.has_object(self.b, cell):
            return field_tips.rows(self.b, cell)
        best = None
        for p in field_tips.object_cells(self.b):
            x, y = self.view.cam(P.cell_screen(p))
            d = ((pos[0] - x) / 27) ** 2 + ((pos[1] - (y - 8)) / 30) ** 2
            if d <= 1.0 and (best is None or d < best[0]):
                best = (d, p)
        return field_tips.rows(self.b, best[1]) if best else []

    def draw_tip(self, surf):
        if (not self.ui_hidden and not self.sel and not self.inspect and not self.help_open
                and getattr(self, "relic_choice", None) is None
                and getattr(self, "seal_inspect", None) is None
                and getattr(self, "note_editor", None) is None
                and self.mouse[1] < self.hand_area.y):
            rows = self.field_tip_rows(self.mouse)
            if rows:
                lines = []
                for title, body, color in rows:
                    lines.append((title, color, True))
                    lines.extend((line, (226, 220, 208), False) for line in str(body).splitlines() if line)
                self.tip_box(surf, lines, self.mouse, 360)
                return
        super().draw_tip(surf)

    def draw_ui_top(self, surf):
        sprites = [self.hv.sprites[c.uid] for c in self.b.hand
                   if c.uid in self.hv.sprites and self.hv.sprites[c.uid].drawn_face
                   and "linked" in M.card_rules(c.d)]
        if len(sprites) >= 2:
            sprites.sort(key=lambda sprite: sprite.x)
            anchors = []
            for sprite in sprites:
                bump, dy = sprite.flip_bump()
                size, face_width = sprite.drawn_face
                tilt = sprite.tilt if abs(sprite.tilt[0]) + abs(sprite.tilt[1]) > 0.05 else (0, 0)
                anchor, = G.card_points(surf, size, (sprite.x, sprite.y + dy), sprite.a + sprite.f,
                                        sprite.s * bump * self.hv.cw / face_width, tilt,
                                        ((0.0, -0.43),))
                anchors.append(anchor)
            t = self.hv.t
            for index, (left, right) in enumerate(zip(anchors, anchors[1:])):
                _draw_gold_chain(surf, left, right, t, index)
            for index, point in enumerate(anchors):
                beat = .5 + .5 * sin(t * 5.2 + index * 1.4)
                cx, cy = round(point.x), round(point.y)
                pygame.draw.circle(surf, (73, 43, 10), (cx, cy), round(9.2 + beat * 1.2))
                pygame.draw.circle(surf, (194, 129, 35), (cx, cy), round(7.1 + beat * .7))
                pygame.draw.circle(surf, (246, 204, 100), (cx, cy), 4)
                pygame.draw.circle(surf, (113, 66, 16), (cx, cy), 2)
                pygame.draw.circle(surf, (255, 245, 199), (cx - 1, cy - 1), 1)
        super().draw_ui_top(surf)
        if self.fx_button_visible():
            r = self.fx_rect
            color = GOLD if self.game.volume_enabled else GREEN
            T.frame(surf, r, 250 if r.collidepoint(self.mouse) else 224, accent=color)
            mode = "3D" if self.game.volume_enabled else "Пиксели"
            T.text(surf, f"Эффекты · {mode}   F3", r.center, 14, color, True, center=True)
        if isinstance(self.b,VoyageBattle) and not (self.inspect or self.help_open or self.ui_hidden):
            self.draw_sign_tracker(surf)
        else:
            self.sign_panel_rect = None
            self.sign_slots = []
            self.sign_tip_rect = None
        if self.proc_cues and not (self.inspect or self.help_open or self.relic_choice or self.ui_hidden):
            for i, (event, _) in enumerate(self.proc_cues[-3:]):
                card = event["card"]
                sprite = self.hv.sprites.get(card.uid) if card else None
                y = 93 + 28*i
                if sprite and event["key"]:
                    draw_seal(surf, event["key"], (sprite.x+25, sprite.y-75), 33, -10)
                if event["key"]:
                    draw_seal(surf, event["key"], (302, y+10), 23)
                T.text(surf, event["text"], (320, y), 15, PAPER, True, shadow=True)

    @staticmethod
    def _sign_style(state):
        return {
            "ready": ((250, 214, 130), (46, 33, 18), 255),
            "active": ((152, 120, 76), (31, 24, 17), 245),
            "passive": ((122, 100, 72), (27, 21, 16), 230),
            "used": ((87, 77, 63), (21, 18, 15), 90),
            "inactive": ((112, 79, 68), (24, 19, 17), 90),
        }.get(state, ((122, 100, 72), (27, 21, 16), 230))

    @staticmethod
    def _sign_dot(surf, pos, state):
        fill, ring = {
            "ready": ((255, 224, 140), (56, 36, 12)),
            "used": ((84, 80, 72), (160, 152, 134)),
            "inactive": ((170, 96, 80), (54, 26, 20)),
        }[state]
        box = pygame.Rect(0, 0, 14, 14)
        box.center = pos
        target, dest = pixel_target(surf, box)
        sc = dest.w / 14
        c = dest.center
        pygame.draw.circle(target, (10, 7, 5), c, max(2, round(5 * sc)))
        pygame.draw.circle(target, ring, c, max(2, round(4 * sc)), max(1, round(sc)))
        if state == "used":
            half = max(1, round(2 * sc))
            pygame.draw.line(target, ring, (c[0] - half, c[1]), (c[0] + half, c[1]), max(1, round(sc)))
        else:
            pygame.draw.circle(target, fill, c, max(1, round(2.5 * sc)))

    @staticmethod
    def _sign_pill(surf, cell, text, state):
        col, accent = {
            "ready": ((255, 226, 146), (250, 214, 130)),
            "active": ((244, 216, 156), (170, 132, 82)),
            "used": ((154, 148, 136), (100, 90, 76)),
            "inactive": ((200, 140, 124), (120, 80, 68)),
        }.get(state, ((244, 216, 156), (170, 132, 82)))
        w = max(22, T.font(11, True).size(text)[0] + 10)
        pill = pygame.Rect(0, 0, w, 15)
        pill.midbottom = (cell.centerx, cell.bottom + 5)
        T.frame(surf, pill, 250, accent=accent, fill=(18, 12, 8), corners=False, radius=7)
        T.text(surf, text, pill.center, 11, col, True, center=True)

    def draw_sign_tracker(self, surf):
        """Активные знаки героя: отдельная панель под панелью героя, слева от поля боя."""
        b = self.b
        active = list(b.v.s["active"])
        self.sign_slots = []
        self.sign_tip_rect = None
        self.sign_panel_rect = None
        if not active:
            return
        cols, cell, gap, gap_y, pad = 2, 54, 8, 6, 6
        rows = (len(active) + cols - 1) // cols
        w = pad * 2 + cols * cell + (cols - 1) * gap
        h = 22 + rows * cell + (rows - 1) * gap_y + 5
        panel = pygame.Rect(8, 10 + self.side_height() + 8, w, h)
        self.sign_panel_rect = panel
        T.frame(surf, panel, 235, accent=(152, 117, 74), fill=(24, 18, 13), corners=False, radius=9)
        T.text(surf, "ЗНАКИ ГЕРОЯ", (panel.x + pad, panel.y + 4), 11, (238, 204, 138), True)
        for i, key in enumerate(active):
            row, col = divmod(i, cols)
            row_n = min(cols, len(active) - row * cols)
            start = panel.x + (w - (row_n * cell + (row_n - 1) * gap)) // 2
            cell_rect = pygame.Rect(start + col * (cell + gap),
                                    panel.y + 22 + row * (cell + gap_y), cell, cell)
            self.sign_slots.append((cell_rect, key))
            badge, state, _detail = b.sign_status(key)
            accent, fill, alpha = self._sign_style(state)
            T.frame(surf, cell_rect, 240, accent=accent, fill=fill, corners=False, radius=10)
            draw_seal(surf, "hero_" + key, cell_rect.center, cell - 4, -5, alpha=alpha)
            if badge:
                self._sign_pill(surf, cell_rect, badge, state)
            elif state in ("ready", "used", "inactive"):
                self._sign_dot(surf, (cell_rect.right - 7, cell_rect.top + 7), state)
        hovered = next(((r, key) for r, key in self.sign_slots if r.collidepoint(self.mouse)), None)
        if hovered is None:
            return
        r, key = hovered
        badge, state, detail = b.sign_status(key)
        name, body = GLOBALS[key]
        tw = min(340, max(240, self.W - panel.right - 22))
        inner = tw - 28
        status_lines = wrap_text(surf, detail, 13, inner) if detail else []
        body_lines = wrap_text(surf, body, 13, inner)
        text_h = 19 + (len(status_lines) * 18 + (4 if body_lines else 2) if status_lines else 0) + len(body_lines) * 17
        th = 12 + text_h + 8
        tx = panel.right + 10
        ty = max(10, min(self.H - th - 10, r.centery - th // 2))
        tip = pygame.Rect(tx, ty, tw, th)
        self.sign_tip_rect = tip
        T.frame(surf, tip, 246, accent=(174, 138, 86), fill=(22, 17, 12), corners=False, radius=8)
        T.text(surf, name, (tip.x + 14, tip.y + 9), 16, (249, 221, 164), True)
        y = tip.y + 30
        if status_lines:
            col = {"ready": (255, 225, 146), "active": (211, 232, 198), "used": (152, 158, 146),
                   "inactive": (230, 158, 138), "passive": (211, 232, 198)}.get(state, PAPER)
            for ln in status_lines:
                T.text(surf, ln, (tip.x + 14, y), 13, col, state == "ready")
                y += 18
            y += 4 if body_lines else 2
        for ln in body_lines:
            T.text(surf, ln, (tip.x + 14, y), 13, (236, 228, 212))
            y += 17

    def update(self, dt):
        now = self.view.clock
        self.volume_fx.update()
        self.arrows = [a for a in self.arrows if now < a[0] + a[1]]
        self.contacts = [c for c in self.contacts if now < c[0] + .2]
        self.proc_cues = [(event, left-dt) for event, left in self.proc_cues if left > dt]
        if (self.seal_inspect is not None and self.seal_inspect.card is not None
                and self.seal_inspect.card not in self.b.hand):
            self.seal_inspect = None
        super().update(dt)

    def deck_fx(self, event):
        from ui import grove_legacy_spells
        kind = event["kind"]
        unit = event.get("unit")
        if kind == "grove_proc":
            self.proc_cues.append((event, 1.65))
        elif kind == "grove_spell":
            from ui import grove_spells
            grove_spells.cue(self.view, event)
        elif kind == "grove_field":
            from ui import grove_field_fx
            grove_field_fx.cue(self.view, event)
        elif (kind == "react" and event.get("what") == "flare"
              and getattr(unit, "eid", None) == "grove_prop"):
            # Взрыв предмета поля рисует пиксельный слой (grove_field_fx), а не старый fire_explosion.
            self.view.float_text(unit, "Вспышка!", (255, 180, 90), 16, ttl=1.0, dy=-16)
            self.shake(6, 0.05)
        elif kind == "grove_chain":
            grove_legacy_spells.linked_chain(self.view, unit, event["count"])
        elif kind == "grove_bud":
            grove_legacy_spells.bud_reaction(self.view, unit)
        elif kind == "elf_effect" and event["look"] in ("plant", "summon"):
            if not getattr(unit, "grove_seed", None):
                if not grove_legacy_spells.species(self.view, unit, event["look"]):
                    super().deck_fx(event)
        elif kind == "plant_mature":
            super().deck_fx(event)
            if not getattr(unit, "grove_seed", None):
                grove_legacy_spells.species(self.view, unit, "plant", grown=True)
        elif kind == "merge_weapon":
            super().deck_fx(event)
            from .content import UNIVERSAL
            grove_legacy_spells.assembled(self.view, unit, any(c.cid == UNIVERSAL for c in event["parts"]))
        else:
            super().deck_fx(event)

    def pump(self):
        # У пошагового выстрела нет таймера симуляции. Задаём длительность
        # самому пиксельному снаряду, чтобы IMPACT дождался контакта.
        impacts = []
        if self.view.pix.on:
            for event in self.combat.events:
                if (event["t"] == "skill" and event.get("skill") in ("aimed_shot", "headshot")
                        and event.get("hit") is None and not event.get("effect_only")
                        and event.get("target") is not None):
                    distance = cheb(event["unit"].cell, event["target"].cell)
                    event["hit"] = min(.26, .12 + .022 * distance)
                    if event["skill"] == "aimed_shot":
                        self.arrows.append(impact.arrow(self.view, event))
                elif (event["t"] == "damage" and event["kind"] in ("melee", "ranged")
                      and (event["amount"] or event["absorbed"])):
                    impacts.append(event)
        events = tuple(self.combat.events)
        wait = super().pump()
        if events:
            self.volume_fx.record(events, self.b.hero, self.game.journey.hero, wait)
            from ui import grove_merc_spells
            grove_merc_spells.record(self.view, self.b, events, wait)
        for event in impacts:
            self.weapon_impact(event)
        return wait

    def weapon_impact(self, event):
        unit = event["unit"]
        x, y = self.view.ground_pos(unit)
        motif = self.view.pix.motif
        heavy = event["amount"] >= 12
        direction = 1 if x >= self.view.ground_pos(self.b.hero)[0] else -1
        if unit is self.b.hero:
            direction = -1
        multi = event.get("multi")
        variant = multi[0] if multi else 0
        self.contacts.append((self.view.clock, P.project(x - direction * .21, y, .5)[:2],
                              event["absorbed"], heavy, variant))
        anim = self.view.anim(unit)
        anim.hit = min(anim.hit, .115)
        if unit is not self.b.hero and not anim.lunge and not unit.obj:
            anim.lunge_dir = (direction * (.8 if heavy else .45), 0)
            anim.lunge = .18
        for fx in reversed(self.view.fx):
            if getattr(fx, "dmg", None) and fx.dmg[0] is unit:
                # Число рядом с силуэтом остаётся читаемым во время белой вспышки.
                fx.x = self.view.unit_pos(unit)[0] + direction * 38
                break
        if event["absorbed"]:
            motif.shards(x, y, .48, "steel", n=9, speed=2.1, life=.36)
        elif event["kind"] == "ranged":
            motif.shards(x, y, .5, "oil", n=7, speed=1.6, life=.32)
        if heavy or event["kind"] == "melee":
            motif.puff(x, y, .04, "dust", n=10 if heavy else 5, size=1.6, life=.32, spread=.85)
        if heavy:
            self.shake(2, .035)

    def draw(self, surf):
        prepare_inspector(self, "inspect")
        super().draw(surf)
        if self.journal_hint_visible():
            j = self.game.journey
            lesson = j.starting_lesson
            instruction = lesson.lesson
            if self.b.garden and not j.packets and j.school == 1 and self.b.garden.growing():
                plant = self.b.garden.growing()[0]
                instruction = f"{plant.name} уже растёт. Сыграй «Тропу» с печатью и закончи шаг рядом."
            elif self.b.garden and j.school == 3 and self.b.garden.blueprint_recipes:
                instruction = "Открой Добор или Сброс и найди части чертежа. Собери их вместе в руке."
            wrapped = T.wrap(instruction, 14, 274)
            panel = pygame.Rect(276, 12, 288, 32+len(wrapped)*16)
            T.frame(surf, panel, 226, accent=GREEN, fill=(19, 35, 30))
            y = panel.y+5
            T.text(surf, lesson.theme + " · H", (panel.x+7, y), 15, GOLD, True)
            for line in wrapped:
                y += 16
                T.text(surf, line, (panel.x+7,y), 14,PAPER)
        if not self.ui_hidden and not self.help_open:
            for card in self.b.hand:
                if self.game.card_notes.has(card.cid):
                    sp = self.hv.sprites.get(card.uid)
                    if sp is not None:
                        draw_note_mark(surf, self.hv.rect_of(sp))
        if self.seal_inspect is not None:
            self.seal_inspect.draw(surf)
        if self.note_editor is not None and not getattr(self, "note_overlay_self_drawn", False):
            self.note_editor.draw(surf, self.W, self.H, self.mouse)

    def journal_hint_visible(self):
        j = self.game.journey
        return (not getattr(j, "trial_id", None) and j.stage == 0
                and (not j.legacy or j.attempt == 1) and self.b.turn == 1
                and not (self.sel or self.busy or self.help_open or self.ui_hidden)
                and self.shown_t is not None and not self.inspect and self.seal_inspect is None)

    def help_rows(self):
        j = self.game.journey
        if getattr(j, "trial_id", None):
            lesson = [("Испытание", "Бой идёт только колодой чипа: HP на максимуме, реликвии и предметы не работают.")]
        else:
            school = j.starting_lesson
            lesson = [(school.theme if i == 0 else "", line)
                      for i, line in enumerate(T.wrap(school.lesson, 14, 488))]
        if j.hero == "merc":
            lesson.extend([
                ("Серия", "Три карты одного типа подряд. Смена типа сбрасывает серию."),
                ("Основной режим", "Серия сохраняется между ходами. Простые карты не влияют."),
                ("Серия 2", "Эффект действует только на второй карте одного типа подряд."),
                ("Серия 3", "После третьей карты начинается новая серия. Бонусы указаны на картах и печатях.")])
        elif j.hero == "hunter":
            lesson.extend([
                ("Смена цели", "Стреляй по разным целям. Золотой знак отмечает прошлую."),
                ("Награда за ход", "Первая смена даёт карту и 1 энергию, вторая ещё 1 энергию."),
                ("Мишени · до двух", "Попадание разбивает мишень и даёт рикошет по врагу."),
                ("Связь целей", "Выстрел отскакивает по группе. Новая группа заменяет старую."),
                ("Рикошет", "4 урона ближайшему видимому врагу в радиусе 6. Меняет цель."),
                ("Стрелы", "После выстрела или в конце хода изгоняются из руки. В доборе остаются."),
                ("Пристрелка", "После розыгрыша силы заряды дают один выстрел. Без цели сохраняются.")])
        if self.b.rituals:
            lesson.extend(("Ритуал", line) for line in T.wrap(self.hint_text(), 14, 488))
        if self.b.fuel_spent:
            lesson.append(("Топка", f"Сожжено за этот бой · {self.b.fuel_spent}"))
        if self.b.alloy.progress:
            lesson.extend(("Сплав", line) for line in T.wrap(self.b.alloy.counters(), 14, 488))
            lesson.append(("", "Копия сохраняется в руке и изгоняется при розыгрыше."))
        return [
            ("Карта", "Перенеси на цель или щёлкни карту, затем цель."),
            ("Автоцель", "На свободном поле подсветится цель быстрого броска."),
            ("ПКМ", "Повернуть карту. Доступно и во время переноса."),
            ("Shift", "Рассмотреть карту, теги и печати."),
            ("Заметка · N", "Наведи карту в руке или открой её по Shift и нажми N — записать замечание."),
            ("Space · Esc", "Конец хода · закрыть окно, снять прицел или открыть меню."),
            ("H или ?", "Боевые подсказки. В бою также можно открыть Добор и Сброс."),
            *lesson,
        ]

    def open_pile(self, key):
        self.game.scene = GrovePiles(self.game, self, key)

    def side_height(self):
        base = 124 + (10 if self.b.garden is not None else 0)
        if any(r.charge for r in self.b.rituals):
            return base + 38
        if getattr(self.b, "hunter_kit", None) and self.b.techniques.active("gh_sentry"):
            return base + 48
        if self.b.garden is None:
            return base
        return base + ELF.garden_height(self.b.garden) - 14

    def draw_side_extra(self, surf, r):
        if self.game.journey.hero in ("pyro", "merc", "hunter"):
            dest = pygame.Rect(r.x + 8, r.y + 10, 64, 64)
            face = hero_portrait(self.game.journey.hero, 64)
            if G.is_canvas(surf):
                surf.native.blit(face, surf.rect(dest))
            else:
                surf.blit(face, dest)
        if getattr(self.b, "hunter_kit", None) and self.b.techniques.active("gh_sentry"):
            tech = self.b.techniques
            n, aim = tech.arrows, tech.sentry_target()
            y = r.bottom - 42
            self.skin.text(surf, f"Пристрелка {n}/8", (r.x + 14, y), 14, GOLD, title=True)
            if n:
                label = f"{2*n} → №{self.number(aim)}" if aim else "нет цели"
                self.skin.text(surf, label, (r.x + 160, y), 14, T.TEXT)
            for i in range(8):
                x = r.x + 15 + i*27
                points = [(x, y+21), (x+18, y+21), (x+24, y+25),
                          (x+18, y+29), (x, y+29), (x+5, y+25)]
                pygame.draw.polygon(surf, GOLD if i < n else (42, 34, 24), points)
                pygame.draw.polygon(surf, (255, 227, 154) if i < n else (122, 102, 62), points, 1)
        self.ritual_button = None
        if self.b.rituals:
            manual = [v for v in self.b.rituals if v.charge]
            if manual:
                v = min(manual, key=lambda x: x.cost)
                self.ritual_button = area = pygame.Rect(r.x+14, r.bottom-38, r.w-28, 26)
                color = GOLD if self.b.hero.ds["heat"] >= v.cost else (177, 127, 105)
                pygame.draw.rect(surf, (48, 26, 22), area, border_radius=4)
                pygame.draw.rect(surf, color, area, 1, border_radius=4)
                text = f"Зажечь · {v.damage} за {v.cost} жара" if len(manual) == 1 else "Зажечь Ритуал…"
                self.skin.text(surf, text, area.center, 14, color, center=True)
            available = pyro.forecast(self.b)
            due = sum(ritual.cost for ritual in self.b.rituals if ritual.ready(self.b))
            label, color = ("Ритуал", GOLD) if available >= due else ("Срыв", (255, 145, 111))
            if due:
                T.text(surf, f"{label} · {available}/{due}", (r.x+134, r.y+63), 14, color, True)
        if self.b.garden is None:
            self.garden_rows = []
            return
        base = 134
        pygame.draw.line(surf, (86, 75, 58), (r.x + 14, r.y + base - 4),
                         (r.right - 14, r.y + base - 4), 1)
        _, self.garden_rows = ELF.draw_garden(
            surf, self.skin, self.b.garden, r.x, r.bottom, self.mouse, self.hover_cell,
            embedded=True, width=r.w)

    def draw_mechanic(self, surf, x, y):
        if self.b.garden is not None:      # счётчик фей уже в общей панели героя
            return None
        return super().draw_mechanic(surf, x, y)

    def draw_hand_energy(self, surf):
        if not self.elf_energy:
            super().draw_hand_energy(surf)
            return
        b, sk = self.b, self.skin
        x, y = 104, T.SCREEN_H - 160
        ELF.draw_energy(surf, sk, x, y, b.energy, b.max_energy,
                        fraction=self.shown_energy, t=self.hv.t, size=self.energy_orb_size)

    def draw_top(self, surf):
        j = self.game.journey
        self.bag.bar(surf, j.run, (278, 12), self.mouse, battle=self.b)
        sk = self.skin
        hr = self.help_rect
        hot = hr.collidepoint(self.mouse) or self.help_open
        sk.badge(surf, hr.center, 15, "", sk.p["accent"] if hot else sk.p["dim"])
        sk.text(surf, "?", hr.center, 20, sk.p["title"], center=True, title=True)

    def fit_board(self):
        from deck.screens.rendering import CH
        P.fit(158, 92, self.W-292, self.H-getattr(getattr(self, "hv", None), "ch", CH)-18)
        self.view._ground = None

    def number(self, u):
        return self.enemy_numbers.setdefault(u.id, len(self.enemy_numbers)+1)

    def roster(self):
        foes = self.b.foes()
        top = 62
        visible = max(1, (self.hand_area.top-top-40)//48)
        self.roster_offset = min(self.roster_offset, max(0,len(foes)-visible))
        shown = foes[self.roster_offset:self.roster_offset+visible]
        box = pygame.Rect(self.W-268, top, 252, 37+48*len(shown))
        return box, shown

    def roster_enemy(self):
        box, foes = self.roster()
        for i, foe in enumerate(foes):
            if pygame.Rect(box.x+6,box.y+31+i*48,box.w-12,46).collidepoint(self.mouse):
                return foe
        return None

    def collect_hints(self, hints):
        if not self.ui_hidden and getattr(self.b, "opposition", None):
            enemy_view.hints(self.b.opposition, hints)
        if getattr(self.b,"snares",None):
            hints.zone(list(self.b.snares), (247,178,74), 80, 233, 2.5)
        super().collect_hints(hints)
        if not self.ui_hidden:
            tech = getattr(self.b, "techniques", None)
            if tech:
                if tech.decoy is not None:
                    hints.zone([tech.decoy], (142, 223, 225), 90, 234, 2)
                if tech.watch and tech.watch.alive:
                    color = (255, 195, 53) if tech.visible(tech.watch.cell) else (153, 153, 153)
                    hints.zone([tech.watch.cell], color, 55, 215, 2)
                for cell, kind in tech.traps.items():
                    color = {"spikes": (237, 96, 57), "spores": (159, 221, 78)}.get(kind, (160, 124, 224))
                    hints.zone([cell], color, 52, 205, 2)
                if tech.track:
                    bait = tech.bait()
                    for foe in self.b.foes():
                        if foe.ds["mark"]:
                            path = tech.path(foe, tech.decoy if foe is bait else self.b.hero.cell)
                            if path:
                                hints.zone(path, (171, 230, 91), 68, 215, 2)
            for ritual in self.b.rituals:
                hints.zone(ritual.cells, (255,148,60), 38, 185, 2)
            if self.sel and self.sel[1] == "main" and self.sel[0].cid.startswith("gp_"):
                card = self.sel[0]
                main = card.d["main"]
                shape = main.get("shape")
                if card.cid == "gp_white" and self.b.hero.ds["heat"] >= main["threshold"]:
                    shape = "row"
                if main["target"] == "self" and (card.cid == "gp_sun" or
                                                 any(o["op"] == "all_foes" for o in main["do"])):
                    shape = "field"
                if shape:
                    target, _ = self.aim()
                    if target is not None or shape == "field":
                        cells = pyro.zone(self.b, shape, getattr(target, "cell", target))
                        hints.zone(cells, (255,148,60), 70, 230, 2.5)
        if self.ui_hidden or self.busy or self.sel or self.inspect or self.help_open:
            return
        foe = self.roster_enemy()
        if foe is None:
            return
        hints.ring(self.feet(foe), .48, GOLD, 245, 2.8, squash=.55)
        intent = foe.intent or {}
        kind = intent.get("kind")
        if kind in ("shot", "pull"):
            cells = self.b.fire_zone(foe, intent)
        elif kind == "zone":
            cells = self.b.zone_hit_cells(intent)
        else:
            cells = intent.get("cells", ())
        if cells:
            hints.zone(cells, (255, 164, 92), 50, 250, 2.8)

    @property
    def fx_rect(self):
        return pygame.Rect(self.W-201, 15, 185, 36)

    def fx_button_visible(self):
        return not (self.ui_hidden or self.help_open or self.inspect or self.seal_inspect
                    or self.relic_choice or self.drag or self.b.result)

    def handle(self, ev):
        if self.note_editor is not None:
            result = self.note_editor.handle(ev)
            if result in ("save", "cancel"):
                self.finish_note(result)
            return
        if (ev.type == pygame.KEYDOWN and ev.key == pygame.K_n and not getattr(ev, "repeat", False)
                and not getattr(self, "picker", None)):
            card = None
            if self.seal_inspect is not None and self.seal_inspect.card is not None:
                card = self.seal_inspect.card
            elif self.inspect is not None and getattr(self.inspect, "card", None) is not None:
                card = self.inspect.card
            elif self.ready() and not self.ui_hidden:
                card = self._note_hovered_hand_card()
            if card is not None and not self.busy and not self.b.result:
                self.open_note(card)
                return
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F3 and not getattr(ev, "repeat", False):
            self.game.volume_enabled = not self.game.volume_enabled
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.fx_pressed = self.fx_button_visible() and self.fx_rect.collidepoint(ev.pos)
            if self.fx_pressed:
                return
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.fx_pressed:
            self.fx_pressed = False
            if self.fx_button_visible() and self.fx_rect.collidepoint(ev.pos):
                self.game.volume_enabled = not self.game.volume_enabled
            return
        if self.seal_inspect is not None:
            if hasattr(ev, "pos"):
                self.mouse = ev.pos
                self.seal_inspect.mouse = ev.pos
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    self.seal_inspect = None
                elif ev.key == pygame.K_t and self.seal_inspect.card is not None:
                    card = self.seal_inspect.card
                    self._show_card_inspect(card)
                elif ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                    pass
                return
            if ev.type == pygame.MOUSEBUTTONDOWN:
                if ev.button == 1:
                    picked = self.seal_inspect.pick(ev.pos)
                    if picked == "tags" and self.seal_inspect.card is not None:
                        self._show_card_inspect(self.seal_inspect.card)
                    elif not self.seal_inspect.contains(ev.pos):
                        self.seal_inspect = None
                elif ev.button == 3:
                    self.seal_inspect = None
                return
            if ev.type == pygame.MOUSEWHEEL:
                self.seal_inspect.wheel(ev.y)
            return
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_t and self.inspect is not None:
            if self._show_seals_for_card(self.inspect.card):
                return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.inspect is not None:
            rect = getattr(self.inspect, "seals_rect", None)
            if rect is not None and rect.collidepoint(ev.pos) and self._show_seals_for_card(self.inspect.card):
                return
        if (ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.drag and self.sel
                and self.b.garden and self.b.garden.beasts.get("hopper") and not self.busy):
            from .expansion import is_part
            card=self.sel[0]
            bug=self.b.garden.beasts["hopper"]
            if is_part(card) and card in self.b.hand and (self.view.pick_unit(ev.pos) is bug or self.cell_at(ev.pos)==bug.cell):
                self.cancel_pointer()
                self.sel=None
                if bug.cargo is None:
                    self.b.hand.remove(card)
                    bug.cargo=card
                    self.b.flare("f_hopper",bug.cell)
                    self.toast=("Кузнечик принял деталь",1.3)
                else:self.toast=("Кузнечик уже несёт деталь",1.3)
                return
        if ev.type == pygame.WINDOWFOCUSLOST:
            self.cancel_pointer()
            return
        if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT) and self.drag:
            self.cancel_pointer()
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE and (self.drag or self.press or self.board_press):
            self.cancel_pointer()
            self.sel = None
            return
        if self.relic_choice is not None:
            super().handle(ev)
            return
        if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.ready()
                and getattr(self, "ritual_button", None) and self.ritual_button.collidepoint(ev.pos)
                and not (self.busy or self.sel or self.drag or self.chain_pick or self.inspect
                         or self.pick or self.prayer or self.help_open or self.ui_hidden or self.b.result)):
            self.run_job(pyro.trigger(self.b))
            return
        if (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE and self.ready()
                and not (self.sel or self.pick or self.prayer or self.inspect or self.help_open
                         or self.busy or self.ui_hidden or self.chain_pick)
                and self.game.journey.phase == "battle" and not self.game._trial_real
                and not getattr(self.game.journey, "short", False) and not getattr(self.game.journey, "puzzle", False)
                and hasattr(self.game, "run_hub")):
            self.game.run_hub()
            return
        if ev.type == pygame.MOUSEWHEEL and not (self.inspect or self.relic_choice or self.help_open
                                                or self.ui_hidden) and self.roster()[0].collidepoint(self.mouse):
            self.roster_offset = max(0,self.roster_offset-ev.y)
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not (self.inspect or self.help_open or self.busy):
            if self.end_rect.collidepoint(ev.pos) or (self.sel and ev.pos[1] < self.hand_area.y
                                                       and self.hv.hit(ev.pos) is None):
                self.board_press = ev.pos
                return
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.board_press is not None:
            start, self.board_press = self.board_press, None
            same_end = self.end_rect.collidepoint(start) and self.end_rect.collidepoint(ev.pos)
            same_point = pygame.Vector2(start).distance_to(ev.pos) <= 10
            if not self.busy and (same_end or same_point and not self.end_rect.collidepoint(start)):
                super().handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=ev.pos))
                if self.press is not None:
                    self.cancel_pointer()
            return
        super().handle(ev)

    def unplayable_reason(self, card, mode):
        if mode=="main" and isinstance(self.b,VoyageBattle) and self.b.can_afford(card):
            reason={"f_snare":"Нужны деталь в руке и свободная клетка", "f_trail":"Сначала призови зверя",
                    "f_queen":"Собери хотя бы 3 феи", "f_salvage":"В руке нет оружия для разборки",
                    "f_twins":"Нужны две свободные карты в руке", "f_seed":"Нужны вторая карта и свободная клетка"}
            if card.cid in reason:
                return reason[card.cid]
        return super().unplayable_reason(card,mode)

    def fire(self, card, mode, target):
        if mode != "main" or card.cid not in ("g_transplant", "g_harvest") or self.busy:
            return super().fire(card, mode, target)
        self.sel = None
        self.run_job(self.plan_garden_card(card, target))

    def plan_garden_card(self, card, target):
        garden = self.b.garden
        plants = [(f"{p.name} · {cell_name(p.cell)}", p) for p in garden.growing()]
        plant = yield from choose("Выбери растущее растение", plants)
        if plant is None:
            return
        cell = None
        if card.cid == "g_transplant":
            reach, cells = garden.transplant_cells(plant)
            cell = yield from choose(f"Пересадка · выбери клетку в пределах {reach}",
                                     [(cell_name(p), p) for p in cells])
            if cell is None:
                return
        self.b.garden_plan = (card, plant, cell)
        try:
            x, y = self.view.cam(P.cell_screen(cell)) if cell is not None else self.view.cam(self.view.feet_pos(plant))
            self.hv.played(card, (x, y-32))
            yield from self.b.play(card, "main", target)
        finally:
            self.b.garden_plan = None

    def _relic_preview_card(self, choice, value):
        """Карта для показа варианта: сам объект, пара (источник, карта) или id карты/токена."""
        if isinstance(value, M.Card):
            return value
        if (isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], M.Card)
                and not isinstance(value[0], M.Card)):
            return value[1]
        if not isinstance(value, str):
            return None
        hand_card = next((c for c in getattr(self.b, "hand", ()) if c.cid == value), None)
        if hand_card is not None:
            return hand_card
        cache = getattr(choice, "_grove_preview_cards", None)
        if cache is not None and value in cache:
            return cache[value]
        defs = getattr(getattr(self.b, "run", None), "defs", None) or {}
        base = defs.get(value)
        full_defs = defs
        if not isinstance(base, dict):
            from .quiver import TOKENS
            base = TOKENS.get(value)
            if not isinstance(base, dict):
                return None
            full_defs = {**defs, value: base}
        seq = getattr(self, "_preview_card_seq", 0) - 1
        self._preview_card_seq = seq
        try:
            card = M.Card(value, full_defs, uid=seq)
        except Exception:
            return None
        if cache is None:
            cache = {}
            try:
                choice._grove_preview_cards = cache
            except Exception:
                return card
        cache[value] = card
        return card

    def _relic_card_options(self, choice):
        """Опции-карты (включая карты по id, токены и пары «источник, карта») или None."""
        if not choice.options:
            return None
        out = []
        for label, value in choice.options:
            card = self._relic_preview_card(choice, value)
            if card is None:
                return None
            out.append((label, value, card))
        return out

    def _relic_in_hand(self, cards):
        hand = {id(c) for c in self.b.hand}
        return bool(cards) and all(id(c) in hand for c in cards)

    @staticmethod
    def _relic_label_suffix(label, card):
        prefix = card.name + " · "
        return label[len(prefix):] if label.startswith(prefix) else ""

    def _relic_prompt_rect(self, choice, *, above_hand):
        max_w = min(self.W - 80, 720)
        title_lines = T.wrap(choice.prompt, 17, max_w - 40, True) or [choice.prompt]
        hint = "Клик по карте в руке" if above_hand else "Клик по парящей карте"
        hint_w = T.font(13).size(hint)[0]
        skip_w = T.font(13, True).size("Пропустить · Esc")[0] if choice.allow_skip else 0
        title_w = max(T.font(17, True).size(line)[0] for line in title_lines)
        extra = skip_w + 52 if choice.allow_skip else 28
        w = max(380, min(max_w, max(title_w + 48, hint_w + extra)))
        h = 10 + 21 * len(title_lines) + 4 + 20 + 8
        y = max(154, self.hand_area.top - h - 12) if above_hand else 82
        return pygame.Rect((self.W - w) // 2, y, w, h)

    def _relic_skip_rect(self, choice, prompt):
        if not choice.allow_skip:
            return None
        sw = T.font(13, True).size("Пропустить · Esc")[0]
        return pygame.Rect(prompt.right - sw - 24, prompt.bottom - 28, sw + 18, 20)

    def _draw_relic_prompt(self, surf, choice, *, above_hand):
        r = self._relic_prompt_rect(choice, above_hand=above_hand)
        T.frame(surf, r, 250, accent=(242, 207, 137), fill=(27, 22, 18), corners=False, radius=10)
        pygame.draw.line(surf, (242, 207, 137), (r.x + 3, r.y + 2), (r.right - 4, r.y + 2), 1)
        lines = T.wrap(choice.prompt, 17, r.w - 40, True) or [choice.prompt]
        y = r.y + 8
        for line in lines:
            T.text(surf, line, (r.centerx, y), 17, GOLD, True, center=True, shadow=True)
            y += 21
        hint = "Клик по карте в руке" if above_hand else "Клик по парящей карте"
        T.text(surf, hint, (r.x + 18, r.bottom - 24), 13, PAPER)
        sr = self._relic_skip_rect(choice, r)
        if sr is not None:
            hot = sr.collidepoint(self.mouse)
            T.text(surf, "Пропустить · Esc", sr.center, 13,
                   (255, 228, 165) if hot else (217, 191, 145), True, center=True)
        return r

    def _floating_card_layout(self, choice, opts):
        prompt = self._relic_prompt_rect(choice, above_hand=False)
        margin = 24
        top = prompt.bottom + 10
        area = pygame.Rect(margin, top, self.W - margin * 2, max(140, self.H - top - 14))
        n = len(opts)
        gap_x, gap_y = 12, 10
        max_cols = min(n, 12 if area.w < 1500 else 16)
        best = None
        for cols in range(1, max_cols + 1):
            rows = (n + cols - 1) // cols
            cw = min(214, (area.w - gap_x * (cols - 1)) // cols)
            ch_max = (area.h - gap_y * (rows - 1)) // max(1, rows)
            if ch_max <= 8:
                continue
            cw = min(cw, int(ch_max / 1.5))
            if cw < 28:
                continue
            if best is None or cw > best[0] or (cw == best[0] and cols > best[1]):
                best = (cw, cols, rows)
        cw, cols, rows = best if best is not None else (72, 1, n)
        ch = round(cw * 1.5)
        gap_x, gap_y = min(gap_x, max(4, cw // 8)), min(gap_y, max(4, ch // 14))
        grid_h = rows * ch + gap_y * (rows - 1)
        y0 = area.y + max(0, (area.h - grid_h) // 2)
        t = self.hv.t
        layout = []
        for i, (label, value, card) in enumerate(opts):
            row, col = divmod(i, cols)
            row_n = min(cols, n - row * cols)
            row_w = row_n * cw + gap_x * (row_n - 1)
            row_x = area.centerx - row_w // 2
            bob = round(2.5 * sin(t * 1.6 + i * 0.8))
            arc = round(5 * sin(pi * (col + 1) / (row_n + 1))) if row_n > 1 else 0
            x = row_x + col * (cw + gap_x)
            y = y0 + row * (ch + gap_y) - arc + bob
            layout.append((pygame.Rect(x, y, cw, ch), label, value, card))
        return layout, prompt

    def _handle_hand_card_choice(self, ev, choice, opts):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE and choice.allow_skip:
                self.complete_relic_choice(None)
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                index = ev.key - pygame.K_1
                if index < len(opts):
                    self.complete_relic_choice(opts[index][1])
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = ev.pos
            if ev.button == 3:
                if choice.allow_skip:
                    self.complete_relic_choice(None)
                return
            if ev.button != 1:
                return
            prompt = self._relic_prompt_rect(choice, above_hand=True)
            sr = self._relic_skip_rect(choice, prompt)
            if sr is not None and sr.collidepoint(ev.pos):
                self.complete_relic_choice(None)
                return
            uid = self.hv.hit(ev.pos)
            card = next((c for c in self.b.hand if c.uid == uid), None)
            if card is not None:
                for label, value, optcard in opts:
                    if optcard is card:
                        self.complete_relic_choice(value)
                        return

    def _handle_floating_card_choice(self, ev, choice, opts):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
            self.hover_cell = None
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE and choice.allow_skip:
                self.complete_relic_choice(None)
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                index = ev.key - pygame.K_1
                if index < len(opts):
                    self.complete_relic_choice(opts[index][1])
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = ev.pos
            if ev.button == 3:
                if choice.allow_skip:
                    self.complete_relic_choice(None)
                return
            if ev.button != 1:
                return
            layout, prompt = self._floating_card_layout(choice, opts)
            sr = self._relic_skip_rect(choice, prompt)
            if sr is not None and sr.collidepoint(ev.pos):
                self.complete_relic_choice(None)
                return
            for rect, label, value, card in reversed(layout):
                if rect.inflate(4, 10).collidepoint(ev.pos):
                    self.complete_relic_choice(value)
                    return

    def _draw_hand_card_choice(self, surf, choice, opts):
        prompt = self._draw_relic_prompt(surf, choice, above_hand=True)
        self.relic_choice_hits = []
        sr = self._relic_skip_rect(choice, prompt)
        if sr is not None:
            self.relic_choice_hits.append((sr, None))
        allowed = {id(card): value for _, value, card in opts}
        hover_uid = self.hv.hit(self.mouse)
        for card in self.b.hand:
            if id(card) not in allowed:
                continue
            sprite = self.hv.sprites.get(card.uid)
            if sprite is None:
                continue
            rect = self.hv.rect_of(sprite)
            if card.uid == hover_uid:
                pygame.draw.rect(surf, (255, 231, 166), rect.inflate(11, 11), 4, border_radius=11)
                pygame.draw.rect(surf, (92, 68, 37), rect.inflate(17, 17), 2, border_radius=13)
            else:
                pygame.draw.rect(surf, (238, 204, 128), rect.inflate(8, 8), 2, border_radius=9)
            self.relic_choice_hits.append((rect, allowed[id(card)]))

    def _draw_floating_card_choice(self, surf, choice, opts):
        layout, prompt = self._floating_card_layout(choice, opts)
        dim(surf, 138)
        self._draw_relic_prompt(surf, choice, above_hand=False)
        self.relic_choice_hits = []
        hot_index = next((i for i, (base, _, _, _) in enumerate(layout)
                          if base.inflate(4, 8).collidepoint(self.mouse)), None)
        order = [i for i in range(len(layout)) if i != hot_index]
        if hot_index is not None:
            order.append(hot_index)
        for i in order:
            base, label, value, card = layout[i]
            hot = i == hot_index
            rect = base.move(0, -5) if hot else base
            if hot:
                grow = max(6, round(base.w * .04))
                rect = base.inflate(grow * 2, round(grow * 2.8)).move(0, -max(6, grow // 2))
            pygame.draw.rect(surf, (7, 6, 5), rect.move(5, 8), border_radius=10)
            if hot:
                pygame.draw.rect(surf, (86, 64, 36), rect.inflate(18, 18), border_radius=16)
                pygame.draw.rect(surf, (248, 214, 144), rect.inflate(10, 10), border_radius=12)
            else:
                pygame.draw.rect(surf, (17, 14, 12), rect.inflate(6, 6), border_radius=11)
                pygame.draw.rect(surf, (104, 86, 61), rect.inflate(2, 2), border_radius=9)
            marks = tuple(m["key"] for m in self.game.journey.slots(card))
            draw_face(surf, rect, card, marks, journey=self.game.journey)
            suffix = self._relic_label_suffix(label, card)
            if suffix:
                chip_w = min(base.w - 8, T.font(12, True).size(suffix)[0] + 18)
                chip = pygame.Rect(base.centerx - max(0, chip_w) // 2, base.y + 4, max(20, chip_w), 21)
                pygame.draw.rect(surf, (38, 29, 20), chip, border_radius=6)
                pygame.draw.rect(surf, (221, 186, 120), chip, 1, border_radius=6)
                T.text(surf, suffix, chip.center, 12, (246, 226, 190), True, center=True)
            if hot:
                x, y = base.centerx, base.y - 14
                pygame.draw.polygon(surf, (248, 214, 144), [(x - 7, y - 7), (x + 7, y - 7), (x, y + 2)])
            self.relic_choice_hits.append((base.inflate(4, 10), value))
        sr = self._relic_skip_rect(choice, prompt)
        if sr is not None:
            self.relic_choice_hits.append((sr, None))

    def handle_relic_choice(self, ev):
        choice = self.relic_choice
        if choice is None:
            return
        opts = self._relic_card_options(choice)
        if opts is not None:
            if self._relic_in_hand([card for _, _, card in opts]):
                self._handle_hand_card_choice(ev, choice, opts)
            else:
                self._handle_floating_card_choice(ev, choice, opts)
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.board_press = ev.pos
            return
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            start, self.board_press = self.board_press, None
            if start is not None and pygame.Vector2(start).distance_to(ev.pos) <= 10:
                body = self.view.pick_unit(ev.pos, lambda u: any(u is value for _, value in self.relic_choice.options))
                if body is not None and not any(rect.collidepoint(ev.pos) for rect, _ in self.relic_choice_hits):
                    self.complete_relic_choice(body)
                    return
                super().handle_relic_choice(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=ev.pos))
            return
        super().handle_relic_choice(ev)

    def draw_relic_choice(self, surf):
        choice = self.relic_choice
        opts = self._relic_card_options(choice)
        if opts is not None:
            if self._relic_in_hand([card for _, _, card in opts]):
                self._draw_hand_card_choice(surf, choice, opts)
            else:
                self._draw_floating_card_choice(surf, choice, opts)
            return
        if all(self.relic_choice_cell(value) is not None or value is None for _, value in choice.options):
            panel = pygame.Rect(self.W-268, 102, 252, 129)
            frame(surf, panel)
            y = lines(surf, choice.prompt, panel.x+12, panel.y+9, panel.w-24, 17, GOLD, True)
            lines(surf, "Щёлкни подсвеченную цель на поле.", panel.x+12, y+1, panel.w-24, 14, PAPER)
            self.relic_choice_hits = []
            if choice.allow_skip:
                rect = pygame.Rect(panel.x+9, panel.bottom-31, panel.w-18, 27)
                self.skin.button(surf, rect, "Пропустить · Esc", rect.collidepoint(self.mouse), size=14)
                self.relic_choice_hits.append((rect, None))
            return
        super().draw_relic_choice(surf)

    def cancel_pointer(self):
        dragged = self.sel[0].uid if self.drag and self.sel else self.hv.drag
        if self.drag:
            self.sel = None
        self.press = self.board_press = self.hv.drag = None
        self.drag = False
        if dragged is not None:
            self.hv.return_card(dragged)

    def aim(self):
        if self.sel and self.target_at(self.mouse) is None:
            if self.pointed_enemy(self.mouse) or not self.field_drop(self.mouse):
                return None, False
        return super().aim()

    def pointer_auto_target(self, pos, card, mode):
        pointed = self.pointed_enemy(pos)
        if pointed is not None:
            self.toast = (self.target_reason(card, mode, pointed), 1.4)
            return None
        if self.field_drop(pos):
            return super().pointer_auto_target(pos, card, mode)
        return None

    def field_drop(self, pos):
        return self.cell_at(pos) is not None and (self.ui_hidden or not self.roster()[0].collidepoint(pos))

    def target_at(self, pos, sel=None):
        selection = sel or self.sel
        if selection and pos[1] < self.hand_area.y:
            card, mode = selection
            if card.d[mode]["target"] == "enemy":
                enemy = self.pointed_enemy(pos)
                if enemy is not None:
                    return enemy if enemy in self.b.targets(card, mode) else None
        return super().target_at(pos, sel)

    def forecast(self):
        if self.job is not None:
            self._aim_cache = None
            return None
        if self.sel:
            card, mode = self.sel
            target = self.target_at(self.mouse)
        else:
            card = next((c for c in self.b.hand if c.uid == self.hv.hover), None)
            if card is None or (card.d["main"]["target"] != "self" and
                                not any(op["op"] == "all_foes" for op in card.d["main"]["do"])):
                self._aim_cache = None
                return None
            mode = "main"
            target = self.b.hero if self.b.hero in self.b.targets(card, mode) else None
        if target is None or card not in self.b.hand:
            self._aim_cache = None
            return None
        key = (self._state_sig, card.uid, mode, target)
        cached = getattr(self, "_aim_cache", None)
        if cached is None or cached[0] != key:
            resources, effects = {}, {}
            result = forecast_play(self.b, card, mode, target, resources=resources, effects=effects)
            self._aim_cache = key, result, resources, effects
        return self._aim_cache[1]

    def active_units(self):
        units = super().active_units()
        if self.sel or self.hv.hover is not None:
            units.update(self.combat.units[i] for i in (getattr(self.view, "_fc", None) or {})
                         if i < len(self.combat.units))
        return units

    def pointed_enemy(self, pos):
        tech = getattr(self.b, "techniques", None)
        if tech:
            for d in tech.dummies:
                x, y = self.view.cam(P.cell_screen(d.cell))
                if abs(pos[0]-x) <= 19 and abs(pos[1]-y+12) <= 23:
                    return d
        pointed = self.view.pick_unit(pos)
        cell = self.cell_at(pos)
        if pointed is None and cell is not None:
            pointed = self.b.c.unit_at(cell)
        return pointed if pointed is not None and pointed.team != self.b.hero.team else None

    def spell_details(self, card):
        if "Вес" in card.tag_ids:
            hand = pyro_hand.Hand.before(self.b, card)
            yield f"Вес {hand.weight} ({hand.top} + {hand.second}, до 12)"
        if "Зенит" in card.tag_ids:
            yield f"Розыгрыш №{self.b.played + 1}"
        if any(o["op"] == "all_foes" for o in card.d["main"]["do"]):
            preview = self.forecast()
            if not self.b.can_afford(card):
                # До оплаты показываем потенциальную силу заклинания на карте.
                values = self.b.damage_preview(card, "main")
                if values:
                    first = values[0]
                    if isinstance(first, tuple):
                        yield f"Всем по {first[0]} урона ×{first[1]}"
                    else:
                        yield f"Всем по {first} урона"
            elif preview:
                losses = [preview.get(self.combat.units.index(u), (0, False, 0))[0] for u in self.b.foes()]
                if losses and min(losses) == max(losses):
                    yield f"Всем по {losses[0]} урона"
                elif losses:
                    yield f"Потеря здоровья от {min(losses)} до {max(losses)}"

    def draw_pyro_counters(self, surf):
        uid = self.sel[0].uid if self.sel else self.hv.hover
        card = next((c for c in self.b.hand if c.uid == uid), None)
        rows = []
        if self.b.alloy.progress:
            rows = ["Сплав", *self.b.alloy.counters().split(" · ")]
        if card and card.cid.startswith("gp_") and (not self.sel or self.sel[1] == "main"):
            rows.extend(self.spell_details(card))
        if not rows:
            return
        sk = self.skin
        width = max(sk.size(line, 14)[0] for line in rows) + 32
        height = 12 + len(rows) * 17
        r = pygame.Rect(14, self.H - 302 - height, width, height)
        sk.panel(surf, r, 228)
        for i, line in enumerate(rows):
            sk.text(surf, line, (r.x + 14, r.y + 5 + i * 17), 14, GOLD if not i else PAPER, title=not i)

    def draw_hunt(self, surf, tech):
        kit = self.b.hunter_kit
        if kit.pair and all(u.alive for u in kit.pair):
            points = [self.view.cam(self.view.feet_pos(u)) for u in kit.pair]
            pygame.draw.lines(surf, (33, 48, 28), False, points, 5)
            pygame.draw.lines(surf, (187, 241, 97), False, points, 2)
        for cell in kit.clouds.keys() | kit.trail:
            x, y = map(round, self.view.cam(P.cell_screen(cell)))
            color = (182, 232, 90) if cell in kit.clouds else (81, 192, 106)
            pygame.draw.ellipse(surf, (30, 48, 30), (x-20, y-8, 40, 16), 4)
            pygame.draw.ellipse(surf, color, (x-20, y-8, 40, 16), 2)
            for i in range(kit.clouds.get(cell, 0)):
                pygame.draw.circle(surf, color, (x-6+i*6, y-2-i%2*4), 2)
        linked = [u for u in tech.links if u.alive]
        if len(linked) > 1:
            points = [self.view.cam(self.view.feet_pos(u)) for u in linked]
            pygame.draw.lines(surf, (47, 31, 48), False, points, 4)
            pygame.draw.lines(surf, (219, 148, 237), False, points, 2)
            for x, y in points:
                pygame.draw.ellipse(surf, (219, 148, 237), (x-21, y-7, 42, 14), 2)
        if tech.last_shot in self.b.foes():
            x, y = self.view.cam(self.view.feet_pos(tech.last_shot))
            pygame.draw.polygon(surf, GOLD, [(x-6,y+9),(x+6,y+9),(x,y+15)])
        for d in tech.dummies:
            x, y = map(round, self.view.cam(P.cell_screen(d.cell)))
            for dx in (-9, 9):
                pygame.draw.line(surf, (66, 35, 18), (x, y-12), (x+dx, y+5), 5)
                pygame.draw.line(surf, (206, 145, 71), (x, y-12), (x+dx, y+5), 2)
            for radius, color in ((16,(47,25,16)), (14,(235,185,101)), (11,(155,42,37)),
                                  (8,(247,221,158)), (5,(182,42,34)), (2,(255,234,170))):
                pygame.draw.circle(surf, color, (x, y-13), radius)

    def draw_outcome(self, surf):
        self.forecast()
        if not self._aim_cache:
            return
        effects = self._aim_cache[3]
        if getattr(self.b, "opposition", None):
            enemy_view.forecast(self, surf, self.b.opposition, effects)
        group = effects.get("group")
        route = group or effects.get("route", ())
        if len(route) < 2:
            return
        points = [self.view.cam(self.view.feet_pos(self.b.c.units[i])) for i in route]
        color = (226, 156, 250) if group else GOLD
        pygame.draw.lines(surf, (33, 25, 45), False, points, 5)
        pygame.draw.lines(surf, color, False, points, 2)
        for x, y in points:
            pygame.draw.ellipse(surf, color, (x-20, y-7, 40, 14), 2)
        t = self.hv.t * 2 % (len(points)-1)
        p = pygame.Vector2(points[int(t)]).lerp(points[int(t)+1], t % 1)
        pygame.draw.circle(surf, color, p, 6)
        pygame.draw.circle(surf, (255, 255, 219), p, 3)

    def draw_ui_dynamic(self, surf):
        if not self.ui_hidden and getattr(self.b, "opposition", None):
            enemy_view.draw(self, surf, self.b.opposition)
        if not self.ui_hidden and getattr(self.b, "company", None):
            for p in self.b.company.walls:
                x, y = map(round, self.view.cam(P.cell_screen(p)))
                for dx in (-16, -8, 0, 8, 16):
                    points = [(x+dx-4,y), (x+dx-4,y-15), (x+dx,y-24), (x+dx+4,y-15), (x+dx+4,y)]
                    pygame.draw.polygon(surf, (158, 95, 49), points)
                    pygame.draw.polygon(surf, (51, 29, 23), points, 2)
                pygame.draw.line(surf, GOLD, (x-20,y-8), (x+20,y-8), 3)
        if not self.ui_hidden and getattr(self.b, "field_tiles", None):
            selected = self.sel or next(((c, "main") for c in self.b.hand if c.uid == self.hv.hover), None)
            burst = selected[0].d[selected[1]].get("burst") if selected else None
            for cell, (kind, amount) in self.b.field_tiles.items():
                x, y = map(round, self.view.cam(P.cell_screen(cell)))
                color = arsenal.TILES[kind][2]
                if kind == "flag" and self.b.company:
                    color = {"3": (239, 97, 66), "acc_breath": (131, 224, 127),
                             "temper": (154, 207, 255)}.get(self.b.company.banners.get(cell), color)
                ink = (39, 24, 30)
                if burst == kind and not self.busy:
                    for unit in [self.b.hero, *self.b.foes()]:
                        if cheb(unit.cell, cell) <= 1:
                            tx, ty = map(round, self.view.cam(self.view.feet_pos(unit)))
                            pygame.draw.line(surf, ink, (x, y), (tx, ty), 4)
                            pygame.draw.line(surf, color, (x, y), (tx, ty), 2)
                            pygame.draw.ellipse(surf, color, (tx-23, ty-9, 46, 18), 2)
                pygame.draw.ellipse(surf, ink, (x-19, y-7, 38, 15))
                pygame.draw.ellipse(surf, color, (x-19, y-7, 38, 15), 2)
                if kind == "flag":
                    pygame.draw.line(surf, color, (x-5,y), (x-5,y-27), 3)
                    pygame.draw.polygon(surf, color, [(x-4,y-26),(x+13,y-22),(x-4,y-14)])
                elif kind == "lure":
                    for dx in (-9, 0, 9):
                        pygame.draw.lines(surf, color, False, [(x+dx-4,y-15),(x+dx,y-9),(x+dx+4,y-15)], 3)
                else:
                    for i in range(amount):
                        dx = (2*i-amount+1)*3
                        pygame.draw.line(surf, color, (x+dx,y), (x+dx,y-17+abs(dx)), 4)
        tech = getattr(self.b, "techniques", None)
        if tech and self.b.journey.hero == "hunter" and not self.ui_hidden:
            self.draw_hunt(surf, tech)
        if self.game.volume_enabled:
            self.volume_fx.draw(surf, self.arrows)
        else:
            for shot in self.arrows:
                impact.draw_arrow(surf, self.view, shot)
            for contact in self.contacts:
                impact.draw_contact(surf, self.view, contact)
        super().draw_ui_dynamic(surf)
        if ((tech or self.b.journey.hero in ("elf", "pyro"))
                and not (self.busy or self.inspect or self.help_open or self.ui_hidden or self.relic_choice)
                and (self.target_at(self.mouse) is not None if self.sel else self.hv.hover is not None)):
            self.draw_outcome(surf)
        if self.b.mech == "heat" and not (self.ui_hidden or self.help_open or self.inspect):
            self.draw_pyro_counters(surf)
        if isinstance(self.b,VoyageBattle) and self.sel and self.sel[1]=="main" and not (self.busy or self.inspect or self.help_open):
            card=self.sel[0]
            keys=self.b.keys(card)
            if keys & {"close","exact","far","wall"}:
                for foe in self.b.foes():
                    d=cheb(self.b.hero.cell,foe.cell)
                    if (("close" in keys and d==1) or ("exact" in keys and d==3) or
                        ("far" in keys and d>3) or ("wall" in keys and self.b.met({"k":"wall"},foe))):
                        if foe in self.b.targets(card,"main"):
                            x,y=self.view.cam(self.view.feet_pos(foe))
                            pygame.draw.ellipse(surf,GOLD,(round(x)-32,round(y)-11,64,22),3)
        if (not self.sel or self.busy or self.inspect or self.help_open or self.relic_choice
                or self.mouse[1] >= self.hand_area.y or self.target_at(self.mouse) is not None):
            return
        card, mode = self.sel
        foe = self.pointed_enemy(self.mouse)
        if foe is not None:
            text = self.target_reason(card, mode, foe)
            color = (245, 163, 138)
        else:
            foe = self.b.auto_target(card, mode) if self.field_drop(self.mouse) else None
            if foe is None:
                return
            text = f"Автоцель · {foe.name}" if hasattr(foe, "name") else "Автоцель · область"
            color = GOLD
        x, y = self.view.cam(self.view.feet_pos(foe) if hasattr(foe, "cell") else P.cell_screen(foe))
        pygame.draw.ellipse(surf, color, (round(x)-22, round(y)-8, 44, 16), 2)
        T.text(surf, text, (round(x), max(94, round(y)-65)), 15, color, True, center=True)

    def target_reason(self, card, mode, foe):
        reach = card.d[mode].get("range")
        if reach is not None and cheb(self.b.hero.cell, foe.cell) > reach:
            return f"Цель дальше {reach} клеток"
        if not self.b.los(self.b.hero.cell, foe.cell):
            return "Линию огня закрывает препятствие"
        return "«Рваный шов» выбирает ближайшего врага" if card.cid == "g_seam" else "Эта цель недоступна"

    def unplayable_reason(self, card, mode):
        if mode == "main":
            if not self.b.can_afford(card):
                cost = 1 if card.d.get("x_cost") else self.b.effective_cost(card)
                if isinstance(self.b,VoyageBattle) and "pay" in self.b.keys(card):
                    return f"Нужно больше {card.cost*2} здоровья"
                resource = "жара" if card.uses_heat else "энергии"
                return f"Нужно {resource} {cost} · доступно {self.b.available_card_resource(card)}"
            if card.cid in ("g_harvest", "g_transplant") and not self.b.garden.growing():
                return "Нужно растущее растение. Сначала посади семя"
            if card.cid == "g_knot" and self.b.can_afford(card):
                return "В руке нужна другая карта со Связью"
        return super().unplayable_reason(card, mode)

    def draw_intents(self, surf):
        self._intent_hover = None
        box, foes = self.roster()
        if not foes or self.ui_hidden:
            return
        T.frame(surf, box, 242, accent=(119,131,102), fill=(18,32,31))
        title = "Намерения"
        if len(foes) < len(self.b.foes()):
            title += f"  {self.roster_offset+1}–{self.roster_offset+len(foes)} / {len(self.b.foes())} ↕"
        T.text(surf,title,(box.x+10,box.y+6),16,GOLD,True)
        hot = self.view.pick_unit(self.mouse) if self.mouse[1]<self.hand_area.y else None
        for i,u in enumerate(foes):
            row = pygame.Rect(box.x+6,box.y+31+i*48,box.w-12,46)
            over = row.collidepoint(self.mouse)
            if over:
                self._intent_hover = u
            if u is hot or over:
                pygame.draw.rect(surf,(45,65,57),row,border_radius=3)
            n = self.number(u)
            T.text(surf, str(n), (row.x+8,row.y+2), 15,GOLD,True)
            name_size = 16
            while name_size > 12 and T.font(name_size,True).size(u.name)[0] > row.w-34:
                name_size -= 1
            T.text(surf,u.name,(row.x+28,row.y+2),name_size,PAPER,True)
            intent = u.intent or {}
            v = self.intent_value(u,intent)
            if getattr(self.b, "opposition", None) and intent.get("kind") == "charge":
                v = self.b.intent_damage(u) or "—"
            text = intent.get("name","Ожидает") + (f"  {v}" if v is not None else "")
            hp = f"{u.hp}/{u.max_hp}"
            hp_x = row.right - T.font(14,True).size(hp)[0] - 4
            size = 14
            while size > 11 and T.font(size).size(text)[0] > hp_x-row.x-34:
                size -= 1
            T.text(surf,text,(row.x+28,row.y+24),size,INTENT_COL.get(intent.get("kind"),DIM))
            T.text(surf,hp,(hp_x,row.y+24),14,GREEN,True)
            if over:
                x,y = self.view.cam(self.view.feet_pos(u))
                pygame.draw.ellipse(surf,GOLD,(round(x)-20,round(y)-7,40,14),2)
        if self.b.env_now:
            T.text(surf,self.b.env_now["name"], (box.x+8,box.bottom+2),15,GOLD)
        foe = self.roster_enemy() or (hot if hot in foes else None)
        if foe is not None and not (self.busy or self.sel or self.inspect or self.help_open):
            y = box.bottom + (27 if self.b.env_now else 5)
            rows = self.enemy_tip_rows(foe)
            content = [(line, col, bold) for value, col, bold in rows
                       for line in T.wrap(value, 14 if bold else 13, box.w-20, bold)]
            available = max(0, (self.hand_area.y-y-16)//16)
            if available:
                body = pygame.Rect(box.x, y, box.w, 12+16*min(len(content), available))
                frame(surf, body)
                for i, (line, col, bold) in enumerate(content[:available]):
                    T.text(surf, line, (body.x+10, y+5+i*16), 14 if bold else 13, col, bold)

    def enemy_tip(self, surf, u):
        # Подробности открываются под списком намерений, за границей поля.
        pass

    def draw_unit_hud(self, surf, u, fc=None):
        if not self.is_active_unit(u):
            if not self.ui_hidden and not u.obj and u.team != self.b.hero.team:
                states = self.state_badges(u)[:5]
                if states:
                    x, y = self.view.cam(self.view.feet_pos(u))
                    x -= (len(states)-1)*10
                    for icon, color, value, _ in states:
                        self.skin.badge(surf, (x, y-self.view.unit_h(u)-16), 8, icon, color, value)
                        x += 20
            return
        super().draw_unit_hud(surf, u, fc)
        if not u.obj:
            x,y = self.view.cam(self.view.feet_pos(u))
            enemy = u.team != self.b.hero.team
            prefix = f"{self.number(u)} · " if enemy else ""
            label = prefix + f"{u.hp}/{u.max_hp}"
            width = T.font(13,True).size(label)[0]+8
            rect = pygame.Rect(0,0,width,16)
            has_status = any(state[3] != "Защита" for state in self.state_badges(u))
            rect.midbottom = (round(x), round(y-self.view.unit_h(u)-(27 if has_status else 7)))
            pygame.draw.rect(surf,(25,31,32),rect,border_radius=3)
            T.text(surf,label,rect.center,13,PAPER if enemy else GREEN,True,center=True)


class GroveGame:
    def __init__(self, journey, gd, camp_theme=None):
        from .notes import CardNotes
        self.volume_enabled = False
        self.camp_theme = camp_theme
        self.journey, self.gd = journey, gd
        self.profiles = {journey.hero: journey}
        self.base_path = journey.path
        self.sync_ground = False
        self.scene = None
        self.card_notes = CardNotes()
        self._in_lab = False
        self._lab_back = None
        self._lab_real = None
        self._lab_setup = None
        self._lab_browser = None
        self._trial_real = None
        self._trial_chip_id = None
        self._trial_boss_id = None
        self._trials_back = None
        self.home()

    @property
    def run(self):
        return self.journey.run

    def page(self, title, lead, options, back=None):
        self.scene = Page(self, title, lead, options, back)

    def heroes(self):
        for hero in NAMES:
            if hero not in self.profiles:
                path = self.base_path
                if path and hero != "elf":
                    path = path.with_name(f"{path.stem}_{hero}{path.suffix}")
                self.profiles[hero] = Journey(path, self.journey.seed_override, hero)
        self.scene = Gallery(self)

    def choose_hero(self, hero):
        self.journey = self.profiles[hero]
        self.home()

    def card(self, cid):
        card = M.Card(cid, self.journey.data["cards"]["cards"])
        card.heat_payment = self.journey.hero == "pyro"
        return card

    def journal(self, close):
        opts = []
        if self.run:
            j = self.journey
            battle = getattr(self.scene, "b", None)
            for c in sorted(self.run.deck,key=lambda c:not j.slots(c)):
                marks = j.slots(c)
                desc = []
                for m in marks:
                    seal = SEALS[m["key"]]
                    desc.append(f"{seal.name}. {seal.text}")
                    if m["partner"]:
                        p = next((p for p in self.run.deck if p.uid==m["partner"]),None)
                        if p:
                            location = ""
                            if battle:
                                location = next((s for pile,s in ((battle.hand," · рука"),(battle.draw_pile," · добор"),
                                    (battle.discard," · сброс"),(battle.used," · сыграна"),(battle.exhaust," · изгнана"))
                                    if p in pile),"")
                            desc.append(f"Партнёр — {j.card_label(p)}{location}.")
                desc.extend(f"Связана с «{j.card_label(p)}»." for p in j.linked_to(c))
                opts.append(Option(j.card_label(c),"\n".join(desc) or M.plain(full_card_text(c)),close,c,
                                   self.seal_label(c) or "Колода",button="Вернуться",icon=marks[0]["key"] if marks else ""))
            opts.extend(Option(r["name"],r["about"],close,label="Реликвия",button="Вернуться") for r in self.run.relics)
        opts.append(Option("Управление", "ЛКМ — разыграть карту. ПКМ — повернуть. Space — конец хода. "
                           "Shift — рассмотреть карту и её печати. Победы и награды сохраняются сразу.",
                           close,label="Справка",button="Вернуться"))
        if self.run:
            return DeckJournal(self, opts, close)
        return Page(self,"Дневник вылазки","Управление вылазкой",opts,close)

    def seal_label(self, card):
        labels = []
        for mark in self.journey.slots(card):
            name = SEALS[mark["key"]].name
            if mark.get("partner"):
                partner = self.journey.card_by_uid(mark["partner"])
                if partner:
                    name += " → " + self.journey.card_label(partner)
            labels.append(name)
        return " + ".join(labels)

    def card_lab_browser(self):
        from .lab import LabCardBrowser
        if self._lab_browser is None:
            hero = self.journey.hero if self.journey.hero in NAMES else "elf"
            self._lab_browser = LabCardBrowser(self, hero)
        return self._lab_browser

    def card_lab(self, hero=None):
        """Открыть Полигон карт, запомнив текущую сцену и настоящий забег."""
        from .lab import LabCardBrowser, LabScreen
        hero = hero if hero in NAMES else (self.journey.hero if self.journey.hero in NAMES else "elf")
        if not getattr(self, "_in_lab", False):
            self._lab_back = self.scene
            self._lab_real = self.journey
            self._in_lab = True
        if self._lab_browser is None or self._lab_browser.hero != hero:
            self._lab_browser = LabCardBrowser(self, hero)
        self.card_notes.load()
        self._lab_setup = LabScreen(self, hero)
        self.scene = self._lab_setup

    def leave_lab(self):
        """Выйти из Полигона в сцену, откуда его открыли; забег не тронут."""
        if self._lab_real is not None:
            self.journey = self._lab_real
        back = self._lab_back
        self._lab_back = None
        self._in_lab = False
        self._lab_setup = None
        if back is not None:
            self.scene = back
        else:
            self.home()

    def start_lab_battle(self, setup):
        from .lab import LabFight, LabJourney
        from .voyage_battle import VoyageBattle
        if self._lab_real is None:
            self._lab_real = self.journey
            self._lab_back = self.scene
        self._in_lab = True
        self._lab_setup = setup
        self._lab_browser = setup.browser
        lab = LabJourney(setup.hero, setup.deck, setup.enemies, seed=getattr(setup, "seed", 1))
        self.journey = lab
        self.scene = LabFight(self, VoyageBattle(self.gd, lab))

    def leave_lab_battle(self):
        if self._lab_real is not None:
            self.journey = self._lab_real
        if self._lab_setup is not None:
            self._lab_setup.note_editor = None
            self.scene = self._lab_setup
        else:
            self.leave_lab()

    def finish_lab_battle(self, battle):
        if hasattr(battle, "finish_into_run"):
            battle.finish_into_run()
        if self._lab_real is not None:
            self.journey = self._lab_real
        if self._lab_setup is not None:
            self._lab_setup.say("Бой окончен — можно изменить колоду и запустить снова")
            self._lab_setup.note_editor = None
            self.scene = self._lab_setup
        else:
            self.leave_lab()

    def home(self):
        j = self.journey
        if j.phase in ("won", "lost"):
            self.result()
            return
        if j.phase == "new":
            self.expeditions()
        else:
            detail = "Привал · продолжить с сохранённой колодой" if j.phase == "reward" else (
                f"Бой {j.stage+1}/{len(j.sortie.route)} · {j.sortie.route[j.stage][1]}. Бой начнётся заново.")
            if j.phase in ("draft","between"):
                detail = "Продолжить сборы. Блистеры и выбранные карты сохранены."
            mode = "Большая вылазка" if j.level == 4 else f"Школа {j.level}"
            op = Option(j.sortie.name, detail,
                        self.resume, label=mode, art=self.route_art(j.sortie), button="Продолжить")
            routes = Option("Выбрать другую вылазку", "Можно посмотреть доступные вылазки. Новая попытка начнётся после выбора старта.",
                            self.expeditions, label="Карта вылазок", button="Карта вылазок")
            trials = Option("Стражи · Испытания", "Сохранённые чипы сборок и бессмертные стражи-проверки.",
                            partial(self.open_trials, self.home), label="Испытания", button="К стражам")
            lab = Option("Полигон карт", "Любые карты героя и нейтралы в тестовом бою; заметки по картам сохраняются.",
                         self.card_lab, label="Полигон", button="Проверить карты")
            self.page("Возвращение в рощу", NAMES[j.hero]+" · Твоя вылазка сохранена.",
                      [op, routes, trials, lab, Option("Сменить героя", "У каждого героя свой путь.", self.heroes)],
                      self.heroes)

    @staticmethod
    def route_art(sortie):
        return "act_0" if sortie.chapter == "swamp" else sortie.chapter+"_act_0"

    def expeditions(self):
        j = self.journey
        opts = []
        for level,s in enumerate(j.trails,1):
            locked = not j.level_available(level)
            state = "Пройдена" if level in j.cleared else "Закрыта" if locked else "Доступна"
            action = None if locked else self.draft if level == 4 else partial(self.start,level)
            info = s.lesson
            if level == 4:
                info = (f"Знак героя и три случайных блистера. Собери 10 карт. Все {len(LANDS)} земель "
                        f"в случайном порядке; каждые 5 боёв — страж. Победи пять стражей и реши, идти ли дальше. "
                        f"Рекорд вех · {j.record}.")
            if level < 4:
                cid, key = j.start_marks[level-1]
                info += f" Стартовая печать — «{SEALS[key].name}» на карте «{self.card(cid).name}»."
            if level == 4:
                kinds = ("battle", "battle", "elite", "battle", "boss")
                labels = {"battle": "Случайная встреча", "elite": "Случайная элита", "boss": "Случайный страж"}
                route = tuple((k, labels[k]) for _ in range(len(LANDS)) for k in kinds)
            else:
                route = s.route
            collection = ()
            if level < 4 and not locked:
                first = s.starter.index(cid)
                collection = tuple((self.card(item), (key,) if n == first else ())
                                   for n, item in enumerate(s.starter))
                info = f"Сначала · {route[0][1]}. " + info
            if locked:
                info = f"Победи стража вылазки «{j.trails[level-2].name}», чтобы открыть эту землю."
            opts.append(Option(f"{s.name} · {len(s.route)} боёв",info,action,label=f"{s.theme} · {state}",art=self.route_art(s),
                               button="Закрыто" if locked else "Начать поход" if level == 4 else "Начать вылазку",
                               route=route, collection=collection))
        active = j.phase in ("battle", "reward", "draft", "between")
        lead = ("Начало новой вылазки заменит текущую попытку. Пройденные вехи сохранятся." if active else
                "«Большая вылазка» открыта сразу: пять земель в случайном порядке, стражи и бесконечные круги. Учебные вылазки — по желанию.")
        self.scene = Selection(self, "Карта вылазок · "+NAMES[j.hero], lead, opts, self.home if active else self.heroes)
        self.scene.select(j.unlocked-1)

    def draft(self):
        self.journey.start(4,draft=True)
        self.resume()

    def table(self,tab="packs"):
        self.scene=Table(self,tab)

    def choose_school(self, at_camp=False, starter=None):
        j = self.journey
        opts = []
        collection = () if at_camp else tuple((self.card(cid), ()) for cid in (starter or j.trails[-1].starter))
        hints = ("Выращивай растения и собирай фей для сильных чар.",
                 "Соедини карты Связью. Тишина сыграет сброшенную карту бесплатно.",
                 "Собирай детали в руке, чтобы создать оружие.")
        for i, school in enumerate(j.schools, 1):
            action = partial(self.open_packet, i) if at_camp else partial(self.start, 4, i, starter)
            detail = hints[i-1] if j.hero == "elf" else school.lesson
            if not at_camp and starter is None:
                detail += " В первом блистере будет «" + self.card(j.anchors[i-1]).name + "»."
            opts.append(Option(school.theme, detail, action, label=school.name,
                               button="Вскрыть блистер" if at_camp else "Начать вылазку", collection=collection))
        lead = ("Выбери один блистер и возьми одну из четырёх карт. На следующем привале можно сменить школу."
                if at_camp else "Школа задаёт первый блистер после победы. Можно собрать все 10 карт вручную.")
        if not at_camp and self.journey.phase in ("battle", "reward"):
            lead += " Старт заменит текущий забег."
        self.scene = Selection(self, "Блистеры" if at_camp else "Стартовая школа", lead, opts,
                               self.camp if at_camp else self.expeditions, packets=True)
        if at_camp:
            self.scene.select(self.journey.school-1)
        else:
            self.scene.edit_deck = lambda index: self.workshop(index, starter)

    def workshop(self, index, starter):
        self.scene = Workshop(self, index, starter)

    def open_packet(self, school):
        self.journey.open_packet(school)
        self.rewards()

    def start(self, level=1, school=None, starter=None):
        self.journey.start(level, school or 1, starter, draft=level==4 and school is None)
        self.resume()

    def resume(self):
        if self.journey.phase in ("draft","between"):
            self.table()
        elif self.journey.phase == "reward":
            self.camp()
        else:
            self.battle()

    def camp(self):
        if (self.camp_theme or self.journey.voyage) and not self.journey.legacy:
            self.journey.open_camp()
            if self.journey.voyage and (self.journey.voyage["pending"] or self.journey.voyage["choices"]):
                self.table("deck")
            else:
                self.scene = Camp(self)
        else:
            self.rewards()

    def battle(self):
        j = self.journey
        if not getattr(j, "trial_id", None) and j.phase == "battle":
            if j.capture_boss_chip() is not None:
                j.save()
        battle_type = VoyageBattle if j.voyage else GroveBattle
        self.scene = GroveFightScreen(self, battle_type(self.gd, j))
        if self.scene.b.run_relics.owned:
            self.scene.run_job(self.scene.b.run_relics.opening())

    def battle_over(self, battle):
        if getattr(self.journey, "lab", False):
            self.finish_lab_battle(battle)
            return
        if getattr(self.journey, "trial_id", None):
            self.finish_trial(battle)
            return
        won = battle.result == "victory"
        self.journey.complete_battle(battle)
        if won:
            summary = battle_summary(battle, self.journey)
            self.scene = VictoryScreen(self, summary, self._after_victory)
        elif self.journey.phase == "reward":
            self.camp()
        else:
            self.result()

    def _after_victory(self):
        if self.journey.phase == "reward":
            self.camp()
        else:
            self.result()

    def open_trials(self, back=None):
        if back is not None:
            self._trials_back = back
        elif not callable(getattr(self, "_trials_back", None)):
            self._trials_back = self.home
        self.trials()

    def _leave_trials(self):
        back = getattr(self, "_trials_back", None)
        if callable(back):
            back()
        else:
            self.home()

    def trials(self):
        j = self.journey
        if not getattr(j, "trials_unlocked", False):
            self.page("Стражи · Испытания",
                      "Испытания откроются после первой встречи с боссом: перед боем автоматически сохранится чип сборки.",
                      [Option("Понятно", "Вернуться к вылазке.", self._leave_trials, button="Назад")],
                      self._leave_trials)
            return
        opts = []
        for bid in TRIAL_ORDER:
            meta = TRIAL_BOSSES[bid]
            rec = (j.trial_records or {}).get(bid)
            medal = trial_medal_text(bid, rec)
            record = trial_record_text(bid, rec)
            if medal:
                record += f" · Медаль: {medal}"
            text = meta["about"] + "\n\n" + record
            opts.append(Option(meta["title"], text, partial(self.trial_chips, bid),
                               label=meta["tag"], button="Выбрать чип"))
        self.page("Стражи · Испытания",
                  "Чипы сборок сохраняются перед каждым боссом. Выбери чип и стража: бой идёт только колодой, HP — на максимуме, награды в забег не идут.",
                  opts, self._leave_trials)

    def trial_chips(self, boss_id):
        j = self.journey
        meta = TRIAL_BOSSES[boss_id]
        chips = list(j.chips or [])
        if not chips:
            self.page(f"Стражи · {meta['title']}",
                      "Пока нет сохранённых чипов. Дойди до босса — игра сама сохранит сборку перед боем.",
                      [Option("К стражам", "Выбрать другого стража.", self.trials, button="Назад")],
                      self.trials)
            return
        opts = []
        defs = j.data["cards"]["cards"]
        gods = j.data["gods"]["gods"]
        for chip in chips:
            marks = sum(len(v) for v in (chip.get("marks") or {}).values())
            hero = NAMES.get(chip.get("hero"), chip.get("hero", ""))
            parts = [f"Карт: {len(chip.get('deck', ()))} · Печатей: {marks} · {hero}"]
            if chip.get("voyage") and chip["voyage"].get("active"):
                parts.append("Знаки героя: " + ", ".join(chip["voyage"]["active"]))
            parts.append("В испытании: HP на максимуме, без реликвий и предметов.")
            opts.append(Option(chip.get("label", "Чип сборки"), "\n".join(parts),
                               partial(self.start_trial, chip.get("id"), boss_id),
                               label=meta["title"], button="В испытание",
                               collection=chip_cards(chip, defs, gods)))
        rec = (j.trial_records or {}).get(boss_id)
        medal = trial_medal_text(boss_id, rec)
        record = trial_record_text(boss_id, rec)
        if medal:
            record += f" · Медаль: {medal}"
        self.page(f"Стражи · {meta['title']}",
                  meta["about"] + f"\n\nЛучший результат: {record}",
                  opts, self.trials)

    def start_trial(self, chip_id, boss_id):
        real = self._trial_real or self.journey
        chip = next((c for c in (real.chips or []) if c.get("id") == chip_id), None)
        if chip is None or boss_id not in TRIAL_BOSSES:
            self.journey = real
            self.trials()
            return
        trial = TrialJourney(real, chip, boss_id)
        self._trial_real = real
        self._trial_chip_id = chip_id
        self._trial_boss_id = boss_id
        self.journey = trial
        self.battle()

    def finish_trial(self, battle):
        trial = self.journey
        real = self._trial_real or trial
        boss_id = getattr(trial, "trial_id", None) or self._trial_boss_id
        chip_id = getattr(trial, "trial_chip_id", None) or self._trial_chip_id
        result = evaluate_trial(boss_id, battle)
        self.journey = real
        self._trial_real = None
        real.trial_records = dict(getattr(real, "trial_records", {}) or {})
        rec, fresh_best = update_trial_record(real.trial_records, boss_id, result)
        real.trials_unlocked = True
        real.save()
        self.trial_result(boss_id, chip_id, result, rec, fresh_best)

    def trial_result(self, boss_id, chip_id, result, rec, fresh_best):
        meta = TRIAL_BOSSES[boss_id]
        completed = result.get("completed", result["victory"])
        metric = meta.get("metric", "damage")
        parts = []
        if metric == "turns":
            parts.append(f"Пережито ходов: {result['turns']}")
            parts.append(f"Урон: {result['damage']}")
        elif metric == "score":
            parts.append(f"Счёт: {result['score']}")
            parts.append(f"Урон: {result['damage']} · Цели: {result['objectives']}")
            parts.append(f"Ходов: {result['turns']}")
        else:
            parts.append(f"Урон: {result['damage']}")
            parts.append(f"Ходов: {result['turns']}")
        if fresh_best:
            parts.append("Новый рекорд!")
        medal = trial_medal_text(boss_id, rec)
        parts.append(("Медаль: " + medal + " · " if medal else "") + trial_record_text(boss_id, rec))
        if meta.get("survival"):
            title = f"Испытание завершено · {meta['title']}"
        else:
            title = ("Испытание пройдено" if completed else "Испытание провалено") + f" · {meta['title']}"
        opts = [
            Option("Повторить", "Тот же чип, тот же страж.",
                   partial(self.start_trial, chip_id, boss_id), button="Ещё раз"),
            Option("К стражам", "Выбрать другой чип или другого стража.", self.trials, button="К стражам"),
            Option("Вернуться", "Вернуться к вылазке.", self._leave_trials, button="Назад"),
        ]
        self.page(title, " · ".join(parts), opts, self.trials)

    def result(self):
        won = self.journey.phase == "won"
        j = self.journey
        detail = f"{j.sortie.name} · Побед {j.run.fight}/{len(j.sortie.route)} · Карт в колоде {len(j.run.deck)} · Печатей {sum(map(len,j.marks.values()))}"
        if j.level == 4:
            detail = f"{NAMES[j.hero]} · Круг {j.cycle+1} · Стражей {j.run.fight//5} · Побед {j.run.fight} · Рекорд {j.record}"
        scene = self.journal(self.expeditions)
        scene.title = "Страж повержен" if won else "Роща погасла"
        scene.lead = detail
        scene.close_text = "Карта вылазок"
        scene.restart = self.draft if j.level == 4 else partial(self.start,j.level,j.school)
        history = scene.options[scene.extras[-1][1]]
        history.title = "История усилений"
        scene.history_option = scene.extras[-1][1]
        scene.history = j.history
        scene.select(scene.history_option)
        if j.build_counts:
            cid, count = max(j.build_counts.items(), key=lambda item: item[1])
            scene.summary = f"{self.card(cid).name} · сборок за вылазку {count}"
        if not won:
            scene.lead += f" · Последний бой — {j.sortie.route[j.stage][1]}"
        if won and j.first_clear and j.level < 3:
            s = j.trails[j.level]
            scene.opening = f"Доступна «{s.name}»"
            scene.opening_action = partial(self.start, j.level+1)
        if won and j.level == 3:
            scene.opening = "Все три школы пройдены · Большая вылазка открыта"
            scene.opening_label = "Начать поход"
            scene.opening_action = self.draft
        if won and j.level == 4 and not j.legacy:
            scene.title = "Круг пройден"
            scene.opening = "Колода сохранится. Враги станут сильнее."
            scene.opening_label = f"Продолжить · круг {j.cycle+2}"
            scene.opening_action = self.next_cycle
        self.scene = scene

    def next_cycle(self):
        self.journey.continue_cycle()
        self.resume()

    def camp_activity(self, step):
        if self.journey.voyage:
            self.table({"cards": "loot", "seals": "deck"}.get(step, step))
            return
        if step in self.journey.camp_pending:
            self.journey.reward_step = step
            self.rewards()

    def leave_camp(self, branch=None):
        branches = self.journey.branch_options()
        if branches and branch is None:
            options = [Option(name, FREE_HINTS.get(name, ""), partial(self.leave_camp, name),
                              label="Элитная встреча", button="Пойти этой тропой") for name in branches]
            self.page("Развилка", "Выбери элитную встречу и трофеи для своей колоды.", options, self.camp)
            return
        self.journey.leave_camp(branch)
        self.battle()

    def rewards(self):
        j = self.journey
        if j.voyage:
            self.table()
            return
        if not j.legacy:
            j.open_camp()
            if j.packets and not j.packet_open and j.reward_step == "cards" and "cards" in j.camp_pending:
                self.choose_school(at_camp=True)
                return
            if not j.camp_pending:
                self.scene = RewardTable(self, (), ())
                return
        opts = []
        double = j.legacy and j.stage == 2
        offers = j.offers()
        for key in offers:
            if key == "skip":
                opts.append(Option("Пропустить", "Сохрани текущий состав колоды и печати.", partial(self.take,key), button="Пропустить"))
            elif j.is_seal_offer(key):
                s = SEALS[key]
                hosts = tuple(j.hosts(key, double=double))
                action = partial(self.choose_partner, key) if key in PARTNER_SEALS else partial(self.take, key)
                opts.append(Option(s.name, s.text, action, hosts[0],
                                   "Печать · "+M.tag_label(s.tag),button="Связать карту" if key in PARTNER_SEALS else "Наложить печать",
                                   icon=key,hosts=hosts))
            elif key == "relic":
                r = j.relic()
                opts.append(Option(r["name"], r["about"], partial(self.take, key), label="Реликвия забега"))
            else:
                card = self.card("e_moon_wolf" if key == "wolf" else key)
                stamp = dict(LATE_CARDS).get(key) if j.legacy else None
                desc = SEALS[stamp].name + ". " + SEALS[stamp].text if stamp else M.plain(full_card_text(card))
                action = partial(self.offer_exchange, key) if stamp or not j.legacy else partial(self.take, key)
                opts.append(Option(card.name, desc, action, card, "Карта с печатью" if stamp else "Новая карта",
                                   (stamp,) if stamp else (),button="Получить карту",icon=stamp or ""))
        if not j.legacy:
            self.scene = RewardTable(self, offers[:-1], opts[:-1])
        else:
            self.page("Усиление за победу", f"Впереди — {j.sortie.route[j.stage+1][1]}.", opts)

    def choose_partner(self, key, host):
        j = self.journey
        text = "Вернётся в руку, когда растение созреет." if key == "bond" else SEALS[key].text
        opts = [Option(j.card_label(c), text, partial(self.take, key, host, c), c, self.seal_label(c))
                for c in self.run.deck if c is not host and (key == "bond" or "linked" in M.card_rules(c.d))]
        self.page("Связать карту", f"Выбери партнёра для «{j.card_label(host)}» до конца забега.", opts,
                  self.rewards)

    def offer_exchange(self, key):
        card = self.card(key)
        options = [Option("Добавить в колоду", "Сохрани все текущие карты.", partial(self.take, key), card),
                   Option("Обменять карту", "Выбери карту, которую отдашь вместе с её печатями.",
                          partial(self.choose_outgoing, key))]
        self.page(card.name, "Как добавить карту в колоду?", options, self.rewards)

    def can_exchange(self, key, card):
        j = self.journey
        return all(not j.needs_linked_partner(source, card)
                   or "linked" in M.card_rules(self.run.defs[key])
                   or any(other not in (source, card) and "linked" in M.card_rules(other.d)
                          for other in self.run.deck)
                   for source in j.linked_to(card))

    def choose_outgoing(self, key):
        j = self.journey
        opts = [Option(j.card_label(c), "Уйдёт из колоды до конца забега.", partial(self.rebind, key, c, {}),
                       c, self.seal_label(c)) for c in self.run.deck
                if self.can_exchange(key, c)]
        self.page("Обмен", "Выбери карту. Если она была партнёром, ты сразу сможешь связать другую.",
                  opts, partial(self.offer_exchange, key))

    def rebind(self, key, old, changes):
        j = self.journey
        source = next((c for c in j.linked_to(old) if c.uid not in changes), None)
        if source is None:
            self.take(key, outgoing=old, rebind=changes)
            return
        new = self.card(key)
        opts = []
        for card in [new, *self.run.deck]:
            if card in (old, source):
                continue
            if j.needs_linked_partner(source, old) and "linked" not in M.card_rules(card.d):
                continue
            selected = {**changes, source.uid: "new" if card is new else card.uid}
            label = new.name if card is new else j.card_label(card)
            opts.append(Option(label, "Новый партнёр по связи.", partial(self.rebind, key, old, selected), card))
        self.page("Перепривязка", f"Кого связать с картой «{j.card_label(source)}»?", opts,
                  partial(self.choose_outgoing, key) if j.legacy else self.rewards)

    def take(self, key, host=None, partner=None, **exchange):
        j = self.journey
        outgoing = exchange.get("outgoing")
        message = None
        if j.is_seal_offer(key) and host is not None:
            message = (key, host, f"{SEALS[key].name} · {host.name}")
        elif outgoing is not None:
            message = (None, None, f"{outgoing.name} → {self.card(key).name}")
        elif j.reward_step == "cards" and key not in ("skip", "relic"):
            message = (None, None, "В колоду · " + self.card("e_moon_wolf" if key == "wolf" else key).name)
        self.journey.accept(key, host, partner, **exchange)
        self.resume()
        if message:
            seal, card, title = message
            if isinstance(self.scene, GroveFightScreen):
                self.scene.proc_cues.append((dict(key=seal, card=card, text=title), 2.8))
            elif isinstance(self.scene, RewardTable):
                self.scene.receipt = (title, 2.8)
            elif isinstance(self.scene, Camp):
                self.scene.message = title
