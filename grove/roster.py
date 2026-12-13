"""Школы используют исходные карты и правила героев Спуска."""
from dataclasses import replace
from .trails import SCHOOLS, FREE, STARTING_MARKS, PACKET_ANCHORS

NAMES = {"merc": "Воин", "hunter": "Охотница", "pyro": "Пиромантка", "elf": "Эльф"}
# Первые пять карт темы входят в колоду, первые три приходят вместе в первом бою.
LESSONS = {
    "merc": (
        ("Разгон", "Сначала пройди несколько клеток. Каждый шаг усиливает следующий удар. Толкни врага в стену.",
         "m_acc_boost m_bulldoze m_hit_back m_runner m_acc_charge m_ram m_inertia m_halt m_acc_breath m_acc_tread m_acc_heavy_step m_acc_hammerblade m_acc_unstoppable m_break m_up_press"),
        ("Оборона", "Сыграй «Принять удар» до движения. Накопи защиту и ударь «Ударом телом».",
         "m_receive body_slam m_czn_shelter_strike m_brace m_counter m_rampart m_bastion m_ambush m_stand m_shieldwall m_czn_wolves_dome m_czn_ice_wall m_czn_shelter_kick m_meet"),
        ("Надлом", "Начни с «Надломить». Загоняй врага к стене и потрать накопленный Надлом картой «Расколоть».",
         "m_fr_break m_fr_sledge m_fr_split m_fr_corner m_fr_hammerer m_fr_brittle m_fr_collapse m_fr_ruin m_pin m_kegel m_grapple m_quake m_acc_charge m_acc_heavy_step")),
    "hunter": (
        ("Дальний выстрел", "Отступи на пять клеток от цели. Стреляй издалека, пока противник сближается.",
         "h_snipe h_long h_shoot_roll h_aimed h_scope h_up_range h_sniper_line h_sniper_pierce h_sniper_expose h_sniper_grow h_sniper_double h_ev_slip h_deadeye h_patience"),
        ("Метка добычи", "Отметь цель «Метящим выстрелом». Каждая Метка добавляет 3 урона «Финальному выстрелу».",
         "h_marking h_mark_burst h_stalk h_mark_web h_hunt h_up_mark h_beat h_mark_hunt h_hunt_final h_kneel h_dmg_pack_mark h_rng_big_game h_ev_bloodtrail h_blood_moon"),
        ("Цепочка", "Разыгрывай эхо по порядку, начиная с первого. Каждый выстрел добирает карту для продолжения серии.",
         "h_chain_1 h_chain_2 h_chain_3 h_chain_finish h_chain_draw h_chain_song h_chain_guard h_chain_mark h_up_chain h_echo_shot h_rapid h_arrow_well h_quiver_echo h_fill")),
    "pyro": (
        ("Жар и огонь", "Колёсиком выбери силу карты. Переверни карту, чтобы набрать жар. Облей группу маслом и брось огненный шар. Выше 8 жара опасен перегрев.",
         "p_oil p_fireball p_ashstep p_stoke p_grenade p_wall p_meteor p_lance p_blaze p_ember p_kindle p_keg p_fire_rain p_melt p_geyser"),
        ("Тлен", "Создай Тлен. Потрать его на жар через «Тленный вкус» или изгони весь Тлен картой «Пир тлена» для урона по всем врагам.",
         "p_tl_make p_tl_taste p_tl_feast p_tl_blight p_tl_rite p_tl_nothing p_tl_cleanse p_tl_vein p_tl_promise p_tl_pyre p_ash_eater p_cool"),
        ("Ритм", "Сыграй «Затакт», затем «Аккорд» без паузы на другие теги. Заверши серию «Финальной нотой».",
         "p_rh_pickup p_rh_chord p_rh_final p_rh_pause p_rh_flame p_rh_tremolo p_rh_reprise p_rh_coda p_rh_crescendo p_rh_symphony p_czn_soulfire p_czn_soliloquy p_czn_call_response p_czn_encore")),
}
# Тег, название, эффект и рисунок восковой печати.
SIGILS = {
    "advance": ("step", "Попутный ветер", "Возьми карту.", "thread"),
    "bracelet": ("block", "Каменная кожа", "Получи ещё 5 защиты.", "dew"),
    "breaker": ("fracture", "Трещина", "Получи 4 защиты и возьми карту.", "forge"),
    "blade": ("strike", "Закалка", "Получи 4 защиты.", "quench"),
    "scope": ("shot", "Зоркий глаз", "Возьми карту.", "moon"),
    "tracker": ("mark", "Засада", "Получи 5 защиты.", "poise"),
    "echo": ("chain", "Отзвук", "Восстанови 1 энергию.", "spool"),
    "coal": ("fire", "Уголёк", "Получи 1 жар.", "charge"),
    "ashfall": ("tlen", "Пепельный покров", "Получи 5 защиты и возьми карту.", "seed"),
    "tempo": ("rhythm", "Сильная доля", "Получи 1 жар и возьми карту.", "relay"),
}
MARKS = {"merc": ("advance","bracelet","breaker"), "hunter": ("scope","tracker","echo"),
         "pyro": ("coal","ashfall","tempo")}
SUPPORT = {"merc": "m_rend m_open m_rally m_leech m_flurry m_crush m_acc_boost m_receive",
           "hunter": "h_trap h_herbs h_volley h_trail h_spikes h_pin h_marking h_shoot_roll",
           "pyro": "p_cool p_flash p_barrier p_chain p_phoenix p_smoke p_fireball p_ashstep"}


def campaign(hero, data):
    if hero == "elf":
        return (*SCHOOLS, FREE), STARTING_MARKS, PACKET_ANCHORS
    basic = data["heroes"]["heroes"][hero]["basic"]
    a, b, step = (basic[k] for k in ("attack", "defense", "movement"))
    base = (a, a, step, step, b)
    seals = (*MARKS[hero], "stride", "bracelet", "advance", "blade")
    lessons, marks, anchors = [], [], []
    for land, (theme, text, ids), mark in zip(SCHOOLS, LESSONS[hero], MARKS[hero]):
        cards = tuple(ids.split())
        support = tuple(c for c in SUPPORT[hero].split() if c not in cards)
        lessons.append(replace(land, theme=theme, lesson=text, starter=base+cards[:5],
                               opening=(*cards[:3], step, b), cards=cards, support=support,
                               seals=tuple(dict.fromkeys(seals))))
        anchors.append(cards[0])
        marks.append((cards[0], mark))
    free = replace(FREE, starter=base+FREE.starter[5:], opening=(step,a,"n_czn_precision","n_czn_rally",b))
    return (*lessons, free), tuple(marks), tuple(anchors)
