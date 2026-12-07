"""Карта бесконечного режима: горизонтальный свиток, глава меняется после босса."""
import math

import pygame

from ui import theme as T
from .. import map_style
from .. import skin as SK
from .map import MapScreen, NODE_COLORS, NODE_GLYPH, NODE_NAMES
from .rendering import wide_layout, GOLD


class EndlessMapScreen(MapScreen):
    """Одна бесконечная карта: узлы идут вправо, камера держит текущий узел на месте.

    Глава (фон) меняется на шве после босса, а не на каждом узле. Шов и фон
    двигаются вместе с картой, поэтому прогресс читается по уезжающим этажам.
    """

    COL = 156
    GAP = 64
    LANE = 118
    ANCHOR = 190
    CHAPTERS = (map_style.SWAMP, map_style.FORGE, map_style.CRYPT,
                map_style.PASS, map_style.STEPPE)

    def __init__(self, game):
        super().__init__(game)
        self.cam = self._world_x(self._current_layer()) - (self.ANCHOR - 50)
        self.target_cam = self.cam
        self.world = {}
        self._layout_count = 0
        self._shade = None
        self._shade_size = None

    def health_text(self):
        run = self.game.run
        return f"Здоровье · {run.hp}/{run.max_hp}"

    def _current_layer(self):
        fl = self.game.run.floor
        return fl.nodes[fl.node]["layer"] if fl and fl.node else 0

    def _chapter_style(self, cycle):
        return self.CHAPTERS[cycle % len(self.CHAPTERS)]

    def _world_x(self, layer):
        return layer * self.COL + (layer // 7) * self.GAP

    def _seam_world(self, cycle):
        if cycle <= 0:
            return self._world_x(0) - (self.COL + self.GAP) / 2
        return (self._world_x(cycle * 7 - 1) + self._world_x(cycle * 7)) / 2

    def _cycle_start(self, cycle):
        return 0 if cycle <= 0 else self._seam_world(cycle)

    def _cycle_end(self, cycle):
        return self._seam_world(cycle + 1)

    def relayout(self, w):
        if w == self.W:
            return
        self.W = w
        width = min(w - 48, 1712)
        self.board = pygame.Rect((w - width) // 2, 104, width, 566)
        self._shade = None
        self._shade_size = None
        self._layout_nodes()

    def _layout_nodes(self):
        fl = self.game.run.floor
        if fl is None:
            self.world = {}
            return
        b = self.board
        self.world = {}
        for n in fl.nodes.values():
            lane = n["idx"] - (n["count"] - 1) / 2
            self.world[n["id"]] = (self._world_x(n["layer"]), b.centery + lane * self.LANE)
        self._layout_count = len(fl.nodes)

    def _screen(self, nid):
        b = self.board
        x, y = self.world.get(nid, (0, b.centery))
        return b.left + 50 + x - self.cam, y

    def update(self, dt):
        super().update(dt)
        fl = self.game.run.floor if self.game.run else None
        if fl is not None and len(fl.nodes) != self._layout_count:
            self._layout_nodes()
        target = self._world_x(self._current_layer()) - (self.ANCHOR - 50)
        self.target_cam = target
        self.cam += (self.target_cam - self.cam) * min(1.0, dt * 10.0)

    def node_at(self, pos):
        for nid, p in self.pos.items():
            if math.dist(p, pos) <= max(28, self.rad.get(nid, 28) + 3):
                return nid
        return None

    def _tile(self, style):
        return map_style.scroll_art(style, self.board.h)

    def _blit_tiles(self, surf, style, scroll_x):
        b = self.board
        tile = self._tile(style)
        tw = tile.get_width()
        phase = (scroll_x - b.left) % max(1, tw)
        x = b.left - phase
        while x < b.right:
            surf.blit(tile, (x, b.top))
            x += tw

    def _draw_backdrop(self, surf):
        b = self.board
        layer = self._current_layer()
        cycle = layer // 7
        origin = b.left + 50
        scroll_x = origin - self.cam
        surf.set_clip(b)
        self._blit_tiles(surf, self._chapter_style(cycle), scroll_x)
        for cyc in range(max(0, cycle - 2), cycle + 3):
            if cyc == cycle:
                continue
            seg_l = origin + self._cycle_start(cyc) - self.cam
            seg_r = origin + self._cycle_end(cyc) - self.cam
            left, right = max(b.left, seg_l), min(b.right, seg_r)
            if left >= right:
                continue
            surf.set_clip(pygame.Rect(left, b.top, right - left, b.h))
            self._blit_tiles(surf, self._chapter_style(cyc), scroll_x)
        surf.set_clip(b)
        if self._shade is None or self._shade_size != b.size:
            self._shade = pygame.Surface(b.size, pygame.SRCALPHA)
            self._shade.fill((8, 10, 14, 112))
            self._shade_size = b.size
        surf.blit(self._shade, b.topleft)
        surf.set_clip(None)
        pygame.draw.rect(surf, (74, 61, 48), b, 2, border_radius=4)
        pygame.draw.rect(surf, (24, 20, 18), b.inflate(-8, -8), 1, border_radius=3)

    def _draw_seams(self, surf):
        b = self.board
        layer = self._current_layer()
        cycle = layer // 7
        origin = b.left + 50
        for cyc in range(max(1, cycle - 1), cycle + 2):
            x = origin + self._seam_world(cyc) - self.cam
            if x < b.left - 8 or x > b.right + 8:
                continue
            pygame.draw.line(surf, (16, 12, 10), (x - 2, b.top), (x - 2, b.bottom), 4)
            pygame.draw.line(surf, (218, 170, 92), (x, b.top), (x, b.bottom), 2)
            pygame.draw.line(surf, (255, 228, 166), (x + 2, b.top), (x + 2, b.bottom), 1)
            for y in range(b.top + 22, b.bottom, 58):
                pygame.draw.line(surf, (218, 170, 92), (x - 7, y), (x + 7, y + 4), 1)
            T.text(surf, f"Этаж {cyc + 1}", (x + 8, b.top + 6), 14, (255, 220, 160), True)

    def draw(self, surf):
        from ui import map_art as MA

        self.relayout(wide_layout(surf)[0])
        self._layout_nodes()
        w = self.W
        run = self.game.run
        fl = run.floor
        b = self.board
        layer = self._current_layer()
        cycle = layer // 7 + 1
        step = layer % 7 + 1 if fl.node else 1
        style = self._chapter_style(layer // 7)
        sk = SK.Skin("elf", "grove") if style.skin == "elf" else SK.use(style.skin)

        self._draw_backdrop(surf)
        self._draw_seams(surf)

        title = f"{'Замена' if getattr(run, 'replace_mode', False) else 'Бездна'} · этаж {cycle}"
        T.frame(surf, pygame.Rect(b.x, 16, b.w, 76), 236, corners=False)
        T.heading(surf, title, (b.x + 20, 20))
        diff = int(round(run.endless_difficulty() * 100))
        stats = run.stats
        stat_line = (f" · ATK {stats.atk} · DEF {stats.dfn} · ур. {stats.level}" if stats else "")
        deck_line = f" · колода {len(run.deck)}" if getattr(run, "replace_mode", False) else ""
        sk.text(surf, f"Узел {step} из 7 · сложность {diff}% · до стража {max(0, 7 - step)}{stat_line}{deck_line}",
                (b.x + 22, 62), 16, sk.p["text"])
        bar = pygame.Rect(b.x + 22, 84, b.w - 44, 5)
        pygame.draw.rect(surf, (32, 26, 24), bar, border_radius=3)
        fill = max(0.0, min(1.0, (run.endless_difficulty() - 1.0) / 9.0))
        if fill:
            col = (105, 200, 120) if fill < .45 else (235, 190, 90) if fill < .75 else (220, 95, 70)
            pygame.draw.rect(surf, col, pygame.Rect(bar.x, bar.y, max(2, round(bar.w * fill)), bar.h),
                             border_radius=3)
        sk.text(surf, f"Золото · {run.gold}", (b.right - 20, 24), 20, GOLD, title=True, right=True)
        sk.text(surf, self.health_text(), (b.right - 20, 60), 16, sk.p["text"], right=True)

        self.pos = {}
        self.rad = {}
        visible = []
        for n in fl.nodes.values():
            x, y = self._screen(n["id"])
            if b.left - 120 < x < b.right + 120 and b.top - 20 < y < b.bottom + 20:
                self.pos[n["id"]] = (x, y)
                r = int(30 if n["type"] == "boss" else 25 if n["type"] == "elite" else 22)
                self.rad[n["id"]] = r
                visible.append(n)

        avail = set(fl.available())
        visited = set(fl.path)
        self.node_bounds = {}
        surf.set_clip(b)
        for n in visible:
            for nxt in n["next"]:
                if nxt not in self.pos:
                    continue
                if n["id"] in visited and nxt in visited:
                    state = "done"
                elif n["id"] == fl.node and nxt in avail:
                    state = "open"
                else:
                    state = "future"
                MA.draw_trail(surf, self.pos[n["id"]], self.pos[nxt], state, self.clock,
                              self.rad[n["id"]], self.rad[nxt], palette=style.trail)

        hover = self.node_at(self.mouse)
        keys = {nid: i + 1 for i, nid in enumerate(sorted(avail, key=lambda n: self.pos[n][1]))}
        for n in visible:
            nid = n["id"]
            x, y = self.pos[nid]
            state = "here" if nid == fl.node else "open" if nid in avail else "done" if nid in visited else "future"
            col = NODE_COLORS[n["type"]]
            r = MA.draw_node(surf, (x, y), NODE_GLYPH.get(n["type"], n["type"]), col, state, self.clock,
                             palette=style.node, radius=self.rad[nid])
            if nid == hover and state != "future":
                pygame.draw.circle(surf, (255, 240, 200), (int(x), int(y)), r + 5, 2)
            label = n["fight"]["name"] if n.get("fight") and n["type"] != "battle" else NODE_NAMES[n["type"]]
            half_label = T.font(14, n["type"] == "boss").size(label)[0] // 2 + 22
            caption_x = min(b.right - half_label, max(b.left + half_label, x))
            caption_y = min(b.bottom - 20, y + r + 5)
            MA.ribbon(surf, label, (caption_x, caption_y), col, n["type"] == "boss", dim=state == "future",
                      palette=style.ribbon)
            node_rect = pygame.Rect(int(x - r), int(y - r), 2 * r, 2 * r)
            ribbon_rect = pygame.Rect(caption_x - half_label, caption_y, 2 * half_label, 22)
            self.node_bounds[nid] = node_rect.union(ribbon_rect)
            if state == "open" and nid in keys:
                bx, by = int(x - r - 4), int(y - r - 4)
                pygame.draw.circle(surf, style.bottom, (bx, by), 11)
                pygame.draw.circle(surf, style.accent, (bx, by), 11, 2)
                T.text(surf, str(keys[nid]), (bx, by), 15, style.accent, True, center=True)
        if fl.node and fl.node in self.pos:
            x, y = self.pos[fl.node]
            x -= 34
        else:
            x, y = b.left + 27, b.centery
        self.draw_avatar(surf, b, x, y)
        surf.set_clip(None)

        self.draw_inventory(surf, sk)
        if hover and not self.bag.open:
            self.tip(surf, fl.nodes[hover])
        if self.toast:
            T.text(surf, self.toast[0], (w // 2, b.bottom - 18), 22, (255, 220, 140), True,
                   center=True, shadow=True)
        self.bag.draw(surf, run)

    def tip(self, surf, n):
        run = self.game.run
        edefs = run.data["enemies"]["enemies"]
        lines = [("Страж бездны" if n["type"] == "boss" else NODE_NAMES[n["type"]],
                  NODE_COLORS[n["type"]])]
        if n.get("fight"):
            f = n["fight"]
            lines.append((f["name"], T.TEXT))
            counts = {}
            for e in f["enemies"]:
                counts[edefs[e]["name"]] = counts.get(edefs[e]["name"], 0) + 1
            lines += [(f"{k} ×{v}" if v > 1 else k, T.TEXT_DIM) for k, v in counts.items()]
            lo, hi = run.gold_range(n["type"])
            trophy = (" · редкий блистер" if n["type"] == "elite" else
                      " · эпический блистер" if n["type"] == "boss" else "")
            lines.append((f"Награда: {lo}–{hi} золота{trophy}", GOLD))
            if n["type"] == "boss":
                lines.append(("После — следующий этаж и отдых", (180, 230, 180)))
        elif n["type"] == "camp":
            lines.append((self.camp_hint(), T.TEXT_DIM))
        elif n["type"] == "shop":
            lines.append(("Блистеры, предметы, лечебное зелье", T.TEXT_DIM))
        elif n["type"] in ("chest", "altar"):
            lines.append(("Предмет на выбор: 1 из 3", T.TEXT_DIM))
        elif n["type"] == "workshop":
            lines.append(("Улучшить простое применение карты: 1 из 3", T.TEXT_DIM))
        elif n["type"] == "tag_altar":
            lines.append(("Наложить тег на карту: 1 из 3 карт, 1 из 3 тегов", T.TEXT_DIM))
        elif n["type"] == "fusion":
            lines.append(("Слить две карты в гибрид: 2 слияния за визит", T.TEXT_DIM))
        lines = [(line, col) for s, col in lines for line in T.wrap(s, 15, 320)]
        w = max(T.font(15, True).size(s)[0] for s, _ in lines) + 24
        anchor = self.node_bounds[n["id"]]
        box = T.tooltip_box(anchor, (w, len(lines) * 19 + 12),
                            pygame.Rect(12, 100, self.W - 24, T.SCREEN_H - 112))
        T.frame(surf, box, 245)
        for i, (s, col) in enumerate(lines):
            T.text(surf, s, (box.x + 10, box.y + 6 + i * 19), 15, col, i == 0)
