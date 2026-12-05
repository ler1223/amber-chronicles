"""Boss rush, онбординг нормального режима и статистика сборки колоды."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from deck import model as M  # noqa: E402
from deck import save as SV  # noqa: E402
from deck.game import DescentGame  # noqa: E402
from deck.ui import BattleScreen, ChoiceScreen, EndScreen, MapScreen, NormalModeIntro  # noqa: E402

DATA = M.load()
pygame.init()


def test_deck_stats_warn_about_missing_defense():
    run = M.Run(data=DATA, seed=1, hero="merc", difficulty="normal")
    run.deck = [M.Card("strike", run.defs) for _ in range(M.MIN_DECK)]
    stats = run.deck_stats()
    assert stats["count"] == M.MIN_DECK
    assert stats["types"]["attack"] == M.MIN_DECK
    assert "нет защиты" in stats["warnings"]
    assert stats["costs"]


def test_deck_presets_save_load_and_survive_save():
    run = M.Run(data=DATA, seed=2, hero="merc", difficulty="normal")
    extra = M.Card("strike", run.defs)
    run.album.append(extra)
    assert run.add_to_deck(extra)
    assert run.save_deck_preset("a")
    expected = [c.uid for c in run.deck]
    assert run.remove_from_deck(extra)
    assert len(run.deck) == M.MIN_DECK
    assert run.load_deck_preset("a")
    assert [c.uid for c in run.deck] == expected

    payload = SV.run_to(run)
    back = SV.run_from(DATA, payload)
    assert back.deck_presets == {"a": expected}


def test_boss_rush_data_and_campaign_decks():
    fights = M.boss_rush_fights(DATA)
    assert len(fights) == 15
    assert all(f.get("boss") and f.get("enemies") for f in fights)
    for hero in DATA["heroes"]["order"]:
        deck = M.campaign_deck(DATA, hero)
        assert len(deck) == 22, (hero, len(deck))
        assert all(cid in DATA["cards"]["cards"] for cid in deck)


def test_boss_rush_starts_fixed_gauntlet():
    game = DescentGame(seed=4)
    game.start_boss_rush("merc", difficulty="easy")
    assert game.boss_rush_active
    assert len(game.boss_rush_fights) == 15
    assert game.run.boss_rush
    assert game.run.scale() == (1.0, 1.0)
    assert game.node["type"] == "boss"
    assert isinstance(game.scene, BattleScreen)


def test_boss_rush_advances_and_finishes():
    game = DescentGame(seed=5)
    game.start_boss_rush("merc", difficulty="easy")

    class FakeBattle:
        result = "victory"
        fight = {"name": "тест"}

        def finish_into_run(self):
            pass

    game.battle_over(FakeBattle())
    assert isinstance(game.scene, ChoiceScreen)
    assert game.boss_rush_index == 0

    game.boss_rush_index = len(game.boss_rush_fights) - 1
    game.battle_over(FakeBattle())
    assert isinstance(game.scene, EndScreen)
    assert game.scene.won and not game.boss_rush_active


def test_normal_intro_flag_survives_settings_reload():
    from ui import settings
    settings.SETTINGS["descent_normal_intro"] = True
    settings.save()
    settings.SETTINGS["descent_normal_intro"] = False
    settings.load()
    assert settings.SETTINGS["descent_normal_intro"] is True


def test_normal_intro_shows_once_then_starter():
    from ui import settings

    settings.SETTINGS["descent_normal_intro"] = False
    game = DescentGame(seed=6)
    game.open_starter("merc", difficulty="normal")
    assert isinstance(game.scene, NormalModeIntro)
    game.scene.done()
    assert settings.SETTINGS["descent_normal_intro"] is True
    assert isinstance(game.scene, MapScreen) and game.run is not None


def test_normal_mode_starts_with_ready_deck_for_all_heroes():
    from ui import settings

    settings.SETTINGS["descent_normal_intro"] = True
    game = DescentGame(seed=7)
    for hero in ("merc", "hunter", "pyro", "priest", "elf"):
        game.open_starter(hero, difficulty="normal")
        assert isinstance(game.scene, MapScreen), hero
        assert game.run is not None and game.run.hero_id == hero
        assert len(game.run.deck) >= 12, hero
