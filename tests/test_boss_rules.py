"""Правила боссов: раскол, указ, сердце, живой щит, раскалённая броня, клеймо."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deck import boss_rules  # noqa: E402
from deck import model as M  # noqa: E402
from deck.battle import Battle  # noqa: E402
from test_expedition import ED  # noqa: E402


def battle(eid, seed=1, deck=None):
    run = M.Run(seed=seed, hero="merc", starter=deck or ["strike", "defend"] * 5)
    fight = {"name": "Тест босса", "map": "slime_court", "enemies": [eid], "boss": True, "elite": True}
    return Battle(ED, run, fight, seed=seed)


def boss_of(b, eid):
    return next(u for u in b.foes() if u.eid == eid)


def test_every_boss_has_a_short_rule_for_the_top_bar():
    for eid in ("slime_king", "toad_queen", "kvaks", "overseer_groh", "crucible_titan", "forge_lord"):
        b = battle(eid)
        assert b.boss_rule_short, eid
        assert b.boss_rule_name, eid


def test_slime_king_splits_and_revives_half():
    b = battle("slime_king")
    king = boss_of(b, "slime_king")
    king.hp = king.max_hp // 2
    b.check_phase(king)
    twin = next(u for u in b.foes() if u.eid == "slime_twin")
    assert getattr(king, "twin", False) and getattr(twin, "twin", False)
    assert b.boss_rule_state.startswith("Деление: две половины")
    b.die(king, b.hero)
    survivor = twin
    assert getattr(survivor, "pending_twin", None) is king
    b.start_player_turn_now()
    revived = [u for u in b.foes() if u.eid == "slime_twin"]
    assert revived and all(u.alive for u in revived)
    assert b.boss_rule_data["slime_revives"] == 1


def test_toad_queen_decree_punishes_forbidden_type():
    b = battle("toad_queen", deck=["strike", "defend", "battle_rage"] * 4)
    queen = boss_of(b, "toad_queen")
    assert b.boss_rule_data["decree"]
    b.boss_rule_data["decree"] = {"attack"}
    shield = queen.shield
    card = M.Card("strike", b.run.defs)
    boss_rules.on_card_played(b, card, "main")
    assert queen.shield == shield + 8
    queen.phase = 1
    boss_rules.on_player_turn(b)
    assert len(b.boss_rule_data["decree"]) == 2


def test_kvaks_heart_blocks_damage_until_destroyed():
    b = battle("kvaks")
    king = boss_of(b, "kvaks")
    heart = king.heart
    assert heart is not None and heart.alive
    assert boss_rules.before_damage(b, king, 40, b.hero, "melee") == 10
    b.die(heart, b.hero)
    assert not heart.alive
    assert boss_rules.before_damage(b, king, 40, b.hero, "melee") == 40
    assert "разбито" in b.boss_rule_state


def test_overseer_groh_slaves_take_hits_and_explode():
    b = battle("overseer_groh")
    groh = boss_of(b, "overseer_groh")
    slaves = [u for u in b.foes() if u.eid == "chain_slave"]
    assert len(slaves) >= 2
    hp = groh.hp
    b.hurt(groh, 10, b.hero, "melee")
    assert groh.hp == hp
    assert any(s.hp < s.max_hp for s in slaves)
    slave = slaves[0]
    slave.cell = groh.cell
    b.hurt(slave, 999, b.hero, "melee")
    assert groh.hp < hp                                   # взрыв раба прошёл сквозь щит
    for s in list(slaves):
        if s.alive:
            b.hurt(s, 999, b.hero, "melee")
    hp = groh.hp
    b.hurt(groh, 10, b.hero, "melee")
    assert groh.hp < hp


def test_crucible_titan_fire_armor_and_wet_weakness():
    b = battle("crucible_titan")
    titan = boss_of(b, "crucible_titan")
    assert getattr(titan, "fireproof", False)
    cell = next(p for p in ((x, y) for x in range(b.c.grid.w) for y in range(b.c.grid.h))
                if b.free(p) and b.c.grid.get(p).terrain != "water")
    titan.cell = titan.prev_cell = cell
    b.set_surface(cell, "fire")
    assert boss_rules.before_damage(b, titan, 40, b.hero, "melee") == 20
    b.wet(titan)
    assert boss_rules.before_damage(b, titan, 40, b.hero, "melee") == 40


def test_forge_lord_brand_detonates_and_defense_cools_it():
    b = battle("forge_lord")
    forge = boss_of(b, "forge_lord")
    b.hero.ds["brand"] = 2
    hp = b.hero.hp
    boss_rules.on_player_end(b)
    assert b.hero.ds["brand"] == 0
    assert b.hero.hp < hp
    b.hero.ds["brand"] = 1
    card = M.Card("defend", b.run.defs)
    boss_rules.on_card_played(b, card, "main")
    assert b.hero.ds["brand"] == 0
