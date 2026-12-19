"""Каменная кладка, факелы и объекты подземелья. Спрайты клеток поворачиваются вместе с камерой."""
from functools import lru_cache
from math import ceil, cos, floor, radians, sin
from pathlib import Path
import random

import numpy as np
import pygame as pg

WALL_H = 0.62
CUTAWAY_H = 0.26
TORCH_H = 0.58
TILE_STEP = radians(7.5)      # шаг кеша поворотов: 12 положений на четверть оборота
TILE_CACHE = 1500

_ROOT = Path(__file__).resolve().parents[1] / "assets" / "sprites"
_PAD = 2


@lru_cache(maxsize=24)
def prop(name, height):
    sprite = pg.image.load(str(_ROOT / (name + ".png")))
    return pg.transform.scale(sprite, (max(1, round(height * sprite.get_width() / sprite.get_height())), height))


def tint(rgb, amount):
    return tuple(max(0, min(255, v + amount)) for v in rgb)


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def local_offset(dx, dy, z, width, angle):
    c, s = cos(angle), sin(angle)
    rx, ry = dx * c - dy * s, dx * s + dy * c
    return (rx - ry) * width * 0.5, (rx + ry) * width * 0.25 - z * width * 0.65


def _edge_view(nx, ny, angle):
    """Насколько грань с нормалью (nx, ny) развёрнута к камере (больше — виднее)."""
    c, s = cos(angle), sin(angle)
    rx, ry = nx * c - ny * s, nx * s + ny * c
    return rx + ry, rx - ry


def _surface(points):
    """Холст по набору экранных точек (смещения от центра клетки) и якорь центра клетки."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    left, right = floor(min(xs)) - _PAD, ceil(max(xs)) + _PAD
    top, bottom = floor(min(ys)) - _PAD, ceil(max(ys)) + _PAD
    w, h = max(2, right - left), max(2, bottom - top)
    return pg.Surface((w, h), pg.SRCALPHA), -left, -top


def _draw_floor(surf, ax, ay, w, a, rng, variant, light=1, skip_bevel=False, ao=0):
    """Каменная плита: тёмный шов, внутренняя фаска, крошка, трещины и редкий мох."""
    base = tint((84, 90, 107), rng.randint(-7, 7))
    if variant % 5 == 2:
        base = tint(base, 5)
    elif variant % 5 == 4:
        base = mix(base, (91, 86, 96), .28)
    outer = [_pt(ax, ay, w, a, dx, dy) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    inner = [_pt(ax, ay, w, a, dx, dy) for dx, dy in ((-.425, -.425), (.425, -.425), (.425, .425), (-.425, .425))]
    pg.draw.polygon(surf, tint(base, -46), outer)
    pg.draw.polygon(surf, base, inner)
    if not skip_bevel:
        _bevel_edges(surf, inner, base, 1)
    # мелкая крошка камня
    for _ in range(12):
        u, v = rng.uniform(-.33, .33), rng.uniform(-.33, .33)
        if abs(u) + abs(v) > .42:
            continue
        x, y = _pt(ax, ay, w, a, u, v)
        shade = rng.choice((-14, -9, 9, 13))
        pg.draw.circle(surf, tint(base, shade), (x, y), 1 if rng.random() < .72 else 2)
    if variant % 4 == 0:                    # трещина
        pts = [(-.34, .1), (-.14, .01), (.02, .12), (.2, -.04), (.31, .02)]
        pts = [_pt(ax, ay, w, a, u, v) for u, v in pts]
        pg.draw.lines(surf, tint(base, -32), False, pts, 1)
        pg.draw.lines(surf, tint(base, 16), False, [(x + 1, y + 1) for x, y in pts], 1)
    if variant % 7 in (1, 4):               # мох у края
        for _ in range(3):
            u, v = rng.uniform(-.33, .33), rng.uniform(-.33, .33)
            if abs(u) + abs(v) > .46:
                continue
            x, y = _pt(ax, ay, w, a, u, v)
            col = rng.choice(((55, 79, 62), (68, 94, 68), (48, 70, 58)))
            r = max(2, round(w * rng.uniform(.028, .052)))
            pg.draw.ellipse(surf, col, (x - r, y - max(1, r // 2), r * 2, max(2, r)))
    if variant % 6 == 5:                    # скол на углу
        corner = rng.choice(((-.44, -.44), (.44, -.44), (.44, .44), (-.44, .44)))
        cx_, cy_ = corner
        tri = [_pt(ax, ay, w, a, cx_, cy_),
               _pt(ax, ay, w, a, cx_ - .12 if cx_ > 0 else cx_ + .12, cy_),
               _pt(ax, ay, w, a, cx_, cy_ - .12 if cy_ > 0 else cy_ + .12)]
        pg.draw.polygon(surf, tint(base, -30), tri)
    if ao:                                  # мягкая тень у подножия стен (биты: -x, +x, -y, +y)
        sides = (
            (1, (-.5, -.5), (-.5, .5), (1, 0)),
            (2, (.5, -.5), (.5, .5), (-1, 0)),
            (4, (-.5, -.5), (.5, -.5), (0, 1)),
            (8, (-.5, .5), (.5, .5), (0, -1)),
        )
        for bit, e0, e1, inw in sides:
            if not ao & bit:
                continue
            for t0, t1, k in ((0.0, .065, .40), (.065, .14, .21), (.14, .22, .09)):
                quad = []
                for e in (e0, e1):
                    for t in (t0, t1):
                        quad.append(_pt(ax, ay, w, a, e[0] + inw[0] * t, e[1] + inw[1] * t))
                # e0.t0, e0.t1, e1.t1, e1.t0 — порядок по контуру полосы
                quad = [quad[0], quad[1], quad[3], quad[2]]
                pg.draw.polygon(surf, mix(base, (7, 9, 24), k), quad)


def _pt(ax, ay, w, a, dx, dy, z=0.0):
    ox, oy = local_offset(dx, dy, z, w, a)
    return (round(ax + ox), round(ay + oy))


def _bevel_edges(surf, pts, color, width=1):
    """Фаска: верхние рёбра светлее, нижние темнее — независимо от поворота камеры."""
    cy = sum(p[1] for p in pts) / len(pts)
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        mid_y = (p[1] + q[1]) / 2
        if abs(mid_y - cy) < 1:
            col = tint(color, -10)
        elif mid_y < cy:
            col = tint(color, 26)
        else:
            col = tint(color, -22)
        pg.draw.line(surf, col, p, q, width)


def _wall_edges(a):
    """Рёбра клетки: (локальный A, локальный B, нормаль)."""
    return [
        ((-.5, -.5), (.5, -.5), (0, -1)),
        ((.5, -.5), (.5, .5), (1, 0)),
        ((.5, .5), (-.5, .5), (0, 1)),
        ((-.5, .5), (-.5, -.5), (-1, 0)),
    ]


def _draw_wall(surf, ax, ay, w, a, rng, variant, light=1, height=WALL_H):
    """Каменный блок: тёмные кирпичные грани и светлая плита сверху с фаской."""
    top_col = tint((98, 105, 128), rng.randint(-6, 6))
    side_base = (55, 60, 82)
    edges = _wall_edges(a)
    base = [_pt(ax, ay, w, a, dx, dy, 0) for dx, dy, _ in ((e[0][0], e[0][1], 0) for e in edges)]
    top = [_pt(ax, ay, w, a, dx, dy, height) for dx, dy, _ in ((e[0][0], e[0][1], 0) for e in edges)]
    visible = []
    for (p, q, n) in edges:
        toward, screen_x = _edge_view(n[0], n[1], a)
        if toward > .002:
            visible.append((p, q, screen_x))
    rows = 3 if height > CUTAWAY_H + .01 else 1
    for p, q, screen_x in visible:
        shade = tint(side_base, 9 if screen_x < 0 else -11)
        shade = tint(shade, rng.randint(-4, 4))
        bp, bq = _pt(ax, ay, w, a, *p, 0), _pt(ax, ay, w, a, *q, 0)
        tp, tq = _pt(ax, ay, w, a, *p, height), _pt(ax, ay, w, a, *q, height)
        pg.draw.polygon(surf, shade, (bp, bq, tq, tp))
        # цоколь
        low = height * .14
        l1 = _pt(ax, ay, w, a, *p, low)
        l2 = _pt(ax, ay, w, a, *q, low)
        pg.draw.line(surf, tint(shade, -18), l1, l2, max(1, round(w * .018)))
        # кладка: ряды кирпичей со смещёнными швами
        for k in range(1, rows):
            z = height * k / rows
            pg.draw.line(surf, tint(shade, -16),
                         _pt(ax, ay, w, a, *p, z), _pt(ax, ay, w, a, *q, z), 1)
        for k in range(rows):
            z0, z1 = height * k / rows, height * (k + 1) / rows
            us = (.5,) if k % 2 == 0 else (.33, .67)
            for u in us:
                lx, ly = p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u
                pg.draw.line(surf, tint(shade, -13),
                             _pt(ax, ay, w, a, lx, ly, z0), _pt(ax, ay, w, a, lx, ly, z1), 1)
        # блик по верхней кромке грани
        pg.draw.line(surf, tint(top_col, -10), tp, tq, 1)
    # верхняя плита
    pg.draw.polygon(surf, tint(top_col, -34), top)
    inset = [_pt(ax, ay, w, a, dx * .84, dy * .84, height)
             for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    pg.draw.polygon(surf, top_col, inset)
    _bevel_edges(surf, inset, top_col, 1)
    for _ in range(9):
        u, v = rng.uniform(-.31, .31), rng.uniform(-.31, .31)
        if abs(u) + abs(v) > .4:
            continue
        x, y = _pt(ax, ay, w, a, u, v, height)
        pg.draw.circle(surf, tint(top_col, rng.choice((-12, -7, 8, 12))), (x, y), 1 if rng.random() < .75 else 2)
    if variant % 3 == 0:                    # трещина на верхней плите
        pts = [(-.3, .05), (-.12, -.04), (.04, .08), (.24, -.02)]
        pts = [_pt(ax, ay, w, a, u, v, height) for u, v in pts]
        pg.draw.lines(surf, tint(top_col, -30), False, pts, 1)
    if variant % 9 == 4:                    # мох на кладке
        for _ in range(2):
            u, v = rng.uniform(-.28, .28), rng.uniform(-.28, .28)
            if abs(u) + abs(v) > .34:
                continue
            x, y = _pt(ax, ay, w, a, u, v, height)
            r = max(2, round(w * rng.uniform(.03, .05)))
            pg.draw.ellipse(surf, (54, 78, 60), (x - r, y - max(1, r // 2), r * 2, max(2, r)))


def _draw_exit(surf, ax, ay, w, a, rng, opened):
    _draw_floor(surf, ax, ay, w, a, rng, 3, 1, skip_bevel=True)
    color = (92, 242, 214) if opened else (226, 174, 86)
    dark = mix((84, 90, 107), color, .35)
    light = mix(color, (255, 255, 255), .35)
    def ring(radius, col, width=1):
        pts = []
        for i in range(28):
            th = i * 6.283185 / 28
            pts.append(_pt(ax, ay, w, a, cos(th) * radius, sin(th) * radius))
        pg.draw.polygon(surf, dark if width > 1 else col, pts, 0 if width > 1 else width)
        if width > 1:
            pg.draw.lines(surf, col, True, pts, width)
            pg.draw.lines(surf, light, True, pts, 1)
    ring(.34, color, 2)
    ring(.21, dark, 0)
    ring(.21, color, 1)
    for i in range(4):
        th = i * 1.570796 + .785
        p = _pt(ax, ay, w, a, cos(th) * .34, sin(th) * .34)
        q = _pt(ax, ay, w, a, cos(th) * .21, sin(th) * .21)
        pg.draw.line(surf, light, p, q, 1)
    cx, cy = _pt(ax, ay, w, a, 0, 0)
    diamond = [_pt(ax, ay, w, a, 0, -.12), _pt(ax, ay, w, a, .12, 0),
               _pt(ax, ay, w, a, 0, .12), _pt(ax, ay, w, a, -.12, 0)]
    pg.draw.polygon(surf, color, diamond)
    pg.draw.lines(surf, light, True, diamond, 1)
    pg.draw.circle(surf, (250, 255, 248), diamond[0], 1)


def _draw_chest(surf, ax, ay, w, a, rng, kind):
    _draw_floor(surf, ax, ay, w, a, rng, 6, 1)
    col = (244, 201, 96) if kind == "chest_gold" else (122, 224, 144)
    # тень под сундуком
    sh = []
    for i in range(16):
        th = i * 6.283185 / 16
        sh.append(_pt(ax, ay, w, a, cos(th) * .27, .03 + sin(th) * .15))
    pg.draw.polygon(surf, mix((84, 90, 107), (8, 10, 18), .5), sh)
    # тёплый ореол на полу
    gl = []
    for i in range(18):
        th = i * 6.283185 / 18
        gl.append(_pt(ax, ay, w, a, cos(th) * .3, sin(th) * .18))
    pg.draw.polygon(surf, mix((84, 90, 107), col, .16), gl)
    h = max(12, round(w * .42))
    img = prop("obj_chest", h)
    cx, cy = _pt(ax, ay, w, a, 0, .09)
    surf.blit(img, img.get_rect(midbottom=(cx, cy)))
    for dx, dy in ((-.27, -.16), (.25, -.21), (.18, -.34)):
        x, y = _pt(ax, ay, w, a, dx, dy)
        pg.draw.circle(surf, col, (x, y), max(1, round(w * .015)))
        pg.draw.circle(surf, (255, 252, 232), (x, y), 1)


def _draw_door(surf, ax, ay, w, a, rng):
    """Дверной проём: каменные столбы, перекладина и створки с золотой окантовкой."""
    _draw_floor(surf, ax, ay, w, a, rng, 8, 1)
    cx, cy = _pt(ax, ay, w, a, 0, .06)
    # тень у входа
    sh = []
    for i in range(16):
        th = i * 6.283185 / 16
        sh.append(_pt(ax, ay, w, a, cos(th) * .36, .02 + sin(th) * .16))
    pg.draw.polygon(surf, mix((84, 90, 107), (8, 10, 18), .52), sh)
    top, bottom = cy - round(w * .84), cy + 2
    stone, stone_h, stone_d = (104, 110, 132), (132, 138, 160), (56, 60, 82)
    # столбы
    for side in (-1, 1):
        x0 = cx + side * round(w * .31)
        x1 = cx + side * round(w * .39)
        l, r = min(x0, x1), max(x0, x1)
        pg.draw.rect(surf, stone_d, (l, top + 4, r - l, bottom - top - 4))
        pg.draw.rect(surf, stone, (l + 2, top + 8, max(2, r - l - 4), bottom - top - 8))
        pg.draw.line(surf, stone_h, (l + 2, top + 8), (l + 2, bottom), 1)
        pg.draw.rect(surf, stone_h, (l - 2, top, r - l + 4, max(3, round(w * .055))))
        pg.draw.rect(surf, stone_d, (l - 2, top + round(w * .055), r - l + 4, 2))
    # деревянные створки
    door_l, door_r = cx - round(w * .24), cx + round(w * .24)
    pg.draw.rect(surf, (47, 31, 23), (door_l - 2, top + round(w * .1), door_r - door_l + 4, bottom - top - round(w * .1)))
    pg.draw.rect(surf, (111, 70, 43), (door_l, top + round(w * .12), door_r - door_l, bottom - top - round(w * .12)))
    # доски и тёплый свет
    half = (door_r - door_l) // 2
    for i in range(1, 6):
        x = door_l + half * i // 3 if i != 3 else cx
        if i == 3:
            pg.draw.line(surf, (63, 38, 26), (x, top + round(w * .12)), (x, bottom), max(2, round(w * .018)))
        else:
            pg.draw.line(surf, (88, 53, 34), (x, top + round(w * .12)), (x, bottom), 1)
    for x in (door_l + round(half * .5), door_l + round(half * 1.5)):
        pg.draw.line(surf, (142, 92, 54), (x, top + round(w * .16)), (x, bottom - 4), 1)
    # металлические полосы и заклёпки
    for frac in (.34, .68):
        y = top + round(w * .12 + (bottom - top - round(w * .12)) * frac)
        pg.draw.rect(surf, (190, 143, 65), (door_l, y, door_r - door_l, max(2, round(w * .035))))
        pg.draw.line(surf, (247, 214, 132), (door_l, y), (door_r, y), 1)
        for gx in range(door_l + 5, door_r, max(8, round(w * .11))):
            pg.draw.circle(surf, (65, 42, 28), (gx, y + 2), 1)
    # руна на створках
    mx, my = cx, top + round(w * .24)
    pg.draw.polygon(surf, (251, 216, 131), [(mx, my - 10), (mx + 7, my), (mx, my + 10), (mx - 7, my)], 2)
    pg.draw.circle(surf, (255, 239, 186), (mx, my), 2)
    # перекладина с замковым камнем
    lint_l, lint_r = cx - round(w * .43), cx + round(w * .43)
    pg.draw.rect(surf, stone_d, (lint_l, top - round(w * .07), lint_r - lint_l, round(w * .14)))
    pg.draw.rect(surf, stone, (lint_l, top - round(w * .07), lint_r - lint_l, round(w * .095)))
    pg.draw.line(surf, stone_h, (lint_l + 2, top - round(w * .065)), (lint_r - 2, top - round(w * .065)), 1)
    key = [(cx, top - round(w * .085)), (cx + round(w * .075), top - round(w * .025)),
           (cx, top + round(w * .04)), (cx - round(w * .075), top - round(w * .025))]
    pg.draw.polygon(surf, tint(stone_h, 20), key)
    pg.draw.lines(surf, stone_d, True, key, 1)


def _dim(surf):
    surf.fill((94, 102, 140, 255), special_flags=pg.BLEND_RGBA_MULT)


@lru_cache(maxsize=TILE_CACHE)
def tile(kind, variant, light, width, bucket=0, extra=0):
    """Спрайт клетки: (surface, якорь_x, якорь_якорь_центра_клетки_на_земле)."""
    a = bucket * TILE_STEP
    w = int(width)
    rng = random.Random(variant * 977 + 31)
    if kind in ("wall", "torch"):
        height = CUTAWAY_H if extra else WALL_H
        pts = []
        for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)):
            pts.append(local_offset(dx, dy, 0, w, a))
            pts.append(local_offset(dx, dy, height, w, a))
        surf, ax, ay = _surface(pts)
        _draw_wall(surf, ax, ay, w, a, rng, variant, light, height)
    elif kind == "door":
        pts = [local_offset(dx, dy, 0, w, a) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
        pts += [(-.48 * w, -.98 * w), (.48 * w, -.98 * w), (-.5 * w, .28 * w), (.5 * w, .28 * w)]
        surf, ax, ay = _surface(pts)
        _draw_door(surf, ax, ay, w, a, rng)
    elif kind.startswith("chest"):
        pts = [local_offset(dx, dy, 0, w, a) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
        pts += [(-.38 * w, -.44 * w), (.38 * w, -.44 * w)]
        surf, ax, ay = _surface(pts)
        _draw_chest(surf, ax, ay, w, a, rng, kind)
    elif kind.startswith("exit"):
        pts = [local_offset(dx, dy, 0, w, a) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
        surf, ax, ay = _surface(pts)
        _draw_exit(surf, ax, ay, w, a, rng, kind == "exit_open")
    else:
        pts = [local_offset(dx, dy, 0, w, a) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
        surf, ax, ay = _surface(pts)
        _draw_floor(surf, ax, ay, w, a, rng, variant, light, ao=extra)
    if light == 0:
        _dim(surf)
    return surf, ax, ay


# ---------- свет и фон ----------

_GLOW_CACHE = {}
_BG_CACHE = {}


def additive_glow(surf, center, rx, ry, color, strength):
    """Мягкое аддитивное пятно света (логические пиксели)."""
    rx, ry = max(4, round(rx)), max(4, round(ry))
    key = (rx, ry, color, round(strength, 2))
    img = _GLOW_CACHE.get(key)
    if img is None:
        n = 72
        yy, xx = np.mgrid[0:n, 0:n]
        dx = (xx - (n - 1) / 2) / ((n - 1) / 2)
        dy = (yy - (n - 1) / 2) / ((n - 1) / 2)
        fall = np.clip(1.0 - dx * dx - dy * dy, 0.0, 1.0) ** 2
        col = np.array(color, np.float32) * strength
        rgb = np.clip(fall[..., None] * col[None, None, :], 0, 255).astype(np.uint8)
        base = pg.Surface((n, n))
        pg.surfarray.pixels3d(base)[:, :, :] = rgb.transpose(1, 0, 2)
        img = pg.transform.smoothscale(base, (rx * 2, ry * 2))
        if len(_GLOW_CACHE) > 400:
            _GLOW_CACHE.clear()
        _GLOW_CACHE[key] = img
    surf.blit(img, (round(center[0] - rx), round(center[1] - ry)), special_flags=pg.BLEND_RGB_ADD)


def background(w, h):
    """Тёмный градиент с холодным свечением в центре подземелья."""
    key = (int(w), int(h))
    img = _BG_CACHE.get(key)
    if img is not None:
        return img
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ty = yy / max(1, h - 1)
    top = np.array((8, 9, 18), np.float32)
    bot = np.array((15, 13, 26), np.float32)
    rgb = top[None, None, :] * (1 - ty[..., None]) + bot[None, None, :] * ty[..., None]
    cx, cy = w * .46, h * .38
    dx = (xx - cx) / max(1.0, w * .58)
    dy = (yy - cy) / max(1.0, h * .62)
    glow = np.clip(1.0 - dx * dx - dy * dy, 0.0, 1.0) ** 2
    rgb += glow[..., None] * np.array((12, 14, 27), np.float32)[None, None, :]
    edge = np.clip(np.maximum(np.abs(dx), np.abs(dy)) - .72, 0.0, 1.0) / .28
    rgb *= (1.0 - .30 * edge[..., None] ** 2)
    img = pg.Surface((int(w), int(h)))
    pg.surfarray.pixels3d(img)[:, :, :] = np.clip(rgb, 0, 255).astype(np.uint8).transpose(1, 0, 2)
    if len(_BG_CACHE) > 8:
        _BG_CACHE.clear()
    _BG_CACHE[key] = img
    return img
