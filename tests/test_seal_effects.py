import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from deck import model as M  # noqa: E402
from deck.battle import Battle, finish  # noqa: E402
from test_expedition import ED  # noqa: E402

pygame.init()


def battle(seed=1, fight=0):
    run = M.Run(seed=seed)
    return Battle(ED, run, run.fights[fight], seed=seed), run


def add(b, run, cid, seal=None):
    c = M.Card(cid, run.defs, seal=seal)
    b.hand.append(c)
    return c


def near(b, foe, dx=1):
    x, y = b.hero.cell
    foe.cell = foe.prev_cell = (x + dx, y)
    foe.move_t = 1.0


def strike_damage(seal=None, low=False):
    b, run = battle()
    foe = b.foes()[0]
    near(b, foe)
    if low:
        foe.hp = foe.max_hp // 2 - 1
    before = foe.hp
    c = add(b, run, "strike", seal)
    finish(b.play(c, "main", foe))
    return before - foe.hp


def test_first_light_adds_three_and_locks_simple():
    b, run = battle()
    foe = b.foes()[0]
    near(b, foe)
    before = foe.hp
    c = add(b, run, "strike", "first_light")
    simple = add(b, run, "h_shot")
    assert b.targets(simple, "alt")
    finish(b.play(c, "main", foe))
    assert before - foe.hp == strike_damage() + 3
    assert b.seal_first_lock == b.turn
    assert b.targets(simple, "alt") == []


def test_wounded_multiplies_damage_below_half():
    normal = strike_damage(low=True)
    wounded = strike_damage("wounded", low=True)
    assert wounded == normal * 3 // 2


def test_tlet_cost_and_damage_and_hold():
    b, run = battle()
    foe = b.foes()[0]
    near(b, foe)
    foe.hp = foe.max_hp
    foe.ds["burn"] = 2
    c = add(b, run, "strike", "tlet")
    assert b.effective_cost(c) == c.cost + 1
    before = foe.hp
    finish(b.play(c, "main", foe))
    assert before - foe.hp == strike_damage() + 2
    assert foe.seal_hold == b.turn
    burn = foe.ds["burn"]
    finish(b.tick_start(foe))
    assert foe.ds["burn"] == burn


def test_tlet_area_holds_every_debuffed_foe():
    b, run = battle()
    first, second = b.foes()[:2]
    x, y = b.hero.cell
    first.cell = first.prev_cell = (x + 1, y)
    second.cell = second.prev_cell = (x + 1, y + 1)
    first.move_t = second.move_t = 1.0
    first.ds["burn"] = 2
    second.ds["burn"] = 2
    b.hero.ds["heat"] = 9                         # Пиромантка платит жаром; в тесте играем за наёмника
    c = add(b, run, "p_fireball", "tlet")
    finish(b.play(c, "main", (x, y + 1)))
    assert first.seal_hold == b.turn
    assert second.seal_hold == b.turn


def test_echo_costs_more_and_repeats_on_another_foe():
    b, run = battle()
    first, second = b.foes()[:2]
    near(b, first)
    opening = add(b, run, "strike")
    finish(b.play(opening, "main", first))
    echo = add(b, run, "strike", "echo")
    assert b.effective_cost(echo) == echo.cost + 1
    hp1, hp2 = first.hp, second.hp
    finish(b.play(echo, "main", first))
    assert first.hp < hp1 and second.hp < hp2


def test_sacrifice_exhausts_other_card_and_costs_zero():
    b, run = battle()
    foe = b.foes()[0]
    near(b, foe)
    b.hand.clear()
    c = add(b, run, "strike", "sacrifice")
    other = add(b, run, "defend")
    assert b.effective_cost(c) == 0
    energy = b.energy
    finish(b.play(c, "main", foe))
    assert other in b.exhaust
    assert b.energy == energy


def test_echo_exhaust_returns_next_turn():
    b, run = battle()
    foe = b.foes()[0]
    near(b, foe)
    c = add(b, run, "strike", "echo_exhaust")
    finish(b.play(c, "main", foe))
    assert c in b.exhaust and c.uid in b.seal_echo_return
    finish(b.start_player_turn())
    assert c in b.hand


def test_clone_copies_once_without_recursion():
    b, run = battle()
    foe = b.foes()[0]
    near(b, foe)
    uids = {c.uid for c in b.hand}
    c = add(b, run, "strike", "clone")
    finish(b.play(c, "main", foe))
    clones = [x for x in b.hand if x.cid == "strike" and x.uid not in uids]
    assert len(clones) == 1
    assert clones[0].seal is None
    assert c.uid in b.seal_clone_done


def test_brand_repeats_on_another_enemy_when_target_dies():
    b, run = battle(fight=1)
    first = b.foes()[0]
    near(b, first)
    others = [f for f in b.foes() if f is not first]
    first.hp = 1
    for f in others:
        f.hp = f.max_hp
    before = {id(f): f.hp for f in others}
    c = add(b, run, "strike", "brand")
    finish(b.play(c, "main", first))
    assert not first.alive
    assert any(f.hp < before[id(f)] or not f.alive for f in others)


def test_tide_returns_energy():
    b, run = battle()
    foe = b.foes()[0]
    c = add(b, run, "strike", "tide")
    before = b.energy
    finish(b.play(c, "main", foe))
    assert b.energy == before


def test_all_seals_are_advertised():
    b, run = battle()
    c = M.Card("p_bolt", run.defs, picks=[0])
    from deck import card_seals
    assert len(card_seals.available(c)) >= 6
    assert all(info["implemented"] for info in card_seals.SEALS.values())
