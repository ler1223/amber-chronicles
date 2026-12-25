"""Перестроение, провокация и контроль клеток Наёмника."""
from deck.battle import HAND_MAX
from sim.grid import cheb
from .expansion import choose, cell_name
from . import arsenal


def op(kind, n=0, **kw):
    d = {"op": kind, "n": n}
    d.update(kw)
    return d


def direction(a, b):
    return tuple((y > x) - (y < x) for x, y in zip(a, b))


class Company:
    def __init__(self, b):
        self.b = b
        self.t = b.techniques
        self.banners = {}
        self.posts = {}
        self.free_order = False
        self.walls = set()
        self.types = {}
        self.start = None
        self.next_rank = self.reserve = 0
        self.bridge = self.third = False
        self.egg_events = set()

    def sign(self, key, **kw):
        return hasattr(self.b, "sign") and self.b.sign("merc_" + key, True, **kw)

    def restore(self):
        for c, base in self.types.items():
            c.base, c._d = base, None
            setattr(c, "_merc_flip", False)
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
        self.egg_events.clear()
        if self.reserve or self.t.active("gm_veteran"):
            self.next_rank = 3
        self.reserve = 0
        if self.t.active("gm_unstoppable"):
            h.ds["momentum"] = min(b.hero_def.get("momentum_max", 5), h.ds["momentum"] + 1)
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

    def plant_post(self, cell):
        if len(self.posts) >= 2:
            self.remove_post(next(iter(self.posts)))
        self.posts[cell] = 0
        self.b.field_tiles[cell] = ("post", 1)
        self.b.say("Тренировочный столб", (214, 178, 124))

    def remove_post(self, cell):
        self.posts.pop(cell, None)
        self.b.field_tiles.pop(cell, None)

    def post_near(self):
        h = self.b.hero
        return [p for p in self.posts if cheb(p, h.cell) <= 1]

    def feed_post(self, card):
        b, h = self.b, self.b.hero
        cells = self.post_near()
        if not cells or not b.hand or card.d.get("type") != "attack" or not b.once("post_feed", 0):
            return
        c = yield from choose("Скормить карту столбу?", [(x.name, x) for x in list(b.hand)])
        if c is None or c not in b.hand:
            return
        b.hand.remove(c)
        yield from b.exhaust_card(c)
        cell = min(cells, key=lambda p: cheb(p, h.cell))
        self.posts[cell] = min(3, self.posts[cell] + 1)
        b.field_tiles[cell] = ("post", max(1, self.posts[cell]))
        h.ds["charge"] = min(3, h.ds.get("charge", 0) + 1)
        b.say(f"Столб · {self.posts[cell]}/3 · +1 Заряд", (235, 210, 160))
        b._icons(h)
        if self.posts[cell] >= 3:
            self.post_burst(cell)

    def post_burst(self, cell):
        b, h = self.b, self.b.hero
        self.remove_post(cell)
        b.say("Тренировочный столб разлетелся!", (240, 200, 130))
        for foe in list(b.foes()):
            if foe.alive and not b.result and cheb(foe.cell, cell) <= 1:
                b.hurt(foe, 5, h, "spell")
                if foe.alive:
                    self.t.fracture(foe, 2)
        if not b.result:
            h.ds["charge"] = min(3, h.ds.get("charge", 0) + 2)
            b.draw(1)
            b._icons(h)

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
        old = u.hp
        if not u.ds["bleed"] or not u.alive:
            return 0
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
        self.on_step_event()

    def token_card(self, cid):
        return next((c for c in self.b.hand if c.cid == cid), None)

    def spend_token(self, cid):
        tok = self.token_card(cid)
        if tok is None:
            return False
        self.b.hand.remove(tok)
        if tok not in self.b.exhaust:
            self.b.exhaust.append(tok)
        self.b.say(f"Потрачен: {tok.name}", (238, 214, 150))
        self.sign("scar", guard=5)
        return True

    def on_shield_gained(self, gained=0):
        if gained > 0 and self.spend_token("gm_tok_shield"):
            self.b.hero.ds["counter"] += 1
            self.b.fx("status", unit=self.b.hero, el="counter")
        self.quest_event("shield")

    def on_damage_dealt(self):
        self.quest_event("hit")

    def on_step_event(self):
        b = self.b
        if self.spend_token("gm_tok_step"):
            h = b.hero
            h.ds["momentum"] = min(b.hero_def.get("momentum_max", 5), h.ds["momentum"] + 1)
        self.quest_event("step")

    def quest_event(self, kind):
        tok = self.token_card("gm_tok_egg")
        if tok is None or kind in self.egg_events:
            return
        self.egg_events.add(kind)
        tok.egg_charges = getattr(tok, "egg_charges", 0) + 1
        n = tok.egg_charges
        text = (f"Заряды: {n}/3. +1 заряд, когда впервые за ход получаешь защиту, наносишь урон и делаешь шаг. "
                "При 3 зарядах вылупляется: всем врагам 6 урона и Надлом 2, ты получаешь 1 энергию и берёшь 2 карты.")
        base = dict(tok.base)
        base["main"] = dict(tok.base["main"], do=[{"op": "note", "text": text}])
        tok.base, tok._d = base, None
        self.b.say(f"Золотое яйцо · {n}/3", (255, 221, 130))
        if n >= 3:
            self.hatch_egg(tok)

    def hatch_egg(self, tok):
        b = self.b
        if tok in b.hand:
            b.hand.remove(tok)
        if tok not in b.exhaust:
            b.exhaust.append(tok)
        b.say("Золотое яйцо вылупилось!", (255, 221, 130))
        for foe in list(b.foes()):
            if foe.alive and not getattr(foe, "obj", None) and not b.result:
                b.hurt(foe, 6, b.hero, "spell")
                if foe.alive:
                    self.t.fracture(foe, 2)
        if not b.result:
            b.energy += 1
            b.draw(2)

    def return_partner(self, partner_cid, key):
        b = self.b
        if len(b.hand) >= HAND_MAX:
            return False
        for pile in (b.used, b.discard):
            c = next((x for x in reversed(pile) if x.cid == partner_cid), None)
            if c is not None and b.once(key, 0):
                pile.remove(c)
                b.receive_card(c)
                b.say(f"{c.name} возвращается в руку", (215, 241, 161))
                self.seal_on_return(c)
                return True
        return False

    def seal_on_return(self, card, main=None):
        main = card.d["main"] if main is None else main
        if card is None or not main.get("seal_flip_return"):
            return
        b, h = self.b, self.b.hero
        b.gain_shield(h, 3)
        h.ds["charge"] = min(3, h.ds.get("charge", 0) + 1)
        b._icons(h)
        b.say(f"Двойное дно · {card.name} · 3 защиты и 1 Заряд", (150, 220, 255))

    def flip_and_return(self, card):
        b = self.b
        if len(b.hand) >= HAND_MAX or not b.once("flip_" + card.cid, 0):
            return False
        orig = self.types.get(card, card.base)
        flip = orig.get("flip")
        if not flip:
            return False
        self.types.setdefault(card, orig)
        if getattr(card, "_merc_flip", False):
            card.base = orig
            card._merc_flip = False
        else:
            alt = dict(orig)
            alt.pop("flip", None)
            alt.update(flip)
            card.base = alt
            card._merc_flip = True
        card._d = None
        for pile in (b.used, b.discard):
            if card in pile:
                pile.remove(card)
        b.receive_card(card)
        b.say(f"{card.name} возвращается в руку", (215, 241, 161))
        self.seal_on_return(card, orig.get("main", {}))
        return True

    def play(self, card, target, old):
        b, h, k, t = self.b, self.b.hero, card.cid, self.t
        if b.is_spot(target):
            target = target[1]
        ds = h.ds
        if k == "gm_bridge":
            self.bridge = True
        elif k == "gm_reprise":
            self.next_rank = t.rank
        elif k == "gm_deploy":
            self.next_rank = 2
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
        elif k == "gm_drill_flurry":
            other = self.t.nearest(target, b.foes())
            amount = target.ds.get("bleed", 0)
            if other is not None and amount:
                target.ds["bleed"] = 0
                other.ds["bleed"] += amount * 2
                b._icons(target)
                b._icons(other)
                b.say(f"Переливание · {other.name} · кровотечение {other.ds['bleed']}", (220, 130, 120))
        elif k == "gm_drill_leech":
            b.heal_hero(self.pulse(target)//2)
        elif k == "gm_drill_butcher":
            for u in list(b.foes()):
                if not b.result:
                    self.pulse(u)
        elif k == "gm_anchor_tow":
            if target is not None and hasattr(target, "cell") and cheb(target.cell, h.cell) <= 1 and not b.result:
                yield from b.apply(h, [op("temper_named", card="gm_anchor_shot", n=2, cap=20, name="Якорь"),
                                        op("charge", 1)], target, {"card": card})
        elif k == "gm_power_charge":
            if isinstance(target, tuple) and not b.result:
                self.plant_post(target)
                for foe in list(b.foes()):
                    if foe.alive and not b.result and cheb(foe.cell, target) <= 1:
                        yield from b.apply(h, [op("damage", 4)], foe, {"card": card})
                for foe in list(b.foes()):
                    if foe.alive and not b.result and cheb(foe.cell, target) <= 1:
                        yield from b.push(h, foe, 1, d=direction(target, foe.cell), card=card,
                                         on_collide=[op("charge", 1)])
        elif k == "gm_overpower_ii":
            choice = yield from choose("Пересилить", [
                ("Защита и слабость", "guard"),
                ("Уязвимость всем", "break"),
            ], required=True)
            if choice == "guard":
                yield from b.apply(h, [op("block", 10),
                                       {"op": "aoe_adjacent", "do": [op("weak", 2)]}], None, {"card": card})
            else:
                yield from b.apply(h, [{"op": "all_foes", "do": [op("weak", 2), op("vulnerable", 1)]}],
                                   None, {"card": card})
        elif k == "gm_warming_up_iv":
            choice = yield from choose("Разминка перед рывком", [
                ("2 Заряда и 2 Разгона", "charge"),
                ("1 Заряд, скидка 2 и добор 1", "discount"),
            ], required=True)
            lead = bool(getattr(b, "play_had_lead", False))
            if choice == "charge":
                yield from b.apply(h, [op("charge", 2 + int(lead)), op("momentum", 2)], None, {"card": card})
            else:
                yield from b.apply(h, [op("charge", 1 + int(lead)), op("discount", 2), op("draw", 1)],
                                   None, {"card": card})
        elif k == "gm_wind_charge_v":
            collided = False
            for foe in list(b.foes()):
                if foe.alive and not b.result and cheb(foe.cell, h.cell) <= 1:
                    start = foe.cell
                    yield from b.push(h, foe, 2, card=card,
                                      on_collide=[op("charge", 1), op("momentum", 1)])
                    if cheb(start, foe.cell) < 2:
                        collided = True
            if not collided and not b.result:
                yield from b.apply(h, [op("charge", 1)], None, {"card": card})
        elif k == "gm_brace":
            ds["brace_turn"] = b.turn
        elif k == "gm_iron_skin":
            ds["thorns_fracture"] = b.turn
        elif k == "gm_warmup":
            self.return_partner("gm_windup", "pair_warmup")
        elif k == "gm_windup":
            self.return_partner("gm_warmup", "pair_windup")
        elif k == "gm_shove":
            self.return_partner("gm_corner", "pair_shove")
        elif k == "gm_corner":
            if target is not None and getattr(target, "alive", False):
                relics = getattr(b, "run_relics", None)
                prev_active = getattr(relics, "active_card", None)
                if relics is not None:
                    relics.active_card = card
                try:
                    if b.met({"k": "wall"}, target):
                        yield from b.apply(h, [{"op": "stun", "n": 0}, {"op": "fracture", "n": 2}], target,
                                           {"card": card})
                    else:
                        yield from b.push(h, target, 2, card=card)
                finally:
                    if relics is not None:
                        relics.active_card = prev_active
            self.return_partner("gm_shove", "pair_corner")
        elif k in ("gm_breath", "gm_turn_shield"):
            self.flip_and_return(card)
        elif k == "gm_finisher":
            old_mom = ds.get("momentum", 0)
            spend = min(4, old_mom)
            if old_mom:
                ds["momentum"] = 0
                ds["mom_spent_turn"] = b.turn
            dmg = 4 + 2 * spend
            relics = getattr(b, "run_relics", None)
            prev_active = getattr(relics, "active_card", None)
            if relics is not None:
                relics.active_card = card
            try:
                yield from b.apply(h, [{"op": "damage", "n": dmg}], target, {"card": card})
                if target is not None and getattr(target, "alive", False) and not b.result:
                    yield from b.push(h, target, 1 + spend, card=card)
                    if spend >= 3 and target.alive:
                        target.ds["stun"] = True
                        b._icons(target)
            finally:
                if relics is not None:
                    relics.active_card = prev_active
        elif k == "gm_wall":
            if h.shield >= 10:
                h.shield -= 5
                relics = getattr(b, "run_relics", None)
                prev_active = getattr(relics, "active_card", None)
                if relics is not None:
                    relics.active_card = card
                try:
                    for foe in list(b.foes()):
                        if foe.alive and not b.result and cheb(foe.cell, h.cell) <= 1:
                            yield from b.push(h, foe, 2, card=card)
                finally:
                    if relics is not None:
                        relics.active_card = prev_active
        elif k == "gm_ruin":
            if target is not None and hasattr(target, "cell"):
                for foe in list(b.foes()):
                    if foe is not target and foe.alive and not b.result and cheb(foe.cell, target.cell) <= 1:
                        self.t.fracture(foe, 2)
        elif k == "gm_veil_step":
            if any(u.alive and cheb(u.cell, old) <= 1 for u in b.foes()):
                ds["silver"] = min(3, ds.get("silver", 0) + 1)
                b.say("Скользящий шаг · +1 Вуаль", (190, 225, 255))
                b._icons(h)
        elif k == "gm_duelist":
            if target is not None and getattr(target, "alive", False):
                relics = getattr(b, "run_relics", None)
                prev_active = getattr(relics, "active_card", None)
                if relics is not None:
                    relics.active_card = card
                try:
                    if b.met({"k": "duel"}):
                        yield from b.apply(h, [{"op": "damage", "n": 4}, {"op": "counter", "n": 1}],
                                           target, {"card": card})
                    else:
                        yield from b.push(h, target, 2, card=card)
                        b.draw(1)
                finally:
                    if relics is not None:
                        relics.active_card = prev_active
        elif k == "gm_silver_verdict":
            silver = getattr(b, "silver_before_play", 0)
            amount = (3 + 6 * silver + 1) // 2
            relics = getattr(b, "run_relics", None)
            prev_active = getattr(relics, "active_card", None)
            if relics is not None:
                relics.active_card = card
            try:
                if target is not None and hasattr(target, "cell") and amount > 0:
                    for foe in list(b.foes()):
                        if foe is not target and foe.alive and not b.result and cheb(foe.cell, target.cell) <= 1:
                            yield from b.apply(h, [{"op": "damage", "n": amount}], foe, {"card": card})
            finally:
                if relics is not None:
                    relics.active_card = prev_active
            if target is not None and not getattr(target, "alive", False) and not getattr(target, "obj", None):
                h.ds["silver"] = min(3, h.ds.get("silver", 0) + 1)
                b._icons(h)
        elif k == "gm_drill_4":
            choice = yield from choose("Гамбит капитана", [
                ("Потерять 2 HP и взять 2 карты", "cards"),
                ("Потерять 1 HP: 1 Заряд и добор 1", "charge"),
            ], required=True)
            if choice == "cards":
                yield from b.apply(h, [op("lose_hp", 2), op("draw", 2)], None, {"card": card})
            else:
                yield from b.apply(h, [op("lose_hp", 1), op("charge", 1), op("draw", 1)], None, {"card": card})
        elif k == "gm_drill_6":
            if any(f.alive and cheb(f.cell, h.cell) <= 1 for f in b.foes()):
                yield from b.apply(h, [op("charge", 1)], None, {"card": card})
            else:
                yield from b.apply(h, [op("block", 4)], None, {"card": card})
        elif k == "gm_drill_8":
            choice = yield from choose("Ряд копий", [
                ("8 защиты и Шипы 3", "wall"),
                ("4 защиты, 1 Заряд и добор 1", "march"),
            ], required=True)
            if choice == "wall":
                yield from b.apply(h, [op("block", 8), op("thorns", 3)], None, {"card": card})
            else:
                yield from b.apply(h, [op("block", 4), op("charge", 1), op("draw", 1)], None, {"card": card})
        elif k == "gm_drill_9":
            choice = yield from choose("Черепаха", [
                ("10 защиты и Оборона", "shell"),
                ("6 защиты, Шипы 3 и 1 Заряд", "spikes"),
            ], required=True)
            if choice == "shell":
                yield from b.apply(h, [op("block", 10), op("fort")], None, {"card": card})
            else:
                yield from b.apply(h, [op("block", 6), op("thorns", 3), op("charge", 1)], None, {"card": card})
        elif k == "gm_drill_11":
            if target is not None and getattr(target, "alive", False):
                bleed = min(3, target.ds.get("bleed", 0))
                if bleed:
                    target.ds["bleed"] -= bleed
                    b._icons(target)
                    yield from b.apply(h, [op("block", 2 * bleed), op("charge", 1)], None, {"card": card})
        elif k == "gm_drill_25":
            seen = set()
            for foe in list(b.foes()):
                if not foe.alive or b.result or foe in seen:
                    continue
                if cheb(foe.cell, old) <= 1 or cheb(foe.cell, h.cell) <= 1:
                    seen.add(foe)
                    yield from b.push(h, foe, 1, card=card)
                    if foe.alive and not b.result:
                        yield from b.apply(h, [op("fracture", 1)], foe, {"card": card})
        elif k == "gm_drill_26":
            bleed = ds.get("bleed", 0)
            if bleed:
                ds["bleed"] = 0
                b._icons(h)
                yield from b.apply(h, [op("heal", 2 * bleed), op("block", bleed)], None, {"card": card})
        elif k == "gm_drill_27":
            silver = ds.get("silver", 0)
            ds["silver"] = 0
            yield from b.apply(h, [op("block", 5 + 3 * silver), op("counter", 2 + silver)], None,
                               {"card": card})
        elif k == "gm_drill_28":
            if target is not None and getattr(target, "alive", False):
                bleed = min(3, target.ds.get("bleed", 0))
                if bleed:
                    target.ds["bleed"] -= bleed
                    target.ds["fracture"] = min(5, target.ds.get("fracture", 0) + bleed)
                    b._icons(target)
                    yield from b.apply(h, [op("charge", 1)], None, {"card": card})
        elif k == "gm_drill_fr_split":
            if target is not None and getattr(target, "alive", False):
                frac = min(2, target.ds.get("fracture", 0))
                if frac:
                    target.ds["fracture"] -= frac
                    target.ds["bleed"] += 2 * frac
                    b._icons(target)
        elif k == "gm_drill_acc_heavy_step":
            for foe in list(b.foes()):
                if foe.alive and not b.result and cheb(foe.cell, h.cell) <= 1:
                    yield from b.apply(h, [op("fracture", 1), op("weak", 1)], foe, {"card": card})
        elif k == "gm_drill_run":
            if cheb(old, h.cell) >= 3:
                yield from b.apply(h, [op("charge", 1), op("draw", 1)], None, {"card": card})
        elif k == "gm_drill_rally":
            n = len(self.banners)
            if n:
                yield from b.apply(h, [op("block", 3 * n), op("charge", n)], None, {"card": card})
        elif k == "gm_drill_trophy":
            if target is not None and getattr(target, "hp", 1) <= 0 and not getattr(target, "obj", None):
                yield from b.apply(h, [op("charge", 1), op("momentum", 2)], None, {"card": card})
            elif not b.result:
                b.draw(1)
        elif k == "gm_drill_frenzy":
            yield from b.apply(h, [op("lose_hp", 2), op("draw", 2)], None, {"card": card})
            if not b.result and h.alive and h.hp * 2 < h.max_hp:
                yield from b.apply(h, [op("charge", 1), op("strength", 1),
                                       {"op": "aoe_adjacent", "do": [op("bleed", 2)]}],
                                   None, {"card": card})
        elif k == "gm_drill_inertia":
            ops = [op("draw", 1), op("charge", 1)]
            if b.walked >= 1:
                ops += [op("charge", 1), op("momentum", 2)]
            yield from b.apply(h, ops, None, {"card": card})
        main = card.d["main"]
        if main.get("standard") and old != h.cell:
            for p in self.banners:
                if cheb(h.cell, p) <= 1:
                    self.rally(p)
        if main.get("revenge") and target in b.foes() and target.ds.get("bleed"):
            target.ds["bleed"] += 2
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
        if not b.result and main.get("seal_no_stop"):
            near = [u for u in b.foes() if u.alive and cheb(u.cell, h.cell) == 1]
            if near:
                yield from b.push(h, near[0], 1, card=card)
        if not b.result and card.d.get("type") == "attack" and self.posts and card.cid != "gm_power_charge":
            yield from self.feed_post(card)
        b._icons(h)
