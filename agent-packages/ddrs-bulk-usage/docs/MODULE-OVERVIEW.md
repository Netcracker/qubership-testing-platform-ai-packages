# DDRS bulk-usage — обзор модуля

Карта данных, вопросов к QA и команд для пакета `ddrs-bulk-usage`.  
Пользовательское руководство по шагам: [USER-GUIDE.md](USER-GUIDE.md). Детальная архитектура: [AGENT-DESIGN.md](AGENT-DESIGN.md).

---

## Источники данных (явно)

Один slash **`/ddrs-compose-bulk-workbook`**, но **разные ветки входа**. Не путать три типа файлов.

| Ветка | Файл | Обязательность | Кто использует | Что даёт |
|-------|------|----------------|----------------|----------|
| **A — Design-first** | `Rate_plan_Configuration_*.xlsx` | **Да** (целевой ATP3-путь) | `discover-suites`, compose strategies | Сьюты по `Eventclass` / `RatingElement` / `Costcode`; строки workbook; ER из таблиц дизайна (`rate-plan-*` профили) |
| **B — Event type catalog** | `EventTypeDefinition_*.xlsx` (лист `C_EventType`) | Нет | `init-filters`, `scope-preview`, layer-1 **Event types** в `bulk-rating-filters.md` | Список **продуктовых** имён (Mobile Voice, SMS, …); обогащает inventory и allow/exclude; **не** единственный источник сьютов |
| **C — QA matrix import** | Свой xlsx с секциями и колонкой цены (legacy: `Rating catalog TC's`) | Нет | Только **`discover-suites --catalog`** | Профили `qa-catalog-section`: **копирование** строк/ER из матрицы, **не** генерация из rate plan |
| **D — Готовый workbook** | Уже заполненный `input/*.xlsx` | Нет | `ddrs.pyz validate` / run | Пропуск compose; отдельный сценарий (импорт/дополнение), не design pipeline |

**Автоподхват B:** если `--event-catalog` не передан, CLI ищет `EventTypeDefinition*.xlsx` / `EventType*.xlsx` **в той же папке**, что и rate plan (`auto_event_catalog_path`).

**Discover без B:** сьюты всё равно строятся по **структуре rate plan** (`rate_plan_discover._SUITE_RULES`). Каталог B усиливает scope и фильтры.

**Не требовать в репо:** legacy `Rating catalog TC's.xlsx`, `build-*.js`, `ddrs-project.json` до первого discover — см. AGENT-DESIGN §2.6.

### Колонки workbook vs каталоги

| Поле в xlsx | Откуда при compose (ветка A) | Связь с EventTypeDefinition |
|-------------|------------------------------|-----------------------------|
| **`USAGE TYPE`** | `er_profile.usage_type` + `family.json` `usage_types` (напр. `Voice MT`, `International Voice`) | Имя для **раннера**, не копия строки из каталога |
| **`EVENT TYPE`** | `er_profile.event_type` (часто `Voice`, `SMS`) | Укороченная метка строки; **не** обязательно «Mobile Voice» из B |
| **Продуктовые event types (scope)** | Allow/exclude в MD + merge каталог B + `Eventclass` rate plan | Используются для **включения/исключения** сьютов и inventory |

---

## Диаграмма: поток модуля (compose → adapt → run)

Узлы с рамкой **`{...}`** — вопрос или подтверждение у пользователя. Прямоугольники — действие агента/инструмента. Параллельные ветки входа сходятся в discover/compose.

```mermaid
flowchart TB
  subgraph inputs["Входные данные"]
    RP["Rate_plan_Configuration.xlsx<br/><b>обязателен</b> для design-first"]
    ETD["EventTypeDefinition.xlsx<br/>опционально; авто рядом с rate plan"]
    QCAT["QA matrix xlsx<br/>только --catalog"]
    READY["Готовый input.xlsx<br/>ветка D — без compose"]
    ENV["environment-configuration/*.json"]
    SEAG["Seagull + shared-ddrs/bulk"]
    CANON["tests-ddrs/ канон<br/>только чтение / promote"]
  end

  subgraph slash_compose["Slash: /ddrs-compose-bulk-workbook"]
    GATE_REPO{"Репо готово?<br/>pyz + tests-ddrs"}
    CMD_W["ddrs_compose check-repo<br/>ensure-workspace"]
    CMD_INIT["init-filters<br/>bulk-rating-filters.md"]
    QA_INTENT["QA пишет ## QA intent<br/>scope + ER словами"]
    CMD_DISC["discover-suites --rate-plan --force<br/>опц. --event-catalog / авто<br/>опц. --catalog QA matrix"]
    ART_PLAN["ddrs-project.json<br/>suites-draft.md<br/>family blueprints<br/>scope-inventory.md"]
    AGENT_COMPILE["Агент: show-qa-intent<br/>apply-compiled<br/>preview-er-sample<br/>stamp-compiled-metadata"]
    GATE_ER{"Подтвердить<br/>mapping ER / samples?"}
    CMD_PREVIEW["scope-preview --qa-checklist"]
    CMD_FVAL["filters-validate --rate-plan"]
    GATE_SCOPE{"<b>QA подтверждает scope</b><br/>в чате?"}
    GATE_ROWS{"Строк &gt; ~200?<br/>выбор full / shorten"}
    CMD_COMPOSE["compose-suites --approve-scope<br/>опц. --row-selection<br/>--use-template --strict"]
    ART_XLSX["sandbox input/*.xlsx<br/>compose-report.md"]
    CMD_VAL["ddrs.pyz validate<br/>каждой книги"]
    HANDOFF["handoff.md"]
  end

  subgraph slash_adapt["Slash: /ddrs-adapt-template"]
    GATE_ADAPT{"Нужен adapt?<br/>пустые values / OCS 5xxx"}
    GATE_LOG{"Reference trace<br/>успешный Seagull log?"}
    DIFF["ddrs_decode + diff tpl vs log"]
    GATE_DIFF{"Подтвердить таблицу<br/>Add/Change/Remove?"}
    CMD_ADAPT["Правка scenario.xml.tpl<br/>family.json values"]
    CMD_VAL2["validate + run --dry-run"]
  end

  subgraph slash_run["Slash: /ddrs-run-bulk-workbook"]
    GATE_RUN{"Реальный прогон<br/>на OCS?"}
    CMD_DRY["ddrs.pyz run --dry-run"]
    CMD_RUN["ddrs.pyz run + Seagull"]
    ART_RES["*.result.xlsx<br/>Allure ddrs-results/"]
  end

  subgraph promote["Promote опционально"]
    GATE_PROM{"Явная просьба<br/>promote?"}
    COPY["input/ shared-ddrs/<br/>→ tests-ddrs/"]
  end

  RP --> CMD_DISC
  ETD --> CMD_DISC
  ETD --> CMD_INIT
  QCAT --> CMD_DISC
  CANON --> CMD_DISC

  GATE_REPO -->|да| CMD_W
  CMD_W --> CMD_INIT
  CMD_INIT --> QA_INTENT
  QA_INTENT --> CMD_DISC
  CMD_DISC --> ART_PLAN
  ART_PLAN --> AGENT_COMPILE
  AGENT_COMPILE --> GATE_ER
  GATE_ER -->|да| CMD_PREVIEW
  GATE_ER -->|пересобрать| AGENT_COMPILE
  CMD_PREVIEW --> CMD_FVAL
  CMD_FVAL --> GATE_SCOPE
  GATE_SCOPE -->|нет| QA_INTENT
  GATE_SCOPE -->|да| GATE_ROWS
  GATE_ROWS --> CMD_COMPOSE
  CMD_COMPOSE --> ART_XLSX
  ART_XLSX --> CMD_VAL
  CMD_VAL --> HANDOFF

  READY --> CMD_VAL
  HANDOFF --> GATE_ADAPT
  ART_XLSX --> GATE_ADAPT
  GATE_ADAPT -->|да| GATE_LOG
  GATE_LOG --> DIFF --> GATE_DIFF
  GATE_DIFF --> CMD_ADAPT --> CMD_VAL2
  GATE_ADAPT -->|нет| GATE_RUN
  CMD_VAL2 --> GATE_RUN

  GATE_RUN -->|dry| CMD_DRY
  GATE_RUN -->|live| CMD_RUN
  ENV --> CMD_RUN
  SEAG --> CMD_RUN
  CMD_DRY --> ART_RES
  CMD_RUN --> ART_RES

  HANDOFF --> GATE_PROM
  GATE_PROM -->|да| COPY
  CANON --> COPY

  style GATE_ER fill:#fff4e6,stroke:#e67e22
  style GATE_SCOPE fill:#fff4e6,stroke:#e67e22
  style GATE_ROWS fill:#fff4e6,stroke:#e67e22
  style GATE_ADAPT fill:#fff4e6,stroke:#e67e22
  style GATE_LOG fill:#fff4e6,stroke:#e67e22
  style GATE_DIFF fill:#fff4e6,stroke:#e67e22
  style GATE_RUN fill:#fff4e6,stroke:#e67e22
  style GATE_PROM fill:#fff4e6,stroke:#e67e22
  style GATE_REPO fill:#fff4e6,stroke:#e67e22
```

---

## Диаграмма: обработка внутри discover + compose (ветка A)

```mermaid
flowchart LR
  subgraph scan["Скан rate plan"]
    EC["Eventclass"]
    RE["RatingElement"]
    CC["Costcode"]
    SUM["RatePlanSummary"]
  end

  subgraph rules["rate_plan_discover"]
    RUL["_SUITE_RULES<br/>voice-intl, domestic, roaming,<br/>voice-mt, data, sms, …"]
    PROP["DesignSuiteProposal<br/>usage_types, design_filter,<br/>er_profile_body"]
  end

  subgraph optional_cat["Опционально EventTypeDefinition"]
    LIST["list_event_types<br/>C_EventType"]
    MERGE["_merge_event_labels"]
    FILT["layer-1 Event types<br/>allow / exclude"]
  end

  subgraph sandbox_out["Песочница"]
    FJ["shared-ddrs/bulk/*/family.json"]
    PROJ["design/ddrs-project.json"]
  end

  subgraph compose_in["compose-suites"]
    SEL["case_selection + row_filter<br/>effective_sampling"]
    STR["er strategies<br/>costcode-pulse / rating-band / intl"]
    ROWS["строки xlsx<br/>USAGE TYPE, EVENT TYPE,<br/>B, DURATION, EVENT COST ER"]
  end

  EC --> SUM
  RE --> SUM
  CC --> SUM
  SUM --> RUL
  LIST --> MERGE
  EC --> MERGE
  MERGE --> FILT
  FILT --> RUL
  RUL --> PROP
  PROP --> FJ
  PROP --> PROJ
  PROJ --> SEL
  SEL --> STR --> ROWS
```

---

## Slash-команды (пользователь)

| Slash | Назначение |
|-------|------------|
| `/ddrs-compose-bulk-workbook` | Rate plan → фильтры → discover → compose → validate (песочница) |
| `/ddrs-adapt-template` | Seagull tpl / `family.json` под OCS (reference log) |
| `/ddrs-run-bulk-workbook` | validate, dry-run, run, Allure |

Скилл **`ddrs-bulk-rating-scope`** — правила scope/ER **внутри** compose, отдельного slash нет.

---

## CLI `python -m ddrs_compose` (агент)

| Команда | Роль |
|---------|------|
| `check-repo` | Gate: `tools/ddrs/ddrs.pyz`, `tests-ddrs/` |
| `ensure-workspace` | Каталоги `ddrs-bulk-usage/tests-ddrs/` |
| `init-filters` | Создать `bulk-rating-filters.md`; опц. `scope-inventory.md` |
| `discover-suites` | **Design-first:** `--rate-plan`, `--force`; опц. `--event-catalog`, `--catalog` |
| `show-qa-intent` / `apply-compiled` / `preview-er-sample` / `stamp-compiled-metadata` | Компиляция QA intent |
| `scope-preview` | Превью сьютов; `--qa-checklist` для чата |
| `filters-validate` | Блокеры + warnings sampling/ER |
| `compose-suite` / `compose-suites` | Запись xlsx; **`--approve-scope` обязателен** |
| `persist-compose-policy` | Сохранить `row_selection` в MD после согласия |
| `list-event-types` | Список имён из EventTypeDefinition |
| `list-strategies` | Зарегистрированные `er_profile.type` |
| `compose-intl-voice` | Одна книга intl (отладка / узкий сценарий) |
| `workbook-diff` | Сравнение существующего xlsx с новым планом |
| `suite-discover` / `family-propose` | Устаревшие эвристики по event names (не основной pipeline) |

Полные примеры: [tools/compose/README.md](../tools/compose/README.md).

---

## CLI `tools/ddrs/ddrs.pyz` (прогон)

| Команда | Роль |
|---------|------|
| `validate` | Схема bulk xlsx + families |
| `run` | Seagull + ECA; `.result.xlsx` + Allure |
| `xlsx-template` | Пустой шаблон колонок (опц. перед fill) |

---

## Где агент поднимает вопросы к QA (чеклист)

| Этап | Вопрос | Блокирует ли дальше |
|------|--------|-------------------|
| Старт compose | Путь к rate plan; есть ли EventTypeDefinition / свой QA-каталог | Без rate plan design-first не стартует |
| После discover | Согласны ли с наборам сьютов в `suites-draft.md` | Рекомендуется до compile intent |
| QA intent (фильтры) | Что пишет QA **словами** в песочнице `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md`: **`## QA intent — scope`** (что в/вне bulk) и **`## QA intent — ER`** с подзаголовками **`### <suite_id>`** по каждому сьюту из discover (как считать **EVENT COST ER** и sampling). Не колонки xlsx — только layer 0; агент компилирует в исполняемые секции Event types / Per suite overrides. Шаблон и примеры полей: [bulk-rating-filters.template.md](bulk-rating-filters.template.md), [bulk-rating-filters.example.md](bulk-rating-filters.example.md); слои: [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md) | Нужен для осмысленного compiled; без него — дефолты и warnings в `filters-validate` |
| После `preview-er-sample` | ER samples выглядят верно? | Желательно до compose |
| `scope-preview --qa-checklist` | Подтверждаете scope? | **Да** — без этого нет `--approve-scope` |
| Перед compose | Строк > порога → `full` или `shorten`? | **Да** — иначе compose откажет |
| Adapt | Какой family; reference log; diff Add/Change/Remove | Без подтверждения diff не правит tpl |
| Run | Какой xlsx, env; live OCS или dry-run | Live нужен Seagull |
| Promote | Копировать в канон `tests-ddrs/`? | Только по явной просьбе |

---

## Песочница vs канон

```text
ddrs-bulk-usage/tests-ddrs/   ← compose, discover, run по умолчанию
tests-ddrs/                   ← эталон; promote только после review
```