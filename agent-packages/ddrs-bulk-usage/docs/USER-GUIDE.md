# DDRS bulk — user guide

How to **use** the `ddrs-bulk-usage` module in your test repository: what to prepare, where files live, filters, local run, and CI via ATP assistant.

**How the module works inside** (compose pipeline, ER, adapt, agents): [MODULE-WORKFLOW.md](MODULE-WORKFLOW.md).  
**Diagrams and command index:** [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md).

---

## Install (once per test repository)

```bash
apm install --target claude <your-apm-catalog>/agent-packages/ddrs-bulk-usage@<branch>
```

Use the install line from your organization’s APM / package catalog (path or Git remote your team documents).

Activation is manual after install: run
`python -m pip install apm_modules/<your-apm-catalog>/agent-packages/ddrs-bulk-usage/tools/compose`
(see the README of the package for the alternatives and for the optional lifecycle block that runs this at every install
and update).  
The same `apm install` pulls **seagull-diameter-scenarios** (transitive dependency) — used by **`/ddrs-adapt-template`** to decode reference logs
without `ddrs.pyz`.
Optional for pipeline runs: install the **atp-tests-assistant** package the same way and follow its user guide.

**Python 3.9+** is required on the machine where the agent runs shell commands (compose, adapt decode, lint).

---

## What you do in chat (slash commands)

| Command | You bring | You get |

|---------|-----------|---------|

| **`/ddrs-compose-bulk-workbook`** | Rate plan xlsx (+ optional event catalog, filter intent in words) | Sandbox **`input/*.xlsx`** + design artifacts |

| **`/ddrs-adapt-template`** | Family name + Seagull log (path or chat attachment), or folder of decoded step XML | Updated `scenario.xml.tpl` / `family.JSON` (no `ddrs.pyz` required for adapt) |

| **`/ddrs-apply-subscribers`** | New MSISDN/IMSI/account (chat or JSON file) | Patched input workbooks |

| **`/ddrs-run-bulk-workbook`** | Workbook name, env (agent asks if needed) | validate / dry-run / run, Allure, `.result.xlsx` |

You do **not** run `python -m ddrs_compose` or edit `ddrs-project.JSON` by hand for a normal compose — the agent does that.

---

## Input data (what to prepare)

| Input | Required? | Notes |

|-------|-----------|--------|

| **`Rate_plan_Configuration_*.xlsx`** | **Yes** for compose | Main design workbook |

| **`EventTypeDefinition_*.xlsx`** | Optional | Product event names for scope filters; often beside rate plan |

| **`bulk-rating-filters.md`** | Recommended | You write **QA intent** in prose (see below); agent compiles the rest |

| **`subscriber-bindings.JSON`** | Optional | Customer MSISDN/IMSI/account per book; example: [subscriber-bindings.example.json](subscriber-bindings.example.json) |

| Ready **`*.xlsx`** | Optional | Skip compose → go to run/validate only |

---

## Where files live (test repository)

**Sandbox** (compose/adapt default; safe to iterate):

```text
ddrs-bulk-usage/
  handoff.md
  compose-manifest.json
  tests-ddrs/
    design/                    ← filters, plan, reports, subscriber-bindings.json
    input/                     ← *.xlsx to run; *.result.xlsx after run
    shared-ddrs/bulk/<family>/ ← family.json, scenario.xml.tpl, …
tests-ddrs/                    ← canonical brownfield; copy here only when you “promote”
```

| Path | You edit? | Purpose |

|------|-----------|---------|

| `design/bulk-rating-filters.md` | **Yes** — only `## QA intent` sections | Scope and ER in your words |

| `design/subscriber-bindings.JSON` | **Yes** — customer numbers | Optional; compose can sync/apply. Save as **UTF-8 without BOM** (PowerShell: `-Encoding utf8NoBOM`); agent can run `normalize-subscriber-bindings` if a save tool added a BOM. |

| `design/scope-inventory.md`, `ddrs-project.JSON`, `compose-report.md` | No (agent) | Plan and reports |

| `input/<book>.xlsx` | Usually no (compose output) | Runner input |

| `tests-ddrs/input/`, `tests-ddrs/shared-ddrs/` | Promote only | Shared CI / brownfield templates |

Suggested `.gitignore` in the test repository: `ddrs-bulk-usage/temp/`, `**/ddrs-local.JSON`, `input/*.result.xlsx`, `input/ddrs-results/` (see
[README.md](../README.md)).

---

## Filters — where and how to fill

1. After first compose prep, the agent creates  
   `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md`  
   (from [bulk-rating-filters.template.md](bulk-rating-filters.template.md) or a project seed).

1. **You edit only:**

   - `## QA intent — scope` — what is in/out of bulk (plain language).

   - `## QA intent — ER` and `### <suite_id>` — how expected cost should be derived (plain language).

1. **Do not edit** `## Event types`, `## Per suite overrides`, `## Compiled metadata` — the agent rewrites them after translating your intent.

Examples: [bulk-rating-filters.example.md](bulk-rating-filters.example.md). Layer legend:
[bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md).

Use **`/ddrs-compose-bulk-workbook`**; the agent runs discover → shows scope checklist → asks approval → compose.

---

## Adapt template — what you need

| Item | Required for adapt? |

|------|---------------------|

| Python 3.9+ | **Yes** |

| `apm install` of **ddrs-bulk-usage** (installs **seagull-diameter-scenarios** too) | **Yes** |

| Reference **Seagull log** or decoded `*_sent_CCR.xml` folder | **Yes** |

| `shared-ddrs/bulk/<family>/` (`dictionary.xml` or shared bulk dictionary) | **Yes** |

| `tools/ddrs/ddrs.pyz` | **No** (optional full workbook validate after adapt) |

| `seagull.exe` | **No** |

---

## Local run — what must be in the repository

| Item | Location |

|------|----------|

| Runner | `tools/ddrs/ddrs.pyz` |

| Env JSON | `environment-configuration/<env>.JSON` (e.g. `environment-configuration-template-hardcode.JSON`) |

| Seagull (real run) | Path in chat, or `tests-ddrs/ddrs-local.JSON` → `"seagull": "C:/…/seagull.exe"` (gitignored) |

| Brownfield families (optional) | `tests-ddrs/shared-ddrs/bulk/<family>/` — merged into sandbox on discover |

**Slash:** `/ddrs-run-bulk-workbook` or `/ddrs-run-bulk-workbook voice-mt.xlsx` (agent picks env and steps).

**Manual examples** (from repository root):

Sandbox workbook:

```bash
python tools/ddrs/ddrs.pyz validate ddrs-bulk-usage/tests-ddrs/input/voice-mt.xlsx \
  --project ddrs-bulk-usage/tests-ddrs

python tools/ddrs/ddrs.pyz run ddrs-bulk-usage/tests-ddrs/input/voice-mt.xlsx \
  --project ddrs-bulk-usage/tests-ddrs \
  --env environment-configuration/environment-configuration-template-hardcode.json \
  --dry-run

python tools/ddrs/ddrs.pyz run ddrs-bulk-usage/tests-ddrs/input/voice-mt.xlsx \
  --project ddrs-bulk-usage/tests-ddrs \
  --env environment-configuration/environment-configuration-template-hardcode.json \
  --seagull "C:/path/to/Seagull/seagull.exe"
```

After **promote**, workbook under `tests-ddrs/input/` — same commands **without** `--project`.

Results: `<book>.result.xlsx` beside the input; Allure under `input/ddrs-results/<timestamp>/`.

---

## Run on GitLab pipeline (ATP assistant)

Use when you want the **ATP3 DDRS runner in CI**, not Seagull on your PC.

### Setup

1. Install **atp-tests-assistant** in the same test repository (see that package’s `docs/user-guide.md` after install).

1. Create **`.atp-assistant/config.JSON`** at the **test repository root** (copy from atp-tests-assistant `docs/config.example.JSON`).

1. **GitLab token** — not in `config.JSON`: set env `GITLAB_TOKEN` or first line of `.atp-assistant/gitlab-token` (gitignore). Needs permission to
**run pipeline** on the ATP pipeline project.

### Settings that matter for DDRS bulk

File: `.atp-assistant/config.JSON`

| Key | Meaning |

|-----|---------|

| `GITLAB_URL` | GitLab base URL |

| `GITLAB_PROJECT_ID` | ATP **pipeline** project (not the test repository) |

| `GITLAB_REF` | Branch of the pipeline project |

| `RUN_TESTS_CONFIRM` | `true` — agent asks before each run (recommended) |

| `variables` | Sent to GitLab when starting the pipeline |

Inside **`variables`** (typical DDRS bulk scope run):

| Variable | Example / role |

|----------|----------------|

| `ATP_APPLICATION_VERSION` | Runner image, e.g. `atp3-ddrs-runner:2.0.0-…` |

| `ATP_TESTS_GIT_REPO_URL` | URL of **this** test repository |

| `ATP_TESTS_GIT_REPO_BRANCH` | Branch pipeline checks out (must contain your xlsx path) |

| `PIPELINE_RUNTIME_CONFIG` | Pipeline env file, e.g. `environments/atp3dev-devops-orchestrator.yaml` |

| `EXECUTION_TYPE` | `scope` for a workbook path, or `test` for a named test case |

| `EXECUTION_NAME` | Path in repository, e.g. `ddrs-bulk-usage/tests-ddrs/input/voice-mt.xlsx` or `tests-ddrs/input/voice-mt.xlsx` after promote |

| `EXTRA_VARS` | Comma-separated runner overrides, e.g. `DDRS_OCS_HOST=…,DDRS_OCS_PORT=3868,DDRS_ECA_HOST=…,DDRS_ECA_USER=…,DDRS_ECA_PASS=…` |

| `ENABLE_JIRA_INTEGRATION`, `SEND_WEBEX_NOTIFICATION` | Optional notifications |

**Passwords:** keep `DDRS_ECA_PASS` (and similar) only in local `config.JSON` or pass once via agent `--set EXTRA_VARS=…` — do not commit secrets.

Change environment for one run: **`/atp-set-environment`** `<name>` (sets `PIPELINE_RUNTIME_CONFIG`).  
Show or edit config: **`/atp-config`**.

### Chat commands

| You say | Agent does |

|---------|------------|

| `/atp-run-tests` run scope `ddrs-bulk-usage/tests-ddrs/input/voice-mt.xlsx` | Sets vars, shows table, starts pipeline after confirm |

| `/atp-run-tests` on `CI-Ivory` (example env name) | `atp-environment-set` then run with that `PIPELINE_RUNTIME_CONFIG` |

| Change branch for this run | `--set ATP_TESTS_GIT_REPO_BRANCH=my-branch` |

The pipeline clones **`ATP_TESTS_GIT_REPO_BRANCH`** — commit or push workbooks (sandbox or promoted path) to that branch before CI run.

Many test repos add a short **`.atp-assistant/README.md`** beside `config.JSON` with team-specific pipeline project ID and example `EXECUTION_NAME`
paths.

---

## Promote (optional)

When sandbox books are approved, ask the agent to **promote**: copy `ddrs-bulk-usage/tests-ddrs/input/` (and families if needed) into `tests-ddrs/`.
Then local run and `EXECUTION_NAME` can use `tests-ddrs/input/…` without `--project`.

---

## See also

- [MODULE-WORKFLOW.md](MODULE-WORKFLOW.md) — full compose / filters / adapt / subscribers

- [README.md](../README.md) — package layout, safety

- [tools/compose/README.md](../tools/compose/README.md) — agent CLI reference
