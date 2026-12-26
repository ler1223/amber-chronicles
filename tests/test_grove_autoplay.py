"""Авторозыгрыш карт другой картой: перемещение выбирает игрок, атаки — как раньше."""
from types import SimpleNamespace

from deck import model as M
from deck.battle import finish
from deck.relic_choice import RelicChoice
from grove import autoplay
from grove.combat import GroveBattle, QUIETUS_PLAY
from grove.expansion import cell_name
from grove.run import Journey
from grove.voyage import Voyage
from grove.voyage_battle import VoyageBattle
from tests.test_expedition import ED


def answer(gen, pick=None):
    """Прогнать генератор, отвечая на RelicChoice выбранным вариантом."""
    choices, send = [], None
    while True:
        try:
            event = gen.send(send)
        except StopIteration:
            return choices
        send = None
        if isinstance(event, RelicChoice):
            choices.append(event)
            send = pick(event) if callable(pick) else pick
            if send is None:
                send = event.options[-1][1]


def pick_second(event):
    return event.options[1][1]


def place_foe(b, foe, dist):
    from sim.grid import cheb
    p = next(p for p in b.c.grid.cells
             if b.free(p, exclude=foe)
             and cheb(p, b.hero.cell) == dist and b.los(b.hero.cell, p))
    b.c._place(foe, p, 0.0)
    return p


def merc_fight(ids=("raider",), cards=("gm_step", "gm_strike")):
    j = Journey(None, 5, "merc")
    j.start(4)
    j.stage = 0
    j.run.album = j.run.deck = [M.Card(k, j.run.defs) for k in cards]
    j.custom = True
    j.fight = lambda: dict(name="Проверка", map="st_reedbed", hero=(0, 3),
                           enemies=list(zip(ids, [(3, 3), (3, 4), (4, 5)])), boss=False, elite=False)
    b = GroveBattle(ED, j)
    b.energy = 9
    for u in b.foes():
        u.hp = u.max_hp = 100
    return j, b


def voyage_battle(hero="elf", cards=("e_basic_move", "e_moon_arrow")):
    j = Journey(None, 11, hero)
    j.cleared = {1, 2, 3}
    j.start(4, draft=True)
    v = Voyage(j)
    v.choose_global(v.s["choices"][0])
    for _ in range(3):
        v.collect(0, [])
    v.launch()
    v.s["active"] = []
    j.phase = "battle"
    b = VoyageBattle(ED, j)
    b.hand = [b.run.attach_card(M.Card(cid, b.run.defs)) for cid in cards]
    b.draw_pile, b.discard, b.used, b.exhaust = [], [], [], []
    b.energy = 9
    for u in b.foes():
        u.hp = u.max_hp = 100
        u.shield = 0
    return j, v, b


def test_choose_move_lists_cells_and_returns_choice():
    card = SimpleNamespace(name="Тропа", d={"main": {"target": "cell_step"}})
    options = [(2, 1), (0, 1), (1, 1)]
    gen = autoplay.choose_move(None, card, options)
    picked, choices = None, []
    send = None
    while True:
        try:
            event = gen.send(send)
        except StopIteration as stop:
            picked = stop.value
            break
        send = None
        if isinstance(event, RelicChoice):
            choices.append(event)
            send = pick_second(event)
    assert len(choices) == 1
    assert picked == (1, 1)
    assert choices[0].options == [(cell_name(p), p) for p in sorted(options)]
    assert "Тропа" in choices[0].prompt
    assert not choices[0].allow_skip


def test_choose_move_single_or_empty_needs_no_choice():
    card = SimpleNamespace(name="Тропа", d={"main": {"target": "cell_step"}})
    gen = autoplay.choose_move(None, card, [])
    assert next(gen, "done") == "done"
    gen = autoplay.choose_move(None, card, [(3, 3)])
    try:
        odd = next(gen)
        raise AssertionError(odd)
    except StopIteration as stop:
        assert stop.value == (3, 3)


def test_all_move_targets_detected():
    for target in ("cell_step", "cell_dash"):
        card = SimpleNamespace(name="x", d={"main": {"target": target}})
        assert autoplay.is_move(card)
    attack = SimpleNamespace(name="x", d={"main": {"target": "enemy"}})
    assert not autoplay.is_move(attack)


def test_opposition_replay_movement_asks_player():
    _, b = merc_fight()
    start = b.hero.cell
    card = M.Card("gm_step", b.run.defs)
    choices = answer(b.opposition.replay(card), pick=lambda ev: ev.options[-1][1])
    assert len(choices) == 1
    assert b.hero.cell == choices[0].options[-1][1] != start


def test_opposition_replay_attack_still_auto_targets():
    _, b = merc_fight()
    foe = b.foes()[0]
    place_foe(b, foe, 1)
    card = M.Card("gm_strike", b.run.defs)
    hp = foe.hp
    choices = answer(b.opposition.replay(card))
    assert not choices
    assert foe.hp < hp


def test_voyage_automatic_move_asks_player():
    _, _, b = voyage_battle()
    card = next(c for c in b.hand if c.cid == "e_basic_move")
    start = b.hero.cell
    choices = answer(b.automatic(card), pick=pick_second)
    assert len(choices) == 1
    assert b.hero.cell == choices[0].options[1][1] != start


def test_voyage_automatic_attack_stays_automatic():
    _, _, b = voyage_battle()
    card = next(c for c in b.hand if c.cid == "e_moon_arrow")
    foe = b.foes()[0]
    place_foe(b, foe, 2)
    hp = foe.hp
    choices = answer(b.automatic(card))
    assert not choices
    assert foe.hp < hp


def test_voyage_repeat_move_asks_player():
    _, _, b = voyage_battle()
    card = next(c for c in b.hand if c.cid == "e_basic_move")
    start = b.hero.cell
    choices = answer(b.repeat(card), pick=lambda ev: ev.options[-1][1])
    assert len(choices) == 1
    assert b.hero.cell == choices[0].options[-1][1] != start
    assert len(b.hand) == 2 and card in b.hand


def test_faerie_cast_stored_move_asks_player():
    _, _, b = voyage_battle()
    card = b.run.attach_card(M.Card("e_basic_move", b.run.defs))
    start = b.hero.cell
    choices = answer(b.cast_stored(card), pick=lambda ev: ev.options[-1][1])
    assert len(choices) == 1
    assert b.hero.cell == choices[0].options[-1][1] != start


def test_faerie_cast_stored_attack_stays_automatic():
    _, _, b = voyage_battle()
    card = b.run.attach_card(M.Card("e_moon_arrow", b.run.defs))
    foe = b.foes()[0]
    place_foe(b, foe, 2)
    hp = foe.hp
    choices = answer(b.cast_stored(card))
    assert not choices
    assert foe.hp < hp


def test_accord_proc_move_asks_player():
    _, b = merc_fight()
    proc = b.run.attach_card(M.Card("n_nia_proc", b.run.defs))
    move = b.run.attach_card(M.Card("gm_step", b.run.defs))
    b.hand = [proc]
    b.draw_pile = [move]
    b.discard, b.used = [], []
    b.energy = 9
    start = b.hero.cell
    choices = answer(b.play(proc, "main", b.hero), pick=lambda ev: ev.options[-1][1])
    assert len(choices) == 1
    picked = choices[0].options[-1][1]
    assert b.hero.cell == picked != start
    assert move not in b.hand and move not in b.draw_pile


def test_accord_proc_attack_stays_automatic():
    _, b = merc_fight()
    foe = b.foes()[0]
    place_foe(b, foe, 1)
    proc = b.run.attach_card(M.Card("n_nia_proc", b.run.defs))
    attack = b.run.attach_card(M.Card("gm_strike", b.run.defs))
    b.hand = [proc]
    b.draw_pile = [attack]
    b.discard, b.used = [], []
    b.energy = 9
    hp = foe.hp
    choices = answer(b.play(proc, "main", b.hero))
    assert not choices
    assert foe.hp < hp


def test_quietus_move_reaction_asks_player():
    _, b = merc_fight()
    card = b.run.attach_card(M.Card("gm_step", b.run.defs))
    b.used.append(card)
    b.pending_quietus.add(card.uid)
    start = b.hero.cell
    choices = answer(b._apply_card_reaction(card, (QUIETUS_PLAY,), None),
                     pick=lambda ev: ev.options[-1][1])
    assert len(choices) == 1
    assert b.hero.cell == choices[0].options[-1][1] != start
    assert card in b.used and card not in b.hand


def test_quietus_attack_reaction_stays_automatic():
    _, b = merc_fight()
    foe = b.foes()[0]
    place_foe(b, foe, 1)
    card = b.run.attach_card(M.Card("gm_strike", b.run.defs))
    b.used.append(card)
    b.pending_quietus.add(card.uid)
    hp = foe.hp
    choices = answer(b._apply_card_reaction(card, (QUIETUS_PLAY,), None))
    assert not choices
    assert foe.hp < hp
