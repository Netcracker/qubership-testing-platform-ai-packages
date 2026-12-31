# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# The similar blocks across the rate-plan helper copies are follow-up dedup work.
# pylint: disable=missing-class-docstring,missing-function-docstring,duplicate-code
"""Rate-plan international voice rows + ER (rate-plan-intl-voice-pulse-v1)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from ddrs_compose.defaults import (
    DEFAULT_A_PARTY,
    DEFAULT_SOURCE_COUNTRY,
    DEFAULT_SUBSCRIBER_ACCOUNT,
    DEFAULT_SUBSCRIBER_IMSI,
    DEFAULT_SUBSCRIBER_MSISDN,
)
from ddrs_compose.er_rate_plan_common import (
    HEADERS,
    is_active,
    normalise_er,
    normalize_b,
    rows_of,
    today_utc_ms,
    txt,
)

DEFAULT_GROUPS = [
    "Pakistan",
    "India",
    "Bangladesh",
    "Sudan",
    "Egypt",
    "Jordan",
    "Syria",
    "Yemen",
    "Nepal",
    "Philippines",
]


# One attribute per catalog column the intl-voice preset touches.
@dataclass
class IntlVoiceParams:  # pylint: disable=too-many-instance-attributes
    source_country: str = DEFAULT_SOURCE_COUNTRY
    a_party: str = DEFAULT_A_PARTY
    usage_type: str = "International Voice"
    event_type: str = "Voice"
    direction: str = "MO"
    scaling_units_divisor: int = 30
    costing_rule_match: str = "Voice International - Pulse"
    rate_plan: str = "Voice Charges"
    event_class: str = "MO Usage"
    groups: tuple[str, ...] = tuple(DEFAULT_GROUPS)
    msisdn: str = DEFAULT_SUBSCRIBER_MSISDN
    imsi: str = DEFAULT_SUBSCRIBER_IMSI
    account: str = DEFAULT_SUBSCRIBER_ACCOUNT
    tc_id_prefix: str = "INT_VMO_"


def infer_intl_source_country(xref: list[list[Any]], groups: tuple[str, ...], *, today_ms: int) -> str:
    """Pick SOURCE that maps the most requested destination groups (e.g. Saudi Arabia vs Home Country)."""
    want = {g.lower() for g in groups}
    scores: Counter[str] = Counter()
    for r in xref[1:]:
        dst = txt(r[1])
        if dst.lower() not in want:
            continue
        band = txt(r[2])
        if not band:
            continue
        # Design workbooks often list roaming catalogues (e.g. ITAGT->ROW) beside home routes.
        if not band.lower().startswith("home->"):
            continue
        if len(r) > 4 and not is_active(r[4], today_ms):
            continue
        src = txt(r[0])
        if src:
            scores[src] += 1
    if not scores:
        return DEFAULT_SOURCE_COUNTRY
    return scores.most_common(1)[0][0]


def _xref_band_by_group(
    xref: list[list[Any]],
    *,
    source_country: str,
    want: set[str],
    today_ms: int,
) -> dict[str, str]:
    band_by_group: dict[str, str] = {}
    for r in xref[1:]:
        if txt(r[0]).lower() != source_country.lower():
            continue
        dst = txt(r[1])
        if dst.lower() not in want:
            continue
        if not txt(r[2]):
            continue
        if len(r) > 4 and not is_active(r[4], today_ms):
            continue
        band_by_group[dst] = txt(r[2])
    return band_by_group


# One pass over the catalog sheet; each column has its branch.
def build_intl_voice_rows(  # pylint: disable=too-many-branches,too-many-locals,too-many-statements
    catalog_path: Path,
    params: IntlVoiceParams | None = None,
) -> list[list[Any]]:
    p = params or IntlVoiceParams()
    wb = load_workbook(catalog_path, read_only=True, data_only=True)
    try:
        costcode = rows_of(wb, "Costcode")
        xref = rows_of(wb, "CrossReferrence")
        rating_el = rows_of(wb, "RatingElement")
        costing = rows_of(wb, "Costingrules")
    finally:
        wb.close()

    want = {g.lower() for g in p.groups}
    today_ms = today_utc_ms()

    source_country = p.source_country
    band_by_group = _xref_band_by_group(xref, source_country=source_country, want=want, today_ms=today_ms)
    if not band_by_group:
        inferred = infer_intl_source_country(xref, p.groups, today_ms=today_ms)
        if inferred.lower() != source_country.lower():
            source_country = inferred
            band_by_group = _xref_band_by_group(xref, source_country=source_country, want=want, today_ms=today_ms)

    pulse = 60
    for r in costing[1:]:
        if p.costing_rule_match.lower() in txt(r[0]).lower():
            if len(r) > 5:
                n = int(float(txt(r[5]) or "0"))
                if n > 0:
                    pulse = n
            break

    rate_by_band: dict[str, str] = {}
    for r in rating_el[1:]:
        band = txt(r[0])
        if not band:
            continue
        if p.rate_plan.lower() not in txt(r[18] if len(r) > 18 else "").lower():
            continue
        if txt(r[1]).lower() != p.event_class.lower():
            continue
        if len(r) > 3 and not is_active(r[3], today_ms):
            continue
        rate = txt(r[7])
        if rate:
            rate_by_band[band] = normalise_er(rate, pulse=pulse, scaling_units_divisor=p.scaling_units_divisor)

    codes_by_group: dict[str, list[tuple[str, str]]] = {}
    for r in costcode[1:]:
        grp = txt(r[5])
        if grp.lower() not in want:
            continue
        if len(r) > 8 and txt(r[8]) and "non-roaming" not in txt(r[8]).lower():
            continue
        code = txt(r[1])
        if not code:
            continue
        if len(r) > 3 and not is_active(r[3], today_ms):
            continue
        codes_by_group.setdefault(grp, []).append((code, txt(r[0])))

    rows: list[list[Any]] = []
    row_id = 0
    tc_seq = 0
    for g in p.groups:
        codes = sorted(codes_by_group.get(g, []), key=lambda x: x[0])
        band = band_by_group.get(g, "")
        rate = rate_by_band.get(band, "")
        for code, _name in codes:
            b_val = normalize_b(code)
            if not b_val:
                # Alphanumeric intl group codes (e.g. MARM3, MACCT) are valid
                # rate-plan identifiers but not valid Diameter party numbers.
                continue
            row_id += 1
            tc_seq += 1
            rows.append(
                [
                    str(row_id),
                    f"{p.tc_id_prefix}{tc_seq:03d}",
                    p.msisdn,
                    p.imsi,
                    p.account,
                    p.usage_type,
                    p.event_type,
                    p.direction,
                    "",
                    p.a_party,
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
    if not rows:
        raise ValueError("no rows built from rate plan")
    return [HEADERS, *rows]
