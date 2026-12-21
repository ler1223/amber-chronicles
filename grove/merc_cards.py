"""Наёмник в «Большой вылазке»: карты, печати и три учебные школы.

Серия из трёх карт одного типа определяет бонусы приёмов.
Шаги копят Разгон, удар его тратит.
Школы добавляют три различимых плана:
- Натиск: движение, разгон, тараны и толчки;
- Стойка: защита, контратака, шипы и удар щитом;
- Надлом: Надлом, столкновения, стены и добивание.
"""
from copy import deepcopy
from dataclasses import replace

from .content import card
from . import arsenal, doctrines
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


def add(key, name, cost, rank, vfx, tags, target, ops, *, type=None,
        conds=None, rules=(), art=None, **main):
    d = card(name, cost, tags, target, ops, rarity=rank, rules=rules, vfx=vfx, **main)
    d["ill"] = [art or ("steel_" + key), 0.5, 0.5, 1.0]
    for condition in conds or ():
        when = condition["when"]
        if when["k"] == "formation":
            condition["ill"] = [f"steel_{key}_{when['n']}", 0.5, 0.5, 1.0]
    d["grove_hero"] = "merc"
    if rank >= 4:
        d["grove_rarity"] = "Легендарная" if rank == 5 else "Эпическая"
    if type:
        d["type"] = type
    if main.get("power"):
        d["tags"].append("Постоянство")
    if conds:
        d["main"]["if"] = conds
    if rank >= 5:
        d["deck_unique"] = True
    CARDS["gm_" + key] = d
    return d


# ---------------------------------------------------------------- базовые
add("strike", "Удар", 1, 1, "power_strike", "Удар|Натиск",
    "enemy", [op("damage", 6)], range=1)
CARDS["gm_strike"]["alt"] = {"target": "enemy", "range": 1, "do": [op("damage", 2)]}
add("guard", "Оборона", 1, 1, "shield_wall", "Стойка|Защита",
    "self", [op("block", 5)])
CARDS["gm_guard"]["alt"] = {"target": "self", "do": [op("block", 2)]}
add("step", "Боевой шаг", 1, 1, "rush", "Натиск|Шаг",
    "cell_step", [], step=3)
BASIC = {"attack": "gm_strike", "defense": "gm_guard", "movement": "gm_step"}

# ---------------------------------------------------------------- Натиск
add("charge", "Разбег", 1, 1, "rush", "Натиск|Шаг",
    "cell_step", [op("block", 2)], step=3,
    conds=[iff(when("run", 3), do=[op("momentum", 1), op("energy", 1)])])
add("press", "Натиск", 1, 1, "power_strike", "Натиск|Толчок|Удар",
    "reach", [op("damage", 3)], reach=3,
    conds=[iff(when("formation", 1), do=[op("fracture", 2)]),
           iff(when("formation", 2), do=[op("draw", 1), op("momentum", 2)]),
           iff(when("formation", 3), plus=5, do=[op("push", 3)])])
add("shoulder", "Удар плечом", 1, 1, "shield_bash", "Натиск|Удар",
    "enemy", [op("damage", 2)], range=1,
    conds=[iff(when("formation", 2), do=[op("stun"), op("fracture", 1)]),
           iff(when("momentum", 3), do=[op("push", 2)])])
add("ram", "Таран", 2, 2, "ram_collapse", "Натиск|Толчок|Удар",
    "reach", [op("damage", 3), op("push", 2)], reach=4,
    conds=[iff(when("run", 3), plus=5), iff(when("formation", 3), plus=6, do=[op("push", 1)])])
add("stamp", "Топот", 1, 2, "quake_strike", "Натиск|Область",
    "self", [{"op": "aoe_adjacent", "do": [op("damage", 4), op("push", 1)]}], type="attack")
add("skid", "Резкая остановка", 1, 1, "shield_wall", "Натиск|Стойка|Защита",
    "self", [op("block", 3, mom_k=2), note("Ещё +2 защиты за каждый Разгон; Разгон тратится.")])
add("breath", "Второе дыхание", 1, 1, "shield_wall", "Натиск|Защита",
    "self", [op("block", 3)], conds=[iff(when("formation", 2), do=[op("momentum", 2), op("draw", 1)])])
add("warmup", "Разминка", 1, 2, "haste", "Натиск|Шаг",
    "self", [op("momentum", 2)], conds=[iff(when("formation", 1), do=[op("draw", 1)])])
add("sprint", "Спринт", 1, 2, "rush", "Натиск|Шаг",
    "cell_step", [op("momentum", 1), op("draw", 1)], step=2)
add("backhand", "Обратный удар", 1, 2, "power_strike", "Натиск|Толчок|Удар",
    "enemy", [op("damage", 4), note("Перебрось за спину. Если клетка недоступна, нанеси 2 Надлома.")], range=1)
add("overrun", "Снести", 2, 2, "ram_collapse", "Натиск|Толчок|Удар",
    "reach", [op("damage", 3), op("push", 2)], reach=3,
    conds=[iff(when("wall"), plus=5), iff(when("formation", 3), do=[op("stun"), op("block", 5)])])
add("inertia", "Инерция", 2, 3, "power_strike", "Натиск|Удар",
    "enemy", [op("damage", 6), op("push", 1), note("При Разгоне 3+ можно занять место цели без Разгона.")], range=1)
add("windup", "Завестись", 1, 2, "e_war_cry", "Натиск|Стойка",
    "self", [op("momentum", 2)],
    conds=[iff(when("not_walked"), do=[op("block", 4)])])
add("unstoppable", "Неудержимый", 2, 4, "e_war_cry", "Натиск|Сила",
    "self", [op("momentum", 1)], type="power",
    power={"discipline": "Сохраняй Разгон между ходами."})
add("finisher", "Сокрушительный наскок", 2, 4, "ram_collapse",
    "Натиск|Толчок|Удар", "reach", [op("damage", 4), op("push", 2)], reach=5,
    conds=[iff(when("momentum", 4), plus=7, do=[op("stun")]), iff(when("formation", 3), plus=9)])

# ---------------------------------------------------------------- Стойка
add("guard_up", "Крепкая стойка", 1, 1, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4)],
    conds=[iff(when("formation", 1), do=[op("block", 4)]),
           iff(when("formation", 2), do=[op("counter", 1)]),
           iff(when("formation", 3), do=[op("fort"), op("thorns", 3)])])
add("bash", "Удар щитом", 1, 1, "shield_bash", "Стойка|Удар|Толчок",
    "enemy", [op("damage", 2), op("push", 1)], range=1,
    conds=[iff(when("shielded", 8), plus=5), iff(when("formation", 2), do=[op("block", 5)])])
add("slam", "Таран щитом", 1, 2, "shield_bash", "Стойка|Удар|Толчок",
    "enemy", [op("body_slam", 3, shield_cap=16)], range=1, type="attack",
    conds=[iff(when("shielded", 10), do=[op("push", 1)])])
add("brace", "Принять удар", 1, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 5), op("counter", 1)])
add("thorns", "Шипастый доспех", 1, 2, "e_war_cry", "Стойка|Шипы|Защита",
    "self", [op("block", 3), op("thorns", 3)])
add("fort", "Держать строй", 2, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 10), op("fort")])
add("counter_stance", "Ответная стойка", 2, 3, "shield_wall", "Стойка|Защита",
    "self", [op("block", 6)], type="power",
    power={"discipline": "Первый полностью закрытый щитом ближний удар за ход отталкивает нападающего на 1."})
add("wall", "Стена щитов", 2, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block_double", 8, min=10)])
add("rampart", "Оплот", 3, 3, "mountain_hold", "Стойка|Защита",
    "self", [op("block", 12)], type="power",
    power={"discipline": "Если не двигался с розыгрыша или начала хода, сохрани половину защиты."})
add("bulwark", "Стойкий дух", 1, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4), op("cleanse")],
    conds=[iff(when("formation", 3), do=[op("block_double", 6, min=8)])])
add("shield_crush", "Дробить щитом", 2, 3, "shield_bash", "Стойка|Удар|Толчок",
    "enemy", [op("damage", 4, per={"what": "shield", "k": 1, "div": 2}), op("push", 1)], range=1,
    conds=[iff(when("shielded", 10), plus=3)])
add("hold_line", "Удержать рубеж", 1, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4), note("До твоего хода останови первого подошедшего врага и ударь на 3 + половину защиты.")])
add("iron_skin", "Железная кожа", 2, 3, "mountain_hold", "Стойка|Шипы|Защита",
    "self", [op("thorns", 4), op("fort"), op("block", 4)])
add("second_wind", "Собраться с силами", 1, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4), op("heal", 2)],
    conds=[iff(when("not_walked"), do=[op("draw", 1)])])
add("indomitable", "Несгибаемый", 3, 4, "mountain_hold", "Стойка|Защита",
    "self", [op("block", 12), op("counter", 2), op("fort")],
    conds=[iff(when("hurt"), do=[op("block", 6)])])

# ---------------------------------------------------------------- Надлом
add("break", "Надломить", 1, 1, "power_strike", "Надлом|Толчок|Удар",
    "enemy", [op("damage", 4), op("fracture", 1), op("push", 1)], range=1)
add("frac_cut", "Подрезать сухожилие", 1, 2, "blood_strike", "Надлом|Удар|Кровь",
    "enemy", [op("damage", 2), op("fracture", 1), op("bleed", 2)], range=1,
    conds=[iff(when("formation", 1), do=[op("weak", 2)]), iff(when("bleeding"), plus=5)])
add("shove", "Пихнуть в стену", 1, 1, "shield_bash", "Надлом|Толчок",
    "reach", [op("fracture", 1), op("push", 2)], reach=2)
add("hook", "Крюк", 1, 2, "hook", "Надлом|Толчок|Удар",
    "enemy", [op("fracture", 1), op("pull", 2), op("damage", 4)], range=3,
    conds=[iff(when("fracture"), do=[op("block", 5), op("draw", 1)])])
add("quake", "Землетряс", 2, 3, "quake_strike", "Надлом|Область|Толчок",
    "area", [op("damage", 4), op("fracture", 1), op("push", 1)], range=3, radius=1)
add("collide", "Столкнуть", 2, 3, "ram_collapse", "Надлом|Толчок",
    "enemy", [op("collide_x2"), op("push", 3)], range=2)
add("crumble", "Расколоть", 2, 3, "ram_collapse", "Надлом|Удар",
    "enemy", [op("damage", 6, per={"what": "fracture", "k": 4}), op("clear_fracture")], range=1,
    conds=[iff(when("fracture"), do=[op("energy", 1)])])
add("brittle", "Хрупкая броня", 1, 2, "e_war_cry", "Надлом|Клич",
    "enemy", [op("fracture", 2), op("weak", 1)], range=5)
add("shatter", "Обвал", 3, 3, "quake_strike", "Надлом|Область|Толчок",
    "area", [op("damage", 6), op("fracture", 1), op("push", 1),
             note("Соседи уже надломленных целей получают 1 Надлом без цепной реакции.")], range=4, radius=1)
add("blood_trail", "Кровавый след", 1, 2, "blood_strike", "Надлом|Кровь|Удар",
    "reach", [op("damage", 5), op("bleed", 3)], reach=3,
    conds=[iff(when("fracture"), plus=3)])
add("corner", "Загнать в угол", 1, 2, "shield_bash", "Надлом|Толчок|Удар",
    "enemy", [op("damage", 4), op("fracture", 1), op("push", 2)], range=1,
    conds=[iff(when("wall"), plus=4)])
add("hammerfall", "Молот надлома", 3, 4, "power_strike", "Надлом|Удар",
    "enemy", [op("damage", 8), op("fracture", 2)], range=1, type="power",
    power={"discipline": "Первое столкновение надломленной цели за ход вернёт карту Натиска из сброса."})
add("blood_rush", "Кровавый рывок", 2, 3, "ram_collapse", "Надлом|Кровь|Шаг",
    "reach", [op("damage", 3), op("bleed", 2)], reach=4,
    conds=[iff(when("wounded"), plus=7), iff(when("formation", 2), do=[op("draw", 1)])])
add("execute", "Казнь надломом", 2, 3, "power_strike", "Надлом|Удар",
    "enemy", [op("damage", 6), op("fracture", 1)], range=1,
    conds=[iff(when("wounded"), mult=2), iff(when("fracture"), plus=4)])
add("ruin", "Сокрушение", 2, 5, "ram_collapse", "Надлом|Удар",
    "enemy", [op("damage", 4, per={"what": "fracture", "k": 5}), op("clear_fracture")], range=1,
    conds=[iff(when("fracture"), do=[op("block", 8)]), iff(when("formation", 3), mult=2)])

add("march", "Походный строй", 2, 3, "e_war_cry", "Натиск|Стойка",
    "self", [op("momentum", 1)], type="power",
    power={"on": "step", "once": True, "do": [op("block", 4)]})
add("pursue", "За проломом", 2, 4, "haste", "Натиск|Толчок",
    "self", [op("draw", 1)], type="power",
    power={"discipline": "Раз за ход после сдвига врага на 2+ клетки получи 2 Разгона и верни Шаг из сброса."})
add("bastion", "Зубцы бастиона", 2, 3, "shield_wall", "Стойка|Шипы",
    "self", [op("block", 4)], type="power",
    power={"on": "play", "tag": "Стойка", "once": True, "do": [op("thorns", 2)]})
add("anvil", "Живая наковальня", 2, 4, "mountain_hold", "Стойка|Надлом",
    "self", [op("block", 6)], type="power",
    power={"discipline": "Каждый враг, ударивший в защиту в ближнем бою, получает 1 Надлом."})
add("fault", "Линия разлома", 2, 3, "quake_strike", "Надлом|Толчок",
    "self", [op("draw", 1)], type="power",
    power={"discipline": "Первое столкновение за ход наносит ещё 4 урона врагам рядом с местом удара."})
add("harvest", "Военные трофеи", 2, 4, "e_war_cry", "Надлом|Натиск",
    "self", [op("momentum", 1)], type="power",
    power={"discipline": "Раз за ход за гибель врага с Надломом верни Удар из сброса и получи 1 энергию к своему ходу."})

add("metal", "Металлизация", 2, 3, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4)], type="power",
    conds=[iff(when("formation", 2), do=[op("draw", 1)])],
    power={"discipline": "В окружении нанеси соседям половину первой защиты от каждой карты. Округление вверх, до 6 урона."})
add("crystal", "Кристаллизация", 2, 4, "mountain_hold", "Стойка|Защита",
    "self", [op("block", 3)], type="power",
    conds=[iff(when("formation", 3), do=[op("block", 8)])],
    power={"discipline": "В конце хода +4 защиты. Переноси до 16 оставшейся защиты на следующий ход."})

add("hatchet", "Возвратный топор", 1, 4, "hook", "Трофей|Надлом|Кровь",
    "enemy", [op("damage", 4), note("Когда ты убиваешь врага, эта карта возвращается в руку.")], range=4,
    conds=[iff(when("fracture"), do=[op("bleed", 4)])])
add("nick", "Открыть рану", 1, 1, "blood_strike", "Кровь|Удар|Вдохновение",
    "enemy", [op("damage", 2), op("bleed", 4)], range=1,
    conds=[iff(when("inspiration"), do=[op("fracture", 2)])])
add("chain", "Рваная цепь", 1, 2, "hook", "Надлом|Кровь",
    "enemy", [op("pull", 2)], range=4,
    conds=[iff(when("bleeding"), do=[op("draw", 1), op("fracture", 2)])])
add("aegis", "Щит с шипами", 2, 3, "shield_wall", "Стойка|Кровь|Защита",
    "self", [op("block", 5), op("counter", 1)], type="power", power={"mod": "counter_bleed"})
add("saw", "Зубчатое лезвие", 2, 3, "blood_strike", "Надлом|Удар|Кровь",
    "enemy", [op("damage", 2, per={"what": "bleed", "k": 2})], range=1,
    conds=[iff(when("fracture"), do=[op("counter", 1)])])
add("ruby", "Кровавый обет", 1, 2, "shield_wall", "Стойка|Кровь|Защита|Вдохновение",
    "self", [op("block", 2, per={"what": "foes_bleeding", "k": 4})],
    conds=[iff(when("inspiration"), do=[op("counter", 1), op("draw", 1)])])
add("bind", "Режущая повязка", 1, 2, "blood_strike", "Стойка|Кровь|Удар",
    "enemy", [op("damage", 2), op("bleed", 2)], range=1,
    conds=[iff(when("shielded", 6), do=[op("counter", 1), op("draw", 1)])])
for _id in ("hatchet", "nick", "chain", "aegis", "saw", "ruby", "bind"):
    CARDS["gm_" + _id]["ill"][0] = "blood_" + _id

# ---------------------------------------------------------------- Серебряная вуаль и связки школ
# Вуаль копится (до 3) за защиту от карт; каждый стак усиливает атаки от защиты на 20%.
add("veil_guard", "Серебряный щит", 1, 1, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 5)], art="card_m_shieldwall")
add("veil_jab", "Серебряный тычок", 1, 1, "shield_bash", "Стойка|Удар|Вуаль",
    "enemy", [op("damage", 2, per={"what": "silver", "k": 2})], range=1, type="attack",
    art="card_m_stance_ready")
add("blood_first", "Первая кровь", 1, 1, "blood_strike", "Кровь|Удар",
    "enemy", [op("damage", 3)], range=1, type="attack",
    conds=[iff(when("full_hp"), do=[op("bleed", 3)])], art="card_m_blood_trail")
add("push_wave", "Встречный толчок", 1, 1, "shield_bash", "Натиск|Толчок|Удар|Вуаль",
    "enemy", [op("damage", 2), op("push", 1)], range=1, type="attack",
    conds=[iff(when("silver", 1), do=[op("block", 3)])], art="card_m_bulldoze")

add("veil_step", "Скользящий шаг", 1, 2, "haste", "Натиск|Стойка|Шаг|Вуаль",
    "cell_step", [op("block", 3), op("momentum", 1)], step=2, art="card_m_acc_boost")
add("silver_edge", "Серебряный выпад", 1, 2, "shield_bash", "Стойка|Удар|Вуаль",
    "enemy", [op("damage", 2, per={"what": "silver", "k": 3})], range=1, type="attack",
    art="card_m_shieldbreak")
add("veil_hold", "Серебряный рубеж", 1, 2, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 4)], conds=[iff(when("silver", 2), do=[op("block", 4)])],
    art="card_m_brace")
add("veil_cleanse", "Серебряный оберег", 1, 2, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 4), op("cleanse")],
    conds=[iff(when("silver", 2), do=[op("draw", 1)])], art="card_m_counter")
add("blood_guard", "Кровавый щит", 1, 2, "blood_strike", "Кровь|Стойка|Защита|Вуаль",
    "enemy", [op("bleed", 2), op("block", 4)], range=1, art="card_m_blood_exchange")
add("blood_price", "Цена крови", 1, 2, "e_war_cry", "Кровь|Натиск|Вуаль",
    "self", [op("lose_hp", 2), op("momentum", 1), op("block", 6)], art="card_m_bloodpact")
add("fracture_ward", "Надломленный бастион", 1, 2, "shield_bash", "Надлом|Стойка|Удар|Вуаль",
    "enemy", [op("damage", 3), op("fracture", 1)], range=1, type="attack",
    conds=[iff(when("fracture"), do=[op("block", 4), op("counter", 1)])], art="card_m_fr_break")
add("duelist", "Поединок", 1, 2, "power_strike", "Стойка|Удар|Кровь",
    "enemy", [op("damage", 3)], range=1, type="attack",
    conds=[iff(when("duel"), plus=4, do=[op("counter", 1)])], art="card_m_duelist")

add("silver_surge", "Серебряный разряд", 2, 3, "quake_strike", "Стойка|Область|Вуаль",
    "self", [{"op": "aoe_adjacent", "do": [op("damage", 4, per={"what": "silver", "k": 4})]},
             {"op": "clear_silver"}], type="attack", art="card_m_ring")
add("veil_bulwark", "Зеркальная стойка", 2, 3, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 6), op("counter", 1)],
    conds=[iff(when("silver", 3), do=[op("block", 6), op("counter", 1)])], art="card_m_stance_guard")
add("veil_blessing", "Благословение вуали", 1, 3, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 0, per={"what": "silver", "k": 3}), {"op": "clear_silver"}, op("draw", 1)],
    art="card_m_stance_knight")
add("quake_ward", "Земляной оберег", 2, 3, "quake_strike", "Надлом|Стойка|Защита|Область|Вуаль",
    "self", [op("block", 5), {"op": "aoe_adjacent", "do": [op("fracture", 1)]}], art="card_m_quake")
add("push_guard", "Таранный щит", 2, 3, "shield_bash", "Натиск|Стойка|Толчок|Вуаль",
    "enemy", [op("push", 2), op("block", 5)], range=2,
    conds=[iff(when("silver", 2), do=[op("momentum", 1)])], art="card_m_wallbash")
add("veil_ram", "Таран вуали", 2, 3, "ram_collapse", "Натиск|Стойка|Толчок|Удар|Вуаль",
    "reach", [op("damage", 4), op("push", 2)], reach=3, type="attack",
    conds=[iff(when("silver", 2), do=[op("block", 4)])], art="card_m_acc_charge")

add("veil_hammer", "Молот вуали", 2, 4, "power_strike", "Стойка|Удар|Вуаль",
    "enemy", [op("body_slam", 5, shield_cap=30)], range=1, type="attack",
    conds=[iff(when("silver", 2), do=[op("push", 2)])], art="card_m_acc_hammerblade")
add("red_tide", "Красный прилив", 2, 4, "blood_strike", "Кровь|Надлом|Область|Удар",
    "area", [op("damage", 3, per={"what": "bleed", "k": 2})], range=4, radius=1, type="attack",
    art="card_m_rend")
add("avalanche", "Лавина", 3, 4, "quake_strike", "Надлом|Толчок|Область|Удар",
    "area", [op("damage", 5), op("push", 1), op("fracture", 1)], range=4, radius=1, type="attack",
    art="card_m_acc_bonebreaker")
add("iron_oath", "Железная клятва", 2, 4, "mountain_hold", "Стойка|Защита|Вуаль",
    "self", [op("block", 12)],
    conds=[iff(when("silver", 3), do=[op("block", 6), op("counter", 1)])],
    art="card_m_czn_shelter_kick")
add("silver_verdict", "Серебряный приговор", 3, 5, "quake_strike", "Стойка|Область|Вуаль|Удар",
    "self", [{"op": "aoe_adjacent", "do": [op("damage", 6, per={"what": "silver", "k": 6})]},
             {"op": "clear_silver"}], type="attack", art="card_m_blade_storm")

arsenal.mercenary(add)
doctrines.mercenary(CARDS, add)

# ---------------------------------------------------------------- печати
# (ключ, редкость, название, хост, [(условие, вид, значение)], текст)
# Хост: move | guard | attack | push | area.
SEAL_SPECS = [
    # Натиск
    ("gm_s_nimble", 1, "Лёгкий бег", "move", [(None, "do", [op("momentum", 1)])],
     "После розыгрыша: +1 Разгон."),
    ("gm_s_spur", 2, "Шпоры", "move", [(when("run", 3), "do", [op("block", 4)])],
     "С разбега 3: ещё 4 защиты."),
    ("gm_s_ram", 2, "Тяжёлый таран", "attack", [(when("momentum", 3), "plus", 4)],
     "При Разгоне 3+: +4 урона (по области +2 каждой цели)."),
    ("gm_s_scatter", 2, "Разброс", "push", [(when("run", 3), "do", [op("push", 1)])],
     "С разбега 3: ещё толчок 1."),
    ("gm_s_slipstream", 1, "Попутный поток", "move", [(None, "do", [op("draw", 1)])],
     "После розыгрыша: взять карту."),
    ("gm_s_charge_guard", 2, "Щит на бегу", "move", [(when("run", 2), "do", [op("block", 3)])],
     "С разбега 2: ещё 3 защиты."),
    ("gm_s_first_step", 2, "Первый шаг", "move", [(when("first"), "do", [op("momentum", 2)])],
     "Первой за ход: +2 Разгона."),
    ("gm_s_burst", 3, "Взрывной рывок", "move",
     [(when("momentum", 4), "do", [op("draw", 1), op("momentum", 1)])],
     "При Разгоне 4+: взять карту и +1 Разгон."),
    ("gm_s_collision", 2, "Сбить с ног", "attack", [(when("run", 4), "do", [op("push", 1)])],
     "С разбега 4: ещё толчок 1."),
    ("gm_s_keep", 3, "Второй разбег", "attack", [(when("momentum", 3), "do", [op("momentum", 2)])],
     "При Разгоне 3+ верни 2 Разгона после удара."),
    ("gm_s_no_stop", 2, "Без остановки", "move", [(when("run", 2), "do", [op("momentum", 1)])],
     "С разбега 2: ещё +1 Разгон."),
    ("gm_s_wide", 2, "Широкий шаг", "move", [(None, "reach", 1)],
     "Дальность шага, рывка или подхода +1."),
    # Стойка
    ("gm_s_brace", 1, "Напрячь плечи", "guard", [(when("not_walked"), "do", [op("block", 3)])],
     "Без шага в этот ход: ещё 3 защиты."),
    ("gm_s_wall", 2, "Глухая защита", "guard", [(when("shielded", 10), "do", [op("block", 3)])],
     "При защите 10+: ещё 3 защиты."),
    ("gm_s_thorns_edges", 2, "Острые края", "guard", [(when("shielded", 8), "do", [op("thorns", 2)])],
     "При защите 8+: шипы 2."),
    ("gm_s_riposte", 2, "Ответ сдачи", "guard", [(None, "do", [op("counter", 1)])],
     "После розыгрыша: контратака 1."),
    ("gm_s_bulwark", 3, "Несокрушимость", "guard", [(None, "do", [op("fort")])],
     "После розыгрыша: оборона, половина защиты останется."),
    ("gm_s_counterplus", 3, "Крепкая рука", "guard",
     [(when("shielded", 12), "do", [op("counter", 1)])],
     "При защите 12+: ещё контратака 1."),
    ("gm_s_bash", 2, "Щит в лицо", "attack", [(when("shielded", 8), "plus", 4)],
     "При защите 8+: +4 урона (по области +2 каждой цели)."),
    ("gm_s_crush", 3, "Звено строя", "attack", [(when("formation", 2), "do", [op("block", 6)])],
     "Второй картой серии получи 6 защиты."),
    ("gm_s_last_stand", 3, "Последний рубеж", "guard",
     [(when("hurt"), "do", [op("block", 6)])], "Когда у героя меньше половины HP: ещё 6 защиты."),
    ("gm_s_double", 4, "Двойной отпор", "guard",
     [(when("shielded", 15), "do", [op("counter", 2), op("block", 4)])],
     "При защите 15+: контратака 2 и 4 защиты."),
    ("gm_s_fortress", 3, "Крепость", "guard",
     [(when("surrounded"), "do", [op("counter", 1), op("draw", 1)])], "В окружении получи Контратаку и возьми карту."),
    ("gm_s_steadfast", 2, "Стойкость", "guard",
     [(when("not_walked"), "do", [op("thorns", 2)])], "Без шага в этот ход: шипы 2."),
    # Надлом
    ("gm_s_crack", 2, "Трещина", "attack", [(None, "do", [op("fracture", 1)])],
     "После розыгрыша: Надлом 1."),
    ("gm_s_collapse", 2, "Обрушение", "attack", [(when("fracture"), "plus", 4)],
     "По надломленной цели: +4 урона."),
    ("gm_s_splinter", 2, "Осколки", "attack", [(when("wall"), "plus", 3)],
     "У стены за целью: +3 урона."),
    ("gm_s_wall_crush", 3, "Вбить в стену", "push", [(when("wall"), "do", [op("fracture", 2)])],
     "У стены за целью наложи ещё 2 Надлома."),
    ("gm_s_blood", 2, "Кровопускание", "attack", [(when("bleeding"), "plus", 4)],
     "По кровоточащей цели: +4 урона."),
    ("gm_s_first_break", 2, "Первый надлом", "attack", [(when("first"), "do", [op("fracture", 1)])],
     "Первой за ход: ещё Надлом 1."),
    ("gm_s_execute", 3, "Добивание", "attack", [(when("wounded"), "plus", 5)],
     "По раненой цели: +5 урона."),
    ("gm_s_shove", 2, "Сильный толчок", "push", [(None, "do", [op("push", 1)])],
     "После розыгрыша: ещё толчок 1."),
    ("gm_s_crush_push", 3, "Дробить при толчке", "push", [(None, "do", [op("fracture", 1)])],
     "После розыгрыша: Надлом 1."),
    ("gm_s_blood_seal", 2, "Кровавый след печатью", "attack", [(None, "do", [op("bleed", 2)])],
     "После розыгрыша: кровотечение 2."),
    ("gm_s_quake", 3, "Сотрясение", "area", [(when("momentum", 2), "plus", 4)],
     "При Разгоне 2+: +4 урона."),
    ("gm_s_ruin", 4, "Разрушение", "attack", [(when("fracture"), "do", [op("push", 1), op("block", 4)])],
     "По надломленной цели толкни ещё на 1 и получи 4 защиты."),
]
SEAL_SPECS += [
    ("gm_s_standard", 2, "Штандарт", "move", [(None, "flag", "standard")], "Заверши шаг рядом со знаменем, чтобы активировать его."),
    ("gm_s_vow", 3, "Клятва", "guard", [(when("formation", 3), "do", [op("fort"), op("draw", 1)])], "Серия 3 · сохрани половину защиты и возьми карту."),
    ("gm_s_gorge", 2, "Кровная месть", "attack", [(None, "flag", "revenge")], "Перенеси 2 своего Кровотечения на цель удара."),
    ("gm_s_clamp", 2, "Тиски", "push", [(None, "flag", "clamp")], "Толчок по врагу с Надломом на 2 клетки дальше."),
    ("gm_s_wedge", 3, "Остриё клина", "attack", [(when("run", 3), "do", [op("draw", 1), op("push", 1)])], "После 3 шагов толкни ещё на 1 и возьми карту."),
    ("gm_s_circle", 4, "Последний редут", "guard", [(None, "flag", "challenge")], "Получи контратаку и спровоцируй одного соседнего врага."),
]
SEALS = {k: (r, name, text) for k, r, name, _host, _effects, text in SEAL_SPECS}
DECOR = {k: effects for k, _r, _name, _host, effects, _text in SEAL_SPECS}
HOST = {k: host for k, _r, _name, host, _effects, _text in SEAL_SPECS}
SEAL_SCHOOL = {spec[0]: ("Натиск", "Стойка", "Надлом")[i // 12]
               for i, spec in enumerate(SEAL_SPECS[:36])}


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


def fits(c, key):
    if key not in HOST:
        return False
    base = _source(c)
    if base.get("grove_hero") != "merc":
        return False
    main = base["main"]
    ops = [o["op"] for o in _ops(main)]
    kind = HOST[key]
    if main.get("power") and key in ("gm_s_first_step", "gm_s_steadfast", "gm_s_keep"):
        return True
    if kind == "move":
        return main.get("target") in ("cell_step", "cell_dash") or "retreat" in ops
    if kind == "guard":
        return "block" in ops or "block_double" in ops
    if kind == "push":
        return "push" in ops or "pull" in ops
    if kind == "area":
        return main.get("target") == "area" or "aoe_adjacent" in ops or "aoe_radius" in ops
    if kind == "attack":
        if key == "gm_s_gorge" and main["target"] != "enemy":
            return False
        return "damage" in ops or "body_slam" in ops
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
    if main.get("power"):
        main["show_power_conditions"] = True
    for key in keys:
        for cond, kind, value in DECOR[key]:
            if kind == "flag":
                main[value] = True
            elif kind == "plus":
                if key in ("gm_s_bash", "gm_s_ram") and (
                        main["target"] == "area" or any(o["op"].startswith("aoe_") for o in main["do"])):
                    value = 2
                _add_plus(main, cond, value)
            elif kind == "mult":
                main.setdefault("if", []).append({"when": dict(cond or {"k": "always"}), "mult": value})
            elif kind == "do":
                if cond:
                    main.setdefault("if", []).append({"when": dict(cond), "do": [dict(v) for v in value]})
                    if key == "gm_s_crush":
                        main["if"][-1]["ill"] = ["steel_seal_2", 0.5, 0.5, 1.0]
                else:
                    main["do"] = [*main.get("do", ()), *[dict(v) for v in value]]
            elif kind == "pierce":
                for o in _ops(main):
                    if o["op"] == "damage":
                        o["ignore_shield"] = True
            elif kind == "reach":
                for field in ("step", "dash", "reach"):
                    if field in main:
                        main[field] += value
            elif kind == "tag":
                d["tags"] = list(dict.fromkeys((*d.get("tags", ()), value)))
            elif kind == "rule":
                d["rules"] = list(dict.fromkeys((*d.get("rules", ()), value)))
    c.base, c._d = d, None


# ---------------------------------------------------------------- школы
GROUPS = (
    ("Натиск", "Разбег и разгон: пройди клетки, толкни врага в стену и потрать Разгон ударом.",
     "charge press shoulder ram stamp skid breath warmup sprint backhand overrun inertia windup unstoppable finisher",
     "press", "ram"),
    ("Стойка", "Прими удар, накопи защиту и щит. Контратака, шипы и удар телом наказывают тех, кто подошёл вплотную.",
     "bash slam shield_crush brace guard_up thorns fort counter_stance wall rampart bulwark hold_line iron_skin second_wind indomitable",
     "brace", "brace"),
    ("Надлом", "Надломи цель, столкни её со стеной или в другую цель и расколи накопленный Надлом.",
     "break frac_cut shove hook quake collide crumble brittle shatter blood_trail corner hammerfall blood_rush execute ruin",
     "break", "crack"),
)


def campaign():
    base = (BASIC["attack"], BASIC["attack"], BASIC["movement"], BASIC["movement"], BASIC["defense"])
    lessons, marks, anchors = [], [], []
    for land, group in zip(SCHOOLS, GROUPS):
        theme, text, ids, host, mark = group
        extra = {"Натиск": "march pursue hatchet", "Стойка": "bastion anvil metal crystal aegis ruby bind",
                 "Надлом": "fault harvest nick chain saw"}
        cards = tuple("gm_" + k for k in (ids + " " + extra[theme]).split())
        seals = tuple(k for k, school in SEAL_SCHOOL.items() if school == theme)
        support = tuple("gm_" + k for k in (
            "press", "sprint", "breath", "brace", "fort", "shield_crush", "brittle",
            "blood_trail", "shove",
            "veil_guard", "veil_jab", "blood_first", "push_wave", "veil_step", "silver_edge",
            "veil_hold", "veil_cleanse", "blood_guard", "blood_price", "fracture_ward", "duelist",
            "silver_surge", "veil_bulwark", "veil_blessing", "crimson_rite", "quake_ward",
            "push_guard", "veil_ram", "veil_hammer", "red_tide", "avalanche", "iron_oath",
            "silver_verdict") if "gm_" + k not in cards)
        options = {
            "Натиск": "lance exchange return dance stride drill_acc_tread drill_acc_unstoppable drill_inertia",
            "Стойка": "duel_law breakguard drill_duel drill_hit_back drill_rampart drill_riposte "
                      "drill_3 drill_temper drill_unbreak standard vanguard drill_rally",
            "Надлом": "barricade magnet drill_up_press drill_fr_ruin drill_flurry drill_butcher "
                      "drill_limit drill_last_word drill_leech drill_frenzy fervour",
        }[theme]
        support += tuple("gm_" + k for k in ("bridge reprise deploy reserve veteran retrain " + options).split())
        lessons.append(replace(
            land, theme=theme, lesson=text, starter=base + cards[:5],
            opening=(*cards[:3], BASIC["movement"], BASIC["defense"]),
            cards=cards, support=support, neutral=(), seals=seals))
        marks.append(("gm_" + host, "gm_s_" + mark))
        anchors.append(cards[0])
    free = replace(
        FREE, starter=base + tuple(FREE.starter[5:]),
        opening=(BASIC["movement"], BASIC["attack"], "n_czn_precision", "n_czn_rally", BASIC["defense"]))
    return (*lessons, free), tuple(marks), tuple(anchors)
