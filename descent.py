"""«Спуск» — прототип карточного рогалика (docs/descent.md). Отдельно от экспедиции (main.py).

python descent.py               — играть: Наёмник спускается по этажам подземелья (карта этажа, бои, костёр, торговец)
python descent.py --seed 5      — те же раздачи
python descent.py --window      — в окне (по умолчанию — во весь экран; F11 / Alt+Enter — переключить)
python descent.py --cpu         — без OpenGL, запасной CPU-путь
python descent.py --sandbox     — полигон: выбрать героя, колоду и противников для тестового боя
python descent.py --screenshot out.png [--seconds 2]  — без окна: кадр боя

Бой: тяните карту на цель — ЛКМ основное применение (за энергию), ПКМ простое (бесплатно: шаг, слабый удар, малая
защита); или клик по карте, затем по цели. Space — конец хода. Наведите на врага — его намерение и ход.
Карта этажа: клик по узлу или 1–3, D — колода. Esc — назад/пауза с выходом из забега или игры;
в бою Esc только закрывает чтение и снимает выбор — выйти из боя нельзя.
"""
import argparse
import gc
import os

parser = argparse.ArgumentParser()
parser.add_argument("--seed", type=int, default=None)
parser.add_argument("--screenshot")
parser.add_argument("--seconds", type=float, default=2.0)
parser.add_argument("--window", action="store_true")
parser.add_argument("--cpu", action="store_true", help="без OpenGL (запасной путь)")
parser.add_argument("--sandbox", action="store_true", help="полигон: выбрать героя, колоду и противников")
args = parser.parse_args()
if args.screenshot:
    os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from ui import theme as T  # noqa: E402


def main():
    pygame.init()
    pygame.display.set_caption("Спуск — прототип")
    from deck import gfx as G
    from ui import audio, settings
    settings.load()                                  # качество моделек (M на карте этажа) и прочее — с прошлого раза
    if not args.screenshot:
        audio.start()                                # тихий фон; громкость — F10 в игре
    full = not args.window and not args.screenshot

    def render_size(w, h, max_w=1920):
        """Внутреннее разрешение кадра: не шире 1920 — дальше SDL растягивает без затрат CPU."""
        if w <= max_w:
            return w, h
        k = max_w / w
        return max_w, max(1, round(h * k))

    def open_window(full):
        """Во весь экран — кадр не шире 1920 и растягивается SDL: на 2K/4K это в разы дешевле."""
        if full:
            w, h = render_size(*pygame.display.get_desktop_sizes()[0])
            try:
                return pygame.display.set_mode((w, h), pygame.FULLSCREEN | pygame.SCALED, vsync=1)
            except pygame.error:                   # старый SDL/драйвер без масштабирования — родное разрешение
                return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        return pygame.display.set_mode((T.SCREEN_W, T.SCREEN_H), pygame.RESIZABLE)

    from ui.present import Presenter
    from ui import display as DISP

    class WindowView:
        """Окно → логический холст (1280×800 или шире на 16:9/21:9): без полей и растяжения."""

        def __init__(self):
            self.logical = (T.SCREEN_W, T.SCREEN_H)

        def size(self):
            try:
                return pygame.display.get_window_size()
            except pygame.error:
                return pygame.display.get_surface().get_size()

        def view(self):
            w, h = self.size()
            lw, lh = self.logical
            k = min(w / lw, h / lh)
            vw, vh = max(1, round(lw * k)), max(1, round(lh * k))
            return (w - vw) // 2, (h - vh) // 2, vw, vh

        def to_logical(self, pos):
            x, y, vw, vh = self.view()
            lw, lh = self.logical
            return ((pos[0] - x) * lw / vw, (pos[1] - y) * lh / vh)

        def rel_scale(self):
            _, _, vw, vh = self.view()
            lw, lh = self.logical
            return lw / vw, lh / vh

    view = WindowView()
    screen = canvas = presenter = None
    if not args.screenshot and not args.cpu:
        def setup_gl(full):
            flags = pygame.OPENGL | pygame.DOUBLEBUF | (pygame.FULLSCREEN if full else pygame.RESIZABLE)
            fps = int(settings.SETTINGS.get("fps_limit", 144) or 0)
            vsync = 1 if fps == 60 else 0        # 144/без лимита — без привязки к 60 Гц
            window = pygame.display.set_mode((0, 0) if full else (T.SCREEN_W, T.SCREEN_H), flags, vsync=vsync)
            p = Presenter(window, use_gl=True, window=True, wide=True)
            if p.gl is None:
                raise RuntimeError("контекст OpenGL не создан")
            try:                                    # тёмный кадр на время загрузки — без белой/синей вспышки
                ctx = p.gl.ctx
                ctx.screen.use()
                ctx.clear(T.BG[0] / 255, T.BG[1] / 255, T.BG[2] / 255, 1.0)
                pygame.display.flip()
            except Exception:
                pass
            view.logical = p.size
            DISP.CURRENT = view
            return window, p

        try:
            screen, presenter = setup_gl(full)
        except Exception as exc:                    # нет GL/драйвера — прежний CPU-путь
            print(f"OpenGL недоступен ({exc}), рисую без него")
            pygame.display.quit()
            pygame.display.init()
            pygame.display.set_caption("Спуск — прототип")
            screen = open_window(full)
            canvas = G.Canvas(screen)
    else:
        screen = open_window(False if args.screenshot else full)
        canvas = G.Canvas(screen)

    from deck.game import DescentGame
    from deck import save as SV
    game = DescentGame(seed=args.seed, save_path=None if args.screenshot else SV.PATH)   # забег сохраняется сам
    if args.sandbox:
        game.open_sandbox()
    gc.disable()                                     # кадровый цикл не должен ловить паузы сборщика
    gc.collect()
    last_scene = game.scene
    clock = pygame.time.Clock()
    t = 0.0
    while True:
        fps_limit = int(settings.SETTINGS.get("fps_limit", 144) or 0)
        dt = min(0.05, clock.tick(fps_limit) / 1000.0)
        t += dt
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit()
                return
            if ev.type == pygame.KEYDOWN and (ev.key == pygame.K_F11 or
                                              (ev.key == pygame.K_RETURN and ev.mod & pygame.KMOD_ALT)):
                full = not full
                if presenter is not None:
                    try:
                        screen, presenter = setup_gl(full)
                    except Exception:
                        pygame.display.quit()
                        pygame.display.init()
                        pygame.display.set_caption("Спуск — прототип")
                        screen = open_window(full)
                        canvas = G.Canvas(screen)
                        presenter = None
                else:
                    screen = open_window(full)
                    canvas = G.Canvas(screen)
                continue
            if presenter is None and ev.type in (pygame.VIDEORESIZE, pygame.WINDOWSIZECHANGED):
                screen = pygame.display.get_surface()
                canvas = G.Canvas(screen)
                continue
            if hasattr(ev, "pos"):                          # мышь — в логические координаты 1280×800
                d = dict(ev.dict)
                if presenter is not None:
                    d["pos"] = tuple(int(v) for v in view.to_logical(ev.pos))
                    if "rel" in d:
                        kx, ky = view.rel_scale()
                        d["rel"] = (int(d["rel"][0] * kx), int(d["rel"][1] * ky))
                else:
                    d["pos"] = tuple(int(v) for v in G.to_logical(canvas, ev.pos))
                    if "rel" in d:
                        d["rel"] = (int(d["rel"][0] / canvas.S), int(d["rel"][1] / canvas.S))
                ev = pygame.event.Event(ev.type, d)
            game.handle(ev)
            if game.quit_requested:
                pygame.quit()
                return
        if getattr(game, "fps_changed", False):          # настройка в паузе: пересоздать окно ради vsync
            game.fps_changed = False
            if presenter is not None:
                try:
                    screen, presenter = setup_gl(full)
                except Exception:
                    pygame.display.quit()
                    pygame.display.init()
                    pygame.display.set_caption("Спуск — прототип")
                    screen = open_window(full)
                    canvas = G.Canvas(screen)
                    presenter = None
            else:
                screen = open_window(full)
                canvas = G.Canvas(screen)
        game.update(dt)
        audio.update()
        if game.scene is not last_scene:              # смена сцены — безопасный момент для полной сборки
            gc.collect()
            last_scene = game.scene
        if presenter is not None:
            presenter.frame(game)
        else:
            screen.fill((10, 8, 6))
            with G.native(canvas):
                game.draw(canvas)
        pygame.display.flip()
        if args.screenshot and t >= args.seconds:
            pygame.image.save(screen, args.screenshot)
            pygame.quit()
            return


if __name__ == "__main__":
    main()
