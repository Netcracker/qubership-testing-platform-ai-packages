# Agent design: DDRS bulk workbook (case assembly + local run)

> **Status:** v1 — design-in → xlsx-out. **Required user input:** configuration workbook `Rate_plan_Configuration_*.xlsx` (§2.1).
**`ddrs-project.json` is not input** — it is a **compiled plan** after `discover-suites` in the sandbox (`ddrs-bulk-usage/tests-ddrs/design/`),
optionally promoted to `tests-ddrs/`. Pipeline: rate plan → discover → agree on `suites-draft.md` → `compose-suite(s)` → `validate`. ER is a **named
strategy** in compiled `er_profiles`, not hardcoded per family folder.
> **Package repository:** `agent-packages/ddrs-bulk-usage` in the QTP AI packages monorepo.
> **Related repositories:** `atp3-ddrs-runner` (`ddrs.pyz`), the customer **test repository** (sandbox under `ddrs-bulk-usage/tests-ddrs/`), optional
legacy bulk trees for migration reference only.

---

## 1. Goal and scope

The agent helps a QA engineer **assemble the input Excel bulk-case workbook** for the DDRS runner, **fill expected cost (`EVENT COST ER`)** where
possible from design artifacts, and **run locally** via `tools/ddrs/ddrs.pyz` with environment configuration from the case repository.

| Requirement | Description |
|------------|----------|
| xlsx assembly | Rows = usage scenarios; before run, result columns (`STATUS`, `EVENT COST AR`, `TC STATUS`, …) are empty; the agent fills input fields, including `EVENT COST ER` where applicable |
| Local DDRS | `python tools/ddrs/ddrs.pyz` (artifact from **atp3-ddrs-runner**, placed in the run project); `--env` → file from `environment-configuration/` |
| Project specifics | Parameters from **user inputs** (§2) and from the **compiled plan** (§2.1.2 / §7); not baked into skills |

### 1.1 Agent surface: four commands

In the **final** `ddrs-bulk-usage` package for QA there are **four** user-facing commands. Everything else is internal logic or separate
 tasks outside this set.

| # | Skill / slash | Purpose |
|---|----------------|------------|
| 1 | **`/ddrs-compose-bulk-workbook`** (`ddrs-compose-bulk-workbook`) | User invokes the **slash command**; the agent writes input xlsx in the sandbox, computes ER per agreed recipe, and runs **`validate`** itself. Python CLI `tools/compose` is for the agent only, not for the user. |
| 2 | **`/ddrs-run-bulk-workbook`** (`ddrs-run-bulk-workbook`) | Slash command: agent **validate** → dry-run → run `ddrs.pyz` + Seagull after confirmation; parse `.result.xlsx` |
| 3 | **`/ddrs-adapt-template`** (`ddrs-adapt-template`) | Adapt the bulk family templates to a project OCS from a captured usage (Seagull log or decoded XML). A separate task, not a bulk-workbook step. |
| 4 | **`/ddrs-apply-subscribers`** (`ddrs-apply-subscribers`) | Patch subscriber fields in composed sandbox input workbooks after a customer recreate. |

**Migration done:** the three skills of the source repository (`ddrs-build-workbook`, `ddrs-run-local`,
`ddrs-adapt-template`) became the package skills above: assembly merged into
**`ddrs-compose-bulk-workbook`** (matrix + design/rate plan + §2); the run skill renamed to **`ddrs-run-bulk-workbook`** (behavior unchanged). The deprecated `ddrs-build-workbook` and `ddrs-run-local` are removed; their texts live in [docs/deprecated/](deprecated/).
`ddrs-adapt-template` is **not** a third “bulk workbook agent command”; it remains a separate task for OCS template tuning (same package, different
trigger).

### 1.2 Skill text: no project names

In **`SKILL.md`, package readme, triggers, and command examples** for the agent:

- **No** operator, customer, or internal repository names (`Zain`, `zain-tests`, …).

- **No** baked-in countries or catalogs (`Saudi Arabia`, `Zain Rating Catalogue`, …) — only in **user input**, in the **compiled plan** (§2.1.2), or

- **this design document** as reference.

- ER profile names in skills are **neutral** (`rate-plan-intl-voice-pulse-v1`, `matrix-er-copy`, …), not `zain-*`.

- Path examples: canonical read `tests-ddrs/…`; **compose outputs** — `ddrs-bulk-usage/tests-ddrs/…` (§3.5).

Project specifics are **read from the test repository** the user opened and from files they attached.

> **Note on `Rating catalog TC's.xlsx`:** this file **may be absent** in the ATP3 repository. It existed as a **manual reference and inspiration
source**: people sketched example cases from it (columns, TC ID, B/DURATION/ER combinations) that later landed in target workbooks such as
`international-voice.xlsx` / `tests-ddrs/input/*.xlsx`. The agent **does not have to** search for this catalog in the project; `catalog-section`
profiles are enabled only if the user **explicitly** pointed to their QA catalog or price matrix. See §5.1 and §2.

**Out of scope for the first implementation (but accounted for in design):**

- Mandatory presence of `Rating catalog TC's.xlsx` in the test repository.

- **Full** automatic materialization of `scenario.xml.tpl` and Seagull templates without OCS (**draft** `family.json` and suite catalog — in

- compose/discovery scope; **adaptation** — `ddrs-adapt-template`).

- **seagull-diameter-scenarios** package (authoring single scenarios from traffic capture) — see §8; it does not replace bulk DDRS.

- Legacy runner `bulk-runner.js` in older test repos — knowledge source only; target path — **schema v2 + `ddrs.pyz`**.

- Mandatory **case list**, **ER formula design**, or `build-*.js` scripts — see §2.

---

## 2. Agent inputs (contract with the user)

The agent and skills rely only on **agreed inputs**. Below: what already exists in the ATP3 repository, **what the user usually brings**, what is
**optional**, what the agent **asks and proposes**, and what **must not be required**.

### 2.1 What the user almost always provides (expected design)

| Input | Expectation | Role |
|-------|----------|------|
| **Rating design workbook** in the spirit of `Rate_plan_Configuration_*.xlsx` | **Yes** — main case-assembly artifact | Sheets Costcode, CrossReferrence, RatingElement, Costingrules, etc.: **rows** (`B`, band, rate) and ER **ingredients** (no ER column) |

The user specifies the **path** (in repository, attachment, `tests-ddrs/design/…`). The agent **does not** replace this file and **does not** have to search
the whole disk without direction.

Workbook rows for DDRS are **assembled by the agent from** this design (§2.3); a ready-made case list from the user is **not required**.

### 2.1.2 Compiled plan (`ddrs-project.json`) — not input

The user **does not bring** `ddrs-project.json` and **does not have to** know it.

| Stage | What happens |
|------|----------------|
| Input | Only design workbook (§2.1) + §2.4 options |
| `discover-suites --rate-plan …` | Deterministic **compile**: event types → `suites[]`, `design_filter`, `er_profiles`, xlsx paths, sandbox `family.json` |
| Human artifact | `suites-draft.md` (suite table) |
| Compose artifact | `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json` |
| Promote (optional) | Copy of plan to `tests-ddrs/ddrs-project.json` after explicit “promote” |

`compose-suite` reads the **sandbox plan first** (if present), otherwise the promoted file. Without discover, compose reports: run discover with rate
plan.

### 2.1.1 ER formula design — not mandatory

The user **may not attach** a separate “how to compute ER” file (Markdown, `ddrs-project.json`, Confluence description, …).

Then the agent:

1. **First** asks whether the team has a formula description / ER profile.

1. If not — **proposes an option** from the **package recipe catalog** (neutral name, see §6) with **ER preview** on 2–3 rows from the supplied rate
plan; parameters (`source_country`, divisor, …) come from project config or questions, not from skill text.

1. Waits for **confirmation** or edits (including `scaling_units_divisor` if unset).

1. **Does not** apply ER calculation silently without an agreed recipe.

If the user **did** provide design with a formula — the agent follows it (after completeness check); the duplicate question can be shortened.

### 2.2 Already in the test repository (DDRS contract, not “input every assembly”)

Usually already in the run project repository; the agent **reads** them, does not ask to “bring from scratch” on every task:

| Artifact | Purpose |
|----------|------------|
| `tools/ddrs/ddrs.pyz` | validate, template, run |
| `tests-ddrs/shared-ddrs/bulk/*` | families, `USAGE TYPE`, Seagull templates |
| `tests-ddrs/shared-ddrs/ddrs-profile.json` | Session-Id, ECA timing (**not** ER) |
| `environment-configuration/…` | OCS/ECA (locally — hardcode template) |
| `tests-ddrs/input/*.xlsx` | ready workbooks (optional — format sample) |

### 2.3 Case composition: agent does by default

**The agent composes workbook rows** from the **rate plan** (§2.1) unless the user brought a ready matrix. Typical scenario (international voice and
analogs):

- costcode → prefixes `B`, band, charge rate from design workbook;

- registered **`USAGE TYPE`** in `family.json`;

- after ER recipe agreement (§2.1.1): `DURATION` (pulse), `TC ID`, **ER** calculation.

The user **does not have to** provide a case list upfront. Scope limits are **optional** (§2.4).

Writing xlsx requires **subscribers** (TDM, defaults, or questions) and an **agreed** ER method (user formula or agent proposal).

### 2.4 User may additionally provide (all optional)

| Input | When useful | What the agent does |
|-------|---------------|------------------|
| **Design / ER formula description** | Team has internal standard | Use as recipe; targeted questions for gaps |
| **Ready matrix / xlsx / CSV** with rows (often already with `EVENT COST ER`) | Import someone else's plan | Branch **`ddrs-compose-bulk-workbook`**: copy matrix, no generation from rate plan |
| **Explicit scope** (countries, prefixes, TC ID, …) | Narrow coverage | Filters generation from rate plan |
| **Chat task** (scope: countries, prefixes, …) | Refinement without matrix | Scope for §2.3 |
| **Subscribers** | No TDM/defaults | Ask or TDM |
| **Ready input workbook** | Augmentation | Do not overwrite output columns |
| **Seagull, env, book for run** | Local run | § `ddrs-run-local` |

### 2.5 Ask / propose (agent initiative)

- **ER recipe**, if formula not set after rate plan (§2.1.1): propose project default + preview; do not compute ER without “yes”.

- **Suite catalog** from rate plan (§5.3): draft `suites` / list in chat — **before** choosing which suite to write xlsx for.

- **Case scope**, if rate plan coverage is wide: agree row plan before writing xlsx.

- **`bulk-rating-filters.md`** (sandbox `design/`): **sole** scope and row-sampling source for the agent (rate plan + MD; no separate QA matrix). Two

- layers: [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md); example: [bulk-rating-filters.example.md](bulk-rating-filters.example.md).

- Layer 2: `sampling_preset`, patterns, `max_rows` (runner cap). Compose/preview: `sampling_presets.py`, `row_filter.py`. Skill

- **`ddrs-bulk-rating-scope`**.

- **`EVENT COST ER`** values if calculation is impossible even after recipe agreement.

- **`scaling_units_divisor`** (or binding) if not in rate plan or formula design.

- **Version / path** of design workbook if repository has several deliveries.

- **Own QA catalog** (xlsx with price column) — only if the user **themselves** added a file and specified the path (not legacy `Rating catalog

- TC's.xlsx` by default).

- **Plan confirmation** for rows before writing xlsx (as in current skills).

- **Confirmation** of real run on OCS.

The agent **does not invent** ER: either a source from the tables below, or the user's answer.

### 2.6 Must not require (reference or option only)

| What | Why |
|-----|--------|
| **`build-int-voice-input.js`**, `build-fre-numbers-input.js`, `build-data-input.js`, and any **`build-*.js`** | Local helpers in legacy test repos; **not** part of `ddrs.pyz` or the ATP3 test contract |
| Running **`node build-…`** as mandatory agent step | Depends on Node/SheetJS and foreign code in case repository |
| **`Rating catalog TC's.xlsx`** | Inspiration reference; may be absent in run repository (§5.1) |
| **`ddrs-project.json` before first discover** | Not required; file appears as **discover output** (§2.1.2); promote to `tests-ddrs/` optional |
| **`ER-FROM-DESIGN-WORKBOOK.md`** | Human doc; useful but not mandatory — rate plan + user parameters suffice |
| **User ER calculation script** | Not **required**. If the user **offers** a helper script/utility: agent may call **once** after explicit consent with caveat it is **not** carried into package standard; prefer moving logic to **shared package module** (Python + tests) |

**Legacy scripts** are used during **agent development** as **golden / specification** (expected ER), but **not** as runtime dependency for QA in ATP3
repository.

### 2.7 Where **case rows** come from

```text
A) User provided ready matrix / input xlsx with rows?
   → yes: use it (`ddrs-compose-bulk-workbook`, matrix branch)

B) Otherwise: **suite discovery** (§5.3) when scope unclear → choose suite → rows from rate plan + `family.json` + scope (§2.4)

C) Show row plan → confirmation → write xlsx
```

### 2.8 Where ER comes from (no mandatory script)

```text
1) Ready matrix with EVENT COST ER column?
   → copy (matrix-only)

2) User provided ER formula design?
   → compute per package module (after completeness check)

3) Only rate plan (§2.1), no formula?
   → ask; propose recipe (§2.1.1, §6); compute after confirmation

4) User QA-xlsx + catalog-section?
   → copy price to ER

5) User calculation script?
   → optional, with confirmation

6) Otherwise: do not invent; ER per row or parameters from user
```

Seagull and bulk templates **do not** define ER formula or source (calculation — §6; run — §8).

### 2.9 Summary

| Class | Examples |
|-------|---------|
| **Expected from user** | design workbook like `Rate_plan_Configuration` (+ path) |
| **Optional from user** | ER formula design, matrix, scope, subscribers, helper script |
| **Agent does** | **suite discovery** from design (§5.3); rows from rate plan; **proposes** family blueprint and ER recipe if no formula |
| **Run contract** | `ddrs.pyz`, `shared-ddrs/bulk`, env |
| **Reference (do not require)** | `Rating catalog TC's.xlsx`, `build-*.js`, human docs in legacy |

---

## 3. Current state (what already exists)

### 3.1 APM package `ddrs-bulk-usage`

| Skill | Purpose | Gap vs goal |
|-------|------------|---------------------------|
| `ddrs-build-workbook` | Matrix + subscribers | Merge into **`ddrs-compose-bulk-workbook`**; ER only from matrix |
| `ddrs-run-local` | validate → dry-run → run | Rename to **`ddrs-run-bulk-workbook`** |
| `ddrs-adapt-template` | Tune bulk templates for OCS | Outside two commands §1.1 |

Dependency: `tdm-test-data-assistant` (subscribers from TDM) — optional for “data from TDM” scenario.

### 3.2 ATP3 DDRS Runner (`ddrs.pyz`)

- Workbook contract: **schema v2**, 20 columns; `python ddrs.pyz xlsx-template`, `validate`, `run`.

- Mandatory input columns include `EVENT COST ER` (number); empty ER → validation error / `FAILED` on compare.

- After run: **`.result.xlsx`** with `EVENT COST AR`, `TC STATUS` (`PASSED` if AR = ER), Allure per row.

- Documentation: `atp3-ddrs-runner/README.md`, `docs/bulk-pipeline.md`.

### 3.3 Reference ATP3 test repository layout

Typical layout for local bulk:

```text
tools/ddrs/ddrs.pyz
environment-configuration/environment-configuration-template-hardcode.json
tests-ddrs/shared-ddrs/ddrs-profile.json
tests-ddrs/shared-ddrs/bulk/<family>/{family.json, scenario.xml.tpl, conf.client.xml.tpl}
tests-ddrs/input/<workbook>.xlsx
tests-ddrs/ddrs-local.json          # path to seagull.exe, gitignore
tests-ddrs/run-bulk-usage.bat
```

### 3.5 Agent workspace (sandbox, not canonical)

All **generated** compose/discovery/adapt artifacts (drafts) are written to the **agent root** `ddrs-bulk-usage/` (package name), mirroring
`tests-ddrs/`, so production tests are not overwritten. **Do not** put them in shared QA Workplace `output/` — only `ddrs-bulk-usage/temp/` for
scratch (gitignore recommended).

```text
<repo-root>/
  tests-ddrs/                              # canonical (Git, CI); agent reads, does not write without promote
  ddrs-bulk-usage/
    handoff.md                             # what was created, validate/run, promote table
    compose-manifest.json                  # suite, design_tag, paths (opt.)
    temp/                                  # session scratch
    tests-ddrs/                            # mirror §3.3
      design/
      input/                               # one xlsx per suite (see §5.3 discover → compose-suites)
      shared-ddrs/
```

| Action | Path |
|----------|------|
| Read `family.json`, reference input, profile | `tests-ddrs/` |
| Write workbook, draft config, proposal, diff, tpl | `ddrs-bulk-usage/tests-ddrs/` |
| Write to canonical | only after explicit user **promote** |
| `ddrs-local.json`, `run-bulk-usage.bat` | do not copy to sandbox; run reads canonical or env |

Runner resolves `shared-ddrs` upward from workbook directory → workbook only under `…/tests-ddrs/input/`.

**Promote (MVP, manual):** read `handoff.md` → `validate` on sandbox → copy chosen `input/`, `design/`, `shared-ddrs/bulk/` deltas to `tests-ddrs/`.

Package CLI: `--workspace-root ddrs-bulk-usage/tests-ddrs` (default), `--canonical-root tests-ddrs`.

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

### 3.4 Legacy bulk (pre-ATP3 trees)

Manual and semi-automatic case assembly in older test repositories. **Not** part of mandatory ATP3 inputs (§2.6).

| Artifact | Role |
|----------|------|
| `input/international-voice.xlsx` | **Target row shape** for ATP3: ER filled, AR/STATUS/TC STATUS empty before run |
| `Rating catalog TC's.xlsx` | **Legacy reference only** (often absent in ATP3 repository): manual “inspiration matrix” |
| `Rate_plan_Configuration_*.xlsx` | Sample **expected** design workbook (§2.1); ER formula — §2.1.1, §6 |
| `build-int-voice-input.js`, `build-fre-numbers-input.js`, `build-data-input.js` | **Reference only:** local generators; golden for agent development; **do not** run by default |
| `bulk-runner.js` + `run-bulk-usage.bat` | Old runner (Node); not target ATP3 path |

Human design doc: `ER-FROM-DESIGN-WORKBOOK.md` (optional reference; algorithm moves into agent package).

---

## 4. Workbook lifecycle

```mermaid
flowchart LR
  subgraph inputs [Agent inputs]
    Design["Design xlsx\n(rate plan; opt. QA catalog)"]
    Matrix["Opt.: matrix /\nscope from user"]
    Sub["Subscribers\n(MSISDN, IMSI, account)"]
    ProjCfg["compiled plan\nafter discover"]
  end
  subgraph build [Assembly]
    Template["ddrs.pyz xlsx-template"]
    Fill["Fill input columns +\nEVENT COST ER"]
    Val["ddrs.pyz validate"]
  end
  subgraph run [Run — already in runner]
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

### 4.1 Columns (schema v2, target path)

**Before run the agent fills (minimum):**

`TC ID`, `CALLING NUMBER`, `ACCOUNT NUMBER`, `USAGE TYPE`, `EVENT COST ER`, `B`, `IMSI`, `RG`, `DURATION` (+ optionally `ID`, `EVENT TYPE`,
`DIRECTION`, `A`).

**Remain empty before run** (runner fills):

`STATUS`, `ERROR DESC`, `SESSION ID`, `BUCKET`, `EVENT COST AR`, `EVENT COST AR (ND)`, `TC STATUS`.

Example target file: `tests-ddrs/input/international-voice.xlsx` in the customer test repository.

**Write rules:** identifiers as **text** (leading zeros); `EVENT COST ER` — decimal number in sheet currency (SAR), not a “0” placeholder without
agreement.

#### 4.1.1 `EVENT TYPE` and `USAGE TYPE` (two columns, no rename)

In reference output (reference workbooks, schema v2 template) **both** columns are present. Columns are **not renamed**; only **who writes what** in
compose changes.

| Column | For runner | Who fills in compose | Meaning |
|---------|-------------|-------------------------|--------|
| **`USAGE TYPE`** | **Required** — selects `family.json` variant / Seagull template | Agent per suite mapping (`bulk.usage_types`) | Project-configurable **variant synonyms** (may match Event type but need not: intl voice, Voice MT, …) |
| **`EVENT TYPE`** | **Optional** — runner **does not read**, value kept in result | Agent from **shared Event types catalog** (e.g. `EventTypeDefinition_*.xlsx`, sheet `C_EventType` → *Event type name*) | Canonical **product** classification; traceability to design/OCS |

**Link:** one Event type may map to one or more suites/variants; in a row **`EVENT TYPE`** = name from catalog, **`USAGE TYPE`** = value registered in
`family.json` for that row. Allure **names** the case by **`TC ID`**, not Event type; `usage_type` goes to report **parameters** (see
`atp3-ddrs-runner` `ddrs_bulk._case`).

Event types set is assumed **shared across projects**; Event type → `USAGE TYPE` / family mapping — **in project `suites[]` / `ddrs-project.json`**.

### 4.2 After run (already in `ddrs.pyz`)

1. Seagull creates usage per family template (`USAGE TYPE` → variant in `family.json`).

1. Wait for rating → ECA query by account/day.

1. Row gets AR, bucket, `TC STATUS` (compare AR with ER as scaled integer).

Agent on run-local only **explains** result; does not recalculate ER.

---

## 5. Row sources and EVENT COST ER

| Case source | ER from | In ATP3 repository | Implementation today (legacy) |
|-----------------|-----------|-------------|----------------------------|
| QA matrix / CSV / own xlsx | `EVENT COST ER` column | **Yes** — if user **brought** matrix | `ddrs-build-workbook` |
| Composition from rate plan | ER calculation | **Yes** — **default** for target agent | Package module; rows not from user |
| `Rate_plan_Configuration_*.xlsx` | Rows + ER ingredients; calc per agreed formula | **Yes** — **expected** input (§2.1) | Package module; golden legacy JS only in development |
| Ready input workbook (ATP3 sample) | ER already filled | **Yes** — row form reference | `tests-ddrs/input/international-voice.xlsx` and siblings |
| Manual entry | User | **Yes** | `ddrs-build-workbook` |
| `Rating catalog TC's.xlsx` | Catalog sections, **L (Price)** → ER | **No** — file may be absent | Legacy reference only; see §2.6 |

### 5.1 Role of `Rating catalog TC's.xlsx`

- **Not** part of ATP3 test repository contract and **not** mandatory agent input.

- Shows **how humans structured** cases before schema v2 migration: TC names, split by sections (Fre Numbers Voice/Data/SMS), which columns to

- duplicate in bulk input.

- If the project **has no** such file, rows are **assembled by the agent** from rate plan (§2.1–§2.3); user matrix is optional.

- Profile `catalog-section` in `ddrs-project.json` makes sense only when the team **placed** a catalog analogue (not necessarily same name) and set

- path in config.

**Target agent behavior:** by default **row generation** from rate plan + `family.json`; legacy `Rating catalog TC's.xlsx` — not default path.
Optional `ddrs-project.json` — §7 (PROPOSED).

### 5.2 One rate plan — many workbooks: will the agent infer “case sets”?

**Short answer:** from **one** rating design file (rate plan) the agent **does not automatically infer** that several ready files like
`international-voice.xlsx`, `roaming-voice.xlsx`, `sms-usages.xlsx`, `data-usage.xlsx` are needed. Rate plan describes **tariffs and reference data**
(costcode, bands, rates, costing rules), not a **test suite catalog** or “which xlsx covers what”.

**What rate plan gives:** row candidates (prefixes, band, rate, pulse…) **within the chosen usage type** after **ER recipe** and filters.

**What rate plan does not define:**

- how many **separate** workbooks to write in workspace `ddrs-bulk-usage/tests-ddrs/input/`;

- whether rows should have **`USAGE TYPE = Roaming Voice`** vs **`International Voice`** vs **`SMS`** (different bulk families, different CCR,

- different `DURATION`/`B` rules);

- regression coverage (“all countries” vs “smoke 10 prefixes”).

**Where split into multiple files comes from (e.g. customer with international / roaming / sms):**

| Source | Role |
|----------|------|
| **`tests-ddrs/shared-ddrs/bulk/*/family.json`** | Which **`USAGE TYPE`** can run at all; one book is usually **homogeneous** by type (else different Seagull templates and row rules). |
| **User request** | “Build international voice”, “also roaming”, “sms” — one compose call → **one** output xlsx. |
| **`suites` in `ddrs-project.json` (PROPOSED)** | Explicit catalog: filename → `usage_type` + `er_profile` + row rules from rate plan. |
| **Ready examples in `tests-ddrs/input/*.xlsx`** | Reference for **name and coverage** for the team, not mandatory auto-import. |

**Reference repository** example (not for skill text): several input books for different families — `international-voice`, `roaming-voice`,
`sms-usages`, `data-usage`, `fre-numbers-voice` — each with dominant `USAGE TYPE` and its own ER logic.

**Agent behavior (compose):**

1. If user **did not specify** suite — **do not** generate all xlsx “at random”; first **suite discovery** (§5.3): draft suites from design →

1. agreement → then compose **one** chosen suite (or loop over approved list).

1. **One** compose invocation — **one** workbook (as in current `ddrs-build-workbook`: one workbook = one Allure suite).

1. Full set international + roaming + … = **several** compose calls or explicit **`suites` catalog** in `ddrs-project.json` (§7) with loop per suite
(implementation later).

1. Each suite has its own **ER recipe** (§2.1.1): international from rate plan ≠ roaming (other banding/location) ≠ sms (often ER from matrix/fixed) ≠
data (octets, RG).

**Design takeaway:** rate plan is **shared input**; “which test case set in the end” = **intersection** of approved **suites** (§5.3) + **existing or
planned** `family.json` + row/ER recipe **for one dominant `USAGE TYPE` per compose call**. Agent **may** propose suite mosaic from design (as QA did
manually per Cyta rules / QA catalog sheets); **without confirmation** and without runnable family **does not** write a series of xlsx.

### 5.3 Suite discovery → family blueprint → compose

Chain by which the agent **replaces** manual “extract suites from design” before assembling `Rating catalog TC's.xlsx` / several `*-usage.xlsx` in
legacy.

```text
Rate plan (+ opt. QA matrix / rating-spec style rules)
        │
        ▼
  [1] Suite discovery — draft suite catalog
        │
        ▼
  [2] Family blueprint — kind, mt, usage_type, tpl checklist
        │
        ├── family already in repo ──► [4] Compose workbook
        │
        └── greenfield / new suite ──► [3] ddrs-adapt-template (OCS)
                                              │
                                              ▼
                                        [4] Compose workbook
```

#### 5.3.1 What “suite” means in this package

**Suite** — not a rate plan column and **not** necessarily a QA catalog sheet. It is a **logical bulk-case set** with shared rules:

| Dimension | Signals in design / QA catalog | Bulk impact |
|-----------|--------------------------------|-----------------|
| **Transport kind** | Event type / Rate plan (*Voice*, *Data*, *SMS*…) | `family.kind` (`voice` \| `data` \| `sms`), CCR sequence |
| **Context** | Charge Segment (*Non Roaming* / *Roaming*), banding, Cost band (`Home->…`) | national / international / roaming; location AVP |
| **Direction** | Event class `MO Usage` / `MT Usage` | `mt: false` vs **`Voice MT`** (`mt: true`, `B` rule) |
| **Rate plan name** (as in Cyta IF tables) | *Postpaid Roaming Voice Charges* vs *Voice Charges* | different suites for same Event type |

In QA matrices (reference: `Rating catalog TC's.xlsx`) suites often **match sheet name** (`International Voice`, `Roaming Data`, …) or **section**
(`Data`, `Fre Numbers Voice`). **Rate plan** has no such name — agent **builds** suite from field combination above.

Catalog column **`Event type`** (`Voice`, `SMS`, `DATA`) — **row label**, Cyta `Event_type` analogue; **not** equal to bulk `USAGE TYPE`. Mapping
**(kind, context, direction) → `USAGE TYPE`** is part of suite record (as legacy `build-*.js` used one constant for whole output file).

#### 5.3.2 Suite discovery (agent)

**Input:** `Rate_plan_Configuration_*` (§2.1); optional — user QA-xlsx, rating-spec (IF Rate Plan → file), explicit scope.

**Output (artifact):** `ddrs-bulk-usage/tests-ddrs/design/suites-draft.md` or **`suites`** block in draft `ddrs-project.json` (§7) before promote.

For each suite candidate the agent records:

| Field | Meaning |
|------|--------|
| `ID` | Stable key (`voice-intl-mo`, `data-roaming`, …) |
| `design_filter` | Filter on rate plan sheets: rate plan names, charge segment, event class, banding model, cost groups… |
| `bulk.usage_types` | One or more **`USAGE TYPE`** strings (synonyms for one variant) |
| `bulk.kind`, `bulk.mt` | Draft for `family.json` |
| `er_profile` | Reference to `er_profiles` (§7) |
| `workbook.output` | Filename in workspace `…/input/` (after promote — `tests-ddrs/input/`) |
| `bulk_scope` | `in_bulk` \| `out_of_bulk` (B2B, fixed offline, “Other” without tpl — mark, do not silently ignore) |

**Heuristics (guide, not dogma):**

1. Cluster by **unique** combinations (kind × roaming flag × MO/MT) among **active** RatingElement rows.

1. Merge with **existing** `variants.*.usage_types` in `shared-ddrs/bulk/*/family.json` if repository exists.

1. Compare with QA catalog **sheets** if user attached matrix — propose equivalent “International Voice” ↔ such-and-such filter.

1. **Do not** create suite without at least one meaningful row criterion (band, rate plan, section).

**Gate:** suite list shown to user; compose **one** xlsx — only after suite choice **or** explicit “yes, all from list” (then loop, not one file).

#### 5.3.3 Family blueprint and greenfield

**Family blueprint** — plan for folder `tests-ddrs/shared-ddrs/bulk/<family>/`, **not** a replacement for `ddrs-adapt-template`:

| Blueprint element | Source | Who materializes |
|-------------------|----------|-------------------|
| `family.json`: `kind`, `mt`, `variants`, `usage_types` | Suite §5.3.2 | Agent **draft**; user edits |
| `variants.*.values` (location, MCC_MNC, …) | OCS / references / reference fixture | **`ddrs-adapt-template`**, manual edit |
| `scenario.xml.tpl`, `dictionary.xml` | Traffic capture, runner reference | adapt, not from rate plan |
| `usage_types` uniqueness across variants | `ddrs.pyz validate` contract | Agent checks conflicts in draft |

**If `shared-ddrs/bulk/` empty or no variant for suite:**

1. Agent **does not** call `validate`/`run` with invented `USAGE TYPE`.

1. Issues blueprint + checklist “what to capture from OCS”; proposes **`ddrs-adapt-template`** or copy from `atp3-ddrs-runner/tests/fixtures/bulk/`.

1. **Compose** for that suite — **after** runnable family exists (or “xlsx for review only” with warning that `validate` will fail).

**Existing repository (brownfield):** discovery **first** reads all `family.json`; marks new suites `family_status` as existing, extend, or missing.

#### 5.3.4 Compose (suite binding)

One **`ddrs-compose-bulk-workbook`** call:

1. Takes **one** approved `suite.ID`.

1. Applies `design_filter` to rate plan → row list (§2.3).

1. Inserts agreed suite **`USAGE TYPE`** / ER profile.

1. If prior input exists — **diff-report** and `compose_mode` choice (§5.4); duplicate guard on `row_identity`.

1. `xlsx-template` → fill → **`validate`** (requires matching family).

Full design regression = **N suites** → **N workbooks** (or fewer if several suites deliberately merged — **exception**, needs shared tpl family).

#### 5.3.5 Link to legacy and Cyta

| Source | What moves into agent |
|----------|-------------------------|
| Cyta PDF (IF Rate Plan → `Event_type` + file) | **Suite discovery rules** template, parameters from **project** config |
| `Rating catalog TC's.xlsx` | Reference for **suite boundaries** (sheets/sections), **not** mandatory file |
| `build-*.js` | One output = one `USAGE TYPE` + filter; golden in development, not runtime |

### 5.4 Design delta, row identity, workbook versions (MVP → later)

Compose and run are **separate** (§9.4). Updating **rate plan** when input already exists — separate policy **inside compose**, not run.

#### 5.4.1 Why two layers: file version and case delta

| Layer | Purpose |
|------|------------|
| **Artifact versioning** | Delivery traceability: which design → which xlsx in Git (`design_tag`, filename, history). |
| **Case delta (diff-report)** | Answer “what changed in rows” without blind rebuild and without duplicates in **new** plan. |

Versions **do not replace** diff; diff **does not replace** Git. Together: `design_tag` in config + report before write.

#### 5.4.2 Row identity (`row_identity`)

Stable comparison key **set in suite**, not ad hoc by model:

| `row_identity` value | When |
|-------------------------|--------|
| `tc_id` | **MVP default** — `TC ID` generated deterministically or from matrix. |
| `b` | One test per prefix in suite; TC ID may change. |
| `b_and_duration` | Rare; only if explicit in suite config. |

Compare **input** row fields per agreed set (minimum: `EVENT COST ER`, `B`, `DURATION`, `RG`; `USAGE TYPE` if needed). Output columns (`STATUS`,
`EVENT COST AR`, …) **do not** participate in merge. **`.result.xlsx`** is not reference for plan diff (§2.4).

Before fill: **duplicate guard** — all `row_identity` unique in **new** plan; else stop with conflict list.

#### 5.4.3 MVP delta (first rate-plan compose implementation)

Trigger: `suite.workbook.output` **already has** input **or** user said “update for new design”.

1. Build **new** row plan (as §5.3.4).

1. Read **existing** input at same path (if none — full generate, no diff).

1. Emit **diff-report** (Markdown / table in chat):

   - `added` — key only in new plan  

   - `removed` — key only in old input  

   - `changed` — same key, compared fields differ (often ER)  

   - `unchanged` — may leave untouched in chosen merge (v2)

1. Ask **`compose_mode`** (below); **do not write** file without answer.

**Outside MVP (v2+):** automatic partial `merge_changed_and_added`; fuzzy key match; diff with `.result.xlsx`; dedup **across** suites.

Diff implementation — **deterministic package module** (openpyxl + same extract as generate), not LLM heuristics.

#### 5.4.4 Write modes (`compose_mode`)

| Mode | Behavior |
|--------|-----------|
| `full_replace` | New input: template → fill **all** plan rows; output columns **empty** (do not carry old result). |
| `new_file` | Write to `workbook.output_alt` or path with `design_tag` suffix; old input **unchanged**. |
| `cancel` | Report only; user fixes scope / design. |
| `merge_changed_and_added` | **v2** — update `changed`, add `added`, remove `removed` on explicit “yes”; not default. |

When **several** rate plan deliveries in repository, agent asks path / `design_tag` (§2.5).

**Canonical name vs version:** team may keep one `international-voice.xlsx` (`full_replace` + Git) **or** versioned names such as `…-r12.xlsx` /
`…-r13.xlsx` (`new_file`). Both OK; policy fixed in `suites[].workbook` (`output` + optional `output_alt_pattern`).

#### 5.4.5 Batch “all suites” on design update

As §5.2: **not** one mixed xlsx, but **loop** over approved `suites[]` — per suite its diff-report and `compose_mode` (user may answer once “for all:
new_file”).

#### 5.4.6 Branch `matrix-er-copy`

Rate plan delta **does not apply**; duplicates are matrix responsibility. On xlsx import agent may warn on duplicate `TC ID` in source.

#### 5.4.7 Brownfield: scenario already exists

| Situation | Compose |
|----------|---------|
| Input current, design unchanged | Compose **not required**; run — separate command. |
| Design updated | §5.4.3 → `compose_mode` → fill → `validate` when `family_status: existing\|extend`. |
| New `usage_types` in discovery | **adapt** / extend family first; else xlsx only for review. |
| Manual edits in input | On `full_replace` **lost** — warn; on `new_file` old file with edits preserved. |

---

## 6. Sample ER recipe: international voice from rate plan (reference)

> For **development and golden tests**; in **skills** do not copy operator/country names — only neutral profile type `rate-plan-intl-voice-pulse-v1`
and parameters from §7 / user answer.

Documented algorithm (human doc at case author; golden — legacy `build-int-voice-input.js`, **not runtime**):

1. **Costcode:** prefix `B` → cost group (Non-Roaming).

1. **CrossReferrence:** `SOURCE = <home country>` → `Home-><Country>` band.

1. **RatingElement:** band + `MO Usage` + `Voice Charges` + active row → **Charge rate** (SAR, do not divide by 1e8).

1. **Costingrules:** pulse rule (e.g. `Voice International - Pulse 60`) → scale unit size (60).

1. **Outside workbook:** `SCALING_UNITS_DIVISOR` from `inputbinding` (Voice) = **30** (project constant in script).

**Formula (for DURATION = one pulse, round up):**

```text
factor = Scale_units_size / SCALING_UNITS_DIVISOR   # example: 60/30 = 2
ER     = charge_rate * factor                       # for fixed 60 s and one pulse

# Generalization with duration (from ER-FROM-DESIGN-WORKBOOK.md):
ER     = ceil(DURATION / pulse_seconds) * charge_rate * factor
```

**Important caveats for agent design:**

- Design workbook is **intent**; on mismatch with catalog loaded in OCS, catalog wins (in human doc — reference to `ER-FROM-RATING-CATALOG.md`, file

- may be absent in repository).

- `B` in bulk is **costcode prefix** (e.g. `92300`), not full E.164.

- Roaming twins (`PAKISTAN` uppercase) filtered by `Banding model`.

### 6.1 Answer: extract formula or take from project input?

**Recommendation (layers):**

| Level | Content |
|---------|------------|
| **ER profiles** (`er_profiles` in project config) | Neutral IDs: `rate-plan-intl-voice-pulse-v1`, `catalog-price-column`, `matrix-er-copy`, … |
| **Default** | `matrix-er-copy` — ER only from matrix (compose branch) |
| **Profile parameters** | xlsx paths, sheets/columns, filters, pulse, divisor — **project values**, not in SKILL.md |
| **Agent UI** | §2.1.1: propose recipe from package catalog + preview; divisor — **ask** if not in formula design |

**Do not derive** one universal formula from a single reference example (§6): in legacy, data/SMS/free-numbers ER was **copied** from manual QA
catalog (file may be absent in ATP3); domestic/international — separate recipes (rate plan, pulse, divisor).

**Implementation guide:** implement calculation in **deterministic package module** (openpyxl, golden rows vs legacy JS in development); LLM picks
profile, assembles **user inputs** (§2), does not mandatorily call `node build-*.js`.

---

## 7. Compiled compose plan (`ddrs-project.json`)

> **Not user input.** Format is machine representation of **suite discovery** result (§2.1.2, §5.3). User agrees on **`suites-draft.md`**, need not
edit JSON.

**First appearance:** `discover-suites --rate-plan …` → `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json`.

**Promote (optional):** `tests-ddrs/ddrs-project.json` — only after explicit team decision; until promote compose defaults to sandbox plan.

If file exists neither in sandbox nor project — parameters are not “lost”: agent runs discover from **§2.1** rate plan.

Fields `workspace_root` / `canonical_root` (opt.): explicit §3.5 roots; else CLI defaults.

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
    "rate_plan_workbook": "ddrs-bulk-usage/tests-ddrs/design/sources/Rate_plan_Configuration_sample.xlsx",
    "design_tag": "sample"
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

**Optional** (only if team added own QA catalog, not legacy `Rating catalog TC's.xlsx`):

```json
"design_sources": {
  "rate_plan_workbook": "tests-ddrs/design/Rate_plan_Configuration_sample.xlsx",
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

**`suites[]` (§5.3):** approved catalog after suite discovery; compose reads **one** `suite.ID` per call (batch = loop). Field `bulk.family_status`:
`existing` | `extend` | `missing` — signal for adapt before `validate`. Fields **`row_identity`** (§5.4.2) and **`workbook.on_update_default`** hint
at delta; user still confirms `compose_mode` unless set explicitly in request.

**Principles:**

- Skills **read** config; if file missing — behavior as in current SKILL.md (ATP defaults); without `suites` — discovery in chat + user question.

- **`design_sources.rating_catalog` / legacy name `Rating catalog TC's.xlsx` not assumed** by default.

- Secrets only in EnvGene env file, not in `ddrs-project.json`.

- `divisor_source`: `static` | `file:sql/rating_data/inputbinding.txt` | `ask` — for projects without documented binding.

---

## 8. Seagull: skills and link to bulk tests

### 8.1 Two different paths

| Path | Package | Seagull launch | Impact on bulk workbook |
|--------|-------|----------------|---------------------------|
| **Scenario authoring** | `seagull-diameter-scenarios` | Docker / `seagull.exe` via `seagull_run.py` | Indirect: traffic capture → `*.client.xml`; bulk uses **its own** `scenario.xml.tpl` |
| **Adapt reference decode** | `seagull-diameter-scenarios` (transitive dep of `ddrs-bulk-usage`) | **None** — `log_to_xml.py` only | `ddrs-adapt-template`: log → step XML → diff → `scenario.xml.tpl` / `family.json` |
| **Bulk DDRS** | runner + `ddrs-run-local` | `ddrs.pyz run --seagull ...` | Direct: one xlsx row → one Seagull process, CCR sequence from family template |

**seagull-diameter-scenarios** does not replace bulk run/compose. **`apm install ddrs-bulk-usage` must install it** for adapt decode
(`dependencies.apm`). Authoring from `Step-NNN-request/response.txt` remains optional upstream work.

### 8.2 Project Seagull specifics affecting bulk run

Already covered by existing artifacts:

| Specific | Where set | Skill / tool |
|-----------|--------------|-------------------|
| AVP Origin/Realm, Service-Context, location constants | `family.json` → `values`, `scenario.xml.tpl` | `ddrs-adapt-template` |
| Path to `seagull.exe`, Windows console | `ddrs-local.json`, `SEAGULL_BINARY`, cmd/`run-bulk-usage.bat` | `ddrs-run-local` |
| Diameter peer, ECA | environment-configuration JSON | `ddrs-run-local` |
| Session-Id format, ECA timing | `ddrs-profile.json` | repository edit / separate agent task |
| AVP dictionary | `dictionary.xml` per family | adapt / manual edit |

Config **`.seagull-diameter/config.json`** belongs to scenario-generate package, **not** read by `ddrs.pyz`.

### 8.3 Windows constraint

Seagull needs a **real console** (`Fatal: Keyboard`); agent on automatic run should direct user to `cmd` + `run-bulk-usage.bat` (as in
`ddrs-run-local`).

---

## 9. Package skills (target state)

See **§1.1** — exactly **two** commands for bulk workbook. Skill text — **§1.2**.

### 9.1 `ddrs-compose-bulk-workbook`

**Triggers (neutral):** “compose bulk workbook”, “build ddrs input xlsx”, “assemble cases”, “workbook from rate plan”, “EVENT COST ER from design”,
“extract suites from rate plan”, “suite discovery”.

**Phase 0 (when scope unclear):** **suite discovery** (§5.3) → agree list → choose **one** suite (or loop over approved). When `family_status:
missing` — blueprint + delegate **`ddrs-adapt-template`**, compose after runnable family.

**Inside one skill** (not two separate UI skills):

| Branch | When | ER |
|-------|-------|-----|
| `matrix-er-copy` | User gave matrix with ER | Copy; empty → ask |
| `rate-plan-generate` | Rate plan (§2.1), no ready matrix | Rows from design; ER per §2.1.1, §6 |
| `matrix-rows-rate-plan-er` | Matrix rows without ER | ER per agreed recipe |

Common steps: inputs §2 → row plan → (if old input / new design) **diff-report** §5.4 → `compose_mode` → confirmation → `ddrs.pyz xlsx-template` →
fill → **`validate`**.
Do not call `node build-*.js`. Optional: TDM for subscribers (as in current build-workbook).

### 9.2 `ddrs-run-bulk-workbook`

**Triggers:** “run bulk workbook”, “ddrs local run”, “run xlsx”, …  
Behavior = current `ddrs-run-local` (validate → dry-run → run → parse result).  
Transitional repository name: until refactor remains **`ddrs-run-local`**.

### 9.3 Outside the command pair

| Skill | Role |
|-------|------|
| `ddrs-adapt-template` | Tune `shared-ddrs/bulk` for OCS; not xlsx assembly or run |

### 9.4 Orchestration

1. Workbook request → only **`ddrs-compose-bulk-workbook`**.

1. Run request → only **`ddrs-run-bulk-workbook`** (after successful `validate` on same file).

1. Do not mix compose and run in one response without explicit user request.

### 9.5 Activity decomposition: parts, skills, modules

**Principle:** for QA the package keeps **two commands** (§1.1) + separate `ddrs-adapt-template`. Everything else — **phases inside compose** or
**deterministic package code** (not separate slash skills), to avoid fragmenting dialogue.

Allowed **external** skills from other packages: `tdm-test-data-assistant` (subscribers). **`seagull-diameter-convert-logs`** is **required** for
adapt reference decode (transitive package, not optional).

#### Table 1 — parts of “design → runnable bulk” path

| # | Part (activity) | Type | Skill (surface) | Phase / § | Main artifact | MVP / phase |
|---|-------------------|-----|---------------------|----------|------------------|------------|
| A | **Onboarding / inputs** | dialogue | `ddrs-compose-bulk-workbook` | §2, §7 | rate plan path, scope | v1 |
| B | **Suite discovery** | compose logic | same | §5.3 | `suites-draft`, `suites[]` | v1 |
| C | **Family blueprint** | logic + handoff | compose → **`ddrs-adapt-template`** | §5.3.3 | draft `family.json`, AVP checklist | greenfield |
| D | **Adapt bulk kit (OCS)** | separate skill | **`ddrs-adapt-template`** | §8 | `scenario.xml.tpl`, `values` | as needed |
| E | **Row extraction** | package module | inside compose | §2.3, §5.3.4 | row plan (in-memory) | v1 |
| F | **ER calculation** | package module | inside compose | §2.1.1, §6 | `EVENT COST ER` in plan | v1 |
| G | **Design delta** | package module | inside compose | §5.4 | diff-report | v1.5 |
| H | **xlsx assembly** | compose + `ddrs.pyz` | `ddrs-compose-bulk-workbook` | §4.1 | `ddrs-bulk-usage/tests-ddrs/input/*.xlsx` | v0–v1 |
| I | **Validate schema/families** | runner | compose (not run) | runner readme | `OK` / `ERROR row …` | v0 |
| J | **Local run** | separate skill | **`ddrs-run-bulk-workbook`** | §4.2, §8 | `.result.xlsx`, Allure | v0 |
| K | **Result triage** | run | same | `ddrs-run-local` SKILL | triage PASSED/FAILED | v0 |

**Do not split into separate skills:** suite discovery, diff, ER, fill — one **`ddrs-compose-bulk-workbook`** with explicit phases in SKILL.md; as
package grows — call **Python modules** (`ddrs_bulk_compose.*`, PROPOSED), not new commands.

#### Table 2 — skills and responsibility

| Skill | Repository status | User sees? | Parts (tbl. 1) | Does not do |
|-------|---------------|---------------------|-----------------|-----------|
| **`ddrs-compose-bulk-workbook`** | target (→ merge `ddrs-build-workbook`) | **yes** | A, B, E, F, G, H, I | Seagull, run, tpl edit without adapt |
| **`ddrs-run-bulk-workbook`** | target (→ rename `ddrs-run-local`) | **yes** | J, K | row generation, ER, discovery |
| **`ddrs-adapt-template`** | exists | separate trigger | C, D | xlsx, full workbook validate |
| `ddrs-build-workbook` | exists | transitional | H (matrix), I only | rate plan, discovery, diff |
| `tdm-test-data-assistant` | external APM | optional | A (subscribers) | ER, families |

#### Table 3 — internal package modules (PROPOSED, not skills)

| Module | Input | Output | Called from |
|--------|------|-------|----------|
| `suite_discover` | rate plan, `family.json`, opt. QA-xlsx | `suites[]` draft | compose phase 0 |
| `suite_extract_rows` | rate plan, `design_filter`, subscribers | row list | compose |
| `er_apply_profile` | rows, `er_profiles` | ER in rows | compose |
| `workbook_diff` | old xlsx, new plan, `row_identity` | diff-report | compose §5.4 |
| `workbook_fill` | plan, path | input xlsx | compose |

Module golden tests — legacy `build-*.js` / reference rate plan (§13), **without** Node in skill.

#### Diagram — flows and skill boundaries

```mermaid
flowchart TB
  subgraph user [User]
    U1[Rate plan / matrix / scope]
    U2[Confirmations: suites, ER, compose_mode]
  end

  subgraph compose_skill ["ddrs-compose-bulk-workbook"]
    direction TB
    P0[Phase 0: suite discovery §5.3]
    P1[Inputs §2 + subscribers]
    P2[Branch: matrix / rate-plan / matrix+ER]
    P3[Row plan]
    P4{Old input?}
    P5[Diff-report §5.4]
    P6[compose_mode → fill xlsx]
    P7[ddrs.pyz validate]
    P0 --> P1 --> P2 --> P3 --> P4
    P4 -->|yes| P5 --> P6
    P4 -->|no| P6
    P5 --> U2
    P6 --> P7
  end

  subgraph adapt_skill ["ddrs-adapt-template"]
    AD1[Family blueprint §5.3.3]
    AD2[Write / edit tpl + family.json]
    AD3[ddrs.pyz decode / dry-check]
  end

  subgraph run_skill ["ddrs-run-bulk-workbook"]
    R1[validate]
    R2[dry-run]
    R3[run + Seagull + ECA]
    R4[.result.xlsx / Allure]
    R1 --> R2 --> R3 --> R4
  end

  subgraph artifacts [Repo artifacts]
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

**Reading the diagram:**

- **Blue zone** — workbook formation only; validate here checks **input** file and families, not OCS run.

- **Yellow** — adapt on request or after discovery; compose **waits** for runnable family if validate needed.

- **Pink** — run only; repeat compose on design change **not** required if input current.

- **Batch “all suites”** arrow (not on diagram): repeat `P2…P7` block for each `suite.ID` (§5.2, §5.4.5).

#### When to split further (not now)

| Idea | Decision |
|------|---------|
| Separate “suite discovery” skill | **No** — compose phase 0 |
| Separate “diff only” skill | **No** — step before fill in compose |
| Separate CLI `ddrs-compose-rows.py` | **Optional** later; skill invokes, QA not required |

---

## 10. Dependencies and artifacts

| Component | Role |
|-----------|------|
| `seagull-diameter-scenarios` (`log_to_xml.py`) | adapt reference decode (no pyz) |
| `lint_bulk_family.py` (adapt skill) | post-adapt checks without pyz |
| `tools/ddrs/ddrs.pyz` | validate, template, run; optional full check after adapt |
| Python 3.9+ with **openpyxl** | xlsx write (runner already uses openpyxl in image; on QA machine — for agent/ER script) |
| Seagull `seagull.exe` | locally on Windows |
| Design xlsx | in repository or path from user |
| `ER-FROM-DESIGN-WORKBOOK.md` | human specification; link in workspace `design/` or canonical |

Build `ddrs.pyz`: `atp3-ddrs-runner/ddrs-scripts/build-pyz.sh` → place in `tools/ddrs/` of test repository.

---

## 11. Risks and open questions

| # | Question | Options |
|---|--------|----------|
| 1 | One compose skill vs two build skills | **One** `ddrs-compose-bulk-workbook` with matrix / rate-plan branches (§9.1) |
| 2 | Storing design xlsx in Git (large, 5.6 versions) | `design/sources/` in workspace or canonical + `design_tag` in config; LFS if needed |
| 3 | `SCALING_UNITS_DIVISOR` in reference example | Project profile field or `ask` |
| 4 | Sync legacy `bulk-runner.js` and `ddrs.pyz` | Design targets **ddrs.pyz**; legacy — reference for ER scripts |
| 5 | `EVENT` columns in international-voice example | Optional for runner; copy for TC ID / matrix traceability, not mandatory catalog |
| 7 | Expecting `Rating catalog TC's.xlsx` in repository | Explicitly **no**; §5.1, §2.6 |
| 9 | Mandatory case list / ER formula design | **No** for list; rate plan — **expected**; ER formula — opt., agent **proposes** (§2.1.1) |
| 8 | User ER script | **Option** only when user offers; standard — matrix or package module |
| 6 | TDM vs static MSISDN | As now: TDM via separate package; design-build may use config defaults |
| 10 | Suite discovery: heuristics vs QA catalog reference | Golden check on reference repository; IF rules — in `ddrs-project.json`, not SKILL |
| 11 | Draft `family.json` vs validate | Compose with `validate` only when `family_status` is existing or extend; else xlsx “for review” with explicit warning |
| 12 | Design delta MVP vs merge v2 | MVP: diff-report + `full_replace` or `new_file`; merge — later (§5.4) |
| 13 | `row_identity` tc_id vs b | Project fixes in `suites[]`; golden on reference rate plan |

---

## 12. Readiness criteria (for future implementation)

- [ ] Package readme: **inputs §2** and no mandatory `build-*.js`.

- [ ] Optional: JSON schema for §7 `ddrs-project.json`.

- [ ] Design-build skill: same ER as golden legacy `build-int-voice-input.js` on same rate plan **without** calling that JS in CI/skill.

- [ ] `ddrs.pyz validate` passes on generated file in workspace (before promote).

- [ ] Agent does not write canonical `tests-ddrs/` without promote (§3.5).

- [ ] Two skills §1.1; text without project names (§1.2).

- [ ] Matrix branch without config = previous build-workbook behavior.

- [ ] Run skill end-to-end with user confirmation.

- [ ] Suite discovery: on one rate plan draft `suites` agrees with optional QA catalog sheets (§13) and project `family.json`.

- [ ] Greenfield: agent issues family blueprint + does not call `validate` until tpl exists; after adapt — compose + validate.

- [ ] Design delta MVP: diff-report on updated rate plan for reference suite; `full_replace` and `new_file`; duplicate guard on `tc_id`.

- [ ] Design version: `design_tag` in config or in output name when `new_file`.

---

## 13. Reference artifacts (design / development only, not in SKILL.md)

Project names and paths below are **not** copied into skills (§1.2).

| Purpose | Path (relative to workspace / monorepo) |
|------------|------|
| Example input workbook | `<legacy-test-repository>/…/input/international-voice.xlsx` or `tests-ddrs/input/international-voice.xlsx` |
| Rate plan design (§2.1) | user-provided `Rate_plan_Configuration_*.xlsx` |
| QA TC catalog (**optional**) | user-provided rating catalog xlsx — may be absent |
| Int voice generator (**reference only**) | legacy `build-int-voice-input.js` — not required |
| Human ER spec | optional external Markdown (team-owned) |
| ATP3 runner readme | `atp3-ddrs-runner/README.md` |
| Package skills | `agent-packages/ddrs-bulk-usage/.apm/skills/` |
| Sandbox compose output | `ddrs-bulk-usage/tests-ddrs/` in the test repository |

---

*Document version: 0.12 (2025-12-04). §3.5 Agent workspace; compose outputs in `ddrs-bulk-usage/tests-ddrs/`.*
