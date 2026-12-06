"""Вехи «Спуска»: ступени сложности, которые открывают новый контент.

Веха — не просто множитель HP. Каждая ступень добавляет ограничение и новую
возможность. Значения кумулятивные: веха 4 включает сложность вех 2–3.
"""

MAX = 5
DEFAULT = 1

# Черты, которые элита может получить на вехах 2+.
ELITE_TRAITS = (
    {"regen": 4},
    {"grow": 1},
    {"protect": 2},
    {"mend": 4},
)

MILESTONES = {
    1: {
        "name": "Первый шаг",
        "about": "Базовый спуск без модификаторов.",
        "challenge": "—",
        "opportunity": "—",
        "hp": 1.0, "dmg": 1.0, "gold": 1.0, "max_hp": 0,
        "elite_hp": 1.0, "elite_traits": 0,
        "unlocks": (),
    },
    2: {
        "name": "Печати",
        "about": "Элиты крепче на 20% и получают черту. Появляются печати.",
        "challenge": "Элиты: +20% HP и +1 черта",
        "opportunity": "Печати с элиты и стража",
        "hp": 1.0, "dmg": 1.0, "gold": 1.0, "max_hp": 0,
        "elite_hp": 1.2, "elite_traits": 1,
        "unlocks": ("seals",),
    },
    3: {
        "name": "Фокус",
        "about": "Золото −20%. Открываются фокус и теговый блистер.",
        "challenge": "Золото −20%",
        "opportunity": "Фокус (тег/редкость) и теговый блистер",
        "hp": 1.0, "dmg": 1.0, "gold": 0.8, "max_hp": 0,
        "elite_hp": 1.2, "elite_traits": 1,
        "unlocks": ("seals", "focus", "tag_blister"),
    },
    4: {
        "name": "Глубина",
        "about": "Враги +15% HP и +10% урона. Открывается блистер «только редкие».",
        "challenge": "Враги: +15% HP, +10% урона",
        "opportunity": "Блистер «только редкие»",
        "hp": 1.15, "dmg": 1.10, "gold": 0.8, "max_hp": 0,
        "elite_hp": 1.2, "elite_traits": 1,
        "unlocks": ("seals", "focus", "tag_blister", "rare_blister"),
    },
    5: {
        "name": "Дно",
        "about": "Максимум HP ниже на 10. Открываются легендарный блистер и глубокий фокус.",
        "challenge": "−10 max HP",
        "opportunity": "Блистер «только легендарные» и глубокий фокус",
        "hp": 1.15, "dmg": 1.10, "gold": 0.8, "max_hp": -10,
        "elite_hp": 1.2, "elite_traits": 1,
        "unlocks": ("seals", "focus", "tag_blister", "rare_blister",
                    "legendary_blister", "deep_focus"),
    },
}


def clamp(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        return DEFAULT
    return max(DEFAULT, min(n, MAX))


def get(n):
    return MILESTONES[clamp(n)]


def has_unlock(n, key):
    return key in get(n)["unlocks"]


def unlocked(profile):
    return range(DEFAULT, clamp(profile.get("max_milestone", DEFAULT)) + 1)
