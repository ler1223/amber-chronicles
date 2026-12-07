"""GPU-батчер ui/gpu_batch.py: загрузка текстур, поворот, альфа, blend и обрезка.

Тесты идут на standalone-контексте: окно и SDL-видеодрайвер не нужны.
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402
import pytest  # noqa: E402

pygame.init()
moderngl = pytest.importorskip("moderngl")

from ui.gpu_batch import GpuBatch  # noqa: E402

SIZE = 64


@pytest.fixture
def ctx():
    try:
        ctx = moderngl.create_standalone_context(require=330)
    except Exception as exc:                # на машине без OpenGL 3.3 тесты бессмысленны
        pytest.skip(f"нет standalone OpenGL 3.3: {exc}")
    yield ctx
    ctx.release()


@pytest.fixture
def fbo(ctx):
    target = ctx.texture((SIZE, SIZE), 4)
    fb = ctx.framebuffer([target])
    yield fb
    fb.release()
    target.release()


def make(ctx, size=SIZE, **kwargs):
    return GpuBatch(ctx, (size, size), **kwargs)


def pixel(data, x, y, size=SIZE):
    """Пиксель из fbo.read(): строки читаются снизу вверх, координаты — как на экране."""
    i = ((size - 1 - y) * size + x) * 4
    return tuple(data[i:i + 4])


def close(rgba, want, tol=3):
    return all(abs(a - b) <= tol for a, b in zip(rgba, want))


def test_texture_swizzle_nearest_and_alpha(ctx, fbo):
    """BGRA-память pygame разворачивается swizzle, альфа поверхности не теряется."""
    surf = pygame.Surface((2, 2), pygame.SRCALPHA)
    surf.set_at((0, 0), (255, 0, 0, 255))
    surf.set_at((1, 0), (0, 255, 0, 255))
    surf.set_at((0, 1), (0, 0, 255, 255))
    surf.set_at((1, 1), (255, 255, 0, 128))
    b = make(ctx)
    tex = b.texture(surf, filter="nearest")
    assert tex.filter == (moderngl.NEAREST, moderngl.NEAREST)
    b.quad(tex, (0, 0, SIZE, SIZE), blend="none")
    b.flush(fbo, clear=(0, 0, 0, 0))
    data = fbo.read(components=4)
    assert pixel(data, 8, 8) == (255, 0, 0, 255)
    assert pixel(data, 56, 8) == (0, 255, 0, 255)
    assert pixel(data, 8, 56) == (0, 0, 255, 255)
    assert pixel(data, 56, 56) == (255, 255, 0, 128)


def test_linear_filter_is_parameter(ctx, fbo):
    """NEAREST/LINEAR — разные кэшированные текстуры; LINEAR честно смешивает края."""
    surf = pygame.Surface((2, 1), pygame.SRCALPHA)
    surf.set_at((0, 0), (255, 0, 0, 255))
    surf.set_at((1, 0), (0, 0, 255, 255))
    b = make(ctx)
    near = b.texture(surf, filter="nearest")
    lin = b.texture(surf, filter="linear")
    assert near is not lin
    assert lin.filter == (moderngl.LINEAR, moderngl.LINEAR)
    assert b.cache_size() == 2
    b.quad(lin, (0, 0, SIZE, SIZE))
    b.flush(fbo, clear=(0, 0, 0, 0))
    r, g, bl, a = pixel(fbo.read(components=4), 32, 32)
    assert 100 <= r <= 155 and 100 <= bl <= 155 and g < 10 and a > 250


def test_alpha_blending_texture_and_quad_alpha(ctx, fbo):
    """Полупрозрачная текстура ложится на фон, общая альфа квада её дополнительно гасит."""
    surf = pygame.Surface((4, 4), pygame.SRCALPHA)
    surf.fill((200, 50, 25, 128))
    b = make(ctx)
    b.quad(b.texture(surf), (0, 0, SIZE, SIZE))
    b.flush(fbo, clear=(0, 0, 255, 255))
    r, g, bl, a = pixel(fbo.read(components=4), 32, 32)
    assert close((r, g, bl), (100, 25, 140), 3)
    assert abs(a - 191) <= 2

    white = pygame.Surface((2, 2), pygame.SRCALPHA)
    white.fill((255, 255, 255, 255))
    b2 = make(ctx)
    b2.quad(b2.texture(white), (0, 0, SIZE, SIZE), alpha=128)
    b2.flush(fbo, clear=(0, 0, 0, 255))
    assert close(pixel(fbo.read(components=4), 32, 32), (128, 128, 128, 191), 2)


def test_add_and_mult_blends(ctx, fbo):
    b = make(ctx)
    b.solid((0, 0, 32, SIZE), (100, 0, 0, 255), blend="add")
    b.solid((0, 0, 32, SIZE), (100, 0, 0, 255), blend="add")
    b.flush(fbo, clear=(0, 0, 0, 255))
    assert close(pixel(fbo.read(components=4), 8, 32), (200, 0, 0, 255), 2)

    red = pygame.Surface((2, 2), pygame.SRCALPHA)
    red.fill((255, 0, 0, 255))
    b = make(ctx)
    b.quad(b.texture(red), (0, 0, SIZE, SIZE), alpha=128, blend="add")
    b.flush(fbo, clear=(0, 0, 0, 255))
    assert close(pixel(fbo.read(components=4), 32, 32), (128, 0, 0, 255), 2)

    b = make(ctx)
    b.quad(b.texture(red), (0, 0, SIZE, SIZE), alpha=128, blend="add_raw")
    b.flush(fbo, clear=(0, 0, 0, 255))
    assert close(pixel(fbo.read(components=4), 32, 32), (255, 0, 0, 255), 2)

    b = make(ctx)
    b.solid((0, 0, 32, SIZE), (128, 128, 128, 255), blend="mult")
    b.solid((32, 0, 32, SIZE), (64, 64, 64, 255), blend="mult")
    b.flush(fbo, clear=(255, 255, 255, 255))
    data = fbo.read(components=4)
    assert close(pixel(data, 8, 32), (128, 128, 128, 255), 2)
    assert close(pixel(data, 40, 32), (64, 64, 64, 255), 2)


def test_native_proxy_blits_passes_source_area():
    """Прокси native не должен игнорировать area: иначе веер блистера рисуется копиями."""
    from ui.gpu_canvas import _NativeProxy

    class Spy:
        def __init__(self):
            self.calls = []

        def _blit_surface(self, src, pos, area, flags, scaled=True):
            self.calls.append((pos, area, flags))
            return None

    cap = pygame.Surface((40, 10), pygame.SRCALPHA)
    spy = Spy()
    _NativeProxy(spy).blits([
        (cap, (100, 50), (0, 0, 4, 10)),
        (cap, (104, 50), (4, 0, 4, 10), pygame.BLEND_RGBA_ADD),
    ], doreturn=False)
    assert spy.calls == [
        ((100, 50), (0, 0, 4, 10), 0),
        ((104, 50), (4, 0, 4, 10), pygame.BLEND_RGBA_ADD),
    ]


def test_none_blend_overwrites(ctx, fbo):
    b = make(ctx)
    b.solid((0, 0, SIZE, SIZE), (255, 0, 0, 255))
    b.solid((16, 16, 32, 32), (0, 255, 0, 255), blend="none")
    b.flush(fbo, clear=(0, 0, 0, 255))
    data = fbo.read(components=4)
    assert pixel(data, 32, 32) == (0, 255, 0, 255)
    assert pixel(data, 4, 32) == (255, 0, 0, 255)


def test_rotation_and_src_rect(ctx, fbo):
    """Поворот на 90° против часовой: правый край текстуры уходит вверх."""
    surf = pygame.Surface((2, 1), pygame.SRCALPHA)
    surf.set_at((0, 0), (255, 0, 0, 255))
    surf.set_at((1, 0), (0, 255, 0, 255))
    b = make(ctx)
    tex = b.texture(surf, filter="nearest")
    b.quad(tex, (12, 27, 40, 10), angle=90)
    b.flush(fbo, clear=(0, 0, 0, 0))
    data = fbo.read(components=4)
    assert pixel(data, 32, 18)[:3] == (0, 255, 0)
    assert pixel(data, 32, 46)[:3] == (255, 0, 0)
    assert pixel(data, 20, 32)[3] == 0
    assert pixel(data, 44, 32)[3] == 0


def test_src_rect_selects_atlas_cell(ctx, fbo):
    surf = pygame.Surface((4, 1), pygame.SRCALPHA)
    for i, color in enumerate(((255, 0, 0, 255), (0, 255, 0, 255),
                               (0, 0, 255, 255), (255, 255, 0, 255))):
        surf.set_at((i, 0), color)
    b = make(ctx)
    b.quad(b.texture(surf, filter="nearest"), (0, 0, SIZE, SIZE), src_rect=(2, 0, 1, 1), blend="none")
    b.flush(fbo, clear=(0, 0, 0, 0))
    assert pixel(fbo.read(components=4), 32, 32) == (0, 0, 255, 255)


def test_clip_and_viewport_use_frame_coordinates(ctx, fbo):
    b = make(ctx)
    b.solid((0, 0, SIZE, SIZE), (255, 0, 0, 255), clip=(16, 16, 32, 16))
    b.flush(fbo, clear=(0, 0, 0, 0))
    data = fbo.read(components=4)
    assert pixel(data, 20, 20) == (255, 0, 0, 255)
    assert pixel(data, 20, 40)[3] == 0          # ниже clip
    assert pixel(data, 20, 8)[3] == 0           # выше clip
    assert pixel(data, 52, 20)[3] == 0          # правее clip

    b.solid((0, 0, SIZE, SIZE), (255, 255, 255, 255))
    b.flush(fbo, viewport=(16, 16, 32, 32), clear=(0, 0, 0, 0))
    data = fbo.read(components=4)
    assert pixel(data, 32, 32) == (255, 255, 255, 255)
    assert pixel(data, 8, 8)[3] == 0
    assert pixel(data, 52, 52)[3] == 0


def test_texture_cache_identity_update_and_invalidate(ctx, fbo):
    surf = pygame.Surface((4, 4), pygame.SRCALPHA)
    surf.fill((255, 0, 0, 255))
    b = make(ctx)
    tex = b.texture(surf)
    assert b.texture(surf) is tex
    assert b.cache_size() == 1

    b.quad(tex, (0, 0, SIZE, SIZE))
    b.flush(fbo, clear=(0, 0, 0, 0))
    assert pixel(fbo.read(components=4), 32, 32)[:3] == (255, 0, 0)

    surf.fill((0, 255, 0, 255))                 # содержимое изменилось без нового id
    b.quad(tex, (0, 0, SIZE, SIZE))
    b.flush(fbo, clear=(0, 0, 0, 0))
    assert pixel(fbo.read(components=4), 32, 32)[:3] == (255, 0, 0)   # кэш ещё старый

    b.update(surf)
    assert b.texture(surf) is tex
    b.quad(tex, (0, 0, SIZE, SIZE))
    b.flush(fbo, clear=(0, 0, 0, 0))
    assert pixel(fbo.read(components=4), 32, 32)[:3] == (0, 255, 0)

    b.invalidate(surf)
    assert b.cache_size() == 0
    new_tex = b.texture(surf)
    b.quad(new_tex, (0, 0, SIZE, SIZE))
    b.flush(fbo, clear=(0, 0, 0, 0))
    assert pixel(fbo.read(components=4), 32, 32)[:3] == (0, 255, 0)


def test_texture_cache_limit_and_resize(ctx):
    b = make(ctx, max_textures=2)
    surfs = []
    textures = []
    for i in range(3):
        surf = pygame.Surface((4 + i, 4), pygame.SRCALPHA)
        surfs.append(surf)
        textures.append(b.texture(surf))
    assert b.cache_size() == 2
    assert b.texture(surfs[0]) is not textures[0]       # самая старая вытеснена и пересоздана
    assert b.cache_size() == 2

    b.resize((32, 32))
    assert b.size == (32, 32)
    assert b.cache_size() == 0                          # resize освобождает кэш
    small = ctx.texture((32, 32), 4)
    fb = ctx.framebuffer([small])
    try:
        b.solid((0, 0, 32, 32), (0, 0, 255, 255))
        b.flush(fb, clear=(0, 0, 0, 0))
        assert pixel(fb.read(components=4), 16, 16, size=32) == (0, 0, 255, 255)
    finally:
        fb.release()
        small.release()


def test_batches_by_texture_without_breaking_order(ctx, fbo):
    red = pygame.Surface((4, 4), pygame.SRCALPHA)
    red.fill((255, 0, 0, 255))
    green = pygame.Surface((4, 4), pygame.SRCALPHA)
    green.fill((0, 255, 0, 255))
    b = make(ctx)
    tr = b.texture(red)
    tg = b.texture(green)

    b.quad(tr, (0, 0, 16, SIZE))
    b.quad(tg, (16, 0, 16, SIZE))
    b.quad(tr, (32, 0, 16, SIZE))
    b.flush(fbo, clear=(0, 0, 0, 0))
    assert b.last_quads == 3
    assert b.last_draw_calls == 2                       # красные квады слиты в одну пачку
    data = fbo.read(components=4)
    assert pixel(data, 8, 32)[:3] == (255, 0, 0)
    assert pixel(data, 24, 32)[:3] == (0, 255, 0)
    assert pixel(data, 40, 32)[:3] == (255, 0, 0)

    # Пересекающиеся квады нельзя переставлять: верхним должен остаться последний.
    b.quad(tr, (0, 0, SIZE, SIZE))
    b.quad(tg, (0, 0, SIZE, SIZE))
    b.quad(tr, (0, 0, SIZE, SIZE))
    b.flush(fbo, clear=(0, 0, 0, 0))
    assert b.last_draw_calls == 3
    assert pixel(fbo.read(components=4), 32, 32)[:3] == (255, 0, 0)
