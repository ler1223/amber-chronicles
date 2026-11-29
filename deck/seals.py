"""Печати элит: одно правило боя, которое меняет решения, а не только числа.

Печать задаётся у врага в data/deck/enemies.json (seal, seal_name, seal_about) и
срабатывает через хуки боя. Сейчас реализована «Голод»: элита пожирает павших рядом.
"""
from sim.combat import ENEMY
from sim.grid import cheb

HUNGER_RANGE = 3
HUNGER_STACKS = 4


def owners(battle):
    """Живые элиты с печатью."""
    return [u for u in battle.foes() if (u.edef or {}).get("seal")]


def on_enemy_death(battle, dead):
    """Смерть врага: печати элит могут среагировать. Вызывается из Battle.die."""
    if dead.team != ENEMY or getattr(dead, "obj", False):
        return
    for owner in owners(battle):
        if owner.edef.get("seal") == "hunger":
            hunger(battle, owner, dead)


def hunger(battle, owner, dead):
    """Голод: труп рядом кормит элиту; четвёртая смерть — обжорство."""
    if cheb(owner.cell, dead.cell) > HUNGER_RANGE:
        return
    owner.ds["strength"] += 2
    heal = min(6, owner.max_hp - owner.hp)
    if heal:
        owner.hp += heal
        battle.c.emit("heal", unit=owner, amount=heal)
    owner.hunger = getattr(owner, "hunger", 0) + 1
    battle.fx("status", unit=owner, el="rally")
    battle.say(f"Печать голода: {owner.name} пожирает {dead.name} (+2 силы, +6 HP)", (240, 180, 120))
    if owner.hunger == HUNGER_STACKS and not getattr(owner, "gorged", False):
        owner.gorged = True
        owner.speed += 1
        owner.ds["strength"] += 2
        owner.shield += 10
        battle.c.emit("shield", unit=owner, amount=10)
        battle.say(f"{owner.name}: обжорство! +1 ход, +2 силы, щит 10", (255, 150, 90))
