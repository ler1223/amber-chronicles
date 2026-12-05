"""Охотница: увороты и лечение вместо прямых щитов.

Переделывает часть существующих защитных карт и добавляет пять новых.
Запускать после остальных генераторов карт; тиры не обязательны.
"""
import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data", "deck")
P_CARDS = os.path.join(D, "cards.json")
P_HEROES = os.path.join(D, "heroes.json")
NOALT = {"target": "none", "do": []}
SEQ = 0


def op(name, n=None, **kw):
    o = {"op": name}
    if n is not None:
        o["n"] = n
    o.update(kw)
    return o


def use(target, do=None, **kw):
    if "if_" in kw:
        kw["if"] = kw.pop("if_")
    u = {"target": target, "do": list(do or [])}
    u.update(kw)
    return u


def ill_from(cards, cid, dx, dy):
    global SEQ
    SEQ += 1
    i = SEQ
    src = list(cards[cid]["ill"])
    return [src[0],
            round(min(0.98, max(0.02, src[1] + dx + (i % 9) * 0.007)), 4),
            round(min(0.98, max(0.02, src[2] + dy + (i // 9) * 0.009)), 4),
            src[3]]


def bump(x, fac=0.3):
    x = copy.deepcopy(x)

    def walk(o):
        if isinstance(o, dict):
            if o.get("op") in ("damage", "heal", "block", "counter", "draw") and isinstance(o.get("n"), int):
                o["n"] = max(1, o["n"] + max(1, round(o["n"] * fac)))
            if "plus" in o:
                o["plus"] += max(1, round(o["plus"] * fac))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(x)
    return x


def add_op(main, *ops):
    x = copy.deepcopy(main)
    x["do"] = list(x.get("do", [])) + list(ops)
    return x


def add_if(main, cond):
    x = copy.deepcopy(main)
    x["if"] = list(x.get("if", [])) + [cond]
    return x


def make_growth(main, labels):
    return [{"uses": 3, "options": [
        {"label": labels[0], "main": bump(main)},
        {"label": labels[1], "main": add_op(main, op("draw", 1))},
        {"label": labels[2], "main": add_if(main, {"when": {"k": "no_adjacent"}, "do": [op("heal", 2)]})},
        {"label": labels[3], "main": add_if(main, {"when": {"k": "after", "tag": "Метка"}, "do": [op("draw", 1)]})},
        {"label": labels[4], "main": add_if(main, {"when": {"k": "series", "n": 2}, "do": [op("draw", 1)]})},
    ]}]


def rewrite(cards, cid, main, tags, labels):
    c = cards[cid]
    c["main"] = main
    c["alt"] = copy.deepcopy(NOALT)
    c["tags"] = list(tags)
    c["growth"] = make_growth(main, labels)


def add(cards, cid, src, name, main, tags, *, cost, typ, rarity, labels):
    cards[cid] = {
        "ill": ill_from(cards, src, 0.05, 0.02),
        "art": cards[src].get("art"),
        "name": name,
        "cost": cost,
        "type": typ,
        "main": main,
        "alt": copy.deepcopy(NOALT),
        "tags": list(tags),
        "category": "hero",
        "rarity": rarity,
        "fixed_rarity": rarity,
        "owner": "hunter",
        "growth": make_growth(main, labels),
    }


def clamp_evasion(x):
    """Старый «Мираж» давал 4 снижения урона; теперь это 1 полный промах."""
    if isinstance(x, dict):
        if x.get("op") == "evasion":
            x["n"] = 1
        for v in x.values():
            clamp_evasion(v)
    elif isinstance(x, list):
        for v in x:
            clamp_evasion(v)


def main():
    data = json.load(open(P_CARDS, encoding="utf-8"))
    cards = data["cards"]
    if "e_mirage" in cards:
        clamp_evasion(cards["e_mirage"]["main"])
        for tier in cards["e_mirage"].get("growth", []):
            for option in tier.get("options", []):
                clamp_evasion(option.get("main"))
    ids = []

    rewrite(cards, "h_dodge", use("cell_step", [op("evasion", 1)], step=1, vfx="vanish"),
            ["Шаг"], ["Второй уворот", "Длинный шаг", "Уворот и карта", "Уворот в серии", "Уворот и задел"])
    cards["h_dodge"]["alt"] = use("self", [op("evasion", 1)])
    cards["h_dodge"]["growth"] = [{"uses": 3, "options": [
        {"label": "Второй уворот", "name": "Второй уворот",
         "main": use("cell_step", [op("evasion", 2)], step=1, vfx="vanish")},
        {"label": "Длинный шаг", "name": "Длинный шаг",
         "main": use("cell_step", [op("evasion", 1)], step=2, vfx="vanish")},
        {"label": "Уворот и карта", "name": "Уворот и карта",
         "main": use("cell_step", [op("evasion", 1), op("draw", 1)], step=1, vfx="vanish")},
        {"label": "Уворот в серии", "name": "Уворот в серии",
         "main": use("cell_step", [op("evasion", 1)], step=1, vfx="vanish",
                     if_=[{"when": {"k": "series", "n": 2}, "do": [op("draw", 1)]}])},
        {"label": "Уворот и задел", "name": "Уворот и задел", "keep": {"k": "series", "n": 3},
         "main": use("cell_step", [op("evasion", 1)], step=1, vfx="vanish")},
    ]}]

    rewrite(cards, "h_brush", use("self", [op("evasion", 2), op("draw", 1)],
                                  vfx="vanish",
                                  if_=[{"when": {"k": "no_adjacent"}, "do": [op("heal", 2)]}]),
            [], ["Тихий шаг", "Второй вдох", "Ложный шорох", "Один в чаще", "Метка на ветру"])

    rewrite(cards, "h_chain_guard", use("self", [op("evasion", 1), op("draw", 1)],
                                        vfx="vanish",
                                        if_=[{"when": {"k": "after", "tag": "Цепочка"},
                                              "do": [op("evasion", 1, text="Ещё один Уворот.")]}]),
            ["Цепочка"], ["Тень глубже", "Цепь тянется", "Шаг в сторону", "Без свидетелей", "Ответ из тени"])

    rewrite(cards, "h_trail", use("cell_step", [op("evasion", 2), op("draw", 1)],
                                  step=2, vfx="leap_back"),
            ["Шаг"], ["Заметать следы", "Второй изгиб", "Петля", "Подальше", "Метка на тропе"])

    rewrite(cards, "h_rng_repose", use("self", [op("heal", 4), op("draw", 2)], vfx="focus"),
            ["Комбо"], ["Глубокий вдох", "Травяной сбор", "Второй глоток", "В тишине", "Покой и метка"])

    rewrite(cards, "h_rng_tactical", use("self", [op("evasion", 2), op("counter", 2)], vfx="vanish"),
            ["Клич"], ["Холодный расчёт", "Манёвр и выстрел", "Тень и клинок", "Без дистанции", "Ответный шаг"])

    rewrite(cards, "h_herbs", use("self", [op("heal", 4), op("draw", 1)],
                                  vfx="healing_potion",
                                  if_=[{"when": {"k": "no_adjacent"}, "do": [op("heal", 3)]}]),
            [], ["Крепкий отвар", "Сбор трав", "Повязка", "Лесная аптека", "Травы и метка"])

    add(cards, "h_ev_slip", "h_trail", "Скользнуть",
        use("cell_step", [op("evasion", 1), op("draw", 1)], step=1, vfx="leap_back"),
        ["Шаг"], cost=1, typ="skill", rarity=1,
        labels=["Скольжение", "Второй шаг", "Тень на бегу", "Прочь от стрел", "Метка на бегу"])
    ids.append("h_ev_slip")

    add(cards, "h_ev_riposte", "h_patient_shot", "Ответная стрела",
        use("enemy", [op("damage", 5, per={"what": "evasion", "k": 2})], range=5, vfx="aimed_shot",
            if_=[{"when": {"k": "evasion"}, "do": [op("clear_evasion")]}]),
        ["Выстрел"], cost=1, typ="attack", rarity=2,
        labels=["Резкий ответ", "Двойной ответ", "Ответ и шаг", "Ответ в упор", "Ответ по метке"])
    ids.append("h_ev_riposte")

    add(cards, "h_ev_bloodtrail", "h_patient_shot", "Кровавая тропа",
        use("enemy", [op("heal", 3, when={"k": "marked"}, text="По помеченному: лечение 3."),
                      op("damage", 5)], range=5, vfx="blood_strike"),
        ["Выстрел", "Метка"], cost=1, typ="attack", rarity=2,
        labels=["Кровавый след", "Тропа глубже", "Выстрел и лечение", "По ране", "Метка и кровь"])
    ids.append("h_ev_bloodtrail")

    add(cards, "h_ev_trophy", "h_dmg_trophy", "Трофейная добыча",
        use("self", vfx="war_song", power={"on": "kill", "do": [op("heal", 3), op("draw", 1)]}),
        ["Клич"], cost=2, typ="power", rarity=3,
        labels=["Богатый трофей", "Трофей и карта", "Трофей и сила", "Охотничий пир", "Трофей и метка"])
    ids.append("h_ev_trophy")

    add(cards, "h_ev_patience", "h_patience", "Терпение охотника",
        use("self", vfx="focus", power={"on": "end", "when": {"k": "evasion"},
                                        "do": [op("heal", 0, per={"what": "evasion", "k": 2})]}),
        ["Клич"], cost=2, typ="power", rarity=3,
        labels=["Долгое терпение", "Терпение и карта", "Терпение и метка", "Хищная выдержка", "Терпение и шаг"])
    ids.append("h_ev_patience")

    heroes = json.load(open(P_HEROES, encoding="utf-8"))
    h = heroes["heroes"]["hunter"]
    h["rewards"] = list(dict.fromkeys(h.get("rewards", []) + ids))
    for pool in (h.get("rewards_by_variant") or {}).values():
        pool[:] = list(dict.fromkeys(pool + ids))

    json.dump(data, open(P_CARDS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(heroes, open(P_HEROES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Новые карты Охотницы:", len(ids), "—", ", ".join(ids))


if __name__ == "__main__":
    main()
