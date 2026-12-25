from deck.battle import finish
from grove.forecast import forecast_play
from tests.test_grove_merc_hunter import held, make_battle, put


def reach_spot(b, card, foe):
    spots = b.reach_spots(card, "main")
    return next(spot for spot, foes in spots.items() if foe in foes)


def test_gm_finisher_spot_target_play_and_forecast():
    _, b = make_battle("merc", ["gm_finisher"], momentum=2, foe_hp=100)
    foe = b.foes()[0]
    for other in b.foes()[1:]:
        other.hp = 0
        other.alive = False
    put(b, foe, (3, 3))
    card = held(b, "gm_finisher")
    spot = reach_spot(b, card, foe)
    start = b.hero.cell

    result = forecast_play(b, card, "main", (spot, foe))
    predicted = result[b.c.units.index(foe)][0]
    assert predicted >= 8
    assert foe.hp == 100 and b.hero.cell == start and card in b.hand

    finish(b.play(card, "main", (spot, foe)))
    assert b.hero.cell == spot
    assert foe.hp == 100 - predicted
    assert b.hero.ds.get("momentum", 0) == 0
