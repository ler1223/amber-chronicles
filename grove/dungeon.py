"""Эксперимент Рощи. Один этаж на бой, без изменений общей карты вылазки."""
from collections import deque
from dataclasses import dataclass
from random import Random

from deck import boss_rules, seals
from deck.battle import ENEMY, STEP_T, bresenham
from sim.grid import cheb
from .dungeon_foes import (GLADE_GUARDIAN, GLADE_POOL, RUINS_GUARDIAN, RUINS_POOL,
                           register_glade_enemies)
from .voyage_battle import VoyageBattle


SIGHT = 6
GLADE_FLOORS = 5
RUINS_FLOORS = 5
GLADE_NAME = "Лесная поляна"
RUINS_NAME = "Заросшие руины"


def is_glade(journey):
    """Первые пять этажей — биом «Лесная поляна»."""
    return journey.stage < GLADE_FLOORS


def is_ruins(journey):
    """Следующие пять этажей — биом «Заросшие руины»."""
    return GLADE_FLOORS <= journey.stage < GLADE_FLOORS + RUINS_FLOORS


@dataclass
class Floor:
    rows: list
    start: tuple
    enemies: list
    doors: set
    chests: dict
    exit: tuple
    guard: tuple
    torches: set
    biome: str = "stone"


def generate(journey, fight):
    rng = Random(journey.seed + 101 * journey.stage + 7919 * journey.cycle)
    glade = is_glade(journey)
    ruins = is_ruins(journey)
    region = next(r for r in journey.run.route if r["id"] == journey.chapter)
    common = sorted({eid for floor in region["floors"] for pool in floor["pools"].get("battle", ())
                     for eid in pool["enemies"] if isinstance(eid, str) and eid in journey.run.data["enemies"]["enemies"]})
    original = [e if isinstance(e, str) else e[0] for e in fight["enemies"]]
    # Первый враг исходной встречи охраняет выход, в том числе на этажах боссов.
    front = rng.randint(3, 4)
    rear = max(2, min(len(original), 4))
    kinds = rng.choices(common, k=front + 2) + original[:rear]
    while len(kinds) < front + 2 + rear:
        kinds.append(rng.choice(common))
    if glade or ruins:
        # Состав биома считаем отдельным зерном, чтобы не сдвигать планировку залов:
        # 4 обычные роли + страж. Входные враги — разные роли, дальше повторы и страж.
        rr = Random(journey.seed + 101 * journey.stage + 7919 * journey.cycle + 977)
        pool = GLADE_POOL if glade else RUINS_POOL
        guard = GLADE_GUARDIAN if glade else RUINS_GUARDIAN
        roles = list(pool)
        rr.shuffle(roles)
        entry_kinds = roles[:front]
        side_kinds = [roles[i % len(roles)] for i in range(front, front + 2)]
        rest = list(pool)
        rr.shuffle(rest)
        main_kinds = [guard, *rest[:3]]
        kinds = entry_kinds + side_kinds + main_kinds
        rear = len(main_kinds)

    # К развилке примыкают два зала. Назначение ветвей меняется вместе с планировкой.
    start = (4, 4)
    entry = [(7, 2), (7, 6), (5, 1), (3, 7)]
    east = [(17, 4), (15, 2), (15, 6), (18, 5)]
    south = [(5, 14), (3, 12), (7, 12), (6, 15)]
    east_main = rng.choice((True, False))
    main, side = (east, south) if east_main else (south, east)
    exit_cell = (19, 4) if east_main else (5, 16)
    treasure = (5, 15) if east_main else (18, 4)
    cells = set()
    for x0, y0, w, h in ((1, 1, 9, 7), (12, 1, 8, 7), (1, 10, 9, 7)):
        cuts = [rng.randint(0, 3) for _ in range(4)]
        for x in range(w):
            for y in range(h):
                corner = int(x >= w//2) + 2 * int(y >= h//2)
                if min(x, w-1-x) + min(y, h-1-y) >= cuts[corner]:
                    cells.add((x0+x, y0+y))
    doors = {(10, 4), (5, 8)}
    cells.update(doors | {(11, 4), (5, 9), (19, 4), (5, 16)})
    cells.update(entry + east + south)
    for group in ([(2, 4), (3, 2), (8, 4)], [(14, 3), (16, 5), (18, 3)], [(4, 13), (6, 12), (7, 14)]):
        cells.remove(rng.choice(group))
    # Четыре ориентации сохраняют правила рядов, столбцов и диагоналей.
    flip_x, flip_y = rng.randrange(2), rng.randrange(2)

    def at(p):
        return (20-p[0] if flip_x else p[0], 17-p[1] if flip_y else p[1])

    floor = {at(p) for p in cells}
    rows = ["".join("." if (x, y) in floor else "#" for x in range(21)) for y in range(18)]
    points = entry[:front] + side[:2] + main[:rear]
    chests = {at(treasure): "gold", at((2, 5)): "heal"}
    torches = {at(p) for p in ((4, 0), (0, 4), (16, 0), (20, 4), (0, 13), (9, 15)) if p not in cells}
    biome = "glade" if glade else "ruins" if ruins else "stone"
    return Floor(rows, at(start), [(k, at(p)) for k, p in zip(kinds, points)],
                 {at(p) for p in doors}, chests, at(exit_cell), at(main[0]), torches,
                 biome=biome)


class DungeonBattle(VoyageBattle):
    def __init__(self, gd, j):
        register_glade_enemies(j)
        self.floor = generate(j, j.fight())
        self.visible = set()
        self.seen = set()
        self.loot = 0
        self.guardian = None
        self.guard_awake = False
        self.origin = None
        super().__init__(gd, j)

    def place(self, gd, enc, fight):
        # Battle уже сделал локальную копию описания встречи.
        enc["map"] = self.floor.rows
        return self.floor.start, self.floor.enemies

    def _setup(self, u, d, eid=None, hp=None):
        if eid:
            if u.cell == self.floor.guard:
                self.guardian = u
            else:
                d = dict(d, hp=max(1, round(d["hp"] * .55)))
        super()._setup(u, d, eid, hp)
        if u is self.guardian:
            u.name = "Страж · " + u.name

    def battle_start_mods(self):
        self.reveal()
        super().battle_start_mods()

    def foes(self):
        return [u for u in super().foes() if u.cell in self.visible]

    @property
    def exploring(self):
        """Вне боя: видимых врагов нет, идёт разведка. Карты и конец хода заблокированы."""
        return not self.result and not self.enemy_phase and not self.foes()

    def blocks(self, p):
        return p in self.floor.doors or not self.c.grid.passable(p)

    def los(self, a, b):
        ray = bresenham(a, b)
        if any(self.blocks(p) for p in ray[1:-1]):
            return False
        for (x, y), (i, j) in zip(ray, ray[1:]):
            if x != i and y != j and self.blocks((x, j)) and self.blocks((i, y)):
                return False
        return super().los(a, b)

    def reveal(self):
        self.origin = origin = self.hero.cell
        self.visible = {p for p in self.c.grid.cells if cheb(origin, p) <= SIGHT and self.los(origin, p)}
        self.seen.update(self.visible)
        if not self.guard_awake and self.guardian in self.foes():
            self.guard_awake = True
            boss_rules.setup(self)
        self.seals = seals.owners(self)
        if self.turn:
            for enemy in self.foes():
                if enemy.intent is None:
                    self.choose_intent(enemy)

    def play(self, card, mode, target, free=False, auto=False):
        if self.exploring:
            return
        yield from super().play(card, mode, target, free=free, auto=auto)
        # Обмен местами со зверем обходит обычный путь движения.
        if self.hero.cell != self.origin:
            self._enter(self.hero, self.hero.cell)

    def end_turn(self, *, from_finale=False):
        if self.exploring:
            return
        yield from super().end_turn(from_finale=from_finale)

    def free(self, p, exclude=None):
        if p in self.floor.doors and exclude is not self.hero:
            return False
        return super().free(p, exclude)

    def walk_cells(self):
        return {}

    def targets(self, card, mode, auto=False):
        options = super().targets(card, mode, auto=auto)
        kind = (card.d.get(mode) or {}).get("target")
        if kind in ("cell_any", "cell_step", "cell_dash", "area", "plant", "ballista"):
            return [p for p in options if p in self.visible and
                    (p not in self.floor.doors or kind in ("cell_step", "cell_dash"))]
        return [u for u in options if getattr(u, "team", None) != ENEMY or u.cell in self.visible]

    def paths(self, u, limit):
        return {p: path for p, path in super().paths(u, limit).items()
                if not any(q in self.floor.doors for q in path[:-1])
                and (u is self.hero or p not in self.floor.doors)}

    def explore_paths(self):
        """Только уже открытая земля. Закрытая дверь завершает путь."""
        if self.result or self.foes() or self.enemy_phase:
            return {}
        paths = {self.hero.cell: []}
        queue = deque(paths)
        while queue:
            p = queue.popleft()
            for q, _ in self.c.grid.neighbors(p):
                if q in paths or q not in self.seen or not self.free(q, exclude=self.hero):
                    continue
                paths[q] = paths[p] + [q]
                if q not in self.floor.doors:
                    queue.append(q)
        paths.pop(self.hero.cell)
        return paths

    def explore(self, destination):
        # Разведка не разгоняет счётчики боевых шагов, не даёт добор и не меняет ход.
        for cell in self.explore_paths().get(destination, ()):
            if self.result or self.foes() or not self.free(cell, exclude=self.hero):
                break
            self.c._place(self.hero, cell, STEP_T)
            yield ("move", 0.0, self.hero)
            self._enter(self.hero, cell)
        yield from self.react()

    def _enter(self, u, p):
        super()._enter(u, p)
        if u is not self.hero or not u.alive:
            return
        self.floor.doors.discard(p)
        self.reveal()
        item = self.floor.chests.pop(p, None)
        if item == "gold":
            self.loot += 30
            self.announce("Сундук · +30 золота после победы")
        if item == "heal":
            hp = u.hp
            self.heal_hero(12)
            self.announce(f"Сундук · +{u.hp - hp} HP")
        if p == self.floor.exit and not self.exit_open:
            self.announce("Выход закрыт · победи стража")
        self.check_victory()

    def announce(self, text):
        self.say(text, (255, 215, 144))
        self.fx("grove_proc", key="", card=None, text=text)

    @property
    def exit_open(self):
        return not self.guardian.alive and not any(u.alive and getattr(u, "twin", False) for u in self.c.units)

    def check_victory(self):
        if not self.result and self.hero.alive and self.exit_open and self.hero.cell == self.floor.exit:
            self.run_relics.observe_victory()
            self.result = "victory"

    def finish_into_run(self):
        super().finish_into_run()
        if self.result == "victory":
            self.run.gold += self.loot
            self.loot = 0
