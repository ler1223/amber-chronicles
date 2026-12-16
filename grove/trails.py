"""Учебные колоды Эльфа и встречи трёх земель."""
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
    (("battle", "Браконьеры", ()), ("battle", "Камыши", ()), ("battle", "Огненное гнездо", ("beetle", "slime_small", "bog_archer")),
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

# Каждая пятёрка свободного похода заканчивается стражем своей земли.
SCHOOLS = (GARDEN, WEAVE, FORGE)
PACKET_ANCHORS = ("e_thorn_seed", "e_twin_stars", "e_moon_scythe")
STARTING_MARKS = (("e_basic_move", "care"), ("e_twin_stars", "relay"), ("e_moon_scythe", "magnet"))
ENCOUNTER_HINTS = {
    "Псарня": "Гончая сближается, пока метатель готовит бросок. Добирай детали за укрытием.",
    "Бунт рабов": "Метатель сразу отмечает ряд удара. Можно сменить ряд или закрыться щитом.",
    "Огненное гнездо": "Лучник отмечает ряд заранее. Посади терновник на пути жука и смени позицию.",
    "Отряд Ржавых": "Разведчики прикрывают друг друга. Выведи ближайшего из строя или раздели отряд посадками.",
    "Ограда кладбища": "Гончая сокращает дистанцию сама. Подпусти её на четыре клетки для Тишины.",
    "Рыцарский склеп": "Стрелок готовит залп, рыцарь наступает. Выбери, на кого потратить связанную руку.",
    "Двор надсмотрщика": "Подкрепление приходит, когда страж подтягивает цепью. После удара по ряду будет окно для оружия.",
    "Логово ужаса": "Отойди от размаха чудовища. В трофеях ищи печать для посадок.",
    "Костяной голем": "Голем чередует кулак и удар с защитой. Береги сильную атаку для бреши в броне.",
    "Трон короля слизней": "Прибереги удар по площади, пока король не разделится.",
    "Вольный голем": "Голем гонит из прохода рывками. Сойди с линии его атаки.",
    "Цепная бригада": "Кузнец подтягивает к себе. Оставь карту движения для отхода.",
}
FREE_HINTS = {
    **ENCOUNTER_HINTS,
    "Костяной голем": "После тарана жди разлом крестом. В трофеях ищи печать Связи.",
    "Зал плача": "Эхо банши бьёт по столбцу. Оставь место для шага в сторону.",
    "Галерея гробов": "Стрелок открывает огонь до прицеливания. Используй укрытие.",
    "Литейный пролёт": "Хранитель мехов поджигает целый ряд. Уйди до удара.",
    "Зал мехов": "Вор начинает бой с рывка. Уйди с линии или останови его.",
    "Вольный голем": "Голем гонит из прохода рывками. В трофеях ищи печать сборки.",
    "Цепная бригада": "Кузнец подтягивает к себе. Трофеи подходят колоде на перемещении.",
}
ELITE_BRANCHES = (("Отряд Ржавых", "Логово ужаса"),
                  ("Рыцарский склеп", "Костяной голем"),
                  ("Вольный голем", "Цепная бригада"))
LESSON_TIPS = (
    ("Больше семян — больше целей для «Ухода за садом».", "Для цепочки созреваний посади два растения рядом."),
    ("Связь сбрасывает карты из руки. Тишина разыгрывает сброшенную карту бесплатно, если есть цель.",
     "«Звёздная эстафета» усиливает сброшенную атаку. Тишина использует бонус сразу."),
    ("Добор помогает собрать рассеянные детали в одной руке.", "Детали можно оставить в руке. Проверь в стопках, какой детали ещё не хватает."),
)


def free_encounters(seed):
    rng = random.Random(seed)
    encounters = []
    for school in SCHOOLS:
        ordinary = [e for e in school.encounters if e[0] == "battle"]
        elites = [e for e in school.encounters if e[0] == "elite"]
        a, b, c = rng.sample(ordinary, 3)
        encounters.extend((a, b, rng.choice(elites), c, school.encounters[-1]))
    return tuple(encounters)


FREE = Lesson("Большая вылазка", "swamp", "Большая вылазка",
              "Три земли по пять боёв. Открой три блистера, замени базовые карты и выйди на тропу: каждые пять боёв — страж.",
              BASE + ("n_czn_soul_riff", "n_czn_precision", "n_czn_rally", "n_czn_pierce", "sweep"),
              ("e_basic_move", "e_basic_attack", "n_czn_precision", "n_czn_rally", "e_basic_defense"),
              (), (), free_encounters(0))
TRAILS = (*SCHOOLS, FREE)
