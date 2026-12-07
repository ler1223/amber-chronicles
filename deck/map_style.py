"""Presentation of the chapter atlas, separate from its route graph."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pygame

from . import skin as SK


@dataclass(frozen=True)
class AtlasStyle:
    art: str
    scene: str
    skin: str
    top: tuple
    bottom: tuple
    trim: tuple
    accent: tuple
    paper: tuple

    @property
    def trail(self):
        return self.bottom, SK.mix(self.trim, self.paper, .32), self.accent

    @property
    def node(self):
        return self.bottom, self.top, self.accent

    @property
    def ribbon(self):
        return self.bottom, self.paper, self.bottom


SWAMP = AtlasStyle("swamp", "act_0", "elf", (39, 54, 44), (13, 23, 22), (103, 125, 86),
                   (202, 233, 151), (184, 196, 148))
FORGE = AtlasStyle("forge", "forge_act_0", "pyro", (51, 36, 37), (24, 16, 20), (145, 94, 68),
                   (255, 181, 112), (215, 164, 119))
CRYPT = AtlasStyle("crypt_act_0", "crypt_act_0", "merc", (42, 44, 56), (15, 16, 24), (98, 108, 140),
                   (186, 206, 244), (192, 198, 214))
PASS = AtlasStyle("pass_act_0", "pass_act_0", "hunter", (44, 54, 64), (16, 24, 32), (108, 138, 164),
                  (202, 238, 255), (198, 216, 228))
STEPPE = AtlasStyle("steppe_act_0", "steppe_act_0", "merc", (50, 48, 36), (22, 21, 14), (132, 120, 78),
                    (246, 230, 150), (212, 202, 160))
STYLES = {"swamp": SWAMP, "forge": FORGE, "crypt": CRYPT, "pass": PASS, "steppe": STEPPE}
ART = Path(__file__).resolve().parents[1] / "assets/ui/map"
ART_HD = Path(__file__).resolve().parents[1] / "assets/illustrations/hd"


def for_run(run):
    chapter = run.chapter_at()
    return STYLES.get(chapter[1].get("id"), SWAMP) if chapter else SWAMP


@lru_cache(maxsize=8)
def _source(key):
    path = ART / f"{key}.png"
    if not path.exists():
        path = ART_HD / f"{key}.png"                    # у новых глав — иллюстрация, а не отдельная карта
    return pygame.image.load(path)


@lru_cache(maxsize=8)
def _surroundings(style, size):
    art = pygame.image.load(ART.parents[1] / "illustrations" / "hd" / f"{style.scene}.png")
    zoom = max(size[0] / art.get_width(), size[1] / art.get_height())
    image = pygame.transform.smoothscale(art, tuple(max(n, round(v * zoom)) for v, n in zip(art.get_size(), size)))
    background = pygame.Surface(size)
    background.blit(image, image.get_rect(center=background.get_rect().center))
    shade = SK.vgrad(*size, [(0, (15, 16, 17)), (.13, style.bottom), (.72, style.bottom), (1, (18, 17, 19))],
                     alpha=129)
    background.blit(shade, (0, 0))
    return background


@lru_cache(maxsize=12)
def _landscape(key, size):
    src = _source(key)
    return pygame.transform.smoothscale(src, size)


@lru_cache(maxsize=8)
def scroll_art(style, height):
    """Кусок фона высотой height с сохранением пропорций — для прокрутки карты."""
    src = _source(style.art)
    width = max(1, round(src.get_width() * height / src.get_height()))
    return pygame.transform.smoothscale(src, (width, height))


_BACKDROP_CACHE = {}


def backdrop(surf, style, board):
    native, scale, point = SK.ctx(surf)
    sk = SK.use(style.skin) if style.skin != "elf" else SK.Skin("elf", "grove")
    if getattr(surf, "gpu", False):                               # логический кэш, на GPU — один квад
        lw, lh = surf.LW, surf.LH
        key = ("gpu", style.art, style.skin, lw, lh, tuple(board))
        hit = _BACKDROP_CACHE.get(key)
        if hit is None:
            img = pygame.Surface((lw, lh), pygame.SRCALPHA)
            img.blit(_surroundings(style, (lw, lh)), (0, 0))
            sk.panel(img, board, 250, accent=True)
            inside = board.inflate(-22, -22)
            img.blit(_landscape(style.art, inside.size), inside.topleft)
            for rect, color in ((inside.inflate(6, 6), style.trim), (inside, style.bottom)):
                pygame.draw.rect(img, color, rect, 1)
            if len(_BACKDROP_CACHE) > 6:
                _BACKDROP_CACHE.clear()
            _BACKDROP_CACHE[key] = hit = (img, sk)
        surf.blit(hit[0], (0, 0))
        return hit[1]
    if abs(scale - 1.0) > 1e-6:                                  # масштабированный холст: кэш в нативном размере
        key = ("cpu", style.art, style.skin, native.get_size(), tuple(board), round(scale, 3))
        hit = _BACKDROP_CACHE.get(key)
        if hit is None:
            from . import gfx as G
            img = pygame.Surface(native.get_size(), pygame.SRCALPHA)
            img.blit(_surroundings(style, native.get_size()), (0, 0))
            tmp = G.Canvas(img)
            tmp.set_layout(surf.LW, surf.LH)
            sk.panel(tmp, board, 250, accent=True)
            inside = board.inflate(-22, -22)
            size = (max(1, round(inside.w * scale)), max(1, round(inside.h * scale)))
            x, y = map(round, point(inside.topleft))
            art = pygame.Rect((x, y), size)
            img.blit(_landscape(style.art, size), art)
            for rect, color in ((art.inflate(6, 6), style.trim), (art, style.bottom)):
                pygame.draw.rect(img, color, rect, max(1, round(scale)))
            if len(_BACKDROP_CACHE) > 6:
                _BACKDROP_CACHE.clear()
            _BACKDROP_CACHE[key] = hit = (img, sk)
        native.blit(hit[0], (0, 0))
        return hit[1]
    key = (style.art, style.skin, native.get_size(), tuple(board), round(scale, 3))
    hit = _BACKDROP_CACHE.get(key)
    if hit is None:
        img = pygame.Surface(native.get_size(), pygame.SRCALPHA)
        img.blit(_surroundings(style, native.get_size()), (0, 0))
        sk.panel(img, board, 250, accent=True)
        inside = board.inflate(-22, -22)
        size = (max(1, round(inside.w * scale)), max(1, round(inside.h * scale)))
        x, y = map(round, point(inside.topleft))
        art = pygame.Rect((x, y), size)
        img.blit(_landscape(style.art, size), art)
        outlines = ((art.inflate(6, 6), style.trim), (art, style.bottom))
        for rect, color in outlines:
            pygame.draw.rect(img, color, rect, max(1, round(scale)))
        if len(_BACKDROP_CACHE) > 6:
            _BACKDROP_CACHE.clear()
        _BACKDROP_CACHE[key] = hit = (img, sk)
    native.blit(hit[0], (0, 0))
    return hit[1]


def button(surf, sk, rect, text, mouse, *, primary=False):
    sk.button(surf, rect, text, rect.collidepoint(mouse), primary=primary, size=16 if rect.h > 30 else 13,
              glow=False)
