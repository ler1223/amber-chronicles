"""Наёмник: волна 4 — Арсенал: приказы, выбор, щиты, корни, мультиудары и Мощь."""
from deck import model as M
from deck.battle import finish
from sim.grid import cheb
from tests.test_grove_merc_hunter import held, make_battle, play, put
from tests.test_grove_merc_wave3 import play_choice, wall_spot


def test_signal_order_damage_and_drum_extra_hit():
    _, b = make_battle("merc", ["gm_drill_1", "gm_strike", "gm_guard"], energy=9)
    h, a = b.hero, b.foes()[0]
    b.draw_pile.append(M.Card("gm_strike", b.run.defs))
    play(b, "gm_drill_1")
    assert h.ds["charge"] == 1
    play(b, "gm_strike", a)
    assert 100 - a.hp == 8 and h.ds["momentum"] == 0

    _, b = make_battle("merc", ["gm_drill_5", "gm_strike"], energy=9)
    h, a = b.hero, b.foes()[0]
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.hp = a.max_hp = 100
    play(b, "gm_drill_5")
    assert (h.ds["strength"], h.ds["momentum"]) == (1, 3)
    play(b, "gm_strike", a)
    # 2 удара: первый 6+3 Разгона+1 Мощь, второй 6+3 Разгона+1 Мощь.
    assert 100 - a.hp == 20


def test_captain_gambit_ranks_and_turtle_choices():
    _, b = make_battle("merc", ["gm_drill_4"], energy=9)
    h = b.hero
    b.draw_pile.extend([M.Card("gm_guard", b.run.defs), M.Card("gm_guard", b.run.defs)])
    hp, hand = h.hp, len(b.hand)
    play(b, "gm_drill_4")
    assert h.hp == hp - 2 and len(b.hand) == hand + 1

    _, b = make_battle("merc", ["gm_drill_4"], energy=9)
    h = b.hero
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    hp, hand = h.hp, len(b.hand)
    play_choice(b, "gm_drill_4", lambda options: options[1][1])
    assert h.hp == hp - 1 and h.ds["charge"] == 1 and len(b.hand) == hand

    _, b = make_battle("merc", ["gm_drill_8"], energy=9)
    h = b.hero
    play(b, "gm_drill_8")
    assert h.shield == 8 and h.ds["thorns"] == 3 and h.ds["charge"] == 0

    _, b = make_battle("merc", ["gm_drill_8"], energy=9)
    h = b.hero
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    play_choice(b, "gm_drill_8", lambda options: options[1][1])
    assert h.shield == 4 and h.ds["charge"] == 1

    _, b = make_battle("merc", ["gm_drill_9"], energy=9)
    h = b.hero
    play(b, "gm_drill_9")
    assert h.shield == 10 and h.ds["fort"] == 1

    _, b = make_battle("merc", ["gm_drill_9"], energy=9)
    h = b.hero
    play_choice(b, "gm_drill_9", lambda options: options[1][1])
    assert h.shield == 6 and h.ds["thorns"] == 3 and h.ds["charge"] == 1


def test_mirror_blood_conversion_and_weight():
    _, b = make_battle("merc", ["gm_drill_27"], energy=9)
    h = b.hero
    h.ds["silver"] = 2
    play(b, "gm_drill_27")
    assert (h.shield, h.ds["counter"], h.ds["silver"]) == (11, 4, 0)

    _, b = make_battle("merc", ["gm_drill_11"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.ds["bleed"] = 3
    play(b, "gm_drill_11", a)
    assert (a.hp, a.ds["bleed"], h.shield, h.ds["charge"]) == (96, 0, 6, 1)

    _, b = make_battle("merc", ["gm_drill_28"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.ds["bleed"] = 4
    play(b, "gm_drill_28", a)
    assert (a.hp, a.ds["bleed"], a.ds["fracture"], h.ds["charge"]) == (98, 1, 3, 1)

    _, b = make_battle("merc", ["gm_drill_fr_split"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.ds["fracture"] = 3
    play(b, "gm_drill_fr_split", a)
    assert (a.hp, a.ds["fracture"], a.ds["bleed"]) == (98, 1, 4)

    _, b = make_battle("merc", ["gm_drill_acc_convert"], energy=9, momentum=3)
    h = b.hero
    play(b, "gm_drill_acc_convert")
    assert (h.ds["momentum"], h.ds["strength"], h.shield) == (0, 3, 3)


def test_antishield_guarded_rooted_and_stomp():
    _, b = make_battle("merc", ["gm_drill_fr_brittle"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (4, 2))
    a.shield = 5
    play(b, "gm_drill_fr_brittle", a)
    assert (a.shield, a.ds["fracture"], h.ds["charge"]) == (3, 4, 1)

    _, b = make_battle("merc", ["gm_drill_fr_hammerer"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.shield = 5
    play(b, "gm_drill_fr_hammerer", a)
    assert (a.shield, a.ds["fracture"], h.ds["charge"]) == (0, 2, 1)

    _, b = make_battle("merc", ["gm_drill_break"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    play(b, "gm_drill_break", a)
    assert (a.ds["root"], a.ds["fracture"], h.ds["charge"]) == (1, 1, 0)

    _, b = make_battle("merc", ["gm_drill_break"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.ds["root"] = 2
    play(b, "gm_drill_break", a)
    assert h.ds["charge"] == 1 and a.ds["fracture"] == 3

    _, b = make_battle("merc", ["gm_drill_stomp"], energy=9)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (4, 2))
    put(b, z, (5, 2))
    a.ds["root"] = 1
    play(b, "gm_drill_stomp", a)
    assert h.ds["charge"] == 1 and a.ds["fracture"] == 1 and z.ds["fracture"] == 1
    assert z.ds["root"] == 1


def test_bleed_spread_push_collision_and_aoe():
    _, b = make_battle("merc", ["gm_drill_knives"], energy=9)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (1, 1))
    put(b, a, (3, 2))
    put(b, z, (4, 2))
    play(b, "gm_drill_knives", a)
    assert (a.hp, a.ds["bleed"], z.ds["bleed"]) == (96, 2, 2)

    _, b = make_battle("merc", ["gm_drill_open"], energy=9)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, z, (4, 2))
    play(b, "gm_drill_open", a)
    assert (a.ds["vulnerable"], a.ds["bleed"], z.ds["bleed"]) == (1, 2, 1)

    _, b = make_battle("merc", ["gm_drill_pin"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    cell, back = wall_spot(b)
    put(b, h, back)
    put(b, a, cell)
    play(b, "gm_drill_pin", a)
    assert a.ds["stun"] and h.ds["charge"] == 1

    _, b = make_battle("merc", ["gm_drill_kegel"], energy=9)
    h, a, z = b.hero, *b.foes()[:2]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, z, (2, 3))
    play(b, "gm_drill_kegel")
    assert a.hp == 97 and z.hp == 97

    _, b = make_battle("merc", ["gm_drill_fr_collapse"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    cell, back = wall_spot(b)
    put(b, h, cell)
    put(b, a, back)
    play(b, "gm_drill_fr_collapse")
    assert a.hp == 96 and a.ds["fracture"] == 2 and a.ds["stun"] and h.ds["charge"] == 1


def test_steps_rally_and_frenzy_trophy():
    _, b = make_battle("merc", ["gm_drill_25"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    step = next(p for p in b.targets(held(b, "gm_drill_25"), "main") if cheb(p, h.cell) == 2)
    start = a.cell
    play(b, "gm_drill_25", step)
    assert a.cell != start and a.ds["fracture"] == 1

    _, b = make_battle("merc", ["gm_drill_acc_heavy_step"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    step = next(p for p in b.targets(held(b, "gm_drill_acc_heavy_step"), "main") if cheb(p, a.cell) <= 1)
    play(b, "gm_drill_acc_heavy_step", step)
    assert a.ds["fracture"] == 1 and a.ds["weak"] == 1

    _, b = make_battle("merc", ["gm_drill_run"], energy=9)
    h = b.hero
    b.draw_pile.append(M.Card("gm_guard", b.run.defs))
    far = next(p for p in b.targets(held(b, "gm_drill_run"), "main") if cheb(p, h.cell) >= 3)
    play(b, "gm_drill_run", far)
    assert h.ds["charge"] == 1

    _, b = make_battle("merc", ["gm_drill_rally"], energy=9)
    h = b.hero
    banner = (h.cell[0] + 1, h.cell[1])
    b.company.plant(banner, "temper")
    play(b, "gm_drill_rally")
    assert (h.shield, h.ds["counter"], h.ds["charge"]) == (12, 1, 1)

    _, b = make_battle("merc", ["gm_drill_frenzy"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    b.draw_pile.extend([M.Card("gm_guard", b.run.defs), M.Card("gm_guard", b.run.defs)])
    h.hp = h.max_hp // 2 - 1
    play(b, "gm_drill_frenzy")
    assert h.ds["charge"] == 1 and h.ds["strength"] == 1 and a.ds["bleed"] == 2

    _, b = make_battle("merc", ["gm_drill_trophy"], energy=9)
    h, a, other = b.hero, b.foes()[0], b.foes()[1]
    for f in b.foes()[2:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    put(b, other, (8, 8))
    a.hp = 2
    play(b, "gm_drill_trophy", a)
    assert not a.alive and (h.ds["charge"], h.ds["momentum"]) == (1, 2)


def test_order_kinds_move_repeat_and_post_rewards():
    _, b = make_battle("merc", ["gm_drill_runner", "gm_step"], energy=9)
    h = b.hero
    play(b, "gm_drill_runner")
    step_card = held(b, "gm_step")
    assert b.move_value(step_card.d["main"], "step", step_card) == 4
    far = next(p for p in b.targets(step_card, "main") if cheb(p, h.cell) == 4)
    play(b, "gm_step", far)
    assert h.ds["charge"] == 2

    _, b = make_battle("merc", ["gm_drill_27", "gm_guard"], energy=9)
    h = b.hero
    play(b, "gm_drill_27")
    assert h.shield == 5
    play(b, "gm_guard")
    assert h.shield == 15                                   # карта сработала дважды

    _, b = make_battle("merc", ["gm_drill_2", "gm_guard"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    play(b, "gm_drill_2")
    play(b, "gm_guard")
    assert h.shield == 8 and h.ds["counter"] == 1

    _, b = make_battle("merc", ["gm_drill_9", "gm_strike"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.hp = a.max_hp = 100
    play(b, "gm_drill_9")
    play(b, "gm_strike", a)
    assert h.ds["strength"] == 1 and h.ds["charge"] == 1 and 100 - a.hp == 6


def test_multi_hit_might_press_series_and_three_moons():
    _, b = make_battle("merc", ["gm_drill_knives", "gm_strike"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (1, 1))
    put(b, a, (3, 2))
    a.hp = a.max_hp = 100
    h.ds["strength"] = 2
    play(b, "gm_drill_knives", a)
    assert 100 - a.hp == (2 + 2) * 2

    _, b = make_battle("merc", ["gm_strike", "gm_press"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    a.hp = a.max_hp = 100
    play(b, "gm_strike", a)
    play(b, "gm_press", a)
    assert 100 - a.hp == 6 + 3 + 2                         # удар + Натиск с добавочным ударом Серии 2

    _, b = make_battle("merc", ["gm_drill_19"], energy=9)
    play(b, "gm_drill_19")
    assert any(c.cid == "gm_tok_shield" for c in b.hand) and not any(c.cid == "gm_tok_hit" for c in b.hand)

    _, b = make_battle("merc", ["gm_guard", "gm_drill_19"], energy=9)
    play(b, "gm_guard")
    play(b, "gm_drill_19")
    assert any(c.cid == "gm_tok_hit" for c in b.hand) and not any(c.cid == "gm_tok_step" for c in b.hand)

    _, b = make_battle("merc", ["gm_guard", "gm_guard", "gm_drill_19"], energy=9)
    play(b, "gm_guard")
    play(b, "gm_guard")
    play(b, "gm_drill_19")
    assert any(c.cid == "gm_tok_step" for c in b.hand)


def test_shift_inspector_shows_created_tokens_from_any_hero_journey():
    import pygame
    from deck import cardface as CF
    from ui import theme as T
    from grove.elf_game import ElfGame
    from grove.panels import GroveInspector
    from grove.run import Journey
    from tests.test_expedition import ED
    pygame.font.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((16, 16))
    game = ElfGame(Journey(None, 5), ED)                         # основной забег — за Эльфа
    merc = Journey(None, 5, "merc")
    merc.cleared = {1, 2, 3}
    merc.start(4)
    expected = {
        "gm_sprint": ["gm_tok_step"], "gm_guard_up": ["gm_tok_shield"],
        "gm_nick": ["gm_tok_hit"], "gm_gold_clutch": ["gm_tok_egg"],
        "gm_crimson_rite": ["gm_tok_hit"], "gm_drill_limit": ["gm_tok_shield"],
        "gm_drill_19": ["gm_tok_shield", "gm_tok_hit", "gm_tok_step"],
    }
    for cid, tokens in expected.items():
        assert [c.cid for c in GroveInspector(game, M.Card(cid, merc.run.defs)).created()] == tokens
    card = M.Card("gm_drill_19", merc.run.defs)
    reader = GroveInspector(game, card)
    assert [c.cid for c in reader.created()] == ["gm_tok_shield", "gm_tok_hit", "gm_tok_step"]
    with T.use_fonts(CF.title_style(), CF.font):
        sections = reader._sections()
        headings = [h for h, _, _ in sections]
        assert headings.index("Создаёт") < headings.index("Теги карты")
        created = next(items for heading, items, _ in sections if heading == "Создаёт")
        assert [title for title, _, _ in created] == ["Жетон щита", "Жетон удара", "Жетон шага"]
        assert any("Тратится" in body for _, body, _ in created)
        surf = pygame.Surface((1280, 800))
        reader.draw(surf, (0, 0))
        # Shift-плашка «ВСЕ ТЕГИ» слева больше не перекрывает колонку «Создаёт»:
        # теги уже перечислены в разделе «Теги карты» справа.
        blank = pygame.Surface((1280, 800))
        blank.fill((0, 0, 0))
        reader.draw_tags(blank, reader.card_rect)
        assert blank.get_at((20, 52))[:3] == (0, 0, 0)
    assert [c.cid for _, c in reader.made_rects] == ["gm_tok_shield", "gm_tok_hit", "gm_tok_step"]
    rect, token = reader.made_rects[0]
    assert reader.click(rect.center) and reader.card.cid == "gm_tok_shield"
    with T.use_fonts(CF.title_style(), CF.font):
        token_headings = [h for h, _, _ in reader._sections()]
        assert "Карта" in token_headings and "Создаёт" not in token_headings
    assert "Тратится" in reader.card.text("main")
    assert reader.back() and reader.card.cid == "gm_drill_19"


def test_spiky_bracer_and_anchor_style_conditions():
    _, b = make_battle("merc", ["gm_drill_receive"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (3, 2))
    play(b, "gm_drill_receive")
    finish(b.strike(a, h, 5, "melee"))
    assert h.ds["charge"] == 1
    finish(b.strike(a, h, 5, "melee"))
    assert h.ds["charge"] == 1

    _, b = make_battle("merc", ["gm_drill_grapple"], energy=9)
    h, a = b.hero, b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, h, (2, 2))
    put(b, a, (4, 2))
    play(b, "gm_drill_grapple", a)
    assert cheb(a.cell, h.cell) == 1 and a.ds["weak"] == 2 and h.ds["charge"] == 1
