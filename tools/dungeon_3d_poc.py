"""Визуальный 3D-пробник подземелий «Лунной рощи».

3D-диорама из Blender (`tools/blender/dungeon_diorama_poc.py` → `assets/vfx/dungeon_poc.json`)
рисуется через moderngl/OpenGL, поверх — плоские 2D-спрайты существ, огонь, свет, подсказки и UI.
Запуск:
    python tools/dungeon_3d_poc.py              — интерактивное окно
    python tools/dungeon_3d_poc.py --shots DIR  — снимки и анимации для превью

Управление в окне: Q/E — поворот камеры на 90°, колесо — масштаб,
WASD/стрелки — шаг героя строго на соседнюю клетку, ЛКМ — путь по клеткам до цели,
ПКМ — отмена пути, F или клик по подсказке — взаимодействие, G — тактическая сетка,
Пробел — атака, R — сброс.
"""
import argparse
import base64
import json
import math
import os
import random
import sys
import time
import zlib
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame as pg
import moderngl

SCENE_PATH = ROOT / "assets" / "vfx" / "dungeon_poc.json"
WIDTH, HEIGHT = 1280, 800
SM = 2048
PITCH = math.radians(32.0)
S_P, C_P = math.sin(PITCH), math.cos(PITCH)
CAM_NEAR, CAM_FAR = -9.0, 11.0
FOV_NEAR, FOV_FAR = -6.0, 10.0  # для 2D/билбордов

BG_SRGB = (0.040, 0.068, 0.076)
FOG_SRGB = (0.060, 0.092, 0.096)
SUN_TO = (-0.62, 0.18, 0.76)
SUN_SRGB = (0.86, 0.87, 0.79)
AMB_SKY_SRGB = (0.38, 0.50, 0.56)
AMB_GROUND_SRGB = (0.15, 0.16, 0.15)
WARM_SRGB = (1.0, 0.62, 0.30)


def srgb_to_linear(c):
    return tuple(max(0.0, min(1.0, v)) ** 2.2 for v in c)


def norm(v):
    l = math.sqrt(sum(x * x for x in v)) or 1.0
    return tuple(x / l for x in v)


def rot_z(v, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2])


BASIS0 = {
    "right": (1 / math.sqrt(2), -1 / math.sqrt(2), 0.0),
    "up": (-S_P / math.sqrt(2), -S_P / math.sqrt(2), C_P),
    "forward": (-C_P / math.sqrt(2), -C_P / math.sqrt(2), -S_P),
}


class Camera:
    def __init__(self, yaw=0.0, zoom=54.0, target=(5.85, 4.85, 0.28)):
        self.yaw = yaw
        self.zoom = zoom
        self.target = list(target)

    def basis(self):
        b = self.basis_at(self.yaw)
        return b

    @staticmethod
    def basis_at(yaw):
        return {k: rot_z(v, yaw) for k, v in BASIS0.items()}

    def project(self, p, w=WIDTH, h=HEIGHT, zoom=None, target=None, basis=None, yaw=None):
        b = basis or (self.basis_at(yaw) if yaw is not None else self.basis())
        t = target if target is not None else self.target
        z = self.zoom if zoom is None else zoom
        d = (p[0] - t[0], p[1] - t[1], p[2] - t[2])
        vx = d[0] * b["right"][0] + d[1] * b["right"][1] + d[2] * b["right"][2]
        vy = d[0] * b["up"][0] + d[1] * b["up"][1] + d[2] * b["up"][2]
        vz = d[0] * b["forward"][0] + d[1] * b["forward"][1] + d[2] * b["forward"][2]
        return w * 0.5 + vx * z, h * 0.5 - vy * z, vz


# ------------------------------------------------------------------ данные сцены
def load_scene(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    groups = {}
    for name, enc in data["groups"].items():
        raw = zlib.decompress(base64.b64decode(enc))
        groups[name] = np.frombuffer(raw, dtype="<f4").reshape(-1, 10).astype(np.float32).copy()
    hm = data["hmap"]
    hraw = zlib.decompress(base64.b64decode(hm["data"]))
    hmap = np.frombuffer(hraw, dtype="<f4").reshape(hm["ny"], hm["nx"]).astype(np.float32).copy()
    return data, groups, hmap


class Terrain:
    def __init__(self, data, hmap):
        self.data = data
        self.hmap = hmap
        self.water_z = data["water_z"]
        self.bridge = data["bridge"]
        self.walk_grid = data.get("walk_grid")
        self.gw = len(self.walk_grid[0]) if self.walk_grid else 12
        self.gh = len(self.walk_grid) if self.walk_grid else 10

    def height(self, x, y):
        hm = self.data["hmap"]
        fx = max(0.0, min(1.0, x / hm["xmax"])) * (hm["nx"] - 1)
        fy = max(0.0, min(1.0, y / hm["ymax"])) * (hm["ny"] - 1)
        ix, iy = min(hm["nx"] - 2, int(fx)), min(hm["ny"] - 2, int(fy))
        tx, ty = fx - ix, fy - iy
        h = self.hmap
        return float((h[iy, ix] * (1 - tx) + h[iy, ix + 1] * tx) * (1 - ty)
                     + (h[iy + 1, ix] * (1 - tx) + h[iy + 1, ix + 1] * tx) * ty)

    def bridge_coords(self, x, y):
        b = self.bridge
        cx, cy = b["center"]
        ax, ay = b["axis"]
        wx, wy = -ay, ax
        dx, dy = x - cx, y - cy
        return dx * ax + dy * ay, dx * wx + dy * wy

    def on_bridge(self, x, y, margin=0.08):
        along, across = self.bridge_coords(x, y)
        return abs(along) <= self.bridge["half_len"] + 0.15 and abs(across) <= self.bridge["half_w"] + margin

    def ground_z(self, x, y):
        if self.on_bridge(x, y):
            return self.bridge["top_z"]
        return self.height(x, y)

    def walkable(self, x, y):
        if not (0.45 < x < 11.55 and 0.45 < y < 9.55):
            return False
        if self.on_bridge(x, y):
            return True
        h = self.height(x, y)
        return self.water_z + 0.035 < h < 0.82

    def cell_walkable(self, cx, cy):
        if not (0 <= cx < self.gw and 0 <= cy < self.gh):
            return False
        if self.walk_grid is not None:
            return self.walk_grid[cy][cx] == "."
        return self.walkable(cx + .5, cy + .5)

    def cell_center(self, cx, cy):
        return cx + .5, cy + .5


# ------------------------------------------------------------------ шейдеры
WORLD_VS = """
#version 330
uniform vec3 u_target, u_right, u_up, u_forward;
uniform float u_kx, u_ky, u_near, u_far, u_time;
uniform vec3 u_offset;
in vec3 in_pos; in vec3 in_normal; in vec3 in_color; in float in_mat;
out vec3 v_wpos; out vec3 v_nrm; out vec3 v_col; out float v_mat;
void main() {
    vec3 p = in_pos + u_offset;
    if (in_mat > 2.5 && in_mat < 3.5) {
        float sway = sin(u_time * 1.55 + p.x * 1.05 + p.y * 0.85) * 0.020 * clamp(p.z * 0.38, 0.0, 1.25);
        p.x += sway; p.y += sway * 0.55;
    }
    vec3 d = p - u_target;
    float vx = dot(d, u_right), vy = dot(d, u_up), vz = dot(d, u_forward);
    float nz = (vz - u_near) / (u_far - u_near) * 2.0 - 1.0;
    gl_Position = vec4(vx * u_kx, vy * u_ky, nz, 1.0);
    v_wpos = p; v_nrm = normalize(in_normal); v_col = in_color; v_mat = in_mat;
}
"""

WORLD_FS = """
#version 330
uniform float u_time, u_shadow_on;
uniform vec3 u_forward;
uniform vec3 u_sun_dir, u_sun_col, u_amb_sky, u_amb_ground;
uniform vec3 u_fog_col, u_fog_center;
uniform vec3 u_lright, u_lup, u_lforward, u_ltarget;
uniform float u_lkx, u_lky, u_lnear, u_lfar;
uniform vec2 u_shadow_texel;
uniform sampler2D u_shadow_map;
uniform int u_num_lights;
uniform vec3 u_light_pos[6];
uniform vec3 u_light_col[6];
uniform float u_light_rad[6];
in vec3 v_wpos; in vec3 v_nrm; in vec3 v_col; in float v_mat;
out vec4 frag;

float hash31(vec3 p) {
    p = fract(p * 0.3183099 + vec3(0.11, 0.17, 0.23));
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}
float vnoise(vec3 x) {
    vec3 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    float n000 = hash31(i), n100 = hash31(i + vec3(1,0,0));
    float n010 = hash31(i + vec3(0,1,0)), n110 = hash31(i + vec3(1,1,0));
    float n001 = hash31(i + vec3(0,0,1)), n101 = hash31(i + vec3(1,0,1));
    float n011 = hash31(i + vec3(0,1,1)), n111 = hash31(i + vec3(1,1,1));
    return mix(mix(mix(n000,n100,f.x), mix(n010,n110,f.x), f.y),
               mix(mix(n001,n101,f.x), mix(n011,n111,f.x), f.y), f.z);
}
float shadow_factor(vec3 wpos, float ndl) {
    if (u_shadow_on < 0.5) return 1.0;
    vec3 d = wpos - u_ltarget;
    float lx = dot(d, u_lright), ly = dot(d, u_lup), lz = dot(d, u_lforward);
    vec2 uv = vec2(lx * u_lkx, ly * u_lky) * 0.5 + 0.5;
    if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) return 1.0;
    float cur = (lz - u_lnear) / (u_lfar - u_lnear);
    float bias = 0.0030 + 0.0035 * (1.0 - ndl);
    float sum = 0.0;
    for (int ix = -1; ix <= 1; ++ix)
        for (int iy = -1; iy <= 1; ++iy) {
            float sd = texture(u_shadow_map, uv + vec2(ix, iy) * u_shadow_texel).r;
            sum += (cur - bias > sd) ? 0.0 : 1.0;
        }
    return sum / 9.0;
}
void main() {
    vec3 base = pow(v_col, vec3(2.2));
    vec3 N = normalize(v_nrm);
    float mat = v_mat;
    float nlow = vnoise(v_wpos * 2.15);
    float nhi = vnoise(v_wpos * 8.5);
    if (mat < 0.5) {
        base *= 0.88 + 0.24 * nlow;
        base *= 0.93 + 0.14 * nhi;
    } else if (mat < 1.5) {
        base *= 0.86 + 0.26 * nlow;
        base *= 0.90 + 0.20 * nhi;
        if (N.z > 0.52) {
            float m = smoothstep(0.42, 0.70, vnoise(v_wpos * 3.0 + vec3(1.7, 2.3, 0.4)) + N.z * 0.18);
            vec3 moss = pow(vec3(0.23, 0.33, 0.22), vec3(2.2)) * (0.85 + 0.3 * nlow);
            base = mix(base, moss, m * 0.58);
        }
    } else if (mat < 2.5) {
        float grain = vnoise(vec3(v_wpos.x * 5.0, v_wpos.y * 5.0, v_wpos.z * 34.0));
        base *= 0.84 + 0.32 * grain;
    } else if (mat < 3.5) {
        base *= 0.80 + 0.46 * nlow;
        base += vec3(0.035, 0.045, 0.018) * clamp(N.z, 0.0, 1.0) * nlow;
    } else if (mat < 4.5) {
        base *= 0.85 + 0.25 * nlow;
    } else if (mat < 5.5) {
        base *= 0.88 + 0.24 * nhi;
    } else if (mat < 6.5) {
        float flick = 0.82 + 0.18 * sin(u_time * 9.0 + v_wpos.x * 5.0 + v_wpos.y * 4.0);
        vec3 em = base * (1.7 + 1.25 * flick);
        float distc = length(v_wpos.xz - u_fog_center.xz);
        float fog = 1.0 - exp(-pow(max(0.0, distc - 4.2) * 0.062, 1.7));
        vec3 foglin = pow(u_fog_col, vec3(2.2));
        vec3 col = mix(em, foglin, clamp(fog * 0.7, 0.0, 1.0));
        frag = vec4(pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2)), 1.0);
        return;
    }
    vec3 V = -normalize(u_forward); // направление к камере (ортокамера)
    vec3 L = normalize(u_sun_dir);
    float ndl = max(dot(N, L), 0.0);
    if (mat > 2.5 && mat < 3.5) ndl = max((dot(N, L) + 0.35) / 1.35, 0.0);
    float sh = shadow_factor(v_wpos, ndl);
    vec3 amb = mix(u_amb_ground, u_amb_sky, N.z * 0.5 + 0.5);
    vec3 lit = base * (amb + u_sun_col * ndl * sh);
    for (int i = 0; i < 6; i++) {
        if (i >= u_num_lights) break;
        vec3 dv = u_light_pos[i] - v_wpos;
        float dist = length(dv);
        float att = clamp(1.0 - dist / u_light_rad[i], 0.0, 1.0);
        att = att * att;
        float d = max(dot(N, dv / max(dist, 0.001)), 0.0);
        lit += base * u_light_col[i] * (d * 1.55 + 0.10) * att;
    }
    // влажный блеск масла и металла
    if (mat > 3.5 && mat < 4.5) {
        float fres = pow(1.0 - max(dot(N, V), 0.0), 2.5);
        lit += vec3(0.05, 0.08, 0.09) * fres + u_light_col[2] * 0.08 * fres;
    } else if (mat > 4.5 && mat < 5.5) {
        vec3 H = normalize(L + V);
        float spec = pow(max(dot(N, H), 0.0), 20.0) * sh;
        lit += u_sun_col * spec * 0.55;
    }
    float distc = length(v_wpos.xz - u_fog_center.xz);
    float fog = 1.0 - exp(-pow(max(0.0, distc - 4.0) * 0.060, 1.75));
    float mist = smoothstep(-0.05, -0.75, v_wpos.z) * 0.30;
    fog = clamp(fog + mist * (1.0 - fog), 0.0, 0.86);
    vec3 foglin = pow(u_fog_col, vec3(2.2));
    vec3 col = mix(lit, foglin, fog);
    col = col / (1.0 + col * 0.10);
    frag = vec4(pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2)), 1.0);
}
"""

SHADOW_VS = """
#version 330
uniform vec3 u_ltarget, u_lright, u_lup, u_lforward, u_offset;
uniform float u_lkx, u_lky, u_lnear, u_lfar;
in vec3 in_pos; in vec3 in_normal; in vec3 in_color; in float in_mat;
void main() {
    vec3 d = in_pos + u_offset - u_ltarget;
    float lx = dot(d, u_lright), ly = dot(d, u_lup), lz = dot(d, u_lforward);
    float nz = (lz - u_lnear) / (u_lfar - u_lnear) * 2.0 - 1.0;
    gl_Position = vec4(lx * u_lkx, ly * u_lky, nz, 1.0);
}
"""
SHADOW_FS = """
#version 330
void main() {}
"""

WATER_VS = """
#version 330
uniform vec3 u_target, u_right, u_up, u_forward;
uniform float u_kx, u_ky, u_near, u_far;
in vec3 in_pos;
out vec3 v_pos;
void main() {
    vec3 d = in_pos - u_target;
    float vx = dot(d, u_right), vy = dot(d, u_up), vz = dot(d, u_forward);
    float nz = (vz - u_near) / (u_far - u_near) * 2.0 - 1.0;
    gl_Position = vec4(vx * u_kx, vy * u_ky, nz, 1.0);
    v_pos = in_pos;
}
"""
WATER_FS = """
#version 330
uniform float u_time;
uniform vec3 u_fog_center;
uniform vec3 u_col_deep, u_col_shallow, u_col_foam, u_fog_col;
in vec3 v_pos;
out vec4 frag;
float hash21(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise2(vec2 x) {
    vec2 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash21(i), hash21(i + vec2(1,0)), f.x),
               mix(hash21(i + vec2(0,1)), hash21(i + vec2(1,1)), f.x), f.y);
}
void main() {
    vec2 p = v_pos.xy;
    float s = abs(p.x - p.y - 0.7);
    float center_k = 1.0 - clamp(s / 2.35, 0.0, 1.0);
    vec3 col = mix(u_col_shallow, u_col_deep, smoothstep(0.05, 0.75, center_k));
    float t = u_time;
    float w1 = sin(p.x * 4.2 + p.y * 2.3 + t * 1.5 + sin(p.y * 3.1 - t * 0.5) * 0.8);
    float w2 = vnoise2(p * vec2(5.0, 4.0) + vec2(t * 0.35, -t * 0.22));
    float w3 = vnoise2(p * vec2(12.0, 9.0) + vec2(-t * 0.5, t * 0.35));
    col += u_col_foam * (0.055 * smoothstep(0.55, 0.95, w2) + 0.05 * smoothstep(0.72, 0.98, w3));
    col += u_col_foam * 0.025 * smoothstep(0.65, 1.0, w1);
    // пена у берегов (где поток сужается и у краёв)
    float edge = smoothstep(1.55, 2.20, s);
    float foam_n = vnoise2(vec2(p.x * 9.0 + p.y * 6.0, t * 0.5 + p.y * 8.0));
    col = mix(col, u_col_foam, edge * (0.22 + 0.35 * smoothstep(0.45, 0.8, foam_n)));
    float distc = length(p - u_fog_center.xy);
    float fog = 1.0 - exp(-pow(max(0.0, distc - 4.0) * 0.060, 1.75));
    vec3 foglin = pow(u_fog_col, vec3(2.2));
    col = mix(col, foglin, clamp(fog, 0.0, 0.85));
    frag = vec4(pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2)), 0.78);
}
"""

SPRITE_VS = """
#version 330
uniform vec2 u_anchor, u_size, u_shake, u_res;
uniform float u_depth;
uniform float u_flip, u_scale_x, u_scale_y;
in vec2 in_corner; // x в -0.5..0.5, y 0..1 (снизу вверх)
out vec2 v_uv;
void main() {
    vec2 c = in_corner;
    float x = u_anchor.x + c.x * u_size.x * u_scale_x + u_shake.x;
    float y = u_anchor.y - c.y * u_size.y * u_scale_y + u_shake.y;
    float nx = x / u_res.x * 2.0 - 1.0;
    float ny = 1.0 - y / u_res.y * 2.0;
    gl_Position = vec4(nx, ny, u_depth, 1.0);
    v_uv = vec2(0.5 + c.x * u_flip, 1.0 - c.y);
}
"""
SPRITE_FS = """
#version 330
uniform sampler2D u_tex;
uniform float u_flash, u_alpha, u_fog;
uniform vec3 u_mul, u_fog_col;
in vec2 v_uv;
out vec4 frag;
void main() {
    vec4 c = texture(u_tex, v_uv);
    if (c.a < 0.08) discard;
    vec3 col = c.rgb * u_mul;
    col = mix(col, vec3(1.0, 0.96, 0.86), u_flash * 0.85);
    col = mix(col, u_fog_col, u_fog);
    frag = vec4(col, c.a * u_alpha);
}
"""

BLOB_VS = """
#version 330
uniform vec3 u_target, u_right, u_up, u_forward;
uniform float u_kx, u_ky, u_near, u_far;
uniform vec3 u_center;
uniform float u_rx, u_ry;
in vec2 in_quad; // -1..1
out vec2 v_uv;
void main() {
    vec3 p = u_center + vec3(in_quad.x * u_rx, in_quad.y * u_ry, 0.0);
    vec3 d = p - u_target;
    float vx = dot(d, u_right), vy = dot(d, u_up), vz = dot(d, u_forward);
    float nz = (vz - u_near) / (u_far - u_near) * 2.0 - 1.0;
    gl_Position = vec4(vx * u_kx, vy * u_ky, nz, 1.0);
    v_uv = in_quad;
}
"""
BLOB_FS = """
#version 330
in vec2 v_uv;
out vec4 frag;
void main() {
    float d = length(v_uv);
    float a = pow(clamp(1.0 - d, 0.0, 1.0), 1.8) * 0.42;
    frag = vec4(0.015, 0.025, 0.028, a);
}
"""


def vec_lin(c):
    return tuple(v ** 2.2 for v in c)


def make_shadow_basis(scene_groups):
    f = norm(tuple(-x for x in SUN_TO))          # направление от света в сцену
    r = norm((f[1], -f[0], 0.0))
    u = norm((r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]))
    pts = []
    for g in ("static", "bramble", "secret_slab", "secret_chest", "oil_trail"):
        arr = scene_groups.get(g)
        if arr is None or not len(arr):
            continue
        pts.append(arr[:, :3])
    P = np.concatenate(pts, axis=0)
    ref = np.array((6.0, 5.0, 0.4), np.float32)
    lx = (P - ref) @ np.array(r, np.float32)
    ly = (P - ref) @ np.array(u, np.float32)
    lz = (P - ref) @ np.array(f, np.float32)
    cx, cy = (lx.min() + lx.max()) * .5, (ly.min() + ly.max()) * .5
    ext_x, ext_y = (lx.max() - lx.min()) * .5 + .25, (ly.max() - ly.min()) * .5 + .25
    scale = max(ext_x, ext_y)
    ltarget = (ref[0] + r[0] * cx + u[0] * cy, ref[1] + r[1] * cx + u[1] * cy, ref[2] + r[2] * cx + u[2] * cy)
    lkx = 1.0 / scale
    lky = 1.0 / scale
    lnear, lfar = float(lz.min() - 0.2), float(lz.max() + 0.2)
    return {"right": r, "up": u, "forward": f, "target": ltarget, "kx": lkx, "ky": lky, "near": lnear, "far": lfar}


class Renderer:
    def __init__(self, scene, groups, terrain, w=WIDTH, h=HEIGHT, shadows=True):
        self.scene = scene
        self.groups = groups
        self.terrain = terrain
        self.w, self.h = w, h
        self.shadows = shadows
        self.ctx = moderngl.create_standalone_context()
        ctx = self.ctx
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.CULL_FACE)
        self.fbo_color = ctx.texture((w, h), 4)
        self.fbo_depth = ctx.depth_renderbuffer((w, h))
        self.fbo = ctx.framebuffer(color_attachments=[self.fbo_color], depth_attachment=self.fbo_depth)
        self._build_programs()
        self._build_meshes()
        self._build_shadow_map()
        self._build_sprites()
        self._build_quad()

    def _build_programs(self):
        ctx = self.ctx
        self.p_world = ctx.program(vertex_shader=WORLD_VS, fragment_shader=WORLD_FS)
        self.p_shadow = ctx.program(vertex_shader=SHADOW_VS, fragment_shader=SHADOW_FS)
        self.p_water = ctx.program(vertex_shader=WATER_VS, fragment_shader=WATER_FS)
        self.p_sprite = ctx.program(vertex_shader=SPRITE_VS, fragment_shader=SPRITE_FS)
        self.p_blob = ctx.program(vertex_shader=BLOB_VS, fragment_shader=BLOB_FS)

    def _make_vao(self, prog, arr, shadow=False):
        ctx = self.ctx
        vbo = ctx.buffer(arr.astype(np.float32).tobytes())
        self._vbos.append(vbo)
        if shadow:
            return ctx.vertex_array(prog, [(vbo, "3f 28x", "in_pos")])
        return ctx.vertex_array(prog, [(vbo, "3f 3f 3f 1f", "in_pos", "in_normal", "in_color", "in_mat")])

    def _build_meshes(self):
        self._vbos = []
        self.vaos = {k: self._make_vao(self.p_world, arr) for k, arr in self.groups.items()}
        self.shadow_vaos = {k: self._make_vao(self.p_shadow, arr, shadow=True)
                            for k, arr in self.groups.items() if k != "water"}
        w = self.groups["water"]
        # только позиции
        wpos = np.ascontiguousarray(w[:, :3].astype(np.float32))
        self.water_vbo = self.ctx.buffer(wpos.tobytes())
        self.vao_water = self.ctx.vertex_array(self.p_water, [(self.water_vbo, "3f", "in_pos")])
        self.water_arr = w
        # вершинные буферы статики/динамики для теней
        self.group_vaos = self.vaos

    def _build_shadow_map(self):
        ctx = self.ctx
        self.light = make_shadow_basis(self.groups)
        if self.shadows:
            self.shadow_tex = ctx.depth_texture((SM, SM))
            try:
                self.shadow_tex.compare_func = ""
            except Exception:
                pass
            self.shadow_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
            self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)
        self.light_dirty = True

    def _build_sprites(self):
        pass

    def _build_quad(self):
        ctx = self.ctx
        # спрайт: x -0.5..0.5, y 0..1
        verts = np.array([(-0.5, 0.0), (0.5, 0.0), (-0.5, 1.0), (0.5, 1.0)], dtype="f4")
        self.sprite_vbo = ctx.buffer(verts.tobytes())
        self.vao_sprite = ctx.vertex_array(self.p_sprite, [(self.sprite_vbo, "2f", "in_corner")])
        quad = np.array([(-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0), (1.0, 1.0)], dtype="f4")
        self.blob_vbo = ctx.buffer(quad.tobytes())
        self.vao_blob = ctx.vertex_array(self.p_blob, [(self.blob_vbo, "2f", "in_quad")])

    def make_texture(self, path_or_surf):
        img = path_or_surf if isinstance(path_or_surf, pg.Surface) else pg.image.load(str(path_or_surf)).convert_alpha()
        arr = pg.surfarray.array3d(img).transpose(1, 0, 2).copy()  # (h,w,3)
        alpha = pg.surfarray.array_alpha(img).transpose(1, 0).copy()
        rgba = np.dstack([arr, alpha]).astype(np.uint8)
        tex = self.ctx.texture((img.get_width(), img.get_height()), 4, np.ascontiguousarray(rgba).tobytes())
        tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
        tex.repeat_x = False
        tex.repeat_y = False
        return tex, img.get_size()

    def _set_cam(self, prog, cam, w, h):
        b = cam.basis()
        kx, ky = 2.0 * cam.zoom / w, 2.0 * cam.zoom / h
        self._cam_kx, self._cam_ky = kx, ky
        if "u_target" in prog:
            prog["u_target"].value = tuple(cam.target)
            prog["u_right"].value = b["right"]
            prog["u_up"].value = b["up"]
            prog["u_forward"].value = b["forward"]
            prog["u_kx"].value = kx
            prog["u_ky"].value = ky
            prog["u_near"].value = CAM_NEAR
            prog["u_far"].value = CAM_FAR

    def _set_light_uniforms(self, prog):
        L = self.light
        if "u_lright" in prog:
            prog["u_lright"].value = L["right"]
            prog["u_lup"].value = L["up"]
            prog["u_lforward"].value = L["forward"]
            prog["u_ltarget"].value = L["target"]
            prog["u_lkx"].value = L["kx"]
            prog["u_lky"].value = L["ky"]
            prog["u_lnear"].value = L["near"]
            prog["u_lfar"].value = L["far"]

    def update_shadow_map(self, state):
        if not self.shadows:
            return
        ctx = self.ctx
        L = self.light
        self.shadow_fbo.use()
        ctx.viewport = (0, 0, SM, SM)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)
        ctx.depth_mask = True
        self.shadow_fbo.clear(depth=1.0)
        p = self.p_shadow
        p["u_lright"].value = L["right"]
        p["u_lup"].value = L["up"]
        p["u_lforward"].value = L["forward"]
        p["u_ltarget"].value = L["target"]
        p["u_lkx"].value = L["kx"]
        p["u_lky"].value = L["ky"]
        p["u_lnear"].value = L["near"]
        p["u_lfar"].value = L["far"]
        p["u_offset"].value = (0.0, 0.0, 0.0)
        self.shadow_vaos["static"].render(moderngl.TRIANGLES)
        if state.bramble_visible:
            p["u_offset"].value = (0.0, 0.0, 0.0)
            self.shadow_vaos["bramble"].render(moderngl.TRIANGLES)
        if state.slab_t < 0.98:
            p["u_offset"].value = (0.0, 0.0, -0.55 * state.slab_t)
            self.shadow_vaos["secret_slab"].render(moderngl.TRIANGLES)
        if state.chest_rise > 0.02:
            p["u_offset"].value = (0.0, 0.0, -0.52 * (1.0 - state.chest_rise))
            self.shadow_vaos["secret_chest"].render(moderngl.TRIANGLES)
        # масляный след не даёт заметной тени
        self.light_dirty = False

    def render(self, state, cam, sprites, lights, time_s):
        ctx = self.ctx
        w, h = self.w, self.h
        if self.shadows and self.light_dirty:
            self.update_shadow_map(state)
        # 1) основной проход
        self.fbo.use()
        ctx.viewport = (0, 0, w, h)
        ctx.clear(*BG_SRGB, 1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.depth_mask = True
        ctx.disable(moderngl.BLEND)
        p = self.p_world
        self._set_cam(p, cam, w, h)
        self._set_light_uniforms(p)
        if "u_time" in p:
            p["u_time"].value = time_s
        p["u_shadow_on"].value = 1.0 if self.shadows else 0.0
        if self.shadows:
            self.shadow_tex.use(0)
            p["u_shadow_map"].value = 0
            p["u_shadow_texel"].value = (1.0 / SM, 1.0 / SM)
        p["u_sun_dir"].value = norm(SUN_TO)
        p["u_sun_col"].value = tuple(c * 2.15 for c in vec_lin(SUN_SRGB))
        p["u_amb_sky"].value = tuple(c * 1.22 for c in vec_lin(AMB_SKY_SRGB))
        p["u_amb_ground"].value = tuple(c * 1.05 for c in vec_lin(AMB_GROUND_SRGB))
        p["u_fog_col"].value = FOG_SRGB
        p["u_fog_center"].value = (6.0, 5.0, 0.0)
        n = min(6, len(lights))
        p["u_num_lights"].value = n
        lp = [(0.0, 0.0, -99.0)] * 6
        lc = [(0.0, 0.0, 0.0)] * 6
        lr = [0.01] * 6
        for i in range(n):
            lp[i] = tuple(lights[i]["pos"])
            lc[i] = tuple(lights[i]["color"])
            lr[i] = float(lights[i]["radius"])
        p["u_light_pos"].value = lp
        p["u_light_col"].value = lc
        p["u_light_rad"].value = lr
        p["u_offset"].value = (0.0, 0.0, 0.0)
        self.vaos["static"].render(moderngl.TRIANGLES)
        if state.bramble_visible:
            p["u_offset"].value = (0.0, 0.0, 0.0)
            self.vaos["bramble"].render(moderngl.TRIANGLES)
        if state.slab_t < 0.99:
            p["u_offset"].value = (0.0, 0.0, -0.55 * state.slab_t)
            self.vaos["secret_slab"].render(moderngl.TRIANGLES)
        if state.chest_rise > 0.02:
            p["u_offset"].value = (0.0, 0.0, -0.52 * (1.0 - state.chest_rise))
            self.vaos["secret_chest"].render(moderngl.TRIANGLES)
        if not state.oil_consumed:
            p["u_offset"].value = (0.0, 0.0, 0.0)
            self.vaos["oil_trail"].render(moderngl.TRIANGLES)
        p["u_offset"].value = (0.0, 0.0, 0.0)
        # 2) вода (прозрачная)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
        ctx.depth_mask = False
        pw = self.p_water
        self._set_cam(pw, cam, w, h)
        pw["u_time"].value = time_s
        pw["u_fog_center"].value = (6.0, 5.0, 0.0)
        pw["u_col_deep"].value = tuple(vec_lin((0.10, 0.27, 0.27)))
        pw["u_col_shallow"].value = tuple(vec_lin((0.18, 0.39, 0.38)))
        pw["u_col_foam"].value = tuple(vec_lin((0.72, 0.86, 0.84)))
        pw["u_fog_col"].value = FOG_SRGB
        self.vao_water.render(moderngl.TRIANGLES)
        # 3) мягкие тени под существами
        ctx.depth_mask = False
        pb = self.p_blob
        self._set_cam(pb, cam, w, h)
        for s in sprites:
            if not s.get("shadow", True):
                continue
            pb["u_center"].value = (s["pos"][0], s["pos"][1], terrain_z(s["pos"][0], s["pos"][1], self.terrain) + 0.035)
            pb["u_rx"].value = s.get("shadow_rx", 0.42 * s.get("scale", 1.0))
            pb["u_ry"].value = s.get("shadow_ry", 0.32 * s.get("scale", 1.0))
            self.vao_blob.render(moderngl.TRIANGLE_STRIP)
        # 4) плоские спрайты (билборды с проверкой глубины)
        ctx.depth_mask = True
        ps = self.p_sprite
        ps["u_res"].value = (float(w), float(h))
        ps["u_fog_col"].value = FOG_SRGB
        # дальние — первыми
        order = sorted(sprites, key=lambda s: -self.depth_of(s["pos"], cam))
        for s in order:
            sx, sy, depth = self.project_px(s["pos"], cam)
            sx += s.get("shift_x", 0.0)
            sy += s.get("shift_y", 0.0)
            hpx = s["height"] * cam.zoom * s.get("height_scale", 1.0)
            wpx = hpx * s.get("aspect", 1.0)
            anchor = (sx, sy + s.get("bob", 0.0) * cam.zoom)
            ps["u_anchor"].value = anchor
            ps["u_size"].value = (wpx, hpx)
            ps["u_shake"].value = (s.get("shake_x", 0.0), s.get("shake_y", 0.0))
            ndc_z = (depth - 0.12 - CAM_NEAR) / (CAM_FAR - CAM_NEAR) * 2.0 - 1.0
            ps["u_depth"].value = float(ndc_z)
            ps["u_flip"].value = float(s.get("flip", 1.0))
            ps["u_scale_x"].value = float(s.get("scale_x", 1.0))
            ps["u_scale_y"].value = float(s.get("scale_y", 1.0))
            ps["u_flash"].value = float(s.get("flash", 0.0))
            ps["u_alpha"].value = float(s.get("alpha", 1.0))
            ps["u_mul"].value = tuple(s.get("mul", (1.0, 1.0, 1.0)))
            ps["u_fog"].value = float(s.get("fog", 0.0))
            tex = s["tex"]
            tex.use(0)
            ps["u_tex"].value = 0
            self.vao_sprite.render(moderngl.TRIANGLE_STRIP)
        # читаем кадр
        ctx.depth_mask = True
        ctx.disable(moderngl.BLEND)
        raw = self.fbo.read(components=3, alignment=1)
        arr = np.frombuffer(raw, np.uint8).reshape(h, w, 3)[::-1].copy()
        return pg.image.frombuffer(arr.tobytes(), (w, h), "RGB").copy()

    def project_px(self, p, cam):
        return cam.project(p, self.w, self.h)

    def depth_of(self, p, cam):
        b = cam.basis()
        t = cam.target
        return ((p[0] - t[0]) * b["forward"][0] + (p[1] - t[1]) * b["forward"][1]
                + (p[2] - t[2]) * b["forward"][2])


def terrain_z(x, y, terrain):
    return terrain.ground_z(x, y)


# ------------------------------------------------------------------ визуальные помощники (2D поверх кадра)
class Fx2D:
    def __init__(self):
        self.glow_cache = {}
        self.flame_img = make_flame()

    def glow(self, radius, color, strength):
        radius = max(4, int(round(radius)))
        color = tuple(int(c) for c in color)
        strength = round(float(strength), 2)
        key = (radius, color, strength)
        s = self.glow_cache.get(key)
        if s is not None:
            return s
        n = 96
        yy, xx = np.mgrid[0:n, 0:n]
        dx = (xx - (n - 1) / 2) / ((n - 1) / 2)
        dy = (yy - (n - 1) / 2) / ((n - 1) / 2)
        fall = np.clip(1 - dx * dx - dy * dy, 0, 1) ** 2
        rgb = np.clip(fall[..., None] * np.array(color, np.float32) * strength, 0, 255).astype(np.uint8)
        surf = pg.Surface((n, n))
        pg.surfarray.pixels3d(surf)[:, :, :] = rgb.transpose(1, 0, 2)
        s = pg.transform.smoothscale(surf, (radius * 2, radius * 2))
        if len(self.glow_cache) > 300:
            self.glow_cache.clear()
        self.glow_cache[key] = s
        return s

    def add_glow(self, surf, center, radius, color, strength):
        img = self.glow(radius, color, strength)
        x = round(center[0] - img.get_width() / 2)
        y = round(center[1] - img.get_height() / 2)
        surf.blit(img, (x, y), special_flags=pg.BLEND_RGB_ADD)

    def add_flame(self, surf, center, size, t, seed=0.0, intensity=1.0):
        alpha = int(255 * max(0.0, min(1.0, intensity)))
        tongues = 3
        for i in range(tongues):
            phase = t * (5.2 + i * 1.3) + seed * 2.7 + i * 2.1
            flick = 0.78 + 0.22 * math.sin(phase) + 0.08 * math.sin(phase * 2.3)
            s = max(4, int(size * (0.62 + 0.25 * (tongues - i) / tongues) * flick))
            img = pg.transform.rotozoom(self.flame_img, 6 * math.sin(phase * 0.7 + i), 1.0)
            img = pg.transform.scale(img, (max(2, int(s * 0.72)), max(2, s)))
            dx = int(math.sin(phase * 0.8 + i * 1.7) * size * 0.13)
            x = round(center[0] + dx - img.get_width() / 2)
            y = round(center[1] - img.get_height() + i * size * 0.05)
            img.set_alpha(alpha)
            surf.blit(img, (x, y), special_flags=pg.BLEND_RGB_ADD)


def make_flame(size=64):
    """Процедурный язык пламени (RGBA, аддитивный)."""
    n = size
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    x = (xx - (n - 1) / 2) / ((n - 1) / 2)
    y = (yy - (n - 1) / 2) / ((n - 1) / 2)
    # вытянутый вверх каплевидный контур: y от +1 (низ) до -1 (верх)
    w = 0.58 * np.clip(1.0 - np.clip((0.95 - y) * 0.72, 0, 1.4) ** 1.5, 0, 1) ** 0.7
    inside = np.clip(1.0 - np.abs(x) / (w + 1e-4), 0, 1)
    vertical = np.clip((y + 1.0) * 0.62, 0, 1)
    a = inside ** 1.6 * vertical ** 0.7 * np.clip(1.0 - (y - 0.2) * 0.4, 0, 1)
    a *= (np.abs(x) < w)
    a = np.clip(a * 1.65, 0, 1)
    core = np.clip(1.0 - np.hypot(x * 2.6, (y - 0.45) * 1.5), 0, 1)
    col_r = np.clip(0.95 + 0.25 * core, 0, 1)
    col_g = np.clip(0.25 + 0.72 * core, 0, 1)
    col_b = np.clip(0.05 + 0.55 * core ** 1.6, 0, 1)
    rgba = np.dstack([col_r * 255, col_g * 255, col_b * 255, a * 255]).astype(np.uint8)
    surf = pg.image.frombuffer(rgba.tobytes(), (n, n), "RGBA").convert_alpha()
    return surf


def make_vignette(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - (w - 1) / 2) / (w * 0.5)
    dy = (yy - (h - 1) / 2) / (h * 0.5)
    d = np.clip(np.sqrt(dx * dx * 0.85 + dy * dy * 0.95), 0, 1.4)
    alpha = np.clip((d - 0.62) / 0.72, 0, 1) ** 1.7 * 150
    arr = np.zeros((h, w, 3), np.uint8)
    ag = (alpha.astype(np.uint8))
    surf = pg.Surface((w, h), pg.SRCALPHA)
    pg.surfarray.pixels3d(surf)[:, :, :] = arr.transpose(1, 0, 2)
    pg.surfarray.pixels_alpha(surf)[:, :] = ag.T
    return surf


def make_bg_add(w, h):
    """Мягкое фоновое свечение (аддитивно к тёмному фону)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - w * .48) / (w * .52)
    dy = (yy - h * .42) / (h * .60)
    d2 = np.clip(1.0 - dx * dx - dy * dy, 0, 1)
    glow = d2 ** 2.2
    rgb = np.zeros((h, w, 3), np.float32)
    rgb[..., 0] = 8 + 10 * glow
    rgb[..., 1] = 16 + 24 * glow
    rgb[..., 2] = 18 + 26 * glow
    rgb[..., :] *= (1.0 - 0.35 * np.clip(dy * .5 + .5, 0, 1))[..., None]
    surf = pg.Surface((w, h))
    pg.surfarray.pixels3d(surf)[:, :, :] = np.clip(rgb, 0, 255).astype(np.uint8).transpose(1, 0, 2)
    return surf


def crop_sprite(path):
    img = pg.image.load(str(path)).convert_alpha()
    mask = pg.mask.from_surface(img)
    if mask.count():
        r = mask.get_bounding_rects()[0]
        for rr in mask.get_bounding_rects():
            r = r.union(rr)
        img = img.subsurface(r).copy()
    return img


# ------------------------------------------------------------------ состояние и логика
class Unit:
    def __init__(self, name, sprite, x, y, hero=False, max_hp=20):
        self.name = name
        self.hero = hero
        self.x, self.y = x, y
        self.z = 0.0
        self.pos = [x, y, 0.0]
        self.sprite = sprite
        self.aspect = sprite.get_width() / max(1, sprite.get_height())
        self.max_hp = max_hp
        self.hp = max_hp
        self.flash = 0.0
        self.shake = 0.0
        self.alive = True
        self.phase = random.random() * 6.0
        self.height = 0.0
        self.tex = None
        self.base_aspect = self.aspect
        self.bob_time = random.random() * 10
        self.facing = 1.0
        self.mul = (1.0, 1.0, 1.0)


class State:
    def __init__(self, scene):
        self.scene = scene
        self.yaw = 0.0
        self.yaw_target = 0.0
        self.zoom = 61.0
        self.zoom_target = 61.0
        self.cam_target = [5.95, 4.80, 0.35]
        self.hover = None
        self.context = None  # "secret" | "oil" | "hover" | None
        self.secret_found = False
        self.slab_t = 0.0
        self.chest_rise = 0.0
        self.oil_burning = False
        self.oil_fire_t = 0.0
        self.oil_consumed = False
        self.bramble_visible = True
        self.burn_elapsed = 0.0
        self.toast = None
        self.toast_t = 0.0
        self.grid = False
        self.show_controls = False
        self.attack = None
        self.damage_texts = []
        self.time = 0.0
        self.frame_dt = 1 / 60
        self.dirty_shadow = True
        self.hero_cell = tuple(scene.get("hero_cell", [int(scene["hero"][0]), int(scene["hero"][1])]))
        self.hero_pos = [self.hero_cell[0] + .5, self.hero_cell[1] + .5]
        self.hero_hop = 0.0
        self.stepping = None
        self.step_queue = []
        self.step_dur = 0.15
        self.path = []
        self.hover_cell = None
        self.hero_bob = 0.0
        self._hero_face = 1.0
        self.enemies = []
        for it in scene["monsters"]:
            cell = (int(it[1]), int(it[2]))
            self.enemies.append({"name": it[0], "x": it[1], "y": it[2], "cell": cell, "height": it[3],
                                 "hp": 12 if it[0] == "ghoul" else 8,
                                 "max_hp": 12 if it[0] == "ghoul" else 8, "flash": 0.0, "shake": 0.0, "phase": 1.3})
        self.hero_interact_radius = 5.0
        self.reset_anim()

    def reset_anim(self):
        self.secret_found = False
        self.slab_t = 0.0
        self.chest_rise = 0.0
        self.oil_burning = False
        self.oil_fire_t = 0.0
        self.oil_consumed = False
        self.bramble_visible = True
        self.burn_elapsed = 0.0
        self.hero_cell = tuple(self.scene.get("hero_cell", [int(self.scene["hero"][0]), int(self.scene["hero"][1])]))
        self.hero_pos = [self.hero_cell[0] + .5, self.hero_cell[1] + .5]
        self.hero_hop = 0.0
        self.stepping = None
        self.step_queue = []
        self.path = []
        self._hero_face = 1.0
        self.attack = None
        self.damage_texts.clear()
        for e in self.enemies:
            e["hp"] = e["max_hp"]
            e["flash"] = 0.0
            e["shake"] = 0.0
        self.toast = None
        self.toast_t = 0.0
        self.dirty_shadow = True

    def clear_effects(self):
        self.oil_burning = False
        self.oil_fire_t = 0.0
        self.bramble_visible = True
        self.burn_elapsed = 0.0
        self.oil_consumed = False
        self.secret_found = False
        self.slab_t = 0.0
        self.chest_rise = 0.0
        self.attack = None
        self.damage_texts.clear()
        self.toast = None
        self.toast_t = 0.0
        self.dirty_shadow = True

    def notify(self, text, ttl=3.2):
        self.toast = text
        self.toast_t = ttl

    def rotate(self, sign):
        self.yaw_target += sign * math.pi / 2
        # поворот доступен в любой момент; в отличие от боевого клиента это пробник

    def start_secret(self):
        if self.secret_found:
            return
        self.secret_found = True
        self.dirty_shadow = True
        self.notify("Тайник найден · +1 древняя монета")

    def start_oil(self):
        if self.oil_burning or self.oil_consumed:
            return
        self.oil_burning = True
        self.oil_fire_t = 3.0
        self.burn_elapsed = 0.0
        self.notify("Масло вспыхнуло — проход открыт!", 3.4)

    def interact(self, which):
        if which == "secret":
            self.start_secret()
        elif which == "oil":
            self.start_oil()

    def start_attack(self):
        if self.attack is not None:
            return
        alive = [e for e in self.enemies if e["hp"] > 0]
        if not alive:
            return
        hx, hy = self.hero_pos
        target = min(alive, key=lambda e: (e["x"] - hx) ** 2 + (e["y"] - hy) ** 2)
        self.attack = {"t": 0.0, "dur": 1.15, "target": target, "hit_done": False, "start": (hx, hy)}
        self.enemies_facing = target

    def update(self, dt):
        self.time += dt
        self.frame_dt = dt
        self.yaw += (self.yaw_target - self.yaw) * min(1.0, dt * 11.0)
        if abs(self.yaw_target - self.yaw) < 0.002:
            self.yaw = self.yaw_target
        self.zoom += (self.zoom_target - self.zoom) * min(1.0, dt * 12.0)
        # герой ходит строго по клеткам: плавный довод между центрами соседних клеток
        self._update_movement(dt)
        for e in self.enemies:
            e["flash"] = max(0.0, e["flash"] - dt * 4.5)
            e["shake"] = max(0.0, e["shake"] - dt * 5.0)
        # анимации взаимодействий
        if self.secret_found:
            self.slab_t = min(1.0, self.slab_t + dt / 0.45)
            self.chest_rise = min(1.0, self.chest_rise + dt / 0.55)
        if self.oil_burning:
            self.oil_fire_t -= dt
            self.burn_elapsed += dt
            if self.burn_elapsed > 0.45 and self.bramble_visible:
                self.bramble_visible = False
                self.dirty_shadow = True
            if self.oil_fire_t <= 0:
                self.oil_burning = False
        if self.oil_consumed is False and self.burn_elapsed > 1.2 and not self.bramble_visible:
            self.oil_consumed = True
        if self.toast_t > 0:
            self.toast_t -= dt
        # атака
        if self.attack is not None:
            a = self.attack
            a["t"] += dt
            if not a["hit_done"] and a["t"] >= 0.62:
                a["hit_done"] = True
                tg = a["target"]
                tg["flash"] = 1.0
                tg["shake"] = 1.0
                dmg = 7
                tg["hp"] = max(0, tg["hp"] - dmg)
                self.damage_texts.append({"text": f"-{dmg}", "t": 0.0, "pos": [tg["x"], tg["y"], 0.0], "ttl": 1.0})
            if a["t"] >= a["dur"]:
                self.attack = None
        for d in self.damage_texts:
            d["t"] += dt
        self.damage_texts = [d for d in self.damage_texts if d["t"] < d["ttl"]]

    @property
    def logical_cell(self):
        return self.stepping["to"] if self.stepping is not None else self.hero_cell

    def _terrain(self):
        return self.scene.get("_terrain")

    def occupied_cells(self):
        return {e["cell"] for e in self.enemies if e["hp"] > 0}

    def _can_step(self, a, b):
        t = self._terrain()
        if t is None:
            return False
        dx, dy = b[0] - a[0], b[1] - a[1]
        if max(abs(dx), abs(dy)) != 1:
            return False
        if not t.cell_walkable(*b):
            return False
        if b in self.occupied_cells():
            return False
        if dx and dy and not (t.cell_walkable(a[0] + dx, a[1]) and t.cell_walkable(a[0], a[1] + dy)):
            return False
        return True

    def find_path(self, goal):
        """BFS по 8 соседям, как sim/grid.py: без срезания углов и сквозь занятые клетки."""
        t = self._terrain()
        if t is None or goal is None or not t.cell_walkable(*goal):
            return None
        occupied = self.occupied_cells()
        if goal in occupied:
            return None
        start = self.logical_cell
        if start == goal:
            return []
        came = {start: None}
        q = deque([start])
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
        while q:
            cur = q.popleft()
            for dx, dy in dirs:
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt in came:
                    continue
                if not self._can_step(cur, nxt):
                    continue
                came[nxt] = cur
                if nxt == goal:
                    path = []
                    node = nxt
                    while node != start:
                        path.append(node)
                        node = came[node]
                    return path[::-1]
                q.append(nxt)
        return None

    def _begin_step(self, to):
        if self.stepping is not None or self.attack is not None:
            return False
        if not self._can_step(self.hero_cell, to):
            return False
        t = self._terrain()
        ax, ay = t.cell_center(*self.hero_cell)
        self.hero_pos = [ax, ay]
        self.stepping = {"from": self.hero_cell, "to": to, "t": 0.0, "dur": self.step_dur}
        dx = to[0] - self.hero_cell[0]
        if dx:
            self._hero_face = 1.0 if dx > 0 else -1.0
        self.hero_hop = 0.0
        return True

    def _try_step_dir(self, dx, dy):
        if self.attack is not None:
            return False
        cur = self.logical_cell
        nxt = (cur[0] + dx, cur[1] + dy)
        if not self._can_step(cur, nxt):
            if self.stepping is None:
                self.path.clear()
                self.step_queue.clear()
            return False
        if self.stepping is None:
            return self._begin_step(nxt)
        if len(self.step_queue) < 2:
            self.step_queue.append((dx, dy))
        return True

    def _screen_to_cell_dir(self, mx, my):
        b = Camera.basis_at(self.yaw_target)
        rw = (b["right"][0], b["right"][1])
        uw = (b["up"][0], b["up"][1])
        rl = math.hypot(*rw) or 1.0
        ul = math.hypot(*uw) or 1.0
        vx = rw[0] / rl * mx + uw[0] / ul * my
        vy = rw[1] / rl * mx + uw[1] / ul * my
        if abs(vx) + abs(vy) < 1e-6:
            return 0, 0
        idx = int(round(math.atan2(vy, vx) / (math.pi / 4.0))) % 8
        ang_dirs = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
        return ang_dirs[idx]

    def queue_step(self, dx, dy):
        """Один дискретный шаг по клетке (клавиатура)."""
        if self.attack is not None:
            return False
        self.path.clear()
        if self.stepping is None and not self.step_queue:
            return self._try_step_dir(dx, dy)
        if len(self.step_queue) < 2:
            self.step_queue.append((dx, dy))
            return True
        return False

    def queue_screen_dir(self, mx, my):
        dx, dy = self._screen_to_cell_dir(mx, my)
        if dx or dy:
            return self.queue_step(dx, dy)
        return False

    def request_path(self, goal):
        if self.attack is not None:
            return False
        self.step_queue.clear()
        path = self.find_path(goal)
        if path is None:
            self.path.clear()
            return False
        self.path = list(path)
        if not path:
            return True
        if self.stepping is None:
            return self._advance_path()
        return True

    def cancel_path(self):
        self.path.clear()
        self.step_queue.clear()

    def _advance_path(self):
        while self.path and self.stepping is None:
            to = self.path.pop(0)
            if not self._begin_step(to):
                self.path.clear()
                return False
        return True

    def _poll_held_step(self):
        if self.attack is not None or self.stepping is not None or self.path or self.step_queue:
            return
        try:
            keys = pg.key.get_pressed()
        except Exception:
            return
        mx = int(bool(keys[pg.K_d] or keys[pg.K_RIGHT])) - int(bool(keys[pg.K_a] or keys[pg.K_LEFT]))
        my = int(bool(keys[pg.K_w] or keys[pg.K_UP])) - int(bool(keys[pg.K_s] or keys[pg.K_DOWN]))
        if mx or my:
            self.queue_screen_dir(mx, my)

    def _update_movement(self, dt):
        t = self._terrain()
        if self.stepping is not None:
            stp = self.stepping
            stp["t"] += dt
            k = min(1.0, stp["t"] / stp["dur"])
            e = k * k * (3.0 - 2.0 * k)
            ax, ay = t.cell_center(*stp["from"])
            bx, by = t.cell_center(*stp["to"])
            self.hero_pos[0] = ax + (bx - ax) * e
            self.hero_pos[1] = ay + (by - ay) * e
            self.hero_hop = math.sin(math.pi * k) * 0.10
            if k >= 1.0:
                self.hero_cell = tuple(stp["to"])
                self.hero_pos = [bx, by]
                self.hero_hop = 0.0
                self.stepping = None
        if self.stepping is None and self.attack is not None:
            return
        if self.stepping is None and self.step_queue:
            dx, dy = self.step_queue.pop(0)
            if not self._try_step_dir(dx, dy):
                self.step_queue.clear()
        if self.stepping is None and not self.step_queue and self.path:
            self._advance_path()
        if self.stepping is None and not self.step_queue and not self.path:
            self._poll_held_step()


def setup_state_terrain(state, terrain):
    state.scene["_terrain"] = terrain


# ------------------------------------------------------------------ отрисовка 2D-оверлея
class PoC:
    def __init__(self, scene_path=SCENE_PATH, w=WIDTH, h=HEIGHT, shadows=True):
        pg.font.init()
        self.scene_data, self.groups, self.hmap = load_scene(scene_path)
        self.terrain = Terrain(self.scene_data, self.hmap)
        self.state = State(self.scene_data)
        setup_state_terrain(self.state, self.terrain)
        self.state.scene["_terrain"] = self.terrain
        self.w, self.h = w, h
        self.ren = Renderer(self.scene_data, self.groups, self.terrain, w, h, shadows=shadows)
        self.fx = Fx2D()
        self.vignette = make_vignette(w, h)
        self.bg_add = make_bg_add(w, h)
        self.font_small = pg.font.SysFont("segoeui", 15)
        self.font_bold = pg.font.SysFont("segoeui", 17, bold=True)
        self.font_title = pg.font.SysFont("segoeui", 20, bold=True)
        self.font_big = pg.font.SysFont("segoeui", 26, bold=True)
        self._init_units()
        self._init_lights()
        self.prompt_anim = 0.0
        self.mouse = (0, 0)
        self.screen = None
        self.controls_text = ("Q/E — поворот · колесо — масштаб · WASD/стрелки — шаг по клеткам · "
                              "ЛКМ — путь по клеткам · ПКМ — отмена · F — взаимодействие · G — сетка · "
                              "Пробел — удар · R — сброс")
        self.mode_label = None

    def _init_units(self):
        hero_img = crop_sprite(ROOT / "assets" / "sprites" / "mage.png")
        self.hero_img = hero_img
        self.hero_aspect = hero_img.get_width() / max(1, hero_img.get_height())
        self.hero_tex, _ = self.ren.make_texture(hero_img)
        self.enemy_imgs = {}
        for name in ("ghoul", "beetle"):
            img = crop_sprite(ROOT / "assets" / "sprites" / f"{name}.png")
            self.enemy_imgs[name] = (img, img.get_width() / max(1, img.get_height()),
                                     self.ren.make_texture(img)[0])

    def _init_lights(self):
        self.base_lights = []
        for l in self.scene_data["lights"]:
            self.base_lights.append({"pos": list(l["pos"]), "color": vec_lin([c / 255 for c in l["color"]]),
                                     "radius": float(l["radius"]), "intensity": float(l["intensity"])})
        self.base_flames = self.scene_data.get("flames", [])

    def text(self, surf, s, pos, size=16, color=(240, 232, 216), bold=False, center=False, shadow=False):
        font = pg.font.SysFont("segoeui", size, bold=bold)
        if bold and size >= 20:
            font = pg.font.SysFont("georgia", size, bold=True)
        img = font.render(s, True, color)
        r = img.get_rect()
        if center:
            r.center = pos
        else:
            r.topleft = pos
        if shadow:
            sh = font.render(s, True, (8, 10, 12))
            sr = sh.get_rect()
            sr.midtop = (r.x + 1, r.y + 2) if center else (r.x + 1, r.y + 2)
            if center:
                sr.center = (pos[0] + 2, pos[1] + 2)
            surf.blit(sh, sr)
        surf.blit(img, r)
        return r

    def panel(self, surf, rect, fill=(18, 22, 26), accent=(198, 157, 86), radius=9, alpha=230):
        bg = pg.Surface(rect.size, pg.SRCALPHA)
        pg.draw.rect(bg, (*fill, alpha), bg.get_rect(), border_radius=radius)
        surf.blit(bg, rect.topleft)
        pg.draw.rect(surf, accent, rect, 1, border_radius=radius)
        inner = rect.inflate(-6, -6)
        if inner.w > 4 and inner.h > 4:
            pg.draw.rect(surf, (*[max(0, c - 98) for c in accent],), inner, 1, border_radius=max(2, radius - 3))

    def cam(self):
        c = Camera(self.state.yaw, self.state.zoom, self.state.cam_target)
        return c

    def unit_screen(self, x, y, z_extra=0.0, cam=None):
        cam = cam or self.cam()
        t = self.terrain
        z = t.ground_z(x, y) + z_extra
        return cam.project((x, y, z), self.w, self.h)

    def _sprite_draw_list(self):
        st = self.state
        cam = self.cam()
        t = self.terrain
        sprites = []
        # герой
        hx, hy = st.hero_pos
        hz = t.ground_z(hx, hy)
        bob = math.sin(st.time * 2.4 + 0.7) * 0.012
        bob += math.sin(st.time * 1.1 + 0.2) * 0.006
        scale_x, scale_y = 1.0, 1.0
        flash = 0.0
        shift_x = 0.0
        shake = (0.0, 0.0)
        if st.attack is not None:
            at = st.attack["t"]
            k = math.sin(min(1.0, at / 0.35) * math.pi) if at < 0.35 else 0.0
            scale_x = 1.0 + 0.06 * k
            scale_y = 1.0 - 0.03 * k
            shift_x = (4.0 * k) * (1 if st.attack["target"]["x"] >= hx else -1)
        sprites.append({
            "pos": [hx, hy, hz + st.hero_hop], "tex": self.hero_tex, "height": 1.20, "aspect": self.hero_aspect,
            "bob": bob, "scale": 1.0, "scale_x": scale_x, "scale_y": scale_y, "shift_x": shift_x,
            "flip": 1.0 if getattr(self, "_hero_face", 1) >= 0 else -1.0,
            "flash": flash, "shadow_rx": 0.36, "shadow_ry": 0.27, "alpha": 1.0, "mul": (1.05, 1.03, 1.0),
            "fog": 0.0, "kind": "hero", "shake_x": shake[0], "shake_y": shake[1],
        })
        # враги
        for i, e in enumerate(st.enemies):
            img, aspect, tex = self.enemy_imgs[e["name"]]
            ex, ey = e["x"], e["y"]
            ez = t.ground_z(ex, ey)
            alive = e["hp"] > 0
            bob = math.sin(st.time * 2.0 + e["phase"]) * 0.011
            shake_x = math.sin(st.time * 42.0 + i) * 2.6 * e["shake"] if e["shake"] > 0 else 0.0
            eh = e["height"] * 1.24
            sprites.append({
                "pos": [ex, ey, ez], "tex": tex, "height": eh, "aspect": aspect,
                "bob": bob, "scale": 1.0, "scale_x": 1.0, "scale_y": 1.0, "shift_x": 0.0, "flip": -1.0,
                "flash": e["flash"], "shadow_rx": 0.38 * (eh / .9), "shadow_ry": 0.28 * (eh / .9),
                "alpha": 1.0 if alive else 0.0, "mul": (1.0, 1.0, 1.0), "fog": 0.0,
                "kind": "enemy", "shake_x": shake_x, "shake_y": 0.0,
            })
        return sprites

    def _frame_lights(self):
        st = self.state
        cam = self.cam()
        t = self.terrain
        lights = []
        flick = 1.0 + 0.05 * math.sin(st.time * 9.0) + 0.03 * math.sin(st.time * 21.0)
        for bl in self.base_lights:
            lights.append({"pos": bl["pos"], "color": tuple(c * bl["intensity"] * flick for c in bl["color"]),
                           "radius": bl["radius"]})
        if st.oil_burning:
            trail = self.scene_data["oil"]["trail"]
            f = min(1.0, max(0.0, st.burn_elapsed / 0.5))
            n = len(trail)
            points = [(trail[0][0] + (trail[-1][0] - trail[0][0]) * k / 2,
                       trail[0][1] + (trail[-1][1] - trail[0][1]) * k / 2) for k in range(3)]
            for i, (px, py) in enumerate(points):
                if f * 2 >= i * 0.8:
                    lights.append({"pos": [px, py, t.ground_z(px, py) + 0.35],
                                   "color": tuple(c * (1.25 if i == 1 else 0.85) for c in vec_lin((1.0, 0.45, 0.14))),
                                   "radius": 2.6 if i == 1 else 1.9})
        if st.secret_found and st.chest_rise > 0.5:
            sx, sy = self.scene_data["secret"]["slab"]
            lights.append({"pos": [sx, sy, self.terrain.ground_z(sx, sy) + 0.35],
                           "color": tuple(c * 0.65 for c in vec_lin((1.0, 0.82, 0.48))), "radius": 1.6})
        return lights[:6]

    def render_world(self):
        st = self.state
        cam = self.cam()
        sprites = self._sprite_draw_list()
        lights = self._frame_lights()
        surf = self.ren.render(st, cam, sprites, lights, st.time)
        self._draw_overlay(surf, cam, lights)
        return surf

    # ------------------------------------------------------------------ 2D слой
    def _draw_overlay(self, surf, cam, lights):
        st = self.state
        t = self.terrain
        sc = self.scene_data
        self.prompt_anim += st.frame_dt
        surf.blit(self.bg_add, (0, 0), special_flags=pg.BLEND_RGB_ADD)
        # огонь факелов и свечение
        for i, fl in enumerate(self.base_flames):
            p = fl["pos"]
            sx, sy, _ = cam.project(p, self.w, self.h)
            fl_s = p[2] + 0.16 + 0.025 * math.sin(st.time * 11.0 + i * 2)
            self.fx.add_flame(surf, (sx, sy - 4), 34 * fl["scale"], st.time, seed=i * 1.7, intensity=1.0)
            self.fx.add_glow(surf, (sx, sy - 6), int(105 * fl["scale"]), (255, 140, 60), 0.25)
            # редкие искры
            rng = random.Random(int(st.time * 6) + i * 97)
            for k in range(3):
                age = (st.time * 0.5 + k * 0.31 + i * 0.17) % 1.0
                ex = sx + math.sin(st.time * 2 + k * 3 + i) * 14 * age
                ey = sy - 10 - age * 46
                col = (255, int(160 - 90 * age), int(70 - 40 * age))
                surf.fill(col, (int(ex), int(ey), 2, 2), special_flags=pg.BLEND_RGB_ADD)
        # масляный пожар
        if st.oil_burning:
            trail = sc["oil"]["trail"]
            n = len(trail)
            prog = min(1.0, st.burn_elapsed / 0.45)
            for k in range(9):
                u = k / 8 * prog
                idx = min(n - 2, int(u * (n - 1)))
                f = u * (n - 1) - idx
                wx = trail[idx][0] + (trail[idx + 1][0] - trail[idx][0]) * f
                wy = trail[idx][1] + (trail[idx + 1][1] - trail[idx][1]) * f
                wz = t.ground_z(wx, wy) + 0.06
                sx, sy, _ = cam.project((wx, wy, wz), self.w, self.h)
                inten = 0.62 + 0.30 * math.sin(st.time * 12 + k * 1.9)
                hh = 22 + 7 * math.sin(st.time * 9 + k * 2.3)
                self.fx.add_flame(surf, (sx, sy), hh, st.time, seed=k * 1.3, intensity=max(0.35, inten))
                self.fx.add_glow(surf, (sx, sy - 10), 52, (255, 122, 42), 0.24 * max(0.4, inten))
        # руна/свет над аркой после опаления ежевики
        if not st.bramble_visible:
            a = sc["arch"]
            base_z = a["base_z"]
            ax, ay = a["center_x"], a["wall_y"]
            sx, sy, _ = cam.project((ax, ay - 0.15, base_z + 0.9), self.w, self.h)
            pulse = 0.5 + 0.5 * math.sin(st.time * 3.0)
            self.fx.add_glow(surf, (sx, sy), int(118 + 16 * pulse), (255, 190, 98), 0.40 + 0.14 * pulse)
            beam = pg.transform.smoothscale(self.fx.glow(58, (255, 190, 100), 0.34), (78, 176))
            surf.blit(beam, (round(sx - beam.get_width() / 2), round(sy - 82)),
                      special_flags=pg.BLEND_RGB_ADD)
            # руна-дверь: светящийся ромб
            r = int(14 + 2 * pulse)
            pts = [(sx, sy - r), (sx + r * .72, sy), (sx, sy + r), (sx - r * .72, sy)]
            pg.draw.polygon(surf, (255, 224, 142), pts, 2)
            pg.draw.line(surf, (255, 244, 202), (sx, sy - r + 3), (sx, sy + r - 3), 2)
            pg.draw.circle(surf, (255, 246, 214), (round(sx), round(sy)), 3)
        # искры/свет из тайника
        if st.secret_found and st.chest_rise > 0.3:
            sx0, sy0 = sc["secret"]["slab"]
            sz = t.ground_z(sx0, sy0)
            cx, cy, _ = cam.project((sx0, sy0, sz + 0.08), self.w, self.h)
            k = (st.chest_rise - 0.3) / 0.7
            pulse = 0.5 + 0.5 * math.sin(st.time * 4.0)
            self.fx.add_glow(surf, (cx, cy - 8), int(58 + 10 * pulse), (255, 205, 110), 0.25 * k)
            rng = random.Random(77)
            for i in range(8):
                ang = st.time * (0.8 + i * .07) + i * 1.7
                rad = (16 + i * 2.5) * (0.65 + 0.35 * math.sin(st.time * 2 + i))
                px = cx + math.cos(ang) * rad * k
                py = cy - 14 - i * 4 - math.sin(st.time * 2.3 + i) * 8 * k
                self.fx.add_glow(surf, (px, py), 5, (255, 220, 140), 0.55 * k)
        # светлячки на поляне
        rng = random.Random(202)
        for i in range(14):
            wx = 1.0 + rng.random() * 4.2
            wy = 4.8 + rng.random() * 4.2
            wz = t.ground_z(wx, wy) + 0.35 + rng.random() * 0.7
            ph = st.time * (0.4 + rng.random() * .5) + i * 2.1
            wx += math.sin(ph * 1.1 + i) * 0.35
            wy += math.cos(ph * .9 + i * 1.3) * 0.3
            wz += math.sin(ph * 1.7 + i) * 0.12
            sx, sy, _ = cam.project((wx, wy, wz), self.w, self.h)
            glow = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(st.time * 2.4 + i * 1.9))
            self.fx.add_glow(surf, (sx, sy), 10, (190, 240, 150), 0.45 * glow)
            surf.fill((int(210 * glow), int(245 * glow), int(180 * glow)), (int(sx) - 1, int(sy) - 1, 2, 2),
                      special_flags=pg.BLEND_RGB_ADD)
        # снаряд и удар
        if st.attack is not None:
            self._draw_attack(surf, cam)
        surf.blit(self.vignette, (0, 0))
        # всплывающие цифры — поверх виньетки, чтобы оставались яркими
        for d in st.damage_texts:
            k = d["t"] / d["ttl"]
            sx, sy, _ = cam.project((d["pos"][0], d["pos"][1], t.ground_z(d["pos"][0], d["pos"][1]) + 1.28),
                                    self.w, self.h)
            col = (255, 244, 196) if k < .55 else (255, int(228 * max(0, 1 - (k - .55) / .45)),
                                                    int(150 * max(0, 1 - (k - .55) / .45)))
            self.text(surf, d["text"], (sx, sy - 42 * k), 27, col, bold=True, center=True, shadow=True)
        # тактическая сетка/подсказки
        if st.grid:
            self._draw_grid_overlay(surf, cam)
        # подсказка взаимодействия
        self._draw_prompts(surf, cam)
        # тост
        if st.toast and st.toast_t > 0:
            self._draw_toast(surf, st.toast)
        # подпись управления в интерактивном окне
        if st.show_controls:
            bw = min(self.w - 24, max(860, self.font_small.size(self.controls_text)[0] + 44))
            bar = pg.Rect((self.w - bw) // 2, self.h - 34, bw, 24)
            self.panel(surf, bar, fill=(13, 18, 22), accent=(80, 104, 104), radius=8, alpha=180)
            self.text(surf, self.controls_text, (self.w // 2, bar.centery - 1), 12, (198, 212, 208), center=True)

    def _draw_attack(self, surf, cam):
        st = self.state
        a = st.attack
        t = self.terrain
        tg = a["target"]
        if tg["hp"] <= 0 and not a["hit_done"]:
            return
        hx, hy = st.hero_pos
        hz = t.ground_z(hx, hy) + 0.68
        tx, ty = tg["x"], tg["y"]
        tz = t.ground_z(tx, ty) + 0.48
        at = a["t"]
        # снаряд летит 0.12..0.62 c
        if at < 0.68:
            k = max(0.0, min(1.0, (at - 0.10) / 0.50))
            k = k * k * (3 - 2 * k) if at < 0.62 else 1.0
            # дуга
            wx = hx + (tx - hx) * k
            wy = hy + (ty - hy) * k
            wz = hz + (tz - hz) * k + math.sin(math.pi * k) * 0.35
            sx, sy, _ = cam.project((wx, wy, wz), self.w, self.h)
            # хвост
            for j in range(1, 7):
                kj = max(0.0, k - j * 0.035)
                wx2 = hx + (tx - hx) * kj
                wy2 = hy + (ty - hy) * kj
                wz2 = hz + (tz - hz) * kj + math.sin(math.pi * kj) * 0.35
                sx2, sy2, _ = cam.project((wx2, wy2, wz2), self.w, self.h)
                self.fx.add_glow(surf, (sx2, sy2), int(16 - j * 1.8), (255, 130, 50), 0.30 - j * .035)
            self.fx.add_glow(surf, (sx, sy), 36, (255, 160, 70), 0.75)
            self.fx.add_flame(surf, (sx, sy + 2), 22, st.time, seed=3.1, intensity=1.0)
            self.fx.add_glow(surf, (sx, sy), 13, (255, 235, 180), 0.9)
        # удар
        if at >= 0.62:
            k = min(1.0, (at - 0.62) / 0.36)
            cx, cy, _ = cam.project((tx, ty, tz), self.w, self.h)
            rad = int(18 + 42 * k)
            col = (255, int(190 - 80 * k), int(100 - 60 * k))
            self.fx.add_glow(surf, (cx, cy), rad * 2, col, 0.55 * (1 - k))
            if k < 1:
                for i in range(8):
                    ang = i * math.pi / 4 + 0.3
                    r0, r1 = rad * .5, rad * (0.85 + 0.25 * k)
                    p0 = (cx + math.cos(ang) * r0, cy + math.sin(ang) * r0 * 0.75)
                    p1 = (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1 * 0.75)
                    pg.draw.line(surf, col, p0, p1, 2)

    def _draw_prompts(self, surf, cam):
        st = self.state
        t = self.terrain
        items = []
        # тайник
        if not st.secret_found:
            x, y = self.scene_data["secret"]["slab"]
            z = t.ground_z(x, y) + 0.55
            items.append(("secret", "Осмотреть треснувшую плиту", (x, y, z)))
        # масло
        if not st.oil_burning and not st.oil_consumed and not (st.burn_elapsed > 1.2 and not st.bramble_visible):
            x, y = self.scene_data["oil"]["barrel"]
            z = t.ground_z(x, y) + 0.86
            items.append(("oil", "Поджечь масло", (x, y, z)))
        st.prompt_items = items
        chosen = None
        if st.context in ("secret", "oil"):
            chosen = next((it for it in items if it[0] == st.context), None)
        elif st.context == "hover":
            # активна только сама метка или её плашка — иначе клик по соседней клетке
            # для движения случайно срабатывал бы как взаимодействие
            best = None
            for it in items:
                sx, sy, _ = cam.project(it[2], self.w, self.h)
                f = self.font_bold
                box_w = f.size(it[1])[0] + 66
                box = pg.Rect(0, 0, box_w, 38)
                box.midbottom = (int(sx), int(sy - 28))
                box.clamp_ip(pg.Rect(8, 8, self.w - 16, self.h - 16))
                d = math.hypot(sx - self.mouse[0], (sy - 3) - self.mouse[1])
                if d < 24 or box.collidepoint(self.mouse):
                    score = 0.0 if box.collidepoint(self.mouse) else d
                    if best is None or score < best[0]:
                        best = (score, it)
            chosen = best[1] if best else None
        st.active_prompt = chosen[0] if chosen else None
        if not chosen:
            return
        key, label, wp = chosen
        sx, sy, _ = cam.project(wp, self.w, self.h)
        # золотое кольцо/пульс у объекта
        pulse = 0.5 + 0.5 * math.sin(st.time * 4.0)
        self.fx.add_glow(surf, (sx, sy), int(30 + 10 * pulse), (255, 205, 120), 0.32)
        r = 11 + int(2 * pulse)
        pg.draw.polygon(surf, (255, 226, 150), [(sx, sy - r - 3), (sx + r * .72, sy - 3), (sx, sy + r - 3),
                                                 (sx - r * .72, sy - 3)], 2)
        # панель-подсказка
        f = self.font_bold
        tw = f.size(label)[0]
        box_w = tw + 66
        box = pg.Rect(0, 0, box_w, 38)
        box.midbottom = (int(sx), int(sy - 28))
        box.clamp_ip(pg.Rect(8, 8, self.w - 16, self.h - 16))
        self.panel(surf, box, fill=(17, 22, 25), accent=(214, 174, 100), radius=10, alpha=238)
        key_r = pg.Rect(box.x + 9, box.y + 8, 24, 22)
        pg.draw.rect(surf, (52, 41, 25), key_r, border_radius=5)
        pg.draw.rect(surf, (228, 190, 112), key_r, 1, border_radius=5)
        self.text(surf, "F", key_r.center, 14, (250, 232, 190), bold=True, center=True)
        self.text(surf, label, (box.x + 42, box.y + 9), 15, (238, 230, 212), bold=False)

    def _draw_toast(self, surf, text):
        st = self.state
        w = self.font_title.size(text)[0] + 78
        k = min(1.0, st.toast_t / 0.3) if st.toast_t < 0.3 else 1.0
        box = pg.Rect((self.w - w) // 2, 24, w, 46)
        self.panel(surf, box, fill=(20, 25, 28), accent=(202, 162, 92), radius=10, alpha=238)
        self.fx.add_glow(surf, (box.x + 25, box.centery), 16, (255, 210, 120), 0.45)
        self.text(surf, text, (box.centerx + 8, box.centery), 18, (245, 231, 199), bold=True, center=True)

    def _draw_grid_overlay(self, surf, cam):
        st = self.state
        t = self.terrain
        overlay = pg.Surface((self.w, self.h), pg.SRCALPHA)
        hcell = st.logical_cell
        occupied = st.occupied_cells()
        hover = st.hover_cell
        path = None
        path_head = hcell
        if st.attack is None:
            if st.path:
                path = list(st.path)
                path_head = st.logical_cell
            elif hover is not None:
                path = st.find_path(hover)
        path_set = set(path or [])

        def cell_poly(cx, cy, lift=0.045):
            pts = []
            flat_bridge = t.on_bridge(cx + .5, cy + .5, margin=0.20)
            for wx, wy in ((cx, cy), (cx + 1, cy), (cx + 1, cy + 1), (cx, cy + 1)):
                z = (t.bridge["top_z"] if flat_bridge else t.height(wx, wy)) + lift
                sx, sy, _ = cam.project((wx, wy, z), self.w, self.h)
                pts.append((sx, sy))
            return pts

        # недоступная клетка под курсором — красный контур
        if hover is not None and (not t.cell_walkable(*hover) or hover in occupied):
            pg.draw.lines(overlay, (236, 100, 84, 150), True, cell_poly(hover[0], hover[1]), 2)

        # проходимость и соседи берутся из экспортированной walk_grid (как в sim/grid.py)
        for cy in range(t.gh):
            for cx in range(t.gw):
                if not t.cell_walkable(cx, cy) or (cx, cy) in occupied:
                    continue
                in_zone = abs(cx - hcell[0]) <= 3 and abs(cy - hcell[1]) <= 3
                ruins = 6 < cx < 11 and 0 < cy < 5
                on_path = (cx, cy) in path_set
                is_hover = hover == (cx, cy)
                if not (in_zone or ruins or on_path or is_hover):
                    continue
                pts = cell_poly(cx, cy)
                dist = max(abs(cx - hcell[0]), abs(cy - hcell[1]))
                if on_path:
                    pg.draw.polygon(overlay, (110, 200, 244, 54), pts)
                    pg.draw.lines(overlay, (154, 224, 255, 190), True, pts, 2)
                elif is_hover:
                    pg.draw.polygon(overlay, (244, 196, 104, 68), pts)
                    pg.draw.lines(overlay, (255, 216, 132, 225), True, pts, 2)
                elif dist <= 2 and (cx, cy) != hcell:
                    pg.draw.polygon(overlay, (224, 180, 96, 36), pts)
                    pg.draw.lines(overlay, (246, 206, 124, 165), True, pts, 2)
                else:
                    pg.draw.lines(overlay, (176, 190, 190, 66), True, pts, 1)

        # предпросмотр пути по центрам клеток
        if path:
            pts = []
            for c in [path_head] + list(path):
                wx, wy = c[0] + .5, c[1] + .5
                z = t.ground_z(wx, wy) + 0.08
                sx, sy, _ = cam.project((wx, wy, z), self.w, self.h)
                pts.append((sx, sy))
            for a, b in zip(pts, pts[1:]):
                pg.draw.line(overlay, (120, 208, 250, 190), a, b, 2)
            for p in pts:
                pg.draw.circle(overlay, (206, 240, 255, 235), (int(round(p[0])), int(round(p[1]))), 3)

        surf.blit(overlay, (0, 0))

        # кольца под героем и врагами
        def ground_ring(wx, wy, rx, col, width=2):
            pts = []
            on_bridge = t.on_bridge(wx, wy)
            for i in range(24):
                th = i * math.tau / 24
                x = wx + math.cos(th) * rx
                y = wy + math.sin(th) * rx * 0.72
                pz = (t.bridge["top_z"] if on_bridge else t.ground_z(x, y)) + 0.05
                sx, sy, _ = cam.project((x, y, pz), self.w, self.h)
                pts.append((sx, sy))
            pg.draw.lines(surf, col, True, pts, width)

        ground_ring(st.hero_pos[0], st.hero_pos[1], 0.40, (110, 194, 255), 2)
        for e in st.enemies:
            if e["hp"] > 0:
                ground_ring(e["x"], e["y"], 0.36, (248, 104, 80), 2)
        # полоски HP над юнитами
        def bar(wx, wy, z_off, hp, mhp, col):
            sx, sy, _ = cam.project((wx, wy, t.ground_z(wx, wy) + z_off), self.w, self.h)
            bw, bh = 46, 5
            r = pg.Rect(int(sx - bw / 2), int(sy - 52), bw, bh)
            pg.draw.rect(surf, (12, 14, 18), r.inflate(4, 4), border_radius=3)
            pg.draw.rect(surf, (54, 31, 29), r, border_radius=2)
            pg.draw.rect(surf, col, (r.x, r.y, max(1, int(bw * max(0, hp) / max(1, mhp))), bh), border_radius=2)
        bar(st.hero_pos[0], st.hero_pos[1], 0.0, 20, 20, (105, 190, 255))
        for e in st.enemies:
            if e["hp"] > 0:
                bar(e["x"], e["y"], 0.0, e["hp"], e["max_hp"], (235, 118, 84))

    @staticmethod
    def _point_in_poly(px, py, pts):
        inside = False
        n = len(pts)
        j = n - 1
        for i in range(n):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi):
                inside = not inside
            j = i
        return inside

    def _pick_cell(self, pos, cam=None):
        """Клетка под курсором: проекция четырёх углов клетки и проверка попадания."""
        cam = cam or self.cam()
        t = self.terrain
        px, py = pos
        best_walk = None
        best_any = None
        for cy in range(t.gh):
            for cx in range(t.gw):
                pts = []
                flat_bridge = t.on_bridge(cx + .5, cy + .5, margin=0.20)
                for wx, wy in ((cx, cy), (cx + 1, cy), (cx + 1, cy + 1), (cx, cy + 1)):
                    z = (t.bridge["top_z"] if flat_bridge else t.height(wx, wy)) + 0.02
                    sx, sy, _ = cam.project((wx, wy, z), self.w, self.h)
                    pts.append((sx, sy))
                if not self._point_in_poly(px, py, pts):
                    continue
                mx = sum(p[0] for p in pts) / 4.0
                my = sum(p[1] for p in pts) / 4.0
                d = (px - mx) ** 2 + (py - my) ** 2
                # проходимые клетки приоритетнее: высокие скалы/мосты могут перекрываться на экране
                if t.cell_walkable(cx, cy) and (best_walk is None or d < best_walk[0]):
                    best_walk = (d, (cx, cy))
                if best_any is None or d < best_any[0]:
                    best_any = (d, (cx, cy))
        chosen = best_walk or best_any
        return chosen[1] if chosen else None

    def handle_event(self, ev):
        st = self.state
        if ev.type == pg.QUIT:
            return False
        if ev.type == pg.KEYDOWN:
            if ev.key == pg.K_ESCAPE:
                return False
            if ev.key == pg.K_q:
                st.rotate(-1)
            elif ev.key == pg.K_e:
                st.rotate(1)
            elif ev.key == pg.K_g:
                st.grid = not st.grid
            elif ev.key == pg.K_f:
                if getattr(st, "active_prompt", None):
                    st.interact(st.active_prompt)
            elif ev.key == pg.K_SPACE:
                st.start_attack()
            elif ev.key == pg.K_r:
                st.reset_anim()
            elif ev.key == pg.K_TAB:
                st.show_controls = not st.show_controls
            elif ev.key in (pg.K_w, pg.K_UP):
                st.queue_screen_dir(0, 1)
            elif ev.key in (pg.K_s, pg.K_DOWN):
                st.queue_screen_dir(0, -1)
            elif ev.key in (pg.K_a, pg.K_LEFT):
                st.queue_screen_dir(-1, 0)
            elif ev.key in (pg.K_d, pg.K_RIGHT):
                st.queue_screen_dir(1, 0)
        elif ev.type == pg.MOUSEWHEEL:
            st.zoom_target = max(38.0, min(92.0, st.zoom_target + 3.5 * ev.y))
        elif ev.type == pg.MOUSEMOTION:
            self.mouse = ev.pos
            st.context = "hover"
            st.hover_cell = self._pick_cell(ev.pos)
        elif ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
            self.mouse = ev.pos
            st.context = "hover"
            st.hover_cell = self._pick_cell(ev.pos)
            # обновим активную подсказку и при клике сразу взаимодействуем
            st.frame_dt = 1 / 60
            self._draw_prompts(pg.Surface((1, 1)), self.cam())
            if getattr(st, "active_prompt", None):
                st.interact(st.active_prompt)
            elif st.hover_cell is not None:
                goal = st.hover_cell
                if not st.request_path(goal):
                    if not self.terrain.cell_walkable(*goal):
                        st.notify("Клетка недоступна", 1.4)
                    elif goal in st.occupied_cells():
                        st.notify("Клетка занята", 1.4)
                    else:
                        st.notify("Путь не найден", 1.4)
        elif ev.type == pg.MOUSEBUTTONDOWN and ev.button == 3:
            st.context = None
            st.hover_cell = None
            st.cancel_path()
        return True


# ------------------------------------------------------------------ интерактивный запуск
def run_interactive(scene_path):
    pg.init()
    pg.display.set_caption("Лунная роща · 3D-пробник подземелий")
    screen = pg.display.set_mode((WIDTH, HEIGHT), pg.RESIZABLE)
    poc = PoC(scene_path)
    poc.state.show_controls = True
    clock = pg.time.Clock()
    running = True
    while running:
        dt = min(0.05, clock.tick(60) / 1000.0)
        for ev in pg.event.get():
            if not poc.handle_event(ev):
                running = False
                break
        if not running:
            break
        poc.state.update(dt)
        frame = poc.render_world()
        if screen.get_size() != (WIDTH, HEIGHT):
            scr = pg.display.get_surface()
            screen = scr
        if screen.get_size() != (WIDTH, HEIGHT):
            frame = pg.transform.smoothscale(frame, screen.get_size())
        screen.blit(frame, (0, 0))
        pg.display.flip()
    pg.quit()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", default=str(SCENE_PATH))
    ap.add_argument("--shots", default=None)
    ap.add_argument("--no-shadow", action="store_true")
    args = ap.parse_args()
    if args.shots:
        from tools.dungeon_3d_shots import generate_shots
        generate_shots(args.shots, args.scene, shadows=not args.no_shadow)
    else:
        run_interactive(args.scene)
