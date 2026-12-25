"""Объёмные эффекты Рощи. Координаты в клетках, Z — высота над полем."""
from functools import lru_cache
from pathlib import Path
from math import cos, sin, pi, tau, sqrt

import pygame

from ui import projection as P


GOLD = (255, 171, 53)
STEEL = (113, 197, 255)
EMBER = (255, 91, 24)
LEAF = (87, 247, 158)
MOON = (163, 130, 255)


@lru_cache(maxsize=2)
def _atlas(name):
    path = Path(__file__).resolve().parents[1] / "assets" / "grove-fx"
    return pygame.image.load(path / (name + ".png")).convert_alpha()


@lru_cache(maxsize=128)
def _frame(name, i, size):
    tile = _atlas(name).subsurface(i % 4 * 192, i // 4 * 192, 192, 192)
    return pygame.transform.smoothscale(tile, (size, size))


@lru_cache(maxsize=96)
def _light(color, radius, level):
    image = pygame.Surface((radius * 2, radius * 2))
    for r in range(radius, 0, -1):
        k = level / 8 * (1 - r / radius) ** 3
        pygame.draw.circle(image, tuple(int(v * k) for v in color), (radius, radius), r)
    return image


class VolumeFX:
    def __init__(self, view):
        self.view = view
        self.effects = []

    def update(self):
        now = self.view.clock
        self.effects = [e for e in self.effects if now < e[0] + e[1]]

    def add(self, draw, duration, *args, delay=0):
        self.effects.append((self.view.clock + delay, duration, draw, args))
        del self.effects[:-32]

    def record(self, events, hero, school, wait):
        # Храним моменты и точки даже при пиксельном режиме для смены посреди удара.
        for e in events:
            action = e["t"]
            if action == "shield" and e.get("amount", 0):
                self.add(self.dome, .55, self.view.ground_pos(e["unit"]))
            elif action == "damage" and (e["amount"] or e["absorbed"]):
                if school == "merc" and e["unit"].team != hero.team and e["kind"] in ("collision", "melee"):
                    self.add(self.debris, .52, self.view.ground_pos(e["unit"]))
                if e["kind"] not in ("melee", "ranged", "spell"):
                    continue
                pos = self.view.ground_pos(e["unit"])
                outgoing = e["unit"].team != hero.team
                magic = outgoing and school in ("pyro", "elf")
                color = GOLD
                if magic or e["kind"] == "spell":
                    color = EMBER if (outgoing and school == "pyro") or e.get("tag") == "fire" else MOON
                if e["absorbed"]:
                    color = STEEL
                multi = e.get("multi")
                variant = multi[0] if multi else 0
                if e["kind"] == "melee" and not magic:
                    direction = 1 if pos[0] >= self.view.ground_pos(hero)[0] else -1
                    self.add(self.slash, .17 if multi else .24, pos, direction, variant)
                elif outgoing and school == "elf" and e["kind"] == "spell":
                    self.add(self.spiral, .38, pos, LEAF, .55)
                last_hit = not multi or multi[0] >= multi[1]
                self.add(self.burst, .33 if multi else .39, pos, color, e["amount"] >= 12 and last_hit)
            elif action == "deck_fx" and e.get("kind") == "grove_spell":
                pos = P.cell_ground(e["cell"]) if e.get("cell") else self.view.ground_pos(e.get("unit") or hero)
                self.add(self.spiral, .58, pos, LEAF, .58)
            elif action == "skill" and e["unit"] is hero:
                sid = e["skill"]
                target = e.get("target")
                pos = self.view.ground_pos(target) if target else P.cell_ground(e["center"])
                if sid == "aimed_shot":
                    continue  # Древко и ленты используют одни и те же часы.
                if school == "hunter" and sid == "headshot" and target:
                    self.add(self.beam, max(.10, wait), self.view.ground_pos(hero), pos, GOLD)
                elif school == "pyro" and sid in ("e_meteor", "meteor", "_sun_core"):
                    core = next((fx for fx in reversed(self.view.pix.fx.items)
                                 if fx.name == "core_big" and fx.age == 0), None)
                    if core:
                        self.add(self.meteor, core.ttl, pos, core)
                    self.add(self.debris, .52, pos, delay=wait)
                    self.add(self.spiral, .43, pos, EMBER, .88, delay=wait)
                elif school in ("elf", "pyro") and target and target is not hero:
                    color = EMBER if school == "pyro" else LEAF
                    self.add(self.beam, max(.1, wait), self.view.ground_pos(hero), pos, color)
                elif school in ("elf", "pyro") and sid != "flame_wall":
                    self.add(self.spiral, .5, pos, LEAF if school == "elf" else EMBER, .68)
                elif sid == "bear_trap":
                    self.add(self.spiral, .36, pos, GOLD, .39)

    def project(self, x, y, z):
        return self.view.cam(P.project(x, y, z)[:2])

    def glow(self, surf, point, color, size, power):
        x, y, scale = P.project(*point)
        px, py = self.view.cam((x, y))
        r = max(4, min(112, round(size * scale / 4) * 4))
        level = min(8, round(power * 8))
        if level > 0:
            surf.blit(_light(color, r, level), (px-r, py-r), special_flags=pygame.BLEND_RGB_ADD)

    def strip(self, surf, edge, color, count=20):
        # Пара рёбер образует поверхность. Ближние грани закрывают дальние.
        faces = []
        prev = edge(0)
        for i in range(1, count+1):
            pair = edge(i / count)
            quad = (*prev, pair[1], pair[0])
            depth = sum(p[1]*P.COS + p[2]*P.SIN for p in quad)
            faces.append((depth, quad, i))
            prev = pair
        for _, quad, i in sorted(faces, key=lambda face: face[0]):
            points = [self.project(*p) for p in quad]
            k = .48 + .52 * sin(pi * (i-.5)/count)
            pygame.draw.polygon(surf, tuple(int(c*k) for c in color), points)
            pygame.draw.aaline(surf, tuple(int((c*.4+153)*k) for c in color), points[1], points[2])
            if i % 4 == 2:
                self.glow(surf, quad[1], color, 24, .38*k)

    def draw(self, surf, arrows):
        for start, duration, a, b in arrows:
            k = (self.view.clock - start) / duration
            if 0 <= k < 1:
                self.trail(surf, k, a, b, GOLD)
        for start, duration, draw, args in self.effects:
            k = (self.view.clock - start) / duration
            if 0 <= k < 1:
                draw(surf, k, *args)

    def trail(self, surf, k, a, b, color):
        dx, dy, dz = (q-p for p, q in zip(a, b))
        length = max(.01, sqrt(dx*dx+dy*dy))
        def point(u, r=0, angle=0):
            t = k - u * min(k, 2.15/length)
            return (a[0]+t*dx-r*dy/length*cos(angle), a[1]+t*dy+r*dx/length*cos(angle),
                    a[2]+t*dz+.05*sin(pi*t)+r*sin(angle))
        for phase in (0, pi):
            def edge(u):
                angle = phase + 6*u - 5*k
                r = sin(pi*u) * min(1, 4*k)
                return point(u, .13*r, angle), point(u, .19*r, angle)
            self.strip(surf, edge, color)
        self.glow(surf, point(0), color, 36, 1)
        pygame.draw.line(surf, (255, 251, 204), self.project(*point(.33)), self.project(*point(0)), 2)

    def beam(self, surf, k, a, b, color):
        self.trail(surf, k, (*a, .55), (*b, .46), color)

    def slash(self, surf, k, pos, direction, variant=0):
        x, y = pos
        side = direction if variant == 0 or variant % 2 else -direction
        twist = 0.0 if not variant else 0.22 + 0.13 * (variant - 1)
        def edge(u):
            angle = -1.65 + twist + 2.65*k + u*1.95*(1-k*k)
            def point(r):
                return (x + side*r*sin(angle), y + r*cos(angle), .54 - .39*r*sin(angle))
            return point(.81 - .17*(1-k)*sin(pi*u)), point(.81)
        if k < .9:
            self.strip(surf, edge, STEEL, 24)
            self.glow(surf, edge(.85)[1], STEEL, 44, 1-k)

    def burst(self, surf, k, pos, color, heavy):
        x, y = pos
        self.glow(surf, (x, y, .43), color, 84 if heavy else 58, (1-k)**3)
        self.glow(surf, (x, y, .04), color, 76, .52*(1-k)**2)
        if k < .62:
            radius = (.92 if heavy else .61) * (1-(1-k/.62)**2)
            for phase in (0, pi):
                def edge(u):
                    a = phase + 2.8*u + k
                    return [(x+cos(a)*r, y+sin(a)*r, .04)
                            for r in (radius, radius+.065*(1-k)*sin(pi*u))]
                self.strip(surf, edge, color, 15)
        for i in range(18 if heavy else 12):
            a = i * 2.4
            speed = .55 + (i*17 % 13)*.09
            def point(t):
                return self.project(x+cos(a)*speed*t, y+sin(a)*speed*t,
                                    .46+(.17*(i%9)-.3)*t-1.6*t*t)
            if k < .53 + (i%6)*.09 and .46+(.17*(i%9)-.3)*k-1.6*k*k > 0:
                tip = point(k)
                pygame.draw.line(surf, color, point(max(0, k-.14*(1-k))), tip, 2)
                pygame.draw.circle(surf, (255, 246, 195), tip, 1)

    def spiral(self, surf, k, pos, color, radius):
        x, y = pos
        self.glow(surf, (x, y, .14), color, 82, .76*sin(pi*k))
        for phase in (0, pi):
            def edge(u):
                a = phase + tau*k + 4.5*u
                r = radius*(.48+.52*sin(pi*k))*(1-.45*u)
                z = .06 + (.92*u+.24)*k
                return [(x+cos(a)*r, y+sin(a)*r, z+h) for h in (0, .13*sin(pi*u)*sin(pi*k))]
            if k < .92:
                self.strip(surf, edge, color)

    def meteor(self, surf, k, pos, core):
        # Высота нужна для перспективы. Центр берём у летящего ядра даже при зуме.
        z = 7.5 * (1-k)
        center = P.unproject(*core.point(), z)
        if center is None:
            return
        x, y = center
        self.glow(surf, (*pos, 0), EMBER, 92, k*k)
        self.glow(surf, (x, y, z), GOLD, 74, 1)
        self.baked(surf, "meteor", k, (x, y, z), 76)

    def debris(self, surf, k, pos):
        self.baked(surf, "break", k, (*pos, .36), 146)

    def baked(self, surf, name, k, point, width):
        x, y, scale = P.project(*point)
        size = max(16, 8 * round(width * scale / 8))
        frame = _frame(name, min(15, int(k * 16)), size)
        surf.blit(frame, frame.get_rect(center=self.view.cam((x, y))))

    def dome(self, surf, k, pos):
        x, y = pos
        radius = .75 * min(1, .35+3*k)
        self.glow(surf, (x, y, .4), STEEL, 82, .55*sin(pi*k))
        def ring(u):
            angle = tau*u
            return [(x+r*cos(angle), y+r*sin(angle), .05+.7*k)
                    for r in (radius*(1-k*k), radius*(1-k*k)+.045*sin(pi*k))]
        if k < .8:
            self.strip(surf, ring, STEEL, 28)
        for i in range(6):
            def edge(u):
                a = i*tau/6 + k*.7
                angle = (u*(1-k)+k)*pi/2
                r = radius*cos(angle)
                return [(x+r*cos(a+d), y+r*sin(a+d), 1.25*radius*sin(angle))
                        for d in (0, .07*sin(pi*u))]
            self.strip(surf, edge, STEEL, 10)
