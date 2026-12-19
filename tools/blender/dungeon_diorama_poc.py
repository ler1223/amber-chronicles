"""Blender-скрипт визуального 3D-пробника подземелий «Лунной рощи».

Собирает модульную диораму «Лесная поляна + заросшие руины + ручей с мостом»
из low-poly ассетов и экспортирует её в компактный JSON для рендера `tools/dungeon_3d_poc.py`.
Запуск:
    blender.exe -b -P tools/blender/dungeon_diorama_poc.py -- assets/vfx/dungeon_poc.json
"""
import base64
import json
import math
import random
import sys
import zlib
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

# ------------------------------------------------------------------ палитра (sRGB hex, shader mat id)
PALETTE = {
    # земля и трава (0)
    "grass_dark": ("#31432f", 0), "grass_mid": ("#3f5237", 0), "grass_light": ("#4d6140", 0),
    "grass_olive": ("#5a6443", 0), "grass_blue": ("#40564a", 0),
    "dirt_dark": ("#493a2e", 0), "dirt_mid": ("#5b4937", 0), "dirt_light": ("#6c5742", 0),
    "bank": ("#565145", 0), "pebble": ("#4a5452", 0),
    "riverbed_dark": ("#273336", 0), "riverbed_mid": ("#324246", 0), "riverbed_light": ("#3d5052", 0),
    # камень (1 — шейдер добавляет мох на верхних гранях)
    "stone_dark": ("#474d55", 1), "stone_mid": ("#5b6269", 1), "stone_light": ("#727a7e", 1),
    "stone_warm": ("#6c6960", 1), "stone_black": ("#333940", 1),
    "cliff_dark": ("#3b4249", 1), "cliff_mid": ("#4a5259", 1), "cliff_light": ("#5c646a", 1),
    "cliff_moss": ("#485646", 1),
    # дерево (2)
    "wood_dark": ("#3a2b21", 2), "wood_mid": ("#523c2d", 2), "wood_light": ("#6b5038", 2),
    "wood_pale": ("#7b5f45", 2), "rope": ("#7c694b", 2),
    # листва (3 — лёгкое покачивание)
    "foliage_deep": ("#1c2b24", 3), "foliage_dark": ("#25362c", 3), "foliage_mid": ("#344838", 3),
    "foliage_light": ("#465c40", 3), "foliage_olive": ("#596844", 3), "foliage_warm": ("#6c744b", 3),
    "foliage_sage": ("#627654", 3), "foliage_bright": ("#75885a", 3),
    "pine_dark": ("#1f3029", 3), "pine_mid": ("#2c4136", 3), "pine_light": ("#3d5444", 3),
    "pine_tip": ("#4b6350", 3),
    "reed": ("#5c6845", 3), "reed_dark": ("#485339", 3),
    "fern_dark": ("#273a2c", 3), "fern_mid": ("#3f5637", 3), "fern_light": ("#587044", 3),
    "lily": ("#405b41", 3), "lily_light": ("#5e744e", 3),
    "wood_bark": ("#5a4636", 2), "wood_bark_light": ("#6d5541", 2), "wood_cut": ("#8a6b4b", 2),
    "mushroom_red": ("#a5432e", 0), "mushroom_spot": ("#d8c9a8", 0),
    # масло (4)
    "oil": ("#181d1c", 4),
    # металл/золото (5)
    "gold": ("#c9963f", 5), "gold_light": ("#e8c474", 5),
    "iron": ("#3b444b", 5), "iron_light": ("#5e696f", 5),
    # угли/свечение (6)
    "coal": ("#2b1a16", 6), "coal_hot": ("#ff6a24", 6), "rune_gold": ("#e6bd68", 6),
    # тёмная ниша (0)
    "niche_dark": ("#0b1215", 0),
    # цветы (0)
    "flower_white": ("#d8d7c1", 0), "flower_blue": ("#7e9dc4", 0), "flower_gold": ("#e3bf63", 0),
    "mushroom_cap": ("#a2563e", 0), "mushroom_stem": ("#c9bfa4", 0),
    # верёвка/тряпка
    "cloth_red": ("#7a3f37", 0),
}

WATER_Z = -0.27
BRIDGE = {"center": (5.85, 5.15), "axis": (math.cos(-math.pi / 4), math.sin(-math.pi / 4)),
          "half_len": 1.80, "half_w": 0.86, "top_z": 0.24}
RUINS_RECT = (6.7, 11.35, 0.85, 5.35)
ARCH = {"center_x": 9.60, "wall_y": 1.08, "open_half": 0.55, "base_z": 0.31}
SECRET = {"slab": (2.50, 7.50), "chest": (2.50, 7.50)}
OIL_BARREL = (8.80, 3.18)
TRAIL_PTS = [(8.80, 2.92), (8.95, 2.45), (9.18, 2.02), (9.42, 1.72), (9.60, 1.52)]
HERO_START = (3.50, 6.50)
MONSTERS = [("ghoul", 7.50, 4.50, 0.88), ("beetle", 8.50, 4.50, 0.62)]
TORCHES = [
    {"pos": (2.15, 8.55), "kind": "post", "scale": 1.0},
    {"pos": (8.55, 1.50), "kind": "brazier", "scale": 1.0},
    {"pos": (10.35, 3.65), "kind": "brazier", "scale": 0.95},
]
OUT_META = {}
META = {}
_mats = {}
_uid = 0


def mat_id(name):
    return PALETTE[name][1]


def get_mat(name):
    m = _mats.get(name)
    if m is not None:
        return m
    hexcol = PALETTE[name][0]
    rgb = tuple(int(hexcol[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    _mats[name] = m
    return m


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _mats.clear()
    META.clear()
    _uid = 199
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"


def _name(base):
    global _uid
    _uid += 1
    return f"{base}_{_uid:04d}"


def _register(obj, name, group="static", mat=None, bevel=0.0, segments=1):
    global _uid
    _uid += 1
    obj.name = _name(name)
    if mat is not None:
        obj.data.materials.clear()
        obj.data.materials.append(get_mat(mat))
    META[obj.name] = {"group": group}
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = "ANGLE"
    return obj


def box(name, loc, size, mat, group="static", rot=(0, 0, 0), bevel=0.0, segments=1):
    bpy.ops.mesh.primitive_cube_add(size=1.2, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.scale = (size[0] / 1.2, size[1] / 1.2, size[2] / 1.2)
    return _register(o, name, group, mat, bevel, segments)


def cyl(name, loc, radius, depth, mat, group="static", rot=(0, 0, 0), verts=8, radius2=None, bevel=0.0,
        scale=(1, 1, 1)):
    if radius2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=radius, radius2=radius2, depth=depth, location=loc,
                                        rotation=rot)
    o = bpy.context.active_object
    o.scale = scale
    return _register(o, name, group, mat, bevel)


def cyl_between(name, a, b, r, mat, radius2=None, verts=8, group="static", bevel=0.0):
    a, b = Vector(a), Vector(b)
    d = b - a
    ln = d.length
    if ln < 1e-6:
        return None
    obj = cyl(name, tuple((a + b) / 2), r, ln, mat, group=group, verts=verts, radius2=radius2, bevel=bevel)
    obj.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return obj


def ico(name, loc, radius, mat, group="static", subdiv=1, scale=(1, 1, 1), rot=(0, 0, 0), jitter=0.0, seed=0):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=radius, location=loc, rotation=rot)
    o = bpy.context.active_object
    if jitter > 0:
        rng = random.Random(seed)
        for v in o.data.vertices:
            v.co = Vector((v.co.x * (1 + rng.uniform(-jitter, jitter)),
                           v.co.y * (1 + rng.uniform(-jitter, jitter)),
                           v.co.z * (1 + rng.uniform(-jitter, jitter))))
    o.scale = scale
    return _register(o, name, group, mat)


def rng_uniform(seed=0, a=0.0, b=1.0):
    return random.Random(seed).uniform(a, b)


def smooth_obj(name, loc, radius, mat, group="static", subdiv=1, scale=(1, 1, 1), jitter=0.0, seed=0):
    """Гладкий камень/куст без рёбер (для листвы и округлых валунов)."""
    o = ico(name, loc, radius, mat, group, subdiv, scale, jitter=jitter, seed=seed)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def mesh_obj(name, verts, faces, face_mats, group="static"):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    names = []
    for fm in face_mats:
        if fm not in names:
            names.append(fm)
    idx = {n: i for i, n in enumerate(names)}
    for n in names:
        mesh.materials.append(get_mat(n))
    for poly, fm in zip(mesh.polygons, face_mats):
        poly.material_index = idx[fm]
    obj = bpy.data.objects.new(_name(name), mesh)
    bpy.context.collection.objects.link(obj)
    META[obj.name] = {"group": group}
    return obj


def hash01(*args):
    h = 2166136261
    for a in args:
        if isinstance(a, str):
            v = zlib.crc32(a.encode("utf-8"))
        else:
            v = int(round(float(a) * 73856093))
        h ^= (v ^ (h >> 13)) & 0xFFFFFFFF
        h = (h * 16777619) & 0xFFFFFFFF
    return (h & 0xFFFFFF) / 0xFFFFFF


def sstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def n2(x, y):
    return (math.sin(x * 0.63 + y * 0.37) + 0.6 * math.sin(x * 1.37 - y * 0.91 + 1.3)
            + 0.35 * math.sin(x * 2.3 + y * 1.9 + 0.7)) / 1.95


def rect_w(x, y, x0, x1, y0, y1, r=0.55):
    wx = sstep(x0 - r, x0, x) * (1.0 - sstep(x1, x1 + r, x))
    wy = sstep(y0 - r, y0, y) * (1.0 - sstep(y1, y1 + r, y))
    return wx * wy


def terrain_h(x, y):
    n = n2(x * 0.8, y * 0.8)
    h = 0.065 * n + 0.025 * math.sin(x * 1.9 + y * 1.3)
    h += 0.18 * math.exp(-((x - 1.5) ** 2 + (y - 6.0) ** 2) / 8.0)
    wr = rect_w(x, y, 6.7, 11.35, 0.85, 5.35, 0.55)
    h = h * (1 - wr) + (0.25 + 0.018 * n) * wr
    s = x - y - 0.7
    k = sstep(0.0, 3.6, abs(s))
    carve = -1.0 * (1.0 - k) ** 1.3
    h += carve * (1.0 - 0.86 * wr)
    cl = sstep(1.12, 0.28, y) * sstep(5.9, 7.3, x)
    h = h * (1 - cl) + (1.62 + 0.16 * n) * cl
    return h


def dist_seg(x, y, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-8:
        return math.hypot(x - ax, y - ay)
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2))
    return math.hypot(x - (ax + dx * t), y - (ay + dy * t))


PATH = [(3.1, 8.35), (3.55, 7.45), (3.95, 6.82), (4.65, 6.35), (5.85, 5.15), (7.05, 3.95),
        (7.65, 3.62), (8.45, 3.38)]
PATH_SEGS = [(PATH[i], PATH[i + 1]) for i in range(len(PATH) - 1)]


def dist_path(x, y):
    return min(dist_seg(x, y, a[0], a[1], b[0], b[1]) for a, b in PATH_SEGS)


def flag_top(x, y):
    return terrain_h(x, y) + 0.105


# ------------------------------------------------------------------ земля и обрыв
def build_terrain():
    nx, ny = 56, 46
    xs = [12.0 * i / nx for i in range(nx + 1)]
    ys = [10.0 * j / ny for j in range(ny + 1)]
    hs = [[terrain_h(x, y) for x in xs] for y in ys]
    verts = [(x, y, hs[j][i]) for j, y in enumerate(ys) for i, x in enumerate(xs)]
    faces, fmats = [], []
    grass = ["grass_dark", "grass_mid", "grass_light", "grass_olive"]
    dirt = ["dirt_dark", "dirt_mid", "dirt_light"]
    bed = ["riverbed_dark", "riverbed_mid", "riverbed_light"]
    for j in range(ny):
        for i in range(nx):
            x0, x1 = xs[i], xs[i + 1]
            y0, y1 = ys[j], ys[j + 1]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            h = terrain_h(cx, cy)
            n = n2(cx * 1.35 + 4.0, cy * 1.35 - 2.0)
            hv = hash01(cx * 3.3, cy * 5.1)
            cl = sstep(1.12, 0.48, cy) * sstep(6.0, 7.3, cx)
            if cl > 0.45 and h > 0.9:
                mat = ["cliff_mid", "cliff_moss", "cliff_dark", "cliff_light"][int(hv * 4) % 4]
            elif h < WATER_Z - 0.015:
                mat = bed[int((hv * 0.6 + n * 0.2 + 0.2) * 3) % 3]
            elif h < WATER_Z + 0.14:
                mat = ["pebble", "bank", "pebble", "riverbed_light"][int(hv * 4) % 4]
            elif dist_path(cx, cy) < 0.48 + 0.12 * n:
                mat = dirt[int((hv * 0.7 + 0.15) * 3) % 3]
            else:
                if n + hv * 0.35 < -0.35:
                    mat = grass[0]
                elif n + hv * 0.35 < 0.25:
                    mat = grass[1]
                elif n + hv * 0.35 < 0.85:
                    mat = grass[2]
                else:
                    mat = grass[3] if hv > 0.5 else grass[0]
                if cx < 3.8 and 4.5 < cy < 8.2 and n < -0.1:
                    mat = "grass_blue" if hv > 0.55 else "grass_dark"
            a = j * (nx + 1) + i
            b = a + 1
            c = a + nx + 2
            d = a + nx + 1
            faces.append((a, b, c, d))
            fmats.append(mat)
    mesh_obj("terrain", verts, faces, fmats)

    # боковые срезы диорамы
    layers = [("dirt_dark", 0.0), ("cliff_dark", -0.35), ("cliff_dark", -0.9), ("stone_black", -1.55)]
    for side in range(4):
        npts = nx if side in (0, 2) else ny
        for k in range(npts):
            if side == 0:   # y = 0, наружу -y
                xa, xb = xs[k], xs[k + 1]
                ya = yb = 0.0
                outward = (0, -1)
            elif side == 1:  # x = 12, наружу +x
                xa = xb = 12.0
                ya, yb = ys[k], ys[k + 1]
                outward = (1, 0)
            elif side == 2:  # y = 10, наружу +y
                xa, xb = xs[k], xs[k + 1]
                ya = yb = 10.0
                outward = (0, 1)
            else:           # x = 0, наружу -x
                xa = xb = 0.0
                ya, yb = ys[k], ys[k + 1]
                outward = (-1, 0)
            top_a, top_b = terrain_h(xa, ya), terrain_h(xb, yb)
            base_z = -1.55
            zcuts = [max(top_a, top_b)]
            for name, zc in layers:
                zvals = [top_a, top_b, base_z, base_z]
                pass
            # полоса земли/камня с двумя слоями
            z_top = [top_a, top_b]
            z_mid = [min(top_a - 0.32, -0.02), min(top_b - 0.32, -0.02)]
            if abs(z_mid[0] - top_a) < 0.04:
                z_mid[0] = top_a - 0.2
            if abs(z_mid[1] - top_b) < 0.04:
                z_mid[1] = top_b - 0.2
            z_low = [max(base_z, min(z_mid[0], -0.35)), max(base_z, min(z_mid[1], -0.35))]
            z_bot = [max(base_z, min(z_low[0] - 0.55, -0.85)), max(base_z, min(z_low[1] - 0.55, -0.85))]
            quads = [
                ([(xa, ya, top_a), (xb, yb, top_b), (xb, yb, z_mid[1]), (xa, ya, z_mid[0])], "dirt_dark"),
                ([(xa, ya, z_mid[0]), (xb, yb, z_mid[1]), (xb, yb, z_low[1]), (xa, ya, z_low[0])], "cliff_mid"),
                ([(xa, ya, z_low[0]), (xb, yb, z_low[1]), (xb, yb, z_bot[1]), (xa, ya, z_bot[0])], "cliff_dark"),
                ([(xa, ya, z_bot[0]), (xb, yb, z_bot[1]), (xb, yb, base_z), (xa, ya, base_z)], "stone_black"),
            ]
            for vs, mname in quads:
                # гарантируем наружную нормаль
                p0, p1, p2 = Vector(vs[0]), Vector(vs[1]), Vector(vs[2])
                n = (p1 - p0).cross(p2 - p0)
                if n.dot(Vector((outward[0], outward[1], 0.15))) < 0:
                    vs = [vs[0], vs[3], vs[2], vs[1]]
                mesh_obj("skirt", vs, [(0, 1, 2, 3)], [mname])

    # река: сетка клеток, где земля ниже уровня воды
    step = 0.22
    wnx, wny = int(12 / step), int(10 / step)
    wverts, wfaces = [], []
    idx_map = {}

    def wid(i, j):
        key = (i, j)
        if key not in idx_map:
            idx_map[key] = len(wverts)
            wverts.append((i * step, j * step, WATER_Z))
        return idx_map[key]

    for j in range(wny):
        for i in range(wnx):
            cx, cy = (i + .5) * step, (j + .5) * step
            # вода уходит под берег: видимая кромка — пересечение с рельефом, без «зубцов» сетки воды
            if terrain_h(cx, cy) < WATER_Z + 0.34:
                a, b = wid(i, j), wid(i + 1, j)
                c, d = wid(i + 1, j + 1), wid(i, j + 1)
                wfaces.append((a, b, c, d))
    mesh_obj("water", wverts, wfaces, ["riverbed_mid"] * len(wfaces), group="water")


# ------------------------------------------------------------------ руины
def build_flagstones():
    cols = ["stone_dark", "stone_mid", "stone_light", "stone_warm", "stone_mid"]
    for ix in range(4):
        for iy in range(4):
            cx, cy = 7.5 + ix, 1.5 + iy
            h = hash01(ix * 2.7 + 1.1, iy * 4.3 + 0.7)
            z = flag_top(cx, cy) - 0.08
            size = 0.92 - 0.04 * hash01(ix, iy, 9)
            m = cols[int(h * 5) % 5]
            if h > 0.84:
                m = "stone_warm"
            if hash01(ix, iy, 3) > 0.86:
                m = "stone_dark"
            # слегка наклонённые/утопленные плиты
            tilt = (0.025 * (hash01(ix, iy, 5) - .5), 0.025 * (hash01(ix, iy, 6) - .5),
                    (hash01(ix, iy, 7) - .5) * 0.08)
            box("flag", (cx, cy, z), (size, size, 0.16), m, rot=tilt, bevel=0.035)
    # ступени/порог к арке
    for k, yy in enumerate((1.38, 1.22)):
        z = flag_top(9.6, 1.34) + 0.055 * (1 - k)
        box("threshold", (9.6, yy, z), (1.5, 0.16, 0.11), "stone_mid", bevel=0.03)


def wall_block(x, y, z, length=0.52, height=0.27, depth=0.42, mat="stone_mid", along="x", angle=0.0, bevel=0.04):
    if along == "x":
        size = (length, depth, height)
    else:
        size = (depth, length, height)
    return box("wall_block", (x, y, z + height / 2), size, mat, rot=(0, 0, angle), bevel=bevel)


def build_ruined_wall(x0, y0, x1, y1, heights, along="x", seed=1, group="static", base_z=None):
    rng = random.Random(seed)
    length = math.hypot(x1 - x0, y1 - y0)
    count = max(1, int(round(length / 0.56)))
    mats = ["stone_mid", "stone_dark", "stone_light", "stone_mid", "stone_warm"]
    dx, dy = (x1 - x0) / count, (y1 - y0) / count
    for i in range(count):
        cx, cy = x0 + dx * (i + .5), y0 + dy * (i + .5)
        hcol = heights[i % len(heights)] * (0.78 + 0.3 * rng.random())
        if hcol <= 0.08:
            continue
        bz = base_z if base_z is not None else terrain_h(cx, cy) + 0.02
        rows = max(1, int(math.ceil(hcol / 0.27)))
        for r in range(rows):
            if r == rows - 1 and rng.random() < 0.28:
                continue
            off = (0.04 if r % 2 else -0.03) * rng.choice((-1, 1))
            m = rng.choice(mats)
            if r == rows - 1 and rng.random() < 0.3:
                m = "stone_dark"
            ox = (dx * 0.5 * off / max(0.05, abs(dx))) if abs(dx) > abs(dy) else 0
            oy = (dy * 0.5 * off / max(0.05, abs(dy))) if abs(dy) >= abs(dx) else 0
            ang = (rng.uniform(-0.04, 0.04) + (angle_jitter_xy(y0, y1)))
            wall_block(cx + ox, cy + oy, bz + r * 0.27, length=0.56, height=0.26, depth=0.43,
                       mat=m, along=along, angle=ang)
        if rng.random() < 0.42:
            top_z = bz + rows * 0.27 - 0.02
            box("wall_cap", (cx, cy, top_z + 0.05),
                (0.60 if along == "x" else 0.47, 0.47 if along == "x" else 0.60, 0.09),
                "stone_light" if rng.random() < .5 else "stone_warm", rot=(0, 0, rng.uniform(-.06, .06)),
                bevel=0.025)


def angle_jitter_xy(y0, y1):
    return 0.0


def build_walls_and_arch():
    # левая возвратная стена (вдоль y), с проёмом к мосту ниже y≈2.8
    build_ruined_wall(7.07, 1.05, 7.07, 2.65, [1.8, 1.5, 1.1, 0.7, 0.45], along="y", seed=11)
    # задняя стена слева от арки
    build_ruined_wall(7.03, 1.08, 8.95, 1.08, [1.85, 1.55, 1.95, 1.35, 1.65], along="x", seed=12)
    # задняя стена справа от арки
    build_ruined_wall(10.25, 1.08, 11.38, 1.08, [1.6, 1.9, 1.2, 1.45], along="x", seed=13)
    # короткий передний простенок у правого края
    build_ruined_wall(11.32, 1.15, 11.32, 2.35, [1.2, 0.85, 0.55], along="y", seed=14)
    ax, wy = ARCH["center_x"], ARCH["wall_y"]
    base = flag_top(ax, wy)
    # арка: столбы и клинчатые камни
    for side in (-1, 1):
        px = ax + side * 0.76
        depth = 0.56
        for r in range(5):
            hh = 0.27
            z = base + r * 0.275
            box("arch_pillar", (px, wy, z + hh / 2), (0.46, depth, hh), "stone_mid" if r % 2 == 0 else "stone_dark",
                bevel=0.045)
        box("arch_impost", (px, wy, base + 1.39), (0.58, depth + 0.1, 0.16), "stone_light", bevel=0.035)
    # клинчатая дуга над проёмом
    stones = 7
    rad = 0.62
    for k in range(stones):
        th = math.pi * (k + 0.5) / stones
        cx = ax + math.cos(th) * rad
        cz = base + 1.52 + math.sin(th) * rad * 0.9
        if k == 5:
            box("arch_fall", (cx + 0.12, wy + 0.0, base + 0.32), (0.24, 0.34, 0.22), "stone_dark",
                rot=(0.2, 0.4, 0.5), bevel=0.03)
            continue
        mat = ["stone_mid", "stone_light", "stone_dark", "stone_mid"][k % 4]
        if k == 3:  # замковый камень
            box("arch_keystone", (cx, wy, cz + .02), (0.30, 0.61, 0.30), "stone_light",
                rot=(0, -th + math.pi / 2, 0), bevel=0.04)
            box("arch_key_rune", (cx, wy - 0.315, cz + 0.02), (0.12, 0.035, 0.12), "gold",
                rot=(0, 0, math.pi / 4))
        else:
            box("arch_stone", (cx, wy, cz), (0.23, 0.54, 0.26), mat, rot=(0, -th + math.pi / 2, 0), bevel=0.035)
    # мелкие обломки у порога и замшелые камни
    for k, (dx, dy, sx, sy, sz) in enumerate(((-1.35, .35, .28, .24, .18), (1.28, .28, .34, .22, .16),
                                               (-1.05, .52, .18, .16, .12), (1.05, .5, .2, .15, .1))):
        box("arch_rubble", (ax + dx, wy + dy, flag_top(ax + dx, wy + dy) + sz * .45),
            (sx, sy, sz), "stone_dark" if k % 2 else "stone_mid",
            rot=(rng_uniform(seed=70 + k, a=-.25, b=.25), rng_uniform(seed=80 + k, a=-.25, b=.25), k * .7),
            bevel=0.03)
    # тёмная ниша за аркой и внутренние стенки проёма
    box("niche_back", (ax, wy - 0.20, base + 0.88), (1.06, 0.10, 1.72), "niche_dark")
    for side in (-1, 1):
        box("niche_jamb", (ax + side * 0.50, wy - 0.02, base + 0.85), (0.10, 0.42, 1.62), "stone_black")
    # небольшой алтарь/постамент в нише (виден после опаления ежевики)
    box("shrine", (ax, wy - 0.07, base + 0.20), (0.46, 0.28, 0.18), "stone_dark", bevel=0.025)
    box("shrine_rune", (ax, wy - 0.02, base + 0.305), (0.18, 0.06, 0.035), "rune_gold")
    return base


def build_columns():
    def column(x, y, height, broken=False, seed=1, name="column"):
        rng = random.Random(seed)
        bz = flag_top(x, y)
        box(name + "_plinth", (x, y, bz + 0.07), (0.84, 0.84, 0.14), "stone_dark", bevel=0.04)
        box(name + "_plinth2", (x, y, bz + 0.17), (0.70, 0.70, 0.10), "stone_mid", bevel=0.035)
        cyl(name + "_torus", (x, y, bz + 0.255), 0.315, 0.08, "stone_light", verts=12, bevel=0.025)
        n = max(2, int(height // 0.33))
        z0 = bz + 0.29
        mats = ["stone_mid", "stone_light", "stone_warm", "stone_mid"]
        for k in range(n):
            z = z0 + 0.165 + k * 0.33
            if broken and k == n - 1:
                break
            if broken and k == n - 2:
                # сломанный верх последнего целого барабана
                rad = 0.235 - 0.004 * k
                cyl(name + "_drum", (x, y, z - 0.04), rad, 0.22, mats[k % 3], verts=12, bevel=0.018)
                for j in range(3):
                    th = j * 2.1 + rng.uniform(-.3, .3)
                    ico(name + "_break", (x + math.cos(th) * .10, y + math.sin(th) * .10, z + 0.10 + .04 * j),
                        rng.uniform(.08, .14), "stone_dark" if j % 2 else "stone_mid", subdiv=1,
                        scale=(1.1, .9, .65), rot=(rng.uniform(-.4, .4), rng.uniform(-.4, .4), rng.uniform(0, 3)),
                        jitter=.28, seed=seed * 7 + j)
                break
            rad = 0.235 - 0.004 * k
            m = mats[(k + seed) % len(mats)]
            cyl(name + "_drum", (x + rng.uniform(-.012, .012), y + rng.uniform(-.012, .012), z),
                rad, 0.31, m, verts=12, bevel=0.02)
            if k < n - 1:
                cyl(name + "_joint", (x, y, z + 0.16), rad + 0.012, 0.028, "stone_dark", verts=12)
            # вертикальные каннелюры-грани: тонкие тёмные вставки
            for j in range(4):
                th = j * math.pi / 2 + k * .5
                box(name + "_flute", (x + math.cos(th) * (rad - .015), y + math.sin(th) * (rad - .015), z),
                    (0.028, 0.028, 0.27), "stone_dark", rot=(0, 0, 0))
        if not broken:
            top = z0 + n * 0.33
            cyl(name + "_neck", (x, y, top + 0.02), 0.25, 0.075, "stone_light", verts=12, bevel=0.018)
            cyl(name + "_echinus", (x, y, top + 0.125), 0.25, 0.14, "stone_mid", verts=12, radius2=0.35,
                bevel=0.018)
            box(name + "_abacus", (x, y, top + 0.245), (0.72, 0.72, 0.12), "stone_light", bevel=0.04)
            box(name + "_cap_top", (x, y, top + 0.325), (0.82, 0.82, 0.05), "stone_mid", bevel=0.03)
            for sx, sy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                cyl(name + "_volute", (x + sx * .30, y + sy * .30, top + .235), 0.085, 0.09, "stone_light",
                    verts=8, rot=(math.pi / 2, 0, 0))
        # мох у подножия
        for j in range(2):
            th = rng.uniform(0, math.tau)
            leaf_clump(name + "_moss", x + math.cos(th) * .33, y + math.sin(th) * .33, bz + .26, .13,
                       "foliage_mid" if j else "foliage_dark", seed * 5 + j, flat=.5, jitter=.3)

    column(10.70, 2.85, 2.25, broken=False, seed=31, name="col_intact")
    column(7.62, 1.62, 1.38, broken=True, seed=32, name="col_broken")
    # упавшие барабаны колонны
    bz = flag_top(9.35, 4.55)
    for i, (dx, dy, ang) in enumerate(((0.0, 0.0, 0.25), (0.65, -0.12, 1.1), (0.72, 0.34, 2.0))):
        cyl("fallen_drum", (9.35 + dx, 4.55 + dy, bz + 0.21), 0.22, 0.68, "stone_mid" if i % 2 else "stone_light",
            rot=(math.pi / 2 - 0.03, 0, ang), verts=9, bevel=0.025)
    # мелкие обломки и трава у стен
    rng = random.Random(41)
    spots = [(7.6, 2.0), (8.3, 1.3), (10.7, 1.3), (11.0, 2.1), (7.2, 2.85), (9.0, 4.55), (10.0, 4.6)]
    for i, (x, y) in enumerate(spots):
        for k in range(3):
            xx = x + rng.uniform(-0.25, 0.25)
            yy = y + rng.uniform(-0.22, 0.22)
            sz = rng.uniform(0.14, 0.3)
            box("rubble", (xx, yy, flag_top(xx, yy) + sz * 0.3), (sz, sz * rng.uniform(.7, 1.1), sz * .6),
                rng.choice(["stone_mid", "stone_dark", "stone_light"]),
                rot=(rng.uniform(-.3, .3), rng.uniform(-.3, .3), rng.uniform(0, 3)), bevel=0.025)


# ------------------------------------------------------------------ мост
def build_bridge():
    cx, cy = BRIDGE["center"]
    ax, ay = BRIDGE["axis"]
    wx, wy = -ay, ax  # поперёк моста
    deck_z = BRIDGE["top_z"]
    ang_axis = math.atan2(ay, ax)
    ang_width = math.atan2(wy, wx)
    # продольные балки и опорные сваи под настилом
    for side in (-1, 1):
        bx = cx + wx * side * 0.62
        by = cy + wy * side * 0.62
        box("bridge_beam", (bx, by, deck_z - 0.075), (3.5, 0.17, 0.14), "wood_dark", rot=(0, 0, ang_axis), bevel=0.025)
        for end in (-1.0, 1.0):
            px = bx + ax * end * 1.25
            py = by + ay * end * 1.25
            cyl("bridge_pier", (px, py, deck_z - 0.42), 0.075, 0.95, "wood_dark", verts=7, bevel=0.012)
        # диагональные подкосы у свай
        for end in (-1.0, 1.0):
            sx = bx + ax * end * 1.25 + wx * side * 0.32
            sy = by + ay * end * 1.25 + wy * side * 0.32
            cyl_between("bridge_brace", (bx + ax * end * 1.25, by + ay * end * 1.25, deck_z - 0.78),
                        (sx, sy, deck_z - 0.12), 0.042, "wood_bark", radius2=0.035, verts=6)
    # доски настила (шире, чтобы по мосту проходила двухклеточная полоса)
    rng = random.Random(52)
    n = 12
    for i in range(n):
        t = -1.62 + i * (3.24 / (n - 1))
        x = cx + ax * t
        y = cy + ay * t
        z = deck_z + (0.012 if i % 2 else -0.006) + rng.uniform(-.01, .01)
        mat = ["wood_mid", "wood_light", "wood_pale", "wood_mid", "wood_light"][int(rng.random() * 5)]
        box("bridge_plank", (x, y, z), (0.245, 1.74 - rng.uniform(0, .06), 0.085), mat,
            rot=(0, 0, ang_axis + rng.uniform(-.025, .025)), bevel=0.018)
        for side in (-1, 1):
            ico("bridge_nail", (x + wx * side * 0.72, y + wy * side * 0.72, z + 0.045), 0.022,
                "iron_light", subdiv=1, jitter=0.1, seed=5200 + i * 2 + side)
    # стойки и деревянные перила вдоль оси
    for side in (-1, 1):
        for end in (-1, 1):
            px = cx + wx * side * 0.84 + ax * end * 1.62
            py = cy + wy * side * 0.84 + ay * end * 1.62
            cyl("bridge_post", (px, py, deck_z + 0.34), 0.068, 0.82, "wood_dark", verts=7, bevel=0.015)
            ico("bridge_post_cap", (px, py, deck_z + 0.77), 0.078, "wood_light", subdiv=1, jitter=0.1,
                seed=side * 2 + end)
        # верхний поручень и нижняя перекладина
        rx = cx + wx * side * 0.84
        ry = cy + wy * side * 0.84
        box("bridge_rail", (rx, ry, deck_z + 0.68), (3.35, 0.075, 0.075), "wood_light",
            rot=(0, 0, ang_axis), bevel=0.018)
        box("bridge_rail_low", (rx, ry, deck_z + 0.34), (3.25, 0.055, 0.055), "wood_mid",
            rot=(0, 0, ang_axis), bevel=0.012)
        for mid_t in (-1.12, -0.56, 0.0, 0.56, 1.12):
            px = rx + ax * mid_t
            py = ry + ay * mid_t
            cyl("bridge_baluster", (px, py, deck_z + 0.33), 0.035, 0.64, "wood_dark", verts=6)


# ------------------------------------------------------------------ растительность
def leaf_clump(name, x, y, z, r, mat, seed, flat=0.72, jitter=0.22, subdiv=1):
    rng = random.Random(seed * 7 + 3)
    ico(name, (x, y, z), r, mat, subdiv=subdiv, scale=(1.0, 1.0, flat),
        rot=(rng.uniform(-.55, .55), rng.uniform(-.55, .55), rng.uniform(0, 3.14)), jitter=jitter, seed=seed)


def tree_canopy(x, y, z0, height, radius, pal, seed, levels=5, big=False):
    """Пышная многоярусная крона из множества перекрывающихся листовых сгустков."""
    rng = random.Random(seed)
    for lv in range(levels):
        f = lv / max(1, levels - 1)
        z = z0 + height * f
        rr = radius * (0.86 - 0.34 * abs(f - 0.36))
        n = (7 if big else 5) + (1 if lv % 2 else 0)
        for k in range(n):
            if k == 0:
                ang = rng.uniform(0, math.tau)
                dist = rr * 0.06
                rad = rr * rng.uniform(.52, .66)
            else:
                ang = (k - 1) * math.tau / (n - 1) + rng.uniform(-.35, .35) + lv * .55
                dist = rr * rng.uniform(.45, .72)
                rad = rr * rng.uniform(.32, .48)
            px, py = x + math.cos(ang) * dist, y + math.sin(ang) * dist
            pz = z + rng.uniform(-rr * .20, rr * .18) + rad * .18
            t = max(0.0, min(0.999, f * .72 + (dist / max(rr, .01)) * .36 + rng.uniform(-.18, .18)))
            col = pal[min(len(pal) - 1, int(t * len(pal)))]
            leaf_clump("canopy", px, py, pz, rad, col, seed * 37 + lv * 13 + k, flat=.68, jitter=.24)
        # светлые верхние сгустки
        for k in range(2 if not big else 3):
            ang = rng.uniform(0, math.tau)
            dist = rr * rng.uniform(.22, .55)
            rad = rr * rng.uniform(.20, .30)
            px, py = x + math.cos(ang) * dist, y + math.sin(ang) * dist
            pz = z + rr * rng.uniform(.12, .35)
            col = pal[min(len(pal) - 1, len(pal) - 1 - (k % 2))]
            leaf_clump("canopy_top", px, py, pz, rad, col, seed * 71 + lv * 17 + k, flat=.72, jitter=.26)
    # отдельные свисающие/боковые веточки-листья для живой формы силуэта
    for k in range(12 if big else 7):
        ang = rng.uniform(0, math.tau)
        f = rng.uniform(.10, .72)
        z = z0 + height * f
        dist = radius * (0.72 + 0.25 * rng.random()) * (0.92 - 0.20 * f)
        rad = radius * rng.uniform(.15, .25)
        px, py = x + math.cos(ang) * dist, y + math.sin(ang) * dist
        col = pal[min(len(pal) - 1, len(pal) // 2 + rng.randint(0, max(0, len(pal) - len(pal) // 2 - 1)))]
        leaf_clump("canopy_tip", px, py, z + rng.uniform(-.15, .22), rad, col, seed * 97 + k, flat=.74, jitter=.28)


def build_tree(x, y, height, radius, palette, seed=1, lean=(0.0, 0.0), roots=False, trunk_r=0.26,
               levels=5, big=False):
    rng = random.Random(seed)
    bz = terrain_h(x, y)
    lx, ly = lean
    segs = 4 if big else 3
    pts = []
    for i in range(segs + 1):
        f = i / segs
        pts.append((x + lx * f * f, y + ly * f * f, bz + height * 0.64 * (f ** 0.92)))
    for i in range(segs):
        p0, p1 = pts[i], pts[i + 1]
        r0 = trunk_r * (1 - 0.16 * i) * (1.12 if i == 0 else 1.0)
        r1 = trunk_r * (1 - 0.16 * (i + 1))
        cyl_between("trunk", p0, p1, r0, "wood_dark" if i % 2 == 0 else "wood_bark",
                    radius2=r1, verts=10 if big else 8)
    # продольные гребни коры
    for k in range(6 if big else 3):
        th = k * math.tau / (6 if big else 3) + rng.uniform(-.25, .25)
        a = (x + math.cos(th) * trunk_r * .92, y + math.sin(th) * trunk_r * .92, bz + .10)
        ptop = pts[min(len(pts) - 2, 2)]
        b = (ptop[0] + math.cos(th) * trunk_r * .52, ptop[1] + math.sin(th) * trunk_r * .52, ptop[2] - .05)
        cyl_between("bark", a, b, trunk_r * .105, "wood_bark_light" if k % 2 else "wood_bark",
                    radius2=trunk_r * .045, verts=5)
    if roots:
        for k in range(7):
            th = k * math.tau / 7 + rng.uniform(-.22, .22)
            ln = trunk_r * rng.uniform(1.65, 2.45)
            a = (x + math.cos(th) * trunk_r * .55, y + math.sin(th) * trunk_r * .55, bz + .27)
            mid = (x + math.cos(th) * (trunk_r * .55 + ln * .55), y + math.sin(th) * (trunk_r * .55 + ln * .55),
                   bz + .11)
            b = (x + math.cos(th) * (trunk_r * .55 + ln), y + math.sin(th) * (trunk_r * .55 + ln), bz - .02)
            cyl_between("root", a, mid, trunk_r * .34, "wood_dark", radius2=trunk_r * .19, verts=6)
            cyl_between("root_tip", mid, b, trunk_r * .19, "wood_bark", radius2=trunk_r * .045, verts=6)
    tx, ty, tz = pts[-1]
    # ветви, уходящие в крону
    nb = 8 if big else 5
    for k in range(nb):
        th = k * math.tau / nb + rng.uniform(-.35, .35)
        f = rng.uniform(.25, .82)
        idx = min(len(pts) - 1, max(1, int(round(f * segs))))
        bp = pts[idx]
        start = (bp[0], bp[1], bp[2] + rng.uniform(-.15, .15))
        bl = radius * rng.uniform(.55, .95) * (0.9 if big else .82)
        end = (start[0] + math.cos(th) * bl, start[1] + math.sin(th) * bl, start[2] + rng.uniform(.12, .42))
        cyl_between("branch", start, end, trunk_r * .34, "wood_dark", radius2=trunk_r * .10, verts=6)
        if rng.random() < .72:
            th2 = th + rng.uniform(-.55, .55)
            e2 = (end[0] + math.cos(th2) * bl * .46, end[1] + math.sin(th2) * bl * .46,
                  end[2] + rng.uniform(.06, .28))
            cyl_between("twig", end, e2, trunk_r * .10, "wood_bark", radius2=trunk_r * .03, verts=5)
    tree_canopy(tx, ty, bz + height * 0.42, height * 0.62, radius, palette, seed,
                levels=levels, big=big)


def build_big_tree():
    # старый дуб на поляне слева — главный акцент
    x, y = 1.55, 5.55
    pal = ["foliage_deep", "foliage_dark", "foliage_mid", "foliage_light", "foliage_sage", "foliage_bright"]
    build_tree(x, y, 3.95, 1.68, pal, seed=61, lean=(0.22, 0.12), roots=True, trunk_r=0.38, levels=6, big=True)
    # пышные кусты вокруг корней
    bushes = [(-0.72, 0.35, .52, "foliage_mid"), (0.58, -0.52, .60, "foliage_dark"),
              (0.78, 0.55, .46, "foliage_light"), (-0.48, -0.66, .44, "foliage_dark"),
              (-0.18, 0.86, .4, "foliage_olive"), (0.95, 0.05, .36, "foliage_mid")]
    for i, (dx, dy, r, m) in enumerate(bushes):
        bx, by = x + dx, y + dy
        bz = terrain_h(bx, by)
        leaf_clump("bush", bx, by, bz + r * .52, r, m, 70 + i, flat=.72, jitter=.25)
        leaf_clump("bush_top", bx + r * .22, by - r * .12, bz + r * .76, r * .56,
                   "foliage_light" if i % 2 else "foliage_sage", 170 + i, flat=.76, jitter=.25)
    # грибы у корней
    for i, (dx, dy, cap) in enumerate(((-0.58, -0.2, "mushroom_cap"), (-0.43, -0.35, "mushroom_red"),
                                        (0.34, 0.18, "mushroom_cap"), (0.48, 0.30, "mushroom_red"),
                                        (-0.22, -0.52, "mushroom_cap"))):
        bx, by = x + dx, y + dy
        bz = terrain_h(bx, by)
        s = 1.0 if i % 2 else .72
        cyl("mushroom_stem", (bx, by, bz + .06 * s), .026 * s, .13 * s, "mushroom_stem", verts=6)
        ico("mushroom_cap", (bx, by, bz + .145 * s), .082 * s, cap, subdiv=1, scale=(1, 1, .5),
            jitter=.15, seed=80 + i)
        if cap == "mushroom_red":
            ico("mushroom_spot", (bx + .025, by - .015, bz + .185 * s), .018 * s, "mushroom_spot",
                subdiv=1, jitter=.1, seed=95 + i)


def build_pine(px, py, height=3.0, radius=1.0, seed=90, tiers=5):
    rng = random.Random(seed)
    bz = terrain_h(px, py)
    pal = ["pine_dark", "pine_mid", "pine_light"]
    cyl("pine_trunk", (px, py, bz + height * .42), radius * .16, height * .84, "wood_dark", verts=7,
        radius2=radius * .07)
    for k in range(tiers):
        f = k / max(1, tiers - 1)
        z = bz + height * (0.27 + 0.68 * f)
        rr = radius * (1.02 - 0.62 * f)
        n = 4 if k < tiers - 2 else 3
        for j in range(n):
            ang = j * math.tau / n + k * .72 + rng.uniform(-.2, .2)
            dist = rr * (.30 if n > 1 else 0)
            leaf_clump("pine_tier", px + math.cos(ang) * dist, py + math.sin(ang) * dist,
                       z + rng.uniform(-.07, .07), rr * rng.uniform(.62, .78), pal[k % 3],
                       seed * 17 + k * 7 + j, flat=.55, jitter=.26)
        if k in (1, 3):
            ico("pine_tip", (px + rng.uniform(-.1, .1), py + rng.uniform(-.1, .1), z + rr * .24),
                rr * .42, "pine_tip" if k == 3 else "pine_light", subdiv=1, scale=(1, 1, .7),
                jitter=.2, seed=seed + k)
    cyl("pine_spire", (px, py, bz + height * .98), radius * .10, height * .22, "pine_tip", verts=6, radius2=.015)


def build_other_trees():
    # второе дерево у левого края
    build_tree(0.95, 8.35, 2.85, 1.18, ["foliage_dark", "foliage_mid", "foliage_olive", "foliage_light",
                                         "foliage_warm"], seed=62, lean=(-.15, .12), trunk_r=0.24, levels=5)
    # сосны и кусты на скале за руинами
    build_pine(8.05, 0.42, 2.95, 1.0, seed=90)
    build_pine(10.65, 0.52, 2.35, 0.78, seed=91, tiers=4)
    # небольшое дерево на дальнем левом склоне (не в воде)
    build_tree(1.12, 3.55, 2.55, 1.04, ["foliage_deep", "foliage_dark", "foliage_mid", "foliage_olive",
                                         "foliage_light"], seed=63, lean=(.12, -.08), trunk_r=0.21, levels=4)


def build_bushes_and_rocks():
    rng = random.Random(103)
    bushes = [
        (4.35, 8.55, .48, "foliage_dark"), (2.75, 9.15, .42, "foliage_mid"), (1.1, 9.35, .5, "foliage_dark"),
        (2.25, 4.9, .44, "foliage_mid"), (3.05, 5.15, .36, "foliage_dark"), (4.95, 8.0, .38, "foliage_mid"),
        (11.15, 5.55, .36, "foliage_mid"), (0.95, 3.85, .34, "foliage_dark"),
        (3.85, 9.35, .34, "foliage_olive"), (5.35, 6.45, .30, "foliage_mid"), (0.75, 5.05, .32, "foliage_dark"),
    ]
    for i, (x, y, r, m) in enumerate(bushes):
        bz = terrain_h(x, y)
        leaf_clump("bush", x, y, bz + r * .50, r, m, 110 + i, flat=.72, jitter=.25)
        leaf_clump("bush_side", x - r * .32, y + r * .2, bz + r * .44, r * .62, m, 210 + i, flat=.72, jitter=.28)
        leaf_clump("bush_top", x + r * .16, y - r * .12, bz + r * .76, r * .54,
                   "foliage_light" if i % 3 else "foliage_olive", 310 + i, flat=.76, jitter=.25)
    rocks = [
        (5.12, 3.5, .42, "stone_mid"), (6.55, 6.7, .5, "stone_dark"), (8.55, 7.35, .62, "stone_dark"),
        (4.15, 5.35, .34, "stone_mid"), (9.65, 6.05, .46, "stone_dark"), (1.05, 7.35, .4, "stone_mid"),
        (11.15, 5.45, .42, "stone_mid"), (2.15, 3.65, .38, "stone_mid"), (10.85, 7.0, .34, "stone_mid"),
        (4.55, 4.25, .3, "stone_dark"), (7.75, 6.35, .34, "stone_mid"), (1.75, 6.35, .28, "stone_dark"),
    ]
    for i, (x, y, r, m) in enumerate(rocks):
        bz = terrain_h(x, y)
        ico("boulder", (x, y, bz + r * .46), r, m, subdiv=1, scale=(1.15, .95, .78),
            rot=(rng.uniform(-.2, .2), rng.uniform(-.2, .2), rng.uniform(0, 3)), jitter=.28, seed=130 + i)
        ang = rng.uniform(0, math.tau)
        ico("boulder_small", (x + math.cos(ang) * r * 1.15, y + math.sin(ang) * r * 1.15, bz + r * .22),
            r * rng.uniform(.32, .46), "stone_mid" if i % 2 else "stone_dark", subdiv=1,
            scale=(1.1, 1.0, .72), rot=(0, 0, rng.uniform(0, 3)), jitter=.3, seed=230 + i)
        if i % 2 == 0:
            ico("boulder_moss", (x + rng.uniform(-.1, .1), y + rng.uniform(-.08, .08), bz + r * .82),
                r * .58, "cliff_moss", subdiv=1, scale=(1.12, 1.0, .24), jitter=.28, seed=330 + i)
    # скальные глыбы на заднем плане (за руинами)
    cliff_rocks = [
        (6.25, 0.42, 1.05, 1.25, "cliff_mid"), (7.15, 0.28, 1.15, 1.5, "cliff_dark"),
        (8.45, 0.22, 0.95, 1.55, "cliff_mid"), (9.55, 0.25, 0.9, 1.35, "cliff_moss"),
        (10.65, 0.3, 0.98, 1.45, "cliff_mid"), (11.55, 0.45, 0.95, 1.25, "cliff_dark"),
        (6.95, 0.65, 0.7, 1.0, "cliff_mid"), (10.15, 0.62, 0.62, 0.95, "cliff_mid"),
    ]
    for i, (x, y, r, h, m) in enumerate(cliff_rocks):
        bz = terrain_h(x, y)
        ico("cliff_rock", (x, y, bz + h * .32), r, m, subdiv=2, scale=(1.15, 1.0, h / r * .9),
            rot=(rng.uniform(-.15, .15), rng.uniform(-.15, .15), rng.uniform(0, 3)), jitter=.22, seed=150 + i)
        for k in range(2):
            ang = rng.uniform(0, math.tau)
            ico("cliff_shelf", (x + math.cos(ang) * r * .55, y + math.sin(ang) * r * .45,
                                bz + h * rng.uniform(.34, .64)),
                r * rng.uniform(.34, .5), "cliff_mid" if k else m, subdiv=1,
                scale=(1.15, 1.0, .62), rot=(rng.uniform(-.2, .2), rng.uniform(-.2, .2), rng.uniform(0, 3)),
                jitter=.28, seed=450 + i * 3 + k)
        ico("cliff_moss", (x + rng.uniform(-.2, .2), y + rng.uniform(-.12, .12), bz + h * .78),
            r * .6, "cliff_moss", subdiv=1, scale=(1.1, 1.0, .25), jitter=.25, seed=170 + i)
        leaf_clump("cliff_shrub", x - r * .35, y + r * .2, bz + h * .82, r * .28,
                   "foliage_mid" if i % 2 else "foliage_light", 550 + i, flat=.75, jitter=.28)
    for i, (x, y) in enumerate(((6.6, 0.58), (7.65, 0.52), (9.0, 0.5), (10.2, 0.72), (11.2, 0.66))):
        bz = terrain_h(x, y)
        leaf_clump("cliff_bush", x, y, bz + .25, .34, "foliage_dark" if i % 2 else "foliage_mid",
                   620 + i, flat=.7, jitter=.28)


def build_grass_and_flowers():
    rng = random.Random(211)
    verts, faces, fmats = [], [], []
    blade_mats = ["foliage_mid", "foliage_light", "foliage_olive", "grass_mid", "grass_light", "grass_olive"]

    def add_blade(x, y, z, h, w, ang, mat):
        dx, dy = math.cos(ang) * w, math.sin(ang) * w
        lean = (math.cos(ang * 1.7) * h * .25, math.sin(ang * 1.7) * h * .25)
        px, py = -math.sin(ang) * w * .45, math.cos(ang) * w * .45
        base = len(verts)
        verts.extend([(x - px, y - py, z), (x + px, y + py, z), (x + lean[0], y + lean[1], z + h)])
        faces.append((base, base + 1, base + 2))
        fmats.append(mat)

    def on_map_ok(x, y):
        if not (0.4 < x < 11.6 and 0.4 < y < 9.6):
            return False
        h = terrain_h(x, y)
        if h < WATER_Z + 0.03 or h > 1.1:
            return False
        if math.hypot(x - HERO_START[0], y - HERO_START[1]) < 0.45:
            return False
        if math.hypot(x - SECRET["slab"][0], y - SECRET["slab"][1]) < 0.7:
            return False
        # не в руинах на плитах
        if 6.9 < x < 11.2 and 0.9 < y < 5.2:
            return False
        if dist_path(x, y) < 0.32:
            return False
        return True

    # трава на поляне и по краям
    for k in range(120):
        x, y = rng.uniform(0.5, 11.3), rng.uniform(0.5, 9.5)
        if not on_map_ok(x, y):
            continue
        z = terrain_h(x, y) + 0.01
        n = rng.randint(3, 6)
        for b in range(n):
            bx = x + rng.uniform(-.13, .13)
            by = y + rng.uniform(-.13, .13)
            add_blade(bx, by, z, rng.uniform(.16, .42), rng.uniform(.04, .075), rng.uniform(0, 6.28),
                      rng.choice(blade_mats))
    # высокий тростник у воды
    for k in range(95):
        x, y = rng.uniform(0.5, 11.4), rng.uniform(0.5, 9.5)
        s = x - y - 0.7
        h = terrain_h(x, y)
        if not (1.55 < abs(s) < 2.55 and WATER_Z - 0.05 < h < WATER_Z + 0.3):
            continue
        if dist_path(x, y) < 0.7:
            continue
        z = h + 0.01
        for b in range(rng.randint(2, 4)):
            bx, by = x + rng.uniform(-.15, .15), y + rng.uniform(-.15, .15)
            add_blade(bx, by, z, rng.uniform(.45, .85), rng.uniform(.035, .07), rng.uniform(0, 6.28),
                      rng.choice(["reed", "reed_dark", "foliage_dark"]))
            if rng.random() < 0.35:  # коричневая верхушка камыша
                base = len(verts)
                add_blade(bx, by, z + rng.uniform(.48, .8), .09, .045, rng.uniform(0, 6.28), "wood_mid")
    mesh_obj("grass", verts, faces, fmats)

    # цветы: маленькие ромбы-лепестки, два треугольника крест-накрест
    fverts, ffaces, fmats2 = [], [], []
    fcols = ["flower_white", "flower_blue", "flower_gold"]
    for k in range(46):
        x, y = rng.uniform(0.7, 10.9), rng.uniform(0.5, 9.4)
        if not on_map_ok(x, y):
            continue
        s = x - y - 0.7
        if abs(s) < 2.0 or dist_path(x, y) < 0.7:
            continue
        if not (x < 5.3 or rng.random() < 0.3):
            continue
        z = terrain_h(x, y) + rng.uniform(.10, .22)
        r = rng.uniform(.045, .075)
        col = rng.choice(fcols)
        for ang in (0.4, 1.9):
            dx, dy = math.cos(ang) * r, math.sin(ang) * r
            q = len(fverts)
            fverts.extend([(x - dx, y - dy, z), (x + dx, y + dy, z), (x, y, z + r * 1.1)])
            ffaces.append((q, q + 1, q + 2))
            fmats2.append(col)
    if fverts:
        mesh_obj("flowers", fverts, ffaces, fmats2)


def build_undergrowth():
    rng = random.Random(777)
    # папоротники: несколько изогнутых листов-перьев из треугольников
    fverts, ffaces, fmats = [], [], []
    fern_pal = ["fern_dark", "fern_mid", "fern_light", "foliage_mid"]
    fern_spots = [
        (2.7, 5.05, .55), (0.88, 6.05, .6), (1.55, 6.95, .52), (2.65, 6.35, .48), (2.05, 4.55, .58),
        (1.55, 8.85, .58), (0.42, 7.82, .55), (1.58, 3.95, .5), (0.72, 2.98, .58), (4.72, 8.48, .46),
        (3.05, 5.35, .45), (5.35, 7.45, .5), (7.55, 2.85, .38), (10.95, 2.15, .35), (1.85, 7.95, .42),
        (3.15, 7.62, .36), (6.28, 5.2, .42), (5.75, 8.55, .45),
    ]

    def add_fern(x, y, size, seed):
        r2 = random.Random(seed)
        bz = terrain_h(x, y)
        blades = r2.randint(6, 9)
        for b in range(blades):
            ang = b * math.tau / blades + r2.uniform(-.28, .28)
            ln = size * r2.uniform(.72, 1.18)
            w = size * r2.uniform(.16, .24)
            segs = 3
            pts = []
            for s_i in range(segs + 1):
                t = s_i / segs
                radial = ln * t * t if s_i > 1 else ln * t * .8
                z = bz + 0.02 + ln * (0.55 * t - 0.52 * t * t) + (0.16 * ln if s_i == 0 else 0)
                pts.append((x + math.cos(ang) * radial, y + math.sin(ang) * radial, z))
            col = fern_pal[(b + r2.randint(0, 2)) % len(fern_pal)]
            for s_i in range(segs):
                a0, a1 = pts[s_i], pts[s_i + 1]
                w0, w1 = w * (1 - s_i / segs * .7), w * (1 - (s_i + 1) / segs * .7)
                nx, ny = -math.sin(ang), math.cos(ang)
                p0l = (a0[0] - nx * w0, a0[1] - ny * w0, a0[2])
                p0r = (a0[0] + nx * w0, a0[1] + ny * w0, a0[2])
                p1l = (a1[0] - nx * w1, a1[1] - ny * w1, a1[2])
                p1r = (a1[0] + nx * w1, a1[1] + ny * w1, a1[2])
                q = len(fverts)
                fverts.extend([p0l, p0r, p1r, p1l])
                ffaces.extend([(q, q + 1, q + 2), (q, q + 2, q + 3)])
                fmats.extend([col, col])

    for i, (x, y, sz) in enumerate(fern_spots):
        add_fern(x, y, sz, 800 + i)
    # листья-подстилка под деревьями
    for i in range(90):
        x, y = rng.uniform(0.6, 11.2), rng.uniform(0.5, 9.4)
        if not (terrain_h(x, y) > WATER_Z + 0.08 and terrain_h(x, y) < 0.82):
            continue
        if 6.9 < x < 11.2 and 0.9 < y < 5.2:
            continue
        # чаще под деревьями
        if min(math.hypot(x - 1.55, y - 5.55), math.hypot(x - 0.95, y - 8.35)) > 2.4 and rng.random() < .72:
            continue
        z = terrain_h(x, y) + 0.022
        r = rng.uniform(.035, .07)
        ang = rng.uniform(0, math.tau)
        col = rng.choice(["foliage_olive", "wood_light", "foliage_warm", "foliage_mid"])
        q = len(fverts)
        fverts.extend([(x - math.cos(ang) * r, y - math.sin(ang) * r, z),
                       (x + math.cos(ang) * r, y + math.sin(ang) * r, z),
                       (x + math.cos(ang + 1.2) * r * .7, y + math.sin(ang + 1.2) * r * .7, z)])
        ffaces.append((q, q + 1, q + 2))
        fmats.append(col)
    mesh_obj("undergrowth", fverts, ffaces, fmats)

    # старое упавшее бревно на поляне с мхом и грибами
    ax, ay = 4.02, 8.05
    bx, by = 5.28, 8.42
    az, bz2 = terrain_h(ax, ay) + 0.17, terrain_h(bx, by) + 0.17
    cyl_between("fallen_log", (ax, ay, az), (bx, by, bz2), 0.19, "wood_bark", radius2=0.155, verts=9)
    for px, py, pz, sgn in ((ax, ay, az, -1), (bx, by, bz2, 1),):
        ln = 0.045
        cx = px - (bx - ax) * 0.038 * sgn * 1.0
        cy = py - (by - ay) * 0.038 * sgn * 1.0
        cyl_between("log_cut", (cx - (bx - ax) * 0.04, cy - (by - ay) * 0.04, pz),
                    (cx + (bx - ax) * 0.04, cy + (by - ay) * 0.04, pz), 0.175, "wood_cut",
                    radius2=0.17, verts=9)
    for k in range(3):
        t = .2 + k * .28
        px, py = ax + (bx - ax) * t, ay + (by - ay) * t
        leaf_clump("log_moss", px, py, terrain_h(px, py) + 0.34, 0.2, "foliage_mid" if k % 2 else "cliff_moss",
                   860 + k, flat=.35, jitter=.3)
    # отломанная ветка и грибы на бревне
    cyl_between("log_branch", (ax + .45, ay + .1, az + .08), (ax + .72, ay - .18, az + .38), 0.055, "wood_dark",
                radius2=0.022, verts=5)
    for k, t in enumerate((.35, .68)):
        px, py = ax + (bx - ax) * t, ay + (by - ay) * t
        pz = terrain_h(px, py) + 0.33
        cyl("log_mush_stem", (px, py, pz + .03), .016, .07, "mushroom_stem", verts=5)
        ico("log_mush", (px, py, pz + .075), .052, "mushroom_cap" if k else "mushroom_red", subdiv=1,
            scale=(1, 1, .5), jitter=.2, seed=870 + k)

    # кувшинки и камешки у воды
    pads = [(2.6, 3.4), (3.1, 3.9), (2.2, 2.8), (7.1, 8.0), (7.6, 8.6), (8.2, 8.25), (4.75, 2.1), (5.3, 2.6),
            (8.35, 6.55), (8.85, 6.1)]
    for i, (x, y) in enumerate(pads):
        if terrain_h(x, y) > WATER_Z - 0.03:
            continue
        r = rng.uniform(.11, .20)
        z = WATER_Z + 0.022
        cyl("lily_pad", (x, y, z), r, 0.022, "lily" if i % 2 else "lily_light", verts=8,
            rot=(0, 0, rng.uniform(0, 3)))
        if i in (1, 4, 8):
            ico("lily_flower", (x + r * .25, y - r * .2, z + .07), .055, "flower_white", subdiv=1,
                scale=(1, 1, .8), jitter=.15, seed=890 + i)
    for i in range(34):
        x, y = rng.uniform(0.5, 11.4), rng.uniform(0.5, 9.5)
        s = x - y - 0.7
        if not (1.7 < abs(s) < 2.65):
            continue
        h = terrain_h(x, y)
        if not (WATER_Z - 0.03 < h < WATER_Z + 0.25):
            continue
        r = rng.uniform(.05, .12)
        ico("pebble", (x, y, h + r * .35), r, "pebble" if i % 2 else "stone_mid", subdiv=1,
            scale=(1.15, .95, .65), rot=(0, 0, rng.uniform(0, 3)), jitter=.3, seed=900 + i)


def build_ivy_and_details():
    rng = random.Random(301)
    # плющ на стенах и арке
    for i in range(52):
        if i < 18:
            x = 7.08 + rng.uniform(0.0, 0.95) * (i % 2)
            y = 1.27 + rng.uniform(0.02, 0.08)
            z = rng.uniform(0.55, 1.85)
        elif i < 34:
            x = 8.0 + rng.uniform(0.0, 0.95)
            y = 1.28
            z = rng.uniform(0.75, 1.75)
        elif i < 44:
            x = 10.35 + rng.uniform(0.0, 0.95)
            y = 1.28
            z = rng.uniform(0.55, 1.65)
        else:
            x = 7.08 + rng.uniform(-.14, .16)
            z = rng.uniform(.55, 1.65)
            y = 1.15 + rng.uniform(.0, 1.2)
        m = rng.choice(["foliage_dark", "foliage_mid", "foliage_olive", "foliage_sage"])
        leaf_clump("ivy", x, y, z, rng.uniform(.10, .20), m, 310 + i, flat=.9, jitter=.3)
    # моховые шапки на верхушках стен
    wall_tops = [(7.6, 1.08, 0.55), (8.2, 1.08, 0.72), (8.7, 1.08, 0.55), (10.55, 1.08, 0.7),
                 (10.95, 1.08, 0.48), (7.07, 1.55, 0.5), (7.07, 2.1, 0.42), (11.32, 1.5, 0.42)]
    for i, (x, y, z) in enumerate(wall_tops):
        leaf_clump("wall_moss", x + rng.uniform(-.12, .12), y + rng.uniform(-.06, .06), z, rng.uniform(.13, .2),
                   ["foliage_dark", "foliage_mid", "foliage_olive"][i % 3], 360 + i, flat=.36, jitter=.3)
        leaf_clump("wall_moss2", x + rng.uniform(-.18, .18), y + rng.uniform(-.05, .05), z + .03,
                   rng.uniform(.09, .14), "foliage_mid" if i % 2 else "foliage_dark", 380 + i,
                   flat=.4, jitter=.3)
    # тонкие лианы, свисающие с арки
    for i in range(5):
        x = 9.18 + i * 0.21 + rng.uniform(-.04, .04)
        cyl("vine", (x, 1.20, 1.63 - rng.uniform(0, .15)), .026, rng.uniform(.45, .9), "foliage_dark", verts=5,
            radius2=.015, rot=(rng.uniform(-.15, .15), rng.uniform(-.15, .15), 0))
        for k in range(3):
            ico("vine_leaf", (x + rng.uniform(-.12, .12), 1.19 + rng.uniform(-.04, .04),
                              1.45 - k * .18 + rng.uniform(-.05, .05)), .07, "foliage_mid", subdiv=1,
                scale=(1.3, .5, .8), jitter=.2, seed=330 + i * 7 + k)


# ------------------------------------------------------------------ объекты: факелы, бочка, секрет, ежевика
def add_flame(pos, scale=1.0, kind="brazier", light=(255, 155, 74), radius=4.2, intensity=1.0):
    OUT_META.setdefault("flames", []).append({"pos": list(pos), "scale": scale, "kind": kind})
    OUT_META.setdefault("lights", []).append({"pos": [pos[0], pos[1], pos[2] + .05], "color": list(light),
                                                "radius": radius, "intensity": intensity})


def build_torches():
    # деревянный столб с чашей у тропы на поляне
    x, y = TORCHES[0]["pos"]
    bz = terrain_h(x, y)
    for k in range(3):
        th = k * 2.1 + .4
        ico("torch_stone", (x + math.cos(th) * .22, y + math.sin(th) * .22, bz + .05), .11,
            "stone_mid" if k % 2 else "stone_dark", subdiv=1, scale=(1.2, 1, .65), jitter=.25, seed=380 + k)
    cyl("torch_post", (x, y, bz + .55), .085, 1.08, "wood_dark", verts=8, radius2=.065, bevel=.014)
    for zz in (.26, .72, .98):
        cyl("torch_ring", (x, y, bz + zz), .098, .045, "iron", verts=8)
    box("torch_brace", (x, y, bz + .96), (0.26, 0.07, 0.07), "iron", rot=(0, 0, .25))
    box("torch_brace2", (x, y, bz + .96), (0.26, 0.07, 0.07), "iron", rot=(0, 0, -.55))
    cyl("torch_bowl", (x, y, bz + 1.09), .20, .16, "iron", verts=12, radius2=.30)
    cyl("torch_rim", (x, y, bz + 1.175), .30, .05, "iron_light", verts=12, radius2=.27)
    cyl("torch_coal", (x, y, bz + 1.19), .18, .05, "coal", verts=10, radius2=.05)
    for k in range(7):
        th = k * .9
        ico("coal_glow", (x + math.cos(th) * .09, y + math.sin(th) * .09, bz + 1.21 + .015 * (k % 2)), .042,
            "coal_hot" if k % 2 else "coal", subdiv=1, jitter=.22, seed=400 + k)
    add_flame((x, y, bz + 1.28), 0.95, "post", radius=4.0, intensity=1.05)

    for idx, t in enumerate(TORCHES[1:], 1):
        x, y = t["pos"]
        bz = flag_top(x, y)
        s = t["scale"]
        box("brazier_base", (x, y, bz + .07 * s), (.62 * s, .62 * s, .14 * s), "stone_dark", bevel=.04)
        box("brazier_base2", (x, y, bz + .17 * s), (.50 * s, .50 * s, .09 * s), "stone_mid", bevel=.035)
        cyl("brazier_band", (x, y, bz + .24 * s), .23 * s, .07 * s, "stone_light", verts=10)
        cyl("brazier_pedestal", (x, y, bz + .52 * s), .17 * s, .58 * s, "stone_light", verts=12, radius2=.14 * s,
            bevel=.02)
        for k in range(4):
            th = k * math.pi / 2 + .4
            cyl("brazier_flute", (x + math.cos(th) * .155 * s, y + math.sin(th) * .155 * s, bz + .52 * s),
                .024 * s, .46 * s, "stone_mid", verts=6)
        cyl("brazier_neck", (x, y, bz + .82 * s), .21 * s, .07 * s, "iron", verts=12)
        cyl("brazier_bowl", (x, y, bz + .955 * s), .16 * s, .20 * s, "iron", verts=12, radius2=.35 * s)
        cyl("brazier_rim", (x, y, bz + 1.065 * s), .35 * s, .055 * s, "iron_light", verts=12, radius2=.32 * s)
        for k in range(6):
            th = k * math.tau / 6
            box("brazier_rivet", (x + math.cos(th) * .345 * s, y + math.sin(th) * .345 * s, bz + 1.065 * s),
                (.045 * s, .045 * s, .07 * s), "iron_light", rot=(0, 0, th), bevel=.008)
        cyl("brazier_coal", (x, y, bz + 1.09 * s), .25 * s, .05 * s, "coal", verts=12, radius2=.05)
        for k in range(8):
            th = k * .785
            ico("coal_glow", (x + math.cos(th) * .12 * s, y + math.sin(th) * .12 * s, bz + 1.125 * s + .015 * (k % 2)),
                .052 * s, "coal_hot" if k % 2 else "coal", subdiv=1, jitter=.24, seed=410 + idx * 10 + k)
        add_flame((x, y, bz + 1.20 * s), 1.05 * s, "brazier", radius=4.3, intensity=1.0)


def build_oil_barrel_and_bramble(arch_base):
    x, y = OIL_BARREL
    bz = flag_top(x, y)
    rng = random.Random(501)
    # лужа масла вокруг бочки
    pts = []
    for i in range(12):
        th = i * math.tau / 12
        r = 0.38 + 0.07 * math.sin(i * 2.1)
        pts.append((x + math.cos(th) * r, y + math.sin(th) * r, bz + 0.012))
    mesh_obj("oil_puddle", pts + [(x, y, bz + 0.012)],
             [(12, i, (i + 1) % 12) for i in range(12)], ["oil"] * 12, group="static")
    # бочка: клёпки с чередованием дерева, обручи, заклёпки, краник
    segs = 16
    ring_z = [0.0, 0.15, 0.33, 0.51, 0.66]
    ring_r = [0.225, 0.275, 0.298, 0.272, 0.220]
    bverts, bfaces, bmats = [], [], []
    stave_mats = ["wood_mid", "wood_dark", "wood_light", "wood_mid", "wood_pale", "wood_dark"]
    for ri, (zz, rr) in enumerate(zip(ring_z, ring_r)):
        for si in range(segs):
            th = si * math.tau / segs
            bverts.append((x + math.cos(th) * rr, y + math.sin(th) * rr, bz + zz))
    for ri in range(len(ring_z) - 1):
        for si in range(segs):
            a = ri * segs + si
            b = ri * segs + (si + 1) % segs
            c = (ri + 1) * segs + (si + 1) % segs
            d = (ri + 1) * segs + si
            bfaces.append((a, b, c, d))
            bmats.append(stave_mats[si % len(stave_mats)])
    # крышка и дно
    top_center = len(bverts)
    bverts.append((x, y, bz + 0.655))
    for si in range(segs):
        a = (len(ring_z) - 1) * segs + si
        b = (len(ring_z) - 1) * segs + (si + 1) % segs
        bfaces.append((a, b, top_center))
        bmats.append("wood_dark" if si % 2 else "wood_mid")
    bot_center = len(bverts)
    bverts.append((x, y, bz + 0.005))
    for si in range(segs):
        a = si
        b = (si + 1) % segs
        bfaces.append((b, a, bot_center))
        bmats.append("wood_dark")
    mesh_obj("barrel_body", bverts, bfaces, bmats)
    for zz, rr in ((.12, .286), (.33, .305), (.565, .268)):
        cyl("barrel_hoop", (x, y, bz + zz), rr, .048, "iron", verts=segs, bevel=.01)
        for k in range(4):
            th = k * math.pi / 2 + .3
            ico("barrel_nail", (x + math.cos(th) * (rr + .01), y + math.sin(th) * (rr + .01), bz + zz),
                .022, "iron_light", subdiv=1, jitter=.1, seed=505 + k)
    cyl("barrel_lid", (x, y, bz + .667), .205, .028, "wood_cut", verts=12)
    for k in range(2):
        box("barrel_lid_plank", (x - .06 + k * .12, y, bz + .682), (.025, .36, .012), "wood_dark",
            rot=(0, 0, .08 if k else -.08))
    ico("barrel_bung", (x + .17, y - .17, bz + .58), .055, "wood_dark", subdiv=1, jitter=.1, seed=502)
    # краник
    cyl_between("barrel_tap", (x - .21, y + .16, bz + .22), (x - .34, y + .26, bz + .20), .036, "iron",
                radius2=.028, verts=7)
    box("barrel_tap_handle", (x - .33, y + .26, bz + .27), (.035, .17, .035), "wood_dark", rot=(0, .4, .6))
    for k in range(3):
        th = k * 2.2
        ico("barrel_spill", (x - .39 + math.cos(th) * .09, y + .30 + math.sin(th) * .07, bz + .018),
            .06, "oil", subdiv=1, scale=(1.2, 1.0, .08), jitter=.2, seed=508 + k)
    # ручеёк масла от бочки к арке
    z = flag_top(9.6, 2.1) + 0.02
    for i in range(len(TRAIL_PTS) - 1):
        ax, ay = TRAIL_PTS[i]
        bx, by = TRAIL_PTS[i + 1]
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln, dx / ln
        w0 = 0.065 + 0.025 * math.sin(i * 1.7)
        w1 = 0.065 + 0.025 * math.sin((i + 1) * 1.7)
        z0, z1 = flag_top(ax, ay) + .022, flag_top(bx, by) + .022
        vs = [(ax + nx * w0, ay + ny * w0, z0), (ax - nx * w0, ay - ny * w0, z0),
              (bx - nx * w1, by - ny * w1, z1), (bx + nx * w1, by + ny * w1, z1)]
        mesh_obj("oil_trail", vs, [(0, 1, 2, 3)], ["oil"], group="oil_trail")

    # ежевика/колючие лозы в проёме арки
    ax, wy = ARCH["center_x"], ARCH["wall_y"]
    rng = random.Random(520)
    for i in range(34):
        cx = ax + rng.uniform(-.48, .48)
        cz = arch_base + rng.uniform(.08, 1.55)
        cy = wy + rng.uniform(-.10, .10)
        ln = rng.uniform(.35, .85)
        r0 = rng.uniform(.022, .04)
        obj = cyl("bramble_branch", (cx, cy, cz), r0, ln, rng.choice(["foliage_dark", "wood_dark", "pine_dark"]),
                  group="bramble", verts=5, radius2=r0 * .4)
        obj.rotation_euler = (rng.uniform(-1.1, 1.1), rng.uniform(-1.1, 1.1), rng.uniform(0, 3.14))
    for i in range(18):
        cx = ax + rng.uniform(-.46, .46)
        cz = arch_base + rng.uniform(.15, 1.5)
        cy = wy + rng.uniform(-.12, .10)
        ico("bramble_leaf", (cx, cy, cz), rng.uniform(.08, .15), rng.choice(["foliage_dark", "foliage_mid", "pine_mid"]),
            group="bramble", subdiv=1, scale=(1.25, .45, .95), rot=(rng.uniform(-.6, .6), rng.uniform(-.6, .6),
                                                                     rng.uniform(0, 3)), jitter=.25, seed=540 + i)


def build_secret():
    x, y = SECRET["slab"]
    bz = terrain_h(x, y)
    # каменная рамка-люк вокруг плиты: резные блоки и угловые замки
    rng = random.Random(599)
    for i, (dx, dy, sx, sy) in enumerate(((0, -.47, 1.14, .15), (0, .47, 1.14, .15),
                                           (-.56, 0, .15, .94), (.56, 0, .15, .94))):
        box("secret_rim", (x + dx, y + dy, bz - .005), (sx, sy, .17),
            ["stone_mid", "stone_light", "stone_mid", "stone_dark"][i], bevel=.035, segments=2)
    for sx, sy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        box("secret_corner", (x + sx * .50, y + sy * .40, bz + .01), (.20, .20, .18), "stone_dark",
            rot=(0, 0, rng.uniform(-.15, .15)), bevel=.035)
    # сама треснувшая плита (динамическая группа)
    box("secret_slab", (x, y, bz + .075), (.98, .84, .16), "stone_light", group="secret_slab",
        rot=(0.02, -0.025, 0.10), bevel=.045, segments=2)
    for k, (dx, dy, ang, ln) in enumerate(((-.14, -.08, .6, .48), (.11, .12, -.25, .34), (.02, -.22, 1.1, .24),
                                            (-.25, .18, -.8, .22), (.26, -.16, .35, .18))):
        box("secret_crack", (x + dx, y + dy, bz + .158), (ln, .026, .014), "stone_black", group="secret_slab",
            rot=(0, 0, ang))
    box("secret_mark", (x + .02, y + .02, bz + .162), (.18, .05, .014), "gold", group="secret_slab",
        rot=(0, 0, .78))
    box("secret_mark2", (x + .02, y + .02, bz + .162), (.05, .18, .014), "gold", group="secret_slab",
        rot=(0, 0, .78))
    for k in range(4):
        th = k * 1.57 + .4
        leaf_clump("secret_moss", x + math.cos(th) * .60, y + math.sin(th) * .52, bz + .10,
                   .14, "foliage_dark" if k % 2 else "foliage_mid", 600 + k, flat=.44, jitter=.3)
    # сундук-тайник (скрыт до открытия)
    cz = bz + .11
    g = "secret_chest"
    box("chest_body", (x, y, cz + .13), (.58, .42, .26), "wood_mid", group=g, bevel=.04, segments=2)
    for k in range(3):
        box("chest_plank", (x - .18 + k * .18, y - .215, cz + .14), (.015, .012, .20), "wood_dark", group=g)
    box("chest_lid_base", (x, y, cz + .29), (.61, .45, .075), "wood_light", group=g, bevel=.03, segments=2)
    cyl("chest_lid_round", (x, y, cz + .33), .215, .59, "wood_light", group=g, verts=12,
        rot=(0, math.pi / 2, 0), scale=(1.0, .78, 1.0), bevel=.02)
    for sx in (-.18, .18):
        box("chest_band", (x + sx, y, cz + .25), (.062, .47, .30), "gold", group=g, bevel=.02)
        box("chest_lid_band", (x + sx, y, cz + .35), (.062, .44, .12), "gold", group=g, bevel=.02)
    for sy in (-1, 1):
        for sx in (-1, 1):
            box("chest_bracket", (x + sx * .26, y + sy * .18, cz + .07), (.10, .10, .07), "gold_light",
                group=g, bevel=.015)
    box("chest_lock", (x, y - .225, cz + .26), (.13, .055, .15), "gold_light", group=g, bevel=.025)
    box("chest_keyhole", (x, y - .258, cz + .26), (.035, .022, .055), "wood_dark", group=g)
    ico("chest_gem", (x, y - .245, cz + .335), .038, "coal_hot", group=g, subdiv=1)
    for sx in (-1, 1):
        box("chest_handle", (x + sx * .305, y, cz + .22), (.035, .10, .025), "gold", group=g, rot=(0, 0, 0),
            bevel=.01)


# ------------------------------------------------------------------ сетка и экспорт
def on_bridge_xy(x, y, margin=0.12):
    b = BRIDGE
    cx, cy = b["center"]
    ax, ay = b["axis"]
    wx, wy = -ay, ax
    dx, dy = x - cx, y - cy
    along = dx * ax + dy * ay
    across = dx * wx + dy * wy
    return abs(along) <= b["half_len"] + 0.15 and abs(across) <= b["half_w"] + margin


def make_walk_grid():
    obstacles = [
        (1.55, 5.55, .62), (0.95, 8.35, .55), (1.12, 3.55, .50), (2.50, 7.50, .46),
        (8.80, 3.18, .50), (7.62, 1.62, .40), (10.70, 2.85, .42), (8.55, 1.50, .34),
        (10.35, 3.65, .34), (9.35, 4.55, .55), (2.15, 8.55, .45), (4.65, 8.23, .55),
    ]
    rows = []
    for cy in range(10):
        row = []
        for cx in range(12):
            x, y = cx + .5, cy + .5
            if on_bridge_xy(x, y):
                ok = True
            else:
                h = terrain_h(x, y)
                corners = [terrain_h(wx, wy) for wx, wy in
                           ((cx, cy), (cx + 1, cy), (cx + 1, cy + 1), (cx, cy + 1))]
                # клетка должна быть сухой не только в центре, но и по углам —
                # иначе герой и подсветка сетки уходят в воду на кромке берега
                ok = (WATER_Z + 0.08 < h < 0.78) and min(corners) > WATER_Z - 0.10
            if ok:
                for ox, oy, r in obstacles:
                    if (x - ox) ** 2 + (y - oy) ** 2 <= r * r:
                        ok = False
                        break
            row.append("." if ok else "#")
        rows.append("".join(row))
    return rows


def export_scene(path):
    deps = bpy.context.evaluated_depsgraph_get()
    groups = {}
    counts = {}
    for obj in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        meta = META.get(obj.name)
        if not meta:
            continue
        group = meta.get("group", "static")
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        mesh.calc_loop_triangles()
        mw = ev.matrix_world
        mats = mesh.materials
        out = []
        for tri in mesh.loop_triangles:
            idxs = [mesh.loops[li].vertex_index for li in tri.loops]
            ps = [mw @ mesh.vertices[i].co for i in idxs]
            a, b, c = ps
            n = (b - a).cross(c - a)
            ln = n.length
            if ln < 1e-9:
                continue
            n = n / ln
            mat_name = mats[tri.material_index].name if mats else "grass_mid"
            hexcol, mid = PALETTE.get(mat_name, PALETTE["grass_mid"])
            rgb = [int(hexcol[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
            jit = 0.94 + 0.12 * hash01(obj.name, tri.index, 1.7)
            rgb = [min(1.0, max(0.0, v * jit)) for v in rgb]
            for p in ps:
                out.extend((p.x, p.y, p.z, n.x, n.y, n.z, rgb[0], rgb[1], rgb[2], float(mid)))
        ev.to_mesh_clear()
        if not out:
            continue
        arr = np.asarray(out, dtype=np.float32)
        groups.setdefault(group, []).append(arr)
        counts[group] = counts.get(group, 0) + len(arr) // 30
    payload = {"groups": {}, "counts": counts, "water_z": WATER_Z, "bridge": {
        "center": list(BRIDGE["center"]), "axis": list(BRIDGE["axis"]), "half_len": BRIDGE["half_len"],
        "half_w": BRIDGE["half_w"], "top_z": BRIDGE["top_z"]},
        "ruins_rect": list(RUINS_RECT), "arch": {"center_x": ARCH["center_x"], "wall_y": ARCH["wall_y"],
        "base_z": float(flag_top(ARCH["center_x"], ARCH["wall_y"]))},
        "secret": {"slab": list(SECRET["slab"]), "chest": list(SECRET["chest"]),
                   "slab_z": float(terrain_h(*SECRET["slab"]) + 0.08),
                   "chest_z": float(terrain_h(*SECRET["chest"]) + 0.12)},
        "oil": {"barrel": list(OIL_BARREL), "barrel_z": float(flag_top(*OIL_BARREL)),
                "trail": [list(p) for p in TRAIL_PTS], "trail_z": [float(flag_top(*p) + 0.03) for p in TRAIL_PTS]},
        "hero": list(HERO_START), "monsters": [list(m) for m in MONSTERS],
        "hero_cell": [int(HERO_START[0]), int(HERO_START[1])],
        "monster_cells": [[int(m[1]), int(m[2])] for m in MONSTERS],
        "walk_grid": make_walk_grid(),
        "flames": OUT_META.get("flames", []), "lights": OUT_META.get("lights", [])}
    for g, arrs in groups.items():
        allarr = np.concatenate(arrs, axis=0).astype("<f4")
        enc = base64.b64encode(zlib.compress(allarr.tobytes(), 6)).decode("ascii")
        payload["groups"][g] = enc
    # карта высот для геймплейных запросов (ступени 0.25)
    hx = np.linspace(0, 12, 49, dtype=np.float32)
    hy = np.linspace(0, 10, 41, dtype=np.float32)
    hmap = np.array([[terrain_h(float(x), float(y)) for x in hx] for y in hy], dtype=np.float32)
    payload["hmap"] = {"nx": 49, "ny": 41, "xmax": 12.0, "ymax": 10.0,
                       "data": base64.b64encode(zlib.compress(hmap.astype("<f4").tobytes(), 6)).decode("ascii")}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    total_tris = sum(counts.values())
    print(f"EXPORTED {path} groups={counts} tris={total_tris} size={path.stat().st_size}")


def build_all():
    reset()
    build_terrain()
    build_flagstones()
    arch_base = build_walls_and_arch()
    build_columns()
    build_bridge()
    build_big_tree()
    build_other_trees()
    build_bushes_and_rocks()
    build_grass_and_flowers()
    build_undergrowth()
    build_ivy_and_details()
    build_torches()
    build_oil_barrel_and_bramble(arch_base)
    build_secret()


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    out = Path(args[0]) if args else Path("assets/vfx/dungeon_poc.json")
    build_all()
    export_scene(out)


if __name__ == "__main__":
    main()
