---
name: ddrs-apply-subscribers
description: >-
  Slash /ddrs-apply-subscribers: replace subscriber MSISDN/IMSI/account in composed sandbox input xlsx after
  customer recreate. Agent updates subscriber-bindings.json and runs apply-subscribers (one book or --all).
  Triggers on apply subscribers, change MSISDN in bulk workbook, customer recreate.
---

# Apply subscriber data to bulk input workbooks

## When to use

- After **`/ddrs-compose-bulk-workbook`**, when TDM recreated the customer and **CALLING NUMBER / IMSI / ACCOUNT NUMBER** (and sometimes **B** for MO

- roaming/SMS) must change **without** full re-compose from the rate plan.

- Before **`/ddrs-run-bulk-workbook`** if validate/run fails due to stale subscriber.

**Compose already syncs + auto-applies** `subscriber-bindings.json` when the file has subscriber fields. Use this skill when numbers **changed after**
that compose (edit JSON or chat values → `apply-subscribers` again). Do **not** re-run compose for subscriber-only fixes.

Do **not** use for ER/rate changes — use compose again.

## User entry

**`/ddrs-apply-subscribers`** — optional: workbook name, suite ID, or “all books”; subscriber fields in chat.

Agent runs `python -m ddrs_compose` — user does not run CLI manually.

## Chat wording (QA does not see CLI)

| Step | Example question |
|------|------------------|
| Scope | Which workbooks to update — **all** sandbox input files or only `international-voice.xlsx` / a suite? |
| Numbers | Confirm **CALLING NUMBER (MSISDN)**, **IMSI**, and **account** for this book (or one default for all). |
| Before write | Show **before/after** on one row (dry-run) — OK? |
| After patch | Subscriber numbers in xlsx are updated. Run **validate/run** on one book? |

When the scope is not in the request, ask: all sandbox input books, or one named book? The other gates take a short
chat question. Ask with the structured question tool of the harness when it has one (in OpenCode it is
`AskQuestion`); otherwise ask in chat.

## Inputs

| Source | Path / form |
|--------|-------------|
| **Bindings file** | `ddrs-bulk-usage/tests-ddrs/design/subscriber-bindings.json` (example in package `docs/subscriber-bindings.example.json`) |
| **Chat** | One-off `--calling-number`, `--imsi`, `--account-number` with a single `--workbook` |
| **Plan** | Optional `--suite <suite_id>` resolves xlsx from sandbox `ddrs-project.json` |

`workbooks` keys are **filenames only** (`international-voice.xlsx`). Merge rule: `default` then per-workbook overrides.

## Workflow

1. Confirm which workbooks: one file, list from user, or **all** sandbox `input/*.xlsx`.

1. Collect **calling_number**, **imsi**, **account_number** per workbook (or one default for all).

1. Update `subscriber-bindings.json` (create from example if missing).

1. **`apply-subscribers --dry-run`** first when user has not confirmed numbers — paste JSON report (sample before/after) into chat.

1. **`apply-subscribers --all`** or **`--workbook <name>`** (repeat `--workbook` as needed).

1. If user will **re-compose** later with same subscribers → add **`--persist-plan`** (updates `er_profiles[*].subscriber` in sandbox plan).

1. Suggest **`/ddrs-run-bulk-workbook`** validate on one book; do not re-compose unless ER/scope changed.

## CLI (agent)

```bash
python -m ddrs_compose apply-subscribers --repo-root <repo> \
  [--bindings-file ddrs-bulk-usage/tests-ddrs/design/subscriber-bindings.json] \
  --all
python -m ddrs_compose apply-subscribers --repo-root <repo> \
  --workbook international-voice.xlsx
python -m ddrs_compose apply-subscribers --repo-root <repo> \
  --suite voice-roaming-mo --suite sms-mo
python -m ddrs_compose apply-subscribers --repo-root <repo> \
  --workbook sms-usages.xlsx \
  --calling-number 1005... --imsi 00101... --account-number 2001...
```

- Writes only under **`ddrs-bulk-usage/tests-ddrs/input/`** (canonical `tests-ddrs/input/` is read-only unless user gave an explicit full path and

- understands promote).

- Default: clears result-like columns in the sheet for a clean re-run (`--no-clear-results` to keep).

- **B** column updates automatically when sandbox `ddrs-project.json` marks the suite `b_from_subscriber_msisdn`.

## Hard rules

- Never full **compose-suites** only to swap subscriber — use this skill.

- Do not patch without subscriber values (bindings or CLI flags).

- After apply, **do not** claim validate passed unless you ran `ddrs.pyz validate`.

## Troubleshooting (agent must fix, not ask user to run compose again)

| Symptom | Likely cause | Recovery |
|---------|----------------|----------|
| `invalid JSON` / `UTF-8 BOM` on `subscriber-bindings.json` | File saved with PowerShell `Set-Content -Encoding utf8` (BOM) or broken JSON | Run `python -m ddrs_compose normalize-subscriber-bindings --repo-root <repository>`, then **retry** `apply-subscribers`. Compose reads BOM-tolerant JSON; normalize rewrites a clean file. |
| `subscriber bindings: …` WARNING during compose, xlsx built | Bad bindings at apply/sync time | Normalize bindings (above) or fix JSON → **`apply-subscribers`** for affected workbooks (compose output is still valid). |
| Apply skipped / empty binding | Missing `calling_number` / `imsi` / `account_number` in JSON or CLI | Fill bindings or pass `--calling-number` / `--imsi` / `--account-number` with `--workbook`. |
| Numbers unchanged after apply | Wrong workbook key (must be basename, e.g. `voice-mt.xlsx`) or dry-run only | Match `workbooks` keys to input filenames; run without `--dry-run`. |

When writing bindings from automation, prefer **UTF-8 without BOM** (Python `write_text(..., encoding="utf-8")`, PowerShell **`utf8NoBOM`**).
