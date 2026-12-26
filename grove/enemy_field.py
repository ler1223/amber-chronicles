"""Временные объекты врагов. Как мишени Охотницы, не занимают очередь и не мешают победе."""
from sim.combat import ENEMY
from sim.grid import cheb
from sim.unit import Unit
from deck.battle import HAND_MAX, bresenham


def direction(a, b):
    return tuple((y > x) - (y < x) for x, y in zip(a, b))


def plus(p, d):
    return p[0]+d[0], p[1]+d[1]


LABELS = {
    "bomb": "Бомба", "rod": "Громоотвод", "bud": "Бутон", "spore": "Спора",
    "crystal": "Пленённая карта", "ice": "Глыба", "loot": "Добыча", "bone": "Кость",
    "grave": "Могила", "ward": "Оберег", "banner": "Знамя врага",
}
MOVABLE = {"bomb", "rod"}


class Field:
    def __init__(self, battle):
        self.b = battle
        self.pieces = []
        self.serial = 0
        self.free_cards = set()
        self.mist = set()
        self.avalanche = set()
        self.gust = None
        self.chain = None
        self.grown = 0
        self.trails = []

    def of(self, kind, owner=None):
        return [v for v in self.pieces if v.kind == kind and (owner is None or v.owner is owner)]

    def at(self, p):
        return next((v for v in self.pieces if v.cell == p), None)

    def open(self, p):
        b = self.b
        return (b.free(p) and not self.at(p) and p not in b.field_tiles and p not in b.traps
                and b.c.grid.get(p).terrain not in ("chasm", "lava"))

    def place(self, owner, kind, center, turns=1, payload=None, radius=2):
        b = self.b
        p = min((p for p in b.c.grid.in_radius(center, radius) if self.open(p)),
                key=lambda p: (cheb(p, center), cheb(p, b.hero.cell), p), default=None)
        if p is None:
            return
        self.serial += 1
        u = Unit(-30000-self.serial, ENEMY, "grove_prop", b.hero.proto, p)
        b._setup(u, {"name": LABELS[kind], "hp": 1}, "grove_prop")
        u.obj = {"art": "target"}
        u.kind, u.owner, u.payload, u.due = kind, owner, payload, b.turn+turns-1
        u.hp = u.max_hp = 1
        self.pieces.append(u)
        if kind == "ice":
            b.c.grid.get(p).passable = False
        b.fx("grove_field", action="place", piece=kind, cell=p)
        return u

    def remove(self, v, *, reason="break"):
        if not v.alive:
            return
        v.alive = False
        self.pieces.remove(v)
        if v.kind == "ice":
            self.b.c.grid.get(v.cell).passable = True
        self.b.fx("grove_field", action=reason, piece=v.kind, cell=v.cell)

    def shift(self, v, d, n=1):
        if not v.alive:
            return
        start = v.cell
        for _ in range(n):
            p = plus(v.cell, d)
            if not self.open(p):
                break
            v.prev_cell, v.cell = v.cell, p
        if v.cell != start:
            self.b.fx("grove_field", action="move", piece=v.kind, src=start, cell=v.cell)

    def give(self, card, free):
        b = self.b
        if len(b.hand) >= HAND_MAX and not b.merge_partner(card):
            b.draw_pile.append(card)
            b.say(card.name + " · нет места, сверху добора")
            return
        b.receive_card(card)
        if free:
            self.free_cards.add(card.uid)
        b.say(card.name + (" · бесплатно" if free else " · возвращена"))

    def blast(self, cells, dmg, source=None):
        b = self.b
        if not cells or b.result:
            return
        b.zone_fx = (list(cells), .5)
        self.emit_burst(cells, source)
        for u in list(b.c.units):
            if u.alive and not u.obj and u.cell in cells and not b.result:
                b.hurt(u, dmg, source, "blast")

    def destroy(self, v, *, collect=False):
        if not v.alive:
            return
        b, p = self.b, v.cell
        self.remove(v)
        if v.kind == "bomb" or (v.kind == "spore" and b.c.grid.get(p).hazard == "fire"):
            linked = v.kind == "bomb" and self.fused(v.owner)
            cells = set(b.c.grid.in_radius(p, 1))
            if linked:
                for bomb in self.of("bomb", v.owner):
                    cells.update(bresenham(p, bomb.cell))
            b.fx("react", unit=v, what="flare")
            b.fx("grove_field", action="explode", piece=v.kind, cell=p, cells=sorted(cells))
            self.blast(cells, 10 if v.kind == "bomb" else 7)
            for other in list(self.of("bomb")):
                if other.cell in cells and not b.result:
                    self.destroy(other)
        elif v.kind == "crystal" or v.kind == "loot":
            self.give(v.payload, True)
        elif collect and v.kind == "bud":
            b.heal_hero(4)
        elif collect and v.kind in ("ward", "banner"):
            b.gain_shield(b.hero, 6)

    def fused(self, owner):
        return owner.eid in ("crucible_titan", "forge_lord") or self.tier >= 2 or self.b.fight.get("elite")

    def hit(self, v):
        if v.alive and v.kind not in ("rod", "loot", "bud"):
            self.destroy(v)

    def enter(self, u, p):
        b = self.b
        if u.prev_cell in self.mist and p not in self.mist:
            u.mist_strike = True
            if u is b.hero and b.boss_rule_data.get("decree"):
                from deck import boss_rules
                b.boss_rule_data["decree"].clear()
                boss_rules.refresh(b)
                b.say("Туман рассеял указ")
        v = self.at(p)
        if not v:
            return
        if v.kind in MOVABLE:
            self.shift(v, direction(u.prev_cell, p))
            if v.cell == p and self.open(u.prev_cell):
                # У стены меняемся местами, чтобы предмет не остался под ногами.
                v.prev_cell, v.cell = p, u.prev_cell
        elif u is b.hero:
            self.destroy(v, collect=True)
        elif v.kind in ("grave", "bone"):
            self.remove(v)

    def arcs(self):
        for owner in dict.fromkeys(v.owner for v in self.of("rod")):
            rods = self.of("rod", owner)
            if len(rods) < 2:
                continue
            points = [v.cell for v in rods]
            if len(points) > 2:
                points.append(points[0])
            yield owner, [bresenham(a, z) for a, z in zip(points, points[1:])]

    def emit_burst(self, cells, source=None):
        self.b.fx("grove_field", action="burst", cells=sorted(cells),
                  eid=getattr(source, "eid", None))

    def scatter(self, u, kind, n, turns=1, center=None):
        h = self.b.hero.cell
        for _ in range(n):
            if not self.place(u, kind, center or plus(h, (1, 0)), turns):
                break

    def prepare(self, u):
        b, h, k = self.b, self.b.hero, u.eid
        x, y = h.cell
        if k in ("mist_keeper", "toad_queen"):
            col = (max(p[0] for p in b.c.grid.cells) - b.turn + 1) % (1+max(p[0] for p in b.c.grid.cells))
            self.mist = {p for p in b.c.grid.cells if p[0] in (col, col-1)}
        elif k in ("powder_rat", "forge_lord", "crucible_titan"):
            if k == "forge_lord":
                for v in self.of("bomb", u):
                    self.shift(v, (-1, 0))
            if k == "powder_rat" and not self.tier:
                # До первого усиления даём ход между взрывами и не запираем героя у края.
                if b.turn % 3 == 1:
                    self.place(u, "bomb", (x+1, y+(-1 if b.turn % 2 else 1)), 2)
                    if b.journey.level == 4 and b.journey.stage:
                        self.place(u, "bomb", u.cell, 2, radius=1)
            elif len(self.of("bomb", u)) < 3:
                for offset in (-1, 1):
                    self.place(u, "bomb", (x+1, y+offset), 2)
        elif k == "frog_shaman" and b.turn % 2:
            self.scatter(u, "bud", 2 if self.tier else 1)
        elif k == "slime_king" and not getattr(u, "split_done", False) and (
                b.turn == 1 or (b.journey.level == 4 and b.turn % 3 == 1)):
            self.scatter(u, "bud", 1)
        elif k in ("spore_shroom", "bog_horror", "kvaks"):
            if b.turn % 2 and len(self.of("spore")) < 4 and self.grown < 4:
                self.scatter(u, "spore", 2 if self.tier or k == "kvaks" else 1, 2)
        elif k in ("rust_captain", "warchief") or (k == "frost_shaman" and b.turn % 2):
            self.scatter(u, "ward" if k == "frost_shaman" else "banner", 1)
        elif k in ("stormcaller", "storm_champion", "storm_khan") and not self.of("rod"):
            for target in [(x, y-2), (x, y+2)] + ([(x+3, y)] if k == "storm_khan" else []):
                self.place(u, "rod", target)
        elif k in ("chain_smith", "overseer_groh"):
            self.chain = next((f for f in b.foes() if f is not u), None)
        elif k in ("ice_witch", "ice_queen", "crypt_warden") and b.turn % 2 and not self.of("crystal"):
            for _ in range(2 if k == "ice_queen" else 1):
                candidates = [c for c in b.hand if not c.d.get("token") and c.d["main"]["target"] != "cell_step"]
                if not candidates or len(b.hand) <= 2:
                    break
                c = max(candidates, key=b.effective_cost)
                if self.place(u, "crystal", (x+1, y), payload=c):
                    b.hand.remove(c)
        elif k == "yeti_alpha":
            self.avalanche = {p for p in b.c.grid.cells if p[1] == (b.turn-1) % (1+max(q[1] for q in b.c.grid.cells))}
        elif k == "storm_herald":
            self.gust = ((1,0), (0,1), (-1,0), (0,-1))[(b.turn-1) % 4]

    def clear_owner(self, u):
        if u.eid in ("mist_keeper", "toad_queen"):
            self.mist.clear()
        if u.eid == "yeti_alpha":
            self.avalanche.clear()
        if u.eid == "storm_herald":
            self.gust = None
        if u.eid in ("chain_smith", "overseer_groh"):
            self.chain = None
        for v in list(self.pieces):
            if v.owner is u and v.kind not in ("bomb", "loot", "spore", "ice"):
                self.remove(v, reason="expire")
                if v.kind == "crystal":
                    self.give(v.payload, True)

    def spawn(self, eid, p, *, fallen=False):
        b = self.b
        if not b.free(p):
            return
        d = b.edefs[eid]
        v = b.c._spawn(ENEMY, d["sprite"], b.gd.enemies[d["sprite"]], p)
        b._setup(v, d, eid)
        if fallen:
            v.hp = max(1, v.max_hp//2)
            v.risen = v.from_grave = True
        else:
            self.grown += 1
            v.hp = v.max_hp = min(v.hp, 9)
        v.ds["stun"] = True
        b.choose_intent(v)
        b.fx("portal", cell=p)

    def ignite(self):
        for v in self.of("spore"):
            if self.b.c.grid.get(v.cell).hazard == "fire":
                self.destroy(v)

    def resolve(self):
        b = self.b
        self.ignite()
        trails, self.trails = self.trails, []
        for owner, cells, drift in trails:
            if not owner.alive or owner.ds["stun"] or b.result:
                continue
            if drift:
                for unit in [b.hero, *b.foes()]:
                    if unit is not owner and unit.cell in cells and not b.result:
                        yield from b.push(owner, unit, 2, d=drift)
            else:
                self.blast(cells, 6, owner)
            yield ("wait", .15)
        for u, lines in self.arcs():
            if u.ds["stun"]:
                continue
            zone = {p for line in lines for p in line}
            if u.eid == "storm_champion" and u.cell in zone:
                u.shield = 0
                u.ds["stun"] = True
            b.fx("grove_field", action="discharge", lines=[[tuple(p) for p in line] for line in lines],
                 cells=sorted(zone), eid=u.eid)
            self.blast(zone, 9 + 2*self.tier)
            yield ("wait", .25)
        if self.gust:
            for unit in [b.hero, *b.foes()]:
                if unit.alive and not b.result and self.gust:
                    yield from b.push(b.hero, unit, 2, d=self.gust)
        if self.avalanche:
            self.blast(self.avalanche, 10)
            boss = self.first("yeti_alpha")
            if boss:
                for p in sorted(self.avalanche)[::4]:
                    self.place(boss, "ice", p, turns=3, radius=0)
        for v in list(self.pieces):
            if b.result:
                break
            if not v.alive:
                continue
            k, u, p = v.kind, v.owner, v.cell
            if k == "ice" and u.eid == "frost_giant" and b.turn % 2 == 0:
                self.remove(v, reason="break")
                self.blast(set(b.c.grid.in_radius(p, 1)), 8)
                continue
            if v.due > b.turn:
                continue
            if k == "bomb":
                self.destroy(v)
                yield ("wait", .18)
                continue
            self.remove(v, reason="expire" if k == "ice" else "break")
            if k in ("crystal", "loot"):
                self.give(v.payload, False)
            elif k == "spore" and self.grown < 4:
                self.spawn("spore_shroom", p)
            elif (u.alive and not u.ds["stun"]) or (k == "grave" and u.eid == "grave_hound"):
                if k == "grave":
                    self.spawn(v.payload, p, fallen=True)
                elif k in ("bone", "bud"):
                    ally = u if k == "bone" else max(b.foes(), key=lambda a: a.max_hp-a.hp)
                    ally.hp = min(ally.max_hp, ally.hp + (5 if k == "bone" else 6))
                elif k in ("banner", "ward"):
                    ally = min(b.foes(), key=lambda a: cheb(p, a.cell))
                    ally.next_ward = getattr(ally, "next_ward", 0) + 6
                    if k == "banner":
                        ally.ds["strength"] += 1
