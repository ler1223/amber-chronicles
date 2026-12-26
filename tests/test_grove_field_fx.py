"""Спрайты и анимации временных объектов поля Рощи (ui/grove_field_fx.py)."""
import pygame

from tests.test_grove_fixes import paint
from tests.test_grove_merc_fx import screen_for
from tests.test_grove_merc_hunter import put
from ui import grove_field_fx as GFX


def test_every_field_kind_has_sprite():
    for kind in ("bomb", "rod", "bud", "spore", "crystal", "ice", "loot", "bone", "grave", "ward", "banner"):
        img = GFX._image_for(kind, (2, 3))
        assert isinstance(img, pygame.Surface) and img.get_width() > 8 and img.get_height() > 8, kind


def test_field_pieces_are_drawn_in_world_items():
    _, b, _, s = screen_for(["gm_strike"])
    own = b.foes()[0]
    kinds = ("ice", "bomb", "crystal", "loot", "banner", "ward", "bud", "spore", "bone", "grave")
    placed = []
    for kind in kinds:
        for p in b.c.grid.cells:
            if b.opposition.open(p):
                v = b.opposition.place(own, kind, p, 2, radius=0)
                if v is not None:
                    v.payload = b.hand[0] if kind in ("crystal", "loot") else v.payload
                    placed.append(v)
                    break
    assert {v.kind for v in placed} == set(kinds)
    items = GFX.world_items(s.view, b, b.opposition)
    piece_items = [it for it in items if it[1] == 1]
    assert len(piece_items) >= len(placed)
    for _ in range(4):
        s.update(.03)
        img = paint(s)
    assert img.get_size() == (1280, 800)


def test_field_events_create_particles():
    _, b, _, s = screen_for(["gm_strike"])
    view = s.view
    if view.elf_particles is not None:
        view.elf_particles.clear()
    GFX.cue(view, dict(action="place", piece="ice", cell=(1, 2)))
    assert view.elf_particles is not None and view.elf_particles.n > 0
    before = view.elf_particles.n
    GFX.cue(view, dict(action="break", piece="ice", cell=(1, 2)))
    assert view.elf_particles.n > before
    before = view.elf_particles.n
    GFX.cue(view, dict(action="explode", piece="bomb", cell=(2, 3), cells=[(1, 2), (2, 3), (3, 4)]))
    assert view.elf_particles.n > before
    GFX.cue(view, dict(action="discharge", lines=[[(0, 1), (0, 3), (0, 5)]]))
    st = GFX.state(view)
    assert st.bolts and st.flashes
    for i in range(12):
        s.update(.03)
        paint(s)
    assert view.elf_particles.n > 0


def test_real_break_and_explosion_emit_field_events():
    _, b, _, s = screen_for(["gm_strike"])
    own = b.foes()[0]
    ice = next(v for p in b.c.grid.cells if b.opposition.open(p)
               for v in [b.opposition.place(own, "ice", p, 2, radius=0)] if v is not None)
    b.c.events.clear()
    b.opposition.hit(ice)
    kinds = [(e.get("kind"), e.get("action"), e.get("piece")) for e in b.c.events if e.get("t") == "deck_fx"]
    assert ("grove_field", "break", "ice") in kinds
    s.update(.03)                     # pump разбирает события поля
    assert not [e for e in b.c.events if e.get("kind") == "grove_field"]

    bomb = next(v for p in b.c.grid.cells if b.opposition.open(p)
                for v in [b.opposition.place(own, "bomb", p, 2, radius=0)] if v is not None)
    b.c.events.clear()
    b.hero.hp = b.hero.max_hp = 900
    b.opposition.destroy(bomb)
    actions = {e.get("action") for e in b.c.events if e.get("kind") == "grove_field"}
    assert {"explode", "burst"} <= actions
    for _ in range(6):
        s.update(.03)
        paint(s)


def test_forecast_ghost_and_bolts_draw_without_errors():
    _, b, _, s = screen_for(["gm_strike"])
    GFX.cue(s.view, dict(action="discharge", lines=[[(0, 1), (1, 2), (2, 3)]]))
    for dest, kind in (((2, 2), "rod"), ((1, 3), "ice"), ((3, 2), "bomb")):
        GFX.ghost(s, pygame.Surface((1280, 800)), dest, kind)
    img = paint(s)
    assert img.get_size() == (1280, 800)
