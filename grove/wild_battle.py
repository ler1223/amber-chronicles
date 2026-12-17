"""Волны, приёмы стражей и новые карты обычного похода Эльфа."""
from deck import boss_rules
from deck.battle import HAND_MAX
from sim.grid import cheb
from .expansion import is_part
from .voyage_battle import VoyageBattle
from .wild_route import WAVES

REINFORCEMENTS = {
    "swamp": (("slime_small", "mosquito_swarm"), ("beetle", "bog_archer"), ("slime", "frog_shaman")),
    "crypt": (("skeleton", "skeleton_archer"), ("grave_hound", "crypt_ghoul"), ("banshee", "grave_hound")),
}
# Название, урон, форма следующего удара. Центр фиксируется до действий игрока.
RITES = {
    "slime_king": ("Едкий след", 7, "cross"),
    "toad_queen": ("Круг трясины", 8, "ring"),
    "kvaks": ("Удар трона", 9, "row"),
    "crypt_abbot": ("Погребальный звон", 10, "cross"),
    "crypt_warden": ("Водоворот", 11, "ring"),
    "lich": ("Ледяной разлом", 12, "diagonal"),
}


class WildBattle(VoyageBattle):
    def __init__(self, gd, j):
        self.duration = WAVES.get(j.stage, 0) if j.level == 4 else 0
        self.graves = {}
        self.danger = set()
        self.ritual = None
        super().__init__(gd, j)

    @property
    def exit_open(self):
        return bool(self.duration and self.turn > self.duration and not self.result
                    and self.hero.alive and not self.enemy_phase)

    def escape(self):
        if self.exit_open:
            self.run_relics.observe_victory()
            self.result = "victory"

    def die(self, u, attacker=None):
        grave = (self.journey.level == 4 and 5 <= self.journey.stage < 10
                 and getattr(u, "eid", None) in ("skeleton", "skeleton_archer", "grave_hound", "crypt_ghoul")
                 and not getattr(u, "risen", False))
        if grave:
            # Заменяем мгновенный подъём скелета окном для ответа игрока.
            u.undying = None
        super().die(u, attacker)
        # Зачистка поля завершает обычный бой. В волнах победу даёт только выход.
        if self.duration and self.result == "victory":
            self.result = None
        # Одна попытка воскрешения. Последний враг не задерживает победу.
        if grave and not u.alive and not self.result and not u.ds.get("burn"):
            self.graves[u.cell] = (u.eid, self.turn + 1)

    def spawn_wave(self):
        extra = max(0, self.turn - self.duration)
        tier = min(2, (self.turn - 1) // 3 + int(extra > 0))
        choices = REINFORCEMENTS[self.journey.chapter][tier]
        # Новая волна вступает в начале хода игрока. До её первой атаки есть полный ход.
        cells = [p for p in self.c.grid.cells if self.free(p) and 4 <= cheb(p, self.hero.cell) <= 7]
        self.rng.shuffle(cells)
        count = min(1 + int(extra > 0), 6 - len(self.foes()))
        for cell in cells[:max(0, count)]:
            eid = self.rng.choice(choices)
            d = self.edefs[eid]
            unit = boss_rules.spawn(self, dict(d, hp=round(d["hp"] * (.65 + .22 * extra))), cell, eid)
            unit.ds["strength"] += extra
        if extra:
            for foe in self.foes():
                foe.ds["strength"] += 1

    def warn_boss(self):
        self.ritual = None
        self.danger.clear()
        if self.journey.level != 4 or self.journey.stage not in (4, 9):
            return
        boss = next((f for f in self.foes() if f.eid in RITES), None)
        if not boss or (self.turn % 2 and boss.hp > boss.max_hp / 2):
            return
        name, dmg, shape = RITES[boss.eid]
        self.ritual = (boss, name, dmg)
        x, y = self.hero.cell
        for p in self.c.grid.cells:
            dx, dy = abs(p[0]-x), abs(p[1]-y)
            if ((shape == "row" and dy == 0) or (shape == "cross" and min(dx, dy) == 0)
                    or (shape == "ring" and max(dx, dy) in (0, 2))
                    or (shape == "diagonal" and dx == dy)):
                self.danger.add(p)

    def env_resolve(self):
        if self.ritual:
            boss, name, dmg = self.ritual
            if boss.alive and not boss.ds["stun"]:
                self.say(name)
                for unit in [self.hero, *self.foes()]:
                    if self.result:
                        return
                    if unit.alive and unit is not boss and unit.cell in self.danger:
                        self.fx("portal", cell=unit.cell)
                        self.hurt(unit, dmg, boss, "spell")
                yield ("wait", .22)
            self.danger.clear()
            self.ritual = None
        for cell, (eid, due) in list(self.graves.items()):
            if due <= self.turn:
                del self.graves[cell]
                if self.free(cell) and not self.result:
                    unit = boss_rules.spawn(self, self.edefs[eid], cell, eid)
                    unit.risen = True
                    unit.hp = max(1, unit.max_hp // 2)
                    unit.ds["stun"] = True
                    self.say(f"{unit.name} восстаёт из могилы")
        if not self.result:
            yield from super().env_resolve()

    def retrieve_part(self):
        for pile in (self.discard, self.draw_pile):
            for c in pile:
                if is_part(c) and len(self.hand) < HAND_MAX:
                    pile.remove(c)
                    self.receive_card(c)
                    if pile is self.discard:
                        self.back_in_hand(c)
                    return True
        return False

    def recall(self, tag):
        c = next((c for c in reversed(self.discard) if tag in c.tag_ids), None)
        return bool(c and self.recover(c))

    def active_power(self, key):
        return self.has_mod("faerie_" + key)

    def pack(self):
        return [u for u in self.garden.beasts.values() if u.alive]

    def start_player_turn(self):
        if self.duration and self.turn:
            self.spawn_wave()
        yield from super().start_player_turn()
        if self.result:
            return
        self.warn_boss()
        g = self.garden
        if self.active_power("w_bark"):
            count = sum(u.alive for u in g.plants)
            self.gain_shield(self.hero, 3 * count)
            self.hero.ds["thorns"] += count // 2
        if self.active_power("w_loom") and any("linked" in c.tag_ids for c in self.hand):
            self.retrieve_part()
        if self.active_power("w_den"):
            if g.fae() >= 3 and len(self.pack()) < 3:
                g.summon_beast("random")
            else:
                g.buff_beasts(damage=1)
        if self.active_power("w_crown"):
            if g.fae() >= 8:
                self.draw(2)
                self.gain()
            else:
                self.gain_fae(2)

    def assembly(self, parts, weapon):
        super().assembly(parts, weapon)
        if self.active_power("w_anvil"):
            self.gain_fae(2)
            self.gain_shield(self.hero, 8)
        if self.active_power("w_forge"):
            self.gain()
            for foe in self.foes():
                self.hurt(foe, 10, self.hero, "spell")

    def forest_after(self, c, target):
        yield from super().forest_after(c, target)
        if self.result or self.echoing:
            return
        if "linked" in c.tag_ids and self.active_power("w_pack") and self.pack() and self.once("w_pack", 0):
            yield from self.command(min(self.pack(), key=lambda u: cheb(u.cell, self.hero.cell)))
        if c is self.quietus_card and self.active_power("w_silk") and self.once("w_silk", 0):
            self.gain_shield(self.hero, 10)
            self.recall("linked")
        if "step" in c.tag_ids:
            if self.active_power("w_echo") and self.once("w_echo", 0):
                self.gain_fae(2)
                self.gain()
            if self.active_power("w_tide") and self.once("w_tide", 0):
                yield from self.garden.grow_all_plants(2)
                yield from self.garden.plant({"plant": "moon_flower"}, None)

    def is_attack(self, card, mode):
        if mode == "main" and card.cid in ("w_thicket", "w_storm", "w_dust", "w_river"):
            return True
        return super().is_attack(card, mode)

    def expanded_effect(self, key, tgt, ctx):
        if not key.startswith("w_"):
            yield from super().expanded_effect(key, tgt, ctx)
            return
        h, g = self.hero, self.garden
        quiet = ctx["card"] is self.quietus_card
        pack = self.pack()
        plants = [p for p in g.plants if p.alive]
        parts = sum(is_part(c) for c in self.hand)
        self.fx("elf_effect", unit=h, look="shield")
        if key == "w_rain":
            self.gain_shield(h, 4)
            if g.growing():
                yield from g.grow_plant(self.rng.choice(g.growing()))
        elif key == "w_scent":
            yield from self.strike(h, tgt, 5, "shot", anim=False)
            if pack and tgt.alive:
                tgt.ds["mark"] += 3
        elif key == "w_trail":
            if any(cheb(u.cell, h.cell) == 1 for u in pack):
                self.draw(1)
        elif key == "w_scrap":
            self.gain_shield(h, 4 + 3 * parts)
        elif key == "w_thread":
            self.draw(1)
            if quiet:
                self.gain_shield(h, 5)
        elif key == "w_blink":
            self.gain_fae(sum(cheb(f.cell, h.cell) == 1 for f in self.foes()))
        elif key == "w_burrow":
            snake = g.summon_beast("snake")
            if snake:
                for p in g.growing():
                    if cheb(p.cell, snake.cell) == 1:
                        yield from g.grow_plant(p, 2)
        elif key == "w_rivet":
            if not self.retrieve_part():
                self.gain_shield(h, 7)
        elif key == "w_moth":
            self.gain_fae(2)
            if quiet:
                self.recall("linked")
        elif key == "w_thorn":
            n = sum(cheb(h.cell, p.cell) <= 2 for p in plants)
            self.gain_shield(h, 4 * n)
            self.gain_fae(n)
        elif key in ("w_call", "w_ward"):
            g.summon_beast("bear")
            if key == "w_call":
                self.gain_shield(h, 4 * len(self.pack()))
                g.buff_beasts(heal=4)
            else:
                self.gain_shield(h, 12 + 3 * len(plants))
                g.buff_beasts(hp=6)
        elif key in ("w_hunt", "w_wild"):
            if key == "w_wild":
                g.summon_beast("wolf")
                g.summon_beast("boar")
                pack = self.pack()
            else:
                tgt.ds["mark"] += 5
                pack = sorted(pack, key=lambda u: cheb(tgt.cell, u.cell))[:2]
            for u in pack:
                if tgt.alive and not self.result:
                    yield from self.command(u, tgt, 3 if key == "w_wild" else 0)
        elif key == "w_orchard":
            if not pack:
                g.summon_beast("wolf")
            for u in pack[:3]:
                yield from g.plant({"plant": "thorn_seed"}, u.cell)
        elif key == "w_moon":
            yield from g.grow_all_plants()
            self.draw(min(3, g.fae() // 3))
        elif key == "w_wind":
            for u in pack:
                if cheb(h.cell, u.cell) == 1:
                    yield from self.command(u)
        elif key == "w_step":
            if not self.recall("linked"):
                self.draw(1)
        elif key == "w_hush":
            self.gain_shield(h, 10)
            if quiet:
                self.gain()
                self.draw(1)
        elif key == "w_meteor":
            for dmg in [12] + [6] * parts:
                if tgt.alive:
                    yield from self.strike(h, tgt, dmg, "spell", anim=False)
        elif key == "w_drake":
            boar = g.summon_beast("boar")
            if boar:
                boar.max_hp += 3 * parts
                boar.hp += 3 * parts
                boar.dmg += 2 * parts
        elif key == "w_thicket":
            for f in self.foes():
                if any(cheb(f.cell, p.cell) <= 2 for p in plants):
                    f.ds["root"] += 1
                    yield from self.strike(h, f, 9, "spell", anim=False)
        elif key == "w_lance":
            if quiet:
                tgt.ds["vulnerable"] += 1
            yield from self.strike(h, tgt, 8, "spell", anim=False)
        elif key == "w_glow":
            if g.fae() < 4:
                self.gain_fae(3)
            self.gain_shield(h, 2 * g.fae())
        elif key == "w_guard":
            n = sum(cheb(h.cell, p.cell) <= 3 for p in plants + pack)
            self.gain_shield(h, 5 * n)
            if n >= 3:
                self.draw(2)
        elif key in ("w_dust", "w_river"):
            river = key == "w_river"
            for f in self.foes():
                if river and cheb(f.cell, h.cell) > 2:
                    continue
                if not river:
                    f.ds["weak"] += 1
                yield from self.strike(h, f, 10 + 2 * g.fae() if river else 5, "spell", anim=False)
                if f.alive and (river or g.fae() >= 6):
                    yield from self.push(h, f, 2)
        elif key == "w_roots":
            yield from g.plant({"plant": "thorn_seed", "n": 2}, None)
            yield from g.plant({"plant": "moon_flower"}, None)
            yield from g.grow_all_plants(2)
        elif key == "w_nova":
            for f in self.foes():
                if cheb(tgt.cell, f.cell) <= 2:
                    for _ in range(1 + int(quiet)):
                        if f.alive:
                            yield from self.strike(h, f, 12, "spell", anim=False)
        elif key == "w_vault":
            for _ in range(3):
                if not self.retrieve_part():
                    break
                self.gain_shield(h, 5)
        elif key == "w_veil":
            h.ds["evasion"] += 1
            for _ in range(2):
                self.recall("quietus")
        elif key == "w_storm":
            for _ in range(g.fae()):
                if self.foes() and not self.result:
                    yield from self.strike(h, self.rng.choice(self.foes()), 6, "spell", anim=False)
