"""Пиксельные траектории лесной колоды. Координаты в клетках поля."""

import numpy as np
from .grove_spells import pixels, stroke, samples, debris, cell_point, glyph, LEAF, GRIP
from math import sin, cos, pi

WING = ("...+#", "..##+", "+#++.", ".##..", "..+..")
PAW = (".+.+.", "+...+", "..#..", ".###.", "+oo#+")
PETAL = ("..#..", ".+#+.", "+###+", ".+o+.", "..+..")
STAR = ("...#...", "...+...", "..+#+..", "#+###+#", "..+#+..", "...+...", "...#...")
NOTE = ("..###", "..#.+", "..#..", ".##..", "##+..")
FEATHER = ("...##", "..+#+", ".+#+.", ".#+..", "+....")
Z = np.array((0.0, 0.0, 1.0))
X = np.array((1.0, 0.0, 0.0))
Y = np.array((0.0, 1.0, 0.0))
TAU = 2 * pi


def cue(view, event):
    ps = pixels(view)
    k = event["spell"].removeprefix("f_")
    a = cell_point(event["cell"], 0.12)
    b = cell_point(event.get("dest", event["cell"]), 0.12)
    duration = 1.15 if k in ("queen", "twins", "time", "heart", "migration") else 0.68

    def paint(t):
        pulse = sin(pi * t)
        phase = TAU * t
        p = a * (1 - t) + b * t
        m = b + Z * 0.7

        def path(points, color="light", size=1.1):
            for x, y in zip(points, points[1:]):
                stroke(ps, x, y, color, pitch=0.055, size=size, life=0.071)

        def ring(o, r, color, angle=0, vertical=0):
            path(
                [
                    o + r * (X * cos(q) + (Y * cos(vertical) + Z * sin(vertical)) * sin(q))
                    for q in np.linspace(angle, angle + TAU, 19)
                ],
                color,
            )

        def icon(o, shape, color, size=0.06, axis=X):
            glyph(ps, o, axis, shape, color, pitch=size, life=0.074)

        if k == "wings":
            for s in (-1, 1):
                axis = X * s * cos(phase * 3) + Y * sin(phase * 3)
                for i in (0, 1):
                    icon(
                        m + axis * (0.37 - 0.1 * i) + Z * (0.35 - 0.52 * i),
                        WING,
                        "spirit" if i else "light",
                        0.14 - i * 0.04,
                        axis,
                    )
        elif k == "snare":
            ring(b + Z * t * 0.4, 1.05 - 0.89 * t, "brass")
            path([a, b + X * (1.05 - 0.89 * t) + Z * t * 0.4], "steel")
        elif k == "chase":
            for i in range(3):
                icon(p - X * 0.22 * i + Y * (0.12 * (-1) ** i) + Z * 0.1, PAW, "ice", 0.07)
            if t > 0.6:
                for i in (-1, 0, 1):
                    path([m + X * (i * 0.21 - 0.45) + Z * 0.65, m + X * (i * 0.21 + 0.45) - Z * 0.5], "soul")
        elif k == "prune":
            path(
                [p + X * cos(q) * 0.94 + Z * (0.58 + 0.6 * sin(q)) for q in np.linspace(phase - 1.6, phase, 10)],
                "steel",
                1.9,
            )
            icon(p + Z * pulse + Y * t, LEAF, "nature")
        elif k == "magpie":
            o = m + X * cos(phase) * 1.3 + Z * (1 - t)
            for s in (-1, 1):
                icon(o + X * s * 0.17 + Z * 0.15 * sin(phase * 4), FEATHER, "soul", 0.085, X * s)
            ring(o - Z * 0.27, 0.14, "brass", vertical=pi / 2)
        elif k == "shuttle":
            for s in (-1, 1):
                path(
                    [m + X * (q * 2 - 1) + Z * (s * 0.28 * sin(q * 13 + phase)) for q in np.linspace(0, 1, 16)],
                    "brass" if s == 1 else "spirit",
                )
            icon(m + X * cos(phase), GRIP, "light")
        elif k == "seed":
            o = p + Z * (1.4 * pulse)
            icon(o, LEAF, "nature", 0.095)
            ring(o, 0.24, "light", vertical=phase)
        elif k == "twinflower":
            for s in (-1, 1):
                o = b + X * s * 0.42 + Z * (0.3 + t)
                path([b, o], "nature")
                for i in range(5):
                    q = i * TAU / 5 + s * phase
                    icon(o + (X * cos(q) + Z * sin(q)) * 0.26 * pulse, PETAL, "ice" if s == 1 else "spirit")
        elif k == "graft":
            for s in (-1, 1):
                path([b + Z * (1.4 * q) + X * (s * 0.28 * cos(q * 9)) for q in np.linspace(0, t, 11)], "nature")
                icon(b + Z * (1.4 * t) + X * (s * 0.28 * cos(t * 9)), LEAF, "petal")
        elif k == "heart":
            for i in range(8):
                d = X * cos(i * pi / 4) + Y * sin(i * pi / 4)
                path([b, b + d * 0.35 + Z * 0.18, b + d * 0.76, b + d * (0.85 + t * 1.6)], "nature")
                path([b, b + Z * 0.85, b + Z * 1.35 + d * 0.5, b + Z * 1.7 + d * 1.2], "brass")
                icon(b + Z * 1.7 + d * 1.2, LEAF, "nature", 0.12)
            icon(m + Z * 0.4, STAR, "light", 0.11 * pulse + 0.04)
        elif k == "leaf":
            for i in range(5):
                q = phase + i * 0.87
                icon(
                    p + X * sin(q) * 0.36 + Y * cos(q) * 0.35 + Z * (0.4 + pulse * 0.57 + i * 0.1),
                    LEAF,
                    "fire" if i % 2 else "brass",
                    0.08,
                    X * cos(q) + Y * sin(q),
                )
        elif k == "unravel":
            path(
                [
                    m + X * (q * 2 - 1) + Z * sin(9 * q + phase) * (0.6 * (1 - t)) + Y * cos(9 * q + phase) * 0.3
                    for q in np.linspace(0, 1, 26)
                ],
                "gravity",
            )
        elif k == "reverse":
            path(
                [m + X * sin(q) + Z * 0.43 * sin(2 * q) for q in np.linspace(-phase - 3, -phase, 24)], "blood", 1.6
            )
            icon(m - X * sin(phase) - Z * 0.43 * sin(2 * phase), STAR, "light")
        elif k == "song":
            for i in range(5):
                x = (i - 2) * 0.24
                path([b + X * x, b + X * (x + sin(phase * 4) * 0.06) + Z * (1 + 0.18 * i)], "sound")
                icon(m + X * x + Z * (t + i * 0.14), NOTE, "soul")
        elif k == "twins":
            d = X * cos(phase) + Z * sin(phase) * 0.53
            path([m + d * (i * 0.38) + Z * (0.15 * (-1) ** i) for i in range(-4, 5)], "spirit")
            for s in (-1, 1):
                icon(m + d * s * 1.6, STAR, "light" if s == 1 else "ice", 0.14)
        elif k == "grip":
            icon(m, GRIP, "brass", 0.13)
            for s in (-1, 1):
                icon(m + X * s * t * 0.46 + Z * t * 0.42, LEAF, "nature", 0.09, X * s)
        elif k == "salvage":
            for i in range(-2, 3):
                o = m + X * i * (0.18 + t * 0.34) + Z * 0.2 * sin(i * phase)
                path([o - Z * 0.18, o + Z * 0.18], "steel", 2.4)
                icon(o, STAR, "brass", 0.035)
        elif k == "hopper":
            o = p + Z * (1.45 * abs(sin(phase))) + X * (t - 0.5)
            for s in (-1, 1):
                path([o, o + X * s * 0.32 + Z * 0.17, o + X * s * 0.56 - Z * 0.23], "nature")
            icon(o, LEAF, "light")
        elif k == "trail":
            for i in range(5):
                icon(
                    p + X * (i * 0.42 - 0.84) + Y * (0.15 * (-1) ** i), PAW, "ice", 0.056 + 0.025 * sin(phase + i)
                )
        elif k == "surround":
            for i in range(6):
                d = X * cos(i * pi / 3) + Y * sin(i * pi / 3)
                o = b + d * (1.65 - 1.55 * t)
                path([o + d * 0.4, o, o + Z * 0.55], "nature")
                icon(o + Z * 0.52, PAW, "spirit")
        elif k == "migration":
            for i in range(7):
                d = X * cos(i * TAU / 7) + Y * sin(i * TAU / 7)
                icon(b + d * 0.6 * pulse + Z * 0.3, PETAL, "petal", 0.13, d)
            icon(b + Z * 2 * t, PAW, "soul", 0.16)
        elif k == "palm":
            for i in range(9):
                q = phase + i * TAU / 9
                icon(m + (X * cos(q) + Y * sin(q)) * (1.2 - t) + Z * 0.45 * sin(2 * q), STAR, "light", 0.043)
        elif k == "exchange":
            for s in (-1, 1):
                o = m + s * (X * cos(phase) * 1.4 + Z * sin(phase) * 0.51)
                icon(o, STAR, "fire" if s == 1 else "ice", 0.086)
        elif k == "time":
            ring(b, 2 * pulse, "time")
            for s in (-1, 1):
                path(
                    [m + X * 0.54 + Z * s * 0.74, m, m - X * 0.54 + Z * s * 0.74, m + X * 0.54 + Z * s * 0.74],
                    "brass",
                )
            path([m, m + X * cos(-phase * 2) * 0.41 + Z * sin(-phase * 2) * 0.41], "light")
        elif k == "queen":
            ring(b, 2.7 * pulse, "spirit")
            path(
                [m + X * (i * 0.26) + Z * (0.56 + 0.54 * (i % 2) + 0.32 * pulse) for i in range(-5, 6)],
                "brass",
                2.4,
            )
            for i in range(6):
                q = phase + i * pi / 3
                icon(m + X * cos(q) * 1.75 + Y * sin(q) * 1.75 + Z * (0.7 + 0.3 * sin(3 * q)), STAR, "light", 0.09)
        elif k == "sprouting":
            for s in (-1, 1):
                icon(m + X * s * t * 0.26 + Z * t * 0.37, LEAF, "nature", 0.09, X * s)
        elif k == "moon_echo":
            for i in (0, 1):
                ring(m, 0.22 + 0.38 * t + i * 0.17, "gravity", vertical=pi / 2)
        elif k == "nesting":
            for i in range(3):
                ring(m + Z * (i * 0.08), 0.5 - i * 0.055, "brass")
            icon(m + Z * (0.16 + pulse * 0.41), PETAL, "light")
        elif k == "heirloom":
            for s in (-1, 1):
                path([b, m, m + X * 0.46 * s + Z * t * 0.75], "blood", 1.8)
        elif k == "homing":
            path([m + X * 0.6 * cos(q) + Z * 0.56 * sin(q) for q in np.linspace(-phase, -phase + 2, 11)], "soul")
        elif k == "star_wax":
            path(
                [
                    m + X * (0.72 * cos(i * TAU * 0.4 + phase)) + Z * 0.72 * sin(i * TAU * 0.4 + phase)
                    for i in range(6)
                ],
                "ice",
            )
        elif k == "equinox":
            path([m - X * 0.7 + Z * (0.24 * sin(phase)), m + X * 0.7 - Z * (0.24 * sin(phase))], "light", 2.2)
            path([m - X * 0.52 - Z * (0.4 * cos(phase)), m + X * 0.52 + Z * (0.4 * cos(phase))], "gravity", 1.7)
            for s in (-1, 1):
                icon(m + X * s * (0.45 + 0.35 * t) + Z * (0.28 + 0.3 * pulse), STAR, "ice" if s < 0 else "fire", 0.09)

    samples(view, duration, paint, rate=24)
    view.vfx.after(duration * 0.78, lambda: debris(ps, b + Z * 0.5, (0, 0, 1.8), "light", 18))
