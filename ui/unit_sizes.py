"""Визуальные размеры фигурок и объектов на поле боя «Спуска».

Высота — видимая высота фигурки в пикселях при масштабе глубины 1.0 (центр
доски). Обычный герой нарисован на холсте 64 px (видимая часть ~60 px).
`SpriteBank` при явной высоте обрезает прозрачные поля и подгоняет картинку
под нужную высоту, поэтому 32/40/48/64-пиксельные исходники и наборы x2/x4
выглядят соразмерно, а полоски HP и подписи стоят у верхнего края фигурки.
"""
BASE_H = 60          # видимая высота обычной фигурки (примерно как у героя)
HERO_H = 64          # холст стандартного героя: рисуется прежним путём, без обрезки

# ---------- звери Эльфа и облики друида ----------
# Ключ — вид зверя (`u.beast`), а не спрайт: у медведя и оленя пока один PNG.
BEAST_H = {
    "bear": 94,      # медведь-хранитель — заметно крупнее героя
    "deer": 88,      # олень-проводник — высокий
    "boar": 68,      # вепрь-таран — приземистый и широкий
    "wolf": 66,      # лунный волк — длиннее и чуть выше героя
    "snake": 52,     # змей-хранитель — длинный и низкий
    "owl": 44,       # сова-вестник — небольшая летающая
    "magpie": 44,    # сорока-компаньон
    "hopper": 38,    # кузнечик-компаньон
}
FORM_H = {"bear": BEAST_H["bear"], "wolf": BEAST_H["wolf"]}

# ---------- призывы и союзные существа (proto_id / спрайт) ----------
ALLY_H = {
    "spirit_tree": 70,
    "ent": 84,
    "spirit_wolf": 66,
    "bone_colossus": 110,
    "death_knight": 86,
    "risen_knight": 66,
    "hunting_dog": 42,
    "thunder_elemental": 66,
    "fire_imp": 44,
    "smith_ghost": 70,
    "forest_magpie": 44,
    "forest_hopper": 38,
}

# ---------- растения (видимая высота взрослого растения) ----------
PLANT_H = {
    "thorn_seed": 56,
    "moon_flower": 58,
    "thorn_garden": 52,      # широкий колючий ковёр (≈1,4 клетки в ширину)
    "hunting_vine": 68,
    "living_hedge": 50,      # широкая живая изгородь (≈1,3 клетки в ширину)
    "glowing_moss": 24,      # низкий мох
    "mushroom_web": 50,
    "crusher_root": 58,
    "grove_gift": 62,
}
# Мировое древо растёт заметно сильнее остальных: взрослое — до 2×2 клеток.
WORLD_TREE_H = (18, 30, 48, 74, 108, 136)
FOREST_PLANT_H = {"seed": 64, "rebirth": 66, "mirror": 72}

# ---------- объекты поля (id объекта из data/objects.json) ----------
OBJECT_H = {
    "barrel_powder": 36, "barrel_oil": 36, "barrel_fire": 36, "barrel_big": 50,
    "dynamite_crate": 46,
    "boulder": 46,
    "nest": 42, "hive": 44,
    "hearth": 72, "magma_vent": 54,
    "sarcophagus": 58,
    "ice_idol": 66,
    "raider_tent": 82,
    "witch_ring": 32,
    "conch": 36,
    "anchor": 50,
    "cart": 58,
    "prisoner": 60,
    "ward_torch": 64,
    "caravan": 62,
    "lightning_rod": 64,
    "glow_tree": 72,
    "bell": 66,
    "sky_bridge": 74,
    "ice_wall": 64,
    "bone_wall": 52,
    "ballista": 64, "ballista_loaded": 64,
}

# ---------- враги «Спуска» ----------
# Базовый размер по рангу: обычный 60, малый 42, элита 78, босс 96.
ENEMY_RANK_H = {"small": 42, "normal": 60, "elite": 78, "boss": 96}
# Исключения по eid из data/deck/enemies.json и испытаний.
ENEMY_H = {
    # мелкота и низкие твари
    "slime_small": 34, "acid_drop": 34, "fire_imp": 44,
    "slime": 42, "sticky_slime": 42, "toxic_slime": 42,
    "beetle": 44, "bog_croc": 52, "elder_leech": 56, "sundew": 58,
    "shell_crab": 54, "thorn_boar": 60, "spore_shroom": 48,
    # крупные обычные
    "steppe_ogre": 76, "bog_ogre": 76,
    "bone_golem": 82, "ice_golem": 68, "magma_golem": 72,
    "yeti": 78, "ash_cocoon": 68, "salamander": 52, "living_lava": 50, "cooled_lava": 46,
    "storm_hawk": 52, "wind_rider": 64, "bog_nymph": 62,
    "frost_wolf": 60, "ember_hound": 54, "grave_hound": 54,
    "banshee": 64, "wraith": 64, "ash_wraith": 62,
    "obsidian_guard": 64, "forge_sentinel": 64,
    "mosquito_swarm": 38, "will_wisp": 36, "sparkling": 34,
    # элиты
    "bog_horror": 76, "old_tooth": 76, "leech_mother": 74, "bell_ringer": 82,
    "smith_ghost": 74, "ash_wyrm": 82, "death_knight": 86, "rust_captain": 78,
    "warchief": 82, "crucible_golem": 86, "free_golem": 78, "yeti_alpha": 92,
    # боссы
    "slime_king": 90, "toad_queen": 96, "kvaks": 104,
    "overseer_groh": 98, "crucible_titan": 118, "forge_lord": 104,
    "crypt_abbot": 96, "crypt_warden": 100, "lich": 96, "ice_queen": 96,
    "frost_giant": 124, "storm_herald": 96, "storm_champion": 100, "storm_khan": 104,
    # стражи-испытания
    "trial_clock": 96, "trial_heart": 112, "trial_root": 58, "trial_endless": 118,
}


def _clamp_stage(u, mature):
    stage = int(getattr(u, "growth", 0) or 0)
    if not getattr(u, "alive", True):
        stage = mature
    return max(0, min(mature, stage))


def _stage_h(mature_h, stage, mature):
    """Высота стадии обычного растения: (стадия+1)/(всего+1) от взрослой высоты."""
    if mature <= 0:
        return mature_h
    return int(round(mature_h * (stage + 1) / (mature + 1)))


def _plant_from_art(prefix, mature, u):
    stage = _clamp_stage(u, mature)
    if prefix.startswith("elf_plants/"):
        sid = prefix.split("/", 1)[1]
        if sid == "world_tree":
            idx = max(0, min(len(WORLD_TREE_H) - 1, stage))
            return WORLD_TREE_H[idx]
        if sid in PLANT_H:
            return _stage_h(PLANT_H[sid], stage, mature)
    if prefix.startswith("forest_"):
        kind = prefix[len("forest_"):]
        if kind in FOREST_PLANT_H:
            return _stage_h(FOREST_PLANT_H[kind], stage, mature)
    return None


def _plant_h(u):
    obj = getattr(u, "obj", None) or {}
    ga = obj.get("growth_art")
    if ga:
        try:
            prefix, mature = ga[0], int(ga[1])
        except (TypeError, ValueError, IndexError):
            prefix, mature = None, 0
        if prefix:
            h = _plant_from_art(prefix, mature, u)
            if h is not None:
                return h
    # живая изгородь-стена: obj["sprite"] = "elf_plants/living_hedge_2"
    sprite = obj.get("sprite") or ""
    if sprite.startswith("elf_plants/"):
        base = sprite.split("/", 1)[1]
        if "_" in base:
            sid, st = base.rsplit("_", 1)
            if st.isdigit() and sid in PLANT_H:
                mature = _plant_grow(sid)
                return _stage_h(PLANT_H[sid], int(st), mature)
    sid = getattr(u, "plant_id", None)
    if sid in PLANT_H:
        mature = _plant_grow(sid)
        return _stage_h(PLANT_H[sid], _clamp_stage(u, mature), mature)
    return None


def _plant_grow(sid):
    try:
        from deck.fae import PLANTS
        return int(PLANTS[sid]["grow"])
    except (ImportError, KeyError, TypeError, ValueError):
        return {"thorn_seed": 3, "moon_flower": 3, "world_tree": 5, "thorn_garden": 3,
                "hunting_vine": 2, "living_hedge": 2, "glowing_moss": 2,
                "mushroom_web": 3, "crusher_root": 2, "grove_gift": 2}.get(sid, 0)


def _object_h(u):
    obj = getattr(u, "obj", None) or {}
    for key in (obj.get("id"), getattr(u, "proto_id", None), obj.get("sprite"), obj.get("art")):
        if key in OBJECT_H:
            return OBJECT_H[key]
    return None


def _enemy_h(u):
    eid = getattr(u, "eid", None)
    if eid in ENEMY_H:
        return ENEMY_H[eid]
    # запасной путь для врагов без eid (например, поставленных старым кодом)
    edef = getattr(u, "edef", None) or {}
    proto = getattr(u, "proto", None) or {}
    for key in (getattr(u, "proto_id", None), edef.get("sprite"), proto.get("sprite"), proto.get("path")):
        if key in ENEMY_H:
            return ENEMY_H[key]
    if edef.get("boss") or (not edef and getattr(u, "boss", False)):
        return ENEMY_RANK_H["boss"]
    if edef.get("elite") or (not edef and getattr(u, "elite", False)):
        return ENEMY_RANK_H["elite"]
    if edef.get("small"):
        return ENEMY_RANK_H["small"]
    return ENEMY_RANK_H["normal"]


def height(u):
    """Видимая высота спрайта юнита/объекта в пикселях при множителе глубины 1.0."""
    if getattr(u, "obj", None):
        h = _plant_h(u)
        if h is not None:
            return h
        h = _object_h(u)
        if h is not None:
            return h
        return 48
    form = getattr(u, "form", None)
    if form:
        return FORM_H.get(form, BASE_H)
    beast = getattr(u, "beast", None)
    if beast:
        return BEAST_H.get(beast, BASE_H)
    if getattr(u, "team", None) == "enemy" or getattr(u, "eid", None):
        return _enemy_h(u)
    pid = getattr(u, "proto_id", None)
    if getattr(u, "summon", False) or pid in ALLY_H:
        if pid in ALLY_H:
            return ALLY_H[pid]
        proto = getattr(u, "proto", None) or {}
        for key in (proto.get("path"), proto.get("sprite"), pid):
            if key in ALLY_H:
                return ALLY_H[key]
    if getattr(u, "team", None) == "player" and not getattr(u, "summon", False):
        return HERO_H
    return BASE_H
