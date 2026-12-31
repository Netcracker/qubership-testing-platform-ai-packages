# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# Similar blocks recur across the compose modules; the dedup is follow-up work.
# pylint: disable=missing-function-docstring,duplicate-code,too-many-lines
"""CLI for DDRS bulk compose (sandbox output only)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ddrs_compose import __version__
from ddrs_compose.bulk_rating_filters import (
    FILTERS_FILENAME,
    BulkRatingFilters,
    BulkRatingFiltersError,
    apply_filters_to_profile,
    load_filters_if_present,
    resolve_filters_init_source,
    suite_regex_validation_errors,
)
from ddrs_compose.compose_readiness import (
    draft_staleness_warnings,
    profile_compose_block_reason,
    sync_composable_flags,
)
from ddrs_compose.compose_report import (
    ComposeSuiteResult,
    describe_suite_filters,
    print_compose_banner,
    write_compose_report_md,
)
from ddrs_compose.defaults import (
    DEFAULT_SUBSCRIBER_ACCOUNT,
    DEFAULT_SUBSCRIBER_IMSI,
    DEFAULT_SUBSCRIBER_MSISDN,
)
from ddrs_compose.discover import discover_to_sandbox
from ddrs_compose.er_intl_voice import IntlVoiceParams, build_intl_voice_rows
from ddrs_compose.er_profiles import (
    ErProfileError,
    ProfileContext,
    build_rows,
    registered,
    strategy_supports_case_selection,
)
from ddrs_compose.er_rate_plan_common import HEADERS
from ddrs_compose.event_type_catalog import list_event_types
from ddrs_compose.family_propose import (
    propose_families,
    write_families_proposal_json,
    write_family_skeleton,
)
from ddrs_compose.family_workbooks import (
    prepare_sandbox_runner_contract,
    sync_shared_ddrs_to_workspace,
)
from ddrs_compose.filter_readiness import (
    collect_er_and_intent_warnings,
    collect_executable_sampling_issues,
    collect_readiness_issues,
    enforce_compose_scope_gates,
)
from ddrs_compose.greenfield import write_greenfield_handoff
from ddrs_compose.handoff import write_handoff, write_manifest
from ddrs_compose.paths import WORKSPACE_TESTS_DDRS, RepoLayout
from ddrs_compose.persist_compose_policy import persist_compose_policy
from ddrs_compose.project_config import (
    ProjectConfig,
    ProjectConfigError,
    SuiteEntry,
    parse_config,
    read_config,
)
from ddrs_compose.qa_intent import (
    apply_suite_compiled_patch,
    ensure_suite_override_section,
    extract_qa_intent,
    intent_fingerprints,
    intent_staleness_warnings,
    read_compiled_metadata,
    write_compiled_metadata,
)
from ddrs_compose.rate_plan_discover import (
    auto_event_catalog_path,
    load_rate_plan_summary,
)
from ddrs_compose.repo_gate import apply_repo_gate, check_repo_root
from ddrs_compose.row_cap import (
    confirm_threshold,
    effective_shorten_cap,
    prepare_compose_profile,
    print_row_confirmation_required,
    row_selection_for_suite,
)
from ddrs_compose.scope_inventory import (
    build_scope_previews,
    estimate_suite_row_counts,
    preview_to_json,
    preview_to_markdown,
    qa_checklist_markdown,
    write_scope_inventory_md,
)
from ddrs_compose.suite_discover import discover_suites, rate_plan_has_intl_groups
from ddrs_compose.workbook_diff import diff_workbooks, plan_rows_from_intl_aoa
from ddrs_compose.workbook_fill import fill_workbook_aoa
from ddrs_compose.workbook_subscriber import (
    ComposeSubscriberStepResult,
    SubscriberBindingsError,
    after_compose_subscriber_step,
    apply_subscribers_to_paths,
    bindings_triple_from_cli,
    default_bindings_path,
    load_subscriber_bindings,
    normalize_subscriber_bindings_file,
    persist_subscribers_to_plan,
    resolve_subscriber_bindings_path,
    resolve_workbook_path,
    try_read_config_for_b_flag,
)


def _suite_profile_for_compose(
    cfg: ProjectConfig,
    suite: SuiteEntry,
    filters: BulkRatingFilters | None,
) -> dict[str, Any]:
    """Resolve er_profile and apply bulk-rating-filters.md (executable layer 2)."""
    body = dict(cfg.resolve_profile(suite))
    if filters is None:
        return body
    return apply_filters_to_profile(filters, suite.id, body)


def _apply_repo_gate_from_args(layout: RepoLayout, args: argparse.Namespace) -> list[str]:
    return apply_repo_gate(
        layout.repo_root,
        soft=getattr(args, "soft_repo_gate", False),
        require_canonical=not getattr(args, "no_canonical", False),
    )


def cmd_check_repo(args: argparse.Namespace) -> int:
    errors = check_repo_root(Path(args.repo_root), require_canonical=not args.no_canonical)
    if errors:
        if getattr(args, "soft_repo_gate", False):
            for e in errors:
                print(f"WARNING: {e}", file=sys.stderr)
            return 0
        print("FAIL:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("OK")
    return 0


def cmd_ensure_workspace(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    _apply_repo_gate_from_args(layout, args)
    layout.ensure_workspace_dirs()
    print(layout.workspace_root)
    return 0


def cmd_list_event_types(args: argparse.Namespace) -> int:
    names = list_event_types(Path(args.catalog))
    for n in names:
        print(n)
    return 0


# Every handler takes the parsed args; this one reads nothing from it.
def cmd_list_strategies(args: argparse.Namespace) -> int:  # pylint: disable=unused-argument
    for name in registered():
        print(name)
    return 0


# Each catalog (rate plan, QA, event) is optional and checked separately.
def cmd_discover_suites(args: argparse.Namespace) -> int:  # pylint: disable=too-many-branches
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    gate_warnings = _apply_repo_gate_from_args(layout, args)
    rate_plan = Path(args.rate_plan).resolve() if args.rate_plan else None
    if rate_plan and not rate_plan.is_file():
        raise SystemExit(f"rate plan not found: {rate_plan}")
    qa_catalog = Path(args.catalog).resolve() if args.catalog else None
    if qa_catalog and not qa_catalog.is_file():
        raise SystemExit(f"QA catalog not found: {qa_catalog}")
    event_catalog = Path(args.event_catalog).resolve() if args.event_catalog else None
    if event_catalog and not event_catalog.is_file():
        raise SystemExit(f"event catalog not found: {event_catalog}")
    if rate_plan and not event_catalog:
        auto = auto_event_catalog_path(rate_plan)
        if auto and auto.is_file():
            event_catalog = auto
            print(
                f"NOTE: using event catalog beside rate plan: {event_catalog}",
                file=sys.stderr,
            )
    try:
        report = discover_to_sandbox(
            layout,
            rate_plan=rate_plan,
            qa_catalog=qa_catalog,
            event_catalog=event_catalog,
            force=args.force,
        )
    except (ProjectConfigError, ValueError, FileNotFoundError) as exc:
        print(f"discover failed: {exc}", file=sys.stderr)
        return 1
    if rate_plan:
        for folder in prepare_sandbox_runner_contract(layout):
            print(
                f"NOTE: merged canonical family values into sandbox bulk/{folder}/family.json",
                file=sys.stderr,
            )
    else:
        sync_shared_ddrs_to_workspace(layout)
    print(report.draft_path)
    for suite in report.suites:
        er = suite["er_profile"]
        marker = "" if er != "TBD" else " [TBD]"
        print(f"  - {suite['id']} -> {suite['workbook']['output']} (er_profile={er}){marker}")
    if report.existing_project_config:
        print(
            f"NOTE: promoted plan may exist at {report.existing_project_config}; "
            "compose --config-source auto still prefers this sandbox draft.",
            file=sys.stderr,
        )
    if report.composable_suites:
        print(
            "NOTE: compose now: " + ", ".join(report.composable_suites),
            file=sys.stderr,
        )
    if report.pending_profile_suites:
        print(
            "NOTE: discovered; rate-plan compose recipe pending: " + ", ".join(report.pending_profile_suites),
            file=sys.stderr,
        )
        print(
            "NOTE: pending suites lack a registered er_profile strategy in the installed package — "
            "upgrade compose or extend er_profiles.py; re-run discover --force after.",
            file=sys.stderr,
        )
    if getattr(args, "compose", False):
        if not report.composable_suites:
            print("compose skipped: no composable suites in draft", file=sys.stderr)
            return 1
        print(
            "NOTE: running compose-suites for: " + ", ".join(report.composable_suites),
            file=sys.stderr,
        )
        return run_compose_suites(
            layout,
            read_config(layout, prefer=args.config_source),
            use_template=getattr(args, "use_template", False),
            only=None,
            exclude=None,
            composable_only=True,
            strict=True,
            approve_scope=getattr(args, "approve_scope", False),
            i_know_no_filters=getattr(args, "i_know_no_filters", False),
            row_selection=getattr(args, "row_selection", None) or None,
            save_compose_policy=getattr(args, "save_compose_policy", False),
            soft_repo_gate=getattr(args, "soft_repo_gate", False),
            repo_gate_warnings=gate_warnings,
            **_subscriber_step_kwargs_from_args(args),
        )
    return 0


def _print_draft_warnings(cfg: ProjectConfig) -> None:
    for line in draft_staleness_warnings(cfg.raw):
        print(f"WARNING: {line}", file=sys.stderr)


def _load_config(args: argparse.Namespace, layout: RepoLayout) -> ProjectConfig:
    if args.config:
        path = Path(args.config).resolve()
        if not path.is_file():
            raise SystemExit(f"config not found: {path}")
        kind = "project" if path == (layout.canonical_root / "ddrs-project.json").resolve() else "sandbox-draft"
        raw = json.loads(path.read_text(encoding="utf-8"))
        return parse_config(raw, source_path=path, source_kind=kind, layout=layout)
    return read_config(layout, prefer=args.config_source)


def _compose_one(
    layout: RepoLayout,
    cfg: ProjectConfig,
    suite: SuiteEntry,
    *,
    use_template: bool,
    profile_override: dict[str, Any] | None = None,
) -> dict[str, str]:
    if suite.er_profile == "TBD" or not suite.er_profile:
        raise ErProfileError(f"suite {suite.id!r} has no er_profile — edit the draft before compose")
    profile = profile_override if profile_override is not None else cfg.resolve_profile(suite)
    sync_composable_flags(profile)
    block = profile_compose_block_reason(profile)
    if block:
        raise ErProfileError(f"suite {suite.id!r}: {block}")
    rows = build_rows(profile, ProfileContext(repo_root=layout.repo_root))
    out_path = (layout.repo_root / suite.workbook_output).resolve()
    fill_workbook_aoa(out_path, rows, use_template=use_template, repo_root=layout.repo_root)
    return {
        "suite": suite.id,
        "workspace": out_path.relative_to(layout.repo_root).as_posix(),
        "relative_under_workspace": out_path.relative_to(layout.workspace_root).as_posix(),
        "row_count": str(len(rows) - 1),
    }


def _subscriber_step_kwargs_from_args(args: argparse.Namespace) -> dict[str, object]:
    return {
        "subscriber_bindings_path": getattr(args, "subscriber_bindings", "") or "",
        "sync_subscriber_bindings": not getattr(args, "no_sync_subscriber_bindings", False),
        "apply_subscriber_bindings": not getattr(args, "no_apply_subscriber_bindings", False),
        "bindings_sync_mode": getattr(args, "subscriber_bindings_sync_mode", "fill-empty"),
    }


# One keyword per concern the handoff reports.
def _emit_handoff(  # pylint: disable=too-many-arguments
    layout: RepoLayout,
    cfg: ProjectConfig,
    results: list[dict[str, str]],
    *,
    compose_report_path: Path | None = None,
    soft_repo_gate: bool = False,
    repo_gate_warnings: list[str] | None = None,
    subscriber_step: ComposeSubscriberStepResult | None = None,
) -> None:
    artifacts: list[dict[str, str]] = []
    lines: list[str] = []
    for r in results:
        artifacts.append(
            {
                "workspace": r["workspace"],
                "relative_under_workspace": r["relative_under_workspace"],
            }
        )
        lines.append(f"- **{r['suite']}** -> `{r['workspace']}` ({r['row_count']} rows)")
    skip_runner_validate = soft_repo_gate
    write_handoff(
        layout,
        summary=(
            f"Compose from `{cfg.source_path.as_posix()}` ({cfg.source_kind}):\n" + "\n".join(lines)
            if lines
            else "no suites composed"
        ),
        artifacts=artifacts,
        validate_cmd=(
            "python tools/ddrs/ddrs.pyz validate ddrs-bulk-usage/tests-ddrs/input/<book>.xlsx "
            "--project ddrs-bulk-usage/tests-ddrs"
        ),
        skip_runner_validate=skip_runner_validate,
        repo_gate_warnings=repo_gate_warnings,
    )
    manifest: dict[str, object] = {
        "command": "compose-suites",
        "config": cfg.source_path.as_posix(),
        "config_kind": cfg.source_kind,
        "suites": results,
    }
    if soft_repo_gate:
        manifest["soft_repo_gate"] = True
    if repo_gate_warnings:
        manifest["repo_gate_warnings"] = repo_gate_warnings
    if skip_runner_validate:
        manifest["runner_validate_skipped"] = True
    scope = cfg.raw.get("scope_applied")
    if scope:
        manifest["scope_applied"] = scope
    if compose_report_path:
        manifest["compose_report"] = compose_report_path.relative_to(layout.repo_root).as_posix()
    if subscriber_step is not None:
        manifest["subscriber_bindings_path"] = subscriber_step.bindings_path.relative_to(layout.repo_root).as_posix()
        manifest["subscriber_bindings_synced"] = subscriber_step.synced
        manifest["subscriber_bindings_applied"] = subscriber_step.applied
        if subscriber_step.applied_workbooks:
            manifest["subscriber_bindings_applied_workbooks"] = subscriber_step.applied_workbooks
    write_manifest(layout, manifest)


def cmd_compose_suite(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    gate_warnings = _apply_repo_gate_from_args(layout, args)
    try:
        cfg = _load_config(args, layout)
    except (ProjectConfigError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 1
    return run_compose_suites(
        layout,
        cfg,
        use_template=args.use_template,
        only=[args.suite_id],
        exclude=None,
        composable_only=False,
        strict=True,
        report_only=False,
        verbose=True,
        row_selection=getattr(args, "row_selection", None) or None,
        approve_scope=getattr(args, "approve_scope", False),
        i_know_no_filters=getattr(args, "i_know_no_filters", False),
        save_compose_policy=getattr(args, "save_compose_policy", False),
        soft_repo_gate=getattr(args, "soft_repo_gate", False),
        repo_gate_warnings=gate_warnings,
        **_subscriber_step_kwargs_from_args(args),
    )


def _rate_plan_from_config(cfg: ProjectConfig, layout: RepoLayout) -> Path | None:
    raw = (cfg.design_sources or {}).get("rate_plan_workbook")
    if not isinstance(raw, str) or not raw.strip():
        return None
    p = Path(raw)
    if not p.is_absolute():
        p = (layout.repo_root / p).resolve()
    return p if p.is_file() else None


def _event_catalog_from_config(cfg: ProjectConfig, layout: RepoLayout) -> Path | None:
    raw = (cfg.design_sources or {}).get("event_type_catalog")
    if isinstance(raw, str) and raw.strip():
        p = Path(raw)
        if not p.is_absolute():
            p = (layout.repo_root / p).resolve()
        if p.is_file():
            return p
    rate_plan = _rate_plan_from_config(cfg, layout)
    if rate_plan:
        auto = auto_event_catalog_path(rate_plan)
        if auto and auto.is_file():
            return auto
    return None


def _scope_preview_markdown_for_gate(
    layout: RepoLayout,
    cfg: ProjectConfig,
    *,
    rate_plan: Path,
    filters: BulkRatingFilters | None,
) -> str:
    event_catalog = _event_catalog_from_config(cfg, layout)
    previews = build_scope_previews(
        layout,
        rate_plan=rate_plan,
        event_catalog=event_catalog,
        filters=filters,
    )
    summary = load_rate_plan_summary(rate_plan)
    return qa_checklist_markdown(
        rate_plan=rate_plan,
        summary=summary,
        event_catalog=event_catalog,
        filters=filters,
        previews=previews,
    )


# One keyword per CLI option the compose command carries; the handler walks the suites in one pass.
def run_compose_suites(  # pylint: disable=too-many-arguments,too-many-branches,too-many-locals,too-many-statements
    layout: RepoLayout,
    cfg: ProjectConfig,
    *,
    use_template: bool,
    only: list[str] | None,
    exclude: list[str] | None,
    composable_only: bool,
    strict: bool,
    report_only: bool = False,
    verbose: bool = True,
    row_selection: str | None = None,
    approve_scope: bool = False,
    i_know_no_filters: bool = False,
    save_compose_policy: bool = False,
    soft_repo_gate: bool = False,
    repo_gate_warnings: list[str] | None = None,
    subscriber_bindings_path: str = "",
    sync_subscriber_bindings: bool = True,
    apply_subscriber_bindings: bool = True,
    bindings_sync_mode: str = "fill-empty",
) -> int:
    print(f"config: {cfg.source_path} ({cfg.source_kind})", file=sys.stderr)
    _print_draft_warnings(cfg)
    for folder in prepare_sandbox_runner_contract(layout):
        print(
            f"NOTE: merged canonical family values into sandbox bulk/{folder}/family.json",
            file=sys.stderr,
        )
    filters_path = layout.workspace_design(FILTERS_FILENAME)
    filters = load_filters_if_present(filters_path)

    if filters is None:
        for w in BulkRatingFilters().warnings_if_missing():
            print(f"WARNING: {w}", file=sys.stderr)
    else:
        for w in filters.warnings_if_missing():
            print(f"WARNING: {w}", file=sys.stderr)

    rate_plan = _rate_plan_from_config(cfg, layout)
    preview_md = ""
    gate_previews = []
    if rate_plan:
        event_catalog = _event_catalog_from_config(cfg, layout)
        gate_previews = build_scope_previews(
            layout,
            rate_plan=rate_plan,
            event_catalog=event_catalog,
            filters=filters,
        )
        preview_md = qa_checklist_markdown(
            rate_plan=rate_plan,
            summary=load_rate_plan_summary(rate_plan),
            event_catalog=event_catalog,
            filters=filters,
            previews=gate_previews,
        )
    ok, _ = enforce_compose_scope_gates(
        layout.repo_root,
        filters_path.parent,
        filters,
        approve_scope=approve_scope,
        i_know_no_filters=i_know_no_filters,
        preview_markdown=preview_md,
        previews=gate_previews or None,
    )
    if not ok:
        return 2

    only_set = set(only or [])
    exclude_set = set(exclude or [])
    results: list[dict[str, str]] = []
    failures: list[str] = []
    skipped_not_composable: list[str] = []
    report_rows: list[ComposeSuiteResult] = []

    scope_rows = (cfg.raw.get("scope_applied") or {}).get("per_suite") or {}
    candidates: list[SuiteEntry] = []
    for suite in cfg.suites:
        if only_set and suite.id not in only_set:
            continue
        if suite.id in exclude_set:
            continue
        if suite.bulk.get("bulk_scope") == "out_of_bulk":
            report_rows.append(
                ComposeSuiteResult(
                    suite_id=suite.id,
                    workbook_path=suite.workbook_output,
                    row_count=0,
                    er_strategy="",
                    skipped=True,
                    skip_reason=suite.raw.get("scope_exclusion_reason") or "out_of_bulk",
                )
            )
            print(f"  skip {suite.id}: out_of_bulk scope", file=sys.stderr)
            continue
        profile = cfg.resolve_profile(suite)
        sync_composable_flags(profile)
        if composable_only and profile_compose_block_reason(profile):
            skipped_not_composable.append(suite.id)
            print(
                f"  skip {suite.id}: {profile_compose_block_reason(profile)}",
                file=sys.stderr,
            )
            continue
        candidates.append(suite)

    thr = confirm_threshold(filters)
    cap = effective_shorten_cap(filters)
    needs_confirm_list: list[tuple[str, int, int]] = []
    if rate_plan is not None:
        for suite in candidates:
            base = _suite_profile_for_compose(cfg, suite, filters)
            counts = estimate_suite_row_counts(
                rate_plan,
                base,
                design_filter=suite.design_filter,
                repo_root=layout.repo_root,
                cap=cap,
            )
            if counts.filtered_rows is None:
                kind = str(base.get("type") or "")
                why = f" ({kind})" if kind else ""
                print(
                    f"WARNING: cannot estimate rows for suite {suite.id}{why}: "
                    "the row confirmation gate does not cover it",
                    file=sys.stderr,
                )
                continue
            if counts.needs_confirmation(thr):
                sel = row_selection_for_suite(filters, suite.id, cli_selection=row_selection)
                if not sel:
                    uncapped = counts.uncapped_rows or counts.filtered_rows or 0
                    short = counts.rows_if_shortened or min(uncapped, cap)
                    needs_confirm_list.append((suite.id, uncapped, short))
        if needs_confirm_list:
            print_row_confirmation_required(needs_confirm_list, threshold=thr, shorten_cap=cap)
            return 2

    phase_total = len(candidates)
    for phase_index, suite in enumerate(candidates, start=1):
        per = scope_rows.get(suite.id, {})
        filtered_est = per.get("filtered_row_count") or per.get("estimated_rows")
        if verbose:
            print_compose_banner(
                phase_index=phase_index,
                phase_total=phase_total,
                suite=suite,
                cfg=cfg,
                estimated_rows=filtered_est,
                filtered_row_count=per.get("filtered_row_count"),
                rows_if_shortened=per.get("rows_if_shortened"),
            )
        filters_applied = describe_suite_filters(cfg, suite)
        warnings = list(scope_rows.get(suite.id, {}).get("warnings") or [])
        if report_only:
            report_rows.append(
                ComposeSuiteResult(
                    suite_id=suite.id,
                    workbook_path=suite.workbook_output,
                    row_count=0,
                    er_strategy=str(cfg.resolve_profile(suite).get("type") or ""),
                    filters_applied=filters_applied,
                    warnings=warnings,
                    skipped=True,
                    skip_reason="report_only",
                )
            )
            continue
        try:
            base_profile = _suite_profile_for_compose(cfg, suite, filters)
            sel = row_selection_for_suite(filters, suite.id, cli_selection=row_selection)
            if sel == "shorten":
                kind = str(base_profile.get("type") or "")
                if kind and not strategy_supports_case_selection(kind):
                    print(
                        f"WARNING: shorten has no effect for suite {suite.id} "
                        f"(strategy {kind} ignores case_selection)",
                        file=sys.stderr,
                    )
            compose_profile = prepare_compose_profile(base_profile, selection=sel, cap=cap)
            row_result = _compose_one(
                layout,
                cfg,
                suite,
                use_template=use_template,
                profile_override=compose_profile,
            )
            results.append(row_result)
            rc = int(row_result["row_count"])
            if filtered_est is not None and rc != filtered_est and sel != "full":
                warnings.append(f"output {rc} rows (filtered selection was {filtered_est})")
            report_rows.append(
                ComposeSuiteResult(
                    suite_id=suite.id,
                    workbook_path=row_result["workspace"],
                    row_count=rc,
                    er_strategy=str(cfg.resolve_profile(suite).get("type") or ""),
                    filters_applied=filters_applied,
                    warnings=warnings,
                )
            )
            print(
                f"  ok  {suite.id} -> {row_result['workspace']} ({row_result['row_count']} rows)",
                file=sys.stderr,
            )
        except (ErProfileError, ValueError, FileNotFoundError) as exc:
            failures.append(f"{suite.id}: {exc}")
            print(f"  fail {suite.id}: {exc}", file=sys.stderr)
    report_path = write_compose_report_md(
        layout,
        report_rows,
        runner_validate_skipped=soft_repo_gate,
        repo_gate_warnings=repo_gate_warnings,
    )
    print(
        f"NOTE: compose report -> {report_path.relative_to(layout.repo_root).as_posix()}",
        file=sys.stderr,
    )
    subscriber_step: ComposeSubscriberStepResult | None = None
    if not report_only and results and (sync_subscriber_bindings or apply_subscriber_bindings):
        bindings_path = resolve_subscriber_bindings_path(layout, subscriber_bindings_path)
        composed_paths = [(layout.repo_root / r["workspace"]).resolve() for r in results]
        subscriber_step = after_compose_subscriber_step(
            layout,
            cfg,
            composed_paths,
            bindings_path=bindings_path,
            sync_bindings=sync_subscriber_bindings,
            allow_apply=apply_subscriber_bindings,
            sync_bindings_mode=bindings_sync_mode,
        )
    _emit_handoff(
        layout,
        cfg,
        results,
        compose_report_path=report_path,
        soft_repo_gate=soft_repo_gate,
        repo_gate_warnings=repo_gate_warnings,
        subscriber_step=subscriber_step,
    )
    if skipped_not_composable and composable_only and not only_set:
        print(
            "Skipped (not composable with installed package): " + ", ".join(skipped_not_composable),
            file=sys.stderr,
        )
    if failures:
        print("Failures:", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1 if strict else 0

    if save_compose_policy and row_selection in ("shorten", "full") and filters_path.is_file():
        suite_ids = [sid for sid, _, _ in needs_confirm_list] or [s.id for s in candidates]
        try:
            persist_compose_policy(
                filters_path,
                row_selection=row_selection,
                suite_ids=suite_ids or None,
            )
            print(
                f"NOTE: saved compose policy to {filters_path.relative_to(layout.repo_root).as_posix()}",
                file=sys.stderr,
            )
        except ValueError as exc:
            print(f"WARNING: could not save compose policy: {exc}", file=sys.stderr)

    return 0


def cmd_compose_suites(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    gate_warnings = _apply_repo_gate_from_args(layout, args)
    try:
        cfg = _load_config(args, layout)
    except (ProjectConfigError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 1
    composable_only = not getattr(args, "all_discovered", False)
    return run_compose_suites(
        layout,
        cfg,
        use_template=args.use_template,
        only=args.only,
        exclude=args.exclude,
        composable_only=composable_only,
        strict=args.strict,
        report_only=getattr(args, "report_only", False),
        verbose=not getattr(args, "quiet", False),
        row_selection=getattr(args, "row_selection", None) or None,
        approve_scope=getattr(args, "approve_scope", False),
        i_know_no_filters=getattr(args, "i_know_no_filters", False),
        save_compose_policy=getattr(args, "save_compose_policy", False),
        soft_repo_gate=getattr(args, "soft_repo_gate", False),
        repo_gate_warnings=gate_warnings,
        **_subscriber_step_kwargs_from_args(args),
    )


def cmd_init_filters(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    _apply_repo_gate_from_args(layout, args)
    layout.ensure_workspace_dirs()
    dest = layout.workspace_design(FILTERS_FILENAME)
    if not dest.is_file() or args.force:
        try:
            source = resolve_filters_init_source(
                template=Path(args.template).resolve() if args.template else None,
                seed=getattr(args, "seed", None) or None,
            )
        except BulkRatingFiltersError as exc:
            raise SystemExit(str(exc)) from exc
        if not source.is_file():
            raise SystemExit(f"filters seed not found: {source}")
        body = source.read_text(encoding="utf-8")
        marker = "\n---\n\n# Bulk rating scope filters\n"
        if marker in body:
            body = body.split(marker, 1)[1]
            body = "# Bulk rating scope filters\n" + body
        dest.write_text(body, encoding="utf-8")
        print(dest)
        print(f"NOTE: copied from {source}", file=sys.stderr)
    else:
        print(f"NOTE: exists (use --force to overwrite): {dest}", file=sys.stderr)
    rate_plan = Path(args.rate_plan).resolve() if args.rate_plan else None
    if rate_plan and rate_plan.is_file():
        event_catalog = Path(args.event_catalog).resolve() if args.event_catalog else None
        if not event_catalog:
            auto = auto_event_catalog_path(rate_plan)
            if auto and auto.is_file():
                event_catalog = auto
        filters = load_filters_if_present(dest)
        previews = build_scope_previews(
            layout,
            rate_plan=rate_plan,
            event_catalog=event_catalog,
            filters=filters,
        )
        inv = write_scope_inventory_md(
            layout,
            rate_plan=rate_plan,
            event_catalog=event_catalog,
            filters=filters,
            previews=previews,
        )
        print(inv, file=sys.stderr)
    elif not rate_plan:
        print("NOTE: pass --rate-plan to generate scope-inventory.md", file=sys.stderr)
    return 0


def cmd_scope_preview(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    _apply_repo_gate_from_args(layout, args)
    rate_plan = Path(args.rate_plan).resolve()
    if not rate_plan.is_file():
        raise SystemExit(f"rate plan not found: {rate_plan}")
    event_catalog = Path(args.event_catalog).resolve() if args.event_catalog else None
    if not event_catalog:
        auto = auto_event_catalog_path(rate_plan)
        if auto and auto.is_file():
            event_catalog = auto
    filters = load_filters_if_present(layout.workspace_design(FILTERS_FILENAME))
    previews = build_scope_previews(
        layout,
        rate_plan=rate_plan,
        event_catalog=event_catalog,
        filters=filters,
        suite_id_filter=args.suite or None,
    )
    if args.json:
        print(json.dumps(preview_to_json(previews), indent=2))
    elif getattr(args, "qa_checklist", False):
        summary = load_rate_plan_summary(rate_plan)
        print(
            qa_checklist_markdown(
                rate_plan=rate_plan,
                summary=summary,
                event_catalog=event_catalog,
                filters=filters,
                previews=previews,
            )
        )
    else:
        print(preview_to_markdown(previews))
    return 0


def cmd_filters_validate(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    _apply_repo_gate_from_args(layout, args)
    filters_path = layout.workspace_design(FILTERS_FILENAME)
    filters = load_filters_if_present(filters_path)
    blocks, warns = collect_readiness_issues(
        filters,
        filters_file_exists=filters_path.is_file(),
    )
    blocks.extend(suite_regex_validation_errors(filters))
    rate_plan_arg = getattr(args, "rate_plan", "") or ""
    if rate_plan_arg:
        rate_plan = Path(rate_plan_arg)
        if not rate_plan.is_file():
            print(f"WARNING: rate plan not found: {rate_plan}", file=sys.stderr)
        else:
            event_catalog = Path(args.event_catalog) if getattr(args, "event_catalog", "") else None
            if event_catalog is not None and not event_catalog.is_file():
                event_catalog = auto_event_catalog_path(rate_plan)
            previews = build_scope_previews(
                layout,
                rate_plan=rate_plan,
                event_catalog=(event_catalog if event_catalog and event_catalog.is_file() else None),
                filters=filters,
            )
            samp_blocks, samp_warns = collect_executable_sampling_issues(filters, previews)
            blocks.extend(samp_blocks)
            warns.extend(samp_warns)
            warns.extend(collect_er_and_intent_warnings(filters_path, filters, previews))
    elif filters_path.is_file():
        warns.extend(intent_staleness_warnings(filters_path))
    for w in warns:
        print(f"WARNING: {w}", file=sys.stderr)
    if blocks:
        print("Filters not ready:", file=sys.stderr)
        for b in blocks:
            print(f"  - {b}", file=sys.stderr)
        return 2
    print("OK: bulk-rating-filters.md passes readiness checks")
    return 0


def cmd_show_qa_intent(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    path = layout.workspace_design(FILTERS_FILENAME)
    if not path.is_file():
        raise SystemExit(f"filters file not found: {path}")
    intent = extract_qa_intent(path)
    scope_sha, er_sha = intent_fingerprints(intent)
    meta = read_compiled_metadata(path)
    payload = {
        "filters_path": str(path),
        "scope_lines": intent.scope_lines,
        "suite_er": intent.suite_er,
        "fingerprints": {
            "intent_scope_sha256": scope_sha,
            "intent_er_sha256": er_sha,
        },
        "compiled_metadata": {
            "intent_scope_sha256": meta.intent_scope_sha256,
            "intent_er_sha256": meta.intent_er_sha256,
            "compiled_at": meta.compiled_at,
        },
        "staleness_warnings": intent_staleness_warnings(path),
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def cmd_apply_compiled(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    path = layout.workspace_design(FILTERS_FILENAME)
    if not path.is_file():
        raise SystemExit(f"filters file not found: {path}")
    try:
        if args.json_file:
            data = json.loads(Path(args.json_file).read_text(encoding="utf-8"))
        else:
            data = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"apply-compiled: invalid JSON: {exc}") from exc
    if args.suite:
        patches = {args.suite: data}
    elif isinstance(data, dict) and all(isinstance(v, dict) for v in data.values()):
        patches = data
    else:
        raise SystemExit("pass --suite with a JSON object, or stdin JSON map suite_id -> entries")
    for sid, entries in patches.items():
        try:
            ensure_suite_override_section(path, sid)
            apply_suite_compiled_patch(path, sid, entries)
        except ValueError as exc:
            raise SystemExit(f"apply-compiled failed for {sid}: {exc}") from exc
        print(f"OK: patched {sid}", file=sys.stderr)
    print(path)
    return 0


def cmd_stamp_compiled_metadata(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    path = layout.workspace_design(FILTERS_FILENAME)
    if not path.is_file():
        raise SystemExit(f"filters file not found: {path}")
    intent = extract_qa_intent(path)
    scope_sha, er_sha = intent_fingerprints(intent)
    write_compiled_metadata(
        path,
        intent_scope_sha256=scope_sha,
        intent_er_sha256=er_sha,
    )
    print(path)
    return 0


# The preview assembles the catalog, the filters, and the sampling in one pass.
def cmd_preview_er_sample(args: argparse.Namespace) -> int:  # pylint: disable=too-many-locals
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    _apply_repo_gate_from_args(layout, args)
    suite_id = args.suite
    if not suite_id:
        raise SystemExit("--suite is required")
    try:
        cfg = read_config(layout, prefer=args.config_source)
    except ProjectConfigError as exc:
        raise SystemExit(str(exc)) from exc
    suite = cfg.suite(suite_id)
    filters = load_filters_if_present(layout.workspace_design(FILTERS_FILENAME))
    body = _suite_profile_for_compose(cfg, suite, filters)
    rate_wb = body.get("rate_plan_workbook")
    if isinstance(rate_wb, str) and not Path(rate_wb).is_absolute():
        body = dict(body)
        body["rate_plan_workbook"] = str((layout.repo_root / rate_wb).resolve())
    ctx = ProfileContext(repo_root=layout.repo_root)
    try:
        rows = build_rows(body, ctx)
    except (ErProfileError, ValueError) as exc:
        raise SystemExit(f"build_rows failed: {exc}") from exc
    er_idx = HEADERS.index("EVENT COST ER")
    tc_idx = HEADERS.index("TC ID")
    sample = rows[1 : 1 + max(1, args.limit)]
    out = []
    for row in sample:
        if len(row) <= er_idx:
            continue
        out.append(
            {
                "tc_id": row[tc_idx] if len(row) > tc_idx else "",
                "event_cost_er": row[er_idx],
            }
        )
    print(
        json.dumps(
            {"suite": suite_id, "er_strategy": body.get("type"), "samples": out},
            indent=2,
        )
    )
    return 0


def cmd_persist_compose_policy(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    _apply_repo_gate_from_args(layout, args)
    filters_path = layout.workspace_design(FILTERS_FILENAME)
    if not filters_path.is_file():
        raise SystemExit(f"filters file not found: {filters_path}")
    suite_ids = list(args.suite) if args.suite else None
    try:
        persist_compose_policy(
            filters_path,
            row_selection=args.row_selection,
            suite_ids=suite_ids,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(filters_path)
    return 0


def cmd_normalize_subscriber_bindings(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    layout.ensure_workspace_dirs()
    bindings_path = Path(args.bindings_file).resolve() if args.bindings_file else default_bindings_path(layout)
    try:
        changed = normalize_subscriber_bindings_file(bindings_path)
    except SubscriberBindingsError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    rel = bindings_path.relative_to(layout.repo_root).as_posix()
    if changed:
        print(f"normalized {rel} (UTF-8, no BOM)")
    else:
        print(f"ok {rel} (already UTF-8, no BOM)")
    return 0


# The apply steps branch on the bindings and the sync mode.
def cmd_apply_subscribers(args: argparse.Namespace) -> int:  # pylint: disable=too-many-locals,too-many-branches
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    layout.ensure_workspace_dirs()
    cfg = try_read_config_for_b_flag(layout)

    bindings_path = Path(args.bindings_file).resolve() if args.bindings_file else default_bindings_path(layout)
    bindings = None
    if bindings_path.is_file():
        try:
            bindings = load_subscriber_bindings(bindings_path)
        except SubscriberBindingsError as exc:
            print(str(exc), file=sys.stderr)
            return 1

    cli_triple = bindings_triple_from_cli(
        getattr(args, "calling_number", None) or None,
        getattr(args, "imsi", None) or None,
        getattr(args, "account_number", None) or None,
    )

    targets: list[Path] = []
    suite_ids = list(args.suite) if getattr(args, "suite", None) else []
    if suite_ids:
        if cfg is None:
            raise SystemExit("suite ids require ddrs-project.json (run discover-suites first)")
        for sid in suite_ids:
            try:
                suite = cfg.suite(sid)
            except ProjectConfigError as exc:
                raise SystemExit(f"apply-subscribers: {exc}") from exc
            targets.append(resolve_workbook_path(layout, suite.workbook_output))
    for spec in list(args.workbook or []):
        targets.append(resolve_workbook_path(layout, spec))
    if getattr(args, "apply_all", False):
        input_dir = layout.workspace_root / "input"
        if not input_dir.is_dir():
            raise SystemExit(f"sandbox input missing: {input_dir}")
        for path in sorted(input_dir.glob("*.xlsx")):
            if path.name not in {t.name for t in targets}:
                targets.append(path.resolve())

    if not targets:
        raise SystemExit("specify --workbook, --suite, and/or --all")

    if getattr(args, "apply_all", False) and bindings is None and not cli_triple.has_any():
        raise SystemExit(f"--all requires bindings file: {bindings_path}")

    clear_results = not getattr(args, "no_clear_results", False)
    dry_run = getattr(args, "dry_run", False)
    cli_override = cli_triple if cli_triple.has_any() else None
    successes, skipped = apply_subscribers_to_paths(
        layout,
        cfg,
        targets,
        bindings,
        cli_override=cli_override,
        clear_results=clear_results,
        dry_run=dry_run,
        emit_json=True,
    )

    if getattr(args, "persist_plan", False) and bindings is not None and successes and not dry_run:
        plan_path = persist_subscribers_to_plan(
            layout,
            bindings,
            workbook_basenames=set(successes),
        )
        print(f"NOTE: persisted subscriber to {plan_path}", file=sys.stderr)

    if not successes:
        return 2
    if skipped:
        print(
            f"NOTE: skipped {len(skipped)} workbook(s): " + ", ".join(skipped),
            file=sys.stderr,
        )
    return 0


def cmd_compose_intl_voice(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    _apply_repo_gate_from_args(layout, args)
    layout.ensure_workspace_dirs()

    rate_plan = Path(args.rate_plan)
    if not rate_plan.is_file():
        raise SystemExit(f"rate plan not found: {rate_plan}")

    params = IntlVoiceParams(
        msisdn=args.msisdn,
        imsi=args.imsi,
        account=args.account,
        scaling_units_divisor=args.scaling_divisor,
    )
    rows = build_intl_voice_rows(rate_plan, params)
    out_name = args.output or "international-voice.xlsx"
    out_path = layout.workspace_input(out_name)

    compose_mode = args.compose_mode
    if compose_mode == "diff" and out_path.is_file():
        plan = plan_rows_from_intl_aoa(rows)
        diff = diff_workbooks(out_path, plan)
        diff_path = layout.workspace_design("diff-reports", f"{out_name}.json")
        diff_path.write_text(json.dumps(diff.to_dict(), indent=2), encoding="utf-8")
        print(json.dumps(diff.to_dict(), indent=2))
        if args.compose_mode == "diff":
            return 0

    if compose_mode == "new_file" and out_path.is_file():
        stem = out_path.stem
        suffix = args.design_tag or "draft"
        out_path = layout.workspace_input(f"{stem}-{suffix}.xlsx")

    fill_workbook_aoa(out_path, rows, use_template=args.use_template, repo_root=layout.repo_root)

    rel = out_path.relative_to(layout.repo_root).as_posix()
    write_handoff(
        layout,
        summary=f"International voice compose ({len(rows) - 1} rows) -> {rel}",
        artifacts=[
            {
                "workspace": rel,
                "relative_under_workspace": out_path.relative_to(layout.workspace_root).as_posix(),
            }
        ],
        validate_cmd=f"python tools/ddrs/ddrs.pyz validate {rel}",
    )
    write_manifest(
        layout,
        {
            "command": "compose-intl-voice",
            "output": rel,
            "design_tag": args.design_tag,
            "row_count": len(rows) - 1,
        },
    )
    print(out_path)
    return 0


def cmd_suite_discover(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    layout.ensure_workspace_dirs()
    events: list[str] | None = None
    if args.event_catalog:
        events = list_event_types(Path(args.event_catalog))
    has_intl = rate_plan_has_intl_groups(Path(args.rate_plan)) if args.rate_plan else True
    drafts = discover_suites(event_type_names=events, has_intl_groups=has_intl)
    out = layout.workspace_design("suites-draft.json")
    out.write_text(json.dumps([d.to_dict() for d in drafts], indent=2), encoding="utf-8")
    md = layout.workspace_design("suites-draft.md")
    lines = ["# Suites draft (heuristic)", ""]
    for d in drafts:
        lines.append(f"- **{d.id}**: {d.title} -> `{d.workbook_output}` ({d.er_profile})")
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out)
    return 0


def cmd_family_propose(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    layout.ensure_workspace_dirs()
    events: list[str] | None = None
    if args.event_catalog:
        events = list_event_types(Path(args.event_catalog))
    canon_bulk = layout.canonical_root / "shared-ddrs" / "bulk"
    try:
        proposals = propose_families(events, canon_bulk)
    except ValueError as exc:
        raise SystemExit(f"family-propose failed: {exc}") from exc
    out = layout.workspace_design("families-proposal.json")
    write_families_proposal_json(out, proposals)
    if args.write_skeletons:
        ws_bulk = layout.workspace_root / "shared-ddrs" / "bulk"
        for p in proposals:
            if p.status == "propose_new":
                write_family_skeleton(ws_bulk, p)
        write_greenfield_handoff(layout.workspace_design(), proposals)
    for p in proposals:
        print(f"{p.folder}\t{p.status}\t{','.join(p.usage_types)}")
    print(out)
    return 0


def cmd_workbook_diff(args: argparse.Namespace) -> int:
    layout = RepoLayout.from_repo(Path(args.repo_root), args.workspace_root, args.canonical_root)
    existing = Path(args.existing)
    rate_plan = Path(args.rate_plan)
    params = IntlVoiceParams()
    try:
        rows = build_intl_voice_rows(rate_plan, params)
    except (ErProfileError, ValueError, FileNotFoundError) as exc:
        raise SystemExit(f"workbook-diff failed: {exc}") from exc
    plan = plan_rows_from_intl_aoa(rows)
    diff = diff_workbooks(existing, plan)
    out = layout.workspace_design("diff-reports", f"{existing.name}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(diff.to_dict(), indent=2), encoding="utf-8")
    print(json.dumps(diff.to_dict(), indent=2))
    return 0


# One add_argument per CLI flag.
def build_parser() -> argparse.ArgumentParser:  # pylint: disable=too-many-statements
    p = argparse.ArgumentParser(prog="ddrs-compose", description="DDRS bulk workbook compose (sandbox)")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo-root", default=".", help="ATP3 test repository root")
    common.add_argument("--workspace-root", default=WORKSPACE_TESTS_DDRS)
    common.add_argument("--canonical-root", default="tests-ddrs")
    common.add_argument("--no-canonical", action="store_true", help="Skip tests-ddrs presence check")
    common.add_argument(
        "--soft-repo-gate",
        action="store_true",
        help="Warn on missing runner/canonical instead of exiting; skip runner validate in handoff",
    )

    config_common = argparse.ArgumentParser(add_help=False)
    config_common.add_argument(
        "--config",
        default="",
        help="Explicit path to ddrs-project.json (project or sandbox draft)",
    )
    config_common.add_argument(
        "--config-source",
        choices=["auto", "project", "sandbox"],
        default="auto",
        help="auto=sandbox draft from discover first, else project file (default)",
    )

    sp = sub.add_parser("check-repo", parents=[common], help="Repo gate")
    sp.set_defaults(func=cmd_check_repo)

    sp = sub.add_parser("ensure-workspace", parents=[common], help="Create sandbox directories")
    sp.set_defaults(func=cmd_ensure_workspace)

    sp = sub.add_parser("list-event-types", help="List event types from catalog xlsx")
    sp.add_argument("catalog", help="EventTypeDefinition_*.xlsx path")
    sp.set_defaults(func=cmd_list_event_types)

    sp = sub.add_parser("list-strategies", help="List registered er_profile strategies")
    sp.set_defaults(func=cmd_list_strategies)

    compose_scope = argparse.ArgumentParser(add_help=False)
    compose_scope.add_argument(
        "--approve-scope",
        action="store_true",
        help="User/QA approved current bulk-rating-filters.md for this compose run",
    )
    compose_scope.add_argument(
        "--i-know-no-filters",
        action="store_true",
        help="Skip scope readiness checks (CI/dev only — agents must not use this)",
    )
    compose_scope.add_argument(
        "--save-compose-policy",
        action="store_true",
        help="After compose, persist --row-selection into bulk-rating-filters.md",
    )
    compose_scope.add_argument(
        "--row-selection",
        choices=["shorten", "full"],
        default=None,
        help="When count exceeds row_confirm_threshold: full=MD sampling as-is; shorten=cap to shorten_cap",
    )
    compose_scope.add_argument(
        "--subscriber-bindings",
        default="",
        help="subscriber-bindings.json path (default: tests-ddrs/design/subscriber-bindings.json)",
    )
    compose_scope.add_argument(
        "--no-sync-subscriber-bindings",
        action="store_true",
        help="Do not seed/merge subscriber-bindings.json from composed xlsx",
    )
    compose_scope.add_argument(
        "--no-apply-subscriber-bindings",
        action="store_true",
        help="Do not patch composed xlsx from subscriber-bindings.json",
    )
    compose_scope.add_argument(
        "--subscriber-bindings-sync-mode",
        choices=["fill-empty", "overwrite"],
        default="fill-empty",
        help=(
            "How sync writes subscriber-bindings.json from composed xlsx: "
            "fill-empty keeps manual values and fills only empty fields; "
            "overwrite mirrors the composed xlsx (except locked entries)"
        ),
    )

    sp = sub.add_parser(
        "discover-suites",
        parents=[common, compose_scope],
        help="Family-first discovery -> sandbox draft ddrs-project.json",
    )
    sp.add_argument("--rate-plan", default="", help="Rate plan workbook for intl voice suites")
    sp.add_argument(
        "--catalog",
        default="",
        help="Explicit QA matrix import (pre-built cases). Not design config; never auto-discovered",
    )
    sp.add_argument("--event-catalog", default="", help="EventTypeDefinition workbook")
    sp.add_argument("--force", action="store_true", help="Overwrite existing sandbox draft")
    sp.add_argument(
        "--compose",
        action="store_true",
        help="After discover, run compose-suites for every composable suite (same as discover+compose pipeline)",
    )
    sp.add_argument(
        "--use-template",
        action="store_true",
        help="With --compose: run ddrs.pyz xlsx-template before fill",
    )
    sp.set_defaults(func=cmd_discover_suites, config_source="auto")

    sp = sub.add_parser(
        "compose-suite",
        parents=[common, config_common, compose_scope],
        help="Compose one suite from ddrs-project.json",
    )
    sp.add_argument("suite_id")
    sp.add_argument("--use-template", action="store_true")
    sp.set_defaults(func=cmd_compose_suite)

    sp = sub.add_parser(
        "compose-suites",
        parents=[common, config_common, compose_scope],
        help="Compose every suite in ddrs-project.json (filter with --only/--exclude)",
    )
    sp.add_argument(
        "--only",
        action="append",
        default=None,
        help="Compose only this suite id (repeatable)",
    )
    sp.add_argument(
        "--exclude",
        action="append",
        default=None,
        help="Skip this suite id (repeatable)",
    )
    sp.add_argument("--use-template", action="store_true")
    sp.add_argument(
        "--strict",
        action="store_true",
        help="Fail with non-zero exit on any suite failure",
    )
    sp.add_argument(
        "--all-discovered",
        action="store_true",
        help="Try every suite in the draft (default: only suites composable with installed strategies)",
    )
    sp.add_argument(
        "--report-only",
        action="store_true",
        help="Print compose banners and compose-report without writing xlsx",
    )
    sp.add_argument("--quiet", action="store_true", help="Suppress per-suite compose banners")
    sp.set_defaults(func=cmd_compose_suites)

    sp = sub.add_parser(
        "filters-validate",
        parents=[common],
        help="Validate bulk-rating-filters.md readiness (exit 2 if blocking issues)",
    )
    sp.add_argument(
        "--rate-plan",
        default="",
        help="Optional rate plan — validates executable per-suite sampling against discover",
    )
    sp.add_argument("--event-catalog", default="")
    sp.set_defaults(func=cmd_filters_validate)

    sp = sub.add_parser(
        "persist-compose-policy",
        parents=[common],
        help="Save row_selection policy into bulk-rating-filters.md after user confirmation",
    )
    sp.add_argument(
        "--row-selection",
        choices=["shorten", "full"],
        required=True,
    )
    sp.add_argument("--suite", action="append", default=None, help="Per-suite override (repeatable)")
    sp.set_defaults(func=cmd_persist_compose_policy)

    sp = sub.add_parser(
        "show-qa-intent",
        parents=[common],
        help="Print QA intent blocks and compile fingerprints",
    )
    sp.set_defaults(func=cmd_show_qa_intent)

    sp = sub.add_parser(
        "apply-compiled",
        parents=[common],
        help="Merge agent-compiled keys into Per suite overrides (JSON map or --suite)",
    )
    sp.add_argument("--suite", default="", help="Single suite id; JSON object is the patch")
    sp.add_argument(
        "--json-file",
        default="",
        help="JSON file (map suite->entries or single patch with --suite)",
    )
    sp.set_defaults(func=cmd_apply_compiled)

    sp = sub.add_parser(
        "stamp-compiled-metadata",
        parents=[common],
        help="Write intent SHA fingerprints after agent updated compiled sections",
    )
    sp.set_defaults(func=cmd_stamp_compiled_metadata)

    sp = sub.add_parser(
        "preview-er-sample",
        parents=[common, config_common],
        help="Build 1-N sample rows and print EVENT COST ER for a suite",
    )
    sp.add_argument("--suite", required=True)
    sp.add_argument("--limit", type=int, default=3)
    sp.set_defaults(func=cmd_preview_er_sample)

    sp = sub.add_parser(
        "init-filters",
        parents=[common],
        help="Create bulk-rating-filters.md from template",
    )
    sp.add_argument("--rate-plan", default="", help="Rate plan for scope-inventory.md")
    sp.add_argument("--event-catalog", default="")
    sp.add_argument("--template", default="", help="Override template path")
    sp.add_argument(
        "--seed",
        default="",
        help="Package seed: regression | example | default",
    )
    sp.add_argument("--force", action="store_true", help="Overwrite existing filters file")
    sp.set_defaults(func=cmd_init_filters)

    sp = sub.add_parser("scope-preview", parents=[common], help="Preview scope for suites (chat + JSON)")
    sp.add_argument("--rate-plan", required=True)
    sp.add_argument("--event-catalog", default="")
    sp.add_argument("--suite", default="", help="Single suite id")
    sp.add_argument("--json", action="store_true", help="Emit JSON only")
    sp.add_argument(
        "--qa-checklist",
        action="store_true",
        help="Emit QA checklist markdown for chat review before --approve-scope",
    )
    sp.set_defaults(func=cmd_scope_preview)

    sp = sub.add_parser(
        "apply-subscribers",
        parents=[common],
        help="Patch CALLING NUMBER / IMSI / ACCOUNT NUMBER (and B when needed) in sandbox input xlsx",
    )
    sp.add_argument(
        "--bindings-file",
        default="",
        help="subscriber-bindings.json (default: sandbox design/subscriber-bindings.json)",
    )
    sp.add_argument(
        "--all",
        dest="apply_all",
        action="store_true",
        help="All *.xlsx in sandbox input/",
    )
    sp.add_argument(
        "--workbook",
        action="append",
        default=None,
        help="Workbook path or basename (repeatable)",
    )
    sp.add_argument(
        "--suite",
        action="append",
        default=None,
        help="Suite id from ddrs-project.json (repeatable)",
    )
    sp.add_argument("--calling-number", default="", help="CLI override for a single --workbook")
    sp.add_argument("--imsi", default="")
    sp.add_argument("--account-number", default="")
    sp.add_argument("--dry-run", action="store_true", help="Report only; do not write xlsx")
    sp.add_argument(
        "--persist-plan",
        action="store_true",
        help="Update sandbox ddrs-project.json subscriber blocks for patched workbooks",
    )
    sp.add_argument(
        "--no-clear-results",
        action="store_true",
        help="Do not clear STATUS / AR / TC STATUS columns in the sheet",
    )
    sp.set_defaults(func=cmd_apply_subscribers)

    sp = sub.add_parser(
        "normalize-subscriber-bindings",
        parents=[common],
        help="Rewrite subscriber-bindings.json as UTF-8 without BOM (fixes PowerShell utf8 saves)",
    )
    sp.add_argument(
        "--bindings-file",
        default="",
        help="subscriber-bindings.json (default: sandbox design/subscriber-bindings.json)",
    )
    sp.set_defaults(func=cmd_normalize_subscriber_bindings)

    sp = sub.add_parser(
        "compose-intl-voice",
        parents=[common],
        help="Build international-voice workbook only",
    )
    sp.add_argument("rate_plan", help="Rate_plan_Configuration xlsx")
    sp.add_argument("--output", default="international-voice.xlsx")
    sp.add_argument("--msisdn", default=DEFAULT_SUBSCRIBER_MSISDN)
    sp.add_argument("--imsi", default=DEFAULT_SUBSCRIBER_IMSI)
    sp.add_argument("--account", default=DEFAULT_SUBSCRIBER_ACCOUNT)
    sp.add_argument("--scaling-divisor", type=int, default=30)
    sp.add_argument(
        "--use-template",
        action="store_true",
        help="Run ddrs.pyz xlsx-template before fill",
    )
    sp.add_argument(
        "--compose-mode",
        choices=["full_replace", "new_file", "diff"],
        default="full_replace",
    )
    sp.add_argument("--design-tag", default="")
    sp.set_defaults(func=cmd_compose_intl_voice)

    sp = sub.add_parser(
        "suite-discover",
        parents=[common],
        help="(heuristic) propose suites from event-type names",
    )
    sp.add_argument("--rate-plan", help="Optional rate plan for heuristics")
    sp.add_argument("--event-catalog", help="EventTypeDefinition xlsx")
    sp.set_defaults(func=cmd_suite_discover)

    sp = sub.add_parser("family-propose", parents=[common])
    sp.add_argument("--event-catalog", help="EventTypeDefinition xlsx")
    sp.add_argument("--write-skeletons", action="store_true")
    sp.set_defaults(func=cmd_family_propose)

    sp = sub.add_parser("workbook-diff", parents=[common])
    sp.add_argument("existing", help="Existing input xlsx")
    sp.add_argument("rate_plan", help="Rate plan xlsx for new plan")
    sp.set_defaults(func=cmd_workbook_diff)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
