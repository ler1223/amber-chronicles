"""Стражи-испытания Рощи: сохранённые сборки-«чипы» и три босса-проверки."""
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
        "about": "Страж-испытание темпа. Песочные часы тикают от каждой карты и конца хода.",
    },
    "trial_heart": {
        "name": "Сердце чащи", "sprite": "kvaks", "hp": 170, "speed": 2,
        "boss": True,
        "cycle": [
            dict(kind="melee", name="Пульс", dmg=8),
            dict(kind="zone", name="Удар корней", dmg=8, shape="row"),
            dict(kind="block", name="Смолистая кора", n=10),
        ],
        "about": "Страж-испытание приоритета целей. Пока живы корни-якоря, Сердце почти не уязвимо.",
    },
    "trial_root": {
        "name": "Корень-якорь", "sprite": "thorn_beast", "hp": 24, "speed": 0,
        "boss": False, "elite": False,
        "cycle": [dict(kind="block", name="Сдерживает", n=2)],
        "about": "Корень-якорь держит Сердце закрытым. Уничтожь все три, чтобы открыть окно.",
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
        "about": "Страж-испытание скейлинга. Двенадцать ходов, счёт — нанесённый ему урон.",
    },
}

TRIAL_BOSSES = {
    "clock": {
        "id": "clock",
        "title": "Часовой",
        "enemy": "trial_clock",
        "tag": "Vanguard · темп",
        "about": "Песочные часы: карта и конец хода тратят песчинки. На нуле — «Бой часов»: "
                 "сильный удар и сброс до 8. Проверяет быстрые и дешёвые сборки.",
    },
    "heart": {
        "id": "heart",
        "title": "Сердце с якорями",
        "enemy": "trial_heart",
        "tag": "Фазы · приоритет целей",
        "about": "Три корня-якоря прикрывают Сердце: пока они живы, оно получает лишь четверть "
                 "урона. Сбей все корни, чтобы оглушить Сердце и ударить в полную силу.",
    },
    "endless": {
        "id": "endless",
        "title": "Бесконечный страж",
        "enemy": "trial_endless",
        "tag": "Rearguard · скейлинг",
        "about": "Испытание на 12 ходов: страж крепнет каждый второй ход, а результат — "
                 "нанесённый ему урон. Проверяет долгий скейлинг сборки.",
    },
}
TRIAL_ORDER = ("clock", "heart", "endless")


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


def evaluate_trial(boss_id, battle):
    meta = TRIAL_BOSSES[boss_id]
    boss = next((u for u in battle.c.units if getattr(u, "eid", None) == meta["enemy"]), None)
    damage = max(0, boss.max_hp - boss.hp) if boss is not None else 0
    return {
        "victory": battle.result == "victory",
        "turns": battle.turn,
        "damage": damage,
    }


def update_trial_record(records, boss_id, result):
    rec = dict(records.get(boss_id) or {})
    rec["attempts"] = rec.get("attempts", 0) + 1
    fresh_best = False
    if boss_id == "endless":
        if result["damage"] > rec.get("best_damage", 0):
            rec["best_damage"] = result["damage"]
            fresh_best = True
        if result["victory"]:
            rec["cleared"] = True
    elif result["victory"]:
        rec["cleared"] = True
        prev = rec.get("best_turns")
        if prev is None or result["turns"] < prev:
            rec["best_turns"] = result["turns"]
            fresh_best = True
        rec["best_damage"] = max(rec.get("best_damage", 0), result["damage"])
    records[boss_id] = rec
    return rec, fresh_best


def record_text(boss_id, rec):
    if not rec:
        return "Рекорда пока нет"
    if boss_id == "endless":
        return f"Лучший урон: {rec.get('best_damage', 0)}"
    if rec.get("cleared"):
        return f"Лучшее время: {rec.get('best_turns')} ход(ов)"
    return "Пока не пройден"


def medal_text(boss_id, rec):
    if not rec:
        return ""
    if boss_id == "endless":
        damage = int(rec.get("best_damage", 0))
        if damage >= 300:
            return "Золото"
        if damage >= 200:
            return "Серебро"
        if damage >= 100:
            return "Бронза"
        return ""
    if not rec.get("cleared"):
        return ""
    turns = rec.get("best_turns")
    if turns is None:
        return ""
    gold, silver = {"clock": (8, 11), "heart": (10, 14)}.get(boss_id, (10, 14))
    if turns <= gold:
        return "Золото"
    if turns <= silver:
        return "Серебро"
    return "Бронза"
