"""Design-first discovery → sandbox draft `ddrs-project.json`.

With `--rate-plan`:

1. Scan rate plan (`Eventclass`, `RatingElement`, `Costcode`) for event classes and
   rate plan names.
2. Propose suites (with `design_filter`, families, usage types) from that design.
3. Write sandbox `shared-ddrs/bulk/<suite>/family.json` blueprints (`family_status: derived`).
4. Fill `er_profiles` — composable where a rate-plan strategy exists.
5. After discover (CLI): merge canonical Seagull assets + empty `values` from brownfield canonical.

Canonical `tests-ddrs/shared-ddrs` is **not** the suite discovery source. Design `usage_types`
stay in sandbox `family.json`; OCS constants in `values` are merged from canonical when empty.

Without `--rate-plan`, discovery does not run (pass rate plan for the design pipeline).

**QA catalog import (opt-in):** `--catalog` overlays `qa-catalog-section` on matching
suites; it is **not** design generation and is never auto-discovered.

Only touch the sandbox draft `ddrs-bulk-usage/tests-ddrs/design/ddrs-project.json`.
Never rewrite `tests-ddrs/ddrs-project.json` or canonical `family.json`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ddrs_compose.bulk_rating_filters import FILTERS_FILENAME, load_filters_if_present
from ddrs_compose.compose_readiness import (
    compose_tooling_metadata,
    sync_composable_flags,
)
from ddrs_compose.defaults import (
    DEFAULT_SOURCE_COUNTRY,
    DEFAULT_SUBSCRIBER_ACCOUNT,
    DEFAULT_SUBSCRIBER_ACCOUNT_ALT_A,
    DEFAULT_SUBSCRIBER_IMSI,
    DEFAULT_SUBSCRIBER_IMSI_ALT_A,
    DEFAULT_SUBSCRIBER_MSISDN,
    DEFAULT_SUBSCRIBER_MSISDN_ALT_A,
    DEFAULT_SUBSCRIBER_MSISDN_ALT_B,
)
from ddrs_compose.event_type_catalog import list_event_types
from ddrs_compose.family_blueprint import write_suite_family_blueprints
from ddrs_compose.family_workbooks import CanonicalFamily, list_canonical_families
from ddrs_compose.paths import RepoLayout
from ddrs_compose.project_config import (
    PROJECT_CONFIG_NAME,
    project_config_path,
    write_sandbox_draft,
)
from ddrs_compose.rate_plan_discover import (
    DesignSuiteProposal,
    proposals_to_draft_payload,
    propose_suites_from_design,
)
from ddrs_compose.scope_apply import apply_scope_to_payload
from ddrs_compose.scope_inventory import build_scope_previews, write_scope_inventory_md


def _default_subscriber() -> dict[str, str]:
    return {
        "msisdn": DEFAULT_SUBSCRIBER_MSISDN,
        "imsi": DEFAULT_SUBSCRIBER_IMSI,
        "account": DEFAULT_SUBSCRIBER_ACCOUNT,
    }


@dataclass
class DiscoveryReport:
    draft_path: Path
    suites: list[dict[str, Any]]
    pending_profile_suites: list[str] = field(default_factory=list)
    composable_suites: list[str] = field(default_factory=list)
    event_types: list[str] = field(default_factory=list)
    existing_project_config: Path | None = None
    notes: list[str] = field(default_factory=list)
    suite_scope: dict[str, str] = field(default_factory=dict)
    suite_estimated_rows: dict[str, int | None] = field(default_factory=dict)
    filters_path: Path | None = None

    def to_markdown(self) -> str:
        lines = [
            "# Suites draft",
            "",
            f"Draft: `{self.draft_path.as_posix()}`",
        ]
        if self.existing_project_config:
            lines.append(
                f"Existing project config preserved: `{self.existing_project_config.as_posix()}`"
            )
        lines.append("")
        if self.event_types:
            lines.extend(("", "## Event types (design)", ""))
            for name in self.event_types:
                lines.append(f"- {name}")
        if self.filters_path:
            lines.append(f"Filters: `{self.filters_path.as_posix()}`")
        lines.extend(
            (
                "",
                "| Suite | Family | Usage types | ER profile | Scope | Est. rows | Compose | Workbook |",
                "|-------|--------|-------------|------------|-------|-----------|---------|----------|",
            )
        )
        composable = set(self.composable_suites)
        for s in self.suites:
            sid = s["id"]
            flag = "yes" if sid in composable else "pending"
            scope = self.suite_scope.get(sid) or s.get("bulk", {}).get(
                "bulk_scope", "in_bulk"
            )
            est = self.suite_estimated_rows.get(sid)
            est_s = str(est) if est is not None else "n/a"
            lines.append(
                "| {id} | {family} | {uts} | {er} | {scope} | {est} | {flag} | `{wb}` |".format(
                    id=sid,
                    family=s.get("bulk", {}).get("family_folder", "-"),
                    uts=", ".join(s.get("bulk", {}).get("usage_types", []) or []),
                    er=s["er_profile"],
                    scope=scope,
                    est=est_s,
                    flag=flag,
                    wb=s["workbook"]["output"],
                )
            )
        if self.composable_suites:
            lines.extend(("", "## Ready to compose (rate-plan recipe)", ""))
            for sid in self.composable_suites:
                lines.append(f"- `{sid}`")
        if self.pending_profile_suites:
            lines.extend(("", "## Suites discovered; compose recipe pending", ""))
            for sid in self.pending_profile_suites:
                lines.append(f"- `{sid}`")
        if self.notes:
            lines.extend(("", "## Notes", ""))
            for n in self.notes:
                lines.append(f"- {n}")
        return "\n".join(lines) + "\n"


# Proposal templates keyed by family folder name. These are **hints** used to
# pre-populate the draft config. The agent must still ask the user to confirm
# before compose. Keys are kept generic — new families simply fall through to
# `er_profile: "TBD"`.
@dataclass(frozen=True)
class _ProfileTemplate:
    workbook_name: str
    er_profile_name: str
    er_profile_body: dict[str, Any]


_INTL_VOICE_TEMPLATE = _ProfileTemplate(
    workbook_name="international-voice.xlsx",
    er_profile_name="international_voice",
    er_profile_body={
        "type": "rate-plan-intl-voice-pulse-v1",
        "rate_plan_workbook": "$design_sources.rate_plan_workbook",
        "source_country": DEFAULT_SOURCE_COUNTRY,
        "event_class": "MO Usage",
        "rate_plan": "Voice Charges",
        "costing_rule_match": "Voice International - Pulse",
        "scaling_units_divisor": 30,
        "usage_type": "International Voice",
        "subscriber": _default_subscriber(),
        "groups": [],
    },
)


def _qa_catalog_template(**overrides: Any) -> _ProfileTemplate:
    body = {
        "type": "qa-catalog-section",
        "catalog_workbook": "$design_sources.qa_catalog_workbook",
        "sheet": overrides["sheet"],
        "section_header": overrides["section"],
        "section_end": overrides.get("section_end") or {"mode": "empty_rest"},
        "columns": overrides["columns"],
        "usage_type": overrides["usage_type"],
        "subscriber": overrides.get("subscriber") or _default_subscriber(),
    }
    for key in ("direction", "b_override", "extra_columns"):
        if key in overrides:
            body[key] = overrides[key]
    return _ProfileTemplate(
        workbook_name=overrides["workbook_name"],
        er_profile_name=overrides["profile_name"],
        er_profile_body=body,
    )


# Applied whenever rate plan is the design source (no hand-written QA catalog).
_DESIGN_TEMPLATES: dict[str, _ProfileTemplate] = {
    "voice-international": _INTL_VOICE_TEMPLATE,
}

# Only when the user passes `--catalog` (explicit QA matrix import, not design).
_QA_IMPORT_TEMPLATES: dict[str, _ProfileTemplate] = {
    "voice-roaming": _qa_catalog_template(
        workbook_name="roaming-voice.xlsx",
        profile_name="roaming_voice",
        sheet="Roaming Voice",
        section="Home Region",
        section_end={"mode": "section_header", "section_header": "Roaming Group"},
        columns={
            "tc_id": 1,
            "event_type": 3,
            "direction": 4,
            "a": 6,
            "duration": 10,
            "price": 15,
        },
        usage_type="Roaming Voice",
        b_override=DEFAULT_SUBSCRIBER_MSISDN_ALT_B,
        subscriber={
            "msisdn": DEFAULT_SUBSCRIBER_MSISDN_ALT_A,
            "imsi": DEFAULT_SUBSCRIBER_IMSI_ALT_A,
            "account": DEFAULT_SUBSCRIBER_ACCOUNT_ALT_A,
        },
        extra_columns=[{"name": "VLR", "source": "tadig_vlr", "catalog_col": 8}],
    ),
    "voice-domestic": _qa_catalog_template(
        workbook_name="fre-numbers-voice.xlsx",
        profile_name="fre_numbers_voice",
        sheet="National Rates",
        section="Fre Numbers Voice",
        section_end={"mode": "next_fre_numbers"},
        columns={
            "tc_id": 1,
            "event_type": 3,
            "direction": 4,
            "rg": 5,
            "a": 6,
            "b": 7,
            "duration": 9,
            "price": 11,
        },
        usage_type="Voice",
        subscriber=_default_subscriber(),
    ),
    "data": _qa_catalog_template(
        workbook_name="data-usage.xlsx",
        profile_name="data_national",
        sheet="National Rates",
        section="Data",
        columns={
            "tc_id": 1,
            "event_type": 3,
            "rg": 5,
            "a": 6,
            "duration": 9,
            "price": 11,
        },
        usage_type="Data",
        direction="",
    ),
    "sms": _qa_catalog_template(
        workbook_name="sms-usages.xlsx",
        profile_name="sms_national",
        sheet="National Rates",
        section="Fre Numbers SMS",
        section_end={"mode": "col_b_not_tc_prefix"},
        columns={
            "tc_id": 1,
            "event_type": 3,
            "rg": 5,
            "a": 6,
            "b": 7,
            "duration": 9,
            "price": 11,
        },
        usage_type="SMS",
        direction="MO",
    ),
}

_KNOWN_WORKBOOK_NAMES: dict[str, str] = {
    "voice-international": "international-voice.xlsx",
    "voice-roaming": "roaming-voice.xlsx",
    "voice-domestic": "fre-numbers-voice.xlsx",
    "data": "data-usage.xlsx",
    "sms": "sms-usages.xlsx",
}


def _proposal_template(
    family_folder: str,
    variant_name: str,
    *,
    allow_qa_import: bool,
) -> _ProfileTemplate | None:
    if variant_name != family_folder:
        return None
    if family_folder in _DESIGN_TEMPLATES:
        return _DESIGN_TEMPLATES[family_folder]
    if allow_qa_import and family_folder in _QA_IMPORT_TEMPLATES:
        return _QA_IMPORT_TEMPLATES[family_folder]
    return None


def _suite_id_for(family: CanonicalFamily, variant_name: str) -> str:
    if len(family.variants) == 1 and variant_name == family.folder:
        return family.folder
    return f"{family.folder}--{variant_name}"


def _default_workbook(family_folder: str, variant_name: str) -> str:
    if variant_name == family_folder and family_folder in _KNOWN_WORKBOOK_NAMES:
        return _KNOWN_WORKBOOK_NAMES[family_folder]
    base = variant_name or family_folder
    return f"{base}.xlsx"


def _workbook_output_rel(layout: RepoLayout, filename: str) -> str:
    rel = layout.workspace_input(filename).relative_to(layout.repo_root)
    return rel.as_posix()


def _overlay_qa_import_profiles(
    suites: list[dict[str, Any]],
    er_profiles: dict[str, dict[str, Any]],
    *,
    allow_qa_import: bool,
) -> list[str]:
    """Replace design-pending profiles with qa-catalog-section when user passed --catalog."""
    notes: list[str] = []
    if not allow_qa_import:
        return notes
    by_family: dict[str, dict[str, Any]] = {}
    for s in suites:
        fam = s.get("bulk", {}).get("family_folder")
        if isinstance(fam, str):
            by_family[fam] = s
    for family_folder, template in _QA_IMPORT_TEMPLATES.items():
        suite = by_family.get(family_folder)
        if suite is None:
            continue
        body = dict(template.er_profile_body)
        sync_composable_flags(body)
        er_profiles[template.er_profile_name] = body
        suite["er_profile"] = template.er_profile_name
        notes.append(
            f"{suite['id']}: QA catalog import profile {template.er_profile_name!r} "
            f"(--catalog opt-in, not design generation)"
        )
    return notes


def _build_draft_from_design(
    layout: RepoLayout,
    *,
    rate_plan: Path,
    design_sources: dict[str, Any],
    event_catalog: Path | None,
    allow_qa_import: bool,
    write_families_force: bool = False,
) -> tuple[
    list[dict[str, Any]],
    dict[str, dict[str, Any]],
    list[str],
    list[str],
    list[str],
    list[str],
    list[DesignSuiteProposal],
]:
    catalog_events: list[str] | None = None
    if event_catalog:
        catalog_events = list_event_types(event_catalog)
    proposals, _summary, event_labels = propose_suites_from_design(
        rate_plan, catalog_event_types=catalog_events
    )
    workspace_bulk = layout.workspace_root / "shared-ddrs" / "bulk"
    write_suite_family_blueprints(workspace_bulk, proposals, force=write_families_force)
    suites, er_profiles, composable, pending, notes = proposals_to_draft_payload(
        layout,
        proposals,
        design_sources=design_sources,
        event_labels=event_labels,
        summary=_summary,
    )
    notes.extend(
        _overlay_qa_import_profiles(
            suites, er_profiles, allow_qa_import=allow_qa_import
        )
    )
    for body in er_profiles.values():
        sync_composable_flags(body)
    composable = [
        s["id"]
        for s in suites
        if er_profiles.get(s["er_profile"], {}).get("composable") is True
    ]
    pending = [s["id"] for s in suites if s["id"] not in composable]
    notes.append(
        f"Wrote {len(proposals)} sandbox family.json under "
        f"`{(workspace_bulk.relative_to(layout.repo_root)).as_posix()}/`"
    )
    return suites, er_profiles, composable, pending, notes, event_labels, proposals


def _build_draft_family_first(
    layout: RepoLayout,
    *,
    allow_qa_import: bool,
) -> tuple[
    list[dict[str, Any]], dict[str, dict[str, Any]], list[str], list[str], list[str]
]:
    families = list_canonical_families(layout)
    suites: list[dict[str, Any]] = []
    er_profiles: dict[str, dict[str, Any]] = {}
    pending: list[str] = []
    notes: list[str] = [
        (
            "No --rate-plan: seeded from canonical family.json only. Pass Rate_plan_Configuration_*.xlsx "
            "for design-first suite discovery."
        )
    ]
    composable: list[str] = []

    for family in families:
        variants = family.variants or {family.folder: {"usage_types": []}}
        for variant_name, variant_body in variants.items():
            usage_types = list(variant_body.get("usage_types") or [])
            suite_id = _suite_id_for(family, variant_name)
            template = _proposal_template(
                family.folder, variant_name, allow_qa_import=allow_qa_import
            )
            workbook_name = (
                template.workbook_name
                if template is not None
                else _default_workbook(family.folder, variant_name)
            )
            if template is not None:
                profile_name = template.er_profile_name
                body = dict(template.er_profile_body)
                if (
                    body.get("type") == "rate-plan-intl-voice-pulse-v1"
                    or body.get("type") == "qa-catalog-section"
                ):
                    body["composable"] = True
                er_profiles.setdefault(profile_name, body)
                if body.get("composable"):
                    composable.append(suite_id)
                if (
                    usage_types
                    and template.er_profile_body.get("usage_type") not in usage_types
                ):
                    notes.append(
                        f"{suite_id}: family.json usage_types {usage_types} do not match template default "
                        f"{template.er_profile_body.get('usage_type')!r} — review before compose"
                    )
            else:
                profile_name = "TBD"
                pending.append(suite_id)
                if family.folder in _QA_IMPORT_TEMPLATES and not allow_qa_import:
                    notes.append(
                        f"{suite_id}: no rate-plan compose recipe yet for {family.folder!r} — stays TBD. "
                        "Do not use legacy Rating catalog as design; add er_profile from rate plan or pass "
                        "`--catalog` only for explicit QA matrix import"
                    )
                else:
                    notes.append(
                        f"{suite_id}: no design proposal for family {family.folder!r} / variant "
                        f"{variant_name!r}; add er_profiles + er_profile before compose"
                    )

            suites.append(
                {
                    "id": suite_id,
                    "row_identity": "tc_id",
                    "bulk": {
                        "kind": family.kind,
                        "mt": family.mt,
                        "usage_types": usage_types,
                        "family_folder": family.folder,
                        "variant": variant_name,
                        "family_status": "existing",
                    },
                    "er_profile": profile_name,
                    "workbook": {
                        "output": _workbook_output_rel(layout, workbook_name),
                        "on_update_default": "full_replace",
                    },
                }
            )

    return suites, er_profiles, composable, pending, notes


def build_draft(
    layout: RepoLayout,
    *,
    rate_plan: Path | None = None,
    qa_catalog: Path | None = None,
    event_catalog: Path | None = None,
    existing_project_config: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], DiscoveryReport]:
    design_sources: dict[str, Any] = {}
    if rate_plan:
        design_sources["rate_plan_workbook"] = _rel_or_abs(layout, rate_plan)
    if qa_catalog is not None:
        design_sources["qa_catalog_workbook"] = _rel_or_abs(layout, qa_catalog)
    allow_qa_import = "qa_catalog_workbook" in design_sources
    if event_catalog:
        design_sources["event_type_definition"] = _rel_or_abs(layout, event_catalog)

    event_labels: list[str] = []
    if rate_plan:
        if not rate_plan.is_file():
            raise FileNotFoundError(rate_plan)
        (
            suites,
            er_profiles,
            composable,
            pending,
            notes,
            event_labels,
            _proposals,
        ) = _build_draft_from_design(
            layout,
            rate_plan=rate_plan,
            design_sources=design_sources,
            event_catalog=event_catalog,
            allow_qa_import=allow_qa_import,
            write_families_force=True,
        )
    else:
        suites, er_profiles, composable, pending, notes = _build_draft_family_first(
            layout, allow_qa_import=allow_qa_import
        )

    # Seed design_sources defaults if user did not pass them in but a project
    # config already has them.
    if existing_project_config:
        inherited = existing_project_config.get("design_sources") or {}
        for key in ("rate_plan_workbook", "design_tag", "event_type_definition"):
            if key in inherited and key not in design_sources:
                design_sources[key] = inherited[key]
        # qa_catalog_workbook is never inherited — only explicit --catalog on this run

    payload: dict[str, Any] = {
        "version": 1,
        "workspace_root": layout.workspace_root.relative_to(
            layout.repo_root
        ).as_posix(),
        "canonical_root": layout.canonical_root.relative_to(
            layout.repo_root
        ).as_posix(),
        "design_sources": design_sources,
        "compose_tooling": compose_tooling_metadata(),
        "suites": suites,
        "er_profiles": er_profiles,
    }
    if existing_project_config:
        existing_workbook = existing_project_config.get("workbook")
        if existing_workbook:
            payload["workbook"] = existing_workbook

    filters_path = layout.workspace_design(FILTERS_FILENAME)
    filters = load_filters_if_present(filters_path)
    suite_scope: dict[str, str] = {}
    suite_estimated_rows: dict[str, int | None] = {}
    if rate_plan and filters:
        payload, _scope_applied, previews = apply_scope_to_payload(
            payload,
            filters,
            rate_plan=rate_plan,
            layout_repo_root=layout.repo_root,
            event_catalog=event_catalog,
        )
        suites = payload["suites"]
        er_profiles = payload["er_profiles"]
        composable = [
            s["id"]
            for s in suites
            if (s.get("bulk") or {}).get("bulk_scope") != "out_of_bulk"
            and er_profiles.get(s["er_profile"], {}).get("composable") is True
        ]
        for pr in previews:
            suite_scope[pr.suite_id] = pr.scope_status
            suite_estimated_rows[pr.suite_id] = pr.estimated_rows
        notes.append(
            f"Applied scope from `{filters_path.relative_to(layout.repo_root).as_posix()}`"
        )
    elif rate_plan:
        from ddrs_compose.bulk_rating_filters import BulkRatingFilters

        previews = build_scope_previews(
            layout,
            rate_plan=rate_plan,
            event_catalog=event_catalog,
            filters=None,
        )
        for pr in previews:
            suite_scope[pr.suite_id] = "included"
            suite_estimated_rows[pr.suite_id] = pr.estimated_rows
        for w in BulkRatingFilters().warnings_if_missing():
            notes.append(w)
    else:
        for s in suites:
            suite_scope[s["id"]] = "n/a"

    if rate_plan:
        previews = build_scope_previews(
            layout,
            rate_plan=rate_plan,
            event_catalog=event_catalog,
            filters=filters,
        )
        write_scope_inventory_md(
            layout,
            rate_plan=rate_plan,
            event_catalog=event_catalog,
            filters=filters,
            previews=previews,
        )

    draft_path = layout.workspace_design(PROJECT_CONFIG_NAME)
    report = DiscoveryReport(
        draft_path=draft_path,
        suites=suites,
        pending_profile_suites=pending,
        composable_suites=composable,
        event_types=event_labels,
        existing_project_config=(
            project_config_path(layout)
            if project_config_path(layout).is_file()
            else None
        ),
        notes=notes,
        suite_scope=suite_scope,
        suite_estimated_rows=suite_estimated_rows,
        filters_path=filters_path if filters else None,
    )
    return payload, report


def discover_to_sandbox(
    layout: RepoLayout,
    *,
    rate_plan: Path | None = None,
    qa_catalog: Path | None = None,
    event_catalog: Path | None = None,
    force: bool = False,
) -> DiscoveryReport:
    if not rate_plan:
        raise ValueError(
            "discover-suites requires --rate-plan (design → event types → suites → family blueprints)"
        )
    layout.ensure_workspace_dirs()
    existing: dict[str, Any] | None = None
    project_path = project_config_path(layout)
    if project_path.is_file():
        try:
            existing = json.loads(project_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = None
    payload, report = build_draft(
        layout,
        rate_plan=rate_plan,
        qa_catalog=qa_catalog,
        event_catalog=event_catalog,
        existing_project_config=existing,
    )
    draft_path = write_sandbox_draft(layout, payload, force=force)
    report.draft_path = draft_path
    md = layout.workspace_design("suites-draft.md")
    md.write_text(report.to_markdown(), encoding="utf-8")
    return report


def _rel_or_abs(layout: RepoLayout, path: Path) -> str:
    try:
        rel = Path(path).resolve().relative_to(layout.repo_root)
        return rel.as_posix()
    except ValueError:
        return Path(path).resolve().as_posix()
