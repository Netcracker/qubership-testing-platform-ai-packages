"""Design inventory and scope preview for bulk-rating-filters.md."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from ddrs_compose.bulk_rating_filters import (
    FILTERS_FILENAME,
    INVENTORY_FILENAME,
    BulkRatingFilters,
    apply_filters_to_profile,
    effective_sampling_for_suite,
    filters_human_summary,
    load_filters_if_present,
    suite_exclusion_reason,
)
from ddrs_compose.compose_readiness import (
    profile_compose_block_reason,
    sync_composable_flags,
)
from ddrs_compose.er_profiles import ProfileContext, build_rows
from ddrs_compose.event_type_catalog import list_event_types
from ddrs_compose.paths import RepoLayout
from ddrs_compose.rate_plan_discover import (
    RATING_ELEMENT_SHEET,
    RatePlanSummary,
    _is_active,
    _txt,
    load_rate_plan_summary,
    propose_suites_from_design,
)
from ddrs_compose.row_cap import (
    RowCountEstimate,
    apply_row_cap_to_profile,
    confirm_threshold,
    shorten_cap,
    strip_max_rows_from_profile,
)
from ddrs_compose.row_filter import RowFilterSpec, rating_element_row_ok


@dataclass
class SuiteScopePreview:
    suite_id: str
    workbook_output: str
    design_filter: dict[str, Any]
    scope_status: str
    exclusion_reason: str = ""
    estimated_rows: int | None = None
    filtered_row_count: int | None = None
    rows_if_shortened: int | None = None
    needs_row_confirmation: bool = False
    effective_filters: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    usage_types: list[str] = field(default_factory=list)
    er_strategy: str = ""
    effective_sampling: dict[str, Any] = field(default_factory=dict)


def _count_rating_element_rows(
    rate_plan: Path,
    design_filter: dict[str, Any],
    *,
    row_filter: RowFilterSpec | None = None,
) -> int:
    path = rate_plan.resolve()
    wb = load_workbook(path, read_only=True, data_only=True)
    today_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    count = 0
    try:
        if RATING_ELEMENT_SHEET not in wb.sheetnames:
            return 0
        want_rp = (design_filter.get("rate_plan") or "").strip()
        want_ec = (design_filter.get("event_class") or "").strip()
        for row in wb[RATING_ELEMENT_SHEET].iter_rows(min_row=2, values_only=True):
            if not row or not _txt(row[0]):
                continue
            if len(row) > 3 and not _is_active(row[3], today_ms):
                continue
            ec = _txt(row[1]).lower() if len(row) > 1 else ""
            if want_ec and ec != want_ec.lower():
                continue
            if len(row) > 18 and want_rp:
                rp = _txt(row[18]).lower()
                if want_rp.lower() not in rp:
                    continue
            if not rating_element_row_ok(
                row,
                row_filter,
                rate_plan=want_rp,
                event_class=want_ec,
            ):
                continue
            count += 1
    finally:
        wb.close()
    return count


def _row_count_from_profile(
    rate_plan: Path | None,
    profile_body: dict[str, Any],
    *,
    design_filter: dict[str, Any],
    repo_root: Path | None,
) -> int | None:
    if profile_body.get("type") == "qa-catalog-section":
        return None
    if rate_plan and rate_plan.is_file():
        try:
            body = dict(profile_body)
            wb_ref = body.get("rate_plan_workbook")
            if (
                not isinstance(wb_ref, str)
                or not wb_ref
                or wb_ref.startswith("$design_sources.")
            ):
                body["rate_plan_workbook"] = str(rate_plan.resolve())
            sync_composable_flags(body)
            if profile_compose_block_reason(body):
                rf = RowFilterSpec.from_profile_row_filter(
                    body.get("row_filter")
                    if isinstance(body.get("row_filter"), dict)
                    else None
                )
                return _count_rating_element_rows(
                    rate_plan, design_filter, row_filter=rf
                )
            root = repo_root or rate_plan.parent
            rows = build_rows(body, ProfileContext(repo_root=root))
            return max(0, len(rows) - 1)
        except (OSError, ValueError, KeyError, TypeError):
            rf = RowFilterSpec.from_profile_row_filter(
                profile_body.get("row_filter")
                if isinstance(profile_body.get("row_filter"), dict)
                else None
            )
            return _count_rating_element_rows(rate_plan, design_filter, row_filter=rf)
    return None


def estimate_suite_row_counts(
    rate_plan: Path | None,
    profile_body: dict[str, Any],
    *,
    design_filter: dict[str, Any],
    repo_root: Path | None = None,
    cap: int = 200,
) -> RowCountEstimate:
    uncapped_body = strip_max_rows_from_profile(profile_body)
    uncapped = _row_count_from_profile(
        rate_plan, uncapped_body, design_filter=design_filter, repo_root=repo_root
    )
    executable = _row_count_from_profile(
        rate_plan, profile_body, design_filter=design_filter, repo_root=repo_root
    )
    shortened: int | None = None
    if uncapped is not None and uncapped > cap:
        capped_body = apply_row_cap_to_profile(uncapped_body, cap)
        shortened = _row_count_from_profile(
            rate_plan, capped_body, design_filter=design_filter, repo_root=repo_root
        )
    elif uncapped is not None:
        shortened = uncapped
    return RowCountEstimate(
        filtered_rows=executable,
        uncapped_rows=uncapped,
        rows_if_shortened=shortened,
    )


def estimate_suite_rows(
    rate_plan: Path | None,
    profile_body: dict[str, Any],
    *,
    design_filter: dict[str, Any],
    repo_root: Path | None = None,
) -> int | None:
    """Backward-compatible: returns filtered row count (no max_rows cap)."""
    return estimate_suite_row_counts(
        rate_plan, profile_body, design_filter=design_filter, repo_root=repo_root
    ).filtered_rows


def build_scope_previews(
    layout: RepoLayout,
    *,
    rate_plan: Path,
    event_catalog: Path | None = None,
    filters: BulkRatingFilters | None = None,
    suite_id_filter: str | None = None,
) -> list[SuiteScopePreview]:
    catalog_events = list_event_types(event_catalog) if event_catalog else None
    proposals, _summary, _ = propose_suites_from_design(
        rate_plan, catalog_event_types=catalog_events
    )
    filters_path = layout.workspace_design(FILTERS_FILENAME)
    if filters is None:
        filters = load_filters_if_present(filters_path)

    previews: list[SuiteScopePreview] = []
    for p in proposals:
        if suite_id_filter and p.id != suite_id_filter:
            continue
        body = dict(p.er_profile_body)
        if filters:
            body = apply_filters_to_profile(filters, p.id, body)
        exclusion = (
            suite_exclusion_reason(
                filters,
                suite_id=p.id,
                design_filter=p.design_filter,
                design_event_types=p.event_type_names,
            )
            if filters
            else None
        )
        status = "excluded" if exclusion else "included"
        eff: list[str] = list(filters_human_summary(filters))
        eff.append(f"design_filter: {json.dumps(p.design_filter, sort_keys=True)}")
        sel = body.get("case_selection")
        if sel:
            eff.append(f"case_selection: {json.dumps(sel, sort_keys=True)}")
        sampling = effective_sampling_for_suite(filters, p.id, body) if filters else {}
        wb_rel = (
            layout.workspace_input(p.workbook_name)
            .relative_to(layout.repo_root)
            .as_posix()
        )
        warnings: list[str] = []
        est = None
        filtered_n: int | None = None
        short_n: int | None = None
        needs_confirm = False
        if not exclusion:
            cap = shorten_cap(filters)
            counts = estimate_suite_row_counts(
                rate_plan,
                body,
                design_filter=p.design_filter,
                repo_root=layout.repo_root,
                cap=cap,
            )
            filtered_n = counts.filtered_rows
            short_n = counts.rows_if_shortened
            est = filtered_n
            thr = confirm_threshold(filters)
            needs_confirm = counts.needs_confirmation(thr)
            if needs_confirm:
                warnings.append(
                    f"filtered selection {filtered_n} rows > {thr} — pass "
                    f"`--approve-scope --row-selection shorten|full` before compose "
                    f"(shorten → {cap} rows, or full → all {filtered_n})"
                )
        previews.append(
            SuiteScopePreview(
                suite_id=p.id,
                workbook_output=wb_rel,
                design_filter=p.design_filter,
                scope_status=status,
                exclusion_reason=exclusion or "",
                estimated_rows=est,
                filtered_row_count=filtered_n,
                rows_if_shortened=short_n,
                needs_row_confirmation=needs_confirm,
                effective_filters=eff,
                warnings=warnings,
                usage_types=p.usage_types,
                er_strategy=str(body.get("type") or ""),
                effective_sampling=sampling if filters else {},
            )
        )
    return previews


def write_scope_inventory_md(
    layout: RepoLayout,
    *,
    rate_plan: Path,
    event_catalog: Path | None,
    filters: BulkRatingFilters | None,
    previews: list[SuiteScopePreview],
) -> Path:
    summary = load_rate_plan_summary(rate_plan)
    out = layout.workspace_design(INVENTORY_FILENAME)
    filters_rel = (
        layout.workspace_design(FILTERS_FILENAME)
        .relative_to(layout.repo_root)
        .as_posix()
    )
    lines = [
        "# Scope inventory (auto-generated — do not edit)",
        "",
        f"Edit filters: `{filters_rel}`",
        f"Rate plan: `{rate_plan}`",
        "",
        "## Design summary",
        "",
        f"- Event classes in active RatingElement: {len(summary.event_classes)}",
        f"- Rate plan names: {len(summary.rate_plans)}",
        f"- Charge segments: {len(summary.charge_segments)}",
        "",
    ]
    if event_catalog:
        try:
            ets = list_event_types(event_catalog)
            lines.extend(("## Event types (catalog)", ""))
            for n in ets:
                lines.append(f"- {n}")
            lines.append("")
        except (OSError, ValueError):
            pass

    lines.extend(["## Rate plan names", ""])
    for rp in sorted(summary.rate_plans):
        lines.append(f"- {rp}")
    lines.append("")
    lines.extend(["## Event classes (active RatingElement)", ""])
    for ec in sorted(summary.event_classes):
        lines.append(f"- {ec}")
    lines.append("")
    lines.extend(["## Charge segments", ""])
    for seg in sorted(summary.charge_segments):
        lines.append(f"- {seg}")
    lines.append("")
    lines.extend(["## Suites vs scope", ""])
    lines.extend(
        (
            "| Suite | Scope | Filtered rows | If shortened | Workbook | Notes |",
            "|-------|-------|--------------:|-------------:|----------|-------|",
        )
    )
    for pr in previews:
        notes = pr.exclusion_reason or "; ".join(pr.warnings) or "-"
        filt = (
            str(pr.filtered_row_count) if pr.filtered_row_count is not None else "n/a"
        )
        short = str(pr.rows_if_shortened) if pr.rows_if_shortened is not None else "n/a"
        lines.append(
            f"| {pr.suite_id} | {pr.scope_status} | {filt} | {short} | `{pr.workbook_output}` | {notes} |"
        )
    lines.append("")
    if filters:
        lines.extend(["## Active filter summary", ""])
        for line in filters_human_summary(filters):
            lines.append(f"- {line}")
    else:
        lines.append(
            "No `bulk-rating-filters.md` — all discovered suites marked included (warn on compose)."
        )
    lines.append("")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def qa_checklist_markdown(
    *,
    rate_plan: Path,
    summary: RatePlanSummary,
    event_catalog: Path | None,
    filters: BulkRatingFilters | None,
    previews: list[SuiteScopePreview],
) -> str:
    """Compact markdown for agent chat before scope approval."""
    lines = [
        "## QA scope checklist (paste into chat)",
        "",
        f"**Rate plan:** `{rate_plan}`",
        "",
        "### Suites (after current filters)",
        "",
        "| Suite | Scope | Executable rows | If shortened (uncapped) | Notes |",
        "|-------|-------|--------------:|-------------:|-------|",
    ]
    for pr in previews:
        filt = (
            str(pr.filtered_row_count) if pr.filtered_row_count is not None else "n/a"
        )
        short = str(pr.rows_if_shortened) if pr.rows_if_shortened is not None else "n/a"
        note = pr.exclusion_reason or (
            "confirm row_selection" if pr.needs_row_confirmation else "-"
        )
        lines.append(
            f"| {pr.suite_id} | {pr.scope_status} | {filt} | {short} | {note} |"
        )
    lines.extend(["", "### Executable sampling (from bulk-rating-filters.md)", ""])
    for pr in previews:
        if pr.scope_status != "included":
            continue
        samp = pr.effective_sampling or {}
        preset = samp.get("sampling_preset") or "-"
        cap = samp.get("max_rows")
        cap_s = str(cap) if cap is not None else "(no cap)"
        rows = pr.filtered_row_count if pr.filtered_row_count is not None else "n/a"
        lines.append(
            f"- **{pr.suite_id}**: preset `{preset}`, executable rows {rows}, max_rows {cap_s}"
        )
        if samp.get("band_allow_patterns"):
            lines.append(f"  - band_allow: {samp.get('band_allow_patterns')}")
        if samp.get("cost_groups"):
            lines.append(f"  - cost_groups: {samp.get('cost_groups')}")
    lines.extend(["", "### Executable ER (after filter merge)", ""])
    for pr in previews:
        if pr.scope_status != "included":
            continue
        samp = pr.effective_sampling or {}
        strategy = samp.get("er_strategy") or pr.er_strategy or "-"
        divisor = samp.get("scaling_units_divisor")
        div_s = str(divisor) if divisor is not None else "-"
        pulse_match = samp.get("costing_rule_match") or "-"
        er_preset = samp.get("er_preset") or "-"
        lines.append(
            f"- **{pr.suite_id}**: strategy `{strategy}`, er_preset `{er_preset}`, "
            f"scaling_units_divisor {div_s}, costing_rule_match `{pulse_match}`"
        )
    lines.extend(["", "### Rate plans in design", ""])
    for rp in sorted(summary.rate_plans):
        lines.append(f"- {rp}")
    lines.extend(["", "### Event classes in design", ""])
    for ec in sorted(summary.event_classes):
        lines.append(f"- {ec}")
    lines.extend(["", "### Charge segments in design", ""])
    for seg in sorted(summary.charge_segments):
        lines.append(f"- {seg}")
    if event_catalog and event_catalog.is_file():
        try:
            ets = list_event_types(event_catalog)
            lines.extend(
                [
                    "",
                    "### Event types (catalog) — fill allow / exclude / pending in filters MD",
                    "",
                    "| Event type | allow | exclude | pending |",
                    "|------------|-------|---------|---------|",
                ]
            )
            allow_set = {
                a.lower() for a in (filters.event_types_allow if filters else [])
            }
            excl = {
                i.name.lower(): i.reason
                for i in (filters.event_types_exclude if filters else [])
            }
            pend = {
                i.name.lower(): i.reason
                for i in (filters.event_types_pending if filters else [])
            }
            for name in ets:
                key = name.lower()
                a = "yes" if key in allow_set else ""
                e = excl.get(key, "")
                p = pend.get(key, "")
                lines.append(f"| {name} | {a} | {e} | {p} |")
        except (OSError, ValueError):
            pass
    if filters:
        lines.extend(["", "### Active filters", ""])
        for line in filters_human_summary(filters):
            lines.append(f"- {line}")
    lines.extend(
        (
            "",
            (
                "Confirm with QA, edit `bulk-rating-filters.md`, then "
                "`compose-suites --approve-scope` (+ `--row-selection` if any suite > threshold)."
            ),
            "",
        )
    )
    return "\n".join(lines)


def preview_to_markdown(previews: list[SuiteScopePreview]) -> str:
    lines = ["## Scope preview", ""]
    for pr in previews:
        lines.extend(
            (
                f"### {pr.suite_id}",
                "",
                f"- **Workbook:** `{pr.workbook_output}`",
                f"- **Scope:** {pr.scope_status}",
            )
        )
        if pr.exclusion_reason:
            lines.append(f"- **Excluded:** {pr.exclusion_reason}")
        lines.append(f"- **ER strategy:** {pr.er_strategy or '-'}")
        if pr.effective_sampling:
            lines.append(
                f"- **Executable sampling:** `{json.dumps(pr.effective_sampling, sort_keys=True)}`"
            )
        lines.append(f"- **Usage types:** {', '.join(pr.usage_types) or '-'}")
        if pr.filtered_row_count is not None:
            lines.append(
                f"- **Executable rows (after sampling):** {pr.filtered_row_count}"
            )
        if (
            pr.rows_if_shortened is not None
            and pr.filtered_row_count != pr.rows_if_shortened
        ):
            lines.append(f"- **Rows if shortened:** {pr.rows_if_shortened}")
        if pr.needs_row_confirmation:
            lines.append(
                "- **Action:** confirm row_selection (shorten vs full) before compose"
            )
        lines.append("- **Filters:**")
        for ef in pr.effective_filters:
            lines.append(f"  - {ef}")
        for w in pr.warnings:
            lines.append(f"- **Warning:** {w}")
        lines.append("")
    return "\n".join(lines)


def preview_to_json(previews: list[SuiteScopePreview]) -> dict[str, Any]:
    return {
        "suites": [
            {
                "suite_id": p.suite_id,
                "workbook_output": p.workbook_output,
                "scope_status": p.scope_status,
                "exclusion_reason": p.exclusion_reason,
                "estimated_rows": p.estimated_rows,
                "filtered_row_count": p.filtered_row_count,
                "rows_if_shortened": p.rows_if_shortened,
                "needs_row_confirmation": p.needs_row_confirmation,
                "effective_filters": p.effective_filters,
                "warnings": p.warnings,
                "design_filter": p.design_filter,
                "usage_types": p.usage_types,
                "er_strategy": p.er_strategy,
                "effective_sampling": p.effective_sampling,
            }
            for p in previews
        ]
    }
