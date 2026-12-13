"""Боевые действия новых карт и свойства собранного оружия."""
from itertools import combinations

from deck import model as M
from deck.battle import HAND_MAX
from deck.fae import BLUEPRINTS, PLANTS
from deck.relic_choice import RelicChoice
from sim.grid import cheb

from . import content as C


RECIPES = dict(BLUEPRINTS, g_hook=(C.HOOK_WEAPON, C.HOOK_PARTS))


def is_part(card):
    return card.cid.startswith("e_part_")


def choose(prompt, options, *, required=False):
    if not options:
        return None
    if len(options) == 1:
        return options[0][1]
    answer = yield RelicChoice(prompt, options, allow_skip=not required)
    if answer is None and required:  # Прямые прогоны без интерфейса предъявляют только первый вариант.
        return options[0][1]
    return answer


def cell_name(cell):
    return f"{cell[0]+1}, {cell[1]+1}"


class ExpansionGarden:
    def growing(self):
        return [p for p in self.plants if p.alive and p.growth < PLANTS[p.plant_id]["grow"]]

    def transplant_cells(self, plant):
        reach = 5 if self.fae() >= 6 else 3
        return reach, [p for p in self.b.c.grid.cells if cheb(p, plant.cell) <= reach and self.b.free(p)]

    def select_plant(self, plants=None):
        plants = self.growing() if plants is None else plants
        return (yield from choose("Выбери растущее растение", [(f"{p.name} · {cell_name(p.cell)}", p) for p in plants],
                                  required=True))

    def plant_seed(self, card, cell, *, copy=False):
        species, name = C.SEED_TYPES[card.cid]
        growth = int(not copy and card.cid == "g_windseed" and self.fae() >= 6)
        plant = self.spawn_plant(species, cell, growth, inherit=not copy)
        plant.name = name
        plant.grove_seed = card.cid
        if copy:
            self.b.fx("grove_spell", spell=card.cid, cell=cell)
        return plant

    def mature_seed(self, plant):
        b = self.b
        self.plants.remove(plant)
        plant.alive = False
        b.fx("plant_mature", unit=plant)
        b.say(f"{plant.name} созревает", (190, 245, 170))
        if plant.grove_seed == "g_burdock":
            b.fx("grove_spell", spell="burdock_mature", cell=plant.cell)
            for foe in b.foes():
                if cheb(plant.cell, foe.cell) == 1:
                    yield from b.apply(b.hero, [dict(C.damage(6), visual=("burdock", plant)),
                                                 {"op": "mark", "n": 2}], foe)
        elif plant.grove_seed == "g_windseed":
            b.fx("grove_spell", spell="windseed_mature", cell=plant.cell)
            b.gain_fae(3)
            b.draw(1)
        else:
            b.fx("grove_spell", spell="vineforge_mature", cell=plant.cell)
            yield from self.choose_part()
            if self.fae() >= 6:
                b.energy += 1

    def plant_seals(self, plant, origin):
        b = self.b
        if b.has(origin, "double_root"):
            cells = [p for p in b.c.grid.cells if cheb(p, plant.cell) == 1 and b.free(p)]
            cell = yield from choose("Куда посадить копию?", [(cell_name(p), p) for p in cells])
            if cell is not None:
                if getattr(plant, "grove_seed", None):
                    self.plant_seed(origin, cell, copy=True)
                else:
                    self.spawn_plant(plant.plant_id, cell, inherit=False)
                b.notice("double_root")
        if b.has(origin, "far_sow"):
            foe = self.nearest_foe(b.hero.cell)
            if foe and cheb(b.hero.cell, foe.cell) > 5:
                ops = [{"op": "mark", "n": 3}, {"op": "vulnerable", "n": 1}]
                if self.fae() >= 6:
                    ops.append({"op": "root", "n": 1})
                b.notice("far_sow")
                yield from b.apply(b.hero, ops, foe)

    def choose_part(self, from_draw=False):
        b = self.b
        if len(b.hand) >= HAND_MAX:
            return
        piles = (("сброс", b.discard), ("добор", b.draw_pile)) if from_draw else (("сброс", b.discard),)
        options = [(f"{c.name} · {label}", (pile, c)) for label, pile in piles for c in pile if is_part(c)]
        selected = yield from choose("Какую деталь взять?", options)
        if selected:
            pile, card = selected
            pile.remove(card)
            b.receive_card(card)
            if pile is b.discard and hasattr(b,'back_in_hand'): b.back_in_hand(card)

    def make_parts(self, blueprint):
        b = self.b
        cid = blueprint.cid if isinstance(blueprint, M.Card) else blueprint
        if cid not in RECIPES:
            return
        main = blueprint.d["main"] if isinstance(blueprint, M.Card) else {}
        _, default_parts = RECIPES[cid]
        parts = tuple(main.get("parts") or default_parts)
        self.blueprint_recipes[cid] = dict(parts=parts, assemble_min=main.get("assemble_min", len(parts)),
                                           weapon_mods=main.get("weapon_mods") or {})
        tokens = [b.run.attach_card(M.Card(part, b.run.defs)) for part in parts]
        for token in tokens:
            token.grove_blueprint = blueprint
        placed = b.scatter_parts(tokens)
        if placed:
            b.fx("parts_fly", unit=b.hero, parts=[c for c, _ in placed], dests=[dest for _, dest in placed])
            if cid == "g_hook":
                b.fx("grove_spell", spell=cid, unit=b.hero)
        if b.has(blueprint, "magnet") and self.retrieve((b.discard, b.draw_pile), lambda c: c in tokens):
            b.notice("magnet")

    def check_assembly(self):
        b = self.b
        self.pending_assemblies = []
        wildcard = next((c for c in b.hand if c.cid == C.UNIVERSAL), None)
        origins = list(dict.fromkeys(getattr(c, "grove_blueprint", None) for c in b.hand if is_part(c)))
        for blueprint, (weapon, defaults) in RECIPES.items():
            recipe = self.blueprint_recipes.get(blueprint, {})
            parts = recipe.get("parts", defaults)
            need = max(1, min(len(parts), recipe.get("assemble_min", len(parts))))
            sources = [owner for owner in origins if getattr(owner, "cid", owner) == blueprint] or [None]
            for source in sources:
                options = []
                for names in combinations(parts, need):
                    chosen = [next((c for c in b.hand if c.cid == name and
                                    getattr(c, "grove_blueprint", None) == source), None) for name in names]
                    missing = chosen.count(None)
                    if missing == 0:
                        options.insert(0, (source, chosen, weapon, blueprint, names))
                    elif missing == 1 and need > 1 and wildcard:
                        options.append((source, [c or wildcard for c in chosen], weapon, blueprint, names))
                if options:
                    self.pending_assemblies.append(options[0])

    def flush_assemblies(self):
        b = self.b
        self.check_assembly()
        while self.pending_assemblies and not b.result:
            exact = next((item for item in self.pending_assemblies if all(c.cid != C.UNIVERSAL for c in item[1])), None)
            selected = exact
            if selected is None:
                options = [(b.run.defs[item[2]]["name"], item) for item in self.pending_assemblies]
                selected = yield from choose("Для какого оружия использовать универсальную деталь?", options,
                                             required=True)
            source, parts, weapon_id, blueprint, names = selected
            for part in parts:
                b.hand.remove(part)
            mods = dict(self.blueprint_recipes.get(blueprint, {}).get("weapon_mods", {}))
            if b.has(source, "quench"):
                mods.update(block=mods.get("block", 0)+4, draw=mods.get("draw", 0)+1)
            weapon = self.make_weapon(weapon_id, mods)
            weapon.grove_blueprint = source
            weapon.grove_parts = names
            b.hand.append(weapon)
            if hasattr(b,"assembly"): b.assembly(parts, weapon)
            b.queue_card_event("entered_hand", weapon)
            b.say(f"Собрано оружие: {weapon.name}", (220, 240, 180))
            b.fx("merge_weapon", unit=b.hero, parts=parts, weapon=weapon, dur=.75)
            yield ("wait", .75)
            if b.has(source, "rivet"):
                foe = self.nearest_foe(b.hero.cell)
                if foe and cheb(foe.cell, b.hero.cell) <= 3:
                    b.notice("rivet", card=weapon)
                    yield from b.apply(b.hero, [dict(C.damage(6), visual=("rivet", b.hero)),
                                                 {"op": "mark", "n": 2}], foe)
            self.check_assembly()

    def weapon_used(self, weapon):
        b = self.b
        source = getattr(weapon, "grove_blueprint", None)
        if not source or not hasattr(weapon, "grove_parts"):
            return
        if b.has(source, "mold") and b.once("mold", source.uid, per_battle=True):
            cards = [b.run.attach_card(M.Card(cid, b.run.defs)) for cid in weapon.grove_parts]
            for card in cards:
                card.grove_blueprint = source
            if len(b.hand) < HAND_MAX:
                b.receive_card(cards.pop(0))
            b.discard.extend(cards)
            b.notice("mold")
        if b.has(source, "living_guard") and b.once("living_guard", source.uid, per_battle=True):
            plants = self.growing()
            if plants:
                b.notice("living_guard")
                yield from self.grow_plant(min(plants, key=lambda p: cheb(p.cell, b.hero.cell)), 2)
                if self.fae() >= 6:
                    b.draw(1)
        if b.has(source, "slip_grip"):
            paths = b.paths(b.hero, 2)
            options = [(f"Шаг · {cell_name(p)}", p) for p in paths if p != b.hero.cell]
            if options:
                cell = yield from choose("Скользящий хват", [("Остаться", None), *options])
                if cell is not None:
                    yield from b.walk(b.hero, paths[cell])
                    foe = self.nearest_foe(b.hero.cell)
                    if foe and cheb(foe.cell, b.hero.cell) == 2:
                        b.gain_shield(b.hero, 5 + self.fae()//2)


class ExpansionBattle:
    def once(self, key, uid, *, per_battle=False):
        stamp = 0 if per_battle else self.turn
        identity = key, uid
        if self.expansion_triggers.get(identity) == stamp:
            return False
        self.expansion_triggers[identity] = stamp
        return True

    def quietus(self, card):
        return "quietus" in M.card_rules(card.d) or self.has(card, "sewn_silence")

    def protect_from_link(self, card):
        return self.link_knots.get(card.uid, 0) >= self.turn

    def expanded_effect(self, key, target, ctx):
        garden = self.garden
        fae = garden.fae()
        card = ctx["card"]
        if key == "seed":
            self.fx("grove_spell", spell=card.cid, cell=ctx["center"])
            yield ("wait", C.SEED_LANDING[card.cid])
            garden.plant_seed(card, ctx["center"])
        elif key in ("transplant", "harvest", "path"):
            plan = self.garden_plan if self.garden_plan and self.garden_plan[0] is card else None
            plants = garden.growing()
            if key == "path":
                plants = [p for p in plants if cheb(p.cell, self.hero.cell) == 2]
            plant = plan[1] if plan else (yield from garden.select_plant(plants))
            if not plant:
                return
            if key == "transplant":
                reach, cells = garden.transplant_cells(plant)
                cell = plan[2] if plan else (yield from choose(f"Пересадка · выбери клетку в пределах {reach}",
                                                               [(cell_name(p), p) for p in cells], required=True))
                if cell is not None:
                    self.fx("grove_spell", spell=card.cid, cell=plant.cell, dest=cell, unit=plant)
                    yield ("wait", .24)
                    self.c._place(plant, cell, 0)
                    yield from garden.grow_plant(plant)
            elif key == "path":
                self.fx("grove_spell", spell=card.cid, cell=self.hero.cell, dest=plant.cell)
                yield from garden.grow_plant(plant, 2)
            else:
                self.fx("grove_spell", spell=card.cid, cell=plant.cell)
                yield ("wait", .16)
                yield from garden.grow_plant(plant, PLANTS[plant.plant_id]["grow"] - plant.growth)
                if fae >= 6:
                    self.energy += 1
                    self.draw(1)
        elif key == "knot":
            protected = ctx["hand_targets"][0]
            self.link_knots[protected.uid] = self.turn + 2
            self.fx("grove_spell", spell=card.cid, unit=self.hero)
        elif key == "veil":
            self.fx("grove_spell", spell=card.cid, unit=self.hero)
            if card is self.quietus_card:
                self.gain_shield(self.hero, 3)
        elif key == "seam" and card is self.quietus_card and target.alive:
            yield from super().apply(self.hero, [{"op": "mark", "n": 2}], target, ctx)
        elif key == "stitch" and self.quietus_turn == self.turn:
            others = [foe for foe in self.foes() if foe is not target and
                      cheb(foe.cell, self.hero.cell) <= 5 and self.los(self.hero.cell, foe.cell)]
            other = yield from choose("Цель второго стежка", [(foe.name, foe) for foe in others], required=True)
            if other:
                yield from super().apply(self.hero, [dict(C.damage(10), visual=("stitch", target))], other, ctx)
            elif target.alive:
                yield from super().apply(self.hero, [{"op": "mark", "n": 3}], target, ctx)
        elif key == "sort":
            self.fx("grove_spell", spell=card.cid, unit=self.hero)
            yield from garden.choose_part(from_draw=fae >= 6)
        elif key == "trial" and target.alive and any(is_part(c) for c in self.hand):
            yield from super().apply(self.hero, [{"op": "mark", "n": 3}], target, ctx)
        elif key == "hook" and target.alive and cheb(target.cell, self.hero.cell) == 1:
            yield from super().apply(self.hero, [{"op": "mark", "n": 2}], target, ctx)
        elif key == "grip":
            self.fx("grove_spell", spell=card.cid, unit=self.hero)
            part = self.run.attach_card(M.Card(C.UNIVERSAL, self.run.defs))
            if len(self.hand) < HAND_MAX:
                self.receive_card(part)
            else:
                self.discard.append(part)
