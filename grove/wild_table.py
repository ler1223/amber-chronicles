"""Поиск и перенос печатей в колоде Большой вылазки Эльфа."""
import pygame

from .imprints import PAIRS
from .run import fits
from .table import Table


class WildTable(Table):
    query = ""
    searching = False
    transfer = False

    def layout_deck(self, width):
        super().layout_deck(width)
        label = self.query + "│" if self.searching else self.query or "Поиск по имени и тегу"
        self.control("query", 597, 62, 207, label, 34)
        self.control("transfer", 815, 62, 209, "Перенос печатей · " + ("да" if self.transfer else "нет"), 34)

    def grid_order(self):
        cards = super().grid_order()
        if self.tab == "deck" and self.query:
            cards = [c for c in cards if self.query.casefold() in
                     " ".join([c.name, *c.base.get("tags", ())]).casefold()]
        return cards

    def do(self, key):
        if key == "query":
            self.searching = True
        elif key == "transfer":
            self.transfer = not self.transfer
            if self.transfer:
                self.msg = "При замене перенесу совместимые одиночные печати в свободные гнёзда. Перенос нельзя отменить."
        else:
            new_sign = key == "take" and self.s["choices"] and self.j.phase != "draft"
            super().do(key)
            if new_sign:
                self.msg = "Новый знак доступен во вкладке «Герой»."

    def handle(self, ev):
        if self.searching:
            if ev.type == pygame.TEXTINPUT:
                self.query = (self.query + ev.text)[:15]
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_BACKSPACE:
                    self.query = self.query[:-1]
                elif ev.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    if ev.key == pygame.K_ESCAPE:
                        self.query = ""
                    self.searching = False
            elif ev.type == pygame.MOUSEBUTTONDOWN:
                self.searching = False
            else:
                return
            self.grid_target = self.grid_scroll = 0.
            self.relayout(self.w, 800)
            if ev.type != pygame.MOUSEBUTTONDOWN:
                return
        super().handle(ev)

    def move_cards(self, add=None, remove=None, swap=None):
        if not self.transfer or not swap:
            return super().move_cards(add=add, remove=remove, swap=swap)
        new, old = swap
        if new in self.r.deck:
            new, old = old, new
        super().move_cards(swap=(new, old))
        moved = 0
        for mark in list(self.j.slots(old)):
            key = mark["key"]
            if len(self.j.slots(new)) >= self.v.capacity(new):
                break
            if (mark.get("partner") or key in PAIRS or key in self.v.keys(new)
                    or not fits(new, key)):
                continue
            self.j.marks[old.uid].remove(mark)
            self.v._mark(new, key)
            moved += 1
        if moved:
            self.undo_stack.clear()
            self.v.refresh()
            self.j.save()
        self.msg += f"   ·   Перенесено печатей {moved}"
