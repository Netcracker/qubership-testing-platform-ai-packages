# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-function-docstring
"""Write `family.json` blueprints under the sandbox from design-derived suites."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ddrs_compose.rate_plan_discover import DesignSuiteProposal


def family_json_for_suite(proposal: DesignSuiteProposal) -> dict:
    return {
        "kind": proposal.kind,
        "mt": proposal.mt,
        "variants": {
            proposal.variant: {
                "usage_types": list(proposal.usage_types),
                "values": {},
            }
        },
    }


def write_suite_family_blueprints(
    workspace_bulk: Path,
    proposals: list[DesignSuiteProposal],
    *,
    force: bool = False,
) -> list[Path]:
    """Create one `family.json` per suite under `shared-ddrs/bulk/<folder>/`."""
    written: list[Path] = []
    workspace_bulk.mkdir(parents=True, exist_ok=True)
    for proposal in proposals:
        folder = workspace_bulk / proposal.bulk_folder  # one suite → one bulk folder
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "family.json"
        if path.is_file() and not force:
            continue
        body = family_json_for_suite(proposal)
        path.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
        written.append(path)
    return written
