# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Heuristic suite discovery from rate plan + event types."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from ddrs_compose.er_intl_voice import DEFAULT_GROUPS


@dataclass
class SuiteDraft:
    id: str
    title: str
    event_type_names: list[str]
    usage_types: list[str]
    workbook_output: str
    er_profile: str
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def discover_suites(
    *,
    event_type_names: list[str] | None = None,
    has_intl_groups: bool = True,
    workspace_input_rel: str = "input",
) -> list[SuiteDraft]:
    """Return draft suites for a typical voice/data/sms catalog."""
    events = event_type_names or ["Mobile Voice", "Roaming Voice", "Mobile Data", "SMS"]
    lower = {e.lower() for e in events}
    drafts: list[SuiteDraft] = []

    if has_intl_groups and any("voice" in e for e in lower):
        drafts.append(
            SuiteDraft(
                id="voice-intl-mo",
                title="International voice MO",
                event_type_names=["Mobile Voice"],
                usage_types=["International Voice"],
                workbook_output=f"{workspace_input_rel}/international-voice.xlsx",
                er_profile="rate-plan-intl-voice-pulse-v1",
                notes=f"Groups heuristic: {', '.join(DEFAULT_GROUPS[:3])}…",
            )
        )
    if any("roam" in e and "voice" in e for e in lower):
        drafts.append(
            SuiteDraft(
                id="voice-roaming-mo",
                title="Roaming voice MO",
                event_type_names=[e for e in events if "roam" in e.lower() and "voice" in e.lower()],
                usage_types=["Roaming Voice"],
                workbook_output=f"{workspace_input_rel}/roaming-voice.xlsx",
                er_profile="TBD",
            )
        )
    if any("data" in e for e in lower):
        drafts.append(
            SuiteDraft(
                id="data-domestic",
                title="Mobile data",
                event_type_names=[e for e in events if "data" in e.lower()],
                usage_types=["Data"],
                workbook_output=f"{workspace_input_rel}/data-usage.xlsx",
                er_profile="TBD",
            )
        )
    if any("sms" in e for e in lower):
        drafts.append(
            SuiteDraft(
                id="sms",
                title="SMS",
                event_type_names=[e for e in events if "sms" in e.lower()],
                usage_types=["SMS"],
                workbook_output=f"{workspace_input_rel}/sms-usages.xlsx",
                er_profile="TBD",
            )
        )
    return drafts


def rate_plan_has_intl_groups(rate_plan_path: Path, groups: tuple[str, ...] = tuple(DEFAULT_GROUPS)) -> bool:
    if not rate_plan_path.is_file():
        return False
    wb = load_workbook(rate_plan_path, read_only=True, data_only=True)
    if "Costcode" not in wb.sheetnames:
        wb.close()
        return False
    ws = wb["Costcode"]
    want = {g.lower() for g in groups}
    found = False
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row and len(row) > 5:
            grp = str(row[5] or "").strip().lower()
            if grp in want:
                found = True
                break
    wb.close()
    return found
