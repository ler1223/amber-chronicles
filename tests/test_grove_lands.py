"""«Большая вылазка»: пять земель в случайном порядке, две новые земли и их стражи."""
import pygame

from deck import model as M
from grove import panels
from grove.run import Journey
from grove.trails import LAND_BY_ID, LANDS, free_encounters, free_plan
from tests.test_expedition import ED


def test_free_plan_contains_all_five_lands_in_random_order():
    plans = [free_plan(seed) for seed in range(30)]
    orders = {tuple(block.land.id for block in plan) for plan in plans}
    assert all(len(plan) == 5 and {b.land.id for b in plan} == set(LAND_BY_ID) for plan in plans)
    assert len(orders) > 6
    firsts = {order[0] for order in orders}
    assert {"swamp", "crypt", "forge", "pass", "steppe"} <= firsts
    for plan in plans:
        assert len({b.land.id for b in plan}) == 5
        for block in plan:
            assert [e[0] for e in block.encounters] == ["battle", "battle", "elite", "battle", "boss"]
            assert len(block.elites) == 2
            assert block.encounters[2][1] == block.elites[0][1]
    assert len(free_encounters(7)) == 25
    assert len(free_encounters(7)) == len(free_encounters(8)) == 25


def test_every_land_encounter_resolves_in_chapter_data():
    chapters = {ch["id"]: ch for ch in M.load()["enemies"]["chapters"]}
    for land in LANDS:
        chapter = chapters[land.id]
        pools = set()
        for floor in chapter["floors"]:
            for kind, entries in (floor.get("pools") or {}).items():
                for pool in entries:
                    pools.add((kind, pool["name"]))
        assert len(land.battles) >= 4
        assert len(land.elites) == 2
        assert len(land.bosses) == 3
        for kind, entries in (("battle", land.battles), ("elite", land.elites), ("boss", land.bosses)):
            for kind_, name, _extra in entries:
                assert kind_ == kind
                assert (kind, name) in pools, (land.id, kind, name)


def test_big_expedition_route_has_25_fights_and_all_five_chapters():
    j = Journey(None, 3)
    j.cleared = {1, 2, 3}
    j.start(4)
    assert len(j.sortie.route) == 25
    assert len(j.free_blocks) == 5
    assert {ch["id"] for ch in j.run.route} == set(LAND_BY_ID)
    for idx, block in enumerate(j.free_blocks):
        j.stage = idx * 5
        assert j.current_land is block.land and j.chapter == block.land.id
        for offset in range(5):
            j.stage = idx * 5 + offset
            fight = j.fight()
            assert fight["name"] == j.sortie.route[j.stage][1]
            assert bool(fight.get("boss")) == (offset == 4)
    # новые земли действительно встречаются в маршрутах
    seen = set()
    for seed in range(12):
        seen.update(block.land.id for block in free_plan(seed))
    assert seen == set(LAND_BY_ID)


def test_cycle_changes_random_plan_and_seed():
    j = Journey(None, 3)
    j.cleared = {1, 2, 3}
    j.start(4)
    old_seed = j.seed
    j.stage = len(j.sortie.route) - 1
    j.phase = "won"
    j.continue_cycle()
    assert j.cycle == 1 and j.stage == 0 and j.phase == "battle"
    assert j.seed == old_seed + 100003
    assert len(j.sortie.route) == 25
    assert tuple(b.land.id for b in j.free_blocks) == tuple(b.land.id for b in free_plan(j.seed))
    assert j.current_land is j.free_blocks[0].land


def test_elite_branch_choice_is_saved_and_changes_new_land_fight(tmp_path):
    path = tmp_path / "lands.json"
    j = Journey(path, 4)
    j.cleared = {1, 2, 3}
    j.start(4)
    # seed 4 начинается с «Ледяных перевалов» — проверяем и новую землю
    assert j.current_land.id == "pass"
    j.stage = 1
    j.phase = "reward"
    opts = j.branch_options()
    assert len(opts) == 2 and set(opts) == {e[1] for e in j.free_blocks[0].elites}
    chosen = opts[1]
    j.leave_camp(chosen)
    assert j.stage == 2 and j.phase == "battle"
    assert j.branches["0"] == chosen
    assert j.sortie.route[2][1] == chosen and j.fight()["name"] == chosen
    loaded = Journey(path)
    assert loaded.stage == 2 and loaded.phase == "battle" and loaded.current_land.id == "pass"
    assert loaded.branches["0"] == chosen
    assert loaded.sortie.route[2][1] == chosen
    assert loaded.fight()["name"] == chosen


def test_new_land_backdrops_and_selection_preview():
    from grove.screens import GroveGame
    from tests.test_grove_fixes import paint, ready_pygame

    ready_pygame()
    for chapter in ("pass", "steppe"):
        assert panels.backdrop(chapter).get_size() == (1280, 800)
        assert panels.backdrop(chapter, camp=True).get_size() == (1280, 800)
    j = Journey(None, 3)
    game = GroveGame(j, ED)
    game.expeditions()
    option = game.scene.options[3]
    assert len(option.route) == 25
    assert option.route[0] == ("battle", "Случайная встреча")
    assert option.route[4] == ("boss", "Случайный страж")
    img = paint(game.scene)
    assert img.get_size() == (1280, 800)
