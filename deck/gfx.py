"""Вывод «Спуска» в родном разрешении экрана.

Сцены рисуют в логических координатах 1280×800, как и раньше, но на «холст» (Canvas) — он не хранит пиксели
сам, а пересчитывает всё в настоящее окно: координаты ×S со сдвигом (поле по центру), текст рисуется заново
шрифтом ×S (не растягивается), панели темы и примитивы pygame.draw — тоже в полном разрешении, карты — из
своего лица высокого разрешения. Поле боя с пиксельными фигурками рисуется в обычный логический кадр и
растягивается целиком (пиксель-арт от этого не портится).

Использование: with native(canvas): scene.draw(canvas) — на время кадра подменяются pygame.draw.*, T.text,
T.frame (для чужих, обычных поверхностей всё работает как было). Мышь — to_logical(pos).
"""
import contextlib
import math
from collections import OrderedDict

import pygame

from ui import theme as T

LW, LH = 1280, 800
_rot = OrderedDict()
_alpha = OrderedDict()                 # готовые копии с прозрачностью: (id картинки, альфа) → копия


class Canvas(pygame.Surface):
    """Логический холст 1280×800 поверх настоящего окна native: S — масштаб, (ox, oy) — сдвиг."""

    BUDGET = 3                         # сглаженных перерисовок карт за кадр (остальные — дёшево, до остановки)

    def __init__(self, native):
        super().__init__((1, 1), pygame.SRCALPHA)
        self.native = native
        self.LW, self.LH = LW, LH
        w, h = native.get_size()
        self.S = min(w / self.LW, h / self.LH)
        self.ox = (w - self.LW * self.S) / 2
        self.oy = (h - self.LH * self.S) / 2
        self._sync_identity()
        self.pixel = False             # мир с пиксельными фигурками: всё увеличивать ближайшими пикселями
        self._turns = 0                # дорогие повороты карт за кадр (blit_hd)
        self._seen, self._seen_new = set(), set()
        self._px = {}                  # готовые увеличения: (id картинки, размер) → (картинка, увеличенная)

    def set_layout(self, lw, lh):
        """Сменить логическую ширину сцены (широкий экран) и заново вписать её в окно."""
        self.LW, self.LH = max(1, int(lw)), max(1, int(lh))
        w, h = self.native.get_size()
        self.S = min(w / self.LW, h / self.LH)
        self.ox = (w - self.LW * self.S) / 2
        self.oy = (h - self.LH * self.S) / 2
        self._sync_identity()

    def _sync_identity(self):
        """Холст совпадает с окном пиксель в пиксель: можно рисовать напрямую, без пересчёта координат."""
        self.identity = abs(self.S - 1.0) < 1e-6 and abs(self.ox) < 1e-6 and abs(self.oy) < 1e-6

    def reset_layout(self):
        self.set_layout(LW, LH)

    # --- пересчёт ---
    def pt(self, p):
        return (self.ox + p[0] * self.S, self.oy + p[1] * self.S)

    def rect(self, r):
        r = pygame.Rect(r)
        x, y = self.pt(r.topleft)
        return pygame.Rect(round(x), round(y), max(1, round(r.w * self.S)), max(1, round(r.h * self.S)))

    def n(self, v):
        return v * self.S

    def w(self, v):
        return 0 if not v else max(1, round(v * self.S))

    def content(self):
        return self.rect((0, 0, self.LW, self.LH))

    # --- поверхность ---
    def get_size(self):
        return (self.LW, self.LH)

    def get_width(self):
        return self.LW

    def get_height(self):
        return self.LH

    def get_rect(self, **kw):
        return pygame.Rect(0, 0, self.LW, self.LH)

    def blit_world(self, src):
        """Кадр поля 1280×800 — растянуть целиком (быстро; пиксель-арт остаётся пиксельным)."""
        r = self.content()
        self.native.blit(pygame.transform.scale(src, r.size), r.topleft)

    def blit(self, src, dest, area=None, special_flags=0):
        if area is not None:
            src = src.subsurface(area)
        pos = dest.topleft if isinstance(dest, pygame.Rect) else dest
        if self.identity:                             # холст = окно: без масштаба и пересчёта
            return self.native.blit(src, (round(pos[0]), round(pos[1])), special_flags=special_flags)
        w, h = src.get_size()
        tw, th = max(1, round(w * self.S)), max(1, round(h * self.S))
        if self.pixel:                                # мир: пиксель-арт ×S ближайшими, повторы — из кэша
            key = (id(src), tw, th)
            hit = self._px.get(key)
            if hit is None or hit[0] is not src:
                img = src if (tw, th) == (w, h) else pygame.transform.scale(src, (tw, th))
                self._seen_new.add(key)
                if key in self._seen:                   # встречается кадр за кадром — запомнить; разовые
                    if len(self._px) > 1500:            # (дыхание фигурки) кэш не забивают
                        self._px.clear()
                    self._px[key] = (src, img)
                hit = (src, img)
            x, y = self.pt(pos)
            return self.native.blit(hit[1], (round(x), round(y)), special_flags=special_flags)
        if (tw, th) == (w, h):                        # уже в нужном размере — без ресемплинга
            img = src.convert_alpha() if src.get_bitsize() != 32 else src
        elif max(w, h) <= 96:                         # пиксельные значки — без размытия
            img = pygame.transform.scale(src, (tw, th))
        else:
            img = pygame.transform.smoothscale(
                src.convert_alpha() if src.get_bitsize() != 32 else src, (tw, th))
        x, y = self.pt(pos)
        return self.native.blit(img, (round(x), round(y)), special_flags=special_flags)

    def blit_card3d(self, img, center, angle=0.0, scale=1.0, tilt=(0.0, 0.0), alpha=255):
        """Карта, повёрнутая в 3D (как настоящая): tilt (x, y) −1…1 — край под мышью уходит вглубь, с перспективой
        и светом; angle — ещё и поворот в плоскости. Рисуется прямо в родное разрешение."""
        tx, ty = tilt
        if abs(tx) + abs(ty) < 0.02:
            return self.blit_hd(img, center, angle, scale, alpha)
        q = 10                                               # шаг наклона в кэше — 1/10 (≈2.4°)
        key = (id(img), round(tx * q), round(ty * q), round(angle * 2), round(scale * self.S, 3))
        hit = _warps.get(key)
        if hit is not None and hit[0] is img:
            _warps.move_to_end(key)
            out = hit[1]
        else:
            out, _ = warp_card(img, (0, 0), key[3] / 2, key[4], key[1] / q, key[2] / q)
            _warps[key] = (img, out)
            if len(_warps) > 120:
                _warps.popitem(last=False)
        if out is None:
            return None
        x, y = self.pt(center)
        pos = (round(x - out.get_width() / 2), round(y - out.get_height() / 2))
        out = _alpha_copy(out, alpha)
        self.native.blit(out, pos)
        return out

    def blit_hd(self, img, center, angle=0.0, scale=1.0, alpha=255):
        """Картинка высокого разрешения (лицо карты): масштаб scale — в логических единицах, без промежуточного
        уменьшения — сразу в родное разрешение. Готовые масштабы и повороты — из кэша (шаг 1% и 1°); новых
        дорогих (сглаженных) — не больше BUDGET за кадр: сверх него карта в движении рисуется дёшево, а чисто —
        как только остановится (тогда её размер и угол уже в кэше)."""
        k = round(scale * self.S, 2)
        key = (id(img), float(round(angle / 2) * 2), k)      # шаг 2°: кадры поворота не плодятся каждый кадр
        out = _rot.get(key)
        if out is None or out[0] is not img:
            size = (max(1, round(img.get_width() * k)), max(1, round(img.get_height() * k)))
            if not key[1] and size == img.get_size():
                res = img
            elif self._turns >= self.BUDGET:                # в движении — дёшево и без запоминания
                cheap = pygame.transform.scale(img, size)
                res = pygame.transform.rotate(cheap, key[1]) if key[1] else cheap
            else:
                self._turns += 1
                res = pygame.transform.rotozoom(img, key[1], k) if key[1] else pygame.transform.smoothscale(img, size)
                _rot[key] = (img, res)
                if len(_rot) > 400:
                    _rot.popitem(last=False)
            out = (img, res)
        else:
            _rot.move_to_end(key)
        out = _alpha_copy(out[1], alpha)
        x, y = self.pt(center)
        self.native.blit(out, (round(x - out.get_width() / 2), round(y - out.get_height() / 2)))
        return out

    def fill(self, color, rect=None, special_flags=0):
        return self.native.fill(color, self.rect(rect) if rect is not None else None, special_flags)   # фон — на всё окно

    def set_clip(self, rect=None):
        self.native.set_clip(self.rect(rect) if rect is not None else None)

    def get_clip(self):
        """Клип в логических координатах (обратный к set_clip)."""
        r = self.native.get_clip()
        if r is None:
            return pygame.Rect(0, 0, self.LW, self.LH)
        s = self.S or 1.0
        return pygame.Rect(round((r.x - self.ox) / s), round((r.y - self.oy) / s),
                           max(1, round(r.w / s)), max(1, round(r.h / s)))

    def copy(self):
        return self.native.copy()


def _alpha_copy(img, alpha):
    """Копия картинки с прозрачностью из кэша: кадр не делает copy() на каждую карту и ореол."""
    a = max(0, min(255, int(alpha)))
    if a >= 255:
        return img
    a = min(248, (a + 4) // 8 * 8)                  # шаг 8: глаз не различает, кэш не пухнет
    key = (id(img), a)
    hit = _alpha.get(key)
    if hit is None or hit[0] is not img:
        out = img.copy()
        out.set_alpha(a)
        _alpha[key] = (img, out)
        if len(_alpha) > 160:
            _alpha.popitem(last=False)
    else:
        _alpha.move_to_end(key)
        out = hit[1]
    return out


MAX_TILT = 24.0          # наибольший поворот карты в 3D, градусов


STRIP = 6                # ширина полосы перспективы, пикселей
_warps = OrderedDict()   # готовые повороты: (лицо, наклон, угол, масштаб) → картинка


def _card_warp_geometry(w, h, k, tx, ty):
    ax, ay = math.radians(MAX_TILT) * tx, math.radians(MAX_TILT) * ty
    f = 1.9 * h

    def py(yc):
        return f / (f + yc * math.sin(ay))

    def row_y(yc):
        return yc * math.cos(ay) * py(yc) * k

    top, bot = row_y(-h / 2), row_y(h / 2)
    rw = int(math.ceil(w * k * max(py(-h / 2), py(h / 2)))) + 2
    rh = int(math.ceil(bot - top)) + 2

    def px(xc):
        return f / (f + xc / max(k, 1e-3) * math.sin(ax))

    def column_x(xc):
        return xc * math.cos(ax) * px(xc)

    left, right = column_x(-rw / 2), column_x(rw / 2)
    ow = int(math.ceil(right - left)) + 2
    oh = int(math.ceil(rh * max(px(-rw / 2), px(rw / 2)))) + 2
    return py, row_y, px, column_x, top, left, rw, rh, ow, oh


def card_points(surf, size, center, angle, scale, tilt, points):
    """Координаты точек лица карты в логическом холсте. Точки заданы долями ширины и высоты от центра."""
    w, h = size
    native = is_canvas(surf)
    canvas_scale = surf.S if native else 1.0
    k = scale * canvas_scale
    tx, ty = tilt
    if native and abs(tx) + abs(ty) >= 0.02:
        tx, ty = round(tx * 10) / 10, round(ty * 10) / 10
        angle, k = round(angle * 2) / 2, round(k, 3)
        py, row_y, px, column_x, top, left, _, rh, ow, _ = _card_warp_geometry(w, h, k, tx, ty)
        projected = []
        for u, v in points:
            x = u * w * k * py(v * h)
            y = (row_y(v * h) - top - rh / 2) * px(x)
            projected.append((column_x(x) - left - ow / 2, y))
        angle = angle if abs(angle) > 0.3 else 0
    else:
        if native:
            k = round(k, 2)
            angle = round(angle / 2) * 2
        projected = [(u * max(1, w * k), v * max(1, h * k)) for u, v in points]
    return tuple(pygame.Vector2(center) + pygame.Vector2(point).rotate(-angle) / canvas_scale
                 for point in projected)


def warp_card(img, center, angle, k, tx, ty):
    """Перспективный поворот карты из полос. Возвращает поверхность и её левый верхний угол."""
    w, h = img.get_size()
    py, row_y, px, column_x, top, left, rw, rh, ow, oh = _card_warp_geometry(w, h, k, tx, ty)
    # Проход 1 — наклон вокруг горизонтальной оси.
    rows = pygame.Surface((rw, rh), pygame.SRCALPHA)
    for y0 in range(0, h, STRIP):
        y1 = min(h, y0 + STRIP)
        a = row_y(y0 - h / 2) - top
        b = row_y(y1 - h / 2) - top
        dh = max(1, round(b) - round(a))
        dw = max(1, round(w * k * py((y0 + y1) / 2 - h / 2)))
        rows.blit(pygame.transform.scale(img.subsurface((0, y0, w, y1 - y0)), (dw, dh)), ((rw - dw) // 2, round(a)))
    # Проход 2 — наклон вокруг вертикальной оси.
    out = pygame.Surface((ow, oh), pygame.SRCALPHA)
    for x0 in range(0, rw, STRIP):
        x1 = min(rw, x0 + STRIP)
        a = column_x(x0 - rw / 2) - left
        b = column_x(x1 - rw / 2) - left
        dw = max(1, round(b) - round(a))
        dh = max(1, round(rh * px((x0 + x1) / 2 - rw / 2)))
        out.blit(pygame.transform.scale(rows.subsurface((x0, 0, x1 - x0, rh)), (dw, dh)), (round(a), (oh - dh) // 2))
    # свет: уходящая сторона темнее
    sh = pygame.Surface((2, 2))
    for (cx, cy), (sx, sy) in zip(((0, 0), (1, 0), (0, 1), (1, 1)), ((-1, -1), (1, -1), (-1, 1), (1, 1))):
        c = int(max(0.6, min(1.0, 0.94 - 0.2 * (tx * sx + ty * sy))) * 255)
        sh.set_at((cx, cy), (c, c, c))
    out.blit(pygame.transform.smoothscale(sh, (ow, oh)), (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    if abs(angle) > 0.3:                                    # ещё и поворот в плоскости (тянут, веер)
        out = pygame.transform.rotate(out, angle)
    return out, (round(center[0] - out.get_width() / 2), round(center[1] - out.get_height() / 2))


class FaceCanvas(Canvas):
    """Холст для лица карты: логические координаты лица (512×768) — в настоящую поверхность нужного размера.
    Текст пишется сразу кеглем ×S (чётко, с хинтингом), а не уменьшается из большого лица."""

    def __init__(self, native, lw, lh):
        pygame.Surface.__init__(self, (1, 1), pygame.SRCALPHA)
        self.native = native
        self.LW, self.LH = lw, lh
        self.S = native.get_width() / lw
        self.ox = self.oy = 0.0
        self._sync_identity()
        self.pixel = False
        self._px = {}
        self._turns = 0
        self._seen, self._seen_new = set(), set()

    def get_size(self):
        return (self.LW, self.LH)

    def get_width(self):
        return self.LW

    def get_height(self):
        return self.LH

    def get_rect(self, **kw):
        return pygame.Rect(0, 0, self.LW, self.LH)

    def content(self):
        return self.native.get_rect()

    def blit(self, src, dest, area=None, special_flags=0):
        if area is not None:
            src = src.subsurface(area)
        pos = dest.topleft if isinstance(dest, pygame.Rect) else dest
        w, h = src.get_size()
        tw, th = max(1, round(w * self.S)), max(1, round(h * self.S))
        img = pygame.transform.smoothscale(src.convert_alpha() if src.get_bitsize() != 32 else src, (tw, th))             if (tw, th) != (w, h) else src
        return self.native.blit(img, (round(pos[0] * self.S), round(pos[1] * self.S)), special_flags=special_flags)


def is_canvas(s):
    return isinstance(s, Canvas)


# ---------- подмена рисования на время кадра ----------

_orig = {}


def _rect_kw(c, kw):
    out = dict(kw)
    for k in ("border_radius", "border_top_left_radius", "border_top_right_radius", "border_bottom_left_radius",
              "border_bottom_right_radius"):
        if k in out and out[k] > 0:
            out[k] = max(1, round(out[k] * c.S))
    return out


def _d_rect(surf, color, rect, width=0, *a, **kw):
    if hasattr(surf, "gpu_rect"):
        return surf.gpu_rect(color, rect, width, *a, **kw)
    if not is_canvas(surf):
        return _orig["rect"](surf, color, rect, width, *a, **kw)
    c = surf
    if c.identity:                                  # холст = окно: координаты уже настоящие
        return _orig["rect"](c.native, color, rect, width, *a, **kw)
    if a:                                           # border_radius позиционно
        a = tuple(max(1, round(v * c.S)) if v > 0 else v for v in a)
    return _orig["rect"](c.native, color, c.rect(rect), c.w(width), *a, **_rect_kw(c, kw))


def _d_circle(surf, color, center, radius, width=0, *a, **kw):
    if hasattr(surf, "gpu_circle"):
        return surf.gpu_circle(color, center, radius, width, *a, **kw)
    if not is_canvas(surf):
        return _orig["circle"](surf, color, center, radius, width, *a, **kw)
    c = surf
    if c.identity:
        return _orig["circle"](c.native, color, center, radius, width, *a, **kw)
    return _orig["circle"](c.native, color, c.pt(center), max(1, radius * c.S), c.w(width), *a, **kw)


def _d_line(surf, color, a, b, width=1):
    if hasattr(surf, "gpu_line"):
        return surf.gpu_line(color, a, b, width)
    if not is_canvas(surf):
        return _orig["line"](surf, color, a, b, width)
    c = surf
    if c.identity:
        return _orig["line"](c.native, color, a, b, width)
    return _orig["line"](c.native, color, c.pt(a), c.pt(b), c.w(width) or 1)


def _d_lines(surf, color, closed, points, width=1):
    if hasattr(surf, "gpu_lines"):
        return surf.gpu_lines(color, closed, points, width)
    if not is_canvas(surf):
        return _orig["lines"](surf, color, closed, points, width)
    c = surf
    if c.identity:
        return _orig["lines"](c.native, color, closed, points, width)
    return _orig["lines"](c.native, color, closed, [c.pt(p) for p in points], c.w(width) or 1)


def _d_polygon(surf, color, points, width=0):
    if hasattr(surf, "gpu_polygon"):
        return surf.gpu_polygon(color, points, width)
    if not is_canvas(surf):
        return _orig["polygon"](surf, color, points, width)
    c = surf
    if c.identity:
        return _orig["polygon"](c.native, color, points, width)
    return _orig["polygon"](c.native, color, [c.pt(p) for p in points], c.w(width))


def _d_ellipse(surf, color, rect, width=0):
    if hasattr(surf, "gpu_ellipse"):
        return surf.gpu_ellipse(color, rect, width)
    if not is_canvas(surf):
        return _orig["ellipse"](surf, color, rect, width)
    c = surf
    if c.identity:
        return _orig["ellipse"](c.native, color, rect, width)
    return _orig["ellipse"](c.native, color, c.rect(rect), c.w(width))


def _d_aaline(surf, color, a, b, *rest):
    if hasattr(surf, "gpu_line"):
        return surf.gpu_line(color, a, b, 1)
    if not is_canvas(surf):
        return _orig["aaline"](surf, color, a, b, *rest)
    c = surf
    if c.identity:
        return _orig["aaline"](c.native, color, a, b, *rest)
    return _orig["aaline"](c.native, color, c.pt(a), c.pt(b), *rest)


def _d_aacircle(surf, color, center, radius, *rest):
    if hasattr(surf, "gpu_circle"):
        return surf.gpu_circle(color, center, radius, 0)
    if not is_canvas(surf):
        return _orig["aacircle"](surf, color, center, radius, *rest)
    c = surf
    if c.identity:
        return _orig["aacircle"](c.native, color, center, radius, *rest)
    return _orig["aacircle"](c.native, color, c.pt(center), max(1, radius * c.S), *rest)


def _d_aalines(surf, color, closed, points, *rest):
    if hasattr(surf, "gpu_lines"):
        return surf.gpu_lines(color, closed, points, 1)
    if not is_canvas(surf):
        return _orig["aalines"](surf, color, closed, points, *rest)
    c = surf
    if c.identity:
        return _orig["aalines"](c.native, color, closed, points, *rest)
    return _orig["aalines"](c.native, color, closed, [c.pt(p) for p in points], *rest)


def _d_arc(surf, color, rect, start_angle, stop_angle, width=1):
    if hasattr(surf, "gpu_arc"):
        return surf.gpu_arc(color, rect, start_angle, stop_angle, width)
    if not is_canvas(surf):
        return _orig["arc"](surf, color, rect, start_angle, stop_angle, width)
    c = surf
    if c.identity:
        return _orig["arc"](c.native, color, rect, start_angle, stop_angle, width)
    return _orig["arc"](c.native, color, c.rect(rect), start_angle, stop_angle, max(1, round(width * c.S)))


def _t_text(surf, s, pos, size=16, color=T.TEXT, bold=False, center=False, shadow=False):
    """Текст на холсте: место — по логическим размерам, рисунок — шрифтом ×S (чётко)."""
    if not is_canvas(surf):
        return _orig["text"](surf, s, pos, size, color, bold, center, shadow)
    c = surf
    if c.identity:                                   # холст = окно: один рендер, без промежуточного прямоугольника
        img = T.render(s, size, color, bold)
        nr = img.get_rect()
        if center:
            nr.center = pos
        else:
            nr.topleft = pos
        if shadow:
            c.native.blit(T.render(s, size, (0, 0, 0), bold), nr.move(1, 1))
        c.native.blit(img, nr)
        return nr
    lr = T.render(s, size, color, bold).get_rect()
    if center:
        lr.center = pos
    else:
        lr.topleft = pos
    ns = max(min(size, 12) if not isinstance(c, FaceCanvas) else 6, round(size * c.S))
    img = T.render(s, ns, color, bold)
    nr = img.get_rect()
    if center:
        nr.center = c.pt(lr.center)
    else:
        nr.midleft = c.pt(lr.midleft)
    if shadow:
        c.native.blit(T.render(s, ns, (0, 0, 0), bold), nr.move(max(1, round(c.S)), max(1, round(c.S))))
    c.native.blit(img, nr)
    return lr


def _t_frame(surf, rect, alpha=238, accent=None, corners=True, radius=7, fill=None, corner=None):
    if not is_canvas(surf):
        return _orig["frame"](surf, rect, alpha, accent, corners, radius, fill, corner)
    c = surf
    if hasattr(c, "gpu_frame"):
        return c.gpu_frame(rect, alpha, accent, corners, radius, fill, corner)
    if c.identity:
        _orig["frame"](c.native, rect, alpha, accent, corners, radius, fill, corner)
    else:
        _orig["frame"](c.native, c.rect(rect), alpha, accent, corners, max(1, round(radius * c.S)), fill, corner)
    return pygame.Rect(rect)


@contextlib.contextmanager
def native(canvas):
    """На время кадра: рисование на холст — в родное разрешение. Вложенный вызов (лицо карты собирается посреди
    кадра) ничего не меняет — внешний сам вернёт всё на место."""
    d = pygame.draw
    if _orig and d.rect is _d_rect:
        yield canvas
        return
    canvas._turns = 0
    canvas._seen, canvas._seen_new = canvas._seen_new, set()
    if not _orig:
        _orig.update(rect=d.rect, circle=d.circle, line=d.line, lines=d.lines, polygon=d.polygon,
                     ellipse=d.ellipse, aaline=d.aaline, aacircle=d.aacircle, aalines=d.aalines, arc=d.arc,
                     text=T.text, frame=T.frame)
    d.rect, d.circle, d.line, d.lines, d.polygon, d.ellipse, d.aaline = (
        _d_rect, _d_circle, _d_line, _d_lines, _d_polygon, _d_ellipse, _d_aaline)
    d.aacircle, d.aalines, d.arc = _d_aacircle, _d_aalines, _d_arc
    T.text, T.frame = _t_text, _t_frame
    try:
        yield canvas
    finally:
        d.rect, d.circle, d.line, d.lines, d.polygon, d.ellipse, d.aaline = (
            _orig["rect"], _orig["circle"], _orig["line"], _orig["lines"], _orig["polygon"], _orig["ellipse"],
            _orig["aaline"])
        d.aacircle, d.aalines, d.arc = _orig["aacircle"], _orig["aalines"], _orig["arc"]
        T.text, T.frame = _orig["text"], _orig["frame"]


def to_logical(canvas, pos):
    return ((pos[0] - canvas.ox) / canvas.S, (pos[1] - canvas.oy) / canvas.S)
