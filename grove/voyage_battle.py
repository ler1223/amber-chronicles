"""Временные эффекты большого похода. Отражения не порождают новые отражения."""

from collections import defaultdict
from deck import model as M
from deck.battle import HAND_MAX
from sim.grid import cheb
from .combat import GroveBattle
from .imprints import GLOBALS, RUNES, PAIRS, compatible, decorate, seal_meta
from .voyage import Voyage
from . import autoplay


from .faerie import ForestBattle


class VoyageBattle(ForestBattle, GroveBattle):
    SIGN_START = frozenset(("merc_encircled", "merc_camp", "pyro_choir", "elf_pact", "elf_pack", "elf_orchard"))

    def __init__(self, gd, j):
        self.setup_forest()
        self.queen_cap = any(c.cid == "f_queen" for c in j.run.deck)
        self.v = Voyage(j)
        self.active = set(j.voyage["active"])
        self.personal = {k for k in self.active if k.startswith(j.hero + "_")}
        self.bonus = defaultdict(int)
        self.stack = defaultdict(int)
        self.kept = defaultdict(int)
        self.prices = {}
        self.tax = defaultdict(int)
        self.played_ids = set()
        self.by_id = {c.uid: c for c in j.run.deck}
        self.runes = {c.uid: self.v.keys(c) for c in j.run.deck}
        self.echo_origin = {}
        self.partners = {
            (c.uid, m["key"]): self.by_id[m["partner"]]
            for c in j.run.deck
            for m in j.slots(c)
            if m.get("partner") in self.by_id
        }
        self.mirrors = {}
        self.originals = {}
        self.later = []
        self.remaining = []
        self.serial = 0
        self.blood = False
        self.factor = 1
        self.half = set()
        self.echoing = False
        self.echo_card = None
        self.depth = 0
        self.drawing = False
        self.singleton = len({c.cid for c in j.run.deck}) == len(j.run.deck)
        self.tag_count = len({k for c in j.run.deck for k in c.tag_ids})
        super().__init__(gd, j)

    def keys(self, c):
        return self.runes.get(getattr(c, "uid", None), set())

    def owner_card(self, card):
        """Карта колоды, за которой числится розыгрыш копии (повтор, эхо, реплика)."""
        uid = getattr(card, "uid", None)
        return self.by_id.get(self.echo_origin.get(uid, uid))

    def replica(self, c, cost=None):
        other = super().replica(c, cost)
        self.echo_origin[other.uid] = self.echo_origin.get(c.uid, c.uid)
        return other

    def credit_card_kill(self):
        """Пожиратель: убийство картой даёт её карте колоды +2 урона до конца похода."""
        c = getattr(getattr(self, "run_relics", None), "active_card", None)
        if c is None or "devour" not in self.keys(c):
            return
        owner = self.owner_card(c)
        if owner is not None:
            self.v.add_seal_bonus(owner, "devour", 2)

    def gain(self, n=1):
        if self.mech == "heat":
            self.hero.ds["heat"] = min(self.hero_def.get("heat_max", 12), self.hero.ds["heat"] + n)
        else:
            self.energy += n

    def battle_start_mods(self):
        for c in self.run.deck:
            if "rewrite" in self.keys(c):
                key = self.v.rune(c, 3, True)
                self.runes[c.uid].add(key)
                self.say(f"Перепись · {c.name} · " + seal_meta(key)[1])
        super().battle_start_mods()

    def start_player_turn(self):
        for card, rules in self.originals.items():
            card.temporary_rules = rules
        self.originals.clear()
        self.prices.clear()
        self.remaining.clear()
        self.turn_draw = []
        self.dealing = True
        yield from super().start_player_turn()
        if self.turn == 1 and "library" in self.active:
            self.draw((len(self.run.deck) - 10) // 5)
        self.dealing = False
        yield from self.forest_start()
        if self.personal:
            self.start_signs()
        if "chaos" in self.active:
            self.prices = {c.uid: self.rng.randint(0, 2) for c in self.hand}
        if "weave" in self.active:
            for c in self.turn_draw[:2]:
                self.originals[c] = c.temporary_rules
                c.temporary_rules = c.temporary_rules | {"linked", "quietus"}
        pending, self.later = self.later, []
        for c, tgt, power in pending:
            yield from self.repeat(c, tgt, power)
        yield from self.react()

    def sign(self, key, condition, *, draw=0, guard=0, resource=0, fae=0):
        if key not in self.personal or not condition or not self.once(key, 0):
            return False
        self.say(GLOBALS[key][0], (241, 209, 137))
        if guard:
            self.gain_shield(self.hero, guard)
        if resource:
            self.gain(resource)
        if fae:
            self.gain_fae(fae)
        if draw:
            self.draw(draw)
        return True

    def start_signs(self):
        if "hunter_serpent" in self.personal:
            poisoned = sum(bool(u.ds["poison"]) for u in self.foes())
            self.sign("hunter_serpent", poisoned, guard=2*poisoned)
        if "merc_encircled" in self.personal:
            nearby = sum(cheb(self.hero.cell, f.cell) == 1 for f in self.foes())
            self.sign("merc_encircled", nearby >= 2, guard=7, draw=1)
        if "pyro_choir" in self.personal:
            from .pyro_hand import SPIRITS
            self.sign("pyro_choir", len({c.cid for c in self.hand if c.cid in SPIRITS}) >= 2, resource=3)
        if self.garden:
            plants = len(self.garden.growing())
            beasts = sum(b.alive for b in self.garden.beasts.values())
            self.sign("elf_pact", plants and beasts, draw=2)
            self.sign("elf_pack", beasts >= 2, resource=1)
            self.sign("elf_orchard", plants >= 2, guard=6, fae=1)

    def spend_fae(self, n, tgt=None):
        before = self.garden.fae() if "elf_dew" in self.personal else 0
        result = super().spend_fae(n, tgt)
        if before and self.garden.fae() < before:
            self.sign("elf_dew", True, resource=1)
        return result

    def sign_state(self, c, target):
        t, ds = self.techniques, self.hero.ds
        enemy = getattr(target, "ds", {})
        if self.journey.hero == "merc":
            return t.rank, t.position(c), ds["momentum"], enemy.get("fracture"), enemy.get("bleed"), self.hero.shield
        if self.journey.hero == "hunter":
            return (t.switches, t.serial, self.hunter_kit.played, ds["focus"] and enemy.get("mark"),
                    enemy.get("bleed"), c.uid in t.inspired)
        if self.journey.hero == "pyro":
            return self.fuel_spent, ds["heat"], len(self.rituals)
        return self.quietus_count, c.uid in self.lead_discounts

    def play_signs(self, c, target, distance, state):
        t, ds = self.techniques, self.hero.ds
        attack = c.d["type"] == "attack"
        if self.journey.hero == "merc":
            rank, position, speed, broken, bleeding, shield = state
            self.sign("merc_cadence", position == 3, resource=1, draw=1)
            if self.sign("merc_feint", rank == 2 and position == 1, guard=6):
                ds["counter"] += 1
            if self.sign("merc_breach", attack and broken, draw=1):
                ds["momentum"] = min(self.hero_def.get("momentum_max", 5), ds["momentum"]+2)
            if self.sign("merc_red_iron", attack and bleeding, guard=5):
                ds["counter"] += 1
            if self.sign("merc_rampart", shield < 10 <= self.hero.shield):
                ds["thorns"] += 3
            self.sign("merc_onslaught", attack and speed >= 3, resource=1)
            self.sign("merc_order", c.d["type"] == "power", draw=2)
        elif self.journey.hero == "hunter":
            switches, serial, arrows, sight, bleeding, inspired = state
            shot = c.d["main"].get("ranged")
            if self.sign("hunter_crossfire", switches < 2 <= t.switches):
                ds["focus"] = True
                self.hunter_kit.make("arrow")
            if self.sign("hunter_quarry", attack and bleeding, draw=1):
                ds["evasion"] += 1
            self.sign("hunter_snare", isinstance(target, tuple) and target in self.traps and
                      any(op["op"] == "trap" for op in c.d["main"]["do"]), resource=1, guard=3)
            if self.sign("hunter_distance", shot and distance and distance >= 5):
                if t.active("gh_sentry"):
                    t.arrows = min(8, t.arrows+2)
                else:
                    self.hunter_kit.make("arrow")
            self.sign("hunter_sight", shot and sight, draw=2)
            if self.sign("hunter_decoys", t.serial > serial):
                ds["evasion"] += 1
                ds["focus"] = True
            self.sign("hunter_pursuit", arrows < 3 <= self.hunter_kit.played, resource=1)
            if self.sign("hunter_instinct", inspired, draw=1):
                ds["focus"] = True
        elif self.journey.hero == "pyro":
            fuel, heat, rituals = state
            self.sign("pyro_bank", ds["heat"] == 0, guard=4, resource=2)
            self.sign("pyro_stoke", self.fuel_spent > fuel, resource=2, draw=1)
            self.sign("pyro_crucible", c.base.get("alloy") and c.rank >= 2, draw=2)
            self.sign("pyro_furnace", heat >= 8, guard=7)
            self.sign("pyro_ritual", len(self.rituals) > rituals, guard=6, resource=2)
            self.sign("pyro_blaze", sum(bool(f.ds.get("burn")) for f in self.foes()) >= 2, resource=2, draw=1)
            self.sign("pyro_heavy", c.base.get("cost", 0) >= 6, resource=2, draw=1)
        else:
            quiet, lead = state
            self.sign("elf_equinox", self.garden.fae() == 6, draw=1, guard=5)
            self.sign("elf_chorus", self.quietus_count > quiet, fae=2)
            self.sign("elf_forge_song", "Сборка" in c.tags, draw=1, fae=2)
            self.sign("elf_guide", lead, draw=2)

    def sign_status(self, key):
        """Отслеживание активного знака героя: (бейдж, состояние, строка статуса).
        Состояния: ready — готов/сработает следующим действием; active — идёт отсчёт;
        used — уже сработал в этот ход; inactive — не работает/условие упущено; passive — постоянный."""
        used = self.expansion_triggers.get((key, 0)) == self.turn
        if key in self.personal:
            if key in self.SIGN_START:
                return ("", "used", "Сработал в начале хода") if used else \
                    ("", "inactive", "Условие на начало хода не выполнено")
            return ("", "used", "Сработал в этот ход") if used else \
                ("", "ready", "Готов · сработает при выполнении условия")
        if key == "fifth":
            n = self.serial % 5
            if n == 4:
                return "4/5", "ready", "Следующая основная карта повторится бесплатно"
            return f"{n}/5", "active", f"До повтора осталось основных карт: {5 - n}"
        if key == "empty":
            return ("", "used", "Сработала в этот ход") if used else \
                ("", "ready", "Готова · сработает, когда рука опустеет")
        if key == "walk":
            n = self.walked % 4
            return (f"{n}/4", "ready" if n == 3 else "active",
                    f"Пройдено клеток за ход: {self.walked} · до +1 осталось {4 - n}")
        if key == "weave":
            drawn = self.turn_draw[:2]
            n = sum(1 for c in drawn if c in self.hand)
            if not drawn:
                return "0/2", "active", "Сработает на первых двух картах добора в начале хода"
            return f"{n}/2", ("active" if n else "used"), \
                f"Первые карты добора ещё в руке: {n}/2 · Связь и Тишина"
        if key == "plenty":
            return "×2", "active", "Временные карты создаются вдвое больше"
        if key == "alone":
            if self.singleton:
                return "+30%", "active", "Работает · в колоде нет повторов"
            return "", "inactive", "Не работает · в колоде есть повторы"
        if key == "library":
            extra = max(0, (len(self.run.deck) - 10) // 5)
            if extra:
                return f"+{extra}", "active", f"В начале боя добор +{extra} карт · колода {len(self.run.deck)}"
            return "", "inactive", f"Колода {len(self.run.deck)} карт · добора в начале боя нет"
        if key == "smith":
            return "", "passive", "Вне боя · новые карты из блистеров получают доп. гнездо"
        if key == "blood":
            if self.blood:
                return "×2", "ready", "Следующая атака нанесёт двойной урон"
            return "", "passive", "Не готова · потеряй здоровье в свой ход"
        if key == "chaos":
            return "", "passive", "В начале хода карты руки получают случайную стоимость 0–2"
        if key == "elf":
            if self.garden is not None:
                return "", "active", f"При получении фей растения получают +1 рост · растений: {len(self.garden.growing())}"
            return "", "inactive", "Не работает без сада Эльфа"
        if key == "hunter":
            return "", "passive", "После уворота создаётся бесплатная стрела"
        if key == "merc":
            mx = max(1, self.hero_def.get("momentum_max", 5))
            m = min(mx, self.hero.ds.get("momentum", 0))
            if m >= mx:
                return f"{m}/{mx}", "ready", "Разгон на максимуме · каждый лишний шаг даёт 2 защиты"
            return f"{m}/{mx}", "active", f"До максимума Разгона осталось шагов: {mx - m}"
        if key == "pyro":
            over = self.hero_def.get("overheat", 8)
            heat = self.hero.ds.get("heat", 0)
            excess = max(0, heat - over)
            if excess:
                return str(2 * excess), "ready", \
                    f"В конце хода всем врагам {2 * excess} урона · жар {heat} выше {over}"
            return "", "passive", f"Жар {heat} · выше {over} — урон всем врагам"
        return "", "passive", ""

    def end_turn(self, *, from_finale=False):
        for c in list(self.hand):
            if "last" in self.keys(c):
                yield from self.automatic(c)
        for c in self.remaining[:]:
            if self.result:
                break
            cost = max(1, self.effective_cost(c))
            for _ in range(self.available_card_resource(c) // cost):
                if self.available_card_resource(c) < cost or self.result:
                    break
                if self.pay_pool(c) == "heat":
                    self.hero.ds["heat"] -= cost
                else:
                    self.energy -= cost
                yield from self.repeat(c)
        if "pyro" in self.active:
            excess = max(0, self.hero.ds["heat"] - 8)
            for foe in list(self.foes()):
                if excess:
                    self.hurt(foe, 2 * excess, self.hero, "spell")
        for c in self.hand:
            if "eternal" in self.keys(c):
                self.kept[c.uid] += 1
        self.advance()
        yield from super().end_turn(from_finale=from_finale)

    def draw(self, n):
        previous = self.drawing
        self.drawing = True
        try:
            super().draw(n)
        finally:
            self.drawing = previous

    def receive_card(self, card, *, relic_offer=True):
        super().receive_card(card, relic_offer=relic_offer)
        if not self.drawing or card not in self.hand:
            return
        if getattr(self, "dealing", False):
            self.turn_draw.append(card)
        partner = self.partners.get((card.uid, "satellite"))
        if partner in self.draw_pile and len(self.hand) < HAND_MAX:
            self.draw_pile.remove(partner)
            self.receive_card(partner)
        if "wake" in self.keys(card) and self.once("wake", card.uid):
            self.queue.append(("relic_job", self.automatic(card)))

    def place_discarded_card(self, c):
        super().place_discarded_card(c)
        self.kept.pop(c.uid, None)
        partner = self.partners.get((c.uid, "swap"))
        if partner in self.discard and len(self.hand) < HAND_MAX:
            self.discard.remove(partner)
            self.receive_card(partner)
            self.back_in_hand(partner)
        if self.link_source and "red" in self.keys(c):
            self.draw(1)

    def effective_cost(self, c, price=None, *, consume=False):
        if self.opposition and c.uid in self.opposition.free_cards:
            return 0
        base = super().effective_cost(c, price, consume=consume)
        k = self.keys(c)
        if k & {"pay", "void"}:
            return 0
        base = self.prices.get(c.uid, base) + self.tax[c.uid] + int("heavy" in k) - int("light" in k)
        if "surround" in k:
            base -= sum(cheb(f.cell, self.hero.cell) == 1 for f in self.foes())
        for (uid, key), other in self.partners.items():
            if key == "double" and (
                (uid == c.uid and other in self.hand) or (other is c and self.by_id[uid] in self.hand)
            ):
                base -= 1
        return max(0, base)

    def can_afford(self, c):
        if c is self.free_source or c is self.echo_card or self.is_free_cast(c):
            return True
        if (
            "pay" in self.keys(c)
            and "void" not in self.keys(c)
            and c is not self.quietus_card
        ):
            return self.hero.hp > 2 * c.cost
        return super().can_afford(c)

    def multiplier(self, c, tgt=None):
        k = self.keys(c)
        pct = (
            100
            + 25 * self.ages.get(c.uid, 0) * ("sprouting" in k)
            + 50 * getattr(c, "rebuilt", False)
            + 25 * self.stack[c.uid]
            + 20 * self.kept[c.uid]
        )
        if "alone" in self.active and self.singleton:
            pct += 30
        if "path" in k:
            pct += 15 * self.walked
        if "tags" in k:
            pct += 5 * self.tag_count
        if tgt:
            distance = cheb(self.hero.cell, tgt.cell)
            pct += 60 * ("heavy" in k) - 25 * ("light" in k)
            if "close" in k and distance == 1:
                pct += 100
            if "far" in k:
                pct += 30 * max(0, distance - 3)
            if "surround" in k:
                pct += 20 * sum(cheb(f.cell, self.hero.cell) == 1 for f in self.foes())
        return self.factor * pct / 100 * (0.5 if c.uid in self.half else 1)

    def damage_preview(self, card, mode):
        values = super().damage_preview(card, mode)
        if mode == "main" and card.cid == "f_leaf":
            values = [4 + self.garden.fae()] * (1 + int(self.returned.get(card.uid) == self.turn))
        if mode != "main" or not values:
            return values
        k = self.keys(card)
        bonus = self.bonus.get(card.uid, 0) + self.v.s["props"].get(str(card.uid), {}).get("damage", 0)
        factor = self.multiplier(card) + 0.60 * ("heavy" in k) - 0.25 * ("light" in k)
        if "surround" in k:
            factor += 0.20 * sum(cheb(f.cell, self.hero.cell) == 1 for f in self.foes())
        out = []
        for i, value in enumerate(values):
            n, hits = value if isinstance(value, tuple) else (value, None)
            scaled = round((n + bonus) * factor) * (2 if self.blood and not i else 1)
            out.append((scaled, hits) if hits is not None else scaled)
        return out

    def gain_shield(self, u, n):
        c = self.run_relics.active_card if hasattr(self, "run_relics") else None
        if c and u is self.hero:
            n = round(n * self.multiplier(c))
            if "reverse" in self.keys(c) and self.foes():
                self.hurt(min(self.foes(), key=lambda f: cheb(f.cell, u.cell)), n, u, "spell")
                return 0
        return super().gain_shield(u, n)

    def strike(self, src, tgt, n, *args, **kw):
        c = self.run_relics.active_card
        if (not c or src is not self.hero or not tgt.alive or kw.get("tag") == "Рикошет"
                or getattr(tgt, "eid", None) == "gh_dummy"):
            yield from super().strike(src, tgt, n, *args, **kw)
            return
        k = self.keys(c)
        n += self.bonus[c.uid] + self.v.s["props"].get(str(c.uid), {}).get("damage", 0)
        n = round(n * self.multiplier(c, tgt))
        if self.blood:
            n *= 2
            self.blood = False
        saved = 0
        if "wall" in k and self.met({"k": "wall"}, tgt):
            saved, tgt.shield = tgt.shield, 0
            n = round(n * 1.5) + (2 * self.walked if "path" in k else 0)
        yield from super().strike(src, tgt, n, *args, **kw)
        if tgt.alive and getattr(c, "stage", 0) >= 2:
            tgt.ds["root"] = max(1, tgt.ds["root"])
        if tgt.alive:
            tgt.shield += saved
            if "spark" in k:
                self.add_burn(tgt, 2)
            if "prey" in k:
                tgt.ds["mark"] += 2
            if "crack" in k:
                tgt.ds["fracture"] = min(5, tgt.ds.get("fracture", 0) + 1)
            self._icons(tgt)
        if {"spark", "wide"} <= k:
            cell = self.c.grid.get(tgt.cell)
            if cell and not cell.hazard:
                cell.hazard, cell.hazard_time, cell.blaze = "fire", -1.0, True
        others = [f for f in self.foes() if f is not tgt]
        if "bounce" in k:
            near = [f for f in others if cheb(f.cell, tgt.cell) <= 3]
            if near:
                yield from super().strike(src, min(near, key=lambda f: cheb(f.cell, tgt.cell)), n, "shot")
        if "cross" in k:
            for f in others:
                if f.cell[0] == tgt.cell[0] or f.cell[1] == tgt.cell[1]:
                    self.hurt(f, n // 2, src, "spell")

    def hurt(self, unit, value, src=None, kind="melee"):
        hp = unit.hp
        dodge = unit.ds.get("evasion", 0)
        was_alive = unit.alive
        result = super().hurt(unit, value, src, kind)
        if (was_alive and not unit.alive and src is self.hero and unit is not self.hero
                and unit.team != self.hero.team and not getattr(unit, "obj", None)
                and getattr(unit, "eid", None) != "gh_dummy"):
            self.credit_card_kill()
        if unit is self.hero and unit.alive:
            if dodge > unit.ds.get("evasion", 0) and "hunter" in self.active:
                if self.hunter_kit:
                    self.hunter_kit.make("arrow")
                else:
                    self.add_tokens("arrow", 1)
            if unit.hp < hp:
                if not self.enemy_phase and "blood" in self.active:
                    self.blood = True
                for c in self.hand:
                    if "reflex" in self.keys(c) and self.once("reflex", c.uid):
                        self.queue.append(("relic_job", self.automatic(c)))
        return result

    def walk(self, u, path):
        if u is self.hero:
            self.forest_path = list(path)
        before, mom = self.walked, u.ds.get("momentum", 0)
        yield from super().walk(u, path)
        if u is self.hero and not self.enemy_phase:
            if "walk" in self.active:
                self.gain(self.walked // 4 - before // 4)
            if "merc" in self.active and mom + self.walked - before > 5:
                self.gain_shield(u, 2 * (mom + self.walked - before - 5))

    def gain_fae(self, n):
        gain = super().gain_fae(n)
        if gain and "elf" in self.active and self.garden and self.garden.growing():
            self.queue.append(("relic_job", self.garden.grow_all_plants()))
        return gain

    def add_tokens(self, cid, n, force=False, *, heat_payment=False, _form_copy=False):
        if _form_copy:
            super().add_tokens(cid, n, force, heat_payment=heat_payment, _form_copy=True)
            return
        source = self.run_relics.active_card
        keys = self.keys(source)
        before = set(self.hand)
        n = (n + int("extra" in keys)) * (2 if "plenty" in self.active else 1)
        super().add_tokens(cid, n + int("split" in keys), force, heat_payment=heat_payment)
        if "inherit" in keys:
            created = [c for c in self.hand if c not in before]
            for card in created:
                self.inherit(card, source)
            if "split" in keys and len(created) > n:
                self.half.add(created[-1].uid)

    def inherit(self, c, source):
        keys = {
            k
            for k in self.keys(source) - PAIRS - {"inherit", "fusion", "bomb", "split", "wake"}
            if compatible(c, k)
        }
        self.runes.setdefault(c.uid, set()).update(keys)
        decorate(c, c.base, keys)

    def exhaust_card(self, c):
        yield from super().exhaust_card(c)
        if self.echoing:
            return
        for (uid, key), other in self.partners.items():
            if key == "heir" and other is c:
                self.inherit(self.by_id[uid], c)
        if "heirloom" in self.keys(c) and self.hand:
            from .faerie import select

            host = yield from select("Кому передать наследие?", self.hand)
            self.inherited.setdefault(host, host.temporary_rules)
            host.temporary_rules = host.temporary_rules | {"retain"}
            self.bonus[host.uid] += 4
            self.flare("heirloom")
        if "bomb" in self.keys(c):
            for _ in range(2):
                yield from self.repeat(c)

    def automatic(self, c):
        if c in self.hand and not self.result and self.depth < 8:
            old_free = self._free_cast, self._free_cast_card
            self._free_cast, self._free_cast_card = True, c
            try:
                options = self.targets(c, "main", auto=True)
                if autoplay.is_move(c, "main") and options:
                    target = yield from autoplay.choose_move(self, c, options)
                else:
                    target = self.auto_target(c, "main", auto=True)
                    if target is None and not self.is_attack(c, "main"):
                        target = next(iter(options), None)
                if target is not None:
                    yield from self.play(c, "main", target, free=True, auto=True)
            finally:
                self._free_cast, self._free_cast_card = old_free

    def repeat(self, c, target=None, power=1, exclude=None):
        if self.echoing or self.result or self.depth >= 8 or c.d["main"].get("target") == "copy_hand":
            return
        echo = M.Card(c.cid, self.run.defs)
        echo.base = c.base
        echo.added_tags = c.added_tags
        echo._lvl = c._lvl
        echo.heat_payment = c.heat_payment
        self.runes[echo.uid] = self.keys(c)
        self.echo_origin[echo.uid] = self.echo_origin.get(c.uid, c.uid)
        self.bonus[echo.uid] = self.bonus[c.uid] + self.v.s["props"].get(str(c.uid), {}).get("damage", 0)
        self.hand.append(echo)
        previous = self.factor
        old_echo = self.echo_card
        self.echoing, self.factor = True, power
        self.echo_card = echo
        try:
            targets = self.targets(echo, "main", auto=True)
            if autoplay.is_move(echo, "main"):
                target = yield from autoplay.choose_move(self, echo, targets)
            elif exclude is not None:
                target = next((x for x in targets if x is not exclude), None)
            elif target not in targets:
                target = self.auto_target(echo, "main", auto=True)
                if target is None and not self.is_attack(echo, "main"):
                    target = next(iter(targets), None)
            if target is not None and target in targets:
                self.fx("grove_proc", key=None, card=c, text="Повтор · " + c.name)
                yield from super().play(echo, "main", target, free=True, auto=True)
        finally:
            self.echoing, self.factor = False, previous
            self.echo_card = old_echo
            for pile in (self.hand, self.used, self.discard, self.draw_pile, self.exhaust):
                if echo in pile:
                    pile.remove(echo)
            self.runes.pop(echo.uid, None)
            self.echo_origin.pop(echo.uid, None)
            self.bonus.pop(echo.uid, None)

    def play(self, c, mode, target, free=False, auto=False):
        if mode != "main" or self.echoing or c not in self.hand or self.depth >= 8:
            yield from super().play(c, mode, target, free=free, auto=auto)
            return
        k = self.keys(c)
        if "pay" in k and "void" not in k and not free and not self.can_afford(c):
            return
        dist = cheb(self.hero.cell, target.cell) if hasattr(target, "cell") else None
        before = c.uses
        sign_state = self.sign_state(c, target) if self.personal else None
        self.depth += 1
        try:
            if "gravity" in k and isinstance(target, tuple) and target in self.targets(c, mode, auto=auto):
                for f in list(self.foes()):
                    if 0 < cheb(f.cell, target) <= 3:
                        direction = tuple((a > b) - (a < b) for a, b in zip(target, f.cell))
                        yield from self.push(self.hero, f, 1, d=direction)
            yield from super().play(c, mode, target, free=free, auto=auto)
            if c.uses == before:
                return
            if not self.result:
                yield from self.forest_after(c, target)
            if sign_state and not self.result:
                self.play_signs(c, target, dist, sign_state)
            first = c.uid not in self.played_ids
            self.played_ids.add(c.uid)
            self.serial += 1
            if self.result:
                return
            if "pay" in k and "void" not in k and not free:
                self.hurt(self.hero, 2 * c.cost, self.hero, "hp_cost")
            if "void" in k and self.hand:
                victim = self.rng.choice(self.hand)
                self.hand.remove(victim)
                yield from self.exhaust_card(victim)
            repeats = (
                int("perfect" in k and first)
                + int("fifth" in self.active and self.serial % 5 == 0)
                + int("exact" in k and dist == 3)
            )
            for _ in range(repeats):
                yield from self.repeat(c, target)
            if "split" in k and dist is not None:
                yield from self.repeat(c, exclude=target)
            if "still" in k and not self.walked:
                yield from self.repeat(c, target, 0.75)
            if "delay" in k:
                self.later.append((c, target, 1 + 0.2 * self.kept[c.uid] if "eternal" in k else 1))
            self.kept[c.uid] = self.stack[c.uid] = 0
            if "residue" in k and c not in self.remaining:
                self.remaining.append(c)
            if {"red", "silent"} <= k and auto:
                self.draw(1)
            if "temper" in k:
                delta = 2 + 2 * ("return" in k and c in self.used and self.once("heat_return", c.uid))
                self.bonus[c.uid] += delta
                partner = self.partners.get((c.uid, "wire"))
                if partner:
                    self.bonus[partner.uid] += delta
            if "return" in k and c in self.used and len(self.hand) < HAND_MAX and self.once("return", c.uid):
                self.used.remove(c)
                self.receive_card(c)
            elif "infinite" in k and c in self.used:
                self.used.remove(c)
                self.draw_pile.insert(0, c)
                self.tax[c.uid] += 1
            if c in self.mirrors:
                c.base = self.mirrors.pop(c)
                c._d = None
            for (uid, key), partner in self.partners.items():
                if key == "follow" and uid == c.uid and partner in self.hand:
                    self.prices[partner.uid] = 0
                if partner is c and key == "catalyst":
                    self.stack[uid] += 1
                if partner is c and key == "mirror":
                    host = self.by_id[uid]
                    self.mirrors.setdefault(host, host.base)
                    host.base = dict(host.base, main=c.d["main"], levels=[])
                    host._d = None
            if not self.hand and "empty" in self.active and self.once("empty", 0):
                self.draw(3)
                self.gain()
            yield from self.react()
        finally:
            self.depth -= 1

    def finish_into_run(self):
        super().finish_into_run()
        for host, rules in self.inherited.items():
            host.temporary_rules = rules
        for card, rules in self.originals.items():
            card.temporary_rules = rules
        self.v.refresh()
