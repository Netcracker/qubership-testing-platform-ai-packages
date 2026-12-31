# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Load, validate, and resolve `ddrs-project.json` (project or sandbox draft).

The config is the **compiled compose plan** (written by `discover-suites` into the
sandbox). It is not a prerequisite user input — only the design rate plan is (see
package SKILL). Nothing is generated without a matching `suites[]` entry. Resolution rules:

- `$design_sources.<key>` placeholders inside `er_profiles[*]` are expanded from
  the top-level `design_sources` block.
- `workbook.output` must point **inside** the sandbox workspace (default
  `ddrs-bulk-usage/tests-ddrs/`). Writing to `tests-ddrs/` is rejected.
- Every `suite.er_profile` must either be a key in `er_profiles{}` **or** a
  registered strategy name (resolved later by `er_profiles.registry`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ddrs_compose.paths import RepoLayout

PROJECT_CONFIG_NAME = "ddrs-project.json"


class ProjectConfigError(ValueError):
    """Raised when the project config is invalid or unsafe to use."""


# One attribute per column of the draft suite table.
@dataclass
class SuiteEntry:  # pylint: disable=too-many-instance-attributes
    id: str
    workbook_output: str
    er_profile: str
    design_filter: dict[str, Any] = field(default_factory=dict)
    row_identity: str = "tc_id"
    bulk: dict[str, Any] = field(default_factory=dict)
    on_update_default: str = "full_replace"
    raw: dict[str, Any] = field(default_factory=dict)


# One attribute per parsed field of ddrs-project.json.
@dataclass
class ProjectConfig:  # pylint: disable=too-many-instance-attributes
    source_path: Path
    source_kind: str  # "project" | "sandbox-draft"
    version: int
    design_sources: dict[str, Any]
    suites: list[SuiteEntry]
    er_profiles: dict[str, dict[str, Any]]
    workbook: dict[str, Any]
    local_run: dict[str, Any]
    raw: dict[str, Any]

    def suite(self, suite_id: str) -> SuiteEntry:
        for s in self.suites:
            if s.id == suite_id:
                return s
        raise ProjectConfigError(f"suite not found: {suite_id!r}")

    def resolve_profile(self, suite: SuiteEntry) -> dict[str, Any]:
        ref = suite.er_profile
        if ref in self.er_profiles:
            return _resolve_refs(self.er_profiles[ref], self.design_sources)
        # bare strategy name — no params block, strategy will use its defaults
        return {"type": ref}


def project_config_path(layout: RepoLayout) -> Path:
    return layout.canonical_root / PROJECT_CONFIG_NAME


def sandbox_config_path(layout: RepoLayout) -> Path:
    return layout.workspace_design(PROJECT_CONFIG_NAME)


def read_config(layout: RepoLayout, *, prefer: str = "auto") -> ProjectConfig:
    """Load the project config.

    `prefer` controls which source wins when both exist:
    - "auto"   — sandbox draft from discover if present, else project file (default for agent compose).
    - "project"— require `tests-ddrs/ddrs-project.json`.
    - "sandbox"— require sandbox draft from `discover-suites`.
    """
    project_path = project_config_path(layout)
    sandbox_path = sandbox_config_path(layout)

    if prefer == "project":
        if not project_path.is_file():
            raise ProjectConfigError(f"project config missing: {project_path}")
        return _load(project_path, "project", layout)
    if prefer == "sandbox":
        if not sandbox_path.is_file():
            raise ProjectConfigError(f"sandbox draft missing: {sandbox_path}")
        return _load(sandbox_path, "sandbox-draft", layout)

    if sandbox_path.is_file():
        return _load(sandbox_path, "sandbox-draft", layout)
    if project_path.is_file():
        return _load(project_path, "project", layout)
    raise ProjectConfigError(
        "no compose plan found. User input is the design workbook only — run "
        f"`discover-suites --rate-plan <Rate_plan_Configuration_*.xlsx>` first; "
        f"that writes the sandbox plan to {sandbox_path}"
    )


def _load(path: Path, kind: str, layout: RepoLayout) -> ProjectConfig:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProjectConfigError(f"{path}: invalid JSON: {exc}") from exc
    return parse_config(raw, source_path=path, source_kind=kind, layout=layout)


# One pass over the config keys.
def parse_config(  # pylint: disable=too-many-locals
    raw: dict[str, Any],
    *,
    source_path: Path,
    source_kind: str,
    layout: RepoLayout,
) -> ProjectConfig:
    if not isinstance(raw, dict):
        raise ProjectConfigError(f"{source_path}: top-level JSON must be an object")
    version = raw.get("version")
    if not isinstance(version, int) or version < 1:
        raise ProjectConfigError(f"{source_path}: `version` must be a positive integer")

    design_sources = raw.get("design_sources") or {}
    er_profiles = raw.get("er_profiles") or {}
    if not isinstance(er_profiles, dict):
        raise ProjectConfigError(f"{source_path}: `er_profiles` must be an object")

    suites_raw = raw.get("suites") or []
    if not isinstance(suites_raw, list):
        raise ProjectConfigError(f"{source_path}: `suites` must be an array")

    seen_ids: set[str] = set()
    seen_outputs: set[str] = set()
    suites: list[SuiteEntry] = []
    for i, s in enumerate(suites_raw):
        if not isinstance(s, dict):
            raise ProjectConfigError(f"{source_path}: suites[{i}] must be an object")
        sid = s.get("id")
        if not isinstance(sid, str) or not sid:
            raise ProjectConfigError(f"{source_path}: suites[{i}].id is required")
        if sid in seen_ids:
            raise ProjectConfigError(f"{source_path}: duplicate suite id: {sid}")
        seen_ids.add(sid)

        wb = s.get("workbook") or {}
        output = wb.get("output")
        if not isinstance(output, str) or not output:
            raise ProjectConfigError(f"{source_path}: suites[{i}].workbook.output is required")
        _check_sandbox_output(output, layout, source_path)
        if output in seen_outputs:
            raise ProjectConfigError(f"{source_path}: duplicate workbook.output across suites: {output}")
        seen_outputs.add(output)

        er_profile = s.get("er_profile")
        if not isinstance(er_profile, str) or not er_profile:
            raise ProjectConfigError(f"{source_path}: suites[{i}].er_profile is required")

        suites.append(
            SuiteEntry(
                id=sid,
                workbook_output=output,
                er_profile=er_profile,
                design_filter=s.get("design_filter") or {},
                row_identity=s.get("row_identity") or "tc_id",
                bulk=s.get("bulk") or {},
                on_update_default=wb.get("on_update_default") or "full_replace",
                raw=s,
            )
        )

    return ProjectConfig(
        source_path=source_path,
        source_kind=source_kind,
        version=version,
        design_sources=design_sources,
        suites=suites,
        er_profiles=er_profiles,
        workbook=raw.get("workbook") or {},
        local_run=raw.get("local_run") or {},
        raw=raw,
    )


def write_sandbox_draft(
    layout: RepoLayout,
    payload: dict[str, Any],
    *,
    force: bool = False,
) -> Path:
    """Write the sandbox draft config. Refuse to overwrite an existing draft."""
    path = sandbox_config_path(layout)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and not force:
        raise ProjectConfigError(f"sandbox draft already exists: {path}. Re-run with --force to replace it.")
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def _check_sandbox_output(output: str, layout: RepoLayout, source_path: Path) -> None:
    norm = output.replace("\\", "/")
    abs_target = (layout.repo_root / norm).resolve()
    workspace = layout.workspace_root.resolve()
    try:
        abs_target.relative_to(workspace)
    except ValueError as exc:
        raise ProjectConfigError(
            f"{source_path}: workbook.output must live under "
            f"{layout.workspace_root.relative_to(layout.repo_root).as_posix()}/ "
            f"(got {output}). Promote step copies into {layout.canonical_root.name}/."
        ) from exc


def _resolve_refs(value: Any, design_sources: dict[str, Any]) -> Any:
    if isinstance(value, str) and value.startswith("$design_sources."):
        key = value.split(".", 1)[1]
        if key not in design_sources:
            raise ProjectConfigError(f"unknown $design_sources ref: {value}")
        return design_sources[key]
    if isinstance(value, dict):
        return {k: _resolve_refs(v, design_sources) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_refs(v, design_sources) for v in value]
    return value
