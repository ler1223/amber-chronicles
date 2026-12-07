import itertools
from collections import Counter

import pygame
import pytest

from deck import cardart, cardface, gfx, model, save
from deck.battle import finish
from deck.game import DescentGame
from deck.party import PartyBattle, PartyRun, SavingThrow
from deck.party_ui import FAILURE, SUCCESS, PartyBattleScreen, PartyCamp, PartyMapScreen, PartySelect
from deck.ui import EndScreen
from sim.data import GameData
from sim.expedition import expedition_data
from sim.grid import cheb


@pytest.fixture(scope="module")
def data():
    return model.load(), expedition_data(GameData())


@pytest.fixture
def battle(data):
    cards, gd = data
    fight = {"map": "reeds", "name": "Проверка", "hero": (1, 4), "enemies": [("slime_small", (4, 4))]}
    return PartyBattle(gd, PartyRun(cards, ("merc", "elf"), seed=7), fight)


def take(battle, cid):
    card = next(c for c in battle.run.deck if c.cid == cid)
    if card in battle.draw_pile:
        battle.draw_pile.remove(card)
        battle.hand.append(card)
    return card


@pytest.mark.parametrize("owner", ["merc", "hunter", "elf"])
def test_party_cards_use_owner_layout_and_keep_readable_content(data, owner):
    pygame.init()
    cards, _ = data
    run = PartyRun(cards, (owner, "elf" if owner != "elf" else "merc"), seed=7)
    deck = [card for card in run.deck if card.party_owner == owner]
    for card in [*deck, SavingThrow(deck[0])]:
        has_alt = cardface.has_alt(card)
        layout = cardart.face_layout(card)
        assert bool(layout["alt"]) == has_alt
        assert not cardart.text_clipped(card)
        for width in (184, 512):
            face = cardart.compose(card, False, False, True, width=width, tilt=(1, -1))
            w, h = face.get_size()
            corners = ((1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2))
            assert all(face.get_at(p).a == 0 for p in corners)
            assert face.get_at((w // 2, h // 2)).a >= 250
        card.party_owner = None
        assert cardart.face_layout(card) == cardart.meta()[cardart.kind(card)]
        assert cardart.face_layout(card) != layout
        card.party_owner = owner


def test_huntress_dodge_layers_move_independently(data):
    pygame.init()
    cards, _ = data
    run = PartyRun(cards, ("merc", "hunter"), seed=7)
    card = next(card for card in run.deck if card.cid == "h_dodge")
    flat = cardart.compose(card)
    tilted = cardart.compose(card, tilt=(1, 1))

    def region(face, rect):
        return pygame.image.tobytes(face.subsurface(rect), "RGBA")

    for rect in ((120, 115, 270, 160), (190, 620, 135, 49)):
        assert region(flat, rect) != region(tilted, rect)
    assert region(flat, (116, 378, 280, 56)) == region(tilted, (116, 378, 280, 56))


def cards_in_battle(battle):
    return list(itertools.chain.from_iterable(battle.card_piles()))


@pytest.mark.parametrize(("heroes", "first", "second"), [
    (("merc", "hunter"), "strike", "h_shot"),
    (("merc", "elf"), "strike", "e_basic_attack"),
    (("hunter", "elf"), "h_shot", "e_basic_attack"),
])
def test_fixed_decks_and_opening_hand(data, heroes, first, second):
    cards, gd = data
    party = PartyRun(cards, heroes, seed=7)
    fight = {"map": "reeds", "name": "Проверка", "hero": (1, 4), "enemies": [("slime_small", (4, 4))]}
    assert len(party.deck) == len({c.uid for c in party.deck}) == 16
    assert Counter(c.party_owner for c in party.deck) == dict.fromkeys(heroes, 8)
    assert Counter(c.cid for c in party.deck)[first] == Counter(c.cid for c in party.deck)[second] == 2
    for seed in range(8):
        b = PartyBattle(gd, party, fight, seed=seed)
        assert {c.party_owner for c in b.hand} == set(heroes)
        assert len(b.hand) == 5
        assert len({u.cell for u in b.living_heroes()}) == 2
        assert len(cards_in_battle(b)) == 16


def test_owner_controls_self_range_movement_and_fae(battle):
    merc, elf = battle.heroes.values()
    foe, = battle.foes()
    defense = take(battle, "defend")
    assert battle.targets(defense, "main") == [merc]
    finish(battle.play(defense, "main", elf))
    assert defense in battle.hand
    assert battle.energy == 4
    finish(battle.play(defense, "main", merc))
    assert merc.shield == 5 and elf.shield == 0

    strike = take(battle, "strike")
    battle.c._place(foe, (2, 4), 0)
    battle.c._place(elf, (6, 4), 0)
    assert battle.targets(strike, "main") == [foe]
    assert not battle.targets(take(battle, "e_basic_attack"), "main")
    assert foe.cell in battle.range_cells(strike, "main")

    move = take(battle, "m_run")
    near_merc = next(p for p in battle.targets(move, "main") if cheb(p, elf.cell) > 3)
    finish(battle.play(move, "main", near_merc))
    assert merc.cell == near_merc and elf.cell == (6, 4)
    assert merc.ds["momentum"] and elf.ds["momentum"] == 0

    call = take(battle, "e_call_fae")
    finish(battle.play(call, "main", elf))
    assert elf.ds["fae"] == 2 and merc.ds["fae"] == 0
    assert battle.energy == 1


def test_enemy_target_and_area_follow_living_heroes(battle):
    merc, elf = battle.heroes.values()
    foe, = battle.foes()
    foe.intent = {"kind": "melee", "name": "Удар", "dmg": 7}
    battle.c._place(merc, (3, 4), 0)
    battle.c._place(elf, (5, 4), 0)
    elf.hp = merc.hp - 1
    assert battle.enemy_target(foe) is elf
    hp = elf.hp, merc.hp
    finish(battle.act(foe))
    assert (elf.hp, merc.hp) == (hp[0] - 7, hp[1])

    foe.intent = {"kind": "zone", "name": "Зона", "dmg": 3, "cells": [elf.cell, merc.cell]}
    hp = elf.hp, merc.hp
    finish(battle.act(foe))
    assert (elf.hp, merc.hp) == (hp[0] - 3, hp[1] - 3)
    battle.c._place(elf, (7, 4), 0)
    elf.hp = 1
    assert battle.enemy_target(foe) is merc
    battle.hurt(merc, 1000)
    assert battle.enemy_target(foe) is elf
    battle.hurt(elf, 1000)
    assert battle.result == "defeat"


@pytest.mark.parametrize("succeeds", [True, False])
def test_fall_save_rolls_and_restore(battle, monkeypatch, succeeds):
    merc, elf = battle.heroes.values()
    originals = [c for c in battle.run.deck if c.party_owner == "merc"]
    battle.hand[:] = originals[:3] + [c for c in battle.hand if c.party_owner == "elf"]
    battle.draw_pile[:] = [c for c in battle.draw_pile if c.party_owner == "elf"] + originals[3:7]
    battle.discard.append(originals[-1])
    battle.hurt(merc, 1000)
    assert not merc.alive and battle.result is None
    assert not battle.targets(originals[0], "main")
    assert all(c not in cards_in_battle(battle) for c in originals)
    rolls = [c for c in cards_in_battle(battle) if isinstance(c, SavingThrow)]
    assert len(rolls) == 5 and all(c.cost == 0 and c.party_owner == "merc" for c in rolls)
    assert [c.cid for c in battle.hand[:3]] == [c.cid for c in originals[:3]]
    assert battle.targets(rolls[0], "main") == [elf]

    # 2:2 после четырёх карт. Пятая определяет исход.
    values = iter((0.499, 0.5, 0.499, 0.5, 0.499 if succeeds else 0.5))
    monkeypatch.setattr(battle.rng, "random", lambda: next(values))
    battle.energy = 0
    for i, card in enumerate(rolls):
        if card not in battle.hand:
            battle.draw_pile.remove(card)
            battle.hand.append(card)
        finish(battle.play(card, "main", elf))
        assert battle.energy == 0
        if i < 4:
            assert not merc.alive and battle.saves["merc"].remaining == 4 - i
    assert not any(isinstance(c, SavingThrow) for c in cards_in_battle(battle))
    events = [e for e in battle.c.events if e.get("t") == "deck_fx" and e.get("kind") == "saving_throw"]
    assert [e["success"] for e in events] == [True, False, True, False, succeeds]
    if succeeds:
        assert merc.alive and merc.hp == merc.max_hp // 4
        assert all(c in battle.discard for c in originals)
        assert "merc" not in battle.saves
    else:
        assert not merc.alive and battle.saves["merc"].failures == 3
        battle.finish_into_run()
        battle.run.rest()
        assert battle.run.hp_by_hero["merc"] == merc.max_hp // 2
        next_battle = PartyBattle(battle.gd, battle.run, battle.fight)
        assert all(c in cards_in_battle(next_battle) for c in originals)


def click(game, rect):
    game.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))


def test_entry_ui_save_resume_and_full_run(data, tmp_path, monkeypatch):
    pygame.init()
    display = pygame.display.set_mode((1280, 800))
    canvas = gfx.Canvas(display)
    cards, gd = data
    solo_path = tmp_path / "descent_run.json"
    solo = model.Run(cards, seed=1)
    save.save(solo, path=solo_path)
    solo_bytes = solo_path.read_bytes()
    game = DescentGame(seed=7, gd=gd, save_path=solo_path)

    def draw():
        with gfx.native(canvas):
            game.draw(canvas)

    draw()
    click(game, game.scene.trials_rect)
    draw()
    click(game, game.scene.actions[0][0])
    assert isinstance(game.scene, PartySelect)
    draw()
    click(game, game.scene.hits["merc"])
    click(game, game.scene.hits["elf"])
    click(game, game.scene.hits["hunter"])
    assert game.scene.picks == {"merc", "elf"}
    click(game, game.scene.buttons["start"])
    assert isinstance(game.scene, PartyMapScreen)
    assert game.run.depth == 1 and len(game.run.chapters) == 3
    assert sum(len(ch["floors"]) for ch in game.run.chapters) == 9
    assert game.run.uses_blisters and game.run.item_limit == 6
    assert game.run.gold == game.run.data["enemies"]["floor"]["start_gold"]
    draw()

    nid = sorted(game.run.floor.available())[0]
    game.enter_node(nid)
    assert isinstance(game.scene, PartyBattleScreen)
    assert save.current(game.party_save_path, mode="party")          # точка до входа в бой
    battle = game.scene.b
    game.sync_ground = True
    draw()
    merc = battle.heroes["merc"]
    merc.shield = 7
    merc.ds.update(poison=2, counter=1, momentum=3)
    battle.heroes["elf"].ds["fae"] = 4
    draw()
    panels = game.scene.hero_panels()
    assert [hid for hid, _, _, _ in panels] == ["merc", "elf"]
    assert panels[0][2].left == 14
    assert all(rect.top == 10 for _, _, rect, _ in panels)
    assert not panels[0][2].colliderect(panels[1][2])
    assert game.scene.passive_charge("merc", merc) == ("Разгон", 3, battle.run.hero_defs["merc"].get("momentum_max", 5))
    assert game.scene.passive_charge("elf", battle.heroes["elf"]) == ("Феи", 4, battle.fae_cap())
    slots = game.scene.stack_slots(panels[0][3])
    assert [s[2] for s in slots if s[3] == "Защита"] == [7]
    assert [s[2] for s in slots if s[3] == "Яд"] == [None, None]
    assert game.scene.stack_slots([("s_shield", (150, 190, 255), 6, "Защита")]) == [
        ("s_shield", (150, 190, 255), 6, "Защита", 6)]   # защита — один значок, а не шесть
    game.update(.04)
    owners = [card.party_owner for card in game.scene.hand_order()]
    assert owners == sorted(owners, key=list(battle.heroes).index)
    assert {name: n for _, name, n in game.scene._state_tips} == {"Защита": 7, "Яд": 2, "Контратака": 1}
    shared = game.run.owned_card("brace")
    battle.hand.append(shared)
    game.scene.select(shared, "main")
    assert game.scene.sel[0] is shared
    click(game, game.scene.hero_panels()[0][2])
    assert battle.card_actor(shared) is battle.heroes["merc"]
    battle.hand.remove(shared)
    game.scene.sel = None
    battle.hurt(battle.heroes["elf"], 1000)
    game.update(.01)
    draw()
    rolls = [c for c in battle.hand if isinstance(c, SavingThrow)]
    assert len(rolls) >= 2
    values = iter((0.2, 0.8))
    monkeypatch.setattr(battle.rng, "random", lambda: next(values))
    for card, color in zip(rolls[:2], (SUCCESS, FAILURE)):
        game.scene.select(card, "main")
        game.update(.04)
        assert game.scene.flash[0] == color
        draw()
        for _ in range(20):
            game.update(.04)

    start_gold = game.run.gold
    guard = 0
    while battle.foes() and guard < 30:
        for foe in list(battle.foes()):
            battle.hurt(foe, 1000)
        guard += 1
    assert battle.result == "victory"
    game.update(.01)
    assert isinstance(game.scene, PartyMapScreen)
    assert game.run.fight == 1 and game.run.gold > start_gold
    draw()

    deck_uids = [c.uid for c in game.run.deck]
    game.new_run()
    assert game.continue_party()
    assert isinstance(game.scene, PartyMapScreen)
    assert [c.uid for c in game.run.deck] == deck_uids
    draw()

    camp = next(n for n in game.run.floor.nodes.values() if n["type"] == "camp")
    game.run.hp_by_hero["elf"] = 0
    game.enter_node(camp["id"])
    assert isinstance(game.scene, PartyCamp)
    draw()
    click(game, game.scene.rest)
    assert isinstance(game.scene, PartyMapScreen)
    assert game.run.hp_by_hero["elf"] > 0
    draw()

    game.run.add_blister("basic")
    game.open_blisters()
    draw()
    game.scene.open_pack(0)
    draw()
    assert {card.party_owner for card in game.scene.cards} <= {"merc", "elf"}

    assert solo_path.read_bytes() == solo_bytes
    assert save.load(cards, solo_path)[0].hero_id == solo.hero_id


def test_party_save_roundtrip_keeps_route_floor_album_and_blisters(data, tmp_path):
    cards, gd = data
    run = PartyRun(cards, ("hunter", "elf"), seed=11)
    run.gold = 321
    run.add_blister("rare")
    tier, opened = run.open_blister(tier="rare")
    assert tier == "rare" and len(opened) == 3
    assert run.add_to_deck(opened[0])
    shared = run.owned_card("brace")
    run.album.append(shared)
    assert run.add_to_deck(shared)
    run.add_blister("epic")
    run.floor.enter(next(iter(run.floor.available())))
    path = tmp_path / "party.json"
    save.save(run, path=path, node="n0_0")
    loaded, node = save.load(cards, path, mode="party")
    assert node == "n0_0"
    assert loaded.hero_ids == run.hero_ids and loaded.seed == run.seed
    assert loaded.depth == run.depth and loaded.gold == 321
    assert [ch.get("id") for ch in loaded.route] == [ch.get("id") for ch in run.route]
    assert loaded.floor.node == run.floor.node and loaded.floor.nodes == run.floor.nodes
    assert [c.uid for c in loaded.album] == [c.uid for c in run.album]
    assert [c.uid for c in loaded.deck] == [c.uid for c in run.deck]
    assert loaded.blisters == ["epic"]
    assert loaded.hp_by_hero == run.hp_by_hero
    assert all(c.party_owner in run.hero_ids for c in loaded.album if not c.party_shared)
    shared = next(c for c in loaded.album if c.cid == "brace")
    assert shared.party_shared and shared.party_owner is None


def test_party_load_makes_old_neutral_cards_shared(data, tmp_path):
    cards, _ = data
    run = PartyRun(cards, ("merc", "hunter"), seed=9)
    card = model.Card("brace", run.defs, party_owner="merc")
    run.album.append(card)
    run.deck.append(card)
    path = tmp_path / "party-old-neutral.json"
    save.save(run, path=path)
    loaded, _ = save.load(cards, path, mode="party")
    shared = next(c for c in loaded.album if c.cid == "brace")
    assert shared.party_shared and shared.party_owner is None
    assert shared in loaded.deck


def test_party_blisters_roll_only_both_heroes_and_neutral(data):
    cards, _ = data
    run = PartyRun(cards, ("merc", "hunter"), seed=5)
    pool = run.blister_pool()
    assert pool and all(cid.startswith(("m_", "h_")) or run.defs[cid].get("category") == "neutral"
                        for cid in pool)
    for _ in range(12):
        for card in run.roll_blister("epic"):
            if run.is_neutral(card.cid):
                assert card.party_shared and card.party_owner is None
            else:
                assert card.party_owner in run.hero_ids
                assert card.cid.startswith(("m_", "h_"))


def test_neutral_cards_are_shared_and_use_chosen_actor(data):
    cards, gd = data
    run = PartyRun(cards, ("merc", "elf"), seed=7)
    fight = {"map": "reeds", "name": "Проверка", "hero": (1, 4), "enemies": [("slime_small", (4, 4))]}
    battle = PartyBattle(gd, run, fight)
    merc, elf = battle.heroes.values()
    battle.energy = 10

    for actor in (merc, elf):
        card = run.owned_card("brace")
        assert card.party_shared and card.party_owner is None
        battle.hand.append(card)
        battle.set_shared_actor(actor)
        assert battle.card_actor(card) is actor
        assert battle.targets(card, "main") == [actor]
        finish(battle.play(card, "main", actor))
        assert actor.shield > 0
        assert all(other.shield == 0 for other in battle.heroes.values() if other is not actor)
        actor.shield = 0


def test_party_boss_victory_ends_full_run(data):
    pygame.init()
    cards, gd = data
    run = PartyRun(cards, ("merc", "elf"), seed=3)
    run.depth = sum(len(ch["floors"]) for ch in run.chapters)
    boss = next(n for n in run.floor.nodes.values() if n["type"] == "boss")
    game = DescentGame(seed=3, gd=gd)
    game.run = run
    game.node = boss
    battle = PartyBattle(gd, run, boss["fight"], seed=1)
    battle.result = "victory"
    game.party_over(battle)
    assert isinstance(game.scene, EndScreen) and game.scene.won
    assert run.blisters == ["epic"] and run.gold > 0
