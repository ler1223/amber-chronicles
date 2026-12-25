"""Наёмник: переработка ядра — жетоны, квест «Золотое яйцо», пары и перевёртыши."""
from deck import model as M
from tests.test_grove_merc_hunter import finish, held, make_battle, play, put


def test_tokens_are_spent_on_shield_attack_and_step():
    # Жетон щита: создаётся Крепкой стойкой и тратится при следующей защите
    _, b = make_battle("merc", ["gm_guard_up", "gm_guard"], energy=5)
    play(b, "gm_guard_up")
    assert any(c.cid == "gm_tok_shield" for c in b.hand)
    hp0 = b.hero.shield
    play(b, "gm_guard")
    assert b.hero.shield == hp0 + 5 and b.hero.ds["counter"] == 1
    assert not any(c.cid == "gm_tok_shield" for c in b.hand)
    assert any(c.cid == "gm_tok_shield" for c in b.exhaust)

    # Жетон удара: Багровый обряд даёт два, Удар тратит один и бьёт на +2
    _, b = make_battle("merc", ["gm_crimson_rite", "gm_strike"], energy=5)
    foe = b.foes()[0]
    play(b, "gm_crimson_rite")
    assert sum(c.cid == "gm_tok_hit" for c in b.hand) == 2
    hp = foe.hp
    play(b, "gm_strike", foe)
    assert hp - foe.hp == 8
    assert sum(c.cid == "gm_tok_hit" for c in b.hand) == 1

    # Жетон шага: Спринт создаёт, следующий шаг тратит и добавляет Разгон
    _, b = make_battle("merc", ["gm_sprint", "gm_step"], energy=5)
    def far(card, n):
        hx, hy = b.hero.cell
        return max(b.targets(card, "main"), key=lambda p: abs(p[0] - hx) + abs(p[1] - hy))
    sprint = held(b, "gm_sprint")
    finish(b.play(sprint, "main", far(sprint, 2)))
    assert any(c.cid == "gm_tok_step" for c in b.hand)
    moment = b.hero.ds["momentum"]
    step = held(b, "gm_step")
    finish(b.play(step, "main", far(step, 3)))
    assert not any(c.cid == "gm_tok_step" for c in b.hand)
    assert b.hero.ds["momentum"] == min(5, moment + 3 + 1)


def test_golden_egg_accumulates_and_hatches():
    _, b = make_battle("merc", ["gm_gold_clutch", "gm_guard", "gm_strike", "gm_step"], energy=8)
    foe = b.foes()[0]
    foe.hp = foe.max_hp = 200
    b.draw_pile.extend([M.Card("gm_guard", b.run.defs), M.Card("gm_step", b.run.defs)])
    play(b, "gm_gold_clutch")
    egg = next(c for c in b.hand if c.cid == "gm_tok_egg")
    assert egg.egg_charges == 0 and "0/3" in egg.text("main")
    play(b, "gm_guard")
    assert egg.egg_charges == 1 and "1/3" in egg.text("main")
    play(b, "gm_strike", foe)
    assert egg.egg_charges == 2
    energy = b.energy
    step = held(b, "gm_step")
    finish(b.play(step, "main", b.targets(step, "main")[0]))
    assert egg not in b.hand and egg in b.exhaust
    assert foe.ds["fracture"] == 2 and foe.hp <= 200 - 6 - 6
    assert b.energy == energy - 1 + 1
    assert len([c for c in b.hand if c.cid in ("gm_guard", "gm_step")]) >= 2


def test_pair_cards_return_each_other_once_per_turn():
    _, b = make_battle("merc", ["gm_warmup", "gm_windup"], energy=8)
    play(b, "gm_windup")                         # партнёра ещё нет в сбросе — возврат не тратится
    play(b, "gm_warmup")                         # возвращает Завестись
    assert any(c.cid == "gm_windup" for c in b.hand)
    play(b, "gm_windup")                         # возвращает Разминку
    assert any(c.cid == "gm_warmup" for c in b.hand)
    play(b, "gm_warmup")                         # второй раз за ход возврата уже нет
    assert not any(c.cid == "gm_windup" for c in b.hand)
    assert b.hero.ds["momentum"] >= 2

    _, b = make_battle("merc", ["gm_shove", "gm_corner"], energy=6)
    foe, other = b.foes()[:2]
    p = next(p for p in b.c.grid.in_radius(b.hero.cell, 1)
             if p != b.hero.cell and b.c.grid.get(p) is not None and b.c.grid.get(p).passable and b.free(p))
    put(b, foe, p)
    foe.hp = foe.max_hp = 100
    play(b, "gm_shove", foe)
    other.cell = p if b.free(p) else other.cell
    put(b, other, p)
    other.hp = other.max_hp = 100
    play(b, "gm_corner", other)
    assert any(c.cid == "gm_shove" for c in b.hand)


def test_flip_cards_change_form_once_per_turn():
    _, b = make_battle("merc", ["gm_breath"], energy=6)
    card = held(b, "gm_breath")
    finish(b.play(card, "main", b.hero))
    assert held(b, "gm_breath").name == "Второй ветер"
    assert held(b, "gm_breath").d["type"] == "attack"
    foe = b.foes()[0]
    hp = foe.hp
    finish(b.play(held(b, "gm_breath"), "main", foe))
    assert hp - foe.hp == 4
    assert not any(c.cid == "gm_breath" for c in b.hand)

    _, b = make_battle("merc", ["gm_turn_shield"], energy=6)
    finish(b.play(held(b, "gm_turn_shield"), "main", b.hero))
    assert b.hero.shield == 5 and held(b, "gm_turn_shield").name == "Разворот щита · Удар"
    foe = b.foes()[0]
    hp = foe.hp
    finish(b.play(held(b, "gm_turn_shield"), "main", foe))
    assert hp - foe.hp == 6


def test_finisher_corner_wall_and_iron_skin():
    # Сокрушительный наскок тратит до 4 Разгона
    _, b = make_battle("merc", ["gm_finisher"], energy=4, momentum=4)
    foe = b.foes()[0]
    foe.hp = foe.max_hp = 100
    play(b, "gm_finisher", foe)
    assert b.hero.ds["momentum"] == 0 and foe.ds["stun"]
    assert foe.hp <= 100 - 4 - 4 * 2

    # Загнать в угол: у стены — оглушение и Надлом 2, иначе толчок 2
    _, b = make_battle("merc", ["gm_corner"], energy=5)
    foe = b.foes()[0]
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
    put(b, foe, spot[0])
    put(b, b.hero, spot[1])
    foe.hp = foe.max_hp = 100
    play(b, "gm_corner", foe)
    assert foe.ds["stun"] and foe.ds["fracture"] == 2

    # Железная кожа: урон от шипов накладывает Надлом
    _, b = make_battle("merc", ["gm_iron_skin"], energy=5)
    foe = b.foes()[0]
    put(b, foe, (b.hero.cell[0] + 1, b.hero.cell[1]))
    finish(b.play(held(b, "gm_iron_skin"), "main", b.hero))
    hp = foe.hp
    finish(b.strike(foe, b.hero, 1))
    assert foe.hp == hp - 4 and foe.ds["fracture"] == 1
