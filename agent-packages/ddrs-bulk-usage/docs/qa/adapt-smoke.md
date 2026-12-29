# QA smoke — adapt without ddrs.pyz

Verify that `/ddrs-adapt-template` can decode a reference log and lint a family **without** `tools/ddrs/ddrs.pyz` or `seagull.exe`.

## Setup

1. Scratch test repository with `tests-ddrs/shared-ddrs/bulk/<family>/` (`family.JSON`, `scenario.xml.tpl`, `dictionary.xml` or shared dictionary).

1. **Do not** add `tools/ddrs/ddrs.pyz`.

1. `apm install --target cursor,claude <catalog>/agent-packages/ddrs-bulk-usage@<ref>`.

1. Confirm transitive install: `.cursor/skills/seagull-diameter-convert-logs/` (or `.agents/skills/…`) exists.

## Steps

| # | Action | Pass |

|---|--------|------|

| 1 | Run `log_to_xml.py` on a real Seagull usage log with `--format steps` and family dictionary | Exit 0; XML files in empty `ddrs-bulk-usage/temp/adapt-…/` |

**Note:** Seagull `dictionary.xml` files may contain decorative `<!-- ---- -->` rulers. Those are invalid XML (comments must not contain `--`).
`seagull_dictionary.py` strips decorative comments and keeps `<!-- values: ... -->` lines. Update **seagull-diameter-scenarios** to a build that
includes this fix if decode fails with `ParseError` on a dictionary.

| 2 | `/ddrs-adapt-template <family>` with log path or attachment | Agent shows diff table; does not edit before confirm |

| 3 | After confirm, run `lint_bulk_family.py --family-dir <family-dir>` | Exit 0 |

| 4 | (Optional) Add `ddrs.pyz` and one workbook row | `validate` + `run --dry-run` pass |

## Automated

From package root:

```bash
python tests/test_lint_bulk_family.py
```
