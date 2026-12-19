"""Модификаторы одного заклинания. Затраты общие для всех целей."""
from .pyro_cards import op
from .pyro_hand import EMBER, DRAFT, ASH, summon, ascend
from . import pyro_seals


SPEND = {"gp_ram": 15, "gp_shell": 18, "gp_shards": 20, "gp_hammer": 30}
SUMMON = {
    "gp_ember": (EMBER,), "gp_call_draft": (DRAFT,), "gp_ash": (ASH,),
    "gp_twins": (EMBER, EMBER), "gp_gust": (DRAFT, DRAFT), "gp_cinders": (ASH, ASH),
    "gp_triad": (EMBER, DRAFT, ASH), "gp_rebirth": (EMBER, DRAFT, ASH),
}


def prepare(b, c, hand):
    """Единожды за розыгрыш, в том числе по пустой области."""
    key = c.cid
    if key in SPEND:
        b.hero.shield -= min(hand.shield, SPEND[key], b.hero.shield)
    victims = ()
    if key == "gp_eclipse":
        victims = hand.expensive
    elif key in ("gp_eat", "gp_cup", "gp_ancestors"):
        victims = hand.spirits[:1]
    for victim in victims:
        if victim in b.hand:
            b.hand.remove(victim)
            yield from b.exhaust_card(victim)
    if key == "gp_rebirth":
        ascend(b)
    for cid in SUMMON.get(key, ()):
        summon(b, cid)
    if key == "gp_brother":
        if hand.spirits:
            youngest = hand.spirits[-1]
            summon(b, youngest.cid, youngest.rank)
        else:
            summon(b, EMBER, 2)
    if key in ("gp_wood", "gp_bark"):
        b.create_alloy("gp_core" if key == "gp_wood" else "gp_plate")


def modifiers(b, c, h, target=None):
    """Возвращает прибавки к числам, эффекты до удара, после него и один раз герою."""
    key, first = c.cid, h.played == 0
    hot = h.heat >= c.d["main"].get("threshold", 99)
    spent = min(h.shield, SPEND.get(key, 0))
    amount = {
        "gp_weight": h.weight, "gp_rockfall": h.weight, "gp_cavein": h.weight,
        "gp_top": 2 * h.top, "gp_second": 2 * h.second, "gp_triple": 3 * h.weight,
        "gp_eclipse": 2 * h.weight, "gp_half": min(12, h.shield // 2),
        "gp_ram": spent, "gp_shell": spent, "gp_shards": spent // 2, "gp_hammer": spent * 2,
        "gp_reflect": min(20, getattr(target, "shield", 0)),
        "gp_ray": 6 * first, "gp_last": 10 * (h.played == 1), "gp_end_single": 12 * first,
        "gp_end_all": 6 * first, "gp_end_area": 8 * first, "gp_noon": h.weight * first,
        "gp_eat": 7 * h.rank, "gp_ancestors": 4 * h.rank, "gp_ifrit": 6 * h.rank,
        "gp_flock": min(18, 3 * sum(spirit.rank for spirit in h.spirits)),
        "gp_gold": h.weight * hot, "gp_giant": min(16, h.shield // 2) * hot,
        "gp_dawn": 12 * hot, "gp_obelisk": min(36, 6 * h.spent),
    }.get(key, 0)
    shield = {
        "gp_wall_weight": h.weight, "gp_equal": 8 * h.equal, "gp_top_guard": 2 * h.top,
        "gp_first_guard": 3 * first, "gp_guard_cleanse": h.weight, "gp_silence": 4 * first,
        "gp_clock": h.weight * first, "gp_cup": 6 * h.rank, "gp_roost": 4 * len(h.kinds),
        "gp_soot": min(20, 4 * h.spent),
    }.get(key, 0)
    pierce = ((key in ("gp_lava", "gp_dawn") and hot) or (key == "gp_end_single" and first)
              or (key == "gp_ifrit" and h.rank >= 3))
    before, after, once = [], [], []
    if key == "gp_anchor" and h.weight >= 7:
        after.append(op("root", 1))
    elif key == "gp_trade" and h.weight >= 8:
        once.append(op("block", 6))
    elif key == "gp_guard_cleanse" and h.weight >= 9:
        once.append(op("reduce_burn", 2))
    elif key == "gp_silence" and first:
        once.append(op("draw", 1))
    elif key == "gp_flare" and first:
        before.append(op("vulnerable", 2))
    elif key == "gp_breeze" and first:
        after.append(op("push", 2))
    elif (key == "gp_sunrise" and first) or (key == "gp_due" and h.waiting):
        once.append(op("next_heat", 3))
    elif key == "gp_bell" and first:
        after.append(op("weak", 1))
    elif key == "gp_last" and h.played == 1:
        once.append(op("block", 6))
    elif key == "gp_clock" and first:
        once.append(op("strength", 1))
    elif key == "gp_lock" and target and any(target.cell in r.cells for r in b.rituals):
        after.append(op("root", 1))
    elif key == "gp_scorch" and hot:
        after.append(op("burn", 4))
    elif key == "gp_vapour" and hot:
        once.append(op("draw", 2))
    elif key == "gp_hot_fort" and hot:
        once.append(op("fort", 1))
    elif key == "gp_preacher" and hot:
        after.append(op("weak", 2))
    for effect, n in pyro_seals.bonuses(b, c, h).items():
        if effect == "power":
            amount += n
        elif effect == "pierce":
            pierce = True
        elif effect in ("guard", "fort", "thorns"):
            once.append(op("block" if effect == "guard" else effect, n))
        else:
            after.append(op("vulnerable" if effect == "vuln" else effect, n))
    return amount, shield, pierce, before, after, once
