from ddrs_compose.bulk_rating_filters import (
    BulkRatingFilters,
    SuiteOverride,
    apply_filters_to_profile,
    suite_has_executable_sampling,
)
from ddrs_compose.filter_readiness import collect_executable_sampling_issues
from ddrs_compose.scope_inventory import SuiteScopePreview


def test_apply_preset_domestic() -> None:
    f = BulkRatingFilters(
        suite_overrides={
            "voice-domestic": SuiteOverride(
                suite_id="voice-domestic",
                entries={"sampling_preset": "fre_numbers_voice_mo"},
            )
        }
    )
    body = apply_filters_to_profile(
        f,
        "voice-domestic",
        {"type": "rate-plan-costcode-pulse-v1", "rate_plan": "Voice Charges"},
    )
    assert body["cost_groups"] == ["Free Serv number", "Free Serv Number"]
    assert "row_filter" in body
    assert body["case_selection"]["exclude_b_regex"] == "[Xx]"


def test_apply_er_strategy_override() -> None:
    f = BulkRatingFilters(
        suite_overrides={
            "voice-mt": SuiteOverride(
                suite_id="voice-mt",
                entries={
                    "er_strategy": "rate-plan-rating-band-v1",
                    "scaling_units_divisor": "1",
                },
            )
        }
    )
    body = apply_filters_to_profile(f, "voice-mt", {"type": "rate-plan-costcode-pulse-v1"})
    assert body["type"] == "rate-plan-rating-band-v1"
    assert body["scaling_units_divisor"] == 1


def test_suite_has_executable_sampling() -> None:
    assert not suite_has_executable_sampling(
        SuiteOverride(suite_id="x", entries={"intent_note": "only human"})
    )
    assert suite_has_executable_sampling(
        SuiteOverride(suite_id="x", entries={"sampling_preset": "roaming_voice_ksa_bands"})
    )


def test_legacy_zain_preset_alias() -> None:
    from ddrs_compose.sampling_presets import get_sampling_preset, resolve_preset_id

    assert resolve_preset_id("zain_fre_numbers_voice") == "fre_numbers_voice_mo"
    body = get_sampling_preset("zain_fre_numbers_voice")
    assert body["tc_id_prefix"] == "FRE_VMO_"


def test_collect_executable_sampling_blocks_intent_only() -> None:
    f = BulkRatingFilters(require_filters=True)
    previews = [
        SuiteScopePreview(
            suite_id="voice-domestic",
            workbook_output="x.xlsx",
            design_filter={},
            scope_status="included",
            filtered_row_count=10,
        )
    ]
    blocks, _ = collect_executable_sampling_issues(f, previews)
    assert any("voice-domestic" in b for b in blocks)