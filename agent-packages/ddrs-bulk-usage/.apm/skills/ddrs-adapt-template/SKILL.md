---
name: ddrs-adapt-template
description: >-
  Adapt the DDRS bulk family templates (tests-ddrs/shared-ddrs/bulk/<family>/scenario.xml.tpl and family.JSON) to
  a new project's OCS, using a captured successful usage (Seagull log or decoded step XML) as the reference. Does
  not require tools/ddrs/ddrs.pyz or seagull.exe for decode. Use when a QA engineer received the bulk template and
  asks to adapt AVPs, Origin/Service-Context values, constants, or to compare a real OCS trace with the scenario.
  Triggers on "adapt template", "ddrs adaptation", "AVP for our OCS", "compare traffic with template", "bulk
  template adapt", "init template".
---

# Adapt the DDRS bulk template to a project OCS

The bulk flow is the same for every project. Only the AVP values and a few constants differ. This skill
compares one reference usage from the project's OCS with the template and proposes edits. It never edits
files before the user confirms the table of proposed changes.

Work from the **test repository root** (the folder that holds `tests-ddrs/` or the `ddrs-bulk-usage/` sandbox).

## Prerequisites

| Need | For adapt |

|------|-----------|

| **Python 3.9+** | Yes |

| **`seagull-diameter-scenarios`** (transitive via `apm install` of `ddrs-bulk-usage`) | Yes — `log_to_xml.py` for reference decode |

| **`tools/ddrs/ddrs.pyz`** | No (optional full validate/dry-run in Step 5) |

| **`seagull.exe`** | No |

## Sandbox vs canonical

| Phase | Family folder |

|-------|----------------|

| Greenfield / `family-propose` drafts | `ddrs-bulk-usage/tests-ddrs/shared-ddrs/bulk/<family>/` |

| After promote | `tests-ddrs/shared-ddrs/bulk/<family>/` |

Read existing OCS-adapted tpl from **canonical** when brownfield. **Write** edits to **sandbox** unless the user asks to promote or patch canonical
directly.

See `ddrs-bulk-usage/tests-ddrs/design/adapt-template-handoff.md` after `family-propose --write-skeletons`.

## Inputs

1. The family to adapt: a folder with `family.JSON`, `scenario.xml.tpl`, `conf.client.xml.tpl`, and optionally `dictionary.xml`. Read `family.JSON`

1. first: `kind` (voice, data, sms), `mt`, and the variants with their `usage_types` and `values`.

1. The **reference** (one of the modes below). Ask which **variant** the reference matches.

If the reference is raw Wireshark bytes only, ask for a Seagull log or decoded step XML. Do not guess AVP names from raw bytes.

### Reference modes

| Mode | User provides | Step 1 |

|------|---------------|--------|

| **A — Seagull log** | Path to `*.client` / usage log, or a **chat attachment** (save under `ddrs-bulk-usage/temp/adapt/<name>`) | Decode with `log_to_xml.py` (below) |

| **B — Decoded XML** | Folder with `NNN_sent_CCR.xml` / `NNN_received_CCA.xml` (`steps` form) | Skip decode; use that folder |

| **C — Legacy** | Log file and `tools/ddrs/ddrs.pyz` exists | Optional: `ddrs_decode.decode_log` (same `steps` shape); prefer mode A |

## Step 1. Decode the reference into AVPs (mode A)

Read the installed skill **seagull-diameter-convert-logs** (from transitive **seagull-diameter-scenarios**):  
`.agents/skills/seagull-diameter-convert-logs/SKILL.md`, or `.claude/skills/…`, or `.cursor/skills/…` after `apm install`.

Run `log_to_xml.py` from that skill's `scripts/` folder. **Do not** rely on `/seagull-diameter-logs-convert` as the only entry (slash command may be
disabled for auto-invoke).

Resolve `dictionary.xml`:

1. `<family-dir>/dictionary.xml`

1. else `tests-ddrs/shared-ddrs/bulk/dictionary.xml`

1. for sms without a local file: `tests-ddrs/shared-ddrs/bulk/sms/dictionary.xml`

Use a **new empty** output folder under `ddrs-bulk-usage/temp/adapt-<family>-<ID>/`.

```bash
python "<seagull-diameter-convert-logs>/scripts/log_to_xml.py" "<log>" \
  --out "ddrs-bulk-usage/temp/adapt-<family>-<id>" \
  --format steps --dictionary "<dictionary.xml>"
```

Each message is XML in **steps** form: the command name is the root, AVPs are elements named as in the log.

**Seagull.exe is not started.**

## Step 2. Compare with the template, command by command

Load reference CCR messages from the decoded folder (mode A or B). Match with `scenario.xml.tpl` by order: the Nth `CCR` in the template is the Nth
`CCR` in the reference.

Compare AVP trees per pair. The sequence of `CC-Request-Type` values must match (voice/data: 1, 2, 3; sms: 4). If it does not, stop and report the
difference.

Sort every difference into one of three groups:

- **Add**: an AVP is in the reference and not in the template. Propose inserting it in the same position of the same command. Row-dependent values →

- runner token (table below). Project constants → `variants.<name>.values` and `@@NAME@@`.

- **Change**: AVP in both, value differs. Typical project AVPs: `Origin-Host`, `Origin-Realm`, `Destination-Realm`, `Service-Context-Id`,

- `Product-Name`, `Called-Station-Id`, `TGPP-Charging-Characteristics`, `GGSN-Address`, `SGSN-Address`, `User-Equipment-Info-Value`. Keep

- row-dependent AVPs as `@@...@@`.

- **Remove candidates**: AVP in template only — report; do not remove without user choice.

Never write a real MSISDN, IMSI, session ID, or secret from the reference into a template.

### Runner tokens

| Token | Source | Kinds |

|---|---|---|

| `SESSION_ID` | `session_id_format` of `ddrs-profile.JSON` | all |

| `DESTINATION_HOST`, `DESTINATION_PORT` | `ddrs.DIAMETER` of the environment configuration | all |

| `EVENT_TS_I`, `CALL_TIMEOUT_MS` | computed | all |

| `EVENT_TS_U`, `EVENT_TS_T` | computed | voice, data |

| `CC_TIME` | `DURATION` (required in a voice template) | voice |

| `OCTETS_U_TOTAL`, `OCTETS_U_INPUT`, `OCTETS_U_OUTPUT`, `OCTETS_T_TOTAL`, `OCTETS_T_INPUT`, `OCTETS_T_OUTPUT` | `DURATION` (`OCTETS_T_TOTAL` required) | data |

| `MSISDN` | `CALLING NUMBER` | all |

| `CALLING_PARTY`, `CALLED_PARTY` | `CALLING NUMBER` and `B`; swapped when `mt` is true | all |

| `IMSI` | `IMSI` | all |

| `RATING_GROUP` | `RG`, otherwise `values.RATING_GROUP` | all |

| any other `UPPER_CASE` name | `values` of the variant | all |

## Step 3. Show the proposal and wait

Show one table: command, AVP path, group (add / change / remove candidate), template value, reference value, proposed edit. Ask the user to confirm
which rows to apply. Do not write files before confirmation.

## Step 4. Rules the edits must keep

- Do not change the CCR order or the number of CCR commands in `<traffic>`.

- A voice template must keep `@@CC_TIME@@`. A data template must keep `@@OCTETS_T_TOTAL@@`.

- Every `@@TOKEN@@` must be either a runner token for the family kind or a key of `values` in that variant.

- `family.JSON`: only `kind`, `mt`, `variants`; each variant only `usage_types`, `values`.

- `scenario.xml.tpl` must stay valid XML once tokens are replaced by 0.

## Step 5. Check the result

### Minimum (always — no pyz required)

From the test repository root, on the **family folder you edited**:

```bash
python ".agents/skills/ddrs-adapt-template/scripts/lint_bulk_family.py" --family-dir "<family-dir>" [--variant "<name>"]
```

Use `.claude/skills/` or `.cursor/skills/` if that is where APM deployed the skill. Exit 0 means structure and tokens pass.

Tell the user when `tools/ddrs/ddrs.pyz` is absent: adapt is complete after lint; full workbook validate and dry-run need the runner (CI or local
install later).

### Full (when `tools/ddrs/ddrs.pyz` exists)

```bash
python tools/ddrs/ddrs.pyz validate <workbook.xlsx> [--project ddrs-bulk-usage/tests-ddrs]
python tools/ddrs/ddrs.pyz run <workbook.xlsx> --dry-run [--project ...]
```

If the test run gives `Result-Code` 5xxx, use the rejected usage log as the next reference and repeat from Step 1.

## Notes

- The runner reads templates as UTF-8 although the XML header may say ISO-8859-1. Keep new constant values ASCII.

- Mode C (`ddrs_decode` in pyz) is a fallback only when Seagull package scripts are unavailable.
