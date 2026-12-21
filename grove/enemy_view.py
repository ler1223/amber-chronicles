"""Подсветка угроз, предметов и будущих траекторий на поле Рощи."""
import pygame
from ui import projection as P, theme as T
from .opposition import TYPES
from .menagerie import NEW

INK = (37, 22, 32)
FIRE = (255, 119, 63)
COLD = (133, 225, 255)
SUN = (255, 215, 106)
LEAF = (173, 238, 109)
THREAD = (218, 145, 255)
DANGER = (255, 91, 87)
DETAILS = {
    "bomb": "Шаг сдвинет бомбу. Удар взорвёт её на 10 вокруг.",
    "rod": "Шаг или толчок сдвигает громоотвод.",
    "crystal": "Разбей или займи клетку, чтобы получить карту за 0.",
    "loot": "Подбери карту шагом. В этом ходу она бесплатна.",
    "bone": "Разбей или затопчи. Иначе голем вернёт 5 HP.",
    "grave": "Разбей или займи клетку, чтобы сорвать воскрешение.",
    "bud": "Забери шагом 4 HP или враг вылечится на 6.",
    "ice": "Закрывает проход. Разбей ударом.",
    "spore": "Раздави шагом или подожги для взрыва на 7.",
    "banner": "Захвати шагом ради 6 защиты или разбей.",
    "ward": "Встань сюда и забери 6 защиты себе.",
}


def card_warning(o, c):
    if o.eater(c):
        return DANGER, "Пожиратель перехватит заклинание"
    if c is o.ink:
        if o.b.played == 2:
            return LEAF, "Печать писца · двойной розыгрыш"
        return FIRE, "Сыграй третьей для повтора. В руке к концу хода −4 HP"
    if c in o.pair:
        other = next(x for x in o.pair if x is not c)
        return THREAD, "Нить · следом бесплатно сыграется " + other.name
    if c.uid in o.free_cards:
        return COLD, "Возвращена · бесплатно до конца хода"
    if any(o.b.hero.cell in cells for cells in o.watches.values()):
        return DANGER, "Дозор · выстрел за основной розыгрыш с этой клетки"
    u = o.first("banshee")
    if u and getattr(u, "ban", "") == c.d["type"]:
        return FIRE, f"Крик Банши усилится на {3+o.tier}"
    return None, ""


def status(o):
    b = o.b
    for u in b.foes():
        k = u.eid
        if u.ds["stun"]:
            continue
        if k == "banshee" and hasattr(u, "ban"):
            yield f"{TYPES[u.ban]} · крик {u.cry} (+{3+o.tier})"
        elif k == "mirror_knight" and o.last_type:
            yield f"Зеркало · {TYPES[o.last_type]} +{6+2*o.tier} щита"
        elif k == "mana_tick":
            yield f"Перегрузка · {getattr(u, 'charge', 0)}/5"
        elif k == "slag_thief" and getattr(u, "prize", None):
            yield "Украдена · " + u.prize.name
        elif k in ("ice_queen", "ice_witch", "crypt_warden") and o.of("crystal", u):
            yield "Во льду · " + ", ".join(v.payload.name for v in o.of("crystal", u))
        elif k == "spell_eater":
            yield "Поглощение готово" if getattr(u, "hungry", False) else f"В плену · {len(getattr(u, 'meal', []))}"
        elif k == "free_golem":
            yield "Панцирь разбит" if getattr(u, "cracked", False) else "Панцирь · половина урона"
        elif k in ("curse_scribe", "crypt_abbot") and o.ink in b.hand:
            yield o.ink.name + (" · повтор ×2" if b.played == 2 else " · третьей ×2 · в руке −4 HP")
        elif k == "sellsword" and o.counter(u):
            yield "Ответный выпад · 6"
        elif k == "storm_herald" and o.gust:
            yield "Ветер · 2 клетки " + {(1,0):"вправо", (0,1):"вниз", (-1,0):"влево", (0,-1):"вверх"}[o.gust]
    if b.hero.cell in o.mist:
        yield "В тумане · дальность 1"
    if getattr(b.hero, "mist_strike", False):
        yield "Из тумана · +4 к удару"


def hint(s, o):
    b = o.b
    uid = s.sel[0].uid if s.sel else s.hv.hover
    c = next((c for c in b.hand if c.uid == uid), None)
    if c and (not s.sel or s.sel[1] == "main"):
        warning = card_warning(o, c)[1]
        if warning:
            return warning
    v = o.at(s.cell_at(s.mouse))
    if v:
        title = getattr(v.payload, "name", v.name)
        return title + " · " + DETAILS[v.kind]
    return ""


def hints(o, h):
    for u, cells, drift in o.trails:
        if u.alive and cells:
            h.zone(list(cells), COLD if drift else DANGER, 62, 215, 2)
    for zone, color in [(o.mist, (165, 187, 211)), (o.avalanche, COLD),
                        *((cells, DANGER) for cells in o.watches.values())]:
        if zone:
            h.zone(list(zone), color, 75, 186, 2)
    for v in o.of("bomb"):
        h.zone(list(o.b.c.grid.in_radius(v.cell, 1)), FIRE, 48, 194 if v.due == o.b.turn else 110, 2)
    if o.b.turn % 2 == 0:
        for v in o.of("ice"):
            if v.owner.eid == "frost_giant":
                h.zone(list(o.b.c.grid.in_radius(v.cell, 1)), DANGER, 55, 190, 2)
    for u, lines in o.arcs():
        if not u.ds["stun"]:
            for line in lines:
                h.zone(line, COLD, 65, 195, 2)


def thread(s, surf, a, z, color):
    x, y = [s.view.cam(P.cell_screen(p)) for p in (a, z)]
    pygame.draw.line(surf, INK, x, y, 4)
    pygame.draw.line(surf, color, x, y, 2)


def glyph(surf, x, y, k):
    d = pygame.draw
    def line(a, b, color, size=3):
        d.line(surf, color, (x+a[0], y+a[1]), (x+b[0], y+b[1]), size)
    def poly(pts, col):
        pts = [(x+i, y+j) for i,j in pts]
        d.polygon(surf, col, pts)
        d.polygon(surf, INK, pts, 2)
    if k == "bomb":
        line((0,-10),(5,-18),SUN)
        d.circle(surf, FIRE, (x+6,y-19), 4)
        d.circle(surf, INK, (x,y-3), 12)
        d.circle(surf, (116,65,58), (x,y-4), 9)
        d.circle(surf, SUN, (x-4,y-8), 3)
        line((-7,0),(7,0),FIRE)
    elif k in ("ice", "crystal", "rod"):
        if k == "rod":
            line((0,3),(0,-20),INK,6)
            line((0,3),(0,-20),SUN)
            y -= 13
        col = THREAD if k == "crystal" else COLD
        poly([(-10,-5),(0,-20),(10,-5),(0,6)], col)
        line((0,-15),(-5,-6),(255,255,255))
        line((1,-14),(1,0),(90,114,196))
    elif k in ("bud", "spore"):
        line((0,4),(0,-8),INK,6)
        line((0,4),(0,-8),LEAF)
        poly([(-12,-5),(-8,-14),(1,-18),(9,-14),(12,-5)], LEAF if k=="bud" else THREAD)
        d.circle(surf,(255,250,195),(x-3,y-11),3)
    elif k == "bone":
        for i in (-1,1):
            line((-9, -9*i),(9,9*i),INK,7)
            line((-9, -9*i),(9,9*i),(252,229,178),3)
    elif k == "grave":
        poly([(-11,5),(-8,-14),(0,-19),(8,-14),(11,5)], (155,147,166))
        line((0,-13),(0,0),INK)
        line((-5,-9),(5,-9),INK)
    elif k == "loot":
        poly([(-10,6),(-7,-16),(10,-14),(7,8)],SUN)
        line((-4,-8),(5,-7),INK)
        line((-5,-3),(3,-2),INK)
    else:
        line((-6,5),(-6,-21),INK,6)
        line((-6,5),(-6,-21),SUN)
        poly([(-5,-21),(13,-17),(10,-4),(-5,-8)], DANGER if k=="banner" else COLD)


def draw(s, surf, o):
    b = o.b
    if o.chain and o.chain.alive:
        thread(s, surf, b.hero.cell, o.chain.cell, SUN)
    for _, lines in o.arcs():
        for path in lines:
            thread(s, surf, path[0], path[-1], COLD)
    bombs = o.of("bomb")
    for v, z in zip(bombs, bombs[1:]):
        if v.owner is z.owner and o.fused(v.owner):
            thread(s, surf, v.cell, z.cell, FIRE)
    for v in o.pieces:
        x,y = map(round, s.view.cam(P.cell_screen(v.cell)))
        pygame.draw.ellipse(surf, INK, (x-15,y-4,30,11))
        glyph(surf,x,y,v.kind)
        if v.kind in ("spore","bone","grave","bomb","loot","ice"):
            pygame.draw.circle(surf, INK, (x+13,y+1), 9)
            T.text(surf, str(max(1, v.due-b.turn+1)), (x+13,y+1), 13, SUN if v.due>b.turn else FIRE, True, True)
    for u in b.foes():
        if u.eid in NEW:
            x,y = map(round, s.view.cam(s.view.feet_pos(u)))
            glyph(surf, x+19,y-14, {"powder_rat":"bomb","mirror_knight":"crystal","watch_eye":"rod",
                  "curse_scribe":"loot","blood_ghoul":"bone","mana_tick":"spore","spell_eater":"grave",
                  "puppeteer":"banner","mist_keeper":"ward","mimic":"ice"}[u.eid])


def forecast(s, surf, o, fx):
    for line in fx.get("arcs", ()):
        thread(s, surf, line[0], line[-1], LEAF)
    for v in o.pieces:
        dest = fx.get("devices", {}).get(v.id)
        if dest and dest != v.cell:
            thread(s, surf, v.cell, dest, SUN)
            glyph(surf, *map(round, s.view.cam(P.cell_screen(dest))), v.kind)
    if fx.get("hero_loss"):
        x,y = s.view.cam(s.view.feet_pos(o.b.hero))
        T.text(surf, "−"+str(fx["hero_loss"]), (x+24,y-52), 18, DANGER, True, shadow=True)
