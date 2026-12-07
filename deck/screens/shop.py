from collections import Counter
from time import perf_counter
import pygame
from ui.stop_scene import Scenery, has_layers, shop_layers, shop_offers_left
from ui import theme as T
from .. import cardface as CF
from .. import map_style
from .. import gfx as G
from .. import model as M
from .rendering import (
    PREP_BUDGET, wide_layout, reading_event, draw_item_icon, Bag, button, chapter_art,
    _stop_title, backdrop,
)
from .rewards import ChoiceScreen
from .blisters import draw_blister_pack, BlisterOpeningScreen


class ShopScreen:
    """Торговец: 3 карты (обычный) или блистеры (нормальный), предметы и зелье."""

    def __init__(self, game):
        self.game = game
        run = game.run
        self.art = chapter_art(run, "shop")
        self.scenery = Scenery() if self.art and has_layers(self.art) else None
        self.cfg = run.data["enemies"]["shop"]
        self.replace = getattr(run, "replace_mode", False)
        self.normal = run.uses_blisters and not self.replace
        self.stock = [] if (self.normal or self.replace) else run.shop_stock()
        self.blisters = []
        if self.normal:
            self.blisters = [(tier, M.BLISTER_INFO[tier]["price"]) for tier in M.BLISTER_TIERS]
            if run.has_unlock("tag_blister") and run.blister_available("tag"):
                self.blisters.append(("tag", M.BLISTER_INFO["tag"]["price"]))
            if (run.has_unlock("rare_blister") and "rare_only" not in run.special_bought
                    and run.blister_available("rare_only")):
                self.blisters.append(("rare_only", M.BLISTER_INFO["rare_only"]["price"]))
            if (run.has_unlock("legendary_blister") and "legendary_only" not in run.special_bought
                    and run.blister_available("legendary_only")):
                self.blisters.append(("legendary_only", M.BLISTER_INFO["legendary_only"]["price"]))
        self._stock_ready = 0
        self._stock_width = None
        self.sold = set()
        self.potion = True
        self.mouse = (0, 0)
        self.rects = []
        self.pack_rects = []
        self.remove_rect = pygame.Rect(T.SCREEN_W // 2 - 480, 520, 300, 56)
        self.potion_rect = pygame.Rect(T.SCREEN_W // 2 - 150, 520, 300, 56)
        self.bag = Bag()
        offer = run.relic_offer(2, "shop") if hasattr(run, "relic_offer") else []
        lo, hi = self.cfg.get("relic_price", [110, 140])
        k = {"common": 0.8, "uncommon": 1.0, "rare": 1.35, "shop": 0.9}
        self.items = [[r, int(run.rng.randint(lo, hi) * k.get(r.get("rarity"), 1.0)),
                       pygame.Rect(T.SCREEN_W // 2 + 180, 520 + 62 * i, 300, 52)] for i, r in enumerate(offer)]
        self.leave_rect = pygame.Rect(T.SCREEN_W // 2 - 110, T.SCREEN_H - 80, 220, 50)
        self.toast = None

    def update(self, dt):
        if self.scenery:
            self.scenery.update(dt)
        if self.toast:
            self.toast = (self.toast[0], self.toast[1] - dt)
            if self.toast[1] <= 0:
                self.toast = None

    def buy(self, i):
        run = self.game.run
        if i in self.sold:
            return False
        card, price = self.stock[i]
        if run.gold < price:
            self.toast = ("Не хватает золота", 1.2)
            return False
        if run.take(card) is False:
            self.toast = ("Уникальная карта уже есть в колоде", 1.2)
            return False
        run.gold -= price
        self.sold.add(i)
        return True

    def buy_blister(self, tier):
        if tier == "tag":
            return self.buy_tag_pack()
        run = self.game.run
        if tier in self.sold:
            return False
        if tier in M.SPECIAL_BLISTER_TIERS and tier in run.special_bought:
            self.toast = ("Такой пак уже куплен за этот забег", 1.4)
            return False
        if not run.blister_available(tier):
            self.toast = ("В пуле не хватает карт для этого пака", 1.4)
            return False
        price = M.BLISTER_INFO[tier]["price"]
        if run.gold < price:
            self.toast = ("Не хватает золота", 1.2)
            return False
        run.gold -= price
        run.add_blister(tier)
        if tier in M.SPECIAL_BLISTER_TIERS and tier != "tag":
            run.special_bought.add(tier)
        self.sold.add(tier)
        self.toast = (f"Куплен {M.BLISTER_INFO[tier]['name'].lower()} · открыть на карте", 1.6)
        return True

    def _tag_pack_options(self):
        run = self.game.run
        counts = Counter()
        for cid in run.blister_pool():
            d = run.defs.get(cid)
            if d:
                counts.update(M.card_tag_ids(d))
        tags = [tag for tag, n in counts.most_common()
                if n >= 3 and tag not in ("unique", "exhaust", "retain",
                                          "ephemeral", "finale", "unactivatable")]
        return run.rng.sample(tags, min(3, len(tags)))

    def open_tag_pack(self, tag, price):
        run = self.game.run
        cards = run.roll_tag_blister(tag)
        if len(cards) < 3:
            self.game.scene = self
            self.toast = ("Для этого тега слишком мало карт", 1.6)
            return False
        if run.gold < price:
            self.game.scene = self
            self.toast = ("Не хватает золота", 1.2)
            return False
        run.gold -= price
        run.album.extend(cards)
        run._mark_heat_payment(cards)
        run.new_cards.update(c.uid for c in cards)
        self.sold.add("tag")
        self.game.autosave()
        self.game.scene = BlisterOpeningScreen(self.game, "tag", cards, return_scene=self)
        return True

    def buy_tag_pack(self):
        run = self.game.run
        if "tag" in self.sold:
            return False
        price = M.BLISTER_INFO["tag"]["price"]
        if run.gold < price:
            self.toast = ("Не хватает золота", 1.2)
            return False
        if run.focus and run.focus["kind"] == "tag":
            if not run.blister_available("tag"):
                self.toast = ("В пуле не хватает карт этого тега", 1.4)
                return False
            return self.open_tag_pack(run.focus["value"], price)
        tags = self._tag_pack_options()
        if not tags:
            self.toast = ("Нет тегов с достаточным пулом", 1.4)
            return False

        def taken(tag):
            self.open_tag_pack(tag, price)

        self.game.scene = ChoiceScreen(
            self.game, "Теговый блистер",
            "Выберите тег пака — все три карты будут с этим тегом.",
            [(M.tag_label(tag), None, tag) for tag in tags], taken,
            skip=lambda: setattr(self.game, "scene", self))
        return True

    @property
    def relic(self):
        """Совместимость: первый непроданный предмет."""
        return next((it[0] for it in self.items if it[0] is not None), None)

    def buy_relic(self, i=None):
        run = self.game.run
        if i is None:
            i = next((k for k, it in enumerate(self.items) if it[0] is not None), None)
        if i is None or self.items[i][0] is None or run.gold < self.items[i][1]:
            return False
        if getattr(run, "item_limit", None) and len(run.relics) >= run.item_limit:
            self._replace_relic(i)
            return False
        r, price, _ = self.items[i]
        run.gold -= price
        run.relics.append(r)
        self.toast = (f"Предмет: {r['name']}", 1.6)
        self.items[i][0] = None
        return True

    def _replace_relic(self, i):
        run = self.game.run
        r, price, _ = self.items[i]
        if run.gold < price:
            self.toast = ("Не хватает золота", 1.2)
            return

        def done(old):
            run.gold -= price
            run.relics.remove(old)
            run.relics.append(r)
            self.items[i][0] = None
            self.toast = (f"Предмет: {r['name']} (вместо «{old['name']}»)", 1.8)
            self.game.scene = self

        self.game.scene = ChoiceScreen(self.game, "Сумка полна",
                                       f"Слотов {run.item_limit}: выберите предмет, который заменить",
                                       [(x["name"], None, x) for x in run.relics], done,
                                       skip=lambda: setattr(self.game, "scene", self), relics=True)

    def drink(self):
        run = self.game.run
        price = self.cfg["potion_price"]
        if not self.potion or run.gold < price or run.hp >= run.max_hp:
            return False
        run.gold -= price
        run.hp = min(run.max_hp, run.hp + self.cfg["potion_heal"])
        self.potion = False
        return True

    def card_under(self):
        return next((self.stock[i][0] for r, i in self.rects if r.collidepoint(self.mouse)), None)

    def handle(self, ev):
        if self.bag.event(ev):
            return
        if reading_event(self, ev, self.card_under):
            return
        run = self.game.run
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:                    # колесо над картой Пиромантки — уровень
            CF.wheel_level(self.card_under(), ev.y)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, i in self.rects:
                c = self.stock[i][0]
                if r.collidepoint(ev.pos) and CF.level_at(c, r, ev.pos) is not None:
                    CF.set_level(c, CF.level_at(c, r, ev.pos))   # кружок уровня — не покупка
                    return
            for r, i in self.rects:
                if r.collidepoint(ev.pos):
                    self.buy(i)
                    return
            for r, tier in getattr(self, "pack_rects", ()):
                if r.collidepoint(ev.pos):
                    self.buy_blister(tier)
                    return
            if (not self.normal and not self.replace and self.remove_rect.collidepoint(ev.pos)
                    and run.gold >= run.remove_price):
                self.game.pick_remove(back=self, paid=True)
            elif any(it[2].collidepoint(ev.pos) for it in self.items):
                self.buy_relic(next(k for k, it in enumerate(self.items) if it[2].collidepoint(ev.pos)))
            elif self.potion_rect.collidepoint(ev.pos):
                self.drink()
            elif self.leave_rect.collidepoint(ev.pos):
                self.game.to_map()
            elif self.scenery:
                self.scenery.touch(ev.pos)
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.game.to_map()

    def draw_pack_section(self, surf, area, title, offers, style):
        if not offers:
            return
        run = self.game.run
        T.text(surf, title, (area.x, area.y), 22, style.paper, True, shadow=True)
        gap = 12
        width = (area.w - 2 * gap) // 3
        for i, (tier, price) in enumerate(offers):
            rect = pygame.Rect(area.x + i * (width + gap), area.y + 38, width, area.h - 38)
            sold = tier in self.sold or tier in run.special_bought
            hot = rect.collidepoint(self.mouse) and not sold
            T.frame(surf, rect, 244, accent=T.SELECT if hot else style.trim, fill=style.bottom)
            info = M.BLISTER_INFO[tier]
            T.text(surf, info["name"], (rect.centerx, rect.y + 22), 17, style.paper, True, center=True)
            pack_h = rect.h - 103
            pack = pygame.Rect(0, 0, round(pack_h * 512 / 720), pack_h)
            pack.midtop = (rect.centerx, rect.y + 40)
            draw_blister_pack(surf, pack, tier, run, hot=hot, alpha=105 if sold else 255)
            limit = "1 за забег" if tier in ("rare_only", "legendary_only") else "1 за визит"
            T.text(surf, limit, (rect.centerx, rect.bottom - 42), 14, T.TEXT_DIM, center=True)
            T.text(surf, "Продано" if sold else f"{price} золота", (rect.centerx, rect.bottom - 18),
                   17, style.accent if run.gold >= price and not sold else T.TEXT_DIM, True, center=True)
            self.pack_rects.append((rect, tier))

    def draw(self, surf):
        sw = wide_layout(surf)[0]
        cx = sw // 2
        canvas = G.is_canvas(surf)
        run = self.game.run
        style = map_style.for_run(run)
        if self.scenery:
            try:
                layers = shop_layers(self.art, surf.native.get_size()) if canvas else None
                if canvas and layers is None:
                    backdrop(surf, 55, self.art, full=True)
                    self.scenery.prop_rect = None
                elif layers == ():
                    backdrop(surf, 45, self.art, full=True)
                else:
                    self.scenery.draw(surf, self.art, self.mouse, layers=layers)
            except (OSError, pygame.error):
                backdrop(surf, 45, self.art, full=True)
        elif self.art:
            backdrop(surf, 45, self.art, full=True)
        else:
            backdrop(surf, 200)
        _stop_title(surf, style, "Торговец", f"Золото · {run.gold}     Здоровье · {run.hp}/{run.max_hp}")
        motion = self.scenery.ground_offset if self.scenery else (0, 0)
        move_x, move_y = round(motion[0]), round(motion[1])
        side = min(300, sw // 6 + 20)
        inset = max(25, (sw - 1680) // 2)
        services_x = sw - inset - side + move_x
        y0 = 301 + move_y
        T.text(surf, "Предметы", (services_x + side // 2, y0 - 28), 20, style.paper, True,
               center=True, shadow=True)
        T.text(surf, "Зелье" if self.normal else "Услуги и зелье", (services_x + side // 2, 537 + move_y), 20, style.paper, True,
               center=True, shadow=True)
        n = len(self.blisters) if self.normal else len(self.stock)
        gap = max(16, min(50, (sw - 1160) // 5))
        cards_left = shop_offers_left(sw) + move_x
        area = services_x - cards_left - 26
        offers_center = cards_left + area // 2
        if not self.normal and not self.replace:
            T.text(surf, "Карты", (offers_center, 275 + move_y), 20, style.paper, True, center=True, shadow=True)
        cw = min(232, (area - gap * max(0, n - 1)) // max(1, n))
        stock_width = round(cw * surf.S) if canvas else cw
        if stock_width != self._stock_width:
            self._stock_width, self._stock_ready = stock_width, 0
        ch = round(cw * 1.46)
        distance = cw + gap
        self.remove_rect = pygame.Rect(services_x, 558 + move_y, side, 55)
        self.potion_rect = pygame.Rect(services_x, (558 if self.normal else 627) + move_y, side, 48)
        for i, it in enumerate(self.items):
            it[2] = pygame.Rect(services_x, y0 + 113 * i, side, 103)
        self.leave_rect = pygame.Rect(services_x, T.SCREEN_H - 72 + move_y, side, 46)
        self.rects = []
        self.pack_rects = []
        deadline = perf_counter() + PREP_BUDGET
        if self.normal:
            left = max(24, (sw - 1620) // 2)
            space = pygame.Rect(left, 136 + move_y, services_x - left - 22, 267)
            regular = [offer for offer in self.blisters if offer[0] in M.BLISTER_TIERS]
            special = [offer for offer in self.blisters if offer[0] in M.SPECIAL_BLISTER_TIERS]
            if not special:
                space.y += 96
                space.h += 74
            self.draw_pack_section(surf, space, "Обычные блистеры", regular, style)
            self.draw_pack_section(surf, space.move(0, space.h + 12), "Особые паки", special, style)
        else:
            for i, (card, price) in enumerate(self.stock):
                place = i - (n - 1) / 2
                top = min(462, T.SCREEN_H - ch - 56) - round(abs(place) * 33) + move_y
                r = pygame.Rect(round(offers_center + place * distance - cw / 2), top, cw, ch)
                sold = i in self.sold
                hot = r.collidepoint(self.mouse) and not sold
                tilt = ((self.mouse[0] - r.centerx) / r.w * 2, (self.mouse[1] - r.centery) / r.h * 2) if hot else (0, 0)
                if i < self._stock_ready or not canvas or perf_counter() < deadline:
                    CF.blit_card(surf, r, card, hot=hot, alpha=100 if sold else 255, tilt=tilt)
                    self._stock_ready = max(self._stock_ready, i + 1)
                else:
                    T.frame(surf, r, 230, accent=style.trim, fill=style.bottom)
                    T.text(surf, card.name, r.center, 17, T.TEXT, True, center=True)
                price_box = pygame.Rect(r.centerx - 60, r.bottom + 5, 120, 25)
                T.frame(surf, price_box, 230, accent=style.trim, fill=style.bottom, corners=False)
                T.text(surf, "продано" if sold else f"{price} золота", price_box.center, 15,
                       T.TEXT_DIM if sold else (style.accent if run.gold >= price else (200, 110, 100)),
                       True, center=True)
                self.rects.append((r, i))
        if not self.normal and not self.replace:
            button(surf, self.remove_rect, f"Удалить карту — {run.remove_price}", self.mouse,
                   on=run.gold >= run.remove_price, accent=style.accent)
        pp = self.cfg["potion_price"]
        button(surf, self.potion_rect, f"Зелье +{self.cfg['potion_heal']} HP — {pp}" if self.potion else "Зелье продано",
               self.mouse, on=self.potion and run.gold >= pp and run.hp < run.max_hp, accent=style.accent)
        for rl, price, rr in self.items:
            if rl is None:
                button(surf, rr, "Продано", self.mouse, on=False)
                continue
            affordable = run.gold >= price
            hovered = rr.collidepoint(self.mouse)
            T.frame(surf, rr, 243 if hovered else 221, accent=style.accent if hovered else style.trim,
                    fill=style.bottom)
            draw_item_icon(surf, rl, (rr.x + 44, rr.centery), 64)
            lines = T.wrap(rl["name"], 17, rr.w - 94, True)
            for i, line in enumerate(lines):
                T.text(surf, line, (rr.x + 84, rr.y + 16 + 20 * i), 17,
                       T.TEXT if affordable else T.TEXT_DIM, True)
            T.text(surf, f"{price} золота", (rr.x + 84, rr.bottom - 30), 15, style.accent, True)
        hot = next((it for it in self.items if it[0] is not None and it[2].collidepoint(self.mouse)), None)
        if hot is not None:
            from ..items import RARITY_NAME, about
            rl, _, rr = hot
            lines = T.wrap(f"{rl['name']} ({RARITY_NAME.get(rl.get('rarity'), '')}): {about(rl, run)}", 16, 372)
            tip = T.tooltip_box(rr, (400, 21 + 18 * len(lines)),
                                pygame.Rect(12, max(104, y0), sw - 24, T.SCREEN_H - max(104, y0) - 12))
            T.frame(surf, tip, 242, accent=style.trim, fill=style.bottom)
            for k, ln in enumerate(lines):
                T.text(surf, ln, (tip.x + 14, tip.y + 10 + 18 * k), 16, T.TEXT)
        self.bag.bar(surf, run, (sw - 40, 84), self.mouse, right=True)
        button(surf, self.leave_rect, "Уйти (Esc)", self.mouse, primary=True, accent=style.accent)
        for rect, tier in self.pack_rects:
            if rect.collidepoint(self.mouse) and not self.bag.open:
                odds = M.blister_odds_text(tier)
                guarantee = M.blister_guarantee_text(tier)
                lines = T.wrap(odds, 15, 332) + T.wrap(guarantee, 15, 332)
                tip = T.tooltip_box(rect, (360, 28 + 20 * len(lines)), pygame.Rect(12, 12, sw - 24, T.SCREEN_H - 24))
                T.frame(surf, tip, 248, accent=style.trim, fill=style.bottom)
                for i, line in enumerate(lines):
                    T.text(surf, line, (tip.x + 14, tip.y + 14 + i * 20), 15, T.TEXT)
                break
        self.bag.draw(surf, run)
        if self.toast:
            T.text(surf, self.toast[0], (cx, 700 if self.normal else 337), 18, (255, 190, 135),
                   True, center=True, shadow=True)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)
