import pytest

from deck import milestones as MS
from deck import model as M
from deck import profile as P
from deck import save as S


DATA = M.load()


def test_milestone_configs_are_cumulative():
    assert MS.get(1)["hp"] == 1.0
    assert MS.get(4)["hp"] == 1.15
    assert MS.get(4)["dmg"] == 1.10
    assert MS.get(4)["gold"] == 0.8
    assert MS.get(5)["max_hp"] == -10
    assert MS.clamp(99) == MS.MAX
    assert MS.has_unlock(3, "focus") and not MS.has_unlock(2, "focus")
    assert MS.has_unlock(5, "legendary_blister")


def test_run_milestone_modifiers():
    base = M.Run(data=DATA, seed=1, hero="merc", milestone=1)
    hard = M.Run(data=DATA, seed=1, hero="merc", milestone=4)
    assert hard.scale()[0] == pytest.approx(base.scale()[0] * 1.15)
    assert hard.scale()[1] == pytest.approx(base.scale()[1] * 1.10)
    assert hard.gold_range("battle")[0] < base.gold_range("battle")[0]
    low = M.Run(data=DATA, seed=1, hero="merc", milestone=5)
    assert low.max_hp == base.max_hp - 10
    assert low.has_unlock("seals") and not base.has_unlock("seals")


def test_elite_gets_hp_and_trait():
    from deck.battle import Battle
    from sim import expedition as X
    from sim.data import GameData

    gd = X.expedition_data(GameData())
    base = M.Run(data=DATA, seed=1, hero="merc", milestone=1)
    hard = M.Run(data=DATA, seed=1, hero="merc", milestone=2)
    fight = next(f for f in base.fights if f.get("elite"))
    b1 = Battle(gd, base, fight, seed=1)
    b2 = Battle(gd, hard, fight, seed=1)
    e1 = next(u for u in b1.foes() if (u.edef or {}).get("elite"))
    e2 = next(u for u in b2.foes() if (u.edef or {}).get("elite"))
    assert e2.max_hp > e1.max_hp
    assert any(k in e2.edef for k in ("regen", "grow", "protect", "mend"))


def test_milestone_survives_run_save_load():
    run = M.Run(data=DATA, seed=1, hero="merc", milestone=4)
    back = S.run_from(DATA, S.run_to(run))
    assert back.milestone == 4
    assert back.has_unlock("rare_blister")


def test_hero_select_cycles_unlocked_milestones():
    from deck.game import DescentGame
    from deck.ui import HeroSelect

    g = DescentGame(seed=1)
    g.save_settings = False
    g.profile = {"version": 1, "max_milestone": 3, "last_milestone": 1,
                 "wins": 0, "best_depth": 0}
    hs = HeroSelect(g)
    assert hs.milestone == 1
    hs.cycle_milestone()
    assert hs.milestone == 2
    hs.cycle_milestone()
    assert hs.milestone == 3
    hs.cycle_milestone()
    assert hs.milestone == 1


def test_game_unlock_milestone():
    from deck.game import DescentGame

    g = DescentGame(seed=1)
    g.save_settings = False
    g.profile = P.default()
    g.run = M.Run(data=DATA, seed=1, hero="merc", milestone=1)
    assert g.unlock_milestone() == 2
    assert g.profile["max_milestone"] == 2


def test_profile_win_unlocks_next(tmp_path):
    p = P.default()
    p, unlocked = P.win(p, 1)
    assert unlocked == 2 and p["max_milestone"] == 2 and p["wins"] == 1
    p, unlocked = P.win(p, 2)
    assert unlocked == 3
    p, unlocked = P.win(p, 1)
    assert unlocked is None
    path = tmp_path / "profile.json"
    P.save(p, str(path))
    back = P.load(str(path))
    assert back["max_milestone"] == 3 and back["wins"] == 3
