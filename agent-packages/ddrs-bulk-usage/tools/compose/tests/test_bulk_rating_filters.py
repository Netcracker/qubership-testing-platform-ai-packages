from pathlib import Path

import pytest

from ddrs_compose.bulk_rating_filters import (
    FILTERS_FILENAME,
    BulkRatingFiltersError,
    SuiteOverride,
    merge_scope_into_profile,
    parse_bulk_rating_filters,
    rate_plan_allowed,
    suite_exclusion_reason,
    suite_has_executable_sampling,
)


def test_parse_minimal_sections(tmp_path: Path) -> None:
    md = tmp_path / FILTERS_FILENAME
    md.write_text(
        """# Scope

## Event types

### allow

- Mobile Voice

### exclude

- Fixed Voice — offline

## Rate plans

### deny_patterns

- `*FUP*`

## Compose policy

require_filters: true
warn_row_threshold: 200
""",
        encoding="utf-8",
    )
    f = parse_bulk_rating_filters(md)
    assert f.event_types_allow == ["Mobile Voice"]
    assert f.event_types_exclude[0].name == "Fixed Voice"
    assert f.event_types_exclude[0].reason == "offline"
    assert f.rate_plan_deny_patterns == ["*FUP*"]
    assert f.require_filters is True
    assert f.row_confirm_threshold == 200


def test_rate_plan_deny_pattern() -> None:
    from ddrs_compose.bulk_rating_filters import BulkRatingFilters

    f = BulkRatingFilters(rate_plan_deny_patterns=["*FUP*"])
    ok, _ = rate_plan_allowed(f, "Postpaid Data FUP Charges")
    assert ok is False


def test_suite_exclusion_event_type_allowlist() -> None:
    from ddrs_compose.bulk_rating_filters import BulkRatingFilters

    f = BulkRatingFilters(event_types_allow=["Roaming Voice"])
    reason = suite_exclusion_reason(
        f,
        suite_id="voice-domestic",
        design_filter={"rate_plan": "Voice Charges", "event_class": "MO Usage"},
        design_event_types=["Mobile Voice", "Voice"],
    )
    assert reason is not None


def test_merge_suite_override_max_rows() -> None:
    from ddrs_compose.bulk_rating_filters import BulkRatingFilters

    f = BulkRatingFilters(
        suite_overrides={
            "voice-domestic": SuiteOverride(
                suite_id="voice-domestic", entries={"max_rows": "50"}
            )
        }
    )
    body = merge_scope_into_profile(
        f, "voice-domestic", {"type": "x", "case_selection": {"sample_mode": "spread"}}
    )
    assert body["case_selection"]["max_rows"] == 50


def test_parse_per_suite_sampling_keys(tmp_path: Path) -> None:
    md = tmp_path / FILTERS_FILENAME
    md.write_text(
        """## Per suite overrides

### voice-roaming

- sampling_preset: roaming_voice_home_bands
- band_allow_patterns: *Region*, Home->*
- max_rows: 93

## Compose policy

require_filters: true
""",
        encoding="utf-8",
    )
    f = parse_bulk_rating_filters(md)
    ov = f.suite_overrides["voice-roaming"]
    assert ov.entries["sampling_preset"] == "roaming_voice_home_bands"
    assert ov.get_list("band_allow_patterns") == ["*Region*", "Home->*"]
    assert ov.get_int("max_rows") == 93
    assert suite_has_executable_sampling(ov)


def test_bad_bullet_raises(tmp_path: Path) -> None:
    md = tmp_path / "f.md"
    md.write_text("## Event types\n\n### allow\n\nnot a bullet\n", encoding="utf-8")
    with pytest.raises(BulkRatingFiltersError):
        parse_bulk_rating_filters(md)
