# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from openpyxl import Workbook

from ddrs_compose.er_rating_catalog import (
    CatalogSubscriberParams,
    _vlr_for_tadig,
    build_catalog_section_rows,
)


def test_vlr_for_india_tadig() -> None:
    vlr = _vlr_for_tadig("IND01")
    assert vlr.startswith("91")
    assert len(vlr) == 15


def test_qa_catalog_data_section(tmp_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "National Rates"
    ws.append(["", "Data", "", "", "", "", "", "", "", "", "", ""])
    ws.append(
        [
            "",
            "CAT_DATA_001",
            "",
            "Data",
            "",
            "10",
            "MNO.Operator",
            "",
            "",
            "1048576",
            "",
            "0.5",
        ]
    )
    cat = tmp_path / "cat.xlsx"
    wb.save(cat)
    rows = build_catalog_section_rows(
        catalog_path=cat,
        sheet="National Rates",
        section_header="Data",
        columns={
            "tc_id": 1,
            "event_type": 3,
            "rg": 5,
            "a": 6,
            "duration": 9,
            "price": 11,
        },
        usage_type="Data",
        direction="",
    )
    assert len(rows) == 2
    assert rows[1][1] == "CAT_DATA_001"
    # Standard header: STATUS/ERROR DESC/SESSION ID/BUCKET/EVENT COST ER at indices 12..16
    assert rows[1][16] == "0.5"


def test_qa_catalog_roaming_with_vlr(tmp_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Roaming Voice"
    ws.append(["", "RegionA"])
    ws.append(
        [
            "",
            "CAT_RV_001",
            "",
            "Voice",
            "MO",
            "",
            "India",
            "",
            "IND01",
            "",
            "60",
            "",
            "",
            "",
            "",
            "0.75",
        ]
    )
    ws.append(["", "RegionB"])
    cat = tmp_path / "rc.xlsx"
    wb.save(cat)
    rows = build_catalog_section_rows(
        catalog_path=cat,
        sheet="Roaming Voice",
        section_header="RegionA",
        section_end={"mode": "section_header", "section_header": "RegionB"},
        columns={
            "tc_id": 1,
            "event_type": 3,
            "direction": 4,
            "a": 6,
            "duration": 10,
            "price": 15,
        },
        usage_type="Roaming Voice",
        b_override="100500000102",
        subscriber=CatalogSubscriberParams(),
        extra_columns=[{"name": "VLR", "source": "tadig_vlr", "catalog_col": 8}],
    )
    assert rows[0][12] == "VLR"
    assert rows[1][1] == "CAT_RV_001"
    assert rows[1][10] == "100500000102"
    assert rows[1][12].startswith("91")  # IND01 -> dial 91
    # EVENT COST ER sits right after inserted VLR: indices shift by 1
    assert rows[1][17] == "0.75"
