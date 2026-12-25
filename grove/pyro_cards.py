"""Карты и печати Пиромантки только для вылазок Рощи."""
from dataclasses import replace

from .content import card
from . import arsenal, doctrines, pyro_seals, pyro_alloy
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


def fan(n):
    return {"target": "self", "do": [op("heat", n)]}


CARDS = {}


def is_spell(c):
    return c.cid in CARDS or c.base.get("pyro_fusion", False)


def spell(key, name, price, rank, art, vfx, tags, ops, target="self", *,
          alt=0, reach=0, threshold=0, fuel=None, ritual=None, conds=None, kind=None, **kw):
    if reach:
        kw["range"] = reach
    if ritual:
        shape, balance, damage = ritual
        kw.update(shape=shape, balance=balance, impact=damage, radius=int(shape == "circle"))
        if target == "area":
            kw["area_label"] = SHAPES[shape]
        ops = [note(ritual_text(kw))]
    if threshold:
        kw["threshold"] = threshold
    d = card(name, price, "Огонь|" + tags, target, ops, rarity=rank, vfx=vfx, **kw)
    d["ill"] = [art[1:] if art.startswith("@") else "card_p_" + art, .5, .5, 1.0]
    if "merge" in d["rules"]:
        d["alloy"] = True
        d["ranks"] = [{}, alloy_rank(d["main"], 2), alloy_rank(d["main"], 3)]
        for level in d["ranks"]:
            hint = dict(note(pyro_alloy.description("gp_" + key)), alloy_hint=True)
            level.get("main", d["main"])["do"].append(hint)
    if kw.get("power"):
        d["type"] = "power"
    if alt:
        d["alt"] = fan(alt)
    if fuel:
        d["fuel"] = fuel
    if rank >= 4:
        d["grove_rarity"] = "Легендарная" if rank == 5 else "Эпическая"
    if rank == 5:
        d["deck_unique"] = True
    if ritual or any(o["op"] == "all_foes" for o in ops):
        d["type"] = "attack"
    if conds:
        d["main"]["if"] = list(conds)
    if kind:
        d["type"] = kind
    CARDS["gp_" + key] = d


SHAPES = {"band": "Три ряда", "row": "Ряд", "column": "Столбец", "circle": "Радиус 1", "field": "Всё поле"}


def ritual_text(main):
    extra = main.get("ritual_extra", "")
    prefix = "Всё поле. " if main["shape"] == "field" else ""
    if main.get("charge"):
        return f"Нажми на Ритуал в панели героя. За {main['balance']} жара нанеси {main['impact']} урона{extra}. Каждый ход +{main['charge']}."
    if main.get("waiting"):
        prefix = "Ждёт врага в зоне. "
    return (prefix + f"В начале следующего хода за {main['balance']} жара "
            f"нанести {main['impact']} урона{extra}. Нехватка жара сорвёт ритуал.")


def mass(n):
    return {"op": "all_foes", "do": [op("damage", n)]}


def alloy_rank(main, rank):
    """Цена и геометрия прежние, усиливаются численные действия."""
    enhanced = []
    for action in main["do"]:
        n = action["n"]
        if action["op"] in ("damage", "block"):
            n = n * (7 if rank == 2 else 12) // 4
        else:
            n += rank - 1
        enhanced.append(dict(action, n=n))
    return {"main": dict(main, do=enhanced)}


spell("bellows", "Кузнечные мехи", 1, 1, "stoke", "fan_flames", "Перегрев", [op("heat", 4)])
spell("white", "Белое пламя", 4, 3, "breath", "phoenix", "Перегрев",
      [op("damage", 14), note("При 10+ жара ударить весь ряд сквозь блок.")],
      "enemy", reach=6, threshold=10, alt=1)
spell("cloak", "Огнеупорный плащ", 2, 1, "barrier", "flame_wall", "Перегрев",
      [op("block", 7), note("При 9+ жара вместо этого 15.")], threshold=9, alt=1)
spell("blood", "Кипящая кровь", 1, 2, "heart", "phoenix", "Перегрев",
      [op("draw", 1), note("При 9+ жара получить 2 Мощи на бой.")], threshold=9)
spell("steam", "Вырвавшийся пар", 2, 2, "whip", "_fire_whip", "Перегрев",
      [note("При 9+ жара сначала наложить 2 Уязвимости."), op("push", 2)],
      "enemy", reach=5, threshold=9, alt=1)
spell("wind", "Солнечный ветер", 3, 3, "fire_rain", "e_meteor", "Перегрев",
      [op("damage", 9), note("При 9+ жара радиус увеличен на 1.")],
      "area", reach=5, radius=1, threshold=9, heat_radius=True)
spell("limit", "Предел горна", 6, 4, "meteor", "e_meteor", "Перегрев",
      [op("damage", 22), note("При 12+ жара вместо этого 42.")], "enemy", reach=6, threshold=12, alt=2)

spell("furnace", "Открыть топку", 1, 1, "furnace_draft", "e_lash", "Топка",
      [note("Сжечь за жар по цене карты."), op("draw", 1)], "hand_other", alt=1)
spell("coal", "Угольный щит", 2, 1, "ash_cover", "ash_veil", "Топливо",
      [op("block", 9), note("При сжигании получить 4 защиты.")], fuel=op("block", 4), alt=1)
spell("spear", "Пепельное копьё", 2, 2, "lance", "_fire_lance", "Топка",
      [op("damage", 7), note("+4 за каждую карту, сожжённую Топкой.")], "enemy", reach=6)
spell("torch", "Смоляной факел", 2, 2, "oil", "e_fireball", "Топливо",
      [op("damage", 6), op("burn", 3), note("При сжигании ещё +2 жара.")],
      "enemy", reach=5, fuel=op("heat", 2))
spell("armor", "Броня литейщика", 2, 2, "flame_armor", "powder_plate", "Топка",
      [note("Сжечь за жар по цене карты. Получить 4 защиты и ещё 3 за единицу цены.")], "hand_other", alt=1)
spell("log", "Полено феникса", 3, 3, "kindle", "e_fireball", "Топливо",
      [op("block", 13), note("При сжигании взять 2 карты.")], fuel=op("draw", 2))
spell("squall", "Пепельный шквал", 5, 4, "burnout", "flashover", "Топка",
      [mass(6), note("+3 за каждую карту, сожжённую Топкой.")])

spell("eruption", "Извержение", 2, 4, "geyser", "geyser", "Ритуал", [],
      "area", reach=6, ritual=("band", 6, 24))
spell("breath", "Глубокий вдох", 1, 1, "forge_patience", "powder_plate", "Ритуал",
      [op("block", 4), note("В начале следующего хода +2 жара.")], alt=1)
spell("wave", "Ударная волна", 1, 1, "flash", "flashover", "Ритуал",
      [op("damage", 3), op("push", 2)], "enemy", reach=5, alt=1)
spell("circle", "Защитный круг", 2, 2, "wall", "flame_wall", "Ритуал",
      [op("block", 7), note("Во время подготовки ритуала вместо этого 14.")])
spell("vortex", "Воронка", 1, 2, "czn_black_hole", "e_gravity", "Ритуал", [],
      "area", reach=6, ritual=("circle", 3, 15), ritual_extra=" и 1 Уязвимость", alt=1)
spell("meridian", "Огненный меридиан", 2, 3, "melt", "volatile_mix", "Ритуал", [],
      "area", reach=6, ritual=("column", 4, 28))
spell("sky", "Падение свода", 3, 5, "czn_rising_dragon", "e_flame_breath", "Ритуал", [],
      ritual=("field", 7, 24))
spell("sun", "Красное солнце", 8, 4, "sun", "_sun_core", "Сохранение",
      [mass(12)], rules=("retain",))


# Вес
spell("weight", "Гиря солнца", 3, 1, "@card_p_ember", "e_fireball", "Вес",
      [op("damage", 8), note("+Вес к урону.")], "enemy", reach=6)
spell("wall_weight", "Неподъёмная дверь", 2, 1, "@old_armory", "phoenix", "Вес",
      [op("block", 4), note("+Вес к защите.")])
spell("equal", "Равные чаши", 2, 2, "@market_gems", "flame_wall", "Вес",
      [op("block", 6), note("При равных ценах двух старших карт ещё 8 защиты.")])
spell("anchor", "Чугунный якорь", 3, 2, "@card_p_keg", "e_fireball", "Вес",
      [op("damage", 10), note("При Весе 7+ обездвижить на ход.")], "enemy", reach=5)
spell("rockfall", "Камнепад", 4, 3, "@room_mine", "geyser", "Вес",
      [op("damage", 6), note("+Вес к урону.")], "area", reach=5, radius=1)
spell("trade", "Размен", 2, 2, "@smith_cart", "phoenix", "Вес",
      [op("draw", 2), note("При Весе 8+ до добора получить 6 защиты.")])
spell("top", "Падающие чаши", 4, 3, "@card_p_czn_call_response", "e_fireball", "Вес",
      [op("damage", 7), op("pull", 2), note("+2 × цена старшей карты к урону.")], "enemy", reach=6)
spell("top_guard", "Сердце горы", 5, 3, "@golem_core", "fan_flames", "Вес",
      [op("block", 14), note("+2 × цена старшей карты к защите.")], rules=["retain"])
spell("cavein", "Обвал шахты", 6, 4, "@trapped_miner", "_sun_core", "Вес",
      [mass(5), note("+Вес к урону.")], rules=["retain"])
spell("second", "Свинцовая печать", 3, 3, "@card_p_czn_brand", "e_fireball", "Вес",
      [op("damage", 8), op("vulnerable", 1), note("+2 × цена второй карты к урону.")], "enemy", reach=6)
spell("triple", "Ноша великана", 7, 4, "@golem_awakening", "_fire_whip", "Вес",
      [op("damage", 16), note("+3 × Вес к урону.")], "enemy", rules=["retain"], reach=6)
spell("eclipse", "Чёрное светило", 8, 5, "@obsidian_mirror", "_sun_core", "Вес",
      [mass(10), note("+2 × Вес. Изгнать две старшие карты.")])

# Закалка
spell("first_guard", "Кованый нагрудник", 2, 1, "@anvil", "powder_plate", "Закалка",
      [op("block", 10), note("Первой ещё 3 защиты.")])
spell("half", "Обух", 2, 1, "@hammer_duel", "_fire_whip", "Закалка",
      [op("damage", 6), note("+половина щита, до +12. Щит остаётся.")], "enemy", reach=4)
spell("gauntlet", "Литая рукавица", 2, 2, "@card_p_czn_unity", "_fire_lance", "Закалка",
      [op("block", 6), op("damage", 6)], "enemy", reach=5)
spell("thorns", "Шлакоблок", 1, 2, "@golem_parts", "fan_flames", "Закалка",
      [op("block", 5), op("thorns", 2)])
spell("carry", "Бронзовая стена", 3, 2, "@smith_rescue", "powder_plate", "Закалка",
      [op("block", 12), op("fort", 1)])
spell("ram", "Раскалённый таран", 3, 2, "@card_p_chain", "_fire_lance", "Закалка",
      [op("damage", 9), op("push", 2), note("Вложить до 15 щита в урон.")], "enemy", reach=4)
spell("shell", "Лопнувший панцирь", 4, 3, "@card_p_grenade", "e_meteor", "Закалка",
      [op("damage", 8), note("Вложить до 18 щита в урон каждому.")], "area", reach=5, radius=1)
spell("reflect", "Отражённый свет", 3, 3, "@mirror_pool", "_fire_whip", "Закалка",
      [dict(op("damage", 12), ignore_shield=True), note("+щит цели к урону, до +20.")], "enemy", reach=6)
spell("bastion", "Алый бастион", 5, 4, "@forge_act_1", "powder_plate", "Закалка",
      [op("block", 22), op("thorns", 5)], rules=["retain"])
spell("shards", "Осколки доспеха", 5, 4, "@cold_anvil", "_sun_core", "Закалка",
      [mass(6), note("Потратить до 20 щита. +половина расхода к урону.")])
spell("guard_cleanse", "Щит кузнеца", 3, 3, "@smith_debt", "flame_wall", "Закалка|Вес",
      [op("block", 8), note("+Вес к защите. При Весе 9+ снять 2 Горения.")])
spell("hammer", "Приговор наковальни", 6, 5, "@ghost_forge", "_fire_lance", "Закалка",
      [op("damage", 14), note("Потратить до 30 щита. +двойной расход к урону.")], "enemy", rules=["retain"], reach=6)

# Зенит
spell("ray", "Первый луч", 2, 1, "@card_p_rh_pickup", "e_fireball", "Зенит",
      [op("damage", 6), note("Первой +6 урона.")], "enemy", reach=6)
spell("silence", "Тишина утра", 1, 1, "@card_p_rh_pause", "phoenix", "Зенит",
      [op("block", 4), note("Первой ещё 4 защиты и 1 карта.")])
spell("flare", "Солнечный зайчик", 2, 2, "@card_p_sparks", "_fire_lance", "Зенит",
      [op("damage", 6), note("Первой наложить 2 Уязвимости до удара.")], "enemy", reach=6)
spell("breeze", "Рассветный ветер", 3, 2, "@card_p_rh_chord", "e_meteor", "Зенит",
      [op("damage", 7), note("Первой оттолкнуть на 2.")], "area", reach=5, radius=1)
spell("sunrise", "Дыхание вулкана", 3, 2, "@volcano_whisper", "powder_plate", "Зенит",
      [op("block", 6), note("Первой +3 жара на следующий ход.")])
spell("bell", "Первый звон", 3, 2, "@bell_ringer", "_sun_core", "Зенит",
      [mass(5), note("Первой ещё 1 Слабость всем.")])
spell("last", "Последний отблеск", 3, 3, "@card_p_rh_coda", "e_fireball", "Зенит",
      [op("damage", 11), note("Второй +10 урона и 6 защиты.")], "enemy", reach=6)
spell("clock", "Солнечные часы", 4, 3, "@card_p_rh_crescendo", "fan_flames", "Зенит|Вес",
      [op("block", 10), note("Первой +Вес защиты и 1 Мощь.")], rules=["retain"])
spell("end_area", "Светопреставление", 5, 4, "@card_p_rh_final", "flashover", "Зенит",
      [op("damage", 14), note("Первой +8 урона.")], "area", rules=["finale"], reach=5, radius=1)
spell("end_all", "Обжигающий полдень", 6, 4, "@card_p_rh_symphony", "_sun_core", "Зенит",
      [mass(12), note("Первой +6 урона.")], rules=["finale"])
spell("end_single", "Поединок на заре", 4, 3, "@card_p_rh_tremolo", "_fire_whip", "Зенит",
      [op("damage", 16), note("Первой +12 урона и пробить блок.")], "enemy", rules=["finale"], reach=5)
spell("noon", "Вершина дня", 9, 5, "@card_p_rh_flame", "_sun_core", "Зенит|Вес",
      [mass(20), note("Первой +Вес к урону.")], rules=["retain","finale"])

# Дух
spell("ember", "Зов угля", 1, 1, "@card_p_living_embers", "powder_plate", "Дух",
      [op("block", 3), note("Создать Угля.")])
spell("call_draft", "Зов тяги", 1, 1, "@card_p_czn_soulfire", "phoenix", "Дух",
      [op("draw", 1), note("Создать Тягу.")])
spell("ash", "Зов пепла", 1, 1, "@card_p_ash_eater", "flame_wall", "Дух",
      [op("reduce_burn", 2), note("Создать Пепел.")])
spell("twins", "Двойной фитиль", 2, 2, "@card_p_stoke_embers", "fan_flames", "Дух",
      [note("Создать двух Углей.")])
spell("gust", "Мехи подмастерья", 2, 2, "@bellows_hall", "powder_plate", "Дух",
      [note("Создать две Тяги.")])
spell("cinders", "Погасший костёр", 2, 2, "@ash_nest", "phoenix", "Дух",
      [note("Создать два Пепла.")])
spell("triad", "Круг трёх духов", 3, 3, "@card_p_spirit_circle", "flame_wall", "Дух",
      [note("Создать по духу каждого вида.")])
spell("eat", "Голодная искра", 3, 2, "@hungry_spirit", "_fire_whip", "Дух",
      [op("damage", 9), note("Поглотить старшего духа. +7 урона за ранг.")], "enemy", reach=6)
spell("cup", "Жертвенная чаша", 2, 2, "@card_p_sacrifice", "powder_plate", "Дух",
      [op("block", 6), note("Поглотить старшего духа. +6 защиты за ранг.")])
spell("flock", "Стая искр", 4, 3, "@card_p_spark_forge", "e_meteor", "Дух",
      [op("damage", 6), note("+3 за каждый ранг духов в руке, до +18.")], "area", reach=5, radius=1)
spell("roost", "Жаровня духов", 3, 3, "@priest_wisps", "flame_wall", "Дух",
      [op("block", 6), note("+4 защиты за вид духа в руке.")])
spell("brother", "Старший брат", 4, 3, "@ember_orphans", "fan_flames", "Дух",
      [note("Создать копию младшего духа его ранга. Без духов создать Угля II.")])
spell("ancestors", "Буря предков", 6, 4, "@ash_storm", "_sun_core", "Дух",
      [mass(8), note("Поглотить старшего духа. +4 урона за ранг.")])
spell("ifrit", "Сердце ифрита", 5, 4, "@chained_ifrit", "_fire_whip", "Дух",
      [op("damage", 12), note("+6 за ранг старшего духа. При III+ пробить блок.")], "enemy", reach=6)
spell("rebirth", "Великий призыв", 3, 5, "@card_p_phoenix", "flame_wall", "Дух|Сила",
      [note("Создать по духу каждого вида и открыть ранги IV–V.")], power={"elder_spirits": True})

# Ритуал
spell("row", "Горизонт", 1, 1, "@forge_act_0", "e_meteor", "Ритуал",
      [], "area", ritual=("row", 3, 14), reach=5)
spell("bolt", "Громовая ось", 1, 2, "@drowned_bell", "geyser", "Ритуал",
      [], "area", ritual=("column", 4, 18), ritual_extra=" и 1 Слабость", reach=5)
spell("rain", "Звёздный обвал", 2, 4, "@starsteel_vein", "_sun_core", "Ритуал|Вес",
      [], ritual=("field", 5, 9), ritual_extra=" + Вес при объявлении")
spell("volcano", "Разбудить вулкан", 4, 5, "@lava_dam", "flashover", "Ритуал",
      [], "area", ritual=("circle", 6, 36), ritual_extra=" и 2 Уязвимости", reach=5)
spell("due", "Плата огню", 2, 2, "@heat_altar", "flame_wall", "Ритуал",
      [op("block", 7), note("При подготовке ритуала +3 жара на следующий ход.")])
spell("lock", "Замкнуть круг", 2, 2, "@card_p_czn_echo_abyss", "_fire_whip", "Ритуал",
      [op("damage", 6), note("В зоне своего ритуала обездвижить на ход.")], "enemy", reach=5)

# Перегрев
spell("scorch", "Горячая кровь", 2, 1, "@card_p_fireball", "e_fireball", "Перегрев",
      [op("damage", 8), note("При 9+ жара наложить 4 Горения.")], "enemy", threshold=9, reach=6)
spell("vapour", "Выдох пара", 2, 1, "@card_p_smoke", "phoenix", "Перегрев",
      [op("block", 6), note("При 9+ жара взять 2 карты.")], threshold=9)
spell("hot_fort", "Печь без дна", 2, 2, "@camp_forge", "flame_wall", "Перегрев",
      [op("block", 7), note("При 10+ жара сохранить половину щита.")], threshold=10)
spell("lava", "Кромка лавы", 4, 3, "@lava_raft", "e_meteor", "Перегрев",
      [op("damage", 10), note("При 10+ жара пробить блок.")], "area", threshold=10, reach=5, radius=1)
spell("gold", "Золотая лихорадка", 4, 3, "@amber_altar", "_fire_whip", "Перегрев|Вес",
      [op("damage", 14), note("При 9+ жара +Вес к урону.")], "enemy", threshold=9, reach=6)
spell("preacher", "Огненная проповедь", 5, 4, "@flame_preacher", "_sun_core", "Перегрев",
      [mass(8), note("При 11+ жара 2 Слабости всем.")], threshold=11)
spell("giant", "Горн великана", 6, 4, "@forge_herald", "e_fireball", "Перегрев",
      [op("damage", 22), note("При 10+ жара +половина щита, до +16.")], "enemy", rules=["retain"], threshold=10, reach=6)
spell("dawn", "Пепельная заря", 9, 5, "@fire_trial", "_sun_core", "Перегрев",
      [mass(15), note("При 12+ жара +12 урона и пробить блок.")], rules=["retain"], threshold=12)

# Топка
spell("wood", "Хворост", 1, 1, "@smoke_signal", "powder_plate", "Топливо",
      [note("Создать Литое ядро I. Топливо даёт ещё 2 жара.")], fuel=op("heat", 2))
spell("bark", "Обугленная кора", 2, 1, "@witch_hut", "phoenix", "Топливо",
      [op("block", 6), note("Создать Запас прочности I. Топливо даёт 6 шипов.")], fuel=op("thorns", 6))
spell("incense", "Кадило", 2, 2, "@card_p_tl_make", "_fire_lance", "Топливо",
      [op("damage", 8), op("weak", 1), note("Топливо создаёт Пепел.")], "enemy", fuel=dict(op("add_card", 1), card="t_spirit_ash"), reach=5)
spell("pyrite", "Пирит", 3, 2, "@card_p_tl_blight", "e_meteor", "Топливо",
      [op("damage", 7), op("burn", 2), note("Топливо создаёт Угля.")], "area", fuel=dict(op("add_card", 1), card="t_spirit_ember"), reach=5, radius=1)
spell("dry", "Суховей", 3, 2, "@card_p_tl_vein", "_fire_whip", "Топливо",
      [op("damage", 10), op("push", 2), note("Топливо создаёт Тягу.")], "enemy", fuel=dict(op("add_card", 1), card="t_spirit_draft"), reach=6)
spell("jaws", "Чугунная пасть", 2, 3, "@card_p_tl_taste", "phoenix", "Топка",
      [note("Сжечь карту за жар по цене. Получить 2 шипа за единицу цены.")], "hand_other")
spell("soot", "Зольная броня", 3, 3, "@card_p_tl_cleanse", "flame_wall", "Топка",
      [op("block", 8), note("+4 защиты за сожжённую карту, до +20.")])
spell("obelisk", "Чёрный обелиск", 6, 4, "@card_p_tl_pyre", "_fire_whip", "Топка",
      [op("damage", 18), note("+6 урона за сожжённую карту, до +36.")], "enemy", rules=["retain"], reach=6)

# Сплав
spell("core", "Литое ядро", 3, 1, "@card_t_tlen_ember", "e_fireball", "Сплав|Слияние",
      [op("damage", 11), op("vulnerable", 1)], "enemy", rules=["merge"], reach=6)
spell("cloud", "Тяжёлый дым", 2, 1, "@card_p_tl_nothing", "_fire_whip", "Сплав|Слияние",
      [op("weak", 1), op("burn", 3)], "enemy", rules=["merge"], reach=5)
spell("hook", "Бронзовый крюк", 2, 1, "@card_p_tl_rite", "_fire_lance", "Сплав|Слияние",
      [op("pull", 2), op("block", 5)], "enemy", rules=["merge"], reach=5)
spell("plate", "Запас прочности", 2, 1, "@shop_forge", "fan_flames", "Сплав|Слияние",
      [op("block", 7), op("thorns", 2)], rules=["merge"])
spell("sulfur", "Серный ливень", 3, 2, "@card_p_tl_feast", "geyser", "Сплав|Слияние",
      [op("damage", 5), op("burn", 4)], "area", rules=["merge"], reach=5, radius=1)
spell("glass", "Песчаное стекло", 2, 2, "@card_p_tl_promise", "_fire_lance", "Сплав|Слияние",
      [dict(op("damage", 6), ignore_shield=True), op("weak", 1)], "enemy", rules=["merge"], reach=6)
spell("tar", "Клейкая смола", 2, 2, "@card_p_rh_reprise", "e_fireball", "Сплав|Слияние",
      [op("root", 1), op("burn", 4)], "enemy", rules=["merge"], reach=4)
spell("lash", "Огненный хлыст", 3, 2, "@card_p_czn_encore", "_fire_whip", "Сплав|Слияние",
      [op("pull", 3), op("damage", 10)], "enemy", rules=["merge"], reach=5)
spell("blade", "Клинок литейщика", 4, 3, "@card_p_czn_soliloquy", "_fire_lance", "Сплав|Слияние",
      [op("damage", 14), op("block", 8)], "enemy", rules=["merge"], reach=6)
spell("alarm", "Колокол тревоги", 4, 3, "@market_night", "e_meteor", "Сплав|Слияние",
      [op("damage", 8), op("weak", 1)], "area", rules=["merge"], reach=5, radius=1)
spell("powder", "Чёрный порох", 4, 3, "@fire_ale", "geyser", "Сплав|Слияние",
      [op("damage", 10), op("push", 2)], "area", rules=["merge"], reach=5, radius=1)
spell("iron", "Белый чугун", 4, 3, "@ws_bench_forge", "fan_flames", "Сплав|Слияние",
      [op("block", 15), op("strength", 1)], rules=["merge"])
spell("echo", "Горное эхо", 5, 4, "@card_p_blaze", "e_meteor", "Сплав|Слияние",
      [op("damage", 13), op("vulnerable", 1)], "area", rules=["merge"], reach=5, radius=1)
spell("smith", "Кузнечный молот", 6, 4, "@card_p_ashstep", "_fire_whip", "Сплав|Слияние",
      [dict(op("damage", 23), ignore_shield=True), op("push", 3)], "enemy", rules=["merge"], reach=6)

# Тлен: неактивируемые токены с Сохранением; сброс/изгнание — топливо для жара, карт и урона.
spell("tl_make", "Сотворить тлен", 1, 1, "@sunken_chest", "ash_veil", "Тлен|Создание",
      [op("add_card", 2, card="t_tlen", cname="Тлен"), op("draw", 1)])
spell("tl_blight", "Пепельная порча", 1, 1, "@salamander_nest", "e_fireball", "Тлен|Создание",
      [op("damage", 5), op("add_card", 1, card="t_tlen", cname="Тлен")], "enemy", reach=5)
spell("tl_taste", "Тленный вкус", 1, 1, "@pass_act_0", "ash_veil", "Тлен|Топка",
      [op("tlen_discard", 1), op("heat", 2), op("draw", 1)])
spell("tl_rite", "Пепельный обряд", 1, 2, "@crypt_act_0", "ash_veil", "Тлен|Создание|Защита",
      [op("add_card", 3, card="t_tlen", cname="Тлен"), op("block", 4)])
spell("tl_nothing", "Из ничего", 1, 2, "@act_1", "flashover", "Тлен|Изгнание",
      [op("tlen_exhaust", 1, text="изгнать 1 «Тлен»"), op("draw", 2), op("damage_nearest", 3)])
spell("tl_cleanse", "Очищающий огонь", 1, 2, "@crypt_act_2", "phoenix", "Тлен|Изгнание",
      [op("tlen_exhaust", 0, text="изгнать весь «Тлен»: +1 жар и +1 карта за каждую",
          do=[op("heat", 1), op("draw", 1)])])
spell("tl_vein", "Тлеющая жила", 2, 2, "@tribute_cart", "phoenix", "Тлен|Создание",
      [], power={"on": "turn", "do": [op("add_card", 1, card="t_tlen", cname="Тлен"),
                                      op("empower", 2, tag="Огонь")]})
spell("tl_promise", "Обещание тлена", 2, 3, "@final_vigil", "phoenix", "Тлен",
      [], power={"mod": "tlen_transmute"})
spell("tl_feast", "Пир тлена", 2, 3, "@guild_feast", "e_meteor", "Тлен|Область|Изгнание",
      [op("tlen_exhaust", 0, text="изгнать весь «Тлен»: всем врагам 5 урона за каждую",
          do=[op("all_foes", do=[op("damage", 5)])], at_least=3,
          then=[op("all_foes", do=[op("burn", 2)])])])
spell("tl_pyre", "Погребальный костёр", 3, 4, "@grove_brazier", "e_meteor", "Тлен|Область|Изгнание",
      [op("tlen_exhaust", 0, text="изгнать весь «Тлен»: всем врагам 6 урона за каждую",
          do=[op("all_foes", do=[op("damage", 6)])], at_least=3,
          then=[op("all_foes", do=[op("burn", 2)])])])
spell("tl_smelt", "Пепельный горн", 1, 1, "@abandoned_camp", "phoenix", "Тлен|Топка",
      [op("tlen_exhaust", 1, text="изгнать 1 «Тлен»: +3 жара", do=[op("heat", 3)]), op("block", 2)])
spell("tl_armor", "Латы из пепла", 1, 2, "@crypt_act_1", "powder_plate", "Тлен|Защита|Закалка",
      [op("block", 3, per={"what": "tlen_hand", "k": 3}), op("tlen_discard", 1)])
spell("tl_blast", "Тленный взрыв", 1, 2, "@plague_village", "flashover", "Тлен|Изгнание",
      [op("tlen_discard", 2, do=[op("damage_nearest", 4)])], kind="attack")
spell("tl_brand", "Клеймо пепла", 1, 3, "@sunken_library", "e_fireball", "Тлен",
      [op("damage", 5)], "enemy", reach=5,
      conds=[iff(when("tlen", 1), plus=4, do=[op("burn", 2)])])
spell("tl_emberstorm", "Угольный ливень", 2, 3, "@sunken_caravan", "flashover", "Тлен|Область",
      [op("damage", 3, per={"what": "tlen_hand", "k": 2})], "area", reach=5, radius=1)


# ---------------------------------------------------------------- Волна CZN: Фэй и Мэй Линь
spell("czn_exorcist", "Изгнание бесов", 1, 3, "@card_p_czn_brand", "fan_flames", "Перегрев|Сила",
      [dict(op("empower", 3, tag="Огонь"), text="Следующая атака [Огонь] в этот ход: ещё +3 урона.")],
      "self", power={"on": "play", "card_type": "attack", "aim": "nearest", "once": True,
                     "do": [op("vulnerable", 1)]})
spell("czn_soliloquy_ii", "Монолог · II", 1, 3, "@card_p_czn_soliloquy", "fuse", "Ритм",
      [op("draw", 2), dict(op("discount", 1), text="Следующая карта в этот ход стоит на 1 меньше.")],
      "self")
spell("czn_soulfire", "Танец души", 2, 4, "@card_p_czn_soulfire", "e_fireball", "Ритм|Перегрев",
      [dict(op("damage", 2, x=1), text="Нанести 2 урона, ещё +1 за каждую потраченную единицу жара."),
       dict(op("draw", 0, x=1), text="Взять карту за каждую потраченную единицу жара.")],
      "enemy", reach=6)
CARDS["gp_czn_soulfire"]["x_cost"] = True
spell("czn_soulfire_v", "Танец души · V", 2, 4, "@card_p_czn_encore", "phoenix", "Перегрев|Сила",
      [dict(op("empower", 3, tag="Огонь"), text="Следующая атака [Огонь] в этот ход: ещё +3 урона.")],
      "self", power={"on": "turn", "do": [
          dict(op("empower", 4, tag="Огонь"), text="Следующая атака [Огонь] в этот ход: ещё +4 урона.")]})
spell("czn_dragon_jewel", "Самоцвет огненного дракона", 2, 4, "@card_p_czn_unity", "powder_plate",
      "Перегрев|Сила",
      [dict(op("strength", 1), text="Получить +1 к урону всех атак до конца боя.")],
      "self", power={"on": "play", "card_type": "attack", "aim": "nearest",
                     "do": [op("vulnerable", 1)]})
spell("czn_rising_dragon_v", "Восходящий дракон · V", 2, 4, "@card_p_czn_rising_dragon",
      "e_flame_breath", "Перегрев|Удар",
      [dict(op("damage", 5, per={"what": "tag:Огонь", "k": 2}),
            text="Нанести 5 урона, ещё +2 за каждую карту [Огонь], сыгранную до неё в этот ход.")],
      "enemy", reach=6)

_CZN_PYRO = {
    "gp_czn_exorcist": .44, "gp_czn_soliloquy_ii": .46, "gp_czn_soulfire": .47,
    "gp_czn_soulfire_v": .48, "gp_czn_dragon_jewel": .49, "gp_czn_rising_dragon_v": .52,
}
for _cid, _x in _CZN_PYRO.items():
    CARDS[_cid]["ill"] = [CARDS[_cid]["ill"][0], _x, .5, 1.0]

arsenal.pyromancer(spell)
doctrines.pyromancer(spell)
HYBRIDS = doctrines.hybrids()

SEALS = {
    "gp_draft": (4, "Обратная тяга", "Красное солнце тратит весь жар от 4. Урон равен 1,5 × жар, округление вниз."),
    "gp_advance": (2, "Аванс", "Заплати за объявление ритуала на 1 жар больше, за завершение на 1 меньше."),
    "gp_crucible": (3, "Тигель", "На карте ценой от 4 замени оборот на получение 3 жара."),
    "gp_fan": (1, "Поддувало", "Оборот с +1 жаром вместо этого даёт +2 жара."),
    "gp_early": (2, "Раннее кипение", "Порог Перегрева этой карты ниже на 1 жар."),
    "gp_edge": (3, "Край горна", "При 12+ жара до оплаты карта наносит на 50% больше базового урона."),
    "gp_rift": (3, "Разлом", "Извержение накрывает один ряд с удвоенным уроном."),
    "gp_lens": (4, "Линза", "Красное солнце поражает одного выбранного врага с тройным уроном."),
    "gp_brick": (2, "Брикеты", "При сжигании в Топке цена этой карты считается равной как минимум 3."),
    "gp_patience": (4, "Выдержка", "Если после доплаты осталось 2 жара или больше, урон ритуала выше на 50%."),
}
SEALS.update({key: pyro_seals.describe(*data) for key, data in pyro_seals.MARKS.items()})

ICONS = {
    "gp_draft": "tide", "gp_advance": "draw", "gp_crucible": "burn3", "gp_fan": "push",
    "gp_early": "first_light", "gp_edge": "wounded", "gp_rift": "vulnerable", "gp_lens": "mark3",
    "gp_brick": "brand", "gp_patience": "tlet",
}


def fits(c, key):
    main = c.base["main"]
    if key in pyro_seals.MARKS:
        return is_spell(c) and pyro_seals.fits(c, key)
    if key in ("gp_draft", "gp_lens"):
        return c.cid == "gp_sun"
    if key in ("gp_advance", "gp_patience"):
        return "balance" in main
    if key == "gp_rift":
        return c.cid == "gp_eruption"
    if key == "gp_crucible":
        return c.cid in CARDS and CARDS[c.cid]["cost"] >= 4
    if key == "gp_fan":
        base = CARDS.get(c.cid, c.base)
        return base["cost"] < 4 and base.get("alt", {}).get("do") == [op("heat", 1)]
    if key == "gp_early":
        return "threshold" in main
    if key == "gp_edge":
        return c.cid in CARDS and c.d["type"] == "attack"
    return key == "gp_brick" and c.cost < 3 and not c.d.get("token")


def decorate(c, keys):
    """Только локальные копии. Исходные определения нужны при снятии печати."""
    d = dict(c.base)
    main = d["main"] = dict(d["main"])
    if "gp_crucible" in keys:
        d["alt"] = fan(3)
    elif "gp_fan" in keys:
        d["alt"] = dict(d["alt"], do=[op("heat", 2)])
    if "gp_early" in keys:
        old = main["threshold"]
        main["threshold"] -= 1
        main["do"] = [note(o["text"].replace(f"{old}+", f"{old-1}+")) if o["op"] == "note" else o
                      for o in main["do"]]
    if "balance" in main:
        if "gp_advance" in keys:
            d["cost"] += 1
            main["balance"] -= 1
        if "gp_rift" in keys:
            main.update(shape="row", area_label=SHAPES["row"], impact=main["impact"] * 2)
        main["do"] = [note(ritual_text(main))]
    if "gp_lens" in keys:
        main.update(target="enemy", range=10, los=False, do=[op("damage", 36)])
    if "gp_draft" in keys:
        d.update(x_cost=True, cost=4)
        main["do"] = [note("Весь жар от 4. " + ("Одной цели 3 × " if "gp_lens" in keys else "Всем врагам ") +
                           "⌊1,5 × жар⌋ урона.")]
    c.base, c._d = d, None


GROUPS = (
    ("Перегрев", "Набери 10 жара до оплаты. Белое пламя ударит весь ряд сквозь блок. Выше 8 в конце хода теряешь здоровье.",
     "bellows white cloak blood steam wind limit", "early edge crucible fan", "cloak", "early"),
    ("Топка", "Сожги Угольный щит картой «Открыть топку». Получишь жар, защиту и усилишь Пепельное копьё до конца боя.",
     "furnace coal spear torch armor log squall", "brick fan edge crucible", "coal", "brick"),
    ("Ритуал", "Выбери три ряда для Извержения. Глубокий вдох и переворот помогут собрать 6 жара к началу следующего хода.",
     "eruption breath wave circle vortex meridian sky", "advance rift patience fan edge", "breath", "fan"),
)


def campaign():
    base = ("p_bolt", "p_bolt", "p_stride", "p_stride", "p_ward")
    lessons, marks, anchors = [], [], []
    for land, (theme, text, ids, seals, host, mark) in zip(SCHOOLS, GROUPS):
        cards = tuple("gp_" + k for k in ids.split())
        support = tuple(k for k in (
            "gp_sun", "gp_bellows", "gp_breath", "gp_cloak", "gp_furnace", "gp_torch",
            "gp_tl_make", "gp_tl_blight", "gp_tl_taste", "gp_tl_rite", "gp_tl_nothing", "gp_tl_cleanse",
            "gp_tl_vein", "gp_tl_promise", "gp_tl_feast", "gp_tl_pyre", "gp_tl_smelt", "gp_tl_armor",
            "gp_tl_blast", "gp_tl_brand", "gp_tl_emberstorm") if k not in cards)
        options = {
            "Перегрев": "insulate firepath firepool wildfire inhale firewind detonate chime_7 chime_9 "
                        "chime_6 cadence reverse",
            "Топка": "salvage rekindle waste chime_25 chime_10 chime_11 core plate temper living_forge "
                     "chime_19 chime_20 chime_21",
            "Ритуал": "gate mouth migrate release confluence ember ash call_draft hybrid chime_16",
        }[theme]
        support += tuple("gp_" + k for k in options.split())
        lessons.append(replace(land, theme=theme, lesson=text, starter=base + cards[:5],
                               opening=(*cards[:3], "p_stride", "p_ward"), cards=cards,
                               support=support, neutral=(), seals=tuple("gp_" + k for k in seals.split()) +
                               ("gp_draft", "gp_lens")))
        marks.append(("gp_" + host, "gp_" + mark))
        anchors.append(cards[0])
    free = replace(FREE, starter=base + FREE.starter[5:],
                   opening=("p_stride", "p_bolt", "n_czn_precision", "n_czn_rally", "p_ward"))
    return (*lessons, free), tuple(marks), tuple(anchors)
