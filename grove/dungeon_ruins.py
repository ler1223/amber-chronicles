"""Отрисовка второго биома подземелий — «Заросшие руины».

Старые каменные плиты и дворы с мхом, трещинами и рунами; вокруг и за пределами
проходимых клеток — заросшие развалины: обломки кладки, колонны, сухие и живые
деревья, кусты, грибы и трава. Как и поляна, слой кешируется по камере.
"""
import math
import random
from functools import lru_cache

import numpy as np
import pygame as pg

from ui import projection as P
from .dungeon_glade import (_ENV_DIR, _blades, _draw_glade_chest, _draw_glade_exit,
                            _edge_light, _flowers, _h, _leaves, _pt, _q,
                            draw_glade_dynamic, FLOWERS)
from .dungeon_tiles import TILE_STEP, local_offset, mix, _surface

RUIN_FLOOR = {"base": (88, 96, 100), "seam": (40, 50, 53), "hi": (124, 131, 130), "lo": (62, 72, 75),
              "moss": ((55, 84, 61), (70, 100, 71), (45, 71, 56))}
RUIN_WILD = {"base": (38, 60, 46), "seam": (19, 33, 28), "hi": (53, 79, 54), "lo": (26, 44, 35)}
RUIN_OUTER = {"base": (33, 53, 43), "seam": (16, 30, 26), "hi": (46, 70, 49), "lo": (23, 41, 33)}
RUIN_PROP_FILES = {"tree": "grass_tree", "bush": "grass_bush", "rock": "grass_rock", "column": "marble_column",
                   "dead": "dirt_deadtree", "mushroom": "moss_mushroom", "log": "grass_log"}


def _draw_ruin_base(surf, ax, ay, w, a, rng, variant, kind):
    clear = kind in ("floor", "gate", "chest_gold", "chest_heal", "exit_open", "exit_closed")
    pal = RUIN_FLOOR if clear else RUIN_WILD if kind == "wild" else RUIN_OUTER
    outer = [_pt(ax, ay, w, a, dx, dy) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    inset = .46 if clear else .475
    inner = [_pt(ax, ay, w, a, dx * inset, dy * inset) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    pg.draw.polygon(surf, pal["seam"], outer)
    if clear:
        base = pal["base"]
        if variant % 4 == 1:
            base = mix(base, (104, 104, 98), .22)
        elif variant % 4 == 3:
            base = mix(base, (71, 91, 97), .26)
        else:
            base = tuple(max(0, min(255, v + (variant % 7 - 3) * 4)) for v in base)
        pg.draw.polygon(surf, base, inner)
        _edge_light(surf, inner, base)
        # трещины и выщербины плиты
        for _ in range(2 if variant % 3 != 1 else 1):
            u, v = rng.uniform(-.25, .25), rng.uniform(-.25, .25)
            pts = [_pt(ax, ay, w, a, u, v)]
            for k in range(3):
                u += rng.uniform(-.13, .13)
                v += rng.uniform(-.13, .13)
                pts.append(_pt(ax, ay, w, a, max(-.38, min(.38, u)), max(-.38, min(.38, v))))
            pg.draw.lines(surf, tuple(max(0, c - 42) for c in base), False, pts, 1)
            pg.draw.lines(surf, tuple(min(255, c + 21) for c in base), False,
                          [(x + 1, y + 1) for x, y in pts], 1)
        for _ in range(9):
            u, v = rng.uniform(-.31, .31), rng.uniform(-.31, .31)
            if abs(u) + abs(v) > .39:
                continue
            x, y = _pt(ax, ay, w, a, u, v)
            shade = rng.choice((-16, -9, 9, 15))
            pg.draw.circle(surf, tuple(max(0, min(255, c + shade)) for c in base),
                           (x, y), 1 if rng.random() < .7 else 2)
        # мох в швах и на краю
        for _ in range(2 if variant % 4 else 3):
            u, v = rng.uniform(-.32, .32), rng.uniform(-.32, .32)
            if abs(u) + abs(v) > .44:
                continue
            x, y = _pt(ax, ay, w, a, u, v)
            r = max(2, round(w * rng.uniform(.028, .05)))
            pg.draw.ellipse(surf, rng.choice(pal["moss"]), (x - r, y - max(1, r // 2), r * 2, max(2, r)))
        # редкая древняя руна на плите
        if variant % 6 == 4:
            cx, cy = _pt(ax, ay, w, a, 0, 0)
            r = max(4, round(w * .07))
            col = (188, 160, 98) if variant % 2 else (118, 178, 160)
            diamond = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
            pg.draw.lines(surf, col, True, diamond, 2)
            pg.draw.circle(surf, col, (cx, cy), 2)
        _blades(surf, ax, ay, w, a, rng, pal, 2)
        if variant % 5 == 0:
            _flowers(surf, ax, ay, w, a, rng, 1)
    else:
        pg.draw.polygon(surf, pal["base"], inner)
        for _ in range(3):
            u, v = rng.uniform(-.26, .26), rng.uniform(-.26, .26)
            if abs(u) + abs(v) > .34:
                continue
            x, y = _pt(ax, ay, w, a, u, v)
            r = max(2, round(w * rng.uniform(.04, .08)))
            pg.draw.ellipse(surf, rng.choice((pal["lo"], (45, 69, 47))),
                            (x - r, y - max(1, r // 2), r * 2, max(2, r)))
        # обломки кладки в траве
        for _ in range(1 if kind == "wild" else 0):
            if rng.random() < .5:
                u, v = rng.uniform(-.28, .28), rng.uniform(-.28, .28)
                if abs(u) + abs(v) > .36:
                    continue
                x, y = _pt(ax, ay, w, a, u, v)
                rw = max(3, round(w * rng.uniform(.05, .08)))
                col = rng.choice(((88, 95, 96), (74, 82, 85), (102, 108, 106)))
                pts = [(x - rw, y + 2), (x - rw + 2, y - 2), (x + rw - 1, y - 3), (x + rw, y + 1), (x + 2, y + 3)]
                pg.draw.polygon(surf, col, pts)
                pg.draw.line(surf, (124, 130, 126), pts[1], pts[2], 1)
        _leaves(surf, ax, ay, w, a, rng, pal, 4)
        _blades(surf, ax, ay, w, a, rng, pal, 3)
        if kind == "outer" and variant % 5 == 0:
            _flowers(surf, ax, ay, w, a, rng, 1)


def _draw_ruin_gate(surf, ax, ay, w, a, rng):
    """Древние каменные врата руин: замшелая арка, светящаяся руна и висячий плющ."""
    cx, cy = _pt(ax, ay, w, a, 0, .07)
    base = cy + round(w * .04)
    spring = cy - round(w * .34)
    pg.draw.ellipse(surf, (27, 40, 35), (cx - int(w * .43), cy - int(w * .07), int(w * .86), int(w * .23)))
    # завеса в проёме
    arch = [(cx - round(w * .20), base - round(w * .03)), (cx + round(w * .20), base - round(w * .03)),
            (cx + round(w * .20), spring)]
    for i in range(1, 10):
        th = math.pi * i / 10
        arch.append((cx + round(math.cos(th) * w * .20), spring - round(math.sin(th) * w * .23)))
    arch.append((cx - round(w * .20), spring))
    pg.draw.polygon(surf, (18, 35, 42), arch)
    inner = [(cx - round(w * .155), base - round(w * .07)), (cx + round(w * .155), base - round(w * .07)),
             (cx + round(w * .155), spring + round(w * .02))]
    for i in range(1, 10):
        th = math.pi * i / 10
        inner.append((cx + round(math.cos(th) * w * .155), spring + round(w * .02) - round(math.sin(th) * w * .18)))
    inner.append((cx - round(w * .155), spring + round(w * .02)))
    pg.draw.polygon(surf, (34, 71, 78), inner)
    for dx, col in ((-.09, (52, 100, 104)), (-.035, (78, 136, 130)), (.05, (60, 111, 111)), (.105, (42, 84, 92))):
        x = cx + round(w * dx)
        pg.draw.line(surf, col, (x, spring - round(w * .10)), (x, base - round(w * .08)), 2)
    pg.draw.ellipse(surf, (52, 110, 104), (cx - round(w * .095), spring - round(w * .01), round(w * .19), round(w * .38)))
    # золотая руна
    r = max(6, round(w * .098))
    ry = spring + round(w * .10)
    diamond = [(cx, ry - r), (cx + r, ry), (cx, ry + r), (cx - r, ry)]
    pg.draw.polygon(surf, (178, 142, 72), diamond)
    pg.draw.lines(surf, (255, 232, 168), True, diamond, 2)
    pg.draw.circle(surf, (255, 247, 208), (cx, ry), max(2, round(w * .025)))
    for k in range(5):
        sx = cx + round(w * rng.uniform(-.16, .16))
        sy = spring + round(w * rng.uniform(-.03, .34))
        pg.draw.circle(surf, rng.choice(((255, 224, 148), (156, 236, 208), (236, 244, 206))), (sx, sy), 2)

    stone_d, stone, stone_l = (51, 59, 62), (98, 106, 107), (136, 142, 137)
    # каменные столбы по бокам
    for side in (-1, 1):
        px = cx + side * round(w * .32)
        pw = max(6, round(w * .135))
        l, r = px - pw // 2, px + pw // 2
        block_h = max(7, (base - spring) // 3)
        for k in range(3):
            y1 = base - k * block_h
            y0 = max(spring - round(w * .02), y1 - block_h - 1)
            shift = rng.randint(-1, 1) if k else 0
            pg.draw.rect(surf, stone_d, (l + shift - 1, y0 - 1, pw + 2, y1 - y0 + 2))
            pg.draw.rect(surf, stone if k % 2 else stone_l, (l + shift, y0, pw, max(2, y1 - y0 - 1)))
            pg.draw.line(surf, stone_d, (l + shift, y1), (r + shift, y1), 1)
            if rng.random() < .55:
                pg.draw.ellipse(surf, rng.choice(RUIN_FLOOR["moss"]),
                                (l + shift + rng.randint(0, max(1, pw // 2)), y0 + 1, max(4, pw // 2), 3))
        # капитель и основание
        pg.draw.rect(surf, stone_d, (l - 3, spring - round(w * .055), pw + 6, round(w * .045)))
        pg.draw.rect(surf, stone_l, (l - 2, spring - round(w * .055), pw + 4, round(w * .028)))
        pg.draw.rect(surf, stone_d, (l - 2, base - round(w * .045), pw + 4, round(w * .06)))
        pg.draw.rect(surf, stone, (l - 1, base - round(w * .045), pw + 2, round(w * .035)))

    # каменный полукруг арки из клинчатых блоков
    rx, ry = w * .34, w * .46
    n = 7
    cy_arch = spring - round(w * .015)
    for i in range(n):
        t0, t1 = math.pi + i * math.pi / n, math.pi + (i + 1) * math.pi / n
        p0 = (cx + round(math.cos(t0) * rx), cy_arch - round(math.sin(t0) * ry))
        p1 = (cx + round(math.cos(t1) * rx), cy_arch - round(math.sin(t1) * ry))
        col = stone if i % 2 else (stone_l if i != 3 else (206, 178, 114))
        wd = max(5, round(w * .095))
        pg.draw.line(surf, stone_d, p0, p1, wd + 2)
        pg.draw.line(surf, col, p0, p1, wd)
        pg.draw.line(surf, mix(col, (255, 255, 255), .25), p0, p1, max(1, wd // 4))
        # радиальный шов между блоками
        for t in (t0,):
            q0 = (cx + round(math.cos(t) * rx * .86), cy_arch - round(math.sin(t) * ry * .86))
            q1 = (cx + round(math.cos(t) * rx * 1.14), cy_arch - round(math.sin(t) * ry * 1.14))
            pg.draw.line(surf, stone_d, q0, q1, 1)
        if i in (1, 4, 5) and rng.random() < .72:
            mx = (p0[0] + p1[0]) // 2
            my = (p0[1] + p1[1]) // 2
            pg.draw.ellipse(surf, rng.choice(RUIN_FLOOR["moss"]), (mx - 5, my - 3, 10, 5))
    # плющ, свисающий с арки и столбов
    greens = ((58, 98, 60), (78, 121, 70), (45, 80, 55), (96, 136, 76))
    for side in (-1, 1):
        for k in range(3):
            vx = cx + side * round(w * (.25 + .03 * k))
            vy = spring - round(w * (.17 + .06 * k))
            ln = rng.randint(max(6, round(w * .12)), max(8, round(w * .27)))
            pg.draw.line(surf, (48, 86, 56), (vx, vy), (vx + side * 2, vy + ln), 1)
            for j in range(0, ln, max(5, round(w * .07))):
                pg.draw.circle(surf, rng.choice(greens), (vx + side * rng.randint(-2, 2), vy + j), 2)
    for dx, up in ((-.34, .28), (-.24, .12), (-.08, .04), (.08, .04), (.24, .12), (.34, .28)):
        lx = cx + round(w * dx)
        ly = cy_arch - round(ry * up) - round(w * .01)
        pg.draw.circle(surf, rng.choice(greens), (lx, ly), max(3, round(w * .042)))


@lru_cache(maxsize=3200)
def ruins_tile(kind, variant, width, bucket=0):
    a = bucket * TILE_STEP
    w = int(width)
    rng = random.Random(variant * 977 + 73 + sum(map(ord, kind)) * 19)
    corners = [local_offset(dx, dy, 0, w, a) for dx, dy in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    pts = list(corners)
    if kind == "gate":
        pts += [(-.44 * w, -1.02 * w), (.44 * w, -1.02 * w), (-.5 * w, .28 * w), (.5 * w, .28 * w)]
    elif kind.startswith("chest"):
        pts += [(-.38 * w, -.44 * w), (.38 * w, -.44 * w)]
    elif kind.startswith("exit"):
        pts += [(-.4 * w, -.34 * w), (.4 * w, -.34 * w)]
    surf, ax, ay = _surface(pts)
    _draw_ruin_base(surf, ax, ay, w, a, rng, variant, kind)
    if kind == "gate":
        _draw_ruin_gate(surf, ax, ay, w, a, rng)
    elif kind.startswith("chest"):
        _draw_glade_chest(surf, ax, ay, w, a, rng, kind, base=RUIN_FLOOR["base"])
    elif kind.startswith("exit"):
        _draw_glade_exit(surf, ax, ay, w, a, rng, kind == "exit_open", base=RUIN_FLOOR["base"])
    return surf, ax, ay


@lru_cache(maxsize=512)
def ruin_prop(kind, height, flip=0):
    img = pg.image.load(str(_ENV_DIR / (RUIN_PROP_FILES[kind] + ".png")))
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


def ruin_prop_spec(cx, cy, gw, gh, seed, passable):
    """Что поставить на клетке руин: (вид, высота в клетках, зеркало) или None."""
    flip = int(_h(cx, cy, seed, 43) < .5)
    r = _h(cx, cy, seed, 61)
    r2 = _h(cx, cy, seed, 67)
    if 0 <= cx < gw and 0 <= cy < gh:
        if (cx, cy) in passable:
            return None
        edge = any((cx + dx, cy + dy) in passable for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)
        if edge:
            if r < .36:
                return ("bush", _q(.44 + .26 * r2), flip)
            if r < .62:
                return ("rock", _q(.38 + .22 * r2), flip)
            if r < .78:
                return ("log", _q(.32 + .14 * r2), flip)
            if r < .88:
                return ("mushroom", _q(.28 + .12 * r2), flip)
            return None
        if r < .26:
            return ("dead", _q(1.25 + .45 * r2), flip)
        if r < .50:
            return ("tree", _q(1.45 + .48 * r2), flip)
        if r < .64:
            return ("bush", _q(.50 + .28 * r2), flip)
        if r < .77:
            return ("rock", _q(.42 + .22 * r2), flip)
        if r < .89:
            return ("column", _q(.65 + .26 * r2), flip)
        if r < .95:
            return ("log", _q(.32 + .14 * r2), flip)
        if r < .98:
            return ("mushroom", _q(.28 + .12 * r2), flip)
        return None
    if r < .24:
        return ("dead", _q(1.25 + .48 * r2), flip)
    if r < .50:
        return ("tree", _q(1.40 + .55 * r2), flip)
    if r < .66:
        return ("bush", _q(.48 + .30 * r2), flip)
    if r < .78:
        return ("rock", _q(.40 + .24 * r2), flip)
    if r < .88:
        return ("column", _q(.68 + .28 * r2), flip)
    if r < .93:
        return ("log", _q(.32 + .16 * r2), flip)
    if r < .96:
        return ("mushroom", _q(.28 + .14 * r2), flip)
    return None


def _visible_bounds(W, H, margin=3):
    pts = [P.unproject(0, 0), P.unproject(W, 0), P.unproject(0, H), P.unproject(W, H)]
    xs = [p[0] for p in pts if p is not None]
    ys = [p[1] for p in pts if p is not None]
    if not xs:
        return -4, 24, -4, 21
    return math.floor(min(xs)) - margin, math.ceil(max(xs)) + margin, math.floor(min(ys)) - margin, math.ceil(max(ys)) + margin


def render_ruins_static(surf, screen):
    """Статичные заросшие руины: фон, плиты, руины-чаща, колонны и метки."""
    b, f = screen.b, screen.b.floor
    W, H = surf.get_size()
    w = int(round(screen.width))
    bucket = round(screen.yaw / TILE_STEP) % 48
    seed = b.journey.seed
    gw, gh = b.c.grid.w, b.c.grid.h
    surf.blit(ruin_background(W, H), (0, 0))
    passable = {p for p, cell in b.c.grid.cells.items() if cell.passable}
    min_x, max_x, min_y, max_y = _visible_bounds(W, H, margin=3)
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
                    kind, variant = "gate", int(_h(cx, cy, seed, 7) * 4)
                elif p in seen and p in f.chests:
                    kind = "chest_gold" if f.chests[p] == "gold" else "chest_heal"
                    variant = int(_h(cx, cy, seed, 7) * 4)
                elif p in seen and p == f.exit:
                    kind = "exit_open" if b.exit_open else "exit_closed"
                    variant = int(_h(cx, cy, seed, 7) * 4)
                else:
                    kind, variant = "floor", int(_h(cx, cy, seed, 7) * 12)
            else:
                kind, variant = "wild", int(_h(cx, cy, seed, 9) * 10)
        else:
            kind, variant = "outer", int(_h(cx, cy, seed, 9) * 6)
        img, ax, ay = ruins_tile(kind, variant, w, bucket)
        surf.blit(img, (round(x - ax), round(y - ay)))
        spec = ruin_prop_spec(cx, cy, gw, gh, seed, passable)
        if spec is not None:
            pk, hf, flip = spec
            pimg = ruin_prop(pk, int(round(w * hf)), flip)
            surf.blit(pimg, (round(x - pimg.get_width() / 2), round(y + w * .045 - pimg.get_height())))


def draw_ruins_dynamic(screen, surf):
    draw_glade_dynamic(screen, surf)


def draw_ruins_floor(screen, surf):
    render_ruins_static(surf, screen)
    draw_ruins_dynamic(screen, surf)


@lru_cache(maxsize=8)
def ruin_background(w, h):
    """Холодный каменно-лесной градиент с бирюзовым свечением в глубине."""
    img = pg.Surface((int(w), int(h)))
    yy, xx = np.mgrid[0:int(h), 0:int(w)].astype(np.float32)
    ty = yy / max(1, h - 1)
    top = np.array((9, 17, 22), np.float32)
    bot = np.array((13, 24, 25), np.float32)
    rgb = top[None, None, :] * (1 - ty[..., None]) + bot[None, None, :] * ty[..., None]
    cx, cy = w * .46, h * .36
    dx = (xx - cx) / max(1.0, w * .58)
    dy = (yy - cy) / max(1.0, h * .62)
    glow = np.clip(1.0 - dx * dx - dy * dy, 0.0, 1.0) ** 2
    rgb += glow[..., None] * np.array((22, 38, 42), np.float32)[None, None, :]
    edge = np.clip(np.maximum(np.abs(dx), np.abs(dy)) - .72, 0.0, 1.0) / .28
    rgb *= (1.0 - .32 * edge[..., None] ** 2)
    pg.surfarray.pixels3d(img)[:, :, :] = np.clip(rgb, 0, 255).astype(np.uint8).transpose(1, 0, 2)
    return img
