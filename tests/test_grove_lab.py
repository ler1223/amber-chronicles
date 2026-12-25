"""Полигон карт Рощи: любые карты в бою, манекен/враги и заметки для правок."""
import json
from datetime import datetime

import pygame

from deck.battle import finish
from grove.elf_game import ElfGame
from grove.elf_lobby import ElfHome
from grove.lab import (LAB_DUMMY, LabCardBrowser, LabEnemyScreen, LabFight, LabJourney, LabScreen,
                       lab_catalogue, lab_starter)
from grove.notes import CardNotes
from grove.roster import NAMES
from grove.run import Journey
from tests.test_expedition import ED
from tests.test_grove_fixes import paint, ready_pygame


def make_game(tmp_path, hero="elf"):
    ready_pygame()
    j = Journey(tmp_path / "grove.json", 7, hero)
    game = ElfGame(j, ED)
    game.card_notes = CardNotes(tmp_path / "notes.json")
    return game, j


def drawn(scene, n=3):
    for _ in range(n):
        paint(scene)


def test_card_notes_accumulate_and_write_json_and_markdown(tmp_path):
    notes = CardNotes(tmp_path / "notes.json")
    t1, t2 = datetime(2026, 12, 24, 15, 30), datetime(2026, 12, 24, 16, 5)
    assert notes.add("gh_shot", "Ядовитый наконечник", "Слишком громкий звук выстрела", hero="hunter", now=t1)
    assert notes.add("gh_shot", "Ядовитый наконечник", "Не видно иконку яда на цели", hero="hunter", now=t2)
    assert notes.add("gh_shot", "Ядовитый наконечник", "   ", now=t2) is False
    assert notes.add("e_moon_arrow", "Лунная стрела", "Проверить полёт", hero="elf", now=t2)

    text = notes.text("gh_shot")
    assert "[24.12 15:30] Слишком громкий звук выстрела" in text
    assert "[24.12 16:05] Не видно иконку яда на цели" in text
    assert notes.has("gh_shot") and notes.count() == 2

    data = json.loads((tmp_path / "notes.json").read_text(encoding="utf-8"))
    assert data["gh_shot"]["name"] == "Ядовитый наконечник"
    assert data["gh_shot"]["hero"] == "hunter"
    assert data["gh_shot"]["updated"] == "2026-12-24T16:05:00"

    md = (tmp_path / "notes.md").read_text(encoding="utf-8")
    assert "## Ядовитый наконечник · `gh_shot`" in md
    assert "## Лунная стрела · `e_moon_arrow`" in md
    assert "Слишком громкий звук выстрела" in md and "Проверить полёт" in md

    again = CardNotes(tmp_path / "notes.json")
    assert again.has("gh_shot") and again.count() == 2
    assert again.remove("e_moon_arrow") and again.count() == 1


def test_lab_catalogue_has_all_heroes_neutral_cards_and_tokens():
    cat = lab_catalogue()
    assert {"gh_shot", "gm_strike", "p_bolt", "e_moon_arrow"} <= set(cat["defs"])
    assert "gh_shot" in cat["pools"]["hunter"]
    assert "arrow_venom" in cat["pools"]["hunter"]                 # Стрелы-токены Охотницы
    assert "f_equinox" in cat["pools"]["elf"]                      # фейские карты Эльфа
    assert "t_spirit_ash_draft" in cat["pools"]["pyro"]            # гибридные токены Пиромантки
    neutral = set(cat["neutral"])
    assert neutral and neutral <= set(cat["pools"]["hunter"])
    for hero in NAMES:
        pool = cat["pools"][hero]
        assert len(pool) == len(set(pool)) > 150
        assert all(cid in cat["defs"] for cid in pool)
        assert 1 <= len(lab_starter(hero)) <= 20


def test_lab_journey_builds_dummy_battle_and_restores_real_run(tmp_path):
    j = Journey(tmp_path / "grove.json", 7, "hunter")
    game = ElfGame(j, ED)
    game.card_notes = CardNotes(tmp_path / "notes.json")
    game.card_lab(hero="hunter")
    screen = game.scene
    assert isinstance(screen, LabScreen) and screen.hero == "hunter"
    assert game.journey is j and screen.deck

    screen.deck[:] = ["gh_shot", "gh_shot", "gh_dodge", "gh_step", "gh_step"]
    screen.enemies[:] = []
    screen.start()
    fight = game.scene
    assert isinstance(fight, LabFight)
    assert game.journey is fight.b.journey and getattr(game.journey, "lab", False)
    assert game.journey is not j
    dummy = fight.b.foes()[0]
    assert dummy.eid == LAB_DUMMY and dummy.name == "Манекен" and dummy.hp == dummy.max_hp == 999
    hp = fight.b.hero.hp
    finish(fight.b.end_turn())
    assert fight.b.hero.hp == hp and dummy.alive and dummy.hp == 999   # манекен не атакует

    # Любую карту можно положить в руку прямо в бою.
    before = len(fight.b.hand)
    assert fight.give_card("e_moon_arrow") is True
    assert len(fight.b.hand) == before + 1 and fight.b.hand[-1].cid == "e_moon_arrow"

    drawn(fight, 2)
    fight.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert game.scene is screen and game.journey is j
    game.leave_lab()
    assert game.journey is j

    # Выбор настоящего врага из бестиария тоже работает.
    lab = LabJourney("hunter", ["gh_shot", "gh_dodge"], ["slime"], seed=1)
    assert lab.fight()["enemies"][0][0] == "slime"
    screen.enemies[:] = ["slime"]
    screen.start()
    assert game.scene.b.foes()[0].name == "Болотный слизень"


def test_lab_note_editor_and_card_picker_from_battle(tmp_path):
    game, j = make_game(tmp_path, "elf")
    game.card_lab(hero="elf")
    screen = game.scene
    screen.deck[:] = ["e_moon_arrow"] * 5
    screen.start()
    fight = game.scene
    assert isinstance(fight, LabFight)
    drawn(fight)
    card = fight.b.hand[0]

    # N -> поле ввода -> Enter сохраняет заметку и пишет файлы.
    fight.open_note(card)
    for ch in "Слишком":
        fight.handle(pygame.event.Event(pygame.TEXTINPUT, text=ch))
    fight.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert fight.note_editor is None
    assert "Слишком" in game.card_notes.text(card.cid)
    assert (tmp_path / "notes.json").exists() and (tmp_path / "notes.md").exists()
    drawn(fight)

    # C -> список всех карт; клик кладёт выбранную карту в руку и закрывает список.
    fight.open_picker()
    seam_name = fight.browser.card("g_seam").name
    fight.browser.set_query(seam_name)
    drawn(fight)
    rect, cid = next((r, c) for r, c in fight.browser.rects if c == "g_seam")
    before = len(fight.b.hand)
    fight.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert fight.picker is None
    assert len(fight.b.hand) == before + 1 and fight.b.hand[-1].cid == cid

    # ПКМ в списке открывает заметку, после сохранения список остаётся открытым.
    fight.open_picker()
    moon_name = fight.browser.card("e_moon_arrow").name
    fight.browser.set_query(moon_name)
    drawn(fight)
    rect, cid = next((r, c) for r, c in fight.browser.rects if c == "e_moon_arrow")
    fight.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=rect.center))
    assert fight.picker is not None and fight.note_editor is not None
    fight.handle(pygame.event.Event(pygame.TEXTINPUT, text="Ещё раз"))
    fight.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert fight.note_editor is None and fight.picker is not None
    assert "Ещё раз" in game.card_notes.text("e_moon_arrow")
    fight.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert fight.picker is None


def test_lab_entry_from_elf_home_and_gallery_and_enemy_screen(tmp_path):
    game, j = make_game(tmp_path, "elf")
    home = game.scene
    assert isinstance(home, ElfHome)
    row = next(i for i, r in enumerate(home.rows) if r[0] == "Полигон карт")
    drawn(home)
    assert all(0 < home.boxes[i].bottom < 740 for i in range(len(home.rows)))
    home.activate(row)
    assert isinstance(game.scene, LabScreen) and game.scene.hero == "elf" and game.journey is j
    lab = game.scene
    drawn(lab)
    # Экран противников: манекен по умолчанию, можно выбрать врага и вернуться.
    lab.open_enemies()
    enemy_screen = game.scene
    assert isinstance(enemy_screen, LabEnemyScreen) and enemy_screen.selected_dummy()
    drawn(enemy_screen)
    row_rect, eid = enemy_screen.rows[0]
    enemy_screen.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=row_rect.center))
    assert lab.enemies == [eid]
    drawn(enemy_screen)
    dummy_rect = next(r for r, action in enemy_screen.buttons if action == "dummy")
    enemy_screen.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=dummy_rect.center))
    assert lab.enemies == []
    enemy_screen.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert game.scene is lab
    game.leave_lab()
    assert isinstance(game.scene, ElfHome) and game.journey is j

    # Галерея героев: кнопка «Полигон карт · V» открывает полигон выбранного героя.
    game.heroes()
    gallery = game.scene
    gallery.select(2)
    drawn(gallery)
    for et in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        gallery.handle(pygame.event.Event(et, button=1, pos=gallery.lab_rect.center))
    assert isinstance(game.scene, LabScreen) and game.scene.hero == list(NAMES)[2]
    game.leave_lab()
    assert game.journey is j


def test_lab_deck_builder_does_not_enlarge_card_on_hover(tmp_path):
    game, _j = make_game(tmp_path, "hunter")
    game.card_lab(hero="hunter")
    lab = game.scene
    drawn(lab)
    calls = []
    lab.browser.big_preview = lambda *a, **k: calls.append((a, k))
    rect, _cid = lab.browser.rects[0]
    lab.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=rect.center))
    drawn(lab)
    assert lab.hover is not None and calls == []


def test_lab_browser_filters_search_and_notes_marker(tmp_path):
    game, _j = make_game(tmp_path, "hunter")
    game.card_notes.add("gh_shot", "Выстрел", "Проверить звук", hero="hunter")
    browser = LabCardBrowser(game, "hunter")
    assert "gh_shot" in browser.items and "arrow_venom" in browser.items
    browser.set_filter("noted")
    assert browser.items == ("gh_shot",)
    browser.set_filter("tokens")
    assert browser.items and all(cid in browser.data["tokens"] for cid in browser.items)
    browser.set_filter("all")
    browser.set_query("яд")
    assert browser.items and all("яд" in " ".join((browser.card(cid).name, *browser.card(cid).tags,
                                                  browser.card(cid).text("main"))).casefold()
                                 for cid in browser.items)
