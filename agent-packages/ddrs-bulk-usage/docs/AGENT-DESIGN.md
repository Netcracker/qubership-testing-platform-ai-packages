# Дизайн агента: DDRS bulk workbook (сборка кейсов + локальный прогон)

> **Статус:** v1 — design-in → xlsx-out. **Обязательный вход пользователя:** workbook конфигурации `Rate_plan_Configuration_*.xlsx` (§2.1). **`ddrs-project.json` не вход** — это **скомпилированный план** после `discover-suites` в sandbox (`ddrs-bulk-usage/tests-ddrs/design/`), опционально promote в `tests-ddrs/`. Пайплайн: rate plan → discover → согласование `suites-draft.md` → `compose-suite(s)` → `validate`. ER — **именованная стратегия** в скомпилированном `er_profiles`, не хардкод по папке family.  
> **Репозиторий пакета:** `agent-packages/ddrs-bulk-usage` в [qubership-testing-platform-ai-packages](https://github.com/Netcracker/qubership-testing-platform-ai-packages).  
> **Связанные репозитории:** [atp3-ddrs-runner](https://github.com/Netcracker/atp3-ddrs-runner) (`ddrs.pyz`), тестовый репозиторий проекта (например `zain-tests-arco`), legacy bulk в `zain-tests/Seagull/diameter-env/bulk-usage`.

---

## 1. Цель и границы

Агент помогает QA-инженеру **собрать входную Excel-книгу bulk-кейсов** для DDRS-раннера, **заполнить ожидаемую стоимость (`EVENT COST ER`)** там, где это возможно из дизайн-артефактов, и **запустить прогон локально** через `tools/ddrs/ddrs.pyz` с конфигурацией окружения из репозитория кейсов.

| Требование | Описание |
|------------|----------|
| Сборка xlsx | Строки = сценарии usage; до прогона пусты колонки результата (`STATUS`, `EVENT COST AR`, `TC STATUS`, …); агент заполняет входные поля, включая `EVENT COST ER` где применимо |
| Локальный DDRS | `python tools/ddrs/ddrs.pyz` (артефакт из **atp3-ddrs-runner**, лежит в проекте прогона); `--env` → файл из `environment-configuration/` |
| Специфика проекта | Параметры из **инпутов пользователя** (§2) и из **скомпилированного плана** (§2.1.2 / §7); не зашивается в скиллы |

### 1.1 Поверхность агента: две команды

В **итоговом** пакете `ddrs-bulk-usage` для QA — **две** пользовательские команды (два скилла). Всё остальное — внутренняя логика или отдельные задачи вне этого пары.

| # | Скилл / slash | Назначение |
|---|----------------|------------|
| 1 | **`/ddrs-compose-bulk-workbook`** (`ddrs-compose-bulk-workbook`) | Пользователь вызывает **слэш-команду**; агент пишет input xlsx в sandbox, считает ER по согласованному рецепту, сам запускает **`validate`**. Python CLI `tools/compose` — только для агента, не для пользователя. |
| 2 | **`/ddrs-run-bulk-workbook`** (`ddrs-run-bulk-workbook`) | Слэш-команда: агент **validate** → dry-run → run `ddrs.pyz` + Seagull после подтверждения; разбор `.result.xlsx` |

**Сейчас в репозитории:** три скилла (`ddrs-build-workbook`, `ddrs-run-local`, `ddrs-adapt-template`). **Миграция:** объединить сборку в **`ddrs-compose-bulk-workbook`** (матрица + design/rate plan + §2); переименовать run → **`ddrs-run-bulk-workbook`** (поведение без изменений).  
`ddrs-adapt-template` — **не** третья «команда агента» по bulk workbook; остаётся отдельной задачей подстройки шаблонов OCS (тот же пакет, другой триггер).

### 1.2 Тексты скиллов: без имён проектов

В **`SKILL.md`, README пакета, триггерах и примерах команд** агента:

- **Нет** имён операторов, заказчиков, внутренних репозиториев (`Zain`, `zain-tests`, …).
- **Нет** зашитых стран, каталогов (`Saudi Arabia`, `Zain Rating Catalogue`, …) — только в **инпуте пользователя**, в **скомпилированном плане** (§2.1.2) или **этом дизайн-документе** как reference.
- Имена профилей ER в скиллах — **нейтральные** (`rate-plan-intl-voice-pulse-v1`, `matrix-er-copy`, …), не `zain-*`.
- Примеры путей: канон чтения `tests-ddrs/…`; **выходы compose** — `ddrs-bulk-usage/tests-ddrs/…` (§3.5).

Конкретика проекта **читается из репозитория тестов**, который открыл пользователь, и из файлов, которые он приложил.

> **Оговорка про `Rating catalog TC's.xlsx`:** в репозитории ATP3 этого файла **может не быть**. Он существовал как **ручной референс и источник вдохновения**: по нему человек набросал примеры кейсов (колонки, TC ID, сочетания B/DURATION/ER), которые затем попали в целевые workbook’и вроде `international-voice.xlsx` / `tests-ddrs/input/*.xlsx`. Агент **не обязан** искать этот каталог в проекте; профили `catalog-section` включаются только если пользователь **явно** указал свой QA-каталог или матрицу с ценами. См. §5.1 и §2.

**Вне скоупа первой реализации (но учтено в дизайне):**

- Обязательное наличие `Rating catalog TC's.xlsx` в тестовом репозитории.

- **Полная** автоматическая материализация `scenario.xml.tpl` и Seagull-шаблонов без OCS (**черновик** `family.json` и каталог сьютов — в скоупе compose/discovery; **адаптация** — `ddrs-adapt-template`).
- Пакет **seagull-diameter-scenarios** (авторинг одиночных сценариев из записи трафика) — см. §8; он не заменяет bulk DDRS.
- Legacy-раннер `bulk-runner.js` в `zain-tests` — источник знаний и референс-скриптов, целевой контур — **schema v2 + `ddrs.pyz`**.
- Обязательный **список кейсов**, **дизайн формулы ER** или скрипты `build-*.js` — см. §2.

---

## 2. Инпуты агента (контракт с пользователем)

Агент и скиллы опираются только на **согласованные входы**. Ниже — что уже есть в ATP3-репозитории, **что пользователь обычно приносит**, что **опционально**, что агент **дозапрашивает и предлагает**, и что **нельзя требовать**.

### 2.1 Что пользователь почти всегда даёт (ожидаемый дизайн)

| Инпут | Ожидание | Роль |
|-------|----------|------|
| **Workbook дизайна тарификации** в духе `Rate_plan_Configuration_*.xlsx` | **Да** — основной артефакт сборки кейсов | Листы Costcode, CrossReferrence, RatingElement, Costingrules и т.д.: **строки** (`B`, band, rate) и **ингредиенты** ER (не готовая колонка ER) |

Пользователь указывает **путь** (в репо, вложение, `tests-ddrs/design/…`). Агент **не** подменяет этот файл и **не** обязан искать его сам по всему диску без указания.

Строки workbook для DDRS агент **собирает из** этого дизайна (§2.3); готовый список кейсов от пользователя **не обязателен**.

### 2.1.2 Скомпилированный план (`ddrs-project.json`) — не инпут

Пользователь **не приносит** `ddrs-project.json` и **не обязан** его знать.

| Этап | Что происходит |
|------|----------------|
| Вход | Только design workbook (§2.1) + опции §2.4 |
| `discover-suites --rate-plan …` | Детерминированный **compile**: event types → `suites[]`, `design_filter`, `er_profiles`, пути xlsx, sandbox `family.json` |
| Артефакт для человека | `suites-draft.md` (таблица сьютов) |
| Артефакт для compose | `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json` |
| Promote (опционально) | Копия плана в `tests-ddrs/ddrs-project.json` после явного «promote» |

`compose-suite` читает **сначала** sandbox-план (если есть), иначе promote-файл. Без discover compose сообщает: запустите discover с rate plan.

### 2.1.1 Дизайн формулы ER — не обязателен

Отдельного файла «как считать ER» пользователь **может не приложить** (markdown, `ddrs-project.json`, описание в Confluence, …).

Тогда агент:

1. **Сначала** спрашивает, есть ли у команды описание формулы / профиль ER.
2. Если нет — **предлагает вариант** из **каталога рецептов пакета** (нейтральное имя, см. §6) с **превью ER** на 2–3 строках из переданного rate plan; параметры (`source_country`, divisor, …) — из конфига проекта или вопроса, не из текста скилла.
3. Ждёт **подтверждения** или правок (в т.ч. `scaling_units_divisor`, если не задан).
4. **Не** применяет расчёт ER «молча» без согласованного рецепта.

Если пользователь **всё же** закинул дизайн с формулой — агент следует ему (после проверки на полноту); дублирующий вопрос можно сократить.

### 2.2 Уже в тестовом репозитории (контракт DDRS, не «инпут на каждую сборку»)

Обычно уже лежат в репо проекта прогона; агент **читает**, не просит «принести с нуля» при каждой задаче:

| Артефакт | Назначение |
|----------|------------|
| `tools/ddrs/ddrs.pyz` | validate, template, run |
| `tests-ddrs/shared-ddrs/bulk/*` | семейства, `USAGE TYPE`, шаблоны Seagull |
| `tests-ddrs/shared-ddrs/ddrs-profile.json` | Session-Id, ECA timing (**не** ER) |
| `environment-configuration/…` | OCS/ECA (локально — hardcode-шаблон) |
| `tests-ddrs/input/*.xlsx` | готовые workbook’и (опционально — образец формата) |

### 2.3 Составление кейсов: по умолчанию делает агент

**Строки workbook агент составляет сам** из **rate plan** (§2.1), если пользователь не принёс готовую матрицу. Типичный сценарий (international voice и аналоги):

- costcode → префиксы `B`, band, charge rate из design workbook;
- зарегистрированные **`USAGE TYPE`** в `family.json`;
- после согласования рецепта ER (§2.1.1): `DURATION` (pulse), `TC ID`, расчёт **ER**.

Пользователь **не обязан** заранее отдать список кейсов. Ограничения scope — **опциональны** (§2.4).

Для записи xlsx нужны **подписчики** (TDM, defaults или вопрос) и **согласованный** способ ER (формула от пользователя или предложение агента).

### 2.4 Пользователь может дать дополнительно (все опциональны)

| Инпут | Когда полезен | Что делает агент |
|-------|---------------|------------------|
| **Дизайн / описание формулы ER** | Есть внутренний стандарт команды | Использовать как рецепт; при пробелах — точечные вопросы |
| **Готовая матрица / xlsx / CSV** со строками (часто уже с `EVENT COST ER`) | Импорт чужого плана | Ветка **`ddrs-compose-bulk-workbook`**: копирует матрицу, без генерации из rate plan |
| **Явный scope** (страны, префиксы, TC ID, …) | Сузить охват | Фильтрует генерацию из rate plan |
| **Задача в чате** (scope: страны, префиксы, …) | Уточнение без матрицы | Scope для §2.3 |
| **Подписчики** | Нет TDM/дефолтов | Запрос или TDM |
| **Готовый input workbook** | Дополнение | Не затирать output-колонки |
| **Seagull, env, книга для run** | Локальный прогон | § `ddrs-run-local` |

### 2.5 Спросить / предложить (агент инициатива)

- **Рецепт ER**, если после rate plan формула не задана (§2.1.1): предложить дефолт проекта + preview; не считать ER без «да».
- **Каталог сьютов** из rate plan (§5.3): черновик `suites` / список в чате — **до** выбора, для какого сьюта писать xlsx.
- **Scope кейсов**, если охват из rate plan широкий: согласовать план строк до записи xlsx.
- **`bulk-rating-filters.md`** (sandbox `design/`): **единственный** источник scope и выборки строк для агента (rate plan + MD; без отдельной QA-матрицы). Два слоя: [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md); пример: [bulk-rating-filters.example.md](bulk-rating-filters.example.md). Слой 2: `sampling_preset`, patterns, `max_rows` (runner cap). Compose/preview: `sampling_presets.py`, `row_filter.py`. Скилл **`ddrs-bulk-rating-scope`**.
- Значения **`EVENT COST ER`**, если расчёт невозможен даже после согласования рецепта.
- **`scaling_units_divisor`** (или binding), если не входят в rate plan и не в дизайн формулы.
- **Версия / путь** design workbook, если в репо несколько delivery.
- **Свой QA-каталог** (xlsx с колонкой цены) — только если пользователь **сам** завёл файл и указал путь (не legacy `Rating catalog TC's.xlsx` по умолчанию).
- **Подтверждение плана** строк перед записью xlsx (как в текущих скиллах).
- **Подтверждение** реального прогона на OCS.

Агент **не выдумывает** ER: либо источник из таблиц ниже, либо ответ пользователя.

### 2.6 Нельзя требовать (только референс или опция)

| Что | Почему |
|-----|--------|
| **`build-int-voice-input.js`**, `build-fre-numbers-input.js`, `build-data-input.js` и любые **`build-*.js`** | Локальные хелперы legacy `zain-tests`; в **ATP3-репо** (например `zain-tests-arco`) их **нет**; не часть `ddrs.pyz` и не контракт тестов |
| Запуск **`node build-…`** как обязательный шаг агента | Зависимость от Node/SheetJS и чужого кода в репо кейсов |
| **`Rating catalog TC's.xlsx`** | Референс вдохновения; в репо прогона может отсутствовать (§5.1) |
| **`ddrs-project.json` до первого discover** | Не требуется; файл появляется как **выход discover** (§2.1.2); promote в `tests-ddrs/` опционален |
| **`ER-FROM-DESIGN-WORKBOOK.md`** | Human doc; полезен, но не обязателен — достаточно rate plan + параметры от пользователя |
| **Скрипт расчёта ER от пользователя** | Не **требуем**. Если пользователь **сам предлагает** вспомогательный скрипт/утилиту: агент может **однократно** вызвать после явного согласия и с оговоркой, что это **не** переносится в стандарт пакета; предпочтительно перенести логику в **общий модуль пакета** (Python + тесты) |

**Скрипты legacy** используются при **разработке агента** как **golden / спецификация** (ожидаемые ER), но **не** как runtime-зависимость для QA в ATP3-репо.

### 2.7 Откуда берутся **строки** кейсов

```text
A) Пользователь дал готовую матрицу / input xlsx со строками?
   → да: использовать её (`ddrs-compose-bulk-workbook`, ветка matrix)

B) Иначе: **suite discovery** (§5.3) при неясном scope → выбор сьюта → строки по rate plan + `family.json` + scope (§2.4)

C) Показать план строк → подтверждение → запись xlsx
```

### 2.8 Откуда берётся ER (без обязательного скрипта)

```text
1) Готовая матрица с колонкой EVENT COST ER?
   → копировать (matrix-only)

2) Пользователь дал дизайн формулы ER?
   → считать по нему в модуле пакета (после проверки полноты)

3) Есть только rate plan (§2.1), формулы нет?
   → спросить; предложить рецепт (§2.1.1, §6); после подтверждения — считать

4) Пользовательский QA-xlsx + catalog-section?
   → копировать цену в ER

5) Пользовательский скрипт расчёта?
   → опционально, с подтверждением

6) Иначе: не выдумывать; ER по строкам или параметры от пользователя
```

Seagull и шаблоны bulk **не** задают формулу и источник ER (расчёт — §6; прогон — §8).

### 2.9 Сводка

| Класс | Примеры |
|-------|---------|
| **Ожидает от пользователя** | design workbook как `Rate_plan_Configuration` (+ путь) |
| **Опционально от пользователя** | дизайн формулы ER, матрица, scope, подписчики, скрипт-хелпер |
| **Делает агент** | **suite discovery** из design (§5.3); строки из rate plan; **предлагает** family blueprint и рецепт ER, если формулы нет |
| **Контракт прогона** | `ddrs.pyz`, `shared-ddrs/bulk`, env |
| **Референс (не требовать)** | `Rating catalog TC's.xlsx`, `build-*.js`, human docs в legacy |

---

## 3. Текущее состояние (что уже есть)

### 3.1 APM-пакет `ddrs-bulk-usage`

| Скилл | Назначение | Пробел относительно цели |
|-------|------------|---------------------------|
| `ddrs-build-workbook` | Матрица + подписчики | Слияние в **`ddrs-compose-bulk-workbook`**; ER только из матрицы |
| `ddrs-run-local` | validate → dry-run → run | Переименование в **`ddrs-run-bulk-workbook`** |
| `ddrs-adapt-template` | Подгонка bulk-шаблонов под OCS | Вне двух команд §1.1 |

Зависимость: `tdm-test-data-assistant` (подписчики из TDM) — опционально для сценария «данные из TDM».

### 3.2 ATP3 DDRS Runner (`ddrs.pyz`)

- Контракт workbook: **schema v2**, 20 колонок; `python ddrs.pyz xlsx-template`, `validate`, `run`.
- Обязательные входные колонки включают `EVENT COST ER` (число); пустой ER → ошибка валидации / `FAILED` при сравнении.
- После прогона: **`.result.xlsx`** с `EVENT COST AR`, `TC STATUS` (`PASSED` если AR = ER), Allure по строкам.
- Документация: `atp3-ddrs-runner/README.md`, `docs/bulk-pipeline.md`.

### 3.3 Референс-проект `zain-tests-arco`

Типовая раскладка для локального bulk:

```
tools/ddrs/ddrs.pyz
environment-configuration/environment-configuration-template-hardcode.json
tests-ddrs/shared-ddrs/ddrs-profile.json
tests-ddrs/shared-ddrs/bulk/<family>/{family.json, scenario.xml.tpl, conf.client.xml.tpl}
tests-ddrs/input/<book>.xlsx
tests-ddrs/ddrs-local.json          # путь к seagull.exe, gitignore
tests-ddrs/run-bulk-usage.bat
```

### 3.5 Agent workspace (sandbox, не канон)

Все **сгенерированные** артефакты compose/discovery/adapt (черновики) пишутся в **корень агента** `ddrs-bulk-usage/` (имя пакета), зеркалирующий `tests-ddrs/`, чтобы не затирать боевые тесты. **Не** кладём в общий `output/` QA Workplace — только `ddrs-bulk-usage/temp/` для scratch (gitignore рекомендуется).

```text
<repo-root>/
  tests-ddrs/                              # канон (git, CI); агент читает, не пишет без promote
  ddrs-bulk-usage/
    handoff.md                             # что создано, validate/run, таблица promote
    compose-manifest.json                  # suite, design_tag, пути (опц.)
    temp/                                  # scratch сессии
    tests-ddrs/                            # зеркало §3.3
      design/
      input/                               # по одному xlsx на suite (см. §5.3 discover → compose-suites)
      shared-ddrs/
```

| Действие | Путь |
|----------|------|
| Чтение `family.json`, эталонных input, profile | `tests-ddrs/` |
| Запись workbook, draft config, proposal, diff, tpl | `ddrs-bulk-usage/tests-ddrs/` |
| Запись в канон | только после явного **promote** пользователем |
| `ddrs-local.json`, `run-bulk-usage.bat` | не копировать в sandbox; run читает канон или env |

Раннер резолвит `shared-ddrs` от каталога workbook вверх → workbook только в `…/tests-ddrs/input/`.

**Promote (MVP, вручную):** прочитать `handoff.md` → `validate` на sandbox → скопировать выбранные `input/`, `design/`, дельты `shared-ddrs/bulk/` в `tests-ddrs/`.

CLI пакета: `--workspace-root ddrs-bulk-usage/tests-ddrs` (default), `--canonical-root tests-ddrs`.

```mermaid
flowchart LR
  Canon[tests-ddrs read]
  WS[ddrs-bulk-usage/tests-ddrs write]
  Compose[compose tools]
  Canon --> Compose
  Compose --> WS
  WS --> Validate[ddrs.pyz validate]
  WS --> Promote[user promote to canon]
```

### 3.4 Legacy bulk (`zain-tests/Seagull/diameter-env/bulk-usage`)

Ручная и полуавтоматическая сборка кейсов; **эталон логики ER** для Zain. **Не входит** в обязательные инпуты ATP3 (§2.6).

| Артефакт | Роль |
|----------|------|
| `input/international-voice.xlsx` | **Целевой вид** строк для ATP3: ER заполнен, AR/STATUS/TC STATUS пусты до прогона |
| `Rating catalog TC's.xlsx` | **Только legacy-референс** (часто отсутствует в ATP3-репо): ручная «матрица вдохновения» |
| `Rate_plan_Configuration_V5.6.xlsx` | Образец **ожидаемого** design workbook (§2.1); формула ER — §2.1.1, §6 |
| `build-int-voice-input.js`, `build-fre-numbers-input.js`, `build-data-input.js` | **Reference only:** локальные генераторы; golden для разработки агента; **не** запускать по умолчанию |
| `bulk-runner.js` + `run-bulk-usage.bat` | Старый раннер (Node); не целевой контур ATP3 |

Человеческий дизайн-документ: `ER-FROM-DESIGN-WORKBOOK.md` (опциональный референс; алгоритм переносится в пакет агента).

---

## 4. Жизненный цикл workbook

```mermaid
flowchart LR
  subgraph inputs [Входы агента]
    Design["Дизайн xlsx\n(rate plan; опц. QA-каталог)"]
    Matrix["Опц.: матрица /\nscope от пользователя"]
    Sub["Подписчики\n(MSISDN, IMSI, account)"]
    ProjCfg["скомпилированный план\nпосле discover"]
  end
  subgraph build [Сборка]
    Template["ddrs.pyz xlsx-template"]
    Fill["Заполнение входных колонок +\nEVENT COST ER"]
    Val["ddrs.pyz validate"]
  end
  subgraph run [Прогон — уже в раннере]
    Dry["run --dry-run"]
    Real["run + Seagull + ECA"]
    Res[".result.xlsx\nAR, TC STATUS"]
  end
  Design --> Fill
  Matrix --> Fill
  Sub --> Fill
  ProjCfg --> Fill
  Template --> Fill
  Fill --> Val
  Val --> Dry
  Dry --> Real
  Real --> Res
```

### 4.1 Колонки (schema v2, целевой контур)

**До прогона агент заполняет (минимум):**

`TC ID`, `CALLING NUMBER`, `ACCOUNT NUMBER`, `USAGE TYPE`, `EVENT COST ER`, `B`, `IMSI`, `RG`, `DURATION` (+ опционально `ID`, `EVENT TYPE`, `DIRECTION`, `A`).

**До прогона остаются пустыми** (раннер дописывает):

`STATUS`, `ERROR DESC`, `SESSION ID`, `BUCKET`, `EVENT COST AR`, `EVENT COST AR (ND)`, `TC STATUS`.

Пример целевого файла: `zain-tests/.../input/international-voice.xlsx` (и копия в `zain-tests-arco/tests-ddrs/input/international-voice.xlsx`).

**Правила записи:** идентификаторы как **текст** (ведущие нули); `EVENT COST ER` — десятичное число в валюте листа (SAR), не «0»-заглушка без согласования.

#### 4.1.1 `EVENT TYPE` и `USAGE TYPE` (две колонки, без переименования)

В ориентировочном output (reference workbook’и, schema v2 template) **обе** колонки присутствуют. Колонки **не переименовываем**; меняется только **кто и что в них пишет** в compose.

| Колонка | Для раннера | Кто заполняет в compose | Смысл |
|---------|-------------|-------------------------|--------|
| **`USAGE TYPE`** | **Обязательна** — выбор `family.json` variant / шаблон Seagull | Агент по маппингу сьюта (`bulk.usage_types`) | Проектно-настраиваемые **синонимы** variant (могут совпадать с Event type, но не обязаны: intl voice, Voice MT, …) |
| **`EVENT TYPE`** | **Опциональна** — раннер **не читает**, значение сохраняется в result | Агент из **общего каталога** Event types (напр. `EventTypeDefinition_*.xlsx`, лист `C_EventType` → *Event type name*) | Каноническая **продуктовая** классификация; трассируемость к дизайну/OCS |

**Связь:** один Event type может маппиться на один или несколько сьютов/variants; в строке **`EVENT TYPE`** = имя из каталога, **`USAGE TYPE`** = значение, зарегистрированное в `family.json` для этой строки. Allure **именует** кейс по **`TC ID`**, не по Event type; `usage_type` попадает в **parameters** отчёта (см. `atp3-ddrs-runner` `ddrs_bulk._case`).

Набор Event types предполагается **общим между проектами**; маппинг Event type → `USAGE TYPE` / family — **в `suites[]` / `ddrs-project.json` проекта**.

### 4.2 После прогона (уже реализовано в `ddrs.pyz`)

1. Seagull создаёт usage по шаблону семейства (`USAGE TYPE` → variant в `family.json`).
2. Ожидание рейтинга → запрос ECA по аккаунту/дню.
3. В строку пишутся AR, bucket, `TC STATUS` (сравнение AR с ER как scaled integer).

Агент при run-local только **объясняет** результат; пересчёт ER не делает.

---

## 5. Источники строк и EVENT COST ER

| Источник кейсов | Откуда ER | В ATP3-репо | Реализация сегодня (legacy) |
|-----------------|-----------|-------------|----------------------------|
| QA-матрица / CSV / свой xlsx | Колонка `EVENT COST ER` | **Да** — если пользователь **принёс** матрицу | `ddrs-build-workbook` |
| Составление из rate plan | Расчёт ER | **Да** — **дефолт** целевого агента | Модуль пакета; строки не от пользователя |
| `Rate_plan_Configuration_*.xlsx` | Строки + ингредиенты ER; расчёт по согласованной формуле | **Да** — **ожидаемый** инпут (§2.1) | Модуль пакета; golden legacy JS только при разработке |
| Готовый input workbook (пример ATP3) | Уже заполненный ER | **Да** — эталон формы строк | `international-voice.xlsx`, `zain-tests-arco/tests-ddrs/input/*` |
| Ручной ввод | Пользователь | **Да** | `ddrs-build-workbook` |
| `Rating catalog TC's.xlsx` | Секции каталога, **L (Price)** → ER | **Нет** — файл может отсутствовать | Только legacy reference; см. §2.6 |

### 5.1 Роль `Rating catalog TC's.xlsx`

- **Не входит** в контракт тестового репозитория ATP3 и **не** является обязательным входом агента.
- Показывает, **как человек структурировал** кейсы до переноса в schema v2: имена TC, разбиение по секциям (Fre Numbers Voice/Data/SMS), какие колонки дублировать в bulk input.
- Если у проекта **нет** такого файла, строки **собирает агент** из rate plan (§2.1–§2.3); матрица от пользователя — опциональна.
- Профиль `catalog-section` в `ddrs-project.json` имеет смысл только когда команда **сама** положила аналог каталога (не обязательно с тем же именем) и прописала путь в конфиге.

**Целевое поведение агента:** по умолчанию **генерация строк** из rate plan + `family.json`; legacy `Rating catalog TC's.xlsx` — не дефолтный путь. Опциональный `ddrs-project.json` — §7 (PROPOSED).

### 5.2 Один rate plan — много workbook’ов: поймёт ли агент «набор кейсов»?

**Краткий ответ:** из **одного** файла дизайна тарификации (rate plan) агент **не выведет автоматически**, что нужно **несколько** готовых файлов вроде `international-voice.xlsx`, `roaming-voice.xlsx`, `sms-usages.xlsx`, `data-usage.xlsx`. Rate plan описывает **тарифы и справочники** (costcode, bands, rates, costing rules), а не **каталог тестовых наборов** (suite) и не привязку «какой xlsx за что отвечает».

**Что rate plan даёт:** кандидатов на строки (префиксы, band, rate, pulse…) **внутри выбранного типа usage** после применения **рецепта ER** и фильтров.

**Что rate plan не задаёт:**

- сколько **отдельных** workbook’ов писать в workspace `ddrs-bulk-usage/tests-ddrs/input/`;
- что в строках должно быть **`USAGE TYPE = Roaming Voice`** vs **`International Voice`** vs **`SMS`** (разные семейства bulk, разный CCR, разные колонки `DURATION`/`B`);
- охват регрессии («все страны» vs «smoke 10 префиксов»).

**Откуда берётся разбиение на несколько файлов (как у заказчика с international / roaming / sms):**

| Источник | Роль |
|----------|------|
| **`tests-ddrs/shared-ddrs/bulk/*/family.json`** | Какие **`USAGE TYPE`** вообще **можно** прогнать; одна книга обычно **однородна** по типу (иначе разные шаблоны Seagull и правила строк). |
| **Запрос пользователя** | «Собери international voice», «ещё roaming», «sms» — один compose-вызов → **один** output xlsx. |
| **`suites` в `ddrs-project.json` (PROPOSED)** | Явный каталог: имя файла → `usage_type` + `er_profile` + правила строк из rate plan. |
| **Готовые примеры в `tests-ddrs/input/*.xlsx`** | Эталон **имени и охвата** для команды, не обязательный auto-import. |

Пример **reference-репозитория** (не для текстов скиллов): несколько input-книг под разные семейства — `international-voice`, `roaming-voice`, `sms-usages`, `data-usage`, `fre-numbers-voice` — каждая со своим доминирующим `USAGE TYPE` и своей логикой ER.

**Поведение агента (compose):**

1. Если пользователь **не уточнил** suite — **не** генерировать пачку всех xlsx «наугад»; сначала **suite discovery** (§5.3): черновик сьютов из design → согласование → затем compose **одного** выбранного сьюта (или цикл по утверждённому списку).
2. На **один** вызов compose — **один** workbook (как в текущем `ddrs-build-workbook`: one workbook = one Allure suite).
3. Полный набор international + roaming + … = **несколько** вызовов compose или явный **каталог `suites`** в `ddrs-project.json` (§7) с циклом по suite (реализация позже).
4. Для каждого suite свой **рецепт ER** (§2.1.1): international из rate plan ≠ roaming (другой banding/location) ≠ sms (часто ER из матрицы/фикс) ≠ data (octets, RG).

**Вывод для дизайна:** rate plan — **общий инпут**; «какой набор тестовых кейсов в итоге» = **пересечение** утверждённых **сьютов** (§5.3) + **готовых или планируемых** `family.json` + рецепт строк/ER **на один доминирующий `USAGE TYPE` за вызов compose**. Агент **может** предложить мозаику сьютов из design (как вручную делали QA по Cyta-правилам / листам QA-каталога); **без подтверждения** и без runnable family **не** пишет серию xlsx.

### 5.3 Suite discovery → family blueprint → compose

Цепочка, которой агент **замещает** ручное «выделение сьютов из дизайна» перед сборкой `Rating catalog TC's.xlsx` / нескольких `*-usage.xlsx` в legacy.

```text
Rate plan (+ опц. QA-матрица / правила в духе rating-spec)
        │
        ▼
  [1] Suite discovery — черновик каталога сьютов
        │
        ▼
  [2] Family blueprint — kind, mt, usage_type, tpl checklist
        │
        ├── family уже в repo ──► [4] Compose workbook
        │
        └── greenfield / новый сьют ──► [3] ddrs-adapt-template (OCS)
                                              │
                                              ▼
                                        [4] Compose workbook
```

#### 5.3.1 Что такое «сьют» в этом пакете

**Сьют** — не колонка в rate plan и **не** обязательно лист в QA-каталоге. Это **логический набор bulk-кейсов** с общими правилами:

| Измерение | Сигналы в design / QA-каталоге | Влияние на bulk |
|-----------|--------------------------------|-----------------|
| **Transport kind** | Event type / Rate plan (*Voice*, *Data*, *SMS*…) | `family.kind` (`voice` \| `data` \| `sms`), CCR sequence |
| **Контекст** | Charge Segment (*Non Roaming* / *Roaming*), banding, Cost band (`Home->…`) | national / international / roaming; location AVP |
| **Направление** | Event class `MO Usage` / `MT Usage` | `mt: false` vs **`Voice MT`** (`mt: true`, правило `B`) |
| **Имя Rate plan** (как в Cyta IF-таблицах) | *Postpaid Roaming Voice Charges* vs *Voice Charges* | разные сьюты при одном Event type |

В QA-матрицах (reference: `Rating catalog TC's.xlsx`) сьюты часто **совпадают с именем листа** (`International Voice`, `Roaming Data`, …) или **секцией** (`Data`, `Fre Numbers Voice`). В **rate plan** того же имени нет — агент **собирает** сьют из комбинации полей выше.

Колонка **`Event type`** в каталоге (`Voice`, `SMS`, `DATA`) — **ярлык строки**, аналог Cyta `Event_type`; **не** равна `USAGE TYPE` в bulk. Маппинг **(kind, контекст, direction) → `USAGE TYPE`** — часть записи сьюта (как legacy `build-*.js` задавал одну константу на весь output-файл).

#### 5.3.2 Suite discovery (агент)

**Вход:** `Rate_plan_Configuration_*` (§2.1); опционально — пользовательский QA-xlsx, rating-spec (IF Rate Plan → file), явный scope.

**Выход (артефакт):** `ddrs-bulk-usage/tests-ddrs/design/suites-draft.md` или блок **`suites`** в draft `ddrs-project.json` (§7) до promote.

Для каждого кандидата сьюта агент фиксирует:

| Поле | Смысл |
|------|--------|
| `id` | Стабильный ключ (`voice-intl-mo`, `data-roaming`, …) |
| `design_filter` | Фильтр по листам rate plan: rate plan names, charge segment, event class, banding model, cost groups… |
| `bulk.usage_types` | Одна или несколько строк **`USAGE TYPE`** (синонимы для одного variant) |
| `bulk.kind`, `bulk.mt` | Черновик для `family.json` |
| `er_profile` | Ссылка на `er_profiles` (§7) |
| `workbook.output` | Имя файла в workspace `…/input/` (после promote — `tests-ddrs/input/`) |
| `bulk_scope` | `in_bulk` \| `out_of_bulk` (B2B, fixed offline, «Other» без tpl — пометка, не молча игнорировать) |

**Эвристики (ориентир, не догма):**

1. Кластеризация по **уникальным** сочетаниям (kind × roaming flag × MO/MT) среди **активных** RatingElement.
2. Слияние с **существующими** `variants.*.usage_types` в `shared-ddrs/bulk/*/family.json`, если репо уже есть.
3. Сравнение с **листами** QA-каталога, если пользователь приложил матрицу — предложить эквивалент «International Voice» ↔ такой-то filter.
4. **Не** создавать сьют без хотя бы одного осмысленного критерия строк (band, rate plan, section).

**Гейт:** список сьютов показывается пользователю; compose **одного** xlsx — только после выбора сьюта **или** явного «да, все из списка» (тогда цикл, не один файл).

#### 5.3.3 Family blueprint и greenfield

**Family blueprint** — план папки `tests-ddrs/shared-ddrs/bulk/<family>/`, **не** замена `ddrs-adapt-template`:

| Элемент blueprint | Источник | Кто материализует |
|-------------------|----------|-------------------|
| `family.json`: `kind`, `mt`, `variants`, `usage_types` | Сьют §5.3.2 | Агент **черновик**; пользователь правит |
| `variants.*.values` (location, MCC_MNC, …) | OCS / справочники / reference-fixture | **`ddrs-adapt-template`**, ручная правка |
| `scenario.xml.tpl`, `dictionary.xml` | Запись трафика, эталон runner | adapt, не из rate plan |
| Уникальность `usage_types` across variants | Контракт `ddrs.pyz validate` | Агент проверяет конфликты при draft |

**Если `shared-ddrs/bulk/` пуст или нет variant под сьют:**

1. Агент **не** вызывает `validate`/`run` с выдуманным `USAGE TYPE`.
2. Выдаёт blueprint + чеклист «что нужно снять с OCS»; предлагает **`ddrs-adapt-template`** или копию эталона из `atp3-ddrs-runner/tests/fixtures/bulk/`.
3. **Compose** для этого сьюта — **после** появления runnable family (или в режиме «только xlsx для ревью» с предупреждением, что `validate` упадёт).

**Существующий репо (brownfield):** discovery **сначала** читает все `family.json`; новые сьюты помечает `family_status: existing | extend | missing`.

#### 5.3.4 Compose (привязка к сьюту)

Один вызов **`ddrs-compose-bulk-workbook`**:

1. Берёт **один** утверждённый `suite.id`.
2. Применает `design_filter` к rate plan → список строк (§2.3).
3. Подставляет согласованный **`USAGE TYPE`** / ER profile сьюта.
4. Если есть прежний input — **diff-report** и выбор `compose_mode` (§5.4); duplicate guard по `row_identity`.
5. `xlsx-template` → fill → **`validate`** (требует matching family).

Полный регресс по design = **N сьютов** → **N workbook’ов** (или меньше, если несколько сьютов сознательно объединены — **исключение**, нужно общее семейство tpl).

#### 5.3.5 Связь с legacy и Cyta

| Источник | Что переносим в агента |
|----------|-------------------------|
| Cyta PDF (IF Rate Plan → `Event_type` + file) | Шаблон **правил suite discovery**, параметры из **проектного** конфига |
| `Rating catalog TC's.xlsx` | Эталон **границ** сьютов (листы/секции), **не** обязательный файл |
| `build-*.js` | Один output = один `USAGE TYPE` + filter; golden при разработке, не runtime |

### 5.4 Design delta, идентичность строк, версии workbook (MVP → позже)

Compose и run **разделены** (§9.4). Обновление **rate plan** при уже существующем input — отдельная политика **внутри compose**, не прогон.

#### 5.4.1 Зачем два слоя: версия файла и дельта кейсов

| Слой | Назначение |
|------|------------|
| **Версионирование артефакта** | Трассируемость delivery: какой design → какой xlsx в git (`design_tag`, имя файла, история). |
| **Дельта кейсов (diff-report)** | Ответ «что изменилось в строках», без слепой пересборки и без дублей в **новом** плане. |

Версии **не заменяют** diff; diff **не заменяет** git. Вместе: `design_tag` в конфиге + отчёт перед записью.

#### 5.4.2 Идентичность строк (`row_identity`)

Стабильный ключ сравнения **задаётся в сьюте**, не «на глаз» моделью:

| Значение `row_identity` | Когда |
|-------------------------|--------|
| `tc_id` | **По умолчанию MVP** — `TC ID` детерминированно генерируется или приходит из матрицы. |
| `b` | Один тест на prefix в сьюте; TC ID может меняться. |
| `b_and_duration` | Редко; только если явно в конфиге сьюта. |

Сравниваются **входные** поля строки по согласованному набору (минимум: `EVENT COST ER`, `B`, `DURATION`, `RG`; при необходимости `USAGE TYPE`). Output-колонки (`STATUS`, `EVENT COST AR`, …) **не** участвуют в merge. Файл **`.result.xlsx`** не является эталоном для diff плана (§2.4).

Перед fill: **duplicate guard** — в **новом** плане все `row_identity` уникальны; иначе останов с перечислением конфликтов.

#### 5.4.3 MVP дельты (первая реализация compose из rate plan)

Триггер: по `suite.workbook.output` **уже есть** input **или** пользователь сказал «обнови по новому design».

1. Построить **новый план** строк (как в §5.3.4).
2. Прочитать **существующий** input по тому же пути (если нет — full generate, без diff).
3. Выдать **diff-report** (markdown / таблица в чате):

   - `added` — ключ есть только в новом плане  
   - `removed` — ключ только в старом input  
   - `changed` — тот же ключ, иначе сравниваемые поля (часто ER)  
   - `unchanged` — можно не трогать при выбранном merge (v2)

4. Спросить **`compose_mode`** (см. ниже); **без ответа не писать** файл.

**Вне MVP (v2+):** автоматический partial `merge_changed_and_added`; fuzzy match ключей; diff с `.result.xlsx`; дедуп **между** разными сьютами.

Реализация diff — **детерминированный модуль пакета** (openpyxl + тот же extract, что и generate), не эвристика LLM.

#### 5.4.4 Режимы записи (`compose_mode`)

| Режим | Поведение |
|--------|-----------|
| `full_replace` | Новый input: template → fill **всех** строк плана; output-колонки **пустые** (старый result не переносить). |
| `new_file` | Запись в `workbook.output_alt` или путь с суффиксом `design_tag`; старый input **не** менять. |
| `cancel` | Только отчёт; пользователь правит scope / design. |
| `merge_changed_and_added` | **v2** — обновить `changed`, добавить `added`, снять `removed` по явному «да»; не default. |

При **нескольких** delivery rate plan в репо агент спрашивает путь / `design_tag` (§2.5).

**Каноническое имя vs версия:** команда может держать один `international-voice.xlsx` (`full_replace` + git) **или** пару `…-V5.6.xlsx` / `…-V5.7.xlsx` (`new_file`). Оба варианта допустимы; в `suites[].workbook` фиксируется политика (`output` + опционально `output_alt_pattern`).

#### 5.4.5 Batch «все сьюты» при обновлении design

Как §5.2: **не** один смешанный xlsx, а **цикл** по утверждённому `suites[]` — на каждый сьют свой diff-report и свой `compose_mode` (можно один ответ пользователя «для всех: new_file»).

#### 5.4.6 Ветка `matrix-er-copy`

Дельта к rate plan **не применяется**; дубликаты — ответственность матрицы. При импорте xlsx агент может предупредить о дублях `TC ID` в источнике.

#### 5.4.7 Brownfield: сценарий уже есть

| Ситуация | Compose |
|----------|---------|
| Input актуален, design не менялся | Compose **не обязателен**; run — отдельная команда. |
| Design обновился | §5.4.3 → `compose_mode` → fill → `validate` при `family_status: existing\|extend`. |
| Новые `usage_types` в discovery | Сначала **adapt** / extend family; иначе xlsx only for review. |
| Ручные правки в input | При `full_replace` **теряются** — предупредить; при `new_file` старый файл с правками сохраняется. |

---

## 6. Пример рецепта ER: international voice из rate plan (reference)

> Для **разработки и golden-тестов**; в **скиллах** не копировать названия оператора/страны — только нейтральный тип профиля `rate-plan-intl-voice-pulse-v1` и параметры из §7 / ответа пользователя.

Документированный алгоритм (human doc у автора кейсов; golden — legacy `build-int-voice-input.js`, **не runtime**):

1. **Costcode:** префикс `B` → cost group (Non-Roaming).
2. **CrossReferrence:** `SOURCE = Saudi Arabia` → `Home-><Country>` band.
3. **RatingElement:** band + `MO Usage` + `Voice Charges` + активная строка → **Charge rate** (SAR, не делить на 1e8).
4. **Costingrules:** правило pulse (например `Voice International - Pulse 60`) → scale unit size (60).
5. **Вне workbook:** `SCALING_UNITS_DIVISOR` из `inputbinding` (Voice) = **30** (проектная константа в скрипте).

**Формула (для DURATION = один pulse, round up):**

```text
factor = Scale_units_size / SCALING_UNITS_DIVISOR   # пример: 60/30 = 2
ER     = charge_rate * factor                       # при фиксированном 60 с и одном pulse

# Обобщение с длительностью (из ER-FROM-DESIGN-WORKBOOK.md):
ER     = ceil(DURATION / pulse_seconds) * charge_rate * factor
```

**Важные оговорки для дизайна агента:**

- Workbook дизайна — **intent**; при расхождении с загруженным каталогом в OCS побеждает каталог (в human doc — ссылка на `ER-FROM-RATING-CATALOG.md`, файл в репозитории может отсутствовать).
- `B` в bulk — **costcode prefix** (например `92300`), не полный E.164.
- Roaming twins (`PAKISTAN` uppercase) отфильтровываются по `Banding model`.

### 6.1 Ответ на вопрос: выделять ли формулу или брать инпутом проекта?

**Рекомендация (слои):**

| Уровень | Содержание |
|---------|------------|
| **Профили ER** (`er_profiles` в проектном конфиге) | Нейтральные id: `rate-plan-intl-voice-pulse-v1`, `catalog-price-column`, `matrix-er-copy`, … |
| **Дефолт** | `matrix-er-copy` — ER только из матрицы (ветка compose) |
| **Параметры профиля** | Пути к xlsx, листы/колонки, фильтры, pulse, divisor — **значения проекта**, не в SKILL.md |
| **Агент UI** | §2.1.1: предложить рецепт из каталога пакета + превью; divisor — **спросить**, если не в дизайне формулы |

**Не выводить** одну универсальную формулу из одного reference-примера (§6): в legacy для data/SMS/free-numbers ER **копировался** из ручного QA-каталога (файла в ATP3 может не быть); для domestic/international — отдельные рецепты (rate plan, pulse, divisor).

**Имплементационный ориентир:** реализовать расчёт в **детерминированном модуле пакета** (openpyxl, golden rows сверять с legacy JS при разработке); LLM выбирает профиль, собирает **инпуты пользователя** (§2), не вызывает обязательно `node build-*.js`.

---

## 7. Скомпилированный план compose (`ddrs-project.json`)

> **Не пользовательский инпут.** Формат — машинное представление результата **suite discovery** (§2.1.2, §5.3). Пользователь согласует **`suites-draft.md`**, не обязан редактировать JSON.

**Первичное появление:** `discover-suites --rate-plan …` → `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json`.

**Promote (опционально):** `tests-ddrs/ddrs-project.json` — только после явного решения команды; до promote compose по умолчанию использует sandbox-план.

Если файла нет ни в sandbox, ни в проекте — параметры не «теряются»: агент запускает discover из **§2.1** rate plan.

Поля `workspace_root` / `canonical_root` (опц.): явные корни §3.5; иначе дефолты CLI.

```json
{
  "version": 1,
  "workbook": {
    "default_sheet": "Usages",
    "subscriber_defaults": {
      "calling_number": null,
      "imsi": null,
      "account_number": null
    }
  },
  "design_sources": {
    "rate_plan_workbook": "ddrs-bulk-usage/tests-ddrs/design/sources/Rate_plan_Configuration_V5.6.xlsx",
    "design_tag": "V5.6"
  },
  "suites": [
    {
      "id": "voice-intl-mo",
      "row_identity": "tc_id",
      "design_filter": {
        "charge_segment_contains": "Non Roaming",
        "event_class": "MO Usage",
        "rate_plan_names": ["Voice Charges"]
      },
      "bulk": {
        "kind": "voice",
        "mt": false,
        "usage_types": ["International Voice"],
        "family_status": "existing"
      },
      "er_profile": "international_voice",
      "workbook": {
        "output": "ddrs-bulk-usage/tests-ddrs/input/international-voice.xlsx",
        "on_update_default": "full_replace"
      }
    }
  ],
  "er_profiles": {
    "international_voice": {
      "type": "rate-plan-intl-voice-pulse-v1",
      "rate_plan_workbook": "$design_sources.rate_plan_workbook",
      "source_country": "<home market from project>",
      "banding_model": "<from rate plan design>",
      "event_class": "MO Usage",
      "rate_plan": "Voice Charges",
      "rating_catalogue": "<catalogue name in design>",
      "costing_rule_match": "Voice International - Pulse",
      "scaling_units_divisor": 30,
      "divisor_source": "static",
      "usage_type": "International Voice",
      "duration_default_seconds": 60,
      "groups": ["<cost groups or empty = all active>"]
    }
  },
  "local_run": {
    "env_file": "environment-configuration/environment-configuration-template-hardcode.json",
    "seagull_config": "tests-ddrs/ddrs-local.json",
    "dry_run_required": true
  }
}
```

**Опционально** (только если команда завела свой QA-каталог, а не legacy `Rating catalog TC's.xlsx`):

```json
"design_sources": {
  "rate_plan_workbook": "tests-ddrs/design/Rate_plan_Configuration_V5.6.xlsx",
  "qa_catalog_workbook": "tests-ddrs/design/my-qa-case-matrix.xlsx"
},
"er_profiles": {
  "fre_numbers_voice": {
    "type": "catalog-section",
    "catalog": "$design_sources.qa_catalog_workbook",
    "section_header": "Fre Numbers Voice",
    "price_column": "L",
    "usage_type": "Voice"
  }
}
```

**`suites[]` (§5.3):** утверждённый каталог после suite discovery; compose читает **один** `suite.id` за вызов (batch = цикл). Поле `bulk.family_status`: `existing` | `extend` | `missing` — сигнал для adapt перед `validate`. Поля **`row_identity`** (§5.4.2) и **`workbook.on_update_default`** подсказывают дельту; пользователь всё равно подтверждает `compose_mode`, если не задан явно в запросе.

**Принципы:**

- Скиллы **читают** конфиг; если файла нет — поведение как в текущих SKILL.md (дефолты ATP); без `suites` — discovery в чате + вопрос пользователю.
- **`design_sources.rating_catalog` / legacy-имя `Rating catalog TC's.xlsx` не предполагаются** по умолчанию.
- Секреты только в env-файле EnvGene, не в `ddrs-project.json`.
- `divisor_source`: `static` | `file:sql/rating_data/inputbinding.txt` | `ask` — для проектов без задокументированного binding.

---

## 8. Seagull: скиллы и связь с bulk-тестами

### 8.1 Два разных контура

| Контур | Пакет | Запуск Seagull | Влияние на bulk workbook |
|--------|-------|----------------|---------------------------|
| **Авторинг сценариев** | `seagull-diameter-scenarios` | Docker / `seagull.exe` через `seagull_run.py` | Косвенное: из записи трафика делают шаблоны; bulk в ATP3 использует **свои** `scenario.xml.tpl` в `shared-ddrs/bulk/` |
| **Bulk DDRS** | раннер + `ddrs-run-local` | `ddrs.pyz run --seagull ...` | Прямое: одна строка xlsx → один процесс Seagull, CCR sequence из шаблона семейства |

Пакет **seagull-diameter-scenarios** не подменяет bulk: он для пошаговой генерации сценариев из `Step-NNN-request/response.txt`, словарей, placeholders (`scenario-options.ini`, `.seagull-diameter/config.json`).

### 8.2 Проектные специфики Seagull, влияющие на прогон bulk

Уже покрыто существующими артефактами:

| Специфика | Где задаётся | Скилл / инструмент |
|-----------|--------------|-------------------|
| AVP Origin/Realm, Service-Context, константы location | `family.json` → `values`, `scenario.xml.tpl` | `ddrs-adapt-template` |
| Путь к `seagull.exe`, консоль Windows | `ddrs-local.json`, `SEAGULL_BINARY`, cmd/`run-bulk-usage.bat` | `ddrs-run-local` |
| Diameter peer, ECA | environment-configuration JSON | `ddrs-run-local` |
| Session-Id формат, тайминги ECA | `ddrs-profile.json` | редактирование в репо / отдельная задача агента |
| Словарь AVP | `dictionary.xml` per family | adapt / ручная правка |

Конфиг **`.seagull-diameter/config.json`** относится к пакету scenario-generate, **не** читается `ddrs.pyz`.

### 8.3 Ограничение Windows

Seagull требует **реальную консоль** (`Fatal: Keyboard`); агент при автоматическом run должен направлять пользователя в `cmd` + `run-bulk-usage.bat` (как в `ddrs-run-local`).

---

## 9. Скиллы пакета (целевое состояние)

См. **§1.1** — ровно **две** команды для bulk workbook. Тексты скиллов — **§1.2**.

### 9.1 `ddrs-compose-bulk-workbook`

**Триггеры (нейтральные):** «compose bulk workbook», «build ddrs input xlsx», «собери кейсы», «workbook из rate plan», «EVENT COST ER из дизайна», «выдели сьюты из rate plan», «suite discovery».

**Фаза 0 (при неясном scope):** **suite discovery** (§5.3) → согласование списка → выбор **одного** сьюта (или цикл по утверждённым). При `family_status: missing` — blueprint + делегирование **`ddrs-adapt-template`**, compose после runnable family.

**Внутри одного скилла** (не два отдельных скилла в UI):

| Ветка | Когда | ER |
|-------|-------|-----|
| `matrix-er-copy` | Пользователь дал матрицу с ER | Копировать; пусто → вопрос |
| `rate-plan-generate` | Есть rate plan (§2.1), нет готовой матрицы | Строки из design; ER по §2.1.1, §6 |
| `matrix-rows-rate-plan-er` | Матрица строк без ER | ER по согласованному рецепту |

Общие шаги: инпуты §2 → план строк → (если есть старый input / новый design) **diff-report** §5.4 → `compose_mode` → подтверждение → `ddrs.pyz xlsx-template` → fill → **`validate`**.  
Не вызывать `node build-*.js`. Опционально: TDM для подписчиков (как в текущем build-workbook).

### 9.2 `ddrs-run-bulk-workbook`

**Триггеры:** «run bulk workbook», «ddrs local run», «прогон xlsx», …  
Поведение = текущий `ddrs-run-local` (validate → dry-run → run → разбор result).  
Переходное имя в репо: до рефакторинга остаётся **`ddrs-run-local`**.

### 9.3 Вне пары команд

| Скилл | Роль |
|-------|------|
| `ddrs-adapt-template` | Подгонка `shared-ddrs/bulk` под OCS; не составление xlsx и не прогон |

### 9.4 Оркестрация

1. Запрос на workbook → только **`ddrs-compose-bulk-workbook`**.
2. Запрос на прогон → только **`ddrs-run-bulk-workbook`** (после успешного `validate` на том же файле).
3. Не смешивать compose и run в одном ответе без явной просьбы пользователя.

### 9.5 Декомпозиция активности: части, скиллы, модули

**Принцип:** для QA в пакете остаются **две команды** (§1.1) + **отдельный** `ddrs-adapt-template`. Всё остальное — **фазы внутри compose** или **детерминированный код** пакета (не отдельные slash-скиллы), чтобы не дробить диалог.

Допустимые **внешние** скиллы других пакетов: `tdm-test-data-assistant` (подписчики), при необходимости `seagull-diameter-scenarios` (авторинг tpl до bulk).

#### Таблица 1 — части контура «design → runnable bulk»

| # | Часть (активность) | Тип | Скилл (поверхность) | Фаза / § | Главный артефакт | MVP / фаза |
|---|-------------------|-----|---------------------|----------|------------------|------------|
| A | **Онбординг / инпуты** | диалог | `ddrs-compose-bulk-workbook` | §2, §7 | путь rate plan, scope | v1 |
| B | **Suite discovery** | логика compose | то же | §5.3 | `suites-draft`, `suites[]` | v1 |
| C | **Family blueprint** | логика + handoff | compose → **`ddrs-adapt-template`** | §5.3.3 | черновик `family.json`, чеклист AVP | greenfield |
| D | **Adapt bulk kit (OCS)** | отдельный скилл | **`ddrs-adapt-template`** | §8 | `scenario.xml.tpl`, `values` | по необходимости |
| E | **Извлечение строк** | модуль пакета | внутри compose | §2.3, §5.3.4 | план строк (in-memory) | v1 |
| F | **Расчёт ER** | модуль пакета | внутри compose | §2.1.1, §6 | `EVENT COST ER` в плане | v1 |
| G | **Design delta** | модуль пакета | внутри compose | §5.4 | diff-report | v1.5 |
| H | **Сборка xlsx** | compose + `ddrs.pyz` | `ddrs-compose-bulk-workbook` | §4.1 | `ddrs-bulk-usage/tests-ddrs/input/*.xlsx` | v0–v1 |
| I | **Validate schema/families** | раннер | compose (не run) | README runner | `OK` / `ERROR row …` | v0 |
| J | **Локальный прогон** | отдельный скилл | **`ddrs-run-bulk-workbook`** | §4.2, §8 | `.result.xlsx`, Allure | v0 |
| K | **Разбор результата** | run | то же | `ddrs-run-local` SKILL | triage PASSED/FAILED | v0 |

**Не выделять в отдельные скиллы:** suite discovery, diff, ER, fill — один **`ddrs-compose-bulk-workbook`** с явными фазами в SKILL.md; при росте пакета — вызов **Python-модулей** (`ddrs_bulk_compose.*`, PROPOSED), не новые команды.

#### Таблица 2 — скиллы и ответственность

| Скилл | Статус в репо | Пользователь видит? | Части (табл. 1) | Не делает |
|-------|---------------|---------------------|-----------------|-----------|
| **`ddrs-compose-bulk-workbook`** | целевой (→ merge `ddrs-build-workbook`) | **да** | A, B, E, F, G, H, I | Seagull, run, правка tpl без адапта |
| **`ddrs-run-bulk-workbook`** | целевой (→ rename `ddrs-run-local`) | **да** | J, K | генерация строк, ER, discovery |
| **`ddrs-adapt-template`** | есть | отдельный триггер | C, D | xlsx, validate всего workbook |
| `ddrs-build-workbook` | есть | переходно | только H (матрица), I | rate plan, discovery, diff |
| `tdm-test-data-assistant` | внешний APM | опционально | A (подписчики) | ER, families |

#### Таблица 3 — внутренние модули пакета (PROPOSED, не скиллы)

| Модуль | Вход | Выход | Вызов из |
|--------|------|-------|----------|
| `suite_discover` | rate plan, `family.json`, опц. QA-xlsx | `suites[]` draft | compose фаза 0 |
| `suite_extract_rows` | rate plan, `design_filter`, subscribers | список строк | compose |
| `er_apply_profile` | строки, `er_profiles` | ER в строках | compose |
| `workbook_diff` | старый xlsx, новый план, `row_identity` | diff-report | compose §5.4 |
| `workbook_fill` | план, path | input xlsx | compose |

Golden-тесты модулей — legacy `build-*.js` / reference rate plan (§13), **без** Node в скилле.

#### Диаграмма — потоки и границы скиллов

```mermaid
flowchart TB
  subgraph user [Пользователь]
    U1[Rate plan / матрица / scope]
    U2[Подтверждения: suites, ER, compose_mode]
  end

  subgraph compose_skill ["ddrs-compose-bulk-workbook"]
    direction TB
    P0[Фаза 0: suite discovery §5.3]
    P1[Инпуты §2 + подписчики]
    P2[Ветка: matrix / rate-plan / matrix+ER]
    P3[План строк]
    P4{Старый input?}
    P5[Diff-report §5.4]
    P6[compose_mode → fill xlsx]
    P7[ddrs.pyz validate]
    P0 --> P1 --> P2 --> P3 --> P4
    P4 -->|да| P5 --> P6
    P4 -->|нет| P6
    P5 --> U2
    P6 --> P7
  end

  subgraph adapt_skill ["ddrs-adapt-template"]
    AD1[Family blueprint §5.3.3]
    AD2[Запись / правка tpl + family.json]
    AD3[ddrs.pyz decode / dry-check]
  end

  subgraph run_skill ["ddrs-run-bulk-workbook"]
    R1[validate]
    R2[dry-run]
    R3[run + Seagull + ECA]
    R4[.result.xlsx / Allure]
    R1 --> R2 --> R3 --> R4
  end

  subgraph artifacts [Артефакты репо]
    DS[(design / ddrs-project.json)]
    BK[(shared-ddrs/bulk)]
    IN[(workspace tests-ddrs/input/*.xlsx)]
    RES[(.result.xlsx)]
  end

  subgraph runner [ddrs.pyz]
    TPL[xlsx-template]
    VAL[validate]
    RUN[run]
  end

  U1 --> P0
  DS --> P0
  DS --> P2
  BK --> P0
  BK --> P7
  U2 --> P6

  P0 -->|family_status missing| AD1
  AD1 --> AD2 --> BK
  AD2 --> AD3

  P6 --> TPL
  TPL --> IN
  P7 --> VAL
  VAL --> IN

  IN --> R1
  RUN --> RES

  style compose_skill fill:#e8f4f8
  style run_skill fill:#f8ece8
  style adapt_skill fill:#f0f0e8
```

**Чтение диаграммы:**

- **Синяя зона** — только формирование workbook; validate здесь — проверка **входного** файла и families, не прогон OCS.
- **Жёлтая** — adapt по запросу или после discovery; compose **ждёт** runnable family, если нужен validate.
- **Розовая** — только run; повторный compose при смене design **не** обязателен, если input актуален.
- Стрелка **batch «все suites»** (не на диаграмме): повтор блока `P2…P7` для каждого `suite.id` (§5.2, §5.4.5).

#### Когда расщеплять дальше (не сейчас)

| Идея | Решение |
|------|---------|
| Отдельный скилл «suite discovery» | **Нет** — фаза 0 compose |
| Отдельный скилл «diff only» | **Нет** — шаг перед fill в compose |
| Отдельная CLI `ddrs-compose-rows.py` | **Опционально** позже; скилл вызывает, QA не обязан |

---

## 10. Зависимости и артефакты

| Компонент | Роль |
|-----------|------|
| `tools/ddrs/ddrs.pyz` | validate, template, run, decode (adapt) |
| Python 3.9+ с **openpyxl** | запись xlsx (раннер уже использует openpyxl в образе; на машине QA — для агента/скрипта ER) |
| Seagull `seagull.exe` | локально на Windows |
| Design xlsx | в репо или путь от пользователя |
| `ER-FROM-DESIGN-WORKBOOK.md` | человеческая спецификация; ссылка в workspace `design/` или каноне |

Сборка `ddrs.pyz`: `atp3-ddrs-runner/ddrs-scripts/build-pyz.sh` → положить в `tools/ddrs/` тестового репо.

---

## 11. Риски и открытые вопросы

| # | Вопрос | Варианты |
|---|--------|----------|
| 1 | Один compose-скилл vs два build-скилла | **Один** `ddrs-compose-bulk-workbook` с ветками matrix / rate-plan (§9.1) |
| 2 | Хранение design xlsx в git (большие, версии 5.6) | `design/sources/` в workspace или каноне + `design_tag` в конфиге; LFS при необходимости |
| 3 | `SCALING_UNITS_DIVISOR` в reference-примере | Поле профиля проекта или `ask` |
| 4 | Синхронизация legacy `bulk-runner.js` и `ddrs.pyz` | Дизайн ориентирован на **ddrs.pyz**; legacy — reference для ER-скриптов |
| 5 | `EVENT` колонки в примере international-voice | Опциональные для раннера; копировать для трассируемости к TC ID / матрице, не к обязательному каталогу |
| 7 | Ожидание `Rating catalog TC's.xlsx` в репо | Явно **нет**; §5.1, §2.6 |
| 9 | Список кейсов / дизайн формулы ER обязательны | **Нет** на список; rate plan — **ожидаемый**; формула ER — опц., агент **предлагает** (§2.1.1) |
| 8 | Пользовательский скрипт ER | Только **опция** по предложению пользователя; стандарт — матрица или модуль пакета |
| 6 | TDM vs статические MSISDN | Как сейчас: TDM через отдельный пакет; design-build может использовать defaults из конфига |
| 10 | Suite discovery: эвристики vs эталон QA-каталога | Golden-сверка на reference-репо; правила IF — в `ddrs-project.json`, не в SKILL |
| 11 | Черновик `family.json` vs validate | Compose с `validate` только при `family_status: existing|extend`; иначе xlsx «for review» с явным предупреждением |
| 12 | Design delta MVP vs merge v2 | MVP: diff-report + `full_replace` \| `new_file`; merge — позже (§5.4) |
| 13 | `row_identity` tc_id vs b | Проект фиксирует в `suites[]`; golden на reference rate plan |

---

## 12. Критерии готовности (для будущей реализации)

- [ ] В README пакета: **инпуты §2** и отсутствие обязательности `build-*.js`.
- [ ] Опционально: JSON schema для §7 `ddrs-project.json`.
- [ ] Скилл design-build: те же ER, что golden legacy `build-int-voice-input.js` на том же rate plan **без** вызова этого JS в CI/скилле.
- [ ] `ddrs.pyz validate` проходит на сгенерированном файле в workspace (до promote).
- [ ] Агент не пишет в канон `tests-ddrs/` без promote (§3.5).
- [ ] Два скилла §1.1; тексты без имён проектов (§1.2).
- [ ] Ветка matrix без конфига = прежнее поведение build-workbook.
- [ ] Run-скилл end-to-end с подтверждением пользователя.
- [ ] Suite discovery: на одном rate plan черновик `suites` согласуется с reference-листами QA-каталога (§13) и с `family.json` в `zain-tests-arco`.
- [ ] Greenfield: агент выдаёт family blueprint + не вызывает `validate`, пока нет tpl; после adapt — compose + validate.
- [ ] Design delta MVP: diff-report на обновлённом rate plan для reference suite; `full_replace` и `new_file`; duplicate guard по `tc_id`.
- [ ] Версия design: `design_tag` в конфиге или в имени output при `new_file`.

---

## 13. Reference-артефакты (только дизайн / разработка, не в SKILL.md)

Имена проектов и пути ниже **не** переносятся в скиллы (§1.2).

| Назначение | Путь |
|------------|------|
| Пример входного workbook | `C:\Users\elbe0116\Documents\zain-tests\Seagull\diameter-env\bulk-usage\input\international-voice.xlsx` |
| Rate plan design (образец ожидаемого инпута, §2.1) | `...\bulk-usage\Rate_plan_Configuration_V5.6.xlsx` |
| QA-каталог TC (**референс, не в ATP3**) | `...\bulk-usage\Rating catalog TC's.xlsx` — может отсутствовать в проекте прогона |
| Генератор int voice (**reference only**) | `...\bulk-usage\build-int-voice-input.js` — не требовать у пользователя |
| Human ER spec | `C:\Users\elbe0116\Downloads\ER-FROM-DESIGN-WORKBOOK.md` |
| ATP3 runner README | `atp3-ddrs-runner/README.md` |
| Скиллы пакета | `qubership-testing-platform-ai-packages/agent-packages/ddrs-bulk-usage/.apm/skills/` |
| Seagull scenarios пакет | `agent-packages/seagull-diameter-scenarios/` |
| Пример тестового репо ATP3 bulk | `zain-tests-arco/tests-ddrs/` |

---

*Версия документа: 0.12 (2025-12-04). §3.5 Agent workspace; выходы compose в `ddrs-bulk-usage/tests-ddrs/`.*