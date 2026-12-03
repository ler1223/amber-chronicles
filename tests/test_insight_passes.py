"""Полный проход прозрений: имена, пять веток и комбинации Жреца."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import deck.model as M  # noqa: E402

DATA = M.load()
HEROES = ("merc", "hunter", "pyro", "priest")
PREFIX = {"merc": "m_", "hunter": "h_", "pyro": "p_", "priest": "sc_"}
GENERIC = {
    "Сильнее", "Острее", "Крепче", "Больше", "Дальше", "С добором", "Добрать",
    "С защитой", "С щитом", "Под щитом", "Со щитом", "С меткой", "С энергией",
    "В серии", "С уязвимостью", "Уязвить", "С разгоном", "С толчком", "Кровью",
    "Сохранение", "Мощь", "Шире", "Издалека", "Глубже", "С разбега", "Отклик",
    "Первой", "Метка", "Отход", "С кровью", "Задел", "Урон", "И жар", "Горение",
    "Жгучий", "Жар", "Лечение", "Ослабить", "Оглушить",
}
HP_ALLOWED = {"m_bloodpact", "m_rising", "m_limit", "h_bloodlust", "p_stoke"}


def hero_cards(hero):
    prefix = PREFIX[hero]
    for cid, d in DATA["cards"]["cards"].items():
        if not cid.startswith(prefix):
            continue
        if d.get("category") in ("basic", "token"):
            continue
        if d.get("token") or d.get("status") or d.get("battle_only") or d.get("no_insight"):
            continue
        yield cid, d


def test_all_hero_cards_have_five_unique_named_branches():
    for hero in HEROES:
        for cid, d in hero_cards(hero):
            growth = d.get("growth") or []
            assert growth and len(growth[0].get("options", [])) == 5, cid
            labels = [o.get("label") for o in growth[0]["options"]]
            assert len(set(labels)) == 5, (cid, labels)
            assert not (set(labels) & GENERIC), (cid, labels)


def test_hp_is_not_a_mass_cost():
    for hero in HEROES:
        for cid, d in hero_cards(hero):
            for option in d["growth"][0]["options"]:
                raw = str(option.get("levels") or option.get("main") or "")
                if "lose_hp" in raw:
                    assert cid in HP_ALLOWED, (cid, option.get("label"))


def test_priest_insights_are_action_combinations():
    for cid, d in hero_cards("priest"):
        if d.get("category") != "hero":
            continue
        for pick, option in enumerate(d["growth"][0]["options"]):
            acts = option.get("acts") or []
            assert acts, (cid, pick)
            assert all(a.get("m") in ("attack", "defense", "move", "curse", "gift", "summon") for a in acts)
            assert option.get("main", {}).get("say"), (cid, pick)
            card = M.Card(cid, DATA["cards"]["cards"], picks=[pick])
            assert card.text("main") and card.d.get("acts") == acts, (cid, pick)
