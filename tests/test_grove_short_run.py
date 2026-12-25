"""Короткий забег: 5 боёв, среда Болота, награды и видимая следующая угроза."""
from copy import deepcopy
import json

import pygame

from deck import model as M
from deck.battle import finish
from grove.elf_game import ElfGame
from grove.elf_lobby import ElfHome
from grove.puzzle import HERO_BUCKETS
from grove.run import Journey
from grove.short_env import ShortBattle
from grove.short_run import (SHORT_BOSSES, SHORT_ELITES, SHORT_FAMILIES, SHORT_IDEAS, SHORT_NODES,
                             ShortJourney, short_ideas, short_offers, short_plan)
from grove.short_screens import (ShortFight, ShortReward, ShortResult, ShortStart, feature_summary)
from tests.test_expedition import ED
from tests.test_grove_fixes import paint, ready_pygame


def battle_for(node_key, hero="elf", idea=0, seed=1000):
    sj = ShortJourney(hero, seed)
    sj.choose_idea(idea)
    nodes = [deepcopy(SHORT_NODES[node_key]), deepcopy(SHORT_NODES["poachers"]),
             deepcopy(SHORT_NODES["spore_grove"]), deepcopy(SHORT_NODES["horror_lair"]),
             deepcopy(SHORT_NODES["slime_throne"])]
    sj.short_route = tuple(nodes)
    sj.short_stage = 0
    sj.begin_battle()
    return sj, ShortBattle(ED, sj)


def test_short_plans_nodes_features_and_ideas():
    maps = {e["id"]: e for e in ED.encounters}
    enemies = json.load(open("data/deck/enemies.json", encoding="utf-8"))["enemies"]
    for key, node in SHORT_NODES.items():
        rows = maps[node["map"]]["map"]
        w, h = len(rows[0]), len(rows)

        def passable(p):
            x, y = p
            return 0 <= x < w and 0 <= y < h and rows[y][x] not in "=#^"

        assert passable(node["hero"]), key
        occupied = {tuple(node["hero"])}
        for eid, pos in node["enemies"]:
            assert eid in enemies and passable(pos) and tuple(pos) not in occupied, (key, eid, pos)
            occupied.add(tuple(pos))
        assert 2 <= len(node["features"]) <= (4 if node["kind"] != "battle" else 3), key
        for feat in node["features"]:
            if feat["kind"] == "prop":
                assert feat["object"] in ED.objects
            else:
                assert feat["kind"] in ("reeds", "oil", "poison", "fog", "briar", "cracks")
            for p in feat["cells"]:
                assert passable(p) and tuple(p) not in occupied, (key, feat, p)
                if feat["kind"] == "prop":
                    occupied.add(tuple(p))
        assert node["title"] and node["hint"] and node["env_short"]
        assert feature_summary(node)

    for seed in range(1000, 1020):
        plan = short_plan(seed)
        assert len(plan) == 5 and [n["kind"] for n in plan] == ["battle", "battle", "battle", "elite", "boss"]
        assert len({n["family"] for n in plan[:3]}) == 3
        assert plan[3]["key"] in SHORT_ELITES and plan[4]["key"] in SHORT_BOSSES
        assert tuple(plan[i]["family"] for i in range(3))
        assert {n["key"] for n in plan[:3]} <= {n for fam in SHORT_FAMILIES for n in fam}

    for hero in ("elf", "pyro", "merc", "hunter"):
        j = Journey(None, 7, hero)
        defs = j.data["cards"]["cards"]
        ideas = short_ideas(hero)
        assert len(ideas) == 3
        for idea in ideas:
            assert len(idea["cards"]) == 3 and all(cid in defs for cid in idea["cards"])
            bucket_ids = {cid for bucket in HERO_BUCKETS[hero] for cid in bucket}
            assert set(idea["cards"]) <= bucket_ids
        offers = short_offers(4242, hero)
        assert len(offers) == 4 and all(len(o) == 3 and len(set(o)) == 3 for o in offers)
        for o in offers:
            assert all(cid in defs for cid in o)


def test_short_environment_reeds_fire_and_objects():
    sj, b = battle_for("fire_nest")
    oil = next(u for u in b.c.units if u.alive and u.proto_id == "barrel_oil")
    powder = next(u for u in b.c.units if u.alive and u.proto_id == "barrel_powder")
    reeds = [(1, 1), (1, 2), (2, 2)]
    assert all(b.c.grid.get(p).hazard == "reeds" for p in reeds)
    before = [(f, f.hp) for f in b.foes()]
    assert before and all(hp > 0 for _, hp in before)
    b.set_surface((5, 4), "fire")              # огонь у бочки с маслом
    assert not oil.alive and not powder.alive   # масло вспыхнуло, порох сдетонировал
    assert all(b.c.grid.get(p).hazard == "fire" for p in reeds)
    assert any(not f.alive or f.hp < hp for f, hp in before)


def test_short_reeds_conceal_shot_and_push_breaks_barrel():
    sj, b = battle_for("reed_watch")
    cell = next(p for p, c in b.c.grid.cells.items()
                if c.hazard == "reeds" and c.passable and c.terrain != "water")
    b.c._place(b.hero, cell, 0.0)
    b.hero.ds["shield"] = 0
    hp = b.hero.hp
    b.hurt(b.hero, 10, b.foes()[0], "shot")
    assert b.concealed(b.hero) and b.hero.hp == hp - 5

    sj2, b2 = battle_for("rivals_patrol")
    oil = next(u for u in b2.c.units if u.alive and u.proto_id == "barrel_oil")
    hero = b2.hero
    foe = b2.foes()[0]
    b2.c._place(hero, (5, 2), 0.0)
    b2.c._place(foe, (5, 3), 0.0)
    finish(b2.push(hero, foe, 1))
    assert not oil.alive
    assert b2.c.grid.get((5, 4)).hazard == "oil"


def test_short_friendly_fire_zone_hits_enemy():
    sj, b = battle_for("horror_lair")
    assert any(m.get("friendly_fire") for m in sj.data["enemies"]["enemies"]["bog_horror"]["cycle"])
    horror = next(f for f in b.foes() if f.eid == "bog_horror")
    beetle = next(f for f in b.foes() if f.eid == "beetle")
    b.c._place(beetle, (7, 2), 0.0)
    hp = beetle.hp
    horror.intent = {"kind": "zone", "name": "Размах", "dmg": 10, "shape": "self", "r": 1,
                     "cells": [(7, 2)], "friendly_fire": True}
    finish(b.act(horror))
    assert beetle.hp < hp


def test_short_run_flow_reward_threat_and_result(tmp_path):
    ready_pygame()
    path = tmp_path / "short.json"
    j = Journey(path, 7, "elf")
    game = ElfGame(j, ED)
    assert isinstance(game.scene, ElfHome)
    assert len(game.scene.rows) == 7
    row = next(i for i, r in enumerate(game.scene.rows) if r[0] == "Короткий забег")
    game.scene.activate(row)
    start = game.scene
    assert isinstance(start, ShortStart) and len(start.ideas) == 3
    assert isinstance(game.journey, ShortJourney) and game._short_real is j
    seed = game.journey.short_seed
    paint(start)
    start.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2))
    assert game.journey.short_idea["name"] == SHORT_IDEAS["elf"][1]["name"]
    assert len(game.journey.short_deck_ids) == 8
    for stage in range(5):
        fight = game.scene
        assert isinstance(fight, ShortFight)
        assert game.journey.current_node()["title"] in fight.b.fight["name"]
        if stage == 0:
            assert any("Среда:" in text for text, _ in fight.mechanics_lines())
            b = fight.b
            # среда реально расставлена в бою
            assert any(c.hazard in ("reeds", "poison", "fog", "oil") for c in b.c.grid.cells.values()) or \
                any(getattr(u, "obj", None) for u in b.c.units if u.alive)
        b = fight.b
        b.result = "victory"
        b.hero.hp = max(1, b.hero.hp)
        b.battle_stats.update(damage=30, taken=8, blocked=4, played=6, kills=len(b.foes()))
        game.battle_over(b)
        if stage < 4:
            reward = game.scene
            assert isinstance(reward, ShortReward)
            assert reward.next_index == stage + 1
            assert reward.next_node is game.journey.short_route[stage + 1]
            assert game.journey.phase == "reward"
            assert len(game.journey.short_deck_ids) == 8 + stage
            paint(reward)
            offer = reward.offers[0]
            reward.take(0)
            assert game.journey.short_deck_ids[-1] == offer
            assert game.journey.short_stage == stage + 1
            assert isinstance(game.scene, ShortFight)
        else:
            result = game.scene
            assert isinstance(result, ShortResult) and result.won and result.wins == 5
            assert len(game.journey.short_deck_ids) == 12
            paint(result)
    assert not path.exists()  # забег не пишет в сохранение
    result.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    assert isinstance(game.scene, ShortStart) and game.journey.short_seed == seed
    game.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert isinstance(game.scene, ElfHome) and game.journey is j and game._short_real is None
    assert not path.exists()


def test_short_run_defeat_and_gallery_shortcut(tmp_path):
    ready_pygame()
    j = Journey(tmp_path / "gallery-short.json", 7, "elf")
    game = ElfGame(j, ED)
    game.heroes()
    gallery = game.scene
    paint(gallery)
    gallery.select(gallery.options.index("pyro"))
    for et in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        gallery.handle(pygame.event.Event(et, button=1, pos=gallery.short_rect.center))
    start = game.scene
    assert isinstance(start, ShortStart) and game.journey.short_hero == "pyro"
    assert game.journey.short and game._short_real is game.profiles["pyro"]
    start.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1))
    fight = game.scene
    assert isinstance(fight, ShortFight) and fight.b.hero.name == "Пиромантка"
    paint(fight)
    b = fight.b
    b.result = "defeat"
    b.hero.hp = 0
    b.battle_stats.update(damage=12, taken=30, blocked=2, played=2, kills=0)
    game.battle_over(b)
    result = game.scene
    assert isinstance(result, ShortResult) and not result.won and result.primary == "retry"
    paint(result)
    result.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert isinstance(game.scene, ShortStart) and game.journey.short_seed == result.short.short_seed
    game.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert game.journey is game.profiles["pyro"] and game._short_real is None
    assert game.scene is not None and not isinstance(game.scene, (ShortStart, ShortFight, ShortReward, ShortResult))


def test_short_all_heroes_battle_startup():
    for hero in ("elf", "pyro", "merc", "hunter"):
        for key in ("fire_nest", "spore_grove", "slime_throne", "toad_court"):
            sj, b = battle_for(key, hero=hero)
            assert sj.hero == hero and b.hero and b.foes()
            assert b.hero.max_hp > 0
