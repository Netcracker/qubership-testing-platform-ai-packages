# ddrs-bulk-usage

Skills and compose tools for DDRS bulk usage workbooks (schema v2) and local runs via `tools/ddrs/ddrs.pyz`.

**Design:** [docs/AGENT-DESIGN.md](docs/AGENT-DESIGN.md) (§3.5 agent workspace).  
**User guide (commands, filters, I/O, Seagull/OCS adapt):** [docs/USER-GUIDE.md](docs/USER-GUIDE.md) (Russian).  
**Module overview (Mermaid, data sources, QA checkpoints):** [docs/MODULE-OVERVIEW.md](docs/MODULE-OVERVIEW.md) (Russian).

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

Suggested `.gitignore` lines in the test repo:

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
| **`/ddrs-adapt-template`** | Adapt `shared-ddrs/bulk/<family>/` Seagull templates to your OCS (reference log → AVP diff) |
| **`/ddrs-run-bulk-workbook`** | Validate, dry-run, local run |

Prompt sources: `.apm/prompts/*.prompt.md` → deployed to `.claude/commands/` and/or `.cursor/commands/` in the test repo.

## Skills (agent)

| Skill | Purpose |
| ----- | ------- |
| [**ddrs-compose-bulk-workbook**](.apm/skills/ddrs-compose-bulk-workbook/SKILL.md) | Workflow behind `/ddrs-compose-bulk-workbook` |
| [ddrs-bulk-rating-scope](.apm/skills/ddrs-bulk-rating-scope/SKILL.md) | Scope / QA intent rules — **used inside** `/ddrs-compose-bulk-workbook` (not a separate slash command) |
| [**ddrs-run-bulk-workbook**](.apm/skills/ddrs-run-bulk-workbook/SKILL.md) | Workflow behind `/ddrs-run-bulk-workbook` |
| [ddrs-adapt-template](.apm/skills/ddrs-adapt-template/SKILL.md) | Adapt bulk templates to OCS (sandbox or canonical) |
| ~~ddrs-build-workbook~~ | Deprecated → compose matrix branch |
| ~~ddrs-run-local~~ | Deprecated → run-bulk-workbook |

## Compose tools (Python)

[tools/compose/README.md](tools/compose/README.md) — `python -m ddrs_compose` with repo gate, intl voice compose, suite/family discovery, workbook diff.

**Compiled plan** (output of `discover-suites`, not user input): schema [docs/ddrs-project.schema.json](docs/ddrs-project.schema.json), example [docs/ddrs-project.example.json](docs/ddrs-project.example.json).

## Prerequisites (test repo)

- `tools/ddrs/ddrs.pyz`
- `tests-ddrs/shared-ddrs/bulk/<family>/`
- `environment-configuration/environment-configuration-template-hardcode.json` for local run
- `tests-ddrs/ddrs-local.json` for Seagull path (per developer, gitignored)

## Install package

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/ddrs-bulk-usage#main
```

Depends on `tdm-test-data-assistant` for optional TDM subscriber data.

## Promote workflow

1. Review `ddrs-bulk-usage/handoff.md`
2. `python tools/ddrs/ddrs.pyz validate ddrs-bulk-usage/tests-ddrs/input/<book>.xlsx`
3. Copy approved files into `tests-ddrs/`

## Safety

- Compose does not invent `EVENT COST ER` without a documented source.
- No writes to canonical `tests-ddrs/` without user promote/apply.
- Local run sends real OCS usages after dry-run and confirmation.