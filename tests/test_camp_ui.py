import pygame

from deck.game import DescentGame
from deck.screens.camp import CampScreen
from deck.party_ui import PartySelect
from deck.ui import HeroSelect
from tests.test_expedition_ui import SCREEN


def test_camp_is_the_new_entry_and_subclasses_hero_select():
    g = DescentGame(seed=2)
    assert isinstance(g.scene, CampScreen)
    assert isinstance(g.scene, HeroSelect)
    g.draw(SCREEN)
    assert g.scene.mode == "camp"


def test_camp_hero_picker_selects_a_hero():
    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_h))
    g.draw(SCREEN)
    rect, hid = next((r, h) for r, h in g.scene.hero_rects if h != g.scene.pick)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert g.scene.pick == hid
    g.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.scene.mode == "camp"


def test_camp_goes_to_sequential_setup():
    from deck.screens.setup import RunSetupScreen
    from deck.ui import StarterDeckScreen

    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.go.center))
    from deck.screens.hero import HeroPickerScreen
    assert isinstance(g.scene, HeroPickerScreen)
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert isinstance(g.scene, RunSetupScreen)
    g.draw(SCREEN)
    g.scene.start()
    assert isinstance(g.scene, StarterDeckScreen)


def test_setup_back_preserves_camp_choices():
    g = DescentGame(seed=2)
    g.draw(SCREEN)
    camp = g.scene
    camp.max_milestone = 2
    g.profile["max_milestone"] = 2
    camp.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=camp.go.center))
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    setup = g.scene
    setup.set_difficulty("normal")
    setup.cycle_milestone()
    setup.go_back()
    assert g.scene is camp
    assert camp.difficulty == "normal"
    assert camp.milestone == 2


def test_camp_opens_placeholder_sections():
    from deck.screens.placeholder import PlaceholderScreen

    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.chronicle_rect.center))
    assert isinstance(g.scene, PlaceholderScreen)


def test_camp_codex_opens_atlas_and_survives_update():
    from deck.atlas import CardAtlasScreen

    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.codex_rect.center))
    assert isinstance(g.scene, CardAtlasScreen)
    g.update(1 / 60)
    g.draw(SCREEN)
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.scene.mode == "camp"


def test_camp_f2_opens_atlas_and_updates():
    from deck.atlas import CardAtlasScreen

    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2))
    assert isinstance(g.scene, CardAtlasScreen)
    g.update(1 / 60)
    g.draw(SCREEN)
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.scene.mode == "camp"


def test_trials_open_party_from_camp():
    g = DescentGame(seed=2)
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.trials_rect.center))
    g.draw(SCREEN)
    g.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                     pos=g.scene.actions[0][0].center))
    assert isinstance(g.scene, PartySelect)


def test_change_hero_from_setup_preserves_draft_and_escape_cancels():
    from deck.screens.hero import HeroPickerScreen
    from deck.screens.setup import RunSetupScreen

    game = DescentGame(seed=7)
    game.profile["max_milestone"] = 3
    key = lambda k: game.handle(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode=""))
    key(pygame.K_RETURN)
    key(pygame.K_RETURN)
    setup = game.scene
    setup.set_difficulty("normal")
    setup.cycle_milestone(2)
    setup.open_focus()
    focus = game.scene.options[-1][2]
    game.scene.on_pick(focus)
    setup.change_hero()
    assert isinstance(game.scene, HeroPickerScreen)
    key(pygame.K_RIGHT)
    key(pygame.K_ESCAPE)
    assert game.scene.hero == "merc"
    game.scene.change_hero()
    key(pygame.K_RIGHT)
    key(pygame.K_RETURN)
    assert isinstance(game.scene, RunSetupScreen)
    assert (game.scene.hero, game.scene.difficulty, game.scene.milestone, game.scene.focus) == (
        "hunter", "normal", 3, focus)


def test_continue_from_camp_loads_older_save_directly_to_map(tmp_path):
    import json
    from deck.screens.map import MapScreen

    path = tmp_path / "descent.json"
    game = DescentGame(seed=2, save_path=path)
    game.start_run("hunter")
    data = json.loads(path.read_text(encoding="utf-8"))
    for optional in ("milestone", "focus", "special_bought", "seals", "deck_presets"):
        data.pop(optional)
    path.write_text(json.dumps(data), encoding="utf-8")
    game = DescentGame(seed=4, save_path=path)
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c))
    assert isinstance(game.scene, MapScreen)
    assert game.run.hero_id == "hunter" and game.run.depth == data["depth"]


def test_map_inventory_is_separate_from_nodes_at_both_sizes():
    from deck import gfx
    from deck.screens.album import LoadoutScreen

    game = DescentGame(seed=4)
    game.start_run("merc", difficulty="normal")
    page = game.scene
    for size in ((1280, 800), (3440, 1440)):
        canvas = gfx.Canvas(pygame.Surface(size))
        with gfx.native(canvas):
            game.draw(canvas)
        assert all(not rect.colliderect(node) for rect, _ in page.shelf for node in page.node_bounds.values())
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
    assert isinstance(game.scene, LoadoutScreen)
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert game.scene is page


def test_camp_to_reward_and_back_with_game_controls():
    from deck.screens.battle import BattleScreen
    from deck.screens.map import MapScreen
    from deck.screens.rewards import ChoiceScreen
    from deck.screens.starter import StarterDeckScreen

    game = DescentGame(seed=2)
    def enter():
        game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, unicode="", mod=0))

    def click(rect):
        game.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))

    enter()
    enter()
    enter()
    assert isinstance(game.scene, StarterDeckScreen)
    for i in range(4):
        game.draw(SCREEN)
        click(game.scene.rects[i][0])
    enter()
    assert isinstance(game.scene, MapScreen)
    game.draw(SCREEN)
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1, mod=0, unicode="1"))
    assert isinstance(game.scene, BattleScreen)
    game.scene.b.result = "victory"
    game.update(1 / 30)
    assert isinstance(game.scene, ChoiceScreen)
    game.draw(SCREEN)
    before = len(game.run.deck)
    click(game.scene.rects[0][0])
    assert isinstance(game.scene, MapScreen)
    assert len(game.run.deck) == before + 1
