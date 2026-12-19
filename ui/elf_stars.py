"""Star figures for the elf's Constellation cast."""

import math
from dataclasses import dataclass

import pygame

from ui import projection


@dataclass(frozen=True)
class Pattern:
    name: str
    stars: tuple
    links: tuple


def _pattern(name, sky, *paths):
    # Approximate right ascension (hours), declination (degrees), and magnitude.
    # Figures follow selected bright stars in the IAU constellation charts.
    latitude = sum(dec for _, dec, _ in sky) / len(sky)
    ra_scale = 15 * math.cos(math.radians(latitude))
    xs = [-ra * ra_scale for ra, _, _ in sky]
    ys = [-dec for _, dec, _ in sky]
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    width = max(right - left, (bottom - top) / .52)
    stars = tuple(((x - (left + right) / 2) / width, (y - (top + bottom) / 2) / width, magnitude)
                  for x, y, (_, _, magnitude) in zip(xs, ys, sky))
    return Pattern(name, stars, tuple(pair for path in paths for pair in zip(path, path[1:])))


PATTERNS = {
    False: (
        _pattern("Кассиопея", ((.153, 59.15, 2.3), (.675, 56.54, 2.2), (.945, 60.72, 2.5),
                              (1.430, 60.24, 2.7), (1.907, 63.67, 3.4)), (0, 1, 2, 3, 4)),
        _pattern("Лира", ((18.616, 38.78, 0), (18.746, 37.61, 4.4), (18.835, 33.36, 3.5),
                          (18.982, 32.69, 3.2), (18.909, 36.90, 4.3)), (0, 1, 2, 3, 4, 1)),
        _pattern("Треугольник", ((1.885, 29.58, 3.4), (2.159, 34.99, 3.0), (2.289, 33.85, 4.0)),
                 (0, 1, 2, 0)),
        _pattern("Южный Крест", ((12.443, -63.10, .8), (12.795, -59.69, 1.3), (12.519, -57.11, 1.6),
                                 (12.252, -58.75, 2.8)), (2, 0), (1, 3)),
    ),
    True: (
        _pattern("Орион", ((5.920, 7.41, .5), (5.419, 6.35, 1.6), (5.533, -.30, 2.2), (5.604, -1.20, 1.7),
                           (5.679, -1.94, 1.8), (5.796, -9.67, 2.1), (5.242, -8.20, .1)),
                 (0, 1, 2, 6, 5, 4, 0), (2, 3, 4)),
        _pattern("Лебедь", ((20.690, 45.28, 1.3), (20.370, 40.26, 2.2), (19.938, 35.08, 3.9),
                            (19.512, 27.96, 3.1), (19.749, 45.13, 2.9), (19.496, 51.73, 3.8),
                            (20.770, 33.97, 2.5), (21.216, 30.23, 3.2)), (0, 1, 2, 3), (5, 4, 1, 6, 7)),
        _pattern("Северная Корона", ((15.548, 31.36, 4.1), (15.464, 29.11, 3.7), (15.578, 26.71, 2.2),
                                     (15.712, 26.30, 3.8), (15.826, 26.07, 4.6), (15.959, 26.88, 4.2),
                                     (16.024, 29.85, 5.0)), (0, 1, 2, 3, 4, 5, 6)),
        _pattern("Скорпион", ((16.091, -19.81, 2.6), (16.006, -22.62, 2.3), (15.981, -26.11, 2.9),
                              (16.353, -25.59, 2.9), (16.490, -26.43, 1.0), (16.836, -34.29, 2.3),
                              (16.865, -38.05, 3.0), (16.910, -42.36, 3.6), (17.203, -43.24, 3.3),
                              (17.622, -43.00, 1.9), (17.793, -40.13, 3.0), (17.708, -39.03, 2.4),
                              (17.560, -37.10, 1.6), (17.513, -37.30, 2.7)),
                 (0, 1, 2), (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)),
    ),
}


class ConstellationCycle:
    def __init__(self, rng):
        self.rng = rng
        self.remaining = {}
        self.last = {}

    def clear(self):
        self.remaining.clear()
        self.last.clear()

    def draw(self, empowered):
        remaining = self.remaining.setdefault(empowered, [])
        if not remaining:
            remaining.extend(PATTERNS[empowered])
            self.rng.shuffle(remaining)
            if remaining[-1] is self.last.get(empowered):
                remaining[0], remaining[-1] = remaining[-1], remaining[0]
        pattern = remaining.pop()
        self.last[empowered] = pattern
        return pattern


@dataclass
class Constellation:
    start: float
    impact: float
    ground: tuple
    cells: tuple
    pattern: Pattern
    empowered: bool
    life: float = .74

    def star_points(self):
        gx, gy = self.ground
        height = 1.78 if self.empowered else 1.48
        width = 4.05 if self.empowered else 2.72
        # Place the figure in a plane facing the camera so the burst starts at the drawn stars.
        return tuple((gx + sx * width, gy + sy * width * projection.SIN,
                      height - sy * width * projection.COS) for sx, sy, _ in self.pattern.stars)

    def flash_alpha(self, time):
        elapsed = (time - (self.start + self.impact)) / .23
        return round(65 * (1 - elapsed) ** 1.4) if 0 <= elapsed < 1 else 0

    def draw(self, surf, time, scale, offset):
        age = time - self.start
        if not 0 <= age < self.impact + .14:
            return
        gx, gy = self.ground
        cell_width = (projection.project(gx + 1, gy)[0] - projection.project(gx, gy)[0]) * scale
        px = max(.8, min(2.2, cell_width / 49))
        d = projection.diamond_state()
        if d is not None:
            bx, by = projection.project(gx, gy)[:2]
            height = 1.78 if self.empowered else 1.48
            width = 4.05 if self.empowered else 2.72
            k = d[2] * .72
            points = [pygame.Vector2(bx + sx * width * k, by + (sy * width - height) * k) * scale + offset
                      for sx, sy, _ in self.pattern.stars]
        else:
            points = [pygame.Vector2(projection.project(*pt)[:2]) * scale + offset for pt in self.star_points()]
        pad = math.ceil(13 * px)
        left = math.floor(min(p.x for p in points)) - pad
        top = math.floor(min(p.y for p in points)) - pad
        w = math.ceil(max(p.x for p in points)) - left + pad
        h = math.ceil(max(p.y for p in points)) - top + pad
        tile = pygame.Surface((w, h), pygame.SRCALPHA)
        origin = pygame.Vector2(left, top)
        points = [p - origin for p in points]

        fade = min(1, 1 - (age - self.impact) / .14)
        links = self.pattern.links
        for i, (a, b) in enumerate(links):
            progress = (age - .052 - .10 * i / max(1, len(links) - 1)) / .064
            if progress <= 0:
                continue
            end = points[a].lerp(points[b], min(1, progress))
            pygame.draw.line(tile, (136, 105, 240, round(75 * fade)), points[a], end, max(2, round(4 * px)))
            pygame.draw.aaline(tile, (211, 197, 255, round(220 * fade)), points[a], end)

        for i, (point, (_, _, magnitude)) in enumerate(zip(points, self.pattern.stars)):
            opacity = min(1, (age - .112 * i / len(points)) / .058) * fade
            if opacity <= 0:
                continue
            radius = max(2, round((2.0 + (5 - magnitude) * .43) * px))
            pygame.draw.circle(tile, (127, 97, 227, round(43 * opacity)), point, round(2.6 * radius))
            pygame.draw.circle(tile, (181, 151, 255, round(136 * opacity)), point, round(1.5 * radius))
            pygame.draw.circle(tile, (249, 240, 255, round(251 * opacity)), point, radius)

        surf.blit(tile, (left, top))


def play(view, ground, cells, empowered, impact):
    affected = tuple((math.floor(x), math.floor(y)) for x, y, _ in cells)
    pattern = view.elf_constellations.draw(empowered)
    cue = Constellation(view.vfx.time, impact, ground[:2], affected, pattern, empowered)
    view.vfx.cues.append(cue)
    return cue
