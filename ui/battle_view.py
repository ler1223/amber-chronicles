"""Отрисовка боя: поле в виде 3/4, спрайты с процедурной анимацией, частицы, панели. Состояние боя только читается.

Порядок кадра: земля → подсветки клеток → (укрытия и юниты по глубине) → частицы → полоски HP/пипсы/надписи → панели.
"""
import math

import pygame

from sim import autocast as AC
from sim import kit
from sim.combat import ENEMY, NEUTRAL, PLAYER
from sim.grid import PERMANENT, cheb
from ui import theme as T
from ui import glossary as GL
from sim import movement as MV
from sim import stats as ST
from ui import icons as IC
from ui import projection as P
from ui.elf_stars import ConstellationCycle
from ui.ground import GroundPainter, prop_image
from ui.marks import MarkLayer
from ui.fxlab.router import FxRouter
from ui.props import load_props
from ui.sprites import DRAWERS, SpriteBank, res as sprite_resolution
from ui.unit_sizes import height as visual_height
from ui.vfx import Light, READABLE_TEMPO, VfxWorld, resolve_color
from ui.vfx_textures import make_textures

SKILL_KEYS = "QWERDGTYUI"     # одиночка: пятый и шестой навык — D и G (F — кнопка механики класса)
RIGHT_X = 924
BOTTOM_Y = 608
PANEL_Y = 64
# варианты призывов без своей картинки — берут спрайт родственника
SKELETONS = {"skeleton_minion"}
SPRITE_ALIAS = {"totem_thunder": "totem_storm", "totem_ward": "totem_heal", "decoy_thorns": "decoy", "banner": "ward_torch",
                "mummy_risen": "mummy", "risen": "skeleton_minion", "risen_knight": "skeleton_minion"}

BUFF_TEXT = {
    "armor": lambda v: f"+{v:g} брони", "atk_mult": lambda v: f"урон ×{v:g}", "atk_speed": lambda v: "быстрые атаки",
    "dmg_taken": lambda v: ("уязвим" if v > 1 else "стойкость"), "thorns": lambda v: "шипы",
    "regen": lambda v: f"+{v:g} HP/с", "slow": lambda v: ("замедлен" if v > 1 else "ускорен"),
    "immune": lambda v: "иммунитет", "stealth": lambda v: "в тени", "ap_rate": lambda v: "AP быстрее",
    "atk_tag": lambda v: "клинок с ядом" if v == "poison" else f"атаки: {v}",
    "bleed": lambda v: f"кровотечение {v:g}/с", "silence": lambda v: "безмолвие",
    "zoc_free": lambda v: "стойка", "zoc_range": lambda v: "длинное древко", "collide_stun": lambda v: "стенобой",
    "billiard": lambda v: "бильярд", "all_arrows": lambda v: "все стрелы", "inferno": lambda v: "инферно",
    "stable": lambda v: "стабилизатор", "banner": lambda v: "у знамени",
    "armor_shred": lambda v: f"−{v:g} брони", "fletch": lambda v: "оперение",
    "evasion": lambda v: f"уклонение {v * 100:.0f}%", "debuff_resist": lambda v: f"−{v * 100:.0f}% дебафов",
    "heal_taken": lambda v: f"лечение ×{v:g}", "backstab_taken": lambda v: f"в спину ×{v:g}",
}
BUFF_GOOD = {"atk_speed", "thorns", "regen", "immune", "stealth", "ap_rate", "atk_tag", "fletch"}
ARROW = (235, 225, 200)
LUNGE_T, HIT_T = 0.18, 0.16
TOSS_T = 0.32              # бросок тарана: столько летит брошенный
# события, которые показываются по прилёте снаряда (а не в момент выстрела)
DELAYED = {"damage", "heal", "status", "reaction", "passive", "link", "line", "buff", "execute", "thorns", "interrupt",
           "stun", "taunt", "shield", "cleanse", "fizzle", "death", "cell_reaction", "backstab", "sleep", "pull",
           "refresh", "revive", "summon", "knockback", "mine", "charm", "fall", "armor_break", "rise"}
ARENA_COLORS = {"eruption": (255, 120, 40), "lightning": (170, 180, 255), "avalanche": (200, 230, 255),
                "tide": (90, 160, 255), "wind": (220, 230, 240), "sandstorm": (220, 190, 120),
                "ladle": (255, 150, 50), "bellows": (255, 190, 140)}
POISON_MAX_HITS = 20        # яд дробится на серию ударов: не больше 20 частей, каждая ≥ 1


def poison_hits(total, limit=POISON_MAX_HITS):
    """Разбить урон яда на части для серии ударов (сумма частей равна total)."""
    total = int(total)
    if total <= 0:
        return []
    count = min(max(1, int(limit)), total)
    base, extra = divmod(total, count)
    return [base + (1 if i < extra else 0) for i in range(count)]


def buff_good(stat, value):
    if stat in ("armor", "atk_mult"):
        return value > (0 if stat == "armor" else 1)
    if stat == "slow":
        return value < 1
    return stat in BUFF_GOOD or (stat == "dmg_taken" and value < 1)


_FIT = {}


def fit(s, size, width):
    """Обрезает строку по ширине, добавляя «…» (результат запоминается — подписи меряются каждый кадр)."""
    key = (T.font(size), s, size, int(width))
    out = _FIT.get(key)
    if out is None:
        if len(_FIT) > 4000:
            _FIT.clear()
        out = _FIT[key] = _fit(s, size, width)
    return out


def _fit(s, size, width):
    f = T.font(size)
    if f.size(s)[0] <= width:
        return s
    while s and f.size(s + "…")[0] > width:
        s = s[:-1]
    return s + "…"


class Fx:
    """Короткоживущий визуальный эффект; время — игровое, на паузе замирает."""

    def __init__(self, kind, ttl, delay=0.0, **kw):
        self.kind = kind
        self.ttl = ttl
        self.age = 0.0
        self.delay = max(0.0, float(delay))
        self.__dict__.update(kw)

    @property
    def k(self):
        return min(1.0, self.age / self.ttl)


class Anim:
    """Процедурная анимация юнита: куда смотрит, выпад, вздрагивание от удара."""

    def __init__(self, u):
        self.facing = 1 if u.team == PLAYER else -1
        self.lunge = 0.0
        self.lunge_dir = (0.0, 0.0)
        self.hit = 0.0
        self.toss = 0.0        # бросок: сколько ещё лететь по дуге
        self.windup = 0.0      # замах перед ударом (ui/pix_weapons.py): отклоняется назад
        self.windup_total = 1.0
        self.heavy = False     # замах двумя руками над головой (усиленный удар)
        self.leap = None       # прыжок навыка: {"a", "b", "t", "dur", "h"} — фигурка летит дугой


def FR(pos):
    """Клетка на плоской карте земли (pygame.Rect)."""
    return pygame.Rect(P.flat_rect(pos))


class BattleView:
    def __init__(self, data):
        self.data = data
        self.fx = []
        self.log = []
        # HD-2D: земля рисуется на плоской карте (вид строго сверху), видеокарта кладёт её на наклонную плоскость
        self.flat = pygame.Surface((P.FLAT_W, P.FLAT_H))
        self.overlay = pygame.Surface((P.FLAT_W, P.FLAT_H), pygame.SRCALPHA)
        self.painter = GroundPainter(data)
        self._scaled = {}          # (картинка, масштаб) → увеличенный спрайт
        self._stretch = {}         # (картинка, ширина, высота) → сжатие/растяжение под анимацию
        self._ctrl = {}            # (вид, ширина, высота) → готовый эффект контроля
        self._tints = {}           # (картинка, цвет) → тонированная копия
        self._water_cache = {}     # отражения: обновляются ~8 раз в секунду
        self._route_unit = None
        self.enemy_rects = []      # строки списка врагов справа: (прямоугольник, юнит)
        self.hover_unit = None     # юнит под курсором в списке — подсвечен на поле
        self.icon_tips = []        # (значок в панели, подпись)
        self._prop_imgs = {}
        self.squad_rects = []
        self.skill_rects = []
        self.prio_rect = None         # кнопка «Приоритет (P)» над навыками героя
        self.auto_rects = []
        self.start_button = None
        self.clock = 0.0
        self.sprites = SpriteBank()
        self.unit_sizes = False    # «Спуск»: индивидуальные размеры фигурок (ui/unit_sizes.py)
        self.props = load_props()
        self.vfx = VfxWorld(props={n: i for i, n in enumerate(self.props)})
        self.marks = MarkLayer((P.FLAT_W, P.FLAT_H), self.props)
        self.anims = {}
        self.gone = set()          # враги, уже рассыпавшиеся на частицы
        self.ghosts = []           # послеобразы: [картинка, rect, y ног, время, жизнь]
        self._ghost_req = {}
        self.fallen = set()        # павшие герои — лежат
        self._cpu_tex = None
        self._cpu_cache = {}
        self.simple = False        # сюжет: без подсказок клавиш, журнала и легенды — только нужное в бою
        self.crisp = False         # «Спуск»: клетка под курсором и кольца у ног — у сцены, чётким слоем
        self.unit_blits = []       # при crisp: (спрайт, место) фигурок этого кадра
        self.height_at = None      # «Спуск»: высота земли (deck/terrain.Ground.height_at) для декора
        self.stats_open = False    # панель статов героя (C) — со всеми бафами боя
        from ui.pix_weapons import WEAPON_SKILLS
        self._weapon_ids = WEAPON_SKILLS
        self._skill_now = None     # последний применённый навык (его события — урон, щит, линия — идут следом)
        self.depth_surf = None     # с OpenGL: глубина фигурок по силуэтам (частицы прячутся за ближними)
        self._depth_cache = {}     # (силуэт, размер, глубина) → готовый цветной отпечаток для карты глубины
        self._depth_props = None   # статичные укрытия: их силуэты в карту глубины не пересобираются каждый кадр
        self._depth_props_key = None
        self._depth_marks = []     # где в прошлом кадре были силуэты юнитов (стереть точечно)
        self._props_key = None     # (вид, камера) → готовые экранные картинки укрытий
        self._props_proj = []
        self._decor_layer = None   # укрытия вокруг доски одним статичным слоем
        self._decor_size = None
        self.enemies_collapsed = False   # сюжет и экспедиция: список врагов свёрнут
        self.toggle_rect = None
        self.info_close = None      # крестик открытой карточки юнита
        self.hero_info_rect = None  # отдельная кнопка «Инфо» выбранного героя
        self.names = {}            # сюжет: класс → имя персонажа
        self._portraits = {}
        self._ground = None
        self.sprite_rects = []     # (rect, unit) в порядке отрисовки — для клика по спрайту
        self.combat = None
        self._emit_acc = {}
        self.num_boost, self.num_dy = 0, 0     # цифры урона: прибавка к размеру и сдвиг (пошаговый «Спуск»)
        self.poison_series = False             # «Спуск»/Роща: яд показывается серией из до 20 ударов
        self.multi_strikes = False             # «Спуск»/Роща: мультиудар показывает отдельные попадания
        self._dim = {}
        self._fade_ids = set()        # кого приглушить из-за перекрытия активного юнита
        self._sil_plan = []           # [(юнит, активен)] — кому рисовать силуэт поверх
        self._drawn_units = {}        # id юнита → (итоговый спрайт, rect) в текущем кадре
        self._silhouettes = {}        # кэш силуэтов (id(img), цвет, альфа, контур)
        self.world_overlays = []      # силуэты поверх фигурок (повторяются после crisp-слоя)
        self._line = ("pierce_line", (235, 240, 255), 1.0, 0)
        self.gl_camera = False     # рисуем через OpenGL — интерфейс над юнитами следует за камерой
        self.fx_bounds = (0, 0, T.SCREEN_W, T.SCREEN_H)   # область экранных частиц (в превью — его окно)
        self.pix = FxRouter(self)  # стиль эффектов огня и льда: пиксельный или стили ui/fxlab (art_style.md)
        self.elf_particles = None
        self.elf_constellations = ConstellationCycle(self.vfx.prng)

    # ---------- события симуляции → эффекты ----------

    def reset(self, combat, *, foreground=P.DEFAULT_FOREGROUND):
        P.set_board(combat.grid.w, combat.grid.h, foreground=foreground)
        if self.flat.get_size() != (P.FLAT_W, P.FLAT_H):
            self.flat = pygame.Surface((P.FLAT_W, P.FLAT_H))
            self.overlay = pygame.Surface((P.FLAT_W, P.FLAT_H), pygame.SRCALPHA)
            self.marks = MarkLayer((P.FLAT_W, P.FLAT_H), self.props)
        self.combat = combat
        self.grid = combat.grid
        self.glossary = GL.build(self.data)
        self._skill_tip_keep = None
        self._skill_tip_box = None
        self._skill_tip_links = []
        self.banner = None         # крупная надпись над полем: волна, передышка, фаза босса
        self.info_close = None
        self.hero_info_rect = None
        self.speed_rect = None
        self._meteor_warn = 0.0    # метеорный дождь: тёмная рамка по краям экрана
        self.fx.clear()
        self.log.clear()
        self.vfx.clear()
        self.anims.clear()
        self._emit_acc.clear()
        self.gone.clear()
        self.fallen.clear()
        self._fade_ids = set()
        self._sil_plan = []
        self._drawn_units = {}
        self.world_overlays = []
        self.marks.clear()
        self._prop_imgs.clear()
        self.pix.reset()
        self.elf_constellations.clear()
        if self.elf_particles is not None:
            self.elf_particles.clear()
        self.relayout()

    def relayout(self):
        """Ширина холста изменилась: доска по центру свободной части, панель — у правого края."""
        global RIGHT_X
        _, RIGHT_X = T.battle_rects()
        T.GRID_X, T.GRID_W = 16, RIGHT_X - 28      # поле — вся свободная часть слева от панели
        if self.simple:                             # сюжет и экспедиция: панели поверх поля, поле — на весь экран
            T.GRID_W = T.SCREEN_W - 32
            sq, rt = self.simple_rects()
            RIGHT_X = rt.x
            P.fit(T.GRID_X, 66, T.SCREEN_W - 16, BOTTOM_Y - 4, avoid=[tuple(rt)])
        else:
            # камера вписывает доску во всё место между шапкой, панелью справа и нижней панелью
            P.fit(T.GRID_X, 66, RIGHT_X - 12, BOTTOM_Y - 4)
        cx = int(P.CENTER_SCREEN[0])
        self.vfx.screen.center = (float(cx), 360.0)
        self.vfx.screen.radial_center = (float(cx), 360.0)
        self._cpu_tex = None
        self._ground = None

    def anim(self, u):
        a = self.anims.get(u.id)
        if a is None:
            a = self.anims[u.id] = Anim(u)
        return a

    def ground_pos(self, u):
        """Где юнит стоит на земле (в клетках), с учётом шага между клетками (и прыжка навыка)."""
        lp = self.anims.get(u.id).leap if u.id in self.anims else None
        if lp is not None:
            k = min(1.0, lp["t"] / lp["dur"])
            k = k * k * (3 - 2 * k)
            x, y = lp["a"][0] + (lp["b"][0] - lp["a"][0]) * k, lp["a"][1] + (lp["b"][1] - lp["a"][1]) * k
            if u.cell != lp.setdefault("from", u.prev_cell if u.move_t < 1 else u.cell):
                # бой поставил на клетку приземления: доводим от точки дуги до неё (а не от стартовой клетки)
                cx, cy = P.cell_ground(u.cell)
                m = min(1.0, u.move_t)
                return x + (cx - x) * m, y + (cy - y) * m
            return x, y
        ax, ay = P.cell_ground(u.prev_cell)
        bx, by = P.cell_ground(u.cell)
        t = u.move_t
        me = getattr(u, "move_ease", None)            # «Спуск»: путь одним движением (deck/battle.walk)
        ease = me[0] if me and me[1] == u.cell else "inout"
        if ease == "in":
            t = t * t
        elif ease == "out":
            t = 1 - (1 - t) * (1 - t)
        elif ease == "inout":
            t = t * t * (3 - 2 * t)
        return ax + (bx - ax) * t, ay + (by - ay) * t

    def feet_pos(self, u):
        x, y, _ = P.project(*self.ground_pos(u))
        return x, y

    def flat_feet(self, u):
        return P.ground_to_flat(*self.ground_pos(u))

    def depth(self, u):
        """Масштаб фигурки по глубине: ближе к камере — крупнее; герой «Спуска» — заметно крупнее сетки."""
        k = P.scale_at(self.ground_pos(u)[1])
        return k * getattr(self, "hero_scale", 1.0) if u.team == PLAYER and not u.obj else k

    def scaled(self, img, k):
        """Спрайт в масштабе глубины (ступени по 0.04 — кэш не раздувается, пиксели остаются чёткими)."""
        k = round(k * 25) / 25
        if abs(k - 1) < 0.02:
            return img
        key = (id(img), k)
        out = self._scaled.get(key)
        if out is None or out[0] is not img:
            if len(self._scaled) > 3000:
                self._scaled.clear()
            out = self._scaled[key] = (img, pygame.transform.scale(
                img, (max(1, round(img.get_width() * k)), max(1, round(img.get_height() * k)))))
        return out[1]

    def stretched(self, img, w, h):
        """Спрайт под текущую анимацию (дыхание/удар) с кэшем по размеру."""
        if (w, h) == img.get_size():
            return img
        key = (id(img), w, h)
        hit = self._stretch.get(key)
        if hit is None or hit[0] is not img:
            if len(self._stretch) > 512:
                self._stretch.clear()
            hit = self._stretch[key] = (img, pygame.transform.scale(img, (w, h)))
        return hit[1]

    def _ctrl_img(self, key, size, make):
        k = (key, size)
        img = self._ctrl.get(k)
        if img is None:
            if len(self._ctrl) > 96:
                self._ctrl.clear()
            img = self._ctrl[k] = make(size)
        return img

    @staticmethod
    def _bubble(size):
        b = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.ellipse(b, (190, 215, 255, 45), b.get_rect())
        pygame.draw.ellipse(b, (220, 235, 255, 170), b.get_rect(), 2)
        return b

    @staticmethod
    def _ice(size):
        b = pygame.Surface(size, pygame.SRCALPHA)
        b.fill((170, 220, 255, 80))
        pygame.draw.rect(b, (235, 248, 255, 210), b.get_rect(), 2)
        for i in range(3):
            x = int(b.get_width() * (0.15 + 0.3 * i))
            pygame.draw.line(b, (255, 255, 255, 140), (x, 4), (x + b.get_width() // 5, b.get_height() // 3), 2)
        return b

    @staticmethod
    def _stasis(size):
        b = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.ellipse(b, (240, 205, 110, 60), b.get_rect())
        pygame.draw.ellipse(b, (255, 225, 140, 220), b.get_rect(), 2)
        return b

    def tinted(self, img, color):
        """Тонированная копия спрайта (очарование/лёд/сон) с кэшем по картинке и цвету."""
        key = (id(img), tuple(color))
        hit = self._tints.get(key)
        if hit is None or hit[0] is not img:
            if len(self._tints) > 128:
                self._tints.clear()
            copy = img.copy()
            copy.fill((*color, 255), special_flags=pygame.BLEND_RGBA_MULT)
            hit = self._tints[key] = (img, copy)
        return hit[1]

    def sprite_height(self, u):
        """Целевая высота спрайта (px при глубине 1.0) или None — прежний путь без обрезки полей."""
        if not getattr(self, "unit_sizes", False):
            return None
        # обычные герои «Спуска» остаются на прежнем спрайте 64×64
        if getattr(u, "team", None) == "player" and not u.obj and not getattr(u, "summon", False) \
                and not getattr(u, "form", None) and not getattr(u, "beast", None):
            return None
        return visual_height(u)

    def sprite_of(self, u, flip=False, flash=False, *, full_resolution=False):
        h = self.sprite_height(u)
        if u.obj:                      # объект поля: своя моделька (assets/sprites/<id>.png или заглушка)
            names = [u.obj.get("sprite"), u.proto_id]
            if growth_art := u.obj.get("growth_art"):
                prefix, mature = growth_art
                stage = max(0, min(mature, u.growth)) if u.alive else mature
                names.insert(0, f"{prefix}_{stage}")
            if u.proto_id == "ballista" and getattr(u, "charge", 0):
                names.insert(0, "ballista_loaded")
            return self.sprites.get(names, "object", u.color, False, flip, flash, {"object": u.obj.get("art")},
                                    height=h)
        if u.form:                     # облик друида: свой спрайт (druid_bear.png / bear.png) или заглушка зверя
            return self.sprites.get([f"{u.proto_id}_{u.form}", u.form], u.form, u.color, u.boss, flip, flash,
                                    height=h)
        names = [getattr(u, "art_sprite", None), u.proto.get("path"), u.proto_id,
                 SPRITE_ALIAS.get(u.proto_id), u.proto.get("sprite_fallback")]
        if u.proto.get("mirror") and u.owner is not None:     # отражение лучника: свой призрак, иначе фигурка хозяина
            names = [u.proto.get("path"), u.proto_id, u.owner.proto.get("path"), u.owner.proto_id] + names
        if u.proto_id in SKELETONS:                  # поднятые скелеты — 4 вида вразнобой
            names.insert(0, f"skeleton_minion_{u.id % 4 + 1}")
        look = u.proto.get("look")
        kind = u.proto_id if u.proto_id in DRAWERS or look else u.role
        return self.sprites.get(names, kind, u.color, u.boss, flip, flash, look,
                                full_resolution=full_resolution, height=h)

    def _water(self, img, seed=0):
        """Фигурка-отражение: голубоватая, полупрозрачная, строки колышутся синусоидой (искажение воды)."""
        key = (id(img), seed, int(self.clock * 8))
        hit = self._water_cache.get(key)
        if hit is not None and hit[0] is img:
            return hit[1]
        w, h = img.get_size()
        out = pygame.Surface((w + 8, h), pygame.SRCALPHA)
        t = self.clock * 3.2 + seed
        step = 2
        for y in range(0, h, step):
            dx = 4 + math.sin(t + y * 0.21) * 2.6 + math.sin(t * 1.7 + y * 0.07) * 1.4
            out.blit(img, (int(dx), y), pygame.Rect(0, y, w, step))
        out.fill((150, 200, 255, 255), special_flags=pygame.BLEND_RGBA_MULT)
        out.fill((70, 100, 130, 0), special_flags=pygame.BLEND_RGBA_ADD)     # светлее: блик воды
        out.set_alpha(165 + int(30 * math.sin(self.clock * 2.3 + seed)))
        if len(self._water_cache) > 64:
            self._water_cache.clear()
        self._water_cache[key] = (img, out)
        return out

    def unit_h(self, u):
        return self.sprite_of(u).get_height() * self.depth(u)

    def unit_pos(self, u):
        """Центр тела — сюда летят снаряды и отсюда всплывают надписи."""
        x, y = self.feet_pos(u)
        return x, y - self.unit_h(u) * 0.42

    def tag_color(self, tag, default=(255, 255, 255)):
        info = self.data.tags.get(tag) if tag else None
        return tuple(info["color"]) if info else default

    def _merge_damage(self, u, e, col):
        """Урон по той же цели за полсекунды складывается в одно растущее число (вместо столбика мелких)."""
        if e.get("blocked") or e.get("cover") or not e["amount"]:
            return False
        f = next((f for f in reversed(self.fx) if f.kind == "text" and getattr(f, "dmg", None)
                  and f.dmg[0] is u and f.dmg[2] == col and f.age < 0.5), None)
        if f is None:
            return False
        total = f.dmg[1] + e["amount"]
        f.dmg = (u, total, col)
        f.s = f"-{total}"
        f.size = min(30, 18 + total // 40) if total >= 15 else 15
        f.age = min(f.age, 0.15)                  # число «подпрыгивает» и живёт дольше
        return True

    TEXT_KINDS = {"status": "text_status", "skill": "text_skills", "number": "text_numbers"}

    def float_text(self, u_or_pos, s, color, size=16, ttl=1.0, dy=0, kind="status"):
        """Всплывающая надпись. kind — группа для настроек: status (криты, состояния, эффекты), skill (названия
        навыков), number (урон и лечение); выключенная группа не показывается. Возвращает Fx или None."""
        from ui import settings
        if not settings.SETTINGS.get(self.TEXT_KINDS.get(kind, "text_status"), True):
            return None
        if isinstance(u_or_pos, tuple):
            x, y = u_or_pos
        else:
            x, y = self.unit_pos(u_or_pos)
            y -= self.unit_h(u_or_pos) * 0.3
        # раскладываем одновременные надписи над юнитом, чтобы не слипались
        busy = sum(1 for f in self.fx if f.kind == "text" and not getattr(f, "series", None)
                   and f.delay <= 0 and f.age < 0.25 and abs(f.x - x) < 30 and abs(f.y0 - y) < 60)
        f = Fx("text", ttl, x=x, y0=y - 20 - dy - busy * 16, s=s, color=color, size=size)
        self.fx.append(f)
        return f

    def _poison_hit(self, u, x, y, amount):
        """Один удар серии яда: короткая дрожь цели, брызги и пузырьки."""
        if getattr(u, "alive", False):
            a = self.anim(u)
            if a.hit < HIT_T * 0.35:
                a.hit = HIT_T * 0.35        # ниже порога белой вспышки — только дрожь
        self.vfx.emit("acid_splash", x, y + 4, count=1, scale=0.55)
        if amount >= 2 or self.vfx.prng.random() < 0.35:
            self.vfx.emit("poison_bubbles", x, y, count=1, scale=0.85)

    def _poison_series(self, u, total, col):
        """CZN-подобная агония: урон яда делится на до 20 частей и вспыхивает быстрой серией."""
        hits = poison_hits(total)
        if not hits:
            return False
        from ui import settings
        show_num = settings.SETTINGS.get("text_numbers", True)
        count = len(hits)
        step = 0.0 if count == 1 else min(0.045, 0.42 / (count - 1))
        ttl = 0.75 if count == 1 else 0.42
        bx, by = self.unit_pos(u)
        cy = by - self.unit_h(u) * 0.18
        spread = max(1.0, min(1.45, self.unit_h(u) / 95.0))
        two_rings = count > 8
        text_col = T.mix(col, (255, 255, 210), 0.42)
        for i, amount in enumerate(hits):
            if two_rings:                      # две встречные спирали вокруг цели — числа не слипаются
                ring = i % 2
                nring = (count - ring + 1) // 2
                ang = -math.pi / 2 + (i // 2 + (0.5 if ring else 0.0)) * math.tau / nring
                rx, ry = (65, 39) if ring else (44, 27)
            else:                              # малый тик — дугой над целью
                ang = -math.pi + (i + 1) * math.pi / (count + 1)
                rx, ry = 46, 30
            jx = (((i * 37) % 9) - 4) * 0.8 * spread
            jy = (((i * 53) % 7) - 3) * 0.8 * spread
            x = bx + math.cos(ang) * rx * spread + jx
            y0 = cy + math.sin(ang) * ry * spread + jy
            delay = i * step
            if show_num:
                size = (11 + (2 if amount >= 10 else 1 if amount >= 3 else 0)) + self.num_boost
                f = Fx("text", ttl, delay=delay, x=x, y0=y0, s=f"-{amount}", color=text_col, size=size)
                f.series = "poison"
                f.rise = 12                   # почти на месте: серия остаётся собранной вокруг цели
                self.fx.append(f)
            if delay <= 0:
                self._poison_hit(u, x, y0, amount)
            else:
                self.vfx.after(delay, lambda uu=u, px=x, py=y0, amt=amount: self._poison_hit(uu, px, py, amt))
        return True

    def _face(self, u, target_x):
        x, _ = self.feet_pos(u)
        if abs(target_x - x) > 4:
            self.anim(u).facing = 1 if target_x > x else -1

    def _ctx(self, caster=None, target=None, center=None, cells=None, color=None, scale=1.0, tier=0):
        """Точки для таймлайна эффекта. Функции — чтобы эффект, сыгранный позже, взял актуальную позицию."""
        ctx = {"color": color, "scale": scale, "tier": tier, "caster_unit": caster, "target_unit": target}
        if caster is not None:
            ctx["caster"] = self.unit_pos(caster)
            ctx["caster_ground"] = self.feet_pos(caster)
            ctx["caster_fn"] = lambda: self.unit_pos(caster)
            ctx["caster_ground_fn"] = lambda: self.feet_pos(caster)
        if target is not None:
            ctx["target"] = self.unit_pos(target)
            ctx["target_ground"] = self.feet_pos(target)
            ctx["target_fn"] = lambda: self.unit_pos(target)
            ctx["target_ground_fn"] = lambda: self.feet_pos(target)
        elif center is not None:
            gx, gy = T.cell_feet(center)
            ctx["target_ground"] = (gx, gy)
            ctx["target"] = T.cell_center(center)
        elif caster is not None:
            ctx["target"], ctx["target_ground"] = ctx["caster"], ctx["caster_ground"]
        ctx["cells"] = [T.cell_feet(p) for p in cells] if cells else [ctx.get("target_ground")]
        g = P.unproject(*ctx["target_ground"]) if ctx.get("target_ground") else None
        if g is not None:                       # перспектива: вдали эффект мельче, вблизи крупнее
            ctx["scale"] = scale * P.scale_at(g[1])
        if "caster" in ctx and "target" in ctx:
            (ax, ay), (bx, by) = ctx["caster"], ctx["target"]
            ctx["dir"] = math.degrees(math.atan2(by - ay, bx - ax)) if (ax, ay) != (bx, by) else 0.0
        return ctx

    def consume(self, events):
        """События одного кадра симуляции. После атаки/навыка со снарядом связанные события (урон, реакции,
        смерть) показываются по прилёте — откладываются на время полёта. Возвращает самое долгое время до
        попадания (пошаговый бой ждёт его, прежде чем применить урон)."""
        delay = 0.0
        longest = 0.0
        for e in events:
            t = e["t"]
            if t == "log":
                self.log.append((e["text"], e["color"]))
                self.log = self.log[-60:]
            elif t in ("attack", "skill"):
                d = self._action(e) or 0.0
                longest = max(longest, d)
                delay = 0.0 if e.get("hit") is not None else d   # бой сам применит урон по прилёте
            elif delay > 0 and t in DELAYED:
                self.vfx.after(delay, lambda e=e: self._event(e))
            else:
                self._event(e)
        return longest

    def skill_spec(self, sid, sk):
        """Описание визуала навыка с учётом ветки: у ветки может быть свой вид (branches.A/B), ступень и руны
        делают эффект крупнее. Возвращает (spec, ступень)."""
        lib = self.vfx.lib
        spec = lib["skills"].get(sid if sid else "_on_death") or lib["defaults"].get(sk["target"] if sk else "self", {})
        tier = 0
        if sk and sk.get("branch"):
            b, tier = sk["branch"]
            over = spec.get("branches", {}).get(b)
            if over:
                spec = dict(spec, **over)
        return spec, tier

    def _action(self, e):
        """Атака или навык: снаряд и удар по цели. Возвращает время до попадания."""
        lib = self.vfx.lib
        if e["t"] == "attack":
            src, dst = e["src"], e["dst"]
            a, b = self.unit_pos(src), self.unit_pos(dst)
            if e.get("visual") and e["visual"] != "distant":
                from ui import grove_spells
                if e["origin"] is src:
                    self._face(src, b[0])
                return grove_spells.attack(self, e)
            self._face(src, b[0])
            if e["kind"] == "melee":
                an = self.anim(src)
                d = math.dist(a, b) or 1
                an.lunge, an.lunge_dir = LUNGE_T, ((b[0] - a[0]) / d, (b[1] - a[1]) / d)
                spec, color = lib["attacks"]["melee"], self.tag_color(e["tag"], (255, 250, 240))
            elif src.role == "ranged":
                kind = lib["unit_attacks"].get(src.proto_id, "arrow")
                spec, color = lib["attacks"][kind], self.tag_color(e["tag"], ARROW)
            else:
                spec, color = lib["attacks"]["bolt"], self.tag_color(e["tag"], T.mix(src.color, (255, 255, 255), 0.4))
            from ui import flight
            with flight.fixed(e.get("hit") if e["kind"] != "melee" else None):
                d = self.pix.attack(e, a, b)
                if d is not None:
                    return d
                ctx = self._ctx(src, dst, color=color)
                return self._launch(spec, ctx, a, b, color, melee=e["kind"] == "melee")
        u = e["unit"]
        sid = e["skill"]
        if e.get("visual"):
            from ui import grove_spells
            self._skill_now = None
            return grove_spells.cast(self, e)
        effect_only = e.get("effect_only", False)
        sk = u.skill_defs.get(sid) if sid else None
        tags = [eff.get("tag") for eff in (sk["effects"] if sk else []) if eff.get("tag")]
        tag = tags[0] if tags else None
        spec, tier = self.skill_spec(sid, sk)
        color = tuple(spec["color"]) if spec.get("color") else self.tag_color(tag, (255, 230, 150))
        override = spec.get("by_tag", {}).get(tag)
        if override:
            spec = dict(spec, impact=override)
        radius = sk.get("radius", 0) if sk else 1
        if effect_only:
            radius = e.get("radius", radius)
        center = e["center"]
        cells = (self.grid.in_radius(center, radius) if effect_only else self._fx_cells(center, radius)) if radius else None
        if u.proto_id == "cryo" and not self.pix.on:   # лёд у всех способностей Криоманта (старый стиль)
            for p in (cells or [center])[:4]:
                gx, gy = T.cell_feet(p)
                self.vfx.emit("snowflakes", gx, gy - 18, count=5, scale=0.8)
            self.vfx.emit("frost_mist", *self.feet_pos(u), count=3)
        tunit = e["target"] if e["target"] is not None and e["target"] is not u else None
        scale = spec.get("scale", 1.0) * (1 + 0.14 * tier + 0.05 * len(sk.get("runes", []) if sk else []))
        ctx = self._ctx(u, tunit, center if tunit is None and center != u.cell else None, cells, color, scale, tier)
        if effect_only:
            ctx.update(readable=True, tempo=READABLE_TEMPO, radius=radius, empowered=e.get("empowered", False),
                       pierce_points=tuple(T.cell_feet(cell) for cell in e.get("line", ())))
            from ui import elf_spells
            if spec.get("elf_wind"):
                from ui import elf_wind
                self._skill_now = None
                kind = spec["elf_wind"]
                duration = elf_wind.play(self, kind, ctx)
                elf_spells.wind_impact(self, kind, ctx, duration)
                return duration
            look = spec.get("elf_spell") or elf_spells.LOOKS.get(sid)
            if look:
                self._skill_now = None
                return elf_spells.play(self, look, ctx)
        if not effect_only and (tunit is not None or center != u.cell):
            self._face(u, ctx["target"][0])
        hit = e.get("hit") or 0.0
        ctx["hit"] = hit
        self._skill_now = None if effect_only else sid
        far = tunit is not None or center != u.cell
        # сам по себе визуал долетает ровно к удару: снаряд (растягиваем полёт), падение с неба, таймлайн
        natural = bool((far and spec.get("travel")) or spec.get("delay") or sid == "blizzard"
                       or (not effect_only and self.pix.handles(sid, sk)))
        if sk:
            if not effect_only:
                name = sk["name"] + (" ·авто" if e.get("auto") else "")
                self.float_text(u, name, (255, 235, 170), 14, ttl=1.0, dy=10, kind="skill")
            if hit > 0 and not natural and far:          # метка: куда ударит — заполняется к моменту удара
                for p in cells or [center]:
                    self.fx.append(Fx("tele", hit, pos=p, color=color))
            else:
                for p in cells or []:
                    self.fx.append(Fx("cell", 0.45, pos=p, color=color))
            if hit > 0 and far and tunit is not None and not natural:
                self.fx.append(Fx("tele", hit, pos=tunit.cell, color=color))
        if spec.get("release") and (effect_only or not self.pix.own_release(sid)):
            self.vfx.play(spec["release"], ctx)
        self._line = (spec.get("line_fx", "pierce_line"), color, scale, tier)   # для события «line» этого навыка

        def play():
            from ui import flight
            with flight.fixed(hit if natural and spec.get("travel") or sid == "blizzard" else None):
                if not effect_only:
                    d = self.pix.skill(u, sk, spec, ctx, color, far, radius, tier, sid)
                    if d is not None:
                        return d
                return self._launch(spec if far else dict(spec, travel=None), ctx, ctx["caster"], ctx["target"],
                                    color)
        if hit > 0 and not natural:                  # без снаряда: удар — когда бой применит эффекты
            self.vfx.after(hit, play)
            return hit
        return play()

    def _launch(self, spec, ctx, a, b, color, melee=False):
        impact = spec.get("impact")
        tr = spec.get("travel")
        readable = ctx.get("readable", False)
        tempo = ctx.get("tempo", 1.0)
        extra = spec.get("delay", 0.0) * tempo

        def landed():
            if impact:
                self.vfx.play(impact, ctx)
            if readable:
                self.vfx.after(extra, lambda: self._readable_impact(ctx, impact))

        if tr:
            col = tuple(tr["color"]) if tr.get("color") else color
            if tr.get("to") == "ground":
                b = ctx["target_ground"]
            if tr.get("from") == "sky":
                off = tr.get("sky", [-140, -560])
                a = (b[0] + off[0], b[1] + off[1])
            scale = ctx.get("scale", 1.0)
            speed = tr.get("speed", 800) / tempo
            duration = tr.get("time")
            prop = tr.get("prop")
            prop_scale = tr.get("prop_scale", 2.0)
            if readable:
                duration = duration * tempo if duration is not None else max(.30, math.dist(a, b) / speed)
                duration = min(1.05, duration)
                if prop and prop.startswith("arrow") and prop in self.props:
                    length = 56 if prop == "arrow_ice" else 43
                    prop_scale = length * max(.82, min(1.25, scale)) / self.props[prop].get_width()
            return extra + self.vfx.projectile(
                a, b, speed, tr.get("head"), tr.get("trail"), col, tr.get("arc", 0),
                tr.get("head_scale", 1.0) * scale, on_hit=landed if impact or readable else None,
                trail_rate=tr.get("trail_rate", 150), ribbon=tr.get("ribbon"), prop=prop,
                sfx=tr.get("sfx"), light=tr.get("light"), dur=duration, stick=tr.get("stick"),
                prop_scale=prop_scale, spin=math.radians(tr.get("spin", 0)), readable=readable)
        if melee:      # удар — на пике выпада
            self.vfx.after(LUNGE_T * 0.45, lambda: self.vfx.play(impact, ctx))
            return LUNGE_T * 0.45
        landed()
        return extra

    def _readable_impact(self, ctx, impact):
        scale = max(.8, min(1.25, ctx["scale"]))
        color = ctx["color"]
        if impact in ("shield_dome", "barrier", "frost_armor_fx"):
            self.vfx.cue("ward", ctx["target_ground"], color, 24 * scale, .66)
        elif ctx.get("radius"):
            self.vfx.cue("ring", ctx["target_ground"], color, (22 + 16 * ctx["radius"]) * scale, .64)
            for point in ctx["cells"]:
                self.vfx.cue("burst", (point[0], point[1] - 8 * scale), color, 9 * scale, .48)
        else:
            self.vfx.cue("burst", ctx["target"], color, 17 * scale, .55)

    def _event(self, e):
        t = e["t"]
        V = self.vfx
        if t == "skill_hit":         # навык долетел: дальше идут его урон, щиты и линии
            self._skill_now = e["skill"]
        pix = self.pix.event(e)      # пиксельный пилот нарисовал своё — старый эффект не играем
        pix_weapon = self.pix.on and self.pix.handles(self._skill_now)
        if t == "damage":
            u = e["unit"]
            col = T.DMG_TO_PLAYER if u.team == PLAYER else T.DMG_TO_ENEMY
            if e["kind"] in ("dot", "hazard"):
                col = self.tag_color(e["tag"], (255, 150, 80))
            poison_dot = (self.poison_series and e["kind"] == "dot" and e.get("tag") == "poison"
                          and e["amount"] > 0 and not e.get("blocked") and not e.get("cover"))
            if poison_dot:
                self._poison_series(u, e["amount"], col)
            else:
                s = f"-{e['amount']}" if e["amount"] or not e["absorbed"] else f"щит -{e['absorbed']}"
                if e.get("blocked"):
                    s += " (блок)"
                if e.get("cover"):
                    s += " (укр.)"
                multi = e.get("multi") if self.multi_strikes else None
                if multi:
                    index, total = multi
                    x, y = self.unit_pos(u)
                    spread = 24 if total <= 3 else 18
                    px = x + (index - (total + 1) / 2) * spread
                    py = y - self.unit_h(u) * .30 - 16 - (index % 2) * 10
                    f = self.float_text((px, py), s, col, (17 if e["amount"] >= 15 else 14) + self.num_boost,
                                        ttl=.85, kind="number")
                    if f is not None:
                        f.series = "multi"
                        f.rise = 24
                elif not self._merge_damage(u, e, col):
                    f = self.float_text(u, s, col, (18 if e["amount"] >= 15 else 15) + self.num_boost,
                                        dy=self.num_dy, kind="number")
                    if f is not None:
                        f.dmg = (u, e["amount"], col)
            if e["kind"] in ("melee", "ranged", "spell"):
                self.anim(u).hit = HIT_T
                if e["tag"] and not pix:
                    V.play(f"hit_{e['tag']}", self._ctx(target=u))
                if e["amount"] >= 30 and not pix:
                    V.play("big_hit", self._ctx(target=u))
            elif e["kind"] in ("dot", "hazard") and not pix and not poison_dot:
                V.emit("burn", *self.unit_pos(u), count=3)
        elif t == "heal" and e["amount"] > 0:
            self.float_text(e["unit"], f"+{e['amount']}", T.HEAL, 16, kind="number")
            V.play("heal_small", self._ctx(target=e["unit"], color=(140, 255, 170)))
        elif t == "status":
            tag = self.data.tags.get(e["tag"], {"name": e["tag"], "color": (255, 170, 90)})
            self.float_text(e["unit"], tag["name"], tuple(tag["color"]), 13, ttl=0.8)
            if not pix:
                V.play(f"status_{e['tag']}", self._ctx(target=e["unit"], color=tuple(tag["color"])))
        elif t == "reaction" and e.get("friendly"):     # союзник или среда: теги погасили друг друга
            self.float_text(e["unit"], e["name"], (190, 225, 245), 15, ttl=1.0, dy=10)
            V.play("cleanse_small", self._ctx(target=e["unit"], color=(190, 225, 245)))
        elif t == "reaction":
            u = e["unit"]
            c1, c2 = (self.tag_color(x) for x in e["tags"])
            x, y = self.unit_pos(u)
            if not pix:
                V.play(f"reaction_{e['id']}", self._ctx(target=u, color=T.mix(c1, c2, 0.5)))
            from ui import settings
            if settings.SETTINGS.get("text_status", True):      # «ПАР!» и т. п. — в группе состояний
                self.fx.append(Fx("text", 1.4, x=x, y0=y - 70, s=e["name"].upper() + "!", color=T.mix(c1, c2, 0.5),
                                  size=24))
        elif t == "enchant_proc":
            self.float_text(e["unit"], e.get("name", "Зачарование"), (255, 215, 130), 15, ttl=1.0)
            V.play("buff_good", self._ctx(target=e["unit"]))
        elif t == "passive":
            u = e["unit"]
            same = next((f for f in self.fx if f.kind == "badge" and f.unit is u and f.name == e["name"]), None)
            if same:
                same.age, same.count = 0.0, same.count + 1
            else:
                self.fx.append(Fx("badge", 1.6, unit=u, name=e["name"], count=1))
            self.fx.append(Fx("pip", 0.8, unit=u, idx=u.pp))  # пипс, который только что потрачен
            V.play("passive", self._ctx(target=u))
            if e["kind"] == "intercede" and e["other"] is not None:
                self.fx.append(Fx("link", 0.6, src=u, dst=e["other"], color=T.PP_COLOR))
                V.emit_line("light_motes", self.unit_pos(u), self.unit_pos(e["other"]), T.PP_COLOR, step=14)
        elif t == "link":          # отскок/цепь: короткий снаряд от одной цели к другой; гроза — молния
            col = tuple(e["color"]) if e.get("color") else (230, 230, 255)
            ctx = self._ctx(e["src"], e["dst"], color=col)
            if col == tuple(self.data.tags["storm"]["color"]):
                V.bolt(ctx["caster"], ctx["target"], col, 8, 0.26, 0.2, 1)
                V.play("link_storm", ctx)
            else:
                V.projectile(ctx["caster"], ctx["target"], 1400, ["bolt_head", "bolt_halo"], None, col,
                             ribbon="link", on_hit=lambda: V.play("link_hit", ctx))
        elif t == "line" and pix_weapon:
            pass                      # выпад — струя копья пиксельного оружия (ui/pix_weapons.py)
        elif t == "line":          # пронзание: лента через всю линию (вид — от навыка, что её выпустил)
            name, color, scale, tier = self._line
            ctx = self._ctx(e["src"], color=color, scale=scale, tier=tier)
            if e["cells"]:
                ctx["target"] = T.cell_center(e["cells"][-1])
                ctx["target_ground"] = T.cell_feet(e["cells"][-1])
                ctx["cells"] = [T.cell_feet(c) for c in e["cells"]]
            V.play(name, ctx)
        elif t == "buff" and e.get("fresh", True):
            good = buff_good(e["stat"], e["value"])
            self.float_text(e["unit"], BUFF_TEXT.get(e["stat"], lambda v: e["stat"])(e["value"]),
                            (150, 240, 160) if good else (255, 150, 120), 13, ttl=1.0)
            V.play("buff_good" if good else "buff_bad", self._ctx(target=e["unit"]))
        elif t == "execute":
            self.float_text(e["unit"], "КАЗНЬ", (255, 90, 80), 16, ttl=1.0, dy=12)
            V.play("big_hit", self._ctx(target=e["unit"], color=(255, 90, 80)))
        elif t == "thorns":
            self.fx.append(Fx("link", 0.4, src=e["unit"], dst=e["dst"], color=(200, 200, 210)))
        elif t == "interrupt":
            self.float_text(e["unit"], "Каст сорван!", T.CAST, 15)
            V.emit("hit_sparks", *self.unit_pos(e["unit"]), color=T.CAST)
        elif t == "stun":
            look = e.get("look", "stun")
            if look != "sleep":
                self.float_text(e["unit"], IC.CONTROL_NAMES.get(look, "Оглушение") + "!",
                                IC.CONTROL_COLORS.get(look, (255, 240, 120)), 17, ttl=1.1, dy=8)
        elif t == "taunt":
            self.float_text(e["unit"], "!", T.TEAM_ENEMY, 22, ttl=0.7)
        elif t == "shield":
            self.float_text(e["unit"], f"Щит {e['amount']}", (220, 230, 255), 14)
            if self.pix.on:           # пиксельный барьер: сфера, куб или октаэдр по классу наложившего
                self.pix.extra.add_barrier(e["unit"], self._owner_cls(self._skill_now))
            else:
                V.play("shield_small", self._ctx(target=e["unit"]))
        elif t == "cleanse":
            names = [IC.CONTROL_NAMES.get(n) or (self.data.tags[n]["name"] if n in self.data.tags else
                     IC.BUFF_NAMES.get(n, n)) for n in e.get("names", [])]
            text = "Снято: " + ", ".join(dict.fromkeys(names)) if names else "Очищен"
            self.float_text(e["unit"], fit(text, 14, 220), (240, 240, 200), 14, ttl=1.2)
            V.play("cleanse_small", self._ctx(target=e["unit"]))
        elif t == "fizzle":
            self.float_text(e["unit"], "Не вышло", T.TEXT_DIM, 13)
        elif t == "rise" or (t == "death" and e.get("rises")):
            u = e["unit"]
            self.gone.discard(u.id)
            self.float_text(u, "Встаёт!", (190, 230, 160), 16, ttl=1.1)
            V.play("rise_fx", self._ctx(target=u, color=(170, 230, 160)))
        elif t == "death":
            u = e["unit"]
            V.play("death", self._ctx(target=u))
            if u.team != PLAYER or u.summon:   # враг и тотем рассыпаются на пиксели, герой остаётся лежать
                rect = next((r for r, w in self.sprite_rects if w is u), None)
                if rect is not None:
                    V.emit_sprite(self.sprite_of(u, self.anim(u).facing < 0), rect)
                self.gone.add(u.id)
            else:
                self.fallen.add(u.id)
        elif t == "cell_reaction":
            x, y = T.cell_center(e["pos"])
            self.fx.append(Fx("cell", 0.6, pos=e["pos"], color=self.tag_color(e["tag"])))
            if not pix:
                V.play("cell_burst", self._ctx(center=e["pos"], color=self.tag_color(e["tag"])))
            self.float_text((x, y + 20), e["name"], self.tag_color(e["tag"]), 13, ttl=1.1)
        elif t == "cast_start":
            self._cast_visuals(e["unit"], e["skill"])
        elif t == "channel_ap":
            self.float_text(e["unit"], f"−{e['amount']} AP", (180, 150, 255), 15, ttl=0.8, dy=10)
        elif t == "channel_tick":
            center = e["center"]
            if self.pix.on:
                if e.get("kind") == "meteor":             # пиксельный метеор: падает из-за кадра
                    self._meteor_warn = max(self._meteor_warn, 0.8)
                    S = self.pix.spells
                    g = (center[0] + 0.5, center[1] + 0.5, 0.0)
                    a = (g[0] - 1.6, g[1] - 5.0, 5.2)      # далеко над верхним краем экрана
                    S.comet(a, g, "fire_big",
                            lambda p, d: S.fire_hit_ground(p, d, (), radius=1), speed=8, scale=2.0)
                else:                                     # молитва: пиксельный столб света и кольцо
                    self.pix.light.prayer_tick(center)
            else:
                gx, gy = T.cell_feet(center)
                if e.get("kind") == "meteor":
                    V.projectile((gx - 90, gy - 560), (gx, gy), 900, None, None,
                                 (255, 150, 70), 0, 1.2,
                                 on_hit=lambda: V.play("meteor_impact", self._ctx(center=center, color=(255, 140, 60))),
                                 ribbon=("meteor_smoke", "meteor_fire"), light="orb_big", sfx="fireorb_big")
                else:
                    V.play("judgment_beam", self._ctx(center=center, color=(255, 240, 170), scale=1.0))
                    V.play("holy_ring", self._ctx(center=center, color=(255, 240, 170), scale=0.8))
        elif t == "channel_end":
            if e.get("reason") == "interrupt":
                self.float_text(e["unit"], "Канал прерван!", (255, 160, 100), 15, ttl=1.0)
        elif t == "arena_warn":
            self._arena_warn(e)
        elif t == "arena_hit":
            self._arena_hit(e)
        elif t == "tide_end":
            pts = [T.cell_feet(p) for p in e["cells"]]
            if pts:
                V.play("tide_wave", {"cells": pts[::3], "target": pts[0], "target_ground": pts[0], "scale": 0.6})
        elif t == "charm":
            self.float_text(e["unit"], "Очарован!", (255, 140, 210), 16)
            V.play("charm_fx", self._ctx(target=e["unit"], color=(255, 140, 210)))
        elif t == "charm_end":
            self.float_text(e["unit"], "Пришёл в себя", (220, 220, 230), 13, ttl=0.8)
        elif t == "fall":
            self.float_text(e["unit"], "Падение!", (200, 200, 255), 17, ttl=1.1)
            V.play("fall_fx", self._ctx(target=e["unit"]))
        elif t == "fall_land":
            self.float_text(e["unit"], "Выбрался", (230, 220, 180), 14, ttl=0.9)
            V.emit("dust", *T.cell_feet(e["cell"]))
        elif t == "rockfall":
            cells = e.get("cells") or []
            ctx = self._ctx(e.get("src"), None, e.get("center"), cells, (170, 145, 115), 1.0)
            V.play("rockfall_drop", ctx)
            V.screen_fx(shake=2)
        elif t == "rift":
            cells = e.get("cells") or []
            ctx = self._ctx(e.get("src"), None, e.get("center"), cells, (120, 90, 70), 1.0)
            V.play("rift_open", ctx)
            V.screen_fx(shake=8)
        elif t == "weather":
            wd = self.data.weathers.get(e["id"], {})
            col = tuple(wd.get("color", (190, 225, 255)))
            self.banner = [e.get("name", wd.get("name", "Погода")).upper(), "Погода изменилась", 2.0, col]
            if not self.pix.on:
                V.play("weather_snow", self._ctx(e.get("src"), None, e.get("center"), None, col, 1.0))
        elif t == "weather_extend":
            self.float_text(e["unit"], "Метель продлена", (190, 225, 255), 14, ttl=1.0)
        elif t == "weather_end":
            self.banner = [e.get("name", "Погода").upper(), "Погода стихла", 1.5, (170, 200, 235)]
        elif t == "vortex":
            if not self.pix.on:
                V.play("snow_vortex", self._ctx(e.get("src"), None, e.get("center"), [e.get("center")],
                                                 (190, 225, 255), 1.0))
        elif t == "vortex_tick":
            if not self.pix.on:
                V.play("snow_vortex_tick", self._ctx(e.get("src"), None, e.get("center"), [e.get("center")],
                                                      (210, 235, 255), 1.0))
        elif t == "cryo_cataclysm":
            self.banner = ["ЛЕДЯНОЙ ВЕК", "Вся карта скована льдом", 2.2, (210, 240, 255)]
            if not self.pix.on:
                V.play("cryo_cataclysm", self._ctx(e.get("unit"), None, None, None, (210, 240, 255), 1.0))
            V.screen_fx(shake=10, flash=0.35, flash_color=(220, 245, 255), hitstop=0.08)
        elif t == "portal":
            for p in (e["src"], e["dst"]):
                gx, gy = T.cell_feet(p)
                V.play("portal_fx", {"target": (gx, gy - 26), "target_ground": (gx, gy), "cells": [(gx, gy)],
                                     "color": (190, 140, 255), "scale": 1.0})
        elif t == "slide":
            V.emit("skid", *self.feet_pos(e["unit"]))
        elif t == "armor_break":
            self.float_text(e["unit"], "Броня расколота!", (255, 190, 120), 14, ttl=1.0, dy=12)
            V.play("armor_break_fx", self._ctx(target=e["unit"]))
        elif t == "frost_armor" and not pix:
            V.play("frost_armor_fx", self._ctx(target=e["unit"]))
        elif t == "summon":
            u = e["unit"]
            V.play("summon_appear", self._ctx(target=u, color=u.color))
        elif t == "aura":
            self._aura(e["unit"], e["radius"])
        elif t == "form":
            u = e["unit"]
            col = (150, 240, 120) if e["form"] != "wolf" else (200, 200, 220)
            V.play("shapeshift", self._ctx(caster=u, color=col))
            self.float_text(u, {"bear": "Медведь", "wolf": "Волк"}.get(e["form"], "Человек"), col, 14)
        elif t == "reveal":
            V.play("reveal_fx", self._ctx(target=e["unit"]))
        elif t == "vanish":
            u = e["unit"]
            if self.pix.on:
                self.pix.arch.burst(u.cell[0] + 0.5, u.cell[1] + 0.5, 0.35, "shadow", n=70, speed=2.4, life=0.65)
                self.float_text(u, f"Тень ×{e.get('stacks', 1)}", (170, 140, 255), 14, ttl=0.9)
            else:
                V.play("vanish_smoke", self._ctx(target=u))
        elif t == "backstab":
            self.float_text(e["unit"], "В спину!", (255, 90, 110), 15, ttl=0.9, dy=14)
            V.play("backstab_fx", self._ctx(target=e["unit"]))
        elif t == "sleep":
            self.float_text(e["unit"], "Сон", (210, 190, 255), 14)
        elif t == "wake":
            self.float_text(e["unit"], "Проснулся!", (255, 230, 150), 13, ttl=0.8)
        elif t == "pull" and pix_weapon:
            pass                      # крюк на цепи тащит цель сам
        elif t == "pull":
            V.play("pull_fx", self._ctx(e["src"], e["unit"], color=(200, 200, 210)))
        elif t == "refresh":
            if e.get("ap"):
                self.float_text(e["unit"], f"+{e['ap']} AP", T.AP_COLOR, 15)
            V.play("refresh_fx", self._ctx(target=e["unit"]))
        elif t == "revive":
            u = e["unit"]
            self.fallen.discard(u.id)
            self.gone.discard(u.id)
            self.float_text(u, "Воскрешён!", (255, 240, 170), 17, ttl=1.3)
            if self.pix.on:
                self.pix.light.revived(u)
                if self._skill_now == "phoenix":
                    self.pix.light.phoenix_shield(u)
            else:
                V.play("heal_small", self._ctx(target=u, color=(255, 240, 170)))
        elif t == "object_break":
            u = e["unit"]
            eff = e.get("fx") or {}
            rect = next((r for r, w in self.sprite_rects if w is u), None)
            if rect is not None and not pix:
                V.emit_sprite(self.sprite_of(u), rect)
            self.gone.add(u.id)
            gx, gy = T.cell_feet(u.cell)
            r = eff.get("radius", 0)
            cells = [T.cell_feet(p) for p in self._fx_cells(u.cell, r)] if r else [(gx, gy)]
            if eff.get("damage"):
                col = self.tag_color(eff.get("tag"), (255, 150, 60))
                if not pix:
                    V.play("mine_blast", {"target": (gx, gy - 26), "target_ground": (gx, gy), "cells": cells,
                                      "color": col, "scale": 1.0 + 0.4 * r})
                self.float_text((gx, gy - 40), "ВЗРЫВ!", col, 22, ttl=1.1)
            else:
                col = tuple(self.data.config["hazards"][eff["hazard"]]["color"]) if eff.get("hazard") else u.color
                if not pix:
                    V.play("cell_burst", {"target": (gx, gy - 20), "target_ground": (gx, gy), "cells": cells,
                                      "color": col, "scale": 1.0})
                if u.obj.get("guard"):
                    self.float_text((gx, gy - 40), "ПОТЕРЯН!", (255, 110, 110), 20, ttl=1.4)
        elif t == "crit":
            self.float_text(e["unit"], "КРИТ!", (255, 215, 90), 19, ttl=0.9, dy=22)
        elif t == "dodge":
            self.float_text(e["unit"], "уклонился", (170, 230, 255), 14, ttl=0.8, dy=6)
        elif t == "collision":
            u = e["unit"]
            self.float_text(u, f"Удар! -{e['amount']}", (255, 210, 140), 16, ttl=0.9, dy=16)
            self.anim(u).hit = HIT_T
            V.play("big_hit", self._ctx(target=u, color=(255, 220, 170)))
        elif t in ("spawn", "source_spawn"):
            u = e["unit"]
            V.play("summon_appear", self._ctx(target=u, color=u.color))
        elif t == "wave":
            self.banner = [f"ВОЛНА {e['wave']} / {e['total']}", "", 2.2, (255, 170, 120)]
        elif t == "intermission":
            self.banner = ["ПЕРЕДЫШКА", "Перестройтесь: следующая волна уже видна. Enter — вызвать сразу", 2.6,
                           (150, 210, 255)]
        elif t == "phase":
            self.banner = [e["name"].upper() or "НОВАЯ ФАЗА", e["unit"].name, 2.2, (255, 130, 90)]
            V.play("big_hit", self._ctx(target=e["unit"], color=(255, 130, 90)))
        elif t == "enrage":
            self.banner = [f"ВРАГИ В ЯРОСТИ ×{e['mult']:.2f}", "Бой затянулся — враги бьют всё сильнее", 2.4,
                           (255, 110, 90)]
        elif t == "gather":
            gx, gy = T.cell_feet(e["center"])
            V.play("gravity_fx", {"target": (gx, gy - 20), "target_ground": (gx, gy), "cells": [(gx, gy)],
                                  "color": (180, 150, 255), "scale": 1.0 + 0.3 * e.get("radius", 2)})
        elif t == "swap":
            u, src = e["unit"], e["src"]
            V.emit_line("light_motes", self.unit_pos(u), self.unit_pos(src), (190, 160, 255), step=8)
            self.float_text(u, "Обмен!", (190, 160, 255), 15, ttl=0.9)
        elif t == "levitate":
            self.float_text(e["unit"], "Невесомость!", (190, 160, 255), 16, ttl=1.0, dy=8)
        elif t == "land":
            self.float_text(e["unit"], "Падение!", (220, 200, 255), 15, ttl=0.9)
            V.play("land_impact", self._ctx(target=e["unit"], color=(190, 160, 255)))
        elif t == "terrain_cast":
            names = {"grass": "Корни!", "water": "Волна!", "stone": "Валун!", "lava": "Извержение!",
                     "ice_floor": "Шипы льда!"}
            self.float_text(e["unit"], names.get(e["ground"], "Сила земли"), (190, 220, 140), 14, ttl=0.9, dy=10)
        elif t == "reagent":
            self.float_text(e["unit"], f"Реактив ×{len(e['tags'])}", (190, 230, 140), 16, ttl=1.0, dy=10)
        elif t == "order":
            self.float_text(e["unit"], e["name"], (255, 210, 110), 16, ttl=1.0, dy=14)
            V.play("buff_good", self._ctx(target=e["unit"], color=(255, 210, 110)))
        elif t == "rage":
            self.float_text(e["unit"], f"Ярость ×{e['value']:.2f}", (255, 90, 80), 15, ttl=0.9)
        elif t == "tether":
            self.float_text(e["unit"], "Привязь", (255, 170, 200), 14, ttl=0.9)
        elif t == "merge":
            self.float_text(e["host"], "Слияние!", (255, 170, 200), 17, ttl=1.2, dy=10)
            V.play("spirit_link_fx", self._ctx(target=e["host"], color=(255, 170, 200)))
        elif t == "unmerge":
            self.float_text(e["unit"], "Вышел", (255, 190, 210), 14, ttl=0.9)
        elif t == "trap_set":
            gx, gy = T.cell_feet(e["pos"])
            V.play("trap_snap", {"target": (gx, gy - 10), "target_ground": (gx, gy), "cells": [(gx, gy)],
                                 "color": (200, 190, 150), "scale": 0.7})
        elif t == "wall":
            self.float_text(e["src"], "Ледяная стена", (170, 220, 255), 14, ttl=0.8)
        elif t == "fire_wall":
            self.float_text(e["src"], "Стена огня", (255, 150, 70), 15, ttl=0.9)
            if self.pix.on:
                cells = e.get("cells") or [e["center"]]
                self.pix.fire_wall(cells, e.get("duration", 6.0))
                for p in cells:
                    self.pix.arch.burst(p[0] + 0.5, p[1] + 0.5, 0.28, "fire", n=58, speed=2.8, life=0.75)
        elif t == "drain":
            self.float_text(e["unit"], "−2 AP", (180, 150, 255), 15, ttl=0.9, dy=10)
        elif t == "stoke":
            self.float_text(T.cell_feet(e["center"]), "Огонь сильнее!", (255, 150, 60), 15, ttl=0.9)
        elif t == "meteor_rain":
            self.float_text(T.cell_feet(e["center"]), "Метеоры!", (255, 120, 60), 17, ttl=1.1)
        elif t == "terrain":
            pts = [T.cell_feet(p) for p in e["cells"]]
            fx_name, col = {"lava": ("eruption_hit", (255, 120, 40)), "water": ("tide_wave", (90, 160, 255)),
                            "stone": ("land_impact", (180, 170, 150)), "grass": ("nature_bloom", (140, 220, 110))
                            }.get(e["terrain"], ("ice_nova", (190, 230, 255)))
            if not pix:
                V.play(fx_name, {"target": pts[0], "target_ground": pts[0], "cells": pts, "color": col, "scale": 0.7})
        elif t == "shatter" and not pix:
            V.play("reaction_shatter", self._ctx(target=e["unit"], color=(190, 230, 255)))
        elif t == "corpse_use":
            gx, gy = T.cell_feet(e["pos"])
            col = {"blast": (140, 230, 110), "raise": (200, 230, 180), "devour": (170, 120, 230),
                   "cloud": (110, 200, 80), "wall": (225, 215, 195)}.get(e["do"], (200, 200, 200))
            V.play("toxic_burst" if e["do"] in ("blast", "cloud") else "raise_fx",
                   {"target": (gx, gy - 20), "target_ground": (gx, gy), "cells": [(gx, gy)], "color": col,
                    "scale": 1.0})
        elif t == "rewind":
            a, b = T.cell_feet(e["src"]), T.cell_feet(e["dst"])
            V.emit_line("light_motes", a, b, (240, 210, 120), step=8)
            self.float_text(e["unit"], "Откат!", (240, 215, 130), 16, ttl=1.0)
            V.play("refresh_fx", self._ctx(target=e["unit"], color=(240, 210, 120)))
        elif t == "stasis":
            self.float_text(e["unit"], "Стазис!", (240, 205, 110), 17, ttl=1.0, dy=8)
        elif t == "shackle":                           # связывающая стрела: прибиты оба
            for u in (e["unit"], e.get("other")):
                if u is not None:
                    self.float_text(u, "Прибит!", (220, 200, 150), 16, ttl=1.0, dy=8)
        elif t == "leap":                              # отскок лучника: послеобраз на старой клетке
            self.add_ghost(e["unit"], 0.35, (200, 230, 255))
        elif t in ("mark", "mark_max", "zone_pulse", "quiver", "corpse_make"):
            self._kit_event(e, pix)
        elif t == "mutator":                           # механика врага сработала по герою
            d = self.data.mutators[e["mutator"]]
            self.float_text(e["unit"], {"suppressor": "Заглушён!", "devourer": "Стак украден!"}.get(e["mutator"], d["name"]),
                            tuple(d["color"]), 15, ttl=1.0, dy=10)
        elif t == "mutator_warn":
            tag = e.get("tag", "fire")
            col = (160, 225, 250) if tag == "ice" else (255, 140, 70)
            self.float_text(T.cell_feet(e["pos"]), "Заморозит!" if tag == "ice" else "Взорвётся!",
                            col, 16, ttl=e.get("delay", 1.0))
        elif t == "mutator_lightning":
            for v in e.get("targets", []):
                if pix:
                    self.pix.extra.zap(e["unit"], v)
                else:
                    gx, gy = T.cell_feet(v.cell)
                    V.bolt((gx + 30, gy - 420), (gx, gy - 20), (170, 175, 255), 9, 0.28, 0.2, 0)
                    V.emit("hit_sparks", gx, gy - 20, color=(190, 200, 255))
            self.float_text(e["unit"], "Молния!", (170, 180, 255), 16, ttl=1.0, dy=12)
        elif t == "mutator_blast":
            gx, gy = T.cell_feet(e["pos"])
            tag = e.get("tag", "fire")
            if tag == "ice":
                col = (160, 225, 250)
                if pix:
                    self.pix.arch.burst(e["pos"][0] + 0.5, e["pos"][1] + 0.5, 0.3, "ice", n=60, speed=2.2, life=0.65)
                else:
                    V.play("ice_burst", {"target": (gx, gy - 24), "target_ground": (gx, gy), "cells": [(gx, gy)],
                                         "color": col, "scale": 1.0})
            else:
                col = (255, 140, 50)
                if pix:
                    self.pix._at("blast_m", (gx, gy), lift=0.3, scale=1.2)
                    self.pix.arch.burst(e["pos"][0] + 0.5, e["pos"][1] + 0.5, 0.3, "fire", n=60, speed=2.4, life=0.6)
                else:
                    V.play("fire_explosion", {"target": (gx, gy - 24), "target_ground": (gx, gy), "cells": [(gx, gy)],
                                              "color": col, "scale": 1.0})
            self.vfx.screen_fx(shake=5)
        elif t == "death_burst":
            gx, gy = T.cell_feet(e["pos"])
            if pix:
                self.pix.arch.burst(e["pos"][0] + 0.5, e["pos"][1] + 0.5, 0.35, "fire",
                                    n=55, speed=2.6, life=0.65)
            else:
                V.play("fire_explosion", {"target": (gx, gy - 24), "target_ground": (gx, gy),
                                          "cells": [(gx, gy)], "color": (255, 150, 60), "scale": 1.0})
            self.vfx.screen_fx(shake=3)
            self.float_text(e["unit"], "Взрыв!", (255, 175, 80), 16, ttl=0.9, dy=12)
        elif t == "boss_phase":
            self.float_text(e["unit"], "БЕШЕНСТВО!" if e.get("rage") else "Подмога!", (255, 110, 90), 20, ttl=1.4, dy=16)
            self.vfx.screen_fx(shake=6)
        elif t == "melody":
            self.float_text(e["unit"], ("Финал: " if e.get("finale") else "♪ ") + e["name"], (255, 190, 230), 17,
                            ttl=1.2, dy=12)
            if pix:
                x, y = self.ground_pos(e["unit"])
                self.pix.arch.ring(x, y, 2.6, "sound", n=160, life=0.6, out=True, temp=0.85)
        elif t == "note_play":
            self.float_text(e["unit"], e["note"], (255, 210, 240), 14, ttl=0.6)
        elif t == "intercept":
            g, w = e["unit"], e["ward"]
            self.float_text(g, "Перехват!", (150, 200, 255), 15, ttl=0.9, dy=14)
            self.fx.append(Fx("link", 0.4, src=w, dst=g, color=(150, 200, 255)))
            V.play("shield_impact", self._ctx(target=g, color=(150, 200, 255)))
        elif t == "guard":
            self.float_text(e["unit"], "Под защитой", (150, 200, 255), 14, ttl=1.0)
        elif t == "watch":
            self.float_text(e["unit"], "Дозор", (255, 210, 120), 14, ttl=0.9)
        elif t == "watch_fire":
            self.float_text(e["dst"], "ДОЗОР!", (255, 200, 90), 18, ttl=1.0, dy=10)
        elif t == "detonate" and not pix:
            gx, gy = T.cell_feet(e["pos"])
            V.play("fire_explosion", {"target": (gx, gy - 24), "target_ground": (gx, gy), "cells": [(gx, gy)],
                                      "color": (255, 140, 50), "scale": P.scale_at(e["pos"][1] + 0.5)})
        elif t == "delay_hit":
            if e["unit"] is not None and not self.pix.on:      # пиксельный обет рисует свой столб света
                V.play("great_heal", self._ctx(target=e["unit"], color=(255, 240, 170)))
        elif t == "fuse":
            self.float_text(e["unit"], "Фитиль!", (255, 170, 80), 14, ttl=0.9)
        elif t == "fuse_chain":                       # Фитиль-кнопка: огонёк бежит от подрывника по зарядам
            pts = [T.cell_feet(e["unit"].cell)] + [T.cell_feet(p) for p in e["cells"]]
            for a, b in zip(pts, pts[1:]):
                V.emit_line("light_motes", a, b, (255, 190, 90), step=6)
            self.float_text(e["unit"], "Фитиль!", (255, 170, 80), 16, ttl=1.0)
        elif t == "barrel_rain":                      # бочки падают с неба на свои клетки
            for i, p in enumerate(e["cells"]):
                gx, gy = T.cell_feet(p)
                self.vfx.projectile((gx - 60, gy - 520), (gx, gy), 900, None, None, (200, 140, 80), 0, 1.0,
                                    prop="barrel", dur=0.25 + 0.15 * i, spin=math.radians(240))
        elif t == "ball_start":                       # шаровая молния: медленный шар по прямой
            a = self.unit_pos(e["unit"])
            gx, gy = T.cell_feet(e["cells"][-1])
            self.vfx.projectile(a, (gx, gy - 24), 300, None, None, (170, 175, 255), 0, 1.4, sfx="energy_orb",
                                ribbon="bolt_trail", dur=len(e["cells"]) / e["speed"])
        elif t == "sky_bolt":                         # грозовой фронт: молния с неба в клетку
            gx, gy = T.cell_feet(e["pos"])
            V.bolt((gx + 30, gy - 420), (gx, gy - 20), (170, 175, 255), 9, 0.28, 0.2, 0)
            V.emit("hit_sparks", gx, gy - 20, color=(190, 200, 255))
        elif t == "storm_front":
            self.float_text(e["unit"], "Грозовой фронт!", (170, 175, 255), 18, ttl=1.4)
            self.vfx.screen_fx(dim=0.2, dim_time=e["duration"])
        elif t == "ancestors":
            self.float_text(e["unit"], "Предки!", (200, 220, 150), 18, ttl=1.4)
        elif t == "powder_trail":
            self.float_text(e["unit"], "Порох!", (200, 170, 120), 14, ttl=0.9)
        elif t == "toss":
            self.anim(e["unit"]).toss = TOSS_T
        elif t == "rush":
            V.emit_line("light_motes", T.cell_feet(e["src"]), T.cell_feet(e["dst"]), (230, 210, 180), step=10)
        elif t == "beat":
            u = e["unit"]
            V.play("aura_pulse", self._ctx(caster=u, color=(255, 170, 220), scale=0.8))
            self.float_text(u, f"♪ {e['beat']}/{e['beats']}", (255, 180, 230), 13, ttl=0.7, dy=6)
        elif t == "note":
            self.float_text(e["src"], "♪", (255, 180, 230), 18, ttl=0.8, dy=20)
        elif t == "finale":
            u = e["unit"]
            V.play("inspire_fx", self._ctx(caster=u, color=(255, 170, 220)))
            self.float_text(u, f"Финал! нот: {e['notes']}", (255, 190, 235), 18, ttl=1.4, dy=12)
        elif t == "mine":
            gx, gy = T.cell_feet(e["pos"])
            if not pix:
                V.play("mine_blast", {"target": (gx, gy - 26), "target_ground": (gx, gy), "cells": [(gx, gy)],
                                  "color": (255, 150, 60), "scale": 1.0})
            self.float_text((gx, gy - 30), "Мина!", (255, 150, 90), 15, ttl=0.9)

    def _cast_visuals(self, u, sid):
        """Каст: магический круг и круг-заливка под ногами, свет, искры снизу вверх и сходящиеся огоньки, у больших
        заклинаний — копящаяся сфера над головой, затемнение и полосы кадра. Всё живёт, пока идёт каст."""
        sk = u.skill_defs[sid]
        lib = self.vfx.lib["casts"]
        spec, tier = self.skill_spec(sid, sk)
        cast = dict(lib["default"], **lib.get(sid, {}))
        if sk.get("branch"):
            cast.update(lib.get(f"{sid}.{sk['branch'][0]}", {}))
        tag = next((eff["tag"] for eff in sk["effects"] if eff.get("tag")), None)
        color = tuple(spec["color"]) if spec.get("color") else self.tag_color(
            tag, (255, 215, 140) if u.team == PLAYER else (255, 120, 100))
        alive = (lambda: u.alive and u.cast is not None and u.cast["skill"] == sid)
        V = self.vfx
        if self.pix.on and u.team == PLAYER:            # почерк класса: перья, ноты, песок… (ui/pix_motif.py)
            self.pix.motif.start_cast(u, alive)
        if self.pix.on and u.role != "caster":         # не маг: без пентаграммы и сферы — аура силы вокруг
            self.pix.cast_aura(u, sid, sk, alive)
            return
        size = cast["size"] * (1.4 if u.boss else 1) * (1 + 0.12 * tier)
        feet = (lambda: self.feet_pos(u))
        V.decal(shape=cast["circle"], pos=feet, size=size, color=resolve_color("tag", color), alive=alive,
                alpha=(0.95, 0.95), grow=(1, 1), spin=70, ground=True, hdr=1.6, fade=0.2, under=True)
        V.add_sfx("cast_disc", feet, color, size / 120, alive=alive)
        V.add_light({"radius": size * 1.2, "intensity": 0.9, "flicker": 0.15}, feet, color, alive=alive)
        V.emitter("cast_motes", 30, lambda e: self.feet_pos(u), color, alive=alive)
        V.emitter("cast_converge", 22, lambda e: self.unit_pos(u), color, alive=alive)
        area = self.pix.cast_area(u, sid, sk, alive)     # Буран: туча над целью — сферы над головой нет
        if cast.get("orb") and not area:  # сфера над головой копит силу
            head = (lambda: (self.feet_pos(u)[0], self.feet_pos(u)[1] - self.unit_h(u) - 22))
            if not self.pix.cast_orb(u, sk, head, alive, tier):
                V.add_sfx(cast["orb"], head, color, 1 + 0.15 * tier, alive=alive)
            V.add_sfx({"mode": "d_pinch", "size": 140, "extra": 6}, head, color, 1.0, alive=alive)
        if cast.get("dim") or u.boss:
            V.screen_fx(dim=cast.get("dim", 0.3), dim_time=sk["cast"])
        if cast.get("bars"):
            V.screen_fx(bars=cast["bars"], bars_time=sk["cast"] + 0.4)

    def _arena_warn(self, e):
        """Предупреждение о событии поля: клетки мигают, крупная надпись."""
        col = ARENA_COLORS.get(e["kind"], (255, 220, 120))
        for p in e["cells"]:
            self.fx.append(Fx("warn", e["delay"], pos=p, color=col))
        if e["kind"] in ("wind", "bellows"):
            arrow = "→ →" if e["dir"][0] > 0 else "← ←"
            text = f"{e['name']} {arrow}"
        else:
            text = e["name"] + "!"
        self.fx.append(Fx("banner", e["delay"] + 0.6, s=text, color=col))

    def _arena_hit(self, e):
        V = self.vfx
        kind, cells = e["kind"], e["cells"]
        pts = [T.cell_feet(p) for p in cells]
        if self.pix.arena(kind, pts):
            return
        ctx = lambda p: {"target": (p[0], p[1] - 26), "target_ground": p, "cells": [p], "scale": 1.0,  # noqa: E731
                         "color": ARENA_COLORS.get(kind)}
        if kind == "eruption":
            for p in pts:
                V.play("eruption_hit", ctx(p))
        elif kind == "ladle" and pts:              # ковш: расплав течёт вдоль ряда
            for i, p in enumerate(pts):
                V.play("eruption_hit", dict(ctx(p), scale=0.8, delay=0.06 * i))
            self.vfx.screen_fx(shake=5)
        elif kind == "bellows":                    # меха: порыв, раздувающий огонь
            edge = 0 if e["dir"][0] > 0 else self.grid.w
            rows = [P.project(edge, y + 0.5)[:2] for y in range(self.grid.h)]
            mid = P.project(edge, self.grid.h / 2)[:2]
            V.play("wind_gust", {"target": mid, "cells": rows, "scale": 1.0, "color": (255, 160, 90),
                                 "target_ground": mid, "dir": 0 if e["dir"][0] > 0 else 180})
            for x, y in rows:
                V.emit("wind_lines", x, y, count=4, angle=0 if e["dir"][0] > 0 else 180)
        elif kind == "lightning":
            for p in pts:
                V.play("lightning_cell", ctx(p))
        elif kind == "avalanche" and pts:
            V.play("avalanche_hit", dict(ctx(pts[0]), cells=pts))
        elif kind == "tide" and pts:
            V.play("tide_wave", dict(ctx(pts[0]), cells=pts[::2]))
        elif kind == "wind":
            edge = 0 if e["dir"][0] > 0 else self.grid.w
            rows = [P.project(edge, y + 0.5)[:2] for y in range(self.grid.h)]
            mid = P.project(edge, self.grid.h / 2)[:2]
            V.play("wind_gust", {"target": mid, "cells": rows, "scale": 1.0,
                                 "target_ground": mid, "dir": 0 if e["dir"][0] > 0 else 180})
            for x, y in rows:
                V.emit("wind_lines", x, y, count=4, angle=0 if e["dir"][0] > 0 else 180)
        elif kind == "sandstorm":
            dur = 6.0
            lx, ly = P.project(0, self.grid.h / 2)[:2]
            V.emitter("sand_storm", 14, (lx - 30, ly), duration=dur)
            V.emitter("sand_grit", 90, lambda em: P.project(-0.2, self.vfx.prng.uniform(0, self.grid.h))[:2],
                      duration=dur)
            V.screen_fx(dim=0.25, dim_time=dur)

    def _aura(self, u, radius):
        """Пульс ауры призыва: кольцо; боевая аура бьёт молниями во врагов вокруг, провокация — красными кольцами."""
        V = self.vfx
        kinds = {e["type"] for e in (u.aura or {}).get("effects", [])}   # мутаторы шлют пульс без своей ауры
        ctx = self._ctx(caster=u, color=u.color)
        V.play("aura_pulse", dict(ctx, scale=max(0.5, radius / 2)))
        if "damage" in kinds:
            src = self.unit_pos(u)
            src = (src[0], src[1] - 16)
            for f in self.combat.alive():
                if f.is_enemy(u) and cheb(f.cell, u.cell) <= radius:
                    if self.pix.on:
                        self.pix.extra.zap(u, f)
                    else:
                        V.bolt(src, self.unit_pos(f), (170, 175, 255), 7, 0.24, 0.2, 0)
        if "taunt" in kinds:
            V.play("taunt_pulse", dict(ctx, scale=0.6))

    def _hourglass(self):
        from ui.sprites import res, sprite_path
        if getattr(self, "_hg_res", None) != res():
            import os
            p, k = sprite_path("fx_hourglass")
            self._hg, self._hg_res = None, res()
            if os.path.exists(p):
                im = pygame.image.load(p)
                self._hg = pygame.transform.scale(im, (im.get_width() * 2 // k, im.get_height() * 2 // k))
        return self._hg

    def _corpse_img(self, cell):
        """Лежащий скелет: один из 4 рисунков (по клетке), увеличенный под плоскую карту; нет картинок — None."""
        from ui.sprites import res, sprite_path
        if getattr(self, "_corpses_res", None) != res():
            import os
            self._corpses, self._corpses_res = [], res()
            for i in range(1, 5):
                p, _ = sprite_path(f"corpse_{i}")
                if os.path.exists(p):
                    im = pygame.image.load(p)
                    k = max(1, round(P.FLAT * 0.9 / max(im.get_size())))
                    self._corpses.append(pygame.transform.scale(im, (im.get_width() * k, im.get_height() * k)))
        if not self._corpses:
            return None
        return self._corpses[(cell[0] * 7 + cell[1] * 3) % len(self._corpses)].copy()

    MARK_PAL = {"challenge": "light", "duel": "rage", "cold": "ice", "bomb": "fire"}
    ZONE_PAL = {"cold": "ice", "gravity": "gravity"}

    def _kit_event(self, e, pix):
        """События механик классов (sim/kit.py): метки, их срабатывание, пульс зоны, колчан, новый труп."""
        t = e["t"]
        marks = self.data.config.get("marks", {})
        if t == "mark":
            d = marks.get(e["mark"], {})
            n = f" ×{e['n']}" if d.get("max", 1) > 1 else ""
            self.float_text(e["unit"], d.get("name", e["mark"]) + n, tuple(d.get("color", (255, 220, 120))), 14, ttl=0.8)
            if pix:
                x, y = self.ground_pos(e["unit"])
                self.pix.arch.burst(x, y, 0.6, self.MARK_PAL.get(e["mark"], "light"), n=12, speed=0.8, life=0.4)
        elif t == "mark_max":
            u = e["unit"]
            if e["mark"] == "cold":
                self.float_text(u, "Вморожен!", (170, 225, 255), 17, ttl=1.0, dy=8)
            elif e["mark"] == "bomb":
                gx, gy = T.cell_feet(u.cell)
                if pix:
                    self.pix._at("blast_m", (gx, gy), lift=0.3, scale=1.1)
                    x, y = self.ground_pos(u)
                    self.pix.arch.burst(x, y, 0.3, "fire", n=50, speed=2.2, life=0.6)
                else:
                    V = self.vfx
                    V.play("fire_explosion", {"target": (gx, gy - 24), "target_ground": (gx, gy), "cells": [(gx, gy)],
                                              "color": (255, 140, 50), "scale": P.scale_at(u.cell[1] + 0.5)})
                self.vfx.screen_fx(shake=4)
        elif t == "zone_pulse" and e.get("kind") == "arrows":     # дождь стрел: залп по всем клеткам зоны
            cells = self._fx_cells(e["center"], e["radius"]) or [e["center"]]
            src = e.get("src")
            ctx = self._ctx(src if src is not None and src.alive else None, None, e["center"], cells,
                            (230, 220, 180), 1.0)
            self.vfx.play("volley_rain", ctx)
        elif t == "zone_pulse" and pix:
            x, y = e["center"][0] + 0.5, e["center"][1] + 0.5
            self.pix.arch.ring(x, y, e["radius"] + 0.3, self.ZONE_PAL.get(e.get("kind"), "spirit"), n=90, life=0.5,
                               out=e.get("kind") != "gravity", temp=0.7)
        elif t == "quiver":
            q = self.data.config.get("quiver", {}).get(e["arrow"], {})
            self.float_text(e["unit"], q.get("name", e["arrow"]), (255, 220, 150), 15, ttl=1.0)
        elif t == "corpse_make" and pix:
            x, y = e["pos"][0] + 0.5, e["pos"][1] + 0.5
            self.pix.arch.burst(x, y, 0.1, "blood", n=30, speed=1.2, life=0.6)

    def add_ghost(self, u, life, tint):
        """Попросить послеобраз фигурки в следующем кадре (рывок убийцы, перемотка хрономанта)."""
        self._ghost_req[u.id] = (life, tint)

    def _owner_cls(self, sid):
        """Класс, у которого есть этот навык (для вида барьера)."""
        if not sid:
            return None
        if not hasattr(self, "_skill_owner"):
            self._skill_owner = {}
            for cls, c in self.data.classes.items():
                for s in c.get("skills", []):
                    self._skill_owner.setdefault(s, cls)
            for cls, v in getattr(self.data, "story_progression", {}).get("classes", {}).items():
                for e in v.get("skills", []):
                    self._skill_owner.setdefault(e["id"], cls)
        return self._skill_owner.get(sid)

    def _cells_around(self, center, r):
        return self.grid.in_radius(center, r)

    def _fx_cells(self, center, r):
        """Клетки для картинки эффекта: площадь навыка у края поля продолжается за доску (на полях местности).
        Логика боя их не видит — это только визуал."""
        cx, cy = center
        out = []
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - r, cx + r + 1):
                if -P.MARGIN_L < x < P.COLS + P.MARGIN_R - 1 and -P.MARGIN_T < y < P.ROWS + P.MARGIN_B - 1:
                    out.append((x, y))
        return out

    # ---------- камера одиночки: приближение на героя, едет за ним ----------

    follow_unit = None
    follow_zoom = 1.65
    cam_pos = None

    def follow_anchor(self):
        """Куда на экране ставится герой: середина поля над нижней панелью."""
        return T.SCREEN_W * 0.5, BOTTOM_Y * 0.56

    def _follow(self, real_dt):
        u = self.follow_unit
        sc = self.vfx.screen
        if u is None or not self.gl_camera:
            sc.base_zoom = 1.0
            return
        sc.base_zoom = self.follow_zoom
        target = self.feet_pos(u)
        if self.cam_pos is None:
            self.cam_pos = target
        k = min(1.0, real_dt * 6.0)                   # плавно, но не отставая от рывков
        self.cam_pos = (self.cam_pos[0] + (target[0] - self.cam_pos[0]) * k,
                        self.cam_pos[1] + (target[1] - self.cam_pos[1]) * k)
        if sc.zoom_hold <= 0:                         # на паузе зум (колесо) тоже доезжает
            sc.zoom += (sc.base_zoom - sc.zoom) * min(1.0, real_dt * 6)
        ax, ay = self.follow_anchor()
        sx, sy = getattr(sc, "shake_off", (0.0, 0.0))
        sc.center = self.cam_pos
        sc.offset = (ax - self.cam_pos[0] + sx, ay - self.cam_pos[1] + sy)

    def update(self, game_dt, real_dt):
        if self.banner:
            self.banner[2] -= real_dt
            if self.banner[2] <= 0:
                self.banner = None
        self._meteor_warn = max(0.0, self._meteor_warn - game_dt)
        self.clock += real_dt
        for f in self.fx:
            if f.delay > 0:                   # отложенные эффекты (серия яда) ждут своей очереди
                f.delay = max(0.0, f.delay - game_dt)
                if f.delay > 0:
                    continue
            f.age += game_dt  # на паузе эффекты замирают вместе с боем
        self.fx = [f for f in self.fx if f.age < f.ttl]
        for uid, a in self.anims.items():
            a.lunge = max(0.0, a.lunge - game_dt)
            a.hit = max(0.0, a.hit - game_dt)
            a.toss = max(0.0, a.toss - game_dt)
            a.windup = max(0.0, a.windup - game_dt)
            if a.windup <= 0:
                a.heavy = False
            if a.leap is not None:
                a.leap["t"] += game_dt
                u_ = next((x for x in self.combat.units if x.id == uid), None) if self.combat else None
                landed = u_ is not None and u_.cell != a.leap.get("from", u_.cell) and u_.move_t >= 1
                if (landed and a.leap["t"] >= a.leap["dur"]) or a.leap["t"] > a.leap["dur"] + 0.6:
                    a.leap = None                    # приземлился (или навык сорвался)
        if game_dt > 0 and self.combat:
            self._ambient(game_dt)
        self.pix.update(game_dt)
        if self.elf_particles is not None:
            self.elf_particles.update(game_dt)
        self.vfx.real_update(real_dt)
        self.vfx.update(game_dt)
        self._follow(real_dt)
        for name, x, y, size, rot, alpha, flat in self.vfx.marks:
            g = P.unproject(x, y)             # след ложится на плоскую карту: перспектива сплющит его сама
            if g is not None:
                fx, fy = P.ground_to_flat(*g)
                k = P.FLAT / (P.BASE_PX * P.scale_at(g[1]))
                self.marks.stamp(name, fx, fy, size * k, rot, alpha, 1.0 if flat < 1 else flat)
        self.vfx.marks.clear()
        self.marks.fade(game_dt)
        if self.combat:
            self._frame_lights()

    def _rate(self, key, per_sec, dt):
        """Сколько частиц выпустить за кадр при частоте per_sec (дробный остаток копится)."""
        acc = self._emit_acc.get(key, 0.0) + per_sec * dt
        n = int(acc)
        self._emit_acc[key] = acc - n
        return n

    def _ambient(self, dt):
        """Постоянные источники: горящие и ледяные клетки, вода, статусы на юнитах."""
        V = self.vfx
        pix = self.pix.on
        for pos, cell in self.grid.cells.items():
            if cell.hazard:
                x, y = T.cell_feet(pos)
                if cell.hazard in ("fire", "ice") and pix:
                    pass
                elif cell.hazard == "fire":
                    for _ in range(self._rate(("hz", pos), 14 if cell.blaze else 7, dt)):
                        V.emit("flame_fb", x, y - (34 if cell.blaze else 22), color=(255, 210, 90) if cell.blaze else None)
                    if cell.blaze:                    # горящее масло: выше пламя и чёрный дым
                        for _ in range(self._rate(("hs", pos), 3, dt)):
                            V.emit("smoke", x, y - 40, count=1)
                    for _ in range(self._rate(("he", pos), 4, dt)):
                        V.emit("heat_embers", x, y - 6)
                elif cell.hazard in ("ice", "ice_cataclysm"):
                    for _ in range(self._rate(("hz", pos), 4, dt)):
                        V.emit("ice_cell", x, y - 10)
                elif cell.hazard == "poison" and pix:
                    pass                      # газ — ui/pix_extra.py
                elif cell.hazard == "poison":
                    for _ in range(self._rate(("hz", pos), 2.5, dt)):
                        V.emit("toxic_puff", x, y - 16)
                elif cell.hazard == "oil" and not pix:
                    for _ in range(self._rate(("hz", pos), 0.8, dt)):
                        V.emit("water_glint", x, y - 4, color=(255, 220, 150))
            elif cell.terrain == "water":
                for _ in range(self._rate(("w", pos), 1.0, dt)):
                    V.emit("water_glint", *T.cell_center(pos))
            elif cell.terrain == "lava":
                x, y = T.cell_feet(pos)
                for _ in range(self._rate(("lv", pos), 2.5, dt)):
                    V.emit("lava_bubble", x, y - 16)
                for _ in range(self._rate(("le", pos), 2.0, dt)):
                    V.emit("heat_embers", x, y - 6)
            elif cell.terrain == "ice_floor":
                for _ in range(self._rate(("if", pos), 0.6, dt)):
                    V.emit("frost_sparkle", *T.cell_center(pos))
            if cell.portal:
                x, y = T.cell_feet(pos)
                for _ in range(self._rate(("pt", pos), 6, dt)):
                    V.emit("portal_motes", x, y - 6)
        for u in self.combat.alive():
            x, y = self.unit_pos(u)
            if "fire" in u.statuses and not pix:
                for _ in range(self._rate(("burn", u.id), 8, dt)):
                    V.emit("burn", x, y + 4)
            if "water" in u.statuses:
                for _ in range(self._rate(("wet", u.id), 3, dt)):
                    V.emit("water_drip", x, y)
            if "ice" in u.statuses and not pix:
                for _ in range(self._rate(("ice", u.id), 3, dt)):
                    V.emit("frost_sparkle", x, y)
            if "storm" in u.statuses:
                for _ in range(self._rate(("storm", u.id), 4, dt)):
                    V.emit("storm_crackle", x, y)
            if self.pix.on and ("poison" in u.statuses or "oil" in u.statuses):
                self.pix.extra.status_fx(u, dt)          # яд и масло на фигурке — пиксельные пузырьки и капли
            elif "poison" in u.statuses:
                for _ in range(self._rate(("poison", u.id), 3, dt)):
                    V.emit("poison_bubbles", x, y, count=1)
            elif "oil" in u.statuses:
                for _ in range(self._rate(("oil", u.id), 3, dt)):
                    V.emit("oil_drips", x, y + 6)
            if not pix and (u.proto_id == "cryo" or (u.obj and u.proto_id == "ice_wall")):
                for _ in range(self._rate(("cold", u.id), 3 if not u.obj else 1.5, dt)):
                    V.emit("frost_sparkle", x, y - 8)
                if not u.obj and u.moving:
                    for _ in range(self._rate(("cold_trail", u.id), 5, dt)):
                        V.emit("snowflakes", x, y - 20, count=2, scale=0.8)
            if u.asleep:
                for _ in range(self._rate(("zz", u.id), 1.5, dt)):
                    V.emit("zzz", x + 10, y - 30)
        weather = getattr(self.combat, "weather", None)
        if weather and not pix:
            wd = self.combat.data.weathers.get(weather.get("id"), {})
            bx, by, bw, bh = self.fx_bounds
            for _ in range(self._rate(("weather_snow",), 350, dt)):
                V.emit("snowflakes", self.vfx.prng.uniform(bx, bx + bw), by - 12, count=1, scale=1.15, angle=65)
            for _ in range(self._rate(("weather_wind",), 36, dt)):
                V.emit("wind_lines", bx - 40, self.vfx.prng.uniform(by + 30, by + bh - 30), count=1, angle=0,
                       scale=1.0)
            if wd.get("id") == "eternal_winter" or weather.get("id") == "eternal_winter":
                for _ in range(self._rate(("weather_mist",), 4, dt)):
                    V.emit("frost_mist", self.vfx.prng.uniform(bx, bx + bw),
                           self.vfx.prng.uniform(by + 60, by + bh - 40), count=1)
        if not pix:
            for v in getattr(self.combat, "vortices", []):
                vx, vy = T.cell_feet(v["center"])
                for _ in range(self._rate(("vortex", tuple(v["center"])), 140, dt)):
                    V.emit("snowflakes", vx, vy - 14, count=2, scale=1.1)
                for _ in range(self._rate(("vortex_wind", tuple(v["center"])), 8, dt)):
                    V.emit("wind_lines", vx - 45, vy - 18, count=1, angle=0, scale=0.8)

    def _frame_lights(self):
        """Свет на этот кадр: горящие клетки, лёд, горящие юниты."""
        fl = self.vfx.frame_lights
        fl.clear()
        t = self.clock
        for pos, cell in self.grid.cells.items():
            if cell.hazard == "fire":
                x, y = T.cell_feet(pos)
                k = 0.55 + 0.15 * math.sin(t * 13 + pos[0] * 3.1) * math.sin(t * 5.3 + pos[1])
                fl.append(Light((x, y - 10), resolve_color((255, 130, 40), None), 95, k, fadein=0))
            elif cell.hazard in ("ice", "ice_cataclysm"):
                fl.append(Light(T.cell_feet(pos), resolve_color((120, 190, 255), None), 80, 0.3, fadein=0))
            elif cell.hazard == "poison":
                fl.append(Light(T.cell_feet(pos), resolve_color((130, 220, 90), None), 70, 0.25, fadein=0))
            if cell.terrain == "lava":
                k = 0.5 + 0.12 * math.sin(t * 3 + pos[0] * 1.7 + pos[1])
                fl.append(Light(T.cell_feet(pos), resolve_color((255, 110, 40), None), 85, k, fadein=0))
            elif cell.portal:
                fl.append(Light(T.cell_feet(pos), resolve_color((170, 110, 255), None), 70, 0.5, fadein=0))
        for u in self.combat.alive():
            if "fire" in u.statuses:
                fl.append(Light(self.unit_pos(u), resolve_color((255, 140, 50), None), 70,
                                0.45 + 0.1 * math.sin(t * 17 + u.id), fadein=0))

    def uncam(self, p):
        """Точка экрана → мир (обратная камера: зум и тряска при касте)."""
        if not self.gl_camera:
            return p
        sc = self.vfx.screen
        (cx, cy), z, (ox, oy) = sc.center, sc.zoom, sc.offset
        return cx + (p[0] - ox - cx) / z, cy + (p[1] - oy - cy) / z

    def pick_unit(self, pos, ok=None, reach=30):
        """Юнит под курсором: попадание в фигурку (передние перекрывают задних), иначе ближайшая фигурка в пределах
        reach пикселей — не нужно искать клетку, на которую юнит уже перешёл. ok(u) — кого вообще можно выбрать."""
        x, y = self.uncam(pos)
        best = None
        for rect, u in reversed(self.sprite_rects):
            if not u.alive or (ok is not None and not ok(u)):
                continue
            if rect.collidepoint(x, y):
                return u
            dx = max(rect.left - x, 0, x - rect.right)
            dy = max(rect.top - y, 0, y - rect.bottom)
            d = (dx * dx + dy * dy) ** 0.5
            if d < reach and (best is None or d < best[0]):
                best = (d, u)
        return best[1] if best else None

    def unit_at_screen(self, pos):
        return self.pick_unit(pos, reach=0)

    # ---------- кадр ----------

    def draw(self, surf, scene):
        """Без OpenGL: мир, частицы упрощённо на CPU, интерфейс — всё в одну поверхность."""
        self.draw_world(surf, scene)
        if self._cpu_tex is None:
            self._cpu_tex = make_textures()
        self.vfx.draw_cpu(surf, self._cpu_tex, self._cpu_cache, props=self.props)
        self.draw_ui(surf, scene)

    def draw_layers(self, world, ui, scene, units=None):
        """С OpenGL: земля (плоская карта → плоскость, см. plane), юниты и интерфейс отдельно; эффекты под
        юнитами, над ними и свечение кладёт видеокарта между слоями."""
        self.gl_camera = True
        self.draw_ground(world, scene, warp=False)
        if units is None:
            self._draw_world(world, scene)
        else:
            units.fill((0, 0, 0, 0))
            self._draw_world(units, scene)
        self.draw_ui(ui, scene)

    def draw_world(self, surf, scene):
        self.draw_ground(surf, scene)
        self._draw_world(surf, scene)

    def lab_frame(self):
        """Для видеокарты: команды стилей эффектов (ui/fxlab) на этот кадр или None."""
        return self.pix.lab_frame()

    def glow_layer(self):
        """Для видеокарты: яркие пиксели пиксельных эффектов — источник свечения (или None)."""
        return self.pix.glow_layer()

    def plane(self):
        """Для видеокарты: плоская карта земли и цвет дымки вдали."""
        return self.flat, self.painter.fog(self.combat) if self.combat else (0.5, 0.5, 0.6)

    def draw_ground(self, surf, scene, warp=True):
        """Вся земля — на плоской карте self.flat. warp — сразу положить её на экран (без OpenGL)."""
        c = scene.combat
        flat = self.flat
        self.overlay.fill((0, 0, 0, 0))
        self._draw_ground(flat, c)
        if scene.phase == "deploy":
            self._draw_deploy_zone(scene)
        self._draw_objective_ground(c)
        self._draw_targeting(scene)
        self._draw_telegraphs(c)
        self._draw_intents(c)
        for f in self.fx:
            if f.kind == "tele":                   # метка навыка: заливка нарастает, край пульсирует, к удару — ярко
                r = FR(f.pos)
                k = f.k
                pygame.draw.rect(self.overlay, (*f.color, int(25 + 95 * k)), r)
                inset = int(r.w * 0.5 * (1 - k))
                pygame.draw.rect(self.overlay, (*f.color, int(120 + 120 * k)), r.inflate(-2 * inset, -2 * inset), 2)
                pygame.draw.rect(self.overlay, (*f.color, 200), r, 2)
            elif f.kind == "cell":
                pygame.draw.rect(self.overlay, (*f.color, int(120 * (1 - f.k))), FR(f.pos))
            elif f.kind == "warn":                 # событие поля: клетка мигает всё чаще
                pulse = 0.5 + 0.5 * math.sin(self.clock * (8 + 16 * f.k))
                r = FR(f.pos)
                pygame.draw.rect(self.overlay, (*f.color, int(40 + 110 * f.k * pulse)), r)
                pygame.draw.rect(self.overlay, (*f.color, 230), r.inflate(-int(30 * (1 - f.k)), -int(30 * (1 - f.k))), 3)
        self._draw_mechanics_ground(c)
        self._draw_guardian_zones(c)
        hook = getattr(scene, "ground_hook", None)      # свои подсветки на земле (карточный «Спуск», deck/ui.py)
        if hook:
            hook(self.overlay)
        hover = scene.hover_cell if not scene.dragging and not self.crisp else None
        if hover:                                  # мягкая сетка: клетка под курсором подсвечена на земле
            pygame.draw.rect(self.overlay, (255, 255, 255, 40), FR(hover))
            pygame.draw.rect(self.overlay, (255, 255, 255, 200), FR(hover), 3)
        flat.blit(self.overlay, (0, 0))
        self.overlay.fill((0, 0, 0, 0))
        self._draw_orders(scene)
        flat.blit(self.overlay, (0, 0))
        if warp:
            self.painter.warp(flat, surf, self.painter.fog(c))

    def _draw_mechanics_ground(self, c):
        """Механики героев на земле: зоны дозора, связь телохранителя, круг песни, бочки с фитилём."""
        for u in c.alive():
            if u.watch:
                w = u.watch
                k = w["left"] / max(w["total"], 0.01)
                pulse = 0.5 + 0.5 * math.sin(self.clock * 5)
                for p in self._cells_around(w["center"], w["radius"]):
                    r = FR(p)
                    pygame.draw.rect(self.overlay, (255, 190, 90, int(30 + 30 * pulse)), r)
                    pygame.draw.rect(self.overlay, (255, 200, 110, 200), r.inflate(-10, -10), 2)
                cx, cy = FR(w["center"]).center
                rad = int(20 + 6 * pulse)
                pygame.draw.circle(self.overlay, (255, 210, 120, 230), (cx, cy), rad, 3)
                pygame.draw.line(self.overlay, (255, 210, 120, 230), (cx - rad - 8, cy), (cx + rad + 8, cy), 2)
                pygame.draw.line(self.overlay, (255, 210, 120, 230), (cx, cy - rad - 8), (cx, cy + rad + 8), 2)
                pygame.draw.arc(self.overlay, (255, 240, 200, 255), (cx - rad - 5, cy - rad - 5, 2 * rad + 10,
                                                                    2 * rad + 10), 0, k * math.tau, 3)
                pygame.draw.line(self.overlay, (255, 200, 110, 90), self.flat_feet(u), (cx, cy), 2)
            if u.tethered_by is not None and u.tethered_by.alive and u.tethered_by.merged <= 0:
                b = u.tethered_by
                a, z = self.flat_feet(b), self.flat_feet(u)
                wave = []
                for i in range(13):            # нить чуть колышется
                    k = i / 12
                    wave.append((a[0] + (z[0] - a[0]) * k,
                                 a[1] + (z[1] - a[1]) * k + math.sin(self.clock * 4 + k * 9) * 6 * math.sin(k * math.pi)))
                pygame.draw.lines(self.overlay, (255, 170, 200, 210), False, wave, 3)
            if u.guarded_by is not None and u.guarded_by.alive:
                g = u.guarded_by
                near = cheb(g.cell, u.cell) <= 1
                col = (150, 200, 255, 220 if near else 90)
                pygame.draw.line(self.overlay, col, self.flat_feet(g), self.flat_feet(u), 4 if near else 2)
                pygame.draw.circle(self.overlay, col, [int(v) for v in self.flat_feet(u)], 22, 3)
            if u.song:
                s = u.song
                ph = s["t"] / s["every"]
                rad = int((s["radius"] + 0.5) * P.FLAT)
                fx, fy = [int(v) for v in self.flat_feet(u)]
                pygame.draw.circle(self.overlay, (255, 170, 220, 40), (fx, fy), rad)
                pygame.draw.circle(self.overlay, (255, 170, 220, 200), (fx, fy), rad, 3)
                pygame.draw.circle(self.overlay, (255, 210, 240, int(200 * (1 - ph))), (fx, fy), int(rad * ph), 3)
            if u.obj and u.fuse > 0:
                fx, fy = [int(v) for v in self.flat_feet(u)]
                blink = int(self.clock * 10) % 2
                pygame.draw.circle(self.overlay, (255, 80, 50, 160 if blink else 60), (fx, fy), 30, 4)

    def _draw_guardian_zones(self, c):
        """Конус Стража: цвет класса, мягкая заливка и пульсация при перехвате."""
        for g in c.heroes(PLAYER):
            if not g.alive or (g.passive or {}).get("core") != "guardian_zone":
                continue
            col = self.tint(g)["accent"]
            pulse = 0.5 + 0.5 * math.sin(self.clock * 3.0)
            for p in c.guardian_zone_cells(g):
                r = FR(p)
                pygame.draw.rect(self.overlay, (*col, int(18 + 12 * pulse)), r)
                pygame.draw.rect(self.overlay, (*col, int(110 + 55 * pulse)), r, 1)

    def _draw_weather(self, surf, c):
        w = getattr(c, "weather", None)
        if not w:
            return
        wd = c.data.weathers.get(w.get("id"), {})
        name = wd.get("name", w.get("id", "Погода"))
        col = tuple(wd.get("color", (190, 225, 255)))
        T.text(surf, f"{name}: {max(0.0, w.get('left', 0.0)):.1f} с", (T.GRID_X + 12, T.GRID_Y + 10),
               16, col, True, shadow=True)

    def _draw_objective_ground(self, c):
        """Круг удержания и клетки, откуда выйдет следующая волна (в передышку и на разведке)."""
        ob = c.objective
        if ob and ob["type"] == "hold":
            pulse = int(25 * math.sin(self.clock * 2.5))
            for p in ob["cells"]:
                r = FR(tuple(p))
                pygame.draw.rect(self.overlay, (255, 215, 90, 55 + pulse), r)
                pygame.draw.rect(self.overlay, (255, 225, 120, 200), r.inflate(-6, -6), 2)
        if c.intermission > 0 or c.time == 0:
            pulse = 0.5 + 0.5 * math.sin(self.clock * 6)
            for _, p in c.next_wave_preview():
                r = FR(p)
                pygame.draw.rect(self.overlay, (255, 90, 70, int(40 + 50 * pulse)), r)
                pygame.draw.rect(self.overlay, (255, 120, 90, 220), r.inflate(-10, -10), 2)

    def cam(self, p):
        """Точка мира → экран с учётом камеры (зум, тряска): надписи и полоски над юнитами едут вместе с миром.
        Без OpenGL камеры нет (zoom 1, тряска только у частиц) — точка не меняется."""
        if not self.gl_camera:
            return p
        sc = self.vfx.screen
        (cx, cy), z, (ox, oy) = sc.center, sc.zoom, sc.offset
        return cx + (p[0] - cx) * z + ox, cy + (p[1] - cy) * z + oy

    def _draw_meteor_warn(self, surf):
        """Метеорный дождь: тёмные края и оранжевая рамка, как предупреждение о падении."""
        if self._meteor_warn <= 0:
            return
        k = min(1.0, self._meteor_warn / 0.22)
        w, h = surf.get_size()
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        edge = max(8, int(min(w, h) * 0.16))
        for i in range(edge):
            a = int(120 * (1.0 - i / edge) * k)
            pygame.draw.rect(ov, (8, 4, 12, a), (i, i, w - 2 * i, h - 2 * i), 1)
        pygame.draw.rect(ov, (255, 126, 44, int(150 + 90 * k)), (3, 3, w - 6, h - 6), 3)
        for x, y, dx, dy in ((12, 12, 1, 1), (w - 12, 12, -1, 1), (12, h - 12, 1, -1), (w - 12, h - 12, -1, -1)):
            pygame.draw.line(ov, (255, 180, 80, 220), (x, y), (x + 38 * dx, y), 4)
            pygame.draw.line(ov, (255, 180, 80, 220), (x, y), (x, y + 38 * dy), 4)
        surf.blit(ov, (0, 0))

    def draw_ui(self, surf, scene):
        c = scene.combat
        self.info_close = None
        self._draw_meteor_warn(surf)
        self.icon_tips = []
        self._fc = self._forecast(scene)
        for u in c.units:
            if u.alive and u.merged <= 0 and not (scene.dragging and u is scene.picked):
                self._draw_hud(surf, u)
        if scene.phase == "deploy" and scene.picked and scene.dragging:
            img = self.sprite_of(scene.picked)
            surf.blit(img, (scene.mouse[0] - img.get_width() / 2, scene.mouse[1] - img.get_height() * 0.6))
        self._draw_fx(surf)
        self._draw_queue_marks(surf, scene)
        self._draw_box_select(surf, scene)
        if not scene.dragging:
            self._draw_hover(surf, scene)
        self._draw_top(surf, scene)
        self._draw_weather(surf, c)
        self._draw_objective(surf, scene)
        if self.banner:
            text, sub, left, col = self.banner
            k = min(1.0, left / 0.4)
            cx = T.GRID_X + T.GRID_W // 2
            T.text(surf, text, (cx, T.GRID_Y + 70), 44, T.mix(T.BG, col, k), True, center=True, shadow=True)
            if sub:
                T.text(surf, sub, (cx, T.GRID_Y + 110), 17, T.mix(T.BG, (230, 235, 245), k), center=True, shadow=True)
        if self.simple:
            self._draw_simple_panels(surf, scene)
        elif scene.phase == "deploy":
            self._draw_scouting(surf, scene)
        else:
            self._draw_right(surf, scene)
        self._draw_bottom(surf, scene)
        self._draw_enemy_info(surf, scene)
        self._draw_hero_info(surf, scene)
        if self.stats_open:
            u = scene.selected if scene.selected is not None and scene.selected.team == PLAYER else None
            u = u or next((h for h in c.heroes(PLAYER) if h.alive), None)
            if u is not None:
                self._draw_stats_panel(surf, scene, u)
        # Подсказка по наведению на портрет отключена: карточка героя открывается кликом.
        if getattr(scene, "route", None):
            cells, sec = scene.route_preview()
            if cells:
                T.text(surf, f"маршрут: {len(cells)} кл. · {sec:.1f} с", (scene.mouse[0] + 18, scene.mouse[1] + 14),
                       14, (170, 255, 190), True, shadow=True)
        if scene.toast:
            T.text(surf, scene.toast[0], (T.GRID_X + 440, BOTTOM_Y - 56), 18, (255, 200, 120), True, center=True,
                   shadow=True)
        if c.result:
            self._draw_result(surf, c.result, scene)

    def objective_text(self, c):
        """Цель боя одной строкой и доля выполнения 0..1 (или None)."""
        ob = c.objective
        if not ob:
            return "Цель: победить всех врагов", None
        if ob["type"] == "hold":
            return f"Удержать: {ob.get('name', 'точку')} — {c.hold:.0f}/{ob['time']:g} с", c.hold / ob["time"]
        if ob["type"] == "destroy":
            src = [u for u in c.units if u.obj and u.obj.get("source")]
            left = sum(1 for u in src if u.alive)
            return f"Разрушить источники: осталось {left} из {len(src)}, затем добить врагов", \
                (len(src) - left) / max(1, len(src))
        g = c.guards()
        hp = sum(max(0, u.hp) for u in g)
        mx = sum(u.max_hp for u in g) or 1
        return f"{ob.get('name', 'Защитить')} — {hp}/{mx}", hp / mx

    def _draw_objective(self, surf, scene):
        """Плашка под заголовком: цель, волна, передышка."""
        c = scene.combat
        text, frac = self.objective_text(c)
        x, y = T.GRID_X, 48
        T.text(surf, text, (x, y), 15, (255, 225, 140), True, shadow=True)
        if frac is not None:
            w = 220
            bx = x + T.font(15, True).size(text)[0] + 12
            pygame.draw.rect(surf, (20, 20, 24), (bx, y + 4, w, 10), border_radius=4)
            pygame.draw.rect(surf, (255, 205, 90), (bx, y + 4, int(w * max(0.0, min(1.0, frac))), 10), border_radius=4)
        if c.wave_total > 1:
            s = f"Волна {c.wave}/{c.wave_total}"
            if c.intermission > 0:
                s += f" · передышка {c.intermission:.1f} с (Enter — вызвать сразу)"
            elif c.waves and scene.phase != "deploy":
                s += f" · следующая через {max(0.0, c.wave_timeout - c.wave_clock):.0f} с, если не отбить раньше"
            T.text(surf, s, (x + T.GRID_W - 8 - T.font(15, True).size(s)[0], y), 15,
                   (150, 210, 255) if c.intermission > 0 else T.TEXT_DIM, True, shadow=True)

    def _draw_ground(self, surf, c):
        """Плоская карта: земля главы (ui/ground.py), следы, рябь воды, клетки-опасности."""
        cfg = self.data.config
        surf.blit(self.painter.base(c), (0, 0))
        if self.marks.count:
            alpha = int(255 * self.vfx.screen.fx_alpha())   # следы навыков на паузе тоже не мешают читать бой
            if alpha < 255:
                self.marks.surf.set_alpha(alpha)
            surf.blit(self.marks.surf, (0, 0))
            if alpha < 255:
                self.marks.surf.set_alpha(255)
        for pos, cell in c.grid.cells.items():
            if cell.base_terrain and cell.terrain == "ice_floor":   # каток — слоем поверх (вода и лава — в карте)
                r = FR(pos)
                surf.blit(self.painter.water_layer(c, cell.terrain), r, r)
            if cell.terrain != "water" and not cell.hazard:
                continue
            r = FR(pos)
            if cell.terrain == "water":
                base = tuple(cfg["terrain"]["water"]["color"])
                for i in range(3):
                    y = r.y + 14 + i * 18 + math.sin(self.clock * 2 + pos[0] + i) * 3
                    x0 = r.x + 8 + int(6 * math.sin(self.clock * 0.7 + pos[1] * 2 + i))
                    pygame.draw.line(surf, T.mix(base, (255, 255, 255), 0.22), (x0, y), (x0 + 26, y), 2)
            if cell.hazard:
                h = cfg["hazards"][cell.hazard]
                if h.get("hidden"):                  # капкан ловчего: виден только своим
                    if cell.hazard_team == PLAYER:
                        trap_img = {"snare": "trap_snare", "bear_trap": "trap_bear",
                                    "net": "trap_net", "wolf_pit": "trap_bear"}.get(cell.hazard, "trap_open")
                        img = self.props.get(trap_img)
                        if img is not None:
                            k = 2 if trap_img != "trap_open" else 3
                            img = pygame.transform.scale(img, (img.get_width() * k, img.get_height() * k))
                            surf.blit(img, img.get_rect(center=r.center))
                        pygame.draw.circle(surf, (200, 190, 150), r.center, 26, 2)
                    continue
                if cell.hazard == "mine":            # мина: маленький диск с огоньком, а не заливка клетки
                    cx, cy = r.centerx, r.centery
                    pygame.draw.circle(surf, (60, 60, 66), (cx, cy), 10)
                    pygame.draw.circle(surf, (110, 110, 120), (cx, cy), 10, 2)
                    blink = 150 + int(100 * (0.5 + 0.5 * math.sin(self.clock * 6)))
                    pygame.draw.circle(surf, (blink, 50, 40), (cx, cy - 1), 2)
                    continue
                alpha = {"fire": 90, "poison": 70, "oil": 85, "briar": 100, "cracks": 80,
                         "reeds": 105}.get(cell.hazard, 130)
                if not (cell.hazard in ("fire", "ice", "poison", "oil", "fog") and self.pix.on):   # поверхности — ui/pixfire.py
                    pygame.draw.rect(self.overlay, (*h["color"], alpha), r)
                if cell.hazard == "cracks":           # трещины: тёмные ломаные разломы по клетке
                    self._draw_cracks(surf, r, pos)
                if cell.hazard == "briar":           # терновник: колючие штрихи
                    for i in range(5):
                        hx = r.x + 12 + (pos[0] * 31 + i * 17) % (r.w - 24)
                        hy = r.y + 16 + (pos[1] * 23 + i * 13) % (r.h - 26)
                        pygame.draw.line(surf, (40, 70, 30), (hx, hy + 8), (hx + 4, hy), 2)
                        pygame.draw.line(surf, (40, 70, 30), (hx + 4, hy), (hx + 8, hy + 7), 2)
                if cell.hazard == "reeds":           # камыши: вертикальные стебли с метёлками
                    for i in range(7):
                        hx = r.x + 10 + (pos[0] * 29 + i * 13) % (r.w - 20)
                        hy = r.y + 26 + (pos[1] * 17 + i * 9) % (r.h - 34)
                        tall = 16 + (i + pos[0] + pos[1]) % 12
                        green = (70 + (i * 11) % 40, 135 + (i * 7) % 35, 58)
                        pygame.draw.line(surf, (35, 76, 36), (hx, hy + 4), (hx, hy - tall + 4), 2)
                        pygame.draw.line(surf, green, (hx, hy - tall), (hx + 4, hy - tall - 6), 2)
                        pygame.draw.line(surf, green, (hx, hy - tall - 2), (hx - 4, hy - tall - 7), 2)
                if cell.hazard in ("ice", "ice_cataclysm") and not self.pix.on:
                    pygame.draw.line(surf, (235, 250, 255), (r.x + 12, r.y + 16), (r.centerx, r.centery), 2)
                    pygame.draw.line(surf, (235, 250, 255), (r.centerx, r.centery), (r.right - 16, r.y + 24), 2)
                    pygame.draw.line(surf, (235, 250, 255), (r.centerx, r.centery), (r.x + 30, r.bottom - 10), 2)
                if cell.hazard_time != PERMANENT:
                    T.text(surf, f"{cell.hazard_time:.0f}", (r.right - 14, r.y + 4), 12, (255, 255, 255))
        self.pix.ground(surf, c)                     # пиксельные поверхности и следы — поверх рельефа
        for b in c.corpses:                          # трупы — ресурс некроманта: кости на земле, бледнеют
            r = FR(b["cell"])
            a = int(220 * min(1.0, b["left"] / 4))
            img = self._corpse_img(b["cell"])
            if img is not None:                      # нарисованный лежащий скелет (assets/sprites/corpse_N.png)
                img.set_alpha(a)
                self.overlay.blit(img, img.get_rect(center=r.center))
                continue
            for i in range(3):
                h = (b["cell"][0] * 31 + b["cell"][1] * 17 + i * 13) % 97
                x0, y0 = r.x + 14 + h % 30, r.y + 20 + (h // 7) % 24
                pygame.draw.line(self.overlay, (225, 215, 195, a), (x0, y0), (x0 + 16, y0 + 6 - i * 4), 4)
            pygame.draw.circle(self.overlay, (230, 222, 205, a), (r.centerx + 4, r.centery - 6), 7)
            pygame.draw.circle(self.overlay, (40, 30, 40, a), (r.centerx + 2, r.centery - 7), 2)
            pygame.draw.circle(self.overlay, (40, 30, 40, a), (r.centerx + 6, r.centery - 7), 2)
        surf.blit(self.overlay, (0, 0))
        self.overlay.fill((0, 0, 0, 0))

    def _draw_world(self, surf, scene):
        """Укрытия, деревья, декор вокруг доски и юниты в порядке глубины: кто ближе к камере — рисуется позже.
        Всё стоящее — билборды: стоят вертикально на своей точке земли, масштаб — по глубине."""
        c = scene.combat
        items = []
        self.unit_blits = []
        self._prepare_props(scene)
        life = getattr(self, "life", None)               # живое поле (ui/field_life.py) — только где включено
        if self.gl_camera:                               # укрытия вокруг доски уже в world, трава — под фигурками
            if life is not None:
                layer = life.field_layer(surf.get_size())
                if layer is not None:
                    surf.blit(layer, (0, 0))
            for y, img, pos, on_board in self._props_proj:
                if on_board:
                    items.append((y, 0, "prop_img", (img, pos)))
        else:
            for y, img, pos, _on_board in self._props_proj:
                items.append((y, 0, "prop_img", (img, pos)))
        for u in c.units:
            if (scene.dragging and u is scene.picked) or u.id in self.gone or (u.obj and not u.alive) \
                    or u.merged > 0:
                continue
            if u.hidden and scene.phase == "deploy":
                continue
            fy = self.feet_pos(u)[1]
            items.append((fy - (40 if u.id in self.fallen else 0), 1, "unit", u))
        self.pix.begin_frame(self.gl_camera)
        if self.gl_camera:
            fresh = self.depth_surf is None or self.depth_surf.get_size() != surf.get_size()
            if fresh:
                self.depth_surf = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
                self._depth_props = None
                self._depth_marks = []
            else:                                       # стереть только силуэты прошлого кадра, укрытия оставить
                box = None
                for x, y, w, h in self._depth_marks:
                    self.depth_surf.fill((0, 0, 0, 0), (x, y, w, h))
                    r = pygame.Rect(x, y, w, h)
                    box = r if box is None else box.union(r)
                self._depth_marks = []
                if box is not None and self._depth_props is not None:
                    self.depth_surf.blit(self._depth_props, box.topleft, area=box)
            if fresh:
                self._blit_prop_depth(surf.get_size())
        items += self.pix.world_items(c)
        battle = getattr(scene, "b", None)
        opposition = getattr(battle, "opposition", None)
        if opposition is not None:
            from ui import grove_field_fx
            items += grove_field_fx.world_items(self, battle, opposition)
        if self.elf_particles is not None and self.elf_particles.prepare():
            for y, part in self.elf_particles.buckets():
                items.append((y, 2, "pix", (self.elf_particles.draw, (None, part))))
        self.ghosts = [g for g in self.ghosts if self.clock - g[3] < g[4]]
        items += [(g[2] - 0.5, 0, "ghost", g) for g in self.ghosts]
        if life is not None:
            items += life.world_items(self)
        items.sort(key=lambda it: (it[0], it[1]))
        ground_hud = getattr(scene, "draw_ground_hud", None)
        readability = callable(ground_hud)                 # «Спуск»/Роща; экспедиция и сюжет — без слоя
        if readability:
            self._prepare_occlusion(scene, items)
            ground_hud(surf)
        else:
            self._fade_ids = set()
            self._sil_plan = []
            self.world_overlays = []
        self.sprite_rects = []
        self._drawn_units = {}
        for _, _, kind, obj in items:
            if kind == "pix":
                obj[0](surf, *obj[1])
            elif kind == "plant":                     # трава: кадры и позиция посчитаны заранее
                frames, x, y, ph, base, w = obj
                s = math.sin(life.t * 1.6 + ph) * 0.4 + w * base
                im = frames[max(0, min(len(frames) - 1, round((s + 1) / 2 * (len(frames) - 1))))]
                surf.blit(im, (round(x - im.get_width() / 2), round(y - im.get_height() + 1)))
            elif kind == "ghost":
                obj[0].set_alpha(int(150 * (1 - (self.clock - obj[3]) / obj[4])))
                surf.blit(obj[0], obj[1])
            elif kind == "prop_img":
                surf.blit(obj[0], obj[1])
            elif obj.id in self.fallen:
                self._draw_downed(surf, obj)
            else:      # живой — или только что павший, чья смерть ещё «в полёте» снаряда
                selected = obj is scene.selected or obj in getattr(scene, "selected_units", ())
                self._draw_unit(surf, obj, selected, scene)
        if life is not None:
            life.draw_air(surf, self)
        if readability:
            self._draw_occlusion_overlays(surf)

    # ---------- читаемость при скоплении: фейд перекрывающих и силуэты скрытых ----------

    def _approx_rect(self, u):
        fx, fy = self.feet_pos(u)
        img = self.scaled(self.sprite_of(u), self.depth(u))
        w, h = img.get_size()
        return pygame.Rect(round(fx - w / 2), round(fy - h + 4), w, h)

    @staticmethod
    def _rect_covered(rect, occluders):
        if not occluders or rect.w <= 0 or rect.h <= 0:
            return 0.0
        hit = total = 0
        for ix in range(5):
            x = rect.left + rect.w * (ix + 0.5) / 5
            for iy in range(5):
                y = rect.top + rect.h * (iy + 0.5) / 5
                total += 1
                if any(r.collidepoint(x, y) for r in occluders):
                    hit += 1
        return hit / max(1, total)

    def _prepare_occlusion(self, scene, items):
        ordered = []
        for _, _, kind, obj in items:
            if kind != "unit" or obj.id in self.fallen or not getattr(obj, "alive", False):
                continue
            ordered.append((obj, self._approx_rect(obj)))
        active, selected = set(), set()
        if scene is not None:
            if getattr(scene, "selected", None) is not None:
                selected.add(scene.selected)
            selected.update(u for u in (getattr(scene, "selected_units", ()) or ()) if u is not None)
            active |= selected
            method = getattr(scene, "active_units", None)
            if callable(method):
                try:
                    active |= set(method())
                except Exception:
                    pass
        hover = None
        mouse = getattr(scene, "mouse", None)
        hand = getattr(scene, "hand_area", None)
        if mouse is not None and (hand is None or mouse[1] < hand.y):
            for u, rect in reversed(ordered):
                if rect.collidepoint(mouse):
                    hover = u
                    break
        if hover is not None:
            active.add(hover)
        rect_by_id = {u.id: rect for u, rect in ordered}
        active_ids = {u.id for u in active if hasattr(u, "id") and u.id in rect_by_id}
        selected_ids = {u.id for u in selected if hasattr(u, "id") and u.id in rect_by_id}
        primary_ids = active_ids - selected_ids
        fade = set()
        for i, (a, ar) in enumerate(ordered):
            if a.id not in active_ids or a.obj:
                continue
            area = max(1, ar.w * ar.h)
            threshold = 0.10 if a.id in primary_ids else 0.42
            for f, fr in ordered[i + 1:]:
                if f is a or not fr.colliderect(ar) or f.id in primary_ids:
                    continue
                clip = ar.clip(fr)
                if clip.w * clip.h / area >= threshold:
                    fade.add(f.id)
        if hover is not None and hover is not getattr(scene, "selected", None):
            hr = rect_by_id.get(hover.id)
            if hr is not None:
                for b, br in ordered:
                    if b is hover or b.obj or not getattr(b, "alive", False) or not hr.colliderect(br):
                        continue
                    clip = hr.clip(br)
                    if clip.w * clip.h / max(1, br.w * br.h) >= 0.30:
                        fade.add(hover.id)
                        break
        plan = []
        for i, (b, br) in enumerate(ordered):
            if b.obj or not getattr(b, "alive", False) or b.id in fade:
                continue
            occ = [fr for _, fr in ordered[i + 1:] if fr.colliderect(br)]
            if not occ:
                continue
            coverage = self._rect_covered(br, occ)
            if b.id in active_ids:
                if coverage >= 0.25:
                    plan.append((b, True))
            elif coverage >= 0.58:
                plan.append((b, False))
        self._fade_ids = fade
        self._sil_plan = plan

    def _silhouette(self, img, color, alpha, active, bar_ratio=None, bar_color=None):
        bucket = None if bar_ratio is None else max(0, min(20, int(round(bar_ratio * 20))))
        key = (id(img), color, alpha, active, bucket, bar_color)
        hit = self._silhouettes.get(key)
        if hit is not None and hit[0] is img:
            return hit[1]
        if len(self._silhouettes) > 128:
            self._silhouettes.clear()
        w, h = img.get_size()
        extra_h = 11 if bucket is not None else 0
        out = pygame.Surface((w + 4, h + 4 + extra_h), pygame.SRCALPHA)
        mask = pygame.mask.from_surface(img, 40)
        body = mask.to_surface(setcolor=(*color, alpha), unsetcolor=(0, 0, 0, 0))
        out.blit(body, (2, 2))
        try:
            pts = mask.outline(2)
        except Exception:
            pts = []
        if len(pts) > 2:
            bright = (min(255, color[0] + 80), min(255, color[1] + 80), min(255, color[2] + 80),
                      255 if active else 190)
            pygame.draw.lines(out, bright, True, [(x + 2, y + 2) for x, y in pts], 2)
        if bucket is not None and bar_color is not None:
            bw = max(20, min(44, w - 6))
            bx, by = 2 + (w - bw) // 2, h + 5
            pygame.draw.rect(out, (14, 11, 9), (bx - 1, by - 1, bw + 2, 5), border_radius=2)
            fw = max(1, round(bw * bucket / 20))
            if bucket:
                pygame.draw.rect(out, bar_color, (bx, by, fw, 3), border_radius=2)
        self._silhouettes[key] = (img, out)
        return out

    def _draw_occlusion_overlays(self, surf):
        overlays = []
        # сначала неактивные скрытые, затем активные — их контур всегда сверху
        for u, active in sorted(self._sil_plan, key=lambda item: 1 if item[1] else 0):
            hit = self._drawn_units.get(u.id)
            if hit is None:
                continue
            img, rect = hit
            if img.get_width() < 2 or img.get_height() < 2:
                continue
            color = (125, 200, 255) if u.team == PLAYER else (255, 105, 85)
            ratio = max(0.0, min(1.0, u.hp / max(1, u.max_hp)))
            bar_col = (105, 190, 255) if u.team != ENEMY else T.mix((235, 70, 55), (130, 215, 90), ratio)
            sil = self._silhouette(img, color, 42 if active else 48, active,
                                   None if active else ratio, None if active else bar_col)
            overlays.append((sil, (rect.x - 2, rect.y - 2)))
        self.world_overlays = overlays
        for img, pos in overlays:
            surf.blit(img, pos)

    def _prop_image(self, kind, col, gy, flip):
        """Картинка укрытия с дымкой по глубине; собирается один раз на вид."""
        fog = int(max(0.0, min(0.85, (-gy - 0.5) / 9.0)) * 10)
        key = (kind, col, fog, flip)
        img = self._prop_imgs.get(key)
        if img is None:
            img = prop_image(kind, col, self.painter.style(self.combat))
            if flip:                                   # часть декора отзеркалена — лес не из клонов
                img = pygame.transform.flip(img, True, False)
            if fog:
                f = fog / 10
                fc = self.painter.fog(self.combat)
                img.fill((int(255 * (1 - f)),) * 3, special_flags=pygame.BLEND_RGB_MULT)
                img.fill(tuple(int(255 * c * f) for c in fc), special_flags=pygame.BLEND_RGB_ADD)
            self._prop_imgs[key] = img
        return img

    def _prepare_props(self, scene):
        """Экранные позиции укрытий — один раз на бой: их не надо проецировать и масштабировать каждый кадр."""
        c = scene.combat
        hz = self.height_at
        key = (P.view_key(), id(c), self.painter.style(c), hz is not None)
        if key == self._props_key:
            return
        self._props_key = key
        out = []
        grid = getattr(c, "grid", None)
        for gx, gy, kind, col, vk, flip in self.painter.props(c):
            x, y, k = P.project(gx, gy, hz(gx, gy) if hz else 0.0)
            if -120 < x < getattr(scene, "W", T.SCREEN_W) + 120 and -40 < y < T.SCREEN_H + 200:
                img = self.scaled(self._prop_image(kind, col, gy, flip), k * vk)
                on_board = grid is not None and 0 <= gx < grid.w and 0 <= gy < grid.h
                out.append((y, img, (x - img.get_width() / 2, y - img.get_height() + 4), on_board))
        out.sort(key=lambda it: it[0])
        self._props_proj = out
        self._depth_props = None
        self._decor_layer = None

    def _decor_surface(self, size):
        """Укрытия вокруг доски одним статичным слоем: их не рисуем по одному каждый кадр."""
        if self._decor_layer is None or self._decor_size != size:
            layer = pygame.Surface(size, pygame.SRCALPHA)
            for y, img, pos, on_board in self._props_proj:
                if not on_board:
                    layer.blit(img, pos)
            self._decor_layer, self._decor_size = layer, size
        return self._decor_layer

    def _blit_prop_depth(self, size):
        """Силуэты укрытий в карту глубины — готовым слоем, а не 70 масками каждый кадр."""
        if self._depth_props is None or self._depth_props_key != size:
            layer = pygame.Surface(size, pygame.SRCALPHA)
            for y, img, pos, _on_board in self._props_proj:
                stamp = self._depth_stamp(img, y)
                if stamp is not None:
                    layer.blit(stamp, (int(pos[0]), int(pos[1])))
            self._depth_props, self._depth_props_key = layer, size
        self.depth_surf.blit(self._depth_props, (0, 0))

    def _depth_stamp(self, img, ground_y):
        v = max(0, min(65535, int(ground_y * 16)))
        key = (id(img), img.get_size(), v)
        hit = self._depth_cache.get(key)
        if hit is None or hit[0] is not img:
            mask = pygame.mask.from_surface(img, 100)
            hit = (img, mask.to_surface(setcolor=(v >> 8, v & 255, 0, 255), unsetcolor=None))
            if len(self._depth_cache) > 512:
                self._depth_cache.clear()
            self._depth_cache[key] = hit
        return hit[1]

    def _mark_depth(self, img, pos, ground_y):
        """Силуэт фигурки в карту глубины: цвет — экранная y её ног (ближе к камере — больше). По ней видеокарта
        прячет частицы, которые стоят дальше фигурки, — огонь горит то перед героем, то за ним."""
        if self.depth_surf is None or not self.gl_camera:
            return
        stamp = self._depth_stamp(img, ground_y)
        x, y = int(pos[0]), int(pos[1])
        self.depth_surf.blit(stamp, (x, y))
        self._depth_marks.append((x, y, stamp.get_width(), stamp.get_height()))

    def _draw_cracks(self, surf, r, pos):
        """Трещины на клетке: несколько ломаных лучей с расщелинами и светлой кромкой."""
        cx, cy = r.center
        base = (pos[0] * 0.73 + pos[1] * 1.17) % math.tau
        for i in range(5):
            a = base + i * 1.256 + 0.35 * math.sin(pos[0] * 2.1 + pos[1] * 1.3 + i)
            x, y = cx, cy
            for j in range(3):
                a += 0.34 * math.sin(pos[0] * 3.1 + pos[1] * 2.7 + i * 2 + j)
                step = r.w * (0.09 + 0.035 * (i % 3))
                nx = x + math.cos(a) * step
                ny = y + math.sin(a) * step * 0.72
                pygame.draw.line(surf, (22, 16, 12), (x, y), (nx, ny), 4 if j == 0 else 2)
                if j == 0:
                    pygame.draw.line(surf, (112, 92, 70), (x + 1, y + 1), (nx + 1, ny + 1), 1)
                x, y = nx, ny

    def gpu_particles(self):
        """Для видеокарты: (частицы, карта глубины фигурок) или None."""
        rows = self.pix.gpu_particles() if self.gl_camera else None
        return (rows, self.depth_surf) if rows is not None else None

    def _draw_deploy_zone(self, scene):
        pulse = int(20 * math.sin(self.clock * 3))
        for pos in scene.combat.deploy_cells():
            r = FR(pos)
            pygame.draw.rect(self.overlay, (90, 230, 120, 45 + pulse), r)
            pygame.draw.rect(self.overlay, (120, 255, 140, 140), r.inflate(-4, -4), 2)

    def _draw_targeting(self, scene):
        if not scene.targeting or not scene.selected:
            return
        sk = scene.selected.skill_defs[scene.targeting]
        u = scene.selected
        for pos in scene.combat.grid.cells:
            if cheb(pos, u.cell) <= sk["range"]:
                pygame.draw.rect(self.overlay, (255, 230, 120, 38), FR(pos))
        hover = scene.hover_cell
        if hover:
            path, near = self._skill_shape(u, sk, hover)
            for p in near:
                pygame.draw.rect(self.overlay, (255, 220, 80, 45), FR(p))
            for p in path:
                pygame.draw.rect(self.overlay, (255, 220, 80, 90), FR(p))
            if len(path) > 1:                         # путь по прямой — линией от героя до конца
                pts = [self.flat_feet(u)] + [P.ground_to_flat(*P.cell_ground(p)) for p in path]
                pygame.draw.lines(self.overlay, (255, 235, 140, 210), False, pts, 3)

    def _skill_shape(self, u, sk, center):
        """Клетки навыка: (путь/зона, клетки рядом слабее). По прямой летят шар, дорожка, линии — путь до конца
        дальности навыка от героя через точку; остальное — круг радиуса навыка."""
        from sim import kit
        for e in sk.get("effects", []):
            if e["type"] in ("ball", "trail", "line"):
                path = [p for p in kit.line_cells(u.cell, tuple(center), e.get("length", 5))
                        if self.grid.in_bounds(p)]
                near = []
                if e.get("radius"):
                    near = sorted({q for p in path for q in self._cells_around(p, e["radius"])} - set(path))
                return path, near
        return list(self._cells_around(center, sk.get("radius", 0))), []

    def _draw_telegraphs(self, c):
        for u in c.alive():
            if not u.cast:
                continue
            sk = u.skill_defs[u.cast["skill"]]
            tgt = u.cast["target"]
            center = tgt.cell if hasattr(tgt, "cell") else tgt
            if sk["target"] == "self":
                center = u.cell
            col = (255, 70, 60) if u.team != PLAYER else (90, 170, 255)
            k = 1 - u.cast["left"] / u.cast["total"]
            path, near = self._skill_shape(u, sk, center)
            for p in path + near:
                r = FR(p)
                pygame.draw.rect(self.overlay, (*col, 50 + int(70 * k)), r)
                pygame.draw.rect(self.overlay, (*col, 220), r.inflate(-int(60 * (1 - k)), -int(50 * (1 - k))), 2)

    def _draw_intents(self, c):
        """Бой раундами: что задумали враги в этом раунде — кого бьют (пунктир), куда ударит навык (зона), на кого
        навык (линия с кольцом). Зона щита/усиления — синим контуром."""
        R = getattr(c, "rounds", None)
        if not R:
            return
        pulse = 0.5 + 0.5 * math.sin(self.clock * 5)
        for u in c.alive():
            it = u.intent if u.team != PLAYER else None
            if not it or u.obj:
                continue
            a = self.flat_feet(u)
            t = it.get("attack")
            if t is not None and t.alive:
                self._dashed(self.overlay, (255, 110, 90, 120), a, self.flat_feet(t), 10)
            if not it.get("skill") or it.get("done"):
                continue
            hostile = it.get("hostile", True)
            col = (255, 70, 50) if hostile else (110, 170, 255)
            for p in it.get("zone") or []:
                r = FR(p)
                if hostile:
                    pygame.draw.rect(self.overlay, (*col, int(45 + 40 * pulse)), r)
                pygame.draw.rect(self.overlay, (*col, 230), r.inflate(-6, -6), 3)
            tgt = it.get("target")
            if hasattr(tgt, "cell") and tgt is not u and not it.get("zone"):
                lc = (255, 150, 60) if hostile else (120, 230, 140)
                b = self.flat_feet(tgt)
                pygame.draw.line(self.overlay, (*lc, 210), a, b, 4)
                pygame.draw.circle(self.overlay, (*lc, 230), b, 20, 4)

    def _draw_route(self, start, cells, col, alpha, show_cost=True):
        """Маршрут по клеткам на земле: линия по центрам, точка на каждой клетке, медленные клетки — крупнее."""
        pts = [start] + [P.ground_to_flat(*P.cell_ground(p)) for p in cells]
        pygame.draw.lines(self.overlay, (*col, alpha), False, pts, 4)
        for p, xy in zip(cells, pts[1:]):
            k = MV.step_cost(self.combat, self._route_unit, p) if show_cost and self._route_unit else 1.0
            r = 7 if k <= 1.01 else 11
            pygame.draw.circle(self.overlay, (*(col if k <= 1.01 else (255, 170, 90)), alpha), xy, r)
        pygame.draw.circle(self.overlay, (*col, alpha), pts[-1], 18, 4)

    def _dashed(self, surf, col, a, b, dash=12):
        d = math.dist(a, b)
        n = max(1, int(d / dash))
        for k in range(0, n, 2):
            p1 = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
            p2 = (a[0] + (b[0] - a[0]) * min(n, k + 1) / n, a[1] + (b[1] - a[1]) * min(n, k + 1) / n)
            pygame.draw.line(surf, col, p1, p2, 3)

    def _draw_orders(self, scene):
        draft, _ = scene.route_preview() if hasattr(scene, "route_preview") else (None, 0)
        if draft and scene.selected:
            self._route_unit = scene.selected
            self._draw_route(self.flat_feet(scene.selected), draft, (150, 255, 170), 220)
        for u in scene.combat.alive(PLAYER):
            o = u.order
            if not o:
                continue
            a = self.flat_feet(u)
            alpha = 200 if u is scene.selected else 90
            if o["type"] == "path":
                self._route_unit = u
                self._draw_route(a, o["cells"], T.TEAM_PLAYER, alpha)
            elif o["type"] == "move":
                b = P.ground_to_flat(*P.cell_ground(o["cell"]))
                pygame.draw.line(self.overlay, (*T.TEAM_PLAYER, alpha), a, b, 3)
                pygame.draw.circle(self.overlay, (*T.TEAM_PLAYER, alpha), b, 14, 3)
            elif o["type"] == "attack":
                pygame.draw.line(self.overlay, (*T.TEAM_ENEMY, alpha), a, self.flat_feet(o["target"]), 3)
            elif o["type"] == "skill":
                tgt = o["target"]
                b = self.flat_feet(tgt) if hasattr(tgt, "cell") else P.ground_to_flat(*P.cell_ground(tgt))
                pygame.draw.line(self.overlay, (*T.SELECT, alpha), a, b, 3)
                pygame.draw.circle(self.overlay, (*T.SELECT, alpha), b, 16, 3)
            prev = None
            for q in u.queue:                         # очередь (Shift) — пунктир от точки к точке
                tgt = q.get("cell") or q.get("target")
                b = self.flat_feet(tgt) if hasattr(tgt, "cell") else P.ground_to_flat(*P.cell_ground(tuple(tgt)))
                if prev is None:
                    o_t = o.get("cell") or o.get("target") or (o.get("cells") or [u.cell])[-1]
                    prev = self.flat_feet(o_t) if hasattr(o_t, "cell") else P.ground_to_flat(*P.cell_ground(tuple(o_t)))
                col = {"move": T.TEAM_PLAYER, "attack": T.TEAM_ENEMY}.get(q["type"], T.AMBER)
                self._dashed(self.overlay, (*col, alpha), prev, b)
                pygame.draw.circle(self.overlay, (*col, alpha), b, 12, 3)
                prev = b

    def _draw_downed(self, surf, u):
        """Павший лежит на земле, потемневший."""
        key = (u.id, u.proto_id)
        img = self._dim.get(key)
        if img is None:
            img = pygame.transform.rotate(self.sprite_of(u), 90 if self.anim(u).facing > 0 else -90)
            img = img.copy()
            img.fill((110, 110, 120), special_flags=pygame.BLEND_RGB_MULT)
            self._dim[key] = img
            if len(self._dim) > 128:
                self._dim.pop(next(iter(self._dim)))
        x, y = T.cell_feet(u.cell)
        img = self.scaled(img, self.depth(u))
        pos = (x - img.get_width() / 2, y - img.get_height() + 6)
        surf.blit(img, pos)
        self._mark_depth(img, pos, y - 40)

    def _draw_object(self, surf, u, scene):
        """Объект поля стоит неподвижно, вздрагивает от удара; источник — красное кольцо, охраняемый — синее."""
        rect = self.pix.draw_object(surf, u)      # ледяная стена — обрыв ледника (ui/pix_battle.py + ui/pixmesh.py)
        if rect is not None:
            self.sprite_rects.append((rect, u))
            return
        fx, fy = self.feet_pos(u)
        a = self.anim(u)
        img = self.scaled(self.sprite_of(u, False, a.hit > HIT_T * 0.4), self.depth(u))
        w, h = img.get_size()
        dx = math.sin(self.clock * 90) * 2 if a.hit > 0 else 0
        if u.fuse > 0:                                # фитиль горит — бочка дрожит
            dx += math.sin(self.clock * 40) * 1.5
        lift = math.sin(math.pi * (1 - a.toss / TOSS_T)) * 60 if a.toss > 0 else 0
        shadow = pygame.Rect(0, 0, int(w * 0.55), max(8, int(w * 0.18)))
        shadow.center = (fx, fy)
        if not self.crisp:
            pygame.draw.ellipse(surf, T.mix(T.BG, (0, 0, 0), 0.5), shadow)
        if u.team == PLAYER:
            pygame.draw.ellipse(surf, T.TEAM_PLAYER, shadow.inflate(8, 4), 2)
        elif u.obj.get("source"):
            pygame.draw.ellipse(surf, T.TEAM_ENEMY, shadow.inflate(8, 4), 2)
        rect = pygame.Rect(fx - w / 2 + dx, fy - h + 4 - lift, w, h)
        draw_img = img
        if u.id in getattr(self, "_fade_ids", ()):
            draw_img = img.copy()
            draw_img.set_alpha(80)
        surf.blit(draw_img, rect)
        self._mark_depth(img, rect.topleft, fy)
        if u.fuse > 0 and int(self.clock * 12) % 2:
            pygame.draw.circle(surf, (255, 220, 120), (rect.centerx + 4, rect.top + 4), 4)
        sel = scene.selected
        if sel is not None and sel.order and sel.order.get("target") is u:     # выбранный герой бьёт по нему
            pygame.draw.ellipse(surf, T.TEAM_ENEMY, shadow.inflate(14, 6), 2)
        self.sprite_rects.append((rect, u))

    def _draw_unit(self, surf, u, selected, scene):
        if u.obj:
            self._draw_object(surf, u, scene)
            return
        fx, fy = self.feet_pos(u)
        a = self.anim(u)
        dk = self.depth(u)
        flip, flash = a.facing < 0, a.hit > HIT_T * 0.4
        img = self.scaled(self.sprite_of(u, flip, flash), dk)
        w0, h0 = img.get_size()
        hd = (self.crisp and hasattr(surf, "native") and getattr(u, "art_sprite", None) == "elf"
              and sprite_resolution() >= 128)
        if hd:
            img = self.sprite_of(u, flip, flash, full_resolution=True)
        if "stealth" in u.buffs:                     # в тени — едва видно (свой отряд видит силуэт)
            img = img.copy()
            img.set_alpha(80 + int(30 * math.sin(self.clock * 5)))
        if u.proto.get("mirror"):                    # отражение: полупрозрачное, плывёт, как в воде
            img = self._water(img, u.id)
        # дыхание, сжатие от удара, подскок при шаге, выпад к цели, дрожь
        ph = self.clock * 2.4 + u.id * 1.7
        sx, sy = 1 - 0.02 * math.sin(ph), 1 + 0.035 * math.sin(ph)
        if a.hit > 0:
            sx, sy = 1.08, 0.9
        hop = math.sin(math.pi * u.move_t) * (4 if self.crisp else 7) if u.move_t < 1 else 0
        if a.toss > 0:                                # брошен — летит по дуге
            hop += math.sin(math.pi * (1 - a.toss / TOSS_T)) * 60
        if a.leap is not None:                        # прыжок: присел — высоко вверх — вниз копьём
            k = min(1.0, a.leap["t"] / a.leap["dur"])
            if k < 0.12:
                sx, sy = 1.12, 0.84
            else:
                q = (k - 0.12) / 0.88
                hop += math.sin(math.pi * q) * a.leap["h"] * P.PX_PER_CELL * dk
                sx, sy = (0.92, 1.1) if q < 0.5 else (0.95, 1.06)
        if a.windup > 0:                              # замах: отклоняется назад, затем выпад
            k = 1 - a.windup / max(0.01, a.windup_total)
            lean = math.sin(min(1.0, k / 0.85) * math.pi * 0.5) * (18 if a.heavy else 13) * dk
            sx, sy = (0.94, 1.1) if a.heavy else (1.05, 0.95)    # тяжёлый — тянется вверх, лёгкий — приседает
            dx_wind = -a.facing * lean
        else:
            dx_wind = 0.0
        lk = math.sin(math.pi * (1 - a.lunge / LUNGE_T)) * 12 if a.lunge > 0 else 0
        dx, dy = a.lunge_dir[0] * lk, a.lunge_dir[1] * lk * 0.6
        if a.hit > 0:
            dx += math.sin(self.clock * 90) * 2
        dx += dx_wind
        if u.cast:
            dy -= 3 + math.sin(self.clock * 8) * 1.5
        look = ("sleep" if u.asleep else u.stun_look) if u.stun > 0 else None
        if look and self.pix.on and self.pix.spells.unit_held(u):
            look = None                               # заморозка ещё летит — на фигурке её пока нет
        if look == "levitate":                        # невесомость — парит над землёй
            hop += 26 + 4 * math.sin(self.clock * 4 + u.id)
        if look == "stun":                            # оглушён — шатается
            dx += math.sin(self.clock * 6) * 3
        elif look in ("root", "net", "trap"):         # схвачен — дёргается на месте, не дышит
            dx += math.sin(self.clock * 23) * 1.2
            sx, sy = 1.0, 1.0
        elif look in ("freeze", "stasis"):            # вморожен или вне времени — неподвижен
            sx, sy = 1.0, 1.0
        if u.flying:                                  # парит: выше земли и покачивается
            hop += 14 + 3 * math.sin(self.clock * 3 + u.id)
        if u.charmed:
            img = self.tinted(img, (255, 150, 220))
        tint = {"freeze": (150, 205, 255), "blind": (120, 110, 130), "sleep": (170, 165, 195),
                "stasis": (255, 225, 150)}.get(look)
        if look == "shock" and int(self.clock * 14) % 3 == 0:
            tint = (200, 230, 255)
        if tint:
            img = self.tinted(img, tint)
        w, h = max(1, int(w0 * sx)), max(1, int(h0 * sy))
        if not hd and (w, h) != (w0, h0):
            img = self.stretched(img, w, h)
        # тень и кольцо команды у ног
        sw = int(w0 * (0.75 if u.boss else 0.62) * (0.7 if u.flying else 1.0))
        shadow = pygame.Rect(0, 0, sw, max(8, sw // 3))
        shadow.center = (fx, fy)
        if not self.crisp:                            # «Спуск»: мягкая тень — чётким слоем (deck/hints.py)
            pygame.draw.ellipse(surf, T.mix(T.BG, (0, 0, 0), 0.5), shadow)
        team = T.TEAM_PLAYER if u.team == PLAYER else T.TEAM_ENEMY
        if (u.boss or u.elite) and not self.crisp:   # crisp — кольца рисует сцена чётким слоем (deck/hints.py)
            pygame.draw.ellipse(surf, (240, 200, 80) if u.boss else (200, 205, 215), shadow.inflate(10, 6), 2)
        if not self.crisp:
            pygame.draw.ellipse(surf, T.SELECT if selected else team, shadow.inflate(4, 2), 3 if selected else 2)
        if scene.phase == "deploy" and scene.picked is u:
            pygame.draw.ellipse(surf, (120, 255, 140), shadow.inflate(16, 8), 3)
        if (u is self.hover_unit or u is getattr(scene, "pick", None)) and not self.crisp:   # под курсором / в списке
            col = T.SELECT if getattr(scene, "targeting", None) else (255, 255, 255)
            pulse = int(3 * math.sin(self.clock * 8))
            pygame.draw.ellipse(surf, col, shadow.inflate(20 + pulse, 10 + pulse // 2), 3)
        if look:                                      # под контролем — пульсирующее кольцо цвета контроля
            col = IC.CONTROL_COLORS.get(look, (255, 230, 120))
            pulse = int(4 + 3 * math.sin(self.clock * 7))
            pygame.draw.ellipse(surf, col, shadow.inflate(10 + pulse, 5 + pulse // 2), 3)
        rect = pygame.Rect(fx - w / 2 + dx, fy - h + 4 + dy - hop, w, h)
        if look == "trap":
            self._draw_trap(surf, fx, fy, dk)
        fade = u.id in getattr(self, "_fade_ids", ())
        base_img = img
        if hd:
            native_rect = surf.rect(rect)
            big = pygame.transform.smoothscale(base_img, native_rect.size)
            if fade:
                big = big.copy()
                big.set_alpha(80)
            surf.native.blit(big, native_rect)
            base_img = pygame.transform.smoothscale(base_img, rect.size)
        self._drawn_units[u.id] = (base_img, rect.copy())
        draw_img = base_img
        if fade:
            draw_img = base_img.copy()
            draw_img.set_alpha(80)
        if not hd:
            surf.blit(draw_img, rect)
        if self.crisp:                                # «Спуск»: фигурку кладут ещё раз поверх чётких подсказок
            self.unit_blits.append((draw_img, rect))
        img = base_img
        self._mark_depth(img, rect.topleft, fy)
        req = self._ghost_req.pop(u.id, None)
        if req:                                       # послеобраз: тонированная копия тает на месте
            g = img.copy()
            g.fill((*req[1], 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.ghosts.append([g, rect.copy(), fy, self.clock, req[0]])
        froze = self.pix.on_unit(surf, u, rect, look, dk)
        if look and not (look == "freeze" and froze):
            self._net_img = img
            self._draw_control(surf, u, look, rect, fx, fy, dk)
        if u.charmed:
            for i in range(2):
                ang = self.clock * 3 + i * math.pi
                hx, hy = rect.centerx + math.cos(ang) * rect.w * 0.4, rect.top + 4 + math.sin(ang) * 4
                surf.blit(IC.icon("charm", 14, (255, 120, 200)), (hx - 7, hy - 7))
        if u.shield and not self.pix.on:              # в пиксельном стиле щит — вращающийся барьер (pix_extra)
            size = (rect.w + 16, rect.h + 10)
            bubble = self._ctrl_img("shield", size, self._bubble)
            surf.blit(bubble, (rect.x - 8, rect.y - 5))
        self.sprite_rects.append((rect, u))

    def _draw_trap(self, surf, fx, fy, k):
        img = self.props.get("trap_closed")
        if img is not None:
            base = self._ctrl_img(("trap", id(img)), img.get_size(),
                                  lambda _s: pygame.transform.scale(img, (img.get_width() * 2, img.get_height() * 2)))
            img = self.scaled(base, k)
            surf.blit(img, (fx - img.get_width() / 2, fy - img.get_height() * 0.7))

    def _draw_control(self, surf, u, look, rect, fx, fy, k):
        """Как выглядит контроль на фигурке: звёзды, корни, сеть, ледяная глыба, разряды, тьма, «Zz»."""
        t = self.clock
        grow = min(1.0, (u.stun_total - u.stun) / 0.3) if u.stun_total else 1.0
        if look == "stun":
            for i in range(4):
                ang = t * 4 + i * math.tau / 4
                x = rect.centerx + math.cos(ang) * rect.w * 0.36
                y = rect.top - 2 + math.sin(ang) * 5 * k
                IC._star(surf, (255, 225, 90) if math.sin(ang) > 0 else (220, 190, 80), x, y, 6 * k)
        elif look == "root":
            top = rect.bottom - rect.h * 0.5 * grow
            for i in range(6):
                bx = rect.x + rect.w * (0.18 + 0.13 * i)
                pts = []
                for j in range(6):
                    f = j / 5
                    y = rect.bottom + 2 - (rect.bottom + 2 - top) * f * (0.75 + 0.25 * ((i * 37) % 5) / 4)
                    x = bx + math.sin(f * 5 + i * 1.7 + t * 1.5) * 4 * k + (rect.centerx - bx) * f * 0.5
                    pts.append((x, y))
                pygame.draw.lines(surf, (40, 70, 30), False, pts, max(2, int(4 * k)))
                pygame.draw.lines(surf, (100, 170, 60), False, pts, max(1, int(2 * k)))
                lx, ly = pts[-1]
                pygame.draw.ellipse(surf, (130, 210, 80), (lx - 3 * k, ly - 2 * k, 6 * k, 4 * k))
        elif look == "net":                    # пиксельная сеть по силуэту (ui/pix_net.py)
            from ui.pix_net import net_image
            net = net_image(self._net_img, grow, int(self.clock * 6), cell=max(6, int(9 * k)))
            if net is not None:
                img_, pad = net
                surf.blit(img_, (rect.x - pad, rect.y))
        elif look == "freeze":
            block = rect.inflate(int(12 * k), int(6 * k))
            ice = self._ctrl_img("ice", block.size, self._ice)
            surf.blit(ice, block)
        elif look == "shock":
            rng = int(t * 18)
            for i in range(3):
                h = (rng * 31 + i * 97 + u.id * 13) % 997
                x0 = rect.x + (h % max(1, rect.w))
                pts = [(x0, rect.top + 4)]
                for j in range(5):
                    hh = (h * (j + 3)) % 23 - 11
                    pts.append((x0 + hh * k, rect.top + 4 + (rect.h - 8) * (j + 1) / 5))
                pygame.draw.lines(surf, (150, 200, 255), False, pts, 3)
                pygame.draw.lines(surf, (250, 252, 255), False, pts, 1)
        elif look == "blind":
            cloud = pygame.Surface((rect.w + 20, int(rect.h * 0.55)), pygame.SRCALPHA)
            for i in range(5):
                cx = int(cloud.get_width() * (0.15 + 0.17 * i) + math.sin(t * 2 + i) * 3)
                pygame.draw.circle(cloud, (40, 32, 55, 150), (cx, cloud.get_height() // 2), int(10 * k))
            surf.blit(cloud, (rect.x - 10, rect.top - 6))
        elif look == "stasis" and self.pix.on:      # песочные часы (рисунок fx_hourglass или пиксельные)
            img = self._hourglass()
            if img is not None:
                im = self.scaled(img, k)
                surf.blit(im, (rect.centerx - im.get_width() / 2, rect.bottom + 4 - im.get_height()))
        elif look == "stasis":
            size = (rect.w + 24, rect.h + 16)
            ring = self._ctrl_img("stasis", size, self._stasis)
            surf.blit(ring, (rect.x - 12, rect.y - 8))
            surf.blit(IC.icon("stasis", int(22 * k), (240, 205, 110)), (rect.centerx - 11 * k, rect.top - 26 * k))
        elif look == "sleep":
            for i in range(2):
                ph = (t * 0.8 + i * 0.5) % 1.0
                T.text(surf, "Z" if i == 0 else "z", (rect.right - 6 + ph * 10, rect.top - ph * 22),
                       int((18 if i == 0 else 14) * k), (215, 195, 255), True, shadow=True)

    def _draw_hud(self, surf, u):
        """Поверх частиц: HP, статусы, каст, баффы, оглушение, AP и личная шкала."""
        fx, fy = self.cam(self.feet_pos(u))
        top = fy - self.unit_h(u) * (self.vfx.screen.zoom if self.gl_camera else 1)
        bw = 60
        bx, by = fx - bw / 2, top - 6
        if u.obj:                      # объекту — только полоска прочности, и то когда она важна
            if u.hp < u.max_hp or u.team != NEUTRAL:
                bw = 44
                bx, by = fx - bw / 2, top + 8
                pygame.draw.rect(surf, (20, 20, 20), (bx - 1, by - 1, bw + 2, 6))
                col = (120, 190, 255) if u.team == PLAYER else (230, 120, 80) if u.team == ENEMY else (200, 190, 170)
                pygame.draw.rect(surf, col, (bx, by, bw * max(0, u.hp) / u.max_hp, 4))
            return
        bw = 64 if u.boss else 56
        bx = fx - bw / 2
        pygame.draw.rect(surf, (10, 7, 5), (bx - 2, by - 2, bw + 4, 11), border_radius=3)
        pygame.draw.rect(surf, (48, 22, 20), (bx, by, bw, 7))
        k = max(0.0, u.hp / u.max_hp)
        hp_col = (90, 200, 255) if u.team == PLAYER else T.mix((235, 70, 55), (120, 220, 90), k)
        pygame.draw.rect(surf, hp_col, (bx, by, bw * k, 7))
        pygame.draw.line(surf, T.mix(hp_col, (255, 255, 255), 0.45), (bx, by), (bx + bw * k - 1, by))
        for t in range(1, 10):                         # деления по 10% — видно, сколько осталось
            tx = bx + bw * t / 10
            pygame.draw.line(surf, (10, 7, 5), (tx, by + (2 if t != 5 else 0)), (tx, by + 6), 1)
        if self.stats_mode() and u.level:          # режим героев: уровень слева от полоски HP
            col = (150, 200, 255) if u.team == PLAYER else ST.level_color(u.level - self.squad_level())
            s = str(u.level)
            w = T.font(12, True).size(s)[0] + 8
            box = pygame.Rect(bx - w - 3, by - 5, w, 15)
            pygame.draw.rect(surf, (16, 16, 22), box, border_radius=4)
            pygame.draw.rect(surf, col, box, 1, border_radius=4)
            T.text(surf, s, box.center, 12, col, True, center=True)
        if u.shield:                                    # щит — светлая полоса поверх HP
            sw = min(bw, bw * u.shield / u.max_hp)
            pygame.draw.rect(surf, (240, 244, 255), (bx, by - 1, sw, 3))
        fc = (getattr(self, "_fc", None) or {}).get(self.combat.units.index(u)) if self.combat else None
        if fc:                                          # прогноз навыка при прицеливании: сколько снимет
            lost, kill = fc
            x1 = bx + bw * k
            x0 = bx if kill else bx + bw * max(0.0, (u.hp + u.shield - lost) / u.max_hp)
            pulse = 0.55 + 0.45 * math.sin(self.clock * 8)
            pygame.draw.rect(surf, T.mix((255, 240, 160), (255, 255, 255), pulse), (x0, by, max(2, x1 - x0), 7))
            T.text(surf, "добьёт" if kill else f"−{lost}", (fx, by - 46), 15,
                   (255, 120, 90) if kill else (255, 230, 150), True, center=True, shadow=True)
        R = getattr(self.combat, "rounds", None) if self.combat else None
        it = u.intent if R and u.team != PLAYER else None
        if it and it.get("skill") and not it.get("done") and not u.cast:   # раунды: что враг задумал
            left = max(0.0, it["fire"] - R.t)
            T.text(surf, f"{it['name']} · {left:.1f}с", (fx, by + 22), 12,
                   (255, 160, 110) if it.get("hostile", True) else (150, 200, 255), True, center=True, shadow=True)
        if u.cast:
            kc = 1 - u.cast["left"] / u.cast["total"]
            pygame.draw.rect(surf, (10, 7, 5), (bx - 2, by + 8, bw + 4, 6), border_radius=2)
            pygame.draw.rect(surf, T.CAST, (bx, by + 9, bw * kc, 4))
            if u.team != PLAYER:                        # что кастует враг — подписано
                sk = u.skill_defs.get(u.cast["skill"], {})
                T.text(surf, sk.get("name", ""), (fx, by + 22), 12, (255, 200, 120), True, center=True, shadow=True)
        # состояния: контроль первым, затем теги, щит, баффы — значки с полоской времени над HP
        states = IC.unit_states(u, self.data, self.combat)
        if states:
            IC.draw_row(surf, states, fx, by - 29, size=22, limit=5)
        # AP / PP: следующий пипс заполняется по мере восстановления
        ap_pos, pp_pos = self._pip_layout(u)
        pr = 5 if u.ap_max + u.pp_max <= 6 else 4
        for positions, color, cur, timer, regen in ((ap_pos, T.AP_COLOR, u.ap, u.ap_timer, u.ap_regen),
                                                     (pp_pos, self.gauge_color(u), u.pp, u.pp_timer, u.pp_regen)):
            for i, p in enumerate(positions):
                if i < cur:
                    pygame.draw.circle(surf, color, p, pr)
                    pygame.draw.circle(surf, (15, 15, 15), p, pr, 1)
                else:
                    pygame.draw.circle(surf, (15, 15, 15), p, pr)
                    pygame.draw.circle(surf, T.mix(color, (0, 0, 0), 0.45), p, pr, 1)
                    if i == cur and regen:
                        pygame.draw.circle(surf, T.mix(color, (0, 0, 0), 0.35), p, 1 + (pr - 2) * timer / regen)

    def stats_mode(self):
        return bool(self.combat and (self.combat.enemy_scale or {}).get("stats"))

    def squad_level(self):
        lv = [h.level for h in self.combat.heroes(PLAYER) if h.level]
        return ST.squad_level(lv) if lv else 1

    def tint(self, u):
        """Цвета худа юнита: герой — цвет класса, остальные — общий янтарь."""
        if u is not None and u.team == PLAYER and not u.summon:
            return T.hero_tint(self.data.classes.get(u.proto_id, {}).get("color", u.color))
        return {"accent": T.AMBER, "dim": T.AMBER_DIM, "fill": (46, 35, 26), "hot": (70, 52, 30)}

    def gauge_color(self, u):
        return tuple(u.gauge["color"]) if u.gauge else T.PP_COLOR

    def gauge_name(self, u):
        return u.gauge["name"] if u.gauge else "PP"

    def _pip_layout(self, u):
        x, y = self.cam(self.feet_pos(u))
        if getattr(self.combat, "rounds", None):        # раунды: AP нет — только личная шкала
            step = 12 if u.pp_max <= 6 else max(7, 66 // max(1, u.pp_max - 1))
            px = x - (u.pp_max - 1) * step / 2
            return [], [(px + i * step, y + 12) for i in range(u.pp_max)]
        total = u.ap_max + u.pp_max
        step = 12 if total <= 6 else max(7, 66 // max(1, total - 1))  # много пипсов — плотнее, в ширину клетки
        gap = (6 if u.ap_max and u.pp_max else 0)
        width = (total - 1) * step + gap
        px, py = x - width / 2, y + 12
        ap = [(px + i * step, py) for i in range(u.ap_max)]
        start = px + u.ap_max * step + gap
        pp = [(start + i * step, py) for i in range(u.pp_max)]
        return ap, pp

    def _draw_badge(self, surf, f, stack):
        """Плашка пассивки под юнитом, под пипсами — не налезает на соседей сбоку."""
        x, y = self.cam(self.feet_pos(f.unit))
        s = f.name + (f" ×{f.count}" if f.count > 1 else "")
        w, h = T.font(12, True).size(s)[0] + 14, 17
        bx = min(max(x - w / 2, T.GRID_X + 2), T.GRID_X + T.GRID_W - w - 2)
        by = y + 20 + stack * 19
        fade = max(0.0, (f.k - 0.75) / 0.25)
        rect = pygame.Rect(bx, by, w, h)
        pygame.draw.rect(surf, T.mix((48, 22, 40), T.BG, fade), rect, border_radius=8)
        pygame.draw.rect(surf, T.mix(T.PP_COLOR, T.BG, fade), rect, 1, border_radius=8)
        T.text(surf, s, rect.center, 12, T.mix((255, 205, 230), T.BG, fade), True, center=True)

    def _draw_fx(self, surf):
        badges = {}
        for f in self.fx:
            if f.delay > 0:
                continue
            k = f.k
            if f.kind == "badge":
                n = badges.get(f.unit.id, 0)
                badges[f.unit.id] = n + 1
                self._draw_badge(surf, f, n)
            elif f.kind == "pip":
                _, pp_pos = self._pip_layout(f.unit)
                if f.idx < len(pp_pos):
                    pygame.draw.circle(surf, T.mix(T.PP_COLOR, T.BG, k), pp_pos[f.idx], 6 + 7 * k, 2)
            elif f.kind == "link":
                a, b = self.cam(self.unit_pos(f.src)), self.cam(self.unit_pos(f.dst))
                pygame.draw.line(surf, T.mix(f.color, T.BG, k), a, b, 2)
                pygame.draw.circle(surf, T.mix(f.color, T.BG, k), b, 5, 2)
            if f.kind == "line":
                col = T.mix(f.color, (0, 0, 0), k * 0.7)
                pygame.draw.line(surf, col, f.a, f.b, max(1, int(f.width * (1 - k) + 1)))
            elif f.kind == "ring":
                r = f.r0 + (f.r1 - f.r0) * k
                rect = pygame.Rect(0, 0, r * 2, r)
                rect.center = (f.x, f.y)
                pygame.draw.ellipse(surf, T.mix(f.color, (0, 0, 0), k * 0.8), rect, max(1, int(5 * (1 - k))))
            elif f.kind == "banner":
                a = min(1.0, (1 - k) * 4)
                col = T.mix(f.color, (0, 0, 0), 1 - a)
                T.text(surf, f.s, (T.GRID_X + T.GRID_W // 2, T.GRID_Y + 14), 30, col, True, center=True, shadow=True)
            elif f.kind == "text":
                y = f.y0 - getattr(f, "rise", 28) * k
                col = f.color if k < 0.7 else T.mix(f.color, (0, 0, 0), (k - 0.7) / 0.3 * 0.8)
                T.text(surf, f.s, self.cam((f.x, y)), f.size, col, True, center=True, shadow=True)

    def _draw_box_select(self, surf, scene):
        rect = getattr(scene, "box_rect", None)
        if rect is None or rect.w < 2 or rect.h < 2:
            return
        shade = pygame.Surface(rect.size, pygame.SRCALPHA)
        shade.fill((90, 190, 255, 38))
        surf.blit(shade, rect.topleft)
        pygame.draw.rect(surf, (150, 225, 255), rect, 1)

    def _forecast(self, scene):
        """Прогноз навыка, на который сейчас целятся (по копии боя, sim/rounds.forecast) — раз на цель и миг боя."""
        u, sid, pos = scene.selected, scene.targeting, scene.hover_cell
        c = scene.combat
        if not (u and sid and pos and u.alive) or c.result or sid not in u.skill_defs:
            self._fc_key = None
            return None
        sk = u.skill_defs[sid]
        tgt = c.unit_at(pos) if sk["target"] in ("enemy", "ally") else pos
        if tgt is None:
            return None
        key = (u.id, sid, pos, round(c.time, 2))
        if getattr(self, "_fc_key", None) != key:
            from sim import rounds as RD
            self._fc_key = key
            self._fc_val = RD.forecast(c, u, sid, tgt) if c.check_skill(u, sid, tgt)[0] else {}
        return self._fc_val

    def _forecast_damage(self, u, sk, target):
        """Грубый прогноз прямого урона навыка до реакции: цифра для решения, не точная формула."""
        total = 0.0
        for eff in sk.get("effects", []):
            if eff.get("type") not in ("damage", "bonus_damage"):
                continue
            if eff.get("atk_pct") is not None:
                total += u.atk_damage * float(eff["atk_pct"])
            elif eff.get("amount") is not None:
                amount = float(eff["amount"])
                if eff.get("of") == "atk":
                    amount *= u.atk_damage
                elif eff.get("of") == "hp":
                    amount *= target.max_hp
                total += amount
            elif eff.get("pct") is not None:
                total += target.max_hp * float(eff["pct"])
        if total and sk.get("target") == "enemy":
            total = max(1, total - target.total_armor())
        return int(round(total))

    def _reaction_preview(self, sk, target):
        incoming = {e.get("tag") for e in sk.get("effects", []) if e.get("tag")}
        have = set(target.statuses)
        for r in self.data.reactions.get("unit", []):
            a, b = r.get("tags", [None, None])[:2]
            if (a in incoming and b in have) or (b in incoming and a in have):
                return r
        return None

    def _draw_hover(self, surf, scene):
        pos = scene.hover_cell
        if not pos:
            return
        c = scene.combat
        u = c.unit_at(pos)
        if u is not None:
            return
        lines = []
        if u and u.obj:
            col = T.TEAM_PLAYER if u.team == PLAYER else T.TEAM_ENEMY if u.team == ENEMY else (230, 210, 170)
            lines.append((u.name, col))
            lines.append((f"Прочность {max(0, u.hp)}/{u.max_hp}", T.TEXT))
            for line in T.wrap(u.obj.get("desc", ""), 14, 320):
                lines.append((line, (255, 210, 150)))
            if u.obj.get("pushable"):
                lines.append(("Можно толкнуть: удар о юнита или стену ранит обоих", T.TEXT_DIM))
            if u.obj.get("cover"):
                lines.append(("Укрывает соседа от выстрелов", T.TEXT_DIM))
            if u.team == NEUTRAL:
                lines.append(("Ничей: бить по нему — только приказом (клик врагом)", T.TEXT_DIM))
        elif u and scene.phase == "deploy" and u.team != PLAYER:
            # разведка: без точных цифр и списка навыков
            lines.append((u.name, T.TEAM_ENEMY))
            lines.append((self.role_name(u.proto), T.TEXT))
            if scene.scout_hp:
                lines.append((f"HP {u.max_hp}  атака {u.atk_damage}", T.TEXT))
            for tag in self.enemy_tags(u.proto):
                lines.append((f"Тег: {self.data.tags[tag]['name']}", self.tag_color(tag)))
            for m in self.enemy_marks(u.proto):
                lines.append((m, (255, 190, 120)))
        elif u:
            lines.append((f"{u.name}", T.TEAM_PLAYER if u.team == PLAYER else T.TEAM_ENEMY))
            if self.stats_mode() and u.level:
                lines.append((f"Уровень {u.level}" + (f" — {u.title}" if u.title else ""),
                              (150, 200, 255) if u.team == PLAYER else ST.level_color(u.level - self.squad_level())))
                if u.proto.get("attrs"):
                    a = u.proto["attrs"]
                    lines.append((f"Сила {a['str']:.0f} · Ловкость {a['agi']:.0f} · Интеллект {a['int']:.0f} · "
                                  f"крит {u.proto['crit'] * 100:.0f}% · уклон {u.proto['dodge'] * 100:.0f}%",
                                  (190, 210, 240)))
            lines.append((f"HP {u.hp}/{u.max_hp}  броня {u.total_armor()}  атака {u.atk_damage} (дал. {u.atk_range})",
                          T.TEXT))
            if u.atk_tag:
                lines.append((f"Атака с тегом: {self.data.tags[u.atk_tag]['name']}", self.tag_color(u.atk_tag)))
            for stat, (val, left) in u.buffs.items():
                if stat == "bleed" and "bleed" in u.statuses:
                    continue
                lines.append((f"{BUFF_TEXT.get(stat, lambda v: stat)(val)} — {left:.1f}с",
                              (150, 240, 160) if buff_good(stat, val) else (255, 150, 120)))
            for tag, left in u.statuses.items():
                tg = self.data.tags[tag]
                dot = getattr(u, "dots", {}).get(tag)
                extra = ""
                if dot:
                    n = dot.get("stacks", 1)
                    dps = dot.get("dps", 0.0)
                    if dot.get("dps_pct"):
                        pct = dot["dps_pct"]
                        dps += u.max_hp * (pct / 100.0 if pct > 1 else pct)
                    extra = (f" ×{n}" if n > 1 else "") + f", {dps * n:.1f}/с"
                lines.append((f"{tg['name']}{extra} {left:.1f}с — {tg['status']}", tuple(tg["color"])))
            if u.passive:
                lines.append((f"Пассив: {u.passive['name']} — {u.passive['desc']}", self.gauge_color(u)))
            if u.gauge:
                lines.append((f"{u.gauge['name']} {u.pp}/{u.pp_max}: {u.gauge['desc']}", self.gauge_color(u)))
            if u.cast:
                lines.append((f"Кастует: {u.skill_defs[u.cast['skill']]['name']} ({u.cast['left']:.1f}с)", T.CAST))
            if u.on_death:
                lines.append((f"При смерти: {u.on_death['name']}", (255, 170, 90)))
            if u.cast and u.cast.get("target") is not None:
                tgt = u.cast.get("target")
                tname = getattr(tgt, "name", None)
                if tname:
                    lines.append((f"Цель каста: {tname}", T.CAST))
        if scene.targeting and scene.selected and u is not None and not u.obj:
            sk = scene.selected.skill_defs.get(scene.targeting)
            if sk and sk.get("target") == "enemy":
                lines.append(("Прогноз навыка", T.AMBER))
                dmg = self._forecast_damage(scene.selected, sk, u)
                if dmg:
                    lines.append((f"≈{dmg} урона до реакции и укрытия", (255, 215, 140)))
                react = self._reaction_preview(sk, u)
                if react:
                    lines.append((f"Реакция: {react['name']} — {react['desc']}", (255, 170, 110)))
                tags = list(dict.fromkeys(e.get("tag") for e in sk.get("effects", []) if e.get("tag")))
                if tags:
                    lines.append(("Теги: " + ", ".join(self.data.tags[t]["name"] for t in tags), T.TEXT_DIM))
        cell = c.grid.get(pos)
        cfg = self.data.config
        desc = cfg["terrain"][cell.terrain]["name"]
        if cell.cover:
            desc += ", полное укрытие (−50% дальнего урона)" if cell.cover == "full" else ", половина укрытия (−25%)"
        if cell.hazard:
            desc += f", {cfg['hazards'][cell.hazard]['name']}"
        if cell.terrain == "water" and not cell.hazard:
            desc += " — делает мокрым"
        lines.append((desc, T.TEXT_DIM))
        who = scene.selected if scene.selected and scene.selected.alive else u
        if who is not None and not who.obj:
            k = MV.step_cost(c, who, pos)
            if k > 1.01:
                lines.append((f"Ход для «{who.name}»: ×{k:g} медленнее", (255, 180, 110)))
        if u is not None:
            tr = [self.data.traits_def[t]["name"] + f" ({self.data.traits_def[t]['desc']})"
                  for t in sorted(MV.traits(c, u)) if t in self.data.traits_def]
            if tr:
                lines.append(("Особенности: " + ", ".join(tr), (170, 210, 255)))

        w = max(T.font(14).size(s)[0] for s, _ in lines) + 16
        h = len(lines) * 18 + 10
        r = T.cell_rect(pos)
        bx = r.right + 6
        if bx + w > RIGHT_X - 4:
            bx = max(4, r.x - w - 6)
        by = min(r.y, BOTTOM_Y - h - 4)
        box = pygame.Rect(bx, by, w, h)
        pygame.draw.rect(surf, (12, 14, 18), box, border_radius=6)
        pygame.draw.rect(surf, T.PANEL_EDGE, box, 1, border_radius=6)
        for i, (s, col) in enumerate(lines):
            T.text(surf, s, (bx + 8, by + 5 + i * 18), 14, col)

    def _draw_top(self, surf, scene):
        c = scene.combat
        T.text(surf, c.enc["name"], (T.GRID_X, 14), 26, T.TEXT, True)
        if scene.phase == "deploy":
            T.text(surf, "Разведка и расстановка", (T.GRID_X + 380, 20), 20, (120, 255, 140), True)
            b = pygame.Rect(T.GRID_X + T.GRID_W - 190, 10, 190, 44)
            self.start_button = b
            hot = b.collidepoint(scene.mouse)
            pygame.draw.rect(surf, (60, 140, 80) if hot else (44, 110, 62), b, border_radius=8)
            pygame.draw.rect(surf, (120, 255, 140), b, 2, border_radius=8)
            T.text(surf, "В БОЙ  (Пробел)", b.center, 20, (255, 255, 255), True, center=True, shadow=True)
            if not self.simple:
                T.text(surf, "ЛКМ по юниту, затем по клетке", (RIGHT_X, 10), 13, T.TEXT_DIM)
                T.text(surf, "или перетащите · ПКМ/Esc — отмена", (RIGHT_X, 30), 13, T.TEXT_DIM)
            return
        self.start_button = None
        self.speed_rect = None
        speed = self.data.config["speeds"][scene.speed_idx]
        if not self.simple:
            m, s = divmod(int(c.time), 60)
            T.text(surf, f"{m}:{s:02d}", (T.GRID_X + 380, 20), 20, T.TEXT_DIM, True)
            sr = pygame.Rect(T.GRID_X + 430, 12, 132, 30)
            self.speed_rect = sr
            hot = sr.collidepoint(scene.mouse)
            pygame.draw.rect(surf, (54, 40, 26) if hot else (34, 26, 18), sr, border_radius=6)
            pygame.draw.rect(surf, T.AMBER_DIM, sr, 1, border_radius=6)
            T.text(surf, f"×{speed:g}", sr.center, 17, T.AMBER if hot else T.TEXT_DIM, True, center=True)
        elif speed != 1:
            sr = pygame.Rect(T.GRID_X + 510, 10, 70, 30)
            self.speed_rect = sr
            T.text(surf, f"×{speed:g}", sr.center, 20, T.TEXT_DIM, True, center=True)
        R = getattr(c, "rounds", None)
        if R and R.started:                         # бой раундами: номер и ход времени раунда
            rx = T.GRID_X + 760
            T.text(surf, f"Раунд {R.n}", (rx, 12), 20, T.AMBER, True)
            bar = pygame.Rect(rx, 38, 130, 7)
            pygame.draw.rect(surf, (20, 14, 10), bar, border_radius=3)
            pygame.draw.rect(surf, T.AMBER, (bar.x, bar.y, int(bar.w * min(1.0, R.t / R.L)), bar.h), border_radius=3)
            if scene.paused and not c.result:
                T.text(surf, "приказы · Space — играть раунд", (rx + 140, 30), 14, T.TEXT_DIM, True)
        if scene.paused and not c.result:
            T.text(surf, "ПАУЗА", (T.GRID_X + 590, 16), 24, T.SELECT, True)
        elif scene.slowmo:
            T.text(surf, "ЗАМЕДЛЕНИЕ", (T.GRID_X + 590, 18), 22, (150, 210, 255), True)
        if self.simple:
            return
        hint_w = T.SCREEN_W - RIGHT_X - 8
        T.text(surf, fit("Space — пауза · Shift — замедл. · F1–F3 / [ ] — скорость", 13, hint_w),
               (RIGHT_X, 10), 13, T.TEXT_DIM)
        T.text(surf, fit("F4 — автопауза · Q–R — навыки · Shift — очередь", 13, hint_w),
               (RIGHT_X, 30), 13, T.TEXT_DIM)
        T.text(surf, fit("Esc — очистить · Shift+клик — выделение · Ctrl+1–4 — группа · ПКМ — приказ",
                         12, hint_w), (RIGHT_X, 50), 12, T.TEXT_DIM)

    def _side_panel(self, surf, h=None):
        panel = pygame.Rect(RIGHT_X, PANEL_Y, T.SCREEN_W - RIGHT_X - 16, h or T.SCREEN_H - PANEL_Y - 16)
        pygame.draw.rect(surf, T.PANEL, panel, border_radius=8)
        return panel

    def _draw_enemies(self, surf, scene, panel, y, bottom, header=True, compact=False):
        """Враги на поле одним списком: HP и все состояния со временем — без наведения на каждого.
        Наведение подсвечивает врага на поле, клик — атаковать его выбранным героем."""
        foes = [u for u in scene.combat.fighters(ENEMY) if not u.hidden]
        foes.sort(key=lambda u: (not u.boss, not u.elite, u.cell[0], u.cell[1]))
        self.enemy_rects = []
        self.hover_unit = None
        if not foes:
            return y
        if header:
            T.text(surf, f"Враги ({len(foes)})", (panel.x + 10, y), 16, T.TEXT_DIM, True)
            T.text(surf, "клик — описание", (panel.right - 104, y + 3), 11, T.TEXT_DIM)
        y += 22
        rows = max(1, (bottom - y) // 24)
        for u in foes[:rows]:
            r = pygame.Rect(panel.x + 6, y, panel.w - 12, 22)
            self.enemy_rects.append((r, u))
            if r.collidepoint(scene.mouse):
                self.hover_unit = u
                pygame.draw.rect(surf, (70, 52, 34), r, border_radius=5)
            pygame.draw.circle(surf, u.color, (r.x + 11, r.centery), 9)
            pygame.draw.circle(surf, (240, 200, 80) if u.boss else T.TEAM_ENEMY, (r.x + 11, r.centery), 9, 2)
            T.text(surf, u.label, (r.x + 11, r.centery), 11, (255, 255, 255), True, center=True, shadow=True)
            name = f"[{u.level}] {u.name}" if self.stats_mode() and u.level else u.name
            T.text(surf, fit(name, 13, 88 if compact else 110), (r.x + 25, r.y + 3), 13,
                   ST.level_color(u.level - self.squad_level()) if self.stats_mode() and u.level else T.TEXT)
            bx, bw = (r.x + 118, 44) if compact else (r.x + 140, 54)
            pygame.draw.rect(surf, (15, 15, 15), (bx, r.y + 8, bw, 6))
            pygame.draw.rect(surf, T.mix((230, 60, 50), (90, 220, 90), max(0, u.hp) / u.max_hp),
                             (bx, r.y + 8, bw * max(0, u.hp) / u.max_hp, 6))
            states = IC.unit_states(u, self.data, self.combat)
            if states:
                rects = IC.draw_row(surf, states, bx + bw + 6, r.y + 1, size=16, gap=2, limit=3 if compact else 4,
                                    center=False)
                self.icon_tips += [(ir, st[3]) for ir, st in zip(rects, states)]
            y += 24
        if len(foes) > rows:
            T.text(surf, f"и ещё {len(foes) - rows}", (panel.x + 10, y), 12, T.TEXT_DIM)
            y += 16
        return y + 6

    def _draw_icon_tip(self, surf, scene):
        """Подсказка к значку состояния в панели: что это и сколько осталось."""
        for r, text in self.icon_tips:
            if r.collidepoint(scene.mouse):
                w = T.font(13).size(text)[0] + 14
                box = pygame.Rect(min(r.x, T.SCREEN_W - w - 4), r.bottom + 6, w, 22)
                pygame.draw.rect(surf, (12, 14, 18), box, border_radius=5)
                pygame.draw.rect(surf, T.PANEL_EDGE, box, 1, border_radius=5)
                T.text(surf, text, (box.x + 7, box.y + 3), 13, T.TEXT)
                return

    def _draw_info_card(self, surf, u, side, scene=None):
        """Большая карточка юнита: модель, HP-полоса с числами, статы и описание."""
        w = min(470, T.SCREEN_W - 32)
        x = 16 if side == "left" else T.SCREEN_W - w - 16
        y = 8
        col = u.color
        rows = []                       # (текст, цвет, размер, жирный)
        if side == "left":
            cls = self.data.classes.get(u.proto_id, {})
            who = self.names.get(u.proto_id)
            cls_name = cls.get("name", u.name)
            title = f"{who} · {cls_name}" if who else (u.name if u.name != cls_name else cls_name)
            rows.append((fit(title, 21, w - 48), T.TEAM_PLAYER, 21, True))
            rows.append((fit(f"Уровень {u.level or 1} · {self.role_name(u.proto)}", 13, w - 28), T.TEXT, 13, False))
            about = cls.get("about", "")
            if about:
                rows.append(("", T.TEXT_DIM, 5, False))
                for line in T.wrap(about, 13, w - 28):
                    rows.append((line, (230, 220, 200), 13, False))
            rows.append(("", T.TEXT_DIM, 5, False))
            rows.append(("Пассивка и шкала", T.AMBER, 14, True))
            p = u.passive
            if p:
                for line in T.wrap(f"{p['name']} — {p.get('desc', '')}", 13, w - 28):
                    rows.append((line, (255, 190, 120), 13, False))
            if u.gauge:
                for line in T.wrap(f"{u.gauge['name']}: {u.gauge['desc']}", 13, w - 28):
                    rows.append((line, self.gauge_color(u), 13, False))
            if u.motifs:
                rows.append(("", T.TEXT_DIM, 5, False))
                rows.append(("Мотивы поддержки", T.AMBER, 14, True))
                for mid in u.motifs:
                    m = self.data.config.get("motifs", {}).get(mid)
                    if m:
                        rows.append((f"{m['name']} — {m['desc']}", tuple(m.get("color", T.TEXT)), 12, False))
        else:
            title = u.name
            rows.append((fit(title, 21, w - 48), T.TEAM_ENEMY, 21, True))
            tier = "Босс" if u.boss else "Элита" if u.elite else "Рядовой"
            rows.append((fit(f"{tier} · {self.role_name(u.proto)}", 13, w - 28), T.TEXT, 13, False))
            if scene is not None and scene.targeting and scene.selected:
                sk = scene.selected.skill_defs.get(scene.targeting)
                if sk and sk.get("target") == "enemy":
                    rows.append(("", T.TEXT_DIM, 5, False))
                    rows.append(("Прогноз навыка", T.AMBER, 14, True))
                    dmg = self._forecast_damage(scene.selected, sk, u)
                    if dmg:
                        rows.append((f"≈{dmg} урона до реакции и укрытия", (255, 215, 140), 13, False))
                    react = self._reaction_preview(sk, u)
                    if react:
                        rows.append((f"Реакция: {react['name']} — {react['desc']}", (255, 170, 110), 13, False))
            desc = u.proto.get("desc")
            if desc:
                rows.append(("", T.TEXT_DIM, 5, False))
                for line in T.wrap(desc, 13, w - 28):
                    rows.append((line, (230, 220, 200), 13, False))
            rows.append(("", T.TEXT_DIM, 5, False))
            rows.append(("Пассивка", T.AMBER, 14, True))
            p = u.passive
            if p:
                for line in T.wrap(f"{p['name']} — {p.get('desc', '')}", 13, w - 28):
                    rows.append((line, (255, 190, 120), 13, False))
            else:
                rows.append(("Нет", T.TEXT_DIM, 13, False))
        rows.append(("", T.TEXT_DIM, 5, False))
        rows.append(("Статы", T.AMBER, 14, True))
        for label, value, col in self.full_stats(u):
            rows.append((f"{label}: {value}", col, 12, False))
        skills = [u.skill_defs[sid] for sid in u.skills if sid in u.skill_defs]
        rows.append(("", T.TEXT_DIM, 5, False))
        rows.append((f"Навыки ({len(skills)})", T.AMBER, 14, True))
        if skills:
            for sk in skills:
                for line in T.wrap(f"{sk['name']} — {sk.get('desc', '')}", 13, w - 28):
                    rows.append((line, T.TEXT, 13, False))
                scale = ST.skill_scale_text(u.proto, sk)
                if scale:
                    rows.append((scale, T.TEXT_DIM, 12, False))
        else:
            rows.append(("Нет", T.TEXT_DIM, 13, False))
        if side != "left":
            traits = self.enemy_traits(u)
            if traits:
                rows.append(("", T.TEXT_DIM, 5, False))
                rows.append(("Особенности", T.AMBER, 14, True))
                for trait in traits:
                    for line in T.wrap(trait, 13, w - 28):
                        rows.append((line, (170, 210, 255), 13, False))
        # высота: шапка + модель + строки; слишком длинное — обрезаем с многоточием
        top_h = 184
        avail = T.SCREEN_H - y - 16 - top_h - 24
        shown, used = [], 0
        for row in rows[1:]:
            rh = row[2] + 4
            if used + rh > avail:
                shown.append(("…", T.TEXT_DIM, 13, False))
                break
            shown.append(row)
            used += rh
        h = top_h + used + 24
        box = pygame.Rect(x, y, w, h)
        pygame.draw.rect(surf, (12, 14, 18), box, border_radius=8)
        pygame.draw.rect(surf, T.PANEL_EDGE, box, 1, border_radius=8)
        pygame.draw.rect(surf, col, (box.x, box.y, 4, box.h), border_radius=2)
        # заголовок и крестик
        T.text(surf, fit(rows[0][0], 21, w - 48), (box.x + 14, box.y + 10), 21, rows[0][1], True)
        close = pygame.Rect(box.right - 32, box.y + 8, 22, 22)
        pygame.draw.rect(surf, (42, 30, 22), close, border_radius=5)
        pygame.draw.rect(surf, T.PANEL_EDGE, close, 1, border_radius=5)
        T.text(surf, "×", close.center, 17, T.TEXT, True, center=True)
        self.info_close = close
        # модель
        img = self.sprite_of(u)
        k = min(112 / max(1, img.get_width()), 126 / max(1, img.get_height()))
        if k > 0:
            img = pygame.transform.scale(img, (max(1, int(img.get_width() * k)), max(1, int(img.get_height() * k))))
        mr = pygame.Rect(box.x + 14, box.y + 44, 126, 130)
        pygame.draw.rect(surf, (22, 18, 15), mr, border_radius=7)
        pygame.draw.rect(surf, T.mix(col, (0, 0, 0), 0.35), mr, 1, border_radius=7)
        surf.blit(img, (mr.centerx - img.get_width() // 2, mr.bottom - 8 - img.get_height()))
        # HP-полоса с числами
        hp_r = pygame.Rect(box.x + 152, box.y + 48, w - 174, 18)
        pygame.draw.rect(surf, (30, 20, 18), hp_r, border_radius=4)
        fill = max(0.0, min(1.0, u.hp / max(1, u.max_hp)))
        pygame.draw.rect(surf, T.mix((220, 65, 55), (90, 210, 100), fill),
                         (hp_r.x, hp_r.y, int(hp_r.w * fill), hp_r.h), border_radius=4)
        if u.shield:
            pygame.draw.rect(surf, (225, 235, 255),
                             (hp_r.x, hp_r.y, int(hp_r.w * min(1.0, u.shield / max(1, u.max_hp))), 3))
        T.text(surf, f"{u.hp} / {u.max_hp}", hp_r.center, 13, (255, 255, 255), True, center=True)
        T.text(surf, f"Броня {u.total_armor()} · атака {u.atk_damage} · AP {u.ap}/{u.ap_max}",
               (box.x + 152, box.y + 74), 13, T.TEXT_DIM)
        # строки описания под моделью
        ty = box.y + top_h
        for text, c, size, bold in shown:
            if text:
                T.text(surf, text, (box.x + 14, ty), size, c, bold)
            ty += size + 4
        T.text(surf, "× / Esc — закрыть", (box.x + 14, box.bottom - 18), 11, T.TEXT_DIM)

    def _draw_enemy_info(self, surf, scene):
        u = getattr(scene, "inspect", None)
        if u is not None and u.alive and not u.obj:
            self._draw_info_card(surf, u, "right", scene)

    def _draw_hero_info(self, surf, scene):
        u = getattr(scene, "inspect_hero", None)
        if u is not None and u.alive and not u.obj:
            self._draw_info_card(surf, u, "left", scene)

    def _draw_right(self, surf, scene):
        if self.simple:
            # только отряд и враги; панель по содержимому
            foes = sum(1 for u in scene.combat.fighters(ENEMY) if not u.hidden)
            h = 38 + 50 * len(scene.combat.heroes(PLAYER)) + (28 + 24 * foes if foes else 0) + 8
            panel = self._side_panel(surf, min(h, T.SCREEN_H - PANEL_Y - 16))
            y = self._draw_squad(surf, scene, panel)
            self._draw_enemies(surf, scene, panel, y, panel.bottom - 4)
            self._draw_icon_tip(surf, scene)
            return
        panel = self._side_panel(surf)
        y = self._draw_squad(surf, scene, panel)
        y = self._draw_enemies(surf, scene, panel, y, panel.y + 470)
        T.text(surf, "Журнал", (panel.x + 10, y), 16, T.TEXT_DIM, True)
        y += 22
        log_bottom = panel.bottom - 128
        rows = []
        for s, col in self.log:
            for line in T.wrap(s, 13, panel.w - 20):
                rows.append((line, col))
        max_rows = (log_bottom - y) // 17
        for line, col in rows[-max_rows:]:
            T.text(surf, line, (panel.x + 10, y), 13, col)
            y += 17
        self._draw_legend(surf, panel)
        self._draw_icon_tip(surf, scene)

    # ---------- разведка ----------

    ROLE_NAMES = {"melee": "Ближний бой", "ranged": "Дальний бой", "caster": "Маг", "support": "Поддержка"}

    def role_name(self, proto):
        return self.ROLE_NAMES.get(proto["role"], proto["role"])

    def enemy_tags(self, proto):
        tags = [proto["attack"].get("tag")]
        for sid in proto.get("skills", []):
            tags += [eff.get("tag") for eff in self.data.skills[sid]["effects"]]
        if proto.get("on_death"):
            tags += [eff.get("tag") for eff in proto["on_death"]["effects"]]
        return list(dict.fromkeys(t for t in tags if t))

    def enemy_marks(self, proto):
        marks = []
        if proto.get("boss"):
            marks.append("Босс")
        if proto.get("elite"):
            marks.append("Элита")
        if proto.get("passive"):
            marks.append(f"Пассивка: {proto['passive']['name']}")
        skills = [self.data.skills[sid]["name"] for sid in proto.get("skills", []) if sid in self.data.skills]
        if skills:
            marks.append("Навыки: " + ", ".join(skills))
        if any(eff["type"] == "heal" for sid in proto.get("skills", []) for eff in self.data.skills[sid]["effects"]):
            marks.append("Лечит союзников")
        if proto.get("on_death"):
            marks.append(f"При смерти: {proto['on_death']['name']}")
        return marks

    def enemy_traits(self, u):
        """Особенности врага, которые не являются пассивкой-реакцией: нежить, полёт, вампиризм."""
        p = u.proto
        out = []
        ud = p.get("undying")
        if ud:
            out.append(f"Нежить: встаёт через {ud.get('delay', 3):g} сек с "
                       f"{round(ud.get('hp', 0.4) * 100)}% HP, если не добить Огнём")
        if p.get("flying"):
            out.append("Летает: проходит над водой и пропастями")
        if p.get("lifesteal"):
            out.append(f"Похищает {round(p['lifesteal'] * 100)}% нанесённого урона как HP")
        if p.get("on_death"):
            out.append(f"При смерти: {p['on_death'].get('name', 'эффект')}")
        return out

    def _draw_scouting(self, surf, scene):
        panel = self._side_panel(surf)
        y = self._draw_squad(surf, scene, panel)
        T.text(surf, "Разведка", (panel.x + 10, y), 16, T.TEXT_DIM, True)
        y += 24
        groups = {}
        hidden = 0
        for u in scene.combat.units:
            if u.obj:
                continue
            if u.team != PLAYER and u.hidden:
                hidden += 1
            elif u.team != PLAYER:
                groups.setdefault(u.proto_id, []).append(u)
        c = scene.combat
        notes = []
        if c.wave_total > 1:
            more = sum(len(w) for w in c.waves)
            notes.append(f"Волн: {c.wave_total} (ещё {more} врагов). Между волнами — передышка "
                         f"{c.cfg['waves']['intermission']:g} с, ничего не восстанавливается")
        if c.phases:
            notes.append(f"Босс меняется по ходу боя: фаз {len(c.phases) + 1}, на каждой — подкрепление")
        props = [u for u in c.units if u.obj and u.team == NEUTRAL]
        if props:
            names = ", ".join(dict.fromkeys(u.name.lower() for u in props))
            notes.append(f"На поле: {names}")
        for note in notes:
            for line in T.wrap(note, 13, panel.w - 20):
                T.text(surf, line, (panel.x + 10, y), 13, (150, 210, 255))
                y += 17
        if notes:
            y += 4
        if hidden:
            T.text(surf, f"Туман скрывает ещё {hidden} {'врага' if hidden < 5 else 'врагов'}", (panel.x + 10, y), 14,
                   (190, 200, 230), True)
            y += 22
        mech = getattr(scene.combat, "chapter", {}).get("events", [])
        if mech:
            names = ", ".join(dict.fromkeys(ev.get("name", ev["type"]) for ev in mech))
            for line in T.wrap(f"События поля: {names}", 13, panel.w - 20):
                T.text(surf, line, (panel.x + 10, y), 13, (255, 200, 120))
                y += 17
            y += 4
        roles, all_tags = {}, []
        for units in groups.values():
            u = units[0]
            roles[self.role_name(u.proto)] = roles.get(self.role_name(u.proto), 0) + len(units)
            tags = self.enemy_tags(u.proto)
            all_tags += tags
            pygame.draw.circle(surf, u.color, (panel.x + 22, y + 14), 14)
            pygame.draw.circle(surf, T.TEAM_ENEMY, (panel.x + 22, y + 14), 14, 2)
            T.text(surf, u.label, (panel.x + 22, y + 14), 13, (255, 255, 255), True, center=True, shadow=True)
            count = f" ×{len(units)}" if len(units) > 1 else ""
            T.text(surf, f"{u.name}{count}", (panel.x + 44, y), 15, T.TEXT, True)
            x = panel.x + 44
            role = self.role_name(u.proto)
            if scene.scout_hp:
                role += f" · HP {u.max_hp} · атака {u.atk_damage}"
            T.text(surf, role, (x, y + 19), 13, T.TEXT_DIM)
            x += T.font(13).size(role)[0] + 10
            for tag in tags:
                pygame.draw.circle(surf, self.tag_color(tag), (x + 6, y + 28), 6)
                x += 16
            y += 40
            for m in self.enemy_marks(u.proto):
                T.text(surf, fit(m, 13, panel.w - 54), (panel.x + 44, y - 2), 13, (255, 190, 120))
                y += 16
            y += 4
        y += 4
        threats = " · ".join(f"{k.lower()} ×{v}" for k, v in roles.items())
        for line in T.wrap(f"Угрозы: {threats}", 13, panel.w - 20):
            T.text(surf, line, (panel.x + 10, y), 13, T.TEXT)
            y += 17
        x = panel.x + 10
        T.text(surf, "Теги врагов:", (x, y), 13, T.TEXT)
        x += T.font(13).size("Теги врагов:")[0] + 6
        for tag in dict.fromkeys(all_tags):
            name = self.data.tags[tag]["name"]
            T.text(surf, name, (x, y), 13, self.tag_color(tag), True)
            x += T.font(13, True).size(name)[0] + 8
        if not self.simple:
            self._draw_legend(surf, panel)

    def _draw_squad(self, surf, scene, panel):
        c = scene.combat
        y = panel.y + 8
        T.text(surf, "Отряд", (panel.x + 10, y), 16, T.TEXT_DIM, True)
        info_r = pygame.Rect(panel.right - 166, y - 2, 76, 22)
        pygame.draw.rect(surf, (44, 32, 22), info_r, border_radius=5)
        pygame.draw.rect(surf, T.AMBER_DIM, info_r, 1, border_radius=5)
        T.text(surf, "Инфо", info_r.center, 13, T.TEXT, True, center=True)
        self.hero_info_rect = info_r
        T.text(surf, "C — статы", (panel.right - 80, y + 2), 12, T.TEXT_DIM)
        y += 24
        self.squad_rects = []
        for i, u in enumerate(c.heroes(PLAYER)):
            r = pygame.Rect(panel.x + 6, y, panel.w - 12, 46)
            self.squad_rects.append((r, u))
            if u is scene.selected or u in getattr(scene, "selected_units", ()):
                pygame.draw.rect(surf, (70, 52, 34), r, border_radius=6)
            name = self.names.get(u.proto_id)
            if self.simple:
                img = self.portrait(u)
                surf.blit(img, (r.x + 22 - img.get_width() / 2, r.bottom - 2 - img.get_height()))
            else:
                col = u.color if u.alive else (70, 70, 70)
                pygame.draw.circle(surf, col, (r.x + 22, r.centery), 15)
                pygame.draw.circle(surf, T.TEAM_PLAYER if u.alive else (90, 90, 90), (r.x + 22, r.centery), 15, 2)
                T.text(surf, u.label, (r.x + 22, r.centery), 16, (255, 255, 255), True, center=True, shadow=True)
            T.text(surf, f"{i + 1}. {name or u.name}", (r.x + 44, r.y + 3), 15, T.TEXT if u.alive else T.TEXT_DIM, True)
            if name and u.alive:
                T.text(surf, u.name.lower(), (r.x + 50 + T.font(15, True).size(f"{i + 1}. {name}")[0], r.y + 5), 12,
                       T.TEXT_DIM)
            if not u.alive:
                T.text(surf, "выбыл", (r.x + 44, r.y + 24), 13, T.TEXT_DIM)
            elif u.merged > 0:
                T.text(surf, f"внутри союзника {u.merged:.1f} с", (r.x + 44, r.y + 24), 13, (255, 170, 200))
            else:
                bw = 120
                pygame.draw.rect(surf, (15, 15, 15), (r.x + 44, r.y + 26, bw, 8))
                pygame.draw.rect(surf, T.mix((230, 60, 50), (90, 220, 90), u.hp / u.max_hp),
                                 (r.x + 44, r.y + 26, bw * u.hp / u.max_hp, 8))
                T.text(surf, f"{u.hp}", (r.x + 44 + bw + 6, r.y + 21), 13, T.TEXT)
                px = r.x + 205
                for i2 in range(u.ap_max):
                    pygame.draw.circle(surf, T.AP_COLOR if i2 < u.ap else T.mix(T.AP_COLOR, (0, 0, 0), 0.6), (px + i2 * 10, r.y + 14), 4)
                gc = self.gauge_color(u)
                for i2 in range(u.pp_max):
                    pygame.draw.circle(surf, gc if i2 < u.pp else T.mix(gc, (0, 0, 0), 0.6), (px + i2 * 10, r.y + 30), 4)
                states = IC.unit_states(u, self.data, self.combat)
                if states:
                    rects = IC.draw_row(surf, states[:3], r.right - 3 * 18 - 2, r.y + 24, size=16, gap=2, limit=3,
                                        center=False)
                    self.icon_tips += [(ir, st[3]) for ir, st in zip(rects, states)]
            y += 50
        return y + 6

    def portrait(self, u):
        """Маленькая фигурка героя для панели отряда (павший — серый)."""
        from ui.sprites import res
        key = (u.proto_id, u.form, u.alive, res())
        img = self._portraits.get(key)
        if img is None:
            src = self.sprite_of(u)
            k = min(44 / src.get_height(), 40 / src.get_width())
            img = pygame.transform.scale(src, (max(1, round(src.get_width() * k)), max(1, round(src.get_height() * k))))
            if not u.alive:
                img = pygame.transform.grayscale(img)
                img.set_alpha(150)
            self._portraits[key] = img
        return img

    # ---------- сюжет и экспедиция: компактные панели поверх поля ----------

    SQ_W, RT_W, RT_ROWS = 236, 226, 6

    def simple_rects(self):
        """Где лежат панели: отряд — слева внизу, рядом с панелью навыков; враги / разведка — узкий список справа
        сверху (размер фиксирован, чтобы камера не прыгала, когда враги приходят волнами)."""
        sq = pygame.Rect(16, BOTTOM_Y, self.SQ_W, T.SCREEN_H - BOTTOM_Y - 16)
        rt = pygame.Rect(T.SCREEN_W - 16 - self.RT_W, 70, self.RT_W, 30 + 22 * self.RT_ROWS)
        return sq, rt

    def _glass(self, surf, r, alpha=200):
        T.frame(surf, r, min(250, alpha + 25))

    def _draw_solo_card(self, surf, scene, sq):
        """Одиночка: вместо списка отряда — карточка героя: крупный портрет, HP, AP, шкала класса, состояния."""
        u = scene.selected or next(iter(scene.combat.heroes(PLAYER)), None)
        self.squad_rects = []
        if u is None:
            return
        tint = self.tint(u)
        T.frame(surf, sq, 235, accent=tint["accent"], corner=tint["accent"], fill=tint["fill"])
        src = self.sprite_of(u)
        k = min(96 / src.get_height(), 90 / src.get_width())
        img = pygame.transform.scale(src, (max(1, round(src.get_width() * k)), max(1, round(src.get_height() * k))))
        if not u.alive:
            img = pygame.transform.grayscale(img)
        surf.blit(img, (sq.x + 8, sq.bottom - img.get_height() - 8))
        self.squad_rects.append((pygame.Rect(sq.x + 4, sq.y + 4, 96, sq.h - 8), u))
        x = sq.x + 106
        name = self.names.get(u.proto_id) or u.name
        T.text(surf, fit(name, 16, sq.right - x - 6), (x, sq.y + 8), 16, tint["accent"], True)
        bw = sq.right - x - 10
        frac = max(0, u.hp) / max(1, u.max_hp)
        pygame.draw.rect(surf, (15, 12, 10), (x, sq.y + 32, bw, 12), border_radius=4)
        pygame.draw.rect(surf, T.mix((230, 60, 50), (90, 220, 90), frac), (x, sq.y + 32, int(bw * frac), 12),
                         border_radius=4)
        if u.shield:
            pygame.draw.rect(surf, (150, 200, 255), (x, sq.y + 32, min(bw, int(bw * u.shield / u.max_hp)), 4))
        T.text(surf, f"{max(0, u.hp)}/{u.max_hp}", (x, sq.y + 46), 12, T.TEXT)
        for i in range(min(u.ap_max, 10)):
            pygame.draw.circle(surf, T.AP_COLOR if i < u.ap else T.mix(T.AP_COLOR, (0, 0, 0), 0.6),
                               (x + 6 + i * 11, sq.y + 70), 4)
        if u.pp_max:
            gc = self.gauge_color(u)
            pygame.draw.rect(surf, (15, 12, 10), (x, sq.y + 82, bw, 7), border_radius=3)
            pygame.draw.rect(surf, gc, (x, sq.y + 82, int(bw * u.pp / max(1, u.pp_max)), 7), border_radius=3)
        states = IC.unit_states(u, self.data, self.combat)
        if states:
            rects = IC.draw_row(surf, states[:5], x, sq.y + 96, size=16, gap=3, limit=5, center=False)
            self.icon_tips += [(ir, st[3]) for ir, st in zip(rects, states)]
        T.text(surf, "колесо — приближение", (x, sq.bottom - 18), 11, T.TEXT_DIM)

    def _draw_simple_panels(self, surf, scene):
        sq, rt = self.simple_rects()
        c = scene.combat
        if getattr(self, "solo", False):
            self._draw_solo_card(surf, scene, sq)
            if scene.phase == "deploy":
                self._draw_scout_compact(surf, scene, rt)
            else:
                self._draw_enemy_compact(surf, scene, rt)
            self._draw_icon_tip(surf, scene)
            return
        heroes = c.heroes(PLAYER)
        row = max(26, min(40, (sq.h - 26) // max(1, len(heroes))))
        self._glass(surf, sq, 215)
        T.text(surf, "Отряд", (sq.x + 10, sq.y + 5), 14, T.TEXT_DIM, True)
        T.text(surf, "C — статы", (sq.right - 74, sq.y + 7), 12, T.TEXT_DIM)
        self.squad_rects = []
        y = sq.y + 24
        for i, u in enumerate(heroes):
            r = pygame.Rect(sq.x + 4, y, sq.w - 8, row - 2)
            self.squad_rects.append((r, u))
            tint = self.tint(u)                   # строка героя — в цвете его класса
            if u is scene.selected:
                pygame.draw.rect(surf, tint["hot"], r, border_radius=6)
                pygame.draw.rect(surf, tint["accent"], r, 1, border_radius=6)
            pygame.draw.rect(surf, tint["accent"] if u.alive else T.TEXT_DIM, (r.x, r.y + 3, 3, r.h - 6),
                             border_radius=2)
            img = self.portrait(u)
            surf.blit(img, (r.x + 20 - img.get_width() / 2, r.bottom - img.get_height()))
            name = self.names.get(u.proto_id) or u.name
            T.text(surf, fit(f"{i + 1}. {name}", 14, 120), (r.x + 42, r.y + 2), 14,
                   T.TEXT if u.alive else T.TEXT_DIM, True)
            if not u.alive:
                T.text(surf, "выбыл", (r.x + 42, r.y + 21), 12, T.TEXT_DIM)
            else:
                bw = 104
                pygame.draw.rect(surf, (15, 15, 15), (r.x + 42, r.y + 22, bw, 7))
                pygame.draw.rect(surf, T.mix((230, 60, 50), (90, 220, 90), u.hp / u.max_hp),
                                 (r.x + 42, r.y + 22, bw * max(0, u.hp) / u.max_hp, 7))
                T.text(surf, f"{u.hp}", (r.x + 42 + bw + 4, r.y + 18), 12, T.TEXT)
                if row >= 34:
                    for k in range(min(u.ap_max, 8)):
                        pygame.draw.circle(surf, T.AP_COLOR if k < u.ap else T.mix(T.AP_COLOR, (0, 0, 0), 0.6),
                                           (r.x + 46 + k * 8, r.y + 33), 3)
                states = IC.unit_states(u, self.data, self.combat)
                if states:
                    rects = IC.draw_row(surf, states[:2], r.right - 2 * 17, r.y + 2, size=15, gap=2, limit=2,
                                        center=False)
                    self.icon_tips += [(ir, st[3]) for ir, st in zip(rects, states)]
            y += row
        if scene.phase == "deploy":
            self._draw_scout_compact(surf, scene, rt)
        else:
            self._draw_enemy_compact(surf, scene, rt)
        self._draw_icon_tip(surf, scene)

    def _draw_enemy_compact(self, surf, scene, rt):
        foes = [u for u in scene.combat.fighters(ENEMY) if not u.hidden]
        head = pygame.Rect(rt.x, rt.y, rt.w, 26)
        self.toggle_rect = head
        if self.enemies_collapsed:
            self.enemy_rects = []
            self._glass(surf, head)
            T.text(surf, f"Враги ({len(foes)})  ▸ показать", (head.x + 10, head.y + 5), 14, T.TEXT_DIM, True)
            return
        rows = min(len(foes), self.RT_ROWS)
        panel = pygame.Rect(rt.x, rt.y, rt.w, 32 + 24 * rows + (14 if len(foes) > rows else 0))
        self._glass(surf, panel, 185)
        T.text(surf, f"Враги ({len(foes)})", (rt.x + 10, rt.y + 6), 14, T.TEXT_DIM, True)
        T.text(surf, "свернуть", (rt.right - 64, rt.y + 8), 12, T.TEXT_DIM)
        self._draw_enemies(surf, scene, panel, rt.y + 4, panel.bottom - 2, header=False, compact=True)

    def _draw_scout_compact(self, surf, scene, rt):
        """Разведка в бою сюжета/экспедиции: группы врагов коротко (подробности — в подсказках)."""
        self.toggle_rect = None
        groups, hidden = {}, 0
        for u in scene.combat.units:
            if u.obj or u.team == PLAYER:
                continue
            if u.hidden:
                hidden += 1
            else:
                groups.setdefault(u.proto_id, []).append(u)
        lines = len(groups) + (1 if hidden else 0)
        panel = pygame.Rect(rt.x, rt.y, rt.w, min(rt.h, 34 + 34 * lines))
        self._glass(surf, panel, 190)
        T.text(surf, "Разведка", (rt.x + 10, rt.y + 6), 14, (120, 255, 140), True)
        y = rt.y + 28
        for units in list(groups.values())[:self.RT_ROWS - 1]:
            u = units[0]
            pygame.draw.circle(surf, u.color, (rt.x + 18, y + 12), 10)
            pygame.draw.circle(surf, T.TEAM_ENEMY, (rt.x + 18, y + 12), 10, 2)
            T.text(surf, u.label, (rt.x + 18, y + 12), 11, (255, 255, 255), True, center=True, shadow=True)
            count = f" ×{len(units)}" if len(units) > 1 else ""
            T.text(surf, fit(f"{u.name}{count}", 14, rt.w - 50), (rt.x + 34, y), 14, T.TEXT, True)
            T.text(surf, fit(self.role_name(u.proto), 12, rt.w - 50), (rt.x + 34, y + 17), 12, T.TEXT_DIM)
            y += 34
        if hidden:
            T.text(surf, f"Туман скрывает ещё {hidden}", (rt.x + 10, y + 2), 13, (190, 200, 230), True)

    def live_stats(self, u):
        """Статы героя прямо сейчас — со всеми бафами и состояниями боя: [(подпись, значение, цвет)]."""
        c = self.combat
        p = u.proto
        sc = (p.get("scale") or {}).get("basic", 1.0)
        atk = u.atk_damage * u.buff("atk_mult", 1.0) * c.blood_mult(u) * sc
        crit_m = p.get("crit_mult", 1.75)
        cd = u.atk_cd * u.slow_mult(c.tags) * u.buff("atk_speed", 1.0)
        taken = u.buff("dmg_taken", 1.0) * u.buff("exposed", 1.0)
        out = [("Здоровье", f"{max(0, u.hp)} / {u.max_hp}" + (f"  + щит {u.shield}" if u.shield > 0 else ""),
                (120, 230, 130)),
               ("Атака", f"{atk:.0f}  (крит {atk * crit_m:.0f})", (255, 190, 130)),
               ("Скорость атаки", f"раз в {cd:.2f} с", T.TEXT),
               ("Дальность", f"{c.reach(u)}", T.TEXT),
               ("Сила навыков", f"×{u.power:.2f}", (190, 170, 255)),
               ("Крит", f"{p.get('crit', 0) * 100:.0f}%  ×{crit_m:.2f}", T.TEXT),
               ("Уклонение", f"{p.get('dodge', 0) * 100:.0f}%", T.TEXT),
               ("Броня", f"{u.total_armor():.1f}", T.TEXT),
               ("AP", f"{u.ap} / {u.ap_max}  (+1 за {u.ap_regen:.1f} с)", T.AP_COLOR)]
        if abs(taken - 1.0) > 0.01:
            out.append(("Получаемый урон", f"×{taken:.2f}", (255, 140, 120) if taken > 1 else (130, 230, 160)))
        if u.lifesteal:
            out.append(("Вампиризм", f"{u.lifesteal * 100:.0f}%", T.TEXT))
        names = {"burning": "горящим", "wet": "мокрым", "cold": "замёрзшим", "dot": "отравленным", "charged": "заряженным"}
        for tg, k in (p.get("dmg_vs") or {}).items():
            out.append((f"Урон по {names.get(tg, tg)}", f"×{k:.2f}", (255, 200, 120)))
        if p.get("reaction_mult"):
            out.append(("Реакции героя", f"×{p['reaction_mult']:.2f}", (255, 200, 120)))
        return out

    def full_stats(self, u):
        """Все числа юнита для карточки: живые статы, шаг и сопротивления."""
        out = list(self.live_stats(u))
        out.append(("Шаг", f"{u.move_time:.2f} с/клетка", T.TEXT))
        resist = [f"{tag} ×{v:.2f}" for tag, v in sorted(u.resist.items()) if abs(v - 1.0) > 0.01]
        if resist:
            out.append(("Сопротивления", ", ".join(resist), (175, 205, 255)))
        return out

    def _draw_stats_panel(self, surf, scene, u):
        """Панель C: статы со всеми бафами, состояния и навыки — числа сейчас."""
        rows = self.live_stats(u)
        states = IC.unit_states(u, self.data, self.combat)
        skills = [(u.skill_defs[sid], ST.skill_values(u.proto, u.skill_defs[sid], u.power)) for sid in u.skills]
        h = 54 + len(rows) * 20 + (24 + 18 * len(states) if states else 0) + 24 + 18 * len(skills) + 30
        r = pygame.Rect(RIGHT_X - 350, PANEL_Y, 336, h)
        if self.simple:                               # панель статов — слева сверху (поверх поля, по кнопке C)
            r.topleft = (16, 70)
        box = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(box, (14, 16, 22, 236), box.get_rect(), border_radius=10)
        pygame.draw.rect(box, (120, 140, 180, 255), box.get_rect(), 2, border_radius=10)
        surf.blit(box, r)
        lvl = u.proto.get("level")
        T.text(surf, u.name + (f"  · ур. {lvl}" if lvl else ""), (r.x + 14, r.y + 10), 18, T.TEXT, True)
        T.text(surf, "все бафы боя · C — закрыть", (r.x + 14, r.y + 32), 12, T.TEXT_DIM)
        y = r.y + 54
        for k, v, col in rows:
            T.text(surf, k, (r.x + 14, y), 14, T.TEXT_DIM)
            T.text(surf, v, (r.x + 150, y), 14, col, True)
            y += 20
        if states:
            T.text(surf, "Состояния", (r.x + 14, y + 4), 14, T.TEXT, True)
            y += 24
            for st in states:
                T.text(surf, fit(st[3], 13, r.w - 30), (r.x + 20, y), 13, T.TEXT)
                y += 18
        T.text(surf, "Навыки сейчас", (r.x + 14, y + 4), 14, T.TEXT, True)
        y += 24
        for sk, vals in skills:
            v = "  ".join(f"{w} {a}" + (f" (крит {c})" if c else "") for w, a, c in vals[:2]) or "—"
            T.text(surf, fit(f"{sk['name']}: {v}", 13, r.w - 30), (r.x + 20, y), 13, T.TEXT)
            y += 18

    def _draw_hero_tip(self, surf, scene):
        """Наведение на героя в панели отряда — коротко его статы сейчас."""
        if self.stats_open:
            return
        u = next((u for r, u in self.squad_rects if r.collidepoint(scene.mouse)), None)
        if u is None or not u.alive:
            return
        rows = self.live_stats(u)[:6]
        w, h = 300, 34 + len(rows) * 19
        r = pygame.Rect(RIGHT_X - w - 10, max(PANEL_Y, scene.mouse[1] - 20), w, h)
        if self.simple:                               # подсказка — над панелью отряда слева внизу
            r.x, r.y = 16, BOTTOM_Y - h - 8
        pygame.draw.rect(surf, (12, 14, 18), r, border_radius=8)
        pygame.draw.rect(surf, T.PANEL_EDGE, r, 1, border_radius=8)
        T.text(surf, u.name, (r.x + 10, r.y + 8), 15, T.TEXT, True)
        T.text(surf, "C — все статы", (r.right - 100, r.y + 10), 12, T.TEXT_DIM)
        y = r.y + 30
        for k, v, col in rows:
            T.text(surf, k, (r.x + 10, y), 13, T.TEXT_DIM)
            T.text(surf, v, (r.x + 130, y), 13, col, True)
            y += 19

    def _draw_legend(self, surf, panel):
        y = panel.bottom - 120
        pygame.draw.line(surf, T.PANEL_EDGE, (panel.x + 8, y - 4), (panel.right - 8, y - 4))
        T.text(surf, "Реакции тегов", (panel.x + 10, y), 15, T.TEXT_DIM, True)
        y += 22
        for r in self.data.reactions["unit"]:
            a, b = r["tags"]
            x = panel.x + 14
            for tag in (a, b):
                pygame.draw.circle(surf, self.tag_color(tag), (x, y + 9), 8)
                T.text(surf, self.data.tags[tag]["short"], (x, y + 9), 11, (10, 10, 10), True, center=True)
                x += 20
            T.text(surf, f"{r['name']}: {r['desc']}", (x + 2, y), 13, T.TEXT)
            y += 22

    def _draw_bottom(self, surf, scene):
        self._skill_tip = None
        self._tip_mouse = scene.mouse
        if self._skill_tip_box and not self._skill_tip_box.collidepoint(scene.mouse):
            self._skill_tip_keep = None
        if self._skill_tip_keep and self._skill_tip_box and self._skill_tip_box.collidepoint(scene.mouse):
            self._skill_tip = self._skill_tip_keep
        panel = pygame.Rect(T.GRID_X, BOTTOM_Y, T.GRID_W, T.SCREEN_H - BOTTOM_Y - 16)
        if self.simple:                               # слева от неё — панель отряда
            panel = pygame.Rect(16 + self.SQ_W + 10, BOTTOM_Y, T.SCREEN_W - 42 - self.SQ_W, panel.h)
        self.skill_rects = []
        self.auto_rects = []
        self.queue_rects = []
        self.prio_rect = None
        u = scene.selected
        if not u:
            if self.simple:
                return
            pygame.draw.rect(surf, T.PANEL, panel, border_radius=8)
            T.text(surf, "Выберите юнита: клик по нему, Tab или 1–4.", (panel.x + 16, panel.y + 16), 18, T.TEXT_DIM)
            return
        tint = self.tint(u)                           # панель героя — в цвете его класса
        T.frame(surf, panel, 245, accent=tint["accent"], corner=tint["accent"], fill=tint["fill"])
        x, y = panel.x + 14, panel.y + 10
        lvl = u.proto.get("level", 1)
        who = self.names.get(u.proto_id) if u.team == PLAYER else None
        T.text(surf, (f"{who} · {u.name}" if who else u.name) + (f"  ·  ур. {lvl}" if lvl > 1 else ""), (x, y), 22,
               T.TEXT, True)
        y += 32
        T.text(surf, f"HP {u.hp}/{u.max_hp}   броня {u.total_armor()}", (x, y), 15, T.TEXT)
        y += 20
        atk = u.atk_damage * (u.proto.get("scale") or {}).get("basic", 1.0)
        T.text(surf, f"Атака {atk:.0f}, дальность {u.atk_range}, раз в {u.atk_cd:.2f}с", (x, y), 14, T.TEXT_DIM)
        y += 22
        if u.ap_max:
            R = getattr(self.combat, "rounds", None)
            if R:                                      # раунды: вместо AP — навык раунда
                T.text(surf, "Навык раунда: " + ("потрачен" if u.round_lock else "готов"), (x, y), 15,
                       (150, 120, 100) if u.round_lock else T.AP_COLOR, True)
            else:
                T.text(surf, f"AP {u.ap}/{u.ap_max}  (+1 за {u.ap_regen:g}с)", (x, y), 15, T.AP_COLOR, True)
            y += 20
        gc = self.gauge_color(u)
        core = (u.passive or {}).get("core")
        if u.gauge:
            T.text(surf, f"{u.gauge['name']} {u.pp}/{u.pp_max}", (x, y), 15, gc, True)
            T.text(surf, fit(u.gauge["desc"], 12, 236 - T.font(15, True).size(f"{u.gauge['name']} 0/0")[0] - 10),
                   (x + T.font(15, True).size(f"{u.gauge['name']} {u.pp}/{u.pp_max}")[0] + 8, y + 2), 12, T.TEXT_DIM)
            y += 22
        elif u.pp_max:
            T.text(surf, f"PP {u.pp}/{u.pp_max}  (+1 за {u.pp_regen:g}с)", (x, y), 15, gc, True)
            y += 22
        if core == "notes":                            # бард: последние ноты и известные мелодии
            T.text(surf, "Ноты: " + (" ".join(u.notes) if u.notes else "—"), (x, y), 15, (255, 190, 230), True)
            y += 18
            mel = kit.known_melodies(self.combat, u)
            for k in range(0, min(len(mel), 6), 2):        # мелодии в два столбца
                for j, sid in enumerate(mel[k:k + 2]):
                    sk = self.data.skills[sid]
                    T.text(surf, fit(f"{sk['melody']} {sk['name']}", 12, 116), (x + j * 120, y), 12, T.TEXT_DIM)
                y += 14
        elif core:
            p = u.passive
            T.text(surf, p["name"], (x, y), 13, gc, True)
            y += 16
            for line in T.wrap(p["desc"], 12, 236)[:3]:
                T.text(surf, line, (x, y), 12, T.TEXT_DIM)
                y += 14
        if u.passive and not core:
            p = u.passive
            ready = u.pp >= p["pp"]
            T.text(surf, f"{p['name']} — {'готов' if ready else 'копится'}", (x, y), 13,
                   gc if ready else T.TEXT_DIM, True)
            y += 16
            for line in T.wrap(p["desc"].replace("PP", self.gauge_name(u)), 13, 230)[:2]:
                T.text(surf, line, (x, y), 13, gc if ready else T.TEXT_DIM)
                y += 16

        cx = panel.x + 262
        cards = [i for i, s in enumerate(u.skills) if not u.skill_defs[s].get("mech")]   # механика — кнопкой выше
        n = max(1, len(cards))
        compact = n > 4
        cw = max(48, (panel.right - cx - 10 - (n - 1) * 8) // n)
        for slot, i in enumerate(cards):
            sid = u.skills[i]
            sk = u.skill_defs[sid]
            r = pygame.Rect(cx + slot * (cw + 8), panel.y + 10, cw, panel.h - 20)
            self.skill_rects.append((r, i))
            active = scene.targeting == sid
            ult = bool(sk.get("ult"))
            cd = u.cooldowns.get(sid, 0)
            ok_ap = u.ap >= sk["ap"]
            R = getattr(self.combat, "rounds", None) if self.combat else None
            if R:                                      # раунды: откат в раундах, навык раунда, заряды на день
                cd = R.rounds_left(u, sid) if sid in u.cooldowns else 0
                ok_ap = not (u.round_lock and R.locks(u, sk)) and u.day_charges.get(sid, 1) > 0
            T.frame(surf, r, 245, accent=T.SELECT if active else (tint["accent"] if ult else tint["dim"]), corners=ult,
                    fill=tint["hot"] if active else (T.mix(tint["fill"], tint["accent"], 0.08) if ult else tint["fill"]),
                    corner=tint["accent"])
            key = SKILL_KEYS[i] if i < len(SKILL_KEYS) else str(i + 1)
            T.badge(surf, key, (r.x + 16, r.y + 17), 15, bg=tint["accent"] if ok_ap and cd <= 0 else tint["dim"])
            tag = next((e.get("tag") for e in sk["effects"] if e.get("tag")), None)
            if tag:                                       # стихия навыка — цветная капля в углу
                pygame.draw.circle(surf, (12, 8, 6), (r.right - 14, r.y + 16), 8)
                pygame.draw.circle(surf, self.tag_color(tag), (r.right - 14, r.y + 16), 6)
            name_w = cw - 58 if tag else cw - 40
            for j, line in enumerate(T.wrap(sk["name"], 16, name_w, True)[:2]):
                T.text(surf, line, (r.x + 34, r.y + 8 + j * 18), 16, T.TEXT, True)
            info_y = r.y + 48
            lead = 13 * max(1, min(sk["ap"], 6))
            if R:
                if sid in u.day_charges:
                    top = (u.proto.get("day_max") or {}).get(sid, u.day_charges[sid])
                    lab = f"заряды {u.day_charges[sid]}/{top}"
                    col = (255, 200, 120) if u.day_charges[sid] > 0 else (200, 90, 80)
                elif R.locks(u, sk):
                    lab, col = ("навык раунда", T.AP_COLOR) if ok_ap else ("раунд потрачен", (150, 120, 100))
                else:
                    lab, col = "свободно", T.TEXT_DIM
                T.text(surf, lab, (r.x + 10, info_y), 12, col, True)
                lead = T.font(12, True).size(lab)[0] + 2
            else:
                for k in range(min(sk["ap"], 6)):              # AP — кружками: хватает ли сейчас
                    cxk = r.x + 14 + k * 13
                    full = k < u.ap
                    pygame.draw.circle(surf, (10, 8, 6), (cxk, info_y + 7), 6)
                    pygame.draw.circle(surf, T.AP_COLOR if full else (70, 60, 52), (cxk, info_y + 7), 5)
                if sk["ap"] == 0:
                    T.text(surf, "без AP", (r.x + 10, info_y), 13, T.TEXT_DIM, True)
            extra = []
            if sk["cast"]:
                extra.append(f"каст {sk['cast']:g}с")
            if sk["range"]:
                extra.append(f"дал. {sk['range']}")
            if R:
                if R.cd_rounds(sk):
                    extra.append(f"кд {R.cd_rounds(sk)} р.")
            elif sk["cooldown"]:
                extra.append(f"кд {sk['cooldown']:g}с")
            T.text(surf, fit(" · ".join(extra), 12, max(20, cw - 22 - lead)),
                   (r.x + 18 + lead, info_y + 1), 12, T.TEXT_DIM)
            vals = ST.skill_values(u.proto, sk, u.power, R.skill_k(u) if R else 1.0)   # раунды: навыки сильнее
            y2 = info_y + 20
            if vals:                                   # чистый урон/лечение навыка (без реакций и бафов)
                what, v, c2 = vals[0]
                txt = f"{what} {v}" + (f" · крит {c2}" if c2 else "")
                T.text(surf, fit(txt, 14, cw - 18), (r.x + 10, y2), 14,
                       (255, 175, 120) if what == "урон" else (140, 235, 165), True)
                y2 += 19
            if sk.get("branch"):
                b, tier = sk["branch"]
                T.text(surf, f"ветка {b}{tier}", (r.x + 10, y2), 12, (255, 160, 100), True)
                y2 += 16
            room = (r.bottom - y2 - (50 if sk.get("ult_cond") else 30)) // 15
            for j, line in enumerate(T.wrap(sk["desc"], 12, cw - 18)[:max(0, min(2, room))]):
                T.text(surf, line, (r.x + 10, y2 + j * 15), 12, T.TEXT_DIM)
            pr = kit.ult_progress(self.combat, u, sk) if sk.get("ult_cond") and self.combat else None
            if pr:
                have, need, what = pr
                bar = pygame.Rect(r.x + 8, r.bottom - 46, r.w - 16, 16)
                pygame.draw.rect(surf, (18, 12, 8), bar, border_radius=4)
                fill = bar.copy()
                fill.w = int(bar.w * have / max(1, need))
                pygame.draw.rect(surf, tint["accent"] if have >= need else tint["dim"], fill, border_radius=4)
                pygame.draw.rect(surf, T.PANEL_EDGE, bar, 1, border_radius=4)
                label = "готов!" if have >= need else f"{what}: {have}/{need}"
                T.text(surf, fit(label, 12, bar.w - 8), bar.center, 12, (30, 20, 8) if have >= need else T.TEXT,
                       True, center=True)
            if cd > 0 and R:                            # раунды: сколько раундов ждать
                self._cooldown_pie(surf, r, min(1.0, cd / max(1, R.cd_rounds(sk))))
                T.text(surf, f"{cd} р.", (r.centerx, r.centery - 4), 22, T.TEXT, True, center=True, shadow=True)
            elif cd > 0:                                # перезарядка — затемнение по кругу, как часы
                total = max(0.01, sk["cooldown"] or cd)
                self._cooldown_pie(surf, r, min(1.0, cd / total))
                T.text(surf, f"{cd:.1f}", (r.centerx, r.centery - 4), 22, T.TEXT, True, center=True, shadow=True)
            if r.collidepoint(scene.mouse):            # описание — во всплывающей подсказке
                self._skill_tip = (r, sk)
                self._skill_tip_keep = (r, sk)
            st = u.autocast.get(sid)
            if st is not None:
                strip = pygame.Rect(r.x + 4, r.bottom - 26, r.w - 8, 22)
                self.auto_rects.append((strip, i))
                on = st["on"]
                pygame.draw.rect(surf, (36, 78, 48) if on else (46, 36, 28), strip, border_radius=5)
                if strip.collidepoint(scene.mouse):
                    pygame.draw.rect(surf, (110, 220, 130) if on else T.PANEL_EDGE, strip, 1, border_radius=5)
                label = fit(AC.setting_label(st, self.data.tags), 12, strip.w - 10)
                T.text(surf, label, strip.center, 12, (200, 255, 210) if on else T.TEXT_DIM, on, center=True)
        self._draw_quivers(surf, scene, u, pygame.Rect(cx, panel.y, panel.right - cx - 10, panel.h))
        self._draw_mech(surf, scene, u, pygame.Rect(cx, panel.y, panel.right - cx - 10, panel.h))
        self._draw_prio(surf, scene, u, panel)
        self._draw_queue_chips(surf, scene, panel)
        tip = getattr(self, "_skill_tip", None)
        if tip:
            self._tip_unit = u
            self._draw_skill_tip(surf, *tip)
            self._skill_tip = None
        ed = scene.editor
        if ed and ed["unit"] is u:
            for r, i in self.skill_rects:
                if i == ed["idx"]:
                    w, h = 340, ed["editor"].height()
                    box = pygame.Rect(min(max(r.centerx - w // 2, T.GRID_X), T.GRID_X + T.GRID_W - w),
                                      BOTTOM_Y - h - 6, w, h)
                    ed["rect"] = box
                    ed["editor"].draw(surf, box, scene.mouse)

    def _draw_quivers(self, surf, scene, u, area):
        """Колчаны лучника — вкладками над его навыками: стрелы по очереди, следующая подсвечена; закрытый слот —
        уровень, на котором откроется. Иконка assets/icons/arrow_<вид>.png (лист Q промптов), иначе — стрела цвета."""
        from sim import story_meta
        if not story_meta.cfg(self.data)["classes"].get(u.proto_id, {}).get("quivers") or u.team != PLAYER:
            return
        arrows = self.data.config.get("arrows", {})
        levels = self.data.config.get("quiver_levels", [1, 6, 11])
        lvl = u.proto.get("level", 1)
        boost = u.proto.get("quiver_boost")
        w, h = min(190, (area.w - 16) // 3), 28
        y = area.y - h - 2
        nxt = u.quivers[u.arrow_i % len(u.quivers)] if u.quivers else None
        tip = None
        for n in range(len(levels)):
            r = pygame.Rect(area.x + n * (w + 8), y, w, h)
            aid = u.quivers[n] if n < len(u.quivers) else None
            a = arrows.get(aid) if aid else None
            col = tuple(a["color"]) if a else (90, 80, 70)
            on = aid is not None and aid == nxt and len(u.quivers) > 0
            pygame.draw.rect(surf, T.mix((22, 16, 12), col, 0.22 if a else 0.05), r, border_radius=6)
            pygame.draw.rect(surf, T.SELECT if on else T.mix(col, (0, 0, 0), 0.35), r, 2 if on else 1,
                             border_radius=6)
            if a:
                self._arrow_icon(surf, aid, col, (r.x + 4, r.y + 3), 22)
                label = a["name"].replace(" стрелы", "")
                T.text(surf, fit(label, 13, w - 52), (r.x + 30, r.y + 6), 13, T.TEXT if on else col, True)
                if on:
                    T.text(surf, "»", (r.right - 14, r.y + 5), 15, T.SELECT, True)
                if r.collidepoint(scene.mouse):
                    tip = (r, [(a["name"] + ("  (усилены ×1.5)" if boost else ""), col), (a["desc"], T.TEXT),
                               ("Стрелы колчанов чередуются: каждый выстрел — следующая", T.TEXT_DIM)])
            else:
                T.text(surf, fit(f"колчан: с {levels[n]} ур." if lvl < levels[n] else "колчан не выбран",
                                 12, w - 12), (r.x + 8, r.y + 7), 12, T.TEXT_DIM)
        if tip:
            r, lines = tip
            bw = max(T.font(13).size(s)[0] for s, _ in lines) + 20
            box = pygame.Rect(min(r.x, T.SCREEN_W - bw - 8), r.y - 12 - 20 * len(lines), bw, 20 * len(lines) + 8)
            pygame.draw.rect(surf, (14, 12, 10), box, border_radius=6)
            pygame.draw.rect(surf, T.PANEL_EDGE, box, 1, border_radius=6)
            for k, (s, c) in enumerate(lines):
                T.text(surf, s, (box.x + 10, box.y + 5 + k * 20), 13, c, k == 0)

    def _draw_mech(self, surf, scene, u, area):
        """Кнопка механики класса (F) над навыками: Фитиль подрывника — сколько зарядов на поле, автокаст."""
        mi = next((i for i, s in enumerate(u.skills) if u.skill_defs[s].get("mech")), None)
        if mi is None or u.team != PLAYER:
            return
        sid = u.skills[mi]
        sk = u.skill_defs[sid]
        tint = self.tint(u)
        n = kit.LIVE["charges"](self.combat, u) if self.combat else 0
        r = pygame.Rect(area.x, area.y - 32, min(330, area.w), 30)
        self.skill_rects.append((r, mi))
        hot = r.collidepoint(scene.mouse)
        ready = n > 0
        T.frame(surf, r, 245, accent=tint["accent"] if ready else tint["dim"], corners=False,
                fill=T.mix(tint["fill"], tint["accent"], 0.18 if hot else 0.06))
        T.badge(surf, "F", (r.x + 14, r.centery), 14, bg=tint["accent"] if ready else tint["dim"])
        T.text(surf, f"{sk['name']}  ·  зарядов: {n}", (r.x + 30, r.y + 6), 15, T.TEXT if ready else T.TEXT_DIM, True)
        st = u.autocast.get(sid)
        if st is not None:
            lab = fit(AC.setting_label(st, self.data.tags), 12, 130)
            T.text(surf, lab, (r.right - 8 - T.font(12, st["on"]).size(lab)[0], r.y + 8), 12,
                   (200, 255, 210) if st["on"] else T.TEXT_DIM, st["on"])
        if hot:
            self._skill_tip = (r, sk)

    def _draw_prio(self, surf, scene, u, panel):
        """Кнопка «Приоритет (P)» над навыками справа и сама панель приоритета автокаста, когда открыта."""
        self.prio_rect = None
        if u.team != PLAYER or not hasattr(scene, "prio"):
            return
        r = pygame.Rect(panel.right - 196, panel.y - 32, 186, 30)
        self.prio_rect = r
        hot = r.collidepoint(scene.mouse)
        T.frame(surf, r, 245, accent=(240, 200, 110) if (hot or scene.prio_open) else T.PANEL_EDGE, corners=False,
                fill=(60, 46, 32) if hot or scene.prio_open else (36, 28, 22))
        T.text(surf, "Приоритет (P)", r.center, 14, (240, 200, 110), True, center=True)
        if scene.prio_open:
            p = scene.prio
            p.set_source(u.skill_defs, u.autocast, u.ac_order, u.ac_reserve)
            h = p.height()
            p.rect = pygame.Rect(panel.right - 470, max(70, panel.y - 40 - h), 460, h)
            p.mouse = scene.mouse
            p.draw(surf, f"Приоритет автокаста: {self.names.get(u.proto_id) or u.name}")

    _ARROW_ICONS = {}

    def _arrow_icon(self, surf, aid, col, pos, size):
        key = (aid, size)
        if key not in self._ARROW_ICONS:
            import os
            path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons",
                                f"arrow_{aid}.png")
            img = None
            if os.path.exists(path):
                try:
                    img = pygame.transform.scale(pygame.image.load(path), (size, size))
                except pygame.error:
                    img = None
            if img is None:                           # заглушка: стрела по диагонали цвета колчана
                img = pygame.Surface((size, size), pygame.SRCALPHA)
                s = size
                pygame.draw.line(img, (230, 215, 180), (3, s - 4), (s - 6, 5), 2)
                pygame.draw.polygon(img, col, [(s - 2, 1), (s - 10, 4), (s - 5, 9)])
                pygame.draw.line(img, col, (3, s - 4), (2, s - 10), 2)
                pygame.draw.line(img, col, (3, s - 4), (9, s - 3), 2)
            self._ARROW_ICONS[key] = img
        surf.blit(self._ARROW_ICONS[key], pos)

    def _cooldown_pie(self, surf, r, k):
        """Затемнение карточки сектором: k — доля оставшейся перезарядки (1 — только начата)."""
        shade = pygame.Surface(r.size, pygame.SRCALPHA)
        cx, cy = r.w / 2, r.h / 2
        rad = math.hypot(cx, cy) + 2
        pts = [(cx, cy)]
        n = max(2, int(48 * k))
        for j in range(n + 1):
            a = -math.pi / 2 + math.tau * (1 - k) + math.tau * k * j / n
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        if len(pts) >= 3:
            pygame.draw.polygon(shade, (0, 0, 0, 150), pts)
        mask = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=7)
        shade.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        surf.blit(shade, r)

    def _draw_skill_tip(self, surf, r, sk):
        u = getattr(self, "_tip_unit", None)
        scale = ST.skill_scale_text(u.proto, sk) if u is not None else None
        effect_line = GL.effect_line(sk, self.data)
        text = sk.get("desc", "") + (("\n" + scale) if scale else "") + (("\n" + effect_line) if effect_line else "")
        lines = [line for part in text.split("\n") for line in T.wrap(part, 14, 300)]
        h = 30 + 18 * len(lines)
        box = pygame.Rect(min(max(r.centerx - 160, 8), T.SCREEN_W - 328), BOTTOM_Y - h - 40, 320, h)
        tint = self.tint(u) if u else {"accent": T.AMBER}
        T.frame(surf, box, 248, accent=tint["accent"], corner=tint["accent"])
        T.text(surf, sk["name"], (box.x + 12, box.y + 7), 15, tint["accent"], True)
        _h, links = GL.draw(surf, text, (box.x + 12, box.y + 27), 14, box.w - 24, self.glossary)
        self._skill_tip_box = box
        self._skill_tip_links = links
        for lr, key in links:
            if lr.collidepoint(self._tip_mouse) and key in self.glossary:
                name, desc, col = self.glossary[key]
                tw = 300
                th = 32 + 18 * len(T.wrap(desc, 13, tw - 20))
                tip = pygame.Rect(min(box.right + 8, T.SCREEN_W - tw - 8),
                                  max(8, box.y - th - 6), tw, th)
                T.frame(surf, tip, 248, accent=col)
                T.text(surf, name, (tip.x + 10, tip.y + 7), 15, col, True)
                for j, ln in enumerate(T.wrap(desc, 13, tw - 20)):
                    T.text(surf, ln, (tip.x + 10, tip.y + 26 + j * 17), 13, T.TEXT)
                break

    # ---------- очередь действий (Shift) ----------

    def queue_items(self, u):
        """Текущий приказ и очередь героя: [(вид, подпись, точка-цель, из очереди?)]."""
        out = []
        for k, o in enumerate(([u.order] if u.order else []) + list(u.queue)):
            t = o["type"]
            if t == "move":
                out.append(("move", "шаг", o["cell"], k > 0 or bool(u.queue) and k > 0))
            elif t == "path":
                out.append(("move", "путь", o["cells"][-1] if o["cells"] else u.cell, False))
            elif t == "attack":
                out.append(("attack", "атака", o["target"], k > 0))
            elif t == "skill":
                sk = u.skill_defs.get(o["skill"], {})
                key = SKILL_KEYS[u.skills.index(o["skill"])] if o["skill"] in u.skills else "·"
                out.append(("skill", f"{key} {sk.get('name', o['skill'])}", o["target"], k > 0))
        return out

    def _queue_point(self, tgt):
        if hasattr(tgt, "cell"):
            return self.cam(self.feet_pos(tgt))
        return self.cam(T.cell_feet(tuple(tgt)))

    def _draw_queue_marks(self, surf, scene):
        """Номера шагов очереди на поле — у выделенных героев."""
        for u in [v for v in getattr(scene, "selected_units", []) or [] if v.alive]:
            items = self.queue_items(u)
            if len(items) < 2 and not u.queue:
                continue
            prev = self.cam(self.feet_pos(u))
            for n, (kind, _, tgt, _) in enumerate(items, 1):
                pt = self._queue_point(tgt)
                col = {"move": T.TEAM_PLAYER, "attack": T.TEAM_ENEMY, "skill": T.AMBER}[kind]
                pygame.draw.line(surf, T.mix(col, (0, 0, 0), 0.2), prev, pt, 2)
                T.badge(surf, str(n), (pt[0], pt[1] - 10), 12, bg=col, r=9)
                prev = pt

    def _draw_queue_chips(self, surf, scene, panel):
        """Над панелью навыков: значки очереди выделенного героя (ПКМ по значку — убрать шаг)."""
        self.queue_rects = []
        u = scene.selected
        if not u or u.team != PLAYER or not u.queue:
            return
        items = self.queue_items(u)
        x, y = panel.x + 262, panel.y - 30
        T.text(surf, "Очередь:", (x, y + 5), 13, T.AMBER, True, shadow=True)
        x += 70
        for n, (kind, label, _, queued) in enumerate(items):
            col = {"move": T.TEAM_PLAYER, "attack": T.TEAM_ENEMY, "skill": T.AMBER}[kind]
            w = T.font(13, True).size(label)[0] + 30
            r = pygame.Rect(x, y, w, 24)
            T.frame(surf, r, 235, accent=col, corners=False, radius=6)
            T.badge(surf, str(n + 1), (r.x + 11, r.centery), 11, bg=col, r=8)
            T.text(surf, label, (r.x + 22, r.y + 4), 13, T.TEXT, True)
            if n > 0 or u.order is None:
                self.queue_rects.append((r, n - (1 if u.order else 0)))
            x += w + 6
            if x > T.SCREEN_W - 120:
                break
        T.text(surf, "Shift — в очередь · ПКМ по шагу — убрать · Esc — очистить", (x + 6, y + 5), 12, T.TEXT_DIM,
               shadow=True)

    def queue_hit(self, pos, scene):
        """ПКМ по значку очереди — убрать этот шаг."""
        u = scene.selected
        for r, idx in getattr(self, "queue_rects", []):
            if r.collidepoint(pos) and u is not None and 0 <= idx < len(u.queue):
                u.queue.pop(idx)
                return True
        return False

    def _draw_result(self, surf, result, scene):
        shade = pygame.Surface((T.SCREEN_W, T.SCREEN_H), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        surf.blit(shade, (0, 0))
        win = result == "victory"
        cx = T.GRID_X + T.GRID_W // 2
        T.text(surf, "ПОБЕДА" if win else "ПОРАЖЕНИЕ", (cx, 280), 64, (120, 230, 120) if win else (240, 90, 80), True,
               center=True, shadow=True)
        hint = "Enter — продолжить" if scene.run_mode else "R — переиграть (с расстановки)    N — следующий бой"
        T.text(surf, hint, (cx, 350), 22, T.TEXT, center=True, shadow=True)
