"""Главы 3–5 «Спуска»: Склеп нежити, Ледяные перевалы и Грозовая степь.

Данные берутся из экспедиции (data/expedition_crypt.json, data/encounters.json) и
переводятся в формат «Спуска»: три этажа, пять обычных боёв, две элиты и страж
на каждом. Нежить Склепа поднимается, если её не добить огнём; на Перевалах
лёд и лавины; в Степи молнии и порывы ветра.

Запуск: python tools/descent_chapter3_5.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from descent_chapter1 import K, M, S, Z  # noqa: E402

D = os.path.join(ROOT, "data", "deck")


def B(name, dmg, n, **kw):
    """Удар и щит себе."""
    return M(name, dmg, add=[{"op": "block", "n": n}], **kw)


# ---------------------------------------------------------------- Склеп нежити
CRYPT = {
    "skeleton": dict(name="Скелет-воин", sprite="skeleton", hp=26, speed=2,
                     cycle=[M("Ржавый клинок", 7), B("Костяной щит", 5, 5)],
                     about="Нежить: встаёт с 25% HP, если не горит. Огонь не даёт подняться."),
    "skeleton_archer": dict(name="Скелет-лучник", sprite="skeleton_archer", hp=20, speed=3, keep_range=4,
                            cycle=[K("aim", "Натянуть тетиву", mult=2), S("Костяная стрела", 6, 5)],
                            about="Стреляет с 5 клеток; после прицела — вдвое. Нежить."),
    "crypt_ghoul": dict(name="Упырь", sprite="ghoul", hp=30, speed=3,
                  cycle=[M("Гнилые когти", 6, add=[{"op": "poison", "n": 2}]), M("Укус", 8, drain=True)],
                  about="Травит когтями и пьёт кровь укусом."),
    "necromancer": dict(name="Некромант", sprite="necromancer", hp=24, speed=2, keep_range=4,
                        cycle=[K("summon", "Поднять скелета", unit="skeleton", n=1), S("Тёмная стрела", 6, 5),
                               K("hex", "Проклятие", n=1)],
                        about="Поднимает скелетов, бьёт тьмой и отнимает карту на ход."),
    "banshee": dict(name="Банши", sprite="banshee", hp=20, speed=3, keep_range=3,
                    cycle=[K("roar", "Вопль", weak=1, r=4), S("Скорбь", 6, 5), K("veil", "Бесплотность")],
                    about="Вопль ослабляет, скорбь бьёт издали, бесплотность прячет от выстрелов."),
    "bone_golem": dict(name="Костяной голем", sprite="bone_golem", hp=48, speed=2,
                       cycle=[M("Костяной кулак", 10), B("Костяная броня", 6, 9)],
                       about="Нежить: встаёт с 25% HP, если не горит. Броня после удара."),
    "wraith": dict(name="Призрак", sprite="wraith", hp=26, speed=4,
                   cycle=[M("Призрачный хлыст", 8, drain=True), K("veil", "Раствориться")],
                   about="Пьёт жизнь хлыстом и растворяется в темноте."),
    "grave_hound": dict(name="Могильный пёс", sprite="frost_wolf", hp=22, speed=4,
                        cycle=[K("charge", "Прыжок из тьмы", dmg=7, range=5, push=1),
                               M("Укус", 6, add=[{"op": "poison", "n": 1}])],
                        about="Быстрый: прыгает по линии и травит укусом."),
    "death_knight": dict(name="Рыцарь смерти", sprite="death_knight", hp=66, speed=3, elite=True,
                         cycle=[M("Чёрный клинок", 11), B("Щит тьмы", 8, 10),
                                K("charge", "Рывок", dmg=10, range=5, push=1)],
                         about="Элита. Нежить: встаёт, если не горит. Рывок по линии."),
    "crypt_abbot": dict(name="Аббат-нежить", sprite="crypt_abbot", hp=92, speed=2, keep_range=4,
                        elite=True, boss=True,
                        cycle=[K("summon", "Поднять паству", unit="skeleton", n=2),
                               Z("Волна скверны", 8, 1, range=6), S("Тёмное пламя", 9, 5)],
                        phases=[{"at": 0.5, "name": "Паства восстаёт",
                                 "enter": [K("summon", "Костяные лучники", unit="skeleton_archer", n=2)],
                                 "cycle": [Z("Волна скверны", 10, 1, range=6), S("Тёмное пламя", 11, 5),
                                           K("hex", "Печать аббата", n=1, weak=1, r=5)]}],
                        about="Страж оссуария. Поднимает паству; на половине HP зовёт лучников."),
    "crypt_warden": dict(name="Хранитель колодца", sprite="crypt_warden", hp=108, speed=2, keep_range=3,
                         elite=True, boss=True,
                         cycle=[K("pull", "Цепь колодца", dmg=7, range=5, n=3), M("Удар цепью", 12),
                                K("drown", "Утащить в колодец", n=1), K("hex", "Тёмный омут", n=1)],
                         phases=[{"at": 0.5, "name": "Колодец открывается",
                                  "enter": [K("summon", "Утопленники", unit="skeleton", n=2)],
                                  "cycle": [K("pull", "Цепь колодца", dmg=9, range=5, n=3),
                                            M("Удар цепью", 14), K("drown", "На дно", n=2)]}],
                         about="Страж катакомб. Цепью тянет к себе, утаскивает карты на дно."),
    "lich": dict(name="Лич", sprite="lich", hp=135, speed=2, keep_range=4, elite=True, boss=True, final=True,
                 cycle=[Z("Ледяной вихрь", 10, 1, range=6), K("summon", "Восстание", unit="skeleton", n=2),
                        S("Палец смерти", 12, 6), K("hex", "Печать лича", n=1, weak=1, r=6)],
                 phases=[{"at": 0.6, "name": "Филактерия",
                          "enter": [K("summon", "Костяные стражи", unit="skeleton_archer", n=2)],
                          "cycle": [Z("Ледяной вихрь", 12, 2, range=7), S("Палец смерти", 14, 6),
                                    M("Вытянуть жизнь", 13, drain=True)]},
                         {"at": 0.3, "name": "Последняя печать",
                          "enter": [K("rally", "Сила мёртвых", n=2, r=9)],
                          "cycle": [Z("Смерть приходит", 16, 1, range=7), M("Коса лича", 15),
                                    K("summon", "Восстание", unit="death_knight", n=1)]}],
                 about="Босс главы. Три фазы: вихрь, филактерия и последняя печать."),
}

CRYPT_FLOORS = [
    {"name": "Оссуарий", "pools": {
        "battle": [
            {"name": "Костяные полки", "maps": ["crypt_0"], "enemies": ["skeleton", "skeleton", "skeleton_archer", "crypt_ghoul"]},
            {"name": "Галерея гробов", "maps": ["crypt_1"], "enemies": ["skeleton_archer", "necromancer", "crypt_ghoul", "grave_hound"]},
            {"name": "Зал плача", "maps": ["crypt_2"], "enemies": ["banshee", "skeleton", "skeleton_archer"]},
            {"name": "Ограда кладбища", "maps": ["crypt_5"], "enemies": ["grave_hound", "grave_hound", "crypt_ghoul", "skeleton"]},
            {"name": "Часовня", "maps": ["crypt_6"], "enemies": ["necromancer", "skeleton", "skeleton", "banshee"]},
        ],
        "elite": [
            {"name": "Рыцарский склеп", "maps": ["crypt_4"], "enemies": ["death_knight", "skeleton_archer", "skeleton"]},
            {"name": "Костяной голем", "maps": ["crypt_2"], "enemies": ["bone_golem", "crypt_ghoul", "skeleton"]},
        ],
        "boss": [{"name": "Склеп аббата", "maps": ["crypt_7"], "enemies": ["crypt_abbot", "skeleton", "skeleton_archer"]}],
    }},
    {"name": "Нижние катакомбы", "pools": {
        "battle": [
            {"name": "Колодец душ", "maps": ["crypt_3"], "enemies": ["wraith", "crypt_ghoul", "necromancer", "skeleton"]},
            {"name": "Галерея гробов", "maps": ["crypt_1"], "enemies": ["bone_golem", "skeleton_archer", "skeleton", "banshee"]},
            {"name": "Зал плача", "maps": ["crypt_2"], "enemies": ["banshee", "banshee", "crypt_ghoul", "grave_hound"]},
            {"name": "Забытые ниши", "maps": ["crypt_0"], "enemies": ["wraith", "wraith", "necromancer", "skeleton"]},
            {"name": "Часовня тьмы", "maps": ["crypt_6"], "enemies": ["necromancer", "bone_golem", "crypt_ghoul", "skeleton_archer"]},
        ],
        "elite": [
            {"name": "Чертог рыцаря", "maps": ["crypt_4"], "enemies": ["death_knight", "death_knight", "skeleton"]},
            {"name": "Костяная стража", "maps": ["crypt_3"], "enemies": ["bone_golem", "bone_golem", "banshee"]},
        ],
        "boss": [{"name": "Колодец душ", "maps": ["crypt_8"], "enemies": ["crypt_warden", "wraith", "skeleton"]}],
    }},
    {"name": "Трон лича", "pools": {
        "battle": [
            {"name": "Печать смерти", "maps": ["crypt_3"], "enemies": ["death_knight", "wraith", "skeleton", "skeleton_archer"]},
            {"name": "Костяной двор", "maps": ["crypt_2"], "enemies": ["bone_golem", "necromancer", "banshee", "crypt_ghoul"]},
            {"name": "Тёмный омут", "maps": ["crypt_8"], "enemies": ["wraith", "wraith", "grave_hound", "grave_hound"]},
            {"name": "Усыпальница", "maps": ["crypt_1"], "enemies": ["banshee", "necromancer", "death_knight", "skeleton"]},
            {"name": "Последняя стража", "maps": ["crypt_7"], "enemies": ["bone_golem", "skeleton_archer", "skeleton_archer", "crypt_ghoul"]},
        ],
        "elite": [
            {"name": "Два рыцаря", "maps": ["crypt_4"], "enemies": ["death_knight", "death_knight", "wraith"]},
            {"name": "Костяной исполин", "maps": ["crypt_0"], "enemies": ["bone_golem", "bone_golem", "death_knight"]},
        ],
        "boss": [{"name": "Трон лича", "maps": ["crypt_9"], "enemies": ["lich", "death_knight", "skeleton_archer"]}],
    }},
]


# ------------------------------------------------------------ Ледяные перевалы
PASS = {
    "ice_archer": dict(name="Ледяной стрелок", sprite="ice_archer", hp=20, speed=3, keep_range=5,
                       cycle=[K("aim", "Прицел", mult=2), S("Ледяная стрела", 6, 5, add=[{"op": "frost", "n": 1}])],
                       about="Стреляет с 5 клеток; после прицела — вдвое, накладывает мороз."),
    "frost_wolf": dict(name="Морозный волк", sprite="frost_wolf", hp=24, speed=4,
                       cycle=[M("Морозный укус", 6, add=[{"op": "frost", "n": 1}]),
                              K("charge", "Прыжок", dmg=7, range=4, push=1)],
                       about="Быстрый: кусает с морозом и прыгает по линии."),
    "frost_shaman": dict(name="Шаман инея", sprite="frost_shaman", hp=22, speed=2, keep_range=4,
                         cycle=[K("heal", "Иней-лекарь", n=7), Z("Стужа", 5, 1, range=5, add=[{"op": "frost", "n": 2}]),
                                K("guard", "Ледяная стена", n=5, r=2)],
                         about="Лечит своих, студит зону и прикрывает соседей льдом."),
    "yeti": dict(name="Йети", sprite="yeti", hp=40, speed=3,
                 cycle=[M("Лапа", 9), B("Мохнатая шкура", 7, 6), K("roar", "Рёв", weak=1, r=3)],
                 about="Тяжёлый: бьёт лапой, прикрывается шкурой, ревёт на слабость."),
    "yeti_alpha": dict(name="Вожак йети", sprite="yeti_alpha", hp=88, speed=3, elite=True, boss=True,
                       cycle=[M("Сокрушить", 11), K("charge", "Таран", dmg=10, range=5, push=2),
                              B("Ледяная шкура", 8, 8)],
                       phases=[{"at": 0.5, "name": "Ярость вожака",
                                "enter": [K("roar", "Рёв на весь перевал", weak=2, r=6)],
                                "cycle": [M("Сокрушить", 14), K("charge", "Таран", dmg=12, range=6, push=2),
                                          B("Ледяная шкура", 10, 10)]}],
                       about="Страж подножия. Таранит по линии; на половине HP ревёт на весь перевал."),
    "ice_witch": dict(name="Ледяная ведьма", sprite="ice_witch", hp=26, speed=2, keep_range=4,
                      cycle=[Z("Метель", 6, 1, range=6, add=[{"op": "frost", "n": 2}]), K("hex", "Сглаз", n=1),
                             S("Ледяное копьё", 7, 5)],
                      about="Метёт зону с морозом, сглазом отнимает карту, бьёт копьём."),
    "ice_golem": dict(name="Ледяной голем", sprite="ice_golem", hp=50, speed=1,
                      cycle=[M("Глыба", 11), B("Наледь", 9, 10)],
                      about="Медленный и прочный: после удара наращивает ледяную защиту."),
    "frost_wyrmling": dict(name="Морозный змей", sprite="frost_wyrmling", hp=32, speed=3,
                           cycle=[K("charge", "Ледяной рывок", dmg=8, range=5),
                                  M("Хвост", 7, add=[{"op": "frost", "n": 2}])],
                           about="Рывок по линии, хвост накладывает мороз."),
    "ice_queen": dict(name="Королева льда", sprite="ice_witch", hp=112, speed=2, keep_range=4, elite=True, boss=True,
                      cycle=[Z("Ледяная буря", 9, 2, range=7), K("summon", "Сосульки", unit="frost_wolf", n=2),
                             S("Копьё зимы", 10, 6), K("hex", "Поцелуй зимы", n=1, weak=1, r=6)],
                      phases=[{"at": 0.5, "name": "Сердце зимы",
                               "enter": [K("summon", "Ледяные волки", unit="frost_wolf", n=2)],
                               "cycle": [Z("Ледяная буря", 12, 2, range=7), S("Копьё зимы", 13, 6),
                                         K("hex", "Поцелуй зимы", n=2, weak=1, r=6)]}],
                      about="Страж ледника. Буря по зоне, сосульки, поцелуй зимы."),
    "frost_giant": dict(name="Ледяной великан", sprite="frost_giant", hp=145, speed=2, elite=True, boss=True, final=True,
                        cycle=[M("Дубина", 15), Z("Лавина", 12, 2, range=7), K("summon", "Сосульки", unit="frost_wolf", n=2),
                               B("Ледяная броня", 10, 12)],
                        phases=[{"at": 0.6, "name": "Ледник просыпается",
                                 "enter": [Z("Обвал", 10, 2, range=7), K("summon", "Сосульки", unit="frost_wyrmling", n=1)],
                                 "cycle": [M("Дубина", 17), Z("Лавина", 15, 2, range=7),
                                           K("charge", "Сход льда", dmg=13, range=6, push=2)]},
                                {"at": 0.3, "name": "Вечная мерзлота",
                                 "enter": [K("rally", "Сила льда", n=2, r=9)],
                                 "cycle": [Z("Ледяной обвал", 18, 2, range=7), M("Кулак зимы", 18),
                                           B("Вечная мерзлота", 12, 14)]}],
                        about="Босс главы. Три фазы: лавина, обвал и вечная мерзлота."),
}

PASS_FLOORS = [
    {"name": "Снежная тропа", "pools": {
        "battle": [
            {"name": "Снежная тропа", "maps": ["pass_0"], "enemies": ["ice_archer", "frost_wolf", "frost_wolf", "yeti"]},
            {"name": "Обледенелый мост", "maps": ["pass_1"], "enemies": ["ice_archer", "frost_shaman", "frost_wolf", "yeti"]},
            {"name": "Тропа волков", "maps": ["pass_6"], "enemies": ["frost_wolf", "frost_wolf", "frost_wolf", "frost_shaman"]},
            {"name": "Застава", "maps": ["pass_5"], "enemies": ["ice_archer", "ice_archer", "frost_wolf", "yeti"]},
            {"name": "Снежный карниз", "maps": ["pass_0", "pass_1"], "enemies": ["yeti", "frost_shaman", "ice_archer", "frost_wolf"]},
        ],
        "elite": [
            {"name": "Логово вожака", "maps": ["pass_4"], "enemies": ["yeti", "yeti", "frost_shaman"]},
            {"name": "Стая у моста", "maps": ["pass_1"], "enemies": ["frost_wolf", "frost_wolf", "frost_wolf", "ice_archer"]},
        ],
        "boss": [{"name": "Застава вожака", "maps": ["pass_5"], "enemies": ["yeti_alpha", "frost_wolf", "ice_archer"]}],
    }},
    {"name": "Ледник", "pools": {
        "battle": [
            {"name": "Ледник", "maps": ["pass_2"], "enemies": ["ice_witch", "frost_wyrmling", "ice_archer", "frost_wolf"]},
            {"name": "Пещера инея", "maps": ["pass_3"], "enemies": ["ice_golem", "frost_shaman", "yeti", "ice_archer"]},
            {"name": "Перевал бурь", "maps": ["pass_7"], "enemies": ["frost_wyrmling", "frost_wyrmling", "ice_witch", "frost_shaman"]},
            {"name": "Ледяной водопад", "maps": ["pass_8"], "enemies": ["ice_golem", "ice_archer", "frost_wolf", "yeti"]},
            {"name": "Трещина", "maps": ["pass_2", "pass_3"], "enemies": ["ice_witch", "ice_witch", "frost_wyrmling", "yeti"]},
        ],
        "elite": [
            {"name": "Ледяная кузня", "maps": ["pass_3"], "enemies": ["ice_golem", "ice_golem", "frost_shaman"]},
            {"name": "Свора змеев", "maps": ["pass_7"], "enemies": ["frost_wyrmling", "frost_wyrmling", "frost_wyrmling", "ice_witch"]},
        ],
        "boss": [{"name": "Трон королевы льда", "maps": ["pass_8"], "enemies": ["ice_queen", "frost_wolf", "frost_shaman"]}],
        "env": {"kind": "avalanche", "start": 3, "every": 4, "dmg": 8, "n": 3},
    }},
    {"name": "Вершина великана", "pools": {
        "battle": [
            {"name": "Вершина великана", "maps": ["pass_9"], "enemies": ["ice_witch", "ice_golem", "frost_wyrmling", "yeti"]},
            {"name": "Ледяной водопад", "maps": ["pass_8"], "enemies": ["frost_wyrmling", "frost_wyrmling", "ice_archer", "ice_archer"]},
            {"name": "Перевал бурь", "maps": ["pass_7"], "enemies": ["ice_golem", "ice_witch", "frost_shaman", "yeti"]},
            {"name": "Синий лёд", "maps": ["pass_2", "pass_3"], "enemies": ["ice_witch", "ice_witch", "ice_golem", "frost_wolf"]},
            {"name": "Последний подъём", "maps": ["pass_5", "pass_6"], "enemies": ["yeti", "yeti", "frost_wyrmling", "frost_shaman"]},
        ],
        "elite": [
            {"name": "Два голема", "maps": ["pass_3"], "enemies": ["ice_golem", "ice_golem", "ice_witch"]},
            {"name": "Белая стая", "maps": ["pass_6"], "enemies": ["frost_wyrmling", "frost_wyrmling", "yeti", "yeti"]},
        ],
        "boss": [{"name": "Вершина великана", "maps": ["pass_9"], "enemies": ["frost_giant", "ice_witch", "frost_wolf"]}],
        "env": {"kind": "avalanche", "start": 2, "every": 3, "dmg": 9, "n": 4},
    }},
]


# ------------------------------------------------------------- Грозовая степь
STEPPE = {
    "raider": dict(name="Налётчик", sprite="raider", hp=24, speed=4,
                   cycle=[K("charge", "Налёт", dmg=7, range=6, push=1), M("Сабля", 7)],
                   about="Врывается в тыл рывком по линии и рубит саблей."),
    "storm_hawk": dict(name="Буревестник", sprite="storm_hawk", hp=16, speed=4,
                       cycle=[M("Клюв", 4), K("charge", "Пикирование", dmg=6, range=5)],
                       about="Быстрый: клюёт и пикирует по линии."),
    "stormcaller": dict(name="Заклинатель бури", sprite="stormcaller", hp=24, speed=2, keep_range=5,
                        cycle=[Z("Молния", 6, 1, range=6), K("roar", "Гром", weak=1, r=3), S("Разряд", 6, 5)],
                        about="Бьёт молнией по зоне, громом ослабляет, разрядом достаёт издали."),
    "steppe_ogre": dict(name="Степной огр", sprite="steppe_ogre", hp=46, speed=2,
                        cycle=[M("Дубина", 10), B("Толстая шкура", 7, 8), K("charge", "Разбег", dmg=9, range=4, push=2)],
                        about="Тяжёлый: дубина, толстая шкура и разбег с толчком."),
    "thunder_elemental": dict(name="Громовой дух", sprite="thunder_elemental", hp=30, speed=3,
                              cycle=[S("Шаровая молния", 8, 5), K("veil", "Электрическое поле")],
                              about="Швыряет шаровую молнию и прячется в электрическом поле."),
    "wind_rider": dict(name="Ветряной всадник", sprite="wind_rider", hp=28, speed=4,
                       cycle=[K("charge", "Ветер в спину", dmg=8, range=6, push=2), S("Лук", 6, 4)],
                       about="Мчится по линии с толчком и стреляет на 4 клетки."),
    "warchief": dict(name="Вождь орды", sprite="warchief", hp=62, speed=3, elite=True,
                     cycle=[K("rally", "Клич", n=1, r=4), M("Кривая сабля", 10),
                            K("charge", "Конный налёт", dmg=9, range=5, push=1)],
                     about="Элита. Усиливает своих, рубит и врывается конным налётом."),
    "storm_herald": dict(name="Вестник бури", sprite="stormcaller", hp=96, speed=2, keep_range=5, elite=True, boss=True,
                         cycle=[Z("Гроза", 9, 1, range=7), K("summon", "Всадники", unit="raider", n=2),
                                S("Молния", 9, 6), K("roar", "Раскат", weak=1, r=5)],
                         phases=[{"at": 0.5, "name": "Небо отвечает",
                                  "enter": [K("summon", "Буревестники", unit="storm_hawk", n=2)],
                                  "cycle": [Z("Гроза", 11, 1, range=7), S("Молния", 11, 6),
                                            K("roar", "Раскат", weak=2, r=6)]}],
                         about="Страж высоких трав. Гроза по зоне, всадники и раскат."),
    "storm_champion": dict(name="Громовой чемпион", sprite="warchief", hp=112, speed=3, elite=True, boss=True,
                           cycle=[M("Сабля бури", 12), K("charge", "Небесный налёт", dmg=11, range=6, push=2),
                                  K("rally", "Клич орды", n=1, r=5), Z("Молния", 8, 1, range=6)],
                           phases=[{"at": 0.5, "name": "Ярость степи",
                                    "enter": [K("rally", "Клич орды", n=2, r=7)],
                                    "cycle": [M("Сабля бури", 15), K("charge", "Небесный налёт", dmg=13, range=6, push=2),
                                              Z("Молния", 10, 1, range=6)]}],
                           about="Страж грозового холма. Усиливает орду и рубит бурей."),
    "storm_khan": dict(name="Хан бури", sprite="storm_khan", hp=150, speed=3, elite=True, boss=True, final=True,
                       cycle=[Z("Гроза", 11, 1, range=7), K("summon", "Орда", unit="raider", n=2),
                              S("Молния хана", 12, 6), K("charge", "Небесный налёт", dmg=12, range=6, push=2)],
                       phases=[{"at": 0.6, "name": "Гроза встаёт",
                                "enter": [Z("Гроза", 8, 2, range=7), K("summon", "Всадники", unit="wind_rider", n=1)],
                                "cycle": [Z("Гроза", 14, 2, range=7), S("Молния хана", 15, 6),
                                          K("charge", "Небесный налёт", dmg=14, range=6, push=2)]},
                               {"at": 0.3, "name": "Сердце бури",
                                "enter": [K("rally", "Сила бури", n=2, r=9), K("summon", "Орда", unit="raider", n=2)],
                                "cycle": [Z("Сердце бури", 18, 2, range=7), M("Сабля хана", 18),
                                          K("summon", "Буревестники", unit="storm_hawk", n=2)]}],
                       about="Босс главы. Три фазы: гроза, всадники и сердце бури."),
}

STEPPE_FLOORS = [
    {"name": "Высокие травы", "pools": {
        "battle": [
            {"name": "Высокие травы", "maps": ["steppe_0"], "enemies": ["raider", "storm_hawk", "stormcaller", "steppe_ogre"]},
            {"name": "Курганы", "maps": ["steppe_1"], "enemies": ["raider", "raider", "storm_hawk", "stormcaller"]},
            {"name": "Кочевье", "maps": ["steppe_5"], "enemies": ["stormcaller", "steppe_ogre", "raider", "storm_hawk"]},
            {"name": "Солёное озеро", "maps": ["steppe_2"], "enemies": ["storm_hawk", "storm_hawk", "stormcaller", "steppe_ogre"]},
            {"name": "Тропа орды", "maps": ["steppe_0", "steppe_1"], "enemies": ["raider", "raider", "steppe_ogre", "stormcaller"]},
        ],
        "elite": [
            {"name": "Шатёр вождя", "maps": ["steppe_4"], "enemies": ["warchief", "raider", "storm_hawk"]},
            {"name": "Два огра", "maps": ["steppe_1"], "enemies": ["steppe_ogre", "steppe_ogre", "stormcaller"]},
        ],
        "boss": [{"name": "Кочевье вестника", "maps": ["steppe_5"], "enemies": ["storm_herald", "raider", "storm_hawk"]}],
        "env": {"kind": "gust", "start": 4, "every": 5, "n": 1},
    }},
    {"name": "Грозовой холм", "pools": {
        "battle": [
            {"name": "Грозовой холм", "maps": ["steppe_3"], "enemies": ["thunder_elemental", "stormcaller", "wind_rider", "steppe_ogre"]},
            {"name": "Солёное озеро", "maps": ["steppe_2"], "enemies": ["stormcaller", "stormcaller", "thunder_elemental", "raider"]},
            {"name": "Каменные бабы", "maps": ["steppe_6"], "enemies": ["wind_rider", "wind_rider", "storm_hawk", "steppe_ogre"]},
            {"name": "Брод", "maps": ["steppe_7"], "enemies": ["thunder_elemental", "thunder_elemental", "raider", "stormcaller"]},
            {"name": "Становище орды", "maps": ["steppe_8"], "enemies": ["wind_rider", "steppe_ogre", "stormcaller", "raider"]},
        ],
        "elite": [
            {"name": "Конный отряд", "maps": ["steppe_4"], "enemies": ["wind_rider", "wind_rider", "warchief"]},
            {"name": "Громовое гнездо", "maps": ["steppe_3"], "enemies": ["thunder_elemental", "thunder_elemental", "stormcaller"]},
        ],
        "boss": [{"name": "Каменные бабы", "maps": ["steppe_6"], "enemies": ["storm_champion", "raider", "stormcaller"]}],
        "env": {"kind": "storm", "start": 3, "every": 4, "dmg": 7, "n": 3},
    }},
    {"name": "Ставка хана", "pools": {
        "battle": [
            {"name": "Ставка хана", "maps": ["steppe_9"], "enemies": ["warchief", "wind_rider", "stormcaller", "steppe_ogre"]},
            {"name": "Становище орды", "maps": ["steppe_8"], "enemies": ["raider", "raider", "wind_rider", "stormcaller"]},
            {"name": "Брод", "maps": ["steppe_7"], "enemies": ["thunder_elemental", "steppe_ogre", "storm_hawk", "storm_hawk"]},
            {"name": "Грозовой холм", "maps": ["steppe_3"], "enemies": ["wind_rider", "wind_rider", "thunder_elemental", "stormcaller"]},
            {"name": "Последний стан", "maps": ["steppe_5", "steppe_6"], "enemies": ["warchief", "raider", "raider", "steppe_ogre"]},
        ],
        "elite": [
            {"name": "Два вождя", "maps": ["steppe_4"], "enemies": ["warchief", "warchief", "raider"]},
            {"name": "Громовой круг", "maps": ["steppe_3"], "enemies": ["thunder_elemental", "thunder_elemental", "wind_rider"]},
        ],
        "boss": [{"name": "Ставка хана", "maps": ["steppe_9"], "enemies": ["storm_khan", "warchief", "stormcaller"]}],
        "env": {"kind": "storm", "start": 2, "every": 3, "dmg": 8, "n": 4},
    }},
]


NEW = [
    {"_doc": "Глава 3 — Склеп нежити (tools/descent_chapter3_5.py): нежить встаёт, если не горит; три этажа.",
     "id": "crypt", "name": "Склеп нежити", "floors": CRYPT_FLOORS},
    {"_doc": "Глава 4 — Ледяные перевалы (tools/descent_chapter3_5.py): лёд, лавины и морозные враги.",
     "id": "pass", "name": "Ледяные перевалы", "floors": PASS_FLOORS},
    {"_doc": "Глава 5 — Грозовая степь (tools/descent_chapter3_5.py): молнии, ветер и налётчики.",
     "id": "steppe", "name": "Грозовая степь", "floors": STEPPE_FLOORS},
]

ORDER = ("swamp", "forge", "crypt", "pass", "steppe")


def main():
    p = os.path.join(D, "enemies.json")
    e = json.load(open(p, encoding="utf-8"))
    for ch in NEW:                                  # природа этажа — над пулами, а не отдельным «пулом»
        for floor in ch["floors"]:
            env = floor["pools"].pop("env", None)
            if env:
                floor["env"] = env
    e["enemies"].update({k: v for data in (CRYPT, PASS, STEPPE) for k, v in data.items()})
    chapters = e.get("chapters") or ([e["chapter"]] if e.get("chapter") else [])
    for ch in chapters:
        if not ch.get("id"):
            ch["id"] = {"Болото": "swamp", "Огненные кузни": "forge"}.get(ch.get("name"), ch.get("name"))
    by_id = {ch["id"]: ch for ch in chapters}
    by_id.update({ch["id"]: ch for ch in NEW})
    e["chapters"] = [by_id[i] for i in ORDER if i in by_id]
    e["floor"]["weights"]["elite"] = 14
    json.dump(e, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ok:", len(CRYPT) + len(PASS) + len(STEPPE), "врагов ·",
          len(CRYPT_FLOORS) + len(PASS_FLOORS) + len(STEPPE_FLOORS), "этажей ·",
          len(e["chapters"]), "глав")


if __name__ == "__main__":
    main()
