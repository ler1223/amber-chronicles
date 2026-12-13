import pygame
from ui import widgets
from ui import theme as T
from .. import cardface as CF
from .. import model as M
from .rendering import CW, CH, wide_layout, reading_event, button, backdrop


class DeckScreen:
    """Колода сеткой — крупные карты, колесо прокручивает, под мышью карта увеличивается. Просмотр (back) или
    выбор карты (on_pick — удалить у торговца или у костра)."""

    def __init__(self, game, title, cards, back, on_pick=None, sub=None):
        self.game = game
        self.title = title
        self.sub = sub
        self.cards = cards
        self.back = back
        self.on_pick = on_pick
        self.mouse = (0, 0)
        self.rects = []
        self.scroll = 0
        self.scroll_drag = widgets.ScrollDrag()
        self.scroll_track = None
        self.W = T.SCREEN_W
        self.back_rect = pygame.Rect(T.SCREEN_W // 2 - 110, T.SCREEN_H - 60, 220, 46)

    def update(self, dt):
        pass

    def layout(self):
        k = 1.12 if self.W < 1500 else 1.3
        w, h = int(CW * k), int(CH * k)
        per = max(1, (self.W - 60) // (w + 14))
        x0 = (self.W - per * (w + 14) + 14) // 2
        rows = -(-len(self.cards) // per)
        top = 96
        view_h = T.SCREEN_H - 76 - top
        self.max_scroll = max(0, rows * (h + 16) - view_h)
        self.scroll = max(0, min(self.scroll, self.max_scroll))
        return [(pygame.Rect(x0 + (i % per) * (w + 14), top + (i // per) * (h + 16) - self.scroll, w, h), c)
                for i, c in enumerate(self.cards)]

    def card_under(self):
        return next((c for r, c in self.rects if r.collidepoint(self.mouse) and 90 < self.mouse[1] < T.SCREEN_H - 70),
                    None)

    def draw_card(self, surf, rect, card, hot=False):
        CF.blit_card(surf, rect, card, hot=hot)

    def handle(self, ev):
        if reading_event(self, ev, self.card_under):
            return
        drag = self.scroll_drag.handle(ev, {"cards": self.scroll_track})
        if drag is not None:
            self.scroll = drag[1]
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll -= ev.y * 90
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.back_rect.collidepoint(ev.pos):
                self.back()
                return
            hb = getattr(self, "hover_big", None)
            if hb is not None and CF.level_at(hb[1], hb[0], ev.pos) is not None:   # кружок уровня — не выбор
                CF.set_level(hb[1], CF.level_at(hb[1], hb[0], ev.pos))
                return
            for r, c in self.rects:
                if r.collidepoint(ev.pos) and self.on_pick and 90 < ev.pos[1] < T.SCREEN_H - 70:
                    self.on_pick(c)
                    return
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_d):
            self.back()

    def draw(self, surf):
        self.W = wide_layout(surf)[0]
        self.back_rect.center = (self.W // 2, T.SCREEN_H - 37)
        backdrop(surf, 215)
        self.rects = self.layout()
        clip = pygame.Rect(0, 90, self.W, T.SCREEN_H - 160)
        surf.set_clip(clip)
        hover = None
        for r, c in self.rects:
            if r.bottom < clip.top or r.top > clip.bottom:
                continue
            self.draw_card(surf, r, c)
            caption = c.rarity_name
            if self.title == "Прозрение у костра":
                caption = f"№{c.uid} · {c.insight_misses}/{M.INSIGHT_PITY} промахов"
            T.text(surf, caption, (r.centerx, r.bottom + 6), 13,
                   M.CARD_RARITY_COLOR.get(c.rarity, T.TEXT_DIM), center=True)
            if getattr(self, "reading", None) is None and r.collidepoint(self.mouse) and clip.collidepoint(self.mouse):
                hover = (r, c)
        surf.set_clip(None)
        self.hover_big = None
        if hover:                                        # под мышью — крупно, в полном разрешении
            r, c = hover
            big = pygame.Rect(0, 0, 300, round(300 * CF.FH / CF.FW))
            big.center = r.center
            big.clamp_ip(pygame.Rect(8, 8, self.W - 16, T.SCREEN_H - 16))
            self.hover_big = (big, c)
            sh = pygame.Surface(big.size, pygame.SRCALPHA)
            pygame.draw.rect(sh, (0, 0, 0, 140), sh.get_rect(), border_radius=22)
            surf.blit(sh, big.move(8, 10))
            self.draw_card(surf, big, c, hot=self.on_pick is not None)
        T.heading(surf, self.title, (self.W // 2, 30), center=True)
        if self.sub:
            T.text(surf, self.sub, (self.W // 2, 62), 15, T.TEXT_DIM, center=True)
        self.scroll_track = T.scroll_track(surf, clip.inflate(-20, 0), self.scroll, self.max_scroll)
        T.footer_hint(surf, "Shift — читать · колесо — прокрутка", self.W - 16, T.SCREEN_H - 20)
        button(surf, self.back_rect, "Назад (Esc)", self.mouse)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)


class AlbumScreen:
    """Колода и альбом в одном окне: сетка копий слева, компактная колода справа.
    Клик по копии — взять в колоду или убрать; Shift — читать; колесо — прокрутка."""

    gpu_ui = False                                     # много карт/текста: CPU-холст пока быстрее

    DECK_W = 300                                       # ширина колонки колоды
    ROW_H = 46                                         # строка колоды
    CARD_W = 420                                       # крупный просмотр под мышью
    FOOTER_H = 96                                      # статистика под списком

    def __init__(self, game, back=None):
        self.game = game
        self.back = back
        self.mouse = (0, 0)
        self.scroll_album = 0
        self.scroll_deck = 0
        self.scroll_drag = widgets.ScrollDrag()
        self.tracks = {}
        self.filter = "all"
        self.kind = "all"
        self.rarity = 0
        self.tag_filter = None
        self.search = ""
        self.search_active = False
        self.search_rect = pygame.Rect(0, 0, 0, 0)
        self.toast = None
        self.toast_t = 0.0
        self.reading = None
        self.preview_card = None
        self.preview_tag_rects = []
        self.album_rects = []
        self.deck_rects = []
        self.deck_groups = []
        self.filter_rects = []
        self.preset_rects = []
        self.presets_open = False
        self.stats = None
        self.hover_big = None
        self.album_panel = pygame.Rect(0, 0, 0, 0)
        self.deck_panel = pygame.Rect(0, 0, 0, 0)
        self.content_a = pygame.Rect(0, 0, 0, 0)
        self.content_d = pygame.Rect(0, 0, 0, 0)
        self.card_w = self.card_h = 0
        self.max_album = self.max_deck = 0
        cards = self.available()
        self.preview_card = cards[0] if cards else None
        self.back_rect = pygame.Rect(T.SCREEN_W // 2 - 110, T.SCREEN_H - 60, 220, 44)
        self.pack_rect = pygame.Rect(T.SCREEN_W // 2 - 390, T.SCREEN_H - 60, 250, 44)
        self.presets_rect = pygame.Rect(self.pack_rect.right + 12, self.pack_rect.y, 170, 42)

    def update(self, dt):
        if self.toast_t > 0:
            self.toast_t = max(0.0, self.toast_t - dt)
            if self.toast_t <= 0:
                self.toast = None

    def say(self, text, sec=1.6):
        self.toast, self.toast_t = text, sec

    def set_tag_filter(self, tag):
        """Тег на карте — фильтр «все карты с этим тегом»; повторный клик снимает."""
        tag = M.tag_id(tag)
        self.tag_filter = None if self.tag_filter == tag else tag
        self.scroll_album = 0
        self.say("Все карты без фильтра" if self.tag_filter is None else f"Тег: {M.tag_label(tag)}")

    def clear_filters(self):
        self.filter, self.kind, self.rarity = "all", "all", 0
        self.tag_filter, self.search = None, ""
        self.scroll_album = 0
        self.say("Фильтры сброшены")

    def available(self):
        run = self.game.run
        cards = run.album
        if self.filter == "hero":
            cards = [c for c in cards if c.category in ("hero", "basic")]
        elif self.filter == "neutral":
            cards = [c for c in cards if c.category == "neutral"]
        if self.kind != "all":
            cards = [c for c in cards if c.d.get("type") == self.kind]
        if self.rarity:
            cards = [c for c in cards if c.rarity == self.rarity]
        if self.tag_filter:
            cards = [c for c in cards if self.tag_filter in c.tag_ids]
        term = self.search.strip().lower()
        if term:
            cards = [c for c in cards if term in c.name.lower() or
                     any(term in M.tag_label(tag).lower() for tag in c.tag_ids)]
        return sorted(cards, key=lambda c: (c.name, c.rarity, c.tier, c.uid))

    @staticmethod
    def _cost(card):
        return card.cost if isinstance(card.cost, int) else 9

    def _deck_groups(self):
        """Одинаковые карты — одной строкой; лучшая копия сверху, худшая уходит по клику."""
        groups = {}
        for card in self.game.run.deck:
            groups.setdefault(card.cid, []).append(card)
        out = []
        for cards in groups.values():
            cards.sort(key=lambda c: (not c.insight_ready(), -c.insight_progress(), c.uid))
            out.append(cards)
        out.sort(key=lambda cards: (self._cost(cards[0]), cards[0].name, cards[0].cid))
        return out

    def _layout(self, w):
        width = min(w - 48, 1460)
        left = (w - width) // 2
        deck_w = self.DECK_W if w < 1600 else 320
        self.album_panel = pygame.Rect(left, 106, width - deck_w - 16, T.SCREEN_H - 180)
        self.deck_panel = pygame.Rect(self.album_panel.right + 16, 106, deck_w, T.SCREEN_H - 180)

        self.album_rects, self.deck_rects, self.deck_groups = [], [], []
        self.content_a = self.album_panel.inflate(-36, 0)
        self.content_a.y += 88
        self.content_a.h -= 100
        cols = max(3, self.content_a.w // 240)
        card_w = (self.content_a.w - (cols - 1) * 12) // cols
        self.card_w, self.card_h = card_w, round(card_w * CF.FH / CF.FW)
        cards = self.available()
        rows = -(-len(cards) // cols)
        stride = self.card_h + 28
        self.max_album = max(0, rows * stride - self.content_a.h)
        self.scroll_album = max(0, min(self.scroll_album, self.max_album))
        for i, card in enumerate(cards):
            r = pygame.Rect(self.content_a.x + i % cols * (card_w + 12),
                            self.content_a.y + i // cols * stride - self.scroll_album,
                            card_w, self.card_h)
            self.album_rects.append((r, card))

        self.content_d = pygame.Rect(self.deck_panel.x + 14, self.deck_panel.y + 56,
                                     self.deck_panel.w - 28, self.deck_panel.h - 56 - self.FOOTER_H)
        groups = self._deck_groups()
        self.max_deck = max(0, len(groups) * self.ROW_H - self.content_d.h)
        self.scroll_deck = max(0, min(self.scroll_deck, self.max_deck))
        for i, cards in enumerate(groups):
            r = pygame.Rect(self.content_d.x, self.content_d.y + i * self.ROW_H - self.scroll_deck,
                            self.content_d.w, self.ROW_H - 2)
            self.deck_rects.append((r, cards[0]))
            self.deck_groups.append((r, cards, cards[0]))
        return self.album_panel

    def card_under(self):
        if self.content_a.collidepoint(self.mouse):
            for r, c in self.album_rects:
                if r.collidepoint(self.mouse):
                    return c
        if self.content_d.collidepoint(self.mouse):
            for r, cards, card in self.deck_groups:
                if r.collidepoint(self.mouse):
                    return card
        return None

    def handle(self, ev):
        if reading_event(self, ev, self.card_under):
            return
        drag = self.scroll_drag.handle(ev, self.tracks)
        if drag is not None:
            key, offset = drag
            if key == "album":
                self.scroll_album = offset
            else:
                self.scroll_deck = offset
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            if self.presets_open:
                return
            if self.deck_panel.collidepoint(self.mouse):
                self.scroll_deck -= ev.y * 90
                self.scroll_deck = max(0, min(self.scroll_deck, self.max_deck))
            elif self.album_panel.collidepoint(self.mouse):
                self.scroll_album -= ev.y * 90
                self.scroll_album = max(0, min(self.scroll_album, self.max_album))
        elif ev.type == pygame.KEYDOWN and self.search_active:
            if ev.key == pygame.K_ESCAPE:
                self.search = ""
                self.search_active = False
            elif ev.key == pygame.K_RETURN:
                self.search_active = False
            elif ev.key == pygame.K_BACKSPACE:
                self.search = self.search[:-1]
            elif ev.unicode and ev.unicode.isprintable() and len(self.search) < 18:
                self.search += ev.unicode
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                if self.presets_open:
                    self.presets_open = False
                else:
                    self.game.scene = self.back or self.game.scene
            elif ev.key in (pygame.K_d, pygame.K_k):
                self.game.scene = self.back or self.game.scene
            elif ev.key == pygame.K_b:
                self.game.open_blisters()
            elif ev.key == pygame.K_p:
                self.presets_open = not self.presets_open
            elif ev.key == pygame.K_SLASH:
                self.search_active = True
            elif ev.key == pygame.K_f:
                self.filter = {"all": "hero", "hero": "neutral", "neutral": "all"}[self.filter]
            elif ev.key == pygame.K_t:
                order = ("all", "attack", "skill", "power")
                self.kind = order[(order.index(self.kind) + 1) % len(order)]
            elif ev.key == pygame.K_r:
                self.rarity = (self.rarity + 1) % 5
            elif ev.key == pygame.K_u:
                self.set_tag_filter("unique")
            elif ev.key == pygame.K_g:
                tags = list(dict.fromkeys(self.preview_card.tag_ids)) if self.preview_card else []
                if tags:
                    i = tags.index(self.tag_filter) + 1 if self.tag_filter in tags else 0
                    self.set_tag_filter(tags[i % len(tags)])
            elif ev.key == pygame.K_c:
                self.clear_filters()
            elif ev.key == pygame.K_HOME:
                self.scroll_album = 0
            elif ev.key == pygame.K_END:
                self.scroll_album = self.max_album
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            pos = ev.pos
            if self.presets_rect.collidepoint(pos):
                self.presets_open = not self.presets_open
                return
            if self.presets_open:
                for r, action, slot in self.preset_rects:
                    if r.collidepoint(pos):
                        self._use_preset(action, slot)
                        return
                if self._preset_popup_rect().collidepoint(pos):
                    return
                self.presets_open = False
                return
            if self.search_rect.collidepoint(pos):
                self.search_active = not self.search_active
                return
            if self.search_active:
                self.search_active = False
                return
            if self.back_rect.collidepoint(pos):
                self.game.scene = self.back or self.game.scene
                return
            if self.pack_rect.collidepoint(pos):
                self.game.open_blisters()
                return
            for r, kind, value in self.filter_rects:
                if r.collidepoint(pos):
                    if kind == "filter":
                        self.filter = value
                    elif kind == "kind":
                        self.kind = value
                    else:
                        self.rarity = value
                    return
            for r, tag in self.preview_tag_rects:
                if r.collidepoint(pos):
                    self.set_tag_filter(tag)
                    return
            if self.hover_big is not None and self.hover_big[0].collidepoint(pos):
                self.toggle_card(self.hover_big[1])
                return
            for r, c in self.album_rects:
                if r.collidepoint(pos) and self.content_a.collidepoint(pos):
                    self.toggle_card(c)
                    return
            for r, cards, card in self.deck_groups:
                if r.collidepoint(pos) and self.content_d.collidepoint(pos):
                    self.remove_group(cards)
                    return

    def toggle_card(self, card):
        """Копия в альбоме: свободную берём в колоду, уже взятую — возвращаем в альбом."""
        run = self.game.run
        if card in run.deck:
            if not run.remove_from_deck(card):
                self.say(f"В колоде минимум {M.MIN_DECK} карт")
                return
        else:
            if not run.add_to_deck(card):
                self.say("Эту копию нельзя взять ещё раз")
                return
            run.new_cards.discard(card.uid)
        self.game.autosave()

    def remove_group(self, cards):
        """Строка колоды: убираем худшую копию — с меньшим прогрессом прозрений."""
        if not self.game.run.remove_from_deck(cards[-1]):
            self.say(f"В колоде минимум {M.MIN_DECK} карт")
            return
        self.game.autosave()

    def _preset_popup_rect(self):
        return pygame.Rect(self.presets_rect.x, self.presets_rect.y - 120, 300, 116)

    def _use_preset(self, action, slot):
        if action == "save":
            self.game.run.save_deck_preset(slot)
            self.game.autosave()
            self.say(f"Колода сохранена в пресет {slot.upper()}")
        elif self.game.run.load_deck_preset(slot):
            self.game.autosave()
            self.scroll_deck = 0
            self.say(f"Колода взята из пресета {slot.upper()}")
        else:
            self.say("Пресет пуст или в нём меньше 12 карт")
        self.presets_open = False

    def draw(self, surf):
        run = self.game.run
        self.W = wide_layout(surf)[0]
        self._layout(self.W)
        backdrop(surf, 213, full=True)
        T.heading(surf, "Колода", (self.W // 2, 30), center=True)
        hint = self.toast or "Клик по карте — в колоду или из колоды · Shift — читать"
        T.text(surf, hint, (self.W // 2, 72), 16, T.TEXT_DIM, center=True)
        T.frame(surf, self.album_panel, 238, accent=T.AMBER_DIM)
        T.frame(surf, self.deck_panel, 238, accent=T.AMBER_DIM)

        count = len(self.album_rects)
        caption = M.tag_label(self.tag_filter) if self.tag_filter else "Альбом"
        T.text(surf, f"{caption} · {count}", (self.album_panel.x + 16, self.album_panel.y + 12),
               19, T.AMBER, True)
        self._draw_search(surf)
        self._filters(surf)
        self._draw_grid(surf, self.album_rects, self.content_a)
        if not count:
            T.text(surf, "По этим фильтрам карт нет", self.content_a.center, 17, T.TEXT_DIM, center=True)

        self.stats = run.deck_stats()
        enough = len(run.deck) >= M.MIN_DECK
        T.text(surf, f"В колоде · {len(run.deck)}", (self.deck_panel.x + 14, self.deck_panel.y + 10),
               19, T.AMBER if enough else (240, 150, 110), True)
        T.text(surf, f"минимум {M.MIN_DECK} · клик по строке — убрать",
               (self.deck_panel.x + 14, self.deck_panel.y + 34), 12, T.TEXT_DIM)
        self._draw_deck_groups(surf)
        draw_deck_stats_column(surf, self.deck_panel, self.stats)
        self.tracks["album"] = T.scroll_track(surf, self.content_a.move(10, 0), self.scroll_album, self.max_album)
        self.tracks["deck"] = T.scroll_track(surf, self.content_d.move(8, 0), self.scroll_deck, self.max_deck)
        self._draw_hover(surf)

        self.pack_rect = pygame.Rect(self.album_panel.left, T.SCREEN_H - 60, 200, 42)
        self.presets_rect = pygame.Rect(self.pack_rect.right + 12, self.pack_rect.y, 170, 42)
        self.back_rect = pygame.Rect(self.deck_panel.right - 194, self.pack_rect.y, 194, 42)
        button(surf, self.pack_rect, f"Блистеры {len(run.blisters)} · B", self.mouse)
        button(surf, self.presets_rect, "Пресеты A/B · P", self.mouse, primary=self.presets_open)
        button(surf, self.back_rect, "Назад · Esc", self.mouse)
        self._draw_presets(surf)
        if self.reading is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)

    def _filters(self, surf):
        x, y = self.album_panel.x + 10, self.album_panel.y + 40
        labels = (("all", "Все"), ("hero", "Герой"), ("neutral", "Нейтрал"))
        self.filter_rects = []
        for key, label in labels:
            r = pygame.Rect(x, y, 83 if key == "neutral" else 64, 26)
            button(surf, r, label, self.mouse, primary=self.filter == key, accent=(150, 200, 240))
            self.filter_rects.append((r, "filter", key))
            x = r.right + 5
        names = ["все", "обыч.", "необыч.", "редкая", "легенд."]
        r = pygame.Rect(x + 4, y, 160, 26)
        button(surf, r, f"Редк.: {names[self.rarity]}", self.mouse, primary=bool(self.rarity),
               accent=(150, 200, 240))
        self.filter_rects.append((r, "rarity", (self.rarity + 1) % 5))
        kinds = (("all", "все"), ("attack", "атака"), ("skill", "умение"), ("power", "сила"))
        r = pygame.Rect(x + 170, y, 96, 26)
        button(surf, r, "Тип: " + dict(kinds)[self.kind], self.mouse, primary=self.kind != "all",
               accent=(150, 200, 240))
        order = [key for key, _ in kinds]
        self.filter_rects.append((r, "kind", order[(order.index(self.kind) + 1) % len(order)]))

    def _draw_search(self, surf):
        r = pygame.Rect(self.album_panel.right - 192, self.album_panel.y + 6, 182, 24)
        self.search_rect = r
        T.frame(surf, r, 238, accent=T.SELECT if self.search_active else (95, 84, 66),
                fill=(30, 25, 20), corners=False)
        text = self.search or "Имя или тег"
        if self.search_active:
            text += "|"
        T.text(surf, text, (r.x + 8, r.y + 4), 12,
               T.TEXT if self.search or self.search_active else T.TEXT_DIM)

    def _draw_presets(self, surf):
        self.preset_rects = []
        if not self.presets_open:
            return
        r = self._preset_popup_rect()
        T.frame(surf, r, 246, accent=T.AMBER_DIM, fill=(24, 20, 16))
        T.text(surf, "Пресеты колоды", (r.x + 12, r.y + 8), 15, T.AMBER, True)
        bw, bh = (r.w - 30) // 2, 32
        for i, (action, slot) in enumerate((("save", "a"), ("load", "a"), ("save", "b"), ("load", "b"))):
            br = pygame.Rect(r.x + 10 + (i % 2) * (bw + 10), r.y + 32 + (i // 2) * 38, bw, bh)
            saved = slot in self.game.run.deck_presets
            if action == "save":
                label = f"{slot.upper()} · записан" if saved else f"Сохранить {slot.upper()}"
            else:
                label = f"Взять {slot.upper()}"
            button(surf, br, label, self.mouse, primary=saved and action == "load", accent=(170, 150, 100))
            self.preset_rects.append((br, action, slot))

    def _draw_grid(self, surf, rects, clip_rect):
        surf.set_clip(clip_rect)
        for r, c in rects:
            if r.bottom < clip_rect.top or r.top > clip_rect.bottom:
                continue
            hot = r.collidepoint(self.mouse)
            CF.blit_card(surf, r, c, hot=hot)
            if c in self.game.run.deck:
                badge = pygame.Rect(r.x + 5, r.y + 4, 82, 23)
                T.frame(surf, badge, 245, accent=T.AMBER, corners=False)
                T.text(surf, "в колоде", badge.center, 13, T.TEXT, True, center=True)
            elif c.uid in self.game.run.new_cards:
                badge = pygame.Rect(r.right - 49, r.y + 4, 44, 21)
                T.frame(surf, badge, 242, accent=(255, 220, 120), fill=(105, 70, 25), corners=False)
                T.text(surf, "NEW", badge.center, 13, (255, 240, 190), True, center=True)
            progress = f" · {c.insight_misses}/{M.INSIGHT_PITY}" if c.growth_next() else ""
            T.text(surf, c.rarity_name + progress, (r.centerx, r.bottom + 10), 13,
                   M.CARD_RARITY_COLOR.get(c.rarity, T.TEXT_DIM), center=True)
            if c.growth_next() is not None:
                pct = c.insight_progress()
                bar = pygame.Rect(r.x + 4, r.bottom + 15, r.w - 8, 3)
                pygame.draw.rect(surf, (45, 38, 30), bar)
                pygame.draw.rect(surf, (255, 210, 120), (bar.x, bar.y, round(bar.w * pct), bar.h))
        surf.set_clip(None)

    def _draw_deck_groups(self, surf):
        surf.set_clip(self.content_d)
        if not self.deck_groups:
            T.text(surf, "В колоде нет карт", self.content_d.center, 14, T.TEXT_DIM, center=True)
        for r, cards, card in self.deck_groups:
            if r.bottom < self.content_d.top or r.top > self.content_d.bottom:
                continue
            hot = r.collidepoint(self.mouse)
            T.frame(surf, r, 242 if hot else 220, accent=T.AMBER if hot else (92, 74, 48),
                    fill=(40, 31, 22) if hot else (26, 22, 18), corners=False)
            col = M.CARD_RARITY_COLOR.get(card.rarity, T.TEXT_DIM)
            pygame.draw.rect(surf, col, (r.x + 2, r.y + 7, 3, r.h - 14))
            cx, cy = r.x + 24, r.centery
            pygame.draw.circle(surf, (18, 28, 44), (cx, cy), 13)
            pygame.draw.circle(surf, (120, 170, 220), (cx, cy), 13, 1)
            T.text(surf, str(card.cost), (cx, cy), 13, (228, 238, 252), True, center=True)
            tw = r.w - 78
            for k, line in enumerate(T.wrap(card.name, 14, tw, True)[:2]):
                T.text(surf, line, (r.x + 42, r.y + 5 + k * 16), 14, T.TEXT, True)
            T.text(surf, f"×{len(cards)}", (r.right - 10, r.centery), 15,
                   T.AMBER if len(cards) > 1 else T.TEXT, True, center=True)
            if card.growth_next() is not None:
                pct = card.insight_progress()
                bar = pygame.Rect(r.x + 42, r.bottom - 3, tw, 2)
                pygame.draw.rect(surf, (45, 38, 30), bar)
                pygame.draw.rect(surf, (255, 210, 120), (bar.x, bar.y, round(bar.w * pct), bar.h))
        surf.set_clip(None)

    def _draw_hover(self, surf):
        self.preview_tag_rects = []
        self.hover_big = None
        if self.reading is not None or self.presets_open:
            return
        for r, card in self.album_rects:
            if self.content_a.collidepoint(self.mouse) and r.collidepoint(self.mouse):
                self.preview_card = card
                self._draw_big(surf, card, r.center)
                return
        for r, cards, card in self.deck_groups:
            if self.content_d.collidepoint(self.mouse) and r.collidepoint(self.mouse):
                self.preview_card = card
                self._draw_deck_preview(surf, card, r)
                return

    def _draw_big(self, surf, card, center):
        big = pygame.Rect(0, 0, self.CARD_W, round(self.CARD_W * CF.FH / CF.FW))
        big.center = center
        # держим просмотр над альбомом, не закрывая колонку колоды
        big.clamp_ip(pygame.Rect(self.album_panel.left + 8, 8, self.album_panel.w - 16,
                                 T.SCREEN_H - 16))
        self.hover_big = (big, card)
        sh = pygame.Surface(big.size, pygame.SRCALPHA)
        pygame.draw.rect(sh, (0, 0, 0, 140), sh.get_rect(), border_radius=22)
        surf.blit(sh, big.move(8, 10))
        CF.blit_card(surf, big, card, hot=True)
        from .. import cardart
        if cardart.available():
            k = big.w / CF.FW
            for b, word, st in cardart.word_boxes(card):
                tag = M.tag_id(word)
                if st != "g" or tag not in card.tag_ids:
                    continue
                sr = pygame.Rect(round(big.x + b.x * k), round(big.y + b.y * k),
                                 max(1, round(b.w * k)), max(1, round(b.h * k)))
                self.preview_tag_rects.append((sr, tag))
                if sr.collidepoint(self.mouse):
                    pygame.draw.rect(surf, (255, 240, 180), sr.inflate(3, 3), 1, border_radius=4)

    def _draw_deck_preview(self, surf, card, row):
        w = min(320, self.album_panel.w - 40)
        big = pygame.Rect(0, 0, w, round(w * CF.FH / CF.FW))
        big.right = self.deck_panel.left - 14
        big.top = max(self.content_a.top, min(row.centery - big.h // 2, self.content_a.bottom - big.h))
        sh = pygame.Surface(big.size, pygame.SRCALPHA)
        pygame.draw.rect(sh, (0, 0, 0, 140), sh.get_rect(), border_radius=22)
        surf.blit(sh, big.move(8, 10))
        CF.blit_card(surf, big, card, hot=True)


class LoadoutScreen(AlbumScreen):
    """Совместимость: прежний вход в сборку открывает общий экран колоды и альбома."""



class CompactDeckScreen(DeckScreen):
    """Просмотр боевой колоды в режиме с карточными наградами."""

    def draw(self, surf):
        w, h = wide_layout(surf)
        backdrop(surf, 208, full=True)
        width = min(w - 48, 1200)
        panel = pygame.Rect((w - width) // 2, 102, width - 368, h - 182)
        preview = pygame.Rect(panel.right + 16, panel.y, 352, panel.h)
        T.heading(surf, self.title, (w // 2, 32), center=True)
        T.text(surf, "Shift — читать карту · колесо — прокрутка", (w // 2, 72), 16, T.TEXT_DIM, center=True)
        T.frame(surf, panel, 238)
        T.frame(surf, preview, 238)
        clip = pygame.Rect(panel.x + 18, panel.y + 16, panel.w - 36, panel.h - 127)
        self.max_scroll = max(0, len(self.cards) * 64 - clip.h)
        self.scroll = max(0, min(self.scroll, self.max_scroll))
        self.rects = [(pygame.Rect(clip.x, clip.y + i * 64 - self.scroll, clip.w, 60), card)
                      for i, card in enumerate(self.cards)]
        draw_deck_list(surf, self.rects, clip, self.mouse)
        self.scroll_track = T.scroll_track(surf, clip.move(10, 0), self.scroll, self.max_scroll)
        self.clip = clip
        card = self.card_under() or getattr(self, "preview", None) or next(iter(self.cards), None)
        if card:
            self.preview = card
            cw = min(preview.w - 32, round((preview.h - 96) * CF.FW / CF.FH))
            r = pygame.Rect(0, 0, cw, round(cw * CF.FH / CF.FW))
            r.center = preview.center
            CF.blit_card(surf, r, card)
            T.text(surf, card.rarity_name, (r.centerx, r.bottom + 24), 15,
                   M.CARD_RARITY_COLOR.get(card.rarity, T.TEXT), center=True)
        draw_deck_stats(surf, panel, self.game.run.deck_stats())
        self.back_rect.center = (w // 2, h - 40)
        button(surf, self.back_rect, "Назад · Esc", self.mouse)
        if getattr(self, "reading", None) is not None:
            self.reading.draw(surf, self.reading.mouse or self.mouse)

    def card_under(self):
        if getattr(self, "clip", None) and self.clip.collidepoint(self.mouse):
            return super().card_under()
        return None


def draw_deck_stats(surf, panel, stats):
    footer = panel.bottom - 101
    pygame.draw.line(surf, (75, 62, 45), (panel.x + 10, footer), (panel.right - 10, footer))
    T.text(surf, f"Стоимость · ср. {stats.get('average', 0):.1f}", (panel.x + 14, footer + 5), 13,
           T.TEXT_DIM)
    counts = []
    for cost in range(5):
        counts.append(stats["costs"].get(cost, 0))
    counts.append(sum(n for cost, n in stats["costs"].items() if cost >= 5))
    top = max(counts) or 1
    bx = panel.x + 14
    for cost, n in enumerate(counts):
        h = max(2, round(24 * n / top)) if n else 2
        r = pygame.Rect(bx + cost * 30, footer + 44 - h, 20, h)
        pygame.draw.rect(surf, (190, 150, 80) if n else (55, 46, 35), r)
        T.text(surf, str(cost) if cost < 5 else "5+", (r.centerx, footer + 57), 12, T.TEXT_DIM,
               center=True)
    warnings = stats.get("warnings") or []
    if warnings:
        line = "⚠ " + " · ".join(warnings[:2])
        color = (240, 150, 110)
    elif stats.get("top_tags"):
        line = "Теги: " + " · ".join(f"{name} {n}" for name, n in stats["top_tags"])
        color = T.TEXT_DIM
    else:
        line = "Добавьте карты в колоду"
        color = T.TEXT_DIM
    for k, ln in enumerate(T.wrap(line, 13, panel.w - 28)[:2]):
        T.text(surf, ln, (panel.x + 14, panel.bottom - 32 + k * 14), 13, color)


def draw_deck_stats_column(surf, panel, stats):
    """Статистика колоды в узкой колонке: средняя цена, кривая и предупреждения."""
    footer = panel.bottom - 96
    pygame.draw.line(surf, (75, 62, 45), (panel.x + 10, footer), (panel.right - 10, footer))
    types = stats.get("types", {})
    line = (f"Ср. {stats.get('average', 0):.1f} · Атаки {types.get('attack', 0)}"
            f" · Умения {types.get('skill', 0)} · Силы {types.get('power', 0)}")
    T.text(surf, line, (panel.x + 12, footer + 4), 12, T.TEXT_DIM)
    counts = [stats["costs"].get(cost, 0) for cost in range(5)]
    counts.append(sum(n for cost, n in stats["costs"].items() if cost >= 5))
    top = max(counts) or 1
    bx = panel.x + 12
    for cost, n in enumerate(counts):
        h = max(2, round(22 * n / top)) if n else 2
        r = pygame.Rect(bx + cost * 26, footer + 48 - h, 18, h)
        pygame.draw.rect(surf, (190, 150, 80) if n else (55, 46, 35), r)
        T.text(surf, str(cost) if cost < 5 else "5+", (r.centerx, footer + 50), 10, T.TEXT_DIM,
               center=True)
    warnings = stats.get("warnings") or []
    if warnings:
        line = "⚠ " + " · ".join(warnings[:2])
        color = (240, 150, 110)
    elif stats.get("top_tags"):
        line = "Теги: " + " · ".join(f"{name} {n}" for name, n in stats["top_tags"])
        color = T.TEXT_DIM
    else:
        line = "Добавьте карты в колоду"
        color = T.TEXT_DIM
    for k, ln in enumerate(T.wrap(line, 12, panel.w - 24)[:2]):
        T.text(surf, ln, (panel.x + 12, panel.bottom - 31 + k * 13), 12, color)


def draw_deck_list(surf, rects, clip_rect, mouse):
    surf.set_clip(clip_rect)
    for r, c in rects:
        if r.bottom < clip_rect.top or r.top > clip_rect.bottom:
            continue
        hot = r.collidepoint(mouse)
        T.frame(surf, r, 242 if hot else 220, accent=T.AMBER if hot else (92, 74, 48),
                fill=(40, 31, 22) if hot else (26, 22, 18), corners=False)
        thumb = pygame.Rect(r.x + 6, r.y + 4, 36, 54)
        CF.blit_card(surf, thumb, c)
        tx = r.x + 50
        tw = r.w - 62
        lines = T.wrap(c.name, 14, tw, True)[:2]
        for k, line in enumerate(lines):
            T.text(surf, line, (tx, r.y + 5 + k * 17), 14, T.TEXT, True)
        meta = f"{c.rarity_name} · {c.cost_label}"
        T.text(surf, meta, (tx, r.bottom - 19), 13,
               M.CARD_RARITY_COLOR.get(c.rarity, T.TEXT_DIM))
        if c.growth_next() is not None:
            pct = c.insight_progress()
            bar = pygame.Rect(tx, r.bottom - 6, tw, 2)
            pygame.draw.rect(surf, (45, 38, 30), bar)
            pygame.draw.rect(surf, (255, 210, 120), (bar.x, bar.y, round(bar.w * pct), bar.h))
    surf.set_clip(None)
