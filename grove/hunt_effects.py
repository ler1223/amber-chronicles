"""Яд, поле и временные Стрелы одного боя Охотницы."""
from copy import deepcopy

from deck import model as M
from deck.battle import HAND_MAX
from sim.grid import cheb
from .expansion import choose, cell_name
from .quiver import TOKENS, TIERS


class HunterKit:
    def __init__(self, battle):
        self.b = battle
        self.t = battle.techniques
        self.card = self.previous = None
        self.pair = ()
        self.clouds = {}
        self.trail = set()
        self.soil = set()
        self.masters = {}
        self.played = self.total = 0

    def sign(self, key, condition=True):
        return hasattr(self.b, "sign") and self.b.sign("hunter_" + key, condition)

    def start(self):
        self.played = 0
        self.trail.clear()
        self.clouds = {p: n-1 for p, n in self.clouds.items() if n > 1}
        for source in self.b.powers:
            if source.uid in self.masters:
                self.make(self.masters[source.uid], source)
            elif source.cid == "gh_field_rng_hunting_time":
                self.make(self.b.rng.choice(TIERS[2]), source, discount=1)

    def make(self, cid, source=None, where="hand", discount=0):
        from . import imprints
        b = self.b
        main = source.d["main"] if source else {}
        arrow = b.run.attach_card(M.Card(cid, b.run.defs))
        definition = deepcopy(arrow.base)
        definition["cost"] -= discount
        bonus = 2 * self.t.active("gh_tips") + int(main.get("string", False))
        if bonus:
            ops = definition["main"]["do"]
            poison = next((op for op in ops if op["op"] == "poison"), None)
            if poison:
                poison["n"] += bonus
            else:
                ops.append(dict(op="poison", n=bonus))
        keys = []
        if main.get("inherit"):
            marks = b.keys(source) if hasattr(b, "runes") else {m["key"] for m in b.journey.slots(source)}
            keys = [key for key in marks if key not in imprints.PAIRS and imprints.compatible(arrow, key)]
            if hasattr(b, "runes"):
                b.runes[arrow.uid] = set(keys)
        imprints.decorate(arrow, definition, keys)
        if where == "hand":
            if len(b.hand) < HAND_MAX:
                b.receive_card(arrow)
            else:
                b.exhaust.append(arrow)
        else:
            if where == "top":
                b.draw_pile.append(arrow)
            else:
                b.draw_pile.insert(b.rng.randrange(len(b.draw_pile)+1), arrow)
            if self.t.active("gh_field_rng_matrix"):
                self.make(cid, source, discount=discount)
        return arrow

    def supply(self, card, hand_size):
        b = self.b
        main = card.d["main"]
        kind, count, *place = main["quiver"]
        if card.cid == "gh_field_11" and hand_size <= 2:
            kind = "medium"
            b.energy += 1
        where = place[0] if place else "hand"
        if kind == "heavy" and main.get("power"):
            return
        if kind == "master":
            pool = list(TIERS[0] + TIERS[1])
        elif kind == "medium":
            pool = list(TIERS[1])
        else:
            pool = list(TIERS[0])
        if kind == "heavy":
            ids = b.rng.sample(TIERS[2], count)
        elif kind == "light":
            ids = b.rng.sample(pool, count)
        elif kind in ("choose", "medium", "master"):
            ids = []
            for _ in range(count if kind == "choose" else 1):
                cid = yield from choose("Выбери Стрелу", [(TOKENS[k]["name"] + " · " + str(TOKENS[k]["cost"]), k)
                                                        for k in pool], required=True)
                pool.remove(cid)
                ids.append(cid)
            if kind == "master":
                self.masters[card.uid] = ids[0]
                return
            if kind == "medium":
                ids *= count
        else:
            ids = [kind] * count
        if main.get("extra_arrow"):
            ids.append(ids[0])
        if "plenty" in getattr(b, "active", ()):
            ids *= 2
        for cid in ids:
            self.make(cid, card, where, int(kind == "heavy"))
        if card.cid == "gh_snakes":
            b.draw(1)

    def activate(self, u, keep=False):
        if not u.alive or not u.ds["poison"]:
            return
        b = self.b
        n = u.ds["poison"]
        b.fx("dot", unit=u, el="poison", n=n)
        if self.sign("vapour"):
            self.make("arrow_venom")
        b.hurt(u, n, b.hero, "poison")
        if not keep and u.alive:
            u.ds["poison"] = max(0, u.ds["poison"]-1)
        b._icons(u)

    def boil(self, u):
        if u.alive and u.ds["poison"] >= 5 and self.t.active("gh_boil"):
            groups, u.ds["poison"] = divmod(u.ds["poison"], 5)
            self.b.fx("dot", unit=u, el="poison", n=groups*10)
            self.b.hurt(u, groups*10, self.b.hero, "poison")
            self.b._icons(u)

    def neighbours(self, u):
        return [v for v in self.b.foes() if v is not u and cheb(u.cell, v.cell) <= 1]

    def add(self, u, n, *, direct=False):
        if not u.alive or n <= 0 or u.obj:
            return
        b, card = self.b, self.card
        main = card.d["main"] if direct and card else {}
        if main.get("fang") and self.previous and self.previous is not u:
            n += 2
        if main.get("concentrate") and b.once("concentrate", card.uid):
            n *= 2
        if self.sign("toxicologist", not u.ds["poison"]):
            n *= 2
        if main.get("extract") and n >= 5 and b.once("extract", card.uid):
            b.draw(1)
        # Вторичные копии не генерируют новые копии. Сначала наложение, затем Вскипание.
        doses = {u: n}
        if u in self.pair:
            doses.update({v: n for v in self.pair if v.alive})
        spread = (n//2 if self.t.active("gh_plague") else 0) + int(main.get("spore", False))
        if spread:
            for v in self.neighbours(u):
                doses[v] = doses.get(v, 0) + spread
        for v, amount in doses.items():
            if not v.ds["poison"]:
                b.fx("status", unit=v, el="poison")
            v.ds["poison"] += amount
            b._icons(v)
        for v in doses:
            self.boil(v)

    def death(self, u, stacks):
        if stacks and self.t.active("gh_breath"):
            other = min(self.b.foes(), key=lambda v: cheb(v.cell, u.cell), default=None)
            if other:
                self.add(other, stacks)
                self.activate(other)

    def enter(self, u, cell):
        if cell in self.clouds:
            self.add(u, 3)
        if cell in self.trail:
            self.add(u, 3)
        if self.t.active("gh_neuro"):
            self.activate(u, keep=True)

    def status_shot(self, u, poisoned):
        if poisoned and self.t.active("gh_virulence"):
            self.add(u, 2)
        yield from self.t.ricochet(u)

    def pull(self, center, poisoned):
        b = self.b
        for u in sorted(b.foes(), key=lambda v: cheb(v.cell, center)):
            if (not u.ds["poison"] if poisoned else cheb(u.cell, center) > 2):
                continue
            for _ in range(2):
                old = u.cell
                if not u.alive or old == center or b.result:
                    break
                d = tuple((x > y) - (x < y) for x, y in zip(center, old))
                yield from b.push(b.hero, u, 1, d=d)
                if old == u.cell:
                    break

    def played_card(self, card, target, hand_size):
        b, t = self.b, self.t
        cid, main = card.cid, card.d["main"]
        if main.get("quiver"):
            yield from self.supply(card, hand_size)
        if cid == "gh_field_shoot_roll":
            arrows = [c for c in reversed(b.draw_pile) if c.cid in TOKENS]
            for c in arrows[:max(0, min(3, HAND_MAX-len(b.hand)))]:
                b.draw_pile.remove(c)
                b.draw_pile.append(c)
                b.draw(1)
        elif cid in ("gh_field_2", "gh_field_6"):
            other = yield from choose("Выбери второго врага", [(u.name + " · " + cell_name(u.cell), u)
                                      for u in b.foes() if u is not target], required=True)
            if other and cid == "gh_field_6":
                self.pair = (target, other)
            elif other and target.ds["poison"]:
                n = target.ds["poison"]
                target.ds["poison"] = n//4 if main.get("preserve") else 0
                b._icons(target)
                self.add(other, n+3, direct=True)
        elif cid == "gh_field_1":
            self.add(target, 5 if target.ds["poison"] else 2, direct=True)
        elif cid == "gh_field_5":
            for u in list(b.foes()):
                stun = u.ds["poison"] >= 10
                self.activate(u)
                if stun and u.alive:
                    u.ds["stun"] = True
                    b._icons(u)
        elif cid == "gh_bait":
            t.dummies[-1].infected = True
        elif cid == "gh_plague_cloud":
            self.clouds.update({p: 3 for p in b.c.grid.cells if cheb(p, target) <= 1})
        elif cid in ("gh_pull", "arrow_void"):
            yield from self.pull(target, cid == "gh_pull")
        elif cid == "gh_venom_volley":
            for _ in range(5):
                foes = [u for u in b.foes() if cheb(u.cell, target) <= 1]
                if not foes or b.result:
                    break
                u = b.rng.choice(foes)
                poisoned = bool(u.ds["poison"])
                self.previous = t.last_shot
                self.add(u, 3 + 2*t.active("gh_tips"), direct=True)
                yield from self.status_shot(u, poisoned)
        elif cid == "gh_plague_shot":
            carry = 0
            for u in b.line_enemies(target, main["range"]):
                poisoned = bool(u.ds["poison"])
                self.add(u, carry, direct=True)
                carry = u.ds["poison"]
                yield from self.status_shot(u, poisoned)
        elif cid in ("gh_epidemic", "arrow_infect") and target.alive:
            amount = target.ds["poison"] // (2 if cid == "arrow_infect" else 1)
            for u in self.neighbours(target):
                self.add(u, amount, direct=True)
        elif cid == "gh_samples":
            b.draw(sum(bool(u.ds["poison"]) for u in b.foes()))
        elif cid == "gh_double":
            self.add(target, target.ds["poison"], direct=True)
        elif cid == "gh_boil":
            for u in b.foes():
                self.boil(u)
        elif cid in ("gh_sample", "gh_dose"):
            self.activate(target, keep=cid == "gh_dose")
            if cid == "gh_sample":
                b.draw(1)
        elif cid in ("arrow_bounce", "arrow_storm"):
            seen = {target}
            for _ in range(1 if cid == "arrow_bounce" else 3):
                other = t.nearest(target, [u for u in b.foes() if u not in seen])
                if not other or b.result:
                    break
                yield from b.strike(b.hero, other, 2 if cid == "arrow_bounce" else 10, "shot")
                seen.add(other)
                target = other
        if main.get("catalysis"):
            self.activate(target)
        if cid in TOKENS:
            self.played += 1
            self.total += 1
            if self.total % 3 == 0 and t.active("gh_field_10"):
                pool = [c for c in b.exhaust if c.cid in TOKENS]
                for c in b.rng.sample(pool, min(2, len(pool))):
                    if len(b.hand) < HAND_MAX:
                        b.exhaust.remove(c)
                        b.receive_card(c)
        if main.get("ranged") and t.active("gh_field_24") and not b.result:
            nearest = min(b.foes(), key=lambda u: cheb(b.hero.cell, u.cell), default=None)
            if nearest:
                b.hurt(nearest, 2, b.hero, "spell")
