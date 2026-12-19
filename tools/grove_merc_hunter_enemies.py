"""Новые враги Большой вылазки для наборов Наёмника и Охотницы."""
import json
from pathlib import Path

ENEMIES = {
    "sellsword": {
        "name": "Наёмный клинок", "sprite": "rust_merc", "hp": 36, "speed": 3, "spikes": 2,
        "role_name": "Амбашер", "tactic": "Ответный выпад",
        "cycle": [
            {"kind": "melee", "name": "Выпад", "dmg": 7},
            {"kind": "block", "name": "Стойка со щитом", "n": 6},
            {"kind": "melee", "name": "Ответный удар", "dmg": 8},
        ],
        "about": "Амбашер. Прикрывается щитом и колет в ответ (шипы 2). Бей издалека, толкай в стену или сбивай с ног.",
        "about_base": "Амбашер. Щит и ответный укол, шипы 2.",
        "hp_x2": True,
    },
    "bounty_hunter": {
        "name": "Ловчий голов", "sprite": "witch_hunter", "hp": 38, "speed": 3, "keep_range": 4,
        "role_name": "Амбашер", "tactic": "Прицел и залп",
        "cycle": [
            {"kind": "zone", "name": "Метка прицела", "dmg": 8, "shape": "cell", "vfx": "aimed_shot"},
            {"kind": "shot", "name": "Выстрел с колена", "dmg": 7, "range": 6, "vfx": "aimed_shot"},
            {"kind": "veil", "name": "Маскировка", "vfx": "vanish"},
        ],
        "about": "Амбашер. Метит клетку, стреляет издалека и уходит в маскировку. Уйди с пристрельной клетки и бей в упор.",
        "about_base": "Амбашер. Пристрелка, дальний выстрел и маскировка.",
        "hp_x2": True,
    },
    "bog_trapper": {
        "name": "Камышовый силкомёт", "sprite": "reed_militia", "hp": 40, "speed": 2, "keep_range": 3,
        "role_name": "Контролёр", "tactic": "Сеть и аркан",
        "cycle": [
            {"kind": "pull", "name": "Аркан", "dmg": 5, "range": 4, "n": 2},
            {"kind": "zone", "name": "Сеть через ряд", "dmg": 5, "shape": "row",
             "add": [{"op": "weak", "n": 1}], "vfx": "volley"},
            {"kind": "block", "name": "Схорониться", "n": 5},
        ],
        "about": "Контролёр. Подтягивает арканом и накрывает ряд сетью (слабость). Сначала убей его или разорви дистанцию.",
        "about_base": "Контролёр. Аркан и сеть по ряду со слабостью.",
        "hp_x2": True,
    },
    "head_taker": {
        "name": "Ловчий отряда", "sprite": "raider", "hp": 28, "speed": 4,
        "role_name": "Скирмишер", "tactic": "Наскок и выстрел",
        "cycle": [
            {"kind": "charge", "name": "Наскок с гарпуном", "dmg": 7, "range": 5, "push": 1},
            {"kind": "shot", "name": "Бросок с разбега", "dmg": 5, "range": 4},
            {"kind": "block", "name": "Перекат", "n": 4},
        ],
        "about": "Скирмишер. Врывается по прямой с толчком, отходит и бросает с дистанции. Лови его на приземлении или у стены.",
        "about_base": "Скирмишер. Рывок с толчком, выстрел и перекат.",
        "hp_x2": True,
    },
}

POOLS = {
    ("forge", "battle"): [
        {"name": "Наёмные клинки", "maps": ["ex_f_revolt", "ex_f_bellows"],
         "enemies": ["sellsword", "sellsword", "bounty_hunter"],
         "base_enemies": ["sellsword", "sellsword", "bounty_hunter"]},
    ],
    ("pass", "battle"): [
        {"name": "Засада на перевале", "maps": ["pass_2"],
         "enemies": ["bog_trapper", "head_taker", "bounty_hunter"],
         "base_enemies": ["bog_trapper", "head_taker", "bounty_hunter"]},
    ],
    ("steppe", "battle"): [
        {"name": "Ловчие головы", "maps": ["steppe_2"],
         "enemies": ["head_taker", "head_taker", "bog_trapper"],
         "base_enemies": ["head_taker", "head_taker", "bog_trapper"]},
    ],
}


def main():
    root = Path(__file__).resolve().parents[1]
    path = root / "data" / "deck" / "enemies.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["enemies"].update(ENEMIES)
    for ch in data["chapters"]:
        for (chapter, kind), entries in POOLS.items():
            if ch["id"] != chapter:
                continue
            pools = ch["floors"][1]["pools"].setdefault(kind, [])
            names = {p["name"] for p in pools}
            for entry in entries:
                if entry["name"] not in names:
                    pools.append(entry)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
