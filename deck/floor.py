"""Карта этажа «Спуска» (docs/descent.md §6): ряды узлов с развилками, в последнем ряду — страж лестницы.

Узел: {"id", "layer", "idx", "count", "type", "next": [id], "fight"?}. Типы: battle, elite, camp, shop, boss —
те же, что у карты похода (рисуется её же медальонами, ui/map_art.py). Первый ряд — только бои, предпоследний —
костёр и торговец, элита — не раньше третьего ряда.
"""


def make_fight(cfg, kind, rng):
    pool = cfg["pools"][kind]
    p = rng.choice(pool)
    out = {"name": p["name"], "map": rng.choice(p["maps"]), "enemies": list(p["enemies"]),
           "elite": kind == "elite", "boss": kind == "boss"}
    env = p.get("env") or cfg.get("env")                 # природа боя (ветер, лавовый дождь) — docs/descent_field.md
    if env:
        out["env"] = dict(env)
    return out


def generate(cfg, rng):
    rows = cfg["rows"]
    lo, hi = cfg["width"]
    layers = []
    for i in range(rows):
        if i == rows - 1:
            n = 1
        elif i == rows - 2:
            n = 2
        else:
            n = rng.randint(lo, hi)
        layers.append(n)
    nodes = {}
    for i, n in enumerate(layers):
        for k in range(n):
            if i == rows - 1:
                t = "boss"
            elif i == rows - 2:
                t = "camp" if k == 0 else "shop"
            elif i == 0:
                t = "battle"
            else:
                w = dict(cfg["weights"])
                if i < 2:
                    w.pop("elite", None)
                    w.pop("altar", None)
                    w.pop("chest", None)
                    w.pop("workshop", None)
                    w.pop("tag_altar", None)
                if i == 1:
                    w.pop("camp", None)
                kinds, weights = zip(*w.items())
                t = rng.choices(kinds, weights)[0]
            nid = f"n{i}_{k}"
            nodes[nid] = {"id": nid, "layer": i, "idx": k, "count": n, "type": t, "next": []}
            if t in ("battle", "elite", "boss"):
                nodes[nid]["fight"] = make_fight(cfg, t, rng)
    for i in range(rows - 1):                       # тропы: к 1–2 ближайшим в следующем ряду, без «сирот»
        cur = [nodes[f"n{i}_{k}"] for k in range(layers[i])]
        nxt = [nodes[f"n{i + 1}_{k}"] for k in range(layers[i + 1])]
        for a in cur:
            pos = (a["idx"] + 0.5) / a["count"]
            near = sorted(nxt, key=lambda b: abs((b["idx"] + 0.5) / b["count"] - pos))
            a["next"].append(near[0]["id"])
            if len(near) > 1 and rng.random() < 0.45:
                a["next"].append(near[1]["id"])
        for b in nxt:
            if not any(b["id"] in a["next"] for a in cur):
                pos = (b["idx"] + 0.5) / b["count"]
                a = min(cur, key=lambda a: abs((a["idx"] + 0.5) / a["count"] - pos))
                a["next"].append(b["id"])
    return nodes


class Floor:
    def __init__(self, cfg, rng, depth, layout=None):
        self.depth = depth
        if layout is not None:
            from . import prologue
            self.nodes = prologue.generate_fixed(cfg, rng, layout)
        else:
            self.nodes = generate(cfg, rng)
        self.node = None                             # где стоит герой (None — у входа)
        self.path = []

    def available(self):
        if self.node is None:
            return [nid for nid, n in self.nodes.items() if n["layer"] == 0]
        return list(self.nodes[self.node]["next"])

    def enter(self, nid):
        self.node = nid
        self.path.append(nid)
        return self.nodes[nid]


# ---------- бесконечный режим ----------

def endless_elite_fights(data):
    """Все элитные бои всех глав: пул для бесконечной карты."""
    out = []
    for chapter in data["enemies"].get("chapters") or []:
        for floor in chapter.get("floors") or []:
            for pool in (floor.get("pools") or {}).get("elite") or []:
                enemies = list(pool.get("enemies") or [])
                if not enemies:
                    continue
                maps = pool.get("maps") or []
                out.append({"name": pool["name"], "map": maps[0] if maps else None,
                            "enemies": enemies, "boss": False, "elite": True,
                            "env": dict(pool.get("env") or {}),
                            "chapter": chapter.get("name", ""), "floor": floor.get("name", "")})
    return out


class EndlessFloor:
    """Бесконечная карта: витки по 7 узлов, 7-й — страж; между ними любые узлы.

    Узлы генерируются лениво. Седьмой узел витка — страж, к нему сходятся все
    дорожки предыдущего ряда. После стража начинается следующий виток.
    """

    CYCLE = 7
    SERVICES = ("camp", "shop", "altar", "tag_altar", "chest", "workshop", "fusion")
    RANDOM_SERVICES = ("camp", "shop", "altar", "tag_altar", "chest", "workshop")

    def __init__(self, data, rng, depth=1, state=None, replace_mode=False):
        self.data = data
        self.rng = rng
        self.depth = depth
        self.replace_mode = bool(replace_mode)
        self.elites = endless_elite_fights(data)
        state = state or {}
        self.nodes = dict(state.get("nodes") or {})
        self.node = state.get("node")
        self.path = list(state.get("path") or [])
        self.cycle = int(state.get("cycle") or 0)
        self.generated = int(state.get("generated") or 0)
        self.bosses = list(state.get("bosses") or [])
        self.boss_index = int(state.get("boss_index") or 0)
        self.wave = int(state.get("wave") or 0)
        self._layers = []
        if not self.bosses:
            from .model import boss_rush_fights
            self.bosses = boss_rush_fights(data)
            if self.bosses:
                self.rng.shuffle(self.bosses)
        self._index_layers()
        if not self._layers:
            self.ensure(self.CYCLE)
        elif self.node:
            self.ensure(self.nodes[self.node]["layer"] + 2)

    def _index_layers(self):
        self._layers = []
        for n in self.nodes.values():
            while len(self._layers) <= n["layer"]:
                self._layers.append([])
            self._layers[n["layer"]].append(n)
        for layer in self._layers:
            layer.sort(key=lambda n: n["idx"])
        self.generated = max(self.generated, len(self._layers))

    def state(self):
        return {"depth": self.depth, "nodes": self.nodes, "node": self.node, "path": self.path,
                "cycle": self.cycle, "generated": self.generated, "bosses": self.bosses,
                "boss_index": self.boss_index, "wave": self.wave}

    @classmethod
    def from_state(cls, data, rng, state, replace_mode=False):
        return cls(data, rng, depth=state.get("depth", 1), state=state, replace_mode=replace_mode)

    def ensure(self, layers):
        layers = max(0, int(layers))
        while self.generated < layers:
            self._gen_layer(self.generated)
            self.generated += 1

    def _gen_layer(self, layer):
        boss = layer % self.CYCLE == self.CYCLE - 1
        count = 1 if boss else self.rng.choice((2, 3))
        types = ["boss"] if boss else self._types(count)
        nodes = []
        for k, kind in enumerate(types):
            nid = f"e{layer}_{k}"
            n = {"id": nid, "layer": layer, "idx": k, "count": count, "type": kind, "next": []}
            if kind == "elite":
                n["fight"] = dict(self.rng.choice(self.elites)) if self.elites else None
            elif kind == "boss":
                n["fight"] = dict(self._next_boss())
            self.nodes[nid] = n
            nodes.append(n)
        forced_node = None
        if not boss:
            if self.replace_mode:
                kind = "camp" if layer % self.CYCLE == 5 else None
            else:
                kind = "fusion" if layer % self.CYCLE == 2 else "camp" if layer % self.CYCLE == 5 else None
            if kind:
                forced_node = next((n for n in nodes if n["type"] == kind), None)
                if forced_node is None:
                    for n in nodes:
                        if n["type"] in self.SERVICES:
                            n["type"] = kind
                            forced_node = n
                            break
        while len(self._layers) <= layer:
            self._layers.append([])
        self._layers[layer] = nodes
        if layer > 0 and self._layers[layer - 1]:
            self._link(self._layers[layer - 1], nodes)
            if forced_node:
                for a in self._layers[layer - 1]:
                    if forced_node["id"] not in a["next"]:
                        a["next"].append(forced_node["id"])

    def _types(self, count):
        weights = {"elite": 42, "camp": 16, "shop": 15, "altar": 8,
                   "tag_altar": 7, "chest": 7, "workshop": 5}
        kinds, vals = zip(*weights.items())
        out = ["elite", self.rng.choice(self.RANDOM_SERVICES)]
        while len(out) < count:
            out.append(self.rng.choices(kinds, vals)[0])
        self.rng.shuffle(out)
        return out

    def _next_boss(self):
        if not self.bosses:
            return {"name": "Страж бездны", "map": None, "enemies": [],
                    "boss": True, "elite": False, "env": {}}
        if self.boss_index >= len(self.bosses):
            last = self.bosses[-1] if self.bosses else None
            self.rng.shuffle(self.bosses)
            if last is not None and len(self.bosses) > 1 and self.bosses[0] is last:
                self.bosses[0], self.bosses[1] = self.bosses[1], self.bosses[0]
            self.boss_index = 0
            self.wave += 1
        fight = self.bosses[self.boss_index]
        self.boss_index += 1
        return fight

    def _link(self, prev, cur):
        if cur and cur[0]["type"] == "boss":
            for a in prev:
                a["next"] = [cur[0]["id"]]
            return
        for a in prev:
            pos = (a["idx"] + 0.5) / a["count"]
            near = sorted(cur, key=lambda b: abs((b["idx"] + 0.5) / b["count"] - pos))
            a["next"].append(near[0]["id"])
            if len(near) > 1 and self.rng.random() < 0.5:
                a["next"].append(near[1]["id"])
        for b in cur:
            if not any(b["id"] in a["next"] for a in prev):
                pos = (b["idx"] + 0.5) / b["count"]
                a = min(prev, key=lambda a: abs((a["idx"] + 0.5) / a["count"] - pos))
                a["next"].append(b["id"])

    def available(self):
        if self.node is None:
            return [n["id"] for n in self._layers[0]] if self._layers else []
        return list(self.nodes[self.node]["next"])

    def enter(self, nid):
        node = self.nodes[nid]
        self.ensure(node["layer"] + 2)
        self.node = nid
        self.path.append(nid)
        return node
