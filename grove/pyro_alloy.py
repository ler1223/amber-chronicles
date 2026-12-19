"""Сборка копий Сплава. Один счётчик на название в боевой колоде."""
from copy import copy

from deck import model as M
from deck.battle import HAND_MAX


RECIPES = {
    "hit": (4, "попадания", "Попадания", ("gp_core", "gp_glass")),
    "burn": (3, "поджигания", "Поджоги", ("gp_cloud", "gp_sulfur")),
    "push": (3, "толчка или притяжения", "Сдвиги", ("gp_hook", "gp_lash")),
    "block": (20, "защиты", "Щит", ("gp_plate", "gp_blade")),
    "heat": (12, "потраченного жара", "Потрачено жара", ("gp_alarm", "gp_powder")),
}
RECIPE = {cid: event for event, (_, _, _, ids) in RECIPES.items() for cid in ids}


def description(cid):
    if cid not in RECIPE:
        return "Слияние только из дублей."
    limit, what, _, _ = RECIPES[RECIPE[cid]]
    return f"В колоде · копия за {limit} {what} вне Сплава."


class Alloy:
    def __init__(self, deck):
        self.progress = dict.fromkeys((c.cid for c in deck if c.cid in RECIPE), 0)
        self.pending = []
        self.originals = {}
        for card in deck:
            if card.base.get("alloy"):
                card.rank = 1

    def counters(self, cid=None):
        labels = []
        for event, (limit, _, label, ids) in RECIPES.items():
            owned = [k for k in ids if k in self.progress]
            if owned and (cid is None or cid in owned):
                labels.append(f"{label} {self.progress[owned[0]]}/{limit}")
        return " · ".join(labels)

    def advance(self, event, n, card):
        if not self.progress or n <= 0 or (not card and event != "block") or (card and card.base.get("alloy")):
            return
        limit, _, _, ids = RECIPES[event]
        for cid in ids:
            if cid in self.progress:
                copies, self.progress[cid] = divmod(self.progress[cid] + n, limit)
                self.pending.extend([cid] * copies)

    def inherit(self, card, partner):
        # Обратный порядок добора. Оригинал приходит к уже созданной копии.
        if partner and {"retain", "exhaust"} <= partner.temporary_rules:
            self.originals.setdefault(card, card.temporary_rules)
            card.temporary_rules = card.temporary_rules | {"retain", "exhaust"}

    def deliver(self, b):
        # Если рука заполнена, копия ждёт свободного места или пары.
        for cid in self.pending[:]:
            card = b.run.attach_card(M.Card(cid, b.run.defs))
            partner = b.merge_partner(card)
            if len(b.hand) >= HAND_MAX and not partner:
                continue
            # Движок оставляет входящую карту. Копируем печати поглощённого
            # оригинала и при цепочке I + I + II, не меняя экземпляр в альбоме.
            if partner:
                card.rank = 2
                higher = b.merge_partner(card)
                base = higher if higher and b.journey.slots(higher) else partner
                card = copy(base)
                card.rank = 1
            card.manual = False
            card.heat_payment = True
            card.temporary_rules = card.temporary_rules | {"retain", "exhaust"}
            self.pending.remove(cid)
            b.receive_card(card)
            b.fx("created", unit=b.hero, uid=card.uid)
            b.queue.append(("create", card))
            b.say(f"Сплав · {card.name}", (255, 190, 110))
