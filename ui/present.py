"""Вывод кадра: через OpenGL (частицы, bloom, вспышки на видеокарте) или напрямую pygame (без шейдеров).

Сцена с эффектами (бой) умеет draw_layers(земля, интерфейс, юниты) и отдаёт vfx; остальные экраны — просто draw(surf).
Логический холст подстраивается под окно (ui/layout.py): на ультрашироком экране он шире 1280, и сцены рисуют
интерфейс по всей ширине. Экраны со сложной фиксированной вёрсткой помечены stage = True: они рисуются в
координатах 1280×800 и ставятся по центру, а поля заполняются размытой копией сцены (без чёрных полос и
«призрачного» меню).
"""
import pygame

from ui import layout as L
from ui import theme as T


def side_frames(w, h):
    """Фон полей вокруг колонки 1280: тёмное дерево с досками, янтарная кайма у колонки, ромбики, виньетка."""
    surf = pygame.Surface((w, h))
    surf.fill((16, 12, 9))
    ox = L.content_ox(w)
    if ox <= 0:
        return surf
    for side in (0, 1):
        x0 = 0 if side == 0 else ox + L.BASE_W
        for i in range(0, ox, 46):                    # доски
            r = pygame.Rect(x0 + i, 0, min(46, ox - i), h)
            k = 0.85 + 0.15 * ((i // 46) % 3) / 2
            pygame.draw.rect(surf, (int(34 * k), int(25 * k), int(18 * k)), r)
            pygame.draw.line(surf, (12, 9, 7), (r.x, 0), (r.x, h), 2)
            for y in range(40 + (i * 7) % 90, h, 160):    # сучки и гвозди
                pygame.draw.circle(surf, (24, 17, 12), (r.centerx, y), 3)
        for k in range(24):                           # тень к колонке
            a = int(150 * (1 - k / 24))
            sh = pygame.Surface((1, h), pygame.SRCALPHA)
            sh.fill((0, 0, 0, a))
            x = ox - 1 - k if side == 0 else ox + L.BASE_W + k
            surf.blit(sh, (x, 0))
        edge = ox - 4 if side == 0 else ox + L.BASE_W + 1
        pygame.draw.rect(surf, (40, 28, 18), (edge, 0, 4, h))
        pygame.draw.line(surf, T.AMBER_DIM, (edge + (3 if side == 0 else 0), 0), (edge + (3 if side == 0 else 0), h), 2)
        cx = edge + 2
        for y in range(60, h, 120):                   # янтарные ромбики по кайме
            pygame.draw.polygon(surf, T.AMBER, [(cx, y - 6), (cx + 5, y), (cx, y + 6), (cx - 5, y)])
            pygame.draw.polygon(surf, (90, 60, 30), [(cx, y - 6), (cx + 5, y), (cx, y + 6), (cx - 5, y)], 1)
    return surf


class Presenter:
    def __init__(self, screen, use_gl=True, window=True, wide=False):
        self.screen = screen
        self.window = window
        self.wide = wide
        self.size = self._target_size() if wide else (T.SCREEN_W, T.SCREEN_H)
        self.ui_size = self._native_size() if wide else self.size
        self.gl = None
        if use_gl:
            try:
                from ui.gl_renderer import GLRenderer
                self.gl = GLRenderer(self.size, window=window, ui_size=self.ui_size)
            except Exception as exc:          # нет moderngl/драйвера — работаем без шейдеров
                print(f"OpenGL недоступен ({exc}), рисую без него")
                self.gl = None
        self.world = self.ui = self.units = self.canvas = None
        self.ui_canvas = None
        self.ui_static_canvas = None
        if self.gl and wide:
            try:
                from ui.gpu_batch import GpuBatch
                from ui.gpu_canvas import GpuCanvas
                self.ui_batch = GpuBatch(self.gl.ctx, target_size=self.ui_size, max_textures=4096)
                self.ui_canvas = GpuCanvas(self.ui_batch, self.ui_size, self.size[0], self.size[1])
                self.ui_static_batch = GpuBatch(self.gl.ctx, target_size=self.ui_size, max_textures=512)
                self.ui_static_canvas = GpuCanvas(self.ui_static_batch, self.ui_size, self.size[0], self.size[1])
            except Exception as exc:
                print(f"GPU UI недоступен ({exc}), рисую интерфейс текстурой")
                self.ui_canvas = self.ui_static_canvas = None
        self.stage = None
        self._stage_amb = None
        self._stage_tick = 0
        self._alloc()

    # ---------- поверхности ----------

    def _native_size(self):
        try:
            w, h = pygame.display.get_window_size()
        except pygame.error:
            w, h = T.SCREEN_W, T.SCREEN_H
        if w < 8 or h < 8:                       # свёрнутое окно: не пересоздаём текстуры в 1×1
            if hasattr(self, "ui_size"):
                return self.ui_size
            try:
                return pygame.display.get_desktop_sizes()[0]
            except (pygame.error, IndexError):
                return T.SCREEN_W, T.SCREEN_H
        return w, h

    def _target_size(self):
        """Логический холст по окну: высота та же, ширина — под 16:10, 16:9, 21:9. Без полей и растяжения."""
        w, h = self._native_size()
        rw = max(T.SCREEN_W, min(L.MAX_W, round(T.SCREEN_H * max(1, w) / max(1, h))))
        return rw, T.SCREEN_H

    def _alloc(self):
        if self.gl:
            self.world = pygame.Surface(self.size)
            self.units = pygame.Surface(self.size, pygame.SRCALPHA)
            self.ui = pygame.Surface(self.ui_size, pygame.SRCALPHA)
            self.ui_static = pygame.Surface(self.ui_size, pygame.SRCALPHA)
        else:
            self.canvas = pygame.Surface(self.size)
            self.ui_static = None
        self.stage = pygame.Surface((L.BASE_W, L.BASE_H))
        self._stage_amb = None
        self._stage_tick = 0

    def resize(self):
        """Логический холст изменился (окно потянули/полный экран): новые поверхности и FBO."""
        size = self._target_size() if self.wide else (T.SCREEN_W, T.SCREEN_H)
        ui_size = self._native_size() if self.wide else size
        if size == self.size and ui_size == self.ui_size:
            return
        self.size, self.ui_size = size, ui_size
        if self.gl:
            self.gl.resize(*size)
            self.gl.resize_ui(*ui_size)
        self._alloc()
        if self.ui_canvas is not None:
            self.ui_canvas.set_layout(self.size[0], 800)
            self.ui_canvas.resize_batch(self.ui_size)
            self.ui_static_canvas.set_layout(self.size[0], 800)
            self.ui_static_canvas.resize_batch(self.ui_size)

    def _ensure_size(self):
        size = self._target_size() if self.wide else (T.SCREEN_W, T.SCREEN_H)
        ui_size = self._native_size() if self.wide else size
        if size != self.size or ui_size != self.ui_size:
            self.size, self.ui_size = size, ui_size
            if self.gl:
                self.gl.resize(*size)
                self.gl.resize_ui(*ui_size)
            self._alloc()
            if self.ui_canvas is not None:
                self.ui_canvas.set_layout(self.size[0], 800)
                self.ui_canvas.resize_batch(self.ui_size)
                self.ui_static_canvas.set_layout(self.size[0], 800)
                self.ui_static_canvas.resize_batch(self.ui_size)

    def _ambient(self, canvas, w, h):
        """Размытая приглушённая копия кадра — фон в полях, без читаемых «призраков» интерфейса."""
        small = pygame.transform.smoothscale(canvas, (max(1, w // 18), max(1, h // 18)))
        amb = pygame.transform.smoothscale(small, (w, h))
        amb.fill((56, 58, 68), special_flags=pygame.BLEND_RGB_MULT)
        return amb

    def _stage_background(self):
        """Поля stage-экрана на широком окне: статичные боковые рамки «тёмное дерево и янтарь» (без копии сцены)."""
        size = self.size
        if self._stage_amb is None or self._stage_amb.get_size() != size:
            self._stage_amb = side_frames(*size)
        return self._stage_amb

    # ---------- кадр ----------

    def frame(self, scene):
        from ui import display
        self._ensure_size()
        disp = display.CURRENT if self.window else None
        if disp is not None and self.wide and hasattr(disp, "logical"):
            disp.logical = self.size
        stage = getattr(scene, "stage", False)

        if stage:
            with T.design():
                scene.draw(self.stage)
            ox = (self.size[0] - self.stage.get_width()) // 2
            bg = self._stage_background()
            if self.gl:
                self.world.blit(bg, (0, 0))
                self.world.blit(self.stage, (ox, 0))
                if disp is not None:
                    self.gl.view = disp.view()
                    self.gl.window_size = disp.size()
                self.gl.render(self.world)
                return
            screen = pygame.display.get_surface() or self.screen
            self.screen = screen
            if disp is None or disp.view() == (0, 0, T.SCREEN_W, T.SCREEN_H):
                screen.blit(bg, (0, 0))
                screen.blit(self.stage, (ox, 0))
                return
            self.canvas.blit(bg, (0, 0))
            self.canvas.blit(self.stage, (ox, 0))
            self._blit_cpu(screen, disp)
            return

        if not self.gl:
            screen = pygame.display.get_surface() or self.screen
            self.screen = screen
            if disp is None or disp.view() == (0, 0, T.SCREEN_W, T.SCREEN_H):
                scene.draw(screen)
                return
            scene.draw(self.canvas)
            self._blit_cpu(screen, disp)
            return
        if disp is not None:
            self.gl.view = disp.view()
            self.gl.window_size = disp.size()
        if getattr(scene, "layered", hasattr(scene, "draw_layers")):
            ui_target = self.ui_canvas if self.ui_canvas is not None else self.ui
            if self.ui_canvas is None and not getattr(scene, "ui_self_cleared", False):
                self.ui.fill((0, 0, 0, 0))
            static_target = self.ui_static_canvas if self.ui_canvas is not None else self.ui_static
            scene.draw_layers(self.world, ui_target, self.units, static_target)
            plane = scene.plane() if hasattr(scene, "plane") else None
            glow = scene.glow_layer() if hasattr(scene, "glow_layer") else None
            lab = scene.lab_frame() if hasattr(scene, "lab_frame") else None
            pix = scene.gpu_particles() if hasattr(scene, "gpu_particles") else None
            self.gl.render(self.world, scene.vfx, None if self.ui_canvas is not None else self.ui, self.units,
                           plane=plane, glow=glow, lab=lab, pix=pix,
                           upload_world=getattr(scene, "world_dirty", True),
                           upload_ui=getattr(scene, "ui_dirty", True),
                           upload_units=getattr(scene, "units_dirty", True),
                           ui_static=None if self.ui_canvas is not None else self.ui_static,
                           upload_ui_static=getattr(scene, "ui_static_dirty", True),
                           gpu_ui=self.ui_canvas,
                           gpu_ui_static=self.ui_static_canvas,
                           update_gpu_ui=getattr(scene, "ui_dirty", True),
                           update_gpu_ui_static=getattr(scene, "ui_static_dirty", True))
        else:
            from deck import gfx as G
            inner = getattr(scene, "scene", None)
            if self.ui_canvas is not None:
                if getattr(inner, "gpu_ui", True):
                    self.ui_canvas.set_layout(self.size[0], 800)
                    with G.native(self.ui_canvas):
                        scene.draw(self.ui_canvas)
                    self.gl.render_ui_only(self.ui_canvas)
                    return
                canvas = G.Canvas(self.ui)            # нативный CPU-холст: без растяжения текста
                canvas.set_layout(self.size[0], 800)
                with G.native(canvas):
                    scene.draw(canvas)
                self.gl.render_ui_surface(self.ui)
                return
            canvas = G.Canvas(self.world)
            canvas.set_layout(*self.size)
            scene.draw(canvas)
            self.gl.render(self.world)

    def _blit_cpu(self, screen, disp):
        """Кадр логического холста → окно: поля размытым фоном, кадр по центру."""
        x, y, w, h = disp.view()
        sw, sh = screen.get_size()
        if (x, y, w, h) != (0, 0, sw, sh):
            screen.blit(self._ambient(self.canvas, sw, sh), (0, 0))
        # вверх — чёткие пиксели, вниз (маленькое окно) — сглаживание, чтобы текст читался
        scale = pygame.transform.scale if w >= T.SCREEN_W else pygame.transform.smoothscale
        screen.blit(scale(self.canvas, (w, h)), (x, y))

    def snapshot(self):
        """Текущий кадр как Surface (для скриншота)."""
        return self.gl.read() if self.gl and not self.gl.window else self.screen.copy()
