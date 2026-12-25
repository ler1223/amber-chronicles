"""Пиксельное древко и короткие искры поверх частиц боевого поля."""
from math import cos, sin, hypot, pi

import pygame

from ui import projection as P


def arrow(view, event):
    a = view.pix.spells.hand(event["unit"], view.ground_pos(event["target"]))
    b = view.pix.spells.contact(a, event["target"])
    return view.clock, event["hit"], a, b


def draw_arrow(surf, view, shot):
    start, duration, a, b = shot
    k = (view.clock - start) / duration
    if not 0 <= k < 1:
        return
    x, y, z = (p + k * (q - p) for p, q in zip(a, b))
    tip = view.cam(P.project(x, y, z + .05 * sin(pi * k))[:2])
    ax, ay = view.cam(P.project(*a)[:2])
    dx, dy = tip[0] - ax, tip[1] - ay
    dist = hypot(dx, dy) or 1
    dx, dy = dx / dist, dy / dist

    def point(back, side=0):
        return (round(tip[0] - dx * back - dy * side), round(tip[1] - dy * back + dx * side))

    pygame.draw.line(surf, (47, 29, 21), point(2), point(36), 4)
    pygame.draw.line(surf, (255, 213, 124), point(2), point(35), 2)
    for sign, color in ((1, (157, 181, 190)), (-1, (255, 255, 231))):
        pygame.draw.polygon(surf, color, [point(0), point(11, sign * 5), point(8)])
        pygame.draw.polygon(surf, color, [point(25), point(32, sign * 4),
                                          point(40, sign * 4), point(35)])


def draw_contact(surf, view, contact):
    start, pos, steel, heavy = contact[:4]
    variant = contact[4] if len(contact) > 4 else 0
    k = (view.clock - start) / .2
    if not 0 <= k < 1:
        return
    x, y = view.cam(pos)
    rim = (123, 194, 242) if steel else (236, 136, 55)
    core = (222, 251, 255) if steel else (255, 239, 167)
    for i in range(10 if heavy else 7):
        angle = i * 2.4 + .25 + (0.33 * variant if variant else 0.0)
        reach = (24 + (i * 13) % 22) * (1.3 if heavy else 1)
        end = reach * (1 - (1 - k) ** 3)
        tail = max(0, end - (1 - k) * reach * .68)
        dx, dy = cos(angle), sin(angle) * .8
        a = round(x + tail * dx), round(y + tail * dy)
        b = round(x + end * dx), round(y + end * dy)
        pygame.draw.line(surf, rim, a, b, 3 if k < .45 else 1)
        if k < .65:
            pygame.draw.line(surf, core, a, b, 1)
    if k < .36:
        r = round(15 * (1 - k / .36))
        pygame.draw.polygon(surf, core, [(round(x + cos(i*pi/4)*s), round(y + sin(i*pi/4)*s))
                                        for i, s in enumerate([r, r//4]*4)])
