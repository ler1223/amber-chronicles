"""Размеры фигурок и объектов в бою «Спуска» (ui/unit_sizes.py, ui/sprites.py)."""
from types import SimpleNamespace

import pygame

from deck import model as M
from deck.fae import BEASTS, PLANTS
from deck.game import DescentGame
from deck.ui import BattleScreen
from sim.combat import ENEMY
from test_deck import put
from tests.test_expedition import ED
from ui import settings
from ui.sprites import SpriteBank
from ui.unit_sizes import ALLY_H, BEAST_H, FORM_H, OBJECT_H, PLANT_H, WORLD_TREE_H, height


def _screen(hero="elf"):
    run = M.Run(seed=1, hero=hero)
    from deck.battle import Battle
    battle = Battle(ED, run, run.fights[0], seed=1)
    game = DescentGame(seed=1, gd=ED)
    game.run = run
    return battle, BattleScreen(game, battle)


def _clear_foes(battle):
    for u in list(battle.c.units):
        if u is not battle.hero and not u.obj:
            battle.c.units.remove(u)


def _spawn_enemy(battle, eid, cell=(1, 1)):
    d = battle.edefs[eid]
    proto = dict(ED.enemies[d["sprite"]])
    u = battle.c._spawn(ENEMY, d["sprite"], proto, cell)
    battle._setup(u, d, eid=eid)
    return u


def test_heroes_keep_standard_height():
    for hero in ("merc", "hunter", "pyro", "elf"):
        battle, screen = _screen(hero)
        assert screen.view.unit_sizes is True
        img = screen.view.sprite_of(battle.hero)
        assert img.get_height() == 64
        assert height(battle.hero) == 64


def test_bear_is_bigger_than_hero_and_beasts_are_proportional():
    battle, screen = _screen("elf")
    _clear_foes(battle)
    put(battle, battle.hero, (5, 3))
    sizes = {}
    for kind in BEASTS:
        put(battle, battle.hero, (5, 3))
        u = battle.garden.summon_beast(kind)
        assert u is not None, kind
        sizes[kind] = screen.view.sprite_of(u).get_height()
        # освобождаем клетку для следующего зверя
        battle.c.units.remove(u)
        battle.garden.beasts.pop(kind, None)
    assert sizes["bear"] == BEAST_H["bear"] >= 90
    assert sizes["bear"] > sizes["wolf"] > sizes["owl"]
    assert sizes["deer"] >= sizes["boar"] > sizes["owl"]
    assert sizes["snake"] > sizes["owl"]
    assert FORM_H["bear"] == BEAST_H["bear"]
    assert screen.view.sprite_of(battle.hero).get_height() < sizes["bear"]


def test_plant_stages_grow_and_world_tree_reaches_two_cells():
    battle, screen = _screen("elf")
    _clear_foes(battle)
    seen = {}
    for sid, spec in PLANTS.items():
        p = battle.garden.spawn_plant(sid, (1, 1), growth=0)
        hs = []
        for stage in range(spec["grow"] + 1):
            p.growth = stage
            img = screen.view.sprite_of(p)
            assert img.get_height() == round(height(p))
            hs.append(img.get_height())
        assert hs == sorted(hs) and len(set(hs)) == len(hs), (sid, hs)
        seen[sid] = hs
        battle.c.units.remove(p)
        battle.garden.plants.remove(p)
    tree = seen["world_tree"]
    assert len(tree) == len(WORLD_TREE_H) == 6
    assert tree[-1] >= 132                               # взрослое древо — примерно 2×2 клетки
    assert tree[-1] > max(seen[sid][-1] for sid in seen if sid != "world_tree")
    assert seen["living_hedge"][-1] == PLANT_H["living_hedge"]
    assert seen["glowing_moss"][-1] < seen["crusher_root"][-1]
    # взрослое мировое древо шириной почти в две клетки (≈2×2)
    p = battle.garden.spawn_plant("world_tree", (2, 2), growth=5)
    tree_img = screen.view.sprite_of(p)
    assert tree_img.get_width() >= 132 and tree_img.get_width() >= 0.9 * tree_img.get_height()


def test_mature_hedge_and_wall_share_size_and_sprite():
    from deck.battle import finish

    battle, screen = _screen("elf")
    _clear_foes(battle)
    hedge = battle.garden.spawn_plant("living_hedge", (3, 3), growth=2)
    mature_art = screen.view.sprite_of(hedge)
    finish(battle.garden.mature(hedge))
    wall = battle.garden.walls[-1]
    wall_art = screen.view.sprite_of(wall)
    assert height(hedge) == height(wall) == PLANT_H["living_hedge"]
    assert wall_art.get_height() == mature_art.get_height() == PLANT_H["living_hedge"]
    assert pygame.image.tobytes(mature_art, "RGBA") == pygame.image.tobytes(wall_art, "RGBA")


def test_forest_plant_and_companion_sizes():
    f = lambda **kw: SimpleNamespace(**kw)  # noqa: E731
    assert height(f(obj={"growth_art": ("forest_mirror", 2)}, growth=0, alive=True)) < \
        height(f(obj={"growth_art": ("forest_mirror", 2)}, growth=2, alive=True)) == 72
    assert height(f(obj={"growth_art": ("forest_seed", 1)}, growth=1, alive=True)) == 64
    assert height(f(obj={}, beast="magpie", proto_id="forest_magpie")) == 44
    assert height(f(obj={}, beast="hopper", proto_id="forest_hopper")) == 38


def test_every_deck_enemy_has_intended_size():
    battle, screen = _screen("elf")
    _clear_foes(battle)
    sizes = {}
    for eid, d in battle.edefs.items():
        u = _spawn_enemy(battle, eid)
        img = screen.view.sprite_of(u)
        assert img.get_height() == round(height(u)), eid
        sizes[eid] = img.get_height()
        battle.c.units.remove(u)
    # 48-пиксельные исходники элит больше не сжимаются до 48 px
    assert sizes["old_tooth"] >= 74 and sizes["bell_ringer"] >= 80
    assert sizes["slime_small"] < sizes["slime"] < sizes["old_tooth"] < sizes["frost_giant"]
    assert sizes["crypt_abbot"] >= 96 and sizes["slime_king"] >= 88
    assert sizes["crucible_titan"] > sizes["forge_lord"] > sizes["death_knight"]
    assert sizes["ice_witch"] == 60
    assert sizes["old_tooth"] > 64 and sizes["rust_captain"] > 64


def test_trial_guards_have_unique_sizes():
    battle, screen = _screen("elf")
    _clear_foes(battle)
    from grove.trials import TRIAL_ENEMIES
    battle.edefs = {**battle.edefs, **TRIAL_ENEMIES}
    got = {}
    for eid in TRIAL_ENEMIES:
        u = _spawn_enemy(battle, eid)
        got[eid] = screen.view.sprite_of(u).get_height()
        battle.c.units.remove(u)
    assert got["trial_root"] < got["trial_clock"] < got["trial_heart"] < got["trial_endless"]


def test_field_objects_are_sized_by_kind():
    battle, screen = _screen("elf")
    _clear_foes(battle)
    sizes = {}
    for oid in OBJECT_H:
        if oid in ("ballista", "ballista_loaded"):      # ставятся картами, не из data/objects.json
            continue
        o = battle.c.spawn_object(oid, (2, 2))
        battle._setup(o, {"name": o.name, "hp": o.max_hp})
        img = screen.view.sprite_of(o)
        assert img.get_height() == round(height(o)), oid
        sizes[oid] = img.get_height()
        battle.c.units.remove(o)
    assert height(SimpleNamespace(obj={"id": "ballista"}, proto_id="ballista")) == 64
    assert sizes["barrel_powder"] < sizes["barrel_big"]
    assert sizes["barrel_powder"] < sizes["cart"] < sizes["raider_tent"]
    assert sizes["boulder"] < sizes["glow_tree"]
    assert sizes["bone_wall"] < sizes["sky_bridge"]
    assert 30 <= min(sizes.values()) and max(sizes.values()) <= 90


def test_ally_sizes_and_fallback():
    for pid, h in ALLY_H.items():
        assert 36 <= h <= 120, pid
    assert height(SimpleNamespace(team="player", summon=True, proto_id="spirit_tree", proto={}, obj=None)) == 70
    assert height(SimpleNamespace(team="player", summon=True, proto_id="totem_storm", proto={}, obj=None)) == 60
    assert height(SimpleNamespace(team="player", summon=True, proto_id="ent", proto={}, obj=None)) == 84
    assert height(SimpleNamespace(team="player", summon=True, proto_id="unknown", proto={}, obj=None)) == 60
    assert height(SimpleNamespace(team="enemy", eid="ice_witch", proto_id="ice_witch", proto={}, obj=None)) == 60


def test_sprite_bank_scales_to_exact_height():
    bank = SpriteBank()
    old = settings.SETTINGS.get("sprite_res", 32)
    try:
        for detail in (16, 32, 64, 128):
            settings.SETTINGS["sprite_res"] = detail
            bank.cache.clear()
            img = bank.get(["old_tooth"], "melee", (200, 180, 150), height=92)
            assert img.get_height() == 92
            assert img.get_bounding_rect(1).height == img.get_height()     # прозрачные поля обрезаны
            tree = bank.get(["elf_plants/world_tree_5"], "object", (120, 200, 120), height=164)
            assert tree.get_height() == 164
            # без height — прежнее поведение (обычный 64, босс 96 при базовом наборе)
            assert bank.get(["warrior"], "warrior", (200, 90, 60)).get_height() == 64
            if detail == 32:
                assert bank.get(["warrior"], "warrior", (200, 90, 60), boss=True).get_height() == 96
    finally:
        settings.SETTINGS["sprite_res"] = old
