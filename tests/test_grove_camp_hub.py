"""Хаб Большой вылазки: без дублей навигации, котелок лечит +2 HP один раз за привал."""
import pygame

from grove.camp import Camp, KETTLE_HEAL
from grove.run import Journey
from grove.screens import GroveGame
from grove.table import Table
from tests.test_expedition import ED
from tests.test_grove_voyage import draft


def finish_draft(v):
    while v.s["choices"]:
        v.choose_global(v.s["choices"][0])
    while v.s["packs"]:
        v.collect(0, [0])
    v.launch()


def click(camp, key):
    pos = next(rect.center for k, _, rect in camp.objects() if k == key)
    for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        camp.handle(pygame.event.Event(event, pos=pos, button=1))


def test_voyage_hub_has_no_duplicate_destinations(tmp_path):
    j, v = draft(path=tmp_path / "hub-nav.json")
    finish_draft(v)
    j.stage = 2
    j.phase = "reward"
    j.camp_pending = []
    j.camp_heal = (40, 50)
    j.run.hp = 50
    game = GroveGame(j, ED, "oak")
    camp = Camp(game)
    camp.relayout(1280, 800)
    assert [key for key, _, _ in camp.objects()] == ["cards", "seals", "lantern", "tea", "road"]
    for key, tab in (("cards", "loot"), ("seals", "deck"), ("lantern", "hero")):
        camp = Camp(game)
        game.scene = camp
        click(camp, key)
        assert isinstance(game.scene, Table) and game.scene.tab == tab


def test_kettle_heals_2_hp_once_per_camp_and_persists(tmp_path):
    j, v = draft(path=tmp_path / "hub-kettle.json")
    finish_draft(v)
    j.stage = 2
    j.phase = "reward"
    j.camp_pending = []
    j.camp_heal = (30, 40)
    j.run.max_hp = 62
    j.run.hp = 40
    game = GroveGame(j, ED, "oak")
    camp = Camp(game)
    game.scene = camp
    click(camp, "tea")
    assert j.run.hp == 40 + KETTLE_HEAL
    assert j.camp_kettle == f"{j.attempt}:{j.cycle}:{j.stage}"
    assert f"+{KETTLE_HEAL} HP" in camp.message
    assert Journey(j.path).camp_kettle == j.camp_kettle
    # Возврат на тот же привал из стола не даёт лечиться повторно.
    camp = Camp(game)
    game.scene = camp
    click(camp, "tea")
    assert j.run.hp == 40 + KETTLE_HEAL and "уже" in camp.message
    # На следующем привале котелок снова доступен.
    j.stage += 1
    camp = Camp(game)
    game.scene = camp
    click(camp, "tea")
    assert j.run.hp == 40 + 2 * KETTLE_HEAL
    # При полном здоровье эффект не расходуется.
    j.run.hp = j.run.max_hp
    j.stage += 1
    camp = Camp(game)
    game.scene = camp
    click(camp, "tea")
    assert j.run.hp == j.run.max_hp and "полное" in camp.message
