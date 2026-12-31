# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Propose bulk family folders / usage_types from event types and canonical families."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class FamilyProposal:
    folder: str
    kind: str
    mt: bool
    usage_types: list[str]
    event_type_names: list[str]
    status: str  # existing | propose_new

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


VOICE_HEURISTICS: list[tuple[str, str, bool, list[str], list[str]]] = [
    ("voice-domestic", "voice", False, ["Voice"], ["Mobile Voice"]),
    ("voice-international", "voice", False, ["International Voice"], ["Mobile Voice"]),
    ("voice-roaming", "voice", False, ["Roaming Voice"], ["Roaming Voice"]),
    ("voice-mt", "voice", True, ["Voice MT"], ["Mobile Voice"]),
    ("data", "data", False, ["Data"], ["Mobile Data"]),
    ("sms", "sms", False, ["SMS"], ["SMS"]),
]


def load_canonical_families(canonical_bulk: Path) -> dict[str, dict[str, Any]]:
    families: dict[str, dict[str, Any]] = {}
    if not canonical_bulk.is_dir():
        return families
    for child in sorted(canonical_bulk.iterdir()):
        if not child.is_dir():
            continue
        fj = child / "family.json"
        if fj.is_file():
            try:
                families[child.name] = json.loads(fj.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{fj}: invalid family.json: {exc}") from exc
    return families


def propose_families(
    event_type_names: list[str] | None = None,
    canonical_bulk: Path | None = None,
) -> list[FamilyProposal]:
    events = {e.lower() for e in (event_type_names or [])}
    existing = load_canonical_families(canonical_bulk) if canonical_bulk else {}
    proposals: list[FamilyProposal] = []

    def event_hits(names: list[str]) -> bool:
        if not events:
            return True
        return any(n.lower() in events or any(n.lower() in e for e in events) for n in names)

    for folder, kind, mt, usage_types, ev in VOICE_HEURISTICS:
        if not event_hits(ev):
            continue
        status = "existing" if folder in existing else "propose_new"
        proposals.append(
            FamilyProposal(
                folder=folder,
                kind=kind,
                mt=mt,
                usage_types=usage_types,
                event_type_names=ev,
                status=status,
            )
        )
    return proposals


def write_family_skeleton(
    workspace_bulk: Path,
    proposal: FamilyProposal,
) -> Path:
    folder = workspace_bulk / proposal.folder
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "family.json"
    if path.is_file():
        return path
    body = {
        "kind": proposal.kind,
        "mt": proposal.mt,
        "variants": {
            proposal.folder: {
                "usage_types": proposal.usage_types,
                "values": {},
            }
        },
    }
    path.write_text(json.dumps(body, indent=2), encoding="utf-8")
    return path


def write_families_proposal_json(out_path: Path, proposals: list[FamilyProposal]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"families": [p.to_dict() for p in proposals]}
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
