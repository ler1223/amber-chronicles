"""Собирает интерактивный отчёт о волне механик героев Рощи (20.12.2026).

Запуск:
    python tools/grove_hero_wave_report.py
Результат:
    previews/grove_hero_wave_2026_12_20/index.html
"""
import json
import os
from collections import Counter
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys
sys.path.insert(0, ROOT)

from deck import model as M  # noqa: E402
from grove import hunter_cards as HC, merc_cards as MC, pyro_cards as PC  # noqa: E402

OUT_DIR = os.path.join(ROOT, "previews", "grove_hero_wave_2026_12_20")
OUT_FILE = os.path.join(OUT_DIR, "index.html")

FULL_RESULT = ("3022 passed, 14 skipped; единственное падение — прежнее несвязанное "
               "test_grove_ui_clarity.py::test_draft_leave_requires_confirmation_with_basic_deck")

HERO_TITLES = {"pyro": "Пиромантка", "merc": "Наёмник", "hunter": "Охотница", "elf": "Эльф"}
ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V"}
RARITY = {1: "Обычная", 2: "Необычная", 3: "Редкая", 4: "Эпическая", 5: "Легендарная"}
TYPE = {"attack": "Атака", "skill": "Способность", "power": "Сила"}

RESTORED = {
    "gp_tl_make", "gp_tl_blight", "gp_tl_taste", "gp_tl_rite", "gp_tl_nothing",
    "gp_tl_cleanse", "gp_tl_vein", "gp_tl_promise", "gp_tl_feast", "gp_tl_pyre",
}
NEW_CARDS = {
    # Пиромантка — новые карты Тлена
    "gp_tl_smelt", "gp_tl_armor", "gp_tl_blast", "gp_tl_brand", "gp_tl_emberstorm",
    # Наёмник — Серебряная вуаль и связки
    "gm_veil_guard", "gm_veil_jab", "gm_blood_first", "gm_push_wave",
    "gm_veil_step", "gm_silver_edge", "gm_veil_hold", "gm_veil_cleanse",
    "gm_blood_guard", "gm_blood_price", "gm_fracture_ward", "gm_duelist",
    "gm_silver_surge", "gm_veil_bulwark", "gm_veil_blessing", "gm_crimson_rite",
    "gm_quake_ward", "gm_push_guard", "gm_veil_ram", "gm_veil_hammer",
    "gm_red_tide", "gm_avalanche", "gm_iron_oath", "gm_silver_verdict",
    # Охотница — Яд и связки
    "gh_venom_chain", "gh_infect_mark", "gh_corrode", "gh_plague_cloud",
    "gh_epidemic", "gh_virulence", "gh_toxic_toll", "gh_antidote", "gh_septic_shot",
}
AFFECTED = {
    "gh_venom_shot", "gh_toxin", "gh_venom_volley", "gh_plague_shot",
    "gm_slam", "gm_shield_crush", "gm_brace", "gm_wall", "gm_fort",
}

# (cid, короткая роль в колонке механики)
MECHANICS = [
    {
        "id": "poison",
        "hero": "hunter",
        "title": "Яд: вскипание и активация",
        "tag": "Яд",
        "source": "CZN · Tressa (Agony: DoT + активация) → собственное правило Яда",
        "rule": ("Яд на 5+ стаках «вскипает» в начале хода носителя: урон ×2 мимо защиты, затем "
                 "остаётся половина стаков (вниз). До 4 стаков — обычный тик и −1 стак. "
                 "Каждое попадание выстрела героя по уже отравленной цели добавляет +1 Яд. "
                 "Карты Охотницы умеют вешать Яд, расти от него, разносить его и тратить стаки."),
        "tokens": [],
        "groups": [
            {"name": "Вешают Яд", "cards": [
                ("gh_venom_shot", "2 урона, Яд 2; по отравленному +2 урона"),
                ("gh_toxin", "Яд 3 и карта"),
                ("gh_venom_volley", "Яд 2 и 2 урона по области"),
                ("gh_plague_shot", "Яд 3; по отравленному +5 урона и ещё Яд 2"),
                ("gh_venom_chain", "Цепочка: Резонанс [Яд] 2 — 2 урона и Яд 2"),
                ("gh_plague_cloud", "Область: Яд 2 и Слабость 1"),
                ("gh_septic_shot", "2 урона, Кровь 1 и Яд 1; бонусы по обоим статусам"),
            ]},
            {"name": "Растят и зависят от Яда", "cards": [
                ("gh_venom_shot", "выстрел по отравленному растит Яд"),
                ("gh_plague_shot", "добивает отравленную цель"),
                ("gh_toxic_toll", "2 урона +1 за каждый стак Яда цели"),
                ("gh_virulence", "Сила: выстрелы по отравленным дают ещё +1 Яд (всего +2)"),
                ("gh_epidemic", "разносит половину стаков на соседей и добавляет Яд 1"),
                ("gh_venom_chain", "автоигра после двух карт [Яд]"),
                ("gh_septic_shot", "по отравленному +2 урона, по кровоточащему +2 урона"),
                ("gh_infect_mark", "тратит Метки и превращает их в Яд 2 за каждую"),
            ]},
            {"name": "Активируют и тратят", "cards": [
                ("gh_corrode", "Разъедание: потратить весь Яд → 2 урона за стак мимо защиты"),
                ("gh_antidote", "4 защиты +2 за каждый стак Яда цели, потратить Яд"),
                ("gh_toxic_toll", "урон растёт от стаков, не расходуя их"),
                ("gh_plague_shot", "сжигает отравленную цель бонусом и докладывает Яд"),
                ("gh_epidemic", "копирует половину Яда на соседей, минимум 1"),
            ]},
            {"name": "Связки островков", "cards": [
                ("gh_infect_mark", "Метка → Яд: 2 Яда за каждую снятую Метку"),
                ("gh_venom_chain", "Цепочка/Резонанс: Яд как условие автоигры"),
                ("gh_septic_shot", "Кровь ↔ Яд: оба статуса на одной стреле"),
                ("gh_antidote", "Засада/Защита: Яд превращается в защиту"),
                ("gh_plague_cloud", "Область/Клич: Яд + Слабость по зоне"),
                ("gh_corrode", "финишер, который не боится чужой защиты"),
            ]},
        ],
    },
    {
        "id": "tlen",
        "hero": "pyro",
        "title": "Тлен: возврат и развитие",
        "tag": "Тлен",
        "source": "CZN · Kayron (Futility) → возвращён в пул Рощи из старого «Спуска» и расшит связками",
        "rule": ("Тлен — неактивируемый токен с Сохранением: он не играется сам и забивает руку, "
                 "пока его не сбросят или не изгонят. Карты сбрасывают/изгоняют Тлен ради жара, "
                 "карт, защиты и урона; «Обещание тлена» превращает весь создаваемый Тлен в "
                 "атакующие «Угольки» (1 жара, 6 урона и Горение 1, Изгнание). Часть карт "
                 "масштабируется от числа Тлена в руке, а Пепельный горн и Тленный вкус "
                 "превращают его в жар для Топки/Перегрева."),
        "tokens": ["t_tlen", "t_tlen_ember"],
        "groups": [
            {"name": "Создают Тлен", "cards": [
                ("gp_tl_make", "2 Тлена и карта"),
                ("gp_tl_blight", "5 урона и 1 Тлен"),
                ("gp_tl_rite", "3 Тлена и 4 защиты"),
                ("gp_tl_vein", "Сила: в начале хода +1 Тлен и +2 урона огненной карте"),
            ]},
            {"name": "Сбрасывают и изгоняют", "cards": [
                ("gp_tl_taste", "сброс 1 Тлена: +2 жара и карта"),
                ("gp_tl_nothing", "изгнать 1 Тлен: 2 карты и 3 урона ближайшему"),
                ("gp_tl_cleanse", "изгнать весь Тлен: +1 жар и карта за каждый"),
                ("gp_tl_feast", "изгнать весь Тлен: 5 урона всем за каждый; при 3+ ещё Горение 2"),
                ("gp_tl_pyre", "изгнать весь Тлен: 6 урона всем за каждый; при 3+ Горение 2"),
                ("gp_tl_smelt", "изгнать 1 Тлен: +3 жара и 2 защиты"),
                ("gp_tl_blast", "сбросить до 2 Тлена: 4 урона ближайшему за каждый"),
                ("gp_tl_armor", "3 защиты +3 за каждый Тлен в руке; сбросить 1 Тлен"),
            ]},
            {"name": "Зависят от Тлена в руке", "cards": [
                ("gp_tl_armor", "защита от числа Тлена в руке"),
                ("gp_tl_brand", "5 урона; при Тлене в руке +4 урона и Горение 2"),
                ("gp_tl_emberstorm", "область 3 урона +2 за каждый Тлен в руке"),
                ("gp_tl_vein", "каждый ход создаёт Тлен и усиливает огонь"),
            ]},
            {"name": "Связки с другими островками", "cards": [
                ("gp_tl_promise", "Сила: создаваемый Тлен → Уголёк (атака за жар)"),
                ("gp_tl_smelt", "Тлен → жар (Топка/Перегрев) + защита"),
                ("gp_tl_taste", "Тлен → жар и добор"),
                ("gp_tl_feast", "Тлен → область + Горение (Дух/Сплав/Зенит)"),
                ("gp_tl_pyre", "Тлен → тяжёлый АоЕ-финишер с Горением"),
                ("gp_tl_blast", "Тлен → урон без цели (сброс, не изгнание)"),
                ("gp_tl_armor", "Тлен → Закалка/Защита от числа в руке"),
            ]},
        ],
    },
    {
        "id": "silver",
        "hero": "merc",
        "title": "Серебряная вуаль",
        "tag": "Вуаль",
        "source": "CZN · Khalipe (Silver Veil — разряд от защиты) + Nine (Honed Edge — щит усиливает атаки)",
        "rule": ("Получение защиты от карты даёт 1 стак Вуали (до 3). Каждый стак повышает урон "
                 "атак от защиты (удар телом, щит в урон, новые карты Вуали) на 20%. "
                 "Карты-разряды тратят стаки, чтобы усилить урон по соседним врагам или "
                 "получить защиту и карты. Вуаль — общий двигатель для Стойки, Натиска и Крови."),
        "tokens": [],
        "groups": [
            {"name": "Копят Вуаль (защита от карт)", "cards": [
                ("gm_veil_guard", "5 защиты — базовый генератор стака"),
                ("gm_veil_hold", "4 защиты; при Вуали 2+ ещё 4"),
                ("gm_veil_step", "Шаг 2, 3 защиты и 1 Разгон"),
                ("gm_veil_cleanse", "4 защиты, снятие слабости/уязвимости; при Вуали 2+ карта"),
                ("gm_blood_guard", "Кровотечение 2 врагу и 4 защиты"),
                ("gm_blood_price", "−2 HP: 1 Разгон и 6 защиты"),
                ("gm_quake_ward", "5 защиты и Надлом 1 соседям"),
                ("gm_push_guard", "Толчок 2, 5 защиты; при Вуали 2+ Разгон 1"),
                ("gm_veil_ram", "Подход 3, 4 урона, толчок 2; при Вуали 2+ 4 защиты"),
                ("gm_iron_oath", "12 защиты; при Вуали 3+ ещё 6 защиты и контратака"),
                ("gm_veil_bulwark", "6 защиты и контратака; при Вуали 3+ удвоение"),
            ]},
            {"name": "Зависят и усиливаются", "cards": [
                ("gm_veil_jab", "2 урона +2 за каждый стак Вуали"),
                ("gm_silver_edge", "2 урона +3 за каждый стак Вуали"),
                ("gm_push_wave", "2 урона и толчок 1; при Вуали 1+ 3 защиты"),
                ("gm_veil_bulwark", "порог Вуали 3+"),
                ("gm_iron_oath", "порог Вуали 3+"),
                ("gm_silver_verdict", "легендарный разряд: 6 урона +6 за стак всем соседям"),
                ("gm_slam", "существующий удар телом получает +20% за стак Вуали"),
                ("gm_shield_crush", "существующий щит в урон получает +20% за стак Вуали"),
            ]},
            {"name": "Активируют и тратят Вуаль", "cards": [
                ("gm_silver_surge", "потратить всю Вуаль: 4 урона +4 за стак соседним врагам"),
                ("gm_veil_blessing", "потратить всю Вуаль: 3 защиты за стак и карта"),
                ("gm_silver_verdict", "потратить всю Вуаль: 6 урона +6 за стак по области вокруг"),
            ]},
            {"name": "Связки школ и старых островков", "cards": [
                ("gm_veil_step", "Натиск/Шаг → Стойка/Вуаль: шаг, защита, Разгон"),
                ("gm_blood_first", "Кровь: первая кровь по нетронутой цели"),
                ("gm_blood_guard", "Кровь ↔ Стойка: кровотечение и защита"),
                ("gm_blood_price", "Кровь ↔ Натиск: цена здоровьем за Разгон и щит"),
                ("gm_crimson_rite", "Кровь/Натиск/Стойка: кровотечение 3, щит и Разгон"),
                ("gm_fracture_ward", "Надлом → Стойка: по надломленному защита и контратака"),
                ("gm_quake_ward", "Надлом + Область: щит и надлом соседям"),
                ("gm_push_guard", "Натиск/Толчок → Вуаль"),
                ("gm_veil_ram", "Натиск/Толчок/Подход → Вуаль"),
                ("gm_duelist", "Стойка/Кровь: поединок один на один"),
                ("gm_red_tide", "Кровь + Надлом + Область: урон от кровотечения цели"),
                ("gm_avalanche", "Надлом + Толчок + Область"),
            ]},
        ],
    },
]

BEFORE = {
    "pyro": {"class": 111, "total": 137, "types": {"attack": 66, "skill": 44, "power": 1},
             "rarity": {1: 24, 2: 34, 3: 28, 4: 18, 5: 7}},
    "merc": {"class": 63, "total": 86, "types": {"attack": 27, "skill": 23, "power": 13},
             "rarity": {1: 13, 2: 23, 3: 17, 4: 9, 5: 1}},
    "hunter": {"class": 82, "total": 105, "types": {"attack": 44, "skill": 34, "power": 4},
               "rarity": {1: 18, 2: 31, 3: 21, 4: 10, 5: 2}},
    "elf": {"class": 111, "total": 137, "note": "эталон; вне voyage 112"},
}


def load_tokens(cids):
    defs = M.load()["cards"]["cards"]
    out = []
    for cid in cids:
        d = defs.get(cid)
        if not d:
            continue
        c = M.Card(cid, defs)
        art = d.get("ill", [""])[0]
        rel = f"../../assets/illustrations/hd/{art}.png"
        out.append({
            "cid": cid, "name": d.get("name", cid), "cost": d.get("cost", 0),
            "type": TYPE.get(d.get("type", "skill"), d.get("type", "")),
            "tags": M.card_tags(d), "text": c.text("main"), "rules": sorted(M.card_rules(d)),
            "img": rel if os.path.exists(os.path.join(ROOT, "assets", "illustrations", "hd", art + ".png")) else None,
        })
    return out


def role_map():
    roles, mechs = {}, {}
    for mech in MECHANICS:
        for group in mech["groups"]:
            for cid, note in group["cards"]:
                roles.setdefault(cid, []).append((mech["title"], group["name"], note))
                mechs.setdefault(cid, [])
                if mech["id"] not in mechs[cid]:
                    mechs[cid].append(mech["id"])
    return roles, mechs


ROLES, CARD_MECHS = role_map()


def op_kinds(main):
    out = set()

    def walk(ops):
        for o in ops:
            out.add(o.get("op"))
            if o.get("per"):
                out.add("per:" + str(o["per"].get("what")))
            if o.get("card"):
                out.add("card:" + str(o["card"]))
            walk(o.get("do", ()))

    walk(main.get("do", ()))
    for cond in main.get("if", ()):
        if isinstance(cond, dict):
            walk(cond.get("do", ()))
            out.add("cond:" + str((cond.get("when") or {}).get("k")))
    return out


def auto_mechanics(cid, d, hero, mechanics):
    kinds = op_kinds(d.get("main", {}))
    text = json.dumps(d.get("main", {}), ensure_ascii=False)
    if hero == "merc" and ({"block", "block_double", "per:shield", "body_slam"} & kinds):
        if "silver" not in mechanics:
            mechanics.append("silver")
    if hero == "merc" and "cond:silver" in kinds and "silver" not in mechanics:
        mechanics.append("silver")
    if hero == "hunter" and ({"poison", "poison_burst", "poison_spread", "clear_poison",
                             "per:poison", "cond:poisoned"} & kinds):
        if "poison" not in mechanics:
            mechanics.append("poison")
    if hero == "pyro" and any(k in text for k in ("tlen", "t_tlen")):
        if "tlen" not in mechanics:
            mechanics.append("tlen")
    return mechanics


def card_entry(cid, d, hero, module):
    c = M.Card(cid, {cid: d})
    art = d.get("ill", [""])[0]
    rel = f"../../assets/illustrations/hd/{art}.png"
    exists = os.path.exists(os.path.join(ROOT, "assets", "illustrations", "hd", art + ".png"))
    alt = None
    if d.get("alt") and (d["alt"].get("do") or d["alt"].get("target") not in (None, "none")):
        try:
            alt = c.text("alt")
        except Exception:
            alt = None
        if alt in ("", "—", "-"):
            alt = None
    status = ("new" if cid in NEW_CARDS else "restored" if cid in RESTORED
              else "affected" if cid in AFFECTED else "existing")
    tags = list(M.card_tags(d))
    mechanics = list(CARD_MECHS.get(cid, []))
    # для старых карт добавим механику по тегам, если она есть в наборе
    for mech in MECHANICS:
        if mech["tag"] in tags and mech["id"] not in mechanics:
            mechanics.append(mech["id"])
    mechanics = auto_mechanics(cid, d, hero, mechanics)
    return {
        "cid": cid, "hero": hero, "name": d.get("name", cid), "cost": d.get("cost", 0),
        "rarity": int(d.get("rarity", 1)), "rarity_name": RARITY.get(int(d.get("rarity", 1)), ""),
        "type": d.get("type", "skill"), "type_name": TYPE.get(d.get("type", "skill"), ""),
        "tags": tags, "text": c.text("main"), "alt": alt,
        "rules": sorted(M.card_rules(d)), "vfx": d.get("main", {}).get("vfx", ""),
        "ill": art, "img": rel if exists else None, "status": status,
        "mechanics": mechanics, "roles": ROLES.get(cid, []),
        "unique": bool(d.get("deck_unique")), "power": bool(d.get("main", {}).get("power")),
        "affected_note": None,
    }


def build_report():
    cards = []
    for hero, module in (("pyro", PC), ("merc", MC), ("hunter", HC)):
        for cid, d in module.CARDS.items():
            cards.append(card_entry(cid, d, hero, module))
    by_id = {c["cid"]: c for c in cards}
    for cid, c in by_id.items():
        if cid in ("gh_venom_shot", "gh_toxin", "gh_venom_volley", "gh_plague_shot"):
            c["affected_note"] = "Правило Яда изменено: вскипание на 5+ и рост от выстрелов."
        elif cid in ("gm_slam", "gm_shield_crush"):
            c["affected_note"] = "Получает +20% урона за каждый стак Вуали."
        elif cid in ("gm_brace", "gm_wall", "gm_fort"):
            c["affected_note"] = "Защита от карты теперь копит Вуаль (до 3 стаков)."
    mechanics = []
    for mech in MECHANICS:
        m = dict(mech)
        m["tokens_data"] = load_tokens(mech.get("tokens", []))
        m["groups_data"] = [
            {"name": g["name"], "cards": [
                {"cid": cid, "note": note, "name": by_id[cid]["name"] if cid in by_id else cid,
                 "img": by_id[cid]["img"] if cid in by_id else None,
                 "status": by_id[cid]["status"] if cid in by_id else "existing"}
                for cid, note in g["cards"] if cid in by_id or cid.startswith("t_")
            ]}
            for g in mech["groups"]
        ]
        mechanics.append(m)
    stats = {}
    for hero, module in (("pyro", PC), ("merc", MC), ("hunter", HC)):
        c = module.CARDS
        types = Counter(d["type"] for d in c.values())
        rarity = Counter(d["rarity"] for d in c.values())
        extra = 3 if hero == "pyro" else 0
        stats[hero] = {
            "class": len(c),
            "total": len(c) + 23 + extra,
            "basic_extra": extra,
            "types": {k: int(types.get(k, 0)) for k in ("attack", "skill", "power")},
            "rarity": {str(r): int(rarity.get(r, 0)) for r in range(1, 6)},
        }
    status_counts = dict(Counter(c["status"] for c in cards))
    report = {
        "title": "Спуск · Лунная роща — волна механик",
        "date": "20.12.2026",
        "branch": "feature/hero-mechanics",
        "lead": ("Три островка механик — Яд Охотницы, возвращённый Тлен Пиромантки и Серебряная вуаль "
                 "Наёмника — собраны в полноценные билды: генераторы, усилители, активаторы и связки "
                 "с прежними школами. 48 новых/возвращённых карт."),
        "cards": cards,
        "mechanics": mechanics,
        "stats": stats,
        "before": BEFORE,
        "status_counts": status_counts,
        "hero_titles": HERO_TITLES,
        "rarity": RARITY,
        "roman": ROMAN,
        "type_names": TYPE,
        "checks": {
            "grove": "568 passed + 1 прежнее несвязанное падение (test_draft_leave_requires_confirmation_with_basic_deck)",
            "full": FULL_RESULT,
            "new_tests": [
                "tests/test_grove_hunter_poison.py — 5 тестов: вскипание, рост от выстрелов, катализаторы, связки",
                "tests/test_grove_merc_veil.py — 4 теста: стаки Вуали, бонус атак от защиты, разряды, связки",
                "tests/test_grove_pyro_tlen.py — 4 теста: токены, обещание/Уголёк, сброс/изгнание, масштабирование",
            ],
            "commands": [
                "pytest tests/test_grove_hunter_poison.py tests/test_grove_merc_veil.py tests/test_grove_pyro_tlen.py -q",
                "pytest tests/test_grove_*.py -q",
                "pytest tests -q",
            ],
            "files": [
                "deck/battle.py — правило Яда, Вуаль, новые операции, Тлен-сброс с эффектом",
                "deck/model.py — теги/тексты/условия Вуали, Яда и новых операций",
                "grove/combat.py — рост Яда от выстрелов, стаки Вуали, бонус атак от защиты",
                "grove/hunter_cards.py — 9 новых карт Яда и Вирулентность",
                "grove/merc_cards.py — 24 новые карты Вуали и связок",
                "grove/pyro_cards.py — 10 возвращённых карт Тлена + 5 новых",
                "grove/panels.py, grove/screens.py, grove/forecast.py — отображение Яда/Вуали/Тлена",
                "tests/test_grove_hunter_poison.py, test_grove_merc_veil.py, test_grove_pyro_tlen.py — новые проверки",
                "docs/grove_hero_wave_2026_12_20.md — текстовый отчёт",
            ],
        },
    }
    return report


HTML = r"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{
  --bg:#100d0b; --panel:#191512; --panel2:#211b16; --line:#3a2d21; --text:#ece4d3; --muted:#a99b85;
  --gold:#e0b768; --gold2:#f4d697; --green:#a5ddc1; --red:#ff9b73; --blue:#9bc7ff; --violet:#cdb7ff;
  --new:#ffb46b; --restored:#9bc7ff; --affected:#e0b768; --existing:#8d8170;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:
  radial-gradient(1100px 520px at 12% -10%, rgba(224,183,104,.13), transparent 65%),
  radial-gradient(900px 480px at 92% 0%, rgba(165,221,193,.08), transparent 60%),
  var(--bg); color:var(--text); font:15px/1.5 "Segoe UI", Tahoma, sans-serif}
a{color:var(--gold2)}
header.hero{padding:38px 36px 22px;border-bottom:1px solid var(--line);background:linear-gradient(180deg,rgba(25,21,18,.92),rgba(16,13,11,.35))}
.eyebrow{font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:var(--gold);font-weight:700}
h1{font-family:Georgia,"Times New Roman",serif;font-size:38px;line-height:1.08;margin:10px 0 12px;color:#fbf1dc;font-weight:700}
.lead{max-width:1040px;color:#d7ccb7;font-size:16px;margin:0 0 22px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;max-width:1250px}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat b{display:block;font-family:Georgia,serif;font-size:25px;color:var(--gold2)}
.stat span{font-size:12px;color:var(--muted);letter-spacing:.03em}
nav.top{position:sticky;top:0;z-index:20;display:flex;gap:6px;flex-wrap:wrap;padding:10px 30px;background:rgba(16,13,11,.93);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
nav.top button,.fchip,.seg button,.mech-chip{font:inherit;cursor:pointer;color:var(--text);background:#231c16;border:1px solid var(--line);border-radius:999px;padding:7px 13px;transition:.15s}
nav.top button{border-radius:8px;font-weight:600}
nav.top button.active, nav.top button:hover{background:#3a2b1b;border-color:var(--gold);color:var(--gold2)}
main{max-width:1500px;margin:0 auto;padding:24px 30px 60px}
.view{display:none}.view.active{display:block}
h2{font-family:Georgia,serif;font-size:27px;margin:8px 0 14px;color:#fbf1dc}
h3{font-family:Georgia,serif;font-size:20px;margin:0 0 8px;color:var(--gold2)}
p.small,.small{color:var(--muted);font-size:13px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:16px}
.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}
.hero-pill{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;padding:3px 9px;border-radius:999px;letter-spacing:.02em}
.hero-pill.pyro{background:rgba(255,138,76,.16);color:#ffb080;border:1px solid rgba(255,138,76,.35)}
.hero-pill.merc{background:rgba(155,199,255,.14);color:#bfd9ff;border:1px solid rgba(155,199,255,.35)}
.hero-pill.hunter{background:rgba(165,221,193,.14);color:#bdebd6;border:1px solid rgba(165,221,193,.35)}
.hero-pill.elf{background:rgba(184,233,134,.13);color:#cdeab0;border:1px solid rgba(184,233,134,.3)}
.status-pill{display:inline-flex;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;border:1px solid}
.status-new{color:#ffca96;border-color:rgba(255,180,107,.55);background:rgba(255,180,107,.13)}
.status-restored{color:#bfe0ff;border-color:rgba(155,199,255,.55);background:rgba(155,199,255,.13)}
.status-affected{color:#f1d293;border-color:rgba(224,183,104,.5);background:rgba(224,183,104,.12)}
.status-existing{color:#c9c0b0;border-color:#4a3c2d;background:rgba(141,129,112,.08)}
table{border-collapse:collapse;width:100%}
th,td{padding:9px 10px;border-bottom:1px solid #2e241b;text-align:left;vertical-align:top}
th{font-size:12px;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);font-weight:700}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.bar-row{display:grid;grid-template-columns:64px 1fr 1fr 90px;gap:10px;align-items:center;margin:7px 0}
.bar-track{height:12px;border-radius:999px;background:#241c15;overflow:hidden}
.bar-fill{height:100%;border-radius:999px;background:linear-gradient(90deg,#7a5b31,var(--gold))}
.bar-fill.before{background:linear-gradient(90deg,#3f3429,#857358)}
.bar-label{font-size:11px;color:var(--muted);text-align:right}
.delta{color:var(--green);font-weight:700;font-size:12px}.delta.zero{color:var(--muted)}
.mech-nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:12px;margin:12px 0 22px}
.mech-nav .item{cursor:pointer;transition:.15s;border:1px solid var(--line);border-radius:14px;padding:16px;background:linear-gradient(145deg,#1c1612,#15110e)}
.mech-nav .item:hover{border-color:var(--gold);transform:translateY(-1px)}
.mech-block{margin:26px 0 40px}
.mech-rule{border-left:3px solid var(--gold);padding:10px 14px;background:#18130f;border-radius:0 10px 10px 0;margin:10px 0 16px;color:#e3d8c4}
.mech-source{color:var(--blue);font-size:13px;margin:4px 0 8px}
.pipeline{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.pipe-col{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px}
.pipe-col h4{margin:0 0 9px;font-size:13px;letter-spacing:.05em;text-transform:uppercase;color:var(--gold)}
.pipe-card{display:flex;gap:8px;align-items:flex-start;padding:7px 8px;border-radius:9px;margin:5px 0;background:#1f1914;border:1px solid transparent;cursor:pointer}
.pipe-card:hover{border-color:#725936;background:#261d15}
.pipe-thumb{width:36px;height:48px;border-radius:5px;object-fit:cover;flex:0 0 36px;border:1px solid #443627;background:#2a2119}
.pipe-name{font-weight:700;font-size:13px;color:#f3e9d5}
.pipe-note{font-size:12px;color:var(--muted);line-height:1.35}
.toolbar{position:sticky;top:57px;z-index:15;background:rgba(16,13,11,.95);backdrop-filter:blur(8px);border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin-bottom:16px}
.toolbar-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:6px 0}
.toolbar-row label{font-size:12px;color:var(--muted)}
input[type=search],select{font:inherit;color:var(--text);background:#1e1813;border:1px solid var(--line);border-radius:8px;padding:8px 10px;min-width:200px}
input[type=search]{flex:1 1 280px}
.seg{display:flex;gap:5px;flex-wrap:wrap}
.seg button{padding:5px 11px;font-size:13px}
.seg button.active,.fchip.active{background:#4a341d;border-color:var(--gold);color:var(--gold2)}
.fchips{display:flex;gap:5px;flex-wrap:wrap}
.fchip{font-size:12px;padding:4px 10px}
.count{color:var(--muted);font-size:13px;margin-left:auto}
.cards-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(215px,1fr));gap:13px}
.card-tile{background:linear-gradient(165deg,#1e1813,#15110e);border:1px solid var(--line);border-radius:13px;overflow:hidden;cursor:pointer;transition:.15s;position:relative;display:flex;flex-direction:column}
.card-tile:hover{transform:translateY(-2px);border-color:var(--gold);box-shadow:0 10px 24px rgba(0,0,0,.35)}
.card-tile.status-new{border-color:rgba(255,180,107,.42)}
.card-tile.status-restored{border-color:rgba(155,199,255,.42)}
.card-tile.status-affected{border-color:rgba(224,183,104,.32)}
.card-art{height:138px;background:#2a2119 center/cover no-repeat;position:relative;display:flex;align-items:flex-end;justify-content:space-between;padding:7px 8px}
.card-art::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.05),rgba(12,9,7,.85))}
.card-art img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.card-art .badge{position:relative;z-index:1;background:rgba(14,11,9,.86);border:1px solid rgba(224,183,104,.55);color:var(--gold2);border-radius:7px;padding:2px 7px;font-size:12px;font-weight:700}
.card-art .badge.type{color:#d8cdb9;border-color:#574737}
.card-body{padding:10px 11px 11px;display:flex;flex-direction:column;gap:6px;flex:1}
.card-name{font-weight:700;font-size:14px;color:#fbf1dc;line-height:1.25}
.card-meta{display:flex;justify-content:space-between;align-items:center;gap:5px;flex-wrap:wrap}
.card-tags{display:flex;gap:4px;flex-wrap:wrap;min-height:18px}
.tag{font-size:10.5px;padding:1px 6px;border-radius:999px;border:1px solid #403327;color:#c8bda9;background:#1b1510}
.tag.hot{color:#f5d28f;border-color:#6b512f;background:#2a1f13}
.tag.poison{color:#bde6a3;border-color:#45633d;background:#172316}
.tag.silver{color:#d5e5ff;border-color:#4b617c;background:#151c27}
.tag.tlen{color:#f0c49f;border-color:#75503a;background:#281811}
.card-text{font-size:12px;color:#c9beab;line-height:1.4;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.card-role{font-size:11px;color:var(--new);margin-top:auto}
.detail{position:fixed;top:0;right:0;bottom:0;width:min(560px,100vw);background:#171310;border-left:1px solid var(--gold);box-shadow:-18px 0 50px rgba(0,0,0,.55);z-index:50;transform:translateX(105%);transition:transform .2s ease;display:flex;flex-direction:column}
.detail.open{transform:translateX(0)}
.detail-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;padding:16px 18px 10px;border-bottom:1px solid var(--line)}
.detail-head h3{margin:4px 0 4px;font-size:23px}
.detail-close{background:#2a2118;border:1px solid var(--line);color:var(--gold2);font:inherit;border-radius:8px;padding:5px 10px;cursor:pointer}
.detail-body{padding:16px 18px 30px;overflow:auto}
.detail-art{display:grid;grid-template-columns:150px 1fr;gap:14px;margin-bottom:14px}
.detail-art img{width:150px;border-radius:10px;border:1px solid var(--line);background:#2a2119}
.detail-text{background:#1d1712;border:1px solid #34291f;border-radius:10px;padding:12px 13px;font-size:14px;color:#efe4cf;white-space:pre-line}
.detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:12px 0}
.kv{background:#1c1611;border:1px solid #30261d;border-radius:9px;padding:8px 10px;font-size:12px}
.kv b{display:block;color:var(--muted);font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;margin-bottom:3px;font-weight:700}
.role-line{font-size:13px;color:#d7ccb7;margin:4px 0;padding-left:9px;border-left:2px solid #6e5430}
.token-box{display:flex;gap:12px;flex-wrap:wrap;margin:10px 0 14px}
.token-card{display:flex;gap:10px;background:#1c1612;border:1px solid #5a4631;border-radius:10px;padding:9px 11px;min-width:290px}
.token-card img{width:46px;height:62px;object-fit:cover;border-radius:6px;border:1px solid #493a2b}
.checks-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
code{background:#201a14;border:1px solid #3a2d21;border-radius:5px;padding:1px 5px;font-size:12px;color:#f3d699}
.note-list{margin:8px 0 0;padding-left:20px;color:#d5c9b5}
.note-list li{margin:5px 0}
footer{padding:20px 30px 34px;color:#7f7260;font-size:12px;text-align:center}
@media (max-width:760px){header.hero{padding:24px 16px}main{padding:16px}h1{font-size:29px}.toolbar{top:106px}.detail-art{grid-template-columns:110px 1fr}.detail-art img{width:110px}}
</style>
</head>
<body>
<header class="hero">
  <div class="eyebrow">Спуск · Лунная роща · <span id="branch"></span></div>
  <h1 id="title"></h1>
  <p class="lead" id="lead"></p>
  <div class="stats" id="stats"></div>
</header>
<nav class="top" id="topnav">
  <button data-view="overview" class="active">Обзор</button>
  <button data-view="cards">Карты</button>
  <button data-view="mechanics">Механики и билды</button>
  <button data-view="checks">Проверки</button>
</nav>
<main>
  <section id="view-overview" class="view active"></section>
  <section id="view-cards" class="view">
    <div class="toolbar">
      <div class="toolbar-row">
        <input type="search" id="search" placeholder="Поиск по названию, тексту или id…  ( / )">
        <select id="sort">
          <option value="hero">Сначала по герою</option>
          <option value="status">Сначала новое</option>
          <option value="name">По имени</option>
          <option value="cost">По цене</option>
          <option value="rarity">По редкости</option>
        </select>
        <span class="count" id="count"></span>
      </div>
      <div class="toolbar-row"><label>Герой:</label><div class="seg" id="hero-seg"></div></div>
      <div class="toolbar-row"><label>Механика:</label><div class="fchips" id="mech-chips"></div></div>
      <div class="toolbar-row"><label>Редкость:</label><div class="seg" id="rarity-seg"></div>
        <label style="margin-left:8px">Тип:</label><div class="seg" id="type-seg"></div>
        <label style="margin-left:8px">Статус:</label><div class="seg" id="status-seg"></div></div>
    </div>
    <div class="cards-grid" id="cards-grid"></div>
  </section>
  <section id="view-mechanics" class="view"></section>
  <section id="view-checks" class="view"></section>
</main>
<aside class="detail" id="detail">
  <div class="detail-head"><div><span id="d-status"></span><h3 id="d-name"></h3><div class="small" id="d-sub"></div></div><button class="detail-close" id="d-close">Закрыть · Esc</button></div>
  <div class="detail-body" id="d-body"></div>
</aside>
<footer>Отчёт сгенерирован <code>tools/grove_hero_wave_report.py</code> · ветка <span id="foot-branch"></span> · 20.12.2026</footer>
<script>
const REPORT = __JSON__;
const state = {view:"overview", hero:"all", mech:"all", rarity:"all", type:"all", status:"all", q:"", sort:"hero", selected:null};
const $ = (s, r=document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const STATUS_LABEL = {new:"Новая", restored:"Возвращена", affected:"Затронута", existing:"В наборе"};
const HERO_ORDER = {pyro:0, merc:1, hunter:2, elf:3};
const typeLabel = t => REPORT.type_names[t] || t;

function imgTag(c, cls){
  if(c.img) return `<img class="${cls}" loading="lazy" src="${esc(c.img)}" alt="${esc(c.name)}" onerror="this.style.display='none'">`;
  return `<img class="${cls}" alt="" style="display:none">`;
}
function tagClass(t){
  if(["Яд","Ядовитое"].includes(t)) return "poison";
  if(["Вуаль","Серебро"].includes(t)) return "silver";
  if(["Тлен"].includes(t)) return "tlen";
  if(["Прицел","Гон","Засада","Натиск","Стойка","Надлом","Метка","Цепочка","Резонанс","Кровь","Огонь","Ритуал","Топка","Зенит","Дух","Сплав","Закалка","Вес"].includes(t)) return "hot";
  return "";
}
function statusBadge(st){ return `<span class="status-pill status-${st}">${STATUS_LABEL[st] || st}</span>`; }

/* ---------- header / overview ---------- */
function renderHeader(){
  $("#title").textContent = REPORT.title;
  $("#lead").textContent = REPORT.lead;
  $("#branch").textContent = REPORT.branch;
  $("#foot-branch").textContent = REPORT.branch;
  const fresh = REPORT.status_counts.new || 0, restored = REPORT.status_counts.restored || 0;
  $("#stats").innerHTML = [
    `<div class="stat"><b>+${fresh + restored}</b><span>карт добавлено/возвращено за волну</span></div>`,
    `<div class="stat"><b>${fresh}</b><span>совершенно новых карт</span></div>`,
    `<div class="stat"><b>${restored}</b><span>карт Тлена вернулись в Рощу</span></div>`,
    `<div class="stat"><b>3</b><span>механики: Яд · Тлен · Вуаль</span></div>`,
    `<div class="stat"><b>${REPORT.cards.length}</b><span>карт в интерактивном каталоге</span></div>`,
  ].join("");
}
function heroDelta(hero){
  const b = REPORT.before[hero], a = REPORT.stats[hero];
  if(!b || !a) return "";
  const d = a.class - b.class;
  return `<span class="delta ${d ? "" : "zero"}">${d > 0 ? "+" + d : d === 0 ? "без изменений" : d}</span>`;
}
function renderOverview(){
  const heroes = ["pyro","merc","hunter"];
  const rows = heroes.map(h => {
    const b = REPORT.before[h], a = REPORT.stats[h];
    return `<tr>
      <td><span class="hero-pill ${h}">${REPORT.hero_titles[h]}</span></td>
      <td class="num">${b.class} → <b>${a.class}</b> ${heroDelta(h)}</td>
      <td class="num">${b.total} → <b>${a.total}</b></td>
      <td>${a.types.attack} / ${a.types.skill} / ${a.types.power}</td>
      <td class="num">${a.rarity["1"]} / ${a.rarity["2"]} / ${a.rarity["3"]} / ${a.rarity["4"]} / ${a.rarity["5"]}</td>
    </tr>`;
  }).join("");
  const elf = REPORT.before.elf;
  const bars = heroes.map(h => {
    const a = REPORT.stats[h], b = REPORT.before[h];
    const max = Math.max(REPORT.stats.pyro.total, elf.total);
    return `<div style="margin:10px 0 16px">
      <div style="display:flex;justify-content:space-between"><b><span class="hero-pill ${h}">${REPORT.hero_titles[h]}</span></b><span class="small">${b.total} → ${a.total} карт в пуле</span></div>
      <div class="bar-row"><span class="small">было</span><div class="bar-track"><div class="bar-fill before" style="width:${(b.total/max*100).toFixed(1)}%"></div></div><span class="bar-label">${b.total}</span></div>
      <div class="bar-row"><span class="small">стало</span><div class="bar-track"><div class="bar-fill" style="width:${(a.total/max*100).toFixed(1)}%"></div></div><span class="bar-label">${a.total}</span></div>
      <div class="bar-row"><span class="small">эталон</span><div class="bar-track"><div class="bar-fill before" style="width:${(elf.total/max*100).toFixed(1)}%;opacity:.65"></div></div><span class="bar-label">Эльф ${elf.total}</span></div>
    </div>`;
  }).join("");
  const mechCards = REPORT.mechanics.map(m => {
    const counts = {};
    m.groups_data.forEach(g => g.cards.forEach(c => counts[c.cid] = (counts[c.cid]||0)+1));
    return `<div class="panel" style="cursor:pointer" onclick="openMechanic('${m.id}')">
      <span class="hero-pill ${m.hero}">${REPORT.hero_titles[m.hero]}</span>
      <h3 style="margin-top:8px">${esc(m.title)}</h3>
      <div class="mech-source">${esc(m.source)}</div>
      <p class="small">${esc(m.rule)}</p>
      <div class="small" style="color:var(--gold)">Открыть цепочку карт →</div>
    </div>`;
  }).join("");
  $("#view-overview").innerHTML = `
    <h2>Что изменилось</h2>
    <div class="grid2">
      <div class="panel">
        <h3>Состав героев</h3>
        <p class="small">Классовые карты героя и полный пул (с базовыми и 23 нейтралами). У Эльфа — эталон для сравнения.</p>
        <table>
          <thead><tr><th>Герой</th><th class="num">Классовых</th><th class="num">Полный пул</th><th>Атака / Способ. / Силы</th><th class="num">I / II / III / IV / V</th></tr></thead>
          <tbody>${rows}
            <tr><td><span class="hero-pill elf">Эльф · эталон</span></td><td class="num">${elf.class}</td><td class="num">${elf.total}</td><td>—</td><td class="num">—</td></tr>
          </tbody>
        </table>
        <p class="small" style="margin-top:10px">${esc(elf.note || "")}. До волны: Пиромантка 111/137, Наёмник 63/86, Охотница 82/105.</p>
      </div>
      <div class="panel">
        <h3>Рост пула</h3>
        ${bars}
        <p class="small">Пиромантка получила 10 возвращённых карт Тлена и 5 новых; Наёмник — 24 карты Вуали и связок; Охотница — 9 новых карт Яда и правил.</p>
      </div>
    </div>
    <h2 style="margin-top:26px">Три островка механик</h2>
    <div class="grid3">${mechCards}</div>
    <h2 style="margin-top:26px">Связи со старым</h2>
    <div class="panel">
      <ul class="note-list">
        <li><b>Яд Охотницы</b> теперь связан с Меткой (<code>gh_infect_mark</code>), Цепочкой/Резонансом (<code>gh_venom_chain</code>), Кровью (<code>gh_septic_shot</code>), Засадой/Защитой (<code>gh_antidote</code>) и Областью (<code>gh_plague_cloud</code>, <code>gh_epidemic</code>).</li>
        <li><b>Тлен Пиромантки</b> связан с Топкой/жаром (<code>gp_tl_smelt</code>, <code>gp_tl_taste</code>), Областью/Горением (<code>gp_tl_feast</code>, <code>gp_tl_pyre</code>), Закалкой (<code>gp_tl_armor</code>), атаками (<code>gp_tl_blast</code>, <code>gp_tl_brand</code>) и Духом/Сплавом через <code>gp_tl_promise</code> → Уголёк.</li>
        <li><b>Серебряная вуаль Наёмника</b> пронизывает Стойку, Натиск, Кровь и Надлом: <code>gm_veil_step</code>, <code>gm_crimson_rite</code>, <code>gm_blood_guard</code>, <code>gm_fracture_ward</code>, <code>gm_push_guard</code>, <code>gm_veil_ram</code>, <code>gm_red_tide</code>, <code>gm_avalanche</code>; старые <code>gm_slam</code>/<code>gm_shield_crush</code> тоже получают бонус Вуали.</li>
      </ul>
    </div>`;
}

/* ---------- cards ---------- */
function filterButtons(){
  const mechs = [{id:"all", label:"Все"}].concat(REPORT.mechanics.map(m => ({id:m.id, label:m.title.split(":")[0]})));
  $("#hero-seg").innerHTML = [["all","Все герои"],["pyro","Пиромантка"],["merc","Наёмник"],["hunter","Охотница"]].map(([v,l]) =>
    `<button data-hero="${v}" class="${state.hero===v?"active":""}">${l}</button>`).join("");
  $("#mech-chips").innerHTML = mechs.map(m => `<button class="fchip ${state.mech===m.id?"active":""}" data-mech="${m.id}">${esc(m.label)}</button>`).join("");
  $("#rarity-seg").innerHTML = [["all","Все"],["1","I"],["2","II"],["3","III"],["4","IV"],["5","V"]].map(([v,l]) =>
    `<button data-rarity="${v}" class="${state.rarity===v?"active":""}">${l}</button>`).join("");
  $("#type-seg").innerHTML = [["all","Все"],["attack","Атаки"],["skill","Способности"],["power","Силы"]].map(([v,l]) =>
    `<button data-type="${v}" class="${state.type===v?"active":""}">${l}</button>`).join("");
  $("#status-seg").innerHTML = [["all","Все"],["new","Новые"],["restored","Возвращённые"],["affected","Затронутые"]].map(([v,l]) =>
    `<button data-status="${v}" class="${state.status===v?"active":""}">${l}</button>`).join("");
}
function filteredCards(){
  let out = REPORT.cards.filter(c => {
    if(state.hero !== "all" && c.hero !== state.hero) return false;
    if(state.mech !== "all" && !c.mechanics.includes(state.mech)) return false;
    if(state.rarity !== "all" && String(c.rarity) !== state.rarity) return false;
    if(state.type !== "all" && c.type !== state.type) return false;
    if(state.status !== "all" && c.status !== state.status) return false;
    const q = state.q.trim().toLowerCase();
    if(q){
      const hay = `${c.name} ${c.cid} ${c.text} ${c.alt||""} ${c.tags.join(" ")} ${(c.roles||[]).map(r=>r.join(" ")).join(" ")}`.toLowerCase();
      if(!hay.includes(q)) return false;
    }
    return true;
  });
  const stRank = {new:0, restored:1, affected:2, existing:3};
  if(state.sort === "hero") out.sort((a,b) => HERO_ORDER[a.hero]-HERO_ORDER[b.hero] || stRank[a.status]-stRank[b.status] || a.rarity-b.rarity || a.name.localeCompare(b.name,"ru"));
  else if(state.sort === "status") out.sort((a,b) => stRank[a.status]-stRank[b.status] || HERO_ORDER[a.hero]-HERO_ORDER[b.hero] || a.name.localeCompare(b.name,"ru"));
  else if(state.sort === "name") out.sort((a,b) => a.name.localeCompare(b.name,"ru"));
  else if(state.sort === "cost") out.sort((a,b) => a.cost-b.cost || a.name.localeCompare(b.name,"ru"));
  else if(state.sort === "rarity") out.sort((a,b) => b.rarity-a.rarity || HERO_ORDER[a.hero]-HERO_ORDER[b.hero]);
  return out;
}
function renderCards(){
  const list = filteredCards();
  $("#count").textContent = `Показано ${list.length} из ${REPORT.cards.length}`;
  $("#cards-grid").innerHTML = list.map(c => {
    const role = c.roles && c.roles.length ? c.roles[0][1] : "";
    return `<article class="card-tile status-${c.status}" data-cid="${c.cid}">
      <div class="card-art">
        ${imgTag(c, "")}
        <span class="badge">${c.cost}${c.type==="attack"?"":" · "}${c.type==="power"?"Сила":""}</span>
        <span class="badge type">${REPORT.roman[c.rarity]||c.rarity} · ${esc(c.type_name)}</span>
      </div>
      <div class="card-body">
        <div class="card-meta"><span class="hero-pill ${c.hero}">${REPORT.hero_titles[c.hero]}</span>${c.status!=="existing"?statusBadge(c.status):""}</div>
        <div class="card-name">${esc(c.name)}</div>
        <div class="card-tags">${c.tags.slice(0,5).map(t => `<span class="tag ${tagClass(t)}">${esc(t)}</span>`).join("")}</div>
        <div class="card-text">${esc(c.text)}</div>
        ${role?`<div class="card-role">${esc(role)}</div>`:""}
      </div>
    </article>`;
  }).join("") || `<div class="panel">Ничего не найдено. Сбросьте фильтры.</div>`;
  document.querySelectorAll(".card-tile").forEach(el => el.onclick = () => openCard(el.dataset.cid));
}
function bindToolbar(){
  $("#search").oninput = e => { state.q = e.target.value; renderCards(); };
  $("#sort").onchange = e => { state.sort = e.target.value; renderCards(); };
  $("#hero-seg").onclick = e => { const b=e.target.closest("button"); if(!b)return; state.hero=b.dataset.hero; filterButtons(); renderCards(); };
  $("#mech-chips").onclick = e => { const b=e.target.closest("button"); if(!b)return; state.mech=b.dataset.mech; filterButtons(); renderCards(); };
  $("#rarity-seg").onclick = e => { const b=e.target.closest("button"); if(!b)return; state.rarity=b.dataset.rarity; filterButtons(); renderCards(); };
  $("#type-seg").onclick = e => { const b=e.target.closest("button"); if(!b)return; state.type=b.dataset.type; filterButtons(); renderCards(); };
  $("#status-seg").onclick = e => { const b=e.target.closest("button"); if(!b)return; state.status=b.dataset.status; filterButtons(); renderCards(); };
}

/* ---------- mechanics ---------- */
function renderMechanics(){
  $("#view-mechanics").innerHTML = `<h2>Механики и билды</h2>
    <p class="small">Каждая механика — островок: генераторы, карты, которые от него зависят, активаторы и связки с другими школами. Клик по карте открывает подробности, клик по заголовку колонки фильтрует каталог.</p>
    <div class="mech-nav">${REPORT.mechanics.map(m => `<div class="item" onclick="openMechanic('${m.id}')">
      <span class="hero-pill ${m.hero}">${REPORT.hero_titles[m.hero]}</span><h3 style="margin-top:8px">${esc(m.title)}</h3>
      <div class="small">${esc(m.rule.slice(0,120))}…</div></div>`).join("")}</div>
    ${REPORT.mechanics.map(m => `<section class="mech-block" id="mech-${m.id}">
      <div class="mech-source"><span class="hero-pill ${m.hero}">${REPORT.hero_titles[m.hero]}</span> ${esc(m.source)}</div>
      <h3>${esc(m.title)}</h3>
      <div class="mech-rule">${esc(m.rule)}</div>
      ${m.tokens_data.map(t => `<div class="token-box"><div class="token-card">${t.img?`<img src="${esc(t.img)}" alt="${esc(t.name)}" onerror="this.style.display='none'">`:""}
        <div><b>${esc(t.name)}</b> <span class="small">токен · ${t.cost}${t.cost===0?"":" жара"}</span><div class="small">${esc(t.text)}</div><div class="small">${esc(t.rules.join(" · "))}</div></div></div></div>`).join("")}
      <div class="pipeline">${m.groups_data.map(g => `<div class="pipe-col">
        <h4>${esc(g.name)} <span class="small" style="color:var(--muted);font-weight:400">· ${g.cards.length}</span></h4>
        ${g.cards.map(c => `<div class="pipe-card" data-cid="${c.cid}">
          ${c.img?`<img class="pipe-thumb" loading="lazy" src="${esc(c.img)}" alt="" onerror="this.style.display='none'">`:`<div class="pipe-thumb"></div>`}
          <div><div class="pipe-name">${esc(c.name)} <span class="status-pill status-${c.status}" style="font-size:10px">${STATUS_LABEL[c.status]||c.status}</span></div>
          <div class="pipe-note">${esc(c.note)}</div></div></div>`).join("")}
      </div>`).join("")}</div>
    </section>`).join("")}`;
  document.querySelectorAll(".pipe-card").forEach(el => el.onclick = () => openCard(el.dataset.cid));
}
function openMechanic(id){
  closeCard();
  const el = document.getElementById("mech-" + id);
  if(el) { switchView("mechanics"); el.scrollIntoView({behavior:"smooth", block:"start"}); }
  state.mech = id; state.hero = "all"; state.status = "all"; state.rarity = "all"; state.type = "all"; state.q = "";
  $("#search").value = ""; filterButtons(); renderCards();
  if(!el) switchView("cards");
}

/* ---------- card detail ---------- */
function openCard(cid){
  const c = REPORT.cards.find(x => x.cid === cid);
  if(!c) return;
  state.selected = c;
  $("#d-status").innerHTML = `<span class="hero-pill ${c.hero}">${REPORT.hero_titles[c.hero]}</span> ${statusBadge(c.status)}`;
  $("#d-name").textContent = c.name;
  $("#d-sub").textContent = `${c.cid} · ${c.cost} цены · ${RARE_LABEL(c)} · ${c.type_name}${c.unique?" · единственная":""}`;
  const mechLinks = c.mechanics.map(id => {
    const m = REPORT.mechanics.find(x => x.id === id);
    return m ? `<button class="fchip" onclick="openMechanic('${id}')">${esc(m.title.split(":")[0])}</button>` : "";
  }).join("");
  const roleHtml = (c.roles||[]).map(r => `<div class="role-line"><b>${esc(r[0])} · ${esc(r[1])}</b><br>${esc(r[2])}</div>`).join("");
  $("#d-body").innerHTML = `
    <div class="detail-art">
      <div>${c.img?`<img src="${esc(c.img)}" alt="${esc(c.name)}" onerror="this.style.display='none'">`:""}</div>
      <div><div class="detail-text">${esc(c.text)}</div>
      ${c.alt?`<div class="small" style="margin-top:8px"><b>Простое:</b> ${esc(c.alt)}</div>`:""}
      ${c.affected_note?`<div class="small" style="margin-top:8px;color:var(--gold)"><b>Изменение:</b> ${esc(c.affected_note)}</div>`:""}</div>
    </div>
    <div class="card-tags" style="margin-bottom:10px">${c.tags.map(t => `<span class="tag ${tagClass(t)}">${esc(t)}</span>`).join("")}</div>
    ${mechLinks?`<div class="kv"><b>Механики</b><div class="fchips">${mechLinks}</div></div>`:""}
    <div class="detail-grid">
      <div class="kv"><b>Редкость / тип</b>${REPORT.roman[c.rarity]} · ${esc(c.rarity_name)} · ${esc(c.type_name)}</div>
      <div class="kv"><b>Теги</b>${esc(c.tags.join(", "))}</div>
      <div class="kv"><b>VFX</b>${esc(c.vfx || "—")}</div>
      <div class="kv"><b>Иллюстрация</b>${esc(c.ill)}</div>
      <div class="kv"><b>Правила</b>${esc(c.rules.join(", ") || "—")}</div>
      <div class="kv"><b>ID</b>${esc(c.cid)}</div>
    </div>
    ${roleHtml?`<div class="kv"><b>Роль в билде</b>${roleHtml}</div>`:""}`;
  $("#detail").classList.add("open");
}
function RARE_LABEL(c){ return REPORT.roman[c.rarity] + " · " + c.rarity_name; }
function closeCard(){ $("#detail").classList.remove("open"); state.selected=null; }

/* ---------- checks ---------- */
function renderChecks(){
  const ch = REPORT.checks;
  $("#view-checks").innerHTML = `<h2>Проверки и файлы</h2>
    <div class="checks-grid">
      <div class="panel"><h3>Тесты Grove</h3><p>${esc(ch.grove)}</p><p class="small">Новые файлы проверок:</p><ul class="note-list">${ch.new_tests.map(t => `<li>${esc(t)}</li>`).join("")}</ul></div>
      <div class="panel"><h3>Полный прогон</h3><p>${esc(ch.full)}</p><p class="small">Команды:</p><p>${ch.commands.map(c => `<code>${esc(c)}</code>`).join("<br>")}</p></div>
      <div class="panel"><h3>Изменённые файлы</h3><ul class="note-list">${ch.files.map(f => `<li>${esc(f)}</li>`).join("")}</ul></div>
      <div class="panel"><h3>Что не трогалось</h3><ul class="note-list"><li>Экспедиция, сюжет, таверна и мета.</li><li>Эльф остаётся эталоном; его пул не менялся.</li><li>Печати героев: 36 у Наёмника, 36 у Охотницы, 76 у Пиромантки — без изменений, все с носителями.</li><li>Старый пул «Спуска» (<code>data/deck/cards.json</code>) не переписывался.</li></ul></div>
    </div>`;
}

/* ---------- navigation ---------- */
function switchView(view){
  state.view = view;
  document.querySelectorAll("#topnav button").forEach(b => b.classList.toggle("active", b.dataset.view === view));
  document.querySelectorAll(".view").forEach(v => v.classList.toggle("active", v.id === "view-" + view));
  window.scrollTo({top:0, behavior:"smooth"});
}
function init(){
  renderHeader(); renderOverview(); filterButtons(); bindToolbar(); renderCards(); renderMechanics(); renderChecks();
  document.querySelectorAll("#topnav button").forEach(b => b.onclick = () => switchView(b.dataset.view));
  $("#d-close").onclick = closeCard;
  document.addEventListener("keydown", e => {
    if(e.key === "Escape") closeCard();
    if(e.key === "/" && document.activeElement.tagName !== "INPUT"){ e.preventDefault(); switchView("cards"); $("#search").focus(); }
  });
}
init();
</script>
</body>
</html>
"""


def main():
    report = build_report()
    payload = json.dumps(report, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (HTML.replace("__TITLE__", escape(report["title"]))
                .replace("__JSON__", payload))
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        f.write(html)
    print(OUT_FILE)
    print("cards:", len(report["cards"]), "status:", report["status_counts"])
    print("stats:", {h: (s["class"], s["total"]) for h, s in report["stats"].items()})


if __name__ == "__main__":
    main()
