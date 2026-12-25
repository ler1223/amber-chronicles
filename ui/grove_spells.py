"""Пиксельные эффекты Рощи в координатах поля. Урон и перемещения задаёт бой."""

import math

import numpy as np

from ui.pixsim import BOUNCE, DIE, STICK, Particles


HOOK = (
    "....++#.", "...##o#+", "....o.o#", "######o#", "+##o.###",
)
RIVET = (
    "##...", "#####", "#####", "##...",
)
LEAF = (
    "...++.", "..+##+", ".+oo#.", "+##+..", "o+....",
)
BUR = (
    "..#..", ".###.", "#####", ".###.", "..#..",
)
SHIM = (
    "....#", "..###", "#####", "#####",
)
GRIP = (
    "#######", "..###..", "..#.#..", "..###..", "..#.#..", "..###..",
)
CHAIN_LINK = (
    ".++#.", "o...+", ".oo+.",
)
AUTUMN_LEAF = (
    ".........+...",
    "......+++#+..",
    "....++oo#+o..",
    "...++oo#ooo..",
    "..++oo#oo+...",
    "..+o##oo+....",
    "...#oo++.....",
    "..#++........",
    ".o...........",
)
MAPLE_LEAF = (
    "......+......",
    ".....+#+.....",
    "..+..###..+..",
    ".+######ooo+.",
    "...+##oooo...",
    ".+###o#oooo+.",
    "..+###oo++...",
    ".....#o......",
    "....o........",
)


def pixels(view):
    if view.elf_particles is None:
        view.elf_particles = Particles(seed=43)
    return view.elf_particles


def point(view, unit, height=0.0):
    return np.array((*view.ground_pos(unit), height))


def cell_point(cell, height=0.0):
    return np.array((cell[0]+.5, cell[1]+.5, height))


def direction(start, end):
    v = np.subtract(end, start)
    v[2] = 0
    return v / (np.linalg.norm(v) or 1)


def stroke(ps, a, b, palette, *, life=.075, size=1, pitch=.039, temp=.73):
    coords = np.linspace(a, b, max(2, round(np.linalg.norm(np.subtract(b, a))/pitch)))
    ps.spawn(len(coords), tuple(coords.T), life=life, life_var=0, size=size, pal=palette,
             smoke=None, temp=temp, cool=.35, land=STICK)


def glyph(ps, center, axis, shape, palette, *, pitch=.047, life=.047):
    axis = np.asarray(axis)
    rows = len(shape)
    cols = len(shape[0])
    texels = [(i, j, texel) for i, row in enumerate(shape) for j, texel in enumerate(row) if texel != "."]
    coords = np.array([center + axis*((j-(cols-1)/2)*pitch) + (0, 0, ((rows-1)/2-i)*pitch)
                       for i,j,_ in texels])
    shade = [{"#": .91, "+": .69, "o": .43}[value] for _,_,value in texels]
    ps.spawn(len(coords), tuple(coords.T), life=life, life_var=0, temp=shade, cool=.42,
             size=1.28, pal=palette, smoke=None, land=STICK)


def leaf_sprite(ps, center, heading, roll, shape, palette, scale, *, life=.035, velocity=(0, 0, 0), grav=0):
    """Лист с прожилкой и поворотом плоскости в воздухе."""
    angle = math.atan2(heading[1]*.53, heading[0]) + roll*.52
    along = np.array((math.cos(angle), 0, math.sin(angle)))
    across = np.array((-math.sin(angle), 0, math.cos(angle)))*(.75+.25*math.cos(roll))
    step = .053*scale
    half_row, half_col = (len(shape)-1)*.5, (len(shape[0])-1)*.5
    shades = {"#": .78, "+": .61, "o": .42}
    coords = []
    levels = []
    for i, row in enumerate(shape):
        for j, texel in enumerate(row):
            if texel != ".":
                coords.append(center + along*((j-half_col)*step) + across*((half_row-i)*step))
                levels.append(shades[texel])
    ps.spawn(len(coords), tuple(np.asarray(coords).T), velocity, life=life, life_var=0, temp=levels,
             cool=.29, size=max(1.0, 1.53*scale), pal=palette, smoke=None, land=STICK, grav=grav)


def samples(view, duration, paint, rate=60):
    steps = max(3, round(duration*rate))
    for i in range(steps+1):
        t = i/steps
        view.vfx.after(duration*t, lambda phase=t: paint(phase))


def debris(ps, pos, vel, palette, count, *, spread=.65, life=.41, size=1.25):
    ps.spawn(count, pos, vel, pal=palette, smoke=None, life=life, land=BOUNCE, bounce=.24,
             grav=8.5, drag=1.8, size=size, spread=spread, jitter=.035, temp=.9, cool=1.15,
             streak=.019)


def earth(ps, pos, count=24):
    debris(ps, pos, (0, 0, .94), "stone", count//2, spread=.56, size=.97)
    ps.spawn(count, pos, (0, 0, .27), life=.49, pal="dust", smoke=None, temp=.65, cool=.55,
             size=1.17, grow=1.7, spread=.51, jitter=.077, drag=3.0, land=BOUNCE, bounce=.1)


def loose_threads(ps, origin, axis, palette):
    side = np.array((-axis[1], axis[0], 0))
    for n in range(5):
        a = origin + side*(n-2)*.057
        b = a + axis*.18 + (0, 0, .11 if n%2 else -.074)
        stroke(ps, a, b, palette, life=.09, pitch=.021)
    debris(ps, origin, (*((axis+side*.4)[:2]*1.7), .68), palette, 17)


def torn_seam(view, start, end, axis, duration):
    ps = pixels(view)
    side = np.array((-axis[1], axis[0], .16))

    def tear(t):
        front = start*(1-t) + end*t
        length = min(.91, np.linalg.norm(end-start)*t)
        opening = math.sin(math.pi*t)
        for sign in (-1, 1):
            points = [front-axis*(length*(1-u)) + side*(sign*opening*.24*math.sin(math.pi*u))
                      + (0, 0, sign*.25*opening*math.sin(math.pi*u) + .09*math.sin(3*math.pi*u))
                      for u in (0, .22, .45, .68, 1)]
            for a,b in zip(points, points[1:]):
                stroke(ps, a, b, "spirit" if sign == 1 else "soul", life=.1, pitch=.024, size=1.46, temp=.78)

    samples(view, duration, tear)
    view.vfx.after(duration, lambda: loose_threads(ps, end, axis, "spirit"))


def last_stitch(view, start, end, axis, duration, *, second):
    ps = pixels(view)

    def sew(t):
        front = start*(1-t) + end*t
        wave = math.sin(math.tau*t*(3 if second else 2))
        needle = front + (0, 0, .12*wave*math.sin(math.pi*t))
        stroke(ps, needle-axis*.38, needle+axis*.022, "steel", pitch=.02, size=1.55)
        phi = np.linspace(0, math.tau, 27)
        for i in range(2):
            eye = needle-axis*(.35+.19*i)
            center = eye + (0, 0, -.10)
            world = center[:, None] + axis[:, None]*(.145*np.cos(phi)) + np.array([[0], [0], [.17]])*np.sin(phi)
            ps.spawn(len(phi), tuple(world), life=.083, life_var=0, size=1.25, pal="light" if second else "brass",
                     smoke=None, temp=.68+.12*i, cool=.43)

    samples(view, duration, sew)
    view.vfx.after(duration, lambda: debris(ps, end, (*axis[:2], 1.25), "brass", 30, spread=1.02))


def trial_cut(view, start, end, axis, duration):
    ps = pixels(view)

    def cut(t):
        front = start*(1-t) + end*t
        for i in range(12):
            u = i/11
            width = .20*math.sin(math.pi*u)
            a = front+axis*(.45*math.sin(math.pi*u)) + (0, 0, (u-.5)*1.02)
            stroke(ps, a-axis*width, a, "steel", pitch=.026, temp=.56)
            stroke(ps, a-axis*width*.20, a, "brass", pitch=.018, size=1.41, temp=.82)
        if t < .55:
            debris(ps, front, (*(-axis[:2]*1.5), .7), "fire", 3, life=.22, spread=.45)

    samples(view, duration, cut)
    view.vfx.after(duration, lambda: debris(ps, end, (*axis[:2]*2.65, 1.5), "fire", 45, spread=1.2))


def foundry_hook(view, start, end, axis, duration, source, target):
    ps = pixels(view)

    def chain(a, b, tip=False):
        delta = np.subtract(b, a)
        length = np.linalg.norm(delta)
        links = max(1, round(length/.29))
        heading = direction(a, b)
        for i in range(links):
            t = (i+.5)/links
            pos = a + delta*t + (0, 0, -.18*math.sin(math.pi*t))
            if i%2:
                stroke(ps, pos-heading*.085, pos+heading*.085, "brass", life=.047, pitch=.023)
            else:
                glyph(ps, pos, heading, CHAIN_LINK, "steel", pitch=.046)
        if tip:
            glyph(ps, b, heading, HOOK, "steel", pitch=.084)

    samples(view, duration, lambda t: chain(start, start*(1-t)+end*t+(0, 0, .29*math.sin(math.pi*t)), True))

    def catch():
        debris(ps, end, (*axis[:2]*1.4, .94), "brass", 23, spread=.87)
        samples(view, .32, lambda _: chain(point(view, source, .49), point(view, target, .43)) if target.alive else None)

    view.vfx.after(duration, catch)


def burdock_burrs(view, start, end, axis, duration):
    ps = pixels(view)
    side = np.array((-axis[1], axis[0], 0))

    def volley(t):
        for i in (-1, 0, 1):
            front = start*(1-t)+end*t + side*i*.19*math.sin(math.pi*t) + (0, 0, .22*math.sin(math.pi*t))
            glyph(ps, front, axis, BUR, "nature", pitch=.032)

    samples(view, duration, volley)
    view.vfx.after(duration, lambda: debris(ps, end, (*axis[:2], .84), "nature", 20, spread=1.04))


def flying_rivet(view, start, end, axis, duration):
    ps = pixels(view)

    def tumble(t):
        p = start*(1-t)+end*t + (0, 0, .45*math.sin(math.pi*t))
        glyph(ps, p, axis*math.cos(3*math.pi*t), RIVET, "brass", pitch=.049)
        debris(ps, p, (*(-axis[:2]), .32), "fire", 2, life=.31)

    samples(view, duration, tumble)
    view.vfx.after(duration, lambda: debris(ps, end, (*(-axis[:2]*1.1), .98), "brass", 28, spread=1.0))


def falling_leaf(view, start, end, axis, duration, *, empowered=False):
    """Широкий осенний порыв с несколькими слоями листьев, затем осыпание."""
    ps = pixels(view)
    side = np.array((-axis[1], axis[0], 0))
    leaves = (
        (0.00, -.22, .22, 1.23, "brass", MAPLE_LEAF),
        (.10, .45, .46, .96, "fire", AUTUMN_LEAF),
        (.19, -.58, .36, 1.01, "brass", AUTUMN_LEAF),
        (.29, .20, .84, 1.13, "nature", MAPLE_LEAF),
        (.36, -.31, .75, .76, "fire", AUTUMN_LEAF),
        (.43, .73, .28, .81, "brass", MAPLE_LEAF),
        (.54, -.67, .24, .69, "nature", AUTUMN_LEAF),
        (.63, .34, .57, .81, "fire", MAPLE_LEAF),
        (.72, -.16, .37, .73, "brass", AUTUMN_LEAF),
    )
    if empowered:
        leaves += (
            (.25, -.91, .66, 1.16, "brass", MAPLE_LEAF),
            (.39, 1.04, .85, 1.0, "fire", AUTUMN_LEAF),
            (.50, .64, 1.15, .95, "brass", MAPLE_LEAF),
            (.56, -.47, .94, .94, "nature", MAPLE_LEAF),
            (.70, .83, .67, .81, "fire", AUTUMN_LEAF),
        )

    def gust(t):
        for i, (delay, lane, lift, scale, palette, shape) in enumerate(leaves):
            phase = t-delay*.53
            if phase < 0:
                continue
            front = min(1.0, phase*(1.0+.27*(i%3)))
            swell = math.sin(math.pi*front)
            flow = math.sin(phase*math.tau*1.65+i*.86)
            pos = start*(1-front)+end*front + side*(lane*(.30+swell)+.19*flow)
            pos += (0, 0, lift*swell+.14*flow)
            yaw = .38*flow + (-.82 if i%2 else .46)
            heading = axis*math.cos(yaw)+side*math.sin(yaw)
            roll = .68*math.sin(phase*math.tau*1.7+i*.79)
            leaf_sprite(ps, pos, heading, roll, shape, palette, scale)
        head = start*(1-t)+end*t
        ps.spawn(12, head+(0, 0, .11), (*axis[:2]*1.8, .25), life=.27,
                 pal="dust", smoke=None, alpha=.49, size=1.1, grow=.6, temp=.59,
                 spread=.95, jitter=.29, drag=2.9, grav=1.3, streak=.041)

    samples(view, duration, gust, rate=43)

    def collapse():
        earth(ps, end-(0, 0, .44), 43 if empowered else 27)
        for i, (_, lane, lift, scale, palette, shape) in enumerate(leaves):
            pos = end + side*lane*.94 + (0, 0, lift*.52)
            speed = (*((axis*(.35+i*.10)+side*(lane*1.38))[:2]), .45+lift)
            leaf_sprite(ps, pos, axis, lane*1.33, shape, palette, scale*.77,
                        life=.38+i*.018, velocity=speed, grav=6.9)
        debris(ps, end, (*axis[:2]*1.75, .65), "brass", 35, spread=1.38, size=1.05)

    view.vfx.after(duration, collapse)


def ariadne_thread(view, start, end, axis, duration):
    ps = pixels(view)
    side = np.array((-axis[1], axis[0], 0))

    def unravel(t):
        ts = np.linspace(0, t, max(2, round(12*t)))
        points = [start*(1-u)+end*u + side*.14*math.sin(math.tau*3*u)*(1-t*.87)
                  + (0, 0, .13*math.sin(math.pi*u)) for u in ts]
        for a,b in zip(points, points[1:]):
            stroke(ps, a, b, "brass", life=.04, pitch=.029)
        glyph(ps, points[-1], axis, CHAIN_LINK, "light", pitch=.031)

    samples(view, duration, unravel)
    view.vfx.after(duration, lambda: loose_threads(ps, end, axis, "brass"))


def star_ash(view, start, end, axis, duration):
    ps = pixels(view)

    def crumble(t):
        center = start*(1-t)+end*t+(0, 0, .70*math.sin(math.pi*t))
        p = [(center[0]+x, center[1], center[2]+z) for x,z in
             ((0,.30),(.05,.07),(.17,0),(.05,-.05),(0,-.19),(-.05,-.05),(-.17,0),(-.05,.07))]
        for i in range(len(p)):
            stroke(ps, p[i], p[(i+1)%len(p)], "spirit", pitch=.022, size=1.36, temp=.86)
        ps.spawn(15, center, (*(-axis[:2]*1.35), -.46), life=.56, pal="dust", smoke=None, temp=.63,
                 grav=2.15, drag=2.6, size=1.54, grow=.88, spread=.61, jitter=.059, land=DIE)

    samples(view, duration, crumble)
    def fracture():
        debris(ps, end, (*(-axis[:2]*.38), .96), "scorch", 52, spread=1.34)
        ps.spawn(38, end, (*axis[:2], .56), life=.6, pal="dust", smoke=None, alpha=.68,
                 temp=.65, size=1.6, grow=1.7, spread=1.27, drag=3.0, grav=1.5, land=DIE)

    view.vfx.after(duration, fracture)


ATTACKS = {
    "seam": (.23, torn_seam),
    "stitch": (.24, last_stitch),
    "trial": (.22, trial_cut),
    "hook": (.28, foundry_hook),
    "burdock": (.15, burdock_burrs),
    "rivet": (.19, flying_rivet),
    "fallen_leaf": (.34, falling_leaf),
    "ariadne": (.24, ariadne_thread),
    "star_ash": (.28, star_ash),
}


def attack(view, event):
    style = event["visual"]
    source, target = event["origin"], event["dst"]
    start = point(view, source, .19 if style == "burdock" else .49)
    end = point(view, target, .49)
    axis = direction(start, end)
    duration, paint = ATTACKS[style]
    duration = event.get("hit") or duration
    if style == "hook":
        paint(view, start, end, axis, duration, source, target)
    elif style == "stitch":
        paint(view, start, end, axis, duration, second=source is not event["src"])
    elif style == "fallen_leaf":
        paint(view, start, end, axis, duration, empowered=event.get("empowered", False))
    else:
        paint(view, start, end, axis, duration)
    return duration


def transplant(view, origin, dest):
    ps = pixels(view)
    earth(ps, origin)
    axis = direction(origin, dest)

    def roots(t):
        phase = t*t*(3-2*t)
        middle = origin*(1-phase)+dest*phase + (0, 0, .61*math.sin(math.pi*t))
        for i in (-1, 0, 1):
            root = middle + axis*(i*.09)
            stroke(ps, root, root + (-.11*i, .06*i, -.16), "nature", life=.085)
        debris(ps, middle, (*(-axis[:2]*.55), -.22), "dust", 3, spread=.3, life=.32)

    samples(view, .24, roots)
    view.vfx.after(.24, lambda: earth(ps, dest, 29))


def gardener_path(view, start, end):
    ps = pixels(view)
    axis = direction(start, end)

    def furrow(t):
        pos = start*(1-t)+end*t
        stroke(ps, pos-axis*.12, pos+(0, 0, .11), "nature", life=.15, pitch=.028)
        if int(t*60)%3 == 0:
            earth(ps, pos, 6)

    samples(view, .23, furrow)


def early_harvest(view, center):
    ps = pixels(view)
    def cut(t):
        theta = math.pi*(.05 + .9*t)
        axis = np.array((math.cos(theta), math.sin(theta), 0))
        stroke(ps, center+axis*.15+(0, 0, .55), center+axis*.51+(0, 0, .36), "steel", pitch=.022)
    samples(view, .16, cut)
    view.vfx.after(.16, lambda: debris(ps, center+(0, 0, .36), (.5, .2, 1.65), "petal", 31))


def quiet_veil(view, center):
    ps = pixels(view)

    def drape(t):
        theta = math.tau*np.arange(23)/23 + .95*t
        radius = .32+.17*math.sin(math.pi*t)
        height = .93*(1-t) + .13*np.sin(3*theta)
        ps.spawn(len(theta), (center[0]+radius*np.cos(theta), center[1]+radius*np.sin(theta), height),
                 life=.22, pal="fog", smoke=None, alpha=.72, size=1.72, temp=.76,
                 drag=3.0, land=STICK, vel=(.16, -.08, -.22), jitter=.033)

    samples(view, .34, drape, rate=32)


def wrist_knot(view, center):
    ps = pixels(view)

    def cinch(t):
        r = .31*(1-t)+.058
        phi = np.linspace(0, math.tau, 38)
        coords = (center[0]+r*np.sin(phi), center[1]+.40*r*np.sin(2*phi),
                  .58+r*np.cos(2*phi+t*2))
        ps.spawn(len(phi), coords, life=.055, life_var=0, size=1.12, pal="soul",
                 smoke=None, temp=.88, cool=.7)
    samples(view, .29, cinch)


def sorting_parts(view, center):
    ps = pixels(view)
    axes = (np.array((-.38, .15, 0)), np.array((.03, .14, 0)), np.array((.42, .16, 0)))

    def sort(t):
        for i, offset in enumerate(axes):
            phase = min(1.0, max(0.0, t*1.5-i*.25))
            p = center + offset*(1-phase) + (0, 0, .29+.77*phase-.32*phase*phase)
            glyph(ps, p, (np.cos(phase*math.pi), np.sin(phase*math.pi), 0), (RIVET, SHIM, CHAIN_LINK)[i],
                  "steel" if i%2 else "brass", pitch=.039)
    samples(view, .32, sort)


def hook_pattern(view, center):
    ps = pixels(view)
    axes = [np.array((math.cos(a), math.sin(a), 0)) for a in (0, math.tau/3, math.tau*2/3)]
    def trace(t):
        for i, axis in enumerate(axes):
            pos = center + axis*(.12+.55*t) + (0, 0, .35+.24*math.sin(math.pi*t))
            glyph(ps, pos, axis, (HOOK, CHAIN_LINK, GRIP)[i], "brass", pitch=.048)
            if t > .65:
                debris(ps, pos, (*axis[:2], .56), "fire", 2, life=.23)
    samples(view, .31, trace)


def spare_grip(view, center):
    ps = pixels(view)
    def turn(t):
        axis = np.array((math.cos(t*math.pi), math.sin(t*math.pi), 0))
        pos = center + (0, 0, .35+.39*math.sin(math.pi*t))
        glyph(ps, pos, axis, GRIP, "brass", pitch=.059, life=.058)
        if t < .55:
            debris(ps, pos, (.25, -.1, .6), "stone", 2, spread=.42)
    samples(view, .3, turn)


def burdock_plant(view, center):
    ps = pixels(view)
    axis = np.array((.6, .8, 0))
    samples(view, .17, lambda t: glyph(ps, center+(0, 0, .53*(1-t*t)), axis, BUR, "nature", pitch=.041))
    view.vfx.after(.17, lambda: earth(ps, center, 18))


def windseed_plant(view, center):
    ps = pixels(view)
    axis = np.array((.82, -.57, 0))
    def flutter(t):
        for i in (-1, 0, 1):
            seed = center + axis*((i*.24-.19)*math.sin(math.pi*t)) + (0, 0, (.84+i*.12)*(1-t))
            glyph(ps, seed, axis*(-1 if i < 0 else 1), LEAF, "petal", pitch=.028)
    samples(view, .37, flutter)


def vineforge_plant(view, center):
    ps = pixels(view)
    def coil(t):
        theta = math.tau*t
        a = center + (.30*math.cos(theta), .30*math.sin(theta), .045)
        b = center + (.21*math.cos(theta-.45), .21*math.sin(theta-.45), .24*t+.06)
        stroke(ps, a, b, "nature", life=.14, pitch=.025)
        if t > .48:
            debris(ps, b, (0, 0, .76), "brass", 3, life=.33, spread=.42)
    samples(view, .28, coil)


def windseed_mature(view, center):
    ps = pixels(view)
    ps.spawn(37, center+(0, 0, .34), (.81, -.35, 1.38), life=.65, pal="soul", smoke=None,
             drag=1.55, grav=2.1, size=1.13, spread=.9, streak=.017, land=DIE)


def burdock_mature(view, center):
    ps = pixels(view)
    earth(ps, center, 16)
    debris(ps, center+(0, 0, .18), (0, 0, 2.45), "nature", 25, spread=.99)


def vineforge_mature(view, center):
    ps = pixels(view)
    def release(t):
        p = center + (0, 0, .24+math.sin(t*math.pi/2)*.48)
        glyph(ps, p, (math.cos(t*math.tau), math.sin(t*math.tau), 0), SHIM, "steel")
        debris(ps, p, (0, 0, .42), "fire", 3, life=.24)
    samples(view, .25, release)


def astral_step(view, start, end):
    ps = pixels(view)
    if np.linalg.norm(end-start) < .05:
        ps.spawn(19, start+(0, 0, .45), (0, 0, .9), life=.32, pal="spirit",
                 smoke=None, spread=.67, streak=.035)
        return
    axis = direction(start, end)

    def sweep(t):
        middle = start*(1-t)+end*t
        for i in (-1, 0, 1):
            height = .13 + (i+1)*.19 + .56*math.sin(math.pi*t)
            stroke(ps, middle-axis*.19+(0, 0, height), middle+(0, 0, height*.85),
                   "time" if i else "spirit", life=.1, pitch=.024)

    samples(view, .24, sweep)
    view.vfx.after(.24, lambda: debris(ps, end+(0, 0, .16), (.25, -.1, .95), "soul", 22))


def full_moon(view, center):
    ps = pixels(view)

    def rise(t):
        radius = .14+.14*t
        phi = np.linspace(0, math.tau, 38)
        x = center[0]+radius*np.cos(phi)
        z = .57+.43*t+radius*np.sin(phi)
        y = np.full(len(phi), center[1]-.17)
        ps.spawn(len(phi), (x, y, z), life=.053, life_var=0, size=1.75, pal="light", smoke=None)
        if t > .47:
            interior = phi[::4]
            ps.spawn(len(interior), (center[0]+radius*.48*np.cos(interior), y[:len(interior)],
                                     .57+.43*t+radius*.48*np.sin(interior)), life=.082, size=1.35,
                     pal="spirit", smoke=None)

    samples(view, .32, rise)


def shield_echo(view, center):
    ps = pixels(view)
    outline = ((-.23,.88), (.23,.88), (.20,.52), (0,.29), (-.20,.52), (-.23,.88))

    def plate(offset, scale, palette):
        points = [center+(x*scale, offset, z*scale) for x,z in outline]
        for a,b in zip(points, points[1:]):
            stroke(ps, a, b, palette, life=.17 if scale == 1 else .13, pitch=.027)

    plate(.18, 1, "steel")
    view.vfx.after(.075, lambda: plate(.26, 1.16, "spirit"))
    view.vfx.after(.15, lambda: plate(.34, 1.33, "time"))


def grove_heart(view, center):
    ps = pixels(view)
    heart = ("##.##", "#####", ".###.", "..#..")

    def beat(t):
        pulse = max(0, math.sin(math.pi*min(t*1.6, 1))) + .6*math.sin(math.pi*max(0,t*2-1))
        p = center+(0, 0, .57)
        glyph(ps, p, (1, 0, 0), heart, "nature", pitch=.058+.026*pulse)
        if .25 < t < .58 or t > .79:
            debris(ps, p, (0, 0, .62), "petal", 2, life=.33, spread=.85)

    samples(view, .34, beat)


SUPPORT_CASTS = {"full_moon": (.32, full_moon), "shield_echo": (.17, shield_echo),
                 "grove_heart": (.34, grove_heart)}


def cast(view, event):
    style = event["visual"]
    unit = event["unit"]
    if style.startswith("m_") or style.startswith("mob_"):
        from ui import grove_merc_spells
        return grove_merc_spells.cast(view, event)
    if style.startswith("e_"):
        from ui import grove_legacy_spells
        return grove_legacy_spells.cast(view, event)
    if style == "astral_step":
        astral_step(view, point(view, unit), cell_point(event["center"]))
        return .24
    if style in SUPPORT_CASTS:
        duration, draw = SUPPORT_CASTS[style]
        draw(view, point(view, unit))
        return duration
    return attack(view, dict(event, origin=unit, src=unit, dst=event["target"]))


CUES = {
    "g_transplant": transplant, "g_path": gardener_path, "g_harvest": early_harvest,
    "g_veil": quiet_veil, "g_knot": wrist_knot, "g_sort": sorting_parts, "g_hook": hook_pattern,
    "g_grip": spare_grip, "g_burdock": burdock_plant, "g_windseed": windseed_plant,
    "g_vineforge": vineforge_plant, "burdock_mature": burdock_mature,
    "windseed_mature": windseed_mature, "vineforge_mature": vineforge_mature,
}


def cue(view, event):
    if event["spell"] not in CUES:
        from . import forest_spells
        return forest_spells.cue(view,event)
    origin = cell_point(event["cell"]) if "cell" in event else point(view, event["unit"])
    points = [origin]
    if "dest" in event:
        points.append(cell_point(event["dest"]))
    if event["spell"] == "g_transplant" and event.get("unit") is not None:
        view.anim(event["unit"]).leap = {
            "a": points[0][:2], "b": points[1][:2], "t": 0.0, "dur": .24, "h": .61,
        }
    CUES[event["spell"]](view, *points)
