"""Состояние кузницы, огня и Ритма в одном бою."""
from itertools import combinations
from deck import model as M
from deck.battle import HAND_MAX
from sim.grid import cheb
from . import pyro_hand
from .expansion import choose
from . import autoplay


class Forge:
    def __init__(self, battle):
        self.b = battle
        self.fires = {}
        self.fuel = []
        self.discount = {}
        self.records = []
        self.replaying = False
        self.ashes = 0

    def active(self, key):
        return any(c.cid == "gp_" + key for c in self.b.powers)

    def sign(self, key, **kw):
        if hasattr(self.b, "sign"):
            self.b.sign("pyro_" + key, True, **kw)

    def heat(self, n):
        b = self.b
        b.hero.ds["heat"] = min(b.hero_def["heat_max"], b.hero.ds["heat"]+n)
        b.sync_levels()

    def ignite(self, p):
        grid = self.b.c.grid
        if not grid.passable(p):
            return
        if grid.get(p).hazard != "fire":
            self.b.set_surface(p, "fire")
            if grid.get(p).hazard == "fire":
                self.fires[p] = 2
        elif p in self.fires:
            self.fires[p] = 2

    def extinguish(self, p):
        cell = self.b.c.grid.get(p)
        if cell.hazard == "fire":
            cell.hazard, cell.blaze, cell.hazard_time = None, False, 0
        self.fires.pop(p, None)

    def burning(self):
        return [p for p, c in self.b.c.grid.cells.items() if c.hazard == "fire"]

    def end(self):
        if self.active("wildfire"):
            b = self.b
            for u, stacks in [(f, f.ds["burn"]) for f in b.foes() if f.ds["burn"]]:
                self.ignite(u.cell)
                for other in b.foes():
                    if stacks >= 2 and other is not u and cheb(u.cell, other.cell) <= 1:
                        b.add_burn(other, stacks//2)

    def start(self, expired):
        b = self.b
        # Spend shield left after the enemy phase before touching retained shield.
        def pay():
            nonlocal expired
            if expired + b.hero.shield < 5:
                return False
            b.hero.shield -= max(0, 5 - expired)
            expired = max(0, expired - 5)
            return True

        self.records.clear()
        for p in list(self.fires):
            self.fires[p] -= 1
            if not self.fires[p]:
                self.extinguish(p)
        if self.active("living_forge"):
            alloys = [c for c in b.run.deck if c.base.get("alloy")]
            for kind, _ in list(b.field_tiles.values()):
                if kind != "kiln" or not alloys:
                    continue
                cid = b.rng.choice(alloys).cid
                before = set(b.hand)
                b.create_alloy(cid)
                forged = next((c for c in b.hand if c not in before and c.cid == cid), None)
                if forged and forged.rank < 3 and pay():
                    forged.rank += 1
                    self.sign("quench", draw=1)
        if self.active("chime_21"):
            best = max(self.candidates(), key=b.effective_cost, default=None)
            if best and pay():
                self.temper(best)

    def candidates(self):
        return [c for c in self.b.hand if not c.d.get("token") and not c.d.get("x_cost")
                and self.b.effective_cost(c) > 0]

    def temper(self, card):
        self.discount[card.uid] = self.discount.get(card.uid, 0) + 1
        self.sign("quench", draw=1)

    def exhausted(self, card):
        if card.cid not in ("t_tlen", "t_tlen_ember"):
            return
        b = self.b
        if self.active("waste"):
            self.ashes += 1
            self.heat(1)
        if self.active("chime_25") and b.foes():
            u = min(b.foes(), key=lambda f: cheb(f.cell, b.hero.cell))
            b.field_tiles[u.cell] = "kiln", 2
            b.add_burn(u, 3)

    def combine(self):
        b = self.b
        spirits = [c for c in b.hand if c.cid in pyro_hand.SPIRITS]
        pairs = [(a.name + " + " + z.name, (a, z)) for a, z in combinations(spirits, 2) if a.cid != z.cid]
        if not pairs:
            missing = next(cid for cid in pyro_hand.SPIRITS if not any(s.cid == cid for s in spirits))
            pyro_hand.summon(b, missing)
            return
        pair = yield from choose("Соединить Духов", pairs, required=True)
        for c in pair:
            b.hand.remove(c)
            yield from b.exhaust_card(c)
        cid = "t_spirit_" + "_".join(sorted(c.cid.split("_")[-1] for c in pair))
        pyro_hand.summon(b, cid)
        self.sign("twins", resource=2)

    def record(self, c, target):
        self.records.append((c, target))
        self.records = self.records[-3:]

    def replay(self, sequence):
        b = self.b
        self.replaying = True
        try:
            for original, dest in sequence:
                if b.result:
                    break
                copy = b.run.attach_card(M.Card(original.cid, b.run.defs))
                copy.base, copy._d = original.base, None
                copy.temporary_rules = frozenset({"exhaust"})
                options = b.targets(copy, "main", auto=True)
                if not options:
                    continue
                if autoplay.is_move(copy, "main"):
                    dest = yield from autoplay.choose_move(b, copy, options)
                elif dest not in options:
                    dest = options[0]
                b.hand.append(copy)
                try:
                    yield from b.play(copy, "main", dest, free=True, auto=True)
                finally:
                    if copy in b.hand:
                        b.hand.remove(copy)
        finally:
            self.replaying = False

    def merge(self):
        if not self.active("confluence"):
            return
        pending = self.b.rituals
        while True:
            pair = next(((a, z) for a, z in combinations(pending, 2) if set(a.cells).intersection(z.cells)), None)
            if not pair:
                return
            a, z = pair
            pending.remove(z)
            a.cells = tuple(dict.fromkeys((*a.cells, *z.cells)))
            a.damage += z.damage
            a.cost = max(a.cost, z.cost)
            a.charge += z.charge
            a.waiting |= z.waiting
            a.sources += z.sources
            self.b.say(f"Схождение · {a.damage} урона за {a.cost} жара")

    def play(self, c, target, old, hand):
        from . import pyro
        b, k = self.b, c.cid
        h = b.hero
        if k == "gp_firepath":
            self.ignite(old)
        elif k == "gp_firepool":
            for p in b.c.grid.in_radius(target, b.effect_radius(c.d["main"])):
                self.ignite(p)
        elif k == "gp_inhale":
            cells = [p for p in self.burning() if cheb(h.cell, p) <= 2]
            for p in cells:
                self.extinguish(p)
            self.heat(len(cells))
        elif k == "gp_firewind":
            dx, dy = yield from choose("Куда сдвинуть пламя?", [("Вверх", (0,-2)), ("Вниз", (0,2)),
                                                             ("Влево", (-2,0)), ("Вправо", (2,0))], required=True)
            cells = self.burning()
            for p in cells:
                self.extinguish(p)
            for x, y in cells:
                self.ignite((x+dx, y+dy))
            for u in b.foes():
                if u.cell in self.burning():
                    b.add_burn(u, 4)
        elif k == "gp_detonate":
            cells = self.burning()
            for p in cells:
                self.extinguish(p)
            for u in list(b.foes()):
                n = sum(cheb(p, u.cell) <= 1 for p in cells)
                if n:
                    b.hurt(u, 4*n, h, "spell")
        elif k == "gp_salvage" and len(b.hand) < HAND_MAX:
            victim = yield from choose("Вернуть из Топки", [(v.name, v) for v in self.fuel if v in b.exhaust], required=True)
            if victim:
                self.fuel.remove(victim)
                b.exhaust.remove(victim)
                b.receive_card(victim)
        elif k == "gp_rekindle":
            for v in self.fuel:
                if v in b.exhaust and v.d.get("fuel"):
                    yield from b.apply(h, [v.d["fuel"]], None)
        elif k in ("gp_hybrid", "gp_chime_16"):
            yield from self.combine()
        elif k == "gp_temper":
            b.gain_shield(h, 5)
            if h.shield >= 5:
                item = yield from choose("Закалить за 5 защиты", [(v.name, v) for v in self.candidates()])
                if item:
                    h.shield -= 5
                    self.temper(item)
        elif k == "gp_chime_19":
            b.gain_shield(h, max(3, hand.weight))
        elif k == "gp_chime_20":
            options = [(v.name, v) for v in b.hand if v.base.get("alloy") and v.rank < 3]
            if not options or h.shield < 4:
                b.gain_shield(h, 8)
            else:
                item = yield from choose("Поднять ранг за 4 защиты", options, required=True)
                h.shield -= 4
                item.rank += 1
                self.sign("quench", draw=1)
        elif k == "gp_chime_11":
            for p, (kind, _) in list(b.field_tiles.items()):
                if kind == "kiln":
                    for cell in b.c.grid.in_radius(p, 1):
                        self.ignite(cell)
        elif k in ("gp_migrate", "gp_release") and b.rituals:
            options = [(f"{r.card.name} · {r.damage} за {r.cost} · {r.center}", r) for r in b.rituals]
            r = yield from choose("Выбрать Ритуал", options, required=True)
            if k == "gp_migrate":
                dx, dy = target[0]-r.center[0], target[1]-r.center[1]
                if len(r.sources) == 1:
                    r.cells = pyro.zone(b, r.card.d["main"]["shape"], target)
                else:
                    r.cells = tuple((x+dx,y+dy) for x,y in r.cells if (x+dx,y+dy) in b.c.grid.cells)
                r.center, r.damage = target, r.damage + 5
            else:
                r.cost = max(0, r.cost - 2)
                yield from pyro.complete(b, r)
        elif k == "gp_chime_6":
            i = yield from choose("Убрать из Ритма", [(v.name, i) for i, (v, _) in enumerate(self.records)], required=True)
            if i is not None:
                self.records.pop(i)
            b.draw(1)
            self.heat(2)
        elif k in ("gp_reverse", "gp_cadence") and not self.replaying:
            seq = self.records[-2:][::-1] if k == "gp_reverse" else self.records[-3 if hand.played == 3 else -1:]
            yield from self.replay(seq)
        elif "rhythm" in c.tag_ids and not self.replaying:
            self.record(c, target)
        if not self.replaying:
            b.rhythm_card = self.records[-1][0] if self.records else None
        self.merge()
        if k in ("gp_firepool", "gp_firepath", "gp_chime_11") and len(self.burning()) >= 3:
            self.sign("cinders", draw=1, resource=1)
