# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

from ddrs_compose.workbook_fill import fill_workbook_aoa, run_xlsx_template

HEADERS = ["ID", "TC ID", "USAGE TYPE"]


def test_run_xlsx_template_uses_current_interpreter(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, list[str]] = {}

    def fake_run(argv: list[str], **_: object) -> None:
        captured["argv"] = argv

    monkeypatch.setattr("ddrs_compose.workbook_fill.subprocess.run", fake_run)
    run_xlsx_template(Path("repo"), Path("out/book.xlsx"))
    assert captured["argv"][0] == sys.executable
    assert captured["argv"][1] == str(Path("repo/tools/ddrs/ddrs.pyz"))


def test_use_template_falls_back_without_pyz(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "book.xlsx"
    rows = [HEADERS, ["1", "TC1", "Voice"]]
    fill_workbook_aoa(out, rows, use_template=True, repo_root=tmp_path)
    captured = capsys.readouterr()
    assert "WARNING:" in captured.err
    wb = load_workbook(out)
    assert wb.active["A2"].value == "1"
