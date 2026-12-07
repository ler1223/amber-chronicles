import math
import pygame
from ui import audio, settings
from ui.stop_scene import has_layers, shop_layers
from ui import theme as T
from .. import blister_art as BA
from .. import map_style
from .. import gfx as G
from .. import model as M
from .. import skin as SK
from ..party import PartyRun
from .rendering import wide_layout, model_res, Bag, chapter_art, GOLD


NODE_COLORS = {"battle": (200, 85, 70), "elite": (230, 150, 40), "boss": (170, 70, 210), "camp": (80, 185, 105),
               "shop": (225, 200, 80), "altar": (150, 170, 255), "chest": (235, 190, 110),
               "workshop": (190, 160, 130), "tag_altar": (185, 145, 255), "fusion": (235, 120, 190)}
NODE_NAMES = {"battle": "Бой", "elite": "Элита", "boss": "Страж лестницы", "camp": "Костёр", "shop": "Торговец",
              "altar": "Алтарь", "chest": "Сундук", "workshop": "Мастерская", "tag_altar": "Алтарь тегов",
              "fusion": "Кузня слияния"}
NODE_GLYPH = {"altar": "thread", "chest": "event", "workshop": "anvil", "tag_altar": "thread", "fusion": "anvil"}


class MapScreen:
    """Этаж: ряды узлов слева направо, тропы, медальоны и подписи — как на карте похода."""

    gpu_ui = False                                     # много мелких точек травления — пока CPU-холст

    def __init__(self, game):
        self.game = game
        self.bag = Bag()
        self.mouse = (0, 0)
        self.clock = 0.0
        self.pos = {}
        self.shelf = []
        self.toast = None
        self.W = 0
        self.rad = {}
        self.relayout(T.SCREEN_W)

    def health_text(self):
        run = self.game.run
        return f"Здоровье · {run.hp}/{run.max_hp}"

    def draw_avatar(self, surf, board, x, y):
        img = self.game.hero_img()
        bob = int(2 * math.sin(self.clock * 3))
        surf.blit(img, (max(board.left + 5, x - img.get_width() // 2), y + 10 - img.get_height() + bob))

    def camp_hint(self):
        run = self.game.run
        extra = "или прозрение карты" if run.uses_blisters else "или удалить карту"
        if run.hp >= run.max_hp:
            return "Здоровье полное · " + extra.removeprefix("или ")
        heal = min(run.max_hp - run.hp, int(run.max_hp * 0.3))
        return f"Отдохнуть (+{heal} HP) {extra}"

    def relayout(self, w):
        if w == self.W:
            return
        self.W = w
        width = min(w - 48, 1712)
        self.board = pygame.Rect((w - width) // 2, 114, width, 478)
        fl = self.game.run.floor
        layers = max(n["layer"] for n in fl.nodes.values()) + 1
        x0, x1, y0, y1 = self.board.left + 72, self.board.right - 72, self.board.y + 38, self.board.bottom - 46
        self.pos = {n["id"]: (x0 + (x1 - x0) * n["layer"] / max(1, layers - 1),
                              y0 + (y1 - y0) * (n["idx"] + 0.5) / n["count"])
                    for n in fl.nodes.values()}

    def update(self, dt):
        self.clock += dt
        if self.toast:
            self.toast = (self.toast[0], self.toast[1] - dt)
            if self.toast[1] <= 0:
                self.toast = None

    def node_at(self, pos):
        for nid, p in self.pos.items():
            if math.dist(p, pos) <= max(28, self.rad.get(nid, 28) + 3):
                return nid
        return None

    def handle(self, ev):
        if self.bag.event(ev):
            return
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for rect, action in self.shelf:
                if rect.collidepoint(ev.pos):
                    action()
                    return
            nid = self.node_at(ev.pos)
            if nid and nid in self.game.run.floor.available():
                self.game.enter_node(nid)
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.game.open_pause()
            elif ev.key == pygame.K_d:
                self.game.show_deck()
            elif (ev.key == pygame.K_k and self.game.run.uses_blisters
                  and not getattr(self.game.run, "replace_mode", False)):
                self.game.open_deck_editor()
            elif ev.key == pygame.K_a:
                self.game.open_atlas()
            elif (ev.key == pygame.K_b and self.game.run.uses_blisters
                  and not getattr(self.game.run, "replace_mode", False)):
                self.game.open_blisters()
            elif (ev.key == pygame.K_p and self.game.run.has_unlock("seals")
                  and getattr(self.game.run, "seals", None)):
                self.game.open_seals()
            elif ev.key == pygame.K_m:
                self.toggle_res()
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                opts = sorted(self.game.run.floor.available(), key=lambda n: self.pos[n][1])
                i = ev.key - pygame.K_1
                if i < len(opts):
                    self.game.enter_node(opts[i])

    def draw(self, surf):
        from ui import map_art as MA
        self.relayout(wide_layout(surf)[0])
        w = self.W
        run = self.game.run
        fl = run.floor
        style = map_style.for_run(run)
        board = self.board
        sk = map_style.backdrop(surf, style, board)
        chapter = run.chapter_at()
        if chapter:
            _, info, floor = chapter
            title = f"{info['name']} · этаж {floor + 1} из {len(info['floors'])}"
            if run.floor_name:
                title += f" — {run.floor_name}"
        else:
            title = f"Подземелье · этаж {fl.depth}"
        T.frame(surf, pygame.Rect(board.x, 16, board.w, 80), 236, corners=False)
        T.heading(surf, title, (board.x + 20, 23))
        mode = "" if isinstance(run, PartyRun) else f"  ·  Веха {getattr(run, 'milestone', 1)}"
        sk.text(surf, "Выберите следующий узел" + mode, (board.x + 22, 68), 16, sk.p["text"])
        sk.text(surf, f"Золото · {run.gold}", (board.right - 20, 26), 20, GOLD, title=True, right=True)
        sk.text(surf, self.health_text(), (board.right - 20, 62), 16, sk.p["text"], right=True)
        avail = set(fl.available())
        if G.is_canvas(surf) and any(fl.nodes[nid]["type"] == "shop" for nid in avail):
            art = chapter_art(run, "shop")
            if art and has_layers(art):
                shop_layers(art, surf.native.get_size())
        visited = set(fl.path)
        rs = 1.0 if w < 1500 else 1.18
        rad = {nid: int((30 if n["type"] == "boss" else 25 if n["type"] == "elite" else 22) * rs)
               for nid, n in fl.nodes.items()}
        self.rad = rad
        self.node_bounds = {}
        if not fl.node:
            for nid in avail:
                MA.draw_trail(surf, (board.left + 28, board.centery), self.pos[nid], "open", self.clock,
                              12, rad[nid], palette=style.trail)
        for n in fl.nodes.values():
            for nxt in n["next"]:
                if n["id"] in visited and nxt in visited:
                    state = "done"
                elif n["id"] == fl.node and nxt in avail:
                    state = "open"
                else:
                    state = "future"
                MA.draw_trail(surf, self.pos[n["id"]], self.pos[nxt], state, self.clock, rad[n["id"]], rad[nxt],
                              palette=style.trail)
        hover = self.node_at(self.mouse)
        keys = {nid: i + 1 for i, nid in enumerate(sorted(avail, key=lambda n: self.pos[n][1]))}
        for n in fl.nodes.values():
            nid = n["id"]
            x, y = self.pos[nid]
            state = "here" if nid == fl.node else "open" if nid in avail else "done" if nid in visited else "future"
            col = NODE_COLORS[n["type"]]
            col = SK.mix(col, style.accent, .28)
            r = MA.draw_node(surf, (x, y), NODE_GLYPH.get(n["type"], n["type"]), col, state, self.clock,
                             palette=style.node, radius=rad[nid])
            if nid == hover and state != "future":
                pygame.draw.circle(surf, (255, 240, 200), (int(x), int(y)), r + 5, 2)
            label = n["fight"]["name"] if n.get("fight") and n["type"] != "battle" else NODE_NAMES[n["type"]]
            half_label = T.font(14, n["type"] == "boss").size(label)[0] // 2 + 22
            caption_x = min(board.right - half_label, max(board.left + half_label, x))
            MA.ribbon(surf, label, (caption_x, y + r + 5), col, n["type"] == "boss", dim=state == "future",
                      palette=style.ribbon)
            node_rect = pygame.Rect(x - r, y - r, 2 * r, 2 * r)
            ribbon_rect = pygame.Rect(caption_x - half_label, y + r + 5, 2 * half_label, 22)
            self.node_bounds[nid] = node_rect.union(ribbon_rect)
            if state == "open" and nid in keys:
                bx, by = int(x - r - 4), int(y - r - 4)
                pygame.draw.circle(surf, style.bottom, (bx, by), 11)
                pygame.draw.circle(surf, style.accent, (bx, by), 11, 2)
                T.text(surf, str(keys[nid]), (bx, by), 15, style.accent, True, center=True)
        if fl.node:
            x, y = self.pos[fl.node]
            x -= 34
        else:
            x, y = board.left + 27, board.centery
        self.draw_avatar(surf, board, x, y)
        self.draw_inventory(surf, sk)
        if hover and not self.bag.open:
            self.tip(surf, fl.nodes[hover])
        if self.toast:
            T.text(surf, self.toast[0], (w // 2, 640), 22, (255, 220, 140), True, center=True, shadow=True)
        self.bag.draw(surf, run)

    def toggle_res(self):
        """Переключить комплект моделей «Спуска»."""
        from ui import settings
        resolutions = (32, 64, 128)
        settings.SETTINGS["sprite_res"] = resolutions[(resolutions.index(model_res()) + 1) % len(resolutions)]
        if getattr(self.game, "save_settings", True):
            settings.save()
        r = model_res()
        self.toast = (f"Модели {r}×{r}", 2.0)

    def draw_inventory(self, surf, sk):
        run = self.game.run
        actions = [("Атлас · A", self.game.open_atlas)]
        if run.uses_blisters:
            if not getattr(run, "replace_mode", False):
                actions.append((f"Блистеры {len(run.blisters)} · B", self.game.open_blisters))
            actions.append(("Колода · D", self.game.show_deck))
        else:
            actions.append(("Колода · D", self.game.show_deck))
        actions.append((f"Сумка {len(run.relics)} · I", self.open_bag))
        if run.has_unlock("seals") and getattr(run, "seals", None):
            actions.append((f"Печати {len(run.seals)} · P", self.game.open_seals))
        width = min(self.board.w, 1128)
        panel = pygame.Rect((self.W - width) // 2, T.SCREEN_H - 118, width, 96)
        T.frame(surf, panel, 238, corners=False)
        T.text(surf, "Инвентарь", (panel.x + 16, panel.y + 10), 17, T.AMBER, True)
        bw = min(178, (width - 32 - 8 * (len(actions) - 1)) // len(actions))
        self.shelf = []
        for i, (label, action) in enumerate(actions):
            rect = pygame.Rect(panel.x + 16 + i * (bw + 8), panel.y + 38, bw, 42)
            map_style.button(surf, sk, rect, label, self.mouse)
            self.shelf.append((rect, action))

    def open_bag(self):
        self.bag.open = True

    def tip(self, surf, n):
        run = self.game.run
        edefs = run.data["enemies"]["enemies"]
        lines = [(NODE_NAMES[n["type"]], NODE_COLORS[n["type"]])]
        if n.get("fight"):
            f = n["fight"]
            lines.append((f["name"], T.TEXT))
            counts = {}
            for e in f["enemies"]:
                counts[edefs[e]["name"]] = counts.get(edefs[e]["name"], 0) + 1
            lines += [(f"{k} ×{v}" if v > 1 else k, T.TEXT_DIM) for k, v in counts.items()]
            lo, hi = run.gold_range(n["type"])
            if run.uses_blisters:
                trophy = (" · редкий блистер" if n["type"] == "elite" else
                          " · эпический блистер" if n["type"] == "boss" else "")
                lines.append((f"Награда: {lo}–{hi} золота{trophy}", GOLD))
            else:
                lines.append((f"Награда: карта из трёх, {lo}–{hi} золота", GOLD))
            if n["type"] == "boss":
                lines.append(("После — спуск на следующий этаж и отдых", (180, 230, 180)))
        elif n["type"] == "camp":
            lines.append((self.camp_hint(), T.TEXT_DIM))
        elif n["type"] == "shop":
            lines.append(("Блистеры, предметы, лечебное зелье" if run.uses_blisters
                          else "Карты, предметы, удаление карты, лечебное зелье", T.TEXT_DIM))
        elif n["type"] in ("chest", "altar"):
            lines.append(("Предмет на выбор: 1 из 3", T.TEXT_DIM))
        elif n["type"] == "workshop":
            lines.append(("Улучшить простое применение карты: 1 из 3", T.TEXT_DIM))
        elif n["type"] == "tag_altar":
            lines.append(("Наложить тег на карту: 1 из 3 карт, 1 из 3 тегов", T.TEXT_DIM))
        lines = [(line, col) for s, col in lines for line in T.wrap(s, 15, 320)]
        w = max(T.font(15, True).size(s)[0] for s, _ in lines) + 24
        anchor = self.node_bounds[n["id"]]
        box = T.tooltip_box(anchor, (w, len(lines) * 19 + 12), pygame.Rect(12, 108, self.W - 24, T.SCREEN_H - 120))
        T.frame(surf, box, 245)
        for i, (s, col) in enumerate(lines):
            T.text(surf, s, (box.x + 10, box.y + 6 + i * 19), 15, col, i == 0)
