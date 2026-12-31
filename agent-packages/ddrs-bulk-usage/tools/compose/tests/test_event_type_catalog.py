# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from openpyxl import Workbook

from ddrs_compose.event_type_catalog import list_event_types


def test_list_event_types(tmp_path: Path) -> None:
    path = tmp_path / "events.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "C_EventType"
    ws.append(["Event type name", "Mobile Voice", "SMS", "Mobile Data"])
    wb.save(path)
    names = list_event_types(path)
    assert names == ["Mobile Voice", "SMS", "Mobile Data"]
