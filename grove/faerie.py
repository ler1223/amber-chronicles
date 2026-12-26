"""Временные состояния лесных карт существуют только внутри одного боя."""

from collections import defaultdict
from itertools import combinations
from sim.grid import cheb
from deck import model as M
from deck.battle import HAND_MAX
from .combat import GroveGarden
from .content import UNIVERSAL
from .expansion import choose, is_part, cell_name
from .faerie_cards import CARDS


def select(title, items, required=True):
    options = [(c.name, c) for c in items]
    if not required and options:
        from deck.relic_choice import RelicChoice

        return (yield RelicChoice(title, options))
    return (yield from choose(title, options, required=required))


class ForestGarden(GroveGarden):
    sharing = False

    def sow(self, cell, kind, name, payload=None):
        p = self.spawn_plant("glowing_moss", cell, inherit=False)
        p.forest = kind
        p.obj["growth_art"] = ("forest_" + kind, 2 if kind == "mirror" else 1)
        p.name = p.obj["name"] = name
        p.payload = payload
        return p

    def plant_destroyed(self, u):
        if getattr(u, "forest", None) == "seed":
            self.b.discard.append(u.payload)
        super().plant_destroyed(u)

    def beast_died(self, u):
        super().beast_died(u)
        if getattr(u, "cargo", None):
            self.b.give(u.cargo)
            u.cargo = None
        if self.b.has_mod("faerie_migration") and not getattr(u, "reborn", False):
            self.sow(u.cell, "rebirth", "Лунная колыбель", u)

    def grow_plant(self, u, n=1):
        share = not self.sharing and u in self.growing() and self.b.has_mod("faerie_heart")
        others = self.growing() if share else []
        yield from super().grow_plant(u, n)
        if share:
            self.sharing = True
            try:
                for p in others:
                    if p is not u and p in self.growing():
                        yield from self.grow_plant(p)
            finally:
                self.sharing = False

    def mature(self, p):
        if not p.alive or p.mature:
            return
        b = self.b
        kind = getattr(p, "forest", None)
        if not kind:
            yield from super().mature(p)
        else:
            p.mature = True
            b.fx("plant_mature", unit=p)
            if kind != "mirror":
                self.plants.remove(p)
                p.alive = False
            if kind == "seed":
                yield from b.cast_stored(p.payload, 1 + 0.25 * (self.fae() // 4), p.cell)
            elif kind == "rebirth":
                u = p.payload
                if u.beast in self.beasts:
                    b.gain_fae(2)
                else:
                    u.alive = u.reborn = True
                    u.hp = u.max_hp if self.fae() >= 8 else max(1, u.max_hp // 2)
                    b.c._place(u, p.cell, 0)
                    self.beasts[u.beast] = u
                    b.flare("f_migration", p.cell)
            yield from self.plant_matured(p.cell)
        if b.has_mod("faerie_heart"):
            b.gain_fae(1)
            if self.fae() >= 8 and b.once("heart_energy", 0):
                b.energy += 1
        for c in list(b.grafts):
            if c in b.discard + b.used and len(b.hand) < HAND_MAX and b.once("graft", c.uid):
                b.recover(c)
                b.retained_card_discounts[c.uid] = (b.turn, 1)

    def end_turn(self):
        if self.b.has_mod("faerie_heart"):
            # Natural growth is simultaneous. Only the original plants share it.
            plants = self.growing()
            for p in plants:
                if len(plants) > 1 and p in self.growing():
                    yield from super().grow_plant(p, len(plants) - 1)
        yield from super().end_turn()
        for u in list(self.beasts.values()):
            if getattr(u, "fleeting", False):
                self.beasts.pop(u.beast, None)
                u.alive = False

    def companion(self, kind, name, hp):
        b = self.b
        fae = self.fae()
        dmg = (4 + fae) if kind == "hopper" else (2 + fae // 3)
        u = self.beasts.get(kind)
        if not u:
            cell = self.free_near(b.hero.cell)
            if not cell:
                return
            proto = dict(
                name=name,
                label=name[:2],
                color=(140, 230, 195),
                role="summon",
                hp=hp,
                move_time=0.5,
                attack=dict(damage=dmg, range=1, cooldown=1.0),
            )
            u = b.c._spawn(b.hero.team, "forest_" + kind, proto, cell)
            b._setup(u, dict(name=name, hp=hp))
            u.summon = True
            u.beast = kind
            u.cargo = None
            u.summon_fae = fae
            u.thr = 6
            u.dmg = dmg
            self.beasts[kind] = u
            b.c.emit("summon", unit=u, owner=b.hero)
        u.hp = u.max_hp = hp
        u.dmg = dmg
        b.fx("elf_effect", unit=u, look="summon")
        return u


class ForestBattle:
    garden_type = ForestGarden

    def setup_forest(self):
        self.seeds = []
        self.grafts = set()
        self.backward = set()
        self.bonds = {}
        self.chorus = []
        self.ages = defaultdict(int)
        self.snares = {}
        self.returned = {}
        self.woven = False
        self.forest_path = []
        self.free_source = None
        self.stored_targets = None
        self.resolving = set()
        self.inherited = {}
        self.equinox = False
        self.equinox_uses = {"light": 0, "dark": 0}

    def flare(self, key, cell=None, start=None):
        self.fx("grove_spell", spell=key, cell=start or self.hero.cell, dest=cell or self.hero.cell)

    def give(self, c):
        if len(self.hand) < HAND_MAX:
            self.receive_card(c)
        else:
            self.discard.append(c)

    def token(self, cid=UNIVERSAL):
        return self.run.attach_card(M.Card(cid, self.run.defs))

    def replica(self, c, cost=None):
        other = self.token(c.cid)
        other.base = dict(c.base, cost=c.cost if cost is None else cost, token=True)
        other.added_tags = c.added_tags
        other.heat_payment = c.heat_payment
        other.temporary_rules = other.temporary_rules | {"ephemeral"}
        other._d = None
        other.forest_copy = True
        other.grove_blueprint = getattr(c, "grove_blueprint", None)
        self.runes[other.uid] = set(self.keys(c))
        return other

    def is_attack(self, card, mode):
        if mode == "main" and card.cid in ("f_chase", "f_leaf", "f_surround", "f_equinox_blade"):
            return True
        return super().is_attack(card, mode)

    def back_in_hand(self, c):
        self.returned[c.uid] = self.turn
        if "homing" in self.keys(c) and self.once("homing", c.uid):
            self.flare("homing")
            self.gain_fae(2)
            self.retained_card_discounts[c.uid] = (self.turn, 1)

    def recover(self, c):
        for pile in (self.discard, self.used):
            if c in pile and len(self.hand) < HAND_MAX:
                pile.remove(c)
                self.give(c)
                self.back_in_hand(c)
                return True

    def targets(self, card, mode, auto=False):
        if card is self.free_source and self.stored_targets is not None and mode == "main":
            return self.stored_targets
        ts = super().targets(card, mode, auto=auto)
        if not ts or mode != "main":
            return ts
        cid = card.cid
        if cid == "f_snare":
            return [p for p in ts if p not in self.snares] if any(map(is_part, self.hand)) else []
        if cid == "f_seed" and len(self.hand) < 2:
            return []
        if cid == "f_trail" and not self.garden.beasts:
            return []
        if cid == "f_queen" and self.garden.fae() < 3:
            return []
        if cid == "f_salvage":
            return [c for c in ts if hasattr(c, "grove_parts") and not getattr(c, "rebuilt", False)]
        if cid == "f_twins":
            ts = [c for c in ts if c not in self.bonds]
            return ts if len(ts) >= 2 else []
        return ts

    def cast_stored(self, c, power=1, origin=None, manual=False):
        from . import autoplay
        if c in self.resolving or self.result or self.depth >= 8:
            if c not in self.hand + self.discard + self.used + self.draw_pile + self.exhaust + self.powers:
                self.discard.append(c)
            return
        old, previous_targets = self.free_source, self.stored_targets
        self.stored_targets = None
        self.free_source = c
        try:
            ts = self.targets(c, "main", auto=True)
            aim = c.d["main"]["target"]
            if origin and aim == "enemy" and not self.attacks_locked(c):
                reach = c.d["main"].get("range", 1)
                ts = sorted(
                    [
                        u
                        for u in self.foes()
                        if cheb(origin, u.cell) <= reach
                        and self.los(origin, u.cell)
                        and (not u.ds.get("veil") or cheb(origin, u.cell) <= 1)
                    ],
                    key=lambda u: cheb(u.cell, origin),
                )
            if origin and aim == "plant":
                ts = [
                    p
                    for p in self.c.grid.cells
                    if 0 < cheb(origin, p) <= c.d["main"].get("range", 4) and self.free(p)
                ]
            if origin and aim == "area":
                ts = [p for p in self.c.grid.cells if cheb(origin, p) <= c.d["main"].get("range", 4)]
                ts.sort(
                    key=lambda p: -sum(cheb(p, f.cell) <= self.effect_radius(c.d["main"]) for f in self.foes())
                )
            self.stored_targets = ts
            if aim.startswith("hand_") and c.d["main"].get("count", 1) > 1:
                ts = list(combinations(ts, c.d["main"]["count"]))
            if not ts:
                self.say("Нет цели · " + c.name, (220, 200, 160))
                if c not in self.hand + self.discard + self.used + self.draw_pile:
                    self.discard.append(c)
                return
            if autoplay.is_move(c, "main"):
                target = yield from autoplay.choose_move(self, c, ts)
            else:
                target = ts[0]
                if manual and len(ts) > 1:

                    def label(t):
                        if isinstance(t, tuple) and hasattr(t[0], "cid"):
                            return " + ".join(x.name for x in t)
                        if isinstance(t, tuple):
                            return cell_name(t)
                        return t.name + " · " + cell_name(t.cell) if hasattr(t, "cell") else t.name

                    target = yield from choose("Цель · " + c.name, [(label(t), t) for t in ts], required=True)
            for pile in (self.used, self.draw_pile, self.discard):
                if c in pile:
                    pile.remove(c)
            if c not in self.hand:
                self.hand.append(c)
            previous = self.factor
            self.factor *= power
            self.resolving.add(c)
            try:
                if origin:
                    self.flare("f_seed", getattr(target, "cell", origin), origin)
                yield from self.play(c, "main", target, free=True, auto=True)
            finally:
                self.factor = previous
                self.resolving.remove(c)
        finally:
            self.free_source, self.stored_targets = old, previous_targets

    def _enter(self, u, p):
        super()._enter(u, p)
        if u.alive and u.team != self.hero.team and p in self.snares:
            c, _ = self.snares.pop(p)
            self.flare("f_snare", p)
            self.hurt(u, 8 + 2 * self.garden.fae(), self.hero, "spell")
            u.ds["root"] = max(u.ds["root"], 1)
            self.give(c)

    def magpie(self):
        parts = [c for c in self.discard if is_part(c)]
        if parts:
            self.recover(self.rng.choice(parts))
        else:
            self.draw(1)

    def command(self, u, foe=None, bonus=0):
        g = self.garden
        if not u.alive:
            return
        if u.beast == "magpie" and foe is None:
            self.magpie()
        yield from g.beast_action(u, foe, bonus)

    def forest_start(self):
        if self.journey.hero != "elf":
            return
        for p, (c, expires) in list(self.snares.items()):
            if self.turn >= expires:
                self.snares.pop(p)
                self.give(c)
        if "magpie" in self.garden.beasts:
            self.magpie()
        chorus, self.chorus = self.chorus, []
        for c in chorus:
            self.give(self.replica(c, max(0, c.cost - 1)))
        pending, self.seeds = self.seeds, []
        for c in pending:
            yield from self.cast_stored(c, manual=True)
        yield from self.equinox_start()

    def advance(self):
        for c in self.hand:
            if "Прорастание" in c.tag_ids or getattr(c, "living", False):
                self.ages[c.uid] = min(3, self.ages[c.uid] + 1)
                if "sprouting" in self.keys(c):
                    self.flare("sprouting")

    def assembly(self, parts, w):
        w.components = parts
        w.stage = max((self.ages[p.uid] for p in parts if getattr(p, "living", False)), default=0)
        if w.stage:
            self.bonus[w.uid] += 5
        if self.woven:
            self.gain_shield(self.hero, 5 + self.garden.fae())
            self.woven = False
        old = next((p.salvaged for p in parts if hasattr(p, "salvaged")), None)
        if old:
            w.rebuilt = True
            w.base = old.base
            w._d = None
            self.bonus[w.uid] = self.bonus[old.uid]
            w.stage = old.stage
            self.runes[w.uid] = set(self.keys(old))
        if w.stage >= 3:
            echo = self.replica(w)
            self.half.add(echo.uid)
            self.bonus[echo.uid] = self.bonus[w.uid]
            self.give(echo)

    def linked_play(self, card):
        others = [c for c in self.hand if "linked" in M.card_rules(c.d) and not self.protect_from_link(c)]
        n = self.quietus_count
        yield from super().linked_play(card)
        if "linked" not in M.card_rules(card.d) or not others or self.result:
            return
        if self.has_mod("faerie_shuttle") and self.once("shuttle", 0):
            self.give(self.token())
            self.woven |= self.quietus_count > n
            self.flare("f_shuttle")
        for c in others:
            if c in self.backward and self.once("reverse_thread", c.uid) and self.recover(c):
                self.gain_fae(1)

    def forest_after(self, c, target):
        if self.journey.hero != "elf" or self.echoing:
            return
        g = self.garden
        k = self.keys(c)
        if c is self.quietus_card:
            if c.cid == "f_leaf" and c in self.used:
                self.used.remove(c)
                self.draw_pile.append(c)
            if (
                c.cid != "f_song"
                and self.has_mod("faerie_song")
                and not getattr(c, "forest_copy", False)
                and len(self.chorus) < 3
            ):
                self.chorus.append(c)
        if c in self.grafts and g.growing():
            yield from g.grow_plant(min(g.growing(), key=lambda p: cheb(p.cell, self.hero.cell)))
        if self.is_attack(c, "main") and not getattr(c, "forest_copy", False):
            for p in list(g.plants):
                if getattr(p, "forest", None) == "mirror" and p.mature and self.once("bloom", id(p)):
                    copy = self.replica(c)
                    yield from self.cast_stored(copy, min(1, 0.5 + 0.1 * (g.fae() // 2)), p.cell)
        if "moon_echo" in k and g.fae() >= 4 and self.once("moon_echo", c.uid):
            self.flare("moon_echo")
            yield from self.repeat(c, target, 0.5)
        if "nesting" in k and self.hand:
            stored = yield from select("Гнездо · отложить до следующего хода", self.hand, False)
            if stored:
                self.hand.remove(stored)
                self.seeds.append(stored)
                self.flare("nesting")
        for peer, trigger, power, piles in (
            (self.bonds.get(c), "twins", min(1, 0.5 + g.fae() * 0.05), self.hand + self.discard + self.draw_pile),
            (self.partners.get((c.uid, "star_wax")), "star_wax", 0.5, self.hand),
        ):
            if peer and peer not in self.resolving and peer in piles and self.once(trigger, min(c.uid, peer.uid)):
                self.flare("f_twins" if trigger == "twins" else trigger)
                yield from self.cast_stored(peer, power, manual=True)
        self.ages.pop(c.uid, None)
        if self.equinox and not self.result:
            yield from self.equinox_after(c)

    # ---------- петля «Расколотого клинка» ----------

    def equinox_sparks(self):
        return sum(c.cid == "f_equinox_spark" for c in self.hand)

    def equinox_give(self, cid):
        if any(c.cid == cid for c in self.hand):
            return None
        card = self.token(cid)
        if len(self.hand) < HAND_MAX:
            self.receive_card(card)
        else:
            self.discard.append(card)
        return card

    def equinox_prune(self):
        tokens = ("f_equinox_light", "f_equinox_dark", "f_equinox_spark", "f_equinox_blade")
        for pile in (self.draw_pile, self.discard, self.used, self.exhaust):
            for c in list(pile):
                if c.cid in tokens:
                    pile.remove(c)
        for cid in ("f_equinox_light", "f_equinox_dark"):
            extra = [c for c in self.hand if c.cid == cid]
            for c in extra[1:]:
                self.hand.remove(c)
        sparks = [c for c in self.hand if c.cid == "f_equinox_spark"]
        for c in sparks[5:]:
            self.hand.remove(c)

    def equinox_start(self):
        self.equinox_uses = {"light": 0, "dark": 0}
        if not self.equinox:
            return
        self.equinox_prune()
        if not any(c.cid == "f_equinox_blade" for c in self.hand):
            self.equinox_give("f_equinox_light")
            self.equinox_give("f_equinox_dark")
        yield from self.equinox_check()

    def equinox_after(self, card):
        kind = "light" if self.is_attack(card, "main") else "dark"
        cid = "f_equinox_light" if kind == "light" else "f_equinox_dark"
        half = next((c for c in self.hand if c.cid == cid), None)
        if half is not None and self.equinox_uses[kind] < 2:
            self.equinox_uses[kind] += 1
            yield from self._show_hand_effect(half, self.equinox_trigger(half, kind))
        yield from self.equinox_check()

    def equinox_trigger(self, half, kind):
        self.say("Грань " + ("Света" if kind == "light" else "Тени"), (220, 235, 255))
        self.fx("echo", unit=self.hero, uid=half.uid)
        if kind == "light":
            foes = [f for f in self.foes() if f.alive and cheb(f.cell, self.hero.cell) <= 6
                    and self.los(self.hero.cell, f.cell) and not f.ds.get("veil")]
            if foes:
                target = min(foes, key=lambda f: (cheb(f.cell, self.hero.cell), f.hp))
                yield from self.strike(self.hero, target, 2, "spell", anim=False)
        else:
            self.gain_shield(self.hero, 2)
        if self.equinox_sparks() < 5 and len(self.hand) < HAND_MAX:
            spark = self.token("f_equinox_spark")
            self.receive_card(spark)
            self.fx("created", unit=self.hero, uid=spark.uid)
            self.say("Звёздная пыльца: " + str(self.equinox_sparks()), (235, 225, 160))

    def equinox_check(self):
        if not self.equinox or self.result:
            return
        lights = [c for c in self.hand if c.cid == "f_equinox_light"]
        darks = [c for c in self.hand if c.cid == "f_equinox_dark"]
        if not lights or not darks:
            return
        if any(c.cid not in ("f_equinox_light", "f_equinox_dark", "f_equinox_spark") for c in self.hand):
            return
        sparks = [c for c in self.hand if c.cid == "f_equinox_spark"]
        parts = [*lights, *darks, *sparks]
        for c in parts:
            self.hand.remove(c)
        n = min(5, len(sparks))
        blade = self.equinox_blade(n)
        self.receive_card(blade)
        self.fx("merge_weapon", unit=self.hero, parts=parts, weapon=blade, dur=0.6)
        self.flare("f_equinox", self.hero.cell)
        self.say(f"Клинок равноденствия собран · пыльца {n}", (220, 240, 180))
        yield ("wait", 0.35)

    def equinox_blade(self, n):
        cid = "f_equinox_blade"
        base = dict(self.run.defs[cid])
        main = dict(base["main"])
        main["do"] = [dict(o) for o in main["do"]]
        for op in main["do"]:
            if op.get("op") == "note":
                op["text"] = f"Звёздной пыльцы: {n}. Нанести {4 + 3 * n} урона."
        base["main"] = main
        blade = M.Card(cid, {cid: base})
        blade.equinox_sparks = n
        return self.run.attach_card(blade)

    def has_mod(self, mod):
        if mod and mod.startswith("faerie_"):
            return any((c.d["main"].get("power") or {}).get("forest") == mod for c in self.powers)
        return super().has_mod(mod)

    def fae_cap(self):
        return max(super().fae_cap(), 16 if getattr(self, "queen_cap", False) else 0)

    def time_group(self, k):
        if k == "garden":
            yield from self.garden.grow_all_plants()
        elif k == "beasts":
            for u in list(self.garden.beasts.values()):
                if self.result:
                    break
                yield from self.command(u)
        elif k == "age":
            self.advance()
        else:
            for c in self.hand[:]:
                if "retain" in M.card_rules(c.d) or c.uid in self.temporary_retain:
                    yield from self.card_event("retained", c)
                    self.hand_relics.retained(c)
                    yield from self.board_relics.retained(c)
                    yield from self.items.fire("retained", card=c)

    def wish(self):
        g = self.garden
        count = min(4, (g.fae() + 1) // 4)
        if not count:
            return
        self.spend_fae(4 * count - 1)
        self.gain_shield(self.hero, 6 * count)
        options = {
            "Жизнь · созреют все растения": "life",
            "Охота · звери действуют": "hunt",
            "Сотворение · 2 универсальные детали": "make",
            "Воспоминание · верни до 2 карт": "back",
            "Отражение · бесплатная копия": "copy",
            "Тишина · сыграй до 3 карт из сброса": "quiet",
        }
        for n in range(count):
            if self.result:
                return
            opts = [
                (label, k)
                for label, k in options.items()
                if {
                    "life": g.growing(),
                    "hunt": g.beasts,
                    "make": True,
                    "back": self.discard and len(self.hand) < HAND_MAX,
                    "copy": self.hand and len(self.hand) < HAND_MAX,
                    "quiet": any(self.quietus(c) for c in self.discard),
                }[k]
            ]
            if not opts:
                return
            key = yield from choose(f"Желание {n+1} из {count}", opts, required=True)
            del options[next(s for s in options if options[s] == key)]
            if key == "life":
                for p in g.growing():
                    yield from g.grow_plant(p, 10)
            elif key == "hunt":
                yield from self.time_group("beasts")
            elif key == "make":
                for _ in range(2):
                    self.give(self.token())
            elif key == "back":
                for _ in range(2):
                    if len(self.hand) >= HAND_MAX:
                        break
                    c = yield from select("Вернуть в руку", self.discard)
                    if c:
                        self.recover(c)
            elif key == "copy":
                self.give(self.replica((yield from select("Бесплатная копия", self.hand)), 0))
            else:
                for _ in range(3):
                    c = yield from select("Тишина", [c for c in self.discard if self.quietus(c)], False)
                    if not c:
                        break
                    old = self.quietus_card
                    self.quietus_card = c
                    try:
                        yield from self.cast_stored(c)
                    finally:
                        self.quietus_card = old

    def expanded_effect(self, key, tgt, ctx):
        c = ctx["card"]
        if key == "f_equinox_blade":
            n = min(5, getattr(c, "equinox_sparks", 0))
            self.flare("f_equinox", getattr(tgt, "cell", None))
            yield ("wait", 0.15)
            if tgt is not None and tgt.alive:
                yield from self.strike(self.hero, tgt, 4 + 3 * n, "spell", anim=False)
            return
        if key not in CARDS:
            yield from super().expanded_effect(key, tgt, ctx)
            return
        g = self.garden
        f = g.fae()
        h = self.hero
        cell = ctx.get("center") if not ctx.get("hand_targets") else None
        self.flare(key, getattr(tgt, "cell", cell))
        yield ("wait", 0.22)
        selected = ctx.get("hand_targets", ())
        if key == "f_wings":
            self.gain_fae(2)
            self.gain_shield(h, 3 + (g.fae() // 2 if c is self.quietus_card else 0))
        elif key == "f_snare":
            part = yield from select("Деталь ловушки", [a for a in self.hand if is_part(a)])
            if part:
                self.hand.remove(part)
                self.snares[cell] = (part, self.turn + 2)
        elif key == "f_chase":
            pack = [u for u in g.beasts.values() if u.alive and (getattr(u, "dmg", 0) or u.beast == "hopper")]
            if not pack:
                wolf = g.summon_beast("wolf")
                if wolf:
                    wolf.fleeting = True
                    pack = [wolf]
            for u in sorted(pack, key=lambda u: cheb(u.cell, tgt.cell)):
                if not tgt.alive:
                    break
                if cheb(u.cell, tgt.cell) > 1:
                    spots = [p for p in self.c.grid.cells if cheb(p, tgt.cell) == 1 and self.free(p)]
                    if spots:
                        self.c._place(u, min(spots, key=lambda p: cheb(p, u.cell)), 0.18)
                yield from self.command(u, tgt, f // 2)
                if self.quietus_card is not c:
                    break
        elif key == "f_prune":
            p = next((p for cell in self.forest_path for p in g.growing() if cheb(cell, p.cell) == 1), None)
            if p:
                yield from g.grow_plant(p)
            enemy = yield from choose(
                "Подрезка",
                [(u.name + " · " + cell_name(u.cell), u) for u in self.foes() if cheb(u.cell, h.cell) == 2],
                required=True,
            )
            if enemy:
                yield from self.strike(h, enemy, 6 + f, "spell", anim=False)
        elif key == "f_magpie":
            if g.companion("magpie", c.name, 5 + f):
                self.magpie()
        elif key == "f_seed":
            stored = yield from select("Вложи карту в семя", self.hand)
            if stored:
                self.hand.remove(stored)
                g.sow(cell, "seed", c.name, stored)
        elif key == "f_twinflower":
            g.sow(cell, "mirror", c.name)
        elif key == "f_graft":
            self.grafts.add(selected[0])
        elif key == "f_leaf":
            for _ in range(1 + int(self.returned.pop(c.uid, None) == self.turn)):
                if tgt.alive:
                    yield from self.strike(h, tgt, 4 + f, "spell", anim=False)
        elif key == "f_unravel":
            pool = self.draw_pile[-(4 + f // 4) :][::-1]
            if pool:
                take = yield from select("Возьми в руку", pool)
                pool.remove(take)
                self.draw_pile.remove(take)
                self.give(take)
            drop = yield from select("Сбрось карту", pool)
            if drop:
                pool.remove(drop)
                self.draw_pile.remove(drop)
                order = []
                while pool:
                    a = yield from select("Следующая карта сверху", pool)
                    pool.remove(a)
                    self.draw_pile.remove(a)
                    order.append(a)
                self.draw_pile.extend(reversed(order))
                self.place_discarded_card(drop)
                yield from self.card_event("discarded", drop)
        elif key == "f_reverse":
            self.backward.add(selected[0])
        elif key == "f_twins":
            a, b = selected
            self.bonds.update({a: b, b: a})
        elif key == "f_grip":
            part = self.token()
            part.living = True
            part.temporary_rules = part.temporary_rules | {"retain"}
            self.give(part)
        elif key == "f_salvage":
            w = selected[0]
            self.hand.remove(w)
            self.gain_fae(2)
            for part in w.components:
                part.salvaged = w
                self.discard.append(part)
            self.draw(1)
        elif key == "f_hopper":
            bug = g.companion("hopper", c.name, 8 + f)
            if bug and not bug.cargo:
                bug.cargo = yield from select("Передать кузнечику", [a for a in self.hand if is_part(a)], False)
                if bug.cargo:
                    self.hand.remove(bug.cargo)
        elif key == "f_trail":
            beast = yield from select("Поменяться местами", list(g.beasts.values()))
            if beast:
                a, b = h.cell, beast.cell
                self.c._place(beast, a, 0.2)
                self.c._place(h, b, 0.2)
                self.gain_shield(h, 4 + f)
                dx, dy = b[0] - a[0], b[1] - a[1]
                for foe in list(self.foes()):
                    x, y = foe.cell[0] - a[0], foe.cell[1] - a[1]
                    if x * dy == y * dx and 0 < x * dx + y * dy < dx * dx + dy * dy:
                        for src in (h, beast):
                            if foe.alive:
                                yield from self.strike(src, foe, 6 + f, "spell", anim=False)
        elif key == "f_surround":
            allies = [u for u in [*g.plants, *g.beasts.values()] if u.alive and cheb(tgt.cell, u.cell) <= 2]
            if len({tuple((x > y) - (x < y) for x, y in zip(u.cell, tgt.cell)) for u in allies}) >= 3:
                tgt.ds["vulnerable"] += 1
            for u in allies:
                if not tgt.alive:
                    break
                self.flare(key, tgt.cell, u.cell)
                yield from self.strike(u, tgt, 5 + f, "spell", anim=False)
        elif key == "f_palm":
            self.gain_fae(3 + 2 * self.ages[c.uid])
            if self.ages[c.uid] >= 2:
                self.energy += 1
                self.draw(1)
        elif key == "f_exchange":
            before = self.quietus_count
            chosen = []
            for _ in range(3):
                a = yield from select("Сбрось до трёх карт", [a for a in self.hand if a not in chosen], False)
                if a is None:
                    break
                chosen.append(a)
            for a in chosen:
                self.hand.remove(a)
                self.place_discarded_card(a)
            self.gain_fae(2 * len(chosen))
            for a in chosen:
                yield from self.card_event("discarded", a)
            self.draw(len(chosen))
            if self.quietus_count > before:
                self.energy += 1
        elif key == "f_time":
            groups = [
                ("Растения", "garden"),
                ("Звери", "beasts"),
                ("Прорастание", "age"),
                ("Сохранение", "retain"),
            ]
            for _, group in groups:
                yield from self.time_group(group)
            if f >= 8:
                yield from self.time_group((yield from choose("Повторить", groups, required=True)))
        elif key == "f_queen":
            yield from self.wish()
        elif key == "f_equinox":
            self.equinox = True
            self.equinox_uses = {"light": 0, "dark": 0}
            self.flare(key, h.cell)
            self.equinox_give("f_equinox_light")
            self.equinox_give("f_equinox_dark")
