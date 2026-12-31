# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

import pytest
from openpyxl import Workbook

from ddrs_compose.workbook_diff import diff_workbooks


def _write_book(path: Path, rows: list[list[str]]) -> None:
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    wb.save(path)


def test_diff_added_removed(tmp_path: Path) -> None:
    existing = tmp_path / "old.xlsx"
    _write_book(
        existing,
        [
            ["TC ID", "B", "EVENT COST ER"],
            ["A1", "1", "0.5"],
        ],
    )
    plan = {
        "A1": {
            "TC ID": "A1",
            "B": "2",
            "EVENT COST ER": "0.5",
            "DURATION": "60",
            "USAGE TYPE": "X",
            "EVENT TYPE": "V",
        },
        "A2": {
            "TC ID": "A2",
            "B": "3",
            "EVENT COST ER": "1",
            "DURATION": "60",
            "USAGE TYPE": "X",
            "EVENT TYPE": "V",
        },
    }
    d = diff_workbooks(existing, plan)
    assert d.added == ["A2"]
    assert not d.removed
    assert d.changed[0]["tc_id"] == "A1"


def test_diff_reports_empty_existing_sheet(tmp_path: Path) -> None:
    existing = tmp_path / "empty.xlsx"
    wb = Workbook()
    wb.save(existing)
    wb.close()
    with pytest.raises(ValueError) as excinfo:
        diff_workbooks(existing, {})
    assert "empty worksheet" in str(excinfo.value)
