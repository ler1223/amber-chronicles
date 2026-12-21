"""Вражеские намерения и реакции. Состояние принадлежит конкретному бою."""
from deck import model as M
from deck.battle import bresenham
from sim.grid import cheb
from .enemy_field import Field, plus, direction
from .menagerie import BOSSES, TRAITS

TYPES = {"attack": "Атака", "skill": "Способность", "power": "Сила"}
BAD = ("poison", "bleed", "burn", "mark", "weak", "root", "frost", "vulnerable", "fracture", "stun")


class Opposition(Field):
    def __init__(self, b):
        super().__init__(b)
        j = b.journey
        stage = j.stage + j.cycle*25 if j.level == 4 else getattr(j, "short_stage", 0)*5
        self.tier = min(2, stage//10)
        self.watches = {}
        self.last_type = None
        self.pending = []
        self.swallowed = set()
        self.casting = False
        self.active = False
        self.pair = ()
        self.ink = None
        self.facing = {}
        self.trace = {}

    def first(self, *ids):
        return next((u for u in self.b.foes() if u.eid in ids and not u.ds["stun"]), None)

    def description(self, u):
        info = TRAITS.get(u.eid) or BOSSES.get(u.eid)
        text = info[1] if info else ""
        if u.eid == "free_golem" and getattr(u, "cracked", False):
            text = "Панцирь разбит до конца боя."
        if u.eid == "mirror_knight":
            text = text.replace("6 щита", f"{6+2*self.tier} щита")
        if u.eid == "mimic":
            text += f" Предел эха — {12+4*self.tier}."
        if u.eid == "stormcaller":
            text = text.replace("на 9", f"на {9+2*self.tier}")
        if u.eid == "banshee":
            text = text.replace("3 урона", f"{3+self.tier} урона")
        if self.tier and u.eid == "powder_rat":
            text += " Притягивает к бомбе."
            if self.fused(u):
                text += " Общий фитиль."
        if self.tier and u.eid == "watch_eye":
            text += f" Радиус {self.tier}."
        if (u.intent or {}).get("upgrade"):
            text += " " + u.intent["upgrade"]
        if (u.intent or {}).get("friendly_fire"):
            text += " Задевает своих."
        return text.strip()

    def intent(self, u):
        b, it, k = self.b, u.intent, u.eid
        if k == "skeleton_archer" and getattr(u, "arrows", 2) <= 0:
            u.ds["aim"] = 0
            u.intent = dict(kind="melee", name="Костяной кинжал", dmg=5)
            return
        if k == "skeleton" and getattr(u, "stranded", 0) >= 2:
            dest = min((p for p in b.c.grid.in_radius(b.hero.cell, 1) if self.open(p)),
                       key=lambda p: (cheb(p, u.cell), p), default=None)
            if dest is not None:
                u.intent = dict(kind="zone", name="Подкоп", shape="cell", cells=[dest], dmg=0, tunnel=dest)
                return
        if k == "frost_shaman" and it["kind"] == "heal":
            u.intent = dict(kind="shot", name="Стрела инея", dmg=5, range=5)
            return
        if k == "necromancer" and it["kind"] == "summon" and (
                len(b.foes()) >= 3 or getattr(u, "raised", 0) >= 2):
            u.intent = dict(kind="shot", name="Костяная игла", dmg=5, range=6)
            return
        if k == "toad_queen" and it["kind"] == "curse" and getattr(u, "mud_phase", None) == u.phase:
            u.intent = dict(kind="shot", name="Ядовитая слюна", dmg=7, range=6)
            return
        if k == "toad_queen" and it["kind"] == "heal":
            u.intent = dict(kind="zone", name="Приговор", shape="target", r=1, dmg=8,
                            friendly_fire=True)
            u.intent["cells"] = b.zone_cells(u, u.intent)
            return
        if k == "ice_archer" and it["kind"] == "shot":
            it.update(kind="zone", name="Ледяное копьё", shape="row" if u.cyc % 4 else "col")
            it["cells"] = b.zone_cells(u, it)
            u.ds["aim"] = 1
        if k == "yeti" and it["kind"] == "roar" and self.of("ice"):
            v = min(self.of("ice"), key=lambda v: cheb(v.cell, u.cell))
            it.update(kind="zone", name="Бросок льда", ice_source=v.cell, shape="target", r=1, dmg=8)
            it["cells"] = b.zone_cells(u, it)
        if it["kind"] in ("charge", "zone"):
            it["friendly_fire"] = True
        if not self.tier or k in BOSSES:
            return
        if it["kind"] == "charge" and k not in ("free_golem", "wind_rider"):
            it["push"] = max(it.get("push", 0), self.tier)
            it["upgrade"] = f"Толчок на {it['push']}."
            if self.tier == 2:
                it["wake"] = True
                it["upgrade"] += " Оставит опасный след на ход."
        if it["kind"] == "zone" and k in ("poacher","bog_archer","ice_archer","bounty_hunter","bog_trapper"):
            it["hazard"] = "fog" if self.tier == 1 else "briar"
            it["upgrade"] = "После залпа остаётся туман." if self.tier == 1 else "После залпа остаются шипы."
        if k == "reed_militia" and it["kind"] == "guard":
            it["r"] = 3
            it["upgrade"] = "Теперь прикрывает строй в радиусе 3."

    def start(self):
        b = self.b
        self.active = True
        self.watches.clear()
        self.facing.clear()
        self.mist.clear()
        self.free_cards.clear()
        self.last_type = self.gust = self.chain = self.ink = None
        self.pair = ()
        self.avalanche.clear()
        for u in b.foes():
            u.shield += getattr(u, "next_ward", 0)
            u.next_ward = 0
            u.cry = 0
            u.round_hp = u.hp
            if u.ds["stun"]:
                continue
            self.prepare(u)
            if u.eid == "watch_eye":
                self.watches[u] = {p for p in b.c.grid.cells if cheb(p, b.hero.cell) <= self.tier}
            elif u.eid == "banshee":
                u.ban = ("attack", "skill", "power")[(b.turn-1) % 3]
            elif u.eid == "slag_thief" and b.turn % 2 and b.draw_pile and not getattr(u, "prize", None):
                u.prize = b.draw_pile.pop()
                u.intent = dict(kind="escape", name="Унести добычу")
            elif u.eid == "spell_eater":
                u.hungry = True
            elif u.eid == "lich" and u.phase and not self.of("grave"):
                self.place(u, "grave", b.hero.cell, payload="skeleton")
        eligible = [c for c in b.hand if self.can_echo(c)]
        if eligible and self.first("curse_scribe", "crypt_abbot"):
            self.ink = eligible[(b.turn-1) % len(eligible)]
        if len(eligible) >= 2 and self.first("puppeteer"):
            self.pair = (eligible[0], eligible[-1])

    @staticmethod
    def can_echo(c):
        return (not c.d.get("token") and not c.d.get("x_cost") and not c.d["main"].get("power")
                and c.d["main"]["target"] in ("self", "enemy", "area", "cell_step", "cell_any", "cell_dash")
                and "unactivatable" not in M.card_rules(c.d))

    def eater(self, c):
        if self.casting or not self.can_echo(c) or c.d["main"]["target"] not in ("area", "enemy"):
            return None
        if not {"fire", "spell"}.intersection(c.tag_ids):
            return None
        u = self.first("spell_eater")
        return u if u and getattr(u, "hungry", False) else None

    def begin_card(self, c):
        b, kind = self.b, c.d["type"]
        for u in b.foes():
            if u.ds["stun"]:
                continue
            if u.eid == "mirror_knight":
                if self.last_type == kind:
                    u.shield += 6 + 2*self.tier
                elif self.last_type:
                    u.shield = 0
            elif u.eid == "banshee" and getattr(u, "ban", None) == kind:
                u.cry += 3 + self.tier
        self.last_type = kind
        eater = self.eater(c)
        if eater:
            eater.hungry = False
            eater.meal = getattr(eater, "meal", []) + [c]
            self.swallowed.add(c.uid)
            b.say("Поглощено · " + c.name)
            return True
        return False

    def object_targets(self, c, mode):
        if not self.pieces:
            return []
        actions = {o["op"] for o in c.d[mode].get("do", ())}
        movable = bool(actions & {"push", "pull"}) or c.cid in ("gm_drill_acc_unstoppable", "gm_drill_up_press")
        hit = bool(actions & {"damage", "body_slam", "burn"}) or c.d["type"] == "attack"
        return [v for v in self.pieces if (movable and v.kind in ("rod", "bomb")) or
                (hit and v.kind not in ("rod", "bud", "loot"))]

    def bonus_draw(self):
        if self.active and not self.b.enemy_phase:
            for u in list(self.b.foes()):
                if u.eid == "mana_tick" and not u.ds["stun"]:
                    u.charge = getattr(u, "charge", 0)+1
                    if u.charge >= 5:
                        zone = set(self.b.c.grid.in_radius(u.cell, 2))
                        self.blast(zone - {u.cell}, 14)
                        if u.alive:
                            self.b.die(u)

    def before_damage(self, u, n, src, kind):
        if kind in ("poison", "burn", "bleed", "hp_cost") or n <= 0:
            return n
        if src and getattr(src, "mist_strike", False) and kind in ("melee", "shot", "spell"):
            n += 4
            src.mist_strike = False
        if getattr(u, "eid", None) == "free_golem" and not getattr(u, "cracked", False):
            return (n+1)//2
        if getattr(u, "eid", None) == "old_tooth" and self.b.c.grid.get(u.cell).terrain == "water":
            return (n+1)//2
        return n

    def crack(self, u):
        if getattr(u, "eid", None) == "free_golem" and u.alive and not getattr(u, "cracked", False):
            u.cracked = True
            self.b.say("Панцирь расколот")
            self.b.fx("react", unit=u, what="flare")

    def damage(self, u, old, src, kind):
        b = self.b
        if old <= u.hp or u.obj:
            return
        if src is b.hero and not b.enemy_phase and kind in ("shot", "melee", "spell"):
            c = b.run_relics.active_card
            if c and c.d["type"] == "attack" and self.first("mimic"):
                self.trace[c.uid] = self.trace.get(c.uid, 0) + old - max(0, u.hp)
            if u.alive and u.eid == "sellsword" and u not in self.facing:
                self.facing[u] = direction(u.cell, b.hero.cell)
        if not u.alive:
            return
        if u.eid == "slag_thief" and getattr(u, "prize", None):
            if not self.place(u, "loot", u.cell, 2, u.prize):
                self.give(u.prize, True)
            u.prize = None
        if u.eid == "bone_golem":
            stage = (u.max_hp-u.hp)*4//u.max_hp
            for _ in range(getattr(u, "lost_bones", 0), stage):
                self.scatter(u, "bone", 2, 2, u.cell)
            u.lost_bones = max(getattr(u, "lost_bones", 0), stage)
        if u.eid in ("ice_golem", "frost_giant", "frost_wyrmling") and src is b.hero:
            if len(self.of("ice")) < 5 and (u.eid != "frost_wyrmling" or b.once("wyrm_ice", 0)):
                self.place(u, "ice", u.cell, turns=2, radius=1)

    def death(self, u):
        if getattr(u, "prize", None):
            self.give(u.prize, True)
            u.prize = None
        self.clear_owner(u)
        if u.eid == "spell_eater":
            self.pending.extend(getattr(u, "meal", []))
        if u.eid == "puppeteer":
            self.pair = ()
        if u.eid in ("curse_scribe", "crypt_abbot"):
            self.ink = None
        self.watches.pop(u, None)
        necro = self.first("necromancer", "lich", "death_knight")
        if u.eid == "grave_hound" and not necro:
            necro = u
        if (necro and not getattr(u, "from_grave", False) and u.eid in self.b.edefs
                and not (u.edef or {}).get("boss") and u.eid not in BOSSES and not self.b.result):
            self.place(necro, "grave", u.cell, 2, u.eid)

    def replay(self, card, target=None, *, partner=False):
        b = self.b
        if self.casting or b.result:
            return
        if partner:
            if card not in b.hand:
                return
            echo = card
        else:
            echo = b.run.attach_card(M.Card(card.cid, b.run.defs))
            echo.base, echo.rank, echo._lvl = card.base, card.rank, card._lvl
            echo.added_tags, echo.heat_payment = card.added_tags, card.heat_payment
            echo.temporary_rules = frozenset({"exhaust"})
            b.hand.append(echo)
        old = b._free_cast, b._free_cast_card
        b._free_cast, b._free_cast_card = True, echo
        self.casting = True
        try:
            options = b.targets(echo, "main", auto=True)
            if options:
                if target not in options:
                    target = b.rng.choice(options) if partner else b.auto_target(echo, "main", auto=True)
                if target not in options:
                    target = options[0]
                b.say("Эхо · " + card.name)
                yield from b.play(echo, "main", target, free=True, auto=True)
        finally:
            self.casting = False
            b._free_cast, b._free_cast_card = old
            if not partner:
                for pile in (b.hand, b.used, b.discard, b.exhaust, b.draw_pile):
                    if echo in pile:
                        pile.remove(echo)

    def release(self):
        while self.pending and not self.casting and not self.b.result:
            yield from self.replay(self.pending.pop(0))

    def after_card(self, c, target, old, index):
        b = self.b
        absorbed = c.uid in self.swallowed
        self.swallowed.discard(c.uid)
        main = c.d["main"]
        if not absorbed and main["target"] == "area" and "balance" not in main and (
                c.d["type"] == "attack" or any(o["op"] in ("damage", "burn") for o in main["do"])):
            for v in list(self.pieces):
                if cheb(v.cell, target) <= b.effect_radius(main):
                    self.hit(v)
        self.ignite()
        for u, cells in list(self.watches.items()):
            if old in cells and u.alive and not u.ds["stun"] and not b.result:
                del self.watches[u]
                yield from b.strike(u, b.hero, 5, "shot")
        damage = self.trace.pop(c.uid, 0)
        if damage and (m := self.first("mimic")):
            area = tuple(b.c.grid.in_radius(b.hero.cell, min(1, b.effect_radius(main)))) if main["target"] == "area" else (b.hero.cell,)
            m.intent = dict(kind="zone", name="Эхо · "+c.name, cells=area, dmg=min(damage, 12+4*self.tier),
                            friendly_fire=True, shape="cell")
        if self.ink is c and self.first("curse_scribe", "crypt_abbot"):
            self.ink = None
            if index == 3 and not absorbed:
                yield from self.replay(c, target)
        if c in self.pair and self.first("puppeteer"):
            other = next(x for x in self.pair if x is not c)
            self.pair = ()
            yield from self.replay(other, partner=True)
        yield from self.release()

    def moved(self, old):
        b = self.b
        if b.hero.cell == old or b.enemy_phase or b.result:
            return
        if self.chain and self.chain.alive and cheb(self.chain.cell, b.hero.cell) > 3:
            yield from b.push(b.hero, self.chain, cheb(self.chain.cell, b.hero.cell)-3, toward=True)
        for u in b.foes():
            if u.eid == "bounty_hunter" and not u.ds["root"] and not u.ds["stun"]:
                p = plus(u.cell, direction(u.cell, b.hero.cell))
                if b.free(p):
                    yield from b.walk(u, [p])

    def counter(self, u):
        h = self.b.hero
        return (u in self.facing and cheb(u.cell, h.cell) == 1
                and sum(a*z for a,z in zip(self.facing[u], direction(u.cell, h.cell))) >= 0)

    def act(self, u, normal):
        b = self.b
        it = u.intent or {}
        kind = it.get("kind")
        if it.get("tunnel"):
            p = it["tunnel"]
            if not u.ds["root"] and self.open(p):
                b.fx("portal", cell=p)
                yield from b.walk(u, [p])
            u.stranded = 0
            return
        if kind == "escape":
            if getattr(u, "prize", None):
                paths = b.paths(u, u.speed)
                if paths and not u.ds["root"]:
                    dest = max(paths, key=lambda p: cheb(p, b.hero.cell))
                    yield from b.walk(u, paths[dest])
            return
        if u.cell in self.mist and kind in ("shot", "pull") and cheb(u.cell, b.hero.cell) > 1:
            path = b.enemy_move_to(u, lambda p: cheb(p, b.hero.cell) == 1, lambda p: cheb(p, b.hero.cell))
            yield from b.walk(u, path)
            return
        if it.get("ice_source"):
            shard = self.at(it["ice_source"])
            if not shard or shard.kind != "ice":
                return
            self.remove(shard)
        old = u.cell
        hero_cell = b.hero.cell
        if kind == "summon" and u.eid == "necromancer":
            u.raised = getattr(u, "raised", 0) + 1
        if kind == "curse" and u.eid == "toad_queen":
            u.mud_phase = u.phase
        fired = kind == "shot" and b.in_fire_zone(u, it)
        yield from normal(u)
        if b.result or not u.alive:
            return
        if u.eid == "skeleton" and kind == "melee":
            stuck = old == u.cell and cheb(u.cell, b.hero.cell) > 1 and not u.ds["root"]
            u.stranded = getattr(u, "stranded", 0) + 1 if stuck else 0
        if u.eid == "skeleton_archer" and (fired or kind == "zone"):
            u.arrows = getattr(u, "arrows", 2) - 1
        if u.eid == "ice_archer" and kind == "zone" and it.get("cells"):
            self.place(u, "ice", it["cells"][len(it["cells"])//2], turns=2)
        if u.eid == "wind_rider" and kind == "charge" and old != u.cell:
            self.trails.append((u, set(bresenham(old, u.cell)), it["dir"]))
        if it.get("wake") and old != u.cell:
            self.trails.append((u, set(bresenham(old, u.cell)[:-1]), None))
        if fired and u.eid in ("thunder_elemental", "hammer_thrower"):
            cells = {hero_cell} if u.eid == "thunder_elemental" else set(bresenham(hero_cell, old)[:-1])
            self.trails.append((u, cells, None))
        if u.eid == "powder_rat" and self.tier and self.of("bomb", u) and not b.hero.ds["root"]:
            p = min(self.of("bomb", u), key=lambda v: cheb(v.cell, b.hero.cell)).cell
            if cheb(p, b.hero.cell) > 1:
                yield from b.push(u, b.hero, 1, d=direction(b.hero.cell, p))
        if kind == "charge" and u.eid == "free_golem" and not u.ds["root"]:
            nxt = plus(u.cell, it["dir"])
            if not b.c.grid.passable(nxt):
                self.crack(u)
        if (kind == "charge" and u.eid == "storm_hawk") or (u.eid == "steppe_ogre" and kind == "melee"):
            for other in [*b.enemy_victims(), *b.foes()]:
                if other is not u and other.alive and cheb(u.cell, other.cell) == 1 and not b.result:
                    yield from b.push(u, other, 1)
        yield from self.release()

    def end(self):
        b = self.b
        self.active = False
        if self.ink in b.hand and self.first("curse_scribe", "crypt_abbot"):
            b.hurt(b.hero, 4, None, "hp_cost")
        for u in list(b.foes()):
            if b.result:
                return
            if u.ds["stun"] or not u.alive:
                continue
            if u.eid == "banshee" and getattr(u, "cry", 0):
                b.hurt(b.hero, u.cry, u, "spell")
            elif u.eid == "blood_ghoul" and not any(u.ds.get(s) for s in BAD):
                u.hp = max(u.hp, getattr(u, "round_hp", u.hp))
            elif self.counter(u):
                yield from b.strike(u, b.hero, 6, "melee")
            elif u.eid == "bellows_keeper" and b.turn % 2 == 0:
                for p in b.c.grid.in_radius(u.cell, 2):
                    if b.c.grid.get(p).hazard == "oil":
                        b.set_surface(p, "fire")
                bombs = self.of("bomb")
                if bombs:
                    self.destroy(min(bombs, key=lambda v: cheb(v.cell, u.cell)))
        yield from self.release()
