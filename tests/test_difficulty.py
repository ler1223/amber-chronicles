"""Сложности: нормальный режим Эльфа — уровни карт и 6 слотов предметов."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deck import model as M  # noqa: E402
from deck import save as SV  # noqa: E402

DATA = M.load()


def test_easy_mode_has_no_restrictions():
    run = M.Run(data=DATA, seed=1, hero="elf", difficulty="easy")
    assert run.item_limit is None
    assert run.card_level == 4
    assert run.rewardable("e_fae_crown")
    assert M.ELF_FINAL_CARDS <= set(DATA["cards"]["cards"])


def test_normal_elf_unlocks_card_levels_by_depth():
    run = M.Run(data=DATA, seed=1, hero="elf", difficulty="normal")
    assert run.depth == 1
    assert run.item_limit == 6
    assert run.card_level == 1
    assert run.rewardable("e_astral_step")
    assert not run.rewardable("e_thorn_garden")
    assert not run.rewardable("e_fae_crown")

    run.depth = 3
    assert run.card_level == 3
    assert run.rewardable("e_thorn_garden")
    assert not run.rewardable("e_fae_crown")

    run.depth = 4
    assert run.card_level == 4
    assert run.rewardable("e_fae_crown")


def test_normal_other_hero_gets_item_limit_but_not_card_levels():
    run = M.Run(data=DATA, seed=1, hero="merc", difficulty="normal")
    assert run.item_limit == 6
    assert run.card_level == 4


def test_next_floor_reports_card_level_unlock():
    run = M.Run(data=DATA, seed=1, hero="elf", difficulty="normal")
    run.next_floor()
    assert run.depth == 2
    assert run.card_level_unlocked == 2


def test_difficulty_survives_save_and_load():
    run = M.Run(data=DATA, seed=1, hero="elf", difficulty="normal")
    payload = SV.run_to(run)
    back = SV.run_from(DATA, payload)
    assert back.difficulty == "normal"
    assert back.item_limit == 6
