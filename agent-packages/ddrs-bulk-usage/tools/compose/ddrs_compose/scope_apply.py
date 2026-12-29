"""Apply bulk-rating-filters.md to a discover draft payload."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ddrs_compose.bulk_rating_filters import (
    BulkRatingFilters,
    apply_filters_to_profile,
    effective_sampling_for_suite,
)
from ddrs_compose.scope_inventory import SuiteScopePreview, build_scope_previews


def apply_scope_to_payload(
    payload: dict[str, Any],
    filters: BulkRatingFilters,
    *,
    rate_plan: Path,
    layout_repo_root: Path,
    event_catalog: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any], list[SuiteScopePreview]]:
    """Mutate suites/er_profiles; return scope_applied dict and previews."""
    from ddrs_compose.paths import RepoLayout

    layout = RepoLayout.from_repo(layout_repo_root)
    previews = build_scope_previews(
        layout,
        rate_plan=rate_plan,
        event_catalog=event_catalog,
        filters=filters,
    )
    preview_by_id = {p.suite_id: p for p in previews}

    er_profiles: dict[str, dict[str, Any]] = dict(payload.get("er_profiles") or {})
    suites_out: list[dict[str, Any]] = []
    per_suite: dict[str, Any] = {}

    for suite in payload.get("suites") or []:
        sid = suite.get("id")
        if not isinstance(sid, str):
            continue
        pr = preview_by_id.get(sid)
        suite_copy = dict(suite)
        bulk = dict(suite_copy.get("bulk") or {})
        er_name = suite_copy.get("er_profile")
        if isinstance(er_name, str) and er_name in er_profiles:
            er_profiles[er_name] = apply_filters_to_profile(
                filters, sid, er_profiles[er_name]
            )

        if pr and pr.scope_status == "excluded":
            bulk["bulk_scope"] = "out_of_bulk"
            suite_copy["bulk"] = bulk
            suite_copy["scope_exclusion_reason"] = pr.exclusion_reason
            per_suite[sid] = {
                "status": "excluded",
                "reason": pr.exclusion_reason,
                "estimated_rows": pr.estimated_rows,
                "filtered_row_count": pr.filtered_row_count,
                "rows_if_shortened": pr.rows_if_shortened,
            }
        else:
            bulk["bulk_scope"] = "in_bulk"
            suite_copy["bulk"] = bulk
            per_suite[sid] = {
                "status": "included",
                "estimated_rows": pr.estimated_rows if pr else None,
                "filtered_row_count": pr.filtered_row_count if pr else None,
                "rows_if_shortened": pr.rows_if_shortened if pr else None,
                "needs_row_confirmation": pr.needs_row_confirmation if pr else False,
                "warnings": pr.warnings if pr else [],
                "effective_sampling": (
                    effective_sampling_for_suite(
                        filters,
                        sid,
                        (
                            er_profiles.get(er_name, {})
                            if isinstance(er_name, str)
                            else {}
                        ),
                    )
                    if filters
                    else {}
                ),
            }
        suites_out.append(suite_copy)

    payload = dict(payload)
    payload["suites"] = suites_out
    payload["er_profiles"] = er_profiles
    scope_applied = {
        "filters_path": filters.source_path.as_posix() if filters.source_path else "",
        "checksum": filters.checksum(),
        "per_suite": per_suite,
    }
    payload["scope_applied"] = scope_applied
    return payload, scope_applied, previews
