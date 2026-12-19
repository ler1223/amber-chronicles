"""Пиромантка: возврат Тлена в Рощу, токены, топка и новые связки."""
from deck import model as M
from deck.battle import finish
from tests.test_grove_pyromancer import fight, held, play


def test_tlen_tokens_and_promise_transmutation():
    b = fight("tl_make", "tl_taste", "coal", heat=10)
    play(b, "tl_make")
    tokens = [c for c in b.hand if c.cid == "t_tlen"]
    assert len(tokens) == 2
    assert all("unactivatable" in M.card_rules(c.d) and "retain" in M.card_rules(c.d) for c in tokens)
    assert b.targets(tokens[0], "main") == []

    b = fight("tl_promise", "tl_make", heat=8)
    play(b, "tl_promise")
    assert "gp_tl_promise" in [c.cid for c in b.powers]
    play(b, "tl_make")
    embers = [c for c in b.hand if c.cid == "t_tlen_ember"]
    assert len(embers) == 2 and all(c.uses_heat for c in embers)
    target = b.foes()[0]
    hp, heat = target.hp, b.hero.ds["heat"]
    finish(b.play(embers[0], "main", target))
    assert (hp - target.hp, target.ds["burn"], b.hero.ds["heat"]) == (6, 1, heat - 1)
    assert any(c.cid == "t_tlen_ember" for c in b.exhaust)


def test_tlen_discard_and_exhaust_payoffs():
    def extra(b, cid="gp_coal"):
        b.draw_pile.append(M.Card(cid, b.run.defs))

    # Тленный вкус: сброс Тлена даёт жар и карту.
    b = fight("tl_make", "tl_taste", heat=10)
    extra(b, "gp_coal")
    extra(b, "gp_bellows")
    play(b, "tl_make")
    play(b, "tl_taste")
    assert (b.hero.ds["heat"], len([c for c in b.hand if c.cid == "t_tlen"])) == (10, 1)
    assert "gp_coal" in [c.cid for c in b.hand]

    # Пепельный горн: изгнание Тлена даёт 3 жара и 2 защиты.
    b = fight("tl_make", "tl_smelt", heat=4)
    play(b, "tl_make")
    play(b, "tl_smelt")
    assert (b.hero.ds["heat"], b.hero.shield, len([c for c in b.hand if c.cid == "t_tlen"])) == (5, 2, 1)

    # Очищающий огонь: весь Тлен уходит в жар и карты.
    b = fight("tl_make", "tl_cleanse", heat=8)
    extra(b, "gp_coal")
    play(b, "tl_make")
    play(b, "tl_cleanse")
    assert len([c for c in b.hand if c.cid == "t_tlen"]) == 0
    assert len([c for c in b.exhaust if c.cid == "t_tlen"]) == 2
    assert b.hero.ds["heat"] == 8

    # Пир тлена: 5 урона всем за каждую изгнанную Тлен, при 3+ ещё Горение 2.
    b = fight("tl_make", "tl_feast", heat=10)
    play(b, "tl_make")
    b.add_tokens("t_tlen", 1)
    assert len([c for c in b.hand if c.cid == "t_tlen"]) == 3
    play(b, "tl_feast")
    assert [e.hp for e in b.foes()] == [85, 85]
    assert all(e.ds["burn"] == 2 for e in b.foes())

    # Из ничего: 1 Тлен → 2 карты и 3 урона ближайшему.
    b = fight("tl_make", "tl_nothing", heat=8)
    extra(b)
    play(b, "tl_make")
    play(b, "tl_nothing")
    assert [e.hp for e in b.foes()] == [97, 100]
    assert len([c for c in b.exhaust if c.cid == "t_tlen"]) == 1


def test_tlen_hand_scaling_cards():
    b = fight("tl_make", "tl_armor", heat=6)
    play(b, "tl_make")
    play(b, "tl_armor")
    assert b.hero.shield == 9 and len([c for c in b.hand if c.cid == "t_tlen"]) == 1

    b = fight("tl_make", "tl_brand", heat=6)
    play(b, "tl_make")
    target = b.foes()[0]
    play(b, "tl_brand", target)
    assert (100 - target.hp, target.ds["burn"]) == (9, 2)
    b = fight("tl_brand", heat=4)
    target = b.foes()[0]
    play(b, "tl_brand", target)
    assert (100 - target.hp, target.ds["burn"]) == (5, 0)

    b = fight("tl_make", "tl_emberstorm", heat=6)
    play(b, "tl_make")
    play(b, "tl_emberstorm", (2, 3))
    assert [e.hp for e in b.foes()] == [93, 93]

    b = fight("tl_make", "tl_blast", heat=6)
    play(b, "tl_make")
    play(b, "tl_blast")
    assert [e.hp for e in b.foes()] == [92, 100]
    assert not [c for c in b.hand if c.cid == "t_tlen"]


def test_tlen_power_engine_and_distribution():
    b = fight("tl_vein", heat=6)
    play(b, "tl_vein")
    assert "gp_tl_vein" in [c.cid for c in b.powers]
    finish(b.start_player_turn())
    assert len([c for c in b.hand if c.cid == "t_tlen"]) == 1
    from grove import pyro_cards as PC
    assert len(PC.CARDS) == 126
    assert len({tuple(d["ill"]) for d in PC.CARDS.values()}) == 126
    assert "Тлен" in M.card_tags(PC.CARDS["gp_tl_make"])
    assert M.lookup("Тлен")
    for cid in ("gp_tl_make", "gp_tl_cleanse", "gp_tl_promise", "gp_tl_smelt"):
        c = M.Card(cid, PC.CARDS)
        assert c.text("main").strip() and c.d["main"].get("vfx") and c.cost >= 1
