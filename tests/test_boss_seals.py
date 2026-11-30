"""Печати элит: «Голод» Старого Зуба кормится павшими рядом."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deck import model as M  # noqa: E402
from deck.battle import Battle  # noqa: E402
from sim.grid import cheb  # noqa: E402
from test_expedition import ED  # noqa: E402


def make(enemies=("old_tooth", "mosquito_swarm", "mosquito_swarm")):
    run = M.Run(seed=1)
    fight = {"name": "Тест печати", "map": "ex_old_tooth", "enemies": list(enemies), "elite": True}
    return Battle(ED, run, fight, seed=1)


def put(u, cell):
    u.cell = u.prev_cell = tuple(cell)
    u.move_t = 1.0


def owner_and_add(b):
    owner = next(u for u in b.foes() if u.eid == "old_tooth")
    add = next(u for u in b.foes() if u.eid == "mosquito_swarm")
    return owner, add


def test_old_tooth_has_hunger_seal():
    b = make()
    owner = next(u for u in b.foes() if u.eid == "old_tooth")
    assert owner.edef["seal"] == "hunger"
    assert owner.edef["seal_name"] == "Печать голода"
    assert owner.edef["seal_short"]
    assert any("Печать голода" in line for line, _ in b.log)


def test_nearby_death_feeds_the_seal():
    b = make()
    owner, add = owner_and_add(b)
    owner.hp = owner.max_hp - 20
    strength = owner.ds["strength"]
    put(add, owner.cell)
    b.die(add, b.hero)
    assert owner.ds["strength"] == strength + 2
    assert owner.hp == owner.max_hp - 14
    assert owner.hunger == 1


def test_far_death_does_not_feed_the_seal():
    b = make()
    owner, add = owner_and_add(b)
    put(add, (0, 0))
    if cheb(owner.cell, add.cell) <= 3:
        put(add, (b.c.grid.w - 1, 0))
    assert cheb(owner.cell, add.cell) > 3
    strength = owner.ds["strength"]
    b.die(add, b.hero)
    assert owner.ds["strength"] == strength
    assert getattr(owner, "hunger", 0) == 0


def test_fourth_meal_is_gorge():
    b = make(("old_tooth", "mosquito_swarm", "mosquito_swarm", "mosquito_swarm"))
    owner, add = owner_and_add(b)
    owner.hp = owner.max_hp - 20
    owner.hunger = 3
    speed, strength = owner.speed, owner.ds["strength"]
    put(add, owner.cell)
    b.die(add, b.hero)
    assert owner.hunger == 4
    assert owner.speed == speed + 1
    assert owner.ds["strength"] == strength + 4
    assert owner.shield >= 10


def test_dead_owner_does_not_feed_itself():
    b = make(("old_tooth", "mosquito_swarm"))
    owner, add = owner_and_add(b)
    b.die(owner, b.hero)
    b.die(add, b.hero)
    assert not owner.alive
    assert getattr(owner, "hunger", 0) == 0
