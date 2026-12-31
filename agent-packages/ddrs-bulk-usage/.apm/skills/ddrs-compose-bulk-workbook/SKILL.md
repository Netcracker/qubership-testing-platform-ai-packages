---
name: ddrs-compose-bulk-workbook
description: >-
  Slash command /ddrs-compose-bulk-workbook: from Rate_plan_Configuration xlsx only, discover suites, compile a
  sandbox plan, compose input workbooks. Agent runs tools; user supplies design configuration, not
  ddrs-project.json. Triggers on /ddrs-compose-bulk-workbook, compose bulk workbook, ddrs compose.
---

# Compose DDRS bulk workbooks (sandbox, design-in → xlsx-out)

## What the user provides (only required input)

| User brings | Agent does **not** require upfront |
|-------------|-----------------------------------|
| Path to **`Rate_plan_Configuration_*.xlsx`** (design / tariff configuration) | `ddrs-project.json` in the repository |
| Optional: **`EventTypeDefinition_*.xlsx`**, **`bulk-rating-filters.md`** with **`## QA intent`** only (words), TDM/subscribers | Executable filter keys; hand-authored `ddrs-project.json` |

**Do not ask** the user to create or edit `ddrs-project.json`. That file is **compiled output** of `discover-suites`, stored only under the sandbox
until promote.

## User entry (slash)

The user runs **`/ddrs-compose-bulk-workbook`** (optional: rate plan path, suite ID, matrix). Do **not** ask them to run `python -m ddrs_compose …`.
Agent runs tools in its own shell.

Slash + rate plan path **alone** starts the **prepare** path (discover, intent compile, scope preview). It is **not** implicit approval to compose.

## Chat gates (diagram — mandatory)

Maps to orange `{…}` nodes in `docs/MODULE-OVERVIEW.md`. **`--approve-scope` on the CLI is not QA approval** — it only records that a human already
agreed in chat. Pass it **only after** an explicit user **yes** in **this** thread (e.g. "yes", "approve scope", "compose").

**Default: two turns.** Turn 1 runs through `filters-validate` and **stops** at the gates below. Turn 2 runs `compose-suites` (+ `validate` / handoff)
**only** after the user answers. Do **not** run `compose-suites` in the same turn as the first `scope-preview --qa-checklist` unless the user’s **same
message** already includes scope approval and row policy when required.

| Gate | When | Agent must |
|------|------|------------|
| **Suites** | After `discover-suites` | Summarise `suites-draft.md` (suite IDs, est. rows, compose now vs pending). Ask whether the list matches intent for **this** rate plan. |
| **QA intent** | `show-qa-intent`: empty layer 0, `staleness_warnings`, or ER prose not compiled | Ask QA to add/update `## QA intent — scope` / `## QA intent — ER` (chat or MD). Run compile steps before scope approval. User may **waive** layer 0 in chat — note that in the summary. |
| **ER (`GATE_ER`)** | Layer 0 has `## QA intent — ER` for any suite | Paste mapping table + `preview-er-sample` output; ask if ER derivation looks correct. On **no** → `apply-compiled` / MD fixes → re-preview. |
| **Scope (`GATE_SCOPE`)** | After `scope-preview --qa-checklist` + `filters-validate` | Paste checklist (suites table + executable sampling + ER block). **Ask: approve scope for compose?** Wait for yes/no. **No** → edit `bulk-rating-filters.md` or intent → re-preview. |
| **Rows (`GATE_ROWS`)** | Any included suite has executable rows > `row_confirm_threshold` (default 200) or `needs_row_confirmation` | **Ask:** `compose-suites --row-selection full` or `shorten`? Do **not** default to `full`. The rule lives in the ddrs-bulk-rating-scope skill. |

**Brownfield:** an existing `bulk-rating-filters.md` with layers 1–2 **does not** skip gates. Re-confirm scope when the rate plan file or version
changes.

**Same-message exception:** user text explicitly includes scope approval **and** `full`/`shorten` when `GATE_ROWS` applies — then one turn may
compose.

**Optional:** after scope **yes**, `compose-suites --approve-scope --report-only` for banners without xlsx; ask once more before writing files.

Ask when offering `full` versus `shorten` or when the user must pick one suite; plain questions are fine otherwise.
Ask with the structured question tool of the harness when it has one (in OpenCode it is `AskQuestion`); otherwise
ask in chat.

## Subscriber chat gates (optional — human wording only)

QA **never** chooses CLI flags. Ask in plain language (or infer from files/chat); you map answers to `compose-suites` subscriber behaviour internally.

**Default (no extra question):** run compose with normal subscriber sync/apply. After compose, seed `subscriber-bindings.json` from xlsx. If the file
**already exists** with MSISDN/IMSI/account and the user did not say otherwise → treat it as source of truth (auto-apply before seed).

| Situation | Example question to QA | Agent action (do not expose flag names in chat) |
|-----------|-------------------------|-----------------------------------------------|
| `subscriber-bindings.json` exists with numbers before compose; intent unclear | **Apply customer data from the bindings file** to workbooks we are about to build from the rate plan? | **Yes** → ensure file on disk, compose without `--no-apply-subscriber-bindings`. **No** → compose with `--no-apply-subscriber-bindings` (plan subscribers in xlsx only). |
| User attached bindings or pasted TDM numbers for compose | Use **these** MSISDN/IMSI/account values in the composed input workbooks? | Write/update JSON if needed → compose (default apply + sync). |
| User wants compose from plan only; bindings later | Build workbooks **from plan subscribers only** and skip the bindings file for now? | `--no-apply-subscriber-bindings` (still sync JSON from result unless they also refuse — see next row). |
| User treats JSON as manual registry | **Do not overwrite** `subscriber-bindings.json` after compose — keep manual edits? | Manual values survive the default sync (it fills only empty fields); for full protection use `--no-sync-subscriber-bindings` and/or per-workbook `"locked": true` in JSON. |
| After compose, manifest `subscriber_bindings_applied: false` but file had data | Bindings file was not applied (empty fields or read error). **Apply manually** via apply-subscribers? | Delegate **`/ddrs-apply-subscribers`** or fix JSON and re-apply. |

**Skip the question** when the user already said the equivalent of yes/no (e.g. "use bindings file", "plan numbers only", "do not touch bindings").

**Not part of compose:** customer recreated **after** compose → **`/ddrs-apply-subscribers`** (see that skill), not re-compose.

**If compose logs `subscriber bindings` WARNING but workbooks were built:** do not rerun compose for ER. Run **`normalize-subscriber-bindings`**, then
**`apply-subscribers`** (see apply-subscribers skill troubleshooting).

## Non-negotiable invariants

- **Design in → plan → xlsx.** Pipeline: rate plan → `discover-suites` → review `suites-draft.md` → `compose-suite(s)` → `validate`.

- **Workbook column `B` must be digits** when the family template uses `CALLED_PARTY` / `CALLING_PARTY` (see `docs/MODULE-WORKFLOW.md` — workbook columns). Compose strips a leading `+`, writes the subscriber MSISDN for MO roaming / SMS / MT voice, and drops rate-plan Costcodes that are alphanumeric (e.g. intl group codes `MARM3`, `MACCT`).

- **Compose reads the compiled sandbox plan** (`ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json`), created by discover — not a file the user must check in before first use.

- **Design-first (`--rate-plan` mandatory for discover).** Event types → suites → sandbox `shared-ddrs/bulk/<suite>/family.json` (`family_status: derived`). Canonical `tests-ddrs/.../family.json` is **not** discovery input; tpl/XML may merge from canonical without overwriting blueprint `family.json`.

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
| Subscriber bindings (QA + agent) | `ddrs-bulk-usage/tests-ddrs/design/subscriber-bindings.json` — seeded after compose; optional pre-fill before compose for TDM numbers |
| Composed workbooks | `ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx` |
| Optional promoted plan | `tests-ddrs/ddrs-project.json` (only after user says promote) |
| Handoff | `ddrs-bulk-usage/handoff.md` |

Human/module map (data modes A/B/C/D, Mermaid, QA gates, CLI list): `docs/MODULE-OVERVIEW.md` in this package.

## Repository gate

**Compose CLI:** after `apm install`, install the tool by hand: `python -m pip install
apm_modules/<your-apm-catalog>/agent-packages/ddrs-bulk-usage/tools/compose` (alternatives in the package `README`). Do
**not** search `tools/compose` inside the test repository.

**Full pipeline** expects:

- `tools/ddrs/ddrs.pyz`

- `tests-ddrs/` (runner contract; tpl may merge into sandbox)

```bash
python -m ddrs_compose check-repo --repo-root <repo>
python -m ddrs_compose ensure-workspace --repo-root <repo>
```

**Design-only / demo** (user will **not** provide pyz or canonical tree): re-run gate and compose with **`--soft-repo-gate`** (add
**`--no-canonical`** when `tests-ddrs` is absent). Do **not** call `ddrs.pyz validate`; handoff will mark `runner_validate_skipped`.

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
  → (optional) pre-fill subscriber-bindings.json when TDM numbers are known before xlsx exist
  → compose-suites --approve-scope [--row-selection …] [--use-template] [--strict] [--soft-repo-gate]
  → auto: if bindings file exists with subscriber fields → patch just-composed xlsx; then seed bindings from final xlsx
  → optional persist-compose-policy
  → (if runner present and not soft gate) ddrs.pyz validate each xlsx → compose-report.md → handoff
```

Do **not** run `compose-suites` without **`--approve-scope`**. If `show-qa-intent` reports stale fingerprints, **re-compile** before `scope-preview` —
still within this flow.

### QA intent compile (internal steps — not a user command)

```bash
python -m ddrs_compose show-qa-intent --repo-root <repo>
python -m ddrs_compose apply-compiled --repo-root <repo> --json-file <patches.json>
python -m ddrs_compose preview-er-sample --repo-root <repo> --suite <suite_id>
python -m ddrs_compose stamp-compiled-metadata --repo-root <repo>
```

See **`ddrs-bulk-rating-scope`** for layer meanings and `er_recipe_presets` / `list-strategies`.

**Discover ↔ compose coupling:** a suite appears in discover when the rate plan matches a rule; it is **composable** only when its `er_profile.type`
is registered in the installed `ddrs_compose` package (`compose_tooling` block in the draft records that list). After upgrading compose, **always**
`discover-suites --force` before compose. Prefer **`compose-suites`** (not `discover-suites --compose` for agents — compose needs scope flags).

### 1. Discover (compile design → plan)

```bash
python -m ddrs_compose discover-suites \
    --rate-plan "<Rate_plan_Configuration_*.xlsx>" \
    [--event-catalog "<EventTypeDefinition_*.xlsx>"] \
    [--force]
```

- Writes **`ddrs-project.json`** and **`suites-draft.md`**; user reviews the Markdown table, not JSON unless they want to.

- Writes sandbox **`shared-ddrs/bulk/<suite>/family.json`** blueprints (`usage_types` from design, empty `values`), then

- **`prepare_sandbox_runner_contract`**: copies canonical Seagull tpl/XML and **fills empty `values`** from `tests-ddrs/shared-ddrs/bulk/<same

- folder>/family.json` when brownfield canonical exists. stderr: `NOTE: merged canonical family values…`.

- Scope and row sampling come from **`bulk-rating-filters.md`** (skill `ddrs-bulk-rating-scope`). Do not require a separate QA matrix workbook.

- If `tests-ddrs/ddrs-project.json` exists, discover may **inherit** some `design_sources` keys only — it never requires that file.

After discover: summarise suites, event types, which are **compose now** vs **recipe pending**. Do not mention `TBD` for discovered suites (they have
named `er_profiles`; only `composable: false` blocks compose).

### 2. Compose (uses compiled plan)

```bash
python -m ddrs_compose compose-suites --approve-scope [--row-selection shorten|full] \
  [--use-template] [--strict] [--report-only] [--save-compose-policy] \
  [--subscriber-bindings path/to/subscriber-bindings.json] \
  [--no-sync-subscriber-bindings] [--no-apply-subscriber-bindings] \
  [--subscriber-bindings-sync-mode fill-empty|overwrite]
python -m ddrs_compose compose-suite <suite_id> --approve-scope ...  # single suite only when user asked
```

- **Subscriber bindings (default on):** after successful compose, **`subscriber-bindings.json`** is merged from composed xlsx (`calling_number` /

- `imsi` / `account_number` per workbook basename). If the file already has values (`default` or `workbooks`), those are **applied to the fresh xlsx**

- first (plan defaults overridden). The sync then fills only empty fields — manual values survive a re-compose; `--subscriber-bindings-sync-mode`

- `overwrite` mirrors the composed xlsx instead. Use **`--no-apply-subscriber-bindings`** to keep

- plan-only subscribers in xlsx; **`--no-sync-subscriber-bindings`** to skip JSON updates. Handoff `compose-manifest.json` records

- `subscriber_bindings_*`.

- **`--report-only`** — banners + `compose-report.md` without writing xlsx (chat review); no subscriber sync/apply.

- At start, re-runs **`prepare_sandbox_runner_contract`** (tpl + canonical `values`) so sandbox families stay runnable even if discover was skipped.

- Each suite prints a **phase banner** (stderr): output name, filters, estimated vs actual rows.

- After compose, paste the table from **`compose-report.md`** into chat.

`compose-suites` defaults to **composable-only** (matches discover’s “compose now” list). Use `--all-discovered` to attempt every suite in the draft
(legacy behaviour).

### Curated rows for runner (not full Costcode explosion)

Rate-plan compose can emit **too many** rows if every Costcode / RatingElement band is included (e.g. thousands of “Special numbers”). Each
`er_profiles[*]` entry may set **`case_selection`**:

| Field | Meaning |
|-------|---------|
| `max_rows` | Executable layer-2 cap in **`bulk-rating-filters.md`** / preset (`case_selection`) |
| `exclude_b_regex` | Drop wildcard numbers (e.g. `[Xx]` like legacy `build-fre-numbers-input.js`) |
| `require_numeric_b` | Keep only digit/`+` B values |
| `sample_mode` | `spread` (evenly across sorted list, default), `first`, or `random` + `random_seed` |

Discover no longer silently caps rows. **`scope-preview --qa-checklist`** is for chat before compose (layer 2 in **`bulk-rating-filters.md`**). If
**executable** row count **> row_confirm_threshold** (200), pass **`--row-selection full|shorten`** on compose:

- **`full`** — compose with MD filters and **`max_rows` unchanged**; approves large suites (intl 328).

- **`shorten`** — cap to **`shorten_cap`** only where MD has no stricter `max_rows`.

Do not write `row_selection` into MD unless the user asked → `persist-compose-policy`. Tune **`max_rows`** and patterns in layer 2; do not use
`shorten` to mask missing filters.

Config resolution (`--config-source auto`, **default**):

1. Sandbox draft from discover (if present)

1. Else promoted `tests-ddrs/ddrs-project.json`

1. Else error: run discover first

Use `--config-source project` only after user promoted the draft.

### 3. Validate / adapt / promote

- **`--soft-repo-gate`:** skip runner validate; point user to handoff commands for later.

- Otherwise: `ddrs.pyz validate` on sandbox xlsx with `--project ddrs-bulk-usage/tests-ddrs` (or promoted `tests-ddrs/input/…` at repository root).

- If **`values` still empty** after compose (no canonical brownfield): **`ddrs-adapt-template`** with OCS reference — greenfield only.

- Never hand-edit sandbox `family.json` unless adapt/promote; the tool merge preserves design `usage_types` and only fills missing `values`.

- **Promote** workbooks and optionally plan only when user confirms.

## Branch A — user matrix with ER

User-supplied matrix still goes through discover or a hand-edited **sandbox plan** with `matrix-fill` — never assume project `ddrs-project.json`
exists.

## Hard rules

- Never ask the user to author `ddrs-project.json` as a prerequisite.

- Never invent ER without matrix or agreed rate-plan recipe.

- Never substitute canonical `tests-ddrs/input/*.xlsx` for composed output.

- One compose call → one suite → one xlsx.

- **Never** pass `--approve-scope` without **explicit scope approval** in this conversation (see **Chat gates**).

- **Never** treat a slash invoke or pre-existing sandbox filters as scope approval for the current rate plan.
