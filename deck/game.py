"""Забег «Спуска»: карта этажа → узел (бой, элита, костёр, торговец, страж) → награда, прозрения → карта →
… страж лестницы → следующий этаж (враги сильнее). Конец — гибель героя: итог — глубина."""
from collections import OrderedDict
from pathlib import Path

import pygame

from sim import expedition as X
from sim.data import GameData

from ui import audio, settings, theme as T
from . import card_seals
from . import cardface as CF
from . import milestones as MS
from . import model as M
from . import profile as P
from .battle import Battle
from .relic_run import CREST, RELICS as RUN_RELICS, tagged_candidates, tagged_card
from .sound import SoundPanel
from .screens.album import AlbumScreen, CompactDeckScreen, DeckScreen, LoadoutScreen
from .screens.battle import BattleScreen
from .screens.blisters import BlisterScreen
from .screens.end import EndScreen, PauseMenu
from .screens.map import MapScreen
from .screens.rendering import chapter_art
from .screens.rewards import ChestScreen, ChoiceScreen
from .screens.shop import ShopScreen
from .party import PartyBattle, PartyRun
from .party_ui import PartyBattleScreen, PartyCamp, PartyMapScreen, PartySelect

CAMP_HEAL = 0.3


class DescentGame:
    def __init__(self, seed=None, gd=None, save_path=None):
        """save_path — куда сохранять забег (descent.py: save/descent_run.json); None — не сохранять (тесты)."""
        self.save_path = save_path
        path = Path(save_path) if save_path else None
        self.party_save_path = str(path.with_stem(path.stem + "_party")) if path else None
        self.endless_save_path = str(path.with_stem(path.stem + "_endless")) if path else None
        self.profile_path = str(path.with_name("descent_profile.json")) if path else None
        self.profile = P.load(self.profile_path) if self.profile_path else P.default()
        self.save_error = None
        from .terrain import warm_up
        warm_up()                                         # материалы земли — в фоне, к первому бою готовы
        self.gd = gd or X.expedition_data(GameData())     # поля боёв, фигурки и враги нынешней игры
        self.seed = seed
        self.frame = None                                 # последний кадр боя — фон под выбором
        self._imgs = {}
        self.atlas_thumbs = OrderedDict()
        self.data = M.load()
        self.sound = SoundPanel()                         # F10: громкость музыки поверх любого экрана
        self.run = None
        self.pause = None                                 # меню Esc поверх небатальных экранов
        self.fps_changed = False                          # предел кадров изменён — пересоздать окно
        self.quit_requested = False
        self.sandbox_active = False                       # идёт тестовый бой с полигона
        self.sandbox_screen = None
        self._sandbox_seed_before = None
        self.fusion_left = 0                              # кузня слияния: слияний за визит
        self._replacement_card = None                     # Бездна-замена: карта, ждущая замены
        self.new_run()

    def new_run(self):
        """Новый забег — из лагеря у входа."""
        audio.set_context("menu")
        self.run = None
        self.node = None
        self.frame = None
        self.pause = None
        self._replacement_card = None
        from .screens.camp import CampScreen
        self.scene = CampScreen(self)

    def open_sandbox(self):
        """Полигон: выбрать героя, колоду и противников и сразу проверить бой."""
        from .sandbox import SandboxScreen
        if self.sandbox_screen is None:
            self.sandbox_screen = SandboxScreen(self)
        self.sandbox_screen.back = self.scene
        self.sandbox_active = False
        self.pause = None
        audio.set_context("menu")
        self.scene = self.sandbox_screen

    def open_party(self):
        self.scene = PartySelect(self, self.scene)

    def start_party(self, heroes):
        self.run = PartyRun(self.data, heroes, self.seed)
        self.node = None
        self.frame = None
        self.pause = None
        self.to_party_map()

    def continue_party(self):
        from . import save as SV

        loaded = SV.load(self.data, self.party_save_path, mode="party") if self.party_save_path else None
        if loaded is None:
            return False
        self.run, nid = loaded
        self.node = self.run.floor.nodes.get(nid) if nid and self.run.floor else None
        self.to_party_map()
        return True

    def save_party(self):
        if not self.party_save_path or self.run is None or self.run.hp <= 0:
            return
        from . import save as SV

        node = self.node["id"] if self.node else self.run.floor.node if self.run.floor else None
        try:
            SV.save(self.run, path=self.party_save_path, node=node)
            self.save_error = None
        except OSError as exc:
            self.save_error = str(exc)
            if hasattr(self.scene, "toast"):
                self.scene.toast = (f"Не удалось сохранить отряд: {exc}", 4.0)

    def start_party_battle(self, fight=None):
        self.pause = None
        self.frame = None
        audio.set_context("boss" if (self.node or {}).get("type") == "boss" else "battle")
        fight = fight or (self.node or {}).get("fight")
        if fight is None:
            return
        self.scene = PartyBattleScreen(self, PartyBattle(self.gd, self.run, fight))

    def party_camp_rest(self):
        run = self.run
        if not run.can_rest():
            self.to_party_map("Костёр: здоровье полное")
            return
        run.rest()
        self.to_party_map("Костёр: отряд отдохнул, павшие вернулись")

    def party_camp_insight(self):
        """Костёр отряда: прозрение карты из общего альбома."""
        run = self.run
        cards = sorted([c for c in run.album if c.growth_next()], key=lambda c: (c.cid, c.tier, c.uid))
        if not cards:
            self.to_party_map("Костёр: прозревать нечего")
            return

        def picked(card):
            opts = card.options()
            if not opts:
                self.scene = PartyCamp(self)
                return

            def done(k):
                card.choose(k)
                self.to_party_map(f"Прозрение у костра: «{card.name}» — {opts[k][0]}")
            self.scene = ChoiceScreen(self, f"Прозрение: {card.name}",
                                      f"«{card.name}» получит одну из трёх ветвей. Цена может вырасти.",
                                      [(label, c, k) for k, (label, c) in enumerate(opts)], done,
                                      skip=lambda: setattr(self, "scene", PartyCamp(self)), back=self.frame)
        self.scene = DeckScreen(self, "Прозрение у костра", cards,
                                lambda: setattr(self, "scene", PartyCamp(self)), on_pick=picked,
                                sub="Выберите карту из альбома отряда: она получит ветвь прозрения")

    def leave_party_camp(self):
        self.to_party_map()

    def to_party_map(self, toast=None):
        self.autosave()
        audio.set_context(self.map_context())
        self.scene = PartyMapScreen(self)
        if toast:
            self.scene.toast = (toast, 4.0)

    def party_over(self, battle):
        run = self.run
        battle.finish_into_run()
        won = battle.result == "victory"
        if not won:
            self.end_run()
            self.scene = EndScreen(self, False, [
                f"Последний бой · «{battle.fight['name']}»",
                f"Побеждено врагов · {run.kills}",
                f"Глава · {run.chapter_name or '—'} · этаж {run.depth}"],
                title="Отряд пал")
            return
        run.fight += 1
        run.heal_living(.1)
        kind = (self.node or {}).get("type", "battle")
        gold = run.gold_for(kind)
        run.gold += gold
        note = f"Победа: +{gold} золота"
        if kind == "elite":
            run.add_blister("rare")
            note += " · трофей элиты: редкий блистер"
        elif kind == "boss":
            run.add_blister("epic")
            note += " · трофей стража: эпический блистер"
        self._party_note = note
        self._elite = kind == "elite"
        self._boss = kind == "boss"
        self._battle_run_relics = getattr(battle, "run_relics", None)
        choices = list(self._battle_run_relics.victory_choices()) if self._battle_run_relics else []
        self._victory_relic_choices(choices, then=self._party_insight)

    def _party_insight(self):
        ready = self.run.insights()
        if not ready:
            self._party_after_rewards()
            return
        audio.set_context("camp")
        card = ready[0]
        opts = card.options()
        self.scene = ChoiceScreen(self, f"Прозрение: {card.name}",
                                  f"Прозрение сработало за {card.uses} основных применений — какой она станет? "
                                  "(цена может вырасти)",
                                  [(label, c, k) for k, (label, c) in enumerate(opts)],
                                  lambda k: (card.choose(k), self._party_insight()), back=self.frame)

    def _party_heal(self, k):
        for hid in self.run.hero_ids:
            cap = self.run.hero_defs[hid]["hp"]
            hp = self.run.hp_by_hero[hid]
            if hp > 0:
                self.run.hp_by_hero[hid] = hp + int((cap - hp) * k)

    def _party_after_rewards(self):
        run = self.run
        if getattr(self, "_elite", False):
            self._elite = False
            self._battle_run_relics = None

            def after_elite(toast=None):
                msg = f"{self._party_note}. {toast}" if toast else self._party_note
                self.to_party_map(msg)
            self.offer_relics(2, "Трофей элиты", after_elite, source="elite")
            return
        if getattr(self, "_boss", False):
            self._boss = False
            self._battle_run_relics = None
            if run.last_floor:
                self.end_run()
                n = len(run.chapters)
                self.scene = EndScreen(self, True, [
                    f"Пройдено глав: {n} — до «{run.chapter_name}» включительно. Отряд у самого дна.",
                    f"Выиграно боёв: {run.fight} · убито врагов: {run.kills} · реликвий: {len(run.relics)}",
                    f"Колода: {len(run.deck)} карт · прозрений: {sum(c.tier for c in run.deck)}",
                    f"Золото: {run.gold}"], title="Отряд прошёл спуск")
                return
            new_chapter = run.chapter_end

            def down(toast=None):
                k = 1.0 if new_chapter else run.floor_cfg["boss_heal"]
                self._party_heal(k)
                run.next_floor()
                self.node = None
                if new_chapter:
                    i = run.chapter_at()[0] + 1
                    msg = f"Глава {i}: {run.chapter_name}. Этаж {run.depth} — {run.floor_name}"
                else:
                    msg = f"Спуск: этаж {run.depth} — {run.floor_name}"
                parts = [self._party_note, toast, msg]
                self.to_party_map(". ".join(p for p in parts if p))
            self.offer_relics(3, "Сокровище стража", down, source="boss")
            return
        self._battle_run_relics = None
        self.to_party_map(self._party_note)

    def abandon_run(self):
        """Выйти из забега в выбор героя (сохранение удаляется)."""
        if self.run is not None:
            self.end_run()
        self.run = None
        self.node = None
        self.frame = None
        self.pause = None
        self.new_run()

    def open_pause(self):
        """Esc вне боя: пауза с выходом из забега/игры."""
        if self.pause is not None or isinstance(self.scene, BattleScreen):
            return
        opts = [("Продолжить", "resume")]
        if isinstance(self.scene, EndScreen):
            opts.append(("В главное меню", "menu"))
        elif self.run is not None and self.run.hp > 0:
            opts.append(("Выйти из забега", "abandon"))
        opts.append(("Выйти из игры", "quit"))
        opts.append(("Настройки", "settings"))
        self.pause = PauseMenu(self, opts)

    def start_run(self, hero="merc", variant=None, starter=None, difficulty="easy", route=None,
                  milestone=None, focus=None):
        if milestone is None:
            milestone = self.profile.get("last_milestone", MS.DEFAULT)
        milestone = min(MS.clamp(milestone),
                        MS.clamp(self.profile.get("max_milestone", MS.DEFAULT)))
        self.profile["last_milestone"] = milestone
        if self.profile_path:
            self.profile = P.save(self.profile, self.profile_path)
        self.run = M.Run(data=self.data, seed=self.seed, hero=hero, variant=variant, starter=starter,
                         difficulty=difficulty, route=route, milestone=milestone, focus=focus)
        self.node = None
        self.to_map()

    def start_endless(self, hero="merc", variant=None, replace_mode=False):
        """Бездна: бесконечная карта, босс каждые 7 узлов.

        replace_mode — фиксированная колода: после боя новая карта обязана заменить старую.
        """
        run = M.Run(data=self.data, seed=self.seed, hero=hero, variant=variant,
                    difficulty="normal", endless=True, replace_mode=replace_mode)
        run.hp = run.max_hp
        self.run = run
        self.node = None
        self.frame = None
        self.pause = None
        self._replacement_card = None
        audio.set_context("dungeon")
        self.to_map()

    def start_replacement(self, hero="merc", variant=None):
        self.start_endless(hero, variant, replace_mode=True)

    def has_endless_save(self):
        from . import save as SV
        return SV.current(self.endless_save_path, mode="endless")

    def continue_endless(self):
        """Продолжить бесконечный забег с карты."""
        from . import save as SV
        got = SV.load(self.data, self.endless_save_path, mode="endless") if self.endless_save_path else None
        if got is None:
            return False
        self.run, nid = got
        self.node = self.run.floor.nodes.get(nid) if nid and self.run.floor else None
        self._replacement_card = None
        audio.set_context("dungeon")
        mode = "Замена" if getattr(self.run, "replace_mode", False) else "Бездна"
        self.to_map(f"{mode} продолжена: этаж {self.run.endless_cycle + 1}")
        return True

    def open_starter(self, hero, variant=None, difficulty="easy", milestone=None, focus=None):
        """Выбор стартовой колоды: 6 базовых + 4 карты первого тира (обычный режим).

        В нормальном режиме стартовая колода выдаётся сразу, без экрана сборки.
        Жрец и Эльф и в обычном режиме идут со своей готовой колодой.
        """
        if difficulty == "normal" and not settings.SETTINGS.get("descent_normal_intro"):
            from .screens.starter import NormalModeIntro
            self.scene = NormalModeIntro(self, hero, variant, difficulty, milestone=milestone, focus=focus,
                                        back=self.scene)
            return
        if difficulty == "normal":                         # нормальный режим: стартовая колода сразу, без сборки
            self.start_run(hero, variant, difficulty="normal", milestone=milestone, focus=focus)
            return
        if (self.data["heroes"]["heroes"].get(hero) or {}).get("mechanic") in ("idols", "fae"):
            self.start_run(hero, variant, difficulty=difficulty, milestone=milestone, focus=focus)
            return
        from .screens.starter import StarterDeckScreen
        audio.set_context("menu")
        self.scene = StarterDeckScreen(self, hero, variant, difficulty=difficulty, milestone=milestone,
                                       focus=focus, back=self.scene)

    # ---------- сохранение забега ----------

    def autosave(self):
        """Забег — в файл, когда герой на карте этажа (после каждого узла)."""
        if self.run is None or self.run.hp <= 0:
            return
        if isinstance(self.run, PartyRun):
            self.save_party()
            return
        path = self.endless_save_path if getattr(self.run, "endless", False) else self.save_path
        if not path:
            return
        from . import save as SV
        try:
            SV.save(self.run, self.node["id"] if self.node else None, path)
            self.save_error = None
        except OSError as exc:
            self.save_error = str(exc)
            scene = getattr(self, "scene", None)
            if hasattr(scene, "toast"):
                scene.toast = (f"Не удалось сохранить забег: {exc}", 3.0)

    def has_save(self):
        from . import save as SV
        return SV.current(self.save_path)

    def continue_run(self):
        """Продолжить сохранённый забег — с карты этажа."""
        from . import save as SV
        got = SV.load(self.data, self.save_path) if self.save_path else None
        if got is None:
            SV.delete(self.save_path)
            return False
        self.run, nid = got
        self.node = self.run.floor.nodes.get(nid) if nid and self.run.floor else None
        self.to_map(f"Забег продолжен: {self.run.hero_name}, этаж {self.run.depth}")
        return True

    def unlock_milestone(self):
        """Победа открывает следующую веху; профиль сохраняется отдельно от забега."""
        run = self.run
        if run is None or isinstance(run, PartyRun) or getattr(run, "endless", False):
            return None
        self.profile, unlocked = P.win(self.profile, getattr(run, "milestone", MS.DEFAULT), run.depth)
        if self.profile_path:
            self.profile = P.save(self.profile, self.profile_path)
        return unlocked

    def end_run(self):
        """Забег кончился (гибель или победа) — сохранение стирается."""
        audio.set_context("end")
        if isinstance(self.run, PartyRun):
            from . import save as SV
            SV.delete(self.party_save_path)
            return
        from . import save as SV
        if getattr(self.run, "endless", False):
            SV.delete(self.endless_save_path)
        elif self.save_path:
            SV.delete(self.save_path)

    def run_defs(self):
        return self.data["cards"]["cards"]

    def map_context(self):
        """Музыка локации: болото, кузни или глубокое подземелье."""
        if getattr(self.run, "endless", False):
            return "dungeon"
        chapter = (getattr(self.run, "chapter_name", "") or "").lower()
        floor = (getattr(self.run, "floor_name", "") or "").lower()
        if any(word in chapter or word in floor for word in ("кузн", "горн", "литей", "шлак")):
            return "forge"
        if self.run.depth >= 3 or "сердце" in floor:
            return "dungeon"
        return "swamp"

    def _show_stats_level(self):
        """Бесконечный режим: выбор ATK / DEF / HP за уровень."""
        run = self.run
        st = run.stats
        sub = (f"Уровень {st.level} · ATK {st.atk} · DEF {st.dfn} · HP {run.max_hp}. "
               f"Осталось выборов: {st.pending}")

        def pick(key):
            st.choose(key)
            run.max_hp = st.max_hp
            if key == "hp":
                run.hp = min(run.max_hp, run.hp + st.HP_PER_LEVEL)
            run.stats_changed()
            self.to_map(f"Уровень {st.level}: +{st.STAT_PER_LEVEL if key != 'hp' else st.HP_PER_LEVEL} "
                        f"{'HP' if key == 'hp' else 'ATK' if key == 'atk' else 'DEF'}")

        self.autosave()
        self.scene = ChoiceScreen(
            self, f"Уровень {st.level}", sub,
            [(f"+{st.STAT_PER_LEVEL} ATK\n{st.atk} → {st.atk + st.STAT_PER_LEVEL}", None, "atk"),
             (f"+{st.STAT_PER_LEVEL} DEF\n{st.dfn} → {st.dfn + st.STAT_PER_LEVEL}", None, "def"),
             (f"+{st.HP_PER_LEVEL} HP\n{run.max_hp} → {run.max_hp + st.HP_PER_LEVEL}", None, "hp")],
            pick)

    def _show_replacement(self):
        """Бездна-замена: новая карта обязана заменить одну из карт колоды."""
        from .screens.replace import ReplaceCardScreen
        run = self.run
        new = self._replacement_card
        if new is None or not run.deck:
            self._replacement_card = None
            self.to_map()
            return

        def take(old):
            if run.replace_card(new, old):
                self._replacement_card = None
                self.to_map(f"«{new.name}» заменила «{old.name}»")
            else:
                self._show_replacement()

        self.scene = ReplaceCardScreen(self, new, list(run.deck), take)

    def to_map(self, toast=None):
        if isinstance(self.run, PartyRun):
            self.to_party_map(toast)
            return
        if getattr(self.run, "replace_mode", False) and self._replacement_card is not None:
            self._show_replacement()
            return
        if getattr(self.run, "endless", False) and getattr(self.run, "stats", None) \
                and self.run.stats.pending:
            self._show_stats_level()
            return
        self.autosave()
        note = getattr(self, "_reward_note", None)
        if note:
            self._reward_note = None
            toast = f"{toast}. {note}" if toast else note
        audio.set_context(self.map_context())
        if getattr(self.run, "endless", False):
            from .screens.endless_map import EndlessMapScreen
            self.scene = EndlessMapScreen(self)
        else:
            self.scene = MapScreen(self)
        if toast:
            self.scene.toast = (toast, 4.0)

    def hero_img(self, sprite=None, k=0.7):
        from ui.sprites import res

        run = getattr(self, "run", None)
        if sprite is None and run is not None:
            sprite = run.hero.get("art_sprite", run.sprite)
        sprite = sprite or "warrior"
        key = (sprite, k, res())
        if key not in self._imgs:
            from game.expedition_scenes import hero_sprite
            self._imgs[key] = hero_sprite(self.gd, sprite, k)
        return self._imgs[key]

    # ---------- узлы ----------

    def enter_node(self, nid):
        n = self.run.floor.nodes[nid]
        if getattr(self.run, "endless", False):
            self.run.endless_distance += 1
            self.run.endless_cycle = n["layer"] // 7
            self.run.depth = self.run.endless_cycle + 1
        if isinstance(self.run, PartyRun) and n["type"] in ("battle", "elite", "boss"):
            self.save_party()                             # контрольная точка — до входа в бой
        self.run.floor.enter(nid)
        self.node = n
        if n["type"] in ("battle", "elite", "boss"):
            if isinstance(self.run, PartyRun):
                self.start_party_battle(n["fight"])
            else:
                self.start_battle(n["fight"])
        elif n["type"] == "camp":
            audio.set_context("camp")
            if isinstance(self.run, PartyRun):
                self.scene = PartyCamp(self)
            else:
                self.enter_again_camp()
        elif n["type"] == "shop":
            audio.set_context("shop")
            self.scene = ShopScreen(self)
        elif n["type"] == "workshop":                     # мастерская: улучшить простое применение карты
            audio.set_context("camp")
            self.offer_workshop()
        elif n["type"] == "chest":
            audio.set_context("camp")
            if self.run.uses_blisters:                    # в нормальном режиме сундук — предмет, не карта
                self.offer_relics(3, "Сундук", self.to_map, source="chest")
            else:
                self.scene = ChestScreen(self, self.run.reward_offer(3))
        elif n["type"] == "altar":
            audio.set_context("camp")
            self.offer_relics(3, "Алтарь", self.to_map, source="chest")
        elif n["type"] == "tag_altar":
            audio.set_context("camp")
            self.offer_tag_altar()
        elif n["type"] == "fusion":
            audio.set_context("camp")
            self.open_fusion_forge()

    def offer_workshop(self):
        """Мастерская: выбрать карту, затем 1 из 3 улучшений её простого применения (одно на карту)."""
        run = self.run
        pool = run.album if run.uses_blisters else run.deck
        fit = sorted([c for c in pool if c.alt_options(c.party_owner or run.hero_id)],
                     key=lambda c: (c.cid, c.tier))
        if not fit:
            self.to_map("Мастерская: улучшать нечего")
            return

        def picked(card):
            opts = card.alt_options(card.party_owner or run.hero_id)

            def done(k):
                card.upgrade_alt(opts[k][1].alt_up)
                self.to_map(f"Мастерская: «{card.name}» — {opts[k][0]}")
            self.scene = ChoiceScreen(self, f"Мастерская: {card.name}",
                                      "Простое применение (бесплатное) станет таким — одно улучшение на "
                                      "карту", [(label, c, k) for k, (label, c) in enumerate(opts)], done,
                                      skip=self.offer_workshop)
        self.scene = DeckScreen(self, "Мастерская", fit, lambda: self.to_map(None), on_pick=picked,
                                sub="Выберите карту: мастер улучшит её простое применение")

    def open_fusion_forge(self):
        """Кузня слияния: два слияния за визит, источники сгорают."""
        self.fusion_left = 2
        self.offer_fusion()

    def offer_fusion(self):
        run = self.run
        if self.fusion_left <= 0:
            self.to_map("Кузня слияния: работа на сегодня закончена")
            return
        pool = [c for c in run.album if M.fusion_block(run, c) is None]
        if len(pool) < 2:
            self.to_map("Кузня слияния: мало подходящих карт")
            return
        ok = any(M.fusion_pair_block(run, a, b) is None
                 for i, a in enumerate(pool) for b in pool[i + 1:])
        if not ok:
            self.to_map("Кузня слияния: нужны две совместимые карты вне колоды или запасная карта в альбоме")
            return

        def first(card):
            rest = [c for c in pool if c is not card and M.fusion_pair_block(run, card, c) is None]
            if not rest:
                self.scene = ChoiceScreen(
                    self, "Кузня слияния", "С этой картой нечего слить. Выберите другую.",
                    [("Выбрать другую", None, None)], lambda _: self.offer_fusion())
                return
            self.scene = DeckScreen(
                self, "Кузня слияния", rest, self.offer_fusion, on_pick=lambda c: self._fusion_preview(card, c),
                sub=f"Слияний осталось: {self.fusion_left}. Выберите вторую карту.")

        self.scene = DeckScreen(
            self, "Кузня слияния", pool, self.to_map, on_pick=first,
            sub=f"Слияний осталось: {self.fusion_left}. Выберите первую карту.")

    def _fusion_preview(self, a, b):
        why = M.fusion_pair_block(self.run, a, b)
        if why:
            self.scene = ChoiceScreen(
                self, "Кузня слияния", why, [("Назад", None, None)], lambda _: self.offer_fusion())
            return
        fused = M.fuse_preview(self.run, a, b)
        if fused is None:
            self.offer_fusion()
            return
        self.scene = ChoiceScreen(
            self, "Слияние", f"«{fused.name}» · цена {fused.cost}. Источники, их прозрения и печати сгорят.",
            [("Слить", fused, (a, b))], lambda pair: self._fusion_commit(*pair),
            skip=self.offer_fusion)

    def _fusion_commit(self, a, b):
        fused = M.fuse_commit(self.run, a, b)
        if fused is None:
            self.scene = ChoiceScreen(
                self, "Кузня слияния", "Слияние невозможно: в колоде останется меньше 12 карт.",
                [("Назад", None, None)], lambda _: self.offer_fusion())
            return
        self.fusion_left -= 1
        self.scene = ChoiceScreen(
            self, "Карты слиты", f"«{fused.name}» легла в альбом. Слияний осталось: {self.fusion_left}.",
            [("Продолжить", fused, None)], lambda _: self.offer_fusion(), skip=self.offer_fusion)

    def _tag_altar_tags(self, card):
        """3 тега, которых у карты ещё нет; хотя бы один — правило/условие."""
        tags = [t for t in M.ALTAR_TAGS if t not in card.tag_ids]
        self.run.rng.shuffle(tags)
        out = []
        priority = [t for t in tags if t in M.RULE_TAGS] or [t for t in tags if t in M.ALTAR_PRIORITY_TAGS]
        if priority:
            out.append(self.run.rng.choice(priority))
        rest = [t for t in tags if t not in out]
        self.run.rng.shuffle(rest)
        out += rest[:3 - len(out)]
        self.run.rng.shuffle(out)
        return out[:3]

    def _tag_altar_cards(self):
        """3 разные карты альбома (в обычном режиме — колоды), которым можно наложить тег."""
        seen, cards = set(), []
        pool = self.run.album if self.run.uses_blisters else self.run.deck
        for c in pool:
            if c.cid in seen or c.added_tags:
                continue
            d = c.d
            if d.get("token") or d.get("status") or d.get("battle_only"):
                continue
            if not self._tag_altar_tags(c):
                continue
            seen.add(c.cid)
            cards.append(c)
        self.run.rng.shuffle(cards)
        return cards[:3]

    def offer_tag_altar(self):
        """Алтарь тегов: 1 из 3 карт, затем 1 из 3 тегов. Эффект карты не меняется."""
        cards = self._tag_altar_cards()
        if not cards:
            self.to_map("Алтарь тегов: нечего менять")
            return

        def picked(card):
            tags = self._tag_altar_tags(card)
            if not tags:
                self.to_map("Алтарь тегов: у карты уже все теги")
                return

            def done(tag):
                if card.add_tag(tag):
                    self.to_map(f"Алтарь тегов: «{card.name}» — тег [{M.tag_label(tag)}]")
                else:
                    self.to_map("Алтарь тегов: этот тег уже есть")

            opts = []
            for tag in tags:
                desc = (M.ALTAR_TAG_TEXT.get(tag) or M.TAG_INFO.get(M.tag_label(tag), "")
                        or f"Школа карты: {M.tag_label(tag)}.")
                opts.append((f"{M.tag_label(tag)}\n{desc}", None, tag))
            self.scene = ChoiceScreen(self, f"Алтарь тегов: {card.name}",
                                      "Тег-правило даёт свой эффект, остальные — школа для условий и предметов.",
                                      opts, done, skip=lambda: self.to_map("Алтарь тегов: пропущено"))

        self.scene = DeckScreen(self, "Алтарь тегов", cards, lambda: self.to_map(None), on_pick=picked,
                                sub="Выберите карту: школа не меняет эффект, тег-правило — меняет.")

    def start_battle(self, fight):
        if isinstance(self.run, PartyRun):
            self.start_party_battle(fight)
            return
        run = self.run
        self.pause = None                                 # в бою пауза-выход недоступна
        audio.set_context("boss" if (self.node or {}).get("type") == "boss" else "battle")
        step = len(run.floor.path)
        b = Battle(self.gd, run, fight, seed=(self.seed or 0) * 1000 + run.depth * 50 + step)
        self.scene = BattleScreen(self, b)
        if b.run_relics.owned:
            self.scene.run_job(b.run_relics.opening())

    def start_sandbox_battle(self, setup):
        """Собрать тестовый забег по выбору полигона и сразу начать бой."""
        from .sandbox import build_battle
        run, fight, err = build_battle(self, setup)
        if err:
            self.sandbox_active = False
            if hasattr(setup, "say"):
                setup.say(err)
            self.scene = setup
            return
        self.run = run
        self._sandbox_seed_before = getattr(self, "seed", None)
        self.seed = setup.seed
        self.node = {"id": "sandbox", "type": "battle", "fight": fight}
        self.sandbox_active = True
        self.sandbox_screen = setup
        self.start_battle(fight)

    def _camp(self, what):
        run = self.run
        if what == "rest":
            run.hp = min(run.max_hp, run.hp + int(run.max_hp * CAMP_HEAL))
            self.to_map("Отдохнули у костра")
        elif what == "insight":
            self.offer_camp_insight()
        else:
            self.pick_remove(back=None, paid=False)

    def offer_camp_insight(self):
        """Костёр: выбрать карту альбома и одно из трёх её прозрений."""
        run = self.run
        cards = sorted([c for c in run.album if c.growth_next()], key=lambda c: (c.cid, c.tier, c.uid))
        if not cards:
            self.enter_again_camp()
            return

        def picked(card):
            opts = card.options()
            if not opts:
                self.enter_again_camp()
                return

            def done(k):
                card.choose(k)
                self.to_map(f"Прозрение у костра: «{card.name}» — {opts[k][0]}")
            self.scene = ChoiceScreen(self, f"Прозрение: {card.name}",
                                      f"«{card.name}» получит одну из трёх ветвей. Цена может вырасти.",
                                      [(label, c, k) for k, (label, c) in enumerate(opts)], done,
                                      skip=lambda: self.enter_again_camp(), back=self.frame)
        self.scene = DeckScreen(self, "Прозрение у костра", cards, lambda: self.enter_again_camp(), on_pick=picked,
                                sub="Выберите карту из альбома: она получит ветвь прозрения")

    def pick_remove(self, back=None, paid=False):
        """Удалить карту: у торговца — за золото (цена растёт), у костра — даром. back — экран, куда вернуться."""
        run = self.run

        def done(card):
            run.deck.remove(card)
            if paid:
                run.gold -= run.remove_price
                run.remove_price += run.data["enemies"]["shop"]["remove_step"]
            if back is not None:
                self.scene = back
            else:
                self.to_map(f"«{card.name}» убрана из колоды")

        def cancel():
            if back is not None:
                self.scene = back
            else:                                          # у костра передумали — снова выбор
                self.enter_again_camp()

        self.scene = DeckScreen(self, "Удалить карту", sorted(run.deck, key=lambda c: (c.cid, c.tier)), cancel,
                                on_pick=done, sub="Какую карту убрать из колоды навсегда?" +
                                (f" Цена: {run.remove_price} золота" if paid else ""))

    def enter_again_camp(self):
        from .items import mod

        run = self.run
        heal = int(run.max_hp * CAMP_HEAL)
        reason = "Котелок бодрости не даёт уснуть" if mod(run, "no_camp_heal") else ""
        if run.hp >= run.max_hp:
            reason = "Здоровье полное"
        rest = [] if reason else [(f"Отдохнуть · +{min(heal, run.max_hp - run.hp)} HP", None, "rest")]
        if run.uses_blisters:
            has_insight = any(c.growth_next() for c in run.album)
            extra = [("Прозрение карты", None, "insight")] if has_insight else []
        else:
            extra = [("Удалить карту", None, "remove")]
        opts = rest + extra
        if not opts:
            self.to_map("Костёр: нечего делать")
            return
        self.scene = ChoiceScreen(self, "Костёр", reason,
                                  opts, self._camp,
                                  bg=chapter_art(run, "camp") or "camp")

    def show_deck(self):
        back = self.scene
        if (self.run is not None and self.run.uses_blisters
                and not getattr(self.run, "replace_mode", False)):
            self.scene = AlbumScreen(self, back)
            return
        cards = sorted(self.run.deck, key=lambda card: (card.name, card.tier, card.uid))
        self.scene = CompactDeckScreen(self, f"Колода · {len(cards)} карт", cards,
                                       lambda: setattr(self, "scene", back))

    def open_deck_editor(self):
        if getattr(self.run, "replace_mode", False):
            self.to_map("В режиме замены колода фиксирована")
            return
        self.scene = LoadoutScreen(self, self.scene)

    def open_blisters(self):
        """Закрытые блистеры: открыть можно с карты в любой момент."""
        if getattr(self.run, "replace_mode", False):
            self.to_map("В режиме замены блистеров нет")
            return
        back = self.scene
        self.scene = BlisterScreen(self, back)

    def _seal_cards(self, seal_id=None):
        run = self.run
        pool = run.album if run.uses_blisters else run.deck
        cards = [c for c in pool if card_seals.can_receive(c) and not c.seal]
        if seal_id:
            cards = [c for c in cards if card_seals.compatible(c, seal_id)]
        return sorted(cards, key=lambda c: (c.cid, c.tier))

    def offer_seal(self, source="elite", then=None):
        """Награда печатью: сначала карта с прозрением, затем 2–3 совместимые печати."""
        run = self.run
        then = then or self.to_map
        if not run.has_unlock("seals"):
            then(None)
            return
        cards = self._seal_cards()
        if not cards:
            ready = [sid for sid, info in card_seals.SEALS.items() if info["implemented"]]
            if not ready:
                then(None)
                return
            sid = run.rng.choice(ready)
            run.seals.append(sid)
            then(f"Печать отложена: {card_seals.label(sid)}")
            return

        def picked(card):
            opts = card_seals.roll(card, run.rng, source=source, count=3)
            if not opts:
                then("Печать: нет подходящих вариантов")
                return

            def done(sid):
                card.seal = sid
                card._d = None
                then(f"Печать «{card_seals.label(sid)}» → «{card.name}»")

            self.scene = ChoiceScreen(
                self, f"Печать: {card.name}",
                "Выберите печать — она изменит основное применение карты",
                [(f"{card_seals.label(sid)}\n{card_seals.text(sid)}", None, sid) for sid in opts],
                done, skip=lambda: then(None))

        self.scene = DeckScreen(self, "Печать: выберите карту", cards, lambda: then(None),
                                on_pick=picked,
                                sub="Печать ставится только на карту с прозрением")

    def open_seals(self):
        """Отложенные печати: выбрать печать, затем совместимую карту с прозрением."""
        run = self.run
        if not run.has_unlock("seals"):
            self.to_map("Печати открываются на вехе 2")
            return
        if not run.seals:
            self.to_map("Нет отложенных печатей")
            return

        def picked(sid):
            name = card_seals.label(sid)
            cards = self._seal_cards(sid)
            if not cards:
                self.to_map(f"Печать «{name}»: нет подходящей карты с прозрением")
                return

            def apply(card):
                card.seal = sid
                card._d = None
                if sid in run.seals:
                    run.seals.remove(sid)
                self.to_map(f"Печать «{name}» → «{card.name}»")

            self.scene = DeckScreen(self, f"Печать: {name}", cards, self.open_seals,
                                    on_pick=apply, sub=card_seals.text(sid))

        self.scene = ChoiceScreen(self, "Отложенные печати",
                                  "Выберите печать, затем карту с прозрением",
                                  [(f"{card_seals.label(sid)}\n{card_seals.text(sid)}", None, sid)
                                   for sid in run.seals],
                                  picked, skip=self.to_map)

    def open_atlas(self):
        """Открыть атлас карт и предметов; Esc вернёт на прежний экран."""
        from .atlas import CardAtlasScreen
        if isinstance(self.scene, CardAtlasScreen):
            return
        self.scene = CardAtlasScreen(self, self.scene)

    # ---------- после боя ----------

    def battle_over(self, b):
        if isinstance(b, PartyBattle):
            self.party_over(b)
            return
        if self.sandbox_active:                            # полигон: не награды, а назад к выбору
            b.finish_into_run()
            self.sandbox_active = False
            audio.set_context("menu")
            self.seed = getattr(self, "_sandbox_seed_before", getattr(self, "seed", None))
            screen = self.sandbox_screen
            if screen is not None:
                if hasattr(screen, "say"):
                    screen.say("Победа" if b.result == "victory" else "Поражение", 3.0)
                self.scene = screen
            else:
                self.new_run()
            return
        b.finish_into_run()
        run = self.run
        for c in run.deck:                                 # зелёный прогноз — только в бою
            c.preview = None
            c.preview_cost = None
        if b.result != "victory":
            self.end_run()
            if getattr(run, "endless", False):
                self.scene = EndScreen(self, False, [
                    f"Этаж {run.endless_cycle + 1} · пройдено узлов {run.endless_distance}.",
                    f"Последний бой · «{b.fight['name']}»",
                    f"Колода: {len(run.deck)} карт · прозрений: {sum(c.tier for c in run.deck)}"],
                    title="Замена прервана" if getattr(run, "replace_mode", False) else "Бездна прервана")
            else:
                self.scene = EndScreen(self, False, [f"Последний бой · «{b.fight['name']}»",
                                                     f"Побеждено врагов · {run.kills}"])
            return
        run.fight += 1
        if run.hero.get("mechanic") != "idols" and not getattr(run, "endless", False):
            run.hp = min(run.max_hp, run.hp + max(1, round(run.max_hp * 0.1)))
        kind = self.node["type"] if self.node else "battle"
        if getattr(run, "endless", False) and getattr(run, "stats", None):
            if kind == "elite":
                run.stats.elite_xp()
            elif kind == "boss":
                run.stats.boss_xp()
        if getattr(run, "replace_mode", False) and kind in ("elite", "boss"):
            self._replacement_card = run.replacement_offer()
        gold = run.gold_for(kind)
        run.gold += gold
        self._boss = kind == "boss"
        self._elite = kind == "elite"
        self._gold = gold
        self._battle_run_relics = getattr(b, "run_relics", None)
        self._reward_note = None
        if run.uses_blisters and not getattr(run, "replace_mode", False):
            note = f"Победа: +{gold} золота"
            if kind == "elite":
                run.add_blister("rare")
                note += " · трофей элиты: редкий блистер"
            elif kind == "boss":
                run.add_blister("epic")
                note += " · трофей стража: эпический блистер"
            self._reward_note = note
        elif getattr(run, "replace_mode", False):
            self._reward_note = f"Победа: +{gold} золота"
        choices = list(self._battle_run_relics.victory_choices()) if self._battle_run_relics else []
        self._victory_relic_choices(choices)

    def _victory_relic_choices(self, choices, then=None):
        if not choices:
            (then or self._branches)()
            return
        (relic, cards), *rest = choices
        sub = ("Отложить одну из изгнанных карт до первой перетасовки следующего боя."
               if relic == CREST else "Положить карту наверх добора в первом бою следующего этажа.")

        def proceed(card=None):
            if card is not None:
                self._battle_run_relics.record_choice(relic, card)
            self._victory_relic_choices(rest, then)

        self.scene = DeckScreen(self, RUN_RELICS[relic]["name"], cards, proceed, on_pick=proceed, sub=sub)

    def _branches(self):
        """Жрец: боги, выросшие в бою, — ветка 1 из 2 (переделка смысла или аура), по одному уровню за экран."""
        from .idols import Idols
        run = self.run
        while getattr(run, "god_pending", None):
            god, level = run.god_pending.pop(0)
            opts = Idols.branch_offer(run, god, level)
            if not opts:
                continue
            gdef = dict(run.data["gods"]["gods"][god], id=god)

            def pick(v, god=god):
                run.god_picks.setdefault(god, []).append(v)
                self._branches()
            from .screens.rewards import GodBranchScreen
            self.scene = GodBranchScreen(self, gdef, level, opts, pick, back=self.frame)
            return
        if run.uses_blisters:                             # нормальный режим: карты — только из блистеров
            self._battle_run_relics = None
            self._next_insight()
            return
        self._card_reward()

    def _card_reward(self):
        run = self.run
        audio.set_context("camp")
        offer = run.reward_offer()
        rules, self._battle_run_relics = getattr(self, "_battle_run_relics", None), None
        if rules:
            reroll, oath = rules.reward_tags()
            if oath and (extra := tagged_card(run, oath, offer, insight=True)):
                offer.append(extra)
            if reroll and offer:
                self._trophy_reward(offer, reroll)
                return
        self._show_card_reward(offer)

    def _trophy_reward(self, offer, tags):
        possible = [tag for tag in tags if tagged_candidates(self.run, tag, offer)]
        if not possible:
            self._show_card_reward(offer)
            return

        def select_card(index):
            def replace(tag):
                offer[index] = tagged_card(self.run, tag, offer)
                self._show_card_reward(offer)
            self.scene = ChoiceScreen(
                self, "Книга трофеев", "Выберите тег новой карты.",
                [(M.tag_label(tag), None, tag) for tag in possible], replace,
                skip=lambda: self._show_card_reward(offer), back=self.frame)

        self.scene = ChoiceScreen(
            self, "Книга трофеев", "Выберите карту награды, которую хотите заменить.",
            [("", card, i) for i, card in enumerate(offer)], select_card,
            skip=lambda: self._show_card_reward(offer), back=self.frame)

    def _show_card_reward(self, offer):
        run = self.run
        self.scene = ChoiceScreen(self, "Победа!", f"+{self._gold} золота · HP {run.hp}/{run.max_hp} (между боями "
                                  "не восстанавливается). Возьмите карту в колоду:", [("", c, c) for c in offer],
                                  self._took, skip=lambda: self._took(None), back=self.frame)

    def _took(self, card):
        if card is not None:
            self.run.take(card)
        self._next_insight()

    def _next_insight(self):
        ready = self.run.insights()
        if not ready:
            self._after_rewards()
            return
        audio.set_context("camp")
        card = ready[0]
        opts = card.options()                              # 3 случайных из 5 вариантов (как эпифании)
        self.scene = ChoiceScreen(self, f"Прозрение: {card.name}",
                                  f"Прозрение сработало за {card.uses} основных применений — какой она станет? "
                                  "(цена может вырасти)",
                                  [(label, c, k) for k, (label, c) in enumerate(opts)],
                                  lambda k: (card.choose(k), self._next_insight()), back=self.frame)

    def _after_rewards(self):
        run = self.run
        if getattr(self, "_elite", False):                 # элита — реликвия: 1 из 2, затем печать
            self._elite = False

            def elite_done(toast=None):
                self.offer_seal("elite", then=lambda t=None: self.to_map(t or toast))
            self.offer_relics(2, "Трофей элиты", elite_done, source="elite")
            return
        if getattr(self, "_boss", False):                  # страж повержен — реликвия, дар бога, затем вниз
            self._boss = False
            if run.last_floor:                             # последний босс — спуск пройден
                n = len(run.chapters)
                unlocked = self.unlock_milestone()
                self.end_run()
                lines = [
                    f"Пройдено глав: {n} — до «{run.chapter_name}» включительно. {run.hero_name} у самого дна.",
                    f"Выиграно боёв: {run.fight} · убито врагов: {run.kills} · реликвий: {len(run.relics)}",
                    f"Колода: {len(run.deck)} карт · прозрений: {sum(c.tier for c in run.deck)}"]
                if unlocked:
                    lines.append(f"Открыта веха {unlocked}: {MS.get(unlocked)['name']}.")
                self.scene = EndScreen(self, True, lines)
                return
            new_chapter = run.chapter_end

            def down(toast=None):
                if run.endless:
                    heal = min(run.max_hp - run.hp, max(1, round(run.max_hp * 0.2)))
                    run.hp += heal
                    run.next_floor()
                    self.node = None
                    self.to_map(f"Страж повержен. Этаж {run.endless_cycle} пройден. +{heal} HP")
                    return
                k = 1.0 if new_chapter else run.floor_cfg["boss_heal"]          # между главами — полный отдых
                heal = int((run.max_hp - run.hp) * k)
                run.hp += heal
                run.next_floor()
                self.node = None
                if new_chapter:
                    i = run.chapter_at()[0] + 1
                    self.to_map(f"Глава {i}: {run.chapter_name}. Этаж {run.depth} — {run.floor_name}. +{heal} HP")
                else:
                    self.to_map(f"Спуск: этаж {run.depth} — {run.floor_name}. +{heal} HP")
            def boss_done(toast=None):
                self.offer_seal("boss", then=lambda t=None: down(t or toast))
            self.offer_relics(3, "Сокровище стража", boss_done, source="boss")
            return
        self.to_map()

    # ---------- реликвии ----------

    def offer_relics(self, n, title, then, source="chest"):
        """Предмет на выбор (n штук); then(toast) — дальше (пропуск — тоже). source — редкость: сундук, элита, страж."""
        audio.set_context("camp")
        run = self.run
        offer = run.relic_offer(n, source)
        if not offer:
            then(None)
            return

        def took(r):
            run = self.run
            limit = getattr(run, "item_limit", None)
            if limit is None or len(run.relics) < limit:
                run.relics.append(r)
                then(f"Предмет: {r['name']}")
                return

            def replace(old):
                run.relics.remove(old)
                run.relics.append(r)
                then(f"Предмет: {r['name']} (вместо «{old['name']}»)")
            self.scene = ChoiceScreen(self, "Сумка полна",
                                      f"Слотов {limit}: выберите предмет, который заменить",
                                      [(x["name"], None, x) for x in run.relics], replace,
                                      skip=lambda: then(None), relics=True)
        sub =("Сильный предмет с минусом — до конца забега" if source == "boss" else
               "Предмет лежит в сумке до конца забега и срабатывает при условии · I — сумка")
        self.scene = ChoiceScreen(self, title, sub,
                                  [(r["name"], None, r) for r in offer], took, skip=lambda: then(None),
                                  back=self.frame, relics=True)

    # ---------- цикл ----------

    def handle(self, ev):
        with T.use_fonts(CF.title_style(), CF.font):
            if self.pause is not None:
                self.pause.handle(ev)
                return
            if self.sound.handle(ev):                     # F10 / панель звука поверх сцены
                return
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F2:
                self.open_atlas()
                return
            self.scene.handle(ev)

    def update(self, dt):
        with T.use_fonts(CF.title_style(), CF.font):
            (self.pause or self.scene).update(dt)

    def draw_layers(self, world, ui, units=None, ui_static=None):
        """OpenGL: бой раскладывается на слои; остальные экраны рисуются в world как раньше."""
        with T.use_fonts(CF.title_style(), CF.font):
            if hasattr(self.scene, "draw_layers"):
                self.scene.draw_layers(world, ui, units, ui_static)
            else:
                self.scene.draw(world)
                if self.pause is not None:
                    self.pause.draw(ui)
                self.sound.draw(ui)

    @property
    def layered(self):
        """У текущей сцены есть раздельные слои (бой), а не один общий кадр."""
        return hasattr(self.scene, "draw_layers")

    @property
    def world_dirty(self):
        """Мир сцены изменился? Нет — OpenGL не грузит его текстуру заново."""
        return getattr(self.scene, "world_dirty", True)

    @property
    def ui_dirty(self):
        return getattr(self.scene, "ui_dirty", True)

    @property
    def units_dirty(self):
        return getattr(self.scene, "units_dirty", True)

    @property
    def ui_static_dirty(self):
        return getattr(self.scene, "ui_static_dirty", True)

    @property
    def ui_self_cleared(self):
        return getattr(self.scene, "ui_self_cleared", False)

    @property
    def vfx(self):
        return getattr(self.scene, "vfx", None)

    def plane(self):
        return self.scene.plane() if hasattr(self.scene, "plane") else None

    def glow_layer(self):
        return self.scene.glow_layer() if hasattr(self.scene, "glow_layer") else None

    def lab_frame(self):
        return self.scene.lab_frame() if hasattr(self.scene, "lab_frame") else None

    def gpu_particles(self):
        return self.scene.gpu_particles() if hasattr(self.scene, "gpu_particles") else None

    def draw(self, surf):
        with T.use_fonts(CF.title_style(), CF.font):
            self.scene.draw(surf)
            if self.pause is not None:
                self.pause.draw(surf)
            self.sound.draw(surf)
            if isinstance(self.scene, BattleScreen) and (self.scene.b.result or self.frame is None):
                self.frame = surf.copy()                    # фон под наградой — кадр конца боя
