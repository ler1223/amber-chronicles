"""Короткий забег «Спуска»: 5 боёв, сборка с нуля, среда и честный страж.

Формат пилота:
- выбор одной из трёх стартовых идей (3 карты + 5 базовых карт героя = 8 карт);
- 3 обычные встречи из разных семейств, 1 из 2 элит, 1 из 2 стражей;
- после каждого из первых четырёх боёв — выбор одной из трёх карт;
- следующий враг и финальный страж видны до награды;
- между боями герой восстанавливает часть здоровья; забег не пишется в сохранение.
"""
from copy import deepcopy
from types import SimpleNamespace
import random

from deck import model as M
from .puzzle import HERO_BUCKETS, basic_deck_ids, puzzle_offers
from .run import Journey


SHORT_HEAL_PCT = 0.32
SHORT_HP_TUNE = 0.60
SHORT_DMG_TUNE = 0.74

# Стартовые идеи: три карты из одной корзины + пять базовых карт героя.
SHORT_IDEAS = {
    "elf": (
        {"key": "fae", "name": "Феи и порог", "desc": "Копи фей и разгоняй порог 6: чары бьют сильнее, а растения и звери быстрее зреют.",
         "cards": ("e_call_fae", "e_firefly", "e_moon_arrow")},
        {"key": "garden", "name": "Сад и звери", "desc": "Посади терновник, призови сову и волка: поле и звери становятся твоими союзниками.",
         "cards": ("e_thorn_seed", "e_owl_herald", "e_moon_wolf")},
        {"key": "weave", "name": "Связь и приёмы", "desc": "Связь сбрасывает другие Связи, Тишина разыгрывает их бесплатно; добавляй контроль и толчки.",
         "cards": ("e_twin_stars", "e_ariadne_thread", "g_seam")},
    ),
    "pyro": (
        {"key": "fire", "name": "Жар и поджог", "desc": "Раздувай жар, поджигай врагов и камыши: горение и взрывы решают бой.",
         "cards": ("p_lance", "p_ember", "p_kindle")},
        {"key": "ward", "name": "Пламя и защита", "desc": "Держи жар под контролем: огненная стена, доспех и дыхание феникса дают защиту.",
         "cards": ("p_wall", "p_flame_armor", "p_breath")},
        {"key": "rhythm", "name": "Ритм и приёмы", "desc": "Играй ритм-карты и ритуалы: чем точнее порядок, тем сильнее следующий удар.",
         "cards": ("p_czn_soulfire", "p_rh_pickup", "p_rh_tremolo")},
    ),
    "merc": (
        {"key": "assault", "name": "Натиск и удары", "desc": "Подходи и бей: рывки и выпады держат врага в напряжении, а толчок усиливает удар.",
         "cards": ("lunge", "lunge_rush", "m_hit_back")},
        {"key": "push", "name": "Толчки и стены", "desc": "Толкай врагов в стены, друг в друга и в опасную среду: столкновения бьют по обоим.",
         "cards": ("shield_ram", "hook", "m_wallbash")},
        {"key": "guard", "name": "Оборона и добор", "desc": "Копи защиту, контратакуй и добирай карты: выгодно меняй щит на удар телом.",
         "cards": ("brace", "m_bastion", "m_rally")},
    ),
    "hunter": (
        {"key": "shots", "name": "Выстрелы", "desc": "Держи дистанцию и стреляй: метки и прицелы превращают дальние атаки в точный залп.",
         "cards": ("h_shoot_roll", "h_aimed", "h_marking")},
        {"key": "traps", "name": "Ловушки и движение", "desc": "Ставь капканы, сковывай корнями и отталкивай врага пинком: среда работает на тебя.",
         "cards": ("h_trap", "h_pin", "h_kick")},
        {"key": "utility", "name": "Приёмы и укрытие", "desc": "Сосредоточься, спрячься в зарослях и лечись травами: гибкий бой без лишнего риска.",
         "cards": ("h_focus", "h_brush", "h_herbs")},
    ),
}

# Встречи короткого забега. Все враги — из обычного болотного бестиария;
# среда задаётся фичами (2–3 на обычный бой, 3–4 на стража).
SHORT_NODES = {
    "fire_nest": {
        "key": "fire_nest", "title": "Огненное гнездо", "kind": "battle",
        "family": "Линии и налёты", "map": "nest", "hero": (1, 4),
        "enemies": [("beetle", (8, 2)), ("thorn_boar", (8, 3)), ("slime_small", (9, 5))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (1, 2), (2, 2), (3, 2), (3, 3), (4, 3), (1, 5), (2, 5), (3, 5)]},
            {"kind": "prop", "object": "barrel_oil", "cells": [(5, 4)]},
            {"kind": "prop", "object": "barrel_powder", "cells": [(7, 3)]},
        ],
        "env_short": "камыши · бочка с маслом · бочка с порохом",
        "hint": "Жук оставляет огонь, кабан таранит по линии. Камыши скрывают от выстрелов, но вспыхивают; бочки взрываются от огня и толчка.",
        "scale": (0.66, 0.84),
    },
    "poachers": {
        "key": "poachers", "title": "Браконьеры", "kind": "battle",
        "family": "Линии и налёты", "map": "reeds", "hero": (1, 2),
        "enemies": [("poacher", (8, 1)), ("poacher", (8, 4))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (2, 0), (3, 0), (2, 1), (4, 4), (5, 4), (3, 5), (4, 5)]},
            {"kind": "prop", "object": "boulder", "cells": [(5, 2)]},
            {"kind": "prop", "object": "barrel_powder", "cells": [(5, 3)]},
        ],
        "env_short": "камыши · валун · бочка с порохом",
        "hint": "Браконьеры бьют по ряду и прячутся в тумане. Выжги камыши или подтолкни врага к бочке; валун закрывает линию огня.",
        "scale": (0.68, 0.84),
    },
    "croc_ford": {
        "key": "croc_ford", "title": "Крокодилий брод", "kind": "battle",
        "family": "Линии и налёты", "map": "ex_croc_ford", "hero": (1, 4),
        "enemies": [("bog_croc", (7, 2)), ("mosquito_swarm", (8, 1)), ("mosquito_swarm", (8, 4))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (6, 1), (7, 1), (1, 3), (1, 5), (2, 5), (7, 5), (8, 5)]},
            {"kind": "prop", "object": "barrel_oil", "cells": [(8, 3)]},
            {"kind": "prop", "object": "boulder", "cells": [(6, 5)]},
        ],
        "env_short": "вода · камыши · бочка с маслом · валун",
        "hint": "Крокодил бросается из воды по прямой, комары быстро кусают. Мокрый враг не горит; в воде хорошо сталкивать и топить.",
        "scale": (0.68, 0.84),
    },
    "spore_grove": {
        "key": "spore_grove", "title": "Грибная роща", "kind": "battle",
        "family": "Топь и споры", "map": "ex_spore_grove", "hero": (1, 3),
        "enemies": [("spore_shroom", (7, 1)), ("spore_shroom", (8, 4)), ("frog_shaman", (8, 1))],
        "features": [
            {"kind": "poison", "cells": [(4, 2), (5, 2), (4, 3), (5, 3)]},
            {"kind": "reeds", "cells": [(1, 1), (2, 1), (6, 4), (7, 0), (8, 0), (8, 5), (9, 5)]},
            {"kind": "prop", "object": "boulder", "cells": [(5, 4)]},
        ],
        "env_short": "ядовитые лужи · камыши · валун",
        "hint": "Споровики оставляют яд и взрываются спорами, шаман лечит. Замани их в ядовитую лужу или подожги камыши рядом.",
        "scale": (0.66, 0.84),
    },
    "mosquito_bog": {
        "key": "mosquito_bog", "title": "Комариная топь", "kind": "battle",
        "family": "Топь и споры", "map": "ex_mosquito_bog", "hero": (1, 5),
        "enemies": [("mosquito_swarm", (8, 1)), ("slime", (8, 2)), ("spore_shroom", (9, 0))],
        "features": [
            {"kind": "fog", "cells": [(5, 1), (6, 1), (5, 2), (6, 2)]},
            {"kind": "reeds", "cells": [(1, 1), (2, 1), (1, 2), (1, 3), (5, 5), (6, 5), (7, 5), (8, 5)]},
            {"kind": "prop", "object": "barrel_oil", "cells": [(6, 4)]},
        ],
        "env_short": "туман · камыши · бочка с маслом",
        "hint": "В тумане выстрелы по стоящему в нём бьют вполсилы. Бочка с маслом вспыхивает; комариный рой лучше бить областью.",
        "scale": (0.68, 0.84),
    },
    "toxic_marsh": {
        "key": "toxic_marsh", "title": "Ядовитая топь", "kind": "battle",
        "family": "Топь и споры", "map": "ex_toxic_marsh", "hero": (1, 4),
        "enemies": [("toxic_slime", (8, 1)), ("spore_shroom", (8, 4)), ("will_wisp", (9, 2))],
        "features": [
            {"kind": "poison", "cells": [(5, 2), (5, 3), (4, 3)]},
            {"kind": "reeds", "cells": [(1, 1), (2, 1), (3, 1), (1, 2), (1, 3), (7, 5), (8, 5), (9, 5)]},
            {"kind": "prop", "object": "barrel_powder", "cells": [(5, 1)]},
        ],
        "env_short": "ядовитые лужи · камыши · бочка с порохом",
        "hint": "Яд наступает в начале хода и не тратит защиту. Огонёк взрывается при смерти — отойди; столкни слизня в лужу или к бочке.",
        "scale": (0.66, 0.84),
    },
    "reed_watch": {
        "key": "reed_watch", "title": "Камышовый дозор", "kind": "battle",
        "family": "Строй и поддержка", "map": "reeds", "hero": (1, 5),
        "enemies": [("reed_militia", (7, 1)), ("reed_militia", (8, 3)), ("frog_shaman", (9, 0))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (2, 1), (1, 2), (5, 2), (4, 3), (5, 3)]},
            {"kind": "prop", "object": "boulder", "cells": [(4, 4)]},
            {"kind": "prop", "object": "barrel_oil", "cells": [(5, 4)]},
        ],
        "env_short": "камыши · валун · бочка с маслом",
        "hint": "Ополченцы дают соседям защиту, шаман лечит раненых. Убей поддержку первой или разорви строй толчком и взрывом.",
        "scale": (0.68, 0.84),
    },
    "rivals_patrol": {
        "key": "rivals_patrol", "title": "Ржавый дозор", "kind": "battle",
        "family": "Строй и поддержка", "map": "ex_rivals", "hero": (1, 4),
        "enemies": [("rust_merc", (7, 1)), ("rust_merc", (8, 3)), ("reed_militia", (8, 5))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (2, 1), (1, 2), (5, 2), (5, 3), (7, 4), (8, 4)]},
            {"kind": "prop", "object": "barrel_oil", "cells": [(5, 4)]},
            {"kind": "prop", "object": "barrel_powder", "cells": [(6, 4)]},
        ],
        "env_short": "камыши · бочки с маслом и порохом",
        "hint": "Наёмники прикрываются щитом, ополченец усиливает строй. Столкни их друг с другом или подожги бочки — взрыв задевает всех.",
        "scale": (0.66, 0.84),
    },
    "horror_lair": {
        "key": "horror_lair", "title": "Логово ужаса", "kind": "elite",
        "family": "Элита", "map": "ex_horror_den", "hero": (1, 3),
        "enemies": [("bog_horror", (8, 2)), ("beetle", (7, 4))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (1, 2), (1, 4), (2, 4), (8, 0), (9, 0), (8, 5), (9, 5)]},
            {"kind": "prop", "object": "barrel_powder", "cells": [(8, 3)]},
            {"kind": "prop", "object": "boulder", "cells": [(5, 5)]},
        ],
        "env_short": "вода · камыши · бочка с порохом · валун",
        "hint": "Ужас бьёт размахом вокруг себя — и задевает своих. Замани жука к бочке, уйди из воды и не стой рядом с ужасом.",
        "scale": (0.70, 0.86),
    },
    "rivals_elite": {
        "key": "rivals_elite", "title": "Отряд Ржавых", "kind": "elite",
        "family": "Элита", "map": "ex_rivals", "hero": (1, 4),
        "enemies": [("rust_captain", (8, 1)), ("rust_merc", (8, 3))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (2, 1), (1, 2), (5, 2), (5, 3), (6, 5), (7, 5)]},
            {"kind": "prop", "object": "barrel_oil", "cells": [(6, 4)]},
            {"kind": "prop", "object": "barrel_powder", "cells": [(7, 4)]},
            {"kind": "prop", "object": "boulder", "cells": [(6, 0)]},
        ],
        "env_short": "вода · камыши · бочки · валун",
        "hint": "Капитан приказывает и прикрывает строй, наёмник рубит вплотную. Разбей щит толчком, столкни к бочке и не дай капитану собрать отряд.",
        "scale": (0.70, 0.86),
    },
    "slime_throne": {
        "key": "slime_throne", "title": "Трон короля слизней", "kind": "boss",
        "family": "Страж", "map": "slime_court", "hero": (1, 3),
        "enemies": [("slime_king", (10, 3)), ("slime_small", (9, 1))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (2, 1), (1, 2), (1, 5), (2, 6), (1, 6)]},
            {"kind": "prop", "object": "barrel_oil", "cells": [(9, 5)]},
            {"kind": "prop", "object": "barrel_powder", "cells": [(10, 5)]},
            {"kind": "prop", "object": "boulder", "cells": [(8, 3)]},
        ],
        "env_short": "вода · камыши · бочки · валун",
        "hint": "Король распадается на половины при 50% HP и зовёт слизней. Волна слизи задевает и своих: замани половины под удар, топи в воде и взрывай бочки.",
        "scale": (0.62, 0.82),
    },
    "toad_court": {
        "key": "toad_court", "title": "Двор Королевы жаб", "kind": "boss",
        "family": "Страж", "map": "ex_toad_court", "hero": (1, 3),
        "enemies": [("toad_queen", (10, 3)), ("toad_guard", (8, 3))],
        "features": [
            {"kind": "reeds", "cells": [(1, 1), (2, 1), (1, 2), (1, 5), (2, 5), (1, 6)]},
            {"kind": "fog", "cells": [(6, 1), (7, 1), (6, 2), (7, 2)]},
            {"kind": "prop", "object": "barrel_oil", "cells": [(9, 4)]},
            {"kind": "prop", "object": "boulder", "cells": [(6, 4)]},
        ],
        "env_short": "вода · камыши · туман · бочка с маслом · валун",
        "hint": "Королева лечит свиту, запрещает тип карт и в гневе бьёт потопом. Прячься в тумане от выстрелов, вымани гнев под бочку и не стой кучно.",
        "scale": (0.58, 0.80),
    },
}

SHORT_FAMILIES = (
    ("fire_nest", "poachers", "croc_ford"),
    ("spore_grove", "mosquito_bog", "toxic_marsh"),
    ("reed_watch", "rivals_patrol"),
)
SHORT_ELITES = ("horror_lair", "rivals_elite")
SHORT_BOSSES = ("slime_throne", "toad_court")

# Роли/тактики для существ, которым их ещё не проставили в общем JSON,
# и дружественный огонь зон для короткого забега (не меняет обычные режимы).
SHORT_ENEMY_PATCH = {
    "spore_shroom": {"role_name": "Контролёр"},
    "bog_croc": {"role_name": "Громила", "tactic": "Бросок из воды",
                 "about": "Крокодил. Бросается из воды по прямой, затем бьёт челюстями. Мокрый враг не горит; уводи линию рывка в стену или в бочку."},
}
SHORT_FRIENDLY_MOVES = {
    "bog_horror": {"Размах"},
    "poacher": {"Залп вдоль ряда"},
    "slime_king": {"Волна слизи", "Тяжёлая волна"},
    "toad_queen": {"Королевская волна", "Потоп"},
}
SHORT_MOVE_PATCH = {
    "spore_shroom": {"Облако спор": {"hazard": "poison"}},
}


def apply_short_enemy_patches(enemies):
    """Копии описаний врагов для короткого забега: роли, friendly_fire, зоны-покрытия."""
    out = dict(enemies)
    for eid in set(SHORT_ENEMY_PATCH) | set(SHORT_FRIENDLY_MOVES) | set(SHORT_MOVE_PATCH):
        if eid not in enemies:
            continue
        d = deepcopy(enemies[eid])
        d.update(SHORT_ENEMY_PATCH.get(eid, {}))
        if eid in SHORT_FRIENDLY_MOVES:
            for m in d.get("cycle", ()):
                if m.get("name") in SHORT_FRIENDLY_MOVES[eid]:
                    m["friendly_fire"] = True
            for ph in d.get("phases", ()):
                for m in ph.get("cycle", ()):
                    if m.get("name") in SHORT_FRIENDLY_MOVES[eid]:
                        m["friendly_fire"] = True
        if eid in SHORT_MOVE_PATCH:
            for m in d.get("cycle", ()):
                if m.get("name") in SHORT_MOVE_PATCH[eid]:
                    m.update(SHORT_MOVE_PATCH[eid][m["name"]])
        out[eid] = d
    return out


def short_plan(seed):
    """Пять боёв: три разных семейства, одна элита и один страж."""
    rng = random.Random((int(seed) * 2654435761 + 97) & 0x7fffffff)
    regular = [SHORT_NODES[rng.choice(family)] for family in SHORT_FAMILIES]
    rng.shuffle(regular)
    plan = tuple(deepcopy(node) for node in (
        *regular,
        SHORT_NODES[rng.choice(SHORT_ELITES)],
        SHORT_NODES[rng.choice(SHORT_BOSSES)],
    ))
    variants = {
        "rivals_patrol": ("powder_rat", "Подрывник ставит бомбы. Шагни на бомбу для толчка, ударь для взрыва."),
        "poachers": ("mist_keeper", "Пастух двигает туман. Выйди из полосы и получи +4 к удару."),
        "reed_watch": ("curse_scribe", "Сыграй карту с чернилами третьей для повтора. Не оставляй её в руке."),
        "toxic_marsh": ("mana_tick", "Пятый дополнительный добор взрывает паразита. Подведи к нему других врагов."),
    }
    for node in plan:
        if node["key"] in variants:
            eid, node["hint"] = variants[node["key"]]
            node["enemies"][1] = (eid, node["enemies"][1][1])
    return plan


def short_ideas(hero):
    return SHORT_IDEAS.get(hero, SHORT_IDEAS["elf"])


def short_offers(seed, hero):
    """Четыре награды из тех же трёх корзин, что и загадка (детерминированно)."""
    return puzzle_offers(seed, hero)[:4]


class ShortJourney(Journey):
    """Временный забег на 5 боёв: без записи в сохранение, без наград в основной поход."""

    def __init__(self, hero, seed):
        hero = hero if hero in HERO_BUCKETS else "elf"
        super().__init__(None, seed=seed, hero=hero)
        self.short = True
        self.short_seed = int(seed)
        self.short_hero = hero
        self.short_route = short_plan(seed)
        self.short_stage = 0
        self.short_idea = None
        self.short_deck_ids = ()
        self.short_rewards = []
        self.short_hp = None
        self.short_totals = {"wins": 0, "turns": 0, "damage": 0, "taken": 0, "played": 0, "healed": 0}
        self.short_last = None
        self.puzzle = False
        self.path = None
        self.seed = int(seed)
        self.attempt = 1
        self.level, self.school, self.cycle, self.stage = 1, 1, 0, 0
        self.phase = "start"
        self.custom = True
        self.legacy = False
        self.packets = self.packet_open = False
        self.camp_pending = self.camp_heal = self.camp_kettle = None
        self.reward_step = "cards"
        self.branches = {}
        self.build_counts = {}
        self.cleared = set()
        self.record = 0
        self.history = []
        self.shown = {}
        self.marks = {}
        self.chips = []
        self.trial_records = {}
        self.trials_unlocked = False
        self.voyage = None
        self._sortie = SimpleNamespace(
            name=self.short_route[0]["title"], chapter="swamp",
            route=tuple((n["kind"], n["title"]) for n in self.short_route))
        self.data["enemies"]["enemies"] = apply_short_enemy_patches(
            self.data["enemies"]["enemies"])
        self.run = None

    @property
    def sortie(self):
        return self._sortie

    @property
    def starting_lesson(self):
        return SimpleNamespace(theme="Короткий забег", lesson="Пять боёв, сборка с нуля и среда болота. "
                                "Следующий враг и страж видны до награды; забег не сохраняется.")

    def current_node(self):
        return self.short_route[self.short_stage]

    def max_hp(self):
        if self.run is not None:
            return self.run.max_hp
        return self.data["heroes"]["heroes"][self.hero]["hp"]

    def choose_idea(self, index):
        ideas = short_ideas(self.hero)
        if not (0 <= index < len(ideas)):
            raise ValueError("Неизвестная стартовая идея")
        self.short_idea = dict(ideas[index])
        self.short_deck_ids = tuple(basic_deck_ids(self.data, self.hero) + list(self.short_idea["cards"]))
        self.short_stage = 0
        self.short_rewards = []
        self.short_totals = {"wins": 0, "turns": 0, "damage": 0, "taken": 0, "played": 0, "healed": 0}
        self.short_hp = None
        self.short_last = None

    def begin_battle(self):
        node = self.current_node()
        self.stage = self.short_stage
        self.phase = "battle"
        self._sortie = SimpleNamespace(
            name=node["title"], chapter="swamp",
            route=tuple((n["kind"], n["title"]) for n in self.short_route))
        run = M.Run(data=self.data, seed=self.short_seed + self.short_stage * 101,
                    hero=self.hero, starter=list(self.short_deck_ids), route=["swamp"], milestone=1)
        hp_k, dmg_k = node.get("scale", (0.68, 0.84))
        hp_k, dmg_k = hp_k * SHORT_HP_TUNE, dmg_k * SHORT_DMG_TUNE
        run.scale = lambda hk=hp_k, dk=dmg_k: (hk, dk)
        run.deck = [M.Card(cid, run.defs) for cid in self.short_deck_ids]
        run.album = list(run.deck)
        if self.hero == "pyro":
            run._mark_heat_payment(run.deck)
        run.gold = 0
        run.relics = []
        run.relic_state = {}
        run.fight = self.short_totals["wins"]
        run.depth = self.short_stage + 1
        run.kills = 0
        run.hp = run.max_hp if self.short_hp is None else min(run.max_hp, max(1, int(self.short_hp)))
        self.run = run
        self.refresh_pyro()

    def fight(self):
        node = self.current_node()
        return {
            "name": node["title"],
            "map": node["map"],
            "hero": node["hero"],
            "enemies": [(eid, pos) for eid, pos in node["enemies"]],
            "boss": False,
            "elite": False,
        }

    def reward_offers(self):
        return short_offers(self.short_seed, self.hero)[self.short_stage]

    def take_reward(self, cid):
        self.short_rewards.append(cid)
        self.short_deck_ids = self.short_deck_ids + (cid,)
        self.short_stage += 1
        self.phase = "battle"

    def finish_battle(self, battle):
        stats = getattr(battle, "battle_stats", {}) or {}
        turns = max(1, int(battle.turn))
        victory = battle.result == "victory"
        hp = max(0, int(battle.hero.hp))
        self.short_last = {
            "victory": victory, "turns": turns,
            "damage": int(stats.get("damage", 0)), "taken": int(stats.get("taken", 0)),
            "blocked": int(stats.get("blocked", 0)), "healed": int(stats.get("healed", 0)),
            "played": int(stats.get("played", 0)), "kills": int(stats.get("kills", 0)),
            "hp": hp, "max_hp": max(1, int(battle.hero.max_hp)),
        }
        self.short_totals["turns"] += turns
        for key in ("damage", "taken", "played", "healed"):
            self.short_totals[key] += self.short_last[key]
        if victory:
            self.short_totals["wins"] += 1
            if self.short_stage >= len(self.short_route) - 1:
                self.short_hp = hp
                self.phase = "won"
            else:
                heal = max(1, round(self.short_last["max_hp"] * SHORT_HEAL_PCT))
                self.short_hp = min(self.short_last["max_hp"], hp + heal)
                self.short_last["heal_gain"] = self.short_hp - hp
                self.phase = "reward"
        else:
            self.short_hp = 0
            self.phase = "lost"
        if self.run is not None:
            self.run.hp = hp

    def node_enemy_defs(self, node):
        defs = self.data["enemies"]["enemies"]
        return [defs[eid] for eid, _ in node["enemies"]]

    def save(self):
        return None
