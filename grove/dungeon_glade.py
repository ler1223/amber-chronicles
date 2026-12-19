"""Отрисовка первого биома подземелий — «Лесная поляна».

Вместо каменных стен и пустого фона вся карта 21×18 и пространство за её пределами
заполнены травой, полянами, лесной подстилкой, деревьями, кустами, камнями и цветами.
Проходимые клетки читаются как светлые поляны, непроходимые — как тёмная чаща.
Сетка, двери, сундуки и выход рисуются поверх той же травы; камера Q/E вращает плитки.
"""
import math
import random
from functools import lru_cache
from pathlib import Path

import numpy as np
import pygame as pg

from ui import projection as P, theme as T
from .dungeon_tiles import TILE_STEP, additive_glow, local_offset, mix, prop, _surface

_ENV_DIR = Path(__file__).resolve().parents[1] / "assets" / "sprites" / "env"

GLADE_CLEAR = {"base": (66, 100, 58), "seam": (34, 55, 38), "hi": (93, 126, 69), "lo": (49, 79, 49)}
GLADE_FOREST = {"base": (39, 64, 44), "seam": (20, 35, 28), "hi": (50, 75, 48), "lo": (27, 47, 36)}
GLADE_OUTER = {"base": (34, 57, 41), "seam": (17, 31, 26), "hi": (44, 67, 45), "lo": (24, 42, 33)}
FLOWERS = ((238, 226, 142), (238, 242, 222), (184, 202, 242), (228, 172, 198), (244, 206, 110))

PROP_FILES = {"tree": "grass_tree", "bush": "grass_bush", "rock": "grass_rock",
              "log": "grass_log", "mushroom": "moss_mushroom"}


def _h(*v):
    """Детерминированный хэш 0..1 — одинаковый лес при каждом кадре и повороте."""
    x = 0
    for k in v:
        x = (x * 1103515245 + int(k) * 2654435761 + 12345) & 0xFFFFFFFF
    x ^= x >> 13
    x = (x * 0x5bd1e995) & 0xFFFFFFFF
    return (x ^ (x >> 15)) / 0xFFFFFFFF


def _q(v):
    return round(v * 20) / 20.0


def _pt(ax, ay, w, a, dx, dy, z=0.0):
    ox, oy = local_offset(dx, dy, z, w, a)
    return (round(ax + ox), round(ay + oy))


def _edge_light(surf, pts, base):
    cy = sum(p[1] for p in pts) / len(pts)
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        mid = (p[1] + q[1]) / 2
        col = tuple(max(0, min(255, c + (20 if mid < cy else -16))) for c in base)
        pg.draw.line(surf, col, p, q, 1)


def _blades(surf, ax, ay, w, a, rng, pal, count):
    for _ in range(count):
        u, v = rng.uniform(-.35, .35), rng.uniform(-.35, .35)
        if abs(u) + abs(v) > .43:
            continue
        ang = rng.uniform(0, math.tau)
        ln = rng.uniform(.035, .075)
        p0 = _pt(ax, ay, w, a, u, v)
        p1 = _pt(ax, ay, w, a, u + math.cos(ang) * ln, v + math.sin(ang) * ln * .8)
        col = pal["hi"] if rng.random() < .55 else pal["lo"]
        pg.draw.line(surf, col, p0, p1, 1)


def _flowers(surf, ax, ay, w, a, rng, count=3):
    for _ in range(count):
        u, v = rng.uniform(-.3, .3), rng.uniform(-.3, .3)
        if abs(u) + abs(v) > .38:
            continue
        x, y = _pt(ax, ay, w, a, u, v)
        col = rng.choice(FLOWERS)
        r = max(1, round(w * rng.uniform(.011, .017)))
        pg.draw.circle(surf, col, (x, y), r)
        if r >= 2:
            pg.draw.circle(surf, tuple(max(0, c - 55) for c in col), (x + 1, y + 1), 1)


def _leaves(surf, ax, ay, w, a, rng, pal, count):
    for _ in range(count):
        u, v = rng.uniform(-.34, .34), rng.uniform(-.34, .34)
        if abs(u) + abs(v) > .42:
            continue
        ang = rng.uniform(0, math.tau)
        ln = rng.uniform(.035, .065)
        tip = _pt(ax, ay, w, a, u + math.cos(ang) * ln, v + math.sin(ang) * ln)
        b1 = _pt(ax, ay, w, a, u - math.sin(ang) * ln * .38, v + math.cos(ang) * ln * .38)
        b2 = _pt(ax, ay, w, a, u + math.sin(ang) * ln * .38, v - math.cos(ang) * ln * .38)
        col = rng.choice((pal["lo"], pal["hi"], (78, 98, 58)))
        pg.draw.polygon(surf, col, (tip, b1, b2))


def _draw_ground(surf, ax, ay, w, a, rng, variant, kind):
    clear = kind == "floor" or kind in ("door", "chest_gold", "chest_heal", "exit_open", "exit_closed")
    pal = GLADE_CLEAR if clear else GLADE_FOREST if kind == "forest" else GLADE_OUTER
    outer = [_pt(ax, ay, w, a, dx, dy) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    inset = .46 if clear else .475
    inner = [_pt(ax, ay, w, a, dx * inset, dy * inset) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    pg.draw.polygon(surf, pal["seam"], outer)
    pg.draw.polygon(surf, pal["base"], inner)
    if not clear:
        # тёмные и светлые пятна мха/подстилки на лесной подушке
        for _ in range(3):
            u, v = rng.uniform(-.26, .26), rng.uniform(-.26, .26)
            if abs(u) + abs(v) > .34:
                continue
            x, y = _pt(ax, ay, w, a, u, v)
            r = max(2, round(w * rng.uniform(.04, .08)))
            col = pal["lo"] if rng.random() < .55 else (44, 69, 46)
            pg.draw.ellipse(surf, col, (x - r, y - max(1, r // 2), r * 2, max(2, r)))
        _leaves(surf, ax, ay, w, a, rng, pal, 4)
        _blades(surf, ax, ay, w, a, rng, pal, 3)
        if kind == "outer" and variant % 5 == 0:
            _flowers(surf, ax, ay, w, a, rng, 1)
    else:
        _edge_light(surf, inner, pal["base"])
        for _ in range(9):
            u, v = rng.uniform(-.32, .32), rng.uniform(-.32, .32)
            if abs(u) + abs(v) > .4:
                continue
            x, y = _pt(ax, ay, w, a, u, v)
            shade = pal["hi"] if rng.random() < .55 else pal["lo"]
            if variant % 3 == 0:
                r = max(1, round(w * rng.uniform(.008, .015)))
                pg.draw.ellipse(surf, shade, (x - r, y - 1, r * 2, max(2, r)))
        _blades(surf, ax, ay, w, a, rng, pal, 6)
        if variant % 4 in (0, 2):
            _flowers(surf, ax, ay, w, a, rng, 2 + variant % 2)
        if variant % 7 == 5:
            _leaves(surf, ax, ay, w, a, rng, pal, 3)


def _draw_glade_door(surf, ax, ay, w, a, rng):
    """Живые лесные врата: два сплетённых дерева-арки, светящаяся завеса и руна."""
    cx, cy = _pt(ax, ay, w, a, 0, .07)
    base = cy + round(w * .04)
    top = cy - round(w * .96)
    spring = cy - round(w * .36)
    h = max(8, base - top)
    pg.draw.ellipse(surf, (27, 43, 32), (cx - int(w * .43), cy - int(w * .07), int(w * .86), int(w * .23)))

    # Светящаяся завеса в проёме между стволами (без деревянных створок).
    arch = [(cx - round(w * .215), base - round(w * .03)), (cx + round(w * .215), base - round(w * .03)),
            (cx + round(w * .215), spring)]
    for i in range(1, 10):
        th = math.pi * i / 10
        arch.append((cx + round(math.cos(th) * w * .215), spring - round(math.sin(th) * w * .40)))
    arch.append((cx - round(w * .215), spring))
    pg.draw.polygon(surf, (17, 38, 35), arch)
    inner = [(cx - round(w * .17), base - round(w * .06)), (cx + round(w * .17), base - round(w * .06)),
             (cx + round(w * .17), spring + round(w * .02))]
    for i in range(1, 10):
        th = math.pi * i / 10
        inner.append((cx + round(math.cos(th) * w * .17), spring + round(w * .02) - round(math.sin(th) * w * .33)))
    inner.append((cx - round(w * .17), spring + round(w * .02)))
    pg.draw.polygon(surf, (31, 75, 65), inner)
    # вертикальные лучи и мягкое ядро завесы
    for dx, col in ((-.10, (45, 100, 82)), (-.045, (66, 128, 99)), (.05, (55, 113, 89)), (.115, (38, 87, 74))):
        x = cx + round(w * dx)
        pg.draw.line(surf, col, (x, spring - round(w * .16)), (x, base - round(w * .07)), 2)
    pg.draw.ellipse(surf, (48, 106, 86), (cx - round(w * .11), spring - round(w * .19), round(w * .22), round(w * .46)))
    pg.draw.ellipse(surf, (82, 142, 106), (cx - round(w * .06), spring - round(w * .10), round(w * .12), round(w * .33)))
    # золотая руна-печать
    r = max(6, round(w * .105))
    ry = spring + round(w * .075)
    diamond = [(cx, ry - r), (cx + r, ry), (cx, ry + r), (cx - r, ry)]
    pg.draw.polygon(surf, (178, 142, 72), diamond)
    pg.draw.lines(surf, (255, 232, 168), True, diamond, 2)
    pg.draw.circle(surf, (255, 247, 208), (cx, ry), max(2, round(w * .025)))
    for i in range(4):
        th = i * math.pi / 2 + math.pi / 4
        pg.draw.line(surf, (250, 219, 146), (cx + round(math.cos(th) * w * .045), ry + round(math.sin(th) * w * .045)),
                     (cx + round(math.cos(th) * r * .82), ry + round(math.sin(th) * w * .105 * .82)), 1)
    # статичные искры у завесы
    for k in range(5):
        sx = cx + round(w * rng.uniform(-.18, .18))
        sy = spring - round(w * rng.uniform(-.22, .30))
        pg.draw.circle(surf, rng.choice(((255, 224, 148), (156, 236, 186), (236, 244, 206))), (sx, sy), 2)

    # Задняя листва и крона над аркой.
    leaves = [(-.38, .24), (-.30, .08), (-.16, .00), (.02, -.02), (.19, .02), (.32, .10), (.39, .26),
              (-.43, .42), (.43, .44), (-.26, .45), (.27, .46)]
    greens = ((58, 98, 60), (78, 121, 70), (45, 80, 55), (96, 136, 76), (68, 110, 65))
    for i, (dx, up) in enumerate(leaves):
        lx = cx + round(w * dx)
        ly = top + round(h * up) + round(w * .04)
        rad = max(3, round(w * rng.uniform(.055, .085)))
        pg.draw.circle(surf, (26, 46, 33), (lx + 1, ly + 1), rad + 1)
        pg.draw.circle(surf, rng.choice(greens), (lx, ly), rad)
        pg.draw.circle(surf, rng.choice(greens), (lx - rad // 3, ly - rad // 3), max(2, rad * 2 // 3))

    def branch(points, widths):
        pts = [(int(x), int(y)) for x, y in points]
        for k, (p0, p1) in enumerate(zip(pts, pts[1:])):
            wd = max(2, round(w * widths[min(k, len(widths) - 1)]))
            pg.draw.line(surf, (37, 27, 22), p0, p1, wd + 2)
            pg.draw.circle(surf, (37, 27, 22), p0, (wd + 2) // 2)
            pg.draw.line(surf, (83, 59, 41), p0, p1, wd)
            pg.draw.circle(surf, (83, 59, 41), p0, wd // 2)
            pg.draw.line(surf, (121, 90, 60), (p0[0] - 1, p0[1] - 1), (p1[0] - 1, p1[1] - 1), max(1, wd // 4))

    # Корни у подножия.
    for side in (-1, 1):
        bx = cx + side * round(w * .33)
        for dx, dy in ((-.14, .02), (-.07, .05), (.04, .05), (.12, .02)):
            ex = bx + side * round(w * dx)
            ey = base + round(w * dy)
            pg.draw.line(surf, (38, 27, 21), (bx, base - 4), (ex, ey), 3)
            pg.draw.line(surf, (91, 65, 44), (bx, base - 5), (ex, ey - 1), 2)

    # Два ствола-ветви, сходящиеся в арку над завесой.
    left_pts = [(cx - w * .34, base), (cx - w * .35, base - h * .24), (cx - w * .30, base - h * .48),
                (cx - w * .345, spring + h * .14), (cx - w * .30, top + h * .13), (cx - w * .19, top + h * .04),
                (cx - w * .05, top + h * .015), (cx, top + h * .01)]
    right_pts = [(cx + w * .34, base), (cx + w * .35, base - h * .24), (cx + w * .30, base - h * .48),
                 (cx + w * .345, spring + h * .14), (cx + w * .30, top + h * .13), (cx + w * .19, top + h * .04),
                 (cx + w * .05, top + h * .015), (cx, top + h * .01)]
    widths = (.12, .115, .105, .098, .088, .078, .066)
    branch(left_pts, widths)
    branch(right_pts, widths)
    # кора: светлые прожилки и мох на стволах
    for side, pts in ((-1, left_pts), (1, right_pts)):
        for k in range(1, 5):
            x0, y0 = pts[k]
            pg.draw.line(surf, (112, 84, 57), (x0 - side * 2, y0 + 3), (x0 - side * 3, y0 + 10), 1)
        for k in (2, 4):
            mx, my = pts[k]
            pg.draw.ellipse(surf, (64, 102, 62), (int(mx) - side * 4 - 3, int(my) - 1, 8, 4))
    # лиственные пряди поверх стволов и свисающие лозы
    for dx, up, col in ((-.36, .30, greens[0]), (-.28, .15, greens[1]), (-.18, .05, greens[3]),
                        (.35, .28, greens[1]), (.27, .16, greens[4]), (.17, .06, greens[0]),
                        (-.015, .018, greens[3])):
        lx, ly = cx + round(w * dx), top + round(h * up)
        pg.draw.circle(surf, col, (lx, ly), max(3, round(w * .045)))
    for side in (-1, 1):
        vx = cx + side * round(w * .285)
        vy = spring - round(w * .05)
        for k in range(3):
            ex = vx + side * round(w * (0.02 + .025 * k))
            ey = vy + round(w * (.10 + .07 * k))
            pg.draw.line(surf, (47, 82, 55), (vx, vy), (ex, ey), 1)
            pg.draw.circle(surf, rng.choice(greens), (ex, ey), 2)


def _draw_glade_chest(surf, ax, ay, w, a, rng, kind, base=None):
    cx, cy = _pt(ax, ay, w, a, 0, .06)
    col = (244, 201, 96) if kind == "chest_gold" else (122, 224, 144)
    pg.draw.ellipse(surf, (32, 47, 34), (cx - round(w * .28), cy - round(w * .03), round(w * .56), round(w * .18)))
    glow = mix(base or GLADE_CLEAR["base"], col, .24)
    pg.draw.ellipse(surf, glow, (cx - round(w * .31), cy - round(w * .10), round(w * .62), round(w * .25)))
    h = max(14, round(w * .44))
    img = prop("obj_chest", h)
    surf.blit(img, img.get_rect(midbottom=(cx + round(w * .02), cy + round(w * .07))))
    for dx, dy in ((-.27, -.20), (.25, -.24), (.18, -.36)):
        x, y = _pt(ax, ay, w, a, dx, dy)
        pg.draw.circle(surf, col, (x, y), max(1, round(w * .016)))
        pg.draw.circle(surf, (255, 252, 232), (x, y), 1)


def _draw_glade_exit(surf, ax, ay, w, a, rng, opened, base=None):
    color = (92, 242, 214) if opened else (226, 174, 86)
    dark = mix(base or GLADE_CLEAR["base"], color, .38)
    light = mix(color, (255, 255, 255), .36)

    def ring(radius, col, width=1):
        pts = [_pt(ax, ay, w, a, math.cos(i * 6.283185 / 28) * radius, math.sin(i * 6.283185 / 28) * radius)
               for i in range(28)]
        if width > 1:
            pg.draw.polygon(surf, dark, pts)
            pg.draw.lines(surf, col, True, pts, width)
            pg.draw.lines(surf, light, True, pts, 1)
        else:
            pg.draw.lines(surf, col, True, pts, width)

    ring(.34, color, 2)
    ring(.21, color, 1)
    for i in range(4):
        th = i * 1.570796 + .785
        p = _pt(ax, ay, w, a, math.cos(th) * .34, math.sin(th) * .34)
        q = _pt(ax, ay, w, a, math.cos(th) * .21, math.sin(th) * .21)
        pg.draw.line(surf, light, p, q, 2)
    diamond = [_pt(ax, ay, w, a, 0, -.12), _pt(ax, ay, w, a, .12, 0),
               _pt(ax, ay, w, a, 0, .12), _pt(ax, ay, w, a, -.12, 0)]
    pg.draw.polygon(surf, color, diamond)
    pg.draw.lines(surf, light, True, diamond, 1)
    pg.draw.circle(surf, (250, 255, 248), diamond[0], 1)
    # полевые цветы по краю круга
    for i in range(6):
        th = i * math.tau / 6 + .3
        x, y = _pt(ax, ay, w, a, math.cos(th) * .39, math.sin(th) * .39)
        pg.draw.circle(surf, FLOWERS[i % len(FLOWERS)], (x, y), 2)


@lru_cache(maxsize=3200)
def glade_tile(kind, variant, width, bucket=0):
    """Клетка поляны/чащи или специальная клетка (дверь, сундук, выход): (surface, ax, ay)."""
    a = bucket * TILE_STEP
    w = int(width)
    rng = random.Random(variant * 977 + 31 + sum(map(ord, kind)) * 17)
    corners = [local_offset(dx, dy, 0, w, a) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    pts = list(corners)
    if kind == "door":
        pts += [(-.44 * w, -1.02 * w), (.44 * w, -1.02 * w), (-.5 * w, .28 * w), (.5 * w, .28 * w)]
    elif kind.startswith("chest"):
        pts += [(-.38 * w, -.44 * w), (.38 * w, -.44 * w)]
    elif kind.startswith("exit"):
        pts += [(-.4 * w, -.34 * w), (.4 * w, -.34 * w)]
    surf, ax, ay = _surface(pts)
    _draw_ground(surf, ax, ay, w, a, rng, variant, kind)
    if kind == "door":
        _draw_glade_door(surf, ax, ay, w, a, rng)
    elif kind.startswith("chest"):
        _draw_glade_chest(surf, ax, ay, w, a, rng, kind)
    elif kind.startswith("exit"):
        _draw_glade_exit(surf, ax, ay, w, a, rng, kind == "exit_open")
    return surf, ax, ay


@lru_cache(maxsize=512)
def glade_prop(kind, height, flip=0):
    path = _ENV_DIR / (PROP_FILES[kind] + ".png")
    img = pg.image.load(str(path))
    try:
        img = img.convert_alpha()
    except pg.error:
        pass
    height = max(6, int(height))
    width = max(2, round(height * img.get_width() / max(1, img.get_height())))
    img = pg.transform.scale(img, (width, height))
    if flip:
        img = pg.transform.flip(img, True, False)
    return img


def glade_prop_spec(cx, cy, gw, gh, seed, passable):
    """Что поставить на клетке: (вид, высота в клетках, зеркало) или None."""
    flip = int(_h(cx, cy, seed, 43) < .5)
    r = _h(cx, cy, seed, 41)
    r2 = _h(cx, cy, seed, 47)
    if 0 <= cx < gw and 0 <= cy < gh:
        if (cx, cy) in passable:
            return None
        edge = any((cx + dx, cy + dy) in passable for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)
        if edge:
            # у самой поляны — только низкий подлесок, чтобы не прятать клетки и героя
            if r < .42:
                return ("bush", _q(.46 + .28 * r2), flip)
            if r < .64:
                return ("rock", _q(.38 + .22 * r2), flip)
            if r < .76:
                return ("log", _q(.34 + .16 * r2), flip)
            if r < .86:
                return ("mushroom", _q(.34 + .18 * r2), flip)
            return None
        if r < .58:
            return ("tree", _q(1.55 + .55 * r2), flip)
        if r < .80:
            return ("bush", _q(.58 + .34 * r2), flip)
        if r < .92:
            return ("rock", _q(.45 + .24 * r2), flip)
        if r < .97:
            return ("mushroom", _q(.38 + .22 * r2), flip)
        return None
    # за пределами доски — бесконечный лес вокруг полян
    if r < .50:
        return ("tree", _q(1.45 + .75 * r2), flip)
    if r < .66:
        return ("bush", _q(.55 + .35 * r2), flip)
    if r < .78:
        return ("rock", _q(.40 + .25 * r2), flip)
    if r < .84:
        return ("log", _q(.35 + .20 * r2), flip)
    if r < .88:
        return ("mushroom", _q(.34 + .20 * r2), flip)
    return None


def _visible_cell_bounds(W, H, margin=3):
    pts = [P.unproject(0, 0), P.unproject(W, 0), P.unproject(0, H), P.unproject(W, H)]
    pts = [p for p in pts if p is not None]
    if not pts:
        return -4, 24, -4, 21
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (math.floor(min(xs)) - margin, math.ceil(max(xs)) + margin,
            math.floor(min(ys)) - margin, math.ceil(max(ys)) + margin)


def render_glade_static(surf, screen):
    """Статичная поляна: фон, клетки, деревья и метки. Рисуется в логическом разрешении и кешируется."""
    b, f = screen.b, screen.b.floor
    W, H = surf.get_size()
    w = int(round(screen.width))
    bucket = round(screen.yaw / TILE_STEP) % 48
    seed = b.journey.seed
    gw, gh = b.c.grid.w, b.c.grid.h
    surf.blit(glade_background(W, H), (0, 0))
    passable = {p for p, cell in b.c.grid.cells.items() if cell.passable}
    min_x, max_x, min_y, max_y = _visible_cell_bounds(W, H, margin=3)
    cells = []
    for cy in range(min_y, max_y + 1):
        for cx in range(min_x, max_x + 1):
            x, y = P.cell_screen((cx, cy))
            if x < -w or x > W + w or y < -w * 2.3 or y > H + w * .6:
                continue
            cells.append((y, cx, cy, x))
    cells.sort(key=lambda item: (item[0], item[1]))

    seen = b.seen
    for y, cx, cy, x in cells:
        p = (cx, cy)
        if 0 <= cx < gw and 0 <= cy < gh:
            if p in passable:
                if p in seen and p in f.doors:
                    kind, variant = "door", int(_h(cx, cy, seed, 7) * 4)
                elif p in seen and p in f.chests:
                    kind = "chest_gold" if f.chests[p] == "gold" else "chest_heal"
                    variant = int(_h(cx, cy, seed, 7) * 4)
                elif p in seen and p == f.exit:
                    kind = "exit_open" if b.exit_open else "exit_closed"
                    variant = int(_h(cx, cy, seed, 7) * 4)
                else:
                    kind, variant = "floor", int(_h(cx, cy, seed, 7) * 12)
            else:
                kind, variant = "forest", int(_h(cx, cy, seed, 9) * 10)
        else:
            kind, variant = "outer", int(_h(cx, cy, seed, 9) * 6)
        img, ax, ay = glade_tile(kind, variant, w, bucket)
        surf.blit(img, (round(x - ax), round(y - ay)))
        spec = glade_prop_spec(cx, cy, gw, gh, seed, passable)
        if spec is not None:
            pk, hf, flip = spec
            pimg = glade_prop(pk, int(round(w * hf)), flip)
            surf.blit(pimg, (round(x - pimg.get_width() / 2), round(y + w * .045 - pimg.get_height())))


def draw_glade_dynamic(screen, surf):
    """Живой слой поляны: огни и светлячки у факелов, свечение героя, выхода и сундуков."""
    b, f = screen.b, screen.b.floor
    w = int(round(screen.width))
    t = screen.view.clock
    torches = f.torches & b.visible
    for p in torches:
        x, y = P.cell_screen(p)
        flick = .9 + .1 * math.sin(t * 10.5 + p[0] * 2.3 + p[1] * 1.7) + .04 * math.sin(t * 23 + p[0])
        additive_glow(surf, (x, y - w * .16), w * 2.4, w * 1.3, (255, 164, 76), .30 * flick)
        for i in range(6):
            ph = (t * .35 + i * .19 + p[0] * .11 + p[1] * .07) % 1.0
            mx = x + math.sin(t * 1.1 + i * 2.1 + p[0]) * w * .42 * (.35 + ph * .65)
            my = y - w * .16 - ph * w * .95
            col = mix((255, 198, 98), (112, 66, 26), ph)
            pg.draw.circle(surf, col, (round(mx), round(my)), max(1, round(w * (.012 + .010 * (1 - ph)))))
    hx, hy = screen.view.feet_pos(b.hero)
    additive_glow(surf, (hx, hy + w * .08), w * 1.75, w * .95, (116, 156, 214), .15)
    if f.exit in b.visible:
        x, y = P.cell_screen(f.exit)
        pulse = .5 + .5 * math.sin(t * 3.4)
        col = (76, 238, 198) if b.exit_open else (232, 180, 86)
        additive_glow(surf, (x, y), w * (1.15 + .08 * pulse), w * (.68 + .04 * pulse), col, .26 + .15 * pulse)
        label = "Выход" if b.exit_open else "Закрыто"
        T.text(surf, label, (round(x), round(y - w * .62)), 14,
               (165, 238, 201) if b.exit_open else (224, 183, 104), True, center=True, shadow=True)
    for p, item in f.chests.items():
        if p not in b.visible:
            continue
        x, y = P.cell_screen(p)
        pulse = .5 + .5 * math.sin(t * 2.8 + p[0])
        col = (245, 196, 80) if item == "gold" else (116, 226, 138)
        additive_glow(surf, (x, y), w * .72, w * .4, col, .18 + .08 * pulse)


def draw_glade_floor(screen, surf):
    """Полный кадр поляны без кэша (обычная поверхность/тесты)."""
    render_glade_static(surf, screen)
    draw_glade_dynamic(screen, surf)


@lru_cache(maxsize=8)
def glade_background(w, h):
    """Тёмный лесной градиент с тёплым солнцем в глубине — фон под поляной."""
    img = pg.Surface((int(w), int(h)))
    yy, xx = np.mgrid[0:int(h), 0:int(w)].astype(np.float32)
    ty = yy / max(1, h - 1)
    top = np.array((8, 19, 18), np.float32)
    bot = np.array((13, 27, 20), np.float32)
    rgb = top[None, None, :] * (1 - ty[..., None]) + bot[None, None, :] * ty[..., None]
    cx, cy = w * .46, h * .36
    dx = (xx - cx) / max(1.0, w * .58)
    dy = (yy - cy) / max(1.0, h * .62)
    glow = np.clip(1.0 - dx * dx - dy * dy, 0.0, 1.0) ** 2
    rgb += glow[..., None] * np.array((22, 38, 25), np.float32)[None, None, :]
    edge = np.clip(np.maximum(np.abs(dx), np.abs(dy)) - .72, 0.0, 1.0) / .28
    rgb *= (1.0 - .32 * edge[..., None] ** 2)
    pg.surfarray.pixels3d(img)[:, :, :] = np.clip(rgb, 0, 255).astype(np.uint8).transpose(1, 0, 2)
    return img
