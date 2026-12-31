# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from openpyxl import Workbook

from ddrs_compose.er_intl_voice import IntlVoiceParams, build_intl_voice_rows


def _minimal_rate_plan(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Costcode"
    ws.append(["Name", "Code", "x", "End", "x2", "Group", "x3", "x4", "Banding"])
    ws.append(["PK1", "92300", "", "", "", "Pakistan", "", "", "Non-Roaming Banding"])
    ws2 = wb.create_sheet("CrossReferrence")
    ws2.append(["From", "To", "Band", "x", "End"])
    ws2.append(["Home Country", "Pakistan", "Home->Pakistan", "", ""])
    ws3 = wb.create_sheet("RatingElement")
    ws3.append(
        [
            "Band",
            "Class",
            "x",
            "End",
            "x2",
            "x3",
            "x4",
            "Rate",
            "x5",
            "x6",
            "x7",
            "x8",
            "x9",
            "x10",
            "x11",
            "x12",
            "x13",
            "x14",
            "x15",
            "x16",
            "x17",
            "x18",
            "Plan",
        ]
    )
    plan_row = [""] * 19
    plan_row[0] = "Home->Pakistan"
    plan_row[1] = "MO Usage"
    plan_row[7] = "0.35"
    plan_row[18] = "Voice Charges"
    ws3.append(plan_row)
    ws4 = wb.create_sheet("Costingrules")
    ws4.append(["Name", "x", "x2", "x3", "x4", "Scale units size"])
    ws4.append(["Voice International - Pulse 60", "", "", "", "", 60])
    wb.save(path)


def test_build_one_row_er(tmp_path: Path) -> None:
    catalog = tmp_path / "rate.xlsx"
    _minimal_rate_plan(catalog)
    params = IntlVoiceParams(groups=("Pakistan",))
    rows = build_intl_voice_rows(catalog, params)
    assert len(rows) == 2
    assert rows[1][5] == "International Voice"
    assert rows[1][16] == "0.7"


def _mixed_rate_plan(path: Path) -> None:
    """Two groups: Pakistan with digit Costcodes (incl. '+' prefix), Morocco
    with alphanumeric Costcodes (must be dropped by compose)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Costcode"
    ws.append(["Name", "Code", "x", "End", "x2", "Group", "x3", "x4", "Banding"])
    ws.append(["PK1", "92300", "", "", "", "Pakistan", "", "", "Non-Roaming Banding"])
    ws.append(["PK2", "+1100", "", "", "", "Pakistan", "", "", "Non-Roaming Banding"])
    ws.append(["MA1", "MARM3", "", "", "", "Morocco", "", "", "Non-Roaming Banding"])
    ws.append(["MA2", "MACCT", "", "", "", "Morocco", "", "", "Non-Roaming Banding"])
    ws2 = wb.create_sheet("CrossReferrence")
    ws2.append(["From", "To", "Band", "x", "End"])
    ws2.append(["Home Country", "Pakistan", "Home->Pakistan", "", ""])
    ws2.append(["Home Country", "Morocco", "Home->Morocco", "", ""])
    ws3 = wb.create_sheet("RatingElement")
    ws3.append(["Band", "Class", "x", "End", "x2", "x3", "x4", "Rate"] + [""] * 10 + ["x", "Plan"])
    for band in ("Home->Pakistan", "Home->Morocco"):
        row = [""] * 19
        row[0] = band
        row[1] = "MO Usage"
        row[7] = "0.35"
        row[18] = "Voice Charges"
        ws3.append(row)
    ws4 = wb.create_sheet("Costingrules")
    ws4.append(["Name", "x", "x2", "x3", "x4", "Scale"])
    ws4.append(["Voice International - Pulse 60", "", "", "", "", 60])
    wb.save(path)


def test_infers_home_source_when_xref_uses_country_name(tmp_path: Path) -> None:
    catalog = tmp_path / "rate.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Costcode"
    ws.append(["Name", "Code", "x", "End", "x2", "Group", "x3", "x4", "Banding"])
    ws.append(["PK1", "92300", "", "", "", "Pakistan", "", "", "Non-Roaming Banding"])
    ws2 = wb.create_sheet("CrossReferrence")
    ws2.append(["From", "To", "Band", "x", "End"])
    ws2.append(["Saudi Arabia", "Pakistan", "Home->Pakistan", "", ""])
    ws3 = wb.create_sheet("RatingElement")
    ws3.append(["Band", "Class", "x", "End", "x2", "x3", "x4", "Rate"] + [""] * 10 + ["x", "Plan"])
    plan_row = [""] * 19
    plan_row[0] = "Home->Pakistan"
    plan_row[1] = "MO Usage"
    plan_row[7] = "0.35"
    plan_row[18] = "Voice Charges"
    ws3.append(plan_row)
    ws4 = wb.create_sheet("Costingrules")
    ws4.append(["Name", "x", "x2", "x3", "x4", "Scale units size"])
    ws4.append(["Voice International - Pulse 60", "", "", "", "", 60])
    wb.save(catalog)
    params = IntlVoiceParams(groups=("Pakistan",))
    rows = build_intl_voice_rows(catalog, params)
    assert rows[1][16] == "0.7"


def test_build_drops_nondigit_costcodes(tmp_path: Path) -> None:
    catalog = tmp_path / "rate.xlsx"
    _mixed_rate_plan(catalog)
    params = IntlVoiceParams(groups=("Pakistan", "Morocco"))
    rows = build_intl_voice_rows(catalog, params)
    body = rows[1:]
    # Morocco (MARM3, MACCT) dropped; Pakistan: "92300" + "+1100" -> "1100"
    b_values = sorted(r[10] for r in body)
    assert b_values == ["1100", "92300"]
    assert all(r[10].isdigit() for r in body)
