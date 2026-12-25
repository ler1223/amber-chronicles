"""Рука карт «Спуска» с живым откликом (как в Balatro): веер, покачивание, плавный подъём и наклон к мыши, тень,
перетаскивание с креном от скорости, добор из колоды и полёт в сброс / к цели.

Карты — спрайты с пружинами: положение, угол и масштаб тянутся к целям (layout), скорость даёт инерцию.
Лицо карты рисуется один раз на состояние (кэш) и поворачивается/масштабируется каждый кадр.
"""
import math
from collections import OrderedDict

import pygame

from .cardface import title_style
from .graft_art import GraftMotion, decorate

SPRING = 210.0          # жёсткость пружины положения
DAMP = 20.0             # затухание
ASPRING = 260.0
ADAMP = 22.0
FLIP_T = 0.32           # переворот на 180° (ПКМ): время ровного разворота


def ease(t):
    """Плавный разгон и торможение без перелёта (кубическая)."""
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


class Sprite:
    def __init__(self, card, pos):
        self.card = card
        self.x, self.y = pos
        self.vx = self.vy = 0.0
        self.a, self.va = -18.0, 0.0
        self.s = 0.55
        self.tx, self.ty, self.ta, self.ts = self.x, self.y, 0.0, 1.0
        self.alpha = 255
        self.fly = None          # (куда, сколько осталось, всего, гаснуть ли)
        self.order = 0
        self.tilt = (0.0, 0.0)   # наклон для объёма рамки (слои сдвигаются по глубине), −1…1
        self.graft_motion = None
        self.age = 0.0           # сколько живёт в руке: только что взятая — рубашкой вверх
        self.back_only = False   # всегда рубашкой (полёт части в стопку)
        self.f = 0.0             # поворот переворота (0 — основное сверху, 180 — простое), отдельно от пружины
        self.f0 = self.ft = 0.0
        self.fp = 1.0            # ход переворота 0..1
        self.elastic = 0.0       # таймер упругого возврата в руку после отмены/промаха
        self.drawn_face = None    # размер слоя после декора и ширина, по которой его масштабируют

    def flip_bump(self):
        """Середина переворота: карта чуть приподнята и крупнее."""
        if self.fp >= 1.0:
            return 1.0, 0.0
        k = math.sin(math.pi * self.fp)
        return 1.0 + 0.08 * k, -16.0 * k


class HandView:
    def __init__(self, card_size, draw_pos, discard_pos):
        self.cw, self.ch = card_size
        self.group_by_owner = False
        self.draw_pos = draw_pos
        self.discard_pos = discard_pos
        self.sprites = {}        # uid карты -> спрайт в руке
        self.flying = []         # улетают: в сброс, к цели
        self.hover = None        # uid карты под мышью
        self.drag = None         # uid перетаскиваемой
        self.grab = (0, 0)
        self.lifted = None       # uid карты, поднятой над рукой (прицел стрелкой)
        self.target = None       # uid карты в руке под курсором — допустимая цель перетаскиваемой карты
        self.t = 0.0
        self.cache = OrderedDict()
        self.face = None         # функция: (карта, состояние) -> Surface лица
        self.flipped = set()     # uid карт, повёрнутых простым применением вверх (ПКМ)
        self.face_tilt = None    # функция: (карта, состояние, наклон) -> лицо с объёмом
        self.face_key = None     # функция: (карта) -> доп. ключ лица (например, стаки печатей Рощи)
        self.glow = None         # функция: (карта, состояние) -> светиться ли (условие выполнено, как в CZN)
        self.lead_glow = None    # функция: (карта, состояние) -> зелёное свечение (сработало «Наведение»)
        self.back = None         # рубашка героя — у карты, только что взятой из колоды
        self.mouse = (0, 0)
        self._shadow_cache = {}
        self._last_face = {}     # (uid, zoom) -> последнее готовое лицо (пока новое собирается)
        self._last_state = {}    # (uid, zoom) -> состояние, которому соответствует это лицо
        self._shown_key = {}     # (uid, zoom) -> ключ лица, запрошенный в этом кадре
        self._pending = []       # (карта, состояние, zoom, ключ) — новые лица, по одному за кадр
        self._pending_keys = set()
        self.face_epoch = 0
        self.zoom = 1.4          # увеличение карты под мышью
        self.sink = False        # цель выбирают на поле — рука уходит вниз, нижние клетки видны

    # ---------- состав руки ----------

    def sync(self, hand):
        uids = [c.uid for c in hand]
        self.flipped &= set(uids)                            # ушла из руки — вернётся прямой
        for uid in list(self.sprites):
            if uid not in uids:
                sp = self.sprites.pop(uid)
                sp.fly = (self.discard_pos, 0.32, 0.32, True)
                self.flying.append(sp)
        for i, c in enumerate(hand):
            if c.uid not in self.sprites:
                sp = Sprite(c, self.draw_pos)
                sp.order = i
                self.sprites[c.uid] = sp
            self.sprites[c.uid].card = c

    def flip(self, uid):
        """ПКМ: повернуть карту на 180° — сверху окажется простое применение (или снова основное)."""
        if uid in self.flipped:
            self.flipped.discard(uid)
        else:
            self.flipped.add(uid)
        sp = self.sprites.get(uid)
        if sp is not None:                                   # ровный разворот с разгоном и торможением
            sp.f0, sp.ft, sp.fp = sp.f, (180.0 if uid in self.flipped else 0.0), 0.0

    def mode(self, uid):
        return "alt" if uid in self.flipped else "main"

    def played(self, card, to_pos):
        """Карта сыграна: летит к цели и гаснет (а не в сброс)."""
        sp = self.sprites.pop(card.uid, None)
        if sp is not None:
            sp.fly = (to_pos, 0.26, 0.26, True)
            sp.ts = 0.55
            self.flying.append(sp)

    # ---------- раскладка ----------

    def layout(self, hand, area, mouse, *, effect_uid=None):
        """Цели спрайтов: веер по дуге; под мышью — выше, крупнее, прямее; соседи расступаются."""
        n = len(hand)
        if not n:
            return
        cx = area.centerx
        base = area.bottom - self.ch * 0.5 - 24            # в покое карта видна целиком, с простым внизу
        boundaries = {i for i in range(1, n) if self.group_by_owner and
                      hand[i].party_owner != hand[i - 1].party_owner}
        gap = 38
        gaps_width = len(boundaries) * gap
        step = min(self.cw * 0.86, (area.w - self.cw - gaps_width) / max(1, n - 1)) if n > 1 else 0
        offset = -gaps_width / 2
        mid = (n - 1) / 2
        hov = next((i for i, c in enumerate(hand) if c.uid == self.hover), None)
        for i, c in enumerate(hand):
            if i in boundaries:
                offset += gap
            sp = self.sprites.get(c.uid)
            if sp is None or c.uid == self.drag:
                continue
            if getattr(sp, "merge_hold", False):              # оружие ждёт конца слияния
                sp.tx, sp.ty, sp.ts = sp.x, sp.y, sp.s
                continue
            k = i - mid
            x = cx + k * step + offset
            if hov is not None and i != hov:                  # соседи расступаются
                x += 46 * (1 if i > hov else -1) * max(0.0, 1 - abs(i - hov) * 0.35)
            y = base + (k * k) * 2.2
            a = -k * 3.6
            s = 1.0
            sway = self.t * 1.4 + i * 0.9                     # покачивание, как дыхание
            y += math.sin(sway) * 2.2
            a += math.sin(sway * 0.8) * 1.1
            if self.sink and c.uid != self.hover:              # выбирают цель на поле: видны только верхушки
                y += self.ch * 0.6
                if c.uid == self.lifted:                       # выбранная — чуть выше остальных, ровно
                    y -= 26
                    a = 0.0
            elif c.uid == self.hover or c.uid == self.lifted:
                s = self.zoom
                y = area.bottom - self.ch * s * 0.5 - 14           # поднятая — целиком и крупно
                a = 0.0                                       # к мыши карта поворачивается в 3D (рисование)
            elif c.uid == self.target:
                s = 1.08
                y = base + (k * k) * 2.2 - 14
                a = 0.0
            sp.order = i + (100 if c.uid in (self.hover, self.lifted)
                            else 80 if c.uid == self.target else 0)
            if c.uid == effect_uid:
                y -= self.ch * 0.12
                sp.order = i + 150
            angle = math.radians(abs(a))
            half_w = s * (self.cw * math.cos(angle) + self.ch * math.sin(angle)) / 2
            half_h = s * (self.ch * math.cos(angle) + self.cw * math.sin(angle)) / 2
            x = max(area.left + half_w, min(x, area.right - half_w))
            if not self.sink:
                y = min(y, area.bottom - half_h)
            sp.tx, sp.ty, sp.ta, sp.ts = x, y, a, s

    def process_pending(self):
        """Одно новое лицо за кадр: после розыгрыша карты рука не собирает все лица разом."""
        if not self._pending:
            return
        card, st, zoom, key = self._pending.pop(0)
        self._pending_keys.discard(key)
        last_key = (card.uid, zoom)
        if self._shown_key.get(last_key) != key:         # состояние уже сменилось — это лицо не нужно
            self.cache.pop(key, None)                    # убрать и возможную заглушку старого лица
            return
        face = self.face(card, st, zoom)
        self.cache[key] = face
        self._last_face[last_key] = face
        self._last_state[last_key] = st
        if len(self.cache) > 120:
            self.cache.popitem(last=False)
        self.face_epoch += 1

    def update(self, dt, mouse):
        self.t += dt
        self.mouse = mouse
        for uid, sp in self.sprites.items():            # наклон: к мыши у карты под ней, от скорости — у взятой
            sp.age += dt
            sp.elastic = max(0.0, sp.elastic - dt)
            if uid == self.drag:
                goal = (max(-1.0, min(1.0, -sp.vx / 900)), max(-1.0, min(1.0, -sp.vy / 900)))
            elif uid in (self.hover, self.lifted, self.target):
                w, h = self.cw * sp.s / 2, self.ch * sp.s / 2
                goal = (max(-1.0, min(1.0, (mouse[0] - sp.x) / w)), max(-1.0, min(1.0, (mouse[1] - sp.y) / h)))
            else:
                goal = (0.0, 0.0)
            if uid in self.flipped:                       # повёрнута на 180 — наклон в другую сторону
                goal = (-goal[0], -goal[1])
            k = min(1.0, dt * 10)
            sp.tilt = (sp.tilt[0] + (goal[0] - sp.tilt[0]) * k, sp.tilt[1] + (goal[1] - sp.tilt[1]) * k)
        if self.drag in self.sprites:                         # тянется за мышью с инерцией и креном
            sp = self.sprites[self.drag]
            sp.tx, sp.ty = mouse[0] - self.grab[0], mouse[1] - self.grab[1]
            sp.ta = max(-20.0, min(20.0, -sp.vx * 0.035))
            sp.ts = 1.1
            sp.order = 200
        for sp in list(self.sprites.values()) + self.flying:
            if sp.fly:
                to, left, total, fade = sp.fly
                left -= dt
                sp.tx, sp.ty = to
                sp.ta = sp.a + 40 * dt * (1 if to[0] > sp.x else -1)
                if fade:
                    sp.alpha = int(255 * max(0.0, left / total))
                sp.fly = (to, left, total, fade)
            ax = SPRING * (sp.tx - sp.x) - DAMP * sp.vx
            ay = SPRING * (sp.ty - sp.y) - DAMP * sp.vy
            sp.vx += ax * dt
            sp.vy += ay * dt
            sp.x += sp.vx * dt
            sp.y += sp.vy * dt
            aa = ASPRING * (sp.ta - sp.a) - ADAMP * sp.va
            sp.va += aa * dt
            sp.a += sp.va * dt
            sp.s += (sp.ts - sp.s) * min(1.0, dt * 14)
            if sp.fp < 1.0:
                sp.fp = min(1.0, sp.fp + dt / FLIP_T)
                sp.f = sp.f0 + (sp.ft - sp.f0) * ease(sp.fp)
            else:
                sp.f = sp.ft
            if sp.card.graft_slots:
                if sp.graft_motion is None:
                    sp.graft_motion = GraftMotion()
                tx, ty = sp.tilt
                impulse = 11 * tx + 5 * ty - .013 * sp.vx - .008 * sp.vy - .035 * sp.va
                sp.graft_motion.update(dt, impulse)
            else:
                sp.graft_motion = None
        self.flying = [sp for sp in self.flying if sp.fly and sp.fly[1] > 0]

    # ---------- мышь ----------

    def rect_of(self, sp):
        w, h = self.cw * sp.s, self.ch * sp.s
        return pygame.Rect(int(sp.x - w / 2), int(sp.y - h / 2), int(w), int(h))

    def hit(self, mouse, exclude=None):
        """Карта под мышью — верхняя по порядку отрисовки."""
        best = None
        for uid, sp in self.sprites.items():
            if uid != exclude and self.rect_of(sp).collidepoint(mouse) and (best is None or sp.order >= best[1]):
                best = (uid, sp.order)
        return best[0] if best else None

    def start_drag(self, uid, mouse):
        sp = self.sprites.get(uid)
        if sp is None:
            return
        self.drag = uid
        self.grab = (mouse[0] - sp.x, mouse[1] - sp.y)

    def return_card(self, uid):
        """Отпущенная без цели или отменённая карта упруго возвращается в руку."""
        sp = self.sprites.get(uid)
        if sp is None:
            return
        if self.drag == uid:
            self.drag = None
        if self.target == uid:
            self.target = None
        if self.lifted == uid:
            self.lifted = None
        dx, dy = sp.tx - sp.x, sp.ty - sp.y
        dist = math.hypot(dx, dy)
        if dist > 2:
            sp.vx = max(-900.0, min(900.0, sp.vx + dx * 1.1))
            sp.vy = max(-900.0, min(900.0, sp.vy + dy * 1.1))
        sp.va += (1.0 if sp.x < sp.tx else -1.0) * min(180.0, 60.0 + dist * 0.25)
        sp.elastic = 0.36

    def top_of(self, uid):
        sp = self.sprites.get(uid)
        if sp is None:
            return None
        return (sp.x, sp.y - self.ch * sp.s * 0.5)

    # ---------- отрисовка ----------

    def draw(self, surf, state_of, skip=None, only=None, flying=True):
        """state_of(карта) -> ключ состояния лица (доступность, выбор) — лицо перерисовывается при смене.
        skip — не рисовать карту, only — нарисовать только её, flying — рисовать улетающие карты."""
        items = sorted(self.sprites.values(), key=lambda sp: sp.order) + (self.flying if flying else [])
        for sp in items:
            if only is not None and sp.card.uid != only:
                continue
            if skip is not None and sp.card.uid == skip:
                continue
            st = state_of(sp.card)
            zoom = self.zoom if sp.s > 1.15 else 1.0                       # лицо — под размер: в покое или крупно
            extra = self.face_key(sp.card) if self.face_key is not None else None
            key = (title_style(), sp.card.uid, sp.card.tier, sp.card.uses, sp.card.ready, sp.card.insight_misses,
                   sp.card.lvl, sp.card.spirit_rank, getattr(sp.card, "seal", None), st, zoom, sp.card.preview_key(),
                   extra)
            last_key = (sp.card.uid, zoom)
            self._shown_key[last_key] = key
            face = self.cache.get(key)
            tilted = self.face_tilt is not None and abs(sp.tilt[0]) + abs(sp.tilt[1]) > 0.05
            use_tilt = tilted                              # наклон следует за мышью сразу, без ожидания
            back = self.back is not None and (sp.back_only or (sp.age < 0.22 and not sp.fly))
            if back:                                                             # рубашкой
                face = self.back
            elif use_tilt:                                                      # объём: слои по наклону
                face = self.face_tilt(sp.card, st, sp.tilt, zoom)
            elif face is None:
                prev = self._last_face.get(last_key)
                prev_st = self._last_state.get(last_key)
                if prev is not None and (prev_st is None or prev_st[:2] != st[:2]):
                    # Доступность изменилась (кончилась энергия/ресурс) — показываем верное лицо сразу,
                    # не оставляя старое светлое до наведения или отложенной сборки.
                    face = self.face(sp.card, st, zoom)
                    self.cache[key] = face
                    self._last_face[last_key] = face
                    self._last_state[last_key] = st
                    if len(self.cache) > 120:
                        self.cache.popitem(last=False)
                elif prev is not None:                    # новое лицо соберём позже, кадр не ждём
                    face = prev
                    self.cache[key] = face              # ключ состояния уже есть; лицо заменим, когда соберём
                    if key not in self._pending_keys:
                        self._pending.append((sp.card, st, zoom, key))
                        self._pending_keys.add(key)
                else:
                    face = self.face(sp.card, st, zoom)
                    self.cache[key] = face
                    self._last_face[last_key] = face
                    self._last_state[last_key] = st
                    if len(self.cache) > 120:
                        self.cache.popitem(last=False)
            else:
                self.cache.move_to_end(key)
                if key not in self._pending_keys:
                    self._last_face[last_key] = face
                    self._last_state[last_key] = st
            face_width = face.get_width()
            if not back:
                active = sp.card.uid in (self.hover, self.lifted, self.drag)   # растения качаются только у карты в работе
                motion = sp.graft_motion.angles if active and sp.graft_motion else None
                face = decorate(face, sp.card, motion, tilt=sp.tilt if use_tilt else None,
                                time=sp.age if active else None)
            sp.drawn_face = face.get_size(), face_width
            glowing = self.glow is not None and self.glow(sp.card, st) and not sp.fly
            lead = self.lead_glow is not None and self.lead_glow(sp.card, st) and not sp.fly
            bump, dy = sp.flip_bump()
            s_ = sp.s * bump
            if sp.elastic > 0:
                k = 1.0 - sp.elastic / 0.36
                s_ *= 1.0 + 0.045 * math.exp(-4.5 * k) * math.sin(k * math.pi * 2.0)
            a = sp.a + sp.f
            x, y = sp.x, sp.y + dy
            lift = max(0.0, s_ - 1.0) * 6 + (1.0 if sp.card.uid == self.drag else 0.0) - dy * 0.05
            off = 6 + lift * 10
            focus_fx = getattr(self, "focus_fx", None)
            light = focus_fx(sp.card, active, lead, glowing) if focus_fx and not back and not sp.fly else None
            if focus_fx:
                from . import gfx as G
                canvas = G.is_canvas(surf)
                target = surf.native if canvas else surf
                unit = surf.S if canvas else 1
                tilt = sp.tilt if canvas and use_tilt else (0, 0)
                scale = s_ * self.cw / face_width
                img, shadow = self.project_card(face, a, scale * unit, tilt)
                center = surf.pt((x, y)) if canvas else (round(x), round(y))
                rect = img.get_rect(center=center)
                shadow.set_alpha(round(110 * sp.alpha / 255))
                target.blit(shadow, rect.move(round(off*.6*unit), round(off*unit)))
                if light:
                    self.draw_light(surf, face.get_size(), (x, y), a, scale, tilt, light, sp.alpha)
                target.blit(G._alpha_copy(img, sp.alpha), rect)
                continue
            if hasattr(surf, "blit_hd"):                    # окно в родном разрешении: сразу из лица
                sh = self.shadow_at(s_, int(110 * sp.alpha / 255))
                surf.blit(sh, (x + off * 0.6 - sh.get_width() / 2,
                               y + off - sh.get_height() / 2))       # логические координаты, как у карты
                if lead:
                    pulse = 0.5 + 0.5 * math.sin(self.t * 3.2 + sp.order)
                    surf.blit_hd(self.halo((130, 255, 160)), (x, y), a, s_,
                                 alpha=int((185 + 70 * pulse) * sp.alpha / 255))
                elif glowing:
                    pulse = 0.5 + 0.5 * math.sin(self.t * 3.2 + sp.order)
                    surf.blit_hd(self.halo(), (x, y), a, s_, alpha=int((185 + 70 * pulse) * sp.alpha / 255))
                if use_tilt and hasattr(surf, "blit_card3d"):         # карта поворачивается вся, в 3D
                    surf.blit_card3d(face, (x, y), a, s_ * self.cw / face_width, sp.tilt, alpha=sp.alpha)
                else:
                    surf.blit_hd(face, (x, y), a, s_ * self.cw / face_width, alpha=sp.alpha)
                continue
            img = pygame.transform.rotozoom(face, a, s_ * self.cw / face_width)
            if sp.alpha < 255:
                img.set_alpha(sp.alpha)
            sh = pygame.transform.rotozoom(self.shadow(), a, s_)   # тень: дальше, когда карта поднята
            sh.set_alpha(int(110 * sp.alpha / 255))
            surf.blit(sh, (x - sh.get_width() / 2 + off * 0.6, y - sh.get_height() / 2 + off))
            surf.blit(img, (x - img.get_width() / 2, y - img.get_height() / 2))
            if lead:
                pygame.draw.rect(surf, (130, 255, 160),
                                 img.get_rect(center=(x, y)).inflate(6, 6), 3, border_radius=10)

    def project_card(self, face, angle, scale, tilt):
        """На больших экранах сглаживаем поворот за один проход в разрешении окна."""
        from . import gfx as G
        tx, ty = (round(t*10)/10 for t in tilt)
        angle = round(angle*2)/2
        scale = max(.001, round(scale, 3))
        key = (id(face), angle, scale, tx, ty)
        cached = self._shadow_cache.get(key)
        if cached and cached[0] is face:
            return cached[1:]
        large = face.get_width() * scale >= 310
        if large:
            if tx or ty:
                flat, _ = G.warp_card(face, (0, 0), 0, 1, tx, ty)
            else:
                flat = face
            img = pygame.transform.rotozoom(flat, angle, scale)
            size = img.get_size()
        elif tx or ty or angle:
            if tx or ty:
                high, _ = G.warp_card(face, (0, 0), angle, scale*2, tx, ty)
            else:
                high = pygame.transform.rotozoom(face, angle, scale*2)
            size = tuple(max(1, round(d/2)) for d in high.get_size())
            img = pygame.transform.smoothscale(high, size)
        else:
            size = tuple(max(1, round(d*scale)) for d in face.get_size())
            img = pygame.transform.smoothscale(face, size)
        divisor = 6 if large else 2
        small = pygame.transform.smoothscale(img, tuple(max(1, d//divisor) for d in size))
        small.fill((0, 0, 0), special_flags=pygame.BLEND_RGB_MULT)
        shadow = pygame.transform.smoothscale(pygame.transform.box_blur(small, 1), size)
        if len(self._shadow_cache) >= 24:
            self._shadow_cache.pop(next(iter(self._shadow_cache)))
        self._shadow_cache[key] = (face, img, shadow)
        return img, shadow

    def draw_light(self, surf, size, center, angle, scale, tilt, color, alpha):
        from . import gfx as G
        # Проецируем углы самого лица. Поворот прямоугольника с полями
        # изменил бы фокусное расстояние и сместил свет при наклоне.
        corners = G.card_points(surf, size, center, angle, scale, tilt,
                                ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)))
        origin = pygame.Vector2(min(p.x for p in corners)-32, min(p.y for p in corners)-32)
        points = [(p-origin)/4 for p in corners]
        w, h = (math.ceil(max(p[i] for p in points))+8 for i in (0, 1))
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        mask.fill((*color, 0))
        pygame.draw.polygon(mask, (*color, 255), points)
        pygame.draw.lines(mask, (*color, 255), True, points, 3)
        blur = pygame.transform.box_blur(pygame.transform.box_blur(mask, 3), 3)
        unit = surf.S if G.is_canvas(surf) else 1
        glow = pygame.transform.smoothscale(blur, (round(w*4*unit), round(h*4*unit)))
        glow.set_alpha(round((215 + 35 * math.sin(self.t * 4)) * alpha / 255))
        if G.is_canvas(surf):
            surf.native.blit(glow, surf.pt(origin))
        else:
            surf.blit(glow, (round(origin.x), round(origin.y)))

    def halo(self, color=(255, 206, 100)):
        """Ореол карты: мягкое свечение, гаснущее наружу (размер — карта + поля)."""
        key = ("halo", color)
        s = self.cache.get(key)
        if s is None:
            m = 34
            s = pygame.Surface((self.cw + 2 * m, self.ch + 2 * m), pygame.SRCALPHA)
            for k in range(m, 0, -1):
                a = int(235 * (1 - k / m) ** 1.3)
                r = pygame.Rect(m - k, m - k, self.cw + 2 * k, self.ch + 2 * k)
                pygame.draw.rect(s, (*color, a), r, 2, border_radius=12 + k)
            edge = tuple(min(255, c + 45) for c in color)
            pygame.draw.rect(s, (*edge, 255), pygame.Rect(m - 3, m - 3, self.cw + 6, self.ch + 6), 3,
                             border_radius=13)
            self.cache[key] = s
        return s

    def shadow(self):
        s = self.cache.get("shadow")
        if s is None:
            s = pygame.Surface((self.cw, self.ch), pygame.SRCALPHA)
            pygame.draw.rect(s, (0, 0, 0, 255), s.get_rect(), border_radius=10)
            self.cache["shadow"] = s
        return s

    def shadow_at(self, s, alpha):
        """Тень под картой: без поворота и лишних копий — готовая картинка нужного размера."""
        key = (round(s * 20), max(0, min(255, int(alpha))) // 8 * 8)
        img = self._shadow_cache.get(key)
        if img is None:
            base = self.shadow()
            img = pygame.transform.smoothscale(base, (max(1, round(self.cw * s)), max(1, round(self.ch * s))))
            img.set_alpha(key[1])
            if len(self._shadow_cache) > 32:
                self._shadow_cache.clear()
            self._shadow_cache[key] = img
        return img


def arrow(surf, a, b, color, t=0.0):
    """Стрелка прицела от карты к цели: изогнутая цепочка шевронов, бегущих к цели, и наконечник."""
    ax, ay = a
    bx, by = b
    cx, cy = (ax + bx) / 2, min(ay, by) - abs(bx - ax) * 0.25 - 60
    pts = []
    n = 22
    for i in range(n + 1):
        u = i / n
        x = (1 - u) ** 2 * ax + 2 * (1 - u) * u * cx + u * u * bx
        y = (1 - u) ** 2 * ay + 2 * (1 - u) * u * cy + u * u * by
        pts.append((x, y))
    phase = (t * 3) % 1.0
    for i in range(1, n):
        u = i / n
        if (u * 6 - phase) % 1.0 > 0.55:
            continue
        r = 3 + 4 * u
        pygame.draw.circle(surf, (20, 14, 8), pts[i], r + 2)
        pygame.draw.circle(surf, color, pts[i], r)
    dx, dy = pts[-1][0] - pts[-3][0], pts[-1][1] - pts[-3][1]
    d = math.hypot(dx, dy) or 1
    dx, dy = dx / d, dy / d
    tip = pts[-1]
    left = (tip[0] - dx * 22 - dy * 13, tip[1] - dy * 22 + dx * 13)
    right = (tip[0] - dx * 22 + dy * 13, tip[1] - dy * 22 - dx * 13)
    pygame.draw.polygon(surf, (20, 14, 8), [(tip[0] + dx * 3, tip[1] + dy * 3), left, right])
    pygame.draw.polygon(surf, color, [tip, left, right])
