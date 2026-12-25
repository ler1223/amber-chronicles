"""Визуал яда: урон дробится на серию из до 20 коротких ударов (в духе CZN Agony)."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pygame  # noqa: E402

from test_characters import DATA, setup  # noqa: E402


def poison_event(unit, amount):
    return {"t": "damage", "unit": unit, "amount": amount, "absorbed": 0, "kind": "dot",
            "tag": "poison", "blocked": None, "cover": False}


def make_view():
    pygame.init()
    from ui.battle_view import BattleView
    c, _h, foes = setup("warrior", [])
    v = BattleView(DATA)
    v.poison_series = True
    v.reset(c)
    return v, foes[0]


def series_texts(view):
    return [f for f in view.fx if f.kind == "text" and getattr(f, "series", None) == "poison"]


def test_poison_hits_split_into_at_most_20_parts():
    from ui.battle_view import poison_hits

    assert poison_hits(0) == []
    assert poison_hits(4) == [1, 1, 1, 1]
    assert poison_hits(20) == [1] * 20
    assert poison_hits(37) == [2] * 17 + [1] * 3
    assert poison_hits(100) == [5] * 20
    for total in (1, 7, 19, 21, 37, 99, 250):
        parts = poison_hits(total)
        assert 1 <= len(parts) <= 20
        assert sum(parts) == total
        assert min(parts) >= 1
        assert max(parts) - min(parts) <= 1


def test_poison_damage_shows_series_not_single_number_and_does_not_merge():
    v, foe = make_view()
    v.consume([poison_event(foe, 7)])
    first = series_texts(v)
    assert len(first) == 7
    assert [f.s for f in first] == ["-1"] * 7
    assert all(f.ttl > 0 and f.color != v.tag_color("poison") for f in first)   # светлее фона травы
    delays = [f.delay for f in first]
    assert delays == sorted(delays) and delays[0] == 0.0
    assert max(delays) <= 0.42 + 1e-6
    assert len({round(f.x) for f in first}) > 1             # веером вокруг цели, а не столбиком
    assert not any(getattr(f, "dmg", None) for f in first)  # обычное схлопывание урона их не трогает
    assert not any(f.dmg[0] is foe for f in v.fx if getattr(f, "dmg", None))

    v.consume([poison_event(foe, 10)])                      # второй тик подряд — своя отдельная серия
    both = series_texts(v)
    assert len(both) == 17
    assert sum(int(f.s) for f in both) == -17


def test_large_poison_is_20_hits_and_numbers_wait_for_their_delay():
    v, foe = make_view()
    v.consume([poison_event(foe, 100)])
    hits = series_texts(v)
    assert len(hits) == 20
    assert all(f.s == "-5" for f in hits)
    assert sum(f.delay == 0.0 for f in hits) == 1
    assert max(f.delay for f in hits) <= 0.42 + 1e-6
    delayed = next(f for f in hits if f.delay > 0)
    d0 = delayed.delay
    v.update(0.01, 0.01)
    assert 0 < delayed.delay < d0 and delayed.age == 0.0    # ещё не наступил — не рисуется и не стареет
    for _ in range(80):
        v.update(0.02, 0.02)
    assert not series_texts(v)                              # серия отыграла и истекла


def test_poison_series_respects_number_setting_and_old_modes():
    from ui import settings

    v, foe = make_view()
    settings.SETTINGS["text_numbers"] = False
    v.consume([poison_event(foe, 5)])
    assert not series_texts(v)
    assert len(v.vfx.pending) >= 4                           # брызги серии всё равно идут по времени

    settings.SETTINGS["text_numbers"] = True
    old, foe2 = make_view()
    old.poison_series = False                               # экспедиция/сюжет/превью не затронуты
    old.consume([poison_event(foe2, 5)])
    texts = [f for f in old.fx if f.kind == "text"]
    assert len(texts) == 1 and texts[0].s == "-5"
    assert getattr(texts[0], "dmg", None) is not None
