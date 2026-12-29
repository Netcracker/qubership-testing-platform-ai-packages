# EVENT COST ER — where QA writes intent and where compose calculates

Quick map for **users**, **QA**, and **agents** working with `ddrs-bulk-usage`.

## What the user edits (test repository sandbox)

| Artifact | Path | Role |

|----------|------|------|

| **Filters + QA intent** | `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md` | QA: **`## QA intent — scope`** and **`## QA intent — ER`** (prose only). Agent: layers 1, 2, 2b, **`## Compiled metadata`**. |

| **Shape / copypaste** | Package [bulk-rating-filters.template.md](bulk-rating-filters.template.md) | `python -m ddrs_compose init-filters --repository-root <repository>` seeds the file. |

| **Filled reference** | Package [bulk-rating-filters.example.md](bulk-rating-filters.example.md) | Neutral example with QA intent + ER keys (agents merge from `scope-inventory.md`). |

| **Layers** | [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md) | Layer 0 vs compiled 1 / 2 / 2b. |

| **Compiled plan** | `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.JSON` | Output of `discover-suites` — **not** hand-authored; holds `er_profiles` bodies. |

**User command:** `/ddrs-compose-bulk-workbook` — intent compile is **inside** that flow (no separate slash). See
[MODULE-WORKFLOW.md](MODULE-WORKFLOW.md) (filters) and skill `.apm/skills/ddrs-bulk-rating-scope/SKILL.md`.

## How to describe a “different” formula in filters

1. QA adds bullets under **`## QA intent — ER`** → `### <suite_id>` (same IDs as `discover-suites`).

1. State explicitly: **source** (rate plan sheet/column vs QA catalog xlsx), **costing rule name**, **pulse / duration**, **scaling_units_divisor**,
**volume** (data), and whether ER is **calculated** or **copied**.

1. Agent maps prose to executable keys under **`## Per suite overrides`** (`er_preset`, `er_strategy`, `scaling_units_divisor`, `costing_rule_match`,
…) via `apply-compiled`, shows `preview-er-sample`, then `stamp-compiled-metadata`.

1. If prose does not fit any registered strategy → extend the **package** (`er_profiles.py` + tests), then reference the new `er_strategy` in compiled
overrides.

Compose does **not** evaluate arbitrary expressions from Markdown at runtime.

## Where the calculation code lives (package repository)

| Piece | Location |

|-------|----------|

| Core formula `rate × (pulse / divisor)` | `tools/compose/ddrs_compose/er_rate_plan_common.py` → `normalise_er()` |

| Strategy dispatch | `tools/compose/ddrs_compose/er_profiles.py` (`@register`, `build_rows`) |

| Intl voice rows | `tools/compose/ddrs_compose/er_intl_voice.py` |

| Costcode + rating-band rows | `tools/compose/ddrs_compose/er_rate_plan_compose.py` |

| Copy ER from QA catalog xlsx | `tools/compose/ddrs_compose/er_rating_catalog.py` (`qa-catalog-section`) |

| Named ER patches for filters | `tools/compose/ddrs_compose/er_recipe_presets.py` |

| Apply MD overrides to profile | `tools/compose/ddrs_compose/bulk_rating_filters.py` → `apply_filters_to_profile()` |

| QA intent fingerprints | `tools/compose/ddrs_compose/qa_intent.py` |

Design background: [AGENT-DESIGN.md](AGENT-DESIGN.md) §2.1.1, §6.

## CLI checks (agent, from `tools/compose/`)

```bash
python -m ddrs_compose list-strategies
python -m ddrs_compose show-qa-intent --repo-root <repo>
python -m ddrs_compose preview-er-sample --repo-root <repo> --suite <suite_id> --limit 3
python -m ddrs_compose filters-validate --repo-root <repo>
python -m ddrs_compose stamp-compiled-metadata --repo-root <repo>
```

Registered ER presets: see `known_er_preset_names()` in `er_recipe_presets.py` (e.g. `intl_voice_pulse_60_divisor_30`,
`national_voice_pulse_divisor_30`, `rating_band_default`).

## Install / update package in a test repository

```bash
apm install --target claude <your-apm-catalog>/agent-packages/ddrs-bulk-usage@<branch>
```

After install, commands and skills land under `.claude/commands/` / `.cursor/commands/` and `.apm/skills/` in the
**test repository**; compose Python stays in the package path used by the agent (`tools/compose` in the ai-packages
clone or installed copy).
