"""Новые теги: Наёмник — [Надлом] и «Разгон → Мощь», Пиромантка — [Тлен] и [Ритм].

Запускать после старых генераторов карт и перед descent_tiers.py:
    python tools/descent_merc_pyro_tags.py
    python tools/descent_tiers.py
    python tools/card_balance_policy.py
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
            if o.get("op") in ("damage", "block", "fracture", "momentum", "strength", "heat", "burn", "push",
                               "add_card", "tlen_discard", "spend_momentum") and isinstance(o.get("n"), int):
                if o["op"] == "add_card" and o.get("n", 0) >= 3:
                    o["n"] += 1
                else:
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


def bridge(kind):
    return {
        "fracture": op("fracture", 1),
        "accel": op("momentum", 1),
        "tlen": op("add_card", 1, card="t_tlen", cname="Тлен"),
        "rhythm": op("burn", 1),
    }[kind]


INSIGHT_LABELS = {
    "fracture": ["Глубокий надлом", "Дробить до конца", "Прижать к стене", "Цепь надломов", "Раскол в мощь"],
    "accel": ["Широкий разбег", "Тяжёлый шаг", "Дыхание в мощь", "Первый шаг", "Неудержимый натиск"],
    "tlen": ["Больше тлена", "Пепельный обмен", "Сжечь дотла", "Пир тлена", "Тлен в угли"],
    "rhythm": ["Громче мотив", "Второй аккорд", "Держать ритм", "Кода в пламя", "Финальная нота"],
}


def growth_for(main, kind):
    series = {"when": {"k": "series", "n": 2}, "plus": 3}
    labels = INSIGHT_LABELS[kind]
    return [{"uses": 3, "options": [
        {"label": labels[0], "main": bump(main)},
        {"label": labels[1], "name": "Дыхание", "main": add_op(main, op("draw", 1))},
        {"label": labels[2], "name": "Щит", "main": add_op(main, op("block", 3))},
        {"label": labels[3], "name": "Серийный", "main": add_if(main, series)},
        {"label": labels[4], "name": "Связка", "main": add_op(main, bridge(kind))},
    ]}]


def add(cards, cid, src, name, main, tags, *, owner, typ, cost, rarity, kind):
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
        "owner": owner,
        "growth": growth_for(main, kind),
    }


def add_token(cards, cid, src, name, main, tags, *, cost=0, typ="skill", rules=None, exhaust=False):
    cards[cid] = {
        "ill": ill_from(cards, src, 0.08, 0.04),
        "art": cards[src].get("art"),
        "name": name,
        "cost": cost,
        "type": typ,
        "token": True,
        "main": main,
        "alt": copy.deepcopy(NOALT),
        "tags": list(tags),
        "category": "token",
        "rarity": 0,
    }
    if rules:
        cards[cid]["rules"] = list(rules)
    if exhaust:
        cards[cid]["exhaust"] = True


def merc(cards):
    ids = []
    # --- [Надлом] ---
    add(cards, "m_fr_break", "m_wallbash", "Надломить",
        use("enemy", [op("damage", 5), op("fracture", 1)], range=1, vfx="quake_strike"),
        ["Удар", "Надлом"], owner="merc", typ="attack", cost=1, rarity=1, kind="fracture")
    ids.append("m_fr_break")

    add(cards, "m_fr_sledge", "m_bulldoze", "Кувалда",
        use("enemy", [op("damage", 4), op("fracture", 1), op("push", 1)], range=1, vfx="shield_bash"),
        ["Удар", "Толчок", "Надлом"], owner="merc", typ="attack", cost=1, rarity=1, kind="fracture")
    ids.append("m_fr_sledge")

    add(cards, "m_fr_corner", "m_grapple", "Загнать в угол",
        use("enemy", [op("push", 2, on_collide=[op("fracture", 2), op("draw", 1)]),
                      op("note", text="Если столкновение — Надлом 2 и взять 1.")], range=2, vfx="hook"),
        ["Толчок", "Надлом", "Шаг"], owner="merc", typ="skill", cost=1, rarity=2, kind="fracture")
    ids.append("m_fr_corner")

    add(cards, "m_fr_hammerer", "m_up_press", "Молотобоец",
        use("self", vfx="e_war_cry", power={"on": "play", "tag": "Толчок", "once": True, "aim": "nearest",
                                            "do": [op("fracture", 1), op("damage", 2)]}),
        ["Надлом", "Толчок"], owner="merc", typ="power", cost=1, rarity=2, kind="fracture")
    ids.append("m_fr_hammerer")

    add(cards, "m_fr_brittle", "m_bastion", "Хрупкая броня",
        use("self", vfx="mountain_hold", power={"mod": "fracture_collision"}),
        ["Надлом", "Толчок"], owner="merc", typ="power", cost=1, rarity=2, kind="fracture")
    ids.append("m_fr_brittle")

    add(cards, "m_fr_split", "m_hammer", "Расколоть",
        use("enemy", [op("damage", 4), op("damage", 0, per={"what": "fracture", "k": 2}),
                      op("damage", 0, per={"what": "fracture", "k": 2}, when={"k": "wall"},
                         text="У стены: ещё +2 за каждый Надлом."),
                      op("clear_fracture")],
            range=1, vfx="quake_strike"),
        ["Удар", "Надлом"], owner="merc", typ="attack", cost=2, rarity=3, kind="fracture")
    ids.append("m_fr_split")

    add(cards, "m_fr_collapse", "m_quake", "Обвал",
        use("self", [op("all_foes", do=[op("damage", 0, per={"what": "fracture", "k": 2}), op("push", 1)])],
            vfx="quake_strike"),
        ["Надлом", "Толчок", "Область"], owner="merc", typ="skill", cost=2, rarity=3, kind="fracture")
    ids.append("m_fr_collapse")

    add(cards, "m_fr_ruin", "m_ring", "Сокрушение",
        use("self", [op("aoe_radius", r=1, do=[op("fracture", 2), op("damage", 4), op("push", 1)])],
            vfx="quake_strike"),
        ["Удар", "Толчок", "Область", "Надлом"], owner="merc", typ="attack", cost=3, rarity=4, kind="fracture")
    ids.append("m_fr_ruin")

    # --- Разгон → Мощь ---
    add(cards, "m_acc_boost", "m_runner", "Ускорение",
        use("self", [op("momentum", 2), op("draw", 1)], vfx="haste"),
        ["Шаг"], owner="merc", typ="skill", cost=1, rarity=1, kind="accel")
    ids.append("m_acc_boost")

    add(cards, "m_acc_heavy_step", "m_break", "Тяжёлый шаг",
        use("reach", [op("damage", 4), op("momentum", 1)], reach=2, vfx="charge",
            if_=[{"when": {"k": "run", "n": 1}, "do": [op("fracture", 1)]}]),
        ["Удар", "Шаг", "Надлом"], owner="merc", typ="attack", cost=1, rarity=1, kind="accel")
    ids.append("m_acc_heavy_step")

    add(cards, "m_acc_breath", "m_inertia", "Дыхание боя",
        use("self", [op("momentum", 2)], vfx="e_war_cry",
            if_=[{"when": {"k": "momentum", "n": 3}, "do": [op("draw", 2), op("strength", 1)]}]),
        ["Шаг", "Клич"], owner="merc", typ="skill", cost=1, rarity=2, kind="accel")
    ids.append("m_acc_breath")

    add(cards, "m_acc_convert", "m_rising", "Перевести дыхание",
        use("self", [op("spend_momentum", 2, strength=1), op("draw", 1)], vfx="e_war_cry"),
        ["Шаг", "Клич"], owner="merc", typ="skill", cost=1, rarity=2, kind="accel")
    ids.append("m_acc_convert")

    add(cards, "m_acc_bonebreaker", "m_crush", "Костолом",
        use("self", vfx="e_war_cry", power={"on": "play", "tag": "Толчок", "once": True,
                                            "do": [op("strength", 1)]}),
        ["Клич", "Толчок"], owner="merc", typ="power", cost=1, rarity=2, kind="accel")
    ids.append("m_acc_bonebreaker")

    add(cards, "m_acc_tread", "m_stand", "Поступь",
        use("self", vfx="haste", power={"on": "step", "once": True, "do": [op("strength", 1)]}),
        ["Шаг", "Клич"], owner="merc", typ="power", cost=2, rarity=3, kind="accel")
    ids.append("m_acc_tread")

    add(cards, "m_acc_unstoppable", "m_limit", "Неудержимый",
        use("self", vfx="e_war_cry", power={"also": [
            {"on": "step", "once": True, "do": [op("momentum", 1)]},
            {"on": "play", "tag": "Толчок", "once": True, "do": [op("momentum", 1)]}]}),
        ["Шаг", "Толчок"], owner="merc", typ="power", cost=2, rarity=3, kind="accel")
    ids.append("m_acc_unstoppable")

    add(cards, "m_acc_hammerblade", "m_hammer", "Клинок-молот",
        use("enemy", [op("damage", 6, per={"what": "strength", "k": 1})], range=1, vfx="power_strike",
            if_=[{"when": {"k": "run", "n": 1}, "do": [op("momentum", 2), op("push", 1)]}]),
        ["Удар", "Шаг"], owner="merc", typ="attack", cost=2, rarity=3, kind="accel")
    ids.append("m_acc_hammerblade")

    add(cards, "m_acc_charge", "m_ram", "Сокрушительный разбег",
        use("reach", [op("damage", 8), op("damage", 0, per={"what": "walked", "k": 2}),
                      op("damage", 0, per={"what": "strength", "k": 1}), op("push", 2)], reach=3, vfx="shield_charge",
            if_=[{"when": {"k": "run", "n": 1}, "do": [op("fracture", 2)]}]),
        ["Удар", "Шаг", "Толчок", "Надлом"], owner="merc", typ="attack", cost=3, rarity=4, kind="accel")
    ids.append("m_acc_charge")
    return ids


def pyro(cards):
    ids = []
    # --- Токены ---
    add_token(cards, "t_tlen", "p_burnout", "Тлен",
              use("self", [], vfx="ash_veil"), ["Тлен"],
              rules=["unactivatable", "retain"])
    add_token(cards, "t_tlen_ember", "p_fireball", "Уголёк",
              use("enemy", [op("damage", 6), op("burn", 1)], range=4, vfx="fireball"), ["Огонь", "Тлен"],
              cost=1, typ="attack", exhaust=True)

    # --- [Тлен] ---
    add(cards, "p_tl_make", "p_sparks", "Сотворить тлен",
        use("self", [op("add_card", 2, card="t_tlen", cname="Тлен"), op("draw", 1)], vfx="ash_veil"),
        ["Тлен", "Создание"], owner="pyro", typ="skill", cost=1, rarity=1, kind="tlen")
    ids.append("p_tl_make")

    add(cards, "p_tl_blight", "p_kindle", "Пепельная порча",
        use("enemy", [op("damage", 5), op("add_card", 1, card="t_tlen", cname="Тлен")], range=5, vfx="fireball"),
        ["Огонь", "Тлен", "Создание"], owner="pyro", typ="attack", cost=1, rarity=1, kind="tlen")
    ids.append("p_tl_blight")

    add(cards, "p_tl_taste", "p_burnout", "Тленный вкус",
        use("self", [op("tlen_discard", 1), op("heat", 2), op("draw", 1)], vfx="ash_veil",
            seal={"k": "tlen", "n": 1}),
        ["Тлен"], owner="pyro", typ="skill", cost=1, rarity=1, kind="tlen")
    ids.append("p_tl_taste")

    add(cards, "p_tl_rite", "p_smoke", "Пепельный обряд",
        use("self", [op("add_card", 3, card="t_tlen", cname="Тлен"), op("block", 4)], vfx="ash_veil"),
        ["Тлен", "Создание", "Защита"], owner="pyro", typ="skill", cost=1, rarity=2, kind="tlen")
    ids.append("p_tl_rite")

    add(cards, "p_tl_nothing", "p_sacrifice", "Из ничего",
        use("self", [op("tlen_exhaust", 1, text="изгнать 1 «Тлен»"), op("draw", 2), op("damage_nearest", 3)],
            vfx="flashover", seal={"k": "tlen", "n": 1}),
        ["Тлен", "Изгнание"], owner="pyro", typ="skill", cost=1, rarity=2, kind="tlen")
    ids.append("p_tl_nothing")

    add(cards, "p_tl_cleanse", "p_burnout", "Очищающий огонь",
        use("self", [op("tlen_exhaust", text="изгнать весь «Тлен»: +1 жар и +1 карта за каждую",
                        do=[op("heat", 1), op("draw", 1)])],
            vfx="fire_bomb", seal={"k": "tlen", "n": 1}),
        ["Тлен", "Изгнание"], owner="pyro", typ="skill", cost=1, rarity=2, kind="tlen")
    ids.append("p_tl_cleanse")

    add(cards, "p_tl_vein", "p_spark_forge", "Тлеющая жила",
        use("self", vfx="phoenix", power={"on": "turn", "do": [
            op("add_card", 1, card="t_tlen", cname="Тлен"), op("empower", 2, tag="Огонь")]}),
        ["Тлен", "Огонь", "Создание"], owner="pyro", typ="power", cost=2, rarity=2, kind="tlen")
    ids.append("p_tl_vein")

    add(cards, "p_tl_promise", "p_phoenix", "Обещание тлена",
        use("self", vfx="phoenix", power={"mod": "tlen_transmute"}),
        ["Тлен", "Огонь"], owner="pyro", typ="power", cost=2, rarity=3, kind="tlen")
    ids.append("p_tl_promise")

    add(cards, "p_tl_feast", "p_fire_rain", "Пир тлена",
        use("self", [op("tlen_exhaust", text="изгнать весь «Тлен»: всем врагам 5 урона за каждую",
                        do=[op("all_foes", do=[op("damage", 5)])],
                        at_least=3, then=[op("all_foes", do=[op("burn", 2)])])],
            vfx="fire_bomb", seal={"k": "tlen", "n": 1}),
        ["Тлен", "Огонь", "Область", "Изгнание"], owner="pyro", typ="skill", cost=2, rarity=3, kind="tlen")
    ids.append("p_tl_feast")

    add(cards, "p_tl_pyre", "p_sun", "Погребальный костёр",
        use("self", [op("tlen_exhaust", text="изгнать весь «Тлен»: всем врагам 6 урона за каждую",
                        do=[op("all_foes", do=[op("damage", 6)])],
                        at_least=3, then=[op("all_foes", do=[op("burn", 2)])])],
            vfx="e_meteor", seal={"k": "tlen", "n": 2}),
        ["Тлен", "Огонь", "Область", "Изгнание"], owner="pyro", typ="skill", cost=3, rarity=4, kind="tlen")
    ids.append("p_tl_pyre")

    # --- [Ритм] ---
    add(cards, "p_rh_pickup", "p_czn_soliloquy", "Затакт",
        use("self", [op("draw", 1), op("rhythm_discount")], vfx="fuse"),
        ["Ритм"], owner="pyro", typ="skill", cost=1, rarity=1, kind="rhythm")
    ids.append("p_rh_pickup")

    add(cards, "p_rh_chord", "p_czn_encore", "Аккорд",
        use("area", [op("damage", 3)], range=5, r=1, vfx="fireball",
            if_=[{"when": {"k": "after", "tag": "Ритм"}, "plus": 3, "do": [op("burn", 1)]}]),
        ["Огонь", "Область", "Ритм"], owner="pyro", typ="attack", cost=1, rarity=1, kind="rhythm")
    ids.append("p_rh_chord")

    add(cards, "p_rh_tremolo", "p_czn_soulfire", "Тремоло",
        use("enemy", [op("damage", 2), op("damage", 2)], range=4, vfx="fireball",
            if_=[{"when": {"k": "after", "tag": "Ритм"}, "do": [op("damage", 2)]}]),
        ["Огонь", "Ритм"], owner="pyro", typ="attack", cost=1, rarity=1, kind="rhythm")
    ids.append("p_rh_tremolo")

    add(cards, "p_rh_flame", "p_czn_call_response", "Пламя в такт",
        use("enemy", [op("damage", 4)], range=5, vfx="fireball",
            if_=[{"when": {"k": "after", "tag": "Ритм"}, "do": [op("draw", 1)]}]),
        ["Огонь", "Ритм"], owner="pyro", typ="attack", cost=1, rarity=2, kind="rhythm")
    ids.append("p_rh_flame")

    add(cards, "p_rh_pause", "p_barrier", "Пауза",
        use("self", [op("block", 5), op("rhythm_repeat")], vfx="powder_plate"),
        ["Защита", "Ритм"], owner="pyro", typ="skill", cost=1, rarity=2, kind="rhythm")
    ids.append("p_rh_pause")

    add(cards, "p_rh_reprise", "p_czn_rising_dragon", "Реприза",
        use("self", [op("rhythm_return")], vfx="fuse", seal={"k": "rhythm", "n": 1}),
        ["Ритм"], owner="pyro", typ="skill", cost=1, rarity=2, kind="rhythm")
    ids.append("p_rh_reprise")

    add(cards, "p_rh_coda", "p_czn_call_response", "Кода",
        use("enemy", [op("repeat_rhythm")], range=5, vfx="fireball",
            seal={"k": "rhythm_attack", "n": 1}),
        ["Огонь", "Ритм"], owner="pyro", typ="skill", cost=2, rarity=3, kind="rhythm")
    ids.append("p_rh_coda")

    add(cards, "p_rh_crescendo", "p_chain", "Крещендо",
        use("self", [op("all_foes", do=[op("damage", 3, per={"what": "rhythm", "k": 1})])], vfx="fan_flames",
            if_=[{"when": {"k": "rhythm", "n": 4}, "do": [op("all_foes", do=[op("burn", 2)])]}]),
        ["Огонь", "Область", "Ритм"], owner="pyro", typ="attack", cost=2, rarity=3, kind="rhythm")
    ids.append("p_rh_crescendo")

    add(cards, "p_rh_final", "p_meteor", "Финальная нота",
        use("enemy", [op("damage", 0, per={"what": "rhythm", "k": 4})], range=5, vfx="e_meteor"),
        ["Огонь", "Ритм"], owner="pyro", typ="attack", cost=2, rarity=3, kind="rhythm")
    ids.append("p_rh_final")

    add(cards, "p_rh_symphony", "p_czn_brand", "Симфония пламени",
        use("self", [op("all_foes", do=[op("damage", 0, per={"what": "rhythm", "k": 3})])], vfx="e_meteor",
            if_=[{"when": {"k": "rhythm", "n": 4}, "do": [op("all_foes", do=[op("burn", 3)])]}]),
        ["Огонь", "Область", "Ритм"], owner="pyro", typ="skill", cost=3, rarity=4, kind="rhythm")
    ids.append("p_rh_symphony")
    return ids


def main():
    data = json.load(open(P_CARDS, encoding="utf-8"))
    cards = data["cards"]
    for c in cards.values():
        tags = c.get("tags")
        if tags and "Сила" in tags:
            c["tags"] = ["Постоянство" if t == "Сила" else t for t in tags]
    merc_ids = merc(cards)
    pyro_ids = pyro(cards)

    # Ритм на существующих картах Тенебрии: тег связывает их с пейоффами.
    for cid in ("p_czn_encore", "p_czn_soliloquy", "p_czn_call_response", "p_czn_soulfire"):
        tags = [t for t in cards[cid].get("tags", []) if t == "Ритм" or not t.endswith("Ритм")]
        if "Ритм" not in tags:
            tags.append("Ритм")
        cards[cid]["tags"] = tags

    heroes = json.load(open(P_HEROES, encoding="utf-8"))
    h = heroes["heroes"]["merc"]
    for key in ("passives", "starter_by_variant", "rewards_by_variant", "reward_guarantee"):
        h.pop(key, None)
    h["rewards"] = list(dict.fromkeys(h.get("rewards", []) + merc_ids))
    hp = heroes["heroes"]["pyro"]
    hp["rewards"] = list(dict.fromkeys(hp.get("rewards", []) + pyro_ids))
    for pool in (hp.get("rewards_by_variant") or {}).values():
        pool[:] = list(dict.fromkeys(pool + pyro_ids))

    json.dump(data, open(P_CARDS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(heroes, open(P_HEROES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Наёмник:", len(merc_ids), "—", ", ".join(merc_ids))
    print("Пиромантка:", len(pyro_ids), "—", ", ".join(pyro_ids))


if __name__ == "__main__":
    main()
