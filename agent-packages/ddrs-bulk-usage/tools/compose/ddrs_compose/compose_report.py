# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Human-readable compose banners and compose-report.md."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ddrs_compose.bulk_rating_filters import COMPOSE_REPORT_FILENAME, FILTERS_FILENAME
from ddrs_compose.paths import RepoLayout
from ddrs_compose.project_config import ProjectConfig, SuiteEntry


# One attribute per column of the compose report.
@dataclass
class ComposeSuiteResult:  # pylint: disable=too-many-instance-attributes
    suite_id: str
    workbook_path: str
    row_count: int
    er_strategy: str
    filters_applied: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped: bool = False
    skip_reason: str = ""


def describe_suite_filters(cfg: ProjectConfig, suite: SuiteEntry) -> list[str]:
    lines: list[str] = []
    if suite.design_filter:
        lines.append(f"design_filter: {json.dumps(suite.design_filter, sort_keys=True)}")
    bulk = suite.bulk or {}
    if bulk.get("bulk_scope") == "out_of_bulk":
        lines.append(f"bulk_scope: out_of_bulk ({suite.raw.get('scope_exclusion_reason', '')})")
    profile = cfg.resolve_profile(suite)
    if profile.get("case_selection"):
        lines.append(f"case_selection: {json.dumps(profile['case_selection'], sort_keys=True)}")
    if profile.get("type") == "qa-catalog-section":
        lines.append(f"qa-catalog section: {profile.get('section_header')!r}")
    scope_applied = cfg.raw.get("scope_applied") or {}
    per = (scope_applied.get("per_suite") or {}).get(suite.id)
    if per:
        lines.append(f"scope_applied: {json.dumps(per, sort_keys=True)}")
    return lines


# One keyword per line of the banner.
def print_compose_banner(  # pylint: disable=too-many-arguments
    *,
    phase_index: int,
    phase_total: int,
    suite: SuiteEntry,
    cfg: ProjectConfig,
    estimated_rows: int | None,
    filtered_row_count: int | None = None,
    rows_if_shortened: int | None = None,
    file=sys.stderr,
) -> None:
    wb_name = Path(suite.workbook_output).name
    usage = ", ".join(suite.bulk.get("usage_types") or []) or "-"
    profile = cfg.resolve_profile(suite)
    strategy = str(profile.get("type") or suite.er_profile)
    print("=" * 72, file=file)
    print(f"Phase: Compose workbook {phase_index}/{phase_total}", file=file)
    print(f"Suite: {suite.id}", file=file)
    print(f"Output: {wb_name}", file=file)
    print(f"Usage types: {usage}", file=file)
    print(f"ER strategy: {strategy}", file=file)
    if filtered_row_count is not None:
        print(f"Rows after filters (no cap): {filtered_row_count}", file=file)
    elif estimated_rows is not None:
        print(f"Rows after filters (no cap): {estimated_rows}", file=file)
    if rows_if_shortened is not None and filtered_row_count is not None and rows_if_shortened != filtered_row_count:
        print(f"Rows if shortened to cap: {rows_if_shortened}", file=file)
    print("Filters:", file=file)
    for line in describe_suite_filters(cfg, suite):
        print(f"  - {line}", file=file)
    print("=" * 72, file=file)


def write_compose_report_md(
    layout: RepoLayout,
    results: list[ComposeSuiteResult],
    *,
    runner_validate_skipped: bool = False,
    repo_gate_warnings: list[str] | None = None,
) -> Path:
    out = layout.workspace_design(COMPOSE_REPORT_FILENAME)
    filters_note = layout.workspace_design(FILTERS_FILENAME).relative_to(layout.repo_root).as_posix()
    lines = [
        "# Compose report",
        "",
        f"Filters reference: `{filters_note}`",
        "",
        "| Suite | Workbook | Rows | ER strategy | Filters applied | Warnings |",
        "|-------|----------|------|-------------|-----------------|----------|",
    ]
    for r in results:
        wb = Path(r.workbook_path).name
        filt = "; ".join(r.filters_applied[:3])
        if len(r.filters_applied) > 3:
            filt += "…"
        warn = "; ".join(r.warnings) or "-"
        if r.skipped:
            lines.append(f"| {r.suite_id} | {wb} | skipped | - | {r.skip_reason} | - |")
        else:
            lines.append(f"| {r.suite_id} | `{wb}` | {r.row_count} | {r.er_strategy} | {filt or '-'} | {warn} |")
    lines.append("")
    if runner_validate_skipped:
        lines.extend(
            [
                "## Runner validate",
                "",
                (
                    "Skipped for this run (design-only / soft repo gate). Install `tools/ddrs/ddrs.pyz` "
                    "and run `ddrs.pyz validate` before promote or local run."
                ),
                "",
            ]
        )
    if repo_gate_warnings:
        lines.extend(("## Repo gate warnings", ""))
        for w in repo_gate_warnings:
            lines.append(f"- {w}")
        lines.append("")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
