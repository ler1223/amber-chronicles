"""Состояние руки перед оплатой заклинания Пиромантки."""
from copy import deepcopy
from dataclasses import dataclass

from deck import model as M
from deck.battle import HAND_MAX


EMBER, DRAFT, ASH = SPIRITS = ("t_spirit_ember", "t_spirit_draft", "t_spirit_ash")


@dataclass(frozen=True)
class Hand:
    expensive: tuple
    spirits: tuple
    shield: int
    heat: int
    played: int
    spent: int
    waiting: bool
    thorns: int

    @classmethod
    def before(cls, battle, card):
        others = [c for c in battle.hand if c is not card]
        ordinary = [c for c in others if not c.d.get("token") and not c.d.get("x_cost")]
        heavy = sorted(ordinary, key=lambda c: c.cost, reverse=True)[:2]
        spirits = sorted((c for c in others if c.cid.startswith("t_spirit_")), key=lambda c: -c.rank)
        h = battle.hero
        return cls(tuple(heavy), tuple(spirits), h.shield, h.ds["heat"], battle.played,
                   battle.fuel_spent, bool(battle.rituals), h.ds["thorns"])

    @property
    def weight(self):
        return min(12, self.top + self.second)

    @property
    def top(self):
        return self.expensive[0].cost if self.expensive else 0

    @property
    def second(self):
        return self.expensive[1].cost if len(self.expensive) == 2 else 0

    @property
    def equal(self):
        return len(self.expensive) == 2 and self.top == self.second

    @property
    def rank(self):
        return self.spirits[0].rank if self.spirits else 0

    @property
    def kinds(self):
        return {s.cid for s in self.spirits}


STRONG_RANKS = {
    EMBER: ((20, 8), (36, 12)),
    DRAFT: ((3, 7), (4, 12)),
    ASH: ((16, 6), (28, 9)),
}


def empower_spirit(card):
    """Расширяем только экземпляр в бою, оставляя исходные определения в покое."""
    if card.cid not in SPIRITS or len(M.card_ranks(card.base)) != 3:
        return
    ranks = list(M.card_ranks(card.base))
    for active, passive in STRONG_RANKS[card.cid]:
        level = deepcopy(ranks[2])
        level["main"]["do"][0]["n"] = active
        level["reactions"]["retained"][0]["n"] = passive
        ranks.append(level)
    art = dict(card.base.get("spirit_ill", {}))
    if 3 in art:
        art[4] = art[5] = art[3]
    card.base = dict(card.base, ranks=ranks, spirit_ill=art, rank_labels=("I", "II", "III", "IV", "V"))
    card._d = None


def ascend(b):
    b.elder_spirits = True
    for card in (*b.hand, *b.draw_pile, *b.discard, *b.used, *b.exhaust):
        empower_spirit(card)
    # Две тройки могли уже ждать в руке до открытия четвёртого ранга.
    for card in list(b.hand):
        if card.cid in SPIRITS and card in b.hand and b.merge_partner(card):
            b.hand.remove(card)
            b.receive_card(card, relic_offer=False)


def summon(b, cid, rank=1):
    card = b.run.attach_card(M.Card(cid, b.run.defs))
    if b.elder_spirits:
        empower_spirit(card)
    card.rank = rank
    if len(b.hand) < HAND_MAX or b.merge_partner(card):
        card.manual = False
        b.receive_card(card)
        b.fx("created", unit=b.hero, uid=card.uid)
        b.queue.append(("create", card))
