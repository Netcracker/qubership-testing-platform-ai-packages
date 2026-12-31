# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Rate-plan compose rows (costcode + rating-band strategies)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from ddrs_compose.case_selection import apply_case_selection
from ddrs_compose.defaults import (
    DEFAULT_A_PARTY,
    DEFAULT_SUBSCRIBER_ACCOUNT,
    DEFAULT_SUBSCRIBER_IMSI,
    DEFAULT_SUBSCRIBER_MSISDN,
)
from ddrs_compose.er_rate_plan_common import (
    HEADERS,
    is_active,
    normalise_er,
    normalize_b,
    pulse_from_costing,
    rows_of,
    today_utc_ms,
    txt,
)
from ddrs_compose.row_filter import RowFilterSpec, cost_band_ok, rating_element_row_ok


# One attribute per column of the costcode sheet.
@dataclass
class CostcodePulseParams:  # pylint: disable=too-many-instance-attributes
    usage_type: str
    event_type: str
    direction: str = "MO"
    event_class: str = "MO Usage"
    rate_plan: str = "Voice Charges"
    costing_rule_match: str = "Voice National - Pulse"
    scaling_units_divisor: int = 30
    default_pulse: int = 60
    banding_model_contains: str = ""
    cost_groups: tuple[str, ...] | None = None
    cost_groups_exclude: tuple[str, ...] = ()
    default_cost_band: str = ""
    a_party: str = DEFAULT_A_PARTY
    msisdn: str = DEFAULT_SUBSCRIBER_MSISDN
    imsi: str = DEFAULT_SUBSCRIBER_IMSI
    account: str = DEFAULT_SUBSCRIBER_ACCOUNT
    tc_id_prefix: str = "RP_VMO_"
    b_use_costcode: bool = True
    case_selection: dict[str, Any] | None = None
    row_filter: RowFilterSpec | None = None


# One attribute per column of the band sheet.
@dataclass
class RatingBandParams:  # pylint: disable=too-many-instance-attributes
    usage_type: str
    event_type: str
    direction: str = "MO"
    event_class: str = "MO Usage"
    rate_plan: str = "SMS Charges"
    costing_rule_match: str = "Default  Costing Rules"
    scaling_units_divisor: int = 1
    default_pulse: int = 1
    b_empty: bool = True
    b_from_subscriber_msisdn: bool = False
    a_from_band: bool = False
    a_party: str = DEFAULT_A_PARTY
    msisdn: str = DEFAULT_SUBSCRIBER_MSISDN
    imsi: str = DEFAULT_SUBSCRIBER_IMSI
    account: str = DEFAULT_SUBSCRIBER_ACCOUNT
    tc_id_prefix: str = "RP_"
    direction_override: str | None = None
    case_selection: dict[str, Any] | None = None
    row_filter: RowFilterSpec | None = None


def _group_ok(
    grp: str,
    *,
    cost_groups: tuple[str, ...] | None,
    cost_groups_exclude: tuple[str, ...],
) -> bool:
    g = grp.lower()
    if cost_groups_exclude and g in {x.lower() for x in cost_groups_exclude}:
        return False
    if cost_groups:
        return g in {x.lower() for x in cost_groups}
    return True


# One pass over the costcode sheet; each column has its branch.
def build_costcode_pulse_rows(  # pylint: disable=too-many-branches,too-many-locals,too-many-statements
    catalog_path: Path,
    params: CostcodePulseParams,
) -> list[list[Any]]:
    wb = load_workbook(catalog_path, read_only=True, data_only=True)
    try:
        costcode = rows_of(wb, "Costcode")
        rating_el = rows_of(wb, "RatingElement")
        costing = rows_of(wb, "Costingrules")
    finally:
        wb.close()

    today_ms = today_utc_ms()
    pulse = pulse_from_costing(costing, params.costing_rule_match, params.default_pulse)
    banding_needle = params.banding_model_contains.lower()

    rate_by_band: dict[str, str] = {}
    for r in rating_el[1:]:
        band = txt(r[0])
        if not band:
            continue
        if params.rate_plan.lower() not in txt(r[18] if len(r) > 18 else "").lower():
            continue
        if txt(r[1]).lower() != params.event_class.lower():
            continue
        if not rating_element_row_ok(
            r,
            params.row_filter,
            rate_plan=params.rate_plan,
            event_class=params.event_class,
        ):
            continue
        if len(r) > 3 and not is_active(r[3], today_ms):
            continue
        rate = txt(r[7])
        if rate:
            rate_by_band[band] = normalise_er(
                rate,
                pulse=pulse,
                scaling_units_divisor=params.scaling_units_divisor,
            )

    rows: list[list[Any]] = []
    row_id = 0
    tc_seq = 0
    seen_b: set[str] = set()

    for r in costcode[1:]:
        grp = txt(r[5])
        if not _group_ok(
            grp,
            cost_groups=params.cost_groups,
            cost_groups_exclude=params.cost_groups_exclude,
        ):
            continue
        if banding_needle:
            bm = txt(r[8] if len(r) > 8 else "")
            if banding_needle not in bm.lower():
                continue
        if len(r) > 3 and not is_active(r[3], today_ms):
            continue
        code = txt(r[1])
        if not code:
            continue
        band = txt(r[6] if len(r) > 6 else "") or params.default_cost_band
        if not cost_band_ok(band, params.row_filter):
            continue
        rate = rate_by_band.get(band, "")
        if not rate and params.default_cost_band:
            rate = rate_by_band.get(params.default_cost_band, "")
        if not rate:
            continue
        if params.b_use_costcode:
            b_val = normalize_b(code)
            if not b_val:
                # Costcode is not a usable party number (letters, etc.): skip row.
                continue
        else:
            b_val = ""
        dedupe_key = b_val or band
        if dedupe_key in seen_b:
            continue
        seen_b.add(dedupe_key)
        row_id += 1
        tc_seq += 1
        rows.append(
            [
                str(row_id),
                f"{params.tc_id_prefix}{tc_seq:03d}",
                params.msisdn,
                params.imsi,
                params.account,
                params.usage_type,
                params.event_type,
                params.direction,
                "",
                params.a_party,
                b_val,
                str(pulse),
                "",
                "",
                "",
                "",
                rate,
                "",
                "",
                "",
            ]
        )

    rows = apply_case_selection(
        rows,
        params.case_selection,
        b_col=10,
        tc_id_prefix=params.tc_id_prefix,
    )
    if not rows:
        raise ValueError("no rows built from rate plan costcode strategy (after case_selection)")
    return [HEADERS, *rows]


# One pass over the band sheet; each column has its branch.
def build_rating_band_rows(  # pylint: disable=too-many-branches,too-many-locals
    catalog_path: Path,
    params: RatingBandParams,
) -> list[list[Any]]:
    wb = load_workbook(catalog_path, read_only=True, data_only=True)
    try:
        rating_el = rows_of(wb, "RatingElement")
        costing = rows_of(wb, "Costingrules")
    finally:
        wb.close()

    today_ms = today_utc_ms()
    pulse = pulse_from_costing(costing, params.costing_rule_match, params.default_pulse)

    rows: list[list[Any]] = []
    row_id = 0
    tc_seq = 0
    seen: set[tuple[str, str]] = set()

    for r in rating_el[1:]:
        band = txt(r[0])
        if not band:
            continue
        if params.rate_plan.lower() not in txt(r[18] if len(r) > 18 else "").lower():
            continue
        if txt(r[1]).lower() != params.event_class.lower():
            continue
        if not rating_element_row_ok(
            r,
            params.row_filter,
            rate_plan=params.rate_plan,
            event_class=params.event_class,
        ):
            continue
        if len(r) > 3 and not is_active(r[3], today_ms):
            continue
        rate_raw = txt(r[7])
        if not rate_raw:
            continue
        key = (band, rate_raw)
        if key in seen:
            continue
        seen.add(key)
        rate = normalise_er(
            rate_raw,
            pulse=pulse,
            scaling_units_divisor=params.scaling_units_divisor,
        )
        direction = params.direction_override or params.direction
        a_val = band if params.a_from_band else params.a_party
        if params.b_from_subscriber_msisdn:
            b_val = normalize_b(params.msisdn)
        elif params.b_empty:
            b_val = ""
        else:
            b_val = normalize_b(band)
        row_id += 1
        tc_seq += 1
        rows.append(
            [
                str(row_id),
                f"{params.tc_id_prefix}{tc_seq:03d}",
                params.msisdn,
                params.imsi,
                params.account,
                params.usage_type,
                params.event_type,
                direction,
                "",
                a_val,
                b_val,
                str(pulse),
                "",
                "",
                "",
                "",
                rate,
                "",
                "",
                "",
            ]
        )

    rows = apply_case_selection(
        rows,
        params.case_selection,
        b_col=10,
        sort_key_col=9,
        tc_id_prefix=params.tc_id_prefix,
    )
    if not rows:
        raise ValueError("no rows built from rate plan rating-band strategy (after case_selection)")
    return [HEADERS, *rows]
