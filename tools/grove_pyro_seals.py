"""Векторные оттиски для печатей Рощи. Запуск из корня через python -m tools.grove_pyro_seals."""
from math import cos, sin, tau

import pygame as pg

from deck.seal_art import path
from grove.pyro_seals import MARKS


# Цвет сургуча задаёт школу. Руна в центре показывает эффект.
WAX = ((95, 74, 164), (44, 104, 150), (203, 121, 34),
       (35, 136, 117), (193, 51, 35), (151, 51, 97))
GLYPHS = {
    "power": [[(-14, 17), (1, -3), (4, -15), (16, -18), (14, -6), (-14, 17)], [(-13, -2), (4, 14)]],
    "burn": [[(1, -20), (-2, -5), (-11, -10), (-15, 5), (-10, 15), (0, 19), (11, 14),
              (15, 1), (10, -5), (7, 3), (1, -20)], [(-5, 14), (0, 5), (4, 14)]],
    "guard": [[(0, -17), (16, -12), (13, 7), (0, 19), (-13, 7), (-16, -12), (0, -17), (0, 9)]],
    "fort": [[(-16, 15), (-16, -15), (-6, -15), (-6, -6), (6, -6), (6, -15), (16, -15),
              (16, 15), (-16, 15)], [(0, 14), (0, 5)]],
    "thorns": [[(-17, 15), (-17, -8), (-7, 1), (0, -18), (7, 1), (17, -8), (17, 15), (-17, 15)]],
    "vuln": [[(-13, 15), (-17, -12), (0, -17), (17, -12), (13, 15)],
             [(6, -17), (-5, -1), (5, -1), (-4, 19)]],
    "weak": [[(-15, -12), (0, 0), (15, -12)], [(-15, 3), (0, 16), (15, 3)]],
    "root": [[(0, -18), (0, 4), (-11, 16)], [(-15, -11), (0, -3), (15, -11)],
             [(0, 4), (11, 16)], [(-17, 7), (-7, 4), (7, 4), (17, 7)]],
    "pierce": [[(-15, 15), (15, -15), (3, -15)], [(15, -15), (15, -3)], [(-16, -7), (7, 16)]],
    "push": [[(-4, -15), (-17, 0), (-4, 15)], [(4, -15), (17, 0), (4, 15)]],
    "pull": [[(-17, -14), (-4, 0), (-17, 14)], [(17, -14), (4, 0), (17, 14)]],
}


def seal(group, index, effect):
    surf = pg.Surface((512, 512), pg.SRCALPHA)
    color = WAX[group]

    def wax(k):
        return tuple(min(255, int(k * c)) for c in color)

    def xy(x, y):
        return round(256 + x * 4), round(256 + y * 4)

    def polar(a, r):
        return xy(cos(a) * r, sin(a) * r)

    for offset, size, pigment in ((3, 58, wax(.27)), (0, 58, wax(.64)), (-1, 55, wax(1.3)), (0, 53, wax(.9))):
        points = []
        for j in range(160):
            a = tau * j / 160
            radius = size + 2.2 * sin(8 * a + group) + 1.4 * cos(5 * a + index)
            points.append(xy(radius * cos(a), offset + radius * sin(a)))
        pg.draw.polygon(surf, pigment, points)
    for r, pigment in ((49, wax(.48)), (47, (248, 183, 81)), (45, wax(.6)), (35, wax(.35)),
                       (33, (249, 191, 107)), (31, wax(.44))):
        pg.draw.circle(surf, pigment, xy(0, 0), r * 4)
    for r in range(30, 0, -1):
        pg.draw.circle(surf, wax(.95 - r * .014), xy(0, 0), r * 4)
    for j in range(16):
        a = tau * j / 16
        lit = j % 4 == 0 or bool((index + 1) & (1 << (j // 4))) and j % 4 == 2
        if lit:
            pg.draw.polygon(surf, (255, 215, 120), [polar(a, 35), polar(a + .1, 40),
                                                   polar(a, 45), polar(a - .1, 40)])
        else:
            pg.draw.circle(surf, wax(1.65), polar(a, 40), 6)
    for dy, width, pigment in ((1.5, 32, wax(.24)), (0, 23, (240, 154, 57)), (-.7, 16, (255, 236, 168))):
        for stroke in GLYPHS[effect]:
            points = [xy(x * 1.22, y * 1.22 + dy) for x, y in stroke]
            pg.draw.lines(surf, pigment, False, points, width)
            for point in points:
                pg.draw.circle(surf, pigment, point, width // 2)
    return pg.transform.smoothscale(surf, (128, 128))


if __name__ == "__main__":
    for i, (key, (_, _, _, effect, _)) in enumerate(MARKS.items()):
        pg.image.save(seal(*divmod(i, 11), effect), path("grove_" + key))
