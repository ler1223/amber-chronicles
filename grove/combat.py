"""Боевые эффекты Рощи поверх обычного тактического боя Эльфа."""
from copy import copy
import heapq
from sim.grid import cheb, sign
from .techniques import Techniques
from deck import model as M
from deck.battle import Battle, HAND_MAX
from deck.fae import FaeGarden, PLANTS
from deck.relic_choice import RelicChoice

from .run import SEALS
from .roster import SIGILS
from .trails import SCHOOLS
from . import content as C
from . import arsenal, pyro, pyro_cards, pyro_hand, autoplay
from .pyro_alloy import Alloy
from .expansion import ExpansionBattle, ExpansionGarden, choose, is_part

QUIETUS_PLAY = {"op": "grove_quietus_play"}
HAND_BUFF_OPS = frozenset(("temper_hand", "mult_hand", "hits_hand", "discount_hand"))


def _shield_attack(main):
    def scan(ops):
        for o in ops:
            if o.get("op") == "body_slam" or (o.get("per") or {}).get("what") == "shield":
                return True
            if scan(o.get("do", ())):
                return True
        return False
    return scan(main.get("do", ()))


class GroveGarden(ExpansionGarden, FaeGarden):
    def __init__(self, battle):
        super().__init__(battle)
        self.trigger_turn = {}

    def plant_reaction_fx(self, card):
        if card.cid == "e_sleeping_bud":
            self.b.fx("grove_bud", unit=self.b.hero)
        else:
            super().plant_reaction_fx(card)

    def retrieve(self, piles, matches):
        if len(self.b.hand) >= HAND_MAX:
            return False
        for pile in piles:
            card = next((c for c in reversed(pile) if matches(c)), None)
            if card:
                pile.remove(card)
                self.b.receive_card(card)
                if pile is self.b.discard and hasattr(self.b,'back_in_hand'): self.b.back_in_hand(card)
                return True
        return False

    def spawn_plant(self, sid, cell, growth=0, bonus=None, *, empowered=False, thr=None, inherit=True):
        source = self.b.run_relics.active_card if inherit else None
        if self.b.has(source, "seed"):
            growth += 1
            self.b.notice("seed")
        plant = super().spawn_plant(sid, cell, growth, bonus, empowered=empowered, thr=thr)
        plant.grove_origin = source
        return plant

    def mature(self, plant):
        if not plant.alive:
            return
        already = getattr(plant, "mature", False)
        if getattr(plant, "grove_seed", None):
            yield from self.mature_seed(plant)
        else:
            yield from super().mature(plant)
        if already or self.b.result:
            return
        origin = getattr(plant, "grove_origin", None)
        yield from self.plant_seals(plant, origin)
        if self.b.has(origin, "pollen_chain"):
            growing = [p for p in self.plants if p is not plant and p.alive and p.growth < PLANTS[p.plant_id]["grow"]]
            if growing:
                self.b.notice("pollen_chain")
                yield from self.grow_plant(min(growing, key=lambda p: cheb(p.cell, plant.cell)))
        if self.b.has(origin, "harvest"):
            self.b.draw(1)
            self.b.gain_shield(self.b.hero, 2)
            self.b.notice("harvest")
        for mark in self.b.journey.slots(origin) if origin else ():
            if mark["key"] != "bond" or len(self.b.hand) >= HAND_MAX:
                continue
            for pile in (self.b.discard, self.b.used):
                card = next((c for c in pile if c.uid == mark["partner"]), None)
                if card:
                    pile.remove(card)
                    self.b.receive_card(card)
                    self.b.notice("bond", card.name)
                    break

    def after_card(self, card, target):
        yield from super().after_card(card, target)
        b = self.b
        if not b.result:
            yield from self.weapon_used(card)
        for mark in b.journey.slots(card):
            key = mark["key"]
            if b.result:
                return
            if key in ("trail", "bellows") and self.trigger_turn.get(key) != b.turn:
                if key == "trail":
                    active = any(p.alive and cheb(p.cell,b.hero.cell) == 1 for p in self.plants)
                    fired = active and self.retrieve((b.discard,), lambda c: "spell" in c.tag_ids)
                else:
                    fired = any(is_part(c) for c in b.hand)
                    if fired:
                        b.gain_fae(2)
                        b.gain_shield(b.hero, 2)
                if fired:
                    self.trigger_turn[key] = b.turn
                    b.notice(key)
            if key == "care":
                plants = [p for p in self.plants if p.alive and p.growth < PLANTS[p.plant_id]["grow"]
                          and cheb(p.cell, b.hero.cell) == 1]
                if plants:
                    plant = plants[0]
                    if len(plants) > 1:
                        choices = [(f"{p.name} · {p.cell[0]+1}, {p.cell[1]+1}", p) for p in plants]
                        plant = yield RelicChoice("Какому растению дать рост?", choices)
                    if plant in plants:
                        b.notice(key)
                        yield from self.grow_plant(plant)
            elif key == "furrows":
                plants = [p for p in self.plants if p.alive and cheb(p.cell, b.hero.cell) == 1]
                if len(plants) >= 2:
                    plant = yield from self.select_plant(plants)
                    b.sheltered[plant.id] = b.turn
                    b.notice(key)
            elif key == "dew":
                b.gain_shield(b.hero, 3)
                b.notice(key)
            elif key == "poise" and b.poise_turn != b.turn:
                nearest = min((cheb(b.hero.cell, foe.cell) for foe in b.foes()), default=0)
                if nearest == 2:
                    b.poise_turn = b.turn
                    b.draw(1)
                    b.notice(key)
            elif key == "call":
                b.gain_fae(2)
                b.notice(key)
            elif key == "thread":
                b.draw(1)
                b.notice(key)
            elif key in ("graft", "forge"):
                b.energy += 1
                if key == "forge":
                    b.gain_shield(b.hero, 4)
                b.notice(key)


class GroveBattle(ExpansionBattle, Battle):
    # Эти группы из более длинной кампании встречаются уже на первом этаже вылазки.
    SORTIE_SCALE = ((1.,1.), (.79,.82), (.70,.75))
    # Большая вылазка бесконечна: каждый следующий бой плавно усиливает врагов,
    # чтобы сложность росла без резких скачков, а любая сборка в итоге проиграла.
    # Сила встречи нормализуется к общей кривой: тип встречи даёт лишь небольшой сдвиг,
    # а не скачок от состава/земли; составы и механики врагов при этом сохраняются.
    FREE_GROWTH = (1.055, 1.035)
    FREE_KIND = {"battle": (1.0, 1.0), "elite": (1.18, 1.04), "boss": (1.55, 1.08)}

    @classmethod
    def free_scale(cls, journey):
        route = journey.sortie.route
        distance = journey.cycle * len(route) + journey.stage
        hp, damage = cls.FREE_GROWTH
        return hp ** distance, damage ** distance

    @classmethod
    def free_kind(cls, journey):
        route = journey.sortie.route
        kind = route[journey.stage][0] if 0 <= journey.stage < len(route) else "battle"
        return cls.FREE_KIND.get(kind, (1.0, 1.0))

    @staticmethod
    def enemy_damage(d):
        """Средний урон врага за ход по его циклу (для сглаживания силы встреч)."""
        def avg(cycle):
            values = [c.get("dmg") or 0 for c in cycle]
            return sum(values) / len(values) if values else 0.0
        options = [avg(d.get("cycle", ()))]
        options += [avg(p.get("cycle", ())) for p in d.get("phases", ())]
        moves = d.get("moves") or {}
        if moves:
            options.append(sum((m.get("dmg") or 0) for m in moves.values()) / len(moves))
        return max(options or [0.0])

    @classmethod
    def encounter_power(cls, journey, enemies, name=""):
        defs = journey.data["enemies"]["enemies"]
        hp = dmg = 0.0
        count = 0
        for item in enemies:
            eid = item if isinstance(item, str) else item[0]
            d = defs.get(eid)
            if not d:
                continue
            if journey.level == 4:
                d = cls.free_encounter(name, eid, d)
            hp += d.get("hp", 0)
            dmg += cls.enemy_damage(d)
            count += 1
        return max(1.0, hp), max(0.0, dmg), count

    @classmethod
    def free_reference(cls, journey):
        """Средняя базовая сила обычной встречи по всем землям — опора плавной кривой."""
        defs = journey.data["enemies"]["enemies"]
        cached = getattr(journey, "_free_reference", None)
        if cached is not None and cached[0] is defs:
            return cached[1]
        from .trails import LANDS
        from .menagerie import GROUPS
        total_hp = total_dmg = 0.0
        count = 0
        for land in LANDS:
            for kind, name, enemies in land.battles:
                enemies = GROUPS.get(name, enemies)
                if not enemies:
                    enemies = journey.pool_enemies(land.id, kind, name)
                hp, dmg, n = cls.encounter_power(journey, enemies, name)
                if not n:
                    continue
                total_hp += hp
                total_dmg += dmg
                count += 1
        ref = (total_hp / count if count else 100.0, total_dmg / count if count else 18.0)
        journey._free_reference = (defs, ref)
        return ref

    @classmethod
    def free_target(cls, journey):
        hp, dmg = cls.free_scale(journey)
        kh, kd = cls.free_kind(journey)
        ref_hp, ref_dmg = cls.free_reference(journey)
        return hp * kh * ref_hp, dmg * kd * ref_dmg

    @classmethod
    def free_encounter_scale(cls, journey, fight):
        target_hp, target_dmg = cls.free_target(journey)
        base_hp, base_dmg, _ = cls.encounter_power(journey, fight.get("enemies", ()), fight.get("name", ""))
        return target_hp / base_hp, target_dmg / max(0.1, base_dmg)

    def _setup(self, u, d, eid=None, hp=None):
        if eid and self.journey.level > 1:
            d = dict(d, hp=max(1,round(d["hp"]*self.encounter_scale[0])))
        if eid and not self.journey.legacy:
            name = self.journey.sortie.route[self.journey.stage][1]
            if name == "Псарня" and eid == "hammer_thrower":
                d = dict(d, cycle=[dict(kind="block", name="Прикрывается", n=4), *d["cycle"]])
            elif name == "Бунт рабов" and eid == "hammer_thrower":
                _, sweep, followup = d["cycle"]
                d = dict(d, cycle=[dict(sweep, name="Бросок вдоль ряда", shape="row", dmg=7),
                                   dict(kind="block", name="Подбирает молот", n=4), followup])
            elif name == "Двор надсмотрщика" and eid == "overseer_groh":
                pull, melee, _, _ = d["cycle"]
                sweep = dict(kind="zone", name="Цепь вдоль ряда", dmg=10, shape="row", vfx="e_lash")
                recovery = dict(kind="block", name="Возвращает цепь", n=3)
                reinforce = dict(pull, name="Подтягивает цепью · зовёт подкрепление", dmg=4)
                phases = [dict(p, enter=[], cycle=[sweep, recovery, dict(p["cycle"][0], dmg=9), reinforce])
                          for p in d["phases"]]
                d = dict(d, cycle=[sweep, recovery, reinforce, dict(melee, dmg=9)],
                         phases=phases, shield_reinforce="pull")
            elif name == "Огненное гнездо" and eid == "bog_archer":
                aimed, shot, followup = d["cycle"]
                d = dict(d, cycle=[dict(aimed, shape="row", name="Залп вдоль тропы"), shot, followup])
            elif name == "Отряд Ржавых" and eid == "rust_captain":
                sweep = dict(kind="zone", name="Оцепление тропы", shape="row", dmg=8)
                d = dict(d, cycle=[dict(kind="rally", name="Прикрыть проход", n=1, r=3),
                                   sweep, *d["cycle"]])
            elif name == "Ограда кладбища" and eid == "banshee":
                roar, shot, veil = d["cycle"]
                d = dict(d, cycle=[veil, roar, shot])
            elif name == "Рыцарский склеп" and eid == "skeleton_archer":
                aim, shot = d["cycle"]
                d = dict(d, cycle=[aim, dict(shot, kind="zone", shape="beam", name="Прострел прохода"), shot])
            if self.journey.level == 4:
                d = self.free_encounter(name, eid, d)
        super()._setup(u,d,eid,hp)
        if eid in ("sellsword", "bounty_hunter", "bog_trapper", "head_taker"):
            u.art_sprite = "grove_" + eid

    @staticmethod
    def free_encounter(name, eid, enemy):
        cycle = enemy.get("cycle", ())
        if eid == "bone_golem" and name == "Костяной голем":
            # У голема есть ещё одно, более слабое тело после возрождения.
            slam = dict(kind="zone", name="Разлом пола", shape="cross", dmg=13)
            rush = dict(kind="charge", name="Костяной таран", range=5, dmg=10, push=1)
            return dict(enemy, cycle=[rush, cycle[1], slam, cycle[0]])
        if name == "Зал плача" and eid == "banshee":
            cry = dict(kind="zone", name="Эхо плача", shape="col", dmg=10)
            return dict(enemy, cycle=[cry, cycle[1], cycle[2], cycle[0]])
        if name == "Галерея гробов" and eid == "skeleton_archer":
            return dict(enemy, cycle=[dict(cycle[1], range=7), *cycle])
        if name == "Ограда кладбища" and eid == "crypt_ghoul":
            return dict(enemy, cycle=[dict(kind="zone", name="Могильный холод",
                                            shape="cell", dmg=8), *cycle])
        if name == "Литейный пролёт" and eid == "bellows_keeper":
            lane = dict(cycle[1], shape="row", name="Полоса расплава", dmg=9)
            return dict(enemy, cycle=[lane, cycle[2], cycle[0]])
        if name == "Зал мехов" and eid == "slag_thief":
            return dict(enemy, cycle=[dict(kind="charge", name="Налёт", range=6,
                                           dmg=8, push=1), cycle[0]])
        return enemy

    def __init__(self, gd, journey):
        self.journey = journey
        from .opposition import Opposition
        self.opposition = None if (getattr(journey, "puzzle", False) or getattr(journey, "trial_id", None)
                                   or getattr(journey, "lab", False)
                                   or (journey.voyage or {}).get("wild")) else Opposition(self)
        self.techniques = Techniques(self) if journey.hero in ("hunter", "merc") else None
        from .hunt_effects import HunterKit
        self.hunter_kit = HunterKit(self) if journey.hero == "hunter" else None
        from .merc_field import Company
        self.company = Company(self) if journey.hero == "merc" else None
        from .pyro_field import Forge
        self.forge = Forge(self) if journey.hero == "pyro" else None
        self.rituals = []
        self.field_tiles = {}
        self.trail_turn = None
        self.fuel_spent = 0
        self.heat_before = None
        self.pyro_hand = None
        self.elder_spirits = False
        self.alloy = Alloy(journey.run.deck)
        self.heat_at_play = None
        fight = journey.fight()
        if journey.level == 4 and not getattr(journey, "lab", False) and not getattr(journey, "trial_id", None):
            self.encounter_scale = self.free_encounter_scale(journey, fight)
        elif journey.level == 4:
            self.encounter_scale = (1.0, 1.0)
        else:
            region_index = next(i for i,s in enumerate(SCHOOLS) if s.chapter == journey.chapter)
            self.encounter_scale = self.SORTIE_SCALE[region_index]
            if region_index == 2 and journey.sortie.route[journey.stage][0] == "boss":
                self.encounter_scale = (.64,.62) if journey.legacy else (.58,.50)
            if journey.cycle:
                hp, damage = self.encounter_scale
                self.encounter_scale = hp*(1+.25*journey.cycle), damage*(1+.12*journey.cycle)
        self.held_light = {}
        self.poise_turn = -1
        self.last_seal = ""
        self.moon_target = None
        self.quietus_card = None
        self.quietus_light = 0
        self.pending_quietus = set()
        self.expansion_triggers = {}
        self.link_knots = {}
        self.sheltered = {}
        self.quietus_turn = -1
        self.quietus_count = 0
        self.link_source = None
        self.link_target = None
        self.card_target = None
        self.garden_plan = None
        self.build_counts = {}
        super().__init__(gd, journey.run, fight, seed=journey.seed + 101 * journey.stage)

    def fx(self, kind, **kw):
        if kind == "merge_weapon":
            cid = kw["weapon"].cid
            self.build_counts[cid] = self.build_counts.get(cid, 0) + 1
        return super().fx(kind, **kw)

    def battle_start_mods(self):
        if self.journey.hero == "elf":
            self.garden = getattr(self,"garden_type",GroveGarden)(self)
        if self.journey.hero == "merc":
            for card in self.run.deck:
                if M.card_ranks(card.base) and not card.base.get("alloy"):
                    card.rank = 1
        self.dmg_k *= self.encounter_scale[1]
        super().battle_start_mods()
        if not self.journey.custom and not self.journey.cycle and self.journey.stage == 0 and (not self.journey.legacy or self.journey.attempt == 1):
            opening = (("e_call_fae", "e_basic_defense", "e_basic_move", "e_moon_arrow", "e_thorn_seed")
                       if self.journey.legacy else self.journey.starting_lesson.opening)
            for cid in opening:
                copies = [c for c in self.draw_pile if c.cid == cid]
                if not copies and self.journey.hero == "pyro":
                    continue  # Зарегистрированная до смены школ колода.
                card = next((c for c in copies if self.journey.slots(c)), copies[0])
                self.draw_pile.remove(card)
                self.draw_pile.append(card)

    def try_insight(self, card):
        if self.heat_at_play is not None:
            self.alloy_event("heat", self.heat_at_play - self.hero.ds["heat"], card)
        return False

    def alloy_event(self, event, n, card=None):
        if self.alloy.progress:
            active = getattr(getattr(self, "run_relics", None), "active_card", None)
            self.alloy.advance(event, n, card or active)

    def create_alloy(self, cid):
        self.alloy.pending.append(cid)
        self.alloy.deliver(self)

    def gain_shield(self, u, n):
        old = u.shield
        super().gain_shield(u, n)
        if u is self.hero:
            self.alloy_event("block", u.shield - old)
            if u.shield > old:
                active = getattr(getattr(self, "run_relics", None), "active_card", None)
                if self.journey.hero == "merc" and active is not None:
                    self.hero.ds["silver"] = min(3, self.hero.ds.get("silver", 0) + 1)
                if self.techniques:
                    self.techniques.metal(u.shield - old)
                if self.company and self.journey.hero == "merc":
                    self.company.on_shield_gained(u.shield - old)

    def card_damage_pct(self, card):
        pct = super().card_damage_pct(card)
        if card is not None and self.journey.hero == "merc" and self.hero.ds.get("silver", 0):
            if _shield_attack(card.d.get("main", {})):
                pct += 20 * self.hero.ds["silver"]
        return pct

    def add_burn(self, u, n):
        old = u.ds["burn"]
        super().add_burn(u, n)
        if u.team != self.hero.team and u.ds["burn"] > old:
            self.alloy_event("burn", 1)

    def walk(self, u, path):
        before = u.cell
        yield from super().walk(u, path)
        if u is self.hero and not self.enemy_phase and u.cell != before and self.company:
            self.company.on_step_event()

    def hero_bonus(self, tgt, n, op, ctx):
        if (self.company and ctx and not ctx.get("_tok_hit") and ctx.get("card") is not None
                and ctx["card"].d.get("type") == "attack" and self.company.spend_token("gm_tok_hit")):
            ctx["_tok_hit"] = True
            n += 2
        return super().hero_bonus(tgt, n, op, ctx)

    def strike(self, src, tgt, n, *args, **kw):
        if self.opposition and getattr(tgt, "eid", None) == "grove_prop":
            self.opposition.hit(tgt)
            return
        hit = src is self.hero and tgt.alive and tgt.team != src.team
        kind = args[0] if args else kw.get("kind", "melee")
        if (self.company and tgt is self.hero and src is not None and src.team != self.hero.team
                and kind == "melee" and self.hero.ds.get("brace_turn") == self.turn):
            self.hero.ds["brace_turn"] = 0
            self.hero.ds["counter"] += 1
            self.fx("status", unit=self.hero, el="counter")
        if (self.company and tgt is self.hero and src is not None and src.team != self.hero.team
                and kind == "melee" and self.hero.ds.get("spike_charge_turn") == self.turn
                and self.once("spike_charge", 0)):
            self.hero.ds["spike_charge_turn"] = 0
            self.hero.ds["charge"] = min(3, self.hero.ds.get("charge", 0) + 1)
            self.say("Шипастый наруч · +1 Заряд", (255, 221, 150))
            self._icons(self.hero)
        poisoned = bool(tgt.alive and tgt.ds.get("poison", 0))
        if self.techniques and tgt in self.techniques.dummies:
            yield from self.techniques.ricochet(tgt)
            return
        if self.techniques:
            snapshot = tgt.hp, tgt.shield, tgt.ds.get("bleed"), tgt.ds.get("mark")
        yield from super().strike(src, tgt, n, *args, **kw)
        if src is self.hero and kind == "shot" and poisoned and tgt.alive and not tgt.obj and not self.result:
            if not self.hunter_kit:
                super().add_poison(tgt, 1)
            elif self.techniques.active("gh_virulence"):
                self.hunter_kit.add(tgt, 2)
        if self.techniques and not self.result:
            yield from self.techniques.struck(src, tgt, kind, snapshot)
            if hit and kind == "shot" and self.journey.hero == "hunter" and not tgt.obj:
                if kw.get("tag") == "Рикошет":
                    self.techniques.register_hit(tgt)
                else:
                    yield from self.techniques.ricochet(tgt)
        if hit:
            self.alloy_event("hit", 1)

    def push(self, src, tgt, n, *args, **kw):
        if self.opposition and getattr(tgt, "eid", None) == "grove_prop":
            from .enemy_field import direction
            d = direction(tgt.cell, src.cell) if kw.get("toward") else direction(src.cell, tgt.cell)
            self.opposition.shift(tgt, kw.get("d") or d, n)
            return
        moved = src is self.hero and tgt.alive and tgt.team != src.team and n > 0
        card = kw.get("card")
        if moved and self.company and card and card.d["main"].get("clamp") and tgt.ds["fracture"]:
            n += 2
        old = tgt.cell
        yield from super().push(src, tgt, n, *args, **kw)
        if moved:
            self.alloy_event("push", 1)
            if self.techniques and cheb(tgt.cell, old) >= 2 and self.techniques.fire("gm_pursue"):
                self.hero.ds["momentum"] = min(5, self.hero.ds["momentum"] + 2)
                self.techniques.recover("step")

    def collision_fracture(self, tgt, base):
        damage, bonus = super().collision_fracture(tgt, base)
        if self.techniques and tgt and not tgt.obj and tgt.team != self.hero.team:
            self.techniques.collision(tgt, bonus)
        return damage, bonus

    def add_poison(self, u, n):
        if getattr(self, "hunter_kit", None) and u.team != self.hero.team and not u.obj:
            self.hunter_kit.add(u, n)
        else:
            super().add_poison(u, n)

    def _enter(self, u, p):
        if self.opposition:
            self.opposition.enter(u, p)
        if self.forge and u is self.hero and getattr(self.run_relics.active_card, "cid", "") == "gp_firepath":
            self.forge.ignite(p)
        if self.journey.hero == "hunter" and u.alive:
            if u is self.hero and not self.enemy_phase:
                if self.hunter_kit.card and self.hunter_kit.card.cid == "gh_trail":
                    self.hunter_kit.trail.add(self.hunter_kit.last_cell)
                    self.hunter_kit.last_cell = p
                for prey in self.techniques.blood_trails:
                    if prey.alive:
                        prey.ds["bleed"] += 2
                        self._icons(prey)
            elif u.team != self.hero.team and not u.obj:
                self.techniques.bleed_hit(u, moving=True)
                if u.alive:
                    self.hunter_kit.enter(u, p)
                if not u.alive:
                    return
        if p in self.field_tiles and u.alive and (u is self.hero or u.team != self.hero.team):
            kind, amount = self.field_tiles[p]
            if kind == "post":
                return super()._enter(u, p)
            if kind == "flag" and self.company:
                if not self.once(("flag", p), u.id):
                    return super()._enter(u, p)
            else:
                del self.field_tiles[p]
            arsenal.activate(self, u, kind, amount)
            if kind == "lure" and u is not self.hero:
                self.techniques.snared = u
        if self.techniques and self.techniques.dummies:
            self.techniques.clear_dummy(p)
        if self.techniques and u is self.hero:
            self.techniques.moved = True
        return super()._enter(u, p)

    def trigger_trap(self, unit, cell, *, forced=False):
        if self.techniques and unit.alive and unit.team != self.hero.team:
            stopped = yield from self.techniques.entered(unit, cell, forced, super().trigger_trap)
            if self.techniques.snared is unit:
                self.techniques.snared = None
                return True
            return stopped
        return (yield from super().trigger_trap(unit, cell))

    def choose_intent(self, u):
        if self.opposition and self.opposition.adaptive(u):
            self.opposition.choose_intent(u)
        else:
            super().choose_intent(u)
            if self.opposition and u.intent:
                self.opposition.intent(u)

    def attack_value(self, src, n):
        if self.opposition and getattr(src, "eid", None) == "frost_wolf":
            if any(f is not src and f.eid == "frost_wolf" and cheb(self.hero.cell, f.cell) == 1
                   for f in self.foes()):
                n += 3
        return super().attack_value(src, n)

    def intent_damage(self, u):
        it = u.intent or {}
        if self.opposition and it.get("kind") == "charge":
            if u.ds["root"] and cheb(u.cell, self.hero.cell)>1:
                return 0
            for p in it.get("cells", ()):
                unit = self.unit_at(p)
                if unit is not None and unit is not u:
                    return self.hit_value(u, unit, it["dmg"]) if unit is self.hero else 0
                if not self.free(p, exclude=u):
                    break
            return 0
        if self.opposition and it.get("ice_source") and not self.opposition.at(it["ice_source"]):
            return 0
        return super().intent_damage(u)

    def in_fire_zone(self, u, it=None, cell=None):
        if self.opposition and u.cell in self.opposition.mist and cheb(u.cell, cell or self.hero.cell) > 1:
            return False
        return super().in_fire_zone(u, it, cell)

    def env_resolve(self):
        if self.opposition:
            yield from self.opposition.resolve()
        if not self.result:
            yield from super().env_resolve()

    def _hazard_cost(self, u, p):
        cell = self.c.grid.get(p) if isinstance(p, tuple) and len(p) == 2 else None
        if cell is None:
            return 5.0
        cost = 0.0
        if p in self.traps or p in getattr(self, "snares", ()):
            cost += 4.0
        hz = cell.hazard
        if hz in ("fire", "briar", "cracks") and not self.fireproof(u):
            cost += 3.0
        elif hz in ("poison", "oil"):
            cost += 1.5
        if cell.terrain in ("lava", "chasm"):
            cost += 4.0
        return cost

    def _enemy_paths(self, u, limit):
        """Кратчайшие пути врага с ценой опасных клеток (обход огня, яда, капканов)."""
        occupied = {v.cell for v in self.c.units if v.alive and (v is not u or v.obj)}
        out = {u.cell: []}
        best = {u.cell: 0.0}
        heap = [(0.0, u.cell)]
        while heap:
            dist, p = heapq.heappop(heap)
            if dist > best.get(p, 1e18) + 1e-9:
                continue
            path = out[p]
            if len(path) >= limit:
                continue
            for n, step in self.c.grid.neighbors(p):
                if n in occupied:
                    continue
                nd = dist + step + self._hazard_cost(u, n)
                if nd + 1e-9 < best.get(n, 1e18):
                    best[n] = nd
                    out[n] = path + [n]
                    heapq.heappush(heap, (nd, n))
        return out

    def _position_bias(self, u, p):
        """Тактическая поправка к выбору клетки: фланг, дистанция, укрытие от толпы."""
        h = self.hero
        bias = 0.0
        intent = u.intent or {}
        kind = intent.get("kind")
        keep = int((u.edef or {}).get("keep_range", 0) or 0)
        dist_h = cheb(p, h.cell)
        # Не вставать в огонь/капканы, если есть выбор.
        bias += 1.8 * self._hazard_cost(u, p)
        if self.opposition and p in self.opposition.mist and dist_h > 1 and kind in (
                "shot", "aim", "pull", "zone"):
            bias += 0.7
        if dist_h <= 1 and p != h.cell:
            others = [a for a in self.foes() if a is not u and a.alive and cheb(a.cell, h.cell) == 1]
            if others:
                dx, dy = sign(p[0] - h.cell[0]), sign(p[1] - h.cell[1])
                for a in others:
                    ax, ay = sign(a.cell[0] - h.cell[0]), sign(a.cell[1] - h.cell[1])
                    bias += 0.55 * max(0, dx * ax + dy * ay)
            if kind not in ("melee", "charge") and (keep >= 2 or kind in (
                    "shot", "aim", "pull", "veil", "hex", "curse", "drown")):
                bias += 1.2
        desired = keep
        if not desired and kind in ("shot", "aim", "pull"):
            desired = 3
        if desired:
            if dist_h < desired:
                bias += 0.55 * (desired - dist_h)
            elif dist_h > desired + 2:
                bias += 0.2 * (dist_h - (desired + 2))
        ally_near = sum(1 for a in self.foes() if a is not u and a.alive and cheb(a.cell, p) <= 1)
        if kind in ("guard", "rally"):
            r = int(intent.get("r", 3) or 3)
            inside = sum(1 for a in self.foes() if a.alive and cheb(a.cell, p) <= r)
            bias -= 0.22 * inside
        elif kind in ("melee", "charge"):
            bias += 0.12 * ally_near
        else:
            bias += 0.15 * ally_near
        return bias

    def enemy_move_to(self, u, goal_ok, score):
        if not self.opposition:
            return super().enemy_move_to(u, goal_ok, score)
        if u.ds["root"] or not u.speed:
            return []
        reach = self._enemy_paths(u, u.speed)
        good = [p for p in reach if goal_ok(p)]
        if good:
            def path_cost(q):
                return sum(1.0 + self._hazard_cost(u, cell) for cell in reach[q])
            p = min(good, key=lambda q: (score(q),
                                         path_cost(q) + 0.65 * self._position_bias(u, q), q))
            return reach[p]
        p = min(reach, key=lambda q: (score(q), len(reach[q]), self._position_bias(u, q), q))
        path = reach[p]
        if path or goal_ok(u.cell):
            return path
        # У тупика ближайшая клетка может вести от цели. Ищем обход только при застревании.
        full = self._enemy_paths(u, len(self.c.grid.cells))
        dests = [q for q in full if goal_ok(q)]
        if not dests:
            return []
        dest = min(dests, key=lambda q: (len(full[q]), score(q), self._position_bias(u, q), q))
        return full[dest][:u.speed]

    def take_firing_spot(self, u, rng_):
        """Стрелок ищет безопасную позицию: в зоне обстрела, на дистанции и не в опасной клетке."""
        h = self.enemy_target(u) or self.hero
        keep = int((u.edef or {}).get("keep_range", 0) or 0)
        req = keep if keep else (2 if rng_ >= 3 else 1)
        ok = lambda p: cheb(p, h.cell) <= rng_ and self.los(p, h.cell)  # noqa: E731
        safe = lambda p: self._hazard_cost(u, p) <= 0 and p not in self.traps  # noqa: E731
        here_ok = (ok(u.cell) and safe(u.cell) and cheb(u.cell, h.cell) >= req
                   and not (self.opposition and u.cell in self.opposition.mist and cheb(u.cell, h.cell) > 1))
        if here_ok:
            return
        goal = lambda p: ok(p) and safe(p) and cheb(p, h.cell) >= req  # noqa: E731
        path = self.enemy_move_to(u, goal, lambda p: (6.0 if not ok(p) else 0.0) + abs(cheb(p, h.cell) - req))
        if path:
            yield from self.walk(u, path)

    def act(self, u):
        if self.techniques and self.techniques.bait() is u:
            yield from self.techniques.distract(u)
        elif self.opposition:
            yield from self.opposition.act(u, super().act)
        else:
            yield from super().act(u)

    def card_event_ops(self, event, card):
        ops = Battle.card_event_ops(event, card)
        if event == "discarded" and self.quietus(card):
            return (*ops, QUIETUS_PLAY)
        return ops

    def counter_attack_cards(self, src):
        """Атаки из руки, которыми можно ответить по этому врагу."""
        if src is None or not src.alive or src.team == self.hero.team:
            return []
        out = []
        old = self._free_cast, self._free_cast_card
        try:
            for card in self.hand:
                if card.d.get("type") != "attack" or "unactivatable" in M.card_rules(card.d):
                    continue
                if self.attacks_locked(card):
                    continue
                self._free_cast, self._free_cast_card = True, card
                if src in self.targets(card, "main", auto=True):
                    out.append(card)
        finally:
            self._free_cast, self._free_cast_card = old
        return out

    def counter_strike(self, src):
        before = self.hero.ds["counter"]
        yield from super().counter_strike(src)
        if self.hero.ds["counter"] >= before or self.result or not self.techniques:
            return
        if not self.techniques.active("gm_retribution"):
            return
        cards = self.counter_attack_cards(src)
        if not cards:
            return
        if len(cards) == 1:
            card = cards[0]
        else:
            card = yield from choose("Карающий ответ · выбери атаку", [(c.name, c) for c in cards],
                                     required=True)
        if card is None or card not in self.hand or not src.alive or self.result:
            return
        old = self._free_cast, self._free_cast_card
        self._free_cast, self._free_cast_card = True, card
        try:
            self.say(f"Карающий ответ · {card.name}", (255, 210, 150))
            yield from self._show_hand_effect(card, self.play(card, "main", src, free=True, auto=True))
        finally:
            self._free_cast, self._free_cast_card = old

    def effective_cost(self, card, price=None, *, consume=False):
        if self.opposition and card.uid in self.opposition.free_cards:
            return 0
        n = super().effective_cost(card, price, consume=consume)
        if self.forge:
            n = max(0, n-self.forge.discount.get(card.uid, 0))
        return n

    def exhaust_card(self, card):
        yield from super().exhaust_card(card)
        if self.forge:
            self.forge.exhausted(card)

    def can_afford(self, card):
        if card.cid == "gp_sun" and card.d.get("x_cost"):
            return self.hero.ds["heat"] >= 4
        return card is self.quietus_card or super().can_afford(card)

    def receive_card(self, card, *, relic_offer=True):
        if card.cid == "gm_tok_egg" and not hasattr(card, "egg_charges"):
            card.egg_charges = 0
        if self.techniques:
            self.techniques.inspired.discard(card.uid)
            if card.cid == "gh_moon":
                self.techniques.moon_form(card)
        if self.elder_spirits:
            pyro_hand.empower_spirit(card)
        if card.base.get("alloy") and card in self.run.deck:
            self.alloy.inherit(card, self.merge_partner(card))
        super().receive_card(card, relic_offer=relic_offer)

    def finish_into_run(self):
        if self.company:
            self.company.restore()
        super().finish_into_run()
        for card, rules in self.alloy.originals.items():
            card.temporary_rules = rules
        for card in self.run.deck:
            if card.cid == "gh_moon":
                card._d = None
            if card.base.get("alloy") or (self.journey.hero == "merc" and M.card_ranks(card.base)):
                card.rank = 1

    def effect_radius(self, u):
        radius = super().effect_radius(u)
        if u.get("heat_radius"):
            heat = self.hero.ds["heat"] if self.heat_before is None else self.heat_before
            radius += int(heat >= u["threshold"])
        return radius

    def start_player_turn(self):
        if self.company:
            self.company.before()
        focus = self.techniques and self.turn and self.techniques.before_turn()
        expired = self.hero.shield - (self.hero.shield // 2 if self.hero.ds.get("fort") else 0)
        yield from super().start_player_turn()
        if self.company:
            self.company.begin_turn()
        if self.forge:
            self.forge.start(expired)
        if self.hunter_kit:
            self.hunter_kit.start()
        for cell, (kind, amount) in self.field_tiles.items():
            if kind == "kiln":
                self.field_tiles[cell] = kind, min(5, amount + 1)
        if focus:
            self.hero.ds["focus"] = True
        if self.rituals:
            yield from pyro.complete(self)
        self.alloy.deliver(self)
        if self.opposition and not self.result:
            yield from self.opposition.release()
            self.opposition.start()

    def damage_preview(self, card, mode):
        if mode == "main" and card is not None and card.cid == "gm_finisher":
            return [4 + 2 * min(4, self.hero.ds.get("momentum", 0))]
        if mode == "main" and pyro_cards.is_spell(card) and card.d["type"] == "attack":
            main = card.d["main"]
            ops = pyro.scaled_ops(self, card, main["do"], pyro_hand.Hand.before(self, card))
            preview = copy(card)
            preview._d = dict(card.d, main=dict(main, do=ops))
            card = preview
        return super().damage_preview(card, mode)

    def place_discarded_card(self, card):
        super().place_discarded_card(card)
        if self.quietus(card):
            if card in self.discard:
                self.discard.remove(card)
                self.used.append(card)
            self.pending_quietus.add(card.uid)

    def targets(self, card, mode, auto=False):
        targets = super().targets(card, mode, auto=auto)
        if self.opposition:
            use = card.d[mode]
            if use["target"] in ("cell_any", "plant"):
                targets = [p for p in targets if not self.opposition.at(p)]
            if self.hero.cell in self.opposition.mist and use["target"] in ("enemy", "reach", "area"):
                targets = [t for t in targets if cheb(self.hero.cell, getattr(t, "cell", t)) <= 1]
        if self.company and mode == "main":
            if card.cid in ("gm_lance", "gm_exchange", "gm_drill_acc_tread") and self.hero.ds["root"]:
                return []
            if card.cid == "gm_lance":
                targets = [p for p in targets if self.company.can_cross(p)]
            if card.cid == "gm_drill_acc_tread":
                targets = [u for u in targets if self.free(self.company.landing(u))]
        if mode == "main" and card.cid in ("gh_field_2", "gh_field_6"):
            if len(self.foes()) < 2:
                return []
            if card.cid == "gh_field_2":
                return [u for u in targets if u.ds["poison"]]
        if card.d[mode]["target"] == "cell_any" and self.field_tiles:
            targets = [p for p in targets if p not in self.field_tiles]
        if card.d[mode].get("tile"):
            targets = [p for p in targets if p not in self.traps]
        if self.techniques and self.techniques.dummies:
            use = card.d[mode]
            if use["target"] == "cell_any":
                return [p for p in targets if all(d.cell != p for d in self.techniques.dummies)]
        if mode == "main" and card.cid in ("gp_armor", "gp_furnace", "gp_jaws"):
            return [c for c in targets if not c.d.get("token") and not c.d.get("x_cost")]
        if mode == "main" and card.cid in ("g_transplant", "g_harvest") and not self.garden.growing():
            return []
        if mode == "main" and card.cid == "g_seam" and targets:
            if card is self.quietus_card and self.link_target in targets:
                return [self.link_target]
            return [min(targets, key=lambda foe: (cheb(foe.cell, self.hero.cell), foe.hp))]
        return targets

    def power_fire(self, ev, card=None, src=None):
        if ev == "end" and self.techniques:
            yield from self.techniques.end_phase()
        if ev == "charge_spent":
            self.rank_event("charge_spent")
        yield from super().power_fire(ev, card, src)

    def rank_event(self, event):
        """Прокачка карт Наёмника по боевым событиям (раз за ход на карту)."""
        if self.journey.hero != "merc" or self.result:
            return
        seen = set()
        for card in [*self.run.deck, *self.hand, *self.draw_pile, *self.discard,
                     *self.used, *self.exhaust, *self.guard]:
            if id(card) in seen:
                continue
            seen.add(id(card))
            ranks = M.card_ranks(card.base)
            if not ranks or card.rank >= len(ranks):
                continue
            triggers = card.base.get("rank_triggers") or ()
            if not any(t.get("on") == event for t in triggers):
                continue
            key = ("rank", card.uid, self.turn, event)
            if key in self.powered:
                continue
            self.powered.add(key)
            card.rank += 1
            self.say(f"{card.base.get('name', card.name)}: ранг {card.spirit_rank_name}", (255, 225, 140))
            self.fx("power", unit=self.hero, uid=card.uid, name=card.name)

    def end_turn(self, *, from_finale=False):
        if self.opposition:
            yield from self.opposition.end()
            if self.result:
                return
        if self.forge:
            self.forge.end()
        if self.company:
            self.company.restore()
        if self.hunter_kit:
            from .quiver import TOKENS
            self.hunter_kit.pair = ()
            for c in list(self.hand):
                if c.cid in TOKENS and c in self.hand:
                    self.hand.remove(c)
                    yield from self.exhaust_card(c)
        for card in self.hand:
            if self.protect_from_link(card):
                self.temporary_retain.setdefault(card.uid, 0)
        yield from super().end_turn(from_finale=from_finale)

    def die(self, u, attacker=None):
        was_alive = u.alive
        super().die(u, attacker)
        if self.opposition and was_alive and not u.alive and u.team != self.hero.team and not u.obj:
            self.opposition.death(u)

    def hurt(self, unit, value, src=None, kind="melee"):
        if not self.opposition or not unit.alive:
            return self._grove_hurt(unit, value, src, kind)
        if getattr(unit, "eid", None) == "grove_prop":
            if value > 0:
                self.opposition.hit(unit)
            return
        old = unit.hp
        value = self.opposition.before_damage(unit, value, src, kind)
        result = self._grove_hurt(unit, value, src, kind)
        if unit.team != self.hero.team:
            self.opposition.damage(unit, old, src, kind)
        return result

    def _grove_hurt(self, unit, value, src=None, kind="melee"):
        if value > 0 and self.sheltered.get(unit.id) == self.turn:
            return
        if self.garden and unit is self.hero and value > 0 and kind in ("melee", "shot", "spell", "collision"):
            for plant in self.garden.plants:
                origin = getattr(plant, "grove_origin", None)
                if plant.alive and cheb(unit.cell, plant.cell) == 1 and self.has(origin, "canopy") and self.once("canopy", 0):
                    self.notice("canopy")
                    return self.hurt(plant, value, src, kind)
            if any(self.has(getattr(c, "grove_blueprint", None), "safety")
                   for c in self.hand if is_part(c)) and self.once("safety", 0):
                value -= 3
                self.notice("safety")
        if not self.techniques or not unit.alive:
            return super().hurt(unit, value, src, kind)
        mark = unit.ds.get("mark")
        broken = unit.ds.get("fracture")
        if kind == "collision" and unit in self.techniques.broken_on_impact:
            self.techniques.broken_on_impact.remove(unit)
            broken = True
        poison = unit.ds.get("poison", 0)
        shield = unit.shield
        wounded = unit.hp * 2 < unit.max_hp
        result = super().hurt(unit, value, src, kind)
        if (self.company and value > 0 and src is self.hero and unit.team != self.hero.team
                and not getattr(unit, "obj", None)):
            self.company.on_damage_dealt()
        if (self.company and kind == "thorns" and src is self.hero and unit.team != self.hero.team
                and unit.alive and self.hero.ds.get("thorns_fracture") == self.turn):
            self.techniques.fracture(unit, 1)
        if (self.company and unit is self.hero and shield and not unit.shield and unit.alive
                and src and src.team != unit.team and self.techniques.active("gm_breakguard")):
            if src.alive:
                self.hurt(src, shield, unit, "spell")
            self.draw(1)
        if not unit.alive and unit.team != self.hero.team and not unit.obj:
            if src is self.hero or (self.journey.hero == "hunter" and kind in ("bleed", "poison")):
                self.techniques.kills += 1
                self.techniques.recall()
            if self.hunter_kit:
                self.hunter_kit.death(unit, poison)
            if mark:
                self.techniques.transfer(unit, mark)
            if self.techniques.fire("gm_harvest"):
                if self.enemy_phase:
                    self.next_energy += 1
                else:
                    self.energy += 1
                self.techniques.recover("strike")
                if broken:
                    self.hero.ds["momentum"] = min(self.hero_def.get("momentum_max", 5),
                                                   self.hero.ds["momentum"] + 1)
        if (wounded and value > 0 and not unit.alive and unit.team != self.hero.team and not unit.obj
                and src is self.hero):
            active = getattr(getattr(self, "run_relics", None), "active_card", None)
            if (active is not None and active.d["main"].get("seal_execute")
                    and self.once(("seal_execute", active.uid, active.uses), active.uses)):
                self.energy += 1
                self.say(f"Добивание · {active.name} · +1 энергия", (255, 221, 150))
        return result

    def _apply_card_reaction(self, card, ops, target=None):
        if not ops or ops[-1] is not QUIETUS_PLAY:
            yield from super()._apply_card_reaction(card, ops, target)
            return
        yield from super()._apply_card_reaction(card, ops[:-1], target)
        if card.uid not in self.pending_quietus:
            return
        self.pending_quietus.remove(card.uid)
        if card not in self.used or self.result:
            return
        previous, self.quietus_card = self.quietus_card, card
        previous_light = self.quietus_light
        self.quietus_light = self.held_light.get(card.uid, 0)
        board = self.board_relics
        board_play = board.playing_card, board.move_card, board.steps
        try:
            targets = self.targets(card, "main", auto=True)
            if autoplay.is_move(card, "main"):
                target = yield from autoplay.choose_move(self, card, targets)
            else:
                linked_target = self.link_target
                if linked_target and not linked_target.alive:
                    linked_target = None
                if linked_target and card.d["main"]["target"] == "area":
                    linked_target = linked_target.cell
                target = linked_target if linked_target in targets else self.auto_target(card, "main", auto=True)
                if card.cid == "g_windseed" and targets:
                    nearest = self.garden.nearest_foe(self.hero.cell)
                    if nearest:
                        target = min(targets, key=lambda cell: cheb(cell, nearest.cell))
                if target is None and not self.is_attack(card, "main"):
                    target = next(iter(self.targets(card, "main", auto=True)), None)
            if target is None:
                reason = "нет доступной цели"
                if card.cid == "e_fallen_leaf" and self.foes():
                    if all(cheb(self.hero.cell, foe.cell) > 4 for foe in self.foes()):
                        reason = "нет врага в пределах 4 клеток"
                    else:
                        reason = "линия огня закрыта"
                self.say(f"Тишина · {card.name}: {reason}", (190, 207, 183))
                self.fx("grove_proc", key=None, card=card, text=reason)
                return
            self.used.remove(card)
            self.hand.append(card)
            self.say(f"Тишина · {card.name}", (178, 240, 199))
            before = self.played
            yield from self._show_hand_effect(card, self.play(card, "main", target, free=True, auto=True))
            if self.played > before:
                self.quietus_turn = self.turn
                self.quietus_count += 1
                source = self.link_source
                if source and any(m["key"] == "mute_knot" and m["partner"] == source.uid
                                  for m in self.journey.slots(card)) and self.once("mute_knot", 0):
                    self.energy += 1
                    self.notice("mute_knot", card=card)
            if card in self.hand:
                self.hand.remove(card)
                self.used.append(card)
        finally:
            self.quietus_card = previous
            self.quietus_light = previous_light
            board.playing_card, board.move_card, board.steps = board_play

    def linked_play(self, card):
        if "linked" not in M.card_rules(card.d):
            return
        others = [held for held in self.hand if "linked" in M.card_rules(held.d) and not self.protect_from_link(held)]
        if hasattr(self, "preview_links"):
            self.preview_links.extend((c.name, self.quietus(c)) for c in others)
        if self.has(card, "relay"):
            receiver = next((held for held in others if any(op["op"] == "damage" for op in held.d["main"]["do"])), None)
            if receiver:
                self.held_light[receiver.uid] = self.held_light.get(receiver.uid, 0) + 3
                self.notice("relay", receiver.name, card=card)
        previous = self.link_source, self.link_target
        self.link_source = card
        self.link_target = self.card_target if self.has(card, "aim_thread") and hasattr(self.card_target, "alive") else None
        before = self.quietus_count
        for held in others:
            self.hand.remove(held)
            self.place_discarded_card(held)
        try:
            for held in others:
                yield from self.card_event("discarded", held)
            yield from self.hand_relics.link(others)
        finally:
            self.link_source, self.link_target = previous
        reactions = self.quietus_count - before
        if reactions >= 2:
            self.fx("grove_chain", unit=self.hero, count=reactions)
        if self.result:
            return
        if self.has(card, "smith_thread") and self.quietus_count > before:
            if self.expansion_triggers.get(("smith_thread", 0)) != self.turn:
                yield from self.garden.choose_part()
                self.once("smith_thread", 0)
        if self.has(card, "double_stitch") and len(self.hand) < HAND_MAX:
            candidates = [held for held in others if held in self.discard and not self.quietus(held)]
            if candidates and self.once("double_stitch", 0):
                picked = yield from choose("Какую карту вернуть?", [(c.name, c) for c in candidates], required=True)
                self.discard.remove(picked)
                self.receive_card(picked)
                if hasattr(self,'back_in_hand'): self.back_in_hand(picked)
                if self.garden.fae() >= 6:
                    self.retained_card_discounts[picked.uid] = (self.turn, 1)
                self.notice("double_stitch", picked.name, card=card)
        if others and not self.result and self.has(card, "spool") and self.garden.trigger_turn.get("spool") != self.turn:
            if self.garden.retrieve((self.discard,), lambda c: "linked" in M.card_rules(c.d) and not self.quietus(c)):
                self.garden.trigger_turn["spool"] = self.turn
                self.notice("spool")

    def has(self, card, key):
        return isinstance(card, M.Card) and any(m["key"] == key for m in self.journey.slots(card))

    def notice(self, key, detail="", *, card=None):
        self.last_seal = SEALS[key].name + (f" · {detail}" if detail else "")
        self.say(self.last_seal, (165, 235, 190))
        if card is None:
            carriers = [c for c in self.run.deck if self.has(c, key)]
            card = carriers[0] if len(carriers) == 1 else None
        self.fx("grove_proc", key=key, card=card, text=self.last_seal)

    def gain_fae(self, n):
        gain = super().gain_fae(n)
        if gain > 0:
            for card in self.hand:
                if self.has(card, "charge"):
                    self.held_light[card.uid] = self.held_light.get(card.uid, 0) + gain
                    self.notice("charge", f"{card.name} +{self.held_light[card.uid]}")
        return gain

    def card_damage_buff(self, unit, card, *, consume=False):
        base = super().card_damage_buff(unit, card, consume=consume)
        if consume:
            return base + self.held_light.pop(card.uid, 0)
        return base + self.held_light.get(card.uid, 0)

    def move_value(self, u, key, card=None):
        value = super().move_value(u, key, card)
        value += int(self.has(card, "stride") and u is card.d["main"])
        if card is not None and self.techniques:
            value += self.techniques.move_order_bonus(card)
        return max(1, value)

    def vfx(self, u, sid, name, target=None, center=None, radius=0, tag=None, *, effect_only=False,
            empowered=False, line=()):
        card = self.run_relics.active_card
        look = None
        if self.journey.hero == "merc" and u is self.hero and card is not None and sid and not effect_only:
            from ui.grove_merc_spells import visual_for
            look = visual_for(card, sid)
        elif card and u is self.hero:
            if card.cid in C.CLASSIC_CASTS and (name == card.name or card.cid == "e_link_break"):
                look = card.cid
            elif effect_only:
                look = C.CAST_CUES.get(card.cid)
                if look is None and target is not None:
                    look = C.CAST_VISUALS.get(card.cid)
            if look == "fallen_leaf" and card is self.quietus_card and self.quietus_light > 0:
                empowered = True
        return super().vfx(u, sid, name, target, center, radius, tag, effect_only=effect_only,
                           empowered=empowered, line=line, visual=look)

    def proc_card(self, c):
        """Автопроигрыш верхней карты (например, «Аккорд»): перемещение выбирает игрок."""
        if not autoplay.is_move(c, "main"):
            yield from super().proc_card(c)
            return
        if c not in self.hand:
            self.hand.append(c)
        old = self._free_cast, self._free_cast_card
        self._free_cast, self._free_cast_card = True, c
        try:
            options = self.targets(c, "main", auto=True)
            if options:
                target = yield from autoplay.choose_move(self, c, options)
                if target in options:
                    yield from self.play(c, "main", target, free=True, auto=True)
        finally:
            self._free_cast, self._free_cast_card = old
            if c in self.hand:
                self.hand.remove(c)
                self.discard.append(c)

    def play(self, card, mode, target, free=False, auto=False):
        resolved = target[1] if self.is_spot(target) else target
        previous = self.moon_target, self.card_target
        saved_heat, saved_hand = self.heat_before, self.pyro_hand
        previous_heat = self.heat_at_play
        previous_silver = getattr(self, "silver_before_play", None)
        self.silver_before_play = self.hero.ds.get("silver", 0)
        previous_charge = getattr(self, "charge_before_play", None)
        self.charge_before_play = self.hero.ds.get("charge", 0)
        self.heat_at_play = self.hero.ds["heat"] if mode == "main" and self.alloy.progress else None
        if mode == "main" and pyro_cards.is_spell(card):
            self.heat_before = self.hero.ds["heat"]
            self.pyro_hand = pyro_hand.Hand.before(self, card)
        self.moon_target = resolved if mode == "main" and self.has(card, "moon") else None
        self.card_target = resolved if mode == "main" else None
        kit = self.hunter_kit
        if kit:
            hand_size = len(self.hand)
            saved = kit.card, kit.previous
            kit.card, kit.previous = (card if mode == "main" else None), kit.t.last_shot
            kit.last_cell = self.hero.cell
        try:
            before = self.played
            state = self.techniques.snapshot(card, resolved) if self.techniques and mode == "main" else None
            kills = self.techniques.kills if state else 0
            start = self.hero.cell
            trail = None
            if self.trail_turn != self.turn and card.d[mode]["target"] in ("cell_step", "cell_dash"):
                trail = next((c.d["main"]["trail"] for c in self.hand if c.d["main"].get("trail")), None)
            yield from super().play(card, mode, target, free=free, auto=auto)
            target = resolved
            if self.opposition and card.uid in self.opposition.swallowed:
                yield from self.opposition.after_card(card, target, start, before+1)
                return
            if mode == "main" and self.played > before and not self.result:
                use = card.d["main"]
                if use.get("target") == "hand_other" and any(
                        o.get("op") in HAND_BUFF_OPS for o in use.get("do", ())):
                    self.rank_event("hand_buff")
            if state and card.uid in self.techniques.moon_returns:
                self.techniques.moon_returns.discard(card.uid)
                if len(self.hand) < HAND_MAX:
                    for pile in (self.used, self.discard):
                        if card in pile:
                            pile.remove(card)
                            self.receive_card(card)
                            if hasattr(self.techniques, "preview_returns"):
                                self.techniques.preview_returns.append(card.name)
                            break
            if trail and self.hero.cell != start and self.trail_turn != self.turn and not self.result:
                self.trail_turn = self.turn
                if self.free(start) and start not in self.traps and start not in self.field_tiles:
                    if trail == "flag" and self.company:
                        self.company.plant(start, "temper")
                    else:
                        self.field_tiles[start] = trail, 2
            if mode == "main" and self.played > before and not self.result:
                arsenal.resolve_field(self, card.d["main"], target)
                if self.forge and pyro_cards.is_spell(card):
                    yield from self.forge.play(card, target, start, self.pyro_hand)
            if state and self.techniques.kills > kills and "kill_return" in card.tag_ids:
                self.techniques.recall()
            if state and self.played > before and not self.result:
                yield from self.techniques.played(card, target, state)
                if self.company and not self.result:
                    yield from self.company.play(card, target, start)
                if kit and not self.result:
                    yield from kit.played_card(card, target, hand_size)
            self.alloy.deliver(self)
            if self.journey.hero != "elf" and mode == "main" and self.played > before and not self.result:
                for mark in self.journey.slots(card):
                    key = mark["key"]
                    if key not in SIGILS or not self.once(key, card.uid):
                        continue
                    if key in ("bracelet", "tracker", "ashfall", "blade", "breaker"):
                        self.gain_shield(self.hero, 4 if key in ("breaker", "blade") else 5)
                    if key in ("advance", "scope", "ashfall", "tempo", "breaker"):
                        self.draw(1)
                    if key in ("coal", "tempo"):
                        self.hero.ds["heat"] = min(self.hero_def.get("heat_max", 12), self.hero.ds["heat"]+1)
                    if key == "echo":
                        self.energy += 1
                    self.notice(key, card=card)
            if self.opposition and not self.result:
                if mode == "main" and self.played > before:
                    yield from self.opposition.after_card(card, target, start, before+1)
                yield from self.opposition.moved(start)
        finally:
            if kit:
                kit.card, kit.previous = saved
            self.heat_at_play = previous_heat
            self.heat_before, self.pyro_hand = saved_heat, saved_hand
            self.moon_target, self.card_target = previous
            if previous_silver is None:
                self.__dict__.pop("silver_before_play", None)
            else:
                self.silver_before_play = previous_silver
            if previous_charge is None:
                self.__dict__.pop("charge_before_play", None)
            else:
                self.charge_before_play = previous_charge

    def play_condition(self, when, tgt, ctx):
        ctx = ctx or {}
        if when["k"] == "fracture" and tgt in ctx.get("fractured_before_hit", {}):
            return ctx["fractured_before_hit"][tgt]
        if when["k"] == "rooted" and tgt in ctx.get("rooted_before_hit", {}):
            return ctx["rooted_before_hit"][tgt]
        if when["k"] == "guarded" and tgt in ctx.get("guarded_before_hit", {}):
            return ctx["guarded_before_hit"][tgt]
        if when["k"] == "bleeding" and tgt in ctx.get("bleeding_before_hit", {}):
            return ctx["bleeding_before_hit"][tgt]
        # Удар снимает Метку до проверки добавочных действий печати.
        if when["k"] == "marked" and tgt in ctx.get("marked_before_hit", {}):
            return ctx["marked_before_hit"][tgt]
        return super().play_condition(when, tgt, ctx)

    def met(self, c, tgt=None, before=None, ctx=None):
        if c["k"] == "had_lead" and ctx and "had_lead" not in ctx and ctx.get("card"):
            return ctx["card"].uid in self.lead_discounts
        if c["k"] == "inspiration" and self.techniques:
            card = (ctx or {}).get("card")
            return bool(card and ctx.get("inspired", card.uid in self.techniques.inspired))
        if c["k"] == "moon_phase" and self.techniques:
            return self.techniques.moon >= c["n"]
        if c["k"] == "formation" and self.techniques:
            card = (ctx or {}).get("card")
            return bool(card and ctx.get("series_rank", self.techniques.position(card)) == c["n"])
        if c["k"] == "switch_target" and self.techniques:
            return self.techniques.switching(tgt, ctx)
        if c["k"] == "mom_spent":
            return self.hero.ds.get("mom_spent_turn") == self.turn
        if c["k"] == "silver_before":
            silver = getattr(self, "silver_before_play", self.hero.ds.get("silver", 0))
            return silver >= c.get("n", 1)
        if c["k"] == "charge_before":
            return getattr(self, "charge_before_play", self.hero.ds.get("charge", 0)) >= c.get("n", 1)
        if c["k"] == "strength":
            return self.hero.ds.get("strength", 0) >= c.get("n", 1)
        if c["k"] == "no_charge":
            return self.hero.ds.get("charge", 0) == 0
        return super().met(c, tgt, before, ctx)

    def cond_extras(self, ctx, tgt, area=False):
        card = ctx.get("card")
        # У линии добор идёт один раз за выстрел.
        # У Разрушения толчок нужен каждой цели, защита — один раз.
        if not area or not card or not (card.cid == "gh_line" or card.cid.startswith("gm_")):
            yield from super().cond_extras(ctx, tgt, area)
            return
        from deck.battle import ONCE
        done = ctx.setdefault("grove_once", set())
        for i, cond in enumerate(ctx.get("conds", ())):
            if not cond.get("do") or not self.play_condition(cond["when"], tgt, ctx):
                continue
            if not (yield from self.pay_cond(cond, ctx)):
                continue
            once = ONCE
            local = card.cid == "gh_line" or cond["when"]["k"] == "fracture"
            ops = [op for op in cond["do"] if op["op"] not in once or (local and i not in done)]
            done.add(i)
            yield from self.apply(self.hero, ops, tgt, dict(ctx, conds=[]))

    def apply(self, src, ops, tgt, ctx=None):
        ctx = {} if ctx is None else ctx
        card = ctx.get("card")
        if (self.techniques and self.techniques.active("gm_fervour") and src is self.hero
                and tgt is not None and getattr(tgt, "team", None) != self.hero.team):
            ops = [dict(o, n=o.get("n", 0) + 1) if o.get("op") == "bleed" else o for o in ops]
        if card and card.cid == "gm_drill_last_word" and src is self.hero:
            ops = [dict(o, n=o["n"] + src.max_hp - src.hp) if o["op"] == "damage" else o for o in ops]
        kit = self.hunter_kit
        if kit and card and tgt is not None and src is self.hero:
            if card.cid == "gh_hunt_final":
                ops = [dict(o, n=o["n"] + 4*kit.played) if o["op"] == "damage" else o for o in ops]
            if card.cid in ("arrow_venom", "arrow_infect", "arrow_signal", "arrow_tear", "arrow_plague"):
                seen = ctx.setdefault("status_shots", set())
                if tgt not in seen:
                    seen.add(tgt)
                    poisoned = bool(tgt.ds["poison"])
                    if tgt not in self.techniques.dummies:
                        if card.cid == "arrow_tear":
                            self.techniques.bleed_hit(tgt, spend=True)
                            ops = [dict(op="bleed", n=4), *ops]
                        yield from super().apply(src, ops, tgt, ctx)
                    yield from kit.status_shot(tgt, poisoned)
                    return
            if card.d["main"].get("preserve") and any(o["op"] in ("clear_poison", "poison_burst") for o in ops):
                saved = tgt.ds["poison"] // 4
                yield from super().apply(src, ops, tgt, ctx)
                if tgt.alive:
                    tgt.ds["poison"] += saved
                    self._icons(tgt)
                return
        if card and self.techniques and any("wound" in o for o in ops):
            for o in ops:
                if self.result:
                    break
                if "wound" in o:
                    yield from self.techniques.wound_effect(o["wound"], tgt, ctx)
                else:
                    yield from self.apply(src, [o], tgt, ctx)
            return
        track = (ctx or {}).get("moon_progress")
        blood = tgt.ds.get("bleed", 0) if track and hasattr(tgt, "ds") else None
        if card and card.cid.startswith("gm_") and hasattr(tgt, "ds"):
            ctx.setdefault("fractured_before_hit", {}).setdefault(tgt, bool(tgt.ds.get("fracture")))
            ctx.setdefault("rooted_before_hit", {}).setdefault(tgt, bool(tgt.ds.get("root")))
            ctx.setdefault("guarded_before_hit", {}).setdefault(tgt, tgt.shield > 0)
            ctx.setdefault("bleeding_before_hit", {}).setdefault(tgt, bool(tgt.ds.get("bleed")))
        if card and card.cid.startswith("gh_") and hasattr(tgt, "ds") and any(o["op"] == "damage" for o in ops):
            ctx.setdefault("marked_before_hit", {})[tgt] = bool(tgt.ds.get("mark"))
        if (src is self.hero and card and pyro_cards.is_spell(card)
                and self.heat_before is not None and not ctx.get("pyro_resolved")):
            yield from pyro.resolve(self, card, ops, tgt, ctx)
            return
        style = C.ATTACK_VISUALS.get(card.cid) if card else None
        if (self.journey.hero == "elf" and style is None and card and tgt is not None and hasattr(tgt, "cell") and cheb(src.cell, tgt.cell) > 1
                and card.d["main"].get("target") == "enemy" and (card.d["main"].get("range") or 0) > 1):
            style = "distant"
        if style and not ctx.get("damage_visual"):
            ctx["damage_visual"] = (style, src)
        push = (tgt is self.moon_target and self.has(card, "moon") and src is self.hero and getattr(tgt, "alive", False)
                and tgt.team != src.team and cheb(src.cell, tgt.cell) == 2
                and any(op["op"] == "damage" for op in ops))
        if src is self.hero and any("grove" in op for op in ops) and card is not None:
            for op in ops:
                if self.result:
                    break
                if "grove" in op:
                    yield from self.expanded_effect(op["grove"], tgt, ctx)
                else:
                    yield from super().apply(src, [op], tgt, ctx)
        else:
            yield from super().apply(src, ops, tgt, ctx)
        if blood is not None and tgt.ds.get("bleed", 0) > blood:
            track[0] = True
        if self.techniques and ctx and ctx.get("center") in self.traps:
            for op in ops:
                if op["op"] == "trap":
                    yield from self.techniques.place(ctx["center"], op)
                    if kit and card and card.d["main"].get("soil"):
                        kit.soil.add(ctx["center"])
        if push and tgt.alive and not self.result:
            self.notice("moon")
            yield from self.push(src, tgt, 1, card=card)
