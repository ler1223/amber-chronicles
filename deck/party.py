"""Полный забег отрядом: маршрут глав, этажи, блистеры, альбом и адаптер боя двух владельцев."""
from contextlib import contextmanager
from dataclasses import dataclass, field
import random

from sim.combat import PLAYER
from sim.grid import cheb

from . import model as M
from .battle import Battle


STARTERS = {
    "merc": ("strike", "strike", "defend", "m_run", "m_ram", "m_inertia", "m_halt", "m_hit_back"),
    "hunter": ("h_shot", "h_shot", "h_dodge", "h_backstep", "h_kick", "h_aimed", "h_shoot_roll", "h_marking"),
    "elf": ("e_basic_attack", "e_basic_attack", "e_basic_defense", "e_basic_move", "e_call_fae",
            "e_firefly", "e_moon_arrow", "e_moon_shield"),
}
HERO_NAMES = {"merc": "Наёмник", "hunter": "Охотница", "elf": "Эльфийка"}
SAVE_COUNT = 5
SAVE_LIMIT = 3
CAMP_HEAL = .3


class PartyRun(M.Run):
    """Тот же путь, что у одиночного забега, но с общей колодой и личными HP двух героев.

    Маршрут, этажи, золото, блистеры, альбом и предметы берутся у `model.Run`; здесь только
    общая колода с владельцами карт и здоровье каждого героя.
    """

    def __init__(self, data, heroes, seed=None):
        hero_ids = set(heroes)
        if len(heroes) != 2 or len(hero_ids) != 2 or not hero_ids <= STARTERS.keys():
            raise ValueError("Выберите двух разных героев отряда")
        self.hero_ids = tuple(hid for hid in STARTERS if hid in hero_ids)
        self.hp_by_hero = {hid: data["heroes"]["heroes"][hid]["hp"] for hid in self.hero_ids}
        self._party_ready = False
        self.seed = random.Random(seed).getrandbits(64)
        super().__init__(data=data, seed=seed, hero=self.hero_ids[0], difficulty="normal")
        self.deck = [self.owned_card(cid, hid)
                     for hid in self.hero_ids for cid in STARTERS[hid]]
        self.album = list(self.deck)
        self.hp_by_hero = {hid: self.hero_defs[hid]["hp"] for hid in self.hero_ids}
        self.fight = 0
        self.kills = 0
        self.relic_state = {}
        self.hero_name = " и ".join(HERO_NAMES[hid] for hid in self.hero_ids)
        self._party_ready = True

    @property
    def hero_defs(self):
        return self.data["heroes"]["heroes"]

    @property
    def max_hp(self):
        """Здоровье отряда — сумма максимумов двух героев."""
        if not getattr(self, "hp_by_hero", None):
            return max(1, getattr(self, "_max_hp_fallback", 1))
        return sum(self.hero_defs[hid]["hp"] for hid in self.hero_ids)

    @max_hp.setter
    def max_hp(self, value):
        self._max_hp_fallback = value

    @property
    def hp(self):
        if not getattr(self, "hp_by_hero", None):
            return getattr(self, "_hp_fallback", 0)
        return sum(self.hp_by_hero.values())

    @hp.setter
    def hp(self, value):
        """Совместимость с одиночными экранами (зелье, пауза): суммарное HP отряда."""
        if not getattr(self, "_party_ready", False):
            self._hp_fallback = value
            return
        self._set_total_hp(int(value))

    def _set_total_hp(self, total):
        total = max(0, min(total, self.max_hp))
        if total >= self.hp:
            left = total - self.hp
            for hid in self.hero_ids:
                hp = self.hp_by_hero[hid]
                gain = min(self.hero_defs[hid]["hp"] - hp, left)
                self.hp_by_hero[hid] = hp + gain
                left -= gain
                if not left:
                    return
            return
        left = self.hp - total
        for hid in sorted(self.hero_ids, key=lambda h: self.hp_by_hero[h], reverse=True):
            cut = min(self.hp_by_hero[hid], left)
            self.hp_by_hero[hid] -= cut
            left -= cut
            if not left:
                return

    def heal_living(self, fraction):
        """Полечить живых героев на долю их максимума (после боя)."""
        for hid in self.hero_ids:
            hp = self.hp_by_hero[hid]
            if hp <= 0:
                continue
            cap = self.hero_defs[hid]["hp"]
            self.hp_by_hero[hid] = min(cap, hp + int(cap * fraction))

    def can_rest(self):
        return any(hp < self.hero_defs[hid]["hp"] for hid, hp in self.hp_by_hero.items())

    def rest(self):
        """Костёр: живые лечатся на 30%, павшие возвращаются с 50% максимума."""
        for hid in self.hero_ids:
            cap = self.hero_defs[hid]["hp"]
            hp = self.hp_by_hero[hid]
            if hp <= 0:
                self.hp_by_hero[hid] = max(1, cap // 2)
            else:
                self.hp_by_hero[hid] = min(cap, hp + int(cap * CAMP_HEAL))

    def relic_heroes(self):
        return self.hero_ids

    def is_neutral(self, cid):
        """Нейтральная карта — общая для отряда, а не собственность одного героя."""
        return cid in self.data["cards"].get("neutral", ()) or self.defs.get(cid, {}).get("category") == "neutral"

    def _owner_for(self, cid):
        for hid in self.hero_ids:
            if cid.startswith(M.hero_prefix(hid)):
                return hid
        return self.rng.choice(self.hero_ids)

    def owned_card(self, cid, owner=None):
        if self.is_neutral(cid):
            return M.Card(cid, self.defs, party_shared=True)
        return M.Card(cid, self.defs, party_owner=owner or self._owner_for(cid))

    def blister_pool(self):
        """Пул блистера отряда: карты обоих героев и нейтральные, без базовых и токенов."""
        neutral = list(self.data["cards"].get("neutral", []))
        ids = []
        for hid in self.hero_ids:
            h = self.hero_defs[hid]
            ids += list(h.get("rewards", [])) + list(h.get("starter", []))
            for group in (h.get("rewards_by_variant") or {}).values():
                ids += list(group or ())
            for group in (h.get("starter_by_variant") or {}).values():
                ids += list(group or ())
        ids += neutral
        album = set(self._album_ids())
        out, seen = [], set()
        for cid in ids:
            d = self.defs.get(cid)
            if not d or cid in seen:
                continue
            if d.get("category") in ("basic", "token") or int(d.get("rarity", 0) or 0) <= 0:
                continue
            if (d.get("deck_unique") or d.get("unique")) and cid in album:
                continue
            seen.add(cid)
            out.append(cid)
        return out

    def roll_blister(self, tier):
        """Три карты пачки; каждая сразу получает владельца из отряда."""
        return [self.owned_card(card.cid) for card in super().roll_blister(tier)]

    def take(self, card):
        """Карта в альбом отряда; нейтральная становится общей."""
        if self.is_neutral(card.cid):
            card.party_owner, card.party_shared = None, True
        elif card.party_owner is None:
            card.party_owner = self._owner_for(card.cid)
        if card.party_owner is not None and card.party_owner not in self.hero_ids:
            return False
        if M.deck_limit_reached(card.cid, self.defs, self._album_ids()):
            return False
        self._mark_heat_payment([card])
        if card not in self.album:
            self.album.append(card)
        return True


class SavingThrow(M.Card):
    """Временная форма существующей карты. В стартовых данных такой карты нет."""
    def __init__(self, original):
        use = {"target": "self", "do": []}
        face = {"name": "Спасбросок", "cost": 0, "main": use, "alt": {"target": "none", "do": []},
                "type": "skill", "class": original.d.get("class"), "ill": original.d.get("ill")}
        super().__init__(original.cid, {original.cid: face}, party_owner=original.party_owner)

    def preview_key(self):
        return "saving_throw", super().preview_key()


@dataclass
class Saves:
    cards: list = field(default_factory=list)
    successes: int = 0
    failures: int = 0

    @property
    def remaining(self):
        return SAVE_COUNT - self.successes - self.failures if self.failures < SAVE_LIMIT else 0


class PartyBattle(Battle):
    def __init__(self, gd, run, fight, seed=None):
        self.saves = {}
        self.casting = []
        self.actor_depth = 0
        self.opening_draw = True
        self._shared_actor = None
        super().__init__(gd, run, fight,
                         seed=run.seed + run.depth * 100 + run.fight if seed is None else seed)

    def hero_spawns(self, gd, enc, hero_pos, foes):
        occupied = {tuple(pos) for _, pos in foes} | {tuple(hero_pos)}
        legend = gd.config["legend"]
        cells = [(x, y) for y, row in enumerate(enc["map"]) for x, tile in enumerate(row)
                 if (x, y) not in occupied and legend[tile].get("passable", True)
                 and not legend[tile].get("hazard")]
        second = min(cells, key=lambda p: (cheb(hero_pos, p), abs(hero_pos[0] - p[0]), p))
        return [list(hero_pos), list(second)]

    def hero_squad(self, gd):
        sprites = [self.run.hero_defs[hid]["sprite"] for hid in self.run.hero_ids]
        return [{"cls": sprite, "proto": gd.classes[sprite]} for sprite in sprites]

    def setup_heroes(self):
        units = [u for u in self.c.units if u.team == PLAYER and not u.obj]
        self.heroes = dict(zip(self.run.hero_ids, units))
        for hid, unit in self.heroes.items():
            d = self.run.hero_defs[hid]
            unit.party_id = hid
            if d.get("art_sprite"):
                unit.art_sprite = d["art_sprite"]
            self._setup(unit, {"name": HERO_NAMES[hid], "hp": d["hp"]}, hp=self.run.hp_by_hero[hid])
            unit.alive = unit.hp > 0
        self.hero = self.heroes.get("elf") or units[0]
        self.fae_hero = self.heroes.get("elf")

    def battle_start_mods(self):
        self.elf_garden = self.garden
        self.max_energy = 4
        self.hand_size = 5
        for unit in self.heroes.values():
            if not unit.alive:
                self.fall(unit, locked=True)
        self.set_actor(self.default_actor())
        super().battle_start_mods()

    def living_heroes(self):
        return [u for u in self.heroes.values() if u.alive]

    def default_actor(self):
        if self.fae_hero is not None and self.fae_hero.alive:
            return self.fae_hero
        return next(iter(self.living_heroes()), self.hero)

    def shared_actor_unit(self):
        """Кто исполняет общую нейтральную карту: выбранный герой или тот, кто действует по умолчанию."""
        if self._shared_actor is not None and self._shared_actor.alive:
            return self._shared_actor
        return self.default_actor()

    def set_shared_actor(self, unit):
        if unit is not None and unit.alive and unit in self.heroes.values():
            self._shared_actor = unit

    def set_actor(self, unit):
        self.hero = unit
        self.hero_def = self.run.hero_defs[unit.party_id]
        self.mech = self.hero_def.get("mechanic")
        self.garden = self.elf_garden if unit is self.fae_hero and unit.alive else None

    @contextmanager
    def acting_as(self, unit):
        previous = self.hero
        self.actor_depth += 1
        self.set_actor(unit)
        try:
            yield
        finally:
            self.actor_depth -= 1
            self.set_actor(previous if self.actor_depth else self.default_actor())

    def card_actor(self, card):
        if isinstance(card, SavingThrow):
            return next(iter(self.living_heroes()), None)
        if getattr(card, "party_shared", False) or (card.party_owner is None and self.run.is_neutral(card.cid)):
            return self.shared_actor_unit()
        return self.default_actor() if card.party_owner is None else self.heroes.get(card.party_owner)

    def fae_actor(self):
        return self.fae_hero

    def targets(self, card, mode, auto=False):
        unit = self.card_actor(card)
        if unit is None or not unit.alive or (isinstance(card, SavingThrow) and self.enemy_phase):
            return []
        with self.acting_as(unit):
            return super().targets(card, mode, auto=auto)

    def auto_target(self, card, mode, auto=False):
        unit = self.card_actor(card)
        if unit is not None and unit.alive:
            with self.acting_as(unit):
                return super().auto_target(card, mode, auto=auto)

    def range_cells(self, card, mode):
        unit = self.card_actor(card)
        if unit is None or not unit.alive:
            return []
        with self.acting_as(unit):
            return super().range_cells(card, mode)

    def reach_spots(self, card, mode):
        unit = self.card_actor(card)
        if unit is None or not unit.alive:
            return {}
        with self.acting_as(unit):
            return super().reach_spots(card, mode)

    def damage_preview(self, card, mode):
        unit = self.card_actor(card)
        if unit is not None and unit.alive:
            with self.acting_as(unit):
                return super().damage_preview(card, mode)

    def lit(self, card):
        unit = self.card_actor(card)
        if unit is None or not unit.alive:
            return ()
        with self.acting_as(unit):
            return super().lit(card)

    def receive_card(self, card, *, relic_offer=True):
        if card.party_owner is None:
            if getattr(card, "party_shared", False) or self.run.is_neutral(card.cid):
                card.party_shared = True
            else:
                card.party_owner = self.hero.party_id
        if getattr(card, "party_shared", False):
            card.party_owner = None
        if not isinstance(card, SavingThrow) and card.party_owner in self.saves:
            parked = self.saves[card.party_owner].cards
            if card not in parked:
                parked.append(card)
            return
        super().receive_card(card, relic_offer=relic_offer)

    def draw(self, n):
        if self.opening_draw:
            self.opening_draw = False
            # draw() берёт с конца. По одной карте живых героев поднимаем наверх.
            opening = [next(c for c in reversed(self.draw_pile) if c.party_owner == unit.party_id)
                       for unit in self.living_heroes()]
            for card in opening:
                self.draw_pile.remove(card)
                self.draw_pile.append(card)
            n = max(n, len(opening))
        super().draw(n)

    def play(self, card, mode, target, free=False, auto=False):
        if self.enemy_phase or self.result or card not in self.hand or mode not in ("main", "alt"):
            return
        unit = self.card_actor(card)
        if unit is None or not unit.alive:
            return
        with self.acting_as(unit):
            if isinstance(card, SavingThrow):
                if mode == "main" and target is unit:
                    yield from self.roll_save(card)
                return
            self.casting.append(card)
            try:
                yield from super().play(card, mode, target, free=free, auto=auto)
            finally:
                self.casting.pop()
                if not unit.alive:
                    for pile in self.card_piles():
                        if card in pile:
                            pile.remove(card)

    def enemy_target(self, enemy):
        return min(self.living_heroes(), key=lambda u: (cheb(enemy.cell, u.cell), u.hp), default=None)

    def act(self, unit):
        target = self.enemy_target(unit)
        if target is not None:
            with self.acting_as(target):
                yield from super().act(unit)
                yield from self.react()

    def hurt(self, unit, value, src=None, kind="melee"):
        if unit in self.heroes.values():
            with self.acting_as(unit):
                super().hurt(unit, value, src, kind)
        else:
            super().hurt(unit, value, src, kind)

    def apply(self, src, ops, target, ctx=None):
        if src in self.heroes.values() and not src.alive:
            return
        yield from super().apply(src, ops, target, ctx)

    def die(self, unit, attacker=None):
        if unit not in self.heroes.values():
            super().die(unit, attacker)
            return
        if not unit.alive:
            return
        unit.hp = 0
        unit.alive = False
        self.c.emit("death", unit=unit, expire=False, rises=False)
        self.say(f"{unit.name} · падение", (255, 120, 100))
        self.fall(unit)
        if not self.living_heroes():
            self.result = "defeat"

    def card_piles(self):
        return [self.hand, self.draw_pile, self.discard, self.used, self.exhaust, self.powers,
                *[u.stolen for u in self.foes() if getattr(u, "stolen", None)]]

    def fall(self, unit, *, locked=False):
        hid = unit.party_id
        state = self.saves[hid] = Saves(failures=SAVE_LIMIT if locked else 0)
        for pile in self.card_piles():
            for card in list(pile):
                if card.party_owner != hid or isinstance(card, SavingThrow):
                    continue
                index = pile.index(card)
                pile.pop(index)
                if not locked and len(state.cards) < SAVE_COUNT:
                    dest = pile if pile is self.hand or pile is self.draw_pile or pile is self.discard else self.discard
                    dest.insert(index, SavingThrow(card))
                state.cards.append(card)
        for card in self.casting:
            if card.party_owner == hid and card not in state.cards:
                if len(state.cards) < SAVE_COUNT:
                    self.discard.append(SavingThrow(card))
                state.cards.append(card)
        self.guard[:] = [card for card in self.guard if card.party_owner != hid]

    def roll_save(self, card):
        hid = card.party_owner
        unit = self.heroes[hid]
        state = self.saves[hid]
        self.hand.remove(card)
        success = self.rng.random() < 0.5
        if success:
            state.successes += 1
        else:
            state.failures += 1
        self.fx("saving_throw", unit=unit, success=success)
        self.say(f"{unit.name} · {'успех' if success else 'провал'} спасброска",
                 (255, 218, 91) if success else (194, 139, 255))
        if state.successes == SAVE_LIMIT or state.failures == SAVE_LIMIT:
            for pile in self.card_piles():
                pile[:] = [c for c in pile if not isinstance(c, SavingThrow) or c.party_owner != hid]
        if state.successes == SAVE_LIMIT:
            cell = min((p for p in self.c.grid.cells if self.free(p)), key=lambda p: (cheb(p, unit.cell), p))
            self._setup(unit, {"name": unit.name, "hp": unit.max_hp}, hp=max(1, unit.max_hp // 4))
            self.c._place(unit, cell, 0)
            unit.alive = True
            self.discard.extend(state.cards)
            del self.saves[hid]
            self.c.emit("revive", unit=unit)
            self.say(f"{unit.name} возвращается · {unit.hp} HP", (180, 245, 180))
        yield ("wait", 0.42)

    def finish_into_run(self):
        self.hand_relics.clear_fleeting()
        for hid, unit in self.heroes.items():
            self.run.hp_by_hero[hid] = max(0, unit.hp)
        for card in self.run.deck:
            card.preview = card.preview_cost = None
            card.linked_spent = False
            card.graft_slots = ()
