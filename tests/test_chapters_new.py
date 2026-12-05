"""Новые главы «Спуска»: Склеп, Перевалы, Степь — данные, нежить и погода."""
from deck import model as M
from tests.test_deck import hero_battle, _foe, finish


def chapter_data():
    return {ch["id"]: ch for ch in M.load()["enemies"]["chapters"]}


def test_three_new_chapters_have_floors_elites_and_bosses():
    chapters = chapter_data()
    assert {"crypt", "pass", "steppe"} <= set(chapters)
    for cid in ("crypt", "pass", "steppe"):
        ch = chapters[cid]
        assert ch["name"] and len(ch["floors"]) == 3
        for floor in ch["floors"]:
            pools = floor["pools"]
            assert len(pools["battle"]) >= 5 and pools["elite"] and len(pools["boss"]) == 1
            assert all(p["maps"] and p["enemies"] for p in pools["battle"] + pools["elite"] + pools["boss"])


def test_new_chapter_bosses_are_known_and_have_phases():
    data = M.load()["enemies"]
    bosses = {"crypt_abbot", "crypt_warden", "lich", "yeti_alpha", "ice_queen", "frost_giant",
              "storm_herald", "storm_champion", "storm_khan"}
    assert bosses <= set(data["enemies"])
    assert all(data["enemies"][b].get("phases") for b in bosses)


def test_undead_rises_unless_burning():
    b, run = hero_battle("merc")
    h = b.hero
    for f in b.foes():
        f.alive = False
    sk = _foe(b, "skeleton", (h.cell[0] + 1, h.cell[1]))
    sk.hp = 1
    kills = run.kills
    b.hurt(sk, 20, b.hero, "melee")
    assert sk.alive and getattr(sk, "risen", False) and sk.hp == max(1, sk.max_hp // 4)
    assert run.kills == kills

    burned = _foe(b, "skeleton", (h.cell[0] + 1, h.cell[1]))
    burned.hp = 1
    burned.ds["burn"] = 1
    b.hurt(burned, 20, b.hero, "melee")
    assert not burned.alive


def test_avalanche_and_storm_telegraph_and_hit():
    for kind in ("avalanche", "storm"):
        b, _ = hero_battle("merc")
        b.env = {"kind": kind, "start": 1, "every": 1, "dmg": 5, "n": 3}
        b.turn = 1
        b.env_plan()
        assert b.env_now["kind"] == kind and b.hero.cell in b.env_now["cells"]
        hp = b.hero.hp
        finish(b.env_resolve())
        assert b.hero.hp < hp
        if kind == "avalanche":
            assert b.hero.ds["frost"] == 2 and b.hero.ds["stun"]


def test_chapter_floor_weather_reaches_fights():
    run = M.Run(seed=2, route=["pass", "swamp", "forge"])
    run.next_floor()
    kinds = {n["fight"].get("env", {}).get("kind") for n in run.floor.nodes.values() if n.get("fight")}
    assert "avalanche" in kinds

    run = M.Run(seed=2, route=["steppe", "pass", "swamp"])
    run.next_floor()
    kinds = {n["fight"].get("env", {}).get("kind") for n in run.floor.nodes.values() if n.get("fight")}
    assert "storm" in kinds


def test_new_chapter_maps_exist_in_game_data():
    from sim import expedition as X
    from sim.data import GameData
    ids = {e.get("id") for e in X.expedition_data(GameData()).encounters}
    for ch in chapter_data().values():
        for floor in ch["floors"]:
            for pools in floor["pools"].values():
                for pool in pools:
                    assert set(pool["maps"]) <= ids, (ch["id"], pool["name"])
