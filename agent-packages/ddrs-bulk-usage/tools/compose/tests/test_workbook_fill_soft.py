from pathlib import Path

import pytest
from openpyxl import load_workbook

from ddrs_compose.workbook_fill import fill_workbook_aoa

HEADERS = ["ID", "TC ID", "USAGE TYPE"]


def test_use_template_falls_back_without_pyz(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "book.xlsx"
    rows = [HEADERS, ["1", "TC1", "Voice"]]
    fill_workbook_aoa(out, rows, use_template=True, repo_root=tmp_path)
    captured = capsys.readouterr()
    assert "WARNING:" in captured.err
    wb = load_workbook(out)
    assert wb.active["A2"].value == "1"
