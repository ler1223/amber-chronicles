"""Подсказки при наведении на объекты, созданные на поле боя."""
from . import arsenal, enemy_view

BANNERS = {
    "3": ("Поднять знамя", "В начале твоего хода соседние враги получают Надлом 2."),
    "acc_breath": ("Ровное дыхание", "В начале хода рядом с ним: +2 Разгона."),
    "temper": ("Холодная ковка", "Начни ход рядом с ним: 6 защиты и контратака."),
    "unbreak": ("Стальной обет", "Начни ход рядом с ним: сохрани половину защиты и получи 2 шипа."),
}


def _cap(text):
    return text[:1].upper() + text[1:] if text else text


def object_cells(b):
    cells = set()
    opp = getattr(b, "opposition", None)
    if opp is not None:
        cells.update(v.cell for v in getattr(opp, "pieces", ()) if getattr(v, "alive", True))
    if getattr(b, "field_tiles", None):
        cells.update(b.field_tiles)
    company = getattr(b, "company", None)
    if company is not None:
        cells.update(company.walls)
        cells.update(company.banners)
        cells.update(company.posts)
    if getattr(b, "traps", None):
        cells.update(b.traps)
    tech = getattr(b, "techniques", None)
    if tech is not None:
        cells.update(tech.traps)
        cells.update(d.cell for d in getattr(tech, "dummies", ()))
        if getattr(tech, "decoy", None) is not None:
            cells.add(tech.decoy)
    if getattr(b, "graves", None):
        cells.update(b.graves)
    if getattr(b, "snares", None):
        cells.update(b.snares)
    return cells


def has_object(b, cell):
    return cell is not None and cell in object_cells(b)


def rows(b, cell):
    """Строки подсказки [(заголовок, описание, цвет)] для всех объектов на клетке."""
    out = []
    if cell is None:
        return out
    opp = getattr(b, "opposition", None)
    if opp is not None:
        v = opp.at(cell)
        if v is not None and getattr(v, "alive", True):
            kind = v.kind
            payload = getattr(v, "payload", None)
            card_name = getattr(payload, "name", None)
            title = v.name
            if kind in ("crystal", "loot") and card_name:
                title += f" · «{card_name}»"
            detail = enemy_view.DETAILS.get(kind, "")
            if kind in ("crystal", "loot") and card_name:
                detail = f"Внутри: «{card_name}». " + detail
            lines = [detail] if detail else []
            if kind in ("spore", "bone", "grave", "bomb", "loot", "ice") and getattr(v, "due", None) is not None:
                lines.append(f"Осталось ходов: {max(1, v.due - b.turn + 1)}.")
            if kind == "bomb" and len(opp.of("bomb")) > 1 and opp.fused(v.owner):
                lines.append("Связанные бомбы: взрыв заденет линию между ними.")
            out.append((title, "\n".join(lines), (255, 160, 130)))

    tiles = getattr(b, "field_tiles", None) or {}
    if cell in tiles:
        kind, amount = tiles[cell]
        company = getattr(b, "company", None)
        if kind == "flag":
            banner = company.banners.get(cell) if company is not None else None
            base = "Знамя"
            if banner in BANNERS:
                name, special = BANNERS[banner]
                title = f"Знамя · {name}"
                body = _cap(arsenal.TILES["flag"][1]) + "\n" + special
            else:
                title = base
                body = _cap(arsenal.TILES["flag"][1])
            out.append((title, body, arsenal.TILES["flag"][2]))
        elif kind == "post":
            value = company.posts.get(cell, 0) if company is not None else max(0, amount - 1)
            title, text, color = arsenal.TILES["post"]
            out.append((title, text + f"\nЗакалка: {value}/3.", color))
        elif kind in arsenal.TILES:
            title, text, color = arsenal.TILES[kind]
            body = _cap(text)
            if kind == "kiln":
                body += f"\nСейчас: {min(5, int(amount))} жара."
            out.append((title, body, color))
        else:
            out.append((str(kind), "", (200, 200, 200)))

    company = getattr(b, "company", None)
    if company is not None and cell in company.walls:
        out.append(("Частокол",
                    "Перекрывает клетку до начала твоего хода. Об него можно ударить, столкнув врага.",
                    (206, 145, 71)))

    traps = getattr(b, "traps", None) or {}
    tech = getattr(b, "techniques", None)
    trap_kind = tech.traps.get(cell) if tech is not None else None
    if trap_kind is not None:
        damage = traps.get(cell, 0)
        if trap_kind == "spikes":
            out.append(("Шипы на тропе",
                        f"Враг, вошедший сюда, получает {damage} урона и Кровотечение 2. Одноразовые.",
                        (237, 96, 57)))
        elif trap_kind == "pit":
            hit = f"{damage} урона и " if damage else ""
            out.append(("Ловчая яма",
                        f"Враг, вошедший сюда, получает {hit}Корни 1; соседние враги притягиваются на 1 клетку. "
                        "Одноразовая.", (160, 124, 224)))
        elif trap_kind == "spores":
            hit = f"{damage} урона, а " if damage else ""
            out.append(("Споры",
                        f"При входе: {hit}враги в радиусе 1 получают 6 Яда. Не останавливает.",
                        (159, 221, 78)))
        else:
            out.append(("Ловушка",
                        f"Враг, вошедший сюда, получает {damage} урона и Корни 1. Одноразовая.",
                        (160, 124, 224)))
    elif cell in traps:
        out.append(("Капкан",
                    f"Враг, вошедший сюда, получает {traps.get(cell, 0)} урона и Корни 1. Одноразовый.",
                    (237, 96, 57)))

    if tech is not None:
        if any(d.cell == cell for d in getattr(tech, "dummies", ())):
            out.append(("Мишень",
                        "Соломенная мишень: в неё можно отскочить стрелой или притянуть к ней врага.",
                        (235, 185, 101)))
        if getattr(tech, "decoy", None) == cell:
            out.append(("Ложная цель",
                        "Отвлекает выбранного врага: он пойдёт к ней вместо героя, а затем исчезнет.",
                        (142, 223, 225)))

    graves = getattr(b, "graves", None) or {}
    if cell in graves:
        out.append(("Могила",
                    "В начале следующего хода здесь восстанет враг. Займи клетку, чтобы не дать ему подняться.",
                    (211, 191, 255)))

    snares = getattr(b, "snares", None) or {}
    if cell in snares:
        out.append(("Силки", "Враг, вошедший на эту клетку, обездвиживается.", (247, 178, 74)))
    return out
