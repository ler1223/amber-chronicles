import pytest
import pygame

from deck import model as M
from deck.battle import finish
from deck.relic_choice import RelicChoice
from grove import content as C
from grove.combat import GroveBattle
from grove.run import Journey
from grove.trails import SCHOOLS
from sim.grid import cheb
from tests.test_expedition import ED
from tests.test_grove_run import move_foe_into_leaf_range


def test_grove_portraits_and_seals_have_dedicated_art():
    from deck import cardface as CF, seal_art
    from grove.imprints import SIGN_ART
    from grove.panels import ICONS
    from grove.run import Journey, SEALS

    j = Journey(None, seed=2)
    j.cleared = {1, 2, 3}
    j.start(4)
    cards = set(j.card_pool()) | set(C.CARDS)
    cards.update(k for k in j.run.defs if k.startswith("e_"))
    for cid in cards:
        spec = j.run.defs[cid]["ill"]
        assert spec[0] == "card_" + cid
        assert CF.illustration(spec, (65, 65)) is not None, cid
    assert set(ICONS) == set(SEALS) | set(SIGN_ART)
    assert len(set(ICONS.values())) == len(SEALS)      # знаки героя переиспользуют восковые оттиски печатей
    for key in (*SEALS, *SIGN_ART):
        icon = seal_art.icon(ICONS[key], 64)
        assert icon is not None, key
        assert icon.get_at((0, 0)).a == 0 and icon.get_at((32, 32)).a > 128, key


@pytest.mark.parametrize("size", [(960, 600), (1920, 1080), (2560, 1600)])
def test_reward_card_face_uses_window_pixels(monkeypatch, size):
    from deck import cardface as CF, gfx as G
    from grove.panels import draw_face

    j = Journey(None, seed=2)
    j.start()
    native = pygame.Surface(size)
    canvas = G.Canvas(native)
    tile = pygame.Rect(51, 311, 118, 177)
    dest = canvas.rect(tile)
    def picture(card, width):
        assert card is j.run.deck[0] and width == dest.w
        art = pygame.Surface(dest.size)
        art.set_at((0, 0), "red")
        art.set_at((dest.w-1, dest.h-1), "blue")
        return art
    monkeypatch.setattr(CF, "face", picture)
    draw_face(canvas, tile, j.run.deck[0])
    assert native.get_at(dest.topleft) == pygame.Color("red")
    assert native.get_at((dest.right-1, dest.bottom-1)) == pygame.Color("blue")


def battle(level=4):
    journey = Journey(None, seed=2)
    journey.cleared = {1, 2, 3}
    journey.start(level)
    combat = GroveBattle(ED, journey)
    combat.energy = 20
    return journey, combat


def add(b, cid):
    card = b.run.attach_card(M.Card(cid, b.run.defs))
    b.receive_card(card)
    return card


def mark(j, card, key, partner=None):
    j.marks.setdefault(card.uid, []).append({"key": key, "partner": partner.uid if partner else None})


def test_new_catalog_and_compatibility():
    j, _ = battle()
    assert set(C.CARDS) - {C.HOOK_WEAPON, C.UNIVERSAL, *C.HOOK_PARTS} <= set(j.card_pool())
    for level, cards, seals in zip((1, 2, 3), (C.GARDEN_CARDS, C.WEAVE_CARDS, C.FORGE_CARDS),
                                   (C.GARDEN_SEALS, C.WEAVE_SEALS, C.FORGE_SEALS)):
        j.start(level)
        assert set(cards) <= set(j.card_pool())
        assert set(cards) & set(j.offers())
        assert set(seals) <= set(SCHOOLS[level-1].seals)
        assert not set(C.FREE_CARDS) & set(j.card_pool())


def test_new_seed_scales_and_double_root_does_not_repeat():
    j, b = battle()
    seed = add(b, "g_burdock")
    mark(j, seed, "double_root")
    cell = b.targets(seed, "main")[0]
    finish(b.play(seed, "main", cell))
    plant = b.garden.plants[0]
    assert plant.name == "Семя репейника"
    foe = b.foes()[0]
    foe.cell = next(p for p in b.c.grid.cells if cheb(p, cell) == 1 and b.free(p))
    foe.hp = foe.max_hp = 50
    b.gain_fae(6)
    growth = b.garden.grow_plant(plant, 3)
    for event in growth:
        if isinstance(event, RelicChoice):
            try:
                growth.send(event.options[0][1])
            except StopIteration:
                pass
            break
    finish(growth)
    assert foe.hp == 38 and foe.ds["mark"] == 2
    copy, = b.garden.plants
    assert copy.growth == 0 and copy.grove_origin is None
    finish(b.garden.grow_plant(copy, 3))
    assert not b.garden.plants


def test_knot_keeps_instance_and_quietus_plays_with_partner_seal():
    j, b = battle(2)
    knot, veil = add(b, "g_knot"), add(b, "g_veil")
    stars = next(c for c in b.hand if c.cid == "e_twin_stars")
    leaf = next(c for c in b.hand if c.cid == "e_fallen_leaf")
    aim = next(c for c in b.hand if c.cid == "e_ariadne_thread")
    mark(j, leaf, "mute_knot", stars)
    move_foe_into_leaf_range(b)
    finish(b.play(knot, "main", veil))
    assert b.link_knots[veil.uid] == b.turn + 2
    energy = b.energy
    finish(b.play(stars, "main", b.hero))
    assert veil in b.hand and aim in b.discard and leaf in b.used
    assert b.energy == energy
    finish(b.end_turn())
    assert veil in b.hand and b.protect_from_link(veil)
    b.turn += 2
    assert not b.protect_from_link(veil)


def test_universal_part_prompts_for_recipe_and_weapon_inherits_its_seals():
    j, b = battle(3)
    hook, scythe = add(b, "g_hook"), add(b, "e_moon_scythe")
    mark(j, hook, "mold")
    mark(j, hook, "quench")
    b.hand.clear()
    for source, parts in ((hook, C.HOOK_PARTS), (scythe, ("e_part_scythe_arc", "e_part_scythe_blade"))):
        for cid in parts[:2]:
            add(b, cid).grove_blueprint = source
    grip = add(b, "g_grip")
    events = b.play(grip, "main", b.hero)
    selection = next(event for event in events if isinstance(event, RelicChoice))
    assert len(selection.options) == 2
    selected = next(value for label, value in selection.options if value[0] is hook)
    events.send(selected)
    finish(events)
    weapon = next(c for c in b.hand if c.cid == C.HOOK_WEAPON)
    assert weapon.grove_blueprint is hook and not any(c.cid == C.UNIVERSAL for c in b.hand)
    assert weapon.d["main"]["do"][-2:] == [{"op": "block", "n": 4}, {"op": "draw", "n": 1}]
    finish(b.garden.weapon_used(weapon))
    assert any(part.cid in C.HOOK_PARTS for part in b.hand)
    assert sum(c.cid in C.HOOK_PARTS for c in b.discard) == 2


@pytest.mark.parametrize("cid", ["g_seam", "g_stitch", "g_trial"])
def test_manual_attack_preview_scales(cid):
    _, b = battle()
    card = add(b, cid)
    before = b.damage_preview(card, "main")[0]
    b.gain_fae(6)
    assert b.damage_preview(card, "main")[0] == before + 6


def test_sewn_silence_uses_linked_attack_target():
    j, b = battle(2)
    aim, second = add(b, "g_stitch"), add(b, "g_seam")
    thread = next(c for c in b.hand if c.cid == "e_ariadne_thread")
    b.hand = [aim, second, thread]
    b.draw_pile.clear()
    b.discard.clear()
    mark(j, aim, "aim_thread")
    mark(j, thread, "sewn_silence")
    cells = [p for p in b.c.grid.cells if 1 <= cheb(p, b.hero.cell) <= 4 and b.free(p) and b.los(b.hero.cell, p)]
    near, far = sorted(cells, key=lambda p: cheb(p, b.hero.cell))[::len(cells)-1]
    first, chosen = b.foes()
    first.cell, chosen.cell = near, far
    for foe in b.foes():
        foe.hp = foe.max_hp = 100
    finish(b.play(aim, "main", chosen))
    assert first.hp == 100 and chosen.hp < 81
    assert thread in b.used and second in b.used and b.quietus_count == 2
