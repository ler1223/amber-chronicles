"""Справочник CZN: effects.json, characters.json и поиск czn_lookup."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CZ = os.path.join(ROOT, "data", "czn")
sys.path.insert(0, os.path.join(ROOT, "tools"))

import czn_lookup as L  # noqa: E402


def _load(name):
    return json.load(open(os.path.join(CZ, name), encoding="utf-8"))


def test_effects_catalog_complete():
    data = _load("effects.json")
    effects = data["effects"]
    assert data["count"] == 158 and len(effects) == 158
    assert len({e["name"] for e in effects}) == 158
    assert {"Agony", "Quietus", "Ravage", "Vulnerable", "Zero In"} <= {e["name"] for e in effects}
    for e in effects:
        assert e["name"] and e["type"] and e["text"] and e["ru"], e["name"]
        assert e["group"] in ("core", "keyword", "mechanic", "synergy"), e["name"]


def test_effect_owners_exist_in_catalog():
    cards = _load("cards.json")["cards"]
    names = {c["character"] for c in cards}
    for e in _load("effects.json")["effects"]:
        for owner in (e.get("owner") or "").split(","):
            owner = owner.strip()
            if owner:
                assert owner in names, (e["name"], owner)


def test_characters_roster_matches_catalog():
    cards = _load("cards.json")["cards"]
    roster = _load("characters.json")["combatants"]
    by_name = {c["name"]: c for c in roster}
    assert len(roster) == 38 and len(by_name) == 38
    catalog_combatants = {c["character"] for c in cards if c["slot"] != "Partners"}
    assert set(by_name) == catalog_combatants
    classes = {"Striker", "Vanguard", "Ranger", "Hunter", "Psionic", "Controller"}
    attributes = {"Passion", "Instinct", "Void", "Order", "Justice"}
    for c in roster:
        assert c["class"] in classes and c["attribute"] in attributes, c["name"]
        assert c["mechanics"] and c["uniques"], c["name"]


def test_lookup_search_helpers():
    assert L.find_character("tressa") == "Tressa"
    assert L.find_character("Arwen") == "Arwen"
    quietus = L.search_cards(trait="Quietus")
    assert len(quietus) == 19
    assert sum(c["variant"] == "Base" for c in quietus) == 4
    assert {c["character"] for c in L.search_cards(query="Agony")} >= {"Tressa", "Olga"}
    names = {e["name"] for e in L.search_effects("Ravage")}
    assert {"Ravage", "Afterglow", "Ember"} <= names
    free = L.search_cards(character="Tressa", free_only=True, base_only=True)
    assert free and all(c["variant"] == "Base" and not c.get("adapted_as") for c in free)


def test_mechanics_doc_covers_roster_and_effects():
    text = open(os.path.join(ROOT, "docs", "czn_mechanics.md"), encoding="utf-8").read()
    for e in _load("effects.json")["effects"]:
        assert f"**{e['name']}**" in text, e["name"]
    for c in _load("characters.json")["combatants"]:
        assert f"**{c['name']}**" in text, c["name"]
    assert "<!--" not in text
