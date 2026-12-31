# The test names carry the case descriptions; pytest prints them in every report.
# The fixture blocks repeat the same workbook setup; the shared fixture module is follow-up work.
# pylint: disable=missing-function-docstring,missing-module-docstring,duplicate-code
from pathlib import Path

import pytest
from openpyxl import Workbook

from ddrs_compose.er_profiles import (
    CASE_SELECTION_STRATEGIES,
    ErProfileError,
    ProfileContext,
    build_rows,
    registered,
    strategy_supports_case_selection,
)


def test_registry_lists_built_ins() -> None:
    names = registered()
    for expected in (
        "rate-plan-intl-voice-pulse-v1",
        "qa-catalog-section",
        "matrix-fill",
    ):
        assert expected in names


def test_case_selection_support_matches_registry() -> None:
    assert strategy_supports_case_selection("rate-plan-intl-voice-pulse-v1")
    assert strategy_supports_case_selection("rate-plan-costcode-pulse-v1")
    assert strategy_supports_case_selection("rate-plan-rating-band-v1")
    assert not strategy_supports_case_selection("qa-catalog-section")
    assert not strategy_supports_case_selection("matrix-fill")
    assert not strategy_supports_case_selection("no-such-strategy")
    assert CASE_SELECTION_STRATEGIES <= set(registered())


def test_unknown_strategy_raises() -> None:
    with pytest.raises(ErProfileError):
        build_rows({"type": "no-such-strategy"}, ProfileContext(repo_root=Path.cwd()))


def test_matrix_fill_passthrough() -> None:
    header = ["ID", "TC ID", "EVENT COST ER"]
    data = ["1", "CAT_001", "0.5"]
    rows = build_rows(
        {"type": "matrix-fill", "rows": [header, data]},
        ProfileContext(repo_root=Path.cwd()),
    )
    assert rows[0] == header
    assert rows[1] == data


def test_qa_catalog_section_via_registry(tmp_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "National Rates"
    ws.append(["", "Data"])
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
    rows = build_rows(
        {
            "type": "qa-catalog-section",
            "catalog_workbook": str(cat),
            "sheet": "National Rates",
            "section_header": "Data",
            "columns": {
                "tc_id": 1,
                "event_type": 3,
                "rg": 5,
                "a": 6,
                "duration": 9,
                "price": 11,
            },
            "usage_type": "Data",
            "direction": "",
        },
        ProfileContext(repo_root=tmp_path),
    )
    assert rows[1][1] == "CAT_DATA_001"
    assert rows[1][5] == "Data"


def test_qa_catalog_section_requires_catalog(tmp_path: Path) -> None:
    with pytest.raises(ErProfileError):
        build_rows(
            {"type": "qa-catalog-section"},
            ProfileContext(repo_root=tmp_path),
        )
