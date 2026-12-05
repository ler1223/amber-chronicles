"""Сохранение забега «Спуска»: забег пишется сам, когда герой возвращается на карту этажа (после боя и наград,
костра, торговца, сундука, мастерской), и стирается, когда забег кончился. Продолжить — с выбора героя.

Файл — save/descent_run.json (рядом с настройками). Бой в процессе не сохраняется: продолжение — с карты этажа.
"""
import json
import os
import random

from . import model as M

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "save", "descent_run.json")
VERSION = 2


def card_to(c):
    d = {"cid": c.cid, "picks": list(c.picks), "uses": c.uses,
         "insight_ready": bool(c.ready), "insight_misses": c.insight_misses, "uid": c.uid}
    if getattr(c, "_offer", None) is not None:
        d["offer"] = list(c._offer)
    if c.alt_up is not None:
        d["alt_up"] = c.alt_up
    if c.divine:
        d["divine"] = c.divine.get("id")
    if c.added_tags:
        d["added_tags"] = list(c.added_tags)
    if getattr(c, "relic_key", None):
        d["relic_key"] = c.relic_key
    if c.party_owner is not None:
        d["party_owner"] = c.party_owner
    return d


def card_from(d, defs, gods):
    c = M.Card(d["cid"], defs, uses=d.get("uses", 0), picks=d.get("picks", []),
               insight_ready=d.get("insight_ready", False), insight_misses=d.get("insight_misses", 0),
               uid=d.get("uid"), added_tags=d.get("added_tags", ()), party_owner=d.get("party_owner"))
    if d.get("offer") is not None:
        c._offer = list(d["offer"])
    if d.get("alt_up") is not None:
        c.alt_up = d["alt_up"]
    if d.get("divine") and d["divine"] in gods:
        c.divine = gods[d["divine"]]
    if d.get("relic_key"):
        c.relic_key = d["relic_key"]
    return c


def run_to(run, node=None):
    """Забег → словарь для JSON."""
    from .party import PartyRun

    if isinstance(run, PartyRun):
        return {"version": VERSION, "mode": "party", "heroes": run.hero_ids, "hp": run.hp_by_hero,
                "fight": run.fight, "camp": run.at_camp, "seed": run.seed,
                "deck": [card_to(c) for c in run.deck]}
    base = run.data["cards"]["cards"]
    album = getattr(run, "album", None) or run.deck
    if not getattr(run, "uses_blisters", False):
        album = run.deck
    extra = {c.cid: run.defs[c.cid] for c in album + run.deck if c.cid not in base and c.cid in run.defs}
    st = run.rng.getstate()
    fl = run.floor
    return {
        "version": VERSION,
        "hero": run.hero_id, "variant": run.variant, "difficulty": getattr(run, "difficulty", "easy"),
        "hp": run.hp, "max_hp": run.max_hp, "gold": run.gold, "depth": run.depth, "fight": run.fight,
        "route": [ch.get("id") or ch.get("name") for ch in run.chapters],
        "kills": run.kills, "remove_price": run.remove_price,
        "deck": [card_to(c) for c in run.deck], "album": [card_to(c) for c in album],
        "blisters": list(getattr(run, "blisters", [])),
        "deck_presets": {str(k): list(v) for k, v in getattr(run, "deck_presets", {}).items()},
        "new_cards": sorted(getattr(run, "new_cards", set())), "defs": extra,
        "relics": [r["id"] for r in run.relics],
        "relic_state": getattr(run, "relic_state", {}),
        "god_xp": run.god_xp, "god_picks": {g: [list(p) for p in v] for g, v in run.god_picks.items()},
        "god_pending": [list(p) for p in run.god_pending],
        "rng": [st[0], list(st[1]), st[2]],
        "floor": {"depth": fl.depth, "nodes": fl.nodes, "node": fl.node, "path": fl.path} if fl else None,
        "node": node,
    }


def run_from(data, d):
    """Словарь → забег (данные игры — нынешние: правки карт и врагов подхватываются)."""
    if d.get("mode") == "party":
        from .party import PartyRun, ROUTE, STARTERS

        run = PartyRun(data, d["heroes"], seed=0)
        run.seed = d["seed"]
        run.fight = d["fight"]
        run.at_camp = d["camp"]
        if not isinstance(run.seed, int) or not isinstance(run.at_camp, bool) or not 0 <= run.fight < len(ROUTE):
            raise ValueError("Некорректный этап забега отряда")
        if run.at_camp and run.fight == 0:
            raise ValueError("Первый этап отряда — бой")
        run.hp_by_hero = {hid: d["hp"][hid] for hid in run.hero_ids}
        if (not any(run.hp_by_hero.values())
                or any(not isinstance(hp, int) or not 0 <= hp <= run.hero_defs[hid]["hp"]
                       for hid, hp in run.hp_by_hero.items())):
            raise ValueError("Некорректное здоровье отряда")
        expected = [(hid, cid) for hid in run.hero_ids for cid in STARTERS[hid]]
        deck = d["deck"]
        if not isinstance(deck, list) or any(not isinstance(c, dict) for c in deck):
            raise ValueError("Некорректная колода отряда")
        if [(c.get("party_owner"), c.get("cid")) for c in deck] != expected:
            raise ValueError("Некорректная колода отряда")
        run.deck = [card_from(c, run.defs, {}) for c in deck]
        if len({c.uid for c in run.deck}) != len(run.deck):
            raise ValueError("Повторяющиеся экземпляры карт в сохранении отряда")
        return run

    from .floor import Floor
    run = M.Run.__new__(M.Run)
    run.data = data
    run.rng = random.Random()
    r = d["rng"]
    run.rng.setstate((r[0], tuple(r[1]), r[2]))
    run.defs = dict(data["cards"]["cards"])
    run.defs.update(d.get("defs", {}))
    run.difficulty = d.get("difficulty", "easy")
    chapters = data["enemies"].get("chapters") or []
    by_id = {ch.get("id") or ch.get("name"): ch for ch in chapters}
    saved = [by_id[i] for i in d.get("route", []) if i in by_id]
    run.route = saved or chapters[:2]        # старые сохранения шли по болоту и кузням
    run.boss_rush = False
    h = data["heroes"]["heroes"][d["hero"]]
    run.hero_id, run.hero, run.hero_name, run.sprite = d["hero"], h, h["name"], h["sprite"]
    run.variant = d.get("variant")
    run.max_hp, run.hp = d["max_hp"], d["hp"]
    gods = data["gods"]["gods"]
    album = [card_from(c, run.defs, gods) for c in (d.get("album") or d.get("deck", []))
             if c["cid"] in run.defs]
    by_uid = {c.uid: c for c in album}
    deck = []
    for rec in d.get("deck", []):
        if rec["cid"] not in run.defs:
            continue
        card = by_uid.get(rec.get("uid"))
        if card is None:
            card = card_from(rec, run.defs, gods)
            album.append(card)
            by_uid[card.uid] = card
        deck.append(card)
    run.album = list(album or deck)
    run.deck = deck
    run._mark_heat_payment(run.album)
    run.blisters = [t for t in d.get("blisters", []) if t in M.BLISTER_INFO]
    run.deck_presets = {str(k): list(v) for k, v in d.get("deck_presets", {}).items()}
    run.new_cards = set(d.get("new_cards", []))
    run.normalize_ballista_deck()
    for card in run.deck:
        if card not in run.album:
            run.album.append(card)
    run.fight, run.result = d.get("fight", 0), None
    run.gold, run.depth, run.kills = d["gold"], d["depth"], d.get("kills", 0)
    run.remove_price = d.get("remove_price", data["enemies"]["shop"]["remove_price"])
    run.god_xp = d.get("god_xp", {})
    run.god_picks = {g: [tuple(p) for p in v] for g, v in d.get("god_picks", {}).items()}
    run.god_pending = [tuple(p) for p in d.get("god_pending", [])]
    rel = data["relics"]["relics"]
    run.relics = [dict(rel[i], id=i) for i in d.get("relics", []) if i in rel]
    run.relic_state = dict(d.get("relic_state", {}))
    f = d.get("floor")
    if f:
        fl = Floor.__new__(Floor)
        fl.depth, fl.nodes, fl.node, fl.path = f["depth"], f["nodes"], f["node"], f["path"]
        run.floor = fl
    else:
        run.floor = None
        run.next_floor()
    return run


def save(run, node=None, path=PATH):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = os.fspath(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(run_to(run, node), f, ensure_ascii=False)
    os.replace(tmp, path)                                # не оставить полузаписанный файл


def load(data, path=PATH, *, mode=None):
    """(забег, id узла) или None, если сохранения нет или оно не читается."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict) or d.get("version") != VERSION or d.get("mode") != mode:
            return None
        return run_from(data, d), d.get("node")
    except (OSError, ValueError, KeyError, TypeError):
        return None


def exists(path=PATH):
    return bool(path) and os.path.exists(path)


def current(path=PATH, *, mode=None):
    """Сохранение той же версии (старые забеги после смены формата не предлагаем)."""
    if not path:
        return False
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
            return isinstance(d, dict) and d.get("version") == VERSION and d.get("mode") == mode
    except (OSError, ValueError, TypeError):
        return False


def delete(path=PATH):
    if not path:
        return
    try:
        os.remove(path)
    except OSError:
        pass
