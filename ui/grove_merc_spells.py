"""Боевые эффекты Наёмника и вражеских действий: пиксельные частицы поверх поля."""
import math

import numpy as np

from ui.grove_spells import (
    cell_point,
    debris,
    direction,
    earth,
    glyph,
    pixels,
    point,
    samples,
    stroke,
)

X = np.array((1.0, 0.0, 0.0))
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
HOOK = (
    ".....##.",
    "....###.",
    "...##o#.",
    "..##o##.",
    ".##o##..",
    "##o##...",
    "#o##....",
    "##......",
)
CHAIN_LINK = (
    ".++#.",
    "o...+",
    ".oo+.",
)
CROSS = (
    "...#...",
    "...#...",
    "...#...",
    "###o###",
    "...#...",
    "...#...",
    "...#...",
)
HEART = (
    ".##.##.",
    "#######",
    "#######",
    ".#####.",
    "..###..",
    "...#...",
)

FX_STEEL = (225, 242, 255)
FX_GOLD = (255, 211, 120)
FX_BLOOD = (255, 88, 78)
FX_RAGE = (255, 126, 76)
FX_LIGHT = (170, 232, 255)
FX_NATURE = (150, 245, 170)
FX_FIRE = (255, 158, 72)
FX_ICE = (168, 222, 255)
FX_POISON = (165, 238, 112)
FX_STORM = (255, 239, 126)
FX_COLORS = {"fire": FX_FIRE, "ice": FX_ICE, "poison": FX_POISON, "storm": FX_STORM,
             "steel": FX_STEEL, "brass": FX_GOLD, "blood": FX_BLOOD, "rage": FX_RAGE,
             "light": FX_LIGHT, "nature": FX_NATURE, "dust": (210, 190, 150),
             "stone": (210, 180, 140), "spirit": (190, 160, 255)}


def _fx(view):
    return getattr(view, "battle_fx", None)


LAST_ERROR = None


STYLE_INFO = {
    "m_slash": (0.22, "steel"),
    "m_heavy": (0.30, "brass"),
    "m_lunge": (0.25, "steel"),
    "m_shield_bash": (0.25, "brass"),
    "m_blood": (0.23, "blood"),
    "m_quake": (0.32, "stone"),
    "m_guard": (0.42, "steel"),
    "m_war_cry": (0.42, "brass"),
    "m_haste": (0.32, "steel"),
    "m_focus": (0.32, "light"),
    "m_mark": (0.26, "rage"),
    "m_power": (0.42, "brass"),
    "m_hook": (0.32, "steel"),
    "m_whirl": (0.32, "steel"),
    "m_dash": (0.22, "dust"),
    "m_heal": (0.34, "nature"),
    "m_buff": (0.34, "steel"),
    "mob_bolt": (0.28, "rage"),
    "mob_volley": (0.33, "rage"),
    "mob_zone": (0.34, "rage"),
    "mob_buff": (0.38, "rage"),
    "mob_guard": (0.38, "steel"),
    "mob_heal": (0.36, "nature"),
}


def visual_for(card, sid):
    """Выбрать визуальный стиль карты Наёмника (или нейтрала под его управлением)."""
    d = card.d
    main = d.get("main") or {}
    ops = {o.get("op") for o in main.get("do", ()) if isinstance(o, dict)}
    tags = set(card.tag_ids)
    target = main.get("target")
    kind = d.get("type")
    if sid == "shield_bash" or sid == "shield_charge":
        return "m_shield_bash"
    if sid == "hook":
        return "m_hook"
    if sid == "blood_strike" or sid == "bloodlet":
        return "m_blood"
    if "blood" in tags or "bleed" in ops or "bleed_spread" in ops:
        if kind == "attack" or sid in ("blood_strike", "bloodlet"):
            return "m_blood"
    if sid in ("e_war_cry", "inspire"):
        return "m_mark" if target == "enemy" and kind != "power" else "m_war_cry"
    if sid == "mountain_hold":
        return "m_guard"
    if sid == "shield_wall":
        if kind == "attack":
            return "m_heavy"
        return "m_guard"
    if sid == "brace" or sid == "riposte" or sid == "undying_rage":
        return "m_guard"
    if sid == "focus":
        return "m_focus" if kind != "power" else "m_power"
    if sid == "haste":
        return "m_haste"
    if sid in ("rush", "charge"):
        return "m_dash"
    if sid == "whirlwind":
        return "m_whirl"
    if sid == "lunge":
        return "m_lunge"
    if sid == "e_heal":
        return "m_heal"
    if sid == "quake_strike":
        return "m_quake" if target in ("area", "self") or "area" in (main.get("target"),) else "m_heavy"
    if sid == "ram_collapse":
        return "m_heavy"
    if sid == "e_avalanche":
        return "m_quake"
    if kind == "power":
        return "m_mark" if target == "enemy" else "m_power"
    if kind == "attack":
        if target == "area":
            return "m_quake"
        if "body_slam" in ops or "shield_bash" in ops or ops & {"block", "fort"}:
            return "m_shield_bash"
        if ops & {"stun", "push", "pull", "fracture", "collide_x2", "aoe_target"} or card.cost >= 2:
            return "m_heavy"
        return "m_slash"
    if target == "enemy":
        if ops & {"fracture", "weak", "vulnerable", "strip_shield", "root", "push", "pull"}:
            return "m_mark"
        return "m_mark"
    if target in ("cell_step", "cell_dash", "reach"):
        return "m_dash"
    if "heal" in ops:
        return "m_heal"
    if ops & {"block", "counter", "fort", "thorns", "cleanse"}:
        return "m_guard"
    if ops & {"strength", "momentum", "charge", "draw", "energy", "fetch_card", "discount"}:
        return "m_focus"
    return "m_buff"


def enemy_visual_for(sid, name, target, center, radius, tag=None):
    """Стиль для вражеского действия с vfx-именем."""
    text = f"{sid or ''} {name or ''}".lower()
    if any(word in text for word in ("леч", "heal", "молитв", "благослов")):
        return "mob_heal"
    if any(word in text for word in ("щит", "блок", "guard", "заслон", "стойк", "прикры")):
        return "mob_guard"
    if target is not None:
        if any(word in text for word in ("volley", "залп", "arrow", "стрел", "лук", "выстрел")):
            return "mob_volley"
        return "mob_bolt"
    if center is not None and (radius or 0) > 0:
        if any(word in text for word in ("volley", "залп", "arrow", "стрел", "луч", "ливень")):
            return "mob_volley"
        return "mob_zone"
    return "mob_buff"


def _axis(start, end):
    v = np.subtract(end, start)
    v[2] = 0.0
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-6 else X.copy()


def _side(axis):
    v = np.array((-axis[1], axis[0], 0.0))
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-6 else np.array((0.0, 1.0, 0.0))


def _line(ps, pts, palette, **kw):
    for a, b in zip(pts, pts[1:]):
        stroke(ps, a, b, palette, **kw)


def _ring(ps, center, radius, palette, *, count=36, speed=1.3, life=.42, tilt=.62,
          z=.06, size=1.25, up=.15):
    ang = np.linspace(0.0, math.tau, count, endpoint=False)
    pos = (center[0] + np.cos(ang) * radius,
           center[1] + np.sin(ang) * radius * tilt,
           np.full(count, center[2] + z))
    vel = (np.cos(ang) * speed, np.sin(ang) * speed * tilt, np.full(count, up))
    ps.spawn(count, pos, vel, life=life, pal=palette, smoke=None, size=size,
             temp=.9, cool=.55, drag=2.1, jitter=.012, life_var=.2)


def _ground(view, unit=None, cell=None, center=None):
    if unit is not None:
        x, y = view.ground_pos(unit)
        return np.array((x, y, 0.0))
    if cell is not None:
        return cell_point(cell, 0.0)
    if center is not None:
        return cell_point(center, 0.0)
    return Z * 0.0


def _arc_paint(ps, end, axis, side, radius, palette, t, *, lift=.58, sweep=2.3, width=1.5):
    a0 = -sweep * 0.5
    a = a0 + sweep * t
    ca = end + Z * lift
    p = ca + side * (math.sin(a) * radius) + Z * (math.cos(a) * radius * .72) + axis * (0.12 * math.sin(math.pi * t))
    a_prev = a0 + sweep * max(0.0, t - 0.10)
    q = ca + side * (math.sin(a_prev) * radius) + Z * (math.cos(a_prev) * radius * .72) + axis * (
        0.12 * math.sin(math.pi * max(0.0, t - 0.10)))
    stroke(ps, q, p, palette, life=.085, size=width, pitch=.03)
    stroke(ps, q + axis * .035, p + axis * .035, "light", life=.055, size=width * .62, pitch=.04)


def _slash(view, unit, target, style, event):
    ps = pixels(view)
    start = point(view, unit, .5)
    end = point(view, target, .56) if target is not None and hasattr(target, "cell") else (
        cell_point(event["center"], .56) if event.get("center") is not None else point(view, unit, .56))
    ground = _ground(view, unit=target) if target is not None and hasattr(target, "cell") else (
        _ground(view, center=event["center"]) if event.get("center") is not None else _ground(view, unit=unit))
    axis = _axis(start, end)
    side = _side(axis)
    dur, pal = STYLE_INFO.get(style, (.22, "steel"))
    heavy = style == "m_heavy"
    fx = _fx(view)
    if fx is not None:
        fx.slash(unit, target, center=event.get("center"), color=FX_GOLD if heavy else FX_STEEL,
                 heavy=heavy, dur=dur)
    radius = .78 if heavy else .62
    a = view.anim(unit)
    a.lunge_dir = (float(axis[0]), float(axis[1]))
    a.lunge = 0.12 if heavy else 0.09

    def cut(t):
        _arc_paint(ps, end, axis, side, radius * (.72 + .28 * t), pal, t, lift=.56, width=1.8 if heavy else 1.45)
        if heavy and t > .35:
            stroke(ps, end - side * .35 + Z * .25, end + side * .35 + Z * .85, "rage",
                   life=.08, size=1.25, pitch=.04)

    samples(view, dur, cut, rate=50)

    def hit():
        debris(ps, end, (axis[0] * 1.5, axis[1] * 1.5, .45), "steel" if not heavy else "brass",
               30 if heavy else 17, spread=.9 if heavy else .72, life=.34)
        ps.spawn(18 if heavy else 11, end, (axis[0] * .9, axis[1] * .9, .22), life=.28, pal="dust",
                 smoke=None, temp=.6, cool=.9, size=1.18, spread=.55, jitter=.04, drag=2.4)
        view.vfx.screen_fx(shake=3.2 if heavy else 1.7, hitstop=.025 if heavy else 0.0)
        if heavy:
            earth(ps, ground, 12)

    view.vfx.after(dur, hit)
    return dur


def _shield_bash(view, unit, target, event):
    ps = pixels(view)
    start = point(view, unit, .5)
    end = point(view, target, .55) if target is not None and hasattr(target, "cell") else (
        cell_point(event["center"], .55) if event.get("center") is not None else point(view, unit, .55))
    axis = _axis(start, end)
    dur = .25
    a = view.anim(unit)
    a.lunge_dir = (float(axis[0]), float(axis[1]))
    a.lunge = .16
    fx = _fx(view)
    if fx is not None:
        fx.bash(unit, target, center=event.get("center"), color=FX_GOLD, dur=dur)

    def raise_shield(t):
        if .25 <= t <= .8:
            p = end - axis * (.18 * (1 - t)) + Z * (.04 + .10 * math.sin(math.pi * t))
            glyph(ps, p, X, SHIELD, "steel", pitch=.046, life=.075)
            if t > .45:
                glyph(ps, p + Z * .05, X, SHIELD, "brass", pitch=.055, life=.05)
        if t > .3:
            _ring(ps, end - Z * .55, .30 + .35 * t, "brass", count=28, speed=1.7, life=.25, z=.02, tilt=.58)

    samples(view, dur, raise_shield, rate=48)

    def hit():
        debris(ps, end, (axis[0] * 1.7, axis[1] * 1.7, .48), "steel", 24, spread=.9, life=.36)
        debris(ps, end - Z * .45, (0, 0, .65), "dust", 15, spread=.6, life=.38)
        _ring(ps, end - Z * .5, .25, "brass", count=22, speed=2.4, life=.3, z=.03, tilt=.6)
        view.vfx.screen_fx(shake=3.1, hitstop=.018)

    view.vfx.after(dur, hit)
    return dur


def _blood_slash(view, unit, target, event):
    ps = pixels(view)
    start = point(view, unit, .5)
    end = point(view, target, .56) if target is not None and hasattr(target, "cell") else (
        cell_point(event["center"], .56) if event.get("center") is not None else point(view, unit, .56))
    axis = _axis(start, end)
    side = _side(axis)
    dur = .23
    a = view.anim(unit)
    a.lunge_dir = (float(axis[0]), float(axis[1]))
    a.lunge = .1
    fx = _fx(view)
    if fx is not None:
        fx.slash(unit, target, center=event.get("center"), color=FX_BLOOD, heavy=False, dur=dur)

    def cut(t):
        _arc_paint(ps, end, axis, side, .65 * (.7 + .3 * t), "blood", t, lift=.55, sweep=2.5, width=1.5)
        if t > .3:
            _arc_paint(ps, end + axis * .04, -axis, side, .52 * t, "rage", 1 - t * .7, lift=.62, sweep=1.7, width=1.2)

    samples(view, dur, cut, rate=50)

    def hit():
        debris(ps, end, (axis[0] * 1.4, axis[1] * 1.4, .4), "blood", 26, spread=.85, life=.4)
        ps.spawn(16, end, (0, 0, .24), life=.32, pal="blood", smoke=None, temp=.8, cool=.8, size=1.1,
                 spread=.55, jitter=.04, drag=2.6)
        _ring(ps, end - Z * .55, .22, "blood", count=18, speed=1.5, life=.26, z=.02, tilt=.62)
        view.vfx.screen_fx(shake=2.0)

    view.vfx.after(dur, hit)
    return dur


def _quake(view, unit, target, event):
    ps = pixels(view)
    if target is not None and hasattr(target, "cell"):
        end = _ground(view, unit=target)
    elif event.get("center") is not None:
        end = _ground(view, center=event["center"])
    else:
        end = _ground(view, unit=unit)
    radius = max(1, int(event.get("radius") or 0) + 1) * .48
    dur = .32
    fx = _fx(view)
    if fx is not None:
        fx.quake(unit, target, event.get("center"), color=FX_GOLD, radius=max(1, int(event.get("radius") or 0) + 1),
                 dur=dur)

    def gather(t):
        if t < .58:
            _ring(ps, end, radius * (.55 + .45 * t), "stone", count=24, speed=.5, life=.18, z=.03, tilt=.55)
        elif int(t * 50) % 2 == 0:
            earth(ps, end + (0, 0, .05), 10)
            _ring(ps, end, radius * (.4 + 1.0 * (t - .58)), "dust", count=34, speed=1.8, life=.38, z=.03, tilt=.55)

    samples(view, dur, gather, rate=52)

    def hit():
        earth(ps, end, 34)
        debris(ps, end, (0, 0, 1.0), "stone", 34, spread=1.25, life=.48)
        _ring(ps, end, radius * .8, "brass", count=28, speed=2.4, life=.34, z=.04, tilt=.56)
        view.vfx.screen_fx(shake=4.6, hitstop=.025)

    view.vfx.after(dur * .68, hit)
    return dur


def _guard(view, unit, event):
    ps = pixels(view)
    center = _ground(view, unit=unit)
    dur = STYLE_INFO["m_guard"][0]
    strong = True
    fx = _fx(view)
    if fx is not None:
        fx.dome(unit, color=FX_STEEL, dur=dur)

    def rise(t):
        if t < .2:
            _ring(ps, center, .45 * (1 - t * 2.5), "steel", count=24, speed=-.4, life=.2, z=.04, tilt=.6)
        k = min(1.0, t / .65)
        if t < .85:
            p = center + Z * (.24 + .72 * k)
            glyph(ps, p, X, SHIELD, "steel", pitch=.052 * (0.85 + k * .35), life=.095)
            if t > .35:
                glyph(ps, p + Z * .07, X, SHIELD, "brass", pitch=.048 * (0.85 + k * .4), life=.07)
        if t > .2:
            _ring(ps, center, .42 + .25 * math.sin(math.pi * t), "steel", count=30, speed=.9, life=.32,
                  z=.06 + .34 * k, tilt=.62, up=.34)

    samples(view, dur, rise, rate=48)

    def flash():
        _ring(ps, center, .55, "brass", count=30, speed=2.2, life=.28, z=.05, tilt=.6)
        debris(ps, center + Z * .55, (0, 0, .45), "steel", 16, spread=.8, life=.34)
        view.vfx.screen_fx(shake=1.2)

    view.vfx.after(dur * .62, flash)
    return dur


def _war_cry(view, unit, event):
    ps = pixels(view)
    center = _ground(view, unit=unit)
    dur = STYLE_INFO["m_war_cry"][0]
    fx = _fx(view)
    if fx is not None:
        fx.aura(unit, color=FX_GOLD, kind="war", dur=dur)

    def cry(t):
        if t < .75:
            _ring(ps, center, .25 + .75 * t, "brass", count=32, speed=1.25, life=.5, z=.05, tilt=.58, up=.24)
            if t > .18:
                ps.spawn(14, (center[0], center[1], .12), (0, 0, .9 + .6 * t), life=.55, pal="rage",
                         smoke=None, temp=.85, cool=.8, size=1.2, spread=.42, jitter=.3, drag=2.2)
        if t > .3 and t < .92:
            glyph(ps, center + Z * (.62 + .28 * math.sin(math.pi * t)), X, BROAD, "brass",
                  pitch=.05, life=.075)

    samples(view, dur, cry, rate=46)

    def flash():
        debris(ps, center + Z * .55, (0, 0, .55), "brass", 20, spread=.9, life=.36)
        view.vfx.screen_fx(shake=1.4, flash=0.035, color=(255, 195, 95))

    view.vfx.after(dur * .5, flash)
    return dur


def _haste(view, unit, event):
    ps = pixels(view)
    center = _ground(view, unit=unit)
    dur = STYLE_INFO["m_haste"][0]
    fx = _fx(view)
    if fx is not None:
        fx.aura(unit, color=FX_STEEL, kind="haste", dur=dur)

    def run(t):
        ang = t * math.tau * 1.2
        for i in range(7):
            a = ang + i * math.tau / 7
            p = center + (math.cos(a) * .42, math.sin(a) * .42 * .58, .18 + .35 * t)
            q = p + (math.cos(a) * .25, math.sin(a) * .25 * .58, .24)
            stroke(ps, p, q, "steel", life=.075, size=1.2, pitch=.035)
        earth(ps, center, 3)

    samples(view, dur, run, rate=48)
    view.vfx.after(dur * .55, lambda: _ring(ps, center, .42, "brass", count=22, speed=1.7, life=.28))
    return dur


def _focus(view, unit, event):
    ps = pixels(view)
    center = _ground(view, unit=unit)
    dur = STYLE_INFO["m_focus"][0]
    fx = _fx(view)
    if fx is not None:
        fx.aura(unit, color=FX_LIGHT, kind="focus", dur=dur)

    def focus(t):
        if t < .72:
            _ring(ps, center, .52 * (1 - t * .8), "light", count=26, speed=-.7, life=.24, z=.05 + .55 * t,
                  tilt=.62)
        if .22 < t < .86:
            glyph(ps, center + Z * .62, X, RETICLE, "light", pitch=.056, life=.07)
            glyph(ps, center + Z * .62, X, CROSS, "brass", pitch=.065, life=.055)

    samples(view, dur, focus, rate=48)

    def flash():
        _ring(ps, center, .46, "light", count=24, speed=1.8, life=.25, z=.45, tilt=.64)
        view.vfx.screen_fx(shake=1.0)

    view.vfx.after(dur * .58, flash)
    return dur


def _mark(view, unit, target, event):
    ps = pixels(view)
    end = point(view, target, .54) if target is not None and hasattr(target, "cell") else (
        cell_point(event["center"], .54) if event.get("center") is not None else point(view, unit, .54))
    ground = _ground(view, unit=target) if target is not None and hasattr(target, "cell") else (
        _ground(view, center=event.get("center")) if event.get("center") is not None else _ground(view, unit=unit))
    dur = STYLE_INFO["m_mark"][0]
    fx = _fx(view)
    if fx is not None:
        fx.aura(target if target is not None and hasattr(target, "cell") else unit, color=FX_RAGE, kind="mark", dur=dur)

    def mark(t):
        if t < .8:
            _ring(ps, ground, .58 * (1 - t * .62), "rage", count=24, speed=-.6, life=.2, z=.05 + .52 * t, tilt=.62)
        if .25 < t < .9:
            glyph(ps, end, X, RETICLE, "rage", pitch=.052, life=.075)
            glyph(ps, end, X, CROSS, "brass", pitch=.06, life=.06)

    samples(view, dur, mark, rate=48)

    def hit():
        debris(ps, end, (0, 0, .55), "rage", 14, spread=.7, life=.3)
        view.vfx.screen_fx(shake=1.4)

    view.vfx.after(dur * .7, hit)
    return dur


def _power(view, unit, event):
    ps = pixels(view)
    center = _ground(view, unit=unit)
    dur = STYLE_INFO["m_power"][0]
    fx = _fx(view)
    if fx is not None:
        fx.aura(unit, color=FX_GOLD, kind="power", dur=dur)

    def rise(t):
        if t < .9:
            _ring(ps, center, .42 + .2 * t, "brass", count=28, speed=.8, life=.36, z=.05, tilt=.6, up=.32)
            ps.spawn(14, (center[0], center[1], .08), (0, 0, .95), life=.55, pal="brass",
                     smoke=None, temp=.85, cool=.65, size=1.25, spread=.38, jitter=.22, drag=2.0)
        if .25 < t < .9:
            glyph(ps, center + Z * (.38 + .58 * t), X, CROSS, "brass", pitch=.05, life=.07)

    samples(view, dur, rise, rate=46)
    view.vfx.after(dur * .55, lambda: debris(ps, center + Z * .38, (0, 0, .8), "brass", 16, spread=.7, life=.36))
    return dur


def _hook(view, unit, target, event):
    ps = pixels(view)
    start = point(view, unit, .5)
    end = point(view, target, .54) if target is not None and hasattr(target, "cell") else (
        cell_point(event["center"], .54) if event.get("center") is not None else point(view, unit, .54))
    axis = _axis(start, end)
    dist = float(np.linalg.norm((end - start)[:2]))
    dur = STYLE_INFO["m_hook"][0]
    fx = _fx(view)
    if fx is not None:
        fx.hook(unit, target, center=event.get("center"), color=FX_STEEL, dur=dur)

    def cast(t):
        front = min(1.0, t / .65)
        cur = start + (end - start) * front
        if .08 < t < .9:
            n = max(2, int(dist / .22))
            for i in range(n + 1):
                u = (i / n) * front
                p = start + (end - start) * u + Z * (.05 * math.sin(math.pi * u))
                if i % 2 == 0:
                    glyph(ps, p, axis, CHAIN_LINK, "steel", pitch=.045, life=.045)
        if .62 < t < .9:
            glyph(ps, end, X, HOOK, "steel", pitch=.055, life=.06)
        if t < .5:
            stroke(ps, start, cur, "brass", life=.055, size=1.1, pitch=.05)

    samples(view, dur, cast, rate=54)

    def hit():
        debris(ps, end, (axis[0] * 1.1, axis[1] * 1.1, .45), "steel", 16, spread=.7, life=.32)
        view.vfx.screen_fx(shake=2.0)

    view.vfx.after(dur * .62, hit)
    return dur


def _whirl(view, unit, event):
    ps = pixels(view)
    center = _ground(view, unit=unit)
    dur = STYLE_INFO["m_whirl"][0]
    view.anim(unit).lunge = .08
    fx = _fx(view)
    if fx is not None:
        fx.whirl(unit, color=FX_STEEL, dur=dur)

    def spin(t):
        ang = t * math.tau * 1.6
        for i in range(2):
            p0 = center + (math.cos(ang + i * math.pi) * .58, math.sin(ang + i * math.pi) * .58, .58)
            p1 = center + (math.cos(ang + i * math.pi + .55) * .58, math.sin(ang + i * math.pi + .55) * .58, .58)
            stroke(ps, p0, p1, "steel", life=.08, size=1.5, pitch=.032)
        if int(t * 30) % 2 == 0:
            _ring(ps, center, .62, "steel", count=22, speed=-2.0, life=.22, z=.25, tilt=.58)

    samples(view, dur, spin, rate=52)
    view.vfx.after(dur * .6, lambda: (debris(ps, center + Z * .5, (0, 0, .45), "steel", 18, spread=.9, life=.32),
                                      view.vfx.screen_fx(shake=2.4)))
    return dur


def _dash(view, unit, event):
    ps = pixels(view)
    start = _ground(view, unit=unit)
    dest = _ground(view, center=event.get("center")) if event.get("center") is not None else start
    dur = STYLE_INFO["m_dash"][0]
    axis = _axis(start, dest)
    fx = _fx(view)
    if fx is not None:
        fx.dash(unit, event.get("center"), color=FX_STEEL, dur=dur)

    def run(t):
        _ring(ps, start, .38 * (1 - t * .5), "dust", count=16, speed=.7, life=.26, z=.03, tilt=.55)
        if dest is not start:
            p = start + (dest - start) * min(1.0, t / .7)
            debris(ps, p + Z * .06, (0, 0, .3), "dust", 6, spread=.35, life=.28)

    samples(view, dur, run, rate=44)

    def hit():
        _ring(ps, dest, .35, "dust", count=18, speed=1.4, life=.26, z=.03, tilt=.55)
        earth(ps, dest, 8)

    view.vfx.after(dur * .65, hit)
    return dur


def _heal(view, unit, target, event):
    ps = pixels(view)
    center = _ground(view, unit=target) if target is not None and hasattr(target, "cell") else _ground(view, unit=unit)
    dur = STYLE_INFO["m_heal"][0]
    fx = _fx(view)
    if fx is not None:
        fx.aura(target if target is not None and hasattr(target, "cell") else unit, color=FX_NATURE, kind="heal", dur=dur)

    def rise(t):
        if t < .9:
            _ring(ps, center, .38, "nature", count=20, speed=.55, life=.35, z=.05, tilt=.58, up=.32)
            ps.spawn(12, (center[0], center[1], .08), (0, 0, .85), life=.5, pal="nature",
                     smoke=None, temp=.8, cool=.7, size=1.15, spread=.3, jitter=.2, drag=2.0)
            if .2 < t < .85:
                glyph(ps, center + Z * (.45 + .32 * t), X, CROSS, "nature", pitch=.047, life=.065)

    samples(view, dur, rise, rate=44)
    view.vfx.after(dur * .6, lambda: view.vfx.screen_fx(flash=0.02, color=(155, 235, 165)))
    return dur


def _buff(view, unit, event):
    ps = pixels(view)
    center = _ground(view, unit=unit)
    dur = STYLE_INFO["m_buff"][0]
    fx = _fx(view)
    if fx is not None:
        fx.aura(unit, color=FX_STEEL, kind="buff", dur=dur)

    def rise(t):
        _ring(ps, center, .36 + .16 * t, "steel", count=22, speed=.65, life=.34, z=.05, tilt=.6, up=.25)
        if .2 < t < .85:
            glyph(ps, center + Z * (.38 + .32 * t), X, CROSS, "brass", pitch=.046, life=.07)

    samples(view, dur, rise, rate=44)
    return dur


BROAD = (
    "...###...",
    "..#####..",
    ".##o#o##.",
    "###ooo###",
    ".#oo#oo#.",
    "..#ooo#..",
    "...###...",
)

CASTS = {
    "m_slash": lambda v, e: _slash(v, e["unit"], e.get("target"), "m_slash", e),
    "m_heavy": lambda v, e: _slash(v, e["unit"], e.get("target"), "m_heavy", e),
    "m_lunge": lambda v, e: _slash(v, e["unit"], e.get("target"), "m_heavy", e),
    "m_shield_bash": lambda v, e: _shield_bash(v, e["unit"], e.get("target"), e),
    "m_blood": lambda v, e: _blood_slash(v, e["unit"], e.get("target"), e),
    "m_quake": lambda v, e: _quake(v, e["unit"], e.get("target"), e),
    "m_guard": lambda v, e: _guard(v, e["unit"], e),
    "m_war_cry": lambda v, e: _war_cry(v, e["unit"], e),
    "m_haste": lambda v, e: _haste(v, e["unit"], e),
    "m_focus": lambda v, e: _focus(v, e["unit"], e),
    "m_mark": lambda v, e: _mark(v, e["unit"], e.get("target"), e),
    "m_power": lambda v, e: _power(v, e["unit"], e),
    "m_hook": lambda v, e: _hook(v, e["unit"], e.get("target"), e),
    "m_whirl": lambda v, e: _whirl(v, e["unit"], e),
    "m_dash": lambda v, e: _dash(v, e["unit"], e),
    "m_heal": lambda v, e: _heal(v, e["unit"], e.get("target"), e),
    "m_buff": lambda v, e: _buff(v, e["unit"], e),
}


def _mob_palette(event):
    name = f"{event.get('skill') or ''} {getattr(event.get('unit'), 'skill_defs', {}).get(event.get('skill'), {}).get('name', '')}".lower()
    if any(word in name for word in ("огн", "fire", "жар", "плам")):
        return "fire"
    if any(word in name for word in ("лёд", "лед", "ice", "мороз", "frost")):
        return "ice"
    if any(word in name for word in ("яд", "poison", "токсин")):
        return "poison"
    if any(word in name for word in ("гроз", "молн", "storm", "shock")):
        return "storm"
    if any(word in name for word in ("кров", "blood")):
        return "blood"
    return "rage"


def _mob_target_point(view, event, default=None):
    target = event.get("target")
    if target is not None and hasattr(target, "cell"):
        return point(view, target, .5)
    if event.get("center") is not None:
        return cell_point(event["center"], .5)
    if default is not None:
        return point(view, default, .5)
    return cell_point(event.get("center") or (0, 0), .5)


def _mob_bolt(view, event, style):
    ps = pixels(view)
    unit = event["unit"]
    start = point(view, unit, .5)
    end = _mob_target_point(view, event, unit)
    pal = _mob_palette(event)
    axis = _axis(start, end)
    side = _side(axis)
    dur = STYLE_INFO[style][0]
    heavy = style == "mob_volley"
    n = 4 if heavy else 1
    fx = _fx(view)
    if fx is not None:
        color = FX_COLORS.get(pal, FX_RAGE)
        dst = event.get("target") if event.get("target") is not None else event.get("center")
        if dst is None:
            dst = unit
        fx.bolt(unit, dst, color=color, dur=dur, volley=heavy)

    def fly(t):
        k = min(1.0, t / .78)
        for i in range(n):
            off = (i - (n - 1) / 2) * .16 if heavy else 0.0
            p = start + (end - start) * k + side * off + Z * (.08 * math.sin(math.pi * k))
            q = start + (end - start) * max(0.0, k - .12) + side * off
            stroke(ps, q, p, pal, life=.075, size=1.35 if heavy else 1.1, pitch=.03)
            if k < .95:
                ps.spawn(3, p, (0, 0, 0), life=.14, pal="light" if not heavy else pal, smoke=None,
                         size=1.1, spread=.06, jitter=.015, cool=1.2)

    samples(view, dur, fly, rate=56)

    def hit():
        debris(ps, end, (axis[0] * 1.1, axis[1] * 1.1, .45), pal, 28 if heavy else 15, spread=.8, life=.34)
        _ring(ps, end - Z * .48, .25 if not heavy else .46, pal, count=24, speed=1.8, life=.28)
        view.vfx.screen_fx(shake=3.0 if heavy else 1.8)

    view.vfx.after(dur * .78, hit)
    return dur


def _mob_zone(view, event):
    ps = pixels(view)
    unit = event["unit"]
    center = _ground(view, center=event.get("center")) if event.get("center") is not None else _ground(view, unit=unit)
    pal = _mob_palette(event)
    dur = STYLE_INFO["mob_zone"][0]
    radius = max(1, int(event.get("radius") or 0) + 1) * .42
    fx = _fx(view)
    if fx is not None:
        fx.zone(event.get("center"), unit=unit, color=FX_COLORS.get(pal, FX_RAGE),
                radius=max(1.0, radius / .42), dur=dur)

    def charge(t):
        if t < .72:
            _ring(ps, center, radius * (1.05 - .65 * t), pal, count=32, speed=-.6, life=.24, z=.03, tilt=.56)
        else:
            _ring(ps, center, radius * (.4 + (t - .72) * 2.4), pal, count=42, speed=2.5, life=.38, z=.04, tilt=.56)

    samples(view, dur, charge, rate=54)

    def burst():
        earth(ps, center, 18)
        debris(ps, center, (0, 0, .85), pal, 34, spread=1.15, life=.42)
        _ring(ps, center, radius * .9, pal, count=34, speed=2.8, life=.36, z=.04, tilt=.56)
        view.vfx.screen_fx(shake=3.8, hitstop=.02, flash=.04, color={"fire": (255, 150, 70), "ice": (160, 220, 255),
                                                                   "poison": (160, 230, 110), "storm": (255, 235, 130)}.get(pal, (255, 130, 110)))

    view.vfx.after(dur * .72, burst)
    return dur


def _mob_buff(view, event, style):
    ps = pixels(view)
    unit = event["unit"]
    recipient = event.get("target") if style == "mob_heal" and hasattr(event.get("target"), "cell") else unit
    center = _ground(view, unit=recipient)
    pal = "nature" if style == "mob_heal" else ("steel" if style == "mob_guard" else _mob_palette(event))
    dur = STYLE_INFO[style][0]
    fx = _fx(view)
    if fx is not None:
        color = FX_COLORS.get(pal, FX_RAGE)
        if style == "mob_heal":
            fx.aura(recipient, color=FX_NATURE, kind="heal", dur=dur)
        elif style == "mob_guard":
            fx.dome(unit, color=FX_STEEL, dur=dur, shield=True)
        else:
            fx.aura(unit, color=color, kind="war", dur=dur)

    def pulse(t):
        if t < .85:
            _ring(ps, center, .35 + .4 * t, pal, count=26, speed=.8, life=.38, z=.05, tilt=.6, up=.28)
            if style == "mob_guard" and .2 < t < .85:
                glyph(ps, center + Z * (.32 + .38 * t), X, SHIELD, "steel", pitch=.05, life=.08)
            elif style == "mob_heal" and .2 < t < .85:
                glyph(ps, center + Z * (.32 + .38 * t), X, CROSS, "nature", pitch=.048, life=.07)
        if t > .3 and style == "mob_buff":
            ps.spawn(8, (center[0], center[1], .1), (0, 0, .9), life=.45, pal="rage",
                     smoke=None, temp=.8, cool=.8, size=1.15, spread=.3, jitter=.22, drag=2.2)

    samples(view, dur, pulse, rate=44)
    view.vfx.after(dur * .58, lambda: view.vfx.screen_fx(shake=1.2))
    return dur


def cast(view, event):
    style = event.get("visual") or "m_buff"
    if not style.startswith("mob_") and hasattr(view, "float_text"):
        sk = getattr(event.get("unit"), "skill_defs", {}).get(event.get("skill"))
        name = sk.get("name") if isinstance(sk, dict) else None
        if name:
            try:
                view.float_text(event["unit"], name + (" ·авто" if event.get("auto") else ""),
                                (255, 235, 170), 14, ttl=1.0, dy=10, kind="skill")
            except Exception:
                pass
    if style.startswith("mob_"):
        if style in ("mob_bolt", "mob_volley"):
            return _mob_bolt(view, event, style)
        if style == "mob_zone":
            return _mob_zone(view, event)
        return _mob_buff(view, event, style)
    fn = CASTS.get(style)
    if fn is None:
        fn = CASTS["m_buff"]
    global LAST_ERROR
    try:
        LAST_ERROR = None
        return fn(view, event)
    except Exception as ex:
        # Эффект никогда не должен ломать ход боя.
        LAST_ERROR = f"{style}: {type(ex).__name__}: {ex}"
        return STYLE_INFO.get(style, (0.2, ""))[0]


def _enemy_attack(view, event, wait):
    ps = pixels(view)
    src, dst = event["src"], event["dst"]
    kind = event.get("kind", "melee")
    tag = event.get("tag")
    pal = "steel"
    if tag == "fire":
        pal = "fire"
    elif tag == "ice":
        pal = "ice"
    elif tag == "poison":
        pal = "poison"
    elif kind == "ranged":
        pal = "rage"
    start = point(view, src, .5)
    end = point(view, dst, .5)
    axis = _axis(start, end)
    side = _side(axis)
    dur = max(.10, min(.42, wait or .18))
    fx = _fx(view)
    if fx is not None:
        color = FX_COLORS.get(pal, FX_RAGE)
        if kind == "melee":
            fx.slash(src, dst, color=color, heavy=False, dur=dur)
        else:
            fx.bolt(src, dst, color=color, dur=dur)
    if kind == "melee":
        def cut(t):
            _arc_paint(ps, end, axis, side, .58 * (.7 + .3 * t), "rage", t, lift=.52, sweep=2.1, width=1.4)
        samples(view, dur, cut, rate=46)
        view.vfx.after(dur, lambda: (debris(ps, end, (axis[0] * 1.4, axis[1] * 1.4, .42), "rage", 18, spread=.8, life=.34),
                                     _ring(ps, end - Z * .5, .22, "rage", count=18, speed=1.8, life=.24),
                                     view.vfx.screen_fx(shake=2.2)))
        return

    def fly(t):
        k = min(1.0, t / .86)
        p = start + (end - start) * k + Z * (.08 * math.sin(math.pi * k))
        q = start + (end - start) * max(0.0, k - .14)
        stroke(ps, q, p, pal, life=.08, size=1.25, pitch=.03)
        ps.spawn(2, p, (0, 0, 0), life=.12, pal=pal, smoke=None, size=1.05, spread=.05, jitter=.02, cool=1.2)

    samples(view, dur, fly, rate=52)
    view.vfx.after(dur * .86, lambda: (debris(ps, end, (axis[0] * 1.1, axis[1] * 1.1, .42), pal, 16, spread=.72, life=.32),
                                        _ring(ps, end - Z * .5, .22, pal, count=18, speed=1.7, life=.24),
                                        view.vfx.screen_fx(shake=1.8)))


def _zone_hit(view, event):
    ps = pixels(view)
    unit = event.get("unit")
    if unit is None or not hasattr(unit, "cell"):
        return
    end = point(view, unit, .5)
    ground = _ground(view, unit=unit)
    tag = event.get("tag")
    pal = {"fire": "fire", "ice": "ice", "poison": "poison", "storm": "storm"}.get(tag, "rage")
    heavy = (event.get("amount") or 0) >= 8 or bool(event.get("absorbed"))
    debris(ps, end, (0, 0, .5), pal, 22 if heavy else 13, spread=.85, life=.34)
    _ring(ps, ground, .46 if heavy else .28, pal, count=24 if heavy else 16, speed=1.9, life=.28, z=.03, tilt=.56)
    fx = _fx(view)
    if fx is not None:
        fx.impact(unit, color=FX_COLORS.get(pal, FX_RAGE), heavy=heavy, dur=.28)
    if heavy:
        view.vfx.screen_fx(shake=3.2, hitstop=.02)


def record(view, battle, events, wait):
    """Догнать визуалом вражеские атаки и урон без vfx-имени."""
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
