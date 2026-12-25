"""Состояние бесконечного похода. Все случайные предложения фиксируются до показа."""

from copy import copy
from itertools import count
from deck import model as M
from . import pyro_cards as P, merc_cards as MC, hunter_cards as HC
from .imprints import FOREST, GLOBALS, SIGN_OWNER, RUNES, PAIRS, RESONANCES, compatible, decorate, seal_rarity

TIERS = ("Обычный", "Необычный", "Редкий", "Эпический", "Легендарный")
ART = ("basic", "basic", "rare", "epic", "epic")
PRICES = (35, 55, 85, 130, 200)
# Количество, лимит выбора и гарантированный минимум по пятиступенчатой шкале.
SPECS = ((5, 2, ()), (5, 2, (2, 2)), (6, 2, (3, 3)), (6, 3, (4,)), (7, 3, (5,)))
KINDS = {
    "plain": ("Классический", "Выбери карты в сумку."),
    "wax": ("Запечатанный", "На каждой карте есть печать."),
    "old": ("Древний", "На каждой карте дополнительное гнездо."),
    "mirror": ("Зеркальный", "Копии карт колоды с новыми печатями."),
    "curse": ("Искажённый", "Усиление в обмен на здоровье или изгнание карты."),
    "road": ("Странствующий", "Только нейтральные карты."),
    "lost": ("Утраченный", "Вернулись ранее оставленные карты."),
    "pair": ("Переплетённый", "Соседние пары связаны. Забери пару, чтобы сохранить связь."),
    "mix": ("Алхимический", "Выбери две карты для слияния в одну."),
    "blind": ("Таинственный", "Видны цена, редкость и теги. Находка получит печать."),
    "fate": ("Судьба", "Выбери одну карту. Остальные станут печатями."),
}
PRICE_REMOVE = 25
CARD_PRICES = (40, 65, 100, 155, 240)
PRICE_COPY = 200
PRICE_FUSION = 300
WAX_FOR_OPENING = {
    "gp_furnace": "gp_fan", "gp_coal": "gp_brick",
    "gm_brace": "gm_s_brace", "gm_fort": "gm_s_bulwark",
    "gh_trap": "gh_s_trap_power", "gh_slip": "gh_s_evasion",
}


def _rarity_price(table, rarity):
    return table[max(0, min(4, int(rarity or 1) - 1))]


_preview_ids = count(1)


def fresh():
    return dict(
        packs=[],
        stock=[],
        vault=[],
        active=[],
        choices=[],
        pending=[],
        shop=[],
        card_shop=[],
        seen=[],
        discoveries=[],
        props={},
        serial=0,
        income=0,
        earned=0,
    )


class Voyage:
    def __init__(self, j):
        self.j, self.r, self.s = j, j.run, j.voyage
        self.rng = self.r.rng

    def pack_info(self, kind):
        if self.j.hero == "pyro" and kind == "curse":
            return KINDS[kind][0], "Усиление при сохранении. После игры карта вернётся в добор и подорожает на 1."
        return KINDS[kind]

    def begin(self):
        basics = [self.r.hero["basic"][role] for role in ("attack", "defense", "movement")]
        self.r.deck = [M.Card(k, self.r.defs) for k in ([basics[0]] * 4 + [basics[1]] * 3 + [basics[2]] * 3)]
        self.r.album = list(self.r.deck)
        self.r._mark_heat_payment(self.r.deck)
        self.j.phase = "draft"
        self.global_offer()
        self.j.save()

    def global_pool(self):
        pool = [k for k in GLOBALS if SIGN_OWNER.get(k, self.j.hero) == self.j.hero and k not in self.s["vault"]]
        if self.j.hero == "pyro":
            pool = [k for k in pool if k not in ("chaos", "weave", "fifth", "plenty")]
        elif self.j.hero in ("merc", "hunter"):
            pool = [k for k in pool if k != "weave"]
        return pool

    def global_offer(self):
        pool = self.global_pool()
        recent = self.s.get("recent_signs", [])
        self.rng.shuffle(pool)
        # Сначала невиденные, затем давно показанные. При нехватке личных
        # знаков оставшиеся места переходят общим и наоборот.
        pool.sort(key=lambda k: recent.index(k) if k in recent else -1)
        choices = []
        for personal in (True, False, True):
            if not pool:
                break
            key = next((k for k in pool if (k in SIGN_OWNER) == personal), pool[0])
            choices.append(key)
            pool.remove(key)
        self.rng.shuffle(choices)
        self.s["choices"] = choices
        self.s["recent_signs"] = [k for k in recent if k not in choices] + choices

    def choose_global(self, key):
        if key not in self.s["choices"]:
            raise ValueError("Этот знак недоступен")
        self.s["choices"] = []
        self.s["vault"].append(key)
        if len(self.s["active"]) < self.limit:
            self.s["active"].append(key)
        if self.j.phase == "draft" and self.s.get("wild"):
            from .wild_route import opening_packs
            opening_packs(self)
        elif self.j.phase == "draft":
            if self.j.hero == "pyro":
                for kind, cards in (("plain", ("gp_bellows", "gp_sun")), ("wax", ("gp_furnace", "gp_coal")),
                                    ("old", ("gp_eruption", "gp_breath"))):
                    self.give_pack(kind=kind)
                    self.s["packs"][-1]["opening"] = list(cards)
            elif self.j.hero == "merc":
                for kind, cards in (("plain", ("gm_press", "gm_charge")), ("wax", ("gm_brace", "gm_fort")),
                                    ("old", ("gm_shoulder", "gm_guard_up"))):
                    self.give_pack(kind=kind)
                    self.s["packs"][-1]["opening"] = list(cards)
            elif self.j.hero == "hunter":
                for kind, cards in (("plain", ("gh_aim", "gh_shot_aim")), ("wax", ("gh_trap", "gh_slip")),
                                    ("old", ("gh_range_finder", "gh_drive"))):
                    self.give_pack(kind=kind)
                    self.s["packs"][-1]["opening"] = list(cards)
            else:
                for _ in range(3):
                    self.give_pack()
        if self.j.phase == "draft" and not self.s.get("wild") and self.j.hero != "elf":
            from .arsenal import opening_pairs
            for pack, pair in zip(self.s["packs"], opening_pairs(self.j.hero, key, self.rng)):
                if pair:
                    pack["opening"] = list(pair)
        self.j.history.append("Знак героя · " + GLOBALS[key][0])
        self.refresh()
        self.j.save()

    @property
    def limit(self):
        return min(5, 1 + self.r.fight // 5)

    def toggle(self, key):
        active = self.s["active"]
        if key not in self.s["vault"]:
            raise ValueError("Знак ещё не найден")
        if key in active:
            active.remove(key)
        elif len(active) < self.limit:
            active.append(key)
        else:
            raise ValueError("Сначала отключи один из активных знаков")
        self.refresh()
        self.j.save()

    def prop(self, c):
        return self.s["props"].setdefault(str(c.uid), {})

    def add_seal_bonus(self, c, key, damage):
        """Добавить постоянный бонус урона печати и её стак (Ветеран/Пожиратель)."""
        p = self.prop(c)
        damage = int(damage)
        p["damage"] = int(p.get("damage", 0) or 0) + damage
        if key in ("veteran", "devour"):
            stacks = p.setdefault("stacks", {})
            stacks[key] = int(stacks.get(key, 0) or 0) + 1
        elif key == "memory":
            p["memory"] = int(p.get("memory", 0) or 0) + damage

    def rank(self, c):
        return self.prop(c).get("rank", c.rarity)

    def capacity(self, c):
        return (1, 1, 2, 2, 3, 3)[self.rank(c)] + self.prop(c).get("extra", 0)

    def socket_price(self, c):
        return (50 if c.category == "basic" else 100) * (1 + self.prop(c).get("bought", 0)) ** 2

    def keys(self, c):
        return {m["key"] for m in self.j.slots(c)}

    def preview_card(self, card, keys=None, prop=None):
        """Постоянные изменения печатей на лице карты вне боя: цена и урон как в предпросмотре боя."""
        k = set(self.keys(card) if keys is None else keys)
        p = prop if prop is not None else (self.s.get("props") or {}).get(str(card.uid), {}) or {}
        card.preview_cost = None
        card.preview = None
        d = card.d
        if not d.get("x_cost"):
            if k & {"pay", "void"}:
                card.preview_cost = 0
            else:
                cost = card.cost + int("heavy" in k) - int("light" in k)
                if cost != card.cost:
                    card.preview_cost = max(0, cost)
        ops = (d.get("main") or {}).get("do", ())
        hits = [op for op in ops if op.get("op") in ("damage", "body_slam")]
        if not hits:
            hits = [child for op in ops if op.get("do") for child in op["do"]
                    if child.get("op") in ("damage", "body_slam")]
        if not hits:
            return
        active = set(self.s.get("active") or ())
        singleton = len({c.cid for c in self.r.deck}) == len(self.r.deck)
        tag_count = len({tag for c in self.r.deck for tag in c.tag_ids})
        pct = 100 + (30 if "alone" in active and singleton else 0)
        if "tags" in k:
            pct += 5 * tag_count
        factor = pct / 100 + 0.60 * ("heavy" in k) - 0.25 * ("light" in k)
        bonus = int(p.get("damage", 0) or 0)
        base, values = [], []
        for op in hits:
            n = op.get("n", 0)
            if not isinstance(n, (int, float)) or isinstance(n, bool):
                return
            base.append(round(n))
            values.append(round((n + bonus) * factor))
        if values != base:
            card.preview = {"main": values}

    def refresh(self):
        by_id = {c.uid: c for c in self.r.album}
        for c in self.r.album:
            p = self.prop(c)
            decorate(c, self.r.defs[c.cid], self.keys(c), p.get("rank"))
        for c in self.r.album:
            for m in self.j.slots(c):
                if m["key"] == "prism" and m["partner"] in by_id:
                    decorate(c, self.r.defs[c.cid], self.keys(c), self.rank(c), by_id[m["partner"]].tag_ids)
        for c in self.r.album:
            self.preview_card(c)

    def pool(self):
        shared = ("heavy", "light", "temper", "reach", "eternal", "spark", "prey", "crack",
                  "close", "far", "wall", "path", "veteran", "devour", "cut", "adapt", "tags",
                  "memory", "gravity", "infinite")
        if self.j.hero == "pyro":
            return [*shared, *P.SEALS]
        if self.j.hero == "merc":
            return [*shared, *MC.SEALS]
        if self.j.hero == "hunter":
            return [*shared, *HC.SEALS]
        return [k for k in RUNES if k not in P.SEALS and (self.j.hero == "elf" or (k != "wood" and k not in FOREST))]

    def rune(self, card=None, minimum=1, simple=False):
        keys = [
            k
            for k in self.pool()
            if seal_rarity(k) >= minimum
            and (not simple or k not in PAIRS and k not in ("fusion", "cocoon", "memory"))
            and (card is None or k not in self.keys(card) and compatible(card, k))
        ]
        if not keys:
            return "infinite" if self.j.hero in ("pyro", "merc", "hunter") else "perfect"
        return self.rng.choices(keys, weights=[(0, 12, 6, 3, 1)[seal_rarity(k)] for k in keys])[0]

    def _mark(self, c, key, partner=None):
        self.j.marks.setdefault(c.uid, []).append(
            dict(key=key, partner=partner.uid if partner else None, uses=c.uses)
        )
        ids = self.keys(c)
        for pair, (name, _) in RESONANCES.items():
            if set(pair) <= ids and name not in self.s["discoveries"]:
                self.s["discoveries"].append(name)
                self.j.history.append("Открыт резонанс · " + name)

    def install(self, c, key, partner=None):
        from .run import fits, SEALS

        if c not in self.r.album or key not in self.s["stock"] or key in self.keys(c) or not fits(c, key):
            raise ValueError("Выбери совместимую карту без этой печати")
        if key in PAIRS or key == "fusion":
            if partner is c or partner not in self.r.album:
                raise ValueError("Выбери другую карту")
        if key == "mute_knot" and "linked" not in partner.tag_ids:
            raise ValueError("Партнёру нужна Связь")
        if key == "fusion":
            why = self.fuse_pair_reason(c, partner, require_album=True)
            if why:
                raise ValueError(why)
            self._fuse_in_album(c, partner)
            self.s["stock"].remove(key)
            self.j.history.append(c.name + " · " + SEALS[key].name)
            self.refresh()
            self.j.save()
            return c
        if len(self.j.slots(c)) >= self.capacity(c):
            raise ValueError("Нужно дополнительное гнездо")
        self._mark(c, key, partner)
        self.s["stock"].remove(key)
        self.j.history.append(c.name + " · " + SEALS[key].name)
        self.refresh()
        self.j.save()

    def pay(self, n):
        if self.r.gold < n:
            raise ValueError("Не хватает золота")
        self.r.gold -= n

    def extract(self, c, index):
        slots = self.j.slots(c)
        if c not in self.r.album or not 0 <= index < len(slots):
            raise ValueError("Нет такой печати")
        self.pay(PRICE_REMOVE)
        self.s["stock"].append(slots.pop(index)["key"])
        self.refresh()
        self.j.save()

    def socket(self, c):
        if c not in self.r.album:
            raise ValueError("Выбери карту")
        self.pay(self.socket_price(c))
        p = self.prop(c)
        for k in ("extra", "bought"):
            p[k] = p.get(k, 0) + 1
        self.j.save()

    @staticmethod
    def burn_for_rank(rank):
        return (3, 5, 7, 10, 14, 20)[max(0, min(5, int(rank)))]

    def burn_value(self, c):
        if c not in self.r.album:
            raise ValueError("Карты уже нет в сумке или колоде")
        if c in self.r.deck and len(self.r.deck) <= 10:
            raise ValueError("В колоде должно остаться 10 карт. Сначала добавь карту или замени её.")
        return self.burn_for_rank(self.rank(c))

    def opening_refund(self, pack, chosen):
        """Золото за пропущенные выборы в блистере: по максимуму среди невзятых карт за место."""
        chosen = set(chosen)
        free = int(pack.get("take", 0)) - len(chosen)
        untaken = [item for i, item in enumerate(pack.get("items") or ()) if i not in chosen]
        if free <= 0 or not untaken:
            return 0
        return max(self.burn_for_rank(item.get("rank", 1)) for item in untaken) * free

    def income_bounds(self, stage=None, *, final=None):
        """Диапазон золота за бой на этапе stage (по умолчанию — следующий бой)."""
        route = self.j.sortie.route
        if stage is None:
            stage = max(0, int(self.j.stage) + 1)
        last = stage >= len(route) - 1
        if final is None:
            final = last
        if final:
            return 150, 150
        kind = route[stage][0] if stage < len(route) else "battle"
        strong = kind == "battle" and stage % 5 == 3
        return {"battle": (30, 45) if strong else (20, 30), "elite": (50, 70), "boss": (100, 100)}[kind]

    def next_income_text(self):
        low, high = self.income_bounds()
        return f"+{low}" if low == high else f"+{low}–{high}"

    def validate_group(self, cards):
        if not cards or len({c.uid for c in cards}) != len(cards) or any(c not in self.r.album for c in cards):
            raise ValueError("Выбери доступные карты без повторов")
        removed = sum(c in self.r.deck for c in cards)
        if removed and len(self.r.deck) - removed < 10:
            raise ValueError("В колоде должно остаться хотя бы 10 карт")
        if removed and removed != len(cards):
            raise ValueError("Выбери карты с одной стороны стола")

    def burn_total(self, cards):
        self.validate_group(cards)
        return sum(self.burn_value(c) for c in cards)

    def burn(self, c):
        return self.burn_many([c])

    def burn_many(self, cards):
        cards = list(cards)
        total = self.burn_total(cards)
        prices = [self.burn_value(c) for c in cards]
        # Only seals on surviving hosts return to stock, regardless of burn order.
        for c, value in zip(cards, prices):
            if c in self.r.deck:
                self.r.deck.remove(c)
            for other in self.j.linked_to(c):
                if other in cards:
                    continue
                marks = self.j.slots(other)
                for m in marks[:]:
                    if m.get("partner") == c.uid:
                        marks.remove(m)
                        self.s["stock"].append(m["key"])
            self.j.marks.pop(c.uid, None)
            self.s["props"].pop(str(c.uid), None)
            self.r.album.remove(c)
            self.j.history.append(f"Сожжена карта «{c.name}» · +{value} золота")
        self.r.gold += total
        self.refresh()
        self.j.save()
        return total

    @staticmethod
    def _unique_def(d):
        return bool(d.get("unique") or d.get("deck_unique") or "unique" in M.card_rules(d))

    @staticmethod
    def _regular_def(d):
        if d.get("category") in ("token", "basic") or d.get("token") or d.get("status") or d.get("battle_only"):
            return False
        if d.get("unactivatable") or d.get("auto_end"):
            return False
        return int(d.get("rarity", 1) or 0) > 0

    def _finish_new_card(self, card, extra=0):
        p = self.prop(card)
        if extra:
            p["extra"] = p.get("extra", 0) + extra
        if self.j.hero == "pyro":
            card.heat_payment = True
        self.r._mark_heat_payment([card])
        self.r.album.append(card)

    def copy_block(self, card):
        if card is None or card not in self.r.album:
            return "карты нет в сумке"
        d = card.base
        if (d.get("category") == "token" or d.get("token") or d.get("status") or d.get("battle_only")
                or d.get("unactivatable") or d.get("auto_end")):
            return "токены и служебные карты не копируются"
        if self._unique_def(d):
            return "единственную карту нельзя скопировать"
        return None

    def copy_price(self, card):
        return PRICE_COPY

    def copy_card(self, card):
        if self.s["choices"] or self.s["pending"]:
            raise ValueError("Сначала забери награду")
        why = self.copy_block(card)
        if why:
            raise ValueError(why)
        price = self.copy_price(card)
        self.pay(price)
        copied = M.Card(card.cid, self.r.defs)
        self._finish_new_card(copied)
        self.j.history.append("Копия · " + copied.name)
        self.refresh()
        self.j.save()
        return copied

    def shop_card_pool(self):
        out = []
        for cid in self.j.catalogue():
            d = self.r.defs.get(cid)
            if not d or not self._regular_def(d):
                continue
            if self._unique_def(d) and any(c.cid == cid for c in self.r.album):
                continue
            out.append(cid)
        return list(dict.fromkeys(out))

    def _roll_card_shop(self):
        pool = self.shop_card_pool()
        if not pool:
            return []
        offers, used = [], set()
        for _ in range(3):
            candidates = [cid for cid in pool if cid not in used]
            if not candidates:
                break
            tier = self.roll() + 1
            group = [cid for cid in candidates if int(self.r.defs[cid].get("rarity", 1) or 1) == tier]
            cid = self.rng.choice(group or candidates)
            used.add(cid)
            offers.append(dict(cid=cid, price=_rarity_price(CARD_PRICES, self.r.defs[cid].get("rarity", 1))))
        return offers

    def buy_card(self, index):
        shop = self.s.get("card_shop") or []
        if not isinstance(index, int) or not 0 <= index < len(shop) or shop[index] is None:
            raise ValueError("Товар уже куплен")
        if self.s["choices"] or self.s["pending"]:
            raise ValueError("Сначала забери награду")
        entry = shop[index]
        cid = entry["cid"]
        d = self.r.defs.get(cid)
        if d is None or cid not in self.j.catalogue() or not self._regular_def(d):
            raise ValueError("Эта карта больше недоступна")
        if self._unique_def(d) and any(c.cid == cid for c in self.r.album):
            raise ValueError("Единственная карта уже есть")
        price = int(entry.get("price", _rarity_price(CARD_PRICES, d.get("rarity", 1))))
        self.pay(price)
        card = M.Card(cid, self.r.defs)
        self._finish_new_card(card, extra=int("smith" in self.s["active"]))
        self.j.history.append("Куплено · " + card.name)
        shop[index] = None
        self.s["card_shop"] = shop
        self.refresh()
        self.j.save()
        return card

    def change(self, c, other=None):
        self.change_many([c], other)

    def change_many(self, cards, other=None):
        cards = list(cards)
        self.validate_group(cards)
        deck = list(self.r.deck)
        if cards[0] in deck:
            deck = [c for c in deck if c not in cards]
        else:
            slot = deck.index(other) if other in deck else len(deck)
            if other in deck:
                deck.remove(other)
            ids = {x.cid for x in deck}
            for c in cards:
                if M.deck_limit_reached(c.cid, self.r.defs, ids):
                    raise ValueError(f"В колоде уже есть уникальная карта «{c.name}»")
                ids.add(c.cid)
            deck[slot:slot] = cards
        self.r.deck = deck
        self.refresh()
        self.j.save()

    def roll(self):
        bonus = min(20, self.r.fight // 5)
        return self.rng.choices(
            range(5), weights=[50 - bonus, 28, 15 + bonus * 0.5, 6 + bonus * 0.35, 1 + bonus * 0.15]
        )[0]

    def give_pack(self, tier=None, kind=None):
        tier = self.roll() if tier is None else tier
        if kind is None:
            options = [k for k in KINDS if k != "plain" and (k != "lost" or len(self.s["seen"]) >= 7)]
            kind = self.rng.choice(options) if self.rng.random() < 0.20 else "plain"
        self.s["packs"].append(dict(tier=tier, kind=kind))

    def fuse_block(self, c):
        """Почему карту нельзя слить; None — можно."""
        if c is None:
            return "нужна карта"
        if c.cid in P.CARDS and not c.base.get("alloy"):
            return "обычные заклинания Пиромантки не сливаются"
        model = copy(self.r)
        model.endless, model.album = True, [c]
        why = M.fusion_block(model, c)
        if why == "карты нет в альбоме":
            return "карты нет в сумке"
        return why

    def can_fuse(self, c):
        return self.fuse_block(c) is None

    def fuse_pair_reason(self, a, b, *, require_album=True):
        if a is None or b is None:
            return "нужны две карты"
        if a is b or a.uid == b.uid:
            return "нужны две разные карты"
        if require_album and (a not in self.r.album or b not in self.r.album):
            return "карты нет в сумке"
        for card in (a, b):
            why = self.fuse_block(card)
            if why:
                return why
        layer = lambda card: int((card.base.get("fusion") or {}).get("layer", 0))
        if max(layer(a), layer(b)) + 1 > M.FUSION_MAX_LAYER:
            return f"предел {M.FUSION_MAX_LAYER} слоёв"
        if require_album and a in self.r.deck and b in self.r.deck and len(self.r.deck) - 1 < 10:
            return "в колоде должно остаться хотя бы 10 карт"
        return None

    def _fused_definition(self, card, other):
        a = M.Card(card.cid, self.r.defs, uid=0)
        b = M.Card(other.cid, self.r.defs, uid=0)
        fused = M._fuse_def(self.r, a, b)
        if self.j.hero == "pyro":
            # В Роще даже дорогие компоненты оплачиваются полностью жаром.
            main = M._fuse_use(a.base["main"], b.base["main"])
            main["do"] = [o for o in main["do"] if not o.get("alloy_hint")]
            fused.update(main=main, cost=min(12, a.cost + b.cost), pyro_fusion=True)
            fused["rules"] = [r for r in fused["rules"] if r != "merge"]
            fused["tags"] = [t for t in fused["tags"] if t not in ("Сплав", "Слияние")]
            if any(o["op"] == "damage" for o in main["do"]):
                fused["type"] = "attack"
        return fused

    def _preview_fused(self, fused, cid, keys, prop, rank, borrowed=()):
        card = M.Card(cid, {cid: fused}, uid=0)
        if self.r.stats is not None:
            card.stats = self.r.stats
        if self.j.hero == "pyro":
            card.heat_payment = True
        decorate(card, fused, set(keys), rank, borrowed)
        self.preview_card(card, keys=set(keys), prop=prop)
        return card

    def fuse_preview(self, host, partner):
        if self.fuse_pair_reason(host, partner, require_album=True):
            return None
        fused = self._fused_definition(host, partner)
        marks = [m for m in self.j.slots(host) if m.get("partner") != partner.uid]
        keys = {m["key"] for m in marks}
        prop = (self.s.get("props") or {}).get(str(host.uid), {}) or {}
        borrowed = ()
        for mark in marks:
            if mark.get("key") == "prism" and mark.get("partner"):
                peer = self.j.card_by_uid(mark["partner"])
                if peer is not None:
                    borrowed = tuple(peer.tag_ids)
                    break
        cid = f"__grove_preview_{next(_preview_ids)}_{host.uid}_{partner.uid}"
        return self._preview_fused(fused, cid, keys, prop, prop.get("rank", host.rarity), borrowed)

    def mix_preview(self, index, chosen):
        pack = self.reveal(index)
        chosen = sorted(set(chosen))
        if len(chosen) != 2 or any(not 0 <= i < len(pack["items"]) for i in chosen):
            return None, "Выбери две карты для слияния"
        first, second = pack["items"][chosen[0]], pack["items"][chosen[1]]
        a = M.Card(first["cid"], self.r.defs, uid=-1)
        b = M.Card(second["cid"], self.r.defs, uid=-2)
        why = self.fuse_pair_reason(a, b, require_album=False)
        if why:
            return None, why
        fused = self._fused_definition(a, b)
        keys = set(first.get("wax") or ())
        prop = dict(rank=first["rank"], extra=first["extra"] + int("smith" in self.s["active"]))
        cid = f"__grove_mix_preview_{next(_preview_ids)}_{index}_{chosen[0]}_{chosen[1]}"
        return self._preview_fused(fused, cid, keys, prop, first["rank"]), None

    def fuse(self, c, other):
        why = self.fuse_pair_reason(c, other, require_album=False)
        if why:
            raise ValueError(why)
        fused = self._fused_definition(c, other)
        self.r.fusion_seq += 1
        cid = f"__grove_{self.r.fusion_seq}"
        self.r.defs[cid] = fused
        c.cid = cid
        c.base, c._d = self.r.defs[cid], None

    def _return_partner_marks(self, partner):
        for other in self.j.linked_to(partner):
            marks = self.j.slots(other)
            kept = []
            for mark in marks:
                if mark.get("partner") == partner.uid:
                    self.s["stock"].append(mark["key"])
                else:
                    kept.append(mark)
            if kept:
                self.j.marks[other.uid] = kept
            else:
                self.j.marks.pop(other.uid, None)
        for mark in self.j.marks.pop(partner.uid, []) or []:
            self.s["stock"].append(mark["key"])

    def _fuse_in_album(self, host, partner):
        why = self.fuse_pair_reason(host, partner, require_album=True)
        if why:
            raise ValueError(why)
        old_host, old_partner = host.name, partner.name
        fused = self._fused_definition(host, partner)
        self.r.fusion_seq += 1
        cid = f"__grove_{self.r.fusion_seq}"
        self.r.defs[cid] = fused
        self._return_partner_marks(partner)
        deck = self.r.deck
        if partner in deck:
            idx = deck.index(partner)
            if host in deck:
                deck.remove(partner)
            else:
                deck[idx] = host
        host.cid = cid
        host.base, host._d = self.r.defs[cid], None
        if self.j.hero == "pyro":
            host.heat_payment = True
        self.s["props"].pop(str(partner.uid), None)
        if partner in self.r.album:
            self.r.album.remove(partner)
        self.j.history.append(f"Слияние · «{old_host}» + «{old_partner}» → «{fused['name']}»")
        return host

    def fuse_commit(self, host, partner, cost=0):
        why = self.fuse_pair_reason(host, partner, require_album=True)
        if why:
            raise ValueError(why)
        if cost:
            self.pay(cost)
        self._fuse_in_album(host, partner)
        self.refresh()
        self.j.save()
        return host

    def buy_fusion(self, host, partner):
        if self.s["choices"] or self.s["pending"]:
            raise ValueError("Сначала забери награду")
        return self.fuse_commit(host, partner, cost=PRICE_FUSION)

    def reveal(self, index):
        pack = self.s["packs"][index]
        if "items" in pack:
            return pack
        tier, kind = pack["tier"], pack["kind"]
        n, take, minimum = SPECS[tier]
        pack["take"] = 1 if kind == "fate" else 2 if kind in ("pair", "mix") else take
        neutral = set(self.j.data["cards"]["neutral"])
        pool = [k for k in self.j.catalogue() if self.r.defs[k].get("rarity", 0) > 0]
        if kind == "mirror":
            pool = [c.cid for c in self.r.deck]
        elif kind == "lost":
            pool = list(self.s["seen"])
        elif kind == "road":
            pool = [k for k in pool if k in neutral]
        elif kind == "mix":
            pool = [k for k in pool if self.can_fuse(M.Card(k, self.r.defs))]
        tags = {t for c in self.r.deck for t in c.tag_ids}
        planned = None
        if self.s.get("wild"):
            from .wild_route import SPECIAL, offer
            if kind not in SPECIAL:
                planned = offer(self, pack, pool, n, minimum)
        items = []
        for i in range(n):
            floor = minimum[i] if i < len(minimum) else 1
            roll = self.rng.random()
            if kind in ("plain", "old", "wax", "curse", "pair", "blind", "fate"):
                subset = (
                    [k for k in pool if k not in neutral]
                    if roll < 0.55
                    else (
                        [k for k in pool if tags.intersection(M.card_tag_ids(self.r.defs[k]))]
                        if roll < 0.8
                        else (
                            [k for k in pool if k in neutral]
                            if roll < 0.95
                            else [k for k in pool if self.r.defs[k].get("rarity", 0) >= 3]
                        )
                    )
                )
            else:
                subset = pool
            # В пятом ранге есть собственные карты героя и усиленные экземпляры.
            weight = ((72, 22, 5, 1), (48, 38, 12, 2), (27, 40, 28, 5), (12, 33, 42, 13), (5, 25, 45, 25))[tier]
            desired = max(min(4, floor), self.rng.choices((1, 2, 3, 4), weights=weight)[0])
            if self.j.hero in ("elf", "pyro", "merc", "hunter") and (
                floor == 5 or self.rng.random() < (0.002, 0.006, 0.015, 0.04, 0.08)[tier]
            ):
                special = [k for k in pool if self.r.defs[k].get("rarity") == 5]
                if special:
                    subset, desired = special, 5
            choices = subset or pool
            group = [k for k in choices if self.r.defs[k].get("rarity") == desired]
            opening = pack.get("opening", ())
            if not opening:
                cid = self.rng.choice(group or choices)
            elif i >= n - len(opening):
                cid = opening[i - n]
            else:
                cid = self.rng.choice([k for k in group if k not in opening] or
                                      [k for k in choices if k not in opening] or
                                      [k for k in pool if k not in opening])
            if planned:
                cid = planned[i]
            elif (i == 0 and self.j.hero in ("merc", "hunter", "pyro") and not opening
                  and kind in ("plain", "old", "wax") and desired < 5):
                from .arsenal import build_support
                support = build_support(self.r.deck, self.r.defs, pool, desired)
                if support:
                    cid = self.rng.choice(support)
            elif (i == 0 and self.j.hero == "elf" and not self.s.get("wild") and not opening
                  and kind in ("plain", "old", "wax") and desired < 5):
                # Сохраняем редкость слота. Первая карта помогает собрать сад или стаю.
                schools = {"plant", "beast"} & tags or {"plant", "beast"}
                owned = {c.cid for c in self.r.deck}
                support = [k for k in pool if k not in owned and k not in neutral
                           and self.r.defs[k].get("rarity") == desired
                           and schools.intersection(M.card_tag_ids(self.r.defs[k]))]
                if support:
                    cid = self.rng.choice(support)
            pool.remove(cid)
            card = M.Card(cid, self.r.defs)
            rank = max(floor, card.rarity, 1)
            if not self.s.get("wild") and rank < 5 and self.rng.random() < (0.005, 0.01, 0.025, 0.05, 0.1)[tier]:
                rank = 5
            wax = []
            if kind in ("wax", "mirror", "blind") or rank == 5:
                wax.append(self.rune(card, simple=True))
            if opening and kind == "wax" and cid in opening:
                wax = [WAX_FOR_OPENING.get(cid, "gp_fan" if cid == "gp_furnace" else "gp_brick")]
            if kind == "curse":
                wax = ["eternal", "infinite"] if self.j.hero == "pyro" else [
                    "perfect",
                    self.rng.choice(("pay", "void")) if card.cost and not card.d.get("x_cost") else "void",
                ]
            items.append(dict(cid=cid, rank=rank, wax=wax, extra=int(kind == "old") + int(rank == 5)))
        self.rng.shuffle(items)
        pack["items"] = items
        self.j.save()
        return pack

    def collect(self, index, chosen):
        pack = self.reveal(index)
        items, kind = pack["items"], pack["kind"]
        chosen = sorted(set(chosen))
        if len(chosen) > pack["take"] or any(i < 0 or i >= len(items) for i in chosen):
            raise ValueError("Слишком много карт")
        if kind == "mix" and len(chosen) == 1:
            raise ValueError("Выбери две карты для слияния")
        cards = [M.Card(items[i]["cid"], self.r.defs) for i in chosen]
        if kind == "mix" and cards:
            self.fuse(cards[0], cards.pop())
        for c, i in zip(cards, chosen):
            item = items[i]
            self.r.album.append(c)
            p = self.prop(c)
            p.update(rank=item["rank"], extra=item["extra"] + int("smith" in self.s["active"]))
            for key in item["wax"]:
                self._mark(c, key)
            p["extra"] += max(0, len(self.j.slots(c)) - self.capacity(c))
            self.j.history.append("В сумку · " + c.name)
        if kind == "pair" and len(cards) == 2 and chosen[0] // 2 == chosen[1] // 2:
            self._mark(cards[0], "satellite", cards[1])
            self._mark(cards[1], "double" if self.j.hero == "pyro" else "follow", cards[0])
            for c in cards:
                self.prop(c)["extra"] += 1
        self.r._mark_heat_payment(cards)
        for i, item in enumerate(items):
            if i not in chosen:
                if item["cid"] not in self.s["seen"]:
                    self.s["seen"].append(item["cid"])
                if kind == "fate" and chosen:
                    self.s["stock"].append(self.rune())
        self.r.gold += self.opening_refund(pack, chosen)
        self.s["packs"].pop(index)
        self.refresh()
        self.j.save()
        return cards

    def market(self, paid=False):
        if paid:
            self.pay(15)
        self.s["shop"] = [self.rng.randrange(3), self.roll(), self.roll(), "seals"]
        if self.rng.random() < 0.25 and self.global_pool():
            self.s["shop"][2] = "global"
        self.s["card_shop"] = self._roll_card_shop()
        if paid:
            self.j.save()

    def buy(self, i):
        offer = self.s["shop"][i]
        if offer is None or self.s["choices"] or self.s["pending"]:
            raise ValueError("Сначала забери награду")
        if offer == "global":
            if not self.global_pool():
                raise ValueError("Все знаки героя собраны")
            self.pay(120)
            self.global_offer()
        elif offer == "seals":
            self.pay(60)
            choices = self.rng.sample(self.pool(), 5)
            native = self.j.native_seals()
            if native:
                choices[0] = self.rng.choice([k for k in native if k not in choices[1:]] or choices[:1])
            self.s["pending"].append(dict(keys=choices, take=2))
        else:
            self.pay(PRICES[offer])
            self.give_pack(offer)
        self.s["shop"][i] = None
        self.j.save()

    def take_seals(self, chosen):
        row = self.s["pending"][0]
        if len(set(chosen)) != row["take"] or not set(chosen) <= set(row["keys"]):
            raise ValueError("Выбери нужное число печатей")
        if "uid" in row:
            c = next(x for x in self.r.album if x.uid == row["uid"])
            self.prop(c)["extra"] = self.prop(c).get("extra", 0) + 1
            self._mark(c, chosen[0])
            self.refresh()
        else:
            self.s["stock"].extend(chosen)
        self.s["pending"].pop(0)
        self.j.save()

    def reward(self, battle):
        kind = self.j.sortie.route[self.j.stage][0]
        strong = kind == "battle" and self.j.stage % 5 == 3
        final = self.j.phase == "won"
        low, high = self.income_bounds(self.j.stage, final=final)
        income = 150 if final else self.rng.randint(low, high)
        if self.s.get("wild"):
            from .wild_route import wave_bonus
            extra = wave_bonus(battle)
            income += extra * 10
            if extra:
                self.j.history.append(f"Волны · дополнительных ходов {extra} · +{extra * 10} золота")
        self.s["income"] = income
        self.r.gold += income
        tier = 4 if final else 3 if kind == "boss" else 2 if kind == "elite" else max(int(strong), self.roll())
        if self.s.get("wild") and self.j.stage < 10:
            chapter = self.j.stage // 5
            tier = max(tier, chapter, 4 if kind == "boss" and chapter else 0)
            if getattr(battle, "duration", 0):
                tier = max(tier, min(4, 1 + chapter + extra // 2 + int(extra == 3)))
            self.give_pack(tier, kind="plain" if kind != "battle" or extra == 3 else None)
        else:
            self.give_pack(tier)
        if kind != "battle":
            pool = [k for k in self.pool() if seal_rarity(k) >= (4 if final else 3 if kind == "boss" else 2)]
            choices = self.rng.sample(pool, 3)
            native = self.j.native_seals()
            if native and not final:
                choices[-1] = self.rng.choice([k for k in native if k not in choices[:-1]] or choices[-1:])
            self.s["pending"].append(dict(keys=choices, take=1))
        if final or (self.s.get("wild") and kind == "boss" and self.j.stage in (4, 9)):
            self.global_offer()
        for c in self.r.deck:
            p, keys = self.prop(c), self.keys(c)
            if "veteran" in keys and c.uid in getattr(battle, "played_ids", ()):
                self.add_seal_bonus(c, "veteran", 1)
            if "memory" in keys:
                gain = getattr(battle, "bonus", {}).get(c.uid, 0) // 4
                if gain:
                    self.add_seal_bonus(c, "memory", gain)
            if "adapt" in keys and kind == "boss":
                opts = [
                    k
                    for k in self.pool()
                    if k not in PAIRS and k not in keys and k not in ("fusion", "cocoon") and compatible(c, k)
                ]
                if len(opts) >= 3:
                    self.s["pending"].append(dict(keys=self.rng.sample(opts, 3), take=1, uid=c.uid))
            for m in list(self.j.slots(c)):
                if m["key"] == "cut" and c.uses - m.get("uses", 0) >= 10:
                    p["extra"] = p.get("extra", 0) + 1
                    self.j.slots(c).remove(m)
                if m["key"] == "cocoon":
                    m["age"] = m.get("age", 0) + 1
                    if m["age"] >= 3 and len(keys) > 1:
                        self.j.slots(c).remove(m)
                        self._mark(c, self.rune(c, 3, True))
        self.market()
        self.refresh()

    def launch(self):
        if self.j.phase not in ("draft", "between") or self.s["choices"] or self.s["pending"]:
            raise ValueError("Сначала заверши выбор наград")
        if self.j.phase == "draft" and (self.s["packs"] or len(self.r.deck) < 10):
            raise ValueError("Открой три блистера и оставь в колоде хотя бы 10 карт")
        self.j.phase = "battle"
        self.j.save()
