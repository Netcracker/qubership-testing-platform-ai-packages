---
name: ddrs-bulk-rating-scope
description: >-
  Scope and QA intent rules for bulk-rating-filters.md: used inside /ddrs-compose-bulk-workbook only (not a
  separate user slash command). Triggers when compose needs scope, filters, ER intent compile.
---

# DDRS bulk rating scope (part of compose flow)

**User-facing entry:** only **`/ddrs-compose-bulk-workbook`**. This skill is the **agent playbook** for scope / QA intent / compiled filters — do
**not** tell the user to run a separate scope command.

## Purpose

Limit which rate-plan design rows become DDRS bulk workbook cases. Without agreed filters, compose may emit **thousands** of rows unsuitable for the
bulk runner.

## Layers in `bulk-rating-filters.md`

| Layer | Who edits | MD sections |

|-------|-----------|-------------|

| **0 — QA intent** | **QA (words only)** | `## QA intent — scope`, `## QA intent — ER` + `### <suite_id>` |

| **1 — Horizontal scope** | **Agent (compiled)** | Event types, rate plans, event classes, charge segments |

| **2 — Sampling** | **Agent** | `## Per suite overrides` — `sampling_preset`, patterns, `max_rows` |

| **2b — ER recipe** | **Agent** | Same per-suite block — `er_preset`, `er_strategy`, divisor, pulse match, catalog paths |

**QA does not write** `sampling_preset`, `er_strategy`, or other executable keys. The agent compiles layer 0 → layers 1/2/2b in the **same compose
run** before `filters-validate`.

Reference files (package):

- `docs/bulk-rating-qa-scope-layers.md` — layer 0 + compiled layers

- `docs/bulk-rating-filters.example.md` — full example MD for agents to copy shape from

- `docs/bulk-rating-filters.template.md` — `init-filters` skeleton

**Compose is blocked** until the user approves scope on the CLI (`--approve-scope`). Row policy for this run uses **`--row-selection`** on the CLI,
not silent values in Markdown (unless `use_persisted_compose_policy: true` was saved via `persist-compose-policy`).

## Files (sandbox)

| File | Role |

|------|------|

| **`ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md`** | **QA:** layer 0 only. **Agent:** compiled sections + metadata |

| **`ddrs-bulk-usage/tests-ddrs/design/scope-inventory.md`** | Auto-generated inventory from rate plan — **read only** |

| **`ddrs-bulk-usage/tests-ddrs/design/compose-report.md`** | After compose — summary table |

Template: `docs/bulk-rating-filters.template.md`. Example: `docs/bulk-rating-filters.example.md`.

## Compile QA intent (steps inside `/ddrs-compose-bulk-workbook`)

After QA edits **layer 0** (or when `show-qa-intent` reports stale metadata), **before** `scope-preview --qa-checklist`:

```bash
python -m ddrs_compose show-qa-intent --repo-root <repo>
python -m ddrs_compose apply-compiled --repo-root <repo> --json-file <patches.json>

# patches.json: { "<suite_id>": { "sampling_preset": "...", "er_preset": "...", ... }, ... }
python -m ddrs_compose preview-er-sample --repo-root <repo> --suite <suite_id>
python -m ddrs_compose stamp-compiled-metadata --repo-root <repo>
```

1. Paste **mapping table** into chat (QA words → keys / `er_recipe_presets` / `list-strategies`).

1. Update layer **1** bullets (Event types, rate plans, …) from intent + `scope-inventory.md`.

1. Use **`apply-compiled`** for per-suite sampling + ER keys; never ask QA to type YAML keys.

1. **`preview-er-sample`** + QA confirm before `stamp-compiled-metadata`.

1. If no registered strategy fits QA ER words — implement in `er_profiles.py` + tests, then re-run 0.5.

## Step order (when `ddrs-compose-bulk-workbook` runs)

Executed by the compose skill — numbered for reference only.

1. **`Rate_plan_Configuration_*.xlsx`** (+ optional **`EventTypeDefinition_*.xlsx`**).

1. **Init filters** — generic template (`default`), package examples (`--seed example` or `--seed regression` from `docs/seeds/`), or another `--seed`
key documented for **this** test repository:

```bash
python -m ddrs_compose init-filters --repo-root <repo> \
  --rate-plan "<Rate_plan_Configuration_*.xlsx>"

# Optional: pre-filled layers when the project documents a package seed (see docs/seeds/):
python -m ddrs_compose init-filters --repo-root <repo> --seed <seed-key> --force \
  --rate-plan "<Rate_plan_Configuration_*.xlsx>"
```

Do **not** hardcode operator or repository names in chat. Seed keys and paths come from the user’s test repository docs or `init-filters --help`.

1. **QA checklist in chat** (required before any compose):

```bash
python -m ddrs_compose scope-preview --repo-root <repo> \
  --rate-plan "<path>" --qa-checklist
```

Paste the full output into chat (includes **Executable sampling** — preset, row counts, `max_rows`). Ask the user/QA to confirm or edit
**`bulk-rating-filters.md`** (horizontal scope + per-suite `sampling_preset` / band patterns / caps).

1. **Validate** after MD edits (include rate plan so per-suite **executable** rules are checked):

```bash
python -m ddrs_compose filters-validate --repo-root <repo> \
  --rate-plan "<Rate_plan_Configuration_*.xlsx>"
```

Each in-bulk suite must have **`sampling_preset`** or explicit **`cost_groups_allow` / `band_allow_patterns`**. **`intent_note` alone is ignored** by
compose.

1. **`discover-suites --rate-plan … --force`** (no `--compose` until user answered in chat).

1. **Compose** only after explicit user confirmation in chat:

```bash
python -m ddrs_compose compose-suites --repo-root <repo> \
  --approve-scope [--row-selection shorten|full] [--use-template] [--strict]
```

If any suite has **executable rows > row_confirm_threshold** (default 200), **`--row-selection` is required** for that run.

**`--row-selection` meaning (compose policy, not layer 1/2 filters):**

| Value | Effect |

|-------|--------|

| *(omit)* | Use **`bulk-rating-filters.md`** as-is (`max_rows`, presets, patterns). Blocked if executable rows > threshold until user picks `full` or `shorten`. |

| **`full`** | Same MD sampling (**keeps** per-suite `max_rows`). Confirms you accept suites above threshold (e.g. intl 328). Does **not** strip MD caps. |

| **`shorten`** | Apply **`shorten_cap`** (default 200) only when MD has **no lower** `max_rows`; does not inflate 89→200. |

1. **Optional** — ask whether to save row policy for future runs. If yes:

```bash
python -m ddrs_compose persist-compose-policy --repo-root <repo> \
  --row-selection shorten|full [--suite <id> ...]
```

Or one step: `compose-suites … --save-compose-policy` (only after user said to persist).

## Agent must not

- Run `compose-suites`, `compose-suite`, or `discover-suites --compose` without **`--approve-scope`**.

- Pass **`--approve-scope`** until the user explicitly approved scope in chat (**`GATE_SCOPE`** in `ddrs-compose-bulk-workbook` → **Chat gates**;

- `--approve-scope` ≠ chat approval).

- Write `row_selection` into `bulk-rating-filters.md` before the user confirms (use CLI, then `persist-compose-policy` if they want MD).

- Use `--i-know-no-filters` (CI/dev escape hatch only).

## Five-step QA logic (project-specific)

Document in the filters file with QA; do not invent scope silently:

1. Event types — **allow** only online/Diameter (confirm with QA/BA).

1. Rate plans — deny_patterns / exclude / allow whitelist.

1. One rate plan per compose slice where possible.

1. Event class / charge segment exclusions (offline / special logic → outside bulk).

1. Compose after scope approved **in chat**, then CLI `--approve-scope` (see compose skill **Chat gates**).

After compiled scope passes `filters-validate`, the **same** `/ddrs-compose-bulk-workbook` run continues with `compose-suites`.
