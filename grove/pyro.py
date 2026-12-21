"""Перегрев, сжигание карты и отложенные удары по клеткам Рощи."""
from dataclasses import dataclass

from sim.grid import cheb
from .pyro_cards import op, mass
from . import pyro_effects


def zone(b, shape, center):
    if shape == "field":
        return tuple(b.c.grid.cells)
    x, y = center
    if shape == "column":
        return tuple(p for p in b.c.grid.cells if p[0] == x)
    if shape == "circle":
        return tuple(p for p in b.c.grid.cells if cheb(center, p) <= 1)
    return tuple(p for p in b.c.grid.cells if abs(p[1] - y) <= int(shape == "band"))


@dataclass
class Ritual:
    card: object
    cells: tuple
    center: tuple
    cost: int
    damage: int
    charge: int = 0
    waiting: bool = False
    sources: tuple = ()

    def ready(self, b):
        return not self.charge and (not self.waiting or any(u.cell in self.cells for u in b.foes()))


def damage(b, c, n, heat):
    if c.cid == "gp_limit" and heat >= c.d["main"]["threshold"]:
        n = 42
    if c.cid == "gp_spear":
        n += 4 * b.fuel_spent
    if c.cid == "gp_squall":
        n += 3 * b.fuel_spent
    if c.cid == "gp_sun" and c.d.get("x_cost"):
        n = (heat * 3 // 2) * (3 if c.d["main"]["target"] == "enemy" else 1)
    if heat >= 12 and b.has(c, "gp_edge"):
        n = n * 3 // 2
    return n


def scaled_ops(b, c, ops, hand, target=None, *, once=True):
    bonus, shield, pierce, before, after, personal = pyro_effects.modifiers(b, c, hand, target)
    if b.forge and c.d["type"] == "attack":
        bonus += b.forge.ashes
    if c.cid == "gp_sun" and c.d.get("x_cost"):
        ops = [op("damage", 0) if c.d["main"]["target"] == "enemy" else mass(0)]

    def scale(actions):
        result = []
        direct = False
        for action in actions:
            if action["op"] == "damage":
                n = damage(b, c, action["n"], hand.heat) + (0 if direct else bonus)
                action = dict(action, n=n, ignore_shield=pierce or action.get("ignore_shield", False))
                direct = True
            elif action["op"] == "block":
                action = dict(action, n=action["n"] + shield)
            elif action["op"] == "all_foes":
                action = dict(action, do=scale(action["do"]))
            result.append(action)
        return before + result + after if direct else result

    return scale(ops) + (personal if once else [])


def burn(b, source, victim):
    value = max(3 if b.has(victim, "gp_brick") else 0, b.effective_cost(victim))
    b.hand.remove(victim)
    b.fuel_spent += 1
    if victim not in b.forge.fuel:
        b.forge.fuel.append(victim)
    yield from b.exhaust_card(victim)
    effects = [op("heat", value)]
    if victim.d.get("fuel"):
        effects.append(victim.d["fuel"])
    if source.cid == "gp_armor":
        effects.append(op("block", 4 + 3 * value))
    elif source.cid == "gp_jaws":
        effects.append(op("thorns", 2 * value))
    yield from b.apply(b.hero, effects, None)
    b.say(f"Топка · {victim.name} · сожжено {b.fuel_spent}", (255, 170, 90))
    b.fx("grove_proc", key="", card=None, text=f"Топка · сожжено {b.fuel_spent}")


def forecast(b):
    ds, hd = b.hero.ds, b.hero_def
    kept = min(hd["overheat"], ds["heat"]) if b.items.mod("overheat_burn") else ds["heat"]
    gain = hd["heat_turn"] + ds["heat_regen"] + b.items.mod("energy") + b.next_energy + ds.get("next_heat", 0)
    return min(hd["heat_max"], kept + gain)


def resolve(b, c, ops, target, ctx):
    main, heat = c.d["main"], b.heat_before
    hot = heat >= main.get("threshold", 99)
    # Область вызывается по разу на врага и один раз без цели, даже на пустом поле.
    if "balance" in main:
        if target is None:
            center = ctx.get("center") or b.hero.cell
            impact = main["impact"] + (b.pyro_hand.weight if c.cid == "gp_rain" else 0)
            b.rituals.append(Ritual(c, zone(b, main["shape"], center), center,
                                    main["balance"], damage(b, c, impact, heat) + b.forge.ashes,
                                    main.get("charge", 0), main.get("waiting", False), (c.cid,)))
            b.say(f"{c.name} · доплата {main['balance']} жара", (255, 180, 90))
        return
    once = not ctx.get("pyro_paid")
    if once:
        ctx["pyro_paid"] = True
        yield from pyro_effects.prepare(b, c, b.pyro_hand)
    child = dict(ctx, pyro_resolved=True)
    ops = scaled_ops(b, c, ops, b.pyro_hand, target, once=once)
    if main["target"] == "hand_other":
        yield from burn(b, c, ctx["hand_targets"][0])
    elif c.cid == "gp_white" and hot:
        cells = zone(b, "row", target.cell)
        b.zone_fx = (cells, .6)
        personal = [o for o in ops if o["op"] in ("block", "fort", "thorns")]
        attack = [dict(o, ignore_shield=True) if o["op"] == "damage" else o for o in ops if o not in personal]
        yield from b.apply(b.hero, personal, None, child)
        for foe in list(b.foes()):
            if foe.cell in cells:
                yield from b.apply(b.hero, attack, foe, child)
        return
    elif c.cid == "gp_cloak" and hot:
        ops = [op("block", 15)]
    elif c.cid == "gp_blood" and hot:
        ops.append(op("strength", 2))
    elif c.cid == "gp_steam" and hot:
        ops.insert(0, op("vulnerable", 2))
    elif c.cid == "gp_circle" and b.rituals:
        ops = [op("block", 14)]
    elif c.cid == "gp_breath":
        ops.append(op("next_heat", 2))
    yield from b.apply(b.hero, ops, target, child)


def trigger(b):
    from .expansion import choose
    options = [(f"{r.card.name} · {r.damage} урона за {r.cost} · {r.center}", r)
               for r in b.rituals if r.charge and b.hero.ds["heat"] >= r.cost]
    r = yield from choose("Какой Ритуал завершить?", options, required=True)
    if r:
        yield from complete(b, r)
        yield from b.react()


def complete(b, selected=None):
    if selected is not None:
        if selected not in b.rituals or b.hero.ds["heat"] < selected.cost:
            return
        b.rituals.remove(selected)
        pending = [selected]
    else:
        pending, b.rituals = b.rituals, []
    for r in pending:
        if b.result:
            break
        c, h = r.card, b.hero
        if selected is None and not r.ready(b):
            r.damage += r.charge
            b.rituals.append(r)
            continue
        if h.ds["heat"] < r.cost:
            b.say(f"{c.name} · срыв! Нужно {r.cost} жара", (255, 110, 75))
            b.fx("grove_proc", key="", card=None, text=f"{c.name} · срыв ритуала")
            continue
        h.ds["heat"] -= r.cost
        b.alloy_event("heat", r.cost, c)
        n = r.damage
        if b.has(c, "gp_patience") and h.ds["heat"] >= 2:
            n = n * 3 // 2
        ops = [op("damage", n)]
        if "gp_vortex" in r.sources:
            ops.append(op("vulnerable", 1))
        if "gp_bolt" in r.sources:
            ops.append(op("weak", 1))
        if "gp_gate" in r.sources:
            ops.append(op("burn", 3))
        if "gp_volcano" in r.sources:
            ops.append(op("vulnerable", 2))
        if "gp_mouth" in r.sources:
            ops[0]["ignore_shield"] = True
        b.zone_fx = (r.cells, .6)
        b.say(f"{c.name} · −{r.cost} жара", (255, 190, 90))
        b.vfx(h, c.d["main"]["vfx"], c.name, center=r.center, radius=1)
        yield ("wait", .2)
        previous = b.run_relics.active_card
        b.run_relics.active_card = c
        try:
            for foe in list(b.foes()):
                if foe.cell in r.cells:
                    yield from b.apply(h, ops, foe, dict(card=c, pyro_resolved=True, vfx=True))
        finally:
            b.run_relics.active_card = previous
    b.sync_levels()
