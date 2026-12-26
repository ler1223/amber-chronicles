from dataclasses import replace
import pytest
from grove.trails import LANDS
from grove.combat import GroveBattle
from grove.run import Journey
from grove.menagerie import NEW, BOSSES
from tests.test_expedition import ED
from tests.test_grove_merc_hunter import M, play, held, finish, put


def scenario(land, entry, hero="elf", stage=0):
    j = Journey(None, 5, hero)
    j.start(4)
    j.stage = stage
    i = stage // 5
    j.free_blocks = (*j.free_blocks[:i], next(block for block in j.free_blocks if block.land == land),
                     *j.free_blocks[i+1:])
    j.free_route = replace(j.free_route, encounters=(entry,)*(stage+1))
    return GroveBattle(ED, j)


@pytest.mark.parametrize("land", LANDS, ids=lambda region: region.id)
def test_all_encounters_resolve(land):
    for i, entry in enumerate((*land.battles, *land.elites, *land.bosses)):
        b = scenario(land, entry, ("elf", "merc", "hunter", "pyro")[i%4], (i%3)*10)
        assert b.foes() and all(u.intent for u in b.foes()), entry
        if entry[0] == "boss":
            assert any(u.eid in BOSSES for u in b.foes())
        b.hero.hp = b.hero.max_hp = 900
        for _ in range(3):
            if b.result:
                break
            finish(b.end_turn())
            assert all(p.alive for p in b.opposition.pieces)
            assert len({p.cell for p in b.opposition.pieces}) == len(b.opposition.pieces)


def fight(ids, cards=("gm_strike", "gm_guard", "gm_step"), hero="merc", stage=0):
    j = Journey(None, 5, hero)
    j.start(4)
    j.stage = stage
    j.run.album = j.run.deck = [M.Card(k, j.run.defs) for k in cards]
    j.custom = True
    if hero == "pyro":
        j.run._mark_heat_payment(j.run.deck)
    j.fight = lambda: dict(name="Проверка", map="st_reedbed", hero=(0,3),
                           enemies=list(zip(ids, [(3,3),(3,4),(4,5)])), boss=False, elite=False)
    b = GroveBattle(ED, j)
    b.energy = 9
    for u in b.foes():
        u.shield = 0
        u.hp = u.max_hp = 100
    return b


def test_opening_is_simpler_without_replacing_the_boss():
    land = next(l for l in LANDS if l.id == "pass")
    entry = next(e for e in land.battles if e[1] == "Синий лёд")
    early = scenario(land, entry)
    normal = scenario(land, entry, stage=1)
    assert early.fight["name"] == normal.fight["name"]
    assert "mimic" in {u.eid for u in early.foes()}
    assert not early.opposition.of("crystal") and normal.opposition.of("crystal")
    boss = next(e for e in land.bosses if e[1] == "Вершина великана")
    assert scenario(land, boss).opposition.first("frost_giant")


def test_decree_breaks_on_mist_exit_or_first_violation():
    from deck.boss_rules import _queen_card
    b = fight(["toad_queen"])
    u, = b.foes()
    b.boss_rule_data["decree"] = {"attack"}
    b.opposition.mist = {b.hero.cell}
    play(b, "gm_step", (1, 3))
    assert b.hero.mist_strike and not b.boss_rule_data["decree"]
    b.boss_rule_data["decree"] = {"attack"}
    for _ in range(2):
        _queen_card(b, u, held(b, "gm_strike"), "main")
    assert u.shield == 8


def test_grave_tunnel_can_be_blocked_and_quiver_empties():
    b = fight(["skeleton", "skeleton_archer"])
    u, archer = b.foes()
    u.stranded = 2
    b.choose_intent(u)
    old = u.cell
    put(b, b.hero, u.intent["tunnel"])
    finish(b.act(u))
    assert u.cell == old and not u.stranded
    archer.arrows = 0
    archer.ds["aim"] = 2
    b.choose_intent(archer)
    assert archer.intent["kind"] == "melee" and not archer.ds["aim"]


def test_bomb_hit_and_forecast_do_not_kill_source():
    from grove.forecast import forecast_play
    b = fight(["powder_rat", "slag_slave"])
    o = b.opposition
    a, = o.of("bomb")
    enemy = b.foes()[1]
    put(b, enemy, (2,3))
    c = held(b, "gm_strike")
    assert a in b.targets(c, "main")
    hp = b.hero.hp
    effects = {}
    fc = forecast_play(b, c, "main", a, effects=effects)
    assert a.alive and enemy.hp == 100 and b.hero.hp == hp
    # Шлаковщик делит попадание с соседним подрывником.
    assert effects["hero_loss"] == 10 and fc[b.c.units.index(enemy)][0] == 5
    assert fc[b.c.units.index(b.foes()[0])][0] == 5
    play(b, "gm_strike", a)
    assert b.hero.hp == hp-10 and enemy.hp == 95 and not o.pieces


def test_bomb_walk_fuse_and_timer():
    b = fight(["powder_rat"], stage=20)
    o = b.opposition
    a,z = o.of("bomb")
    assert o.fused(a.owner)
    a.cell = (1,3)
    play(b, "gm_step", a.cell)
    assert a.cell == (2,3)
    assert a.due == 2
    o.destroy(a)
    assert not z.alive


def test_shove_and_chain_retarget_lightning():
    b = fight(["stormcaller"], ["gm_shove"])
    o = b.opposition
    rod = o.of("rod")[0]
    rod.cell = (1,3)
    card = b.hand[0]
    assert rod in b.targets(card, "main")
    assert rod in b.reach_spots(card, "main")[b.hero.cell]
    play(b, "gm_shove", rod)
    assert rod.cell == (2,3)
    assert next(o.arcs())[1][0][0] == (2,3)


def test_archive_releases_real_spell_against_living_foe():
    b = fight(["spell_eater","slag_slave"], ["gp_chime_7", "gp_chime_7"], "pyro")
    a,z = b.foes()
    put(b, z, (1,3))
    play(b,"gp_chime_7",z)
    assert z.hp == 100 and len(a.meal) == 1
    a.hp = 1
    put(b,a,(1,4))
    play(b,"gp_chime_7",a)
    assert not a.alive and z.hp == 98 and not b.opposition.pending


def test_witch_unlocks_one_real_card_and_discount_expires():
    b = fight(["ice_witch"])
    v, = b.opposition.of("crystal")
    c = v.payload
    assert c not in b.hand and len(b.hand)==2
    play(b, "gm_step", v.cell)
    assert c in b.hand and b.effective_cost(c) == 0
    b.die(b.foes()[0])
    assert b.result == "victory" and not v.alive


def test_scribe_repeats_third_only():
    b = fight(["curse_scribe"], ["gm_strike"]*3)
    s = b.foes()[0]
    put(b, s, (1,3))
    ink = b.opposition.ink
    b.hand.remove(ink)
    b.hand.append(ink)
    for i in range(3):
        play(b, "gm_strike", s)
    assert b.played == 4 and b.energy == 6 and s.hp == 76
    assert b.opposition.ink is None


def test_banshee_counterplay_and_two_cards():
    b = fight(["banshee", "mirror_knight"], ["gm_strike"]*2+["gm_guard"])
    a,z = b.foes()
    put(b,z,(1,3))
    play(b,"gm_strike",z)
    play(b,"gm_strike",z)
    assert z.hp == 94 and a.cry == 6
    z.shield = 10
    play(b,"gm_guard")
    assert not z.shield
    a.ds["stun"] = True
    hp = b.hero.hp
    finish(b.opposition.end())
    assert b.hero.hp == hp


def test_ghoul_and_bones():
    b = fight(["blood_ghoul","bone_golem"])
    a,z=b.foes()
    a.round_hp = 100
    b.hurt(a, 6, b.hero)
    finish(b.opposition.end())
    assert a.hp == 100
    b.hurt(a, 7, b.hero)
    a.ds["weak"] = 1
    b.hurt(z, 26, b.hero)
    finish(b.opposition.end())
    assert a.hp == 93
    bones = b.opposition.of("bone")
    assert len(bones)==2
    b.opposition.hit(bones[0])
    b.turn += 1
    finish(b.opposition.resolve())
    assert z.hp == 79


def test_shell_and_wall():
    b = fight(["free_golem"])
    u = b.foes()[0]
    assert not u.edef.get("cap")
    b.hurt(u, 30, b.hero)
    assert u.hp == 85
    b.c.grid.get((4,3)).passable=False
    finish(b.push(b.hero, u, 1))
    assert u.cracked
    hp = u.hp
    b.hurt(u, 30, b.hero)
    assert u.hp == hp-30


def test_own_charge_hits_ally_and_breaks_shell_on_wall():
    b = fight(["free_golem","slag_slave"])
    g,a=b.foes()
    put(b,a,(1,3))
    b.choose_intent(g)
    # Умный ИИ не таранит союзника, если есть другой удар.
    assert g.intent["kind"] == "melee"
    charge = b.opposition._prepare_intent(g, next(m for m in g.edef["cycle"] if m["kind"] == "charge"))
    assert charge["kind"] == "charge" and charge["cells"]
    g.intent = charge
    assert b.intent_damage(g) == 0
    finish(b.act(g))
    assert a.hp<100
    put(b,a,(3,4))
    put(b,g,(3,3))
    put(b,b.hero,(0,4))
    g.intent.update(dir=(-1,0),cells=[(2,3),(1,3),(0,3)])
    finish(b.act(g))
    assert g.cracked


def test_draws_explode_parasite_only_after_deal():
    b = fight(["mana_tick","slag_slave"], ["gm_strike"]*10)
    p,u = b.foes()
    put(b,u,(1,3))
    assert not getattr(p,"charge",0)
    b.hand.clear()
    b.draw(5)
    assert not p.alive and u.hp == 86


def test_puppet_partner_is_free_and_not_recursive():
    b = fight(["puppeteer"], ["gm_guard"]*3)
    c,other = b.opposition.pair
    finish(b.play(c, "main", b.hero))
    assert c not in b.hand and other not in b.hand and b.energy == 8
    assert b.hero.shield == 10 and not b.opposition.pair


def test_graves_and_growth():
    b = fight(["necromancer","slag_slave"])
    n,u=b.foes()
    b.die(u)
    grave, = b.opposition.of("grave")
    b.turn += 1
    finish(b.opposition.resolve())
    new = b.foes()[-1]
    assert new is not n and new.cell == grave.cell and new.from_grave
    b.die(new)
    assert not b.opposition.of("grave")


def test_plant_and_defuse_spores():
    b = fight(["spore_shroom"])
    o = b.opposition
    v, = o.of("spore")
    play(b, "gm_step", v.cell)
    assert not o.of("spore")
    p = o.place(b.foes()[0], "spore", b.hero.cell)
    b.set_surface(p.cell, "fire")
    o.ignite()
    assert not p.alive
    o.place(b.foes()[0], "spore", (3,4))
    finish(o.resolve())
    assert o.grown == 1


def test_stolen_card_returns_once():
    b = fight(["slag_thief","slag_slave"], ["gm_guard"]*7)
    t = b.foes()[0]
    c = t.prize
    assert c not in b.draw_pile
    b.hurt(t,1,b.hero)
    loot, = b.opposition.of("loot")
    b.opposition.enter(b.hero,loot.cell)
    assert b.hand.count(c) == 1 and b.effective_cost(c)==0
    b.die(t)
    assert b.hand.count(c)==1


def test_counter_and_card_warning_follow_the_actual_target():
    from grove.enemy_view import card_warning
    b = fight(["watch_eye","sellsword"])
    eye, f = b.foes()
    put(b, f, (1,3))
    hp = b.hero.hp
    assert card_warning(b.opposition, held(b,"gm_strike"))[1]
    play(b, "gm_strike", f)
    assert eye not in b.opposition.watches and b.hero.hp <= hp-5
    assert b.opposition.counter(f)
    put(b,b.hero,(2,3))
    assert not b.opposition.counter(f)


def test_new_enemy_registration_is_local():
    from deck.model import load
    j = Journey(None, 11)
    assert not NEW.keys() & load()["enemies"]["enemies"].keys()
    assert all(j.data["enemies"]["enemies"][k]["sprite"] in ED.enemies for k in NEW)


def test_ice_has_a_direct_answer():
    b = fight(["ice_golem"], ["e_basic_attack"]*2, "elf")
    golem = b.foes()[0]
    put(b,golem,(2,3))
    play(b, "e_basic_attack", golem)
    ice, = b.opposition.of("ice")
    assert not b.free(ice.cell)
    assert ice in b.targets(b.hand[0], "main")
    play(b, "e_basic_attack", ice)
    assert b.free(ice.cell)


def test_chain_drags_ally_and_mimic_changes_intent():
    b = fight(["chain_smith","mimic"])
    smith, mimic = b.foes()
    put(b, mimic,(1,3))
    play(b, "gm_strike", mimic)
    assert mimic.intent["kind"] == "zone" and mimic.intent["dmg"] == 6
    put(b, mimic,(5,3))
    put(b, smith,(4,4))
    play(b, "gm_step", (0,2))
    assert mimic.cell[0] < 5


def test_mimic_remembers_finishing_damage_without_overkill():
    b = fight(["mimic", "slag_slave"])
    mimic, target = b.foes()
    put(b, target, (1, 3))
    target.hp = 2
    play(b, "gm_strike", target)
    assert not target.alive
    assert mimic.intent["kind"] == "zone" and mimic.intent["dmg"] == 2


def test_gust_and_storm_triangle_are_different():
    b = fight(["storm_herald"])
    assert b.opposition.gust == (1,0)
    finish(b.opposition.resolve())
    assert b.hero.cell == (2,3)
    b = fight(["storm_khan"])
    _, lines = next(b.opposition.arcs())
    assert len(lines)==3 and lines[0][0]==lines[-1][-1]
