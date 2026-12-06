"""Фиксированная карта пролога «Первый спуск»: заранее заданные слои узлов без случайных развилок."""

from deck.floor import make_fight


LAYOUTS = {
    1: [["battle"], ["camp"], ["stairs"]],
    2: [["battle"], ["elite"], ["shop"], ["stairs"]],
    3: [["battle"], ["boss"]],
}


def layout_for(depth):
    return LAYOUTS.get(depth)


def generate_fixed(cfg, rng, layout):
    """Собрать узлы по layout; боевым узлам достаётся fight, лестница ведёт дальше."""
    nodes = {}
    for i, layer in enumerate(layout):
        count = len(layer)
        for k, t in enumerate(layer):
            nid = f"n{i}_{k}"
            nodes[nid] = {"id": nid, "layer": i, "idx": k, "count": count, "type": t, "next": []}
            if t in ("battle", "elite", "boss"):
                nodes[nid]["fight"] = make_fight(cfg, t, rng)
    for i in range(len(layout) - 1):
        cur = [nodes[f"n{i}_{k}"] for k in range(len(layout[i]))]
        nxt = [nodes[f"n{i + 1}_{k}"] for k in range(len(layout[i + 1]))]
        for a in cur:
            pos = (a["idx"] + 0.5) / a["count"]
            near = min(nxt, key=lambda b: abs((b["idx"] + 0.5) / b["count"] - pos))
            a["next"].append(near["id"])
    return nodes
