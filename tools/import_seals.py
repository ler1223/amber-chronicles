"""Нарезать лист с печатями на отдельные PNG для интерфейса «Спуска».

Исходник — плоский лист с 15 печатями на однотонном магенте. Скрипт находит
компоненты, отрезает воск без лент, убирает маджентовый фон в прозрачность и
раскладывает файлы по именам печатей из `deck.card_seals.SEALS`.

Запуск:
    python tools/import_seals.py "C:\\path\\seals.png"
    python tools/import_seals.py "C:\\path\\seals.png" --preview previews/seals.png
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from deck import card_seals  # noqa: E402

OUT = ROOT / "assets" / "seals"
BG = np.array([250, 1, 250], dtype=np.float32)


def _mask(rgb):
    """Пиксели, далёкие от маджентового фона."""
    d = np.sqrt(((rgb - BG) ** 2).sum(axis=2))
    mask = d > 50
    return ndimage.binary_closing(mask, structure=np.ones((3, 3)))


def _components(mask):
    """Связные печати, отсортированные по строкам листа."""
    lab, _ = ndimage.label(mask)
    found = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        if sl is None:
            continue
        part = lab[sl] == i
        if part.sum() < 5000:
            continue
        found.append({
            "x": sl[1].start, "y": sl[0].start,
            "w": sl[1].stop - sl[1].start, "h": sl[0].stop - sl[0].start,
            "mask": part,
        })
    found.sort(key=lambda c: (round((c["y"] + c["h"] / 2) / 330), c["x"]))
    return found


def _alpha(rgb):
    """Мягкая прозрачность и очистка краёв от мадженты."""
    d = np.sqrt(((rgb - BG) ** 2).sum(axis=2))
    alpha = np.clip((d - 18) / 55.0, 0.0, 1.0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    magenta = (b - g > 18) & (r - g > 35)        # фиолетовый ореол на кромке воска
    alpha[magenta] = 0
    alpha[alpha < 0.12] = 0
    af = np.maximum(alpha, 1e-3)[..., None]
    clean = np.clip((rgb - BG * (1.0 - af)) / af, 0, 255).astype(np.uint8)
    edge = (alpha > 0) & (alpha < 0.85)
    clean[edge] = (90, 50, 30)                   # не даём полупрозрачному краю розоветь
    return np.dstack([clean, (alpha * 255).astype(np.uint8)])


def _wax_box(comp, margin=6):
    """Обрезать ленты: оставить широкую часть — сам воск."""
    mask = comp["mask"]
    rows = mask.sum(axis=1)
    wide = np.where(rows > rows.max() * 0.55)[0]
    y0 = max(0, int(wide.min()) - margin)
    y1 = min(mask.shape[0], int(wide.max()) + 1 + margin)
    cols = np.where(mask[y0:y1].sum(axis=0) > 0)[0]
    x0, x1 = int(cols.min()), int(cols.max()) + 1
    return x0, y0, x1, y1


def _square(rgba, size):
    """Вписать печать в прозрачный квадрат, не растягивая."""
    h, w = rgba.shape[:2]
    k = min(size / w, size / h)
    img = Image.fromarray(rgba, "RGBA").resize(
        (max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(img, ((size - img.width) // 2, (size - img.height) // 2))
    return out


def build(src, out_dir=OUT, size=256, preview=None):
    rgb = np.asarray(Image.open(src).convert("RGB")).astype(np.float32)
    mask = _mask(rgb)
    comps = _components(mask)
    names = list(card_seals.SEALS)
    if len(comps) != len(names):
        raise SystemExit(f"ожидалось {len(names)} печатей, найдено {len(comps)}")

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rgba = _alpha(rgb)
    icons = []
    for name, comp in zip(names, comps):
        x0, y0, x1, y1 = _wax_box(comp)
        crop = rgba[comp["y"] + y0:comp["y"] + y1, comp["x"] + x0:comp["x"] + x1]
        icon = _square(crop, size)
        icon.save(out_dir / f"{name}.png", optimize=True)
        icons.append((name, icon))

    if preview:
        cell = size + 24
        sheet = Image.new("RGB", (cell * 5, cell * 3), (30, 30, 30))
        for i, (_, icon) in enumerate(icons):
            sheet.paste(icon, ((i % 5) * cell + 12, (i // 5) * cell + 12), icon)
        Path(preview).parent.mkdir(parents=True, exist_ok=True)
        sheet.save(preview)
    print(f"готово: {len(icons)} печатей -> {out_dir}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", help="лист с печатями на мадженте")
    ap.add_argument("--out", default=str(OUT), help="куда сохранить PNG")
    ap.add_argument("--size", type=int, default=256, help="размер квадратной иконки")
    ap.add_argument("--preview", help="необязательный контактный лист")
    args = ap.parse_args()
    build(args.src, args.out, args.size, args.preview)


if __name__ == "__main__":
    main()
