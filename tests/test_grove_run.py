import json

import pygame
import pytest

from deck import bot, gfx as G, model as M, save as SV
from deck.battle import finish
from sim.grid import cheb
from grove.combat import GroveBattle
from grove.panels import DeckJournal, GroveInspector, SealInspector, prepare_inspector
from grove.run import Journey, LATE_CARDS, ROUTE, SEALS, fits
from grove.trails import SCHOOLS
from grove.screens import GroveGame, Page
from grove.victory import VictoryScreen
from grove.reward_table import RewardTable
from grove.table import Table
from tests.test_expedition import ED


def pick(journey, cid):
    return next(c for c in journey.run.deck if c.cid == cid)


def move_foe_into_leaf_range(b):
    foe = b.foes()[0]
    foe.cell = next(p for p in b.c.grid.cells
                    if cheb(p, b.hero.cell) == 4 and b.free(p) and b.los(b.hero.cell, p))
    return foe


def original_journey(path, seed=2):
    data = M.load()
    starter = list(data["heroes"]["heroes"]["elf"]["starter"])
    starter[starter.index("e_basic_defense")] = "e_thorn_seed"
    run = M.Run(data=data, seed=seed, hero="elf", starter=starter, route=["swamp"])
    payload = dict(version=2, seed=seed, attempt=1, level=1, cleared=[], stage=0, phase="battle",
                   run=SV.run_to(run), marks={}, history=[])
    path.write_text(json.dumps(payload), encoding="utf-8")
    return Journey(path, seed)


@pytest.mark.parametrize("garden", [True, False])
def test_full_journey_and_checkpoint(tmp_path, garden):
    path = tmp_path / "grove.json"
    j = original_journey(path)
    assert len(j.run.deck) == 12
    assert sum(c.cid == "e_basic_defense" for c in j.run.deck) == 2
    original_uid = pick(j, "e_moon_arrow").uid
    for stage in range(len(ROUTE)):
        b = GroveBattle(ED, j)
        if stage == 0:
            assert {c.cid for c in b.hand} >= {"e_thorn_seed", "e_basic_move", "e_moon_arrow"}
        assert bot.play_battle(b) == "victory"
        j.complete_battle(b)
        j = Journey(path, seed=2)
        if stage == 4:
            assert j.phase == "won" and j.run.fight == 5
            break
        assert j.phase == "reward" and j.stage == stage
        if stage == 0:
            assert j.offers() == ["moon", "care"]
            key = "care" if garden else "moon"
            j.accept(key, j.hosts(key)[0])
        elif stage == 1:
            assert j.offers()[0] == "wolf"
            if garden:
                j.accept("bond", pick(j, "e_thorn_seed"), pick(j, "e_moon_arrow"))
            else:
                j.accept("wolf")
        elif stage == 2:
            key = j.offers()[0]
            card = j.hosts(key, double=True)[0]
            first = j.slots(card)[0].copy()
            j.accept(key, card)
            assert len(j.slots(card)) == 2 and j.slots(card)[0] == first
        elif garden:
            seed = pick(j, "e_thorn_seed")
            assert j.slots(seed)[0]["partner"] == original_uid
            incoming, stamp = LATE_CARDS[0]
            with pytest.raises(ValueError):
                j.accept(incoming, outgoing=pick(j, "e_moon_arrow"))
            j.accept(incoming, outgoing=pick(j, "e_moon_arrow"), rebind={seed.uid: "new"})
            assert j.slots(seed)[0]["partner"] == pick(j, incoming).uid
            assert j.slots(pick(j, incoming))[0]["key"] == stamp
        else:
            before = j.relic()
            j.accept("relic")
            assert j.run.relics[-1] == before
        j = Journey(path, seed=2)
        assert j.phase == "battle" and j.stage == stage+1
    j.start()
    assert j.attempt == 2 and j.run.fight == 0 and not j.legacy and len(j.sortie.route) == 6


def test_loss_and_reward_interface(tmp_path):
    j = Journey(tmp_path / "grove.json", seed=1)
    g = GroveGame(j, ED)
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    b = g.scene.b
    assert bot.play_battle(b) == "victory"
    g.battle_over(b)
    assert isinstance(g.scene, VictoryScreen)
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert isinstance(g.scene, RewardTable)
    rect, _ = g.scene.layout()[1]
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert j.phase == "reward" and g.scene.index == 1
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert j.reward_step == "seals"
    table = g.scene
    table.apply_to(table.targets()[0])
    if g.scene is table and table.step == "replace":
        table.confirm()
    if g.scene is table and table.step == "partner":
        table.apply_to(table.targets()[0])
    assert j.camp_pending == []
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_END))
    b = g.scene.b
    b.hurt(b.hero, 999, None, "hp_cost")
    assert b.result == "defeat"
    g.battle_over(b)
    assert Journey(j.path).phase == "lost"


@pytest.mark.parametrize("width", [1280, 1911])
def test_static_camp_objects_and_reload(tmp_path, width):
    j = Journey(tmp_path / "objects.json", seed=11)
    j.cleared = {1, 2, 3}
    j.start(4, 3)
    game = GroveGame(j, ED, "oak")
    game.resume()
    battle = game.scene.b
    battle.result = "victory"
    game.battle_over(battle)
    assert isinstance(game.scene, VictoryScreen)
    game.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    camp = game.scene
    camp.relayout(width, 800)
    original = [(key, rect.copy()) for key, _, rect in camp.objects()]
    camp.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=(35, 40)))
    camp.update(.15)
    camp.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2))
    assert original == [(key, rect) for key, _, rect in camp.objects()]
    for key, rect in original:
        assert pygame.Rect(0, 0, width, 800).contains(rect)
        assert camp.hit(rect.center) == key

    def click(key):
        pos = next(rect.center for item, _, rect in game.scene.objects() if item == key)
        for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            game.scene.handle(pygame.event.Event(event, pos=pos, button=1))

    click("tea")
    assert j.camp_pending == ["cards", "seals"]
    click("cards")
    assert isinstance(game.scene, RewardTable)
    game.take(game.scene.keys[0])
    game = GroveGame(Journey(j.path), ED, "oak")
    game.resume()
    click("seals")
    assert game.journey.reward_step == "seals"
    game.scene.exit()
    click("road")
    assert game.scene.leaving
    click("road")
    assert game.journey.stage == 1 and game.journey.phase == "battle"


def test_camp_keeps_unspent_activity_and_saves_elite_choice(tmp_path):
    j = Journey(tmp_path / "camp.json", seed=2)
    j.cleared = {1, 2, 3}
    j.start(4)
    g = GroveGame(j, ED)
    g.resume()
    b = g.scene.b
    b.hero.hp = 34
    b.result = "victory"
    g.battle_over(b)
    assert isinstance(g.scene, VictoryScreen)
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    g.camp_activity("seals")
    key = next(k for k in g.scene.keys if k != "relic")
    host = j.hosts(key)[0]
    partner = next((c for c in j.run.deck if c is not host), None) if key == "bond" else None
    g.take(key, host, partner)
    j = Journey(j.path)
    assert j.camp_pending == ["cards"]
    assert j.run.hp == 44
    assert any(m["key"] == key for m in j.slots(next(c for c in j.run.deck if c.uid == host.uid)))
    g = GroveGame(j, ED)
    g.resume()
    g.take(g.scene.keys[0])
    assert Journey(j.path).camp_pending == []
    g.leave_camp()
    g.scene.b.result = "victory"
    g.battle_over(g.scene.b)
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    branch = g.journey.branch_options()[0]
    g.leave_camp(branch)
    restored = Journey(j.path)
    assert restored.stage == 2 and restored.fight()["name"] == branch


@pytest.mark.parametrize(("phase", "title"), [
    ("won", "Страж повержен"),
    ("lost", "Роща погасла"),
])
def test_launcher_restores_finished_grove_run(tmp_path, phase, title):
    path = tmp_path / "grove.json"
    saved = Journey(path, seed=2)
    saved.start()
    saved.stage = len(saved.sortie.route) - 1
    fight = GroveBattle(ED, saved)
    fight.result = "victory" if phase == "won" else "defeat"
    saved.complete_battle(fight)

    game = GroveGame(Journey(path), ED)
    assert game.journey.phase == phase
    assert isinstance(game.scene, DeckJournal)
    assert game.scene.title == title
    assert len(game.scene.faces) == len(saved.run.deck)
    assert game.scene.history == saved.history


def test_moon_distance_and_charge_in_hand():
    j = Journey(None, seed=1)
    j.start()
    arrow = pick(j, "e_moon_arrow")
    j.marks[arrow.uid] = [{"key": k, "partner": None} for k in ("moon", "charge")]
    b = GroveBattle(ED, j)
    b.gain_fae(2)
    before = b.damage_preview(arrow, "main")
    assert b.held_light.pop(arrow.uid) == 2
    assert before[0] == b.damage_preview(arrow, "main")[0]+2
    b.held_light[arrow.uid] = 2
    foe = b.foes()[0]
    # Найти линию для свободного толчка на настоящей карте.
    cells = next((p, (p[0]+2,p[1]), (p[0]+3,p[1])) for p in b.c.grid.cells
                 if all(b.free((p[0]+i,p[1])) for i in range(4)))
    b.hero.cell, foe.cell, end = cells
    foe.hp = foe.max_hp = 100
    finish(b.play(arrow, "main", foe))
    assert foe.cell == end and arrow.uid not in b.held_light


def test_growing_the_seed_returns_exact_copy():
    j = Journey(None, seed=3)
    j.start()
    seed, step = pick(j, "e_thorn_seed"), pick(j, "e_basic_move")
    copies = [c for c in j.run.deck if c.cid == "e_basic_defense"]
    j.marks[seed.uid] = [{"key": "bond", "partner": copies[1].uid}]
    j.marks[step.uid] = [{"key": "care", "partner": None}]
    b = GroveBattle(ED, j)
    b.hand = [seed, step]
    b.draw_pile.clear()
    b.discard = copies[:]
    b.energy = 9
    pos = next(p for p in b.targets(seed, "main") if cheb(p, b.hero.cell) == 1)
    finish(b.play(seed, "main", pos))
    plant = b.garden.plants[0]
    assert plant.grove_origin is seed
    plant.growth = 2
    tile = next(p for p in b.targets(step, "main") if cheb(p, pos) == 1)
    finish(b.play(step, "main", tile))
    assert not plant.alive and copies[1] in b.hand and copies[0] in b.discard


def test_ordinary_replacement_and_tag_compatibility(tmp_path):
    j = original_journey(tmp_path / "old.json", seed=7)
    arrow = pick(j, "e_moon_arrow")
    j.phase = "reward"
    j.accept("moon", arrow)
    j.phase = "reward"
    j.accept("charge", arrow)
    assert j.slots(arrow) == [{"key": "charge", "partner": None}]
    assert not fits(pick(j, "e_basic_defense"), "moon")
    assert all(fits(GroveGame(j, ED).card(cid), key) for cid, key in LATE_CARDS)


@pytest.mark.parametrize("phase, unlocked", [("reward", 1), ("lost", 1), ("won", 2)])
def test_original_save_and_milestone_unlock(tmp_path, phase, unlocked):
    path = tmp_path / "grove.json"
    j = Journey(path, seed=2)
    j.start()
    step = pick(j, "e_basic_move")
    j.marks[step.uid] = [{"key": "care", "partner": None}]
    j.stage, j.phase = (4 if phase == "won" else 1), phase
    j.save()
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("level", "cleared", "legacy", "school", "reward_step"):
        del data[key]
    data["version"] = 1
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = Journey(path)
    assert (loaded.unlocked, loaded.level, loaded.phase) == (unlocked, 1, phase)
    assert loaded.legacy and loaded.stage == j.stage and loaded.slots(pick(loaded, step.cid)) == j.slots(step)
    with pytest.raises(ValueError):
        loaded.start(unlocked + 1)


def test_schools_and_free_campaign_through_checkpoints(tmp_path):
    path = tmp_path / "grove.json"
    j = Journey(path, seed=2)
    for level, seed in enumerate((1, 2, 2), 1):
        j.seed_override = seed
        assert j.unlocked == level
        j.start(level)
        route = j.sortie
        assert len(route.route) == (6, 8, 10, 15)[level-1]
        school = j.sortie
        assert [c.cid for c in j.run.deck] == list(school.starter)
        assert set(j.card_pool()) == set(school.cards + school.support + school.neutral)
        for stage in range(len(route.route)):
            b = GroveBattle(ED, j)
            if stage == 0:
                assert {c.cid for c in b.hand} == set(school.opening)
            assert j.level == level and b.fight["name"] == route.route[stage][1]
            assert bot.play_battle(b, turns=65) == "victory", (level, stage, b.turn)
            j.complete_battle(b)
            while j.phase == "reward":
                offers = j.offers()
                j = Journey(path, seed)
                assert offers == j.offers()
                key = offers[0]
                if j.reward_step == "cards":
                    # Берём доступную атаку, которую боевой бот умеет разыгрывать.
                    def attack_value(cid):
                        card = j.run.defs[cid]
                        hits = [op for op in card["main"]["do"] if op["op"] == "damage"]
                        damage = sum(op.get("n", 0) + 4*bool(op.get("per")) for op in hits)
                        return bool(hits and card["main"]["target"] in ("area", "enemy")), damage/max(1, card["cost"])
                    key = max(offers[:-1], key=attack_value)
                host = j.hosts(key)[0] if j.is_seal_offer(key) else None
                partner = next(c for c in j.run.deck if c is not host and (key == "bond" or "linked" in c.tag_ids)) if key in ("bond", "mute_knot") else None
                j.accept(key, host, partner)
        j = Journey(path)
        assert j.phase == "won" and j.cleared == set(range(1, level + 1))
        assert len(j.run.deck) == len(school.starter) + len(route.route)-1
    # Большая вылазка — бесконечный поход: 5 случайных земель по 5 боёв (25), общий пул карт и рост статов.
    j.seed_override = 3
    j.start(4)
    assert j.unlocked == 4 and len(j.sortie.route) == 25
    assert set(j.card_pool()) >= set(j.run.hero["rewards"] + j.data["cards"]["neutral"])
    assert [c.cid for c in j.run.deck] == list(j.sortie.starter)
    first = GroveBattle(ED, j)
    fight = j.fight()
    base_hp, base_dmg, _ = GroveBattle.encounter_power(j, fight.get("enemies", ()), fight.get("name", ""))
    target_hp, target_dmg = GroveBattle.free_target(j)
    assert GroveBattle.free_scale(j) == (1.0, 1.0)
    assert first.encounter_scale[0] * base_hp == pytest.approx(target_hp)
    assert first.encounter_scale[1] * base_dmg == pytest.approx(target_dmg)
    assert bot.play_battle(first, turns=65) == "victory"
    j.complete_battle(first)
    assert j.run.fight == 1 and j.phase == "reward"
    j.start(1)
    assert set(j.card_pool()) == set(SCHOOLS[0].cards + SCHOOLS[0].support + SCHOOLS[0].neutral)
    j.start(4, school=3)
    assert not j.marks and [c.cid for c in j.run.deck] == list(j.sortie.starter)


def test_big_expedition_stats_grow_every_fight_without_limit():
    j = Journey(None, 11)
    j.cleared = {1, 2, 3}
    j.start(4)
    factors = []
    for cycle in range(3):
        for stage in range(len(j.sortie.route)):
            j.cycle, j.stage = cycle, stage
            hp, damage = GroveBattle.free_scale(j)
            factors.append((hp, damage))
    assert all(hp > prev_hp and dmg > prev_dmg
               for (prev_hp, prev_dmg), (hp, dmg) in zip(factors, factors[1:]))
    assert factors[0] == (1.0, 1.0)
    # Плавный рост: каждый следующий бой даёт один и тот же небольшой шаг, без ускорения скачков.
    hp_step, dmg_step = GroveBattle.FREE_GROWTH
    for (prev_hp, prev_dmg), (hp, dmg) in zip(factors, factors[1:]):
        assert hp / prev_hp == pytest.approx(hp_step)
        assert dmg / prev_dmg == pytest.approx(dmg_step)
    assert factors[14][0] > 2.0 and factors[14][1] > 1.5
    assert factors[24][0] > 3.5 and factors[24][1] > 2.2
    assert factors[-1][0] > 50 and factors[-1][1] > 12
    # Дальше кривая уходит в бесконечность: никакая конечная сборка не переживёт рост статов.
    j.cycle = 20
    assert GroveBattle.free_scale(j)[0] > 1000
    assert GroveBattle.free_scale(j)[1] > 100
    # Учебные школы не затронуты новой кривой.
    for level, cleared, expected in ((1, set(), (1.0, 1.0)),
                                     (2, {1}, (.79, .82)),
                                     (3, {1, 2}, (.70, .75))):
        school = Journey(None, 11)
        school.cleared = cleared
        school.start(level)
        assert GroveBattle(ED, school).encounter_scale == expected


def test_free_encounters_normalized_to_smooth_curve():
    j = Journey(None, 11)
    j.cleared = {1, 2, 3}
    j.start(4)
    ref_hp, ref_dmg = GroveBattle.free_reference(j)
    assert ref_hp > 50 and ref_dmg > 10
    # Разные земли и составы на одном этапе дают одну цель по силе: нет скачков от состава.
    for stage in (0, 1, 3, 6, 12, 18, 23):
        j.stage = stage
        fight = j.fight()
        base_hp, base_dmg, _ = GroveBattle.encounter_power(j, fight.get("enemies", ()), fight.get("name", ""))
        scale = GroveBattle.free_encounter_scale(j, fight)
        target_hp, target_dmg = GroveBattle.free_target(j)
        assert scale[0] * base_hp == pytest.approx(target_hp)
        assert scale[1] * base_dmg == pytest.approx(target_dmg)
    # Босс и элита — лишь небольшой сдвиг над обычной кривой, а не двукратный скачок.
    for kind, limit in (("elite", 1.3), ("boss", 1.7)):
        kh, _ = GroveBattle.FREE_KIND[kind]
        assert kh <= limit
    # Переход между кругами непрерывен: следующий круг продолжает ту же кривую.
    j.cycle, j.stage = 0, 24
    end_hp, end_dmg = GroveBattle.free_scale(j)
    j.cycle, j.stage = 1, 0
    next_hp, next_dmg = GroveBattle.free_scale(j)
    assert next_hp / end_hp == pytest.approx(GroveBattle.FREE_GROWTH[0])
    assert next_dmg / end_dmg == pytest.approx(GroveBattle.FREE_GROWTH[1])


def test_harvest_and_exact_distance_effects():
    j = Journey(None, seed=1)
    j.start()
    seed, step = pick(j, "e_thorn_seed"), pick(j, "e_basic_move")
    for card, key in ((seed, "harvest"), (step, "poise")):
        j.marks[card.uid] = [{"key": key, "partner": None}]
    b = GroveBattle(ED, j)
    finish(b.play(seed, "main", b.targets(seed, "main")[0]))
    plant = b.garden.plants[0]
    plant.growth = 2
    count, shield = len(b.hand), b.hero.shield
    finish(b.garden.grow_plant(plant))
    assert (len(b.hand), b.hero.shield) == (count + 1, shield + 2)
    for foe in b.foes():
        foe.cell = (b.hero.cell[0]+3, b.hero.cell[1])
    finish(b.garden.after_card(step, b.hero.cell))
    assert b.poise_turn != b.turn
    b.foes()[0].cell = (b.hero.cell[0]+2, b.hero.cell[1])
    for _ in range(2):
        finish(b.garden.after_card(step, b.hero.cell))
    assert len(b.hand) == count + 2 and b.poise_turn == b.turn


def test_shift_seals_in_reward_battle_piles_and_journal(monkeypatch):
    pygame.font.init()
    j = Journey(None, seed=6)
    j.start()
    j.phase, j.reward_step = "reward", "seals"
    while "seed" not in j.offers():
        j.seed += 1
    g = GroveGame(j, ED)
    g.resume()
    keydown = lambda key: pygame.event.Event(pygame.KEYDOWN, key=key)
    g.scene.select(g.scene.keys.index("seed"))
    g.scene.handle(keydown(pygame.K_TAB))
    first = g.scene.keyboard_card
    g.scene.handle(keydown(pygame.K_TAB))
    selected = g.scene.keyboard_card
    assert selected is not first
    g.scene.handle(keydown(pygame.K_LSHIFT))
    assert isinstance(g.scene.reading, GroveInspector)
    assert g.scene.reading.marks() == ("seed",) and not j.slots(selected)
    g.scene.handle(keydown(pygame.K_t))
    assert isinstance(g.scene.reading, SealInspector)
    assert [key for key, _ in g.scene.reading.entries] == ["seed"]
    g.scene.handle(keydown(pygame.K_t))
    assert isinstance(g.scene.reading, GroveInspector)
    assert g.scene.reading.marks() == ("seed",) and not j.slots(selected)
    g.scene.handle(keydown(pygame.K_ESCAPE))
    g.scene.confirm()
    assert j.slots(selected)[0]["key"] == "seed"
    # Две печати на конкретном экземпляре и связь с другим экземпляром.
    seed, step = pick(j, "e_thorn_seed"), selected
    j.marks[seed.uid] = [{"key": "bond", "partner": step.uid}, {"key": "harvest", "partner": None}]
    g.scene.handle(keydown(pygame.K_END))
    fight = g.scene
    fight.b.hand = [seed]
    monkeypatch.setattr(fight.hv, "hit", lambda pos: seed.uid)
    fight.handle(keydown(pygame.K_LSHIFT))
    prepare_inspector(fight, "inspect")
    assert isinstance(fight.inspect, GroveInspector)
    assert fight.inspect.marks() == ("bond", "harvest")
    assert j.card_label(step) in fight.inspect.panels()[0][1]
    fight.b.discard = [step]
    fight.open_pile("discard")
    pile = g.scene
    pile.rects = pile.layout()
    pile.mouse = pile.rects[0][0].center
    pile.handle(keydown(pygame.K_LSHIFT))
    prepare_inspector(pile, "reading")
    assert pile.reading.marks() == ("seed",)
    assert any(body == j.card_label(seed) for _, body, _ in pile.reading.panels())
    journal = g.journal(lambda: None)
    journal.select(next(i for i, op in enumerate(journal.options) if op.card is seed))
    journal.inspect()
    assert journal.reading.marks() == ("bond", "harvest")
    journal.handle(keydown(pygame.K_t))
    assert isinstance(journal.reading, SealInspector)
    assert [key for key, _ in journal.reading.entries] == ["bond", "harvest"]
    journal.handle(keydown(pygame.K_t))
    assert isinstance(journal.reading, GroveInspector)
    assert journal.reading.marks() == ("bond", "harvest")


def test_forge_seals_from_blueprint_to_weapon():
    j = Journey(None, seed=3)
    j.cleared = {1, 2}
    j.start(3)
    blueprint = pick(j, "e_moon_scythe")
    j.marks[blueprint.uid].append({"key": "quench", "partner": None})
    compass = pick(j, "e_grove_compass")
    j.marks[compass.uid] = [{"key": "bellows", "partner": None}]
    b = GroveBattle(ED, j)
    finish(b.play(blueprint, "main", b.hero))
    parts = b.garden.blueprint_recipes[blueprint.cid]["parts"]
    assert sum(c.cid in parts for c in b.hand) == 1
    fae, shield = b.garden.fae(), b.hero.shield
    for _ in range(2):
        finish(b.garden.after_card(compass, b.hero))
    assert (b.garden.fae(), b.hero.shield) == (fae + 2, shield + 2)
    for pile in (b.draw_pile, b.discard):
        for c in pile[:]:
            if c.cid in parts:
                pile.remove(c)
                b.receive_card(c)
    finish(b.garden.flush_assemblies())
    weapon = next(c for c in b.hand if c.cid == "e_weapon_scythe")
    assert weapon.d["main"]["do"][-2:] == [{"op":"block","n":4}, {"op":"draw","n":1}]
    assert all(c.cid not in parts for c in b.hand)


def test_weave_seals_affect_specific_cards_in_hand_and_discard():
    j = Journey(None, seed=2)
    j.cleared = {1}
    j.start(2)
    stars, arrow, leaf, shield = (pick(j, cid) for cid in
                               ("e_twin_stars", "e_ariadne_thread", "e_fallen_leaf", "e_moon_shield"))
    j.marks[stars.uid].append({"key": "spool", "partner": None})
    b = GroveBattle(ED,j)
    b.hand = [stars, arrow, leaf, shield]
    b.discard = []
    b.draw_pile = [pick(j,"e_firefly")]
    b.energy = 1
    target = move_foe_into_leaf_range(b)
    hp = target.hp
    finish(b.play(stars, "main", b.hero))
    assert leaf in b.used and leaf not in b.hand
    assert b.energy == 0 and b.played == 2
    assert target.hp < hp and b.garden.fae() == 3
    assert b.held_light == {arrow.uid: 3} and arrow in b.hand and shield in b.hand
    finish(b.linked_play(stars))
    assert arrow in b.discard and b.held_light[arrow.uid] == 6
    damage, *_ = b.damage_preview(arrow,"main")
    b.held_light.clear()
    assert b.damage_preview(arrow,"main")[0] == damage-6


def test_quietus_plays_once_from_queued_discard():
    j = Journey(None, seed=2)
    j.cleared = {1}
    j.start(2)
    b = GroveBattle(ED, j)
    leaf = pick(j, "e_fallen_leaf")
    move_foe_into_leaf_range(b)
    b.hand.remove(leaf)
    b.place_discarded_card(leaf)
    b.queue_card_event("discarded", leaf)
    b.queue_card_event("discarded", leaf)
    energy = b.energy
    finish(b.react_card_events())
    assert b.played == 1 and b.energy == energy
    assert b.used.count(leaf) == 1 and leaf not in b.hand


@pytest.mark.parametrize("by_link", [False, True])
def test_leaf_cannot_fire_outside_range_when_discarded(by_link):
    j = Journey(None, seed=2)
    j.cleared = {1}
    j.start(2)
    b = GroveBattle(ED, j)
    leaf = pick(j, "e_fallen_leaf")
    stars = pick(j, "e_twin_stars")
    foes = b.foes()
    assert all(cheb(foe.cell, b.hero.cell) > 4 for foe in foes)
    hp = [foe.hp for foe in foes]
    b.hand = [leaf, stars] if by_link else [leaf]
    if by_link:
        finish(b.play(stars, "main", b.hero))
    else:
        finish(b.end_turn())
    assert b.quietus_count == 0
    assert [foe.hp for foe in foes] == hp


@pytest.mark.parametrize("size, angle, tilt", [
    ((1280, 800), 0, (0, 0)),
    ((1280, 800), 43, (0.7, -0.8)),
    ((960, 600), 97, (-0.9, 0.6)),
    ((1440, 900), 180, (0.4, 0.8)),
])
def test_link_attachment_follows_rendered_card_edge(size, angle, tilt):
    face = pygame.Surface((220, 320), pygame.SRCALPHA)
    anchors = ((-0.36, -0.48), (0.36, -0.48))
    for x, y in anchors:
        pygame.draw.circle(face, (255, 0, 0), (round((.5+x)*220), round((.5+y)*320)), 5)
    canvas = G.Canvas(pygame.Surface(size))
    center, scale = (640, 400), 1.16
    canvas.blit_card3d(face, center, angle, scale, tilt)
    for point in G.card_points(canvas, face.get_size(), center, angle, scale, tilt, anchors):
        x, y = map(round, canvas.pt(point))
        assert any(canvas.native.get_at((x+dx,y+dy)).r > 100
                   for dx in range(-2,3) for dy in range(-2,3))


def test_undying_enemy_is_visible_until_second_death():
    pygame.font.init()
    j = Journey(None, seed=2)
    j.cleared = {1}
    j.start(2)
    g = GroveGame(j, ED)
    g.resume()
    b, view = g.scene.b, g.scene.view
    enemy = next(u for u in b.foes() if u.undying)
    b.hurt(enemy, 999, b.hero, "hp_cost")
    assert enemy.alive and enemy.risen
    first = next(e for e in reversed(b.c.events) if e["t"] == "death")
    assert first["rises"]
    view.consume([first])
    assert enemy.id not in view.gone
    b.hurt(enemy, 999, b.hero, "hp_cost")
    assert not enemy.alive
    second = next(e for e in reversed(b.c.events) if e["t"] == "death")
    assert not second["rises"]
    view.consume([second])
    assert enemy.id in view.gone


def test_pollination_and_trail_on_grid():
    j = Journey(None, seed=2)
    j.start()
    seed, flower, step = (pick(j,cid) for cid in ("e_thorn_seed","e_moon_flower","e_basic_move"))
    j.marks[seed.uid] = [{"key":"pollen_chain", "partner":None}]
    j.marks[step.uid] = [{"key":"trail","partner":None}]
    b = GroveBattle(ED,j)
    a,bcell = [p for p in b.targets(seed,"main") if cheb(p,b.hero.cell)==1][:2]
    b.run_relics.active_card = seed
    first = b.garden.spawn_plant("thorn_seed",a)
    b.run_relics.active_card = flower
    other = b.garden.spawn_plant("moon_flower",bcell)
    start = other.growth
    finish(b.garden.mature(first))
    assert other.growth == start+1
    spell = pick(j,"e_moon_arrow")
    b.hand = [step]
    b.discard = [spell]
    finish(b.garden.after_card(step,b.hero.cell))
    assert spell in b.hand and spell not in b.discard
    b.hand.remove(spell)
    b.discard.append(spell)
    finish(b.garden.after_card(step,b.hero.cell))
    assert spell in b.discard


@pytest.mark.parametrize("width", [1280, 1911])
def test_table_objects_and_packet_checkpoint(tmp_path, width):
    j = Journey(tmp_path/"packet.json", seed=11)
    j.cleared = {1, 2, 3}
    game = GroveGame(j, ED, "oak")

    def click(rect):
        for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            game.scene.handle(pygame.event.Event(event, pos=rect.center, button=1))

    def choose(i):
        scene = game.scene
        scene.relayout(width, 800)
        for n, r in enumerate(scene.regions):
            assert scene.hit(r.center) == n
        click(scene.regions[i])
        assert scene.index == i and game.scene is scene
        click(scene.CONFIRM)

    # Совместимость с сохранёнными походами до случайного драфта.
    game.choose_school()
    click(game.scene.deck_button)
    faces = game.scene.collection_faces(game.scene.current())
    assert len(faces) == 10 and not any(marks for _, (_, marks) in faces)
    click(faces[0][0])
    assert game.scene.reading
    game.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    click(game.scene.close)
    choose(2)
    assert not j.marks and j.school == 3
    game.scene.b.result = "victory"
    game.battle_over(game.scene.b)
    assert isinstance(game.scene, VictoryScreen)
    game.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    game.camp_activity("cards")
    assert j.offers()[0] == "e_moon_scythe"
    game.take("skip")
    game.leave_camp()
    game.scene.b.result = "victory"
    game.battle_over(game.scene.b)
    assert isinstance(game.scene, VictoryScreen)
    game.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    game.camp_activity("cards")
    choose(1)
    assert j.school == 2 and len(set(j.offers()[:-1]) & set(SCHOOLS[1].cards)) == 2
    saved = Journey(j.path)
    resumed = GroveGame(saved, ED, "oak")
    resumed.resume()
    resumed.camp_activity("cards")
    assert isinstance(resumed.scene, RewardTable) and saved.offers() == j.offers()
    with pytest.raises(ValueError):
        saved.open_packet(1)


def test_big_expedition_available_from_start(tmp_path):
    j = Journey(tmp_path / "fresh.json", seed=11)
    g = GroveGame(j, ED)
    assert j.level == 1 and j.phase == "new"
    assert j.level_available(4) and not j.level_available(2) and not j.level_available(3)
    g.expeditions()
    opts = g.scene.options
    assert opts[0].action is not None and opts[1].action is None and opts[2].action is None
    assert opts[3].action is not None and "Большая вылазка" in opts[3].label
    g.scene.select(3)
    g.scene.confirm()
    assert j.level == 4 and j.phase == "draft" and j.voyage
    assert isinstance(g.scene, Table)


def test_free_school_selection_exchange_and_all_seals(tmp_path):
    j = Journey(tmp_path/"free.json", seed=3)
    g = GroveGame(j,ED)
    g.scene.select(3)
    assert g.scene.current().action is not None
    assert j.level_available(4) and not j.level_available(2)
    j.cleared = {1,2,3}
    g.choose_school()
    g.scene.select(1)
    g.scene.confirm()
    assert j.school == 2 and g.scene.b.garden
    j.phase = "reward"
    g.rewards()
    incoming = j.offers()[0]
    old = g.scene.deck[0]
    g.scene.apply_to(old)
    assert len(j.run.deck) == 10 and old not in j.run.deck and pick(j,incoming)
    resumed = Journey(j.path)
    assert resumed.reward_step == "seals" and resumed.school == 2 and resumed.offers() == j.offers()
    # Полная колода содержит носителя каждой из печатей. Любая из них достижима в обычной награде.
    for cid in j.card_pool():
        if not any(c.cid == cid for c in j.run.deck):
            j.run.take(M.Card(cid,j.run.defs))
    possible = set()
    for seed in range(160):
        j.seed = seed
        possible.update(j.offers())
    from grove.run import ELF_SEALS
    assert possible >= set(ELF_SEALS)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_school_deals_show_alternatives_and_remember_skips(tmp_path, level):
    j = Journey(tmp_path/"deck.json", seed=3)
    j.cleared = {1, 2, 3}
    j.start(level)
    school = j.sortie
    seen = set()
    for stage in range(len(school.route)-1):
        j.phase, j.reward_step = "reward", "cards"
        choices = j.offers()[:-1]
        assert len(set(choices)) == 4
        assert len(set(choices) & set(school.cards)) == 2
        assert len(set(choices) & set(school.support)) == 1
        assert len(set(choices) & set(school.neutral)) == 1
        if stage < 8:
            assert seen.isdisjoint(choices)
        seen.update(choices)
        j.accept("skip")
        if j.phase == "reward":
            j.accept("skip")
        j = Journey(j.path)
    assert len(seen) == min(2*(len(school.route)-1),len(school.cards)) + min(len(school.route)-1,8) + len(school.route)-1


def test_neutral_charge_can_be_added_or_exchanged():
    j = Journey(None, seed=2)
    j.cleared = {1, 2}
    j.start(3)
    j.phase = "reward"
    while "charge" not in j.offers():
        j.seed += 1
    g = GroveGame(j, ED)
    g.rewards()
    table = g.scene
    table.select(table.keys.index("charge"))
    assert table.options[table.index].card.name == j.run.defs["charge"]["name"]
    old = table.deck[0]
    table.apply_to(old)
    assert pick(j, "charge") and old not in j.run.deck
    assert "cards/charge" in j.shown and "seals/charge" not in j.shown


def test_drag_seal_onto_exact_copy_and_pick_slot():
    j = Journey(None, seed=1)
    j.start()
    j.phase, j.reward_step = "reward", "seals"
    plants = [pick(j, "e_thorn_seed"), pick(j, "e_moon_flower")]
    target = plants[1]
    j.marks[target.uid] = [{"key": k, "partner": None} for k in ("harvest", "canopy")]
    while "seed" not in j.offers():
        j.seed += 1
    g = GroveGame(j, ED)
    g.rewards()
    table = g.scene
    pos = table.layout()[table.keys.index("seed")][0].center
    assert len(table.cards()) == len(j.run.deck)
    def drag(card):
        end = next(r.center for r,c in table.cards() if c is card)
        for event,kw in ((pygame.MOUSEBUTTONDOWN, dict(pos=pos,button=1)),
                         (pygame.MOUSEMOTION, dict(pos=end)), (pygame.MOUSEBUTTONUP, dict(pos=end,button=1))):
            table.handle(pygame.event.Event(event, **kw))
    drag(pick(j, "e_basic_attack"))
    assert g.scene is table and table.host is None
    drag(target)
    assert table.step == "replace" and len(j.slots(target)) == 2
    for rect in (table.slot_rect(1), table.ACTION):
        table.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=rect.center,button=1))
        table.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=rect.center,button=1))
    assert [m["key"] for m in j.slots(target)] == ["harvest", "seed"]
    assert not j.slots(plants[0])
