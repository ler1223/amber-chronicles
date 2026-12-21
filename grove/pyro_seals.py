"""Печати прямых атак. Все условия вычисляются до оплаты."""
from .pyro_hand import EMBER, DRAFT, ASH


CONDITIONS = {
    "weight": "за Вес (до 12)",
    "heavy": "Вес ≥7",
    "pair": "равные цены двух старших карт",
    "top": "за цену старшей карты (до 8)",
    "massive": "Вес ≥10",
    "uneven": "разница цен двух старших карт ≥4",
    "second": "за цену второй карты (до 6)",
    "armor": "за каждые 2 щита (до 12)",
    "ten": "щит ≥10",
    "twenty": "щит ≥20",
    "bare": "нет щита",
    "armed": "есть шипы",
    "first": "первая",
    "two": "вторая",
    "last": "Финал",
    "rank": "за ранг старшего духа",
    "ember": "есть Уголь",
    "draft": "есть Тяга",
    "ash": "есть Пепел",
    "kinds": "за вид духа",
    "trio": "три вида духов",
    "elder": "дух III+",
    "ascended": "дух IV+",
    "hot": "жар ≥9",
    "exact": "жар ровно 8",
    "excess": "за жар сверх 8",
    "low": "жар ≤4",
    "full": "жар 12+",
    "flames": "за горящую клетку (до 5)",
    "music": "за запись Ритма",
    "hybrid": "в руке гибридный Дух",
    "forged": "карту закалили за щит",
    "ashes": "в изгнании есть Тлен",
    "spent": "за сожжённую Топкой карту (до 5)",
    "waiting": "готовится ритуал",
    "joined": "слияние II+ или алхимический гибрид",
    "large": "цена ≥6",
}

EFFECTS = {
    "power": "урона",
    "pull": "притяжения",
    "pierce": "пробить блок",
    "guard": "защиты",
    "burn": "Горения",
    "vuln": "Уязвимости",
    "weak": "Слабости",
    "root": "обездвижить на ход",
    "push": "толчка",
    "fort": "сохранить половину щита",
    "thorns": "шипов",
}

MARKS = {
    "gp_weight_power": (2, "Противовес", "weight", "power", 1),
    "gp_heavy_pull": (2, "Гравитация", "heavy", "pull", 3),
    "gp_pair_pierce": (2, "Двойное дно", "pair", "pierce", 0),
    "gp_mark_top_guard": (1, "Перевес", "top", "guard", 2),
    "gp_heavy_burn": (2, "Свинцовый дождь", "heavy", "burn", 5),
    "gp_massive_vuln": (3, "Слом опоры", "massive", "vuln", 2),
    "gp_pair_weak": (2, "Груз на сердце", "pair", "weak", 2),
    "gp_massive_root": (3, "Цепи шахты", "massive", "root", 1),
    "gp_uneven_push": (3, "Волна звука", "music", "push", 1),
    "gp_heavy_fort": (3, "Каменная кожа", "heavy", "fort", 1),
    "gp_second_power": (4, "Драгоценная ноша", "second", "power", 3),
    "gp_armor_power": (2, "Зазубрины", "armor", "power", 1),
    "gp_ten_pierce": (2, "Забрало", "ten", "pierce", 0),
    "gp_ten_push": (2, "Пружина", "ten", "push", 2),
    "gp_twenty_root": (1, "Крепостной ров", "twenty", "root", 1),
    "gp_ten_burn": (2, "Стена огня", "ten", "burn", 5),
    "gp_ten_thorns": (3, "Бронзовый ёж", "ten", "thorns", 6),
    "gp_bare_guard": (2, "Наголенники", "bare", "guard", 7),
    "gp_twenty_fort": (3, "Печная кладка", "twenty", "fort", 1),
    "gp_twenty_vuln": (3, "Клин", "twenty", "vuln", 2),
    "gp_armed_pull": (3, "Колючая проволока", "armed", "pull", 2),
    "gp_bare_weak": (4, "Раскол брони", "bare", "weak", 1),
    "gp_first_power": (2, "Рассвет", "first", "power", 6),
    "gp_first_burn": (2, "Полуденный зной", "first", "burn", 4),
    "gp_first_weak": (2, "Белая тишина", "first", "weak", 1),
    "gp_first_pierce": (1, "Прямая наводка", "first", "pierce", 0),
    "gp_mark_first_guard": (2, "Первые искры", "first", "guard", 6),
    "gp_two_power": (3, "Второй звон", "two", "power", 8),
    "gp_two_push": (2, "Порыв ветра", "two", "push", 3),
    "gp_two_root": (3, "Закрытый занавес", "two", "root", 1),
    "gp_two_fort": (3, "До заката", "two", "fort", 1),
    "gp_last_vuln": (3, "Финальный акцент", "last", "vuln", 2),
    "gp_last_guard": (4, "После боя", "last", "guard", 12),
    "gp_rank_power": (2, "Пламя предков", "rank", "power", 4),
    "gp_ember_burn": (2, "Тихий уголь", "ember", "burn", 5),
    "gp_draft_pull": (2, "Шёпот тяги", "draft", "pull", 3),
    "gp_ash_guard": (1, "Серый покров", "ash", "guard", 7),
    "gp_kinds_guard": (2, "Семейный очаг", "kinds", "guard", 4),
    "gp_trio_power": (3, "Песнь троих", "trio", "power", 16),
    "gp_trio_root": (2, "Оковы духов", "trio", "root", 1),
    "gp_elder_pierce": (3, "Бестелесность", "elder", "pierce", 0),
    "gp_elder_vuln": (3, "Узы стихий", "hybrid", "vuln", 2),
    "gp_elder_fort": (3, "Колыбель", "elder", "fort", 1),
    "gp_ascended_power": (4, "Проводник душ", "ascended", "power", 25),
    "gp_hot_pierce": (2, "Подземный огонь", "hot", "pierce", 0),
    "gp_exact_power": (2, "Красная черта", "exact", "power", 11),
    "gp_excess_power": (2, "Избыток", "excess", "power", 4),
    "gp_low_guard": (1, "Холодная зола", "low", "guard", 9),
    "gp_low_pull": (2, "Нижняя тяга", "low", "pull", 2),
    "gp_exact_weak": (3, "Зола", "ashes", "weak", 2),
    "gp_hot_push": (2, "Гром из жерла", "hot", "push", 3),
    "gp_full_root": (3, "Огненная клетка", "full", "root", 1),
    "gp_spent_power": (3, "Жертвенник", "spent", "power", 3),
    "gp_spent_burn": (3, "Чёрный след", "spent", "burn", 2),
    "gp_spent_guard": (4, "Топочный заслон", "spent", "guard", 3),
    "gp_waiting_power": (2, "Искры", "flames", "power", 3),
    "gp_waiting_guard": (2, "Клятва хранителя", "waiting", "guard", 8),
    "gp_waiting_root": (2, "Круг соли", "waiting", "root", 1),
    "gp_waiting_vuln": (1, "Провал", "waiting", "vuln", 1),
    "gp_joined_power": (2, "Литой шип", "joined", "power", 8),
    "gp_joined_fort": (3, "Неразрывность", "joined", "fort", 1),
    "gp_joined_pierce": (2, "Полировка", "joined", "pierce", 0),
    "gp_joined_guard": (3, "Сварной шов", "joined", "guard", 8),
    "gp_large_burn": (3, "Остаточный жар", "large", "burn", 6),
    "gp_large_weak": (3, "Чеканка", "forged", "weak", 3),
    "gp_large_vuln": (4, "Венец кузни", "large", "vuln", 2),
}


def describe(tier, name, condition, effect, n):
    bonus = "" if effect in ("root", "fort", "pierce") else f"+{n} "
    return tier, name, f"Прямая атака · {CONDITIONS[condition]} → {bonus}{EFFECTS[effect]}."


def fits(c, key):
    main = c.base["main"]
    if not any(o["op"] in ("damage", "all_foes") for o in main["do"]) and c.cid != "gp_sun":
        return False
    condition = MARKS[key][2]
    if condition == "last":
        return "finale" in c.base.get("rules", ())
    if condition == "joined":
        return c.base.get("alloy") or c.base.get("pyro_fusion", False)
    return condition != "large" or c.cost >= 6


def bonuses(b, c, h):
    marks = [MARKS[m["key"]] for m in b.journey.slots(c) if m["key"] in MARKS]
    if not marks:
        return {}
    kinds = h.kinds
    factors = {
        "flames": min(5, len(b.forge.burning())),
        "music": len(b.forge.records),
        "hybrid": any("_" in s.cid[len("t_spirit_"):] for s in h.spirits),
        "forged": c.uid in b.forge.discount,
        "ashes": any(v.cid in ("t_tlen", "t_tlen_ember") for v in b.exhaust),
        "weight": h.weight, "heavy": h.weight >= 7, "pair": h.equal, "top": min(8, h.top),
        "massive": h.weight >= 10, "uneven": len(h.expensive) == 2 and h.top - h.second >= 4,
        "second": min(6, h.second), "armor": min(12, h.shield // 2), "ten": h.shield >= 10,
        "twenty": h.shield >= 20, "bare": not h.shield, "armed": h.thorns > 0,
        "first": h.played == 0, "two": h.played == 1, "last": "finale" in c.base.get("rules", ()),
        "rank": h.rank, "ember": EMBER in kinds, "draft": DRAFT in kinds, "ash": ASH in kinds,
        "kinds": len(kinds), "trio": len(kinds) == 3, "elder": h.rank >= 3, "ascended": h.rank >= 4,
        "hot": h.heat >= 9, "exact": h.heat == 8, "excess": max(0, h.heat - 8), "low": h.heat <= 4,
        "full": h.heat >= 12, "spent": min(h.spent, 5), "waiting": h.waiting,
        "joined": c.rank >= 2 or c.base.get("pyro_fusion", False), "large": c.cost >= 6,
    }
    result = {}
    for _, _, condition, effect, n in marks:
        factor = factors[condition]
        if factor:
            result[effect] = result.get(effect, 0) + max(1, n) * factor
    return result
