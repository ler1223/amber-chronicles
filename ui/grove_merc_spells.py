"""Пиксельные эффекты Наёмника и вражеских действий в языке эффектов Рощи.

Наследуют `ui/grove_spells.py` и `ui/elf_spells.py`: те же частицы поля (`elf_particles`),
росчерки, пиксельные глифы, пыль и обломки. Карты, у которых уже есть хороший родной эффект
(«Мощный удар», стойка щитом, аура, лёд), не переопределяются — сюда попадают только те
действия, которым нужен собственный читаемый рисунок: кровь, удар щитом, землетряс, крюк,
сосредоточение и вражеские атаки без vfx-имени.
"""
import math

import numpy as np

from ui.elf_spells import _direction, _strike
from ui.grove_spells import (
    CHAIN_LINK,
    HOOK,
    cell_point,
    debris,
    earth,
    glyph,
    pixels,
    point,
    samples,
    stroke,
)
from ui.pixsim import BOUNCE

X = np.array((1.0, 0.0, 0.0))
Y = np.array((0.0, 1.0, 0.0))
Z = np.array((0.0, 0.0, 1.0))

SHIELD = (
    "..#####..",
    ".#######.",
    "##oo#oo##",
    "##o###o##",
    "##oo#oo##",
    ".#######.",
    "..#####..",
)
RETICLE = (
    "....#....",
    "..#...#..",
    ".#.....#.",
    "#...o...#",
    "....#....",
    "#...o...#",
    ".#.....#.",
    "..#...#..",
    "....#....",
)
CROSS = (
    "...#...",
    "...#...",
    "###o###",
    "...#...",
    "...#...",
)
STAR = (
    "...#...",
    "...#...",
    "..+#+..",
    "##+#+##",
    "..+#+..",
    "...#...",
    "...#...",
)

STYLES = {
    "m_blood": .30,
    "m_shield_bash": .28,
    "m_quake": .42,
    "m_guard": .40,
    "m_hook": .34,
    "m_focus": .34,
}

LAST_ERROR = None


# ---------- выбор стиля ----------

def visual_for(card, sid):
    """Вернуть собственный m_*-стиль только там, где родной эффект не подходит.

    None означает «играть обычный эффект»: `power_strike` (росчерк клинка), `shield_wall`
    не трогаем здесь, ауры `e_war_cry`/`haste`, `ram_collapse`, `rush`, `e_avalanche`
    уже нарисованы пиксельным пилотом и выглядят в общем стиле.
    """
    d = card.d
    main = d.get("main") or {}
    target = main.get("target")
    kind = d.get("type")
    ops = {o.get("op") for o in main.get("do", ()) if isinstance(o, dict)}
    if sid == "shield_bash":
        return "m_shield_bash"
    if sid == "blood_strike" and kind == "attack":
        return "m_blood"
    if sid == "quake_strike":
        if target == "area":
            return "m_quake"
        if target == "self" and "aoe_adjacent" in ops:
            return "m_quake"
        return None
    if sid == "shield_wall":
        return "m_guard"
    if sid == "hook":
        return "m_hook"
    if sid == "focus" and kind != "attack":
        return "m_focus"
    return None


# ---------- общие помощники ----------

def _is_cell(value):
    return (isinstance(value, (tuple, list)) and len(value) == 2
            and all(isinstance(v, (int, float)) for v in value))


def _event_cell(event):
    for key in ("center", "target"):
        value = event.get(key)
        if hasattr(value, "cell"):
            return value.cell
        if _is_cell(value):
            return int(value[0]), int(value[1])
    return None


def _event_spot(view, event, z):
    """Точка цели (юнит или клетка) и точка земли под ней."""
    target = event.get("target")
    if hasattr(target, "cell"):
        return point(view, target, z), point(view, target, .04)
    if _is_cell(target):
        return cell_point(target, z), cell_point(target, .04)
    center = event.get("center")
    if _is_cell(center):
        return cell_point(center, z), cell_point(center, .04)
    unit = event["unit"]
    return point(view, unit, z), point(view, unit, .04)


def _active_card(view):
    combat = getattr(view, "combat", None)
    relics = getattr(combat, "run_relics", None)
    return getattr(relics, "active_card", None)


def _area_radius(view, event):
    r = int(event.get("radius") or 0)
    if r > 0:
        return r
    card = _active_card(view)
    main = card.d.get("main") if card is not None else {}
    r = int(main.get("radius") or 0)
    if r > 0:
        return r
    for op in main.get("do", ()) if isinstance(main, dict) else ():
        if isinstance(op, dict) and op.get("op") == "aoe_adjacent":
            return 1
    return 1


def _cells_around(cell, radius):
    cx, cy = cell
    return [(cx + dx, cy + dy) for dx in range(-radius, radius + 1)
            for dy in range(-radius, radius + 1) if max(abs(dx), abs(dy)) <= radius]


def _lunge(view, unit, axis, power=.12):
    anim = view.anim(unit)
    anim.lunge_dir = (float(axis[0]), float(axis[1]))
    anim.lunge = power


def _ring(ps, center, radius, palette, *, n=72, life=.34, inner=.22, temp=.92, size=1.3):
    """Расходящееся кольцо из пиксельных частиц по земле."""
    ang = np.linspace(0.0, math.tau, n, endpoint=False)
    r0 = radius * inner
    speed = (radius - r0) / max(.05, life)
    pos = (center[0] + np.cos(ang) * r0, center[1] + np.sin(ang) * r0, np.full(n, center[2] + .02))
    vel = (np.cos(ang) * speed, np.sin(ang) * speed, np.full(n, .18))
    ps.spawn(n, pos, vel, life=life, temp=temp, cool=1.4, drag=0.0, grav=.5,
             pal=palette, smoke=None, size=size, life_var=0)


def _slash_arc(ps, x, y, d, r, palette="steel", *, n=64, life=1.0, thick=1.35, tilt=1.0):
    """Широкая дуга удара в вертикальной плоскости по направлению d (как у оружия пилота)."""
    dx, dy = float(d[0]), float(d[1])
    length = math.hypot(dx, dy) or 1.0
    dx, dy = dx / length, dy / length
    ang = np.linspace(math.radians(118), math.radians(-38), n)
    lag = np.linspace(0.0, 1.0, n)
    px = x + np.cos(ang) * r * .58 * dx - dx * .08
    py = y + np.cos(ang) * r * .58 * dy + .02
    pz = .52 + np.sin(ang) * r * tilt
    duration = (.13 + .23 * lag) * life
    vel = (np.full(n, dx * .55), np.full(n, dy * .55), np.zeros(n))
    ps.spawn(n, (px, py, np.maximum(.06, pz)), vel, life=duration,
             temp=np.linspace(.72, 1.0, n), cool=2.4, pal=palette, smoke=None,
             size=thick, life_var=0, drag=3.4)
    k = n // 2
    ps.spawn(k, (px[::2] + dx * .035, py[::2] + dy * .035, np.maximum(.06, pz[::2] - .03)),
             (0, 0, 0), life=duration[::2] * 1.12, temp=1.0, cool=3.1, pal=palette,
             smoke=None, size=thick * 1.25, life_var=0)


# ---------- карты Наёмника ----------

def _blood(view, event):
    ps = pixels(view)
    unit = event["unit"]
    start = point(view, unit, .50)
    end, ground = _event_spot(view, event, .50)
    axis = _direction(start, end)
    dur = STYLES["m_blood"]
    _lunge(view, unit, axis, .12)
    target = event.get("target")
    if hasattr(target, "cell"):
        spots = [ground]
        radius = 0
    else:
        cell = _event_cell(event) or unit.cell
        radius = _area_radius(view, event)
        spots = [cell_point(c, .04) for c in _cells_around(cell, radius)]

    # Красный росчерк от клинка к цели.
    def streak(t):
        front = start * (1 - t) + end * t + Z * (.18 * math.sin(math.pi * t))
        stroke(ps, front - axis * .20, front, "blood", life=.085, pitch=.021, size=1.45, temp=.88)
        if t > .45:
            stroke(ps, front - axis * .10 + Z * .05, front + Z * .05, "steel",
                   life=.060, pitch=.021, size=1.3, temp=.95)

    samples(view, dur * .62, streak, rate=48)

    def cut():
        d = (axis[0], axis[1])
        _slash_arc(ps, ground[0], ground[1], d, .98, "blood", n=82, life=1.15, thick=1.7)
        _slash_arc(ps, ground[0], ground[1], (-d[1], d[0]), .78, "blood", n=64, life=.95, thick=1.45)
        _slash_arc(ps, ground[0], ground[1], d, .82, "steel", n=50, life=.85, thick=1.2)
        for spot in spots:
            debris(ps, spot + Z * .35, (d[0] * 1.35, d[1] * 1.35, .9), "blood", 18,
                   spread=1.0, life=.44, size=1.35)

    view.vfx.after(dur * .55, cut)

    def hit():
        _strike(view, end, axis, "blood", .95, weight=2.7)
        debris(ps, end, (axis[0] * 1.3, axis[1] * 1.3, .62), "blood", 22, spread=.9, life=.44)
        if radius:
            _ring(ps, ground, radius + .55, "blood", n=56, life=.3, inner=.25, temp=.85)

    view.vfx.after(dur, hit)
    return dur


def _shield_bash(view, event):
    ps = pixels(view)
    unit = event["unit"]
    start = point(view, unit, .50)
    end, ground = _event_spot(view, event, .48)
    axis = _direction(start, end)
    side = np.array((-axis[1], axis[0], 0.0))
    if float(np.linalg.norm(side)) < .01:
        side = X.copy()
    side /= float(np.linalg.norm(side))
    dur = STYLES["m_shield_bash"]
    _lunge(view, unit, axis, .17)

    def plate(t):
        # Щит летит от героя к цели, чуть поднимаясь в воздухе.
        k = min(1.0, t / .82)
        phase = k * k * (3 - 2 * k)
        pos = start * (1 - phase) + end * phase + Z * (.12 * math.sin(math.pi * k)) + axis * .18
        pitch = .072 + .042 * k
        glyph(ps, pos, side, SHIELD, "steel", pitch=pitch, life=.080)
        glyph(ps, pos + Z * .02, side, SHIELD, "brass", pitch=pitch * .56, life=.060)
        # Дуга удара у цели, когда щит уже рядом.
        if k > .45:
            stroke(ps, pos - Z * .38 + side * .30, pos + Z * .42 - side * .26,
                   "brass", life=.080, pitch=.020, size=1.45, temp=.94)
        if k > .15:
            ps.spawn(7, start * (1 - phase) + end * phase + Z * .06,
                     (-axis[0] * .4, -axis[1] * .4, .35), life=.26, pal="steel", smoke=None,
                     temp=.80, cool=1.2, size=1.2, spread=.32, jitter=.04)

    samples(view, dur * .90, plate, rate=46)

    def hit():
        _strike(view, end, axis, "brass", 1.08, weight=3.5)
        _slash_arc(ps, ground[0], ground[1], (axis[0], axis[1]), .98, "brass", n=74, life=1.0, thick=1.65)
        _slash_arc(ps, ground[0], ground[1], (axis[0], axis[1]), .74, "steel", n=50, life=.8, thick=1.25)
        earth(ps, ground, 20)
        debris(ps, end, (axis[0] * 1.5, axis[1] * 1.4, .66), "brass", 28, spread=1.0, life=.4)
        _ring(ps, ground, .92, "steel", n=64, life=.3, inner=.25, temp=.92)

    view.vfx.after(dur, hit)
    return dur


def _quake(view, event):
    ps = pixels(view)
    unit = event["unit"]
    cell = _event_cell(event) or unit.cell
    radius = _area_radius(view, event)
    center = cell_point(cell, .04)
    dur = STYLES["m_quake"]
    home = point(view, unit, .04)
    caster_inside = max(abs(unit.cell[0] - cell[0]), abs(unit.cell[1] - cell[1])) <= radius

    def rumble(t):
        k = t / .62
        if caster_inside:
            earth(ps, home, 6 + int(6 * k))
        for cx, cy in _cells_around(cell, radius):
            if (cx + cy + int(t * 14)) % 2 == 0:
                p = cell_point((cx, cy), .05)
                ps.spawn(5, (p[0] + ps.rng.uniform(-.3, .3), p[1] + ps.rng.uniform(-.3, .3), .04),
                         (0, 0, .55 + .8 * k), life=.34, pal="dust", smoke=None, temp=.72,
                         cool=.85, size=1.25, grow=.7, spread=.3, jitter=.05, drag=2.4, grav=.6)
        # Внутреннее кольцо пыли сходится к центру перед ударом.
        if int(t * 44) % 2 == 0:
            r = radius + .25 - .5 * k
            ang = ps.rng.uniform(0, math.tau, 10)
            pos = (center[0] + np.cos(ang) * r, center[1] + np.sin(ang) * r, np.full(10, .05))
            vel = (-np.cos(ang) * .9, -np.sin(ang) * .9, np.full(10, .25))
            ps.spawn(10, pos, vel, life=.28, pal="stone", smoke=None, temp=.8, cool=1.0,
                     size=1.2, life_var=0)

    samples(view, dur * .62, rumble, rate=40)

    def wave():
        _ring(ps, center, radius + .80, "stone", n=140, life=.42, inner=.2, temp=.98, size=1.65)
        view.vfx.after(.04, lambda: _ring(ps, center, radius + .62, "dust", n=110, life=.44,
                                          inner=.22, temp=.98, size=1.7))
        view.vfx.after(.08, lambda: _ring(ps, center, radius + .42, "brass", n=64, life=.3,
                                          inner=.28, temp=.98, size=1.35))
        # Трещины-лучи по земле в клетках радиуса.
        rays = 9
        for i in range(rays):
            a = math.tau * i / rays + .2
            end = center + np.array((math.cos(a) * (radius + .45), math.sin(a) * (radius + .45), 0))
            stroke(ps, center + Z * .02, end + Z * .02, "stone", life=.22, pitch=.036, size=1.45, temp=.9)

    view.vfx.after(dur * .58, wave)

    def hit():
        cells = _cells_around(cell, radius)
        for c in cells:
            g = cell_point(c, .04)
            earth(ps, g, 20 if c == cell else 12)
            debris(ps, g + Z * .08, (0, 0, 1.2), "stone", 16 if c == cell else 10,
                   spread=.9, life=.48, size=1.3)
            if c == cell:
                ps.spawn(28, g + Z * .06, (0, 0, 1.35), life=.55, pal="dust", smoke=None,
                         temp=.85, cool=.8, size=1.55, grow=1.1, spread=.55, jitter=.08,
                         drag=2.2, grav=.5, land=BOUNCE, bounce=.1)
        debris(ps, center + Z * .10, (0, 0, 1.55), "stone", 52, spread=1.3, life=.55, size=1.4)
        debris(ps, center + Z * .12, (0, 0, 1.3), "dust", 30, spread=1.05, life=.52, size=1.5)
        _strike(view, center + Z * .12, X, "stone", 1.05, debris=False, weight=4.8)
        _strike(view, center + Z * .18, Y, "brass", .32, debris=False, weight=0)

    view.vfx.after(dur, hit)
    return dur


def _guard(view, event):
    ps = pixels(view)
    unit = event["unit"]
    center = point(view, unit, .04)
    dur = STYLES["m_guard"]
    outline = ((-.32, .98), (.32, .98), (.28, .56), (0, .24), (-.28, .56), (-.32, .98))

    def plate(offset, scale, palette, life):
        pts = [center + (x * scale, offset, z * scale) for x, z in outline]
        for a, b in zip(pts, pts[1:]):
            stroke(ps, a, b, palette, life=life, pitch=.026, size=1.55, temp=.94)

    # Три слоя крупного щита-контура поднимаются один за другим.
    plate(.14, 1.0, "steel", .18)
    view.vfx.after(.07, lambda: plate(.20, 1.18, "brass", .16))
    view.vfx.after(.14, lambda: plate(.26, 1.36, "steel", .14))
    x, y, _ = center
    n = 48
    ang = np.linspace(0, math.tau, n, endpoint=False)
    rad = .46
    ps.spawn(n, (x + np.cos(ang) * rad, y + np.sin(ang) * rad, np.full(n, .05)),
             (-np.cos(ang) * .35, -np.sin(ang) * .35, np.full(n, 1.85)),
             life=.55, grav=3.4, drag=1.5, temp=.92, cool=1.05, size=1.4,
             pal="steel", smoke=None, land=BOUNCE, bounce=.2, streak=.02)
    ps.spawn(14, (x, y + .05, .55), (0, 0, 1.5), life=.4, pal="brass", smoke=None,
             temp=.94, cool=1.2, size=1.25, spread=.46, jitter=.12, drag=2.0)
    ps.spawn(30, (x, y, .04), (0, 0, .3), life=.5, pal="dust", smoke=None, temp=.64, cool=.5,
             size=1.35, grow=1.5, spread=.6, jitter=.08, drag=3.0, land=BOUNCE, bounce=.1)

    def emblem(t):
        if .10 < t < .92:
            p = center + Z * (.50 + .28 * math.sin(math.pi * t))
            glyph(ps, p, X, SHIELD, "steel", pitch=.082 + .020 * t, life=.085)
            glyph(ps, p, X, SHIELD, "brass", pitch=.050 + .012 * t, life=.060)

    samples(view, dur * .85, emblem, rate=38)
    view.vfx.after(dur * .36, lambda: view.vfx.screen_fx(shake=1.2))
    return dur


def _hook(view, event):
    ps = pixels(view)
    unit = event["unit"]
    target = event.get("target")
    start = point(view, unit, .50)
    end, ground = _event_spot(view, event, .46)
    axis = _direction(start, end)
    dur = STYLES["m_hook"]
    _lunge(view, unit, axis, .08)
    side = np.array((-axis[1], axis[0], 0.0))
    if float(np.linalg.norm(side)) < .01:
        side = X.copy()
    side /= float(np.linalg.norm(side))

    def chain(a, b, tip=False):
        delta = np.subtract(b, a)
        length = float(np.linalg.norm(delta))
        links = max(1, round(length / .24))
        heading = axis
        for i in range(links):
            t = (i + .5) / links
            pos = a + delta * t + Z * (-.14 * math.sin(math.pi * t))
            if i % 2:
                stroke(ps, pos - heading * .10, pos + heading * .10, "brass",
                       life=.065, pitch=.021, size=1.35, temp=.92)
            else:
                glyph(ps, pos, heading, CHAIN_LINK, "steel", pitch=.048, life=.060)

    def cast(t):
        front = start * (1 - t) + end * t + Z * (.26 * math.sin(math.pi * t))
        chain(start, front, True)
        glyph(ps, front, axis, HOOK, "steel", pitch=.090, life=.065)
        glyph(ps, front, axis, HOOK, "brass", pitch=.112, life=.045)

    samples(view, dur, cast, rate=48)

    def catch():
        _strike(view, end, axis, "brass", .78, weight=2.3)
        debris(ps, end, (axis[0] * 1.25, axis[1] * 1.25, .78), "brass", 24, spread=.86, life=.4)
        _ring(ps, ground, .75, "steel", n=56, life=.28, inner=.25, temp=.9)
        # Натянутая цепь ещё мгновение держит цель.
        if target is not None and hasattr(target, "alive") and target.alive:
            samples(view, .22, lambda _t: chain(point(view, unit, .50),
                                               point(view, target, .46), False), rate=44)

    view.vfx.after(dur, catch)
    return dur


def _focus(view, event):
    ps = pixels(view)
    unit = event["unit"]
    center = point(view, unit, .04)
    dur = STYLES["m_focus"]
    x, y, _ = center
    n = 64
    ang = ps.rng.uniform(0, math.tau, n)
    dx, dy = np.cos(ang), np.sin(ang)
    radius = ps.rng.uniform(.66, 1.0, n)
    ps.spawn(n, (x + dx * radius, y + dy * radius, .10 + .25 * ps.rng.random(n)),
             (-dx * 1.55, -dy * 1.55, 1.05 + .35 * ps.rng.random(n)),
             life=.45, grav=1.5, drag=1.8, temp=.98, cool=1.2, size=1.35,
             pal="light", smoke=None, jitter=.04, streak=.026)
    ps.spawn(16, (x, y, .06), (0, 0, 1.3), life=.42, pal="brass", smoke=None,
             temp=.96, cool=1.1, size=1.25, spread=.36, jitter=.1, drag=2.0)

    def mark(t):
        if .10 < t < .92:
            p = center + Z * (.82 + .22 * math.sin(math.pi * t))
            glyph(ps, p, X, RETICLE, "light", pitch=.082, life=.090)
            glyph(ps, p, X, CROSS, "brass", pitch=.076, life=.065)
            if t > .42:
                glyph(ps, p + Z * .03, X, STAR, "light", pitch=.090, life=.060)

    samples(view, dur, mark, rate=40)
    _ring(ps, center, .82, "brass", n=72, life=.34, inner=.4, temp=.95, size=1.35)
    _ring(ps, center, .62, "light", n=48, life=.28, inner=.45, temp=.98, size=1.2)
    return dur


CASTS = {
    "m_blood": _blood,
    "m_shield_bash": _shield_bash,
    "m_quake": _quake,
    "m_guard": _guard,
    "m_hook": _hook,
    "m_focus": _focus,
}


def cast(view, event):
    style = event.get("visual") or "m_focus"
    unit = event.get("unit")
    # Подпись навыка, как у обычных событий навыков (иначе кастомный путь её теряет).
    if unit is not None and hasattr(view, "float_text"):
        sk = getattr(unit, "skill_defs", {}).get(event.get("skill"))
        name = sk.get("name") if isinstance(sk, dict) else None
        if name:
            try:
                view.float_text(unit, name + (" ·авто" if event.get("auto") else ""),
                                (255, 235, 170), 14, ttl=1.0, dy=10, kind="skill")
            except Exception:
                pass
    fn = CASTS.get(style)
    if fn is None:
        return 0.0
    global LAST_ERROR
    try:
        LAST_ERROR = None
        return fn(view, event)
    except Exception as ex:
        LAST_ERROR = f"{style}: {type(ex).__name__}: {ex}"
        return STYLES.get(style, .2)


# ---------- вражеские действия без vfx-имени ----------

def _palette_for(event, unit=None):
    tag = event.get("tag")
    if tag:
        palette = {"fire": "fire", "ice": "ice", "poison": "poison", "storm": "storm",
                   "blood": "blood", "rage": "rage", "shadow": "shadow"}.get(tag)
        if palette:
            return palette
    name = f"{event.get('skill') or ''} {getattr(unit, 'skill', '') or ''}".lower()
    for words, palette in (
        (("огн", "fire", "жар", "плам", "пламени"), "fire"),
        (("лёд", "лед", "ice", "мороз", "frost", "студ"), "ice"),
        (("яд", "poison", "токсин", "зель"), "poison"),
        (("гроз", "молн", "storm", "shock", "разряд"), "storm"),
        (("кров", "blood"), "blood"),
        (("тень", "shadow", "тьм"), "shadow"),
    ):
        if any(word in name for word in words):
            return palette
    if unit is not None:
        proto = getattr(unit, "proto_id", "") or ""
        for words, palette in (("pyro", "fire"), ("cryo", "ice"), ("alch", "poison")):
            if words in proto:
                return palette
    return "rage"


def _enemy_attack(view, event, wait):
    ps = pixels(view)
    src, dst = event.get("src"), event.get("dst")
    if src is None or dst is None:
        return
    start = point(view, src, .48)
    end = point(view, dst, .46)
    axis = _direction(start, end)
    palette = _palette_for(event, src)
    kind = event.get("kind", "melee")
    if kind == "melee":
        ground = point(view, dst, .04)
        _lunge(view, src, axis, .16)
        delay = max(0.0, min(.3, (wait or .12) - .05))

        def swing():
            _slash_arc(ps, ground[0], ground[1], (axis[0], axis[1]), 1.02, palette,
                       n=80, life=1.1, thick=1.65)
            if palette != "steel":
                _slash_arc(ps, ground[0], ground[1], (-axis[1], axis[0]), .72, "steel",
                           n=48, life=.8, thick=1.25)
            _slash_arc(ps, ground[0], ground[1], (axis[0], axis[1]), .78, palette,
                       n=52, life=.85, thick=1.25)
            ps.spawn(14, end, (axis[0] * .85, axis[1] * .85, .4), life=.24, pal=palette,
                     smoke=None, temp=.9, cool=1.3, size=1.25, spread=.35, jitter=.04)
            debris(ps, ground + Z * .06, (axis[0] * 1.1, axis[1] * 1.1, .55), palette, 10,
                   spread=.7, life=.32, size=1.15)

        view.vfx.after(delay, swing)
        return

    # Выстрел/снаряд: яркая голова с хвостом долетает ровно к урону.
    dur = max(.10, min(.55, wait or .20))
    arc = .14

    def fly(t):
        q = start * (1 - t) + end * t + Z * (arc * math.sin(math.pi * t))
        axis_step = max(.06, 0.24 * (1 - .35 * t))
        stroke(ps, q - axis * axis_step, q, palette, life=.095, pitch=.019, size=1.5, temp=.98)
        ps.spawn(7, q, (axis[0] * .5, axis[1] * .5, 0), life=.07, pal=palette, smoke=None,
                 temp=1.0, cool=1.0, size=1.85, jitter=.022)
        ps.spawn(3, q - axis * .06, (-axis[0] * .35, -axis[1] * .35, .25), life=.26,
                 pal=palette, smoke=None, temp=.8, cool=1.4, size=1.15, spread=.18, drag=2.2)

    samples(view, dur, fly, rate=56)

    def land():
        _strike(view, end, axis, palette, .62, debris=False, weight=1.5)
        _ring(ps, point(view, dst, .04), .62, palette, n=44, life=.26, inner=.25, temp=.9)
        ps.spawn(14, end, (0, 0, .7), life=.3, pal=palette, smoke=None, temp=.85, cool=1.3,
                 size=1.25, spread=.75, jitter=.04)

    view.vfx.after(dur, land)


def _zone_hit(view, event):
    ps = pixels(view)
    unit = event.get("unit")
    if unit is None or not hasattr(unit, "cell"):
        return
    point_hit = point(view, unit, .46)
    ground = point(view, unit, .04)
    palette = "steel" if event.get("absorbed") and not event.get("amount") else _palette_for(event, unit)
    heavy = (event.get("amount") or 0) >= 8 or bool(event.get("absorbed"))
    _ring(ps, ground, 1.0 if heavy else .82, palette, n=84 if heavy else 64,
          life=.32, inner=.2, temp=.96, size=1.45)
    _ring(ps, ground, .72 if heavy else .58, "dust", n=48, life=.3, inner=.25, temp=.9, size=1.35)
    _strike(view, point_hit, Z, palette, 1.0 if heavy else .78, debris=False,
            weight=3.4 if heavy else 1.7)
    debris(ps, ground + Z * .08, (0, 0, .9), palette, 28 if heavy else 18,
           spread=.9 if heavy else .7, life=.44, size=1.2)
    if heavy:
        earth(ps, ground, 14)


def record(view, battle, events, wait):
    """Догнать эффектом вражеские атаки и урон, у которых нет vfx-имени."""
    if not events:
        return
    hero = getattr(battle, "hero", None)
    if hero is None:
        return
    for event in events:
        kind = event.get("t")
        if kind == "attack" and not event.get("visual"):
            src, dst = event.get("src"), event.get("dst")
            if src is not None and dst is not None and getattr(src, "team", None) != getattr(hero, "team", None):
                _enemy_attack(view, event, wait)
        elif kind == "damage":
            dkind = event.get("kind")
            unit = event.get("unit")
            if unit is None or not (event.get("amount") or event.get("absorbed")):
                continue
            enemy_phase = bool(getattr(battle, "enemy_phase", False))
            if dkind in ("zone", "collision") or (dkind == "spell" and enemy_phase):
                _zone_hit(view, event)
