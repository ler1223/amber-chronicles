"""Отслеживание активных знаков героя в бою: прогресс, готовность и панель в свободной полосе слева."""
from grove.run import Journey
from grove.screens import GroveGame
from grove.voyage import Voyage
from grove.voyage_battle import VoyageBattle
from tests.test_expedition import ED
from tests.test_grove_fixes import finish_draft, paint, paint_capture, ready_pygame
from tests.test_grove_voyage import draft


def _voyage_battle(hero="merc", active=()):
    j, v = draft(hero)
    finish_draft(v)
    j.voyage["active"] = list(active)
    j.phase = "battle"
    return VoyageBattle(ED, j)


def test_sign_status_counts_progress_and_once_states():
    b = _voyage_battle("merc", ["fifth", "walk", "blood", "empty", "alone",
                                "merc_breach", "merc_encircled", "merc", "pyro"])
    assert b.sign_status("fifth")[:2] == ("0/5", "active")
    b.serial = 4
    badge, state, detail = b.sign_status("fifth")
    assert (badge, state) == ("4/5", "ready") and "повторится" in detail
    b.walked = 2
    assert b.sign_status("walk")[:2] == ("2/4", "active")
    b.walked = 3
    assert b.sign_status("walk")[:2] == ("3/4", "ready")
    assert b.sign_status("blood")[:2] == ("", "passive")
    b.blood = True
    assert b.sign_status("blood")[:2] == ("×2", "ready")
    assert b.sign_status("empty")[:2] == ("", "ready")
    b.expansion_triggers[("empty", 0)] = b.turn
    assert b.sign_status("empty")[:2] == ("", "used")
    b.singleton = False
    badge, state, detail = b.sign_status("alone")
    assert (badge, state) == ("", "inactive") and "повторы" in detail
    assert b.sign_status("merc_breach")[:2] == ("", "ready")
    b.expansion_triggers[("merc_breach", 0)] = b.turn
    assert b.sign_status("merc_breach")[:2] == ("", "used")
    assert b.sign_status("merc_encircled")[:2] == ("", "inactive")
    b.expansion_triggers[("merc_encircled", 0)] = b.turn
    assert b.sign_status("merc_encircled")[:2] == ("", "used")
    b.hero.ds["momentum"] = 5
    assert b.sign_status("merc")[:2] == ("5/5", "ready")
    b.hero.ds["momentum"] = 2
    assert b.sign_status("merc")[:2] == ("2/5", "active")
    b.hero.ds["heat"] = 10
    badge, state, detail = b.sign_status("pyro")
    assert (badge, state) == ("4", "ready") and "4 урона" in detail
    assert b.sign_status("smith")[1] == "passive"


def test_sign_tracker_in_free_left_strip_and_hover_tooltip():
    ready_pygame()
    j, v = draft("merc")
    finish_draft(v)
    active = ["fifth", "walk", "blood", "merc_breach", "merc_encircled"]
    j.voyage["active"] = list(active)
    j.phase = "battle"
    game = GroveGame(j, ED, "oak")
    game.battle()
    scene = game.scene
    b = scene.b
    b.serial = 4
    b.walked = 2
    b.blood = True
    b.expansion_triggers[("merc_breach", 0)] = b.turn
    for _ in range(4):
        paint(scene)
    panel = scene.sign_panel_rect
    assert panel is not None
    assert 0 <= panel.left and panel.right <= 158
    assert panel.top >= 10 + scene.side_height()
    assert panel.bottom <= 520
    assert [key for _, key in scene.sign_slots] == active
    roster = scene.roster()[0]
    for rect, _key in scene.sign_slots:
        assert panel.contains(rect)
        assert not rect.colliderect(scene.help_rect) and not rect.colliderect(scene.eye_rect)
        assert not rect.colliderect(roster)
    # Наведение: отдельная подсказка со статусом и прогрессом.
    rect, _key = scene.sign_slots[0]
    scene.mouse = rect.center
    texts = []
    paint_capture(scene, texts)
    tip = scene.sign_tip_rect
    assert tip is not None and tip.x > panel.right
    assert any("Эхо" in s for s in texts)
    assert any("повторится" in s for s in texts)
    scene.mouse = (scene.W - 420, 300)
    paint(scene)
    assert scene.sign_tip_rect is None


def test_sign_tracker_elf_full_garden_stays_above_energy_orb():
    ready_pygame()
    j = Journey(None, 11, "elf")
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)
    v = Voyage(j)
    while v.s["choices"]:
        v.choose_global(v.s["choices"][0])
    while v.s["packs"]:
        v.collect(0, [0])
    v.launch()
    j.voyage["active"] = ["fifth", "walk", "blood", "elf_chorus", "elf_pact"]
    j.phase = "battle"
    game = GroveGame(j, ED, "oak")
    game.battle()
    scene = game.scene
    b = scene.b
    cells = [p for p in b.c.grid.cells
             if b.free(p) and max(abs(p[0] - b.hero.cell[0]), abs(p[1] - b.hero.cell[1])) >= 2][:4]
    for i, cell in enumerate(cells):
        b.garden.spawn_plant("world_tree" if i == 0 else "moon_flower", cell, 0)
    b.garden.summon_beast("wolf")
    b.garden.summon_beast("owl")
    b.garden.attachments[object()] = ["x"]
    for _ in range(4):
        paint(scene)
    panel = scene.sign_panel_rect
    assert panel is not None and scene.side_height() > 300
    assert 0 <= panel.left and panel.right <= 158
    assert panel.top >= 10 + scene.side_height()
    assert panel.bottom <= 800 - 160 - 84          # не заходит на круг энергии (центр 640, радиус 84)
    assert len(scene.sign_slots) == 5
