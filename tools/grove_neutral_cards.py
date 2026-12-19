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
          body=reach(3, [D(4)]), alt=NO_ALT, uses=4, options=[
              V("Острее", reach(3, [D(6)])),
              V("Дальше", reach(5, [D(4)]), "Дальний рывок"),
              V("С толчком", reach(3, [D(4), op("push", 2)]), "Сшибающий рывок"),
              V("Под щитом", reach(3, [B(4), D(4)]), "Рывок под щитом"),
              V("Не сбавляя хода", reach(3, [D(4)], **{"if": [iff({"k": "run", "n": 3}, do=[op("draw", 1)])]}), "Пробежка"),
          ])

    old = defs["hook"]
    old["name"] = "Цепной крюк"
    build(defs, "hook", cost=1, typ="attack", tags=["Толчок"],
          body=enemy(4, [op("pull", 2), D(3)]), alt=NO_ALT, uses=3, options=[
              V("Острее", enemy(4, [op("pull", 2), D(6)])),
              V("Подсечь", enemy(4, [op("pull", 2), D(3), op("weak", 1)]), "Подсекающий крюк"),
              V("Дальше", enemy(6, [op("pull", 3), D(3)]), "Длинная цепь"),
              V("Подтянуть и врезать", enemy(4, [op("pull", 2), D(3)], **{"if": [iff({"k": "adjacent"}, plus=5)]}), "Крюк и кулак"),
              V("Приковать", enemy(4, [op("pull", 2), op("root", 1), D(3)]), "Цепь"),
          ])

    build(defs, "brace", cost=1, typ="skill", tags=["Защита"],
          body=main("self", [B(5), op("cleanse")]), alt=NO_ALT, uses=4, options=[
              V("Крепче", main("self", [B(8), op("cleanse")])),
              V("За укрытием", main("self", [B(5), op("cleanse")], **{"if": [iff({"k": "cover"}, do=[B(5)])]}), "Не сдвинуть"),
              V("Собраться", main("self", [B(5), op("cleanse"), op("draw", 1)]), "Собраться"),
              V("С шипами", main("self", [B(4), op("cleanse"), op("thorns", 2)]), "Стальной хребет"),
              V("Не сходя с места", main("self", [B(5), op("cleanse")], **{"if": [iff({"k": "not_walked"}, do=[B(3)])]}), "Спокойная стойка"),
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
          body=enemy(1, [D(5), op("push", 1)], los=False), alt=NO_ALT, uses=3, options=[
              V("Острее", enemy(1, [D(7), op("push", 1)], los=False)),
              V("В стену", enemy(1, [op("collide_x2"), D(5), op("push", 1)], los=False), "Таран в стену"),
              V("С подходом", reach(2, [D(5), op("push", 1)]), "Щитовой натиск"),
              V("Укрыться щитом", enemy(1, [B(4), D(5), op("push", 1)], los=False), "Таран под щитом"),
              V("Оглушить у стены", enemy(1, [D(5), op("push", 2)], los=False,
                                          **{"if": [iff({"k": "wall"}, do=[op("stun")])]}), "Сокрушающий таран"),
          ])

    build(defs, "sweep", cost=1, typ="attack", tags=["Удар", "Область", "Толчок"],
          body=main("self", [adj(D(4), op("push", 1))], vfx="whirlwind"), alt=NO_ALT, uses=4, options=[
              V("Острее", main("self", [adj(D(6), op("push", 1))])),
              V("Круговая оборона", main("self", [adj(D(4), op("push", 1))],
                                         **{"if": [iff({"k": "surrounded"}, do=[B(6)])]}), "Круговая сшибка"),
              V("Разметать", main("self", [adj(D(3), op("push", 2))]), "Разметать"),
              V("Подсечка", main("self", [adj(D(4), op("push", 1), op("weak", 1))]), "Подсечка"),
              V("Ворваться", step(1, [adj(D(4), op("push", 1))]), "Ворваться в строй"),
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
          body=enemy(6, [D(5)], ranged=True), alt=NO_ALT, uses=4, options=[
              V("Острее", enemy(6, [D(7)], ranged=True)),
              V("С добором", enemy(6, [D(5), op("draw", 1)], ranged=True)),
              V("С защитой", enemy(6, [D(5), B(3)], ranged=True)),
              V("С меткой", enemy(6, [D(5), op("mark", 1)], ranged=True)),
              V("С энергией", enemy(6, [D(5), op("resource", 1)], ranged=True)),
          ])

    build(defs, "n_czn_quick_shell", cost=1, typ="attack", tags=["Выстрел", "Комбо"],
          body=enemy(5, [D(4), op("draw", 1)], ranged=True), alt=NO_ALT, uses=4, options=[
              V("Сильнее", enemy(5, [D(6), op("draw", 1)], ranged=True)),
              V("С добором", enemy(5, [D(4), op("draw", 2)], ranged=True)),
              V("С защитой", enemy(5, [D(4), op("draw", 1), B(3)], ranged=True)),
              V("С меткой", enemy(5, [D(4), op("draw", 1), op("mark", 1)], ranged=True)),
              V("С энергией", enemy(5, [D(4), op("draw", 1), op("resource", 1)], ranged=True)),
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


def run():
    data = json.load(open(P_CARDS, encoding="utf-8"))
    cards = data["cards"]
    patch(cards)
    json.dump(data, open(P_CARDS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Нейтральные карты обновлены:", len(data["neutral"]))


if __name__ == "__main__":
    run()
