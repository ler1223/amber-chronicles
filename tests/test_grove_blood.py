import pygame
import pytest

from deck import cardart, cardface, model as M
from grove.elf_game import ElfGame
from grove.elf_lobby import CardBook
from grove.forecast import forecast_play
from grove.panels import GroveInspector
from grove.run import Journey
from tests.test_grove_merc_hunter import ED, finish, held, make_battle, play, put
from tests.test_grove_fixes import paint, ready_pygame
from tests.test_grove_faerie import fight as elf_fight


def test_book_all_heroes_and_draft_hub():
    ready_pygame()
    game = ElfGame(Journey(None, 5), ED)
    game.heroes()
    gallery = game.scene
    gallery.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c, unicode="с"))
    book = game.scene
    assert isinstance(book, CardBook)
    book.handle(pygame.event.Event(pygame.TEXTINPUT, text="с"))
    assert not book.query
    for hero in game.profiles:
        book.activate(hero)
        j = Journey(None, 5, hero)
        j.start(4, draft=True, wild=hero == "elf")
        assert {c.cid for c in book.pool} == set(j.catalogue()) - set(j.data["cards"]["neutral"])
        rarities = ("Базовая", "Обычная", "Необычная", "Редкая", "Эпическая", "Легендарная")
        for rank, name in enumerate(rarities):
            assert all(c.rarity_name == name for c in book.pool if c.rarity == rank)
            if rank:
                book.activate(rank)
                assert book.total == sum(c.rarity == rank for c in book.pool)
    book.activate("hunter")
    book.query = "вдохновение"
    book.refresh()
    assert {c.cid for c, _ in book.cards} == {
        "gh_cross", "gh_lantern", "gh_septic_shot", "gh_field_rng_cobalt", "gh_field_rng_liberated",
        "gh_field_sniper_fate", "gh_field_upgrade_quiver",
    }
    esc = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)
    book.handle(esc)
    assert game.scene is gallery and game.journey.hero == "elf"
    game.choose_hero("merc")
    game.draft()
    choices = tuple(game.journey.voyage["choices"])
    game.scene.handle(esc)
    assert game.scene.title == "Возвращение в рощу"
    game.resume()
    assert game.journey.phase == "draft" and tuple(game.journey.voyage["choices"]) == choices


def test_battle_hub_keeps_same_screen():
    ready_pygame()
    game = ElfGame(Journey(None, 5, "hunter"), ED)
    game.journey.start(4)
    game.battle()
    screen = game.scene
    for _ in range(35):
        screen.update(.05)
    esc = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)
    screen.handle(esc)
    assert game.scene is not screen
    paint(game.scene)
    game.scene.handle(esc)
    assert game.scene is screen


def test_related_forms_and_summons():
    ready_pygame()
    game = ElfGame(Journey(None, 5), ED)
    game.heroes()
    surf = pygame.Surface((1280, 800))
    book = CardBook(game, "pyro")
    wood = next(c for c in book.pool if c.cid == "gp_wood")
    assert [c.cid for c in GroveInspector(game, wood).made()] == ["gp_core"]
    for hero, cid, expected in (("hunter", "gh_moon", "blood_moon_full"),
                                ("merc", "gm_press", "steel_press_3")):
        game.choose_hero(hero)
        reader = GroveInspector(game, game.card(cid))
        reader.draw(surf, (0, 0))
        assert reader.click(reader.form_rects[-1][0].center)
        assert cardface.active_illustration(reader.card, reader.state[4])[0] == expected
        assert reader.back() and not reader.state[4]
    game.choose_hero("pyro")
    reader = GroveInspector(game, game.card("gp_triad"))
    reader.draw(surf, (0, 0))
    assert len(reader.made_rects) == 3
    reader.click(reader.made_rects[0][0].center)
    assert reader.card.cid == "t_spirit_ember"
    assert [c.rank for c in reader.made()] == [2, 3]
    assert reader.back() and reader.card.cid == "gp_triad"


def test_compact_text_preserves_forecast(monkeypatch):
    monkeypatch.setattr(cardart, "grove_frames", True)
    assert cardart.compact_rules("Нанести @{9} урона. Взять {2} карты.") == "Урон @{9}. *Добор* {2}."


@pytest.mark.parametrize("angle,tilt", [(29, (1, -.9)), (-36, (-1, .9)), (180, (0, 0)), (0, (0, 0))])
def test_hand_shadow_matches_rotated_silhouette(angle, tilt):
    from deck.hand import HandView
    ready_pygame()
    hand = HandView((180, 270), (0, 0), (0, 0))
    face = pygame.Surface((384, 576), pygame.SRCALPHA)
    pygame.draw.rect(face, "white", face.get_rect(), border_radius=18)
    pygame.draw.circle(face, (0,0,0,0), (80, 80), 50)
    img, shadow = hand.project_card(face, angle, .48, tilt)
    assert img.get_size() == shadow.get_size()
    a, b = pygame.mask.from_surface(img), pygame.mask.from_surface(shadow)
    assert a.overlap_area(b, (0, 0)) > .98 * max(a.count(), b.count())
    assert hand.project_card(face, angle, .48, tilt)[0] is img


@pytest.mark.parametrize("angle,tilt", [(29, (1, -.9)), (-36, (-1, .9)), (173, (.7, .8))])
def test_glow_follows_card_edges(angle, tilt):
    from deck import gfx as G
    from deck.hand import HandView
    ready_pygame()
    canvas = G.Canvas(pygame.Surface((1280, 800)))
    hand = HandView((180, 270), (0, 0), (0, 0))
    args = ((512, 768), (640, 400), angle, .48, tilt)
    hand.draw_light(canvas, *args, (255, 188, 74), 255)
    for distance, inside in ((.5, True), (.72, False)):
        points = ((distance, 0), (-distance, 0), (0, distance), (0, -distance))
        for p in G.card_points(canvas, *args, points):
            assert (canvas.native.get_at((round(p.x), round(p.y))).r > 40) == inside


def test_matte_preserves_opaque_and_alpha():
    s = pygame.Surface((3, 1), pygame.SRCALPHA)
    s.set_at((0, 0), (250, 12, 244, 83))
    s.set_at((1, 0), (195, 40, 185, 255))
    s.set_at((2, 0), (243, 163, 101, 144))
    cardart.clean_matte(s)
    assert s.get_at((0, 0)) == (18, 12, 12, 83)
    assert s.get_at((1, 0)) == (195, 40, 185, 255)
    assert s.get_at((2, 0)) == (243, 163, 101, 144)


def test_moon_thresholds_and_actual_bleed_only():
    _, b = make_battle("hunter", ["gh_moon", "gh_barb"], energy=15)
    moon = held(b, "gh_moon")
    for i in range(7):
        if i:
            if i > 1:
                b.receive_card(M.Card("gh_barb", b.run.defs))
            play(b, "gh_barb", b.foes()[0])
        assert b.techniques.moon == i
        art = cardface.active_illustration(moon, b.lit(moon))[0]
        assert art == ("blood_moon", "blood_moon_half", "blood_moon_full")[i//3]
        assert moon.d["main"]["target"] == ("self" if i == 6 else "enemy")
        assert bool(moon.d["main"].get("line")) == (3 <= i < 6)
    target = b.foes()[0]
    before = target.ds["bleed"]
    effects = {}
    preview = forecast_play(b, moon, "main", b.hero, effects=effects)
    assert effects["moon"] == 6 and target.ds["bleed"] == before
    hp = target.hp
    play(b, "gh_moon")
    assert target.ds["bleed"] == before == hp - target.hp == preview[b.c.units.index(target)][0]
    assert moon not in b.hand


def test_moon_line_counts_once_and_full_kill_returns():
    _, b = make_battle("hunter", ["gh_moon", "gh_broadheads", "gh_barb"], energy=3)
    a, z = b.foes()[:2]
    put(b, b.hero, (1, 3))
    put(b, a, (2, 3))
    put(b, z, (3, 3))
    play(b, "gh_broadheads")
    play(b, "arrow_blood", a)
    play(b, "arrow_blood", z)
    play(b, "gh_barb", a)
    assert b.techniques.moon == 3 and b.energy == 3
    before = [f.ds["bleed"] for f in (a, z)]
    play(b, "gh_moon", a)
    assert b.techniques.moon == 4
    assert [f.ds["bleed"] for f in (a, z)] == [n + 4 for n in before]
    moon = next(c for c in b.used if c.cid == "gh_moon")
    b.used.remove(moon)
    b.techniques.moon = 6
    b.receive_card(moon)
    b.energy = 2
    a.hp = 1
    z.shield = 20
    hp = z.hp
    effects = {}
    forecast_play(b, moon, "main", b.hero, effects=effects)
    assert a.alive and moon.name in effects["returned"]
    play(b, "gh_moon")
    assert not a.alive and moon in b.hand and z.shield == 20
    assert hp - z.hp == z.ds["bleed"] == before[1] + 4


def test_enemy_movement_forced_or_voluntary_and_early_death():
    _, b = make_battle("hunter", ["gh_field_9"])
    a = b.foes()[0]
    put(b, b.hero, (1, 3))
    put(b, a, (2, 3))
    for i, unit in enumerate(b.foes()[1:]):
        put(b, unit, (6, 2+i))
    a.shield = 30
    forecast = forecast_play(b, held(b, "gh_field_9"), "main", a)
    play(b, "gh_field_9", a)
    assert a.cell == (4, 3) and a.ds["bleed"] == 3 and a.shield == 30
    assert 100-a.hp == forecast[b.c.units.index(a)][0] == 4
    finish(b.walk(a, [(3, 3)]))
    assert a.hp == 94 and a.ds["bleed"] == 3
    a.hp = 1
    finish(b.push(b.hero, a, 3))
    assert not a.alive and a.cell == (4, 3)


def test_blood_trail_and_poison_conversion():
    _, b = make_battle("hunter", ["gh_blood_scent", "gh_step", "gh_field_27", "gh_septic_shot"])
    a = b.foes()[0]
    play(b, "gh_blood_scent", a)
    play(b, "gh_step")
    assert a.ds["bleed"] == 2 + b.walked * 2
    before = a.ds["bleed"]
    a.ds["poison"] = 7
    play(b, "gh_field_27", a)
    assert (a.ds["bleed"], a.ds["poison"]) == (before + 6, 4)
    play(b, "gh_septic_shot", a)
    assert a.ds["poison"] == 10 + before


def test_blood_chain_and_shared_wounds():
    _, b = make_battle("hunter", ["gh_barb", "gh_barb", "gh_red_echo"], energy=3)
    a = b.foes()[0]
    play(b, "gh_barb", a)
    play(b, "gh_barb", a)
    assert b.energy == 1 and b.techniques.moon == 3
    assert any(c.cid == "gh_red_echo" for c in b.used)
    _, b = make_battle("hunter", ["gh_barb", "gh_field_29"], energy=3)
    a, z = b.foes()[:2]
    play(b, "gh_barb", a)
    play(b, "gh_field_29", a)
    assert b.techniques.links == [a, z] and b.techniques.moon == 2
    assert a.ds["bleed"] == z.ds["bleed"] == 3


@pytest.mark.parametrize("hero,cid", [("hunter", "gh_seeker"), ("merc", "gm_hatchet")])
def test_trophy_self_kill_discard_and_used(hero, cid):
    _, b = make_battle(hero, [cid])
    a = b.foes()[0]
    a.hp = 1
    c = held(b, cid)
    extra = M.Card(cid, b.run.defs)
    b.discard.append(extra)
    effects = {}
    forecast_play(b, c, "main", a, effects=effects)
    assert len(effects["returned"]) == 2 and extra in b.discard
    play(b, cid, a)
    assert b.hand.count(c) == b.hand.count(extra) == 1
    assert c not in b.used and extra not in b.discard


def test_inspiration_only_real_extra_draw():
    _, b = make_battle("merc", ["gm_nick", "gm_guard"])
    c = held(b, "gm_nick")
    assert c.uid not in b.techniques.inspired
    b.hand.remove(c)
    b.receive_card(c)
    assert c.uid not in b.techniques.inspired
    b.hand.remove(c)
    b.draw_pile.append(c)
    b.draw(1)
    assert ("if", 0) in b.lit(c)
    a = b.foes()[0]
    play(b, "gm_nick", a)
    assert a.ds["fracture"] == 2 and a.ds["bleed"] == 4
    assert c.uid not in b.techniques.inspired


def test_link_and_lead_preview_matches_hand():
    b = elf_fight()
    source, quiet, other, lead = b.hand = [
        b.token(cid) for cid in ("f_wings", "f_chase", "f_twins", "e_guiding_star")]
    b.lead_discounts.add(lead.uid)
    effects = {}
    forecast_play(b, source, "main", b.hero, effects=effects)
    assert effects["lost_lead"] == [lead.name]
    assert effects["fae"] == b.garden.fae() + 2
    assert effects["links"] == [(quiet.name, True), (other.name, False)]
    assert lead.uid in b.lead_discounts and len(b.hand) == 4


def test_bleed_control_into_counter():
    _, b = make_battle("merc", ["gm_nick", "gm_chain", "gm_saw"], energy=4)
    target = b.foes()[0]
    play(b, "gm_nick", target)
    play(b, "gm_chain", target)
    assert target.ds["bleed"] == 4 and target.ds["fracture"] == 2
    hp = target.hp
    play(b, "gm_saw", target)
    assert hp - target.hp == 10 and b.hero.ds["counter"] == 1


def test_horn_applies_bleed_and_draws_card():
    _, b = make_battle("hunter", ["gh_horn", "gh_seeker", "gh_barb"])
    a = b.foes()[0]
    b.draw_pile.append(M.Card("gh_shot", b.run.defs))
    play(b, "gh_horn", a)
    assert a.ds["bleed"] == 3 and "gh_shot" in [c.cid for c in b.hand]
    assert "gh_horn" not in [c.cid for c in b.powers]
    play(b, "gh_seeker", a)
    assert a.hp == 92 and b.hero.ds["evasion"] == 0
