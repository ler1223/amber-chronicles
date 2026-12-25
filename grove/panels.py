"""Лунная роща: оформление наград, списка вылазок и осмотра карт."""
from dataclasses import dataclass, replace
from functools import lru_cache
from math import ceil

import pygame

from deck import cardface as CF, gfx as G, model as M, seal_art
from deck.screens.rendering import Inspector, dim, wide_layout
from ui import illustrations, theme as T
from .run import SEALS
from .roster import SIGILS
from .imprints import RESONANCES, TAGS, SIGN_ART
from . import pyro_cards

GREEN = (165, 221, 193)
PAPER = (244, 237, 211)
DIM = (179, 196, 184)
GOLD = (218, 183, 118)
INK = (17, 33, 32)
ICONS = {key: f"grove_{key}" for key in SEALS}
ICONS.update(pyro_cards.ICONS)
ICONS.update(SIGN_ART)
ICONS.update({
    "gm_s_standard": "grove_hero_merc", "gm_s_vow": "grove_hero_smith",
    "gm_s_gorge": "grove_hero_blood", "gm_s_clamp": "grove_hero_empty",
    "gm_s_wedge": "grove_hero_walk", "gm_s_circle": "grove_hero_alone",
    "gh_s_feather": "grove_hero_hunter", "gh_s_mire": "grove_hero_chaos",
    "gh_s_scent": "grove_hero_pyro", "gh_s_wire": "grove_hero_weave",
    "gh_s_flush": "grove_hero_elf", "gh_s_hide": "grove_hero_plenty",
})


def ease_scroll(current, target, dt, rate=18.0):
    """Плавное приближение прокрутки к цели; общий шаг для всех списков Рощи."""
    delta = target - current
    if abs(delta) <= 0.35:
        return target
    return current + delta * min(1.0, dt * rate)


def compact_surface(surf):
    """Окно меньше 1280×800: физические пиксели шрифта мельче, поэтому подписи слегка крупнее."""
    return G.is_canvas(surf) and surf.native.get_width() < 1100


def seal_kind(key):
    return "Печать"


def pixel_target(surf, rect):
    """Геометрия указателя остаётся логической, иллюстрация рисуется сразу в пикселях окна."""
    return (surf.native, surf.rect(rect)) if G.is_canvas(surf) else (surf, rect)


def card_grid(cards, area, max_width=158):
    """Вся колода помещается в область, последняя строка выравнивается по центру."""
    if not cards:
        return []
    gap = 10
    def width(cols):
        rows = ceil(len(cards)/cols)
        row_height = (area.h-(rows-1)*gap)//rows
        return min((area.w-(cols-1)*gap)//cols, int(row_height/1.5))
    cols = max(range(1, len(cards)+1), key=width)
    w = min(max_width, width(cols))
    h = round(w*1.5)
    rows = ceil(len(cards) / cols)
    top = area.y + max(0, (area.h - (rows*h + (rows-1)*gap)) // 2)
    result = []
    for i, card in enumerate(cards):
        row, col = divmod(i, cols)
        count = min(cols, len(cards)-row*cols)
        x = area.centerx-(count*w+(count-1)*gap)//2+col*(w+gap)
        result.append((pygame.Rect(x, top+row*(h+gap), w, h), card))
    return result


def draw_seal(surf, key, center, size, angle=0, count=0, alpha=255):
    rect = pygame.Rect(0, 0, size, size)
    rect.center = center
    target, dest = pixel_target(surf, rect)
    badge = seal_art.badge(ICONS.get(key, "grove_"+key), dest.w, angle)
    if badge:
        if alpha < 255:
            badge = badge.copy()
            badge.set_alpha(alpha)
        target.blit(badge, badge.get_rect(center=dest.center))
        if count:
            _draw_count_bubble(target, dest.center, dest.w, count)


def _count_bubble_text(count):
    return f"×{int(count)}"


def _draw_count_bubble(target, center, size, count):
    """Маленький тёмный жетон с числом стаков поверх иконки печати."""
    count = int(count)
    if count <= 0:
        return
    img = CF.font(max(9, round(size * .34)), True).render(_count_bubble_text(count), True, (255, 243, 205))
    pad_x, pad_y = max(3, round(size * .10)), max(1, round(size * .05))
    rect = pygame.Rect(0, 0, img.get_width() + pad_x * 2, img.get_height() + pad_y * 2)
    rect.center = (round(center[0] + size * .30), round(center[1] + size * .30))
    rect.clamp_ip(target.get_rect())
    pygame.draw.rect(target, (15, 10, 7), rect.inflate(3, 3), border_radius=rect.h // 2 + 1)
    pygame.draw.rect(target, (225, 177, 86), rect.inflate(3, 3), 1, border_radius=rect.h // 2 + 1)
    target.blit(img, img.get_rect(center=rect.center))


def _seal_pair(item):
    if isinstance(item, (tuple, list)):
        key = item[0]
        count = int(item[1]) if len(item) > 1 and item[1] else 0
    elif isinstance(item, dict):
        key, count = item.get("key"), 0
    else:
        key, count = item, 0
    return key, count


def seal_marks(journey, card, marks=None, battle=None):
    """Пары (ключ печати, стаки) для штампов и лиц карт."""
    if marks is None:
        marks = [m.get("key") for m in journey.slots(card)] if journey is not None and card is not None else ()
    out = []
    for item in marks:
        if isinstance(item, (tuple, list)):
            key, count = _seal_pair(item)
        else:
            key = item.get("key") if isinstance(item, dict) else item
            count = journey.seal_stacks(card, key, battle) if journey is not None and card is not None else 0
        out.append((key, int(count or 0)))
    return tuple(out)


def seal_effect_notes(journey, card, key, *, mark=None, partner=None, battle=None):
    """Текущие эффекты печати: стаки, партнёр, выданные/скопированные теги."""
    notes = []
    if partner is None and mark is not None and journey is not None:
        partner = journey.card_by_uid(mark.get("partner"))
    if partner is not None:
        label = journey.card_label(partner) if journey is not None else partner.name
        notes.append("Партнёр — " + label + ".")
    if journey is not None and card is not None:
        n = journey.seal_stacks(card, key, battle)
        if n:
            if key == "veteran":
                notes.append(f"Стаки: {n} · +{n} урона до конца похода.")
            elif key == "devour":
                notes.append(f"Стаки: {n} · +{2 * n} урона до конца похода.")
            elif key == "catalyst":
                notes.append(f"Стаки: {n} · +{25 * n}% урона и защиты.")
            elif key == "sprouting":
                notes.append(f"Рост: {n}/3 · +{25 * n}% урона и защиты.")
            elif key == "eternal":
                notes.append(f"Ходов в руке: {n} · +{20 * n}% урона и защиты.")
            elif key == "charge":
                notes.append(f"Зарядов: {n} · +{n} урона к следующему розыгрышу.")
        if key == "memory":
            saved = int(journey.prop_data(card).get("memory", 0) or 0)
            if saved:
                notes.append(f"Сохранено: +{saved} урона.")
    granted = [M.tag_label(t) for t in TAGS.get(key, ())]
    if granted:
        notes.append("Даёт теги: " + ", ".join(dict.fromkeys(granted)) + ".")
    if key == "prism" and partner is not None:
        copied = [M.tag_label(t) for t in partner.tag_ids
                  if t not in M.RULE_TAGS and t not in ("unique", "unactivatable")]
        copied = list(dict.fromkeys(copied))
        if copied:
            notes.append("Копирует теги партнёра: " + ", ".join(copied) + ".")
    return notes


def scene_battle(game):
    return getattr(getattr(game, "scene", None), "b", None)


def draw_art_slice(surf, rect, card):
    """Узнаваемый фрагмент иллюстрации карты для компактных колонок и списков."""
    spec = card.d.get("ill")
    target, dest = pixel_target(surf, rect)
    img = CF.illustration(spec, dest.size) if spec else None
    if img is not None:
        target.blit(img, dest)
    else:
        draw_face(surf, rect, card)
    pygame.draw.rect(surf, (12, 9, 7), rect, 1, border_radius=4)


def stamped(image, seals):
    # На лицах карт в руке и колоде — только значки печатей; число стаков
    # остаётся в осмотре по Shift (GroveInspector / SealInspector).
    return _stamped(image, tuple(_seal_pair(item)[0] for item in seals))


@lru_cache(maxsize=128)
def _stamped(image, seals):
    out = image.copy()
    w, h = image.get_size()
    step = min(.28,.65/max(1,len(seals)-1))
    for i, key in enumerate(seals):
        bs = max(5, round(w * min(.29, step * 1.35)))
        badge = seal_art.badge(ICONS[key], bs, -14 + 28 * (i % 2))
        if badge:
            center = (round(w * (.81 - step * i)), round(h * .39))
            out.blit(badge, badge.get_rect(center=center))
    return out


def draw_face(surf, rect, card, marks=(), *, opacity=255, journey=None, battle=None):
    target, dest = pixel_target(surf, rect)
    face = CF.face(card, width=dest.w)
    if abs(face.get_width() - dest.w) > 1:
        face = pygame.transform.smoothscale(face, dest.size)
    if marks:
        face = stamped(face, marks)
    if opacity < 255:
        face = face.copy()
        face.set_alpha(opacity)
    target.blit(face, face.get_rect(center=dest.center))


def wrap_text(surf, text, size, width, bold=False):
    if G.is_canvas(surf) and not surf.identity:
        # T.text сохраняет минимум 12 физических пикселей на компактных экранах.
        return T.wrap(text, max(min(size, 12), round(size*surf.S)), max(1, int(width*surf.S)), bold)
    return T.wrap(text, size, width, bold)


def lines(surf, text, x, y, width, size=17, color=DIM, bold=False, bottom=None):
    wrapped = [line for p in text.splitlines() for line in wrap_text(surf, p, size, width, bold)]
    for i, line in enumerate(wrapped):
        if bottom and i+1 < len(wrapped) and y+2*(size+6) > bottom:
            T.text(surf, "Подробнее — Shift", (x,y), size, GREEN)
            return y+size+6
        T.text(surf, line, (x, y), size, color, bold)
        y += size + 6
    return y


def frame(surf, rect):
    T.frame(surf, rect, 242, accent=(103, 105, 84), fill=INK, corners=False, radius=8)


def button(surf, rect, text, hot=False, *, on=True, size=17):
    T.frame(surf, rect, 250, accent=GOLD if hot and on else (100, 113, 95),
            fill=(48, 69, 59) if hot and on else (28, 44, 41), corners=False, radius=5)
    T.text(surf, text, rect.center, size, PAPER if on else DIM, True, center=True)


def draw_backdrop(surf, chapter, *, camp=False):
    if not G.is_canvas(surf) or surf.LW == 1280:
        surf.blit(backdrop(chapter, camp), (0, 0))
        return
    target = surf.native
    target.blit(wide_backdrop(chapter, target.get_size(), camp), (0, 0))


@lru_cache(maxsize=12)
def wide_backdrop(chapter, size, camp=False):
    image = backdrop(chapter, camp)
    w, h = size
    scale = max(w / image.get_width(), h / image.get_height())
    cover = pygame.transform.smoothscale(image, (ceil(1280*scale), ceil(800*scale)))
    return cover.subsurface(pygame.Rect((cover.get_width()-w)//2, (cover.get_height()-h)//2, w, h))


@lru_cache(maxsize=12)
def backdrop(chapter, camp=False):
    if camp:
        iid = {"swamp": "camp_swamp", "crypt": "camp", "forge": "camp_forge",
               "pass": "pass_act_0", "steppe": "steppe_act_0"}[chapter]
    else:
        iid = {"swamp": "act_0", "crypt": "crypt_act_0", "forge": "forge_act_0",
               "pass": "pass_act_0", "steppe": "steppe_act_0"}[chapter]
    img = illustrations.get(iid, "act", (1280, 800), hd=True).copy()
    veil = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    tone = {"swamp": (9, 24, 20), "crypt": (18, 19, 34), "forge": (26, 19, 17),
            "pass": (14, 22, 36), "steppe": (26, 22, 32)}[chapter]
    for y in range(800):
        pygame.draw.line(veil, (*tone, min(222, (65 if camp else 102)+y//6)), (0,y), (1279,y))
    img.blit(veil, (0,0))
    return img


@dataclass
class Option:
    title: str
    text: str
    action: object
    card: object = None
    label: str = ""
    preview: tuple = ()
    art: str = ""
    button: str = "Выбрать"
    icon: str = ""
    hosts: tuple = ()
    collection: tuple = ()
    route: tuple = ()


GROVE_TAG_INFO = {
    "Знамя": "До двух на поле. Третье заменяет старейшее. Раз за ход при входе тебе 6 защиты и контратака, врагу 3 Надлома. Активация охватывает радиус 1.",
    "Провокация": "Соседний враг немедленно атакует в ближнем бою. Его обычное намерение сохраняется. Оглушённый враг не отвечает.",
    "Пламя": "Огонь на клетке поджигает врагов. Пиромантка огнеупорна. На воде огонь превращается в пар.",
    "Приманка": "Первый вошедший расходует приманку. Тебе даёт Прицел и карту, врагу — 3 Метки и Корни. Вскрытие действует на всех в радиусе 1.",
    "Горн": "Начинает с 2 жара и растёт до 5. Первый вошедший расходует горн. Открытие действует на всех в радиусе 1.",
    "Приказ": "Сыграй следующую карту указанного типа основным действием. Другой тип отменит приказ. Смена хода его сохраняет.",
    **{k: v for k, v in M.TAG_INFO.items() if k not in ("Гон", "Преследование")},
    "Колчан": "Создавай Стрелы в руке или в доборе. Каждая Стрела считается выстрелом.",
    "Стрела": "Временная карта выстрела. Изгоняется при розыгрыше или из руки в конце хода. В доборе сохраняется.",
    "Пристрелка": "После розыгрыша Силы копи до 8 зарядов. В конце хода один выстрел на 2 за заряд по видимому врагу с наибольшим здоровьем. Без цели заряды сохраняются.",
    "Вес": "Сумма цен двух самых дорогих карт, оставшихся в руке, до 12. Жетоны и X не считаются.",
    "Закалка": "Трать защиту на снижение цены, улучшение Сплава или усиление заклинаний.",
    "Зенит": "Усиление зависит от порядка основных розыгрышей за ход. Переворот за жар не считается.",
    "Дух": "При сохранении Уголь растит урон, Тяга усиливает следующую огненную атаку, Пепел лечит.",
    "Слияние": "Одинаковые карты одного ранга объединяются до III. Великий призыв открывает Духам IV и V. Специальные заклинания соединяют разных Духов в гибрид.",
    "Сплав": "В руке сливается на бой за прежнюю цену. Алхимический блистер объединяет разные карты навсегда.",
    "Перегрев": "Проверяет жар до оплаты. В конце хода теряешь 2 HP за единицу выше 8. Жар сохраняется до 20.",
    "Топка": "Изгони выбранную карту и получи жар по её цене. Сожжённые карты усиливают атаки Топки.",
    "Топливо": "Даёт особый бонус при сжигании Топкой. Обычный переворот не сжигает карту.",
    "Ритуал": "Обычно срабатывает после притока жара в начале хода. Нехватка жара сорвёт удар. Заряжаемый Ритуал зажги в панели героя.",
    "Удар": "Урон вплотную: дальность 1, подход к врагу или удар по соседним врагам.",
    "Выстрел": "Дальняя атака (стрелы, болты, снаряды); проверяет дальность и линию огня.",
    "Область": "Эффект по области: несколько клеток или соседние враги.",
    "Защита": "Поглощает урон от ударов (не от горения и яда); спадает в начале вашего следующего хода.",
    "Сохранение": "Карта не сбрасывается в конце хода — остаётся в руке.",
    "Шаг": "Двигает героя: шаг, рывок, подход или отскок; по диагонали — тоже одна клетка.",
    "Толчок": "Толкает, притягивает или сталкивает цель; столкновение наносит урон.",
    "Шипы": "Ответный урон тем, кто бьёт вплотную: шипы и контратака.",
    "Кровь": "Активация наносит урон по числу стаков сквозь щит, затем остаётся половина. Срабатывает в начале хода цели. У Охотницы каждый шаг врага, включая толчок, наносит половину с округлением вверх без расхода.",
    "Серия": "Позиция основной карты среди карт одного типа подряд. После третьей карты или смены типа счёт начинается с 1. Между ходами серия сохраняется.",
    "Создание": "Создаёт временные карты в руку; после розыгрыша они изгоняются, в колоду не попадают.",
    "Изгнание": "После розыгрыша карта уходит до конца боя; эффекты «при изгнании» срабатывают. Карта также может изгонять другие карты из руки.",
    "Изгнание 2": "После второго основного розыгрыша карта изгоняется до конца боя.",
    "Изгнание 3": "После третьего основного розыгрыша карта изгоняется до конца боя.",
    "Клич": "Карта усиливает героя или ослабляет врагов: сила, слабость, уязвимость.",
    "Метка": "Следующий удар по цели наносит +N урона, затем метка снимается.",
    "Яд": "У Охотницы в начале хода врага наносит урон по числу стаков мимо защиты и теряет 1 стак. Активация повторяет этот эффект.",
    "Вуаль": "Серебряная вуаль Наёмника: защита от карты даёт 1 стак (до 3). Каждый стак усиливает атаки от защиты на 20%; карты-разряды тратят стаки.",
    "Вскипание": "Сила Охотницы. Каждые 5 стаков Яда сразу превращаются в 10 урона мимо защиты. Остаток сохраняется.",
    "Ловушка": "Капканы и корни: срабатывают на врагов или сковывают их.",
    "Комбо": "Карта считает или строит серию розыгрышей за ход.",
    "Резонанс": "Условие: за этот ход сыграно основным нужное число карт с указанным тегом. Резонансные карты повторяют или усиливают эффект при выполнении условия.",
    "Повтор": "Карта повторяется или даёт дополнительный удар при выполнении условия.",
    "Цепочка": "Тег-условие: при выполнении условия карта сама играется из руки раз за ход без оплаты.",
    "Поле": "Карта создаёт объект или зону на поле: кольцо, семя, стену, ветер.",
    "Фея": "Феи сохраняются между ходами. Обычный предел 10, с Желанием королевы в колоде — 16. Избыток даёт защиту. Порог проверяет запас, Усиление тратит фей.",
    "Чары": "Школа заклинаний эльфа; тег для условий и синергий.",
    "Растение": "Семя или растение занимает клетку: 2 HP, растёт в конце хода; при созревании срабатывает и исчезает. Порог фей ускоряет или усиливает эффект.",
    "Зверь": "Призванный зверь занимает клетку, действует сам и бьёт в свой ход. Один живой зверь каждого вида; HP и сила фиксируются при призыве.",
    "Связь": "Розыгрыш карты Связи сбрасывает остальные карты Связи из руки. Сброшенные срабатывают по своим правилам (например, по Тишине), а Связь сохраняется после возврата.",
    "Тишина": "Когда карта сбрасывается, разыграй её основное действие бесплатно, если есть допустимая цель. Соблюдаются дальность и Изгнание; повторно Связь не запускается.",
    "Прививка": "Крепится к карте в руке. Хозяин получает Сохранение, а после его основного применения прививки срабатывают по порядку; на карте помещаются до трёх разных прививок.",
    "Сборка": "Детали чертежа лежат в колоде и сбросе и приходят в руку при доборе. Собери все детали в руке — они заменятся оружием; после розыгрыша оружие изгоняется.",
    "Благословение": "При сбросе карта даёт защиту 60% максимального HP, если текущая защита ниже 30% максимального HP.",
    "Дробление": "Урон по цели со щитом увеличен на 20%.",
    "Инициация": "В начале боя карта лежит на верху колоды.",
    "Мимолётная": "Если карта осталась в руке в конце хода, она изгоняется.",
    "Наведение": "В начале хода шанс скидки 1 равен 50%. При 6 феях скидка гарантирована. После розыгрыша карты скидки Наведения сгорают.",
    "Вдохновение": "Бонус до конца хода за дополнительный добор. Раздача в начале хода и возврат карты в руку не считаются.",
    "Трофей": "Когда герой убивает врага, карта из сыгранных или сброса возвращается в руку при наличии места. Изгнание сохраняется.",
    "Фаза": "Карта, наложившая кровотечение хотя бы одной цели, даёт одну фазу до конца боя. На 3 Серп поражает линию, на 6 активирует кровотечение всех врагов без расхода.",
    "Надлом": "Стаки на враге: столкновение со стеной, краем или юнитом наносит +N урона и тратит 1 стак.",
    "Ритм": "Запоминает три последних заклинания Ритма этого хода. Повторы бесплатны и сами не записываются.",
    "Тлен": "Неактивируемая карта с Сохранением: занимает руку, пока её не сбросят или не изгонят.",
    "Финал": "После розыгрыша карта сразу заканчивает ход.",
    "Неактивируемая": "Карту нельзя разыграть вручную: её эффекты срабатывают по событию.",
    "Постоянство": "Карта-Сила: после розыгрыша остаётся в бою и действует до конца боя.",
    "Прорастание": "Пока карта в руке, в конце хода получает +1 возраст (до 3). Печать «Живая почка» даёт +25% урона и защиты за каждый возраст.",
    "Наследие": "Эффект наследуется: при изгнании или гибели бонус переходит дальше, пересборка сохраняет усиления, а зверь возвращается цветком.",
    "Возвращение": "Карта или печать синергирует с возвратом из сброса или сыгранных в руку: усиливает эффект или возвращает карту.",
    "Гнездо": "После розыгрыша карты с Гнездом можно вложить другую карту из руки; в начале следующего хода она сыграет бесплатно.",
    "Эхо": "Повторный розыгрыш карты с меньшей силой, обычно раз за ход; у печатей и карт может требовать фей или Порог.",
    "Единственная": "В колоде и в руке может быть только одна такая карта: вторая копия не входит в колоду, а вторая карта в руке при доборе уходит под низ колоды.",
    "Токен": "Служебная карта-жетон: сама по себе ничего не делает, тратится по своему правилу или другой картой и уходит в изгнание.",
    "Квест": "Карта-накопитель: копит заряды от обычных действий, а на полном запасе даёт сильный эффект.",
}

GROVE_KEYWORD_INFO = {
    **{key: GROVE_TAG_INFO[key] for key in ("Закалка", "Знамя", "Перегрев", "Ритм", "Ритуал", "Провокация")},
    "Яд": GROVE_TAG_INFO["Яд"],
    "Стрела": GROVE_TAG_INFO["Стрела"],
    "Феи": GROVE_TAG_INFO["Фея"],
    "Порог": "Сколько фей нужно, чтобы включилась усиленная часть карты. Ниже порога работает базовый эффект, феи не тратятся.",
    "Усиление": "На пороге карта тратит указанное число фей (^-N) и получает усиленный эффект; без нужного запаса эффект базовый.",
    "Связь": GROVE_TAG_INFO["Связь"],
    "Серия": GROVE_TAG_INFO["Серия"],
    "Наведение": GROVE_TAG_INFO["Наведение"],
    "Вдохновение": GROVE_TAG_INFO["Вдохновение"],
    "Трофей": GROVE_TAG_INFO["Трофей"],
    "Фаза": GROVE_TAG_INFO["Фаза"],
    "Тишина": GROVE_TAG_INFO["Тишина"],
    "Прививка": GROVE_TAG_INFO["Прививка"],
    "Сборка": GROVE_TAG_INFO["Сборка"],
    "Растение": GROVE_TAG_INFO["Растение"],
    "Зверь": GROVE_TAG_INFO["Зверь"],
    "Резонанс": GROVE_TAG_INFO["Резонанс"],
    "Цепочка": GROVE_TAG_INFO["Цепочка"],
    "Изгнание": GROVE_TAG_INFO["Изгнание"],
    "Сохранение": GROVE_TAG_INFO["Сохранение"],
    "Дальность": "Насколько далеко цель, в клетках (по диагонали — тоже одна клетка).",
    "Отскок": "Отпрыгнуть от цели на N клеток по прямой.",
    "Корни": "Цель не может двигаться N ходов (бить, если достаёт, может).",
    "Уязвимость": "Носитель получает от ударов на 50% больше; −1 в конце его хода.",
    "Слабость": "Удары носителя слабее на 25%; −1 в конце его хода.",
    "Метка": "Следующий удар по цели наносит +N урона, затем метка снимается.",
    "Вуаль": GROVE_TAG_INFO["Вуаль"],
    "Вскипание": GROVE_TAG_INFO["Вскипание"],
    "Кровотечение": GROVE_TAG_INFO["Кровь"],
    "Толчок": "Сдвинуть цель от себя на N клеток; при столкновении — урон.",
    "Притянуть": "Подтянуть цель к себе на N клеток; при столкновении — урон.",
    "Столкновение": "Толкнутый упёрся: 3 урона за каждую не пройденную клетку ему и тому, в кого он врезался.",
    "Огонь": "Горение, поджог и жар; огонь по мокрому превращается в пар.",
}


def grove_tag_info(value):
    label = M.tag_label(value)
    return GROVE_TAG_INFO.get(label, "")


def grove_lookup(word, style="k"):
    raw = str(word).strip(" .,:;()![]<>")
    if not raw:
        return None
    if style == "g":
        label = M.tag_label(raw)
        text = grove_tag_info(label)
        return (label, text) if text else None
    info = M.lookup(word, style)
    if info:
        name = info[0]
        if name in ("Гон", "Преследование"):
            return None
        if name in GROVE_KEYWORD_INFO:
            return name, GROVE_KEYWORD_INFO[name]
        return info
    label = M.tag_label(raw)
    text = grove_tag_info(label)
    return (label, text) if text else None


_MADE_DEFS = {}


def _grove_made_defs():
    """Все определения карт «Спуска» (включая токены всех героев) для просмотра «Создаёт»."""
    if not _MADE_DEFS:
        from .content import CARDS as content_cards
        from . import czn_selected, faerie_cards, hunter_cards, merc_cards, pyro_cards, wild_cards
        from .quiver import TOKENS as arrow_tokens
        for table in (content_cards, merc_cards.CARDS, merc_cards.TOKENS,
                      hunter_cards.CARDS, hunter_cards.TOKENS, arrow_tokens,
                      pyro_cards.CARDS, pyro_cards.HYBRIDS,
                      faerie_cards.CARDS, faerie_cards.TOKENS,
                      czn_selected.ELF_CARDS, czn_selected.ELF_TOKENS, czn_selected.NEUTRAL_CARDS,
                      wild_cards.CARDS):
            _MADE_DEFS.update(table)
    return _MADE_DEFS


class GroveInspector(Inspector):
    """Чтение карты Рощи: карта слева и разделы с печатями, тегами и пояснениями справа."""

    PW = 280
    PV = 166

    def made(self):
        from .content import UNIVERSAL
        from .expansion import RECIPES
        from .pyro_cards import HYBRIDS as pyro_hybrids
        from .pyro_effects import SUMMON
        from .pyro_hand import SPIRITS, empower_spirit
        c = self.card
        j = self.game.journey
        partners = list(j.linked_to(c)) if j.run else []
        if j.run:
            for slot in j.slots(c):
                if slot.get("partner"):
                    partners.append(j.card_by_uid(slot["partner"]))
        battle = scene_battle(self.game)
        if battle and c in getattr(battle, "bonds", {}):
            partners.append(battle.bonds[c])
        partners = list(dict.fromkeys(p for p in partners if p and p is not c))
        key = (c, c.rank, tuple(partners))
        if getattr(self, "_related_key", None) == key:
            return self._related
        self._related_key = key
        self._related = []
        self._created_cards = []
        ids = M.created_ids(c.d) + list(SUMMON.get(c.cid, ()))
        if c.cid in ("gp_chime_16", "gp_hybrid"):
            ids.extend(pyro_hybrids)
        if c.d["main"].get("quiver"):
            from .quiver import arrow_ids
            ids.extend(arrow_ids(c.d["main"]["quiver"][0]))
        if c.cid in ("gh_venom_volley", "gh_track"):
            ids.append("arrow_signal" if c.cid == "gh_track" else "arrow_venom")
        if c.cid in RECIPES:
            weapon, parts = RECIPES[c.cid]
            ids.extend([weapon, *(c.d["main"].get("parts") or parts)])
        if c.cid in ("g_grip", "f_grip", "f_shuttle", "f_queen"):
            ids.append(UNIVERSAL)
        ids.extend({"gp_brother": SPIRITS, "gp_wood": ("gp_core",),
                    "gp_bark": ("gp_plate",)}.get(c.cid, ()))
        fuel = c.d.get("fuel") or {}
        if isinstance(fuel, dict) and fuel.get("op") == "add_card":
            ids.append(fuel["card"])
        defs = dict(_grove_made_defs())
        defs.update(j.data["cards"]["cards"])
        if j.run:
            defs.update(j.run.defs)
        for cid in dict.fromkeys(ids):
            d = defs.get(cid) or M.card_def(cid)
            if d and cid != c.cid:
                token = M.Card(cid, {cid: d})
                if c.cid == "gp_rebirth":
                    empower_spirit(token)
                token.heat_payment = c.heat_payment
                self._related.append(token)
                self._created_cards.append(token)
        for rank in range(1, len(M.card_ranks(c.base))+1):
            if rank != c.rank:
                token = M.Card(c.cid, {c.cid: c.base})
                token.heat_payment = c.heat_payment
                token.rank = rank
                self._related.append(token)
        self._related.extend(partners)
        return self._related

    def forms(self):
        conditions = self.card.d["main"].get("if", ())
        for i, cond in enumerate(conditions):
            if "ill" not in cond:
                continue
            phase = cond["when"]["k"] == "moon_phase"
            lit = frozenset(("if", k) for k in range(i+1) if phase or i == k)
            yield ("Фаза " if phase else "Серия ") + str(cond["when"]["n"]), lit

    def layout(self, ncols=1, left=0):
        if any(self.forms()):
            left = self.PV + 24
        return super().layout(ncols, left)

    def draw_tags(self, surf, r):
        # В чтении Рощи все теги уже идут в разделе «Теги карты» справа, а слева стоят
        # формы и создаваемые карты — плашка «ВСЕ ТЕГИ» их бы перекрыла.
        return

    def draw_made(self, surf, made, r, mouse):
        self.made_rects = []
        self.form_rects = []
        forms = list(self.forms())
        entries = [(name, self.card, lit) for name, lit in forms]
        entries += [(c.name, c, frozenset()) for c in made]
        if not entries:
            return
        step = min(285, (T.SCREEN_H-48)//len(entries))
        h = step-34
        w = round(h*CF.FW/CF.FH)
        for i, (name, c, lit) in enumerate(entries):
            rect = pygame.Rect(0, 0, w, h)
            rect.midtop = (r.x-20-self.PV//2, r.top+i*step+21)
            hot = rect.collidepoint(mouse)
            T.text(surf, name, (rect.centerx, rect.top-12), 15,
                   GOLD if hot or lit and lit == self.state[4] else PAPER, True, center=True)
            CF.blit_card(surf, rect.inflate(10,14) if hot else rect, c, lit=lit)
            if lit:
                self.form_rects.append((rect, lit))
            else:
                self.made_rects.append((rect, c))

    def contains(self, pos):
        return super().contains(pos) or any(r.collidepoint(pos) for r, _ in getattr(self,"form_rects", ()))

    def click(self, pos, button=1):
        if button == 1:
            for rect, lit in getattr(self, "form_rects", ()):
                if rect.collidepoint(pos):
                    if not self.stack or self.stack[-1][0] is not self.card:
                        self.stack.append((self.card, self.state, self.anchor_x))
                    self.state = (*self.state[:4], lit)
                    return True
        return super().click(pos, button)

    def __init__(self, game, card, anchor_x=None, state=None, pinned=True, preview=()):
        super().__init__(card, anchor_x, state, pinned)
        self.game = game
        self.initial = card
        self.preview = preview
        self._created_cards = []

    def created(self):
        """Карты и токены, которые создаёт открытая карта (без копий рангов и связей)."""
        self.made()
        return list(getattr(self, "_created_cards", ()))

    def marks(self):
        if self.card is self.initial and self.preview:
            return self.preview
        return tuple(m["key"] for m in self.game.journey.slots(self.card))

    def lookup(self, word, style="k"):
        return grove_lookup(word, style)

    def toggle_target(self, ev):
        """T или кнопка «Печати · T»: перейти от описания карты к крупным печатям."""
        hit_key = ev.type == pygame.KEYDOWN and ev.key == pygame.K_t
        rect = getattr(self, "seals_rect", None)
        hit_click = (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
                     and rect is not None and rect.collidepoint(ev.pos))
        if not (hit_key or hit_click):
            return None
        journey = getattr(self.game, "journey", None)
        entries = seal_entries(journey, card=self.card, battle=scene_battle(self.game))
        shown = list(self.marks())
        if shown and [key for key, _ in entries] != shown:
            partners = ({m.get("key"): journey.card_by_uid(m.get("partner"))
                         for m in journey.slots(self.card)} if journey is not None else {})
            entries = [(key, partners.get(key)) for key in shown if key in SEALS]
        if not entries:
            return None
        reader = SealInspector(self.game, entries, title="ПЕЧАТИ", subtitle=self.card.name,
                               card=self.card, back_tags=True)
        reader.source_preview = tuple(shown)
        reader.mouse = self.mouse
        return reader

    def _sections(self):
        j = self.game.journey
        battle = scene_battle(self.game)
        marks = self.marks()
        existing = j.slots(self.card)
        sections = []

        seals = []
        for key in marks:
            seal = SEALS.get(key)
            if seal is None:
                continue
            tag = M.tag_label(seal.tag) if seal.tag not in ("", "any") else ""
            text = ("Печать · " + tag + ". " if tag else "Печать. ") + seal.text
            mark = next((m for m in existing if m["key"] == key), None)
            n = j.seal_stacks(self.card, key, battle)
            notes = seal_effect_notes(j, self.card, key, mark=mark, battle=battle)
            if notes:
                text += "\n" + "\n".join(notes)
            title = seal.name + (f" ×{n}" if n else "")
            seals.append((title, text, GOLD))
        if seals:
            sections.append(("Печати", seals, (238, 204, 144)))

        links = []
        for pair, (name, text) in RESONANCES.items():
            if set(pair) <= set(marks):
                links.append(("Резонанс · " + name, text, GREEN))
        if j.run:
            for other in j.linked_to(self.card):
                links.append(("Связанная карта", j.card_label(other), GREEN))
        if links:
            sections.append(("Связи и резонансы", links, GREEN))

        created = []
        for token in self.created():
            text = token.text("main")
            token_tags = ", ".join(token.tags)
            if token_tags:
                text = (text + "\nТеги: " + token_tags) if text else "Теги: " + token_tags
            created.append((token.name, text, (150, 220, 255)))
        if created:
            sections.append(("Создаёт", created, (150, 220, 255)))

        tag_labels = list(dict.fromkeys(self.card.tags))
        tag_items = []
        for label in tag_labels:
            desc = grove_tag_info(label)
            if desc:
                tag_items.append((label, desc, (159, 205, 235)))
        if tag_items:
            sections.append(("Теги карты", tag_items, (159, 205, 235)))

        base = Inspector.panels(self)
        if self.card.cid in ("f_twins", "f_chase") and not any(t == "Полное описание" for t, *_ in base):
            from deck.screens.rendering import full_card_text
            base.append(("Полное описание", full_card_text(self.card, self.state[4]), PAPER))
        keywords, development, full_text, card_info = [], [], [], []
        aliases = {"Феи": "Фея"}
        tags_set = set(tag_labels)
        for title, body, col in base:
            if title.startswith("Печать:"):
                seals.append((title, body, col))
                continue
            if title == "Рост карты":
                continue
            if title == "Редкость":
                card_info.append((title, body, col))
            elif title == "Полное описание":
                full_text.append((title, body, col))
            elif title == "Простое — бесплатно":
                development.append((title, body, col))
            else:
                key_title = aliases.get(title, title)
                if key_title in tags_set:
                    continue
                keywords.append((title, GROVE_KEYWORD_INFO.get(title, body), col))
        if keywords:
            sections.append(("Ключевые слова", keywords, GOLD))
        if development:
            sections.append(("Развитие", development, (255, 214, 120)))
        if full_text:
            sections.append(("Текст карты", full_text, (236, 228, 212)))
        if j.voyage and j.run:
            props = (j.voyage.get("props") or {}).get(str(self.card.uid), {})
            rank = int(props.get("rank", self.card.rarity) or 0)
            capacity = (1, 1, 2, 2, 3, 3)[max(0, min(5, rank))] + int(props.get("extra", 0) or 0)
            card_info.append(("Гнёзда", f"{len(existing)}/{capacity}", (190, 185, 170)))
        if card_info:
            sections.append(("Карта", card_info, (190, 185, 170)))
        if seals and not any(heading == "Печати" for heading, _, _ in sections):
            sections.insert(0, ("Печати", seals, (238, 204, 144)))
        return sections

    def panels(self):
        return [item for _, items, _ in self._sections() for item in items]

    def panel_h(self, text):
        if text is None:
            return 22
        return super().panel_h(text)

    def columns(self):
        columns, current, y = [], [], 28
        limit = T.SCREEN_H - 20
        gap = 8
        for heading, items, color in self._sections():
            if not items:
                continue
            heights = [self.panel_h(text) for _, text, _ in items]
            if current and y + 22 + gap + heights[0] > limit:
                columns.append(current)
                current, y = [], 28
            current.append((heading, None, color))
            y += 22 + gap
            for item, h in zip(items, heights):
                if current and y + h > limit and len(current) > 1:
                    columns.append(current)
                    current = [(heading, None, color)]
                    y = 28 + 22 + gap
                current.append(item)
                y += h + gap
        if current:
            columns.append(current)
        return columns

    def _panel(self, surf, x, y, title, text, col, hot=False):
        if text is None:
            h = 22
            T.text(surf, title.upper(), (x + 6, y), 14, col, True)
            ly = y + h - 3
            pygame.draw.line(surf, (82, 72, 58), (x + 2, ly), (x + self.PW - 10, ly), 1)
            pygame.draw.polygon(surf, col, [(x + self.PW - 7, ly - 3), (x + self.PW - 4, ly),
                                            (x + self.PW - 7, ly + 3), (x + self.PW - 10, ly)])
            return pygame.Rect(x, y, self.PW, h)
        return super()._panel(surf, x, y, title, text, col, hot=hot)

    def draw(self, surf, mouse):
        super().draw(surf, mouse)
        r = self.card_rect
        marks = self.marks()
        battle = scene_battle(self.game)
        step = min(.28,.65/max(1,len(marks)-1))
        for i, key in enumerate(marks):
            count = self.game.journey.seal_stacks(self.card, key, battle)
            draw_seal(surf, key, (r.x+round(r.w*(.81-step*i)), r.y+round(r.h*.39)),
                      max(5,round(r.w*min(.26,step*1.3))), -14+28*(i%2), count=count)
        self.seals_rect = None
        if marks:
            W = wide_layout(surf)[0] if G.is_canvas(surf) else T.SCREEN_W
            self.seals_rect = pygame.Rect(W - 286, T.SCREEN_H - 47, 286, 34)
            button(surf, self.seals_rect, "Печати · T",
                   bool(mouse and self.seals_rect.collidepoint(mouse)), size=15)


def seal_entries(journey, card=None, keys=None, battle=None):
    """Печати карты (с партнёрами) или список ключей запаса — для крупного чтения."""
    entries = []
    if card is not None:
        album = journey.run.album if journey.run else ()
        for mark in journey.slots(card):
            key = mark.get("key")
            if key not in SEALS:
                continue
            partner = next((c for c in album if c.uid == mark.get("partner")), None)
            entries.append((key, partner))
    else:
        entries.extend((key, None) for key in (keys or ()) if key in SEALS)
    return entries


class SealInspector:
    """Крупное понятное описание всех печатей: карта слева (если есть) и большие карточки печатей справа."""

    def __init__(self, game, entries, *, title="ПЕЧАТИ", subtitle="", card=None,
                 highlight=None, on_pick=None, back_tags=False):
        self.game = game
        self.entries = list(entries)
        self.title = title
        self.subtitle = subtitle
        self.card = card
        self.highlight = highlight
        self.on_pick = on_pick
        self.back_tags = back_tags
        self.battle = scene_battle(game)
        self.links = []
        if card is not None:
            journey = getattr(game, "journey", None)
            if journey is not None:
                self.links = [journey.card_label(c) for c in journey.linked_to(card)]
        self.mouse = None
        self.rects = []
        self.card_rect = pygame.Rect(0, 0, 0, 0)
        self.tags_rect = None
        self.scroll = 0.0
        self.max_scroll = 0.0

    def wheel(self, dy):
        self.scroll = max(0.0, min(self.max_scroll, self.scroll - dy * 80))

    def pick(self, pos):
        for rect, key in self.rects:
            if rect.collidepoint(pos):
                return key
        if self.tags_rect is not None and self.tags_rect.collidepoint(pos):
            return "tags"
        return None

    def contains(self, pos):
        return (self.card_rect.collidepoint(pos)
                or any(rect.collidepoint(pos) for rect, _ in self.rects)
                or (self.tags_rect is not None and self.tags_rect.collidepoint(pos)))

    def toggle_target(self, ev):
        """T или кнопка «Теги и описание карты · T»: вернуться к описанию карты."""
        if self.card is None:
            return None
        hit_key = ev.type == pygame.KEYDOWN and ev.key == pygame.K_t
        hit_click = (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
                     and self.tags_rect is not None and self.tags_rect.collidepoint(ev.pos))
        if not (hit_key or hit_click):
            return None
        reader = GroveInspector(self.game, self.card, pinned=True,
                                preview=getattr(self, "source_preview", ()))
        reader.mouse = self.mouse
        return reader

    def back(self):
        return False

    def click(self, pos, button=1):
        return False

    def draw(self, surf):
        W, H = wide_layout(surf)[0], T.SCREEN_H
        dim(surf, 225)
        top = 26
        if self.card is not None:
            cw = max(220, min(320, round(W * .24), round((H - 78) / 1.5)))
            ch = round(cw * 1.5)
            r = pygame.Rect(22, top, cw, ch)
            pygame.draw.rect(surf, (0, 0, 0), r.move(9, 11), border_radius=16)
            pygame.draw.rect(surf, (11, 9, 7), r.inflate(10, 10), border_radius=16)
            CF.blit_card(surf, r, self.card, True, True, False)
            keys = [key for key, _ in self.entries]
            journey = getattr(self.game, "journey", None)
            if keys:
                step = min(.28, .65 / max(1, len(keys) - 1))
                for i, key in enumerate(keys):
                    count = journey.seal_stacks(self.card, key, self.battle) if journey is not None else 0
                    draw_seal(surf, key, (r.x + round(r.w * (.81 - step * i)), r.y + round(r.h * .39)),
                              max(5, round(r.w * min(.26, step * 1.3))), -14 + 28 * (i % 2), count=count)
            self.card_rect = r
            area = pygame.Rect(r.right + 20, top, W - r.right - 44, H - 58)
        else:
            self.card_rect = pygame.Rect(0, 0, 0, 0)
            area = pygame.Rect(38, top, W - 76, H - 58)
        T.text(surf, self.title, (area.x, area.y), 26, GOLD, True)
        y = area.y + 36
        if self.subtitle:
            for line in wrap_text(surf, self.subtitle, 15, area.w)[:2]:
                T.text(surf, line, (area.x, y), 15, DIM)
                y += 19
            y += 6
        else:
            y += 4
        if self.links:
            for line in wrap_text(surf, "Связана с: " + ", ".join(self.links), 15, area.w)[:2]:
                T.text(surf, line, (area.x, y), 15, DIM)
                y += 19
            y += 4
        if not self.entries:
            T.text(surf, "Печатей нет", (area.centerx, area.y + area.h // 2 - 16), 26, DIM, True, center=True)
        else:
            grid = pygame.Rect(area.x, y, area.w, H - y - (68 if self.back_tags else 50))
            self._draw_entries(surf, grid)
        if self.back_tags and self.card is not None:
            self.tags_rect = pygame.Rect(area.right - 286, H - 47, 286, 34)
            button(surf, self.tags_rect, "Теги и описание карты · T",
                   bool(self.mouse and self.tags_rect.collidepoint(self.mouse)), size=15)
            hint = "Esc или клик мимо — закрыть"
            T.text(surf, hint, (area.x, H - 29), 15, (214, 205, 188))
        elif self.on_pick is not None:
            T.text(surf, "Клик по печати — выбрать её для наложения   ·   Esc или клик мимо — закрыть",
                   (W // 2, H - 29), 15, (224, 214, 192), center=True)
        else:
            T.text(surf, "Esc или клик мимо — закрыть", (W // 2, H - 29), 15, (214, 205, 188), center=True)

    @staticmethod
    def _wrap_lines(surf, text, size, width, bold=False):
        return [line for part in str(text).splitlines()
                for line in wrap_text(surf, part, size, width, bold=bold)]

    def _draw_entries(self, surf, grid):
        n = len(self.entries)
        self.grid_rect = grid
        if n == 1:
            cols = 1
        elif n <= 4:
            cols = 2
        elif grid.w >= 780:
            cols = 3
        else:
            cols = 2
        cols = max(1, min(cols, n))
        rows = ceil(n / cols)
        gap = 12
        cell_w = (grid.w - gap * (cols - 1)) // cols
        if n == 1:
            cell_w = min(cell_w, 760)
        block_w = cell_w * cols + gap * (cols - 1)
        x0 = grid.x + (grid.w - block_w) // 2
        if n == 1:
            base = dict(title=32, body=24, icon=160)
        elif n == 2:
            base = dict(title=27, body=21, icon=122)
        elif n <= 4:
            base = dict(title=23, body=18, icon=92)
        elif n <= 6:
            base = dict(title=20, body=16, icon=70)
        else:
            base = dict(title=18, body=14, icon=56)
        title_size, body_size, icon = base["title"], base["body"], base["icon"]
        pad = 15
        while True:
            measured = []
            journey = getattr(self.game, "journey", None)
            for key, partner in self.entries:
                seal = SEALS[key]
                count = journey.seal_stacks(self.card, key, self.battle) if journey is not None and self.card is not None else 0
                title_name = seal.name + (f" ×{count}" if count else "")
                notes = seal_effect_notes(journey, self.card, key, partner=partner, battle=self.battle)
                body = seal.text + (("\n" + "\n".join(notes)) if notes else "")
                title_w = max(50, cell_w - pad * 2 - icon - 13)
                title_lines = self._wrap_lines(surf, title_name, title_size, title_w, bold=True)[:2]
                body_lines = self._wrap_lines(surf, body, body_size, cell_w - pad * 2)
                header_h = max(icon, len(title_lines) * (title_size + 4) + 17 + 4)
                needed = pad + header_h + 9 + len(body_lines) * (body_size + 5) + pad
                measured.append((title_lines, body_lines, header_h, needed))
            row_heights = [max(measured[i][3] for i in range(r * cols, min(n, (r + 1) * cols)))
                           for r in range(rows)]
            total_h = sum(row_heights) + gap * (rows - 1)
            if total_h <= grid.h or body_size <= 12:
                break
            body_size -= 1
            title_size = max(15, title_size - 1)
            icon = max(36, icon - 4)
        self.max_scroll = max(0.0, total_h - grid.h)
        self.scroll = max(0.0, min(self.max_scroll, self.scroll))
        y = grid.y + (max(0, (grid.h - total_h) // 2) if not self.max_scroll else 0) - round(self.scroll)
        previous = surf.get_clip()
        if self.max_scroll:
            surf.set_clip(grid.clip(previous))
        for row in range(rows):
            for col in range(cols):
                index = row * cols + col
                if index >= n:
                    break
                key, partner = self.entries[index]
                rect = pygame.Rect(x0 + col * (cell_w + gap), y, cell_w, row_heights[row])
                self.rects.append((rect, key))
                self._entry(surf, rect, key, partner, measured[index],
                            title_size, body_size, icon, pad)
            y += row_heights[row] + gap
        if self.max_scroll:
            surf.set_clip(previous)
            T.scroll_track(surf, pygame.Rect(grid.right - 5, grid.y, 5, grid.h), self.scroll, self.max_scroll)

    def _entry(self, surf, rect, key, partner, measured, title_size, body_size, icon, pad):
        title_lines, body_lines, header_h, _ = measured
        accent = GOLD if self.highlight == key else (126, 103, 68)
        T.frame(surf, rect, 248, accent=accent, fill=(19, 27, 23), corners=True, radius=12)
        if self.highlight == key:
            pygame.draw.rect(surf, GOLD, rect.inflate(-4, -4), 2, border_radius=10)
        cx = rect.x + pad + icon // 2
        cy = rect.y + pad + icon // 2
        pygame.draw.circle(surf, (12, 19, 16), (cx, cy), icon // 2 + 5)
        pygame.draw.circle(surf, accent, (cx, cy), icon // 2 + 5, 1)
        journey = getattr(self.game, "journey", None)
        count = (journey.seal_stacks(self.card, key, self.battle)
                 if journey is not None and self.card is not None else 0)
        draw_seal(surf, key, (cx, cy), icon, -8, count=count)
        seal = SEALS[key]
        tag = M.tag_label(seal.tag) if seal.tag not in ("", "any") else ""
        label = "Печать" + (f" · {tag}" if tag else "")
        tx = rect.x + pad + icon + 13
        ty = rect.y + pad + 1
        for line in title_lines:
            T.text(surf, line, (tx, ty), title_size, GOLD, True)
            ty += title_size + 4
        T.text(surf, label, (tx, ty + 1), 13, (157, 205, 177), True)
        by = rect.y + pad + header_h + 9
        for line in body_lines:
            T.text(surf, line, (rect.x + pad, by), body_size, (238, 231, 216))
            by += body_size + 5


def prepare_inspector(screen, attribute):
    old = getattr(screen, attribute, None)
    if type(old) is Inspector:
        reader = GroveInspector(screen.game, old.card, old.anchor_x, old.state, old.pinned)
        reader.mouse = old.mouse
        setattr(screen, attribute, reader)


class Page:
    VISIBLE = 6
    CONFIRM = pygame.Rect(830, 638, 355, 47)
    BACK = pygame.Rect(48, 696, 170, 45)
    PREV_HOST = pygame.Rect(772, 549, 44, 44)
    NEXT_HOST = pygame.Rect(1156, 549, 44, 44)
    extra_width = 0

    def relayout(self, width, height):
        self.extra_width = width - 1280

    def __init__(self, game, title, lead, options, back=None):
        self.game, self.title, self.lead = game, title, lead
        self.options, self.back = options, back
        self.index = self.offset = 0
        self.host_indices = {}
        self.reading = None
        self.pressed_button = None
        self.mouse = (0, 0)

    def layout(self):
        return [(pygame.Rect(54, 222 + 68*n, 376, 62), i)
                for n,i in enumerate(range(self.offset, min(self.offset+self.VISIBLE, len(self.options))))]

    def select(self, index):
        self.index = max(0, min(len(self.options)-1, index))
        self.offset = min(self.index, max(self.offset, self.index-self.VISIBLE+1))

    def inspect(self):
        op = self.current()
        for rect, (card, marks) in self.collection_faces(op):
            if rect.collidepoint(self.mouse):
                self.reading = GroveInspector(self.game, card, preview=marks)
                return
        if op.card:
            self.reading = GroveInspector(self.game, op.card, preview=op.preview)

    def collection_faces(self, op):
        return card_grid(op.collection, pygame.Rect(479, 322, 726, 310)) if op.collection else []

    def cancel_pointer(self):
        self.pressed_button = None

    def confirm(self):
        op = self.current()
        if op.action:
            if op.hosts:
                op.action(op.card)
            else:
                op.action()

    def current(self):
        op = self.options[self.index]
        if not op.hosts:
            return op
        host = op.hosts[self.host_indices.get(self.index, 0)]
        old = tuple(m["key"] for m in self.game.journey.slots(host))
        preview = (*old, op.icon) if self.game.journey.adds_slot(host) else (op.icon, *old[1:])
        return replace(op, card=host, preview=preview)

    def cycle_host(self, delta):
        self.host_indices[self.index] = (self.host_indices.get(self.index,0)+delta) % len(self.options[self.index].hosts)

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if self.reading:
            r = self.reading
            if hasattr(ev, "pos"):
                r.mouse = ev.pos
            toggle = getattr(r, "toggle_target", None)
            if toggle is not None:
                new = toggle(ev)
                if new is not None:
                    new.mouse = self.mouse
                    self.reading = new
                    return
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    self.reading = None
                elif ev.key == pygame.K_BACKSPACE:
                    r.back()
            elif ev.type == pygame.MOUSEWHEEL:
                r.wheel(ev.y)
            elif ev.type == pygame.MOUSEBUTTONDOWN:
                if ev.button == 3 and isinstance(r, SealInspector):
                    self.reading = None
                elif not r.click(ev.pos, ev.button) and not r.contains(ev.pos):
                    self.reading = None
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                self.inspect()
            elif ev.key == pygame.K_ESCAPE and self.back:
                self.back()
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.confirm()
            elif ev.key in (pygame.K_UP, pygame.K_LEFT, pygame.K_DOWN, pygame.K_RIGHT):
                delta = 1 if ev.key in (pygame.K_DOWN, pygame.K_RIGHT) else -1
                if self.options[self.index].hosts and ev.key in (pygame.K_LEFT,pygame.K_RIGHT):
                    self.cycle_host(delta)
                else:
                    self.select(self.index + delta)
            elif pygame.K_1 <= ev.key <= pygame.K_6:
                self.select(self.offset+ev.key-pygame.K_1)
        elif ev.type == pygame.MOUSEWHEEL:
            self.select(self.index-ev.y)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for rect, i in self.layout():
                if rect.collidepoint(ev.pos):
                    self.select(i)
                    return
            if self.options[self.index].hosts and self.PREV_HOST.collidepoint(ev.pos):
                self.cycle_host(-1)
            elif self.options[self.index].hosts and self.NEXT_HOST.collidepoint(ev.pos):
                self.cycle_host(1)
            elif self.CONFIRM.collidepoint(ev.pos):
                self.pressed_button = self.CONFIRM
            elif self.back and self.BACK.collidepoint(ev.pos):
                self.pressed_button = self.BACK
            elif any(rect.collidepoint(ev.pos) for rect, _ in self.collection_faces(self.current())):
                self.inspect()
            elif pygame.Rect(473, 235, 280, 430).collidepoint(ev.pos):
                self.inspect()
            elif ev.pos[1] in range(635, 688) and 55 <= ev.pos[0] <= 427:
                self.select(self.index + (self.VISIBLE if ev.pos[0] > 240 else -self.VISIBLE))
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.pressed_button:
            button, self.pressed_button = self.pressed_button, None
            if button.collidepoint(ev.pos):
                if button == self.CONFIRM:
                    self.confirm()
                elif self.back:
                    self.back()

    def draw_route(self, surf, route):
        x, y = 787, 557
        step = 367 // max(1, len(route)-1)
        long_route = len(route) > 15
        pygame.draw.line(surf, DIM, (x, y), (x+step*(len(route)-1), y))
        mouse_stage = None
        for i, (kind, name) in enumerate(route):
            point = (x+i*step, y)
            radius = (8 if kind == "boss" else 6) if not long_route else (5 if kind in ("elite", "boss") else 4)
            tone = GOLD if kind == "boss" else (227, 159, 102) if kind == "elite" else GREEN
            pygame.draw.circle(surf, (24, 49, 37), point, radius+1)
            pygame.draw.circle(surf, tone, point, radius, 2 if kind == "battle" else 0)
            if pygame.Vector2(point).distance_to(self.mouse) <= max(radius+2, step/2):
                mouse_stage = (i, kind, name)
        if mouse_stage:
            i, kind, name = mouse_stage
            text = f"{i+1} · {name}" + (" · страж" if kind == "boss" else " · элита" if kind == "elite" else "")
        else:
            kind, name = next((k, n) for k,n in route if k in ("elite", "boss"))
            text = ("Первая элита · " if kind == "elite" else "Страж · ") + name
        lines(surf, text, x, y+20, 382, 15, PAPER)

    def update(self, dt):
        pass

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        j = self.game.journey
        op = self.current()
        draw_backdrop(surf, j.chapter)
        T.text(surf, "ЛУННАЯ РОЩА", (54, 28), 18, GOLD, True)
        if j.run:
            mode = "Большая вылазка" if j.level == 4 else f"Школа {j.level}"
            route = mode if mode == j.sortie.name else f"{mode}    ·    {j.sortie.name}"
            T.text(surf, f"{route}    ·    {j.run.hp}/{j.run.max_hp} HP",
                   (670, 30), 17, PAPER, True)
        T.text(surf, self.title, (52, 65), 43, PAPER, True, shadow=True)
        lines(surf, self.lead, 55, 137, 1170, 18, PAPER)
        frame(surf, pygame.Rect(39, 203, 405, 493))
        for rect, i in self.layout():
            item = self.options[i]
            active = i == self.index
            fill = (45, 35, 25) if active else (24, 21, 19)
            border = (207, 170, 107) if active else (92, 78, 59)
            T.frame(surf, rect, 247, accent=border, fill=fill, corners=False, radius=4)
            if active:
                pygame.draw.rect(surf, GOLD, (rect.x, rect.y, 4, rect.h))
            left = rect.x+16
            if item.icon:
                draw_seal(surf, item.icon, (left+21, rect.y+30), 42)
                left += 51
            T.text(surf, item.title, (left, rect.y+6), 19, PAPER if item.action else DIM, True)
            small = item.label or (item.card.name if item.card else "")
            T.text(surf, T.wrap(small, 14, rect.right-left-8)[0] if small else "", (left, rect.y+35), 14, GREEN)
        if len(self.options)>self.VISIBLE:
            T.text(surf, f"‹     {self.index+1} из {len(self.options)}     ›", (244,662), 17, GOLD, center=True)
        elif j.phase=="reward" and len(self.options)<=4:
            pygame.draw.line(surf,(88,103,84),(66,573),(416,573))
            T.text(surf,j.sortie.name,(70,589),19,PAPER,True)
            for n,(kind,_) in enumerate(j.sortie.route):
                gap = 310 // max(1, len(j.sortie.route)-1)
                px = 82+n*gap
                if n:
                    pygame.draw.line(surf,(111,127,99),(px-gap+8,641),(px-9,641),2)
                tone = GOLD if n<=j.stage else (116,135,125)
                if len(j.sortie.route) > 15:
                    radius = 5 if kind in ("elite","boss") else 3
                else:
                    radius = 8 if kind in ("elite","boss") else 6
                pygame.draw.circle(surf,tone,(px,641),radius,0 if n<=j.stage else 2)
            T.text(surf,f"Пройдено боёв  {j.stage+1} / {len(j.sortie.route)}",(70,662),15,DIM)
        detail = pygame.Rect(458,203,777 + self.extra_width,493)
        frame(surf, detail)
        if self.extra_width >= 180 and op.route:
            x = 1248
            names = op.route[:5]
            T.text(surf, "Ближайшие встречи", (x, 240), 20, GOLD, True)
            for n, (kind, name) in enumerate(names, 1):
                lines(surf, f"{n}. {name}", x, 280 + (n-1)*58, self.extra_width-30,
                      16, GOLD if kind != "battle" else PAPER, bottom=326+(n-1)*58)
        if op.collection:
            T.text(surf, op.title, (480,216), 28, PAPER, True)
            lines(surf, op.text, 481, 252, 717, 16, PAPER)
            for rect, (card, marks) in self.collection_faces(op):
                draw_face(surf, rect, card, marks, journey=getattr(self.game, "journey", None))
                if rect.collidepoint(self.mouse):
                    pygame.draw.rect(surf, GOLD, rect.inflate(4,4), 2)
            button(surf, self.CONFIRM, op.button, self.CONFIRM.collidepoint(self.mouse),
                                   on=bool(op.action), size=20)
            T.text(surf, "Клик или Shift · осмотреть", (485,673), 15, DIM)
            if self.back:
                T.text(surf, "‹ Назад · Esc", (54,708), 18, PAPER)
            if self.reading:
                self.reading.draw(surf, self.mouse)
            return
        x,y,w = 774, 260, 419
        if op.card:
            keys = op.preview or tuple(m["key"] for m in j.slots(op.card))
            draw_face(surf, pygame.Rect(487,244,249,374), op.card, keys, journey=j)
            T.text(surf, "Shift · рассмотреть карту", (611,650), 15, GREEN, center=True)
            subtitle = op.card.name if op.card.name != op.title else op.label
            if subtitle:
                T.text(surf, T.wrap(subtitle, 17, w)[0], (x,y-32), 17, GREEN)
        elif op.art:
            img = illustrations.get(op.art, "act", (534, 356), hd=True)
            surf.blit(img, (475,235), (124,0,286,355))
        else:
            x,w = 503,650
        y = lines(surf, op.title, x,y,w,28,PAPER,True)+8
        pygame.draw.line(surf, GOLD, (x,y),(x+w-15,y))
        y = lines(surf, op.text, x,y+18,w,19,PAPER, bottom=625 if op.card and not op.hosts else None)+14
        if op.hosts:
            old = [SEALS[m["key"]].name for m in j.slots(op.card)]
            y = lines(surf, "Сейчас   " + (" + ".join(old) or "Свободное гнездо"), x,y,w,16,DIM)
            lines(surf, "После   " + " + ".join(SEALS[k].name for k in op.preview), x,y+6,w,17,GREEN,True)
            n = self.host_indices.get(self.index,0)
            T.text(surf, "Карта для печати", (780,522), 15,GOLD)
            T.text(surf,f"{self.game.journey.card_label(op.card)}  ·  {n+1}/{len(op.hosts)}",
                   (984,571),17,PAPER,True,center=True)
            if len(op.hosts)>1:
                for rect,text in ((self.PREV_HOST,"‹"),(self.NEXT_HOST,"›")):
                    button(surf,rect,text,rect.collidepoint(self.mouse),size=22)
        if op.route:
            self.draw_route(surf, op.route)
        btn = self.CONFIRM
        button(surf,btn,op.button,btn.collidepoint(self.mouse),on=bool(op.action),size=20)
        if self.back:
            T.text(surf, "‹ Назад · Esc", (54,708), 18, PAPER)
        controls = "↑ ↓ · награда      ← → · карта      Enter · выбор" if op.hosts else "↑ ↓ или колесо · просмотр      Enter · выбор"
        T.text(surf, controls, (999,739), 15, DIM, center=True)
        if self.reading:
            self.reading.draw(surf, self.mouse)


class DeckJournal(Page):
    CLOSE = pygame.Rect(1055, 720, 185, 45)

    def __init__(self, game, options, close):
        super().__init__(game, "Дневник вылазки", "", options, close)
        cards = [i for i, op in enumerate(options) if op.card]
        self.faces = card_grid(cards, pygame.Rect(50, 140, 836, 488))
        others = [i for i, op in enumerate(options) if not op.card]
        width = min(206, (836-8*(len(others)-1))//len(others))
        self.extras = [(pygame.Rect(50+n*(width+8), 647, width, 43), i) for n,i in enumerate(others)]
        self.restart = None
        self.restart_rect = pygame.Rect(826, 720, 210, 45)
        self.close_text = "Вернуться · Esc"
        self.history_option = None
        self.history = ()
        self.history_offset = 0
        self.history_x = 918
        self.opening = None
        self.opening_action = None
        self.opening_button = pygame.Rect(0, 0, 0, 0)
        self.summary = None
        self.hist_scroll = self.hist_target = 0.0
        self.hist_max = 0

    def update(self, dt):
        self.hist_scroll = ease_scroll(self.hist_scroll, max(0.0, min(float(self.hist_max), self.hist_target)), dt)

    def relayout(self, width, height):
        self.panel_w = max(322, min(400, round(width * 0.25)))
        self.history_x = width - 20 - self.panel_w
        self.left_end = self.history_x - 14
        if width - 1280 != self.extra_width or getattr(self, "faces_width", None) != self.left_end:
            cards = [i for i, op in enumerate(self.options) if op.card]
            self.faces = card_grid(cards, pygame.Rect(50, 140, self.left_end - 70, 488))
            self.faces_width = self.left_end
        super().relayout(width, height)
        self.CLOSE = type(self).CLOSE.move(self.extra_width, 0)
        self.restart_rect = pygame.Rect(width-454, 720, 210, 45)
        self.opening_button = pygame.Rect(self.history_x+20, 196, self.panel_w-40, 40)

    def handle(self, ev):
        if self.reading:
            super().handle(ev)
            return
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
            hit = next((i for rect,i in self.faces+self.extras if rect.collidepoint(ev.pos)), None)
            if hit is not None:
                self.select(hit)
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.back()
            elif ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_RETURN, pygame.K_KP_ENTER):
                if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.index == self.history_option and self.opening_action:
                    self.opening_action()
                else:
                    self.inspect()
            elif ev.key in (pygame.K_LEFT, pygame.K_UP, pygame.K_RIGHT, pygame.K_DOWN, pygame.K_TAB):
                self.select(self.index + (-1 if ev.key in (pygame.K_LEFT, pygame.K_UP) else 1))
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.opening_action and self.index == self.history_option and self.opening_button.collidepoint(ev.pos):
                self.pressed_button = self.opening_button
            elif self.CLOSE.collidepoint(ev.pos):
                self.pressed_button = self.CLOSE
            elif self.restart and self.restart_rect.collidepoint(ev.pos):
                self.pressed_button = self.restart_rect
            elif any(r.collidepoint(ev.pos) for r, _ in self.faces):
                self.inspect()
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.pressed_button:
            button, self.pressed_button = self.pressed_button, None
            if button.collidepoint(ev.pos):
                (self.back if button == self.CLOSE else self.opening_action
                 if button == self.opening_button else self.restart)()
        elif ev.type == pygame.MOUSEWHEEL:
            if self.index == self.history_option and self.mouse[0] >= self.history_x:
                self.hist_target = max(0.0, min(float(self.hist_max), self.hist_target - ev.y * 64))
            else:
                self.select(self.index-ev.y)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        j = self.game.journey
        draw_backdrop(surf, j.chapter)
        T.text(surf, j.sortie.name, (40,18), 16,GOLD,True)
        T.text(surf, self.title, (38,41), 38,PAPER,True)
        if not self.lead:
            T.text(surf, f"Карт в колоде · {len(self.faces)}", (650,58), 19,GREEN,True)
        if self.lead:
            T.text(surf, self.lead, (40,91), 15, PAPER)
        frame(surf, pygame.Rect(31, 111, self.left_end - 31, 595))
        frame(surf, pygame.Rect(self.history_x, 111, self.panel_w, 595))
        op = self.current()
        for rect, i in self.faces:
            card = self.options[i].card
            draw_face(surf, rect, card, j.slots(card), journey=j)
            if i == self.index:
                pygame.draw.rect(surf,GOLD,rect.inflate(5,5),3,border_radius=5)
        for rect, i in self.extras:
            button(surf,rect,self.options[i].title,i==self.index,size=16)
        x = self.history_x + 20
        tw = self.panel_w - 40
        y = 134
        if op.card:
            marks = tuple(m["key"] for m in j.slots(op.card))
            pw = min(260, self.panel_w - 44)
            ph = round(pw * 1.5)
            px = self.history_x + (self.panel_w - pw) // 2
            draw_face(surf, pygame.Rect(px, 133, pw, ph), op.card, marks, journey=j)
            y = 133 + ph + 12
        if self.index == self.history_option and self.opening:
            y = lines(surf, self.opening, x, y, tw, 20, GOLD, True)
            button(surf, self.opening_button, getattr(self, "opening_label", "К новой вылазке"), self.opening_button.collidepoint(self.mouse))
            y = 265
        y = lines(surf, op.title, x, y, tw, 20, GOLD, True)
        if self.index == self.history_option:
            if self.summary:
                y = lines(surf, self.summary, x, y+5, tw, 16, GREEN, True)
            hist_top = max(y + 8, 154)
            hist_bottom = 570
            wrapped = []
            for i, item in enumerate(self.history, 1):
                wrapped.extend(T.wrap(f"{i}. {item}", 14, tw))
            self.hist_max = max(0, len(wrapped) * 19 - (hist_bottom - hist_top))
            self.hist_target = max(0.0, min(float(self.hist_max), self.hist_target))
            self.hist_scroll = max(0.0, min(float(self.hist_max), self.hist_scroll))
            view = pygame.Rect(x, hist_top, tw, max(10, hist_bottom - hist_top))
            if wrapped:
                previous = surf.get_clip()
                surf.set_clip(view.clip(previous))
                ly = view.y - round(self.hist_scroll)
                for line in wrapped:
                    if ly + 19 >= view.y and ly <= view.bottom:
                        T.text(surf, line, (x, ly), 14, PAPER)
                    ly += 19
                surf.set_clip(previous)
                T.scroll_track(surf, view.move(0, 0), self.hist_scroll, self.hist_max)
            else:
                T.text(surf, "Усиления появятся здесь после первых наград.", (x, hist_top), 15, DIM)
            build = {}
            if j.run:
                for c in j.run.deck:
                    for m in j.slots(c):
                        name = SEALS[m["key"]].name
                        build[name] = build.get(name, 0) + 1
            by = 584
            if build:
                T.text(surf, "Печати колоды", (x, by), 15, GOLD, True)
                by += 20
                entries = sorted(build.items(), key=lambda item: (-item[1], item[0]))
                for name, count in entries[:3]:
                    if by > 644:
                        break
                    T.text(surf, name + (f"  ×{count}" if count > 1 else ""), (x, by), 14, PAPER)
                    by += 18
                if len(entries) > 3 and by <= 644:
                    T.text(surf, f"и ещё {len(entries) - 3} · смотри карты", (x, by), 14, DIM)
        else:
            lines(surf, op.text, x, y+5, tw, 16, PAPER, bottom=691)
        T.text(surf, "Клик или Shift · рассмотреть карту", (50,733), 17, DIM)
        button(surf,self.CLOSE,self.close_text,self.CLOSE.collidepoint(self.mouse),size=16)
        if self.restart:
            button(surf,self.restart_rect,"Повторить вылазку",self.restart_rect.collidepoint(self.mouse),size=16)
        if self.reading:
            self.reading.draw(surf,self.mouse)
