# ddrs-bulk-usage

Skills and compose tools for DDRS bulk usage workbooks (schema v2) and local runs via `tools/ddrs/ddrs.pyz`.

**Design:** [docs/AGENT-DESIGN.md](docs/AGENT-DESIGN.md) (§3.5 agent workspace).  
**User guide (short — inputs, folders, filters, local + pipeline run):** [docs/user-guide.md](docs/user-guide.md).  
**How the module works (compose, ER, adapt, subscribers):** [docs/MODULE-WORKFLOW.md](docs/MODULE-WORKFLOW.md).  
**Module overview (Mermaid, data sources, QA checkpoints):** [docs/MODULE-OVERVIEW.md](docs/MODULE-OVERVIEW.md).  
**QA: ER formula in filters (prose → compose):** [docs/ER-RECIPE-REFERENCE.md](docs/ER-RECIPE-REFERENCE.md) · template
[bulk-rating-filters.template.md](docs/bulk-rating-filters.template.md) · example
[bulk-rating-filters.example.md](docs/bulk-rating-filters.example.md).

## Agent workspace (test repository)

Generated files go to a **sandbox**, not canonical `tests-ddrs/`:

```text
ddrs-bulk-usage/
  handoff.md
  compose-manifest.json
  tests-ddrs/
    design/
    input/
    shared-ddrs/
ddrs-bulk-usage/temp/          # scratch (recommended .gitignore)
tests-ddrs/                    # canonical — read brownfield; promote when approved
```

Suggested `.gitignore` lines in the test repository:

```gitignore
ddrs-bulk-usage/temp/
ddrs-bulk-usage/tests-ddrs/input/*.result.xlsx
ddrs-bulk-usage/tests-ddrs/input/ddrs-results/
**/ddrs-local.json
```

## Slash commands (user)

After `apm install`, use in chat:

| Command | Purpose |
| ------- | ------- |
| **`/ddrs-compose-bulk-workbook`** | From `Rate_plan_Configuration_*.xlsx` → discover → compose input xlsx into sandbox (no upfront `ddrs-project.json`) |
| **`/ddrs-adapt-template`** | Adapt `shared-ddrs/bulk/<family>/` to your OCS (log or decoded XML → AVP diff; no pyz required) |
| **`/ddrs-apply-subscribers`** | Patch subscriber fields in sandbox input xlsx after customer recreate |
| **`/ddrs-run-bulk-workbook`** | Validate, dry-run, local run |

Prompt sources: `.apm/prompts/*.prompt.md` → deployed to `.claude/commands/` and/or `.cursor/commands/` in the test
repository. Codex targets do not receive prompts; the instructions file is the always-deployed channel there.

## Skills (agent)

| Skill | Purpose |
| ----- | ------- |
| [**ddrs-compose-bulk-workbook**](.apm/skills/ddrs-compose-bulk-workbook/SKILL.md) | Workflow behind `/ddrs-compose-bulk-workbook` |
| [ddrs-bulk-rating-scope](.apm/skills/ddrs-bulk-rating-scope/SKILL.md) | Scope / QA intent rules — **used inside** `/ddrs-compose-bulk-workbook` (not a separate slash command) |
| [**ddrs-apply-subscribers**](.apm/skills/ddrs-apply-subscribers/SKILL.md) | Workflow behind `/ddrs-apply-subscribers` |
| [**ddrs-run-bulk-workbook**](.apm/skills/ddrs-run-bulk-workbook/SKILL.md) | Workflow behind `/ddrs-run-bulk-workbook` |
| [ddrs-adapt-template](.apm/skills/ddrs-adapt-template/SKILL.md) | Adapt bulk templates to OCS (sandbox or canonical) |

Removed skills: ddrs-build-workbook (the compose matrix branch covers it) and ddrs-run-local
(ddrs-run-bulk-workbook covers it). Their historical texts live in [docs/deprecated/](docs/deprecated/).

## Compose tools (Python)

[tools/compose/README.md](tools/compose/README.md) — `python -m ddrs_compose` with repository gate, intl voice compose, suite/family discovery, workbook
diff.

**Compiled plan** (output of `discover-suites`, not user input): schema [docs/ddrs-project.schema.json](docs/ddrs-project.schema.json), example
[docs/ddrs-project.example.json](docs/ddrs-project.example.json).

## Self-test

```bash
python agent-packages/ddrs-bulk-usage/tests/selftest.py
```

The self-test runs the pytest tests of `tools/compose/tests` and the tests of the adapt lint script and the SKILL.md
frontmatter. It needs pytest, openpyxl, and pyyaml; when one is missing, it reports a skipped run and exits 0. The run
is mandatory on a machine that changed this package and optional on one that did not. CI installs the dependencies
before the run (see `.github/workflows/package-tests.yaml`).

## Prerequisites (test repository)

| Activity | Needs |
|----------|--------|
| **Adapt** (`/ddrs-adapt-template`) | Python 3.9+, `apm install` (pulls **seagull-diameter-scenarios**), family folder + reference log or decoded XML |
| **Compose / run** | `tools/ddrs/ddrs.pyz`, `tests-ddrs/shared-ddrs/bulk/<family>/` |
| **Local run** | `environment-configuration/…`, `tests-ddrs/ddrs-local.json` (Seagull path, gitignored) |

## Install package

```bash
apm install --target claude <your-apm-catalog>/agent-packages/ddrs-bulk-usage@<branch>
```

APM deploys the skills and commands. It does not install the Python code, so activate once, in the test repository:

```bash
python -m pip install apm_modules/<your-apm-catalog>/agent-packages/ddrs-bulk-usage/tools/compose
```

The command installs the compose tool from the copy that `apm install` fetched into `apm_modules/`. After a package
update, run it again. From a clone of this repository you can install editable instead, so compose changes need no
reinstall:

```bash
python -m pip install -e <clone>/agent-packages/ddrs-bulk-usage/tools/compose
```

After either command, agents run `python -m ddrs_compose`.

### Optional: run the activation at every install and update

Paste the block into the `apm.yml` of the test repository (the project that consumes the package), not into the package:

```yaml
lifecycle:
  post-install:
    - type: command
      description: Install the ddrs compose tool from the fetched copy.
      command: python -m pip install apm_modules/<your-apm-catalog>/agent-packages/ddrs-bulk-usage/tools/compose
      timeoutSec: 600
```

Then run `apm lifecycle trust` once, and again after every edit of the block. Every later `apm install` and `apm update`
then runs this command, so the tool installs and refreshes itself together with the package.
APM runs the lifecycle of the project, not of its dependencies. It executes the command through `cmd.exe` on Windows,
and writes the output to `~/.apm/logs/scripts.log`; without trust it silently skips the command.

**APM dependencies:** `seagull-diameter-scenarios` (adapt log decode). Optional: `tdm-test-data-assistant` for TDM subscriber data.

## Promote workflow

1. Review `ddrs-bulk-usage/handoff.md`

1. `python tools/ddrs/ddrs.pyz validate ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx`

1. Copy approved files into `tests-ddrs/`

## Safety

- Compose does not invent `EVENT COST ER` without a documented source.

- No writes to canonical `tests-ddrs/` without user promote/apply.

- Local run sends real OCS usages after dry-run and confirmation.
