"""Враги первых биомов подземелий Рощи: «Лесная поляна» и «Заросшие руины».

В каждом биоме четыре обычные роли и страж. Тактики собраны из готовых кирпичей боя
(`charge`, `zone`, `heal`, `guard`, `block`, `shot`) и одной подписи врага; резистов
и типов урона здесь намеренно нет.
"""
from copy import deepcopy

GLADE_GUARDIAN = "glade_guardian"
GLADE_POOL = ("glade_boar", "glade_beetle", "glade_shaman", "glade_archer")
RUINS_GUARDIAN = "ruins_guardian"
RUINS_POOL = ("ruins_banshee", "ruins_ghoul", "ruins_golem", "ruins_archer")

GLADE_ENEMIES = {
    "glade_boar": {
        "name": "Колючий кабан",
        "sprite": "thorn_beast",
        "hp": 44,
        "speed": 2,
        "spikes": 2,
        "role_name": "Громила",
        "tactic": "Таран по прямой",
        "cycle": [
            {"kind": "charge", "name": "Таран клыками", "dmg": 10, "range": 4, "push": 1},
            {"kind": "melee", "name": "Тяжёлый удар", "dmg": 8},
        ],
        "about": "Громила. Разгоняется по прямой и таранит с отбрасыванием; колючки ранят того, кто бьёт вплотную. "
                 "Уйди с линии тарана.",
        "about_base": "Громила. Таран по прямой с отбрасыванием; колючки ранят вплотную.",
    },
    "glade_beetle": {
        "name": "Огненный жук",
        "sprite": "beetle",
        "hp": 30,
        "speed": 4,
        "keep_range": 3,
        "role_name": "Скирмишер",
        "tactic": "Огненный налёт",
        "cycle": [
            {"kind": "charge", "name": "Огненный наскок", "dmg": 7, "range": 5},
            {"kind": "block", "name": "Жаркий панцирь", "n": 4},
        ],
        "on_death": {"fire_cell": True},
        "about": "Скирмишер. Наскакивает по линии, а затем отходит на дистанцию; при смерти оставляет горящую клетку. "
                 "Догоняй в упор или лови в зоне.",
        "about_base": "Скирмишер. Наскок по линии, отход на дистанцию; при смерти оставляет огонь.",
    },
    "glade_shaman": {
        "name": "Жаба-шаман",
        "sprite": "frog_shaman",
        "hp": 38,
        "speed": 2,
        "keep_range": 3,
        "smart": "shaman",
        "role_name": "Поддержка",
        "tactic": "Болотный обряд",
        "moves": {
            "heal": {"kind": "heal", "name": "Болотное исцеление", "n": 8, "vfx": "frog_heal"},
            "splash": {"kind": "zone", "name": "Брызги трясины", "dmg": 4, "r": 1, "shape": "target",
                       "add": [{"op": "poison", "n": 2}], "range": 6, "vfx": "mud_splash"},
        },
        "about": "Поддержка. Лечит самого раненого союзника, иначе травит героя облаком вокруг него. "
                 "Сначала доберись до шамана или вымани лечение.",
        "about_base": "Поддержка. Лечит раненых союзников, иначе травит зону вокруг героя.",
    },
    "glade_archer": {
        "name": "Болотный стрелок",
        "sprite": "bog_archer",
        "hp": 34,
        "speed": 3,
        "keep_range": 4,
        "role_name": "Артиллерия",
        "tactic": "Пристрелка",
        "cycle": [
            {"kind": "zone", "name": "Пристрельный выстрел", "dmg": 12, "shape": "cell", "vfx": "aimed_shot"},
            {"kind": "shot", "name": "Выстрел", "dmg": 6, "range": 6},
            {"kind": "shot", "name": "Выстрел", "dmg": 6, "range": 6},
        ],
        "about": "Артиллерия. Сначала метит клетку героя — уйди с неё; затем стреляет на 6 клеток по линии обзора. "
                 "Держит дистанцию и слаб в упор.",
        "about_base": "Артиллерия. Метит клетку, затем стреляет на 6 клеток; держит дистанцию.",
    },
    GLADE_GUARDIAN: {
        "name": "Древень-хранитель",
        "sprite": "treant",
        "hp": 128,
        "speed": 2,
        "role_name": "Страж · Контролёр",
        "tactic": "Корни-путы",
        "cycle": [
            {"kind": "zone", "name": "Корни-путы", "dmg": 5, "r": 1, "shape": "target",
             "add": [{"op": "weak", "n": 1}], "hazard": "briar"},
            {"kind": "melee", "name": "Хлёст ветвей", "dmg": 12},
            {"kind": "guard", "name": "Кора и лоза", "n": 6, "r": 2},
            {"kind": "zone", "name": "Опавшие ветви", "dmg": 9, "r": 1, "shape": "self"},
        ],
        "about": "Страж поляны. Отмечает клетки вокруг героя корнями-терновником, затем бьёт ветвями и прикрывает "
                 "союзников корой. Уйди из зоны корней и атакуй в окно после удара.",
        "about_base": "Страж поляны — корни-путы вокруг героя, хлёст ветвей и кора союзникам. Уйди из зоны корней.",
    },
}

RUINS_ENEMIES = {
    "ruins_banshee": {
        "name": "Склепная банши",
        "sprite": "banshee",
        "hp": 36,
        "speed": 2,
        "keep_range": 3,
        "role_name": "Контролёр",
        "tactic": "Плач перекрёстком",
        "cycle": [
            {"kind": "zone", "name": "Плач перекрёстком", "dmg": 8, "shape": "cross",
             "add": [{"op": "weak", "n": 1}]},
            {"kind": "shot", "name": "Стонущий ветер", "dmg": 6, "range": 5},
        ],
        "about": "Контролёр. Отмечает крест из ряда и столбца через героя и накладывает слабость; иначе бьёт "
                 "ветром с дистанции. Сойди с линии креста или закройся щитом.",
        "about_base": "Контролёр. Плач крестом через героя со слабостью; держит дистанцию.",
    },
    "ruins_ghoul": {
        "name": "Трупоед-падальщик",
        "sprite": "ghoul",
        "hp": 34,
        "speed": 4,
        "steal": True,
        "role_name": "Амбашер",
        "tactic": "Липкая хватка",
        "cycle": [
            {"kind": "melee", "name": "Внезапный укус", "dmg": 8},
            {"kind": "melee", "name": "Рвать", "dmg": 7},
        ],
        "about": "Амбашер. Быстро подкрадывается и вцепляется: удар крадёт карту из колоды — она вернётся, когда он "
                 "умрёт. Не подпускай его к себе.",
        "about_base": "Амбашер. Быстрый; удар крадёт карту из колоды до его смерти.",
    },
    "ruins_golem": {
        "name": "Костяной голем",
        "sprite": "bone_golem",
        "hp": 66,
        "speed": 2,
        "role_name": "Громила",
        "tactic": "Костяной таран",
        "cycle": [
            {"kind": "charge", "name": "Костяной таран", "dmg": 12, "range": 4, "push": 1},
            {"kind": "melee", "name": "Дробящий кулак", "dmg": 11},
        ],
        "about": "Громила. Разгоняется по прямой и таранит с отбрасыванием, затем бьёт тяжёлым кулаком. "
                 "Уйди с линии тарана и атакуй между ударами.",
        "about_base": "Громила. Таран по прямой с отбрасыванием и тяжёлый кулак; уйди с линии.",
    },
    "ruins_archer": {
        "name": "Скелет-лучник",
        "sprite": "skeleton_archer",
        "hp": 32,
        "speed": 3,
        "keep_range": 4,
        "role_name": "Артиллерия",
        "tactic": "Прострел коридора",
        "cycle": [
            {"kind": "zone", "name": "Прострел коридора", "dmg": 10, "shape": "beam", "vfx": "aimed_shot"},
            {"kind": "shot", "name": "Костяная стрела", "dmg": 6, "range": 6},
            {"kind": "shot", "name": "Костяная стрела", "dmg": 6, "range": 6},
        ],
        "about": "Артиллерия. Простреливает линию от себя через героя до стены, затем стреляет на 6 клеток. "
                 "Сойди с луча или подойди вплотную.",
        "about_base": "Артиллерия. Прострел линии через героя, затем выстрелы на 6 клеток; держит дистанцию.",
    },
    RUINS_GUARDIAN: {
        "name": "Пробуждённый страж",
        "sprite": "crypt_warden",
        "hp": 136,
        "speed": 2,
        "role_name": "Страж · Контролёр",
        "tactic": "Обвал плит",
        "cycle": [
            {"kind": "zone", "name": "Обвал плит", "dmg": 7, "r": 1, "shape": "target",
             "add": [{"op": "weak", "n": 1}]},
            {"kind": "melee", "name": "Дробящий кулак", "dmg": 12},
            {"kind": "guard", "name": "Каменная корка", "n": 6, "r": 2},
            {"kind": "zone", "name": "Сотрясение", "dmg": 9, "r": 1, "shape": "self"},
        ],
        "about": "Страж руин. Обрушивает плиты вокруг героя и накладывает слабость, затем бьёт кулаком и прикрывает "
                 "союзников каменной коркой. Уйди из зоны обвала и атакуй в окно после удара.",
        "about_base": "Страж руин — обвал плит вокруг героя, дробящий кулак и каменная корка союзникам.",
    },
}


def register_glade_enemies(journey):
    """Добавить описания врагов поляны и руин в данные забега, не меняя общий data/deck/enemies.json."""
    enemies = journey.run.data.setdefault("enemies", {}).setdefault("enemies", {})
    for eid, spec in (*GLADE_ENEMIES.items(), *RUINS_ENEMIES.items()):
        enemies[eid] = deepcopy(spec)
    return GLADE_ENEMIES
