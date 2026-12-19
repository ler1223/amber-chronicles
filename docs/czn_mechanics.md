# Chaos Zero Nightmare: справочник карт и механик

Собрано 19.12.2026 для проектирования новых механик «Спуска». Это не гайд по мете, а каталог того, что есть в CZN: боевые правила, ключевые слова, эффекты, персонажи и их движки.

## Что где лежит

| Файл | Что внутри |
|---|---|
| `data/czn/cards.json` | 979 строк каталога: 341 базовая карта + 638 эпифаний (Epiphany 1–5); 38 бойцов и 35 партнёров. Поля: `character`, `name`, `variant`, `slot`, `type`, `rarity`, `cost`, `traits`, `effect`, `adapted_as`. |
| `data/czn/effects.json` | 158 эффектов/тегов/уникальных механик из словаря Prydwen (03.12.2026) с русским пояснением `ru` и оригинальным `text`. |
| `data/czn/characters.json` | 38 бойцов: класс, атрибут, суть механики, ключевые термины. |
| `tools/czn_lookup.py` | Поиск по всему справочнику из консоли. |
| `docs/czn_cards.md` | Старый обзор каталога и карта переносов в «Спуск». |
| `docs/czn_fun_research.md` | Почему в CZN интересно играть и что из этого уже взято. |

```text
python tools/czn_lookup.py                     # сводка и примеры
python tools/czn_lookup.py --chars             # все бойцы: класс/атрибут/механика
python tools/czn_lookup.py --char Tressa       # карты персонажа (база)
python tools/czn_lookup.py --char Tressa --all # с эпифаниями
python tools/czn_lookup.py --trait Quietus     # карты с тегом
python tools/czn_lookup.py --search "Agony"    # поиск по картам и эффектам
python tools/czn_lookup.py --effects "Ravage"  # словарь эффектов
python tools/czn_lookup.py --free              # ещё не перенесённые базовые карты
python tools/czn_lookup.py --adapted           # что уже перенесено в «Спуск»
```

## 1. Боевая система CZN

### Бой и колода

- Отряд из **3 бойцов** с общей колодой; у каждого свои HP, стресс, карты и Ego Skill.
- Каждый ход: **добор 5 карт**, **3 AP** (Action Points). Рука — до **10 карт**.
- Стопки: **Draw → Used (сыгранные в этом ходу) → Discard (сброс) → Exhaust (изгнание)**. Когда колода добора пуста, сброс перетасовывается обратно. В конце хода несыгранные карты уходят в сброс, если у них нет `Retain`.
- Карта стоит AP; бывают цены 0–7 AP, у Ego Skill — 4–7 EP (Ego Points), у партнёрских Ego — 2–4 EP. `-1` в каталоге — X-стоимость (тратит оставшееся AP; например, `Absolute Protection` Халипе, `Soulfire Dance` Фэй).
- **Типы карт**: `Attack` (урон), `Skill` (щит, лечение, баффы/дебаффы, добор), `Upgrade` (при розыгрыше удаляется из колоды до конца боя, даёт постоянный на бой эффект; например, `Dual Creation` Тиферы). В игре также есть `Curse` (порча из событий, обычно неиграбельна, удаляется в магазине) и `Status` (создаются врагами в бою, обычно их можно разыграть, чтобы убрать; после боя исчезают). В каталоге GachaData только Attack/Skill/Upgrade.
- **Редкости**: Normal / Rare / Legendary / Mythic. В каталоге среди 341 базовой карты: Normal 118, Rare 113, Legendary 38, Mythic 72 (Ego Skills почти все Mythic). У эпифаний редкость может меняться.
- **Слоты карт**: `Basic Card` (стартовые, 121 карта), `Signature Cards` (уникальные карты персонажа, 150), `Ego Skill` (35 — по одному у 35 из 38 бойцов; нет в каталоге у Kayron, Rita, Yuki), `Partners` (35 Ego-карт партнёров).

### Ego и EP

- **EP** (Ego Points) копится за розыгрыш карт и убийства; максимум **7 EP**.
- У отряда 6 Ego Skills: 3 бойцов + 3 надетых партнёров. Три случайных показываются сверху, три другие спрятаны под ними.
- Каждый Ego Skill используется **один раз за бой**; партнёрские Ego нельзя улучшать. Некоторые карты сами дают AP, например `Event Horizon` Тиферы (Signature, 2 AP → +1 AP) или `Final Shadow` Рэй.

### Враги, атрибуты и слом

- У врага видны намерения (атака, защита, статус, бафф, дебафф) и **Action Count** — счётчик действий. Он уменьшается на 1 за каждую разыгранную карту (любым бойцом); на 0 враг действует.
- **Атрибуты (Ego)**: `Passion`, `Instinct`, `Void`, `Order`, `Justice`. У врага есть уязвимый атрибут (иконка рядом со счётчиком действий).
- **Tenacity** — шкала стойкости врага под полоской HP. Попадание картой **того же атрибута** (Weakness) наносит гораздо больший Tenacity Damage, который растёт со стоимостью карты. Когда Tenacity обнуляется, срабатывает **Break/Ravage**: команда получает **+1 AP**, боец лечится от стресса, а Action Count врага увеличивается на 1 (его ход откладывается). В состоянии **Ravage** на враге срабатывают многие эффекты (`Afterglow`, `Ember`, `Ravage`-триггеры).
- **Tenacity Damage** измеряется в «единицах шкалы»: 1 Tenacity Damage = 1 полоска; бывают дробные значения (0.5). Часть эпифаний Селены (`Tactical Maneuver IV`) умеет **восстанавливать** шкалу Tenacity врага, чтобы сломать его повторно.
- **Weakness Attack** — атака картой считается Weakness (как по уязвимому атрибуту), даже если атрибут другой. **Weak Point Damage** — «урон как будто с элементальным преимуществом». **Passion Weakness** на 1 ход делает цель уязвимой к картам Passion для всех бойцов.
- **Fixed Damage** и **Fixed DoT** не множатся и не режутся модификаторами урона; **Fixed Shield** игнорирует постоянные эффекты.

### Урон, щит, лечение (кратко)

- Обычный урон: `35% ATK × множитель карты` (множитель карты — проценты на карте; например, 100% Damage = 0.35×ATK).
- Defense-based урон: `(30% ATK + 210% DEF) × 0.35 × множитель карты`.
- Щит и лечение считаются от защиты (базовая ≈ 30% DEF; дополнительные проценты DEF работают вдвое слабее).
- Модификаторы получения урона: `Vulnerable` (×1.5, тратит стак), `Weaken` (×0.75 наносимого, тратит стак), элементарное преимущество (×1.25), `Damage Reduction` (−15%), `Fortitude` (−20% за стак).
- Крит: шанс/урон крита отдельными статами; часть карт и эффектов гарантирует/повышает крит (например, Counterattack может критовать).

### Стресс и Mental Breakdown

- При получении **урона по HP** растёт стресс (шкала 0–100). Урон, полностью заблокированный щитом, стресс не даёт.
- На 100 стресса — **Mental Breakdown**: команда теряет 1/3 максимального HP, Ego Skill сломавшегося бойца отключается, а его карты заменяются на **Breakdown-карты**. Их нужно разыграть 5 раз (с каждым следующим срывом порог растёт; в Deep Trauma — жёстче: 5 → 6 → 8 → 10 → 12).
- Восстановление после срыва: стресс сбрасывается в 0 (в Deep Trauma — на треть), команда возвращает максимальное HP бойца (половина потерянного лечится сразу, остальное надо лечить), а Ego Skill бойца становится **на 4 EP дешевле**.
- Стресс снижают: лечение (1–6 стресса в зависимости от объёма лечения), слом Tenacity врага, отдых на стоянках, отдельные карты. Избыточное лечение стресс не снижает.
- В Deep Trauma есть **Mental Afflictions**: часть персонажей получает дополнительный стресс в боевых/небоевых узлах или при отсутствии изменений HP. В конце забега с Mental Breakdown сейв-дата персонажа «портится» — лечится терапией в Epione Center (или стиранием памяти).

### Эпифании

- **Эпифания карты (каталог, Epiphany 1–5)** — ветки прокачки конкретной карты: меняются цифры, стоимость, иногда тип (Skill ↔ Attack ↔ Upgrade) и теги. Всего 638 строк у 152 базовых карт; у большинства карт по 4–5 вариантов.
- **Боевые эпифании** — отдельная механика внутри забега:
  1. У бойца загорается лампочка — при розыгрыше его карты в колоду **навсегда** добавляется его уникальная карта (в ход получения стоит 0 AP).
  2. На карте появляется сияние в левом углу — при розыгрыше она получает случайное улучшение; редко вместо обычного выпадает **Divine Epiphany** с бонусным эффектом одного из богов.
- В «Спуске» эпифании CZN соответствуют **прозрениям** (5 веток, выбор одной из трёх), а Divine/Neutral epiphany — идее **печатей**.

### Прочее из режимов

- **Protos Skills** (в бою, расходуют песочные часы, обновляются ежедневно): 1 час — перемотать последнюю карту, 2 часа — перегенерировать Ego Skills, 3 часа — перемотать текущий ход.
- **Chaos Manifestation** — основной рогалик-режим: карта узлов, бои/элиты/события/магазины/стоянки/босс. За забег копится **Save Data** (карты, эпифании, снаряжение), который можно переносить в другие режимы; в конце забега из 3 случайных карт колоды можно выбрать одну и сделать копию (с учётом Data Cap).
- **Deep Trauma** — усложнённый Chaos: стресс опаснее, есть Mental Afflictions и особые монстры из трупов врагов, выше Data Cap и щедрее награды.
- **Zero System** и **Basin of Hyperspace** на момент сбора — режимы без публичного описания; в текущем каталоге карт не отражены.

## 2. Слоты, редкость и теги каталога

В каталоге 979 строк: **341 базовая карта** и **638 эпифаний**.
Из 341 базовой: 121 Basic, 150 Signature, 35 Ego Skill, 35 Partners.
Типы базовых: Attack 165, Skill 148, Upgrade 28.
Цены базовых: 0 — 29, 1 — 203, 2 — 47, 3 — 22, 4 — 8, 5–7 — 30 (Ego), −1 (X-cost) — 2.

### Теги (`traits`) в каталоге

| Тег | Базовые | Всего строк | Что делает в CZN | В «Спуске» |
|---|---:|---:|---|---|
| `Unique` | 30 | 137 | Нельзя иметь больше одной копии | Единственная |
| `Retain` | 15 | 79 | Не сбрасывается в конце хода | Сохранение |
| `Initiation` | 9 | 61 | В начале боя кладётся наверх колоды добора | Инициация |
| `Lead` | 12 | 60 | В начале хода 50% шанс снизить цену на 1 до розыгрыша другой карты | Наведение |
| `Haste` | 7 | 35 | Карта не уменьшает Action Count врага | — |
| `Exhaust` | 6 | 32 | После розыгрыша — в изгнание | Изгнание |
| `Quietus` | 4 | 19 | Срабатывает при сбросе; до конца хода не возвращается из Used | Тишина |
| `Pulverize` | 4 | 13 | +20% урона по цели, у которой есть щит | Дробление |
| `Bullet` | 3 | 10 | Семейство «пуль» | Пуля (как тег) |
| `Finale` | 3 | 9 | После розыгрыша завершает ход | Финал |
| `Linked` | 3 | 9 | Ручной розыгрыш сбрасывает другие Linked-карты в руке | Связь |
| `Exhaust 2` | 1 | 8 | Изгоняется после 2 розыгрышей | Изгнание 2 |
| `Opener` | 1 | 8 | В начале боя разыгрывается за AP; если AP не хватает — не активируется | — |
| `Celestial` | 1 | 6 | Срабатывает, когда разыграна карта стоимостью 2+ | — |
| `Weakness Attack` | 2 | 4 | Атака этой картой считается Weakness | — |
| `Ephemeral` | 1 | 4 | Оставшись в руке в конце хода, изгоняется | Мимолётная |
| `Blessing` | 1 | 4 | При переходе из руки в сброс, если щит < 30% макс. HP — 60% фиксированного щита | Благословение |
| `Ignition` | 0 | 3 | У Nine связан с `Incinerate` (создание Hew при изгнании), у Hilde — с `Piercing`; в словаре Prydwen отдельной статьи нет | — |
| `Unactivatable` | 2 | 2 | Карту нельзя разыграть | Неактивируемая |
| `Combo` | 0 | 1 | Если предыдущая разыграна карта того же атрибута — доп. эффект | Тег «Комбо» есть, но правило CZN не переносилось |

### Термины в текстах карт, которых нет в `traits`

Их стоит искать в `effects.json`/`--search`, но полезно помнить значения:

- **Extra Attack** — дополнительная атака (не карта), обычно 100% ATK; триггерится эффектами (Mark, Resonance, Commence the Hunt, Decibel и т.д.).
- **Coordinated Attack / Joint Attack** — Extra Attack, срабатывающий, когда атакует союзник.
- **Proc** — активировать карту/эффект без обычного розыгрыша (например, из колоды добора или из руки), как в `G Chord` Нии или `Fighting Spirit` Найн.
- **Attunement** — эффект срабатывает, когда карта попадает в руку обычным добором или эффектом (при «перемещении» в руку не срабатывает).
- **Streak** (в каталоге GachaData) — то же, что **Combo** в актуальной локализации: бонус, если предыдущая карта была того же атрибута.
- **Efficiency** (Anika) — доп. эффект, если карта разыграна со сниженной стоимостью (например, после Lead).
- **Destroy** — срабатывает, если цель побеждена или в Downed.
- **DMG-Based Shield / Recovery** — щит/лечение в % от нанесённого урона (лечение ограничено 20% макс. HP).
- **Breakthrough** (в тексте Ember) — состояние сломленной Tenacity (Ravage).

## 3. Словарь эффектов и уникальных механик

Все 158 записей из Prydwen Effects Dictionary, разбитые по группам. В `data/czn/effects.json` у каждой записи есть оригинальный английский текст `text`.

### 3.1 Боевые понятия и общие статусы (39)

| Название | Тип | Владелец | Что делает |
|---|---|---|---|
| **Action Count** | Effect | — | Счётчик действий врага: уменьшается на 1 за каждую разыгранную карту; на 0 враг действует. |
| **Action Slow** | Effect | — | Когда союзник разыгрывает карту с [Haste], Morale всех врагов снижается на 1 ход; при срабатывании Action Slow уменьшается на 1. |
| **Attack Weakness** | Effect | — | Атака монстра по уязвимому атрибуту повышает урон и сильнее снижает Tenacity. |
| **Basic Card** | Effect | — | Стартовая карта с базовой функцией: только урон, щит или лечение. |
| **Break** | Effect | — | Эффект срабатывает в момент слома врага (Tenacity до 0). |
| **Broken** | Effect | — | Полоска Tenacity врага полностью сломана. |
| **Coordinated Attack** | Effect | — | Когда союзник атакует, боец совершает совместную атаку на 100% силы атаки. |
| **Counterattack** | Effect | — | При получении урона нанести 150% Defense-based урона атакующему; при идеальном блоке щитом — 300%. Срабатывание уменьшает Counterattack на 1 (макс. 10); может критовать. |
| **Damage** | Effect | — | Нанести урон в размере 35% ATK бойца (базовая формула). |
| **Damage Reduction** | Effect | — | Снижает получаемый урон на 15%; при срабатывании уменьшается на 1. |
| **Defeat** | Other | — | Срабатывает, когда цель побеждена. |
| **Defense Damage** | Effect | — | Урон = 210% защиты + 30% атаки. |
| **DMG-Based Recovery** | Effect | — | Фиксированное лечение в размере % от нанесённого урона, не выше 20% макс. HP. |
| **Fixed Damage** | Effect | — | Урон, который нельзя изменить другими эффектами. |
| **Fixed DoT** | Effect | — | Урон, игнорирующий модификаторы статусов; постоянный DoT. |
| **Fixed Shield** | Other | — | Щит, игнорирующий постоянные эффекты. |
| **Fortitude** | Effect | — | Получаемый урон −20% за каждый стак Fortitude. |
| **Hand Lock** | Unique effect | — | На 1 ход нельзя перемещать или добирать карты в руку (кроме обычного добора в начале хода). |
| **Heal** | Effect | — | Лечение на основе защиты (30% DEF); случайный боец восстанавливает 1–6 стресса в зависимости от объёма лечения. |
| **Immunity** | Effect | — | Не получает вредные эффекты; при срабатывании Immunity уменьшается на 1. |
| **Impair** | Effect | — | −50% щита; при срабатывании Impair уменьшается на 1. |
| **Joint Attack** | Effect | — | Когда союзник атакует, боец бьёт вместе с ним на 100% силы атаки. |
| **Mark** | Effect | Selena | При использовании Attack-карт — 100% Extra Attack по отмеченной цели; урон по Tenacity на 0 стоимости; Mark уменьшается на 1. |
| **Mental Breakdown** | Effect | — | Нельзя получать карты, Epiphany и удалять карты; Ego Skill бойца недоступен. |
| **Morale** | Effect | — | +20% урона за каждый стак Morale. |
| **Passion** | Effect | — | Триггер при использовании карты атрибута Passion (Страсть). |
| **Passion Weakness** | Unique effect | — | На 1 ход: карты Passion получают Weakness Attack (считаются атакой по уязвимому атрибуту). |
| **Ravage** | Other | — | Срабатывает, когда Tenacity монстра полностью снижена; в Ravage команда получает 1 AP. |
| **Resolve** | Effect | Amir | Получение щита +20 за каждый стак Resolve. |
| **Retain Shield** | Effect | — | Сохранять 50% щита в конце хода; при срабатывании уменьшается на 1. |
| **Shield** | Effect | — | Щит на основе защиты (30% DEF). |
| **Shield Break** | Effect | — | Эффект срабатывает, когда щит цели снят картами. |
| **Shield Retention** | Effect | — | Сохранять 50% щита; при срабатывании уменьшается на 1. |
| **Shock** | Effect | — | При получении удара Attack-картой — фиксированный урон 80%; если у монстра есть щит, урон +50%. |
| **Tenacity** | Effect | — | Атрибут монстра; при атаке картой того же атрибута срабатывает Attack Weakness. |
| **Tenacity Damage** | Effect | — | Урон по шкале Tenacity монстра. |
| **Vulnerable** | Effect | — | Получаемый урон +50%; после срабатывания Vulnerable уменьшается на 1. |
| **Weak Point Damage** | Effect | — | Урон считается нанесённым с элементальным преимуществом. |
| **Weaken** | Effect | — | Наносимый урон −25%; при срабатывании Weaken уменьшается на 1. |

### 3.2 Ключевые слова и правила карт (35)

| Название | Тип | Владелец | Что делает |
|---|---|---|---|
| **Blessing** | Tag | — | Если при переходе карты из руки в сброс (Graveyard) щит ниже 30% макс. HP — дать 60% фиксированного щита. |
| **Blocked** | Tag | — | Эффекты карты не срабатывают при розыгрыше; при розыгрыше снять Seal. |
| **Bullet** | Tag | — | Карта с ключевым словом Bullet (семейство пуль). |
| **Celestial** | Tag | — | Срабатывает, когда используется карта стоимостью 2 и выше. |
| **Chain** | Effect | — | В начале следующего хода эффект повторяется ещё раз без дополнительных модификаторов. |
| **Combo** | Effect | — | Срабатывает, если предыдущая разыгранная карта была того же атрибута. |
| **Combo [Tag]** | Tag | — | Когда союзник разыгрывает карту, активировать эту карту. |
| **Destroy** | Effect | — | Срабатывает, если цель побеждена или в состоянии Downed. |
| **Ephemeral** | Tag | — | Если карта остаётся в руке в конце хода — изгнать её. |
| **Exhaust** | Tag | — | После использования карта уходит в стопку изгнания (Exhaust). |
| **Exhaust 1** | Tag | — | После 1 использования изгоняется. |
| **Exhaust 2** | Tag | — | После 2 использований изгоняется. |
| **Exhaust 3** | Tag | — | После 3 использований изгоняется. |
| **Exhaust 5** | Tag | — | После 5 использований изгоняется. |
| **Finale** | Tag | — | После розыгрыша этой карты ход немедленно заканчивается. |
| **Forbidden** | Tag | — | Для карты недоступны Epiphany, копирование и удаление. |
| **Haste** | Tag | — | Карта не уменьшает счётчик действий врага (Action Count). |
| **Incinerate** | Effect | Nine | Эффект, срабатывающий при изгнании (Exhaust) этой карты. |
| **Initiation** | Effect | — | В начале боя карта кладётся наверх колоды добора. |
| **Lead** | Tag | — | В начале хода с шансом 50% цена карты уменьшается на 1; эффект исчезает после розыгрыша другой карты. |
| **Linked** | Tag | — | При ручном розыгрыше сбрасывает все другие Linked-карты в руке. |
| **Opener** | Tag | — | В начале боя активируется за AP; если AP не хватает — не активируется. |
| **Pulverize** | Effect | — | При попадании по цели со щитом +20% урона. |
| **Quietus** | Tag | — | Срабатывает при сбросе карты; в этом ходу её нельзя вернуть из стопки использованных. |
| **Remove** | Tag | — | После использования карта полностью удаляется из колоды. |
| **Residue** | Tag | — | Карта не покидает колоду добора; игнорирует Unactivatable и может быть активирована эффектами (Proc). |
| **Retain** | Tag | — | Карта не сбрасывается в конце хода. |
| **Retrieve** | Effect | — | Когда карта попадает в сброс (Graveyard), вернуть её в руку; после срабатывания эффект снимается. |
| **Retrieve 3** | Effect | — | Возврат в руку до 3 раз; счётчик уменьшается на 1 при срабатывании. |
| **Retrieve 4** | Other | — | Возврат в руку до 4 раз; счётчик уменьшается на 1 при срабатывании. |
| **Save** | Effect | — | Action Point сохраняется; при срабатывании Storage уменьшается на 1. |
| **Unactivatable** | Tag | — | Карту нельзя разыграть. |
| **Unique** | Tag | — | Нельзя иметь больше одной карты с Unique. |
| **Unusable** | Tag | — | Карта неприменима. |
| **Weakness Attack** | Tag | — | Атака этой картой считается Weakness (по уязвимому атрибуту). |

### 3.3 Уникальные механики и состояния (80)

| Название | Тип | Владелец | Что делает |
|---|---|---|---|
| **Afterglow** | Effect | Sereniel | +1 к урону по Tenacity для атакующих карт; +50% урона, если цель в Ravage. При срабатывании уменьшается на 1. |
| **Aftershock** | Effect | — | Когда цель, затронутая этим эффектом, получает удар картой — 300% фиксированного урона всем остальным целям. При срабатывании уменьшается на 1. |
| **Agony** | Effect | Tressa, Olga | В конце хода фиксированный DoT = 50% от стаков Agony; при срабатывании стаки уменьшаются вдвое (макс. 20). |
| **Anticipation** | Unique effect | — | На 3 стаках Anticipation создать 1 Promise LUV и уменьшить Anticipation на 3. |
| **Ballista** | Unique effect | Veronica | Семейство карт-баллист: Ballista, Piercing/Enhanced/Giant/Shelling/Micro Ballista. |
| **Bind** | Effect | Chizuru | Одинаковые Bind-карты одного бойца в одной стопке (кроме Used и Exhaust) или в руке складываются в одну; при 3+ стаках превращаются в Shadow of the Moon+. При розыгрыше счётчик сбрасывается. Макс. 5 стаков. |
| **Bind (1/10)** | Tag | Chizuru | Вариант Bind: складывается до 10 стаков, сброс при розыгрыше. |
| **Bind (1/3)** | Tag | Chizuru | Вариант Bind: максимум 3 стака, сброс при розыгрыше. |
| **Bind 1** | Tag | Chizuru | Bind-карты в руке складываются в одну; при 3+ стаках — Shadow of the Moon+; при розыгрыше сброс, макс. 5. |
| **Bind 3** | Tag | Chizuru | Bind-карты в руке складываются в одну; при 3+ стаках — Shadow of the Moon+; при розыгрыше сброс, макс. 5. |
| **Brand of Agony** | Unique effect | Olga | Когда Agony этого бойца активируется — вернуть 1 Rift of Severance в руку и снизить цену на 1 до розыгрыша; Brand of Agony уменьшается на 1 (макс. 3). |
| **Brand of Fracture** | Unique effect | Olga | Когда Fracture этого бойца активируется — вернуть 1 Dispersed Desire в руку и снизить цену на 1; Brand of Fracture уменьшается на 1 (макс. 3). |
| **Brand of the Cycle** | Unique effect | — | Получаемый урон от Rossweisse +20%; при срабатывании Brand of the Cycle уменьшается на 1. |
| **Chronal Ascension** | Effect | Rita | Когда базовая или уникальная карта Риты используется, Chronal Ascension тратится как стоимость; Chronicle за неё не начисляется. В конце хода снимается. |
| **Chronicle** | Effect | Rita | В начале хода уменьшается весь Chronicle; за каждое снижение даётся Chronal Ascension (макс. 6). Пока есть Chronal Ascension, Chronicle не начисляется. |
| **Commence the Hunt** | Unique effect | Hugo | При розыгрыше Targeting Attack Card — 50% Extra Attack по цели, стак уменьшается на 1; урон Extra Attack +30% за стак (макс. 5). |
| **Creation** | Unique effect | Orlea | Три типа созданий Орлеи (Softie, Swiftie, Sturdie); одинаковые существа в руке сливаются и эволюционируют до 3 звёзд. |
| **Creation★** | Unique effect | Orlea | Созданные карты Softie★, Swiftie★, Sturdie★. |
| **Creation★★** | Unique effect | Orlea | Созданные карты Softie★★, Swiftie★★, Sturdie★★. |
| **Creation★★★** | Unique effect | Orlea | Созданные карты Softie★★★, Swiftie★★★, Sturdie★★★. |
| **Crystallization** | Effect | Magna, Maribell | В конце хода — фиксированный щит 20% за каждый стак Crystallization. |
| **Cursed Shackles** | Effect | Chizuru | Когда союзник бьёт Attack-картой (кроме Bind) по цели с Cursed Shackles — +1 Will-O'-Wisp за каждый хит. На новой цели метка снимается. |
| **Dark** | Unique effect | — | В начале хода перемещается в руку и кладётся справа; если в руке остались только Light, Dark и Bind — Light, Dark и Sword Tassel сливаются в Equilux. |
| **Dark Mist Stance** | Unique effect | Rin | Активна стойка Тёмного Тумана Рины; чужая Attack-карта снимает её. |
| **Death Brand** | Effect | — | +80% урона, когда эта карта атакует цель с Death Brand. |
| **Decibel** | Unique effect | Nia | При перетасовке: союзник бьёт 50% Extra Attack по случайному врагу (Decibel снимается). Лечение 50% за стак и +50% урона Extra Attack за стак (макс. 5). |
| **Deluge** | Unique effect | Mika | В начале хода даёт 1 Wave. |
| **Descent** | Unique effect | Fei | При 8+ стаках Descent создать 1 Heavensfall в руку; при создании Descent уменьшается на 8 (макс. 10 раз за ход). |
| **Dirge Bullet** | Unique effect | Renoa | 160% урона; при попадании в сброс — 120% Extra Attack по случайному врагу. |
| **Dream of the Devoured** | Unique effect | — | Урон Attack-карт +17%; при срабатывании снять эффект. |
| **Effulgent Light** | Unique effect | Heidemarie | На 3 стаках Effulgent Light Effulgent Compression превращается в Effulgent Release; при срабатывании Effulgent Light снимается. |
| **Elasticity** | Effect | Nia | При Extra Attack союзника лечение 50% за каждый стак; при срабатывании Elasticity снимается (макс. 5). |
| **Ember** | Unique effect | Mei Lin | При попадании по цели в состоянии Ravage или при её входе в Ravage — +30% урона за стак Ember. После срабатывания снимается (до 5 стаков). |
| **Engrave Agony** | Effect | Tressa | При получении Agony даёт дополнительно 2 Agony. |
| **Equilux** | Unique effect | — | В начале хода перемещается в руку; при перемещении распадается на Light и Dark (1 раз за ход). Hit Count фиксирован = 1. |
| **Flame Arts** | Unique effect | Fei | На 3 стаках — 120% Extra Attack по последнему атакованному врагу; при срабатывании Flame Arts уменьшается на 3. |
| **Form Upgrade** | Effect | Tiphera | Пока карта в руке, при розыгрыше Archetype-карты случайный эффект +100% до использования. Макс. 3 стака. |
| **Fracture** | Effect | Arabella, Olga | В конце хода DoT 40% за каждый стак Fracture; при срабатывании стаки уменьшаются вдвое (макс. 30). |
| **Fracture Amplification** | Unique effect | Arabella | Когда срабатывает Fracture союзников — +1 Fracture цели (если враг один: +2 и урон Fracture Арабеллы +20%); не складывается, снимается при смене цели. |
| **Harmonization** | Effect | Tiphera | Срабатывает, если стоимость карты совпадает с текущим AP (удваивает эффекты карты). |
| **Heart Bullet** | Unique effect | Diana | Семейство Heart Breaker / Heart Shaker. |
| **Honed Edge** | Effect | Nine | Урон Defense-based атакующих карт +20% на 1 ход (макс. 3 стака). |
| **Honed Edge+** | Effect | Nine | Улучшенная версия Honed Edge: урон Defense-based атакующих карт +20% на 1 ход (макс. 3). |
| **Ice Wall** | Effect | Magna | 1 ход контратаки против всех врагов. |
| **Inhibit** | Unique effect | Chizuru | Нельзя влиять на AP эффектами прироста/потери (кроме карт и постоянных эффектов этого бойца, начала хода и Ravage). Добавляет +1 хит Shadow of the Moon / Shadow of the Moon+. |
| **Inspiration** | Effect | Yuki | Эффект срабатывает, когда карта добрана способностью. |
| **Ionization** | Unique effect | Hilde | Получаемый урон +8% за стак Ionization; от Хильды дополнительно +4% за стак (макс. 12). |
| **Kyrken's Aegis** | Unique effect | — | Урон Attack-карт +20%, финальный урон Flicker Blade +15%. |
| **Launcher Bullet** | Unique effect | Lucas | Семейство: Flashbang, Explosive Shot, Dispersing Shot, Flame Shot, Cold Shot. |
| **Light** | Unique effect | — | В начале хода перемещается в руку и кладётся слева; если в руке остались только Light, Dark и Bind — сливаются в Equilux. |
| **Lux Blessing** | Effect | — | Фиксированный урон, равный урону, заблокированному щитом; урон +50% за каждую Lux Engraving; при срабатывании уменьшается на 1. |
| **Lux Engraving** | Effect | — | Усиливает эффект гравировки Persona-карты за каждую Lux Engraving на Persona-картах и снаряжении этого бойца. |
| **Maribell Shelter MK.II** | Unique effect | Maribell | Когда союзник разыгрывает Attack-карту, Марбель получает фиксированный щит 30% от нанесённого урона. |
| **Metallization** | Unique effect | Amir | При получении щита способностью — 80% Defense-based урона случайному врагу и 80% щита. |
| **Performance Burnout** | Unique effect | Tenebria | На 30 стаках нельзя использовать Rhythm-карты. В конце хода снимается. |
| **Performance Buzz** | Unique effect | Tenebria | В конце хода 100% урона случайным врагам за каждый стак Performance Buzz (макс. 10). |
| **Ponopoko's Cheer** | Unique effect | Arwen | Получаемый урон −10%; при срабатывании снимается (до 3 стаков). |
| **Predation** | Effect | Narja | В состоянии Voracity урон Attack-карт +80%; при срабатывании уменьшается на 1. |
| **Punishment** | Effect | — | При получении щита — 200% фиксированного урона всем союзникам и Punishment уменьшается на 1. |
| **Purity** | Unique effect | — | Срабатывает, если в руке нет карт других атрибутов. |
| **Quest Card** | Unique effect | Cassius | Triple 0, Triple 1, Straight, Full House — карты, получаемые за выполнение квестов Кассиуса. |
| **Rapacity** | Unique effect | Olga | Урон этой карты также считается DoT. При наложении Fracture или Agony Rapacity +1; при активации Reckoning сбрасывается (макс. 30). |
| **Reload** | Unique effect | Veronica | +50% урона Ballista; снимается в конце хода (макс. 3 стака). |
| **Rendez-vous** | Unique effect | — | +25% Weakness-урона союзным Attack-картам Justice и +60% урона этих карт; при активации такой карты Rendez-vous уменьшается на 1. |
| **Resonance** | Effect | Diana | При сбросе карты — 80% Extra Attack; Resonance уменьшается на 1. |
| **Retain Dark Mist Stance** | Unique effect | Rin | На 1 ход сохранять Dark Mist Stance, даже если другой боец разыгрывает Attack-карту. |
| **Rhythm Cards** | Unique effect | Tenebria | Особые карты Тенебрии: тип урона зависит от класса владельца; за каждую разыгранную Rhythm-карту даётся 1 Performance Burnout. |
| **Scorched** | Effect | Olga | Когда Action Count цели уменьшается — DoT = это количество × 80 (макс. 10); при срабатывании Scorched уменьшается на 1, в конце хода снимается. |
| **Shattering** | Unique effect | Olga | Когда DoT цели срабатывает — фиксированный урон 30% от нанесённого урона (не может критовать); в конце хода Shattering уменьшается на 1. |
| **Shockwave** | Unique effect | Anika | На 1 ход цель получает вдвое больше урона по Tenacity; в Ravage — ещё +50% получаемого урона. |
| **Silver Veil** | Unique effect | Khalipe | На 3 стаках — 400% Defense-based урона всем врагам; после срабатывания Silver Veil снимается. |
| **Spore Propagation** | Effect | — | Получаемый урон +10% за стак; при срабатывании снимаются все стаки. |
| **Stampede** | Unique effect | Anika | +5% урона союзных Attack-карт; для Аники бонус ×2. В конце хода снимается (макс. 5 стаков). |
| **Super Carrot Power!** | Unique effect | — | Урон атакующих карт +18%; при срабатывании снимается. |
| **Tactical Analysis** | Unique effect | Mika | В конце хода получить 1 Wave за каждое оставшееся AP. |
| **Throb** | Effect | — | В конце хода 70% фиксированного урона всем врагам за каждый Pulse. |
| **Voracity** | Effect | Narja | При попадании Attack-картой — 40% фиксированного лечения; при HP 50%+ урон Attack-карт +30%; при срабатывании уменьшается на 1 (макс. 30). |
| **Wave** | Unique effect | Mika | На 3 Wave — получить 1 AP и уменьшить Wave на 3. |
| **Will-O'-Wisp** | Effect | Chizuru | При 5 стаках создать 1 Shadow of the Moon; при срабатывании уменьшается на 5. |
| **Zero In** | Unique effect | Hilde | В конце хода 35% Extra Attack по врагу с наибольшим HP за каждый стак Zero In; при срабатывании снимается (макс. 60). |

### 3.4 Синергии талантов (4)

| Название | Тип | Владелец | Что делает |
|---|---|---|---|
| **Claim** | Tag | — | Синергия талантов Claim: 3+ — при наложении вредного эффекта на врага 2 Morale на 1 ход (2 раза за ход); 5+ — урон DoT +35%; 7+ — в начале боя 9 Claim: Desire. Карты Claim дают 1 Claim: Desire; на 10 — создать Desire Manifestation: Claim в руку. |
| **Control** | Tag | — | Синергия талантов Control: 3+ — когда враг действует, 2 Agony всем врагам; 5+ — +5% крит. шанса за каждого врага; 7+ — в начале боя 9 Control: Desire; карты Control дают Desire, на 10 — Desire Manifestation: Control. |
| **Inquiry** | Tag | — | Синергия талантов Inquiry: 3+ — при доборе случайно 1 Weaken или Vulnerable врагу (4 раза за ход); 5+ — при наложении вредного эффекта на врага добрать 1 (2 раза за ход); 7+ — в начале боя 9 Inquiry: Desire; карты Inquiry дают Desire, на 10 — Desire Manifestation: Inquiry. |
| **Survival** | Tag | — | Синергия талантов Survival: 3+ — получаемый урон −10% и 100% фиксированного щита в конце хода; 5+ — в начале хода при 50%+ HP дать 3 Morale, Resolve, Fortitude на 1 ход; 7+ — в начале боя 9 Survival: Desire; карты Survival дают Desire, на 10 — Desire Manifestation: Survival. |

## 4. Бойцы и их движки

38 бойцов с картами в каталоге. Класс определяет позицию (передняя/средняя/задняя линия) и совместимость с пассивкой партнёра; атрибут — элементальную слабость врагов и теги вроде `Passion Weakness`.

| Боец | Класс / Атрибут | Basic / Sig / Ego | Механика | Ключевые термины |
|---|---|---|---|---|
| **Adelheid** | Vanguard / Void | 3 / 4 / 1 | Благословения (Blessing), сохранение щита и создание сказочных защитников (Doggie/Teddy); защита через Blessing-карты и Shield Retention. | Blessing, Shield Retention |
| **Amir** | Vanguard / Order | 3 / 4 / 1 | Металлизация (Metallization) и Resolve: щит, снижение урона, трата стаков Metallization на Vulnerable и AoE-урон. | Metallization, Resolve |
| **Anika** | Striker / Order | 3 / 4 / 1 | Lead-карты и Efficiency (доп. эффект, если цена карты была снижена); Shockwave удваивает урон по Tenacity, Stampede баффает атаки союзников, Weakness Attack и Destroy. | Efficiency, Shockwave, Stampede, Destroy, Weakness Attack |
| **Arabella** | Striker / Instinct | 3 / 4 / 1 | Fracture (перелом) по всем врагам, Fracture Amplification и урон за каждый тип вредного эффекта на цели; активация Fracture. | Fracture, Fracture Amplification |
| **Beryl** | Ranger / Justice | 4 / 4 / 1 | Retain-атаки, усиливающиеся при удержании в руке (доп. хиты/урон), и создание/удешевление атакующих копий Opening Found и Charged Shot. | Retain |
| **Cassius** | Controller / Instinct | 4 / 4 / 1 | Карты-квесты (Quest Card), снижение Morale врагов, добор/фильтрация колоды и удешевление карт по числу выполненных квестов. | Quest Card, Morale |
| **Chizuru** | Psionic / Void | 3 / 4 / 1 | Bind (слияние одинаковых карт) превращает их в Shadow of the Moon+, Will-O'-Wisp (5 → Shadow of the Moon), Cursed Shackles на цели и Inhibit; многохитовые Bind-атаки. | Bind, Will-O'-Wisp, Shadow of the Moon, Cursed Shackles, Inhibit |
| **Diana** | Hunter / Passion | 3 / 4 / 1 | Heart Bullet (Heart Breaker/Heart Shaker), Quietus (срабатывание при сбросе), Resonance (Extra Attack при сбросе) и Bullet-синергия; игра от сброса карт. | Heart Bullet, Quietus, Resonance, Bullet |
| **Fei** | Ranger / Void | 3 / 4 / 1 | Descent (8 стаков → Heavensfall), Flame Arts (3 → Extra Attack), карты Inferno Rhapsody и X-стоимость; изгнание и добор/создание карт. | Descent, Flame Arts, Inferno Rhapsody |
| **Haru** | Striker / Justice | 4 / 4 / 1 | Anchor Shot растёт от числа активаций (до 10), Anchor Pointer возвращает и баффает её, Pulverize (+20% по целям со щитом); один усиляемый повторяемый удар. | Pulverize |
| **Heidemarie** | Ranger / Passion | 3 / 4 / 1 | Linked-карты (ручной розыгрыш сбрасывает остальные связанные), Effulgent Blade/Effulgent Light (3 → Effulgent Release) и урон за сброшенные карты; Quietus и Attunement. | Linked, Effulgent Light, Effulgent Blade, Quietus |
| **Hilde** | Ranger / Instinct | 3 / 4 / 1 | Ionization (+8% получаемого урона, макс. 12), Zero In (35% Extra Attack в конце хода, макс. 60), Weakness Attack и Lead; накопление стаков и автоматические атаки. | Ionization, Zero In, Weakness Attack, Lead |
| **Hugo** | Ranger / Order | 3 / 4 / 1 | Commence the Hunt: стаки дают автоматические Extra Attack по цели (50% базово, +30% за стак, макс. 5); триггеры от карт союзников и Haste. | Commence the Hunt, Haste |
| **Kayron** | Psionic / Void | 3 / 4 / 0 | Futility: создаёт неактивируемые токены, изгоняет их ради урона (Black Hole), удешевляет карты при изгнании; Oath of Vanity превращает Futility в атакующие карты. | Futility, Exhaust |
| **Khalipe** | Vanguard / Instinct | 4 / 4 / 1 | Defense-based урон и щит, Celestial (срабатывает на картах стоимостью 2+), Silver Veil (3 → 400% по всем врагам), Vulture Ejection/Greatsword Aquila, Retain и X-cost Finale. | Celestial, Silver Veil, Defense Damage, Finale |
| **Lucas** | Hunter / Passion | 3 / 4 / 1 | Launcher Bullet (семейство пуль: Flashbang, Explosive Shot, Dispersing Shot, Flame Shot, Cold Shot), создание пуль в начале хода (Extended Magazine), баффы Bullet и Fixed Damage при их изгнании. | Launcher Bullet, Bullet, Exhaust |
| **Luke** | Hunter / Order | 3 / 4 / 1 | Handgun Bullet (создаёт пули), крит-синергия (Chain Fire создаёт пули за криты), Finisher Round (Unactivatable до активации 5 Handgun Bullet), Dance of the Demon (хиты за Bullet) и Lead. | Bullet, Handgun Bullet, Unactivatable, Lead |
| **Magna** | Vanguard / Justice | 3 / 4 / 1 | Counterattack (150%/300% при идеальном блоке, макс. 10), Crystallization (щит в конце хода), Ice Wall (контратака по всем врагам), Defense-based урон, Vulnerable и Lead. | Counterattack, Crystallization, Ice Wall, Defense Damage |
| **Maribell** | Vanguard / Passion | 4 / 4 / 1 | Pulverize, DMG-Based Shield, Counterattack и Crystallization; Shelter Strike наносит фиксированный урон, равный текущему щиту; Maribell Shelter MK.II даёт щит от атак союзников. | Pulverize, Counterattack, Crystallization, Maribell Shelter MK.II, Fixed Damage |
| **Mei Lin** | Striker / Passion | 3 / 4 / 1 | Ember на цели (+30% урона при Ravage за стак, до 5), Passion Weakness (цель считается слабой к Passion), Rising Dragon Spire с Combo и доп. хитами, баффы Basic-карт и Weakness Attack. | Ember, Passion Weakness, Combo, Weakness Attack |
| **Mika** | Controller / Justice | 3 / 4 / 1 | Лечение и AP-движок: Wave (3 → +1 AP), Source of Water (цена 0: лечение + AP), Deluge (Wave в начале хода), Tactical Analysis (Wave за оставшееся AP). | Wave, Deluge, Tactical Analysis |
| **Narja** | Controller / Instinct | 3 / 4 / 1 | Voracity (лечение и +30% урона атак при HP 50%+; макс. 30), Predation (+80% урона атак), Defense-based урон/лечение, удешевление Mealtime при трате Voracity и усиление урона по Tenacity. | Voracity, Predation, Defense Damage |
| **Nia** | Controller / Instinct | 3 / 4 / 1 | Decibel (лечение и Extra Attack союзника при перетасовке; макс. 5), Elasticity (лечение при союзных Extra Attack), Proc карт из колоды добора, сброс и возврат карт наверх колоды, фильтрация добора. | Decibel, Elasticity |
| **Nine** | Vanguard / Order | 3 / 4 / 1 | Exhaust-синергия и Incinerate (при изгнании создать Hew Lv.1), Honed Edge (+20% Defense-based урона атак за стак при получении щита, макс. 3), цепочка Hew, Ephemeral и Unique. | Exhaust, Incinerate, Honed Edge, Ephemeral |
| **Olga** | Psionic / Instinct | 3 / 4 / 1 | Гибрид DoT: Fracture + Agony + Scorched (DoT при снижении Action Count), Shattering (фиксированный урон от сработавшего DoT), Brand of Agony/Fracture (возврат карт при активации состояний), Rapacity (урон считается DoT), End of the Line → Reckoning. | Agony, Fracture, Scorched, Shattering, Rapacity, Brand of Agony, Brand of Fracture |
| **Orlea** | Controller / Instinct | 3 / 3 / 1 | Creation (Softie/Swiftie/Sturdie ★→★★→★★★): создаёт существ, которые сливаются и эволюционируют в руке; активация Retain-эффектов, лечение и поддержка. | Creation, Retain |
| **Owen** | Striker / Passion | 3 / 4 / 1 | Wind Charge (+1 хит следующей атаке, возврат из сброса), Vulnerable, многохитовые атаки и щит; простой физический движок. | Vulnerable |
| **Rei** | Controller / Void | 3 / 4 / 1 | Бафф Basic-атак (+100%) и карт стоимостью 1 (+40%), изгнание карт из руки ради лечения/добора (Snack Time), Morale и возврат AP; гибкая поддержка и контроль колоды. | Exhaust, Morale |
| **Renoa** | Hunter / Void | 3 / 4 / 1 | Dirge Bullet (создаёт карты; при сбросе — 120% Extra Attack по случайному врагу), сброс Dirge Bullet ради урона, возврат из стопок и Retain. | Dirge Bullet, Retain |
| **Rin** | Striker / Void | 4 / 4 / 1 | Dark Mist Stance (усиливает карты и добавляет хиты; снимается чужой Attack-картой), сохранение стойки, Lead, Haste и серия «тёмного тумана» с доп. хитами за скиллы в руке. | Dark Mist Stance, Retain Dark Mist Stance, Haste, Lead |
| **Rita** | Psionic / Justice | 3 / 4 / 0 | Chronicle / Chronal Ascension: карты тратят Chronicle как стоимость (макс. 6), накопление Chronicle за сыгранные карты, манипуляции ценой (Future Decreed) и Time Paradox; ресурс времени. | Chronicle, Chronal Ascension |
| **Selena** | Ranger / Passion | 3 / 4 / 1 | Mark (100% Extra Attack по отмеченной цели при атаке; Sniper's Domain +80% к урону Mark), Coordinated Attack через союзников, Tenacity Damage (в т.ч. восстановление шкалы врагу), Passion Weakness. | Mark, Coordinated Attack, Tenacity Damage, Passion Weakness |
| **Sereniel** | Hunter / Instinct | 3 / 4 / 1 | Afterglow (+1 к Tenacity Damage атак, +50% урона в Ravage), Homing Laser (возвращается из сброса в руку при Ravage), множители попаданий и Tenacity Damage; игра от частых Ravage. | Afterglow, Homing Laser, Tenacity Damage |
| **Tenebria** | Psionic / Passion | 3 / 3 / 1 | Rhythm-карты (создаёт их союзникам; тип урона по классу владельца; +1 Performance Burnout за розыгрыш), Performance Buzz (урон в конце хода), 30 Burnout блокирует Rhythm; Opener, Haste, Encore (повтор последней Rhythm). | Rhythm Cards, Performance Burnout, Performance Buzz, Opener, Haste |
| **Tiphera** | Controller / Order | 3 / 4 / 1 | Archetype-карты (создание/выбор/дублирование), Harmonization (если цена карты равна AP — удвоить эффекты), Form Upgrade (+100% к случайному эффекту при розыгрыше Archetype, макс. 3), Dual Creation; Defense-based урон/щит/лечение. | Harmonization, Form Upgrade |
| **Tressa** | Psionic / Void | 3 / 4 / 1 | Agony (Fixed DoT 50% стаков в конце хода, стаки вдвое, макс. 20), Shadow Dagger / Advanced Shadow Dagger (создаёт и изгоняет/сбрасывает их ради урона), активация Agony (Cursed Gouge), Engrave Agony. | Agony, Engrave Agony, Shadow Dagger |
| **Veronica** | Ranger / Passion | 3 / 4 / 1 | Ballista (создаёт карты-баллисты в начале хода), Reload (+50% урона Ballista за стак, макс. 3; получает при скиллах союзников), бафф/выбор Ballista, Piercing-урон; движок турелей. | Ballista, Reload |
| **Yuki** | Striker / Order | 4 / 4 / 0 | Inspiration (срабатывает при доборе карты способностью: скидка/доп. эффект), Retain, баффы следующей атаки и Freezing Blade (120% урона всем врагам при активации Inspiration-карты). | Inspiration, Retain |

### Партнёры (35 Ego-карт)

У партнёра в каталоге одна карта — Ego Skill стоимостью 2–4 EP. Ниже все 35 для быстрого просмотра (полный текст — в `cards.json`).

| Партнёр | Карта | EP | Редкость | Эффект |
|---|---|---:|---|---|
| Alcea | **If You Require Assistance** | 3 | Normal | 250% Defense-Based Damage · 5 Caustic Remarks |
| Alyssa | **Vitality Boosting Potion** | 2 | Normal | Heal 100% · 1 Morale for 1 turn · When below 50% HP, increase Heal Amount by 50% |
| Anteia | **Scholarly Measures** | 2 | Normal | 180% Damage to all enemies · 1 Vulnerable |
| Arwen | **Pokopo ponpon!** | 3 | Normal | Heal 200% · 1 Damage Reduction |
| Clara | **Genius Stage Director** | 3 | Normal | 200% Shield · Select and Draw 2 Blessing card(s) from Draw Pile |
| Daisy | **Commencing Detection!** | 2 | Normal | 180% Shield · 1 Morale for 1 turn |
| Douglas | **Giant Bazooka** | 2 | Normal | 120% Damage to all enemies |
| Eishlen | **Innos’s Guardian** | 4 | Normal | 100% Shield · 50% Shield Retention for 1 turn (cannot stack) |
| Eloise | **Activate Defense Module** | 3 | Normal | For 1 turn, when a card is Exhausted, 1 Weaken to a random enemy |
| Emilie | **For My Mistress** | 2 | Normal | 300% Damage · 2 Sensory Deprivation |
| Erica | **Crackdown Beam Bombardment** | 2 | Normal | 200% Defense-based Damage to all enemies · 1 Counterattack · If any enemy’s Anticipated Action is attack, 1 Counterattack |
| Eunie | **Lay Down Suppressive Fire!** | 3 | Normal | 80% Damage to all enemies · 1 Leaving the Rest to You!, and when an enemy is defeated, 1 Ammo Transfer for each defeated |
| Gaya | **Ice Wyrm’s Roar** | 3 | Normal | 60% Defense-Based Damage · Draw 1 Attack Card(s) |
| Itsuku | **Moonlit Leisure** | 3 | Normal | 200% Damage to all enemies · 2 Fierce Winds |
| Ivy | **A New Visitor** | 3 | Normal | 2 Illusory Erosion |
| Kiara | **Lumina Explosion** | 3 | Normal | 200% Damage · +20% base Damage Amount for each card in Graveyard |
| Licinia | **Blossoming Venom** | 3 | Normal | Gain 1 AP · 3 Paralytic Poison to all enemies |
| Marianne | **Blood Stalker** | 3 | Normal | 350% Damage |
| Marin | **Azure Fury** | 3 | Normal | 200% Damage to all enemies · Draw 1 skill card(s) |
| Nakia | **Powerful Shot** | 2 | Normal | 200% Damage |
| Nyx | **Errante Hurricane** | 4 | Normal | Discard up to 3 card(s), · then Draw +1 card(s) equal to the number discarded |
| Rachel | **Hamburger Delivery, Sir!** | 2 | Normal | 100% Shield · Draw 1 |
| Raidel | **Analyze Weakness** | 2 | Normal | 100% Shield · 1 Counterattack |
| Ritochka | **Workplace hazards ahead!** | 2 | Normal | For 1 turn, 3 Morale |
| Rosaria | **Security team, requesting support!** | 2 | Normal | Draw 1 Upgrade Card(s) · If there are no Upgrade Cards in Draw Pile, Draw 1 |
| Serithea | **Crimson Romance** | 3 | Normal | 250% Damage · 2 Vulnerable |
| Solia | **Spacetime Rift** | 3 | Normal | 250% Damage · 1 Mark |
| Sophia | **Always Cheer For You** | 3 | Normal | 3 Die-hard Fan · Draw 1 · Discard up to 2 cards |
| Tiana | **Phase Alignment** | 3 | Normal | Draw 1 Exhaust card(s) · The next 2 time(s) an Ego Skill is used, Draw 1 Exhaust card(s) · Decrease Cost of the next Ego Skill used by 1 |
| Westmacott | **Clue Spotted** | 2 | Normal | Move 1 card(s) from hand to top of Draw Pile · Draw 2 of the assigned Combatant’s card(s) |
| Wilhelmina | **Tactical Command** | 2 | Normal | For 1 turn, 2 Morale · For 1 turn, 1 Fortitude |
| Yuri | **Drone Deployment!** | 3 | Normal | Draw 2 |
| Yvonne | **Consecration** | 2 | Normal | Heal 100% · 1 Fortitude for 1 turn |
| Zatera | **Flower of Memory** | 2 | Normal | 200% Shield |
| Zeta | **Undertaking the Mission** | 2 | Normal | 200% Defense-Based Damage · Draws 1 highest-cost card(s) |

## 5. Классы и атрибуты

| Класс | Позиция | Роль по GachaData |
|---|---|---|
| Striker | Front | Усиливают собственные боевые возможности и напрямую вытягивают свои атакующие карты |
| Vanguard | Front | Держат удары щитами или наносят урон от защиты |
| Ranger | Middle | Поддержка добором и подавление врагов через Extra Attack |
| Hunter | Middle | Давление множеством способов создавать атакующие карты |
| Psionic | Rear | Накладывают статусы и бьют через необычные механики |
| Controller | Rear | Усиливают урон, генерируют ресурсы и поддерживают отряд |

Атрибуты: **Passion, Instinct, Void, Order, Justice**. Прогрессия Chaos-зон в раннем доступе: Passion → Instinct → Void. Атрибут влияет на силу атак по уязвимому врагу (Weakness), на `Attack Weakness`, `Passion Weakness`, `Combo`/`Streak`, а также на урон Rhythm-карт (по классу владельца).

## 6. Сверка со «Спуском»: что уже есть и где искать новое

Проверено по `deck/model.py` (`TAG_LABELS`, `RULE_TAGS`) и `docs/descent_tags.md` на 19.12.2026.

**Уже перенесено как правила/теги:** `Retain` → Сохранение, `Exhaust / Exhaust N` → Изгнание / Изгнание N, `Unique` → Единственная, `Initiation` → Инициация, `Lead` → Наведение, `Quietus` → Тишина, `Blessing` → Благословение, `Linked` → Связь, `Ephemeral` → Мимолётная, `Pulverize` → Дробление, `Finale` → Финал, `Unactivatable` → Неактивируемая, `Bullet` → Пуля (семейство), `Vulnerable`/`Weaken` → Уязвимость/Слабость, `Mark` → Метка, `Fracture` → Надлом, `Futility` → Тлен, `Rhythm` → Ритм, `Counterattack` → Контратака/Шипы, реакции-контратаки; у Охотницы — Уворот. `Combo` в «Спуске» — свой тег серии, не та же механика.

**Ещё не перенесено как отдельные правила (кандидаты для будущих механик):**
- **Экономика действий:** `Haste` (не тратит Action Count), `Opener` (авто-розыгрыш за AP в начале боя), `Efficiency` (бонус при сниженной цене), `Wave` (3 → +1 AP), `Chronal Ascension/Chronicle` (трата стоимости ресурсом), `Inhibit` (защита AP от внешних эффектов).
- **Карточные триггеры и стопки:** `Quietus`-подобные срабатывания уже есть; не перенесены `Retrieve` (возврат из сброса в руку), `Residue` (карта не покидает колоду добора), `Chain` (повтор эффекта в начале следующего хода), `Celestial` (бонус за карту ценой 2+), `Combo` по атрибуту предыдущей карты, `Attunement` (бонус при доборе), `Hand Lock`.
- **Колода и создание карт:** `Bind` (одинаковые карты сливаются в одну и апгрейдятся), `Creation` (существа ★→★★→★★★), `Archetype` (создание/дубли/выбор), `Rhythm` уже есть; `Ballista`, `Heart Bullet`, `Launcher Bullet`, `Dirge Bullet`, `Shadow Dagger`, `Futility` (Тлен уже есть), `Dual Creation`.
- **Ресурсы-счётчики персонажей:** `Decibel` + `Elasticity` (Ниа), `Chronicle` (Рита), `Voracity/Predation` (Нарджа), `Descent/Flame Arts` (Фэй), `Crystallization` (Магна/Марибель), `Metallization/Resolve` (Амир), `Silver Veil` (Халипе), `Afterglow` (Серениэль), `Zero In/Ionization` (Хильда), `Performance Burnout/Performance Buzz` (Тенебрия), `Ember` (Мей Лин), `Scorched/Shattering/Rapacity` (Ольга), `Commence the Hunt` (Хьюго), `Mark` (Селена — в «Спуске» Метка уже есть в другом виде), `Honed Edge` (Найн), `Inspiration` (Юки), `Ice Wall` (Магна), `Harmonization/Form Upgrade` (Тифера).
- **DoT и состояния врага:** `Agony` (аналог кровотечения/яда по механике «половина стаков в конце хода»), `Fracture` (уже Надлом), `Scorched`, `Shattering`, `Ember`, `Predation`, `Ionization`, `Shockwave`, `Mark`, `Vulnerable/Weaken` (уже есть).
- **Защита и реакции:** `Counterattack` (уже в виде Контратаки), `Coordinated/Joint Attack`, `Retain Shield`, `Shield Retention`, `Crystallization`, `Metallization`, `Ice Wall`, `Blessing`, `Fortitude`, `Resolve`, `Damage Reduction`, `Immunity`, `Impair`.
- **Синергии талантов (сезонные):** `Claim`, `Control`, `Inquiry`, `Survival` — общие пороги 3/5/7 у отряда и карты Desire; отдельный слой прогрессии, не карты.

## Источники

- Каталог карт GachaData: <https://gacha-data.com/chaos-zero-nightmare/cards/> (979 карт, на 19.12.2026).
- Ростер, классы, атрибуты: <https://gacha-data.com/chaos-zero-nightmare/characters/>, <https://gacha-data.com/chaos-zero-nightmare/classes/>.
- Prydwen, Combat Explained: <https://www.prydwen.gg/chaos-zero-nightmare/guides/combat-explained>.
- Prydwen, Effects Dictionary (03.12.2026, 158 эффектов): <https://www.prydwen.gg/chaos-zero-nightmare/guides/effects-dictionary>.
- Prydwen, Damage/Shielding/Healing Formula (11.04.2026): <https://www.prydwen.gg/chaos-zero-nightmare/guides/damage-formula>.
- Prydwen, Partner System, Game Modes, Beginner Guide, Team Building Guide, страницы персонажей (Anika, Mei Lin, Selena и др.).
- Локальные материалы: `data/czn/*.json`, `docs/czn_cards.md`, `docs/czn_fun_research.md`, `docs/descent_tags.md`, `deck/model.py`.
