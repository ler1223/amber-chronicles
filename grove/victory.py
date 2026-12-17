"""Экран победы после боя Рощи: итог боя и статистика."""
from dataclasses import dataclass

import pygame

from deck.screens.rendering import wide_layout
from ui import theme as T
from .panels import GREEN, GOLD, PAPER, DIM, compact_surface, draw_backdrop, lines
from .roster import NAMES


@dataclass(frozen=True)
class BattleSummary:
    hero: str
    hero_name: str
    fight_name: str
    kind: str
    level: int
    cycle: int
    stage: int
    total_stages: int
    chapter: str
    turns: int
    damage: int
    taken: int
    blocked: int
    healed: int
    played: int
    kills: int
    hp: int
    max_hp: int
    final: bool = False


def battle_summary(battle, journey):
    """Снимок статистики боя для экрана победы (после complete_battle)."""
    stats = getattr(battle, "battle_stats", {}) or {}
    route = journey.sortie.route
    kind = route[journey.stage][0] if journey.stage < len(route) else "battle"
    return BattleSummary(
        hero=journey.hero,
        hero_name=NAMES.get(journey.hero, journey.hero),
        fight_name=battle.fight.get("name", ""),
        kind=kind,
        level=journey.level,
        cycle=journey.cycle,
        stage=journey.stage,
        total_stages=len(route),
        chapter=journey.chapter,
        turns=max(1, int(battle.turn)),
        damage=int(stats.get("damage", 0)),
        taken=int(stats.get("taken", 0)),
        blocked=int(stats.get("blocked", 0)),
        healed=int(stats.get("healed", 0)),
        played=int(stats.get("played", 0)),
        kills=int(stats.get("kills", 0)),
        hp=max(0, int(battle.hero.hp)),
        max_hp=max(1, int(battle.hero.max_hp)),
        final=journey.phase != "reward",
    )


def _number(value):
    return f"{max(0, int(value)):,}".replace(",", " ")


class VictoryScreen:
    """Итог победы: герой, здоровье и статистика боя; Enter/Space/клик — дальше."""

    def __init__(self, game, summary, on_continue):
        self.game = game
        self.summary = summary
        self.on_continue = on_continue
        self.mouse = (0, 0)
        self.pressed = False
        self.time = 0.0
        self.w, self.h = 1280, 800
        self.panel = pygame.Rect(0, 0, 1, 1)
        self.CONTINUE = pygame.Rect(0, 0, 1, 1)
        self.relayout(1280, 800)

    def relayout(self, width, height):
        self.w, self.h = max(1, int(width)), max(1, int(height))
        panel_w = min(940, max(620, self.w - 120))
        self.panel = pygame.Rect((self.w - panel_w) // 2, 176, panel_w, 406)
        self.CONTINUE = pygame.Rect((self.w - 310) // 2, 610, 310, 50)

    def update(self, dt):
        self.time += dt

    def cancel_pointer(self):
        self.pressed = False

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_ESCAPE):
                self.cancel_pointer()
                self.on_continue()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed = self.CONTINUE.collidepoint(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            pressed, self.pressed = self.pressed, False
            if pressed and self.CONTINUE.collidepoint(ev.pos):
                self.on_continue()

    def _context(self):
        s = self.summary
        if s.level == 4:
            text = f"Большая вылазка · Круг {s.cycle + 1} · Бой {s.stage % 5 + 1}/5"
        else:
            text = f"Школа {s.level} · Бой {s.stage + 1}/{s.total_stages}"
        tag = {"boss": "страж", "elite": "элита"}.get(s.kind)
        return text + (f" · {tag}" if tag else "")

    def _kicker(self):
        return {"boss": "СТРАЖ ПОВЕРЖЕН", "elite": "ЭЛИТА ПОВЕРЖЕНА"}.get(
            self.summary.kind, "БОЙ ЗАВЕРШЁН")

    def _stats(self):
        s = self.summary
        taken_col = (233, 144, 126) if s.taken else GREEN
        return (
            ("Ходов", _number(s.turns), PAPER),
            ("Нанесено урона", _number(s.damage), GOLD),
            ("Получено урона", _number(s.taken), taken_col),
            ("Заблокировано", _number(s.blocked), GREEN),
            ("Сыграно карт", _number(s.played), PAPER),
            ("Врагов повержено", _number(s.kills), PAPER),
        )

    def _draw_button(self, surf, hot, fs):
        s = self.summary
        rect = self.CONTINUE.move(0, 2 if self.pressed else 0)
        fill = (83, 61, 35) if hot else (52, 39, 25)
        border = (250, 220, 147) if hot else (205, 170, 105)
        T.frame(surf, rect, 255, accent=border, fill=fill, corners=True, radius=9)
        label = "К итогам · Enter" if s.final else "Продолжить · Enter"
        T.text(surf, label, rect.center, fs(17),
               (255, 238, 194) if hot else GOLD, True, center=True, shadow=True)

    def draw(self, surf):
        w, _ = wide_layout(surf)
        self.relayout(w, 800)
        compact = compact_surface(surf)
        fs = (lambda n: round(n * 1.18)) if compact else (lambda n: n)
        s = self.summary
        cx = w // 2

        draw_backdrop(surf, s.chapter)
        T.text(surf, self._kicker(), (cx, 42), fs(13), (205, 180, 130), True,
               center=True, shadow=True)
        T.text(surf, "Победа", (cx, 82), fs(46), (250, 224, 170), True,
               center=True, shadow=True)
        T.text(surf, f"{s.fight_name} · {s.hero_name}", (cx, 132), fs(19), PAPER, False,
               center=True, shadow=True)

        line_y = 158
        half = min(260, w // 2 - 80)
        line_col = (111, 87, 57)
        pygame.draw.line(surf, line_col, (cx - half, line_y), (cx - 26, line_y), 1)
        pygame.draw.line(surf, line_col, (cx + 26, line_y), (cx + half, line_y), 1)
        for dx in (-half, 0, half):
            d = 4
            pygame.draw.polygon(surf, (218, 183, 118),
                                [(cx + dx, line_y - d), (cx + dx + d, line_y),
                                 (cx + dx, line_y + d), (cx + dx - d, line_y)])

        panel = self.panel
        T.frame(surf, panel, 242, accent=(184, 150, 94), fill=(18, 32, 29),
                corners=False, radius=12)
        pygame.draw.rect(surf, (73, 68, 54), panel.inflate(-14, -14), 1, border_radius=9)

        lx = panel.x + 34
        divider_x = panel.x + min(330, int(panel.w * 0.35))
        rx = divider_x + 32
        left_w = divider_x - 26 - lx
        right_w = panel.right - 34 - rx

        T.text(surf, "ГЕРОЙ", (lx, panel.y + 26), fs(12), (196, 172, 128), True)
        T.text(surf, s.hero_name, (lx, panel.y + 46), fs(27), PAPER, True, shadow=True)
        y = lines(surf, self._context(), lx, panel.y + 92, left_w, fs(15), (211, 202, 184))

        hp_y = max(panel.y + 168, y + 26)
        T.text(surf, "ЗДОРОВЬЕ ПОСЛЕ БОЯ", (lx, hp_y), fs(12), (196, 172, 128), True)
        frac = max(0.0, min(1.0, s.hp / max(1, s.max_hp)))
        hp_col = GREEN if frac > 0.5 else GOLD if frac > 0.25 else (233, 136, 116)
        T.text(surf, f"{_number(s.hp)} / {_number(s.max_hp)}", (lx, hp_y + 24), fs(30),
               hp_col, True)
        bar = pygame.Rect(lx, hp_y + 68, left_w, 16)
        pygame.draw.rect(surf, (10, 20, 17), bar, border_radius=8)
        if frac > 0:
            filled = pygame.Rect(bar.x, bar.y, max(4, round(bar.w * frac)), bar.h)
            pygame.draw.rect(surf, hp_col, filled, border_radius=8)
        pygame.draw.rect(surf, (103, 96, 74), bar, 1, border_radius=8)
        heal_col = GREEN if s.healed else DIM
        T.text(surf, f"Лечение: +{_number(s.healed)}", (lx, bar.bottom + 12),
               fs(14), heal_col)

        next_y = panel.bottom - 92
        T.text(surf, "ДАЛЬШЕ", (lx, next_y), fs(12), (196, 172, 128), True)
        next_text = "Итоги вылазки" if s.final else "Награда и стоянка"
        T.text(surf, next_text, (lx, next_y + 20), fs(19), PAPER, True)

        pygame.draw.line(surf, (74, 68, 54), (divider_x, panel.y + 24),
                         (divider_x, panel.bottom - 24), 1)

        T.text(surf, "СТАТИСТИКА БОЯ", (rx, panel.y + 26), fs(12), (196, 172, 128), True)
        grid_top = panel.y + 56
        gap_x, gap_y = 14, 12
        tile_w = (right_w - gap_x) // 2
        tile_h = (panel.bottom - 28 - grid_top - 2 * gap_y) // 3
        for i, (label, value, color) in enumerate(self._stats()):
            row, col = divmod(i, 2)
            tile = pygame.Rect(rx + col * (tile_w + gap_x),
                               grid_top + row * (tile_h + gap_y), tile_w, tile_h)
            T.frame(surf, tile, 240, accent=(112, 90, 61), fill=(26, 22, 19),
                    corners=False, radius=9)
            pygame.draw.rect(surf, (59, 54, 44), tile.inflate(-10, -10), 1, border_radius=6)
            T.text(surf, label, (tile.x + 16, tile.y + 14), fs(13), (198, 178, 145))
            T.text(surf, value, (tile.x + 16, tile.y + 42), fs(32), color, True)

        hot = self.CONTINUE.collidepoint(self.mouse)
        self._draw_button(surf, hot, fs)
        hint = "Enter / Space / клик — дальше"
        if hasattr(self, "survived"):
            turns, extra = self.survived
            hint = f"Волны · Продержался {turns} ходов   ·   За риск +{10 * extra} золота"
        T.text(surf, hint, (cx, 716), fs(16) if hasattr(self, "survived") else fs(14), DIM, False,
               center=True, shadow=True)
