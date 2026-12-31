# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""MVP design delta: diff rows by TC ID."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


@dataclass
class WorkbookDiff:
    added: list[str]
    removed: list[str]
    changed: list[dict[str, Any]]
    duplicate_tc_ids_in_plan: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "added": self.added,
            "removed": self.removed,
            "changed": self.changed,
            "duplicate_tc_ids_in_plan": self.duplicate_tc_ids_in_plan,
        }


def _read_rows_by_tc(path: Path) -> dict[str, dict[str, str]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    first = next(ws.iter_rows(min_row=1, max_row=1), None)
    if first is None:
        wb.close()
        raise ValueError(f"empty worksheet in {path}")
    headers = [str(c.value or "").strip() for c in first]
    idx = {h: i for i, h in enumerate(headers)}
    if "TC ID" not in idx:
        wb.close()
        raise ValueError(f"no TC ID column in {path}")
    out: dict[str, dict[str, str]] = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or not any(row):
            continue
        tc = str(row[idx["TC ID"]] or "").strip()
        if not tc:
            continue
        out[tc] = {h: "" if row[idx[h]] is None else str(row[idx[h]]) for h in headers if h in idx}
    wb.close()
    return out


def diff_workbooks(existing_path: Path, plan_rows_by_tc: dict[str, dict[str, str]]) -> WorkbookDiff:
    dupes = _find_duplicate_tc_ids(list(plan_rows_by_tc.keys()))
    old = _read_rows_by_tc(existing_path) if existing_path.is_file() else {}
    new_ids = set(plan_rows_by_tc)
    old_ids = set(old)
    added = sorted(new_ids - old_ids)
    removed = sorted(old_ids - new_ids)
    changed: list[dict[str, Any]] = []
    compare_cols = ("B", "DURATION", "EVENT COST ER", "USAGE TYPE", "EVENT TYPE")
    for tc in sorted(new_ids & old_ids):
        deltas = {}
        for col in compare_cols:
            ov = old[tc].get(col, "")
            nv = plan_rows_by_tc[tc].get(col, "")
            if ov != nv:
                deltas[col] = {"was": ov, "now": nv}
        if deltas:
            changed.append({"tc_id": tc, "fields": deltas})
    return WorkbookDiff(added=added, removed=removed, changed=changed, duplicate_tc_ids_in_plan=dupes)


def _find_duplicate_tc_ids(tc_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    dupes: set[str] = set()
    for tc in tc_ids:
        if tc in seen:
            dupes.add(tc)
        seen.add(tc)
    return sorted(dupes)


def plan_rows_from_intl_aoa(rows: list[list[Any]]) -> dict[str, dict[str, str]]:
    headers = [str(h) for h in rows[0]]
    idx = {h: i for i, h in enumerate(headers)}
    out: dict[str, dict[str, str]] = {}
    for row in rows[1:]:
        tc = str(row[idx["TC ID"]])
        out[tc] = {h: str(row[idx[h]]) for h in idx}
    return out
