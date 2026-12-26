"""Спрайты, подсветка и анимации временных объектов поля Рощи.

Громоотводы, глыбы льда, бомбы, кристаллы, кости, могилы, знамёна и обереги
рисуются спрайтами из assets/sprites/x2 (и grave_* из assets/sprites) в общем
порядке глубины с юнитами. События поля (`grove_field`) запускают частицы и
вспышки: появление и сдвиг предмета, раскалывание льда, взрыв бомбы, разряд
громоотводов и взрывную волну.
"""
import math
from pathlib import Path

import numpy as np
import pygame

from ui import projection as P, theme as T
from ui.grove_spells import cell_point, debris, earth, pixels, samples
from ui.grove_merc_spells import _ring
from ui.pixsim import BOUNCE

ROOT = Path(__file__).resolve().parents[1]
INK = (37, 22, 32)
FIRE = (255, 119, 63)
COLD = (133, 225, 255)
SUN = (255, 215, 106)
THREAD = (218, 145, 255)
STORM = (196, 230, 255)

SPRITES = {
    "bomb": "x2/barrel_powder.png",
    "rod": "x2/rod.png",
    "bud": "x2/sapling.png",
    "spore": "x2/spore_shroom.png",
    "crystal": "x2/crystal.png",
    "ice": "x2/ice_block.png",
    "bone": "x2/bones.png",
    "ward": "x2/totem_ward.png",
    "banner": "x2/banner.png",
}
GRAVES = ("grave_1.png", "grave_2.png", "grave_3.png")
BADGE = {"spore", "bone", "grave", "bomb", "loot", "ice"}
BOB = {"crystal": 2.6, "loot": 3.0, "bud": 1.5, "banner": 1.1, "ward": 0.8}

# (цвет свечения, радиус в px, сила 0..1)
GLOW = {
    "rod": ((140, 205, 255), 34, .66),
    "crystal": ((205, 130, 255), 32, .58),
    "loot": ((255, 208, 110), 28, .62),
    "bud": ((165, 235, 125), 25, .46),
    "ward": ((135, 215, 255), 29, .52),
    "ice": ((150, 220, 255), 32, .40),
    "spore": ((198, 138, 255), 23, .34),
    "bomb": ((255, 138, 78), 22, .26),
    "grave": ((140, 170, 220), 24, .28),
    "bone": ((230, 220, 200), 19, .18),
    "banner": ((255, 112, 100), 22, .24),
}

# (палитра, частиц в секунду на предмет, начало высоты, разброс высоты, скорость вверх)
AMBIENT = {
    "rod": ("storm", 1.8, .84, .08, .55),
    "ice": ("ice", 1.3, .18, .42, .14),
    "crystal": ("shadow", 1.5, .28, .46, .32),
    "loot": ("light", 1.7, .28, .36, .34),
    "bud": ("nature", .8, .2, .22, .22),
    "spore": ("poison", 1.3, .2, .28, .24),
    "ward": ("ice", 1.0, .25, .42, .28),
    "grave": ("fog", .7, .08, .3, .22),
    "bone": ("dust", .4, .06, .14, .14),
    "bomb": ("fire", 5.0, .66, .04, .5),
}

_IMAGES = {}
_LIGHTS = {}
_SHADOWS = {}
_SCALED = {}
_LOOT = None


def _load(rel):
    if rel in _IMAGES:
        return _IMAGES[rel]
    img = None
    try:
        img = pygame.image.load(str(ROOT / "assets" / "sprites" / rel))
        if pygame.display.get_surface() is not None:
            img = img.convert_alpha()
    except Exception:
        img = None
    _IMAGES[rel] = img
    return img


def _loot_image():
    global _LOOT
    if _LOOT is not None:
        return _LOOT
    s = pygame.Surface((36, 48), pygame.SRCALPHA)
    # карта-добыча: тёмный контур, золотая рамка, пергамент, строка текста и печать
    pygame.draw.polygon(s, INK, [(4, 8), (29, 4), (33, 39), (8, 44)])
    pygame.draw.polygon(s, (216, 158, 58), [(6, 10), (27, 7), (30, 37), (10, 41)])
    pygame.draw.polygon(s, (252, 224, 142), [(8, 12), (25, 10), (28, 35), (12, 38)])
    pygame.draw.line(s, (150, 106, 52), (13, 18), (22, 17), 2)
    pygame.draw.line(s, (150, 106, 52), (14, 23), (23, 22), 2)
    pygame.draw.line(s, (150, 106, 52), (15, 28), (21, 27), 2)
    pygame.draw.circle(s, THREAD, (18, 32), 3)
    pygame.draw.circle(s, (255, 235, 255), (17, 31), 1)
    pygame.draw.rect(s, (255, 252, 230), (10, 14, 2, 5))
    _LOOT = s
    return s


def _image_for(kind, cell):
    if kind == "loot":
        return _loot_image()
    if kind == "grave":
        idx = (cell[0] * 3 + cell[1] * 5) % len(GRAVES)
        return _load(GRAVES[idx])
    rel = SPRITES.get(kind)
    return _load(rel) if rel else None


def _scale(view, img, k):
    k = round(k * 25) / 25
    if abs(k - 1.0) < .02:
        return img
    if hasattr(view, "scaled"):
        return view.scaled(img, k)
    key = (id(img), k)
    hit = _SCALED.get(key)
    if hit is None or hit[0] is not img:
        if len(_SCALED) > 256:
            _SCALED.clear()
        hit = _SCALED[key] = (img, pygame.transform.scale(
            img, (max(1, round(img.get_width() * k)), max(1, round(img.get_height() * k)))))
    return hit[1]


def _light(color, radius, level):
    key = (color, radius, level)
    surf = _LIGHTS.get(key)
    if surf is None:
        if len(_LIGHTS) > 96:
            _LIGHTS.clear()
        surf = pygame.Surface((radius * 2, radius * 2))
        for r in range(radius, 0, -1):
            k = level / 8.0 * (1.0 - r / radius) ** 2.1
            pygame.draw.circle(surf, tuple(int(v * k) for v in color), (radius, radius), r)
        _LIGHTS[key] = surf
    return surf


def _glow(surf, pos, radius, color, power):
    level = max(1, min(8, int(round(power * 8))))
    if level <= 0 or radius <= 2:
        return
    img = _light(tuple(color), radius, level)
    surf.blit(img, (round(pos[0] - radius), round(pos[1] - radius)),
              special_flags=pygame.BLEND_RGB_ADD)


def _shadow(surf, cx, cy, w, h):
    w, h = max(4, int(w)), max(3, int(h))
    key = (w, h)
    img = _SHADOWS.get(key)
    if img is None:
        if len(_SHADOWS) > 96:
            _SHADOWS.clear()
        img = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(img, (10, 16, 13, 118), (0, 0, w, h))
        _SHADOWS[key] = img
    surf.blit(img, (round(cx - w / 2), round(cy - h / 2)))


def _wave_flag(img, t):
    """Знамя колышется: полотнище справа от древка сдвигается по строкам."""
    w, h = img.get_size()
    out = pygame.Surface((w + 6, h), pygame.SRCALPHA)
    split = round(w * .34)
    for y in range(0, h, 2):
        wave = math.sin(t * 4.4 + y * .17)
        off = round(wave * 1.9 * max(0.25, 1.0 - y / h))
        out.blit(img, (3, y), pygame.Rect(0, y, split, 2))
        out.blit(img, (3 + off, y), pygame.Rect(split, y, w - split, 2))
    return out


class FieldFX:
    def __init__(self, view):
        self.view = view
        self.slides = []       # (kind, src, dst, t0, dur)
        self.pops = {}         # (kind, cell) -> t0
        self.flashes = []      # (t0, dur, frozenset(cells), palette)
        self.bolts = []        # (t0, dur, lines) — разряды громоотводов поверх поля
        self.acc = {}
        self.last = view.clock

    # ---------- события поля ----------

    def place(self, kind, cell):
        now = self.view.clock
        self.pops[(kind, tuple(cell))] = now
        ps = pixels(self.view)
        g = cell_point(tuple(cell), .05)
        if kind == "ice":
            ps.spawn(16, g, (0, 0, .45), life=.44, pal="steam", smoke="steam", smoke_at=1.0,
                     temp=.36, cool=.85, size=1.4, grow=1.1, alpha=.7, buoy=.16, drag=2.2,
                     spread=.65, jitter=.25)
            _ring(ps, g, .62, "ice", n=40, life=.28, inner=.3, temp=.78, size=1.15)
        elif kind == "rod":
            _ring(ps, g, .55, "storm", n=34, life=.26, inner=.32, temp=.76, size=1.1)
            ps.spawn(9, g + (0, 0, .2), (0, 0, .6), life=.3, pal="storm", smoke=None,
                     temp=.78, cool=1.25, size=1.1, spread=.4)
        elif kind in ("ward", "crystal"):
            _ring(ps, g, .52, "ice" if kind == "ward" else "shadow", n=32, life=.26,
                  inner=.34, temp=.76, size=1.1)
        elif kind in ("bud", "spore"):
            debris(ps, g, (0, 0, .5), "nature" if kind == "bud" else "poison", 9,
                   spread=.45, life=.3, size=1.0)
            _ring(ps, g, .46, "nature" if kind == "bud" else "poison", n=26, life=.26,
                  inner=.34, temp=.74, size=1.05)
        elif kind == "bomb":
            debris(ps, g, (0, 0, .5), "dust", 8, spread=.5, life=.26, size=1.05)
        else:
            debris(ps, g, (0, 0, .48), "dust", 9, spread=.5, life=.3, size=1.05)

    def move(self, kind, src, dst):
        now = self.view.clock
        src, dst = tuple(src), tuple(dst)
        self.slides.append((kind, src, dst, now, .20))
        ps = pixels(self.view)
        a, z = cell_point(src, .05), cell_point(dst, .05)
        for u in (.25, .5, .75, 1.0):
            p = a + (z - a) * u
            ps.spawn(5, p, (0, 0, .22), life=.3, pal="dust", smoke=None, temp=.62,
                     cool=.9, size=1.15, grow=.7, alpha=.75, spread=.28, drag=2.4)

    def break_piece(self, kind, cell):
        now = self.view.clock
        cell = tuple(cell)
        ps = pixels(self.view)
        g = cell_point(cell, .05)
        if kind == "ice":
            self.flashes.append((now, .26, frozenset((cell,)), "ice"))
            n = 34
            pos = g + np.array((0, 0, .36))
            vel = ps.rng.normal(0, 1.0, (3, n))
            vel[2] = np.abs(vel[2]) * .9 + .78
            ps.spawn(n, pos, tuple(vel), life=.56, temp=ps.rng.uniform(.36, .88, n), cool=.72,
                     grav=8.0, drag=.7, size=ps.rng.uniform(1.1, 1.75, n), pal="ice", smoke=None,
                     land=BOUNCE, bounce=.25, streak=.025, jitter=.05)
            ps.spawn(12, g, (0, 0, .32), life=.55, pal="steam", smoke="steam", smoke_at=1.0,
                     temp=.22, cool=.75, size=1.35, grow=1.25, alpha=.55, buoy=.18, spread=.55,
                     jitter=.32, drag=2.1)
            _ring(ps, g, .82, "ice", n=50, life=.34, inner=.22, temp=.82, size=1.25)
            return
        if kind == "crystal":
            self.flashes.append((now, .24, frozenset((cell,)), "shadow"))
            debris(ps, g + (0, 0, .3), (0, 0, .95), "shadow", 22, spread=1.0, life=.44, size=1.2)
            _ring(ps, g, .72, "shadow", n=44, life=.3, inner=.22, temp=.92, size=1.25)
            return
        if kind == "loot":
            self.flashes.append((now, .24, frozenset((cell,)), "brass"))
            debris(ps, g + (0, 0, .3), (0, 0, .9), "brass", 20, spread=.95, life=.42, size=1.15)
            _ring(ps, g, .68, "light", n=40, life=.28, inner=.24, temp=.94, size=1.2)
            return
        if kind == "bomb":
            return  # взрыв придёт отдельным событием explode
        if kind in ("banner", "ward"):
            debris(ps, g + (0, 0, .28), (0, 0, .8), "steel" if kind == "banner" else "ice", 18,
                   spread=.85, life=.4, size=1.15)
            _ring(ps, g, .66, "steel" if kind == "banner" else "ice", n=38, life=.28,
                  inner=.24, temp=.9, size=1.2)
            return
        if kind in ("bud", "spore"):
            pal = "nature" if kind == "bud" else "poison"
            debris(ps, g + (0, 0, .16), (0, 0, .58), pal, 14, spread=.7, life=.4, size=1.05)
            _ring(ps, g, .56, pal, n=30, life=.26, inner=.26, temp=.86, size=1.1)
            return
        if kind in ("bone", "grave"):
            debris(ps, g + (0, 0, .22), (0, 0, .65), "bone" if kind == "bone" else "stone", 14,
                   spread=.75, life=.4, size=1.05)
            ps.spawn(8, g, (0, 0, .3), life=.5, pal="fog", smoke="steam", smoke_at=1.0,
                     temp=.2, cool=.7, size=1.3, grow=1.1, alpha=.5, buoy=.15, spread=.35,
                     jitter=.2, drag=2.0)
            return
        debris(ps, g, (0, 0, .5), "dust", 10, spread=.5, life=.3, size=1.05)

    def explode(self, kind, cell, cells):
        now = self.view.clock
        cell = tuple(cell)
        ps = pixels(self.view)
        g = cell_point(cell, .05)
        hot = "poison" if kind == "spore" else "fire"
        _ring(ps, g, 1.36, hot, n=84, life=.4, inner=.52, temp=.84, size=1.35)
        _ring(ps, g, 1.02, "dust", n=56, life=.44, inner=.36, temp=.72, size=1.35)
        self.view.vfx.after(.06, lambda: _ring(ps, g, .9, "brass" if kind == "bomb" else "poison",
                                               n=44, life=.28, inner=.44, temp=.82, size=1.15))
        n = 22
        vel = ps.rng.normal(0, 1.0, (3, n))
        vel[2] = np.abs(vel[2]) * .8 + .85
        ps.spawn(n, g + np.array((0, 0, .12)), tuple(vel), life=.54,
                 temp=ps.rng.uniform(.52, .9, n), cool=1.5, grav=7.5, drag=1.3,
                 size=ps.rng.uniform(1.0, 1.5, n), pal=hot, smoke=None, land=BOUNCE, bounce=.25,
                 jitter=.16)
        earth(ps, g, 12)
        ps.spawn(12, g + np.array((0, 0, .22)), (0, 0, .62), life=.8, pal="fog", smoke="fog",
                 smoke_at=1.0, temp=.1, cool=.55, size=1.45, grow=1.35, spread=.7, jitter=.42,
                 alpha=.5, buoy=.25, drag=1.8)
        self.flashes.append((now, .36, frozenset(cells or (cell,)), "fire"))
        self.view.vfx.screen_fx(shake=4.5, flash=.10 if kind == "bomb" else .06,
                                flash_time=.16, flash_color=FIRE if kind == "bomb" else (150, 230, 110))

    def discharge(self, event):
        lines = [[tuple(p) for p in line] for line in (event.get("lines") or ()) if line]
        if not lines:
            return
        now = self.view.clock
        ps = pixels(self.view)
        cells = {p for line in lines for p in line}
        self.flashes.append((now, .36, frozenset(cells), "storm"))
        self.bolts.append((now, .42, lines))
        tips = []
        for line in lines:
            tips.extend((line[0], line[-1]))
        tips = list(dict.fromkeys(tips))

        def burst_tips():
            for cell in tips:
                _ring(ps, cell_point(cell, .05), .6, "storm", n=34, life=.28, inner=.3,
                      temp=.8, size=1.2)
            self.view.vfx.screen_fx(shake=2.4, flash=.07, flash_time=.14, flash_color=STORM)

        self.view.vfx.after(.03, burst_tips)

        def paint(t):
            for line in lines:
                if len(line) < 2:
                    continue
                pts = [cell_point(c, .05) for c in line]
                for seg, (a, z) in enumerate(zip(pts, pts[1:])):
                    d = z - a
                    dist = float(np.linalg.norm(d[:2])) or 1.0
                    side = np.array((-d[1], d[0], 0.0)) / dist
                    n = max(3, int(dist * 2.6))
                    for k in range(1, n):
                        u = k / n
                        base = a + d * u + np.array((0, 0, .52 + .12 * math.sin(math.pi * u)))
                        wob = (math.sin(t * 34 + k * 1.7 + line[0][0] + seg * 2.1) * .11
                               + ps.rng.normal(0, .025))
                        p = base + side * wob * max(.25, math.sin(math.pi * u))
                        if ps.rng.random() < .85:
                            ps.spawn(1, p, (-side[0] * .2, -side[1] * .2, .25), life=.075,
                                     pal="storm", smoke=None, temp=ps.rng.uniform(.66, .9),
                                     cool=.55, size=1.7, life_var=.2, jitter=.02)
                        if k % 2 == 0:
                            ps.spawn(1, p, (-side[0] * .2, -side[1] * .2, .25), life=.06,
                                     pal="storm", smoke=None, temp=1.0, cool=.25, size=1.3,
                                     life_var=.15, jitter=.012)
                        if ps.rng.random() < .35:
                            ps.spawn(1, p, (ps.rng.normal(0, .35), ps.rng.normal(0, .35),
                                            ps.rng.uniform(.1, .65)), life=.2, pal="storm",
                                     smoke=None, temp=.78, cool=1.35, size=1.05, spread=.3, grav=.9)

        samples(self.view, .34, paint, rate=34)

    def burst(self, event):
        cells = [tuple(p) for p in (event.get("cells") or ())]
        if not cells:
            return
        ps = pixels(self.view)
        subset = cells if len(cells) <= 10 else cells[::max(1, len(cells) // 10)]
        for c in subset:
            g = cell_point(c, .04)
            _ring(ps, g, .74, "dust", n=14, life=.26, inner=.32, temp=.7, size=1.1)
            if len(cells) <= 4:
                ps.spawn(5, g, (0, 0, .55), life=.34, pal="dust", smoke=None, temp=.66,
                         cool=.9, size=1.1, grow=.8, alpha=.65, spread=.5)

    # ---------- фоновые частицы ----------

    def ambient(self, o, view):
        now = view.clock
        dt = min(.06, max(0.0, now - self.last))
        self.last = now
        if dt <= 0 or not o.pieces:
            return
        ps = pixels(view)
        groups = {}
        for v in o.pieces:
            if getattr(v, "alive", False):
                groups.setdefault(v.kind, []).append(v)
        for kind, group in groups.items():
            spec = AMBIENT.get(kind)
            if not spec:
                continue
            pal, rate, z0, zspan, up = spec
            self.acc[kind] = self.acc.get(kind, 0.0) + dt * rate * len(group)
            while self.acc[kind] >= 1.0:
                self.acc[kind] -= 1.0
                v = group[int(ps.rng.integers(0, len(group)))]
                cx, cy = v.cell[0] + .5, v.cell[1] + .5
                x = cx + float(ps.rng.uniform(-.24, .24))
                y = cy + float(ps.rng.uniform(-.12, .12))
                z = z0 + float(ps.rng.uniform(0.0, zspan))
                if kind in ("rod", "bomb"):
                    x, y = cx + float(ps.rng.uniform(-.07, .07)), cy + float(ps.rng.uniform(-.04, .04))
                vel = (float(ps.rng.normal(0, .18)), float(ps.rng.normal(0, .1)),
                       up * float(ps.rng.uniform(.6, 1.25)))
                smoke = "steam" if kind in ("grave", "ice") else None
                ps.spawn(1, (x, y, z), vel, life=.45 if kind not in ("rod", "bomb") else .26,
                         pal=pal, smoke=smoke, smoke_at=1.0, temp=.9, cool=1.0, size=1.1,
                         buoy=.12 if kind not in ("rod", "bomb") else 0.0, drag=1.6,
                         grav=0.0 if kind not in ("rod", "bomb") else .5,
                         alpha=.85 if smoke is None else .55, life_var=.25)


def state(view):
    st = getattr(view, "grove_field_fx", None)
    if st is None:
        st = view.grove_field_fx = FieldFX(view)
    return st


def cue(view, event):
    """Обработать событие `grove_field` от поля боя."""
    if view is None or not event:
        return
    st = state(view)
    action = event.get("action")
    kind = event.get("piece") or event.get("kind") or ""
    if action == "place" and event.get("cell") is not None:
        st.place(kind, event["cell"])
    elif action == "move" and event.get("src") is not None and event.get("cell") is not None:
        st.move(kind, event["src"], event["cell"])
    elif action in ("break", "expire") and event.get("cell") is not None:
        st.break_piece(kind, event["cell"])
    elif action == "explode" and event.get("cell") is not None:
        st.explode(kind, event["cell"], event.get("cells"))
    elif action == "discharge":
        st.discharge(event)
    elif action == "burst":
        st.burst(event)


# ---------- отрисовка в общем порядке глубины ----------

def _slide_for(st, v, now):
    best = None
    for sl in st.slides:
        if sl[0] == v.kind and sl[2] == v.cell and sl[3] <= now < sl[3] + sl[4]:
            if best is None or sl[3] >= best[3]:
                best = sl
    return best


def _piece_screen(st, v, now):
    sl = _slide_for(st, v, now)
    if sl is None:
        return P.cell_screen(v.cell), P.scale_at(v.cell[1] + .5)
    x0, y0 = P.cell_screen(sl[1])
    x1, y1 = P.cell_screen(sl[2])
    k = (now - sl[3]) / sl[4]
    k = max(0.0, min(1.0, k))
    k = k * k * (3 - 2 * k)
    depth = P.scale_at((sl[1][1] + .5) * (1 - k) + (sl[2][1] + .5) * k)
    return (x0 + (x1 - x0) * k, y0 + (y1 - y0) * k), depth


def _draw_flashes(surf, view, st, now):
    for t0, dur, cells, pal in st.flashes:
        k = (now - t0) / dur
        if not (0 <= k < 1):
            continue
        color = {"fire": FIRE, "ice": COLD, "storm": STORM, "dust": (236, 220, 180),
                 "shadow": THREAD, "brass": SUN}.get(pal, COLD)
        fade = 1.0 - k
        for cell in cells:
            x, y = view.cam(P.cell_screen(tuple(cell)))
            w = (26 + 26 * k) * (0.6 + 0.4 * fade)
            h = w * 0.48
            rect = pygame.Rect(round(x - w / 2), round(y - h / 2), round(w), round(h))
            outer = rect.inflate(4, 4)
            if fade > .35:
                pygame.draw.ellipse(surf, INK, outer, 4)
            pygame.draw.ellipse(surf, color, rect, 3 if fade > .25 else 2)
            if k < .5:
                inner = rect.inflate(-round(w * .28), -round(h * .28))
                if inner.w > 4 and inner.h > 3:
                    pygame.draw.ellipse(surf, tuple(min(255, c + 40) for c in color), inner, 2)


def _draw_item(surf, view, battle, v, now, st):
    kind = v.kind
    cell = v.cell
    (px, py), depth = _piece_screen(st, v, now)
    x, y = view.cam((px, py))
    x, y = round(x), round(y)
    img = _image_for(kind, cell)
    if img is None:
        return
    scale = depth * 1.12
    img = _scale(view, img, scale)
    phase = (abs(int(v.id)) % 17) * .137

    # появление: спрайт «вырастает» с лёгким перелётом
    pop = st.pops.get((kind, cell))
    if pop is not None:
        age = now - pop
        if 0 <= age < .32:
            q = min(1.0, age / .26)
            k = 0.5 + 0.5 * (1 - (1 - q) ** 2) + 0.07 * math.sin(math.pi * q)
            img = pygame.transform.scale(
                img, (max(1, round(img.get_width() * k)), max(1, round(img.get_height() * k))))
        else:
            st.pops.pop((kind, cell), None)

    bob = 0.0
    if kind in BOB:
        bob = math.sin(now * 2.1 + phase) * BOB[kind] * scale
    if kind == "banner":
        img = _wave_flag(img, now + phase)

    w, h = img.get_size()
    top = y - h + 6 * scale - bob

    glow = GLOW.get(kind)
    if glow:
        col, rad, power = glow
        pulse = .72 + .28 * math.sin(now * 2.3 + phase)
        if kind == "bomb":
            urgent = getattr(v, "due", 0) <= battle.turn
            pulse *= (.65 + .35 * math.sin(now * (9.0 if urgent else 5.0) + phase))
        if kind == "rod":
            gx, gy = x, top + h * .24
        elif kind in ("ice", "grave", "bone", "banner"):
            gx, gy = x, top + h * .56
        else:
            gx, gy = x, top + h * .46
        _glow(surf, (gx, gy), max(10, round(rad * max(.65, depth))), col, power * pulse)

    _shadow(surf, x, y + 4 * scale, max(18, round(w * .6)), max(7, round(w * .21)))
    surf.blit(img, (round(x - w / 2), round(top)))

    # искра на фитиле бомбы
    if kind == "bomb":
        fx0, fy0 = x - w / 2 + w * .64, top + h * .15
        flick = int(now * 17 + phase * 11) % 4
        step = max(1, round(1.6 * depth))
        sx = fx0 + (0, step, -step, 0)[flick]
        sy = fy0 - (step * 2, step, 0, step)[flick]
        r = max(1, round(2.1 * depth))
        pygame.draw.rect(surf, INK, (round(sx - r - 1), round(sy - r - 1), r * 2 + 2, r * 2 + 2))
        pygame.draw.rect(surf, SUN if flick % 2 else FIRE, (round(sx - r), round(sy - r), r * 2, r * 2))
        if flick in (0, 2):
            pygame.draw.rect(surf, (255, 250, 224), (round(sx), round(sy - r), max(1, r), max(1, r)))

    # разряд на острие громоотвода
    if kind == "rod":
        tipx, tipy = x, top + h * .15
        beat = (now * 1.6 + phase) % 1.0
        if beat < .42:
            p = max(1, round(2.0 * depth))
            col = (255, 255, 255) if beat < .18 else STORM
            pygame.draw.rect(surf, col, (round(tipx - p), round(tipy - p * 3), p * 2, p * 2))
            pygame.draw.rect(surf, COLD, (round(tipx - p), round(tipy - p), p * 2, p * 2))

    # блики на глыбе льда
    if kind == "ice":
        for i in range(2):
            ph = (now * 1.05 + phase + i * .47) % 1.0
            if ph < .30:
                gx = x - w / 2 + w * (.30 + .36 * ((abs(int(v.id)) + i * 3) % 5) / 4)
                gy = top + h * (.34 + .30 * ((abs(int(v.id)) + i * 2) % 4) / 3)
                q = ph / .30
                r = max(1, round(2.2 * math.sin(math.pi * q) * depth))
                pygame.draw.rect(surf, (236, 252, 255), (round(gx - r), round(gy), r * 2 + 1, 1))
                pygame.draw.rect(surf, (236, 252, 255), (round(gx), round(gy - r), 1, r * 2 + 1))

    # счётчик ходов до срабатывания
    if kind in BADGE and getattr(v, "due", None) is not None:
        n = max(1, v.due - battle.turn + 1)
        urgent = v.due <= battle.turn
        col = FIRE if urgent else SUN
        bx = round(x + w * .37)
        by = round(top + h * .22)
        r = max(9, round(10 * max(.85, depth)))
        rect = pygame.Rect(bx - r, by - r, r * 2, r * 2)
        pygame.draw.rect(surf, INK, rect.inflate(4, 4), border_radius=5)
        pygame.draw.rect(surf, (34, 25, 33), rect, border_radius=4)
        pygame.draw.rect(surf, col, rect, 2, border_radius=4)
        T.text(surf, str(n), (bx, by), max(12, round(14 * max(.85, depth))), col, True, True)


def world_items(view, battle, opposition):
    """Элементы для общего порядка глубины: вспышки на земле и спрайты предметов."""
    st = state(view)
    now = view.clock
    st.ambient(opposition, view)
    if st.flashes:
        st.flashes[:] = [f for f in st.flashes if now < f[0] + f[1]]
    if st.bolts:
        st.bolts[:] = [b for b in st.bolts if now < b[0] + b[1]]
    if st.slides:
        st.slides[:] = [sl for sl in st.slides if now < sl[3] + sl[4]]
    if st.pops:
        for key, t0 in list(st.pops.items()):
            if now - t0 >= .5:
                st.pops.pop(key, None)
    items = []
    if st.flashes:
        items.append((-99999.0, 0, "pix", (_draw_flashes, (view, st, now))))
    for v in opposition.pieces:
        if not getattr(v, "alive", False):
            continue
        (px, py), _depth = _piece_screen(st, v, now)
        items.append((py, 1, "pix", (_draw_item, (view, battle, v, now, st))))
    return items


# ---------- нити, дуги и предпросмотр ----------

def _poly_point(pts, u):
    if len(pts) == 1:
        return pts[0]
    total = 0.0
    lens = []
    for p, q in zip(pts, pts[1:]):
        d = math.hypot(q[0] - p[0], q[1] - p[1])
        lens.append(d)
        total += d
    if total <= 1e-6:
        return pts[0]
    want = max(0.0, min(1.0, u)) * total
    run = 0.0
    for (p, q), d in zip(zip(pts, pts[1:]), lens):
        if run + d >= want or d <= 1e-6:
            k = 0.0 if d <= 1e-6 else (want - run) / d
            return p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k
        run += d
    return pts[-1]


def thread(s, surf, a, z, color, path=None):
    """Нить/дуга между клетками в экранном слое: тёмный контур, цвет и бегущие искры."""
    view = s.view
    t = view.clock
    cells = [tuple(p) for p in (path if path else (a, z))]
    pts = [tuple(map(round, view.cam(P.cell_screen(p)))) for p in cells]
    if len(pts) < 2:
        return
    seed = abs(cells[0][0] * 7 + cells[0][1] * 13)
    if color == COLD:
        # электрическая дуга: ломаная с дрожащими изломами и бегущими светлыми точками
        jag = []
        for i, (p, q) in enumerate(zip(pts, pts[1:])):
            dx, dy = q[0] - p[0], q[1] - p[1]
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length, dx / length
            steps = max(2, int(length // 15))
            for k in range(steps):
                u = k / steps
                if k == 0:
                    off = 0.0
                else:
                    ph = t * 9.5 + i * 1.9 + k * 2.3 + seed * .07
                    off = (math.sin(ph) * .62 + math.sin(ph * 2.1 + 1.3) * .38) * min(4.2, length * .055)
                jag.append((round(p[0] + dx * u + nx * off), round(p[1] + dy * u + ny * off)))
        jag.append(pts[-1])
        pygame.draw.lines(surf, INK, False, jag, 5)
        pygame.draw.lines(surf, (112, 164, 232), False, jag, 3)
        for k in range(3):
            u = (t * .62 + k / 3.0 + seed * .09) % 1.0
            px, py = _poly_point(jag, u)
            pygame.draw.rect(surf, STORM, (round(px) - 2, round(py) - 2, 4, 4))
            pygame.draw.rect(surf, (250, 253, 255), (round(px) - 1, round(py) - 1, 2, 2))
    elif color == FIRE:
        pygame.draw.line(surf, INK, pts[0], pts[-1], 5)
        pygame.draw.line(surf, (166, 74, 44), pts[0], pts[-1], 3)
        for k in range(2):
            u = (t * .9 + k * .5 + seed * .07) % 1.0
            px, py = _poly_point(pts, u)
            pygame.draw.rect(surf, SUN, (round(px) - 2, round(py) - 2, 4, 4))
            pygame.draw.rect(surf, FIRE, (round(px) - 1, round(py) - 1, 2, 2))
    else:
        pygame.draw.lines(surf, INK, False, pts, 5)
        pygame.draw.lines(surf, color, False, pts, 3)
        n = 0
        for p, q in zip(pts, pts[1:]):
            length = math.hypot(q[0] - p[0], q[1] - p[1])
            n += max(1, int(length // 26))
        for k in range(max(1, n)):
            u = (t * .7 + k / max(1, n) + seed * .07) % 1.0
            px, py = _poly_point(pts, u)
            pygame.draw.rect(surf, (255, 246, 204), (round(px) - 1, round(py) - 1, 3, 3))


def _jagged_bolt(pts, t, seed, spread):
    jag = []
    seg = 0
    for a, z in zip(pts, pts[1:]):
        dx, dy = z[0] - a[0], z[1] - a[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        steps = max(2, int(length // 12))
        for j in range(steps):
            u = j / steps
            if j == 0:
                off = 0.0
            else:
                ph = t * 36.0 + j * 2.7 + seg * 1.9 + seed
                off = (math.sin(ph) * .62 + math.sin(ph * 2.3 + .8) * .38) * min(spread, length * .12)
            jag.append((round(a[0] + dx * u + nx * off), round(a[1] + dy * u + ny * off)))
        seg += 1
    jag.append(pts[-1])
    return jag


def draw_bolts(s, surf):
    """Разряды громоотводов: яркая ломаная молния поверх поля, гаснущая за 0.4 с."""
    view = s.view
    t = view.clock
    st = getattr(view, "grove_field_fx", None)
    if st is None or not st.bolts:
        return
    for t0, dur, lines in st.bolts:
        k = (t - t0) / dur
        if not (0 <= k < 1):
            continue
        fade = 1.0 - k
        for li, line in enumerate(lines):
            if len(line) < 2:
                continue
            pts = [tuple(map(round, view.cam(P.cell_screen(c)))) for c in line]
            jag = _jagged_bolt(pts, t, line[0][0] * 3 + li * 1.7, 7.5)
            pygame.draw.lines(surf, INK, False, jag, max(3, round(7 * fade)))
            pygame.draw.lines(surf, (78, 142, 255), False, jag, max(2, round(4 * fade)))
            if k < .62:
                pygame.draw.lines(surf, (240, 250, 255), False, jag, max(1, round(2 * fade)))
                # короткие боковые ветви
                for bi in range(2):
                    idx = (len(jag) * (bi + 1)) // 3
                    if 0 < idx < len(jag):
                        bx, by = jag[idx]
                        ang = t * 5.0 + bi * 2.4 + li
                        ex = bx + math.cos(ang) * 16 * fade
                        ey = by + math.sin(ang) * 12 * fade
                        mx = (bx + ex) / 2 + math.sin(t * 30 + bi) * 4
                        my = (by + ey) / 2 + math.cos(t * 27 + bi) * 4
                        pygame.draw.lines(surf, (128, 180, 255), False,
                                          [(bx, by), (round(mx), round(my)), (round(ex), round(ey))], 2)
            for tip in (pts[0], pts[-1]):
                _glow(surf, tip, 34, (120, 185, 255), .9 * fade)


def ghost(s, surf, cell, kind):
    """Полупрозрачный предмет в клетке предпросмотра сдвига/цели."""
    view = s.view
    depth = P.scale_at(cell[1] + .5)
    img = _image_for(kind, tuple(cell))
    if img is None:
        return
    x, y = view.cam(P.cell_screen(tuple(cell)))
    x, y = round(x), round(y)
    img = _scale(view, img, depth).copy()
    img.set_alpha(150)
    w, h = img.get_size()
    _shadow(surf, x, y + 4 * depth, max(18, round(w * .56)), max(7, round(w * .2)))
    pygame.draw.ellipse(surf, INK, (round(x - w * .44) - 1, round(y - 4) - 1,
                                    round(w * .88) + 2, max(8, round(w * .26)) + 2), 3)
    pygame.draw.ellipse(surf, SUN, (round(x - w * .44), round(y - 4),
                                    round(w * .88), max(8, round(w * .26))), 2)
    surf.blit(img, (round(x - w / 2), round(y - h + 6 * depth)))
