---
description: >-
  Adapt bulk Seagull templates (scenario.xml.tpl, family.json) to your OCS using a reference
  Seagull log or decoded step XML. No ddrs.pyz required for decode.
---

# DDRS adapt bulk template

Follow the deployed **ddrs-adapt-template** skill of this package. Do not edit `scenario.xml.tpl` / `family.json` until the user confirms the AVP diff table.

## User input

- **Family** (e.g. `voice-domestic`, `voice-roaming`) — folder under `shared-ddrs/bulk/<family>/`, or ask if omitted.

- **Reference** — one of:

  - Seagull log path or **attachment** (successful usage on target OCS),

  - folder of decoded `*_sent_CCR.xml` step files,

  - (fallback) log + existing `ddrs.pyz` only if Seagull package decode is unavailable.

- **Variant** — which `usage_types` row matches the reference.

Brownfield: read canonical `tests-ddrs/shared-ddrs/bulk/…`; write to **sandbox** `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/…` unless user asks to
promote.

## Examples

```text
/ddrs-adapt-template voice-domestic
/ddrs-adapt-template sandbox voice-international path/to/reference.log
/ddrs-adapt-template voice-domestic reference-xml=ddrs-bulk-usage/temp/my-decoded-steps/
```

## Flow

1. Confirm family, variant, and reference (attach, path, or XML folder).

1. **Decode** (if log): `log_to_xml.py` from **seagull-diameter-convert-logs** skill (`--format steps` + family `dictionary.xml`) →
`ddrs-bulk-usage/temp/adapt-…/`.

1. Compare decoded XML with `scenario.xml.tpl` command-by-command; table add / change / remove-candidate.

1. User confirms → apply edits; keep `@@TOKENS@@` for row-driven AVPs.

1. **`lint_bulk_family.py`** on the family folder (required). If `tools/ddrs/ddrs.pyz` exists → optional `validate` + `run --dry-run`.

## When (pipeline)

After **compose** on a **new project/OCS** when templates differ from reference AVPs. Not a substitute for **compose** (xlsx rows come from rateplan).
