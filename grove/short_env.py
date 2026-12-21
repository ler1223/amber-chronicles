"""Среда короткого забега: камыши, бочки, валуны и дружественный огонь зон.

Поверх обычного боя GroveBattle добавляет:
- hazard «reeds» (камыши): укрытие от выстрелов, горят и передают огонь по зарослям;
- объекты поля (бочка с маслом/порохом, валун): преграда, укрытие, взрыв от огня или толчка;
- нейтральность мира: зоны врагов с флагом friendly_fire задевают и своих.
"""
from sim.grid import cheb

from deck.battle import bresenham

from .combat import GroveBattle


REEDS = {"name": "Камыши", "color": [76, 138, 68], "dps": 0}


def install_short_config(gd):
    """Добавить описание камышей в конфиг рендера/боя (идемпотентно)."""
    cfg = getattr(gd, "config", None)
    if isinstance(cfg, dict):
        hazards = cfg.setdefault("hazards", {})
        hazards.setdefault("reeds", dict(REEDS))


class ShortBattle(GroveBattle):
    """Бой короткого забега с активной средой и объектами поля."""

    objects_take_collision = True

    def __init__(self, gd, journey):
        install_short_config(gd)
        self.short_node = journey.current_node()
        super().__init__(gd, journey)
        self._setup_short_env(self.short_node)

    # ---------- расстановка среды ----------

    def _setup_short_env(self, node):
        grid = self.c.grid
        for feature in node.get("features", ()):
            kind = feature.get("kind")
            cells = feature.get("cells", ())
            if kind == "prop":
                for p in cells:
                    self._spawn_prop(feature["object"], tuple(p))
                continue
            if kind not in ("reeds", "oil", "poison", "fog", "briar", "cracks"):
                continue
            for p in cells:
                p = tuple(p)
                cell = grid.get(p)
                if cell is not None and cell.passable and cell.terrain != "water":
                    cell.hazard, cell.hazard_time = kind, -1.0
                    cell.blaze = False
                    cell.charge = None

    def _spawn_prop(self, oid, pos):
        if not self.free(pos) or self.c.grid.get(pos) is None:
            return None
        obj = self.c.spawn_object(oid, pos)
        self._setup(obj, {"name": obj.name, "hp": obj.max_hp, "speed": 0})
        obj.owner = None
        return obj

    # ---------- взаимодействия ----------

    def concealed(self, u):
        cell = self.c.grid.get(u.cell) if u.alive else None
        return super().concealed(u) or (cell is not None and cell.hazard == "reeds")

    def los(self, a, b):
        if not super().los(a, b):
            return False
        for p in bresenham(a, b)[1:-1]:
            if any(v.alive and v.obj and v.cell == p and v.obj.get("cover") == "full"
                   for v in self.c.units):
                return False
        return True

    def set_surface(self, p, kind, n=1):
        cell = self.c.grid.get(p)
        if cell is None or not cell.passable:
            return
        steam = kind == "fire" and cell.terrain == "water"
        super().set_surface(p, kind, n)
        if kind != "fire" or steam:
            return
        # Огонь перекидывается на связные камыши; бочки рядом с местом поджога/взрыва
        # вспыхивают, но сами по себе разгоревшиеся вдали камыши их не подрывают.
        self._ignite_reeds(p)
        self._ignite_props_near(p)

    def _ignite_reeds(self, origin):
        grid = self.c.grid
        seeds = []
        for q in grid.in_radius(origin, 1):
            c = grid.get(q)
            if c is not None and c.hazard == "reeds":
                seeds.append(q)
        fired, seen = [], set()
        while seeds:
            q = seeds.pop()
            if q in seen:
                continue
            seen.add(q)
            c = grid.get(q)
            if c is None or c.hazard != "reeds":
                continue
            c.hazard, c.hazard_time, c.blaze, c.charge = "fire", -1.0, False, None
            fired.append(q)
            for nq in grid.in_radius(q, 1):
                c2 = grid.get(nq)
                if c2 is not None and c2.hazard == "reeds":
                    seeds.append(nq)
        if fired:
            self.say("Камыши вспыхнули!", (255, 190, 100))
            for q in fired:
                self.c.emit("cell_reaction", pos=tuple(q), name="", tag="fire")

    def _ignite_props_near(self, p):
        for o in list(self.c.units):
            if not (o.alive and o.obj) or cheb(o.cell, p) > 1:
                continue
            if "fire" in (o.obj.get("ignite") or ()):
                self.break_prop(o, ignite=True)

    def hurt(self, u, v, src=None, kind="melee"):
        if getattr(u, "obj", None) and u.alive and getattr(u, "eid", None) != "grove_prop":
            if v <= 0:
                return
            if kind == "collision" and (u.obj.get("volatile") or u.obj.get("on_break")):
                self.break_prop(u, ignite=False)
                return
            amount = max(1, int(round(v)))
            u.hp -= amount
            self.c.emit("damage", unit=u, amount=amount, absorbed=0, kind="object", tag=None,
                        cover=False, blocked=None)
            if u.hp <= 0:
                self.break_prop(u, ignite=kind in ("burn", "fire"))
            elif kind in ("burn", "fire") and "fire" in (u.obj.get("ignite") or ()):
                self.break_prop(u, ignite=True)
            return
        return super().hurt(u, v, src, kind)

    def break_prop(self, o, ignite=False):
        if not o.alive:
            return
        d = o.obj or {}
        eff = d.get("on_ignite") if ignite and "on_ignite" in d else d.get("on_break")
        o.alive = False
        o.hp = 0
        self.c.emit("object_break", unit=o, ignite=ignite, fx=eff)
        if not eff:
            self.say(f"{o.name} разрушен", (230, 190, 140))
            return
        self.say(f"{o.name}: {'взрыв!' if eff.get('damage') else 'разбит'}", (255, 190, 120))
        r = eff.get("radius", 0)
        src = self.hero if self.hero.alive else None
        if eff.get("hazard"):
            for p in self.c.grid.in_radius(o.cell, r):
                c = self.c.grid.get(p)
                if c is not None and c.passable and c.terrain not in ("water", "chasm"):
                    self.set_surface(p, eff["hazard"])
        if eff.get("damage"):
            dmg = max(1, int(round(eff["damage"] * getattr(self, "dmg_k", 1.0))))
            for v in list(self.c.units):
                if v is o or not v.alive:
                    continue
                if cheb(v.cell, o.cell) <= r:
                    self.hurt(v, dmg, src, "blast")
                    if v.alive and eff.get("poison") and not v.obj:
                        self.add_poison(v, eff["poison"])
