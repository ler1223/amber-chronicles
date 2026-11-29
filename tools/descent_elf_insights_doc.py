"""Сгенерировать docs/elf_insights_rest.md по фактическим данным карт."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from deck import model as M

CARDS = os.path.join(ROOT, "data", "deck", "cards.json")
OUT = os.path.join(ROOT, "docs", "elf_insights_rest.md")
DONE = {
    "e_basic_attack", "e_basic_defense", "e_basic_move", "e_firefly", "e_moon_shield",
    "e_call_fae", "e_fae_ring", "e_pollen", "e_fae_crown", "e_forest_pact",
    "e_star_well", "e_morning_star", "e_twoleaf", "e_grove_compass", "e_twin_stars",
    "e_moon_arrow", "e_sleep", "e_thorn_court", "e_fate_thread", "e_fae_roar",
}


def plain(main, exhaust=False, tags=()):
    return M.plain(M.phrase(main, exhaust, tags=tags)).replace("\n", " / ")


def main():
    with open(CARDS, encoding="utf-8") as f:
        cards = json.load(f)["cards"]
    lines = [
        "# Прозрения эльфа: массовый проход остальных карт",
        "",
        "Дата: 2026-11-29. Для каждой карты — пять именованных веток. "
        "Имена веток сейчас собраны как «название карты: роль ветки»; после игровых тестов их можно переименовать вручную.",
        "",
        "| Карта | Пять прозрений |",
        "|---|---|",
    ]
    for cid, c in cards.items():
        if not cid.startswith("e_") or not c.get("growth") or c.get("category") == "token" or cid in DONE:
            continue
        opts = c["growth"][0]["options"]
        parts = []
        for o in opts:
            card = M.Card(cid, cards, picks=[opts.index(o)])
            extras = M.card_extras(card.d, tags=card.tags)
            text = plain(o["main"], bool(o.get("exhaust")))
            if extras:
                text += " " + extras.replace("\n", " / ")
            parts.append(f"**{o['label']}** — {text}")
        lines.append(f"| **{c['name']}** `{cid}` | " + "<br>".join(parts) + " |")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("written", OUT, "rows", len(lines) - 5)


if __name__ == "__main__":
    main()
