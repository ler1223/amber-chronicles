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
    assert screen.enemies == list(DEFAULT_ENEMIES)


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
