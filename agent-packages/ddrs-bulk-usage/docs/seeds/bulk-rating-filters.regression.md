<!-- markdownlint-disable MD025 MD031 -->

# Bulk rating scope filters (regression seed)

Package copy for sandbox testing after `apm install` / `pip install -e tools/compose`.

**Install into sandbox:**

```bash
python -m ddrs_compose init-filters --repo-root <test-repo> --seed regression --force \
  --rate-plan "<path>/Rate_plan_Configuration_*.xlsx"
```

Writes `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md` and regenerates `scope-inventory.md`.

Layer guide: `docs/bulk-rating-qa-scope-layers.md`.

---

## Bulk rating scope filters

Scope and row sampling in **this file** + rate plan workbook only.

Re-run `discover-suites --force` after changes.

| Layer | Sections below | Purpose |

|-------|----------------|---------|

| 1 — Horizontal scope | Event types … Charge segments, Row filters (global) | In/out of bulk |

| 2 — Workbook sampling | Per suite overrides (`sampling_preset`, patterns, `max_rows`) | Cap rows per input xlsx |

## QA scope checklist (five steps)

1. Online Diameter event types only (allow list below).

1. Core charge rate plans only; promo/VAS/unit/FUP out of bulk.

1. One bulk workbook per product slice (discover suites).

1. Offline / blind / forward / renewal classes excluded from bulk policy.

1. Compose after `scope-preview --qa-checklist` and CLI `--approve-scope`.

## Event types

From `EventTypeDefinition_*.xlsx` when available.

### allow

- Mobile Voice

- Roaming Voice

- Mobile Data

- SMS

### exclude

- CSAS Fixed Voice — fixed product, not online Diameter bulk

- Fixed Voice — offline / non-mobile online path

- MMS — not in current bulk regression set

- Roaming MMS — not in current bulk regression set

### pending

- 5G Data — confirm online Diameter scope with BA

- 5G Data Roaming — confirm with BA

## Rate plans

### deny_patterns

- `*FUP*`

- `*MonthOnYou*`

- `*VAS*`

### allow

- Voice Charges

- Roaming Voice Charges

- Roaming Data Charges

- Data Charges

- SMS Charges

### exclude

- MonthOnYouMotnthOnUs-Data — promo plan, not bulk scope

- MonthOnYouMotnthOnUs-MMS — promo plan

- MonthOnYouMotnthOnUs-SMS — promo plan

- MonthOnYouMotnthOnUs-Voice — promo plan

- VAS SDP Charge — SDP/VAS, separate testing

- Unit Charge — unit-based product, not diameter bulk matrix

- MMS Charges — no MMS bulk workbook in regression

## Event classes

Excluded from bulk policy (offline, blind, forwards, tax-included, defaults, renewal).

### exclude

- BLIND_MO_MF_USAGE — blind MO offline, not Diameter bulk

- BLIND_MT_MF_USAGE — blind MT offline

- Call Forwards — call forwarding logic, out of bulk

- Call Forwards Roaming — roaming CF, out of bulk

- TAX_INCLUDED_SERVICE — tax-included special handling

- Standard Renewal — renewal charging, not usage bulk

- On-net MOC — on-net special case, narrow regression only

- Default Rating group event class — generic default, not corner-case matrix

- Default Roaming Rating group event class — generic roaming default

- Non roaming default event class — design default row

- Roaming default event class — design default row

- Free rating groups — FUP/free bucket logic

- Unit Rate Event Class — unit product

## Charge segments

### exclude

- Standard Renewal Charge segment — extra renewal CDR behaviour

- Unit Rate Charge Segment — unit-rated segments

### constraints

- Default Charge Segment: max_duration_sec=60

- Roaming Default Charge Segment: max_duration_sec=60

## Row filters (global)

apply_to_all_suites: true

## Per suite overrides

Executable keys drive compose; `intent_note` is documentation only.

### voice-international

- sampling_preset: intl_voice_country_groups

- sample_mode: spread

- intent_note: full intl matrix (no max_rows); confirm with --row-selection full if > row_confirm_threshold

### voice-domestic

- sampling_preset: fre_numbers_voice_mo

- exclude_b_regex: [Xx]

- require_numeric_b: true

- max_rows: 89

- intent_note: free-service cost groups, numeric B

### voice-roaming

- sampling_preset: roaming_voice_home_bands

- band_allow_patterns: *->Home

- band_deny_patterns: *FUP*

- sample_mode: spread

- max_rows: 93

- intent_note: visited-network→home bands; spread sample on large band sets

### voice-mt

- sampling_preset: voice_mt_smoke

- sample_mode: spread

- max_rows: 30

- intent_note: MT Usage cap for runner (fewer bands may exist on plan)

### data-domestic

- sampling_preset: data_mo_regression_sample

- sample_mode: spread

- max_rows: 90

- intent_note: national MO Data runner cap

### data-roaming

- sampling_preset: data_roaming_bands

- band_deny_patterns: *FUP*

- sample_mode: spread

- max_rows: 19

- intent_note: roaming data runner cap

### sms

- sampling_preset: sms_fre_number_bands

- sample_mode: spread

- max_rows: 19

- intent_note: fre-number SMS runner cap

## Compose policy

require_filters: true
use_persisted_compose_policy: false
row_confirm_threshold: 200
shorten_cap: 200
row_selection:

Use CLI: `full` = MD + max_rows as written; `shorten` = extra cap at shorten_cap when MD has no lower max_rows.
Persist only after user confirms: `persist-compose-policy`.
