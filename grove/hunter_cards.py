"""Охотница в «Большой вылазке»: карты, печати и три учебные школы.

Смена цели выстрела возвращает энергию. Мишени и связи дают рикошеты.
Простые теги низких рангов — Метка, Цепочка и Яд; Силы оставлены точечно на II–IV.
Школы:
- Прицел — мишени, дальность, прострел и Наводчик.
- Колчан — создаваемые стрелы, смена цели и Метки.
- Засада — капканы, Уворот и автоогонь.
"""
from copy import deepcopy
from dataclasses import replace

from .content import card
from . import arsenal
from .trails import SCHOOLS, FREE


def op(kind, n=0, **kw):
    d = {"op": kind, "n": n}
    d.update(kw)
    return d


def note(text):
    return {"op": "note", "text": text}


def when(k, n=None, **kw):
    d = {"k": k}
    if n is not None:
        d["n"] = n
    d.update(kw)
    return d


def iff(cond, *, plus=None, mult=None, do=None, repeat=None):
    d = {"when": cond}
    if plus is not None:
        d["plus"] = plus
    if mult is not None:
        d["mult"] = mult
    if do:
        d["do"] = do
    if repeat:
        d["repeat"] = repeat
    return d


CARDS = {}


def add(key, name, cost, rank, art, vfx, tags, target, ops, *, type=None,
        conds=None, rules=(), chain=None, **main):
    d = card(name, cost, tags, target, ops, rarity=rank, rules=rules, vfx=vfx, **main)
    d["ill"] = [art, 0.5, 0.5, 1.0]
    d["grove_hero"] = "hunter"
    if rank >= 4:
        d["grove_rarity"] = "Легендарная" if rank == 5 else "Эпическая"
    if type:
        d["type"] = type
    if main.get("power"):
        d["tags"].append("Постоянство")
    if conds:
        d["main"]["if"] = conds
    if chain:
        d["chain"] = chain
    if rank >= 5:
        d["deck_unique"] = True
    CARDS["gh_" + key] = d
    return d


# ---------------------------------------------------------------- базовые
add("shot", "Выстрел", 1, 1, "card_h_shot", "aimed_shot", "Выстрел|Прицел",
    "enemy", [op("damage", 5)], range=6, los=True, ranged=True)
CARDS["gh_shot"]["alt"] = {"target": "enemy", "range": 5, "los": True, "ranged": True,
                           "do": [op("damage", 2)]}
add("dodge", "Уклон", 1, 1, "card_h_dodge", "vanish", "Засада|Защита",
    "self", [op("block", 3), op("evasion", 1)])
CARDS["gh_dodge"]["alt"] = {"target": "cell_step", "step": 1, "do": []}
add("step", "Манёвр", 1, 1, "card_h_backstep", "leap_back", "Засада|Шаг",
    "cell_step", [], step=3)
BASIC = {"attack": "gh_shot", "defense": "gh_dodge", "movement": "gh_step"}

# ---------------------------------------------------------------- Прицел
add("aim", "Прицелиться", 1, 1, "card_h_aimed", "focus", "Прицел",
    "self", [op("focus")],
    conds=[iff(when("not_walked"), do=[op("draw", 1)])])
add("shot_aim", "Выверенный выстрел", 1, 1, "card_h_scope", "aimed_shot", "Прицел|Выстрел",
    "enemy", [op("damage", 4), note("С Прицелом ещё 4 урона следующему врагу на прямой.")], range=6, los=True, ranged=True,
    conds=[iff(when("focus"), plus=2)])
add("snipe", "Снайперский выстрел", 2, 2, "card_h_snipe", "headshot", "Прицел|Выстрел",
    "enemy", [op("damage", 3)], range=8, los=True, ranged=True,
    conds=[iff(when("far", 4), plus=6), iff(when("switch_target"), plus=5)])
add("line", "Выстрел в линию", 1, 2, "card_h_pierce", "aimed_shot", "Прицел|Выстрел|Область",
    "enemy", [op("damage", 3)], range=6, los=True, ranged=True, line=True, pierce=True,
    conds=[iff(when("marked"), plus=6)])
add("scope", "Оптика", 1, 2, "card_h_up_range", "hunter_mark", "Прицел|Метка",
    "enemy", [op("mark", 3)], range=6, los=True,
    conds=[iff(when("far", 4), do=[op("focus")])])
add("long_shot", "Дальний выстрел", 1, 2, "card_h_long", "aimed_shot", "Прицел|Выстрел",
    "enemy", [op("damage", 2)], range=7, los=True, ranged=True,
    conds=[iff(when("far", 5), plus=6), iff(when("switch_target"), do=[op("focus")])])
add("steady", "Твёрдая рука", 1, 2, "card_h_focus", "focus", "Прицел|Защита",
    "self", [op("block", 4), note("Пристрелка · +2 заряда.")], arrows=2, no_ballista=True,
    conds=[iff(when("not_walked"), do=[op("focus")])])
add("pierce_arrow", "Бронебойная стрела", 2, 2, "card_h_jagged", "aimed_shot", "Прицел|Выстрел",
    "enemy", [dict(op("damage", 2), ignore_shield=True)], range=6, los=True, ranged=True,
    conds=[iff(when("guarded"), plus=9), iff(when("switch_target"), do=[op("mark", 3)])])
add("range_finder", "Подставная мишень", 1, 1, "gh_target", "hunter_mark", "Прицел|Засада",
    "cell_any", [op("draw", 1), note("Поставь мишень. Первый выстрел в неё отскочит на 4 в ближайшего видимого врага в радиусе 6.")], range=6)
add("deadeye", "Смертельный выстрел", 2, 4, "card_h_deadeye", "headshot", "Прицел|Выстрел",
    "enemy", [op("damage", 3)], range=7, los=True, ranged=True,
    conds=[iff(when("focus"), plus=6), iff(when("switch_target"), plus=7)])
add("set_shot", "Наведённый выстрел", 1, 2, "card_h_marking", "hunter_mark", "Прицел|Выстрел|Метка",
    "enemy", [op("damage", 4), note("По Метке верни из сброса карту Прицела раз за ход.")], range=6, los=True, ranged=True)
add("cover_shot", "Ложная позиция", 1, 2, "card_h_brush", "vanish", "Прицел|Защита|Шаг",
    "cell_step", [op("block", 3), note("Оставь на прежней клетке мишень для рикошета.")], step=2)
add("focus_ring", "Перекрестье", 2, 3, "card_h_czn_high_scope", "focus", "Прицел",
    "self", [op("focus"), op("double_attacks", 1)], no_ballista=True)
add("big_scope", "На мушке", 1, 2, "card_h_ev_patience", "hunter_mark", "Прицел|Метка",
    "enemy", [op("mark", 2), note("До твоего хода при первом шаге цели выстрели на 5, если видишь её в пределах 6. Заменяет прошлую засаду.")], range=6, los=True)
add("execute_shot", "Выстрел в голову", 3, 5, "card_h_dmg_execute", "headshot", "Прицел|Выстрел",
    "enemy", [op("damage", 3, per={"what": "mark", "k": 4})], range=6, los=True, ranged=True,
    conds=[iff(when("wounded"), plus=6)])

# ---------------------------------------------------------------- Колчан
add("stalk", "На ходу", 1, 1, "card_h_stalk", "vanish", "Колчан|Шаг",
    "cell_step", [note("Создай Стрелу."), op("draw", 1)], step=2, quiver=("arrow", 1))
add("mark_shot", "Метящий выстрел", 1, 1, "card_h_hunt", "hunter_mark", "Колчан|Метка|Выстрел",
    "enemy", [op("damage", 3), op("mark", 3)], range=6, los=True, ranged=True,
    conds=[iff(when("switch_target"), do=[op("draw", 1)])])
add("chase_shot", "Лёгкая поступь", 1, 1, "card_h_beat", "aimed_shot", "Колчан|Выстрел",
    "enemy", [op("damage", 5), note("По Метке можно шагнуть на 1.")], range=5, los=True, ranged=True)
add("hunt_call", "Подманить", 1, 2, "card_h_horn", "hunting_horn", "Колчан|Клич",
    "self", [op("evasion", 1), note("При одном враге поставь мишень рядом с собой на свободной клетке и возьми карту.")])
add("blood_scent", "Кровавый след", 1, 2, "card_h_blood_rite", "blood_strike", "Кровь|Шаг",
    "enemy", [op("bleed", 2), note("До конца хода каждый твой шаг добавляет этой цели 2 кровотечения.")],
    range=6, los=True, trail_prey=True)
add("drive", "Двойная петля", 1, 2, "gh_link", "hunter_mark", "Колчан|Метка",
    "enemy", [op("mark", 2), note("Свяжи цель с ближайшим видимым ей врагом в радиусе 6. Следующий выстрел отскочит на 4.")], range=5, los=True)
add("hunt_final", "Пустой колчан", 2, 3, "card_h_hunt_final", "headshot", "Колчан|Выстрел",
    "enemy", [op("damage", 6), note("+4 урона за каждую сыгранную в этот ход Стрелу.")], range=6, los=True, ranged=True)
add("blood_arrow", "Багровая засечка", 1, 2, "card_h_blood_volley", "blood_strike", "Выстрел|Кровь",
    "enemy", [op("damage", 2), op("bleed", 2)], range=6, los=True, ranged=True,
    conds=[iff(when("switch_target"), do=[op("weak", 2), op("draw", 1)])])
add("wounded_prey", "Добить раненого", 1, 2, "card_h_dmg_trophy", "aimed_shot", "Колчан|Выстрел",
    "enemy", [op("damage", 2)], range=6, los=True, ranged=True,
    conds=[iff(when("wounded"), plus=8)])
add("mark_web", "Паутина меток", 1, 3, "card_h_mark_web", "hunter_mark", "Колчан|Метка|Область",
    "area", [op("mark", 1), note("Свяжи врагов. Следующий выстрел отскочит по цепи на 4 в каждого по одному разу.")], range=5, radius=1)
add("follow_echo", "Отзвук тетивы", 2, 3, "card_h_echo_shot", "hunter_mark", "Колчан|Цепочка|Выстрел",
    "enemy", [op("damage", 8)], range=6, los=True, ranged=True,
    chain={"when": when("resonance", tag="Колчан", n=3)})
add("track", "Чутьё", 1, 2, "card_h_ev_trophy", "focus", "Колчан|Метка",
    "self", [op("draw", 1), note("Если есть Метка, создай Сигнальную стрелу. До конца хода виден путь отмеченных врагов ближнего боя.")])
add("predator", "Хищник", 2, 2, "card_h_dmg_predator", "aimed_shot", "Колчан|Выстрел",
    "enemy", [op("damage", 2)], range=6, los=True, ranged=True,
    conds=[iff(when("marked"), plus=6), iff(when("switch_target"), do=[op("evasion", 1)])])
add("hunt_mark", "Сменить добычу", 1, 2, "card_h_ev_bloodtrail", "hunter_mark", "Колчан|Метка|Выстрел",
    "enemy", [op("damage", 1), op("mark", 2)], range=6, los=True, ranged=True,
    conds=[iff(when("switch_target"), do=[op("draw", 1), op("focus")])])
add("alpha", "Вожак", 3, 4, "card_h_rng_big_game", "headshot", "Колчан|Выстрел",
    "enemy", [op("damage", 8)], range=6, los=True, ranged=True, type="power",
    power={"discipline": "Раз за ход при гибели отмеченного врага перенеси Метку на ближайшего и верни карту Метки из сброса."})

# ---------------------------------------------------------------- Засада
add("trap", "Капкан", 1, 1, "card_h_trap", "bear_trap", "Засада|Ловушка",
    "cell_any", [op("trap", 8)], range=6)
add("slip", "Скользнуть", 1, 1, "card_h_ev_slip", "vanish", "Засада|Шаг|Защита",
    "cell_step", [op("evasion", 1)], step=2)
add("ambush", "Из засады", 1, 1, "card_h_patient_shot", "aimed_shot", "Засада|Выстрел",
    "enemy", [op("damage", 2)], range=6, los=True, ranged=True,
    conds=[iff(when("rooted"), plus=8), iff(when("evasion"), do=[op("draw", 1)])])
add("spike_trap", "Шипы на тропе", 1, 2, "card_h_spikes", "bear_trap", "Засада|Ловушка",
    "cell_any", [op("trap", 3, spikes=True)], range=5)
add("smoke", "Дымовая завеса", 1, 2, "card_h_smoke_screen", "vanish", "Засада|Защита",
    "self", [op("block", 4), op("evasion", 1)],
    conds=[iff(when("not_walked"), do=[op("draw", 1)])])
add("net", "Сеть", 1, 2, "card_h_net", "bear_trap", "Засада|Клич",
    "enemy", [op("root", 1), op("weak", 1)], range=4)
add("bear_trap", "Медвежий капкан", 2, 3, "card_h_pit", "bear_trap", "Засада|Ловушка",
    "cell_any", [op("trap", 14)], range=6)
add("lure", "Приманка", 1, 2, "card_h_lure", "hook", "Засада|Метка|Толчок",
    "enemy", [op("pull", 2), op("mark", 2)], range=5)
add("knife", "Метательный нож", 1, 1, "card_h_knife", "aimed_shot", "Засада|Выстрел|Кровь",
    "enemy", [op("damage", 2), op("bleed", 1)], range=4, los=True, ranged=True,
    conds=[iff(when("adjacent"), do=[op("push", 2)]), iff(when("switch_target"), do=[op("mark", 2)])])
add("shadow_step", "Тень", 1, 2, "card_h_ev_riposte", "vanish", "Засада|Шаг",
    "cell_step", [note("Оставь мишень. До своего хода отвлеки на неё удар или выстрел ближайшего обычного врага.")], step=3)
add("pit", "Ловчая яма", 2, 3, "card_h_snare_net", "bear_trap", "Засада|Ловушка",
    "cell_any", [op("trap", 6, pit=True)], range=5)
add("cover", "Укрытие", 2, 2, "card_h_second_wind", "shield_wall", "Засада|Защита",
    "self", [op("block", 6)], type="power",
    power={"discipline": "Первая сработавшая за ход ловушка даёт 4 защиты."})
add("snare_shot", "Опутывающий выстрел", 1, 2, "card_h_tendon", "aimed_shot", "Засада|Выстрел|Ловушка",
    "enemy", [op("pull", 2), op("root", 1)], range=6, los=True, ranged=True, type="attack")
add("shadow_shot", "Выстрел из тени", 2, 3, "card_h_rapid", "aimed_shot", "Засада|Выстрел",
    "enemy", [op("damage", 3)], range=6, los=True, ranged=True,
    conds=[iff(when("evasion"), plus=8), iff(when("switch_target"), do=[op("root", 1)])])
add("master_trap", "Ловчий капкан", 2, 4, "archer_ambush", "bear_trap", "Засада|Ловушка",
    "cell_any", [op("trap", 12), op("damage_rooted", 6)], range=6)

add("watch", "Ночной дозор", 2, 3, "card_h_kneel", "focus", "Прицел|Защита",
    "self", [op("block", 4)], type="power",
    power={"discipline": "Если за свой ход не ходила, начни следующий с Прицелом."})
add("quiver", "Запасная тетива", 1, 4, "card_h_quiver_echo", "focus", "Прицел|Засада",
    "self", [op("draw", 2), note("Верни Ловушку из сброса в руку.")])
add("bloodmoon", "Красная луна", 1, 3, "card_h_blood_moon", "blood_strike", "Кровь|Метка",
    "enemy", [op("bleed", 2, per={"what": "mark", "k": 2}), op("mark", 2)], range=5, los=True)
add("pack", "Смена добычи", 1, 2, "card_h_dmg_pack_mark", "hunting_horn", "Колчан|Метка|Шаг",
    "self", [op("draw", 1), note("Верни Шаг из сброса в руку.")])
add("tripwire", "Сигнальная нить", 1, 1, "card_h_pin", "hunter_mark", "Засада|Метка",
    "enemy", [op("mark", 2), op("draw", 1)], range=6, los=True)
add("escape", "Запасной выход", 1, 2, "card_h_dark_reload", "vanish", "Засада|Шаг|Защита",
    "self", [op("evasion", 1), note("Верни Шаг из сброса в руку.")])
add("sentry", "Пристрелка", 1, 3, "card_h_czn_sniper_domain", "focus", "Засада|Прицел",
    "self", [op("block", 3)], type="power",
    power={"discipline": "Выстрел, ловушка или Уворот с карты дают 1 заряд (до 8). В конце хода один выстрел по самому здоровому видимому врагу на 2 за заряд."})
add("gunner", "Наводчик", 2, 3, "card_h_arrow_well", "aimed_shot", "Прицел|Колчан|Метка|Выстрел",
    "enemy", [op("damage", 5)], range=6, los=True, ranged=True, type="attack",
    conds=[iff(when("focus"), plus=4, do=[op("mark", 2)]),
           iff(when("marked"), plus=3)])

# Кровавый след. Один общий счётчик на бой, включая карты вне руки.
add("moon", "Лунный серп", 2, 5, "blood_moon", "headshot", "Кровь|Фаза",
    "enemy", [op("bleed", 4, new_moon=True), dict(note("+1 фаза за карту с кровотечением по врагу."), new_moon=True)],
    range=6, los=True,
    conds=[iff(when("moon_phase", 3), do=[note("Вместо одной цели — вся линия.")]),
           iff(when("moon_phase", 6), do=[note("Активируй кровотечение всех врагов без расхода. Убийство вернёт Серп.")])])
for _phase, _art in zip(CARDS["gh_moon"]["main"]["if"], ("blood_moon_half", "blood_moon_full")):
    _phase["ill"] = [_art, 0.5, 0.5, 1.0]
add("seeker", "Стрела-ищейка", 1, 4, "blood_seeker", "aimed_shot", "Трофей|Колчан|Выстрел",
    "enemy", [op("damage", 3), note("Когда ты убиваешь врага, эта карта возвращается в руку.")],
    range=6, los=True, ranged=True, conds=[iff(when("bleeding"), plus=5)])
add("barb", "Стрела с зазубриной", 1, 1, "blood_barb", "blood_strike", "Кровь|Выстрел",
    "enemy", [op("damage", 2), op("bleed", 3)], range=6, los=True, ranged=True,
    conds=[iff(when("switch_target"), do=[op("bleed", 2)])])
add("cross", "Скрестить следы", 1, 2, "blood_cross", "aimed_shot", "Кровь|Выстрел|Вдохновение",
    "enemy", [op("damage", 2)], range=6, los=True, ranged=True,
    conds=[iff(when("bleeding"), do=[op("draw", 1), op("mark", 2)]),
           iff(when("inspiration"), do=[op("energy", 1)])])
add("lantern", "Следопыт", 1, 2, "blood_lantern", "hunter_mark", "Кровь|Метка|Вдохновение",
    "enemy", [op("mark", 2), op("draw", 1)], range=6, los=True,
    conds=[iff(when("bleeding"), do=[op("evasion", 1)]), iff(when("inspiration"), do=[op("focus")])])
add("briar", "Терновая петля", 1, 3, "blood_briar", "bear_trap", "Засада|Кровь",
    "enemy", [op("root", 1)], range=5, los=True,
    conds=[iff(when("bleeding"), do=[op("weak", 2), op("evasion", 1)])])
add("horn", "Рог загонщика", 1, 3, "blood_horn", "hunting_horn", "Кровь|Клич",
    "enemy", [op("bleed", 3), op("draw", 1)], range=6, los=True,
    conds=[iff(when("bleeding"), do=[op("pull", 2)])])

# ---------------------------------------------------------------- Цепочка и резонанс: возврат подархетипа
add("echo_shot", "Эхо выстрела", 1, 3, "card_h_chain_mark", "aimed_shot",
    "Прицел|Выстрел|Резонанс|Цепочка", "enemy", [op("damage", 4), op("draw", 1)],
    range=6, los=True, ranged=True, type="attack",
    chain={"when": when("resonance", tag="Выстрел", n=2)})
add("echo_chase", "Звонкая метка", 1, 3, "card_h_chain_1", "aimed_shot",
    "Колчан|Выстрел|Резонанс|Цепочка", "enemy", [op("damage", 3), op("mark", 2)],
    range=6, los=True, ranged=True, line=True, pierce=True, type="attack",
    chain={"when": when("resonance", tag="Выстрел", n=2)})
add("echo_second", "Второе эхо", 1, 3, "card_h_chain_2", "aimed_shot",
    "Колчан|Метка|Выстрел|Резонанс|Цепочка", "enemy", [op("damage", 4)],
    range=6, los=True, ranged=True, type="attack",
    conds=[iff(when("marked"), plus=3)],
    chain={"when": when("resonance", tag="Метка", n=2)})
add("echo_third", "Третье эхо", 2, 4, "card_h_chain_3", "headshot",
    "Прицел|Выстрел|Резонанс|Цепочка", "enemy", [op("damage", 7)],
    range=7, los=True, ranged=True, type="attack",
    conds=[iff(when("focus"), plus=4)],
    chain={"when": when("resonance", tag="Прицел", n=2)})
add("echo_volley", "Повторный залп", 1, 3, "card_h_rng_full_burst", "barrage",
    "Прицел|Выстрел|Резонанс|Повтор", "enemy", [op("damage", 4)],
    range=6, los=True, ranged=True, type="attack",
    conds=[iff(when("resonance", tag="Выстрел", n=2))])
add("echo_final", "Последнее эхо", 2, 4, "card_h_chain_finish", "headshot",
    "Колчан|Выстрел|Резонанс|Цепочка|Комбо", "enemy",
    [op("damage", 5, per={"what": "tag:Цепочка", "k": 2})],
    range=6, los=True, ranged=True, type="attack",
    chain={"when": when("resonance", tag="Цепочка", n=2)})

# ---------------------------------------------------------------- Разные роли атак
add("pierce_line", "Сквозной прострел", 2, 4, "card_h_sniper_pierce", "aimed_shot",
    "Прицел|Выстрел|Область|Кровь", "enemy", [op("damage", 5), op("bleed", 2)],
    range=7, los=True, ranged=True, line=True, pierce=True, type="attack")
add("volley_fan", "Веерный залп", 2, 3, "card_h_volley", "rain_of_arrows",
    "Прицел|Выстрел|Область", "area", [op("damage", 4)],
    range=5, radius=1, ranged=True, type="attack",
    conds=[iff(when("marked"), plus=2)])
add("final_verdict", "Смертный приговор", 2, 4, "card_h_mark_burst", "headshot",
    "Прицел|Метка|Выстрел", "enemy", [op("damage", 4)],
    range=7, los=True, ranged=True, type="attack",
    conds=[iff(when("wounded"), plus=6), iff(when("marked"), plus=4)])
add("mark_heart", "Метка в сердце", 1, 3, "card_h_mark_hunt", "aimed_shot",
    "Колчан|Метка|Выстрел", "enemy",
    [op("damage", 2, per={"what": "mark", "k": 2}), note("Тратит все Метки цели.")],
    range=6, los=True, ranged=True, type="attack")
add("bleed_shot", "Кровопускание", 1, 3, "card_h_bloodlust", "blood_strike",
    "Кровь|Выстрел", "enemy", [op("damage", 3), arsenal.wound("pulse", "Активируй кровотечение."), op("bleed", 2)],
    range=6, los=True, ranged=True, type="attack")
add("evade_shot", "Ответный выстрел", 1, 3, "card_h_chain_guard", "aimed_shot",
    "Засада|Выстрел", "enemy", [op("damage", 5)],
    range=6, los=True, ranged=True, type="attack",
    conds=[iff(when("evasion"), plus=6, do=[op("clear_evasion"), op("stun")])])

# ---------------------------------------------------------------- простые теги: Метка, Цепочка, Яд
add("toxin", "Ядовитое жало", 1, 1, "card_h_toxic", "hunter_mark", "Яд",
    "enemy", [op("poison", 3), op("draw", 1)], range=5, los=True)
add("chain_shot", "Цепной выстрел", 1, 1, "card_h_up_chain", "aimed_shot", "Колчан|Выстрел|Резонанс|Цепочка",
    "enemy", [op("damage", 3)], range=6, los=True, ranged=True, type="attack",
    chain={"when": when("resonance", tag="Выстрел", n=2)})
add("chain_mark", "Цепная метка", 1, 2, "card_h_up_mark", "hunter_mark", "Колчан|Метка|Выстрел|Резонанс|Цепочка",
    "enemy", [op("damage", 2), op("mark", 2)], range=6, los=True, ranged=True, type="attack",
    chain={"when": when("resonance", tag="Метка", n=2)})
add("chain_dodge", "Цепной уклон", 1, 2, "card_h_chain_draw", "vanish", "Засада|Защита|Резонанс|Цепочка",
    "self", [op("block", 3), op("evasion", 1)],
    chain={"when": when("resonance", tag="Засада", n=2)})

# ---------------------------------------------------------------- Яд
add("venom_chain", "Цепное заражение", 1, 2, "card_h_chain_song", "aimed_shot",
    "Яд|Выстрел|Резонанс|Цепочка", "enemy", [op("damage", 2), op("poison", 2)],
    range=6, los=True, ranged=True, type="attack",
    chain={"when": when("resonance", tag="Яд", n=2)})
add("infect_mark", "Пропитать метку", 1, 2, "card_h_czn_draw_release", "hunter_mark",
    "Колчан|Метка|Яд", "enemy",
    [op("poison", 0, per={"what": "mark", "k": 2}), {"op": "clear_mark"}],
    range=6, los=True)
add("corrode", "Разъедание", 1, 3, "card_h_dmg_ritual", "blood_strike",
    "Яд", "enemy", [op("poison_burst", 2)], range=6, los=True)
add("virulence", "Вирулентность", 2, 3, "card_h_czn_drone_bomb", "hunter_mark",
    "Яд", "self", [op("draw", 1)], type="power",
    power={"discipline": "Попадания выстрелов по отравленной цели добавляют +2 Яда."})
add("toxic_toll", "Токсичный налёт", 1, 3, "card_h_rng_pale_star", "aimed_shot",
    "Яд|Выстрел", "enemy", [op("damage", 0, per={"what": "poison", "k": 1}), op("push", 2)],
    range=6, los=True, ranged=True, type="attack")
add("antidote", "Противоядие", 1, 2, "card_h_herbs", "vanish",
    "Засада|Яд|Защита", "enemy",
    [op("block", 4), op("block", 0, per={"what": "poison", "k": 2}), {"op": "clear_poison"}],
    range=6, los=True)
add("septic_shot", "Гнойная стрела", 1, 2, "card_h_rng_lethal_design", "blood_strike",
    "Кровь|Яд|Вдохновение", "enemy",
    [op("poison", 0, per={"what": "bleed", "k": 1})], range=6, los=True,
    conds=[iff(when("inspiration"), do=[arsenal.wound("pulse", "Активируй кровотечение.")])])

add("broadheads", "Зазубренные наконечники", 1, 2, "card_arrow_blood", "hunter_mark", "Кровь|Колчан",
    "self", [note("Создай 2 Кровавые стрелы.")], quiver=("arrow_blood", 2))
add("red_cover", "На шаг впереди", 1, 2, "blood_aegis", "vanish", "Кровь|Защита|Шаг",
    "cell_step", [op("block", 3, per={"what": "foes_bleeding", "k": 3})], step=2)
add("red_echo", "Зов крови", 1, 3, "blood_chain", "blood_strike", "Кровь|Резонанс|Цепочка",
    "enemy", [op("bleed", 3), op("push", 2)], range=6, los=True,
    chain={"when": when("resonance", tag="Кровь", n=2)})
add("red_harvest", "Багровая жатва", 2, 4, "card_blood_sweep", "blood_strike", "Кровь|Область",
    "self", [arsenal.wound("harvest", "Притяни всех кровоточащих врагов на 2 клетки."), op("evasion", 1)])

# ---------------------------------------------------------------- Путы (по мотивам Chizuru)
add("chizuru_shackles", "Оковы тени", 1, 2, "card_h_chizuru_shackles", "hunter_mark", "Колчан|Выстрел|Путы",
    "enemy", [op("damage", 3), op("bind", 2)], range=6, los=True, ranged=True, type="attack")
add("chizuru_oni", "Охота на они", 1, 2, "card_h_chizuru_oni", "aimed_shot", "Колчан|Выстрел|Путы",
    "enemy", [op("damage", 4), op("bind", 1), op("empower", 4, tag="Путы")],
    range=6, los=True, ranged=True, type="attack")
add("chizuru_shadow", "Тень луны", 1, 4, "card_h_chizuru_shadow", "headshot", "Прицел|Выстрел|Путы",
    "enemy", [op("damage", 2, per={"what": "bind", "k": 2}), {"op": "clear_bind"}],
    range=6, los=True, ranged=True, type="attack")
add("chizuru_eclipse", "Затмение", 2, 3, "card_h_chizuru_eclipse", "rain_of_arrows", "Засада|Область|Выстрел|Путы",
    "area", [op("damage", 3), op("bind", 2)], range=5, radius=1, ranged=True, type="attack")

# ---------------------------------------------------------------- Волна CZN: Берел, Хильда, Лукас, Люк, Диана, Арабелла, Ольга
# Выбранные базовые карты и эпифании — отдельные карты: прозрения в «Спуске»
# не удешевляют карту. «Фрактура» и «Агония» переведены в Кровотечение и Яд
# с активацией существующими операциями `wound`/`poison_burst`.
add("opening_found", "Открытая брешь", 1, 2, "card_h_rng_charged", "aimed_shot",
    "Колчан|Выстрел|Сохранение", "enemy", [op("damage", 4)],
    range=6, los=True, ranged=True, rules=("retain",))
CARDS["gh_opening_found"]["reactions"] = {
    "retained": [op("card_damage_buff", 3, tag="Выстрел", type="attack", delay=1)]}
add("opening_found_v", "Открытая брешь · V", 1, 4, "card_h_rng_charged", "hunter_mark",
    "Колчан|Выстрел", "self", [], type="power",
    power={"on": "retained", "aim": "nearest", "do": [op("damage", 5)]})
add("charged_shot", "Заряженный выстрел", 2, 3, "card_h_rng_charged", "aimed_shot",
    "Прицел|Выстрел|Сохранение", "enemy", [op("damage", 7)],
    range=6, los=True, ranged=True, rules=("retain",))
CARDS["gh_charged_shot"]["reactions"] = {"retained": [op("temper_card", 3)]}
add("charged_shot_iii", "Заряженный выстрел · III", 3, 3, "card_h_rng_charged", "aimed_shot",
    "Прицел|Выстрел|Сохранение", "enemy", [op("damage", 10)],
    range=6, los=True, ranged=True, rules=("retain",))
CARDS["gh_charged_shot_iii"]["retain_discount"] = 1
CARDS["gh_charged_shot_iii"]["reactions"] = {
    "retained": [note("Цена снижается на 1 до розыгрыша.")]}
add("guilty_pleasure_i", "Тайное удовольствие · I", 1, 2, "card_h_rng_blooming", "focus",
    "Колчан|Комбо", "self", [op("draw", 3), op("empower", 2)],
    type="skill", rules=("exhaust",))
add("guilty_pleasure_iv", "Тайное удовольствие · IV", 1, 3, "card_h_czn_draw_release", "focus",
    "Колчан|Сохранение|Комбо", "self",
    [op("draw", 1), dict(op("trigger_retain", 1, all=True),
                         text="Активировать Сохранение всех карт в руке.")], type="skill")
add("unlimited_firepower_v", "Неограниченная мощь · V", 1, 4, "card_h_rng_unlimited", "focus",
    "Прицел|Выстрел", "self", [], type="power", power={"mod": "attack_pct", "n": 30})
add("quiver_reload", "Перезарядка колчана", 1, 2, "card_h_rng_final_shot", "fletching",
    "Колчан|Стрела", "self", [note("Создай 3 «Самонаводящиеся стрелы» в доборе.")],
    rules=("lead",), quiver=("arrow_homing", 3, "deck"))
add("draw_release", "Натянуть и отпустить", 1, 3, "card_h_czn_draw_release", "fletching",
    "Колчан|Выстрел|Комбо", "self", [op("draw", 2), op("empower", 3, tag="Выстрел")],
    type="skill")
add("draw_release_ii", "Натянуть и отпустить · II", 1, 4, "card_h_czn_draw_release", "fletching",
    "Колчан|Кровь|Наведение", "self",
    [op("draw", 2), {"op": "all_foes", "do": [op("bleed", 2)]}],
    type="skill", rules=("lead",))
add("extended_magazine", "Увеличенный магазин", 1, 3, "card_h_czn_high_scope", "focus",
    "Колчан|Наведение", "self", [], type="power", rules=("lead",),
    power={"on": "turn", "do": [op("add_card", 1, card="arrow_launcher", cname="Снаряд гранатомёта")]})
add("flashbang", "Светошумовая", 1, 4, "card_h_rng_flashbang", "rain_of_arrows",
    "Выстрел|Область|Клич", "self",
    [{"op": "all_foes", "do": [op("damage", 4), op("weak", 2)]}],
    type="attack", conds=[iff(when("guarded"), plus=2)])
add("rpg7", "Р.П.Г-7", 1, 4, "card_h_czn_drone_bomb", "focus", "Колчан", "self", [],
    type="power", power={"on": "play", "tag": "Пуля", "aim": "nearest", "do": [op("damage", 4)]})
add("chain_fire", "Цепной огонь", 1, 2, "card_h_rng_demon_dance", "barrage",
    "Колчан|Выстрел", "enemy", [op("damage", 2), op("damage", 2)],
    range=6, los=True, ranged=True, type="attack",
    conds=[iff(when("marked"), do=[op("add_card", 1, card="arrow_handgun", cname="Пистолетная пуля")])])
add("chain_fire_v", "Цепной огонь · V", 1, 4, "card_h_rng_demon_dance", "barrage",
    "Колчан|Выстрел", "enemy", [op("damage", 3), op("damage", 3)],
    range=6, los=True, ranged=True, type="attack",
    conds=[iff(when("marked"), do=[op("draw", 1),
                                    op("add_card", 1, card="arrow_handgun", cname="Пистолетная пуля")])])
add("lethal_design", "Смертельный замысел", 3, 5, "card_h_rng_lethal_design", "headshot",
    "Прицел|Выстрел|Колчан", "enemy",
    [op("damage", 8, per={"what": "hand", "k": 2})],
    range=6, los=True, ranged=True, type="attack", rules=("exhaust",))
add("demon_dance", "Танец демона", 1, 4, "card_h_rng_demon_dance", "barrage",
    "Колчан|Выстрел", "enemy",
    [op("damage", 4, per={"what": "tag:Пуля", "k": 2})],
    range=6, los=True, ranged=True, type="attack")
add("demon_dance_v", "Танец демона · V", 2, 4, "card_h_rng_demon_dance", "barrage",
    "Колчан|Выстрел", "enemy", [op("damage", 2) for _ in range(6)],
    range=6, los=True, ranged=True, type="attack")
add("seize_opportunity_v", "Воспользоваться шансом · V", 1, 3, "card_h_czn_high_scope", "focus",
    "Колчан|Наведение", "self", [], type="power", rules=("lead",),
    power={"mod": "tag_damage_pct", "n": 30, "tag": "Пуля"})
add("stealth_reload", "Скрытая перезарядка", 1, 2, "card_h_rng_demon_dance", "fletching",
    "Колчан|Комбо", "self",
    [op("add_card", 3, card="arrow_handgun", cname="Пистолетная пуля")], type="skill")
add("stealth_reload_iv", "Скрытая перезарядка · IV", 1, 4, "card_h_rng_demon_dance", "focus",
    "Колчан", "self", [], type="power",
    power={"on": "turn", "do": [op("add_card", 1, card="arrow_handgun", cname="Пистолетная пуля")]})
add("with_all_my_heart", "Всем сердцем!", 1, 3, "card_h_rng_blooming", "aimed_shot",
    "Колчан|Выстрел|Тишина", "enemy",
    [op("damage", 4), op("add_card", 2, card="arrow_heart", cname="Сердечная стрела")],
    range=6, los=True, ranged=True, type="attack", rules=("quietus",))
add("with_all_my_heart_v", "Всем сердцем! · V", 3, 4, "card_h_rng_blooming", "focus",
    "Колчан|Тишина", "self", [], type="power", rules=("quietus",),
    power={"on": "turn", "do": [op("add_card", 2, card="arrow_heart", cname="Сердечная стрела")]})
add("radiant_smile", "Сияющая улыбка", 3, 5, "card_h_rng_liberated", "focus",
    "Колчан|Комбо", "self",
    [op("add_card", 1, card="arrow_cupid", cname="Стрела купидона"),
     op("add_card", 2, card="arrow_heart", cname="Сердечная стрела")],
    type="skill", rules=("exhaust",))
add("blooming_love", "Цветущая любовь", 1, 4, "card_h_rng_blooming", "focus",
    "Колчан|Тишина|Комбо", "self", [op("draw", 1), op("discard_choose", 2)], type="skill")
add("blooming_love_ii", "Цветущая любовь · II", 1, 4, "card_h_rng_blooming", "focus",
    "Колчан|Тишина|Комбо", "self",
    [op("draw", 1), op("discard_highest", base=2, per_cost=1)], type="skill")
add("cmere_i", "Сюда, молоко и понг! · I", 1, 3, "card_h_rng_liberated", "focus",
    "Колчан|Комбо", "self",
    [op("add_card", 2, card="arrow_shaker", cname="Сердечный коктейль"),
     op("empower", 3, tag="Выстрел")], type="skill")
add("cmere_iii", "Сюда, молоко и понг! · III", 1, 3, "card_h_rng_liberated", "fletching",
    "Колчан|Создание", "self",
    [dict(op("add_card", 1, per={"what": "hand_tag:Стрела", "k": 1}, min=1,
             pool=["arrow_heart", "arrow_shaker", "arrow_handgun"], cname="Случайная пуля"),
          text="Создать случайную Пулю за каждую Стрелу в руке (минимум 1).")],
    type="skill")
add("cmere_v", "Сюда, молоко и понг! · V", 1, 4, "card_h_rng_liberated", "focus",
    "Колчан|Сохранение", "self",
    [op("add_card", 1, card="arrow_shaker", cname="Сердечный коктейль"),
     note("Сердечный коктейль в руке можно использовать как Сердечную стрелу.")],
    type="skill", rules=("retain",))
CARDS["gh_cmere_v"]["reactions"] = {
    "retained": [op("add_card", 1, card="arrow_shaker", cname="Сердечный коктейль")]}
add("pistol_of_purification", "Пистолет очищения", 1, 3, "card_h_rng_charged", "aimed_shot",
    "Колчан|Выстрел|Тишина", "enemy", [op("damage", 4)],
    range=6, los=True, ranged=True, type="attack", rules=("quietus",),
    conds=[iff(when("marked"), plus=3)])
add("hollow_verdict", "Пустой приговор", 1, 3, "card_h_rng_pale_star", "blood_strike",
    "Кровь|Область", "self",
    [{"op": "all_foes", "do": [op("damage", 3), op("bleed", 2),
                                arsenal.wound("pulse", "Активируй кровотечение.")]}],
    type="attack")
add("sadistic_restraint", "Сладострастное воздержание", 1, 4, "card_h_rng_blooming", "blood_strike",
    "Кровь|Метка|Выстрел", "enemy",
    [op("damage", 4), arsenal.wound("pulse", "Активируй кровотечение."),
     arsenal.wound("pulse", "Активируй кровотечение.")],
    range=5, los=True, ranged=True, type="attack",
    conds=[iff(when("bleeding"), plus=2), iff(when("poisoned"), plus=2), iff(when("marked"), plus=2)])
add("dispersed_desire", "Рассеянное желание", 1, 3, "card_h_czn_drone_bomb", "blood_strike",
    "Яд|Выстрел", "enemy", [op("damage", 3), op("poison", 4), op("poison_burst", 1)],
    range=6, los=True, ranged=True, type="attack")
add("insatiable_cravings", "Ненасытный голод", 1, 4, "card_h_rng_hunting_time", "hunter_mark",
    "Кровь|Яд|Колчан", "self", [], type="power",
    power={"on": "play", "card_type": "attack", "aim": "nearest", "once": True,
           "do": [op("bleed", 2), op("poison", 3)]})

# ---------------------------------------------------------------- печати
from . import quiver

arsenal.hunter(add)
quiver.register(add)
TOKENS = quiver.TOKENS


def _bullet(key, name, cost, art, damage, *ops, area=0, **kw):
    effects = ([op("damage", damage, **kw)] if damage else []) + list(ops)
    d = card(name, cost, "Стрела|Выстрел|Пуля", "area" if area else "enemy",
             effects, rarity=0, category="token", range=6, los=True, ranged=True,
             radius=area, status_arrow=not damage, vfx="rain_of_arrows" if area else "aimed_shot")
    d.update(type="attack", token=True, exhaust=True, grove_hero="hunter",
             ill=[art, .5, .5, 1.])
    TOKENS["arrow_" + key] = d
    return d


_bullet("heart", "Сердечная стрела", 0, "card_h_rng_blooming", 3)
_bullet("shaker", "Сердечный коктейль", 0, "card_h_rng_blooming", 1, op("mark", 1), op("weak", 1))
_bullet("handgun", "Пистолетная пуля", 0, "card_h_rng_charged", 3)
_bullet("launcher", "Снаряд гранатомёта", 1, "card_h_rng_flashbang", 5, area=1)
_bullet("homing", "Самонаводящаяся стрела", 1, "card_h_rng_final_shot", 6)
_bullet("cupid", "Стрела купидона", 2, "card_h_rng_liberated", 8, op("vulnerable", 2))
for _cid, _arrow in TOKENS.items():
    if _cid.startswith("arrow_") and _cid not in ("arrow_venom", "arrow_blood", "arrow_signal",
                                                  "arrow_push", "arrow_bounce", "arrow_phantom",
                                                  "arrow_armor", "arrow_blast", "arrow_line", "arrow_hook",
                                                  "arrow_stun", "arrow_infect", "arrow_tear", "arrow_heavy",
                                                  "arrow_plague", "arrow_execute", "arrow_storm", "arrow_void"):
        index = min(2, max(0, _arrow["cost"]))
        if _cid not in quiver.TIERS[index]:
            quiver.TIERS[index] += (_cid,)

# У новых карт и печатей — свои кадры иллюстраций, чтобы не совпадать со старыми.
_CZN_HUNTER = (
    "opening_found opening_found_v charged_shot charged_shot_iii guilty_pleasure_i guilty_pleasure_iv "
    "unlimited_firepower_v quiver_reload draw_release draw_release_ii extended_magazine flashbang rpg7 "
    "chain_fire chain_fire_v lethal_design demon_dance demon_dance_v seize_opportunity_v stealth_reload "
    "stealth_reload_iv with_all_my_heart with_all_my_heart_v radiant_smile blooming_love blooming_love_ii "
    "cmere_i cmere_iii cmere_v pistol_of_purification hollow_verdict sadistic_restraint dispersed_desire "
    "insatiable_cravings"
).split()
for _i, _key in enumerate(_CZN_HUNTER):
    CARDS["gh_" + _key]["ill"] = [CARDS["gh_" + _key]["ill"][0], 0.5, round(0.41 + 0.001 * _i, 3), 1.0]
# Хост: shot | attack | guard | move | trap | ambush | ambush_attack | huntcard | area.
SEAL_SPECS = [
    # Прицел
    ("gh_s_focus", 2, "Зоркий прицел", "shot", [(when("focus"), "plus", 3)],
     "При Прицеле: +3 урона."),
    ("gh_s_far", 1, "Дальний глаз", "shot", [(when("far", 4), "plus", 2)],
     "Издалека 4+: +2 урона."),
    ("gh_s_steady", 2, "Ровное дыхание", "shot", [(when("not_walked"), "plus", 3)],
     "Без шага в этот ход: +3 урона."),
    ("gh_s_first_shot", 2, "Смена угла", "shot", [(when("switch_target"), "do", [op("mark", 2)])],
     "При смене цели наложи 2 Метки."),
    ("gh_s_pierce", 2, "Бронебой", "shot", [(None, "pierce", 0)],
     "Выстрел пробивает блок."),
    ("gh_s_expose", 2, "Уязвимое место", "shot", [(when("first"), "do", [op("vulnerable", 1)])],
     "Первым за ход: уязвимость 1."),
    ("gh_s_aimed", 2, "Наводка", "shot", [(when("focus"), "do", [op("mark", 2)])],
     "При Прицеле: ещё метка 2."),
    ("gh_s_last_shot", 2, "Добивающий выстрел", "shot", [(when("wounded"), "plus", 4)],
     "По раненой цели: +4 урона."),
    ("gh_s_scope", 3, "Точная оптика", "shot", [(when("far", 5), "do", [op("mark", 3)])],
     "Издалека 5+ оставь 3 Метки для следующего удара."),
    ("gh_s_double_aim", 3, "Двойной прицел", "shot", [(when("focus"), "do", [op("draw", 1)])],
     "С Прицелом возьми карту."),
    ("gh_s_reload", 2, "Перезарядка", "shot", [(when("not_walked"), "do", [op("draw", 1)])],
     "Без шага в этот ход: взять карту."),
    ("gh_s_pin", 3, "Пригвоздить", "shot", [(when("marked"), "do", [op("root", 1)])],
     "По помеченной цели: корни 1."),
    # Колчан
    ("gh_s_hunt", 2, "Запасная стрела", "generator", [(None, "flag", "extra_arrow")],
     "Создай ещё одну Стрелу первого выбранного вида."),
    ("gh_s_hunt_bonus", 2, "Смена добычи", "shot", [(when("switch_target"), "plus", 3)],
     "При смене цели +3 урона."),
    ("gh_s_hunt_final", 3, "Верная рука", "generator", [(None, "do", [op("focus")])],
     "Получи Прицел."),
    ("gh_s_mark_hunt", 2, "Клеймо", "huntcard", [(when("marked"), "plus", 3)],
     "По помеченной цели: +3 урона."),
    ("gh_s_bleed", 2, "Кровавый след", "huntcard", [(when("bleeding"), "plus", 4)],
     "По кровоточащей цели: +4 урона."),
    ("gh_s_pack", 2, "Стая", "huntcard", [(when("after", tag="Стрела"), "do", [op("draw", 1)])],
     "После Стрелы возьми карту."),
    ("gh_s_chase", 2, "Не отпускать", "huntcard", [(when("after", tag="Стрела"), "do", [op("block", 3)])],
     "После Стрелы получи 3 защиты."),
    ("gh_s_blood_hunt", 3, "Кровожадность", "huntcard", [(when("wounded"), "plus", 5)],
     "По раненой цели: +5 урона."),
    ("gh_s_hunt_after", 2, "По следу", "huntcard",
     [(when("after", tag="Колчан"), "do", [op("evasion", 1)])],
     "После карты Колчана получи Уворот."),
    ("gh_s_mark_after", 2, "Раненая добыча", "huntcard",
     [(when("marked"), "do", [op("mark", 1)])], "По помеченной цели: ещё метка 1."),
    ("gh_s_hunt_first", 2, "Первый след", "huntcard", [(when("first"), "do", [op("draw", 1)])],
     "Первой за ход возьми карту."),
    ("gh_s_hunt_legs", 3, "Без устали", "huntcard",
     [(when("after", tag="Стрела"), "do", [op("draw", 1), op("block", 3)])],
     "После Стрелы возьми карту и получи 3 защиты."),
    # Засада
    ("gh_s_trap_power", 2, "Острые зубья", "trap", [(None, "trap_plus", 3)],
     "Капкан наносит на 3 больше."),
    ("gh_s_trap_draw", 2, "Скрытая засада", "trap", [(when("not_walked"), "do", [op("draw", 1)])],
     "Без шага в этот ход: взять карту."),
    ("gh_s_evasion", 2, "Скрытность", "guard", [(when("evasion"), "do", [op("block", 3)])],
     "При Увороте: ещё 3 защиты."),
    ("gh_s_ambush", 2, "Удар из тени", "ambush_attack", [(when("not_walked"), "plus", 4)],
     "Без шага в этот ход: +4 урона."),
    ("gh_s_first_trap", 2, "Засада с места", "ambush_attack",
     [(when("first"), "do", [op("mark", 2)])], "Первым за ход: метка 2."),
    ("gh_s_slip", 3, "Скользкий", "guard", [(when("evasion"), "do", [op("draw", 1)])],
     "При Увороте: взять карту."),
    ("gh_s_root", 3, "Силки", "shot", [(when("not_walked"), "do", [op("root", 1)])],
     "Без шага в этот ход: корни 1."),
    ("gh_s_cover", 2, "Укрытие", "guard", [(when("not_walked"), "do", [op("block", 4)])],
     "Без шага в этот ход: ещё 4 защиты."),
    ("gh_s_shadow", 3, "Тень", "ambush", [(when("evasion"), "do", [op("focus")])],
     "При Увороте получи Прицел."),
    ("gh_s_knife", 2, "Точный бросок", "shot", [(when("adjacent"), "plus", 4)],
     "Вплотную: +4 урона."),
    ("gh_s_trap_reload", 2, "Переставить капкан", "trap", [(None, "do", [op("draw", 1)])],
     "После розыгрыша: взять карту."),
    ("gh_s_master", 4, "Мастер засад", "ambush", [(when("evasion"), "do", [op("focus"), op("block", 3)])],
     "При Увороте получи Прицел и 3 защиты."),
]
SEAL_SPECS += [
    ("gh_s_feather", 2, "Маховое перо", "shot", [(when("switch_target"), "do", [op("bleed", 3)])], "Смена цели · 3 кровотечения."),
    ("gh_s_mire", 3, "Трясина", "shot", [(when("poisoned", 4), "do", [op("root", 1)])], "При 4 Яда на цели обездвижь её."),
    ("gh_s_scent", 2, "Запах крови", "attack", [(when("bleeding"), "do", [op("poison", 3)])], "По кровоточащей цели наложи 3 Яда."),
    ("gh_s_wire", 2, "Струна", "trap", [(when("focus"), "do", [op("draw", 1)])], "В Прицеле возьми карту после установки."),
    ("gh_s_flush", 3, "Вспугнуть", "move", [(when("evasion"), "do", [op("draw", 1)])], "При Уклонении получи карту."),
    ("gh_s_hide", 4, "Засидка", "guard", [(when("no_adjacent"), "do", [op("focus"), op("block", 3)])], "Без врагов рядом дай Прицел и 3 защиты."),
] + quiver.SEALS
SEALS = {k: (r, name, text) for k, r, name, _host, _effects, text in SEAL_SPECS}
DECOR = {k: effects for k, _r, _name, _host, effects, _text in SEAL_SPECS}
HOST = {k: host for k, _r, _name, host, _effects, _text in SEAL_SPECS}
SEAL_SCHOOL = {k: ("Прицел", "Колчан", "Засада")[i // 12]
               for i, (k, *_rest) in enumerate(SEAL_SPECS[:36])}


def is_card(cid):
    return cid in CARDS


def _source(c):
    return CARDS.get(c.cid, c.base)


def _ops(main):
    out = []
    for o in main.get("do", ()):
        out.append(o)
        out.extend(o.get("do", ()))
    return out


def _tags(base):
    return set(base.get("tags", ()))


def fits(c, key):
    if key not in HOST:
        return False
    base = _source(c)
    if c.base["main"].get("inherit") and base["main"].get("quiver"):
        kind = base["main"]["quiver"][0]
        if any(_fits(TOKENS[cid], cid, key) for cid in quiver.arrow_ids(kind)):
            return True
    return _fits(base, c.cid, key)


def _fits(base, cid, key):
    if base.get("grove_hero") != "hunter":
        return False
    main = base["main"]
    ops = [o["op"] for o in _ops(main)]
    tags = _tags(base)
    kind = HOST[key]
    if kind in ("generator", "quiver", "venom", "consume", "apply_poison"):
        return quiver.accepts(kind, cid, main, ops)
    if kind == "shot":
        if "damage" not in ops and any(action in ("plus", "mult") for _, action, _ in DECOR[key]):
            return False
        if not (main.get("ranged") and "damage" in ops or "Выстрел" in tags):
            return False
        if key == "gh_s_scope" and main.get("range", 0) < 5:
            return False
        if key == "gh_s_pierce":
            return any(o["op"] == "damage" and not o.get("ignore_shield") for o in _ops(main))
        return True
    if kind == "attack":
        return "damage" in ops
    if kind == "guard":
        return "block" in ops or "evasion" in ops or main.get("target") == "self"
    if kind == "move":
        return main.get("target") in ("cell_step", "cell_dash") or "retreat" in ops
    if kind == "trap":
        return "trap" in ops and not (key == "gh_s_trap_power" and cid == "gh_field_3")
    if kind == "ambush":
        return "Засада" in tags
    if kind == "ambush_attack":
        return "Засада" in tags and "damage" in ops
    if kind == "huntcard":
        needs_hit = any(kind == "plus" or (cond and cond["k"] in ("marked","bleeding","wounded"))
                        for cond, kind, value in DECOR[key])
        return ("damage" in ops if needs_hit else "Колчан" in tags)
    if kind == "area":
        return main.get("target") == "area" or "aoe_adjacent" in ops
    return False


def _add_plus(main, cond, n):
    if cond:
        main.setdefault("if", []).append({"when": dict(cond), "plus": n})
        return
    for o in main.get("do", ()):
        if o["op"] in ("damage", "body_slam"):
            o["n"] = o.get("n", 0) + n
            return
        if o["op"] in ("aoe_adjacent", "aoe_radius"):
            for child in o.get("do", ()):
                if child["op"] in ("damage", "body_slam"):
                    child["n"] = child.get("n", 0) + n
                    return


def decorate(c, keys):
    keys = [k for k in DECOR if k in keys]
    if not keys:
        return
    d = deepcopy(c.base)
    main = d["main"]
    for key in keys:
        if "gh_s_inherit" in keys and main.get("quiver") and not _fits(_source(c), c.cid, key):
            continue  # Печать только на созданных Стрелах.
        for cond, kind, value in DECOR[key]:
            if kind == "flag":
                main[value] = True
                if value == "catalysis":
                    d["exhaust"] = True
            elif kind == "plus":
                _add_plus(main, cond, value)
            elif kind == "mult":
                main.setdefault("if", []).append({"when": dict(cond or {"k": "always"}), "mult": value})
            elif kind == "do":
                if cond:
                    main.setdefault("if", []).append({"when": dict(cond), "do": [dict(v) for v in value]})
                else:
                    main["do"] = [*main.get("do", ()), *[dict(v) for v in value]]
            elif kind == "pierce":
                for o in _ops(main):
                    if o["op"] == "damage":
                        o["ignore_shield"] = True
            elif kind == "trap_plus":
                for o in _ops(main):
                    if o["op"] == "trap":
                        o["n"] = o.get("n", 0) + value
            elif kind == "reach":
                for field in ("step", "dash", "reach", "range"):
                    if field in main:
                        main[field] += value
            elif kind == "tag":
                d["tags"] = list(dict.fromkeys((*d.get("tags", ()), value)))
            elif kind == "rule":
                d["rules"] = list(dict.fromkeys((*d.get("rules", ()), value)))
    c.base, c._d = d, None


# ---------------------------------------------------------------- школы
GROUPS = (
    ("Прицел", "Наведись, поймай Прицел и пробей линию: дальние выстрелы, метки и смертельный выстрел.",
     "aim shot_aim snipe line scope long_shot steady pierce_arrow range_finder deadeye set_shot cover_shot focus_ring big_scope execute_shot",
     "shot_aim", "focus"),
    ("Колчан", "Создавай Стрелы и чередуй цели. Неиспользованные Стрелы в руке изгоняются в конце хода.",
     "field_7 hunt_mark mark_shot hunt_final stalk drive blood_scent hunt_call blood_arrow wounded_prey mark_web follow_echo track predator alpha",
     "stalk", "hunt"),
    ("Засада", "Ставь капканы, уходи в Уворот и стреляй с места: засада наказывает за неосторожный шаг.",
     "trap slip ambush spike_trap smoke net bear_trap lure knife shadow_step pit cover snare_shot shadow_shot master_trap",
     "trap", "trap_power"),
)


def campaign():
    base = (BASIC["attack"], BASIC["attack"], BASIC["movement"], BASIC["movement"], BASIC["defense"])
    lessons, marks, anchors = [], [], []
    for land, group in zip(SCHOOLS, GROUPS):
        theme, text, ids, host, mark = group
        extra = {"Прицел": "watch quiver gunner seeker",
                 "Колчан": "bloodmoon pack barb cross lantern horn moon",
                 "Засада": "tripwire escape sentry briar"}
        cards = tuple("gh_" + k for k in (ids + " " + extra[theme]).split())
        seals = tuple(k for k, school in SEAL_SCHOOL.items() if school == theme)
        support = tuple("gh_" + k for k in (
            "aim", "steady", "snipe", "chase_shot", "hunt_final", "mark_shot", "trap", "slip",
            "echo_shot", "echo_chase", "echo_second", "echo_third", "echo_volley", "echo_final",
            "pierce_line", "volley_fan", "final_verdict", "mark_heart", "bleed_shot", "evade_shot",
            "venom_shot", "toxin", "venom_volley", "plague_shot", "chain_shot", "chain_mark", "chain_dodge",
            "venom_chain", "infect_mark", "corrode", "plague_cloud", "epidemic", "virulence",
            "toxic_toll", "antidote", "septic_shot",
            "chizuru_shackles", "chizuru_oni", "chizuru_shadow", "chizuru_eclipse")
            if "gh_" + k not in cards)
        lessons.append(replace(
            land, theme=theme, lesson=text, starter=base + cards[:5],
            opening=(*cards[:3], BASIC["movement"], BASIC["defense"]),
            cards=cards, support=support, neutral=(), seals=seals))
        marks.append(("gh_" + host, "gh_s_" + mark))
        anchors.append(cards[0])
    free = replace(
        FREE, starter=base + tuple(FREE.starter[5:]),
        opening=(BASIC["movement"], BASIC["attack"], "n_czn_precision", "n_czn_rally", BASIC["defense"]))
    return (*lessons, free), tuple(marks), tuple(anchors)
