"""Сложности: нормальный режим — блистеры, альбом и 6 слотов предметов; обычный — без паков."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deck import model as M  # noqa: E402
from deck import save as SV  # noqa: E402

DATA = M.load()


def test_easy_mode_has_no_blister_restrictions():
    run = M.Run(data=DATA, seed=1, hero="elf", difficulty="easy")
    assert run.item_limit is None
    assert not run.uses_blisters
    assert run.blisters == []
    assert run.rewardable("e_fae_crown")
    assert not hasattr(run, "card_level")


def test_normal_mode_has_blisters_and_item_limit():
    run = M.Run(data=DATA, seed=1, hero="elf", difficulty="normal")
    assert run.depth == 1
    assert run.item_limit == 6
    assert run.uses_blisters
    assert len(run.deck) == M.MIN_DECK
    assert len(run.album) == M.MIN_DECK
    assert run.rewardable("e_fae_crown")                 # уровни карт больше не гейтят пул


def test_normal_starts_with_twelve_cards_for_every_hero():
    for hero in ("merc", "hunter", "pyro", "priest", "elf"):
        run = M.Run(data=DATA, seed=2, hero=hero, difficulty="normal")
        assert len(run.deck) >= M.MIN_DECK, hero
        assert len(run.album) == len(run.deck), hero


def test_normal_mode_quadruples_gold_rewards():
    normal = M.Run(data=DATA, seed=1, hero="elf", difficulty="normal")
    easy = M.Run(data=DATA, seed=1, hero="elf", difficulty="easy")
    class LowRoll:
        def randint(self, lo, hi):
            return lo

    normal.rng = LowRoll()
    easy.rng = LowRoll()
    for kind in ("battle", "elite", "boss"):
        assert normal.gold_range(kind) == tuple(v * M.Run.NORMAL_GOLD_MULT for v in easy.gold_range(kind))
        assert normal.gold_for(kind) == easy.gold_for(kind) * M.Run.NORMAL_GOLD_MULT


def test_next_floor_does_not_report_card_levels():
    run = M.Run(data=DATA, seed=1, hero="elf", difficulty="normal")
    run.next_floor()
    assert run.depth == 2
    assert not hasattr(run, "card_level_unlocked")


def test_difficulty_and_blisters_survive_save_and_load():
    run = M.Run(data=DATA, seed=1, hero="elf", difficulty="normal")
    run.add_blister("rare")
    payload = SV.run_to(run)
    back = SV.run_from(DATA, payload)
    assert back.difficulty == "normal"
    assert back.item_limit == 6
    assert back.uses_blisters
    assert back.blisters == ["rare"]
    assert [c.uid for c in back.album] == [c.uid for c in run.album]
    assert [c.uid for c in back.deck] == [c.uid for c in run.deck]
