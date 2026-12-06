"""Фокус забега: выбранный тег или редкость получает двойной вес.

Фокус не меняет пул, а смещает шансы в обычных блистерах и наградах.
Глубокий фокус на высокой вехе гарантирует карту фокуса в обычном блистере.
"""

KINDS = ("tag", "rarity")


def normalize(focus):
    if not isinstance(focus, dict):
        return None
    kind = focus.get("kind")
    value = focus.get("value")
    if kind == "tag" and value:
        return {"kind": "tag", "value": str(value)}
    if kind == "rarity":
        try:
            value = int(value)
        except (TypeError, ValueError):
            return None
        if 1 <= value <= 4:
            return {"kind": "rarity", "value": value}
    return None


def matches(focus, rarity, tags):
    focus = normalize(focus)
    if not focus:
        return False
    if focus["kind"] == "rarity":
        return int(rarity or 0) == focus["value"]
    return focus["value"] in set(tags or ())


def weight(focus, rarity, tags, mult=2.0):
    return mult if matches(focus, rarity, tags) else 1.0


def weighted_choice(rng, items, focus, info, mult=2.0):
    """items: список id; info(id) -> (rarity, tags)."""
    if not items:
        return None
    weights = []
    for item in items:
        rarity, tags = info(item)
        weights.append(weight(focus, rarity, tags, mult))
    return rng.choices(items, weights=weights, k=1)[0]
