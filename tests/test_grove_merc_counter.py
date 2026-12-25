"""Наёмник: скейл контратак и легендарка «Карающий ответ»."""
from deck import model as M
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put


def solo(b, pos=None):
    hero = b.hero
    a = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, a, pos or (hero.cell[0] + 1, hero.cell[1]))
    a.max_hp = a.hp = 100
    a.shield = 0
    return a


def test_hidden_riposte_scales_counter_once_per_turn_and_stays_in_hand():
    _, b = make_battle("merc", ["gm_hidden_riposte", "gm_brace", "gm_brace"], energy=10)
    h, a = b.hero, solo(b)
    card = held(b, "gm_hidden_riposte")
    assert {"unactivatable", "retain"} <= set(M.card_rules(card.d))
    assert not b.targets(card, "main")
    assert "сильнее" in M.card_extras(card.d)
    play(b, "gm_brace")
    hp = a.hp
    finish(b.strike(a, h, 1))
    finish(b.react())
    assert h.ds["counter"] == 0 and h.ds["counter_plus"] == 2
    assert hp - a.hp == 6  # контратака 4 + 2 от отклика
    # Второй удар в тот же ход не копит бонус повторно, но контратака уже усилена.
    play(b, "gm_brace")
    hp = a.hp
    finish(b.strike(a, h, 1))
    finish(b.react())
    assert h.ds["counter_plus"] == 2 and hp - a.hp == 6
    # Карта не сбрасывается в конце хода и в следующий ход срабатывает снова.
    for f in b.foes():
        f.ds["stun"] = True
    finish(b.end_turn())
    assert card in b.hand and card.uid not in b.echoed
    h.ds["counter"] = 1
    hp = a.hp
    finish(b.strike(a, h, 1))
    finish(b.react())
    assert h.ds["counter_plus"] == 4 and hp - a.hp == 8


def test_retribution_plays_attack_from_hand_on_every_counterattack():
    _, b = make_battle("merc", ["gm_retribution", "gm_strike", "gm_strike", "gm_guard"],
                       energy=12)
    h, a = b.hero, solo(b)
    a.max_hp = a.hp = 200
    play(b, "gm_retribution")
    assert "gm_retribution" in [c.cid for c in b.powers] and b.energy == 9
    h.ds["counter"] = 2
    hp = a.hp
    finish(b.strike(a, h, 1))
    finish(b.react())
    assert h.ds["counter"] == 1 and b.energy == 9
    assert hp - a.hp == 10  # контратака 4 + Удар 6
    hp = a.hp
    finish(b.strike(a, h, 1))
    finish(b.react())
    assert h.ds["counter"] == 0 and b.energy == 9
    assert hp - a.hp == 10
    assert not [c for c in b.hand if c.cid == "gm_strike"]


def test_retribution_needs_attack_that_can_target_attacker():
    _, b = make_battle("merc", ["gm_retribution", "gm_guard"], energy=12)
    h, a = b.hero, solo(b)
    play(b, "gm_retribution")
    h.ds["counter"] = 1
    hp = a.hp
    finish(b.strike(a, h, 1))
    finish(b.react())
    assert h.ds["counter"] == 0 and hp - a.hp == 4
    assert held(b, "gm_guard")
