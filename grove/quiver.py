"""Стрелы Охотницы живут только в бою. Старые ключи сохранены для колод забегов."""
from .content import card


def op(key, n=1, **kw):
    return dict(op=key, n=n, **kw)


def note(text):
    return dict(op="note", text=text)


TOKENS = {}


def arrow(key, name, cost, art, damage, *ops, tags="", area=0, line=False, **kw):
    effects = ([op("damage", damage, **kw)] if damage else []) + list(ops)
    d = card(name, cost, "Стрела|Выстрел" + tags, "area" if area else "enemy", effects,
             rarity=0, category="token", range=6, los=key != "phantom", ranged=True,
             line=line, pierce=line, radius=area, status_arrow=not damage,
             vfx="rain_of_arrows" if area else "aimed_shot")
    d.update(type="attack", token=True, exhaust=True, grove_hero="hunter", ill=[art, .5, .5, 1.])
    TOKENS["arrow_" + key if key else "arrow"] = d


arrow("", "Стрела", 0, "card_arrow", 3)
arrow("venom", "Ядовитая стрела", 0, "card_h_poison", 0, op("poison", 3), tags="|Яд")
arrow("blood", "Кровавая стрела", 0, "card_arrow_blood", 2, op("bleed", 2), tags="|Кровь")
arrow("signal", "Сигнальная стрела", 0, "card_h_rng_final_shot", 0, op("mark", 3), tags="|Метка")
arrow("push", "Отталкивающая стрела", 0, "card_h_sniper_grow", 1, op("push", 2))
arrow("bounce", "Прыгучая стрела", 0, "moon_hunt_22", 2, note("Отскок на 2 урона."))
arrow("phantom", "Призрачная стрела", 0, "card_e_moon_arrow", 3, note("Игнорирует преграды."))
arrow("armor", "Стальная стрела", 1, "card_h_jagged", 9, ignore_shield=True)
arrow("blast", "Взрывная стрела", 1, "card_p_bolt", 7, area=1)
arrow("line", "Сквозная стрела", 1, "card_h_deadeye", 7, line=True)
arrow("hook", "Гарпун", 1, "card_e_hunting_vine", 6, op("pull", 4))
arrow("stun", "Оглушающая стрела", 1, "card_h_ev_riposte", 4, op("stun"))
arrow("infect", "Заразная стрела", 1, "moon_hunt_04", 0, op("poison", 5),
      note("Скопируй половину Яда соседям."), tags="|Яд")
arrow("tear", "Рваная стрела", 1, "moon_hunt_26", 0, note("Активируй Кровотечение, затем добавь 4."), tags="|Кровь")
arrow("heavy", "Баллистическая стрела", 2, "card_h_ballista_fire", 16, line=True, ignore_shield=True)
arrow("plague", "Чумной заряд", 2, "moon_hunt_06", 0, op("poison", 6), tags="|Яд", area=1)
arrow("execute", "Стрела палача", 2, "card_h_aimed", 8, per={"what": "mark", "k": 4})
arrow("storm", "Грозовая стрела", 2, "card_h_chain_mark", 10, note("До 3 отскоков по 10 урона."))
arrow("void", "Стрела пустоты", 2, "card_h_czn_plasma_rain", 8, note("Стяни врагов к центру."), area=2)

TIERS = [tuple(k for k, v in TOKENS.items() if v["cost"] == i) for i in range(3)]


def arrow_ids(kind):
    return {"choose": TIERS[0], "light": TIERS[0], "medium": TIERS[1],
            "master": TIERS[0] + TIERS[1], "heavy": TIERS[2]}.get(kind, (kind,))


def register(add):
    def venom(key, name, cost, rank, art, text, aim="enemy", *ops, tags="", **kw):
        if aim in ("enemy", "cell_any", "area"):
            kw.setdefault("range", 6)
        if aim == "enemy":
            kw["los"] = True
        if kw.get("ranged"):
            kw["type"] = "attack"
            tags += "|Выстрел"
        if aim == "power":
            aim, kw["type"], kw["power"] = "self", "power", {"discipline": text}
            text = ""
        return add(key, name, cost, rank, art, "rain_of_arrows" if aim == "area" else "hunter_mark",
                   "Яд" + tags, aim, [*ops, *([note(text)] if text else [])], **kw)

    venom("venom_shot", "Ядовитый наконечник", 1, 1, "card_h_poison", "Создай 2 Ядовитые стрелы.",
          "self", tags="|Колчан", quiver=("arrow_venom", 2))
    venom("field_1", "Укус гадюки", 1, 1, "moon_hunt_01", "2 Яда. Если цель уже отравлена, вместо этого 5.")
    venom("field_2", "Сгущённый яд", 1, 2, "moon_hunt_02", "Перенеси весь Яд на другого врага и добавь 3.")
    venom("field_3", "Споровый мешок", 1, 2, "moon_hunt_03", "", "cell_any",
          op("trap", 0, spores=True, text="При входе 6 Яда в радиусе 1. Не останавливает."), tags="|Ловушка|Засада")
    venom("field_4", "Зелёная игла", 1, 1, "moon_hunt_04", "", "enemy", op("damage", 2),
          ranged=True, conds=[dict(when=dict(k="switch_target"), do=[op("poison", 5)])])
    venom("field_5", "Пасть василиска", 2, 4, "moon_hunt_05", "Активируй Яд всех врагов. При 10+ оглуши.",
          "self", rules=("exhaust",))
    venom("field_6", "Токсичная низина", 1, 3, "moon_hunt_06",
          "Выбери второго врага. До конца хода оба получают весь накладываемый на любого из них Яд.")
    venom("venom_volley", "Отравленный залп", 2, 2, "card_h_barrage",
          "Выпусти 5 Ядовитых стрел по случайным врагам в области.", "area", radius=1, ranged=True)
    venom("plague_shot", "Чумная стрела", 2, 4, "card_h_dmg_expose",
          "Каждый враг копирует весь свой Яд следующему.", ranged=True, line=True, pierce=True)
    venom("plague_cloud", "Чумное облако", 2, 3, "card_h_czn_plasma_rain",
          "3 хода. Враги получают 3 Яда при входе и в начале своего хода.", "area", radius=1)
    venom("epidemic", "Эпидемия", 2, 3, "card_h_rng_blooming", "Скопируй весь Яд цели соседям.")
    venom("trail", "Ядовитый след", 1, 1, "camp_swamp", "До следующего хода оставь за собой след. Вошедшим врагам 3 Яда.",
          "cell_step", step=3, tags="|Шаг")
    venom("mixture", "Едкая смесь", 1, 1, "ws_bench_alchemy", "", "enemy", op("poison", 5), rules=("exhaust",))
    venom("snakes", "Змеиный колчан", 1, 2, "card_e_snake_guard",
          "Замешай 4 Ядовитые стрелы в добор, затем возьми карту.", "self", quiver=("arrow_venom", 4, "deck"), tags="|Колчан")
    venom("sample", "Снять пробу", 1, 2, "spore_mushroom", "Активируй Яд и возьми карту.")
    venom("bait", "Заражённая мишень", 1, 2, "card_e_mushroom_web",
          "Поставь мишень. При отскоке от неё цель получает 6 Яда.", "cell_any", dummy=True)
    venom("double", "Катализатор", 1, 3, "steel_crystal", "Удвой Яд.", rules=("exhaust",))
    venom("pull", "Обратная тяга", 1, 3, "card_e_hunting_vine",
          "Притяни всех отравленных врагов на 2 к выбранной клетке.", "area", radius=0)
    venom("samples", "Сбор образцов", 1, 3, "shop_swamp", "Возьми по карте за каждого отравленного врага.", "self")
    venom("boil", "Вскипание", 2, 4, "card_slime_rot", "Сразу превращай каждые 5 Яда в 10 урона мимо защиты.", "power")
    venom("tips", "Заражённые наконечники", 2, 4, "card_e_thorn_graft", "Создаваемые Стрелы накладывают ещё 2 Яда.", "power", tags="|Колчан")
    venom("dose", "Смертельная доза", 1, 5, "card_e_thorn_seed", "Активируй Яд без потери стаков.", "enemy", op("poison", 5))
    venom("plague", "Чёрная чума", 3, 5, "plague_village", "Копируй половину нового Яда соседям. Копии дальше не распространяются.", "power")
    venom("neuro", "Нейротоксин", 2, 5, "card_e_sleep_mist", "Каждая пройденная врагом клетка активирует его Яд без потери стаков.", "power")
    venom("breath", "Последний вздох", 2, 5, "grotto_entrance", "Перенеси Яд погибшего на ближайшего врага и активируй.", "power")

    def supply(key, name, cost, rank, text, spec=None, *, power=False, ops=(), **kw):
        art = f"moon_hunt_{key:02}" if isinstance(key, int) else "card_h_" + key
        art = {7: "card_h_fill", 8: "card_h_master_quiver", 10: "card_e_moon_arrow",
               12: "card_h_upgrade_quiver", 20: "card_h_up_quiver"}.get(key, art)
        if power:
            kw.update(type="power", power={"discipline": text})
        if spec:
            kw["quiver"] = spec
        tags = "Колчан|Вдохновение" if kw.get("conds") else "Колчан"
        add("field_" + str(key), name, cost, rank, art, "hunter_mark", tags,
            "cell_step" if "step" in kw else "self", [*ops, *([] if power else [note(text)])], **kw)

    supply(7, "Полный колчан", 1, 1, "Создай 3 Стрелы.", ("arrow", 3))
    supply(8, "Колчан мастера", 2, 3, "Выбери Стрелу за 0 или 1. Создавай её в начале хода.", ("master", 1), power=True)
    supply(10, "Бездонный колчан", 2, 5, "Каждая третья Стрела возвращает в руку 2 случайные изгнанные Стрелы.", power=True)
    supply(11, "Дно колчана", 1, 2, "Создай Стрелу. Если в руке не больше 2 карт, включая эту, "
           "вместо этого выбери Стрелу за 1 и получи 1 энергию.", ("arrow", 1))
    supply(12, "Подготовка к охоте", 1, 3, "Замешай 3 одинаковые Стрелы за 1 на выбор в добор.", ("medium", 3, "deck"))
    supply(14, "Тайник", 1, 2, "Положи 3 разные бесплатные Стрелы на верх добора.", ("light", 3, "top"), step=2)
    supply(20, "Запас на охоту", 1, 2, "Замешай 6 Стрел в добор.", ("arrow", 6, "deck"))
    supply(24, "Эхо колчана", 2, 4, "После каждой карты выстрела нанеси ближайшему врагу 2 урона.", power=True)
    supply("rng_demon_dance", "Перезарядка тьмы", 1, 3, "Создай Кровавую стрелу.", ("arrow_blood", 1), ops=[op("draw", 2), op("energy")])
    supply("rng_flashbang", "Набор стрелка", 1, 2, "Выбери 2 разные бесплатные Стрелы.", ("choose", 2))
    supply("rng_hunting_time", "Колчан охоты", 2, 4, "Каждый ход создай случайную Стрелу за 2 со скидкой 1.", ("heavy", 1), power=True)
    supply("rng_liberated", "Секретный запас", 1, 3, "Замешай 2 случайные Стрелы за 2 со скидкой 1 в добор.",
           ("heavy", 2, "deck"), conds=[dict(when=dict(k="inspiration"), do=[op("draw")])])
    supply("rng_matrix", "Арсенал охотницы", 2, 5, "Создавая Стрелы в доборе, получай их копии в руку.", power=True)
    supply("shoot_roll", "Вскрыть колчан", 1, 2, "Добери до 3 Стрел из добора.", step=3)


SEALS = [("gh_s_" + flag, rank, name, host, [(None, "flag", flag)], text)
         for flag, rank, name, host, text in (
    ("fang", 2, "Змеиный зуб", "apply_poison", "При смене цели наложи ещё 2 Яда."),
    ("concentrate", 3, "Концентрат", "apply_poison", "Удвой первое наложение Яда этой картой за ход."),
    ("spore", 2, "Споры", "apply_poison", "При наложении Яда соседям достаётся 1 Яда."),
    ("extract", 3, "Экстракт", "apply_poison", "Раз за ход наложи 5+ Яда этой картой и возьми карту."),
    ("catalysis", 4, "Катализ", "venom", "Активируй Яд цели после розыгрыша. Изгнание."),
    ("string", 3, "Заражённая тетива", "quiver", "Созданные Стрелы накладывают ещё 1 Яда."),
    ("soil", 2, "Токсичная почва", "trap", "После срабатывания оставь след на клетке. Вошедшим врагам 3 Яда."),
    ("preserve", 3, "Сохранение образца", "consume", "Сохрани четверть расходуемого Яда."),
    ("inherit", 4, "Наследование", "quiver", "На эту карту можно ставить печати её Стрел. Передай Стрелам совместимые печати."),
)]


def accepts(kind, cid, main, ops):
    if kind == "quiver":
        return bool(main.get("quiver"))
    if kind == "generator":
        return bool(main.get("quiver")) and not main.get("power")
    if kind == "consume":
        return cid in ("gh_corrode", "gh_antidote", "gh_field_2", "gh_field_27")
    applies = "poison" in ops or cid in ("gh_field_1", "gh_field_4", "gh_double", "gh_venom_volley", "gh_epidemic", "gh_plague_shot")
    if kind == "venom":
        return main["target"] == "enemy" and (applies or cid in ("gh_sample", "gh_toxic_toll"))
    return applies
