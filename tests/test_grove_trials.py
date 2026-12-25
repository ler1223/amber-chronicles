"""Стражи-испытания Рощи: чипы сборок, три босса и рекорды."""
import json

import pygame
import pytest

from deck import boss_rules, cardface as CF, gfx as G, model as M
from ui import theme as T
from grove.combat import GroveBattle
from grove.run import Journey
from grove.screens import GroveGame, GroveFightScreen
from grove.trials import (TRIAL_BOSSES, TRIAL_ORDER, TrialJourney, chip_cards, evaluate_trial,
                          medal_text, record_text, update_trial_record)
from grove.voyage_battle import VoyageBattle
from tests.test_expedition import ED
from tests.test_grove_voyage import draft


def paint(scene, size=(1280, 800)):
    pygame.font.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((16, 16))
    canvas = G.Canvas(pygame.Surface(size))
    with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
        scene.draw(canvas)
    return canvas.native


def boss_chip(tmp_path=None):
    j = Journey(tmp_path / "trial.json" if tmp_path else None, 11)
    j.start(1, 1)
    card = j.run.deck[0]
    j.marks[card.uid] = [{"key": "care", "partner": None}]
    j.run.relics.append(dict(j.data["relics"]["relics"]["spin_top"], id="spin_top"))
    j.stage = len(j.sortie.route) - 1
    j.phase = "battle"
    chip = j.capture_boss_chip()
    if tmp_path is not None:
        j.save()
    return j, chip


def test_chip_is_saved_before_boss_and_contains_only_deck_state(tmp_path):
    j, chip = boss_chip(tmp_path)
    assert chip is not None and j.trials_unlocked
    assert chip["label"] == "Школа 1 · Трон короля слизней"
    assert len(chip["deck"]) == len(j.run.deck)
    assert "relics" not in chip and j.run.relics
    first = j.run.deck[0]
    assert str(first.uid) in chip["marks"]
    assert chip["marks"][str(first.uid)][0]["key"] == "care"

    loaded = Journey(tmp_path / "trial.json")
    assert loaded.trials_unlocked and loaded.chips[0]["id"] == chip["id"]
    # повторная запись того же этапа обновляет чип, а не плодит копии
    j.capture_boss_chip()
    assert len(j.chips) == 1

    trial = TrialJourney(j, chip, "clock")
    assert trial.run.hp == trial.run.max_hp == j.data["heroes"]["heroes"]["elf"]["hp"]
    assert trial.run.relics == []
    assert trial.run.deck[0].name == first.name
    assert trial.slots(trial.run.deck[0])[0]["key"] == "care"
    # три слота чипов
    for cycle in range(4):
        j.level = 4
        j.cycle = cycle
        j.build_free_route()
        j.stage = 4
        j.phase = "battle"
        j.capture_boss_chip()
    assert len(j.chips) == 3


def test_boss_transition_auto_saves_chip(tmp_path):
    j = Journey(tmp_path / "boss.json", 11)
    j.start(1, 1)
    j.stage = 4
    j.phase = "reward"
    j.camp_pending = []
    j.leave_camp()
    assert j.stage == 5 and j.phase == "battle"
    assert j.trials_unlocked and j.chips[-1]["boss"] == "Трон короля слизней"


def test_clock_boss_rule_phase_immortal_and_limit():
    j, chip = boss_chip()
    b = GroveBattle(ED, TrialJourney(j, chip, "clock"))
    assert b.boss_rule_name == "Песочные часы"
    assert "песчинок 15/15" in b.boss_rule_state
    boss = b.foes()[0]
    boss_rules.on_card_played(b, M.Card("e_basic_attack", b.run.defs), "main")
    assert b.boss_rule_data["clock"] == 14
    b.boss_rule_data["clock"] = 1
    hp = b.hero.hp
    boss_rules.on_player_end(b)
    assert b.hero.hp == hp - 12
    assert b.boss_rule_data["clock"] == 8
    boss.hp = 60
    b.hurt(boss, 1, b.hero, "melee")
    assert boss.phase == 1 and boss.clock_max == 10
    assert "/10" in boss_rules._clock_state(b, boss)
    hp = b.hero.hp
    b.boss_rule_data["clock"] = 2
    boss_rules.on_player_end(b)
    assert b.hero.hp == hp - 14 and b.boss_rule_data["clock"] == 8
    # бессмертие: смертельный удар восстанавливает Часового, а урон идёт в счёт
    dealt = boss.trial_damage
    b.hurt(boss, 999, b.hero, "melee")
    assert boss.alive and boss.hp == boss.max_hp
    assert boss.trial_damage > dealt and b.result is None
    b.turn = 10
    boss_rules.on_player_end(b)
    assert b.result == "victory" and b.boss_rule_data["trial_done"]
    result = evaluate_trial("clock", b)
    assert result["completed"] and result["victory"]
    assert result["damage"] == boss.trial_damage
    rec, best = update_trial_record({}, "clock", result)
    assert best and rec["cleared"] and rec["best_score"] == result["damage"]
    assert record_text("clock", rec) == f"Лучший урон: {result['damage']}"


def test_heart_boss_roots_protect_regrow_and_score():
    j, chip = boss_chip()
    b = GroveBattle(ED, TrialJourney(j, chip, "heart"))
    boss = next(u for u in b.foes() if u.eid == "trial_heart")
    roots = [u for u in b.foes() if u.eid == "trial_root"]
    assert len(roots) == 3
    assert boss_rules.before_damage(b, boss, 40, b.hero, "melee") == 10
    for r in list(roots):
        b.hurt(r, 999, b.hero, "melee")
    assert not [u for u in b.foes() if u.eid == "trial_root"]
    assert boss.ds["stun"]
    assert b.boss_rule_data["heart_roots_felled"] == 3
    hp = boss.hp
    b.hurt(boss, 40, b.hero, "melee")
    assert hp - boss.hp == 40
    assert boss.trial_damage == 40
    boss_rules.on_player_turn(b)
    assert len([u for u in b.foes() if u.eid == "trial_root"]) == 3
    assert "корней 3/3" in b.boss_rule_state

    # Сердце бессмертно: смертельный удар восстанавливает его, бой продолжается
    b.hurt(boss, 9999, b.hero, "melee")
    assert boss.alive and boss.hp == boss.max_hp and b.result is None
    assert boss.trial_damage > 40
    b.turn = 12
    boss_rules.on_player_end(b)
    assert b.result == "victory" and b.boss_rule_data["trial_done"]
    result = evaluate_trial("heart", b)
    assert result["completed"] and result["objectives"] == 3
    assert result["score"] == result["damage"] + 3 * 15
    rec, best = update_trial_record({}, "heart", result)
    assert best and rec["cleared"] and rec["best_score"] == result["score"]
    assert record_text("heart", rec) == f"Лучший счёт: {result['score']}"


def test_endless_boss_twelve_turns_growth_immortal_and_score():
    j, chip = boss_chip()
    b = GroveBattle(ED, TrialJourney(j, chip, "endless"))
    boss = b.foes()[0]
    assert b.boss_rule_name == "Вечность"
    b.hurt(boss, 134, b.hero, "melee")
    assert "урон 134" in b.boss_rule_state
    # смертельный удар заполняет полосу заново, но весь урон остаётся в счёте
    b.hurt(boss, 99999, b.hero, "melee")
    assert boss.alive and boss.hp == boss.max_hp and b.result is None
    assert boss.trial_damage == boss.max_hp
    b.turn = 2
    boss_rules.on_player_end(b)
    assert boss.ds["strength"] == 1
    b.turn = 12
    boss_rules.on_player_end(b)
    assert b.result == "victory" and b.boss_rule_data["trial_done"]
    result = evaluate_trial("endless", b)
    assert result["damage"] == boss.max_hp and result["victory"] and result["completed"]
    rec, best = update_trial_record({}, "endless", result)
    assert best and rec["cleared"]
    assert record_text("endless", rec) == f"Лучший урон: {boss.max_hp}"


@pytest.mark.parametrize("boss_id", TRIAL_ORDER)
def test_all_trial_guardians_are_immortal(boss_id):
    j, chip = boss_chip()
    b = GroveBattle(ED, TrialJourney(j, chip, boss_id))
    boss = next(u for u in b.foes() if getattr(u, "eid", None) == TRIAL_BOSSES[boss_id]["enemy"])
    assert boss_rules.immortal(boss)
    b.hurt(boss, 99999, b.hero, "melee")
    assert boss.alive and boss.hp == boss.max_hp and b.result is None
    assert boss.trial_damage > 0


def test_colossus_survival_grows_and_scores_turns():
    j, chip = boss_chip()
    b = GroveBattle(ED, TrialJourney(j, chip, "colossus"))
    boss = b.foes()[0]
    for _ in range(3):
        boss_rules.on_player_end(b)
    assert boss.ds["strength"] == 3
    b.hurt(boss, 50, b.hero, "melee")
    b.turn = 7
    b.hurt(b.hero, 99999, boss, "melee")
    assert b.result == "defeat"
    result = evaluate_trial("colossus", b)
    assert result["completed"] and not result["victory"] and result["turns"] == 7
    assert result["damage"] == 50
    rec, best = update_trial_record({}, "colossus", result)
    assert best and rec["cleared"] and rec["best_score"] == 7
    assert record_text("colossus", rec) == "Лучшее время: 7 ход(ов)"
    assert medal_text("colossus", rec) == "Бронза"


def test_herald_decree_violation_and_limit():
    j, chip = boss_chip()
    b = GroveBattle(ED, TrialJourney(j, chip, "herald"))
    boss = b.foes()[0]
    boss_rules.on_player_turn(b)
    decree = b.boss_rule_data["herald_decree"]
    assert len(decree) == 1
    forbidden = next(c for c in b.run.deck if c.d.get("type") in decree)
    shield, strength = boss.shield, boss.ds["strength"]
    boss_rules.on_card_played(b, forbidden, "main")
    assert boss.shield == shield + 8 and boss.ds["strength"] == strength + 1
    allowed = next((c for c in b.run.deck if c.d.get("type") not in decree), None)
    if allowed is not None:
        boss_rules.on_card_played(b, allowed, "main")
        assert boss.shield == shield + 8 and boss.ds["strength"] == strength + 1
    boss.shield = 0
    b.hurt(boss, 70, b.hero, "melee")
    b.turn = 10
    boss_rules.on_player_end(b)
    assert b.result == "victory" and b.boss_rule_data["trial_done"]
    result = evaluate_trial("herald", b)
    assert result["completed"] and result["damage"] == 70 and result["score"] == 70


def test_spinner_cocoons_objective_and_hatching():
    j, chip = boss_chip()
    b = GroveBattle(ED, TrialJourney(j, chip, "spinner"))
    boss = b.foes()[0]
    boss_rules.on_player_turn(b)
    cocoons = [u for u in b.foes() if u.eid == "trial_cocoon"]
    assert len(cocoons) == 1
    b.hurt(boss, 50, b.hero, "melee")
    b.hurt(cocoons[0], 99, b.hero, "melee")
    assert not [u for u in b.foes() if u.eid == "trial_cocoon"]
    assert b.boss_rule_data["spinner_cocoons"] == 1
    # неразбитый кокон раскрывается в конце хода и усиливает стража
    boss_rules.on_player_turn(b)
    assert len([u for u in b.foes() if u.eid == "trial_cocoon"]) == 1
    shield, strength = boss.shield, boss.ds["strength"]
    boss_rules.on_player_end(b)
    assert boss.shield == shield + 8 and boss.ds["strength"] == strength + 1
    assert not [u for u in b.foes() if u.eid == "trial_cocoon"]
    assert b.boss_rule_data["spinner_cocoons"] == 1
    b.turn = 10
    boss_rules.on_player_end(b)
    assert b.result == "victory" and b.boss_rule_data["trial_done"]
    result = evaluate_trial("spinner", b)
    assert result["damage"] == 50 and result["objectives"] == 1
    assert result["score"] == 65
    rec, best = update_trial_record({}, "spinner", result)
    assert best and rec["best_score"] == 65
    assert record_text("spinner", rec) == "Лучший счёт: 65"


def test_trial_ui_start_record_and_return_without_touching_real_run(tmp_path):
    j, chip = boss_chip(tmp_path)
    j.stage = len(j.sortie.route) - 1
    j.phase = "battle"
    chip = j.capture_boss_chip()
    j.save()
    real_phase = j.phase
    real_hp, real_gold = j.run.hp, j.run.gold
    real_deck = [c.uid for c in j.run.deck]
    real_relics = [r["id"] for r in j.run.relics]
    game = GroveGame(j, ED, "oak")
    game.open_trials(back=game.home)
    assert game.scene.title == "Стражи · Испытания" and len(game.scene.options) == len(TRIAL_ORDER)
    paint(game.scene)
    paint(game.scene, (3440, 1440))
    for boss_id in TRIAL_ORDER:
        game.trial_chips(boss_id)
        assert game.scene.options and game.scene.options[0].collection
        paint(game.scene)
    game.trial_chips("clock")
    chip_id = chip["id"]
    game.start_trial(chip_id, "clock")
    assert isinstance(game.journey, TrialJourney)
    assert isinstance(game.scene, GroveFightScreen)
    assert game.scene.b.boss_rule_name == "Песочные часы"
    assert game.scene.b.hero.hp == game.scene.b.hero.max_hp
    assert game.scene.b.run.relics == []
    paint(game.scene)
    b = game.scene.b
    b.hurt(b.foes()[0], 100, b.hero, "melee")
    b.turn = 10
    boss_rules.on_player_end(b)
    assert b.result == "victory"
    game.battle_over(b)
    assert game.journey is j and j.phase == real_phase
    assert j.trial_records["clock"]["best_turns"] == 10
    assert j.trial_records["clock"]["best_score"] == 100
    assert j.trial_records["clock"]["cleared"]
    assert "Испытание пройдено" in game.scene.title
    paint(game.scene)
    loaded = Journey(tmp_path / "trial.json")
    assert loaded.trial_records["clock"]["best_turns"] == 10
    assert loaded.trial_records["clock"]["best_score"] == 100

    # поражение не меняет фазу настоящего забега и не затирает рекорд
    game.start_trial(chip_id, "clock")
    game.scene.b.result = "defeat"
    game.scene.b.turn = 9
    game.battle_over(game.scene.b)
    assert j.phase == real_phase and j.run.hp == real_hp and j.run.gold == real_gold
    assert [c.uid for c in j.run.deck] == real_deck
    assert [r["id"] for r in j.run.relics] == real_relics
    assert j.trial_records["clock"]["best_turns"] == 10
    assert j.trial_records["clock"]["best_score"] == 100
    assert j.trial_records["clock"]["attempts"] == 2


def test_trial_survival_result_screen(tmp_path):
    j, chip = boss_chip(tmp_path)
    j.save()
    game = GroveGame(j, ED, "oak")
    game.open_trials(back=game.home)
    game.start_trial(chip["id"], "colossus")
    b = game.scene.b
    b.turn = 7
    b.hurt(b.hero, 99999, b.foes()[0], "melee")
    assert b.result == "defeat"
    game.battle_over(b)
    assert game.journey is j
    rec = j.trial_records["colossus"]
    assert rec["cleared"] and rec["best_score"] == 7
    assert "Испытание завершено" in game.scene.title
    assert "Пережито ходов: 7" in game.scene.lead
    paint(game.scene)


def test_trial_uses_saved_voyage_runes_and_props(tmp_path):
    j, v = draft(path=tmp_path / "voyage.json")
    card = j.run.deck[0]
    j.marks.setdefault(card.uid, []).append({"key": "red", "partner": None, "uses": 0})
    v.s["props"][str(card.uid)] = {"rank": 3, "extra": 1, "damage": 4}
    j.stage = 4
    j.phase = "battle"
    chip = j.capture_boss_chip()
    trial = TrialJourney(j, chip, "endless")
    assert trial.voyage and trial.voyage["active"] == j.voyage["active"]
    battle = VoyageBattle(ED, trial)
    card = next(c for c in battle.run.deck if c.uid == card.uid)
    assert "red" in battle.keys(card)
    assert battle.v.s["props"][str(card.uid)]["damage"] == 4
    assert len(chip_cards(chip, j.data["cards"]["cards"], j.data["gods"]["gods"])) == len(j.run.deck)


def test_old_save_without_trials_fields_loads_with_defaults(tmp_path):
    path = tmp_path / "old.json"
    j = Journey(path, 11)
    j.start(1, 1)
    payload = json.loads(path.read_text(encoding="utf-8"))
    for key in ("chips", "trial_records", "trials_unlocked"):
        payload.pop(key, None)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    loaded = Journey(path)
    assert loaded.chips == [] and loaded.trial_records == {} and not loaded.trials_unlocked


def test_trials_are_locked_until_first_boss(tmp_path):
    j = Journey(tmp_path / "locked.json", 11)
    j.start(1, 1)
    game = GroveGame(j, ED, "oak")
    game.open_trials(back=game.home)
    assert "Испытания откроются" in game.scene.lead
    assert not j.trials_unlocked
