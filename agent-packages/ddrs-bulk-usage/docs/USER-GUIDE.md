# DDRS bulk user guide (`ddrs-bulk-usage`)

How to use slash commands and agent skills to **generate** input workbooks, **configure filters**, **adapt** Seagull/OCS for your project, and **run** tests locally.

**Module map (data sources, Mermaid, all commands, QA checkpoints):** [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md).

Package: `agent-packages/ddrs-bulk-usage` in [qubership-testing-platform-ai-packages](https://github.com/Netcracker/qubership-testing-platform-ai-packages).

---

## Installation

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/ddrs-bulk-usage#main
```

Skills (`.agents/skills/` or `.claude/skills/`) and slash commands (`.cursor/commands/`, `.claude/commands/`) appear in the test repository.

**Prerequisites in the test repository:**

| Required | Location |
|----------|----------|
| Local bulk runner | `tools/ddrs/ddrs.pyz` |
| Reference families (brownfield) | `tests-ddrs/shared-ddrs/bulk/<family>/` |
| Environment for runs | `environment-configuration/*.json` |
| Seagull (real run) | Full install; path via `--seagull` or `tests-ddrs/ddrs-local.json` |

**Agent sandbox** — compose/adapt outputs go here by default, not into canonical `tests-ddrs/`:

```text
ddrs-bulk-usage/
  handoff.md
  tests-ddrs/
    design/              # filters, plan, reports
    input/               # *.xlsx, run results
    shared-ddrs/bulk/    # family drafts after discover/adapt
tests-ddrs/              # canonical — promote only when asked
```

---

## Commands and skills

| Slash | Skill(s) | Purpose |
|-------|----------|---------|
| **`/ddrs-compose-bulk-workbook`** | `ddrs-compose-bulk-workbook` (+ `ddrs-bulk-rating-scope` rules inside) | Rate plan → QA intent (prose) → discover → **input `*.xlsx`** |
| **`/ddrs-adapt-template`** | `ddrs-adapt-template` | **Seagull templates + `family.json`** for your OCS |
| **`/ddrs-run-bulk-workbook`** | `ddrs-run-bulk-workbook` | validate → dry-run → run, Allure, `.result.xlsx` |

The user invokes a slash command; the agent runs `python -m ddrs_compose` and `ddrs.pyz`. Manual CLI is optional; see [tools/compose/README.md](../tools/compose/README.md).

---

## 1. Workbook generation — `/ddrs-compose-bulk-workbook`

### Inputs (from you)

| Parameter | Required | Description |
|-----------|----------|-------------|
| **`Rate_plan_Configuration_*.xlsx`** | **Yes** | Rating design (Costcode, RatingElement, Costingrules, …). Path in repo or attachment |
| **`EventTypeDefinition_*.xlsx`** | No | Catalog of **product** event type names (sheet `C_EventType`) — layer-1 filters and inventory; **not** required for suite discover |
| **`bulk-rating-filters.md`** | Recommended | QA: only **`## QA intent`** (prose); agent compiles executable sections (`init-filters` creates the template) |
| **QA matrix xlsx** (`--catalog`) | No | Your case matrix with prices (not EventTypeDefinition); only with explicit `--catalog` on discover |
| **Ready `input/*.xlsx`** | No | Import without rate-plan generation — go straight to `validate` / run (outside design-compose) |

You do **not** need `ddrs-project.json` upfront — it is a **discover output**.

### Data sources: four modes

Target ATP3 path — **design-first (A)**. Other inputs enhance or bypass compose.

| Mode | Input | Discover / compose | When |
|------|-------|-------------------|------|
| **A — Design-first** | `Rate_plan_Configuration_*.xlsx` | `discover-suites` scans `Eventclass`, `RatingElement`, `Costcode` → suites and `er_profiles`; rows and **EVENT COST ER** from rate plan (`rate-plan-*` strategies) | Default for `/ddrs-compose-bulk-workbook` |
| **B — Event type catalog** | `EventTypeDefinition_*.xlsx` | Does not replace A: allow/exclude lists for filters, `scope-inventory.md`; merged into suites on discover. If the file sits **next to** the rate plan, CLI picks it up automatically | Horizontal scope refinement |
| **C — QA matrix** | xlsx with sections and price column | `discover-suites --catalog` → **`qa-catalog-section`** profiles (copy rows/ER). **Not** automatic; legacy `Rating catalog TC's` is **not** required in repo | You have a ready TC matrix |
| **D — Ready workbook** | Built xlsx | Skip compose → `ddrs.pyz validate` / `/ddrs-run-bulk-workbook` | Regression, import, external plan |

**Note:** `EventTypeDefinition` supplies **product scope names** (Mobile Voice, …). Workbook columns **`USAGE TYPE`** / **`EVENT TYPE`** come from the suite **ER profile** (`Voice MT`, `Voice`, …) for the runner; they are not a direct copy of a catalog cell. Details: [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md).

### Pipeline

```text
Rate plan (required) + optional EventTypeDefinition / optional --catalog QA matrix
  → init-filters → QA: ## QA intent (prose)
  → discover-suites --rate-plan --force   → plan, suites-draft, family blueprints
  → agent: compile intent → scope-preview --qa-checklist → filters-validate
  → **QA question: approve scope?** → compose-suites --approve-scope → input/*.xlsx
  → validate; if >~200 rows — **question: full / shorten**
```

Full diagram with adapt/run/promote: [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md) (Mermaid).

- **Discover (A)** derives suites from **rate plan structure**, not from canonical `family.json`. Writes **`ddrs-project.json`**, **`suites-draft.md`**, draft **`shared-ddrs/bulk/<suite>/family.json`**, merges tpl/xml from canonical when brownfield.
- **Compose** reads the compiled plan and filters, fills workbook rows and **`EVENT COST ER`** where the ER profile allows (no invented prices).
- Compose does **not** emit OCS AVPs from the rate plan — use **`/ddrs-adapt-template`** for that.

### Output artifacts

| File | Purpose |
|------|---------|
| `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md` | Your filters (editable) |
| `ddrs-bulk-usage/tests-ddrs/design/scope-inventory.md` | Inventory from rate plan (**read-only**) |
| `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json` | Compiled plan (**avoid hand-edits**) |
| `ddrs-bulk-usage/tests-ddrs/design/suites-draft.md` | Suite table for review |
| `ddrs-bulk-usage/tests-ddrs/design/compose-report.md` | Compose summary: suites, row counts |
| `ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx` | **Ready input workbook** for validate/run |
| `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/<family>/` | Runner families (json + tpl after discover/merge) |
| `ddrs-bulk-usage/handoff.md` | Short handoff for promote/run |

### Input workbook columns (compose)

Typical **input** row fields (bulk v2 schema):

| Column | Role |
|--------|------|
| `TC ID` | Case id in Allure |
| `USAGE TYPE` | Variant from `family.json` |
| `B` | Called/calling party by direction; for party AVPs in template — **digits only** (compose strips `+`, drops alphabetic costcodes for intl) |
| `CALLING NUMBER`, `IMSI` | Subscriber / IMSI |
| `DURATION` | Seconds (voice) or volume (data) |
| `RG` | Rating group when needed |
| `EVENT TYPE` | From design when used |
| `EVENT COST ER` | Expected cost when the ER recipe provides it |

**Output** columns (`STATUS`, `ERROR DESC`, `SESSION ID`, `BUCKET`, `EVENT COST AR`, `TC STATUS`) are **not** filled by compose — the run writes them in **`.result.xlsx`**.

### Agent rules (review)

- Compose does not run without **`--approve-scope`**.
- If executable rows **> 200**, compose needs **`--row-selection full`** or **`shorten`** (see filters).
- Nothing is copied to canonical `tests-ddrs/` without explicit **promote**.

---

## 2. Filters and ER intent — `ddrs-bulk-rating-scope` skill

Filters limit **which design rows** become bulk xlsx rows. **EVENT COST ER** comes from the recipe (compose strategy + parameters), not manual Excel.

### Where QA edits

`ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md` — only:

- **`## QA intent — scope`** — prose: what is in/out of bulk
- **`## QA intent — ER`** + `### <suite_id>` — prose: how to compute or source ER

Sections **`## Event types`** … **`## Per suite overrides`** and **`## Compiled metadata`** are written by the **agent** after translating intent. QA does not edit them.

Reference: `scope-inventory.md`. Layers: [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md).

### Intent compile — part of `/ddrs-compose-bulk-workbook`

No separate slash. In the same **`/ddrs-compose-bulk-workbook`** run, after QA prose in **QA intent**, the agent runs: `show-qa-intent` → translation table in chat → `apply-compiled` → `preview-er-sample` → confirmation → `stamp-compiled-metadata` → `scope-preview` → compose.

If intent changed, the agent rebuilds compiled sections **in that same compose run** (`filters-validate` warning, not a separate scenario).

### Compiled layers (agent)

| Layer | MD sections | Question |
|-------|-------------|----------|
| **1 — Horizontal scope** | Event types, Rate plans, Event classes, Charge segments, global row filters | What enters bulk at all? |
| **2 — Per-suite sampling** | `sampling_preset`, `band_*`, **`max_rows`** | How many rows in xlsx? |
| **2b — ER recipe** | `er_preset`, `er_strategy`, `scaling_units_divisor`, `costing_rule_match`, … | How to fill **EVENT COST ER** |

- Executable keys live under **`## Per suite overrides`**; prose only in **QA intent**.
- **`max_rows`** — hard cap for the runner; omit for full matrix (e.g. intl).

### Typical layer-2 keys (per suite)

| Key | Effect |
|-----|--------|
| `sampling_preset` | Built-in sampling preset (see example MD) |
| `cost_groups_allow` / `band_allow_patterns` | Explicit allow lists |
| `max_rows` | Max rows in that suite workbook |

### Order (single `/ddrs-compose-bulk-workbook`)

1. Rate plan + `init-filters` if needed.
2. QA writes **`## QA intent`** (prose).
3. Agent: `discover-suites` → intent compile → `scope-preview --qa-checklist` → `filters-validate`.
4. Chat confirmation → `compose-suites --approve-scope` → validate workbooks.

**`--row-selection` on compose** (not layer 1/2):

| Value | Meaning |
|-------|---------|
| *(omitted)* | As in MD; blocks compose if rows > threshold (~200) until you pick full/shorten |
| **`full`** | Keep `max_rows` from MD; confirm large suites |
| **`shorten`** | Cap with `shorten_cap` where MD has no stricter `max_rows` |

Optional: `persist-compose-policy` / `compose-suites --save-compose-policy`.

---

## 3. Project Seagull and OCS adapt — `/ddrs-adapt-template`

Skill **`ddrs-adapt-template`**. Use when reference templates **do not match** your OCS: AVPs, `Service-Context-Id`, `Origin-Host`/`Realm`, CCR sequence, Result-Code 5xxx.

Compose does **not** replace this step for Diameter constants.

### When to call

- After discover/compose if sandbox **`family.json` → `values`** are empty (greenfield without brownfield merge).
- After a failed run: OCS rejected CCR or rating mismatch — use a **rejected** or **successful** usage log as new reference.
- Before a large run if reference `scenario.xml.tpl` was never captured from **your** OCS.

### Inputs (from you)

| Parameter | Description |
|-----------|-------------|
| **Family** | Folder name: `voice-domestic`, `voice-international`, `voice-roaming`, `data`, `sms`, … |
| **Reference trace** | Seagull log of **one successful** usage on **your** OCS (CCR-I/U/T for voice/data; CCR-E for sms) |
| **Variant** | Which `usage_types` / variant in `family.json` matches the log |

**Family folder** (agent read/write):

| Stage | Path |
|-------|------|
| Sandbox work | `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/<family>/` |
| After promote | `tests-ddrs/shared-ddrs/bulk/<family>/` |

Files: `family.json`, `scenario.xml.tpl`, `conf.client.xml.tpl`, `dictionary.xml` (or shared `bulk/dictionary.xml`).

### Agent steps (skill)

1. **Decode log** — `ddrs_decode` from `tools/ddrs/ddrs.pyz` + `dictionary.xml` → AVP tree per command.
2. **Compare to `scenario.xml.tpl`** — per CCR order; if `CC-Request-Type` sequence mismatches (voice/data: 1,2,3; sms: 4) — **stop**, fix sequence first.
3. **Diff table** for you:

   | Group | Action |
   |-------|--------|
   | **Add** | AVP in reference, missing in tpl |
   | **Change** | Value differs (project constants → `family.json` `values` + `@@NAME@@`) |
   | **Remove candidate** | AVP only in tpl — remove only if you agree |

   Session-specific values stay **tokens** (`@@MSISDN@@`, `@@CALLED_PARTY@@`, …); do not copy real MSISDN/IMSI from the log.

4. **Edits after your confirmation** — only agreed diff rows.
5. **Check** — `ddrs.pyz validate` (whole family in repo) and `run --dry-run` on a workbook for that family.

### Runner tokens (do not hardcode from log)

| Token | Workbook source |
|-------|-----------------|
| `MSISDN` | `CALLING NUMBER` |
| `CALLING_PARTY`, `CALLED_PARTY` | `CALLING NUMBER` and `B` (swap when `mt: true` in `family.json`) |
| `IMSI` | `IMSI` |
| `CC_TIME` | `DURATION` (voice) |
| `OCTETS_*` | `DURATION` / data fields |
| `RATING_GROUP` | `RG` or `values.RATING_GROUP` |
| `SESSION_ID`, `DESTINATION_*`, timestamps | runner computes from env/profile |

Project constants (e.g. `Service-Context-Id`) — in **`variants.<name>.values`**, as `@@UPPER_CASE@@` in tpl.

### Edit constraints (skill)

- Do not change CCR count or order in `<traffic>`.
- Voice: keep `@@CC_TIME@@`; data: `@@OCTETS_T_TOTAL@@`.
- In `family.json` only `kind`, `mt`, `variants`; in variant — `usage_types`, `values`.
- New variant — unique `[a-z0-9-]+`, no `usage_types` overlap with other families.

### Adapt output

- Updated **`scenario.xml.tpl`**, **`family.json`** if needed, rarely `conf.client.xml.tpl`.
- Optional handoff: `ddrs-bulk-usage/tests-ddrs/design/adapt-template-handoff.md` after `family-propose`.

Repeat if OCS returns 5xxx again — prefer reference from the **actual** rejected CCR.

---

## 4. Local run — `/ddrs-run-bulk-workbook`

### Inputs

| Parameter | When the agent asks |
|-----------|---------------------|
| **Workbook** | `*.xlsx` from `tests-ddrs/input/` or `ddrs-bulk-usage/tests-ddrs/input/` (not `.result.xlsx`) |
| **Env** | file from `environment-configuration/*.json` |
| **Seagull** | only for **real** run (not dry-run) |

Slash examples:

```text
/ddrs-run-bulk-workbook
/ddrs-run-bulk-workbook voice-mt.xlsx
/ddrs-run-bulk-workbook sandbox international-voice.xlsx
/ddrs-run-bulk-workbook fre-numbers-voice.xlsx dry only
```

### Flow

1. Check `tools/ddrs/ddrs.pyz` and (for live) Seagull.
2. **`validate`** — workbook schema and families.
3. **`run --dry-run`** — render scenarios, **no** OCS traffic (unless you skip dry).
4. **`run`** with `--seagull` — real usages on OCS (chat confirmation).

**`--project`:**

- Workbook in `tests-ddrs/input/` → **`--project` not needed**.
- Sandbox workbook → `--project ddrs-bulk-usage/tests-ddrs`.

Promoted example:

```bash
python tools/ddrs/ddrs.pyz run tests-ddrs/input/<book>.xlsx \
  --env environment-configuration/<env>.json \
  --seagull "C:/path/to/seagull.exe"
```

Sandbox example:

```bash
python tools/ddrs/ddrs.pyz run ddrs-bulk-usage/tests-ddrs/input/<book>.xlsx \
  --project ddrs-bulk-usage/tests-ddrs \
  --env environment-configuration/<env>.json \
  --seagull "C:/path/to/seagull.exe"
```

### Run outputs

| Artifact | Path |
|----------|------|
| **Result workbook** | next to input: `<book>.result.xlsx` |
| **Allure** | `<input-dir>/ddrs-results/<timestamp>/allure-results/` |

**`.result.xlsx`** output columns per row include:

| Column | Meaning |
|--------|---------|
| `STATUS` | Usage creation / stages |
| `ERROR DESC` | Runner/OCS error text |
| `SESSION ID` | Diameter session |
| `BUCKET` | Bucket on success |
| `EVENT COST AR` | Actual cost (ECA) |
| `EVENT COST AR (ND)` | When present |
| `TC STATUS` | PASSED / FAILED for the case |

The agent summarizes FAILED rows by `TC ID`, `TC STATUS`, `ERROR DESC`.

**Seagull:** if IDE shows `exit 255` / no log — run the same command in a **local PowerShell/cmd** shell.

---

## 5. Promote to canonical

Only when explicitly asked:

1. Review `ddrs-bulk-usage/handoff.md` and `compose-report.md`.
2. `validate` sandbox books.
3. Copy approved `input/`, `shared-ddrs/`, optionally `design/` → `tests-ddrs/`.

Handoff template: [handoff.template.md](handoff.template.md).

---

## 6. Common issues

| Symptom | Action |
|---------|--------|
| Validate: `B must be digits` | Re-compose; fix alphabetic B or suite mapping |
| Too many rows | Layer 2: `max_rows`, presets; on compose use `shorten` |
| OCS 5xxx / wrong rating | `/ddrs-adapt-template` with log from **your** OCS |
| Wrong calling/called (MT/MO) | Check suite in `suites-draft` / discover; fix compose mapping in package if needed |
| Empty `values` in family | Brownfield merge from canonical or adapt-template |
| Seagull 255 | Local console, `--seagull` path, full Seagull distribution |

---

## See also

- [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md) — **data sources A/B/C/D**, Mermaid, commands, QA questions
- [README.md](../README.md) — install, skill list, safety
- [AGENT-DESIGN.md](AGENT-DESIGN.md) — package developer architecture
- [tools/compose/README.md](../tools/compose/README.md) — `ddrs_compose` CLI