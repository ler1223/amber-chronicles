"""Экранные вспышки, дуги и ударные волны боя Рощи — работают в обоих режимах эффектов."""
import math

import pygame

from ui import projection as P
from ui import theme as T

STEEL = (225, 242, 255)
GOLD = (255, 211, 120)
BLOOD = (255, 88, 78)
RAGE = (255, 126, 76)
LIGHT = (170, 232, 255)
NATURE = (150, 245, 170)
FIRE = (255, 158, 72)
ICE = (168, 222, 255)
POISON = (165, 238, 112)
STORM = (255, 239, 126)
PURPLE = (202, 142, 255)
DARK = (16, 12, 11)


def _mix(a, b, k):
    return tuple(round(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _arc_points(cx, cy, r, a0, a1, n=18, sy=1.0):
    n = max(2, int(n))
    return [(cx + math.cos(a0 + (a1 - a0) * i / (n - 1)) * r,
             cy + math.sin(a0 + (a1 - a0) * i / (n - 1)) * r * sy) for i in range(n)]


def _curve(surf, pts, color, width=4, core=True):
    if len(pts) < 2:
        return
    w = max(1, int(round(width)))
    pygame.draw.lines(surf, DARK, False, pts, w + 3)
    pygame.draw.lines(surf, _mix(color, DARK, .42), False, pts, w + 1)
    pygame.draw.lines(surf, color, False, pts, w)
    if core and w >= 2:
        pygame.draw.lines(surf, _mix(color, (255, 255, 255), .72), False, pts, max(1, w - 2))


def _ellipse(surf, x, y, rx, ry, color, width=3):
    if rx <= 1 or ry <= 1:
        return
    rect = pygame.Rect(round(x - rx), round(y - ry), max(2, round(rx * 2)), max(2, round(ry * 2)))
    w = max(1, int(round(width)))
    pygame.draw.ellipse(surf, DARK, rect.inflate(w + 3, w + 3), w + 3)
    pygame.draw.ellipse(surf, color, rect, w)


def _star(surf, x, y, r, color, rays=8, width=3, rot=0.0):
    if r <= 2:
        return
    for i in range(rays):
        a = rot + i * math.tau / rays
        rr = r * (1.0 if i % 2 == 0 else .58)
        pts = [(x + math.cos(a) * r * .12, y + math.sin(a) * r * .12),
               (x + math.cos(a) * rr, y + math.sin(a) * rr)]
        pygame.draw.line(surf, DARK, pts[0], pts[1], width + 3)
        pygame.draw.line(surf, color, pts[0], pts[1], width)
        pygame.draw.line(surf, (255, 255, 255), pts[0], pts[1], max(1, width - 2))


class BattleFX:
    """Короткоживущие эффекты поверх мира: дуги, щиты, снаряды, ударные кольца."""

    def __init__(self, view):
        self.view = view
        self.effects = []

    def add(self, draw, duration, delay=0.0):
        self.effects.append((self.view.clock + max(0.0, delay), max(0.05, duration), draw))
        del self.effects[:-48]

    def update(self):
        now = self.view.clock
        self.effects = [e for e in self.effects if now < e[0] + e[1]]

    def draw(self, surf):
        now = self.view.clock
        for start, duration, draw in self.effects:
            k = (now - start) / duration
            if 0.0 <= k < 1.0:
                draw(surf, k)

    # ---------- координаты ----------

    def _unit_xy(self, u):
        x, y = self.view.unit_pos(u)
        x, y = self.view.cam((x, y))
        return x, y

    def _feet_xy(self, u):
        x, y = self.view.feet_pos(u)
        x, y = self.view.cam((x, y))
        return x, y

    def _cell_xy(self, cell):
        x, y = T.cell_feet(cell)
        x, y = self.view.cam((x, y))
        return x, y

    def _spot(self, unit=None, target=None, center=None):
        if target is not None and hasattr(target, "cell"):
            return self._unit_xy(target)
        if center is not None:
            return self._cell_xy(center)
        if target is not None and isinstance(target, tuple):
            return self._cell_xy(target)
        if unit is not None:
            return self._unit_xy(unit)
        return 0.0, 0.0

    # ---------- эффекты ----------

    def slash(self, unit, target=None, center=None, *, color=STEEL, heavy=False, dur=.26, delay=0.0):
        radius = 78 if heavy else 56
        self.add(lambda surf, k, radius=radius: self._slash_draw(
            surf, k, unit, target, center, color, heavy, radius), dur, delay)

    def _slash_draw(self, surf, k, unit, target, center, color, heavy, radius):
        sx, sy = self._unit_xy(unit)
        tx, ty = self._spot(unit, target, center)
        dx, dy = tx - sx, ty - sy
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        cx = tx - ux * radius * .26
        cy = ty - uy * radius * .26
        ang = math.atan2(uy, ux)
        sweep = 2.45
        prog = min(1.0, k / .74)
        a0 = ang - sweep * .5
        a1 = a0 + sweep * prog
        pts = _arc_points(cx, cy, radius, a0, a1, n=20)
        width = 9 if heavy else 7
        _curve(surf, pts, color, width)
        if heavy:
            pts2 = _arc_points(cx, cy, radius * .78, a0 + .22, a1 - .05, n=18)
            _curve(surf, pts2, _mix(color, (255, 255, 255), .25), 4)
        if k > .55:
            p = (k - .55) / .45
            r = (34 if heavy else 24) * (0.55 + p * .75)
            _star(surf, tx, ty, r, color, rays=10 if heavy else 8, width=3 if heavy else 2, rot=k * .8)
            ex, ey = self._feet_xy(target) if target is not None and hasattr(target, "cell") else (
                self._cell_xy(center) if center is not None else (tx, ty + 24))
            _ellipse(surf, ex, ey, r * 1.1, r * .46, _mix(color, (255, 255, 255), .28), 2)

    def bash(self, unit, target=None, center=None, *, color=GOLD, dur=.30, delay=0.0):
        self.add(lambda surf, k: self._bash_draw(surf, k, unit, target, center, color), dur, delay)

    def _bash_draw(self, surf, k, unit, target, center, color):
        sx, sy = self._unit_xy(unit)
        tx, ty = self._spot(unit, target, center)
        dx, dy = tx - sx, ty - sy
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        if k < .7:
            p = k / .7
            # щит летит вперёд и вспыхивает
            px = tx - ux * 28 * (1 - p)
            py = ty - uy * 28 * (1 - p)
            r = 22 + 10 * p
            shield = [(px - r * .72, py - r * .15), (px - r * .45, py - r * .72),
                      (px, py - r * .92), (px + r * .45, py - r * .72),
                      (px + r * .72, py - r * .15), (px + r * .38, py + r * .55),
                      (px, py + r * .8), (px - r * .38, py + r * .55)]
            pygame.draw.polygon(surf, DARK, shield, 7)
            pygame.draw.polygon(surf, color, shield, 4)
            pygame.draw.lines(surf, (255, 252, 230), True, shield, 2)
            _ellipse(surf, px, py, r * .8, r * .36, color, 3)
        if k > .35:
            p = (k - .35) / .65
            r = 22 + 44 * p
            _star(surf, tx, ty, r * .9, color, rays=10, width=3, rot=p * 1.2)
            ex, ey = self._feet_xy(target) if target is not None and hasattr(target, "cell") else (
                self._cell_xy(center) if center is not None else (tx, ty + 24))
            _ellipse(surf, ex, ey, r * 1.35, r * .55, color, max(1, 4 - int(p * 3)))

    def dome(self, unit, *, color=STEEL, dur=.5, delay=0.0, shield=True):
        self.add(lambda surf, k: self._dome_draw(surf, k, unit, color, shield), dur, delay)

    def _dome_draw(self, surf, k, unit, color, shield):
        x, y = self._feet_xy(unit)
        ux, uy = self._unit_xy(unit)
        grow = min(1.0, k / .3)
        fade = max(0.0, 1.0 - max(0.0, k - .62) / .38)
        rx = 46 * grow
        ry = 64 * grow
        cy = y - 28
        for i, (sc, w) in enumerate(((.70, 2), (.86, 3), (1.0, 4))):
            rect = pygame.Rect(round(ux - rx * sc), round(cy - ry * sc),
                               max(2, round(rx * sc * 2)), max(2, round(ry * sc * 2)))
            pts = [(rect.centerx + math.cos(a) * rect.w * .5, rect.centery + math.sin(a) * rect.h * .5)
                   for a in [math.pi * (.02 + .96 * j / 18) for j in range(19)]]
            _curve(surf, pts, color if i != 1 else _mix(color, (255, 255, 255), .32),
                   2 + i, core=fade > .25)
        # вертикальные меридианы
        for off in (-.62, 0.0, .62):
            pts = [(ux + off * rx * math.cos(a), cy + ry * math.sin(a))
                   for a in [-math.pi * .5 + math.pi * j / 12 for j in range(13)]]
            _curve(surf, pts, _mix(color, (255, 255, 255), .2 if off == 0 else 0), 2, core=False)
        if k < .45:
            r = 20 + 70 * (k / .45)
            _ellipse(surf, x, y, r, r * .42, color, 3)
        if shield and .2 < k < .86:
            _star(surf, ux, uy - 4, 12 + 5 * math.sin(k * math.pi), _mix(color, GOLD, .5), rays=6, width=2)

    def aura(self, unit, *, color=GOLD, kind="war", dur=.46, delay=0.0):
        self.add(lambda surf, k: self._aura_draw(surf, k, unit, color, kind), dur, delay)

    def _aura_draw(self, surf, k, unit, color, kind):
        x, y = self._feet_xy(unit)
        ux, uy = self._unit_xy(unit)
        if kind in ("war", "power"):
            for i in range(3):
                phase = (k * 1.35 + i * .28) % 1.0
                r = 26 + 66 * phase
                _ellipse(surf, x, y, r, r * .42, color, max(1, 4 - int(phase * 3)))
            if kind == "war":
                for i in range(6):
                    a = -math.pi * .5 + (i - 2.5) * .36
                    length = 24 + 24 * math.sin(k * math.pi)
                    p0 = (ux + math.cos(a) * 24, uy + math.sin(a) * 12)
                    p1 = (ux + math.cos(a) * (24 + length), uy + math.sin(a) * (12 + length * .9))
                    pygame.draw.line(surf, DARK, p0, p1, 6)
                    pygame.draw.line(surf, color, p0, p1, 3)
                    pygame.draw.line(surf, (255, 250, 220), p0, p1, 1)
            else:
                for i in range(4):
                    a = k * math.tau * 1.4 + i * math.pi / 2
                    p0 = (ux + math.cos(a) * 32, uy + math.sin(a) * 18)
                    p1 = (ux + math.cos(a) * 40, uy - 44 - math.sin(k * math.pi) * 12)
                    _curve(surf, [p0, p1], color, 3, core=True)
            _star(surf, ux, uy - 6, 12 + 8 * math.sin(k * math.pi), color, rays=6, width=2, rot=k)
        elif kind == "haste":
            for i in range(5):
                y0 = y - 12 - i * 9
                x0 = ux - 52 + ((k * 140 + i * 23) % 90)
                pygame.draw.line(surf, color, (x0, y0), (x0 + 28, y0 - 4), 2)
            _ellipse(surf, x, y, 44, 18, color, 2)
        elif kind == "heal":
            for i in range(3):
                phase = (k + i / 3) % 1
                _ellipse(surf, x, y - 35 * phase, 34 + 10 * phase, 14 + 4 * phase, color, 2)
            _star(surf, ux, uy - 8, 15, color, rays=6, width=2, rot=0)
        elif kind == "focus":
            r = 46 * (1.0 - k * .55)
            for i in range(2):
                pts = _arc_points(ux, uy, r, k * math.tau + i * math.pi, k * math.tau + i * math.pi + math.pi * .85,
                                  n=16)
                _curve(surf, pts, color, 3, core=True)
            _star(surf, ux, uy, 15 + 4 * math.sin(k * math.pi), color, rays=4, width=2, rot=0.0)
        elif kind == "mark":
            r = 40 * (1.0 - k * .55)
            pts = _arc_points(ux, uy, r, 0, math.tau, n=28)
            _curve(surf, pts, color, 3, core=True)
            pts = _arc_points(ux, uy, r * .62, 0, math.tau, n=20)
            _curve(surf, pts, _mix(color, (255, 255, 255), .35), 2, core=False)
            _star(surf, ux, uy, 20 * (0.5 + k * .7), color, rays=8, width=2, rot=k * 1.4)
        elif kind == "buff":
            _ellipse(surf, x, y, 28 + 22 * k, (28 + 22 * k) * .42, color, 3)
            _star(surf, ux, uy, 12, color, rays=6, width=2, rot=k * 1.2)

    def quake(self, unit, target=None, center=None, *, color=GOLD, radius=1.0, dur=.36, delay=0.0):
        self.add(lambda surf, k: self._quake_draw(surf, k, unit, target, center, color, radius), dur, delay)

    def _quake_draw(self, surf, k, unit, target, center, color, radius):
        if target is not None and hasattr(target, "cell"):
            x, y = self._feet_xy(target)
        elif center is not None:
            x, y = self._cell_xy(center)
        else:
            x, y = self._feet_xy(unit)
        if k < .62:
            p = k / .62
            r = (24 + 55 * radius) * (.45 + .55 * p)
            _ellipse(surf, x, y, r, r * .42, _mix(color, (255, 255, 255), .2), 3)
            for i in range(8):
                a = i * math.tau / 8 + .3
                q = (x + math.cos(a) * r * .85, y + math.sin(a) * r * .35)
                _curve(surf, [(x, y), q], color, 2, core=False)
        if k > .42:
            p = (k - .42) / .58
            r = 20 + 80 * p * radius
            _ellipse(surf, x, y, r, r * .44, color, max(1, 4 - int(p * 3)))
            _star(surf, x, y - 8, 32 * (1 - p * .5), color, rays=10, width=3, rot=p)

    def hook(self, unit, target=None, center=None, *, color=STEEL, dur=.34, delay=0.0):
        self.add(lambda surf, k: self._hook_draw(surf, k, unit, target, center, color), dur, delay)

    def _hook_draw(self, surf, k, unit, target, center, color):
        sx, sy = self._unit_xy(unit)
        tx, ty = self._spot(unit, target, center)
        dx, dy = tx - sx, ty - sy
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        prog = min(1.0, k / .62)
        ex, ey = sx + dx * prog, sy + dy * prog
        pygame.draw.line(surf, DARK, (sx, sy), (ex, ey), 8)
        pygame.draw.line(surf, color, (sx, sy), (ex, ey), 5)
        pygame.draw.line(surf, (255, 252, 232), (sx, sy), (ex, ey), 2)
        for i in range(1, int(prog * 7) + 1):
            f = i / 8 * prog
            lx, ly = sx + dx * f, sy + dy * f
            px, py = -uy, ux
            pts = [(lx + px * 7, ly + py * 7), (lx + ux * 6 + px * 4, ly + uy * 6 + py * 4),
                   (lx - px * 7, ly - py * 7)]
            pygame.draw.lines(surf, color, False, pts, 2)
        if prog > .55:
            p = (prog - .55) / .45
            _star(surf, tx, ty, 28 * p, color, rays=8, width=3, rot=k)
            fx, fy = self._feet_xy(target) if target is not None and hasattr(target, "cell") else (
                self._cell_xy(center) if center is not None else (tx, ty + 24))
            _ellipse(surf, fx, fy, 26 + 22 * p, (26 + 22 * p) * .4, color, 2)

    def whirl(self, unit, *, color=STEEL, dur=.34, delay=0.0):
        self.add(lambda surf, k: self._whirl_draw(surf, k, unit, color), dur, delay)

    def _whirl_draw(self, surf, k, unit, color):
        ux, uy = self._unit_xy(unit)
        for i in range(3):
            a = k * math.tau * 1.8 + i * math.tau / 3
            pts = _arc_points(ux, uy - 6, 58, a, a + 1.4, n=12)
            _curve(surf, pts, color, 5)
        x, y = self._feet_xy(unit)
        _ellipse(surf, x, y, 44 + 24 * k, (44 + 24 * k) * .4, color, 2)

    def dash(self, unit, center=None, *, color=STEEL, dur=.26, delay=0.0):
        self.add(lambda surf, k: self._dash_draw(surf, k, unit, center, color), dur, delay)

    def _dash_draw(self, surf, k, unit, center, color):
        ux, uy = self._unit_xy(unit)
        if center is not None:
            tx, ty = self._cell_xy(center)
        else:
            tx, ty = self._feet_xy(unit)
        dx, dy = tx - ux, ty - uy
        d = math.hypot(dx, dy) or 1.0
        ux2, uy2 = dx / d, dy / d
        for i in (-1, 0, 1):
            off = i * 12
            x0 = ux - ux2 * 70 - uy2 * off
            y0 = uy - uy2 * 70 + ux2 * off
            x1 = ux + ux2 * (20 + 34 * k) - uy2 * off
            y1 = uy + uy2 * (20 + 34 * k) + ux2 * off
            pygame.draw.line(surf, color, (x0, y0), (x1, y1), 2)
        _ellipse(surf, tx, ty, 30 + 30 * k, (30 + 30 * k) * .4, color, 2)

    def bolt(self, src, dst, *, color=RAGE, dur=.28, delay=0.0, volley=False):
        self.add(lambda surf, k: self._bolt_draw(surf, k, src, dst, color, volley), dur, delay)

    def _bolt_draw(self, surf, k, src, dst, color, volley):
        sx, sy = self._unit_xy(src) if hasattr(src, "cell") else (src[0], src[1])
        tx, ty = self._spot(src if hasattr(src, "cell") else None, dst) if not (
            isinstance(dst, tuple) and len(dst) == 2 and not hasattr(dst, "cell")) else self._cell_xy(dst)
        dx, dy = tx - sx, ty - sy
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        n = 4 if volley else 1
        for i in range(n):
            off = (i - (n - 1) / 2) * 14 if volley else 0
            ox, oy = -uy * off, ux * off
            kk = min(1.0, k / .78)
            if kk < .04:
                kk = .04
            # короткий светящийся след, догоняющий цель
            f0 = max(0.0, kk - (.21 if volley else .28))
            p0 = (sx + dx * f0 + ox, sy + dy * f0 + oy - 4)
            p1 = (sx + dx * kk + ox, sy + dy * kk + oy - 4)
            pygame.draw.line(surf, DARK, p0, p1, 7)
            pygame.draw.line(surf, color, p0, p1, 4)
            pygame.draw.line(surf, (255, 255, 255), p0, p1, 2)
            if kk < .97:
                pygame.draw.circle(surf, color, (round(p1[0]), round(p1[1])), 5)
                pygame.draw.circle(surf, (255, 250, 228), (round(p1[0]), round(p1[1])), 2)
        if k > .70:
            p = (k - .70) / .30
            r = 20 + 34 * p
            _star(surf, tx, ty, r, color, rays=10 if volley else 8, width=3, rot=p * 1.1)
            fx, fy = (self._feet_xy(dst) if hasattr(dst, "cell") else (
                self._cell_xy(dst) if isinstance(dst, tuple) and len(dst) == 2 else (tx, ty + 22)))
            _ellipse(surf, fx, fy, r * 1.25, r * .48, color, max(1, 4 - int(p * 3)))

    def zone(self, center=None, unit=None, *, color=RAGE, radius=1.0, dur=.36, delay=0.0):
        self.add(lambda surf, k: self._zone_draw(surf, k, center, unit, color, radius), dur, delay)

    def _zone_draw(self, surf, k, center, unit, color, radius):
        if center is not None:
            x, y = self._cell_xy(center)
        else:
            x, y = self._feet_xy(unit)
        R = 46 * max(1.0, radius)
        if k < .68:
            p = k / .68
            _ellipse(surf, x, y, R * (1.1 - .55 * p), R * (1.1 - .55 * p) * .42, color, 3)
            for i in range(4):
                a = p * math.tau + i * math.pi / 2
                px, py = x + math.cos(a) * R * .84, y + math.sin(a) * R * .34
                _curve(surf, [(px, py), (px + math.cos(a) * 8, py + math.sin(a) * 4)], color, 2, core=False)
        if k > .55:
            p = (k - .55) / .45
            r = 22 + 70 * p * max(1.0, radius * .8)
            _ellipse(surf, x, y, r, r * .42, color, max(1, 4 - int(p * 3)))
            _star(surf, x, y - 10, 36 * (1 - p * .45), color, rays=10, width=3, rot=p)

    def impact(self, unit, *, color=RAGE, heavy=True, dur=.28, delay=0.0):
        self.add(lambda surf, k: self._impact_draw(surf, k, unit, color, heavy), dur, delay)

    def _impact_draw(self, surf, k, unit, color, heavy):
        ux, uy = self._unit_xy(unit)
        fx, fy = self._feet_xy(unit)
        r = (46 if heavy else 32) * (0.45 + 0.8 * k)
        _star(surf, ux, uy, r, color, rays=10 if heavy else 8, width=3 if heavy else 2, rot=k * 1.2)
        _ellipse(surf, fx, fy, r * 1.15, r * .44, color, max(1, 4 - int(k * 3)))
