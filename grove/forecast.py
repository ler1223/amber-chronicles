"""Прогноз до следующего ручного выбора, без изменения живого боя."""
from copy import deepcopy

from deck.model import Card
from deck.relic_choice import RelicChoice


def forecast_play(b, card, mode, target, *, resources=None, effects=None):
    # Справочники занимают большую часть графа. Состояние, включая генераторы
    # случайных чисел, карты, поле и печати, копируем вместе с выбранной целью.
    catalogs = (b.gd, b.c.data, b.run.data, b.journey.data, b.c.cfg, b.c.tags, b.c.rules.rules)
    memo = {id(x): x for x in catalogs}
    memo[id(b.run.defs)] = b.run.defs.copy()
    memo[id(b.c.events)] = []
    trial, chosen, aim = deepcopy((b, card, target), memo)
    trial.journey.path = None
    pairs = list(zip(b.c.units, trial.c.units))
    if effects is not None:
        trial.preview_links = []
        if trial.techniques:
            trial.techniques.preview_hits = []
            trial.techniques.preview_returns = []
    # Создание временных карт в копии не должно менять номера следующих карт.
    serial = Card._n
    try:
        job = trial.play(chosen, mode, aim)
        try:
            for event in job:
                if isinstance(event, RelicChoice) and event.prompt == "Дополнительный шаг":
                    continue
                if isinstance(event, RelicChoice) or (event and event[0] == "chain_choice"):
                    if effects is not None:
                        effects["choice"] = True
                    return None
        finally:
            job.close()
    finally:
        Card._n = serial
    if resources is not None and getattr(trial, "techniques", None):
        resources.update(energy=trial.energy, switches=min(2, trial.techniques.switches),
                         arrows=trial.techniques.arrows)
    if effects is not None:
        effects["hero_loss"] = max(0, b.hero.hp - trial.hero.hp)
        if getattr(trial, "opposition", None):
            effects["arcs"] = [line for _, lines in trial.opposition.arcs() for line in lines]
            effects["devices"] = {p.id: p.cell for p in trial.opposition.pieces}
        effects.update(energy=trial.energy, shield=trial.hero.shield, links=trial.preview_links,
                       lost_lead=[c.name for c in b.hand if c is not card and c.uid in b.lead_discounts
                                  and c.uid not in trial.lead_discounts],
                       returned=getattr(trial.techniques, "preview_returns", []))
        if trial.garden is not None:
            effects["fae"] = trial.garden.fae()
        if trial.techniques:
            tech = trial.techniques
            indices = {u: i for i, (_, u) in enumerate(pairs)}
            effects["route"] = [indices[u] for u in tech.preview_hits if u in indices]
            if card.cid in ("gh_mark_web", "gh_drive") or card.d[mode].get("link_pair"):
                effects["group"] = [indices[u] for u in tech.links if u in indices]
            effects["moon"] = tech.moon
            if tech.active("gh_sentry") and tech.arrows:
                effects["sentry"] = indices.get(tech.sentry_target())
        effects["status"] = [
            (i, label, after.ds.get(key, 0) - unit.ds.get(key, 0))
            for i, (unit, after) in enumerate(pairs)
            if unit.team != b.hero.team and after.alive and not unit.obj
            for key, label in (("bleed", "Кровотечение"), ("mark", "Метка"), ("poison", "Яд"), ("fracture", "Надлом"),
                               ("weak", "Слабость"), ("root", "Корни"), ("stun", "Оглушение"), ("burn", "Горение"))
            if after.ds.get(key, 0) != unit.ds.get(key, 0)]
    result = {}
    for i, (unit, after) in enumerate(pairs):
        if not unit.alive or unit.team == b.hero.team or unit.obj:
            continue
        hp = max(0, unit.hp - max(0, after.hp))
        shield = max(0, unit.shield - after.shield)
        if hp or shield or not after.alive:
            result[i] = (hp, not after.alive, shield)
    return result or None
