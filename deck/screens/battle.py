import math
import random
import pygame
from sim.combat import ENEMY
from sim.grid import cheb
from ui import settings
from ui import projection as P
from ui import theme as T
from ui.battle_view import FR, BattleView, Fx
from ui.elf_stars import Constellation
from ui.field_life import FieldLife
from ui.vfx_textures import make_textures
from .. import cardface as CF
from .. import elf_ui as ELF
from .. import hero_menu_art as HM
from .. import hero_resources as HR
from .. import gfx as G
from .. import model as M
from .. import skin as SK
from ..battle import BallistaShot
from ..elf_flight import FaeFlight
from ..hints import Hints, Plain
from ..idols import MEANING_ICON, SPEC, IdolCast
from ..terrain import Ground
from ..relic_choice import RelicChoice
from ..hand import HandView, Sprite as HandSprite
from .rendering import (
    CW, CH, wide_layout, HOLD_T, INTENT_COL, wrap, _EYE_CACHE, dim, Inspector, Bag, button,
)


class BattleScreen:
    """Бой: поле, рука, намерения, журнал."""

    PLANT_BLOOM_TIME = .62
    draw_pile_label = "колода"
    show_journal = True

    def __init__(self, game, battle):
        self.game = game
        self.b = battle
        self.shown_energy = ELF.energy_fraction(battle.energy, battle.max_energy)
        self.shown_heat = battle.hero.ds.get("heat", 0)
        self.shown_steps = float(battle.walk_left)
        self.W, self.H = T.SCREEN_W, T.SCREEN_H
        self._fit_w = 0
        self.combat = battle.c
        self.view = BattleView(game.gd)
        self.view.unit_sizes = True
        self.view.simple = True
        self.view.hero_scale = 1.0
        self.view.num_boost, self.view.num_dy = 6, -34    # цифры урона крупнее и всплывают от фигурки, не под табличкой
        self.view.poison_series = True                    # яд — серией из до 20 коротких ударов
        self.view.reset(self.combat, foreground=9)
        self.fit_board()
        self._light_props()
        self.life = FieldLife(random.randrange(1 << 30))  # своё зерно: случайность забега не трогаем
        from ..terrain import theme_of
        if theme_of(self.combat) == "swamp":              # трава, живность, облака болота — только на болоте
            self.life.setup(self.view, self.combat)
        self.view.life = self.life
        self.view.crisp = True                           # подсказки и кольца у ног — чётким слоем (deck/hints.py)
        self.hints = Hints()
        self.garden_rows = []
        self._state_cache = {}                           # состояние карт: can_play/цель не считаются по 3 раза
        self._state_sig = None
        self._panel_cache = {}                           # верх/бок/механика: меняются редко — не рисуем каждый кадр
        self._warm_i = 0                                 # лица карт под мышью собираем заранее, по одному за кадр
        self._warm_zoom = 1
        self._ui_bg_surf = None                          # фон интерфейса (панели + рука) для кадров без наведения
        self._ui_bg_key = None
        self.ui_self_cleared = True                      # слой ui чистит и рисует сама сцена (не каждый кадр)
        self.ui_dirty = True
        self.ui_static_dirty = True
        self._gpu_static_key = None
        self.units_dirty = True                          # на кадре интерфейса мир можно не перерисовывать
        self._units_ready = False
        self._ui_t = -1.0
        self._ui_mouse = None
        self._ui_sig = None
        self.plant_blooms = []
        self.fae_actor = battle.fae_actor()
        self.fae_flight = FaeFlight(self.fae_actor.ds["fae"]) if self.fae_actor is not None else None
        self.elf_energy = battle.garden is not None
        self.ground = Ground()                           # земля: HD-пиксель с рельефом (deck/terrain.py)
        self.ground.prepare(self.combat, self.view.painter)
        self._world_src = None                           # что уже лежит в мировом слое (для OpenGL-загрузки)
        self._world_size = None
        self._world_decor = None
        self.world_dirty = True
        self.view.height_at = self.ground.height_at      # декор, трава, вороны — на буграх
        if self.life.ready:                               # сразу посчитать траву: первый кадр боя без рывка
            self.life.prepare(self.view)
        self.phase = "battle"
        self.selected = battle.hero
        self.selected_units = [battle.hero]
        self.targeting = None
        self.hover_cell = None
        self.dragging = False
        self.picked = None
        self.mouse = (0, 0)
        self.paused = False
        self.slowmo = False
        self.pick = None
        self.job = None
        self.wait = 0.0
        self.wait_for_hand_discard = False
        self.chain_show = None             # карта, которую Цепочка играет сама: крупный показ
        self.chain_t = 0.0
        self.chain_dur = 0.0
        self.chain_pick = None             # (карта, режим): Цепочка ждёт выбора цели игроком
        self.chain_send = None
        self.chain_send_ready = False
        self.relic_choice = None
        self.relic_choice_offset = 0
        self.relic_choice_hits = []
        self.sel = None                    # (карта, режим): выбрана кликом или тянется
        self._active_units = None          # кэш активных (выбран/наведён/цель) юнитов на кадр
        self.hand_picks = []
        self.press = None                  # (карта, кнопка, точка) — нажали на карту, ещё не ясно: клик или тяга
        self.press_t = 0.0                 # сколько держат нажатой без движения
        self.inspect = None                # Inspector: удержание или закреплённое чтение (Shift)
        self.discard_pick = []             # Адажио: выбранные в руке карты для сброса
        self.pick = None                   # подошли на клетку, а рядом несколько врагов: (карта, сторона, клетка, враги)
        self.shot_pick = None               # цель залпа выбрана, ждём выбор орудия
        self.prayer = None                 # Жрец: свиток на статуе, ждём цель — (карта, статуя, варианты)
        self.drag = False                  # карту тянут мышью
        self.end_rect = pygame.Rect(T.SCREEN_W - 200, T.SCREEN_H - 70, 180, 50)
        self.hand_area = pygame.Rect(150, T.SCREEN_H - CH - 26, T.SCREEN_W - 150 - 230, CH + 26)
        self.deck_pile_rect = None
        self.discard_pile_rect = None
        self._card_scale = 1.0
        self.hv = HandView((CW, CH), (60, T.SCREEN_H - 30), (T.SCREEN_W - 240, T.SCREEN_H - 40))
        self.hv.face = self.card_face
        self.hv.face_tilt = lambda c, st, tilt, zoom=1.0: CF.face(c, *st, tilt=tilt, width=self.face_w(zoom), inverted=True)
        self._S = 1.0                      # масштаб окна (холста) — лица карт рисуются под него
        self.hv.glow = lambda c, st: bool(st[4]) and st[0]   # условие выполнено и основное играется
        self.hv.lead_glow = lambda c, st: c.uid in getattr(self.b, "lead_discounts", ())  # «Наведение»: скидка
        self.hv.back = CF.back(battle.run.hero_id) if hasattr(battle.run, "hero_id") else None
        self.zone_t = 0.0
        self.toast = None
        self.merge = None                  # текущая анимация сборки оружия
        self.merge_queue = []               # подготовленные следующие сборки
        self.merge_deferred = []            # ввод, отложенный до конца сборки
        self.attach_show = None            # (карта-прививка, имя хоста, сколько секунд показывать)
        self.intro_t = 0.0                 # заставка до готовой земли
        self._intro_frames = 0
        self.shown_t = None                # когда бой проявился
        self.help_open = False             # справка по управлению (? / H / F1)
        self.bag = Bag()                   # сумка предметов (I или клик по значкам)
        from ui import settings
        self.ui_hidden = bool(settings.SETTINGS.get("descent_hide_ui", False))
        try:                                           # базовые лица руки — заранее: иначе арт грузится посреди боя
            for c in self.b.hand:
                self.hv.face(c, self.state_of(c), 1.0)
        except Exception:
            pass   # Tab: только карты, энергия, намерения
        self.log_open = False              # журнал в панели героя (L)
        self._state_tips = []

    def _light_props(self):
        """Декор вокруг доски без старой пиксельной карты земли (её здесь не рисуют — земля своя, deck/terrain):
        только расстановка по рельефу клеток — вход в бой без лишней секунды."""
        pr = self.view.painter
        cache = {}
        tmc = {}
        raw = pr._terrain_map

        def terrain_map(combat):                          # рельеф клеток — заново, только если он поменялся
            key = tuple(c.base_terrain if c.terrain == "ice_floor" and c.base_terrain else c.terrain
                        for c in combat.grid.cells.values())
            if tmc.get("key") != key:
                tmc["key"], tmc["val"] = key, raw(combat)
            return tmc["val"]
        pr._terrain_map = terrain_map

        def props(combat):
            tm, names = pr._terrain_map(combat)
            key = tm.tobytes()
            if key not in cache:
                cache.clear()
                cache[key] = pr._place_props(combat, tm, names, pr.style(combat), pr.palette(combat))
            return cache[key]
        pr.props = props

    def fit_board(self):
        """Доска — между боковыми панелями и над рукой: карты в покое не закрывают поле."""
        P.fit(158, 92, self.W - 278, self.H - getattr(getattr(self, "hv", None), "ch", CH) - 18,
              avoid=[(self.W - 262, 14, 248, 250)])
        self.view._ground = None

    def relayout(self, w, h):
        """Широкий экран: поле — в центре, панели — в боковых полях, рука — во всю ширину."""
        if w == self.W and h == self.H and self._fit_w == w:
            return
        self.W, self.H = w, h
        self.view.fx_bounds = (0, 0, w, h)
        self.end_rect = pygame.Rect(w - 200, h - 70, 180, 50)
        scale = 1.12 if w >= 1500 else 1.0
        if scale != self._card_scale:
            self._card_scale = scale
            self.hv.cw, self.hv.ch = round(CW * scale), round(CH * scale)
            self.hv.cache.clear()
        self.hand_area = pygame.Rect(220, h - self.hv.ch - 26, w - 220 - 260, self.hv.ch + 26)
        self.hv.draw_pos = (60, h - 30)
        self.hv.discard_pos = (w - 240, h - 40)
        self.fit_board()
        self._fit_w = w

    # ---------- такт ----------

    @property
    def busy(self):
        return self.job is not None or self.b.pending_discard > 0 or self.merge is not None

    def run_job(self, gen):
        self.job = gen
        self.wait = 0.0
        self.wait_for_hand_discard = False

    ANIM = 0.85                                        # всё, что показывает бой, — чуть медленнее (плавнее)

    def update(self, dt):
        self.intro_t += dt
        if not self.ready():                           # заставка: земля ещё строится — бой стоит
            return
        if not self.b.pending_discard and self.discard_pick:
            self.discard_pick = []
        real = dt
        dt = dt * self.ANIM
        if self.chain_show is not None:
            self.chain_t += real
            if self.chain_t >= self.chain_dur:
                self.chain_show = None
        over = {}
        for u in self.combat.units:                 # шаги фигурок: бой реального времени здесь не идёт
            if u.move_t < 1.0:
                nt = u.move_t + dt / max(0.01, u.move_dur)
                if nt >= 1.0:                       # остаток кадра — следующему шагу (без запинки)
                    over[u.id] = (nt - 1.0) * u.move_dur
                u.move_t = min(1.0, nt)
        moving = any(u.move_t < 1.0 for u in self.combat.units if u.alive)
        discarding = self.wait_for_hand_discard and bool(self.hv.flying)
        if self.job is not None and not (moving or discarding) and self.chain_pick is None and self.relic_choice is None:
            self.wait_for_hand_discard = False
            self.wait -= dt
            if self.wait <= 0:
                try:
                    if self.chain_send_ready:
                        act = self.job.send(self.chain_send)
                        self.chain_send_ready = False
                    else:
                        act = next(self.job)
                    if isinstance(act, RelicChoice):
                        if act.options:
                            self.relic_choice = act
                            self.relic_choice_offset = 0
                            self.relic_choice_hits = []
                        self.wait = 0.0
                    elif act and act[0] == "chain_card":      # Цепочка: сначала показать карту, потом эффект
                        self.chain_show, self.chain_t, self.chain_dur = act[2], 0.0, max(0.35, act[1])
                        self.wait = max(0.45, act[1]) + 0.06
                    elif act and act[0] == "chain_choice":  # не-атака: игрок сам выбирает цель
                        self.chain_pick = (act[1], act[2])
                        self.chain_show = None
                        self.sel = (act[1], act[2])
                        self.wait = 0.0
                    elif act and act[0] == "impact":        # эффект выпущен — ждём попадания, потом урон
                        self.wait = min(1.4, self.pump()) + 0.02
                    elif act and act[0] == "move":          # шаг пути — сразу следующий, с остатком кадра
                        u = act[2]
                        u.move_t = min(0.9, over.get(u.id, 0.0) / max(0.01, u.move_dur))
                        self.wait = 0.0
                    elif act and act[0] == "hand_discard":   # сначала карты долетают до сброса
                        self.wait_for_hand_discard = True
                    else:
                        self.wait = (act[1] if act else 0.0) + 0.06
                except StopIteration:
                    self.job = None
                    self.chain_pick = None
                    self.chain_send_ready = False
        if self.b.zone_fx:
            self.zone_t = 0.6
            self._zone_cells = self.b.zone_fx[0]
            self.b.zone_fx = None
        if self.job is None and self.merge is None and self.b.garden is not None \
                and self.b.garden.pending_assemblies:
            self.run_job(self.b.garden.flush_assemblies())
        self.zone_t = max(0.0, self.zone_t - dt)
        self.pump()
        self.ambient(dt)
        self.life.update(real, self.combat)
        self.view.update(dt, dt)
        target = ELF.energy_fraction(self.b.energy, self.b.max_energy)
        self.shown_energy += (target - self.shown_energy) * (1 - math.exp(-12 * real))
        if abs(target - self.shown_energy) < .002:
            self.shown_energy = target
        if self.b.mech == "heat":
            self.shown_heat += (self.b.hero.ds["heat"] - self.shown_heat) * (1 - math.exp(-9 * real))
        if self.b.idols is not None:
            step_delta = self.b.walk_left - self.shown_steps
            self.shown_steps += step_delta if abs(step_delta) < .02 else step_delta * (1 - math.exp(-13 * real))
        if self.fae_flight is not None:
            self.set_fae_visual_count(self.fae_actor.ds["fae"] if self.fae_actor.alive else 0)
            self.fae_flight.update(real, self.view.feet_pos(self.fae_actor))
            self.plant_blooms = [(plant, left - real) for plant, left in self.plant_blooms if left > real]
        dt = real
        if self.press and not self.drag and self.press[1] == 1 and self.inspect is None:   # держат без движения
            self.press_t += dt
            if self.press_t >= HOLD_T:
                card = self.press[0]
                sp = self.hv.sprites.get(card.uid)
                self.inspect = Inspector(card, sp.x if sp else None, self.state_of(card))
        if self.inspect is not None:
            root = self.inspect.stack[0][0] if self.inspect.stack else self.inspect.card
            if root not in self.b.hand:                       # сыграли или сбросили — чтение закрыть
                self.inspect = None
            elif not self.inspect.stack:                      # открыта созданная карта — её состояние своё
                self.inspect.state = self.state_of(self.inspect.card)
        hv = self.hv                                  # рука: состав, раскладка, пружины
        hv.sync(self.b.hand)
        far = (-9999, -9999)                          # открыт крупный вид — рука не следит за мышью
        hand_mouse = far if self.inspect is not None else self.mouse
        hv.hover = None if (self.drag or self.busy or self.inspect is not None) else hv.hit(self.mouse)
        hv.target = None
        if self.sel and not self.busy and self.sel[0] in self.b.hand:
            sel_card, sel_mode = self.sel
            if sel_card.d[sel_mode].get("target") in M.HAND_TARGETS:
                target_card = self.target_at(self.mouse)
                if target_card is not None and target_card is not sel_card:
                    hv.target = target_card.uid
        lift = self.sel and self.sel[0].d[self.sel[1]]["target"] != "self" and \
            (not self.drag or self.mouse[1] < self.hand_area.y)
        if self.drag and self.sel:                    # прицельная карта над рукой — встаёт, тянется стрелка
            hv.drag = None if lift else self.sel[0].uid
        hv.lifted = self.sel[0].uid if self.sel and (lift or not self.drag) else None
        aiming = (self.sel and self.sel[0].d[self.sel[1]]["target"] != "self") or self.prayer or self.pick
        hand_aim = bool(self.sel and self.sel[0].d[self.sel[1]].get("target") in M.HAND_TARGETS)
        hv.sink = bool(aiming) and not hand_aim and self.mouse[1] < self.hand_area.y + 40 and hv.hover is None
        hv.layout(self.hand_order(), self.hand_area, hand_mouse, effect_uid=self.b.hand_effect_uid)
        hv.update(dt, hand_mouse)
        if self.job is None and self.wait <= 0:      # во время розыгрыша лица не пересобираем — не крадём кадр
            hv.process_pending()
        self.update_merge(dt)
        if self.toast:
            self.toast = (self.toast[0], self.toast[1] - dt)
            if self.toast[1] <= 0:
                self.toast = None
        if getattr(self.b, "attach_reveal", None) is not None:
            card, host = self.b.attach_reveal
            self.b.attach_reveal = None
            self.attach_show = (card, host, 1.6)
        if self.attach_show:
            card, host, left = self.attach_show
            left -= dt
            self.attach_show = (card, host, left) if left > 0 else None
        if self.b.result and self.job is None:
            self.game.battle_over(self.b)

    # ---------- эффекты механик (vfx_skills.md, «Спуск») ----------

    ALT_FX = {"block": "shield_small", "push": "wind_gust", "mark": "reveal_fx", "card": "refresh_fx",
              "poison": "venom_coat", "buff": "buff_good"}

    def pump(self):
        """Разобрать события боя: свои эффекты механик — здесь, остальное — полю. Возвращает время до попадания."""
        rest = []
        for e in self.combat.events:                      # эффекты механик и простых действий — свои
            if e.get("t") == "deck_fx":
                self.deck_fx(e)
            else:
                self.life.on_event(e, self.view)
                rest.append(e)
        self.combat.events.clear()
        return self.view.consume(rest) or 0.0

    STATUS_FX = {"fire": "status_fire", "poison": "status_poison", "ice": "status_ice", "water": "status_water",
                 "weak": "curse_hit", "vulnerable": "curse_hit", "hex": "curse_hit", "rally": "buff_good",
                 "veil": "reveal_fx", "bleed": "slash_hit", "counter": "parry_stance", "fae": "buff_good",
                 "bind": "curse_hit"}
    STATUS_WORD = {"fire": ("Горит!", (255, 150, 70)), "poison": ("Отравлен", (150, 230, 90)),
                   "ice": ("Мороз", (170, 220, 255)), "water": ("Мокрый", (120, 180, 255)),
                   "weak": ("Слабость", (200, 160, 255)), "vulnerable": ("Уязвимость", (255, 140, 200)),
                   "hex": ("Сглаз", (200, 150, 255)), "rally": ("Сила!", (255, 170, 90)),
                   "veil": ("Туман", (200, 200, 230)), "bleed": ("Кровь!", (235, 70, 70)),
                   "counter": ("Контратака", (255, 210, 150)), "fae": ("Феи!", (160, 240, 180)),
                   "bind": ("Путы!", (190, 170, 255))}

    def shake(self, amount, stop=0.0):
        sc = self.view.vfx.screen
        sc.shake = max(sc.shake, amount)
        if stop:
            sc.hitstop = max(sc.hitstop, stop)

    def pile_pos(self, dest):
        rect = self.deck_pile_rect if dest == "draw" else self.discard_pile_rect
        if rect is not None:
            return rect.center
        return self.hv.draw_pos if dest == "draw" else self.hv.discard_pos

    def parts_fly(self, e):
        """Рубашки частей летят от героя к колоде и сбросу; ввод не блокируют."""
        u = e.get("unit") or self.b.hero
        x, y = self.view.unit_pos(u)
        parts = e.get("parts") or []
        dests = e.get("dests") or []
        for i, (card, dest) in enumerate(zip(parts, dests)):
            sp = HandSprite(card, (x + (i - 1) * 14, y - 26))
            sp.back_only = True
            sp.age = 1.0
            sp.s = 0.55
            sp.order = 200 + i
            sp.fly = (self.pile_pos(dest), 0.38 + i * 0.04, 0.38 + i * 0.04, True)
            self.hv.flying.append(sp)

    def prepare_merge(self, parts, weapon, unit, dur):
        point = (self.hand_area.centerx, self.hand_area.centery - 18)
        sprites = []
        n = max(1, len(parts))
        for i, card in enumerate(parts):
            sp = self.hv.sprites.pop(card.uid, None)
            if sp is None:
                sp = next((x for x in self.hv.flying if x.card.uid == card.uid), None)
                if sp is not None:
                    self.hv.flying.remove(sp)
            if sp is None:
                sp = HandSprite(card, (point[0], point[1] + 34))
            sp.back_only = False
            sp.fly = None
            sp.alpha = 255
            sp.s = max(0.55, min(1.0, sp.s))
            sp.ts = 0.9
            sp.order = 300 + i
            ang = -math.pi / 2 + 2 * math.pi * i / n
            sp.merge_off = (round(math.cos(ang) * 34), round(math.sin(ang) * 34))
            sprites.append(sp)
        return {"t": 0.0, "dur": max(0.35, dur), "point": point, "parts": sprites,
                "weapon": weapon, "weapon_sp": None, "revealed": False}

    def begin_merge(self, item):
        self.merge = item
        for sp in item["parts"]:
            tx, ty = item["point"]
            ox, oy = getattr(sp, "merge_off", (0, 0))
            sp.fly = ((tx + ox, ty + oy), item["dur"], item["dur"], False)
            self.hv.flying.append(sp)

    def queue_merge(self, e):
        item = self.prepare_merge(e.get("parts") or [], e.get("weapon"), e.get("unit"), e.get("dur", 0.75))
        if self.merge is None:
            self.begin_merge(item)
        else:
            self.merge_queue.append(item)

    def finish_merge(self):
        item = self.merge
        for sp in item["parts"]:
            if sp in self.hv.flying:
                self.hv.flying.remove(sp)
        wsp = item["weapon_sp"] or self.hv.sprites.get(item["weapon"].uid)
        if wsp is not None:
            wsp.merge_hold = False
            wsp.alpha = 255
            wsp.back_only = False
            wsp.age = 1.0
        self.merge = None
        if self.merge_queue:
            self.begin_merge(self.merge_queue.pop(0))
        else:
            deferred, self.merge_deferred = self.merge_deferred, []
            for ev in deferred:
                self.handle(ev)

    def update_merge(self, dt):
        if self.merge is None:
            return
        m = self.merge
        m["t"] += dt
        if m["weapon_sp"] is None:
            wsp = self.hv.sprites.get(m["weapon"].uid)
            if wsp is not None:
                m["weapon_sp"] = wsp
                wsp.merge_hold = True
                wsp.x, wsp.y = m["point"]
                wsp.tx, wsp.ty = m["point"]
                wsp.alpha = 0
                wsp.s = 0.55
                wsp.ts = 0.55
        if not m["revealed"] and m["t"] >= m["dur"] * 0.72:
            m["revealed"] = True
            self.view.fx.append(Fx("ring", 0.45, x=m["point"][0], y=m["point"][1],
                                   r0=10, r1=86, color=(255, 220, 140)))
            if m["weapon_sp"] is not None:
                m["weapon_sp"].merge_hold = False
                m["weapon_sp"].back_only = False
                m["weapon_sp"].age = 1.0
                m["weapon_sp"].alpha = 255
                m["weapon_sp"].s = 1.0
                m["weapon_sp"].ts = 1.0
        if m["t"] >= m["dur"]:
            self.finish_merge()

    def set_fae_visual_count(self, count):
        from ui import elf_spells

        flight = self.fae_flight
        before = len(flight.arrivals)
        if count == before:
            return
        hero, view = self.fae_actor, self.view
        feet = pygame.Vector2(view.feet_pos(hero))
        # Use the most recent model bounds, anchored to the hero's current feet.
        rect = next((r for r, unit in view.sprite_rects if unit is hero), None)
        if rect is not None:
            rect = rect.copy()
        else:
            sprite = view.scaled(view.sprite_of(hero), view.depth(hero))
            rect = sprite.get_rect()
        rect.midbottom = feet
        if count > before:
            for slot in range(before, count):
                origin = flight._position(slot, rect, 0)
                dest = flight._position(slot, rect, flight.MOTION)
                elf_spells.fairy_transition(view, origin, dest, slot, arriving=True)
        else:
            for slot in range(count, before):
                pos = flight._position(slot, rect, flight.t - flight.arrivals[slot])
                elf_spells.fairy_transition(view, pos, pos, slot, arriving=False)
        flight.set_count(count)

    def deck_fx(self, e):
        v = self.view
        vx = v.vfx
        k = e["kind"]
        u = e.get("unit")
        if k == "fae_count":
            if self.fae_flight is not None:
                self.set_fae_visual_count(e["count"])
        elif k == "plant_mature":
            self.plant_blooms.append((u, self.PLANT_BLOOM_TIME))
        elif k == "alt":                                   # простое действие — скромно
            what = e["what"]
            fx, fy = v.feet_pos(u)
            if what == "step":
                vx.emit("dust", fx, fy, count=10)
            elif what == "heat":
                hx, hy = v.unit_pos(u)
                vx.emit("sparks_up", hx, hy, count=10)
                vx.emit("embers", hx, hy - 6, count=6)
            elif what == "strike":
                pass                                       # выпад фигурки — событие удара
            else:
                tgt = e.get("target") if what in ("push", "mark", "poison") and e.get("target") else u
                vx.play(self.ALT_FX.get(what, "buff_good"), v._ctx(u, tgt))
        elif k == "momentum_step":                         # Разгон: послеобраз и пыль из-под ног
            v.add_ghost(u, 0.3 + 0.05 * e["n"], (255, 170, 90))
            fx, fy = v.feet_pos(u)
            vx.emit("dust", fx, fy, count=4 + 2 * e["n"])
            if e["n"] >= 3:
                vx.emit("speed_lines", fx, fy - 20, count=4)
        elif k == "momentum_hit":                          # удар с разгона: кольцо, искры, стоп-кадр
            n = e["n"]
            x, y = v.unit_pos(u)
            gx, gy = v.feet_pos(u)
            vx.emit("shock_ring_big" if n >= 4 else "shock_ring", gx, gy, count=1)
            vx.emit("hit_sparks", x, y, count=8 + 4 * n)
            self.shake(3 + 2 * n, 0.04 + 0.02 * n)
        elif k == "heat_gain":
            x, y = v.unit_pos(u)
            vx.emit("sparks_up", x, y, count=6 + 3 * max(0, e.get("n", 1)))
        elif k == "heat_cool":
            x, y = v.unit_pos(u)
            vx.emit("steam", x, y, count=10)
        elif k == "overheat":                              # перегрев — взрыв на ней
            vx.play("fire_explosion", v._ctx(u, u))
            self.shake(10, 0.08)
        elif k == "roar":                                  # рёв — ударная волна от врага
            gx, gy = v.feet_pos(u)
            v.fx.append(Fx("ring", 0.7, x=gx, y=gy, r0=10, r1=60 * e.get("r", 3), color=(220, 140, 255)))
            self.shake(5)
        elif k == "elf_effect":
            from ui import elf_spells
            ctx = v._ctx(u, e.get("target") or u)
            ctx["empowered"] = e.get("empowered", False)
            elf_spells.play(v, e["look"], ctx)
        elif k == "portal":                                # призыв — портал на месте появления
            vx.play("portal_fx", v._ctx(center=e["cell"]))
        elif k == "shake":
            self.shake(e.get("n", 8), 0.06)
        elif k == "tier":                                  # Жрец: действие высокой ступени — подпись и тряска
            from ..idols import TIER_COLOR
            q = e.get("q", 2)
            v.float_text(u, e["name"], TIER_COLOR.get(q, (255, 255, 255)), 14 + 3 * q, ttl=1.4 + 0.2 * q, dy=-40)
            gx, gy = v.feet_pos(u)
            v.fx.append(Fx("ring", 0.5 + 0.15 * q, x=gx, y=gy, r0=12, r1=40 * q, color=TIER_COLOR.get(q, (255, 255, 255))))
            if q >= 3:
                self.shake(4 * (q - 1), 0.05 * (q - 1))
            if q >= 4:
                v.fx.append(Fx("banner", 1.6, s=e["name"], color=TIER_COLOR[4]))
        elif k == "phase":                                 # босс меняет фазу — баннер и тряска
            v.fx.append(Fx("banner", 2.2, s=f"{u.name}: «{e['name']}»", color=(255, 190, 110)))
            self.shake(12, 0.1)
        elif k == "relic":                                 # реликвия сработала
            v.float_text(u, e["name"], (170, 220, 255), 14, ttl=1.2, dy=-28)
        elif k == "curse":                                 # «Тина» и утащенные карты
            if e.get("n"):
                x, y = v.unit_pos(u)
                vx.emit("poison_bubbles", x, y, count=10)
        elif k == "echo":                                  # Отклик: вспышка на герое
            vx.play("buff_good", v._ctx(u, u))
        elif k == "dot":                                   # тик горения / яда — вспышка на фигурке
            x, y = v.unit_pos(u)
            if e["el"] == "burn":
                vx.play("hit_fire", v._ctx(target=u))
                vx.emit("fire_burst", x, y, count=6 + 2 * min(6, e.get("n", 1)))
                vx.emit("embers", x, y - 10, count=8)
            elif e["el"] == "bleed":
                vx.emit("red_splash", x, y, count=6 + min(10, e.get("n", 1)))
            else:                                          # яд: серию ударов ведёт поле (ui/battle_view.py)
                vx.play("hit_poison", v._ctx(target=u))
                vx.emit("toxic_puff", x, y - 6, count=2)
        elif k == "status":                                # наложили состояние — короткий эффект и слово
            el = e.get("el")
            if el in self.STATUS_FX:
                vx.play(self.STATUS_FX[el], v._ctx(target=u))
            word = self.STATUS_WORD.get(el)
            if word:
                v.float_text(u, word[0], word[1], 13, ttl=0.9, dy=-14)
        elif k == "power":                                 # Сила сыграна / сработала — фиолетовое кольцо и имя
            gx, gy = v.feet_pos(u)
            v.fx.append(Fx("ring", 0.6, x=gx, y=gy, r0=10, r1=70, color=(200, 150, 255)))
            v.float_text(u, e["name"], (215, 175, 255), 14, ttl=1.1, dy=-34)
        elif k == "exhaust":                                # Изгнание — карта рассыпается дымом
            x, y = v.unit_pos(u)
            vx.emit("smoke_puffs", x, y - 20, count=6)
        elif k == "parts_fly":
            self.parts_fly(e)
        elif k == "merge_weapon":
            self.queue_merge(e)
        elif k == "created":                                # Создать карту — искорки над героем
            x, y = v.unit_pos(u)
            vx.emit("sparkle_trail", x, y - 24, count=8)
        elif k == "counter":                                # Контратака — стойка и ответ
            vx.play("parry_stance", v._ctx(u, e.get("target") or u))
        elif k == "react":                                 # реакции стихий — заметно
            x, y = v.unit_pos(u)
            what = e["what"]
            if what == "steam":
                vx.emit("steam", x, y, count=22)
                vx.emit("steam_fb", x, y - 8, count=4)
                v.float_text(u, "Пар!", (225, 225, 230), 15, ttl=1.0, dy=-16)
            elif what == "shock":
                vx.play("hit_storm", v._ctx(target=u))
                vx.emit("hit_sparks", x, y, count=18)
                v.float_text(u, "Разряд ×2!", (255, 240, 120), 16, ttl=1.1, dy=-16)
                self.shake(6, 0.06)
            elif what == "ice":
                vx.play("ice_burst", v._ctx(target=u))
                vx.emit("ice_shards", x, y, count=14)
                v.float_text(u, "Лёд!", (170, 230, 255), 16, ttl=1.1, dy=-16)
                self.shake(4, 0.04)
            elif what == "flare":
                vx.play("fire_explosion", v._ctx(target=u))
                v.float_text(u, "Вспышка!", (255, 180, 90), 16, ttl=1.0, dy=-16)
                self.shake(6, 0.05)

    def ambient(self, dt):
        """Постоянное: аура состояний по числу стаков; угли вокруг Пиромантки по жару, у порога — пламя."""
        b = self.b
        v = self.view
        for u in self.combat.units:
            if not u.alive or u.obj:
                continue
            ds = u.ds
            if ds.get("burn", 0) >= 2:
                for _ in range(v._rate(("d_burn", u.id), 0.8 * min(6, ds["burn"]), dt)):
                    v.vfx.emit("fire_tongues", *v.feet_pos(u), count=1)
            if ds.get("poison", 0) >= 2:
                for _ in range(v._rate(("d_pois", u.id), 0.5 * min(6, ds["poison"]), dt)):
                    v.vfx.emit("toxic_puff", *v.unit_pos(u), count=1)
            if ds.get("frost", 0) >= 3:
                for _ in range(v._rate(("d_frost", u.id), 0.4 * min(9, ds["frost"]), dt)):
                    v.vfx.emit("ice_bits", *v.unit_pos(u), count=1)
            if ds.get("weak") or ds.get("vulnerable"):
                for _ in range(v._rate(("d_curse", u.id), 1.5, dt)):
                    v.vfx.emit("curse_smoke", *v.feet_pos(u), count=1)
        h = b.hero
        if not h.alive or b.mech != "heat":
            return
        heat = h.ds["heat"]
        over = b.hero_def.get("overheat", 8)
        self._ember = getattr(self, "_ember", 0.0) + dt * (1.5 + 2.2 * heat)
        if self._ember >= 1:
            n = int(self._ember)
            self._ember -= n
            fx, fy = self.view.feet_pos(h)
            self.view.vfx.emit("heat_embers", fx, fy - 10, count=n)
        if heat >= over - 1:
            self._tongue = getattr(self, "_tongue", 0.0) + dt * (3 if heat <= over else 7)
            if self._tongue >= 1:
                self._tongue -= 1
                fx, fy = self.view.feet_pos(h)
                self.view.vfx.emit("fire_tongues", fx, fy, count=1)

    # ---------- ввод ----------

    def cell_at(self, pos):
        wx, wy = self.view.uncam(pos)
        return P.screen_to_cell(wx, wy, self.combat.grid.w, self.combat.grid.h)

    def pick_target_unit(self, pos, units, reach=0):
        unit = self.view.pick_unit(pos, lambda v: v in units, reach=reach)
        if unit is not None:
            return unit
        cell = self.cell_at(pos)
        return next((u for u in units if u.cell == cell), None)

    def target_at(self, pos, sel=None):
        """Цель под курсором для выбранной карты: юнит (по фигурке или клетке) или клетка."""
        sel = sel or self.sel
        if not sel:
            return None
        card, mode = sel
        use = card.d[mode]
        ts = self.b.targets(card, mode)
        if use["target"] in M.HAND_TARGETS:
            uid = self.hv.hit(pos, exclude=card.uid)
            return next((c for c in ts if c.uid == uid), None)
        if pos[1] >= self.hand_area.y + 30:
            return None
        hero = self.b.card_actor(card)
        if hero is not None and use.get("allow_stay") and hero.cell in ts and self.pick_target_unit(pos, [hero]) is hero:
            return hero.cell
        if self.shot_pick and self.shot_pick[:2] == sel:
            victim = self.shot_pick[2]
            if victim not in ts:
                return None
            shooters = self.b.ballista_shooters(victim, use.get("range", 6))
            shooter = self.pick_target_unit(pos, shooters, reach=10)
            return BallistaShot(shooter, victim) if shooter is not None else None
        if card.d[mode]["target"] == "statue":            # свиток Жреца: статуя под курсором (фигурка или клетка)
            if self.prayer is not None:
                return self.prayer_target(pos)
            st = self.view.pick_unit(pos, lambda v: v in ts, reach=10)
            if st is None:
                cell = self.cell_at(pos)
                st = next((x for x in ts if x.cell == cell), None)
            return st
        if card.d[mode]["target"] == "reach":             # подход: важна клетка под курсором, а не фигурка —
            cell = self.cell_at(pos)                      # иначе за врага и между врагами не встать
            if cell is None:
                return self.view.pick_unit(pos, lambda v: v in ts, reach=0) if pos[1] < self.hand_area.y else None
            spots = self.b.reach_spots(card, mode)
            if cell in spots:
                foes = spots[cell]
                return (cell, foes[0] if len(foes) == 1 else None)
            return next((t for t in ts if hasattr(t, "cell") and t.cell == cell), None)
        u = self.view.pick_unit(pos, lambda v: v in ts)
        if u is not None:
            return u
        cell = self.cell_at(pos)
        if cell is None:
            return None
        if card.d[mode]["target"] == "reach":             # подойти: клетка рядом с врагом — (клетка, враг)
            spots = self.b.reach_spots(card, mode)
            if cell in spots:
                foes = spots[cell]
                return (cell, foes[0] if len(foes) == 1 else None)
        for t in ts:
            if (t.cell if hasattr(t, "cell") else t) == cell:
                return t
        return None

    def select(self, card, mode):
        if self.busy or self.b.result:
            return
        ts = self.b.targets(card, mode)
        if not ts:
            self.toast = (self.unplayable_reason(card, mode), 1.2)
            return
        self.shot_pick = None
        self.hand_picks.clear()
        actor = self.b.card_actor(card)
        if card.d[mode]["target"] == "self" and ts == [actor]:
            self.fire(card, mode, actor)
            return
        self.sel = (card, mode)

    def unplayable_reason(self, card, mode):
        b = self.b
        if b.attacks_locked(card):
            return "Глухая оборона закрывает карты атаки"
        if mode == "main" and not b.can_afford(card):
            return "Не хватает ресурса для розыгрыша"
        target = card.d[mode].get("target")
        if target == "ballista_place" and b.ballista_locked(card):
            return "Установка этой карты уже на поле"
        if target == "ballista_fire":
            if not b.ballistas:
                return "Сначала поставьте баллисту"
            if not any(unit.charge for unit in b.ballistas):
                return "Сначала зарядите баллисту"
            return "На линиях баллисты сейчас нет цели"
        if target == "copy_hand":
            return "В руке нужна другая карта, которую можно скопировать"
        if target in ("hand_retain", "hand_other"):
            return "В руке недостаточно подходящих карт"
        return "Нет доступной цели"

    def choose_hand_target(self, card, mode, target):
        if target in self.hand_picks:
            self.hand_picks.remove(target)
            return
        self.hand_picks.append(target)
        if len(self.hand_picks) == card.d[mode].get("count", 1):
            chosen = tuple(self.hand_picks) if len(self.hand_picks) > 1 else target
            self.hand_picks.clear()
            if self.chain_pick is not None:
                self.chain_choose(chosen)
            else:
                self.fire(card, mode, chosen)

    def chain_choose(self, target):
        """Игрок выбрал цель для не-атаки, которую разыграла Цепочка."""
        if self.chain_pick is None:
            return
        self.hand_picks.clear()
        self.chain_pick = None
        self.chain_send = target
        self.chain_send_ready = True
        self.sel = None
        self.wait = 0.0

    def fire(self, card, mode, target):
        """Сыграть: карта летит к цели и гаснет, бой отыгрывает её."""
        self.sel = None
        self.hand_picks.clear()
        self.drag = False
        self.hv.drag = None
        v = self.view
        aim = (target.statue if isinstance(target, IdolCast) else target.ballista if isinstance(target, BallistaShot)
               else target[1] if self.b.is_spot(target) else target)
        if isinstance(aim, tuple) and aim and isinstance(aim[0], M.Card):
            aim = aim[-1]
        if isinstance(aim, M.Card):
            sprite = self.hv.sprites.get(aim.uid)
            pos = self.hv.rect_of(sprite).center if sprite is not None else self.mouse
        else:
            x, y = v.cam(v.feet_pos(aim)) if hasattr(aim, "cell") else v.cam(T.cell_feet(aim))
            pos = (x, y - 40)
        self.hv.played(card, pos)
        self.pick = None
        self.shot_pick = None
        self.prayer = None
        self.run_job(self.b.play(card, mode, target))

    def ready(self):
        """Бой показан: земля построена (или рисуем на обычной поверхности — тесты, снимки)."""
        return self.ground.img is not None or not getattr(self, "_canvas_seen", False)

    def open_pile(self, key):
        """Открыть стопку боя: deck / used / discard / exhaust."""
        from ..piles import PileScreen
        self.game.scene = PileScreen(self.game, self, key)

    def handle(self, ev):
        if not self.ready():
            if hasattr(ev, "pos"):
                self.mouse = ev.pos
            return
        if self.merge is not None:                       # сборка: ввод замирает, действие не отменяем
            if ev.type in (pygame.MOUSEBUTTONUP, pygame.KEYDOWN):
                self.merge_deferred.append(ev)
            return
        if self.relic_choice is not None:
            self.handle_relic_choice(ev)
            return
        if self.b.pending_discard:                            # Адажио: выбор карт для сброса
            if ev.type == pygame.MOUSEMOTION:
                self.mouse = ev.pos
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                uid = self.hv.hit(ev.pos)
                card = next((c for c in self.b.hand if c.uid == uid), None)
                if card is not None:
                    if card in self.discard_pick:
                        self.discard_pick.remove(card)
                    elif len(self.discard_pick) < self.b.pending_discard:
                        self.discard_pick.append(card)
                    need = min(self.b.pending_discard, len(self.b.hand))
                    if len(self.discard_pick) >= need:
                        self.resolve_player_discard(tuple(self.discard_pick))
                        self.discard_pick = []
            return
        if self.chain_pick is not None:                       # Цепочка ждёт выбора цели для не-атаки
            if ev.type == pygame.MOUSEMOTION:
                self.mouse = ev.pos
                self.hover_cell = self.cell_at(ev.pos)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                card, mode = self.chain_pick
                target = self.target_at(ev.pos, (card, mode))
                if target is not None:
                    if card.d[mode]["target"] in M.HAND_TARGETS:
                        self.choose_hand_target(card, mode, target)
                    else:
                        self.chain_choose(target)
                elif ev.pos[1] < self.hand_area.y:
                    self.toast = (f"«{card.name}»: выберите подсвеченную цель", 1.2)
            return
        if self.ui_event(ev):
            return
        if ((ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3) or
                (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE)) and (
                self.shot_pick or (self.sel and self.sel[0].d[self.sel[1]]["target"] in M.HAND_TARGETS)):
            dragged = self.sel[0].uid if self.drag and self.sel else None
            self.sel = self.press = self.shot_pick = None
            self.hand_picks.clear()
            self.drag = False
            self.hv.drag = None
            if dragged is not None:
                self.hv.return_card(dragged)
            return
        if ev.type == pygame.MOUSEMOTION and self.inspect is not None and self.inspect.pinned:
            self.inspect.mouse = ev.pos                      # читают карту — мышь только для чтения,
            return                                           # рука и поле её не видят
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
            self.hover_cell = self.cell_at(ev.pos)
            if self.press and not self.drag and math.dist(ev.pos, self.press[2]) > 10 and not self.busy:
                self.inspect = None                          # повели — это перетаскивание, а не осмотр
                card, button, _ = self.press                 # тянут карту — играется сторона, что сверху;
                self.drag = True                             # цель проверяется только при отпускании
                self.sel = (card, self.hv.mode(card.uid))
                self.hv.start_drag(card.uid, ev.pos)
        elif ev.type == pygame.MOUSEWHEEL and self.inspect is not None:
            self.inspect.wheel(ev.y)                          # читают карту — уровень открытой карты
            return
        elif ev.type == pygame.MOUSEWHEEL:
            card = (self.sel[0] if self.drag and self.sel else                     # тянут — её; иначе та,
                    next((c for c in self.b.hand if c.uid == self.hv.hit(self.mouse)), None)   # что под мышью
                    or (self.sel[0] if self.sel else None))
            if card is not None and card.levels:                  # уровень карты: колесо вверх — сильнее
                card.manual = True
                card.lvl = max(0, min(len(card.levels) - 1, card.lvl + (1 if ev.y > 0 else -1)))
                if self.sel and self.sel[0] is card:
                    self.hand_picks.clear()
                    self.sel = (card, self.sel[1])
            return
        elif ev.type == pygame.MOUSEBUTTONDOWN and self.inspect is not None and self.inspect.pinned:
            if self.inspect.click(ev.pos, ev.button):        # созданная карта — открыть; ПКМ — назад
                return
            if not self.inspect.contains(ev.pos):            # клик мимо — закрыть чтение
                self.inspect = None
            return
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3 and (self.drag or self.press):
            card = self.sel[0] if self.drag and self.sel else self.press[0] if self.press else None
            if card is None or card.d["alt"].get("target") == "none":    # нечего поворачивать (свиток) — отмена
                dragged = card.uid if self.drag and card is not None else None
                self.drag = False
                self.hv.drag = None
                self.press = None
                self.sel = None
                self.prayer = None
                if dragged is not None:
                    self.hv.return_card(dragged)
                return
            self.hv.flip(card.uid)                           # тянут — повернуть её же
            if self.drag:
                self.sel = (card, self.hv.mode(card.uid))
            return
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            self.mouse = ev.pos
            if not self.ui_hidden and ev.button == 1:
                if self.deck_pile_rect is not None and self.deck_pile_rect.collidepoint(ev.pos):
                    self.open_pile("deck")
                    return
                if self.discard_pile_rect is not None and self.discard_pile_rect.collidepoint(ev.pos):
                    self.open_pile("discard")
                    return
            if self.end_rect.collidepoint(ev.pos) and ev.button == 1:
                self.end_turn()
                return
            uid = self.hv.hit(ev.pos)
            card = next((c for c in self.b.hand if c.uid == uid), None)
            if self.sel and not self.busy and self.sel[0].d[self.sel[1]]["target"] in M.HAND_TARGETS:
                target = self.target_at(ev.pos)
                if target is not None:
                    self.choose_hand_target(*self.sel, target)
                    return
            if card is not None and ev.button == 3:          # ПКМ — повернуть карту
                if card.d["alt"].get("target") == "none":    # простого нет (свиток Жреца) — не переворачивать
                    self.toast = ("У этой карты нет простого применения", 1.2)
                    return
                self.hv.flip(card.uid)
                if self.sel and self.sel[0] is card:
                    self.sel = (card, self.hv.mode(card.uid)) if self.b.targets(card, self.hv.mode(card.uid)) else None
                return
            if card is not None and not self.busy:
                self.press = (card, ev.button, ev.pos)
                self.press_t = 0.0
                return
            if ev.button == 3:
                self.sel = None
                self.prayer = None
                return
            if self.prayer and not self.busy:                    # Жрец: цель для свитка на статуе
                t = self.prayer_target(ev.pos)
                if t is not None:
                    self.fire(self.prayer[0], "main", t)
                elif ev.pos[1] < self.hand_area.y:
                    self.prayer = None
                    self.sel = None
                return
            if self.b.idols is not None and not self.sel and not self.busy:     # Жрец: клик по клетке — идти
                cell = self.cell_at(ev.pos)
                if cell in self.b.walk_cells():
                    self.run_job(self.b.hero_walk(cell))
                    return
            if self.pick and not self.busy:                     # кого бить с выбранной клетки
                card, mode, cell, foes = self.pick
                f = self.view.pick_unit(ev.pos, lambda v: v in foes)
                if f is None:
                    f = next((x for x in foes if x.cell == self.cell_at(ev.pos)), None)
                self.pick = None
                if f is not None:
                    self.fire(card, mode, (cell, f))
                return
            if self.sel and not self.busy:
                t = self.target_at(ev.pos)
                if t is None and not self.shot_pick and ev.pos[1] < self.hand_area.y:
                    t = self.pointer_auto_target(ev.pos, *self.sel)
                if t is not None and not self.ask_pick(*self.sel, t):
                    self.fire(*self.sel, t)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            self.mouse = ev.pos
            if self.inspect is not None and not self.inspect.pinned:      # отпустили после осмотра — закрыть
                self.inspect = None
                self.press = None
                return
            if self.drag and self.sel:                       # отпустили тянутую карту — только тут она играется
                card, mode = self.sel
                if card.d[mode]["target"] in M.HAND_TARGETS and self.b.targets(card, mode):
                    target = self.target_at(ev.pos)
                    self.drag = False
                    self.hv.drag = None
                    if target is not None:
                        self.choose_hand_target(card, mode, target)
                    self.press = None
                    if card.uid in self.hv.sprites:
                        self.hv.return_card(card.uid)
                    return
                if not self.b.targets(card, mode):
                    self.toast = (self.unplayable_reason(card, mode), 1.4)
                elif card.d[mode]["target"] == "self" and self.b.targets(card, mode) == [self.b.card_actor(card)]:
                    if ev.pos[1] < self.hand_area.y:
                        self.fire(card, mode, self.b.card_actor(card))
                else:
                    t = self.target_at(ev.pos)
                    if t is None and ev.pos[1] < self.hand_area.y:      # атаку просто разыграли — ближайшему
                        t = self.pointer_auto_target(ev.pos, card, mode)
                    if self.ask_pick(card, mode, t):
                        self.drag = False
                        self.hv.drag = None
                        if card.uid in self.hv.sprites:
                            self.hv.return_card(card.uid)
                        return
                    if t is not None:
                        self.fire(card, mode, t)
                self.drag = False
                self.hv.drag = None
                if self.sel and self.sel[0] is card:
                    self.sel = None
                    self.shot_pick = None
                if card.uid in self.hv.sprites:
                    self.hv.return_card(card.uid)
            elif self.press:                                 # клик: выбрать карту, цель — следующим кликом
                card, button, _ = self.press
                if self.sel and self.sel[0] is card:
                    self.sel = None
                else:
                    self.select(card, self.hv.mode(card.uid))
            self.press = None
        elif ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):          # Shift — закрепить чтение и показать все теги
                if self.inspect is not None:
                    self.inspect.pinned = True
                    self.inspect.mouse = self.mouse
                    self.press = None
                elif not self.drag:
                    uid = self.hv.hit(self.mouse)
                    card = next((c for c in self.b.hand if c.uid == uid), None)
                    if card is not None:
                        sp = self.hv.sprites.get(uid)
                        self.inspect = Inspector(card, sp.x if sp else None, self.state_of(card), pinned=True)
                        self.inspect.mouse = self.mouse
                return
            if ev.key == pygame.K_BACKSPACE and self.inspect is not None and self.inspect.back():
                return
            if ev.key == pygame.K_ESCAPE and self.inspect is not None:
                self.inspect = None
                return
            if ev.key == pygame.K_ESCAPE:
                if self.drag and self.sel:
                    self.hv.return_card(self.sel[0].uid)
                    self.drag = False
                    self.hv.drag = None
                self.sel = None
                self.pick = None
                self.prayer = None
            elif ev.key in (pygame.K_SPACE, pygame.K_e):
                self.end_turn()
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                i = ev.key - pygame.K_1
                if i < len(self.b.hand):
                    c = self.hand_order()[i]
                    if pygame.key.get_mods() & pygame.KMOD_SHIFT:       # Shift+цифра — повернуть
                        self.hv.flip(c.uid)
                    else:
                        self.select(c, self.hv.mode(c.uid))

    def prayer_target(self, pos):
        """Свиток лежит на статуе: цель под курсором среди вариантов бога (враг — по фигурке, клетка — по земле)."""
        card, st, opts = self.prayer
        units = [o for o in opts if hasattr(o, "cell")]
        if units:
            u = self.view.pick_unit(pos, lambda v: v in units, reach=8)
            if u is not None:
                return IdolCast(st, u)
        cell = self.cell_at(pos)
        if cell is None:
            return None
        if cell in opts:
            return IdolCast(st, cell)
        u = next((o for o in units if o.cell == cell), None)
        return IdolCast(st, u) if u is not None else None

    def ask_prayer(self, card, st):
        """Свиток положили на статую: без выбора — играется сразу; иначе ждём цель (подсветка — её досягаемость)."""
        opts = self.b.idols.choices(st, card.d["meaning"])
        if opts is None:
            self.fire(card, "main", IdolCast(st, None))
            return True
        if not opts:
            self.toast = (f"{st.god['name']}: некуда — нет цели в досягаемости", 1.6)
            return True
        self.prayer = (card, st, opts)
        self.sel = (card, "main")
        return True

    def ask_pick(self, card, mode, t):
        """Подошли на клетку, а рядом несколько врагов — спросить, кого бить. True — ждём клика."""
        if isinstance(t, IdolCast):                           # Жрец: цель свитка выбрана — играть
            self.fire(card, "main", t)
            return True
        if card.d[mode]["target"] == "statue" and t is not None and getattr(t, "statue", None):
            return self.ask_prayer(card, t)
        if card.d[mode]["target"] == "ballista_fire" and t is not None and not isinstance(t, BallistaShot):
            shooters = self.b.ballista_shooters(t, card.d[mode].get("range", 6))
            if len(shooters) == 1:
                self.fire(card, mode, BallistaShot(shooters[0], t))
            elif shooters:
                self.shot_pick = (card, mode, t)
                self.sel = (card, mode)
            return bool(shooters)
        if isinstance(t, tuple) and len(t) == 2 and isinstance(t[0], tuple) and t[1] is None:
            self.pick = (card, mode, t[0], self.b.reach_spots(card, mode)[t[0]])
            self.sel = (card, mode)
            self.toast = ("Рядом несколько врагов — кликните, кого бить", 2.0)
            return True
        return False

    def aim(self):
        """Цель под мышью — или, если тянут атаку над полем мимо врагов, та, кого она ударит сама.
        Возвращает (цель, сама ли)."""
        if not self.sel:
            return None, False
        t = self.target_at(self.mouse)
        if t is not None:
            return t, False
        card, mode = self.sel
        if self.drag and self.mouse[1] < self.hand_area.y:
            t = self.b.auto_target(card, mode)
            return t, t is not None
        return None, False

    def end_turn(self):
        if self.busy or self.b.result:
            return
        self.sel = None
        self.hand_picks.clear()
        self.shot_pick = None
        self.run_job(self.b.end_turn())

    # ---------- земля ----------

    def ground_hook(self, ov):
        """На пиксельной земле — только то, что лежит на ней: тени облаков, круги на воде, капканы."""
        self.life.draw_ground(ov)
        for p in self.b.traps:                           # капканы Охотницы
            r = FR(p)
            pygame.draw.circle(ov, (40, 30, 20, 220), r.center, r.w // 3)
            pygame.draw.circle(ov, (230, 200, 130, 255), r.center, r.w // 3, 3)
            for a in range(0, 360, 45):
                v = pygame.math.Vector2(1, 0).rotate(a)
                pygame.draw.line(ov, (230, 200, 130, 255), (r.centerx + v.x * r.w // 6, r.centery + v.y * r.w // 6),
                                 (r.centerx + v.x * r.w // 3, r.centery + v.y * r.w // 3), 2)

    def feet(self, u):
        """Где стоит фигурка — в клетках земли (с учётом шага)."""
        return self.view.ground_pos(u)

    def collect_idols(self, h, pulse):
        """Жрец: шаги, статуи (кольцо цвета бога), досягаемость при свитке, варианты цели, топь, тучи, нити."""
        b = self.b
        idols = b.idols
        for m in idols.mud:                                    # топь Велеса
            h.zone([m], (110, 90, 50), 90, 160, 1.5, glow=False)
        for cell, _t in idols.clouds:                          # грозовые тучи
            h.blob(P.cell_ground(cell), 0.55, 0.3, (20, 30, 60), 150)
            h.ring(P.cell_ground(cell), 0.42, (150, 190, 255), int(150 + 80 * pulse), 2, squash=0.55)
        seen = set()
        for f in b.foes():                                     # нити Мокоши
            mate = getattr(f, "bound_to", None)
            if f.ds.get("bound") and mate is not None and mate.alive and (mate.id, f.id) not in seen:
                seen.add((f.id, mate.id))
                h.line(self.feet(f), self.feet(mate), (210, 170, 240), 200, 2, dash=0.18)
        for st in idols.statues:
            col = tuple(st.god["color"])
            h.ring(self.feet(st), 0.4, col, 230, 2.2, squash=0.55)
            if st.rod:
                h.ring(self.feet(st), 2.4, (170, 210, 255), int(60 + 60 * pulse), 1.4, glow=False, squash=1.0)
        if self.prayer is not None:                            # цель свитка: досягаемость статуи и варианты
            card, st, opts = self.prayer
            col = tuple(st.god["color"])
            h.zone(idols.reach(st), col, 26, 140, 1.5, glow=False)
            for o in opts:
                if hasattr(o, "cell"):
                    h.ring(self.feet(o), 0.48, col, int(160 + 80 * pulse), 2.4, squash=0.55)
                else:
                    h.cell(o, col, 40, 170, 0.12, 1.5)
            t = self.prayer_target(self.mouse)
            if t is not None and t.tgt is not None:
                c0 = self.feet(t.tgt) if hasattr(t.tgt, "cell") else P.cell_ground(t.tgt)
                h.line(self.feet(st), c0, col, 230, 2.5)
            return
        if self.sel and self.sel[0].d[self.sel[1]].get("target") == "statue":   # свиток в руке: статуи и досягаемость
            card = self.sel[0]
            ts = b.targets(card, "main")
            hov = self.target_at(self.mouse)
            for st in ts:
                h.ring(self.feet(st), 0.55, (255, 240, 200), int(140 + 100 * pulse), 2.4, squash=0.55)
            if hov is not None and getattr(hov, "statue", None):
                h.zone(idols.reach(hov), tuple(hov.god["color"]), 30, 170, 1.5, glow=False)
            return
        if not self.busy and b.walk_left > 0:                  # шаги Жреца
            h.zone(list(b.walk_cells()), (150, 230, 170), 22, 120, 1.2, glow=False)

    def collect_hints(self, h):
        """Подсказки на поле — чётким слоем (deck/hints.py): зоны врагов, дальность и цели карты, путь, кольца."""
        b = self.b
        ms = pygame.time.get_ticks() // 33 * 33                 # подсказки обновляются 30 раз в секунду
        pulse = 0.5 + 0.5 * math.sin(ms / 180)
        hero = b.hero
        grid = self.combat.grid
        alpha = 115 if self.sel else 70
        for x in range(grid.w + 1):
            h.line((x, 0), (x, grid.h), (223, 199, 144), alpha, 1.3, glow=False)
        for y in range(grid.h + 1):
            h.line((0, y), (grid.w, y), (223, 199, 144), alpha, 1.3, glow=False)
        if self.relic_choice is not None:
            choice = self.relic_choice
            values = [value for _, value in choice.options if value is not None]
            if values and all(self.relic_choice_cell(value) is not None for value in values):
                pointed = next((value for r, value in self.relic_choice_hits if r.collidepoint(self.mouse)), None)
                hot_cell = self.relic_choice_cell(pointed)
                for value in values:
                    cell = self.relic_choice_cell(value)
                    h.cell(cell, T.SELECT, fill=65 if cell == hot_cell else 30, width=2.5, glow=True)
        c = lambda p: P.cell_ground(p)                    # noqa: E731 — центр клетки
        self.life.collect(h)                              # тени облаков и птиц, круги на воде
        if b.idols is not None:
            self.collect_idols(h, pulse)
        seen = set()
        for f in b.foes():                                     # Связанные нити эльфа
            mate = getattr(f, "soul_link_to", None)
            if f.ds.get("soul_link") and mate is not None and mate.alive and (mate.id, f.id) not in seen:
                seen.add((f.id, mate.id))
                h.line(self.feet(f), self.feet(mate), (210, 180, 240), 220, 2, dash=0.14)
        SURF = {"poison": (120, 220, 80), "fire": (255, 130, 50), "oil": (150, 110, 50), "fog": (190, 200, 210),
                "briar": (110, 160, 70), "cracks": (210, 170, 120), "reeds": (110, 190, 90)}
        for pos, cell in self.combat.grid.cells.items():  # покрытия поля (docs/descent_field.md)
            col = SURF.get(cell.hazard)
            if col is None:
                continue
            h.zone([pos], col, int((50 if cell.hazard in ("poison", "fire") else 38) + 25 * pulse), 0, glow=False)
            if cell.hazard in ("poison", "fire"):
                for i in range(3):                        # пузыри / угли
                    q = (pos[0] + 0.2 + 0.3 * ((pos[0] * 7 + i * 5) % 3), pos[1] + 0.25 + 0.25 * i)
                    h.ring(q, 0.05 + 0.02 * math.sin(ms / 300 + i), col, 200, 1.2, glow=False)
            elif cell.hazard == "cracks":                 # трещина: кольца по заряду
                for i in range(b.cracks_at(pos)):
                    h.ring((pos[0] + 0.5, pos[1] + 0.5), 0.12 + 0.07 * i, col, 210, 1.4, glow=False)
        if b.env_now:                                     # природа: что случится в ход врагов
            e = b.env_now
            col = (150, 200, 255) if e["kind"] == "gust" else (255, 110, 40)
            h.zone(e["cells"], col, int(40 + 40 * pulse), 230, 2.0)
        if b.garden is not None:                          # фейные кольца эльфа — мягкая зелёная зона
            for ring in b.garden.rings:
                h.zone(list(ring["cells"]), (130, 225, 150), int(22 + 18 * pulse), 140, 1.2, glow=False)
            for wind in b.garden.winds:                    # ветреная зона: выстрелы вполсилы
                h.zone(list(wind["cells"]), (165, 215, 255), int(24 + 16 * pulse), 130, 1.4, glow=False)
            for cloud in b.garden.clouds:                  # пыльцевое облако: слабость и феи
                h.zone(list(cloud["cells"]), (225, 220, 120), int(18 + 14 * pulse), 120, 1.4, glow=False)
            if not self.ui_hidden:
                plant = next((u for rect, u in self.garden_rows if u.alive and rect.collidepoint(self.mouse)), None)
                if plant is not None:
                    h.cell(plant.cell, ELF.MINT, fill=65, width=2.3, glow=True)
        for p, _n in b.traps.items():                    # капканы Охотницы: кольцо с зубьями
            cc = c(p)
            h.ring(cc, 0.26, (235, 205, 140), 240, 2.0, glow=False, fill=90, squash=0.9)
            for a in range(0, 360, 45):
                va = math.radians(a)
                h.line((cc[0] + math.cos(va) * 0.13, cc[1] + math.sin(va) * 0.12),
                       (cc[0] + math.cos(va) * 0.26, cc[1] + math.sin(va) * 0.234), (235, 205, 140), 230, 1.5, glow=False)
        for u in self.combat.units:                       # мягкая тень и кольцо: свои — голубые, враги — красные
            if not u.alive:
                continue
            fp = self.feet(u)
            rr = 0.42 if u.boss else 0.34
            h.blob((fp[0], fp[1] + 0.02), rr * 1.05, rr * 0.5, (0, 0, 0), 150)
            if u.obj:
                continue
            col = (120, 196, 255) if u.team != ENEMY else (255, 96, 76)
            if u.boss or u.elite:
                h.ring(fp, rr + 0.08, (240, 200, 80) if u.boss else (210, 215, 225), 210, 1.4, glow=False, squash=0.5)
            h.ring(fp, rr, col, 220, 1.8, glow=False, squash=0.5)
        hov = self.view.pick_unit(self.mouse) if not self.sel and self.mouse[1] < self.hand_area.y else None
        if hov is not None and hov.alive:                 # под курсором — белое кольцо
            h.ring(self.feet(hov), 0.46 + 0.03 * math.sin(ms / 120), (255, 255, 255), 230, 2.2,
                   squash=0.55)
        for u in b.foes():                                # намерения: зоны и линии
            it = u.intent or {}
            k = it.get("kind")
            target = b.enemy_target(u)
            if k == "zone":
                h.zone(b.zone_hit_cells(it), (255, 70, 50), int(45 + 45 * pulse), 235, 2.5)
            elif k == "charge":                           # линия рывка — отмечена заранее
                h.zone(it.get("cells", []), (255, 110, 60), int(40 + 40 * pulse), 230, 2.5)
            elif k == "pull":                             # досягаемость утягивания
                h.zone(b.fire_zone(u, it), (90, 170, 255), int(18 + 16 * pulse), 150, 1.5, glow=False)
                if target is not None and b.in_fire_zone(u, it):
                    h.line(self.feet(u), self.feet(target), (120, 200, 255), 230, 3)
            elif k == "shot":                             # зона обстрела: стрелок стоит и бьёт сюда
                h.zone(b.fire_zone(u, it), (255, 160, 70), int(22 + 18 * pulse), 170, 1.5, glow=False)
                if target is not None and b.in_fire_zone(u, it):
                    h.line(self.feet(u), self.feet(target), (255, 170, 80), 230, 3)
        if b.mech == "momentum" and hero.ds["momentum"] and hero.alive:     # разгон — свечение под героем
            k = hero.ds["momentum"] / max(1, b.hero_def.get("momentum_max", 5))
            h.ring(self.feet(hero), 0.42 + 0.2 * k, (255, 180, 90), int(120 + 100 * k * pulse), 2.2, squash=0.55)
        for u in b.foes():                                # прицел стрелка — красная нить к герою
            target = b.enemy_target(u)
            if u.ds["aim"] > 1 and target is not None and target.alive:
                h.line(self.feet(u), self.feet(target), (255, 50, 50), int(110 + 140 * pulse), 3)
                h.ring(self.feet(target), 0.3, (255, 70, 70), 220, 2)
        if self.zone_t > 0:
            h.zone(getattr(self, "_zone_cells", []), (255, 200, 120), int(200 * self.zone_t / 0.6), 0)
        for cue in self.view.vfx.cues:
            if isinstance(cue, Constellation):
                alpha = cue.flash_alpha(self.view.vfx.time)
                if alpha:
                    for cell in cue.cells:
                        h.cell(cell, (173, 112, 255), fill=alpha, edge=0, inset=.035)
        if hov is not None and hov.team == ENEMY and hov.alive:     # куда дойдёт враг
            h.zone(b.paths(hov, hov.speed), (255, 130, 100), 34, 150, 1.5, glow=False)
        if self.sel:
            card, mode = self.sel
            hero = b.card_actor(card)
            if hero is None:
                return
            u = card.d[mode]
            if u["target"] in M.HAND_TARGETS:
                return
            range_cells, targets = b.range_cells(card, mode), b.targets(card, mode)
            reach_spots = b.reach_spots(card, mode) if u["target"] == "reach" else {}
            h.zone(range_cells, (255, 205, 120), 30, 170, 1.5, glow=False)   # дальность — всегда
            for t in targets:
                h.cell(t.cell if hasattr(t, "cell") else t, (255, 230, 120), 50, 210, 0.1, 2)
            if u["target"] == "self" and targets and u.get("radius_fae"):
                ops = u.get("do", ())
                conditions = u.get("if", ()) if mode == "main" else ()
                primary = b.area_ops_radius(ops, (), None, {})
                radius = b.area_ops_radius(ops, conditions, None, {"card": card})
                if radius > primary:
                    cells = set(b.c.grid.in_radius(hero.cell, radius)) & b.c.grid.cells.keys()
                    h.zone(cells, (255, 140, 60), 30, 160, 1.5)
                if primary:
                    cells = set(b.c.grid.in_radius(hero.cell, primary)) & b.c.grid.cells.keys()
                    h.zone(cells, (255, 140, 60), 70, 230, 2.5)
            if u["target"] == "reach":                    # куда можно встать рядом с врагом
                for q in reach_spots:
                    h.ring(c(q), 0.12, (120, 220, 255), 230, 2, fill=120, glow=False)
            if u["target"] == "ballista_fire":
                victim = self.shot_pick[2] if self.shot_pick else None
                shooters = (b.ballista_shooters(victim, u.get("range", 6)) if victim is not None
                            else [unit for unit in b.ballistas if unit.charge])
                for shooter in shooters:
                    h.ring(self.feet(shooter), 0.49, (255, 215, 132), 230, 2.5, squash=0.55)
                    if victim is not None:
                        h.line(self.feet(shooter), self.feet(victim), (255, 206, 115), 130, 2, glow=False)
            if self.pick:                                  # рядом несколько — кого бить?
                pp = 0.5 + 0.5 * math.sin(ms / 140)
                h.cell(self.pick[2], (120, 220, 255), 60, 240, 0.04, 3, glow=True)
                for f in self.pick[3]:
                    h.ring(self.feet(f), 0.5, (255, 120, 80), int(120 + 120 * pp), 3)
            t, auto = self.aim()
            shot_origin = t.ballista if isinstance(t, BallistaShot) else None
            if shot_origin is not None:
                t = t.victim
            spot = isinstance(t, tuple) and len(t) == 2 and isinstance(t[0], tuple)
            if spot:                                       # встать сюда: клетка и тот, кого ударит
                if t[1] is not None:
                    h.ring(self.feet(t[1]), 0.48, (255, 230, 120), 240, 3)
                t = t[0]
            if t is not None:
                p = t.cell if hasattr(t, "cell") else t
                h.cell(p, (255, 250, 210), 40, 250, 0.0, 3, glow=True)
                if auto:                                   # отпустят где угодно — ударит сюда
                    pp = 0.5 + 0.5 * math.sin(ms / 140)
                    h.ring(self.feet(t) if hasattr(t, "cell") else c(p), 0.55, (255, 120, 80), int(120 + 120 * pp), 3)
                if u["target"] == "area":                  # область удара вокруг выбранной клетки
                    h.zone([q for q in b.c.grid.in_radius(p, b.effect_radius(u)) if q in b.c.grid.cells],
                           (255, 140, 60), 70, 230, 2.5)
                elif u["target"] == "enemy" and u.get("line_fae") and b.pierces(u):
                    h.zone(b.piercing_cells(t, u.get("range", 6)), (255, 140, 60), 70, 230, 2.5)
                elif u["target"] == "ballista_place":
                    for ray, victim in b.ballista_lines(origin=p):
                        color = (255, 206, 115) if victim is not None else (165, 184, 200)
                        h.zone(ray, color, 28, 145, 1.2, glow=False)
                elif u["target"] == "ballista_fire":
                    shooters = [shot_origin] if shot_origin else b.ballista_shooters(t, u.get("range", 6))
                    for shooter in shooters:
                        h.line(self.feet(shooter), self.feet(t), (255, 206, 115), 245, 3.5)
                path = None
                if u["target"] == "cell_step":
                    path = b.paths(hero, b.move_value(u, "step", card)).get(p)
                elif u["target"] == "cell_dash":
                    path = b.dash_paths(u.get("dash", 1)).get(p)
                elif u["target"] == "reach":
                    reach = b.paths(hero, u.get("reach", 1))
                    if spot:
                        path = reach.get(p)
                    else:
                        near = [q for q in reach if cheb(q, p) <= 1]
                        if near:
                            path = reach[min(near, key=lambda q: len(reach[q]))]
                if path:
                    h.path([self.feet(hero)] + [c(q) for q in path], (170, 255, 190), 235, 3)
        elif self.hover_cell and self.combat.grid.in_bounds(self.hover_cell) and self.mouse[1] < self.hand_area.y:
            h.cell(self.hover_cell, T.AMBER, 54, 220, 0.0, 2.5)     # клетка под курсором

    # ---------- отрисовка ----------

    def refresh_damage_previews(self):
        """Обновить зелёные числа на картах в руке под текущие баффы героя."""
        if getattr(self, "_preview_sig", None) == getattr(self, "_state_sig", None):
            return
        self._preview_sig = self._state_sig
        for c in getattr(self.game.run, "deck", []):
            c.preview = None
            c.preview_cost = None
        for c in self.b.hand:
            c.preview = {"main": self.b.damage_preview(c, "main"),
                         "alt": self.b.damage_preview(c, "alt")}
            c.preview_cost = self.b.effective_cost(c)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        self._refresh_state()
        self.refresh_damage_previews()
        v = self.view
        if v._cpu_tex is None:
            v._cpu_tex = make_textures()
        self.hints.clear()
        self.collect_hints(self.hints)
        if G.is_canvas(surf):
            self._canvas_seen = True
            if self._S != surf.S:                          # окно сменило размер — лица карт под новый
                self._S = surf.S
                self.hv.cache.clear()
                self.hv.zoom = max(1.4, 330 / (CW * surf.S))    # под мышью — не меньше ~330 пикселей в ширину
            v.painter.props(self.combat)                   # декор вокруг доски (и место травы) — по рельефу
            # Заставка — один кадр, затем земля строится синхронно, пока видно название боя.
            first = self._intro_frames == 0 and not getattr(self.game, "sync_ground", False)
            self._intro_frames += 1
            if not first and self.ground.img is None:
                self.warm()                                # заодно — всё, что иначе грузилось бы посреди боя
            ground = None if first else self.ground.surface(surf, self.combat, v.painter, self.life.decal_list(),
                                                            wait=True)
            if ground is None:
                self.draw_intro(surf)
                return
            if self.shown_t is None:
                self.shown_t = self.intro_t
            surf.native.blit(ground, (0, 0))
            self.hints.draw(surf)
            surf.pixel = True                              # фигурки, трава, декор — прямо в родное разрешение,
            try:                                           # пиксели арта — ближайшие (без слоя и растяжения кадра)
                v._draw_world(surf, self)
            finally:
                surf.pixel = False
            v.vfx.draw_cpu(surf.native, v._cpu_tex, v._cpu_cache, props=v.props, scale=surf.S,
                           offset=(surf.ox, surf.oy))
        else:                                              # обычная поверхность (тесты, снимки) — всё в один кадр
            surf.fill(T.BG)
            self.life.bake(v, self.combat)
            v.draw_world(surf, self)
            self.hints.draw(Plain(surf))
            for img, r in v.unit_blits:
                surf.blit(img, r)
            for img, pos in getattr(v, "world_overlays", ()):
                surf.blit(img, pos)
            v.vfx.draw_cpu(surf, v._cpu_tex, v._cpu_cache, props=v.props)
        self.draw_ui_overlay(surf)

    def draw_ui_dynamic(self, surf):
        """Поле поверх фона: цветы, фея, HP, намерения и цифры урона."""
        v = self.view
        for plant, left in self.plant_blooms:
            x, y = v.feet_pos(plant)
            img = v.scaled(v.sprite_of(plant), v.depth(plant)).copy()
            img.set_alpha(round(255 * min(1, left / .28)))
            surf.blit(img, (round(x - img.get_width() / 2), round(y - img.get_height() + 4)))
        if self.fae_flight is not None and self.fae_actor.alive:
            hero = self.fae_actor
            rect = next((r for r, unit in v.sprite_rects if unit is hero), None)
            if rect is not None:
                self.fae_flight.draw(surf, self.skin, rect, v.anim(hero).facing)
        v.icon_tips = []                                   # полоски HP и цифры урона — на чётком слое
        v._fc = self.forecast()
        self._active_units = self.active_units()
        try:
            for u in self.combat.units:                   # активные плашки; постоянные полоски — на земле
                if u.alive:
                    self.draw_unit_hud(surf, u, v._fc)
        finally:
            self._active_units = None
        self.draw_intents(surf)
        self.draw_idol_intents(surf)
        v._draw_fx(surf)                                   # цифры урона — поверх табличек намерений

    def draw_ui_top(self, surf):
        """Верхние мелочи поверх руки: сброс, цепочка, глаз, подсказка, тост, чтение, мешок."""
        if self.b.pending_discard:
            self.draw_discard_choice(surf)
        self.draw_chain_show(surf)
        self.draw_hand_target_link(surf)
        self.draw_eye(surf)
        if not self.ui_hidden:
            self.draw_tip(surf)
        if self.toast and not self.ui_hidden:
            T.text(surf, self.toast[0], (self.W // 2 - 140, self.H - 230), 18, (255, 200, 120), True,
                   center=True, shadow=True)
        if self.inspect is not None:                      # осмотр карты (удержание) или чтение (Shift)
            self.inspect.draw(surf, self.inspect.mouse or self.mouse)
        self.draw_help(surf)
        self.bag.draw(surf, self.game.run, self.b)
        if self.relic_choice is not None:
            self.draw_relic_choice(surf)

    def draw_ui_overlay(self, surf):
        """Интерфейс боя без земли и фигурок — для OpenGL-слоя или общей отрисовки."""
        self.draw_ui_dynamic(surf)
        if not self.ui_hidden:
            self._draw_panels(surf)
        self.draw_hand(surf)
        self.draw_ui_top(surf)

    def _blit_ui_bg(self, surf, skip=None):
        """Панели и рука — готовым фоном; карта под мышью рисуется поверх отдельно."""
        key = (self._state_sig[:-1], self.ui_hidden, self.help_open,
               len(self.b.draw_pile), len(self.b.discard), skip, self.hv.face_epoch)
        bg = self._ui_bg_surf
        if bg is None or bg.get_size() != surf.native.get_size():
            bg = self._ui_bg_surf = pygame.Surface(surf.native.get_size(), pygame.SRCALPHA)
            self._ui_bg_key = None
        if key != self._ui_bg_key:
            self._ui_bg_key = key
            bg.fill((0, 0, 0, 0))
            canvas = G.Canvas(bg)
            if not self.ui_hidden:
                self._draw_panels(canvas)
            self.draw_hand(canvas, energy=False, skip=skip, flying=False)
        surf.native.blit(bg, (0, 0))

    def draw_ui_fast(self, surf):
        self._blit_ui_bg(surf)
        self.draw_hand_energy(surf)
        self.draw_ui_dynamic(surf)
        self.draw_ui_top(surf)

    def _hand_animating(self):
        """Карты ещё выезжают/летят: рука живая, фон интерфейса пока не кэшируем."""
        if self.hv.flying:
            return True
        return any(not sp.fly and sp.age < 0.25 for sp in self.hv.sprites.values())

    def _ui_due(self):
        """Интерфейс в покое не перерисовывается; при наведении — 60 раз в секунду, в бою — каждый кадр."""
        b = self.b
        if self._ui_sig is None or self._state_sig != self._ui_sig:
            return True
        active = (b.enemy_phase or b.result is not None or self.job is not None or self.wait > 0
                  or self.inspect is not None or self.sel or self.hv.drag or self.hv.hover or self.hv.lifted
                  or self.hand_picks or self.discard_pick or self.chain_show
                  or self.relic_choice is not None or self.mouse != self._ui_mouse
                  or self._hand_animating())
        # В покое рука и панели стоят, но колба/подсказки/HP живут: дешёвый слой 60 раз в секунду.
        return self.hv.t - self._ui_t >= 1 / 60

    def draw_layers(self, world, ui, units=None, ui_static=None):
        """OpenGL: земля и фигурки — в world/units, частицы — на видеокарте, интерфейс — в ui."""
        w, h = world.get_size()
        gpu_ui = hasattr(ui, "gpu")
        ui_s = getattr(ui, "S", 1.0)
        if ui_s != self._S:
            self._S = ui_s
            self.hv.cache.clear()
            self.hv.zoom = max(1.4, 330 / (CW * ui_s))
        self.relayout(w, h)
        self._refresh_state()
        due = self._ui_due()                                # интерфейс — 60 Гц; фигурки и эффекты — каждый кадр
        self.ui_dirty = due and not gpu_ui
        v = self.view
        v.painter.props(self.combat)
        world_canvas = G.Canvas(world)
        world_canvas.set_layout(w, h)
        ground = self.ground.surface(world_canvas, self.combat, v.painter, self.life.decal_list(), wait=True)
        if ground is None:
            world.fill(T.BG)
            intro = ui if gpu_ui else G.Canvas(ui)
            with G.native(intro):
                self.draw_intro(intro)
            return
        if due:                                         # заставка ещё шла — интерфейс рисуем на первом кадре боя
            self._ui_t, self._ui_mouse = self.hv.t, self.mouse
            self._ui_sig = self._state_sig
            self.refresh_damage_previews()
            self.hints.clear()
            self.collect_hints(self.hints)
            if not gpu_ui:
                ui.fill((0, 0, 0, 0))
        v._prepare_props(self)
        decor = v._decor_surface(world.get_size())
        if ground is not self._world_src or world.get_size() != self._world_size or decor is not self._world_decor:
            world.fill(T.BG)                            # земля не меняется — не грузим мир в GL каждый кадр
            world.blit(ground, (0, 0))
            world.blit(decor, (0, 0))
            self._world_src, self._world_size, self._world_decor = ground, world.get_size(), decor
            self.world_dirty = True
        else:
            self.world_dirty = False
        # GPU-интерфейс перерисовывается каждый кадр, но это не повод замораживать фигурки:
        # покачивание, выстрелы и эффекты живут в units и должны обновляться всегда.
        skip_world = (not gpu_ui) and due and self._units_ready
        self.units_dirty = not skip_world
        if units is None:
            units = pygame.Surface(world.get_size(), pygame.SRCALPHA)
        if not skip_world:
            units.fill((0, 0, 0, 0))
            v.gl_camera = True
            v.plant_layer = True                        # трава вокруг доски уже нарисована — не рисуем её второй раз
            try:
                v._draw_world(units, self)
            finally:
                v.plant_layer = False
                self._units_ready = True
        if gpu_ui:
            skey = (self._state_sig[:-1], self.ui_hidden, self.help_open,
                    len(self.b.draw_pile), len(self.b.discard))
            if skey != self._gpu_static_key and ui_static is not None:
                self._gpu_static_key = skey
                ui_static.set_layout(w, h)
                with G.native(ui_static):
                    self._draw_panels(ui_static)
                    self.draw_hand(ui_static, energy=False, chrome=True, cards=False)
                self.ui_static_dirty = True
            else:
                self.ui_static_dirty = False
            self.ui_dirty = due
            if due:
                ui.set_layout(w, h)
                with G.native(ui):
                    self.hints.draw(ui)
                    self.draw_ui_dynamic(ui)
                    self.draw_hand_energy(ui)
                    self.draw_hand(ui, energy=False, chrome=False, cards=True)
                    self.draw_ui_top(ui)
        elif due:
            ui_canvas = G.Canvas(ui)
            ui_canvas.set_layout(w, h)
            hover = self.hv.drag or self.hv.lifted or self.hv.hover
            intro = any(not sp.fly and sp.age < 0.25 for sp in self.hv.sprites.values())
            flying = list(self.hv.flying)
            other = bool(self.inspect is not None or self.sel or self.hand_picks or self.discard_pick
                         or self.chain_show or self.relic_choice is not None or intro)
            with G.native(ui_canvas):
                if other:
                    self.hints.draw(Plain(ui_canvas))
                    self.draw_ui_overlay(ui_canvas)
                elif hover or flying:
                    self._blit_ui_bg(ui_canvas, skip=hover)
                    self.hints.draw(Plain(ui_canvas))
                    self.draw_hand_energy(ui_canvas)
                    self.draw_ui_dynamic(ui_canvas)
                    if hover:
                        self.hv.draw(ui_canvas, self.state_of, only=hover)
                    for sp in flying:
                        self.hv.draw(ui_canvas, self.state_of, only=sp.card.uid)
                    self.draw_ui_top(ui_canvas)
                else:
                    self._blit_ui_bg(ui_canvas)
                    self.hints.draw(Plain(ui_canvas))
                    self.draw_hand_energy(ui_canvas)
                    self.draw_ui_dynamic(ui_canvas)
                    self.draw_ui_top(ui_canvas)

    @property
    def vfx(self):
        return self.view.vfx

    def plane(self):
        return None

    def glow_layer(self):
        return self.view.glow_layer()

    def lab_frame(self):
        return self.view.lab_frame()

    def gpu_particles(self):
        self.view.gl_camera = True
        return self.view.gpu_particles()

    def complete_relic_choice(self, value):
        self.relic_choice = None
        self.chain_send = value
        self.chain_send_ready = True

    def resolve_player_discard(self, cards):
        current = self.job

        def job():
            yield from self.b.resolve_discard_gen(cards)
            if current is not None:
                yield from current

        self.run_job(job())

    def pointer_auto_target(self, pos, card, mode):
        return self.b.auto_target(card, mode)

    def handle_relic_choice(self, ev):
        if ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
        elif ev.type == pygame.MOUSEWHEEL:
            limit = max(0, len(self.relic_choice.options) - 6)
            self.relic_choice_offset = max(0, min(limit, self.relic_choice_offset - ev.y))
            self.relic_choice_hits = []
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE and self.relic_choice.allow_skip:
                self.complete_relic_choice(None)
            elif pygame.K_1 <= ev.key <= pygame.K_6:
                index = self.relic_choice_offset + ev.key - pygame.K_1
                if index < len(self.relic_choice.options):
                    self.complete_relic_choice(self.relic_choice.options[index][1])
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for rect, value in self.relic_choice_hits:
                if rect.collidepoint(ev.pos):
                    self.complete_relic_choice(value)
                    return
            clicked = self.cell_at(ev.pos)
            if clicked is not None:
                for _, value in self.relic_choice.options:
                    if self.relic_choice_cell(value) == clicked:
                        self.complete_relic_choice(value)
                        return

    def relic_choice_cell(self, value):
        p = getattr(value, "cell", value)
        if isinstance(p, tuple) and len(p) == 2 and all(type(x) is int for x in p) and self.b.c.grid.get(p):
            return p
        return None

    def draw_relic_choice(self, surf):
        choice = self.relic_choice
        visible = choice.options[self.relic_choice_offset:self.relic_choice_offset + 6]
        panel = pygame.Rect(self.W - 486, 128, 440, 138 + 44 * len(visible))
        T.frame(surf, panel, 248, accent=T.AMBER)
        for i, line in enumerate(T.wrap(choice.prompt, 17, panel.w - 30)):
            T.text(surf, line, (panel.x + 16, panel.y + 14 + 20 * i), 17, T.AMBER, True)
        self.relic_choice_hits = []
        if len(choice.options) > 6:
            first = self.relic_choice_offset + 1
            T.text(surf, f"{first}–{first + len(visible) - 1} из {len(choice.options)} · колесо",
                   (panel.x + 16, panel.bottom - 70), 12, T.TEXT_DIM)
        for i, (label, value) in enumerate(visible):
            rect = pygame.Rect(panel.x + 14, panel.y + 74 + 44 * i, panel.w - 28, 38)
            button(surf, rect, f"{i + 1}. {label}", self.mouse)
            self.relic_choice_hits.append((rect, value))
        if choice.allow_skip:
            decline = pygame.Rect(panel.x + 14, panel.bottom - 50, panel.w - 28, 38)
            button(surf, decline, "Пропустить (Esc)", self.mouse)
            self.relic_choice_hits.append((decline, None))
        if self.shown_t is not None and G.is_canvas(surf):  # бой проявляется из темноты заставки
            k = (self.intro_t - self.shown_t) / 0.5
            if k < 1:
                dim(surf, int(255 * (1 - k) ** 1.5))

    def warm(self):
        """Во время заставки: лица карт колоды, картинки и значки интерфейса, шрифты, спрайты — заранее,
        чтобы в бою ничего не грузилось с диска и не собиралось в первый раз (это и давало подлагивания)."""
        seen = set()
        for c in list(self.b.draw_pile) + list(self.b.hand) + list(getattr(self.game.run, "deck", [])):
            if id(c) in seen:
                continue
            seen.add(id(c))
            for st in ((True, True, False, None, False), (False, True, False, None, False),
                       (False, False, False, None, False), (False, False, False, None, True),
                       (True, True, False, None, True)):
                try:
                    CF.face(c, *st, width=self.face_w(), inverted=True)
                except Exception:                          # лицо карты — не повод не начать бой
                    break
        sk = self.skin
        for name in ("corner", "edge", "fill", "portrait", "orb", "button", "ribbon", "divider", "medallion",
                     "badge", "pip_on", "pip_off"):
            sk.art(name)
        for key in list(self.INTENT_ICON.values()) + [s[1] for s in self.STATES] + ["s_shield"]:
            sk.icon(key, 24)
        for size in (11, 12, 13, 14, 15, 16, 18):
            T.font(size)
            T.font(size, True)
        for u in self.combat.units:
            for flip in (False, True):
                self.view.sprite_of(u, flip)

    def draw_intro(self, surf):
        """Заставка боя, пока строится земля: тьма, название боя, этаж."""
        sk = self.skin
        surf.native.fill((8, 7, 6))
        b = self.b
        last = getattr(self.game.run, "last_floor", False)
        tag = ("босс главы" if last else "страж лестницы") if b.fight.get("boss") else             "элита" if b.fight.get("elite") else "бой"
        seal = f" · {b.seals[0].edef.get('seal_name', 'печать')}" if getattr(b, "seals", None) else ""
        k = min(1.0, self.intro_t / 0.4)
        col = tuple(int(c * k) for c in sk.p["title"])
        sk.text(surf, b.fight["name"], (self.W // 2, self.H // 2 - 18), 40, col, center=True, title=True)
        sk.text(surf, f"Этаж {self.game.run.depth} · {tag}{seal}", (self.W // 2, self.H // 2 + 26), 17,
                tuple(int(c * k) for c in sk.p["dim"]), center=True)
        for i in range(3):                                 # три огонька — идёт
            a = 0.5 + 0.5 * math.sin(self.intro_t * 5 - i * 0.9)
            pygame.draw.circle(surf, tuple(int(c * a * k) for c in sk.p["accent"]),
                               (self.W // 2 - 16 + i * 16, self.H // 2 + 62), 3)

    def forecast(self):
        """Прогноз урона выбранной карты по врагу под курсором: {индекс юнита: (урон, добьёт)}."""
        if not self.sel:
            return None
        card, mode = self.sel
        t = self.target_at(self.mouse)
        shot_origin = t.ballista if isinstance(t, BallistaShot) else None
        if shot_origin is not None:
            t = t.victim
        hero = self.b.card_actor(card)
        if t is None or not hasattr(t, "cell") or hero is None or t is hero:
            return None
        dmg = 0
        for op in card.d[mode].get("do", []):
            if op["op"] == "damage":
                dmg += self.b.hit_value(hero, t, op["n"])
            elif op["op"] == "body_slam":
                dmg += self.b.hit_value(hero, t, hero.shield + op.get("n", 0))
            elif op["op"] == "ballista_fire":
                shooters = self.b.ballista_shooters(t, card.d[mode].get("range", 6))
                if shot_origin is not None or len(shooters) == 1:
                    dmg += self.b.ballista_damage(op, t, ballista=shot_origin or shooters[0])
        if not dmg:
            return None
        return {self.combat.units.index(t): (dmg, dmg >= t.hp + t.shield)}

    # ---------- интерфейс (deck/skin.py: свой у героя, чётко в родном разрешении) ----------

    @property
    def skin(self):
        return SK.use(getattr(self.b.run, "hero_id", "merc"))

    INTENT_ICON = {"melee": "i_melee", "shot": "i_shot", "zone": "i_zone", "block": "i_block", "aim": "i_aim",
                   "heal": "i_heal", "roar": "i_roar", "charge": "i_charge", "pull": "i_pull", "guard": "i_guard",
                   "rally": "i_rally", "veil": "i_veil", "curse": "i_curse", "hex": "i_hex", "drown": "i_drown",
                   "summon": "i_summon", "idle": "i_aim"}
    # состояния значками: ключ, значок, цвет, слово для словаря
    STATES = [("momentum", "s_momentum", (255, 180, 90), "Разгон"), ("strength", "s_strength", (255, 150, 90), "Мощь"),
              ("weak", "s_weak", (200, 160, 255), "Слабость"), ("vulnerable", "s_vulnerable", (255, 140, 200), "Уязвимость"),
              ("burn", "s_burn", (255, 130, 60), "Горение"), ("poison", "s_poison", (150, 230, 90), "Яд"),
              ("wet", "s_wet", (120, 180, 255), "Мокрый"), ("thorns", "s_thorns", (170, 220, 120), "Шипы"),
              ("rage", "s_rage", (255, 90, 70), "Раж"), ("frost", "s_frost", (170, 220, 255), "Мороз"),
              ("stun", "s_stun", (255, 230, 120), "Оглушение"), ("focus", "s_focus", (255, 220, 120), "Фокус"),
              ("aim", "s_mark", (255, 120, 90), "Прицел"), ("veil", "s_veil", (190, 190, 225), "Туман"),
              ("mark", "s_mark", (255, 215, 110), "Метка"), ("bind", "s_fracture", (190, 170, 255), "Путы"),
              ("bleed", "s_bleed", (235, 70, 70), "Кровотечение"), ("counter", "s_counter", (255, 210, 150), "Контратака"),
              ("fracture", "s_fracture", (230, 190, 140), "Надлом"),
              ("evasion", "s_evasion", (190, 225, 255), "Уворот"),
              ("hunt", "s_mark", (255, 170, 90), "Преследование")]

    def intent_value(self, u, it):
        """Число на табличке медальона: урон, защита, сила…"""
        k = it.get("kind")
        if k in ("melee", "zone", "pull"):
            return self.b.intent_damage(u) or None
        if k == "shot":
            return self.b.intent_damage(u) if self.b.in_fire_zone(u, it) else "—"
        if k == "charge":
            target = self.b.enemy_target(u)
            return self.b.hit_value(u, target, it.get("dmg", 0)) if target is not None else None
        if k == "aim":
            return f"×{it.get('mult', 2)}"
        if k in ("block", "heal", "guard"):
            return it.get("n", 0)
        if k == "rally":
            return f"+{it.get('n', 1)}"
        if k in ("roar",):
            return it.get("weak", 1)
        if k in ("curse", "hex", "drown"):
            return it.get("n", 1)
        return None

    def draw_intents(self, surf):
        """Намерения — медальоны над головами: значок, число; название — над медальоном при наведении."""
        v = self.view
        sk = self.skin
        e = self.b.env_now
        if e:                                                  # природа: подпись над героем
            fx, fy = v.cam(v.feet_pos(self.b.hero))
            arrow = {(1, 0): " →", (-1, 0): " ←", (0, 1): " ↓", (0, -1): " ↑"}.get(e.get("dir"), "")
            col = (170, 215, 255) if e["kind"] == "gust" else (255, 160, 90)
            sk.text(surf, e["name"] + arrow, (fx, fy - v.unit_h(self.b.hero) - 40), 15, col, center=True, title=True)
        hov = v.pick_unit(self.mouse) if self.mouse[1] < self.hand_area.y else None
        t = self.hv.t
        for u in self.b.foes():
            it = u.intent
            fx, fy = v.cam(v.feet_pos(u))
            bar_y = fy - v.unit_h(u) - 2 - 4.5                 # верх полоски HP (draw_unit_hud)
            states = [s for s in self.state_badges(u) if s[3] != "Защита"]
            top = bar_y - (52 if states else 36)                # медальон с табличкой — над значками состояний
            if it:
                k = it["kind"]
                col = INTENT_COL.get(k, T.TEXT)
                bob = 1.5 * math.sin(t * 2 + u.id)
                sk.medallion(surf, (fx, top + bob), 20, self.INTENT_ICON.get(k, "i_melee"), col,
                             self.intent_value(u, it), t)
                if u is hov:
                    sk.text(surf, it["name"], (fx, top - 30), 15, col, center=True, title=True)
            if u is self.b.prey:                               # Метка добычи
                sk.badge(surf, (fx - 30, top + 4), 11, "s_mark", (255, 215, 110), "+3")

    def field_hover_unit(self):
        """Юнит под курсором на поле (если курсор не над рукой и не над панелями)."""
        if getattr(self, "mouse", (0, 0))[1] >= self.hand_area.y:
            return None
        try:
            return self.view.pick_unit(self.mouse)
        except Exception:
            return None

    def active_units(self):
        """Кому показывать полную плашку: выбранные, наведённые (поле/список/сад) и цель карты."""
        out = set()

        def add(u):
            if u is not None and hasattr(u, "id"):
                out.add(u)

        add(getattr(self, "selected", None))
        for u in (getattr(self, "selected_units", ()) or ()):
            add(u)
        add(self.field_hover_unit())
        add(getattr(getattr(self, "view", None), "hover_unit", None))
        add(getattr(self, "_intent_hover", None))
        mouse = getattr(self, "mouse", (0, 0))
        if mouse[1] < self.hand_area.y:
            for r, p in (getattr(self, "garden_rows", ()) or ()):
                if getattr(p, "alive", True) and r.collidepoint(mouse):
                    add(p)
            hc = getattr(self, "hover_cell", None)
            if hc is not None:
                for u in self.combat.units:
                    if u.alive and u.cell == hc:
                        add(u)
                        break
            if getattr(self, "sel", None):
                try:
                    t = self.target_at(self.mouse)
                except Exception:
                    t = None
                if isinstance(t, tuple):               # клетка или (клетка, необязательный враг)
                    if len(t) == 2 and isinstance(t[0], tuple):
                        add(t[1])
                else:
                    add(t)
                    add(getattr(t, "victim", None))
        return out

    def is_active_unit(self, u):
        cache = getattr(self, "_active_units", None)
        return u in (cache if cache is not None else self.active_units())

    def draw_ground_hud(self, surf):
        """Тонкие полоски HP на земле под ногами — рисуются в мировом слое до фигурок."""
        v = self.view
        c = self.combat
        for u in c.units:
            if not u.alive or u.id in v.fallen or u.id in v.gone or getattr(u, "merged", 0) > 0:
                continue
            if u.hidden and self.phase == "deploy":
                continue
            if u.obj and u.hp >= u.max_hp and u.team == 0:
                continue
            fx, fy = v.feet_pos(u)
            if u.obj:
                w, h = 30, 3
            elif getattr(u, "boss", False):
                w, h = 50, 5
            else:
                w, h = 38, 4
            x, y = round(fx - w / 2), round(fy + 7)
            pygame.draw.rect(surf, (14, 11, 9), (x - 1, y - 1, w + 2, h + 2), border_radius=2)
            k = max(0.0, min(1.0, u.hp / max(1, u.max_hp)))
            if k > 0:
                col = (105, 190, 255) if u.team != ENEMY else T.mix((235, 70, 55), (130, 215, 90), k)
                pygame.draw.rect(surf, col, (x, y, max(1, round(w * k)), h), border_radius=2)
            if u.shield:
                sw = max(1, round(w * min(1.0, u.shield / max(1, u.max_hp))))
                pygame.draw.rect(surf, (236, 242, 255), (x, y, sw, max(2, h - 2)), border_radius=1)

    def draw_unit_hud(self, surf, u, fc=None):
        """Над фигуркой — полная плашка только у активного (выбран/наведён/цель) юнита."""
        if not self.is_active_unit(u):
            return
        v = self.view
        sk = self.skin
        fx, fy = v.cam(v.feet_pos(u))
        top = fy - v.unit_h(u)
        if getattr(u, "statue", None):                  # статуя Жреца: медальон намерения, без полоски
            return
        if u.obj:
            if self.b.garden is not None and getattr(u, "plant_id", None) and not self.ui_hidden:
                hot = self.hover_cell == u.cell or any(p is u and r.collidepoint(self.mouse)
                                                       for r, p in self.garden_rows)
                ELF.draw_plant(surf, sk, self.b.garden, u, fx, top, hot)
            if u.hp >= u.max_hp and u.team == 0:
                return
            r = pygame.Rect(0, 0, 40, 6)
            r.center = (fx, top + 10)
            self.hp_bar(surf, r, u.hp, u.max_hp, col=(200, 180, 150))
            if u in self.b.ballistas:
                col = (236, 205, 130) if u.charge else (150, 149, 140)
                sk.badge(surf, (fx, top - 8), 10, "s_ballista", col, f"{u.charge}/{u.charge_max}")
            return
        bw = 62 if u.boss else 52
        r = pygame.Rect(0, 0, bw, 9)
        r.center = (fx, top - 2)
        hero = u.team != ENEMY
        k = max(0.0, u.hp / max(1, u.max_hp))
        col = (90, 180, 255) if hero else T.mix((235, 70, 55), (130, 215, 90), k)
        f = (fc or {}).get(self.combat.units.index(u)) if fc else None
        # Роща отдельно рассчитывает потерю здоровья и защиты, включая пробитие.
        split = f and len(f) == 3
        lost = f[0] + u.shield if split else (f[0] if f else 0)
        self.hp_bar(surf, r, u.hp, u.max_hp, u.shield, col=col, ticks=True,
                    lost=lost, kill=bool(f and f[1]), t=self.hv.t)
        if u.shield:
            sk.badge(surf, (r.x - 9, r.centery), 9, "s_shield", (150, 190, 255), u.shield)
        states = [s for s in self.state_badges(u) if s[3] != "Защита"]
        x = fx - (len(states[:5]) - 1) * 10
        for icon, scol, n, _w in states[:5]:
            sk.badge(surf, (x, r.y - 12), 8, icon, scol, n)
            x += 20
        if f:                                                  # прогноз — справа от полоски, не под намерением
            s = "добьёт" if f[1] else f"−{f[0]}"
            if split and f[2] and not f[1]:
                s = (f"−{f[0]} · " if f[0] else "") + f"щит −{f[2]}"
            sk.text(surf, s, (r.right + 6 + sk.size(s, 14, True)[0] / 2, r.centery), 14,
                    (255, 120, 90) if f[1] else (255, 230, 150), center=True, title=True)

    def draw_idol_intents(self, surf):
        """Жрец: над статуей — медальон её свитка-намерения (смысл, число); при наведении — название."""
        b = self.b
        if b.idols is None:
            return
        v = self.view
        sk = self.skin
        hov = v.pick_unit(self.mouse) if self.mouse[1] < self.hand_area.y else None
        for st in b.idols.statues:
            m, name, n = b.idols.intent_of(st)
            fx, fy = v.cam(v.feet_pos(st))
            top = fy - v.unit_h(st) - 30
            col = tuple(st.god["color"])
            sk.medallion(surf, (fx, top + 1.5 * math.sin(self.hv.t * 2 + st.id)), 14, MEANING_ICON[m], col,
                         n if n else None, self.hv.t)
            lv = b.idols.level(st)
            if lv:                                             # уровень бога — значком у медальона
                sk.badge(surf, (fx + 20, top - 12), 8, "", col)
                sk.text(surf, str(lv), (fx + 20, top - 12), 11, (255, 250, 235), center=True, title=True)
            if st is hov:
                sk.text(surf, f"{st.god['name']}: {name}", (fx, top - 28), 15, col, center=True, title=True)

    def mechanics_lines(self):
        """Короткие правила элит и боссов, которые всегда видны в шапке."""
        b = self.b
        out = []
        for u in getattr(b, "seals", []) or []:
            d = u.edef or {}
            short = d.get("seal_short") or d.get("seal_about", "")
            if short:
                out.append((f"Элита · {d.get('seal_name', 'Печать')}: {short}", False))
        short = getattr(b, "boss_rule_short", "")
        if short:
            out.append((f"Босс · {getattr(b, 'boss_rule_name', 'Босс')}: {short}", False))
        if not out:                                        # элита без печати: её главная фишка из описания
            shown = 0
            for u in b.foes():
                d = u.edef or {}
                if not (d.get("elite") or d.get("boss")):
                    continue
                text = (d.get("about_base") or d.get("about") or "").strip()
                for prefix in ("Элита.", "Босс.", "Элита:", "Босс:"):
                    if text.startswith(prefix):
                        text = text[len(prefix):].strip()
                        break
                first = text.split(".")[0].strip()
                if not first:
                    continue
                tag = "Босс" if d.get("boss") else "Элита"
                out.append((f"{tag} · {u.name}: {first}", False))
                shown += 1
                if shown >= 2:
                    break
        state = getattr(b, "boss_rule_state", "")
        name = getattr(b, "boss_rule_name", "")
        if state and name and state.startswith(name + ": "):
            state = state[len(name) + 2:]
        if state:
            out.append((f"Сейчас: {state}", True))
        return out

    def draw_mechanics(self, surf):
        """Отдельная плашка по центру сверху: главная особенность элиты/босса."""
        lines = self.mechanics_lines()
        if not lines:
            return
        sk = self.skin
        max_w = max(320, min(760, self.W - 560))
        wrapped = []
        for text, dim in lines:
            parts = T.wrap(text, 14, max_w - 36)
            wrapped.append((parts, dim))
        widths = [sk.size(p, 14, not dim)[0] for parts, dim in wrapped for p in parts]
        w = min(max_w, max(widths) + 40) if widths else max_w
        h = sum(len(parts) * 20 for parts, _ in wrapped) + 14
        r = pygame.Rect((self.W - w) // 2, 84, w, h)
        sk.panel(surf, r, 236, accent=True)
        y = r.y + 8
        for parts, dim in wrapped:
            for part in parts:
                color = (205, 180, 135) if dim else (245, 200, 110)
                sk.text(surf, part, (r.centerx, y), 14, color, center=True, title=not dim)
                y += 20

    def _draw_panels(self, surf):
        """Верх, список врагов и механика — редко меняющиеся панели: кэш на состояние боя."""
        if not (G.is_canvas(surf) and surf.identity):
            self.draw_top(surf)
            self.draw_side(surf)
            self.draw_mechanics(surf)
            return
        key = (self._state_sig[:-1], self.help_open, self.ui_hidden)
        img = self._panel_cache.get("all")
        if img is None or img[0] != key or img[1].get_size() != surf.native.get_size():
            if img is None or img[1].get_size() != surf.native.get_size():
                img = (key, pygame.Surface(surf.native.get_size(), pygame.SRCALPHA))
            else:
                img = (key, img[1])
                img[1].fill((0, 0, 0, 0))
            self.draw_top(img[1])
            self.draw_side(img[1])
            self.draw_mechanics(img[1])
            self._panel_cache["all"] = img
        src = img[1]
        w = src.get_width()
        for area in (pygame.Rect(0, 0, w, max(150, 24 + self.side_height())),
                     pygame.Rect(w - 280, 0, 280, 330),
                     pygame.Rect(w // 2 - 390, 76, 780, 120)):
            area = area.clip(src.get_rect())
            surf.native.blit(src, area.topleft, area=area)

    def draw_top(self, surf):
        """Слева сверху — плашка этажа: название боя, ход, золото; реликвии рядом."""
        b = self.b
        sk = self.skin
        last = getattr(self.game.run, "last_floor", False)
        tag = (" · босс главы" if last else " · страж лестницы") if b.fight.get("boss") else \
            " · элита" if b.fight.get("elite") else ""
        title = f"{b.fight['name']}{tag}"
        w = max(sk.size(title, 21, True)[0], 200) + 36
        r = pygame.Rect(278, 10, min(w, self.W - 640), 68 if b.garden is not None else 60)
        sk.panel(surf, r, 228, accent=True)
        sk.text(surf, title, (r.x + 18, r.y + 7), 21, sk.p["title"], title=True)
        sk.text(surf, f"Этаж {self.game.run.depth} · ход {b.turn}", (r.x + 18, r.y + 35), 14, sk.p["dim"])
        gx = r.x + 18 + sk.size(f"Этаж {self.game.run.depth} · ход {b.turn}", 14)[0] + 18
        pygame.draw.circle(surf, (120, 84, 20), (gx + 6, r.y + 45), 7)
        pygame.draw.circle(surf, (250, 206, 92), (gx + 6, r.y + 45), 6)
        pygame.draw.circle(surf, (255, 240, 170), (gx + 4, r.y + 43), 2)
        sk.text(surf, str(self.game.run.gold), (gx + 17, r.y + 35), 14, (250, 214, 120))
        self.bag.bar(surf, self.game.run, (r.x + 6, r.bottom + 8), self.mouse, battle=self.b)   # предметы
        hr = self.help_rect
        hot = hr.collidepoint(self.mouse) or self.help_open
        sk.badge(surf, hr.center, 15, "", sk.p["accent"] if hot else (150, 130, 110))
        sk.text(surf, "?", hr.center, 20, sk.p["title"] if hot else sk.p["dim"], center=True, title=True)

    @property
    def help_rect(self):
        return pygame.Rect(self.W - 302, 20, 30, 30)

    @property
    def eye_rect(self):
        return pygame.Rect(self.W - 340, 20, 30, 30)

    def draw_eye(self, surf):
        """Значок-глаз рядом с «?»: скрыть интерфейс боя (Tab). Скрыт — глаз закрыт."""
        sk = self.skin
        r = self.eye_rect
        hot = r.collidepoint(self.mouse)
        col = sk.p["accent"] if hot else (150, 130, 110)
        ink = sk.p["title"] if hot else sk.p["dim"]
        key = (self.ui_hidden, hot, tuple(ink), tuple(col), sk.id)
        img = _EYE_CACHE.get(key)
        if img is None:
            img = pygame.Surface((36, 36), pygame.SRCALPHA)
            cv = G.Canvas(img)
            cv.set_layout(36, 36)
            sk.badge(cv, (18, 18), 15, "", col)
            pts_top = [(9 + i, 18 - round(5 * math.sin(math.pi * i / 18))) for i in range(19)]
            pygame.draw.lines(cv, ink, False, pts_top, 2)
            if self.ui_hidden:
                for dx in (-5, 0, 5):
                    pygame.draw.line(cv, ink, (18 + dx, 19), (18 + dx * 1.3, 23), 2)
            else:
                pts_bot = [(9 + i, 18 + round(5 * math.sin(math.pi * i / 18))) for i in range(19)]
                pygame.draw.lines(cv, ink, False, pts_bot, 2)
                pygame.draw.circle(cv, ink, (18, 18), 3)
            if len(_EYE_CACHE) > 24:
                _EYE_CACHE.clear()
            _EYE_CACHE[key] = img
        surf.blit(img, (r.centerx - 18, r.centery - 18))
        if hot:
            sk.text(surf, "Показать интерфейс (Tab)" if self.ui_hidden else "Скрыть интерфейс (Tab)",
                    (r.centerx, r.bottom + 12), 13, sk.p["text"], center=True)

    def toggle_ui(self):
        from ui import settings
        self.ui_hidden = not self.ui_hidden
        settings.SETTINGS["descent_hide_ui"] = self.ui_hidden
        if getattr(self.game, "save_settings", True):
            settings.save()

    @property
    def log_rect(self):
        return pygame.Rect(self.W - 254, 21, 224, 24)

    def state_badges(self, u):
        """[(значок, цвет, число, слово)] — состояния фигурки."""
        ds = u.ds
        out = []
        for key, icon, col, word in self.STATES:
            n = ds.get(key, 0)
            if key == "aim":
                n = n if n > 1 else 0
            if n:
                out.append((icon, col, n if not isinstance(n, bool) else "", word))
        if u.shield:
            out.insert(0, ("s_shield", (150, 190, 255), u.shield, "Защита"))
        if u is self.b.hero and self.b.stance:
            name, _, color = M.FIELD_STANCES[self.b.stance]
            out.insert(0, (f"s_stance_{self.b.stance}", color, "", name))
        return out

    def side_height(self):
        """Высота панели героя; подклассы могут добавить сюда блок питомцев/стихий."""
        return 124 + (10 if self.b.garden is not None else 0)

    def draw_side_extra(self, surf, r):
        """Дополнительный блок внутри панели героя (например, счётчик фей)."""

    def draw_side(self, surf):
        """Панель героя: портрет, имя, здоровье, состояния значками; журнал — свёрнут (L)."""
        b = self.b
        sk = self.skin
        h = b.hero
        edge_space = 10 if b.garden is not None else 0
        r = pygame.Rect(14, 10, 248, self.side_height())
        sk.panel(surf, r, 236, accent=True)
        pc = (r.x + (44 if edge_space else 40), r.y + 42)
        portrait_skin = HM.skin("priest") if getattr(h, "art_sprite", None) == "volkhv" else sk
        port = portrait_skin.art("portrait")
        native, S, pt = SK.ctx(surf)
        if b.mech == "fae":
            size = round(60 * S)
            img = ELF.portrait((size, size))
        else:
            img = None
        if img is None and port is not None:
            img = SK._remember(("portrait", portrait_skin.id, round(60 * S)),
                               lambda: pygame.transform.smoothscale(port, (round(60 * S), round(60 * S))))
        if img is not None:
            x, y = pt(pc)
            native.blit(img, (round(x - img.get_width() / 2), round(y - img.get_height() / 2)))
        else:
            sk.badge(surf, pc, 22, "", sk.p["accent"])
            sk.text(surf, h.name[:1], pc, 26, sk.p["title"], center=True, title=True)
        sk.text(surf, h.name, (r.x + 72, r.y + 12), 20, sk.p["title"], title=True)
        bar = pygame.Rect(r.x + 72, r.y + 40, r.w - 86, 16)          # здоровье: тёмный жёлоб, красная полоса
        self.hp_bar(surf, bar, h.hp, h.max_hp, h.shield)
        sk.text(surf, f"{max(0, h.hp)} / {h.max_hp}", bar.center, 13, (255, 244, 236), center=True)
        if b.idols is not None:                                # Жрец: уровни богов пантеона
            gl = " · ".join(f"{st.god['name']} {b.idols.level(st)}" for st in b.idols.statues)
            sk.text(surf, gl, (r.x + 12, r.y + 72), 13, sk.p["dim"], outline=False)
        if b.idols is None:
            resource = f"Жар {h.ds['heat']}" if b.mech == "heat" else f"Энергия {b.energy}/{b.max_energy}"
            sk.text(surf, resource, (r.x + 74, r.y + 63), 14, T.TEXT)
        if getattr(b.run, "endless", False) and getattr(b.run, "stats", None):
            st = b.run.stats
            sy = r.y + (90 if b.idols is not None else 82)
            sk.text(surf, f"ур. {st.level} · ATK {st.atk} · DEF {st.dfn}", (r.x + 74, sy),
                    13, sk.p["dim"])
        x = r.x + 26
        y = r.y + 105
        self._state_tips = []
        states = self.state_badges(h) + [("s_power", (200, 150, 255), "", f"Сила: {c.name}") for c in b.powers]
        if b.double_attacks:
            states.insert(0, ("s_power", (255, 220, 120), b.double_attacks, "Двойной залп"))
        for icon, col, n, word in states[:8]:
            sk.badge(surf, (x, y), 13, icon, col, n)
            self._state_tips.append((pygame.Rect(x - 15, y - 15, 30, 30), word, n))
            x += 30
        self.draw_side_extra(surf, r)
        if not self.show_journal:
            return
        lr = self.log_rect
        log_panel = lr.inflate(20, 16)
        if self.log_open:
            log_panel.height += 140
        sk.panel(surf, log_panel, 236)
        hot = lr.collidepoint(self.mouse)
        col = sk.p["accent"] if hot else sk.p["dim"]
        tx, ty = lr.x + 9, lr.y + 9                        # стрелка: вниз — открыт, вправо — свёрнут
        pygame.draw.polygon(surf, col, [(tx - 5, ty - 3), (tx + 5, ty - 3), (tx, ty + 3)] if self.log_open else
                            [(tx - 3, ty - 5), (tx + 3, ty), (tx - 3, ty + 5)])
        sk.text(surf, "Журнал  (L)", (lr.x + 20, lr.y), 13, col, outline=False)
        if self.log_open:
            yy = lr.bottom + 4
            lines = []
            for text, col in b.log[-14:]:
                for ln in wrap(text, 14, lr.w - 10):
                    lines.append((ln, col))
            for ln, col in lines[-7:]:
                sk.text(surf, ln, (lr.x + 4, yy), 14, col, outline=False)
                yy += 19

    def hp_bar(self, surf, r, hp, mx, shield=0, col=(206, 52, 44), ticks=False, lost=0, kill=False, t=0.0):
        native, S, pt = SK.ctx(surf)
        nr = pygame.Rect(*[round(v) for v in pt(r.topleft)], round(r.w * S), round(r.h * S))
        k = max(0.0, min(1.0, hp / max(1, mx)))
        key = ("hp", nr.size, round(k * 200), bool(shield), tuple(col), ticks)

        def make():
            out = pygame.Surface(nr.size, pygame.SRCALPHA)
            c = max(2, nr.h // 3)
            out.blit(SK.apply_mask(SK.vgrad(nr.w, nr.h, [(0, (12, 8, 8)), (1, (34, 22, 20))]),
                                   SK.mask(nr.size, SK.chamfer(nr.w, nr.h, c))), (0, 0))
            fw = max(0, round((nr.w - 4) * k))
            if fw > 2:
                g = SK.vgrad(fw, nr.h - 4, [(0, SK.lighter(col, 0.45)), (0.45, col), (1, SK.darker(col, 0.45))])
                out.blit(SK.apply_mask(g, SK.mask((fw, nr.h - 4), SK.chamfer(fw, nr.h - 4, max(1, c - 2)))), (2, 2))
            if ticks:                                          # деления по 10%
                for i in range(1, 10):
                    x = 2 + (nr.w - 4) * i / 10
                    pygame.draw.aaline(out, (12, 8, 6), (x, nr.h * (0.25 if i != 5 else 0.12)), (x, nr.h - 2),
                                       max(1, round(S * 0.6)))
            pts = SK.chamfer(nr.w - 1, nr.h - 1, c)
            for a_, b_ in zip(pts, pts[1:] + pts[:1]):
                pygame.draw.aaline(out, (150, 190, 255) if shield else (90, 66, 50), a_, b_, max(1, round(S)))
            return out
        native.blit(SK._remember(key, make), nr.topleft)
        if shield:                                             # щит — светлая полоса по верху
            sw = round(min(nr.w - 4, (nr.w - 4) * shield / max(1, mx)))
            pygame.draw.rect(native, (236, 242, 255), (nr.x + 2, nr.y + 1, sw, max(1, round(2 * S))))
        if lost or kill:                                       # прогноз удара — мигающий отрезок
            x1 = nr.x + 2 + (nr.w - 4) * k
            x0 = nr.x + 2 if kill else nr.x + 2 + (nr.w - 4) * max(0.0, (hp + shield - lost) / max(1, mx))
            if x1 - x0 >= 1:
                pulse = 0.55 + 0.45 * math.sin(t * 8)
                c2 = T.mix((255, 240, 160), (255, 255, 255), pulse)
                pygame.draw.rect(native, c2, (round(x0), nr.y + 2, max(2, round(x1 - x0)), nr.h - 4))

    def face_w(self, zoom=1.0):
        """Ширина лица карты в пикселях экрана: в покое или под мышью (крупно) — текст пишется в этом размере."""
        return round(CW * self._card_scale * self._S * zoom)

    def card_face(self, card, st, zoom=1.0):
        return CF.face(card, *st, width=self.face_w(zoom), inverted=True)

    @staticmethod
    def _card_state_sig(card):
        return (card.uid, card.uses, card.lvl, card.ready, getattr(card, "seal", None),
                tuple(card.picks), repr(getattr(card, "alt_up", None)),
                id(getattr(card, "base", None)), getattr(card, "temporary_rules", None),
                bool(getattr(card, "manual", False)), getattr(card, "preview_cost", None))

    def _refresh_state(self):
        """Пока бой не изменился, карты не пересчитывают цели заново каждый кадр."""
        b = self.b
        units = tuple((u.id, u.cell, u.alive, u.hp, u.shield, repr(u.intent),
                       tuple(sorted((k, v) for k, v in u.ds.items()
                                    if isinstance(v, (int, float, bool, str))))) for u in b.c.units)
        hazards = tuple(sorted((p, c.hazard) for p, c in b.c.grid.cells.items() if c.hazard))
        retained = tuple(sorted((uid, v[0], v[1]) for uid, v in
                                getattr(b, "retained_card_discounts", {}).items() if len(v) == 2))
        voyage_props = {}
        voyage = getattr(b, "v", None)
        if voyage is not None:
            voyage_props = voyage.s.get("props", {})
        battle_dyn = tuple(sorted(
            (str(uid), int(p.get("damage", 0) or 0), int(p.get("memory", 0) or 0),
             tuple(sorted((p.get("stacks") or {}).items())))
            for uid, p in voyage_props.items()
        ))
        flags = (
            bool(getattr(b, "_free_cast", False)),
            getattr(getattr(b, "_free_cast_card", None), "uid", None),
            getattr(getattr(b, "free_source", None), "uid", None),
            getattr(getattr(b, "quietus_card", None), "uid", None),
            bool(getattr(b, "echoing", False)),
            getattr(getattr(b, "echo_card", None), "uid", None),
            getattr(b, "seal_first_lock", None),
            getattr(b, "stance", None),
            bool(getattr(b, "rhythm_free", False)),
            tuple(sorted(getattr(b, "lead_discounts", ()))),
            retained,
            getattr(b.hero, "hp", 0), getattr(b.hero, "shield", 0),
            tuple(sorted(getattr(b, "prices", {}).items())),
            tuple(sorted(getattr(b, "tax", {}).items())),
            getattr(b, "hand_effect_uid", None),
            tuple(sorted(getattr(b, "bonus", {}).items())),
            tuple(sorted(getattr(b, "stack", {}).items())),
            tuple(sorted(getattr(b, "kept", {}).items())),
            tuple(sorted(getattr(b, "ages", {}).items())),
            tuple(sorted(getattr(b, "held_light", {}).items())),
            tuple(sorted(getattr(b, "temper", {}).items())),
            getattr(b, "walked", 0), bool(getattr(b, "blood", False)),
            tuple(sorted(getattr(b, "half", ()))),
            int(b.garden.ring_attack(b.hero.cell)) if getattr(b, "garden", None) is not None else 0,
            battle_dyn,
        )
        sig = (b.turn, b.energy, b.played, tuple(self._card_state_sig(c) for c in b.hand),
               units, hazards, b.result is not None,
               b.hero.ds.get("heat"), b.hero.ds.get("fae"), b.hero.ds.get("momentum"),
               getattr(self.game.run, "gold", 0),
               self.sel[0].uid if self.sel else None, flags, self.hv.hover)
        if sig != self._state_sig:
            self._state_sig = sig
            self._state_cache.clear()

    def state_of(self, c):
        hit = self._state_cache.get(c.uid)
        if hit is not None:
            return hit
        b = self.b
        sel_uid = self.sel[0].uid if self.sel else None
        hit = self._state_cache[c.uid] = (
            b.can_play(c, "main"), b.can_play(c, "alt"), c.uid in (self.hv.hover, sel_uid),
            b.hero.ds["heat"] if c.levels else None, b.lit(c))
        return hit

    def can_play_cached(self, c, mode):
        """can_play на время одного кадра: несколько панелей спрашивают одно и то же."""
        key = (c.uid, mode)
        hit = self._state_cache.get(key)
        if hit is None:
            hit = self._state_cache[key] = self.b.can_play(c, mode)
        return hit


    def hint_text(self):
        """Подсказка по текущему действию — над рукой."""
        b = self.b
        if b.result:
            return None
        if self.chain_pick:
            card, mode = self.chain_pick
            tg = card.d[mode]["target"]
            what = "клетку" if tg in ("cell_step", "cell_dash", "cell_any") else \
                "область" if tg == "area" else "цель"
            return f"Цепочка: выберите {what} для «{card.name}»"
        if self.busy:
            return "Ход врагов…" if b.enemy_phase else None
        if self.prayer:
            card, st, _ = self.prayer
            spec = SPEC[st.statue][card.d["meaning"]]
            return f"{st.god['name']} — {spec[1]}: {spec[2]} · выберите цель · ПКМ — отмена"
        if self.pick:
            return "Рядом несколько врагов — щёлкните, кого ударить"
        if self.shot_pick:
            return "Выберите баллисту для залпа · ПКМ — отмена"
        if self.sel:
            card, mode = self.sel
            tg = card.d[mode]["target"]
            if tg == "statue":
                return "Отпустите свиток на статую — наведите на статую, и видно, что сделает её бог"
            if tg == "reach":
                return "Выберите клетку, куда встать (можно зайти врагу за спину) · ПКМ — повернуть карту"
            if tg == "cell_step":
                if card.d[mode].get("allow_stay"):
                    return "Выберите клетку для шага или щёлкните по герою, чтобы остаться"
                return "Выберите клетку для шага"
            if tg == "copy_hand":
                return "Выберите карту в руке для копирования · ПКМ — отмена"
            if tg in M.HAND_TARGETS:
                need = card.d[mode].get("count", 1)
                if self.drag:
                    return f"Отпустите на карте в руке ({len(self.hand_picks)}/{need}) · ПКМ — повернуть"
                return f"Выберите карты в руке ({len(self.hand_picks)}/{need}) · ПКМ — отмена"
            if tg == "ballista_fire":
                return "Выберите цель залпа на подсвеченной линии"
            if tg == "self":
                if self.b.ballistas and M.can_buff_ballista(card.d[mode]):
                    return "Выберите героя или баллисту для усиления"
                return "Отпустите над полем — сыграть" if self.drag else "Щёлкните по полю — сыграть"
            if self.drag:
                return "Отпустите над целью · без цели — ударит ближайшего · ПКМ — повернуть карту"
            return "Выберите цель · ПКМ — повернуть карту"
        if b.idols is not None and b.walk_left > 0:
            return f"Кликните клетку — пройти (шагов: {b.walk_left}) · тяните свиток на статую"
        if not any(self.can_play_cached(c, "main") or self.can_play_cached(c, "alt") for c in b.hand):
            return "Ходов больше нет — Space: конец хода"
        return None

    def draw_attachment_label(self, surf):
        """Названия прививок под курсором. Сами прививки рисуются на лице карты."""
        garden = getattr(self.b, "garden", None)
        uid = self.hv.hover
        grafts = garden.attachments.get(uid) if garden else None
        sp = self.hv.sprites.get(uid)
        if not grafts or sp is None:
            return
        r = self.hv.rect_of(sp)
        label = " · ".join(att["card"].name for att in grafts)
        w = T.font(13, True).size(label)[0] + 20
        x = max(6, min(r.centerx - w // 2, self.W - w - 6))
        tab = pygame.Rect(x, max(6, r.top - 29), w, 25)
        pygame.draw.rect(surf, (34, 28, 18), tab, border_radius=7)
        pygame.draw.rect(surf, self.skin.p["accent"], tab, 1, border_radius=7)
        T.text(surf, label, tab.center, 13, self.skin.p["title"], True, center=True)

    def draw_attachment_reveal(self, surf):
        """Короткий показ прививки справа — не перекрывает поле и центр."""
        if not self.attach_show:
            return
        card = self.attach_show[0]
        w = 140
        h = round(w * CF.FH / CF.FW)
        x = self.W - 24 - w
        if self.chain_show is not None:                       # цепочка занимает правый край — встаём левее
            x -= 175 + 30
        r = pygame.Rect(x, 205, w, h)
        if r.bottom > self.hand_area.y - 8:
            r.y = max(176, self.hand_area.y - 8 - h)
        T.frame(surf, r.inflate(18, 28), 245, accent=self.skin.p["accent"])
        CF.blit_card(surf, r, card, hot=True)
        T.text(surf, "Прививка", (r.centerx, r.y - 20), 12, self.skin.p["title"],
               True, center=True, shadow=True)
        T.text(surf, "сработала", (r.centerx, r.bottom + 10), 11, self.skin.p["dim"], center=True,
               shadow=True)

    def hand_order(self):
        return self.b.hand

    def draw_hand_target_link(self, surf):
        """Золотая нить от выбранной карты к карте-цели в руке."""
        if self.busy or self.relic_choice is not None or self.inspect is not None or not self.sel:
            return
        card, mode = self.sel
        if card.d[mode].get("target") not in M.HAND_TARGETS or card not in self.b.hand:
            return
        dst_uid = getattr(self.hv, "target", None)
        dst_card = next((c for c in self.b.hand if c.uid == dst_uid), None)
        if dst_card is None or dst_card is card:
            return
        a, b = self.hv.top_of(card.uid), self.hv.top_of(dst_card.uid)
        if a is None or b is None:
            return
        left, right = pygame.Vector2(a), pygame.Vector2(b)
        span = right - left
        if span.length() < 6:
            return
        ctrl = (left + right) * 0.5 + pygame.Vector2(0, -min(46.0, 16.0 + span.length() * 0.12))
        points = []
        for i in range(21):
            t = i / 20.0
            p = left * (1 - t) ** 2 + ctrl * (2 * t * (1 - t)) + right * t * t
            points.append((round(p.x), round(p.y)))
        pygame.draw.lines(surf, (36, 25, 10), False, points, 7)
        pygame.draw.lines(surf, (196, 143, 47), False, points, 4)
        pygame.draw.aalines(surf, (255, 226, 142), False, points)
        phase = (self.hv.t * 0.85) % 1.0
        pos = phase * (len(points) - 1)
        i = min(len(points) - 2, int(pos))
        f = pos - i
        px = points[i][0] * (1 - f) + points[i + 1][0] * f
        py = points[i][1] * (1 - f) + points[i + 1][1] * f
        pygame.draw.circle(surf, (96, 60, 16), (round(px), round(py)), 7)
        pygame.draw.circle(surf, (255, 236, 166), (round(px), round(py)), 4)

    def _draw_hand_cached(self, surf, skip=None, flying=True):
        """Рука рисуется прямо: пять карт дешевле, чем большой прозрачный слой с ними."""
        self.hv.draw(surf, self.state_of, skip=skip, flying=flying)

    def draw_hand_energy(self, surf):
        """Колба энергии (или жар, бусы, энергия эльфа) — меняется каждый кадр, поэтому вне общего слоя руки."""
        b = self.b
        sk = self.skin
        ex, ey = 70, T.SCREEN_H - 112
        if b.mech == "heat":
            HR.heat(surf, sk, (ex, ey - 10), b.hero.ds["heat"], b.hero_def.get("overheat", 8),
                    self.shown_heat, self.hv.t)
        elif b.idols is not None:
            HR.beads(surf, sk, (ex, ey - 10), b.walk_left, b.walk_max, self.shown_steps, self.hv.t)
        elif self.elf_energy:
            ELF.draw_energy(surf, sk, ex, ey - 24, b.energy, b.max_energy,
                            fraction=self.shown_energy, t=self.hv.t)
        else:
            self.draw_energy_orb(surf, sk, (ex, ey))
            sk.text(surf, "энергия", (ex, ey - 48), 15, T.AMBER, center=True, title=True)

    def draw_hand(self, surf, energy=True, skip=None, flying=True, chrome=True, cards=True):
        b = self.b
        sk = self.skin
        if self._warm_i < len(b.hand) and self.hv.face is not None:
            card = b.hand[self._warm_i]
            st = self.state_of(card)
            self.hv.face(card, (st[0], st[1], True, st[3], st[4]), 1.4 if self._warm_zoom else 1.0)
            if not self._warm_zoom:
                self._warm_i += 1
            self._warm_zoom = not self._warm_zoom
        ex, ey = 70, T.SCREEN_H - 112                    # энергия (или жар) и стопки
        if chrome:
            sk.tray(surf, self.H - 220, self.H, alpha=68)
        if energy:
            self.draw_hand_energy(surf)
        if self.ui_hidden:                                    # скрыт интерфейс: только карты и энергия
            self.deck_pile_rect = self.discard_pile_rect = None
            if cards:
                self._draw_hand_cached(surf, skip=skip, flying=flying)
            return
        if chrome:
            self.draw_mechanic(surf, 14, ey - 168)
            self.deck_pile_rect = self.pile(surf, (60, self.H - 34), len(b.draw_pile), self.draw_pile_label)
            self.discard_pile_rect = self.pile(surf, (self.W - 240, self.H - 40), len(b.discard),
                                               "сброс", side=-1)
        if cards:
            self.draw_attachment_label(surf)
            self._draw_hand_cached(surf, skip=skip, flying=flying)
            self.draw_attachment_reveal(surf)
        if self.sel and self.sel[0].d[self.sel[1]]["target"] in M.HAND_TARGETS:
            target_uid = getattr(self.hv, "target", None)
            native = surf.native if G.is_canvas(surf) else surf
            for card in b.targets(*self.sel):
                sprite = self.hv.sprites.get(card.uid)
                if sprite is not None:
                    rect = self.hv.rect_of(sprite).inflate(7, 7)
                    rect = surf.rect(rect) if G.is_canvas(surf) else rect
                    hot = card.uid == target_uid or card in self.hand_picks
                    pygame.draw.rect(native, (255, 231, 166) if hot else T.SELECT, rect,
                                     width=4 if hot else 2, border_radius=9)
        if not getattr(self.hv, "focus_fx", False) and self.sel and self.sel[0].d[self.sel[1]]["target"] != "self" and self.mouse[1] < self.hand_area.y + 20:
            t, auto = self.aim()                              # без стрелки: цель видна по подсветке на поле
            ok = t is not None
            label = ("основное" if self.sel[1] == "main" else "простое") + (
                ": ближайший" if auto else ": цель" if ok else "")
            sk.text(surf, label, (self.mouse[0] + 18, self.mouse[1] + 12), 14,
                    (255, 225, 110) if ok else sk.p["dim"])
        sk.button(surf, self.end_rect, "Конец хода", self.end_rect.collidepoint(self.mouse),
                  on=not self.busy and not b.result, size=19, glow=False)

    def draw_discard_choice(self, surf):
        """Подсказка и подсветка выбранных карт для сброса (Адажио)."""
        need = min(self.b.pending_discard, len(self.b.hand))
        for c in self.discard_pick:
            sp = self.hv.sprites.get(c.uid)
            if sp is not None:
                pygame.draw.rect(surf, T.SELECT, self.hv.rect_of(sp).inflate(7, 7), 3, border_radius=8)
        text = f"Сбросьте карты: {len(self.discard_pick)}/{need} · клик по карте — выбрать"
        w = T.font(15, True).size(text)[0] + 38
        r = pygame.Rect((self.W - w) // 2, self.hand_area.top - 42, w, 36)
        T.frame(surf, r, 245, accent=T.SELECT)
        T.text(surf, text, r.center, 15, T.TEXT, True, center=True)

    def draw_chain_show(self, surf):
        """Показ карты, которую только что сыграла Цепочка: справа, не перекрывая центр."""
        c = self.chain_show
        if c is None:
            return
        dur = max(0.35, self.chain_dur)
        t = min(max(0.0, self.chain_t), dur)
        k = min(1.0, t / 0.12, max(0.0, (dur - t) / 0.18))
        if k <= 0.01:
            return
        w = round((175 + 6 * min(1.0, t / 0.16)) * (0.96 + 0.04 * k))
        h = round(w * CF.FH / CF.FW)
        cr = pygame.Rect(0, 0, w, h)
        cr.topright = (self.W - 24, 205)
        if cr.bottom > self.hand_area.y - 8:
            cr.y = max(176, self.hand_area.y - 8 - h)
        pr = pygame.Rect(cr.x - 18, cr.y - 34, cr.w + 36, cr.h + 70)
        T.frame(surf, pr, 238, accent=(130, 255, 165), fill=(18, 14, 11))
        T.text(surf, "ЦЕПОЧКА", (cr.centerx, pr.y + 8), 20, (130, 255, 170), True,
               center=True, shadow=True)
        T.text(surf, "играет сама · бесплатно", (cr.centerx, pr.bottom - 24), 13, (200, 225, 200),
               center=True, shadow=True)
        CF.blit_card(surf, cr, c, main_ok=True, alt_ok=False, hot=True, alpha=int(255 * k),
                     lit=("chain",))

    def draw_energy_orb(self, surf, sk, center):
        HR.liquid_orb(surf, sk, center, self.b.energy, self.b.max_energy, self.shown_energy, self.hv.t)

    def draw_mechanic(self, surf, x, y):
        """Особенность героя — плашкой над энергией: разгон, пассивка Охотницы, жар и перегрев."""
        b = self.b
        sk = self.skin
        ds = b.hero.ds
        lines = []
        if b.garden is not None:
            bottom = min(y + 62, self.hand_area.top - 8)
            top, self.garden_rows = ELF.draw_garden(surf, sk, b.garden, x, bottom, self.mouse, self.hover_cell)
            return top
        if b.mech == "momentum":
            mx = b.hero_def.get("momentum_max", 5)
            r = pygame.Rect(x, y, 160, 50)
            sk.panel(surf, r, 228)
            sk.text(surf, "Разгон" + (" · не гаснет" if ds["keep_mom"] else ""), (r.x + 14, r.y + 5), 15,
                    sk.p["title"], title=True)
            sk.text(surf, f"+{ds['momentum']}", (r.right - 14, r.y + 5), 15, sk.p["text"], right=True, title=True)
            sk.pips(surf, r.x + 14, r.y + 30, mx, ds["momentum"], w=(r.w - 28 - 4 * (mx - 1)) / mx, h=10, gap=4)
            return r.y
        if b.mech == "hunter":
            lines = []
            for mod, label in (("hunter_range", "Дальний выстрел"),
                               ("hunter_mark", "Метка добычи"),
                               ("hunter_quiver", "Колчан"),
                               ("hunter_chain", "Цепная реакция")):
                if b.has_mod(mod):
                    lines.append((label, sk.p["title"]))
            if b.prey is not None:
                lines.append((f"Добыча: {b.prey.name}", (255, 220, 120)))
            if ds["ranged_bonus"]:
                lines.append((f"Азарт: дальние +{ds['ranged_bonus']}", sk.p["text"]))
            if ds["focus"]:
                lines.append(("Следующий выстрел ×2", (255, 220, 120)))
            if ds.get("hunt"):
                lines.append((f"Преследование: {ds['hunt']}", (255, 220, 120)))
            if ds.get("evasion"):
                lines.append((f"Уворот: {ds['evasion']}", (190, 225, 255)))
            if not lines:
                lines = [("Охотница", sk.p["title"])]
        elif b.mech == "heat":
            hd = b.hero_def
            lines = [("Жар: " + ("ПЕРЕГРЕВ в конце хода!" if ds["heat"] > hd.get("overheat", 8)
                                 else f"перегрев выше {hd.get('overheat', 8)}"),
                      (255, 120, 80) if ds["heat"] > hd.get("overheat", 8) else (255, 190, 130))]
            if ds["heat_regen"]:
                lines.append((f"Сердце феникса: +{ds['heat_regen']} жара за ход", sk.p["text"]))
            if ds["heat"] <= hd.get("overheat", 8) and not ds["heat_regen"] and b.turn > 1:
                return
        if not lines:
            return
        lines = [(ln, col) for s, col in lines for ln in wrap(s, 13, 150)]   # узко: правее начинается рука
        w = max(sk.size(s, 13)[0] for s, _ in lines) + 30
        r = pygame.Rect(x, y + 50 - len(lines) * 18 - 12, w, len(lines) * 18 + 12)
        sk.panel(surf, r, 228)
        for i, (s, col) in enumerate(lines):
            sk.text(surf, s, (r.x + 14, r.y + 5 + i * 18), 14 if i == 0 else 13, col, title=i == 0)
        return r.y

    def pile(self, surf, pos, n, label, side=1):
        x, y = pos
        hit = pygame.Rect(x - 26, y - 52, 84, 76)
        bk = self.hv.back
        for k in range(min(3, max(1, n))):
            r = pygame.Rect(x - 16 + k * 2, y - 22 - k * 2, 32, 48)
            if bk is not None and n:                                   # стопка рубашкой вверх
                if G.is_canvas(surf):
                    surf.blit_hd(bk, r.center, 0, r.w / bk.get_width())
                else:
                    surf.blit(pygame.transform.smoothscale(bk, r.size), r)
                continue
            pygame.draw.rect(surf, (52, 38, 26) if n else (30, 24, 20), r, border_radius=4)
            pygame.draw.rect(surf, T.PANEL_EDGE, r, 1, border_radius=4)
        self.skin.badge(surf, (x + 24 * side, y - 6), 11, "", self.skin.p["accent"])
        self.skin.text(surf, str(n), (x + 24 * side, y - 6), 13, (255, 246, 230), center=True, title=True)
        self.skin.text(surf, label, (x + 2, y + 13), 11, self.skin.p["dim"], center=True)
        return hit

    def tip_box(self, surf, lines, anchor, width=320):
        """Подсказка в панели героя: [(текст, цвет, заголовок?)] у точки anchor."""
        sk = self.skin
        out = []
        for s, col, head in lines:
            for ln in wrap(s, 15 if head else 13, width):
                out.append((ln, col, head))
        w = max(sk.size(s, 15 if hd else 13, hd)[0] for s, _, hd in out) + 30
        h = sum(22 if hd else 17 for _, _, hd in out) + 18
        x = min(anchor[0] + 18, self.W - w - 8)
        y = max(8, anchor[1] - h - 10)
        box = pygame.Rect(x, y, w, h)
        sk.panel(surf, box, 246, cut=8)
        yy = y + 9
        for s, col, hd in out:
            sk.text(surf, s, (x + 15, yy), 15 if hd else 13, col, title=hd, outline=False)
            yy += 22 if hd else 17

    def draw_tip(self, surf):
        for r, word, n in getattr(self, "_state_tips", []):            # значок состояния героя под мышью
            if r.collidepoint(self.mouse):
                pc = next((c for c in self.b.powers if word == f"Сила: {c.name}"), None)
                info = (word, M.plain(M.power_text(pc.d["main"]["power"]))) if pc is not None else M.lookup(word)
                name, text = info if info else (word, "")
                self.tip_box(surf, [(f"{name} {n}" if n not in ("", True) else name, self.skin.p["title"], True)] +
                             ([(text, self.skin.p["text"], False)] if text else []), self.mouse, 260)
                return
        idols = self.b.idols
        if idols is not None and self.mouse[1] < self.hand_area.y:
            st, card = None, None
            if self.prayer:                                   # свиток лежит на статуе — что сделает
                card, st, _ = self.prayer
            elif self.sel and self.sel[0].d[self.sel[1]].get("target") == "statue":
                t = self.view.pick_unit(self.mouse, lambda v: getattr(v, "statue", None), reach=10)
                if t is None:                                 # или клетка статуи под мышью
                    cell = self.cell_at(self.mouse)
                    t = next((x for x in idols.statues if x.cell == cell), None)
                if t is not None:
                    st, card = t, self.sel[0]
            if st is not None:
                sk = self.skin
                col = tuple(st.god["color"])
                lines = [(t, col if head else sk.p["text"], head) for t, head in idols.cast_lines(st, card)]
                v = self.view
                x, y = v.cam(v.feet_pos(st))
                self.tip_box(surf, lines, (x + 30, y - v.unit_h(st) - 40), 360)
                return
            u = self.view.pick_unit(self.mouse)
            if u is not None and getattr(u, "statue", None) and not self.sel:
                sk = self.skin
                col = tuple(u.god["color"])
                lines = [(t, col if head else sk.p["text"], head) for t, head in idols.describe(u)]
                self.tip_box(surf, lines, self.mouse, 380)
                return
        u = self.view.pick_unit(self.mouse)
        if u in self.b.ballistas and self.mouse[1] < self.hand_area.y and not self.sel:
            sk = self.skin
            lines = [(u.name, (236, 205, 130), True),
                     (f"Прочность {u.hp}/{u.max_hp} · Заряды {u.charge}/{u.charge_max}", sk.p["text"], False),
                     ("В начале хода +1 заряд, картой +2. Для залпа выберите цель на прямой линии.",
                      sk.p["text"], False)]
            buffs = (("Мощь", u.ds["strength"]), ("Дальний урон", u.ds["ranged_bonus"]),
                     ("К следующему залпу", u.ds.get("shot_empower")), ("Удвоенные залпы", u.ds.get("double_attacks")))
            bonus = [f"{name} +{n}" for name, n in buffs if n]
            if u.ds["focus"]:
                bonus.append("Фокус")
            if u.ds.get("double_next"):
                bonus.append("Следующий залп ×2")
            if bonus:
                lines.insert(2, (" · ".join(bonus), sk.p["title"], False))
            self.tip_box(surf, lines, self.mouse, 270)
            return
        if u is None or not u.alive or u.team != ENEMY or self.sel or self.mouse[1] > self.hand_area.y:
            return
        if any(isinstance(cue, Constellation) for cue in self.view.vfx.cues):
            return
        self.enemy_tip(surf, u)

    def enemy_tip(self, surf, u):
        self.tip_box(surf, self.enemy_tip_rows(u), self.mouse)

    def enemy_tip_rows(self, u):
        sk = self.skin
        d = u.edef or {}
        it = u.intent or {}
        lines = [(u.name, (255, 160, 130), True),
                 (f"HP {u.hp}/{u.max_hp}" + (f", защита {u.shield}" if u.shield else "") + f", ход {u.speed} кл.",
                  sk.p["text"], False)]
        st = [f"{w.lower()} {n}" if n not in ("", True) else w.lower() for _, _, n, w in self.state_badges(u)
              if w != "Защита"]
        if st:
            lines.append((" · ".join(st), (255, 210, 150), False))
        expl = {"melee": "подойдёт и ударит, если дотянется — отойди дальше его хода или защищайся",
                "shot": "стоит и стреляет по подсвеченной зоне (дальность и обзор) — выйди из неё или "
                        "спрячься за укрытие; вне зоны он только перебегает",
                "zone": "удар по отмеченным клеткам — уйди из зоны",
                "block": "получит защиту", "aim": "займёт позицию и прицелится: следующий выстрел сильнее",
                "heal": "вылечит раненого союзника", "roar": "слабость целям рядом",
                "charge": "рывок по отмеченной линии: кто на ней — получит удар и толчок; уйди с линии",
                "pull": "утянет цель к себе (дальность и обзор, как у стрелка) и ударит",
                "guard": "защита всем своим рядом", "rally": "сила всем своим рядом",
                "veil": "уйдёт в туман: картами издали не достать, только вплотную или по области",
                "curse": "подложит «Тину» в сброс: мусорная карта, отскрести стоит 1 энергию",
                "hex": "сглаз: на следующий ход меньше карт", "drown": "утащит карты из колоды до конца боя",
                "summon": "призовёт подмогу"}.get(it.get("kind"), "")
        if it:
            lines.append((f"{it['name']} — {expl}", INTENT_COL.get(it.get("kind"), sk.p["text"]), False))
        if d.get("about"):
            lines.append((d["about"], sk.p["dim"], False))
        if d.get("boss_rule_text"):
            lines.append((d["boss_rule_text"], (245, 200, 110), False))
        if d.get("seal_about"):
            lines.append((d["seal_about"], (245, 200, 110), False))
        return lines

    def draw_help(self, surf):
        """Справка по управлению (? или H/F1)."""
        if not self.help_open:
            return
        sk = self.skin
        dim(surf, 120)
        rows = self.help_rows()
        r = pygame.Rect(0, 0, 720, 70 + len(rows) * 34)
        r.center = (self.W // 2, self.H // 2 - 40)
        sk.panel(surf, r, 250, accent=True)
        sk.text(surf, "Управление", (r.centerx, r.y + 26), 24, sk.p["title"], center=True, title=True)
        y = r.y + 58
        for k, v in rows:
            sk.text(surf, k, (r.x + 28, y), 15, sk.p["accent"], title=True)
            sk.text(surf, v, (r.x + 200, y + 1), 14, sk.p["text"], outline=False)
            y += 34

    def help_rows(self):
        return [("Сыграть карту", "тяните карту на цель и отпустите — или щёлкните карту, затем цель"),
                ("Без цели", "атака, отпущенная где угодно, бьёт ближайшего врага"),
                ("Повернуть карту", "ПКМ (и на лету, пока тянете): сверху — простое применение за 0"),
                ("Подробно", "держите карту нажатой; Shift — читать, наводя на слова"),
                ("Уровень карты", "колесо мыши над картой (Пиромантка)"),
                ("Враг", "наведите — намерение, ход и куда дойдёт"),
                ("Конец хода", "Space или кнопка справа внизу"),
                ("Намерения", "Красный — атака, синий — защита, зелёный — лечение"),
                ("Журнал", "L — развернуть в панели героя"),
                ("Предметы", "I или клик по значкам под названием боя — сумка"),
                ("Скрыть интерфейс", "Tab или глаз рядом с «?» — останутся карты, энергия, намерения, HP и состояния"),
                ("Esc", "закрыть чтение или снять выбор; выйти из боя нельзя"),
                ("Справка", "H, F1 или «?» — закрыть: любой клик, Esc")]

    def ui_event(self, ev):
        """Справка, сумка и журнал: True — событие съедено."""
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_TAB:
            self.toggle_ui()
            return True
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.eye_rect.collidepoint(ev.pos):
            self.toggle_ui()
            return True
        if not self.help_open and not self.ui_hidden and self.bag.event(ev):
            return True
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_h, pygame.K_F1):
                self.help_open = not self.help_open
                return True
            if self.help_open and ev.key == pygame.K_ESCAPE:
                self.help_open = False
                return True
            if self.show_journal and ev.key == pygame.K_l:
                self.log_open = not self.log_open
                return True
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.help_open:
                self.help_open = False
                return True
            if self.help_rect.collidepoint(ev.pos):
                self.help_open = True
                return True
            if self.show_journal and self.log_rect.collidepoint(ev.pos):
                self.log_open = not self.log_open
                return True
        return False
