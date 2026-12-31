# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Named ER profile strategies.

Each strategy maps a resolved `er_profile` block from `ddrs-project.json` to an
AoA (list of rows, first row = headers). The CLI dispatches by `er_profile.type`
and never branches on family / folder names.

Add new strategies by calling `register(name)(fn)`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ddrs_compose.case_selection import apply_case_selection
from ddrs_compose.defaults import DEFAULT_A_PARTY
from ddrs_compose.er_intl_voice import IntlVoiceParams, build_intl_voice_rows
from ddrs_compose.er_rate_plan_compose import (
    CostcodePulseParams,
    RatingBandParams,
    build_costcode_pulse_rows,
    build_rating_band_rows,
)
from ddrs_compose.er_rating_catalog import (
    STD_HEADERS_FALLBACK,
    CatalogSubscriberParams,
    build_catalog_section_rows,
)
from ddrs_compose.row_filter import RowFilterSpec

STD_HEADERS = STD_HEADERS_FALLBACK


class ErProfileError(ValueError):
    """Raised when a profile is missing or its params are invalid."""


@dataclass
class ProfileContext:
    repo_root: Path


Strategy = Callable[[dict[str, Any], ProfileContext], list[list[Any]]]

_REGISTRY: dict[str, Strategy] = {}


def register(name: str) -> Callable[[Strategy], Strategy]:
    def decorator(fn: Strategy) -> Strategy:
        _REGISTRY[name] = fn
        return fn

    return decorator


def resolve_strategy(name: str) -> Strategy:
    if name not in _REGISTRY:
        known = ", ".join(sorted(_REGISTRY)) or "<none>"
        raise ErProfileError(f"unknown er_profile strategy: {name!r} (registered: {known})")
    return _REGISTRY[name]


def registered() -> list[str]:
    return sorted(_REGISTRY)


# Strategies whose builders consume profile `case_selection`; the others ignore
# it, so a shorten row policy has no effect on them.
CASE_SELECTION_STRATEGIES = frozenset(
    {
        "rate-plan-intl-voice-pulse-v1",
        "rate-plan-costcode-pulse-v1",
        "rate-plan-rating-band-v1",
    }
)


def strategy_supports_case_selection(kind: str) -> bool:
    return kind in CASE_SELECTION_STRATEGIES


def build_rows(profile: dict[str, Any], ctx: ProfileContext) -> list[list[Any]]:
    kind = profile.get("type")
    if not isinstance(kind, str) or not kind:
        raise ErProfileError("er_profile.type is required")
    return resolve_strategy(kind)(profile, ctx)


# ---------------------------------------------------------------------------
# Built-in strategies
# ---------------------------------------------------------------------------


def _resolve_input(path_like: Any, ctx: ProfileContext, *, field: str) -> Path:
    if not isinstance(path_like, str) or not path_like:
        raise ErProfileError(f"er_profile.{field} is required")
    p = Path(path_like)
    if not p.is_absolute():
        p = (ctx.repo_root / p).resolve()
    if not p.is_file():
        raise ErProfileError(f"er_profile.{field}: file not found: {p}")
    return p


@register("rate-plan-intl-voice-pulse-v1")
def _intl_voice(profile: dict[str, Any], ctx: ProfileContext) -> list[list[Any]]:
    rate_plan = _resolve_input(profile.get("rate_plan_workbook"), ctx, field="rate_plan_workbook")
    groups = profile.get("groups") or []
    subscriber = profile.get("subscriber") or {}
    params = IntlVoiceParams(
        source_country=profile.get("source_country") or IntlVoiceParams.source_country,
        usage_type=profile.get("usage_type") or IntlVoiceParams.usage_type,
        event_type=profile.get("event_type") or IntlVoiceParams.event_type,
        direction=profile.get("direction") or IntlVoiceParams.direction,
        scaling_units_divisor=int(profile.get("scaling_units_divisor") or IntlVoiceParams.scaling_units_divisor),
        costing_rule_match=profile.get("costing_rule_match") or IntlVoiceParams.costing_rule_match,
        rate_plan=profile.get("rate_plan") or IntlVoiceParams.rate_plan,
        event_class=profile.get("event_class") or IntlVoiceParams.event_class,
        groups=tuple(groups) if groups else IntlVoiceParams.groups,
        msisdn=str(subscriber.get("msisdn") or IntlVoiceParams.msisdn),
        imsi=str(subscriber.get("imsi") or IntlVoiceParams.imsi),
        account=str(subscriber.get("account") or IntlVoiceParams.account),
        tc_id_prefix=profile.get("tc_id_prefix") or IntlVoiceParams.tc_id_prefix,
    )
    rows = build_intl_voice_rows(rate_plan, params)
    selection = profile.get("case_selection")
    if isinstance(selection, dict) and selection and len(rows) > 1:
        prefix = str(profile.get("tc_id_prefix") or params.tc_id_prefix or "INT_VMO_")
        data = apply_case_selection(
            rows[1:],
            selection,
            b_col=10,
            tc_id_prefix=prefix,
        )
        return [rows[0], *data]
    return rows


def _row_filter_from_profile(profile: dict[str, Any]) -> RowFilterSpec | None:
    blob = profile.get("row_filter")
    if isinstance(blob, dict):
        return RowFilterSpec.from_profile_row_filter(blob)
    return None


def _subscriber_fields(profile: dict[str, Any]) -> tuple[str, str, str]:
    subscriber = profile.get("subscriber") or {}
    return (
        str(subscriber.get("msisdn") or ""),
        str(subscriber.get("imsi") or ""),
        str(subscriber.get("account") or ""),
    )


@register("rate-plan-costcode-pulse-v1")
def _costcode_pulse(profile: dict[str, Any], ctx: ProfileContext) -> list[list[Any]]:
    rate_plan = _resolve_input(profile.get("rate_plan_workbook"), ctx, field="rate_plan_workbook")
    msisdn, imsi, account = _subscriber_fields(profile)
    groups = profile.get("cost_groups")
    exclude = profile.get("cost_groups_exclude") or []
    params = CostcodePulseParams(
        usage_type=profile.get("usage_type") or "Voice",
        event_type=profile.get("event_type") or "Voice",
        direction=profile.get("direction") or "MO",
        event_class=profile.get("event_class") or "MO Usage",
        rate_plan=profile.get("rate_plan") or "Voice Charges",
        costing_rule_match=profile.get("costing_rule_match") or "Voice National - Pulse",
        scaling_units_divisor=int(profile.get("scaling_units_divisor") or 30),
        default_pulse=int(profile.get("default_pulse") or 60),
        banding_model_contains=profile.get("banding_model_contains") or "",
        cost_groups=tuple(groups) if groups else None,
        cost_groups_exclude=tuple(exclude) if exclude else (),
        default_cost_band=profile.get("default_cost_band") or "",
        a_party=profile.get("a_party") or DEFAULT_A_PARTY,
        msisdn=msisdn or CostcodePulseParams.msisdn,
        imsi=imsi or CostcodePulseParams.imsi,
        account=account or CostcodePulseParams.account,
        tc_id_prefix=profile.get("tc_id_prefix") or "RP_VMO_",
        b_use_costcode=profile.get("b_use_costcode", True) is not False,
        case_selection=(profile.get("case_selection") if isinstance(profile.get("case_selection"), dict) else None),
        row_filter=_row_filter_from_profile(profile),
    )
    return build_costcode_pulse_rows(rate_plan, params)


@register("rate-plan-rating-band-v1")
def _rating_band(profile: dict[str, Any], ctx: ProfileContext) -> list[list[Any]]:
    rate_plan = _resolve_input(profile.get("rate_plan_workbook"), ctx, field="rate_plan_workbook")
    msisdn, imsi, account = _subscriber_fields(profile)
    params = RatingBandParams(
        usage_type=profile.get("usage_type") or "SMS",
        event_type=profile.get("event_type") or "SMS",
        direction=profile.get("direction") or "MO",
        event_class=profile.get("event_class") or "MO Usage",
        rate_plan=profile.get("rate_plan") or "SMS Charges",
        costing_rule_match=profile.get("costing_rule_match") or "Default  Costing Rules",
        scaling_units_divisor=int(profile.get("scaling_units_divisor") or 1),
        default_pulse=int(profile.get("default_pulse") or 1),
        b_empty=profile.get("b_empty", True) is not False,
        b_from_subscriber_msisdn=profile.get("b_from_subscriber_msisdn") is True,
        a_from_band=profile.get("a_from_band") is True,
        a_party=profile.get("a_party") or DEFAULT_A_PARTY,
        msisdn=msisdn or RatingBandParams.msisdn,
        imsi=imsi or RatingBandParams.imsi,
        account=account or RatingBandParams.account,
        tc_id_prefix=profile.get("tc_id_prefix") or "RP_",
        direction_override=profile.get("direction_override"),
        case_selection=(profile.get("case_selection") if isinstance(profile.get("case_selection"), dict) else None),
        row_filter=_row_filter_from_profile(profile),
    )
    return build_rating_band_rows(rate_plan, params)


@register("qa-catalog-section")
def _qa_catalog(profile: dict[str, Any], ctx: ProfileContext) -> list[list[Any]]:
    """QA catalog section → rows. Configuration lives entirely in the profile.

    Required keys: `catalog_workbook`, `sheet`, `section_header`, `columns`,
    `usage_type`. Optional keys: `section_end`, `direction`, `subscriber`,
    `b_override`, `tc_id_prefix_filter`, `extra_columns`.
    """
    catalog = _resolve_input(profile.get("catalog_workbook"), ctx, field="catalog_workbook")
    sheet = profile.get("sheet")
    section = profile.get("section_header")
    columns = profile.get("columns") or {}
    usage_type = profile.get("usage_type")
    if not isinstance(sheet, str) or not sheet:
        raise ErProfileError("qa-catalog-section: `sheet` is required")
    if not isinstance(section, str) or not section:
        raise ErProfileError("qa-catalog-section: `section_header` is required")
    if not isinstance(columns, dict) or "tc_id" not in columns:
        raise ErProfileError("qa-catalog-section: `columns.tc_id` is required")
    if not isinstance(usage_type, str) or not usage_type:
        raise ErProfileError("qa-catalog-section: `usage_type` is required")

    subscriber = profile.get("subscriber") or {}
    subs = CatalogSubscriberParams(
        msisdn=str(subscriber.get("msisdn") or CatalogSubscriberParams.msisdn),
        imsi=str(subscriber.get("imsi") or CatalogSubscriberParams.imsi),
        account=str(subscriber.get("account") or CatalogSubscriberParams.account),
    )
    return build_catalog_section_rows(
        catalog_path=catalog,
        sheet=sheet,
        section_header=section,
        columns=columns,
        usage_type=usage_type,
        section_end=profile.get("section_end") or {"mode": "empty_rest"},
        direction=profile.get("direction"),
        subscriber=subs,
        b_override=profile.get("b_override"),
        tc_id_prefix_filter=profile.get("tc_id_prefix_filter"),
        extra_columns=profile.get("extra_columns") or [],
    )


@register("matrix-fill")
def _matrix_fill(profile: dict[str, Any], _ctx: ProfileContext) -> list[list[Any]]:
    """Pass-through for Branch A (user-supplied matrix).

    The strategy accepts an already-prepared AoA under `rows` (list of lists,
    first row = headers). The skill writes this block after collecting the QA
    matrix + subscribers from the user; no implicit disk source.
    """
    rows = profile.get("rows")
    if not isinstance(rows, list) or len(rows) < 2:
        raise ErProfileError("matrix-fill: `rows` must be an AoA with at least a header row + 1 data row")
    header = rows[0]
    if not isinstance(header, list) or not header:
        raise ErProfileError("matrix-fill: first element of `rows` must be a header list")
    return [list(r) for r in rows]
