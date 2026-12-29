# Bulk rating QA scope — layers (MD only)

**Inputs at runtime:** `Rate_plan_Configuration_*.xlsx`, optional `EventTypeDefinition_*.xlsx`, and **`bulk-rating-filters.md`**.  
No separate QA matrix workbook is required. Compose reads **agent-compiled** executable sections.

**Data sources A/B/C/D and module flow:** [MODULE-OVERVIEW.md](MODULE-OVERVIEW.md).

See also: [bulk-rating-filters.example.md](bulk-rating-filters.example.md), [bulk-rating-filters.template.md](bulk-rating-filters.template.md)
(`init-filters` seed).

## Layer 0 — QA intent (natural language)

*Written by QA only.*

| MD section | Read by compose? | Role |

|------------|------------------|------|

| `## QA intent — scope` | No | What should be in/out of bulk (words) |

| `## QA intent — ER` + `### <suite_id>` | No | How EVENT COST ER should be derived (words) |

The **agent** does this **only inside `/ddrs-compose-bulk-workbook`** (not a separate user command): mapping table → `apply-compiled` →
`preview-er-sample` → `stamp-compiled-metadata`.

If intent fingerprints differ from **Compiled metadata**, `filters-validate` warns — agent recompiles in the **same** compose session before
`compose-suites`.

## Layer 1 — Horizontal scope (compiled — agent)

*What may enter bulk at all.*

| MD section | `ddrs_compose` effect |

|------------|----------------------|

| Event types allow/exclude/pending | Suite in/out vs product event types |

| Rate plans deny/allow/exclude | Suite in/out vs `design_filter.rate_plan` |

| Event classes exclude | Suite gate + row filter on `RatingElement` |

| Charge segments exclude, constraints | Row filter + `max_duration_sec` in `case_selection` |

| Row filters (global) | Documents row-level excludes |

## Layer 2 — Workbook sampling (compiled per suite)

Under **`## Per suite overrides`** (`### <suite_id>`).

| Key | Effect |

|-----|--------|

| `sampling_preset` | Named patch — `sampling_presets.py` |

| `cost_groups_allow`, `band_*`, `charge_segment_contains` | Row selection |

| `max_rows`, `exclude_b_regex`, … | `case_selection` |

## Layer 2b — ER recipe (compiled per suite)

Same **`## Per suite overrides`** block (agent-written).

| Key | Effect |

|-----|--------|

| `er_preset` | Patch from `er_recipe_presets.py` |

| `er_strategy` | Overrides `er_profile.type` |

| `scaling_units_divisor`, `costing_rule_match`, `default_pulse`, `duration_default_seconds` | Pulse ER parameters |

| `catalog_*`, `columns_*` | QA catalog ER copy (`qa-catalog-section`) |

**Agent rule:** when `require_filters: true`, every included suite needs executable **sampling** keys. ER keys are required when matching **QA intent
— ER** text exists for that suite (otherwise warning).

## Agent workflow

One user command: **`/ddrs-compose-bulk-workbook`** (skill **`ddrs-compose-bulk-workbook`**; scope rules in **`ddrs-bulk-rating-scope`**).

1. `init-filters` → QA **layer 0** → `discover-suites` → compile intent → `scope-preview --qa-checklist` → `filters-validate` → approve.

2. `compose-suites --approve-scope`.
