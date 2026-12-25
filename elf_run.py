"""Лунная роща. Самостоятельный запуск: python elf_run.py [--seed 5] [--fullscreen]."""
import argparse
import os
from pathlib import Path

import pygame

from deck import cardart, cardface as CF, gfx as G
from deck.screens.rendering import wide_layout
from sim import expedition
from sim.data import GameData
from ui import audio, settings, theme as T
from grove.run import Journey, SAVE
from grove.screens import GroveFightScreen, GREEN, PAPER
from grove.elf_game import ElfGame as GroveGame


def journal_button(scene):
    if isinstance(scene, GroveFightScreen):
        if not scene.ready() or scene.ui_hidden:
            return None
        return pygame.Rect(131, 760, 87, 30)
    return pygame.Rect(16, 760, 144, 30)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Лунная роща — вылазки героев")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--camp", choices=("oak", "ferry"), help=argparse.SUPPRESS)
    parser.add_argument("--dungeon", action="store_true", help="Подземелья · изометрическая Большая вылазка")
    parser.add_argument("--lab", action="store_true", help="Сразу открыть Полигон карт")
    parser.add_argument("--save", type=Path, help="Отдельный файл забега Рощи")
    args = parser.parse_args(argv)
    cardart.grove_frames = True
    pygame.init()
    try:
        settings.load()
        fullscreen = args.fullscreen
        window_size = (1280, 800)
        flags = pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE
        screen = pygame.display.set_mode((0, 0) if fullscreen else window_size, flags)
        pygame.display.set_caption("Лунная роща · Подземелья" if args.dungeon else "Лунная роща · Вылазки")
        canvas = G.Canvas(screen)
        if os.environ.get("SDL_AUDIODRIVER") != "dummy":
            audio.start()
        game_type = GroveGame
        if args.dungeon:
            from grove.dungeon_screen import DungeonGame
            game_type = DungeonGame
        path = args.save or (SAVE.with_name("grove_dungeon.json") if args.dungeon else SAVE)
        game = game_type(Journey(path, args.seed), expedition.expedition_data(GameData()), "oak")
        game.heroes()
        if args.lab:
            game.card_lab()
        clock = pygame.time.Clock()
        book = None
        def close_book():
            nonlocal book
            book = None
        last_scene = None
        book_press = False
        last_commit = None
        held_keys = set()
        while True:
            dt = min(clock.tick(60) / 1000, 0.06)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                scene = game.scene
                book_rect = journal_button(scene)
                if event.type == pygame.KEYUP:
                    held_keys.discard(event.key)
                elif event.type == pygame.KEYDOWN:
                    if event.key in held_keys or getattr(event, "repeat", False):
                        continue
                    held_keys.add(event.key)
                elif event.type == pygame.WINDOWFOCUSLOST:
                    held_keys.clear()
                if event.type in (pygame.WINDOWFOCUSLOST, pygame.VIDEORESIZE, pygame.WINDOWSIZECHANGED) or (
                        event.type == pygame.KEYDOWN and event.key in (pygame.K_F11, pygame.K_F1)):
                    book_press = False
                    if cancel := getattr(scene, "cancel_pointer", None):
                        cancel()
                if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                    if not fullscreen:
                        window_size = screen.get_size()
                    fullscreen = not fullscreen
                    screen = pygame.display.set_mode((0, 0) if fullscreen else window_size,
                                                     pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE)
                    canvas = G.Canvas(screen)
                    continue
                if event.type in (pygame.VIDEORESIZE, pygame.WINDOWSIZECHANGED):
                    screen = pygame.display.get_surface()
                    canvas = G.Canvas(screen)
                active = book or scene
                if relayout := getattr(active, "relayout", None):
                    relayout(*wide_layout(canvas))
                if hasattr(event, "pos"):
                    fields = dict(event.dict)
                    fields["pos"] = tuple(map(int, G.to_logical(canvas, event.pos)))
                    if "rel" in fields:
                        fields["rel"] = tuple(round(v/canvas.S) for v in fields["rel"])
                    event = pygame.event.Event(event.type, fields)
                if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and last_commit
                        and scene is not last_commit[0] and pygame.time.get_ticks()-last_commit[1] < 300
                        and pygame.Vector2(event.pos).distance_to(last_commit[2]) < 8):
                    continue
                if event.type == pygame.KEYDOWN and event.key == pygame.K_F1:
                    if not book and (cancel := getattr(scene, "cancel_pointer", None)):
                        cancel()
                    book = None if book else game.journal(close_book)
                elif book:
                    book.handle(event)
                elif (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and book_rect
                      and book_rect.collidepoint(event.pos)):
                    book_press = True
                elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and book_press:
                    book_press = False
                    if book_rect and book_rect.collidepoint(event.pos):
                        if cancel := getattr(scene, "cancel_pointer", None):
                            cancel()
                        book = game.journal(close_book)
                else:
                    scene.handle(event)
                    if game.scene is not scene and hasattr(event, "pos"):
                        last_commit = (scene, pygame.time.get_ticks(), event.pos)
            if not book:
                game.scene.update(dt)
            if game.scene is not last_scene:
                last_scene = game.scene
                audio.set_context("battle" if isinstance(last_scene, GroveFightScreen) else "camp")
            audio.update()
            screen.fill((10, 18, 15))
            with G.native(canvas), T.use_fonts(CF.title_style(), CF.font):
                if book:
                    book.draw(canvas)
                else:
                    game.scene.draw(canvas)
                    if book_rect := journal_button(game.scene):
                        T.frame(canvas, book_rect, 235, accent=GREEN)
                        compact = isinstance(game.scene, GroveFightScreen)
                        T.text(canvas, "Дневник F1" if compact else "Дневник · F1",
                               book_rect.center, 13 if compact else 15, PAPER, center=True)
            pygame.display.flip()
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
