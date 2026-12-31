# DDRS bulk compose tools

Deterministic Python helpers for the `ddrs-compose-bulk-workbook` skill.  
**All writes go to** `ddrs-bulk-usage/tests-ddrs/` in the test repository (sandbox).  
Read brownfield artifacts from canonical `tests-ddrs/`.

Module map (data sources A/B/C/D, Mermaid, user gates): [docs/MODULE-OVERVIEW.md](../../docs/MODULE-OVERVIEW.md).

## Install (dev)

```bash
cd tools/compose
pip install -e ".[dev]"
```

## Repository gate

From the ATP3 test repository root:

```bash
python -m ddrs_compose check-repo
python -m ddrs_compose ensure-workspace
```

**Design-only** (no `ddrs.pyz` / no canonical `tests-ddrs`): add `--soft-repo-gate` (and `--no-canonical` when needed) on discover/compose commands.
Runner `validate` is skipped in handoff/manifest.

## Subscriber bindings (compose + post-compose)

**`compose-suites`** / **`compose-suite`** (and **`discover-suites --compose`**) by default:

1. Apply `subscriber-bindings.json` to just-composed xlsx when the file has subscriber fields.

1. Seed/merge the JSON from the final xlsx (`workbooks.<basename>`). By default the sync fills
   only empty fields (manual values survive a re-compose); `--subscriber-bindings-sync-mode
   overwrite` mirrors the composed xlsx instead, except locked entries.

```bash
python -m ddrs_compose compose-suites --repo-root <repo> --approve-scope \
  --no-apply-subscriber-bindings   # plan-only MSISDN in xlsx
python -m ddrs_compose compose-suites --repo-root <repo> --approve-scope \
  --no-sync-subscriber-bindings    # do not update JSON after compose
python -m ddrs_compose compose-suites --repo-root <repo> --approve-scope \
  --subscriber-bindings-sync-mode overwrite   # mirror the composed xlsx into JSON
```

Manual patch after TDM recreate:

```bash
python -m ddrs_compose apply-subscribers --repo-root <repo> --all
python -m ddrs_compose apply-subscribers --repo-root <repo> --workbook international-voice.xlsx --dry-run
```

Bindings default path: `ddrs-bulk-usage/tests-ddrs/design/subscriber-bindings.json` (see `docs/subscriber-bindings.example.json`). Details:
`docs/MODULE-WORKFLOW.md` and `docs/user-guide.md`.

## Scope filters (human Markdown)

```bash

# Generic template
python -m ddrs_compose init-filters --repo-root <repo> \
    --rate-plan path/to/Rate_plan_Configuration.xlsx

# Optional package seed (full layer 1+2 — see docs/seeds/ and init-filters --help)
python -m ddrs_compose init-filters --repo-root <repo> --seed <seed-key> --force \
    --rate-plan path/to/Rate_plan_Configuration.xlsx

# QA checklist for chat (required before compose)
python -m ddrs_compose scope-preview --repo-root <repo> \
    --rate-plan path/to/Rate_plan_Configuration.xlsx --qa-checklist

# Validate filters + executable per-suite sampling (requires --rate-plan when require_filters)
python -m ddrs_compose filters-validate --repo-root <repo> \
    --rate-plan path/to/Rate_plan_Configuration.xlsx
```

QA edits only **`## QA intent`** sections (words). The agent compiles executable sections:

```bash
python -m ddrs_compose show-qa-intent --repo-root <repo>
python -m ddrs_compose apply-compiled --repo-root <repo> --json-file patches.json
python -m ddrs_compose preview-er-sample --repo-root <repo> --suite voice-international
python -m ddrs_compose stamp-compiled-metadata --repo-root <repo>
```

Read **`scope-inventory.md`**. Global event class / charge segment excludes apply at **row** level during compose.  
`discover-suites` applies filters (`scope_applied`, `effective_sampling` per suite).

Compose requires **`--approve-scope`**. Row cap choice for this run: **`--row-selection shorten|full`** (MD row_selection applies only when
`use_persisted_compose_policy: true` from `persist-compose-policy`).

## Design → xlsx (no upfront `ddrs-project.json`)

User input is the **rate plan workbook** only. `discover-suites` compiles the sandbox plan; `compose-suite` consumes it.

```bash

# 1) compile design → suites-draft.md + design/ddrs-project.json + family blueprints + scope-inventory.md
python -m ddrs_compose discover-suites --repo-root <repo> \
    --rate-plan path/to/Rate_plan_Configuration.xlsx --force

# 2) compose (after user confirmed scope in chat)
python -m ddrs_compose compose-suites --repo-root <repo> \
    --approve-scope --row-selection shorten --use-template --strict

# dry-run banners + compose-report.md only:
python -m ddrs_compose compose-suites --repo-root <repo> --approve-scope --report-only

# save row policy to MD after user asks:
python -m ddrs_compose persist-compose-policy --repo-root <repo> --row-selection shorten
```

## Other commands

```bash
python -m ddrs_compose list-event-types path/to/EventTypeDefinition.xlsx
python -m ddrs_compose compose-intl-voice path/to/Rate_plan_Configuration.xlsx --use-template
python -m ddrs_compose workbook-diff ddrs-bulk-usage/tests-ddrs/input/old.xlsx path/to/rate.xlsx
```

## Validate sandbox output

```bash
python tools/ddrs/ddrs.pyz validate ddrs-bulk-usage/tests-ddrs/input/international-voice.xlsx
```

## Tests

```bash
pytest
```
