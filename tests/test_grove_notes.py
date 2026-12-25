"""Заметки к картам в обычном бою Рощи (кроме Полигона)."""
import pygame

from grove.notes import CardNotes
from grove.screens import GroveFightScreen, GroveGame
from tests.test_expedition import ED
from tests.test_grove_fixes import paint, ready_pygame
from tests.test_grove_merc_hunter import make_battle


def test_notes_in_normal_grove_battle(tmp_path):
    ready_pygame()
    j, b = make_battle("hunter", ["gh_shot", "gh_shot", "gh_dodge", "gh_step"])
    game = GroveGame(j, ED, "oak")
    game.sync_ground = True
    game.card_notes = CardNotes(tmp_path / "notes.json")
    screen = game.scene = GroveFightScreen(game, b)
    for _ in range(8):
        screen.update(0.05)
        paint(screen)
    card = next(c for c in b.hand if c.cid == "gh_shot")
    sprite = screen.hv.sprites[card.uid]
    screen.mouse = (int(sprite.x), int(sprite.y))
    assert screen._note_hovered_hand_card() is card

    screen.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_n))
    assert screen.note_editor is not None and screen.note_editor.cid == "gh_shot"
    screen.handle(pygame.event.Event(pygame.TEXTINPUT, text="Слишком громко"))
    paint(screen)
    screen.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert screen.note_editor is None
    assert "Слишком громко" in game.card_notes.text("gh_shot")
    assert (tmp_path / "notes.json").exists() and (tmp_path / "notes.md").exists()

    # В обычной игре Esc в поле заметки отменяет ввод и возвращает к осмотру карты.
    screen._show_card_inspect(card)
    screen.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_n))
    assert screen.note_editor is not None and screen.inspect is not None
    screen.handle(pygame.event.Event(pygame.TEXTINPUT, text="Не сохранять"))
    screen.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert screen.note_editor is None and screen.inspect is not None
    assert "Не сохранять" not in game.card_notes.text("gh_shot")

    # Маркер заметки и редактор не ломают обычную отрисовку боя и новой сцены.
    paint(screen)
    screen2 = GroveFightScreen(game, b)
    paint(screen2)
    assert game.card_notes.has("gh_shot")


def test_notes_in_card_book(tmp_path):
    ready_pygame()
    from grove.elf_lobby import CardBook
    from tests.test_grove_fixes import GroveGame

    j = make_battle("hunter", ["gh_shot"])[0]
    game = GroveGame(j, ED, "oak")
    game.card_notes = CardNotes(tmp_path / "notes.json")
    book = CardBook(game, "hunter")
    book.rank = 0
    book.refresh()
    paint(book)
    card, _marks = book.cards[0]
    rect = book.boxes[("face", 0)]
    book.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=rect.center))
    assert book.note_editor is not None
    book.handle(pygame.event.Event(pygame.TEXTINPUT, text="Поправить текст"))
    paint(book)
    book.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert book.note_editor is None
    assert "Поправить текст" in game.card_notes.text(card.cid)
    paint(book)
