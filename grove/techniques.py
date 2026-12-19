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
        self.serial = 0
        self.arrows = 0
        self.moon = 0
        self.kills = 0
        self.inspired = set()
        self.metal_play = None
        self.reset()

    def reset(self):
        self.inspired.clear()
        self.watch = self.decoy = None
        self.switches = 0
        self.ending = False
        self.track = self.hold = self.moved = False

    TYPES = {"attack": "Атака", "skill": "Способность", "power": "Сила"}

    def position(self, card):
        return self.rank + 1 if card.d["type"] == self.series_type and self.rank < 3 else 1

    def begin(self, card, ctx):
        ctx["inspired"] = card.uid in self.inspired
        self.inspired.discard(card.uid)
        if self.b.journey.hero == "merc":
            ctx["series_rank"] = self.rank = self.position(card)
            self.series_type = card.d["type"]
        else:
            ctx["previous_shot"] = self.last_shot
            ctx["moon_progress"] = [False]

    def active(self, cid):
        return any(c.cid == cid for c in self.b.powers)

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

    def finish_card(self, card, ctx):
        if "series_rank" in ctx:
            return
        if ctx["moon_progress"][0] and self.moon < 6:
            self.moon += 1
            if self.moon in (3, 6) and any(c.cid == "gh_moon" for c in self.b.run.deck):
                self.b.say(f"Лунный серп · Фаза {self.moon}", (255, 149, 149))
        main = card.d["main"]
        if self.active("gh_sentry") or self.active("gh_gunner"):
            gain = int(main.get("ranged", False)) + main.get("arrows", 0)
            if self.active("gh_sentry") and any(o["op"] in ("trap", "evasion") for o in main["do"]):
                gain += 1
            if self.active("gh_gunner") and ctx.get("ranged") and self.b._focus_before:
                gain += 2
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
        if self.arrows:
            target = self.sentry_target()
            if target:
                amount = 2 * self.arrows
                if self.active("gh_gunner"):
                    amount += b.hero.ds["hunt"]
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
        self.last_shot = target
        if not changed:
            return
        self.switches += 1
        if target.ds.get("bleed") and self.fire("gh_horn"):
            b.draw(1)
            b.hero.ds["evasion"] += 1
        if self.switches <= 2:
            if b.enemy_phase or self.ending:
                b.next_energy += 1
                b.next_draw += int(self.switches == 1)
            else:
                b.energy += 1
                if self.switches == 1:
                    b.draw(1)
            b.say("Смена цели · +1 энергия" + (" и карта" if self.switches == 1 else ""), (155, 242, 174))
        if self.fire("gh_pack"):
            b.hero.ds["focus"] = True
            self.recover("step")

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

    def before_turn(self):
        b = self.b
        if not self.moved and self.fire("gm_rampart"):
            b.hero.ds["fort"] = 1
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
        old, focused, speed, dest, marked, behind, spread, victims = state
        if behind and behind.alive:
            yield from b.strike(h, behind, 4, "shot")
        if victims:
            if focused and self.fire("gh_quiver"):
                self.recover("trap")
            if sum(u.hp + u.shield < hp for u, hp in victims) >= 2 and self.fire("gh_focus_ring"):
                h.ds["focus"] = True
        if cid == "gh_range_finder":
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
        elif cid == "gh_drive":
            other = self.nearest(target, b.foes())
            self.links = [target, other] if other else []
        if cid == "gh_set_shot" and marked and b.once(cid, 0):
            self.recover("aim")
        elif cid == "gh_big_scope":
            self.watch = target
        elif cid == "gh_track" and any(u.ds["mark"] for u in b.foes()):
            h.ds["hunt"] = min(5, h.ds["hunt"] + 1)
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
        hp, shield, bleed, mark = before
        if src is b.hero and tgt.team != src.team:
            if bleed and self.fire("gh_bloodmoon"):
                b.hero.ds["hunt"] = min(5, b.hero.ds["hunt"] + 1)
                if tgt.alive:
                    tgt.ds["mark"] += 3
                    b._icons(tgt)
            if mark and not tgt.alive:
                self.transfer(tgt, mark)
        if tgt is b.hero and kind == "melee" and shield > tgt.shield and src.alive and src.team != tgt.team:
            if self.fire("gm_anvil", once=False):
                self.fracture(src)
            if hp == tgt.hp and self.fire("gm_counter_stance"):
                yield from b.push(tgt, src, 1)

    def transfer(self, dead, mark):
        foes = self.b.foes()
        if foes and self.fire("gh_alpha"):
            prey = min(foes, key=lambda u: cheb(dead.cell, u.cell))
            prey.ds["mark"] += mark
            self.b._icons(prey)
            self.recover("chase")

    def collision(self, u, bonus):
        if bonus:
            self.broken_on_impact.add(u)
        if bonus and self.fire("gm_hammerfall"):
            self.recover("charge")
        if self.fire("gm_fault"):
            for other in self.b.foes():
                if cheb(other.cell, u.cell) == 1:
                    self.b.hurt(other, 4, self.b.hero, "spell")

    def place(self, cell, op):
        b = self.b
        self.traps.pop(cell, None)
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
            if self.fire("gh_tripwire", once=False):
                u.ds["mark"] += 2
            if self.fire("gh_cover"):
                b.gain_shield(h, 4)
            if kind == "spikes":
                damage = b.traps.pop(cell)
                b.hurt(u, damage, h, "trap")
                u.ds["bleed"] += 2
                b.queue.append(("trap", u))
                yield from b.board_relics.trap_trigger(u, cell, damage)
            else:
                stop = yield from normal(u, cell)
            b._icons(u)
            if u.alive and self.visible(cell) and self.fire("gh_master_trap"):
                yield from b.strike(h, u, 5, "shot")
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
