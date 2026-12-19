"""Пиромантка в Роще. Проверки стоимости, порядка и масштаба одного розыгрыша."""
import pytest

from deck import model as M
from tests.test_expedition import ED
from grove.pyro_hand import Hand, ascend, summon, EMBER, DRAFT, ASH
from tests.test_grove_pyromancer import fight, held, play, finish


@pytest.mark.parametrize("cid, active, passive", [(EMBER, 36, 12), (DRAFT, 4, 12), (ASH, 28, 9)])
def test_spirit_limit_is_local_and_existing_pairs_merge(cid, active, passive):
    b = fight("sun")
    summon(b, cid, 3)
    summon(b, cid, 3)
    assert [c.rank for c in b.hand if c.cid == cid] == [3, 3]
    ascend(b)
    assert [c.rank for c in b.hand if c.cid == cid] == [4]
    summon(b, cid, 4)
    spirit, = [c for c in b.hand if c.cid == cid]
    assert spirit.name.endswith(" V")
    assert spirit.d["main"]["do"][0]["n"] == active
    assert spirit.d["reactions"]["retained"][0]["n"] == passive
    assert len(M.card_ranks(b.run.defs[cid])) == 3


def test_weight_ignores_tokens_carrier_and_x_cards():
    b = fight("sun", "limit", "white", heat=12, marks={"sun": ["draft"]})
    summon(b, ASH)
    h = Hand.before(b, held(b, "limit"))
    assert h.weight == 4 and len(h.expensive) == 1
    assert Hand.before(b, held(b, "sun")).weight == 10
    play(b, "white", mode="alt")
    assert Hand.before(b, held(b, "sun")).played == 0


def test_weight_left_tie_exhaust_and_preview():
    b = fight("eclipse", "sun", "limit", "limit", heat=12)
    carrier = held(b, "eclipse")
    left = held(b, "limit")
    assert b.damage_preview(carrier, "main") == [34]
    play(b, "eclipse")
    assert left in b.exhaust and len(b.exhaust) == 2 and len(b.hand) == 1
    assert [f.hp for f in b.foes()] == [66, 66]


def test_shell_pays_once_and_checks_seals_before_spending():
    b = fight("shell", heat=12, marks={"shell": ["mark_first_guard", "armor_power", "ten_burn"]})
    b.hero.shield = 22
    assert b.damage_preview(held(b, "shell"), "main") == [37]
    play(b, "shell", (2, 3))
    assert [(e.hp, e.ds["burn"]) for e in b.foes()] == [(63, 5), (63, 5)]
    assert b.hero.shield == 22 - 18 + 6


def test_first_after_alt_second_and_finale():
    b = fight("cloak", "ray", "last", "end_all", heat=12)
    play(b, "cloak", mode="alt")
    play(b, "ray")
    play(b, "last")
    assert min(f.hp for f in b.foes()) == 67 and b.hero.shield == 6
    turn = b.turn
    play(b, "end_all")
    assert b.turn == turn + 1 and b.played == 0


def test_power_and_absorb_only_one_elder():
    b = fight("rebirth", "ancestors", heat=12)
    play(b, "rebirth")
    assert b.powers and b.elder_spirits
    summon(b, ASH, 5)
    assert b.damage_preview(held(b, "ancestors"), "main") == [28]
    play(b, "ancestors")
    assert [f.hp for f in b.foes()] == [72, 72]
    assert len([c for c in b.hand if c.cid.startswith("t_spirit_")]) == 3
    assert any(c.cid == ASH and c.rank == 5 for c in b.exhaust)


def test_brother_merges_matching_rank():
    b = fight("brother", "brother", heat=12)
    play(b, "brother")
    assert next(c.rank for c in b.hand if c.cid == EMBER) == 2
    play(b, "brother")
    assert next(c.rank for c in b.hand if c.cid == EMBER) == 3


def test_ritual_weight_frozen_and_heat_balance_counts():
    b = fight("rain", "sun", "alarm", heat=12)
    play(b, "rain")
    assert b.rituals[0].damage == 21
    b.hand.remove(held(b, "sun"))
    finish(b.start_player_turn())
    assert [e.hp for e in b.foes()] == [79, 79]
    assert b.alloy.progress["gp_alarm"] == 7


def test_generated_fusion_keeps_seal_then_exhausts():
    b = fight("wood", "core", heat=12, marks={"core": ["joined_power"]})
    original = held(b, "core")
    play(b, "wood")
    c = held(b, "core")
    assert c.rank == 2 and c.cost == 3 and c.uid == original.uid
    assert {"retain", "exhaust"} <= M.card_rules(c.d)
    assert b.damage_preview(c, "main") == [19 + 8]
    play(b, "core")
    assert c in b.exhaust and b.alloy.progress["gp_core"] == 0
    assert not original.temporary_rules and original.rank == 1


def test_real_duplicates_merge_and_return_after_battle():
    b = fight("smith", "smith", "smith", "smith", heat=12)
    c, = b.hand
    assert c.cost == 6 and c.rank == 3 and not b.alloy.progress
    assert c.d["main"]["do"][0]["n"] == 69
    assert c.d["main"]["do"][1]["n"] == 5
    b.finish_into_run()
    assert [c.rank for c in b.run.deck] == [1, 1, 1, 1]


def test_generated_copy_drawn_before_original_and_full_hand():
    from deck.battle import HAND_MAX
    b = fight("core", heat=12)
    original = b.hand.pop()
    b.hand.extend(M.Card("gp_bellows", b.run.defs) for _ in range(HAND_MAX))
    b.create_alloy("gp_core")
    assert b.alloy.pending == ["gp_core"]
    b.hand.pop()
    b.alloy.deliver(b)
    assert not b.alloy.pending
    b.receive_card(original)
    assert original.rank == 2 and {"exhaust", "retain"} <= M.card_rules(original.d)
    b.finish_into_run()
    assert original.rank == 1 and not original.temporary_rules


def test_field_hits_and_heat_generate_copies_without_chains():
    b = fight("core", "alarm", "cavein", "cavein", heat=12)
    play(b, "cavein")
    assert b.alloy.progress == {"gp_core": 2, "gp_alarm": 6}
    play(b, "cavein")
    assert held(b, "core").rank == held(b, "alarm").rank == 2
    b.hero.ds["heat"] = 12
    play(b, "alarm", (2, 3))
    assert not any(b.alloy.progress.values())


def test_three_other_recipes_and_remainder():
    b = fight("plate", "blade", "bastion", heat=12)
    play(b, "bastion")
    assert held(b, "plate").rank == held(b, "blade").rank == 2
    assert b.alloy.counters() == "Щит 2/20"
    b = fight("pyrite", "cloud", "torch", heat=12)
    play(b, "pyrite", (2, 3))
    play(b, "torch")
    assert held(b, "cloud").rank == 2
    b = fight("hook", "wave", "wave", "wave", heat=12)
    for _ in range(3):
        play(b, "wave")
    assert held(b, "hook").rank == 2


def test_all_marks_have_valid_hosts_and_effects():
    from grove import pyro_seals as seals
    from grove.pyro_cards import CARDS, fits
    b = fight("sun", "limit", "noon", heat=12)
    cards = [M.Card(k, b.run.defs) for k in CARDS]
    assert len(seals.MARKS) == 66 and not (CARDS.keys() & seals.MARKS.keys())
    for key, (_, _, condition, effect, _) in seals.MARKS.items():
        host = next(c for c in cards if fits(c, key))
        b.journey.marks[host.uid] = [{"key": key}]
        assert effect in seals.EFFECTS and condition in seals.CONDITIONS
        seals.bonuses(b, host, Hand.before(b, host))


def test_alchemy_combines_full_effects_saves_and_accepts_seals(tmp_path):
    from grove.run import Journey
    from grove.voyage import Voyage
    from grove.pyro_cards import CARDS, fits
    j = Journey(tmp_path / "mix.json", 7, "pyro")
    j.start(4, draft=True)
    v = Voyage(j)
    assert sum(v.can_fuse(M.Card(k, j.run.defs)) for k in CARDS) == 14
    v.s["packs"].append(dict(tier=3, kind="mix", take=2, items=[
        dict(cid="gp_" + key, rank=4, extra=0, wax=[]) for key in ("smith", "echo")]))
    merged, = v.collect(0, [0, 1])
    loaded = Journey(j.path)
    c = loaded.card_by_uid(merged.uid)
    assert c.uses_heat and c.cost == 11 and "merge" not in M.card_rules(c.d)
    assert fits(c, "gp_joined_power")
    assert [o["n"] for o in c.d["main"]["do"]] == [23, 3, 13, 1]


def test_voyage_screen_shows_live_progress_and_card_preview(monkeypatch):
    from tests.test_grove_fixes import ready_pygame, paint, finish_draft, GroveGame
    from grove.run import Journey
    from grove.voyage import Voyage
    ready_pygame()
    j = Journey(None, 5, "pyro")
    j.start(4, draft=True)
    finish_draft(Voyage(j))
    ids = ("noon", "core", "alarm", "cavein", "rebirth")
    j.run.deck = [M.Card("gp_" + key, j.run.defs) for key in ids]
    j.run.album.extend(j.run.deck)
    j.run._mark_heat_payment(j.run.deck)
    j.phase = "battle"
    game = GroveGame(j, ED, "oak")
    game.sync_ground = True
    game.battle()
    screen = game.scene
    b = screen.b
    b.hero.ds["heat"] = 12
    for enemy in b.foes():
        enemy.hp = enemy.max_hp = 200
    play(b, "cavein")
    play(b, "rebirth")
    screen.hv.hover = held(b, "noon").uid
    drawn = []
    skin = type(screen.skin)
    text = skin.text

    def record(self, surf, label, *args, **kwargs):
        drawn.append(label)
        return text(self, surf, label, *args, **kwargs)

    monkeypatch.setattr(skin, "text", record)
    paint(screen)
    assert "Попадания 2/4" in drawn and "Потрачено жара 9/12" in drawn
    assert "Розыгрыш №3" in drawn and "Всем по 20 урона" in drawn
    assert "Вес 7 (4 + 3, до 12)" in drawn
