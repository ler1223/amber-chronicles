"""Standalone visual prototype for elf card tags. Does not touch game files."""
import copy
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import pygame

pygame.init()
pygame.display.set_mode((1, 1))

from deck import cardart, cardface as CF, model as M

RUN = M.Run(seed=1, hero="elf")

BG = (17, 16, 20)
PANEL = (26, 23, 28)
PANEL2 = (32, 28, 33)
INK = (238, 232, 220)
DIM = (170, 165, 175)
GOLD = (255, 214, 120)
BLUE = (130, 190, 255)
GREEN = (160, 235, 175)
PURPLE = (205, 155, 255)
MUTED = (155, 162, 180)

ARCH = {"Связь", "Растение", "Зверь", "Прививка", "Тишина", "Сборка"}
PROP = {"Защита", "Область", "Шаг", "Комбо", "Ловушка", "Сохранение", "Изгнание", "Сила", "Клич",
        "Наведение", "Инициация", "Мимолётная", "Поле", "Удар", "Дробление", "Финал", "Благословение"}
SCHOOL = {"Чары", "Фея"}


def color_for(tag):
    if tag in ARCH:
        return GOLD
    if tag in PROP:
        return BLUE
    if tag in SCHOOL:
        return MUTED
    return PURPLE


def draw_icon(surf, tag, center, r):
    x, y = center
    col = color_for(tag)
    if tag in ("Защита", "Ловушка", "Шаг", "Клич", "Удар"):
        ic = cardart.icon(tag, int(r * 2.1))
        if ic is not None:
            surf.blit(ic, ic.get_rect(center=center))
            return
    if tag == "Связь":
        pygame.draw.circle(surf, col, (int(x - r * 0.35), int(y)), max(1, int(r * 0.55)), 2)
        pygame.draw.circle(surf, col, (int(x + r * 0.35), int(y)), max(1, int(r * 0.55)), 2)
    elif tag == "Комбо":
        pygame.draw.lines(surf, col, False, [(x - r, y), (x - r * 0.2, y + r * 0.6), (x + r * 0.6, y - r * 0.6)], 3)
        pygame.draw.lines(surf, col, False, [(x - r * 0.6, y + r * 0.2), (x + r * 0.2, y + r * 0.8), (x + r, y - r * 0.4)], 3)
    elif tag == "Область":
        for rr in (r * 0.35, r * 0.65, r * 0.95):
            pygame.draw.circle(surf, col, center, max(1, int(rr)), 2)
    elif tag == "Чары":
        pts = []
        for i in range(8):
            a = -math.pi / 2 + i * math.pi / 4
            rr = r if i % 2 == 0 else max(1, r * 0.38)
            pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
        pygame.draw.polygon(surf, col, pts)
    elif tag == "Фея":
        pygame.draw.ellipse(surf, col, (x - r * 1.1, y - r * 0.55, r * 0.8, r * 0.6), 2)
        pygame.draw.ellipse(surf, col, (x + r * 0.3, y - r * 0.55, r * 0.8, r * 0.6), 2)
        pygame.draw.circle(surf, col, center, max(1, int(r * 0.42)))
    elif tag == "Растение":
        pts = [(x, y - r), (x + r * 0.55, y - r * 0.1), (x + r * 0.3, y + r * 0.7),
               (x, y + r), (x - r * 0.3, y + r * 0.7), (x - r * 0.55, y - r * 0.1)]
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.line(surf, (20, 30, 18), (x, y - r * 0.7), (x, y + r * 0.8), 1)
    elif tag == "Прививка":
        pygame.draw.line(surf, col, (x, y + r), (x, y - r * 0.2), 2)
        pygame.draw.polygon(surf, col, [(x, y - r * 0.1), (x + r * 0.7, y - r * 0.7), (x + r * 0.3, y + r * 0.2)])
        pygame.draw.polygon(surf, col, [(x, y - r * 0.1), (x - r * 0.7, y - r * 0.7), (x - r * 0.3, y + r * 0.2)])
    elif tag == "Неактивируемая":
        pygame.draw.rect(surf, col, (x - r * 0.65, y - r * 0.1, r * 1.3, r), 2, border_radius=2)
        pygame.draw.arc(surf, col, (x - r * 0.45, y - r * 0.7, r * 0.9, r * 0.9), 0, math.pi, 2)
    else:
        pygame.draw.circle(surf, col, center, max(1, int(r * 0.45)))


class NoTagsCard(M.Card):
    @property
    def tag_ids(self):
        return frozenset()

    @property
    def tags(self):
        return []


def proto_face(cid):
    d = copy.deepcopy(RUN.defs[cid])
    d["tags"] = []
    defs = dict(RUN.defs)
    defs[cid + "__proto"] = d
    return NoTagsCard(cid + "__proto", defs)


def chip(surf, tag, x, y, h, labels=True, scale=1.0):
    f = CF.font(int(20 * scale), True)
    label = tag.upper()
    tw = f.size(label)[0]
    icon_r = int(8 * scale)
    if labels:
        w = int(28 * scale + tw + 22 * scale)
    else:
        w = int(38 * scale)
    r = pygame.Rect(int(x), int(y), w, int(h))
    pygame.draw.rect(surf, (28, 24, 26), r, border_radius=7)
    pygame.draw.rect(surf, color_for(tag), r, 2, border_radius=7)
    pygame.draw.rect(surf, color_for(tag), (r.x + 1, r.y + 4, 3, r.h - 8), border_radius=2)
    if labels:
        draw_icon(surf, tag, (r.x + int(14 * scale), r.centery), icon_r)
        img = f.render(label, True, (246, 249, 255))
        surf.blit(img, (r.x + int(27 * scale), r.centery - img.get_height() // 2))
    else:
        draw_icon(surf, tag, r.center, int(12 * scale))
    return r


def make_proto(cid, crests, chips, text, labels=True, status=None, rule=None):
    card = proto_face(cid)
    img = cardart.compose(card, True, True, False, None, frozenset(), None, None).copy()
    meta = cardart.meta()[cardart.kind(card)]
    # text plate: cover the generated text, keep the outer frame
    tr = pygame.Rect(meta["text"])
    pygame.draw.rect(img, (26, 22, 18), tr.inflate(-6, -6), border_radius=8)
    pygame.draw.rect(img, (74, 58, 40), tr.inflate(-4, -4), 1, border_radius=9)
    # custom text, a little smaller if it is long
    size = 22
    while size > 16 and CF.rich(CF._MEASURE, text, tr.inflate(-22, -16), size, (0, 0, 0)) > tr.h - 12:
        size -= 1
    CF.rich(img, text, tr.inflate(-16, -10), size, (236, 228, 212), clip=True)

    # tag row on the engraved bar
    row_h = 32
    y = meta["tags_y"] - row_h // 2
    groups = []
    for tag in crests:
        groups.append((tag, "crest"))
    for tag in chips:
        groups.append((tag, "chip"))
    if status:
        groups.append((status, "status"))
    if rule:
        groups.append((rule, "rule"))
    f = CF.font(20, True)
    widths = []
    for tag, kind in groups:
        if kind == "crest":
            widths.append(30)
        elif kind == "chip":
            widths.append(28 + f.size(tag.upper())[0] + 22)
        else:
            widths.append(42)
    total = sum(widths) + 8 * max(0, len(groups) - 1)
    x = 512 // 2 - total // 2
    for (tag, kind), w in zip(groups, widths):
        if kind == "crest":
            rr = pygame.Rect(x, y, w, row_h)
            pygame.draw.rect(img, (24, 21, 18), rr, border_radius=7)
            draw_icon(img, tag, rr.center, 8)
        elif kind == "chip":
            chip(img, tag, x, y, row_h, labels=labels)
        elif kind == "status":
            rr = pygame.Rect(x, y, w, row_h)
            pygame.draw.rect(img, (24, 21, 18), rr, border_radius=7)
            draw_icon(img, tag, rr.center, 9)
        else:
            rr = pygame.Rect(x, y, w, row_h)
            pygame.draw.rect(img, (24, 21, 18), rr, border_radius=7)
            icon_r = 8
            draw_icon(img, "Изгнание", rr.center, icon_r)
            f2 = CF.font(13, True)
            t2 = f2.render(rule, True, PURPLE)
            img.blit(t2, (rr.centerx + 2, rr.centery - t2.get_height() // 2))
        x += w + 8
    return img


def scale(img, w):
    return pygame.transform.smoothscale(img, (w, round(768 * w / 512)))


def text(surf, s, pos, size, color=INK, bold=False, center=False, right=False):
    f = CF.font(size, bold)
    img = f.render(s, True, color)
    r = img.get_rect()
    if center:
        r.center = pos
    elif right:
        r.topright = pos
    else:
        r.topleft = pos
    surf.blit(img, r)
    return r


def panel(surf, r, fill=PANEL, border=(70, 58, 68), accent=None):
    pygame.draw.rect(surf, fill, r, border_radius=14)
    pygame.draw.rect(surf, border, r, 2, border_radius=14)
    if accent:
        pygame.draw.rect(surf, accent, (r.x, r.y + 14, 4, r.h - 28), border_radius=2)


# ---- content ----
CURRENT = [
    ("e_twin_stars", "Парные звёзды"),
    ("e_constellation", "Созвездие"),
    ("e_thorn_graft", "Терновая прививка"),
]

PROTO = {
    "e_twin_stars": dict(
        crests=["Чары"], chips=["Связь", "Комбо"], text=
        "Получить ^+1. Взять {1} карту. За каждые {4} фей: ^+1.\n"
        "Ещё одна в руке: получить ^+2."),
    "e_constellation": dict(
        crests=["Чары"], chips=["Связь", "Область"], text=
        "Радиус {1} (порог — {2}), дальность {5}: {6} урона. За фею: {+1} урона.\n"
        "Ещё одна в руке: ещё {+3} урона.\n"
        "*Усиление*: сжечь ^-3: +3 урона/фея."),
    "e_thorn_graft": dict(
        crests=["Фея", "Растение"], chips=["Прививка", "Ловушка"], text=
        "Прикрепить к карте в руке. После основной: 6 урона (+1 за фею и рост), корни 1.\n"
        "Порог {6}: корни врагам рядом.\n"
        "*Усиление*: сжечь ^-1: +1 рост/фея.\n"
        "*Изгнание 2*."),
    "e_sleeping_bud": dict(
        crests=["Фея", "Растение"], chips=[], status="Неактивируемая", text=
        "Когда созревает: +2 феи (+1 за каждые 4).\n"
        "*Порог* {6}: срабатывает дважды."),
    "e_twoleaf": dict(
        crests=["Чары", "Фея"], chips=[], rule="2×", text=
        "Получить ^+2. Взять {1} карту. За каждые {4} фей: ^+1.\n"
        "*Повтор* {6}: взять {1} карту.\n"
        "*Изгнание 2*."),
}

# ---- canvas ----
W, H = 1980, 1500
surf = pygame.Surface((W, H))
surf.fill(BG)

# subtle background bands
pygame.draw.rect(surf, (22, 20, 25), (0, 0, W, 100))
pygame.draw.rect(surf, (22, 20, 25), (0, 650, W, 60))
pygame.draw.line(surf, (60, 50, 60), (0, 100), (W, 100), 1)

text(surf, "ТЕГИ КАРТ ЭЛЬФА", (50, 22), 42, GOLD, True)
text(surf, "Прототип оформления · основная игра не изменена", (52, 72), 19, DIM)

text(surf, "СРАВНЕНИЕ", (50, 112), 22, INK, True)
text(surf, "слева — как сейчас · справа — предложение", (210, 116), 16, DIM)

col_x = [40, 670, 1300]
cur512 = prop512 = None
twin_cur = twin_prop = None
for i, (cid, name) in enumerate(CURRENT):
    x = col_x[i]
    text(surf, name, (x, 155), 22, INK, True)
    # current
    cur512 = cardart.compose(M.Card(cid, RUN.defs), True, True, False, None, frozenset(), None, None)
    cur = scale(cur512, 280)
    surf.blit(cur, (x, 190))
    text(surf, "СЕЙЧАС", (x + 6, 610), 14, DIM, True)
    text(surf, ", ".join(RUN.defs[cid].get("tags", [])), (x, 628), 14, DIM)
    if cid == "e_twin_stars":
        text(surf, "3 тега · кегль падает до 13", (x, 646), 12, (220, 150, 130))
    # proposed
    p = PROTO[cid]
    prop512 = make_proto(cid, **p)
    prop = scale(prop512, 280)
    if cid == "e_twin_stars":
        twin_cur, twin_prop = cur512, prop512
    surf.blit(prop, (x + 300, 190))
    text(surf, "ПРЕДЛАГАЮ", (x + 306, 610), 14, GOLD, True)
    if cid == "e_twin_stars":
        note = "герб школы + 2 тега"
    elif cid == "e_constellation":
        note = "Область и Связь — тегами, не словами"
    else:
        note = "4 тега → 2 тега + 2 герба"
    text(surf, note, (x + 306, 628), 14, GREEN)
    if cid == "e_twin_stars":
        text(surf, "2 тега · 20 px + иконки", (x + 306, 646), 12, (150, 230, 170))

# hand row
text(surf, "В РУКЕ (184 px): только иконки", (50, 690), 22, INK, True)
text(surf, "полные названия — в подсказке и Inspector", (430, 694), 16, DIM)
hand_ids = ["e_twin_stars", "e_thorn_graft", "e_sleeping_bud", "e_twoleaf"]
for i, cid in enumerate(hand_ids):
    p = PROTO[cid]
    img = make_proto(cid, p["crests"], p["chips"], p["text"], labels=False,
                     status=p.get("status"), rule=p.get("rule"))
    img = scale(img, 184)
    x = 50 + i * 210
    surf.blit(img, (x, 730))
    text(surf, RUN.defs[cid]["name"], (x, 1020), 14, DIM, True)

# close-up of the tag row
cr = pygame.Rect(40, 1080, 860, 300)
panel(surf, cr, PANEL2, (80, 66, 76), GOLD)
text(surf, "ТЕГИ КРУПНО", (cr.x + 24, cr.y + 16), 24, GOLD, True)
text(surf, "одна и та же карта, без уменьшения", (cr.x + 24, cr.y + 48), 14, DIM)
crop = (30, 430, 452, 44)
cur_tag = pygame.transform.smoothscale(twin_cur.subsurface(pygame.Rect(crop)), (800, 78))
prop_tag = pygame.transform.smoothscale(twin_prop.subsurface(pygame.Rect(crop)), (800, 78))
y = cr.y + 72
text(surf, "СЕЙЧАС · 3 тега, кегль 13", (cr.x + 24, y), 14, (220, 150, 130), True)
surf.blit(cur_tag, (cr.x + 24, y + 20))
y += 104
text(surf, "ПРЕДЛАГАЮ · 2 тега, кегль 20 + герб", (cr.x + 24, y), 14, GREEN, True)
surf.blit(prop_tag, (cr.x + 24, y + 20))
text(surf, "в руке: 7,2 px — или только иконки 28 px", (cr.x + 24, cr.bottom - 30), 13, DIM)

# legend
lr = pygame.Rect(930, 690, 1000, 760)
panel(surf, lr, PANEL2, (80, 66, 76), GOLD)
text(surf, "СЛОИ ТЕГОВ", (lr.x + 26, lr.y + 20), 26, GOLD, True)

rows = [
    ("Герб школы", ["Чары", "Фея"], "без подписи, у имени", MUTED),
    ("Архетип", ["Связь", "Растение", "Зверь", "Прививка"], "золотой, максимум 2", GOLD),
    ("Свойство", ["Защита", "Область", "Шаг", "Комбо", "Ловушка"], "синий, иконка + слово", BLUE),
    ("Правило", ["Изгнание 2", "Неактивируемая"], "замок/2×, не текстовый тег", PURPLE),
]
y = lr.y + 70
for title, tags, desc, col in rows:
    text(surf, title, (lr.x + 26, y), 19, col, True)
    x = lr.x + 170
    for tag in tags:
        rr = pygame.Rect(x, y - 3, 32, 30)
        pygame.draw.rect(surf, (24, 21, 18), rr, border_radius=7)
        draw_icon(surf, tag if tag not in ("Изгнание 2",) else "Изгнание", rr.center, 9)
        x += 38
    text(surf, desc, (lr.x + 26, y + 30), 15, DIM)
    y += 62

text(surf, "ПРАВИЛА", (lr.x + 26, y + 4), 24, INK, True)
rules = [
    "Не больше 2 текстовых тегов на лице.",
    "Кегль тега 20 px вместо 13: не сжимать, а скрывать лишнее.",
    "Иконка + подпись; в руке — только иконки.",
    "Лишние теги — «+N» и Inspector.",
    "Тег и текст не повторяют друг друга.",
]
y += 42
for s in rules:
    pygame.draw.circle(surf, GOLD, (lr.x + 34, y + 8), 3)
    text(surf, s, (lr.x + 48, y), 16, INK)
    y += 27

text(surf, "ТЕКСТ БЕЗ ДУБЛЕЙ", (lr.x + 26, y + 14), 24, INK, True)
examples = [
    ("Защита", "Получить 6.", "вместо «Получить 6 защиты»"),
    ("Область", "Радиус 1: 6 урона.", "вместо «Область радиус 1»"),
    ("Связь", "Ещё одна в руке: +2.", "вместо «Ещё одна Связь в руке»"),
    ("Изгнание 2", "Только строка правил.", "не тег на ленте"),
]
y += 52
for tag, good, old in examples:
    rr = pygame.Rect(lr.x + 26, y - 3, 32, 30)
    pygame.draw.rect(surf, (24, 21, 18), rr, border_radius=7)
    draw_icon(surf, tag if tag != "Изгнание 2" else "Изгнание", rr.center, 9)
    text(surf, good, (lr.x + 70, y), 16, GREEN)
    text(surf, old, (lr.x + 360, y + 1), 14, DIM)
    y += 36

text(surf, "Цель: тег читается в руке, а описание не тратит строки на повтор.",
     (lr.x + 26, lr.bottom - 38), 15, DIM)

pygame.draw.line(surf, (60, 50, 60), (40, 1430), (W - 40, 1430), 1)
text(surf, "Прототип: docs/prototype · код игры не изменялся", (50, 1440), 14, DIM)

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "elf_tags_prototype.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
pygame.image.save(surf, out)
print("saved", out)
