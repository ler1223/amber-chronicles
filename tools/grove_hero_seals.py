"""Векторные оттиски печатей Наёмника и Охотницы. Запуск: python -m tools.grove_hero_seals."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg

from deck.seal_art import path
from grove import merc_cards as MC, hunter_cards as HC
from tools.grove_pyro_seals import seal


GLYPHS = ("push", "guard", "pierce", "vuln", "root", "fort")
EXTRA_SCHOOL = {
    "gm_s_token_double": "Стойка", "gm_s_order_charge": "Натиск", "gm_s_series_finish": "Натиск",
    "gm_s_flip_return": "Стойка", "gm_s_veil_shell": "Стойка", "gm_s_veil_hit": "Натиск",
    "gm_s_charge_edge": "Натиск", "gm_s_strength_fury": "Надлом", "gm_s_charge_spark": "Надлом",
}


def main():
    schools = ("Натиск", "Стойка", "Надлом", "Прицел", "Гон", "Засада")
    for module, offset in ((MC, 0), (HC, 3)):
        for i, (key, _data) in enumerate(module.SEALS.items()):
            school = module.SEAL_SCHOOL.get(key) or EXTRA_SCHOOL.get(key, schools[i % len(schools)])
            group = offset + schools.index(school) % 3
            glyph = GLYPHS[group]
            img = seal(group, i, glyph)
            pg.image.save(img, str(path("grove_" + key)))


if __name__ == "__main__":
    main()
