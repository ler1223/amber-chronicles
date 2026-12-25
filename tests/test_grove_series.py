from deck.model import Card
from grove.forecast import forecast_play
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put


def test_series_art_matches_only_listed_positions():
    from deck.cardface import active_illustration
    from tests.test_grove_merc_hunter import MC, ROOT
    _, b = make_battle("merc", ["gm_press"])
    assets = set()
    for cid in MC.CARDS:
        c = Card(cid, b.run.defs)
        default = active_illustration(c, ())
        assets.add(default[0])
        b.techniques.series_type = c.d["type"]
        for rank in (1, 2, 3):
            b.techniques.rank = rank - 1
            art = active_illustration(c, b.lit(c))
            if any(w["when"]["k"] == "formation" and w["when"]["n"] == rank
                   for w in c.d["main"].get("if", ())):
                assert art != default and art[0].endswith(f"_{rank}")
                assets.add(art[0])
            else:
                assert art == default
    assert len(assets) == 199
    assert all((ROOT / "assets/illustrations/hd" / (name + ".png")).is_file() for name in assets)


def test_line_seals_once_and_redundant_seals():
    from grove.run import fits
    j, b = make_battle("hunter", ["gh_line"], focus=True,
                       marks={"gh_line": ["gh_s_reload", "gh_s_double_aim"]})
    assert not fits(Card("gh_knife", j.run.defs), "gh_s_scope")
    assert not fits(Card("gh_pierce_arrow", j.run.defs), "gh_s_pierce")
    b.draw_pile.extend(Card("gh_shot", j.run.defs) for _ in range(5))
    a, z = b.foes()
    put(b, z, (2, 3))
    play(b, "gh_line", a)
    assert z.hp < 100 and b.hero.ds["hunt"] == 0 and len(b.hand) == 3


def test_fracture_seal_before_consumption_and_once_per_area():
    for cid in ("gm_ruin", "gm_crumble", "gm_quake"):
        _, b = make_battle("merc", [cid], marks={cid: ["gm_s_ruin"]})
        for foe in b.foes():
            foe.ds["fracture"] = 2
        play(b, cid, b.hero.cell if cid == "gm_quake" else b.foes()[0])
        assert b.hero.shield == (12 if cid == "gm_ruin" else 4)


def test_hunt_call_only_supplies_dummy_for_single_enemy():
    _, b = make_battle("hunter", ["gh_hunt_call"] * 2)
    play(b, "gh_hunt_call")
    assert not b.techniques.dummies
    b.foes()[1].alive = False
    play(b, "gh_hunt_call")
    assert len(b.techniques.dummies) == 1


def test_series_cost_type_and_reset():
    _, b = make_battle("merc", ["gm_warmup", "gm_guard_up", "gm_breath", "gm_strike", "gm_guard"], energy=7)
    t = b.techniques
    play(b, "gm_warmup")
    assert t.rank == 1 and t.series_type == "skill"
    play(b, "gm_guard_up")
    assert t.rank == 2 and t.series_type == "skill"
    play(b, "gm_breath")
    assert t.rank == 3 and held(b, "gm_breath").d["type"] == "attack"
    play(b, "gm_guard")
    assert t.rank == 1
    play(b, "gm_strike")
    assert t.rank == 1 and t.series_type == "attack"


def test_conditional_refunds_are_card_effects():
    _, b = make_battle("merc", ["gm_hook", "gm_crumble"], energy=4)
    a = b.foes()[0]
    play(b, "gm_hook", a)
    assert not b.hero.shield and b.energy == 3
    play(b, "gm_crumble", a)
    assert b.energy == 2 and not a.ds["fracture"]
    _, b = make_battle("merc", ["gm_charge"], energy=1)
    play(b, "gm_charge", (0, 0))
    assert b.energy == 1


def test_shoulder_collision_and_forecast():
    _, b = make_battle("merc", ["gm_shoulder"], energy=3)
    a = b.foes()[0]
    spot = None
    for p, cell in b.c.grid.cells.items():
        if not cell.passable:
            continue
        wall = b.c.grid.get((p[0] + 1, p[1]))
        back = b.c.grid.get((p[0] - 1, p[1]))
        if wall is not None and not wall.passable and back is not None and b.free((p[0] - 1, p[1])):
            spot = (p, (p[0] - 1, p[1]))
            break
    assert spot
    put(b, a, spot[0])
    put(b, b.hero, spot[1])
    a.hp = a.max_hp = 100
    a.ds["fracture"] = 0
    preview = forecast_play(b, held(b, "gm_shoulder"), "main", a)
    assert preview
    play(b, "gm_shoulder", a)
    assert a.ds["stun"] and b.hero.ds["momentum"] >= 2


def test_ruin_with_starting_energy():
    _, b = make_battle("merc", ["gm_ruin"], energy=4)
    a, c = b.foes()
    p = next(p for p in b.c.grid.in_radius(a.cell, 1)
             if p != a.cell and b.free(p) and p != b.hero.cell)
    put(b, c, p)
    a.hp = a.max_hp = 100
    a.ds["fracture"] = 2
    hp = a.hp
    play(b, "gm_ruin", a)
    assert hp - a.hp == 6 + 2 * 4
    assert not a.ds["fracture"] and c.ds["fracture"] == 2 and b.hero.shield == 8


def test_three_powers_across_turns():
    _, b = make_battle("merc", ["gm_march", "gm_metal", "gm_crystal"], energy=4)
    start = b.max_energy
    play(b, "gm_march")
    play(b, "gm_metal")
    finish(b.start_player_turn())
    play(b, "gm_crystal")
    assert b.max_energy == start and b.hero.shield == 7 and b.hero.ds["charge"] == 1
    finish(b.power_fire("end"))
    assert b.hero.shield == 11
    finish(b.start_player_turn())
    assert b.hero.shield == 11
    b.hero.shield = 33
    finish(b.start_player_turn())
    assert b.hero.shield == 16


def test_metal_once_per_card_and_surround():
    _, b = make_battle("merc", ["gm_metal", "gm_guard_up", "gm_guard"])
    a, c = b.foes()
    play(b, "gm_metal")
    play(b, "gm_guard_up")
    assert b.hero.shield == 8
    assert a.hp == c.hp == 98
    put(b, c, (3, 3))
    play(b, "gm_guard")
    assert a.hp == c.hp == 98


def test_dummy_and_links_use_real_energy_and_no_loops():
    _, b = make_battle("hunter", ["gh_range_finder", "gh_mark_web", "gh_shot", "gh_shot"], energy=3)
    a, c = b.foes()
    put(b, a, (4, 3))
    put(b, c, (5, 3))
    play(b, "gh_range_finder", (2, 3))
    play(b, "gh_mark_web", (4, 3))
    t = b.techniques
    d, = t.dummies
    assert d not in b.foes() and d in b.targets(held(b, "gh_shot"), "main")
    rewards = {}
    preview = forecast_play(b, held(b, "gh_shot"), "main", d, resources=rewards)
    assert rewards == {"energy": 2, "switches": 2, "arrows": 0}
    assert len(preview) == 2 and b.energy == 1 and t.switches == 0 and d.alive
    play(b, "gh_shot", d)
    assert t.switches == 2 and b.energy == 2 and not t.links and not t.dummies
    for u in (a, c):
        assert 100-u.hp == preview[b.c.units.index(u)][0]
    play(b, "gh_shot", a)
    assert b.energy == 1 and t.switches == 3


def test_switch_only_different_targets_and_condition():
    _, b = make_battle("hunter", ["gh_shot", "gh_shot", "gh_blood_arrow"], energy=3)
    a, c = b.foes()
    play(b, "gh_shot", a)
    play(b, "gh_shot", a)
    assert b.energy == 1 and b.techniques.switches == 0
    play(b, "gh_blood_arrow", c)
    assert c.ds["weak"] == 2 and b.energy == 1


def test_sentry_discharge_highest_visible_and_retention():
    _, b = make_battle("hunter", ["gh_sentry", "gh_trap", "gh_steady", "gh_shot"])
    a, c = b.foes()
    play(b, "gh_sentry")
    play(b, "gh_trap", (2, 3))
    play(b, "gh_steady")
    play(b, "gh_shot", a)
    assert b.techniques.arrows == 4 and b.techniques.sentry_target() is c
    a.ds["veil"] = c.ds["veil"] = 1
    finish(b.power_fire("end"))
    assert b.techniques.arrows == 4
    c.ds["veil"] = 0
    finish(b.power_fire("end"))
    assert c.hp == 92 and not b.techniques.arrows and b.techniques.last_shot is c


def test_gunner_attack_uses_focus_and_marks():
    _, b = make_battle("hunter", ["gh_gunner", "gh_gunner"], energy=6)
    a = b.foes()[0]
    for f in b.foes()[1:]:
        f.alive = False
    put(b, a, (4, 2))
    a.max_hp = a.hp = 100
    a.ds["mark"] = 2
    play(b, "gh_gunner", a)
    assert 100 - a.hp == 10 and a.ds["mark"] == 0 and b.hero.ds["hunt"] == 0
    b.hero.ds["focus"] = True
    a.max_hp = a.hp = 100
    play(b, "gh_gunner", a)
    assert 100 - a.hp == 14 and a.ds["mark"] == 2 and not b.hero.ds["focus"]


def test_sentry_end_turn_switch_pays_next_turn():
    _, b = make_battle("hunter", ["gh_sentry", "gh_shot"], energy=3)
    a, c = b.foes()
    play(b, "gh_sentry")
    play(b, "gh_shot", a)
    finish(b.end_turn())
    assert b.energy == b.max_energy + 1 and c.hp == 98
    assert b.techniques.last_shot is c and b.techniques.switches == 0


def test_switch_seal_and_series_seal():
    _, b = make_battle("hunter", ["gh_shot", "gh_snipe"], marks={"gh_snipe": ["gh_s_first_shot"]})
    a, c = b.foes()
    play(b, "gh_shot", a)
    play(b, "gh_snipe", c)
    assert c.ds["mark"] == 2 and c.hp == 92
    _, b = make_battle("merc", ["gm_strike", "gm_shoulder"], marks={"gm_shoulder": ["gm_s_crush"]})
    play(b, "gm_strike")
    play(b, "gm_shoulder")
    assert b.hero.shield == 6


def test_dummy_selection_and_real_animation():
    from tests.test_grove_volume_fx import fight, paint
    from ui import projection as P
    j, b = make_battle("hunter", ["gh_range_finder", "gh_shot"], energy=3)
    a, c = b.foes()
    put(b, a, (4, 3))
    put(b, c, (5, 3))
    play(b, "gh_range_finder", (2, 3))
    d, = b.techniques.dummies
    screen = fight(j, b)
    screen.sel = held(b, "gh_shot"), "main"
    x, y = screen.view.cam(P.cell_screen(d.cell))
    screen.mouse = (x, y-12)
    assert screen.target_at(screen.mouse) is d
    assert screen.forecast()[b.c.units.index(a)][0] == 4
    paint(screen)
    screen.fire(*screen.sel, d)
    for _ in range(70):
        screen.update(.025)
    paint(screen)
    assert a.hp == 96 and not d.alive and not b.techniques.dummies


def test_last_enemy_dies_with_unused_dummy():
    _, b = make_battle("hunter", ["gh_range_finder", "gh_shot", "gh_shot"], foe_hp=1)
    play(b, "gh_range_finder", (2, 3))
    for enemy in b.foes():
        play(b, "gh_shot", enemy)
    assert b.result == "victory" and b.techniques.dummies


def test_cannot_afford_or_break_series_with_rejected_card():
    _, b = make_battle("merc", ["gm_strike", "gm_metal", "gm_guard"], energy=1)
    play(b, "gm_strike")
    finish(b.play(held(b, "gm_metal"), "main", b.hero))
    play(b, "gm_guard", mode="alt")
    assert (b.techniques.series_type, b.techniques.rank) == ("attack", 1)
