"""Эльф: карты-усилители атаки, защиты, сада и лечения."""
from deck.battle import finish
from test_deck import card, hero_battle, put


def ready(hero="elf"):
    b, run = hero_battle(hero)
    b.energy = 99
    h = b.hero
    h.shield = 0
    foe = b.foes()[0]
    foe.hp = foe.max_hp = 100
    foe.shield = 0
    put(b, foe, (h.cell[0] + 2, h.cell[1]))
    return b, h, foe


def play(b, cid, target):
    finish(b.play(card(b, cid), "main", target))


def test_full_moon_and_moon_edge_amplify_spell_attacks():
    b, h, foe = ready()
    play(b, "e_full_moon", h)
    hp = foe.hp
    play(b, "e_basic_attack", foe)
    assert hp - foe.hp == 6                                # 5 урона +25%

    play(b, "e_moon_edge", h)
    assert h.ds["strength"] >= 3


def test_moon_sight_doubles_next_attack_and_marks_at_threshold():
    b, h, foe = ready()
    play(b, "e_moon_sight", foe)
    assert b.double_next
    hp = foe.hp
    play(b, "e_basic_attack", foe)
    assert hp - foe.hp == 10                               # 5 урона ×2

    b, h, foe = ready()
    h.ds["fae"] = 6
    play(b, "e_moon_sight", foe)
    assert foe.ds["vulnerable"] >= 1
    assert h.ds["fae"] == 6                                # порог не сжигает фей


def test_power_graft_adds_percent_damage_to_host_card():
    b, h, foe = ready()
    host = card(b, "e_basic_attack")
    play(b, "e_power_graft", host)
    assert b.garden.attached(host)
    hp = foe.hp
    finish(b.play(host, "main", foe))
    assert hp - foe.hp == 7                                # 5 урона +50%


def test_grove_echo_repeats_every_third_spell_attack():
    b, h, foe = ready()
    play(b, "e_grove_echo", h)
    hp = foe.hp
    for _ in range(3):
        play(b, "e_basic_attack", foe)
    assert hp - foe.hp == 20                               # 5 + 5 + 10


def test_ancient_bark_and_shield_echo_amplify_blocks_once():
    b, h, foe = ready()
    play(b, "e_ancient_bark", h)
    play(b, "e_basic_defense", h)
    assert h.shield == 7                                   # 6 защиты +25%

    b, h, foe = ready()
    play(b, "e_shield_echo", h)
    play(b, "e_basic_defense", h)
    assert h.shield == 12                                  # следующая защита ×2
    play(b, "e_basic_defense", h)
    assert h.shield == 18                                  # только одна карта


def test_mirror_carapace_reflects_melee_damage():
    b, h, foe = ready()
    play(b, "e_mirror_carapace", h)
    foe.edef = dict(foe.edef or {})
    foe.edef.pop("armor", None)
    foe.edef.pop("cap", None)
    h.hp = h.max_hp
    before = foe.hp
    b.hurt(h, 10, foe, "melee")
    assert h.hp == h.max_hp - 10
    assert before - foe.hp == 5                            # 50% обратно


def test_forest_rite_boosts_garden_and_grows_at_turn_start():
    b, h, foe = ready()
    play(b, "e_forest_rite", h)
    seed = card(b, "e_thorn_seed")
    finish(b.play(seed, "main", b.targets(seed, "main")[0]))
    plant = b.garden.plants[0]
    plant.growth = 0
    finish(b.start_player_turn())
    assert plant.growth >= 1                               # начало хода: случайное растение растёт
    assert b.garden.damage_bonus() == 2
    plant.growth = 2
    put(b, foe, (plant.cell[0] + 1, plant.cell[1]))
    before = foe.hp
    finish(b.end_turn())
    assert before - foe.hp == 8                            # 6 урона семени +2


def test_grove_heart_boosts_heal_and_turns_overflow_into_shield():
    b, h, foe = ready()
    play(b, "e_grove_heart", h)
    h.hp = h.max_hp - 10
    b.heal_hero(4)
    assert h.hp == h.max_hp - 4                            # 4 лечения +50% = 6

    h.hp = h.max_hp - 2
    h.shield = 0
    b.heal_hero(4)
    assert h.hp == h.max_hp
    assert h.shield == 4                                   # избыток 4 — в защиту
