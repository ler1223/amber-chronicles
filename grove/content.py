"""Карты и печати, доступные в вылазках Рощи."""

GARDEN_CARDS = ("g_transplant", "g_burdock", "g_path", "g_harvest")
WEAVE_CARDS = ("g_veil", "g_knot", "g_seam", "g_stitch")
FORGE_CARDS = ("g_sort", "g_trial", "g_hook", "g_grip")
FREE_CARDS = ("g_windseed", "g_vineforge")
GARDEN_SEALS = ("double_root", "canopy", "furrows", "far_sow")
WEAVE_SEALS = ("sewn_silence", "double_stitch", "mute_knot", "aim_thread")
FORGE_SEALS = ("mold", "rivet", "safety", "slip_grip")
FREE_SEALS = ("living_guard", "smith_thread")
PARTNER_SEALS = {"bond", "mute_knot"}

# Базовый рост и знакомые спрайты растений.
SEED_TYPES = {"g_burdock": ("thorn_seed", "Семя репейника"),
              "g_windseed": ("moon_flower", "Семена на ветру"),
              "g_vineforge": ("moon_flower", "Ковка из лозы")}
SEED_LANDING = {"g_burdock": .17, "g_windseed": .37, "g_vineforge": .28}
HOOK_PARTS = ("e_part_grove_hook", "e_part_grove_chain", "e_part_grove_handle")
UNIVERSAL = "e_part_grove_universal"
HOOK_WEAPON = "g_hook_weapon"
ATTACK_VISUALS = {"g_seam": "seam", "g_stitch": "stitch", "g_trial": "trial", HOOK_WEAPON: "hook"}
CAST_VISUALS = {"e_fallen_leaf": "fallen_leaf", "e_ariadne_thread": "ariadne", "e_star_ash": "star_ash"}
CAST_CUES = {"e_astral_step": "astral_step", "e_full_moon": "full_moon",
             "e_shield_echo": "shield_echo", "e_grove_heart": "grove_heart"}
CLASSIC_CASTS = frozenset((
    "e_fae_crown", "e_moon_edge", "e_moon_sight", "e_grove_echo", "e_sleep", "e_forest_pact", "e_twoleaf",
    "e_twin_stars", "e_symbiosis", "e_thorn_graft", "e_moon_moss", "e_parasite_flower", "e_ancient_bark",
    "e_mirror_carapace", "e_forest_rite", "e_ivy_graft", "e_power_graft", "e_beast_roots",
    "e_moon_scythe", "e_light_shadow", "e_dawn_blade", "e_storm_spear", "e_bear_guard", "e_beast_pack",
    "e_beast_whistle", "e_beast_spirit", "e_link_break",
))
# Вертикальный центр кадра для широкого окна иллюстрации на карте.
ART_FOCUS_Y = {"g_stitch": .39, "g_sort": .39, "g_trial": .40, "g_vineforge": .34}


def effect(key, text):
    return {"op": "note", "text": text, "grove": key}


def damage(n):
    return {"op": "damage", "n": n, "per": {"what": "fae", "k": 1}}


def card(name, cost, tags, target, ops, *, rarity=2, rules=(), category="hero", **main):
    return dict(name=name, cost=cost, tags=tags.split("|"), category=category, rarity=rarity,
                rules=list(rules), type="attack" if any(o["op"] == "damage" for o in ops) else "skill",
                main=dict(target=target, do=ops, **main))


CARDS = {
    "g_transplant": card("Пересадка", 1, "Растение", "self", [
        effect("transplant", "Перенеси своё растущее растение на 3 клетки (5 при 6 феях). Оно получает 1 рост.")]),
    "g_burdock": card("Семя репейника", 1, "Растение", "cell_any", [
        effect("seed", "Созревает за 3 роста. Соседним врагам: 6 урона +1 за фею и 2 Метки.")], range=4),
    "g_path": card("Тропинка садовника", 1, "Шаг", "cell_step", [
        effect("path", "Если закончил шаг ровно в 2 клетках от растения, дай ему 2 роста.")], step=3, step_fae=4),
    "g_harvest": card("Ранний урожай", 2, "Растение", "self", [
        effect("harvest", "Выбранное растение созревает. При 6 феях после этого получи 1 энергию и возьми карту.")]),
    "g_veil": card("Тихий покров", 1, "Связь|Тишина|Защита", "self", [
        {"op": "block", "n": 7, "per": {"what": "fae", "k": 1}},
        effect("veil", "При розыгрыше Тишиной: ещё 3 защиты.")], rules=("linked", "quietus")),
    "g_knot": card("Узел на запястье", 1, "Чары", "hand_link", [
        effect("knot", "Выбранная Связь остаётся в руке при сбросе по Связи и в конце хода. Действует 3 хода, включая текущий."),
        {"op": "draw", "n": 1}]),
    "g_seam": card("Рваный шов", 1, "Связь|Тишина|Чары", "enemy", [
        damage(7), {"op": "mark", "n": 2},
        effect("seam", "Бьёт ближайшего видимого врага. Тишина: ещё 2 Метки.")],
        rules=("linked", "quietus"), range=4),
    "g_stitch": card("Последний стежок", 2, "Связь|Чары", "enemy", [
        damage(10), effect("stitch", "Если в этом ходу сработала Тишина, ударь другого видимого врага в пределах 5 клеток: 10 урона +1 за фею. Без второй цели наложи на первую 3 Метки.")],
        rules=("linked",), range=5),
    "g_sort": card("Сортировка деталей", 1, "Сборка", "self", [
        {"op": "draw", "n": 1}, effect("sort", "Верни выбранную деталь из сброса. При 6 феях можно взять её из добора.")]),
    "g_trial": card("Испытательный удар", 1, "Чары", "enemy", [
        damage(8), effect("trial", "Если в руке есть деталь оружия, наложи 3 Метки.")], range=4),
    "g_hook": card("Крюк литейщика", 1, "Сборка|Чары", "self", [
        {"op": "blueprint", "blueprint": "g_hook"},
        {"op": "note", "text": "Три детали. Оружие: 12 урона +1 за фею, притянуть на 2, впритык — 2 Метки."}], rules=("exhaust",)),
    "g_grip": card("Запасная рукоять", 1, "Сборка", "self", [
        effect("grip", "Создай универсальную деталь в руке. Заменяет одну недостающую деталь любого оружия.")], rules=("exhaust",)),
    "g_windseed": card("Семена на ветру", 1, "Растение|Связь|Тишина", "cell_any", [
        effect("seed", "Созревает за 2 роста: 3 феи и карта. При 6 феях сажается с 1 ростом. Тишина целится ближе к врагу.")],
        rules=("linked", "quietus"), range=4),
    "g_vineforge": card("Ковка из лозы", 1, "Растение|Сборка", "cell_any", [
        effect("seed", "Созревает за 2 роста: верни деталь из сброса в руку. При 6 феях также получи 1 энергию.")], range=4),
    HOOK_WEAPON: card("Крюк литейщика · оружие", 1, "Сборка|Чары", "enemy", [
        damage(12), {"op": "pull", "n": 2}, effect("hook", "Если цель после притягивания вплотную, наложи 2 Метки.")],
        category="token", rules=("exhaust",), range=5),
}
for cid, name in zip((*HOOK_PARTS, UNIVERSAL), ("Крюк", "Цепь", "Рукоять", "Универсальная деталь")):
    CARDS[cid] = card(name, 0, "Сборка", "none", [{"op": "note", "text": "Деталь оружия."}],
                      category="token", rules=("retain", "unactivatable"))

NEW_SEALS = {
    "double_root": ("Двойной корень", "plant", "При созревании можешь посадить рядом копию растения. Копия начинает с нулевого роста и без печатей."),
    "canopy": ("Защитная крона", "plant", "Раз за ход растение принимает первый удар по Эльфу, если Эльф стоит вплотную к нему."),
    "furrows": ("Между грядками", "step", "После шага рядом с двумя растениями выбери одно. До начала следующего хода оно не получает урон."),
    "far_sow": ("Дальний посев", "plant", "При созревании ближайший к Эльфу враг дальше пяти клеток получает 3 Метки и 1 Уязвимость. При 6 феях также Корни на 1 ход."),
    "sewn_silence": ("Пришитая тишина", "linked", "Атакующая карта получает Тишину. Автоматический розыгрыш соблюдает обычную дальность."),
    "double_stitch": ("Двойной стежок", "linked", "Раз за ход верни в руку одну карту без Тишины, сброшенную этой Связью. При 6 феях она стоит на 1 меньше до конца хода."),
    "mute_knot": ("Глухой узел", "quietus", "Выбери партнёра со Связью. Когда он сбрасывает эту карту и срабатывает её Тишина, получи 1 энергию. Раз за ход."),
    "aim_thread": ("Нить наведения", "linked", "После ручной атаки Тишина от той же Связи бьёт атакованную цель, пока она жива и доступна."),
    "mold": ("Разборная форма", "assembly", "После первого применения оружия по этому чертежу верни одну его деталь в руку, остальные отправь в сброс."),
    "rivet": ("Ударная заклёпка", "assembly", "При сборке ближайший враг в 3 клетках получает 6 урона +1 за фею и 2 Метки."),
    "safety": ("Предохранитель", "assembly", "Пока в руке есть деталь этого чертежа, первое попадание за ход наносит на 3 меньше урона."),
    "slip_grip": ("Скользящий хват", "assembly", "После применения оружия шагни до 2 клеток. Ровно в 2 клетках от ближайшего врага получи 5 защиты +1 за каждые 2 феи."),
    "living_guard": ("Живая гарда", "assembly", "При первом применении оружия ближайшее растущее растение получает 2 роста. При 6 феях после этого возьми карту."),
    "smith_thread": ("Нить литейщика", "linked", "Раз за ход после Тишины от этой Связи верни одну деталь из сброса в руку."),
}
