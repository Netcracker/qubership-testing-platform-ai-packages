# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-function-docstring
"""Write handoff.md and compose-manifest.json after compose."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ddrs_compose.paths import RepoLayout


# One keyword per artifact the handoff writes.
def write_handoff(  # pylint: disable=too-many-arguments
    layout: RepoLayout,
    *,
    summary: str,
    artifacts: list[dict[str, str]],
    validate_cmd: str | None = None,
    run_cmd: str | None = None,
    skip_runner_validate: bool = False,
    repo_gate_warnings: list[str] | None = None,
) -> Path:
    layout.ensure_workspace_dirs()
    path = layout.sandbox_root / "handoff.md"
    lines = [
        "# DDRS bulk compose handoff",
        "",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "## Summary",
        "",
        summary,
        "",
    ]
    if repo_gate_warnings:
        lines.extend(
            [
                "## Repo gate warnings",
                "",
            ]
        )
        for w in repo_gate_warnings:
            lines.append(f"- {w}")
        lines.append("")
    lines.extend(
        [
            "## Artifacts (sandbox)",
            "",
            "| File | Promote to (canonical) |",
            "|------|-------------------------|",
        ]
    )
    for row in artifacts:
        ws = row.get("workspace", "")
        canon = row.get("canonical", "")
        if ws:
            target = (
                layout.promote_target(Path(ws)).as_posix()
                if Path(ws).is_absolute()
                else (layout.canonical_root / Path(ws).name).as_posix()
            )
            if row.get("relative_under_workspace"):
                rel = row["relative_under_workspace"]
                target = (layout.canonical_root / rel).as_posix()
            if canon:
                target = canon
            lines.append(f"| `{ws}` | `{target}` |")
    if skip_runner_validate:
        lines.extend(
            [
                "",
                "## Validate (sandbox)",
                "",
                (
                    "Skipped — DDRS runner (`tools/ddrs/ddrs.pyz`) was not available for this compose run "
                    "(design-only / `--soft-repo-gate`). Review workbooks in Excel; run validate when the runner "
                    "is installed:"
                ),
                "",
                "```bash",
                validate_cmd
                or (
                    "python tools/ddrs/ddrs.pyz validate ddrs-bulk-usage/tests-ddrs/input/<book>.xlsx "
                    "--project ddrs-bulk-usage/tests-ddrs"
                ),
                "```",
                "",
                "## Optional run (reads Seagull from canonical ddrs-local.json)",
                "",
                "Available after runner install and template adapt.",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "## Validate (sandbox)",
                "",
                "```bash",
                validate_cmd or "python tools/ddrs/ddrs.pyz validate ddrs-bulk-usage/tests-ddrs/input/<book>.xlsx",
                "```",
                "",
                "## Optional run (reads Seagull from canonical ddrs-local.json)",
                "",
                "```bash",
                run_cmd
                or (
                    "python tools/ddrs/ddrs.pyz run ddrs-bulk-usage/tests-ddrs/input/<book>.xlsx "
                    "--project ddrs-bulk-usage/tests-ddrs "
                    "--env environment-configuration/environment-configuration-template-hardcode.json --dry-run"
                ),
                "```",
                "",
            ]
        )
    lines.extend(
        [
            "## Promote",
            "",
            (
                "Copy approved files from `ddrs-bulk-usage/tests-ddrs/` into `tests-ddrs/`. "
                "Do not overwrite canonical without review."
            ),
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_manifest(layout: RepoLayout, payload: dict[str, Any]) -> Path:
    layout.ensure_workspace_dirs()
    path = layout.sandbox_root / "compose-manifest.json"
    out = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        **payload,
    }
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return path
