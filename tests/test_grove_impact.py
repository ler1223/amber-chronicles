import pytest

from deck.battle import finish
from deck.model import Card
from grove.forecast import forecast_play
from grove.screens import GroveFightScreen
from tests.test_grove_fixes import GroveGame, ED, paint, ready_pygame
from tests.test_grove_merc_hunter import make_battle, held, put


@pytest.mark.parametrize("hero,cid,focus,fracture,shield,hp,expected", [
    ("hunter", "gh_shot_aim", True, 0, 0, 100, (10, False, 0)),
    ("hunter", "gh_shot", True, 0, 3, 100, (7, False, 3)),
    ("hunter", "gh_shot", False, 0, 8, 100, (0, False, 5)),
    ("merc", "gm_crumble", False, 3, 0, 100, (18, False, 0)),
    ("merc", "gm_crumble", False, 3, 2, 15, (15, True, 2)),
])
def test_aim_matches_play_without_spending(hero, cid, focus, fracture, shield, hp, expected):
    j, b = make_battle(hero, [cid], focus=focus, foe_hp=hp)
    target = b.foes()[0]
    target.ds["fracture"] = fracture
    target.shield = shield
    card = held(b, cid)
    before = (Card._n, b.energy, list(b.hand), j.run.rng.getstate(), list(b.c.events))
    result = forecast_play(b, card, "main", target)
    assert before == (Card._n, b.energy, b.hand, j.run.rng.getstate(), b.c.events)
    assert target.hp == hp and target.shield == shield and target.ds["fracture"] == fracture
    assert b.hero.ds["focus"] == focus
    assert result[b.c.units.index(target)] == expected
    finish(b.play(card, "main", target))
    assert (hp - max(0, target.hp), not target.alive, shield - target.shield) == expected


def test_aim_cache_follows_target_and_state():
    _, b = make_battle("hunter", ["gh_shot"])
    screen = GroveFightScreen.__new__(GroveFightScreen)
    screen.b, screen.job, screen.sel = b, None, (held(b, "gh_shot"), "main")
    screen.mouse = (0, 0)
    screen.target_at = lambda pos: target
    for target in b.targets(screen.sel[0], "main"):
        for i in (0, 1):
            screen._state_sig = i
            b.hero.ds["focus"] = i
            result = screen.forecast()
            assert result[b.c.units.index(target)] == (5 * (1+i), False, 0)
            assert screen.forecast() is result


def test_line_forecasts_both_targets():
    _, b = make_battle("hunter", ["gh_line"])
    card = held(b, "gh_line")
    first, second = b.foes()[:2]
    x, y = b.hero.cell
    put(b, first, (x + 1, y))
    put(b, second, (x + 2, y))
    result = forecast_play(b, card, "main", first)
    finish(b.play(card, "main", first))
    for unit in (first, second):
        assert unit.hp < 100
        assert result[b.c.units.index(unit)] == (100 - unit.hp, False, 0)


def test_momentum_seal_and_alt_mode():
    _, b = make_battle("merc", ["gm_strike"], momentum=3, marks={"gm_strike": ["gm_s_ram"]})
    card = held(b, "gm_strike")
    target = b.foes()[0]
    assert forecast_play(b, card, "main", target)[b.c.units.index(target)][0] == 13
    other = b.targets(card, "alt")[0]
    result = forecast_play(b, card, "alt", other)
    finish(b.play(card, "alt", other))
    assert (result or {}).get(b.c.units.index(target), (0,))[0] == 100 - target.hp


def test_arrow_arrives_before_health_changes():
    ready_pygame()
    j, b = make_battle("hunter", ["gh_shot"], focus=True)
    game = GroveGame(j, ED, "oak")
    game.sync_ground = True
    screen = GroveFightScreen(game, b)
    game.scene = screen
    paint(screen)
    card = held(b, "gh_shot")
    target = b.targets(card, "main")[0]
    screen.fire(card, "main", target)
    screen.update(1 / 60)
    start, duration, *_ = screen.arrows[0]
    paint(screen)
    for _ in range(45):
        if target.hp < 100:
            break
        screen.update(1 / 60)
    assert screen.view.clock - start >= duration
    assert target.hp == 90 and screen.contacts
    paint(screen)
