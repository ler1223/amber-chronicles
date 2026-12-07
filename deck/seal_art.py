"""Иконки печатей карт из `assets/seals`."""
import zlib
from pathlib import Path

import pygame

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "assets" / "seals"
_cache = {}


def path(seal_id):
    return DIR / f"{seal_id}.png"


def icon(seal_id, size):
    """Квадратная иконка печати; None, если файла нет."""
    key = (seal_id, size)
    if key not in _cache:
        p = path(seal_id)
        if not p.exists():
            _cache[key] = None
        else:
            src = pygame.image.load(str(p))
            try:
                src = src.convert_alpha()
            except pygame.error:                      # без видеоповерхности (тесты, загрузка данных)
                pass
            if src.get_size() != (size, size):
                src = pygame.transform.smoothscale(src, (size, size))
            _cache[key] = src
    return _cache[key]


def tilt(seal_id, uid=0, cid=""):
    """Стабильный случайный наклон печати в градусах: −30…+30."""
    seed = zlib.crc32(f"{uid}:{cid}:{seal_id}".encode("utf-8"))
    return seed % 61 - 30


def badge(seal_id, size, angle=0):
    """Иконка печати, повёрнутая вокруг центра."""
    base = icon(seal_id, size)
    if base is None or not angle:
        return base
    key = ("badge", seal_id, size, angle)
    if key not in _cache:
        _cache[key] = pygame.transform.rotozoom(base, angle, 1.0)
    return _cache[key]
