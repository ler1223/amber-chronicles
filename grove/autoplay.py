"""Выбор цели, когда карта разыгрывается другой картой или эффектом.

Атаки, как и раньше, выбирают цель сами. Для карт перемещения
направление всегда выбирает игрок, если доступно больше одной клетки.
"""
from .expansion import choose, cell_name

MOVES = ("cell_step", "cell_dash")


def is_move(card, mode="main"):
    return (card.d.get(mode) or {}).get("target") in MOVES


def choose_move(b, card, options, prompt=None):
    """Спросить игрока, куда переместиться; вернуть клетку или None."""
    options = [p for p in dict.fromkeys(options) if isinstance(p, tuple)]
    if not options:
        return None
    if len(options) == 1:
        return options[0]
    options.sort(key=lambda p: (p[1], p[0]))
    answer = yield from choose(
        prompt or f"Куда переместиться · {card.name}",
        [(cell_name(p), p) for p in options],
        required=True,
    )
    return answer if answer in options else options[0]
