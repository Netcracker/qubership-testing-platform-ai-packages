# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import subprocess
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook

from ddrs_compose.er_rate_plan_common import HEADERS


def test_apply_subscribers_cli_workbook_override(tmp_path: Path) -> None:
    root = tmp_path
    input_dir = root / "ddrs-bulk-usage" / "tests-ddrs" / "input"
    input_dir.mkdir(parents=True)
    xlsx = input_dir / "one.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Usages"
    ws.append(HEADERS)
    ws.append(["1", "TC1", "old", "oldimsi", "oldacc"] + [""] * (len(HEADERS) - 5))
    wb.save(xlsx)
    wb.close()

    compose_dir = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "ddrs_compose",
            "apply-subscribers",
            "--repo-root",
            str(root),
            "--workbook",
            "one.xlsx",
            "--calling-number",
            "100555",
            "--imsi",
            "001555",
            "--account-number",
            "200555",
            "--no-clear-results",
        ],
        cwd=str(compose_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stderr, proc.stdout)
    assert '"rows_patched": 1' in proc.stdout

    book = load_workbook(xlsx)
    ws2 = book.active
    hdr = {str(ws2.cell(1, c).value): c for c in range(1, ws2.max_column + 1)}
    assert ws2.cell(2, hdr["CALLING NUMBER"]).value == "100555"
    book.close()
