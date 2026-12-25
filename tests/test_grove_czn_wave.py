"""Волна выбранных CZN-карт: 50 названий / 70 отмеченных вариантов в «Спуске»."""
from deck import model as M
from deck.battle import finish
from deck.relic_choice import RelicChoice
from grove import czn_selected as CZN, hunter_cards as HC, merc_cards as MC, pyro_cards as PC
from grove.combat import GroveBattle
from grove.run import Journey
from tests.test_expedition import ED
from tests.test_grove_merc_hunter import finish as _finish, held, make_battle, play, put

# 66 новых записей + 4 уже существующих аналога = 70 отмеченных вариантов.
HUNTER = (
    "gh_opening_found gh_opening_found_v gh_charged_shot gh_charged_shot_iii "
    "gh_guilty_pleasure_i gh_guilty_pleasure_iv gh_unlimited_firepower_v gh_quiver_reload "
    "gh_draw_release gh_draw_release_ii gh_extended_magazine gh_flashbang gh_rpg7 "
    "gh_chain_fire gh_chain_fire_v gh_lethal_design gh_demon_dance gh_demon_dance_v "
    "gh_seize_opportunity_v gh_stealth_reload gh_stealth_reload_iv gh_with_all_my_heart "
    "gh_with_all_my_heart_v gh_radiant_smile gh_blooming_love gh_blooming_love_ii "
    "gh_cmere_i gh_cmere_iii gh_cmere_v gh_pistol_of_purification gh_hollow_verdict "
    "gh_sadistic_restraint gh_dispersed_desire gh_insatiable_cravings"
).split()
MERC = (
    "gm_warming_up gm_warming_up_iv gm_anchor_call gm_anchor_pointer_i gm_charge_energy "
    "gm_charge_energy_v gm_anchor_lift gm_power_charge gm_vulture_ejection gm_overpower_ii "
    "gm_ice_fragment_v gm_frost_charge_iii gm_frost_charge_v gm_wolves_dome_v "
    "gm_wind_charge_iii gm_wind_charge_v"
).split()
PYRO = (
    "gp_czn_exorcist gp_czn_soliloquy_ii gp_czn_soulfire gp_czn_soulfire_v "
    "gp_czn_dragon_jewel gp_czn_rising_dragon_v"
).split()
ELF = (
    "ec_protect_us ec_fairy_tales ec_hero_to_all ec_hero_to_all_iii ec_growing_creature"
).split()
NEUTRAL = (
    "n_cassius_shuffle n_czn_shuffle_iv n_czn_shuffle_v n_cassius_joker "
    "n_mika_whirlpool n_mika_blessing_waves n_narja_hunger n_rei_strike_v n_rei_condensation_v"
).split()


def test_all_selected_variants_are_in_the_right_pools():
    for cid in HUNTER:
        assert cid in HC.CARDS
    for cid in MERC:
        assert cid in MC.CARDS
    for cid in PYRO:
        assert cid in PC.CARDS
    for cid in ELF:
        assert cid in CZN.ELF_CARDS
    for cid in NEUTRAL[1:3] + NEUTRAL[4:]:
        assert cid in CZN.NEUTRAL_CARDS
    for cid in NEUTRAL[:1] + NEUTRAL[3:4]:
        assert cid in M.load()["cards"]["cards"]
    for hero, expected in (("hunter", HUNTER), ("merc", MERC), ("pyro", PYRO), ("elf", ELF)):
        j = Journey(None, 5, hero)
        j.cleared = {1, 2, 3}
        j.start(4)
        pool = set(j.card_pool())
        assert set(expected) <= pool
        assert set(NEUTRAL) <= pool
    assert len(HUNTER) + len(MERC) + len(PYRO) + len(ELF) + len(NEUTRAL) == 70


def test_beryl_retain_chain_and_opening_breach_power():
    j, b = make_battle("hunter", ["gh_charged_shot", "gh_charged_shot_iii", "gh_opening_found"],
                       energy=12)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 100
    opening = held(b, "gh_opening_found")
    charged = held(b, "gh_charged_shot")
    cheap = held(b, "gh_charged_shot_iii")
    finish(b.end_turn())
    assert b.temper[charged.uid] == 3
    assert b.retained_card_discounts[cheap.uid][1] == 1
    buffs = h.ds.get("card_damage_buffs") or {}
    assert any(key[0] == b.turn and key[2] == "attack" and value == 3 for key, value in buffs.items())
    assert b.effective_cost(cheap) == 2

    j, b = make_battle("hunter", ["gh_opening_found_v", "gh_charged_shot"], energy=9)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 100
    play(b, "gh_opening_found_v")
    finish(b.end_turn())
    assert foe.hp == 95


def test_guilty_pleasure_activates_all_retain_effects():
    j, b = make_battle("hunter", ["gh_guilty_pleasure_iv", "gh_charged_shot", "gh_opening_found"],
                       energy=9)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 100
    charged = held(b, "gh_charged_shot")
    play(b, "gh_guilty_pleasure_iv")
    assert b.temper[charged.uid] == 3
    assert any(key[2] == "attack" and value == 3
               for key, value in (h.ds.get("card_damage_buffs") or {}).items())


def test_quietus_heart_bullets_and_bullet_payoffs():
    j, b = make_battle("hunter", ["gh_with_all_my_heart", "gh_stealth_reload", "gh_rpg7",
                                  "gh_demon_dance"], energy=12)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (3, 2))
    foe.hp = foe.max_hp = 100
    # Тишина: карта из сброса разыгрывается сама и создаёт Сердечные стрелы.
    heart_card = held(b, "gh_with_all_my_heart")
    b.hand.remove(heart_card)
    b.place_discarded_card(heart_card)
    _finish(b.card_event("discarded", heart_card))
    assert foe.hp == 96
    assert sum(c.cid == "arrow_heart" for c in b.hand) == 2

    play(b, "gh_stealth_reload")
    assert sum(c.cid == "arrow_handgun" for c in b.hand) == 3
    play(b, "gh_rpg7")
    hp = foe.hp
    play(b, "arrow_handgun", foe)
    assert hp - foe.hp == 3 + 4          # пуля + Р.П.Г-7 по ближайшему врагу
    hp = foe.hp
    play(b, "gh_demon_dance", foe)
    assert hp - foe.hp == 4 + 2          # +2 за сыгранную в этот ход Пулю


def test_arabella_and_olga_activate_bleed_and_poison():
    j, b = make_battle("hunter", ["gh_hollow_verdict", "gh_dispersed_desire"], energy=9)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, z, (2, 3))
    for f in (a, z):
        f.hp = f.max_hp = 100
        f.shield = 0
    play(b, "gh_hollow_verdict")
    assert a.hp == 95 and z.hp == 95
    assert a.ds["bleed"] == 1 and z.ds["bleed"] == 1
    play(b, "gh_dispersed_desire", a)
    assert a.hp == 88 and a.ds["poison"] == 0   # 3 урона + 4 Яда активированы и потрачены


def test_hilde_quiver_reload_and_lucas_extended_magazine():
    j, b = make_battle("hunter", ["gh_quiver_reload", "gh_extended_magazine"], energy=9)
    h = b.hero
    play(b, "gh_quiver_reload")
    homing = [c for c in b.draw_pile if c.cid == "arrow_homing"]
    assert len(homing) == 3
    play(b, "gh_extended_magazine")
    finish(b.start_player_turn())
    launchers = [c for c in b.hand if c.cid == "arrow_launcher"]
    assert len(launchers) == 1


def test_merc_discount_efficiency_vulture_and_counter_power():
    j, b = make_battle("merc", ["gm_warming_up", "gm_vulture_ejection", "gm_wolves_dome_v"],
                       energy=15, foe_hp=100)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, z, (2, 3))
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    warming = held(b, "gm_warming_up")
    b.lead_discounts = {warming.uid}
    before = len(b.hand)
    play(b, "gm_warming_up")
    assert b.effective_cost(held(b, "gm_vulture_ejection")) == 2   # 3 - 1
    assert len(b.hand) == before                                   # карта ушла, но добор за скидку вернул одну
    play(b, "gm_vulture_ejection")
    assert h.shield >= 10 and a.hp <= 90 and z.hp <= 90
    play(b, "gm_wolves_dome_v")
    finish(b.start_player_turn())
    assert h.ds["counter"] >= 2

    j, b = make_battle("merc", ["gm_wind_charge_iii", "gm_strike"], energy=9, foe_hp=100)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, foe, (2, 5))
    foe.hp = foe.max_hp = 100
    play(b, "gm_wind_charge_iii")
    step = next(p for p in b.c.grid.in_radius(foe.cell, 1)
                if b.free(p) and b.c.grid.get(p).passable)
    finish(b.walk(h, [step]))
    assert 100 - foe.hp >= 3                                      # Порыв ветра: 3 урона (и столкновение) при шаге вплотную
    hp, momentum = foe.hp, h.ds["momentum"]
    play(b, "gm_strike", foe)
    assert hp - foe.hp == 6 + momentum


def pyro_battle(cards, *, heat=6, foe_hp=100):
    j = Journey(None, 5, "pyro")
    j.cleared = {1, 2, 3}
    j.start(4)
    j.custom = True
    j.run.deck = [M.Card(cid, j.run.defs) for cid in cards]
    j.run.album = list(j.run.deck)
    j.run._mark_heat_payment(j.run.deck)
    j.refresh_pyro()
    b = GroveBattle(ED, j)
    b.hero.ds["heat"] = heat
    h = b.hero
    for i, e in enumerate(b.foes()):
        put(b, e, (2 + i, 3))
        e.hp = e.max_hp = foe_hp
        e.shield = 0
    return j, b


def test_fe_soulfire_x_cost_and_mei_lin_rising_dragon():
    j, b = pyro_battle(["gp_czn_soulfire"], heat=5)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    card = held(b, "gp_czn_soulfire")
    play(b, "gp_czn_soulfire", foe)
    assert h.ds["heat"] == 0
    assert 100 - foe.hp >= 7                                     # 2 + 5 жара

    j, b = pyro_battle(["gp_czn_rising_dragon_v", "gp_czn_dragon_jewel"], heat=8)
    h, foe = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    play(b, "gp_czn_dragon_jewel")
    hp = foe.hp
    play(b, "gp_czn_rising_dragon_v", foe)
    assert hp - foe.hp >= 5 + 1 + 2                              # карта Огонь до неё + Сила


def test_elf_blessing_doggie_teddy_and_growing_creature():
    j, b = make_battle("elf", ["ec_protect_us", "ec_fairy_tales", "ec_growing_creature"],
                       energy=12)
    h = b.hero
    play(b, "ec_protect_us")
    assert h.shield >= 5 and b.discount_tokens
    tales = held(b, "ec_fairy_tales")
    gen = b.play(tales, "main", h)
    send = None
    while True:
        try:
            event = gen.send(send)
        except StopIteration:
            break
        if isinstance(event, RelicChoice):
            send = event.options[0][1]
        else:
            send = None
    assert any(c.cid in ("t_doggie", "t_teddy") for c in b.hand)
    # «Растущее создание» остаётся в руке и в конце хода создаёт ★★★.
    finish(b.end_turn())
    assert any(c.cid == "t_creation_star_max" for c in b.hand)

    j, b = make_battle("elf", ["ec_growing_creature"], energy=9)
    play(b, "ec_growing_creature")
    assert any(c.cid == "t_creation_star" for c in b.hand)


def test_elf_hero_to_all_draws_linked_cards_and_links_quietus():
    j, b = make_battle("elf", ["ec_hero_to_all", "ec_hero_to_all_iii", "ec_protect_us",
                               "ec_growing_creature"], energy=9)
    h = b.hero
    # «Герой для всех» связывает добранные карты до конца хода.
    play(b, "ec_hero_to_all")
    hand_links = [c for c in b.hand if "linked" in M.card_rules(c.d)]
    assert hand_links
    finish(b.end_turn())
    assert not any("linked" in c.temporary_rules for c in b.hand)
    # «Герой для всех · III» связывает карты Тишины и сам сбрасывает их Связью.
    _, b2 = make_battle("elf", ["ec_hero_to_all_iii", "ec_protect_us"], energy=9)
    b2.hand.append(M.Card("g_veil", b2.run.defs))
    play(b2, "ec_hero_to_all_iii")
    assert not any(c.cid == "g_veil" for c in b2.hand)
    assert b2.hero.shield >= 7                                   # «Тихий покров» сработал из сброса


def test_neutral_shuffle_v_mika_and_narja():
    j, b = make_battle("hunter", ["n_narja_hunger", "n_mika_whirlpool", "n_czn_shuffle_v",
                                  "gh_shot", "gh_shot"], energy=9, foe_hp=100)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, z, (2, 3))
    h.hp = h.max_hp - 30
    play(b, "n_narja_hunger")
    assert b.discount_tokens
    play(b, "n_mika_whirlpool")
    assert a.hp == 94 and z.hp == 94
    assert h.hp > h.max_hp - 30
    play(b, "n_czn_shuffle_v")
    assert b.pending_discard == 1
