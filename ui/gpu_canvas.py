"""GPU-холст «Спуска»: вместо пиксельных блитов копит квады для ui.gpu_batch.

Сцены рисуют в него как в обычный Canvas: blit, blit_hd, fill, pygame.draw.*,
T.text, T.frame. Всё, что можно, уходит на видеокарту; CPU остаётся на подготовку
текстур (текст, карты, панели), которая кэшируется между кадрами.
"""
import math

import pygame

from ui import theme as T
from ui.gpu_batch import GpuBatch
from deck import gfx as G


SHAPE_CACHE_LIMIT = 800


class _NativeProxy:
    """То, что код называет surf.native: координаты уже в пикселях кадра."""

    def __init__(self, canvas):
        self.c = canvas

    def blit(self, src, dest, area=None, special_flags=0):
        pos = dest.topleft if isinstance(dest, pygame.Rect) else dest
        return self.c._blit_surface(src, (round(pos[0]), round(pos[1])), area, special_flags, scaled=False)

    def fill(self, color, rect=None, special_flags=0):
        return self.c._fill_native(color, rect, special_flags)

    def set_clip(self, rect=None):
        self.c._set_clip_native(rect)

    def get_clip(self):
        return self.c._clip_native.copy() if self.c._clip_native is not None else self.c.get_rect()

    def get_size(self):
        return self.c.native_size

    def get_width(self):
        return self.c.native_size[0]

    def get_height(self):
        return self.c.native_size[1]

    def get_rect(self, **kw):
        r = pygame.Rect(0, 0, *self.c.native_size)
        for k, v in kw.items():
            setattr(r, k, v)
        return r

    def get_abs_offset(self):
        return (0, 0)

    def get_parent(self):
        return None

    def gpu_rect(self, color, rect, width=0, *a, **kw):
        return self.c.gpu_rect(color, rect, width, *a, native=True, **kw)

    def gpu_circle(self, color, center, radius, width=0, *a, **kw):
        return self.c.gpu_circle(color, center, radius, width, *a, native=True, **kw)

    def gpu_ellipse(self, color, rect, width=0, *a, **kw):
        return self.c.gpu_ellipse(color, rect, width, *a, native=True, **kw)

    def gpu_line(self, color, a, b, width=1, *rest):
        return self.c.gpu_line(color, a, b, width, native=True)

    def gpu_aaline(self, color, a, b, *rest):
        return self.c.gpu_aaline(color, a, b, *rest, native=True)

    def gpu_lines(self, color, closed, points, width=1, *rest):
        return self.c.gpu_lines(color, closed, points, width, native=True)

    def gpu_polygon(self, color, points, width=0):
        return self.c.gpu_polygon(color, points, width, native=True)

    def gpu_arc(self, color, rect, start_angle, stop_angle, width=1):
        return self.c.gpu_arc(color, rect, start_angle, stop_angle, width, native=True)

    def blits(self, seq, doreturn=True):
        out = []
        for item in seq:
            if isinstance(item, tuple):
                img, dest = item[:2]
                area = item[2] if len(item) > 2 else None
                flags = item[3] if len(item) > 3 else 0
                out.append(self.blit(img, dest, area, flags))
            else:
                out.append(self.blit(item, (0, 0)))
        return out if doreturn else None


class GpuCanvas(G.Canvas):
    """Логический холст поверх кадра target размера: рисует GPU-квадами, не пикселями."""

    def __init__(self, batch, native_size, lw=G.LW, lh=G.LH):
        pygame.Surface.__init__(self, (1, 1), pygame.SRCALPHA)
        self.batch = batch
        self.native_size = (int(native_size[0]), int(native_size[1]))
        self.native = _NativeProxy(self)
        self.LW, self.LH = int(lw), int(lh)
        self._recalc()
        self.pixel = False
        self._turns = 0
        self._seen, self._seen_new = set(), set()
        self._px = {}
        self._clip_logical = None
        self._clip_native = None
        self._shapes = {}
        self._white = {}
        self._circle_masks = {}
        self.gpu = True

    # ---------- геометрия ----------

    def _recalc(self):
        w, h = self.native_size
        self.S = min(w / max(1, self.LW), h / max(1, self.LH))
        self.ox = (w - self.LW * self.S) / 2
        self.oy = (h - self.LH * self.S) / 2
        self._sync_identity()

    def set_layout(self, lw, lh):
        self.LW, self.LH = max(1, int(lw)), max(1, int(lh))
        self._recalc()

    def set_native_size(self, size):
        self.native_size = (int(size[0]), int(size[1]))
        self._recalc()
        self._clip_native = None
        self._clip_logical = None

    def resize_batch(self, size):
        self.set_native_size(size)
        self.batch.resize(size)

    # ---------- обрезка ----------

    def _set_clip_native(self, rect):
        if rect is None:
            self._clip_native = None
            self._clip_logical = None
        else:
            r = pygame.Rect(rect).clip(pygame.Rect(0, 0, *self.native_size))
            self._clip_native = r
            s = self.S or 1.0
            self._clip_logical = pygame.Rect(round((r.x - self.ox) / s), round((r.y - self.oy) / s),
                                             max(1, round(r.w / s)), max(1, round(r.h / s)))

    def set_clip(self, rect=None):
        self._set_clip_native(self.rect(rect) if rect is not None else None)

    def get_clip(self):
        return self._clip_logical.copy() if self._clip_logical is not None else pygame.Rect(0, 0, self.LW, self.LH)

    # ---------- блиты ----------

    def _blend(self, flags):
        if flags in (pygame.BLEND_RGBA_ADD, pygame.BLEND_RGB_ADD):
            return "add"
        if flags in (pygame.BLEND_RGBA_MULT, pygame.BLEND_RGB_MULT):
            return "mult"
        return "alpha"

    def _texture(self, src, filter=None):
        if filter is None:
            w, h = src.get_size()
            filter = "nearest" if self.pixel or max(w, h) <= 96 else "linear"
        return self.batch.texture(src, filter=filter)

    def _alpha_of(self, src):
        a = src.get_alpha()
        return 255 if a is None else int(a)

    def _blit_surface(self, src, pos, area, special_flags, scaled=True, alpha=None):
        if src is None or not isinstance(src, pygame.Surface):
            return None
        if area is not None:
            src_rect = pygame.Rect(area).clip(src.get_rect())
        else:
            src_rect = src.get_rect()
        if src_rect.w <= 0 or src_rect.h <= 0:
            return None
        x, y = pos
        if scaled:
            x, y = self.pt((x, y))
            w = max(1, round(src_rect.w * self.S))
            h = max(1, round(src_rect.h * self.S))
        else:
            x, y = round(x), round(y)
            w, h = src_rect.w, src_rect.h
        tex = self._texture(src)
        if alpha is None:
            alpha = self._alpha_of(src)
        self.batch.quad(tex, pygame.Rect(round(x), round(y), w, h), src_rect,
                        alpha=alpha, blend=self._blend(special_flags), clip=self._clip_native)
        return pygame.Rect(round(x), round(y), w, h)

    def blit(self, src, dest, area=None, special_flags=0):
        pos = dest.topleft if isinstance(dest, pygame.Rect) else dest
        return self._blit_surface(src, pos, area, special_flags, scaled=True)

    def blit_world(self, src):
        r = self.content()
        tex = self.batch.texture(src, filter="nearest")
        self.batch.quad(tex, r, src.get_rect(), blend="none", clip=self._clip_native)

    def blit_hd(self, img, center, angle=0.0, scale=1.0, alpha=255):
        """Карта/спрайт высокого разрешения: поворот и масштаб — на GPU."""
        if img is None:
            return None
        w = max(1, round(img.get_width() * scale * self.S))
        h = max(1, round(img.get_height() * scale * self.S))
        cx, cy = self.pt(center)
        tex = self._texture(img, filter="linear")
        self.batch.quad(tex, pygame.Rect(round(cx - w / 2), round(cy - h / 2), w, h),
                        img.get_rect(), angle=angle, alpha=alpha,
                        blend="alpha", clip=self._clip_native)
        return pygame.Rect(round(cx - w / 2), round(cy - h / 2), w, h)

    def blit_card3d(self, img, center, angle=0.0, scale=1.0, tilt=(0.0, 0.0), alpha=255):
        tx, ty = tilt
        if abs(tx) + abs(ty) < 0.02:
            return self.blit_hd(img, center, angle, scale, alpha)
        q = 10
        key = (id(img), round(tx * q), round(ty * q), round(angle * 2), round(scale * self.S, 3))
        hit = G._warps.get(key)
        if hit is not None and hit[0] is img:
            G._warps.move_to_end(key)
            out = hit[1]
        else:
            out, _ = G.warp_card(img, (0, 0), angle, scale * self.S, round(tx * q) / q, round(ty * q) / q)
            G._warps[key] = (img, out)
            if len(G._warps) > 120:
                G._warps.popitem(last=False)
        if out is None:
            return None
        cx, cy = self.pt(center)
        tex = self._texture(out, filter="linear")
        self.batch.quad(tex, pygame.Rect(round(cx - out.get_width() / 2), round(cy - out.get_height() / 2),
                                         out.get_width(), out.get_height()),
                        out.get_rect(), alpha=alpha, blend="alpha", clip=self._clip_native)
        return out.get_rect(topleft=(round(cx - out.get_width() / 2), round(cy - out.get_height() / 2)))

    # ---------- заливки и фигуры ----------

    def _fill_native(self, color, rect=None, special_flags=0):
        if rect is None:
            r = pygame.Rect(0, 0, *self.native_size)
        else:
            r = pygame.Rect(rect).clip(pygame.Rect(0, 0, *self.native_size))
        if r.w and r.h:
            self.batch.solid(r, color, blend=self._blend(special_flags), clip=self._clip_native)
        return r

    def fill(self, color, rect=None, special_flags=0):
        return self._fill_native(color, self.rect(rect) if rect is not None else None, special_flags)

    def _shape(self, key, size, make):
        img = self._shapes.get(key)
        if img is None:
            img = pygame.Surface((max(1, size[0]), max(1, size[1])), pygame.SRCALPHA)
            make(img)
            if len(self._shapes) > SHAPE_CACHE_LIMIT:
                self._shapes.clear()
            self._shapes[key] = img
        return img

    def gpu_rect(self, color, rect, width=0, *a, native=False, **kw):
        r = pygame.Rect(rect) if native else self.rect(rect)
        radius = kw.get("border_radius", 0) or 0
        if not native:
            radius = round(radius * self.S)
        radius = round(radius)
        b = max(1, round(width * self.S)) if width and not native else int(width)
        if not radius and not b:
            self.batch.solid(r, color, blend="alpha", clip=self._clip_native)
            return r
        key = ("rect", r.w, r.h, tuple(color), b, radius)
        img = self._shape(key, r.size, lambda s: pygame.draw.rect(s, color, s.get_rect(), b, border_radius=radius))
        tex = self.batch.texture(img, filter="linear")
        self.batch.quad(tex, r, blend="alpha", clip=self._clip_native)
        return r

    def _circle_mask(self, rad, b=0):
        """Белая маска круга нужного радиуса и толщины: цвет задаёт вершинный тинт."""
        key = (rad, b)
        s = self._circle_masks.get(key)
        if s is None:
            size = 2 * rad + 3
            s = pygame.Surface((size, size), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 255), (rad + 1, rad + 1), rad, b)
            if len(self._circle_masks) > 512:
                self._circle_masks.clear()
            self._circle_masks[key] = s
        return s

    def gpu_circle(self, color, center, radius, width=0, *a, native=False, **kw):
        c = center if native else self.pt(center)
        rad = max(1, round(radius if native else radius * self.S))
        b = max(1, round(width if native else width * self.S)) if width else 0
        tex = self.batch.texture(self._circle_mask(rad, b), filter="linear")
        dst = pygame.Rect(round(c[0] - rad - 1), round(c[1] - rad - 1), 2 * rad + 3, 2 * rad + 3)
        self.batch.quad(tex, dst, alpha=color[3] if len(color) > 3 else 255,
                        color=tuple(color)[:3], blend="alpha", clip=self._clip_native)
        return dst

    def gpu_ellipse(self, color, rect, width=0, *a, native=False, **kw):
        r = pygame.Rect(rect) if native else self.rect(rect)
        bw = max(1, round(width if native else width * self.S)) if width else 0
        key = ("ellipse", r.w, r.h, tuple(color), bw)
        img = self._shape(key, r.size, lambda s: pygame.draw.ellipse(s, color, s.get_rect(), bw))
        tex = self.batch.texture(img, filter="linear")
        self.batch.quad(tex, r, blend="alpha", clip=self._clip_native)
        return r

    def _color_tex(self, color):
        col = tuple(int(c) for c in color)
        s = self._white.get(col)
        if s is None:
            s = pygame.Surface((1, 1), pygame.SRCALPHA)
            s.fill(col)
            self._white[col] = s
        return self.batch.texture(s, filter="nearest")

    def gpu_line(self, color, a, b, width=1, native=False):
        ax, ay = (a[0], a[1]) if native else self.pt(a)
        bx, by = (b[0], b[1]) if native else self.pt(b)
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy)
        if ln < 0.5:
            return None
        w = max(1, round(width if native else width * self.S))
        ang = math.degrees(math.atan2(-dy, dx))
        cx, cy = (ax + bx) / 2, (ay + by) / 2
        tex = self._color_tex(color)
        dst = pygame.Rect(round(cx - ln / 2), round(cy - w / 2), max(1, round(ln)), w)
        self.batch.quad(tex, dst, angle=ang, blend="alpha", clip=self._clip_native)
        return dst

    def gpu_aaline(self, color, a, b, *rest, native=False):
        return self.gpu_line(color, a, b, 1, native=native)

    def gpu_lines(self, color, closed, points, width=1, native=False):
        for p, q in zip(points, list(points[1:]) + ([points[0]] if closed else [])):
            self.gpu_line(color, p, q, width, native=native)

    def gpu_arc(self, color, rect, start_angle, stop_angle, width=1, native=False):
        r = pygame.Rect(rect) if native else self.rect(rect)
        w = max(1, round(width if native else width * self.S))
        key = ("arc", r.w, r.h, tuple(color), round(start_angle, 2), round(stop_angle, 2), w)
        img = self._shape(key, r.size, lambda s: pygame.draw.arc(s, color, s.get_rect(), start_angle,
                                                                  stop_angle, w))
        tex = self.batch.texture(img, filter="linear")
        self.batch.quad(tex, r, blend="alpha", clip=self._clip_native)
        return r

    def gpu_polygon(self, color, points, width=0, native=False):
        if not points:
            return None
        k = 1.0 if native else self.S
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        x0, y0 = min(xs), min(ys)
        w = max(1, round((max(xs) - x0) * k)) + 2
        h = max(1, round((max(ys) - y0) * k)) + 2
        local = [((p[0] - x0) * k + 1, (p[1] - y0) * k + 1) for p in points]
        bw = max(1, round(width if native else width * self.S)) if width else 0
        key = ("poly", tuple((round(x), round(y)) for x, y in local), tuple(color), bw)
        img = self._shape(key, (w, h), lambda s: pygame.draw.polygon(s, color, local, bw))
        tex = self.batch.texture(img, filter="linear")
        dst = pygame.Rect(round(x0 * self.S + self.ox) if not native else round(x0),
                          round(y0 * self.S + self.oy) if not native else round(y0), w, h)
        self.batch.quad(tex, dst, blend="alpha", clip=self._clip_native)
        return dst

    def gpu_frame(self, rect, alpha=238, accent=None, corners=True, radius=7, fill=None, corner=None):
        r = pygame.Rect(rect)
        key = ("frame", r.w, r.h, alpha, tuple(accent) if accent else None, corners, radius,
               tuple(fill) if fill else None, tuple(corner) if corner else None)
        frame_fn = G._orig.get("frame", T.frame)
        img = self._shape(key, r.size, lambda s: frame_fn(s, s.get_rect(), alpha, accent, corners, radius, fill, corner))
        tex = self.batch.texture(img, filter="linear")
        nr = self.rect(r)
        self.batch.quad(tex, nr, blend="alpha", clip=self._clip_native)
        return r

    def flush(self, fbo=None, viewport=None, clear=None):
        self.batch.flush(fbo=fbo, viewport=viewport, clear=clear)


class _Plain:
    """Маленькая обёртка для T.frame: рисует в обычную поверхность без Canvas-магии."""

    def __init__(self, surf):
        self.native, self.S, self.ox, self.oy = surf, 1.0, 0.0, 0.0

    def pt(self, p):
        return p

    def rect(self, r):
        return pygame.Rect(r)

    def blit(self, *a, **k):
        return self.native.blit(*a, **k)
