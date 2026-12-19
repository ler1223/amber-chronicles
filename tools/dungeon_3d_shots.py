"""Снимки и короткие анимации для превью 3D-пробника (`tools/dungeon_3d_poc.py --shots`)."""
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.dungeon_3d_poc import PoC, WIDTH, HEIGHT


def _pil(surf):
    raw = pg.image.tostring(surf, "RGB")
    return Image.frombytes("RGB", surf.get_size(), raw)


def _gif(frames, path, duration=70, size=(720, 450)):
    imgs = []
    for s in frames:
        small = pg.transform.smoothscale(s, size)
        imgs.append(_pil(small).convert("P", palette=Image.ADAPTIVE, colors=160))
    if not imgs:
        return
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=duration, loop=0, optimize=True)


def generate_shots(out_dir, scene_path, shadows=True):
    if not pg.get_init():
        pg.init()
    if not pg.display.get_init():
        pg.display.init()
    if not pg.display.get_surface():
        pg.display.set_mode((1, 1))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    poc = PoC(scene_path, WIDTH, HEIGHT, shadows=shadows)
    st = poc.state
    st.context = None
    st.grid = False
    st.show_controls = False

    def reset():
        st.reset_anim()
        st.context = None
        st.grid = False
        st.yaw = st.yaw_target = 0.0
        st.zoom = st.zoom_target = 61.0
        st.hover = None
        st.hover_cell = None
        st.context = None
        poc.mouse = (-1000, -1000)
        st.frame_dt = 1 / 60
        st.time = 1.0

    def save(name):
        surf = poc.render_world()
        pg.image.save(surf, str(out / name))
        return surf

    # 1. Обзорный кадр
    reset()
    st.time = 1.2
    save("01_overview.png")

    # 2. Повороты камеры на 90/180/270
    for k, ang in enumerate((math.pi / 2, math.pi, 3 * math.pi / 2), 1):
        st.yaw = st.yaw_target = ang
        st.time = 1.2 + k * 0.7
        save(f"0{k + 1}_angle_{int(math.degrees(ang)):03d}.png" if False else f"0{k + 1}_angle_{int(round(math.degrees(ang))):03d}.png")

    # 3. GIF плавного поворота 360°
    frames = []
    for i in range(30):
        st.yaw = st.yaw_target = i * math.tau / 30
        st.time += 0.06
        frames.append(poc.render_world())
    _gif(frames, str(out / "rotation.gif"), duration=68)
    st.yaw = st.yaw_target = 0.0

    # 4. Секрет: подсказка и находка
    reset()
    st.context = "secret"
    st.time = 1.2
    save("06_secret_prompt.png")
    st.context = None
    st.interact("secret")
    for _ in range(40):
        st.update(0.03)
    save("07_secret_found.png")

    # 5. Масло: подсказка, пожар, опалённая арка
    reset()
    st.context = "oil"
    st.time = 1.2
    save("08_oil_prompt.png")
    st.context = None
    st.interact("oil")
    for _ in range(16):
        st.update(0.03)
    save("09_oil_fire.png")
    for _ in range(110):
        st.update(0.04)
    st.toast_t = 0.0
    st.time += 0.4
    save("10_oil_after.png")

    # 6. Тактическая сетка и подсказки: клетки из walk_grid + предпросмотр пути
    reset()
    st.grid = True
    st.context = None
    st.hover_cell = (7, 3)
    st.time = 1.4
    save("11_tactical_grid.png")
    st.grid = False

    # 6b. Строго клеточное движение: клик по клетке, шаги между центрами и довод к центру
    reset()
    st.grid = True
    st.context = None
    st.time = 1.4
    goal = (7, 3)
    assert st.request_path(goal), "path preview goal must be reachable"
    step_frames = []
    saved_mid = False
    for i in range(120):
        st.update(0.03)
        surf = poc.render_world()
        step_frames.append(surf)
        if not saved_mid and st.stepping is not None and st.stepping["t"] > 0.06 and i > 0:
            pg.image.save(surf, str(out / "15_cell_step_mid.png"))
            saved_mid = True
        if st.stepping is None and not st.path and i >= 16:
            for _ in range(10):
                step_frames.append(poc.render_world())
            break
    _gif(step_frames, str(out / "14_cell_movement.gif"), duration=48)
    st.hover_cell = goal
    save("16_cell_path_done.png")
    st.grid = False

    # 7. Атака: серия кадров и GIF
    reset()
    st.time = 1.2
    st.start_attack()
    hit_frames = []
    for i in range(44):
        st.update(0.03)
        surf = poc.render_world()
        if 2 <= i <= 41:
            hit_frames.append(surf)
        if i == 24:
            pg.image.save(surf, str(out / "12_combat_hit.png"))
        if i == 10:
            pg.image.save(surf, str(out / "12_combat_cast.png"))
    _gif(hit_frames, str(out / "attack.gif"), duration=50)
    # Полная анимация атаки (короткая)
    # (оставляем только GIF удара, чтобы не раздувать превью)

    # 8. Кадр с подсказкой и управлением для интерактивного запуска
    reset()
    st.show_controls = True
    st.grid = True
    st.context = "oil"
    st.time = 1.2
    save("13_controls.png")

    print("SHOTS saved to", out)


if __name__ == "__main__":
    generate_shots(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "previews" / "dungeon_3d_poc_2026_12_17"),
                   ROOT / "assets" / "vfx" / "dungeon_poc.json")
