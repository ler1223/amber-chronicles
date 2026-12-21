"""Перестроение, провокация и контроль клеток Наёмника."""
from sim.grid import cheb
from .expansion import choose, cell_name
from . import arsenal


def direction(a, b):
    return tuple((y > x) - (y < x) for x, y in zip(a, b))


class Company:
    def __init__(self, b):
        self.b = b
        self.t = b.techniques
        self.banners = {}
        self.walls = set()
        self.types = {}
        self.start = None
        self.next_rank = self.reserve = 0
        self.bridge = self.third = False

    def sign(self, key, **kw):
        return hasattr(self.b, "sign") and self.b.sign("merc_" + key, True, **kw)

    def restore(self):
        for c, base in self.types.items():
            c.base, c._d = base, None
        self.types.clear()

    def before(self):
        b = self.b
        self.restore()
        for p in self.walls:
            b.c.grid.get(p).passable = True
        self.walls.clear()
        if any(k == "unbreak" and cheb(b.hero.cell, p) <= 1 for p, k in self.banners.items()):
            b.hero.ds["fort"] = 1

    def begin_turn(self):
        b, h = self.b, self.b.hero
        self.start = h.cell
        self.third = False
        if self.reserve or self.t.active("gm_veteran"):
            self.next_rank = 3
        self.reserve = 0
        for p, k in self.banners.items():
            if k == "3":
                for u in b.foes():
                    if cheb(p, u.cell) <= 1:
                        self.t.fracture(u, 2)
            if cheb(h.cell, p) <= 1:
                if k == "acc_breath":
                    h.ds["momentum"] = min(5, h.ds["momentum"] + 2)
                elif k == "unbreak":
                    h.ds["thorns"] += 2
                elif k == "temper":
                    arsenal.activate(b, h, "flag", 2)
                self.sign("camp", draw=1)

    def plant(self, p, kind):
        if len(self.banners) >= 2:
            old = next(iter(self.banners))
            self.banners.pop(old)
            self.b.field_tiles.pop(old, None)
        self.banners[p] = kind
        self.b.field_tiles[p] = "flag", 2

    def rally(self, center=None):
        b = self.b
        for p in self.banners:
            if center is None or center == p:
                for u in [b.hero, *b.foes()]:
                    if cheb(p, u.cell) <= 1:
                        arsenal.activate(b, u, "flag", 2)

    def order(self):
        if self.t.active("gm_vanguard"):
            self.rally()
            if self.b.once("vanguard", 0):
                self.b.draw(1)

    def provoke(self, u):
        b, h = self.b, self.b.hero
        if b.result or not u.alive or u.ds["stun"] or cheb(u.cell, h.cell) != 1:
            return
        if self.t.active("gm_duel_law"):
            h.ds["counter"] += 1
            if b.once("duel_law", 0):
                b.energy += 1
        self.sign("challenge", guard=4)
        dmg = max(1, (u.intent or {}).get("dmg") or (u.edef or {}).get("dmg") or 4)
        b.say(f"Провокация · {u.name} · {dmg}")
        yield from b.strike(u, h, dmg, "melee")
        yield from b.react()

    def pulse(self, u):
        b = self.b
        n = u.ds["bleed"]
        if not n or not u.alive:
            return 0
        if u is b.hero and self.t.active("gm_fervour"):
            for other in list(b.foes()):
                b.hurt(other, n, u, "bleed")
            u.ds["bleed"] //= 2
            return 0
        old = u.hp
        self.t.bleed_hit(u, spend=True)
        return old - max(0, u.hp)

    def landing(self, u):
        d = direction(self.b.hero.cell, u.cell)
        return tuple(x + dx for x, dx in zip(u.cell, d))

    def can_cross(self, p):
        b = self.b
        x, y = b.hero.cell
        dx, dy = direction((x, y), p)
        if dx and dy and abs(x-p[0]) != abs(y-p[1]):
            return False
        return all(b.c.grid.passable((x+i*dx, y+i*dy)) for i in range(1, cheb((x,y), p)+1))

    def step(self, p):
        b = self.b
        n = cheb(b.hero.cell, p)
        b.c._place(b.hero, p, .15)
        b.walked += n
        b.hero.ds["momentum"] = min(5, b.hero.ds["momentum"] + n)
        yield ("move", 0., b.hero)
        b._enter(b.hero, p)

    def play(self, card, target, old):
        b, h, k, t = self.b, self.b.hero, card.cid, self.t
        ds = h.ds
        if k == "gm_bridge":
            self.bridge = True
        elif k == "gm_reprise":
            self.next_rank = t.rank
        elif k == "gm_deploy":
            self.next_rank = 2
        elif k == "gm_drill_inertia" and ds["momentum"] >= 3:
            self.next_rank = 3
        elif k == "gm_reserve" and self.third:
            self.reserve = 3
        elif k == "gm_retrain":
            c = yield from choose("Смени тип до конца хода", [(c.name, c) for c in b.hand], required=True)
            if c:
                kind = yield from choose("Новый тип", [(name, kind) for kind, name in t.TYPES.items()
                                                       if kind != c.d["type"]], required=True)
                self.types.setdefault(c, c.base)
                c.base, c._d = dict(c.base, type=kind), None
                b.energy += 1
        elif k == "gm_barricade":
            b.c.grid.get(target).passable = False
            self.walls.add(target)
        elif k == "gm_standard" and not self.banners:
            self.plant(target, "temper")
        elif k == "gm_standard":
            p = yield from choose("Перенести знамя", [(cell_name(p), p) for p in self.banners], required=True)
            b.field_tiles.pop(p)
            self.plant(target, self.banners.pop(p))
            self.rally(target)
        elif k == "gm_lance" and not ds["root"]:
            dx, dy = direction(old, target)
            for i in range(1, cheb(old, target)):
                u = next((u for u in b.foes() if u.cell == (old[0]+dx*i, old[1]+dy*i)), None)
                if u:
                    yield from b.strike(h, u, 3*i, "melee")
            if h.alive and b.free(target):
                yield from self.step(target)
        elif k == "gm_exchange" and not ds["root"] and target.alive:
            dest = target.cell
            b.c._place(target, old, .15)
            yield from self.step(dest)
            b._enter(target, old)
            ds["momentum"] = min(5, ds["momentum"] + 2)
        elif k == "gm_drill_acc_tread" and not ds["root"] and b.free(self.landing(target)):
            yield from self.step(self.landing(target))
            ds["momentum"] = min(5, ds["momentum"]+2)
            b.draw(1)
        elif k == "gm_return" and self.start and not ds["root"]:
            path = b.paths(h, 8).get(self.start)
            if path:
                steps = b.walked
                yield from b.walk(h, path)
                b.gain_shield(h, 3*(b.walked-steps))
        elif k in ("gm_drill_hit_back", "gm_drill_duel", "gm_drill_riposte"):
            yield from self.provoke(target)
            if k == "gm_drill_riposte" and h.shield and not b.result:
                b.draw(2)
        elif k == "gm_drill_rampart":
            for u in list(b.foes()):
                yield from self.provoke(u)
        elif k == "gm_magnet":
            for u in sorted(b.foes(), key=lambda u: cheb(u.cell, target.cell)):
                if u is not target and target.alive and cheb(target.cell, u.cell) <= 3:
                    yield from b.push(h, u, 3, d=direction(u.cell, target.cell))
        elif k == "gm_drill_up_press":
            options = [u for u in b.foes() if u is not target and cheb(u.cell, target.cell) <= 4]
            other = yield from choose("В кого бросить?", [(u.name+" "+cell_name(u.cell), u) for u in options], required=True)
            if other:
                for _ in range(4):
                    if not target.alive or b.result:
                        break
                    adjacent = cheb(target.cell, other.cell) == 1
                    prev = target.cell
                    yield from b.push(h, target, 4 if adjacent else 1, d=direction(prev, other.cell))
                    if adjacent or target.cell == prev:
                        break
            else:
                yield from b.push(h, target, 4)
        elif k == "gm_drill_acc_unstoppable":
            n, ds["momentum"] = ds["momentum"], 0
            yield from b.push(h, target, n+1)
        elif k == "gm_drill_fr_ruin":
            n, target.ds["fracture"] = target.ds["fracture"], 0
            for u in list(b.foes()):
                if n and cheb(target.cell, u.cell) <= 1:
                    b.hurt(u, n*4, h, "collision")
        elif k in ("gm_crimson_rite", "gm_drill_limit"):
            ds["bleed"] += 4 if k == "gm_crimson_rite" else 3
            if k == "gm_crimson_rite":
                b.draw(2)
                b.energy += 1
            else:
                b.gain_shield(h, (h.max_hp-h.hp)//3)
            self.sign("scar", guard=5)
        elif k == "gm_drill_frenzy":
            b.hurt(h, 3, None, "hp_cost")
            if h.alive:
                b.draw(2)
                b.energy += 2 * (h.hp*2 <= h.max_hp)
        elif k == "gm_drill_flurry":
            target.ds["bleed"] += ds["bleed"] * 2
            ds["bleed"] = 0
            b._icons(target)
        elif k == "gm_drill_leech":
            b.heal_hero(self.pulse(target)//2)
        elif k == "gm_drill_butcher":
            self.pulse(h)
            for u in list(b.foes()):
                if not b.result:
                    self.pulse(u)
        main = card.d["main"]
        if main.get("standard") and old != h.cell:
            for p in self.banners:
                if cheb(h.cell, p) <= 1:
                    self.rally(p)
        if main.get("revenge") and target in b.foes():
            amount = min(ds["bleed"], 2)
            ds["bleed"] -= amount
            target.ds["bleed"] += amount
            b._icons(target)
        if main.get("challenge") and not b.result:
            ds["counter"] += 1
            foe = next((u for u in b.foes() if cheb(h.cell, u.cell) == 1), None)
            if foe:
                yield from self.provoke(foe)
        if not b.result and 0 < cheb(old, h.cell) <= 2 and t.active("gm_dance"):
            for u in list(b.foes()):
                if cheb(u.cell, h.cell) == 1 and not b.result:
                    yield from b.strike(h, u, 4)
        b._icons(h)
