"""Эльф: феи, пороги, растения, прививки, звери и сборка оружия."""
import pygame

from deck import model as M
from deck.battle import finish
from deck.game import DescentGame
from deck.ui import BattleScreen, Inspector, full_card_text
from test_deck import card, hero_battle, put
from tests.test_expedition import ED


def test_elf_starts_with_fae_starter_and_mechanic():
    b, run = hero_battle("elf")
    assert b.mech == "fae"
    assert run.hero_name == "Эльф"
    assert [c.cid for c in run.deck] == [
        "e_basic_attack", "e_basic_attack", "e_basic_attack",
        "e_basic_defense", "e_basic_defense", "e_basic_defense",
        "e_basic_move", "e_basic_move", "e_call_fae", "e_firefly",
        "e_moon_arrow", "e_moon_shield",
    ]
    assert b.hero.ds["fae"] == 0


def test_elf_insights_have_five_named_distinct_branches():
    import json
    run = M.Run(seed=1, hero="elf")
    for cid, d in run.defs.items():
        if not cid.startswith("e_") or d.get("token"):
            continue
        opts = d["growth"][0]["options"]
        assert len(opts) == 5, cid
        assert all(not o["label"].startswith("mod_") for o in opts), cid
        assert len({json.dumps(o["main"], sort_keys=True, ensure_ascii=False) for o in opts}) == 5, cid


def test_elf_fae_gain_and_burn_use_dedicated_text_tokens():
    run = M.Run(seed=1, hero="elf")
    call = M.Card("e_call_fae", run.defs)
    arrow = M.Card("e_moon_arrow", run.defs)
    shield = M.Card("e_moon_shield", run.defs)
    assert "^+2" in M.phrase(call.d["main"])
    assert "Усиление" not in M.card_extras(call.d)            # генератор не тратит фей
    assert "^-3" in M.card_extras(arrow.d)
    assert "^-2" in M.card_extras(shield.d)


def test_full_card_text_keeps_long_descriptions_and_extras():
    run = M.Run(seed=1, hero="elf")
    txt = full_card_text(M.Card("e_thorn_seed", run.defs))
    assert "Усиление" in txt and "созревании" in txt
    assert "…" not in txt
    assert txt.endswith(".")


def test_full_description_panel_only_for_clipped_cards():
    run = M.Run(seed=1, hero="elf")
    seed = run.defs["e_thorn_seed"]
    main = dict(seed["main"], do=seed["main"]["do"] + [
        {"op": "note", "text": "При созревании семя выпускает колючие побеги. " * 18},
    ])
    defs = dict(run.defs, e_test_clipped_seed=dict(seed, main=main))
    long_card = Inspector(M.Card("e_test_clipped_seed", defs), pinned=True)
    short_card = Inspector(M.Card("e_moon_arrow", run.defs), pinned=True)
    assert any(name == "Полное описание" for name, _, _ in long_card.panels())
    assert not any(name == "Полное описание" for name, _, _ in short_card.panels())


def test_fae_does_not_scale_card_draw():
    run = M.Run(seed=1, hero="elf")
    fae_conditions = {"fae", "fae_min", "fae_before"}
    for cid, d in run.defs.items():
        if not cid.startswith("e_") or d.get("token"):
            continue
        mains = [d["main"]] + [o["main"] for tier in d.get("growth", []) for o in tier.get("options", [])]
        for main in mains:
            assert "draw" not in (main.get("fae_bonus") or {}), cid
            for cond in main.get("if", []):
                if (cond.get("when") or {}).get("k") in fae_conditions:
                    assert all(op.get("op") != "draw" for op in cond.get("do", [])), cid


def test_plant_cards_have_exhaust_2_or_3_by_rarity():
    run = M.Run(seed=1, hero="elf")
    for cid, d in run.defs.items():
        if "plant" not in M.card_tag_ids(d) or "unactivatable" in M.card_rules(d):
            continue
        want = "exhaust_3" if d.get("rarity") == 3 else "exhaust_2"
        assert want in M.card_tag_ids(d), cid
    assert "Изгнание 2" in full_card_text(M.Card("e_moon_moss", run.defs))


def test_plant_cards_exhaust_after_their_limit():
    b, _ = hero_battle("elf")
    b.energy = 99
    seed = card(b, "e_thorn_seed")
    for i in range(2):
        spots = b.targets(seed, "main")
        finish(b.play(seed, "main", spots[0]))
        if i == 0:
            assert seed not in b.exhaust
            b.hand.append(seed)
    assert seed in b.exhaust

    b, _ = hero_battle("elf")
    b.energy = 99
    tree = card(b, "e_world_tree")
    for i in range(3):
        spots = b.targets(tree, "main")
        finish(b.play(tree, "main", spots[0]))
        if i < 2:
            assert tree not in b.exhaust
            b.hand.append(tree)
    assert tree in b.exhaust


def test_card_face_cache_does_not_mix_text_and_underlay():
    from deck import cardart
    run = M.Run(seed=1, hero="elf")
    card = M.Card("e_moon_moss", run.defs)
    cardart._faces.clear()
    under = cardart.compose(card, _under=True)
    full = cardart.compose(card)
    assert under is not full


def test_generator_cards_do_not_burn_fae_at_the_threshold():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    h.ds["fae"] = 6
    finish(b.play(card(b, "e_firefly"), "main", h))
    assert h.ds["fae"] == 7                                   # +1, траты нет


def test_elf_uses_its_own_high_detail_hero_sprite():
    b, run = hero_battle("elf")
    assert run.hero.get("art_sprite") == "elf"
    assert getattr(b.hero, "art_sprite", b.hero.proto.get("path")) == "elf"
    from ui import settings as S
    from ui.sprites import SpriteBank
    old = S.SETTINGS.get("sprite_res", 32)
    try:
        S.SETTINGS["sprite_res"] = 128
        img = SpriteBank().get(["elf"], "elf", (200, 200, 200))
        assert img.get_height() == 64 and img.get_width() > 0
        game = DescentGame(seed=1, gd=ED)
        game.run = run
        view = BattleScreen(game, b).view
        assert view.sprite_of(b.hero, full_resolution=True).get_size() == (128, 128)
    finally:
        S.SETTINGS["sprite_res"] = old


def test_elf_skips_the_starter_deck_picker():
    game = DescentGame(seed=1, gd=ED)
    game.open_starter("elf")
    assert game.run is not None and game.run.hero_id == "elf"
    assert game.scene.__class__.__name__ == "MapScreen"


def test_basic_elf_cards_are_stronger_and_scale_with_fae():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    attack = card(b, "e_basic_attack")
    hp = foe.hp
    finish(b.play(attack, "main", foe))
    assert hp - foe.hp == 5
    h.ds["fae"] = 4
    attack = card(b, "e_basic_attack")
    hp = foe.hp
    finish(b.play(attack, "main", foe))
    assert hp - foe.hp == 7                               # 5 + 2 пассивно; порога 6 нет
    assert h.ds["fae"] == 4

    h.ds["fae"] = 0
    defense = card(b, "e_basic_defense")
    finish(b.play(defense, "main", h))
    assert h.shield == 6
    h.ds["fae"] = 4
    defense = card(b, "e_basic_defense")
    finish(b.play(defense, "main", h))
    assert h.shield == 14                                 # 6 + 8 пассивно; траты нет
    assert h.ds["fae"] == 4
    assert b.move_value(card(b, "e_basic_move").d["main"], "step") == 3


def test_basic_attack_and_defense_burn_fae_at_the_threshold():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    h.ds["fae"] = 6
    hp = foe.hp
    finish(b.play(card(b, "e_basic_attack"), "main", foe))
    assert hp - foe.hp == 17                                  # 5 + 3 пассивно + 3×3
    assert h.ds["fae"] == 3

    h.ds["fae"] = 6
    before = h.shield
    finish(b.play(card(b, "e_basic_defense"), "main", h))
    assert h.shield - before == 13                            # 6 + 3 пассивно + 2×2
    assert h.ds["fae"] == 4


def test_fae_gain_event_is_drawn_by_battle_screen_without_crashing():
    game = DescentGame(seed=1, gd=ED)
    battle, game.run = hero_battle("elf")
    screen = BattleScreen(game, battle)
    battle.gain_fae(2)
    screen.update(1 / 60)
    assert battle.hero.ds["fae"] == 2
    assert len(screen.fae_flight.arrivals) == 2
    assert screen.view.elf_particles.n > 0
    battle.spend_fae(2)
    screen.pump()
    particles = screen.view.elf_particles
    falling = particles.grav[:particles.n] > 5
    assert falling.sum() >= 48
    assert particles.vx[:particles.n][falling].mean() > 0


def test_each_plant_growth_stage_has_a_distinct_field_sprite():
    from pathlib import Path

    from deck.fae import PLANTS

    game = DescentGame(seed=1, gd=ED)
    battle, game.run = hero_battle("elf")
    screen = BattleScreen(game, battle)
    cells = [cell for cell in battle.c.grid.cells if battle.free(cell)]
    for sid, cell in zip(PLANTS, cells, strict=False):
        plant = battle.garden.spawn_plant(sid, cell)
        required = PLANTS[sid]["grow"]
        frames = set()
        for level in range(required + 1):
            assert Path(f"assets/sprites/elf_plants/{sid}_{level}.png").is_file()
            plant.growth = level
            frames.add(pygame.image.tobytes(screen.view.sprite_of(plant), "RGBA"))
        assert len(frames) == required + 1
    assert len(battle.garden.plants) == len(PLANTS)

    plant = battle.garden.plants[0]
    finish(battle.garden.mature(plant))
    screen.pump()
    assert not plant.alive
    assert (plant, screen.PLANT_BLOOM_TIME) in screen.plant_blooms
    hedge = next(u for u in battle.garden.plants if u.plant_id == "living_hedge")
    mature_art = screen.view.sprite_of(hedge)
    finish(battle.garden.mature(hedge))
    wall_art = screen.view.sprite_of(battle.garden.walls[-1])
    assert pygame.image.tobytes(mature_art, "RGBA") == pygame.image.tobytes(wall_art, "RGBA")


def test_fae_flight_tracks_gains_spends_and_thresholds(monkeypatch):
    from deck import skin
    from ui import settings

    game = DescentGame(seed=1, gd=ED)
    battle, game.run = hero_battle("elf")
    screen = BattleScreen(game, battle)
    screen.pump()
    battle.gain_fae(5)
    battle.gain_fae(4)
    battle.spend_fae(3)
    screen.pump()
    flight = screen.fae_flight
    assert len(flight.arrivals) == battle.garden.fae() == 6
    assert len(flight.departures) == 3
    assert [threshold for _, threshold in flight.waves] == [6, 8]
    assert flight.waves[0][0] < flight.waves[1][0]
    flight.update(.04, (150, 160))
    flight.update(.04, (154, 160))
    assert flight.trail.x < 0
    flight.update(1.0, (154, 160))
    assert not flight.departures and not flight.waves
    hero = pygame.Rect(120, 100, 64, 64)
    for theme in ("grove", "moon"):
        monkeypatch.setitem(settings.SETTINGS, "elf_theme", theme)
        sk = skin.use("elf")
        frames = [sk.art(f"fae_flight_{i}") for i in range(4)]
        assert len({pygame.image.tobytes(frame, "RGBA") for frame in frames}) == 4
        surf = pygame.Surface((300, 210), pygame.SRCALPHA)
        flight.draw(surf, sk, hero, -1)
        assert surf.get_bounding_rect()
        assert not surf.subsurface(hero.inflate(-20, -8)).get_bounding_rect()
        halo = flight._halo(sk, 30, False)
        assert 0 < halo.get_at((5, 15)).a < halo.get_at((15, 15)).a


def test_elf_hud_themes_switch_and_render_energy(monkeypatch):
    from deck import elf_ui, skin
    from ui import settings

    frames = []
    for theme in ("grove", "moon"):
        monkeypatch.setitem(settings.SETTINGS, "elf_theme", theme)
        elf = skin.use("elf")
        assert elf.variant == theme
        assert all(elf.art(name) is not None for name in ("panel", "button", "fairy", "bud", "orb", "orb_mask"))
        def frame(energy, t=0):
            surf = pygame.Surface((120, 134), pygame.SRCALPHA)
            elf_ui.draw_energy(surf, elf, 60, 48, energy, 3, t=t)
            return pygame.image.tobytes(surf.subsurface((12, 0, 96, 92)), "RGBA")

        snapshots = [frame(energy) for energy in range(4)]
        assert len(set(snapshots)) == 4
        assert frame(0, 1) == snapshots[0]
        assert frame(2, 1) != snapshots[2]
        assert frame(3, 1) != snapshots[3]
        frames.append(snapshots[2])
    assert frames[0] != frames[1]


def test_elf_hud_energy_level_eases_after_spend_and_refill(monkeypatch):
    game = DescentGame(seed=1, gd=ED)
    battle, game.run = hero_battle("elf")
    screen = BattleScreen(game, battle)
    monkeypatch.setattr(screen, "ready", lambda: True)
    assert screen.shown_energy == 1
    battle.energy = 0
    screen.update(1 / 60)
    assert 0 < screen.shown_energy < 1
    for _ in range(40):
        screen.update(1 / 60)
    assert screen.shown_energy == 0
    battle.energy = battle.max_energy
    screen.update(1 / 60)
    assert 0 < screen.shown_energy < 1
    for _ in range(40):
        screen.update(1 / 60)
    assert screen.shown_energy == 1


def test_fae_are_capped_and_excess_becomes_shield():
    b, _ = hero_battle("elf")
    b.gain_fae(12)
    assert b.hero.ds["fae"] == 10
    assert b.hero.shield == 2


def test_moon_arrow_scales_from_current_fae_and_has_line_threshold():
    b, _ = hero_battle("elf")
    h = b.hero
    h.ds["fae"] = 5
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    arrow = card(b, "e_moon_arrow")
    hp = foe.hp
    finish(b.play(arrow, "main", foe))
    assert hp - foe.hp == 11                               # 6 + 5 пассивно; порог ещё не достигнут
    assert h.ds["fae"] == 5
    h.ds["fae"] = 6
    assert b.line_only(arrow.d["main"])


def test_moon_arrow_pierces_the_whole_line_at_the_threshold():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    first, second = b.foes()[:2]
    put(b, first, (h.cell[0] + 1, h.cell[1]))
    put(b, second, (h.cell[0] + 2, h.cell[1]))
    first.hp = first.max_hp = 200
    second.hp = second.max_hp = 200
    hp1, hp2 = first.hp, second.hp
    h.ds["fae"] = 6
    finish(b.play(card(b, "e_moon_arrow"), "main", first))
    assert hp1 - first.hp == 21 and hp2 - second.hp == 21
    assert h.ds["fae"] == 3

    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    first, second = b.foes()[:2]
    put(b, first, (h.cell[0] + 1, h.cell[1]))
    put(b, second, (h.cell[0] + 2, h.cell[1]))
    second.hp = second.max_hp = 200
    hp2 = second.hp
    h.ds["fae"] = 5
    finish(b.play(card(b, "e_moon_arrow"), "main", first))
    assert second.hp == hp2                                # до порога — только цель


def test_moon_arrow_waits_for_the_projectile_without_a_lunge():
    game = DescentGame(seed=1, gd=ED)
    b, game.run = hero_battle("elf")
    b.energy = 9
    h = b.hero
    h.ds["fae"] = 6
    first, second = b.foes()[:2]
    put(b, first, (h.cell[0] + 1, h.cell[1]))
    put(b, second, (h.cell[0] + 2, h.cell[1]))
    first.hp = first.max_hp = second.hp = second.max_hp = 200
    arrow = card(b, "e_moon_arrow")
    screen = BattleScreen(game, b)
    screen.pump()
    play = b.play(arrow, "main", first)
    for step in play:
        if step[0] == "impact":
            break
    else:
        raise AssertionError("Moon arrow did not emit a projectile")
    assert first.hp == second.hp == 200
    shot = next(e for e in b.c.events if e["t"] == "skill")
    assert shot["target"] is second and shot["effect_only"]
    assert shot["empowered"] and shot["line"] == (first.cell,)
    duration = screen.pump()
    assert .26 <= duration < .34
    vfx = screen.view.vfx
    projectile = next(p for p in vfx.props if p.name == "arrow_ice")
    assert projectile.opaque
    assert 29 <= projectile.scale * screen.view.props["arrow_ice"].get_width() <= 45
    assert any(cue.kind == "slipstream" for cue in vfx.cues)
    vfx.update(duration + .02)
    assert any(cue.kind == "gust" and cue.life >= .5 for cue in vfx.cues)
    particles = screen.view.elf_particles
    assert particles.n > 30
    contact = (particles.grav[:particles.n] > 5).nonzero()[0]
    assert len(contact) > 0
    chip = contact[0]
    assert particles.vz[chip] > 0
    before = particles.vz[chip]
    particles.update(.05)
    assert particles.vz[chip] < before
    assert screen.view.anim(h).lunge == 0
    finish(play)
    assert first.hp < 200 and second.hp < 200


def test_plant_grows_each_turn_and_matures():
    b, _ = hero_battle("elf")
    b.energy = 9
    seed = card(b, "e_thorn_seed")
    spots = b.targets(seed, "main")
    assert spots
    finish(b.play(seed, "main", spots[0]))
    plant = b.garden.plants[0]
    assert plant.growth == 0
    finish(b.end_turn())
    assert plant.growth == 1
    finish(b.end_turn())
    assert plant.growth == 2
    finish(b.end_turn())
    assert plant not in b.garden.plants


def test_attachment_gives_host_retain_and_triggers_after_each_main_card():
    b, _ = hero_battle("elf")
    h = b.hero
    host = card(b, "e_basic_attack")
    graft = card(b, "e_ivy_graft")
    finish(b.play(graft, "main", host))
    assert b.garden.attached(host)
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    finish(b.play(host, "main", foe))
    assert b.garden.attached(host)                            # прививка живёт до конца боя
    assert b.attach_reveal is not None and b.attach_reveal[0].cid == "e_ivy_graft"
    assert h.ds["fae"] == 2
    assert h.shield >= 4

    fae = h.ds["fae"]
    finish(b.garden.after_card(host, foe))
    assert b.garden.attached(host) and h.ds["fae"] == fae + 2


def test_graft_burst_consumes_itself_for_a_one_time_effect():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    host = card(b, "e_basic_attack")
    graft = M.Card("e_ivy_graft", b.run.defs, picks=[4])      # «Плющ-разрыв»
    b.hand.append(graft)
    finish(b.play(graft, "main", host))
    assert b.garden.attached(host)
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    finish(b.play(host, "main", foe))
    assert not b.garden.attached(host)                         # сгорела
    assert graft in b.exhaust                               # и больше не вернётся в этом бою
    assert h.shield >= 12 and h.ds["fae"] >= 2


def test_three_distinct_grafts_trigger_in_order_and_keep_their_slots():
    b, _ = hero_battle("elf")
    b.energy = 20
    host = card(b, "e_basic_defense")
    first = card(b, "e_symbiosis")
    second = M.Card("e_ivy_graft", b.run.defs, picks=[4])     # разовое сгорание
    b.hand.append(second)
    third = card(b, "e_moon_moss")
    finish(b.play(first, "main", host))
    duplicate = card(b, "e_symbiosis")
    assert host not in b.targets(duplicate, "main")
    finish(b.play(duplicate, "main", host))
    assert duplicate in b.hand
    finish(b.play(second, "main", host))
    finish(b.play(third, "main", host))
    fourth = card(b, "e_thorn_graft")
    assert host not in b.targets(fourth, "main")
    assert host.graft_slots == ("symbiosis", "ivy_graft", "moon_moss")

    finish(b.play(host, "main", b.hero))
    assert second in b.exhaust and host.graft_slots == ("symbiosis", None, "moon_moss")
    messages = [message[0] for message in b.log]
    assert messages.index("Прививка: Симбиоз") < messages.index("Прививка: Лунный мох")

    b.hand.append(host)
    finish(b.play(fourth, "main", host))
    assert host.graft_slots == ("symbiosis", "thorn_graft", "moon_moss")
    b.place_discarded_card(host)
    assert not host.graft_slots and not b.garden.attached(host)


def test_graft_foliage_overhangs_and_settles_without_moving_the_face():
    from deck import cardface as CF, graft_art as G

    _, run = hero_battle("elf")
    card = M.Card("e_basic_defense", run.defs)
    raw = CF.face(card)
    card.graft_slots = ("ivy_graft", "moon_moss", "parasite_flower")
    rest = G.decorate(raw, card)
    standard = raw.get_rect(topleft=(G.MARGIN, G.MARGIN))
    assert rest.get_bounding_rect().left < standard.left - 20
    assert rest.get_bounding_rect().right > standard.right + 20

    motion = G.GraftMotion()
    for _ in range(18):
        motion.update(1 / 60, 18)
    moving = G.decorate(raw, card, motion.angles)
    assert pygame.image.tobytes(moving, "RGBA") != pygame.image.tobytes(rest, "RGBA")
    for rect in (pygame.Rect(47, 51, 48, 43), pygame.Rect(105, 384, 300, 244)):
        area = rect.move(G.MARGIN, G.MARGIN)
        assert pygame.image.tobytes(moving.subsurface(area), "RGBA") == pygame.image.tobytes(
            raw.subsurface(rect), "RGBA")
    motion.update(1 / 60, 0)
    assert max(motion.angles) > 5
    for _ in range(105):
        motion.update(1 / 60, 0)
    assert max(map(abs, motion.angles)) < .2


def test_blueprint_scatters_parts_and_assembles_them_from_hand():
    b, _ = hero_battle("elf")
    b.energy = 9
    blueprint = card(b, "e_moon_scythe")
    finish(b.play(blueprint, "main", b.hero))
    parts = [c for c in b.draw_pile + b.discard if c.cid.startswith("e_part_scythe")]
    assert len(parts) == 3
    assert any(c in b.draw_pile for c in parts) and any(c in b.discard for c in parts)
    assert not any(c.cid.startswith("e_part_scythe") for c in b.hand)

    for c in parts:
        if c in b.draw_pile:
            b.draw_pile.remove(c)
        if c in b.discard:
            b.discard.remove(c)
        b.receive_card(c)
    assert b.garden.pending_assemblies
    assert not any(c.cid == "e_weapon_scythe" for c in b.hand)
    finish(b.garden.flush_assemblies())
    weapons = [c for c in b.hand if c.cid == "e_weapon_scythe"]
    assert len(weapons) == 1
    assert "retain" in M.card_rules(weapons[0].d)
    assert not any(c.cid.startswith("e_part_scythe") for c in b.hand)


def test_part_scatter_works_for_any_part_count():
    for n in (2, 3, 4, 5):
        b, _ = hero_battle("elf")
        cards = [M.Card("e_part_scythe_arc", b.run.defs) for _ in range(n)]
        placed = b.scatter_parts(cards)
        assert len(placed) == n
        assert any(card in b.draw_pile for card, dest in placed if dest == "draw")
        assert any(card in b.discard for card, dest in placed if dest == "discard")
        assert {dest for _, dest in placed} == {"draw", "discard"}


def test_multiple_complete_sets_assemble_multiple_weapons():
    b, _ = hero_battle("elf")
    parts = []
    for _ in range(2):
        for pid in ("e_part_scythe_arc", "e_part_scythe_blade", "e_part_scythe_seal"):
            parts.append(M.Card(pid, b.run.defs))
    b.hand.extend(parts)
    b.garden.check_assembly()
    finish(b.garden.flush_assemblies())
    assert len([c for c in b.hand if c.cid == "e_weapon_scythe"]) == 2


def test_blueprint_registry_does_not_hardcode_three_parts(monkeypatch):
    from deck import fae
    monkeypatch.setitem(fae.BLUEPRINTS, "e_test_blueprint",
                        ("e_weapon_scythe", ("e_part_scythe_arc",) * 4))
    b, _ = hero_battle("elf")
    b.garden.make_parts("e_test_blueprint")
    parts = [c for c in b.draw_pile + b.discard if c.cid == "e_part_scythe_arc"]
    assert len(parts) == 4
    assert any(c in b.draw_pile for c in parts) and any(c in b.discard for c in parts)


def test_weapon_merge_animation_blocks_input_until_finished():
    game = DescentGame(seed=1, gd=ED)
    battle, game.run = hero_battle("elf")
    screen = BattleScreen(game, battle)
    for _ in range(20):
        screen.update(1 / 60)
    parts = [M.Card(pid, battle.run.defs) for pid in
             ("e_part_scythe_arc", "e_part_scythe_blade", "e_part_scythe_seal")]
    weapon = M.Card("e_weapon_scythe", battle.run.defs)
    battle.hand.append(weapon)
    screen.deck_fx({"kind": "merge_weapon", "unit": battle.hero, "parts": parts,
                    "weapon": weapon, "dur": 0.5})
    assert screen.merge is not None and screen.busy
    screen.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert screen.merge is not None
    assert screen.merge_deferred
    for _ in range(40):
        screen.update(1 / 60)
    assert screen.merge is None


def test_plant_and_graft_insight_bonuses_apply():
    b, _ = hero_battle("elf")
    b.energy = 9
    seed = M.Card("e_thorn_seed", b.run.defs, picks=[3])
    b.hand.append(seed)
    foe = b.foes()[0]
    put(b, foe, (b.hero.cell[0] + 2, b.hero.cell[1]))
    finish(b.play(seed, "main", b.targets(seed, "main")[0]))
    plant = b.garden.plants[0]
    plant.growth = 10
    hp = foe.hp
    finish(b.garden.mature(plant))
    assert hp - foe.hp == 6 and foe.ds["root"] == 2

    b, _ = hero_battle("elf")
    b.energy = 9
    host = card(b, "e_basic_attack")
    graft = M.Card("e_ivy_graft", b.run.defs, picks=[2])
    b.hand.append(graft)
    finish(b.play(graft, "main", host))
    foe = b.foes()[0]
    put(b, foe, (b.hero.cell[0] + 1, b.hero.cell[1]))
    hp = foe.hp
    finish(b.play(host, "main", foe))
    assert hp - foe.hp >= 7


def test_beast_and_ring_insights_apply():
    b, _ = hero_battle("elf")
    b.energy = 9
    owl = M.Card("e_owl_herald", b.run.defs, picks=[3])
    b.hand.append(owl)
    finish(b.play(owl, "main", b.hero))
    b.energy = 0
    finish(b.start_player_turn())
    assert b.energy == 4

    b, _ = hero_battle("elf")
    b.energy = 9
    ring = M.Card("e_fae_ring", b.run.defs, picks=[3])
    b.hand.append(ring)
    finish(b.play(ring, "main", b.targets(ring, "main")[0]))
    foe = b.foes()[0]
    put(b, foe, b.garden.rings[0]["cell"])
    finish(b.start_player_turn())
    assert foe.ds["root"] == 1


def test_blueprint_insights_change_recipe_and_weapon():
    b, _ = hero_battle("elf")
    b.energy = 9
    bp = M.Card("e_moon_scythe", b.run.defs, picks=[0])
    b.hand.append(bp)
    finish(b.play(bp, "main", b.hero))
    parts = [c for c in b.draw_pile + b.discard if c.cid.startswith("e_part_scythe")]
    assert len(parts) == 2
    for c in parts:
        if c in b.draw_pile:
            b.draw_pile.remove(c)
        if c in b.discard:
            b.discard.remove(c)
        b.receive_card(c)
    finish(b.garden.flush_assemblies())
    assert any(c.cid == "e_weapon_scythe" for c in b.hand)

    b, _ = hero_battle("elf")
    b.energy = 9
    bp = M.Card("e_moon_scythe", b.run.defs, picks=[1])
    b.hand.append(bp)
    finish(b.play(bp, "main", b.hero))
    parts = [c for c in b.draw_pile + b.discard if c.cid.startswith("e_part_scythe")]
    for c in parts[:2]:
        if c in b.draw_pile:
            b.draw_pile.remove(c)
        if c in b.discard:
            b.discard.remove(c)
        b.receive_card(c)
    finish(b.garden.flush_assemblies())
    assert any(c.cid == "e_weapon_scythe" for c in b.hand) and parts[2] not in b.hand


def test_fae_is_spent_only_when_the_enhanced_threshold_is_reached():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    foe = b.foes()[0]
    foe.hp = foe.max_hp = 100
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    h.ds["fae"] = 5
    hp = foe.hp
    finish(b.play(card(b, "e_moon_arrow"), "main", foe))
    assert hp - foe.hp == 11 and h.ds["fae"] == 5            # базовая версия не тратит фей
    assert not next(e for e in b.c.events if e["t"] == "skill" and e["skill"] == "_elf_moon_arrow")["empowered"]

    h.ds["fae"] = 6
    hp = foe.hp
    finish(b.play(card(b, "e_moon_arrow"), "main", foe))
    assert hp - foe.hp == 21 and h.ds["fae"] == 3            # усиленная: 3 феи → +9


def test_attacks_burn_three_four_or_all_fae_for_damage():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    h.ds["fae"] = 6
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.hp = foe.max_hp = 200
    hp = foe.hp
    finish(b.play(card(b, "e_fate_thread"), "main", foe))
    assert hp - foe.hp == 26 and h.ds["fae"] == 2       # 8 + 6 пассивно + 4×3

    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    h.ds["fae"] = 6
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.hp = foe.max_hp = 200
    finish(b.play(card(b, "e_fae_roar"), "main", h))
    assert h.ds["fae"] == 0                              # сжигает всех


def test_linked_partner_stays_in_hand_and_boosts_damage():
    b, _ = hero_battle("elf")
    h = b.hero
    first = card(b, "e_ariadne_thread")
    partner = card(b, "e_twin_stars")
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    hp = foe.hp
    finish(b.play(first, "main", foe))
    assert partner in b.hand
    assert hp - foe.hp == 9


def test_linked_movement_keeps_the_path_after_its_card_leaves_the_hand():
    b, _ = hero_battle("elf")
    bridge = card(b, "e_moon_bridge")
    link = card(b, "e_ariadne_thread")
    b.hand[:] = [bridge, link]
    b.energy = 3
    one_step = b.paths(b.hero, 1)
    goal = next(p for p in b.targets(bridge, "main") if p not in one_step)

    finish(b.play(bridge, "main", goal))

    assert b.hero.cell == goal and bridge not in b.hand


def test_fae_crown_and_forest_pact_gain_fae_and_shield_at_turn_start():
    b, _ = hero_battle("elf")
    h = b.hero
    h.ds["fae"] = 5
    b.energy = 9
    for cid in ("e_fae_crown", "e_forest_pact"):
        finish(b.play(card(b, cid), "main", h))
    assert h.ds["fae"] == 5                                  # ниже порога — феи не тратятся
    finish(b.start_player_turn())
    assert h.ds["fae"] == 7                                  # по +1 от каждой Силы
    assert h.shield >= 7                                     # Корона: 2 сверх 5, Лесной завет: 5


def test_eclipse_spends_all_and_stuns_at_threshold():
    b, _ = hero_battle("elf")
    h = b.hero
    h.ds["fae"] = 8
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    foe.hp = foe.max_hp = 100
    finish(b.play(card(b, "e_eclipse"), "main", h))
    assert h.ds["fae"] == 7                                  # не-атака сжигает 1 фею
    assert foe.ds["stun"]


def test_weapon_balance_spends_all_and_heals_at_threshold():
    b, _ = hero_battle("elf")
    h = b.hero
    h.ds["fae"] = 8
    h.hp = 30
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    weapon = card(b, "e_weapon_balance")
    finish(b.play(weapon, "main", foe.cell))
    assert h.ds["fae"] == 0
    assert h.shield >= 10 and h.hp == 38


def test_owl_herald_draws_at_the_start_of_the_next_turn():
    b, _ = hero_battle("elf")
    b.energy = 9
    owl = card(b, "e_owl_herald")
    finish(b.play(owl, "main", b.hero))
    assert "owl" in b.garden.beasts
    b.hand = []
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(10)] + b.draw_pile
    finish(b.start_player_turn())
    assert len(b.hand) == 6                                   # 5 обычных + карта совы


def test_link_knot_roots_harder_with_two_links_in_hand():
    b, _ = hero_battle("elf")
    b.hand = []
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(6)]
    knot = card(b, "e_link_knot")
    card(b, "e_twin_stars")
    card(b, "e_ariadne_thread")
    b.energy = 5
    foe = b.foes()[0]
    put(b, foe, (b.hero.cell[0] + 2, b.hero.cell[1]))
    finish(b.play(knot, "main", foe))
    assert foe.ds["root"] == 2
    assert len(b.hand) == 3                                   # осталось две Связи и добор


def test_quiet_rustle_discards_silence_and_triggers_its_reaction():
    b, _ = hero_battle("elf")
    b.hand = []
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(8)]
    rustle = card(b, "e_quiet_rustle")
    breath = card(b, "e_last_breath")
    fae0 = b.garden.fae()
    b.energy = 5
    finish(b.play(rustle, "main", breath))
    assert breath in b.used and b.garden.fae() == fae0 + 1
    assert len(b.hand) == 2                                   # сыграна одна, сброшена одна, взяты две

    second = card(b, "e_quiet_rustle")
    b.pending_discard = 1
    finish(b.resolve_discard([second]))
    assert second in b.used and b.garden.fae() == fae0 + 3    # реакция Тишины: +2 феи


def test_stillness_sets_up_a_discard_for_silence_reactions():
    b, _ = hero_battle("elf")
    b.hand = []
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(4)]
    stillness = card(b, "e_stillness")
    rustle = card(b, "e_quiet_rustle")
    b.energy = 5
    finish(b.play(stillness, "main", b.hero))
    assert b.hero.shield >= 5 and b.pending_discard == 1

    fae0 = b.garden.fae()
    finish(b.resolve_discard([rustle]))
    assert b.pending_discard == 0
    assert rustle in b.used and b.garden.fae() == fae0 + 2


def test_moon_moss_gives_fae_instead_of_draw():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    host = card(b, "e_basic_attack")
    graft = card(b, "e_moon_moss")
    finish(b.play(graft, "main", host))
    b.hand = [host]
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(5)] + b.draw_pile
    foe = b.foes()[0]
    put(b, foe, (h.cell[0] + 1, h.cell[1]))
    h.ds["fae"] = 6
    finish(b.play(host, "main", foe))
    assert len(b.hand) == 0                                   # добора от прививки больше нет
    assert h.ds["fae"] == 4                                   # 6 − 3 (порог) + 1 (прививка)


def test_fae_does_not_add_owl_or_deer_draws():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    h.ds["fae"] = 6
    finish(b.play(card(b, "e_owl_herald"), "main", h))
    b.hand = []
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(10)] + b.draw_pile
    finish(b.start_player_turn())
    assert len(b.hand) == 6                                   # сова всегда даёт 1 карту

    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    h.ds["fae"] = 6
    finish(b.play(card(b, "e_deer_guide"), "main", h))
    b.hand = []
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(10)] + b.draw_pile
    finish(b.start_player_turn())
    assert len(b.hand) == 5                                   # олень даёт шаги, но не добор


def test_ariadne_ricochet_hits_a_second_enemy_instead_of_the_line():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    h.ds["fae"] = 6
    first, second = b.foes()[:2]
    put(b, first, (h.cell[0] + 1, h.cell[1]))
    put(b, second, (h.cell[0] + 2, h.cell[1]))
    hp = second.hp
    finish(b.play(card(b, "e_ariadne_thread"), "main", first))
    assert hp - second.hp == 4


def test_star_rain_is_a_meteor_with_splash_instead_of_a_second_area():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    first, second = b.foes()[:2]
    put(b, first, (h.cell[0] + 2, h.cell[1]))
    put(b, second, (h.cell[0] + 3, h.cell[1]))
    hp1, hp2 = first.hp, second.hp
    finish(b.play(card(b, "e_star_rain"), "main", first))
    assert hp1 - first.hp == 6
    assert hp2 - second.hp == 3


def test_wind_zone_halves_the_next_shot():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    bridge = M.Card("e_moon_bridge", b.run.defs, picks=[4])
    b.hand.append(bridge)
    finish(b.play(bridge, "main", b.targets(bridge, "main")[0]))
    assert b.garden.winds
    h.shield = 0
    foe = b.foes()[0]
    hp = h.hp
    b.hurt(h, 10, foe, "shot")
    assert hp - h.hp == 5


def test_mirage_evasion_softens_one_shot():
    b, _ = hero_battle("elf")
    h = b.hero
    b.energy = 9
    mirage = card(b, "e_mirage")
    finish(b.play(mirage, "main", b.targets(mirage, "main")[0]))
    assert h.ds["evasion"] == 4
    h.shield = 0
    foe = b.foes()[0]
    hp = h.hp
    b.hurt(h, 10, foe, "shot")
    assert hp - h.hp == 6
    hp = h.hp
    b.hurt(h, 10, foe, "shot")
    assert hp - h.hp == 10


def test_symbiosis_has_exile():
    run = M.Run(seed=1, hero="elf")
    assert "exhaust" in M.card_rules(run.defs["e_symbiosis"])


def test_world_tree_grows_hp_and_stays_as_resource_engine():
    b, _ = hero_battle("elf")
    h = b.hero
    cell = next(c for c in b.c.grid.cells if b.free(c))
    tree = b.garden.spawn_plant("world_tree", cell)
    assert tree.hp == tree.max_hp == 20

    finish(b.garden.end_turn())
    assert tree.alive and not getattr(tree, "mature", False)
    assert tree.growth == 1 and tree.max_hp == 22 and tree.hp == 22

    tree.growth = 4
    tree.max_hp = tree.hp = 28
    b.energy = 0
    b.hand = []
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(5)] + b.draw_pile
    finish(b.garden.end_turn())
    assert tree.alive and tree in b.garden.plants and tree.mature
    assert tree.growth == 5 and tree.max_hp == 30
    assert b.energy == 1 and len(b.hand) == 2

    tree.hp = 7
    finish(b.garden.end_turn())
    assert tree.hp == 7                                     # после созревания не лечится

    b.energy = 0
    b.hand = []
    b.garden.turn_start()
    assert b.energy == 1 and len(b.hand) == 0
    b.garden.turn_start()
    assert b.energy == 2 and len(b.hand) == 1


def test_sleeping_bud_reacts_to_world_tree_maturation():
    b, _ = hero_battle("elf")
    bud = M.Card("e_sleeping_bud", b.run.defs)
    b.hand = [bud]
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(6)]
    tree = b.garden.spawn_plant("world_tree", next(c for c in b.c.grid.cells if b.free(c)))
    tree.growth = 5
    fae0 = b.garden.fae()
    finish(b.garden.mature(tree))
    assert tree.mature and tree.alive and tree in b.garden.plants
    assert bud in b.hand and b.garden.fae() == fae0 + 2


def test_unactivatable_cards_hide_cost_crystal():
    from deck.cardface import cost_visible
    run = M.Run(seed=1, hero="elf")
    inert = [cid for cid, d in run.defs.items() if "unactivatable" in M.card_rules(d)]
    assert "e_sleeping_bud" in inert and len(inert) >= 13
    for cid in inert:
        assert not cost_visible(M.Card(cid, run.defs)), cid
    assert cost_visible(M.Card("e_moon_arrow", run.defs))


def test_link_condition_highlight_excludes_the_card_itself():
    b, _ = hero_battle("elf")
    b.hand = [M.Card("e_twin_stars", b.run.defs)]
    b.draw_pile = [M.Card("e_basic_attack", b.run.defs) for _ in range(4)]
    b.energy = 5
    twin = b.hand[0]
    assert ("if", 0) not in b.lit(twin)
    finish(b.play(twin, "main", b.hero))
    assert b.garden.fae() == 1                                # только базовая фея

    b2, _ = hero_battle("elf")
    b2.hand = [M.Card("e_twin_stars", b2.run.defs), M.Card("e_ariadne_thread", b2.run.defs)]
    b2.draw_pile = [M.Card("e_basic_attack", b2.run.defs) for _ in range(4)]
    b2.energy = 5
    twin2 = b2.hand[0]
    assert ("if", 0) in b2.lit(twin2)
    finish(b2.play(twin2, "main", b2.hero))
    assert b2.garden.fae() == 3                               # 1 базовая + 2 за Связь

    b3, _ = hero_battle("elf")
    b3.hand = [M.Card("e_link_knot", b3.run.defs), M.Card("e_ariadne_thread", b3.run.defs)]
    knot = b3.hand[0]
    assert ("if", 0) not in b3.lit(knot)                     # одной другой Связи мало
    b3.hand.append(M.Card("e_moon_bridge", b3.run.defs))
    assert ("if", 0) in b3.lit(knot)                         # теперь две другие Связи


def test_moon_bridge_step_counts_only_another_link():
    b, _ = hero_battle("elf")
    bridge = M.Card("e_moon_bridge", b.run.defs)
    b.hand = [bridge]
    assert b.move_value(bridge.d["main"], "step", bridge) == 1
    b.hand.append(M.Card("e_ariadne_thread", b.run.defs))
    assert b.move_value(bridge.d["main"], "step", bridge) == 2


def test_sleeping_bud_insights_change_the_reaction():
    def mature(b):
        seed = b.garden.spawn_plant("grove_gift", next(c for c in b.c.grid.cells if b.free(c)))
        seed.growth = 2
        finish(b.garden.mature(seed))

    b, _ = hero_battle("elf")
    b.hand = [M.Card("e_sleeping_bud", b.run.defs, picks=[0])]  # Ранняя почка
    mature(b)
    assert b.garden.fae() == 3

    b2, _ = hero_battle("elf")
    b2.hand = [M.Card("e_sleeping_bud", b2.run.defs, picks=[1])]  # Порог 5
    b2.hero.ds["fae"] = 3
    mature(b2)
    assert b2.garden.fae() == 8                                 # 3 -> 5 -> 8

    b3, _ = hero_battle("elf")
    b3.hand = [M.Card("e_sleeping_bud", b3.run.defs, picks=[2])]  # Двойное пробуждение
    mature(b3)
    assert b3.garden.fae() == 4

    b4, _ = hero_battle("elf")
    b4.hand = [M.Card("e_sleeping_bud", b4.run.defs, picks=[3])]  # Цветение
    b4.hero.hp = 30
    mature(b4)
    assert b4.garden.fae() == 5 and b4.hero.hp == 33

    b5, _ = hero_battle("elf")
    b5.hand = [M.Card("e_sleeping_bud", b5.run.defs, picks=[4])]  # Семя-паразит
    foe = b5.foes()[0]
    put(b5, foe, (b5.hero.cell[0] + 1, b5.hero.cell[1]))
    mature(b5)
    assert foe.ds["root"] == 1


def test_poison_leaf_poisons_the_enemy_not_the_hero():
    b, _ = hero_battle("elf")
    b.energy = 9
    leaf = M.Card("e_twoleaf", b.run.defs, picks=[3])
    b.hand.append(leaf)
    foe = b.foes()[0]
    put(b, foe, (b.hero.cell[0] + 1, b.hero.cell[1]))
    finish(b.play(leaf, "main", foe))
    assert foe.ds["poison"] >= 2 and b.hero.ds["poison"] == 0


def test_moon_moss_insights_add_block_and_poison():
    for picks, key in ((2, "block"), (3, "poison")):
        b, _ = hero_battle("elf")
        b.energy = 9
        host = card(b, "e_basic_attack")
        graft = M.Card("e_moon_moss", b.run.defs, picks=[picks])
        b.hand.append(graft)
        finish(b.play(graft, "main", host))
        foe = b.foes()[0]
        put(b, foe, (b.hero.cell[0] + 1, b.hero.cell[1]))
        finish(b.play(host, "main", foe))
        if key == "block":
            assert b.hero.shield >= 4
        else:
            assert foe.ds["poison"] >= 1


def test_early_insights_lower_the_real_thresholds():
    def pick(cid, label):
        d = M.Run(seed=1, hero="elf").defs[cid]
        return [[o["label"] for o in d["growth"][0]["options"]].index(label)]

    def planted(b):
        return b.garden.plants[0]

    # Семя терновника: «Раннее семя» — корни соседям уже на 5 феях.
    def seed_adjacent_root(picks):
        b, _ = hero_battle("elf")
        b.energy = 9
        c = M.Card("e_thorn_seed", b.run.defs, picks=picks)
        b.hand = [c]
        b.hero.ds["fae"] = 6
        finish(b.play(c, "main", next(x for x in b.c.grid.cells if b.free(x))))
        plant = planted(b)
        b.hero.ds["fae"] = 5
        foes = b.foes()
        put(b, foes[0], (plant.cell[0] + 1, plant.cell[1]))
        put(b, foes[1], (plant.cell[0], plant.cell[1] + 1))
        plant.growth = 3
        finish(b.garden.mature(plant))
        return sum(1 for f in foes if f.ds.get("root", 0))

    assert seed_adjacent_root(pick("e_thorn_seed", "Раннее семя")) == 2
    assert seed_adjacent_root([]) == 1

    # Волк: «Ранний волк» — двойной удар уже на 5 феях.
    def wolf_double(picks):
        b, _ = hero_battle("elf")
        b.energy = 9
        c = M.Card("e_moon_wolf", b.run.defs, picks=picks)
        b.hand = [c]
        b.hero.ds["fae"] = 5
        finish(b.play(c, "main", b.hero))
        return b.garden.beasts["wolf"].double

    assert wolf_double(pick("e_moon_wolf", "Ранний волк")) is True
    assert wolf_double([]) is False

    # Кольцо: «Раннее кольцо» — ускоренный рост уже на 4 феях.
    def ring_growth(picks):
        b, _ = hero_battle("elf")
        b.energy = 9
        c = M.Card("e_fae_ring", b.run.defs, picks=picks)
        b.hand = [c]
        b.hero.ds["fae"] = 4
        finish(b.play(c, "main", next(x for x in b.c.grid.cells if b.free(x))))
        b.hero.ds["fae"] = 4
        ring = b.garden.rings[0]
        cell = next(x for x in ring["cells"] if b.free(x))
        plant = b.garden.spawn_plant("glowing_moss", cell)
        plant.growth = 0
        finish(b.garden.end_turn())
        return plant.growth

    assert ring_growth(pick("e_fae_ring", "Раннее кольцо")) == 2
    assert ring_growth([]) == 1

    # Лесной завет: «Ранний обет» — 5 защиты уже на 5 феях.
    def pact_shield(picks):
        b, _ = hero_battle("elf")
        b.energy = 9
        c = M.Card("e_forest_pact", b.run.defs, picks=picks)
        b.hand = [c]
        b.hero.ds["fae"] = 5
        finish(b.play(c, "main", b.hero))
        b.hand = []
        b.hero.ds["fae"] = 4
        b.hero.shield = 0
        finish(b.start_player_turn())
        return b.hero.shield

    assert pact_shield(pick("e_forest_pact", "Ранний обет")) >= 5
    assert pact_shield([]) == 0

    # Мировое древо: «Раннее древо» — созревает сразу на 7 феях.
    def tree_mature(picks):
        b, _ = hero_battle("elf")
        b.energy = 9
        c = M.Card("e_world_tree", b.run.defs, picks=picks)
        b.hand = [c]
        b.hero.ds["fae"] = 7
        finish(b.play(c, "main", next(x for x in b.c.grid.cells if b.free(x))))
        return getattr(b.garden.plants[0], "mature", False)

    assert tree_mature(pick("e_world_tree", "Раннее древо")) is True
    assert tree_mature([]) is False

    # Живая изгородь: «Ранняя изгородь» — прочная стена уже на 5 феях.
    def hedge_hp(picks):
        b, _ = hero_battle("elf")
        b.energy = 9
        c = M.Card("e_living_hedge", b.run.defs, picks=picks)
        b.hand = [c]
        b.hero.ds["fae"] = 4
        finish(b.play(c, "main", next(x for x in b.c.grid.cells if b.free(x))))
        b.hero.ds["fae"] = 5
        plant = b.garden.plants[0]
        plant.growth = 2
        finish(b.garden.mature(plant))
        return b.garden.walls[0].max_hp

    assert hedge_hp(pick("e_living_hedge", "Ранняя изгородь")) == 17
    assert hedge_hp([]) == 11

    # Лунная стрела: «Ранний порог» — линия уже на 5 феях.
    b, _ = hero_battle("elf")
    arrow = M.Card("e_moon_arrow", b.run.defs, picks=pick("e_moon_arrow", "Ранний порог"))
    b.hero.ds["fae"] = 5
    assert b.line_only(arrow.d["main"]) is True
    base_arrow = M.Card("e_moon_arrow", b.run.defs)
    assert b.line_only(base_arrow.d["main"]) is False


def test_elf_card_text_has_line_breaks_for_conditions():
    run = M.Run(seed=1, hero="elf")
    text = full_card_text(M.Card("e_twin_stars", run.defs))
    lines = text.splitlines()
    assert len(lines) >= 2
    assert "Связь" not in lines[0]
    assert "Ещё одна в руке" in lines[1]

    knot = full_card_text(M.Card("e_link_knot", run.defs)).splitlines()
    assert len(knot) >= 2 and "Ещё {2} в руке" in knot[1]


def test_elf_card_text_keywords_and_tags_have_glossary_entries():
    import re
    run = M.Run(seed=1, hero="elf")
    for cid, d in run.defs.items():
        if not cid.startswith("e_") or d.get("token"):
            continue
        texts = [M.phrase(d["main"]), M.card_extras(d), M.phrase(d["alt"])]
        texts += [M.phrase(o["main"]) for o in d.get("growth", [{}])[0].get("options", [])]
        for text in texts:
            for word in re.findall(r"[*~]([^*~\n]+)[*~]", text):
                assert M.lookup(word.strip(" .,:;()!»«"), "k") is not None, (cid, word, text)
            for tag in re.findall(r"\[([^\]\n]+)\]", text):
                assert M.lookup(tag.strip(), "g") is not None, (cid, tag, text)


def test_elf_tag_roles_split_crests_chips_and_rules():
    run = M.Run(seed=1, hero="elf")

    def roles(cid):
        return M.tag_roles(M.Card(cid, run.defs).tags)

    crest, chips, hidden, rules = roles("e_twin_stars")
    assert "Чары" in crest and "Фея" in crest
    assert chips == ["Связь", "Комбо"] and not hidden and not rules

    crest, chips, _hidden, rules = roles("e_thorn_graft")
    assert "Фея" in crest and "Растение" in crest
    assert chips == ["Прививка", "Ловушка"]

    _crest, chips, _hidden, rules = roles("e_sleeping_bud")
    assert not chips and "Неактивируемая" in rules

    _crest, _chips, _hidden, rules = roles("e_twoleaf")
    assert "Изгнание 2" in rules


def test_elf_tag_row_boxes_and_text_deduplication():
    from deck import cardart
    run = M.Run(seed=1, hero="elf")

    boxes = cardart.word_boxes(M.Card("e_twin_stars", run.defs))
    assert any(w == "Связь" and st == "g" for _r, w, st in boxes)
    assert any(w == "Комбо" and st == "g" for _r, w, st in boxes)

    boxes = cardart.word_boxes(M.Card("e_twoleaf", run.defs))
    assert any(w == "Изгнание 2" and st == "k" for _r, w, st in boxes)

    twin = M.Card("e_twin_stars", run.defs)
    assert "Связь" not in M.phrase(twin.d["main"], tags=twin.tags)
    shield = M.Card("e_moon_shield", run.defs)
    assert "защиты" not in M.phrase(shield.d["main"], tags=shield.tags)
    constellation = M.Card("e_constellation", run.defs)
    assert "Область радиус" not in M.phrase(constellation.d["main"], tags=constellation.tags)
    bridge = M.Card("e_moon_bridge", run.defs)
    bridge_text = M.phrase(bridge.d["main"], tags=bridge.tags)
    assert "Пройти" in bridge_text and "другую в руке" in bridge_text
    pact = M.Card("e_forest_pact", run.defs)
    assert "Сила до конца боя" not in M.phrase(pact.d["main"], tags=pact.tags)


def test_star_well_scales_inversely_with_fae():
    for fae, gain in ((0, 4), (4, 3), (8, 2)):
        b, _ = hero_battle("elf")
        b.energy = 9
        b.hero.ds["fae"] = fae
        c = card(b, "e_star_well")
        before = b.hero.ds["fae"]
        finish(b.play(c, "main", b.hero))
        assert b.hero.ds["fae"] - before == gain, fae


def test_link_round_payoff_needs_two_links():
    b, _ = hero_battle("elf")
    b.energy = 9
    c = card(b, "e_link_round")
    before = b.hero.ds["fae"]
    finish(b.play(c, "main", b.hero))
    assert b.hero.ds["fae"] - before == 1
    assert not b.double_next

    b, _ = hero_battle("elf")
    b.energy = 9
    c = card(b, "e_link_round")
    card(b, "e_link_ward")
    card(b, "e_link_echo")
    before = b.hero.ds["fae"]
    before_hand = len(b.hand)
    finish(b.play(c, "main", b.hero))
    assert b.hero.ds["fae"] - before == 3
    assert len(b.hand) - before_hand == 1
    assert b.double_next


def test_link_ward_is_stronger_with_link_and_heals():
    b, _ = hero_battle("elf")
    b.energy = 9
    b.hero.hp -= 5
    c = card(b, "e_link_ward")
    before_hp, before_shield = b.hero.hp, b.hero.shield
    finish(b.play(c, "main", b.hero))
    assert b.hero.shield - before_shield == 4
    assert b.hero.hp == before_hp

    b, _ = hero_battle("elf")
    b.energy = 9
    b.hero.hp -= 5
    c = card(b, "e_link_ward")
    card(b, "e_link_round")
    before_hp, before_shield = b.hero.hp, b.hero.shield
    finish(b.play(c, "main", b.hero))
    assert b.hero.shield - before_shield == 8
    assert b.hero.hp - before_hp == 3


def test_astral_step_is_pure_movement_and_draw():
    run = M.Run(seed=1, hero="elf")
    c = M.Card("e_astral_step", run.defs)
    main = c.d["main"]
    assert main["step"] == 1 and main["step_fae"] == 4
    assert [o["op"] for o in main["do"]] == ["draw"]
    assert not main.get("if") and "fae_bonus" not in main
    assert "защит" not in M.phrase(main)

    b, _ = hero_battle("elf")
    b.energy = 9
    c = card(b, "e_astral_step")
    before_hand, before_shield = len(b.hand), b.hero.shield
    spots = b.targets(c, "main")
    assert spots
    finish(b.play(c, "main", spots[0]))
    assert len(b.hand) == before_hand          # карту сыграли, но одну добрали
    assert b.hero.shield == before_shield      # защиты больше нет


def test_empowered_hunting_vine_matures_immediately_and_roots():
    b, _ = hero_battle("elf")
    b.energy = 9
    b.hero.ds["fae"] = 6
    c = card(b, "e_hunting_vine")
    before = {f: f.hp for f in b.foes()}
    spots = b.targets(c, "main")
    assert spots
    finish(b.play(c, "main", spots[0]))
    assert not b.garden.plants
    assert any(f.hp < before[f] for f in b.foes())
    assert any(f.ds["root"] > 0 for f in b.foes())


def test_root_is_visible_and_blocks_charge():
    from ui import icons as IC
    b, _ = hero_battle("elf")
    f, h = b.foes()[0], b.hero
    f.cell = (h.cell[0] + 3, h.cell[1])
    f.prev_cell = f.cell
    f.intent = {"kind": "charge", "name": "Рывок", "dmg": 5,
                "cells": [(h.cell[0] + 2, h.cell[1]), (h.cell[0] + 1, h.cell[1])]}
    f.ds["root"] = 1
    before = f.cell
    finish(b.act(f))
    assert f.cell == before
    assert any(state[0] == "root" for state in IC.unit_states(f, ED, b.c))
