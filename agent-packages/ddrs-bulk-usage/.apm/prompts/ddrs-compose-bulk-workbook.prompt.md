---
description: From Rate_plan_Configuration — QA intent, discover, compose bulk input xlsx into sandbox.
---

# DDRS compose bulk workbook

Single entry: **`/ddrs-compose-bulk-workbook`**. Follow **`ddrs-compose-bulk-workbook/SKILL.md`** (includes QA intent compile — no separate slash command). Run `ddrs_compose` and `ddrs.pyz` yourself.

## User input (required)

- **`Rate_plan_Configuration_*.xlsx`**
- Scope / ER in **`bulk-rating-filters.md`** only as **`## QA intent`** (words). Agent compiles the rest inside this same flow.

## Examples

```
/ddrs-compose-bulk-workbook
/ddrs-compose-bulk-workbook path/to/Rate_plan_Configuration_V5.6.xlsx
```

## One flow (do not split for the user)

1. Rate plan path → `init-filters` if needed.
2. `discover-suites --force` when suite list / `suites-draft.md` needed for QA ER intent.
3. QA updates **`## QA intent — scope`** and **`## QA intent — ER`** (chat or MD).
4. **Inside this command:** `show-qa-intent` → translate to compiled MD → `apply-compiled` → `preview-er-sample` → confirm in chat → `stamp-compiled-metadata`.
5. `scope-preview --qa-checklist` → `filters-validate --rate-plan …`.
6. Scope approval in chat → `compose-suites --approve-scope` → `validate` → handoff.

## Never

- Ask the user to run a separate “compile intent” or “scope-only” slash command.
- Ask QA to edit `sampling_preset`, `er_strategy`, or executable keys in MD.
- `compose-suites` without `--approve-scope` or before intent is compiled when layer 0 is non-empty.