"""Вход в эксперимент только из обычного elf_run. Подземелья используют GroveGame."""
import random

import pygame

from deck import model as M
from ui import theme as T
from .combat import GroveBattle
from .panels import GOLD, GREEN, PAPER, Option, button, frame
from .puzzle import PuzzleDraft, PuzzleFight, PuzzleJourney, PuzzleResult
from .run import Journey
from .screens import GroveFightScreen, GroveGame
from .short_env import ShortBattle
from .short_run import ShortJourney
from .short_screens import ShortFight, ShortResult, ShortReward, ShortStart
from .trials import update_trial_record
from .wild_battle import WildBattle
from .wild_route import wave_bonus


class ElfGame(GroveGame):
    def __init__(self, *args, **kwargs):
        self._puzzle_real = None
        self._short_real = None
        super().__init__(*args, **kwargs)

    def card(self, cid):
        j = self.journey
        if j.hero == "elf" and j.voyage and j.voyage.get("wild"):
            return M.Card(cid, j.run.defs)
        return super().card(cid)

    def home(self):
        if self.journey.hero != "elf":
            return super().home()
        from .elf_lobby import ElfHome
        self.scene = ElfHome(self)

    def expeditions(self):
        super().expeditions()
        if self.journey.hero == "elf":
            self.scene.back = self.home
            self.scene.lead = "Учебные тропы необязательны. Новый поход заменит текущую попытку."
            self.scene.options[3].text = (
                "Болото → Склеп → Кузни → Перевалы → Степь. Три блистера с разными сочетаниями карт. "
                "Во второй и четвёртой встречах первых двух глав переживи волны и реши, когда уйти.")
            self.scene.select(3)

    def run_hub(self):
        current = self.scene
        def resume():
            self.scene = current
        def book():
            from .elf_lobby import CardBook
            self.scene = CardBook(self, self.journey.hero, lambda: setattr(self, "scene", hub))
        self.page("Вылазка · Пауза", "Бой приостановлен. Esc — продолжить.", [
            Option("Продолжить бой", "Вернуться к текущей руке и позиции.", resume),
            Option("Карты героев", "Посмотреть все карты и условия их срабатывания.", book),
            Option("В меню героя", "При продолжении бой начнётся заново.", self.home),
        ], resume)
        hub = self.scene

    def draft(self):
        if self.journey.hero != "elf":
            return super().draft()
        self.journey.start(4, draft=True, wild=True)
        self.resume()

    def trials(self):
        if self.journey.hero != "elf":
            return super().trials()
        from .elf_lobby import TrialHall
        self.scene = TrialHall(self)

    def table(self, tab="packs"):
        if self.journey.hero == "elf" and (self.journey.voyage or {}).get("wild"):
            from .wild_table import WildTable
            self.scene = WildTable(self, tab)
        else:
            super().table(tab)

    def finish_trial(self, battle):
        if self.journey.hero == "elf":
            from .trials import evaluate_trial
            j = self._trial_real
            chip = next(c for c in j.chips if c["id"] == self._trial_chip_id)
            bid = self.journey.trial_id
            update_trial_record(chip.setdefault("records", {}), bid, evaluate_trial(bid, battle))
        super().finish_trial(battle)

    def trial_result(self, *args):
        super().trial_result(*args)
        if self.journey.hero == "elf":
            self.scene.options[0].text = "Та же сборка, тот же страж."
            self.scene.options[1].text = "Сравнить сборки и выбрать испытание."

    def battle(self):
        j = self.journey
        trial = getattr(j, "trial_id", None)
        if j.hero != "elf" or not j.voyage or not (j.voyage.get("wild") or trial):
            return super().battle()
        if not trial and j.capture_boss_chip() is not None:
            j.save()
        self.scene = WildFight(self, WildBattle(self.gd, j))
        if self.scene.b.run_relics.owned:
            self.scene.run_job(self.scene.b.run_relics.opening())

    def puzzle(self, seed=None, hero=None):
        """Начать быструю загадку Рощи (без сохранения и меты)."""
        if hero is not None:
            real = self.profiles.get(hero) or self.journey
            if getattr(real, "puzzle", False):
                real = Journey(None, self.journey.seed, hero)
            self.journey = real
        else:
            real = self._puzzle_real or self.journey
            if getattr(real, "puzzle", False):
                real = next((p for p in self.profiles.values()
                             if not getattr(p, "puzzle", False)), None)
                if real is None:
                    real = Journey(None, self.journey.seed, "elf")
            if getattr(self.journey, "puzzle", False):
                self.journey = real
        self._puzzle_real = real
        if seed is None:
            seed = random.SystemRandom().randint(1000, 9999)
        self.scene = PuzzleDraft(self, int(seed))

    def puzzle_battle(self, seed, picks, hero=None):
        real = self._puzzle_real or self.journey
        if getattr(real, "puzzle", False):
            real = next((p for p in self.profiles.values()
                         if not getattr(p, "puzzle", False)), None)
            if real is None:
                real = Journey(None, self.journey.seed, "elf")
        hero = hero or real.hero
        if real.hero != hero:
            real = self.profiles.get(hero) or real
        puzzle = PuzzleJourney(hero, seed, picks)
        self._puzzle_real = real
        self.journey = puzzle
        self.scene = PuzzleFight(self, GroveBattle(self.gd, puzzle))

    def finish_puzzle(self, battle):
        puzzle = self.journey
        real = self._puzzle_real or puzzle
        battle.finish_into_run()
        self._puzzle_real = None
        self.journey = real
        self.scene = PuzzleResult(self, battle, puzzle.puzzle_seed, puzzle.puzzle_picks, puzzle.hero)

    def puzzle_leave_confirm(self):
        if not getattr(self.journey, "puzzle", False):
            return
        fight = self.scene

        def resume():
            self.scene = fight

        options = [
            Option("Продолжить бой", "Вернуться к Хранителю Загадки.", resume, button="Продолжить"),
            Option("Выйти в меню", "Загадка не сохраняется — можно начать заново.", self._leave_puzzle, button="Выйти"),
        ]
        self.page("Покинуть загадку?", "Текущий бой будет потерян. Собранная колода останется только в памяти до выхода.",
                  options, resume)

    def leave_puzzle(self):
        self._leave_puzzle()

    def _leave_puzzle(self):
        real = self._puzzle_real
        if real is not None:
            self.journey = real
        elif getattr(self.journey, "puzzle", False):
            self.journey = next((p for p in self.profiles.values()
                                 if not getattr(p, "puzzle", False)), self.journey)
        self._puzzle_real = None
        self.home()

    def short_run(self, seed=None, hero=None):
        """Начать короткий забег на 5 боёв (без сохранения в основной поход)."""
        real = self._short_real
        if real is None or getattr(real, "short", False):
            real = next((p for p in self.profiles.values()
                         if not getattr(p, "short", False)), None) or self.journey
        if getattr(real, "short", False):
            real = Journey(None, self.journey.seed, "elf")
        if hero is None:
            hero = self.journey.short_hero if getattr(self.journey, "short", False) else real.hero
        if hero not in ("elf", "pyro", "merc", "hunter"):
            hero = real.hero
        if real.hero != hero:
            real = self.profiles.get(hero) or real
        if seed is None:
            seed = random.SystemRandom().randint(1000, 9999)
        self._short_real = real
        short = ShortJourney(hero, int(seed))
        self.journey = short
        self.scene = ShortStart(self, short)

    def short_battle(self):
        short = self.journey
        if not getattr(short, "short", False):
            return
        short.begin_battle()
        self.scene = ShortFight(self, ShortBattle(self.gd, short))

    def finish_short_battle(self, battle):
        short = self.journey
        battle.finish_into_run()
        short.finish_battle(battle)
        if short.phase == "reward":
            self.scene = ShortReward(self, short)
        else:
            self.scene = ShortResult(self, short)

    def short_leave_confirm(self):
        if not getattr(self.journey, "short", False):
            return
        scene = self.scene

        def resume():
            self.scene = scene

        options = [
            Option("Продолжить забег", "Вернуться в текущий бой или награду.", resume, button="Продолжить"),
            Option("Выйти в меню", "Короткий забег не сохраняется — можно начать новый.", self._leave_short,
                   button="Выйти"),
        ]
        self.page("Покинуть короткий забег?", "Текущий забег будет потерян: сохранения у него нет.",
                  options, resume)

    def leave_short(self):
        self._leave_short()

    def _leave_short(self):
        real = self._short_real
        if real is None or getattr(real, "short", False):
            real = next((p for p in self.profiles.values()
                         if not getattr(p, "short", False)), None)
        if real is not None:
            self.journey = real
        self._short_real = None
        self.home()

    def battle_over(self, battle):
        if getattr(self.journey, "short", False):
            self.finish_short_battle(battle)
            return
        if getattr(self.journey, "puzzle", False):
            self.finish_puzzle(battle)
            return
        super().battle_over(battle)
        if getattr(battle, "duration", 0) and battle.result == "victory":
            n = wave_bonus(battle)
            self.scene.survived = (battle.turn - 1, n)


class WildFight(GroveFightScreen):
    exit_pressed = False

    def collect_hints(self, hints):
        super().collect_hints(hints)
        if self.b.graves:
            hints.zone(list(self.b.graves), (151, 129, 255), 82, 245, 2.5)
        if self.b.danger:
            hints.zone(list(self.b.danger), (255, 88, 52), 78, 250, 3)

    def mechanics_lines(self):
        rows = super().mechanics_lines()
        if self.b.ritual:
            _, name, dmg = self.b.ritual
            rows.insert(0, (f"{name} · {dmg} урона тебе и врагам на красных клетках в конце хода", False))
        if self.b.graves and not self.b.duration:
            rows.append(("Займи фиолетовые клетки до воскрешения", True))
        return rows

    def cancel_pointer(self):
        self.exit_pressed = False
        super().cancel_pointer()

    @property
    def exit_rect(self):
        return pygame.Rect(self.W // 2 + 72, 14, 147, 42)

    def can_exit(self):
        return (self.b.exit_open and self.ready() and not self.busy and not self.ui_hidden
                and not (self.inspect or self.help_open or self.seal_inspect or self.relic_choice
                         or self.drag or self.sel or self.chain_pick))

    def handle(self, ev):
        if self.can_exit():
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_e:
                self.b.escape()
                return
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.exit_rect.collidepoint(ev.pos):
                self.exit_pressed = True
                return
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.exit_pressed:
                self.exit_pressed = False
                if self.exit_rect.collidepoint(ev.pos):
                    self.b.escape()
                return
        super().handle(ev)

    def draw_ui_dynamic(self, surf):
        super().draw_ui_dynamic(surf)
        b = self.b
        if not b.duration or self.help_open or self.inspect or self.ui_hidden or self.relic_choice:
            return
        panel = pygame.Rect(self.W // 2 - 226, 8, 452, 56)
        frame(surf, panel)
        x = panel.x + 14
        if b.graves:
            graves = panel.move(0, 57)
            graves.height = 30
            frame(surf, graves)
            T.text(surf, "Займи фиолетовую клетку, чтобы сорвать воскрешение",
                   graves.center, 14, (211, 191, 255), center=True)
        if b.turn <= b.duration:
            title = f"Волны   ·   Продержись до конца {b.duration}-го хода"
            hint = f"Ход {b.turn} из {b.duration}   ·   Затем можно уйти или остаться за наградой"
        else:
            extra = wave_bonus(b)
            title = "Выход открыт" + (f"   ·   +{10 * extra} золота" if extra else "")
            if extra == 3:
                hint = "Максимальная награда получена"
            elif extra:
                hint = "Ещё ход за 10 золота и лучший блистер"
            else:
                hint = "Ещё ход за 10 золота · Враги усилятся"
            button(surf, self.exit_rect, "Уйти · E", self.exit_rect.collidepoint(self.mouse),
                   on=self.can_exit(), size=18)
        T.text(surf, title, (x, 13), 17, GOLD, True)
        T.text(surf, hint, (x, 37), 14, GREEN if b.exit_open else PAPER)
