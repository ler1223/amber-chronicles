"""Карты, колода и забег «Спуска»: данные (data/deck/), текст карты по её операциям, прозрения."""
import copy
import json
import os
import random
import re
from collections import Counter

from . import card_seals
from . import focus as focus_mod
from . import milestones

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "deck")
BALLISTA_HP = 12
BALLISTA_CHARGES = 10
BALLISTA_CARD = "h_ballista"
BALLISTA_COMMANDS = ("h_ballista_load", "h_ballista_fire")
HAND_COPY_CARD = "n_hand_copy"
SPIRIT_ROMAN = ("I", "II", "III")
CHAPTERS_PER_RUN = 3
BALLISTA_DAMAGE_BUFFS = {"strength", "strength_x2", "ranged_bonus", "focus", "empower", "double_next", "double_attacks"}
FIELD_STANCES = {
    "ready": ("Боевая стойка", "Первое получение защиты за ход даёт ещё 2.", (235, 198, 126)),
    "knight": ("Стойка коня", "Добровольное движение становится прыжком на две клетки по одной оси и на одну "
               "по другой. Первый прыжок за ход даёт 3 защиты.", (165, 211, 255)),
    "guard": ("Глухая оборона", "Получаемая защита ×1.5, с округлением вверх. Карты атаки недоступны.",
              (138, 191, 245)),
}
STANCE_SWITCH = "Тот же приём выводит из стойки. Другая стойка сменяет текущую."


def ballista_buff_op(op):
    kind = op.get("op")
    return kind in BALLISTA_DAMAGE_BUFFS and (kind != "empower" or tag_id(op.get("tag")) == "shot")


def can_buff_ballista(use):
    if use.get("target") != "self" or use.get("no_ballista"):
        return False
    groups = [use, use.get("power") or {}, *use.get("if", [])]
    return any(ballista_buff_op(op) for group in groups for op in group.get("do", []))


def card_ranks(d):
    return d.get("ranks") or d.get("spirit_ranks") or ()


_RULES_CACHE = {}


def card_rules(d):
    """Правила карты. Словарь карты неизменяем, поэтому результат кэшируется по id."""
    hit = _RULES_CACHE.get(id(d))
    if hit is not None and hit[0] is d:
        return hit[1]
    rules = set(d.get("rules", ()))
    rules.update(rule for rule in ("retain", "exhaust", "unique") if d.get(rule))
    if d.get("deck_unique"):
        rules.add("unique")
    if d.get("spirit_ranks"):
        rules.add("merge")
    out = frozenset(rules)
    if len(_RULES_CACHE) >= 1024:
        _RULES_CACHE.clear()
    _RULES_CACHE[id(d)] = (d, out)
    return out


def exhaust_limit(rules):
    """Через сколько основных розыгрышей карта изгоняется: None, 1, 2, 3…"""
    limit = None
    for rule in rules:
        if rule == "exhaust":
            limit = max(limit or 0, 1)
        elif rule.startswith("exhaust_"):
            try:
                limit = max(limit or 0, int(rule.split("_", 1)[1]))
            except ValueError:
                pass
    return limit


def card_reactions(d, event):
    declared = d.get("reactions", {})
    if event in declared:
        return tuple(declared[event])
    if event == "retained":
        return tuple(d.get("retain_do", ()))
    if event == "hand_turn_end" and d.get("grow_end"):
        return ({"op": "temper_card", "n": int(d["grow_end"].get("n", 1))},)
    return ()


def boss_rush_fights(data):
    """Все стражи глав по порядку — для испытания «Boss rush»."""
    out = []
    for chapter in data["enemies"].get("chapters") or []:
        for floor in chapter.get("floors") or []:
            for pool in (floor.get("pools") or {}).get("boss") or []:
                enemies = list(pool.get("enemies") or [])
                if not enemies:
                    continue
                maps = pool.get("maps") or []
                out.append({"name": pool["name"], "map": maps[0] if maps else None, "enemies": enemies,
                            "boss": True, "elite": False, "env": dict(pool.get("env") or {}),
                            "chapter": chapter.get("name", ""), "floor": floor.get("name", "")})
    return out


def load():
    out = {}
    for name in ("cards", "enemies", "heroes", "gods", "relics"):
        with open(os.path.join(DATA_DIR, f"{name}.json"), encoding="utf-8") as f:
            out[name] = json.load(f)
    ill = os.path.join(os.path.dirname(DATA_DIR), "..", "assets", "illustrations", "hd")
    have = set(os.listdir(ill)) if os.path.isdir(ill) else set()
    for cid, d in out["cards"]["cards"].items():          # своя иллюстрация карты (DC6) — вместо фрагмента события
        if f"card_{cid}.png" in have:
            d["ill"] = [f"card_{cid}", 0.5, 0.5, 1.0]
        if card_ranks(d):
            rank_art = [f"card_{cid}_{rank.lower()}" for rank in SPIRIT_ROMAN]
            d["spirit_ill"] = {i: [name, 0.5, 0.5, 1.0] for i, name in enumerate(rank_art, 1)
                               if f"{name}.png" in have}
    return out


# ---------- текст карты ----------

def _op_text(op):
    t = op["op"]
    n = op.get("n")
    if t == "counter" and op.get("fae_spent_div"):
        return f"контратака +1 за каждые {op['fae_spent_div']} сожжённые феи"
    if t in ("temper_card", "temper_spirit", "temper_hand", "mult_hand", "hits_hand", "discount_hand",
             "next_fire_damage", "card_damage_buff", "reduce_burn", "spirit_ignite") or (
            t == "pull" and op.get("burn_on_move")):
        return plain(_op_phrase(op)).rstrip(".")
    return {
        "damage": lambda: (f"{n} урона" + (f" ×{op['hits']} раза" if op.get("hits", 1) > 1 else "")
                           + ("; потратить весь Заряд: +1 удар за каждый" if op.get("charge_hits") else "")),
        "block": lambda: f"{n} защиты",
        "push": lambda: f"толчок {n}",
        "pull": lambda: f"притянуть {n}",
        "burn": lambda: f"горение {n}",
        "poison": lambda: f"яд {n}",
        "frost": lambda: f"мороз {n}",
        "wet": lambda: "мокрый",
        "weak": lambda: f"слабость {n}",
        "vulnerable": lambda: f"уязвимость {n}",
        "stun": lambda: "оглушение",
        "mark": lambda: f"метка {n}",
        "hunt": lambda: f"преследование {n}",
        "draw": lambda: f"+{n} карта" if n == 1 else f"+{n} карты",
        "energy": lambda: f"+{n} энергия",
        "resource": lambda: f"+{n} энергия или жар",
        "heal": lambda: f"лечение {n}",
        "lose_hp": lambda: f"потерять {n} HP",
        "strength": lambda: f"+{n} мощи",
        "bleed": lambda: f"кровотечение {n}",
        "fracture": lambda: f"Надлом {n}",
        "clear_fracture": lambda: "потратить Надлом",
        "clear_evasion": lambda: "потратить Уворот",
        "evasion": lambda: f"Уворот {n}",
        "spend_momentum": lambda: f"потратить до {n} Разгона: +{op.get('strength', 1)} Мощи за каждый",
        "tlen_exhaust": lambda: op.get("text") or "изгнать весь «Тлен»",
        "tlen_discard": lambda: f"сбросить {n} «Тлен»",
        "repeat_rhythm": lambda: "повторить последнюю [Ритм]-атаку",
        "rhythm_repeat": lambda: "следующая [Ритм]-карта повторяется",
        "rhythm_discount": lambda: "следующая [Ритм]-карта стоит 0",
        "rhythm_return": lambda: "вернуть последнюю [Ритм]-карту из сброса; она стоит 0",
        "counter": lambda: f"контратака {n}",
        "block_double": lambda: f"защита ×2 при {op.get('min', 8)}+, иначе {n} защиты",
        "grow_random_plant": lambda: "случайное растение растёт на 1",
        "grow_all_plants": lambda: f"все растения растут на {n or 1}",
        "plant_buff": lambda: f"растение получает +{op.get('growth', 0)} роста, +{op.get('hp', 0)} HP и +{op.get('damage', 0)} урона",
        "beast_buff": lambda: "звери усиливаются",
        "pollen_cloud": lambda: f"пыльцевое облако на {n or 2} хода",
        "weak_nearest": lambda: f"ближайшему врагу слабость {n}",
        "sleep_weak": lambda: f"после сна слабость {n}",
        "all_foes": lambda: "всем врагам: " + ", ".join(_op_text(o) for o in op["do"]),
        "damage_rooted": lambda: f"{n} урона всем врагам под корнями",
        "garden_aoe": lambda: f"{n} урона врагам рядом с растениями и зверями",
        "soul_link": lambda: f"связать с ближайшим врагом на {n or 2} хода",
        "kill_echo": lambda: f"если цель погибла: {n} урона ближайшему другому врагу",
        "copy_hand": lambda: "копия другой карты из руки до конца боя",
        "burn_card": lambda: f"изгнать {n} карт из руки",
        "strength_x2": lambda: "мощь ×2",
        "next_block": lambda: "следующая карта защиты даёт вдвое больше" if n == 1 else
                              f"следующие {n} карты защиты дают вдвое больше",
        "chain": lambda: f"молния {n} перескакивает",
        "body_slam": lambda: (f"урон = {n} + защита (до {op['shield_cap']} защиты)" if "shield_cap" in op
                              else f"урон = ваша защита + {n}" if n else "урон = вашей защите"),
        "collide_x2": lambda: "столкновения ×2 в этот ход",
        "silver": lambda: f"получить {n} Вуали",
        "spend_silver": lambda: f"потратить {n} Вуали",
        "charge": lambda: f"получить {n} Заряда",
        "spend_charge": lambda: (f"потратить до {n} Заряда: +{op.get('strength', 1)} Мощи за каждый"
                                 if op.get("strength") else f"потратить {n} Заряда"),
        "clear_charge": lambda: "потратить весь Заряд",
        "strip_shield": lambda: f"снять {n} защиты",
        "bleed_spread": lambda: f"разнести кровотечение {n} на врагов рядом",
        "free_order": lambda: "следующая карта выполнит Приказ",
        "spike_charge": lambda: "первый удар вплотную даёт 1 Заряд",
        "aoe_target": lambda: f"врагам в {op.get('r', 1)} кл. от цели: " + ", ".join(_op_text(o) for o in op["do"]),
        "counter_aoe": lambda: f"контратака бьёт врагов рядом с целью и накладывает уязвимость {n}",
        "counter_fracture": lambda: f"контратака накладывает Надлом {n}",
        "thorns": lambda: f"шипы {n} (в ответ на удар)",
        "cleanse": lambda: "снять слабость и уязвимость",
        "fort": lambda: "оборона: половина защиты останется",
        "rage": lambda: "каждый ход +1 энергия и −2 HP",
        "aoe_adjacent": lambda: "все соседние враги: " + ", ".join(_op_text(o) for o in op["do"]),
        "aoe_radius": lambda: f"враги в {op['r']} кл.: " + ", ".join(_op_text(o) for o in op["do"]),
        "bind": lambda: f"Путы {n}",
        "clear_bind": lambda: "потратить Путы",
        "fetch_card": lambda: f"вернуть «{op.get('name', 'карту')}»",
        "temper_named": lambda: f"«{op.get('name', 'карта')}»: +{n} урона",
    }.get(t, lambda: t)()


def use_text(u):
    """Текст одного применения карты: цель + операции."""
    ops = ", ".join(_op_text(o) for o in u.get("do", []))
    t = u["target"]
    if t == "enemy":
        where = "рядом" if u.get("range", 1) <= 1 else f"до {u['range']} кл." + (", по обзору" if u.get("los") else "")
        return f"{ops} ({where})" if ops else where
    if t == "reach":
        r = u.get("reach", 1)
        return f"подойти до {r} кл. к врагу: {ops}"
    if t == "cell_step":
        return f"шаг {u.get('step', 1)}" + (f" (максимум {u['step_max']})" if u.get("step_max") else "") + \
            (f", {ops}" if ops else "")
    if t == "cell_dash":
        return f"рывок по прямой до {u.get('dash', 1)}" + (f", {ops}" if ops else "")
    return ops or "—"


# ---------- текст карты с разметкой (лицо карты, журнал боя) ----------

def _n(v):
    return "{" + str(v) + "}"


def _dmg(v):
    """Число урона с учётом текущих баффов: на лице карты — зелёным."""
    return "@{" + str(v) + "}"


def _signed(v):
    return ("+" if v > 0 else "−") + str(abs(v))


def _fae_tok(v):
    """Значок фей в тексте: ^+2 — прибавка, ^-1 — трата; рисуется иконкой."""
    return "^" + (f"+{v}" if v >= 0 else str(v))


def _low(s):
    """Первая буква (после разметки *, ~) — строчная; остальное как есть."""
    for i, ch in enumerate(s):
        if ch.isalpha():
            return s[:i] + ch.lower() + s[i + 1:]
        if ch == "{":
            return s
    return s


def _hits_word(n):
    n = int(n)
    if n % 10 == 1 and n % 100 != 11:
        return "удар"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "удара"
    return "ударов"


def _op_phrase(op, dmg=None):
    t = op["op"]
    n = op.get("n")
    hit_override = None
    if isinstance(dmg, tuple) and len(dmg) == 2:
        dmg, hit_override = dmg
    pct = op.get("_pct")
    if pct is not None and t in STAT_DAMAGE_OPS | {"block", "heal"}:
        n = f"{int(round(pct))}%"
    if op.get("text") and t != "tlen_exhaust":
        return op["text"] if op["text"].endswith(".") else op["text"] + "."
    if t == "fracture":
        return f"Наложить *Надлом* {_n(n)}."
    if t == "clear_fracture":
        return "Потратить весь *Надлом*."
    if t == "spend_momentum":
        return f"Потратить до {_n(n)} *Разгона*: {_n('+' + str(op.get('strength', 1)))} *Мощи* за каждый."
    if t == "tlen_exhaust":
        s = op.get("text") or "изгнать весь «Тлен»"
        s = s[:1].upper() + s[1:]
        return s + ("" if s.endswith(".") else ".")
    if t == "tlen_discard":
        s = f"Сбросить до {_n(n)} «Тлен»" if op.get("do") else f"Сбросить {_n(n)} «Тлен»"
        if op.get("do"):
            s += ": " + _low(" ".join(_op_phrase(o) for o in op["do"]))
        return s.rstrip(".") + "."
    if t == "repeat_rhythm":
        return "Повторить последнюю [Ритм]-атаку."
    if t == "rhythm_repeat":
        return "Следующая [Ритм]-карта повторяется."
    if t == "rhythm_discount":
        return "Следующая [Ритм]-карта стоит 0."
    if t == "rhythm_return":
        return "Вернуть последнюю [Ритм]-карту из сброса; она стоит 0."
    if t == "body_slam":
        if "shield_cap" in op:
            if n:
                return f"Урон = {_n(n)} + *защита* (до {op['shield_cap']} защиты)."
            return f"Нанести урон, равный вашей *защите* (до {op['shield_cap']} защиты)."
        if n:
            if dmg is not None:
                return f"Нанести {_dmg(dmg)} урона (*защита* + {_n(n)})."
            return f"Нанести урон в размере вашей *защиты* + {_n(n)}."
        if dmg is not None:
            return f"Нанести {_dmg(dmg)} урона, равного вашей *защите*."
        return "Нанести урон, равный вашей *защите*."
    if t == "stance":
        name, effect, _ = FIELD_STANCES[op["id"]]
        return f"*{name}*. {effect} Повтор карты снимает стойку."
    if t == "ballista_place":
        return (f"Поставить *баллисту* с {_n(op.get('hp', BALLISTA_HP))} прочности."
                + (f" Начальный заряд {_n(op['charge'])}." if op.get("charge") else "")
                + " Положить зарядку и залп наверх колоды.")
    if t == "ballista_load":
        return f"При выборе *баллисты* дать ей {_n(n)} заряда."
    if t == "ballista_fire":
        return (f"*Баллиста* стреляет по первому врагу на линии. {_n(n or 5)} урона, ещё "
                f"{_n(op.get('per_charge', 3))} за каждый заряд сверх первого. Тратит все заряды.")
    if t == "copy_hand":
        return "Превратиться в *копию* другой карты из руки до конца боя."
    if t == "trigger_retain":
        return ("Дважды активировать эффект *сохранения* выбранной карты." if n == 2
                else "Активировать эффект *сохранения* выбранных карт.")
    if t == "grant_retain":
        return ("Дать выбранным картам *сохранение* до конца хода."
                + (f" Если карта сохранится, её первый розыгрыш в следующем ходу дешевле на {_n(n)}." if n else ""))
    if t == "retain_rewards":
        rewards = []
        if n:
            rewards.append(f"{_n('+' + str(n))} урона к первой огненной атаке следующего хода")
        if op.get("block"):
            rewards.append(f"{_n(op['block'])} защиты перед ходом врагов")
        return "За каждую карту, сохранённую в конце хода: " + " и ".join(rewards) + "."
    if t == "create_retain":
        return (f"*Создать* {_n(n)} случайную карту с *Сохранением*. Карты с рангами создаются на I ранге. "
                "У Пиромантки созданные карты за энергию стоят столько же *жара*.")
    if t in ("temper_card", "temper_spirit"):
        return f"Урон этой карты {_n('+' + str(n))} до конца боя."
    if t == "temper_hand":
        when = "до розыгрыша" if op.get("until") == "play" else "до конца боя"
        return f"Выбранной карте: {_n('+' + str(n))} урона {when}."
    if t == "mult_hand":
        when = "до розыгрыша" if op.get("until") == "play" else "до конца боя"
        return f"Выбранной карте: {_n('+' + str(n))}% урона {when}."
    if t == "hits_hand":
        when = "до конца боя" if op.get("until") == "battle" else "до розыгрыша"
        return f"Выбранной карте: {_n('+' + str(n))} {_hits_word(n)} {when}."
    if t == "discount_hand":
        return f"Выбранная карта стоит на {_n(n)} меньше до розыгрыша."
    if t == "next_fire_damage":
        return f"Первая атака [Огонь] в следующий ход получает {_n('+' + str(n))} к урону."
    if t == "card_damage_buff":
        kind = "атака" if op.get("type") == "attack" else "карта"
        tag = f" [{tag_label(op['tag'])}]" if op.get("tag") else ""
        delay = op.get("delay", 1)
        when = "в этот ход" if delay == 0 else "в следующий ход" if delay == 1 else f"через {delay} хода"
        return f"Первая {kind}{tag} {when} получает {_n('+' + str(n))} к урону."
    if t == "reduce_burn":
        return f"Снять {_n(n)} *горения* с героя."
    if t == "spirit_ignite":
        return ("*Поджечь* клетку цели и четыре соседние по сторонам."
                if n else "*Поджечь* клетку цели.")
    if t == "pull" and op.get("burn_on_move"):
        return f"*Притянуть* {_n(n)}. При сдвиге наложить {_n(op['burn_on_move'])} *горения*."
    if t == "trap" and op.get("spikes"):
        return f"Линия до 3 клеток. На входе {_n(n)} урона и 2 Кровотечения. Не останавливает."
    if t == "trap" and op.get("pit"):
        return f"*Капкан* на {_n(n)} урона. Притягивает врагов с расстояния 2 на клетку."
    if t == "note":
        return op.get("text", "")
    if t == "plant":
        grow = op.get("grow_text")
        s = "Семя" + (f" (рост {_n(grow)})" if grow else "") + "."
        bonus = op.get("bonus") or {}
        bits = []
        if bonus.get("damage"):
            bits.append(f"{_n(bonus['damage'])} урона")
        if bonus.get("root"):
            bits.append(f"корни {_n(bonus['root'])}")
        if bonus.get("root_all"):
            bits.append("корни всем рядом")
        if bonus.get("poison"):
            bits.append(f"яд {_n(bonus['poison'])}")
        if bonus.get("block"):
            bits.append(f"{_n(bonus['block'])} защиты")
        if bonus.get("heal"):
            bits.append(f"лечение {_n(bonus['heal'])}")
        if bonus.get("fae"):
            bits.append(f"^{int(bonus['fae']):+d}")
        if bonus.get("energy"):
            bits.append(f"{_n(bonus['energy'])} энергия")
        if bonus.get("draw"):
            bits.append(f"{_n(bonus['draw'])} карта")
        if bonus.get("grow_all"):
            bits.append(f"все растения растут на {_n(bonus['grow_all'])}")
        if bits:
            s += " При созревании дополнительно: " + ", ".join(bits) + "."
        return s
    if t == "beast":
        s = "Зверь."
        stats = op.get("stats") or {}
        bits = []
        if stats.get("hp"):
            bits.append(f"{_n('+' + str(stats['hp']))} HP")
        if stats.get("dmg"):
            bits.append(f"{_n('+' + str(stats['dmg']))} урона")
        if stats.get("draw"):
            bits.append(f"{_n('+' + str(stats['draw']))} карта")
        if stats.get("block"):
            bits.append(f"{_n('+' + str(stats['block']))} защиты")
        if stats.get("energy"):
            bits.append(f"{_n('+' + str(stats['energy']))} энергия")
        if stats.get("step"):
            bits.append(f"{_n('+' + str(stats['step']))} шаг")
        if stats.get("poison"):
            bits.append(f"{_n('+' + str(stats['poison']))} яда")
        if stats.get("root_all"):
            bits.append("корни всем рядом")
        if bits:
            s += " Усиление: " + ", ".join(bits) + "."
        return s
    if t == "attach":
        s = "Прикрепить к карте в руке."
        bonus = op.get("bonus") or {}
        bits = []
        for key, word in (("fae", "фея"), ("block", "защиты"), ("heal", "лечение"), ("draw", "карта"),
                          ("energy", "энергия"), ("damage", "урона"), ("root", "корни"),
                          ("poison", "яд"), ("weak", "слабость"), ("vulnerable", "уязвимость"),
                          ("counter", "контратака"), ("thorns", "шипы")):
            if bonus.get(key):
                bits.append(f"^{int(bonus[key]):+d}" if key == "fae" else f"{_n(bonus[key])} {word}")
        if bonus.get("power_pct"):
            bits.append(f"урон карты {_n('+' + str(bonus['power_pct']))}%")
        if bits:
            s += " Хозяин получает: " + ", ".join(bits) + "."
        burst = op.get("burst") or {}
        if burst.get("ops"):
            s += " Сгорание: " + _low(" ".join(_op_phrase(o).rstrip(".") for o in burst["ops"])) + "."
        return s
    if t == "fae_ring":
        s = f"Кольцо на {_n(n or 3)} хода."
        if op.get("bank"):
            s += " Копит +2 феи за ход и отдаёт всё при исчезновении."
        if op.get("draw"):
            s += " В начале хода в кольце: +2 феи и карта."
        if op.get("grow"):
            s += f" В начале хода в кольце: +{_n(op.get('gain', 2))} феи; растения и звери в кольце растут на 1."
        if op.get("attack"):
            s += f" Пока вы в кольце, атаки получают {_n('+' + str(op['attack']))}."
        if op.get("weak"):
            s += f" В начале хода враги в кольце получают слабость {_n(op['weak'])}."
        return s
    if t == "wind_zone":
        return f"*Ветер*: зона на {_n(n or 2)} хода — выстрелы по вам в ней вполсилы."
    if t == "ricochet":
        return f"*Отскок*: другой враг в {_n(op.get('r', 3))} кл. получает {_n(n)} урона."
    if t == "splash":
        return f"Врагам рядом с целью: {_n(n)} урона."
    if t == "evasion":
        if n == 1:
            return "Следующая атака по вам промахивается."
        if n == 2:
            return "Следующие 2 атаки по вам промахиваются."
        return f"Следующие {_n(n)} атак по вам промахиваются."
    if t == "clear_evasion":
        return "Потратить *Уворот*."
    if t == "blueprint":
        return "Части — в колоду и сброс."
    if t == "execute_below":
        return f"*Казнь*: цель ниже {_n(n)}% HP погибает."
    if t == "discard_hand":
        return "Сбросить выбранную карту."
    if t == "damage_nearest":
        return f"Нанести {_n(n)} урона ближайшему врагу."
    if t in ("aoe_target", "aoe_center"):
        return f"Врагам в {_n(op.get('r', 1))} кл.: " + _low(" ".join(_op_phrase(o) for o in op["do"]))
    if t == "all_foes":
        return "Всем врагам: " + _low(" ".join(_op_phrase(o) for o in op["do"]))
    if t == "sleep_weak":
        return f"После сна: *слабость* {_n(n)}."
    if t == "damage_rooted":
        return (f"Всем врагам под *корнями*: {_n(n)} урона"
                + (f", {_n('+' + str(op['per'].get('k', 1)))} за фею" if op.get("per") else "") + ".")
    if t == "garden_aoe":
        return f"Врагам рядом с растениями и зверями: {_n(n)} урона."
    if t == "soul_link":
        return (f"Связать с ближайшим врагом на {_n(n or 2)} хода: половина урона по цели "
                "переходит связанному.")
    if t == "kill_echo":
        return f"Если цель погибла: {_n(n)} урона ближайшему другому врагу."
    if op.get("per") and t == "heal" and not n and op["per"].get("what") == "fae":
        return (f"Восстановить {_n(op['per'].get('k', 1))} HP "
                f"за каждые {_n(op['per'].get('div', 1))} фей.")
    if op.get("per"):                                       # «за каждую…»
        per = op["per"]
        if t == "pull":
            return f"*Притянуть* на {_n(n)}, ещё {_n(per.get('k', 1))} {per_text(per)}."
        if t != "fae" and per.get("what") != "fae":
            word = {"damage": "урона", "block": "*защиты*", "bleed": "*кровотечения*", "burn": "*горения*",
                    "poison": "*яда*", "mark": "*метки*", "heal": "*лечения*",
                    "counter": "*контратаки*"}.get(t, t)
            verb = {"damage": "Нанести", "block": "Получить", "heal": "Восстановить",
                    "counter": "Получить"}.get(t, "Наложить")
            shown = _dmg(dmg) if t == "damage" and dmg is not None else _n(n)
            head = f"{verb} {shown} {word}" if n else ""
            k = per.get("k", 1)
            add = _n('+' + str(k) if k >= 0 else str(k))
            tail = (f"{head}: {add} {per_text(per)}." if head else
                    f"{per_text(per)[:1].upper() + per_text(per)[1:]}: {add} {word}.")
            if op.get("min") is not None:
                tail = tail[:-1] + f" (минимум {_n(op['min'])})."
            return tail
        word = {"damage": "урона", "block": "защиты", "bleed": "кровотечения", "burn": "горения",
                "poison": "яда", "mark": "метки", "heal": "лечения", "counter": "контратаки",
                "fae": "фея"}.get(t, t)
        verb = {"damage": "Нанести", "block": "Получить", "heal": "Восстановить", "counter": "Получить",
                "fae": "Получить"}.get(t, "Наложить")
        shown = _dmg(dmg) if t == "damage" and dmg is not None else (f"^{n:+d}" if t == "fae" else _n(n))
        head = (f"{verb} {shown} {word}" if t != "fae" else f"{verb} {shown}") if n else ""
        k = per.get("k", 1)
        if t == "fae":
            add = "^" + (f"+{k}" if k >= 0 else str(k))
        else:
            add = _n(f"+{k}" if k >= 0 else str(k))
        tail_word = "" if t == "fae" else word
        if t == "fae" and per.get("what") != "fae":
            head_per = per_text(per)
            head_per = head_per[:1].upper() + head_per[1:]
        else:
            head_per = f"За каждые {_n(per['div'])} фей" if per.get("div") else "За фею"
        tail = head_per + f": {add}" + (f" {tail_word}" if tail_word else "") + "."
        if op.get("min") is not None:
            tail = tail[:-1] + f" (минимум {_n(op['min'])})."
        return f"{head}. {tail}" if head else tail
    if t == "damage":
        shown = _dmg(dmg) if dmg is not None else _n(n)
        s = f"Нанести {shown} урона"
        hits = hit_override if hit_override is not None else op.get("hits", 1)
        if hits > 1:
            s += f" ×{_n(hits)} раза"
        if op.get("x"):
            s += f" +{_n(op['x'])}×X"
        if op.get("mom_k"):
            s += f" {_n('+' + str(op['mom_k']))} × *разгон*"
        if op.get("far"):
            s += f"; цель дальше {_n(op['far']['d'])} — ещё {_n('+' + str(op['far']['bonus']))}"
        if op.get("ignore_shield"):
            s += " (*щит* цели не спасает)"
        if op.get("charge_hits"):
            s += ". Потратить весь *Заряд*: +1 удар за каждый потраченный *Заряд*"
        return s + "."
    if t == "counter" and op.get("fae_spent_div"):
        return f"Получить *контратаку*: +1 за каждые {_n(op['fae_spent_div'])} сожжённые феи."
    if t == "block_double":
        return (f"Если у вас {_n(op.get('min', 8))}+ *защиты* — удвоить её, иначе получить {_n(n)} *защиты*.")
    if t == "next_block":
        return ("Следующая карта защиты даёт вдвое больше *защиты*." if n == 1 else
                f"Следующие {_n(n)} карты защиты дают вдвое больше *защиты*.")
    if t == "grow_random_plant":
        return "Случайное растение растёт на 1."
    if t == "grow_all_plants":
        return f"Все растения растут на {_n(n or 1)}."
    if t == "plant_buff":
        return (f"Растение получает {_n('+' + str(op.get('growth', 0)))} роста, "
                f"{_n('+' + str(op.get('hp', 0)))} HP и {_n('+' + str(op.get('damage', 0)))} урона при созревании.")
    if t == "beast_buff":
        bits = []
        if op.get("hp"):
            bits.append(f"{_n('+' + str(op['hp']))} максимальных HP")
        if op.get("heal"):
            bits.append(f"лечение {_n(op['heal'])}")
        if op.get("damage"):
            bits.append(f"{_n('+' + str(op['damage']))} урона")
        return "Ваши звери: " + ", ".join(bits) + "."
    if t == "pollen_cloud":
        return (f"*Пыльцевое облако* на {_n(n or 2)} хода: враги в нём получают слабость "
                f"{_n(op.get('weak', 1))}, вы получаете {_n(op.get('fae', 1))} фею за каждого.")
    if t == "weak_nearest":
        return f"Ближайшему врагу: *слабость* {_n(n)}."
    if t == "block":
        s = f"Получить {_n(n)} *защиты*"
        if op.get("mom_k"):
            s += f" {_n('+' + str(op['mom_k']))} × *разгон*"
        return s + "."
    if t == "heat":
        return f"{_n(_signed(n))} *жара*."
    if t == "ignite":
        r = op.get("n", 0)
        return "*Поджечь* клетку." if not r else f"*Поджечь* клетки в радиусе {_n(r)}."
    if t == "detonate":
        s = f"Горящие враги в {_n(op.get('r', 4))} кл. получают урон = *горение* ×{_n(n)}."
        return s + (" *Горение* гаснет." if op.get("clear") else "")
    if t == "add_card":
        if op.get("pool"):
            if op.get("same"):
                return f"*Создать* {_n(n)} копии одной случайной карты из набора «{op['pool_name']}»."
            if op.get("distinct"):
                first = f" «{op['cname']}» среди них." if op.get("cname") else ""
                return f"*Создать* {_n(n)} разные карты из набора «{op['pool_name']}»." + first
            return f"*Создать* {_n(n)} из набора «{op.get('pool_name', 'Случайные карты')}»."
        nm = op.get("cname")
        if nm:
            return f"*Создать* {_n(n)} «{nm}»."
        return f"В руку {_n(n)} " + ("*Стрелу*." if n == 1 else "*Стрелы*.")
    if t == "chain":
        if not n and op.get("stun"):
            return f"*Оглушение* {_n(op.get('jumps', 2))} соседних врагов."
        return f"*Молния*: ещё {_n(op.get('jumps', 2))} врагам рядом по {_n(n)} урона."
    if t == "hunt":
        return f"Получить {_n(n)} *преследования*."
    if t == "clear_poison":
        return "Потратить весь *Яд*."
    if t == "clear_mark":
        return "Потратить все *Метки*."
    if t == "clear_silver":
        return "Потратить всю *Вуаль*."
    if t == "poison_burst":
        s = f"Потратить весь *Яд* цели: {_n(n)} урона за каждый стак мимо *защиты*."
        if op.get("r"):
            s += f" Врагам в {_n(op['r'])} кл. — {_n(op.get('splash', max(1, n // 2)))} за каждый стак."
        return s
    if t == "poison_spread":
        div = op.get("div", 2)
        share = "половину стаков" if div == 2 else f"{_n(div)}-ю часть стаков"
        return f"Разнести *Яд* цели на врагов в {_n(op.get('r', 1))} кл.: {share}, минимум 1."
    return {
        "push": lambda: f"*Толчок* {_n(n)}.",
        "pull": lambda: f"*Притянуть* {_n(n)}.",
        "burn": lambda: f"*Горение* {_n(n)}.",
        "poison": lambda: f"*Яд* {_n(n)}.",
        "frost": lambda: f"*Мороз* {_n(n)}.",
        "wet": lambda: "Цель *мокрая*.",
        "weak": lambda: f"*Слабость* {_n(n)}.",
        "vulnerable": lambda: f"*Уязвимость* {_n(n)}.",
        "stun": lambda: "*Оглушение*.",
        "mark": lambda: f"*Метка* {_n(n)}.",
        "draw": lambda: f"Взять {_n(n)} " + ("карту." if n == 1 else "карты."),
        "discard_choose": lambda: f"Сбросить {_n(n)} " + ("карту (выберите)." if n == 1 else "карты (выберите)."),
        "energy": lambda: f"Получить {_n(n)} *энергию*.",
        "resource": lambda: f"Получить {_n(n)} *энергию* или *жар*.",
        "heal": lambda: f"*Лечение* {_n(n)}.",
        "lose_hp": lambda: f"Потерять {_n(n)} HP.",
        "strength": lambda: f"Получить {_n(n)} *мощи*.",
        "bleed": lambda: f"*Кровотечение* {_n(n)}.",
        "counter": lambda: f"*Контратака* {_n(n)}.",
        "counter_plus": lambda: f"*Контратака* бьёт на {_n('+' + str(n))} сильнее до конца боя.",
        "burn_card": lambda: f"*Изгнать* {_n(n)} " + ("случайную карту из руки." if n == 1 else "случайные карты из руки."),
        "strength_x2": lambda: "Удвоить *мощь*.",
        "double_next": lambda: "Следующая атака: урон ×2.",
        "double_attacks": lambda: f"Следующие {_n(n)} карты атаки: урон ×2.",
        "collide_x2": lambda: f"*Столкновения* в этот ход {_n('×' + str(n or 2))}.",
        "thorns": lambda: f"*Шипы* {_n(n)} до конца хода.",
        "cleanse": lambda: "Снять *слабость* и *уязвимость*.",
        "fort": lambda: "*Оборона*: половина защиты останется на следующий ход.",
        "silver": lambda: (f"Получить {_n(n)} *Вуаль*." if n == 1 else f"Получить {_n(n)} *Вуали*."),
        "spend_silver": lambda: ("Потратить 1 стак *Вуали*." if n == 1
                                 else f"Потратить {_n(n)} *Вуали*."),
        "charge": lambda: (f"Получить {_n(n)} *Заряд*." if n == 1
                           else f"Получить {_n(n)} *Заряда*."),
        "spend_charge": lambda: (f"Потратить до {_n(n)} *Заряда*: получить {_n('+' + str(op.get('strength', 1)))} *Мощи* за каждый."
                                 if op.get("strength") else
                                 ("Потратить 1 *Заряд*." if n == 1
                                  else f"Потратить {_n(n)} *Заряда*.")),
        "clear_charge": lambda: "Потратить весь *Заряд*.",
        "strip_shield": lambda: f"Снять {_n(n)} *защиты* с цели.",
        "bleed_spread": lambda: f"Разнести *кровотечение* {_n(n)} на врагов рядом с целью.",
        "free_order": lambda: "Следующая карта выполнит *Приказ* независимо от типа.",
        "spike_charge": lambda: "Первый враг, ударивший тебя вплотную в этот ход, даёт 1 *Заряд*.",
        "aoe_target": lambda: (f"Врагам в {_n(op.get('r', 1))} кл. от цели: "
                               + _low(" ".join(_op_phrase(o) for o in op["do"]))),
        "counter_aoe": lambda: (f"До конца хода *контратака* бьёт всех врагов рядом с целью "
                                f"и накладывает *уязвимость* {_n(n)}."),
        "counter_fracture": lambda: ("До конца хода *контратака* накладывает *Надлом* "
                                     f"{_n(n)} и раз за ход даёт 1 *Вуаль*."),
        "rage": lambda: "В начале хода: {+1} *энергия*, {−2} HP.",
        "retreat": lambda: f"*Отскок* на {_n(n)} от цели.",
        "root": lambda: f"*Корни* {_n(n)}: цель не двигается.",
        "ranged_bonus": lambda: f"Дальние атаки {_n('+' + str(n))} до конца боя.",
        "trap": lambda: f"*Капкан*: враг, наступивший сюда, получит {_n(n)} урона и встанет.",
        "focus": lambda: "Следующая дальняя атака {×2}.",
        "burn_all": lambda: f"Всем горящим врагам: ещё {_n('+' + str(n))} *горения*.",
        "scrape": lambda: "Отскрести *тину* — мусор от врагов.",
        "empower": lambda: ("Следующая карта [" + tag_label(op["tag"]) + "] в этот ход: ещё "
                            if op.get("tag") else "Следующая атака в этот ход: ещё ") +
                           f"{_n('+' + str(n))} урона.",
        "heat_regen": lambda: f"В начале хода {_n('+' + str(n))} *жар*.",
        "keep_momentum": lambda: "*Разгон* больше не гаснет в конце хода.",
        "momentum": lambda: f"{_n('+' + str(n))} *разгона*.",
        "fae": lambda: f"Получить {_fae_tok(n)}.",
        "spend_fae": lambda: f"Потратить {_fae_tok(-n)}.",
        "plant": lambda: "*Посадить растение*.",
        "attach": lambda: "*Прикрепить* к карте в руке.",
        "aoe_adjacent": lambda: "Всем соседним врагам: " + _low(" ".join(_op_phrase(o) for o in op["do"])),
        "aoe_radius": lambda: (f"Врагам в {_n(op['r'])} клетках"
                               + (f" (с порогом — в {_n(op['r_fae']['r'])})" if op.get("r_fae") else "")
                               + ": " + _low(" ".join(_op_phrase(o) for o in op["do"]))),
        "add_form": lambda: f"Выбрать *Форму* и создать {_n(n)} её "
                            + ("копию" if n == 1 else "копии" if n < 5 else "копий") + " в руке.",
        "converge_forms": lambda: "Заменить все *Формы* в руке выбранной *Формой*.",
        "choose_token": lambda: op.get("text") or "Выбрать карту и создать её в руке.",
        "redraw_hand": lambda: "Сбросить все карты в руке без *Сохранения* и добрать столько же"
                              + (f", ещё {_n(n)}." if n else "."),
        "select_draw": lambda: f"Посмотреть верхние {_n(op.get('look', n or 4))} карты добора, выбрать одну и взять её в руку; "
                               "остальные положить под низ добора.",
        "scry_random": lambda: f"Посмотреть {_n(n)} случайные карты добора, выбрать одну и взять её в руку, "
                               "остальные положить в сброс.",
        "proc": lambda: f"Посмотреть верхние {_n(op.get('look', n or 1))} карты добора и активировать одну бесплатно, "
                        f"если её цена не выше {_n(op.get('max_cost', 2))}; остальные остаются в доборе.",
        "discard_highest": lambda: "Сбросить карту с наибольшей ценой из руки. Ближайшему врагу: "
                                   f"{_n(op.get('base', 0))} урона + {_n(op.get('per_cost', 0))} за каждую единицу её цены.",
        "dice": lambda: op.get("text") or "Бросить кость: случайный эффект.",
        "fetch_card": lambda: f"Вернуть «{op.get('name', 'карту')}» из добора или сброса в руку.",
        "temper_named": lambda: f"«{op.get('name', 'карта')}» получает {_n('+' + str(n))} урона до конца боя.",
        "bind": lambda: f"Наложить *Путы* {_n(n)}.",
        "clear_bind": lambda: "Потратить все *Путы* цели.",
    }.get(t, lambda: t)()


PER_TEXT = {
    "played": "за каждую карту, сыгранную до неё в этот ход", "strength": "за каждую *мощь*",
    "uses": "за каждое применение",
    "bleed": "за каждое *кровотечение* цели", "burn": "за каждое *горение* цели", "poison": "за каждый *яд* цели",
    "mark": "за каждую *метку* цели", "bind": "за каждый стак *Пут* цели",
    "vulnerable": "за каждую *уязвимость* цели", "weak": "за каждую *слабость* цели",
    "exhausted": "за каждую *изгнанную* в этом бою карту", "hand": "за каждую карту в руке",
    "counter": "за каждую *контратаку*", "shield": "за каждую *защиту*", "heat": "за каждый *жар*",
    "hunt": "за каждую единицу *преследования*",
    "walked": "за каждую клетку, пройденную в этот ход", "foes_burning": "за каждого горящего врага",
    "foes_bleeding": "за каждого кровоточащего врага", "foes": "за каждого врага",
    "foes_near": "за каждого врага вплотную",
    "powers": "за каждую сыгранную *Силу*",
    "garden": "за каждое растение или зверя",
    "fae": "за каждую *фею*",
    "fracture": "за каждый *Надлом* цели",
    "evasion": "за каждый *Уворот*",
    "tlen_hand": "за каждую «Тлен» в руке",
    "rhythm": "за каждую карту [Ритм] в этот ход",
    "momentum": "за каждый *Разгон*",
    "thorns": "за каждый *Шип*",
    "focus": "за *Прицел*",
    "silver": "за каждый стак *Вуали*",
    "charge": "за каждый *Заряд*",
}


def per_text(per):
    w = per["what"]
    if w.startswith("tag:"):
        return f"за каждую карту [{tag_label(w[4:])}], сыгранную до неё в этот ход"
    if w.startswith("hand_tag:"):
        return f"за каждую карту [{tag_label(w[9:])}] в руке"
    if per.get("div"):
        return f"за каждые {_n(per['div'])} " + {"fae": "фей"}.get(w, PER_TEXT.get(w, w))
    return PER_TEXT.get(w, w)


POWER_ON = {"turn": "В начале хода", "play": "Когда играете карту", "step": "За каждую пройденную клетку",
            "kill": "Когда убиваете врага", "hit": "Когда враг бьёт вас", "exhaust": "Когда карта *изгнана*",
            "end": "В конце хода", "shuffle": "При перетасовке добора", "retained": "Когда карта сохраняется",
            "charge_spent": "Когда тратишь *Заряд*", "counter_spent": "Когда срабатывает *контратака*"}
POWER_AIM = {"nearest": "ближайшему врагу — ", "source": "ему — ", "adjacent": "соседним врагам — ",
             "all": "всем врагам — "}
POWER_TYPE = {"attack": "Атака", "skill": "Умение", "power": "Сила"}
POWER_MOD = {"burn_keep": "*Горение* врагов не спадает.", "bleed_keep": "*Кровотечение* врагов не убывает.",
             "retain": "Карты в руке не сбрасываются в конце хода.",
             "counter_plus": "*Контратака* бьёт на {n} сильнее.",
             "counter_bleed": "*Контратака* ещё и пускает кровь: *кровотечение* 2.",
             "counter_vulnerable": "*Контратака* накладывает *уязвимость* 1.",
             "spell_damage_pct": "Атаки [Чары] наносят {n}% урона.",
             "attack_pct": "Атаки наносят {n}% урона.",
             "tag_damage_pct": "Карты [{tag}] наносят {n}% урона.",
             "spell_echo": "Каждая третья атака [Чары] за ход повторяется.",
             "block_pct": "Вся получаемая защита: {n}%.",
             "reflect_pct": "Удар вплотную по вам отражается: враг получает {n}% урона.",
             "garden_damage": "Растения и звери наносят {n} урона.",
             "heal_pct": "Лечение: {n}%; избыток лечения становится защитой.",
             "hunter_range": "Дальние выстрелы: +1 урона за клетку сверх 3 (до +4).",
             "hunter_mark": "Добыча: +3 по ней; убийство даёт +1 энергию и карту.",
             "hunter_quiver": "В начале хода в руку приходит Стрела.",
             "hunter_chain": "Первые две *Цепочки* за ход берут карту.",
             "merc_press": "Толчок даёт +1 *Разгон*; столкновения бьют сильнее на 2.",
             "fracture_collision": "Столкновения +2 и накладывают *Надлом* 1.",
             "form_duplicate": "Каждая 2-я созданная за ход *Форма* создаёт свою копию.",
             "tlen_transmute": "Создаваемый «Тлен» становится «Угольком».",
             "beast_rite": "Новые звери получают +2 HP и +1 урон; первый зверь за ход берёт карту.",
             "beast_spirit": "Когда зверь погибает: лечение 4 и +1 фея."}


def power_text(pw):
    """Карта до конца боя: «В начале хода: …» или постоянное правило."""
    out = ["До конца боя."]
    for part in [pw, *list(pw.get("also") or ())]:
        if part.get("discipline"):
            out.append(part["discipline"])
        if part.get("mod") == "spell_echo":
            n = int(part.get("n", 3))
            word = {2: "вторая", 3: "третья", 4: "четвёртая"}.get(n, f"{n}-я")
            out.append(f"Каждая {word} атака [Чары] за ход повторяется.")
        elif part.get("mod"):
            out.append(POWER_MOD[part["mod"]].replace("{n}", _n("+" + str(part.get("n", 0))))
                       .replace("{tag}", tag_label(part.get("tag", ""))))
        if part.get("on"):
            head = "Первый шаг за ход" if part.get("on") == "step" and part.get("once") else POWER_ON[part["on"]]
            if part.get("when"):
                head += f" ({cond_text(part['when'])})"
            if part.get("tag"):
                head += f" [{tag_label(part['tag'])}]"
            if part.get("card_type"):
                head += f" [{POWER_TYPE.get(part['card_type'], part['card_type'])}]"
            ops = _low(" ".join(_ops_phrases(part.get("do", []))))
            out.append(f"{head}: {POWER_AIM.get(part.get('aim'), '')}{ops}" +
                       (" Раз за ход." if part.get("once") and not head.startswith("Первый шаг") else ""))
    return " ".join(out)


COND_NAMES = {"formation": "В серии", "switch_target": "При смене цели",
              "inspiration": "Вдохновение", "moon_phase": "Фаза",
              "series": "Серия", "after": "Вслед за", "resonance": "Резонанс", "first": "Первая",
              "allin": "Ва-банк", "adjacent": "Вплотную", "far": "Издалека", "run": "С разбега",
              "not_walked": "Без шага", "wall": "У стены",
              "surrounded": "В окружении", "cover": "Из укрытия", "burning": "По горящему", "wet": "По мокрому",
              "poisoned": "По отравленному", "marked": "По помеченному", "wounded": "По раненому",
              "momentum": "Разгон", "shielded": "Под щитом", "hurt": "Сам ранен", "duel": "Один на один",
              "back_wall": "Спиной к стене", "stunned": "По оглушённому", "weakened": "По ослабленному",
              "guarded": "Цель со щитом", "vulnerable": "По уязвимому", "bleeding": "По кровоточащему",
              "fracture": "По надломленному", "rooted": "В корнях", "full_hp": "Нетронутая", "foes_max": "Врагов",
              "fae": "Феи", "fae_min": "Феи", "linked_hand": "Связь в руке", "had_lead": "Была скидка",
              "fae_before": "Феи до карты", "second_fae": "Второе применение",
              "hand_max": "Мало карт в руке", "garden": "Сад на поле",
              "position": "Позиция", "fae_max": "Нет фей", "tlen": "Тлен в руке",
              "rhythm": "После [Ритм]", "rhythm_attack": "После [Ритм]-атаки",
              "evasion": "Есть Уворот", "no_adjacent": "Без врагов вплотную",
              "focus": "Прицел", "hunt": "Преследование", "silver": "Вуаль",
              "charge": "Заряд", "charge_before": "Заряд до карты",
              "strength": "Мощь", "no_charge": "Нет Заряда",
              "mom_spent": "Потратил Разгон"}
# условия, которым нужна цель (проверяются по цели удара)
TARGET_CONDS = {"switch_target", "adjacent", "far", "wall", "burning", "wet", "poisoned", "marked", "wounded", "stunned", "weakened",
                "guarded", "vulnerable", "bleeding", "rooted", "full_hp", "fracture"}
# события для Отклика: карта в руке срабатывает сама
EVENT_NAMES = {"kill": "убийство", "hit": "получил удар", "near": "враг вплотную"}
NOALT = {"target": "none", "do": []}           # у карты нет простого применения


def cond_text(c, lit=False):
    """Условие разметкой: имя — золотом (выполнено — зелёным), [Тег] — голубым, число — крупно."""
    k = c["k"]
    mark = "~" if lit else "*"
    if k == "formation":
        return f"{mark}Серия {c['n']}{mark}"
    if k in ("fae", "fae_min", "fae_before"):
        return f"{mark}Порог{mark} {_n(c.get('n', 6))}"
    if k == "hand_max":
        if c.get("n", 2) == 0:
            return f"{mark}Рука{mark} пуста"
        return f"{mark}Рука{mark} не больше {_n(c.get('n', 2))}"
    if k == "fae_max":
        return f"{mark}Нет фей{mark}"
    if k == "position":
        if c.get("from") is not None or c.get("to") is not None:
            return f"{mark}Позиция{mark} {_n(c.get('from', 0))}–{_n(c.get('to', 99))}"
        return f"{mark}Позиция{mark} {_n(c.get('n', 0))}"
    if k == "foes_max":
        return f"{mark}Врагов{mark} не больше {_n(c.get('n', 0))}"
    if k == "garden":
        return f"{mark}Сад{mark} на поле"
    if k == "tlen":
        return f"{mark}Тлен{mark} в руке {_n(c.get('n', 1))}+"
    if k == "silver":
        return f"{mark}Вуаль{mark} {_n(c.get('n', 1))}+"
    if k == "silver_before":
        return f"{mark}Вуаль{mark} до карты {_n(c.get('n', 1))}+"
    if k == "charge":
        return f"{mark}Заряд{mark} {_n(c.get('n', 1))}+"
    if k == "charge_before":
        return f"{mark}Заряд{mark} до карты {_n(c.get('n', 1))}+"
    if k == "strength":
        return f"{mark}Мощь{mark} {_n(c.get('n', 1))}+"
    if k == "no_charge":
        return f"{mark}Нет Заряда{mark}"
    if k == "poisoned" and c.get("n", 1) > 1:
        return f"При {mark}Яде{mark} {_n(c['n'])}+"
    stop = {"в", "во", "из", "на", "без", "с", "со", "по", "за", "к", "ко", "о", "об", "от", "до"}
    name = " ".join(f"{mark}{w}{mark}" if w.lower() not in stop else w for w in COND_NAMES[k].split())
    if k == "linked_hand":
        n = c.get("n", 1)
        if n == 1:
            return "Ещё одна связь в руке"
        return f"Ещё {_n(n)} связи в руке"
    if k == "had_lead":
        return f"Со {mark}скидкой{mark}"
    if k == "second_fae":
        return f"{mark}Повтор{mark} применения"
    if k == "after":
        return f"{name} [{tag_label(c['tag'])}]"
    if k == "resonance":
        return f"{name} {tag_label(c['tag'])} {_n(c['n'])}"
    if k in ("series", "far", "run", "momentum", "shielded", "second_fae", "linked_hand", "hunt", "moon_phase",
             "silver"):
        return f"{name} {_n(c.get('n', 1))}"
    return name


def _if_phrase(c, lit=False):
    pay = c.get("pay") or {}
    if pay:
        parts = []
        if pay.get("charge"):
            parts.append(f"{_n(str(pay['charge']))} *Заряд*")
        if pay.get("silver"):
            parts.append(f"{_n(str(pay['silver']))} *Вуаль*")
        head = "Потрать " + " и ".join(parts)
    else:
        head = cond_text(c["when"], lit)
    if c["when"].get("k") == "resonance":
        return head + "."                                   # тег «Резонанс» уже всё объясняет
    bits = []
    if c.get("plus"):
        bits.append(f"ещё {_n('+' + str(c['plus']))} урона.")
    if c.get("mult"):
        bits.append(f"урон {_n('×' + str(c['mult']))}.")
    if c.get("hits"):
        bits.append(f"ещё {_n('+' + str(c['hits']))} удар" + ("а" if int(c["hits"]) > 1 else "") + ".")
    if c.get("repeat"):
        bits.append("срабатывает дважды.")
    bits += [_op_phrase(o) for o in c.get("do", [])]
    return f"{head}: " + _low(" ".join(bits))


def _ops_phrases(do, preview=None):
    """Фразы действий; одинаковые подряд — одной фразой «×N».
    preview — реальные числа урона по порядку для лицевой стороны в бою."""
    out, k, pi = [], 0, 0
    preview = list(preview or ())
    while k < len(do):
        r = 1
        while k + r < len(do) and do[k + r] == do[k]:
            r += 1
        hit = do[k]["op"] in ("damage", "body_slam")
        dmg = preview[pi] if hit and pi < len(preview) else None
        if hit:
            pi += 1
        ph = _op_phrase(do[k], dmg)
        out.append(ph if r == 1 else ph.rstrip(".") + f" {_n('×' + str(r))}.")
        k += r
    return out


def phrase(u, exhaust=False, lit=(), preview=None, tags=()):
    """Текст применения с разметкой: {число} — крупно белым, @{число} — реальный урон зелёным
    (в бою, с баффами героя), *слово* — золотом, ~слово~ — выполненное условие, [Тег] — голубым.
    lit — какие условия сейчас выполнены: "seal" и ("if", i). tags — теги карты: слова, уже
    показанные тегом, не повторяются в тексте."""
    tags = set(tags or ())
    if u.get("target") == "statue":                       # свиток Волхва: смысл, исполняет бог статуи
        return u.get("say", "")
    do = u.get("do", [])
    preview = list(preview or ())
    buff_choice = "Усиление герою или *баллисте*. " if can_buff_ballista(u) else ""
    if u.get("power") and (u["power"].get("discipline") or u.get("show_power_conditions")):
        first = phrase(dict(u, power=None), False, lit, preview, tags) if do or u.get("if") else ""
        return (first + " " + power_text(u["power"])).strip()
    if u.get("power"):                                    # Сила: правило до конца боя
        out = buff_choice + (" ".join(_ops_phrases(do)) + " " if do else "") + power_text(u["power"])
        if "Сила" in tags:
            out = out.replace("*Сила до конца боя*.", "До конца боя.")
        return out
    if [o["op"] for o in do] == ["heat"] and do[0].get("n", 0) > 0 and u["target"] == "self" and not u.get("if"):
        return f"*Раздуть*: {_n(_signed(do[0]['n']))} *жар*."
    parts = [buff_choice.strip()] if buff_choice else []
    seal_line = f"*Печать* ({cond_text(u['seal'], 'seal' in lit)})." if u.get("seal") else ""
    t = u["target"]
    if t == "none" and not do:
        return ""
    if t == "cell_step":
        extra = (f" (+1 за каждые {_n(u['step_fae'])} фей)" if u.get("step_fae") else "")
        if u.get("step_max"):
            extra += f" (максимум {_n(u['step_max'])})"
        if u.get("step_linked"):
            linked = "другую в руке" if "Связь" in tags else "другую Связь в руке"
            extra += f" (+{_n(u['step_linked'])} за {linked})"
        if u.get("step_thr"):
            extra += f"; с порогом — {_n(u['step_thr'].get('n', 1))}"
        if "Шаг" in tags:
            parts.append(f"Пройти {_n(u.get('step', 1))}{extra}.")
        else:
            parts.append((f"Можете сделать *шаг* {_n(u.get('step', 1))}{extra}." if u.get("allow_stay")
                          else f"*Шаг* {_n(u.get('step', 1))}{extra}."))
    elif t == "cell_dash":
        parts.append(f"*Рывок* по прямой {_n(u.get('dash', 1))}.")
    elif t == "reach":
        parts.append(f"Подойти к врагу на {_n(u.get('reach', 1))}, затем:")
    elif t == "enemy" and u.get("range", 1) > 1:
        parts.append(f"*Дальность* {_n(u['range'])}.")
    elif t == "area" and u.get("area_label"):
        parts.append(f"{u['area_label']}, дальность {_n(u.get('range', 5))}.")
    elif t == "area":
        rad = f"Область радиус {_n(u.get('radius', 1))}"
        if u.get("radius_fae"):
            rad += f" (с порогом — {_n(u['radius_fae'].get('r', 1))})"
        parts.append(f"{rad}, дальность {_n(u.get('range', 5))}:")
    elif t == "cell_any":
        parts.append(f"Клетка в {_n(u.get('range', 4))}:")
    elif t == "plant":
        parts.append(f"Клетка в {_n(u.get('range', 4))}:")
    elif t == "plant_ally":
        parts.append("Растение на поле:")
    elif t == "ballista_place":
        parts.append(f"Свободная клетка в {_n(u.get('range', 2))} кл.")
    elif t == "ballista_load":
        parts.append(f"Герой или баллиста в {_n(u.get('range', 2))} кл.")
    elif t == "ballista_fire":
        parts.append(f"Дальность от баллисты {_n(u.get('range', 6))}.")
    elif t == "hand_attach":
        pass                                      # [Прививка] уже объясняет, что карта крепится к карте в руке
    elif t in ("hand_retain", "hand_other", "hand_link"):
        count = u.get("count", 1)
        cards = "другую карту" if count == 1 else f"{_n(count)} другие карты"
        what = " с *Сохранением*" if t == "hand_retain" else " со *Связью*" if t == "hand_link" else ""
        parts.append(f"Выберите {cards}{what} в руке.")
    if u.get("line"):
        parts.append("*Только по прямой*.")
    if u.get("pierce") and not u.get("line_fae"):
        parts.append("*Пробивает всех на линии*.")
    parts += _ops_phrases(do, preview)
    main = " ".join(p for p in parts if p).strip()
    if "Защита" in tags:
        main = main.replace(" защиты", "")
    if "Область" in tags:
        main = main.replace("Область радиус", "Радиус")
    if "Сила" in tags:
        main = main.replace("*Сила до конца боя*.", "До конца боя.")
    lines = [main] if main else []
    if seal_line:
        lines.append(seal_line)
    for i, c in enumerate(u.get("if", [])):
        lines.append(_if_phrase(c, ("if", i) in lit))
    if u.get("back"):
        lines.append(f"*Возврат* ({cond_text(u['back'], 'back' in lit)}): карта снова в руке.")
    if exhaust:
        lines.append("*Изгнание*.")
    return "\n".join(lines) or "—"


def retain_phrase(d):
    """Эффект при сохранении карты в конце хода."""
    return " ".join(_ops_phrases(card_reactions(d, "retained")))


def _has_op(x, names):
    """Есть ли в ветке описания действие с одним из имён."""
    if isinstance(x, dict):
        if x.get("op") in names:
            return True
        return any(_has_op(v, names) for v in x.values())
    if isinstance(x, list):
        return any(_has_op(v, names) for v in x)
    return False


def fae_generates(u):
    """Карта-генератор: в основной части даёт фей и не бьёт/защищает/сажает/призывает."""
    chunks = [u.get("do", [])]
    power = u.get("power")
    if isinstance(power, dict):
        chunks.append(power.get("do", []))
    gain = any(op.get("op") == "fae" and isinstance(op.get("n"), int) and op["n"] > 0
               for do in chunks for op in do)
    if not gain:
        return False
    martial = {"block", "heal", "plant", "beast", "attach", "blueprint"}
    for do in chunks:
        for op in do:
            kind = op.get("op", "")
            if kind in martial or kind.startswith("damage"):
                return False
    return True


def fae_burn_value(u, card_type=None):
    """Сколько фей сжигает усиленная карта: генераторы не тратят, атаки — 3+, защита — 2+."""
    if fae_generates(u):
        return 0
    burn = u.get("fae_burn")
    if burn == "all":
        return burn
    if burn == 0:
        return 0
    if u.get("fae_burn_exact"):
        return int(burn)
    base = burn if isinstance(burn, int) else (3 if card_type == "attack" else 1)
    if card_type == "attack":
        return max(base, 3)
    if _has_op(u.get("do", []), {"block"}) or _has_op(u.get("if", []), {"block"}):
        return max(base, 2)
    return base


def fae_threshold(u):
    """Порог усиленной версии карты: минимальный N среди условий/полей фей."""
    nums = []
    for c in u.get("if", []):
        w = c.get("when", {}) if isinstance(c, dict) else {}
        if w.get("k") in ("fae", "fae_min", "fae_before") and w.get("n"):
            nums.append(int(w["n"]))
    for key in ("radius_fae", "line_fae"):
        val = u.get(key)
        if isinstance(val, dict) and val.get("fae"):
            nums.append(int(val["fae"]))
        elif isinstance(val, int) and val:
            nums.append(int(val))
    if (u.get("step_thr") or {}).get("fae"):
        nums.append(int(u["step_thr"]["fae"]))
    if u.get("fae_thr"):
        nums.append(int(u["fae_thr"]))
    return min(nums) if nums else None


def fae_empower_text(d, tags=()):
    """Строка усиления эльфа: сколько фей сжечь и что это даст."""
    tags = set(tags or ())
    u = d.get("main") or {}
    bonus = u.get("fae_bonus") or {}
    threshold = fae_threshold(u)
    burn = fae_burn_value(u, d.get("type"))
    if not burn or not bonus or threshold is None:
        return ""
    spent = "^все" if burn == "all" else "^" + f"-{burn}"
    words = {
        "damage": "урона/фея", "block": "щита/фея" if "Защита" in tags else "защиты/фея",
        "heal": "лечения/фея", "draw": "карта/фея",
        "stack": "стак/фея", "growth": "рост/фея", "beast": "HP зверя/фея",
        "duration": "ход кольца/фея", "fae": "фея/фея", "self_block": "защиты/фея",
    }
    parts = [f"+{rate} {words.get(kind, kind)}" for kind, rate in bonus.items()]
    head = f"*Усиление*: порог {_n(threshold)}, " if u.get("fae_thr") else "*Усиление*: "
    return head + f"сжечь {spent}: " + ", ".join(parts) + "."


def card_extras(d, lit=(), tags=()):
    """Свойства карты целиком (не применения): Отклик и Задел — строкой под основным текстом."""
    out = []
    if d.get("auto_end"):
        out.append("*Авто в конце хода*: не играется вручную.")
    if d.get("grow_end"):
        out.append(f"*Растёт в руке*: +{_n(d['grow_end'].get('n', 1))} урона в конце хода.")
    if "retain" in card_rules(d):
        retained = retain_phrase(d)
        out.append(f"*Сохранение*: {_low(retained)}" if retained else "*Сохранение*.")
    empower = fae_empower_text(d, tags)
    if empower:
        out.append(empower)
    if d.get("react"):
        out.append("*Реакция*.")
    if d.get("echo"):
        e = d["echo"]
        if e.get("when", {}).get("k") == "resonance":
            out.append(cond_text(e["when"], "echo" in lit) + ".")
        else:
            ops = " ".join(_ops_phrases(e["do"]))
            aim = e.get("aim", "nearest")
            who = {"nearest": "ближайшему врагу — ", "source": "ему — "}.get(aim, "") if e.get("on") != "kill" or \
                aim != "source" else ""
            if e.get("on"):
                head = " ".join(f"*{w}*" for w in EVENT_NAMES[e["on"]].split())
                if e.get("when"):
                    head += f", {cond_text(e['when'], 'echo' in lit)}"
            else:
                head = cond_text(e["when"], "echo" in lit)
            out.append(f"*Отклик* ({head}): {who}{_low(ops)}")
    if d.get("temper"):
        tp = d["temper"]
        head = f" ({cond_text(tp['when'], 'temper' in lit)})" if tp.get("when") else ""
        cap = f" (до +{_n(tp['cap'])})" if tp.get("cap") is not None else ""
        out.append(f"*Закалка*{head}: после розыгрыша урон и защита карты {_n('+' + str(tp.get('n', 1)))} "
                   f"до конца боя{cap}.")
    if d.get("keep"):
        out.append(f"*Задел* ({cond_text(d['keep'], 'keep' in lit)}).")
    if d.get("chain"):
        out.append(f"*Цепочка*: {cond_text(d['chain']['when'], 'chain' in lit)}.")
    fusion = d.get("fusion")
    if fusion:
        names = [n for n in (fusion.get("names") or []) if n]
        out.append("*Слияние*" + (f": {' + '.join(names)}." if names else "."))
    return "\n".join(out)


# ---------- теги: из того, что карта делает ----------

TAG_SCHOOL = {"Чары", "Фея"}
TAG_CREST = TAG_SCHOOL | {"Растение", "Зверь"}
TAG_ARCHETYPE = {"Связь", "Прививка", "Тишина", "Сборка"}
TAG_PROPERTY = {
    "Защита", "Область", "Шаг", "Комбо", "Ловушка", "Сохранение", "Изгнание", "Сила", "Клич",
    "Наведение", "Инициация", "Мимолётная", "Поле", "Удар", "Дробление", "Финал", "Благословение", "Создание",
    "Надлом", "Тлен", "Ритм", "Постоянство", "Сила", "Вуаль", "Заряд",
}
TAG_RULE = {"Изгнание 2", "Неактивируемая"}


def tag_roles(tags):
    """Что показать на лице: гербы школ/типов, до двух тегов и скрытые теги."""
    tags = [t for t in tags if t]
    crest = [t for t in tags if t in TAG_CREST][:2]
    chips = [t for t in tags if t not in TAG_CREST and t not in TAG_RULE]
    chips.sort(key=lambda t: 0 if t == "Единственная" else 1)     # лимит колоды всегда на виду
    return crest, chips[:2], chips[2:], [t for t in tags if t in TAG_RULE]

TAG_LABELS = {
    "inspiration": "Вдохновение",
    "kill_return": "Трофей",
    "quietus": "Тишина",
    "blessing": "Благословение",
    "linked": "Связь",
    "lead": "Наведение",
    "fae": "Фея",
    "spell": "Чары",
    "plant": "Растение",
    "beast": "Зверь",
    "attachment": "Прививка",
    "field": "Поле",
    "wind": "Ветер",
    "assembly": "Сборка",
    "fire": "Огонь",
    "strike": "Удар",
    "shot": "Выстрел",
    "area": "Область",
    "step": "Шаг",
    "block": "Защита",
    "retain": "Сохранение",
    "merge": "Слияние",
    "push": "Толчок",
    "thorns": "Шипы",
    "blood": "Кровь",
    "shout": "Клич",
    "mark": "Метка",
    "pursuit": "Преследование",
    "poison": "Яд",
    "trap": "Ловушка",
    "create": "Создание",
    "spirit": "Дух",
    "exhaust": "Изгнание",
    "combo": "Комбо",
    "resonance": "Резонанс",
    "repeat": "Повтор",
    "chain": "Цепочка",
    "scroll": "Свиток",
    "attack": "Атака",
    "defense": "Оборона",
    "move": "Движение",
    "curse": "Проклятие",
    "gift": "Дар",
    "summon": "Призыв",
    "chorus": "Хор",
    "unique": "Единственная",
    "initiation": "Инициация",
    "exhaust_2": "Изгнание 2",
    "exhaust_3": "Изгнание 3",
    "ephemeral": "Мимолётная",
    "pulverize": "Дробление",
    "bullet": "Пуля",
    "finale": "Финал",
    "unactivatable": "Неактивируемая",
    "fracture": "Надлом",
    "tlen": "Тлен",
    "rhythm": "Ритм",
    "form": "Форма",
    "bind": "Путы",
    "charge": "Натиск",
    "stance": "Стойка",
    "aim": "Прицел",
    "chase": "Гон",
    "ambush": "Засада",
    "silver": "Вуаль",
    "charge_tag": "Заряд",
    "token_tag": "Токен",
    "quest": "Квест",
}
TAG_IDS_BY_LABEL = {label: key for key, label in TAG_LABELS.items()}


def tag_id(value):
    """Читать стабильный ID и старую локализованную ссылку на тег."""
    return TAG_IDS_BY_LABEL.get(value, value)


def tag_label(value):
    return TAG_LABELS.get(value, value)


HAND_TARGETS = ("copy_hand", "hand_retain", "hand_other", "hand_attach", "hand_link")
GRAFT_LIMIT = 3


def use_tags(u):
    ops = [o["op"] for o in u.get("do", [])]
    for o in u.get("do", []):
        ops += [x["op"] for x in o.get("do", [])]          # aoe_adjacent и т.п.
    for c in u.get("if", []):                              # условные усиления тоже часть карты
        ops += [o["op"] for o in c.get("do", [])]
    for o in u.get("do", []):
        for c in o.get("if", []):
            ops += [x["op"] for x in c.get("do", [])]
    t = u.get("target")
    tags = set()
    dmg = {"damage", "body_slam"} & set(ops)
    if dmg and u.get("ranged"):
        tags.add("shot")
    elif dmg and (t in ("reach",) or (t == "enemy" and u.get("range", 1) <= 1) or "aoe_adjacent" in ops):
        tags.add("strike")
    if t == "area" or {"aoe_adjacent", "aoe_radius", "detonate", "splash"} & set(ops):
        tags.add("area")
    if "wind_zone" in ops:
        tags.add("field")
        tags.add("wind")
    if "hunt" in ops:
        tags.add("pursuit")
    if {"burn", "ignite", "detonate", "heat", "burn_all", "spirit_ignite", "reduce_burn"} & set(ops) or any(
            o.get("burn_on_move") for o in u.get("do", [])):
        tags.add("fire")
    if t in ("cell_step", "cell_dash", "reach") or "retreat" in ops:
        tags.add("step")
    if "block" in ops:
        tags.add("block")
    if {"push", "pull", "collide_x2"} & set(ops):
        tags.add("push")
    if {"thorns", "counter"} & set(ops):
        tags.add("thorns")
    if {"lose_hp", "rage", "bleed"} & set(ops):
        tags.add("blood")
    if "add_card" in ops or "create_retain" in ops or "add_form" in ops:
        tags.add("create")
    if "add_form" in ops or "converge_forms" in ops:
        tags.add("form")
    if "burn_card" in ops:
        tags.add("exhaust")
    if {"strength", "empower", "strength_x2"} & set(ops) or any(o["op"] == "aoe_radius" and {x["op"] for x in o["do"]} &
                                                  {"weak", "vulnerable"} for o in u.get("do", [])):
        tags.add("shout")
    if "mark" in ops:
        tags.add("mark")
    if "fracture" in ops or "clear_fracture" in ops:
        tags.add("fracture")
    if {"tlen_exhaust", "tlen_discard"} & set(ops) or any(
            o.get("op") == "add_card" and o.get("card") in ("t_tlen", "t_tlen_ember") for o in u.get("do", [])):
        tags.add("tlen")
    if {"repeat_rhythm", "rhythm_repeat", "rhythm_discount", "rhythm_return"} & set(ops):
        tags.add("rhythm")
    if "poison" in ops:
        tags.add("poison")
    if {"trap", "root"} & set(ops):
        tags.add("trap")
    if {"bind", "clear_bind"} & set(ops):
        tags.add("bind")
    if {"weak", "vulnerable"} & set(ops):
        tags.add("shout")
    if {"ranged_bonus", "focus"} & set(ops):
        tags.add("shot")
    if "heat_regen" in ops:
        tags.add("fire")
    if "summon" in ops:
        tags.add("summon")
    conds = [c.get("when", {}) for c in u.get("if", []) if isinstance(c, dict)]
    if any(c.get("k") in ("fae", "fae_min") for c in conds) or {"fae", "spend_fae"} & set(ops):
        tags.add("fae")
    if any(c.get("repeat") for c in u.get("if", []) if isinstance(c, dict)) or any(
            c.get("k") in ("series", "first", "allin") for c in conds):
        tags.add("combo")
    if any(c.get("k") == "resonance" for c in conds) or (u.get("seal") or {}).get("k") == "resonance":
        tags.add("resonance")
    if any(c.get("repeat") for c in u.get("if", []) if isinstance(c, dict)):
        tags.add("repeat")
    return tags


MEANING_TAGS = {"attack": "Атака", "defense": "Оборона", "move": "Движение", "curse": "Проклятие",
                "gift": "Дар", "summon": "Призыв"}


def card_tag_ids(d):
    """Теги карты: по основному применению (у карт с уровнями — по всем уровням) + заданные вручную."""
    tags = {tag_id(t) for t in d.get("tags", [])}
    if d.get("deck_unique"):
        tags.add("unique")
    if d.get("meaning"):
        tags.add("scroll")
        tags.add(d["meaning"])
        if d["meaning"] == "summon":
            tags.add("summon")
    for a in d.get("acts", []):
        if a.get("m") in MEANING_TAGS:
            tags.add(a["m"])
    if d.get("chorus") or d.get("then") or d.get("double"):
        tags.add("chorus")
    uses = [L["main"] for L in d.get("levels", [])] or [d["main"]]
    uses = uses + [{"target": "enemy", "range": 1, "do": u["power"].get("do", [])} for u in uses if u.get("power")]
    if (d.get("echo") or {}).get("do"):                     # реакция: теги — по тому, что делает отклик
        uses = uses + [{"target": "enemy", "range": 1, "do": d["echo"]["do"]}]
    for u in uses:
        tags |= use_tags(u)
    if d.get("element") == "fire":
        tags.add("fire")
    tags.update(card_rules(d))
    if d.get("exhaust") or any(u.get("exhaust") for u in uses):
        tags.add("exhaust")
    if (d.get("echo") or {}).get("when", {}).get("k") == "resonance":
        tags.add("resonance")
    if d.get("chain"):
        tags.add("chain")
        if (d["chain"].get("when") or {}).get("k") == "resonance":
            tags.add("resonance")
    return tuple(t for t in TAG_LABELS if t in tags) + tuple(sorted(tags - TAG_LABELS.keys()))


def card_tags(d):
    return [tag_label(t) for t in card_tag_ids(d)]


# основа слова → (название, пояснение); порядок важен: первое совпадение по началу слова
GLOSSARY = [(name.lower(), name, effect + " " + STANCE_SWITCH) for name, effect, _ in FIELD_STANCES.values()] + [
    ("баллист", "Баллиста", f"Получает заряд в начале каждого хода игрока, максимум {BALLISTA_CHARGES}. "
                            "Занимает клетку и принимает урон от вражеских зон. Пока она стоит, карта установки "
                            "ждёт в сбросе, а бесплатные зарядка и залп ходят по стопкам. При разрушении команды исчезают."),
    ("кровотеч", "Кровотечение", "В начале хода носителя: урон по числу стаков мимо защиты, затем стаков вдвое "
                                 "меньше. Копите и вскрывайте картами «за каждое кровотечение»."),
    ("контратак", "Контратака", "Стаки: враг ударил вас вплотную — вы сразу отвечаете ударом 4 (+Мощь и бонусы "
                                "к урону контратаки), стак тратится. Держатся, пока не потрачены."),
    ("мощ", "Мощь", "+N к урону каждого удара до конца боя. Копится."),
    ("изгна", "Изгнание", "После розыгрыша карта уходит до конца боя. Изгнанные карты считают некоторые Силы."),
    ("сохранени", "Сохранение", "Карта не сбрасывается в конце хода — остаётся в руке."),
    ("копи", "Копия карты", "Слепок принимает свойства выбранной карты из руки на весь бой, включая прозрение и дар. "
                            "Для превращения подходят карты другого вида."),
    ("единственн", "Единственная", "В колоде и в руке может быть только одна такая карта: вторая копия не входит "
                                   "в колоду, а вторая карта в руке при доборе уходит под низ колоды."),
    ("созда", "Создать", "Временные карты в руку: играются как обычные, после розыгрыша — Изгнание; в колоду не "
                         "попадают."),
    ("молни", "Молния", "Перескакивает с цели на ближайших врагов (до 3 клеток между ними)."),
    ("уворот", "Уворот", "Одноразово: следующая ближняя или дальняя атака по вам промахивается. Не щит и не снижение урона."),
    ("надлом", "Надлом", "Стаки на враге. Столкновение со стеной, краем или юнитом наносит +N урона и тратит 1 стак."),
    ("прицел", "Прицел", "Состояние Охотницы: следующий дальний выстрел наносит двойной урон, затем Прицел тратится. "
                          "Условие «При Прицеле» срабатывает перед выстрелом. Также тег школы точных дальних выстрелов."),
    ("натиск", "Натиск", "Школа и тег Наёмника: движение, Разгон, тараны и толчки; при Разгоне 3+ толчок усиливается."),
    ("стойк", "Стойка", "Школа и тег Наёмника: защита, контратака, шипы и удары щитом или телом."),
    ("гон", "Гон", "Школа и тег Охотницы: Преследование, метки, кровотечение и Цепочки."),
    ("засад", "Засада", "Школа и тег Охотницы: капканы, Уворот, укрытия и выстрелы с места."),
    ("по надломленному", "По надломленному", "Условие: на цели есть Надлом."),
    ("тлен", "Тлен", "Неактивируемая карта с Сохранением: занимает руку, пока её не сбросят или не изгонят пейоффом."),
    ("токен", "Токен", "Служебная карта-жетон: сама по себе ничего не делает, тратится по своему правилу или другой картой и уходит в изгнание."),
    ("квест", "Квест", "Карта-накопитель: копит заряды от обычных действий, а на полном запасе даёт сильный эффект."),
    ("форм", "Форма", "Временная карта-токен 0 стоимости с Изгнанием: генераторы создают Формы, а сведение, дублирование и Гармония собирают из них связки."),
    ("пут", "Путы", "Стаки на враге (до 10): карты Охотницы [Путы] усиливаются ими, а «Тень луны» тратит все Путы цели."),
    ("ритм", "Ритм", "Карты [Ритм] задают мотив; пейоффы повторяют последнюю [Ритм]-карту или усиливаются вслед за ней."),
    ("после [ритм", "После [Ритм]", "Условие: предыдущая сыгранная карта была с тегом [Ритм]."),
    ("сила до", "Постоянство", "Карта до конца боя: после розыгрыша не уходит в сброс."),
    ("постоян", "Постоянство", "Карта до конца боя: после розыгрыша не уходит в сброс."),
    ("оборон", "Оборона", "Половина защиты, что осталась к концу хода, переходит на следующий ход."),
    ("скован", "Скован", "Волхв: если в начале хода враг стоит вплотную, за ход можно отойти только на 1 клетку."),
    ("с ходу", "С ходу", "Враг, прошедший к герою больше половины своего хода, бьёт вполсилы."),
    ("хор", "Хор", "Смысл свитка исполняет выбранная статуя, а потом все остальные — каждая сама, по ближайшей цели."),
    ("переклич", "Перекличка", "Второй смысл свитка исполняет другая статуя — та, что ближе к Волхву; цель — сама."),
    ("атак", "Атака", "Смысл свитка Волхва: статуя бьёт врага. Как и куда — решает её бог."),
    ("движен", "Движение", "Смысл свитка Волхва: бог двигает врагов или Волхва."),
    ("проклят", "Проклятие", "Смысл свитка Волхва: бог ослабляет врага — мороз, яд, слабость, оглушение."),
    ("призыв", "Призыв", "Смысл свитка Волхва: слуга бога появляется рядом со статуей на несколько ходов."),
    ("горени", "Горение", "В начале хода носителя: урон по числу стаков мимо защиты, затем −1 стак. Вода гасит "
                          "горение; огонь по мокрому — пар (мокрый просто высыхает)."),
    ("яд", "Яд", "В начале хода носителя: урон по числу стаков мимо защиты. До 4 стаков теряет 1, на 5+ вскипает: урон ×2, затем стаков вдвое меньше. Попадание выстрела по отравленному добавляет +1 Яд."),
    ("вскип", "Вскипание", "Яд на 5+ стаках в начале хода носителя наносит двойной урон и оставляет половину стаков."),
    ("вуал", "Вуаль", "Серебряная вуаль Наёмника: защита от карты даёт 1 стак (до 3). Каждый стак усиливает атаки от защиты на 20%; карты-разряды тратят стаки."),
    ("заряд", "Заряд", "Заряды Наёмника (до 3): карты [Заряд] копят их и тратят на усиления. Тренировочный столб кормится картами и тоже даёт Заряды."),
    ("столб", "Тренировочный столб", "Объект на клетке: разыгрывая [Удар] вплотную, можно скормить ему карту из руки (изгнать) — "
                                      "1 Заряд и +1 Закалка (до 3). На 3 Закалке столб разлетается: 5 урона и Надлом 2 "
                                      "врагам рядом, тебе 2 Заряда и карта."),
    ("мороз", "Мороз", "Копится; на 10 цель сковывает льдом — пропускает ход. Холод по мокрому — сразу лёд."),
    ("мокр", "Мокрый", "2 хода. Молния по мокрому — урон ×2; холод — сразу лёд; гасит горение."),
    ("слабост", "Слабость", "Удары носителя слабее на 25%. −1 в конце его хода."),
    ("уязвим", "Уязвимость", "Носитель получает от ударов на 50% больше. −1 в конце его хода."),
    ("оглуш", "Оглушение", "Враг пропускает своё следующее намерение."),
    ("метк", "Метка", "Следующий удар по цели наносит +N урона, затем метка снимается."),
    ("толч", "Толчок", "Сдвинуть цель от себя на N клеток. Упёрлась в стену или в другого — столкновение."),
    ("притян", "Притянуть", "Подтянуть цель к себе на N клеток. Упёрлась — столкновение."),
    ("столкнов", "Столкновение", "Толкнутый упёрся: 3 урона за каждую клетку, которую он не прошёл, — ему и тому, в "
                                 "кого врезался. Пропасть — падение."),
    ("шип", "Шипы", "До конца хода: кто ударит вас вплотную, получит N урона."),
    ("отскок", "Отскок", "Отпрыгнуть от цели на N клеток по прямой."),
    ("корн", "Корни", "Цель не может двигаться N ходов (бить, если достаёт, может)."),
    ("враг", "Враг", "Противник на поле; условие «Врагов не больше N» считает живых."),
    ("капкан", "Капкан", "Ловушка на клетке: враг, наступивший на неё, получает урон и останавливается."),
    ("разгон", "Разгон", "Наёмник: каждая пройденная клетка даёт +1 (до 5). Следующий удар получает бонус и тратит "
                         "разгон; от 3 — толкает на клетку дальше. Гаснет в конце хода. Условие «Разгон N» — у вас "
                         "не меньше N разгона."),
    ("раздут", "Раздуть", "Простое действие Пиромантки: прибавить жар бесплатно."),
    ("жар", "Жар", "Пиромантка платит жаром, а не энергией: +1 в начале хода. Уровень карты (колесо) — сколько "
                   "жара потратить. Выше порога в конце хода — перегрев: 2 урона за каждый лишний жар."),
    ("подж", "Поджечь", "Клетки горят: кто стоит или входит — получает горение 2. Пиромантка на своём огне не горит."),
    ("сгора", "Сгорает", "После основного применения карта уходит до конца боя."),
    ("защит", "Защита", "Поглощает урон от ударов (не от горения и яда). Спадает в начале вашего следующего хода."),
    ("сил", "Мощь", "+N к урону каждого удара до конца боя."),
    ("энерги", "Энергия", "Плата за основное применение карты; восполняется каждый ход."),
    ("шаг", "Шаг", "Пройти до N клеток, обходя препятствия (по диагонали — тоже одна клетка)."),
    ("рывок", "Рывок", "Пройти по прямой до N клеток."),
    ("дальност", "Дальность", "Насколько далеко цель, в клетках (по диагонали — тоже одна клетка)."),
    ("стрел", "Стрела", "Охотница: временная карта за 0 энергии — выстрел. В колоду не уходит."),
    ("лечени", "Лечение", "Восстановить N HP."),
    ("реакци", "Реакция", "Карту нельзя сыграть самому — она срабатывает только Откликом. Пока она в руке, "
                          "отклик на ход врага ждёт до вашего следующего хода; сработала — в сброс."),
    ("возврат", "Возврат", "Условие выполнено — после розыгрыша карта возвращается в руку (можно сыграть снова)."),
    ("закалк", "Закалка", "После розыгрыша урон и защита этой карты растут до конца боя."),
    ("следующ", "Следующая карта", "Бонус к урону следующей карты с этим тегом в этот ход; тратится."),
    ("убийств", "Убийство", "Отклик: срабатывает, когда вы убили врага."),
    ("получил", "Получил удар", "Отклик: срабатывает, когда враг ударил вас. Карта ждёт в руке весь ход врага."),
    ("щитом", "Под щитом", "У вас не меньше N защиты. (Цель со щитом — у цели есть защита.)"),
    ("сам", "Сам ранен", "У вас меньше половины HP."),
    ("один", "Один на один", "Рядом с вами ровно один враг."),
    ("спиной", "Спиной к стене", "Рядом с вами стена, препятствие или край поля."),
    ("оглушённ", "По оглушённому", "Цель оглушена (пропустит намерение)."),
    ("ослабленн", "По ослабленному", "На цели слабость."),
    ("уязвимом", "По уязвимому", "На цели уязвимость."),
    ("кровоточ", "По кровоточащему", "На цели кровотечение."),
    ("тин", "Тина", "Мусорная карта от врагов: занимает руку. Основное (1 энергия) — отскрести, карта сгорает."),
    ("печать", "Печать", "Карту нельзя сыграть основным, пока условие не выполнено. Простое применение — всегда можно."),
    ("отклик", "Отклик", "Карта в руке срабатывает сама и бесплатно, когда условие выполнено (раз за ход); "
                         "остаётся в руке."),
    ("задел", "Задел", "Если к концу хода условие выполнено, карта остаётся в руке на следующий ход."),
    ("вдохнов", "Вдохновение", "Активно до конца хода, если карта пришла из добора вне стартовой раздачи. Возврат в руку не считается."),
    ("трофей", "Трофей", "При убийстве врага героем возвращается из сыгранных карт или сброса, если есть место в руке."),
    ("фаза", "Фаза", "Каждая карта, наложившая Кровотечение, даёт Лунному серпу одну фазу. Бонусы на 3 и 6 складываются."),
    ("серия ", "Серия", "Номер основной карты одного типа подряд. Смена типа или четвёртая карта начинает новую серию. Между ходами серия сохраняется."),
    ("сери", "Серия", "За этот ход уже сыграно N карт основным (простое применение не считается)."),
    ("вслед", "Вслед за", "Предыдущая карта, сыгранная основным в этот ход, — с этим тегом."),
    ("резонанс", "Резонанс", "За этот ход сыграно основным N карт с этим тегом."),
    ("перв", "Первая", "Это первая карта хода, сыгранная основным."),
    ("ва-банк", "Ва-банк", "После розыгрыша у вас не осталось энергии (у Пиромантки — жара)."),
    ("вплотную", "Вплотную", "Цель стоит рядом с вами."),
    ("издалека", "Издалека", "Цель не ближе N клеток."),
    ("разбег", "С разбега", "За этот ход вы прошли не меньше N клеток (любыми картами)."),
    ("вплотную", "Враг вплотную", "Отклик: враг подошёл к вам вплотную в свой ход — карта бьёт первой."),
    ("стен", "У стены", "За целью (по направлению от вас) стена, препятствие, край или другой юнит."),
    ("окружени", "В окружении", "Рядом с вами двое врагов или больше."),
    ("укрыти", "Из укрытия", "Вы стоите рядом с укрытием (камень, дерево, стена)."),
    ("горящ", "По горящему", "На цели горение."),
    ("отравленн", "По отравленному", "На цели яд."),
    ("помеченн", "По помеченному", "На цели метка."),
    ("ранен", "По раненому", "У цели меньше половины HP."),
    ("дар", "Дар", "Дар бога на карте — особое свойство (алтарь, награда стража), одно на карту. У свитка Волхва "
                        "Дар — смысл: бог усиливает Волхва или следующие свитки."),
    ("добыч", "Добыча", "Охотница (метка): по добыче +3 урона; добыча пала — +1 энергия, +1 карта, метка переходит."),
    ("фе", "Феи", "0–10 стаков, не гаснут в конце хода. Избыток сверх 10 даёт защиту. ^+N — прибавка фей, ^-N — трата."),
    ("порог", "Порог", "С какого количества фей включается усиленная версия карты. Ниже порога — базовый эффект, феи не тратятся."),
    ("усилен", "Усиление", "На пороге карта сжигает фей: атаки — до 2, остальные — 1, особые — 3/4/всех. Атака получает +3 урона за каждую фею, остальные — свой бонус."),
    ("прививк", "Прививка", "Крепится к карте в руке. Хозяин получает Сохранение. После основного применения прививки срабатывают по порядку. На карте помещаются три разных прививки."),
    ("сборк", "Сборка", "Части оружия рассыпаны по колоде и сбросу и приходят в руку при доборе. Когда все части собраны, они заменяются оружием; после розыгрыша оружие изгоняется."),
    ("растен", "Растение", "Семя занимает клетку, имеет 2 HP и растёт в конце хода. При созревании срабатывает и исчезает; порог фей ускоряет рост."),
    ("сад", "Сад", "На поле есть растение или зверь — условие карт эльфа."),
    ("позиц", "Позиция", "Карта сыграна N-й в этом ходу: 1 — первая, 2 — вторая и так далее."),
    ("нетронут", "Нетронутая", "У цели полное здоровье."),
    ("рук", "Рука", "Условие: в руке не больше N карт."),
    ("звер", "Зверь", "Призванный зверь занимает клетку и действует сам. Один живой зверь каждого вида; HP и сила фиксируются при призыве."),
    ("пыльцев", "Пыльцевое облако", "Зона на поле: враги в ней получают слабость, эльф получает фей."),
    ("поле", "Поле", "Карта создаёт объект или зону на поле: кольцо, семя, стену."),
    ("ветер", "Ветер", "Ветреная зона: пока вы стоите в ней, выстрелы по вам наносят вполсилы."),
    ("ветр", "Ветер", "Ветреная зона: пока вы стоите в ней, выстрелы по вам наносят вполсилы."),
    ("связ", "Связь", "Парная карта: пока в руке есть другая [Связь], обе получают бонус."),
    ("скидк", "Скидка", "Карта стоила меньше энергии. Условие «Со скидкой» срабатывает, если цена была снижена."),
    ("повтор", "Повтор", "Карта повторяется или даёт дополнительный удар при условии."),
    ("казн", "Казнь", "Цель ниже указанного процента HP погибает."),
    ("цел", "Цель", "Враг или герой, которого выбирает карта; условие проверяется по выбранной цели."),
    ("осколк", "Осколки", "Врагам рядом с целью достаётся часть урона."),
    ("чары", "Чары", "Школа заклинаний эльфа. Тег для условий и фильтров."),
    ("наведен", "Наведение", "В начале хода 50% шанс скидки 1. При 6 феях скидка всегда."),
    ("инициац", "Инициация", "В начале боя карта лежит на верху колоды."),
    ("тишин", "Тишина", "При сбросе карта срабатывает и остаётся в Used до конца хода."),
    ("благослов", "Благословение", "При сбросе даёт защиту, если текущая защита ниже 30% максимального HP."),
    ("мимолёт", "Мимолётная", "Если карта осталась в руке в конце хода, она изгоняется."),
    ("финал", "Финал", "После розыгрыша карта заканчивает ход."),
    ("изгнание 2", "Изгнание 2", "После второго основного розыгрыша карта изгоняется."),
    ("неактивир", "Неактивируемая", "Карту нельзя разыграть вручную: её эффекты срабатывают по событию."),
    ("дроблен", "Дробление", "Урон по цели со щитом увеличен на 20%."),
    ("только по прямой", "Только по прямой", "Удар идёт по горизонтали или вертикали."),
    ("только", "Только по прямой", "Удар идёт по горизонтали или вертикали."),
    ("прямой", "Только по прямой", "Удар идёт по горизонтали или вертикали."),
    ("пробивает", "Пробивает всех на линии", "Снаряд летит по линии и задевает всех врагов на пути."),
    ("линии", "Пробивает всех на линии", "Снаряд летит по линии и задевает всех врагов на пути."),
    ("растёт в руке", "Растёт в руке", "Карта усиливается, пока лежит в руке."),
    ("растёт", "Растёт в руке", "Карта усиливается, пока лежит в руке."),
    ("руке", "Растёт в руке", "Карта усиливается, пока лежит в руке."),
    ("до конца боя", "До конца боя", "Эффект действует весь бой."),
    ("боя", "До конца боя", "Эффект действует весь бой."),
    ("преследован", "Преследование", "Запас преследования: после удара карта [Преследование] делает дополнительный выстрел по той же цели."),
    ("цепочк", "Цепочка", "Когда условие выполнено, карта сама играется из руки раз за ход, без оплаты."),
    ("удар", "Удар", "Урон вплотную: дальность 1, подход к врагу или удар по соседям."),

]


TAG_INFO = {
    "Вдохновение": "Бонус, если в этот ход карта получена дополнительным добором. Стартовая рука и возврат не считаются.",
    "Трофей": "Убийство врага героем возвращает карту из сыгранных или сброса, если есть место в руке.",
    "Удар": "Урон вплотную: дальность 1, подход к врагу или удар по соседям.",
    "Выстрел": "Дальний урон (стрелы, болты).",
    "Область": "Урон или эффект по области: несколько клеток или соседние враги.",
    "Сохранение": "Карта остаётся в руке в конце хода.",
    "Слияние": "Два одинаковых духа одного ранга в руке сливаются в духа следующего ранга. Предел — III.",
    "Преследование": "Запас преследования: карта [Преследование] после удара делает дополнительный выстрел по той же цели.",
    "Огонь": "Горение, поджог, жар Пиромантки.",
    "Шаг": "Карта двигает героя: шаг, рывок, подход, отскок.",
    "Ветер": "Ветреная зона: пока вы стоите в ней, выстрелы по вам наносят вполсилы.",
    "Защита": "Карта даёт защиту.",
    "Толчок": "Толчок, притягивание, столкновения.",
    "Шипы": "Ответный урон тем, кто бьёт вплотную: шипы и контратака.",
    "Кровь": "Кровотечение врагов, плата здоровьем, сила от ран.",
    "Создание": "Карта создаёт временные карты в руку.",
    "Дух": "Созданный в бою дух или элементаль. Карты Пиромантки могут учитывать разыгранных духов.",
    "Изгнание": "Карта изгоняет карты из руки (Силы «при изгнании» это ценят).",
    "Тишина": "При сбросе карта срабатывает и остаётся в Used до конца хода.",
    "Клич": "Сила себе, слабость и уязвимость врагам.",
    "Метка": "Метка: следующий удар по цели сильнее.",
    "Яд": "Яд: в начале хода цели наносит урон по числу стаков мимо защиты. До 4 стаков теряет 1 стак, на 5+ вскипает: урон удваивается, стаки уменьшаются вдвое. Попадание выстрела по отравленной цели добавляет +1 Яд.",
    "Ловушка": "Капканы и корни.",
    "Комбо": "Карта считает или строит серию розыгрышей за ход.",
    "Резонанс": "Когда условие выполнено, карта разыгрывается ещё раз. Своего эффекта у резонанса нет.",
    "Повтор": "Карта повторяется или даёт дополнительный удар при условии.",
    "Цепочка": "Когда условие выполнено, карта сама играется из руки раз за ход, без оплаты.",
    "Свиток": "Карта Волхва: её смысл исполняет статуя бога.",
    "Атака": "Смысл свитка: статуя наносит урон.",
    "Оборона": "Смысл свитка: статуя даёт щит или защиту.",
    "Движение": "Смысл свитка: статуя двигает героя, врагов или статую.",
    "Проклятие": "Смысл свитка: статуя ослабляет или оглушает врага.",
    "Дар": "Смысл свитка: статуя усиливает героя или следующий свиток.",
    "Призыв": "Смысл свитка: статуя зовёт слугу бога.",
    "Хор": "Свиток, который исполняют несколько статуй или который повторяется.",
    "Фея": "Феи 0–10; карта усиливается на пороге и сжигает фей. ^+N — прибавка, ^-N — трата.",
    "Чары": "Школа заклинаний эльфа.",
    "Растение": "Семя на поле/карте; растёт и созревает.",
    "Зверь": "Призванный помощник; один живой зверь каждого вида.",
    "Связь": "Парная карта: пока в руке есть другая [Связь], обе получают бонус.",
    "Прививка": "До трёх разных на карте в руке. Срабатывают по порядку после её основного применения.",
    "Поле": "Создаёт объект или зону на поле.",
    "Сборка": "Части оружия собираются в руке в одно оружие.",
    "Натиск": "Школа и тег Наёмника: движение, Разгон, тараны и толчки.",
    "Стойка": "Школа и тег Наёмника: защита, контратака, шипы и удары щитом или телом.",
    "Надлом": "Стаки на враге: столкновение со стеной, краем или юнитом наносит +N урона и тратит 1 стак.",
    "Прицел": "Состояние Охотницы: следующий дальний выстрел ×2, затем тратится. Тег точных дальних выстрелов.",
    "Гон": "Школа и тег Охотницы: Преследование, метки, кровотечение и Цепочки.",
    "Засада": "Школа и тег Охотницы: капканы, Уворот, укрытия и выстрелы с места.",
    "Вуаль": "Серебряная вуаль Наёмника: защита от карты даёт 1 стак (до 3). Каждый стак даёт +20% урона атакам от защиты; карты-разряды тратят стаки на усиление.",
    "Заряд": "Заряды Наёмника (до 3): карты [Заряд] копят их и тратят на усиления. Тренировочный столб кормится картами и тоже даёт Заряды.",
    "Форма": "Школа Форм: генераторы создают временные карты-Формы 0 стоимости с Изгнанием; карты [Форма] дублируют, сводят и усиливают их.",
    "Путы": "Стаки на враге (до 10): карты Охотницы [Путы] усиливаются ими, а «Тень луны» тратит все Путы цели.",
    "Токен": "Служебная карта-жетон: сама по себе ничего не делает, тратится по своему правилу или другой картой и уходит в изгнание.",
    "Квест": "Карта-накопитель: копит заряды от обычных действий, а на полном запасе даёт сильный эффект.",
}

# Алтарь тегов: школы + теги-правила, кроме «Уникальной».
ALTAR_SCHOOL_TAGS = ("fire", "strike", "shot", "area", "step", "block", "push", "blood", "shout",
                     "mark", "poison", "trap", "combo", "repeat", "pursuit", "thorns", "field", "wind")
# Прямые правила карты: при наложении включают и правило.
RULE_TAGS = frozenset({"retain", "exhaust", "exhaust_2", "exhaust_3", "ephemeral", "finale",
                       "merge", "linked", "quietus", "lead", "blessing", "initiation"})
ALTAR_RULE_TAGS = ("retain", "exhaust", "exhaust_2", "exhaust_3", "ephemeral", "finale",
                   "merge", "linked", "quietus", "lead", "blessing", "initiation",
                   "chain", "resonance")
ALTAR_TAGS = ALTAR_SCHOOL_TAGS + tuple(t for t in ALTAR_RULE_TAGS if t not in ALTAR_SCHOOL_TAGS)
# Приоритет в предложении: хотя бы один тег-правило/условие из трёх.
ALTAR_PRIORITY_TAGS = RULE_TAGS | {"chain", "resonance"}
ALTAR_TAG_TEXT = {
    "fire": "Считается огненной: горение, поджог, жар.",
    "strike": "Считается ударом вплотную.",
    "shot": "Считается дальним выстрелом.",
    "area": "Считается областью.",
    "step": "Считается движением или рывком.",
    "block": "Считается защитой.",
    "push": "Считается толчком и столкновением.",
    "blood": "Считается кровью и кровотечением.",
    "shout": "Считается кличем.",
    "mark": "Считается меткой.",
    "poison": "Считается ядом.",
    "trap": "Считается ловушкой или корнями.",
    "combo": "Считается комбо и серией.",
    "repeat": "Считается повтором.",
    "pursuit": "Считается преследованием.",
    "thorns": "Считается шипами или контратакой.",
    "field": "Считается полем или зоной.",
    "wind": "Считается ветром.",
    "retain": "Правило: карта остаётся в руке в конце хода.",
    "exhaust": "Правило: изгоняется после розыгрыша.",
    "exhaust_2": "Правило: изгоняется после 2 розыгрышей.",
    "exhaust_3": "Правило: изгоняется после 3 розыгрышей.",
    "ephemeral": "Правило: уходит из руки в конце хода.",
    "finale": "Правило: после розыгрыша сразу конец хода.",
    "merge": "Правило: карта участвует в слиянии.",
    "linked": "Правило: карта связана с парной.",
    "quietus": "Правило: срабатывает при сбросе.",
    "lead": "Правило: карта готовит следующую.",
    "blessing": "Правило: карта даёт благословение.",
    "initiation": "Правило: карта открывает инициацию.",
    "chain": "Тег-условие: без условия карта не играет сама.",
    "resonance": "Тег-условие: без условия карта не повторяется.",
}


def lookup(word, style="k"):
    """Описание выделенного слова на карте: (название, текст) или None. style «g» — тег."""
    w = word.lower().strip(" .,:;()!")
    if style == "g":
        for tag, info in TAG_INFO.items():
            if w == tag.lower():
                return f"Тег: {tag}", info + " Условия вроде «Вслед за [" + tag + "]» и «Резонанс " + tag +                     " N» считают такие карты."
    for candidate in (w, *w.split()):
        for stem, name, expl in GLOSSARY:
            if candidate.startswith(stem):
                return name, expl
    return None


def keywords(card):
    """Ключевые слова карты (все стороны и уровни) с пояснениями: [(название, текст)]."""
    d = card.d
    texts = [phrase(d["main"], d.get("exhaust")), phrase(d["alt"]), card_extras(d)] + \
        [phrase(L["main"]) for L in card.levels]
    if card.divine:
        texts.append("*Дар*")
    out, seen = [], set()
    for t in texts:
        for w in re.findall(r"\*([^*]+)\*", t.replace("~", "*")):
            w = w.lower().strip(" .,:")
            for stem, name, expl in GLOSSARY:
                if w.startswith(stem) or any(x.startswith(stem) for x in w.split()):
                    if name not in seen:
                        seen.add(name)
                        out.append((name, expl))
                    break
    return out


def plain(s):
    """Разметка → обычный текст (журнал боя)."""
    s = re.sub(r"\^([+-]?\d+|все)", lambda m: "феи " + m.group(1), s)
    return s.replace("{", "").replace("}", "").replace("*", "")


# ---------- карта ----------

OFFER = 3          # сколько вариантов прозрения предлагается
INSIGHT_CHANCE = 0.015  # шанс прозрения за основное применение карты
INSIGHT_PITY = 20       # после стольких неудач — гарантированное прозрение

CARD_RARITY_NAME = {0: "Базовая", 1: "Обычная", 2: "Необычная", 3: "Редкая", 4: "Легендарная"}
CARD_RARITY_COLOR = {0: (170, 170, 170), 1: (190, 190, 170), 2: (120, 210, 170),
                     3: (120, 170, 255), 4: (235, 160, 255), 5: (255, 205, 90)}
CARD_TIER_WEIGHTS = {1: 55, 2: 28, 3: 13, 4: 4}
MIN_DECK = 12

# ---------- блистеры: закрытые наборы карт (нормальный режим) ----------

BLISTER_TIERS = ("basic", "rare", "epic")
BLISTER_INFO = {
    "basic": {
        "name": "Базовый блистер",
        "short": "Базовый",
        "price": 50,
        "odds": ((1, 70), (2, 25), (3, 5), (4, 0)),
        "guarantees": (2,),
        "color": (196, 146, 76),
    },
    "rare": {
        "name": "Редкий блистер",
        "short": "Редкий",
        "price": 100,
        "odds": ((1, 45), (2, 35), (3, 18), (4, 2)),
        "guarantees": (3,),
        "color": (82, 138, 238),
    },
    "epic": {
        "name": "Эпический блистер",
        "short": "Эпический",
        "price": 200,
        "odds": ((1, 10), (2, 35), (3, 40), (4, 15)),
        "guarantees": (3, 2),
        "color": (178, 92, 230),
    },
    "tag": {
        "name": "Теговый блистер",
        "short": "Теговый",
        "price": 120,
        "odds": ((1, 55), (2, 30), (3, 13), (4, 2)),
        "guarantees": (2,),
        "color": (196, 146, 76),
        "cards": 3,
        "kind": "tag",
    },
    "rare_only": {
        "name": "Блистер редких",
        "short": "Редкий",
        "price": 250,
        "odds": ((3, 100),),
        "guarantees": (),
        "color": (82, 138, 238),
        "cards": 3,
        "kind": "rare_only",
    },
    "legendary_only": {
        "name": "Блистер легендарных",
        "short": "Легендарный",
        "price": 350,
        "odds": ((4, 100),),
        "guarantees": (),
        "color": (178, 92, 230),
        "cards": 1,
        "kind": "legendary_only",
    },
}
BLISTER_CARDS = 3
SPECIAL_BLISTER_TIERS = ("tag", "rare_only", "legendary_only")


def blister_odds_text(tier):
    """Шансы редкости строкой для витрины и закрытого пака."""
    info = BLISTER_INFO[tier]
    parts = [f"{CARD_RARITY_NAME[rarity]} {weight}%" for rarity, weight in info["odds"] if weight]
    return " · ".join(parts)


def blister_guarantee_text(tier):
    need = BLISTER_INFO[tier]["guarantees"]
    if not need:
        return "Без гарантии"
    words = []
    for rarity in need:
        word = CARD_RARITY_NAME[rarity].lower()
        words.append(word + "+")
    return "Гарантия: " + " и ".join(words)



def _bless_use(u, god):
    u = copy.deepcopy(u)
    if god.get("add_do"):
        u["do"] = list(u.get("do", [])) + copy.deepcopy(god["add_do"])
    if god.get("add_if"):
        u["if"] = list(u.get("if", [])) + copy.deepcopy(god["add_if"])
    if god.get("plus_reach"):
        for key in ("step", "dash", "reach", "range"):
            if key in u:
                u[key] += god["plus_reach"]
    if god.get("plus_damage"):                          # прибавка к удару карты (нет удара — свой удар)
        hit = next((o for o in u.get("do", []) if o["op"] == "damage"), None)
        if hit is not None:
            hit["n"] += god["plus_damage"]
        else:
            u["do"] = list(u.get("do", [])) + [{"op": "damage", "n": god["plus_damage"]}]
    return u


def bless(d, god):
    """Карта с даром бога: его действия и условия добавляются к основному применению (и ко всем уровням)."""
    d = dict(d, divine=god["id"], divine_name=god["name"])
    d["main"] = _bless_use(d["main"], god)
    if d.get("levels"):
        d["levels"] = [dict(L, main=_bless_use(L["main"], god)) for L in d["levels"]]
    return d


def god_fits(god, card):
    """Подходит ли дар карте: «needs» — цель (удар/выстрел), перемещение или дальность."""
    if card.divine:
        return False
    need = god.get("needs")
    u = card.d["main"]
    if need == "target":
        return u["target"] in ("enemy", "reach", "area")
    if need == "reach":
        return any(k in u for k in ("step", "dash", "reach", "range"))
    return True


def _merge(base, patch):
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if k == "label":
            continue
        out[k] = copy.deepcopy(v)
    return out


_ALL_DEFS = None


def card_def(cid):
    """Описание карты по id из data/deck/cards.json (для созданных карт — их видно при чтении)."""
    global _ALL_DEFS
    if _ALL_DEFS is None:
        _ALL_DEFS = load()["cards"]["cards"]
    return _ALL_DEFS.get(cid)


def created_ids(d):
    """Какие карты создаёт карта (add_card во всех применениях, уровнях, Силе, Отклике) — по порядку, без повторов."""
    out = []

    def scan(x):
        if isinstance(x, dict):
            if x.get("op") == "add_card":
                for cid in x.get("pool") or (x.get("card"),):
                    if cid and cid not in out:
                        out.append(cid)
            for v in x.values():
                scan(v)
        elif isinstance(x, list):
            for v in x:
                scan(v)
    scan({k: d.get(k) for k in ("main", "alt", "levels", "echo")})
    return out


# ---------- Мастерская: улучшение простого применения (квиз 2026-11-21) ----------

def _bump(ops, k=1):
    out = copy.deepcopy(ops)
    for o in out:
        if o.get("n"):
            o["n"] += k
    return out


def alt_options(d, hero=None):
    """Три улучшения простого применения карты: [(подпись, новое простое)]. Пусто — улучшать нечего (свитки
    Волхва, временные карты). Карте без простого Мастерская его даёт."""
    if d.get("meaning") or d.get("token") or d.get("status") or (d.get("main") or {}).get("target") == "copy_hand":
        return []
    a = d.get("alt") or NOALT
    t = a.get("target", "none")
    ops = list(a.get("do", []))
    names = [o["op"] for o in ops]
    B = {"op": "block", "n": 3}

    def me(*o):
        return {"target": "self", "do": list(o)}

    if t == "none":
        rider = {"merc": ("Простое: разгон 2", me({"op": "momentum", "n": 2})),
                 "hunter": ("Простое: метка 3", {"target": "enemy", "range": 5, "los": True,
                                                 "do": [{"op": "mark", "n": 3}]}),
                 "pyro": ("Простое: раздуть", me({"op": "heat", "n": 1}))}.get(
            hero, ("Простое: контратака 1", me({"op": "counter", "n": 1})))
        return [("Простое: шаг 1", {"target": "cell_step", "step": 1, "do": []}), ("Простое: защита 3", me(B)), rider]
    if t in ("cell_step", "cell_dash"):
        key = "step" if t == "cell_step" else "dash"
        return [("Дальше: шаг +1", dict(a, **{key: a.get(key, 1) + 1})),
                ("Под щитом: +3 защиты", dict(a, do=ops + [B])),
                ("С отпором: контратака 1", dict(a, do=ops + [{"op": "counter", "n": 1}]))]
    if t == "self" and names == ["heat"]:
        n = ops[0].get("n", 1)
        return [("Раздуть сильнее: +1 жар", me({"op": "heat", "n": n + 1})),
                ("Жар и щит: +3 защиты", me({"op": "heat", "n": n}, B)),
                ("Жар и пламя: горящим +1", me({"op": "heat", "n": n}, {"op": "burn_all", "n": 1}))]
    if t == "self" and "block" in names:
        return [("Крепче: +3 защиты", dict(a, do=_bump(ops, 3))),
                ("С шипами: шипы 3", dict(a, do=ops + [{"op": "thorns", "n": 3}])),
                ("С обороной", dict(a, do=ops + [{"op": "fort", "n": 1}]))]
    if t == "self":
        return [("Сильнее: числа +1", dict(a, do=_bump(ops, 1))),
                ("И щит: +3 защиты", dict(a, do=ops + [B])),
                ("И отпор: контратака 1", dict(a, do=ops + [{"op": "counter", "n": 1}]))]
    if t == "enemy" and "damage" in names:
        return [("Сильнее: +2 урона", dict(a, do=[dict(o, n=o["n"] + 2) if o["op"] == "damage" else o for o in ops])),
                ("С толчком: толчок 1", dict(a, do=ops + [{"op": "push", "n": 1}])),
                ("Пустить кровь: кровотечение 2", dict(a, do=ops + [{"op": "bleed", "n": 2}]))]
    if t == "enemy":
        return [("Сильнее: числа +1", dict(a, do=_bump(ops, 1))),
                ("Дальше: дальность +2", dict(a, range=a.get("range", 1) + 2)),
                ("Ослабить: слабость 1", dict(a, do=ops + [{"op": "weak", "n": 1}]))]
    return []


class HeroStats:
    """ATK/DEF/HP бесконечного режима. Карты считают урон и защиту от этих чисел."""

    XP_PER_LEVEL = 2
    HP_PER_LEVEL = 10
    STAT_PER_LEVEL = 1

    def __init__(self, max_hp=1):
        self.atk = 10
        self.dfn = 10
        self.level = 1
        self.xp = 0
        self.pending = 0
        self.max_hp = int(max_hp)

    def elite_xp(self):
        self.xp += 1
        while self.xp >= self.XP_PER_LEVEL:
            self.xp -= self.XP_PER_LEVEL
            self.pending += 1

    def boss_xp(self):
        self.pending += 2

    def choose(self, key):
        if key == "atk":
            self.atk += self.STAT_PER_LEVEL
        elif key == "def":
            self.dfn += self.STAT_PER_LEVEL
        elif key == "hp":
            self.max_hp += self.HP_PER_LEVEL
        self.level += 1
        self.pending = max(0, self.pending - 1)

    def state(self):
        return {"atk": self.atk, "dfn": self.dfn, "level": self.level, "xp": self.xp,
                "pending": self.pending, "max_hp": self.max_hp}

    @classmethod
    def from_state(cls, d):
        st = cls(d.get("max_hp", 1))
        st.atk = int(d.get("atk", 10))
        st.dfn = int(d.get("dfn", 10))
        st.level = int(d.get("level", 1))
        st.xp = int(d.get("xp", 0))
        st.pending = int(d.get("pending", 0))
        return st


STAT_DAMAGE_OPS = {"damage", "damage_nearest", "damage_rooted", "garden_aoe", "kill_echo",
                   "chain", "ricochet", "splash"}


def _stat_scale_card(d, stats):
    """Копия карты, где прямой урон/защита/лечение считаются от ATK/DEF/HP.

    В ops остаётся итоговое число, а в `_pct` — процент для текста карты.
    Цена, дальность, добор, шаг, статусы и энергия не масштабируются.
    """
    out = copy.deepcopy(d)

    def walk(x):
        if isinstance(x, dict):
            op = x.get("op")
            n = x.get("n")
            if isinstance(n, (int, float)) and n > 0:
                if op in STAT_DAMAGE_OPS:
                    pct = round(n * 10)
                    x["_pct"] = pct
                    x["n"] = max(1, round(stats.atk * pct / 100))
                elif op == "block":
                    pct = round(n * 10)
                    x["_pct"] = pct
                    x["n"] = max(1, round(stats.dfn * pct / 100))
                elif op == "heal":
                    pct = round(n)
                    x["_pct"] = pct
                    x["n"] = max(1, round(stats.max_hp * pct / 100))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(out)
    return out


class Card:
    _n = 0

    def __init__(self, cid, defs, tier=0, uses=0, picks=None, insight_ready=False, insight_misses=0, uid=None,
                 added_tags=(), party_owner=None, party_shared=False, seal=None):
        if uid is None:
            Card._n += 1
            self.uid = Card._n
        else:
            self.uid = int(uid)
            Card._n = max(Card._n, self.uid)
        self.cid = cid
        self.party_owner = party_owner
        self.party_shared = party_shared
        self.base = defs[cid]
        self.uses = uses                 # основные применения за забег (история карты)
        self.picks = list(picks or [])   # выбранные ветки прозрений по ступеням
        self.ready = bool(insight_ready) # прозрение выпало и ждёт выбора
        self.insight_misses = int(insight_misses)  # неудачи после прошлого прозрения
        self._lvl = None                 # Пиромантка: выбранный уровень карты (за сколько жара); None — сам
        self._spirit_rank = 1            # духи начинают бой с ранга I
        self._d = None
        self.divine = None               # дар бога (data/deck/gods.json) — поверх прозрения
        self.seal = seal                 # печать: второй слой после прозрения
        self._offer = None               # какие 3 варианта прозрения из 5 предложены (выбираются один раз)
        self.alt_up = None               # Мастерская: улучшенное простое применение (одно на карту)
        self.added_tags = tuple(added_tags)   # Алтарь тегов: теги поверх карты (эффект не меняют)
        self.preview = None              # бой: {"main": [реальный урон…], "alt": […]}; вне боя — None
        self.preview_cost = None
        self.heat_payment = False
        self._linked_spent = False
        self._temporary_rules = frozenset()
        self.graft_slots = ()           # текущий бой, по местам на рамке
        self.stats = None               # бесконечный режим: ATK/DEF/HP для процентных карт

    def add_tag(self, tag):
        """Алтарь: добавить карте тег-школу. Один тег на карту, эффект не меняется."""
        tag = tag_id(tag)
        if tag in ("unique", "unactivatable") or self.added_tags or tag in self.tag_ids:
            return False
        self.added_tags = tuple(sorted({*self.added_tags, tag}))
        self._d = None
        return True

    def preview_key(self):
        """Хэшируемый снимок preview для кэшей лиц карт."""
        p = self.preview or {}
        stats = None
        if self.stats is not None:
            stats = (self.stats.atk, self.stats.dfn, self.stats.max_hp, self.stats.level)
        return (stats, self.preview_cost, self.heat_payment, self.linked_spent, self.temporary_rules,
                self.graft_slots, self.added_tags, tuple(
                    (mode, tuple(v or ())) for mode, v in sorted(p.items())))

    @property
    def temporary_rules(self):
        return self._temporary_rules

    @temporary_rules.setter
    def temporary_rules(self, value):
        self._temporary_rules = frozenset(value)
        self._d = None

    @property
    def linked_spent(self):
        return self._linked_spent

    @linked_spent.setter
    def linked_spent(self, value):
        if self._linked_spent != value:
            self._linked_spent = value
            self._d = None

    @property
    def d(self):
        """Карта с прозрениями; у карты с уровнями main и cost — выбранного уровня."""
        if self._d is None:
            d = self.base
            for tier, k in enumerate(self.picks):
                d = _merge(d, self.base["growth"][tier]["options"][k])
            if ranks := card_ranks(d):
                rank = ranks[self.rank - 1]
                ill = d.get("spirit_ill", {}).get(self.spirit_rank, d.get("ill"))
                reactions = {**d.get("reactions", {}), **rank.get("reactions", {})}
                d = dict(d, main=rank.get("main", d["main"]), reactions=reactions, ill=ill)
                if "retain_do" in rank:
                    d["retain_do"] = rank["retain_do"]
            if self.divine:
                d = bless(d, self.divine)
            if d.get("levels"):
                lv = d["levels"][min(self.lvl, len(d["levels"]) - 1)]
                d = dict(d, main=lv["main"], cost=lv["heat"])
            if not d.get("alt"):
                d = dict(d, alt=NOALT)
            if self.alt_up is not None:
                d = dict(d, alt=self.alt_up)
            if self.linked_spent:
                d = dict(d, rules=[rule for rule in d.get("rules", ()) if rule != "linked"])
            if self.temporary_rules:
                d = dict(d, rules=[*d.get("rules", ()), *sorted(self.temporary_rules)])
            if self.added_tags:
                d = dict(d, tags=[*d.get("tags", ()), *self.added_tags])
                extra_rules = [t for t in self.added_tags if t in RULE_TAGS]
                if extra_rules:
                    d = dict(d, rules=[*d.get("rules", ()), *extra_rules])
            if self.seal:
                d = card_seals.apply_seal(d, self.seal)
            if self.stats is not None:
                d = _stat_scale_card(d, self.stats)
            self._d = d
        return self._d

    @property
    def tags(self):
        return [tag_label(t) for t in self.tag_ids]

    @property
    def tag_ids(self):
        return card_tag_ids(self.d)

    @property
    def levels(self):
        """Уровни карты (Пиромантка) — с учётом прозрений; пусто — обычная карта."""
        d = self.base
        for tier, k in enumerate(self.picks):
            d = _merge(d, self.base["growth"][tier]["options"][k])
        if self.divine:
            d = bless(d, self.divine)
        if self.seal:
            d = card_seals.apply_seal(d, self.seal)
        if self.stats is not None:
            d = _stat_scale_card(d, self.stats)
        return d.get("levels") or []

    @property
    def lvl(self):
        return 0 if self._lvl is None else self._lvl

    @lvl.setter
    def lvl(self, v):
        if v != self._lvl:
            self._lvl = v
            self._d = None

    @property
    def rank(self):
        return self._spirit_rank

    @rank.setter
    def rank(self, value):
        rank = max(1, min(value, len(card_ranks(self.base))))
        if rank != self._spirit_rank:
            self._spirit_rank = rank
            self._d = None

    spirit_rank = rank

    @property
    def spirit_rank_name(self):
        if not card_ranks(self.base):
            return ""
        labels = self.base.get("rank_labels", SPIRIT_ROMAN)
        return labels[self.rank - 1] if self.rank <= len(labels) else str(self.rank)

    @property
    def tier(self):
        return len(self.picks)

    @property
    def name(self):
        name = self.d["name"] + ("+" * self.tier if self.d["name"] == self.base["name"] else "")
        return f"{name} {self.spirit_rank_name}" if self.spirit_rank_name else name

    @property
    def cost(self):
        return self.d["cost"]

    @property
    def uses_heat(self):
        return self.heat_payment or bool(self.levels)

    @property
    def cost_label(self):
        if self.d.get("x_cost"):
            return "X"
        return self.cost if self.preview_cost is None else self.preview_cost

    @property
    def rarity(self):
        return int(self.d.get("rarity", 1))

    @property
    def rarity_name(self):
        return self.d.get("grove_rarity", CARD_RARITY_NAME.get(self.rarity, CARD_RARITY_NAME[1]))

    @property
    def category(self):
        return self.d.get("category", "hero")

    def text(self, mode):
        return plain(phrase(self.d[mode]))

    def growth_next(self):
        g = self.base.get("growth", [])
        return g[self.tier] if self.tier < len(g) else None

    def insight_ready(self):
        return self.growth_next() is not None and self.ready

    def insight_progress(self):
        """Заполнение полоски до гарантии (сам шанс — 1.5% за основное применение)."""
        if self.insight_ready():
            return 1.0
        return min(1.0, self.insight_misses / INSIGHT_PITY)

    def offer(self):
        """Какие варианты прозрения предложены: 3 случайных из 5 (как эпифании CZN), один раз на карту."""
        g = self.growth_next()
        if g is None:
            return []
        if self._offer is None:
            n = len(g["options"])
            # Не завязываемся на глобальный uid: открытие атласа/просмотра карты не должно
            # менять будущие предложения прозрений (--seed обязан оставаться воспроизводимым).
            rng = random.Random(f"{self.cid}:{self.tier}:{tuple(self.picks)}")
            self._offer = sorted(rng.sample(range(n), min(OFFER, n)))
        return self._offer

    def all_options(self):
        """Все варианты ближайшего прозрения (атлас): [(подпись, карта после выбора)]."""
        g = self.growth_next()
        if g is None:
            return []
        out = []
        for k, opt in enumerate(g["options"]):
            c = Card(self.cid, {self.cid: self.base}, uses=self.uses, picks=self.picks + [k])
            c.divine = self.divine
            c.seal = self.seal
            c.stats = self.stats
            out.append((opt.get("label", f"Ветка {k + 1}"), c))
        return out

    def options(self):
        """Предложенные варианты ближайшего прозрения: [(подпись, карта после выбора)]."""
        all_opts = self.all_options()
        return [all_opts[k] for k in self.offer()] if all_opts else []

    def alt_options(self, hero=None):
        """Мастерская: варианты простого — [(подпись, карта после улучшения)]; уже улучшено — пусто."""
        if self.alt_up is not None:
            return []
        out = []
        for label, alt in alt_options(self.d, hero):
            c = Card(self.cid, {self.cid: self.base}, uses=self.uses, picks=self.picks,
                     party_owner=self.party_owner, party_shared=self.party_shared)
            c.divine = self.divine
            c.seal = self.seal
            c.alt_up = alt
            c.stats = self.stats
            out.append((label, c))
        return out

    def upgrade_alt(self, alt):
        self.alt_up = alt
        self._d = None

    def choose(self, i):
        """Выбрать i-й из предложенных вариантов."""
        self.pick(self.offer()[i])

    def pick(self, k):
        self.picks.append(k)
        self.ready = False
        self.insight_misses = 0
        self._offer = None
        self._d = None

    def bless(self, god):
        """Дар бога: одно на карту."""
        self.divine = god
        self._d = None


# ---------- слияние карт ----------

FUSION_MAX_LAYER = 3
FUSION_BLOCK_TARGETS = {"cell_step", "cell_dash", "reach", "cell_any", "plant", "plant_ally",
                        "hand_retain", "hand_other", "hand_attach", "hand_link",
                        "ballista_place", "ballista_load", "ballista_fire", "copy_hand",
                        "statue", "none"}
FUSION_BLOCK_OPS = {"plant", "beast", "attach", "blueprint", "ballista_place", "ballista_load",
                    "ballista_fire", "copy_hand", "stance", "auto_end"}


def _fusion_layer(card):
    return int((card.base.get("fusion") or {}).get("layer", 0))


def _fusion_sources(card):
    return list((card.base.get("fusion") or {}).get("sources") or [card.cid])


def _ops_contain(ops, names):
    for op in ops or ():
        if not isinstance(op, dict):
            continue
        if op.get("op") in names:
            return True
        for value in op.values():
            if isinstance(value, list) and _ops_contain(value, names):
                return True
            if isinstance(value, dict) and _ops_contain([value], names):
                return True
    return False


def fusion_block(run, card):
    """Почему карту нельзя положить в кузню слияния; None — можно."""
    if run is None or not getattr(run, "endless", False):
        return "слияние доступно только в Бездне"
    if card not in run.album:
        return "карты нет в альбоме"
    d = card.base
    if d.get("category") == "token" or d.get("token") or d.get("status") or d.get("battle_only"):
        return "токены и служебные карты не сливаются"
    if d.get("unactivatable") or d.get("auto_end"):
        return "эта карта не разыгрывается обычным способом"
    if d.get("x_cost"):
        return "X-цена не сливается"
    if d.get("levels"):
        return "карты с уровнями жара не сливаются"
    main = d.get("main") or {}
    if d.get("type") == "power" or main.get("power"):
        return "силы не сливаются"
    if main.get("target") in FUSION_BLOCK_TARGETS:
        return "движение, призывы и выбор карт не сливаются"
    if _ops_contain(main.get("do"), FUSION_BLOCK_OPS):
        return "призывы и установки не сливаются"
    if _fusion_layer(card) >= FUSION_MAX_LAYER:
        return f"предел {FUSION_MAX_LAYER} слоёв"
    return None


def fusion_pair_block(run, a, b):
    if a is b or a.uid == b.uid:
        return "нужны две разные карты"
    for card in (a, b):
        why = fusion_block(run, card)
        if why:
            return why
    if max(_fusion_layer(a), _fusion_layer(b)) + 1 > FUSION_MAX_LAYER:
        return f"предел {FUSION_MAX_LAYER} слоёв"
    if a in run.deck and b in run.deck and len(run.deck) <= MIN_DECK:
        return "в колоде останется меньше 12 карт"
    return None


def _fuse_name(a, b):
    na = str(a.base.get("name") or a.name).split("+")[0].strip()
    nb = str(b.base.get("name") or b.name).split("+")[0].strip()
    if na.lower() == nb.lower():
        return na
    return f"{na} + {nb}"


def _shrink_use(use, factor=0.75):
    use = copy.deepcopy(use or {})

    def walk(x):
        if isinstance(x, dict):
            if x.get("op") in STAT_DAMAGE_OPS | {"block", "heal"}:
                n = x.get("n")
                if isinstance(n, (int, float)) and n > 0:
                    x["n"] = max(1, round(n * factor))
            for value in x.values():
                walk(value)
        elif isinstance(x, list):
            for value in x:
                walk(value)

    walk(use)
    return use


def _fuse_value(a, b):
    """Слить значения одинаковых свойств, сохраняя вклад обоих источников."""
    if a is None or a == "":
        return copy.deepcopy(b)
    if b is None or b == "":
        return copy.deepcopy(a)
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a or b)
    if isinstance(a, dict) and isinstance(b, dict):
        out = copy.deepcopy(a)
        for key, value in b.items():
            out[key] = _fuse_value(out[key], value) if key in out else copy.deepcopy(value)
        return out
    if isinstance(a, list) and isinstance(b, list):
        return copy.deepcopy(a) + copy.deepcopy(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return max(a, b)
    return copy.deepcopy(a)


def _fuse_event(a, b):
    """Отклик/цепочка: при общем триггере объединяем действия, иначе оставляем первый."""
    if not a:
        return copy.deepcopy(b) if b else None
    if not b:
        return copy.deepcopy(a)
    if isinstance(a, dict) and isinstance(b, dict):
        if any(a.get(k) != b.get(k) for k in ("on", "when", "aim") if k in a or k in b):
            return copy.deepcopy(a)
    return _fuse_value(a, b)


def _fuse_use(a, b, cheap=False):
    a = _shrink_use(a) if cheap else copy.deepcopy(a or {})
    b = _shrink_use(b) if cheap else copy.deepcopy(b or {})
    ta, tb = a.get("target"), b.get("target")
    if ta == "area" or tb == "area":
        target = "area"
    elif ta == "enemy" or tb == "enemy":
        target = "enemy"
    else:
        target = "self"
    out = {"target": target}
    if target == "area":
        ranges = [int(x.get("range", 0) or 0) for x in (a, b) if x.get("range")]
        radii = [int(x.get("radius", x.get("r", 0)) or 0) for x in (a, b) if x.get("radius") or x.get("r")]
        out["range"] = max(ranges or [5]) or 5
        out["radius"] = max(radii or [1]) or 1
    elif target == "enemy":
        out["range"] = max(1, int(max(a.get("range", 0) or 0, b.get("range", 0) or 0) or 1))
    for key in set(a) | set(b):
        if key in ("target", "range", "radius", "do"):
            continue
        if key in a and key in b:
            out[key] = _fuse_value(a[key], b[key])
        elif key in a:
            out[key] = copy.deepcopy(a[key])
        else:
            out[key] = copy.deepcopy(b[key])
    out["do"] = copy.deepcopy(a.get("do") or []) + copy.deepcopy(b.get("do") or [])
    return out


def _fuse_def(run, a, b):
    da, db = a.base, b.base
    total_cost = int(da.get("cost", 0) or 0) + int(db.get("cost", 0) or 0)
    cheap = total_cost > 4
    main = _fuse_use(da.get("main") or {}, db.get("main") or {}, cheap)
    alts = [x for x in (da.get("alt"), db.get("alt")) if x and x.get("do")]
    if alts:
        alt = _fuse_use(alts[0], alts[1] if len(alts) > 1 else {}, cheap)
    else:
        alt = copy.deepcopy(NOALT)
    tags = sorted(set(da.get("tags") or ()) | set(db.get("tags") or ()))
    rules = set(da.get("rules") or ()) | set(db.get("rules") or ())
    for src in (da, db):
        if src.get("retain"):
            rules.add("retain")
        if src.get("exhaust"):
            rules.add("exhaust")
    rules = [r for r in sorted(rules) if r not in ("auto_end", "unactivatable")]
    cids = _fusion_sources(a) + [cid for cid in _fusion_sources(b) if cid not in _fusion_sources(a)]
    ills = [da.get("ill") or db.get("ill")]
    ills_b = (db.get("fusion") or {}).get("ills") or [db.get("ill")]
    ills = [ills[0], (ills_b[0] if ills_b else None)]
    name = _fuse_name(a, b)
    out = {
        "name": name,
        "type": "attack" if da.get("type") == "attack" and db.get("type") == "attack" else "skill",
        "cost": min(4, total_cost),
        "rarity": max(int(da.get("rarity", 1) or 1), int(db.get("rarity", 1) or 1)),
        "category": "neutral" if da.get("category") == db.get("category") == "neutral" else "hero",
        "tags": tags,
        "rules": rules,
        "main": main,
        "alt": alt,
        "vfx": main.get("vfx"),
        "ill": ills[0] or ills[1],
        "fusion": {
            "sources": cids,
            "names": [da.get("name"), db.get("name")],
            "layer": max(_fusion_layer(a), _fusion_layer(b)) + 1,
            "ills": ills,
        },
    }
    reactions = {}
    for src in (da, db):
        for event, ops in (src.get("reactions") or {}).items():
            bucket = reactions.setdefault(event, [])
            for op in ops:
                if op not in bucket:
                    bucket.append(copy.deepcopy(op))
    if reactions:
        out["reactions"] = reactions
    for key in ("echo", "chain"):
        value = _fuse_event(da.get(key), db.get(key))
        if value:
            out[key] = value
    for key in ("keep", "temper", "then", "grow_end", "element", "retain_discount"):
        va, vb = da.get(key), db.get(key)
        value = _fuse_value(va, vb) if va is not None and vb is not None else copy.deepcopy(
            va if va is not None else vb)
        if value is not None and value != [] and value != {}:
            out[key] = value
    if da.get("flip") or db.get("flip"):
        out["flip"] = copy.deepcopy(da.get("flip") or db.get("flip"))
    if da.get("react") or db.get("react"):
        out["react"] = True
    if "unique" in tags or da.get("unique") or db.get("unique") or da.get("deck_unique") or db.get("deck_unique"):
        out["deck_unique"] = True
    return out


def fuse_preview(run, a, b):
    why = fusion_pair_block(run, a, b)
    if why:
        return None
    cid = f"__fused_preview_{a.uid}_{b.uid}"
    card = Card(cid, {cid: _fuse_def(run, a, b)})
    card.stats = run.stats
    return card


def fuse_commit(run, a, b):
    why = fusion_pair_block(run, a, b)
    if why:
        return None
    d = _fuse_def(run, a, b)
    run.fusion_seq += 1
    cid = f"__fused_{run.fusion_seq}"
    run.defs[cid] = d
    fused = Card(cid, run.defs)
    run.attach_card(fused)
    in_deck = [c for c in (a, b) if c in run.deck]
    if len(in_deck) == 2 and len(run.deck) <= MIN_DECK:
        run.defs.pop(cid, None)
        run.fusion_seq -= 1
        return None
    for c in (a, b):
        if c in run.album:
            run.album.remove(c)
        if c in run.deck:
            run.deck.remove(c)
        run.new_cards.discard(c.uid)
    run.album.append(fused)
    if in_deck:
        run.deck.append(fused)
    run.new_cards.add(fused.uid)
    run._mark_heat_payment([fused])
    return fused


# ---------- стартовая колода ----------

def hero_prefix(hero_id):
    return {"merc": "m_", "hunter": "h_", "pyro": "p_", "priest": "sc_", "elf": "e_"}.get(hero_id, "")


def basic_starter(data, hero_id):
    """6 базовых карт: 2 атаки, 2 защиты, 2 перемещения."""
    h = data["heroes"]["heroes"][hero_id]
    basic = h.get("basic") or {}
    out = []
    for role in ("attack", "defense", "movement"):
        cid = basic.get(role)
        if cid:
            out += [cid, cid]
    return out


def tier1_pool(data, hero_id):
    """Карты 1 тира, из которых игрок добирает 4 в стартовую колоду."""
    cards = data["cards"]["cards"]
    neutral = set(data["cards"].get("neutral", []))
    pref = hero_prefix(hero_id)
    out = []
    for cid, c in cards.items():
        if c.get("category") == "basic" or c.get("category") == "token":
            continue
        if c.get("rarity") != 1:
            continue
        if cid in neutral or cid.startswith(pref):
            out.append(cid)
    return out


def campaign_deck(data, hero_id, variant=None, target=22):
    """Готовая колода для испытаний: старт героя + классовые карты до target."""
    cards = data["cards"]["cards"]
    h = data["heroes"]["heroes"][hero_id]
    starter = list((h.get("starter_by_variant") or {}).get(variant) or h.get("starter") or [])
    used = set(starter)
    names = {cards[cid].get("name") for cid in starter if cid in cards}
    prefix = hero_prefix(hero_id)
    extra = []
    for cid, d in cards.items():
        if not cid.startswith(prefix) or cid in used:
            continue
        if d.get("category") in ("basic", "token") or d.get("token") or d.get("status") or d.get("battle_only"):
            continue
        if cid in BALLISTA_COMMANDS or d.get("name") in names:
            continue
        extra.append(cid)
    extra.sort(key=lambda cid: (cards[cid].get("rarity", 0), cards[cid].get("cost", 0),
                                cards[cid].get("name", "")))
    out = starter + extra[:max(0, target - len(starter))]
    if len(out) < target:
        for cid in data["cards"].get("neutral", []):
            if len(out) >= target:
                break
            d = cards.get(cid)
            if not d or cid in used or d.get("token") or d.get("status") or d.get("battle_only"):
                continue
            if d.get("category") in ("basic", "token") or d.get("name") in names:
                continue
            out.append(cid)
            used.add(cid)
            names.add(d.get("name"))
    return out


def deck_limit_reached(cid, defs, deck_ids):
    """Единственная карта — только одна копия в колоде (deck_unique — то же самое)."""
    d = defs.get(cid, {})
    return bool((d.get("deck_unique") or d.get("unique")) and cid in deck_ids)


# ---------- забег ----------

class Run:
    """Забег прототипа: герой, его HP и колода, номер боя."""

    def __init__(self, data=None, seed=None, hero="merc", variant=None, starter=None, difficulty="easy",
                 route=None, milestone=1, focus=None, prologue=False, all_unlocked=False, endless=False,
                 replace_mode=False):
        """hero — герой, variant — пассивка, starter — своя стартовая колода (10 карт).

        route — готовый маршрут глав (id или словари); по умолчанию три случайные главы.
        all_unlocked — отладочный режим: все вехи, фокус и печати доступны без прогресса.
        endless — бесконечный режим: своя карта, блистеры, сложность от дистанции.
        replace_mode — вариант Бездны: колода фиксированная, после боя новая карта обязана заменить старую.
        """
        self.data = data or load()
        self.endless = bool(endless)
        self.replace_mode = bool(replace_mode)
        self.deck_slots = 12 if self.replace_mode else None
        self.difficulty = difficulty
        self.prologue = bool(prologue)
        self.all_unlocked = bool(all_unlocked) or self.endless
        self.milestone = milestones.clamp(1 if (self.prologue or self.endless) else milestone)
        self.focus = None if (self.prologue or self.endless) else focus_mod.normalize(focus)
        if self.focus and not self.has_unlock("focus"):
            self.focus = None
        if self.prologue:
            route = ["swamp"]
        self.rng = random.Random(seed)
        self.defs = dict(self.data["cards"]["cards"])   # свой словарь: Волхву в него пишутся созданные свитки
        self.route = [] if self.endless else self.pick_route(route, random.Random(seed))   # отдельный поток: не сдвигает колоду и этажи
        h = self.data["heroes"]["heroes"][hero]
        self.hero_id = hero
        self.hero = h
        self.hero_name = h["name"]
        self.sprite = h["sprite"]
        self.max_hp = max(1, h["hp"] + self.milestone_cfg["max_hp"])
        self.hp = self.max_hp
        self.stats = HeroStats(self.max_hp) if self.endless else None
        self.variant = variant or (next(iter(h["passives"])) if h.get("passives") else None)
        chosen = list(starter) if starter else None
        if not chosen:
            chosen = (h.get("starter_by_variant") or {}).get(self.variant) or h["starter"]
        self.deck = [Card(cid, self.defs) for cid in chosen]
        self.normalize_ballista_deck()
        if self.uses_blisters:
            self._pad_starter()
        self.album = list(self.deck)     # все карты забега; в колоду берётся подмножество
        self.attach_stats(self.album)
        self._mark_heat_payment(self.album)
        self.blisters = []               # закрытые блистеры: ["basic", "rare", "epic", ...]
        self.special_bought = set()      # особые паки, купленные за забег: rare_only/legendary_only
        self.seals = []                  # отложенные печати: ["burn3", ...]
        self.deck_presets = {}           # сохранённые наборы колоды: {"a": [uid, ...], "b": [...]}
        self.new_cards = set()           # uid карт из свежих блистеров — для метки NEW в альбоме
        self.endless_distance = 0        # бесконечный режим: пройдено узлов
        self.endless_cycle = 0           # бесконечный режим: номер витка (страж — 7-й узел)
        self.fusion_seq = 0              # бесконечный режим: номер созданной гибридной карты
        self.fight = 0                   # сколько боёв выиграно
        self.result = None
        fl = self.data["enemies"]["floor"]
        self.gold = fl["start_gold"]
        self.depth = 0
        self.floor = None
        self.remove_price = self.data["enemies"]["shop"]["remove_price"]
        self.kills = 0
        self.god_xp = {}                 # Волхв: опыт богов за поход (свитки через их статуи) → уровни
        self.god_picks = {}              # Волхв: ветки богов — {бог: [("m", смысл) | ("a", № ауры)]}
        self.god_pending = []            # Волхв: новые уровни, ветка выбирается после боя — [(бог, уровень)]
        self.relics = []                 # реликвии (data/deck/relics.json) — словари с id
        if self.endless:
            from .floor import EndlessFloor
            self.depth = 1
            self.floor = EndlessFloor(self.data, self.rng, depth=1, replace_mode=self.replace_mode)
        else:
            self.next_floor()

    @property
    def uses_blisters(self):
        """Блистеры, альбом и колода без максимума — нормальный и бесконечный режимы."""
        return self.difficulty == "normal" or self.endless

    def attach_stats(self, cards):
        """Привязать ATK/DEF/HP к картам бесконечного режима."""
        if self.stats is None:
            return cards
        for card in cards:
            if isinstance(card, Card):
                card.stats = self.stats
                card._d = None
        return cards

    def attach_card(self, card):
        return self.attach_stats([card])[0] if card is not None else card

    def stats_changed(self):
        """Уровень/статы изменились — пересчитать лица и тексты карт."""
        if self.stats is None:
            return
        seen = set()
        for card in (*self.album, *self.deck):
            if card.uid in seen:
                continue
            seen.add(card.uid)
            card.stats = self.stats
            card._d = None

    def _pad_starter(self):
        """Нормальный режим начинает с 12 карт: добираем базовые, если набор героя короче."""
        basic = self.hero.get("basic") or {}
        extra = [basic.get("attack"), basic.get("defense"), basic.get("movement")]
        extra = [cid for cid in extra if cid in self.defs]
        while len(self.deck) < MIN_DECK and extra:
            self.deck.append(Card(extra[(len(self.deck) - 1) % len(extra)], self.defs))

    def normalize_ballista_deck(self):
        """Старые карты команд заменяет установка, повторные установки убирает."""
        replace = (self.hero_id == "hunter" and BALLISTA_CARD in self.defs
                   and not any(c.cid == BALLISTA_CARD for c in self.deck))
        deck = []
        seen = set()
        for card in self.deck:
            if card.cid in BALLISTA_COMMANDS:
                if not replace:
                    continue
                card = Card(BALLISTA_CARD, self.defs)
                replace = False
            if not deck_limit_reached(card.cid, self.defs, seen):
                deck.append(card)
                seen.add(card.cid)
        self.deck = deck

    def _album_ids(self):
        return [c.cid for c in (getattr(self, "album", None) or self.deck)]

    def _mark_heat_payment(self, cards):
        """Пиромантка платит жаром за любые карты, включая нейтральные и базовые."""
        if self.hero_id == "pyro":
            for card in cards:
                card.heat_payment = True

    def add_blister(self, tier):
        if tier in BLISTER_INFO:
            self.blisters.append(tier)
            return True
        return False

    def open_blister(self, index=None, tier=None):
        """Вскрыть блистер: убрать из инвентаря, бросить 3 карты и положить их в альбом."""
        if isinstance(index, str) and tier is None:
            tier, index = index, None
        if not self.blisters:
            return None
        if index is None:
            if tier not in self.blisters:
                return None
            index = self.blisters.index(tier)
        if not (0 <= index < len(self.blisters)):
            return None
        tier = self.blisters[index]
        if BLISTER_INFO.get(tier, {}).get("kind") and not self.blister_available(tier):
            return None
        self.blisters.pop(index)
        cards = self.roll_blister(tier)
        self.album.extend(cards)
        self._mark_heat_payment(cards)
        self.new_cards.update(c.uid for c in cards)
        return tier, cards

    def blister_pool(self):
        """Пул блистера: награды героя всех вариантов + нейтральные карты."""
        neutral = list(self.data["cards"].get("neutral", []))
        ids = list(self.hero.get("rewards", [])) + list(self.hero.get("starter", []))
        for group in (self.hero.get("rewards_by_variant") or {}).values():
            ids += list(group or ())
        for group in (self.hero.get("starter_by_variant") or {}).values():
            ids += list(group or ())
        ids += neutral
        out, seen = [], set()
        for cid in ids:
            d = self.defs.get(cid)
            if not d or cid in seen:
                continue
            if d.get("category") in ("basic", "token") or int(d.get("rarity", 0) or 0) <= 0:
                continue
            if (d.get("deck_unique") or d.get("unique")) and cid in self._album_ids():
                continue
            seen.add(cid)
            out.append(cid)
        return out

    def blister_available(self, tier):
        """Хватает ли пула на особый пак фиксированного размера."""
        info = BLISTER_INFO.get(tier) or {}
        kind = info.get("kind")
        if not kind:
            return True
        need = int(info.get("cards", BLISTER_CARDS))
        if kind in ("rare_only", "legendary_only"):
            target = 3 if kind == "rare_only" else 4
            have = sum(1 for cid in self.blister_pool()
                       if int(self.defs[cid].get("rarity", 1) or 1) == target)
            return have >= need
        if kind == "tag" and self.focus and self.focus["kind"] == "tag":
            have = sum(1 for cid in self.blister_pool() if self.focus_matches(cid))
            return have >= need
        return True

    def _roll_blister_card(self, tier, used):
        by = {}
        for cid in self.blister_pool():
            if cid in used:
                continue
            by.setdefault(int(self.defs[cid].get("rarity", 1) or 1), []).append(cid)
        if (BLISTER_INFO[tier].get("kind") == "tag" and self.focus
                and self.focus["kind"] == "tag"):
            by = {rarity: [cid for cid in ids if self.focus_matches(cid)]
                  for rarity, ids in by.items()}
            by = {rarity: ids for rarity, ids in by.items() if ids}
        if not by:
            return None
        kind = BLISTER_INFO[tier].get("kind")
        if kind in ("rare_only", "legendary_only"):
            target = 3 if kind == "rare_only" else 4
            by = {target: by.get(target, [])}
            if not by[target]:
                return None
            odds = [(target, 100)]
        else:
            odds = [(rarity, weight) for rarity, weight in BLISTER_INFO[tier]["odds"]
                    if weight > 0 and by.get(rarity)]
            if not odds:
                odds = [(rarity, 1) for rarity in by]
        if tier in BLISTER_TIERS and self.focus and self.focus["kind"] == "rarity":
            odds = [(rarity, weight * (2 if rarity == self.focus["value"] else 1))
                    for rarity, weight in odds]
        rarity = self.rng.choices([r for r, _ in odds], [w for _, w in odds], k=1)[0]
        if tier in BLISTER_TIERS:
            cid = focus_mod.weighted_choice(self.rng, by[rarity], self.focus,
                                            self._card_focus_info)
        else:
            cid = self.rng.choice(by[rarity])
        used.add(cid)
        return cid

    def _blister_guarantee(self, tier, cids):
        """Гарантия поднимает худшие карты пачки, а не добавляет четвёртую.
        Каждая гарантия — отдельная карта: эпик просит редкую И необычную, а не одну редкую."""
        for need, threshold in enumerate(BLISTER_INFO[tier]["guarantees"]):
            have = sum(1 for cid in cids if int(self.defs[cid].get("rarity", 1) or 1) >= threshold)
            if have > need:
                continue
            pool = [cid for cid in self.blister_pool()
                    if cid not in cids and int(self.defs[cid].get("rarity", 1) or 1) >= threshold]
            if (BLISTER_INFO[tier].get("kind") == "tag" and self.focus
                    and self.focus["kind"] == "tag"):
                pool = [cid for cid in pool if self.focus_matches(cid)]
            if not pool:
                continue
            weakest = min(range(len(cids)), key=lambda i: int(self.defs[cids[i]].get("rarity", 1) or 1))
            cids[weakest] = self.rng.choice(pool)
        return cids

    def roll_tag_blister(self, tag):
        """Теговый пак с явно выбранным тегом (для фокуса-редкости)."""
        pool = [cid for cid in self.blister_pool()
                if tag in card_tag_ids(self.defs.get(cid) or {})]
        by = {}
        for cid in pool:
            by.setdefault(int(self.defs[cid].get("rarity", 1) or 1), []).append(cid)
        used, cids = set(), []
        while len(cids) < BLISTER_CARDS:
            odds = [(rarity, weight) for rarity, weight in BLISTER_INFO["tag"]["odds"]
                    if weight > 0 and any(cid not in used for cid in by.get(rarity, ()))]
            if not odds:
                break
            rarity = self.rng.choices([r for r, _ in odds], [w for _, w in odds], k=1)[0]
            candidates = [cid for cid in by[rarity] if cid not in used]
            if not candidates:
                break
            cid = self.rng.choice(candidates)
            used.add(cid)
            cids.append(cid)
        if not cids:
            return []
        threshold = BLISTER_INFO["tag"]["guarantees"][0]
        if not any(int(self.defs[cid].get("rarity", 1) or 1) >= threshold for cid in cids):
            candidates = [cid for cid in pool
                          if cid not in cids and int(self.defs[cid].get("rarity", 1) or 1) >= threshold]
            if candidates:
                weakest = min(range(len(cids)),
                              key=lambda i: int(self.defs[cids[i]].get("rarity", 1) or 1))
                cids[weakest] = self.rng.choice(candidates)
        return self.attach_stats([Card(cid, self.defs) for cid in cids])

    def roll_blister(self, tier):
        """3 карты: редкость по шансам блистера, без повторов внутри пачки, затем гарантия."""
        used = set()
        cids = []
        cards_n = int(BLISTER_INFO[tier].get("cards", BLISTER_CARDS))
        while len(cids) < cards_n:
            cid = self._roll_blister_card(tier, used)
            if cid is None:
                break
            cids.append(cid)
        if not cids:
            return []
        if BLISTER_INFO[tier].get("kind") and len(cids) < cards_n:
            return []
        cids = self._blister_guarantee(tier, cids)
        if (tier in BLISTER_TIERS and self.has_unlock("deep_focus") and self.focus
                and not any(self.focus_matches(cid) for cid in cids)):
            pool = [cid for cid in self.blister_pool()
                    if cid not in cids and self.focus_matches(cid)]
            if pool:
                weakest = min(range(len(cids)),
                              key=lambda i: int(self.defs[cids[i]].get("rarity", 1) or 1))
                cids[weakest] = self.rng.choice(pool)
        return self.attach_stats([Card(cid, self.defs) for cid in cids])

    def add_to_deck(self, card):
        """Альбом → колода: конкретная копия, уникальная — только одна."""
        if not self.uses_blisters or card not in self.album or card in self.deck:
            return False
        if deck_limit_reached(card.cid, self.defs, (c.cid for c in self.deck)):
            return False
        self.attach_card(card)
        self._mark_heat_payment([card])
        self.deck.append(card)
        return True

    def remove_from_deck(self, card):
        """Колода → альбом. Минимум 12 карт; максимума нет."""
        if card not in self.deck:
            return False
        if len(self.deck) <= MIN_DECK:
            return False
        self.deck.remove(card)
        return True

    def save_deck_preset(self, slot):
        """Запомнить текущую колоду как пресет (копии — по uid)."""
        if not self.uses_blisters:
            return False
        self.deck_presets[str(slot)] = [c.uid for c in self.deck]
        return True

    def load_deck_preset(self, slot):
        """Вернуть колоду из пресета, если все копии ещё в альбоме и их хватает."""
        uids = self.deck_presets.get(str(slot))
        if not uids:
            return False
        by_uid = {c.uid: c for c in self.album}
        cards = [by_uid[uid] for uid in uids if uid in by_uid]
        if len(cards) != len(uids) or len(cards) < MIN_DECK:
            return False
        seen = set()
        for card in cards:
            if deck_limit_reached(card.cid, self.defs, seen):
                return False
            seen.add(card.cid)
        self._mark_heat_payment(cards)
        self.deck = cards
        return True

    def deck_stats(self):
        """Сводка колоды для экрана сборки: цена, типы, теги и предупреждения."""
        cards = list(self.deck)
        key = tuple((c.uid, c.cost, c.lvl, c.insight_misses, tuple(c.added_tags or ())) for c in cards)
        hit = getattr(self, "_deck_stats_cache", None)
        if hit is not None and hit[0] == key:
            return hit[1]
        costs = [c.cost if isinstance(c.cost, int) else 0 for c in cards]
        types = Counter(c.d.get("type", "skill") for c in cards)
        tags = Counter(tag for c in cards for tag in c.tag_ids)
        warnings = []
        if len(cards) < MIN_DECK:
            warnings.append("мало карт")
        if not tags.get("block"):
            warnings.append("нет защиты")
        if not types.get("attack"):
            warnings.append("нет атак")
        expensive = sum(1 for cost in costs if cost >= 3)
        if cards and expensive > max(2, len(cards) // 3):
            warnings.append("много дорогих")
        if len(cards) > 24:
            warnings.append("колода раздута")
        dupes = [cid for cid, n in Counter(c.cid for c in cards).items()
                 if n > 1 and (self.defs.get(cid, {}).get("unique") or self.defs.get(cid, {}).get("deck_unique"))]
        if dupes:
            warnings.append("дубли единственной")
        top_tags = [(tag_label(tag), n) for tag, n in tags.most_common(6)
                    if tag not in ("unique", "exhaust", "retain", "merge")][:3]
        out = {
            "count": len(cards),
            "average": (sum(costs) / len(costs)) if costs else 0.0,
            "types": types,
            "tags": tags,
            "top_tags": top_tags,
            "warnings": warnings,
            "costs": Counter(costs),
        }
        self._deck_stats_cache = (key, out)
        return out

    @property
    def fights(self):
        """Готовые бои из данных (тесты и примеры)."""
        return self.data["enemies"]["fights"]

    def pick_route(self, route=None, rng=None):
        """Маршрут забега: принятый список или три разные случайные главы из пула."""
        e = self.data["enemies"]
        pool = e.get("chapters") or ([e["chapter"]] if e.get("chapter") else [])
        if route:
            by_id = {ch.get("id") or ch.get("name"): ch for ch in pool}
            chosen = [by_id.get(ch) if isinstance(ch, str) else ch for ch in route]
            chosen = [ch for ch in chosen if ch]
            if chosen:
                return chosen
        if len(pool) <= CHAPTERS_PER_RUN:
            return list(pool)
        return (rng or self.rng).sample(pool, CHAPTERS_PER_RUN)

    @property
    def chapters(self):
        """Главы текущего маршрута (data/deck/enemies.json: chapters; старое — одна chapter)."""
        if self.endless:
            return []
        route = getattr(self, "route", None)
        if route:
            return route
        e = self.data["enemies"]
        return e.get("chapters") or ([e["chapter"]] if e.get("chapter") else [])

    def chapter_at(self, depth=None):
        """(№ главы с 0, глава, № этажа в главе с 0) для глубины (этажи глав — подряд)."""
        if self.endless:
            return None
        d = (self.depth if depth is None else depth) - 1
        for i, ch in enumerate(self.chapters):
            if d < len(ch["floors"]):
                return i, ch, d
            d -= len(ch["floors"])
        return None

    @property
    def chapter_name(self):
        at = self.chapter_at()
        return at[1]["name"] if at else ""

    @property
    def floor_cfg(self):
        """Настройки этажа: общие + состав врагов этого этажа его главы."""
        fl = self.data["enemies"]["floor"]
        if self.endless:
            return dict(fl, name="Бездна", boss_heal=0.2, pools={})
        at = self.chapter_at() if self.depth >= 1 else None
        if at:
            f = at[1]["floors"][at[2]]
            out = dict(fl, pools=f["pools"], name=f["name"])
            if f.get("env"):
                out["env"] = dict(f["env"])
            return out
        return fl

    @property
    def floor_name(self):
        return self.floor_cfg.get("name", "")

    @property
    def last_floor(self):
        """Этот этаж — последний во всём спуске (его страж — последний босс)."""
        if self.endless:
            return False
        return bool(self.chapters) and self.depth >= sum(len(c["floors"]) for c in self.chapters)

    @property
    def chapter_end(self):
        """Этот этаж — последний в своей главе (страж — босс главы, дальше — новая глава)."""
        if self.endless:
            return False
        at = self.chapter_at()
        return bool(at) and at[2] == len(at[1]["floors"]) - 1

    def relic_heroes(self):
        """Кому подходят предметы забега (у отряда — обоим героям)."""
        return (self.hero_id,)

    def relic_offer(self, n, source="chest"):
        """n предметов, которых ещё нет: редкость — по источнику (сундук, элита, торговец, страж), только общие и
        своего класса (deck/items.py)."""
        from .items import OFFER_WEIGHTS, fits
        have = {r["id"] for r in self.relics}
        weights = OFFER_WEIGHTS.get(source, OFFER_WEIGHTS["chest"])
        heroes = self.relic_heroes()
        pool = [dict(r, id=rid) for rid, r in self.data["relics"]["relics"].items()
                if rid not in have and any(fits(r, hero) for hero in heroes)
                and r.get("rarity", "common") in weights]
        required = {r["needs_tag"] for r in pool if r.get("needs_tag")}
        if required:
            available = required.intersection(tag for c in self.deck for tag in c.tag_ids)
            available.update(required.intersection(tag for d in self.defs.values() for tag in card_tag_ids(d)))
            pool = [r for r in pool if not r.get("needs_tag") or r["needs_tag"] in available
                    or r.get("alternative_relic") in have]
        out = []
        while pool and len(out) < n:
            rar = self.rng.choices(list(weights), list(weights.values()))[0]
            group = [r for r in pool if r.get("rarity", "common") == rar] or pool
            r = self.rng.choice(group)
            pool.remove(r)
            out.append(r)
        return out

    def next_floor(self):
        from .floor import Floor
        from . import prologue
        if self.endless:
            self.endless_cycle += 1
            self.depth += 1
            return
        self.depth += 1
        layout = prologue.layout_for(self.depth) if self.prologue else None
        self.floor = Floor(self.floor_cfg, self.rng, self.depth, layout=layout)

    @property
    def milestone_cfg(self):
        return milestones.get(self.milestone)

    @property
    def combat_cfg(self):
        """Правила боя: веха в кампании, черты элит от витка в Бездне."""
        if self.endless:
            return {"elite_hp": 1.0, "elite_traits": min(3, self.endless_cycle // 3)}
        return self.milestone_cfg

    def has_unlock(self, key):
        return bool(getattr(self, "all_unlocked", False)) or key in self.milestone_cfg["unlocks"]

    def _card_focus_info(self, cid):
        d = self.defs.get(cid) or {}
        return int(d.get("rarity", 1) or 1), set(card_tag_ids(d))

    def focus_matches(self, cid):
        if not self.focus:
            return False
        rarity, tags = self._card_focus_info(cid)
        return focus_mod.matches(self.focus, rarity, tags)

    @property
    def item_limit(self):
        """Нормальный и бесконечный режимы: не больше 6 предметов. Обычный — без лимита."""
        return 6 if self.uses_blisters else None

    def endless_difficulty(self):
        """Множитель сложности бесконечного режима от пройденной дистанции.

        Кривая не меняется; стартовая база вынесена в `scale()`.
        """
        d = max(0, self.endless_distance)
        return 1.0 + 0.05 * d + 0.001 * d * d

    def scale(self):
        """Сила врагов на этой глубине: (×HP, ×урон) с поправкой на веху."""
        if self.endless:
            mult = self.endless_difficulty()
            return 0.5 * mult, 0.55 * mult          # старт мягче, кривая прежняя
        fl = self.floor_cfg
        d = max(0, self.depth - 1)
        curve = fl.get("difficulty_by_depth", ())
        if d < len(curve):
            hp, dmg = curve[d]
        elif curve:
            hp, dmg = curve[-1]
            extra = d - len(curve) + 1
            hp += fl["hp_per_depth"] * extra
            dmg += fl["dmg_per_depth"] * extra
        else:
            hp = 1 + fl["hp_per_depth"] * d
            dmg = 1 + fl["dmg_per_depth"] * d
        cfg = self.milestone_cfg
        return hp * cfg["hp"], dmg * cfg["dmg"]

    NORMAL_GOLD_MULT = 4
    ENDLESS_GOLD_MULT = 2

    def gold_range(self, kind):
        """Диапазон золота за узел; нормальный ×4, бесконечный ×2, веха может урезать доход."""
        lo, hi = self.floor_cfg["gold"].get(kind, [10, 15])
        if self.endless:
            mult = self.ENDLESS_GOLD_MULT * (1.0 + 0.03 * max(0, self.endless_distance))
        else:
            mult = (self.NORMAL_GOLD_MULT if self.uses_blisters else 1) * self.milestone_cfg["gold"]
        return max(1, int(lo * mult)), max(1, int(hi * mult))

    def gold_for(self, kind):
        lo, hi = self.gold_range(kind)
        return self.rng.randint(lo, hi)

    def shop_stock(self):
        sh = self.data["enemies"]["shop"]
        return [(c, self.rng.randint(*sh["card_price"])) for c in self.reward_offer(sh["cards"])]

    def rewardable(self, cid):
        d = self.defs.get(cid)
        if not (d and d.get("category") not in ("basic", "token") and d.get("rarity", 1) > 0):
            return False
        owned = self._album_ids() if self.uses_blisters else (c.cid for c in self.deck)
        return not deck_limit_reached(cid, self.defs, owned)

    def weighted_pick(self, pool):
        pool = [cid for cid in pool if self.rewardable(cid)]
        if not pool:
            return None
        weights = []
        for cid in pool:
            rarity, tags = self._card_focus_info(cid)
            weights.append(CARD_TIER_WEIGHTS.get(rarity, 1)
                           * focus_mod.weight(self.focus, rarity, tags))
        return self.rng.choices(pool, weights=weights, k=1)[0]

    def reward_offer(self, n=3):
        from .items import mod
        count = max(1, n - mod(self, "fewer_rewards"))
        neutral = list(self.data["cards"].get("neutral", []))
        if self.hero.get("mechanic") == "idols":           # Волхв: только свитки, без обычных карт
            from .idols import offer_scrolls
            scrolls = [cid for cid in offer_scrolls(self, count) if self.rewardable(cid)]
            return self.attach_stats([Card(cid, self.defs) for cid in scrolls])
        core = [cid for cid in ((self.hero.get("rewards_by_variant") or {}).get(self.variant) or [])
                if self.rewardable(cid)]
        if core:                                      # школа: 2 карты направления + 1 свобода
            picks = []
            must = [cid for cid in (self.hero.get("reward_guarantee") or {}).get(self.variant, [])
                    if cid in core]
            if must:
                picks.append(self.rng.choice(must))
            room = min(2, count)                      # ядро: до двух карт, включая гарантию
            while len(picks) < room:
                pick = self.weighted_pick([cid for cid in core if cid not in picks])
                if pick is None:
                    break
                picks.append(pick)
            rest = [cid for cid in self.hero.get("rewards", []) if cid not in core and cid not in picks]
            rest += [cid for cid in neutral if cid not in picks]
            while len(picks) < count and rest:
                pick = self.weighted_pick(rest)
                if pick is None:
                    break
                picks.append(pick)
                rest.remove(pick)
            self.rng.shuffle(picks)
            return self.attach_stats([Card(cid, self.defs) for cid in picks])
        pool = [cid for cid in self.hero.get("rewards", []) if self.rewardable(cid)] + \
               [cid for cid in neutral if self.rewardable(cid)]
        picks = []
        while len(picks) < count and pool:
            pick = self.weighted_pick(pool)
            if pick is None:
                break
            picks.append(pick)
            pool.remove(pick)
        return self.attach_stats([Card(cid, self.defs) for cid in picks])

    def replacement_offer(self):
        """Одна новая карта для обязательной замены в колоде.

        Стараемся не предлагать ту же карту, что уже лежит в колоде: иначе
        замена не меняет сборку.
        """
        deck_cids = {c.cid for c in self.deck}
        offer = None
        for _ in range(8):
            offer = self.reward_offer(1)
            if offer and offer[0].cid not in deck_cids:
                return offer[0]
        return offer[0] if offer else None

    def replace_card(self, new, old):
        """Заменить старую карту колоды новой. Старая исчезает из забега."""
        if new is None or old is None or old not in self.deck:
            return False
        if new is old:
            return False
        self.attach_card(new)
        self._mark_heat_payment([new])
        self.deck.remove(old)
        if old in self.album:
            self.album.remove(old)
        self.new_cards.discard(old.uid)
        self.deck.append(new)
        if new not in self.album:
            self.album.append(new)
        self.new_cards.add(new.uid)
        return True

    def take(self, card):
        self.attach_card(card)
        self._mark_heat_payment([card])
        if self.uses_blisters:
            if deck_limit_reached(card.cid, self.defs, self._album_ids()):
                return False
            self.album.append(card)
            return True
        if deck_limit_reached(card.cid, self.defs, (c.cid for c in self.deck)):
            return False
        self.deck.append(card)
        if card not in self.album:
            self.album.append(card)
        return True

    def insights(self):
        cards = self.album if self.uses_blisters else self.deck
        return [c for c in cards if c.insight_ready()]
