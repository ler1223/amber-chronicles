"""Выбранные карты CZN для Эльфа и нейтралов «Спуска».

Базовые карты и выбранные эпифании живут отдельными картами: прозрения в «Спуске»
не удешевляют карту, поэтому каждая отмеченная версия — самостоятельная запись.
Нейтральные карты добавляются в общий пул всем героям, карты Эльфа — только ему.
"""
from .content import card


def op(kind, n=0, **kw):
    d = {"op": kind, "n": n}
    d.update(kw)
    return d


def note(text):
    return {"op": "note", "text": text}


def iff(cond, *, do=None, plus=None, mult=None, repeat=None):
    d = {"when": cond}
    if do:
        d["do"] = list(do)
    if plus is not None:
        d["plus"] = plus
    if mult is not None:
        d["mult"] = mult
    if repeat is not None:
        d["repeat"] = repeat
    return d


def _make(cid, name, cost, tags, target, ops, *, type, rarity, category="hero",
          rules=(), art="mirror_pool", vfx="focus", conds=None, token=False, **main):
    d = card(name, cost, tags, target, ops, rarity=rarity, rules=rules, category=category, **main)
    d["type"] = type
    d["main"]["vfx"] = vfx
    d["ill"] = [art, 0.5, 0.5, 1.0]
    if conds:
        d["main"]["if"] = list(conds)
    if rarity >= 4:
        d["grove_rarity"] = "Легендарная" if rarity >= 5 else "Эпическая"
    if rarity >= 5:
        d["deck_unique"] = True
    if token:
        d["token"] = True
        d["exhaust"] = True
    return cid, d


NEUTRAL_CARDS = {}
NEUTRAL_IDS = []


def neutral(cid, name, cost, tags, target, ops, **kw):
    _, d = _make(cid, name, cost, tags, target, ops, category="neutral", **kw)
    NEUTRAL_CARDS[cid] = d
    NEUTRAL_IDS.append(cid)


# ---------------------------------------------------------------- Нейтралы
neutral("n_czn_shuffle_iv", "Перетасовка · IV", 0, "Комбо", "self",
        [dict(op("recycle", 5, optional=True, prompt="Верни карты из сброса наверх добора"),
              text="Выбери до 5 карт в сбросе и положи их наверх добора.")],
        type="skill", rarity=3, rules=("exhaust",), art="mirror_pool", vfx="focus")
NEUTRAL_CARDS["n_czn_shuffle_iv"]["ill"][1] = 0.46

neutral("n_czn_shuffle_v", "Перетасовка · V", 1, "Комбо|Защита", "self",
        [op("draw", 3), op("discard_choose", 1)],
        type="skill", rarity=3, art="mirror_pool", vfx="focus")
NEUTRAL_CARDS["n_czn_shuffle_v"]["ill"][1] = 0.47

neutral("n_mika_whirlpool", "Водоворот", 2, "Область|Дух", "self",
        [{"op": "all_foes", "do": [op("damage", 6)]},
         op("heal", 0, per={"what": "foes", "k": 3})],
        type="attack", rarity=4, art="salamander_nest", vfx="whirlwind")
NEUTRAL_CARDS["n_mika_whirlpool"]["ill"][1] = 0.45

neutral("n_mika_blessing_waves", "Благословение волн", 1, "Сохранение|Защита|Дух", "self",
        [op("heal", 5)],
        type="skill", rarity=3, rules=("retain",), art="card_e_dew", vfx="e_heal",
        conds=[iff({"k": "hand_max", "n": 2}, do=[op("heal", 4)])])
NEUTRAL_CARDS["n_mika_blessing_waves"]["ill"][1] = 0.48

neutral("n_narja_hunger", "Бездонный голод", 0, "Комбо", "self",
        [dict(op("discount", 1), text="Следующая карта в этот ход стоит на 1 меньше.")],
        type="skill", rarity=3, art="card_e_grove_gift", vfx="focus")
NEUTRAL_CARDS["n_narja_hunger"]["ill"][1] = 0.44

neutral("n_rei_strike_v", "Удар тьмы · V", 0, "Сохранение|Комбо", "self",
        [dict(op("discount", 1, basic=True), text="Следующая базовая карта в этот ход стоит 0.")],
        type="skill", rarity=3, rules=("retain",), art="mage_gas", vfx="focus")
NEUTRAL_CARDS["n_rei_strike_v"]["ill"][1] = 0.43

neutral("n_rei_condensation_v", "Сгущение тьмы · V", 1, "Постоянство|Комбо", "self", [],
        type="power", rarity=4, art="mirror_pool", vfx="focus",
        power={"on": "turn", "do": [op("empower", 3)]})
NEUTRAL_CARDS["n_rei_condensation_v"]["ill"][1] = 0.49


# ---------------------------------------------------------------- Эльф
ELF_CARDS = {}
ELF_TOKENS = {}


def elf(cid, name, cost, tags, target, ops, **kw):
    _, d = _make(cid, name, cost, tags, target, ops, **kw)
    ELF_CARDS[cid] = d


def elf_token(cid, name, tags, target, ops, **kw):
    _, d = _make(cid, name, 0, tags, target, ops, type=kw.pop("type"),
                 rarity=0, category="token", token=True, **kw)
    ELF_TOKENS[cid] = d


elf_token("t_doggie", "Пёсик", "Зверь|Связь", "enemy", [op("damage", 3)],
          type="attack", range=5, los=True, art="card_e_moon_wolf", vfx="power_strike")
elf_token("t_teddy", "Мишка", "Защита|Связь", "self", [op("block", 5), op("counter", 1)],
          type="skill", art="card_e_bear_guard", vfx="shield_wall")
elf_token("t_creation_star", "Создание★", "Фея|Создание", "enemy", [op("damage", 3)],
          type="attack", range=5, los=True, art="card_e_guiding_star", vfx="e_star_bolt")
elf_token("t_creation_star_max", "Создание★★★", "Фея|Создание", "enemy",
          [op("damage", 7), op("vulnerable", 1)],
          type="attack", range=5, los=True, art="card_e_morning_star", vfx="e_star_bolt")

elf("ec_protect_us", "Защити нас", 1, "Благословение|Связь|Защита", "self",
    [op("block", 5),
     dict(op("discount", 2, tag="Благословение"),
          text="Следующие 2 карты [Благословение] стоят на 1 меньше.")],
    type="skill", rarity=3, rules=("blessing",), art="card_e_grove_gift", vfx="blessing")
ELF_CARDS["ec_protect_us"]["ill"][1] = 0.44

elf("ec_fairy_tales", "Друзья из сказок", 1, "Создание|Фея|Связь", "self",
    [dict(op("choose_token", 1, pool=["t_doggie", "t_teddy"], prompt="Кого позвать?"),
          text="Выбери и создай «Пёсика» или «Мишку».")],
    type="skill", rarity=3, art="card_e_fae_ring", vfx="blessing")
ELF_CARDS["ec_fairy_tales"]["ill"][1] = 0.45

elf("ec_hero_to_all", "Герой для всех", 1, "Тишина|Связь|Фея", "self",
    [dict(op("draw", 3, link=True), text="Взять 3 карты. Они считаются связанными до конца хода.")],
    type="skill", rarity=3, rules=("quietus",), art="card_h_rng_hero", vfx="focus")
ELF_CARDS["ec_hero_to_all"]["ill"][1] = 0.46

elf("ec_hero_to_all_iii", "Герой для всех · III", 1, "Связь|Тишина|Комбо", "self",
    [op("draw", 1),
     dict(op("link_hand", filter="quietus"), text="Карты [Тишина] в руке считаются связанными до конца хода.")],
    type="skill", rarity=4, rules=("linked",), art="card_h_rng_hero", vfx="focus")
ELF_CARDS["ec_hero_to_all_iii"]["ill"][1] = 0.47

elf("ec_growing_creature", "Растущее создание", 1, "Создание|Сохранение|Фея", "self",
    [op("add_card", 1, card="t_creation_star", cname="Создание★")],
    type="skill", rarity=4, rules=("retain",), art="card_e_ivy_graft", vfx="e_regrowth")
creature = ELF_CARDS["ec_growing_creature"]
creature["reactions"] = {"retained": [op("add_card", 1, card="t_creation_star_max", cname="Создание★★★")]}
for _cid in (*NEUTRAL_IDS, *ELF_CARDS):
    _d = NEUTRAL_CARDS.get(_cid) or ELF_CARDS[_cid]
    _d["ill"] = [f"card_{_cid}", 0.5, 0.5, 1.0]
