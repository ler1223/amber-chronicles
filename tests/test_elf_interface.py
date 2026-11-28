import pygame
import pytest

from deck import elf_ui, model as M
from deck.game import DescentGame
from deck.hints import Hints
from deck.ui import BattleScreen
from test_deck import card, hero_battle, put
from tests.test_expedition import ED
from ui import elf_spells
from ui.elf_stars import Constellation


def test_garden_hud_tracks_live_plants_and_ring_duration(monkeypatch):
    game = DescentGame(seed=3, gd=ED)
    battle, game.run = hero_battle("elf")
    garden = battle.garden
    a, b, c, *_ = [cell for cell in battle.c.grid.cells if battle.free(cell)]
    tree = garden.spawn_plant("world_tree", a, 1)
    seed = garden.spawn_plant("thorn_seed", b, 2)
    removed = garden.spawn_plant("moon_flower", c, 0)
    removed.alive = False
    garden.rings.append({"cells": {a}, "turns": 1, "cell": a})
    battle.hero.ds["fae"] = 6

    assert elf_ui.plant_progress(garden, tree) == (5, 3, True)
    screen = BattleScreen(game, battle)
    surface = pygame.Surface((1280, 800))
    screen.ui_hidden = False
    screen.draw_mechanic(surface, 14, 516)
    assert [plant for _, plant in screen.garden_rows] == [seed, tree]

    calls = []
    monkeypatch.setattr(elf_ui, "draw_plant", lambda *args: calls.append(args[-1]))
    screen.mouse = screen.garden_rows[1][0].center
    screen.draw_unit_hud(surface, tree)
    assert calls == [True]

    battle.hero.ds["fae"] = 5
    assert elf_ui.plant_progress(garden, tree) == (5, 4, False)


def attack_preview(screen, opacity=70):
    hints = Hints()
    screen.collect_hints(hints)
    return {corners[0] for corners, color in hints.fills if color == (255, 140, 60, opacity)}


@pytest.mark.parametrize("cid, label", [("e_constellation", "Раннее созвездие"), ("e_fae_roar", "Ранний рёв")])
def test_fae_attack_preview_expands_at_the_active_threshold(monkeypatch, cid, label):
    game = DescentGame(seed=3, gd=ED)
    battle, game.run = hero_battle("elf")
    battle.energy = 9
    screen = BattleScreen(game, battle)
    center = battle.hero.cell
    cast = card(battle, cid)
    target = center if cid == "e_constellation" else None
    monkeypatch.setattr(screen, "aim", lambda: (target, False))
    option = next(i for i, opt in enumerate(cast.d["growth"][0]["options"]) if opt["label"] == label)
    early = M.Card(cid, battle.run.defs, picks=[option])
    battle.hand.append(early)

    grid = battle.c.grid
    inner = set(grid.in_radius(center, 1)) & grid.cells.keys()
    outer = set(grid.in_radius(center, 2)) & grid.cells.keys()
    for selected, threshold in [(cast, 6), (early, 5)]:
        screen.sel = (selected, "main")
        battle.hero.ds["fae"] = threshold - 1
        assert attack_preview(screen) == inner
        battle.hero.ds["fae"] = threshold
        if cid == "e_fae_roar" and selected is early:
            assert attack_preview(screen) == inner
            assert attack_preview(screen, opacity=30) == outer  # внешний радиус накладывает уязвимость
        else:
            assert attack_preview(screen) == outer


def test_moon_arrow_preview_stops_at_the_first_blocked_cell(monkeypatch):
    game = DescentGame(seed=3, gd=ED)
    battle, game.run = hero_battle("elf")
    screen = BattleScreen(game, battle)
    x, y = battle.hero.cell
    ahead = [(x + dx, y) for dx in range(1, 5)]
    target = battle.foes()[0]
    put(battle, target, ahead[0])
    for cell in ahead:
        battle.c.grid.cells[cell].passable = True
    battle.c.grid.cells[ahead[2]].passable = False
    screen.sel = (card(battle, "e_moon_arrow"), "main")
    monkeypatch.setattr(screen, "aim", lambda: (target, False))

    battle.hero.ds["fae"] = 5
    assert attack_preview(screen) == set()
    battle.hero.ds["fae"] = 6
    assert attack_preview(screen) == set(ahead[:2])


def test_constellation_casts_cycle_separately_at_the_upgrade_threshold():
    game = DescentGame(seed=3, gd=ED)
    battle, game.run = hero_battle("elf")
    screen = BattleScreen(game, battle)
    view = screen.view
    center = battle.hero.cell
    patterns = {4: [], 5: []}
    base = M.Card("e_constellation", battle.run.defs)
    option = next(i for i, opt in enumerate(base.d["growth"][0]["options"])
                  if opt["label"] == "Раннее созвездие")

    for _ in range(5):
        for fae in patterns:
            cast = M.Card(base.cid, battle.run.defs, picks=[option])
            battle.hand = [cast]
            battle.energy = 9
            battle.hero.ds["fae"] = fae
            screen.fire(cast, "main", center)
            screen.update(1 / 60)
            cue = next(cue for cue in view.vfx.cues if isinstance(cue, Constellation))
            patterns[fae].append(cue.pattern.name)
            assert cue.empowered == (fae == 5)
            radius = 2 if cue.empowered else 1
            assert set(cue.cells) == set(battle.c.grid.in_radius(center, radius))
            for _ in range(120):
                if not screen.busy and cue not in view.vfx.cues:
                    break
                screen.update(1 / 60)
            assert not screen.busy and cue not in view.vfx.cues

    assert set(patterns[4][:4]) == {"Кассиопея", "Лира", "Треугольник", "Южный Крест"}
    assert set(patterns[5][:4]) == {"Орион", "Лебедь", "Северная Корона", "Скорпион"}
    assert all(names[3] != names[4] for names in patterns.values())


@pytest.mark.parametrize("fae, radius", [(3, 1), (6, 2)])
def test_constellation_bursts_at_its_stars_and_flashes_only_hit_cells(monkeypatch, fae, radius):
    game = DescentGame(seed=3, gd=ED)
    battle, game.run = hero_battle("elf")
    screen = BattleScreen(game, battle)
    cast = card(battle, "e_constellation")
    center = (battle.hero.cell[0] + 1, battle.hero.cell[1] + 1)
    inside, outer = battle.foes()[:2]
    put(battle, inside, center)
    put(battle, outer, (center[0] + 2, center[1]))
    inside.hp = inside.max_hp = outer.hp = outer.max_hp = 100
    battle.hero.ds["fae"] = fae
    bursts = []
    monkeypatch.setattr(elf_spells, "_strike", lambda view, point, *args, **opts: bursts.append((point, opts["debris"])))

    def flashed_cells():
        hints = Hints()
        screen.collect_hints(hints)
        return {tuple(map(int, corners[0])) for corners, color in hints.fills if color[:3] == (173, 112, 255)}

    screen.fire(cast, "main", center)
    screen.update(1 / 60)
    world = screen.view.vfx
    cue = next(cue for cue in world.cues if isinstance(cue, Constellation))
    assert not bursts and not flashed_cells()
    for _ in range(60):
        screen.update(1 / 60)
        if bursts:
            break
    assert bursts == [(point, False) for point in cue.star_points()]
    assert flashed_cells() == set(battle.c.grid.in_radius(center, radius))

    for _ in range(60):
        screen.update(1 / 60)
    assert bursts == [(point, False) for point in cue.star_points()]
    assert not flashed_cells()
    assert inside.hp < 100
    assert (outer.hp < 100) == (radius == 2)
