"""Экран и отдельный запуск экспериментальных подземелий Рощи."""
from copy import copy
import math

import pygame as pg

from deck import gfx as G
from deck.hints import Hints, Plain
from deck.screens.rendering import wide_layout
from sim.grid import cheb
from ui import projection as P, theme as T
from ui.field_life import FieldLife
from ui.vfx_textures import make_textures
from .dungeon import DungeonBattle
from .dungeon_glade import draw_glade_dynamic, draw_glade_floor, glade_background, render_glade_static
from .dungeon_ruins import draw_ruins_dynamic, draw_ruins_floor, render_ruins_static, ruin_background
from .dungeon_tiles import CUTAWAY_H, TILE_STEP, TORCH_H, WALL_H, additive_glow, background, mix, prop, tile
from .panels import GOLD, GREEN, PAPER, Option, prepare_inspector
from .screens import GroveFightScreen, GroveGame


class DungeonGame(GroveGame):
    def expeditions(self):
        self.page("Подземелья", "Собери колоду Большой вылазки. На каждом этаже найди стража и выход.",
                  [Option("Новая вылазка", "Три зала, развилка и два сундука. Начало заменит текущий поход.",
                          self.draft, button="К блистерам"),
                   Option("Сменить героя", "У каждого героя свой поход.", self.heroes)], self.heroes)

    def choose_hero(self, hero):
        self.journey = self.profiles[hero]
        if self.journey.phase == "new":
            self.draft()
        else:
            self.home()

    def battle(self):
        j = self.journey
        if not j.voyage or getattr(j, "trial_id", None):
            return super().battle()
        self.scene = DungeonScreen(self, DungeonBattle(self.gd, j))
        if self.scene.b.run_relics.owned:
            self.scene.run_job(self.scene.b.run_relics.opening())


class DungeonHints(Hints):
    """Массовый удар и намерение не должны выдавать очертания скрытого зала."""
    def __init__(self, battle):
        super().__init__()
        self.b = battle

    def zone(self, cells, *args, **kwargs):
        super().zone((p for p in cells if tuple(p) in self.b.visible and self.b.c.grid.passable(p)),
                     *args, **kwargs)

    def cell(self, p, *args, **kwargs):
        if tuple(p) in self.b.visible:
            super().cell(p, *args, **kwargs)

    def line(self, a, b, *args, **kwargs):
        # Прямоугольную сетку открытых полей заменяют границы каменных плит.
        grid = self.b.c.grid
        if abs(a[0]-b[0]) == grid.w or abs(a[1]-b[1]) == grid.h:
            return
        super().line(a, b, *args, **kwargs)


class DungeonScreen(GroveFightScreen):
    def __init__(self, game, battle):
        self.width = 92
        self.yaw = 0.0
        self.yaw_target = 0.0
        self.turn = 0
        self.offset = pg.Vector2()
        self.pan = None
        self.explore_press = None
        self.focus = pg.Vector2(P.cell_ground(battle.hero.cell))
        self.followed = battle.hero.cell
        super().__init__(game, battle)
        self.hints = DungeonHints(battle)
        self.life = FieldLife(0)  # Без облаков и травы исходной карты болота.
        self.view.life = None
        self.view.height_at = None
        self.shown_t = -1
        self.scene_combat = copy(self.combat)
        self._glade_key = None
        self._glade_logical = None
        self._glade_scaled = None

    def _light_props(self):
        self.view.painter.props = lambda combat: ()

    def fit_board(self):
        self.view._ground = None

    def camera(self):
        fx, fy = self.focus
        w = self.width
        dx, dy = P.diamond_offset(fx, fy, 0.0, w, self.yaw)
        tx = self.W/2 - 54 + self.offset.x
        ty = (self.H-240)/2 + 23 + self.offset.y
        return P.diamond_view(tx - dx, ty - dy, w, self.yaw)

    def _clear_transient(self):
        """Сменить ракурс можно только в спокойный момент: старые экранные частицы не переносим."""
        v = self.view
        v.fx.clear()
        v.vfx.clear()
        v.marks.clear()
        v.ghosts.clear()
        pix = v.pix.pixel
        pix.spells.clear()
        pix.fx.clear()
        pix.quakes.clear()

    def rotate_camera(self, step):
        if self.busy or getattr(self.b, "enemy_phase", False):
            return
        self._clear_transient()
        self.turn = (self.turn + step) % 4
        base = self.turn * math.pi / 2
        cur = self.yaw_target
        self.yaw_target = cur + ((base - cur + math.pi) % (2 * math.pi) - math.pi)

    def _advance_camera(self, dt):
        delta = self.yaw_target - self.yaw
        if abs(delta) < 1e-4:
            self.yaw = self.yaw_target
            return
        self.yaw += delta * min(1.0, dt * 12.0)
        if abs(self.yaw_target - self.yaw) < 0.006:
            self.yaw = self.yaw_target
            if not self.busy and not getattr(self.b, "enemy_phase", False):
                self._clear_transient()

    def cell_at(self, pos):
        with self.camera():
            w = self.width
            # Высокая дверь и сундук — билборды над клеткой; щелчок по ним тоже выбирает их клетку.
            for door in self.b.floor.doors & self.b.seen:
                x, y = P.cell_screen(door)
                if abs(pos[0] - x) < w * .36 and -w * .96 < pos[1] - y < w * .2:
                    return door
            for p in self.b.floor.chests:
                if p in self.b.seen:
                    x, y = P.cell_screen(p)
                    if abs(pos[0] - x) < w * .26 and -w * .44 < pos[1] - y < w * .2:
                        return p
            return super().cell_at(pos)

    def update(self, dt):
        self._advance_camera(dt)
        with self.camera():
            super().update(dt)
        if self.followed != self.b.hero.cell:
            self.followed = self.b.hero.cell
            self.offset.update(0, 0)
        self.focus = self.focus.lerp(self.view.ground_pos(self.b.hero), min(1, dt*14))

    def cancel_pointer(self):
        self.pan = self.explore_press = None
        super().cancel_pointer()

    def _explore_locked_toast(self, what="cards"):
        text = ("Вне боя карты не разыгрываются — щёлкни по клетке или двери" if what == "cards"
                else "Разведка: ход не нужен — щёлкни по клетке или двери")
        self.toast = (text, 1.6)

    def select(self, card, mode):
        if self.b.exploring:
            self._explore_locked_toast("cards")
            return
        super().select(card, mode)

    def fire(self, card, mode, target):
        if self.b.exploring:
            self._explore_locked_toast("cards")
            return
        super().fire(card, mode, target)

    def end_turn(self):
        if self.b.exploring:
            self._explore_locked_toast("turn")
            return
        super().end_turn()

    def draw_hand(self, surf, energy=True, skip=None, flying=True, chrome=True, cards=True):
        super().draw_hand(surf, energy=energy, skip=skip, flying=flying, chrome=chrome, cards=cards)
        if not self.b.exploring or self.ui_hidden:
            return
        if cards:
            r = pg.Rect(0, 0, min(560, self.W - 40), 30)
            r.midbottom = (self.W // 2, self.hand_area.top - 6)
            T.frame(surf, r, 242, accent=(156, 118, 63), fill=(24, 21, 28))
            T.text(surf, "Разведка · карты недоступны вне боя — щёлкни по клетке или двери",
                   r.center, 14, GOLD, True, center=True)
        if chrome:
            r = self.end_rect
            T.frame(surf, r, 242, accent=(92, 90, 84), fill=(22, 23, 26))
            T.text(surf, "Разведка", r.center, 18, (152, 150, 138), True, center=True)

    def handle(self, ev):
        with self.camera():
            if self.handle_map(ev):
                return
            if self.b.exploring and ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
                uid = self.hv.hit(ev.pos)
                if any(c.uid == uid for c in self.b.hand):
                    self._explore_locked_toast("cards")
                    return
            super().handle(ev)

    def handle_map(self, ev):
        if self.inspect or self.help_open or self.seal_inspect or self.relic_choice or self.ui_hidden:
            return False
        if ev.type == pg.KEYDOWN and ev.key == pg.K_HOME:
            self.offset.update(0, 0)
            return True
        if ev.type == pg.KEYDOWN and ev.key in (pg.K_q, pg.K_e):
            self.rotate_camera(-1 if ev.key == pg.K_q else 1)
            return True
        if ev.type == pg.MOUSEWHEEL and not self.roster()[0].collidepoint(self.mouse):
            self.width = max(48, min(132, self.width + 8*ev.y))
            return True
        if ev.type == pg.MOUSEBUTTONDOWN and ev.button == 2:
            self.pan = pg.Vector2(ev.pos) - self.offset
            return True
        if ev.type == pg.MOUSEBUTTONUP and ev.button == 2:
            self.pan = None
            return True
        if self.pan is not None and ev.type == pg.MOUSEMOTION:
            self.mouse = ev.pos
            delta = pg.Vector2(ev.pos) - self.pan
            self.offset.update(max(-11*self.width, min(11*self.width, delta.x)),
                               max(-7*self.width, min(7*self.width, delta.y)))
            return True
        if ev.type == pg.MOUSEBUTTONUP and ev.button == 1 and self.explore_press:
            p, self.explore_press = self.explore_press, None
            if not self.busy and not self.sel and p == self.cell_at(ev.pos):
                self.run_job(self.b.explore(p))
            return True
        if (ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1 and not self.busy and not self.sel
                and not self.pick and not self.drag and self.in_map(ev.pos)):
            cell = self.cell_at(ev.pos)
            if cell in self.b.explore_paths():
                self.explore_press = cell
                return True
        return False

    def in_map(self, pos):
        return (pos[1] < self.hand_area.top and not self.roster()[0].collidepoint(pos)
                and not self.help_rect.collidepoint(pos) and self.hv.hit(pos) is None
                and not self.map_box().collidepoint(pos) and pos[1] > 64
                and not (pos[0] < 265 and pos[1] < self.side_height()+14))

    def collect_hints(self, hints):
        super().collect_hints(hints)
        if self.b.guardian in self.b.foes():
            hints.ring(self.feet(self.b.guardian), .54, GOLD, 245, 2.8, squash=.55)
        if self.sel or self.busy or self.ui_hidden or not self.in_map(self.mouse):
            return
        path = self.b.explore_paths().get(self.cell_at(self.mouse))
        if path:
            hints.path([P.cell_ground(p) for p in [self.b.hero.cell, *path]], GREEN)
            hints.cell(path[-1], GREEN, fill=65, glow=True)

    def _draw_background(self, surf):
        biome = self.b.floor.biome
        bg = glade_background if biome == "glade" else ruin_background if biome == "ruins" else background
        native = getattr(surf, "native", None)
        if native is not None:
            native.blit(bg(*native.get_size()), (0, 0))
        else:
            w, h = surf.get_size()
            surf.blit(bg(w, h), (0, 0))

    def wall_height(self, p):
        """Ближние к камере стены срезаются, чтобы не закрывать пол и выход за ними."""
        b, f = self.b, self.b.floor
        cx, cy = P.cell_ground(p)
        wall_y = P.project(cx, cy)[1]
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            q = (p[0] + dx, p[1] + dy)
            if q in b.seen and b.c.grid.passable(q):
                qx, qy = P.cell_ground(q)
                if P.project(qx, qy)[1] < wall_y - 1:
                    return CUTAWAY_H
        return WALL_H

    def _draw_biome(self, surf):
        """Биом в два слоя: статичный мир кешируется в родном разрешении окна,
        поверх каждый кадр рисуются только огни, светлячки и подписи."""
        biome = self.b.floor.biome
        if biome == "glade":
            render_static, draw_dynamic, draw_full = render_glade_static, draw_glade_dynamic, draw_glade_floor
        else:
            render_static, draw_dynamic, draw_full = render_ruins_static, draw_ruins_dynamic, draw_ruins_floor
        if not G.is_canvas(surf):
            draw_full(self, surf)
            return
        b, f = self.b, self.b.floor
        W, H = surf.LW, surf.LH
        content = surf.rect((0, 0, W, H))
        seen = b.seen
        markers = (frozenset(p for p in f.doors if p in seen),
                   frozenset((p, k) for p, k in f.chests.items() if p in seen),
                   f.exit if f.exit in seen else None,
                   bool(b.exit_open))
        key = (biome, P.view_key(), W, H, content.size, b.journey.seed, markers)
        if key != self._glade_key or self._glade_logical is None or self._glade_logical.get_size() != (W, H):
            if self._glade_logical is None or self._glade_logical.get_size() != (W, H):
                self._glade_logical = pg.Surface((W, H))
            render_static(self._glade_logical, self)
            if content.size != (W, H):
                if self._glade_scaled is None or self._glade_scaled.get_size() != content.size:
                    self._glade_scaled = pg.Surface(content.size)
                pg.transform.scale(self._glade_logical, content.size, self._glade_scaled)
            else:
                self._glade_scaled = None
            self._glade_key = key
        if self._glade_scaled is not None:
            surf.native.blit(self._glade_scaled, content.topleft)
        else:
            surf.native.blit(self._glade_logical, content.topleft)
        draw_dynamic(self, surf)

    def draw_floor(self, surf):
        b, f = self.b, self.b.floor
        w = self.width
        if f.biome in ("glade", "ruins"):
            self._draw_biome(surf)
            return
        self._draw_background(surf)
        torches = f.torches & b.visible
        bucket = round(self.yaw / TILE_STEP)
        t = self.view.clock
        heights = {}
        seen = sorted(b.seen, key=lambda p: (P.project(p[0] + .5, p[1] + .5)[1], p[0], p[1]))
        for p in seen:
            x, y = P.cell_screen(p)
            if not (-2*w < x < self.W + 2*w and -2*w < y < self.H + 2*w):
                continue
            if p in f.doors:
                kind = "door"
            elif not b.c.grid.passable(p):
                kind = "torch" if p in f.torches else "wall"
            elif p in f.chests:
                kind = "chest_gold" if f.chests[p] == "gold" else "chest_heal"
            elif p == f.exit:
                kind = "exit_open" if b.exit_open else "exit_closed"
            else:
                kind = "floor"
            brightness = 0 if p not in b.visible else 2 if any(cheb(p, q) <= 2 for q in torches) else 1
            variation = (p[0]*51 + p[1]*17 + b.journey.seed) % 13
            extra = 0
            if kind in ("wall", "torch"):
                heights[p] = h = self.wall_height(p)
                extra = 1 if h < WALL_H else 0
            elif kind == "floor":
                g = b.c.grid
                for bit, (dx, dy) in ((1, (-1, 0)), (2, (1, 0)), (4, (0, -1)), (8, (0, 1))):
                    q = (p[0] + dx, p[1] + dy)
                    if q in b.seen and not g.passable(q):
                        extra |= bit
            img, ax, ay = tile(kind, variation, brightness, w, bucket, extra)
            surf.blit(img, (round(x - ax), round(y - ay)))
        for p in torches:
            if p not in heights:
                heights[p] = self.wall_height(p)
        # Мягкий свет на полу и стенах: факелы, герой, выход, сундуки.
        for p in torches:
            x, y = P.cell_screen(p)
            flick = .9 + .1 * math.sin(t * 10.5 + p[0] * 2.3 + p[1] * 1.7) + .04 * math.sin(t * 23 + p[0])
            additive_glow(surf, (x, y - w * .06), w * 2.55, w * 1.32, (255, 146, 56), .42 * flick)
        hx, hy = self.view.feet_pos(b.hero)
        additive_glow(surf, (hx, hy + w * .08), w * 1.75, w * .95, (96, 138, 226), .18)
        if f.exit in b.visible:
            x, y = P.cell_screen(f.exit)
            pulse = .5 + .5 * math.sin(t * 3.4)
            col = (76, 238, 198) if b.exit_open else (232, 180, 86)
            additive_glow(surf, (x, y), w * (1.15 + .08 * pulse), w * (.68 + .04 * pulse), col, .3 + .18 * pulse)
        for p, item in f.chests.items():
            if p not in b.visible:
                continue
            x, y = P.cell_screen(p)
            pulse = .5 + .5 * math.sin(t * 2.8 + p[0])
            col = (245, 196, 80) if item == "gold" else (116, 226, 138)
            additive_glow(surf, (x, y), w * .72, w * .4, col, .2 + .1 * pulse)
        # Факелы поверх стен: пламя, ореол и искры.
        for p in torches:
            cx, cy = P.cell_ground(p)
            tx, ty, _ = P.project(cx, cy, heights.get(p, WALL_H))
            flick = .9 + .1 * math.sin(t * 10.5 + p[0] * 2.3 + p[1] * 1.7) + .04 * math.sin(t * 23 + p[0])
            additive_glow(surf, (tx, ty - w * .24), w * .95, w * .88, (255, 176, 84), .36 * flick)
            th = max(12, round(w * TORCH_H))
            flame = prop("torch", th)
            sway = math.sin(t * 7.5 + p[0] * 1.3 + p[1] * .7) * w * .018
            bob = math.sin(t * 9 + p[0] * 2.1) * w * .02
            surf.blit(flame, (round(tx + sway - flame.get_width() / 2),
                              round(ty + w * .06 + bob - flame.get_height())))
            for i in range(4):
                ph = (t * .42 + i * .27 + p[0] * .13 + p[1] * .07) % 1.0
                ex = tx + sway + math.sin(t * 3 + i * 2.1 + p[0]) * w * .11 * ph
                ey = ty - w * .16 - ph * w * .58
                col = mix((255, 176, 78), (128, 48, 12), ph)
                pg.draw.circle(surf, col, (round(ex), round(ey)), max(1, round(w * (.013 + .011 * (1 - ph)))))
        if f.exit in b.visible:
            x, y = P.cell_screen(f.exit)
            label = "Выход" if b.exit_open else "Закрыто"
            T.text(surf, label, (round(x), round(y - w * .62)), 14,
                   GREEN if b.exit_open else GOLD, True, center=True, shadow=True)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        prepare_inspector(self, "inspect")
        with self.camera():
            # У рендера своя выборка. В симуляции остаются все юниты, включая спящих.
            self.scene_combat.units = [u for u in self.b.c.units if u is self.b.hero or u.cell in self.b.visible]
            self.combat = self.scene_combat
            try:
                self.draw_room(surf)
            finally:
                self.combat = self.b.c
        if self.seal_inspect is not None:
            self.seal_inspect.draw(surf)

    def draw_room(self, surf):
        self._refresh_state()
        self.refresh_damage_previews()
        v = self.view
        if v._cpu_tex is None:
            v._cpu_tex = make_textures()
        self.draw_floor(surf)
        self.hints.clear()
        self.collect_hints(self.hints)
        native = G.is_canvas(surf)
        self.hints.draw(surf if native else Plain(surf))
        if native:
            surf.pixel = True
        try:
            v._draw_world(surf, self)
        finally:
            if native:
                surf.pixel = False
        if native:
            v.vfx.draw_cpu(surf.native, v._cpu_tex, v._cpu_cache, props=v.props,
                           scale=surf.S, offset=(surf.ox, surf.oy))
        else:
            v.vfx.draw_cpu(surf, v._cpu_tex, v._cpu_cache, props=v.props)
        self.draw_ui_overlay(surf)

    def _draw_panels(self, surf):
        super()._draw_panels(surf)
        b = self.b
        biome_name = ("Лесная поляна" if b.floor.biome == "glade"
                      else "Заросшие руины" if b.floor.biome == "ruins" else "")
        bw = 520 if biome_name else 372
        box = pg.Rect(self.W//2 - bw//2, 10, bw, 54)
        T.frame(surf, box, 235, accent=(156, 118, 63), fill=(24, 21, 28))
        goal = "Найди выход" if b.exit_open else "Победи стража"
        biome = f"  ·  {biome_name}" if biome_name else ""
        T.text(surf, f"Этаж {b.journey.stage+1}{biome}  ·  {goal}  ·  Сундуки {2-len(b.floor.chests)}/2",
               (box.centerx, 26), 15, GOLD, True, center=True)
        mode = "Бой  ·  движение картами" if b.foes() else "Разведка  ·  щёлкни по полу или двери"
        hover = self.cell_at(self.mouse)
        if hover in b.seen and self.in_map(self.mouse) and not self.sel:
            if hover in b.floor.chests:
                mode = ("Сундук · +30 золота после победы" if b.floor.chests[hover] == "gold"
                        else "Сундук · +12 HP при входе")
            elif hover in b.floor.doors:
                mode = "Встань на дверь, чтобы открыть зал"
        T.text(surf, mode, (box.centerx, 47), 14, PAPER, center=True)
        self.draw_map(surf)

    def map_box(self):
        # Слева под панелью героя: правую колонку под списком намерений занимает подробная подсказка врага.
        return pg.Rect(14, min(self.side_height()+18, self.hand_area.top-115), 186, 109)

    def draw_map(self, surf):
        b, f = self.b, self.b.floor
        box = self.map_box()
        T.frame(surf, box, 220, accent=(91, 87, 96), fill=(16, 18, 27))
        foes = {u.cell for u in b.foes()}
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        for p in b.seen:
            if not b.c.grid.passable(p):
                continue
            dx, dy = p[0] + .5 - 10.5, p[1] + .5 - 9.0
            rx, ry = dx * c - dy * s, dx * s + dy * c
            center = round(box.centerx + (rx - ry) * 3.3), round(box.centery + (rx + ry) * 1.65)
            color = (97, 103, 116) if p in b.visible else (50, 54, 72)
            if p in f.doors or p in f.chests:
                color = GOLD
            if p == f.exit:
                color = GREEN
            if p in foes:
                color = (246, 94, 72)
            if p == b.hero.cell:
                color = (131, 242, 255)
            if p == b.hero.cell:
                pg.draw.rect(surf, color, (center[0] - 3, center[1] - 3, 7, 6))
            else:
                pg.draw.rect(surf, color, (center[0] - 2, center[1] - 2, 5, 4))
        T.text(surf, "Q/E · колесо · СКМ · Home", (box.centerx, box.bottom - 10), 12, PAPER, center=True)

    def help_rows(self):
        return [
            ("Цель", "Победи стража и встань на бирюзовый выход."),
            ("Разведка", "Когда врагов не видно, щёлкни по полу. Контакт остановит героя."),
            ("В бою", "Двигайся картами. Обзор 6 клеток. Враги в темноте спят."),
            ("Двери", "Встань на золотую дверь, чтобы открыть следующий зал."),
            ("Сундуки", "Встань на сундук. В боковом зале спрятано золото."),
            ("Камера", "Q/E вращают камеру вокруг героя. Колесо меняет масштаб, средняя кнопка двигает камеру. Home — к герою."),
            *super().help_rows()[:6],
        ]
