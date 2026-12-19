"""Пиксельное оформление карт «Спуска» с объёмом (prompts_expedition.md, DC2; tools/import_card_art.py).

Лицо карты 512×768 собирается из слоёв на разной глубине — при наклоне (мышь над картой, тянут, просмотр
по Shift) они сдвигаются по-разному, как будто смотришь в окно:
  картинка (DC1) — глубже окна, сдвигается против наклона; поверх неё — блик стекла;
  основа: плашки текста и простого, тень окна, рамка по типу карты (атака / умение / сила / реакция);
  содержимое: имя на ленте, теги со значками, текст, простое вверх ногами, цена в гнезде, флажок бога;
  накладки (уголки, навершие, кольцо цены, планка) — ближе, сдвигаются по наклону.
Без наклона лицо кэшируется целиком; с наклоном собирается из готовых слоёв (дёшево).
"""
import json
import math
import os
import re
from collections import OrderedDict
from functools import lru_cache

import pygame

from ui import theme as T

from . import gfx as G
from . import model as M
from . import seal_art

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "assets", "cards")
FW, FH = 512, 768
PAD = 22                      # запас картинки за краем окна (для сдвига)
DEPTH_ART = (-16, -12)        # сдвиг картинки при наклоне 1.0 (x, y)
DEPTH_NEAR = (8, 6)           # сдвиг накладок
INK = (52, 32, 16)            # чернила на пергаменте ленты
TAG_TEXT = (214, 230, 255)
ALT_TEXT = (226, 246, 222)
RULE_TEXT = (236, 228, 212)
PARTY_FRAMES = {"merc", "hunter", "elf"}
_img = {}
_layers = OrderedDict()
_faces = OrderedDict()
_meta = None


_available = None
grove_frames = False


def available():
    global _available
    if _available is None:                               # файлы рамок не меняются во время игры — не проверяем их 40 раз в кадр
        _available = (os.path.exists(os.path.join(DIR, "frames.json"))
                      and os.path.exists(os.path.join(DIR, "frame_attack.png")))
    return _available


def meta():
    global _meta
    if _meta is None:
        with open(os.path.join(DIR, "frames.json"), encoding="utf-8") as f:
            _meta = json.load(f)["frames"]
    return _meta


def clean_matte(surface):
    """Удалить примесь фона на полупрозрачном контуре до масштабирования."""
    import numpy as np
    alpha = pygame.surfarray.array_alpha(surface)
    x, y = np.nonzero((alpha > 0) & (alpha < 255))
    pixels = pygame.surfarray.pixels3d(surface)
    rgb = pixels[x, y].astype(np.int16)
    spill = np.minimum(rgb[:, 0], rgb[:, 2]) - rgb[:, 1]
    keep = spill > 24
    rgb[keep, 0] -= spill[keep]
    rgb[keep, 2] -= spill[keep]
    pixels[x, y] = rgb
    del pixels


def img(*path):
    key = path
    if key not in _img:
        p = os.path.join(DIR, *path)
        try:
            _img[key] = pygame.image.load(p).convert_alpha() if pygame.display.get_surface() else pygame.image.load(p)
            if (grove_frames and _img[key].get_masks()[3] and
                    (path[0].startswith(("frame_", "back_")) or path[0] in ("parts", "party"))):
                clean_matte(_img[key])
        except (pygame.error, FileNotFoundError):
            _img[key] = None
    return _img[key]


def icon(name, size):
    key = ("icon", name, size)
    if key not in _img:
        src = img("icons", f"{name}.png")
        if src is None:
            _img[key] = None
        else:
            w, h = src.get_size()
            k = size / max(w, h)
            # Значки 16×16 нарисованы по пиксельной сетке.
            scale = pygame.transform.scale if w == h == 16 else pygame.transform.smoothscale
            _img[key] = scale(src, (max(1, round(w * k)), max(1, round(h * k))))
    return _img[key]


def tag_color(tag):
    if tag == "Фея":
        return (170, 235, 180)
    if tag in ("Чары",):
        return (175, 180, 200)
    if tag in M.TAG_ARCHETYPE or tag in ("Растение", "Зверь"):
        return (255, 214, 120)
    if tag in M.TAG_PROPERTY:
        return (130, 190, 255)
    return (130, 190, 255)


def tag_icon(tag, size):
    """Значок тега: готовый из assets, иначе простая векторная эмблема."""
    got = icon(tag, size)
    if got is not None:
        return got
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size / 2
    r = size * 0.38
    col = tag_color(tag)
    if tag == "Связь":
        pygame.draw.circle(surf, col, (int(c - r * 0.38), int(c)), max(1, int(r * 0.52)), 2)
        pygame.draw.circle(surf, col, (int(c + r * 0.38), int(c)), max(1, int(r * 0.52)), 2)
    elif tag == "Комбо":
        pygame.draw.lines(surf, col, False, [(c - r, c), (c - r * 0.2, c + r * 0.6), (c + r * 0.6, c - r * 0.6)], 2)
        pygame.draw.lines(surf, col, False, [(c - r * 0.6, c + r * 0.2), (c + r * 0.2, c + r * 0.8), (c + r, c - r * 0.4)], 2)
    elif tag == "Область":
        for k in (0.35, 0.65, 0.95):
            pygame.draw.circle(surf, col, (int(c), int(c)), max(1, int(r * k)), 2)
    elif tag == "Чары":
        pts = []
        for i in range(8):
            a = -math.pi / 2 + i * math.pi / 4
            rr = r if i % 2 == 0 else max(1, r * 0.38)
            pts.append((c + math.cos(a) * rr, c + math.sin(a) * rr))
        pygame.draw.polygon(surf, col, pts)
    elif tag == "Фея":
        pygame.draw.ellipse(surf, col, (c - r * 1.1, c - r * 0.55, r * 0.8, r * 0.6), 1)
        pygame.draw.ellipse(surf, col, (c + r * 0.3, c - r * 0.55, r * 0.8, r * 0.6), 1)
        pygame.draw.circle(surf, col, (int(c), int(c)), max(1, int(r * 0.38)))
    elif tag == "Растение":
        pts = [(c, c - r), (c + r * 0.55, c - r * 0.1), (c + r * 0.3, c + r * 0.7),
               (c, c + r), (c - r * 0.3, c + r * 0.7), (c - r * 0.55, c - r * 0.1)]
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.line(surf, (20, 30, 18), (c, c - r * 0.7), (c, c + r * 0.8), 1)
    elif tag == "Зверь":
        pygame.draw.circle(surf, col, (int(c), int(c + r * 0.25)), max(1, int(r * 0.45)))
        for dx, dy in ((-0.55, -0.35), (-0.2, -0.7), (0.2, -0.7), (0.55, -0.35)):
            pygame.draw.circle(surf, col, (int(c + r * dx), int(c + r * dy)), max(1, int(r * 0.18)))
    elif tag == "Прививка":
        pygame.draw.line(surf, col, (c, c + r), (c, c - r * 0.2), 2)
        pygame.draw.polygon(surf, col, [(c, c - r * 0.1), (c + r * 0.7, c - r * 0.7), (c + r * 0.3, c + r * 0.2)])
        pygame.draw.polygon(surf, col, [(c, c - r * 0.1), (c - r * 0.7, c - r * 0.7), (c - r * 0.3, c + r * 0.2)])
    elif tag == "Тишина":
        pygame.draw.circle(surf, col, (int(c), int(c)), max(1, int(r * 0.8)), 2)
        pygame.draw.circle(surf, (0, 0, 0, 0), (int(c + r * 0.35), int(c - r * 0.3)), max(1, int(r * 0.72)))
    elif tag == "Сборка":
        for dx, dy in ((-0.45, -0.25), (0.05, -0.5), (0.35, 0.15)):
            pygame.draw.rect(surf, col, (c + r * dx, c + r * dy, r * 0.55, r * 0.55), 2)
    elif tag == "Сохранение":
        pygame.draw.rect(surf, col, (c - r * 0.55, c - r * 0.7, r * 1.1, r * 1.4), 2, border_radius=2)
        pygame.draw.line(surf, col, (c - r * 0.3, c), (c + r * 0.35, c), 2)
        pygame.draw.lines(surf, col, False, [(c + r * 0.05, c - r * 0.3), (c + r * 0.35, c), (c + r * 0.05, c + r * 0.3)], 2)
    elif tag == "Изгнание":
        pygame.draw.polygon(surf, col, [(c, c - r), (c + r * 0.65, c + r * 0.7), (c, c + r * 0.25), (c - r * 0.65, c + r * 0.7)], 2)
    elif tag in ("Сила", "Постоянство"):
        pygame.draw.line(surf, col, (c, c + r), (c, c - r), 2)
        pygame.draw.lines(surf, col, False, [(c - r * 0.5, c - r * 0.2), (c, c - r), (c + r * 0.5, c - r * 0.2)], 2)
    elif tag == "Поле":
        pygame.draw.circle(surf, col, (int(c), int(c)), max(1, int(r * 0.85)), 2)
        pygame.draw.circle(surf, col, (int(c), int(c)), max(1, int(r * 0.2)))
    elif tag == "Создание":
        star(surf, (c, c), r * 0.8, col)
    elif tag == "Наведение":
        pygame.draw.circle(surf, col, (int(c), int(c)), max(1, int(r * 0.7)), 2)
        pygame.draw.line(surf, col, (c - r, c), (c + r, c), 1)
        pygame.draw.line(surf, col, (c, c - r), (c, c + r), 1)
    elif tag == "Инициация":
        pygame.draw.polygon(surf, col, [(c - r * 0.2, c - r), (c + r * 0.5, c - r * 0.1), (c + r * 0.05, c - r * 0.1),
                                        (c + r * 0.2, c + r), (c - r * 0.55, c + r * 0.05), (c - r * 0.1, c + r * 0.05)])
    elif tag == "Мимолётная":
        pygame.draw.polygon(surf, col, [(c - r * 0.6, c - r * 0.8), (c + r * 0.6, c - r * 0.8),
                                        (c - r * 0.35, c), (c + r * 0.6, c + r * 0.8), (c - r * 0.6, c + r * 0.8),
                                        (c + r * 0.35, c)], 2)
    elif tag == "Дробление":
        pygame.draw.rect(surf, col, (c - r * 0.7, c - r * 0.8, r * 1.4, r * 1.6), 2, border_radius=2)
        pygame.draw.lines(surf, col, False, [(c, c - r * 0.8), (c - r * 0.2, c), (c + r * 0.3, c + r * 0.2), (c, c + r * 0.8)], 2)
    elif tag == "Финал":
        pygame.draw.line(surf, col, (c - r * 0.5, c - r * 0.9), (c - r * 0.5, c + r * 0.9), 2)
        pygame.draw.polygon(surf, col, [(c - r * 0.5, c - r * 0.8), (c + r * 0.7, c - r * 0.5), (c - r * 0.5, c - r * 0.1)])
    elif tag == "Благословение":
        pygame.draw.circle(surf, col, (int(c), int(c)), max(1, int(r * 0.45)))
        for i in range(8):
            a = i * math.pi / 4
            pygame.draw.line(surf, col, (c + math.cos(a) * r * 0.65, c + math.sin(a) * r * 0.65),
                             (c + math.cos(a) * r, c + math.sin(a) * r), 1)
    else:
        pygame.draw.circle(surf, col, (int(c), int(c)), max(1, int(r * 0.45)))
    return surf


def star(surf, center, r, col):
    c = center
    pts = []
    for i in range(8):
        a = -math.pi / 2 + i * math.pi / 4
        rr = r if i % 2 == 0 else max(1, r * 0.38)
        pts.append((c[0] + math.cos(a) * rr, c[1] + math.sin(a) * rr))
    pygame.draw.polygon(surf, col, pts)


def kind(card):
    d = card.d
    if d.get("react"):
        return "reaction"
    return d["type"] if d["type"] in ("attack", "skill", "power") else "skill"


@lru_cache(maxsize=1)
def _party_layouts():
    with open(os.path.join(DIR, "party", "layouts.json"), encoding="utf-8") as f:
        return json.load(f)


def _party_variant(owner, has_alt):
    return owner + ("_dual" if has_alt else "_single")


def face_layout(card):
    owner = card.party_owner
    if owner in PARTY_FRAMES:
        from .cardface import has_alt
        variant = _party_variant(owner, has_alt(card))
        return _party_layouts()[variant]
    return meta()[kind(card)]


def back(hero):
    """Рубашка героя; у эльфа пока общая лесная (back_hunter)."""
    return img(f"back_{hero}.png") or img("back_hunter.png")


# ---------- слои по типу карты (кэш) ----------

def _fit(src, rect):
    return pygame.transform.smoothscale(src, (rect.w, rect.h))


MAIN_ONLY_FOOTER_Y = FH - 24


def _main_extension(m):
    return MAIN_ONLY_FOOTER_Y - (m["alt"][1] - 12)


def _text_rect(m, has_alt):
    text = pygame.Rect(m["text"])
    if not has_alt and m["alt"] is not None:
        text.h += _main_extension(m)
    return text


def _alt_body(rect):
    return pygame.Rect(12, 18, rect.w - 24, rect.h - 20)


def _clip_party_corners(surface, owner):
    if owner not in PARTY_FRAMES:
        return
    size = surface.get_size()
    key = ("party_mask", owner, size)
    if key not in _layers:
        mask = img("party", owner + "_single.png").copy()
        mask.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGB_MAX)
        # Only the outer corners constrain artwork, highlights and dimming.
        mask.fill("white", (36, 0, FW - 72, FH))
        mask.fill("white", (0, 36, FW, FH - 72))
        _layers[key] = pygame.transform.smoothscale(mask, size)
    surface.blit(_layers[key], (0, 0), special_flags=pygame.BLEND_RGBA_MIN)


def _main_only_frame(frame, m):
    """Удлиняет прямую часть окна текста, сдвигая его скос и бороздку к нижней кромке."""
    text = pygame.Rect(m["text"])
    top = text.top + 24
    bottom = text.bottom - 32
    extension = _main_extension(m)
    divider = MAIN_ONLY_FOOTER_Y - extension
    middle = frame.subsurface((0, top, FW, bottom - top))
    s = pygame.Surface((FW, FH), pygame.SRCALPHA)
    s.blit(frame, (0, 0), (0, 0, FW, top))
    s.blit(pygame.transform.scale(middle, (FW, middle.get_height() + extension)), (0, top))
    s.blit(frame, (0, bottom + extension), (0, bottom, FW, divider - bottom))
    s.blit(frame, (0, MAIN_ONLY_FOOTER_Y), (0, MAIN_ONLY_FOOTER_Y, FW, FH - MAIN_ONLY_FOOTER_Y))
    return s


def base_layer(t, has_alt=True, owner=None):
    """Плашки, тень окна, рамка."""
    if owner in PARTY_FRAMES:
        return img("party", _party_variant(owner, has_alt) + ".png")
    key = ("base", t, has_alt, owner)
    if key in _layers:
        return _layers[key]
    m = meta()[t]
    s = pygame.Surface((FW, FH), pygame.SRCALPHA)
    win = pygame.Rect(m["window"])
    plates = [("text", _text_rect(m, has_alt).inflate(14, 14))]
    if has_alt:
        plates.append(("alt", pygame.Rect(m["alt"]).inflate(12, 12)))
    for name, r in plates:
        p = img("ui", f"{name}.png")
        if p is not None:
            s.blit(_fit(p, r), r.topleft)
        else:
            pygame.draw.rect(s, (24, 22, 28), r)
    for k in range(18):                                   # тень окна — картинка «глубже» рамки
        a = int(150 * (1 - k / 18) ** 2)
        pygame.draw.rect(s, (0, 0, 0, a), win.inflate(-2 * k, -2 * k), 1)
    frame = img(f"frame_{t}.png")
    s.blit(frame if has_alt else _main_only_frame(frame, m), (0, 0))
    _layers[key] = s
    return s


def near_layer(t, owner=None, has_alt=True):
    """Накладки: уголки, навершие, кольцо цены, планка — ближе к глазу."""
    key = ("near", t, owner, has_alt)
    if key in _layers:
        return _layers[key]
    m = meta()[t]
    s = pygame.Surface((FW, FH), pygame.SRCALPHA)
    crest = img("parts", f"{t}_crest.png")
    if owner in PARTY_FRAMES:
        relief = img("party", owner + "_relief.png")
        offset = 91 if owner == "hunter" and not has_alt else 0
        s.blit(relief, (0, offset))
        if crest is not None:
            crest = pygame.transform.smoothscale_by(crest, 82 / crest.get_width())
            s.blit(crest, crest.get_rect(midtop=(FW // 2, 2)))
        _layers[key] = s
        return s
    corner = img("parts", f"{t}_corner.png")
    if corner is not None:
        cw, ch = corner.get_size()
        e = 4
        s.blit(pygame.transform.flip(corner, True, False), (FW - cw - e, e))
        s.blit(pygame.transform.flip(corner, False, True), (e, FH - ch - e))
        s.blit(pygame.transform.flip(corner, True, True), (FW - cw - e, FH - ch - e))
    if crest is not None:
        s.blit(crest, (FW // 2 - crest.get_width() // 2, 2))
    bar = img("parts", f"{t}_bar.png")
    if bar is not None:
        s.blit(bar, (FW // 2 - bar.get_width() // 2, FH - bar.get_height() - 4))
    ring = img("parts", f"{t}_ring.png")
    cx, cy, r = m["socket"]
    if ring is not None:
        d = int(r * 2 + 22)
        s.blit(pygame.transform.smoothscale(ring, (d, d)), (cx - d // 2, cy - d // 2))
    _layers[key] = s
    return s


def glare():
    """Блик стекла: мягкая диагональная полоса (складывается со светом)."""
    key = ("glare",)
    if key not in _layers:
        s = pygame.Surface((FW * 2, FH), pygame.SRCALPHA)
        for x in range(FW * 2):
            d = abs(x - FW) / 140
            a = int(46 * max(0.0, 1 - d * d))
            if a:
                pygame.draw.line(s, (a, a, a), (x, 0), (x - FH * 0.35, FH))
        _layers[key] = s
    return _layers[key]


# ---------- карта ----------

def art_layer(card, lit=()):
    m = face_layout(card)
    win = pygame.Rect(m["window"])
    size = (win.w + 2 * PAD, win.h + 2 * PAD)
    from .cardface import illustration
    fusion = card.d.get("fusion") or {}
    ills = [x for x in (fusion.get("ills") or []) if x]
    if len(ills) >= 2:
        left = illustration(ills[0], size)
        right = illustration(ills[1], size)
        pic = pygame.Surface(size, pygame.SRCALPHA)
        half = size[0] // 2
        if left is not None:
            pic.blit(left, (0, 0), pygame.Rect(0, 0, half, size[1]))
        if right is not None:
            pic.blit(right, (half, 0), pygame.Rect(size[0] - half, 0, half, size[1]))
        pygame.draw.line(pic, (238, 194, 120), (half - 1, 0), (half - 1, size[1]), 2)
        return pic
    from .cardface import active_illustration
    spec = active_illustration(card, lit)
    pic = illustration(spec, size) if spec else None
    if pic is None:
        pic = pygame.Surface(size)
        pic.fill((30, 26, 24))
    return pic


def _text_fit(s, size, width, height):
    """Кегль заголовка по ширине и высоте ленты."""
    from .cardface import title_font

    while size > 14:
        font = title_font(size)
        if font.size(s)[0] <= width and font.render(s, True, INK).get_bounding_rect().height <= height:
            break
        size -= 1
    return size


def _fits(rich, measure, txt, rect, size, sc):
    """Высота текста (логическая) — в том кегле, каким он будет написан (на холсте лица — ×sc): переносы
    совпадают с настоящими, текст не вылезает за плашку."""
    if sc == 1.0:
        return rich(measure, txt, rect, size, (0, 0, 0))
    return rich(measure, txt, pygame.Rect(0, 0, round(rect.w * sc), round(rect.h * sc)),
                max(6, round(size * sc)), (0, 0, 0)) / sc


_clip_cache = {}


def compact_rules(text):
    """Сокращаем только отображение. Числа и разметку прогноза сохраняем."""
    if not grove_frames:
        return text
    for full, short in (
        ("Когда ты убиваешь врага, эта карта возвращается в руку.", "Убийство → вернуть в руку."),
        ("За карту, наложившую Кровотечение, +1 фаза до конца боя. Предел 6.",
         "+1 фаза за карту с *Кровотечением* (до 6 за бой)."),
        ("Выберите {2} другие карты в руке. Свяжи две карты. Раз за ход розыгрыш одной вызывает другую из руки, колоды или сброса. Сила 50% +5% за фею, до 100%.",
         "Свяжи 2 другие карты в руке. Раз в ход одна играет вторую из руки, колоды или сброса. 50% силы +5% за фею (до 100%)."),
        ("Ближайший зверь атакует цель (+1 урона за 2 феи). Тишина: все звери. Нет зверей — призови волка на ход.",
         "Удар ближайшего зверя (+1 за 2 феи). Нет зверя — волк на ход.\n*Тишина*: бьют все."),
        ("Следующая атака по вам промахивается.", "*Уворот* {1}."),
        ("*При* *смене* *цели*:", "*Смена цели*:"),
        ("ещё {+", "{+"), ("Наложить *", "*"), ("наложить *", "*"),
        ("До конца боя. ", "На бой. "),
    ):
        text = text.replace(full, short)
    text = re.sub(r"Подойти к врагу на (\{\d+\}), затем:", r"Подход \1.", text)
    text = re.sub(r"[Вв]зять (\{\d+\}) карт(?:у|ы)?\b", r"*Добор* \1", text)
    text = re.sub(r"[Нн]анести (@?\{[+\d]+\}) урона\b", r"Урон \1", text)
    text = re.sub(r"[Пп]олучить (\{\d+\}) \*защиты\*", r"*Защита* \1", text)
    return text


def text_clipped(card, main_ok=True, alt_ok=True, hot=False, heat=None, lit=()):
    """Не обрежется ли основной текст карты на лице даже минимальным кеглем."""
    if not available() or card.levels:
        return False
    from .cardface import title_style

    lit = frozenset(lit or ())
    key = (title_style(), card.party_owner, card.cid, id(card.d), tuple(card.picks), card.uses, card.ready, card.insight_misses,
           main_ok, alt_ok, card.lvl, card.spirit_rank, lit,
           card.divine["id"] if card.divine else None, getattr(card, "seal", None),
           repr(card.alt_up), card.preview_key())
    if key in _clip_cache:
        return _clip_cache[key]
    from . import model as M
    from .cardface import _MEASURE, rich
    d = card.d
    m = face_layout(card)
    from .cardface import has_alt as card_has_alt
    has_alt = card_has_alt(card)
    inner = _text_rect(m, has_alt).inflate(-44, -14)
    extra = M.card_extras(d, lit, card.tags)
    preview = card.preview or {}
    txt = "\n".join(p for p in (
        M.phrase(d["main"], d.get("exhaust"), lit, preview=preview.get("main"), tags=card.tags), extra) if p).strip()
    size = 38
    txt = compact_rules(txt)
    while size > 14 and _fits(rich, _MEASURE, txt, inner, size, 1.0) > inner.h:
        size -= 1
    result = _fits(rich, _MEASURE, txt, inner, size, 1.0) > inner.h
    if not result and has_alt:
        alt = pygame.Rect(m["alt"])
        ar = _alt_body(alt)
        atxt = compact_rules(M.phrase(d["alt"], preview=preview.get("alt")))
        asize = 28
        while asize > 14 and _fits(rich, _MEASURE, atxt, ar, asize, 1.0) > ar.h:
            asize -= 1
        result = _fits(rich, _MEASURE, atxt, ar, asize, 1.0) > ar.h
    if len(_clip_cache) > 200:
        _clip_cache.clear()
    _clip_cache[key] = result
    return result


def _lab(s, make, size, text, color, center=None, topleft=None, shadow=None, offs=((2, 2),)):
    """Надпись на лице: на холсте лица (gfx.FaceCanvas) — сразу кеглем ×S, чётко. Возвращает логический rect."""
    sc = s.S if G.is_canvas(s) else 1.0
    tgt = s.native if G.is_canvas(s) else s
    f = make(max(6, round(size * sc)))
    a = f.render(text, True, color)
    r = a.get_rect()
    if center is not None:
        r.center = (round(center[0] * sc), round(center[1] * sc))
    else:
        r.topleft = (round(topleft[0] * sc), round(topleft[1] * sc))
    if shadow is not None:
        sh = f.render(text, True, shadow)
        for dx, dy in offs:
            tgt.blit(sh, r.move(round(dx * sc), round(dy * sc)))
    tgt.blit(a, r)
    return pygame.Rect(round(r.x / sc), round(r.y / sc), round(r.w / sc), round(r.h / sc))


def _shadowed(surf, font, s, color, center, shadow=(0, 0, 0)):
    a = font.render(s, True, color)
    sh = font.render(s, True, shadow)
    r = a.get_rect(center=center)
    for dx, dy in ((2, 2), (-1, 1), (1, -1)):
        surf.blit(sh, r.move(dx, dy))
    surf.blit(a, r)
    return r


def content_layer(card, main_ok, alt_ok, hot, heat, lit, S=1.0, inverted=False):
    """Имя, теги, текст, простое, цена, дар, прозрение — на плоскости рамки. Возвращает (слой, места слов).
    S ≠ 1 — слой сразу в размере FW·S × FH·S, текст — кеглем ×S (карта в руке и в окне осмотра читается чётко,
    а не уменьшается из большого лица); места слов — только при S = 1."""
    if S != 1.0:
        layer = pygame.Surface((round(FW * S), round(FH * S)), pygame.SRCALPHA)
        fc = G.FaceCanvas(layer, FW, FH)
        with G.native(fc):
            _content_draw(fc, card, main_ok, alt_ok, hot, heat, lit, inverted)
        return layer, []
    s = pygame.Surface((FW, FH), pygame.SRCALPHA)
    return s, _content_draw(s, card, main_ok, alt_ok, hot, heat, lit, inverted)


def _content_draw(s, card, main_ok, alt_ok, hot, heat, lit, inverted):
    from .cardface import _levels, cost_visible, font, rich, title_font
    boxes = []
    t = kind(card)
    m = face_layout(card)
    d = card.d
    canvas = G.is_canvas(s)
    sc = s.S if canvas else 1.0
    from .cardface import has_alt as card_has_alt
    has_alt = card_has_alt(card)
    text = _text_rect(m, has_alt)
    # имя — на ленте
    ban = pygame.Rect(m["banner"]) if m.get("banner") else pygame.Rect(40, m["window"][1] + m["window"][3], 432, 40)
    size = _text_fit(card.name, 40, int(ban.w * 0.7), max(12, ban.h - 8))
    _lab(s, title_font, size, card.name, (240, 222, 180), center=(ban.centerx, ban.centery + 2))
    _lab(s, title_font, size, card.name, INK, center=ban.center)
    # теги: гербы школ/типов, до двух крупных тегов, правила — отдельно
    tags = [t for t in card.tags if t]
    crest, chips, hidden, rules = M.tag_roles(tags)
    ex = M.exhaust_limit(M.card_rules(d))
    rule_items = []
    if "Неактивируемая" in rules:
        rule_items.append(("status", "Неактивируемая"))
    if ex and ex > 1:
        rule_items.append(("rule", f"{ex}×"))
    if crest or chips or hidden or rule_items:
        labels = getattr(s, "S", 1.0) >= 0.45
        f = font(20, True) if labels else None
        chip_h = 30

        def chip_w(tag):
            return 28 + f.size(tag.upper())[0] + 22 if labels else 36

        def total_w(with_labels):
            parts = [30] * len(crest) + [36 if not with_labels else 0 for _ in chips]
            if with_labels:
                parts += [28 + f.size(t.upper())[0] + 22 for t in chips]
            if hidden:
                parts.append(36)
            parts += [36] * len(rule_items)
            return sum(parts) + 8 * max(0, len(parts) - 1)

        if labels and total_w(True) > FW - 46:
            labels = False
            f = None
        total = total_w(labels)
        x = FW // 2 - total // 2
        y = m["tags_y"] - chip_h // 2
        for tag in crest:
            r = pygame.Rect(x, y, 30, chip_h)
            pygame.draw.rect(s, (24, 21, 18), r, border_radius=7)
            s.blit(tag_icon(tag, 18), (x + 6, y + 6))
            boxes.append((r, tag, "g"))
            x += 30 + 8
        for tag in chips:
            w = chip_w(tag)
            r = pygame.Rect(x, y, w, chip_h)
            col = tag_color(tag)
            pygame.draw.rect(s, (28, 24, 26), r, border_radius=7)
            pygame.draw.rect(s, col, r, 2, border_radius=7)
            pygame.draw.rect(s, col, (r.x + 1, r.y + 4, 3, r.h - 8), border_radius=2)
            if labels:
                s.blit(tag_icon(tag, 18), (r.x + 8, r.centery - 9))
                _lab(s, lambda z: font(z, True), 20, tag.upper(), (246, 249, 255),
                     topleft=(r.x + 30, r.centery - 11), shadow=(0, 0, 0))
            else:
                s.blit(tag_icon(tag, 22), (r.centerx - 11, r.centery - 11))
            boxes.append((r, tag, "g"))
            x += w + 8
        if hidden:
            r = pygame.Rect(x, y, 36, chip_h)
            pygame.draw.rect(s, (24, 21, 18), r, border_radius=7)
            _lab(s, lambda z: font(z, True), 14, f"+{len(hidden)}", (170, 165, 175),
                 center=r.center)
            x += 44
        for rtype, label in rule_items:
            r = pygame.Rect(x, y, 36, chip_h)
            pygame.draw.rect(s, (32, 25, 38), r, border_radius=7)
            pygame.draw.rect(s, (205, 155, 255), r, 2, border_radius=7)
            if rtype == "status":
                s.blit(tag_icon("Неактивируемая", 20), (r.centerx - 10, r.centery - 10))
                boxes.append((r, "Неактивируемая", "k"))
            else:
                _lab(s, lambda z: font(z, True), 15, label, (225, 190, 255), center=r.center)
                boxes.append((r, "Изгнание 2", "k"))
            x += 44
    # основной текст
    react = bool(d.get("react"))
    extra = M.card_extras(d, lit, card.tags)
    inner = text.inflate(-44, -14)                               # с запасом от рамки плашки
    if card.levels:
        bottom = inner.bottom - (30 if extra else 0)
        _levels(s, card, pygame.Rect(inner.x, inner.y, inner.w, bottom - inner.y), heat, lit, k=1.85, boxes=boxes)
        if extra:
            rich(s, extra, pygame.Rect(inner.x, bottom, inner.w, 30), 21, (220, 210, 190), boxes=boxes)
    else:
        txt = "\n".join(p for p in (
            M.phrase(d["main"], d.get("exhaust"), lit, preview=(card.preview or {}).get("main"), tags=card.tags),
            extra) if p).strip()
        size = 38
        from .cardface import _MEASURE
        txt = compact_rules(txt)
        while size > 14 and _fits(rich, _MEASURE, txt, inner, size, sc) > inner.h:
            size -= 1
        rich(s, txt, inner, size, RULE_TEXT, dim=not main_ok and not react, boxes=boxes, clip=True)
    # простое — вверх ногами
    if has_alt:
        alt = pygame.Rect(m["alt"])
        if canvas:
            strip_px = pygame.Surface((round(alt.w * sc), round(alt.h * sc)), pygame.SRCALPHA)
            strip = G.FaceCanvas(strip_px, alt.w, alt.h)
        else:
            strip = strip_px = pygame.Surface(alt.size, pygame.SRCALPHA)
        alt_boxes = []
        col = (190, 255, 190) if alt_ok else (150, 160, 150)
        label = "ПРОСТО · 0 · МАСТЕР" if card.alt_up is not None else "ПРОСТО · 0"
        _lab(strip, lambda z: font(z, True), 15, label, col, topleft=(14, 2), shadow=(0, 0, 0))
        txt = compact_rules(M.phrase(d["alt"], preview=(card.preview or {}).get("alt")))
        ar = _alt_body(alt)
        size = 28
        from .cardface import _MEASURE
        while size > 14 and _fits(rich, _MEASURE, txt, ar, size, sc) > ar.h:
            size -= 1
        rich(strip, txt, ar, size, ALT_TEXT, dim=not alt_ok, boxes=alt_boxes, clip=True)
        if canvas:
            s.native.blit(pygame.transform.rotate(strip_px, 180) if inverted else strip_px, (round(alt.x * sc), round(alt.y * sc)))
        else:
            s.blit(pygame.transform.rotate(strip, 180) if inverted else strip, alt.topleft)
        for r, w, st in alt_boxes:                                 # места слов — тоже перевёрнуты
            pos = (alt.right - r.right, alt.bottom - r.bottom) if inverted else (alt.x + r.x, alt.y + r.y)
            boxes.append((pygame.Rect(pos, r.size), w, st))
    # цена — в гнезде; у неактивируемых карт кристалла и цифры нет
    cx, cy, rr = m["socket"]
    if cost_visible(card):
        ic = icon("react" if react else "heat" if card.uses_heat else "energy", int(rr * 2.1))
        if ic is not None:
            if not main_ok and not react:
                ic = ic.copy()
                ic.fill((120, 120, 120, 255), special_flags=pygame.BLEND_RGBA_MULT)
            s.blit(ic, ic.get_rect(center=(cx, cy)))
        if not react:
            # Цена: белая цифра с толстым тёмным контуром — читается и на светлом, и на тёмном гнезде.
            _lab(s, lambda z: font(z, True), 50, str(card.cost_label), (255, 255, 255) if main_ok else (215, 205, 190),
                 center=(cx, cy + 2), shadow=(8, 5, 3),
                 offs=((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, -2), (-2, 2), (2, 2)))
    if d["main"].get("seal") and "seal" not in lit:                        # Печать: закрыта
        ch = icon("seal", 40)
        if ch is not None:
            s.blit(ch, (cx + rr - 14, cy + rr - 18))
    if card.seal:                                             # печать карты: крупная восковая накладка
        wax = seal_art.badge(card.seal, 120, seal_art.tilt(card.seal, card.uid, card.cid))
        if wax is not None:
            win = pygame.Rect(m["window"])
            s.blit(wax, wax.get_rect(center=(win.right - 62, win.centery + 8)))
    # прозрения и дар
    for k in range(card.tier):
        st = icon("insight", 34)
        if st is not None:
            s.blit(st, (m["window"][0] + m["window"][2] - 40 - k * 30, m["window"][1] + 8))
    if card.rarity:                                      # редкость: цветные точки на кромке рисунка
        col = M.CARD_RARITY_COLOR.get(card.rarity, (220, 220, 220))
        for k in range(card.rarity):
            pygame.draw.circle(s, (18, 12, 8), (m["window"][0] + 16 + k * 14,
                                                m["window"][1] + m["window"][3] - 12), 6)
            pygame.draw.circle(s, col, (m["window"][0] + 16 + k * 14,
                                        m["window"][1] + m["window"][3] - 12), 4)
    if card.divine:
        pen = icon(f"god_{card.divine['id']}", 64)
        if pen is not None:
            s.blit(pen, (cx - pen.get_width() // 2, cy + rr + 8))
    g = card.growth_next()
    if g:
        if card.insight_misses or card.insight_ready():
            label = "Готово" if card.insight_ready() else f"{card.insight_misses}/{M.INSIGHT_PITY}"
            win = pygame.Rect(m["window"])
            plaque = pygame.Rect(win.right - 102, win.bottom - 42, 94, 34)
            pygame.draw.rect(s, T.PANEL_DARK, plaque, border_radius=5)
            _lab(s, lambda z: font(z, True), 24, label, T.AMBER, center=plaque.center)
        k = card.insight_progress()
        groove_y = m["groove_y"] + text.h - m["text"][3]
        bar = pygame.Rect(text.x + 24, groove_y - 3, text.w - 48, 6)
        if k:
            fill = img("ui", "fill.png")
            w = max(6, int(bar.w * k))
            if fill is not None:
                s.blit(pygame.transform.smoothscale(fill, (w, bar.h + 2)), (bar.x, bar.y - 1))
            else:
                pygame.draw.rect(s, (240, 190, 70), (bar.x, bar.y, w, bar.h))
    # состояние: условие выполнено, выбор, недоступна
    body = pygame.Rect(0, 0, FW, FH).inflate(-6, -6)
    if hot and not grove_frames:
        pygame.draw.rect(s, T.SELECT, body, 6, border_radius=34)
    return boxes


def _content(card, ck, main_ok, alt_ok, hot, heat, lit, S=1.0, inverted=False):
    key = ("content", S, inverted) + ck
    got = _layers.get(key)
    if got is None:
        got = content_layer(card, main_ok, alt_ok, hot, heat, lit, S, inverted)
        _layers[key] = got
        if len(_layers) > 300:
            _layers.popitem(last=False)
    else:
        _layers.move_to_end(key)
    return got


def level_pips(card):
    """Кружки уровней Пиромантки на лице карты (координаты лица FW×FH): [(уровень, центр, радиус)]."""
    lv = card.levels
    if not lv:
        return []
    m = face_layout(card)
    inner = pygame.Rect(m["text"]).inflate(-44, -14)             # как в _content_draw → cardface._levels(k=1.85)
    k = 1.85
    gap = round(30 * k)
    n = len(lv)
    x0 = inner.centerx - (n - 1) * gap / 2
    cy = inner.y + round(2 * k)
    return [(i, (x0 + i * gap, cy), round(10 * k * 1.3)) for i in range(n)]


def word_boxes(card, main_ok=True, alt_ok=True, hot=False, heat=None, lit=()):
    """Где на лице 512×768 стоят выделенные слова: [(rect, слово, стиль)] — для наведения в режиме чтения."""
    from .cardface import title_style

    lit = frozenset(lit or ())
    ck = (title_style(), card.party_owner, card.cid, id(card.d), tuple(card.picks), card.uses, card.ready, card.insight_misses, main_ok, alt_ok, hot, card.lvl,
          card.spirit_rank, heat, lit,
          card.divine["id"] if card.divine else None, getattr(card, "seal", None),
          card.uid if card.seal else 0,
          repr(card.alt_up), card.preview_key())
    return _content(card, ck, main_ok, alt_ok, hot, heat, lit)[1]


def compose(card, main_ok=True, alt_ok=True, hot=False, heat=None, lit=(), tilt=None, width=None, _under=False, inverted=False):
    """Лицо 512×768 (или шириной width пикселей: рамки и рисунок уменьшаются, текст пишется сразу в этом
    размере — читается). tilt (x, y) в −1…1 — наклон: слои сдвигаются по глубине."""
    from .cardface import has_alt, title_style

    lit = frozenset(lit or ())
    tx, ty = tilt or (0.0, 0.0)
    ox, oy = round(tx * 4) / 4, round(ty * 4) / 4                 # шаг наклона — для кэша
    S = round(width / FW, 3) if width and abs(width - FW) > 2 else 1.0
    # _under — отдельный слой: иначе готовое лицо с текстом может подменить «рамку без текста» и текст удвоится.
    owner = getattr(card, "party_owner", None)
    key = (title_style(), owner, card.cid, id(card.d), tuple(card.picks), card.uses, card.ready, card.insight_misses, main_ok, alt_ok, hot, card.lvl,
           card.spirit_rank, heat, lit,
           card.divine["id"] if card.divine else None, getattr(card, "seal", None),
           card.uid if card.seal else 0,
           repr(card.alt_up), card.preview_key(), ox, oy, S, _under, inverted)
    if key in _faces:
        _faces.move_to_end(key)
        return _faces[key]
    t = kind(card)
    m = face_layout(card)
    ck = key[:-5]
    split = has_alt(card)
    if S != 1.0:                                                  # под размер на экране
        W, H = round(FW * S), round(FH * S)
        under = compose(card, main_ok, alt_ok, False, heat, lit, tilt, None, _under=True)
        s = pygame.transform.smoothscale(under, (W, H))
        s.blit(_content(card, ck, main_ok, alt_ok, hot, heat, lit, S, inverted)[0], (0, 0))
        nk = ("near_s", t, owner, split, W)
        if nk not in _layers:
            _layers[nk] = pygame.transform.smoothscale(near_layer(t, owner, split), (W, H))
        s.blit(_layers[nk], (round(ox * DEPTH_NEAR[0] * S), round(oy * DEPTH_NEAR[1] * S)))
        if not main_ok and not alt_ok and not card.d.get("react"):
            dim = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.rect(dim, (0, 0, 0, 80), dim.get_rect(), border_radius=round(36 * S))
            s.blit(dim, (0, 0))
        _clip_party_corners(s, owner)
        _faces[key] = s
        if len(_faces) > 160:
            _faces.popitem(last=False)
        return s
    s = pygame.Surface((FW, FH), pygame.SRCALPHA)
    win = pygame.Rect(m["window"])
    aperture = win.inflate(8, 8)
    s.set_clip(aperture)
    art = art_layer(card, lit)
    origin = win.inflate(2 * PAD, 2 * PAD)
    s.blit(art, (origin.x + round(ox * DEPTH_ART[0]), origin.y + round(oy * DEPTH_ART[1])))
    if ox or oy:                                                  # блик стекла ходит по наклону
        s.blit(glare(), (round(-FW * 0.5 + ox * 220), 0), special_flags=pygame.BLEND_RGB_ADD)
    s.set_clip(None)
    body = base_layer(t, split, owner)
    s.blit(body, (0, 0))
    if _under:                                                    # только рисунок и рамка — текст ляжет поверх
        _clip_party_corners(s, owner)
        return s
    s.blit(_content(card, ck, main_ok, alt_ok, hot, heat, lit, inverted=inverted)[0], (0, 0))
    s.blit(near_layer(t, owner, split), (round(ox * DEPTH_NEAR[0]), round(oy * DEPTH_NEAR[1])))
    if not main_ok and not alt_ok and not card.d.get("react"):
        dim = pygame.Surface((FW, FH), pygame.SRCALPHA)
        pygame.draw.rect(dim, (0, 0, 0, 80), dim.get_rect(), border_radius=36)
        s.blit(dim, (0, 0))
    _clip_party_corners(s, owner)
    _faces[key] = s
    if len(_faces) > 160:
        _faces.popitem(last=False)
    return s
