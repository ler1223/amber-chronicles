"""Вылазки Эльфа, награды и сохранения Рощи."""
import json
import os
import random
from dataclasses import dataclass, replace
from pathlib import Path

from deck import model as M, save as SV
from deck.floor import make_fight
from . import content as C
from . import pyro_cards as P
from . import merc_cards as MC, hunter_cards as HC
from . import czn_selected as CZN
from .imprints import RUNES, compatible
from .faerie_cards import CARDS as FAERIE_CARDS, TOKENS as FAERIE_TOKENS
from .voyage import Voyage, fresh
from .roster import campaign, NAMES, SIGILS
from .trails import LANDS, TRAILS, SCHOOLS, STARTING_MARKS, FREE, free_plan


SAVE = Path(__file__).resolve().parents[1] / "save" / "elf_grove.json"
ROUTE = (
    ("battle", "Браконьеры"),
    ("battle", "Камыши"),
    ("elite", "Отряд Ржавых"),
    ("battle", "Комариная топь"),
    ("boss", "Трон короля слизней"),
)


@dataclass(frozen=True)
class Sortie:
    name: str
    chapter: str
    route: tuple
    cards: tuple = ()
    seal: str = ""
    enemies: tuple = ()


LEGACY_SORTIES = (
    Sortie("Камышовая тропа", "swamp", ROUTE),
    Sortie("Роща у склепа", "crypt", (
        ("battle", "Зал плача"), ("battle", "Ограда кладбища"), ("elite", "Рыцарский склеп"),
        ("battle", "Галерея гробов"), ("boss", "Склеп аббата")),
        ("e_moon_flower", "e_hunting_vine"), "harvest",
        (("banshee","skeleton"), ("grave_hound","crypt_ghoul"), ("death_knight","skeleton_archer"),
         ("skeleton_archer","grave_hound","crypt_ghoul"), ("crypt_abbot",))),
    Sortie("Пепельная кузня", "forge", (
        ("battle", "Псарня"), ("battle", "Бунт рабов"), ("elite", "Вольный голем"),
        ("battle", "Зал мехов"), ("boss", "Двор надсмотрщика")),
        ("e_bear_guard", "e_deer_guide"), "poise",
        (("ember_hound","hammer_thrower"), ("slag_slave","fire_imp","apprentice"), ("free_golem","fire_imp"),
         ("bellows_keeper","slag_thief","fire_imp"), ("overseer_groh",))),
)


@dataclass(frozen=True)
class Seal:
    name: str
    tag: str
    text: str


SEALS = {
    **{key: Seal(*spec) for key, spec in C.NEW_SEALS.items()},
    "pollen_chain": Seal("Перекрёстное опыление", "plant", "Когда это растение созреет, ближайшее другое растущее растение получит 1 рост. Может запустить следующее созревание."),
    "trail": Seal("Тропа корней", "step", "Раз за ход закончи шаг рядом со своим растением, чтобы вернуть последнюю карту Чар из сброса в руку."),
    "relay": Seal("Звёздная эстафета", "linked", "Перед сбросом первая другая атакующая Связь в руке получает +3 урона до её основного розыгрыша. Бонус сохраняется в сбросе и складывается."),
    "spool": Seal("Обратный стежок", "linked", "Раз за ход после сброса Связи верни из сброса последнюю карту Связи без Тишины."),
    "magnet": Seal("Магнитная печать", "assembly", "При розыгрыше чертежа одна его деталь переходит в руку из сброса или добора, если есть место."),
    "quench": Seal("Закалка росой", "assembly", "До конца боя оружие этого типа, собранное после розыгрыша чертежа, при применении даёт ещё 4 защиты и добирает карту."),
    "bellows": Seal("Живые меха", "fae", "После розыгрыша, если в руке есть деталь оружия, получи 2 феи и 2 защиты. Раз за ход."),
    "harvest": Seal("Лунная жатва", "plant", "Когда посаженное этой картой растение созреет, возьми 1 карту и получи 2 защиты."),
    "poise": Seal("Точный шаг", "step", "Раз за ход после шага возьми 1 карту, если до ближайшего врага ровно 2 клетки."),
    "moon": Seal("Лунный толчок", "spell", "При попадании с расстояния ровно 2 клетки оттолкни цель на 1."),
    "care": Seal("Уход за садом", "step", "После шага дай соседнему растению 1 рост. Если их несколько, выбери одно."),
    "bond": Seal("Корневая нить", "plant", "Когда твоё растение созреет, верни связанную карту в руку из сброса или из сыгранных."),
    "charge": Seal("Свет в ладони", "fae", "Каждая полученная фея даёт этой атаке в руке +1 урона до основного розыгрыша."),
    "dew": Seal("Утренняя роса", "spell", "После основного розыгрыша получи 3 защиты."),
    "stride": Seal("Лесная тропа", "step", "Дальность основного шага +1."),
    "seed": Seal("Первый росток", "plant", "Посаженное этой картой растение начинает с 1 дополнительным ростом."),
    "call": Seal("Лунный вой", "beast", "При розыгрыше призыва получи 2 феи."),
    "thread": Seal("Узел памяти", "linked", "После основного розыгрыша возьми 1 карту."),
    "graft": Seal("Живой сок", "attachment", "После прививки получи 1 энергию."),
    "forge": Seal("Звёздный сплав", "assembly", "При розыгрыше чертежа получи 4 защиты и 1 энергию."),
}
ELF_SEALS = tuple(SEALS)
for _seals, _tag in ((MC.SEALS, "Наёмник"), (HC.SEALS, "Охотница")):
    SEALS.update({key: Seal(name, _tag, text) for key, (_r, name, text) in _seals.items()})
SEALS.update({key: Seal(name, tag, "Раз за ход после основного розыгрыша. " + text)
              for key, (tag, name, text, _) in SIGILS.items()})
SEALS.update({k: Seal(name, "any", text) for k, (_,name,text) in RUNES.items()})
PREFERRED = {"moon": "e_moon_arrow", "care": "e_basic_move", "bond": "e_thorn_seed",
             "charge": "e_moon_arrow", "dew": "e_basic_defense"}
LATE_CARDS = (("e_ariadne_thread", "thread"), ("e_thorn_graft", "graft"), ("e_moon_scythe", "forge"))


def fits(card, key):
    if key in RUNES:
        return compatible(card, key)
    if key in MC.SEALS:
        return MC.fits(card, key)
    if key in HC.SEALS:
        return HC.fits(card, key)
    seal = SEALS[key]
    if seal.tag not in card.tag_ids:
        return False
    main = card.d["main"]
    ops = {op["op"] for op in main["do"]}
    if key in ("double_root", "canopy", "far_sow", "bond", "seed", "harvest", "pollen_chain"):
        return "plant" in ops or card.cid in C.SEED_TYPES
    if key in ("mold", "rivet", "safety", "slip_grip", "living_guard", "magnet", "quench", "forge"):
        return "blueprint" in ops
    if key in ("sewn_silence", "aim_thread"):
        return "damage" in ops and main["target"] in ("enemy", "area") and (key != "sewn_silence" or "quietus" not in card.tag_ids)
    if key in ("moon", "charge"):
        return "damage" in ops and main["target"] == "enemy"
    if key in ("care", "stride", "poise", "trail", "furrows"):
        return main["target"] == "cell_step"
    return True


class Journey:
    def __init__(self, path=SAVE, seed=None, hero="elf"):
        if hero not in NAMES:
            raise ValueError("Недоступный герой")
        self.hero = hero
        self.cycle = self.record = 0
        self.custom = False
        self.voyage = None
        self.path = Path(path) if path is not None else None
        saved = json.loads(self.path.read_text(encoding="utf-8")) if self.path and self.path.exists() else None
        if saved is not None:
            if saved["version"] not in (1, 2, 3):
                raise ValueError("Неизвестная версия сохранения Рощи")
            self.hero = saved["run"]["hero"]
        data = M.load()
        definitions = dict(data["cards"]["cards"])
        for cid, definition in definitions.items():
            if "Связь" in definition.get("tags", ()) or cid in ("e_fallen_leaf", "e_star_ash"):
                definition = dict(definition)
                definition.pop("pair", None)
                definition["rules"] = list(dict.fromkeys((*definition.get("rules", ()), "linked")))
                definition["tags"] = list(dict.fromkeys((*definition.get("tags", ()), "Связь")))
                definitions[cid] = definition
            if "quietus" in M.card_rules(definition):
                reactions = {key: value for key, value in definition.get("reactions", {}).items() if key != "quietus"}
                definitions[cid] = dict(definition, reactions=reactions)
        ash = definitions["e_star_ash"]
        main = dict(ash["main"])
        main["if"] = [{"when": {"k": "fae", "n": 6}, "do": [{"op": "root", "n": 1}]}]
        definitions["e_star_ash"] = dict(ash, main=main)
        definitions.update({cid: dict(definition, ill=[f"card_{cid}", 0.5, C.ART_FOCUS_Y.get(cid, 0.5), 1.0])
                            for cid, definition in C.CARDS.items()})
        definitions.update(CZN.NEUTRAL_CARDS)
        if self.hero == "elf":
            definitions.update(FAERIE_CARDS)
            definitions.update(FAERIE_TOKENS)
            definitions.update(CZN.ELF_CARDS)
            definitions.update(CZN.ELF_TOKENS)
            eclipse = definitions["e_eclipse"]
            main = eclipse["main"]
            definitions["e_eclipse"] = dict(eclipse, cost=2, main=dict(main, do=[
                *main["do"], {"op": "fae", "n": 2}]))
            heroes = dict(data["heroes"]["heroes"])
            heroes["elf"] = dict(heroes["elf"], rewards=[*heroes["elf"]["rewards"], *CZN.ELF_CARDS])
            data = dict(data, heroes=dict(data["heroes"], heroes=heroes))
        if self.hero == "pyro":
            definitions.update(P.CARDS)
            definitions.update(P.HYBRIDS)
            heroes = dict(data["heroes"]["heroes"])
            heroes["pyro"] = dict(heroes["pyro"], starter=list(P.campaign()[0][0].starter),
                                  rewards=list(P.CARDS), rewards_by_variant={}, starter_by_variant={}, passives={},
                                  heat_max=20, keep_excess=True,
                                  rule="4 жара в начале боя, затем +2 за ход. ПКМ — переворот. Жар сохраняется до 20. За каждую единицу выше 8 в конце хода теряешь 2 HP.")
            data = dict(data, heroes=dict(data["heroes"], heroes=heroes))
        if self.hero == "merc":
            definitions.update(MC.CARDS)
            definitions.update(MC.TOKENS)
            heroes = dict(data["heroes"]["heroes"])
            heroes["merc"] = dict(
                heroes["merc"], starter=list(MC.campaign()[0][0].starter), rewards=list(MC.pool_ids()),
                rewards_by_variant={}, starter_by_variant={}, passives={}, basic=dict(MC.BASIC),
                about="Собирай серии из трёх атак, способностей или Сил. Используй Разгон и сталкивай врагов.",
                rule="Серия одного типа сохраняется между ходами. После третьей карты или при смене типа начинай с первой. "
                     "Срабатывают только эффекты карт и печатей. Шаг даёт 1 Разгон к следующему удару, до 5.")
            data = dict(data, heroes=dict(data["heroes"], heroes=heroes))
        if self.hero == "hunter":
            definitions.update(HC.CARDS)
            definitions.update(HC.TOKENS)
            heroes = dict(data["heroes"]["heroes"])
            heroes["hunter"] = dict(
                heroes["hunter"], starter=list(HC.campaign()[0][0].starter), rewards=list(HC.CARDS),
                rewards_by_variant={}, starter_by_variant={}, passives={}, basic=dict(HC.BASIC),
                about="Чередуй цели, ставь мишени и связывай добычу для рикошетов.",
                rule="Первые две смены цели выстрела за ход дают по 1 энергии, первая ещё и карту. "
                     "Рикошет тоже меняет цель. Прицел удваивает следующий дальний выстрел. Стрелы из руки изгоняются в конце хода.")
            data = dict(data, heroes=dict(data["heroes"], heroes=heroes))
        from .menagerie import register
        neutral = [*data["cards"]["neutral"], *CZN.NEUTRAL_IDS]
        self.data = dict(data, cards=dict(data["cards"], cards=definitions, neutral=neutral),
                         enemies=register(data["enemies"]))
        self.seed_override = seed
        self.attempt = 0
        self.phase = "new"
        self.stage = 0
        self.run = None
        self.marks = {}
        self.history = []
        self.level = 1
        self.school = 1
        self.packets = self.packet_open = False
        self.legacy = False
        self.reward_step = "cards"
        self.camp_pending = None
        self.camp_heal = None
        self.camp_kettle = None
        self.branches = {}
        self.build_counts = {}
        self.first_clear = False
        self.shown = {}
        self.free_route = FREE
        self.free_blocks = ()
        self.cleared = set()
        self.chips = []
        self.trial_records = {}
        self.trials_unlocked = False
        if saved is not None:
            self.seed, self.attempt = saved["seed"], saved["attempt"]
            self.stage, self.phase = saved["stage"], saved["phase"]
            if (saved.get("voyage") or {}).get("wild") and saved["run"]["hero"] == "elf":
                from .wild_cards import CARDS
                saved["run"].setdefault("defs", {}).update(CARDS)
            self.run = SV.run_from(self.data, saved["run"])
            self.cycle = saved.get("cycle", 0)
            self.record = saved.get("record", 0)
            self.custom = saved.get("custom", False)
            self.voyage = saved.get("voyage")
            self.marks = {int(uid): seals for uid, seals in saved["marks"].items()}
            self.history = saved["history"]
            self.level = saved.get("level", 1)
            self.cleared = set(saved.get("cleared", [1] if self.phase == "won" else []))
            self.school = saved.get("school", self.level)
            self.packets = saved.get("packets", False)
            self.packet_open = saved.get("packet_open", False)
            self.legacy = saved.get("legacy", saved["version"] < 3)
            self.reward_step = saved.get("reward_step", "cards")
            self.camp_pending = saved.get("camp_pending")
            self.camp_heal = saved.get("camp_heal")
            self.camp_kettle = saved.get("camp_kettle")
            self.branches = saved.get("branches", {})
            self.build_counts = saved.get("build_counts", {})
            self.first_clear = saved.get("first_clear", self.phase == "won")
            self.shown = saved.get("shown", {})
            self.chips = saved.get("chips") or []
            self.trial_records = saved.get("trial_records") or {}
            self.trials_unlocked = bool(saved.get("trials_unlocked", bool(self.chips)))
        self.trails, self.start_marks, self.anchors = campaign(self.hero, self.data)
        if self.level == 4:
            if self.run is not None and len(self.run.route) != len(LANDS):
                by_id = {ch.get("id"): ch for ch in self.data["enemies"].get("chapters", [])}
                self.run.route = [by_id[land.id] for land in LANDS if land.id in by_id]
            self.build_free_route()
        if self.run:
            self.run.hero_name = NAMES[self.hero]

        if self.voyage:
            Voyage(self).refresh()
        elif self.run:
            self.refresh_pyro()

    def refresh_pyro(self):
        """Применить печати героя к картам колоды (для Пиромантки, Наёмника и Охотницы)."""
        if self.run is None or self.voyage:
            return
        if self.hero == "pyro":
            for c in self.run.deck:
                c.base, c._d = self.run.defs[c.cid], None
                P.decorate(c, {m["key"] for m in self.slots(c)})
        elif self.hero in ("merc", "hunter"):
            module = MC if self.hero == "merc" else HC
            for c in self.run.deck:
                if not module.is_card(c.cid):
                    continue
                c.base, c._d = self.run.defs[c.cid], None
                module.decorate(c, {m["key"] for m in self.slots(c)})

    refresh_hero = refresh_pyro

    def hero_seals(self):
        if self.hero == "pyro":
            return tuple(P.SEALS)
        if self.hero == "merc":
            return tuple(MC.SEALS)
        if self.hero == "hunter":
            return tuple(HC.SEALS)
        return ELF_SEALS if self.hero == "elf" else self.schools[0].seals

    @property
    def schools(self):
        return self.trails[:3]

    def native_seals(self):
        pool = self.hero_seals()
        return [k for k in pool if any(fits(c,k) for c in self.run.album)]

    def catalogue(self):
        h = self.data["heroes"]["heroes"][self.hero]
        ids = [*h["basic"].values(), *h["starter"], *h["rewards"], *self.data["cards"]["neutral"]]
        for group in h.get("rewards_by_variant", {}).values():
            ids.extend(group)
        if self.hero == "elf":
            if self.voyage:
                ids.extend(FAERIE_CARDS)
            ids.extend((*C.GARDEN_CARDS, *C.WEAVE_CARDS, *C.FORGE_CARDS, *C.FREE_CARDS))
        pool = [k for k in dict.fromkeys(ids) if self.data["cards"]["cards"][k].get("category") != "token"]
        if self.voyage and self.voyage.get("wild"):
            from .wild_cards import CARDS
            pool.extend(CARDS)
        return pool

    def continue_cycle(self):
        if self.level != 4 or self.phase != "won" or self.legacy:
            raise ValueError("Сначала пройди круг до конца — всех стражей пяти земель")
        self.cycle += 1
        self.seed += 100003
        self.branches = {}
        self.build_free_route()
        self.stage, self.phase = 0, "battle"
        self.run.hp = self.run.max_hp
        self.packet_open = False
        self.camp_pending = self.camp_heal = self.camp_kettle = None
        self.reward_step = "cards"
        self.first_clear = False
        if self.voyage:
            self.phase = "between"
        self.history.append(f"Круг {self.cycle+1}")
        self.save()

    def build_free_route(self):
        blocks = free_plan(self.seed)
        if self.voyage and self.voyage.get("wild"):
            by_land = {block.land.id: block for block in blocks}
            blocks = tuple(by_land[land.id] for land in LANDS)
        self.free_blocks = blocks
        encounters = [e for block in blocks for e in block.encounters]
        for region, name in self.branches.items():
            idx = int(region)
            if not 0 <= idx < len(blocks):
                continue
            chosen = next((e for e in blocks[idx].elites if e[1] == name), None)
            if chosen is not None:
                encounters[idx * 5 + 2] = chosen
        self.free_route = replace(self.trails[-1], encounters=tuple(encounters))

    def branch_options(self):
        if self.level == 4 and self.stage % 5 == 1 and self.phase == "reward":
            blocks = getattr(self, "free_blocks", ())
            idx = self.stage // 5
            if idx < len(blocks):
                return tuple(e[1] for e in blocks[idx].elites)
        return ()

    @property
    def current_land(self):
        """Текущая земля «Большой вылазки» (или None вне её)."""
        if self.level != 4:
            return None
        blocks = getattr(self, "free_blocks", ())
        idx = self.stage // 5
        if 0 <= idx < len(blocks):
            return blocks[idx].land
        return None

    @property
    def unlocked(self):
        return min(max(self.cleared, default=0) + 1, len(TRAILS))

    def level_available(self, level):
        """Большая вылазка открыта сразу; школы 1–3 открываются по очереди."""
        return level == 4 or 1 <= level <= self.unlocked

    @property
    def sortie(self):
        if self.legacy:
            return LEGACY_SORTIES[self.level - 1]
        return self.free_route if self.level == 4 else self.trails[self.level - 1]

    @property
    def chapter(self):
        land = self.current_land
        return land.id if land is not None else self.sortie.chapter

    @property
    def starting_lesson(self):
        return self.sortie if self.packets else self.schools[0 if self.legacy else self.school-1]

    def unlocked_cards(self):
        return [cid for sortie in LEGACY_SORTIES[:self.unlocked] for cid in sortie.cards]

    def save(self):
        if self.path is None:
            return
        payload = dict(version=3, cycle=self.cycle, record=self.record, custom=self.custom, seed=self.seed, attempt=self.attempt, stage=self.stage, phase=self.phase,
                       legacy=self.legacy, reward_step=self.reward_step, school=self.school, packets=self.packets, packet_open=self.packet_open,
                       level=self.level, cleared=sorted(self.cleared),
                       run=SV.run_to(self.run), marks=self.marks, history=self.history, shown=self.shown,
                       camp_pending=self.camp_pending, camp_heal=self.camp_heal, camp_kettle=self.camp_kettle,
                       branches=self.branches,
                       build_counts=self.build_counts, first_clear=self.first_clear,
                       chips=self.chips, trial_records=self.trial_records,
                       trials_unlocked=self.trials_unlocked)
        if self.voyage:
            payload["voyage"] = self.voyage
            payload["run"]["album"] = [SV.card_to(c) for c in self.run.album]
            payload["run"]["defs"].update({cid:d for cid,d in self.run.defs.items() if cid.startswith("__grove_")})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def capture_boss_chip(self):
        """Сохранить чип сборки перед боем с боссом (только колода, без реликвий)."""
        if getattr(self, "trial_id", None) or self.phase != "battle":
            return None
        from .trials import CHIP_SLOTS, build_chip
        chip = build_chip(self)
        if chip is None:
            return None
        previous = next((c for c in self.chips if c.get("id") == chip["id"]), {})
        self.chips = [c for c in self.chips if c.get("id") != chip["id"]]
        if self.hero == "elf":
            chip.update({k: previous[k] for k in ("title", "pinned", "records") if k in previous})
            while len(self.chips) >= CHIP_SLOTS:
                self.chips.remove(next((c for c in self.chips if not c.get("pinned")), self.chips[0]))
        self.chips.append(chip)
        self.chips = self.chips[-CHIP_SLOTS:]
        self.trials_unlocked = True
        return chip

    def start(self, level=1, school=1, starter=None, *, draft=False, wild=False):
        if not self.level_available(level):
            raise ValueError("Эта веха ещё закрыта")
        if school not in (1, 2, 3):
            raise ValueError("Неизвестная стартовая школа")
        if starter is not None:
            allowed = set(self.catalogue())
            if (level != 4 or len(starter) != 10 or not set(starter) <= allowed or
                    any(starter.count(k) > (2 if k in self.data["heroes"]["heroes"][self.hero]["basic"].values() else 1)
                        for k in starter)):
                raise ValueError("Выбери 10 карт героя и нейтральных карт")
        recent = (self.voyage or {}).get("recent_signs", [])
        self.voyage = fresh() if draft and level==4 else None
        if self.voyage and recent:
            self.voyage["recent_signs"] = recent[-6:]
        if wild and self.voyage and self.hero == "elf":
            self.voyage["wild"] = True
        self.custom = starter is not None or bool(self.voyage)
        self.cycle = 0
        self.packets = self.packet_open = level == 4
        self.level, self.school = level, school if level == 4 else level
        self.legacy, self.reward_step = False, "cards"
        self.camp_pending = self.camp_heal = self.camp_kettle = None
        self.branches = {}
        self.build_counts = {}
        self.first_clear = False
        self.seed = self.seed_override if self.seed_override is not None else random.SystemRandom().randrange(2**30)
        if level == 4:
            self.build_free_route()
        self.run = M.Run(data=self.data, seed=self.seed, hero=self.hero, starter=starter or self.sortie.starter,
                         route=[block.land.id for block in self.free_blocks] if level == 4
                         else [self.sortie.chapter])
        self.run.hero_name = NAMES[self.hero]
        self.run.gold = 0
        self.attempt += 1
        self.stage, self.phase = 0, "battle"
        self.marks, self.history, self.shown = {}, [], {}
        if not self.packets:
            cid, key = self.start_marks[self.school-1]
            host = next(c for c in self.run.deck if c.cid == cid)
            self.marks[host.uid] = [{"key": key, "partner": None}]
        if self.voyage:
            if self.voyage.get("wild"):
                from .wild_cards import CARDS
                self.run.defs.update(CARDS)
            Voyage(self).begin()
        else:
            self.refresh_pyro()
            self.save()

    def pool_enemies(self, land_id, kind, name):
        """Враги встречи из данных главы — запасной вариант, если у встречи нет своего состава."""
        region = next((ch for ch in self.run.route if ch.get("id") == land_id), None)
        if region is None:
            return ()
        for floor in region.get("floors", ()):
            for pool in floor.get("pools", {}).get(kind, ()):
                if pool.get("name") == name:
                    return tuple(pool.get("enemies", ()))
        return ()

    def free_stage_enemies(self, stage=None, *, opening=True):
        """Состав врагов этапа «Большой вылазки» без создания боя (для расчёта кривой силы)."""
        stage = self.stage if stage is None else stage
        kind, name, enemies = self.sortie.encounters[stage]
        if kind != "boss" and not (self.voyage or {}).get("wild"):
            from .menagerie import GROUPS, OPENING
            enemies = GROUPS.get(name, enemies)
            if opening and stage == 0 and not self.cycle and kind == "battle":
                enemies = OPENING.get(name, enemies)
        if not enemies:
            blocks = getattr(self, "free_blocks", ())
            idx = stage // 5
            land = blocks[idx].land if 0 <= idx < len(blocks) else None
            if land is not None:
                enemies = self.pool_enemies(land.id, kind, name)
        return tuple(enemies)

    def fight(self):
        kind, name = self.sortie.route[self.stage]
        region = next(ch for ch in self.run.route if ch["id"] == self.chapter)
        floor, pool = next((f,p) for f in region["floors"] for p in f["pools"][kind] if p["name"] == name)
        if self.legacy:
            enemies = self.sortie.enemies[self.stage] if self.sortie.enemies else ()
        elif self.level == 4:
            enemies = self.free_stage_enemies(self.stage)
        else:
            enemies = self.sortie.encounters[self.stage][2]
        if enemies:
            pool = dict(pool,enemies=list(enemies))
        rng = random.Random(self.seed + self.stage * 101)
        return make_fight(dict(floor, pools={kind: [pool]}), kind, rng)

    def complete_battle(self, battle):
        if self.phase != "battle" or battle.result not in ("victory", "defeat"):
            raise ValueError("Бой ещё не завершён")
        battle.finish_into_run()
        for cid, count in getattr(battle, "build_counts", {}).items():
            self.build_counts[cid] = self.build_counts.get(cid, 0) + count
        if battle.result == "defeat":
            self.phase = "lost"
        else:
            self.run.fight += 1
            if self.level == 4:
                self.record = max(self.record, self.run.fight // 5)
            self.phase = "won" if self.stage == len(self.sortie.route)-1 else "reward"
            if self.phase == "won":
                self.first_clear = self.level not in self.cleared
                self.cleared.add(self.level)
            if self.phase == "reward":
                kind = self.sortie.route[self.stage][0]
                heal = self.run.max_hp if kind == "boss" else 16 if kind == "elite" and not self.legacy else 10
                before = self.run.hp
                self.run.hp = min(self.run.max_hp, self.run.hp + heal)
                self.camp_heal = (before, self.run.hp)
                self.camp_pending = None
                self.reward_step = "cards"
            if self.voyage:
                Voyage(self).reward(battle)
        self.save()

    def open_packet(self, school):
        if (not self.packets or self.packet_open or self.phase != "reward"
                or "cards" not in (self.camp_pending or ()) or school not in (1, 2, 3)):
            raise ValueError("Блистер недоступен")
        self.school, self.packet_open = school, True
        self.reward_step = "cards"
        self.save()

    def open_camp(self):
        if self.voyage:
            self.camp_pending = []
            return
        if self.camp_pending is None:
            self.camp_pending = [self.reward_step]
            if self.reward_step == "cards" and self.gives_seal:
                self.camp_pending.append("seals")
        if self.camp_pending and self.reward_step not in self.camp_pending:
            self.reward_step = self.camp_pending[0]

    def leave_camp(self, branch=None):
        if self.voyage and (self.voyage["choices"] or self.voyage["pending"]):
            raise ValueError("Сначала выбери награды")
        if self.phase != "reward":
            raise ValueError("Привал недоступен")
        if branch is not None:
            if branch not in self.branch_options():
                raise ValueError("Этот путь недоступен")
            self.branches[str(self.stage//5)] = branch
            self.build_free_route()
        self.camp_pending = self.camp_heal = self.camp_kettle = None
        self.packet_open = False
        self.stage += 1
        self.phase = "battle"
        self.capture_boss_chip()
        self.save()

    def slots(self, card):
        return self.marks.get(card.uid, [])

    def card_by_uid(self, uid):
        run = self.run
        if run is None:
            return None
        for pool in (getattr(run, "album", ()), getattr(run, "deck", ())):
            found = next((c for c in pool if c.uid == uid), None)
            if found is not None:
                return found
        return None

    def prop_data(self, card):
        voyage = self.voyage or {}
        return (voyage.get("props") or {}).get(str(card.uid), {}) or {}

    def seal_stacks(self, card, key, battle=None):
        """Сколько стаков у печати на карте: постоянные (Ветеран/Пожиратель) или боевые."""
        if card is None:
            return 0
        if key in ("veteran", "devour"):
            props = self.prop_data(card)
            n = int((props.get("stacks") or {}).get(key, 0) or 0)
            if n:
                return n
            legacy = int(props.get("damage", 0) or 0)
            keys = {m.get("key") for m in self.slots(card)}
            if legacy and key in keys and (keys & {"veteran", "devour", "memory"}) <= {key}:
                return legacy if key == "veteran" else legacy // 2
            return 0
        if battle is None:
            return 0
        if key == "catalyst":
            return int((getattr(battle, "stack", None) or {}).get(card.uid, 0) or 0)
        if key == "sprouting":
            return min(3, int((getattr(battle, "ages", None) or {}).get(card.uid, 0) or 0))
        if key == "eternal":
            return int((getattr(battle, "kept", None) or {}).get(card.uid, 0) or 0)
        if key == "charge":
            return int((getattr(battle, "held_light", None) or {}).get(card.uid, 0) or 0)
        return 0

    def replaceable_slots(self, card, key):
        marks = self.slots(card)
        needs_silence = ("quietus" not in card.tag_ids and
                         (key == "mute_knot" or any(m["key"] == "mute_knot" for m in marks)))
        return [i for i, mark in enumerate(marks) if mark["key"] != "sewn_silence" or not needs_silence]

    def hosts(self, key, *, double=False):
        cards = [c for c in self.run.deck if (fits(c, key) or
                 (key == "mute_knot" and any(s["key"] == "sewn_silence" for s in self.slots(c))))
                 and all(s["key"] != key for s in self.slots(c))
                 and (not self.slots(c) or self.adds_slot(c) or self.replaceable_slots(c, key))
                 and (key != "mute_knot" or any(other is not c and "linked" in M.card_rules(other.d) for other in self.run.deck))
                 and (not double or len(self.slots(c)) == 1)]
        return sorted(cards, key=lambda c: c.cid != PREFERRED.get(key))

    def offers(self):
        if self.legacy:
            return self.legacy_offers()
        rng = random.Random(self.seed + 197 * self.stage + 37 * self.level)
        picks = []
        owned = {c.cid for c in self.run.deck}

        def deal(candidates, count=1):
            eligible = [k for k in candidates if k not in picks]
            rng.shuffle(eligible)
            # При равной частоте сначала предлагаем то, чего ещё нет в колоде.
            eligible.sort(key=lambda k: (self.shown.get(self.reward_step + "/" + k, 0),
                                         self.reward_step == "cards" and k in owned))
            picks.extend(eligible[:count])

        if self.reward_step == "cards":
            pool = self.card_pool()
            school = self.schools[self.school-1]
            core = [k for k in school.cards if k in pool]
            if self.packets and self.stage == 0:
                anchor = self.anchors[self.school-1]
                deal([anchor] if anchor in core else [])
            elif self.stage == 0 and self.hero == "pyro" and "gp_sun" in pool:
                deal(["gp_sun"])
            elif self.stage == 0 and self.hero == "elf":
                new = (C.GARDEN_CARDS, C.WEAVE_CARDS, C.FORGE_CARDS, C.FREE_CARDS)[self.level-1]
                deal([k for k in new if k in pool])
            deal(core, 2-len(picks))
            neutral = self.data["cards"]["neutral"] if self.level == 4 else school.neutral
            if self.level == 4:
                support = [k for k in pool if k not in core and k not in neutral]
            else:
                support = school.support
            deal([k for k in support if k in pool])
            deal([k for k in neutral if k in pool])
            deal(pool, 4-len(picks))
            return picks + ["skip"]
        keys = self.hero_seals() if self.level == 4 else self.sortie.seals
        options = [k for k in keys if self.hosts(k)]
        if self.level < 4 and not any(kind == "elite" for kind, _ in self.sortie.route[:self.stage+1]):
            options = [k for k in options if k not in ("double_root", "sewn_silence", "mold")]
        if self.stage == 0 and self.level < 4 and self.hero == "elf":
            family = ("plant", "linked", "assembly")[self.level-1]
            deal([k for k in options if SEALS[k].tag == family])
        elif self.sortie.route[self.stage][0] == "elite":
            branch = self.branches.get(str(self.stage//5)) if self.level == 4 else None
            if branch:
                land = self.current_land
                names = tuple(e[1] for e in self.free_blocks[self.stage // 5].elites) if land else ()
                idx = names.index(branch) if branch in names else 0
                fams = land.seal_families if land else ("plant",)
                family = fams[idx] if idx < len(fams) else fams[0]
                deal([k for k in options if SEALS[k].tag == family])
            deal([k for k in options if k in C.NEW_SEALS])
        deal(options, 3-len(picks))
        if self.sortie.route[self.stage][0] != "battle" and self.relic_pool():
            picks.append("relic")
        return picks + ["skip"]

    def card_pool(self):
        if self.legacy:
            ids = self.sortie.cards
        elif self.level == 4:
            ids = [*self.run.hero["starter"], *self.run.hero["rewards"], *self.run.blister_pool()]
            if self.hero == "elf":
                ids.extend((*C.GARDEN_CARDS, *C.WEAVE_CARDS, *C.FORGE_CARDS, *C.FREE_CARDS))
        else:
            ids = (*self.sortie.cards, *self.sortie.support, *self.sortie.neutral)
        owned = {c.cid for c in self.run.deck}
        return [cid for cid in dict.fromkeys(ids) if not M.deck_limit_reached(cid, self.run.defs, owned)]

    def is_seal_offer(self, key):
        return key in SEALS and (self.legacy or self.reward_step == "seals")

    @property
    def gives_seal(self):
        return self.stage % 2 == 0 or self.sortie.route[self.stage][0] != "battle"

    def adds_slot(self, card):
        if self.legacy:
            return self.stage == 2
        return self.sortie.route[self.stage][0] in ("elite", "boss") and len(self.slots(card)) == 1

    def legacy_offers(self):
        seals = [s.seal for s in reversed(LEGACY_SORTIES[:self.unlocked]) if s.seal]
        if self.stage == 0:
            if self.attempt == 1:
                return ["moon", "care"]
            picks = random.Random(self.seed + self.attempt).sample(["moon", "care", "charge", "seed"], 2)
            return picks + seals
        if self.stage == 1:
            previous = next(iter(self.marks.values()))[0]["key"]
            return ["wolf", "bond" if previous in ("care", "seed", "harvest") else "charge" if previous == "moon" else "moon",
                    *self.unlocked_cards()]
        if self.stage == 2:
            keys = [k for k in (*seals, "charge", "seed", "stride", "dew", "moon", "care", "bond")
                    if self.hosts(k, double=True)]
            return keys[:2] + ["relic"]
        if self.stage == 3:
            return [cid for cid, _ in LATE_CARDS] + (["call"] if self.hosts("call") else []) + ["relic"]
        return []

    def relic_pool(self):
        pool = ("spin_top", "fan", "pocketwatch", "horn_cleat")
        owned = {r["id"] for r in self.run.relics}
        return [k for k in pool if k not in owned]

    def relic(self):
        key = random.Random(self.seed + self.stage).choice(self.relic_pool())
        return dict(self.run.data["relics"]["relics"][key], id=key)

    def linked_to(self, card):
        return [c for c in (self.run.album if self.voyage else self.run.deck) if c is not card
                and any(s["partner"] == card.uid for s in self.slots(c))]

    def accept(self, key, host=None, partner=None, replace=0, outgoing=None, rebind=None):
        offered = self.offers() if self.phase == "reward" else []
        if key not in offered:
            raise ValueError("Награда недоступна")
        if key == "skip":
            label = None
        elif self.is_seal_offer(key):
            if host not in self.hosts(key, double=self.legacy and self.stage == 2):
                raise ValueError("Несовместимая карта")
            double = self.adds_slot(host)
            if self.slots(host) and not double and replace not in self.replaceable_slots(host, key):
                raise ValueError("Эту печать нельзя заменить")
            if key in C.PARTNER_SEALS and (partner is host or partner not in self.run.deck):
                raise ValueError("Выберите другую карту")
            if key == "mute_knot" and "linked" not in M.card_rules(partner.d):
                raise ValueError("Партнёру нужна Связь")
            entry = {"key": key, "partner": partner.uid if partner else None}
            slots = self.marks.setdefault(host.uid, [])
            if slots and not double:
                slots[replace] = entry
            else:
                slots.append(entry)
            label = f"{host.name} · {SEALS[key].name}"
            self.refresh_pyro()
        elif key == "relic":
            relic = self.relic()
            self.run.relics.append(relic)
            label = relic["name"]
        else:
            cid = "e_moon_wolf" if key == "wolf" else key
            card = M.Card(cid, self.run.defs)
            changes = {}
            if outgoing is not None:
                if (self.legacy and self.stage != 3) or outgoing not in self.run.deck:
                    raise ValueError("Эту карту нельзя отдать")
                for source in self.linked_to(outgoing):
                    target_uid = (rebind or {}).get(source.uid)
                    target = card if target_uid == "new" else next(
                        (c for c in self.run.deck if c.uid == target_uid or c is target_uid), None)
                    if target in (outgoing, source) or (target is not card and target not in self.run.deck):
                        raise ValueError("Нужен новый партнёр для связанной карты")
                    if self.needs_linked_partner(source, outgoing) and "linked" not in M.card_rules(target.d):
                        raise ValueError("Партнёру нужна Связь")
                    changes[source] = target
            if not self.run.take(card):
                raise ValueError("Эта карта уже в колоде")
            if outgoing:
                self.run.deck.remove(outgoing)
                self.run.album.remove(outgoing)
                self.marks.pop(outgoing.uid, None)
                for source, target in changes.items():
                    for mark in self.slots(source):
                        if mark["partner"] == outgoing.uid:
                            mark["partner"] = target.uid
            label = card.name
            stamp = dict(LATE_CARDS).get(cid) if self.legacy else None
            if stamp:
                self.marks[card.uid] = [{"key": stamp, "partner": None}]
        if label:
            self.history.append(label)
        if not self.legacy:
            for item in offered:
                if item not in ("skip", "relic"):
                    record = self.reward_step + "/" + item
                    self.shown[record] = self.shown.get(record, 0) + 1
        if self.camp_pending is not None:
            self.camp_pending.remove(self.reward_step)
            self.open_camp()
        elif not self.legacy and self.reward_step == "cards" and self.gives_seal:
            self.reward_step = "seals"
        else:
            self.packet_open = False
            self.stage += 1
            self.phase = "battle"
            self.capture_boss_chip()
        if self.voyage:
            Voyage(self).refresh()
        self.save()

    def card_label(self, card):
        copies = [c for c in self.run.album if c.cid == card.cid]
        if card not in copies:
            return card.name
        return f"{card.name} · {copies.index(card)+1}/{len(copies)}" if len(copies) > 1 else card.name

    def needs_linked_partner(self, card, partner):
        return any(mark["key"] == "mute_knot" and mark["partner"] == partner.uid for mark in self.slots(card))
