"""Опциональная графика блистеров в родном разрешении окна."""
from functools import lru_cache
from pathlib import Path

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
