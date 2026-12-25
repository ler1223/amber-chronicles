"""Наёмник и Охотница в «Большой вылазке»: карты, печати, школы, среда и враги."""
import json
import os
from pathlib import Path

import pygame
import pytest

from deck import bot, cardface as CF, model as M, seal_art
from deck.battle import finish
from grove import hunter_cards as HC, merc_cards as MC
from grove.combat import GroveBattle
from grove.panels import ICONS
from grove.run import Journey, SEALS, fits
from grove.screens import GroveGame
from grove.trails import LANDS, free_plan
from grove.voyage import Voyage, WAX_FOR_OPENING
from tests.test_expedition import ED


ROOT = Path(__file__).resolve().parents[1]


def put(b, unit, cell):
    b.c._place(unit, cell, 0.0)


def nearby_free(b, unit, dx=1, dy=0):
    hx, hy = b.hero.cell
    for sx, sy in ((dx, dy), (-dx, -dy), (dy, dx), (-dy, -dx), (1, 1), (-1, -1)):
        p = (hx + sx, hy + sy)
        cell = b.c.grid.get(p)
        if cell is not None and b.free(p, exclude=unit):
            return p
    return b.hero.cell


def make_battle(hero, cards, *, energy=9, shield=0, momentum=0, focus=False, hunt=0,
                marks=None, foe_hp=100):
    j = Journey(None, 5, hero)
    j.cleared = {1, 2, 3}
    j.start(4)
    j.custom = True
    j.run.deck = [M.Card(cid, j.run.defs) for cid in cards]
    j.run.album = list(j.run.deck)
    j.marks = {}
    if marks:
        by_cid = {c.cid: c for c in j.run.deck}
        for cid, keys in marks.items():
            host = by_cid[cid]
            j.marks[host.uid] = [{"key": k, "partner": None} for k in keys]
    j.refresh_pyro()
    b = GroveBattle(ED, j)
    b.energy = energy
    b.hero.shield = shield
    b.hero.ds["momentum"] = momentum
    b.hero.ds["focus"] = focus
    b.hero.ds["hunt"] = hunt
    for i, foe in enumerate(b.foes()):
        foe.hp = foe.max_hp = foe_hp
        foe.shield = 0
        foe.ds["mark"] = 0
        place = [(1, 0), (0, 1), (2, 0), (0, 2), (-1, 0), (0, -1)][i % 6]
        put(b, foe, nearby_free(b, foe, *place))
    return j, b


def held(b, cid):
    return next(c for c in b.hand if c.cid == cid)


def play(b, cid, target=None, mode="main"):
    c = held(b, cid)
    ts = b.targets(c, mode)
    assert ts, (cid, mode, c.text(mode))
    finish(b.play(c, mode, target if target is not None else ts[0]))


def test_cards_seals_art_and_text_are_complete():
    assert len(MC.CARDS) == 205 and len(HC.CARDS) == 212
    assert len(MC.pool_ids()) == 166 and MC.RETIRED <= set(MC.CARDS)
    assert not (MC.RETIRED & set(MC.pool_ids()))
    assert MC.CARDS["gm_hatchet"]["cost"] == 0  # заметка 24.12: цена 0, иначе теряет смысл
    assert sum(bool(d["main"].get("power")) for d in MC.CARDS.values()) == 26
    assert sum(bool(d["main"].get("power")) for d in HC.CARDS.values()) == 24
    assert len(MC.SEALS) == 51 and len(HC.SEALS) == 51
    assert not (set(MC.CARDS) & set(MC.SEALS)) and not (set(HC.CARDS) & set(HC.SEALS))
    assert {"Натиск", "Стойка", "Надлом", "Вуаль"} <= {M.tag_label(t) for d in MC.CARDS.values() for t in d["tags"]}
    assert {"Прицел", "Колчан", "Засада", "Метка", "Цепочка", "Яд"} <= {
        M.tag_label(t) for d in HC.CARDS.values() for t in d["tags"]}
    assert "charge" in M.TAG_LABELS and M.tag_label("charge") == "Натиск"
    assert "aim" in M.TAG_LABELS and M.tag_label("aim") == "Прицел"

    for hero, module in (("merc", MC), ("hunter", HC)):
        j = Journey(None, 5, hero)
        defs = j.data["cards"]["cards"]
        ills = []
        for cid, d in module.CARDS.items():
            c = M.Card(cid, defs)
            assert c.text("main").strip() and c.text("main") != "—"
            assert c.cost >= 1 or cid == "gm_hatchet", cid
            assert d["type"] in ("attack", "skill", "power"), cid
            if d["type"] == "power":
                assert "До конца боя" in c.text("main")
                assert any(module.fits(c, key) for key in module.SEALS), cid
            assert d["main"].get("vfx"), cid
            ills.append(tuple(d["ill"]))
            assert CF.illustration(d["ill"], (20, 30)) is not None, (cid, d["ill"][0])
        assert len(ills) == len(set(ills)), hero
        assert sum(1 for d in module.CARDS.values() if d.get("deck_unique")) >= 1
        for cid in module.BASIC.values():
            assert cid in module.CARDS
        for key in module.SEALS:
            assert key in SEALS and key in ICONS
            img = seal_art.icon(ICONS[key], 64)
            assert img is not None and img.get_at((0, 0)).a == 0 and img.get_at((32, 32)).a > 128
            hosts = [cid for cid in module.CARDS if module.fits(M.Card(cid, defs), key)]
            assert hosts, key
            assert SEALS[key].text
        # Чужие карты не попадают в данные другого героя.
        other = Journey(None, 5, "elf").data["cards"]["cards"]
        assert not any(cid in other for cid in module.CARDS if cid.startswith(("gm_", "gh_")))


@pytest.mark.parametrize("hero,module,tag", [("merc", MC, "Натиск"), ("hunter", HC, "Прицел")])
def test_campaign_schools_start_and_rewards(hero, module, tag, tmp_path):
    j = Journey(tmp_path / f"{hero}.json", 5, hero)
    assert len(j.trails) == 4
    themes = ("Натиск", "Стойка", "Надлом") if hero == "merc" else ("Прицел", "Колчан", "Засада")
    for level, expected in enumerate(themes, 1):
        j = Journey(None, 5, hero)
        j.cleared = {1, 2, 3}
        j.start(level)
        school = j.sortie
        assert school.theme == expected
        assert len(school.starter) == 10 and len(school.opening) == 5
        expected_size = {"Натиск": 16, "Стойка": 19, "Надлом": 17,
                         "Прицел": 19, "Засада": 19, "Колчан": 22}[expected]
        assert len(set(school.cards)) == expected_size and len(school.seals) == 12
        assert all(cid in j.data["cards"]["cards"] for cid in (*school.starter, *school.cards))
        b = GroveBattle(ED, j)
        assert set(c.cid for c in b.hand) == set(school.opening)
        host = next(c for c in j.run.deck if j.slots(c))
        assert all(fits(host, m["key"]) for m in j.slots(host))
        j.phase = "reward"
        offers = j.offers()
        assert "skip" in offers
        assert all(o in j.card_pool() or o == "skip" for o in offers)
        pick = next(o for o in offers if o not in ("skip", "relic") and not j.is_seal_offer(o))
        j.accept(pick)
        assert j.phase == "reward" and j.reward_step == "seals"
        seal_offers = [o for o in j.offers() if j.is_seal_offer(o)]
        assert seal_offers and all(j.hosts(o) for o in seal_offers)
        hosts = j.hosts(seal_offers[0])
        assert hosts
        j.accept(seal_offers[0], host=hosts[0])
        # сохранение и загрузка не теряют новые карты и печати
        p = tmp_path / f"{hero}{level}.json"
        j.path = p
        j.save()
        loaded = Journey(p)
        assert [c.cid for c in loaded.run.deck] == [c.cid for c in j.run.deck]
        assert loaded.marks == j.marks


def test_big_expedition_pool_campaign_and_draft_packs():
    for hero, module in (("merc", MC), ("hunter", HC)):
        j = Journey(None, 5, hero)
        j.cleared = {1, 2, 3}
        j.start(4, draft=True)
        pool = module.pool_ids() if hasattr(module, "pool_ids") else tuple(module.CARDS)
        assert set(pool) <= set(j.catalogue())
        assert set(pool) <= set(j.card_pool()) | {c.cid for c in j.run.deck}
        if hasattr(module, "RETIRED"):
            assert not (set(module.RETIRED) & (set(j.catalogue()) | set(j.card_pool())))
        v = Voyage(j)
        assert v.s["choices"] and len(v.s["choices"]) == 3
        v.choose_global(v.s["choices"][0])
        assert len(v.s["packs"]) == 3
        kinds = [p["kind"] for p in v.s["packs"]]
        assert kinds == ["plain", "wax", "old"]
        for p in v.s["packs"]:
            assert all(cid in module.CARDS for cid in p["opening"])
        wax_pack = v.s["packs"][1]
        for _ in range(3):
            p = v.reveal(0)
            if p["kind"] == "wax":
                waxed = {i["cid"]: i["wax"] for i in p["items"] if i["wax"]}
                for cid, keys in waxed.items():
                    if cid in WAX_FOR_OPENING:
                        assert WAX_FOR_OPENING[cid] in keys
            v.collect(0, [0] if p["take"] == 1 else [0, 1])
        v.launch()
        assert j.phase == "battle" and len(j.run.deck) >= 10
        b = GroveBattle(ED, j)
        assert b.hero


def test_merc_momentum_skid_and_unstoppable():
    j, b = make_battle("merc", ["gm_skid", "gm_step", "gm_charge", "gm_unstoppable", "gm_press"])
    hero = b.hero
    start_mom = hero.ds["momentum"]
    assert start_mom == 0
    step = held(b, "gm_step")
    finish(b.play(step, "main", b.targets(step, "main")[0]))
    assert b.walked >= 1 and hero.ds["momentum"] == min(5, start_mom + b.walked)
    # Резкая остановка превращает Разгон в защиту и обнуляет его
    hero.ds["momentum"] = 3
    shield0 = hero.shield
    skid = held(b, "gm_skid")
    finish(b.play(skid, "main", hero))
    assert hero.shield == shield0 + 3 + 3 * 2 and hero.ds["momentum"] == 0
    # Неудержимый сохраняет Разгон между ходами и даёт +1 в начале хода
    play(b, "gm_unstoppable")
    hero.ds["momentum"] = 4
    finish(b.end_turn())
    assert hero.ds["keep_mom"] and hero.ds["momentum"] == 5


def test_merc_stance_shield_counter_thorns_and_slam():
    j, b = make_battle("merc", ["gm_brace", "gm_wall", "gm_slam", "gm_thorns", "gm_fort"],
                       shield=12, energy=9)
    hero = b.hero
    finish(b.play(held(b, "gm_brace"), "main", hero))
    assert hero.shield == 12 + 5 and hero.ds["counter"] == 0
    # Первый ближний удар по герою после «Принять удар» даёт контратаку 1
    foe = b.foes()[0]
    put(b, foe, (hero.cell[0] + 1, hero.cell[1]))
    foe.hp = foe.max_hp = 100
    hp_hero, hp_foe = hero.hp, foe.hp
    finish(b.strike(foe, hero, 2))
    finish(b.react())
    assert hero.ds["counter"] == 0 and foe.hp < hp_foe and hero.hp == hp_hero
    # Стена щитов: 8 защиты; при 10+ тратит 5 защиты и толкает соседей на 2
    j2, b2 = make_battle("merc", ["gm_wall", "gm_slam", "gm_thorns"], shield=12, energy=9)
    h2 = b2.hero
    a2 = b2.foes()[0]
    put(b2, a2, (h2.cell[0] + 1, h2.cell[1]))
    finish(b2.play(held(b2, "gm_wall"), "main", h2))
    assert h2.shield == 12 + 8 - 5 and a2.cell != (h2.cell[0] + 1, h2.cell[1])
    # Удар телом считается от текущей защиты (Вуаль усиливает атаки от защиты)
    slam = held(b2, "gm_slam")
    target = next(u for u in b2.foes() if u.alive)
    p = next(p for p in b2.c.grid.in_radius(h2.cell, 1)
             if p != h2.cell and b2.c.grid.get(p) is not None and b2.c.grid.get(p).passable and b2.free(p))
    put(b2, target, p)
    target.hp = target.max_hp = 100
    before = h2.shield
    expected = (3 + min(before, 16)) * (100 + 20 * h2.ds.get("silver", 0)) // 100
    assert b2.damage_preview(slam, "main")[0] == expected
    hp = target.hp
    finish(b2.play(slam, "main", target))
    assert target.hp == hp - expected or not target.alive
    # Шипы, защита и Надлом соседям
    h2.ds["thorns"] = 0
    shield_before = h2.shield
    finish(b2.play(held(b2, "gm_thorns"), "main", h2))
    assert h2.ds["thorns"] == 3 and h2.shield == shield_before + 3
    j3, b3 = make_battle("merc", ["gm_fort", "gm_slam"], shield=10)
    h3 = b3.hero
    finish(b3.play(held(b3, "gm_fort"), "main", h3))
    assert h3.shield == 20 and h3.ds["fort"] == 1 and h3.ds["counter"] == 0


def test_merc_fracture_push_collision_and_payoffs():
    # Фракттура усиливает столкновение и тратится на 1
    j, b = make_battle("merc", ["gm_break", "gm_crumble", "gm_collide", "gm_shove"], energy=9)
    foe = b.foes()[0]
    grid = b.c.grid
    spot = None
    for p, cell in grid.cells.items():
        if not cell.passable:
            continue
        nxt = (p[0] + 1, p[1])
        behind = (p[0] - 1, p[1])
        c1, c2 = grid.get(nxt), grid.get(behind)
        if (c1 is None or not c1.passable or not b.free(nxt)) and c2 is not None and c2.passable and b.free(behind):
            spot = (p, behind)
            break
    assert spot
    put(b, foe, spot[0])
    put(b, b.hero, spot[1])
    foe.hp = foe.max_hp = 100
    foe.ds["fracture"] = 3
    finish(b.push(b.hero, foe, 2))
    assert foe.hp < 100 and foe.ds["fracture"] == 2
    # Расколоть: +4 урона за каждый Надлом и обнуляет его
    j2, b2 = make_battle("merc", ["gm_crumble", "gm_collide"], energy=9)
    foe2 = b2.foes()[0]
    foe2.hp = 100
    foe2.ds["fracture"] = 3
    crumble = held(b2, "gm_crumble")
    assert b2.damage_preview(crumble, "main") == [6]   # предпросмотр без цели не знает Надлом
    finish(b2.play(crumble, "main", foe2))
    assert foe2.hp == 100 - (6 + 3 * 4) and foe2.ds["fracture"] == 0
    # Столкнуть включает двойные столкновения
    collide = held(b2, "gm_collide")
    finish(b2.play(collide, "main", foe2))
    assert b2.collide_k == 2


def test_hunter_focus_preview_and_consumption():
    j, b = make_battle("hunter", ["gh_aim", "gh_shot_aim", "gh_focus_ring"], energy=9)
    hero, foe = b.hero, b.foes()[0]
    play(b, "gh_aim")
    assert hero.ds["focus"]
    shot = held(b, "gh_shot_aim")
    assert b.damage_preview(shot, "main") == [4 * 2 + 2]
    finish(b.play(shot, "main", foe))
    assert foe.hp == 100 - (4 * 2 + 2) and not hero.ds["focus"]
    # Перекрестье даёт Прицел и удваивает следующую атаку
    play(b, "gh_focus_ring")
    assert hero.ds["focus"] and b.double_attacks == 1


def test_quiver_finisher_counts_only_played_arrows():
    _, b = make_battle("hunter", ["gh_field_7", "gh_chase_shot", "gh_hunt_final"])
    foe = b.foes()[0]
    play(b, "gh_field_7")
    assert len([c for c in b.hand if c.cid == "arrow"]) == 3
    play(b, "gh_chase_shot", foe)
    play(b, "arrow", foe)
    play(b, "arrow", foe)
    play(b, "gh_hunt_final", foe)
    assert foe.hp == 100 - 5 - 6 - 14
    assert b.hero.ds["hunt"] == 0 and b.hunter_kit.played == 2


def test_hunter_traps_evasion_line_and_chain():
    j, b = make_battle("hunter", ["gh_trap", "gh_slip", "gh_line", "gh_follow_echo", "gh_mark_shot"],
                       energy=9, marks={"gh_trap": ["gh_s_trap_power"]})
    hero = b.hero
    trap = held(b, "gh_trap")
    # Ставим капкан на свободную клетку в 1 от врага и заставляем врага войти
    foe = b.foes()[0]
    cell = next(p for p in b.c.grid.in_radius(foe.cell, 2)
                if b.free(p) and p != hero.cell and b.c.grid.get(p).passable)
    finish(b.play(trap, "main", cell))
    assert b.traps[cell] == 11
    # Враг идёт в капкан: урон 8+3, корни и капкан исчезает
    path = b.paths(foe, 2).get(cell)
    assert path, (foe.cell, cell)
    finish(b.walk(foe, path))
    assert foe.hp == 100 - 11 and foe.ds["root"] >= 1 and cell not in b.traps
    # Уворот: следующий ближний/дальний удар промахивается
    b.energy = 9
    finish(b.play(held(b, "gh_slip"), "main", b.targets(held(b, "gh_slip"), "main")[0]))
    hp = hero.hp
    finish(b.hurt(hero, 12, foe, "shot"))
    assert hero.hp == hp and hero.ds["evasion"] == 0
    # Линия: выстрел бьёт врагов на одной линии
    b.energy = 9
    row = hero.cell[1]
    line_cells = [p for p in sorted(b.c.grid.cells) if p[1] == row and b.c.grid.get(p).passable
                  and 0 < p[0] - hero.cell[0] <= 5 and b.los(hero.cell, p)]
    if len(line_cells) >= 2:
        other = b.foes()[1]
        put(b, foe, line_cells[0])
        put(b, other, line_cells[1])
        hp1, hp2 = foe.hp, other.hp
        finish(b.play(held(b, "gh_line"), "main", foe))
        assert foe.hp < hp1 and other.hp < hp2
    # Цепочка: после трёх карт [Колчан] за ход сама играется из руки
    j2, b2 = make_battle("hunter", ["gh_mark_shot", "gh_chase_shot", "gh_hunt_call", "gh_follow_echo"],
                         energy=20)
    for cid in ("gh_mark_shot", "gh_chase_shot", "gh_hunt_call"):
        play(b2, cid)
    assert "gh_follow_echo" in [c.cid for c in b2.used]
    assert any(f.hp < 100 for f in b2.foes())


def test_mercenary_and_huntress_seals_decorate_reset_and_preview(tmp_path):
    j, b = make_battle("merc", ["gm_strike", "gm_charge"], marks={"gm_strike": ["gm_s_ram"]})
    press = held(b, "gm_strike")
    assert "Разгон 3+" in press.text("main") or "Разгон 3" in press.text("main")
    assert any(c.get("plus") == 4 for c in press.d["main"].get("if", []))
    b.hero.ds["momentum"] = 3
    assert b.damage_preview(press, "main")[0] == 6 + 4 + 3
    # Снятие печати возвращает исходный текст и урон
    j.marks = {}
    j.refresh_pyro()
    press = held(b, "gm_strike")
    assert not any(c.get("plus") == 4 for c in press.d["main"].get("if", []))
    # Просмотр и установка печати через Voyage
    jv = Journey(tmp_path / "hunt_voyage.json", 7, "hunter")
    jv.cleared = {1, 2, 3}
    jv.start(4, draft=True)
    v = Voyage(jv)
    v.choose_global(v.s["choices"][0])
    v.s["stock"] = ["gh_s_focus"]
    card = next(c for c in jv.run.album if HC.fits(c, "gh_s_focus"))
    v.install(card, "gh_s_focus")
    loaded = Journey(jv.path)
    assert any(m["key"] == "gh_s_focus" for m in loaded.slots(loaded.card_by_uid(card.uid)))
    assert "Прицел" in loaded.card_by_uid(card.uid).text("main") or "Прицел" in loaded.card_by_uid(card.uid).text()
    # Широкий шаг и острая печать капкана меняют параметры
    c = M.Card("gh_trap", jv.run.defs)
    HC.decorate(c, ["gh_s_trap_power"])
    assert next(o for o in c.d["main"]["do"] if o["op"] == "trap")["n"] == 11
    c2 = M.Card("gm_charge", j.run.defs)
    MC.decorate(c2, ["gm_s_wide"])
    assert c2.d["main"]["step"] == 4


def test_all_new_cards_play_without_errors():
    for hero, module in (("merc", MC), ("hunter", HC)):
        for cid in module.CARDS:
            j, b = make_battle(hero, [cid, module.BASIC["movement"]], energy=9, shield=10,
                               momentum=3, focus=True, hunt=3)
            c = next(x for x in b.hand if x.cid == cid)
            if "unactivatable" in M.card_rules(c.d):
                assert not b.targets(c, "main") and not b.targets(c, "alt")
                continue
            if cid == "gh_field_2":
                b.foes()[0].ds["poison"] = 4
            modes = [(mode, b.targets(c, mode)) for mode in ("main", "alt")]
            mode, targets = next((m, t) for m, t in modes if t)
            finish(b.play(c, mode, targets[0]))
            assert (c not in b.hand or c in b.used or c in b.exhaust
                    or "finale" in M.card_rules(c.d) or getattr(c, "_merc_flip", False))


def test_new_enemies_and_encounters_work():
    data = json.loads((ROOT / "data" / "deck" / "enemies.json").read_text(encoding="utf-8"))
    for eid in ("sellsword", "bounty_hunter", "bog_trapper", "head_taker"):
        e = data["enemies"][eid]
        assert e["name"] and e["sprite"] and e["role_name"] and e["tactic"] and e["about"]
        assert e["cycle"]
    found = {}
    for seed in range(100):
        plan = free_plan(seed)
        for block in plan:
            for kind, name, _ in block.encounters:
                if kind == "battle" and name in ("Наёмные клинки", "Засада на перевале", "Ловчие головы"):
                    found.setdefault(name, seed)
    assert set(found) == {"Наёмные клинки", "Засада на перевале", "Ловчие головы"}
    for name, seed in found.items():
        j = Journey(None, seed, "merc")
        j.cleared = {1, 2, 3}
        j.start(4)
        j.stage = [e[1] for e in j.sortie.route].index(name)
        j.phase = "battle"
        b = GroveBattle(ED, j)
        assert b.foes() and all(u.eid in data["enemies"] for u in b.foes())
        for _ in range(3):
            b.hero.hp = b.hero.max_hp
            finish(b.end_turn())
        assert b.turn >= 4


def test_new_tags_and_mechanics_have_in_game_descriptions():
    from grove.panels import GROVE_TAG_INFO, grove_lookup
    for key in ("Гон", "Преследование", "Сокол"):
        assert not grove_lookup(key) and not grove_lookup(key, "g")
    for key in ("Колчан", "Стрела", "Пристрелка"):
        assert grove_lookup(key) and grove_lookup(key, "g")
    words = ("Прицел", "Натиск", "Стойка", "Засада", "Надлом",
             "Метка", "Цепочка", "Яд", "Вуаль", "Вскипание")
    for word in words:
        assert M.lookup(word), word
        assert M.lookup(word, "g"), word
        assert grove_lookup(word), word
        assert grove_lookup(word, "g"), word
    for tag in ("Натиск", "Стойка", "Надлом", "Прицел", "Засада",
                "Метка", "Цепочка", "Яд", "Резонанс", "Вуаль"):
        assert tag in M.TAG_INFO and tag in GROVE_TAG_INFO


def test_opening_screen_renders_hero_wax_seals(tmp_path):
    from grove.table import Opening, Table
    from tests.test_grove_fixes import paint, ready_pygame
    ready_pygame()
    for hero in ("merc", "hunter"):
        j = Journey(tmp_path / f"{hero}_opening.json", 5, hero)
        j.cleared = {1, 2, 3}
        j.start(4, draft=True)
        v = Voyage(j)
        v.choose_global(v.s["choices"][0])
        game = GroveGame(j, ED, "oak")
        table = Table(game, "packs")
        for i in range(len(v.s["packs"])):
            opening = Opening(table, i)
            waxes = [w for item in opening.pack["items"] for w in item["wax"]]
            if opening.pack["kind"] == "wax":
                assert any(w.startswith(("gm_s_", "gh_s_")) for w in waxes), waxes
            for w in waxes:
                assert w in SEALS and SEALS[w].name
            img = paint(opening)
            assert img.get_size() == (1280, 800)


def test_grove_battle_screen_paints_for_both_heroes(tmp_path):
    from tests.test_grove_fixes import paint, ready_pygame
    ready_pygame()
    for hero, module in (("merc", MC), ("hunter", HC)):
        j = Journey(tmp_path / f"{hero}_ui.json", 5, hero)
        j.cleared = {1, 2, 3}
        j.start(1)
        game = GroveGame(j, ED, "oak")
        game.battle()
        scene, b = game.scene, game.scene.b
        for _ in range(15):
            scene.update(.05)
        img = paint(scene)
        assert img.get_size() == (1280, 800)
        assert b.hero is not None
        # портрет героя встраивается в левую панель
        from grove.lobby import hero_portrait
        assert hero_portrait(hero, 32).get_at((16, 16)).a > 0
