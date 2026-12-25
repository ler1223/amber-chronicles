"""Загадка Рощи: быстрый сбор из трёх карт и один сложный бой."""
import pygame
import pytest

from grove.elf_game import ElfGame
from grove.elf_lobby import ElfHome
from grove.combat import GroveBattle
from grove.puzzle import (ELF_BUCKETS, HERO_BUCKETS, PICKS, PUZZLE_GUARDIAN, PUZZLE_ROLE,
                          PUZZLE_SCALES, PUZZLE_TACTIC, PuzzleDraft, PuzzleFight, PuzzleJourney,
                          PuzzleResult, puzzle_cards, puzzle_deck_ids, puzzle_offers)
from grove.run import Journey
from tests.test_expedition import ED
from tests.test_grove_fixes import paint, ready_pygame


def pass_draft(draft):
    for key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_1, pygame.K_2):
        draft.handle(pygame.event.Event(pygame.KEYDOWN, key=key))


def test_puzzle_offers_and_guardian_data():
    j = Journey(None, 1, "elf")
    defs = j.data["cards"]["cards"]
    ids = [cid for bucket in ELF_BUCKETS for cid in bucket]
    assert len(ids) == len(set(ids))
    assert all(cid in defs for cid in ids)

    offers = puzzle_offers(4242)
    assert len(offers) == PICKS
    flat = [cid for offer in offers for cid in offer]
    assert len(flat) == 15 and len(set(flat)) == 15
    assert offers == puzzle_offers(4242) and offers != puzzle_offers(4243)
    for offer in offers:
        assert len(offer) == 3 and len(set(offer)) == 3
        for bucket in ELF_BUCKETS:
            assert sum(cid in bucket for cid in offer) == 1

    assert PUZZLE_GUARDIAN["role_name"] == PUZZLE_ROLE
    assert PUZZLE_GUARDIAN["tactic"] == PUZZLE_TACTIC
    assert PUZZLE_GUARDIAN["grow"] == 2
    assert [m["kind"] for m in PUZZLE_GUARDIAN["cycle"]] == ["zone", "zone", "shot", "melee"]
    assert [m["kind"] for m in PUZZLE_GUARDIAN["phases"][0]["cycle"]] == ["charge", "zone", "zone", "melee"]
    assert "resist" not in str(PUZZLE_GUARDIAN).casefold()

    deck = puzzle_deck_ids(j.data, 4242, ("e_moon_arrow", "e_moon_shield", "e_moon_arrow",
                                         "e_moon_arrow", "e_moon_arrow"))
    assert len(deck) == 10
    assert deck[:5] == ("e_basic_attack", "e_basic_attack", "e_basic_defense",
                        "e_basic_move", "e_basic_move")


def test_puzzle_pools_work_for_every_gallery_hero():
    for hero in ("elf", "pyro", "merc", "hunter"):
        j = Journey(None, 1, hero)
        defs = j.data["cards"]["cards"]
        buckets = HERO_BUCKETS[hero]
        ids = [cid for bucket in buckets for cid in bucket]
        assert len(ids) == len(set(ids))
        assert all(cid in defs for cid in ids), hero
        offers = puzzle_offers(4242, hero)
        assert len(offers) == PICKS
        flat = [cid for offer in offers for cid in offer]
        assert len(flat) == 15 and len(set(flat)) == 15
        for offer in offers:
            for bucket in buckets:
                assert sum(cid in bucket for cid in offer) == 1
        picks = tuple(offer[0] for offer in offers)
        deck = puzzle_deck_ids(j.data, 4242, picks, hero)
        assert len(deck) == 10 and list(deck[5:]) == list(picks)
        puzzle = PuzzleJourney(hero, 4242, picks)
        assert puzzle.hero == hero and len(puzzle.run.deck) == 10
        battle = GroveBattle(ED, puzzle)
        assert battle.hero and battle.foes()[0].eid == "puzzle_guardian"
        assert hero in PUZZLE_SCALES
    # Потолок Пиромантки: карты колоды платят жаром и получают жар-цену.
    pyro = PuzzleJourney("pyro", 4242, tuple(puzzle_offers(4242, "pyro")[0]))
    assert all(card.heat_payment for card in pyro.run.deck)


def test_gallery_shortcut_starts_puzzle_for_selected_hero(tmp_path):
    ready_pygame()
    path = tmp_path / "gallery-puzzle.json"
    j = Journey(path, 7, "elf")
    game = ElfGame(j, ED)
    game.heroes()
    gallery = game.scene
    paint(gallery)
    gallery.select(gallery.options.index("pyro"))
    for ev_type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        gallery.handle(pygame.event.Event(ev_type, button=1, pos=gallery.puzzle_rect.center))
    draft = game.scene
    assert isinstance(draft, PuzzleDraft) and draft.hero == "pyro"
    assert game.journey is game.profiles["pyro"] and game._puzzle_real is game.profiles["pyro"]
    paint(draft)
    assert not path.exists()
    draft.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert game.journey is game.profiles["pyro"] and game._puzzle_real is None
    assert not path.exists()


def test_puzzle_draft_has_five_picks_and_no_save(tmp_path):
    ready_pygame()
    path = tmp_path / "puzzle.json"
    j = Journey(path, 7, "elf")
    game = ElfGame(j, ED)
    assert isinstance(game.scene, ElfHome)
    row = next(i for i, row in enumerate(game.scene.rows) if row[0] == "Загадка Рощи")
    game.scene.activate(row)
    draft = game.scene
    assert isinstance(draft, PuzzleDraft) and 1000 <= draft.seed <= 9999
    assert draft.picks == [] and not draft.ready
    paint(draft)
    paint(draft, (960, 600))
    paint(draft, (1920, 1080))
    assert not path.exists()  # загадка не пишет в сохранение и не трогает поход

    # выбрать пять раз по одной из трёх карт
    picks = []
    for _ in range(PICKS):
        offer = draft.offers[len(picks)]
        key = (pygame.K_1, pygame.K_2, pygame.K_3)[len(picks) % 3]
        wanted = offer[len(picks) % 3]
        draft.handle(pygame.event.Event(pygame.KEYDOWN, key=key))
        picks.append(wanted)
        if len(picks) < PICKS:
            assert not draft.ready
    assert draft.picks == picks
    assert draft.ready and len(draft.deck_cards()) == 10
    paint(draft)
    cards = puzzle_cards(game, draft.seed, draft.picks)
    assert [c.cid for c in cards] == [c.cid for c in draft.deck_cards()]

    # отмена последнего выбора возвращает к пятой тройке
    draft.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_BACKSPACE))
    assert not draft.ready and len(draft.picks) == PICKS - 1
    draft.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_3))
    assert draft.ready and len(draft.picks) == PICKS
    assert not path.exists()


def test_puzzle_battle_result_retry_new_menu(tmp_path):
    ready_pygame()
    path = tmp_path / "puzzle-run.json"
    j = Journey(path, 7, "elf")
    game = ElfGame(j, ED)
    assert isinstance(game.scene, ElfHome)
    game.scene.activate(next(i for i, row in enumerate(game.scene.rows) if row[0] == "Загадка Рощи"))
    draft = game.scene
    pass_draft(draft)
    seed = draft.seed
    picks = tuple(draft.picks)
    draft.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    fight = game.scene
    assert isinstance(fight, PuzzleFight)
    assert isinstance(game.journey, PuzzleJourney)
    assert game.journey.puzzle_seed == seed and game.journey.puzzle_picks == picks
    assert len(game.journey.run.deck) == 10
    assert fight.b.foes() and fight.b.foes()[0].eid == "puzzle_guardian"
    assert not fight.journal_hint_visible()
    rows = fight.enemy_tip_rows(fight.b.foes()[0])
    assert any("Роль: Страж · Контролёр" in text and "Тактика: Три вопроса" in text
               for text, _, _ in rows)
    assert any("покинуть загадку" in text for text, _ in fight.mechanics_lines())
    paint(fight)

    # бой работает: несколько ходов врага, включая фазу ярости
    b = fight.b
    from deck.battle import finish
    for _ in range(4):
        b.hero.hp = b.hero.max_hp
        finish(b.end_turn())
    assert b.turn >= 3 and b.foes()
    boss = b.foes()[0]
    assert boss.eid == "puzzle_guardian" and boss.hp > 0

    # Esc в бою открывает подтверждение выхода, «Продолжить» возвращает в бой
    fight.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert game.scene is not fight and game.journey.puzzle
    continue_action = game.scene.options[0].action
    continue_action()
    assert game.scene is fight and game.journey.puzzle

    # победа ведёт на итог, возвращает настоящий поход и не пишет загадку в файл
    b.result = "victory"
    b.hero.hp = 31
    b.battle_stats.update(damage=94, taken=22, blocked=14, played=12, kills=1)
    game.battle_over(b)
    result = game.scene
    assert isinstance(result, PuzzleResult) and result.won
    assert game.journey is j and game._puzzle_real is None
    assert not path.exists()
    paint(result)

    # R на итоговом экране — та же загадка (те же предложения)
    result.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    assert isinstance(game.scene, PuzzleDraft) and game.scene.seed == seed
    assert game.scene.offers == puzzle_offers(seed)
    game.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert isinstance(game.scene, ElfHome) and game.journey is j
    assert game._puzzle_real is None


def test_puzzle_exit_and_defeat_primary_retry(tmp_path):
    ready_pygame()
    j = Journey(tmp_path / "puzzle-exit.json", 7, "elf")
    game = ElfGame(j, ED)
    game.puzzle(seed=1234)
    draft = game.scene
    assert isinstance(draft, PuzzleDraft) and draft.seed == 1234
    paint(draft)
    pass_draft(draft)
    draft.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    fight = game.scene
    assert isinstance(fight, PuzzleFight)

    # выход из боя через подтверждение
    fight.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    confirm = game.scene
    assert hasattr(confirm, "options") and len(confirm.options) == 2
    confirm.options[1].action()
    assert isinstance(game.scene, ElfHome) and game.journey is j and game._puzzle_real is None

    # поражение: Enter повторяет ту же загадку
    game.puzzle(seed=1234)
    draft = game.scene
    pass_draft(draft)
    draft.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    fight = game.scene
    fight.b.result = "defeat"
    fight.b.hero.hp = 0
    game.battle_over(fight.b)
    result = game.scene
    assert isinstance(result, PuzzleResult) and not result.won
    assert result.primary == "retry"
    paint(result)
    result.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert isinstance(game.scene, PuzzleDraft) and game.scene.seed == 1234
    assert game.scene.picks == []
    # из новой загадки можно сразу выйти в меню
    game.scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert isinstance(game.scene, ElfHome) and game.journey is j


def test_puzzle_menu_layout_with_active_run(tmp_path):
    ready_pygame()
    j = Journey(tmp_path / "active.json", 7, "elf")
    j.start(1)
    game = ElfGame(j, ED)
    assert j.phase == "battle"  # активирует строку «Продолжить» -> восемь строк меню
    game.home()
    home = game.scene
    assert isinstance(home, ElfHome) and len(home.rows) == 8
    paint(home)
    assert all(0 < home.boxes[i].bottom < 740 for i in range(len(home.rows)))
