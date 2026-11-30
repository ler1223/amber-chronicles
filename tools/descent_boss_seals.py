"""Печати элит «Спуска»: подписывает элитных врагов правилом боя.

Печать — это не ещё один процент HP, а вопрос, который бой задаёт игроку.
Первая печать — «Голод» у Старого Зуба: смерть врага рядом с ним кормит его.

Запускать после генераторов врагов (tools/descent_chapter1.py, descent_chapter2.py,
descent_enemy_traits.py). Поля вписываются точечно, форматирование файла не меняется.
Повторный запуск не дублирует поля.

Запуск: python tools/descent_boss_seals.py
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "data", "deck", "enemies.json")

SEALS = {
    "old_tooth": {
        "seal": "hunger",
        "seal_name": "Печать голода",
        "seal_about": "Печать голода: смерть врага в 3 клетках — +2 силы и +6 HP; "
                      "на 4-й — обжорство (ещё +2 силы, +1 ход, щит 10).",
        "seal_short": "смерть рядом: элита +2 силы, +6 HP; 4-я — обжорство",
    },
}


def block_span(text, eid):
    """Границы объекта врага в тексте JSON: от «"eid": {» до парной закрывающей скобки."""
    key = f'"{eid}": {{'
    start = text.index(key)
    depth, in_str, esc = 0, False, False
    for i in range(start + len(key) - 1, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return start, i
    raise ValueError(f"не найден конец объекта {eid}")


def add_fields(text, eid, fields):
    start, end = block_span(text, eid)
    block = text[start:end]
    if '"seal":' in block:
        return text, False
    m = re.search(r'\n( +)"name":', block)
    indent = m.group(1) if m else "   "
    line_start = text.rfind("\n", 0, end) + 1
    body = text[:line_start].rstrip("\n")
    added = ",\n".join(f'{indent}"{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in fields.items())
    return body + ",\n" + added + "\n" + text[line_start:], True


def main():
    text = open(P, encoding="utf-8").read()
    data = json.loads(text)
    changed = 0
    for eid, fields in SEALS.items():
        if eid not in data["enemies"]:
            print("нет врага:", eid)
            continue
        text, added = add_fields(text, eid, fields)
        changed += added
        if not added:
            print("уже есть печать:", eid)
    if changed:
        json.loads(text)                                       # проверка, что JSON цел
        open(P, "w", encoding="utf-8", newline="").write(text)
    print("печатей:", len(SEALS), "—", ", ".join(SEALS))


if __name__ == "__main__":
    main()
