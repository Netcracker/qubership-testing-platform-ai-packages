# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import pytest

from ddrs_compose.bulk_rating_filters import (
    BulkRatingFilters,
    SuiteOverride,
    apply_filters_to_profile,
)
from ddrs_compose.er_recipe_presets import ErRecipePresetError, get_er_recipe_preset


def test_intl_er_preset_sets_strategy() -> None:
    body = get_er_recipe_preset("intl_voice_pulse_60_divisor_30")
    assert body["er_strategy"] == "rate-plan-intl-voice-pulse-v1"
    assert body["scaling_units_divisor"] == 30


def test_apply_er_preset_via_filters() -> None:
    f = BulkRatingFilters(
        suite_overrides={
            "voice-international": SuiteOverride(
                suite_id="voice-international",
                entries={"er_preset": "intl_voice_pulse_60_divisor_30"},
            )
        }
    )
    body = apply_filters_to_profile(
        f,
        "voice-international",
        {"type": "rate-plan-costcode-pulse-v1"},
    )
    assert body["type"] == "rate-plan-intl-voice-pulse-v1"
    assert body["scaling_units_divisor"] == 30


def test_unknown_er_preset() -> None:
    with pytest.raises(ErRecipePresetError):
        get_er_recipe_preset("no_such_preset")
