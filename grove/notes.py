"""Заметки по картам из Полигона Рощи.

Одна накапливаемая заметка на карту: новые записи дописываются с датой и временем.
Хранится в save/grove_card_notes.json, рядом пишется читаемый grove_card_notes.md.
"""
import json
import os
from datetime import datetime
from pathlib import Path

import pygame

from ui import theme as T
from .panels import DIM, GOLD, GREEN, PAPER, button, wrap_text

DEFAULT_JSON = Path(__file__).resolve().parents[1] / "save" / "grove_card_notes.json"


def draw_note_mark(surf, rect):
    """Маленький янтарный маркер заметки на карте."""
    r = pygame.Rect(rect.x + 5, rect.y + 5, 22, 18)
    pygame.draw.rect(surf, (38, 30, 18), r, border_radius=5)
    pygame.draw.rect(surf, GOLD, r, 1, border_radius=5)
    T.text(surf, "!", r.center, 13, GOLD, True, center=True)


def _fit(text, size, width):
    text = str(text)
    if T.font(size).size(text)[0] <= width:
        return text
    while text and T.font(size).size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


class NoteEditor:
    """Поле ввода заметки к карте поверх текущего экрана."""

    def __init__(self, notes, card, hero=None):
        self.notes = notes
        self.cid = card.cid
        self.name = card.name
        self.hero = hero
        self.text = ""
        self.save_rect = pygame.Rect(0, 0, 0, 0)
        self.cancel_rect = pygame.Rect(0, 0, 0, 0)

    def handle(self, ev):
        if ev.type == pygame.TEXTINPUT:
            if len(self.text) < 400:
                self.text += ev.text.replace("\n", " ")
            return None
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                return "cancel"
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return "save"
            if ev.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            return None
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.save_rect.collidepoint(ev.pos):
                return "save"
            if self.cancel_rect.collidepoint(ev.pos):
                return "cancel"
        return None

    def save(self):
        return self.notes.add(self.cid, self.name, self.text, self.hero)

    def draw(self, surf, W, H, mouse=None):
        shade = pygame.Surface((W, H), pygame.SRCALPHA)
        shade.fill((6, 10, 8, 188))
        surf.blit(shade, (0, 0))
        panel = pygame.Rect(W // 2 - 390, H // 2 - 155, 780, 310)
        T.frame(surf, panel, 250, accent=GOLD, fill=(19, 29, 25), corners=False, radius=10)
        T.text(surf, "Заметка · " + _fit(self.name, 20, panel.w - 190), (panel.x + 22, panel.y + 16),
               20, GOLD, True)
        T.text(surf, self.cid, (panel.right - 22 - T.font(11).size(self.cid)[0], panel.y + 22),
               11, DIM)
        T.text(surf, "Новая запись допишется к карте с датой и временем", (panel.x + 22, panel.y + 48),
               13, GREEN)
        old = self.notes.text(self.cid)
        y = panel.y + 78
        if old:
            rows = wrap_text(surf, old, 13, panel.w - 48)
            shown = rows[-4:]
            for line in shown:
                T.text(surf, line, (panel.x + 22, y), 13, (196, 207, 185))
                y += 18
            if len(rows) > len(shown):
                T.text(surf, "…", (panel.x + 22, y), 13, DIM)
        else:
            T.text(surf, "Заметок к этой карте пока нет", (panel.x + 22, y), 13, DIM)
        field = pygame.Rect(panel.x + 20, panel.bottom - 92, panel.w - 40, 38)
        T.frame(surf, field, 250, accent=(126, 145, 112), fill=(11, 18, 15), corners=False, radius=5)
        shown = self.text or "Что не так с картой?"
        col = PAPER if self.text else DIM
        T.text(surf, shown, (field.x + 12, field.y + 9), 16, col)
        if int(pygame.time.get_ticks() / 500) % 2 == 0:
            cx = field.x + 12 + T.font(16).size(self.text)[0] + 2
            pygame.draw.line(surf, GOLD, (cx, field.y + 8), (cx, field.bottom - 8), 2)
        self.cancel_rect = pygame.Rect(panel.right - 260, panel.bottom - 44, 110, 32)
        self.save_rect = pygame.Rect(panel.right - 140, panel.bottom - 44, 120, 32)
        mouse = mouse or (0, 0)
        button(surf, self.cancel_rect, "Отмена", self.cancel_rect.collidepoint(mouse))
        button(surf, self.save_rect, "Сохранить", self.save_rect.collidepoint(mouse))
        T.text(surf, "Enter — сохранить · Esc — отмена · Backspace — стереть", (panel.x + 22, panel.bottom - 36),
               13, DIM)



class CardNotes:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DEFAULT_JSON
        self.md_path = self.path.with_suffix(".md")
        self.data = {}
        self.load()

    def load(self):
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            raw = {}
        self.data = raw if isinstance(raw, dict) else {}
        return self.data

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)
        self._write_md()

    def _write_md(self):
        out = ["# Заметки по картам «Лунной рощи»", ""]
        entries = [(cid, rec) for cid, rec in self.data.items()
                   if isinstance(rec, dict) and (rec.get("text") or "").strip()]
        if not entries:
            out.append("_Пока пусто._")
        for cid, rec in sorted(entries, key=lambda kv: (str(kv[1].get("name", kv[0])).casefold(), kv[0])):
            name = rec.get("name") or cid
            out.append(f"## {name} · `{cid}`")
            meta = []
            if rec.get("hero"):
                meta.append(f"герой при проверке: {rec['hero']}")
            if rec.get("updated"):
                meta.append(f"обновлено: {rec['updated']}")
            if meta:
                out.append("*" + " · ".join(meta) + "*")
            out.append("")
            out.append(str(rec.get("text", "")).strip())
            out.append("")
        try:
            self.md_path.parent.mkdir(parents=True, exist_ok=True)
            self.md_path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
        except OSError:
            pass

    def text(self, cid):
        rec = self.data.get(cid)
        return str(rec.get("text", "")) if isinstance(rec, dict) else ""

    def has(self, cid):
        return bool(self.text(cid).strip())

    def count(self):
        return sum(1 for cid in self.data if self.has(cid))

    def add(self, cid, name, entry, hero=None, now=None):
        entry = " ".join(str(entry or "").split())
        if not entry:
            return False
        moment = now or datetime.now()
        stamp = moment.strftime("%d.%m %H:%M")
        rec = self.data.get(cid)
        if not isinstance(rec, dict):
            rec = {}
        old = str(rec.get("text", "")).rstrip()
        rec.update(name=name or rec.get("name") or cid, hero=hero or rec.get("hero"),
                   text=(old + "\n" if old else "") + f"[{stamp}] {entry}",
                   updated=moment.isoformat(timespec="seconds"))
        self.data[cid] = rec
        self._save()
        return True

    def remove(self, cid):
        if cid in self.data:
            del self.data[cid]
            self._save()
            return True
        return False
