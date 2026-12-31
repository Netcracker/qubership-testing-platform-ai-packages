# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-function-docstring
"""Write schema v2 workbook rows via openpyxl or ddrs.pyz xlsx-template."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook


def run_xlsx_template(repo_root: Path, out_path: Path) -> None:
    pyz = repo_root / "tools" / "ddrs" / "ddrs.pyz"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, str(pyz), "xlsx-template", str(out_path)],
        cwd=str(repo_root),
        check=True,
    )


def fill_workbook_aoa(
    out_path: Path,
    rows: list[list[Any]],
    *,
    use_template: bool = False,
    repo_root: Path | None = None,
) -> None:
    if not rows:
        raise ValueError("rows must include a header row")
    headers = [str(h) for h in rows[0]]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if use_template and repo_root:
        pyz = repo_root / "tools" / "ddrs" / "ddrs.pyz"
        if not pyz.is_file():
            print(
                f"WARNING: --use-template requested but runner missing ({pyz}); filling via openpyxl",
                file=sys.stderr,
            )
            use_template = False
    if use_template and repo_root:
        run_xlsx_template(repo_root, out_path)
        wb = load_workbook(out_path)
        ws = wb.active
        ws.delete_rows(2, ws.max_row)
        for r_idx, row in enumerate(rows[1:], start=2):
            for c_idx, val in enumerate(row, start=1):
                hdr = headers[c_idx - 1] if c_idx <= len(headers) else ""
                cell = ws.cell(row=r_idx, column=c_idx, value=_cell_value(val, hdr))
                if _as_text_header(hdr):
                    cell.number_format = "@"
        wb.save(out_path)
        wb.close()
        return

    wb = Workbook()
    ws = wb.active
    ws.title = "Usages"
    for r_idx, row in enumerate(rows, start=1):
        for c_idx, val in enumerate(row, start=1):
            header = headers[c_idx - 1] if c_idx <= len(headers) else ""
            if r_idx == 1:
                ws.cell(row=r_idx, column=c_idx, value=val)
            else:
                cell = ws.cell(row=r_idx, column=c_idx, value=_cell_value(val, header))
                if _as_text_header(header):
                    cell.number_format = "@"
    wb.save(out_path)
    wb.close()


def _as_text_header(header: str) -> bool:
    key = header.lower().replace(" ", "")
    text_cols = {
        "id",
        "tcid",
        "callingnumber",
        "imsi",
        "accountnumber",
        "usagetype",
        "eventtype",
        "direction",
        "rg",
        "a",
        "b",
        "duration",
        "vlr",
        "eventcoster",
        "status",
        "errordesc",
        "sessionid",
        "bucket",
        "eventcostar",
        "eventcostar(nd)",
        "tcstatus",
    }
    return key in text_cols


def _cell_value(val: Any, header: str) -> Any:
    if val is None or val == "":
        return ""
    if _as_text_header(header):
        return str(val)
    if header == "EVENT COST ER":
        try:
            return float(str(val).replace(",", ""))
        except ValueError:
            return str(val)
    return val
