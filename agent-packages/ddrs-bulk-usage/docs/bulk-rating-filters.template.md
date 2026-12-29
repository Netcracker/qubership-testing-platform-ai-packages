<!-- markdownlint-disable MD025 MD001 -->

# Bulk rating scope filters

Edit this file to limit which design rows become DDRS bulk workbook cases.
The agent and `ddrs_compose` read it from the sandbox:

`ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md`

Auto-generated reference (do not edit): `scope-inventory.md` in the same folder.

Re-run `init-filters` or `discover-suites` after changes.

Layers: [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md). Filled example:
[bulk-rating-filters.example.md](bulk-rating-filters.example.md).

**Runtime:** rate plan workbook + this file only.

**Who edits what:** QA writes only **`## QA intent`** sections (natural language). The agent compiles everything from **`## Event types`** downward
and **`## Per suite overrides`**; QA does not edit compiled keys.

## QA intent — scope

Describe bulk scope in your own words (bullets). Example:

- Only online Diameter products: Mobile Voice, Data, SMS, Roaming Voice

- Exclude FUP and promo rate plans from bulk

- Offline event classes stay outside bulk

## QA intent — ER

Per discover suite ID, describe how **EVENT COST ER** should be derived. Example:

### voice-international

- ER from rate plan Voice Charges, international pulse 60 seconds, scaling divisor 30, one pulse per row

- Full country matrix unless QA agrees a cap in chat

### voice-domestic

- National fre numbers voice MO, cap near 90 rows for runner, numeric B only

## Two layers (compiled — agent)

| Layer | Sections in this file | Question answered |

|-------|----------------------|-------------------|

| **1 — Horizontal scope** | Event types, Rate plans, Event classes, Charge segments, Row filters (global) | What is in bulk / out of bulk? |

| **2 — Workbook sampling** | Per suite overrides (`sampling_preset`, patterns, `max_rows`) | Cap rows per input xlsx (runner-friendly) |

Layer 1 does not set workbook size. Layer 2 is executable; `intent_note` is documentation only. Set **`max_rows`** where you must not exceed a row
count; omit it for a full filtered matrix.

## QA scope checklist (five steps)

1. **Event types** — allow only online/Diameter-rated products (confirm with QA/BA).

1. **Rate plans** — deny_patterns, exclude offline/FUP/VAS, or allow whitelist.

1. **One rate plan per compose slice** where possible.

1. **Event classes / charge segments** — exclude special offline logic and multi-CDR segments.

1. **Compose** only after `scope-preview` and user passes `--approve-scope` on CLI.

## Event types

Event type names from `EventTypeDefinition_*.xlsx` (sheet `C_EventType`).
Only types listed under **allow** are treated as in-scope for online Diameter bulk
when **allow** is non-empty.

### allow

- Mobile Voice

- Roaming Voice

- Mobile Data

- SMS

### exclude

# Add offline / non-Diameter types with QA — one bullet per name: `- Name — reason`

### pending

# Types under BA review — `- Name — reason`

## Rate plans

Rate plan names from active `RatingElement` rows in the rate plan workbook.

### deny_patterns

- `*FUP*`

### allow

# Optional whitelist — if non-empty, only these rate plans stay in bulk scope

### exclude

# Plans outside bulk (offline, promo, VAS) — `- Plan Name — reason`

## Event classes

From `Eventclass` / `RatingElement`.

### exclude

# Classes needing special logic outside bulk — `- Class Name — reason`

## Charge segments

From `RatingElement`.

### exclude

# Segments that create extra CDRs or offline behaviour — `- Segment — reason`

Row-level: excluded segment names are dropped when scanning `RatingElement` during compose
and row-count preview (in addition to suite-level scope).

### constraints

# Example: `- First Minute: max_duration_sec=60`

## Row filters (global)

Global excludes under **Event classes** and **Charge segments** also apply at row level when
composing from the rate plan workbook. Optional explicit flag:

apply_to_all_suites: true

## Per suite overrides

Each in-bulk suite needs **executable** sampling keys (not `intent_note` alone).
Suite IDs match discover (`voice-international`, `voice-domestic`, …).

Example:

### voice-domestic

- sampling_preset: fre_numbers_voice_mo

- exclude_b_regex: [Xx]

- require_numeric_b: true

- max_rows: 89

- intent_note: catalog Fre Numbers Voice — human comment only

| Key | Purpose |

|-----|---------|

| `sampling_preset` | Built-in recipe patch (`fre_numbers_voice_mo`, `roaming_voice_home_bands`, …) |

| `cost_groups_allow` | Comma list → costcode `cost_groups` filter |

| `band_allow_patterns` | `fnmatch` on cost band name |

| `band_deny_patterns` | Exclude matching bands |

| `charge_segment_contains` | Substring match on RatingElement segment |

| `exclude_b_regex`, `require_numeric_b`, `sample_mode`, **`max_rows`** | `case_selection` — **`max_rows`** = do not exceed this many rows in the workbook |

| `intent_note` | Legacy human note — prefer **QA intent — ER** for prose |

| `er_preset` | Named ER recipe (`intl_voice_pulse_60_divisor_30`, …) |

| `er_strategy` | Registered compose strategy (`rate-plan-intl-voice-pulse-v1`, …) |

| `scaling_units_divisor`, `costing_rule_match`, `default_pulse`, `duration_default_seconds` | ER parameters (agent-compiled) |

| `catalog_workbook`, `catalog_sheet`, `section_header`, `columns_tc_id`, `columns_price` | QA catalog ER copy |

Do not set `row_selection` here unless saved via `persist-compose-policy` after user confirmation.

## Compiled metadata

Agent-maintained; QA does not edit. Re-stamp with `stamp-compiled-metadata` after compile.

intent_scope_sha256:
intent_er_sha256:
compiled_at:

## Compose policy

require_filters: true
use_persisted_compose_policy: false
row_confirm_threshold: 200
shorten_cap: 200
row_selection:

When **filtered row count** (after scope + `case_selection` filters, **without** `max_rows`)
exceeds `row_confirm_threshold`, compose stops until you pass on the CLI:

- `compose-suites --approve-scope --row-selection shorten` — cap to `shorten_cap` when MD has no lower `max_rows`

- `compose-suites --approve-scope --row-selection full` — MD filters + per-suite `max_rows` unchanged; confirms suites above `row_confirm_threshold`

After a successful run, optionally persist the decision: `persist-compose-policy --row-selection …`

`scope-preview --qa-checklist` shows row counts for chat review before compose.
