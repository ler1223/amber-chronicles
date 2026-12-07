"""Полигон: сборка тестового боя из выбранной колоды и противников."""
import os
import sys
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deck import model as M  # noqa: E402
from deck.battle import Battle  # noqa: E402
from deck.game import DescentGame  # noqa: E402
from deck.sandbox import DEFAULT_ENEMIES, SandboxScreen, build_battle  # noqa: E402
from test_expedition import ED  # noqa: E402

DATA = M.load()


class FakeGame:
    data = DATA
    gd = ED
    seed = 3
    atlas_thumbs = {}


def setup(**kw):
    base = dict(hero_id="merc", variant=None, deck=["strike", "defend", "strike"],
                enemies=["old_tooth", "mosquito_swarm"], seed=7)
    base.update(kw)
    return SimpleNamespace(**base)


def test_default_enemies_exist_and_preset_is_the_seal_fight():
    enemies = DATA["enemies"]["enemies"]
    assert all(eid in enemies for eid in DEFAULT_ENEMIES)
    assert "old_tooth" in DEFAULT_ENEMIES
    assert enemies["old_tooth"].get("seal") == "hunger"


def test_sandbox_starts_from_hero_starter_deck():
    screen = SandboxScreen(FakeGame())
    assert screen.hero_id == "merc"
    assert screen.deck == DATA["heroes"]["heroes"]["merc"]["starter"]
    assert screen.deck_preset == "start"
    assert screen.boss_preset is not None
    assert screen.enemies == screen.boss_preset["enemies"]


def test_deck_presets_exist_for_every_hero():
    for hid in DATA["heroes"]["order"]:
        screen = SandboxScreen(FakeGame())
        screen.pick_hero(hid)
        assert len(screen.deck_presets) == 2
        start, campaign = screen.deck_presets
        assert start["name"] == "Старт" and campaign["name"] == "Поход"
        assert start["deck"] == DATA["heroes"]["heroes"][hid]["starter"]
        assert len(campaign["deck"]) >= len(start["deck"])
        assert all(cid in DATA["cards"]["cards"] for cid in campaign["deck"])


def test_boss_presets_are_ready_floors_with_maps_and_adds():
    screen = SandboxScreen(FakeGame())
    assert len(screen.boss_presets) == 15
    for preset in screen.boss_presets:
        assert preset["map"] in {e["id"] for e in ED.encounters}
        assert preset["enemies"] and preset["boss"] in preset["enemies"]
    screen.select_boss(screen.boss_presets[-1])
    assert screen.map_id == screen.boss_presets[-1]["map"]
    assert screen.enemies == screen.boss_presets[-1]["enemies"]


def test_build_battle_uses_chosen_deck_and_enemies():
    run, fight, err = build_battle(FakeGame(), setup())
    assert err is None
    assert [c.cid for c in run.deck] == ["strike", "defend", "strike"]
    assert run.hp == run.max_hp
    assert run.hero_id == "merc"
    assert fight["enemies"] == ["old_tooth", "mosquito_swarm"]
    assert fight["elite"] is True
    assert fight["boss"] is False
    assert fight["map"] in {e["id"] for e in ED.encounters}


def test_build_battle_unlocks_all_milestone_content():
    from deck import milestones as MS
    run, _, err = build_battle(FakeGame(), setup())
    assert err is None
    assert run.all_unlocked
    assert all(run.has_unlock(key) for key in MS.get(MS.MAX)["unlocks"])


def test_build_battle_uses_preset_map_and_name():
    config = setup(map_id="ex_kvaks_throne", fight_name="Трон Квакса")
    _, fight, err = build_battle(FakeGame(), config)
    assert err is None
    assert fight["map"] == "ex_kvaks_throne"
    assert fight["name"] == "Трон Квакса"


def test_build_battle_marks_boss_fight():
    _, fight, err = build_battle(FakeGame(), setup(enemies=["kvaks"]))
    assert err is None
    assert fight["boss"] is True


def test_built_fight_can_start_in_battle():
    run, fight, err = build_battle(FakeGame(), setup())
    assert err is None
    battle = Battle(ED, run, fight, seed=1)
    assert battle.foes()
    assert battle.result is None


def test_build_battle_rejects_empty_deck_or_enemies():
    _, _, err = build_battle(FakeGame(), setup(deck=[]))
    assert "Колода пуста" in err
    _, _, err = build_battle(FakeGame(), setup(enemies=[]))
    assert "противника" in err


def test_start_sandbox_battle_sets_run_node_and_flag():
    game = SimpleNamespace(data=DATA, gd=ED, seed=1, run=None, node=None,
                           sandbox_active=False, sandbox_screen=None,
                           start_battle=lambda fight: setattr(game, "started", fight))
    config = setup()
    DescentGame.start_sandbox_battle(game, config)
    assert game.sandbox_active is True
    assert game.sandbox_screen is config
    assert game.run is not None and game.run.hero_id == "merc"
    assert game.node["id"] == "sandbox"
    assert game.started is game.node["fight"]


def test_sandbox_battle_returns_to_polygon_without_rewards():
    screen = SimpleNamespace(said=[], say=lambda text, sec=2.0: screen.said.append(text))
    game = SimpleNamespace(sandbox_active=True, sandbox_screen=screen, scene=object())
    battle = SimpleNamespace(result="victory", finish_into_run=lambda: setattr(battle, "finished", True))
    DescentGame.battle_over(game, battle)
    assert battle.finished is True
    assert game.sandbox_active is False
    assert game.scene is screen
    assert screen.said[-1] == "Победа"
