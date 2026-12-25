"""Ветки Наёмника и Пиромантки. Ключи заменённых карт остаются в старых колодах."""
from copy import deepcopy


def op(kind, n=1, **fields):
    return dict(op=kind, n=n, **fields)


def mercenary(cards, add):
    def skill(key, name, cost, rank, art, tags, text, aim="self", *ops, power=False, **kw):
        if aim in ("enemy", "cell_any"):
            kw.setdefault("range", 1 if aim == "enemy" else 4)
        if power:
            kw.update(type="power", power={"discipline": text})
        effects = list(ops) + ([] if power else [dict(op="note", text=text)])
        vfx = "blood_strike" if "Кровь" in tags else "quake_strike" if aim == "enemy" else "focus"
        add(key, name, cost, rank, vfx, tags, aim, effects, art=art, **kw)

    skill("bridge", "Свободный строй", 1, 2, "card_m_czn_rally", "Приказ",
          "Следующая карта продолжит Серию любого типа.", "self", op("draw"))
    skill("reprise", "Повтор приёма", 1, 3, "training", "Стойка",
          "Следующая карта повторит позицию этой карты в Серии.", "self", op("draw"), op("energy"))
    skill("deploy", "Вторая шеренга", 1, 2, "room_muster", "Приказ",
          "Следующая карта начнёт с Серии 2.", "self", op("draw"))
    skill("veteran", "Опыт ветерана", 2, 5, "card_m_leader_cry", "Приказ",
          "Первая карта каждого хода считается третьей в Серии.", power=True)
    skill("reserve", "Отложенный удар", 1, 3, "guard_bridge", "Стойка",
          "Если в этом ходу была Серия 3, начни следующий с Серии 3.", "self", op("block", 7))
    skill("retrain", "Смена оружия", 1, 2, "ws_bench_leather", "Приказ",
          "Смени тип карты в руке до конца хода. Верни 1 энергию при смене.")
    skill("lance", "Сквозной выпад", 1, 2, "card_m_czn_shelter_mk2", "Натиск|Шаг",
          "Рывок по прямой через врагов. Каждому 3 урона за пройденную до него клетку.",
          "cell_any", range=5, crossing=True, type="attack")
    skill("exchange", "Поменяться местами", 1, 1, "card_m_meet", "Натиск|Шаг",
          "Поменяйся местами с врагом и получи 2 Разгона.", "enemy", range=2)
    skill("return", "Ложное отступление", 1, 2, "deserter", "Натиск|Шаг",
          "Вернись на место начала хода. За каждую клетку пути получи 3 защиты.")
    skill("dance", "Танцующий клинок", 2, 4, "card_m_czn_wolves_dome", "Натиск|Удар",
          "После перемещения на 1–2 клетки картой ударь соседей на 4.", power=True)
    skill("stride", "Вечный натиск", 2, 5, "steppe_act_0", "Натиск",
          "Атаки сохраняют Разгон. В конце хода он всё ещё сбрасывается.", power=True)
    skill("barricade", "Частокол", 1, 1, "room_yard", "Надлом",
          "Перекрой клетку до начала своего хода. Об неё можно ударить врага.", "cell_any")
    skill("magnet", "Сомкнуть тиски", 1, 3, "gm_crystal", "Толчок|Надлом",
          "Притяни к цели остальных врагов в радиусе 3 на 3 клетки.", "enemy", range=4)
    skill("breakguard", "Осколки щита", 2, 4, "card_m_czn_shelter_strike", "Стойка|Вуаль",
          "Когда враг разбивает щит, нанеси ему урон в размере разбитой защиты и добери карту.", power=True)
    skill("duel_law", "Закон дуэли", 2, 5, "rival_finale", "Провокация|Стойка",
          "Перед каждой Провокацией получи контратаку. Первая за ход возвращает 1 энергию.", power=True)
    skill("standard", "Передать знамя", 1, 2, "revolt_rising", "Знамя|Шаг",
          "Перенеси знамя сюда и активируй область. Без знамени поставь новое.", "cell_any", range=6)
    skill("fervour", "Кровавая клятва", 2, 5, "blood_moon", "Кровь",
          "Когда накладываешь Кровотечение на врага, наложи ещё 1.", power=True)
    cards["gm_fervour"]["main"]["power"]["mod"] = "bleed_keep"
    skill("vanguard", "Походный устав", 2, 4, "revolt_end", "Приказ|Знамя",
          "Выполняя Приказ, активируй все знамёна. Первый выполненный Приказ за ход даёт карту.", power=True)

    def revise(key, *args, **kw):
        name, cost, rarity, *rest = args
        skill("drill_" + key, name, cost, rarity, "card_m_" + key, *rest, **kw)

    skill("crimson_rite", "Багровый обряд", 1, 3, "card_m_blood_rush", "Кровь|Токен",
          "Жетоны тратятся, когда атака наносит урон.",
          "self", op("add_card", 2, card="gm_tok_hit", text="Создай 2 «Жетона удара»."), op("draw", 1))
    revise("flurry", "Переливание", 1, 1, "Кровь", "Перенеси всё Кровотечение цели на соседнего врага вдвойне.",
           "enemy", op("bleed", 2), range=2)
    revise("leech", "Кровопускание", 1, 4, "Кровь", "Активируй Кровотечение цели. Вылечись на половину нанесённого урона.", "enemy", range=3)
    revise("frenzy", "Оскал", 1, 3, "Кровь",
           "Потеряй 2 HP. Возьми 2 карты. Если у тебя меньше половины HP — получи 1 Заряд, 1 Мощь и наложи Кровотечение 2 врагам вплотную.")
    revise("limit", "На пределе", 1, 2, "Кровь|Стойка|Токен",
           "Жетон тратится при получении защиты.",
           "self", op("block", 4), op("add_card", 1, card="gm_tok_shield", text="Создай «Жетон щита»."),
           conds=[dict(when=dict(k="hurt"), do=[op("block", 4)])])
    revise("butcher", "Разделка", 1, 3, "Кровь", "Активируй Кровотечение всех врагов.")
    revise("last_word", "Последний довод", 2, 4, "Кровь|Удар", "Добавь весь недостающий запас HP к урону. Изгнание.", "enemy", op("damage", 3), rules=["exhaust"])
    revise("hit_back", "Ударь меня", 1, 1, "Стойка|Провокация", "Спровоцируй цель.", "enemy", op("block", 5))
    revise("duel", "Вызов на бой", 1, 2, "Стойка|Провокация", "Вплотную спровоцируй цель.", "enemy", op("pull", 3), op("counter"), range=4)
    revise("riposte", "Укол в ответ", 1, 2, "Провокация|Стойка", "Спровоцируй цель. Если щит уцелел, добери 2.", "enemy", op("counter"))
    revise("rampart", "Живая крепость", 2, 4, "Провокация|Стойка", "Спровоцируй всех соседей по очереди.", "self", op("counter", 3), op("block", 8))
    revise("acc_unstoppable", "Таранный клин", 1, 3, "Толчок|Натиск", "Потрать Разгон. Толкни на 1 плюс потраченный Разгон.", "enemy", range=2)
    revise("fr_ruin", "Снести опору", 1, 3, "Надлом", "Сними Надлом. Врагам в радиусе 1 по 4 урона за стак.", "enemy", range=4)
    revise("up_press", "Бросок великана", 2, 4, "Надлом|Толчок", "Швырни в другого врага в радиусе 4. Без цели толкни на 4.", "enemy", range=2)
    revise("inertia", "Сохранить темп", 1, 2, "Натиск",
           "Взять 1 карту. Получи 1 Заряд. С разбега 1: ещё 1 Заряд и 2 Разгона.")
    revise("acc_tread", "Обход фланга", 1, 2, "Натиск|Шаг", "Зайди за спину врагу. Возьми карту и получи 2 Разгона.", "enemy", range=2)
    for key, text in {
        "3": "Соседние враги получают 2 Надлома в начале твоего хода.",
        "acc_breath": "В начале хода рядом получи 2 Разгона.",
        "temper": "Начни ход рядом с 6 защиты и контратакой.",
        "unbreak": "Начни ход рядом с сохранённой половиной защиты и 2 шипами.",
    }.items():
        main = cards["gm_drill_" + key]["main"]
        main["banner"] = key
        next(o for o in main["do"] if o.get("text", "").startswith("Знамя"))["text"] = "Знамя. " + text


def pyromancer(spell):
    def cast(key, name, cost, rank, art, tags, text, aim="self", *ops, power=False, **kw):
        if aim in ("enemy", "area", "cell_any"):
            kw.setdefault("reach", 5)
        if power:
            kw.update(power={"discipline": text})
        effects = list(ops) + ([] if power else [dict(op="note", text=text)])
        spell(key, name, cost, rank, "@" + art, "flashover" if aim == "area" else "e_fireball",
              tags, effects, aim, alt=1 if cost < 4 else 2, **kw)

    cast("firepath", "Огненный след", 1, 1, "card_p_stride", "Пламя|Шаг",
         "Подожги пройденные клетки на 2 хода.", "cell_step", step=4)
    cast("firepool", "Озеро огня", 2, 1, "card_p_bolt", "Пламя",
         "Подожги область на 2 хода. Стоящим там врагам 3 Горения.", "area", op("burn", 3), radius=1)
    cast("wildfire", "Лесной пожар", 3, 5, "card_p_eternal", "Пламя",
         "В конце хода горящие враги поджигают свои клетки и копируют половину Горения соседям.", power=True)
    cast("inhale", "Вдох пламени", 1, 2, "hot_springs", "Пламя|Перегрев",
         "Поглоти пламя в радиусе 2 от себя. За клетку получи 1 жар.")
    cast("firewind", "Встречный ветер", 1, 2, "mage_gas", "Пламя",
         "Сдвинь всё пламя на 2 клетки в выбранном направлении. На новых клетках наложи 4 Горения.")
    cast("detonate", "Огненный фронт", 3, 4, "tunnel_collapse", "Пламя",
         "Взорви все горящие клетки. Каждый взрыв наносит 4 урона в радиусе 1.")
    cast("insulate", "Теплоотвод", 2, 3, "cooling_cistern", "Перегрев|Закалка",
         "Щит принимает урон от Перегрева до потери HP.", power=True)
    cast("waste", "Вечная топка", 3, 5, "slag_merchant", "Тлен|Топка",
         "За каждый изгнанный Тлен получай 1 жар и +1 к урону огненных атак до конца боя.", power=True)
    cast("salvage", "Извлечь из золы", 1, 2, "slave_cache", "Топка",
         "Верни в руку карту, сожжённую Топкой.")
    cast("rekindle", "Память углей", 2, 4, "amber_glow", "Топка|Топливо",
         "Повтори бонус Топлива каждой сожжённой карты в изгнании.")
    cast("hybrid", "Смешать искры", 1, 2, "wisp_hoard", "Дух|Слияние",
         "Соедини двух разных Духов в руке. Если пары нет, создай недостающего Духа.")
    cast("temper", "Закалить сталь", 1, 1, "quench_bath", "Закалка",
         "Получи 5 защиты. Потрать 5 защиты, чтобы удешевить карту в руке на 1 до конца боя.")
    cast("living_forge", "Живая кузница", 3, 5, "room_workshop", "Закалка|Сплав|Горн",
         "В начале хода каждый Горн создаёт копию Сплава из колоды. За 5 защиты повысь её ранг.", power=True)
    cast("migrate", "Блуждающий круг", 1, 2, "brass_oracle", "Ритуал",
         "Перенеси выбранный Ритуал сюда. Он получает +5 урона.", "area", radius=0)
    cast("release", "Снять печать", 1, 2, "card_p_ward", "Ритуал",
         "Заверши выбранный Ритуал сейчас. Доплата на 2 меньше.")
    cast("confluence", "Схождение звёзд", 3, 5, "sunken_chapel.altar", "Ритуал",
         "Пересекающиеся Ритуалы объединяют зоны и наносят суммарный урон за наибольшую доплату.", power=True)
    cast("reverse", "Обратная фуга", 3, 4, "sunken_chapel.belfry", "Ритм",
         "Повтори две последние карты Ритма в обратном порядке. Сама не запоминается.")
    cast("cadence", "Кульминация", 2, 3, "master_blueprints", "Зенит|Ритм",
         "Повтори последнюю карту Ритма. Четвёртой за ход повтори все три по порядку.")

    def revise(i, name, cost, rarity, tags, text, *args, **kw):
        cast("chime_" + str(i), name, cost, rarity, f"moon_fire_{i:02}", tags, text, *args, **kw)

    revise(6, "Золотая струна", 1, 2, "Ритм", "Удали выбранную запись Ритма. Возьми карту и 2 жара.")
    revise(11, "Ледяное ядро", 2, 2, "Горн|Пламя", "Подожги клетки вокруг всех Горнов на 2 хода.", "self", op("draw"))
    revise(16, "Перелёт феникса", 2, 3, "Дух|Шаг", "После шага соедини двух разных Духов или создай недостающего.", "cell_step", step=4)
    revise(19, "Брусок шлака", 1, 1, "Закалка|Вес", "Получи защиту в размере Веса. Минимум 3.")
    revise(20, "На наковальне", 2, 2, "Закалка|Сплав", "За 4 защиты повысь ранг Сплава в руке. Если нельзя, получи 8 защиты.")
    revise(21, "Храповик", 3, 4, "Закалка", "В начале хода за 5 защиты удешеви самую дорогую карту на 1 до конца боя.", power=True)
    revise(25, "Чёрное солнцестояние", 4, 5, "Тлен|Горн", "При изгнании Тлена зажги Горн под ближайшим врагом и наложи 3 Горения.", power=True)
    cast("mouth", "Жерло", 2, 3, "molten_river", "Ритуал", "", "area", ritual=("circle", 4, 19), charge=7,
         ritual_extra=" сквозь блок")
    cast("gate", "Врата горна", 3, 3, "forge_act_2", "Ритуал", "", "area", ritual=("band", 3, 16), waiting=True,
         ritual_extra=" и 3 Горения")


HYBRIDS = {
    ("ash", "draft"): ("Пар", "hot_springs", "При сохранении +2 жара и 4 защиты.", [op("block", 9), op("heat", 3)], [op("heat", 2), op("block", 4)]),
    ("ash", "ember"): ("Феникс", "wisp_lead", "При сохранении лечит 2 HP.", [op("heal", 5), op("all_foes", do=[op("burn", 4)])], [op("heal", 2)]),
    ("draft", "ember"): ("Буря", "card_p_bolt", "При сохранении +2 к следующей огненной атаке.", [op("all_foes", do=[op("burn", 7)])], [op("next_fire_damage", 2)]),
}


def hybrids():
    from .content import card
    result = {}
    for pair, (name, art, hint, effects, retained) in HYBRIDS.items():
        d = card("Дух · " + name, 0, "Дух", "self", deepcopy(effects) + [dict(op="note", text=hint)],
                 category="token", rarity=0, rules=["retain", "exhaust"], vfx="flashover")
        d.update(token=True, exhaust=True, ill=[art, .5, .5, 1.], reactions={"retained": retained})
        result["t_spirit_" + "_".join(pair)] = d
    return result
