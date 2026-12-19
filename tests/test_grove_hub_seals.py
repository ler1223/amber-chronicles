"""Постоянные изменения печатей (цена/урон) видны вне боя — в хабе и на картах блистеров."""
from deck import cardface as CF, model as M
from grove.run import Journey
from grove.screens import GroveGame
from grove.table import Opening, Table
from grove.voyage import Voyage
from tests.test_expedition import ED
from tests.test_grove_fixes import finish_draft, paint, ready_pygame
from tests.test_grove_voyage import draft


def _ready_card(cid="gm_strike", hero="merc"):
    j, v = draft(hero)
    finish_draft(v)
    card = M.Card(cid, j.run.defs)
    j.run.album.insert(0, card)
    j.run.deck.append(card)
    return j, v, card


def _base_damage(card):
    ops = [op for op in card.d["main"]["do"] if op["op"] in ("damage", "body_slam")]
    return ops[0]["n"]


def test_hub_preview_shows_heavy_light_and_reverts():
    j, v, card = _ready_card()
    base_cost, base_n = card.cost, _base_damage(card)
    j.marks[card.uid] = [{"key": "heavy", "partner": None}]
    v.refresh()
    assert card.preview_cost == base_cost + 1 and card.cost_label == base_cost + 1
    assert card.preview["main"] == [round(base_n * 1.6)]
    j.marks[card.uid] = [{"key": "light", "partner": None}]
    v.refresh()
    assert card.preview_cost == max(0, base_cost - 1) and card.cost_label == max(0, base_cost - 1)
    assert card.preview["main"] == [round(base_n * 0.75)]
    j.marks[card.uid] = [{"key": "pay", "partner": None}]
    v.refresh()
    assert card.preview_cost == 0
    j.marks.pop(card.uid)
    v.refresh()
    assert card.preview is None and card.preview_cost is None and card.cost_label == base_cost


def test_hub_preview_adds_persistent_damage_and_tag_seal():
    j, v, card = _ready_card()
    base_n = _base_damage(card)
    j.marks[card.uid] = [{"key": "veteran", "partner": None}, {"key": "devour", "partner": None}]
    j.voyage["props"][str(card.uid)] = {"damage": 4, "stacks": {"veteran": 2, "devour": 1}}
    v.refresh()
    assert card.preview["main"] == [base_n + 4]
    # Печать тегов: +5% урона за каждый разный тег колоды (как в бою).
    j.voyage["props"].pop(str(card.uid), None)
    j.marks[card.uid] = [{"key": "tags", "partner": None}]
    v.refresh()
    tags = len({tag for c in j.run.deck for tag in c.tag_ids})
    assert tags > 0
    assert card.preview["main"] == [round(base_n * (1 + 0.05 * tags))]


def test_hub_preview_updates_when_deck_changes_for_alone():
    j, v = draft("merc")
    finish_draft(v)
    # Одиночество работает только если в колоде нет повторов.
    j.voyage["active"] = ["alone"]
    j.run.deck = list({c.cid: c for c in j.run.deck}.values())
    card = next(c for c in j.run.deck if c.cid == "gm_strike")
    j.marks[card.uid] = [{"key": "veteran", "partner": None}]
    j.voyage["props"][str(card.uid)] = {"damage": 2}
    v.refresh()
    base = _base_damage(card)
    assert card.preview["main"] == [round((base + 2) * 1.3)]
    # Добавили дубль — Одиночество перестаёт действовать, превью обновляется сразу.
    extra = M.Card(card.cid, j.run.defs)
    j.run.album.append(extra)
    v.change_many([extra])
    assert card.preview["main"] == [round(base + 2)]


def test_blister_opening_previews_wax_seal_cost_and_damage():
    ready_pygame()
    j, v = draft("merc")
    finish_draft(v)
    base = M.Card("gm_strike", j.run.defs)
    pack = dict(tier=2, kind="wax", take=2,
                items=[dict(cid="gm_strike", rank=3, wax=["heavy"], extra=0),
                       dict(cid="gm_guard", rank=2, wax=["light"], extra=0)])
    v.s["packs"].append(pack)
    game = GroveGame(j, ED, "oak")
    table = Table(game, "packs")
    opening = Opening(table, len(v.s["packs"]) - 1)
    strike = opening.cards[0]
    assert strike.preview_cost == base.cost + 1 and strike.cost_label == base.cost + 1
    assert strike.preview["main"] == [round(_base_damage(base) * 1.6)]
    assert opening.cards[1].preview_cost == 0 and opening.cards[1].cost_label == 0
    table.relayout(1280, 800)
    paint(table)


def test_installed_class_seal_updates_card_face_outside_battle():
    ready_pygame()
    j, v, card = _ready_card("gm_charge")
    v.refresh()
    before_text = card.text("main")
    before = CF.face(card, width=256)
    j.marks[card.uid] = [{"key": "gm_s_slipstream", "partner": None}]
    v.refresh()
    after = CF.face(card, width=256)
    assert after is not before
    assert card.text("main") != before_text


def test_seals_and_instance_rank_do_not_change_card_rarity():
    ready_pygame()
    j, v = draft("merc")
    finish_draft(v)
    hook = M.Card("hook", j.run.defs)
    j.run.album.append(hook)
    j.run.deck.append(hook)
    j.voyage["props"][str(hook.uid)] = {"rank": 5, "extra": 0}
    v.s["stock"] = ["temper"]
    v.install(hook, "temper")
    assert hook.rarity == 1 and hook.rarity_name == "Обычная"

    ruin = M.Card("gm_ruin", j.run.defs)
    j.run.album.append(ruin)
    j.run.deck.append(ruin)
    j.voyage["props"][str(ruin.uid)] = {"rank": 2, "extra": 0}
    v.s["stock"] = ["gm_s_crack"]
    v.install(ruin, "gm_s_crack")
    assert ruin.rarity == 5 and ruin.rarity_name == "Легендарная"

    pack = dict(tier=2, kind="plain", take=2,
                items=[dict(cid="hook", rank=5, wax=[], extra=0),
                       dict(cid="gm_ruin", rank=1, wax=[], extra=0)])
    v.s["packs"].append(pack)
    game = GroveGame(j, ED, "oak")
    table = Table(game, "packs")
    opening = Opening(table, len(v.s["packs"]) - 1)
    assert opening.cards[0].rarity == 1 and opening.cards[0].rarity_name == "Обычная"
    assert opening.cards[1].rarity == 5 and opening.cards[1].rarity_name == "Легендарная"
    assert opening._seam_light() == (5, M.CARD_RARITY_COLOR[5], 0.0)
