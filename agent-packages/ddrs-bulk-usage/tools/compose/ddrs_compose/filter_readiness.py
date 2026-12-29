"""Validate bulk-rating-filters.md before compose (QA scope gate)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TextIO

from ddrs_compose.bulk_rating_filters import (
    FILTERS_FILENAME,
    INVENTORY_FILENAME,
    BulkRatingFilters,
    NamedItem,
    filters_human_summary,
    suite_has_executable_er,
    suite_has_executable_sampling,
)
from ddrs_compose.qa_intent import (
    QaIntent,
    extract_qa_intent,
    intent_staleness_warnings,
)
from ddrs_compose.sampling_presets import (
    SamplingPresetError,
    known_preset_names,
    resolve_preset_id,
)
from ddrs_compose.scope_inventory import SuiteScopePreview


def is_placeholder_name(name: str) -> bool:
    return name.strip().lower().startswith("example ")


def _placeholder_issues(items: list[NamedItem], *, label: str) -> list[str]:
    out: list[str] = []
    for item in items:
        if is_placeholder_name(item.name):
            out.append(
                f"{label}: placeholder item {item.name!r} — replace with QA-agreed name or remove"
            )
    return out


def _allow_placeholder_issues(allow: list[str], *, label: str) -> list[str]:
    out: list[str] = []
    for name in allow:
        if is_placeholder_name(name):
            out.append(
                f"{label}: placeholder in allow list {name!r} — replace with QA-agreed name"
            )
    return out


def collect_readiness_issues(
    filters: BulkRatingFilters | None,
    *,
    filters_file_exists: bool,
) -> tuple[list[str], list[str]]:
    """Return (blocking_issues, warnings)."""
    blocks: list[str] = []
    warns: list[str] = []

    if not filters_file_exists or filters is None:
        blocks.append(
            f"Missing `{FILTERS_FILENAME}` — run `init-filters --rate-plan <path>` and agree scope with QA"
        )
        return blocks, warns

    strict = filters.require_filters
    if not strict:
        return blocks, warns

    if not filters.event_types_allow:
        blocks.append(
            "Event types ### allow is empty — list online/Diameter event types with QA (require_filters: true)"
        )

    blocks.extend(
        _allow_placeholder_issues(filters.event_types_allow, label="Event types allow")
    )
    blocks.extend(
        _placeholder_issues(filters.event_types_exclude, label="Event types exclude")
    )
    blocks.extend(
        _placeholder_issues(filters.event_types_pending, label="Event types pending")
    )
    blocks.extend(
        _placeholder_issues(filters.rate_plans_exclude, label="Rate plans exclude")
    )
    blocks.extend(
        _allow_placeholder_issues(filters.rate_plans_allow, label="Rate plans allow")
    )
    blocks.extend(
        _placeholder_issues(
            filters.event_classes_exclude, label="Event classes exclude"
        )
    )
    blocks.extend(
        _placeholder_issues(
            filters.charge_segments_exclude, label="Charge segments exclude"
        )
    )

    for seg, params in filters.charge_segment_constraints.items():
        if is_placeholder_name(seg):
            blocks.append(
                f"Charge segment constraint uses placeholder {seg!r} — use a real segment name"
            )
        if not params:
            warns.append(f"Charge segment constraint {seg!r} has no parameters")

    real_rp_exclude = [
        i for i in filters.rate_plans_exclude if not is_placeholder_name(i.name)
    ]
    if not filters.rate_plans_allow and not real_rp_exclude:
        warns.append(
            "Rate plans ### allow is empty and no real ### exclude entries — "
            "confirm with QA whether a whitelist is needed (deny_patterns alone may be enough)"
        )

    return blocks, warns


def collect_executable_sampling_issues(
    filters: BulkRatingFilters | None,
    previews: list[SuiteScopePreview],
) -> tuple[list[str], list[str]]:
    """Blocking issues when in-bulk suites lack machine-readable sampling rules."""
    blocks: list[str] = []
    warns: list[str] = []
    if filters is None or not filters.require_filters:
        return blocks, warns

    known = ", ".join(known_preset_names())
    for pr in previews:
        if pr.scope_status != "included":
            continue
        ov = filters.suite_overrides.get(pr.suite_id)
        if not suite_has_executable_sampling(ov):
            blocks.append(
                f"Suite {pr.suite_id}: no executable sampling "
                f"(set sampling_preset or cost_groups_allow / band_allow_patterns; "
                f"intent_note alone is ignored). Known presets: {known}"
            )
        elif ov and ov.entries.get("sampling_preset"):
            preset = ov.entries["sampling_preset"].strip()
            try:
                resolve_preset_id(preset)
            except SamplingPresetError:
                blocks.append(
                    f"Suite {pr.suite_id}: unknown sampling_preset {preset!r}"
                )

    return blocks, warns


def collect_er_and_intent_warnings(
    filters_path: Path,
    filters: BulkRatingFilters | None,
    previews: list[SuiteScopePreview],
) -> list[str]:
    warns: list[str] = []
    if filters_path.is_file():
        warns.extend(intent_staleness_warnings(filters_path))
    if filters is None:
        return warns
    intent = extract_qa_intent(filters_path) if filters_path.is_file() else QaIntent()
    for pr in previews:
        if pr.scope_status != "included":
            continue
        ov = filters.suite_overrides.get(pr.suite_id)
        has_er_text = bool(intent.suite_er.get(pr.suite_id))
        has_er_keys = suite_has_executable_er(ov)
        has_strategy = bool((pr.effective_sampling or {}).get("er_strategy"))
        if has_er_text and not has_er_keys and not has_strategy:
            warns.append(
                f"Suite {pr.suite_id}: QA intent — ER text present but no compiled "
                f"er_strategy/er_preset — agent must compile in this run"
            )
    return warns


def print_scope_approval_required(
    *,
    filters: BulkRatingFilters | None,
    filters_rel: str,
    inventory_rel: str,
    blocking_issues: list[str],
    warnings: list[str],
    preview_markdown: str = "",
    file: TextIO = sys.stderr,
) -> None:
    print(file=file)
    print("SCOPE APPROVAL REQUIRED", file=file)
    print(
        "Review bulk-rating scope with QA, fix filters if needed, then re-run compose with `--approve-scope`.",
        file=file,
    )
    print(f"  Filters file: `{filters_rel}`", file=file)
    print(f"  Inventory:    `{inventory_rel}`", file=file)
    print("  Validate:     `python -m ddrs_compose filters-validate`", file=file)
    print(
        "  Preview:      `python -m ddrs_compose scope-preview --rate-plan <path> --qa-checklist`",
        file=file,
    )
    if blocking_issues:
        print(file=file)
        print("Blocking issues:", file=file)
        for issue in blocking_issues:
            print(f"  - {issue}", file=file)
    if warnings:
        print(file=file)
        print("Warnings:", file=file)
        for w in warnings:
            print(f"  - {w}", file=file)
    if filters:
        print(file=file)
        print("Active filter summary:", file=file)
        for line in filters_human_summary(filters):
            print(f"  - {line}", file=file)
    if preview_markdown:
        print(file=file)
        print(preview_markdown, file=file)
    print(file=file)


def enforce_compose_scope_gates(
    layout_repo_root: Path,
    workspace_design_dir: Path,
    filters: BulkRatingFilters | None,
    *,
    approve_scope: bool,
    i_know_no_filters: bool,
    preview_markdown: str = "",
    previews: list[SuiteScopePreview] | None = None,
) -> tuple[bool, list[str]]:
    """
    Return (ok, blocking_issues). When ok is False, caller should exit 2.
    """
    filters_path = workspace_design_dir / FILTERS_FILENAME
    blocks, warns = collect_readiness_issues(
        filters,
        filters_file_exists=filters_path.is_file(),
    )
    if previews is not None:
        samp_blocks, samp_warns = collect_executable_sampling_issues(filters, previews)
        blocks.extend(samp_blocks)
        warns.extend(samp_warns)
        warns.extend(collect_er_and_intent_warnings(filters_path, filters, previews))

    if i_know_no_filters:
        print(
            "WARNING: --i-know-no-filters skips scope readiness checks (not for agent workflows)",
            file=sys.stderr,
        )
        if warns:
            for w in warns:
                print(f"WARNING: {w}", file=sys.stderr)
        return True, []

    if blocks:
        filters_rel = (
            filters_path.relative_to(layout_repo_root).as_posix()
            if filters_path.is_file()
            else FILTERS_FILENAME
        )
        inv = workspace_design_dir / INVENTORY_FILENAME
        inventory_rel = (
            inv.relative_to(layout_repo_root).as_posix()
            if inv.is_file()
            else INVENTORY_FILENAME
        )
        print_scope_approval_required(
            filters=filters,
            filters_rel=filters_rel,
            inventory_rel=inventory_rel,
            blocking_issues=blocks,
            warnings=warns,
            preview_markdown=preview_markdown if not approve_scope else "",
        )
        return False, blocks

    for w in warns:
        print(f"WARNING: {w}", file=sys.stderr)

    if not approve_scope:
        filters_rel = filters_path.relative_to(layout_repo_root).as_posix()
        inv = workspace_design_dir / INVENTORY_FILENAME
        inventory_rel = (
            inv.relative_to(layout_repo_root).as_posix()
            if inv.is_file()
            else INVENTORY_FILENAME
        )
        print_scope_approval_required(
            filters=filters,
            filters_rel=filters_rel,
            inventory_rel=inventory_rel,
            blocking_issues=[
                "User/QA scope not approved for this run — pass `--approve-scope` after review"
            ],
            warnings=warns,
            preview_markdown=preview_markdown,
        )
        return False, ["scope not approved"]

    return True, []
