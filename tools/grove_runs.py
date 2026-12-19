"""Автоматические забеги по первому кругу Большой вылазки без записи сохранений."""
import json
import os
import random
import sys
import time
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")

from deck import bot
from deck.model import Card
from deck.relic_choice import RelicChoice
from grove.imprints import PAIRS
from grove.run import Journey, fits
from grove.voyage import fresh
from grove.voyage import Voyage
from grove.voyage_battle import VoyageBattle
from grove.wild_battle import WildBattle
from sim.grid import cheb
from tests.test_expedition import ED

OUT = ROOT / "previews" / "series-audit"
PLANS = {
    "hunter.links": "range_finder drive mark_web shadow_step cover_shot pack predator knife snare_shot blood_arrow long_shot deadeye",
    "hunter.sentry": "sentry gunner aim watch quiver steady trap master_trap slip smoke bear_trap spike_trap cover tripwire escape",
    "hunter.hunt": "stalk hunt_call alpha hunt_mark mark_shot hunt_final blood_scent bloodmoon chase_shot follow_echo mark_web track",
    "merc.steel": "metal crystal brace rampart slam guard_up counter_stance shield_crush bash wall thorns bastion hold_line",
    "merc.charge": "press shoulder sprint charge march unstoppable skid ram inertia overrun finisher warmup pursue",
    "merc.break": "break shove collide shatter fault hammerfall harvest brittle hook blood_trail crumble corner ruin quake",
    "elf.fae": "e_firefly e_call_fae e_moon_arrow e_moon_shield e_fae_ring e_fae_crown e_fae_roar e_eclipse f_wings f_song w_nova w_tide",
    "elf.pack": "e_moon_wolf e_owl_herald e_snake_guard e_deer_guide f_trail f_chase f_migration f_surround w_pack w_hunt w_den w_scent",
    "elf.garden": "e_thorn_seed e_moon_flower e_world_tree e_thorn_garden e_hunting_vine e_living_hedge e_glowing_moss e_mushroom_web f_seed f_prune w_orchard w_rain",
}


def resolve(job):
    answer = None
    for _ in range(1500):
        try:
            question = job.send(answer)
        except StopIteration:
            return
        answer = None
        if isinstance(question, RelicChoice) and question.options:
            answer = question.options[0][1]
            if question.prompt == "Дополнительный шаг":
                answer = question.options[-1][1]
    raise RuntimeError("Too many events")


def setup(v, core):
    j, s = v.j, v.s
    basics = v.r.hero["basic"]
    def value(c):
        key = c.cid
        if key in basics.values():
            return 3 if key == basics["attack"] else 1
        return (10*(key in core) + 2*(not key.startswith("n_")) + .6*c.rarity
                + 2*(c.d["type"] == "attack") + len(v.keys(c)) - .6*c.cost)

    def priority(k):
        return (k not in PAIRS and k not in ("fusion", "heavy", "void", "pay", "last"),
                k in j.native_seals(), k in ("light","temper","veteran","bounce","reverse","spark"))

    def rewards():
        if s["choices"]:
            order = ["fifth", "hunter", "elf", "empty", "plenty", "walk", "alone", "weave", "blood", "merc", "chaos", "library", "smith"]
            v.choose_global(min(s["choices"], key=order.index))
        while s["pending"]:
            row = s["pending"][0]
            v.take_seals(sorted(row["keys"], key=priority, reverse=True)[:row["take"]])
    rewards()
    if j.phase == "reward" and v.r.gold >= 60 and s["shop"][3] == "seals":
        v.buy(3)
        rewards()
    while s["packs"]:
        pack = v.reveal(0)
        def rank(i):
            entry = pack["items"][i]
            cid = entry["cid"]
            return (cid in core, cid not in [c.cid for c in v.r.deck], not cid.startswith("n_"),
                    v.r.defs[cid]["type"] == "attack", entry["rank"])
        picks = sorted(range(len(pack["items"])), key=rank, reverse=True)[:pack["take"]]
        v.collect(0, [] if pack["kind"] == "mix" else picks)
    # Поддерживаем хотя бы один ход, три источника урона и одну защиту.
    for card in sorted(v.r.album, key=value, reverse=True):
        if card in v.r.deck or card.cid in {x.cid for x in v.r.deck}:
            continue
        def safe(c):
            if c.cid == basics["movement"] and sum(x.cid == c.cid for x in v.r.deck) <= 1:
                return False
            left = [x for x in v.r.deck if x is not c] + [card]
            return (sum(x.d["type"] == "attack" for x in left) >= 3
                    and any(x.d["main"]["target"] in ("cell_step","reach","cell_dash") for x in left)
                    and any("block" in x.tag_ids or "evasion" in str(x.d["main"]) for x in left))
        drop = next((x for x in sorted(v.r.deck, key=value) if value(x) < value(card) and safe(x)), None)
        if drop:
            v.change(card, drop)
    for k in sorted(list(s["stock"]), key=priority, reverse=True):
        if not priority(k)[0]:
            continue
        host = next((c for c in sorted(v.r.deck, key=value, reverse=True)
                     if k not in v.keys(c) and len(j.slots(c)) < v.capacity(c) and fits(c,k)), None)
        if host:
            v.install(host,k)
    if j.phase == "reward":
        j.leave_camp()
    else:
        v.launch()


def aim(b, c, mode, ts, zone):
    main = c.d[mode]
    kind = main["target"]
    if kind == "hand_other" and main.get("count",1)>1:
        return tuple(sorted(ts,key=lambda x:x.cost,reverse=True)[:main["count"]])
    foes = b.foes()
    merc = b.mech == "momentum"
    if kind in ("cell_step","cell_dash"):
        def position(p):
            dist = min((cheb(f.cell,p) for f in foes), default=0)
            sight = any(cheb(f.cell,p)<=5 and b.los(p,f.cell) for f in foes)
            return (sight or merc, -abs(dist-(1 if merc or b.turn>22 else 3)), p not in zone, -bot.threat(b,p), cheb(p,b.hero.cell))
        return max(ts, key=position)
    if kind == "cell_any":
        return min(ts, key=lambda p:min((cheb(p,f.cell)*2 + cheb(p,b.hero.cell) for f in foes),default=0))
    if kind == "area":
        return max(ts, key=lambda p:bot.area_hits(b,c,mode,p))
    if kind in ("enemy","reach"):
        def value(u):
            t = b.techniques
            bonus = 0
            if t and not merc:
                bonus = 6*(t.switches < 2 and t.switching(u,None)) + 6*(u in t.links)
                if u in t.dummies:
                    return 11 if t.nearest(u,foes) and t.switches < 2 else -50
            return bonus + min(7, u.ds.get("mark",0)) - (u.hp+u.shield)**.5
        return max(ts, key=value)
    return ts[0]


def clone(b, c, target):
    refs = (b.gd, b.c.data, b.run.data, b.journey.data, b.c.cfg, b.c.tags, b.c.rules.rules,
            b.journey.free_route, b.journey.free_blocks, b.journey.trails, b.edefs)
    memo = {id(x):x for x in refs}
    memo[id(b.run.defs)] = b.run.defs.copy()
    memo[id(b.c.events)] = []
    memo[id(b.journey.history)] = []
    for x in b.run.album:
        memo[id(x.base)] = x.base
        if x not in b.run.deck:
            memo[id(x)] = x
    return deepcopy((b,c,target),memo)


def board(b):
    foes = b.foes()
    return (sum(f.hp+f.shield for f in foes), len(foes), b.hero.hp, b.hero.shield, b.energy,
            len(b.hand), len(b.powers), b.hero.ds.get("fae",0), len(b.traps),
            sum(f.ds["mark"]+f.ds["fracture"]+f.ds["bleed"]+6*bool(f.ds["stun"])+2*f.ds["weak"] for f in foes))


def choose(b, core):
    zone = bot.danger_cells(b)
    old = board(b)
    threat = bot.incoming(b)
    best, action = .05, None
    for c in list(b.hand):
        for mode in ("main","alt"):
            ts = b.targets(c, mode)
            if not ts:
                continue
            t = aim(b,c,mode,ts,zone)
            trial, copy, target = clone(b,c,t)
            serial = Card._n
            try:
                resolve(trial.play(copy, mode, target))
            finally:
                Card._n = serial
            hp, count, life, block, energy, hand, powers, fae, traps, debuffs = [a-z for a,z in zip(board(trial),old)]
            h = trial.hero
            danger = bot.incoming(trial)
            protection = min(h.shield,danger) - min(b.hero.shield,threat)
            delta = lambda k:h.ds.get(k,0)-b.hero.ds.get(k,0)
            score = (-hp-10*count+life*3+1.35*protection+.23*block + 3*energy + 2*(hand+1)
                     + 6*powers + fae*1.6 + traps*2.7 + debuffs*.7
                     + delta("momentum")*1.5 + delta("hunt")*2 + delta("evasion")*5 + delta("focus")*6
                     + 1.4*(threat-danger) + 10*(int(b.hero.cell in zone)-int(h.cell in zone)))
            if trial.result == "victory":
                score += 1000
            if getattr(t,"hp",0) and target.hp <= 0:
                score = max(score,15)
            if mode == "main":
                score += 2.7*(c.cid in core) + .5
                if c.cid in ("gh_mark_web","gh_drive") and trial.techniques.links:
                    score += 6
                if c.cid in ("gh_range_finder","gh_shadow_step","gh_cover_shot"):
                    score += 4
                if b.garden:
                    score += 5*(c.cid.startswith(("e_","w_","f_")) and not c.cid.startswith("e_basic"))
                if b.mech == "momentum" and b.techniques.position(c) == 1:
                    score += 1
            if b.hero.cell != h.cell:
                ideal = 1 if b.mech=="momentum" else 3
                dist = lambda p:min((cheb(f.cell,p) for f in b.foes()), default=0)
                score += 6*(abs(dist(b.hero.cell)-ideal)-abs(dist(h.cell)-ideal))
                if dist(b.hero.cell)>5 or not any(b.los(b.hero.cell,f.cell) for f in b.foes()):
                    score = max(5,score)
            if b.turn>22:
                if mode=="main" and c.d["type"]=="attack" or hp<0:
                    score += 100
                elif b.hero.cell!=h.cell:
                    score = 7+5*(dist(b.hero.cell)-dist(h.cell))
            if score > best:
                best, action = score,(c,mode,t)
    return action


def blocked(b):
    # Проверяем наличие цели при дополнительной единице энергии на изолированной копии.
    trial, _, _ = clone(b,None,None)
    trial.energy += 1
    return [c.cid for c in trial.hand if not b.can_afford(next(x for x in b.hand if x.uid==c.uid))
            and trial.targets(c,"main")]


FIXED = {
    "hunter.links": "step dodge shot range_finder drive mark_web shadow_step knife predator pack",
    "hunter.sentry": "step dodge shot sentry gunner master_trap trap aim line snare_shot",
    "hunter.hunt": "step dodge shot mark_shot hunt_final hunt_call chase_shot blood_scent mark_web follow_echo",
    "merc.steel": "step guard strike guard_up slam metal crystal bash brace shield_crush",
    "merc.break": "step guard press shoulder break quake crumble shatter ruin hook",
    "merc.charge": "step guard press shoulder sprint charge ram breath warmup finisher",
    "elf.fae": "e_basic_move e_basic_attack e_basic_defense e_firefly e_call_fae e_moon_arrow e_moon_shield e_fae_crown e_eclipse f_queen",
    "elf.pack": "e_basic_move e_basic_attack e_basic_defense e_moon_wolf e_owl_herald e_snake_guard e_deer_guide f_trail f_chase f_surround",
    "elf.garden": "e_basic_move e_basic_attack e_basic_defense e_thorn_seed e_moon_flower e_thorn_garden e_hunting_vine e_living_hedge e_glowing_moss e_mushroom_web",
}


def run(plan, seed):
    wild = plan.startswith("wild.")
    hero = "elf" if wild else plan.split(".")[0]
    core = {dict(merc="gm_", hunter="gh_", elf="")[hero]+x for x in PLANS[plan.replace("wild.","elf.")].split()}
    random.seed(seed)
    j = Journey(None,seed,hero)
    fixed = os.getenv("GROVE_FIXED")
    j.start(4,draft=not fixed,wild=wild)
    if fixed:
        prefix = dict(merc="gm_", hunter="gh_", elf="")[hero]
        j.run.deck = [Card(prefix+x,j.run.defs) for x in FIXED[plan].split()]
        j.run.album = list(j.run.deck)
        j.custom = True
        j.refresh_pyro()
    else:
        v = Voyage(j)
    report = dict(plan=plan, seed=seed, core=sorted(core), fights=[])
    if not fixed:
        setup(v, core)
    start = time.monotonic()
    while j.phase == "battle":
        if fixed:
            j.voyage = fresh()
        b = (WildBattle if wild else VoyageBattle)(ED,j)
        fight = dict(name=j.sortie.route[j.stage][1],hp=b.hero.hp,
                     deck=[(c.cid,[] if fixed else sorted(b.keys(c))) for c in j.run.deck], turns=[])
        report["fights"].append(fight)
        while not b.result and b.turn <= 150:
            if getattr(b,"exit_open",False):
                b.escape()
                break
            row = dict(n=b.turn,energy=b.energy,hand=[c.cid for c in b.hand], actions=[])
            fight["turns"].append(row)
            b.c.events.clear()
            for _ in range(22):
                if b.result:
                    break
                action = choose(b,core)
                if not action:
                    break
                c,mode,t = action
                if mode=="alt" and "alternative" not in row:
                    row["alternative"]=blocked(b)
                before = board(b)
                cost = b.effective_cost(c) if mode=="main" else 0
                keys = [] if fixed else sorted(b.keys(c))
                resolve(b.play(c,mode,t))
                delta = [a-z for a,z in zip(board(b),before)]
                tech = b.techniques
                row["actions"].append([c.cid,mode,cost,delta,keys,tech.rank if tech else 0,tech.switches if tech else 0])
                b.c.events.clear()
            row["left"]=b.energy
            if not b.result:
                row["blocked"]=blocked(b)
                resolve(b.end_turn())
        fight.update(end=b.hero.hp,result=b.result)
        if not b.result:
            print(b.hero.cell,[(f.cell,f.hp) for f in b.foes()],flush=True)
            break
        if fixed:
            j.voyage = None
        j.complete_battle(b)
        if j.phase in ("lost","won"):
            break
        if fixed:
            j.leave_camp()
        else:
            setup(v,core)
    report.update(result=j.phase,globals=[] if fixed else v.s["active"],elapsed=round(time.monotonic()-start,1))
    out = OUT/fixed if fixed else OUT
    out.mkdir(parents=True,exist_ok=True)
    (out/f"{plan}-{seed}.json").write_text(json.dumps(report,ensure_ascii=False),encoding="utf-8")
    print(plan,seed,j.phase,len(report["fights"]),fight["name"],report["elapsed"],flush=True)


if __name__ == "__main__":
    for seed in sys.argv[2:]:
        for plan in sys.argv[1].split(","):
            run(plan,int(seed))


