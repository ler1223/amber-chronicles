import pygame
import pytest

from deck import model as M
from grove.run import Journey
from grove.screens import GroveGame
from grove.table import Opening, Table
from grove.voyage import (
    CARD_PRICES,
    PRICE_COPY,
    PRICE_FUSION,
    Voyage,
)
from tests.test_expedition import ED
from tests.test_grove_ui_clarity import paint


def voyage(tmp_path, hero="elf", name="run.json"):
    j = Journey(tmp_path / name, 11, hero)
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)
    v = Voyage(j)
    v.choose_global(v.s["choices"][0])
    while v.s["packs"]:
        v.collect(0, [])
    v.s["active"] = []
    return j, v


def add(j, v, cid):
    card = M.Card(cid, j.run.defs)
    v.r.album.append(card)
    return card


def click(t, pos):
    t.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))


def picker_cell(t, card):
    picker = t.picker
    for page in range(picker.pages):
        picker.page = page
        picker.relayout(picker.w)
        for entry in picker.cells:
            if entry[3] is card:
                return entry[0]
    raise AssertionError("карта не найдена в окне выбора")


def test_card_shop_offers_buy_and_reroll(tmp_path):
    j, v = voyage(tmp_path)
    v.r.gold = 1000
    v.market()
    offers = v.s["card_shop"]
    assert len(offers) == 3 and len({o["cid"] for o in offers}) == 3
    for offer in offers:
        rarity = v.r.defs[offer["cid"]].get("rarity", 1)
        assert offer["price"] == CARD_PRICES[max(0, min(4, rarity - 1))]
        assert v._regular_def(v.r.defs[offer["cid"]])
    before_album, before_gold, price = len(v.r.album), v.r.gold, offers[0]["price"]
    bought = v.buy_card(0)
    assert bought in v.r.album and len(v.r.album) == before_album + 1
    assert v.r.gold == before_gold - price
    assert v.s["card_shop"][0] is None
    with pytest.raises(ValueError):
        v.buy_card(0)
    v.r.gold = 500
    v.market(True)
    assert v.r.gold == 485 and len(v.s["card_shop"]) == 3
    assert Journey(j.path).voyage["card_shop"] == v.s["card_shop"]


def test_clean_copy_rules_and_flat_price(tmp_path):
    j, v = voyage(tmp_path)
    v.r.gold = 5000
    source = add(j, v, "e_moon_arrow")
    v.s["stock"] = ["heavy"]
    v.install(source, "heavy")
    prop = v.prop(source)
    prop.update(extra=2, rank=5, bought=1, damage=7)
    assert v.copy_price(source) == PRICE_COPY == 200
    before_gold = v.r.gold
    copy = v.copy_card(source)
    assert copy is not source and copy.uid != source.uid and copy.cid == source.cid
    assert v.r.gold == before_gold - PRICE_COPY
    assert not j.slots(copy)
    assert v.prop(copy).get("extra", 0) == 0 and v.prop(copy).get("rank") is None
    assert v.prop(copy).get("damage", 0) == 0
    assert copy.cost == M.Card(source.cid, j.run.defs).cost
    other = add(j, v, "e_full_moon")
    assert v.copy_price(other) == PRICE_COPY == 200

    # Копия слитой карты сохраняет слитое определение, но остаётся чистой.
    host = add(j, v, "e_moon_arrow")
    partner = add(j, v, "e_star_ash")
    v.fuse_commit(host, partner)
    fused_copy = v.copy_card(host)
    assert fused_copy.cid == host.cid and fused_copy.base.get("fusion")
    assert not j.slots(fused_copy)

    # Токены и единственные карты не копируются.
    token = next(k for k, d in j.run.defs.items()
                 if d.get("category") == "token" or d.get("token") or d.get("status") or d.get("battle_only"))
    token_card = add(j, v, token)
    assert v.copy_block(token_card) and "токен" in v.copy_block(token_card)
    with pytest.raises(ValueError):
        v.copy_card(token_card)
    unique = next(k for k in v.shop_card_pool() if v._unique_def(v.r.defs[k]))
    unique_card = add(j, v, unique)
    assert "единствен" in v.copy_block(unique_card)
    with pytest.raises(ValueError):
        v.copy_card(unique_card)


def test_fusion_preview_commit_saves_partner_marks_and_links(tmp_path):
    j, v = voyage(tmp_path)
    host = add(j, v, "e_moon_arrow")
    partner = add(j, v, "e_firefly")
    link = add(j, v, "e_moon_arrow")
    v.s["stock"] = ["red", "light", "satellite", "silent"]
    v.install(host, "red")
    v.install(partner, "light")
    v.install(link, "satellite", partner)
    v.r.gold = 1000
    snapshot = (host.cid, list(v.r.album), list(v.r.deck), v.r.gold, v.j.slots(host), v.j.slots(partner))
    preview = v.fuse_preview(host, partner)
    assert preview is not None and preview.base["fusion"]["layer"] == 1
    assert preview.name == host.name + " + " + partner.name
    assert (host.cid, v.r.album, v.r.deck, v.r.gold, v.j.slots(host), v.j.slots(partner)) == snapshot
    assert j.slots(link)  # при предпросмотре ничего не возвращается

    v.buy_fusion(host, partner)
    assert v.r.gold == 1000 - PRICE_FUSION
    assert host.cid.startswith("__grove_") and host.base.get("fusion")
    assert partner not in v.r.album and str(partner.uid) not in v.s["props"]
    assert [m["key"] for m in j.slots(host)] == ["red"]
    assert j.slots(partner) == [] and j.slots(link) == []
    assert sorted(v.s["stock"]) == ["light", "satellite", "silent"]
    loaded = Journey(j.path)
    loaded_card = loaded.card_by_uid(host.uid)
    assert loaded_card.cid == host.cid and loaded_card.base.get("fusion")
    assert [m["key"] for m in loaded.slots(loaded_card)] == ["red"]
    assert loaded.voyage["stock"] == v.s["stock"]


def test_fusion_deck_placement_and_minimum(tmp_path):
    # Обе в колоде: колода уменьшается на одну.
    j, v = voyage(tmp_path, name="both_deck.json")
    host = add(j, v, "e_moon_arrow")
    partner = add(j, v, "e_star_ash")
    v.change(host)
    v.change(partner)
    assert len(v.r.deck) == 12
    v.fuse_commit(host, partner)
    assert host in v.r.deck and partner not in v.r.deck and len(v.r.deck) == 11

    # Одна карта из колоды, другая из сумки: результат встаёт на место карты колоды.
    j2, v2 = voyage(tmp_path, name="one_deck.json")
    host2 = add(j2, v2, "e_moon_arrow")
    partner2 = add(j2, v2, "e_firefly")
    v2.change(partner2)
    index = v2.r.deck.index(partner2)
    assert host2 not in v2.r.deck
    v2.fuse_commit(host2, partner2)
    assert host2 in v2.r.deck and v2.r.deck.index(host2) == index
    assert partner2 not in v2.r.album and len(v2.r.deck) == 11

    # Обе в колоде при 10 картах: запрет; при 11 — результат в колоде и 10 карт.
    j3, v3 = voyage(tmp_path, name="min_deck.json")
    host3 = add(j3, v3, "e_moon_arrow")
    partner3 = add(j3, v3, "e_firefly")
    v3.change(host3, other=v3.r.deck[0])
    v3.change(partner3, other=v3.r.deck[1])
    assert len(v3.r.deck) == 10 and host3 in v3.r.deck and partner3 in v3.r.deck
    before = list(v3.r.album)
    assert "10" in v3.fuse_pair_reason(host3, partner3)
    with pytest.raises(ValueError):
        v3.buy_fusion(host3, partner3)
    assert v3.r.album == before and host3.cid == "e_moon_arrow"
    extra = add(j3, v3, "e_firefly")
    v3.change(extra)
    assert len(v3.r.deck) == 11
    v3.fuse_commit(host3, partner3)
    assert len(v3.r.deck) == 10 and host3 in v3.r.deck and partner3 not in v3.r.album


def test_fusion_restrictions_have_reasons(tmp_path):
    j, v = voyage(tmp_path)
    power = add(j, v, "e_full_moon")
    move = add(j, v, "e_basic_move")
    x_cost = next(M.Card(k, j.run.defs) for k, d in j.run.defs.items() if d.get("x_cost"))
    leveled_defs = {"levels_test": {
        "name": "Уровни", "cost": 1, "type": "skill", "category": "hero", "rarity": 1,
        "tags": [], "main": {"target": "self", "do": []},
        "levels": [{"heat": 1, "main": {"target": "self", "do": []}}],
    }}
    leveled = M.Card("levels_test", leveled_defs)
    token_cid = next(k for k, d in j.run.defs.items()
                     if d.get("category") == "token" or d.get("token") or d.get("status") or d.get("battle_only"))
    token = M.Card(token_cid, j.run.defs)
    for card in (power, move, x_cost, leveled, token):
        why = v.fuse_block(card)
        assert why and why != "слияние доступно только в Бездне"
    assert v.fuse_block(power) == "силы не сливаются"
    assert "уровнями" in v.fuse_block(leveled)
    assert "X-цена" in v.fuse_block(x_cost)
    assert "движение" in v.fuse_block(move) or "призыв" in v.fuse_block(move)
    assert "токен" in v.fuse_block(token)
    # Предел в 3 слоя.
    host = add(j, v, "e_moon_arrow")
    partner = add(j, v, "e_star_ash")
    v.fuse_commit(host, partner)
    third = add(j, v, "e_firefly")
    v.fuse_commit(host, third)
    layer2 = host
    fourth = add(j, v, "e_moon_arrow")
    v.fuse_commit(layer2, fourth)
    assert layer2.base["fusion"]["layer"] == 3
    extra = add(j, v, "e_firefly")
    assert "слоёв" in v.fuse_block(layer2)


def test_fuse_def_merges_conditions_and_second_source_properties():
    defs = {
        "a": {
            "name": "A", "cost": 1, "type": "attack", "category": "hero", "rarity": 1,
            "tags": ["ТегA"], "retain": True,
            "main": {
                "target": "enemy", "range": 3, "los": True,
                "do": [{"op": "damage", "n": 5}],
                "if": [{"when": {"k": "fracture"}, "plus": 3}],
            },
            "reactions": {"retained": [{"op": "draw", "n": 1}]},
            "echo": {"when": {"k": "resonance"}, "do": [{"op": "draw", "n": 1}]},
        },
        "b": {
            "name": "B", "cost": 2, "type": "skill", "category": "hero", "rarity": 2,
            "tags": ["ТегB"], "exhaust": True,
            "main": {
                "target": "enemy", "range": 5, "ranged": True,
                "fae_burn": 2, "fae_bonus": {"damage": 3},
                "do": [{"op": "block", "n": 4}, {"op": "damage", "n": 2}],
                "if": [{"when": {"k": "wounded"}, "mult": 2, "do": [{"op": "heal", "n": 2}]}],
            },
            "chain": {"when": {"k": "resonance", "n": 2}, "once": "turn"},
            "reactions": {"retained": [{"op": "fae", "n": 1}]},
            "unique": True,
        },
    }
    a, b = M.Card("a", defs), M.Card("b", defs)
    out = M._fuse_def(None, a, b)
    main = out["main"]
    assert main["target"] == "enemy" and main["range"] == 5
    assert main.get("los") is True and main.get("ranged") is True
    assert main["fae_burn"] == 2 and main["fae_bonus"] == {"damage": 3}
    assert [c["when"]["k"] for c in main["if"]] == ["fracture", "wounded"]
    assert [o["op"] for o in main["do"]] == ["damage", "block", "damage"]
    assert {"retain", "exhaust"} <= set(out["rules"])
    assert out["reactions"]["retained"] == [{"op": "draw", "n": 1}, {"op": "fae", "n": 1}]
    assert out["echo"]["when"] == {"k": "resonance"}
    assert out["chain"]["when"] == {"k": "resonance", "n": 2}
    assert out["deck_unique"] is True


def test_shop_ui_cards_and_services(tmp_path):
    j, v = voyage(tmp_path)
    j.phase = "reward"
    v.r.gold = 5000
    v.market()
    host = add(j, v, "e_moon_arrow")
    partner = add(j, v, "e_star_ash")
    power = add(j, v, "e_full_moon")
    g = GroveGame(j, ED, "oak")
    t = Table(g, "loot")
    g.scene = t
    t.relayout(1280, 800)
    paint(t)
    assert t.card_shop_cells and t.service_rects == {
        "copy": t.rects["service_copy"], "fusion": t.rects["service_fusion"]}
    assert "service_craft" not in t.rects

    idx = t.card_shop_cells[0][1]
    price = v.s["card_shop"][idx]["price"]
    gold, album = v.r.gold, len(v.r.album)
    t.activate(("card_shop", idx))
    assert v.r.gold == gold - price and len(v.r.album) == album + 1
    paint(t)

    # Копия через окно выбора: фиксированная цена 200 золота.
    t.activate("service_copy")
    assert t.picker is not None and t.picker.kind == "copy"
    paint(t)
    cell, _face, idx, source, price, why = next(c for c in t.picker.cells if c[5] is None)
    assert price == PRICE_COPY
    click(t, cell.center)
    gold, album = v.r.gold, len(v.r.album)
    click(t, t.picker.confirm_rect.center)
    assert t.picker is None and v.r.gold == gold - PRICE_COPY and len(v.r.album) == album + 1
    assert any(c.cid == source.cid and not j.slots(c) for c in v.r.album)

    # Слияние: выбор основы и второй карты, причина отказа и подтверждение.
    t.activate("service_fusion")
    assert t.picker is not None and t.picker.kind == "fusion_host"
    paint(t)
    click(t, picker_cell(t, host).center)
    assert t.picker.kind == "fusion_partner"
    paint(t)
    click(t, picker_cell(t, power).center)
    assert t.fusion_dialog is not None and t.fusion_dialog.preview is None
    assert "силы" in t.fusion_dialog.blocked
    paint(t)
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert t.fusion_dialog is None and t.picker is not None and t.picker.kind == "fusion_partner"
    album, deck = list(v.r.album), list(v.r.deck)
    paint(t)
    click(t, picker_cell(t, partner).center)
    assert t.fusion_dialog is not None and t.fusion_dialog.preview is not None
    assert v.r.album == album and v.r.deck == deck
    paint(t)
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert t.fusion_dialog is None and t.picker is not None
    assert v.r.album == album and v.r.deck == deck
    gold = v.r.gold
    click(t, picker_cell(t, partner).center)
    paint(t)
    click(t, t.fusion_dialog.confirm_rect.center)
    assert t.fusion_dialog is None and t.picker is None
    assert host.cid.startswith("__grove_") and partner not in v.r.album
    assert v.r.gold == gold - PRICE_FUSION


def test_rune_fusion_ui_preview_and_cancel(tmp_path):
    j, v = voyage(tmp_path)
    j.phase = "reward"
    host = add(j, v, "e_moon_arrow")
    partner = add(j, v, "e_star_ash")
    v.s["stock"] = ["fusion"]
    g = GroveGame(j, ED, "oak")
    t = Table(g, "deck")
    g.scene = t
    t.relayout(1280, 800)
    paint(t)
    t.activate(("seal", 0))
    assert t.seal_key == "fusion"
    t.activate(("card", host.uid))
    assert t.partner is host and t.host is host
    t.activate(("card", partner.uid))
    assert t.fusion_dialog is not None and t.fusion_dialog.preview is not None
    assert host.cid == "e_moon_arrow" and partner in v.r.album and "fusion" in v.s["stock"]
    paint(t)
    t.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert t.fusion_dialog is None and t.seal_key == "fusion" and t.partner is host
    assert host.cid == "e_moon_arrow" and partner in v.r.album and "fusion" in v.s["stock"]
    t.activate(("card", partner.uid))
    paint(t)
    click(t, t.fusion_dialog.confirm_rect.center)
    assert t.fusion_dialog is None and t.seal_key is None and t.partner is None
    assert host.cid.startswith("__grove_") and partner not in v.r.album and "fusion" not in v.s["stock"]


def test_mix_blister_ui_preview_cancel_confirm(tmp_path):
    j, v = voyage(tmp_path)
    j.phase = "reward"
    v.s["packs"].clear()
    v.give_pack(3, "mix")
    g = GroveGame(j, ED, "oak")
    t = Table(g, "loot")
    g.scene = t
    t.relayout(1280, 800)
    before_album = list(j.run.album)
    op = Opening(t, 0)
    op.stage, op.t = "fan", 1.0
    op.relayout(1280, 800)
    op.selected = {0, 1}
    op.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert op.fusion_dialog is not None and op.fusion_dialog.preview is not None
    assert j.run.album == before_album and v.s["packs"]
    paint(op)
    op.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert op.fusion_dialog is None and j.run.album == before_album and v.s["packs"]
    op.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    paint(op)
    op.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert op.fusion_dialog is None and not v.s["packs"] and g.scene is t
    assert len(j.run.album) == len(before_album) + 1
    fused = j.run.album[-1]
    assert fused.base.get("fusion")


def test_old_save_without_card_shop_opens(tmp_path):
    j, v = voyage(tmp_path)
    j.phase = "reward"
    v.s.pop("card_shop", None)
    j.save()
    loaded = Journey(j.path)
    g = GroveGame(loaded, ED, "oak")
    t = Table(g, "loot")
    t.relayout(1280, 800)
    paint(t)
    assert t.card_shop_cells == []
    loaded.voyage["gold"] = loaded.run.gold
    Voyage(loaded).market()
    assert len(loaded.voyage["card_shop"]) == 3
