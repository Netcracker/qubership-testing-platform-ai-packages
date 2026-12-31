# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-function-docstring
"""Greenfield handoff notes for adapt-template (sandbox bulk families)."""

from __future__ import annotations

from pathlib import Path

from ddrs_compose.family_propose import FamilyProposal


def write_greenfield_handoff(
    design_dir: Path,
    proposals: list[FamilyProposal],
) -> Path:
    path = design_dir / "adapt-template-handoff.md"
    lines = [
        "# Greenfield: adapt bulk templates in sandbox",
        "",
        "Compose wrote draft `family.json` files under workspace `shared-ddrs/bulk/`.",
        "Before `ddrs.pyz validate` with a real run, use **ddrs-adapt-template** on each new family:",
        "",
        "| Family folder | kind | Next step |",
        "|---------------|------|-----------|",
    ]
    for p in proposals:
        if p.status == "propose_new":
            lines.append(
                f"| `{p.folder}` | {p.kind} | Clone starter tpl from runner fixtures; decode OCS trace; adapt AVPs |"
            )
    lines.extend(
        [
            "",
            "Starter fixtures path (runner repo): `tests/fixtures/bulk/<kind>/`.",
            "After adapt, promote `shared-ddrs/bulk/` into canonical `tests-ddrs/`.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
