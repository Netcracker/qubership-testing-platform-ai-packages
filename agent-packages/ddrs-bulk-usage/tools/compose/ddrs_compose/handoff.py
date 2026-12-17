"""Write handoff.md and compose-manifest.json after compose."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ddrs_compose.paths import RepoLayout


def write_handoff(
    layout: RepoLayout,
    *,
    summary: str,
    artifacts: list[dict[str, str]],
    validate_cmd: str | None = None,
    run_cmd: str | None = None,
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
        "## Artifacts (sandbox)",
        "",
        "| File | Promote to (canonical) |",
        "|------|-------------------------|",
    ]
    for row in artifacts:
        ws = row.get("workspace", "")
        canon = row.get("canonical", "")
        if ws:
            target = layout.promote_target(Path(ws)).as_posix() if Path(ws).is_absolute() else (
                layout.canonical_root / Path(ws).name
            ).as_posix()
            if row.get("relative_under_workspace"):
                rel = row["relative_under_workspace"]
                target = (layout.canonical_root / rel).as_posix()
            if canon:
                target = canon
            lines.append(f"| `{ws}` | `{target}` |")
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
            run_cmd or (
                "python tools/ddrs/ddrs.pyz run ddrs-bulk-usage/tests-ddrs/input/<book>.xlsx "
                "--project ddrs-bulk-usage/tests-ddrs "
                "--env environment-configuration/environment-configuration-template-hardcode.json --dry-run"
            ),
            "```",
            "",
            "## Promote",
            "",
            "Copy approved files from `ddrs-bulk-usage/tests-ddrs/` into `tests-ddrs/`. "
            "Do not overwrite canonical without review.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_manifest(layout: RepoLayout, payload: dict[str, Any]) -> Path:
    layout.ensure_workspace_dirs()
    path = layout.sandbox_root / "compose-manifest.json"
    out = {"version": 1, "generated_at": datetime.now(timezone.utc).isoformat(), **payload}
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return path