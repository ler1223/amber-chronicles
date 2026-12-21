"""Учебные колоды Эльфа, встречи трёх школ и пяти земель «Большой вылазки»."""
from dataclasses import dataclass
import random
from . import content as C


@dataclass(frozen=True)
class Lesson:
    name: str
    chapter: str
    theme: str
    lesson: str
    starter: tuple
    opening: tuple
    cards: tuple
    seals: tuple
    encounters: tuple
    support: tuple = ()
    neutral: tuple = ()

    @property
    def route(self):
        return tuple((kind, name) for kind, name, _ in self.encounters)


BASE = ("e_basic_attack", "e_basic_attack", "e_basic_move", "e_basic_move", "e_basic_defense")
GARDEN = Lesson(
    "Камышовая тропа", "swamp", "Сад и феи",
    "Посади терновник. Через три роста он ударит врага. Шаг с печатью «Уход за садом» ускоряет соседнее растение.",
    BASE + ("e_thorn_seed", "e_moon_flower", "e_basic_defense", "e_moon_arrow", "e_call_fae"),
    ("e_thorn_seed", "e_basic_move", "e_moon_arrow", "e_call_fae", "e_basic_defense"),
    ("e_hunting_vine", "e_glowing_moss", "e_thorn_garden", "e_world_tree", "e_living_hedge",
     "e_mushroom_web", "e_moon_wolf", "e_thorn_seed", "e_moon_flower", "e_firefly", "e_moon_shield", "e_pollen", *C.GARDEN_CARDS),
    ("care", "seed", "harvest", "pollen_chain", "trail", "charge", "moon", "call", "bond", "poise", "dew", *C.GARDEN_SEALS),
    (("battle", "Браконьеры", ()), ("battle", "Камыши", ()), ("battle", "Огненное гнездо", ()),
     ("elite", "Отряд Ржавых", ()), ("battle", "Комариная топь", ()), ("boss", "Трон короля слизней", ())),
    support=("e_crusher_root", "e_grove_gift", "e_fae_ring", "e_forest_rite", "e_beast_roots",
             "e_deer_guide", "e_astral_step", "e_thorn_court", "e_ancient_bark", "e_grove_heart"),
    neutral=("brace", "hook", "riposte", "lunge", "shield_ram", "n_czn_protective", "n_czn_precision", "sweep"))
WEAVE = Lesson(
    "Роща у склепа", "crypt", "Связь",
    "Подойди к врагу на 4 клетки и сыграй «Парные звёзды». Связь сбросит «Опавший лист», а Тишина бесплатно разыграет его атаку.",
    BASE + ("e_ariadne_thread", "e_twin_stars", "e_fallen_leaf", "e_moon_shield", "e_firefly"),
    ("e_ariadne_thread", "e_twin_stars", "e_fallen_leaf", "e_basic_attack", "e_moon_shield"),
    ("e_ariadne_thread", "e_twin_stars", "e_moon_bridge", "e_constellation", "e_link_break", "e_symbiosis",
     "e_fallen_leaf", "e_star_ash", "e_guiding_star", "e_grove_compass", "e_grove_echo", "e_dew", *C.WEAVE_CARDS),
    ("relay", "spool", "thread", "poise", "stride", "graft", "dew", "charge", "moon", "call", *C.WEAVE_SEALS),
    (("battle", "Зал плача", ("banshee", "skeleton")), ("battle", "Ограда кладбища", ("grave_hound", "crypt_ghoul", "banshee")),
     ("battle", "Костяные полки", ("skeleton", "skeleton_archer")), ("elite", "Рыцарский склеп", ("death_knight", "skeleton_archer")),
     ("battle", "Часовня", ("banshee", "grave_hound")), ("elite", "Костяной голем", ("bone_golem",)),
     ("battle", "Галерея гробов", ("skeleton_archer", "grave_hound", "crypt_ghoul")), ("boss", "Склеп аббата", ("crypt_abbot",))),
    support=("e_owl_herald", "e_mirage", "e_twoleaf", "e_sleep_mist", "e_fate_thread",
             "e_moon_moss", "e_ivy_graft", "e_eclipse", "e_fae_crown", "e_fae_roar"),
    neutral=("n_czn_adagio", "n_czn_reorganize", "n_czn_precision", "n_czn_rally", "lunge_rush",
             "n_czn_quick_shell", "n_czn_soul_riff", "n_hand_copy"))
FORGE = Lesson(
    "Пепельная кузня", "forge", "Сборка оружия",
    "Сыграй чертёж «Лунный серп». Его части попадут в добор и сброс. Собери их вместе в руке — они превратятся в оружие.",
    BASE + ("e_moon_scythe", "e_grove_compass", "e_twin_stars", "e_moon_arrow", "e_moon_shield"),
    ("e_moon_scythe", "e_grove_compass", "e_twin_stars", "e_moon_arrow", "e_basic_move"),
    ("e_light_shadow", "e_dawn_blade", "e_storm_spear", "e_moon_scythe", "e_grove_compass", "e_star_well",
     "e_morning_star", "e_moon_sight", "e_star_rain", "e_firefly", "e_bear_guard", "e_guiding_star", *C.FORGE_CARDS),
    ("magnet", "quench", "forge", "bellows", "charge", "dew", "stride", "poise", "moon", "graft", "call", *C.FORGE_SEALS),
    (("battle", "Псарня", ("ember_hound", "hammer_thrower")), ("battle", "Бунт рабов", ("slag_slave", "hammer_thrower", "apprentice")),
     ("battle", "Шлаковая яма", ("slag_thief", "ember_hound", "bellows_keeper")), ("elite", "Вольный голем", ("free_golem", "fire_imp")),
     ("battle", "Надсмотрщики", ("apprentice", "hammer_thrower")), ("battle", "Зал мехов", ("bellows_keeper", "slag_thief", "fire_imp")),
     ("elite", "Цепная бригада", ("chain_smith", "slag_slave")), ("battle", "Литейный пролёт", ("bellows_keeper", "ember_hound")),
     ("battle", "Мост над расплавом", ("hammer_thrower", "fire_imp", "slag_slave")), ("boss", "Двор надсмотрщика", ("overseer_groh",))),
    support=("e_moon_edge", "e_shield_echo", "e_full_moon", "e_power_graft", "e_boar_charge",
             "e_last_star", "e_thorn_graft", "e_parasite_flower", "e_astral_step", "e_forest_pact"),
    neutral=("charge", "wall_smash", "body_slam", "n_czn_pulverize", "n_czn_reorganize",
             "war_cry", "shield_ram", "n_czn_pierce"))

# Учебные школы (первый заход): фиксированные маршруты 6/8/10 боёв.
SCHOOLS = (GARDEN, WEAVE, FORGE)
PACKET_ANCHORS = ("e_thorn_seed", "e_twin_stars", "e_moon_scythe")
STARTING_MARKS = (("e_basic_move", "care"), ("e_twin_stars", "relay"), ("e_moon_scythe", "magnet"))
ENCOUNTER_HINTS = {
    "Псарня": "Гончая сближается, пока метатель готовит бросок. Добирай детали за укрытием.",
    "Бунт рабов": "Метатель сразу отмечает ряд удара. Можно сменить ряд или закрыться щитом.",
    "Огненное гнездо": "Жук наскакивает и отходит, кабан таранит по прямой. Уйди с линии тарана и не стой рядом с жуком.",
    "Отряд Ржавых": "Разведчики прикрывают друг друга. Выведи ближайшего из строя или раздели отряд посадками.",
    "Ограда кладбища": "Гончая сокращает дистанцию сама. Подпусти её на четыре клетки для Тишины.",
    "Рыцарский склеп": "Стрелок готовит залп, рыцарь наступает. Выбери, на кого потратить связанную руку.",
    "Двор надсмотрщика": "Подкрепление приходит, когда страж подтягивает цепью. После удара по ряду будет окно для оружия.",
    "Логово ужаса": "Отойди от размаха чудовища. В трофеях ищи печать для посадок.",
    "Костяной голем": "Каждую четверть здоровья голем роняет кости. Займи клетки или разбей кости до его восстановления.",
    "Трон короля слизней": "Прибереги удар по площади, пока король не разделится.",
    "Вольный голем": "Пусть таран уйдёт в стену или толкни туда голема. Без панциря он получает полный урон.",
    "Цепная бригада": "Кузнец связал тебя со своим бойцом. Уходи дальше трёх клеток, чтобы протащить его через огонь.",
}
FREE_HINTS = {
    **ENCOUNTER_HINTS,
    "Браконьеры": "Пастух двигает полосу тумана. Выйди из неё для усиления следующей атаки.",
    "Огненное гнездо": "Проведи кабана через споры или подожги грибницу рядом с врагами.",
    "Комариная топь": "Забери бутон шамана. Кровотечение, Яд и Горение обходят защиту роя.",
    "Зал плача": "Эхо банши бьёт по столбцу. Карты запрещённого типа усиливают её крик.",
    "Галерея гробов": "Займи могилы или убей некроманта, чтобы павшие не вернулись.",
    "Часовня": "Сыграй отмеченную карту третьей для повтора. Оставишь её в руке — потеряешь 4 HP.",
    "Костяные полки": "Чередуй типы карт, чтобы снять щит Зеркального рыцаря.",
    "Склеп аббата": "Карта с чернилами повторится, если сыграть её третьей. Оставишь в руке — потеряешь 4 HP.",
    "Литейный пролёт": "Шагом сдвинь бомбу под врага. Ударом взорви её до истечения таймера.",
    "Зал мехов": "Подвинь бомбу к противникам. Если в строю есть Мехоносец, он подожжёт фитиль в чётный ход.",
    "Бунт рабов": "Паразит взорвётся после пяти добранных карт. Направь взрыв на его союзников.",
    "Надсмотрщики": "Сторожевой глаз стреляет за первый основной розыгрыш с отмеченных клеток.",
    "Двор Королевы жаб": "Выйди из полосы тумана, чтобы отменить указ и усилить следующий удар.",
    "Трон Квакса": "Расчищай споры на пути к Сердцу. Огонь взрывает их.",
    "Колодец душ": "Хранитель сковывает карту. Разбей кристалл или наступи на него и сыграй карту бесплатно.",
    "Трон лича": "Сокрушай могилы или занимай их клетки, пока лич не восстановил армию.",
    "Литейная яма": "Сдвинь бомбы с общим фитилём к титану и выведи его с огня.",
    "Вознесение Владыки": "Бомбы движутся влево. Взорви их рядом с врагами до следующего сдвига.",
    "Снежная тропа": "Раздели стаю. Волки бьют сильнее, когда нападают вместе.",
    "Ледник": "Шагни на кристалл или разбей его, чтобы вернуть карту и сыграть бесплатно.",
    "Пещера инея": "Пожиратель перехватывает первое боевое заклинание. Убей его, чтобы выпустить чары.",
    "Ледяная кузня": "Чередуй типы карт против рыцаря. Перехвати ледяной оберег шамана.",
    "Синий лёд": "Мимик повторит урон твоей атаки по отмеченной клетке. Вымани туда врага.",
    "Свора змеев": "Змеи сбрасывают ледяные глыбы. Используй их как стены.",
    "Застава вожака": "Лавина сдвигается на ряд за ход. Направь под неё стаю.",
    "Трон королевы льда": "Освободи две карты из кристаллов, чтобы бесплатно сыграть их в этом ходу.",
    "Вершина великана": "Перед чётным ходом отойди от глыб или взорви их рядом с великаном.",
    "Высокие травы": "Разряд бьёт по линии громоотводов. Сдвинь их шагом или толчком.",
    "Грозовой холм": "Громовые духи оставляют заряды на месте попадания. Не стой на месте.",
    "Шатёр вождя": "Захвати знамя, чтобы получить защиту и сорвать усиление орды.",
    "Громовое гнездо": "Сдвигай громоотводы. Дуга и оставшиеся после выстрелов разряды бьют обе стороны.",
    "Кочевье вестника": "Ветер меняет направление каждый ход. Поставь противника у стены.",
    "Каменные бабы": "В обычном бою Кукловод связывает карты. В бою с чемпионом направь в него дугу.",
    "Ставка хана": "Перемещай громоотводы. Проведи линию молнии через противников.",
}
LESSON_TIPS = (
    ("Больше семян — больше целей для «Ухода за садом».", "Для цепочки созреваний посади два растения рядом."),
    ("Связь сбрасывает карты из руки. Тишина разыгрывает сброшенную карту бесплатно, если есть цель.",
     "«Звёздная эстафета» усиливает сброшенную атаку. Тишина использует бонус сразу."),
    ("Добор помогает собрать рассеянные детали в одной руке.", "Детали можно оставить в руке. Проверь в стопках, какой детали ещё не хватает."),
)


@dataclass(frozen=True)
class Land:
    """Земля «Большой вылазки»: свой пул встреч, элит, стражей и семейств печатей."""
    id: str
    name: str
    theme: str
    battles: tuple = ()
    elites: tuple = ()
    bosses: tuple = ()
    seal_families: tuple = ("step", "plant")


@dataclass(frozen=True)
class FreeBlock:
    """Пятёрка боёв одной земли в круге: 3 встречи, развилка элиты и страж."""
    land: Land
    encounters: tuple
    elites: tuple


# Сохранённые особые составы из учебных маршрутов (тот же бой в «Большой вылазке»).
_EXTRA = {e[1]: e[2] for lesson in SCHOOLS for e in lesson.encounters if e[2]}


def _encs(kind, names):
    return tuple((kind, name, _EXTRA.get(name, ())) for name in names)


def _lesson_battles(lesson):
    return tuple(e for e in lesson.encounters if e[0] == "battle")


def _lesson_elites(lesson):
    return tuple(e for e in lesson.encounters if e[0] == "elite")


# Все пять земель «Большой вылазки». Первые три — знакомые болото, склеп и кузни;
# к ним подключены готовые «Ледяные перевалы» и «Грозовая степь» из data/deck/enemies.json.
LANDS = (
    Land("swamp", "Болото", "Сад и феи",
         battles=_lesson_battles(GARDEN),
         elites=(("elite", "Отряд Ржавых", ()), ("elite", "Логово ужаса", ())),
         bosses=_encs("boss", ("Трон короля слизней", "Двор Королевы жаб", "Трон Квакса")),
         seal_families=("step", "plant")),
    Land("crypt", "Склеп нежити", "Связь",
         battles=_lesson_battles(WEAVE),
         elites=_lesson_elites(WEAVE),
         bosses=_encs("boss", ("Склеп аббата", "Колодец душ", "Трон лича")),
         seal_families=("spell", "linked")),
    Land("forge", "Огненные кузни", "Сборка оружия",
         battles=_lesson_battles(FORGE) + _encs("battle", ("Наёмные клинки",)),
         elites=_lesson_elites(FORGE),
         bosses=_encs("boss", ("Двор надсмотрщика", "Литейная яма", "Вознесение Владыки")),
         seal_families=("assembly", "step")),
    Land("pass", "Ледяные перевалы", "Стужа и лавины",
         battles=_encs("battle", (
             "Снежная тропа", "Обледенелый мост", "Тропа волков", "Застава", "Снежный карниз",
             "Ледник", "Пещера инея", "Перевал бурь", "Ледяной водопад", "Трещина",
             "Вершина великана", "Синий лёд", "Последний подъём", "Засада на перевале",
         )),
         elites=_encs("elite", ("Ледяная кузня", "Свора змеев")),
         bosses=_encs("boss", ("Застава вожака", "Трон королевы льда", "Вершина великана")),
         seal_families=("step", "spell")),
    Land("steppe", "Грозовая степь", "Гроза и налётчики",
         battles=_encs("battle", (
             "Высокие травы", "Курганы", "Кочевье", "Солёное озеро", "Тропа орды",
             "Грозовой холм", "Каменные бабы", "Брод", "Становище орды", "Ставка хана", "Последний стан",
             "Ловчие головы",
         )),
         elites=_encs("elite", ("Шатёр вождя", "Громовое гнездо")),
         bosses=_encs("boss", ("Кочевье вестника", "Каменные бабы", "Ставка хана")),
         seal_families=("linked", "assembly")),
)
LAND_BY_ID = {land.id: land for land in LANDS}
ELITE_BRANCHES = tuple(tuple(e[1] for e in land.elites) for land in LANDS)


def free_plan(seed):
    """Случайный круг «Большой вылазки»: все пять земель в случайном порядке.

    Каждая земля получает 3 случайные встречи из своего пула, пару элит для
    развилки и случайного стража из трёх готовых боссов. План детерминирован
    по seed, поэтому сохраняется/восстанавливается без хранения маршрута.
    """
    rng = random.Random(seed)
    order = list(LANDS)
    rng.shuffle(order)
    blocks = []
    for land in order:
        battles = tuple(rng.sample(land.battles, 3))
        elites = tuple(land.elites[:2])
        boss = rng.choice(land.bosses)
        encounters = (battles[0], battles[1], elites[0], battles[2], boss)
        blocks.append(FreeBlock(land, encounters, elites))
    return tuple(blocks)


def free_encounters(seed):
    return tuple(e for block in free_plan(seed) for e in block.encounters)


FREE = Lesson("Большая вылазка", "swamp", "Большая вылазка",
              "Пять земель в случайном порядке по пять боёв. Открой три блистера, замени базовые карты и выйди на тропу: каждые пять боёв — страж.",
              BASE + ("n_czn_soul_riff", "n_czn_precision", "n_czn_rally", "n_czn_pierce", "sweep"),
              ("e_basic_move", "e_basic_attack", "n_czn_precision", "n_czn_rally", "e_basic_defense"),
              (), (), free_encounters(0))
TRAILS = (*SCHOOLS, FREE)
