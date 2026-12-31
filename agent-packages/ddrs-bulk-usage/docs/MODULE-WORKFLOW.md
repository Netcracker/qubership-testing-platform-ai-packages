# DDRS bulk — how the module works

Detailed workflow for compose, filters, Seagull adapt, subscribers, validate/run, and promote.  
**Short “how to use” guide:** [user-guide.md](user-guide.md). **Diagrams + CLI index:** [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md). **Package
architecture:** [AGENT-DESIGN.md](AGENT-DESIGN.md).

---

## Slash commands and agent model

The QA user invokes **slash commands**; the agent runs `python -m ddrs_compose` and `tools/ddrs/ddrs.pyz`. Manual CLI is optional
([tools/compose/README.md](../tools/compose/README.md)).

| Slash | Purpose |
|-------|---------|
| **`/ddrs-compose-bulk-workbook`** | Rate plan → QA intent → discover → **input `*.xlsx`** |
| **`/ddrs-adapt-template`** | **Seagull templates + `family.json`** for your OCS |
| **`/ddrs-apply-subscribers`** | Patch subscriber columns (`subscriber-bindings.json`) |
| **`/ddrs-run-bulk-workbook`** | validate → dry-run → run, Allure, `.result.xlsx` |

Filter rules live inside compose (`ddrs-bulk-rating-scope` skill) — no separate slash.

---

## Workbook generation — `/ddrs-compose-bulk-workbook`

### Inputs (from you)

| Parameter | Required | Description |
|-----------|----------|-------------|
| **`Rate_plan_Configuration_*.xlsx`** | **Yes** | Rating design (Costcode, RatingElement, Costingrules, …). Path in repository or attachment |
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
| **C — QA matrix** | xlsx with sections and price column | `discover-suites --catalog` → **`qa-catalog-section`** profiles (copy rows/ER). **Not** automatic; legacy `Rating catalog TC's` is **not** required in repository | You have a ready TC matrix |
| **D — Ready workbook** | Built xlsx | Skip compose → `ddrs.pyz validate` / `/ddrs-run-bulk-workbook` | Regression, import, external plan |

**Note:** `EventTypeDefinition` supplies **product scope names** (Mobile Voice, …). Workbook columns **`USAGE TYPE`** / **`EVENT TYPE`** come from the
suite **ER profile** (`Voice MT`, `Voice`, …) for the runner; they are not a direct copy of a catalog cell. Details:
[MODULE-OVERVIEW.md](MODULE-OVERVIEW.md).

### Pipeline

```text
Rate plan (required) + optional EventTypeDefinition / optional --catalog QA matrix
  → init-filters → QA: ## QA intent (prose)
  → discover-suites --rate-plan --force   → plan, suites-draft, family blueprints
  → agent: compile intent → scope-preview --qa-checklist → filters-validate
  → **STOP turn 1:** QA questions (suites, ER samples, **approve scope?**, full/shorten if rows are more than the threshold)
  → **turn 2 after yes:** compose-suites --approve-scope → input/*.xlsx → validate
```

Full diagram with adapt/run/promote: [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md) (Mermaid).

- **Discover (A)** derives suites from **rate plan structure**, not from canonical `family.json`. Writes **`ddrs-project.json`**,

- **`suites-draft.md`**, draft **`shared-ddrs/bulk/<suite>/family.json`**, merges tpl/XML from canonical when brownfield.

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
| `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/<family>/` | Runner families (JSON + tpl after discover/merge) |
| `ddrs-bulk-usage/handoff.md` | Short handoff for promote/run |

### Input workbook columns (compose)

Typical **input** row fields (bulk v2 schema):

| Column | Role |
|--------|------|
| `TC ID` | Case ID in Allure |
| `USAGE TYPE` | Variant from `family.json` |
| `B` | Called/calling party by direction; for party AVPs in template — **digits only** (compose strips `+`, drops alphabetic costcodes for intl) |
| `CALLING NUMBER`, `IMSI` | Subscriber / IMSI |
| `DURATION` | Seconds (voice) or volume (data) |
| `RG` | Rating group when needed |
| `EVENT TYPE` | From design when used |
| `EVENT COST ER` | Expected cost when the ER recipe provides it |

**Output** columns (`STATUS`, `ERROR DESC`, `SESSION ID`, `BUCKET`, `EVENT COST AR`, `TC STATUS`) are **not** filled by compose — the run writes them
in **`.result.xlsx`**.

### Subscriber bindings (compose loop + manual apply)

**Default compose cycle** (`compose-suites` / `compose-suite` / `discover-suites --compose`):

1. Compose writes subscriber columns from the sandbox plan / rate plan.

1. If `ddrs-bulk-usage/tests-ddrs/design/subscriber-bindings.json` exists and has any `calling_number` / `imsi` / `account_number` (in `default` or
`workbooks`), those values are **applied to the workbooks just composed** (without clearing result columns).

1. The bindings file is **updated from the final xlsx**: by default only empty fields are filled and manual values
survive a re-compose; `--subscriber-bindings-sync-mode overwrite` mirrors the xlsx instead. `compose-manifest.json` / handoff list `subscriber_bindings_path`,
`subscriber_bindings_applied`, `subscriber_bindings_synced`.

Opt out is agent-only (translated from chat). Example: [subscriber-bindings.example.json](subscriber-bindings.example.json). Optional per-workbook
**`locked`: true**; `_meta.last_synced_from_compose` on sync.

**After compose:** customer recreated in TDM → **`/ddrs-apply-subscribers`**, not full re-compose.

### Agent rules (compose)

- Compose does not run without **`--approve-scope`** on the CLI **and** explicit scope approval **in chat** first.

- Default **two turns**: checklist before compose; same-turn compose only if the user message already approves scope and row policy.

- If executable rows are **more than** the threshold (200), the agent must ask **full** or **shorten** — do not default to `full`. The rule lives in the ddrs-bulk-rating-scope skill.

- Nothing is copied to canonical `tests-ddrs/` without explicit **promote**.

---

## Filters and ER intent — `ddrs-bulk-rating-scope`

Filters limit **which design rows** become bulk xlsx rows. **EVENT COST ER** comes from the recipe (compose strategy + parameters), not manual Excel.

### Where QA edits

`ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md` — only:

- **`## QA intent — scope`** — prose: what is in/out of bulk

- **`## QA intent — ER`** + `### <suite_id>` — prose: how to compute or source ER

Sections **`## Event types`** … **`## Per suite overrides`** and **`## Compiled metadata`** are written by the **agent** after translating intent. QA
does not edit them.

Reference: `scope-inventory.md`. Layers: [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md).  
**ER formula:** [ER-RECIPE-REFERENCE.md](ER-RECIPE-REFERENCE.md).

### Intent compile — part of `/ddrs-compose-bulk-workbook`

After QA prose in **QA intent**, the agent runs: `show-qa-intent` → translation table → `apply-compiled` → `preview-er-sample` → confirmation →
`stamp-compiled-metadata` → `scope-preview` → compose.

### Compiled layers (agent)

| Layer | MD sections | Question |
|-------|-------------|----------|
| **1 — Horizontal scope** | Event types, Rate plans, Event classes, Charge segments, global row filters | What enters bulk at all? |
| **2 — Per-suite sampling** | `sampling_preset`, `band_*`, **`max_rows`** | How many rows in xlsx? |
| **2b — ER recipe** | `er_preset`, `er_strategy`, `scaling_units_divisor`, `costing_rule_match`, … | How to fill **EVENT COST ER** |

### `--row-selection` on compose

| Value | Meaning |
|-------|---------|
| *(omitted)* | As in MD; blocks compose if rows > threshold (~200) until you pick full/shorten |
| **`full`** | Keep `max_rows` from MD; confirm large suites |
| **`shorten`** | Cap with `shorten_cap` where MD has no stricter `max_rows` |

---

## Project Seagull and OCS adapt — `/ddrs-adapt-template`

Use when reference templates **do not match** your OCS: AVPs, `Service-Context-Id`, `Origin-Host`/`Realm`, CCR sequence, Result-Code 5xxx.

Compose does **not** replace this step for Diameter constants.

### When to call

- After discover/compose if sandbox **`family.json` → `values`** are empty (greenfield without brownfield merge).

- After a failed run: OCS rejected CCR or rating mismatch — use a **rejected** or **successful** usage log as new reference.

- Before a large run if reference `scenario.xml.tpl` was never captured from **your** OCS.

### Inputs

| Parameter | Description |
|-----------|-------------|
| **Family** | Folder name: `voice-domestic`, `voice-international`, `voice-roaming`, `data`, `sms`, … |
| **Reference trace** | Seagull log (path or chat attachment), **or** a folder of decoded step XML (`format=steps`) |
| **Variant** | Which `usage_types` / variant in `family.json` matches the log |

**Paths:** sandbox `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/<family>/`; after promote `tests-ddrs/shared-ddrs/bulk/<family>/`.

### Decode and verify (no pyz required for adapt)

1. **Decode** (when user gave a log): `log_to_xml.py` from installed **seagull-diameter-convert-logs** (`--format steps`, family `dictionary.xml`) →

1. `ddrs-bulk-usage/temp/adapt-…/`. **Seagull.exe is not used.**

1. **Diff** reference XML vs `scenario.xml.tpl`; user confirms the table; agent edits tpl + `family.json`.

1. **Minimum check:** `lint_bulk_family.py` on the family folder (stdlib, ships with adapt skill).

1. **Full check (optional):** `ddrs.pyz validate` + `run --dry-run` when `tools/ddrs/ddrs.pyz` exists in the repository.

Smoke checklist: [docs/qa/adapt-smoke.md](qa/adapt-smoke.md).

### Runner tokens (do not hardcode from log)

| Token | Workbook source |
|-------|-----------------|
| `MSISDN` | `CALLING NUMBER` |
| `CALLING_PARTY`, `CALLED_PARTY` | `CALLING NUMBER` and `B` (swap when `mt: true`) |
| `IMSI` | `IMSI` |
| `CC_TIME` | `DURATION` (voice) |

Project constants — in **`variants.<name>.values`**, as `@@UPPER_CASE@@` in tpl.

---

## Local run — `/ddrs-run-bulk-workbook`

### Flow

1. Check `tools/ddrs/ddrs.pyz` and (for live) Seagull.

1. **`validate`** — workbook schema and families.

1. **`run --dry-run`** — render scenarios, **no** OCS traffic.

1. **`run`** with `--seagull` — real usages on OCS (chat confirmation).

**`--project`:** sandbox workbook → `--project ddrs-bulk-usage/tests-ddrs`; canonical `tests-ddrs/input/` → omit `--project`.

### Run outputs

| Artifact | Path |
|----------|------|
| **Result workbook** | next to input: `<workbook>.result.xlsx` |
| **Allure** | `<input-dir>/ddrs-results/<timestamp>/allure-results/` |

**`.result.xlsx`** includes `STATUS`, `ERROR DESC`, `SESSION ID`, `BUCKET`, `EVENT COST AR`, `TC STATUS`.

---

## Promote to canonical

Only when explicitly asked:

1. Review `ddrs-bulk-usage/handoff.md` and `compose-report.md`.

1. `validate` sandbox books.

1. Copy approved `input/`, `shared-ddrs/`, optionally `design/` → `tests-ddrs/`.

Handoff template: [handoff.template.md](handoff.template.md).

---

## Common issues

| Symptom | Action |
|---------|--------|
| Validate: `B must be digits` | Re-compose; fix alphabetic B or suite mapping |
| Too many rows | Layer 2: `max_rows`, presets; on compose use `shorten` |
| OCS 5xxx / wrong rating | `/ddrs-adapt-template` with log from **your** OCS |
| Stale MSISDN after TDM recreate | `/ddrs-apply-subscribers` |
| Empty `values` in family | Brownfield merge from canonical or adapt-template |
| Seagull 255 | Local console, `--seagull` path, full Seagull distribution |
