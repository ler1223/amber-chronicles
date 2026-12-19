"""Проработка врагов в обычном elf_run: роли, тактики, новые существа ранних встреч."""
import json
from pathlib import Path

from deck.battle import finish
from grove.combat import GroveBattle
from grove.run import Journey
from grove.screens import GroveGame
from grove.voyage import Voyage
from tests.test_expedition import ED
from tests.test_grove_fixes import finish_draft, paint, ready_pygame

ROOT = Path(__file__).resolve().parents[1]


def enemy_data():
    data = json.loads((ROOT / "data" / "deck" / "enemies.json").read_text(encoding="utf-8"))
    return data, data["enemies"]


def test_swamp_early_enemies_have_roles_and_signature_tactics():
    data, E = enemy_data()
    labelled = ("slime", "bog_archer", "beetle", "frog_shaman", "toxic_slime", "mosquito_swarm",
                "poacher", "will_wisp", "reed_militia", "thorn_boar", "bog_horror", "rust_captain",
                "rust_merc", "slime_king", "toad_queen", "kvaks")
    for eid in labelled:
        assert E[eid].get("role_name") and E[eid].get("tactic"), eid
    assert E["beetle"]["keep_range"] == 3
    assert [m["kind"] for m in E["beetle"]["cycle"]] == ["charge", "block"]
    assert E["beetle"]["on_death"]["fire_cell"] is True
    assert E["thorn_boar"]["cycle"][0]["kind"] == "charge" and E["thorn_boar"]["cycle"][0]["push"] == 1
    assert E["bog_archer"]["cycle"][0]["shape"] == "cell"
    # новые существа добавлены в ранние пулы болота
    pools = {p["name"]: p for p in data["chapters"][0]["floors"][0]["pools"]["battle"]}
    assert "reed_militia" in pools["Камыши"]["enemies"]
    assert "frog_shaman" in pools["Комариная топь"]["enemies"]
    assert "thorn_boar" in pools["Огненное гнездо"]["enemies"]


def test_normal_mode_early_swamp_fights_and_tooltips(tmp_path):
    ready_pygame()
    j = Journey(tmp_path / "normal_enemies.json", 5, "pyro")
    j.start(4, draft=True)
    finish_draft(Voyage(j))
    game = GroveGame(j, ED, "oak")
    game.battle()
    scene, b = game.scene, game.scene.b
    for _ in range(20):
        scene.update(.05)
    assert j.fight()["name"] == "Браконьеры"
    rows = scene.enemy_tip_rows(b.foes()[0])
    assert any("Роль: Амбашер" in text and "Залп из засады" in text for text, _, _ in rows)
    paint(scene)
    # вторая встреча большой вылазки — «Камыши» с новым ополченцем
    j.stage = 1
    game.battle()
    scene2, b2 = game.scene, game.scene.b
    for _ in range(20):
        scene2.update(.05)
    assert {u.eid for u in b2.foes()} == {"slime", "bog_archer", "reed_militia"}
    for _ in range(3):
        b2.hero.hp = b2.hero.max_hp
        finish(b2.end_turn())
    assert b2.foes()
    rows = scene2.enemy_tip_rows(next(u for u in b2.foes() if u.eid == "reed_militia"))
    assert any("Роль: Поддержка" in text and "Сомкнуть ряды" in text for text, _, _ in rows)


def test_old_school_fire_nest_has_new_creatures_and_works():
    j = Journey(None, 5, "elf")
    j.start(1)
    j.stage = 2
    b = GroveBattle(ED, j)
    assert {u.eid for u in b.foes()} == {"beetle", "slime_small", "thorn_boar"}
    for _ in range(2):
        b.hero.hp = b.hero.max_hp
        finish(b.end_turn())
    assert b.turn >= 3
