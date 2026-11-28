"""Outside-the-frame card embellishments and their hinge animation."""

import math
from functools import lru_cache
from pathlib import Path

import pygame

WIDTH, HEIGHT, MARGIN = 512, 768, 160
ART = Path(__file__).resolve().parents[1] / "assets" / "cards" / "grafts"
SIZE = (WIDTH + MARGIN * 2, HEIGHT + MARGIN * 2)

# Card-space anchors, sizes and resting angles. The artwork stays outside the
# cost medallion, title, tags and both rules panels even when a hinge swings.
HOOKS = (
    ((3, 205, 128, -8), (4, 550, 108, 9)),
    ((509, 185, 132, 12), (505, 524, 114, -8)),
    ((137, 761, 114, 95), (392, 762, 108, 78)),
)
CLASPS = (
    ((24, 287, 155, 49), (192, 15, 111, -8)),
    ((488, 264, 160, -49), (380, 16, 116, 14)),
    ((254, 758, 157, 176),),
)
FOLIAGE = (
    ((-16, 250, 145, 51),),
    ((530, 231, 145, -52),),
    ((215, 788, 132, 155),),
)
TIPS = (
    ((2, 517, 107, 68), (188, 5, 91, -8)),
    ((508, 471, 104, -71), (367, 7, 90, 9)),
    ((306, 779, 103, 190), (436, 759, 94, 118)),
)


class GraftMotion:
    def __init__(self):
        self.angles = [0., 0.]
        self.velocity = [0., 0.]

    def update(self, dt, impulse):
        dt = min(dt, .1)
        steps = max(1, math.ceil(dt * 120))
        dt /= steps
        goal = max(-19, min(19, impulse))
        for i, (spring, drag, stretch) in enumerate(((102, 9, 1), (175, 12, .78))):
            for _ in range(steps):
                self.velocity[i] += ((goal * stretch - self.angles[i]) * spring - self.velocity[i] * drag) * dt
                self.angles[i] = max(-23, min(23, self.angles[i] + self.velocity[i] * dt))


@lru_cache(maxsize=24)
def _load(name):
    path = ART / f"{name}.png"
    if not path.is_file():
        return None
    return pygame.image.load(str(path))


@lru_cache(maxsize=128)
def _piece(graft, part, size, mirrored):
    sheet = _load(graft + "_parts")
    if sheet is None:
        return None
    cell = sheet.subsurface(((part % 2) * 256, (part // 2) * 256, 256, 256))
    if mirrored:
        cell = pygame.transform.flip(cell, True, False)
    return pygame.transform.smoothscale(cell, (size, size))


def _mount(surf, graft, layout, part, scale, sway, mirrored):
    for x, y, size, angle in layout:
        plant = _piece(graft, part, max(1, round(size * scale)), mirrored)
        if plant is None:
            continue
        angle += sway
        pivot = pygame.Vector2(x + MARGIN, y + MARGIN) * scale
        lever = pygame.Vector2(0, -plant.get_height() * .485 if part else 0).rotate(-angle)
        spun = pygame.transform.rotozoom(plant, angle, 1)
        surf.blit(spun, spun.get_rect(center=pivot + lever))


@lru_cache(maxsize=60)
def _rail(graft, slot, size):
    img = _load(f"{graft}_{slot + 1}")
    if img is None or img.get_size() != SIZE:
        return None
    return pygame.transform.smoothscale(img, size)


def decorate(face, card, angles=(0, 0)):
    if not card.graft_slots:
        return face
    return _decorate(face, card.graft_slots, tuple(round(a * 2) / 2 for a in angles))


@lru_cache(maxsize=48)
def _decorate(face, slots, angles):
    scale = face.get_width() / WIDTH
    margin = round(MARGIN * scale)
    size = (face.get_width() + margin * 2, face.get_height() + margin * 2)
    result = pygame.Surface(size, pygame.SRCALPHA)
    active = tuple((i, graft) for i, graft in enumerate(slots) if graft)
    for i, graft in active:
        _mount(result, graft, HOOKS[i], 0, scale, 0, i == 1)
        rail = _rail(graft, i, size)
        if rail is not None:
            result.blit(rail, (0, 0))
    result.blit(face, (margin, margin))
    for i, graft in active:
        _mount(result, graft, CLASPS[i], 1, scale, 0, i == 1)
    for i, graft in active:
        _mount(result, graft, FOLIAGE[i], 2, scale, angles[0] * (-1 if i == 1 else 1), i == 1)
        _mount(result, graft, TIPS[i], 3, scale, angles[1], i == 1)
    return result
