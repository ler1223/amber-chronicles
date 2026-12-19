"""Загадка Рощи: быстрый сбор колоды из трёх предложений и один сложный бой.

Маленький режим без сохранения и меты: пять выборов по одной карте из трёх,
затем один бой с Хранителем Загадки. Колода — пять базовых карт Эльфа и пять
выбранных. Загадка детерминирована по номеру: «Повторить» даёт те же три
предложения, «Новая» — новый номер.
"""
from copy import deepcopy
import math
import random
from types import SimpleNamespace

import pygame

from deck import model as M
from deck.screens.rendering import full_card_text, wide_layout
from ui import theme as T
from .panels import (DIM, GOLD, GREEN, PAPER, button, card_grid, draw_backdrop,
                     draw_face, frame, lines)
from .roster import NAMES
from .run import Journey
from .screens import GroveFightScreen

PICKS = 5
HERO = "elf"
DECK_SIZE = 10

# Три корзины предложений для каждого героя. В каждом предложении по одной
# карте из каждой корзины — выбор всегда между разными планами, а не между
# тремя почти одинаковыми ударами.
HERO_BUCKETS = {
    "elf": (
        ("e_call_fae", "e_firefly", "e_moon_arrow", "e_moon_shield", "e_pollen", "e_star_well",
         "e_morning_star", "e_star_rain", "e_sleep", "e_dew", "e_mirage", "e_last_star"),
        ("e_thorn_seed", "e_moon_flower", "e_hunting_vine", "e_glowing_moss", "e_thorn_court",
         "e_moon_wolf", "e_owl_herald", "e_deer_guide", "e_crusher_root", "e_grove_gift"),
        ("e_twin_stars", "e_ariadne_thread", "e_constellation", "e_moon_bridge", "e_fallen_leaf",
         "g_seam", "g_stitch", "g_veil", "e_guiding_star", "e_astral_step",
         "lunge", "lunge_rush", "sweep", "brace", "body_slam",
         "n_czn_precision", "n_czn_quick_shell", "n_czn_rally", "n_czn_soul_riff", "war_cry"),
    ),
    "pyro": (
        ("p_lance", "p_ember", "p_kindle", "p_chain", "p_whip", "p_rh_tremolo", "p_rh_chord",
         "p_rh_flame", "p_czn_soulfire", "p_czn_rising_dragon", "p_czn_encore",
         "p_czn_call_response", "p_czn_echo_abyss", "p_czn_black_hole"),
        ("p_wall", "p_stoke", "p_cool", "p_breath", "p_flame_armor", "p_ashstep", "p_rh_pause",
         "p_czn_unity", "n_czn_protective", "brace", "n_czn_soul_riff", "riposte"),
        ("p_czn_soliloquy", "p_rh_pickup", "p_rh_reprise", "p_melt", "lunge", "hook", "body_slam",
         "sweep", "n_czn_precision", "n_czn_quick_shell", "n_czn_rally", "n_czn_pierce",
         "war_cry", "shield_ram"),
    ),
    "merc": (
        ("lunge", "lunge_rush", "m_hit_back", "m_ram", "m_break", "m_runner", "m_bulldoze",
         "m_duel", "m_frenzy", "m_crush", "m_blood_rush", "m_temper"),
        ("shield_ram", "hook", "sweep", "wall_smash", "m_wallbash", "m_grapple", "m_pin",
         "m_fr_sledge", "m_fr_corner", "body_slam", "charge", "m_shieldbreak"),
        ("riposte", "brace", "m_bastion", "m_shieldwall", "m_receive", "m_duelist", "m_rally",
         "m_czn_rally", "n_czn_protective", "n_czn_precision", "n_czn_quick_shell",
         "n_czn_rally", "n_czn_soul_riff", "war_cry", "m_leech", "m_rend"),
    ),
    "hunter": (
        ("h_shoot_roll", "h_aimed", "h_marking", "h_up_mark", "h_long", "h_snipe", "h_pierce",
         "h_dmg_expose", "h_patient_shot", "h_jagged", "h_barrage", "h_rng_instant"),
        ("h_pin", "h_net", "h_trap", "h_spikes", "h_pit", "h_kick", "h_lure", "h_rapid",
         "h_second_wind", "h_ev_slip", "h_knife", "h_finish", "h_czn_multishot"),
        ("h_focus", "h_scope", "h_brush", "h_herbs", "h_arrow_well", "h_chain_draw",
         "h_czn_draw_release", "h_rng_repose", "h_dmg_pack_mark", "h_czn_drone_bomb",
         "h_rng_flashbang", "n_czn_protective", "n_czn_precision", "n_czn_rally",
         "n_czn_soul_riff", "brace", "riposte"),
    ),
}
ELF_BUCKETS = HERO_BUCKETS["elf"]

# Множители HP и урона Хранителя под героя: у Воина и Охотницы больше запаса
# и мобильности, поэтому для них страж крепче и бьёт сильнее.
PUZZLE_SCALES = {
    "elf": (1.0, 1.0),
    "pyro": (0.88, 0.95),
    "merc": (1.4, 1.3),
    "hunter": (1.7, 1.6),
}

# Хранитель Загадки: один страж с тремя вопросами-зонами и растущей силой.
# Победа — в темпе: затянешь бой, и «Ответы» станут смертельными.
PUZZLE_GUARDIAN = {
    "name": "Хранитель Загадки",
    "sprite": "bog_horror",
    "hp": 94,
    "speed": 3,
    "boss": True,
    "elite": False,
    "grow": 2,
    "role_name": "Страж · Контролёр",
    "tactic": "Три вопроса",
    "cycle": [
        {"kind": "zone", "name": "Первый вопрос: ряд", "dmg": 10, "shape": "row"},
        {"kind": "zone", "name": "Второй вопрос: крест", "dmg": 9, "shape": "cross"},
        {"kind": "shot", "name": "Третий вопрос: взгляд", "dmg": 9, "range": 6},
        {"kind": "melee", "name": "Ответ", "dmg": 11},
    ],
    "phases": [{
        "at": 0.5,
        "name": "Ответ найден",
        "enter": [{"kind": "block", "name": "Тишина", "n": 6}],
        "cycle": [
            {"kind": "charge", "name": "Бросок через чащу", "dmg": 10, "range": 5, "push": 1},
            {"kind": "zone", "name": "Эхо ряда", "dmg": 11, "shape": "row"},
            {"kind": "zone", "name": "Эхо креста", "dmg": 10, "shape": "cross"},
            {"kind": "melee", "name": "Последний довод", "dmg": 12},
        ],
    }],
    "about": "Страж-загадка. Бьёт по ряду, кресту и взглядом, а в ярости добавляет рывок и эхо. "
             "Каждый ход крепнет на 2 — уходи из отмеченных клеток и не затягивай бой.",
    "about_base": "Босс. Ряд, крест и взгляд; в ярости — рывок. Каждый ход крепнет на 2.",
}

PUZZLE_ROLE = "Страж · Контролёр"
PUZZLE_TACTIC = "Три вопроса"
PUZZLE_HINT = ("Бьёт по ряду, кресту и взглядом; в ярости — рывок. Каждый ход крепнет на +2. "
               "Уходи из отмеченных клеток и не затягивай бой.")
PUZZLE_LESSON = ("Собери колоду из пяти выборов. Хранитель бьёт по ряду, кресту и взглядом, "
                 "а в ярости — рывком; каждый ход он крепнет. Убивай его быстро или запасай защиту.")


def basic_deck_ids(data, hero=HERO):
    basic = data["heroes"]["heroes"][hero]["basic"]
    return [basic["attack"], basic["attack"], basic["defense"],
            basic["movement"], basic["movement"]]


def puzzle_deck_ids(data, seed, picks, hero=HERO):
    return tuple(basic_deck_ids(data, hero) + list(picks))


def puzzle_offers(seed, hero=HERO):
    """Пять троек карт, детерминированных номером загадки и героем."""
    buckets = HERO_BUCKETS.get(hero, HERO_BUCKETS[HERO])
    rng = random.Random((int(seed) * 1103515245 + 12345) & 0x7fffffff)
    used = set()
    offers = []
    for _ in range(PICKS):
        offer = []
        for bucket in buckets:
            available = [cid for cid in bucket if cid not in used]
            if not available:
                available = [cid for cid in bucket if cid not in offer]
            cid = rng.choice(available)
            used.add(cid)
            offer.append(cid)
        rng.shuffle(offer)
        offers.append(tuple(offer))
    return tuple(offers)


def card_defs(game):
    return game.journey.data["cards"]["cards"]


def puzzle_cards(game, seed, picks, hero=HERO):
    defs = card_defs(game)
    cards = [M.Card(cid, defs) for cid in puzzle_deck_ids(game.journey.data, seed, picks, hero)]
    for card in cards:
        card.heat_payment = hero == "pyro"
    return cards


def fit_text(text, size, width, bold=False):
    if T.font(size, bold).size(text)[0] <= width:
        return text
    while text and T.font(size, bold).size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


class PuzzleJourney(Journey):
    """Временный бой-загадка: без записи в сохранение и без наград."""

    def __init__(self, hero, seed, picks):
        hero = hero if hero in HERO_BUCKETS else HERO
        super().__init__(None, seed=seed, hero=hero)
        self.puzzle = True
        self.puzzle_seed = int(seed)
        self.puzzle_picks = tuple(picks)
        self.path = None
        self.seed = int(seed)
        self.attempt = 1
        self.data["enemies"]["enemies"]["puzzle_guardian"] = deepcopy(PUZZLE_GUARDIAN)
        self.level, self.school, self.cycle, self.stage = 1, 1, 0, 0
        self.phase = "battle"
        self.custom = True
        self.legacy = False
        self.packets = self.packet_open = False
        self.camp_pending = self.camp_heal = self.camp_kettle = None
        self.reward_step = "cards"
        self.branches = {}
        self.build_counts = {}
        self.cleared = set()
        self.record = 0
        self.history = []
        self.shown = {}
        self.marks = {}
        self.chips = []
        self.trial_records = {}
        self.trials_unlocked = False
        self._sortie = SimpleNamespace(
            name="Загадка Рощи", chapter="swamp", route=(("boss", "Загадка Рощи"),))
        deck_ids = puzzle_deck_ids(self.data, seed, picks, hero)
        run = M.Run(data=self.data, seed=self.seed, hero=hero, starter=list(deck_ids),
                    route=["swamp"], milestone=1)
        hp_k, dmg_k = PUZZLE_SCALES.get(hero, (1.0, 1.0))
        run.scale = lambda: (hp_k, dmg_k)
        run.deck = [M.Card(cid, run.defs) for cid in deck_ids]
        run.album = list(run.deck)
        if hero == "pyro":
            run._mark_heat_payment(run.deck)
        run.gold = 0
        run.relics = []
        run.relic_state = {}
        run.fight = run.kills = 0
        run.depth = 1
        run.hp = run.max_hp
        self.run = run
        self.voyage = None
        self.refresh_pyro()

    @property
    def sortie(self):
        return self._sortie

    @property
    def starting_lesson(self):
        return SimpleNamespace(theme="Загадка Рощи", lesson=PUZZLE_LESSON)

    def fight(self):
        return {
            "name": f"Загадка Рощи · № {self.puzzle_seed}",
            "map": "ex_horror_den",
            "hero": (1, 3),
            "enemies": [("puzzle_guardian", (8, 2))],
            "boss": False,
            "elite": False,
        }

    def save(self):
        return None


class PuzzleDraft:
    """Экран быстрого сбора: три карты, пять выборов и готовая колода."""

    def __init__(self, game, seed):
        self.game = game
        self.seed = int(seed)
        self.hero = game.journey.hero if game.journey.hero in HERO_BUCKETS else HERO
        self.offers = puzzle_offers(self.seed, self.hero)
        self.picks = []
        self.ready = False
        self.cards = {}
        self.hover = None
        self.mouse = (0, 0)
        self.pressed = None
        self.time = 0.0
        self.width = 1280
        self.x = 40
        self.relayout(1280, 800)

    def card(self, cid):
        if cid not in self.cards:
            self.cards[cid] = self.game.card(cid)
        return self.cards[cid]

    def offer_cards(self):
        return [self.card(cid) for cid in self.offers[len(self.picks)]]

    def deck_cards(self):
        return puzzle_cards(self.game, self.seed, self.picks, self.hero)

    def basic_hint(self):
        counts = {}
        for cid in basic_deck_ids(self.game.journey.data, self.hero):
            counts[cid] = counts.get(cid, 0) + 1
        parts = [f"{n}×{self.card(cid).name}" if n > 1 else self.card(cid).name
                 for cid, n in counts.items()]
        return "Базовые карты: " + " · ".join(parts)

    def relayout(self, width, height=800):
        self.width = width
        self.x = width // 2 - 600
        self.back_rect = pygame.Rect(self.x, 22, 158, 42)
        self.new_rect = pygame.Rect(self.x + 1000, 22, 200, 42)
        self.card_w, self.card_h = 224, 336
        gap = 40
        start = width // 2 - (3 * self.card_w + 2 * gap) // 2
        self.card_rects = [pygame.Rect(start + i * (self.card_w + gap), 136,
                                       self.card_w, self.card_h) for i in range(3)]
        self.panel = pygame.Rect(self.x + 40, 488, 1120, 244)
        self.deck_area = pygame.Rect(self.x + 52, 122, 1096, 348)
        self.fight_rect = pygame.Rect(self.x + 825, 666, 300, 50)
        self.rebuild_rect = pygame.Rect(self.x + 620, 672, 190, 38)

    def update(self, dt):
        self.time += dt

    def cancel_pointer(self):
        self.pressed = None

    def hovered_card(self):
        if self.ready or not (0 <= len(self.picks) < PICKS):
            return None
        for i, r in enumerate(self.card_rects):
            if r.collidepoint(self.mouse):
                return self.offer_cards()[i]
        return None

    def choose(self, index):
        if self.ready or not (0 <= len(self.picks) < PICKS):
            return
        if not (0 <= index < 3):
            return
        self.picks.append(self.offers[len(self.picks)][index])
        self.hover = None
        self.pressed = None
        if len(self.picks) == PICKS:
            self.ready = True

    def undo(self):
        if not self.picks:
            return
        self.picks.pop()
        self.ready = False
        self.hover = None

    def start_battle(self):
        if self.ready:
            self.game.puzzle_battle(self.seed, tuple(self.picks), self.hero)

    def hit(self, pos):
        if self.back_rect.collidepoint(pos):
            return "back"
        if self.new_rect.collidepoint(pos):
            return "new"
        if self.ready:
            if self.fight_rect.collidepoint(pos):
                return "fight"
            if self.rebuild_rect.collidepoint(pos):
                return "rebuild"
            return None
        for i, r in enumerate(self.card_rects):
            if r.collidepoint(pos):
                return ("card", i)
        return None

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            self.cancel_pointer()
            if ev.key == pygame.K_ESCAPE:
                self.game.leave_puzzle()
            elif ev.key == pygame.K_r:
                self.game.puzzle()
            elif ev.key == pygame.K_BACKSPACE:
                self.undo()
            elif self.ready and ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.start_battle()
            elif not self.ready and ev.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.choose(ev.key - pygame.K_1)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed = self.pressed, None
            if key is not None and key == self.hit(ev.pos):
                if key == "back":
                    self.game.leave_puzzle()
                elif key == "new":
                    self.game.puzzle()
                elif key == "fight":
                    self.start_battle()
                elif key == "rebuild":
                    self.picks, self.ready, self.hover = [], False, None
                elif isinstance(key, tuple) and key[0] == "card":
                    self.choose(key[1])

    def draw(self, surf):
        w, _ = wide_layout(surf)
        self.relayout(w, 800)
        draw_backdrop(surf, "swamp", camp=True)
        hot = self.hit(self.mouse)
        button(surf, self.back_rect, "В меню · Esc", hot == "back")
        button(surf, self.new_rect, "Другая загадка · R", hot == "new", size=16)
        kicker = f"ЗАГАДКА РОЩИ · {NAMES.get(self.hero, self.hero).upper()}"
        T.text(surf, kicker, (w // 2, 18), 12, GOLD, True, center=True, shadow=True)
        title = f"Загадка № {self.seed}"
        T.text(surf, title, (w // 2, 49), 34, PAPER, True, center=True, shadow=True)
        subtitle = ("Колода собрана · впереди один сложный бой" if self.ready else
                    "Быстрый сбор · пять карт из трёх предложений · один сложный бой")
        T.text(surf, subtitle, (w // 2, 86), 15, GREEN, center=True, shadow=True)
        self.draw_guardian_panel(surf, hot)
        if self.ready:
            self.draw_ready(surf, hot)
        else:
            self.draw_draft(surf, hot)
        footer = ("Enter — в бой   ·   Backspace — изменить выбор   ·   R — другая загадка   ·   Esc — в меню"
                  if self.ready else
                  "Клик или 1–3 — выбрать   ·   Backspace — отменить выбор   ·   R — другая загадка   ·   Esc — в меню")
        T.text(surf, footer, (w // 2, 760), 14, PAPER, center=True, shadow=True)

    def draw_draft(self, surf, hot):
        cards = self.offer_cards()
        hover = next((i for i, r in enumerate(self.card_rects) if r.collidepoint(self.mouse)), None)
        self.hover = hover
        chosen = hot[1] if isinstance(hot, tuple) else None
        for i, (r, card) in enumerate(zip(self.card_rects, cards)):
            active = hover == i or chosen == i
            dest = r.move(0, -10 if active else 0)
            draw_face(surf, dest, card)
            if active:
                pygame.draw.rect(surf, GOLD if i == chosen else GREEN, dest.inflate(8, 8), 3, border_radius=8)
            else:
                pygame.draw.rect(surf, (106, 103, 84), dest.inflate(4, 4), 2, border_radius=7)
            # Номер выбора над картой
            px, py = r.centerx, r.y - 18
            T.frame(surf, pygame.Rect(px - 15, py - 11, 30, 22), 236,
                    accent=GOLD if active else (93, 111, 95), fill=(22, 38, 35), corners=False, radius=11)
            T.text(surf, str(i + 1), (px, py), 14, GOLD if active else PAPER, True, center=True)

    def draw_ready(self, surf, hot):
        cards = self.deck_cards()
        grid = card_grid(cards, self.deck_area, max_width=116)
        for i, (r, card) in enumerate(grid):
            draw_face(surf, r, card)
            picked = i >= 5
            pygame.draw.rect(surf, GOLD if picked else (106, 103, 84), r.inflate(4, 4),
                             2 if picked else 1, border_radius=5)
        T.text(surf, "5 базовых карт + 5 твоих выборов", (self.deck_area.centerx, 111),
               14, GREEN, True, center=True, shadow=True)
        button(surf, self.fight_rect, "В бой · Enter", hot == "fight", size=20)
        button(surf, self.rebuild_rect, "Пересобрать", hot == "rebuild", size=16)

    def draw_guardian_panel(self, surf, hot):
        p = self.panel
        frame(surf, p)
        lx, ly = p.x + 20, p.y + 14
        T.text(surf, "СТРАЖ ЗАГАДКИ", (lx, ly), 12, GOLD, True)
        T.text(surf, "Хранитель Загадки", (lx, ly + 21), 24, PAPER, True, shadow=True)
        T.text(surf, f"{PUZZLE_ROLE} · Тактика: {PUZZLE_TACTIC}", (lx, ly + 55), 14, GREEN)
        lines(surf, PUZZLE_HINT, lx, ly + 80, 365, 14, DIM)
        self.draw_pips(surf, lx, p.bottom - 34)

        dx = p.x + 432
        pygame.draw.line(surf, (73, 80, 68), (dx, p.y + 16), (dx, p.bottom - 16), 1)
        rx, ry = dx + 22, p.y + 14
        rw = p.right - rx - 20
        if self.ready:
            T.text(surf, "КОЛОДА ГОТОВА", (rx, ry), 13, GOLD, True)
            lines(surf, "Пять выборов сделаны. Остался один бой: Хранитель Загадки ждёт на поляне. "
                        "Можно пересобрать эту же загадку или начать другую.",
                  rx, ry + 22, rw, 15, PAPER)
            names = ", ".join(self.card(cid).name for cid in self.picks)
            lines(surf, "Твои карты: " + names, rx, ry + 82, rw, 14, GREEN)
        else:
            n = len(self.picks)
            T.text(surf, f"ВЫБОР {n + 1} ИЗ {PICKS}", (rx, ry), 13, GOLD, True)
            card = self.hovered_card()
            if card is not None:
                T.text(surf, card.name, (rx, ry + 23), 21, PAPER, True, shadow=True)
                lines(surf, M.plain(full_card_text(card)), rx, ry + 51, rw, 14, PAPER)
            else:
                lines(surf, "Наведи курсор на карту, чтобы прочитать её эффект. "
                            "Выбери карту кликом или клавишей 1–3.", rx, ry + 25, rw, 15, PAPER)
            picked = ", ".join(self.card(cid).name for cid in self.picks)
            T.text(surf, "Выбрано: " + picked if picked else "Выбрано: пока пусто",
                   (rx, p.bottom - 33), 14, GREEN if picked else DIM)
            T.text(surf, fit_text(self.basic_hint(), 13, rw),
                   (rx, p.bottom - 56), 13, DIM)

    def draw_pips(self, surf, x, y):
        T.text(surf, "ВЫБОРЫ", (x, y - 21), 11, GOLD, True)
        for i in range(PICKS):
            done = i < len(self.picks)
            cur = i == len(self.picks) and not self.ready
            r = pygame.Rect(x + i * 42, y, 34, 10)
            color = GOLD if done else GREEN if cur else (63, 80, 72)
            pygame.draw.rect(surf, color, r, border_radius=5)
            if cur:
                pygame.draw.rect(surf, PAPER, r.inflate(2, 2), 1, border_radius=6)


class PuzzleFight(GroveFightScreen):
    def draw_intro(self, surf):
        sk = self.skin
        surf.native.fill((8, 7, 6))
        j = self.game.journey
        k = min(1.0, self.intro_t / 0.4)
        col = tuple(int(c * k) for c in sk.p["title"])
        sk.text(surf, "Загадка Рощи", (self.W // 2, self.H // 2 - 26), 40, col, center=True, title=True)
        sk.text(surf, f"№ {j.puzzle_seed} · {NAMES.get(j.hero, j.hero)} · Хранитель Загадки",
                (self.W // 2, self.H // 2 + 22), 18,
                tuple(int(c * k) for c in sk.p["dim"]), center=True)
        for i in range(3):
            alpha = 0.5 + 0.5 * math.sin(self.intro_t * 5 - i * 0.9)
            pygame.draw.circle(surf, tuple(int(c * alpha * k) for c in sk.p["accent"]),
                               (self.W // 2 - 16 + i * 16, self.H // 2 + 62), 3)

    def journal_hint_visible(self):
        return False

    def mechanics_lines(self):
        rows = super().mechanics_lines()
        rows.append(("Esc — покинуть загадку", True))
        return rows

    def handle(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            blocked = (self.busy or self.help_open or self.inspect is not None
                       or self.seal_inspect is not None or self.sel is not None
                       or self.drag or self.press or self.board_press
                       or getattr(self, "pick", None) is not None
                       or getattr(self, "prayer", None) is not None
                       or self.relic_choice is not None
                       or getattr(self, "shot_pick", None) is not None
                       or getattr(self, "chain_pick", None) is not None)
            if not blocked:
                self.game.puzzle_leave_confirm()
                return
        super().handle(ev)


class PuzzleResult:
    """Итог одного боя: статистика, колода и быстрый следующий заход."""

    def __init__(self, game, battle, seed, picks, hero=HERO):
        self.game = game
        self.seed = int(seed)
        self.picks = tuple(picks)
        self.hero = hero if hero in HERO_BUCKETS else HERO
        self.hero_name = NAMES.get(self.hero, self.hero)
        self.won = battle.result == "victory"
        stats = getattr(battle, "battle_stats", {}) or {}
        self.turns = max(1, int(battle.turn))
        self.damage = int(stats.get("damage", 0))
        self.taken = int(stats.get("taken", 0))
        self.blocked = int(stats.get("blocked", 0))
        self.healed = int(stats.get("healed", 0))
        self.played = int(stats.get("played", 0))
        self.kills = int(stats.get("kills", 0))
        self.hp = max(0, int(battle.hero.hp))
        self.max_hp = max(1, int(battle.hero.max_hp))
        self.primary = "retry" if not self.won else "new"
        self.secondary = "new" if self.primary == "retry" else "retry"
        self.mouse = (0, 0)
        self.pressed = None
        self.time = 0.0
        self.deck_cards = puzzle_cards(game, self.seed, self.picks, self.hero)
        self.width = 1280
        self.x = 40
        self.relayout(1280, 800)

    def relayout(self, width, height=800):
        self.width = width
        self.x = width // 2 - 600
        self.panel = pygame.Rect(self.x + 110, 150, 980, 470)
        self.stats_area = pygame.Rect(self.panel.x + 28, self.panel.y + 48, 392, 390)
        self.deck_area = pygame.Rect(self.panel.x + 474, self.panel.y + 46, 482, 404)
        self.buttons = {
            "new": pygame.Rect(self.x + 190, 646, 320, 54),
            "retry": pygame.Rect(self.x + 528, 646, 295, 54),
            "menu": pygame.Rect(self.x + 841, 652, 175, 42),
        }

    def update(self, dt):
        self.time += dt

    def cancel_pointer(self):
        self.pressed = None

    def hit(self, pos):
        return next((key for key, rect in self.buttons.items() if rect.collidepoint(pos)), None)

    def activate(self, key):
        if key == "new":
            self.game.puzzle()
        elif key == "retry":
            self.game.puzzle(seed=self.seed)
        elif key == "menu":
            self.game.leave_puzzle()

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            self.cancel_pointer()
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.activate(self.primary)
            elif ev.key == pygame.K_r:
                self.activate(self.secondary)
            elif ev.key == pygame.K_ESCAPE:
                self.activate("menu")
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed = self.pressed, None
            if key is not None and key == self.hit(ev.pos):
                self.activate(key)

    def draw(self, surf):
        w, _ = wide_layout(surf)
        self.relayout(w, 800)
        draw_backdrop(surf, "swamp", camp=True)
        cx = w // 2
        kicker = "ЗАГАДКА РЕШЕНА" if self.won else "ЗАГАДКА НЕ РЕШЕНА"
        T.text(surf, kicker, (cx, 32), 13, GOLD if self.won else (222, 164, 146), True,
               center=True, shadow=True)
        title = "Победа" if self.won else "Поражение"
        T.text(surf, title, (cx, 70), 44, (250, 224, 170) if self.won else (233, 172, 152), True,
               center=True, shadow=True)
        T.text(surf, f"№ {self.seed} · Хранитель Загадки · {self.hero_name} · {len(self.deck_cards)} карт",
               (cx, 116), 17, PAPER, center=True, shadow=True)
        p = self.panel
        frame(surf, p)
        self.draw_stats(surf)
        self.draw_deck(surf)
        hot = self.hit(self.mouse)
        labels = {
            "new": ("Новая загадка · Enter" if self.primary == "new" else "Новая загадка · R"),
            "retry": ("Повторить загадку · Enter" if self.primary == "retry" else "Повторить загадку · R"),
            "menu": "В меню · Esc",
        }
        for key in ("new", "retry", "menu"):
            r = self.buttons[key]
            size = 17 if key != "menu" else 16
            if key == "retry" and T.font(size, True).size(labels[key])[0] > r.w - 18:
                size = 15
            if key == "new" and T.font(size, True).size(labels[key])[0] > r.w - 18:
                size = 15
            button(surf, r, labels[key], hot == key, size=size)
        T.text(surf, "Загадка не сохраняется: можно сразу начать новую или переиграть эту же.",
               (cx, 752), 14, DIM, center=True, shadow=True)

    def draw_stats(self, surf):
        p = self.panel
        T.text(surf, "СТАТИСТИКА БОЯ", (p.x + 28, p.y + 18), 12, (196, 172, 128), True)
        rows = (
            ("Ходов", str(self.turns), PAPER),
            ("Нанесено урона", str(self.damage), GOLD),
            ("Получено урона", str(self.taken), (233, 144, 126) if self.taken else GREEN),
            ("Заблокировано", str(self.blocked), GREEN),
            ("Сыграно карт", str(self.played), PAPER),
            ("Здоровье", f"{self.hp}/{self.max_hp}", GREEN if self.hp > 0 else (233, 144, 126)),
        )
        area = self.stats_area
        gap_x, gap_y = 14, 12
        tile_w = (area.w - gap_x) // 2
        tile_h = (area.h - 2 * gap_y) // 3
        for i, (label, value, color) in enumerate(rows):
            row, col = divmod(i, 2)
            tile = pygame.Rect(area.x + col * (tile_w + gap_x),
                               area.y + row * (tile_h + gap_y), tile_w, tile_h)
            frame(surf, tile)
            T.text(surf, label, (tile.x + 14, tile.y + 11), 13, (198, 178, 145))
            T.text(surf, value, (tile.x + 14, tile.y + 35), 29, color, True, shadow=True)

    def draw_deck(self, surf):
        p = self.panel
        dx = p.x + 452
        pygame.draw.line(surf, (73, 80, 68), (dx, p.y + 16), (dx, p.bottom - 16), 1)
        T.text(surf, "КОЛОДА В БОЮ", (p.x + 474, p.y + 18), 12, (196, 172, 128), True)
        T.text(surf, "5 базовых + 5 твоих", (p.right - 28, p.y + 18), 12, GREEN, True)
        for i, (r, card) in enumerate(card_grid(self.deck_cards, self.deck_area, max_width=94)):
            draw_face(surf, r, card)
            pygame.draw.rect(surf, GOLD if i >= 5 else (106, 103, 84), r.inflate(4, 4),
                             2 if i >= 5 else 1, border_radius=5)
