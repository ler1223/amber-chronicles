"""Профиль «Спуска»: открытые вехи и победы между забегами.

Профиль отдельный от сохранения забега: он не стирается при гибели.
Файл — save/descent_profile.json рядом с сохранением забега.
"""
import json
import os

from . import milestones as MS

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "save", "descent_profile.json")
VERSION = 1


def default():
    return {"version": VERSION, "max_milestone": MS.DEFAULT,
            "last_milestone": MS.DEFAULT, "wins": 0, "best_depth": 0,
            "prologue_done": False}


def normalize(d):
    out = default()
    if isinstance(d, dict):
        out.update(d)
    out["version"] = VERSION
    out["max_milestone"] = MS.clamp(out.get("max_milestone", MS.DEFAULT))
    out["last_milestone"] = min(MS.clamp(out.get("last_milestone", out["max_milestone"])),
                                out["max_milestone"])
    out["wins"] = max(0, int(out.get("wins", 0) or 0))
    out["best_depth"] = max(0, int(out.get("best_depth", 0) or 0))
    return out


def load(path=PATH):
    try:
        with open(path, encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError, TypeError):
        return default()


def save(profile, path=PATH):
    profile = normalize(profile)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return profile


def win(profile, milestone, depth=0):
    """Победа на вехе: следующая веха открывается, если она ещё не открыта."""
    profile = normalize(profile)
    profile["wins"] += 1
    profile["best_depth"] = max(profile["best_depth"], int(depth or 0))
    n = MS.clamp(milestone)
    unlocked = None
    if n >= profile["max_milestone"] and n < MS.MAX:
        profile["max_milestone"] = n + 1
        profile["last_milestone"] = profile["max_milestone"]
        unlocked = profile["max_milestone"]
    return profile, unlocked
