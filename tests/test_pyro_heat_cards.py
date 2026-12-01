"""Пиромантка платит жаром за все карты, включая нейтральные и базовые."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deck import model as M  # noqa: E402
from deck import save as SV  # noqa: E402
from deck.battle import Battle  # noqa: E402
from test_expedition import ED  # noqa: E402

DATA = M.load()


def test_pyro_marks_neutral_and_basic_cards_as_heat():
    run = M.Run(data=DATA, seed=1, hero="pyro", difficulty="normal")
    card = M.Card("strike", run.defs)
    assert run.take(card)
    assert card.uses_heat
    assert card in run.album

    run.add_blister("basic")
    _, cards = run.open_blister(0)
    assert all(c.uses_heat for c in cards)


def test_pyro_battle_pays_heat_for_energy_card():
    run = M.Run(data=DATA, seed=2, hero="pyro", difficulty="easy")
    card = M.Card("strike", run.defs)
    assert run.take(card)
    battle = Battle(ED, run, run.fights[0], seed=1)
    assert battle.pay_pool(card) == "heat"
    assert battle.effective_cost(card) == card.cost


def test_pyro_heat_survives_save_load():
    run = M.Run(data=DATA, seed=3, hero="pyro", difficulty="normal")
    card = M.Card("strike", run.defs)
    run.take(card)
    back = SV.run_from(DATA, SV.run_to(run))
    assert all(c.uses_heat for c in back.album)
    assert all(c.uses_heat for c in back.deck)
