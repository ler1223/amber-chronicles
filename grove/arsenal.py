"""Дополнительные карты Большой вылазки. Числа хранятся в тех же операциях, что и у школ."""
from collections import Counter
from functools import partial

from deck import model as M
from sim.grid import cheb

TILES = {
    "flag": ("Знамя", "при входе тебе 6 защиты и контратака, врагу 3 Надлома. До двух знамён.", (255, 201, 88)),
    "lure": ("Приманка", "встань на неё → Прицел и добор. Враг получит 3 Метки и Корни.", (118, 228, 172)),
    "kiln": ("Горн", "встань на него → 2–5 жара. Врагу столько же Горения. +1 каждый ход.", (255, 120, 53)),
}
BURSTS = {
    "rally": ("flag", "Активируй все знамёна. Радиус 1 · тебе щит и ответ, врагам Надлом."),
    "spring": ("lure", "Вскрой все приманки. Радиус 1 · тебе Прицел и добор, врагам Метки и Корни."),
    "eruption": ("kiln", "Открой все горны. Радиус 1 · тебе жар, врагам Горение."),
}


def terrain(key, ops, fields):
    if key.startswith("trail_"):
        key = key[6:]
        fields.update(trail=BURSTS[key][0], rules=["retain"])
        ops.append(dict(op="note", text="В руке · первый шаг картой за ход оставляет " +
                        {"rally":"знамя", "spring":"приманку", "eruption":"горн"}[key] + "."))
    if key in BURSTS:
        fields["burst"] = BURSTS[key][0]
        ops.append(dict(op="note", text=BURSTS[key][1]))
        return "self"
    title, text, _ = TILES[key]
    fields.update(tile=key, range=4)
    ops.append(dict(op="note", text=title + " · " + text))
    return "cell_any"


def activate(b, unit, kind, amount):
    own = unit is b.hero
    if kind == "flag":
        if own:
            b.gain_shield(unit, 6)
            unit.ds["counter"] += 1
        else:
            unit.ds["fracture"] = min(5, unit.ds["fracture"] + 3)
    elif kind == "lure":
        if own:
            unit.ds["focus"] = True
            b.draw(1)
        else:
            unit.ds["mark"] += 3
            unit.ds["root"] = max(unit.ds["root"], 1)
    elif own:
        unit.ds["heat"] = min(b.hero_def.get("heat_max", 12), unit.ds["heat"] + amount)
    else:
        b.add_burn(unit, amount)
    b._icons(unit)
    b.say(TILES[kind][0], TILES[kind][2])


def resolve_field(b, main, cell):
    if main.get("tile") == "flag" and b.company:
        b.company.plant(cell, main["banner"])
        return
    if main.get("burst") == "flag" and b.company:
        b.company.rally()
        return
    if "tile" in main:
        b.field_tiles[cell] = (main["tile"], 2)
    if "burst" in main:
        for pos, (kind, amount) in list(b.field_tiles.items()):
            if kind == main["burst"]:
                del b.field_tiles[pos]
                for unit in [b.hero, *b.foes()]:
                    if cheb(unit.cell, pos) <= 1:
                        activate(b, unit, kind, amount)



def effect(kind, n=1, **fields):
    return dict(op=kind, n=n, **fields)


def bonus(key, *ops, n=None, plus=None, tag=None):
    when = {"k": key}
    if n is not None:
        when["n"] = n
    if tag:
        when["tag"] = tag
    result = {"when": when}
    if ops:
        result["do"] = list(ops)
    if plus:
        result["plus"] = plus
    return result


damage = partial(effect, "damage")
block = partial(effect, "block")
draw = partial(effect, "draw")
push = partial(effect, "push")
bleed = partial(effect, "bleed")
fracture = partial(effect, "fracture")
counter = partial(effect, "counter")
speed = partial(effect, "momentum")
energy = partial(effect, "energy")
mark = partial(effect, "mark")
poison = partial(effect, "poison")
focus = partial(effect, "focus")
dodge = partial(effect, "evasion")
heat = partial(effect, "heat")
burn = partial(effect, "burn")
weak = partial(effect, "weak")
root = partial(effect, "root")


def mercenary(add):
    def card(art, name, cost, rarity, tags, ops, *conditions, step=0, reach=0, order=None, ranged=0, tile=None):
        target = "self"
        fields = {}
        if tile:
            target = terrain(tile, ops, fields)
            tags += "|Знамя"
        elif step:
            target, fields = "cell_step", dict(step=step)
        elif reach:
            target, fields = "reach", dict(reach=reach)
        elif ranged or any(o["op"] == "damage" for o in ops):
            target, fields = "enemy", {"range": ranged or 1}
        if order:
            kind, reward = order
            fields["order"] = order
            ops.append(dict(op="note", text=f"Приказ · {kind} → {reward}."))
            tags += "|Приказ"
        art_id = f"moon_iron_{art:02}" if isinstance(art, int) else "card_m_" + art
        vfx = "haste" if step else "shield_wall" if target == "self" else "power_strike"
        art_id = {13: "card_m_czn_frost_charge", 16: "card_m_drill",
                  19: "card_m_czn_ice_wall", 22: "card_m_czn_overpower"}.get(art, art_id)
        add("drill_" + str(art), name, cost, rarity, vfx, tags, target, ops,
                art=art_id, conds=list(conditions), **fields)
        if isinstance(art, int):
            for cond in conditions:
                if cond["when"]["k"] == "formation":
                    cond["ill"] = [f"moon_iron_{art}_{cond['when']['n']}", .5, .5, 1.]

    assault = ("атака", "+2 Разгона и добор 1")
    defend = ("способность", "6 защиты и контратака 1")
    rally = ("Сила", "+1 энергия и добор 2")
    card(1, "Сигнал к атаке", 1, 1, "Натиск", [draw()], order=assault)
    card(2, "Сомкнуть строй", 1, 1, "Стойка", [damage(3)], order=defend)
    card(3, "Поднять знамя", 1, 2, "Стойка", [block(5)], order=rally, tile="flag")
    card(4, "Гамбит капитана", 1, 3, "Надлом", [effect("lose_hp", 2), draw(2)], order=assault)
    card(5, "Барабанный бой", 2, 4, "Натиск", [speed(3), draw()], bonus("run", energy(), n=3), order=assault)
    card(6, "Смена плана", 1, 2, "Натиск", [block(2)], step=2, order=defend)
    card(7, "Щит герольда", 1, 2, "Стойка|Вуаль", [block(3)], bonus("silver", draw(), n=2), order=assault)
    card(8, "Ряд копий", 2, 3, "Стойка", [block(6), effect("thorns", 3)], bonus("surrounded", draw(2)), order=defend)
    card(9, "Черепаха", 2, 4, "Стойка", [block(9)], bonus("back_wall", effect("fort")), order=rally)
    card(10, "Сломать клинок", 1, 2, "Надлом", [fracture(2), weak()], ranged=2, order=assault)
    card(11, "Кровавая дань", 1, 3, "Кровь", [damage(2), bleed(3)], bonus("wounded", draw()), order=defend)
    card(12, "Удар по строю", 2, 3, "Надлом|Толчок", [damage(4), push(2)], bonus("fracture", energy()), order=assault)
    # У каждого приёма отдельная обложка и три рисунка для позиций серии.
    card(13, "Три длины копья", 1, 4, "Натиск|Удар", [damage(3)],
         bonus("formation", fracture(2), n=1), bonus("formation", push(2), n=2),
         bonus("formation", draw(), n=3, plus=6), ranged=3)
    card(16, "Танец стали", 1, 4, "Кровь|Удар", [damage(2)],
         bonus("formation", bleed(4), n=1), bonus("formation", counter(), n=2),
         bonus("formation", energy(), draw(), n=3))
    card(19, "Три луны", 1, 4, "Стойка|Вуаль", [block(4)],
         bonus("formation", speed(2), n=1), bonus("formation", effect("thorns", 3), n=2),
         bonus("formation", effect("fort"), n=3))
    card(22, "Рука великана", 2, 5, "Надлом|Удар", [damage(5)],
         bonus("formation", effect("pull", 3), n=1), bonus("formation", fracture(4), n=2),
         bonus("formation", push(4), n=3, plus=7), ranged=4)
    card(25, "Разорвать оковы", 1, 2, "Натиск", [speed(2)], bonus("surrounded", energy(), draw()), step=2)
    card(26, "Полевой шов", 1, 3, "Кровь|Стойка", [block(5)], bonus("hurt", effect("heal", 3)), order=defend)
    card(27, "Серебряное зеркало", 2, 5, "Вуаль|Стойка", [counter(2)], bonus("silver", effect("fort"), block(12), n=3))
    card(28, "Прокалить рану", 1, 3, "Кровь|Надлом", [damage(2)], bonus("bleeding", fracture(3), draw()))
    card(29, "Зов стаи", 1, 3, "Кровь", [block(2, per={"what":"foes_bleeding","k":3})], order=assault)
    card(30, "Право сильного", 2, 4, "Натиск", [damage(6)], bonus("duel", energy(), counter()), reach=3, order=rally)

    # Наступление, короткие перемещения и точный расход Разгона.
    card("acc_breath", "Ровное дыхание", 1, 1, "Натиск", [speed()], tile="flag")
    card("acc_convert", "Перенос веса", 1, 2, "Натиск|Стойка", [block(3)], bonus("momentum", counter(), draw(), n=3))
    card("acc_heavy_step", "Тяжёлая поступь", 1, 1, "Натиск", [block(4)], bonus("back_wall", speed(2)), step=1)
    card("run", "Длинная дуга", 1, 2, "Натиск", [speed()], bonus("no_adjacent", draw()), step=4)
    card("runner", "Вестовой", 1, 3, "Натиск", [draw()], step=2, order=rally)
    card("ram", "Подсечка с разбега", 1, 1, "Толчок|Натиск", [damage(2), push()], bonus("run", push(2), n=2))
    card("kegel", "Сбить ряд", 2, 3, "Толчок|Надлом", [damage(3), fracture(2), push(3)], bonus("wall", draw()))
    card("halt", "Искры из-под пяток", 1, 2, "Вуаль|Натиск", [block(3)], bonus("run", block(5), draw(), n=3))
    card("rising", "Подхват", 1, 1, "Натиск", [damage(3)], bonus("adjacent", speed(2)), reach=2)
    card("stomp", "Раскол плит", 1, 2, "Надлом", [fracture(), root()], bonus("run", weak(2), n=2), ranged=2)
    card("trophy", "Плата за голову", 1, 4, "Трофей|Натиск", [damage(3), dict(op="note", text="Убийство возвращает в руку.")], bonus("wounded", speed(2), plus=5))
    # Надлом, стена, контроль позиции.
    card("fr_brittle", "Волосная трещина", 1, 1, "Надлом", [fracture(2)], bonus("guarded", draw(), weak()), ranged=4)
    card("fr_collapse", "Камнепад", 2, 3, "Надлом", [damage(4)], bonus("wall", effect("stun"), plus=5), ranged=3)
    card("fr_corner", "Запереть в углу", 1, 2, "Надлом", [damage(2), push()], bonus("wall", root(), fracture(2)))
    card("fr_hammerer", "Расшатать доспех", 1, 2, "Надлом", [damage(3)], bonus("guarded", fracture(3), draw()))
    card("fr_sledge", "Длинная кувалда", 2, 2, "Надлом", [damage(4), push(2)], bonus("fracture", effect("vulnerable", 2)), ranged=2)
    card("fr_split", "Клин в щели", 1, 2, "Надлом", [damage(2)], bonus("fracture", bleed(4), draw()))
    card("grapple", "Бросок аркана", 1, 1, "Толчок", [effect("pull", 2)], bonus("bleeding", weak(2)), ranged=4)
    card("pin", "Прибить к стене", 1, 3, "Толчок", [damage(2)], bonus("wall", effect("stun"), draw()), ranged=2)
    card("hammer", "Работа молотом", 1, 1, "Надлом", [damage(3), fracture()], bonus("weakened", push(2)))
    card("crush", "Раздавить щит", 2, 3, "Надлом", [damage(5, ignore_shield=True)], bonus("guarded", energy(), fracture(2)))
    card("break", "Подсечка", 1, 2, "Надлом", [weak(2), fracture()], bonus("rooted", draw(2)), ranged=2)
    card("open", "Найти прореху", 1, 2, "Кровь", [effect("vulnerable"), bleed(2)], bonus("fracture", energy()), ranged=2)
    # Дуэли, раны и оборона.
    card("ambush", "Упреждение", 1, 2, "Стойка", [damage(3)], bonus("first", counter(), block(3)))
    card("knives", "Метательный нож", 1, 1, "Кровь", [damage(2), bleed(2)], bonus("far", draw(), n=3), ranged=4)
    card("bastion", "Неприступный фланг", 1, 1, "Стойка", [block(4)], bonus("back_wall", counter()))
    card("battle_plan", "Разбор боя", 1, 2, "Стойка", [draw()], tile="rally")
    card("rally", "Сбор у знамени", 1, 3, "Стойка", [block(3)], tile="rally")
    card("receive", "Шипастый наруч", 1, 1, "Стойка", [block(3), effect("thorns", 2)], bonus("duel", block(3)))
    card("stand", "Походное знамя", 2, 3, "Стойка", [block(6)], tile="trail_rally")
    card("temper", "Холодная ковка", 1, 3, "Вуаль", [block(3)], tile="flag")
    card("unbreak", "Стальной обет", 2, 4, "Вуаль|Стойка", [counter(), block(5)], tile="flag")



def wound(action, text):
    return dict(op="note", wound=action, text=text)


def hunter(add):
    def card(art, name, cost, rank, tags, ops, *conditions, aim="enemy", reach=6,
             step=0, chain=None, dummy=False, link=False, arrows=0, tile=None):
        fields = {}
        shot = any(o["op"] == "damage" for o in ops)
        if any(c["when"]["k"] == "inspiration" for c in conditions):
            tags += "|Вдохновение"
        if tile:
            aim = terrain(tile, ops, fields)
            tags += "|Приманка"
        if step:
            aim, fields = "cell_step", dict(step=step)
        elif aim != "self":
            fields["range"] = reach
            if shot:
                fields.update(los=True, ranged=True)
                tags += "|Выстрел"
        if chain:
            fields["chain"] = {"when": {"k": "resonance", "tag": chain, "n": 2}}
            tags += "|Резонанс|Цепочка"
        if dummy:
            fields["dummy"] = True
            ops.append(dict(op="note", text="Поставь мишень для отскока."))
        if link:
            fields["link_pair"] = True
            ops.append(dict(op="note", text="Свяжи цель с ближайшим видимым врагом в радиусе 6."))
        if arrows:
            fields["arrows"] = arrows
            ops.append(dict(op="note", text=f"Пристрелка · +{arrows} заряда."))
        art_id = f"moon_hunt_{art:02}" if isinstance(art, int) else "card_h_" + art
        art_id = {"fill": "card_arrow_auto", "up_quiver": "card_h_ballista_load",
                  "upgrade_quiver": "moon_hunt_12"}.get(art, art_id)
        vfx = "aimed_shot" if shot else "leap_back" if step else "hunter_mark"
        add("field_" + str(art), name, cost, rank, art_id, vfx, tags, aim, ops,
            conds=list(conditions), **fields)

    card(9, "Стальные когти", 1, 2, "Кровь|Толчок", [bleed(3), push(2)], reach=3)
    card(13, "Лунная тропа", 1, 1, "Засада|Шаг", [block(3)], bonus("evasion", draw()), step=3)
    card(15, "Густой дым", 1, 2, "Засада", [dodge()], bonus("surrounded", block(5)), aim="self")
    card(16, "Волчья яма", 1, 1, "Засада|Ловушка", [effect("trap", 4, pit=True)], bonus("focus", draw()), aim="cell_any")
    card(17, "Пружинный капкан", 1, 3, "Засада|Ловушка", [effect("trap", 5, spikes=True)], aim="cell_any", chain="Засада")
    card(18, "Подвесные силки", 2, 3, "Засада|Ловушка", [effect("trap", 8, pit=True), dodge()], aim="cell_any", arrows=2)
    card(19, "Учебный круг", 1, 1, "Прицел", [focus()], aim="cell_any", dummy=True)
    card(21, "Тугая петля", 1, 1, "Колчан", [mark()], bonus("marked", root()), link=True)
    card(22, "Косой рикошет", 1, 3, "Прицел", [damage(3)], bonus("switch_target", draw()), link=True)
    card(23, "Соломенный дозорный", 2, 3, "Засада", [block(7), dodge()], aim="cell_any", dummy=True)
    add("field_25", "Багровая луна", 2, 5, "moon_hunt_25", "blood_strike", "Кровь",
        "self", [draw()], type="power",
        power={"discipline": "При смене цели активируй кровотечение предыдущей без расхода. Раз за ход для каждого врага."})
    card(26, "Алая оперёнка", 1, 1, "Кровь", [damage(2)], bonus("marked", bleed(4)))
    card(27, "Волчий корень", 1, 2, "Кровь|Яд", [wound("convert", "За каждую пару стаков Яда сними 1 и наложи 2 кровотечения.")])
    card(28, "Волчья хватка", 1, 2, "Кровь", [bleed(2)], bonus("wounded", bleed(4), root()))
    card(29, "Зов стаи", 2, 4, "Кровь", [wound("pack", "Скопируй кровотечение цели на ближайшего видимого ей врага.")], link=True)
    card(30, "Рваный след", 1, 2, "Кровь", [damage(3)], bonus("bleeding", effect("pull", 3), draw()))

    card("czn_multishot", "Свистящий залп", 2, 3, "Прицел", [damage(4)], bonus("focus", push(3), plus=5), chain="Прицел")
    card("fill", "Запас тетив", 1, 1, "Прицел", [draw()], tile="spring", arrows=2)
    card("finish", "Последняя зарубка", 1, 3, "Трофей", [damage(2)], bonus("wounded", plus=6))
    card("kick", "Сбить с тропы", 1, 1, "Засада", [push(3)], bonus("adjacent", dodge()), reach=2)
    card("last", "Один в запасе", 1, 2, "Прицел", [damage(3)], bonus("hand_max", draw(2), n=2))
    card("patience", "Затаиться", 1, 1, "Прицел", [block(3)], tile="spring")
    card("rng_charged", "Натяжение", 2, 2, "Прицел", [damage(3)], bonus("far", plus=7, n=5), bonus("focus", draw()), reach=8)
    card("rng_cobalt", "Синяя искра", 1, 2, "Метка", [mark(2)], bonus("inspiration", draw(), focus()), link=True)
    card("rng_final_shot", "Точка невозврата", 2, 4, "Трофей", [damage(4)], bonus("switch_target", plus=5), bonus("wounded", plus=7))
    card("rng_finisher", "Разрыв сухожилия", 1, 2, "Кровь", [damage(3)], bonus("rooted", bleed(5)))
    card("rng_flamethrower", "Огненная дорожка", 1, 2, "Засада", [burn(2)], bonus("poisoned", root(), draw(), n=4))
    card("rng_hero", "Верный спутник", 1, 2, "Засада", [draw()], tile="lure")
    card("rng_instant", "С лёту", 1, 2, "Засада", [damage(2)], bonus("evasion", draw(), plus=3), chain="Засада")
    card("rng_kowalski", "Обходной путь", 1, 1, "Засада|Шаг", [block(2)], bonus("first", draw()), step=4)
    card("rng_last_ditch", "Загнанный зверь", 1, 3, "Засада", [dodge()], bonus("surrounded", energy(), draw()), aim="self")
    card("rng_plasma_missile", "Горящий наконечник", 1, 1, "Колчан", [damage(3)], bonus("switch_target", burn(3)))
    card("rng_repose", "Смена караула", 1, 2, "Прицел", [block(4)], tile="trail_spring")
    card("rng_tactical", "Отвлекающий манёвр", 1, 2, "Засада", [block(3)], aim="cell_any", dummy=True, arrows=2)
    card("rng_thread", "Нить следопыта", 1, 2, "Кровь", [weak()], bonus("bleeding", bleed(3)), link=True)
    card("rng_unlimited", "Ускоренная пристрелка", 2, 4, "Прицел", [draw(2)], bonus("focus", energy()), aim="self", arrows=4)
    card("sniper_allin", "До последней стрелы", 2, 4, "Прицел", [damage(5)], bonus("allin", draw(2), plus=8))
    card("sniper_double", "Двойная засечка", 1, 3, "Метка", [damage(2)], bonus("marked", mark(3)), chain="Метка")
    card("sniper_expose", "Вскрыть слабость", 1, 1, "Метка", [mark(2)], bonus("far", effect("vulnerable"), n=4))
    card("sniper_fate", "Стрела судьбы", 1, 3, "Прицел", [damage(3)], bonus("inspiration", energy(), plus=3))
    card("sniper_grow", "Выверить дыхание", 1, 2, "Прицел", [focus()], tile="lure")
    card("sniper_line", "По горизонту", 1, 2, "Прицел", [damage(3)], bonus("far", mark(2), plus=4, n=5), reach=8)
    card("trail", "Увести стаю", 1, 1, "Засада", [block(3)], tile="lure", arrows=2)
    card("upgrade_quiver", "Охотничья сумка", 1, 2, "Засада|Ловушка", [effect("trap", 4)], bonus("inspiration", dodge()), aim="cell_any")
    card("up_quiver", "Потайной карман", 1, 3, "Засада", [draw()], bonus("hand_max", draw(), n=2), aim="self", chain="Засада")


def pyromancer(spell):
    def card(art, name, cost, rank, tags, ops, *conditions, aim="self", tile=None,
             step=0, **fields):
        if tile:
            aim = terrain(tile, ops, fields)
        if step:
            aim, fields["step"] = "cell_step", step
        if aim == "enemy":
            fields["reach"] = 6
        vfx = "e_fireball" if aim == "enemy" else "flame_wall" if tile else "fan_flames"
        spell("chime_" + str(art), name, cost, rank, f"@moon_fire_{art:02}", vfx, tags,
              ops, aim, conds=conditions, **fields)

    def spirit(kind, name):
        return effect("add_card", card="t_spirit_" + kind, cname=name)

    card(1, "Камертон", 1, 1, "Ритм", [draw()], bonus("first", heat()))
    card(2, "Орган кальдеры", 3, 3, "Ритм", [damage(3, per={"what":"rhythm","k":3})], aim="enemy")
    card(3, "Звон меди", 2, 2, "Ритм", [burn(2)], bonus("rhythm_attack", effect("repeat_rhythm")), aim="enemy")
    card(4, "Спираль искр", 2, 2, "Ритм|Шаг", [block(3)], bonus("rhythm", effect("rhythm_discount"), n=2), step=2)
    card(5, "Двойное отражение", 3, 4, "Ритм", [effect("rhythm_repeat"), draw()])
    card(7, "Синее пламя", 1, 1, "Ритм", [damage(2)], bonus("burning", heat(2)), aim="enemy")
    card(8, "Шипение стали", 2, 2, "Закалка|Ритм", [block(2, per={"what":"rhythm","k":2})])
    card(9, "Мерный выдох", 1, 2, "Ритм", [heat(2)], bonus("rhythm_attack", draw()))
    card(10, "Холодный горн", 1, 1, "Горн", [block(3)], tile="kiln")
    card(12, "Осколочный шаг", 1, 1, "Шаг|Горн", [effect("next_heat")], step=3)
    card(13, "Мотылёк", 1, 1, "Дух", [spirit("ember", "Уголь")], bonus("hand_max", heat(), n=2))
    card(14, "Хоровод теней", 2, 3, "Дух|Ритм", [spirit("draft", "Тяга")], bonus("rhythm", spirit("ash", "Пепел"), n=2))
    card(15, "Клетка для пламени", 2, 2, "Дух|Горн", [spirit("ash", "Пепел")], tile="kiln")
    card(17, "Перо жар-птицы", 2, 2, "Дух|Тлен", [spirit("draft", "Тяга")], bonus("tlen", effect("tlen_exhaust", do=[heat(3)], text="изгнать 1 «Тлен» за 3 жара"), n=1))
    card(18, "Тёплое гнездо", 3, 4, "Дух|Горн", [spirit("ember", "Уголь"), spirit("draft", "Тяга")], tile="kiln")
    card(22, "Разлив металла", 2, 3, "Закалка|Горн", [block(6)], tile="kiln")
    card(23, "Янтарный след", 2, 3, "Закалка|Горн", [block(4)], tile="trail_eruption")
    card(24, "Оборвать цепь", 1, 2, "Тлен|Шаг", [effect("tlen_discard", do=[draw()])], step=3)
    card(26, "Угольный цветок", 1, 2, "Тлен|Горн", [effect("add_card", card="t_tlen", cname="Тлен")], tile="kiln")
    card(27, "Книга сгоревших имён", 2, 3, "Тлен|Дух", [effect("tlen_exhaust", 0, do=[spirit("ember", "Уголь")], text="заменить весь «Тлен» в руке на Углей")])


def opening_pairs(hero, sign, rng):
    # Печати гарантированного воскового блистера рассчитаны на конкретные карты.
    if hero == "merc":
        choices = [
            ("gm_press", "gm_sprint"), ("gm_drill_1", "gm_drill_2"),
            ("gm_drill_acc_breath", "gm_drill_rally"), ("gm_drill_10", "gm_drill_fr_split"),
            ("gm_drill_11", "gm_drill_flurry"), ("gm_shoulder", "gm_guard_up"),
            ("gm_drill_duel", "gm_drill_hit_back"), ("gm_crimson_rite", "gm_drill_flurry"),
        ]
        preferred = {"merc_camp": 2, "merc_challenge": 6, "merc_scar": 7, "merc_red_iron": 4, "merc_onslaught": 0, "merc_encircled": 2}
    elif hero == "hunter":
        choices = [
            ("gh_aim", "gh_shot_aim"), ("gh_field_7", "gh_hunt_final"),
            ("gh_venom_shot", "gh_sample"), ("gh_field_sniper_grow", "gh_field_patience"),
            ("gh_field_9", "gh_barb"), ("gh_range_finder", "gh_drive"),
            ("gh_field_20", "gh_field_shoot_roll"), ("gh_lantern", "gh_cross"),
        ]
        preferred = {"hunter_quarry": 4, "hunter_decoys": 5, "hunter_crossfire": 5,
                     "hunter_instinct": 7, "hunter_pursuit": 1,
                     "hunter_serpent": 2, "hunter_toxicologist": 2, "hunter_vapour": 2, "hunter_sight": 0}
    else:
        choices = [
            ("gp_eruption", "gp_breath"), ("gp_chime_10", "gp_chime_12"),
            ("gp_chime_1", "gp_chime_2"), ("gp_chime_13", "gp_chime_15"),
            ("gp_chime_26", "gp_chime_27"), ("gp_chime_20", "gp_chime_22"),
            ("gp_hybrid", "gp_chime_13"), ("gp_firepool", "gp_inhale"), ("gp_temper", "gp_chime_19"),
        ]
        preferred = {"pyro_twins": 6, "pyro_cinders": 7, "pyro_quench": 8, "pyro_choir": 3, "pyro_furnace": 1, "pyro_blaze": 5}
    first = choices.pop(preferred[sign] if sign in preferred else rng.randrange(len(choices)))
    return (None, None, first) if hero == "pyro" else (first, None, rng.choice(choices))


def build_support(deck, defs, pool, rarity):
    themes = {"Знамя", "Приказ", "Горн", "Приманка", "Стрела", "Пламя", "Провокация", "Ритм", "Тлен", "Дух",
              "Серия", "Вуаль", "Надлом", "Кровь", "Яд", "Метка", "Ловушка",
              "Закалка", "Сплав", "Ритуал", "Колчан", "Прицел", "Стойка", "Натиск"}
    counts = Counter(t for c in deck if c.rarity for t in c.tags if t in themes)
    if not counts:
        return []
    owned = {c.cid for c in deck}
    focus = {t for t, _ in counts.most_common(2)}
    return [k for k in pool if k not in owned and defs[k].get("rarity") == rarity
            and focus.intersection(M.card_tags(defs[k]))]
