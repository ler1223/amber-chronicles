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

from deck import model as M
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


def iff(cond, *, plus=None, mult=None, do=None, repeat=None, hits=None):
    d = {"when": cond}
    if plus is not None:
        d["plus"] = plus
    if mult is not None:
        d["mult"] = mult
    if do:
        d["do"] = do
    if repeat:
        d["repeat"] = repeat
    if hits is not None:
        d["hits"] = hits
    return d


CARDS = {}
# Карты, убранные из активного пула Наёмника (26.12.2026), но не удалённые:
# определения и иллюстрации остаются в коде, чтобы их можно было вернуть или переработать.
RETIRED = frozenset((
    # Вуаль/Кровь: дубли и плоские склейки
    "gm_veil_guard", "gm_veil_cleanse", "gm_veil_bulwark", "gm_veil_ram", "gm_veil_hammer",
    "gm_blood_guard", "gm_blood_price", "gm_quake_ward", "gm_push_guard", "gm_fracture_ward",
    "gm_chain",
    # Клоны Надлома/Крови/Натиска и склейки
    "gm_avalanche", "gm_bind", "gm_blood_trail", "gm_blood_rush", "gm_overrun",
    "gm_sprint", "gm_thorns",
    # Арсенал: числовые/дублирующие атаки и шаблонные приказы/реакции
    "gm_drill_1", "gm_drill_2", "gm_drill_fr_hammerer", "gm_drill_halt", "gm_drill_hit_back",
    "gm_drill_inertia", "gm_drill_open", "gm_drill_pin", "gm_drill_rising", "gm_drill_runner",
    "gm_drill_trophy", "gm_drill_acc_heavy_step", "gm_drill_29", "gm_drill_fr_corner",
    "gm_drill_rally", "gm_drill_9", "gm_drill_limit",
    # Дополнительный список спорных
    "gm_iron_oath", "gm_silver_verdict", "gm_indomitable", "gm_drill_riposte",
))


def pool_ids():
    """Активный пул карт героя: всё из CARDS, кроме архивных RETIRED."""
    return tuple(cid for cid in CARDS if cid not in RETIRED)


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

# ---------------------------------------------------------------- токены
TOKENS = {}


def add_token(key, name, tags, text, art, **fields):
    cid = "gm_tok_" + key
    d = card(name, 0, tags, "self", [note(text)], rarity=0, category="token",
             rules=("retain", "unactivatable"), **fields)
    d.update(token=True, grove_hero="merc", ill=[art, 0.5, 0.5, 1.0])
    TOKENS[cid] = d
    return d


add_token("shield", "Жетон щита", "Токен|Защита",
          "Тратится сам, когда ты получаешь защиту: +1 Контратака.", "card_m_shieldwall")
add_token("hit", "Жетон удара", "Токен|Удар",
          "Тратится сам, когда карта-атака наносит урон: +2 к этому удару (один жетон за розыгрыш).",
          "card_m_blood_rush")
add_token("step", "Жетон шага", "Токен|Шаг",
          "Тратится сам, когда ты делаешь шаг: +1 Разгон.", "card_m_acc_boost")
add_token("egg", "Золотое яйцо", "Квест|Токен",
          "Заряды: 0/3. +1 заряд, когда впервые за ход получаешь защиту, наносишь урон и делаешь шаг. "
          "При 3 зарядах вылупляется: всем врагам 6 урона и Надлом 2, ты получаешь 1 энергию и берёшь 2 карты.",
          "leech_egg")

# ---------------------------------------------------------------- Натиск
add("charge", "Разбег", 1, 1, "rush", "Натиск|Шаг",
    "cell_step", [op("block", 2)], step=3,
    conds=[iff(when("run", 3), do=[op("momentum", 1), op("energy", 1)])])
add("press", "Натиск", 1, 1, "power_strike", "Натиск|Толчок|Удар",
    "reach", [op("damage", 3)], reach=3,
    conds=[iff(when("formation", 1), do=[op("fracture", 2)]),
           iff(when("formation", 2), do=[dict(op("damage", 2), text="Ещё один удар на 2 урона")]),
           iff(when("formation", 3), plus=4, do=[op("push", 2)])])
add("shoulder", "Удар плечом", 1, 1, "shield_bash", "Натиск|Толчок|Удар",
    "enemy", [op("damage", 2), op("push", 1, on_collide=[op("stun"), op("momentum", 2)]),
              note("Если цель столкнулась — оглушение и +2 Разгона.")], range=1, type="attack")
add("ram", "Таран", 2, 2, "ram_collapse", "Натиск|Толчок|Удар",
    "reach", [op("damage", 3), op("push", 2)], reach=4,
    conds=[iff(when("run", 3), plus=5), iff(when("formation", 3), plus=6, do=[op("push", 1)])])
add("stamp", "Топот", 1, 2, "quake_strike", "Натиск|Область",
    "self", [{"op": "aoe_adjacent", "do": [op("damage", 4), op("push", 1)]}], type="attack")
add("skid", "Резкая остановка", 1, 1, "shield_wall", "Натиск|Стойка|Защита",
    "self", [op("block", 3, mom_k=2), note("Ещё +2 защиты за каждый Разгон; Разгон тратится.")])
add("breath", "Второе дыхание", 1, 1, "shield_wall", "Натиск|Защита",
    "self", [op("block", 3), note("Верни в руку как «Второй ветер» (раз за ход).")],
    conds=[iff(when("mom_spent"), do=[op("block", 3), op("draw", 1)])])
CARDS["gm_breath"]["flip"] = {
    "name": "Второй ветер", "type": "attack", "tags": ["Натиск", "Толчок", "Удар"],
    "main": {"target": "enemy", "range": 1, "vfx": "power_strike", "do": [
        op("damage", 2, hits=2), op("push", 1)]}}
add("warmup", "Разминка", 1, 2, "haste", "Натиск|Шаг",
    "self", [op("momentum", 1), op("draw", 1),
             note("Раз за ход: верни «Завестись» из сброса в руку.")])
add("windup", "Завестись", 1, 2, "e_war_cry", "Натиск|Стойка",
    "self", [op("momentum", 1), op("block", 3),
             note("Раз за ход: верни «Разминку» из сброса в руку.")])
add("sprint", "Спринт", 1, 2, "rush", "Натиск|Шаг|Токен",
    "cell_step", [op("add_card", 1, card="gm_tok_step", text="Создай «Жетон шага».")], step=2)
add("backhand", "Обратный удар", 1, 2, "power_strike", "Натиск|Толчок|Удар",
    "enemy", [op("damage", 4), note("Перебрось за спину. Если клетка недоступна, нанеси 2 Надлома.")], range=1)
add("overrun", "Снести", 2, 2, "ram_collapse", "Натиск|Толчок|Удар",
    "reach", [op("damage", 3), op("push", 2, on_collide=[op("stun"), op("block", 5)]),
              note("Если цель столкнулась — оглушение и 5 защиты.")], reach=3)
add("inertia", "Инерция", 2, 3, "power_strike", "Натиск|Удар",
    "enemy", [op("damage", 6), op("push", 1), note("При Разгоне 3+ можно занять место цели без Разгона.")], range=1)
add("unstoppable", "Неудержимый", 2, 4, "e_war_cry", "Натиск|Сила",
    "self", [op("momentum", 2)], type="power",
    power={"discipline": "В начале хода получай 1 Разгон; Разгон сохраняется между ходами."})
add("finisher", "Сокрушительный наскок", 2, 4, "ram_collapse",
    "Натиск|Толчок|Удар", "reach",
    [note("Потрать до 4 Разгона: +2 урона и +1 толчок за каждый. Потратил 3+ — оглушение.")],
    reach=5, type="attack")

# ---------------------------------------------------------------- Стойка
add("guard_up", "Крепкая стойка", 1, 1, "shield_wall", "Стойка|Защита|Токен",
    "self", [op("block", 4), op("add_card", 1, card="gm_tok_shield", text="Создай «Жетон щита».")])
add("bash", "Удар щитом", 1, 1, "shield_bash", "Стойка|Удар|Толчок",
    "enemy", [op("damage", 2), op("push", 1)], range=1,
    conds=[iff(when("shielded", 8), do=[op("push", 1)])])
add("slam", "Таран щитом", 1, 2, "shield_bash", "Стойка|Удар|Толчок",
    "enemy", [op("body_slam", 3, shield_cap=16)], range=1, type="attack",
    conds=[iff(when("shielded", 10), do=[op("push", 1)])])
add("brace", "Принять удар", 1, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 5), note("До конца хода первый ближний удар по тебе даёт контратаку 1.")])
add("thorns", "Шипастый доспех", 1, 2, "e_war_cry", "Стойка|Шипы|Защита|Надлом",
    "self", [op("block", 3), op("thorns", 3),
             {"op": "aoe_adjacent", "do": [op("fracture", 1)]}])
add("fort", "Держать строй", 2, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 10), op("fort")])
add("counter_stance", "Ответная стойка", 2, 3, "shield_wall", "Стойка|Защита",
    "self", [op("block", 8)], type="power",
    power={"discipline": "Первый полностью закрытый щитом ближний удар за ход отталкивает нападающего на 2 и даёт 1 Контратаку."})
add("wall", "Стена щитов", 2, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 8), note("Если у тебя 10+ защиты — потрать 5 защиты и толкни всех соседних врагов на 2.")])
add("rampart", "Оплот", 2, 3, "mountain_hold", "Стойка|Защита",
    "self", [op("block", 10)], type="power",
    power={"discipline": "Если не двигался с розыгрыша или начала хода, сохрани половину защиты и получи 1 Контратаку."})
add("bulwark", "Стойкий дух", 1, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4), dict(op("cleanse"), reward=[op("momentum", 2)]),
             note("Если снял слабость или уязвимость — получи 2 Разгона.")])
add("shield_crush", "Дробить щитом", 2, 3, "shield_bash", "Стойка|Удар|Толчок",
    "enemy", [op("damage", 4, per={"what": "shield", "k": 1, "div": 2}), op("push", 1)], range=1,
    conds=[iff(when("shielded", 10), plus=3)])
add("hold_line", "Удержать рубеж", 1, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4), note("До твоего хода останови первого подошедшего врага и ударь на 3 + половину защиты.")])
add("iron_skin", "Железная кожа", 2, 3, "mountain_hold", "Стойка|Шипы|Защита|Надлом",
    "self", [op("block", 6), op("thorns", 4),
             note("Когда враг получает урон от шипов, наложи на него 1 Надлом.")])
add("second_wind", "Собраться с силами", 1, 2, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4), op("heal", 2)],
    conds=[iff(when("not_walked"), do=[op("heal", 1), op("draw", 1)])])
add("indomitable", "Несгибаемый", 3, 4, "mountain_hold", "Стойка|Защита",
    "self", [op("block", 10), op("counter", 2), op("fort")],
    conds=[iff(when("hurt"), do=[{"op": "aoe_adjacent", "do": [op("damage", 4)]}, op("momentum", 1)])])
add("hidden_riposte", "Затаённый отпор", 1, 3, "shield_wall", "Стойка|Шипы",
    "self", [note("Не разыгрывается вручную.")], type="skill",
    rules=("unactivatable", "retain"), art="card_riposte")
CARDS["gm_hidden_riposte"]["echo"] = {"on": "hit", "aim": "self",
                                      "do": [op("counter_plus", 2)], "vfx": "riposte"}
add("retribution", "Карающий ответ", 3, 5, "shield_wall", "Стойка|Шипы",
    "self", [], type="power",
    power={"discipline": "Когда контратакуешь, разыграй выбранную карту атаки из руки "
                         "по атакующему бесплатно."},
    art="steel_seal_2")

# ---------------------------------------------------------------- Надлом
add("break", "Надломить", 1, 1, "power_strike", "Надлом|Толчок|Удар",
    "enemy", [op("damage", 4), op("fracture", 1), op("push", 1)], range=1)
add("frac_cut", "Подрезать сухожилие", 1, 2, "blood_strike", "Надлом|Удар|Кровь",
    "enemy", [op("damage", 2), op("fracture", 1), op("bleed", 2)], range=1,
    conds=[iff(when("bleeding"), plus=4)])
add("shove", "Пихнуть в стену", 1, 1, "shield_bash", "Надлом|Толчок",
    "reach", [op("fracture", 1), op("push", 2),
              note("Раз за ход: верни «Загнать в угол» из сброса в руку.")], reach=2)
add("hook", "Крюк", 1, 2, "hook", "Надлом|Толчок|Удар",
    "enemy", [op("fracture", 1), op("pull", 2), op("damage", 4)], range=3,
    conds=[iff(when("fracture"), do=[op("block", 5), op("draw", 1)])])
add("quake", "Землетряс", 2, 3, "quake_strike", "Надлом|Область|Толчок",
    "area", [op("damage", 4), op("fracture", 1), op("push", 1)], range=3, radius=1)
add("collide", "Столкнуть", 2, 3, "ram_collapse", "Надлом|Толчок",
    "enemy", [op("collide_x2"), op("push", 3, on_collide=[op("draw", 1), op("momentum", 1)]),
              note("Если цель столкнулась — возьми 1 карту и получи 1 Разгон.")], range=2)
add("crumble", "Расколоть", 2, 3, "ram_collapse", "Надлом|Удар",
    "enemy", [op("damage", 6, per={"what": "fracture", "k": 4}), op("clear_fracture")], range=1,
    conds=[iff(when("fracture"), do=[op("energy", 1)])])
add("brittle", "Хрупкая броня", 1, 2, "e_war_cry", "Надлом|Клич",
    "enemy", [op("fracture", 2), op("weak", 1)], range=5)
add("shatter", "Обвал", 3, 3, "quake_strike", "Надлом|Область|Толчок",
    "area", [op("damage", 6), op("fracture", 1), op("push", 1),
             note("Соседи уже надломленных целей получают 1 Надлом без цепной реакции.")], range=4, radius=1)
add("blood_trail", "Кровавый след", 1, 2, "blood_strike", "Надлом|Кровь|Удар",
    "reach", [op("damage", 4), op("bleed", 2)], reach=3,
    conds=[iff(when("fracture"), do=[op("bleed", 2), op("draw", 1)])])
add("corner", "Загнать в угол", 1, 2, "shield_bash", "Надлом|Толчок|Удар",
    "enemy", [op("damage", 2),
              note("У стены — оглушение и Надлом 2; иначе толчок 2. "
                   "Раз за ход: верни «Пихнуть в стену» из сброса в руку.")], range=1, type="attack")
add("hammerfall", "Молот надлома", 2, 4, "power_strike", "Надлом|Удар",
    "enemy", [op("damage", 8), op("fracture", 2)], range=1, type="power",
    power={"discipline": "Первое столкновение надломленной цели за ход возвращает карту Натиска из сброса и даёт 1 энергию."})
add("blood_rush", "Кровавый рывок", 2, 3, "ram_collapse", "Надлом|Кровь|Шаг",
    "reach", [op("damage", 3), op("bleed", 2)], reach=4,
    conds=[iff(when("wounded"), plus=4), iff(when("run", 2), do=[op("bleed", 2), op("momentum", 1)])])
add("execute", "Казнь надломом", 2, 3, "power_strike", "Надлом|Удар",
    "enemy", [op("damage", 6), op("fracture", 1)], range=1,
    conds=[iff(when("wounded"), mult=2), iff(when("fracture"), plus=4)])
add("ruin", "Сокрушение", 2, 5, "ram_collapse", "Надлом|Удар",
    "enemy", [op("damage", 6, per={"what": "fracture", "k": 4}), op("clear_fracture"),
              note("Затем наложи Надлом 2 всем врагам рядом с целью.")], range=1,
    conds=[iff(when("fracture"), do=[op("block", 8)])])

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
    "self", [op("block", 8)], type="power",
    power={"discipline": "Первый враг за ход, ударивший в твою защиту в ближнем бою, получает 2 Надлома и 3 урона."})
add("fault", "Линия разлома", 2, 3, "quake_strike", "Надлом|Толчок",
    "self", [op("draw", 1)], type="power",
    power={"discipline": "Первое столкновение за ход наносит ещё 4 урона врагам рядом с местом удара."})
add("harvest", "Военные трофеи", 1, 4, "e_war_cry", "Надлом|Натиск",
    "self", [op("momentum", 1), op("draw", 1)], type="power",
    power={"discipline": "Раз за ход при гибели врага верни Удар из сброса и получи 1 энергию; если враг был с Надломом — ещё +1 Разгон."})

add("metal", "Металлизация", 2, 3, "shield_wall", "Стойка|Защита",
    "self", [op("block", 4)], type="power",
    conds=[iff(when("formation", 2), do=[op("draw", 1)])],
    power={"discipline": "В окружении нанеси соседям половину первой защиты от каждой карты. Округление вверх, до 6 урона."})
add("crystal", "Кристаллизация", 2, 4, "mountain_hold", "Стойка|Защита",
    "self", [op("block", 3)], type="power",
    conds=[iff(when("formation", 3), do=[op("block", 4), op("charge", 1)])],
    power={"discipline": "В конце хода +4 защиты. Переноси до 16 оставшейся защиты на следующий ход."})

add("hatchet", "Возвратный топор", 0, 4, "hook", "Трофей|Надлом|Кровь",
    "enemy", [op("damage", 4), note("Когда ты убиваешь врага, эта карта возвращается в руку.")], range=4,
    conds=[iff(when("fracture"), do=[op("bleed", 4)])])
add("nick", "Открыть рану", 1, 1, "blood_strike", "Кровь|Удар|Вдохновение",
    "enemy", [op("damage", 2), op("bleed", 4)], range=1,
    conds=[iff(when("inspiration"), do=[op("fracture", 2),
                                          op("add_card", 1, card="gm_tok_hit", text="Создай «Жетон удара».")])])
add("chain", "Рваная цепь", 1, 2, "hook", "Надлом|Кровь",
    "enemy", [op("pull", 2), op("fracture", 1)], range=4,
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
    "enemy", [op("damage", 2), op("bleed", 2), op("block", 2, per={"what": "bleed", "k": 1})], range=1)
for _id in ("hatchet", "nick", "chain", "aegis", "saw", "ruby", "bind"):
    CARDS["gm_" + _id]["ill"][0] = "blood_" + _id

# ---------------------------------------------------------------- Серебряная вуаль и связки школ
# Вуаль копится (до 3) за защиту от карт; каждый стак усиливает атаки от защиты на 20%.
add("veil_guard", "Серебряный щит", 1, 1, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 4)],
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 2), op("block", 4), op("counter", 1)])],
    art="card_m_shieldwall")
add("veil_jab", "Серебряный тычок", 1, 1, "shield_bash", "Стойка|Удар|Вуаль",
    "enemy", [op("damage", 2, per={"what": "silver", "k": 2})], range=1, type="attack",
    art="card_m_stance_ready")
add("blood_first", "Первая кровь", 1, 1, "blood_strike", "Кровь|Удар",
    "enemy", [op("damage", 3)], range=1, type="attack",
    conds=[iff(when("full_hp"), do=[op("bleed", 4)]),
           iff(when("bleeding"), do=[op("bleed", 2), op("momentum", 1)])], art="card_m_blood_trail")
add("push_wave", "Встречный толчок", 1, 1, "shield_bash", "Натиск|Толчок|Удар|Шаг|Вуаль",
    "reach", [op("damage", 2), op("push", 1, on_collide=[op("block", 3)]),
              note("Если цель столкнулась — получи 3 защиты и 1 Вуаль.")],
    reach=1, type="attack", art="card_m_bulldoze")

add("veil_step", "Скользящий шаг", 1, 2, "haste", "Натиск|Стойка|Шаг|Вуаль",
    "cell_step", [op("momentum", 1),
                  note("Если начинал шаг вплотную к врагу — получи 1 Вуаль.")],
    step=2, art="card_m_acc_boost")
add("silver_edge", "Серебряный выпад", 1, 2, "shield_bash", "Стойка|Удар|Толчок|Вуаль",
    "enemy", [op("damage", 4)], range=1, type="attack",
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 1), op("push", 1), op("fracture", 1)])],
    art="card_m_shieldbreak")
add("veil_hold", "Серебряный рубеж", 1, 2, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 4)],
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 1),
                                               {"op": "aoe_adjacent", "do": [op("push", 1)]}])],
    art="card_m_brace")
add("veil_cleanse", "Серебряный оберег", 1, 2, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 4), dict(op("cleanse"), reward=[op("silver", 1), op("draw", 1)]),
             note("Если снял слабость или уязвимость — получи 1 Вуаль и добери 1 карту.")],
    art="card_m_counter")
add("blood_guard", "Кровавый щит", 1, 2, "blood_strike", "Кровь|Стойка|Защита|Вуаль",
    "enemy", [op("bleed", 2), op("block", 4)],
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 1), op("bleed", 2), op("counter", 1)])],
    range=1, art="card_m_blood_exchange")
add("blood_price", "Цена крови", 1, 2, "e_war_cry", "Кровь|Натиск|Вуаль",
    "self", [op("momentum", 1), op("block", 3)],
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 1), op("momentum", 1), op("block", 3),
                                               {"op": "aoe_adjacent", "do": [op("bleed", 1)]}])],
    art="card_m_bloodpact")
add("fracture_ward", "Надломленный бастион", 1, 2, "shield_bash", "Надлом|Стойка|Удар|Вуаль",
    "enemy", [op("damage", 3), op("fracture", 2)], range=1, type="attack",
    conds=[iff(when("fracture"), do=[op("block", 4), op("counter", 1)])], art="card_m_fr_break")
add("duelist", "Поединок", 1, 2, "power_strike", "Стойка|Удар|Толчок|Кровь",
    "enemy", [op("damage", 4),
              note("Один на один: ещё 4 урона и контратака 1; иначе толчок 2 и добор 1.")],
    range=1, type="attack", art="card_m_duelist")

add("silver_surge", "Серебряный разряд", 2, 3, "quake_strike", "Стойка|Область|Вуаль",
    "self", [{"op": "aoe_adjacent", "do": [op("damage", 4, per={"what": "silver", "k": 4})]},
             {"op": "clear_silver"}], type="attack", art="card_m_ring")
add("veil_bulwark", "Зеркальная стойка", 2, 3, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 6), op("counter", 1)],
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 1), op("block", 4), op("fort")])],
    art="card_m_stance_guard")
add("veil_blessing", "Благословение вуали", 1, 3, "shield_wall", "Стойка|Защита|Вуаль",
    "self", [op("block", 0, per={"what": "silver", "k": 3}), {"op": "clear_silver"}, op("draw", 1)],
    art="card_m_stance_knight")
add("quake_ward", "Земляной оберег", 2, 3, "quake_strike", "Надлом|Стойка|Защита|Область|Вуаль",
    "self", [op("block", 5), {"op": "aoe_adjacent", "do": [op("fracture", 1)]}],
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 1),
                                               {"op": "aoe_adjacent", "do": [op("fracture", 1)]},
                                               op("draw", 1)])], art="card_m_quake")
add("push_guard", "Таранный щит", 2, 3, "shield_bash", "Натиск|Стойка|Толчок|Вуаль",
    "enemy", [op("push", 2, on_collide=[op("silver", 1), op("momentum", 1)]), op("block", 5),
              note("Если цель столкнулась — получи 1 Вуаль и 1 Разгон.")],
    range=2, art="card_m_wallbash")
add("veil_ram", "Таран вуали", 2, 3, "ram_collapse", "Натиск|Стойка|Толчок|Удар|Вуаль",
    "reach", [op("damage", 4), op("push", 2)], reach=3, type="attack",
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 1), op("push", 1), op("fracture", 1)])],
    art="card_m_acc_charge")

add("veil_hammer", "Молот вуали", 2, 4, "power_strike", "Стойка|Удар|Толчок|Вуаль",
    "enemy", [op("body_slam", 5, shield_cap=30)], range=1, type="attack",
    conds=[iff(when("silver_before", 1), do=[op("spend_silver", 1), op("push", 2), op("fracture", 2)])],
    art="card_m_acc_hammerblade")
add("red_tide", "Красный прилив", 2, 4, "blood_strike", "Кровь|Надлом|Область|Удар",
    "area", [op("damage", 3, per={"what": "bleed", "k": 2})], range=4, radius=1, type="attack",
    art="card_m_rend")
add("avalanche", "Лавина", 3, 4, "quake_strike", "Надлом|Толчок|Область|Удар",
    "area", [op("damage", 4), op("push", 2, on_collide=[op("fracture", 2)]),
             note("Столкнувшиеся враги получают Надлом 2.")], range=4, radius=1, type="attack",
    art="card_m_acc_bonebreaker")
add("iron_oath", "Железная клятва", 2, 4, "mountain_hold", "Стойка|Защита|Вуаль",
    "self", [op("block", 8), op("block", 0, per={"what": "silver", "k": 3}),
             op("counter", 0, per={"what": "silver", "k": 1}), {"op": "clear_silver"}],
    conds=[iff(when("silver_before", 3), do=[{"op": "aoe_adjacent", "do": [op("stun")]}])],
    art="card_m_czn_shelter_kick")
add("silver_verdict", "Серебряный приговор", 3, 5, "quake_strike", "Стойка|Область|Вуаль|Удар",
    "enemy", [op("damage", 3, per={"what": "silver", "k": 6}), {"op": "clear_silver"},
              note("Врагам рядом с целью — половина этого урона. Если цель погибла — верни 1 Вуаль.")],
    range=4, type="attack", art="card_m_blade_storm")

# ---------------------------------------------------------------- Квесты и перевёртыши
add("gold_clutch", "Золотая кладка", 1, 4, "shield_wall", "Стойка|Квест|Токен",
    "self", [op("block", 3), op("add_card", 1, card="gm_tok_egg", text="Создай «Золотое яйцо».")],
    type="skill", art="leech_egg")
CARDS["gm_gold_clutch"]["ill"] = ["leech_egg", 0.5, 0.42, 1.0]
add("turn_shield", "Разворот щита", 1, 3, "shield_wall", "Стойка|Натиск|Защита",
    "self", [op("block", 5),
             note("Верни в руку как «Разворот щита · Удар» (раз за ход).")],
    type="skill", art="card_m_counter")
CARDS["gm_turn_shield"]["ill"] = ["card_m_counter", 0.5, 0.57, 1.0]
CARDS["gm_turn_shield"]["flip"] = {
    "name": "Разворот щита · Удар", "type": "attack", "tags": ["Натиск", "Толчок", "Удар"],
    "main": {"target": "enemy", "range": 1, "vfx": "power_strike", "do": [
        op("damage", 6), op("push", 1)]}}

# ---------------------------------------------------------------- Якорь (по мотивам Haru)
add("anchor_shot", "Якорь", 2, 4, "power_strike", "Натиск|Удар",
    "enemy", [op("damage", 7), note("После розыгрыша +2 урона до конца боя (до +20).")], range=1, type="attack")
CARDS["gm_anchor_shot"]["temper"] = {"n": 2, "cap": 20}
add("anchor_tow", "Зацеп якоря", 1, 2, "hook", "Надлом|Толчок|Комбо|Заряд",
    "enemy", [op("pull", 2), op("fracture", 1),
              note("Если цель встала вплотную — «Якорь» получает +2 урона до конца боя, а ты получаешь 1 Заряд.")],
    range=5, los=True)
add("anchor_call", "Указатель якоря", 1, 2, "haste", "Натиск|Комбо",
    "self", [op("fetch_card", card="gm_anchor_shot", name="Якорь"), op("draw", 1)])
add("anchor_lift", "Поднять якорь", 1, 2, "e_war_cry", "Натиск|Комбо",
    "self", [op("temper_named", card="gm_anchor_shot", n=2, cap=20, name="Якорь"), op("block", 3), op("draw", 1)],
    rules=("retain",))

# ---------------------------------------------------------------- Волна CZN: Аника, Хару, Кхалипе, Магна, Марибель, Оуэн
add("warming_up", "Разминка перед рывком", 1, 4, "e_war_cry", "Натиск|Наведение|Сохранение|Заряд", "self",
    [dict(op("discount", 1), text="Следующая карта в этот ход стоит на 1 меньше."), op("charge", 1)],
    type="skill", rules=("retain", "lead"),
    conds=[iff(when("had_lead"), do=[op("charge", 1), op("draw", 1)])], art="steel_warmup")
add("warming_up_iv", "Разминка перед рывком · IV", 2, 4, "e_war_cry", "Натиск|Наведение|Сохранение|Заряд", "self",
    [note("Выбери: 2 Заряда и 2 Разгона — или 1 Заряд, скидка 2 на следующую карту и добор 1. "
          "Со скидкой: выбранный вариант даёт ещё 1 Заряд.")],
    type="skill", rules=("retain",), art="steel_warmup")
add("anchor_pointer_i", "Указатель якоря · I", 1, 3, "haste", "Натиск|Комбо", "self",
    [op("fetch_card", card="gm_anchor_shot", name="Якорь"),
     op("temper_named", card="gm_anchor_shot", n=2, cap=20, name="Якорь"), op("block", 3)],
    art="steel_anchor_call")
add("charge_energy", "Заряд энергии", 1, 4, "e_war_cry", "Натиск|Удар|Сохранение|Заряд", "self",
    [op("charge", 2), op("spend_charge", 1), op("block", 4), op("draw", 1)],
    type="skill", rules=("retain",), art="steel_warmup")
add("charge_energy_v", "Заряд энергии · V", 1, 4, "e_war_cry", "Натиск|Удар|Заряд", "self", [],
    type="power", art="steel_warmup",
    power={"on": "turn", "do": [op("charge", 1)],
           "also": [{"on": "charge_spent", "once": True, "aim": "self",
                     "do": [op("energy", 1), {"op": "aoe_adjacent", "do": [op("damage", 4)]}]}]})
add("power_charge", "Силовой заряд", 2, 3, "ram_collapse", "Натиск|Область|Толчок|Удар|Заряд",
    "cell_any", [note("Поставь «Тренировочный столб» на клетку. Врагам вплотную к нему: 4 урона и толчок 1 "
                     "от столба; столкнувшиеся дают 1 Заряд.")],
    range=3, type="attack", art="steel_ram")
add("vulture_ejection", "Изгнание стервятника", 3, 4, "shield_wall",
    "Стойка|Область|Защита|Вуаль", "self",
    [op("block", 10), {"op": "all_foes", "do": [op("body_slam", 0, shield_cap=30)]}],
    type="attack", rules=("retain",), art="card_m_czn_overpower")
add("overpower_ii", "Пересилить · II", 2, 3, "shield_wall", "Стойка|Защита|Вуаль|Клич", "self",
    [note("Выбери: 10 защиты и слабость 2 врагам вплотную — или слабость 2 и уязвимость 1 всем врагам.")],
    type="skill", art="card_m_czn_overpower")
add("ice_fragment_v", "Осколок льда · V", 1, 4, "shield_wall", "Стойка|Наведение|Вуаль", "self",
    [op("counter", 2), op("counter_fracture", 1)],
    type="skill", rules=("lead",),
    conds=[iff(when("had_lead"), do=[op("counter", 1)])], art="card_m_czn_frost_charge")
add("frost_charge_iii", "Морозный заряд · III", 1, 4, "e_avalanche", "Стойка|Защита|Вуаль", "self",
    [op("block", 6), op("counter", 2)], type="power", art="card_m_czn_frost_charge",
    power={"mod": "counter_vulnerable", "n": 1,
           "also": [{"on": "turn", "do": [op("block", 4)]}]})
add("frost_charge_v", "Морозный заряд · V", 1, 4, "e_war_cry", "Стойка|Защита|Вуаль|Область", "self",
    [op("counter", 2), op("counter_aoe", 2)],
    type="skill", art="card_m_czn_frost_charge")
add("wolves_dome_v", "Волчий купол · V", 2, 4, "shield_wall", "Стойка|Наведение|Защита|Вуаль", "self",
    [], type="power", rules=("lead",), art="card_m_czn_wolves_dome",
    power={"on": "turn", "do": [op("counter", 2)],
           "also": [{"on": "counter_spent", "once": True, "aim": "self", "when": {"k": "adjacent"},
                     "do": [op("silver", 1)]}]})
add("wind_charge_iii", "Порыв ветра · III", 1, 3, "haste", "Натиск|Удар|Толчок|Заряд", "self",
    [note("Если враг столкнулся — получи 1 Заряд.")],
    type="power", art="steel_sprint",
    power={"on": "step", "once": True, "aim": "adjacent",
           "do": [op("push", 1, on_collide=[op("charge", 1)]), op("damage", 3)]})
add("wind_charge_v", "Порыв ветра · V", 1, 4, "haste", "Натиск|Толчок|Комбо|Заряд", "self",
    [note("Толкни всех врагов вплотную к тебе на 2. Каждый столкнувшийся даёт 1 Заряд и 1 Разгон. "
          "Если никто не столкнулся — получи 1 Заряд.")],
    type="skill", art="steel_sprint")

_CZN_MERC = (
    "warming_up warming_up_iv anchor_pointer_i charge_energy charge_energy_v power_charge "
    "vulture_ejection overpower_ii ice_fragment_v frost_charge_iii frost_charge_v wolves_dome_v "
    "wind_charge_iii wind_charge_v"
).split()
for _i, _key in enumerate(_CZN_MERC):
    CARDS["gm_" + _key]["ill"] = [CARDS["gm_" + _key]["ill"][0], 0.5, round(0.42 + 0.001 * _i, 3), 1.0]

# ---------------------------------------------------------------- Заряд, Мощь и карты на карты в руке
add("accumulator", "Накопитель", 2, 4, "focus", "Натиск|Заряд", "self",
    [op("charge", 1)], type="power",
    power={"on": "turn", "do": [op("charge", 1)],
           "also": [{"on": "charge_spent", "once": True, "aim": "self",
                     "do": [op("strength", 1)]}]},
    art="card_m_acc_charge")
CARDS["gm_accumulator"]["ill"] = ["card_m_acc_charge", 0.5, 0.45, 1.0]

add("discharger", "Разрядник", 2, 4, "power_strike", "Натиск|Удар|Заряд", "enemy",
    [op("damage", 4, charge_hits=True)], range=1, type="attack",
    conds=[iff(when("charge_before", 3), do=[op("strength", 1)])],
    art="card_m_blade_storm")
CARDS["gm_discharger"]["ill"] = ["card_m_blade_storm", 0.5, 0.45, 1.0]

add("focus_charge", "Сосредоточение", 1, 3, "focus", "Натиск|Стойка|Заряд", "self",
    [op("block", 4), op("spend_charge", 2, strength=1)], type="skill", no_ballista=True,
    art="card_m_ring")
CARDS["gm_focus_charge"]["ill"] = ["card_m_ring", 0.5, 0.45, 1.0]

add("mentor", "Наставление", 2, 3, "focus", "Стойка|Натиск", "hand_other",
    [op("temper_hand", 3, until="battle"), op("strength", 1)],
    type="skill", hand_filter="damage", art="card_m_czn_rally")
CARDS["gm_mentor"]["ill"] = ["card_m_czn_rally", 0.5, 0.44, 1.0]
CARDS["gm_mentor"]["alt"] = {"target": "self", "do": [op("block", 2)]}

add("sharpen", "Заточить сталь", 1, 2, "focus", "Натиск|Стойка", "hand_other",
    [op("mult_hand", 50, until="play"), op("block", 3)],
    type="skill", hand_filter="damage", art="card_m_temper")
CARDS["gm_sharpen"]["ill"] = ["card_m_temper", 0.5, 0.45, 1.0]
CARDS["gm_sharpen"]["alt"] = {"target": "self", "do": [op("block", 2)]}

add("double_swing", "Двойной замах", 2, 4, "focus", "Натиск|Удар|Комбо", "hand_other",
    [op("hits_hand", 1, until="play"), op("momentum", 1), op("block", 3)],
    type="skill", hand_filter="damage", art="card_m_acc_hammerblade")
CARDS["gm_double_swing"]["ill"] = ["card_m_acc_hammerblade", 0.5, 0.45, 1.0]
CARDS["gm_double_swing"]["alt"] = {"target": "self", "do": [op("block", 2)]}

add("inspire", "Воодушевление", 1, 3, "haste", "Натиск|Стойка", "hand_other",
    [op("discount_hand", 2), op("block", 3)],
    type="skill", hand_filter="cost", art="card_m_rally")
CARDS["gm_inspire"]["ill"] = ["card_m_rally", 0.5, 0.45, 1.0]
CARDS["gm_inspire"]["alt"] = {"target": "self", "do": [op("block", 2)]}

# Прокачивающиеся по триггерам карты: ранг I–III сбрасывается в начале/конце боя.
_CHARGE_BLADE_NOTE = "Раз за ход, когда тратишь Заряд, повысь ранг (до III)."
add("charge_blade", "Клинок заряда", 1, 3, "power_strike", "Натиск|Удар|Заряд", "enemy",
    [op("damage", 4), note(_CHARGE_BLADE_NOTE)],
    range=1, type="attack", art="card_m_acc_bonebreaker")
_cb = CARDS["gm_charge_blade"]
_cb["ill"] = ["card_m_acc_bonebreaker", 0.5, 0.45, 1.0]
_cb["rank_triggers"] = [{"on": "charge_spent", "once": "turn"}]
def _charge_blade_main(ops, ifs=None):
    main = {"target": "enemy", "range": 1, "vfx": "power_strike", "do": deepcopy(ops)}
    if ifs:
        main["if"] = deepcopy(ifs)
    return main
_cb["ranks"] = [
    {"main": _charge_blade_main([op("damage", 4), note(_CHARGE_BLADE_NOTE)])},
    {"main": _charge_blade_main([op("damage", 5), note(_CHARGE_BLADE_NOTE)],
                                [iff(when("charge", 2), hits=1)])},
    {"main": _charge_blade_main([op("damage", 6), note(_CHARGE_BLADE_NOTE)],
                                [iff(when("charge", 2), hits=1, do=[op("strength", 1)])])},
]

_WAR_CRY_NOTE = "Раз за ход, когда разыгрываешь карту на карту в руке, повысь ранг (до III)."
add("war_cry", "Строевой клич", 1, 3, "e_war_cry", "Натиск|Стойка", "hand_other",
    [op("temper_hand", 2, until="battle"), op("block", 2), note(_WAR_CRY_NOTE)],
    type="skill", hand_filter="damage", art="card_m_leader_cry")
_wc = CARDS["gm_war_cry"]
_wc["ill"] = ["card_m_leader_cry", 0.5, 0.45, 1.0]
_wc["alt"] = {"target": "self", "do": [op("block", 2)]}
_wc["rank_triggers"] = [{"on": "hand_buff", "once": "turn"}]
def _war_cry_main(ops):
    return {"target": "hand_other", "hand_filter": "damage", "vfx": "e_war_cry", "do": deepcopy(ops)}
_wc["ranks"] = [
    {"main": _war_cry_main([op("temper_hand", 2, until="battle"), op("block", 2), note(_WAR_CRY_NOTE)])},
    {"main": _war_cry_main([op("temper_hand", 3, until="battle"), op("block", 3), note(_WAR_CRY_NOTE)])},
    {"main": _war_cry_main([op("temper_hand", 3, until="battle"), op("hits_hand", 1, until="play"),
                            op("block", 3), note(_WAR_CRY_NOTE)])},
]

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
    ("gm_s_scatter", 2, "Разброс", "push", [(None, "flag", "seal_scatter")],
     "Если толчок сталкивает врага — 3 урона всем врагам рядом с местом столкновения."),
    ("gm_s_slipstream", 1, "Попутный поток", "move", [(None, "do", [op("draw", 1)])],
     "После розыгрыша: взять карту."),
    ("gm_s_charge_guard", 2, "Заряд с разбега", "move", [(when("run", 2), "do", [op("charge", 1)])],
     "С разбега 2: получи 1 Заряд."),
    ("gm_s_first_step", 2, "Первый шаг", "move", [(when("first"), "do", [op("momentum", 2)])],
     "Первой за ход: +2 Разгона."),
    ("gm_s_burst", 3, "Взрывной рывок", "move", [(when("momentum", 4), "do", [op("draw", 2)])],
     "При Разгоне 4+: возьми 2 карты."),
    ("gm_s_collision", 3, "Сокрушительный разбег", "attack", [(when("run", 4), "cond", {"hits": 1})],
     "С разбега 4: +1 удар."),
    ("gm_s_keep", 3, "Второй разбег", "attack", [(when("momentum", 3), "do", [op("momentum", 2)])],
     "При Разгоне 3+ верни 2 Разгона после удара."),
    ("gm_s_no_stop", 2, "Без остановки", "move", [(None, "flag", "seal_no_stop")],
     "После розыгрыша, если ты вплотную к врагу: толкни его на 1."),
    ("gm_s_wide", 2, "Широкий шаг", "move", [(None, "reach", 1)],
     "Дальность шага, рывка или подхода +1."),
    # Стойка
    ("gm_s_brace", 1, "Напрячь плечи", "guard", [(when("not_walked"), "do", [op("block", 3)])],
     "Без шага в этот ход: ещё 3 защиты."),
    ("gm_s_wall", 2, "Глухая защита", "guard", [(when("shielded", 10), "do", [op("block", 3)])],
     "При защите 10+: ещё 3 защиты."),
    ("gm_s_thorns_edges", 2, "Острые края", "guard", [(when("shielded", 8), "do", [op("thorns", 2)])],
     "При защите 8+: шипы 2."),
    ("gm_s_riposte", 1, "Ответ сдачи", "guard", [(None, "do", [op("counter", 1)])],
     "После розыгрыша: контратака 1."),
    ("gm_s_bulwark", 3, "Несокрушимость", "guard", [(None, "do", [op("fort")])],
     "После розыгрыша: оборона, половина защиты останется."),
    ("gm_s_counterplus", 3, "Крепкая рука", "guard",
     [(when("shielded", 12), "do", [op("counter", 2)])],
     "При защите 12+: контратака 2."),
    ("gm_s_bash", 2, "Щит в лицо", "attack", [(when("shielded", 8), "plus", 4)],
     "При защите 8+: +4 урона (по области +2 каждой цели)."),
    ("gm_s_crush", 3, "Звено строя", "attack", [(when("formation", 2), "do", [op("block", 6)])],
     "Второй картой серии получи 6 защиты."),
    ("gm_s_last_stand", 3, "Последний рубеж", "guard",
     [(when("hurt"), "do", [op("block", 6)])], "Когда у героя меньше половины HP: ещё 6 защиты."),
    ("gm_s_double", 4, "Двойной отпор", "guard",
     [(when("shielded", 15), "do", [op("counter", 2), op("block", 4), op("counter_aoe", 0)])],
     "При защите 15+: контратака 2 и 4 защиты; до конца хода контратаки бьют всех врагов вплотную."),
    ("gm_s_fortress", 3, "Крепость", "guard",
     [(when("surrounded"), "do", [op("counter", 1), op("draw", 1)])], "В окружении получи Контратаку и возьми карту."),
    ("gm_s_steadfast", 2, "Стойкость", "guard",
     [(when("not_walked"), "do", [op("thorns", 2)])], "Без шага в этот ход: шипы 2."),
    # Надлом
    ("gm_s_crack", 1, "Трещина", "attack", [(None, "do", [op("fracture", 1)])],
     "После розыгрыша: Надлом 1."),
    ("gm_s_collapse", 2, "Обрушение", "attack", [(when("fracture"), "plus", 4)],
     "По надломленной цели: +4 урона."),
    ("gm_s_splinter", 2, "Осколки", "attack", [(when("wall"), "plus", 3)],
     "У стены за целью: +3 урона."),
    ("gm_s_wall_crush", 3, "Вбить в стену", "push", [(when("wall"), "do", [op("fracture", 2)])],
     "У стены за целью наложи ещё 2 Надлома."),
    ("gm_s_blood", 2, "Кровопускание", "attack", [(when("bleeding"), "plus", 4)],
     "По кровоточащей цели: +4 урона."),
    ("gm_s_first_break", 2, "Трещины расходятся", "attack",
     [(when("fracture"), "do", [{"op": "aoe_target", "r": 1, "exclude_target": True, "do": [op("fracture", 1)]}])],
     "По надломленной цели: наложи Надлом 1 всем врагам вплотную к ней."),
    ("gm_s_execute", 3, "Добивание", "attack",
     [(when("wounded"), "plus", 5), (None, "flag", "seal_execute")],
     "По раненой цели: +5 урона; если цель погибла — верни 1 энергию."),
    ("gm_s_shove", 1, "Сильный толчок", "push", [(None, "do", [op("push", 1)])],
     "После розыгрыша: ещё толчок 1."),
    ("gm_s_crush_push", 3, "Дробить при толчке", "push", [(None, "flag", "seal_crush_push")],
     "При столкновении от толчка наложи Надлом 2 на цель и Надлом 1 на врага, в которого она врезалась."),
    ("gm_s_blood_seal", 3, "Кровавый приговор", "attack", [(when("bleeding"), "do", [op("bleed_pulse")])],
     "По кровоточащей цели: после розыгрыша активируй её Кровотечение (урон равен стакам, стаки уменьшаются вдвое)."),
    ("gm_s_quake", 3, "Сотрясение", "area", [(when("momentum", 2), "plus", 4)],
     "При Разгоне 2+: +4 урона."),
    ("gm_s_ruin", 4, "Разрушение", "attack", [(when("fracture"), "do", [op("ruin_burst", 4, cap=4), op("block", 4)])],
     "По надломленной цели: 4 урона всем врагам рядом с ней за каждый стак её Надлома (до 4) и получи 4 защиты; Надлом не тратится."),
]
SEAL_SPECS += [
    ("gm_s_standard", 2, "Штандарт", "move", [(None, "flag", "standard")], "Заверши шаг рядом со знаменем, чтобы активировать его."),
    ("gm_s_vow", 3, "Клятва", "guard", [(when("formation", 3), "do", [op("fort"), op("draw", 1)])], "Серия 3 · сохрани половину защиты и возьми карту."),
    ("gm_s_gorge", 2, "Кровная месть", "attack", [(None, "flag", "revenge")], "По кровоточащему врагу: наложи ещё 2 Кровотечения."),
    ("gm_s_clamp", 2, "Тиски", "push", [(None, "flag", "clamp")], "Толчок по врагу с Надломом на 2 клетки дальше."),
    ("gm_s_wedge", 3, "Остриё клина", "attack", [(when("run", 3), "do", [op("draw", 1), op("push", 1)])], "После 3 шагов толкни ещё на 1 и возьми карту."),
    ("gm_s_circle", 4, "Последний редут", "guard", [(None, "flag", "challenge")], "Получи контратаку и спровоцируй одного соседнего врага."),
    # Новые печати под механики переработки
    ("gm_s_token_double", 3, "Двойной жетон", "create", [(None, "flag", "seal_token_double")],
     "Создавая этой картой «Жетон», создай ещё один такой же."),
    ("gm_s_order_charge", 2, "Уставной заряд", "order",
     [(None, "order_post", [op("charge", 1), op("momentum", 1)])],
     "Выполнив Приказ, получи 1 Заряд и 1 Разгон."),
    ("gm_s_series_finish", 3, "Завершающий удар", "attack", [(when("formation", 3), "cond", {"hits": 1})],
     "Третьей картой Серии: +1 удар."),
    ("gm_s_flip_return", 2, "Двойное дно", "flip", [(None, "flag", "seal_flip_return")],
     "Когда эта карта возвращается в руку или переворачивается: получи 3 защиты и 1 Заряд."),
    ("gm_s_veil_shell", 2, "Серебряная печать", "guard",
     [(None, "cond", {"pay": {"silver": 1}, "do": [op("block", 4)]})],
     "Потрать 1 Вуаль: получи ещё 4 защиты."),
    ("gm_s_veil_hit", 3, "Серебряный залп", "attack",
     [(None, "cond", {"pay": {"silver": 1}, "hits": 1})],
     "Потрать 1 Вуаль: +1 удар."),
    ("gm_s_charge_edge", 2, "Разряд", "attack",
     [(None, "cond", {"pay": {"charge": 1}, "plus": 3})],
     "Потрать 1 Заряд: +3 урона (по области +2)."),
    ("gm_s_strength_fury", 3, "Ярость", "attack", [(when("strength", 2), "cond", {"hits": 1})],
     "При 2+ Мощи: +1 удар."),
    ("gm_s_charge_spark", 1, "Искра", "merc", [(when("no_charge"), "do", [op("charge", 1)])],
     "Если у тебя нет Заряда, после розыгрыша получи 1 Заряд."),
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


FLIP_CARDS = ("gm_warmup", "gm_windup", "gm_shove", "gm_corner", "gm_breath", "gm_turn_shield")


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
    if kind == "merc":
        return True
    if kind == "create":
        return any(cid in ("gm_tok_shield", "gm_tok_hit", "gm_tok_step") for cid in M.created_ids(base))
    if kind == "order":
        return bool(main.get("order"))
    if kind == "flip":
        return c.cid in FLIP_CARDS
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

    def apply(main):
        if main.get("power"):
            main["show_power_conditions"] = True
        for key in keys:
            for cond, kind, value in DECOR[key]:
                if kind == "flag":
                    main[value] = True
                elif kind == "plus":
                    area = main["target"] == "area" or any(o["op"].startswith("aoe_") for o in main["do"])
                    if key in ("gm_s_bash", "gm_s_ram") and area:
                        value = 2
                    _add_plus(main, cond, value)
                elif kind == "mult":
                    main.setdefault("if", []).append({"when": dict(cond or {"k": "always"}), "mult": value})
                elif kind == "cond":
                    entry = {"when": dict(cond or {"k": "always"})}
                    for field_name, field_value in value.items():
                        entry[field_name] = list(field_value) if isinstance(field_value, list) else field_value
                    area = main["target"] == "area" or any(o["op"].startswith("aoe_") for o in main["do"])
                    if key == "gm_s_charge_edge" and area and entry.get("plus"):
                        entry["plus"] = 2
                    main.setdefault("if", []).append(entry)
                elif kind == "order_post":
                    if isinstance(main.get("order"), dict):
                        order = dict(main["order"])
                        order["post"] = [*order.get("post", ()), *[dict(v) for v in value]]
                        main["order"] = order
                        text = SEALS.get(key, (0, "", ""))[2]
                        if text and not any(o.get("op") == "note" and o.get("text") == text for o in main.get("do", ())):
                            main["do"] = [*main.get("do", ()), note(text)]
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

    apply(d["main"])
    for level in d.get("ranks", ()):
        if isinstance(level, dict) and "main" in level:
            apply(level["main"])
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
        cards = tuple(cid for cid in ("gm_" + k for k in (ids + " " + extra[theme]).split())
                      if cid not in RETIRED)
        seals = tuple(k for k, school in SEAL_SCHOOL.items() if school == theme)
        support = tuple("gm_" + k for k in (
            "press", "sprint", "breath", "brace", "fort", "shield_crush", "brittle",
            "blood_trail", "shove", "hidden_riposte", "retribution",
            "veil_guard", "veil_jab", "blood_first", "push_wave", "veil_step", "silver_edge",
            "veil_hold", "veil_cleanse", "blood_guard", "blood_price", "fracture_ward", "duelist",
            "silver_surge", "veil_bulwark", "veil_blessing", "crimson_rite", "quake_ward",
            "push_guard", "veil_ram", "veil_hammer", "red_tide", "avalanche", "iron_oath",
            "silver_verdict", "anchor_shot", "anchor_tow", "anchor_call", "anchor_lift",
            "gold_clutch", "turn_shield")
            if "gm_" + k not in cards)
        options = {
            "Натиск": "lance exchange return dance stride drill_acc_tread drill_acc_unstoppable drill_inertia "
                      "accumulator discharger sharpen double_swing charge_blade",
            "Стойка": "duel_law breakguard drill_duel drill_hit_back drill_rampart drill_riposte "
                      "drill_3 drill_temper drill_unbreak standard vanguard drill_rally "
                      "focus_charge mentor inspire war_cry",
            "Надлом": "barricade magnet drill_up_press drill_fr_ruin drill_flurry drill_butcher "
                      "drill_limit drill_last_word drill_leech drill_frenzy fervour",
        }[theme]
        support += tuple("gm_" + k for k in ("bridge reprise deploy reserve veteran retrain " + options).split())
        support = tuple(cid for cid in support if cid not in RETIRED)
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
