---
description: Adapt bulk Seagull templates (scenario.xml.tpl, family.json) to your OCS using a reference Seagull log or CCR trace.
---

# DDRS adapt bulk template

Follow **`.agents/skills/ddrs-adapt-template/SKILL.md`**. Do not edit `scenario.xml.tpl` / `family.json` until the user confirms the AVP diff table.

## User input

- **Family** (e.g. `voice-domestic`, `voice-roaming`) — folder under `shared-ddrs/bulk/<family>/`, or ask if omitted.
- **Reference trace** — one successful usage on the target OCS: Seagull log (`usage*`) or decoded CCR/CCA; which variant (`usage_types` row).

Brownfield: read canonical `tests-ddrs/shared-ddrs/bulk/…`; write to **sandbox** `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/…` unless user asks to promote.

## Examples

```
/ddrs-adapt-template voice-domestic
/ddrs-adapt-template sandbox voice-international path/to/reference.log
```

## Flow

1. Confirm family + reference log (attach or path).
2. Decode log via `ddrs_decode` in `tools/ddrs/ddrs.pyz` + family `dictionary.xml`.
3. Compare with `scenario.xml.tpl` command-by-command; table add / change / remove-candidate.
4. User confirms → apply edits; keep `@@TOKENS@@` for row-driven AVPs.
5. `ddrs.pyz validate` + `run --dry-run` on a workbook that uses this family.

## When (pipeline)

After **compose** on a **new project/OCS** when templates were copied from reference but AVPs differ. Not a substitute for **compose** (xlsx rows come from rate plan).