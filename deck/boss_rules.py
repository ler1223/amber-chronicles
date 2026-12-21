"""Правила боссов «Спуска»: у каждого стража — своя странность, а не только больше HP.

Правило задаётся по eid врага (RULES) и подключается через хуки Battle:
  setup            — в начале боя (разместить сердце, рабов, запомнить состояние);
  on_player_turn   — в начале хода игрока (указ королевы, возрождение половины);
  on_player_end    — в конце хода игрока (клеймо Владыки);
  on_enemy_phase   — перед ходом врагов (лечение Квакса, новые рабы Гроха);
  on_phase         — при смене фазы (раскол Короля слизней);
  before_damage    — до брони и щита (живой щит, сердце, раскалённая броня);
  on_card_played   — после розыгрыша карты (указ королевы, остывание клейма);
  on_death         — при смерти босса или его части.

Тексты правил короткие: полное описание уходит в подсказку врага и в шапку боя.
"""
from sim.combat import ENEMY
from sim.grid import cheb

TYPE_NAMES = {"attack": "атаки", "skill": "умения", "power": "силы", "status": "статусы"}

HEART = {
    "name": "Сердце Квакса", "sprite": "volcano_heart", "hp": 60, "speed": 0,
    "cycle": [{"kind": "block", "name": "Пульс", "n": 8}],
    "about": "Сердце короля. Пока оно бьётся, Квакс почти неуязвим.",
}
SLAVE = {
    "name": "Раб-смертник", "sprite": "slag_slave", "hp": 26, "speed": 3,
    "cycle": [{"kind": "melee", "name": "Кирка", "dmg": 5}],
    "on_death": {"explode": {"dmg": 12, "r": 1}},
    "about": "Живой щит Гроха. Взрывается, когда умирает.",
}
RULES = {
    "slime_king": {
        "name": "Деление",
        "text": "На 50% HP распадается на две половины. Погибшую половину вторая восстановит "
                "в начале следующего хода — убейте обе в один ход.",
        "short": "на 50% HP делится; убейте обе половины в один ход",
        "setup": "_slime_setup", "on_phase": "_slime_phase", "on_death": "_slime_death",
        "on_player_turn": "_slime_turn", "state": "_slime_state",
    },
    "toad_queen": {
        "name": "Королевский указ",
        "text": "В начале хода запрещает тип карт. Сыграть запрещённую можно, но Королева "
                "получит щит 8 и лечение 5. В гневе запрещает два типа.",
        "short": "запрещает тип карт; нарушишь — щит 8 и +5 HP",
        "setup": "_queen_setup", "on_player_turn": "_queen_turn",
        "on_card_played": "_queen_card", "on_death": "_queen_death", "state": "_queen_state",
    },
    "kvaks": {
        "name": "Сердце в трясине",
        "text": "Пока Сердце Квакса живо, король получает лишь четверть урона и лечится 6 "
                "в начале хода врагов. Разбейте сердце — трон треснет.",
        "short": "пока живо Сердце, король получает четверть урона",
        "setup": "_kvaks_setup", "before_damage": "_kvaks_damage", "on_enemy_phase": "_kvaks_heal",
        "on_death": "_kvaks_death", "state": "_kvaks_state",
    },
    "overseer_groh": {
        "name": "Живой щит",
        "text": "Пока жив хотя бы один раб-смертник, Грох не получает урон — удар принимает раб. "
                "Рабы взрываются при смерти: используйте их против надсмотрщика.",
        "short": "рабы принимают удар за Гроха и взрываются",
        "setup": "_groh_setup", "on_enemy_phase": "_groh_phase", "before_damage": "_groh_damage",
        "state": "_groh_state",
    },
    "crucible_titan": {
        "name": "Раскалённая броня",
        "text": "Пока титан стоит в огне, он получает вдвое меньше урона. Остудите его водой "
                "или столкните с огня — тогда урон полный.",
        "short": "в огне получает вдвое меньше урона; остуди или сдвинь",
        "setup": "_titan_setup", "on_player_turn": "_titan_turn", "before_damage": "_titan_damage",
        "state": "_titan_state",
    },
    "forge_lord": {
        "name": "Клеймо Владыки",
        "text": "В конце каждого хода ставит клеймо. На третьем — Переплавка: 15 урона герою "
                "и 15 HP Владыке. Защитная карта снимает одно клеймо.",
        "short": "клеймо: 3-е — 15 урона/15 HP Владыке; защита снимает",
        "setup": "_forge_setup", "on_player_end": "_forge_end", "on_card_played": "_forge_card",
        "on_death": "_forge_death", "state": "_forge_state",
    },
    # Испытания Рощи: три стража проверяют разные оси сборки.
    "trial_clock": {
        "name": "Песочные часы",
        "text": "Каждая сыгранная карта и конец хода тратят песчинки. Когда песчинки кончатся — "
                "«Бой часов»: 12 урона и сброс до 8. Во второй фазе максимум 10, конец хода тратит 2, "
                "а «Бой часов» наносит 14 урона.",
        "short": "карта −1, конец хода −1; 0 — Бой часов",
        "setup": "_clock_setup", "on_phase": "_clock_phase",
        "on_card_played": "_clock_card", "on_player_end": "_clock_end", "state": "_clock_state",
    },
    "trial_heart": {
        "name": "Якоря",
        "text": "Пока живы корни-якоря, Сердце получает лишь четверть урона. Уничтожь все корни — "
                "Сердце оглушается и получает полный урон до начала следующего хода, затем корни "
                "отрастают снова.",
        "short": "корни-якоря прикрывают Сердце; сбей все — откроется окно",
        "setup": "_heart_setup", "before_damage": "_heart_damage",
        "on_player_turn": "_heart_turn", "on_other_death": "_heart_root_death",
        "on_death": "_heart_death", "state": "_heart_state",
    },
    "trial_endless": {
        "name": "Вечность",
        "text": "Испытание длится 12 ходов. Страж не падает от одного удара, а его удары постепенно "
                "крепнут. Результат — урон, нанесённый Стражу.",
        "short": "12 ходов; счёт — нанесённый урон",
        "setup": "_endless_setup", "before_damage": "_endless_damage",
        "on_player_end": "_endless_end", "state": "_endless_state",
    },
}


def rule_for(u):
    return RULES.get(getattr(u, "eid", None)) or getattr(u, "rule_rule", None)


def bosses(b):
    return [u for u in b.foes() if rule_for(u)]


def living(b, eid):
    return [u for u in b.foes() if u.eid == eid]


def spawn(b, edef, cell, eid):
    """Поставить врага в клетку. edef — словарь врага, eid — метка (не обязана быть в data)."""
    d = dict(edef)
    v = b.c._spawn(ENEMY, d["sprite"], b.gd.enemies[d["sprite"]], cell)
    b._setup(v, d, eid=eid)
    b.choose_intent(v)
    b.fx("portal", cell=cell)
    return v


def free_near(b, cell, r=2):
    spots = [p for p in b.c.grid.in_radius(cell, r) if b.free(p)]
    b.rng.shuffle(spots)
    return spots


def setup(b):
    b.boss_rule_name = ""
    b.boss_rule_short = ""
    b.boss_rule_state = ""
    b.boss_rule_data = {}
    for u in list(b.foes()):
        rule = rule_for(u)
        if not rule:
            continue
        u.edef["boss_rule_name"] = rule["name"]
        u.edef["boss_rule_text"] = rule["text"]
        u.edef["boss_rule_short"] = rule.get("short", rule["text"])
        if b.boss_rule_name:
            b.boss_rule_name += " · "
            b.boss_rule_short += " · "
        b.boss_rule_name += rule["name"]
        b.boss_rule_short += rule.get("short", rule["text"])
        if fn := rule.get("setup"):
            globals()[fn](b, u)
    refresh(b)


def on_player_turn(b):
    for u in list(bosses(b)):
        if fn := rule_for(u).get("on_player_turn"):
            globals()[fn](b, u)
    refresh(b)


def on_player_end(b):
    for u in list(bosses(b)):
        if fn := rule_for(u).get("on_player_end"):
            globals()[fn](b, u)
    refresh(b)


def on_enemy_phase(b):
    for u in list(bosses(b)):
        if fn := rule_for(u).get("on_enemy_phase"):
            globals()[fn](b, u)
    refresh(b)


def on_phase(b, u, phase):
    rule = rule_for(u)
    if rule and (fn := rule.get("on_phase")):
        globals()[fn](b, u, phase)
    refresh(b)


def on_death(b, u, src=None):
    rule = rule_for(u)
    if not rule:
        owner = getattr(u, "twin_partner", None)          # половина короля наследует правило владельца
        rule = rule_for(owner) if owner is not None else None
    if rule and (fn := rule.get("on_death")):
        globals()[fn](b, u, src)
    for boss in list(b.foes()):
        if boss is u:
            continue
        other = rule_for(boss)
        if other and (fn := other.get("on_other_death")):
            globals()[fn](b, boss, u, src)
    refresh(b)


def before_damage(b, u, v, src, kind):
    rule = rule_for(u)
    if rule and (fn := rule.get("before_damage")):
        v = globals()[fn](b, u, v, src, kind)
    refresh(b)
    return v


def on_card_played(b, card, mode):
    for u in list(bosses(b)):
        if fn := rule_for(u).get("on_card_played"):
            globals()[fn](b, u, card, mode)
    refresh(b)


def refresh(b):
    states = []
    seen = set()
    for u in bosses(b):
        rule = rule_for(u)
        if id(rule) in seen:
            continue
        seen.add(id(rule))
        if fn := rule.get("state"):
            text = globals()[fn](b, u)
            if text:
                states.append(f"{rule['name']}: {text}")
    b.boss_rule_state = " · ".join(states)


# ---------- Король слизней: деление ----------

def _slime_setup(b, u):
    u.split_done = False
    b.boss_rule_data.setdefault("slime_revives", 2)


def _slime_phase(b, u, phase):
    if getattr(u, "split_done", False):
        return
    u.split_done = True
    base = dict(u.edef)
    cycle = (base.get("phases") or [{}])[-1].get("cycle") or base.get("cycle")
    d = dict(base, name="Вторая половина", phases=[], cycle=cycle, hp=40,
             about="Вторая половина Короля слизней. Убейте обе в один ход.")
    d.pop("rule", None)
    spots = free_near(b, u.cell, 2)
    if not spots:
        return
    v = spawn(b, d, spots[0], "slime_twin")
    v.max_hp = max(1, int(u.max_hp * 0.4))
    v.hp = v.max_hp
    v.twin = True
    v.split_done = True
    v.twin_partner = u
    v.rule_rule = rule_for(u)
    u.twin = True
    u.twin_partner = v
    b.say("Король слизней распадается на две половины!", (190, 230, 140))


def _slime_death(b, dead, src):
    if not getattr(dead, "twin", False):
        return
    other = getattr(dead, "twin_partner", None)
    if other is not None and other.alive:
        other.pending_twin = dead
        b.say("Половина пала — вторая начнёт собирать её в начале следующего хода", (200, 230, 140))
    else:
        b.boss_rule_data["slime_revives"] = 0


def _slime_turn(b, u):
    if b.boss_rule_data.get("slime_revives", 0) <= 0:
        return
    for alive in list(b.foes()):
        dead = getattr(alive, "pending_twin", None)
        if dead is None:
            continue
        alive.pending_twin = None
        cell = dead.cell if b.free(dead.cell) else next(iter(free_near(b, alive.cell, 2)), None)
        if cell is None:
            continue
        b.boss_rule_data["slime_revives"] -= 1
        base = dead.edef or alive.edef
        d = dict(base, name="Возрождённая половина", phases=[])
        if base.get("phases"):
            d["cycle"] = (base["phases"][-1].get("cycle") or base.get("cycle"))
        d.pop("rule", None)
        v = spawn(b, d, cell, "slime_twin")
        v.max_hp = max(1, int(alive.max_hp * 0.35))
        v.hp = v.max_hp
        v.twin = True
        v.split_done = True
        v.twin_partner = alive
        v.rule_rule = rule_for(alive) or RULES["slime_king"]
        alive.twin_partner = v
        b.say("Вторая половина собирается снова — добейте её!", (200, 230, 140))


def _slime_state(b, u):
    if not getattr(u, "split_done", False):
        return "раскол на 50% HP"
    if any(getattr(x, "pending_twin", None) for x in b.foes()):
        return "добейте вторую половину!"
    alive = [x for x in b.foes() if getattr(x, "twin", False)]
    if len(alive) >= 2:
        return "две половины"
    return "одна половина"


# ---------- Королева жаб: указ ----------

def _queen_setup(b, u):
    b.boss_rule_data["decree"] = set()
    b.boss_rule_data["decree_owner"] = u


def _queen_turn(b, u):
    if getattr(b, "opposition", None) and b.turn % 2 == 0:
        b.boss_rule_data["decree"].clear()
        return
    types = sorted({c.d.get("type") for c in b.run.deck
                    if c.d.get("type") in ("attack", "skill", "power")})
    if not types:
        return
    count = 2 if u.phase >= 1 else 1
    count = min(count, max(0, len(types) - 1))            # оставить хотя бы один тип, иначе указ = блокировка
    if count <= 0:
        b.boss_rule_data["decree"] = set()
        return
    b.boss_rule_data["decree"] = set(b.rng.sample(types, count))
    names = ", ".join(TYPE_NAMES.get(t, t) for t in sorted(b.boss_rule_data["decree"]))
    b.say(f"{u.name}: указ — не играть {names}", (210, 180, 240))


def _queen_card(b, u, card, mode):
    if mode != "main" or not u.alive:
        return
    if card.d.get("type") not in b.boss_rule_data.get("decree", ()):
        return
    if getattr(b, "opposition", None):
        b.boss_rule_data["decree"].clear()
    u.shield += 8
    b.c.emit("shield", unit=u, amount=8)
    heal = min(5, u.max_hp - u.hp)
    if heal:
        u.hp += heal
        b.c.emit("heal", unit=u, amount=heal)
    b.say(f"{u.name}: указ нарушен — щит 8 и +5 HP", (210, 180, 240))


def _queen_death(b, u, src):
    b.boss_rule_data["decree"] = set()


def _queen_state(b, u):
    decree = b.boss_rule_data.get("decree") or set()
    if not decree:
        return "двор ждёт"
    return "не играть " + ", ".join(TYPE_NAMES.get(t, t) for t in sorted(decree))


# ---------- Квакс: сердце ----------

def _kvaks_setup(b, u):
    hearts = living(b, "kvaks_heart")
    if hearts:
        u.heart = hearts[0]
        return
    spots = [p for p in b.c.grid.in_radius(u.cell, 4) if b.free(p) and cheb(p, b.hero.cell) >= 3]
    if not spots:
        spots = [p for p in b.c.grid.in_radius(u.cell, 6) if b.free(p)]
    if not spots:
        return
    spot = b.rng.choice(spots)
    u.heart = spawn(b, dict(HEART), spot, "kvaks_heart")


def _kvaks_damage(b, u, v, src, kind):
    heart = getattr(u, "heart", None)
    if heart is not None and heart.alive and kind not in ("hp_cost", "redirect"):
        if b.boss_rule_data.get("kvaks_msg") != b.turn:
            b.boss_rule_data["kvaks_msg"] = b.turn
            b.say("Сердце Квакса принимает удар: король получает лишь четверть", (200, 230, 140))
        return max(1, int(v * 0.25))
    return v


def _kvaks_heal(b, u):
    heart = getattr(u, "heart", None)
    if heart is not None and heart.alive and u.alive and u.hp < u.max_hp:
        heal = min(6, u.max_hp - u.hp)
        u.hp += heal
        b.c.emit("heal", unit=u, amount=heal)
        b.say("Сердце Квакса пульсирует: король восстанавливает 6 HP", (200, 230, 140))


def _kvaks_death(b, u, src):
    heart = getattr(u, "heart", None)
    if heart is not None and heart is not u and heart.alive:
        b.die(heart, u)


def _kvaks_state(b, u):
    heart = getattr(u, "heart", None)
    if heart is not None and heart.alive:
        return f"сердце {heart.hp}/{heart.max_hp}"
    return "сердце разбито — урон полный"


# ---------- Грох: живой щит ----------

def _groh_setup(b, u):
    if not living(b, "chain_slave"):
        _groh_spawn(b, u, 2)


def _groh_spawn(b, u, n):
    spots = free_near(b, u.cell, 2)
    for i in range(min(n, len(spots))):
        v = spawn(b, dict(SLAVE), spots[i], "chain_slave")
        v.shield_owner = u


def _groh_phase(b, u):
    reinforce = u.edef.get("shield_reinforce")
    if reinforce and (u.intent or {}).get("kind") != reinforce:
        return
    if u.alive and not living(b, "chain_slave"):
        _groh_spawn(b, u, 1 if reinforce else 2)
        b.say("Грох зовёт новых смертников", (230, 180, 140))


def _groh_damage(b, u, v, src, kind):
    if kind in ("burn", "poison", "bleed", "hp_cost", "blast", "share", "redirect"):
        return v
    slaves = living(b, "chain_slave")
    if not slaves:
        return v
    slave = min(slaves, key=lambda s: (cheb(s.cell, u.cell), s.hp))
    b.say(f"{slave.name} принимает удар за Гроха", (230, 180, 140))
    b.hurt(slave, v, src, "redirect")
    return 0


def _groh_state(b, u):
    n = len(living(b, "chain_slave"))
    return f"рабов {n}" if n else "щит пал"


# ---------- Литейный титан: раскалённая броня ----------

def _titan_setup(b, u):
    u.fireproof = True


def _titan_turn(b, u):
    if not u.alive:
        return
    cell = b.c.grid.get(u.cell)
    if cell is not None and cell.hazard != "fire":
        b.set_surface(u.cell, "fire")
        b.say("Титан раскаляется: под ним вспыхивает огонь", (255, 170, 90))


def _titan_damage(b, u, v, src, kind):
    if kind in ("burn", "poison", "bleed", "hp_cost"):
        return v
    cell = b.c.grid.get(u.cell)
    hot = cell is not None and cell.hazard == "fire" and not (u.ds.get("wet") or u.ds.get("frost"))
    if hot:
        if b.boss_rule_data.get("titan_msg") != b.turn:
            b.boss_rule_data["titan_msg"] = b.turn
            b.say("Раскалённая броня: урон вдвое меньше — остудите или сдвиньте титана", (255, 170, 90))
        return max(1, v // 2)
    return v


def _titan_state(b, u):
    cell = b.c.grid.get(u.cell)
    hot = cell is not None and cell.hazard == "fire" and not (u.ds.get("wet") or u.ds.get("frost"))
    return "раскалён, урон −50%" if hot else "остыл"


# ---------- Владыка кузни: клеймо ----------

def _forge_setup(b, u):
    b.hero.ds["brand"] = 0


def _forge_end(b, u):
    if not u.alive:
        return
    brand = b.hero.ds.get("brand", 0) + 1
    if brand >= 3:
        b.say("Переплавка! Клеймо Владыки вспыхивает", (255, 140, 90))
        b.hurt(b.hero, 15, u, "brand")
        heal = min(15, u.max_hp - u.hp)
        if heal and u.alive:
            u.hp += heal
            b.c.emit("heal", unit=u, amount=heal)
        brand = 0
    b.hero.ds["brand"] = brand


def _forge_card(b, u, card, mode):
    if mode != "main":
        return
    defense = card.d.get("type") == "skill" or any(
        o.get("op") == "block" for o in card.d["main"].get("do", []))
    if defense and b.hero.ds.get("brand", 0):
        b.hero.ds["brand"] -= 1
        b.say("Защита остужает клеймо Владыки", (190, 220, 255))


def _forge_death(b, u, src):
    b.hero.ds["brand"] = 0


def _forge_state(b, u):
    return f"клеймо {b.hero.ds.get('brand', 0)}/3"


# ---------- Испытания Рощи: Часовой ----------

def _clock_setup(b, u):
    u.clock_max = 15
    b.boss_rule_data["clock"] = 15


def _clock_phase(b, u, phase):
    if u.phase >= 1:
        u.clock_max = 10
        b.boss_rule_data["clock"] = min(int(b.boss_rule_data.get("clock", 10)), 10)
        b.say("Часовой переводит стрелки: песочные часы идут быстрее", (255, 190, 120))


def _clock_bell(b, u):
    b.say("Бой часов!", (255, 120, 100))
    b.fx("react", unit=u, what="flare")
    b.hurt(b.hero, 14 if u.phase >= 1 else 12, u, "spell")


def _clock_tick(b, u, n=1):
    if not u.alive:
        return
    clock = int(b.boss_rule_data.get("clock", getattr(u, "clock_max", 15))) - int(n)
    if clock <= 0:
        _clock_bell(b, u)
        clock = 8
    b.boss_rule_data["clock"] = clock


def _clock_card(b, u, card, mode):
    _clock_tick(b, u, 1)


def _clock_end(b, u):
    _clock_tick(b, u, 2 if u.phase >= 1 else 1)


def _clock_state(b, u):
    return f"песчинок {max(0, int(b.boss_rule_data.get('clock', 0)))}/{getattr(u, 'clock_max', 15)}"


# ---------- Испытания Рощи: Сердце с якорями ----------

def _heart_roots(b):
    return [x for x in b.foes() if getattr(x, "eid", None) == "trial_root"]


def _heart_spawn_roots(b, u, n=3):
    edef = b.edefs.get("trial_root") if getattr(b, "edefs", None) else None
    if not edef:
        return
    spots = [p for p in free_near(b, u.cell, 3) if cheb(p, b.hero.cell) >= 2]
    if len(spots) < n:
        spots += [p for p in free_near(b, u.cell, 4)
                  if cheb(p, b.hero.cell) >= 2 and p not in spots]
    for p in spots[:n]:
        spawn(b, dict(edef), p, "trial_root")


def _heart_setup(b, u):
    b.boss_rule_data["heart_open"] = False
    _heart_spawn_roots(b, u, 3)


def _heart_damage(b, u, v, src, kind):
    if kind in ("hp_cost", "redirect"):
        return v
    if _heart_roots(b):
        if b.boss_rule_data.get("heart_msg") != b.turn:
            b.boss_rule_data["heart_msg"] = b.turn
            b.say("Корни-якоря принимают удар: Сердце получает лишь четверть", (190, 230, 160))
        return max(1, int(v * 0.25))
    return v


def _heart_root_death(b, u, dead, src=None):
    if getattr(dead, "eid", None) != "trial_root" or not u.alive:
        return
    if _heart_roots(b):
        return
    b.boss_rule_data["heart_open"] = True
    if not getattr(u, "ds", {}).get("stun"):
        u.ds["stun"] = True
        b.say("Все корни пали — Сердце открыто и оглушено!", (200, 240, 170))
        b.fx("status", unit=u, el="stun")


def _heart_turn(b, u):
    if not u.alive:
        return
    if not _heart_roots(b) and b.boss_rule_data.get("heart_open"):
        b.boss_rule_data["heart_open"] = False
        _heart_spawn_roots(b, u, 3)
        b.say("Корни снова смыкаются вокруг Сердца", (190, 230, 160))


def _heart_death(b, u, src=None):
    for root in list(_heart_roots(b)):
        root.hp = 0
        root.alive = False
        b.c.emit("death", unit=root, expire=False, rises=False)


def _heart_state(b, u):
    roots = _heart_roots(b)
    if roots:
        return f"корней {len(roots)}/3 · урон −75%"
    return "корни пали — окно открыто"


# ---------- Испытания Рощи: Бесконечный страж ----------

def _endless_setup(b, u):
    b.boss_rule_data["endless_limit"] = 12
    b.boss_rule_data["endless_done"] = False


def _endless_damage(b, u, v, src, kind):
    return v


def _endless_end(b, u):
    if not u.alive or b.boss_rule_data.get("endless_done"):
        return
    limit = int(b.boss_rule_data.get("endless_limit", 12))
    if b.turn >= limit:
        b.boss_rule_data["endless_done"] = True
        b.say("Двенадцать ходов пройдено — испытание завершено", (200, 240, 170))
        b.result = "victory"
    elif b.turn % 2 == 0:
        u.ds["strength"] += 1
        b.say("Бесконечный страж крепнет: +1 силы", (255, 190, 140))
        b._icons(u)


def _endless_state(b, u):
    limit = int(b.boss_rule_data.get("endless_limit", 12))
    damage = max(0, u.max_hp - u.hp)
    return f"урон {damage} · ход {min(b.turn, limit)}/{limit}"
