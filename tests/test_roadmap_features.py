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


def test_endless_data_and_campaign_decks():
    fights = M.boss_rush_fights(DATA)
    assert len(fights) == 15
    assert all(f.get("boss") and f.get("enemies") for f in fights)
    for hero in DATA["heroes"]["order"]:
        deck = M.campaign_deck(DATA, hero)
        assert len(deck) == 22, (hero, len(deck))
        assert all(cid in DATA["cards"]["cards"] for cid in deck)


def test_endless_starts_with_map_and_blisters():
    game = DescentGame(seed=4)
    game.start_endless("merc")
    assert game.run.endless
    assert game.run.uses_blisters
    assert len(game.run.deck) >= M.MIN_DECK
    assert game.run.endless_distance == 0
    assert game.run.scale()[0] > 0
    assert game.scene.__class__.__name__ == "EndlessMapScreen"
    fl = game.run.floor
    assert fl.available()
    assert all(fl.nodes[nid]["layer"] == 0 for nid in fl.available())


def test_endless_boss_every_seventh_layer():
    game = DescentGame(seed=5)
    game.start_endless("merc")
    fl = game.run.floor
    fl.ensure(15)
    bosses = [n for n in fl.nodes.values() if n["type"] == "boss"]
    assert [n["layer"] for n in bosses] == [6, 13]
    for layer in range(14):
        if layer % 7 == 6:
            assert [n["type"] for n in fl._layers[layer]] == ["boss"]
        else:
            assert len(fl._layers[layer]) in (2, 3)
    # все дорожки предыдущего ряда сходятся в стража
    for n in fl._layers[5]:
        assert fl._layers[6][0]["id"] in n["next"]


def test_endless_elite_traits_every_three_cycles():
    game = DescentGame(seed=15)
    game.start_endless("merc")
    run = game.run
    assert run.combat_cfg["elite_traits"] == 0
    run.endless_cycle = 3
    assert run.combat_cfg["elite_traits"] == 1
    run.endless_cycle = 7
    assert run.combat_cfg["elite_traits"] == 2
    run.endless_cycle = 20
    assert run.combat_cfg["elite_traits"] == 3


def test_endless_fusion_node_once_per_cycle():
    game = DescentGame(seed=13)
    game.start_endless("merc")
    fl = game.run.floor
    fl.ensure(21)
    for cycle in range(3):
        nodes = [n for n in fl.nodes.values() if n["layer"] // 7 == cycle]
        assert sum(n["type"] == "fusion" for n in nodes) >= 1, cycle
        assert sum(n["type"] == "camp" for n in nodes) >= 1, cycle
        fusion = next(n for n in nodes if n["type"] == "fusion" and n["layer"] % 7 == 2)
        camp = next(n for n in nodes if n["type"] == "camp" and n["layer"] % 7 == 5)
        for prev in fl._layers[cycle * 7 + 1]:
            assert fusion["id"] in prev["next"]
        for prev in fl._layers[cycle * 7 + 4]:
            assert camp["id"] in prev["next"]


def test_endless_scale_and_distance():
    game = DescentGame(seed=6)
    game.start_endless("merc")
    run = game.run
    base = run.scale()
    gold0 = run.gold_range("elite")
    assert base == (0.5, 0.55)
    run.endless_distance = 10
    later = run.scale()
    assert later[0] > base[0] and later[1] > base[1]
    assert later == (0.5 * 1.6, 0.55 * 1.6)
    assert run.gold_range("elite")[0] > gold0[0]


def test_endless_map_draws():
    game = DescentGame(seed=8)
    game.start_endless("merc")
    surf = pygame.Surface((1280, 800))
    game.scene.draw(surf)
    assert game.scene.pos


def test_endless_cards_scale_from_stats():
    game = DescentGame(seed=9)
    game.start_endless("merc")
    run = game.run
    strike = next(c for c in run.deck if c.cid == "strike")
    defend = next(c for c in run.deck if c.cid == "defend")
    assert strike.d["main"]["do"][0]["_pct"] == 60
    assert defend.d["main"]["do"][0]["_pct"] == 50
    assert "60%" in strike.text("main")
    base = strike.d["main"]["do"][0]["n"]
    run.stats.atk = 20
    run.stats_changed()
    assert strike.d["main"]["do"][0]["n"] == base * 2
    assert "60%" in strike.text("main")


def test_endless_xp_and_new_cards_get_stats():
    game = DescentGame(seed=14)
    game.start_endless("merc")
    run = game.run
    run.stats.elite_xp()
    assert run.stats.pending == 0 and run.stats.xp == 1
    run.stats.elite_xp()
    assert run.stats.pending == 1
    run.stats.boss_xp()
    assert run.stats.pending == 3
    assert all(c.stats is run.stats for c in run.roll_blister("basic"))
    assert all(c.stats is run.stats for c in run.reward_offer())


def test_replacement_mode_starts_fixed_deck_without_fusion():
    game = DescentGame(seed=16)
    game.start_replacement("merc")
    run = game.run
    assert run.replace_mode and run.deck_slots == 12
    assert len(run.deck) == 12
    fl = run.floor
    fl.ensure(21)
    assert not any(n["type"] == "fusion" for n in fl.nodes.values())
    assert game.scene.__class__.__name__ == "EndlessMapScreen"


def test_replacement_card_swap_and_save(tmp_path):
    path = tmp_path / "descent_run.json"
    game = DescentGame(seed=17, save_path=str(path))
    game.start_replacement("merc")
    run = game.run
    new = run.replacement_offer()
    old = run.deck[0]
    assert new is not None
    assert run.replace_card(new, old)
    assert len(run.deck) == 12
    assert old not in run.deck and old not in run.album
    assert new in run.deck and new in run.album
    game.autosave()
    game.new_run()
    assert game.continue_endless()
    assert game.run.replace_mode and game.run.deck_slots == 12


def test_replacement_screen_draws_and_replaces():
    game = DescentGame(seed=18)
    game.start_replacement("merc")
    run = game.run
    new = run.replacement_offer()
    old = run.deck[0]
    game._replacement_card = new
    game.to_map()
    assert game.scene.__class__.__name__ == "ReplaceCardScreen"
    surf = pygame.Surface((1280, 800))
    game.scene.draw(surf)
    game.scene.on_pick(old)
    assert game._replacement_card is None
    assert old not in run.deck and new in run.deck
    assert game.scene.__class__.__name__ == "EndlessMapScreen"


def test_replacement_after_battle_sets_pending_card():
    game = DescentGame(seed=20)
    game.start_replacement("merc")
    fl = game.run.floor
    elite = next(nid for nid in fl.available() if fl.nodes[nid]["type"] == "elite")
    game.enter_node(elite)

    class FakeBattle:
        result = "victory"
        fight = {"name": "тест"}
        run_relics = None

        def finish_into_run(self):
            pass

    game.battle_over(FakeBattle())
    assert game._replacement_card is not None
    game.to_map()
    assert game.scene.__class__.__name__ == "ReplaceCardScreen"


def test_replacement_shop_has_no_blisters():
    from deck.screens.shop import ShopScreen
    game = DescentGame(seed=19)
    game.start_replacement("merc")
    shop = ShopScreen(game)
    assert shop.replace and not shop.normal
    assert shop.stock == [] and shop.blisters == []


def test_endless_fusion_forge_flow():
    game = DescentGame(seed=12)
    game.start_endless("merc")
    run = game.run
    a = next(c for c in run.deck if c.cid == "strike")
    run.take(M.Card("defend", run.defs))
    b = run.album[-1]
    game.open_fusion_forge()
    assert game.scene.__class__.__name__ == "DeckScreen"
    game.scene.on_pick(a)
    assert game.scene.__class__.__name__ == "DeckScreen"
    game.scene.on_pick(b)
    assert isinstance(game.scene, ChoiceScreen)
    game.scene.on_pick((a, b))
    assert game.fusion_left == 1
    fused = next(c for c in run.album if c.base.get("fusion"))
    assert fused.d["fusion"]["layer"] == 1
    assert a not in run.album and b not in run.album
    assert fused in run.deck


def test_endless_battle_starts_with_scaled_cards():
    game = DescentGame(seed=11)
    game.start_endless("merc")
    fl = game.run.floor
    elite = next(nid for nid in fl.available() if fl.nodes[nid]["type"] == "elite")
    game.enter_node(elite)
    assert game.scene.__class__.__name__ == "BattleScreen"
    assert game.scene.b.run.stats is game.run.stats
    game.update(1 / 30)
    surf = pygame.Surface((1280, 800))
    game.scene.draw(surf)


def test_endless_level_choice_updates_stats_and_cards():
    game = DescentGame(seed=10)
    game.start_endless("merc")
    run = game.run
    run.stats.pending = 1
    game.to_map()
    assert isinstance(game.scene, ChoiceScreen)
    max_hp = run.max_hp
    game.scene.on_pick("hp")
    assert run.max_hp == max_hp + run.stats.HP_PER_LEVEL
    assert run.stats.pending == 0
    assert game.scene.__class__.__name__ == "EndlessMapScreen"
    atk = run.stats.atk
    run.stats.pending = 1
    game.to_map()
    game.scene.on_pick("atk")
    assert run.stats.atk == atk + run.stats.STAT_PER_LEVEL


def test_endless_save_roundtrip(tmp_path):
    path = tmp_path / "descent_run.json"
    game = DescentGame(seed=7, save_path=str(path))
    game.start_endless("merc")
    game.run.stats.atk = 14
    game.run.stats_changed()
    game.autosave()
    assert game.has_endless_save()
    assert not game.has_save()
    game.new_run()
    assert game.continue_endless()
    assert game.run.endless
    assert game.run.endless_distance == 0
    assert game.run.stats.atk == 14
    assert game.run.deck[0].stats is game.run.stats
    assert game.run.floor.available()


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
