"""Совместимость временных выстрелов, Яда, перемещения и Пристрелки."""
import pytest

from grove import hunter_cards as HC
from grove.forecast import forecast_play
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put
from tests.test_grove_sign_tracker import _voyage_battle


def fight(*ids, **kw):
    return make_battle("hunter", ids, energy=20, **kw)[1]


def test_book_and_tokens_have_distinct_names_and_no_retired_tags():
    cards = list(HC.CARDS.values()) + list(HC.TOKENS.values())
    assert len({c["name"] for c in cards}) == len(cards)
    assert not any({"Гон", "Преследование", "Сокол"}.intersection(c["tags"]) for c in cards)
    assert sum("Яд" in c["tags"] for c in HC.CARDS.values()) == 36


@pytest.mark.parametrize("cid", HC.TOKENS)
def test_all_arrows_are_temporary_shots(cid):
    b = fight("gh_sentry")
    play(b, "gh_sentry")
    arrow = b.hunter_kit.make(cid)
    assert arrow.cost in (0, 1, 2) and arrow.d["token"]
    assert "Стрела" in arrow.tags and "Выстрел" in arrow.tags
    a = b.foes()[0]
    play(b, cid, a.cell if arrow.d["main"]["target"] == "area" else a)
    assert arrow in b.exhaust and arrow not in b.used and arrow not in b.run.deck
    assert b.hunter_kit.played == 1 and b.techniques.arrows == 1
    assert b.techniques.last_shot is not None


def test_generated_arrow_inheritance_and_end_of_turn():
    b = fight("gh_field_7", "gh_tips", marks={"gh_field_7": ["gh_s_inherit", "gh_s_string", "gh_s_hunt"]})
    play(b, "gh_tips")
    play(b, "gh_field_7")
    arrows = [c for c in b.hand if c.cid == "arrow"]
    assert len(arrows) == 4
    a = b.foes()[0]
    play(b, "arrow", a)
    assert a.ds["poison"] == 3 and not b.techniques.arrows
    finish(b.end_turn())
    assert all(arrow in b.exhaust for arrow in arrows)
    assert not any(c.cid == "arrow" for c in b.discard)


def test_stockpile_and_arsenal():
    b = fight("gh_field_rng_matrix", "gh_field_rng_liberated", "gh_field_shoot_roll")
    play(b, "gh_field_rng_matrix")
    play(b, "gh_field_rng_liberated")
    stock = [c for c in b.draw_pile if c.cid in HC.TOKENS]
    copies = [c for c in b.hand if c.cid in HC.TOKENS]
    assert len(stock) == len(copies) == 2 and not set(stock).intersection(copies)
    assert all(c.cost == 1 and HC.TOKENS[c.cid]["cost"] == 2 for c in stock + copies)
    play(b, "gh_field_shoot_roll")
    assert all(c in b.hand for c in stock)


def test_inherit_only_compatible_seals_and_supply_at_turn_start():
    b = fight("gh_field_8", "gh_venom_shot", marks={
        "gh_field_8": ["gh_s_inherit", "gh_s_pierce"],
        "gh_venom_shot": ["gh_s_inherit", "gh_s_concentrate"]})
    source = held(b, "gh_venom_shot")
    assert HC.fits(source, "gh_s_concentrate") and not HC.fits(source, "gh_s_pierce")
    assert not source.d["main"].get("concentrate")
    play(b, "gh_venom_shot")
    a = b.foes()[0]
    play(b, "arrow_venom", a)
    assert a.ds["poison"] == 6
    play(b, "gh_field_8")
    assert not any(c.cid == "arrow" for c in b.hand)
    finish(b.end_turn())
    assert held(b, "arrow").d["main"]["do"][0]["ignore_shield"]
    assert not HC.TOKENS["arrow"]["main"]["do"][0].get("ignore_shield")


def test_sentry_is_one_hit_and_ignores_pre_activation_arrows():
    b = fight("gh_sentry", "gh_field_7", "gh_dodge", "gh_steady")
    a, z = b.foes()
    play(b, "gh_field_7")
    play(b, "arrow", a)
    assert not b.techniques.arrows
    play(b, "gh_sentry")
    play(b, "arrow", a)
    play(b, "gh_dodge")
    play(b, "gh_steady")
    assert b.techniques.arrows == 4
    b.techniques.preview_hits = []
    finish(b.techniques.end_phase())
    assert b.techniques.preview_hits == [z] and not b.techniques.arrows


def test_threshold_and_no_loss_with_explicit_activation():
    b = fight("gh_field_5", "gh_dose", marks={"gh_dose": ["gh_s_catalysis"]})
    a, z = b.foes()
    a.ds["poison"], z.ds["poison"] = 10, 9
    play(b, "gh_field_5")
    assert (a.ds["stun"], z.ds["stun"]) == (1, 0)
    assert (a.ds["poison"], z.ds["poison"]) == (9, 8)
    dose = held(b, "gh_dose")
    play(b, "gh_dose", a)
    assert a.hp == 62 and a.ds["poison"] == 13 and dose in b.exhaust


def test_switches_and_dummy_with_non_damage_arrows():
    b = fight("gh_venom_shot", "gh_bait")
    a, z = b.foes()
    play(b, "gh_venom_shot")
    play(b, "arrow_venom", a)
    play(b, "gh_bait")
    dummy = b.techniques.dummies[0]
    assert dummy in b.targets(held(b, "arrow_venom"), "main")
    play(b, "arrow_venom", dummy)
    assert not dummy.alive and b.techniques.switches == 2
    assert a.ds["poison"] + z.ds["poison"] == 9


def test_double_and_dose_then_boil_remainder():
    b = fight("gh_double", "gh_dose", "gh_boil", "gh_mixture")
    a = b.foes()[0]
    a.ds["poison"], a.shield = 4, 20
    play(b, "gh_double", a)
    preview = forecast_play(b, held(b, "gh_dose"), "main", a)
    assert preview[b.c.units.index(a)][0] == 13 and a.ds["poison"] == 8
    play(b, "gh_dose", a)
    assert a.hp == 87 and a.ds["poison"] == 13
    play(b, "gh_boil")
    assert a.hp == 67 and a.ds["poison"] == 3
    play(b, "gh_mixture", a)
    assert (a.hp, a.ds["poison"], a.shield) == (57, 3, 20)


def test_pair_and_plague_no_recursive_spread():
    b = fight("gh_field_6", "gh_plague", "gh_mixture", "gh_toxin")
    a, z = b.foes()
    play(b, "gh_field_6", a)
    play(b, "gh_mixture", a)
    assert (a.ds["poison"], z.ds["poison"]) == (5, 5)
    play(b, "gh_plague")
    play(b, "gh_toxin", z)
    assert (a.ds["poison"], z.ds["poison"]) == (9, 8)


def test_neurotoxin_and_last_breath():
    b = fight("gh_neuro", "gh_breath")
    a, z = b.foes()
    play(b, "gh_neuro")
    play(b, "gh_breath")
    a.ds["poison"] = 6
    finish(b.push(b.hero, a, 2))
    assert a.hp == 88 and a.ds["poison"] == 6
    b.hurt(a, 100, b.hero, "spell")
    assert not a.alive and z.hp == 94 and z.ds["poison"] == 5


def test_toxic_surfaces_and_spores():
    b = fight("gh_field_3", "gh_plague_cloud", "gh_trail", marks={"gh_field_3": ["gh_s_soil"]})
    a, z = b.foes()
    cell = (2, 3)
    play(b, "gh_field_3", cell)
    play(b, "gh_plague_cloud", cell)
    finish(b.push(b.hero, a, 2))
    assert a.cell == (3, 3) and a.ds["poison"] == 12 and cell in b.hunter_kit.trail
    finish(b.tick_start(a))
    assert a.hp == 85 and a.ds["poison"] == 14
    origin = b.hero.cell
    play(b, "gh_trail")
    assert origin in b.hunter_kit.trail
    for _ in range(3):
        b.hunter_kit.start()
    assert not b.hunter_kit.clouds and not b.hunter_kit.trail


def test_poison_seals_and_transfer():
    b = fight("gh_mixture", "gh_field_2", "gh_corrode", marks={
        "gh_mixture": ["gh_s_concentrate", "gh_s_spore"],
        "gh_field_2": ["gh_s_preserve"], "gh_corrode": ["gh_s_preserve"]})
    a, z = b.foes()
    transfer = held(b, "gh_field_2")
    assert not b.targets(transfer, "main")
    play(b, "gh_mixture", a)
    assert a.ds["poison"] == 10 and z.ds["poison"] == 1
    play(b, "gh_field_2", a)
    assert a.ds["poison"] == 2 and z.ds["poison"] == 14
    play(b, "gh_corrode", z)
    assert z.ds["poison"] == 3 and z.hp == 72


def test_poison_from_field_also_triggers_boil():
    b = fight("gh_boil")
    play(b, "gh_boil")
    a = b.foes()[0]
    b.add_poison(a, 12)
    assert a.hp == 80 and a.ds["poison"] == 2


def test_voyage_signs_and_inactive_sentry():
    b = _voyage_battle("hunter", ["hunter_serpent", "hunter_vapour", "hunter_toxicologist", "hunter_distance"])
    a = b.foes()[0]
    b.hunter_kit.add(a, 3)
    b.hunter_kit.add(a, 1)
    guard = b.hero.shield
    b.start_signs()
    assert b.hero.shield == guard + 2 and a.ds["poison"] == 7
    a.hp = 100
    b.hunter_kit.activate(a)
    b.hunter_kit.activate(a)
    assert len([c for c in b.hand if c.cid == "arrow_venom"]) == 1
    c = held(b, "arrow_venom")
    b.play_signs(c, a, 5, b.sign_state(c, a))
    assert b.techniques.arrows == 0 and held(b, "arrow")
