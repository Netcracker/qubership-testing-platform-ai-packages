# Example: bulk-rating-filters.md (reference for agents and QA)

Copy or merge into sandbox: `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md`  
After `init-filters`, replace placeholders using this file and project-specific names from `scope-inventory.md`.

**Runtime inputs:** rate plan workbook + this MD. Use **`max_rows`** per suite to cap workbook size for the bulk runner.

---

# Bulk rating scope filters

Design-first compose. Layer guide: `docs/bulk-rating-qa-scope-layers.md`.

| Layer | Sections | Purpose |
|-------|----------|---------|
| 1 | Event types … Row filters (global) | In/out of bulk |
| 2 | Per suite overrides | Executable row sampling per workbook |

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

Suite ids must match `discover-suites` (`voice-international`, `voice-domestic`, …).

### voice-international

- sampling_preset: intl_voice_country_groups
- sample_mode: spread

### voice-domestic

- sampling_preset: fre_numbers_voice_mo
- exclude_b_regex: [Xx]
- require_numeric_b: true
- max_rows: 89

### voice-roaming

- sampling_preset: roaming_voice_ksa_bands
- band_allow_patterns: *->KSA
- band_deny_patterns: *FUP*
- sample_mode: spread
- max_rows: 93

### voice-mt

- sampling_preset: voice_mt_smoke
- sample_mode: spread
- max_rows: 30

### data-domestic

- sampling_preset: data_mo_regression_sample
- sample_mode: spread
- max_rows: 90

### data-roaming

- sampling_preset: data_roaming_bands
- band_deny_patterns: *FUP*
- sample_mode: spread
- max_rows: 19

### sms

- sampling_preset: sms_fre_number_bands
- sample_mode: spread
- max_rows: 19

## Compose policy

require_filters: true
use_persisted_compose_policy: false
row_confirm_threshold: 200
shorten_cap: 200
row_selection:

Use CLI: `compose-suites --approve-scope --row-selection shorten|full`.