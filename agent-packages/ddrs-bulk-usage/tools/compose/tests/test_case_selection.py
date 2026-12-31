# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import pytest

from ddrs_compose.case_selection import apply_case_selection


def test_spread_cap_renumbers() -> None:
    rows = [[str(i), f"TC_{i:03d}", "", "", "", "", "", "", "", "", f"b{i}"] for i in range(1, 201)]
    out = apply_case_selection(
        rows,
        {"max_rows": 10, "sample_mode": "spread"},
        b_col=10,
        tc_id_prefix="FRE_",
    )
    assert len(out) == 10
    assert out[0][0] == "1" and out[0][1] == "FRE_001"
    assert out[-1][0] == "10" and out[-1][1] == "FRE_010"


def test_exclude_regex() -> None:
    rows = [
        ["1", "T1", "", "", "", "", "", "", "", "", "800123"],
        ["2", "T2", "", "", "", "", "", "", "", "", "800X00"],
    ]
    out = apply_case_selection(rows, {"exclude_b_regex": "[Xx]"}, b_col=10, tc_id_prefix="X_")
    assert len(out) == 1
    assert out[0][10] == "800123"


def test_invalid_exclude_regex_raises_value_error() -> None:
    rows = [["1", "T1", "", "", "", "", "", "", "", "", "800123"]]
    with pytest.raises(ValueError) as excinfo:
        apply_case_selection(rows, {"exclude_b_regex": "["}, b_col=10, tc_id_prefix="X_")
    assert "exclude_b_regex" in str(excinfo.value)
    assert "'['" in str(excinfo.value)
