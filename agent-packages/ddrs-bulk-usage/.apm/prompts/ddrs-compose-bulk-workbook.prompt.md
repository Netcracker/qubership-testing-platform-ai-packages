---
description: From Rate_plan_Configuration — QA intent, discover, compose bulk input xlsx into sandbox.
---

# DDRS compose bulk workbook

Single entry: **`/ddrs-compose-bulk-workbook`**. Follow **`ddrs-compose-bulk-workbook/SKILL.md`** (includes QA intent compile — no separate slash
command). Run `ddrs_compose` and `ddrs.pyz` yourself.

## User input (required)

- **`Rate_plan_Configuration_*.xlsx`**

- Scope / ER in **`bulk-rating-filters.md`** only as **`## QA intent`** (words). Agent compiles the rest inside this same flow.

## Examples

```text
/ddrs-compose-bulk-workbook
/ddrs-compose-bulk-workbook path/to/Rate_plan_Configuration_*.xlsx
```

## One flow (do not split for the user)

1. Rate plan path → `init-filters` if needed.

1. `discover-suites --force` when suite list / `suites-draft.md` needed for QA ER intent.

1. QA updates **`## QA intent — scope`** and **`## QA intent — ER`** (chat or MD).

1. **Inside this command:** `show-qa-intent` → translate to compiled MD → `apply-compiled` → `preview-er-sample` → confirm in chat →
`stamp-compiled-metadata`.

1. `scope-preview --qa-checklist` → `filters-validate --rate-plan …`.

1. **STOP (turn 1):** paste checklist; ask **approve scope?**; if rows are more than the threshold ask **`full` / `shorten`**; ER samples if layer 0 has ER intent. Do
**not** compose yet unless the user’s message already approved scope + row policy.

1. **Turn 2 (after user yes):** `compose-suites --approve-scope` (+ chosen `--row-selection`) → `validate` → handoff.

Diagram gates: `docs/MODULE-OVERVIEW.md`. Skill detail: **Chat gates** in `ddrs-compose-bulk-workbook/SKILL.md`.

## Never

- Ask the user to run a separate “compile intent” or “scope-only” slash command.

- Ask QA to edit `sampling_preset`, `er_strategy`, or executable keys in MD.

- `compose-suites` without `--approve-scope` or before intent is compiled when layer 0 is non-empty.

- `compose-suites` in the **same turn** as the first scope checklist without explicit user approval in that message.

- Treat `--approve-scope` as a substitute for QA **yes** in chat.
