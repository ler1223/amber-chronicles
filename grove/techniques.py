"""Реакции карт Наёмника и Охотницы в Роще."""
from deck.battle import HAND_MAX, IMPACT
from sim.combat import ENEMY
from sim.grid import cheb
from sim.unit import Unit
from .expansion import cell_name, choose


class Techniques:
    def __init__(self, battle):
        self.b = battle
        self.traps = {}
        self.broken_on_impact = set()
        self.series_type = self.last_shot = None
        self.rank = 0
        self.dummies = []
        self.links = []
        self.order = self.snared = None
        self.serial = 0
        self.arrows = 0
        self.moon = 0
        self.moon_returns = set()
        self.kills = 0
        self.inspired = set()
        self.metal_play = None
        self.reset()

    def reset(self):
        self.inspired.clear()
        self.blood_trails = set()
        self.crimson_targets = set()
        self.watch = self.decoy = None
        self.switches = 0
        self.ending = False
        self.track = self.hold = self.moved = False

    TYPES = {"attack": "Атака", "skill": "Способность", "power": "Сила"}

    def position(self, card):
        company = getattr(self.b, "company", None)
        if company:
            if company.next_rank:
                return company.next_rank
            if company.bridge and self.rank < 3:
                return self.rank + 1
        return self.rank + 1 if card.d["type"] == self.series_type and self.rank < 3 else 1

    def begin(self, card, ctx):
        ctx["inspired"] = card.uid in self.inspired
        self.inspired.discard(card.uid)
        if self.b.journey.hero == "merc":
            ctx["series_rank"] = self.rank = self.position(card)
            self.b.company.bridge = False
            self.b.company.next_rank = 0
            self.b.company.third |= self.rank == 3
            self.series_type = card.d["type"]
        else:
            ctx["previous_shot"] = self.last_shot
            ctx["moon_progress"] = [False]

    def active(self, cid):
        return any(c.cid == cid for c in self.b.powers)

    @staticmethod
    def _order_spec(order):
        if isinstance(order, dict):
            return order
        if isinstance(order, (tuple, list)) and len(order) >= 2:
            kind, text = order[0], order[1]
            k = str(kind).casefold()
            if k == "атака":
                post = [{"op": "momentum", "n": 2}, {"op": "draw", "n": 1}]
            elif k == "способность":
                post = [{"op": "block", "n": 6}, {"op": "counter", "n": 1}]
            else:
                post = [{"op": "energy", "n": 1}, {"op": "draw", "n": 2}]
            return {"kind": kind, "text": text, "pre": {}, "post": post}
        return {"kind": "любая", "text": "", "pre": {}, "post": []}

    def order_matches(self, card, order, forced=False):
        if not order:
            return False
        if forced:
            return True
        spec = self._order_spec(order)
        kind = str(spec.get("kind", "")).casefold()
        if kind in ("любая", "any"):
            return True
        for key, label in self.TYPES.items():
            if label.casefold() == kind:
                return card.d["type"] == key
        if kind == "перемещение":
            return card.d["main"].get("target") in ("cell_step", "cell_dash")
        return False

    def move_order_bonus(self, card):
        order = self.order
        if not order or card is None:
            return 0
        if card.d["main"].get("target") not in ("cell_step", "cell_dash"):
            return 0
        spec = self._order_spec(order)
        bonus = int((spec.get("pre") or {}).get("move", 0))
        if not bonus:
            return 0
        company = getattr(self.b, "company", None)
        forced = bool(company and company.free_order)
        return bonus if (forced or self.order_matches(card, spec)) else 0

    def order_prepare(self, card, tgt, ctx):
        if "series_rank" not in ctx:
            return
        ctx["order_checked"] = True
        order = self.order
        if not order:
            return
        company = self.b.company
        forced = bool(company.free_order)
        spec = self._order_spec(order)
        if not (forced or self.order_matches(card, spec)):
            return
        if forced:
            company.free_order = False
        ctx["order_hit"] = spec
        pre = spec.get("pre") or {}
        if pre.get("damage"):
            ctx["order_damage"] = ctx.get("order_damage", 0) + int(pre["damage"])
        if pre.get("hits"):
            ctx["order_extra_hit"] = ctx.get("order_extra_hit", 0) + int(pre["hits"])
        if pre.get("repeat"):
            ctx.setdefault("conds", []).append({"when": {"k": "always"},
                                                "repeat": int(pre["repeat"])})

    def apply_order_reward(self, order):
        b, h = self.b, self.b.hero
        spec = self._order_spec(order)
        for op in spec.get("post") or ():
            k = op.get("op")
            n = int(op.get("n", 1))
            if k == "momentum":
                h.ds["momentum"] = min(5, h.ds["momentum"] + n)
            elif k == "block":
                b.gain_shield(h, n)
            elif k == "counter":
                h.ds["counter"] += n
                b.fx("status", unit=h, el="counter")
            elif k == "energy":
                b.energy += n
            elif k == "draw":
                b.draw(n)
            elif k == "charge":
                h.ds["charge"] = min(3, h.ds.get("charge", 0) + n)
                b._icons(h)
            elif k == "silver":
                h.ds["silver"] = min(3, h.ds.get("silver", 0) + n)
                b._icons(h)
            elif k == "strength":
                h.ds["strength"] += n
                b.fx("status", unit=h, el="rally")
            elif k == "heal":
                b.heal_hero(n)
            elif k == "fort":
                h.ds["fort"] = 1
        b.say("Приказ · " + spec.get("text", ""))
        b.company.order()

    def recall(self):
        b = self.b
        for pile in (b.used, b.discard):
            for c in list(pile):
                if len(b.hand) >= HAND_MAX:
                    return
                if "kill_return" in c.tag_ids:
                    pile.remove(c)
                    b.receive_card(c)
                    if hasattr(self, "preview_returns") and c in b.hand:
                        self.preview_returns.append(c.name)
                    b.say(f"Возврат за убийство · {c.name}")

    def moon_form(self, card):
        """Меняем только боевое представление. Печати и источник карты остаются прежними."""
        card._d = None
        if self.moon < 3:
            return
        d = card.d
        main = dict(d["main"])
        if self.moon < 6:
            main.update(line=True, pierce=True)
        else:
            main.update(target="self", los=False)
            main.pop("range", None)
            main["do"] = [dict(op="note", wound="moon",
                               text="Активируй кровотечение всех врагов без расхода. При убийстве верни Серп в руку."),
                          *[o for o in main["do"] if not o.get("new_moon")]]
            full = next(c for c in main["if"] if c["when"] == {"k": "moon_phase", "n": 6})
            main["if"] = [c for c in main["if"] if c["when"]["k"] != "moon_phase"]
            d = dict(d, ill=full["ill"])
        card._d = dict(d, main=main)

    def bleed_hit(self, u, *, moving=False, spend=False):
        n = u.ds.get("bleed", 0)
        if not n or not u.alive:
            return
        damage = (n + 1) // 2 if moving else n
        if spend:
            u.ds["bleed"] //= 2
        self.b.fx("dot", unit=u, el="bleed", n=damage)
        self.b.hurt(u, damage, self.b.hero, "bleed")
        self.b._icons(u)

    def wound_effect(self, action, target, ctx):
        b = self.b
        if action == "moon":
            for foe in list(b.foes()):
                self.bleed_hit(foe)
                if not foe.alive:
                    self.moon_returns.add(ctx["card"].uid)
        elif action == "harvest":
            for foe in sorted(b.foes(), key=lambda u: cheb(u.cell, b.hero.cell)):
                if foe.alive and foe.ds["bleed"] and not b.result:
                    yield from b.push(b.hero, foe, 2, toward=True, card=ctx["card"])
        elif target and target.alive:
            if action == "pulse":
                self.bleed_hit(target, spend=True)
            elif action == "convert":
                amount = target.ds["poison"] // 2
                target.ds["poison"] -= amount
                if ctx["card"].d["main"].get("preserve"):
                    target.ds["poison"] += amount // 4
                if amount:
                    yield from b.apply(b.hero, [dict(op="bleed", n=2*amount)], target, ctx)
                    b._icons(target)
            elif action == "pack":
                other = self.nearest(target, b.foes())
                if other and target.ds["bleed"]:
                    yield from b.apply(b.hero, [dict(op="bleed", n=target.ds["bleed"])], other, ctx)

    def finish_card(self, card, ctx):
        if "series_rank" in ctx:
            prev = self.order
            self.order = card.d["main"].get("order")
            b = self.b
            if ctx.get("order_checked"):
                if ctx.get("order_hit"):
                    self.apply_order_reward(ctx["order_hit"])
            else:
                forced = bool(prev and b.company.free_order)
                if forced:
                    b.company.free_order = False
                if prev and (forced or self.order_matches(card, prev)):
                    self.apply_order_reward(prev)
            return
        if ctx["moon_progress"][0] and self.moon < 6:
            self.moon += 1
            if self.moon in (3, 6):
                for held in self.b.hand:
                    if held.cid == "gh_moon":
                        self.moon_form(held)
                if any(c.cid == "gh_moon" for c in self.b.run.deck):
                    self.b.say(f"Лунный серп · Фаза {self.moon}", (255, 149, 149))
        main = card.d["main"]
        if self.active("gh_sentry"):
            gain = main.get("arrows", 0)
            if main.get("ranged") or any(o["op"] in ("trap", "evasion") for o in main["do"]):
                gain += 1
            self.arrows = min(8, self.arrows + gain)

    def metal(self, gained):
        b = self.b
        card = getattr(getattr(b, "run_relics", None), "active_card", None)
        if not card or not self.active("gm_metal") or not b.met({"k": "surrounded"}):
            return
        stamp = card.uid, card.uses
        if self.metal_play == stamp:
            return
        self.metal_play = stamp
        amount = min(6, (gained + 1)//2)
        b.say(f"Металлизация · {amount} урона соседям")
        for u in b.foes():
            if cheb(u.cell, b.hero.cell) == 1:
                b.hurt(u, amount, b.hero, "spell")

    def sentry_target(self):
        return max((u for u in self.b.foes() if self.b.los(self.b.hero.cell, u.cell)
                    and not u.ds.get("veil")), key=lambda u: u.hp, default=None)

    def end_phase(self):
        b = self.b
        self.ending = True
        if self.fire("gm_crystal"):
            b.gain_shield(b.hero, 4)
        if self.active("gh_sentry") and self.arrows:
            target = self.sentry_target()
            if target:
                amount = 2 * self.arrows
                self.arrows = 0
                b.say(f"Пристрелка · {target.name} · {amount}")
                b.vfx(b.hero, "aimed_shot", "Пристрелка", target=target)
                yield IMPACT
                yield from b.strike(b.hero, target, amount, "shot", anim=False)

    def dummy(self, cell):
        # Мишень доступна для прицеливания, но не участвует в ИИ и проверке победы.
        b = self.b
        self.clear_dummy(cell)
        self.serial += 1
        u = Unit(-10000-self.serial, ENEMY, "gh_dummy", b.hero.proto, cell)
        b._setup(u, {"name": "Мишень", "hp": 1}, "gh_dummy")
        u.obj = {"art": "target"}
        self.dummies.append(u)
        if len(self.dummies) > 2:
            self.dummies.pop(0).alive = False

    def clear_dummy(self, cell):
        for dummy in self.dummies:
            if dummy.cell == cell:
                dummy.alive = False
                self.dummies.remove(dummy)
                break

    def switching(self, target, ctx):
        previous = (ctx or {}).get("previous_shot", self.last_shot)
        return previous is not None and target is not None and previous is not target

    def register_hit(self, target):
        b = self.b
        if hasattr(self, "preview_hits"):
            self.preview_hits.append(target)
        changed = self.switching(target, None)
        previous = self.last_shot
        self.last_shot = target
        if (changed and previous.alive and previous.ds.get("bleed")
                and previous not in self.crimson_targets and self.fire("gh_field_25", once=False)):
            self.crimson_targets.add(previous)
            self.bleed_hit(previous)
        if not changed:
            return
        self.switches += 1
        if self.switches <= 2:
            if b.enemy_phase or self.ending:
                b.next_energy += 1
                b.next_draw += int(self.switches == 1)
            else:
                b.energy += 1
                if self.switches == 1:
                    b.draw(1)
            b.say("Смена цели · +1 энергия" + (" и карта" if self.switches == 1 else ""), (155, 242, 174))

    def nearest(self, origin, candidates):
        b = self.b
        return min((u for u in candidates if u is not origin and u.alive
                    and cheb(origin.cell, u.cell) <= 6 and b.los(origin.cell, u.cell)),
                   key=lambda u: cheb(origin.cell, u.cell), default=None)

    def ricochet(self, origin):
        b = self.b
        self.register_hit(origin)
        if origin in self.dummies:
            self.dummies.remove(origin)
            if self.decoy == origin.cell:
                self.decoy = None
            origin.alive = False
            target = self.nearest(origin, b.foes())
            if not target:
                return
            if getattr(origin, "infected", False):
                b.hunter_kit.add(target, 6)
            yield from self.bounce(origin, target)
            origin = target
        if origin in self.links:
            pending, self.links = self.links, []
            while not b.result:
                pending.remove(origin)
                target = self.nearest(origin, pending)
                if not target:
                    break
                yield from self.bounce(origin, target)
                origin = target

    def bounce(self, origin, target):
        b = self.b
        b.vfx(origin, "aimed_shot", "Рикошет", target=target)
        yield IMPACT
        if target.alive:
            yield from b.strike(b.hero, target, 4, "shot", anim=False, tag="Рикошет")

    def fire(self, cid, *, once=True):
        b = self.b
        card = next((c for c in b.powers if c.cid == cid), None)
        if not card or (once and not b.once(cid, 0)):
            return False
        b.fx("power", unit=b.hero, uid=card.uid, name=card.name)
        return True

    def recover(self, tag):
        b = self.b
        card = next((c for c in reversed(b.discard) if tag in c.tag_ids), None)
        if card and len(b.hand) < HAND_MAX:
            b.discard.remove(card)
            b.receive_card(card)
            b.say(f"Из сброса в руку · {card.name}", (215, 241, 161))
            return card
        return None

    def before_turn(self):
        b = self.b
        if not self.moved and self.fire("gm_rampart"):
            b.hero.ds["fort"] = 1
            b.hero.ds["counter"] += 1
        focus = not b.walked and self.fire("gh_watch")
        self.reset()
        return focus

    def snapshot(self, card, target):
        b = self.b
        h = b.hero
        foes = b.foes()
        behind = spread = None
        if card.cid == "gh_shot_aim" and h.ds["focus"] and target in foes:
            line = b.line_enemies(target, 6)
            if target in line:
                behind = next(iter(line[line.index(target)+1:]), None)
        if card.cid == "gm_shatter" and isinstance(target, tuple):
            origins = [u for u in foes if u.ds["fracture"] and cheb(u.cell, target) <= 1]
            spread = [v for v in foes if any(cheb(v.cell, u.cell) == 1 for u in origins)]
        return (h.cell, h.ds["focus"], h.ds["momentum"], getattr(target, "cell", None),
                target in foes and target.ds["mark"], behind, spread,
                [(u, u.hp + u.shield) for u in foes] if card.d["main"].get("ranged") else [])

    def played(self, card, target, state):
        b = self.b
        h = b.hero
        cid = card.cid
        old, _focused, speed, dest, marked, behind, spread, _victims = state
        if behind and behind.alive:
            yield from b.strike(h, behind, 4, "shot")
        if cid == "gh_quiver":
            self.recover("trap")
        elif cid in ("gh_pack", "gh_escape"):
            self.recover("step")
        main = card.d["main"]
        if main.get("trail_prey") and target in b.foes():
            self.blood_trails.add(target)
        if cid == "gh_range_finder" or main.get("dummy"):
            self.dummy(target)
        elif cid == "gh_hunt_call" and len(b.foes()) == 1:
            foe = b.foes()[0]
            cells = [p for p in b.c.grid.cells if cheb(h.cell, p) == 1 and b.free(p)
                     and all(d.cell != p for d in self.dummies) and b.los(h.cell, p)]
            if cells:
                self.dummy(min(cells, key=lambda p: (not b.los(p, foe.cell), cheb(p, foe.cell), p)))
                b.draw(1)
        elif cid in ("gh_cover_shot", "gh_shadow_step") and h.cell != old:
            self.dummy(old)
        elif cid == "gh_mark_web":
            group = [u for u in b.foes() if cheb(u.cell, target) <= 1]
            self.links = group if len(group) > 1 else []
        elif cid == "gh_drive" or main.get("link_pair"):
            other = self.nearest(target, b.foes())
            self.links = [target, other] if other else []
        if cid == "gh_set_shot" and marked and b.once(cid, 0):
            self.recover("aim")
        elif cid == "gh_big_scope":
            self.watch = target
        elif cid == "gh_track" and any(u.ds["mark"] for u in b.foes()):
            b.hunter_kit.make("arrow_signal", card)
            self.track = True
        elif cid == "gh_shadow_step" and h.cell != old:
            self.decoy = old
        elif cid == "gm_hold_line":
            self.hold = True
        elif cid == "gm_unstoppable":
            h.ds["keep_mom"] = True
        elif cid == "gm_rampart":
            self.moved = False
        elif cid == "gm_backhand" and target.alive:
            p = (2*h.cell[0]-dest[0], 2*h.cell[1]-dest[1])
            if b.free(p):
                b.c._place(target, p, .16)
                yield ("move", 0., target)
                b._enter(target, p)
                yield from b.trigger_trap(target, p, forced=True)
            else:
                self.fracture(target, 2)
        for u in spread or ():
            if u.alive:
                self.fracture(u)
        if not h.ds["root"] and not b.result:
            cells = []
            if cid == "gh_chase_shot" and marked:
                cells = [p for p in b.c.grid.cells if cheb(h.cell, p) == 1 and b.free(p)]
            elif cid == "gm_inertia" and speed >= 3 and b.free(dest):
                cells = [dest]
            if cells:
                p = yield from choose("Дополнительный шаг", [("Остаться", None)] +
                                      [(cell_name(p), p) for p in cells])
                if p:
                    saved = h.ds["momentum"]
                    yield from b.walk(h, [p])
                    if cid == "gm_inertia":
                        h.ds["momentum"] = saved

    def fracture(self, u, n=1):
        u.ds["fracture"] = min(5, u.ds["fracture"] + n)
        self.b.fx("status", unit=u, el="fracture")
        self.b._icons(u)

    def struck(self, src, tgt, kind, before):
        b = self.b
        hp, shield, _bleed, mark = before
        if src is b.hero and tgt.team != src.team and mark and not tgt.alive:
            self.transfer(tgt, mark)
        if tgt is b.hero and kind == "melee" and shield > tgt.shield and src.alive and src.team != tgt.team:
            if self.fire("gm_anvil"):
                self.fracture(src, 2)
                b.hurt(src, 3, b.hero, "spell")
            if hp == tgt.hp and self.fire("gm_counter_stance"):
                b.hero.ds["counter"] += 1
                yield from b.push(tgt, src, 2)

    def transfer(self, dead, mark):
        foes = self.b.foes()
        if foes and self.fire("gh_alpha"):
            prey = min(foes, key=lambda u: cheb(dead.cell, u.cell))
            prey.ds["mark"] += mark
            self.b._icons(prey)
            self.recover("mark")

    def collision(self, u, bonus):
        if bonus:
            self.broken_on_impact.add(u)
        if bonus and self.fire("gm_hammerfall"):
            self.recover("charge")
            self.b.energy += 1
        if self.fire("gm_fault"):
            for other in self.b.foes():
                if cheb(other.cell, u.cell) == 1:
                    self.b.hurt(other, 4, self.b.hero, "spell")

    def place(self, cell, op):
        b = self.b
        self.traps.pop(cell, None)
        if op.get("spores"):
            self.traps[cell] = "spores"
        if op.get("pit"):
            self.traps[cell] = "pit"
        if op.get("spikes"):
            dx, dy = yield from choose("Линия шипов", [("По горизонтали", (1, 0)),
                                                        ("По вертикали", (0, 1))], required=True)
            for i in (-1, 0, 1):
                p = cell[0]+i*dx, cell[1]+i*dy
                if not i or (b.free(p) and p not in b.traps):
                    self.traps[p] = "spikes"
                    b.traps[p] = b.traps[cell]

    def visible(self, cell):
        h = self.b.hero
        return h.alive and cheb(h.cell, cell) <= 6 and self.b.los(h.cell, cell)

    def entered(self, u, cell, forced, normal):
        b = self.b
        h = b.hero
        stop = False
        if not forced and self.watch is u:
            self.watch = None
            if self.visible(cell):
                yield from b.strike(h, u, 5, "shot")
        if not forced and self.hold and cheb(h.cell, cell) == 1 and u.alive:
            self.hold = False
            yield from b.strike(h, u, 3 + h.shield//2)
            stop = True
        if cell in b.traps and u.alive:
            kind = self.traps.pop(cell, None)
            if self.fire("gh_cover"):
                b.gain_shield(h, 4)
            if b.hunter_kit and cell in b.hunter_kit.soil:
                b.hunter_kit.soil.discard(cell)
                b.hunter_kit.trail.add(cell)
            if kind == "spores":
                damage = b.traps.pop(cell)
                if damage:
                    b.hurt(u, damage, h, "trap")
                for other in b.foes():
                    if cheb(other.cell, cell) <= 1:
                        b.hunter_kit.add(other, 6)
                b.queue.append(("trap", u))
                yield from b.board_relics.trap_trigger(u, cell, damage)
            elif kind == "spikes":
                damage = b.traps.pop(cell)
                b.hurt(u, damage, h, "trap")
                u.ds["bleed"] += 2
                b.queue.append(("trap", u))
                yield from b.board_relics.trap_trigger(u, cell, damage)
            else:
                stop = yield from normal(u, cell)
            b._icons(u)
            if kind == "pit":
                for other in b.foes():
                    if cheb(other.cell, cell) == 2:
                        yield from b.push(u, other, 1, toward=True)
        return stop or not u.alive

    def path(self, u, goal):
        if (u.intent or {}).get("kind") != "melee" or u.edef.get("keep_range"):
            return []
        return self.b.enemy_move_to(u, lambda p: cheb(p, goal) <= 1, lambda p: cheb(p, goal))

    def bait(self):
        if self.decoy is None:
            return None
        eligible = [u for u in self.b.foes() if not u.edef.get("elite") and not u.edef.get("boss")
                    and ((u.intent or {}).get("kind") == "melee" or
                         ((u.intent or {}).get("kind") == "shot" and self.b.in_fire_zone(u, cell=self.decoy)))]
        return min(eligible, key=lambda u: cheb(u.cell, self.decoy), default=None)

    def distract(self, u):
        b = self.b
        cell, self.decoy = self.decoy, None
        yield from b.walk(u, self.path(u, cell))
        if u.alive:
            b.say(f"{u.name} отвлечён приманкой", (236, 208, 122))
            b.vfx(u, "vanish", "Тень", center=cell, effect_only=True)
            yield ("wait", .2)
