# Руководство: команды и скиллы DDRS bulk (`ddrs-bulk-usage`)

Как пользоваться slash-командами и агентскими скиллами: **сгенерировать** входные workbook’и, **настроить фильтры**, **адаптировать** Seagull/OCS под проект, **запустить** прогон локально.

**Карта модуля (источники данных, Mermaid, все команды, точки вопросов к QA):** [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md).

Пакет: `agent-packages/ddrs-bulk-usage` в [qubership-testing-platform-ai-packages](https://github.com/Netcracker/qubership-testing-platform-ai-packages).

---

## Установка

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/ddrs-bulk-usage#main
```

В тестовом репозитории появятся скиллы (`.agents/skills/` или `.claude/skills/`) и slash-команды (`.cursor/commands/`, `.claude/commands/`).

**Что должно быть в репозитории до работы:**

| Нужно | Где |
|-------|-----|
| Локальный раннер bulk | `tools/ddrs/ddrs.pyz` |
| Эталонные семейства (brownfield) | `tests-ddrs/shared-ddrs/bulk/<family>/` |
| Окружение для прогона | `environment-configuration/*.json` |
| Seagull (для реального прогона) | полная установка; путь в `--seagull` или в `tests-ddrs/ddrs-local.json` |

**Песочница агента** — всё, что генерирует compose/adapt, по умолчанию пишется сюда, а не в канон:

```text
ddrs-bulk-usage/
  handoff.md
  tests-ddrs/
    design/              # фильтры, план, отчёты
    input/               # *.xlsx, результаты прогона
    shared-ddrs/bulk/    # черновики семейств после discover/adapt
tests-ddrs/              # канон — promote только по явной просьбе
```

---

## Команды и скиллы

| Slash | Скилл(ы) | Задача |
|-------|----------|--------|
| **`/ddrs-compose-bulk-workbook`** | `ddrs-compose-bulk-workbook` (+ внутри него правила `ddrs-bulk-rating-scope`) | Rate plan → QA intent (слова) → discover → **входные `*.xlsx`** |
| **`/ddrs-adapt-template`** | `ddrs-adapt-template` | **Шаблоны Seagull + `family.json`** под ваш OCS |
| **`/ddrs-run-bulk-workbook`** | `ddrs-run-bulk-workbook` | validate → dry-run → run, Allure, `.result.xlsx` |

Пользователь вызывает slash; агент сам запускает `python -m ddrs_compose` и `ddrs.pyz`. Ручной CLI — по желанию, см. [tools/compose/README.md](../tools/compose/README.md).

---

## 1. Генерация workbook’ов — `/ddrs-compose-bulk-workbook`

### Входные параметры (от вас)

| Параметр | Обязательно | Описание |
|----------|-------------|----------|
| **`Rate_plan_Configuration_*.xlsx`** | **Да** | Дизайн тарификации (Costcode, RatingElement, Costingrules, …). Путь в репо или вложение |
| **`EventTypeDefinition_*.xlsx`** | Нет | Каталог **продуктовых** event type names (лист `C_EventType`) — layer-1 фильтры и inventory; **не** обязателен для discover сьютов |
| **`bulk-rating-filters.md`** | Желательно | QA: только **`## QA intent`** (слова); исполняемые секции компилирует агент (`init-filters` создаёт шаблон) |
| **QA matrix xlsx** (`--catalog`) | Нет | Своя матрица кейсов с ценами (не путать с EventTypeDefinition); только явный `--catalog` на discover |
| **Готовый `input/*.xlsx`** | Нет | Импорт без генерации из rate plan — сразу `validate` / run (ветка вне design-compose) |

**Не нужно** заранее готовить `ddrs-project.json` — это **выход** этапа discover.

### Источники данных: три режима (явно)

Целевой ATP3-путь — **design-first (A)**. Остальное усиливает или обходит compose.

| Режим | Вход | Discover / compose | Когда |
|-------|------|----------------------|--------|
| **A — Design-first** | `Rate_plan_Configuration_*.xlsx` | `discover-suites` сканирует `Eventclass`, `RatingElement`, `Costcode` → сьюты и `er_profiles`; строки и **EVENT COST ER** из rate plan (`rate-plan-*` стратегии) | По умолчанию `/ddrs-compose-bulk-workbook` |
| **B — Event type catalog** | `EventTypeDefinition_*.xlsx` | Не заменяет A: списки для **allow/exclude** в фильтрах, `scope-inventory.md`; при discover **подмешивает** имена к сьютам. Если файл **рядом** с rate plan — CLI подхватывает автоматически | Уточнение горизонтального scope |
| **C — QA matrix** | xlsx с секциями и колонкой цены | `discover-suites --catalog` → профили **`qa-catalog-section`** (копирование строк/ER). **Не** auto; legacy `Rating catalog TC's` в репо **не требуется** | Есть своя готовая матрица TC |
| **D — Готовый workbook** | Уже собранный xlsx | Compose пропускается → `ddrs.pyz validate` / `/ddrs-run-bulk-workbook` | Дополнение, регрессия, чужой план |

**Важно:** `EventTypeDefinition` задаёт **scope-имена продуктов** (Mobile Voice, …). Колонки **`USAGE TYPE`** / **`EVENT TYPE`** в workbook — из **ER-профиля сьюта** (`Voice MT`, `Voice`, …) для раннера; это не прямое копирование ячейки каталога. Подробнее: [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md).

### Как это работает (цепочка)

```text
Rate plan (обяз.) + опц. EventTypeDefinition / опц. --catalog QA matrix
  → init-filters → QA: ## QA intent (слова)
  → discover-suites --rate-plan --force   → план, suites-draft, family blueprints
  → агент: compile intent → scope-preview --qa-checklist → filters-validate
  → **вопрос QA: подтверждаете scope?** → compose-suites --approve-scope → input/*.xlsx
  → validate; при >~200 строк — **вопрос: full / shorten**
```

Полная схема с ветками adapt/run/promote: [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md) (Mermaid).

- **Discover (A)** выводит сьюты из **структуры rate plan**, не из канонического `family.json`. Пишет **`ddrs-project.json`**, **`suites-draft.md`**, черновики **`shared-ddrs/bulk/<suite>/family.json`**, подтягивает tpl/xml из канона при brownfield.
- **Compose** читает скомпилированный план и фильтры, заполняет строки workbook и **`EVENT COST ER`** там, где позволяет ER-профиль (без выдуманных цен).
- Compose **не** выводит AVP OCS из rate plan — для этого отдельно **`/ddrs-adapt-template`**.

### Выходные артефакты

| Файл | Назначение |
|------|------------|
| `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md` | Ваши фильтры (редактируемый) |
| `ddrs-bulk-usage/tests-ddrs/design/scope-inventory.md` | Инвентарь из rate plan (**только чтение**) |
| `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json` | Скомпилированный план (**не править руками** без необходимости) |
| `ddrs-bulk-usage/tests-ddrs/design/suites-draft.md` | Таблица сьютов для согласования |
| `ddrs-bulk-usage/tests-ddrs/design/compose-report.md` | Итог compose: сьюты, число строк |
| `ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx` | **Готовая входная книга** для validate/run |
| `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/<family>/` | Семейства runner (json + tpl после discover/merge) |
| `ddrs-bulk-usage/handoff.md` | Краткий handoff для promote/run |

### Колонки входного workbook (что заполняет compose)

Типичные **входные** поля строки (имена как в схеме bulk v2):

| Колонка | Роль |
|---------|------|
| `TC ID` | Идентификатор кейса в Allure |
| `USAGE TYPE` | Вариант из `family.json` |
| `B` | Called/calling party в зависимости от направления; для party-AVP в шаблоне — **только цифры** (compose снимает `+`, для intl отбрасывает буквенные costcode) |
| `CALLING NUMBER`, `IMSI` | Абонент / IMSI |
| `DURATION` | Секунды (voice) или объём (data) |
| `RG` | Rating group при необходимости |
| `EVENT TYPE` | Из дизайна, если используется |
| `EVENT COST ER` | Ожидаемая стоимость, если рецепт ER её даёт |

**Выходные** колонки (`STATUS`, `ERROR DESC`, `SESSION ID`, `BUCKET`, `EVENT COST AR`, `TC STATUS`) compose **не заполняет** — их пишет прогон в **`.result.xlsx`**.

### Правила для агента (важно при review)

- Без **`--approve-scope`** compose не запускается.
- Если исполняемых строк **> 200**, на compose нужен **`--row-selection full`** или **`shorten`** (см. фильтры).
- В канон `tests-ddrs/` ничего не копируется без вашего **promote**.

---

## 2. Фильтры и ER intent — скилл `ddrs-bulk-rating-scope`

Фильтры ограничивают, **какие строки дизайна** попадут в bulk xlsx. **EVENT COST ER** задаётся рецептом (параметры + стратегия compose), не вручную в Excel.

### Где править QA

`ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md` — только секции:

- **`## QA intent — scope`** — словами, что в bulk / вне bulk
- **`## QA intent — ER`** + `### <suite_id>` — словами, как считать или откуда брать ER

Секции **`## Event types`** … **`## Per suite overrides`** и **`## Compiled metadata`** пишет **агент** после перевода intent. QA их не редактирует.

Справка: `scope-inventory.md`. Слои: [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md).

### Компиляция intent — часть `/ddrs-compose-bulk-workbook`

Отдельной slash-команды нет. В том же вызове **`/ddrs-compose-bulk-workbook`** агент после ваших слов в **QA intent** выполняет: `show-qa-intent` → таблица перевода в чате → `apply-compiled` → `preview-er-sample` → подтверждение → `stamp-compiled-metadata` → `scope-preview` → `compose`.

Если intent изменился — агент пересобирает compiled **в этом же прогоне compose** (warning в `filters-validate`, не отдельный сценарий).

### Слои compiled (агент)

| Слой | Секции в MD | Вопрос |
|------|-------------|--------|
| **1 — Горизонтальный scope** | Event types, Rate plans, Event classes, Charge segments, глобальные row filters | Что **вообще** входит в bulk? |
| **2 — Sampling по сьюту** | `sampling_preset`, `band_*`, **`max_rows`** | Сколько строк в xlsx? |
| **2b — ER recipe** | `er_preset`, `er_strategy`, `scaling_units_divisor`, `costing_rule_match`, … | Как заполнить **EVENT COST ER** |

- Исполняемые ключи в **`## Per suite overrides`**; prose только в **QA intent**.
- **`max_rows`** — жёсткий потолок строк для runner; можно опустить для полной матрицы (например intl).

### Типичные ключи layer 2 (на сьюит)

| Ключ | Эффект |
|------|--------|
| `sampling_preset` | Готовый пресет отбора (см. example MD) |
| `cost_groups_allow` / `band_allow_patterns` | Явный allow-list групп/полос |
| `max_rows` | Максимум строк в workbook этого сьюта |

### Порядок (одна команда `/ddrs-compose-bulk-workbook`)

1. Rate plan + при необходимости `init-filters`.
2. QA пишет **`## QA intent`** (слова).
3. Агент: `discover-suites` → компиляция intent → `scope-preview --qa-checklist` → `filters-validate`.
4. Подтверждение в чате → `compose-suites --approve-scope` → validate workbooks.

**`--row-selection` на compose** (не путать с layer 1/2):

| Значение | Смысл |
|----------|--------|
| *(не указан)* | Как в MD; блокирует compose, если строк > порога (~200), пока не выберете full/shorten |
| **`full`** | Сохранить `max_rows` из MD; подтвердить большие сьюты |
| **`shorten`** | Урезать до `shorten_cap`, только где в MD нет более жёсткого `max_rows` |

Опционально сохранить политику: `persist-compose-policy` / `compose-suites --save-compose-policy`.

---

## 3. Адаптация под проектный Seagull и OCS — `/ddrs-adapt-template`

Скилл **`ddrs-adapt-template`**. Нужен, когда шаблоны из эталонного проекта **не совпадают** с вашим OCS: другие AVP, `Service-Context-Id`, `Origin-Host`/`Realm`, последовательность CCR, Result-Code 5xxx.

Compose **не заменяет** этот шаг для констант Diameter.

### Когда вызывать

- После discover/compose, если в sandbox **`family.json` → `values` пустые** (greenfield без brownfield merge).
- После неуспешного прогона: OCS отклонил CCR или рейтинг не сходится — берёте **лог отклонённого** или **успешного** usage как новый reference.
- Перед массовым run, если эталонный `scenario.xml.tpl` ещё не снимали с **вашего** OCS.

### Входные параметры (от вас)

| Параметр | Описание |
|----------|----------|
| **Family** | Имя папки: `voice-domestic`, `voice-international`, `voice-roaming`, `data`, `sms`, … |
| **Reference trace** | Seagull log **одного успешного** usage на **вашем** OCS (CCR-I/U/T для voice/data; CCR-E для sms) |
| **Variant** | Какой `usage_types` / вариант в `family.json` соответствует этому логу |

**Папка семейства** (агент читает/пишет):

| Стадия | Путь |
|--------|------|
| Работа в песочнице | `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/<family>/` |
| После promote | `tests-ddrs/shared-ddrs/bulk/<family>/` |

Файлы: `family.json`, `scenario.xml.tpl`, `conf.client.xml.tpl`, `dictionary.xml` (или общий `bulk/dictionary.xml`).

### Как работает агент (5 шагов скилла)

1. **Декодирование лога** — `ddrs_decode` из `tools/ddrs/ddrs.pyz` + `dictionary.xml` → дерево AVP по командам.
2. **Сравнение с `scenario.xml.tpl`** — по порядку CCR; если не совпадает последовательность `CC-Request-Type` (voice/data: 1,2,3; sms: 4) — **стоп**, правка последовательности критична.
3. **Таблица diff** для вас:

   | Группа | Действие |
   |--------|----------|
   | **Add** | AVP есть в reference, нет в tpl |
   | **Change** | Значение отличается (константы проекта → `family.json` `values` + `@@NAME@@`) |
   | **Remove candidate** | AVP только в tpl — удаление только по вашему решению |

   Строкозависимые величины остаются **токенами** (`@@MSISDN@@`, `@@CALLED_PARTY@@`, …), не копируются из лога реальные MSISDN/IMSI.

4. **Правки после вашего подтверждения** — только согласованные строки таблицы.
5. **Проверка** — `ddrs.pyz validate` (вся семья в репо) и `run --dry-run` на workbook с этим family.

### Токены runner (что нельзя захардкодить из лога)

| Токен | Источник строки workbook |
|-------|---------------------------|
| `MSISDN` | `CALLING NUMBER` |
| `CALLING_PARTY`, `CALLED_PARTY` | `CALLING NUMBER` и `B` (swap при `mt: true` в `family.json`) |
| `IMSI` | `IMSI` |
| `CC_TIME` | `DURATION` (voice) |
| `OCTETS_*` | `DURATION` / data-поля |
| `RATING_GROUP` | `RG` или `values.RATING_GROUP` |
| `SESSION_ID`, `DESTINATION_*`, timestamps | вычисляет раннер из env/профиля |

Константы проекта (например `Service-Context-Id`) — в **`variants.<name>.values`**, в tpl как `@@UPPER_CASE@@`.

### Ограничения при правках (скилл)

- Не менять число и порядок CCR в `<traffic>`.
- Voice: оставить `@@CC_TIME@@`; data: `@@OCTETS_T_TOTAL@@`.
- В `family.json` только поля `kind`, `mt`, `variants`; в variant — `usage_types`, `values`.
- Новый variant — уникальное имя `[a-z0-9-]+`, без пересечения `usage_types` с другими семьями.

### Выход адаптации

- Обновлённые **`scenario.xml.tpl`**, при необходимости **`family.json`**, редко `conf.client.xml.tpl`.
- Опционально handoff: `ddrs-bulk-usage/tests-ddrs/design/adapt-template-handoff.md` после `family-propose`.

Повторяйте цикл, если OCS снова отвечает 5xxx — reference лучше брать с **фактического** отклонённого CCR.

---

## 4. Локальный прогон — `/ddrs-run-bulk-workbook`

### Входные параметры

| Параметр | Когда спрашивает агент |
|----------|------------------------|
| **Workbook** | `*.xlsx` из `tests-ddrs/input/` или `ddrs-bulk-usage/tests-ddrs/input/` (без `.result.xlsx`) |
| **Env** | файл из `environment-configuration/*.json` |
| **Seagull** | только для **реального** run (не dry-run) |

Короткие примеры slash:

```text
/ddrs-run-bulk-workbook
/ddrs-run-bulk-workbook voice-mt.xlsx
/ddrs-run-bulk-workbook sandbox international-voice.xlsx
/ddrs-run-bulk-workbook fre-numbers-voice.xlsx dry only
```

### Как работает

1. Проверка `tools/ddrs/ddrs.pyz` и (для live) Seagull.
2. **`validate`** — схема workbook и семейства.
3. **`run --dry-run`** — рендер сценариев, **без** отправки в OCS (если вы не отменили dry).
4. **`run`** с `--seagull` — реальные usages в OCS (подтверждение в чате).

**`--project`:**

- Книга в `tests-ddrs/input/` → `--project` **не нужен**.
- Книга в песочнице → `--project ddrs-bulk-usage/tests-ddrs`.

Пример promoted:

```bash
python tools/ddrs/ddrs.pyz run tests-ddrs/input/<book>.xlsx \
  --env environment-configuration/<env>.json \
  --seagull "C:/path/to/seagull.exe"
```

Пример sandbox:

```bash
python tools/ddrs/ddrs.pyz run ddrs-bulk-usage/tests-ddrs/input/<book>.xlsx \
  --project ddrs-bulk-usage/tests-ddrs \
  --env environment-configuration/<env>.json \
  --seagull "C:/path/to/seagull.exe"
```

### Выходные параметры (результаты прогона)

| Артефакт | Путь |
|----------|------|
| **Result workbook** | рядом с входом: `<book>.result.xlsx` |
| **Allure** | `<input-dir>/ddrs-results/<timestamp>/allure-results/` |

В **`.result.xlsx`** по строкам заполняются выходные колонки, в том числе:

| Колонка | Смысл |
|---------|--------|
| `STATUS` | Создание usage / этапы |
| `ERROR DESC` | Текст ошибки runner/OCS |
| `SESSION ID` | Сессия Diameter |
| `BUCKET` | Bucket при успехе |
| `EVENT COST AR` | Фактическая стоимость (ECA) |
| `EVENT COST AR (ND)` | При наличии |
| `TC STATUS` | PASSED / FAILED для кейса |

Агент кратко сводит FAILED по `TC ID`, `TC STATUS`, `ERROR DESC`.

**Seagull:** если из IDE `exit 255` / нет лога — тот же command в **локальном PowerShell/cmd**.

---

## 5. Promote в канон

Только по явной просьбе:

1. Просмотреть `ddrs-bulk-usage/handoff.md` и `compose-report.md`.
2. `validate` sandbox-книг.
3. Скопировать согласованные `input/`, `shared-ddrs/`, при необходимости `design/` → `tests-ddrs/`.

Шаблон handoff: [handoff.template.md](handoff.template.md).

---

## 6. Типичные проблемы

| Симптом | Что делать |
|---------|------------|
| Validate: `B must be digits` | Пересобрать compose; убрать буквенные B или исправить маппинг сьюта |
| Слишком много строк | Layer 2: `max_rows`, presets; на compose `shorten` |
| OCS 5xxx / неверный рейтинг | `/ddrs-adapt-template` с логом с **вашего** OCS |
| Неверные calling/called (MT/MO) | Уточнить сьюит в `suites-draft` / discover; при необходимости править compose-маппинг в пакете |
| Пустые `values` в family | Brownfield merge из канона или adapt-template |
| Seagull 255 | Локальная консоль, путь `--seagull`, полный дистрибутив Seagull |

---

## См. также

- [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md) — **источники данных A/B/C/D**, Mermaid, команды, вопросы к QA
- [README.md](../README.md) — установка, список скиллов, safety
- [AGENT-DESIGN.md](AGENT-DESIGN.md) — архитектура для разработчиков пакета
- [tools/compose/README.md](../tools/compose/README.md) — CLI `ddrs_compose`