"""Бездна-замена: новая карта обязана занять место одной из карт колоды."""
import pygame

from ui import theme as T
from .. import cardface as CF
from .. import model as M
from .rendering import backdrop, wide_layout


class ReplaceCardScreen:
    def __init__(self, game, new, deck, on_pick):
        self.game = game
        self.new = new
        self.deck = list(deck)
        self.on_pick = on_pick
        self.mouse = (0, 0)
        self.rects = []
        self.new_rect = pygame.Rect(0, 0, 0, 0)

    def update(self, dt):
        pass

    def handle(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for rect, card in self.rects:
                if rect.collidepoint(ev.pos):
                    self.on_pick(card)
                    return
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.open_pause()

    def layout(self, w):
        cw = 130
        gap = 14
        left = 366
        per = max(1, min(5, (w - left - 28 + gap) // (cw + gap)))
        ch = round(cw * CF.FH / CF.FW)
        top = 132
        return [(pygame.Rect(left + (i % per) * (cw + gap), top + (i // per) * (ch + gap), cw, ch), c)
                for i, c in enumerate(self.deck)]

    def draw(self, surf):
        w = wide_layout(surf)[0]
        backdrop(surf, 210)
        panel = pygame.Rect(0, 0, min(w - 48, 1180), 72)
        panel.midtop = (w // 2, 28)
        T.frame(surf, panel, 236, accent=T.AMBER)
        T.heading(surf, "Замена карты", (panel.centerx, panel.y + 8), center=True)
        T.text(surf, "Новая карта заменит выбранную. Пропустить нельзя.",
               (panel.centerx, panel.y + 44), 16, T.TEXT_DIM, center=True)

        self.new_rect = pygame.Rect(28, 132, 300, round(300 * CF.FH / CF.FW))
        T.text(surf, "Новая карта", (self.new_rect.centerx, self.new_rect.y - 22), 15, T.AMBER, True,
               center=True)
        CF.blit_card(surf, self.new_rect, self.new)
        T.text(surf, self.new.rarity_name, (self.new_rect.centerx, self.new_rect.bottom + 16), 15,
               M.CARD_RARITY_COLOR.get(self.new.rarity, T.TEXT_DIM), center=True)
        pygame.draw.line(surf, (74, 61, 48), (340, 116), (340, 752), 2)
        hint = "Выберите карту колоды, которую она заменит:"
        T.text(surf, hint, (w - 28 - T.font(16).size(hint)[0], 112), 16, T.TEXT_DIM)

        self.rects = self.layout(w)
        for rect, card in self.rects:
            hot = rect.collidepoint(self.mouse)
            if hot:
                pygame.draw.rect(surf, T.SELECT, rect.inflate(8, 8), 3, border_radius=6)
            CF.blit_card(surf, rect, card)
            name = card.name
            T.text(surf, name, (rect.centerx, rect.bottom + 6), 12, T.AMBER if hot else T.TEXT_DIM,
                   hot, center=True)
        T.footer_hint(surf, f"Колода · {len(self.deck)} карт · Esc — пауза", w - 20, T.SCREEN_H - 10)
