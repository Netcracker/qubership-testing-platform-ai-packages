# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""ER recipe presets referenced from bulk-rating-filters.md (agent-compiled per-suite keys)."""

from __future__ import annotations

from typing import Any


class ErRecipePresetError(ValueError):
    pass


def _patch(**kwargs: Any) -> dict[str, Any]:
    return {k: v for k, v in kwargs.items() if v is not None and v != ""}


PRESETS: dict[str, dict[str, Any]] = {
    "intl_voice_pulse_60_divisor_30": _patch(
        er_strategy="rate-plan-intl-voice-pulse-v1",
        costing_rule_match="Voice International - Pulse",
        scaling_units_divisor=30,
        duration_default_seconds=60,
        rate_plan="Voice Charges",
        event_class="MO Usage",
    ),
    "national_voice_pulse_divisor_30": _patch(
        er_strategy="rate-plan-costcode-pulse-v1",
        costing_rule_match="Voice National - Pulse",
        scaling_units_divisor=30,
        default_pulse=60,
        rate_plan="Voice Charges",
        event_class="MO Usage",
    ),
    "rating_band_default": _patch(
        er_strategy="rate-plan-rating-band-v1",
        scaling_units_divisor=1,
        default_pulse=1,
    ),
    "catalog_er_copy": _patch(
        er_strategy="qa-catalog-section",
    ),
}

ALIASES: dict[str, str] = {}


def resolve_preset_id(name: str) -> str:
    key = name.strip()
    if key in PRESETS:
        return key
    if key in ALIASES:
        return ALIASES[key]
    raise ErRecipePresetError(f"unknown er_preset: {name!r}")


def get_er_recipe_preset(name: str) -> dict[str, Any]:
    rid = resolve_preset_id(name)
    return dict(PRESETS[rid])


def known_er_preset_names() -> list[str]:
    return sorted(PRESETS)
