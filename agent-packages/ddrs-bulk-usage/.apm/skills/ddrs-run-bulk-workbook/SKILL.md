---
name: ddrs-run-bulk-workbook
description: >-
  Slash command /ddrs-run-bulk-workbook: local bulk run via tools/ddrs/ddrs.pyz (validate, dry-run, real run +
  Allure). Agent asks for workbook and env when omitted. Triggers on /ddrs-run-bulk-workbook, run bulk workbook.
---

# Run a DDRS bulk workbook locally

## What “local run” means

**Local run = `python tools/ddrs/ddrs.pyz`** in the test repository (validate / run). Same as the team PowerShell demo. Not the container runner, not
legacy `bulk-runner.js`.

Work from the **repository root** (parent of `tools/ddrs/`).

## User entry (slash)

**`/ddrs-run-bulk-workbook`** — optional: `<workbook>.xlsx`, `sandbox`, env filename, `dry` only.

**Interaction order** (skip steps the user already gave in the message):

1. **Tooling preflight** — `ddrs.pyz` + Seagull (real run).

1. **Workbook** — ask if no workbook is named.

1. **Environment** — ask if no env file is named.

1. **`validate` → `dry-run` → real `run`** (unless user asked dry-only).

1. Report **Allure** path + `.result.xlsx`.

Ask for the workbook and the env when the lists have more than one entry; when exactly one workbook or one env file
exists, confirm it in chat. Ask with the structured question tool of the harness when it has one
(in OpenCode it is `AskQuestion`); otherwise ask in chat.

If validate/run fails because **subscriber MSISDN/IMSI/account** no longer match TDM, delegate to **`/ddrs-apply-subscribers`** — do not re-compose
from the rate plan for subscriber-only fixes.

---

## Step A. Tooling preflight (do first)

### A1. `ddrs.pyz` archive

Check **`tools/ddrs/ddrs.pyz`** under the repository root.

If **missing**:

- **Stop** the run pipeline.

- Tell the user the local runner archive is not in the project.

- Ask them to **copy or build** `ddrs.pyz` into `tools/ddrs/` (from `atp3-ddrs-runner` build) **or** give the absolute path to an existing `ddrs.pyz`

- if the agent should invoke that path instead of `tools/ddrs/ddrs.pyz`.

Do not invent a substitute runner.

### A2. Seagull (real run only; skip for dry-run-only)

Resolve executable (first hit):

1. Path user gave in the slash message or chat.

1. `SEAGULL_BINARY`.

1. `tests-ddrs/ddrs-local.json` → `"seagull": "…"`.

1. Well-known in-repository copies: `tests-ddrs/seagull/seagull.exe`, `ddrs-bulk-usage/tests-ddrs/seagull/seagull.exe`.

1. Sibling install: `../Seagull/seagull.exe` relative to repository (if present).

If **still not found** and the user wants a **real** run (not dry-only):

- **Stop** before `run` without `--dry-run`.

- Notify: Seagull is required for sending usages.

- Ask the user to either **pass `--seagull "C:/…/Seagull/seagull.exe"`** (full install outside the repository is fine) **or** **drop** `seagull.exe` (+

- `cygwin1.dll`, `lib*.so`) into `tests-ddrs/seagull/` and retry.

- Optionally offer to save the path in `tests-ddrs/ddrs-local.json` after they confirm.

---

## Step B. Choose workbook (if not in user message)

Discover **input workbooks** (exclude `*.result.xlsx`):

| Tree | Glob |
|------|------|
| Promoted | `tests-ddrs/input/*.xlsx` |
| Sandbox | `ddrs-bulk-usage/tests-ddrs/input/*.xlsx` |

If **no workbook** was named:

1. Build the union of existing files (label each option: `promoted: fre-numbers-voice.xlsx` vs `sandbox: voice-mt.xlsx`).

1. Ask: “Which workbook to run?” — one option per file (filename + tree).

1. If one tree is empty, only list the other.

If the user named only a **short name** (e.g. `voice-mt.xlsx`), resolve against sandbox first when `ddrs-bulk-usage/tests-ddrs/input/` exists and
compose was recent; otherwise promoted `tests-ddrs/input/`. If ambiguous (file in both), ask.

Derive **`--project`**:

- Promoted path `tests-ddrs/input/<workbook>.xlsx` → **omit** `--project`.

- Sandbox path `ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx` → `--project ddrs-bulk-usage/tests-ddrs`.

---

## Step C. Choose environment (if not in user message)

1. List **`environment-configuration/*.json`** at the **repository root** (not under `TestGeneration/`).

1. If the user did **not** name a file, ask: one option per JSON (label = filename).

1. Use `--env environment-configuration/<chosen>.json` on every `ddrs.pyz run`.

1. Never log passwords or full env contents.

---

## Step D. Validate

```bash
python tools/ddrs/ddrs.pyz validate <workbook-path> [--project <project>]
```

Report schema errors (e.g. `B must be digits`) before real send. `unknown USAGE TYPE` means the USAGE TYPE is not in
any family; `Bulk profile not found` means `ddrs-profile.json` is missing from the `shared-ddrs` chain; `family
<name>: ...` means that family's templates are broken.

---

## Step E. Dry-run

```bash
python tools/ddrs/ddrs.pyz run <workbook-path> \
  --env environment-configuration/<env-filename> \
  [--project <project>] \
  --dry-run
```

Run the dry run always, before every real send. Waive it only when the user explicitly asks for a real run without
a dry run, and record that instruction in the run summary.

---

## Step F. Real run

Get a yes from the user before the run: name the chosen **workbook** and **env**, and say that a re-run sends the
same usages again as new usages in OCS. Run only after the user's yes.

```bash
python tools/ddrs/ddrs.pyz run <workbook-path> \
  --env environment-configuration/<env-filename> \
  [--project <project>] \
  --seagull "<absolute-path-to-seagull.exe>"
```

**Promoted example (team layout):**

```bash
python tools/ddrs/ddrs.pyz run tests-ddrs/input/fre-numbers-voice.xlsx \
  --env environment-configuration/environment-configuration-template-hardcode.json \
  --seagull "C:/path/to/Seagull/seagull.exe"
```

Exit codes: **0** / **1** / **2**. Budget **1800 s** unless `ATP_RUN_TIMEOUT_SECONDS` set. Seagull timeout per
session: `SEAGULL_TIMEOUT_SECONDS` (default 120, max 600).

### A real run needs a console window on Windows

Seagull takes its keyboard setup from the console. Started without one, it stops with `Fatal: Keyboard saved
configuration failure`, and the affected rows become `Broken`. When the output or the result shows that message:

1. Tell the user the run must start from a normal `cmd` window, not from the agent's terminal, and give the command
   for that window: `tests-ddrs\run-bulk-usage.bat <workbook-path>` (from the `tests-ddrs` folder or with the full path).
   `<workbook-path>` is the path of the `<workbook>.xlsx` file; the run command of Step F shows the form. The `.bat` passes
   the same settings, and `SEAGULL_ARG` finds `..\Seagull\seagull.exe`.

1. Do not start Seagull with redirected output to get around this.

The same applies when the agent runs under WSL and Seagull is a Windows binary that cannot open a console from there.

If **exit 255** / `no log produced` from an IDE agent shell, give the user the **same command** to run in **local PowerShell/cmd**.

---

## Step G. Results

| Output | Location |
|--------|----------|
| Result | `<input-dir>/<workbook>.result.xlsx` |
| Allure | `<input-dir>/ddrs-results/<timestamp>/allure-results/` |

Capture `allure results:` from stdout. Optional: `allure generate …`.

The result workbook (`<input-dir>/<workbook>.result.xlsx`) is the input workbook with `STATUS`, `ERROR DESC`,
`SESSION ID`, `BUCKET`, `EVENT COST AR`, `EVENT COST AR (ND)`, and `TC STATUS` (`PASSED`, `FAILED`, or `BROKEN`)
filled.

`BROKEN` means the usage was not judged: an invalid row, Seagull did not start, no `Result-Code`, the time budget
used up, or an ECA SOAP fault. `FAILED` means it was judged and rejected: a `Result-Code` other than 2001, such as
5030, an unexpected CCR sequence, no event found in ECA, or `AR` not equal to `ER`.

Map the common `ERROR DESC` messages:

| `ERROR DESC` contains | Meaning | Next step |
| --- | --- | --- |
| `OCS rejected (Result-Code 5030)` | the OCS does not know the subscriber | check IMSI and MSISDN of the row |
| `unexpected CCR sequence` | template and Seagull disagree | adapt the template (`ddrs-adapt-template`) |
| `no costed event in ECA` | ECA has no event for the Session-Id | check the account, the day in `eca.timezone`, and the rating wait |
| `AR differs from ER` | the charged cost is not the expected cost | the expected cost in the matrix is wrong, or the rate plan differs |
| `OCS still holds the previous peer (5012)` | the runner retries by itself | nothing; if it stays, wait and run again |
| `Fatal: Keyboard` | no console | the console step of the real run |

Summarise failures: `TC ID`, `TC STATUS`, `ERROR DESC`.

---

## Notes

- Do not write canonical `tests-ddrs/` unless the user asked.

- Empty `family.json` `values`: re-compose / discover with brownfield merge.
