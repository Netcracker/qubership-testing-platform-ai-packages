---
name: ddrs-compose-bulk-workbook
description: Slash command /ddrs-compose-bulk-workbook — from Rate_plan_Configuration xlsx only, discover suites, compile a sandbox plan, compose input workbooks. Agent runs tools; user supplies design configuration, not ddrs-project.json. Triggers on /ddrs-compose-bulk-workbook, compose bulk workbook, ddrs compose.
---

# Compose DDRS bulk workbooks (sandbox, design-in → xlsx-out)

## What the user provides (only required input)

| User brings | Agent does **not** require upfront |
|-------------|-----------------------------------|
| Path to **`Rate_plan_Configuration_*.xlsx`** (design / tariff configuration) | `ddrs-project.json` in the repo |
| Optional: **`EventTypeDefinition_*.xlsx`**, **`bulk-rating-filters.md`** with **`## QA intent`** only (words), TDM/subscribers | Executable filter keys; hand-authored `ddrs-project.json` |

**Do not ask** the user to create or edit `ddrs-project.json`. That file is **compiled output** of `discover-suites`, stored only under the sandbox until promote.

## User entry (slash)

The user runs **`/ddrs-compose-bulk-workbook`** (optional: rate plan path, suite id, matrix). Do **not** ask them to run `python -m ddrs_compose …`. Agent runs tools in its own shell.

## Non-negotiable invariants

- **Design in → plan → xlsx.** Pipeline: rate plan → `discover-suites` → review `suites-draft.md` → `compose-suite(s)` → `validate`.
- **Workbook column `B` must be digits** when the family template uses `CALLED_PARTY` / `CALLING_PARTY` (see package `docs/USER-GUIDE.md` → compose / column `B`). Compose strips a leading `+`, writes the subscriber MSISDN for MO roaming / SMS / MT voice, and drops rate-plan Costcodes that are alphanumeric (e.g. intl group codes `MARM3`, `MACCT`).
- **Compose reads the compiled sandbox plan** (`ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json`), created by discover — not a file the user must check in before first use.
- **Design-first (`--rate-plan` mandatory for discover).** Event types → suites → sandbox `shared-ddrs/bulk/<suite>/family.json` (`family_status: derived`). Canonical `tests-ddrs/.../family.json` is **not** discovery input; tpl/xml may merge from canonical without overwriting blueprint `family.json`.
- **No overwrites of project files** without explicit user **promote**.
- **Sandbox writes only** for composed xlsx paths.

## Paths

| Role | Path |
|------|------|
| **User design input** | e.g. `…/Rate_plan_Configuration_*.xlsx` (any path user gives) |
| Sandbox root | `ddrs-bulk-usage/` |
| **Compiled plan (agent artifact)** | `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json` |
| Human summary of discover | `ddrs-bulk-usage/tests-ddrs/design/suites-draft.md` |
| **QA intent (user words)** | `bulk-rating-filters.md` → `## QA intent — scope`, `## QA intent — ER` |
| **Compiled filters (agent)** | Same file: Event types … Per suite overrides, Compiled metadata |
| Scope inventory (auto) | `ddrs-bulk-usage/tests-ddrs/design/scope-inventory.md` |
| Compose summary table | `ddrs-bulk-usage/tests-ddrs/design/compose-report.md` |
| Composed workbooks | `ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx` |
| Optional promoted plan | `tests-ddrs/ddrs-project.json` (only after user says promote) |
| Handoff | `ddrs-bulk-usage/handoff.md` |

Human/module map (data modes A/B/C/D, Mermaid, QA gates, CLI list): `docs/MODULE-OVERVIEW.md` in this package.

## Repo gate

- `tools/ddrs/ddrs.pyz`
- `tests-ddrs/` (runner contract; tpl may be merged into sandbox)

```bash
cd <package>/tools/compose && pip install -e ".[dev]"
python -m ddrs_compose check-repo --repo-root <repo>
python -m ddrs_compose ensure-workspace --repo-root <repo>
```

## Pipeline (single command — `/ddrs-compose-bulk-workbook`)

There is **no** separate slash command for scope or QA intent compile. Apply **`ddrs-bulk-rating-scope`** rules as **steps below** inside this skill.

```text
Rate_plan_Configuration_*.xlsx
  → check-repo / ensure-workspace
  → init-filters (if bulk-rating-filters.md missing)
  → discover-suites --rate-plan … --force   (suite ids for QA intent — re-run after design change)
  → QA: ## QA intent — scope / — ER (words only; chat or MD edit)
  → AGENT compile (same session, before scope-preview):
        show-qa-intent
        mapping table in chat → apply-compiled (JSON patches per suite)
        edit layer-1 bullets in MD if needed
        preview-er-sample per suite with ER intent
        QA confirms → stamp-compiled-metadata
  → scope-preview --qa-checklist (paste to chat)
  → filters-validate --rate-plan …
  → user approves scope in chat
  → compose-suites --approve-scope [--row-selection …] [--use-template] [--strict]
  → optional persist-compose-policy
  → ddrs.pyz validate each xlsx → compose-report.md → handoff
```

Do **not** run `compose-suites` without **`--approve-scope`**. If `show-qa-intent` reports stale fingerprints, **re-compile** before `scope-preview` — still within this flow.

### QA intent compile (internal steps — not a user command)

```bash
python -m ddrs_compose show-qa-intent --repo-root <repo>
python -m ddrs_compose apply-compiled --repo-root <repo> --json-file <patches.json>
python -m ddrs_compose preview-er-sample --repo-root <repo> --suite <suite_id>
python -m ddrs_compose stamp-compiled-metadata --repo-root <repo>
```

See **`ddrs-bulk-rating-scope`** for layer meanings and `er_recipe_presets` / `list-strategies`.

**Discover ↔ compose coupling:** a suite appears in discover when the rate plan matches a rule; it is **composable** only when its `er_profile.type` is registered in the installed `ddrs_compose` package (`compose_tooling` block in the draft records that list). After upgrading compose, **always** `discover-suites --force` before compose. Prefer **`compose-suites`** (not `discover-suites --compose` for agents — compose needs scope flags).

### 1. Discover (compile design → plan)

```bash
python -m ddrs_compose discover-suites \
    --rate-plan "<Rate_plan_Configuration_*.xlsx>" \
    [--event-catalog "<EventTypeDefinition_*.xlsx>"] \
    [--force]
```

- Writes **`ddrs-project.json`** and **`suites-draft.md`**; user reviews the markdown table, not JSON unless they want to.
- Writes sandbox **`shared-ddrs/bulk/<suite>/family.json`** blueprints (`usage_types` from design, empty `values`), then **`prepare_sandbox_runner_contract`**: copies canonical Seagull tpl/xml and **fills empty `values`** from `tests-ddrs/shared-ddrs/bulk/<same folder>/family.json` when brownfield canonical exists. stderr: `NOTE: merged canonical family values…`.
- Scope and row sampling come from **`bulk-rating-filters.md`** (skill `ddrs-bulk-rating-scope`). Do not require a separate QA matrix workbook.
- If `tests-ddrs/ddrs-project.json` exists, discover may **inherit** some `design_sources` keys only — it never requires that file.

After discover: summarise suites, event types, which are **compose now** vs **recipe pending**. Do not mention `TBD` for discovered suites (they have named `er_profiles`; only `composable: false` blocks compose).

### 2. Compose (uses compiled plan)

```bash
python -m ddrs_compose compose-suites --approve-scope [--row-selection shorten|full] \
  [--use-template] [--strict] [--report-only] [--save-compose-policy]
python -m ddrs_compose compose-suite <suite_id> --approve-scope ...  # single suite only when user asked
```

- **`--report-only`** — banners + `compose-report.md` without writing xlsx (chat review).
- At start, re-runs **`prepare_sandbox_runner_contract`** (tpl + canonical `values`) so sandbox families stay runnable even if discover was skipped.
- Each suite prints a **phase banner** (stderr): output name, filters, estimated vs actual rows.
- After compose, paste the table from **`compose-report.md`** into chat.

`compose-suites` defaults to **composable-only** (matches discover’s “compose now” list). Use `--all-discovered` to attempt every suite in the draft (legacy behaviour).

### Curated rows for runner (not full Costcode explosion)

Rate-plan compose can emit **too many** rows if every Costcode / RatingElement band is included (e.g. thousands of “Special numbers”). Each `er_profiles[*]` entry may set **`case_selection`**:

| Field | Meaning |
|-------|---------|
| `max_rows` | Executable layer-2 cap in **`bulk-rating-filters.md`** / preset (`case_selection`) |
| `exclude_b_regex` | Drop wildcard numbers (e.g. `[Xx]` like legacy `build-fre-numbers-input.js`) |
| `require_numeric_b` | Keep only digit/`+` B values |
| `sample_mode` | `spread` (evenly across sorted list, default), `first`, or `random` + `random_seed` |

Discover no longer silently caps rows. **`scope-preview --qa-checklist`** is for chat before compose (layer 2 in **`bulk-rating-filters.md`**). If **executable** row count **> row_confirm_threshold** (200), pass **`--row-selection full|shorten`** on compose:

- **`full`** — compose with MD filters and **`max_rows` unchanged**; approves large suites (intl 328).
- **`shorten`** — cap to **`shorten_cap`** only where MD has no stricter `max_rows`.

Do not write `row_selection` into MD unless the user asked → `persist-compose-policy`. Tune **`max_rows`** and patterns in layer 2; do not use `shorten` to mask missing filters.

Config resolution (`--config-source auto`, **default**):

1. Sandbox draft from discover (if present)
2. Else promoted `tests-ddrs/ddrs-project.json`
3. Else error: run discover first

Use `--config-source project` only after user promoted the draft.

### 3. Validate / adapt / promote

- `ddrs.pyz validate` on sandbox xlsx with `--project ddrs-bulk-usage/tests-ddrs` (or promoted `tests-ddrs/input/…` at repo root).
- If **`values` still empty** after compose (no canonical brownfield): **`ddrs-adapt-template`** with OCS reference — greenfield only.
- Never hand-edit sandbox `family.json` unless adapt/promote; the tool merge preserves design `usage_types` and only fills missing `values`.
- **Promote** workbooks and optionally plan only when user confirms.

## Branch A — user matrix with ER

User-supplied matrix still goes through discover or a hand-edited **sandbox plan** with `matrix-fill` — never assume project `ddrs-project.json` exists.

## Hard rules

- Never ask the user to author `ddrs-project.json` as a prerequisite.
- Never invent ER without matrix or agreed rate-plan recipe.
- Never substitute canonical `tests-ddrs/input/*.xlsx` for composed output.
- One compose call → one suite → one xlsx.