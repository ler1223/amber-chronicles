import pygame
import pytest

from deck import model as M
from deck import cardface as CF, gfx as G
from grove.expansion import choose
from grove import content as C
from grove.run import Journey
from grove.screens import GroveFightScreen, GroveGame
from sim.grid import cheb
from tests.test_expedition import ED
from tests.test_grove_expansion import add, battle, finish, move_foe_into_leaf_range
from ui import theme as T
from ui import grove_spells, grove_legacy_spells
from elf_run import journal_button


def mouse(scene, event, pos):
    scene.handle(pygame.event.Event(event, pos=pos, button=1))


def click(scene, pos):
    mouse(scene, pygame.MOUSEBUTTONDOWN, pos)
    mouse(scene, pygame.MOUSEBUTTONUP, pos)


def paint(scene, size=(1280, 800)):
    canvas = G.Canvas(pygame.Surface(size))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        scene.draw(canvas)
    return canvas.native


def ready(scene):
    paint(scene)
    paint(scene)
    for _ in range(40):
        scene.update(.04)
    paint(scene)


@pytest.mark.parametrize("gesture, expected", [("click", 92), ("drag", 92), ("empty drag", 92),
                                               ("far click", 100), ("far drag", 100), ("outside drag", 100)])
def test_targeting_does_not_redirect_an_explicit_enemy(gesture, expected):
    pygame.font.init()
    journey, combat = battle(2)
    card = add(combat, "g_trial")
    combat.hand = [card]
    near, far = combat.foes()
    for foe, distance in ((near, 3), (far, 5)):
        cell = next(p for p in combat.c.grid.cells if cheb(p, combat.hero.cell) == distance
                    and combat.free(p) and combat.los(combat.hero.cell, p))
        combat.c._place(foe, cell, 0)
        foe.hp = foe.max_hp = 100
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    ready(scene)
    assert not journal_button(scene).colliderect(scene.deck_pile_rect)
    hand = scene.hv.sprites[card.uid]
    start = round(hand.x), round(hand.y)
    target = far if gesture.startswith("far") else near
    x, y = scene.view.cam(scene.view.feet_pos(target))
    end = round(x), round(y)-10
    if gesture.startswith("outside"):
        end = (4, 4)
    elif gesture.startswith("empty"):
        from ui import projection as P
        points = [tuple(map(round, scene.view.cam(P.cell_screen(cell)))) for cell in combat.c.grid.cells
                  if combat.free(cell)]
        end = next(pos for pos in points if 130 < pos[1] < scene.hand_area.y and scene.field_drop(pos)
                   and scene.pointed_enemy(pos) is None and 320 < pos[0] < 970)
    before = combat.energy
    if gesture.endswith("drag"):
        mouse(scene, pygame.MOUSEBUTTONDOWN, start)
        mouse(scene, pygame.MOUSEMOTION, end)
        mouse(scene, pygame.MOUSEBUTTONUP, end)
    else:
        click(scene, start)
        click(scene, end)
    if expected < 100:
        for _ in range(10):
            scene.update(.035)
            if scene.wait > .15:
                break
        assert near.hp == 100
        assert scene.wait > .15
    for _ in range(80):
        scene.update(.035)
    assert (near.hp, far.hp) == (expected, 100)
    assert combat.energy == before - (expected < 100)


def test_reward_needs_source_release_and_cancel():
    pygame.font.init()
    journey = Journey(None, 2)
    journey.start()
    journey.phase = "reward"
    game = GroveGame(journey, ED)
    game.rewards()
    table = game.scene
    card = next(c for c in table.targets() if not journey.slots(c) and not journey.linked_to(c))
    dest = next(r.center for r,c in table.cards() if c is card)
    source = table.layout()[0][0].center
    click(table, dest)
    assert card in journey.run.deck and table.reading
    table.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    mouse(table, pygame.MOUSEBUTTONDOWN, source)
    mouse(table, pygame.MOUSEMOTION, dest)
    table.cancel_pointer()
    mouse(table, pygame.MOUSEBUTTONUP, dest)
    assert card in journey.run.deck and table.returning
    click(table, source)
    mouse(table, pygame.MOUSEBUTTONDOWN, dest)
    assert card in journey.run.deck
    mouse(table, pygame.MOUSEBUTTONUP, dest)
    assert card not in journey.run.deck


def test_card_choice_in_hand_uses_the_hand():
    pygame.font.init()
    journey, combat = battle()
    if len(combat.hand) < 2:
        add(combat, "e_thorn_seed")
        add(combat, "e_moon_arrow")
    hand = list(combat.hand[:2])
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    ready(scene)
    answers = []

    def action():
        answers.append((yield from choose("Выбери карту в руке", [(c.name, c) for c in hand], required=False)))

    scene.run_job(action())
    for _ in range(5):
        scene.update(.03)
    assert scene.relic_choice is not None and scene._relic_card_options(scene.relic_choice)
    paint(scene)
    centre = scene.hv.rect_of(scene.hv.sprites[hand[0].uid]).center
    scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=centre))
    scene.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=centre))
    for _ in range(4):
        scene.update(.03)
    assert answers == [hand[0]] and scene.relic_choice is None

    scene.run_job(action())
    for _ in range(5):
        scene.update(.03)
    assert scene.relic_choice is not None
    scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    for _ in range(4):
        scene.update(.03)
    assert answers[-1] is None


def test_card_choice_outside_hand_floats_as_cards():
    pygame.font.init()
    journey, combat = battle()
    cids = ("e_thorn_seed", "e_moon_arrow", "e_basic_defense", "e_basic_move",
            "e_twin_stars", "e_ariadne_thread", "e_fallen_leaf", "e_moon_scythe",
            "g_transplant", "g_burdock", "g_veil", "g_seam")
    cards = [M.Card(cid, combat.run.defs) for cid in cids]
    options = [(f"{c.name} · сброс", ("сброс", c)) for c in cards]
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    ready(scene)
    answers = []

    def action():
        answers.append((yield from choose("Выбери карту из сброса", options, required=False)))

    scene.run_job(action())
    for _ in range(5):
        scene.update(.03)
    assert scene.relic_choice is not None
    paint(scene)
    opts = scene._relic_card_options(scene.relic_choice)
    assert opts is not None and len(opts) == len(cards)
    layout, _ = scene._floating_card_layout(scene.relic_choice, opts)
    assert len(layout) == len(cards)
    assert all(0 <= r.left and r.right <= 1280 and 0 <= r.top and r.bottom <= 800
               for r, _, _, _ in layout)
    assert any(r.bottom > scene.hand_area.top for r, _, _, _ in layout)
    assert any(r.top < scene.hand_area.top for r, _, _, _ in layout)
    rect = layout[3][0]
    scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    for _ in range(4):
        scene.update(.03)
    assert answers and answers[0][0] == "сброс" and answers[0][1] is cards[3]


def test_optional_cell_skip_and_required_cell_stay_modal():
    journey, combat = battle()
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    cells = [(str(p), p) for p in list(combat.c.grid.cells)[:2]]
    for required in (False, True):
        answers = []

        def action():
            answers.append((yield from choose("Клетка", cells, required=required)))

        scene.run_job(action())
        scene.update(.02)
        scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        scene.update(.02)
        if required:
            assert scene.relic_choice and not answers
            scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2))
            scene.update(.02)
        assert answers == [cells[1][1] if required else None]


def test_cancel_transplant_before_paying():
    journey, combat = battle()
    card = add(combat, "g_transplant")
    cell = next(p for p in combat.c.grid.cells if combat.free(p))
    plant = combat.garden.spawn_plant("thorn_seed", cell, 0)
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    energy = combat.energy
    scene.fire(card, "main", combat.hero)
    scene.update(.03)
    assert scene.relic_choice is not None
    assert combat.energy == energy and card in combat.hand
    scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    scene.update(.03)
    assert scene.job is None and plant.cell == cell
    assert combat.energy == energy and card in combat.hand


def test_exchange_rebinds_exact_copy_on_same_table():
    journey = Journey(None, 2)
    journey.start()
    journey.phase = "reward"
    source = next(c for c in journey.run.deck if c.cid == "e_thorn_seed")
    outgoing, partner = [c for c in journey.run.deck if c.cid == "e_basic_attack"]
    journey.marks[source.uid] = [{"key": "bond", "partner": outgoing.uid}]
    game = GroveGame(journey, ED)
    game.rewards()
    table = game.scene
    click(table, table.layout()[0][0].center)
    click(table, next(r.center for r,c in table.cards() if c is outgoing))
    assert game.scene is table and table.step == "rebind"
    assert journey.slots(source)[0]["partner"] == outgoing.uid
    click(table, next(r.center for r,c in table.cards() if c is partner))
    assert outgoing not in journey.run.deck
    assert journey.slots(source)[0]["partner"] == partner.uid


def test_grove_pixel_cues_run_through_their_full_timeline():
    journey, combat = battle(2)
    game = GroveGame(journey, ED)
    scene = GroveFightScreen(game, combat)
    cells = list(combat.c.grid.cells)
    for name in grove_spells.CUES:
        event = {"kind": "grove_spell", "spell": name, "cell": cells[0]}
        if name in ("g_path", "g_transplant"):
            event["dest"] = cells[-1]
        scene.deck_fx(event)
        particles = scene.view.elf_particles
        assert particles.n > 0, name
        for _ in range(40):
            scene.view.update(.025, .025)
        assert particles.n == 0, name


def test_grove_old_shared_casts_use_card_recipes():
    assert set(grove_legacy_spells.CASTS) == C.CLASSIC_CASTS
    for cid in ("e_moon_sight", "e_beast_roots", "e_moon_scythe"):
        _, combat = battle(2)
        if cid == "e_moon_sight":
            move_foe_into_leaf_range(combat)
        card = add(combat, cid)
        finish(combat.play(card, "main", combat.targets(card, "main")[0]))
        assert any(e.get("visual") == cid for e in combat.c.events)


def test_relay_amplifies_the_leaf_effect_on_the_actual_quietus_receiver():
    journey, combat = battle(2)
    stars = next(card for card in combat.hand if card.cid == "e_twin_stars")
    leaf = next(card for card in combat.hand if card.cid == "e_fallen_leaf")
    assert any(mark["key"] == "relay" for mark in journey.slots(stars))
    combat.hand = [stars, leaf]
    target = move_foe_into_leaf_range(combat)
    target.hp = target.max_hp = 100
    finish(combat.play(stars, "main", combat.hero))
    event, = [e for e in combat.c.events if e.get("visual") == "fallen_leaf"]
    assert event["empowered"] and event["target"] is target
    assert combat.quietus_count == 1


def test_drag_card_onto_card_in_hand_highlights_and_plays():
    pygame.font.init()
    journey, combat = battle(2)
    combat.energy = 9
    combat.hand = []
    source = add(combat, "e_moon_moss")
    target = add(combat, "e_basic_defense")
    add(combat, "e_basic_attack")
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    ready(scene)
    assert target in combat.targets(source, "main")
    sp, tp = scene.hv.sprites[source.uid], scene.hv.sprites[target.uid]
    start, end = (int(sp.x), int(sp.y)), (int(tp.x), int(tp.y))
    mouse(scene, pygame.MOUSEBUTTONDOWN, start)
    scene.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=end,
                                   rel=(end[0] - start[0], end[1] - start[1]), buttons=(1, 0, 0)))
    for _ in range(3):
        scene.update(.02)
    assert scene.drag and scene.hv.target == target.uid
    assert scene.hand_light(target, False, False, False) == (255, 238, 180)
    paint(scene)
    mouse(scene, pygame.MOUSEBUTTONUP, end)
    for _ in range(80):
        scene.update(.035)
    assert source not in combat.hand
    assert target.uid in combat.garden.attachments


def test_invalid_drag_and_escape_return_card_elastically():
    from math import hypot
    pygame.font.init()
    journey, combat = battle(2)
    combat.energy = 9
    combat.hand = []
    card = add(combat, "e_moon_moss")
    add(combat, "e_basic_defense")
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    ready(scene)
    sp = scene.hv.sprites[card.uid]
    start, far = (int(sp.x), int(sp.y)), (300, 180)
    mouse(scene, pygame.MOUSEBUTTONDOWN, start)
    scene.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=far,
                                   rel=(far[0] - start[0], far[1] - start[1]), buttons=(1, 0, 0)))
    for _ in range(3):
        scene.update(.02)
    assert scene.drag
    mouse(scene, pygame.MOUSEBUTTONUP, far)
    assert card in combat.hand and combat.energy == 9
    assert scene.hv.sprites[card.uid].elastic > 0
    for _ in range(90):
        scene.update(.02)
    sp = scene.hv.sprites[card.uid]
    assert hypot(sp.x - sp.tx, sp.y - sp.ty) < 2

    # отмена Esc во время переноса тоже возвращает карту с упругим отскоком
    sp = scene.hv.sprites[card.uid]
    start = (int(sp.x), int(sp.y))
    mouse(scene, pygame.MOUSEBUTTONDOWN, start)
    scene.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=far,
                                   rel=(far[0] - start[0], far[1] - start[1]), buttons=(1, 0, 0)))
    for _ in range(3):
        scene.update(.02)
    assert scene.drag
    scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert not scene.drag and card in combat.hand
    assert scene.hv.sprites[card.uid].elastic > 0


def test_string_card_choices_render_as_cards_and_pick_value():
    pygame.font.init()
    journey, combat = battle(2)
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    ready(scene)
    answers = []

    def action():
        answers.append((yield from choose("Выбери форму", [
            ("Круг", "n_form_circle"), ("Треугольник", "n_form_triangle"),
            ("Квадрат", "n_form_square")], required=True)))

    scene.run_job(action())
    for _ in range(5):
        scene.update(.03)
    assert scene.relic_choice is not None
    opts = scene._relic_card_options(scene.relic_choice)
    assert opts is not None
    assert [card.cid for _, _, card in opts] == ["n_form_circle", "n_form_triangle", "n_form_square"]
    assert all(card.name.startswith("Форма") for _, _, card in opts)
    paint(scene)
    layout, _ = scene._floating_card_layout(scene.relic_choice, opts)
    rect = layout[2][0]
    scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    for _ in range(5):
        scene.update(.03)
    assert answers == ["n_form_square"]

    arrow_answers = []

    def arrow_action():
        arrow_answers.append((yield from choose("Выбери Стрелу", [
            ("Ядовитая стрела · 0", "arrow_venom"), ("Стрела · 0", "arrow")], required=True)))

    scene.run_job(arrow_action())
    for _ in range(5):
        scene.update(.03)
    arrow_opts = scene._relic_card_options(scene.relic_choice)
    assert arrow_opts is not None
    assert [card.cid for _, _, card in arrow_opts] == ["arrow_venom", "arrow"]
    assert arrow_opts[0][2].name == "Ядовитая стрела"


def test_field_choice_is_clickable_on_board_instead_of_buttons():
    from ui import projection as P
    pygame.font.init()
    journey, combat = battle(2)
    game = GroveGame(journey, ED)
    scene = game.scene = GroveFightScreen(game, combat)
    ready(scene)
    cells = [p for p in list(combat.c.grid.cells) if combat.c.grid.get(p)][:2]
    answers = []

    def action():
        answers.append((yield from choose("Куда шагнуть", [(f"Клетка {i}", p)
                                                           for i, p in enumerate(cells)], required=True)))

    scene.run_job(action())
    for _ in range(5):
        scene.update(.03)
    paint(scene)
    assert scene.relic_choice is not None and not scene.relic_choice_hits
    pos = tuple(map(round, scene.view.cam(P.cell_screen(cells[1]))))
    click(scene, pos)
    for _ in range(5):
        scene.update(.03)
    assert answers == [cells[1]]
