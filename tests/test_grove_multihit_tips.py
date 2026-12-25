"""Мультиудар показывается как несколько ударов; подсказки по объектам на поле."""
from types import SimpleNamespace

import pygame

from deck import model as M
from deck.battle import finish
from grove import field_tips
from grove.impact import draw_contact
from grove.screens import GroveFightScreen, GroveGame
from grove.volume_fx import VolumeFX
from tests.test_expedition import ED
from tests.test_grove_fixes import paint, ready_pygame
from tests.test_grove_merc_hunter import make_battle, play, held
from tests.test_poison_visual import make_view


def test_multihit_events_carry_hit_order_and_numbers_do_not_merge():
    j, b = make_battle("merc", ["gm_drill_knives"])
    foe = b.foes()[0]
    play(b, "gm_drill_knives", foe)
    events = [e for e in b.c.events if e.get("t") == "damage" and e["unit"] is foe
              and e["kind"] == "melee"]
    assert [e["multi"] for e in events] == [(1, 2), (2, 2)]
    assert sum(e["amount"] for e in events) == 4

    v, target = make_view()
    v.multi_strikes = True
    for index in (1, 2):
        v.consume([{"t": "damage", "unit": target, "amount": 4, "absorbed": 0, "kind": "melee",
                    "tag": None, "blocked": None, "cover": False, "multi": (index, 2)}])
    texts = [f for f in v.fx if f.kind == "text" and getattr(f, "series", None) == "multi"]
    assert len(texts) == 2
    assert {f.s for f in texts} == {"-4"}
    assert len({round(f.x) for f in texts}) == 2             # разнесены веером, а не столбиком
    assert all(not getattr(f, "dmg", None) for f in texts)   # обычное схлопывание их не трогает


def test_multihit_volume_slash_varies_and_contact_accepts_variant():
    view = SimpleNamespace(clock=0.0, ground_pos=lambda u: (10.0, 10.0))
    fx = VolumeFX(view)
    hero = SimpleNamespace(team=0, id=1)
    foe = SimpleNamespace(team=1, id=2)
    fx.record([{"t": "damage", "unit": foe, "amount": 4, "absorbed": 0, "kind": "melee",
                "tag": None, "multi": (2, 2)}], hero, "merc", 0.08)
    slashes = [(duration, args) for _start, duration, draw, args in fx.effects if draw.__name__ == "slash"]
    assert slashes and slashes[0][0] == 0.17
    assert slashes[0][1][-1] == 2

    ready_pygame()
    surf = pygame.Surface((120, 120))
    surf.fill((0, 0, 0))
    view = SimpleNamespace(clock=4.92, cam=lambda pos: pos)
    draw_contact(surf, view, (4.9, (60, 60), False, True, 2))
    assert surf.get_at((60, 60))[:3] != (0, 0, 0)


def test_battle_multihit_screen_plays_as_separate_strikes():
    ready_pygame()
    j, b = make_battle("merc", ["gm_drill_knives"])
    game = GroveGame(j, ED, "oak")
    game.sync_ground = True
    screen = game.scene = GroveFightScreen(game, b)
    paint(screen)
    card = held(b, "gm_drill_knives")
    target = b.targets(card, "main")[0]
    screen.fire(card, "main", target)
    saw_contacts = False
    for _ in range(180):
        screen.update(.025)
        if screen.contacts and not saw_contacts:
            paint(screen)
            saw_contacts = True
        if target.hp < 100 and not screen.busy:
            break
    assert 100 - target.hp == 4
    assert saw_contacts


def test_field_tips_cover_merc_tiles_and_enemy_objects():
    j, b = make_battle("merc", ["gm_strike"])
    cells = [p for p in b.c.grid.in_radius(b.hero.cell, 3)
             if b.free(p) and p != b.hero.cell]
    p1, p2, p3, p4, p5, p6, p7 = cells[:7]
    b.company.plant(p1, "3")
    rows = field_tips.rows(b, p1)
    assert any("Знамя" in title and "Надлом 2" in body for title, body, _ in rows)
    assert field_tips.has_object(b, p1)

    b.company.plant_post(p2)
    rows = field_tips.rows(b, p2)
    assert any(title == "Тренировочный столб" and "Закалка: 0/3" in body for title, body, _ in rows)
    b.company.posts[p2] = 2
    b.field_tiles[p2] = ("post", 2)
    assert any("Закалка: 2/3" in body for _, body, _ in field_tips.rows(b, p2))

    b.company.walls.add(p3)
    assert any(title == "Частокол" for title, _, _ in field_tips.rows(b, p3))

    b.techniques.traps[p4] = "spikes"
    b.traps[p4] = 5
    rows = field_tips.rows(b, p4)
    assert any("Шипы на тропе" in title and "5 урона" in body and "Кровотечение 2" in body
               for title, body, _ in rows)

    b.field_tiles[p5] = ("lure", 2)
    assert any(title == "Приманка" for title, _, _ in field_tips.rows(b, p5))

    b.techniques.dummy(p6)
    assert any("Мишень" in title for title, _, _ in field_tips.rows(b, p6))

    owner = b.foes()[0]
    crystal = b.opposition.place(owner, "crystal", b.hero.cell, radius=5,
                                 payload=M.Card("gm_strike", b.run.defs))
    assert crystal is not None
    rows = field_tips.rows(b, crystal.cell)
    assert any("Пленённая карта" in title and "Удар" in title and "Внутри" in body
               for title, body, _ in rows)

    bomb = b.opposition.place(owner, "bomb", b.hero.cell, turns=2, radius=5)
    assert bomb is not None
    rows = field_tips.rows(b, bomb.cell)
    assert any(title == "Бомба" and "взорвёт" in body for title, body, _ in rows)

    grave = b.opposition.place(owner, "grave", b.hero.cell, radius=5)
    assert grave is not None
    rows = field_tips.rows(b, grave.cell)
    assert any(title == "Могила" and "воскрешение" in body for title, body, _ in rows)

    b.graves = {p7: ("skeleton", b.turn + 1)}
    assert any("Могила" in title and "восстанет" in body for title, body, _ in field_tips.rows(b, p7))


def test_battle_hover_shows_field_object_tooltip():
    ready_pygame()
    j, b = make_battle("merc", ["gm_strike"])
    cell = next(p for p in b.c.grid.in_radius(b.hero.cell, 2)
                if b.free(p) and p != b.hero.cell)
    b.company.plant(cell, "temper")
    game = GroveGame(j, ED, "oak")
    game.sync_ground = True
    screen = game.scene = GroveFightScreen(game, b)
    paint(screen)
    from ui import projection as P
    x, y = screen.view.cam(P.cell_screen(cell))
    screen.mouse = (round(x), round(y - 10))
    rows = screen.field_tip_rows(screen.mouse)
    assert any("Знамя" in title and "Холодная ковка" in title for title, _, _ in rows)
    surf = pygame.Surface((1280, 800))
    screen.draw_tip(surf)
