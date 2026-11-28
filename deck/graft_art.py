"""Layered plant sprites on grafted cards."""

import json
import math
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np
import pygame

WIDTH, HEIGHT, MARGIN = 512, 768, 160
ART = Path(__file__).resolve().parents[1] / "assets" / "cards" / "grafts" / "plants"


@dataclass(frozen=True)
class PlantPart:
    source: str
    layer: str
    position: tuple
    size: tuple
    pivot: tuple
    angle: float
    flip: bool
    sway: float
    joint_radius: float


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


@lru_cache(maxsize=None)
def _plant(name):
    path = ART / f"{name}.json"
    if not path.is_file():
        return ()
    config = json.loads(path.read_text(encoding="utf-8"))
    origin_x, origin_y = config["card_origin"]
    card_width, card_height = config["card_size"]
    sx, sy = WIDTH / card_width, HEIGHT / card_height
    return tuple(PlantPart(
        source=part["source"], layer=part["layer"],
        position=((part["x"] - origin_x) * sx, (part["y"] - origin_y) * sy),
        size=(part["size"][0] * sx, part["size"][1] * sy), pivot=tuple(part["pivot"]),
        angle=part["angle"], flip=part["flip"], sway=part["sway"], joint_radius=part["joint_radius"] * sx,
    ) for part in config["parts"])


@lru_cache(maxsize=48)
def _parts_for(grafts):
    # Keep each plant's pose intact when two grafts occupy the same edge.
    offsets = {}
    if "ivy_graft" in grafts and "moon_moss" in grafts:
        offsets["moon_moss"] = (90, 0)
    if "parasite_flower" in grafts:
        if "symbiosis" in grafts:
            offsets["symbiosis"] = (-20, -54)
        if "thorn_graft" in grafts:
            offsets["thorn_graft"] = (-281, -60) if "symbiosis" in grafts else (-218, -150)
    parts = []
    for graft in grafts:
        if not graft:
            continue
        dx, dy = offsets.get(graft, (0, 0))
        for part in _plant(graft):
            x, y = part.position
            parts.append(replace(part, position=(x + dx, y + dy)) if dx or dy else part)
    return tuple(parts)


@lru_cache(maxsize=24)
def _load_sprite(source):
    path = ART / f"{source}.png"
    if not path.is_file():
        return None
    return pygame.image.load(str(path))


@lru_cache(maxsize=160)
def _scaled_sprite(source, size, flipped):
    sprite = _load_sprite(source)
    if sprite is None:
        return None
    sprite = pygame.transform.smoothscale(sprite, size)
    return pygame.transform.flip(sprite, True, False) if flipped else sprite


@lru_cache(maxsize=192)
def _turned_sprite(source, size, flipped, angle):
    sprite = _scaled_sprite(source, size, flipped)
    return pygame.transform.rotozoom(sprite, -angle, 1) if sprite is not None and angle else sprite


def _occlude_joint(sprite, rect, plane, hinge, radius):
    cx, cy = hinge
    reach = math.ceil(radius)
    area = pygame.Rect(cx - reach, cy - reach, 2 * reach + 1, 2 * reach + 1).clip(rect).clip(plane.get_rect())
    if not area:
        return sprite
    cover = pygame.surfarray.pixels_alpha(plane)[area.left:area.right, area.top:area.bottom].copy()
    if not cover.any():
        return sprite
    x, y = np.ogrid[area.left:area.right, area.top:area.bottom]
    keep = 255 - np.where((x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2, cover, 0).astype(np.uint16)
    sprite = sprite.copy()
    local = area.move(-rect.x, -rect.y)
    alpha = pygame.surfarray.pixels_alpha(sprite)
    patch = alpha[local.left:local.right, local.top:local.bottom]
    patch[:] = (patch.astype(np.uint16) * keep + 127) // 255
    del patch, alpha
    return sprite


def _mount(surface, part, angle, scale, margin, offset=(0, 0), plane=None):
    w, h = (max(1, round(length * scale)) for length in part.size)
    sprite = _turned_sprite(part.source, (w, h), part.flip, angle)
    if sprite is None:
        return
    x, y = part.position
    hinge = (round((x + offset[0]) * scale) + margin, round((y + offset[1]) * scale) + margin)
    px, py = part.pivot
    if part.flip:
        px = 1 - px
    lever = pygame.Vector2(w * (.5 - px), h * (.5 - py)).rotate(angle)
    rect = sprite.get_rect(center=pygame.Vector2(hinge) + lever)
    if plane is not None and part.joint_radius:
        sprite = _occlude_joint(sprite, rect, plane, hinge, part.joint_radius * scale)
    surface.blit(sprite, rect)


def decorate(face, card, angles=None, *, tilt=None, time=None):
    parts = _parts_for(card.graft_slots)
    if not parts:
        return face
    tx, ty = tilt or (0., 0.)
    if angles is None:
        angles = (11 * tx - 2 * ty,) * 2
    pose = []
    for index, part in enumerate(parts):
        idle = math.sin(time * 1.35 + index * 1.7) if time is not None and part.sway else 0
        turn = part.sway * (angles[index % len(angles)] / 7 + idle)
        pose.append(part.angle + round(turn * 2) / 2)
    return _decorate(face, parts, tuple(pose), (round(-5 * tx), round(-4 * ty)))


@lru_cache(maxsize=48)
def _decorate(face, parts, angles, retreat):
    scale = face.get_width() / WIDTH
    margin = round(MARGIN * scale)
    size = (face.get_width() + margin * 2, face.get_height() + margin * 2)
    result = pygame.Surface(size, pygame.SRCALPHA)
    plane = pygame.Surface(size, pygame.SRCALPHA)
    for part, angle in zip(parts, angles):
        if part.layer == "back":
            _mount(result, part, angle, scale, margin, retreat)
        elif part.layer == "plane":
            _mount(plane, part, angle, scale, margin)
    result.blit(face, (margin, margin))
    result.blit(plane, (0, 0))
    for part, angle in zip(parts, angles):
        if part.layer == "front":
            _mount(result, part, angle, scale, margin, plane=plane)
    return result
