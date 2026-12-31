# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-function-docstring
"""Parse EventTypeDefinition xlsx (sheet C_EventType, *Event type name* rows)."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

EVENT_TYPE_SHEET = "C_EventType"
NAME_LABEL = "event type name"


def list_event_types(catalog_path: Path) -> list[str]:
    path = catalog_path.resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    wb = load_workbook(path, read_only=True, data_only=True)
    if EVENT_TYPE_SHEET not in wb.sheetnames:
        wb.close()
        raise ValueError(f"sheet {EVENT_TYPE_SHEET!r} not found in {path}")
    ws = wb[EVENT_TYPE_SHEET]
    names: list[str] = []
    seen: set[str] = set()
    for row in ws.iter_rows(values_only=True):
        if not row:
            continue
        first = _txt(row[0])
        if first.lower() == NAME_LABEL:
            for cell in row[1:]:
                name = _txt(cell)
                if name and name not in seen:
                    seen.add(name)
                    names.append(name)
            break
    wb.close()
    return names


def _txt(v: object) -> str:
    if v is None:
        return ""
    return str(v).strip()
