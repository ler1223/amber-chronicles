"""Опциональная графика блистеров в родном разрешении окна."""
from functools import lru_cache
import math
from pathlib import Path

import numpy as np
import pygame

from . import gfx


DIR = Path(__file__).resolve().parents[1] / "assets" / "blisters"


@lru_cache(maxsize=16)
def source(name):
    try:
        image = pygame.image.load(DIR / (name + ".png"))
        return image.convert_alpha() if pygame.display.get_surface() else image
    except (OSError, pygame.error):
        return None


@lru_cache(maxsize=64)
def scaled(name, size, cell=None):
    image = source(name)
    if image is None:
        return None
    if cell is not None:
        w, h = image.get_width() // 2, image.get_height() // 2
        image = image.subsurface((cell % 2 * w, cell // 2 * h, w, h))
    return pygame.transform.smoothscale(image, size)


@lru_cache(maxsize=2)
def table(size):
    image = source("bg_pack_table")
    if image is None:
        return None
    crop = pygame.Rect((0, 0), size).fit(image.get_rect())
    crop.center = image.get_rect().center
    table = pygame.transform.smoothscale(image.subsurface(crop), size)
    if pygame.display.get_surface():
        table = table.convert()
    # При любом соотношении сторон оставляем спокойные поля под заголовок и подсказку.
    h = max(1, size[1] // 5)
    shade = pygame.Surface((1, h), pygame.SRCALPHA)
    for y in range(h):
        shade.set_at((0, y), (14, 10, 9, round(165 * (1 - y / h) ** 2)))
    shade = pygame.transform.scale(shade, (size[0], h))
    table.blit(shade, (0, 0))
    table.blit(pygame.transform.flip(shade, False, True), (0, size[1] - h))
    return table


def target(surf, rect):
    return (surf.native, surf.rect(rect)) if gfx.is_canvas(surf) else (surf, rect)


def blit(surf, name, rect, alpha=255, cell=None):
    dest, bounds = target(surf, rect)
    image = table(bounds.size) if name == "bg_pack_table" else scaled(name, bounds.size, cell)
    if image is None:
        return False
    if alpha != 255:
        image = image.copy()
        image.set_alpha(alpha)
    dest.blit(image, bounds)
    return True


@lru_cache(maxsize=12)
def card_back(hero, size):
    image = scaled("card_back_pack", size)
    if image is None:
        from . import cardface
        image = cardface.back(hero)
        if image is not None:
            image = pygame.transform.smoothscale(image, size)
    return image


@lru_cache(maxsize=16)
def shadow(size):
    w, h = size
    image = pygame.Surface(size, pygame.SRCALPHA)
    for i in range(8):
        inset = round(w * i * .025)
        pygame.draw.ellipse(image, (12, 8, 6, 12 + i * 12),
                            (inset, i, w - inset * 2, max(1, h - i * 2)))
    return image


SEAM = .14  # Высота запаянного верха относительно всей обёртки.


@lru_cache(maxsize=8)
def _seam_light(color):
    width, height, seam = 128, 72, 59
    y = np.arange(height, dtype=np.float32)[:, None]
    x = np.arange(width, dtype=np.float32)[None, :]
    rise = (seam - y) / seam
    above = np.maximum(0, rise)
    fade = np.maximum(0, 1 - above) ** 1.65
    below = np.where(rise < 0, ((height - 1 - y) / (height - seam - 1)) ** 3, 1)
    # Белое ядро остаётся у щели. Выше свет расходится в цветной ореол.
    hot = np.exp(-((y - seam + 2) / 5) ** 2)
    u = (x + .5) / width
    taper = np.sin(np.pi * u) ** (1.45 - .65 * above)
    fold = .5 + .5 * np.sin(28 * u + 3 * rise + np.sin(17 * u))
    core = hot * taper * (.40 + .46 * fold)
    base = np.asarray(color, dtype=np.float32)
    rgb = base + (255 - base) * core[..., None]
    haze = .65 * fade * (.78 + .22 * fold) + .35 * hot
    alpha = 255 * haze * taper * below
    rgba = np.empty((height, width, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(np.rint(alpha), 0, 255).astype(np.uint8)
    return pygame.image.frombytes(rgba.tobytes(), (width, height), "RGBA")


def draw_seam_light(surf, pack, rarity, color, progress, direction, release=0.0):
    if progress <= 0 or release >= 1:
        return
    dest, body = target(surf, pack)
    width = max(1, round(body.w * progress * .94))
    height = max(1, round(body.h * (.19 + .038 * rarity) * (.36 + .64 * progress)))
    light = pygame.transform.smoothscale(_seam_light(color), (width, height))
    afterglow = (1 - release) ** 1.7
    flash = math.sin(math.pi * min(1.0, release / .32))
    strength = (.27 + .73 * progress ** 1.4) * (afterglow + .22 * flash)
    light.set_alpha(round(min(255, (151 + 27 * rarity) * strength)))
    center = body.centerx - direction * body.w * (1 - progress) * .5
    top = body.y + round(body.h * SEAM) - round(height * 59 / 72)
    dest.blit(light, (round(center - width / 2), top))


@lru_cache(maxsize=8)
def _seam_plume(color):
    width, height = 144, 96
    y = np.arange(height, dtype=np.float32)[:, None]
    x = np.arange(width, dtype=np.float32)[None, :]
    rise = (height - 1 - y) / (height - 1)
    falloff = (1 - rise) ** 1.38
    u = (x + .5) / width
    taper = np.sin(np.pi * u) ** (2.1 - 1.05 * rise)
    # Мягкие языки света тянутся из ярких участков щели.
    tongue = (.5 + .5 * np.sin(35 * u + 2.8 * rise + np.sin(19 * u))) ** 2
    light = falloff * taper * (.40 + .60 * tongue)
    core = (1 - rise) ** 6 * .68
    base = np.asarray(color, dtype=np.float32)
    rgb = (base + (255 - base) * core[..., None]) * light[..., None]
    pixels = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
    return pygame.image.frombytes(pixels.tobytes(), (width, height), "RGB")


def _seam_burst(dest, pack, rarity, color, release):
    if not 0 < release < .72:
        return
    climb = min(1.0, release / .31)
    reach = 1 - (1 - climb) ** 2.4
    width = max(1, round(pack.w * .92))
    height = max(1, round(pack.h * (.22 + .042 * rarity) * (.22 + .78 * reach)))
    plume = pygame.transform.smoothscale(_seam_plume(color), (width, height))
    fade = min(1, release / .075) * (1 - max(0, release - .21) / .51) ** 1.6
    intensity = round(min(255, (167 + 23 * rarity) * fade))
    plume.fill((intensity,) * 3, special_flags=pygame.BLEND_RGB_MULT)
    seam_y = pack.y + round(pack.h * SEAM)
    dest.blit(plume, plume.get_rect(midbottom=(pack.centerx, seam_y + 3)), special_flags=pygame.BLEND_RGB_ADD)


def _seam_sparks(dest, pack, rarity, color, release):
    """Короткий выброс после отрыва, с началом в исходной щели."""
    if rarity <= 1 or not 0 < release < .85:
        return
    scale = pack.w / 280
    layer = pygame.Surface((pack.w, max(1, round(118 * scale))), pygame.SRCALPHA)
    y = layer.get_height() - 1
    for i in range((0, 2, 5, 9)[min(4, rarity) - 1]):
        age = release - .014 * ((i * 3) % 7)
        if not 0 < age < .75:
            continue
        spread = ((i * .618) % 1) - .5
        x = round(pack.w * (.5 + spread * (.56 + .25 * age)))
        lift = (1 - (1 - age) ** 2) * (30 + (i * 37 + 17) % 83)
        tip = y - round(scale * lift)
        fade = min(1, age * 22) * (1 - age / .75) ** 1.5
        tint = (255, 206, 120) if rarity == 4 and i % 3 == 0 else color
        tail = max(1, round(scale * (4 + i % 4) * (1 - age)))
        trail_x = x - round(spread * tail)
        pygame.draw.line(layer, (*tint, round(170 * fade)), (trail_x, tip + tail), (x, tip),
                         max(1, round(scale)))
        core = tuple((channel + 255) // 2 for channel in tint)
        pygame.draw.circle(layer, (*core, round(240 * fade)), (x, tip), max(1, round(scale * 1.4)))
    seam_y = pack.y + round(pack.h * SEAM)
    dest.blit(layer, (pack.x, seam_y - y))


@lru_cache(maxsize=8)
def torn_parts(image):
    """Две части исходной фольги с общим неровным краем."""
    w, h = image.get_size()
    cap_h = min(h, max(1, round(h * (SEAM + .035))))
    cap = image.subsurface((0, 0, w, cap_h)).copy()
    body = image.copy()
    edge = []
    for x in range(w):
        u = x / w
        # Широкие складки с мелкими заломами между ними.
        fold = 2.5 * math.sin(15 * u + .5) + 1.4 * math.sin(39 * u + 2)
        crease = 1.8 * (max(0, math.cos(77 * u + math.sin(23 * u))) ** 5)
        cut = min(cap_h - 1, max(0, round(h * SEAM + (fold - crease) * w / 280)))
        cap.fill((0, 0, 0, 0), (x, cut, 1, cap_h - cut))
        body.fill((0, 0, 0, 0), (x, 0, 1, cut))
        edge.append(cut)
    return body, cap, edge


@lru_cache(maxsize=8)
def _pack_pixels(image):
    """Пиксели обёртки для быстрой отрисовки внутренней кромки без set_at на каждый пиксель."""
    return pygame.surfarray.array3d(image), pygame.surfarray.array_alpha(image)


def _mouth(dest, image, bounds, edge, progress, direction, color, strength, alpha):
    """Задняя стенка и свет между ней и передним краем обёртки."""
    width = round(bounds.w * progress)
    if not width:
        return
    start = 0 if direction == 1 else bounds.w - width
    top = min(edge)
    height = max(2, round(bounds.h * .035))
    layer_h = max(edge) - top + height + 1
    scale = bounds.w / 280
    xs = np.arange(start, start + width, dtype=np.int32)
    cuts = np.asarray(edge, dtype=np.int32)[xs]
    rgb, alpha_map = _pack_pixels(image)
    foil = rgb[xs, cuts].astype(np.float32)
    foil_a = alpha_map[xs, cuts].astype(np.float32)
    i = np.arange(width, dtype=np.float32)
    u = (i + .5) / width
    curve = np.sin(np.pi * u) ** .68
    wrinkle = .76 + .24 * np.cos(32 * (xs / bounds.w) + .4)
    depth = np.maximum(0, np.rint(curve * wrinkle * scale * (3 + 9 * progress)).astype(np.int32))
    y = cuts - top + height
    base = np.asarray(color, dtype=np.float32)
    dark = np.rint(foil * .22)
    lit = np.rint(base * .78 + foil * .22)
    hot = np.rint(base * .65 + 255 * .35)
    layer = np.zeros((layer_h, width, 4), dtype=np.uint8)
    valid_columns = (foil_a > 0) & (depth > 0)
    for offset in range(int(depth.max()) if width else 0):
        rows = y - depth + offset
        valid = valid_columns & (offset < depth) & (rows >= 0) & (rows < layer_h)
        if not np.any(valid):
            continue
        columns = np.flatnonzero(valid)
        row_values = rows[valid]
        if offset == 0:
            shade = dark[valid]
        else:
            vertical = (offset / depth[valid]) ** .8
            heat = vertical ** 2
            mix = (foil_a[valid] * strength * vertical * (.62 + .38 * wrinkle[valid]) / 255)[:, None]
            shade = dark[valid] + (lit[valid] + (hot - lit[valid]) * heat[:, None] - dark[valid]) * mix
        layer[row_values, columns, :3] = np.clip(np.rint(shade), 0, 255).astype(np.uint8)
        layer[row_values, columns, 3] = foil_a[valid].astype(np.uint8)
    opening = pygame.image.frombytes(layer.tobytes(), (width, layer_h), "RGBA")
    opening.set_alpha(alpha)
    dest.blit(opening, (bounds.x + start, bounds.y + top - height))


def draw_torn(dest, image, bounds, progress, direction, flight, cap_y, alpha, seam_light=None):
    body, cap, edge = torn_parts(image)
    if seam_light is not None:
        rarity, color, release = seam_light
        if alpha:
            strength = (.34 + .66 * progress) * (1 - release ** 2)
            _mouth(dest, image, bounds, edge, progress, direction, color, strength, alpha)
    if alpha < 255:
        body = body.copy()
        body.set_alpha(alpha)
    dest.blit(body, bounds)
    if seam_light is not None:
        draw_seam_light(dest, bounds, rarity, color, progress, direction, release)
        origin = bounds.move(0, cap_y - bounds.y)
        _seam_burst(dest, bounds, rarity, color, release)
        _seam_sparks(dest, origin, rarity, color, release)
    if flight >= 1:
        return
    if flight:
        cap = cap.copy()
        cap.set_alpha(round(255 * (1 - flight ** 2)))
    # Свободный угол поднимается, а у конца надрыва фольга всё ещё прикреплена.
    # Узкие срезы повторяют изгиб вместе с рифлением и орнаментом.
    step = max(1, bounds.w // 110)
    strips = []
    for x in range(0, bounds.w, step):
        u = x / bounds.w if direction == 1 else 1 - x / bounds.w
        lift = max(0, progress - u) ** 1.4
        dx = round(direction * bounds.w * (.06 * lift + .64 * flight))
        dy = round(bounds.h * (.14 * lift + .23 * flight - .08 * flight ** 2))
        strips.append((cap, (bounds.x + x + dx, cap_y - dy),
                       (x, 0, min(step, bounds.w - x), cap.get_height())))
    dest.blits(strips, doreturn=False)
