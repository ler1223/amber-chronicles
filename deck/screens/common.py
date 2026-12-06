"""Простые общие элементы нового последовательного интерфейса «Спуска».

Пока у нового входа нет сгенерированного арта, заголовки, тёмные панели,
полоса шагов и кнопки рисуются прямоугольниками, рамками и текстом.
Стиль берётся из ui.theme; кнопкам можно передать skin из
ui.hero_menu_art — тогда используется его готовая отрисовка.
"""
import pygame

from ui import theme as T

from .. import hero_menu_art as HM


STEPS = ("Лагерь", "Герой", "Подготовка", "Спуск")
PANEL_FILL = (24, 20, 16)


def title(surf, text, sub=None, width=None, y=72):
    """Крупный заголовок по центру и подпись под ним. Возвращает общий прямоугольник."""
    width = width or surf.get_width()
    cx = round(width / 2)
    head = T.heading(surf, text, (cx, y), 34, center=True)
    bottom = head.bottom
    if sub:
        sub_rect = T.text(surf, sub, (cx, bottom + 9), 16, T.TEXT_DIM, center=True)
        bottom = sub_rect.bottom
    return pygame.Rect(head.x, head.y, head.w, max(0, bottom - head.y))


def _body_lines(body):
    """Строки панели: str, список строк или пар (текст, цвет)."""
    if body is None:
        return []
    raw = body.splitlines() if isinstance(body, str) else list(body)
    out = []
    for item in raw:
        color = T.TEXT
        value = item
        if isinstance(item, (tuple, list)) and len(item) == 2 and isinstance(item[1], (tuple, list)):
            value, color = item
            color = tuple(color)[:3]
        if value is None:
            value = ""
        out.append((str(value), color))
    return out


def panel(surf, rect, title=None, body=None, accent=None):
    """Тёмная панель с янтарной рамкой, заголовком и переносимым текстом."""
    rect = pygame.Rect(rect)
    accent = tuple(accent or T.AMBER)[:3]
    T.frame(surf, rect, 242, accent=accent, fill=PANEL_FILL, corners=False)
    pad = 20
    x = rect.x + pad
    right = rect.right - pad
    inner_w = max(1, right - x)
    y = rect.y + 16
    if title:
        head = T.text(surf, title, (x, y), 20, accent, True)
        y = head.bottom + 9
        pygame.draw.line(surf, T.mix(accent, T.PANEL_DARK, .55), (x, y), (right, y))
        y += 12
    for line, color in _body_lines(body):
        if not line:
            y += 8
            continue
        for wrapped in T.wrap(line, 16, inner_w):
            if y + 22 > rect.bottom - 12:
                return pygame.Rect(x, y, inner_w, 0)
            T.text(surf, wrapped, (x, y), 16, color)
            y += 22
    return pygame.Rect(x, y, inner_w, max(0, rect.bottom - 12 - y))


def step_bar(surf, width, steps=None, current=0, y=22):
    """Полоса шагов «1 Лагерь → 2 Герой → …»; current — индекс текущего шага (с нуля)."""
    if steps is None:
        labels = list(STEPS)
    elif isinstance(steps, int):
        labels = list(STEPS[:steps])
    else:
        labels = [str(step) for step in steps]
    if not labels:
        return []
    width = width or surf.get_width()
    font = T.font(15, True)
    gap = 34
    cells = [24 + 8 + font.size(label)[0] + 10 for label in labels]
    total = sum(cells) + gap * (len(labels) - 1)
    x = (width - total) // 2
    cy = y + 14
    out = []
    for i, label in enumerate(labels):
        active = i == current
        done = i < current
        color = T.AMBER if active else (T.AMBER_DIM if done else T.TEXT_DIM)
        cell = pygame.Rect(x, cy - 14, cells[i], 28)
        pygame.draw.circle(surf, (12, 8, 6), (x + 12, cy), 13)
        pygame.draw.circle(surf, color, (x + 12, cy), 12, 2)
        T.text(surf, str(i + 1), (x + 12, cy), 14, color, True, center=True)
        text_y = cy - font.get_height() // 2
        T.text(surf, label, (x + 32, text_y), 15, color, active)
        if active:
            pygame.draw.line(surf, T.AMBER, (x + 30, cell.bottom + 2), (cell.right - 6, cell.bottom + 2), 2)
        out.append((cell, i))
        x += cells[i]
        if i < len(labels) - 1:
            T.text(surf, "→", (x + gap // 2, cy), 17, T.TEXT_DIM, center=True)
            x += gap
    return out


def _fit_label(label, width, size):
    font = T.font(size, True)
    if font.size(label)[0] <= width:
        return label
    cut = label
    while cut and font.size(cut + "…")[0] > width:
        cut = cut[:-1]
    return cut + "…"


def _flat_button(surf, rect, label, mouse, enabled=True, primary=False):
    """Кнопка без арта героя: рамка ui.theme, заливка и подсветка под курсором."""
    rect = pygame.Rect(rect)
    hot = enabled and rect.collidepoint(mouse)
    if not enabled:
        fill, edge = (29, 26, 23), T.PANEL_EDGE
    elif primary:
        fill = (98, 68, 38) if hot else (78, 55, 32)
        edge = T.SELECT if hot else T.AMBER
    else:
        fill = (54, 42, 28) if hot else (34, 27, 21)
        edge = T.SELECT if hot else T.AMBER_DIM
    T.frame(surf, rect, 245, accent=edge, fill=fill, corners=False)
    size = 17
    while size > 12 and T.font(size, True).size(label)[0] > rect.w - 18:
        size -= 1
    label = _fit_label(label, max(1, rect.w - 16), size)
    T.text(surf, label, rect.center, size, T.TEXT if enabled else T.TEXT_DIM, True, center=True)
    return hot


def primary_button(surf, rect, label, mouse, enabled=True, style=None):
    """Главная кнопка шага. style (skin героя) включает отрисовку ui.hero_menu_art."""
    if style is not None and enabled:
        HM.button(surf, rect, label, mouse, style, primary=True)
        return pygame.Rect(rect).collidepoint(mouse)
    return _flat_button(surf, rect, label, mouse, enabled, primary=True)


def back_button(surf, rect, label, mouse, enabled=True, style=None):
    """Второстепенная кнопка «назад»: та же рамка, но без янтарного акцента главной."""
    if style is not None and enabled:
        HM.button(surf, rect, label, mouse, style, primary=False)
        return pygame.Rect(rect).collidepoint(mouse)
    return _flat_button(surf, rect, label, mouse, enabled, primary=False)
