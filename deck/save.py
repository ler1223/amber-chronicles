"""Сохранение забега «Спуска»: забег пишется сам, когда герой возвращается на карту этажа (после боя и наград,
костра, торговца, сундука, мастерской), и стирается, когда забег кончился. Продолжить — с выбора героя.

Файл — save/descent_run.json (рядом с настройками). Бой в процессе не сохраняется: продолжение — с карты этажа.
"""
import json
import os
import random

from . import card_seals
from . import focus as focus_mod
from . import milestones as MS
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
    if getattr(c, "seal", None):
        d["seal"] = c.seal
    if c.added_tags:
        d["added_tags"] = list(c.added_tags)
    if getattr(c, "relic_key", None):
        d["relic_key"] = c.relic_key
    if c.party_owner is not None:
        d["party_owner"] = c.party_owner
    if getattr(c, "party_shared", False):
        d["party_shared"] = True
    return d


def card_from(d, defs, gods):
    c = M.Card(d["cid"], defs, uses=d.get("uses", 0), picks=d.get("picks", []),
               insight_ready=d.get("insight_ready", False), insight_misses=d.get("insight_misses", 0),
               uid=d.get("uid"), added_tags=d.get("added_tags", ()), party_owner=d.get("party_owner"),
               party_shared=d.get("party_shared", False))
    if d.get("offer") is not None:
        c._offer = list(d["offer"])
    if d.get("alt_up") is not None:
        c.alt_up = d["alt_up"]
    if d.get("divine") and d["divine"] in gods:
        c.divine = gods[d["divine"]]
    if d.get("seal"):
        c.seal = d["seal"]
    if d.get("relic_key"):
        c.relic_key = d["relic_key"]
    return c


def run_to(run, node=None):
    """Забег → словарь для JSON."""
    from .party import PartyRun

    if isinstance(run, PartyRun):
        fl = run.floor
        return {
            "version": VERSION, "mode": "party", "heroes": run.hero_ids, "hp": run.hp_by_hero,
            "fight": run.fight, "kills": run.kills, "gold": run.gold, "depth": run.depth,
            "route": [ch.get("id") or ch.get("name") for ch in run.chapters],
            "seed": run.seed, "remove_price": run.remove_price,
            "milestone": getattr(run, "milestone", MS.DEFAULT),
            "focus": getattr(run, "focus", None),
            "deck": [card_to(c) for c in run.deck], "album": [card_to(c) for c in run.album],
            "blisters": list(run.blisters),
            "special_bought": sorted(getattr(run, "special_bought", ())),
            "seals": list(getattr(run, "seals", [])),
            "deck_presets": {str(k): list(v) for k, v in run.deck_presets.items()},
            "new_cards": sorted(run.new_cards),
            "relics": [r["id"] for r in run.relics], "relic_state": run.relic_state,
            "floor": {"depth": fl.depth, "nodes": fl.nodes, "node": fl.node, "path": fl.path} if fl else None,
            "node": node,
        }
    base = run.data["cards"]["cards"]
    album = getattr(run, "album", None) or run.deck
    if not getattr(run, "uses_blisters", False):
        album = run.deck
    extra = {c.cid: run.defs[c.cid] for c in album + run.deck if c.cid not in base and c.cid in run.defs}
    st = run.rng.getstate()
    fl = run.floor
    return {
        "version": VERSION,
        "mode": "endless" if getattr(run, "endless", False) else None,
        "hero": run.hero_id, "variant": run.variant, "difficulty": getattr(run, "difficulty", "easy"),
        "milestone": getattr(run, "milestone", MS.DEFAULT),
        "focus": getattr(run, "focus", None),
        "prologue": bool(getattr(run, "prologue", False)),
        "endless": bool(getattr(run, "endless", False)),
        "replace_mode": bool(getattr(run, "replace_mode", False)),
        "deck_slots": getattr(run, "deck_slots", None),
        "endless_distance": getattr(run, "endless_distance", 0),
        "endless_cycle": getattr(run, "endless_cycle", 0),
        "fusion_seq": getattr(run, "fusion_seq", 0),
        "stats": run.stats.state() if getattr(run, "stats", None) else None,
        "hp": run.hp, "max_hp": run.max_hp, "gold": run.gold, "depth": run.depth, "fight": run.fight,
        "route": [ch.get("id") or ch.get("name") for ch in run.chapters],
        "kills": run.kills, "remove_price": run.remove_price,
        "deck": [card_to(c) for c in run.deck], "album": [card_to(c) for c in album],
        "blisters": list(getattr(run, "blisters", [])),
        "special_bought": sorted(getattr(run, "special_bought", ())),
        "seals": list(getattr(run, "seals", [])),
        "deck_presets": {str(k): list(v) for k, v in getattr(run, "deck_presets", {}).items()},
        "new_cards": sorted(getattr(run, "new_cards", set())), "defs": extra,
        "relics": [r["id"] for r in run.relics],
        "relic_state": getattr(run, "relic_state", {}),
        "god_xp": run.god_xp, "god_picks": {g: [list(p) for p in v] for g, v in run.god_picks.items()},
        "god_pending": [list(p) for p in run.god_pending],
        "rng": [st[0], list(st[1]), st[2]],
        "floor": (fl.state() if getattr(run, "endless", False) and hasattr(fl, "state")
                  else {"depth": fl.depth, "nodes": fl.nodes, "node": fl.node, "path": fl.path}) if fl else None,
        "node": node,
    }


def run_from(data, d):
    """Словарь → забег (данные игры — нынешние: правки карт и врагов подхватываются)."""
    if d.get("mode") == "party":
        from .floor import Floor
        from .party import PartyRun, STARTERS

        hero_ids = d.get("heroes")
        if not isinstance(hero_ids, list) or len(hero_ids) != 2 or len(set(hero_ids)) != 2 \
                or any(hid not in STARTERS for hid in hero_ids):
            raise ValueError("Некорректный состав отряда")
        run = PartyRun(data, hero_ids, seed=0)
        run.prologue = False
        run.milestone = MS.DEFAULT
        run.focus = None
        run.seed = d["seed"]
        run.fight = d["fight"]
        run.kills = d.get("kills", 0)
        run.gold = d["gold"]
        run.depth = d["depth"]
        run.remove_price = d.get("remove_price", data["enemies"]["shop"]["remove_price"])
        if not isinstance(run.seed, int) or not isinstance(run.fight, int) or run.fight < 0:
            raise ValueError("Некорректный этап забега отряда")
        if not isinstance(run.gold, int) or not isinstance(run.depth, int) or run.depth < 1:
            raise ValueError("Некорректное состояние забега отряда")
        chapters = data["enemies"].get("chapters") or []
        by_id = {ch.get("id") or ch.get("name"): ch for ch in chapters}
        route = [by_id[i] for i in d.get("route", []) if i in by_id]
        if not route:
            raise ValueError("Некорректный маршрут отряда")
        run.route = route
        hp = d.get("hp")
        if not isinstance(hp, dict):
            raise ValueError("Некорректное здоровье отряда")
        run.hp_by_hero = {}
        for hid in run.hero_ids:
            value = hp.get(hid)
            if not isinstance(value, int) or not 0 <= value <= run.hero_defs[hid]["hp"]:
                raise ValueError("Некорректное здоровье отряда")
            run.hp_by_hero[hid] = value
        if not any(run.hp_by_hero.values()):
            raise ValueError("Отряд не может продолжаться без живых героев")
        base = data["cards"]["cards"]
        gods = data["gods"]["gods"]
        album = []
        for rec in d.get("album", d.get("deck", [])):
            if not isinstance(rec, dict):
                raise ValueError("Некорректная карта альбома отряда")
            if rec.get("cid") not in base:
                continue
            if rec.get("party_owner") not in run.hero_ids and not run.is_neutral(rec["cid"]):
                raise ValueError("Некорректная карта альбома отряда")
            album.append(card_from(rec, base, gods))
        by_uid = {c.uid: c for c in album}
        deck = []
        for rec in d.get("deck", []):
            if not isinstance(rec, dict):
                raise ValueError("Некорректная колода отряда")
            if rec.get("cid") not in base:
                continue
            if rec.get("party_owner") not in run.hero_ids and not run.is_neutral(rec["cid"]):
                raise ValueError("Некорректная колода отряда")
            card = by_uid.get(rec.get("uid"))
            if card is None:
                card = card_from(rec, base, gods)
                album.append(card)
                by_uid[card.uid] = card
            deck.append(card)
        if len(album) != len({c.uid for c in album}) or len(deck) != len({c.uid for c in deck}):
            raise ValueError("Повторяющиеся экземпляры карт в сохранении отряда")
        for card in album:                              # старые сохранения: нейтральные были за героем
            if run.is_neutral(card.cid):
                card.party_owner, card.party_shared = None, True
        if len(deck) < M.MIN_DECK or any(c.uid not in by_uid for c in deck):
            raise ValueError("Некорректная колода отряда")
        seen = set()
        for card in deck:
            if M.deck_limit_reached(card.cid, base, seen):
                raise ValueError("Некорректная колода отряда")
            seen.add(card.cid)
        run.album, run.deck = album, deck
        run.blisters = [t for t in d.get("blisters", []) if t in M.BLISTER_INFO]
        run.special_bought = set(d.get("special_bought", ()))
        run.seals = [s for s in d.get("seals", []) if s in card_seals.SEALS]
        run.deck_presets = {str(k): list(v) for k, v in d.get("deck_presets", {}).items()}
        run.new_cards = set(d.get("new_cards", []))
        rel = data["relics"]["relics"]
        run.relics = [dict(rel[i], id=i) for i in d.get("relics", []) if i in rel]
        run.relic_state = dict(d.get("relic_state", {}))
        f = d.get("floor")
        if not isinstance(f, dict) or not isinstance(f.get("nodes"), dict):
            raise ValueError("Некорректная карта этажа отряда")
        fl = Floor.__new__(Floor)
        fl.depth, fl.nodes, fl.node, fl.path = f["depth"], f["nodes"], f["node"], f["path"]
        if fl.node and fl.node not in fl.nodes:
            raise ValueError("Некорректный узел карты отряда")
        run.floor = fl
        return run

    from .floor import EndlessFloor, Floor
    run = M.Run.__new__(M.Run)
    run.data = data
    run.rng = random.Random()
    r = d["rng"]
    run.rng.setstate((r[0], tuple(r[1]), r[2]))
    run.defs = dict(data["cards"]["cards"])
    run.defs.update(d.get("defs", {}))
    run.endless = bool(d.get("endless", False))
    run.replace_mode = bool(d.get("replace_mode", False))
    run.deck_slots = int(d["deck_slots"]) if run.replace_mode and d.get("deck_slots") else (12 if run.replace_mode else None)
    run.difficulty = d.get("difficulty", "easy")
    run.prologue = bool(d.get("prologue", False))
    run.all_unlocked = bool(d.get("all_unlocked", False)) or run.endless
    run.milestone = MS.clamp(d.get("milestone", MS.DEFAULT))
    run.focus = focus_mod.normalize(d.get("focus"))
    if run.focus and not run.has_unlock("focus"):
        run.focus = None
    chapters = data["enemies"].get("chapters") or []
    by_id = {ch.get("id") or ch.get("name"): ch for ch in chapters}
    saved = [by_id[i] for i in d.get("route", []) if i in by_id]
    run.route = [] if run.endless else (saved or chapters[:2])        # старые сохранения шли по болоту и кузням
    run.endless_distance = int(d.get("endless_distance", 0))
    run.endless_cycle = int(d.get("endless_cycle", 0))
    run.fusion_seq = int(d.get("fusion_seq", 0))
    h = data["heroes"]["heroes"][d["hero"]]
    run.hero_id, run.hero, run.hero_name, run.sprite = d["hero"], h, h["name"], h["sprite"]
    run.variant = d.get("variant")
    run.max_hp, run.hp = d["max_hp"], d["hp"]
    run.stats = None
    if run.endless:
        st = d.get("stats")
        run.stats = M.HeroStats.from_state(st) if isinstance(st, dict) else M.HeroStats(run.max_hp)
        run.stats.max_hp = run.max_hp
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
    run.attach_stats(run.album)
    run._mark_heat_payment(run.album)
    run.blisters = [t for t in d.get("blisters", []) if t in M.BLISTER_INFO]
    run.special_bought = set(d.get("special_bought", ()))
    run.seals = [s for s in d.get("seals", []) if s in card_seals.SEALS]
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
        if run.endless:
            run.floor = EndlessFloor.from_state(data, run.rng, f, replace_mode=run.replace_mode)
        else:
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
            if not isinstance(d, dict) or d.get("version") != VERSION or d.get("mode") != mode:
                return False
            if mode == "party":                       # старый короткий MVP-забег не продолжаем
                return all(key in d for key in ("floor", "route", "gold", "album", "depth"))
            if mode == "endless":
                return bool(d.get("endless")) and bool(d.get("floor"))
            return True
    except (OSError, ValueError, TypeError):
        return False


def delete(path=PATH):
    if not path:
        return
    try:
        os.remove(path)
    except OSError:
        pass
