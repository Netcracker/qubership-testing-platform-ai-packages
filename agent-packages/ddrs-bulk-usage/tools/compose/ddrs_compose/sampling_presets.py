# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""QA sampling presets referenced from bulk-rating-filters.md per-suite overrides."""

from __future__ import annotations

from typing import Any

from ddrs_compose.er_intl_voice import DEFAULT_GROUPS


class SamplingPresetError(ValueError):
    pass


# One keyword per preset field.
def _patch(  # pylint: disable=too-many-arguments
    *,
    cost_groups: list[str] | None = None,
    banding_model_contains: str = "",
    costing_rule_match: str = "",
    default_cost_band: str = "",
    tc_id_prefix: str = "",
    band_allow_patterns: list[str] | None = None,
    band_deny_patterns: list[str] | None = None,
    groups: list[str] | None = None,
    case_selection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if cost_groups is not None:
        out["cost_groups"] = cost_groups
    if banding_model_contains:
        out["banding_model_contains"] = banding_model_contains
    if costing_rule_match:
        out["costing_rule_match"] = costing_rule_match
    if default_cost_band:
        out["default_cost_band"] = default_cost_band
    if tc_id_prefix:
        out["tc_id_prefix"] = tc_id_prefix
    if band_allow_patterns is not None:
        out["band_allow_patterns"] = band_allow_patterns
    if band_deny_patterns is not None:
        out["band_deny_patterns"] = band_deny_patterns
    if groups is not None:
        out["groups"] = groups
    if case_selection:
        out["case_selection"] = dict(case_selection)
    return out


PRESETS: dict[str, dict[str, Any]] = {
    "fre_numbers_voice_mo": _patch(
        cost_groups=["Free Serv number", "Free Serv Number"],
        banding_model_contains="Non-Roaming",
        costing_rule_match="Voice National - Pulse",
        default_cost_band="Special numbers 9200XXXXX",
        tc_id_prefix="FRE_VMO_",
        case_selection={
            "exclude_b_regex": "[Xx]",
            "sample_mode": "spread",
            "max_rows": 89,
        },
    ),
    "roaming_voice_home_bands": _patch(
        band_allow_patterns=["*->Home"],
        band_deny_patterns=["*FUP*"],
        case_selection={"sample_mode": "spread", "max_rows": 93},
    ),
    "intl_voice_country_groups": _patch(
        groups=list(DEFAULT_GROUPS),
        case_selection={"sample_mode": "spread"},
    ),
    "data_mo_regression_sample": _patch(
        case_selection={"sample_mode": "spread", "max_rows": 90},
    ),
    "data_roaming_bands": _patch(
        band_deny_patterns=["*FUP*"],
        case_selection={"sample_mode": "spread", "max_rows": 19},
    ),
    "sms_fre_number_bands": _patch(
        band_allow_patterns=["*Free*", "*9200*", "*Fre*"],
        case_selection={"sample_mode": "spread", "max_rows": 19},
    ),
    "voice_mt_smoke": _patch(
        case_selection={"sample_mode": "spread", "max_rows": 30},
    ),
}


def resolve_preset_id(name: str) -> str:
    key = name.strip()
    if key in PRESETS:
        return key
    raise SamplingPresetError(f"unknown sampling_preset {key!r} (known: {', '.join(known_preset_names())})")


def known_preset_names() -> list[str]:
    return sorted(PRESETS)


def get_sampling_preset(name: str) -> dict[str, Any]:
    canonical = resolve_preset_id(name)
    return dict(PRESETS[canonical])
