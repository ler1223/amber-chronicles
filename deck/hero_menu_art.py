"""Пиксельные иллюстрации и боевые панели главного экрана «Спуска»."""

from functools import lru_cache
from pathlib import Path

import pygame

from ui import theme as T

from . import gfx as G
from . import skin as SK


# Окна иллюстраций внутри боевых панелей имеют силуэты щита, пера, пламени, арки и листа.
_WINDOWS = {
    "merc": ((.07, 0), (.93, 0), (1, .10), (1, .88), (.89, 1), (.11, 1), (0, .88), (0, .10)),
    "hunter": ((0, .15), (.23, 0), (.95, 0), (1, .07), (1, .88), (.80, 1), (.04, 1), (0, .93)),
    "pyro": ((0, .18), (.13, .18), (.27, 0), (.72, .09), (.89, .03), (1, .17), (1, 1), (0, 1)),
    "priest": ((0, .13), (.09, .13), (.09, .07), (.20, .07), (.20, 0), (.80, 0), (.80, .07), (.91, .07),
               (.91, .13), (1, .13), (1, 1), (0, 1)),
    "elf": ((0, .22), (.15, .10), (.34, .025), (.5, 0), (.66, .025), (.85, .10), (1, .22),
            (1, .91), (.88, 1), (.12, 1), (0, .91)),
}

SCENES = {**{hero: hero for hero in _WINDOWS}, "priest": "volkhv"}
SCENE_HEIGHT = 177
_ART = Path(SK.ART) / "hero_menu"


@lru_cache(maxsize=1)
def _priest_skin():
    stone = SK.Skin("priest")
    stone.id = "hero_menu/priest"
    stone.dir = str(Path(SK.ART) / "priest")
    stone.p = {
        **stone.p,
        "metal": ((160, 136, 96), (96, 80, 62), (35, 31, 27)),
        "fill": ((52, 47, 39), (21, 19, 17)),
        "accent": (222, 177, 103),
        "title": (250, 219, 161),
        "dim": (183, 166, 143),
    }
    return stone


def skin(hid):
    return _priest_skin() if hid == "priest" else SK.use(hid)


@lru_cache(maxsize=5)
def _scene(hid):
    return pygame.image.load(str(_ART / f"{SCENES[hid]}-scene.png"))


@lru_cache(maxsize=64)
def frame(hid, size, state, style):
    width, height = size
    surface = pygame.Surface(size, pygame.SRCALPHA)
    style.panel(surface, (4, 4, width - 8, height - 8), 251, accent=state == "selected")
    if hid not in SCENES:
        return surface

    source = _scene(hid)
    source_w, source_h = source.get_size()
    art_height = SCENE_HEIGHT - 3
    art_width = min(width - 26, round(source_w * art_height / source_h))
    art = pygame.Rect((width - art_width) // 2, 9, art_width, art_height)
    # На широких карточках сохраняем кадр по высоте. На узких срезаем боковые поля окружения.
    crop_w = min(source_w, round(source_h * art.w / art.h))
    crop = source.subsurface(((source_w - crop_w) // 2, 0, crop_w, source_h))
    points = [(round(x * (art.w - 1)), round(y * (art.h - 1))) for x, y in _WINDOWS[hid]]
    cutout = pygame.Surface(art.size, pygame.SRCALPHA)
    pygame.draw.polygon(cutout, (255, 255, 255, 255), points)
    picture = pygame.Surface(art.size, pygame.SRCALPHA)
    picture.blit(pygame.transform.smoothscale(crop, art.size), (0, 0))
    picture.blit(cutout, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surface.blit(picture, art.topleft)

    edge = [(art.x + x, art.y + y) for x, y in points]
    metal = style.p["metal"]
    pygame.draw.lines(surface, (11, 8, 7), True, edge, 5)
    pygame.draw.lines(surface, metal[1], True, edge, 3)
    if state == "selected":
        pygame.draw.lines(surface, style.p["accent"], True, edge, 1)
    elif state == "hover":
        pygame.draw.lines(surface, metal[0], True, edge, 1)
    else:
        pygame.draw.lines(surface, metal[0], False, edge[:5], 1)

    if hid == "priest":
        pendant = style.art("prayer_pendant")
        if pendant:
            ornament = pygame.transform.scale(pendant, (30, 30))
            surface.blit(ornament, ornament.get_rect(topright=(art.right - 3, art.y + 2)))
    return surface


def blit_frame(surf, image, pos):
    if not G.is_canvas(surf):
        surf.blit(image, pos)
        return
    was_pixel = surf.pixel
    try:
        surf.pixel = True
        surf.blit(image, pos)
    finally:
        surf.pixel = was_pixel


def control(surf, rect, style, *, chosen=False, hot=False):
    style.button(surf, rect, "", hover=hot, primary=chosen, glow=False)


def button(surf, rect, label, mouse, style, *, primary=False):
    style.button(surf, rect, label, hover=rect.collidepoint(mouse), primary=primary, glow=primary, size=17)


def banner(surf, rect, label, style, size):
    if style.art("ribbon") is not None:
        style.ribbon(surf, rect, label, size)
    else:
        style.panel(surf, rect, 252, accent=True, cut=7)
        style.text(surf, label, rect.center, size, center=True, title=True)


def paragraph(surf, text, rect, size, color, *, minimum=None, center=False):
    minimum = size if minimum is None else minimum
    for point in range(size, minimum - 1, -1):
        font = T.font(point)
        step = font.get_height() + 2
        lines = T.wrap(text, point, rect.w - 4)
        if len(lines) * step <= rect.h:
            break
    shown = lines[:max(0, rect.h // step)]
    complete = len(shown) == len(lines)
    if not complete and shown:
        last = shown[-1]
        while last and font.size(last + "…")[0] > rect.w:
            last = last[:-1]
        shown[-1] = last.rstrip() + "…"
    for i, line in enumerate(shown):
        y = rect.y + i * step
        pos = (rect.centerx, y + step // 2) if center else (rect.x, y)
        T.text(surf, line, pos, point, color, center=center)
    return rect.y + len(shown) * step, complete


def tooltip(surf, title, text, style, mouse, screen):
    lines = T.wrap(text, 15, 304)
    step = T.font(15).get_height() + 2
    rect = pygame.Rect(mouse[0] + 16, mouse[1] + 16, 336, 47 + len(lines) * step)
    rect.clamp_ip(screen.inflate(-24, -24))
    style.panel(surf, rect, 255, accent=True)
    style.text(surf, title, (rect.x + 15, rect.y + 11), 16, title=True)
    for i, line in enumerate(lines):
        T.text(surf, line, (rect.x + 15, rect.y + 34 + i * step), 15, T.TEXT)
