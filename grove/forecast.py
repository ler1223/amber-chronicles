"""Прогноз до следующего ручного выбора, без изменения живого боя."""
from copy import deepcopy

from deck.model import Card
from deck.relic_choice import RelicChoice


def forecast_play(b, card, mode, target, *, resources=None):
    # Справочники занимают большую часть графа. Состояние, включая генераторы
    # случайных чисел, карты, поле и печати, копируем вместе с выбранной целью.
    catalogs = (b.gd, b.c.data, b.run.data, b.journey.data, b.c.cfg, b.c.tags, b.c.rules.rules)
    memo = {id(x): x for x in catalogs}
    memo[id(b.run.defs)] = b.run.defs.copy()
    memo[id(b.c.events)] = []
    trial, chosen, aim = deepcopy((b, card, target), memo)
    trial.journey.path = None
    pairs = list(zip(b.c.units, trial.c.units))
    # Создание временных карт в копии не должно менять номера следующих карт.
    serial = Card._n
    try:
        job = trial.play(chosen, mode, aim)
        try:
            for event in job:
                if isinstance(event, RelicChoice) and event.prompt == "Дополнительный шаг":
                    continue
                if isinstance(event, RelicChoice) or (event and event[0] == "chain_choice"):
                    return None
        finally:
            job.close()
    finally:
        Card._n = serial
    if resources is not None and getattr(trial, "techniques", None):
        resources.update(energy=trial.energy, switches=min(2, trial.techniques.switches),
                         arrows=trial.techniques.arrows)
    result = {}
    for i, (unit, after) in enumerate(pairs):
        if not unit.alive or unit.team == b.hero.team or unit.obj:
            continue
        hp = max(0, unit.hp - max(0, after.hp))
        shield = max(0, unit.shield - after.shield)
        if hp or shield or not after.alive:
            result[i] = (hp, not after.alive, shield)
    return result or None
