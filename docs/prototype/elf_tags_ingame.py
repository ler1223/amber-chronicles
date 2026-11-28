import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import pygame
pygame.init(); pygame.display.set_mode((1, 1))
from deck import model as M, cardface as CF

run = M.Run(seed=1, hero="elf")
BG = (17, 16, 20); INK = (238, 232, 220); DIM = (170, 165, 175); GOLD = (255, 214, 120)
ids = ["e_twin_stars", "e_constellation", "e_thorn_graft", "e_sleeping_bud", "e_twoleaf", "e_moon_shield"]

def text(surf, s, pos, size, col=INK, bold=False):
    surf.blit(CF.font(size, bold).render(s, True, col), pos)

surf = pygame.Surface((1700, 1420)); surf.fill(BG)
text(surf, "ТЕГИ КАРТ ЭЛЬФА — В ИГРЕ", (40, 24), 38, GOLD, True)
text(surf, "гербы школ · до 2 тегов · правила 2×/замок · текст без дублей", (42, 72), 17, DIM)
for i, cid in enumerate(ids):
    img = CF.face(M.Card(cid, run.defs))
    img = pygame.transform.smoothscale(img, (280, 420))
    x = 40 + (i % 3) * 550
    y = 120 + (i // 3) * 470
    surf.blit(img, (x, y))
    text(surf, run.defs[cid]["name"], (x, y + 424), 18, INK, True)
text(surf, "В РУКЕ — ТОЛЬКО ИКОНКИ (184 px)", (40, 1050), 18, GOLD, True)
for i, cid in enumerate(("e_twin_stars", "e_thorn_graft", "e_sleeping_bud", "e_twoleaf")):
    img = pygame.transform.smoothscale(CF.face(M.Card(cid, run.defs), width=184), (184, 276))
    surf.blit(img, (40 + i * 210, 1080))
out = os.path.join(ROOT, "docs", "prototype", "elf_tags_ingame.png")
pygame.image.save(surf, out)
print("saved", out)
