"""Экран «Подготовка к спуску»: четыре шага и передача выбора в open_starter."""
import pygame

from deck import model as M
from deck.screens.setup import DIFFICULTY_LABELS, RunSetupScreen
from deck.ui import ChoiceScreen

DATA = M.load()


class FakeGame:
    def __init__(self):
        self.profile = {"max_milestone": 3, "last_milestone": 1, "wins": 0}
        self.data = DATA
        self.calls = []
        self.scene = None

    def open_starter(self, hero, variant=None, difficulty="easy", milestone=None, focus=None):
        self.calls.append({"hero": hero, "variant": variant, "difficulty": difficulty,
                           "milestone": milestone, "focus": focus})
        return "started"


def test_setup_creation_and_clamping():
    g = FakeGame()
    s = RunSetupScreen(g, "merc", "m_up_press", "normal", 9, None, lambda: None)
    assert s.hero == "merc"
    assert s.variant == "m_up_press"
    assert s.difficulty == "normal"
    assert s.max_milestone == 3
    assert s.milestone == 3                                  # выше открытых вех не поднимается
    assert s.focus_available                                 # веха 3 уже открывает фокус
    assert s.focus is None


def test_setup_switches_difficulty_and_milestone():
    g = FakeGame()
    s = RunSetupScreen(g, "merc", None, "easy", 1, None, lambda: None)
    assert s.difficulty == "easy" and s.milestone == 1

    s.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_n))
    assert s.difficulty == "normal"
    s.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_n))
    assert s.difficulty == "easy"
    s.set_difficulty("normal")
    assert s.difficulty == "normal"

    s.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_v))
    assert s.milestone == 2
    s.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_v))
    assert s.milestone == 3
    s.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_v))
    assert s.milestone == 1                                  # после последней — снова первая
    s.cycle_milestone(-1)
    assert s.milestone == 3


def test_setup_starts_with_selected_values():
    g = FakeGame()
    s = RunSetupScreen(g, "pyro", None, "easy", 2, None, lambda: None)
    s.cycle_milestone(1)
    s.set_difficulty("normal")
    assert s.milestone == 3 and s.difficulty == "normal"

    assert s.open_focus() is True
    assert isinstance(g.scene, ChoiceScreen)
    option = g.scene.options[0][2]
    g.scene.on_pick(option)
    assert s.focus == option
    assert g.scene is s

    assert s.start() == "started"
    assert g.calls == [{"hero": "pyro", "variant": None, "difficulty": "normal",
                        "milestone": 3, "focus": option}]


def test_focus_is_locked_at_milestone_two_and_open_at_three():
    g = FakeGame()
    locked = RunSetupScreen(g, "merc", None, "easy", 2,
                            {"kind": "tag", "value": "push"}, lambda: None)
    assert locked.focus_available is False
    assert locked.focus is None                              # скрытый фокус с вехи 2 не берём
    assert locked.open_focus() is False
    assert g.scene is None
    locked.start()
    assert g.calls[-1]["focus"] is None

    opened = RunSetupScreen(g, "merc", None, "easy", 3, None, lambda: None)
    assert opened.focus_available is True
    options = opened._focus_options()
    assert len(options) == 10                                # 6 тегов героя + 4 редкости
    assert [o[2]["kind"] for o in options] == ["tag"] * 6 + ["rarity"] * 4
    tags = [o[2]["value"] for o in options if o[2]["kind"] == "tag"]
    assert len(set(tags)) == 6

    assert opened.open_focus() is True
    assert isinstance(g.scene, ChoiceScreen)


def test_change_hero_prefers_back_hero_and_falls_back_to_no_arg():
    calls = []
    s = RunSetupScreen(FakeGame(), "merc", None, "easy", 1, None,
                       lambda *args: calls.append(args))
    s.change_hero()
    assert calls[-1] == ("hero",)
    s.go_back()
    assert calls[-1] == ()
    s.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert calls[-1] == ()

    # CampScreen передаёт game.new_run без аргументов — старый вызов не должен падать.
    plain = []
    s2 = RunSetupScreen(FakeGame(), "merc", None, "easy", 1, None,
                        lambda: plain.append(True))
    s2.change_hero()
    assert plain == [True]


def test_draw_builds_all_four_steps_and_buttons():
    pygame.init()
    surf = pygame.Surface((1280, 800))
    s = RunSetupScreen(FakeGame(), "merc", "m_up_press", "normal", 2, None, lambda: None)
    s.draw(surf)
    assert s.hero_btn.w > 0
    assert all(rect.w > 0 for rect in s.diff_rects.values())
    assert s.prev_rect.w > 0 and s.next_rect.w > 0
    assert s.focus_rect.w == 0                               # на вехе 2 фокус закрыт
    assert s.start_rect.w > 0 and s.back_rect.w > 0
    assert DIFFICULTY_LABELS["normal"] == "Нормальный · блистеры"


def test_setup_clicks_steps_and_start():
    pygame.init()
    g = FakeGame()
    s = RunSetupScreen(g, "merc", "m_up_press", "easy", 1, None, lambda: None)
    s.draw(pygame.Surface((1280, 800)))

    def click(rect):
        s.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=rect.center, button=1))

    click(s.diff_rects["normal"])
    assert s.difficulty == "normal"
    click(s.next_rect)
    assert s.milestone == 2
    click(s.prev_rect)
    assert s.milestone == 1
    click(s.start_rect)
    assert g.calls[-1] == {"hero": "merc", "variant": "m_up_press", "difficulty": "normal",
                           "milestone": 1, "focus": None}
