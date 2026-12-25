"""Стражи-испытания Рощи: сохранённые сборки-«чипы» и бессмертные боссы-проверки."""
from copy import deepcopy
from types import SimpleNamespace

from deck import model as M, save as SV
from .run import Journey
from .voyage import Voyage, fresh


CHIP_SLOTS = 3

TRIAL_ENEMIES = {
    "trial_clock": {
        "name": "Часовой", "sprite": "bell_ringer", "hp": 160, "speed": 3,
        "boss": True,
        "cycle": [
            dict(kind="melee", name="Удар маятника", dmg=10),
            dict(kind="zone", name="Звон часов", dmg=8, r=1, shape="target"),
            dict(kind="block", name="Завод", n=8),
            dict(kind="zone", name="Метка стрелки", dmg=9, shape="row"),
        ],
        "phases": [{
            "at": 0.5, "name": "Второй час",
            "enter": [dict(kind="block", name="Бой часов", n=10)],
            "cycle": [
                dict(kind="melee", name="Удар маятника", dmg=11),
                dict(kind="zone", name="Звон часов", dmg=9, r=1, shape="target"),
                dict(kind="charge", name="Прыжок стрелки", dmg=10, range=5, push=1),
            ],
        }],
        "about": "Страж-испытание темпа. Бессмертен; песочные часы тикают от каждой карты и конца хода. 10 ходов, счёт — урон.",
    },
    "trial_heart": {
        "name": "Сердце чащи", "sprite": "kvaks", "hp": 170, "speed": 2,
        "boss": True,
        "cycle": [
            dict(kind="melee", name="Пульс", dmg=8),
            dict(kind="zone", name="Удар корней", dmg=8, shape="row"),
            dict(kind="block", name="Смолистая кора", n=10),
        ],
        "about": "Страж-испытание приоритета целей. Бессмертен; пока живы корни-якоря, Сердце почти не уязвимо.",
    },
    "trial_root": {
        "name": "Корень-якорь", "sprite": "thorn_beast", "hp": 24, "speed": 0,
        "boss": False, "elite": False,
        "cycle": [dict(kind="block", name="Сдерживает", n=2)],
        "about": "Корень-якорь держит Сердце закрытым. Уничтожь все три, чтобы открыть окно.",
    },
    "trial_colossus": {
        "name": "Колосс", "sprite": "crucible_titan", "hp": 260, "speed": 2,
        "boss": True,
        "cycle": [
            dict(kind="melee", name="Сокрушение", dmg=12),
            dict(kind="zone", name="Удар по ряду", dmg=10, shape="row"),
            dict(kind="block", name="Каменная кожа", n=12),
            dict(kind="charge", name="Таран", dmg=11, range=5, push=1),
        ],
        "about": "Страж-испытание выживания. Бессмертен и каждый ход получает +1 силы. Продержись как можно дольше.",
    },
    "trial_herald": {
        "name": "Глашатай", "sprite": "toad_queen", "hp": 200, "speed": 2,
        "boss": True,
        "cycle": [
            dict(kind="melee", name="Приговор", dmg=9),
            dict(kind="zone", name="Оглашение", dmg=8, shape="row"),
            dict(kind="block", name="Печать указа", n=10),
            dict(kind="shot", name="Окрик", dmg=8, range=6),
        ],
        "about": "Страж-испытание гибкости колоды. Бессмертен, каждый ход запрещает тип карт. 10 ходов, счёт — урон.",
    },
    "trial_spinner": {
        "name": "Прядильщик", "sprite": "fae_knight", "hp": 200, "speed": 2,
        "boss": True,
        "cycle": [
            dict(kind="melee", name="Укол нитью", dmg=8),
            dict(kind="zone", name="Сеть", dmg=7, r=1, shape="target"),
            dict(kind="block", name="Плотная паутина", n=8),
            dict(kind="shot", name="Стянуть нить", dmg=8, range=6),
        ],
        "about": "Страж-испытание приоритета целей. Бессмертен; каждый ход создаёт Кокон. 10 ходов, счёт — урон и коконы.",
    },
    "trial_cocoon": {
        "name": "Кокон", "sprite": "spore_shroom", "hp": 18, "speed": 0,
        "boss": False, "elite": False,
        "cycle": [dict(kind="block", name="Сжаться", n=2)],
        "about": "Кокон Прядильщика. Разбей его до конца хода — иначе он даст стражу щит 8 и +1 силы.",
    },
    "trial_endless": {
        "name": "Бесконечный страж", "sprite": "slime_king", "hp": 3600, "speed": 3,
        "boss": True,
        "cycle": [
            dict(kind="melee", name="Удар веков", dmg=9),
            dict(kind="zone", name="Круг времени", dmg=8, r=1, shape="target"),
            dict(kind="block", name="Песочный панцирь", n=10),
            dict(kind="zone", name="Разлом", dmg=8, shape="row"),
        ],
        "about": "Страж-испытание скейлинга. Бессмертен, 12 ходов, каждый ход +1 силы. Счёт — нанесённый ему урон.",
    },
}

TRIAL_BOSSES = {
    "clock": {
        "id": "clock",
        "title": "Часовой",
        "enemy": "trial_clock",
        "tag": "Темп · песочные часы",
        "about": "Песочные часы: каждая карта и конец хода тратят песчинки. На нуле — «Бой часов»: "
                 "сильный удар и сброс до 8. Страж бессмертен: 10 ходов, счёт — нанесённый урон. "
                 "Проверяет быстрые и дешёвые сборки.",
        "hall": "Каждая карта и конец хода тратят песчинку. На нуле — «Бой часов» и сброс до 8. "
                "Бессмертен, 10 ходов, счёт — урон.",
        "metric": "damage",
        "medals": (200, 130, 70),
    },
    "heart": {
        "id": "heart",
        "title": "Сердце с якорями",
        "enemy": "trial_heart",
        "tag": "Цели · корни-якоря",
        "about": "Три корня-якоря прикрывают Сердце: пока они живы, оно получает лишь четверть "
                 "урона. Сбей все корни, чтобы оглушить Сердце и ударить в полную силу. Сердце "
                 "бессмертно: 12 ходов, счёт — урон Сердцу и сбитые корни (+15 за корень).",
        "hall": "Пока корни живы, Сердце берёт лишь четверть урона. Сбей все — откроется окно. "
                "Бессмертно, 12 ходов, счёт — урон и корни.",
        "metric": "score",
        "medals": (260, 170, 90),
    },
    "colossus": {
        "id": "colossus",
        "title": "Колосс",
        "enemy": "trial_colossus",
        "tag": "Выживание · растущая мощь",
        "about": "Бессмертный страж выживания: каждый ход получает +1 силы и бьёт всё больнее. "
                 "Бой идёт, пока герой стоит; результат — число пережитых ходов. Проверяет защиту, "
                 "лечение и уворот.",
        "hall": "Каждый ход +1 силы. Бой идёт, пока герой стоит; счёт — пережитые ходы.",
        "metric": "turns",
        "survival": True,
        "medals": (12, 9, 6),
    },
    "herald": {
        "id": "herald",
        "title": "Глашатай",
        "enemy": "trial_herald",
        "tag": "Гибкость · указ типов",
        "about": "Каждый ход запрещает один тип карт. Сыграть запрещённую можно, но Глашатай "
                 "получит щит 8 и +1 силы. Бессмертен: 10 ходов, счёт — нанесённый урон. "
                 "Проверяет умение играть разными типами карт.",
        "hall": "Каждый ход запрещает тип карт. Нарушишь — щит 8 и +1 силы. Бессмертен, 10 ходов, "
                "счёт — урон.",
        "metric": "damage",
        "medals": (200, 130, 70),
    },
    "spinner": {
        "id": "spinner",
        "title": "Прядильщик",
        "enemy": "trial_spinner",
        "tag": "Цели · коконы",
        "about": "В начале каждого хода создаёт Кокон. Если Кокон доживёт до конца хода игрока, "
                 "он даст Прядильщику щит 8 и +1 силы. Разбитые Коконы дают +15 к счёту. "
                 "Прядильщик бессмертен: 10 ходов, счёт — урон и коконы.",
        "hall": "Каждый ход растит Кокон. Не разобьёшь до конца хода — щит 8 и +1 силы. "
                "Бессмертен, 10 ходов, счёт — урон и коконы.",
        "metric": "score",
        "medals": (280, 180, 90),
    },
    "endless": {
        "id": "endless",
        "title": "Бесконечный страж",
        "enemy": "trial_endless",
        "tag": "Скейлинг · долгий бой",
        "about": "Испытание на 12 ходов: бессмертный страж каждый ход получает +1 силы, а результат — "
                 "нанесённый ему урон. Проверяет долгий скейлинг сборки.",
        "hall": "Бессмертен, 12 ходов, каждый ход +1 силы. Счёт — нанесённый урон.",
        "metric": "damage",
        "medals": (300, 200, 100),
    },
}
# Бесконечный страж остаётся последним: К-влево с первого стража выбирает его.
TRIAL_ORDER = ("clock", "heart", "colossus", "herald", "spinner", "endless")


def trial_fight(boss_id):
    meta = TRIAL_BOSSES[boss_id]
    return {
        "name": meta["title"],
        "map": "ex_slime_throne",
        "hero": (2, 3),
        "enemies": [(meta["enemy"], (10, 3))],
        "boss": True,
        "elite": False,
    }


def build_chip(journey):
    """Слепок только колоды перед боссом: карты, печати и знаки героя, без реликвий."""
    if journey.phase != "battle":
        return None
    route = journey.sortie.route
    if journey.stage >= len(route) or route[journey.stage][0] != "boss":
        return None
    boss_name = route[journey.stage][1]
    deck = list(journey.run.deck)
    base_defs = journey.data["cards"]["cards"]
    custom = {c.cid: deepcopy(journey.run.defs[c.cid]) for c in deck
              if c.cid in journey.run.defs and c.cid not in base_defs}
    marks = {}
    for c in deck:
        slots = journey.slots(c)
        if slots:
            marks[str(c.uid)] = [dict(m) for m in slots]
    voyage = None
    if journey.voyage:
        props = {}
        for c in deck:
            p = (journey.voyage.get("props") or {}).get(str(c.uid))
            if p:
                props[str(c.uid)] = deepcopy(p)
        voyage = {"active": list(journey.voyage.get("active") or []), "props": props}
    level, cycle = journey.level, journey.cycle
    if level == 4:
        label = f"Круг {cycle + 1} · {boss_name}"
    else:
        label = f"Школа {level} · {boss_name}"
    ident = f"{journey.hero}:{journey.seed}:{journey.attempt}:{level}:{cycle}:{journey.stage}"
    return {
        "id": ident,
        "label": label,
        "hero": journey.hero,
        "level": level,
        "cycle": cycle,
        "stage": journey.stage,
        "boss": boss_name,
        "seed": journey.seed,
        "deck": [SV.card_to(c) for c in deck],
        "marks": marks,
        "defs": custom,
        "voyage": voyage,
    }


def chip_cards(chip, base_defs, gods):
    """Карты чипа для предпросмотра: [(M.Card, tuple(ключей печатей)), ...]."""
    defs = {**base_defs, **deepcopy(chip.get("defs") or {})}
    marks = chip.get("marks") or {}
    out = []
    for rec in chip.get("deck", ()):
        card = SV.card_from(rec, defs, gods)
        out.append((card, tuple(m["key"] for m in marks.get(str(card.uid), ()))))
    return tuple(out)


class TrialJourney(Journey):
    """Временное состояние боя-испытания: без записи в сохранение и без реликвий."""

    def __init__(self, real, chip, boss_id):
        super().__init__(None, seed=chip.get("seed", 1), hero=chip.get("hero", real.hero))
        meta = TRIAL_BOSSES[boss_id]
        self.trial_id = boss_id
        self.trial_chip_id = chip.get("id")
        self.trial_name = meta["title"]
        self._trial_sortie = SimpleNamespace(
            name=meta["title"], chapter="swamp", route=(("boss", meta["title"]),))
        self.path = None
        self.seed = chip.get("seed", 1)
        self.level, self.school, self.cycle, self.stage = 1, 1, 0, 0
        self.phase = "battle"
        self.custom = True
        self.legacy = False
        self.packets = self.packet_open = False
        self.camp_pending = self.camp_heal = None
        self.reward_step = "cards"
        self.branches = {}
        self.build_counts = {}
        self.cleared = set(getattr(real, "cleared", ()))
        self.record = getattr(real, "record", 0)
        self.history = []
        self.shown = {}
        self.marks = {int(uid): [dict(m) for m in slots]
                      for uid, slots in (chip.get("marks") or {}).items()}
        chip_defs = deepcopy(chip.get("defs") or {})
        self.data["cards"]["cards"].update(chip_defs)
        self.data["enemies"]["enemies"].update(deepcopy(TRIAL_ENEMIES))
        hero = self.data["heroes"]["heroes"][self.hero]
        run = M.Run(data=self.data, seed=self.seed, hero=self.hero,
                    starter=hero["starter"], route=["swamp"], milestone=1)
        run.scale = lambda: (1.0, 1.0)
        run.defs.update(chip_defs)
        gods = self.data["gods"]["gods"]
        deck = [SV.card_from(rec, run.defs, gods) for rec in chip.get("deck", ())]
        run._mark_heat_payment(deck)
        run.deck = deck
        run.album = list(deck)
        run.gold = 0
        run.relics = []
        run.relic_state = {}
        run.fight = run.kills = 0
        run.depth = 1
        run.hp = run.max_hp
        self.run = run
        self.refresh_pyro()
        voyage_state = chip.get("voyage")
        if voyage_state is not None:
            state = fresh()
            state["active"] = list(voyage_state.get("active") or [])
            state["props"] = deepcopy(voyage_state.get("props") or {})
            self.voyage = state
            Voyage(self).refresh()
        else:
            self.voyage = None

    @property
    def sortie(self):
        return self._trial_sortie

    def fight(self):
        return trial_fight(self.trial_id)

    def save(self):
        return None


OBJECTIVE_BONUS = 15


def evaluate_trial(boss_id, battle):
    meta = TRIAL_BOSSES[boss_id]
    boss = next((u for u in battle.c.units if getattr(u, "eid", None) == meta["enemy"]), None)
    damage = int(getattr(boss, "trial_damage", 0) or 0) if boss is not None else 0
    if boss is not None and damage == 0 and boss.hp < boss.max_hp:
        damage = max(0, boss.max_hp - boss.hp)
    objectives = 0
    if boss_id == "heart":
        objectives = int(battle.boss_rule_data.get("heart_roots_felled", 0))
    elif boss_id == "spinner":
        objectives = int(battle.boss_rule_data.get("spinner_cocoons", 0))
    bonus = OBJECTIVE_BONUS if boss_id in ("heart", "spinner") else 0
    completed = battle.result == "victory" or (
        bool(meta.get("survival")) and battle.result == "defeat")
    return {
        "victory": battle.result == "victory",
        "completed": completed,
        "turns": battle.turn,
        "damage": damage,
        "objectives": objectives,
        "score": damage + objectives * bonus,
    }


def _score_value(boss_id, result):
    meta = TRIAL_BOSSES[boss_id]
    if meta.get("metric") == "turns":
        return int(result.get("turns", 0))
    return int(result.get(meta.get("metric", "damage"), result.get("damage", 0)))


def _stored_value(boss_id, rec):
    if not rec:
        return None
    if "best_score" in rec:
        return int(rec["best_score"])
    metric = TRIAL_BOSSES[boss_id].get("metric", "damage")
    if metric == "turns":
        return rec.get("best_turns")
    return rec.get("best_damage")


def update_trial_record(records, boss_id, result):
    meta = TRIAL_BOSSES[boss_id]
    rec = dict(records.get(boss_id) or {})
    rec["attempts"] = rec.get("attempts", 0) + 1
    fresh_best = False
    value = _score_value(boss_id, result)
    prev = _stored_value(boss_id, rec)
    if prev is None or value > prev:
        rec["best_score"] = value
        fresh_best = True
    elif "best_score" not in rec:
        rec["best_score"] = prev
    rec["best_damage"] = max(int(rec.get("best_damage", 0)), int(result.get("damage", 0)))
    if result.get("completed", result.get("victory")):
        rec["cleared"] = True
        turns = int(result.get("turns", 0))
        if meta.get("metric") == "turns":
            rec["best_turns"] = rec.get("best_score", turns)
        else:
            old = rec.get("best_turns")
            rec["best_turns"] = turns if old is None else min(old, turns)
    records[boss_id] = rec
    return rec, fresh_best


def record_text(boss_id, rec):
    if not rec:
        return "Рекорда пока нет"
    metric = TRIAL_BOSSES[boss_id].get("metric", "damage")
    value = _stored_value(boss_id, rec)
    if value is None:
        value = 0
    if metric == "turns":
        return f"Лучшее время: {value} ход(ов)"
    if metric == "score":
        return f"Лучший счёт: {value}"
    return f"Лучший урон: {value}"


def medal_text(boss_id, rec):
    if not rec:
        return ""
    value = _stored_value(boss_id, rec)
    if value is None:
        return ""
    gold, silver, bronze = TRIAL_BOSSES[boss_id]["medals"]
    if value >= gold:
        return "Золото"
    if value >= silver:
        return "Серебро"
    if value >= bronze:
        return "Бронза"
    return ""
