# Чего нет в ассетах «Спуска»

Аудит по данным и файлам `assets/`. Считается только **своя** картинка/модель;
фолбэки (общая иллюстрация, иконка тега, процедурная заглушка) не считаются своей картинкой.

## Сводка

| Категория | Нет своей картинки | Есть фолбэк | Совсем пусто |
|---|---:|---:|---:|
| Карты | 59 | да, у всех | 0 |
| Предметы | 120 | да, у всех | 0 |
| Иконки состояний/намерений | 37 | да, иконка тега | 0 |
| Герои | 0 | — | 0 |
| Враги «Спуска» | 0 | — | 0 |
| Враги сюжетного режима | 0 | — | 0 |
| Боги-статуи | 0 | — | 0 |
| Призывы | 0 | — | 0 |
| Объекты поля | 0 | — | 0 |
| Растения | 0 | — | 0 |

## Карты без своей иллюстрации

Всего **59**. У каждой есть фолбэк-иллюстрация, но не `card_<id>.png`.

### Наёмник (18)

| ID | Карта | Тип | Ред. |
|---|---|---|---:|
| `m_acc_bonebreaker` | Костолом | power | 2 |
| `m_acc_boost` | Ускорение | skill | 1 |
| `m_acc_breath` | Дыхание боя | skill | 2 |
| `m_acc_charge` | Сокрушительный разбег | attack | 4 |
| `m_acc_convert` | Перевести дыхание | skill | 2 |
| `m_acc_hammerblade` | Клинок-молот | attack | 3 |
| `m_acc_heavy_step` | Тяжёлый шаг | attack | 1 |
| `m_acc_tread` | Поступь | power | 3 |
| `m_acc_unstoppable` | Неудержимый | power | 3 |
| `m_fr_break` | Надломить | attack | 1 |
| `m_fr_brittle` | Хрупкая броня | power | 2 |
| `m_fr_collapse` | Обвал | skill | 3 |
| `m_fr_corner` | Загнать в угол | skill | 2 |
| `m_fr_hammerer` | Молотобоец | power | 2 |
| `m_fr_ruin` | Сокрушение | attack | 4 |
| `m_fr_sledge` | Кувалда | attack | 1 |
| `m_fr_split` | Расколоть | attack | 3 |
| `m_up_press` | Натиск | power | 2 |

### Охотница (9)

| ID | Карта | Тип | Ред. |
|---|---|---|---:|
| `h_ev_bloodtrail` | Кровавая тропа | attack | 2 |
| `h_ev_patience` | Терпение охотника | power | 3 |
| `h_ev_riposte` | Ответная стрела | attack | 2 |
| `h_ev_slip` | Скользнуть | skill | 1 |
| `h_ev_trophy` | Трофейная добыча | power | 3 |
| `h_up_chain` | Цепная реакция | power | 2 |
| `h_up_mark` | Метка добычи | power | 2 |
| `h_up_quiver` | Колчан | power | 2 |
| `h_up_range` | Дальний выстрел | power | 2 |

### Пиромантка (20)

| ID | Карта | Тип | Ред. |
|---|---|---|---:|
| `p_rh_chord` | Аккорд | attack | 1 |
| `p_rh_coda` | Кода | skill | 3 |
| `p_rh_crescendo` | Крещендо | attack | 3 |
| `p_rh_final` | Финальная нота | attack | 3 |
| `p_rh_flame` | Пламя в такт | attack | 2 |
| `p_rh_pause` | Пауза | skill | 2 |
| `p_rh_pickup` | Затакт | skill | 1 |
| `p_rh_reprise` | Реприза | skill | 2 |
| `p_rh_symphony` | Симфония пламени | skill | 4 |
| `p_rh_tremolo` | Тремоло | attack | 1 |
| `p_tl_blight` | Пепельная порча | attack | 1 |
| `p_tl_cleanse` | Очищающий огонь | skill | 2 |
| `p_tl_feast` | Пир тлена | skill | 3 |
| `p_tl_make` | Сотворить тлен | skill | 1 |
| `p_tl_nothing` | Из ничего | skill | 2 |
| `p_tl_promise` | Обещание тлена | power | 3 |
| `p_tl_pyre` | Погребальный костёр | skill | 4 |
| `p_tl_rite` | Пепельный обряд | skill | 2 |
| `p_tl_taste` | Тленный вкус | skill | 1 |
| `p_tl_vein` | Тлеющая жила | power | 2 |

### Эльф (7)

| ID | Карта | Тип | Ред. |
|---|---|---|---:|
| `e_bear_guard` | Медведь-хранитель | skill | 3 |
| `e_beast_pack` | Стая | skill | 3 |
| `e_beast_rite` | Звериный обряд | power | 3 |
| `e_beast_roots` | Корни и клыки | skill | 2 |
| `e_beast_spirit` | Дух леса | power | 3 |
| `e_beast_whistle` | Свисток | skill | 2 |
| `e_boar_charge` | Вепрь-таран | skill | 3 |

### Токены (5)

| ID | Карта | Тип | Ред. |
|---|---|---|---:|
| `t_spirit_ash` | Дух пепла | skill | 0 |
| `t_spirit_draft` | Дух тяги | skill | 0 |
| `t_spirit_ember` | Дух угля | attack | 0 |
| `t_tlen` | Тлен | skill | 0 |
| `t_tlen_ember` | Уголёк | attack | 0 |

## Предметы без своей картинки

Всего **120**. У всех есть фолбэк-иконка, но нет `assets/ui/items/<id>.png`.

### Общие · common (17)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `block_buckle` | Крепкая пряжка | `art_belt_common` |
| `bog_flower` | Болотный цветок | `mat_herbs` |
| `fan` | Резной веер | `relic_wanderer_cloak` |
| `horn_cleat` | Боевой рог | `necro_c_banner` |
| `ice_horseshoes` | Ледяные подковы | `mat_ember` |
| `inkwell` | Чернильница | `item_seal` |
| `kunai` | Кунай | `necro_s_shadow` |
| `letter_knife` | Нож для писем | `item_dagger` |
| `pen_nib` | Перо-наконечник | `relic_whetstone` |
| `pocketwatch` | Карманные часы | `art_amulet_common` |
| `puzzle` | Старая головоломка | `gem_topaz` |
| `reed_rattle` | Камышовая трещотка | `art_belt_common` |
| `shuriken` | Звёздочка | `necro_s_backstab` |
| `spin_top` | Волчок | `item_charm` |
| `sundial` | Солнечные часы | `gift_spare_time` |
| `war_treatise` | Трактат о войне | `gift_word_power` |
| `wheel` | Штурвал | `art_belt_common` |

### Общие · uncommon (32)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `anchor_weight` | Якорная гиря | `relic_whetstone` |
| `bandage` | Тугая повязка | `fx_tough` |
| `basalt_cup` | Базальтовая чашка | `mat_ember` |
| `bell_salt` | Соль звонаря | `mat_ember` |
| `boots` | Сапоги скорохода | `gift_elusive_step` |
| `briar_thimble` | Терновый напёрсток | `art_belt_common` |
| `charon_ash` | Пепел Харона | `mat_bonedust` |
| `combo_drum` | Барабан цепи | `relic_war_drum` |
| `dry_branch` | Сухая ветвь | `gift_bog_roots` |
| `edge_coin` | Монета на ребре | `gift_word_power` |
| `edge_hook` | Крюк у обрыва | `mat_ember` |
| `empty_binding` | Пустой переплёт | `gift_word_power` |
| `false_aim_chalk` | Мел чужого прицела | `art_belt_common` |
| `fate_thread` | Нить судьбы | `gift_fate_threads` |
| `fort_stone` | Крепостной камень | `fx_sanctuary` |
| `gremlin_horn` | Рог гремлина | `gift_pack_call` |
| `herb_pills` | Пилюли травника | `fx_heal_taken` |
| `last_stand` | Знамя последнего | `gift_last_stand` |
| `last_word_book` | Книга последнего слова | `gift_word_power` |
| `oblique_seal` | Косая печать | `gift_word_power` |
| `oil_chute` | Масляный желоб | `relic_whetstone` |
| `rag_double` | Тряпичный двойник | `art_belt_common` |
| `red_skull` | Красный череп | `necro_r_death_blast` |
| `retain_box` | Ларец сохранения | `item_seal` |
| `reverse_ruler` | Обратная линейка | `art_belt_common` |
| `salt_fuse` | Солевой фитиль | `gift_word_power` |
| `scraped_crest` | Счищенный герб | `art_belt_common` |
| `smoke_jug` | Кувшин обратного дыма | `relic_whetstone` |
| `splitter_stone` | Камень дольщика | `mat_ember` |
| `still_pool` | Тихий омут | `gift_reed_shadow` |
| `swap_bead` | Бусина перестановки | `gift_word_power` |
| `vest_label` | Бирка на жилете | `art_belt_common` |

### Общие · rare (22)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `area_seal` | Печать области | `item_charm` |
| `bells` | Колокольцы | `gift_perfect_pitch` |
| `black_sealing_wax` | Чёрная сургучница | `gift_word_power` |
| `calendar` | Каменный календарь | `relic_soul_catcher` |
| `censer` | Курильница | `fx_prayer` |
| `combo_echo` | Раковина эха | `item_charm` |
| `cracked_clock` | Часы с трещиной | `relic_whetstone` |
| `debtor_receipt` | Квитанция должника | `gift_word_power` |
| `empty_pedestal` | Пустой постамент | `relic_whetstone` |
| `hunt_horn` | Рог преследования | `gift_prey` |
| `lizard_tail` | Хвост ящерицы | `gift_second_wind` |
| `nunchaku` | Нунчаки | `item_staff` |
| `oath_stone` | Камень зарока | `mat_ember` |
| `one_name_mirror` | Зеркало одного имени | `unique_mirror_cloak` |
| `resonance_bell` | Колокол резонанса | `gift_perfect_pitch` |
| `snake_skull` | Змеиный череп | `necro_m_souls` |
| `split_seal` | Расколотая печать | `gift_word_power` |
| `swappers_hook` | Крюк менялы | `mat_ember` |
| `trophy_book` | Книга трофеев | `gift_word_power` |
| `two_faced` | Двуликий идол | `item_idol` |
| `two_fates_binding` | Переплёт двух судеб | `gift_word_power` |
| `wax_pocket` | Восковой карман | `gift_word_power` |

### Общие · boss (8)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `black_crown` | Чёрная корона | `art_amulet_legendary` |
| `cursed_key` | Проклятый ключ | `art_talisman_legendary` |
| `greed_eye` | Око жадности | `gem_ruby` |
| `kettle` | Котелок бодрости | `relic_boiling_pot` |
| `phylactery` | Филактерия | `relic_iron_vow` |
| `rune_pyramid` | Руническая пирамида | `gem_amethyst` |
| `velvet_collar` | Бархатный ошейник | `art_ring_legendary` |
| `void_pact` | Договор с пустотой | `unique_mirror_cloak` |

### Наёмник · common (3)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `m_heavy_shield` | Тяжёлый щит | `necro_g_shield` |
| `m_spurs` | Шпоры | `gift_battering` |
| `melee_whet` | Точильный камень | `relic_whetstone` |

### Наёмник · uncommon (5)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `blood_edge` | Алый клинок | `item_dagger` |
| `copper_spur` | Медная шпора | `gift_word_power` |
| `glass_buckler` | Стеклянный щиток | `gift_word_power` |
| `m_gutter` | Кровосток | `gift_blood_thirst` |
| `m_whet` | Точило разгона | `relic_whetstone` |

### Наёмник · rare (3)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `chess_pendant` | Шахматная подвеска | `gift_word_power` |
| `m_mirror` | Зерцало дуэлянта | `gift_duel_honor` |
| `m_trophy` | Трофейный пояс | `art_belt_epic` |

### Охотница · common (3)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `h_hide` | Засидка | `item_leather` |
| `h_owl` | Глаз совы | `gift_far_sight` |
| `shot_eye` | Меткий глаз | `gift_sharp_eye` |

### Охотница · uncommon (10)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `double_spring` | Двойная пружина | `mat_ember` |
| `h_fang` | Ядовитый клык | `item_fang` |
| `h_horn` | Охотничий рог | `relic_war_drum` |
| `h_raven` | Вороново оперение | `arrow_piercing` |
| `mark_scope` | Метка охотника | `gift_prey` |
| `metered_shutter` | Мерный затвор | `mat_ember` |
| `mobile_mount` | Подвижная опора | `mat_ember` |
| `piercing_seal` | Сквозная пломба | `relic_whetstone` |
| `repair_wedge` | Клин ремонтника | `art_belt_common` |
| `tin_bandolier` | Оловянный патронташ | `art_belt_common` |

### Охотница · rare (4)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `chain_quiver` | Колчан эха | `arrow_storm` |
| `h_quiver` | Бездонный колчан | `arrow_storm` |
| `shot_focus` | Оптика следопыта | `gift_far_sight` |
| `weak_point` | Слабое место | `gift_far_sight` |

### Пиромантка · common (3)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `fire_ember` | Пепельный уголёк | `mat_ember` |
| `p_cold_heart` | Остывшее сердце | `gift_frost_soul` |
| `p_flint` | Кремень | `mat_ember` |

### Пиромантка · uncommon (3)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `p_crucible` | Горнило | `mat_emberheart` |
| `p_melt` | Плавильный тигель | `art_talisman_rare` |
| `p_salamander` | Саламандра в банке | `gift_fire_soul` |

### Пиромантка · rare (2)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `fire_heart` | Тлеющее сердце | `gift_fire_soul` |
| `p_urn` | Пепельная урна | `gift_ash_heart` |

### Волхв · common (3)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `i_bear` | Медвежий оберег | `gift_warden` |
| `i_candle` | Свеча бдения | `fx_vow` |
| `script_seal` | Печать писца | `item_seal` |

### Волхв · uncommon (1)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `i_beads` | Чётки | `item_band` |

### Волхв · rare (1)

| ID | Предмет | Фолбэк-иконка |
|---|---|---|
| `two_faced_chime` | Двуликий колокольчик | `gift_word_power` |

## Иконки состояний и намерений без своей картинки

В `skin.ICON_FALLBACK` есть ключи, но в `assets/icons/` нет файла `<key>.png`; игра рисует иконку тега-фолбэка.

| Ключ | Фолбэк |
|---|---|
| `i_aim` | `Метка` |
| `i_block` | `Защита` |
| `i_charge` | `Шаг` |
| `i_curse` | `Яд` |
| `i_drown` | `Яд` |
| `i_guard` | `Защита` |
| `i_heal` | `Кровь` |
| `i_hex` | `Метка` |
| `i_melee` | `Удар` |
| `i_pull` | `Толчок` |
| `i_rally` | `Клич` |
| `i_roar` | `Клич` |
| `i_shot` | `Выстрел` |
| `i_summon` | `Клич` |
| `i_veil` | `Ловушка` |
| `i_zone` | `Огонь` |
| `s_bleed` | `Кровь` |
| `s_burn` | `Огонь` |
| `s_counter` | `Шипы` |
| `s_evasion` | `Шаг` |
| `s_focus` | `Метка` |
| `s_fracture` | `Толчок` |
| `s_frost` | `Защита` |
| `s_heat` | `Огонь` |
| `s_mark` | `Метка` |
| `s_momentum` | `Шаг` |
| `s_poison` | `Яд` |
| `s_power` | `Клич` |
| `s_rage` | `Кровь` |
| `s_shield` | `Защита` |
| `s_strength` | `Удар` |
| `s_stun` | `Толчок` |
| `s_thorns` | `Шипы` |
| `s_veil` | `Ловушка` |
| `s_vulnerable` | `Защита` |
| `s_weak` | `Удар` |
| `s_wet` | `Яд` |

## Модели зверей

| Зверь | Спрайт | Статус |
|---|---|---|
| Лунный волк | `druid_wolf` | ок |
| Сова-вестник | `shade_fae` | использует спрайт феи — своей модели совы нет |
| Змей-хранитель | `bog_croc` | использует спрайт крокодила — своей модели змея нет |
| Олень-проводник | `druid_bear` | использует спрайт медведя — своей модели оленя нет |
| Медведь-хранитель | `druid_bear` | ок |
| Вепрь-таран | `frost_wolf` | использует спрайт волка — своей модели вепря нет |

## Что важно починить первым

1. **59 карт без своей иллюстрации** — все новые карты последних волн (Наёмник, Пиромантка, Охотница, Эльф).
2. **120 предметов без своей иконки** — почти весь пул предметов; сейчас они используют общие иконки.
3. **Иконки `s_evasion` и `s_fracture`** — сейчас показывают «Шаг» и «Толчок»; для уворота и Надлома нужны свои.
4. **Модели зверей** — у вепря, оленя, змея и совы чужие спрайты; это не пустота, но визуально неверно.
