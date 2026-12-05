"""Низкоуровневый GPU-батчер 2D-квадов.

Заменяет блиты pygame: поверхности один раз грузятся в текстуры, а прямоугольники
(спрайты, панели, заливки) копятся в общем вершинном буфере и уходят в OpenGL
минимумом draw calls. Координаты — пиксели кадра, начало в левом верхнем углу,
как в pygame.

Поддерживает поворот вокруг центра dst_rect, произвольный src_rect (атласы),
общую альфу, blend-режимы alpha/add/mult/none и scissor-обрезку. Работает с любым
moderngl.Context: и с оконным (pygame.OPENGL), и со standalone-контекстом в тестах.

Квады с одинаковой текстурой, режимом и обрезкой объединяются в одну пачку.
Полная сортировка по текстуре сломала бы порядок альфа-смешивания, поэтому квад
присоединяется к более ранней пачке только если он не пересекается с тем, что
нарисовано после неё. Для типичного интерфейса это даёт почти минимум вызовов
без потери слоёв.
"""
import math
from collections import OrderedDict
from weakref import ref as weakref

import numpy as np
import pygame

import moderngl

VS = """
#version 330
in vec2 in_pos;             // пиксели кадра, начало в левом верхнем углу
in vec2 in_uv;
in vec4 in_color;           // тон и альфа, 0..1
out vec2 v_uv;
out vec4 v_color;
uniform vec2 u_size;        // логический размер кадра
void main() {
    v_uv = in_uv;
    v_color = in_color;
    gl_Position = vec4(in_pos.x / u_size.x * 2.0 - 1.0,
                       1.0 - in_pos.y / u_size.y * 2.0, 0.0, 1.0);
}
"""

FS = """
#version 330
in vec2 v_uv;
in vec4 v_color;
out vec4 f;
uniform sampler2D u_tex;
uniform float u_premul;     // 1 — для add: цвет домножается на альфу (аддитивный блендинг)
void main() {
    vec4 c = texture(u_tex, v_uv) * v_color;
    f = u_premul > 0.5 ? vec4(c.rgb * c.a, c.a) : c;
}
"""

VERTICES_PER_QUAD = 6
FLOATS_PER_VERTEX = 8       # позиция (2), uv (2), цвет и альфа (4)
INITIAL_QUADS = 4096

# "add" — классическое аддитивное (ONE, ONE), но цвет источника домножается на альфу в шейдере:
# так прозрачные края спрайтов и затухающие вспышки не светятся.
# "add_raw" — то же сложение без учёта альфы (для уже предумноженных текстур).
BLENDS = {
    "alpha": (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA),
    "add": (moderngl.ONE, moderngl.ONE),
    "add_raw": (moderngl.ONE, moderngl.ONE),
    "mult": (moderngl.DST_COLOR, moderngl.ZERO),
    "none": None,
}
PREMUL_BLENDS = {"add"}

FILTERS = {
    "nearest": (moderngl.NEAREST, moderngl.NEAREST),
    "linear": (moderngl.LINEAR, moderngl.LINEAR),
}


def _rect4(r):
    """pygame.Rect или последовательность (x, y, w, h) → четыре float."""
    if hasattr(r, "x") and hasattr(r, "w"):
        return float(r.x), float(r.y), float(r.w), float(r.h)
    x, y, w, h = r
    return float(x), float(y), float(w), float(h)


def _overlap(a, b):
    """Пересекаются ли прямоугольники (x0, y0, x1, y1) по площади."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _clear_rgba(value):
    """Цвет очистки: значения >1 считаются шкалой 0..255, иначе долями 0..1."""
    vals = tuple(float(v) for v in value)
    if len(vals) == 3:
        vals += (1.0,)
    if len(vals) != 4:
        raise ValueError("clear: нужен цвет из 3 или 4 компонент")
    if max(vals) > 1.0:
        vals = tuple(v / 255.0 for v in vals)
    return tuple(max(0.0, min(1.0, v)) for v in vals)


def _color_rgba(color):
    """pygame-цвет 0..255 (3 или 4 компоненты) → float 0..1."""
    vals = tuple(float(v) for v in color)
    if len(vals) == 3:
        vals += (255.0,)
    if len(vals) != 4:
        raise ValueError("color: нужен цвет из 3 или 4 компонент")
    return tuple(max(0.0, min(255.0, v)) / 255.0 for v in vals)


class _Batch:
    """Одна пачка квадов: общая текстура, blend-режим и область обрезки."""

    __slots__ = ("tex", "blend", "clip", "parts", "bbox")

    def __init__(self, tex, blend, clip):
        self.tex = tex
        self.blend = blend
        self.clip = clip
        self.parts = []             # массивы (6, 8) в порядке добавления
        self.bbox = None            # общий bbox всех квадов пачки

    def add(self, verts, bbox):
        self.parts.append(verts)
        if self.bbox is None:
            self.bbox = list(bbox)
        else:
            b = self.bbox
            b[0] = min(b[0], bbox[0])
            b[1] = min(b[1], bbox[1])
            b[2] = max(b[2], bbox[2])
            b[3] = max(b[3], bbox[3])


class _Entry:
    """Кэш одной текстуры: слабая ссылка на поверхность + GL-объект."""

    __slots__ = ("surf_ref", "tex", "size", "filt")

    def __init__(self, surf, tex, size, filt):
        try:
            self.surf_ref = weakref(surf)
        except TypeError:                   # Surface без weakref — держим сильную ссылку
            self.surf_ref = lambda: surf
        self.tex = tex
        self.size = size
        self.filt = filt


class GpuBatch:
    """Собирает 2D-квады и рисует их в moderngl-фреймбуфер.

    ctx — moderngl.Context (оконный или standalone), target_size=(w, h) — размер
    логического кадра в пикселях. Текстуры кэшируются по поверхности; изменяемые
    поверхности после рисования нужно помечать через update(surf), а удалённые
    или перерисованные в другом формате — через invalidate(surf).
    """

    def __init__(self, ctx, target_size, max_textures=256):
        self.ctx = ctx
        self.size = (max(1, int(target_size[0])), max(1, int(target_size[1])))
        self.max_textures = max(1, int(max_textures))
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.prog["u_size"] = (float(self.size[0]), float(self.size[1]))
        self.prog["u_tex"] = 0
        self.prog["u_premul"] = 0.0
        self._capacity = INITIAL_QUADS
        self._make_buffers(self._capacity)
        # белая 1×1 текстура: через неё же рисуются solid-квады, отдельный шейдер не нужен
        self._white = ctx.texture((1, 1), 4, b"\xff\xff\xff\xff")
        self._white.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self._cache = OrderedDict()     # key → _Entry, порядок — давность использования
        self._batches = []
        self._latest = {}               # key → индекс последней пачки с этим ключом
        self._pending = set()           # id текстур, которые ждут flush (их нельзя вытеснять)
        self.last_draw_calls = 0
        self.last_quads = 0
        self._released = False

    # ---------- ресурсы ----------

    def _make_buffers(self, quads):
        """Вершинный буфер под quads квадов и VAO к текущей программе."""
        n = quads * VERTICES_PER_QUAD * FLOATS_PER_VERTEX * 4
        self.vbo = self.ctx.buffer(reserve=n, dynamic=True)
        self.vao = self.ctx.vertex_array(self.prog, [
            (self.vbo, "2f 2f 4f", "in_pos", "in_uv", "in_color")])

    def _grow(self, quads):
        """Буфер кончился: пересоздать его с запасом (старый освобождается)."""
        if quads <= self._capacity:
            return
        cap = self._capacity
        while cap < quads:
            cap *= 2
        old_vao, old_vbo = self.vao, self.vbo
        self._capacity = cap
        self._make_buffers(cap)
        _release(old_vao)
        _release(old_vbo)

    def resize(self, size):
        """Логический кадр стал другого размера.

        Текстуры от размера кадра не зависят, но смена холста — удобный момент
        освободить кэш: старые поверхности после ресайза обычно перерисовываются.
        """
        w, h = max(1, int(size[0])), max(1, int(size[1]))
        if (w, h) == self.size:
            return
        self.size = (w, h)
        self.prog["u_size"] = (float(w), float(h))
        self._drop_pending()
        self.purge()

    def cache_size(self):
        """Сколько текстур сейчас в кэше (для тестов и диагностики)."""
        return len(self._cache)

    def purge(self):
        """Освободить все кэшированные текстуры (белая 1×1 остаётся)."""
        self._batches.clear()
        self._latest.clear()
        self._pending.clear()
        for entry in self._cache.values():
            _release(entry.tex)
        self._cache.clear()

    def release(self):
        """Полностью освободить GL-ресурсы батчера (контекст остаётся живым)."""
        if self._released:
            return
        self.purge()
        _release(self._white)
        _release(self.vao)
        _release(self.vbo)
        _release(self.prog)
        self._batches.clear()
        self._latest.clear()
        self._pending.clear()
        self._released = True

    def _drop_pending(self):
        self._batches.clear()
        self._latest.clear()
        self._pending.clear()

    # ---------- текстуры ----------

    @staticmethod
    def _order(surf):
        """Порядок каналов в памяти 32-битной поверхности без отступов строк.

        Возвращает строку для swizzle текстуры или None, если нужна конвертация
        через RGBA-байты. Логика та же, что в ui/gl_renderer.py.
        """
        if surf.get_bytesize() != 4 or surf.get_pitch() != surf.get_width() * 4:
            return None
        if surf.get_colorkey() is not None:
            return None             # цветовой ключ применит конвертация в RGBA-байты
        masks = surf.get_masks()
        names = {}
        for ch, m in zip("RGBA", masks):
            if m:
                names[{0xFF: 0, 0xFF00: 1, 0xFF0000: 2, 0xFF000000: 3}.get(m, -1)] = ch
        if -1 in names or len(names) < 3:
            return None
        for k in range(4):
            names.setdefault(k, "1")     # нет альфы — считаем непрозрачной
        return "".join(names[k] for k in range(4))

    def _upload(self, tex, surf):
        """Залить поверхность в текстуру: память как есть + swizzle либо конвертация."""
        order = self._order(surf)
        if order is None:
            if tex.swizzle != "RGBA":
                tex.swizzle = "RGBA"
            tex.write(pygame.image.tobytes(surf, "RGBA"))
            return
        try:
            if tex.swizzle != order:
                tex.swizzle = order
            tex.write(surf.get_view("1"))
        except Exception:           # драйвер не умеет swizzle — надёжный путь через RGBA
            if tex.swizzle != "RGBA":
                tex.swizzle = "RGBA"
            tex.write(pygame.image.tobytes(surf, "RGBA"))

    def texture(self, surf, filter="nearest"):
        """Текстура для pygame.Surface (кэшируется).

        filter — "nearest" для пиксель-арта или "linear" для сглаживания.
        Для изменяемой поверхности с тем же id повторный вызов вернёт старую
        текстуру: после изменения содержимого вызывайте update(surf).
        Хэндл действителен, пока текстура не вытеснена из кэша и не вызван resize.
        """
        filt = tuple(filter) if isinstance(filter, (tuple, list)) else str(filter).lower()
        if filt not in FILTERS and not isinstance(filt, tuple):
            raise ValueError(f"filter: неизвестный режим {filter!r}")
        size = surf.get_size()
        key = (id(surf), size, surf.get_masks(), surf.get_flags(), surf.get_pitch(), filt)
        entry = self._cache.get(key)
        if entry is not None:
            if entry.surf_ref() is surf:            # тот же объект, id не переиспользован
                self._cache.move_to_end(key)
                return entry.tex
            self._drop_key(key)                     # старую поверхность съел GC
        tex = self.ctx.texture(size, 4)
        try:
            tex.filter = FILTERS[filt] if not isinstance(filt, tuple) else filt
            self._upload(tex, surf)
        except Exception:
            _release(tex)
            raise
        self._cache[key] = _Entry(surf, tex, size, filt)
        self._trim_cache(protect=key)
        return tex

    def update(self, surf):
        """Перезалить изменённую поверхность во все её кэшированные текстуры."""
        for key, entry in list(self._cache.items()):
            if entry.surf_ref() is not surf:
                continue
            order = self._order(surf)
            if entry.size != surf.get_size() or (order is not None and order != entry.tex.swizzle):
                self._drop_key(key)                 # формат/размер изменились — пересоздать
                continue
            try:
                self._upload(entry.tex, surf)
            except Exception:
                self._drop_key(key)
            else:
                self._cache.move_to_end(key)

    def invalidate(self, surf):
        """Убрать из кэша все текстуры этой поверхности (с освобождением)."""
        for key, entry in list(self._cache.items()):
            if entry.surf_ref() is surf:
                self._drop_key(key)

    def _drop_key(self, key, force=False):
        entry = self._cache.get(key)
        if entry is not None and not force and id(entry.tex) in self._pending:
            return                                      # текстура уже в пачке этого кадра
        entry = self._cache.pop(key, None)
        if entry is not None:
            _release(entry.tex)

    def _trim_cache(self, protect=None):
        """LRU-лимит: старые текстуры освобождаются, но не те, что ждут flush."""
        if len(self._cache) <= self.max_textures:
            return
        for key in list(self._cache.keys()):
            if len(self._cache) <= self.max_textures:
                break
            if key == protect:
                continue
            entry = self._cache[key]
            if id(entry.tex) in self._pending:
                continue
            self._drop_key(key)

    # ---------- сбор квадов ----------

    def solid(self, rect, color, blend="alpha", clip=None):
        """Заливка прямоугольника цветом pygame (0..255)."""
        x, y, w, h = _rect4(rect)
        r, g, b, a = _color_rgba(color)
        self._add(self._white, x, y, w, h, 0.0, 0.0, 1.0, 1.0,
                  (r, g, b, a), 0.0, blend, clip)

    def quad(self, tex, dst_rect, src_rect=None, angle=0.0, alpha=255, blend="alpha", clip=None, color=None):
        """Спрайт/квад: tex — текстура из texture() или pygame.Surface.

        dst_rect — (x, y, w, h) в пикселях кадра; src_rect — (x, y, w, h) в пикселях
        текстуры (по умолчанию вся текстура). angle — градусы против часовой стрелки
        вокруг центра dst_rect (как pygame.transform.rotate). alpha — общая альфа
        0..255. blend — alpha/add/add_raw/mult/none; add учитывает альфу источника,
        add_raw — чистое сложение (ONE, ONE). clip — прямоугольник или
        список прямоугольников в координатах кадра, за пределы которых не рисуем.
        """
        if isinstance(tex, pygame.Surface):
            tex = self.texture(tex)
        if not hasattr(tex, "size"):
            raise TypeError("quad: нужна текстура из texture() или pygame.Surface")
        tw, th = tex.size
        if tw <= 0 or th <= 0:
            return
        x, y, w, h = _rect4(dst_rect)
        if src_rect is None:
            sx, sy, sw, sh = 0.0, 0.0, float(tw), float(th)
        else:
            sx, sy, sw, sh = _rect4(src_rect)
        a = max(0.0, min(255.0, float(alpha))) / 255.0
        r, g, b = (1.0, 1.0, 1.0) if color is None else (tuple(color)[0] / 255.0, tuple(color)[1] / 255.0,
                                                         tuple(color)[2] / 255.0)
        self._add(tex, x, y, w, h, sx / tw, sy / th, (sx + sw) / tw, (sy + sh) / th,
                  (r, g, b, a), angle, blend, clip)

    def _add(self, tex, x, y, w, h, u0, v0, u1, v1, tint, angle, blend, clip):
        blend = str(blend).lower()
        if blend not in BLENDS:
            raise ValueError(f"blend: неизвестный режим {blend!r}")
        clip = self._clip(clip)
        if clip == ():                          # обрезка целиком вне кадра
            return

        c = math.cos(math.radians(angle))
        s = math.sin(math.radians(angle))
        cx, cy = x + w * 0.5, y + h * 0.5
        dx, dy = w * 0.5, h * 0.5
        # y растёт вниз, поэтому положительный угол крутит против часовой стрелки на экране
        corners = np.array([
            (cx + (-dx) * c + (-dy) * s, cy - (-dx) * s + (-dy) * c),   # левый верх
            (cx + dx * c + (-dy) * s, cy - dx * s + (-dy) * c),         # правый верх
            (cx + dx * c + dy * s, cy - dx * s + dy * c),               # правый низ
            (cx + (-dx) * c + dy * s, cy - (-dx) * s + dy * c),         # левый низ
        ], np.float32)
        uvs = np.array([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], np.float32)
        order = [0, 1, 2, 0, 2, 3]
        verts = np.empty((VERTICES_PER_QUAD, FLOATS_PER_VERTEX), np.float32)
        verts[:, 0:2] = corners[order]
        verts[:, 2:4] = uvs[order]
        verts[:, 4:8] = tint

        xs, ys = corners[:, 0], corners[:, 1]
        bbox = (float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max()))
        key = (id(tex), blend, clip)
        idx = self._latest.get(key)
        if idx is not None:
            if idx == len(self._batches) - 1:
                # пачка последняя: квад дописывается в конец, порядок смешивания цел
                self._batches[idx].add(verts, bbox)
                self._pending.add(id(tex))
                return
            # более ранняя пачка: переносить квад можно, только если он не пересекается
            # ни с одной пачкой, нарисованной после неё
            if not any(_overlap(b.bbox, bbox) for b in self._batches[idx + 1:]):
                self._batches[idx].add(verts, bbox)
                self._pending.add(id(tex))
                return
        self._batches.append(_Batch(tex, blend, clip))
        self._batches[-1].add(verts, bbox)
        self._latest[key] = len(self._batches) - 1
        self._pending.add(id(tex))

    def _clip(self, clip):
        """Свести обрезку (один прямоугольник или список) к (x0, y0, x1, y1)."""
        if clip is None:
            return None
        if hasattr(clip, "x"):
            rects = (clip,)
        else:
            seq = tuple(clip)
            if len(seq) == 4 and all(isinstance(v, (int, float)) for v in seq):
                rects = (seq,)
            else:
                rects = seq
        x0, y0 = 0, 0
        x1, y1 = self.size
        for r in rects:
            rx, ry, rw, rh = _rect4(r)
            x0 = max(x0, int(math.floor(rx)))
            y0 = max(y0, int(math.floor(ry)))
            x1 = min(x1, int(math.ceil(rx + rw)))
            y1 = min(y1, int(math.ceil(ry + rh)))
        if x1 <= x0 or y1 <= y0:
            return ()
        return (x0, y0, x1, y1)

    # ---------- отрисовка ----------

    def flush(self, fbo=None, viewport=None, clear=None):
        """Нарисовать накопленные квады.

        fbo — moderngl.Framebuffer (None — экран контекста). viewport — (x, y, w, h)
        в пикселях кадра, начало в левом верхнем углу; по умолчанию весь кадр.
        clear — цвет очистки (0..1 или 0..255) или None. После flush буфер квадов пуст,
        scissor выключен; last_draw_calls/last_quads описывают последний кадр.
        """
        ctx = self.ctx
        target = fbo if fbo is not None else ctx.screen
        if target is None:
            raise ValueError("GpuBatch.flush: в standalone-контексте нужен fbo")
        fb_h = target.size[1]
        if viewport is None:
            vx, vy, vw, vh = 0.0, 0.0, float(self.size[0]), float(self.size[1])
        else:
            vx, vy, vw, vh = _rect4(viewport)
        target.use()
        ctx.viewport = (int(vx), int(fb_h - vy - vh), int(vw), int(vh))
        ctx.scissor = None
        if clear is not None:
            target.clear(*_clear_rgba(clear))

        self.prog["u_size"] = (float(self.size[0]), float(self.size[1]))
        self.prog["u_tex"] = 0
        self.prog["u_premul"] = 0.0
        self.last_quads = sum(len(b.parts) for b in self._batches)
        self.last_draw_calls = 0
        if self._batches:
            total = self.last_quads * VERTICES_PER_QUAD
            self._grow(self.last_quads)
            verts = np.empty((total, FLOATS_PER_VERTEX), np.float32)
            draws = []
            offset = 0
            for batch in self._batches:
                first = offset
                for part in batch.parts:
                    n = len(part)
                    verts[offset:offset + n] = part
                    offset += n
                draws.append((batch, first, offset - first))
            self.vbo.write(verts.tobytes())
            for batch, first, count in draws:
                self.prog["u_premul"] = 1.0 if batch.blend in PREMUL_BLENDS else 0.0
                func = BLENDS[batch.blend]
                if func is None:
                    ctx.disable(moderngl.BLEND)
                else:
                    ctx.enable(moderngl.BLEND)
                    ctx.blend_func = func
                if batch.clip is not None:
                    cx0, cy0, cx1, cy1 = batch.clip
                    ctx.scissor = (int(vx + cx0), int(fb_h - vy - cy1),
                                   int(cx1 - cx0), int(cy1 - cy0))
                else:
                    ctx.scissor = None
                batch.tex.use(0)
                self.vao.render(moderngl.TRIANGLES, vertices=count, first=first)
                self.last_draw_calls += 1

        ctx.scissor = None
        ctx.enable(moderngl.BLEND)           # оставляем привычное для 2D состояние
        self._batches.clear()
        self._latest.clear()
        self._pending.clear()
        self._trim_cache()


def _release(obj):
    """Освободить GL-объект, не падая на уже освобождённом."""
    try:
        obj.release()
    except Exception:
        pass
