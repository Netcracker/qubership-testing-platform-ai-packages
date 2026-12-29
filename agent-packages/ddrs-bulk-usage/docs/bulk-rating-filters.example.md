<!-- markdownlint-disable MD025 -->

# Example: bulk-rating-filters.md (reference for agents and QA)

Copy or merge into sandbox: `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md`  
After `init-filters`, replace placeholders using this file and project-specific names from `scope-inventory.md`.

**Runtime inputs:** rate plan workbook + this MD. Use **`max_rows`** per suite to cap workbook size for the bulk runner.

---

## Bulk rating scope filters

Design-first compose. Layer guide: `docs/bulk-rating-qa-scope-layers.md`.

| Layer | Sections | Purpose |

|-------|----------|---------|

| 0 | `## QA intent — scope`, `## QA intent — ER` | QA prose; agent compiles below |

| 1 | Event types … Row filters (global) | In/out of bulk |

| 2 | Per suite overrides — sampling keys | Executable row sampling per workbook |

| 2b | Same block — `er_*` keys | ER recipe for **EVENT COST ER** |

ER intent Visual Studio Code: [ER-RECIPE-REFERENCE.md](ER-RECIPE-REFERENCE.md).

## QA intent — scope

- Online Diameter products only (voice, data, SMS, roaming voice as agreed).

- Deny FUP / promo / VAS / unit rate plans from bulk.

- Offline and special event classes excluded (see layer 1 lists).

- One workbook per discover suite.

## QA intent — ER

Default: ER from **rate plan workbook** — `RatingElement` rate + `Costingrules` pulse.  
**EVENT COST ER = catalog_rate × (pulse / scaling_units_divisor)** per row (see package `normalise_er`). Not a free-form expression in this file.

### voice-international

- Plan **Voice Charges**, **MO Usage**, intl pulse costing rule (e.g. `Voice International - Pulse`), pulse 60 s, divisor 30.

- Full country matrix unless `max_rows` agreed in chat.

### voice-domestic

- National voice MO, fre-number cost groups, costing `Voice National - Pulse`, divisor 30, numeric B, runner cap ~90 rows.

### voice-roaming

- **Roaming Voice Charges**, **MO Roaming**, costing `Voice Roaming`, divisor 30, band filter (e.g. visited→home), deny FUP.

### voice-mt

- **MT Usage**, national pulse costing, divisor 30, smoke sample with `max_rows`.

### data-domestic

- **MO Data**, costing `Data - Costing`, volume 1 MB, divisor 131072 (bytes).

### data-roaming

- **Roaming Data**, costing `Data Roaming`, divisor 131072, deny FUP bands.

### sms

- **SMS Charges**, default costing rule from design, divisor 1; fre-number band patterns.

## Event types

### allow

- Mobile Voice

- Roaming Voice

- Mobile Data

- SMS

### exclude

- Fixed Voice — offline / not Diameter bulk

- MMS — out of current regression set

### pending

- 5G Data — confirm with BA

## Rate plans

### deny_patterns

- `*FUP*`

- `*VAS*`

### allow

- Voice Charges

- Roaming Voice Charges

- Roaming Data Charges

- Data Charges

- SMS Charges

### exclude

- Unit Charge — unit product, not usage bulk matrix

## Event classes

### exclude

- BLIND_MO_MF_USAGE — offline blind MO

- Standard Renewal — renewal, not usage bulk

- Default Rating group event class — design default rows

## Charge segments

### exclude

- Standard Renewal Charge segment

- Unit Rate Charge Segment

### constraints

- Default Charge Segment: max_duration_sec=60

- Roaming Default Charge Segment: max_duration_sec=60

## Row filters (global)

apply_to_all_suites: true

## Per suite overrides

Suite IDs must match `discover-suites` (`voice-international`, `voice-domestic`, …).

### voice-international

- sampling_preset: intl_voice_country_groups

- sample_mode: spread

- er_preset: intl_voice_pulse_60_divisor_30

- er_strategy: rate-plan-intl-voice-pulse-v1

- scaling_units_divisor: 30

- costing_rule_match: Voice International - Pulse

- duration_default_seconds: 60

### voice-domestic

- sampling_preset: fre_numbers_voice_mo

- exclude_b_regex: [Xx]

- require_numeric_b: true

- max_rows: 89

- er_strategy: rate-plan-costcode-pulse-v1

- scaling_units_divisor: 30

- costing_rule_match: Voice National - Pulse

- default_pulse: 60

### voice-roaming

- sampling_preset: roaming_voice_home_bands

- band_allow_patterns: *->Home

- band_deny_patterns: *FUP*

- sample_mode: spread

- max_rows: 93

- er_strategy: rate-plan-rating-band-v1

- scaling_units_divisor: 30

- costing_rule_match: Voice Roaming

- default_pulse: 60

### voice-mt

- sampling_preset: voice_mt_smoke

- sample_mode: spread

- max_rows: 30

- er_strategy: rate-plan-rating-band-v1

- scaling_units_divisor: 30

- costing_rule_match: Voice National - Pulse

- default_pulse: 60

### data-domestic

- sampling_preset: data_mo_regression_sample

- sample_mode: spread

- max_rows: 90

- er_strategy: rate-plan-rating-band-v1

- scaling_units_divisor: 131072

- costing_rule_match: Data - Costing

- default_pulse: 1

### data-roaming

- sampling_preset: data_roaming_bands

- band_deny_patterns: *FUP*

- sample_mode: spread

- max_rows: 19

- er_strategy: rate-plan-rating-band-v1

- scaling_units_divisor: 131072

- costing_rule_match: Data Roaming

- default_pulse: 1

### sms

- sampling_preset: sms_fre_number_bands

- sample_mode: spread

- max_rows: 19

- er_strategy: rate-plan-rating-band-v1

- scaling_units_divisor: 1

- costing_rule_match: Default  Costing

- default_pulse: 1

## Compiled metadata

Agent-maintained after intent compile.

intent_scope_sha256:
intent_er_sha256:
compiled_at:

## Compose policy

require_filters: true
use_persisted_compose_policy: false
row_confirm_threshold: 200
shorten_cap: 200
row_selection:

Use CLI: `compose-suites --approve-scope --row-selection shorten|full`.
