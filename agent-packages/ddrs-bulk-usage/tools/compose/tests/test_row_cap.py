# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from ddrs_compose.bulk_rating_filters import BulkRatingFilters
from ddrs_compose.row_cap import (
    RowCountEstimate,
    apply_row_cap_to_profile,
    prepare_compose_profile,
    row_selection_for_suite,
    strip_max_rows_from_profile,
)


def test_strip_and_apply_cap() -> None:
    p = {"type": "x", "case_selection": {"max_rows": 50, "exclude_b_regex": "[X]"}}
    stripped = strip_max_rows_from_profile(p)
    assert "max_rows" not in (stripped.get("case_selection") or {})
    assert stripped["case_selection"]["exclude_b_regex"] == "[X]"
    capped = apply_row_cap_to_profile(stripped, 200)
    assert capped["case_selection"]["max_rows"] == 200


def test_prepare_full_keeps_md_max_rows() -> None:
    p = {"type": "x", "case_selection": {"max_rows": 93, "sample_mode": "spread"}}
    out = prepare_compose_profile(p, selection="full", cap=200)
    assert out["case_selection"]["max_rows"] == 93


def test_prepare_shorten_respects_lower_md_cap() -> None:
    p = {"type": "x", "case_selection": {"max_rows": 89}}
    out = prepare_compose_profile(p, selection="shorten", cap=200)
    assert out["case_selection"]["max_rows"] == 89


def test_prepare_shorten_applies_cap_when_no_md_max_rows() -> None:
    p = {"type": "x", "case_selection": {"sample_mode": "spread"}}
    out = prepare_compose_profile(p, selection="shorten", cap=200)
    assert out["case_selection"]["max_rows"] == 200


def test_needs_confirmation_uses_executable_when_capped() -> None:
    est = RowCountEstimate(filtered_rows=89, uncapped_rows=213, rows_if_shortened=200)
    assert not est.needs_confirmation(200)
    wide = RowCountEstimate(filtered_rows=328, uncapped_rows=328, rows_if_shortened=200)
    assert wide.needs_confirmation(200)


def test_row_selection_precedence() -> None:
    f = BulkRatingFilters(row_selection="shorten", use_persisted_compose_policy=True)
    assert row_selection_for_suite(f, "voice-domestic", cli_selection="full") == "full"
    assert row_selection_for_suite(f, "voice-domestic") == "shorten"
    f_md_only = BulkRatingFilters(row_selection="shorten", use_persisted_compose_policy=False)
    assert row_selection_for_suite(f_md_only, "voice-domestic") is None
