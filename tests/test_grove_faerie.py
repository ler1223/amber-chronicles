from types import SimpleNamespace
import pytest
from deck import model as M
from deck.battle import finish

from deck import cardface as CF
from grove.faerie_cards import CARDS
from grove.imprints import FOREST
from grove.content import UNIVERSAL, HOOK_PARTS, HOOK_WEAPON
from grove.voyage_battle import VoyageBattle
from tests.test_grove_voyage import draft, ED
from ui.grove_spells import cue


def fight():
    j, v = draft()
    v.s["active"] = []
    b = VoyageBattle(ED, j)
    b.energy = 20
    b.hero.ds["fae"] = 6
    b.hand = []
    enemy = b.foes()[0]
    enemy.hp = enemy.max_hp = 200
    b.c._place(
        enemy,
        next(
            t
            for t in b.c.grid.cells
            if b.free(t) and max(abs(x - y) for x, y in zip(t, b.hero.cell)) == 2 and b.los(b.hero.cell, t)
        ),
        0,
    )
    return b


def play(b, key, target=None):
    a = b.token("f_" + key)
    b.hand.append(a)
    finish(b.play(a, "main", target or b.targets(a, "main")[0]))
    assert a.uses
    return a


@pytest.mark.parametrize("key", CARDS)
def test_forest_cards(key):
    b = fight()
    assert key in b.journey.catalogue()
    assert CF.illustration(CARDS[key]["ill"], (65, 65))
    b.garden.summon_beast("wolf")
    a = b.token(key)
    b.hand = [a, b.token(UNIVERSAL), b.token("e_basic_defense"), b.token("e_moon_arrow")]
    if key == "f_salvage":
        b.hand[1].grove_parts = [UNIVERSAL]
        b.hand[1].components = [b.token(UNIVERSAL)]
    ts = b.targets(a, "main")
    t = tuple(ts[:2]) if key == "f_twins" else ts[0]
    finish(b.play(a, "main", t))
    assert a.uses
    for p in b.garden.growing():
        finish(b.garden.grow_plant(p, 2))
    finish(b.end_turn())


def test_animations():
    signatures = set()
    for k in [*CARDS, *FOREST]:
        v = SimpleNamespace(elf_particles=None, vfx=SimpleNamespace(after=lambda t, cb: cb()))
        cue(v, dict(spell=k, cell=(1, 1), dest=(3, 3)))
        ps = v.elf_particles
        assert ps.n > 0
        signature = tuple(getattr(ps, field)[: ps.n].tobytes() for field in ("x", "y", "z", "pal"))
        assert signature not in signatures, k
        signatures.add(signature)


def test_growing_detail_rebuild():
    b = fight()
    play(b, "grip")
    part = b.hand[0]
    for _ in range(3):
        b.advance()
    source = b.token("g_hook")
    for cid in HOOK_PARTS[:2]:
        c = b.token(cid)
        c.grove_blueprint = source
        b.hand.append(c)
    finish(b.garden.flush_assemblies())
    w = next(c for c in b.hand if c.cid == HOOK_WEAPON)
    assert w.stage == 3 and b.bonus[w.uid] == 5
    assert len(b.half) == 1
    play(b, "salvage", w)
    for c in w.components:
        b.recover(c)
    finish(b.garden.flush_assemblies())
    rebuilt = next(c for c in b.hand if getattr(c, "rebuilt", False))
    assert b.multiplier(rebuilt) == 1.5
    assert rebuilt not in b.targets(b.token("f_salvage"), "main")


def test_bonds_once():
    b = fight()
    a, c = b.token("e_basic_defense"), b.token("e_basic_defense")
    b.hand = [a, c]
    play(b, "twins", (a, c))
    b.hand.remove(c)
    b.draw_pile.append(c)
    b.energy = 1
    finish(b.play(a, "main", b.hero))
    assert c.uses == 1 and a.uses == 1 and b.energy == 0
    assert c in b.used and b.depth == 0


def test_rebirth():
    b = fight()
    play(b, "migration")
    u = b.garden.summon_beast("wolf")
    b.die(u)
    plant = b.garden.plants[0]
    finish(b.garden.grow_plant(plant, 2))
    assert u.alive and u.hp == u.max_hp // 2
    b.die(u)
    assert not b.garden.plants


def test_grove_companions_have_attacks_and_move_to_enemies():
    b = fight()
    foe = b.foes()[0]
    bug = b.garden.companion("hopper", "Кузнечик", 14)
    magpie = b.garden.companion("magpie", "Сорока", 11)
    assert bug.dmg > 0 and magpie.dmg > 0
    spot = next(p for p in b.c.grid.in_radius(foe.cell, 1)
                if p != foe.cell and b.free(p))
    b.c._place(bug, spot, 0)
    hp = foe.hp
    finish(b.garden.end_turn())
    assert foe.hp < hp


def test_snare():
    b = fight()
    p = b.token(UNIVERSAL)
    b.hand.append(p)
    play(b, "snare")
    pos = next(iter(b.snares))
    foe = b.foes()[0]
    b._enter(foe, pos)
    assert foe.ds["root"] and p in b.hand and not b.snares


def test_song_leaf_and_weave():
    b = fight()
    play(b, "song")
    play(b, "shuttle")
    leaf = b.token("f_leaf")
    b.hand.append(leaf)
    play(b, "wings")
    assert leaf.uses and leaf is b.draw_pile[-1] and b.woven
    assert any(c.cid == UNIVERSAL for c in b.hand)
    finish(b.forest_start())
    assert any(c.cid == "f_leaf" and c.cost == 0 for c in b.hand)


def test_queen_first_wish_and_eclipse():
    b = fight()
    b.hero.ds["fae"] = 1
    eclipse, queen = b.token("e_eclipse"), b.token("f_queen")
    b.hand = [eclipse, queen]
    b.energy = 4
    assert not b.targets(queen, "main")
    finish(b.play(eclipse, "main", b.hero))
    assert b.garden.fae() >= 3 and b.targets(queen, "main")
    before = b.hero.shield
    finish(b.play(queen, "main", b.hero))
    assert b.hero.shield >= before + 6 and b.energy == 1


def test_queen():
    j, v = draft()
    q = v.r.attach_card(M.Card("f_queen", v.r.defs))
    v.r.deck.append(q)
    v.r.album.append(q)
    b = VoyageBattle(ED, j)
    b.hero.ds["fae"] = b.fae_cap()
    assert b.fae_cap() == 16
    b.energy = 5
    b.garden.summon_beast("wolf")
    b.hand = [q, b.token("e_basic_defense")]
    b.discard = [b.token("e_basic_move")]
    finish(b.play(q, "main", b.hero))
    assert q in b.exhaust and b.garden.fae() == 1 and len(b.hand) == 5


@pytest.mark.parametrize("key", FOREST)
def test_runes(key):
    from deck.relic_choice import RelicChoice

    j, v = draft()
    v.s["active"] = []
    host, peer = v.r.deck[4:6]
    v.s["stock"] = [key]
    v.install(host, key, peer if key == "star_wax" else None)
    b = VoyageBattle(ED, j)
    b.hand = [host, peer]
    b.energy = 5
    b.hero.ds["fae"] = 6
    if key == "sprouting":
        b.advance()
        assert b.multiplier(host) == 1.25
    if key == "homing":
        b.hand.remove(host)
        b.discard.append(host)
        b.recover(host)
        assert b.garden.fae() == 8 and b.effective_cost(host) == 0
    before = b.hero.shield
    gen = b.play(host, "main", b.hero)
    if key == "nesting":
        extra = b.token("e_moon_arrow")
        b.hand.append(extra)
        choice = next(e for e in gen if isinstance(e, RelicChoice))
        assert any(c is peer for _, c in choice.options)
        try:
            gen.send(peer)
        except StopIteration:
            pass
    finish(gen)
    if key == "nesting":
        assert peer in b.seeds and peer not in b.hand
        finish(b.forest_start())
        assert peer.uses
    if key == "moon_echo":
        assert b.hero.shield - before >= 9
    if key == "star_wax":
        assert peer.uses == 1
    if key == "heirloom":
        assert b.bonus[peer.uid] == 4 and "retain" in M.card_rules(peer.d)


def test_legendary_save(tmp_path):
    from grove.run import Journey
    from grove.voyage import Voyage

    j, v = draft(path=tmp_path / "save.json")
    v.s["packs"] = []
    v.give_pack(4, "plain")
    pack = v.reveal(0)
    i = next(i for i, row in enumerate(pack["items"]) if row["cid"] in ("f_twins", "f_queen", "f_equinox"))
    v.collect(0, [i])
    card = v.r.album[-1]
    v.change(card)
    loaded = Journey(j.path)
    c = loaded.run.deck[-1]
    assert c.cid == card.cid and c.rarity == 5 and c.rarity_name == "Легендарная"
    assert Voyage(loaded).keys(c)


def test_stored_cast_and_flower_no_energy():
    b = fight()
    plant = play(b, "twinflower")
    g = b.garden
    flower = g.plants[0]
    finish(g.grow_plant(flower, 2))
    assert flower.mature
    leaf = b.token("f_leaf")
    b.hand.append(leaf)
    play(b, "seed")
    stored = next(p for p in g.plants if p is not flower)
    b.energy = 0
    foe = b.foes()[0]
    b.c._place(
        foe,
        next(
            t
            for t in b.c.grid.cells
            if b.free(t)
            and b.los(stored.cell, t)
            and b.los(flower.cell, t)
            and max(abs(x - y) for x, y in zip(t, stored.cell)) < 5
            and max(abs(x - y) for x, y in zip(t, flower.cell)) < 5
        ),
        0,
    )
    before = b.played
    finish(g.grow_plant(stored, 2))
    assert b.played == before + 2 and leaf.uses == 1
    assert b.energy == 0 and b.depth == 0


def test_full_fairy_flight():
    import pygame
    from deck.elf_flight import FaeFlight

    flight = FaeFlight(0)
    flight.set_count(16)
    rect = pygame.Rect(100, 100, 64, 64)
    assert len({flight._position(i, rect, 0.5) for i in range(16)}) == 16
    flight.set_count(0)
    flight.update(1, (80, 80))
    assert not flight.departures


def test_power_growth_does_not_loop():
    b = fight()
    play(b, "heart")
    g = b.garden
    plants = [g.spawn_plant("world_tree", p) for p in [p for p in b.c.grid.cells if b.free(p)][:3]]
    finish(g.grow_plant(plants[0]))
    assert [p.growth for p in plants] == [1, 1, 1]


def test_equinox_halves_assemble_blade_and_spend_sparks():
    b = fight()
    enemy = b.foes()[0]
    spot = next(t for t in b.c.grid.cells if b.free(t)
                and max(abs(x - y) for x, y in zip(t, b.hero.cell)) == 1)
    b.c._place(enemy, spot, 0)
    eq = b.token("f_equinox")
    strike = b.token("strike")
    b.hand = [eq, strike]
    finish(b.play(eq, "main", b.targets(eq, "main")[0]))
    assert b.equinox
    assert {c.cid for c in b.hand if c.cid.startswith("f_equinox_")} == {
        "f_equinox_light", "f_equinox_dark", "f_equinox_spark"}
    assert b.hero.shield == 2
    hp = enemy.hp
    finish(b.play(strike, "main", enemy))
    assert enemy.hp == hp - 6 - 2
    blade = next(c for c in b.hand if c.cid == "f_equinox_blade")
    assert blade.equinox_sparks == 2
    assert not any(c.cid in ("f_equinox_light", "f_equinox_dark", "f_equinox_spark") for c in b.hand)
    hp = enemy.hp
    finish(b.play(blade, "main", enemy))
    assert hp - enemy.hp == 4 + 3 * 2


def test_forms_duplicate_in_voyage_battle():
    b = fight()
    dual = b.token("n_dual_form")
    seed = b.token("n_form_seed")
    b.hand = [dual, seed]
    finish(b.play(dual, "main", b.hero))
    finish(b.play(seed, "main", b.hero))
    assert sum(c.cid == "n_form_circle" for c in b.hand) == 4


def test_equinox_halves_cap_triggers_per_turn():
    b = fight()
    eq = b.token("f_equinox")
    skills = [b.token("brace") for _ in range(3)]
    b.hand = [eq, *skills]
    finish(b.play(eq, "main", b.targets(eq, "main")[0]))
    assert b.hero.shield == 2
    assert sum(c.cid == "f_equinox_spark" for c in b.hand) == 1
    finish(b.play(skills[0], "main", b.hero))
    assert b.hero.shield == 10
    assert sum(c.cid == "f_equinox_spark" for c in b.hand) == 2
    finish(b.play(skills[1], "main", b.hero))
    assert b.hero.shield == 16
    assert sum(c.cid == "f_equinox_spark" for c in b.hand) == 2
