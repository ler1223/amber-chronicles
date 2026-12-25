"""Переработка нейтральных карт «Спуска» и «Рощи».

Нейтралы делятся на два слоя:
- вспомогательные: простая задача без особых условий, чуть слабее классовых карт с условиями;
- билдообразующие: сильное условие и сильная награда (body_slam, charge, blood_sweep, battle_rage).

Запускать после генераторов карт и тиров:
    python tools/descent_epiphanies.py
    python tools/descent_czn_pack.py
    python tools/descent_field_cards.py
    python tools/descent_tiers.py
    python tools/grove_neutral_cards.py

Скрипт идемпотентен: меняет только тела, теги, цены и ветки прозрений нейтральных карт,
сохраняя иллюстрации, source, редкость и категорию.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P_CARDS = os.path.join(ROOT, "data", "deck", "cards.json")


def op(name, n=None, **kw):
    o = {"op": name}
    if n is not None:
        o["n"] = n
    o.update(kw)
    return o


def D(n, **kw):
    return op("damage", n, **kw)


def B(n):
    return op("block", n)


def iff(when, *, plus=None, mult=None, do=None, repeat=None):
    d = {"when": when}
    if plus is not None:
        d["plus"] = plus
    if mult is not None:
        d["mult"] = mult
    if do:
        d["do"] = list(do)
    if repeat:
        d["repeat"] = repeat
    return d


def adj(*ops):
    return {"op": "aoe_adjacent", "do": list(ops)}


def main(target="self", do=(), *, vfx=None, **kw):
    d = {"target": target, "do": list(do)}
    if vfx:
        d["vfx"] = vfx
    d.update(kw)
    return d


def enemy(rng, do, *, los=True, ranged=False, **kw):
    d = main("enemy", do, range=rng, **kw)
    if los:
        d["los"] = True
    if ranged:
        d["ranged"] = True
    return d


def reach(n, do, **kw):
    return main("reach", do, reach=n, **kw)


def step(n, do, **kw):
    return main("cell_step", do, step=n, **kw)


def V(label, option_main=None, name=None, **top):
    v = {"label": label}
    if name:
        v["name"] = name
    if option_main is not None:
        v["main"] = option_main
    v.update(top)
    return v


def build(defs, cid, *, cost, typ, tags, body, options, uses=None, alt=None, exhaust=None):
    old = defs[cid]
    vfx = (old.get("main") or {}).get("vfx")
    if vfx and "vfx" not in body:
        body = dict(body, vfx=vfx)

    def add_vfx(m):
        if isinstance(m, dict) and vfx and "vfx" not in m:
            return dict(m, vfx=vfx)
        return m

    clean_options = []
    for opt in options:
        opt = dict(opt)
        if isinstance(opt.get("main"), dict):
            opt["main"] = add_vfx(opt["main"])
        clean_options.append(opt)
    if uses is None:
        growth = old.get("growth") or [{}]
        uses = growth[0].get("uses", 3)
    old.update(
        name=old["name"],
        cost=cost,
        type=typ,
        tags=list(tags),
        main=body,
        growth=[{"uses": uses, "options": clean_options}],
    )
    if alt is not None:
        old["alt"] = alt
    if exhaust is None:
        old.pop("exhaust", None)
    else:
        old["exhaust"] = bool(exhaust)
    return old


def patch(defs):
    NO_ALT = {"target": "none", "do": []}

    # ------------------------------------------------------------ I ранг: вспомогательные
    old = defs["lunge"]
    old["name"] = "Выпад"
    build(defs, "lunge", cost=1, typ="attack", tags=["Удар", "Шаг"],
          body=reach(1, [D(6)]), alt=NO_ALT, uses=4, options=[
              V("Острее", reach(1, [D(8)])),
              V("Ударить и отойти", reach(1, [D(6), op("retreat", 2)]), "Выпад с отходом"),
              V("Вскрыть защиту", reach(1, [D(5), op("vulnerable", 1)]), "Колющий выпад"),
              V("Длиннее", reach(2, [D(6)]), "Длинный выпад"),
              V("Первым делом", reach(1, [D(6)], **{"if": [iff({"k": "first"}, mult=2)]}), "Первый выпад"),
          ])

    build(defs, "lunge_rush", cost=1, typ="attack", tags=["Шаг", "Удар"],
          body=reach(3, [D(5)]), alt=NO_ALT, uses=4, options=[
              V("Острее", reach(3, [D(7)])),
              V("Дальше", reach(5, [D(5)]), "Дальний рывок"),
              V("С толчком", reach(3, [D(4), op("push", 2)]), "Сшибающий рывок"),
              V("Под щитом", reach(3, [B(4), D(5)]), "Рывок под щитом"),
              V("Не сбавляя хода", reach(3, [D(5)], **{"if": [iff({"k": "run", "n": 3}, do=[op("draw", 1)])]}), "Пробежка"),
          ])

    old = defs["hook"]
    old["name"] = "Цепной крюк"
    build(defs, "hook", cost=1, typ="attack", tags=["Толчок"],
          body=enemy(4, [op("pull", 2), D(4)]), alt=NO_ALT, uses=3, options=[
              V("Острее", enemy(4, [op("pull", 2), D(6)])),
              V("Подсечь", enemy(4, [op("pull", 2), D(4), op("weak", 1)]), "Подсекающий крюк"),
              V("Дальше", enemy(6, [op("pull", 3), D(4)]), "Длинная цепь"),
              V("Подтянуть и врезать", enemy(4, [op("pull", 2), D(4)], **{"if": [iff({"k": "adjacent"}, plus=5)]}), "Крюк и кулак"),
              V("Приковать", enemy(4, [op("pull", 2), op("root", 1), D(4)]), "Цепь"),
          ])

    build(defs, "brace", cost=1, typ="skill", tags=["Защита"],
          body=main("self", [B(6), op("cleanse")]), alt=NO_ALT, uses=4, options=[
              V("Крепче", main("self", [B(8), op("cleanse")])),
              V("За укрытием", main("self", [B(6), op("cleanse")], **{"if": [iff({"k": "cover"}, do=[B(5)])]}), "Не сдвинуть"),
              V("Собраться", main("self", [B(6), op("cleanse"), op("draw", 1)]), "Собраться"),
              V("С шипами", main("self", [B(5), op("cleanse"), op("thorns", 2)]), "Стальной хребет"),
              V("Не сходя с места", main("self", [B(6), op("cleanse")], **{"if": [iff({"k": "not_walked"}, do=[B(3)])]}), "Спокойная стойка"),
          ])

    build(defs, "n_hand_copy", cost=0, typ="skill", tags=["Комбо"],
          body=main("copy_hand", [op("copy_hand")]), alt=NO_ALT, uses=3, options=[
              V("С защитой", main("copy_hand", [op("copy_hand"), B(2)])),
              V("С добором", main("copy_hand", [op("copy_hand"), op("draw", 1)])),
              V("С контратакой", main("copy_hand", [op("copy_hand"), op("counter", 1)])),
              V("С обороной", main("copy_hand", [op("copy_hand"), op("fort")])),
              V("Сохранение", None, retain=True),
          ])

    # ------------------------------------------------------------ II ранг: вспомогательные + один билд
    build(defs, "body_slam", cost=1, typ="attack", tags=["Удар", "Защита", "Толчок"],
          body=main("enemy", [op("body_slam", 3)], range=1, vfx="shield_bash",
                    **{"if": [iff({"k": "shielded", "n": 10}, plus=5, do=[op("push", 2)])]}),
          alt=main("self", [B(2)]), uses=3, options=[
              V("Сильнее", main("enemy", [op("body_slam", 4)], range=1,
                                **{"if": [iff({"k": "shielded", "n": 10}, plus=5, do=[op("push", 2)])]})),
              V("С подходом", reach(2, [op("body_slam", 3)],
                                    **{"if": [iff({"k": "shielded", "n": 10}, plus=5, do=[op("push", 2)])]}), "Бросок телом"),
              V("Добить", main("enemy", [op("body_slam", 3)], range=1,
                               **{"if": [iff({"k": "shielded", "n": 10}, plus=5, do=[op("push", 2)]),
                                         iff({"k": "wounded"}, mult=2)]}), "Раздавить"),
              V("Дважды в серии", main("enemy", [op("body_slam", 3)], range=1,
                                       **{"if": [iff({"k": "shielded", "n": 10}, plus=5, do=[op("push", 2)]),
                                                 iff({"k": "series", "n": 2}, repeat=1)]}), "Град ударов"),
              V("Сквозь щит", main("enemy", [op("body_slam", 3)], range=1,
                                    **{"if": [iff({"k": "shielded", "n": 10}, plus=5, do=[op("push", 2)]),
                                              iff({"k": "guarded"}, plus=5)]}), "Пробой"),
          ])

    build(defs, "riposte", cost=1, typ="skill", tags=["Защита", "Шипы"],
          body=main("self", [B(5), op("thorns", 2)], vfx="riposte"),
          alt=main("self", [B(2)]), uses=4, options=[
              V("Крепче", main("self", [B(8), op("thorns", 3)])),
              V("Колючая стена", main("self", [B(4), op("thorns", 5)]), "Колючая стена"),
              V("Встречный удар", main("enemy", [B(4), op("thorns", 2), D(3)], range=1), "Встречный удар"),
              V("Против толпы", main("self", [B(5), op("thorns", 2)],
                                      **{"if": [iff({"k": "surrounded"}, do=[op("thorns", 3)])]}), "Ёж"),
              V("Ответить на удар", None, "Ответ",
                echo={"on": "hit", "do": [D(4)], "aim": "source", "vfx": "riposte"}),
          ])

    old = defs["shield_ram"]
    old["name"] = "Толчок щитом"
    build(defs, "shield_ram", cost=1, typ="attack", tags=["Удар", "Толчок"],
          body=enemy(1, [D(6), op("push", 1)], los=False), alt=NO_ALT, uses=3, options=[
              V("Острее", enemy(1, [D(8), op("push", 1)], los=False)),
              V("В стену", enemy(1, [op("collide_x2"), D(6), op("push", 1)], los=False), "Таран в стену"),
              V("С подходом", reach(2, [D(6), op("push", 1)]), "Щитовой натиск"),
              V("Укрыться щитом", enemy(1, [B(4), D(6), op("push", 1)], los=False), "Таран под щитом"),
              V("Оглушить у стены", enemy(1, [D(6), op("push", 2)], los=False,
                                          **{"if": [iff({"k": "wall"}, do=[op("stun")])]}), "Сокрушающий таран"),
          ])

    build(defs, "sweep", cost=1, typ="attack", tags=["Удар", "Область", "Толчок"],
          body=main("self", [adj(D(5), op("push", 1))], vfx="whirlwind"), alt=NO_ALT, uses=4, options=[
              V("Острее", main("self", [adj(D(7), op("push", 1))])),
              V("Круговая оборона", main("self", [adj(D(5), op("push", 1))],
                                         **{"if": [iff({"k": "surrounded"}, do=[B(6)])]}), "Круговая сшибка"),
              V("Разметать", main("self", [adj(D(4), op("push", 2))]), "Разметать"),
              V("Подсечка", main("self", [adj(D(5), op("push", 1), op("weak", 1))]), "Подсечка"),
              V("Ворваться", step(1, [adj(D(5), op("push", 1))]), "Ворваться в строй"),
          ])

    build(defs, "wall_smash", cost=1, typ="skill", tags=["Толчок"],
          body=enemy(3, [op("push", 2), op("draw", 1)], vfx="inspire"), alt=NO_ALT, uses=3, options=[
              V("Сильнее", enemy(3, [op("push", 3), op("draw", 1)]), "Ломать о стены"),
              V("Больше карт", enemy(3, [op("push", 2), op("draw", 2)])),
              V("Плечом", enemy(1, [op("push", 3), op("draw", 1)]), "Плечом в стену"),
              V("С опорой", enemy(3, [op("push", 2), op("draw", 1), B(4)]), "Упор у стены"),
              V("В два толчка", enemy(3, [op("push", 4), op("draw", 1)]), "Двойной толчок"),
          ])

    build(defs, "war_cry", cost=1, typ="skill", tags=["Клич", "Область", "Изгнание"], exhaust=True,
          body=main("self", [op("strength", 2), {"op": "aoe_radius", "r": 1, "do": [op("weak", 1)]}],
                    vfx="e_war_cry", no_ballista=True),
          alt=NO_ALT, uses=2, options=[
              V("Сильнее", main("self", [op("strength", 3), {"op": "aoe_radius", "r": 1, "do": [op("weak", 1)]}],
                                no_ballista=True)),
              V("Устрашить", main("self", [op("strength", 1), {"op": "aoe_radius", "r": 1,
                                                               "do": [op("weak", 2), op("vulnerable", 1)]}],
                                  no_ballista=True), "Устрашение"),
              V("Не сгорает", main("self", [op("strength", 1), {"op": "aoe_radius", "r": 1, "do": [op("weak", 1)]}],
                                   no_ballista=True), "Боевая песня", exhaust=False),
              V("Клич натиска", main("self", [op("strength", 2), {"op": "aoe_radius", "r": 1, "do": [op("weak", 1)]},
                                               op("draw", 1)], no_ballista=True), "Клич натиска"),
              V("Призыв к бою", main("self", [op("strength", 2), {"op": "aoe_radius", "r": 1, "do": [op("weak", 1)]},
                                               op("empower", 4, tag="Удар")], no_ballista=True), "Призыв к бою"),
          ])

    # ------------------------------------------------------------ CZN-нейтралы: простые роли
    build(defs, "n_czn_adagio", cost=0, typ="skill", tags=["Комбо", "Изгнание"], exhaust=True,
          body=main("self", [op("draw", 2), op("discard_choose", 2)]), alt=NO_ALT, uses=3, options=[
              V("Сильнее", main("self", [op("draw", 3), op("discard_choose", 2)])),
              V("С защитой", main("self", [op("draw", 2), B(3), op("discard_choose", 2)])),
              V("С энергией", main("self", [op("draw", 2), op("resource", 1), op("discard_choose", 2)])),
              V("С лечением", main("self", [op("draw", 2), op("heal", 2), op("discard_choose", 2)])),
              V("С очищением", main("self", [op("draw", 2), op("cleanse"), op("discard_choose", 2)])),
          ])

    build(defs, "n_czn_precision", cost=1, typ="attack", tags=["Выстрел"],
          body=enemy(6, [D(6)], ranged=True), alt=NO_ALT, uses=4, options=[
              V("Острее", enemy(6, [D(8)], ranged=True)),
              V("С добором", enemy(6, [D(6), op("draw", 1)], ranged=True)),
              V("С защитой", enemy(6, [D(6), B(3)], ranged=True)),
              V("С меткой", enemy(6, [D(6), op("mark", 1)], ranged=True)),
              V("С энергией", enemy(6, [D(6), op("resource", 1)], ranged=True)),
          ])

    build(defs, "n_czn_quick_shell", cost=1, typ="attack", tags=["Выстрел", "Комбо"],
          body=enemy(5, [D(5), op("draw", 1)], ranged=True), alt=NO_ALT, uses=4, options=[
              V("Сильнее", enemy(5, [D(7), op("draw", 1)], ranged=True)),
              V("С добором", enemy(5, [D(5), op("draw", 2)], ranged=True)),
              V("С защитой", enemy(5, [D(5), op("draw", 1), B(3)], ranged=True)),
              V("С меткой", enemy(5, [D(5), op("draw", 1), op("mark", 1)], ranged=True)),
              V("С энергией", enemy(5, [D(5), op("draw", 1), op("resource", 1)], ranged=True)),
          ])

    build(defs, "n_czn_protective", cost=1, typ="skill", tags=["Защита"],
          body=main("self", [B(6)]), alt=NO_ALT, uses=3, options=[
              V("Сильнее", main("self", [B(9)])),
              V("С добором", main("self", [B(6), op("draw", 1)])),
              V("С шипами", main("self", [B(6), op("thorns", 2)])),
              V("С очищением", main("self", [B(6), op("cleanse")])),
              V("С энергией", main("self", [B(6), op("resource", 1)])),
          ])

    build(defs, "n_czn_pulverize", cost=2, typ="attack", tags=["Выстрел", "Удар", "Комбо"],
          body=enemy(4, [D(4), D(4), op("draw", 1)], ranged=True), alt=NO_ALT, uses=4, options=[
              V("Сильнее", enemy(4, [D(5), D(5), op("draw", 1)], ranged=True)),
              V("С добором", enemy(4, [D(4), D(4), op("draw", 2)], ranged=True)),
              V("С защитой", enemy(4, [D(4), D(4), op("draw", 1), B(3)], ranged=True)),
              V("С меткой", enemy(4, [D(4), D(4), op("draw", 1), op("mark", 1)], ranged=True)),
              V("С энергией", enemy(4, [D(4), D(4), op("draw", 1), op("resource", 1)], ranged=True)),
          ])

    build(defs, "n_czn_pierce", cost=2, typ="attack", tags=["Выстрел", "Клич", "Кровь"],
          body=enemy(6, [D(8), op("vulnerable", 1), op("weak", 1), op("bleed", 2)], ranged=True),
          alt=NO_ALT, uses=4, options=[
              V("Сильнее", enemy(6, [D(11), op("vulnerable", 2), op("weak", 2), op("bleed", 3)], ranged=True)),
              V("С добором", enemy(6, [D(8), op("vulnerable", 1), op("weak", 1), op("bleed", 2), op("draw", 1)], ranged=True)),
              V("С защитой", enemy(6, [D(8), op("vulnerable", 1), op("weak", 1), op("bleed", 2), B(3)], ranged=True)),
              V("С меткой", enemy(6, [D(8), op("vulnerable", 1), op("weak", 1), op("bleed", 2), op("mark", 1)], ranged=True)),
              V("С энергией", enemy(6, [D(8), op("vulnerable", 1), op("weak", 1), op("bleed", 2), op("resource", 1)], ranged=True)),
          ])

    build(defs, "n_czn_rally", cost=1, typ="skill", tags=["Комбо"],
          body=main("self", [op("draw", 1), op("resource", 1)]), alt=NO_ALT, uses=3, options=[
              V("Сильнее", main("self", [op("draw", 2), op("resource", 1)])),
              V("С защитой", main("self", [op("draw", 1), op("resource", 1), B(3)])),
              V("С настроем", main("self", [op("draw", 1), op("resource", 1), op("empower", 3, tag="Удар")]), "С настроем"),
              V("С энергией", main("self", [op("draw", 1), op("resource", 2)])),
              V("С лечением", main("self", [op("draw", 1), op("resource", 1), op("heal", 2)])),
          ])

    build(defs, "n_czn_reorganize", cost=1, typ="skill", tags=["Комбо", "Изгнание"], exhaust=True,
          body=main("self", [op("draw", 3)]), alt=NO_ALT, uses=3, options=[
              V("Сильнее", main("self", [op("draw", 4)])),
              V("С защитой", main("self", [op("draw", 3), B(3)])),
              V("С лечением", main("self", [op("draw", 3), op("heal", 3)])),
              V("С энергией", main("self", [op("draw", 3), op("resource", 1)])),
              V("С подготовкой", main("self", [op("draw", 3), op("empower", 3, tag="Удар")])),
          ])

    build(defs, "n_czn_soul_riff", cost=1, typ="skill", tags=["Комбо"],
          body=main("self", [op("heal", 4), op("draw", 1)]), alt=NO_ALT, uses=3, options=[
              V("Сильнее", main("self", [op("heal", 6), op("draw", 2)])),
              V("С добором", main("self", [op("heal", 4), op("draw", 2)])),
              V("С защитой", main("self", [op("heal", 4), op("draw", 1), B(3)])),
              V("С очищением", main("self", [op("heal", 4), op("draw", 1), op("cleanse")])),
              V("С энергией", main("self", [op("heal", 4), op("draw", 1), op("resource", 1)])),
          ])

    # ------------------------------------------------------------ III ранг: билдообразующие
    old = defs["charge"]
    old["name"] = "Прорыв"
    build(defs, "charge", cost=2, typ="attack", tags=["Удар", "Шаг", "Толчок"],
          body=reach(4, [D(8), op("push", 1)],
                     **{"if": [iff({"k": "wall"}, plus=8, do=[op("stun")])]}),
          alt=main("cell_dash", [], dash=3), uses=3, options=[
              V("Острее", reach(4, [D(11), op("push", 1)],
                                **{"if": [iff({"k": "wall"}, plus=8, do=[op("stun")])]})),
              V("С разбега", reach(4, [D(8), op("push", 1)],
                                   **{"if": [iff({"k": "wall"}, plus=8, do=[op("stun")]),
                                             iff({"k": "run", "n": 3}, plus=4)]}), "Натиск с разбега"),
              V("В стену", reach(4, [D(10), op("push", 2)],
                                 **{"if": [iff({"k": "wall"}, plus=8, do=[op("stun")])]}), "Натиск в стену"),
              V("Под щитом", reach(4, [B(5), D(8), op("push", 1)],
                                   **{"if": [iff({"k": "wall"}, plus=8, do=[op("stun")])]}), "Таранный натиск"),
              V("Дальше", reach(6, [D(8), op("push", 1)],
                                **{"if": [iff({"k": "wall"}, plus=8, do=[op("stun")])]}), "Прорыв"),
          ])

    build(defs, "blood_sweep", cost=1, typ="attack", tags=["Удар", "Область", "Кровь"],
          body=main("self", [op("lose_hp", 3), adj(D(8))],
                    **{"if": [iff({"k": "hurt"}, plus=8, do=[op("heal", 4)])]}),
          alt=NO_ALT, uses=3, options=[
              V("Острее", main("self", [op("lose_hp", 3), adj(D(12))],
                               **{"if": [iff({"k": "hurt"}, plus=8, do=[op("heal", 4)])]})),
              V("Пить кровь", main("self", [op("lose_hp", 3), adj(D(8))],
                                   **{"if": [iff({"k": "hurt"}, plus=8, do=[op("heal", 6)])]}), "Кровопийца"),
              V("Ярость", main("self", [op("lose_hp", 3), adj(D(8)), op("strength", 1)],
                               no_ballista=True,
                               **{"if": [iff({"k": "hurt"}, plus=8, do=[op("heal", 4)])]}), "Кровавая ярость"),
              V("С шагом", step(1, [op("lose_hp", 3), adj(D(8))],
                                **{"if": [iff({"k": "hurt"}, plus=8, do=[op("heal", 4)])]}), "Кровавый рывок"),
              V("Добить раненых", main("self", [op("lose_hp", 3), adj(D(8))],
                                       **{"if": [iff({"k": "hurt"}, plus=8, do=[op("heal", 4)]),
                                                 iff({"k": "wounded"}, plus=4)]}), "Резня"),
          ])

    rage_power = {"on": "turn", "when": {"k": "hurt"},
                  "do": [op("resource", 2), op("draw", 1)]}

    def rage_main(do, power=None):
        return main("self", do, power=power or rage_power, vfx="undying_rage")

    build(defs, "battle_rage", cost=1, typ="power", tags=["Кровь", "Изгнание"], exhaust=True,
          body=rage_main([op("draw", 1)]), alt=NO_ALT, uses=2, options=[
              V("Сильнее", rage_main([op("draw", 1)], {
                  "on": "turn", "when": {"k": "hurt"}, "do": [op("resource", 3), op("draw", 1)]})),
              V("Вспышка", rage_main([op("lose_hp", 4), op("resource", 2), op("draw", 1)]), "Вспышка ярости"),
              V("Холодная голова", rage_main([B(8), op("draw", 1)]), "Холодный раж"),
              V("Закалка", rage_main([op("draw", 1)], {
                  "on": "turn", "when": {"k": "hurt"}, "do": [op("resource", 2), op("draw", 1), B(4)]}),
                "Несгибаемый раж"),
              V("Больше карт", rage_main([op("draw", 2)], {
                  "on": "turn", "when": {"k": "hurt"}, "do": [op("resource", 2), op("draw", 2)]}), "Неистовство"),
          ])


FORM_POOL = ["n_form_circle", "n_form_triangle", "n_form_square"]


def add_form(n=1, **kw):
    return op("add_form", n, pool=list(FORM_POOL), prompt="Выбери форму", **kw)


def _new_from(cards, cid, template, *, name, cost, typ, tags, body, options, rarity,
               source=None, rules=(), token=False, ill_src=None, ill_shift=(0.0, 0.0), art=None):
    c = json.loads(json.dumps(cards[template], ensure_ascii=False))
    c["name"] = name
    c["cost"] = cost
    c["type"] = typ
    c["tags"] = list(tags)
    c["rarity"] = rarity
    c["category"] = "token" if token else "neutral"
    c["main"] = body
    c["alt"] = {"target": "none", "do": []}
    c["rules"] = list(rules)
    for field in ("growth", "power", "source", "owner", "exhaust", "retain", "levels", "rank_labels",
                  "react", "token", "battle_only"):
        c.pop(field, None)
    if token:
        c["token"] = True
    else:
        c["growth"] = [{"uses": 3, "options": options}]
        if source:
            c["source"] = dict(source, game="CZN")
    if art:
        c["art"] = art
    if ill_src:
        c["ill"] = [ill_src, 0.5, 0.5, 0.8]
    if ill_shift != (0.0, 0.0) and c.get("ill"):
        ill = list(c["ill"])
        ill[1] = round(min(0.97, max(0.03, ill[1] + ill_shift[0])), 4)
        ill[2] = round(min(0.97, max(0.03, ill[2] + ill_shift[1])), 4)
        c["ill"] = ill
    cards[cid] = c
    return c


def patch_tiphera(cards):
    """Карты Тиферы как нейтральные: генераторы Форм, сведение, дублирование и Гармония."""
    # ---------------- Тифера: карты-Формы (нейтральные)
    form_source = lambda name, effect: {"character": "Tiphera", "name": name, "effect": effect}
    _new_from(
        cards, "n_form_seed", "n_czn_adagio",
        name="Семя форм", cost=1, typ="skill", rarity=2,
        tags=["Форма", "Создание"],
        body=main("self", [add_form(2)], vfx="focus"),
        options=[
            V("Обильнее", main("self", [add_form(3)], vfx="focus")),
            V("С защитой", main("self", [add_form(2), B(3)], vfx="focus")),
            V("С добором", main("self", [add_form(2), op("draw", 1)], vfx="focus")),
            V("С лечением", main("self", [add_form(2), op("heal", 3)], vfx="focus")),
            V("С энергией", main("self", [add_form(2), op("resource", 1)], vfx="focus")),
        ],
        source=form_source("Quantum Seed", "Create 2 Archetype cards · Draw 1"),
        ill_shift=(0.031, 0.017),
    )
    _new_from(
        cards, "n_form_convergence", "n_czn_reorganize",
        name="Сведение форм", cost=1, typ="skill", rarity=2,
        tags=["Форма", "Комбо", "Сохранение"], rules=["retain"],
        body=main("self", [op("converge_forms"), op("draw", 1)], vfx="focus"),
        options=[
            V("С добором", main("self", [op("converge_forms"), op("draw", 2)], vfx="focus")),
            V("С защитой", main("self", [op("converge_forms"), op("draw", 1), B(3)], vfx="focus")),
            V("С лечением", main("self", [op("converge_forms"), op("draw", 1), op("heal", 2)], vfx="focus")),
            V("С энергией", main("self", [op("converge_forms"), op("draw", 1), op("resource", 1)], vfx="focus")),
            V("С копией", main("self", [op("converge_forms"), add_form(1)], vfx="focus"), "Сведение и копия"),
        ],
        source=form_source("Form Convergence", "Retain · Change all Archetype cards in hand"),
        ill_shift=(-0.033, 0.019),
    )
    _new_from(
        cards, "n_dual_form", "n_czn_rally",
        name="Двойное творение", cost=1, typ="power", rarity=3,
        tags=["Форма", "Создание"],
        body={"target": "self", "do": [add_form(1)], "power": {"mod": "form_duplicate"}, "vfx": "focus"},
        options=[
            V("Сильнее", {"target": "self", "do": [add_form(2)], "power": {"mod": "form_duplicate"}, "vfx": "focus"}),
            V("С добором", {"target": "self", "do": [add_form(1), op("draw", 1)], "power": {"mod": "form_duplicate"}, "vfx": "focus"}),
            V("С защитой", {"target": "self", "do": [add_form(1), B(3)], "power": {"mod": "form_duplicate"}, "vfx": "focus"}),
            V("С лечением", {"target": "self", "do": [add_form(1), op("heal", 2)], "power": {"mod": "form_duplicate"}, "vfx": "focus"}),
            V("С энергией", {"target": "self", "do": [add_form(1), op("resource", 1)], "power": {"mod": "form_duplicate"}, "vfx": "focus"}),
        ],
        source=form_source("Dual Creation", "When 2 Archetype cards are created, create 1 identical card"),
        ill_shift=(0.029, -0.021),
    )
    def harmony(do, **extra):
        m = {"target": "enemy", "range": 1, "do": do,
             "if": [{"when": {"k": "allin"}, "repeat": 1}], "vfx": "power_strike"}
        m.update(extra)
        return m

    _new_from(
        cards, "n_form_harmony", "n_czn_pulverize",
        name="Гармония форм", cost=2, typ="attack", rarity=3,
        tags=["Форма", "Удар", "Защита", "Комбо"],
        body=harmony([D(4), B(3), op("heal", 2), op("draw", 1)]),
        options=[
            V("Острее", harmony([D(6), B(3), op("heal", 2), op("draw", 1)])),
            V("Крепче", harmony([D(4), B(5), op("heal", 2), op("draw", 1)])),
            V("С меткой", harmony([D(4), B(3), op("heal", 2), op("draw", 1), op("mark", 1)])),
            V("С толчком", harmony([D(4), B(3), op("heal", 2), op("draw", 1), op("push", 1)])),
            V("С уязвимостью", harmony([D(4), B(3), op("heal", 2), op("draw", 1), op("vulnerable", 1)])),
        ],
        source=form_source("Creation and Destruction", "Defense-Based Damage · Shield · Heal · Harmonization: double all effects"),
        ill_shift=(-0.027, -0.019),
    )

    # ---------------- Формы-токены
    _new_from(
        cards, "n_form_circle", "t_tlen",
        name="Форма: Круг", cost=0, typ="skill", rarity=0, tags=["Форма"], token=True,
        body={"target": "self", "do": [op("resource", 1), op("heal", 1)], "vfx": "inspire"},
        options=[], ill_src="card_e_moon_flower",
    )
    cards["n_form_circle"].update(art="gift_spellsurge", exhaust=True, form_token=True)
    _new_from(
        cards, "n_form_triangle", "t_tlen",
        name="Форма: Треугольник", cost=0, typ="skill", rarity=0, tags=["Форма", "Клич"], token=True,
        body={"target": "self", "do": [B(2), op("empower", 2, type="attack")], "vfx": "brace"},
        options=[], ill_src="card_e_moon_shield",
    )
    cards["n_form_triangle"].update(art="gift_deep_focus", exhaust=True, form_token=True)
    _new_from(
        cards, "n_form_square", "t_tlen",
        name="Форма: Квадрат", cost=0, typ="skill", rarity=0, tags=["Форма", "Комбо"], token=True,
        body={"target": "self", "do": [op("heal", 1), op("draw", 1)], "vfx": "focus"},
        options=[], ill_src="card_e_star_well",
    )
    cards["n_form_square"].update(art="gift_elusive_step", exhaust=True, form_token=True)


ORDER_POOL = ["n_order_hunt", "n_order_guard", "n_order_flow"]


def choose_order(n=1):
    return op("choose_token", n, pool=list(ORDER_POOL), prompt="Какой заказ взять",
              text="Выбрать заказ и вложить его в руку.")


def dice_op(energy=1, block=5, dmg=5):
    return op("dice", faces=[
        {"label": "Энергия", "do": [op("resource", energy), op("draw", 1)]},
        {"label": "Щит", "do": [B(block)]},
        {"label": "Удар", "do": [op("damage_nearest", dmg)]},
    ], text=f"Бросить кость (1–3): {energy} энергия и карта / {block} защиты / {dmg} урона ближайшему врагу.")


def patch_cassius_and_nia(cards):
    """Нейтральные пакеты Кассия (заказы, кости, перетасовка) и Нии (проц, любопытство, сброс)."""
    source = lambda char, name, eff: {"character": char, "name": name, "effect": eff}
    _new_from(
        cards, "n_cassius_order", "n_czn_reorganize",
        name="Заказ", cost=1, typ="skill", rarity=3, tags=["Комбо", "Создание"],
        body=main("self", [choose_order()], vfx="focus"),
        options=[
            V("Щедрый заказ", main("self", [choose_order(2)], vfx="focus")),
            V("С защитой", main("self", [choose_order(), B(3)], vfx="focus")),
            V("С добором", main("self", [choose_order(), op("draw", 1)], vfx="focus")),
            V("С энергией", main("self", [choose_order(), op("resource", 1)], vfx="focus")),
            V("С очищением", main("self", [choose_order(), op("cleanse")], vfx="focus")),
        ],
        source=source("Cassius", "Pop Eyed Popper", "Start a random Quest"),
    )
    _new_from(
        cards, "n_cassius_shuffle", "n_czn_soul_riff",
        name="Перетасовка", cost=1, typ="skill", rarity=2, tags=["Комбо"],
        body=main("self", [op("redraw_hand", 1)], vfx="focus"),
        options=[
            V("Щедрее", main("self", [op("redraw_hand", 2)], vfx="focus")),
            V("Под защитой", main("self", [op("redraw_hand", 1), B(4)], vfx="focus")),
            V("С добором", main("self", [op("redraw_hand", 1), op("draw", 1)], vfx="focus")),
            V("С энергией", main("self", [op("redraw_hand", 1), op("resource", 1)], vfx="focus")),
            V("С лечением", main("self", [op("redraw_hand", 1), op("heal", 2)], vfx="focus")),
        ],
        source=source("Cassius", "Shuffle", "Discard all cards in hand · Draw for each discarded"),
    )
    _new_from(
        cards, "n_cassius_dice", "n_czn_soul_riff",
        name="Кости судьбы", cost=1, typ="skill", rarity=2, tags=["Комбо"],
        body=main("self", [dice_op()], vfx="focus"),
        options=[
            V("Точнее", main("self", [dice_op(1, 6, 6)], vfx="focus")),
            V("С защитой", main("self", [dice_op(), B(2)], vfx="focus")),
            V("С добором", main("self", [dice_op(), op("draw", 1)], vfx="focus")),
            V("С энергией", main("self", [dice_op(2)], vfx="focus")),
            V("С лечением", main("self", [dice_op(), op("heal", 2)], vfx="focus")),
        ],
        source=source("Cassius", "Devil Dice", "Damage · Draw 1"),
    )
    _new_from(
        cards, "n_cassius_joker", "n_czn_reorganize",
        name="Джокер", cost=1, typ="skill", rarity=3, tags=["Комбо"],
        body=main("self", [op("select_draw", look=4)], vfx="focus"),
        options=[
            V("Шире", main("self", [op("select_draw", look=6)], vfx="focus")),
            V("С защитой", main("self", [op("select_draw", look=4), B(3)], vfx="focus")),
            V("С добором", main("self", [op("select_draw", look=4), op("draw", 1)], vfx="focus")),
            V("С энергией", main("self", [op("select_draw", look=4), op("resource", 1)], vfx="focus")),
            V("С лечением", main("self", [op("select_draw", look=4), op("heal", 2)], vfx="focus")),
        ],
        source=source("Cassius", "Joker", "Select and Draw 1 card from Draw Pile"),
    )
    # три заказа-отклика, которые ждут условие в руке и тратятся при срабатывании
    _new_from(
        cards, "n_order_hunt", "t_tlen",
        name="Заказ: охота", cost=0, typ="skill", rarity=0, tags=["Комбо"], token=True,
        body={"target": "self", "do": [], "vfx": "focus"}, options=[],
        rules=["retain", "unactivatable"], ill_src="card_e_star_ash",
    )
    cards["n_order_hunt"].update(
        art="gift_deep_focus", react=True,
        echo={"when": {"k": "after", "tag": "Удар"}, "aim": "nearest",
              "do": [D(5), op("draw", 1)]},
    )
    _new_from(
        cards, "n_order_guard", "t_tlen",
        name="Заказ: стойка", cost=0, typ="skill", rarity=0, tags=["Комбо", "Защита"], token=True,
        body={"target": "self", "do": [], "vfx": "brace"}, options=[],
        rules=["retain", "unactivatable"], ill_src="card_e_moon_shield",
    )
    cards["n_order_guard"].update(
        art="gift_spellsurge", react=True,
        echo={"when": {"k": "after", "tag": "Защита"}, "aim": "self",
              "do": [B(6), op("resource", 1)]},
    )
    _new_from(
        cards, "n_order_flow", "t_tlen",
        name="Заказ: серия", cost=0, typ="skill", rarity=0, tags=["Комбо"], token=True,
        body={"target": "self", "do": [], "vfx": "focus"}, options=[],
        rules=["retain", "unactivatable"], ill_src="card_e_moon_flower",
    )
    cards["n_order_flow"].update(
        art="gift_elusive_step", react=True,
        echo={"when": {"k": "series", "n": 3}, "aim": "self",
              "do": [op("draw", 2), op("resource", 1)]},
    )

    _new_from(
        cards, "n_nia_proc", "n_czn_reorganize",
        name="Аккорд", cost=1, typ="skill", rarity=3, tags=["Комбо"],
        body=main("self", [op("proc", look=2, max_cost=2)], vfx="focus"),
        options=[
            V("Глубже", main("self", [op("proc", look=3, max_cost=2)], vfx="focus")),
            V("С защитой", main("self", [op("proc", look=2, max_cost=2), B(3)], vfx="focus")),
            V("С добором", main("self", [op("proc", look=2, max_cost=2), op("draw", 1)], vfx="focus")),
            V("С энергией", main("self", [op("proc", look=2, max_cost=2), op("resource", 1)], vfx="focus")),
            V("Смелее", main("self", [op("proc", look=2, max_cost=3)], vfx="focus")),
        ],
        source=source("Nia", "G Chord", "2 Decibel · Proc the top 1 card(s) in Draw Pile"),
    )
    _new_from(
        cards, "n_nia_curiosity", "n_czn_reorganize",
        name="Любопытство", cost=1, typ="skill", rarity=3, tags=["Комбо"],
        body=main("self", [op("scry_random", 3)], vfx="focus"),
        options=[
            V("Шире", main("self", [op("scry_random", 4)], vfx="focus")),
            V("С защитой", main("self", [op("scry_random", 3), B(3)], vfx="focus")),
            V("С добором", main("self", [op("scry_random", 3), op("draw", 1)], vfx="focus")),
            V("С энергией", main("self", [op("scry_random", 3), op("resource", 1)], vfx="focus")),
            V("С лечением", main("self", [op("scry_random", 3), op("heal", 2)], vfx="focus")),
        ],
        source=source("Nia", "Nia's Curiosity", "Check 3 random cards in Draw Pile · Select and Draw one · Discard the rest"),
    )
    _new_from(
        cards, "n_nia_mute", "n_czn_soul_riff",
        name="Немой акцент", cost=1, typ="skill", rarity=2, tags=["Комбо", "Защита"],
        body=main("self", [B(3), op("discard_highest", base=3, per_cost=2)], vfx="focus"),
        options=[
            V("Сильнее", main("self", [B(3), op("discard_highest", base=4, per_cost=2)], vfx="focus")),
            V("Крепче", main("self", [B(5), op("discard_highest", base=3, per_cost=2)], vfx="focus")),
            V("Дороже", main("self", [B(3), op("discard_highest", base=3, per_cost=3)], vfx="focus")),
            V("С добором", main("self", [B(3), op("discard_highest", base=3, per_cost=2), op("draw", 1)], vfx="focus")),
            V("С энергией", main("self", [B(3), op("discard_highest", base=3, per_cost=2), op("resource", 1)], vfx="focus")),
        ],
        source=source("Nia", "Mute Accent", "Discard 1 highest-Cost card · Extra Attack by its owner"),
    )
    def decibel_main(trigger, setup=()):
        return {"target": "self", "do": list(setup),
                "power": {"on": "shuffle", "once": True, "aim": "nearest", "do": list(trigger)},
                "vfx": "focus"}
    _new_from(
        cards, "n_nia_decibel", "n_czn_adagio",
        name="Громкость", cost=1, typ="power", rarity=3, tags=["Комбо", "Изгнание"],
        body=decibel_main([D(4), op("resource", 1)]),
        options=[
            V("Громче", decibel_main([D(6), op("resource", 1)])),
            V("С добором", decibel_main([D(4), op("resource", 1), op("draw", 1)])),
            V("С защитой", decibel_main([D(4), op("resource", 1)], [B(3)])),
            V("С лечением", decibel_main([D(4), op("resource", 1)], [op("heal", 2)])),
            V("С энергией", decibel_main([D(4), op("resource", 2)])),
        ],
        source=source("Nia", "Decibel", "On Shuffle: Extra Attack by an ally · Heal · Gain Decibel"),
    )


NEW_NEUTRALS = ("n_form_seed", "n_form_convergence", "n_dual_form", "n_form_harmony",
                "n_cassius_order", "n_cassius_shuffle", "n_cassius_dice", "n_cassius_joker",
                "n_nia_proc", "n_nia_curiosity", "n_nia_mute", "n_nia_decibel")
FORM_TOKENS = ("n_form_circle", "n_form_triangle", "n_form_square")
ORDER_TOKENS = ("n_order_hunt", "n_order_guard", "n_order_flow")


def run():
    data = json.load(open(P_CARDS, encoding="utf-8"))
    cards = data["cards"]
    patch(cards)
    patch_tiphera(cards)
    patch_cassius_and_nia(cards)
    data["neutral"] = sorted(set(data["neutral"]) | set(NEW_NEUTRALS))
    json.dump(data, open(P_CARDS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Нейтральные карты обновлены:", len(data["neutral"]))


if __name__ == "__main__":
    run()
